"""The chat of a lobby (`L12`) and of a table (`E7`): the players and the spectators write in one public room.

Who may write. A table: a player with a valid seat token (friendly games need no account), or a spectator who is logged in; anybody may read (a spectator already sees the public
view of the game only, `live/projection.py`: the chat is as public as that). A lobby: anybody may read it; writing needs an account, and the ones who have not taken a seat are shown as spectators. The text is 1 to `MAX_TEXT`
characters, one sender writes at most one message every `MIN_GAP_MS`.

A player of a running table, or an admin, can mute a spectator (`mute_table`; the keeper's table keeps the list and pushes it to the pages): their messages are refused, also in the saved
chat after the game.

The messages are kept by the `Chat` Durable Object of the Cloudflare Worker (`cloudflare/src/chat.ts`, one object per room, the last 300 messages, deleted a day after the last one);
`HttpChat` reaches it with signed internal calls, `MemoryChat` is its twin in memory for tests and the dev server (keep the two the same). `ChatService` decides who may do what.

The chat of a finished or conceded game is kept for good (owner 2026-12-21): when the game ends its messages are saved next to the records (`live/chat/<id>.json.gz` in the archive's bucket,
`_end_table`), and from then on that file is read and written, by the result page and the replay too, so nothing is lost when the room is deleted a day later. Who writes after the
end: the accounts of the two seats and whoever holds a seat token as the players, any other logged-in account as a spectator. Without an archive the room stays in use.
"""
import gzip
import hashlib
import json
import re
import threading
import time
import urllib.error
import urllib.request

from ark_nova.live.keeper import USER_AGENT, LiveError, NoSuchTable, TableEnded, sign
from ark_nova import workerhttp

MAX_TEXT = 500
MIN_GAP_MS = 800
KEEP = 300
SAVED = ("finished", "conceded")           # (the ends of a game whose chat is kept, the ones that leave a record; the room of an abandoned table goes on for a day)
MISS_SECONDS = 600                      # (a table without a saved chat, by the registry: asked again after this long)
SAVED_KEEP = 2000                       # (the messages kept in the saved chat of an ended table)
SAVED_CACHE = 64                        # (saved chats in memory)
SPECTATOR = re.compile(r"^(a:[A-Za-z0-9_-]{1,40}|g:[0-9a-f]{12})$")                  # who watches a table (cloudflare/src/table.ts SPEC_KEY): an account or a guest
ROOM = re.compile(r"^(E|L|TS)\d{1,9}$")
SERIES_KEEP_DAYS = 30                   # (a series chat lives while the players arrange their games: kept 30 days after the last message)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


class ChatError(LiveError):
    def __init__(self, message: str, status: int = 422, code: str = "chat"):
        super().__init__(message, status)
        self.code = code


class MemoryChat:
    def __init__(self, clock=time.time):
        self.clock = clock
        self._lock = threading.Lock()
        self._rooms: dict = {}
        self._last: dict = {}

    def call(self, room: str, op: str, **args) -> dict:
        with self._lock:
            box = self._rooms.setdefault(room, {"seq": 0, "messages": []})
            if op == "list":
                since = int(args.get("since") or 0)
                return {"messages": [m for m in box["messages"] if m["seq"] > since][:200], "last": box["seq"], **({"ended": True} if box.get("seats") else {})}
            if op == "seal":                                               # (the game of a table has ended: its seats can still write, `cloudflare/src/chat.ts` seal)
                seats = box.setdefault("seats", {})
                for i, s in enumerate((args.get("seats") or [])[:2]):
                    if isinstance(s, dict) and isinstance(s.get("hash"), str) and s["hash"] and isinstance(s.get("name"), str):
                        seats[i] = {"hash": s["hash"], "name": s["name"][:40]}
                return {"ended": True}
            if op == "who":
                h = args.get("hash") if isinstance(args.get("hash"), str) else ""
                seat = next((i for i, s in (box.get("seats") or {}).items() if h and s["hash"] == h), None)
                return {"ended": bool(box.get("seats")), "seat": seat, "name": box["seats"][seat]["name"] if seat is not None else None}
            text = _CONTROL.sub(" ", str(args.get("text") or "")).strip()
            name = str(args.get("name") or "")[:40]
            if not text or len(text) > MAX_TEXT or not name or args.get("kind") not in ("player", "spectator", "admin"):
                raise ChatError(f"Write a message of 1 to {MAX_TEXT} characters.", 422, "bad_message")
            now = int(self.clock() * 1000)
            key = (room, args.get("sender"))
            if now - self._last.get(key, 0) < MIN_GAP_MS:
                raise ChatError("You are writing too fast.", 429, "slow_down")
            self._last[key] = now
            box["seq"] += 1
            seat = args.get("seat") if isinstance(args.get("seat"), int) else None
            msg = {"seq": box["seq"], "at": now, "name": name, "kind": args["kind"], "seat": seat, "text": text}
            box["messages"].append(msg)
            del box["messages"][:-KEEP]
            return {"message": msg}


class HttpChat:
    """The chat rooms of the Worker (`POST /internal/chat/<room>/<post|list>`, the signature of `HttpKeeper`)."""

    def __init__(self, base_url: str, secret: str, timeout: float = 15.0):
        self.base, self.secret, self.timeout = base_url.rstrip("/"), secret, timeout

    def call(self, room: str, op: str, **args) -> dict:
        path = f"/internal/chat/{room}/{op}"
        data = json.dumps(args, separators=(",", ":")).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST", headers={**sign(self.secret, "POST", path, data), "Content-Type": "application/json", "User-Agent": USER_AGENT})
        try:
            with workerhttp.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")["result"]
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read()).get("error") or {}
            except ValueError:
                err = {}
            if isinstance(err, dict) and err.get("message"):
                raise ChatError(str(err["message"]), int(e.code), str(err.get("code") or "chat"))
            raise LiveError(f"the chat could not be reached (HTTP {e.code})", 502)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise LiveError(f"the chat did not answer: {e}", 502)


class ChatService:
    def __init__(self, live, lobbies, store=None):
        self.live, self.lobbies = live, lobbies
        self.store = store or MemoryChat()
        hooks = getattr(live, "end_hooks", None)
        if isinstance(hooks, list):
            hooks.append(self._end_table)                                  # (the chat is saved and goes on after the table is deleted)
        self._saved: dict = {}                                             # ended table -> its saved chat (in memory once read: only this service writes it)
        self._not_saved: dict = {}                                         # table without a saved chat (abandoned, unknown) -> when the registry said so
        self._saved_last: dict = {}                                        # (table, sender) -> the time of the last message (ms)
        self._saved_lock = threading.Lock()
        self.series_access = None                                          # (series id, account) -> {"name", "kind": player | admin} or raises: `MatchService.chat_access`

    @staticmethod
    def _clean(text) -> str:
        text = _CONTROL.sub(" ", text if isinstance(text, str) else "").strip()
        if not text or len(text) > MAX_TEXT:
            raise ChatError(f"Write a message of 1 to {MAX_TEXT} characters.", 422, "bad_message")
        return text

    # ---- a table ----------------------------------------------------------------------------------------------------------------------
    def seal_table(self, game_id: str, kept: dict, status: str = "", state=None) -> None:
        """An end hook of the live service (`LiveService.end_hooks`, run at every wrap-up, before the keeper deletes the table): the room keeps the two seats, the hash of
        each seat token and its name, so the players can still write after the game ("gg") and anybody can still read it."""
        seats = [{"hash": s.get("token_hash") or "", "name": s.get("name") or f"Player {i + 1}"} for i, s in enumerate((kept or {}).get("seats") or [])]
        if seats:
            self.store.call(game_id, "seal", seats=seats)

    def _end_table(self, game_id: str, kept: dict, status: str = "", state=None) -> None:
        """The end hook of the live service: the room is sealed, then the chat is saved for good. Safe to repeat."""
        try:
            self.seal_table(game_id, kept, status, state)
        finally:                                                           # (a room that did not answer the seal may still answer the list; else the next reader saves it)
            if self._archive() is not None and status in SAVED:
                with self._saved_lock:
                    self._load_saved(game_id, self._seats_of(kept))
    _end_table.needs_state = False                                         # (`LiveService._run_end_hooks` calls it without loading the final state)

    # ---- the saved chat of an ended table ----------------------------------------------------------------------------------------------
    def _archive(self):
        return getattr(self.live, "archive", None)

    @staticmethod
    def _saved_path(game_id: str) -> str:
        return f"live/chat/{game_id}.json.gz"

    @staticmethod
    def _seats_of(kept: dict) -> dict:
        """The names and the accounts of the seats (no token, no hash: the file is kept for good)."""
        cfg = (kept or {}).get("config") or {}
        names = [s.get("name") or "" for s in (kept or {}).get("seats") or []]
        return {"names": (names + ["", ""])[:2], "accounts": [str(cfg.get(f"account_{i}") or "") for i in (0, 1)],
                **({"muted": list(kept["muted"])} if (kept or {}).get("muted") else {})}

    @staticmethod
    def _not_muted(account, muted) -> None:
        if f"a:{account.id}" in (muted or []):
            raise ChatError("You were muted at this table: you cannot write in its chat.", 403, "muted")

    def mute_table(self, game_id: str, token: str | None, is_admin, key, muted) -> dict:
        """A player of the table (by the seat token) or an admin (`is_admin()`, asked only without a seat) stops a spectator from writing in the chat, or lets them write again."""
        if not isinstance(key, str) or not SPECTATOR.match(key) or not isinstance(muted, bool):
            raise ChatError("Send {id, muted}: a spectator of this table.", 422, "bad_mute")
        if self.live.chat_seat(game_id, token)["seat"] is None and not is_admin():
            raise ChatError("Only the players of this table and the admins can mute a spectator.", 403, "forbidden")
        try:
            self.live.keeper.mute(game_id, key, muted)
        except TableEnded:
            raise ChatError("The game has ended.", 409, "ended")
        return {"id": key, "muted": muted}

    def _seats_from_registry(self, game_id: str) -> dict | None:
        """The seats of an ended table whose chat was not saved at its end (None: no finished table of that name). The registry names the accounts of a rated game only."""
        row = self.live.registry_row(game_id) if hasattr(self.live, "registry_row") else None
        if row is None or row.get("status") not in SAVED:
            return None
        cfg = row.get("config") or {}
        cfg = json.loads(cfg or "{}") if isinstance(cfg, str) else cfg
        accounts = [str(a or "") for a in cfg.get("accounts") or []]
        return {"names": ([n or "" for n in row.get("player_names") or []] + ["", ""])[:2], "accounts": (accounts + ["", ""])[:2]}

    def _room_all(self, game_id: str) -> list:
        """Every message the room still has (it answers 200 at a time)."""
        out: list = []
        for _ in range(KEEP // 200 + 2):
            got = self.store.call(game_id, "list", since=out[-1]["seq"] if out else 0)
            out += got.get("messages") or []
            if not got.get("messages") or out[-1]["seq"] >= int(got.get("last") or 0):
                break
        return out

    def _write_saved(self, game_id: str, data: dict) -> None:
        self._archive().write(self._saved_path(game_id), gzip.compress(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), mtime=0))
        self._keep(game_id, data)

    def _keep(self, game_id: str, data: dict) -> dict:
        self._saved.pop(game_id, None)
        self._saved[game_id] = data
        while len(self._saved) > SAVED_CACHE:
            self._saved.pop(next(iter(self._saved)))
        return data

    def _load_saved(self, game_id: str, seats: dict | None = None) -> dict | None:
        """The saved chat of an ended table (call with `_saved_lock` held): from memory, else the file, else made now from the room and saved. `seats`: known at the end of the
        game; without them the registry says whether there was such a game (None: abandoned or unknown, the room is all there is)."""
        hit = self._saved.get(game_id)
        if hit is not None:
            return hit
        if seats is None and time.time() - self._not_saved.get(game_id, 0) < MISS_SECONDS:
            return None
        try:
            return self._keep(game_id, json.loads(gzip.decompress(self._archive().read(self._saved_path(game_id)))))
        except Exception as e:                                             # noqa: BLE001
            if not (isinstance(e, KeyError) or type(e).__name__ == "NotFound"):
                raise LiveError(f"the saved chat could not be read: {e}", 502)       # (never write over a saved chat that could not be read)
        if seats is None:
            try:
                seats = self._seats_from_registry(game_id)
            except Exception as e:                                         # noqa: BLE001 (BigQuery did not answer: the page asks again)
                raise LiveError(f"the game could not be looked up: {e}", 502)
            if seats is None:
                if len(self._not_saved) > 2000:
                    self._not_saved.clear()
                self._not_saved[game_id] = time.time()
                return None
        messages = self._room_all(game_id)
        data = {"game_id": game_id, "seats": seats, "messages": messages, "last": messages[-1]["seq"] if messages else 0}
        self._write_saved(game_id, data)
        return data

    def _add_saved(self, game_id: str, data: dict, msg: dict) -> dict:
        msg = {**msg, "seq": data["last"] + 1}
        self._write_saved(game_id, {**data, "messages": (data["messages"] + [msg])[-SAVED_KEEP:], "last": msg["seq"]})       # (a failed write leaves the saved chat as it was)
        return msg

    def _seat_after(self, game_id: str, data: dict, token: str | None, account) -> int | None:
        """The seat of the writer of an ended table: by the account, else by the seat token (the sealed room knows it as long as it lives)."""
        if account is not None and str(account.id) in data["seats"]["accounts"]:
            return data["seats"]["accounts"].index(str(account.id))
        if not token:
            return None
        try:
            return self.store.call(game_id, "who", hash=hashlib.sha256(token.encode()).hexdigest()).get("seat")
        except LiveError:                                                  # (the room did not answer: the writer counts as a spectator)
            return None

    def _saved_chat(self, game_id: str) -> tuple:
        """(the saved chat of a table whose game has ended, made now when it is missing, or None: the room of the table is used; is the table still there)."""
        if self._archive() is None:
            return None, False
        seats, there = None, False
        if game_id not in self._saved:
            try:
                kept = self.live.keeper.state(game_id)
                if kept["status"] not in SAVED:
                    return None, True
                seats, there = self._seats_of(kept), True
            except NoSuchTable:                                            # (deleted after its wrap-up, or it never existed: `_load_saved` finds out)
                pass
        with self._saved_lock:
            return self._load_saved(game_id, seats), there

    def _post_saved(self, game_id: str, data: dict, token: str | None, account, text: str) -> dict:
        seat = self._seat_after(game_id, data, token, account)
        if seat is None and account is None:
            raise ChatError("Log in to write in the chat of a game you are watching.", 401, "login_needed")
        if seat is None:
            self._not_muted(account, data["seats"].get("muted"))
        sender = f"seat{seat}" if seat is not None else f"acct{account.id}"
        name = (data["seats"]["names"][seat] or f"Player {seat + 1}") if seat is not None else account.username
        with self._saved_lock:
            now, key = int(time.time() * 1000), (game_id, sender)
            if now - self._saved_last.get(key, 0) < MIN_GAP_MS:
                raise ChatError("You are writing too fast.", 429, "slow_down")
            msg = self._add_saved(game_id, self._load_saved(game_id), {"seq": 0, "at": now, "name": str(name)[:40], "kind": "player" if seat is not None else "spectator", "seat": seat, "text": text})
            if len(self._saved_last) > 2000:
                self._saved_last.clear()
            self._saved_last[key] = now
        return {"message": msg}

    def read_table(self, game_id: str, since: int) -> dict:
        data, there = self._saved_chat(game_id)
        if data is not None:
            return {"messages": [m for m in data["messages"] if m["seq"] > since], "last": data["last"], "ended": True}
        if there:
            return self.store.call(game_id, "list", since=since)
        try:
            self.live.keeper.state(game_id)                                # (a table that is gone has no chat to read: NoSuchTable)
        except NoSuchTable:
            out = self.store.call(game_id, "list", since=since)
            if not out.get("ended"):                                        # (unless its game ended: the room was sealed)
                raise
            return out
        return self.store.call(game_id, "list", since=since)

    def post_table(self, game_id: str, token: str | None, account, text) -> dict:
        """`account`: the account, None, or a function that looks it up: a player of a running game is known by the seat token, so it is only asked when it is needed."""
        text, who_is = self._clean(text), account if callable(account) else lambda: account
        try:
            sk = None if game_id in self._saved else self.live.chat_seat(game_id, token)
        except NoSuchTable:
            sk = None
        seat = sk["seat"] if sk else None
        data = self._saved_chat(game_id)[0] if sk is None or sk.get("status") in SAVED else None
        if data is not None:                                               # the game is over: the saved chat
            out = self._post_saved(game_id, data, token, who_is(), text)
            self._announce(game_id)
            return out
        if sk:
            name = sk["names"][seat] if seat is not None else None
        else:                                                              # the game has ended and the table is deleted: the sealed room knows the seats
            info = self.store.call(game_id, "who", hash=hashlib.sha256((token or "").encode()).hexdigest() if token else "")
            if not info.get("ended"):
                raise NoSuchTable("no such game", 404)
            seat, name = info.get("seat"), info.get("name")
        writer = who_is() if seat is None else None
        if seat is not None:
            who = {"sender": f"seat{seat}", "name": name, "kind": "player", "seat": seat}
        elif writer is not None:
            self._not_muted(writer, sk.get("muted") if sk else None)
            who = {"sender": f"acct{writer.id}", "name": writer.username, "kind": "spectator", "seat": None}
        else:
            raise ChatError("Log in to write in the chat of a game you are watching.", 401, "login_needed")
        out = self.store.call(game_id, "post", text=text, **who)
        if game_id in self._saved:                                         # (the game ended while this message was on its way to the room: it goes into the saved chat too)
            with self._saved_lock:
                data = self._load_saved(game_id)
                if not any(m["at"] == out["message"]["at"] and m["text"] == text for m in data["messages"]):
                    out = {"message": self._add_saved(game_id, data, out["message"])}
        self._announce(game_id)
        return out

    # ---- a lobby ----------------------------------------------------------------------------------------------------------------------
    def read_lobby(self, lobby_id: str, account, since: int) -> dict:
        self.lobbies.plain(lobby_id, account)                              # (anybody who can see the lobby, logged in or not; a lobby that is gone raises)
        return self.store.call(lobby_id, "list", since=since)

    def post_lobby(self, lobby_id: str, account, text) -> dict:
        text = self._clean(text)
        view = self.lobbies.plain(lobby_id, account)
        kind = "player" if view["is_member"] else "spectator"             # (a visitor of the lobby who has not taken a seat is a spectator)
        out = self.store.call(lobby_id, "post", text=text, sender=f"acct{account.id}", name=account.username, kind=kind, seat=view["my_seat"])
        self._announce(lobby_id)
        return out

    # ---- a tournament series: private to its two players and the admins (docs/tournament_revamp_plan.md section 12) ------------------------
    def _series(self, series_id: str, account) -> dict:
        if account is None:
            raise ChatError("Log in first.", 401, "login_needed")
        if self.series_access is None:
            raise ChatError("Tournaments are not available here.", 404, "no_series")
        try:
            return self.series_access(series_id, account)
        except Exception as e:                                               # (the tournament's own error: 403 for a stranger, 404 for no such series)
            if isinstance(getattr(e, "status", None), int) and getattr(e, "code", None):
                raise ChatError(getattr(e, "message", str(e)), e.status, e.code) from e
            raise

    def read_series(self, series_id: str, account, since: int) -> dict:
        self._series(series_id, account)
        return self.store.call(series_id, "list", since=since)

    def post_series(self, series_id: str, account, text) -> dict:
        text = self._clean(text)
        who = self._series(series_id, account)
        out = self.store.call(series_id, "post", text=text, sender=f"acct{account.id}", name=who["name"], kind=who["kind"], seat=who.get("seat"), keep_days=SERIES_KEEP_DAYS)
        self._announce(series_id)
        return out

    def _announce(self, room: str) -> None:
        """The pages that have the room open are told by the lobbies' socket hub that there is something new to read (they fetch it: `chat.js`). Never raises."""
        try:
            if self.lobbies is not None:
                self.lobbies.notify("chat:" + room)
        except Exception:                                                    # noqa: BLE001 (a page that is not told still asks again within the minute)
            pass
