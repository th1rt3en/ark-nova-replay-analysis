"""Tournaments, series and tournament matches (docs/casting_plan.md, section 4): the rules. The documents live in a `DocStore` (`tournaments/store.py`).

- Only an admin creates, edits or cancels; an admin who plays in a match or series has no admin rights over it (security review S1).
- A match is one game between two accounts. Its time is optional and needs both players' confirmation, whoever set it (an admin's time starts unconfirmed); a missed time
  changes nothing: the match stays open.
- The game starts when both players are Ready (a Ready lapses after READY_SECONDS without a renewal from the player's page). It is always rated. Who plays first: the
  tournament's `first_player` (random by default) or the admin's choice for the match; in a series the players alternate. A true tie goes to the player who went second.
- A series (Bo1 / Bo2 / Bo3 / Bo5 / Bo7) creates its matches at once; a match opens when the one before it ends; Bo2 plays both games, the others stop at the wins needed.
- When the table ends (`on_game_end`, a `LiveService` end hook) the match keeps its result; a game abandoned by agreement opens the match again.
"""
import secrets
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from ark_nova.engine import custom_map, gamestats, map_select
from ark_nova.live import clock as tc
from ark_nova.tournaments.store import DocStore

READY_SECONDS = 120                     # a Ready the page has not renewed for this long has lapsed (the page renews it every 30 s)
STARTING_SECONDS = 60                   # a start that did not finish (a crash between the steps) is given up after this long
FORMATS = {"Bo1": (1, 1), "Bo2": (2, None), "Bo3": (3, 2), "Bo5": (5, 3), "Bo7": (7, 4)}          # format -> (games, wins needed; None: every game is played)
SETTING_KEYS = ("game_mode", "time_control", "marine_worlds", "map_options", "peaceful", "first_player")
OLD_SETTING_KEYS = ("bdw_maps",)            # taken and folded into map_options.bdw (the BDW maps became a map pack)
FIRST_PLAYER = ("random", "player_a")
MAX_TEXT = 80


class TournamentError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


FORBIDDEN = TournamentError(403, "forbidden", "You may not do that.")


def _text(v, field: str, required: bool = False) -> str:
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise TournamentError(422, "bad_" + field, f"Give the {field}.")
        return ""
    if not isinstance(v, str) or len(v.strip()) > MAX_TEXT:
        raise TournamentError(422, "bad_" + field, f"The {field} is text of at most {MAX_TEXT} characters.")
    return v.strip()


def check_settings(raw) -> dict:
    """The game options of a tournament / series / match (only the ones given; the later ones override the earlier ones)."""
    if raw is None:
        return {}
    if not isinstance(raw, dict) or set(raw) - set(SETTING_KEYS) - set(OLD_SETTING_KEYS):
        raise TournamentError(422, "bad_settings", f"The settings may hold {', '.join(SETTING_KEYS)}.")
    out = {}
    if "game_mode" in raw and raw["game_mode"] is not None:
        if raw["game_mode"] not in map_select.MODES or raw["game_mode"] == custom_map.MODE:
            raise TournamentError(422, "bad_settings", "That game mode cannot be played in a tournament.")
        out["game_mode"] = raw["game_mode"]
    if "time_control" in raw and raw["time_control"] is not None:
        try:
            tc.create(raw["time_control"])
        except tc.ClockError as e:
            raise TournamentError(422, "bad_settings", str(e))
        out["time_control"] = raw["time_control"]
    for k in ("marine_worlds", "peaceful"):
        if raw.get(k) is not None:
            out[k] = bool(raw[k])
    if raw.get("map_options") is not None or raw.get("bdw_maps"):
        out["map_options"] = map_select.normalize(raw.get("map_options"), bool(raw.get("bdw_maps"))) or {}
    if "first_player" in raw and raw["first_player"] is not None:
        if raw["first_player"] not in FIRST_PLAYER:
            raise TournamentError(422, "bad_settings", "first_player is random or player_a.")
        out["first_player"] = raw["first_player"]
    return out


def _iso_time(v) -> Optional[str]:
    """A match time from the page: ISO 8601 with a zone, stored in UTC; None clears it."""
    if v in (None, ""):
        return None
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise TournamentError(422, "bad_time", "The time must be ISO 8601 with a time zone.")
    if t.tzinfo is None:
        raise TournamentError(422, "bad_time", "The time must carry its time zone.")
    return t.astimezone(timezone.utc).isoformat(timespec="minutes")


class MatchService:
    def __init__(self, docs: DocStore, accounts_store, roles, live=None, notify: Optional[Callable[[str, dict], None]] = None, clock: Optional[Callable[[], float]] = None):
        self.docs, self.accounts, self.roles, self.live = docs, accounts_store, roles, live
        self.notify = notify                                               # (account id, notice) -> None: the one-shot notices of the pages
        self.clock = clock or time.time
        self.casters = None                                                # the caster registrations (`tournaments/casters.py` CasterService sets itself here)
        if live is not None:
            live.end_hooks.append(self.on_game_end)

    # ---- helpers --------------------------------------------------------------------------------------------------------------------------
    def casters_of(self, match: dict) -> list:
        """The approved casters of a match (account ids): they get the match's notices."""
        return self.casters.approved_of(match) if self.casters is not None else []

    def _now_iso(self) -> str:
        return datetime.fromtimestamp(self.clock(), timezone.utc).isoformat()

    def _ms(self) -> int:
        return int(self.clock() * 1000)

    def _tell(self, account_ids, notice: dict) -> None:
        if self.notify is None:
            return
        for a in dict.fromkeys(x for x in account_ids if x):
            try:
                self.notify(a, notice)
            except Exception:                                             # noqa: BLE001 (a notice that cannot be sent changes nothing)
                pass

    def _admin(self, acc):
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        if not self.roles.has(acc, "admin"):
            raise FORBIDDEN
        return acc

    @staticmethod
    def _not_own(acc, doc: dict) -> None:
        if acc.id in (doc.get("account_a"), doc.get("account_b")):
            raise TournamentError(403, "own_match", "An admin who plays in a match or series has no admin rights over it: ask another admin.")

    def _account(self, who) -> dict:
        from ark_nova.accounts.service import lookup_name
        acc = None
        if isinstance(who, str) and who.strip():
            acc = self.accounts.by_id(who.strip()) or self.accounts.by_username(lookup_name(who))
        if acc is None or acc.deleted_at:
            raise TournamentError(404, "no_account", f"No such account: {who}.")
        return acc

    def _get(self, kind: str, doc_id) -> tuple[dict, int]:
        hit = self.docs.get(kind, doc_id) if isinstance(doc_id, str) else None
        if hit is None:
            raise TournamentError(404, "no_" + kind, f"No such {kind}.")
        return hit

    def _update(self, kind: str, doc_id: str, change: Callable[[dict], Optional[dict]], tries: int = 8) -> dict:
        """Reads the document, lets `change` make the new one (or raise, or return None: nothing to write) and writes it if nobody wrote meanwhile; else reads again."""
        for _ in range(tries):
            doc, ver = self._get(kind, doc_id)
            new = change(dict(doc))
            if new is None:
                return doc
            if self.docs.put(kind, doc_id, new, ver, self._now_iso()) is not None:
                return new
        raise TournamentError(409, "busy", "The match kept changing: try again.")

    def _side(self, match: dict, acc) -> Optional[str]:
        return "a" if acc is not None and acc.id == match["account_a"] else "b" if acc is not None and acc.id == match["account_b"] else None

    def _names(self, ids) -> dict:
        ids = sorted({i for i in ids if i})
        return self.accounts.usernames(ids) if ids else {}

    # ---- tournaments --------------------------------------------------------------------------------------------------------------------
    def create_tournament(self, acc, name, settings=None) -> dict:
        self._admin(acc)
        doc = {"id": self.docs.next_id("tournament"), "name": _text(name, "name", True), "settings": check_settings(settings), "created_by": acc.id, "created_at": self._now_iso()}
        self.docs.put("tournament", doc["id"], doc, 0, doc["created_at"])
        return doc

    def edit_tournament(self, acc, tournament_id, name=None, settings=None) -> dict:
        self._admin(acc)

        def change(t):
            if name is not None:
                t["name"] = _text(name, "name", True)
            if settings is not None:
                t["settings"] = check_settings(settings)
            return t
        return self._update("tournament", tournament_id, change)

    def tournaments(self) -> list[dict]:
        return [d for d, _ in self.docs.list("tournament")]

    # ---- matches and series: creating, editing ------------------------------------------------------------------------------------------
    def _pair(self, a, b) -> tuple:
        pa, pb = self._account(a), self._account(b)
        if pa.id == pb.id:
            raise TournamentError(422, "same_player", "The two players must be two different accounts.")
        return pa, pb

    def _new_match(self, acc, tournament_id: str, pa, pb, label: str, settings: dict, first, series_id=None, game_no=None, status="open") -> dict:
        if first not in (None, "a", "b"):
            raise TournamentError(422, "bad_first", "first is a, b or empty (the tournament's rule).")
        doc = {"id": self.docs.next_id("match"), "tournament_id": tournament_id, "series_id": series_id, "game_no": game_no, "label": label, "account_a": pa.id, "account_b": pb.id,
               "settings": settings, "first": first, "match_time": None, "time_set_by": None, "time_confirmed": {"a": False, "b": False}, "status": status, "game_id": None,
               "seat0": None, "ready": {}, "starting_at": None, "result": None, "games": [], "created_by": acc.id, "created_at": self._now_iso()}
        self.docs.put("match", doc["id"], doc, 0, doc["created_at"])
        return doc

    def create_match(self, acc, tournament_id, a, b, label=None, settings=None, first=None) -> dict:
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        pa, pb = self._pair(a, b)
        if acc.id in (pa.id, pb.id):
            raise TournamentError(403, "own_match", "An admin cannot create a match they play in: ask another admin.")
        m = self._new_match(acc, t["id"], pa, pb, _text(label, "label"), check_settings(settings), first)
        self._tell([pa.id, pb.id], {"type": "match_created", "match": m["id"], "message": f"New tournament match {m['id']} ({t['name']}): {pa.username} against {pb.username}. Open /match?id={m['id']}"})
        return self.view(m["id"], acc)

    def create_series(self, acc, tournament_id, a, b, fmt, label=None, settings=None) -> dict:
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        if fmt not in FORMATS:
            raise TournamentError(422, "bad_format", f"The format is one of {', '.join(FORMATS)}.")
        pa, pb = self._pair(a, b)
        if acc.id in (pa.id, pb.id):
            raise TournamentError(403, "own_match", "An admin cannot create a series they play in: ask another admin.")
        games, _ = FORMATS[fmt]
        sid = self.docs.next_id("series")
        sset, lab = check_settings(settings), _text(label, "label")
        ids = [self._new_match(acc, t["id"], pa, pb, lab, {}, None, sid, n, "open" if n == 1 else "waiting")["id"] for n in range(1, games + 1)]
        doc = {"id": sid, "tournament_id": t["id"], "label": lab, "account_a": pa.id, "account_b": pb.id, "format": fmt, "settings": sset, "status": "open",
               "score": {"a": 0, "b": 0}, "winner": None, "match_ids": ids, "created_by": acc.id, "created_at": self._now_iso()}
        self.docs.put("series", sid, doc, 0, doc["created_at"])
        self._tell([pa.id, pb.id], {"type": "series_created", "series": sid, "message": f"New tournament series {sid} ({t['name']}, {fmt}): {pa.username} against {pb.username}. Game 1 is {ids[0]}: open /match?id={ids[0]}"})
        return self.series_view(sid)

    def edit_match(self, acc, match_id, label=None, settings=None, first=None, a=None, b=None) -> dict:
        """Label, settings, the first player and the players, before the game starts. A player who is replaced is told; the casters who are now a player lose their registration (C3)."""
        self._admin(acc)
        pa_pb = self._pair(a, b) if (a is not None or b is not None) else None
        told = {}

        def change(m):
            self._not_own(acc, m)
            if m["status"] not in ("open", "waiting"):
                raise TournamentError(409, "started", "This match has started or ended.")
            if label is not None:
                m["label"] = _text(label, "label")
            if settings is not None:
                m["settings"] = check_settings(settings)
            if first is not None:
                if first not in ("", "a", "b"):
                    raise TournamentError(422, "bad_first", "first is a, b or empty (the tournament's rule).")
                m["first"] = first or None
            if pa_pb is not None:
                if m.get("series_id"):
                    raise TournamentError(409, "in_series", "The players of a series are changed on the series.")
                if acc.id in (pa_pb[0].id, pa_pb[1].id):
                    raise TournamentError(403, "own_match", "An admin cannot put themselves in a match.")
                told["gone"] = [x for x in (m["account_a"], m["account_b"]) if x not in (pa_pb[0].id, pa_pb[1].id)]
                m["account_a"], m["account_b"] = pa_pb[0].id, pa_pb[1].id
                m["time_confirmed"] = {"a": False, "b": False}
                m["ready"] = {}
            return m
        m = self._update("match", match_id, change)
        if told.get("gone"):
            if self.casters is not None:
                self.casters.players_changed(m, acc.id)
            self._tell(told["gone"], {"type": "match_removed", "match": m["id"], "message": f"You are no longer a player of the tournament match {m['id']}."})
            self._tell([m["account_a"], m["account_b"]], {"type": "match_created", "match": m["id"], "message": f"You are a player of the tournament match {m['id']}: open /match?id={m['id']}"})
        return self.view(m["id"], acc)

    def cancel(self, acc, kind: str, doc_id) -> dict:
        """An admin cancels a match (not started) or a series (with its matches that have not started)."""
        self._admin(acc)
        if kind == "series":
            s, _ = self._get("series", doc_id)
            self._not_own(acc, s)
            for mid in s["match_ids"]:
                self._update("match", mid, lambda m: {**m, "status": "cancelled"} if m["status"] in ("open", "waiting") else None)
            self._update("series", doc_id, lambda x: {**x, "status": "cancelled"} if x["status"] == "open" else None)
            self._tell([s["account_a"], s["account_b"]], {"type": "series_cancelled", "series": doc_id, "message": f"The tournament series {doc_id} was cancelled."})
            return self.series_view(doc_id)

        def change(m):
            self._not_own(acc, m)
            if m["status"] not in ("open", "waiting"):
                raise TournamentError(409, "started", "This match has started or ended.")
            if m.get("series_id"):
                raise TournamentError(409, "in_series", "A match of a series is cancelled with its series.")
            return {**m, "status": "cancelled"}
        m = self._update("match", doc_id, change)
        self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_cancelled", "match": m["id"], "message": f"The tournament match {m['id']} was cancelled."})
        return self.view(m["id"], acc)

    def reset(self, acc, match_id) -> dict:
        """An admin opens a match again whose game broke (the table ended in an error) or never got going: the old game stays in `games`."""
        self._admin(acc)

        def change(m):
            self._not_own(acc, m)
            if m["status"] not in ("started", "starting"):
                raise TournamentError(409, "not_started", "Only a started match can be opened again.")
            if m["game_id"]:
                m["games"] = [*m["games"], {"game_id": m["game_id"], "status": "reset"}]
            return {**m, "status": "open", "game_id": None, "seat0": None, "ready": {}, "starting_at": None}
        self._update("match", match_id, change)
        return self.view(match_id, acc)

    # ---- the match time: set by an admin or a player, agreed when both players confirmed it -----------------------------------------------
    def set_time(self, acc, match_id, when) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        at = _iso_time(when)

        def change(m):
            side = self._side(m, acc)
            if side is None:
                self._admin(acc)
                self._not_own(acc, m)
            if m["status"] not in ("open", "waiting"):
                raise TournamentError(409, "started", "This match has started or ended.")
            m["match_time"], m["time_set_by"] = at, acc.id
            m["time_confirmed"] = {"a": side == "a" and at is not None, "b": side == "b" and at is not None}
            return m
        m = self._update("match", match_id, change)
        self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_time", "match": m["id"], "time": m["match_time"], "agreed": False,
                                                                      "message": f"{acc.username} proposed a time for {m['id']}: {{time}}. Confirm it on /match?id={m['id']}" if m["match_time"] else f"The time of {m['id']} was cleared."})
        return self.view(match_id, acc)

    def confirm_time(self, acc, match_id, when) -> dict:
        """A player confirms the time shown to them (`when` must be it, so a time changed meanwhile is not confirmed by mistake)."""
        at = _iso_time(when)

        def change(m):
            side = self._side(m, acc)
            if side is None:
                raise FORBIDDEN
            if m["match_time"] is None or m["match_time"] != at:
                raise TournamentError(409, "time_changed", "The time has changed: look at it again.")
            if m["time_confirmed"][side]:
                return None
            m["time_confirmed"] = {**m["time_confirmed"], side: True}
            return m
        m = self._update("match", match_id, change)
        if all(m["time_confirmed"].values()):
            self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_time", "match": m["id"], "time": m["match_time"], "agreed": True, "message": f"The time of {m['id']} is agreed: {{time}}."})
        return self.view(match_id, acc)

    # ---- playing: Ready, the start -------------------------------------------------------------------------------------------------------
    def _fresh_ready(self, m: dict, side: str) -> bool:
        return self._ms() - int(m["ready"].get(side) or 0) <= READY_SECONDS * 1000

    def _settings_of(self, m: dict) -> dict:
        t = (self.docs.get("tournament", m["tournament_id"]) or ({}, 0))[0]
        s = (self.docs.get("series", m["series_id"]) or ({}, 0))[0] if m.get("series_id") else {}
        return {**(t.get("settings") or {}), **(s.get("settings") or {}), **(m.get("settings") or {})}

    def _first_side(self, m: dict, settings: dict) -> str:
        """Who goes first: the admin's choice for the match, else (a match of a series after the first) the one who went second in the game before, else the tournament's rule."""
        if m.get("first") in ("a", "b"):
            return m["first"]
        if m.get("series_id") and (m.get("game_no") or 1) > 1:
            s, _ = self._get("series", m["series_id"])
            prev = self.docs.get("match", s["match_ids"][m["game_no"] - 2])
            if prev and prev[0].get("seat0") in ("a", "b"):
                return "b" if prev[0]["seat0"] == "a" else "a"
        return "a" if settings.get("first_player") == "player_a" else ("a" if secrets.randbelow(2) == 0 else "b")

    def ready(self, acc, match_id, on: bool = True) -> dict:
        """The player is ready (the page renews it every 30 s) or not any more. When both are ready the game is made: the answer then carries `game_id` and the page goes to play.html."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        first_ready, mine = {}, {}

        def change(m):
            mine.pop("start", None)
            side = self._side(m, acc)
            if side is None:
                raise FORBIDDEN
            if m["status"] == "starting" and self._ms() - int(m.get("starting_at") or 0) > STARTING_SECONDS * 1000:
                m["status"], m["starting_at"] = "open", None                   # (a start that never finished)
            if m["status"] != "open":
                if m["status"] in ("starting", "started"):
                    return None
                raise TournamentError(409, "not_open", "This match cannot be played now.")
            other = "b" if side == "a" else "a"
            if not on:
                m["ready"] = {k: v for k, v in m["ready"].items() if k != side}
                return m
            first_ready["now"] = not self._fresh_ready(m, side) and not self._fresh_ready(m, other)
            m["ready"] = {**m["ready"], side: self._ms()}
            if self._fresh_ready(m, other):
                m["status"], m["starting_at"] = "starting", self._ms()
                mine["start"] = True                                       # (only the request whose write moved the match to `starting` makes the game)
            return m
        m = self._update("match", match_id, change)
        if first_ready.get("now"):
            side = self._side(m, acc)
            self._tell([m["account_b" if side == "a" else "account_a"], *self.casters_of(m)], {"type": "match_ready", "match": m["id"], "message": f"{acc.username} is ready to play {m['id']}: open /match?id={m['id']}"})
        if mine.get("start") and self.live is not None:
            m = self._start(m)
        return self.view(match_id, acc)

    def _start(self, m: dict) -> dict:
        settings = self._settings_of(m)
        first = self._first_side(m, settings)
        seat_ids = [m["account_a"], m["account_b"]] if first == "a" else [m["account_b"], m["account_a"]]
        accs = [self.accounts.by_id(i) for i in seat_ids]
        t = (self.docs.get("tournament", m["tournament_id"]) or ({}, 0))[0]
        try:
            made = self.live.create(marine_worlds=bool(settings.get("marine_worlds")), game_mode=settings.get("game_mode"), time_control=settings.get("time_control"),
                                    rated=True, account=accs[0], seat_accounts=seat_ids, peaceful=bool(settings.get("peaceful")), bdw_maps=bool(settings.get("bdw_maps")), map_options=settings.get("map_options"),
                                    tournament={"match_id": m["id"], "tournament_id": m["tournament_id"], "tournament_name": t.get("name", ""), "series_id": m.get("series_id"),
                                                "game_no": m.get("game_no"), "tie_to_second": True})
            for seat, a in enumerate(accs):
                self.live.join(made["game_id"], made["tokens"][seat], a.username, a)
        except Exception:
            self._update("match", m["id"], lambda x: {**x, "status": "open", "starting_at": None, "ready": {}} if x["status"] == "starting" else None)
            raise
        m = self._update("match", m["id"], lambda x: {**x, "status": "started", "game_id": made["game_id"], "seat0": first, "ready": {}, "starting_at": None})
        self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_started", "match": m["id"], "game": made["game_id"], "message": f"{m['id']} has started: table {made['game_id']}."})
        return m

    # ---- the end of a game -----------------------------------------------------------------------------------------------------------
    def on_game_end(self, game_id: str, kept: dict, status: str, state) -> None:
        """A `LiveService` end hook: the match of the table keeps the result (or opens again after an abandoned game). Safe to repeat: only a started match with this game changes."""
        info = (kept.get("config") or {}).get("tournament") or {}
        mid = info.get("match_id")
        if not mid or self.docs.get("match", mid) is None:
            return
        if status == "abandoned":
            def reopen(m):
                if m["status"] != "started" or m["game_id"] != game_id:
                    return None
                return {**m, "status": "open", "games": [*m["games"], {"game_id": game_id, "status": "abandoned"}], "game_id": None, "seat0": None, "ready": {}}
            m = self._update("match", mid, reopen)
            self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_reopened", "match": mid, "game": game_id, "message": f"The game of {mid} was abandoned: the match can be played again."})
            return
        if status not in ("finished", "conceded"):
            return                                                         # (a table in error: an admin opens the match again with `reset`)
        result = self._result(mid, game_id, kept, status, state)

        def finish(m):
            if m["status"] != "started" or m["game_id"] != game_id:
                return None
            return {**m, "status": "finished", "result": result}
        m = self._update("match", mid, finish)
        if m.get("result") is result:
            self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_finished", "match": mid, "game": game_id, "message": f"{mid} has ended."})
            if m.get("series_id"):
                self._advance_series(m)

    def _result(self, mid: str, game_id: str, kept: dict, status: str, state) -> dict:
        """The match's result in playing order (players[0] went first), with what the reports need (docs/casting_plan.md 4.4): maps and turns per player."""
        cfg = kept.get("config") or {}
        info = cfg.get("tournament") or {}
        res = state.result
        ids = [cfg.get("account_0"), cfg.get("account_1")]
        names = self._names(ids)
        try:
            per = gamestats.final(state)
        except Exception:                                                  # noqa: BLE001
            per = [{}, {}]
        won = self.live.winner_seat(cfg, res) if self.live is not None else (res.winner if res else None)
        if res is not None and res.conceded is not None:
            outcome = "overtime" if "overtime" in str(kept.get("end_reason") or "") else "conceded"
        elif res is not None and res.winner is None:
            outcome = "true_tie"
        else:
            outcome = "points"
        players = []
        for seat in (0, 1):
            p = state.players[seat]
            players.append({"account_id": ids[seat], "username": names.get(ids[seat], ids[seat]), "score": res.scores[seat] if res else None, "map": str(p.map_id),
                            "turns": (per[seat] or {}).get("turns") if isinstance(per, list) and seat < len(per) else None})
        return {"match_id": mid, "series_id": info.get("series_id"), "game_no": info.get("game_no"), "tournament_id": info.get("tournament_id"), "tournament_name": info.get("tournament_name"),
                "game_id": game_id, "players": players, "winner": won, "outcome": outcome, "replay_url": f"/observation-tower?table={game_id}",
                "ended_at": kept.get("ended_at"), "recorded_at": self._now_iso()}

    def _advance_series(self, m: dict) -> None:
        sid = m["series_id"]
        winner_side = None
        r = m["result"]
        if r and r.get("winner") is not None:
            winner_account = r["players"][r["winner"]]["account_id"]
            winner_side = "a" if winner_account == m["account_a"] else "b"
        nxt = {}

        def change(s):
            if m["id"] in (s.get("counted") or []) or s["status"] != "open":
                return None
            s["counted"] = [*(s.get("counted") or []), m["id"]]
            if winner_side:
                s["score"] = {**s["score"], winner_side: s["score"][winner_side] + 1}
            games, need = FORMATS[s["format"]]
            played = len(s["counted"])
            decided = (need is not None and max(s["score"].values()) >= need) or played >= games
            if decided:
                s["status"] = "finished"
                sa, sb = s["score"]["a"], s["score"]["b"]
                s["winner"] = "a" if sa > sb else "b" if sb > sa else "draw"
            else:
                nxt["id"] = s["match_ids"][played]
            return s
        s = self._update("series", sid, change)
        if s["status"] == "finished":
            for mid in s["match_ids"]:
                self._update("match", mid, lambda x: {**x, "status": "not_needed"} if x["status"] == "waiting" else None)
            self._tell([s["account_a"], s["account_b"]], {"type": "series_finished", "series": sid, "message": f"The series {sid} has ended {s['score']['a']}-{s['score']['b']}."})
        elif nxt.get("id"):
            n = self._update("match", nxt["id"], lambda x: {**x, "status": "open"} if x["status"] == "waiting" else None)
            self._tell([n["account_a"], n["account_b"], *self.casters_of(n)], {"type": "match_open", "match": n["id"], "message": f"Game {n['game_no']} of the series {sid} can be played: open /match?id={n['id']}"})

    # ---- reading ---------------------------------------------------------------------------------------------------------------------------
    def view(self, match_id, acc=None) -> dict:
        """What the match page shows (public: nothing in it is secret), with what the viewer may do."""
        m, _ = self._get("match", match_id)
        t = (self.docs.get("tournament", m["tournament_id"]) or ({}, 0))[0]
        s = (self.docs.get("series", m["series_id"]) or ({}, 0))[0] if m.get("series_id") else None
        names = self._names([m["account_a"], m["account_b"]])
        side = self._side(m, acc)
        is_admin = acc is not None and self.roles.has(acc, "admin") and side is None
        ready = {k: self._fresh_ready(m, k) for k in ("a", "b")} if m["status"] == "open" else {"a": False, "b": False}
        settings = self._settings_of(m)
        return {"id": m["id"], "tournament": {"id": t.get("id"), "name": t.get("name")}, "label": m["label"], "status": m["status"],
                "series": {"id": s["id"], "format": s["format"], "game_no": m["game_no"], "score": s["score"], "status": s["status"]} if s else None,
                "players": {"a": {"id": m["account_a"], "username": names.get(m["account_a"], m["account_a"])}, "b": {"id": m["account_b"], "username": names.get(m["account_b"], m["account_b"])}},
                "settings": settings, "first": m.get("first"), "seat0": m.get("seat0"),
                "time": {"at": m["match_time"], "set_by": m["time_set_by"], "confirmed": m["time_confirmed"], "agreed": bool(m["match_time"]) and all(m["time_confirmed"].values())},
                "ready": ready, "game_id": m["game_id"], "result": m["result"], "games": m["games"],
                "casters": self.casters.signed_up(m, acc) if self.casters is not None else None,
                "you": {"side": side, "admin": is_admin, "can_ready": side is not None and m["status"] == "open", "can_set_time": (side is not None or is_admin) and m["status"] in ("open", "waiting")}}

    def series_view(self, series_id) -> dict:
        s, _ = self._get("series", series_id)
        return {**{k: v for k, v in s.items() if k != "counted"}, "matches": [self.view(mid) for mid in s["match_ids"]]}

    def mine(self, acc) -> list[dict]:
        """The open and coming matches of a player (the profile and the match list)."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        return [self.view(d["id"], acc) for d, _ in self.docs.list("match", account=acc.id) if d["status"] in ("open", "waiting", "starting", "started")]

    def of_tournament(self, tournament_id) -> dict:
        t, _ = self._get("tournament", tournament_id)
        return {"tournament": t, "series": [self.series_view(d["id"]) for d, _ in self.docs.list("series", tournament_id=t["id"])],
                "matches": [self.view(d["id"]) for d, _ in self.docs.list("match", tournament_id=t["id"]) if not d.get("series_id")]}

    def results(self, acc, tournament_id) -> dict:
        """The stored results of a tournament (admins): every finished match in playing order and every decided series (docs/casting_plan.md 4.4; the reports are built elsewhere)."""
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        return {"tournament": {"id": t["id"], "name": t["name"]},
                "matches": [d["result"] for d, _ in self.docs.list("match", tournament_id=t["id"]) if d["status"] == "finished" and d.get("result")],
                "series": [{"series_id": d["id"], "format": d["format"], "players": {"a": d["account_a"], "b": d["account_b"]}, "score": d["score"], "winner": d["winner"], "match_ids": d["match_ids"]}
                           for d, _ in self.docs.list("series", tournament_id=t["id"]) if d["status"] == "finished"]}
