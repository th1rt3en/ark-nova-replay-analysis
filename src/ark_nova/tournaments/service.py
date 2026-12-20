"""Tournaments, series and tournament matches (docs/casting_plan.md, section 4): the rules. The documents live in a `DocStore` (`tournaments/store.py`).

- Only an admin creates, edits or cancels; an admin who plays in a match or series has no admin rights over it (security review S1).
- A match is one game between two accounts. Its time is optional and needs both players' confirmation, whoever set it (an admin's time starts unconfirmed); a missed time
  changes nothing: the match stays open.
- The game starts when both players are Ready (a Ready lapses after READY_SECONDS without a renewal from the player's page). It is always rated. Who plays first: the
  tournament's `first_player` (random by default) or the admin's choice for the match; in a series the players alternate. A true tie goes to the player who went second.
- A series (Bo1 / Bo2 / Bo3 / Bo5 / Bo7) creates its matches at once; a match opens when the one before it ends; Bo2 plays both games, the others stop at the wins needed.
- When the table ends (`on_game_end`, a `LiveService` end hook) the match keeps its result; a game abandoned by agreement opens the match again.

The revamp (docs/tournament_revamp_plan.md, T0 / T1): a tournament has entrants (TE) and stages (TG, with rounds); a series belongs to a stage and a round, has a format
(`model.series_spec`: games, wins needed, per-game scoring, a head start), settings per game (`games`, with a coin flip that nobody sees before the game before it ends) and
slots that can wait for the winner / loser of another series. Every admin change is in the audit log (TA). A tournament of the first system has no stages: it is read as one
manual stage.

T2: a series can have a map procedure (`tournaments/mapproc.py`: fixed, random mirror / each, Sydney, Darwin, free pick, admin). It runs before each game's table is made,
off the clock: the game waits (`ready` refuses) until its maps are known, and its table is made on them (`LiveService.create(maps=...)`). The blind picks are secret until both
are in, from everyone (admins too). An admin can make a step for a player or set the maps of a game that has not started (both in the audit log).

T3 / T4: a generated stage is drawn once (`draw_stage`, `tournaments/brackets.py`). A round robin / league has standings (`standings`, `tournaments/standings.py`), computed
from the finished series every time (never stored). The stages after it take their players from them: a playoff (top N), a determination match (two places of every
table), a tiebreak stage (the ties that the chain sends to a tiebreak match) and any stage with `sources`. The coin of the standings is a secret of the stage's draw.

T5 (plan sections 8 and 10): a series' score is recomputed from its games (`_recompute_series`), so an admin can set or void a game (`override_game`), set a series
(`override_series`, a walkover), disqualify or withdraw a player (`remove_player`: a running game is ended without a rating, the unplayed series are walkovers, the played
ones are kept or annulled as the admin says), put a reserve in (`replace_player`) or draw a stage again (`redraw_stage`). A changed result moves on to the series that wait
for it while they have not started; a started one is marked `affected` and the admin keeps it or plays it again (`resolve_affected`); nothing chains by itself. Deadlines
per round or per series; `overdue` lists what is behind; `tick` (the Worker's hourly cron) sends the reminders once each. Ratings always follow the games as played.
"""
import copy
import random
import secrets
import threading
from contextlib import contextmanager
import time
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from ark_nova.engine import custom_map, gamestats, map_select, ruleset
from ark_nova.live import clock as tc
from ark_nova.live import colors as lifecolors
from ark_nova.tournaments import bgaplay, brackets, mapproc, model, seeding, standings, templates, timeslots
from ark_nova.tournaments.store import DocStore

READY_SECONDS = 120                     # a Ready the page has not renewed for this long has lapsed (the page renews it every 30 s)
STARTING_SECONDS = 60                   # a start that did not finish (a crash between the steps) is given up after this long
FORMATS = model.OLD_FORMATS                 # format -> (games, wins needed; None: every game is played); a format can also be a spec (model.series_spec)
SETTING_KEYS = ("game_mode", "time_control", "marine_worlds", "map_options", "peaceful", "first_player", "rules", "policies", "venue")
POLICIES = {"true_tie": ("second", "draw"), "time_out": ("claim", "claim_or_replay")}     # (section 9 of the plan; the first is the default)      # (no `rated`: every tournament game is rated, owner 2026-12-17)
OLD_SETTING_KEYS = ("bdw_maps",)            # taken and folded into map_options.bdw (the BDW maps became a map pack)
FIRST_PLAYER = ("random", "player_a", "white")      # white: the series' White (the map procedure's `white` rule) goes first in game 1
MAX_TEXT = 80
SimpleAcc = lambda account_id: SimpleNamespace(id=account_id)          # noqa: E731  (who made a document, for `_new_match`)


STAGE_NAMES = {"round_robin": "Round robin", "league": "League", "single_elim": "Single elimination", "double_elim": "Double elimination", "playoff": "Playoff",
               "determination": "Determination", "tiebreak": "Tiebreak"}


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


def check_settings(raw, allow_coin: bool = False) -> dict:
    """The game options of a tournament / stage / round / series / game (only the ones given; the later ones override the earlier ones). `allow_coin`: the settings of one game
    of a series, where `marine_worlds` may be "coin" (drawn when the series is made, shown when the game before it ends)."""
    if raw is None:
        return {}
    if not isinstance(raw, dict) or set(raw) - set(SETTING_KEYS) - set(OLD_SETTING_KEYS):
        raise TournamentError(422, "bad_settings", f"The settings may hold {', '.join(SETTING_KEYS)}.")
    out = {}
    if "game_mode" in raw and raw["game_mode"] is not None:
        if raw["game_mode"] not in map_select.MODES or raw["game_mode"] == custom_map.MODE:
            raise TournamentError(422, "bad_settings", "That game mode cannot be played in a tournament.")
        out["game_mode"] = raw["game_mode"]
    if raw.get("time_control") == tc.NONE:
        out["time_control"] = tc.NONE                                    # (an untimed game: no clocks)
    elif "time_control" in raw and raw["time_control"] is not None:
        try:
            tc.create(raw["time_control"])
        except tc.ClockError as e:
            raise TournamentError(422, "bad_settings", str(e))
        out["time_control"] = raw["time_control"]
    if allow_coin and raw.get("marine_worlds") == "coin":
        out["marine_worlds"] = "coin"
    elif raw.get("marine_worlds") is not None:
        if not isinstance(raw["marine_worlds"], bool):
            raise TournamentError(422, "bad_settings", "marine_worlds is true or false" + (' or "coin"' if allow_coin else " (a coin flip is set for one game of a series)") + ".")
        out["marine_worlds"] = raw["marine_worlds"]
    if raw.get("peaceful") is not None:
        if not isinstance(raw["peaceful"], bool):
            raise TournamentError(422, "bad_settings", "peaceful is true or false.")
        out["peaceful"] = raw["peaceful"]
    if raw.get("map_options") is not None or raw.get("bdw_maps"):
        out["map_options"] = map_select.normalize(raw.get("map_options"), bool(raw.get("bdw_maps"))) or {}
    if raw.get("policies") is not None:
        pol = raw["policies"]
        if not isinstance(pol, dict) or set(pol) - set(POLICIES) or any(pol[k] not in POLICIES[k] for k in pol):
            raise TournamentError(422, "bad_settings", "policies is {" + ", ".join(f"{k}: {' | '.join(v)}" for k, v in POLICIES.items()) + "}.")
        out["policies"] = {k: v for k, v in pol.items() if v != POLICIES[k][0]}
    if raw.get("rules") is not None:
        try:
            out["rules"] = ruleset.normalize(raw["rules"])                  # (engine rule flags, e.g. {"upgrade_order": ["build"]}: aug_26's forced first upgrade)
        except ruleset.RulesetError as e:
            raise TournamentError(422, "bad_settings", e.message)
    if raw.get("venue") is not None:
        if raw["venue"] not in bgaplay.VENUES:
            raise TournamentError(422, "bad_settings", "venue is site (played here) or bga (played on Board Game Arena, the results reported here).")
        out["venue"] = raw["venue"]
    if "first_player" in raw and raw["first_player"] is not None:
        if raw["first_player"] not in FIRST_PLAYER:
            raise TournamentError(422, "bad_settings", "first_player is random, player_a or white.")
        out["first_player"] = raw["first_player"]
    return out


def _public_admin(o: Optional[dict]) -> Optional[dict]:
    """An admin's result as the pages show it: "set by an admin", the reason only when the admin ticked public (the audit log has it all)."""
    if not o:
        return None
    return {k: v for k, v in o.items() if k not in ("reason", "by")} | ({"reason": o["reason"]} if o.get("public") else {})


def _hours_between(a: str, b: str) -> float:
    """Hours from the ISO time `a` to `b`."""
    try:
        return (datetime.fromisoformat(b.replace("Z", "+00:00")) - datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds() / 3600
    except ValueError:
        return 0.0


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


def _model(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except model.ModelError as e:
        raise TournamentError(422, e.code, e.message) from None


def _proc(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except mapproc.ProcError as e:
        raise TournamentError(422 if e.code not in ("no_step", "wrong_step", "not_your_step") else 409, e.code, e.message) from None


class _ReadMemo:
    """The document store with a read memo for one big read (the tournament page, "my tournaments"): inside `reading()` every document is read from the store once and
    each `list` fills the memo, so a page of 56 series and 168 games makes a handful of store calls instead of ~1,300 (each one a round trip to D1 in production). Per
    thread (the routes run in a thread pool); a write drops the memo of the thread that writes. Hands out copies, so a caller that changes a document changes no other."""

    def __init__(self, docs):
        self._docs, self._local = docs, threading.local()
        self.generation = 0                                               # (+1 at every write of this process: the list page's cache, `MatchService._list_docs`, reads again)

    def __getattr__(self, name):
        return getattr(self._docs, name)

    def _memo(self):
        return getattr(self._local, "memo", None)

    @contextmanager
    def reading(self):
        if self._memo() is not None:                                      # (nested: the outer read keeps its memo)
            yield
            return
        self._local.memo, self._local.names = {}, {}
        try:
            yield
        finally:
            self._local.memo = self._local.names = None

    def get(self, kind, doc_id):
        memo = self._memo()
        if memo is None:
            return self._docs.get(kind, doc_id)
        if (kind, doc_id) not in memo:
            memo[(kind, doc_id)] = self._docs.get(kind, doc_id)
        return copy.deepcopy(memo[(kind, doc_id)])

    def list(self, kind, *args, **kw):
        memo = self._memo()
        if memo is None:
            return self._docs.list(kind, *args, **kw)
        key = ("list", kind, args, tuple(sorted(kw.items())))           # (the same list twice in one read: one store call)
        if key not in memo:
            rows = self._docs.list(kind, *args, **kw)
            for doc, ver in rows:
                memo[(kind, doc["id"])] = (doc, ver)
            memo[key] = rows
        return copy.deepcopy(memo[key])

    def put(self, kind, doc_id, *args, **kw):
        self.generation += 1
        if self._memo() is not None:
            self._local.memo.clear()
        try:
            return self._docs.put(kind, doc_id, *args, **kw)
        finally:
            self.generation += 1                                          # (again once it is written: a read that started in between is not kept)

    def put_new_many(self, *args, **kw):
        self.generation += 1
        if self._memo() is not None:
            self._local.memo.clear()
        try:
            return self._docs.put_new_many(*args, **kw)
        finally:
            self.generation += 1                                          # (again once it is written: a read that started in between is not kept)


class MatchService(bgaplay.BgaPlay, bgaplay.Circuits):
    def __init__(self, docs: DocStore, accounts_store, roles, live=None, notify: Optional[Callable[[str, dict], None]] = None, clock: Optional[Callable[[], float]] = None):
        self.docs, self.accounts, self.roles, self.live = _ReadMemo(docs), accounts_store, roles, live
        self.notify = notify                                               # (account id, notice) -> None: the one-shot notices of the pages
        self.clock = clock or time.time
        self.rand = random.SystemRandom()                                  # (the map draws: bans, random maps; tests may set a seeded Random)
        self.casters = None                                                # the caster registrations (`tournaments/casters.py` CasterService sets itself here)
        self.changed = None                                                # topic -> None: says on the pages' push hub that a match ("match:TM12") or a series ("series:TS7") changed
        self.bga_history = None                                            # (player ids, start, end) -> {id: {peak, current}}: `seeding.BigQueryEloHistory` when BigQuery is set up
        self.seasons = seeding.seasons                                     # () -> BGA's seasons
        if live is not None:
            live.end_hooks.append(self.on_game_end)

    # ---- helpers --------------------------------------------------------------------------------------------------------------------------
    def _cast_by(self, match: dict) -> list:
        """The approved casters of a match by name: public (owner 2026-12-17; who signed up and was not approved stays private)."""
        ids = self.casters_of(match)
        names = self._names(ids)
        return [names.get(i, i) for i in ids]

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
                if kind in ("match", "series") and self.changed is not None:  # (the match page listens instead of asking every few seconds)
                    try:
                        self.changed(f"{kind}:{doc_id}")
                    except Exception:                                     # noqa: BLE001 (a page that is not told asks again within the minute)
                        pass
                return new
        raise TournamentError(409, "busy", "The match kept changing: try again.")

    def _side(self, match: dict, acc) -> Optional[str]:
        return "a" if acc is not None and acc.id == match["account_a"] else "b" if acc is not None and acc.id == match["account_b"] else None

    def _names(self, ids) -> dict:
        ids = sorted({i for i in ids if i})
        known = getattr(self.docs._local, "names", None)                 # (inside `reading()`: each name is asked once)
        if known is None:
            got = self.accounts.usernames(ids) if ids else {}
        else:
            missing = [i for i in ids if i not in known]
            if missing:
                got = self.accounts.usernames(missing)
                known.update({i: got.get(i) for i in missing})
            got = {i: known[i] for i in ids if known.get(i) is not None}
        if len(got) < len(ids):                                            # (players without an account: the BGA names of the archived tournaments, bgaplay.py)
            guests = self._guest_names()
            got = {**{i: guests[i] for i in ids if i in guests}, **got}
        return got

    # ---- tournaments --------------------------------------------------------------------------------------------------------------------
    def create_tournament(self, acc, name, settings=None, registration=None) -> dict:
        self._admin(acc)
        doc = {"id": self.docs.next_id("tournament"), "name": _text(name, "name", True), "settings": check_settings(settings), "stage_ids": [],
               "registration": _model(model.check_registration, registration), "entries": {}, "created_by": acc.id, "created_at": self._now_iso()}
        self.docs.put("tournament", doc["id"], doc, 0, doc["created_at"])
        self._audit(acc, doc["id"], "tournament_created", doc["id"], {"name": doc["name"], "registration": doc["registration"]})
        return doc

    def edit_tournament(self, acc, tournament_id, name=None, settings=None, registration=None, reason=None) -> dict:
        """The name, the default settings, or how players sign up (`registration`: an extended / closed / reopened sign-up is in the audit log). `registration: false` = no sign-up."""
        self._admin(acc)
        reg = None if registration in (None, False) else _model(model.check_registration, registration)
        before = {}

        def change(t):
            before.update(name=t["name"], registration=t.get("registration"), settings=t.get("settings"))
            if name is not None:
                t["name"] = _text(name, "name", True)
            if settings is not None:
                t["settings"] = check_settings(settings)
            if registration is not None:
                t["registration"] = reg
            return t
        t = self._update("tournament", tournament_id, change)
        if registration is not None or name is not None:
            self._audit(acc, t["id"], "tournament_changed", t["id"], {"before": {k: before.get(k) for k in ("name", "registration")}, "after": {"name": t["name"], "registration": t.get("registration")}}, _text(reason, "reason"))
        if settings is not None and t.get("settings") != before.get("settings"):
            self._audit(acc, t["id"], "settings_changed", t["id"], {"before": before.get("settings"), "after": t.get("settings")}, _text(reason, "reason"))
        return t

    def tournaments(self) -> list[dict]:
        return [d for d, _ in self.docs.list("tournament")]

    LIST_SETTINGS = ("marine_worlds", "time_control", "game_mode", "map_options")

    LIST_TTL = 60.0                                     # (seconds the list page's documents are kept at most: a write of another process, the archive import, shows within this)

    def _list_docs(self) -> dict:
        """The documents the list page needs: every tournament (newest first) and, of the tournaments that are not archived, their stages, series and entrants. Kept in
        memory until this process writes any tournament document (`_ReadMemo.generation`; Cloud Run runs one instance, so every write of the site goes through it) or
        for LIST_TTL seconds; the rows, the viewer's own state and "Your series" are computed from it on every request (the clock matters for sign-up windows, deadlines,
        Ready). An archived tournament needs only its own document (its digest)."""
        hit = self.__dict__.get("_list_cache")
        gen, now = self.docs.generation, time.monotonic()
        if hit and hit["gen"] == gen and now - hit["at"] < self.LIST_TTL:
            return hit
        with self.docs.reading():
            tours = list(reversed(self.tournaments()))
            per = {}
            for t in tours:
                if t.get("archived"):
                    self.edition_digest(t)                                 # (made and stored once if it is missing: the next fill has it)
                    continue
                stages = {d["id"]: d for d, _ in self.docs.list("stage", tournament_id=t["id"], limit=1000)}
                per[t["id"]] = {"stages": [stages[x] for x in t.get("stage_ids") or [] if x in stages],
                                "series": [d for d, _ in self.docs.list("series", tournament_id=t["id"], limit=5000)],
                                "entrants": [d for d, _ in self.docs.list("entrant", tournament_id=t["id"], limit=5000)]}
        out = {"gen": gen, "at": now, "tours": tours, "per": per}
        self._list_cache = out
        return out

    def tournament_list(self, acc=None) -> list[dict]:
        """The tournaments with their sign-up (the viewer's own state in `you`), their stages (name, type, format), a few settings for the cards and the phase
        (`upcoming`: nothing drawn or played yet; `underway`; `finished`: every stage drawn and every series over), newest first."""
        c = self._list_docs()
        with self.docs.reading():
            return [self._archived_row(t) if t.get("archived") else self._list_row(t, acc, c["per"][t["id"]]) for t in c["tours"]]

    def list_page(self, acc=None) -> dict:
        """Everything the list page shows, in one answer: the tournament cards, the circuits' edition cards, and the viewer's own series ("Your series", logged in only).
        From `_list_docs` and the circuits' cache: a warm server makes no store call for it (only the viewer's open series read their matches)."""
        c = self._list_docs()
        with self.docs.reading():
            return {"tournaments": [self._archived_row(t) if t.get("archived") else self._list_row(t, acc, c["per"][t["id"]]) for t in c["tours"]],
                    "circuits": self.circuit_cards(c["tours"]), "mine": self._my_tournaments(acc) if acc is not None else None}

    def _archived_row(self, t: dict) -> dict:
        """An archived tournament never changes: its card comes from its stored digest (`edition_digest`, bgaplay.py)."""
        dg = self.edition_digest(t)
        return {"id": t["id"], "name": t["name"], "circuit": t.get("circuit"), "archived": True, "registration": dg["registration"], "phase": dg["phase"],
                "settings": {k: v for k, v in (t.get("settings") or {}).items() if k in self.LIST_SETTINGS}, "stages": dg["stages"]}

    def _list_row(self, t: dict, acc, per: dict) -> dict:
        stages, series = per["stages"], per["series"]
        return {"id": t["id"], "name": t["name"], "circuit": t.get("circuit"), "archived": bool(t.get("archived")), "registration": self.registration_view(t, acc, per["entrants"]),
                "phase": self._phase(stages, series),
                "settings": {k: v for k, v in (t.get("settings") or {}).items() if k in self.LIST_SETTINGS}, "stages": self._brief_stages(stages)}

    @staticmethod
    def _phase(stages: list, series: list) -> str:
        """`upcoming` (nothing drawn or played yet), `underway`, or `finished` (every stage drawn and every series over)."""
        live = [s for s in series if s["status"] != "cancelled"]
        if live and all(s["status"] == "finished" for s in live) and all(st.get("draw") or st["type"] == "manual" for st in stages):
            return "finished"
        return "underway" if live or any(st.get("draw") for st in stages) else "upcoming"

    @staticmethod
    def _brief_stages(stages: list) -> list:
        """Name, type and the series format of every stage (None for a stage whose series the admins set), for the cards and the page header."""
        cfg = lambda st: st.get("config") or {}
        return [{"name": st["name"], "type": st["type"], "format": model.format_label(model.series_spec((cfg(st).get("formats") or {}).get("default") or cfg(st).get("format") or "Bo1"))
                 if st["type"] != "manual" else None} for st in stages]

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

    def create_series(self, acc, tournament_id, a, b, fmt, label=None, settings=None, stage_id=None, round_no=None, games=None, maps=None) -> dict:
        """A series between two players, or between places still to be decided (`a` / `b` = {"from": "TS12", "take": "winner" | "loser"} or {"bye": true}). `fmt` is an old name
        ("Bo3") or a spec (`model.series_spec`); `games` = {"3": settings of game 3} (marine_worlds may be "coin"); `stage_id` / `round_no` place it in the tournament;
        `maps` = the map procedure (`mapproc.check`; none: each game's engine draws its maps by the game mode, as before)."""
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        spec = _model(model.series_spec, fmt)
        stage = self._stage_of(t, stage_id, round_no)
        if spec["head_start"] and stage is not None and stage["type"] not in model.FINAL_STAGE_TYPES:
            raise TournamentError(422, "head_start", "A head start is only for finals, never in a group or league stage.")
        slots, accounts = {}, {}
        for side, who in (("a", a), ("b", b)):
            slot = _model(model.check_slot, who)
            if slot is None:
                accounts[side] = self._account(who)
                slots[side] = {"account": accounts[side].id}
            else:
                if slot.get("from"):
                    src, _ = self._get("series", slot["from"])
                    if src["tournament_id"] != t["id"]:
                        raise TournamentError(422, "bad_slot", "A slot can only wait for a series of the same tournament.")
                    if src["status"] == "finished" and (src.get("winner") in ("a", "b") or src.get("bye")):        # (already decided: the place is known now)
                        won = src.get("winner") in ("a", "b")
                        who_id = src["account_" + (src["winner"] if slot["take"] == "winner" else ("b" if src["winner"] == "a" else "a"))] if won else ""
                        if who_id:
                            accounts[side] = self.accounts.by_id(who_id)
                            slot = {**slot, "account": who_id}
                        else:
                            slot = {**slot, "bye": True}
                slots[side] = slot
        if len(accounts) == 2 and accounts["a"].id == accounts["b"].id:
            raise TournamentError(422, "same_player", "The two players must be two different accounts.")
        if acc.id in {p.id for p in accounts.values()}:
            raise TournamentError(403, "own_match", "An admin cannot create a series they play in: ask another admin.")
        if all(isinstance(x, dict) and x.get("bye") is True for x in (a, b)):
            raise TournamentError(422, "bad_slot", "A series needs at least one player.")       # (two byes that came from other series are fine: a bye further on)
        per_game = self._games_settings(games, spec)
        series_settings = check_settings(settings)
        base = {**(t.get("settings") or {}), **((stage or {}).get("settings") or {}), **(next((r for r in (stage or {}).get("rounds") or [] if r["no"] == round_no), {}).get("settings") or {}), **series_settings}
        n_games = model.games_to_play(spec)
        each = [{**base, **per_game.get(str(n), {})} for n in range(1, n_games + 1)]
        proc = _proc(mapproc.check, maps, base, n_games, {g.get("game_mode") or map_select.DEFAULT_MODE for g in each}, {g.get("marine_worlds", False) for g in each})
        coins = {n: {"marine_worlds": secrets.randbelow(2) == 1} for n, g in per_game.items() if g.get("marine_worlds") == "coin"}       # (drawn now, shown when the game before ends)
        sid = self.docs.next_id("series")
        doc = {"id": sid, "tournament_id": t["id"], "stage_id": stage["id"] if stage else None, "round": round_no if stage else None, "label": _text(label, "label"),
               "account_a": accounts["a"].id if "a" in accounts else "", "account_b": accounts["b"].id if "b" in accounts else "", "slots": slots,
               "format": fmt if isinstance(fmt, str) else model.format_label(spec), "spec": spec, "settings": series_settings, "games": per_game, "coins": coins, "procedure": proc, "mapstate": None,
               "status": "pending", "score": model.start_score(spec), "winner": None, "match_ids": [], "created_by": acc.id, "created_at": self._now_iso()}
        self.docs.put("series", sid, doc, 0, doc["created_at"])
        self._audit(acc, t["id"], "series_created", sid, {"format": doc["format"], "slots": slots, "stage_id": doc["stage_id"], "round": doc["round"], "procedure": proc})
        self._settle_slots(sid)
        return self.series_view(sid)

    def _games_settings(self, games, spec: dict) -> dict:
        if games in (None, {}):
            return {}
        if not isinstance(games, dict):
            raise TournamentError(422, "bad_games", 'games is {"3": settings of game 3, ...}.')
        out = {}
        for k, v in games.items():
            n = str(k)
            if not n.isdigit() or not 1 <= int(n) <= model.games_to_play(spec):
                raise TournamentError(422, "bad_games", f"The games of this series are 1 to {model.games_to_play(spec)}.")
            out[n] = check_settings(v, allow_coin=True)
        return out

    def _stage_of(self, t: dict, stage_id, round_no) -> Optional[dict]:
        if stage_id in (None, ""):
            if round_no not in (None, ""):
                raise TournamentError(422, "bad_round", "A round belongs to a stage: give the stage.")
            return None
        st, _ = self._get("stage", stage_id)
        if st["tournament_id"] != t["id"]:
            raise TournamentError(422, "bad_stage", "That stage belongs to another tournament.")
        if round_no not in (None, "") and (not isinstance(round_no, int) or isinstance(round_no, bool) or not any(r["no"] == round_no for r in st["rounds"])):
            raise TournamentError(422, "bad_round", f"{st['name']} has no round {round_no}.")
        return st

    def _settle_slots(self, sid: str) -> None:
        """A pending series whose two players are known opens (its games are made); a player against a bye wins it at once; two byes give a bye further on."""
        s, _ = self._get("series", sid)
        if s["status"] != "pending":
            return
        sa, sb = s["slots"]["a"], s["slots"]["b"]
        if sa.get("account") and sb.get("account"):
            if sa["account"] == sb["account"]:
                return                                                     # (the same player on both sides: the admin has to sort it out)
            self._open_series(sid)
        elif (sa.get("bye") and (sb.get("account") or sb.get("bye"))) or (sb.get("bye") and sa.get("account")):
            winner = "a" if sa.get("account") else "b" if sb.get("account") else None
            s = self._update("series", sid, lambda x: {**x, "status": "finished", "winner": winner, "bye": True} if x["status"] == "pending" else None)
            if s.get("bye"):
                self._fill_dependents(s)

    def _open_series(self, sid: str) -> None:
        s, _ = self._get("series", sid)
        if s["match_ids"] or s["status"] != "pending":
            return
        pa, pb = self.accounts.by_id(s["account_a"]), self.accounts.by_id(s["account_b"])
        n_games = model.games_to_play(model.spec_of(s))
        ids = [self._new_match(SimpleAcc(s["created_by"]), s["tournament_id"], pa, pb, s["label"], {}, None, sid, n, "open" if n == 1 else "waiting")["id"] for n in range(1, n_games + 1)]
        mapstate = None
        if s.get("procedure"):
            at = self._now_iso()
            mapstate = mapproc.start(s["procedure"], self._white(s), self.rand, at)
            mapproc.prepare(mapstate, 1, self.rand, at)
        s = self._update("series", sid, lambda x: {**x, "match_ids": ids, "status": "open", "mapstate": mapstate, "opened_at": self._now_iso()} if x["status"] == "pending" and not x["match_ids"] else None)
        if s["match_ids"] == ids:
            t = (self.docs.get("tournament", s["tournament_id"]) or ({}, 0))[0]
            self._tell([pa.id, pb.id], {"type": "series_created", "series": sid, "message": f"New tournament series {sid} ({t.get('name', '')}, {s['format']}): {pa.username} against {pb.username}. Game 1 is {ids[0]}: open /match?id={ids[0]}"})
            if s.get("mapstate"):
                self._tell_step(s, 1)

    def _white(self, s: dict) -> str:
        """White of a series (the map procedure's `white` rule): a / b, the higher (seed 1 is the top) or lower seed, or a coin flip (also when a seed is missing or equal)."""
        rule = (s.get("procedure") or {}).get("white", "random")
        if rule in ("a", "b"):
            return rule
        if rule == "balanced":
            return "a"  # the league / round robin draws put every player in slot a in half of its series
        if rule in ("higher_seed", "lower_seed"):
            seeds = {}
            for side in ("a", "b"):
                e = next((d for d, _ in self.docs.list("entrant", tournament_id=s["tournament_id"], account=s["account_" + side])), None)
                seeds[side] = (e or {}).get("seed")
            if all(isinstance(v, (int, float)) for v in seeds.values()) and seeds["a"] != seeds["b"]:
                top = "a" if seeds["a"] < seeds["b"] else "b"
                return top if rule == "higher_seed" else mapproc.other(top)
        return "a" if secrets.randbelow(2) == 0 else "b"

    def _maps_of(self, s: Optional[dict], n) -> Optional[dict]:
        """The maps of game `n` by side, when the series' procedure has decided them (None: not yet, or no procedure)."""
        st = (s or {}).get("mapstate")
        return ((st or {}).get("games", {}).get(str(n)) or {}).get("maps") if st else None

    def _fill_dependents(self, s: dict) -> None:
        """A decided series puts its winner / loser into the series that wait for it (a drawn series fills nothing: an admin decides)."""
        if s.get("winner") not in ("a", "b") and not s.get("bye"):
            return
        won = s["account_" + s["winner"]] if s.get("winner") in ("a", "b") else None
        lost = s["account_" + ("b" if s["winner"] == "a" else "a")] if s.get("winner") in ("a", "b") else None
        for d, _ in self.docs.list("series", tournament_id=s["tournament_id"]):
            if d["status"] != "pending":
                continue
            changed = False
            for side in ("a", "b"):
                slot = d["slots"][side]
                if slot.get("from") == s["id"] and not slot.get("account"):
                    who = won if slot.get("take", "winner") == "winner" else lost
                    changed = True
                    d["slots"][side] = {**slot, "account": who} if who else {**slot, "bye": True}
                    d["account_" + side] = who or ""
            if changed:
                new = {"slots": d["slots"], "account_a": d["account_a"], "account_b": d["account_b"]}
                self._update("series", d["id"], lambda x: {**x, **new} if x["status"] == "pending" else None)
                self._settle_slots(d["id"])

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
            self._update("series", doc_id, lambda x: {**x, "status": "cancelled"} if x["status"] in ("open", "pending") else None)
            self._audit(acc, s["tournament_id"], "series_cancelled", doc_id)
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
        self._audit(acc, m["tournament_id"], "match_cancelled", m["id"])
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
        m = self._update("match", match_id, change)
        self._audit(acc, m["tournament_id"], "match_reset", m["id"], {"game": (m["games"][-1] if m["games"] else {}).get("game_id")})
        return self.view(match_id, acc)

    # ---- the match time: set by an admin or a player, agreed when both players confirmed it -----------------------------------------------
    def set_time(self, acc, match_id, when, quiet: bool = False) -> dict:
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
        if quiet:                                                          # (a time for the whole series: one notice for the series, `propose_series_time`)
            return m
        self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_time", "match": m["id"], "time": m["match_time"], "agreed": False,
                                                                      "message": f"{acc.username} proposed a time for {m['id']}: {{time}}. Confirm it on /match?id={m['id']}" if m["match_time"] else f"The time of {m['id']} was cleared."})
        return self.view(match_id, acc)

    def confirm_time(self, acc, match_id, when, quiet: bool = False) -> dict:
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
        if quiet:
            return m
        if all(m["time_confirmed"].values()):
            self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_time", "match": m["id"], "time": m["match_time"], "agreed": True, "message": f"The time of {m['id']} is agreed: {{time}}."})
        return self.view(match_id, acc)

    # ---- playing: Ready, the start -------------------------------------------------------------------------------------------------------
    def _fresh_ready(self, m: dict, side: str) -> bool:
        return self._ms() - int(m["ready"].get(side) or 0) <= READY_SECONDS * 1000

    def _settings_of(self, m: dict, reveal: bool = True) -> dict:
        """The settings of a game: tournament, stage, round, series, the series' settings of this game, the game's own (each later one overrides). A coin game shows "coin"
        until `reveal` (the game before it has ended): then the side the coin fell on."""
        t = (self.docs.get("tournament", m["tournament_id"]) or ({}, 0))[0]
        s = (self.docs.get("series", m["series_id"]) or ({}, 0))[0] if m.get("series_id") else {}
        st = (self.docs.get("stage", s["stage_id"]) or ({}, 0))[0] if s.get("stage_id") else {}
        rd = next((r for r in st.get("rounds") or [] if r["no"] == s.get("round")), {})
        game = dict((s.get("games") or {}).get(str(m.get("game_no")), {}))
        if game.get("marine_worlds") == "coin" and reveal:
            game.update((s.get("coins") or {}).get(str(m.get("game_no")), {}))
        return {**(t.get("settings") or {}), **(st.get("settings") or {}), **(rd.get("settings") or {}), **(s.get("settings") or {}), **game, **(m.get("settings") or {})}

    def _first_side(self, m: dict, settings: dict) -> str:
        """Who goes first: the admin's choice for the match, else (a match of a series after the first) the one who went second in the game before, else the tournament's rule."""
        if m.get("first") in ("a", "b"):
            return m["first"]
        if m.get("series_id") and (m.get("game_no") or 1) > 1:
            s, _ = self._get("series", m["series_id"])
            prev = self.docs.get("match", s["match_ids"][m["game_no"] - 2])
            if prev and prev[0].get("seat0") in ("a", "b"):
                return "b" if prev[0]["seat0"] == "a" else "a"
        if settings.get("first_player") == "white" and m.get("series_id"):
            s, _ = self._get("series", m["series_id"])
            if (s.get("mapstate") or {}).get("white") in ("a", "b"):
                return s["mapstate"]["white"]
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
            if self.venue_of(m) == "bga":
                raise TournamentError(409, "on_bga", "This game is played on BGA: play it there and report the table here.")
            if m["status"] == "starting" and self._ms() - int(m.get("starting_at") or 0) > STARTING_SECONDS * 1000:
                m["status"], m["starting_at"] = "open", None                   # (a start that never finished)
            if m["status"] != "open":
                if m["status"] in ("starting", "started"):
                    return None
                raise TournamentError(409, "not_open", "This match cannot be played now.")
            if on and self._maps_pending(m):
                raise TournamentError(409, "maps_pending", "The maps of this game are not chosen yet.")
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

    def _maps_pending(self, m: dict) -> bool:
        if not m.get("series_id"):
            return False
        s = (self.docs.get("series", m["series_id"]) or ({}, 0))[0]
        return bool(s.get("procedure")) and self._maps_of(s, m["game_no"]) is None

    def _start(self, m: dict) -> dict:
        settings = self._settings_of(m)
        first = self._first_side(m, settings)
        seat_ids = [m["account_a"], m["account_b"]] if first == "a" else [m["account_b"], m["account_a"]]
        s = (self.docs.get("series", m["series_id"]) or ({}, 0))[0] if m.get("series_id") else None
        by_side = self._maps_of(s, m.get("game_no"))
        maps = [by_side[first], by_side["b" if first == "a" else "a"]] if by_side else None
        accs = [self.accounts.by_id(i) for i in seat_ids]
        t = (self.docs.get("tournament", m["tournament_id"]) or ({}, 0))[0]
        series_first = None
        if m.get("series_id"):                                      # (spectators and casters see the player who went first in game 1 as the first player all through the series: live/colors.py)
            got = self._update("series", m["series_id"], lambda x: None if x.get("first_account") else {**x, "first_account": seat_ids[0]})
            series_first = (got or s or {}).get("first_account") or seat_ids[0]
        try:
            made = self.live.create(marine_worlds=bool(settings.get("marine_worlds")), game_mode=settings.get("game_mode"), time_control=settings.get("time_control"),
                                    rated=True, keep_time_control=settings.get("time_control") is not None, account=accs[0], seat_accounts=seat_ids, peaceful=bool(settings.get("peaceful")), rules=settings.get("rules") or None, bdw_maps=bool(settings.get("bdw_maps")), map_options=settings.get("map_options"), maps=maps,
                                    tournament={"match_id": m["id"], "tournament_id": m["tournament_id"], "tournament_name": t.get("name", ""), "series_id": m.get("series_id"),
                                                "game_no": m.get("game_no"), **({"series_first": str(series_first)} if series_first else {}), "tie_to_second": (settings.get("policies") or {}).get("true_tie") != "draw",
                                                **({"replay_on_timeout": True} if (settings.get("policies") or {}).get("time_out") == "claim_or_replay" else {})})
            for seat, a in enumerate(accs):
                self.live.join(made["game_id"], made["tokens"][seat], a.username, a)
        except Exception:
            self._update("match", m["id"], lambda x: {**x, "status": "open", "starting_at": None, "ready": {}} if x["status"] == "starting" else None)
            raise
        m = self._update("match", m["id"], lambda x: {**x, "status": "started", "game_id": made["game_id"], "seat0": first, "ready": {}, "starting_at": None})
        self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_started", "match": m["id"], "game": made["game_id"], "message": f"{m['id']} has started: table {made['game_id']}."})
        return m

    # ---- the map procedure (T2) ---------------------------------------------------------------------------------------------------------
    def _prepare_game(self, sid: str, n: int) -> None:
        at = self._now_iso()

        def change(x):
            st = x.get("mapstate")
            if not st or self._maps_of(x, n) is not None:
                return None
            mapproc.prepare(st, n, self.rand, at)
            return x
        s = self._update("series", sid, change)
        self._tell_step(s, n)

    def _tell_step(self, s: dict, n: int) -> None:
        st = s.get("mapstate")
        if not st or n > len(s["match_ids"]):
            return
        w = mapproc.waiting(st, n)
        mid = s["match_ids"][n - 1]
        if w is None:
            maps = self._maps_of(s, n)
            self._tell([s["account_a"], s["account_b"]], {"type": "maps_set", "series": s["id"], "match": mid, "message": f"The maps of game {n} of {s['id']} are set ({maps['a']} / {maps['b']}): open /match?id={mid}"})
            return
        sides = [w["side"]] if w.get("side") else w.get("sides", [])
        what = {"ban": "ban a map", "pick": "pick your map", "offer": "offer two maps", "take": "take one of the two maps on offer"}.get(w["kind"])
        if what:
            self._tell([s["account_" + x] for x in sides], {"type": "map_step", "series": s["id"], "match": mid, "message": f"{s['id']} game {n}: {what}. Open /match?id={mid}"})

    def map_step(self, acc, match_id, kind, maps, side=None) -> dict:
        """A step of the map procedure for the game of `match_id`: a player's own (`side` from the account), or an admin's for a player (`side` given; in the audit log)."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        m, _ = self._get("match", match_id)
        if not m.get("series_id"):
            raise TournamentError(409, "no_procedure", "This match has no map procedure.")
        mine = self._side(m, acc)
        if mine is None:
            self._admin(acc)
            self._not_own(acc, m)
            if side not in ("a", "b"):
                raise TournamentError(422, "bad_side", "Say for which player (a or b) the step is made.")
        elif side not in (None, mine):
            raise FORBIDDEN
        side = mine or side
        if m["status"] != "open":
            raise TournamentError(409, "not_open", "The maps of this game cannot be chosen now.")
        at, n = self._now_iso(), m["game_no"]

        def change(x):
            if not x.get("mapstate"):
                raise TournamentError(409, "no_procedure", "This series has no map procedure.")
            _proc(mapproc.act, x["mapstate"], n, side, kind, maps, at, acc.id)
            return x
        s = self._update("series", m["series_id"], change)
        if mine is None:
            self._audit(acc, s["tournament_id"], "map_step_for_player", s["id"], {"game": n, "side": side, "kind": kind,
                        **({} if kind == "pick" else {"maps": maps})})          # (a blind pick stays secret in the audit too)
        self._tell_step(s, n)
        return self.view(match_id, acc)

    def set_game_maps(self, acc, match_id, a, b, reason=None) -> dict:
        """An admin sets the maps of a game that has not started (the `admin` procedure, or an override of any other; a reason is needed then)."""
        self._admin(acc)
        m, _ = self._get("match", match_id)
        self._not_own(acc, m)
        if not m.get("series_id"):
            raise TournamentError(409, "no_procedure", "This match has no map procedure.")
        if m["status"] not in ("open", "waiting"):
            raise TournamentError(409, "started", "This game has started or ended.")
        s, _ = self._get("series", m["series_id"])
        if not s.get("procedure"):
            raise TournamentError(409, "no_procedure", "This series has no map procedure.")
        override = s["procedure"]["type"] != "admin"
        if override and not _text(reason, "reason"):
            raise TournamentError(422, "bad_reason", "Say why the maps are set by hand.")
        mw = {**self._settings_of(m)}.get("marine_worlds") is True
        modes = self._settings_of(m).get("game_mode")
        for x in (a, b):
            if not mapproc.playable(str(x or ""), mw):
                raise TournamentError(422, "bad_map", f"The map {x} cannot be played in this game.")
        if modes == "ark960" and str(a) != str(b):
            raise TournamentError(422, "ark960_asymmetric", "Ark960 needs the same map for both players.")
        at, n = self._now_iso(), m["game_no"]

        def change(x):
            if not x.get("mapstate"):
                raise TournamentError(409, "not_open", "The series has not opened yet: its players are not known.")
            mapproc.set_maps(x["mapstate"], n, a, b, at, acc.id, "override" if override else "admin")
            return x
        s = self._update("series", s["id"], change)
        self._audit(acc, s["tournament_id"], "game_maps_set", s["id"], {"game": n, "a": str(a), "b": str(b)}, _text(reason, "reason"))
        self._tell_step(s, n)
        return self.view(match_id, acc)

    # ---- the end of a game -----------------------------------------------------------------------------------------------------------
    def on_game_end(self, game_id: str, kept: dict, status: str, state) -> None:
        """A `LiveService` end hook: the match of the table keeps the result (or opens again after an abandoned game). Safe to repeat: only a started match with this game changes."""
        info = (kept.get("config") or {}).get("tournament") or {}
        mid = info.get("match_id")
        if not mid or self.docs.get("match", mid) is None:
            return
        if status == "abandoned":
            by_admin = {}

            def reopen(m):
                if m["status"] != "started" or m["game_id"] != game_id:
                    return None
                by_admin["yes"] = m.get("admin_end") == game_id
                return {**m, "status": "open", "games": [*m["games"], {"game_id": game_id, "status": "ended_by_admin" if by_admin["yes"] else "abandoned"}], "game_id": None, "seat0": None, "ready": {}}
            m = self._update("match", mid, reopen)
            if by_admin.get("yes") or m.get("admin_end") == game_id:
                return                                                     # (the admin's action sets the result and tells the players)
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
        self._recompute_series(m["series_id"])

    @staticmethod
    def _winner_side(m: dict) -> Optional[str]:
        """The side that won a finished match (an admin's result included), None for a true draw / no result."""
        r = m.get("result")
        if not r:
            return None
        if r.get("winner_side") in ("a", "b"):
            return r["winner_side"]
        if r.get("winner") is None:
            return None
        acc = r["players"][r["winner"]]["account_id"]
        return "a" if acc == m["account_a"] else "b" if acc == m["account_b"] else None

    def _recompute_series(self, sid: str) -> dict:
        """The score, the status and the winner of a series from its games (or the admin's result of the series), then its games: the unplayed ones are not needed once
        it is decided, else the first game not played opens. A decided series fills the series that wait for it; a changed result goes on by `_downstream`. Idempotent."""
        s0, _ = self._get("series", sid)
        if s0["status"] not in ("open", "finished") or not s0["match_ids"]:
            return s0
        self._forget_archived(s0.get("tournament_id"))
        ms = [self._get("match", mid)[0] for mid in s0["match_ids"]]
        spec = model.spec_of(s0)
        done = [m for m in ms if m["status"] == "finished"]
        if s0.get("override"):
            score, winner, decided = dict(s0["override"]["score"]), s0["override"]["winner"], True
        else:
            score = model.start_score(spec)
            for m in done:
                w = self._winner_side(m)
                if w:
                    score[w] += 1
            decided = model.decided(spec, score, len(done))
            winner = ("a" if score["a"] > score["b"] else "b" if score["b"] > score["a"] else "draw") if decided else None
        fields = {"score": score, "status": "finished" if decided else "open", "winner": winner, "counted": [m["id"] for m in done]}

        def change(x):
            if x["status"] not in ("open", "finished") or all(x.get(k) == v for k, v in fields.items()):
                return None
            return {**x, **fields}
        s = self._update("series", sid, change)
        opened = None
        if decided:
            for m in ms:
                self._update("match", m["id"], lambda x: {**x, "status": "not_needed"} if x["status"] in ("waiting", "open") and not x.get("game_id") else None)
        else:
            for m in ms:
                self._update("match", m["id"], lambda x: {**x, "status": "waiting"} if x["status"] == "not_needed" else None)
            ms = [self._get("match", mid)[0] for mid in s["match_ids"]]
            nxt = next((m for m in ms if m["status"] != "finished"), None)
            if nxt is not None and nxt["status"] == "waiting":
                if s.get("mapstate"):
                    self._prepare_game(sid, nxt["game_no"])
                opened = self._update("match", nxt["id"], lambda x: {**x, "status": "open"} if x["status"] == "waiting" else None)
        was = (s0["status"], s0.get("winner"))
        if (s["status"], s.get("winner")) != was:
            if s["status"] == "finished":
                self._tell([s["account_a"], s["account_b"]], {"type": "series_finished", "series": sid, "message": f"The series {sid} has ended {s['score']['a']}-{s['score']['b']}."})
            if was[0] == "finished":
                self._downstream(s)
            else:
                self._fill_dependents(s)
        if opened is not None and opened["status"] == "open":
            self._tell([opened["account_a"], opened["account_b"], *self.casters_of(opened)], {"type": "match_open", "match": opened["id"], "message": f"Game {opened['game_no']} of the series {sid} can be played: open /match?id={opened['id']}"})
        return s

    def _taken_by(self, s: dict, take: str) -> Optional[str]:
        """Who a slot {from: s, take} gets now: the winner / loser of a decided series, None while it is not decided (a draw included)."""
        if s.get("status") != "finished" or s.get("winner") not in ("a", "b"):
            return None
        return s["account_" + (s["winner"] if take == "winner" else mapproc.other(s["winner"]))] or None

    def _started(self, d: dict) -> bool:
        """A series has started once a game began or ended, a player made a map step, or an admin set its result."""
        if d.get("override") or d["status"] == "finished":
            return True
        for mid in d.get("match_ids") or []:
            m = (self.docs.get("match", mid) or ({}, 0))[0]
            if m.get("status") in ("starting", "started", "finished") or m.get("games"):
                return True
        st = d.get("mapstate") or {}
        return any(b["by"] != "random" for b in st.get("bans") or []) or any(g.get("log") for g in (st.get("games") or {}).values())

    def _put_player(self, d: dict, side: str, who: Optional[str]) -> None:
        """Puts `who` into a side of a series that has not started (its games too); None empties a waiting slot again."""
        def change(x):
            slot = {k: v for k, v in x["slots"][side].items() if k not in ("account", "bye")}
            x["slots"] = {**x["slots"], side: {**slot, "account": who} if who else slot}
            x["account_" + side] = who or ""
            return x
        x = self._update("series", d["id"], change)
        for mid in x.get("match_ids") or []:
            self._update("match", mid, lambda m: {**m, "account_" + side: who, "ready": {}, "time_confirmed": {"a": False, "b": False}} if who and m["status"] in ("open", "waiting") else None)
        if not who and x["match_ids"]:
            for mid in x["match_ids"]:
                self._update("match", mid, lambda m: {**m, "status": "cancelled"} if m["status"] in ("open", "waiting") else None)
            self._update("series", d["id"], lambda y: {**y, "status": "pending", "match_ids": [], "mapstate": None, "score": model.start_score(model.spec_of(y)), "counted": []})
        if who:
            self._settle_slots(d["id"])

    def _downstream(self, s: dict) -> None:
        """A series whose result changed after it was decided: the series that wait for it get the right player while they have not started; a started one is marked
        `affected` for the admin (keep the result, or play it again: `resolve_affected`). Nothing further is changed by itself."""
        for d, _ in self.docs.list("series", tournament_id=s["tournament_id"]):
            for side in ("a", "b"):
                slot = d["slots"][side]
                if slot.get("from") != s["id"]:
                    continue
                who = self._taken_by(s, slot.get("take", "winner"))
                if (d.get("account_" + side) or None) == who:
                    continue
                if d["status"] in ("pending", "open") and not self._started(d):
                    self._put_player(d, side, who)
                    if who:
                        self._tell([who], {"type": "series_created", "series": d["id"], "message": f"After an admin's change you play the series {d['id']}."})
                elif d["status"] != "cancelled":
                    self._update("series", d["id"], lambda x: {**x, "affected": {"from": s["id"], "side": side, "should_be": who, "at": self._now_iso()}})

    # ---- reading ---------------------------------------------------------------------------------------------------------------------------
    def view(self, match_id, acc=None) -> dict:
        with self.docs.reading():
            return self._game_links(self._view(match_id, acc))

    def _plain_view(self, match_id, acc=None) -> dict:
        """`view` without the game links: for a page made of many matches, which puts the links in once for all of them."""
        with self.docs.reading():
            return self._view(match_id, acc)

    def _view(self, match_id, acc=None) -> dict:
        """What the match page shows (public: nothing in it is secret), with what the viewer may do."""
        m, _ = self._get("match", match_id)
        t = (self.docs.get("tournament", m["tournament_id"]) or ({}, 0))[0]
        s = (self.docs.get("series", m["series_id"]) or ({}, 0))[0] if m.get("series_id") else None
        names = self._names([m["account_a"], m["account_b"]])
        side = self._side(m, acc)
        is_admin = acc is not None and self.roles.has(acc, "admin") and side is None
        ready = {k: self._fresh_ready(m, k) for k in ("a", "b")} if m["status"] == "open" else {"a": False, "b": False}
        settings = self._settings_of(m, reveal=m["status"] not in ("waiting", "not_needed"))
        avail = {}
        if acc is not None:                                                # (the match page: what each player wrote about when they can play)
            for x in ("a", "b"):
                e = next((d for d, _ in self.docs.list("entrant", tournament_id=m["tournament_id"], account=m["account_" + x])), None)
                avail[x] = (e or {}).get("availability") or ""
        proc = mapproc.public(s.get("mapstate"), len(s["match_ids"]), side) if s and s.get("mapstate") else None
        maps = None
        if proc is not None:
            n = str(m["game_no"])
            maps = {"type": proc["type"], "game": proc["games"].get(n), "step": proc["steps"].get(n) if m["status"] == "open" else None, "white": proc["white"],
                    "bans": proc["bans"], "available": proc["available"], "pool": proc["pool"], "names": proc["names"], "played": proc["played"]}
        elif s and s.get("procedure"):
            maps = {"type": s["procedure"]["type"], "game": None, "step": None}
        if maps is not None and is_admin and m["status"] in ("open", "waiting"):
            maps["choices"] = mapproc.every_map(settings.get("marine_worlds") is True)
            maps["names"] = {**mapproc.names(maps["choices"]), **(maps.get("names") or {})}
        venue = settings.get("venue") or "site"
        rep = m.get("report")
        can_report = venue == "bga" and (side is not None or is_admin) and (m["status"] == "open" or (is_admin and m["status"] == "finished"))
        return {"id": m["id"], "tournament": {"id": t.get("id"), "name": t.get("name"), "archived": bool(t.get("archived"))}, "label": m["label"], "status": m["status"], "venue": venue,
                "report": {k: v for k, v in rep.items() if k != "maps"} if rep and rep.get("status") in ("pending", "disputed") else None,
                "series": {"id": s["id"], "format": s["format"], "game_no": m["game_no"], "score": s["score"], "status": s["status"], "stage_id": s.get("stage_id"), "round": s.get("round")} if s else None,
                "players": {x: {"id": m["account_" + x], "username": names.get(m["account_" + x], m["account_" + x]), **({"availability": avail[x]} if avail.get(x) else {})} for x in ("a", "b")},
                "settings": settings, "first": m.get("first"), "seat0": m.get("seat0"),
                "time": {"at": m["match_time"], "set_by": m["time_set_by"], "confirmed": m["time_confirmed"], "agreed": bool(m["match_time"]) and all(m["time_confirmed"].values())},
                "ready": ready, "game_id": m["game_id"], "result": {**m["result"], "admin": _public_admin(m["result"].get("admin"))} if m.get("result") and m["result"].get("admin") else m["result"],
                "games": [{k: v for k, v in g.items() if k not in ("reason", "result")} for g in m["games"]], "maps": maps,
                "casters": self.casters.signed_up(m, acc) if self.casters is not None else None,
                "cast_by": self._cast_by(m),
                "you": {"side": side, "admin": is_admin, "can_report": can_report,
                        "can_answer": bool(rep and rep.get("status") in ("pending", "disputed") and m["status"] == "open" and ((side is not None and side != rep.get("by_side")) or (is_admin and rep.get("status") == "disputed"))),
                        "can_withdraw": bool(rep and rep.get("status") in ("pending", "disputed") and m["status"] == "open" and side is not None and side == rep.get("by_side")),
                        "can_ready": venue != "bga" and side is not None and m["status"] == "open" and not (maps and maps.get("step")) and not (maps and not (maps.get("game") or {}).get("maps")), "can_set_time": (side is not None or is_admin) and m["status"] in ("open", "waiting")}}

    def series_view(self, series_id) -> dict:
        with self.docs.reading():
            return self._game_links(self._series_view(series_id))

    def _series_view(self, series_id) -> dict:
        """A series with its games. The coin of a game is shown once the game before it has ended (its game is open or played), never before (plan T1)."""
        s, _ = self._get("series", series_id)
        matches = [self._plain_view(mid) for mid in s["match_ids"]]
        shown = {str(m["series"]["game_no"]) for m in matches if m["status"] not in ("waiting", "not_needed")}
        cast = [e["account"] for e in s.get("casters", []) if e.get("scope") == "series"]
        names = self._names([s["account_a"], s["account_b"], *cast])
        return {**{k: v for k, v in s.items() if k not in ("counted", "coins", "mapstate", "override", "annulled", "voided", "kept", "reminded", "casters")}, "override": _public_admin(s.get("override")),
                "cast_by": [names.get(i, i) for i in dict.fromkeys(cast)],                # (the approved casters of the whole series, by name: public, owner 2026-12-17)
                "annulled": bool(s.get("annulled")), "maps": mapproc.public(s.get("mapstate"), len(s["match_ids"])), "spec": model.spec_of(s), "coins": {n: c for n, c in (s.get("coins") or {}).items() if n in shown},
                "players": {x: {"id": s["account_" + x], "username": names.get(s["account_" + x], "")} if s["account_" + x] else None for x in ("a", "b")}, "matches": matches}

    MAP_VERB = {"ban": "Ban a map", "pick": "Pick a map", "offer": "Offer two maps", "take": "Take one of the two maps on offer"}

    def _next_action(self, s: dict, side: str, now: str) -> dict:
        """What the player of `side` has to do next in a series (the "my tournaments" view): {kind, text, match, time?}."""
        other = mapproc.other(side)
        opp = self._names([s.get("account_" + other)]).get(s.get("account_" + other), "your opponent")
        if s["status"] == "pending":
            return {"kind": "wait", "text": "Waiting for your opponent: the series before is still being played."}
        ms = [(self.docs.get("match", mid) or ({}, 0))[0] for mid in s["match_ids"]]
        cur = next((m for m in ms if m.get("status") in ("starting", "started")), None) or next((m for m in ms if m.get("status") == "open"), None)
        if cur is None:
            return {"kind": "wait", "text": "Nothing to do."}
        if cur["status"] in ("starting", "started"):
            return {"kind": "play", "text": "Your game is on: go to your table.", "match": cur["id"], "game_id": cur.get("game_id")}
        if s.get("mapstate"):
            step = mapproc.waiting(s["mapstate"], cur["game_no"])
            if step:
                if step["kind"] == "admin":
                    return {"kind": "wait", "text": "Waiting for an admin to set the maps.", "match": cur["id"]}
                mine = side in (step.get("sides") or [step.get("side")])
                if mine:
                    return {"kind": "map", "step": step["kind"], "text": self.MAP_VERB[step["kind"]] + ".", "match": cur["id"]}
                return {"kind": "wait", "text": f"Waiting for {opp}: {self.MAP_VERB[step['kind']].lower()}.", "match": cur["id"]}
        if self.venue_of(cur) == "bga":                                      # (played on BGA: report the table; a report waits for the other player)
            rep = cur.get("report") or {}
            if rep.get("status") == "pending":
                if rep.get("by_side") == side:
                    return {"kind": "wait", "text": f"Waiting for {opp} to confirm your report.", "match": cur["id"]}
                return {"kind": "confirm", "text": f"Confirm {opp}'s report of game {cur['game_no']}.", "match": cur["id"]}
            if rep.get("status") == "disputed":
                return {"kind": "wait", "text": "The report is disputed: an admin settles it.", "match": cur["id"]}
            return {"kind": "report", "text": f"Play game {cur['game_no']} on BGA, then report the table.", "match": cur["id"]}
        t = cur.get("match_time")
        if not t:
            return {"kind": "time", "text": "Propose a time.", "match": cur["id"]}
        if not cur["time_confirmed"].get(side):
            return {"kind": "confirm", "text": "Confirm the time {time}.", "time": t, "match": cur["id"]}
        if not all(cur["time_confirmed"].values()):
            return {"kind": "wait", "text": f"Waiting for {opp} to confirm {{time}}.", "time": t, "match": cur["id"]}
        if t[:16] > now[:16]:
            return {"kind": "soon", "text": "Your game starts {time}.", "time": t, "match": cur["id"]}
        if _hours_between(t, now) >= self.MISSED_HOURS:                       # (a missed time changes nothing: choose another one, or press Ready whenever both are here)
            return {"kind": "time", "text": "The agreed time {time} has passed: propose another one.", "time": t, "match": cur["id"]}
        return {"kind": "ready", "text": "It is time: press Ready.", "match": cur["id"]}

    def my_tournaments(self, acc) -> dict:
        """The series of a player that are not over, with the next thing to do, and the tournaments they are an entrant of."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        with self.docs.reading():
            return self._my_tournaments(acc)

    def _my_tournaments(self, acc) -> dict:
        now = self._now_iso()
        rows = []
        tours = {}
        c = self._list_docs()                                              # (the series and entrants of every tournament that is not archived, kept in memory)
        for t in c["tours"]:
            if t.get("archived"):
                continue                                                   # (finished long ago: nothing to do, and many series)
            for d in c["per"][t["id"]]["series"]:
                side = "a" if d.get("account_a") == acc.id else "b" if d.get("account_b") == acc.id else None
                if side is None or d["status"] not in ("pending", "open"):
                    continue
                other = d.get("account_" + mapproc.other(side))
                rows.append({"tournament": {"id": t["id"], "name": t["name"]}, "series": d["id"], "label": d["label"], "format": d["format"], "score": d["score"], "side": side,
                             "opponent": self._names([other]).get(other) if other else None, "deadline": self._deadline_of(d), "action": self._next_action(d, side, now),
                             "schedule": self._schedule(d)})
            e = next((x for x in c["per"][t["id"]]["entrants"] if x.get("account_a") == acc.id), None)
            if e is not None:
                tours[t["id"]] = {"id": t["id"], "name": t["name"], "status": e["status"]}
        order = {"play": 0, "ready": 1, "map": 2, "confirm": 3, "time": 4, "soon": 5, "wait": 6}
        rows.sort(key=lambda r: (order.get(r["action"]["kind"], 9), r["deadline"] or "9999"))
        return {"series": rows, "tournaments": list(tours.values())}

    def chat_access(self, series_id, acc) -> dict:
        """Who writes in a series' chat (`live/chat.py` ChatService.series_access): its two players and the admins, nobody else (it is their private room)."""
        s, _ = self._get("series", series_id)
        for seat, side in enumerate(("a", "b")):
            if acc.id == s.get("account_" + side):
                return {"name": acc.username, "kind": "player", "seat": seat}
        if self.roles.has(acc, "admin"):
            return {"name": acc.username, "kind": "admin"}
        raise TournamentError(403, "forbidden", "Only the two players and the admins see this chat.")

    def mine(self, acc) -> list[dict]:
        """The open and coming matches of a player (the profile and the match list)."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        return [self.view(d["id"], acc) for d, _ in self.docs.list("match", account=acc.id) if d["status"] in ("open", "waiting", "starting", "started")]

    def of_tournament(self, tournament_id, acc=None) -> dict:
        """The public view of a tournament: its stages (a tournament of the first system shows one manual stage, `virtual`), entrants, series and single matches."""
        with self.docs.reading():
            t, _ = self._get("tournament", tournament_id)
            if t.get("archived"):
                return self._game_links(self._archived_page(t, acc))
            accounts = set()
            for kind in ("match", "entrant", "stage"):                     # (one list per kind fills the memo: the views below read from it)
                for d, _ in self.docs.list(kind, tournament_id=t["id"], limit=10000):
                    accounts |= {d.get("account_a"), d.get("account_b")}
            self._names(accounts)
            return self._game_links(self._of_tournament(t, acc))

    ARCHIVED_PAGES = 8                                  # (archived pages kept in memory, the last ones read; Emu Cup Season 2 is 1.6 MB)

    def _archived_page(self, t, acc) -> dict:
        """An archived tournament never changes: its page is made once per process and kept (the most recent `ARCHIVED_PAGES`); only `registration.you` is the viewer's."""
        cache = self.__dict__.setdefault("_archived_pages", {})
        page = cache.pop(t["id"], None)
        if page is None:
            accounts = set()
            for kind in ("match", "entrant", "stage"):
                for d, _ in self.docs.list(kind, tournament_id=t["id"], limit=10000):
                    accounts |= {d.get("account_a"), d.get("account_b")}
            self._names(accounts)
            page = self._of_tournament(t, None)
        cache[t["id"]] = page
        while len(cache) > self.ARCHIVED_PAGES:
            cache.pop(next(iter(cache)))
        mine = next((e for e in page["entrants"] if acc is not None and e.get("account_a") == acc.id), None)
        if not mine:
            return page
        return {**page, "registration": {**page["registration"], "you": {"entrant": mine["id"], "status": mine["status"], "availability": mine.get("availability", ""),
                                                                        "slots_published": mine.get("slots") is not None}}}

    def _forget_archived(self, tournament_id) -> None:
        """A result of an archived tournament changed (an admin's correction): its stored digest and the page kept in memory are made again."""
        if not tournament_id:
            return
        self.__dict__.get("_archived_pages", {}).pop(tournament_id, None)
        self.__dict__.pop("_circuit_cache", None)
        got = self.docs.get("tournament", tournament_id)
        if got and (got[0].get("archived") or {}).get("digest"):
            self._update("tournament", tournament_id, lambda d: {**d, "archived": {k: v for k, v in d["archived"].items() if k != "digest"}} if (d.get("archived") or {}).get("digest") else None)

    def _of_tournament(self, t, acc) -> dict:
        series = [self._series_view(d["id"]) for d, _ in self.docs.list("series", tournament_id=t["id"], limit=5000)]
        stages = [self._get("stage", sid)[0] for sid in t.get("stage_ids") or []]
        out_stages = [{**self._stage_public(st), "series_ids": [x["id"] for x in series if x.get("stage_id") == st["id"] and x["status"] != "cancelled"],
                       **({"standings": self._tables(st, stages, series)} if st["type"] in standings.TABLE_TYPES and st.get("draw") else {})} for st in stages]
        loose = [x["id"] for x in series if not x.get("stage_id")]
        if loose or not out_stages:
            out_stages.append({"id": None, "virtual": True, "type": "manual", "name": "Series" if out_stages else "Matches", "settings": {}, "rounds": [], "series_ids": loose})
        raw = [d for d, _ in self.docs.list("series", tournament_id=t["id"], limit=5000)]
        return {"tournament": {k: v for k, v in t.items() if k != "entries"}, "registration": self.registration_view(t, acc), "stages": out_stages,
                "phase": self._phase(stages, raw), "brief": self._brief_stages(stages), "entrants": self.entrants(t["id"]), "series": series,
                "matches": [self._plain_view(d["id"]) for d, _ in self.docs.list("match", tournament_id=t["id"]) if not d.get("series_id")]}

    # ---- entrants: the players sign up themselves; an admin can add or remove one as an exception (plan section 11) ---------------------
    ACTIVE = ("registered", "confirmed")              # (counted against the cap; `registered` = signed up, waiting for the check-in)

    def entrants(self, tournament_id) -> list[dict]:
        rows = [d for d, _ in self.docs.list("entrant", tournament_id=tournament_id, limit=5000)]
        names = self._names([d["account_a"] for d in rows])
        return [{**d, "username": names.get(d["account_a"], d["account_a"])} for d in rows]

    def registration_view(self, t: dict, acc=None, rows: Optional[list] = None) -> dict:
        """The sign-up of a tournament: open or not, the counts, the viewer's own entry (`you`). `rows`: its entrants when the caller has them (the list page)."""
        reg = t.get("registration")
        now = self._now_iso()
        if rows is None:
            rows = [d for d, _ in self.docs.list("entrant", tournament_id=t["id"], limit=5000)]
        mine = next((d for d in rows if acc is not None and d["account_a"] == acc.id), None)
        out = {"open": False, "state": "none", "count": sum(1 for d in rows if d["status"] in self.ACTIVE), "waitlist": sum(1 for d in rows if d["status"] == "waitlisted"),
               "you": {"entrant": mine["id"], "status": mine["status"], "availability": mine.get("availability", ""), "slots_published": mine.get("slots") is not None} if mine else None}
        if mine and mine["status"] == "waitlisted":                       # (the place on the waiting list: the longest waiting moves up first, as `_promote` does)
            order = sorted((d for d in rows if d["status"] == "waitlisted"), key=lambda d: d.get("signed_up_at") or d["created_at"])
            out["you"]["position"] = 1 + next(i for i, d in enumerate(order) if d["id"] == mine["id"])
        if reg:
            state = model.window_state(reg["opens_at"], reg["closes_at"], now)
            ci = reg.get("check_in")
            out.update(reg, state=state, open=state == "open", check_in_state=model.window_state(ci["opens_at"], ci["closes_at"], now) if ci else None)
        return out

    def _entrant_status(self, reg: dict) -> str:
        return "registered" if reg.get("check_in") else "confirmed"

    def register(self, acc, tournament_id) -> dict:
        """A logged-in player signs up while the sign-up is open: an entrant (or `registered` until the check-in), or on the waiting list once the cap is reached."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in to sign up.")
        t, _ = self._get("tournament", tournament_id)
        reg = t.get("registration")
        if not reg:
            raise TournamentError(409, "no_registration", "Players do not sign up for this tournament.")
        state = model.window_state(reg["opens_at"], reg["closes_at"], self._now_iso())
        if state != "open":
            raise TournamentError(409, "registration_" + state, "The sign-up has not opened yet." if state == "not_open" else "The sign-up is closed.")
        old = next((d for d, _ in self.docs.list("entrant", tournament_id=t["id"], account=acc.id)), None)
        if old is not None and old["status"] != "withdrawn":
            if old["status"] == "disqualified":
                raise TournamentError(403, "disqualified", "You were disqualified from this tournament.")
            return self.registration_view(t, acc)                            # (signed up already: nothing changes)
        got = {}

        def claim(x):                                                         # the place is taken on the tournament document (one versioned write: two sign-ups at once cannot both get the last place)
            entries = dict(x.get("entries") or {})
            taken = sum(1 for v in entries.values() if v in self.ACTIVE)
            got["status"] = "waitlisted" if reg["cap"] is not None and taken >= reg["cap"] else self._entrant_status(reg)
            entries[acc.id] = got["status"]
            return {**x, "entries": entries}
        self._update("tournament", t["id"], claim)
        if old is not None:
            self._update("entrant", old["id"], lambda d: {**d, "status": got["status"], "signed_up_at": self._now_iso()})
        else:
            doc = {"id": self.docs.next_id("entrant"), "tournament_id": t["id"], "account_a": acc.id, "status": got["status"], "seed": None, "group": None, "added_by": None,
                   "created_at": self._now_iso(), "signed_up_at": self._now_iso()}
            self.docs.put("entrant", doc["id"], doc, 0, doc["created_at"])
        self._tell([acc.id], {"type": "registered", "tournament": t["id"], "message": f"You are on the waiting list of {t['name']}." if got["status"] == "waitlisted" else
                              f"You signed up for {t['name']}." + (" Check in when the check-in opens: {time}." if got["status"] == "registered" else ""),
                              **({"time": reg["check_in"]["opens_at"]} if got["status"] == "registered" else {})})
        return self.registration_view(self._get("tournament", t["id"])[0], acc)

    def unregister(self, acc, tournament_id) -> dict:
        """A player leaves while the sign-up is open (after it closes, an admin withdraws them); the first player on the waiting list moves up."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        t, _ = self._get("tournament", tournament_id)
        reg = t.get("registration")
        if not reg or model.window_state(reg["opens_at"], reg["closes_at"], self._now_iso()) != "open":
            raise TournamentError(409, "registration_closed", "The sign-up is closed: ask an admin to withdraw you.")
        mine = next((d for d, _ in self.docs.list("entrant", tournament_id=t["id"], account=acc.id)), None)
        if mine is None or mine["status"] not in (*self.ACTIVE, "waitlisted"):
            return self.registration_view(t, acc)
        was = mine["status"]
        self._update("tournament", t["id"], lambda x: {**x, "entries": {**(x.get("entries") or {}), acc.id: "withdrawn"}})
        self._update("entrant", mine["id"], lambda d: {**d, "status": "withdrawn", "left_at": self._now_iso()})
        if was in self.ACTIVE:
            self._promote(t["id"])
        return self.registration_view(self._get("tournament", t["id"])[0], acc)

    def _promote(self, tournament_id: str) -> None:
        """A place came free: the player longest on the waiting list moves up (and is told)."""
        t, _ = self._get("tournament", tournament_id)
        reg = t.get("registration") or {}
        nxt = min((d for d, _ in self.docs.list("entrant", tournament_id=t["id"], status="waitlisted", limit=5000)), key=lambda d: d.get("signed_up_at") or d["created_at"], default=None)
        if nxt is None:
            return
        status = self._entrant_status(reg)
        moved = {}

        def claim(x):
            entries = dict(x.get("entries") or {})
            if reg.get("cap") is not None and sum(1 for v in entries.values() if v in self.ACTIVE) >= reg["cap"]:
                return None
            entries[nxt["account_a"]] = status
            moved["yes"] = True
            return {**x, "entries": entries}
        self._update("tournament", t["id"], claim)
        if moved:
            self._update("entrant", nxt["id"], lambda d: {**d, "status": status} if d["status"] == "waitlisted" else None)
            self._tell([nxt["account_a"]], {"type": "registered", "tournament": t["id"], "message": f"A place came free: you are in {t['name']}." + (" Remember to check in." if status == "registered" else "")})

    def check_in(self, acc, tournament_id) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        t, _ = self._get("tournament", tournament_id)
        ci = (t.get("registration") or {}).get("check_in")
        if not ci:
            raise TournamentError(409, "no_check_in", "This tournament has no check-in.")
        state = model.window_state(ci["opens_at"], ci["closes_at"], self._now_iso())
        if state != "open":
            raise TournamentError(409, "check_in_" + state, "The check-in has not opened yet." if state == "not_open" else "The check-in is closed.")
        mine = next((d for d, _ in self.docs.list("entrant", tournament_id=t["id"], account=acc.id)), None)
        if mine is None or mine["status"] not in self.ACTIVE:
            raise TournamentError(409, "not_signed_up", "You have not signed up (or you are on the waiting list).")
        if mine["status"] == "registered":
            self._update("entrant", mine["id"], lambda d: {**d, "status": "confirmed", "checked_in_at": self._now_iso()} if d["status"] == "registered" else None)
            self._update("tournament", t["id"], lambda x: {**x, "entries": {**(x.get("entries") or {}), acc.id: "confirmed"}})
        return self.registration_view(self._get("tournament", t["id"])[0], acc)

    def add_entrant(self, acc, tournament_id, who, seed=None) -> dict:
        """An admin adds a player by hand (an exception: the players sign up themselves). Not counted against the cap's check, but it takes a place."""
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        p = self._account(who)
        old = next((d for d, _ in self.docs.list("entrant", tournament_id=t["id"], account=p.id)), None)
        if old is not None and old["status"] in self.ACTIVE:
            raise TournamentError(409, "already_in", f"{p.username} is already an entrant.")
        self._update("tournament", t["id"], lambda x: {**x, "entries": {**(x.get("entries") or {}), p.id: "confirmed"}})
        if old is not None:
            doc = self._update("entrant", old["id"], lambda d: {**d, "status": "confirmed", "seed": self._seed(seed) if seed is not None else d["seed"], "added_by": acc.id})
        else:
            doc = {"id": self.docs.next_id("entrant"), "tournament_id": t["id"], "account_a": p.id, "status": "confirmed", "seed": self._seed(seed), "group": None,
                   "added_by": acc.id, "created_at": self._now_iso()}
            self.docs.put("entrant", doc["id"], doc, 0, doc["created_at"])
        self._audit(acc, t["id"], "entrant_added", doc["id"], {"account": p.id, "username": p.username, "seed": doc["seed"]})
        self._tell([p.id], {"type": "registered", "tournament": t["id"], "message": f"An admin added you to {t['name']}."})
        return {**doc, "username": p.username}

    @staticmethod
    def _seed(v):
        if v in (None, ""):
            return None
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            raise TournamentError(422, "bad_seed", "A seed is a number.")
        return v

    def edit_entrant(self, acc, entrant_id, status=None, seed=None, group=None, reason=None) -> dict:
        """An admin changes an entrant's seed or group, or withdraws / disqualifies them (a reason is needed for those; what happens to their series is T5)."""
        self._admin(acc)
        if status is not None and status not in ("confirmed", "withdrawn", "disqualified"):
            raise TournamentError(422, "bad_status", "The status is confirmed, withdrawn or disqualified.")
        why = _text(reason, "reason")
        if status in ("withdrawn", "disqualified") and not why:
            raise TournamentError(422, "bad_reason", "Give the reason.")
        before = {}

        def change(d):
            before.update(status=d["status"], seed=d["seed"], group=d["group"])
            if status is not None:
                d["status"] = status
            if seed is not None:
                d["seed"] = self._seed(seed)
            if group is not None:
                d["group"] = _text(group, "group") or None
            return d
        d = self._update("entrant", entrant_id, change)
        if status is not None and status != before["status"]:
            self._update("tournament", d["tournament_id"], lambda x: {**x, "entries": {**(x.get("entries") or {}), d["account_a"]: status}})
            if before["status"] in self.ACTIVE and status not in self.ACTIVE:
                self._promote(d["tournament_id"])
        self._audit(acc, d["tournament_id"], "entrant_changed", d["id"], {"before": before, "after": {"status": d["status"], "seed": d["seed"], "group": d["group"]}}, why)
        return d

    # ---- seeds (T6, plan section 11): computed once when the admin asks, stored with their definition; edited by hand afterwards (edit_entrant) ----------
    def seed_sources(self) -> dict:
        return {"sources": [{"id": k, "label": seeding.LABELS[k]} for k in seeding.SOURCES], "seasons": self.seasons(), "bga": self.bga_history is not None}

    def compute_seeds(self, acc, tournament_id, definition, reason=None) -> dict:
        """Seeds every active entrant (signed up or confirmed) by `definition` (`seeding.check`): rank 1 = the best value; an entrant without a value has no seed (they go
        last). The value and the definition stay in the entrant documents (a recompute is a new admin action in the audit log, it never happens by itself)."""
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        try:
            defn = seeding.check(definition, self.seasons())
        except seeding.SeedError as e:
            raise TournamentError(422, e.code, e.message) from None
        rows = [e for e in self.entrants(t["id"]) if e["status"] in self.ACTIVE]
        if not rows:
            raise TournamentError(409, "no_entrants", "Nobody to seed yet.")
        ids = [e["account_a"] for e in rows]
        if defn["source"] == "manual":
            from ark_nova.accounts.service import lookup_name
            by_name = {lookup_name(e["username"]): e["account_a"] for e in rows}
            order = []
            for name in defn["order"]:
                a = by_name.get(lookup_name(name))
                if a is None:
                    raise TournamentError(422, "not_entrant", f"{name} is not an entrant.")
                if a in order:
                    raise TournamentError(422, "bad_order", f"{name} is listed twice.")
                order.append(a)
            vals = {a: float(len(order) - i) for i, a in enumerate(order)}
            seeds = seeding.ranks(vals, ids)
            vals = {a: None for a in ids}
        else:
            try:
                vals = seeding.values(defn, ids, self.bga_history, self.accounts.ratings_of)
            except seeding.SeedError as e:
                raise TournamentError(503 if e.code == "no_bga" else 422, e.code, e.message) from None
            except Exception:                                              # noqa: BLE001 (BigQuery failed: nothing is written)
                raise TournamentError(503, "seed_lookup_failed", "The BGA Elo lookup failed: try again later.") from None
            seeds = seeding.ranks(vals, ids)
        at = self._now_iso()
        source = {**defn, "at": at, "by": acc.id}
        for e in rows:
            v = vals.get(e["account_a"])
            self._update("entrant", e["id"], lambda x, e=e, v=v: {**x, "seed": seeds[e["account_a"]], "seed_value": round(v, 1) if v is not None else None, "seed_source": source})
        self._audit(acc, t["id"], "seeds_computed", t["id"], {"definition": defn, "seeded": sum(1 for v in seeds.values() if v), "unseeded": sum(1 for v in seeds.values() if not v)}, _text(reason, "reason"))
        out = sorted(self.entrants(t["id"]), key=lambda e: (e.get("seed") is None, e.get("seed") or 0))
        return {"definition": defn, "entrants": [e for e in out if e["status"] in self.ACTIVE]}

    # ---- templates (T9) ------------------------------------------------------------------------------------------------------------------
    def template_list(self, acc) -> list:
        self._admin(acc)
        return templates.listing()

    def template(self, acc, key) -> dict:
        self._admin(acc)
        if key not in templates.TEMPLATES:
            raise TournamentError(404, "no_template", "No such template.")
        return {"key": key, **templates.get(key)}

    def create_from_template(self, acc, key, name=None, registration=None) -> dict:
        """A new tournament with the template's settings and stages (the stages' places in the list become their ids); edited afterwards like any other."""
        tpl = self.template(acc, key)
        t = self._create_with_stages(acc, name or tpl["name"], tpl["settings"], tpl["stages"], registration)
        self._audit(acc, t["id"], "from_template", t["id"], {"template": key})
        return t

    def build_tournament(self, acc, name, settings=None, stages=None, registration=None, players=None) -> dict:
        """The admin wizard's last step: a tournament with its stages at once (stages named by their place in the list, as in the preview). Everything is checked
        first by the preview for `players` entrants, so a mistake creates nothing."""
        self._admin(acc)
        _text(name, "name", True)
        if not stages:
            raise TournamentError(422, "bad_stages", "Give 1 to 12 stages.")
        self.preview_stages(acc, stages, players if players is not None else 8, settings, registration)
        return self._create_with_stages(acc, name, settings, stages, registration)

    def _create_with_stages(self, acc, name, settings, stages, registration) -> dict:
        t = self.create_tournament(acc, name, settings, registration)
        ids = []
        for raw in stages:
            cfg = dict(raw.get("config") or {})
            if "from" in cfg:
                cfg["from"] = ids[cfg["from"]]
            if cfg.get("sources"):
                cfg["sources"] = [{**x, "stage": ids[x["stage"]]} for x in cfg["sources"]]
            ids.append(self.create_stage(acc, t["id"], {**raw, "config": cfg})["id"])
        return self._get("tournament", t["id"])[0]

    # ---- stages and rounds ---------------------------------------------------------------------------------------------------------------
    def create_stage(self, acc, tournament_id, stage) -> dict:
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        st = _model(model.check_stage, stage, check_settings)
        self._check_sources(t, st)
        doc = {"id": self.docs.next_id("stage"), "tournament_id": t["id"], **st, "status": "open", "created_by": acc.id, "created_at": self._now_iso()}
        self.docs.put("stage", doc["id"], doc, 0, doc["created_at"])
        self._update("tournament", t["id"], lambda x: {**x, "stage_ids": [*(x.get("stage_ids") or []), doc["id"]]})
        self._audit(acc, t["id"], "stage_created", doc["id"], {"type": doc["type"], "name": doc["name"], "rounds": len(doc["rounds"])})
        return self._stage_public(doc)

    @staticmethod
    def _stage_public(st: dict) -> dict:
        """A stage as the pages get it: without the coin of its standings (a secret, or a player could know who wins a coin flip before the stage ends)."""
        if not st.get("draw") or "coin" not in st["draw"]:
            return st
        return {**st, "draw": {k: v for k, v in st["draw"].items() if k != "coin"}}

    def _check_sources(self, t: dict, st: dict) -> None:
        """The stages a new stage takes its players from: stages of the same tournament made before it, of a kind that has what is taken."""
        cfg = st["config"]
        wanted = ([{"stage": cfg["from"], "ranks": [1]}] if cfg.get("from") else []) + list(cfg.get("sources") or [])
        for src in wanted:
            if src["stage"] not in (t.get("stage_ids") or []):
                raise TournamentError(422, "bad_source", f"{src['stage']} is not a stage of this tournament made before this one.")
            other, _ = self._get("stage", src["stage"])
            if src.get("take") == "winners":
                if other["type"] != "determination":
                    raise TournamentError(422, "bad_source", "Only a determination stage gives its winners; take the places of a round robin or a league.")
            elif other["type"] not in standings.TABLE_TYPES:
                raise TournamentError(422, "bad_source", f"{other['name']} has no table: places come from a round robin or a league.")

    def draw_stage(self, acc, stage_id, players=None) -> dict:
        """The draw of a generated stage (round robin, league, single / double elimination; `tournaments/brackets.py`): its rounds and every series, the later ones waiting
        for the earlier ones (slots), byes resolved at once. The entrants are the tournament's confirmed ones by seed, or `players` (usernames in seed order, e.g. the ones who
        went on from the stage before, until the standings do it: T4). Once per stage; the seed of the draw is kept."""
        self._admin(acc)
        st, _ = self._get("stage", stage_id)
        if st["type"] not in brackets.TYPES:
            raise TournamentError(409, "not_generated", "Only a round robin, league or elimination stage is drawn; a manual stage gets its series by hand.")
        if st.get("draw"):
            raise TournamentError(409, "drawn", "This stage has been drawn already.")
        t, _ = self._get("tournament", st["tournament_id"])
        seed = secrets.randbits(32)
        rand = random.Random(seed)
        if players is None and (st["config"].get("from") or st["config"].get("sources")):
            entrants = self._entrants_from(t, st)
        elif players is not None:
            if not isinstance(players, list) or not players:
                raise TournamentError(422, "bad_players", "players is a list of usernames, in seed order.")
            accs = [self._account(x) for x in players]
            if len({x.id for x in accs}) != len(accs):
                raise TournamentError(422, "bad_players", "A player is listed twice.")
            entrants = [{"account": x.id, "username": x.username, "seed": i + 1} for i, x in enumerate(accs)]
        else:
            rows = [e for e in self.entrants(t["id"]) if e["status"] == "confirmed"]
            entrants = brackets.order([{"account": e["account_a"], "username": e["username"], "seed": e.get("seed"), "group": e.get("group")} for e in rows], rand)
        if acc.id in {e["account"] for e in entrants}:
            raise TournamentError(403, "own_match", "An admin cannot draw a stage they play in: ask another admin.")
        cfg = st["config"]
        try:
            made = brackets.plan(st["type"], cfg, entrants, rand)
        except brackets.DrawError as e:
            raise TournamentError(422, e.code, e.message) from None
        base = {**(t.get("settings") or {}), **(st.get("settings") or {})}
        maps = cfg.get("maps")

        def proc_of(role):                                                   # (one procedure for the stage, or one per role: "lower", "final", ...)
            if isinstance(maps, dict) and "type" not in maps:
                return maps.get(role) or maps.get("default")
            return maps

        def games_of(spec):                                                  # (the stage's settings per game, for the games a series of this format has)
            return {n: v for n, v in (cfg.get("games") or {}).items() if int(n) <= spec["games"]} or None
        for role, fmt in cfg["formats"].items():                            # (checked before anything is made: a draw is all or nothing)
            spec = _model(model.series_spec, fmt)
            if proc_of(role):
                g = games_of(spec) or {}
                per = [{**base, **g.get(str(n), {})} for n in range(1, spec["games"] + 1)]     # (each game's settings: the stage's, then the game's own)
                _proc(mapproc.check, proc_of(role), base, model.games_to_play(spec), {x.get("game_mode") or map_select.DEFAULT_MODE for x in per}, {x.get("marine_worlds", False) for x in per})
        at = self._now_iso()

        def set_rounds(x):
            old = x.get("rounds") or []
            x["rounds"] = [old[i] if i < len(old) else {"no": i + 1, "name": name, "opens_at": None, "deadline": None, "settings": {}} for i, name in enumerate(made["rounds"])] + old[len(made["rounds"]):]
            x["draw"] = {"seed": seed, "at": at, "by": acc.id, "entrants": [e["account"] for e in entrants], "series": {}, **({"groups": {g: [entrants[i]["account"] for i in v] for g, v in made["groups"].items()}} if made.get("groups") else {}),
                         **({"coin": secrets.randbits(64)} if st["type"] in standings.TABLE_TYPES else {})}
            return x
        self._update("stage", st["id"], set_rounds)
        ids = {}

        def side(x):
            if "entrant" in x:
                return entrants[x["entrant"]]["account"]
            if x.get("bye"):
                return {"bye": True}
            return {"from": ids[x["from"]], "take": x["take"]}
        for item in made["items"]:
            fmt = cfg["formats"].get(item["role"], cfg["formats"]["default"])
            sv = self.create_series(acc, t["id"], side(item["a"]), side(item["b"]), fmt, item["label"], None, st["id"], item["round"], games_of(_model(model.series_spec, fmt)), proc_of(item["role"]))
            ids[item["key"]] = sv["id"]
        self._update("stage", st["id"], lambda x: {**x, "draw": {**x["draw"], "series": ids}})
        self._audit(acc, t["id"], "stage_drawn", st["id"], {"type": st["type"], "seed": seed, "entrants": len(entrants), "series": len(ids)})
        return {**self._stage_public(self._get("stage", st["id"])[0]), "series_count": len(ids)}

    def edit_stage(self, acc, stage_id, name=None, settings=None, rounds=None, reason=None) -> dict:
        """The name, the settings or the rounds (their names, openings and deadlines: an extended deadline is in the audit log with its reason)."""
        self._admin(acc)
        before = {}

        def change(st):
            before.update(name=st["name"], settings=st["settings"], rounds=st["rounds"])
            if name is not None:
                st["name"] = _model(model._text, name, "stage name", True)
            if settings is not None:
                st["settings"] = check_settings(settings)
            if rounds is not None:
                new = _model(model.check_rounds, rounds, check_settings)
                if len(new) < len(st["rounds"]) and any(d.get("stage_id") == st["id"] and (d.get("round") or 0) > len(new) for d, _ in self.docs.list("series", tournament_id=st["tournament_id"])):
                    raise TournamentError(409, "round_in_use", "A round that has series cannot be removed.")
                st["rounds"] = new
            return st
        st = self._update("stage", stage_id, change)
        self._audit(acc, st["tournament_id"], "stage_changed", st["id"], {"before": before, "after": {"name": st["name"], "settings": st["settings"], "rounds": st["rounds"]}}, _text(reason, "reason"))
        return self._stage_public(st)

    def extend_deadline(self, acc, stage_id, round_no, deadline, reason) -> dict:
        """An admin moves a round's deadline (at any time, plan section 10); the players of its series that are not decided are told."""
        self._admin(acc)
        why = _text(reason, "reason")
        if not why:
            raise TournamentError(422, "bad_reason", "Give the reason.")
        at = _model(model.iso_time, deadline, "deadline")
        before = {}

        def change(st):
            rd = next((r for r in st["rounds"] if r["no"] == round_no), None)
            if rd is None:
                raise TournamentError(404, "no_round", f"{st['name']} has no round {round_no}.")
            if rd["opens_at"] and at and at <= rd["opens_at"]:
                raise TournamentError(422, "bad_deadline", "The deadline is before the round opens.")
            before["deadline"] = rd["deadline"]
            rd["deadline"] = at
            return st
        st = self._stage_public(self._update("stage", stage_id, change))
        self._audit(acc, st["tournament_id"], "deadline_extended", f"{st['id']}/{round_no}", {"before": before["deadline"], "after": at}, why)
        who = [x for d, _ in self.docs.list("series", tournament_id=st["tournament_id"]) if d.get("stage_id") == st["id"] and d.get("round") == round_no and d["status"] in ("pending", "open")
               for x in (d["account_a"], d["account_b"])]
        self._tell(who, {"type": "deadline", "stage": st["id"], "round": round_no, "time": at, "message": f"The deadline of {st['name']}, round {round_no} is now {{time}}."})
        return st

    # ---- admin powers (T5, plan section 10): every one needs a reason and is in the audit log ------------------------------------------------
    @staticmethod
    def _why(reason) -> str:
        why = _text(reason, "reason")
        if not why:
            raise TournamentError(422, "bad_reason", "Give the reason.")
        return why

    def _admin_of(self, acc, doc: dict) -> None:
        self._admin(acc)
        self._not_own(acc, doc)

    def _end_running(self, acc, m: dict, why: str) -> dict:
        """Ends the table of a match that is being played (no rating: an admin decides the result); the match is open again afterwards."""
        if m["status"] not in ("starting", "started"):
            return m
        if m["status"] == "starting" or not m.get("game_id"):
            return self._update("match", m["id"], lambda x: {**x, "status": "open", "starting_at": None, "ready": {}} if x["status"] == "starting" else None)
        gid = m["game_id"]
        self._update("match", m["id"], lambda x: {**x, "admin_end": gid})
        if self.live is not None:
            self.live.admin_end(gid, acc.id, why)
        m, _ = self._get("match", m["id"])
        if m["status"] == "started" and m["game_id"] == gid:                  # (no live service, or the hook did not run: open it here)
            m = self._update("match", m["id"], lambda x: {**x, "status": "open", "games": [*x["games"], {"game_id": gid, "status": "ended_by_admin"}], "game_id": None, "seat0": None, "ready": {}}
                             if x["status"] == "started" and x["game_id"] == gid else None)
        return m

    def override_game(self, acc, match_id, winner, reason, public=False) -> dict:
        """An admin sets the winner of a game (played or not; a running game is ended first) or voids it (`winner: "void"`: the game is played again; its rating stays).
        The series and the standings follow."""
        why = self._why(reason)
        if winner not in ("a", "b", "void"):
            raise TournamentError(422, "bad_winner", "winner is a, b or void (the game is played again).")
        m, _ = self._get("match", match_id)
        self._admin_of(acc, m)
        if m["status"] == "cancelled":
            raise TournamentError(409, "cancelled", "This game was cancelled.")
        if winner == "void" and m["status"] != "finished":
            raise TournamentError(409, "not_played", "Only a game that has been played can be voided.")
        m = self._end_running(acc, m, why)
        at = self._now_iso()
        before = m.get("result")
        names = self._names([m["account_a"], m["account_b"]])
        t = (self.docs.get("tournament", m["tournament_id"]) or ({}, 0))[0]

        def change(x):
            if winner == "void":
                return {**x, "status": "open", "games": [*x["games"], {"game_id": (x.get("result") or {}).get("game_id"), "status": "voided", "result": x.get("result"), "reason": why}],
                        "result": None, "game_id": None, "seat0": None, "ready": {}}
            admin = {"by": acc.id, "at": at, "reason": why, "public": bool(public)}
            r = x.get("result")
            if r and r.get("players"):
                idx = next((i for i, p in enumerate(r["players"]) if p["account_id"] == x["account_" + winner]), None)
                r = {**r, "winner": idx, "winner_side": winner, "outcome": "admin", "admin": admin, "original": {"winner": r.get("winner"), "outcome": r.get("outcome")}}
            else:
                r = {"match_id": x["id"], "series_id": x.get("series_id"), "game_no": x.get("game_no"), "tournament_id": x["tournament_id"], "tournament_name": t.get("name"), "game_id": None,
                     "players": [{"account_id": x["account_" + k], "username": names.get(x["account_" + k], x["account_" + k]), "score": None, "map": None, "turns": None} for k in ("a", "b")],
                     "winner": 0 if winner == "a" else 1, "winner_side": winner, "outcome": "admin", "admin": admin, "replay_url": None, "ended_at": at, "recorded_at": at}
            return {**x, "status": "finished", "result": r}
        m = self._update("match", match_id, change)
        self._audit(acc, m["tournament_id"], "game_overridden", m["id"], {"before": {"winner": (before or {}).get("winner"), "outcome": (before or {}).get("outcome")}, "winner": winner}, why, public)
        self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_override", "match": m["id"],
                    "message": f"An admin {'voided the game of ' + m['id'] + ': it is played again' if winner == 'void' else 'set the result of ' + m['id']}" + (f" ({why})." if public else ".")})
        if m.get("series_id"):
            self._recompute_series(m["series_id"])
        return self.view(m["id"], acc)

    def _walkover_score(self, s: dict, winner: str) -> dict:
        spec = model.spec_of(s)
        score = dict(s.get("score") or model.start_score(spec))
        played = len(s.get("counted") or [])
        if spec.get("win_at"):
            score[winner] = max(score[winner], spec["win_at"])
        else:
            score[winner] += model.games_to_play(spec) - played           # (every game still to play goes to the winner)
        return score

    def override_series(self, acc, series_id, winner, score=None, reason=None, public=False, walkover=False) -> dict:
        """An admin sets the result of a series (a walkover, a coin flip): {winner: a | b | draw, score: {a, b}}; `winner: null` takes the admin's result away (the games
        decide again). The games still to play are not needed; a running game is ended without a rating."""
        why = self._why(reason)
        s, _ = self._get("series", series_id)
        self._admin_of(acc, s)
        if s["status"] not in ("open", "finished") or not s["match_ids"]:
            raise TournamentError(409, "not_open", "Only a series whose two players are known can be set.")
        if winner is None:
            if not s.get("override"):
                raise TournamentError(409, "no_override", "This series has no admin's result.")
            self._update("series", series_id, lambda x: {k: v for k, v in x.items() if k != "override"})
        else:
            if winner not in ("a", "b", "draw"):
                raise TournamentError(422, "bad_winner", "winner is a, b or draw.")
            sc = score if score is not None else (self._walkover_score(s, winner) if winner != "draw" else dict(s["score"]))
            if not isinstance(sc, dict) or set(sc) != {"a", "b"} or not all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= model.MAX_GAMES for v in sc.values()):
                raise TournamentError(422, "bad_score", "score is {a: games, b: games}.")
            if (winner == "draw") != (sc["a"] == sc["b"]) or (winner == "a" and sc["a"] < sc["b"]) or (winner == "b" and sc["b"] < sc["a"]):
                raise TournamentError(422, "bad_score", "The score does not fit the winner.")
            for mid in s["match_ids"]:
                m, _ = self._get("match", mid)
                self._end_running(acc, m, why)
            o = {"winner": winner, "score": {"a": sc["a"], "b": sc["b"]}, "walkover": bool(walkover), "by": acc.id, "at": self._now_iso(), "reason": why, "public": bool(public)}
            self._update("series", series_id, lambda x: {**x, "override": o})
        s = self._recompute_series(series_id)
        self._audit(acc, s["tournament_id"], "series_overridden", series_id, {"winner": winner, "score": s["score"], "walkover": bool(walkover)}, why, public)
        self._tell([s["account_a"], s["account_b"]], {"type": "series_override", "series": series_id,
                    "message": f"An admin set the series {series_id}: {s['score']['a']}-{s['score']['b']}" + (f" ({why})." if public else ".") if winner else f"An admin took back the result of {series_id}: its games decide it."})
        return self.series_view(series_id)

    def resolve_affected(self, acc, series_id, choice, reason) -> dict:
        """A series an override reached after it had started: `keep` its result (only the record notes it) or `reset` it (voided, the right player in, played again)."""
        why = self._why(reason)
        s, _ = self._get("series", series_id)
        self._admin_of(acc, s)
        aff = s.get("affected")
        if not aff:
            raise TournamentError(409, "not_affected", "No override reached this series.")
        if choice not in ("keep", "reset"):
            raise TournamentError(422, "bad_choice", "choice is keep or reset.")
        if choice == "keep":
            self._update("series", series_id, lambda x: {**{k: v for k, v in x.items() if k != "affected"}, "kept": [*(x.get("kept") or []), {**aff, "by": acc.id, "reason": why}]})
        else:
            for mid in s["match_ids"]:
                m, _ = self._get("match", mid)
                if m["status"] in ("starting", "started"):
                    self._end_running(acc, m, why)
                self._update("match", mid, lambda x: {**x, "status": "cancelled"} if x["status"] != "cancelled" else None)
            spec = model.spec_of(s)

            def reset(x):
                slot = {k: v for k, v in x["slots"][aff["side"]].items() if k not in ("account", "bye")}
                x["slots"] = {**x["slots"], aff["side"]: {**slot, "account": aff["should_be"]} if aff["should_be"] else slot}
                x["account_" + aff["side"]] = aff["should_be"] or ""
                x.update(status="pending", match_ids=[], score=model.start_score(spec), winner=None, mapstate=None, counted=[], bye=False,
                         voided=[*(x.get("voided") or []), {"match_ids": s["match_ids"], "score": s["score"], "winner": s.get("winner"), "by": acc.id, "reason": why}])
                for k in ("override", "affected"):
                    x.pop(k, None)
                return x
            new = self._update("series", series_id, reset)
            if s["status"] == "finished":
                self._downstream(new)
            self._settle_slots(series_id)
        self._audit(acc, s["tournament_id"], "affected_" + choice, series_id, aff, why)
        return self.series_view(series_id)

    def remove_player(self, acc, tournament_id, who, how, played, reason, public=False) -> dict:
        """Disqualifies (`how: disqualified`) or withdraws (`withdrawn`, on the player's request) a player: a running game is ended without a rating, every series still to
        play is a walkover for the opponent, the played ones are kept or annulled (`played: keep | annul`, asked every time: annulled series leave the standings, SB and
        H2H included); a place waiting for them in a bracket becomes a bye, so the opponent goes on."""
        why = self._why(reason)
        self._admin(acc)
        if how not in ("disqualified", "withdrawn"):
            raise TournamentError(422, "bad_how", "how is disqualified or withdrawn.")
        if played not in ("keep", "annul"):
            raise TournamentError(422, "bad_played", "Say what happens to their played series: keep or annul.")
        t, _ = self._get("tournament", tournament_id)
        p = self._account(who)
        if p.id == acc.id:
            raise TournamentError(403, "own_match", "An admin cannot remove themselves: ask another admin.")
        every = [d for d, _ in self.docs.list("series", tournament_id=t["id"])]
        if any(p.id in (d.get("account_a"), d.get("account_b")) and acc.id in (d.get("account_a"), d.get("account_b")) for d in every):
            raise TournamentError(403, "own_match", "You play against this player: another admin must do this.")
        done = {"walkovers": [], "annulled": [], "byes": []}
        for d in every:
            sides = [x for x in ("a", "b") if d.get("account_" + x) == p.id]
            if not sides:
                continue
            side = sides[0]
            if d["status"] == "finished":
                if played == "annul" and not d.get("bye"):
                    self._update("series", d["id"], lambda x: {**x, "annulled": {"by": acc.id, "reason": why}})
                    done["annulled"].append(d["id"])
            elif d["status"] == "open":
                self.override_series(acc, d["id"], mapproc.other(side), None, f"{p.username} {'was disqualified' if how == 'disqualified' else 'withdrew'}: {why}"[:MAX_TEXT], public, walkover=True)
                if played == "annul":
                    self._update("series", d["id"], lambda x: {**x, "annulled": {"by": acc.id, "reason": why}})
                done["walkovers"].append(d["id"])
            elif d["status"] == "pending":
                def bye(x, side=side):
                    slot = {k: v for k, v in x["slots"][side].items() if k != "account"}
                    x["slots"] = {**x["slots"], side: {**slot, "bye": True, "removed": p.id}}
                    x["account_" + side] = ""
                    return x
                self._update("series", d["id"], bye)
                self._settle_slots(d["id"])
                done["byes"].append(d["id"])
        for e, _ in self.docs.list("entrant", tournament_id=t["id"], account=p.id):
            if e["status"] != how:
                self._update("entrant", e["id"], lambda x: {**x, "status": how})
                self._update("tournament", t["id"], lambda x: {**x, "entries": {**(x.get("entries") or {}), p.id: how}})
                if e["status"] in self.ACTIVE:
                    self._promote(t["id"])
        self._audit(acc, t["id"], "player_" + how, p.id, {"played": played, **done}, why, public)
        self._tell([p.id], {"type": "tournament_removed", "tournament": t["id"], "message": f"You were {'disqualified from' if how == 'disqualified' else 'withdrawn from'} {t['name']}" + (f": {why}." if public else ".")})
        return {"player": p.username, "how": how, "played": played, **done}

    def replace_player(self, acc, stage_id, out, into, reason) -> dict:
        """A reserve takes the place of a player in a stage, before that player's first game in it (their series of the stage have not started)."""
        why = self._why(reason)
        self._admin(acc)
        st, _ = self._get("stage", stage_id)
        po, pi = self._account(out), self._account(into)
        if acc.id in (po.id, pi.id):
            raise TournamentError(403, "own_match", "An admin cannot change their own place: ask another admin.")
        mine = [d for d, _ in self.docs.list("series", tournament_id=st["tournament_id"]) if d.get("stage_id") == st["id"] and d["status"] != "cancelled"]
        theirs = [d for d in mine if po.id in (d.get("account_a"), d.get("account_b"))]
        if not theirs and po.id not in ((st.get("draw") or {}).get("entrants") or []):
            raise TournamentError(404, "not_in_stage", f"{po.username} does not play in {st['name']}.")
        if any(pi.id in (d.get("account_a"), d.get("account_b")) for d in mine) or pi.id in ((st.get("draw") or {}).get("entrants") or []):
            raise TournamentError(409, "already_in", f"{pi.username} plays in {st['name']} already.")
        if any(self._started(d) for d in theirs):
            raise TournamentError(409, "played", f"{po.username} has started a series of {st['name']}: disqualify or withdraw them instead.")
        for d in theirs:
            for side in ("a", "b"):
                if d.get("account_" + side) == po.id:
                    self._put_player(d, side, pi.id)

        def swap(x):
            if x.get("draw"):
                dr = x["draw"]
                dr["entrants"] = [pi.id if a == po.id else a for a in dr["entrants"]]
                if dr.get("groups"):
                    dr["groups"] = {g: [pi.id if a == po.id else a for a in v] for g, v in dr["groups"].items()}
            return x
        self._update("stage", st["id"], swap)
        t, _ = self._get("tournament", st["tournament_id"])
        mine_e = next((e for e, _ in self.docs.list("entrant", tournament_id=t["id"], account=pi.id)), None)
        if mine_e is None:
            self.add_entrant(acc, t["id"], pi.username)
        elif mine_e["status"] != "confirmed":
            self._update("entrant", mine_e["id"], lambda x: {**x, "status": "confirmed"})
            self._update("tournament", t["id"], lambda x: {**x, "entries": {**(x.get("entries") or {}), pi.id: "confirmed"}})
        for e, _ in self.docs.list("entrant", tournament_id=t["id"], account=po.id):
            self._update("entrant", e["id"], lambda x: {**x, "status": "withdrawn"} if x["status"] in self.ACTIVE else None)
            self._update("tournament", t["id"], lambda x: {**x, "entries": {**(x.get("entries") or {}), po.id: "withdrawn"}})
        self._audit(acc, t["id"], "player_replaced", st["id"], {"out": po.id, "in": pi.id, "series": [d["id"] for d in theirs]}, why)
        self._tell([po.id], {"type": "tournament_removed", "tournament": t["id"], "message": f"A reserve takes your place in {st['name']} of {t['name']}."})
        self._tell([pi.id], {"type": "tournament_in", "tournament": t["id"], "message": f"You take a place in {st['name']} of {t['name']}: your series are on /tournament?id={t['id']}"})
        return {"out": po.username, "in": pi.username, "series": [d["id"] for d in theirs]}

    def redraw_stage(self, acc, stage_id, reason, players=None) -> dict:
        """Draws a stage again (the league draw, the groups, a bracket), only while none of its series has started and no stage drawn from it exists."""
        why = self._why(reason)
        self._admin(acc)
        st, _ = self._get("stage", stage_id)
        if not st.get("draw"):
            raise TournamentError(409, "not_drawn", "This stage has not been drawn yet.")
        t, _ = self._get("tournament", st["tournament_id"])
        for other_id in t.get("stage_ids") or []:
            o, _ = self._get("stage", other_id)
            if o.get("draw") and (o["config"].get("from") == st["id"] or any(x["stage"] == st["id"] for x in o["config"].get("sources") or [])):
                raise TournamentError(409, "used", f"{o['name']} was drawn from this stage already.")
        mine = [d for d, _ in self.docs.list("series", tournament_id=t["id"]) if d.get("stage_id") == st["id"] and d["status"] != "cancelled"]
        if any(self._started(d) and not d.get("bye") for d in mine):
            raise TournamentError(409, "started", "A series of this stage has started: it cannot be drawn again.")
        for d in mine:
            for mid in d["match_ids"]:
                self._update("match", mid, lambda x: {**x, "status": "cancelled"} if x["status"] in ("open", "waiting", "not_needed") else None)
            self._update("series", d["id"], lambda x: {**x, "status": "cancelled", "redrawn": True})
        old = st["draw"]
        self._update("stage", st["id"], lambda x: {**{k: v for k, v in x.items() if k != "draw"}, "old_draws": [*(x.get("old_draws") or []), {k: v for k, v in old.items() if k != "coin"}]})
        self._tell([a for d in mine for a in (d.get("account_a"), d.get("account_b"))], {"type": "stage_redrawn", "stage": st["id"], "message": f"{st['name']} of {t['name']} was drawn again: look at your series."})
        self._audit(acc, t["id"], "stage_redrawn", st["id"], {"old_seed": old.get("seed"), "series": len(mine)}, why)
        return self.draw_stage(acc, stage_id, players)

    # ---- deadlines, times, the overdue list and the reminders (plan section 8) ------------------------------------------------------------
    def _deadline_of(self, s: dict, stages: Optional[dict] = None) -> Optional[str]:
        if s.get("deadline"):
            return s["deadline"]
        if not s.get("stage_id"):
            return None
        st = (stages or {}).get(s["stage_id"]) or (self.docs.get("stage", s["stage_id"]) or ({}, 0))[0]
        return next((r.get("deadline") for r in st.get("rounds") or [] if r["no"] == s.get("round")), None)

    def set_series_deadline(self, acc, series_id, deadline, reason) -> dict:
        """The deadline of one series (it overrides its round's; also the way to give a map step more time). The players are told; the time goes as data."""
        why = self._why(reason)
        s, _ = self._get("series", series_id)
        self._admin_of(acc, s)
        at = _model(model.iso_time, deadline, "deadline")
        before = s.get("deadline")
        s = self._update("series", series_id, lambda x: {**x, "deadline": at, "reminded": [r for r in x.get("reminded") or [] if r == "no_time"]})
        self._audit(acc, s["tournament_id"], "series_deadline", series_id, {"before": before, "after": at}, why)
        self._tell([s["account_a"], s["account_b"]], {"type": "deadline", "series": series_id, "time": at, "message": f"The deadline of the series {series_id} is now {{time}}." if at else f"The series {series_id} has no deadline of its own any more."})
        return self.series_view(series_id)

    def propose_series_time(self, acc, series_id, when) -> dict:
        """A player (or an admin) proposes one time for every game of the series still to play ("we play all games on Sat 20:00"); each game is confirmed as before."""
        s, _ = self._get("series", series_id)
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        if acc.id not in (s["account_a"], s["account_b"]):
            self._admin_of(acc, s)
        changed = []
        for mid in s["match_ids"]:
            m, _ = self._get("match", mid)
            if m["status"] in ("open", "waiting"):
                changed.append(self.set_time(acc, mid, when, quiet=True))
        if not changed:
            raise TournamentError(409, "nothing_to_play", "No game of this series is still to play.")
        m = changed[0]
        games = "every game still to play" if len(changed) > 1 else m["id"]
        self._tell([s["account_a"], s["account_b"], *dict.fromkeys(c for x in changed for c in self.casters_of(x))],
                   {"type": "match_time", "series": series_id, "match": m["id"], "time": m["match_time"], "agreed": False,
                    "message": f"{acc.username} proposed a time for the series {series_id} ({games}): {{time}}. Accept it on the tournament page or /match?id={m['id']}" if m["match_time"] else f"The time of the series {series_id} was cleared."})
        return self.series_view(series_id)

    def set_availability(self, acc, tournament_id, text) -> dict:
        """A player's free text for their opponents ("evenings CET, weekends any time")."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        e = next((d for d, _ in self.docs.list("entrant", tournament_id=tournament_id, account=acc.id)), None)
        if e is None:
            raise TournamentError(404, "not_entrant", "You are not an entrant of this tournament.")
        v = " ".join(str(text or "").split())[:200]
        return self._update("entrant", e["id"], lambda x: {**x, "availability": v})

    # ---- the scheduler: preferred play times (a default per account, a copy published per tournament), suggested times for a series, proposing and accepting one
    def _pattern(self, raw) -> Optional[dict]:
        try:
            return timeslots.normalize(raw)
        except timeslots.SlotError as e:
            raise TournamentError(422, "bad_timeslots", str(e))

    def colors_of(self, account_id) -> Optional[tuple]:
        """The profile colours of an account (primary, secondary) or None (live/colors.py)."""
        hit = self.docs.get("colors", str(account_id))
        d = hit[0] if hit else None
        return (d["primary"], d["secondary"]) if d and d.get("primary") else None

    def my_colors(self, acc) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        got = self.colors_of(acc.id)
        return {"primary": got[0] if got else None, "secondary": got[1] if got else None, "palette": lifecolors.PALETTE, "names": lifecolors.NAMES}

    def save_colors(self, acc, primary, secondary) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        try:
            p, s = lifecolors.clean(primary, secondary)
        except ValueError as e:
            raise TournamentError(422, "bad_colors", str(e))
        for _ in range(8):
            hit = self.docs.get("colors", str(acc.id))
            if self.docs.put("colors", str(acc.id), {"account_a": str(acc.id), "primary": p, "secondary": s}, hit[1] if hit else 0, self._now_iso()) is not None:
                return self.my_colors(acc)
        raise TournamentError(409, "busy", "Try again.")

    def my_timeslots(self, acc) -> dict:
        """The account's default play times (the profile's table), or None."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        hit = self.docs.get("timeslots", str(acc.id))
        return {"default": hit[0].get("pattern") if hit else None}

    def save_default_timeslots(self, acc, pattern) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        pat = self._pattern(pattern)
        for _ in range(8):
            hit = self.docs.get("timeslots", str(acc.id))
            if self.docs.put("timeslots", str(acc.id), {"account_a": str(acc.id), "pattern": pat}, hit[1] if hit else 0, self._now_iso()) is not None:
                return {"default": pat}
        raise TournamentError(409, "busy", "Your play times kept changing: try again.")

    def _entrant_of(self, tournament_id, acc) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        e = next((d for d, _ in self.docs.list("entrant", tournament_id=tournament_id, account=acc.id)), None)
        if e is None:
            raise TournamentError(404, "not_entrant", "You are not an entrant of this tournament.")
        return e

    def tournament_timeslots(self, acc, tournament_id) -> dict:
        """What the tournament page's table opens with: the times published to this tournament, else the default (`published` None)."""
        e = self._entrant_of(tournament_id, acc)
        return {"published": e.get("slots"), **self.my_timeslots(acc)}

    def publish_timeslots(self, acc, tournament_id, pattern) -> dict:
        """The player's play times for this tournament (None withdraws them): what the suggestions of their series are made from. The opponents of their open
        series are told that new times can be suggested."""
        e = self._entrant_of(tournament_id, acc)
        pat = self._pattern(pattern)
        self._update("entrant", e["id"], lambda x: {**x, "slots": pat})
        for d, _ in self.docs.list("series", tournament_id=tournament_id, account=acc.id):
            if d["status"] not in ("pending", "open"):
                continue
            if self.changed is not None:                                   # (the series' pages ask for the suggestions again)
                try:
                    self.changed(f"series:{d['id']}")
                except Exception:                                         # noqa: BLE001
                    pass
            other = d["account_b"] if d["account_a"] == acc.id else d["account_a"]
            if pat is not None and other and self._slots_of(tournament_id, other) is not None:
                self._tell([other], {"type": "schedule", "series": d["id"], "message": f"{acc.username} published their play times: suggested times for your series {d['id']} are on the tournament page."})
        return {"published": pat, **self.my_timeslots(acc)}

    def _slots_of(self, tournament_id, account_id) -> Optional[dict]:
        if not account_id:
            return None
        e = next((d for d, _ in self.docs.list("entrant", tournament_id=tournament_id, account=account_id)), None)
        return (e or {}).get("slots")

    def _proposal(self, s: dict) -> Optional[dict]:
        """The time on the next game of a series still to play: {time, by, confirmed, agreed, all_games}, or None."""
        ms = [(self.docs.get("match", mid) or ({}, 0))[0] for mid in s["match_ids"]]
        todo = [m for m in ms if m.get("status") in ("open", "waiting")]
        if not todo or not todo[0].get("match_time"):
            return None
        m = todo[0]
        by = m.get("time_set_by")
        return {"time": m["match_time"], "by": self._names([by]).get(by, by) if by else None, "by_side": "a" if by == m.get("account_a") else "b" if by == m.get("account_b") else None,
                "confirmed": m["time_confirmed"], "agreed": all(m["time_confirmed"].values()), "all_games": all(x.get("match_time") == m["match_time"] for x in todo),
                "passed": m["match_time"][:16] <= self._now_iso()[:16]}

    def _schedule(self, s: dict) -> dict:
        """The scheduler of a series for its players: who has published play times, the suggested times (both published), the current proposal."""
        pub = {x: self._slots_of(s["tournament_id"], s.get("account_" + x)) for x in ("a", "b")}
        out = {"published": {x: pub[x] is not None for x in ("a", "b")}, "suggestions": [], "proposal": self._proposal(s), "need_minutes": timeslots.GAME_MINUTES}
        if s["status"] in ("pending", "open") and all(pub.values()):
            now = datetime.fromtimestamp(self.clock(), timezone.utc)
            dl = self._deadline_of(s)
            until = datetime.fromisoformat(dl) if dl and dl[:16] > self._now_iso()[:16] else None
            try:
                out["suggestions"] = timeslots.suggest(pub["a"], pub["b"], now, until)
            except timeslots.SlotError:
                pass
        return out

    def series_schedule(self, acc, series_id) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        with self.docs.reading():
            s, _ = self._get("series", series_id)
            if acc.id not in (s["account_a"], s["account_b"]):
                self._admin_of(acc, s)
            side = "a" if acc.id == s["account_a"] else "b" if acc.id == s["account_b"] else None
            return {"series": s["id"], "side": side, **self._schedule(s)}

    def accept_series_time(self, acc, series_id, when) -> dict:
        """The player accepts the time proposed to them: every game of the series still to play that has this time is confirmed at once."""
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        s, _ = self._get("series", series_id)
        if acc.id not in (s["account_a"], s["account_b"]):
            raise FORBIDDEN
        at = _iso_time(when)
        side = "a" if acc.id == s["account_a"] else "b"
        done = []
        for mid in s["match_ids"]:
            m, _ = self._get("match", mid)
            if m["status"] in ("open", "waiting") and m.get("match_time") == at and not m["time_confirmed"].get(side):
                done.append(self.confirm_time(acc, mid, at, quiet=True))
        if not done:
            raise TournamentError(409, "time_changed", "That time is no longer proposed: look at it again.")
        if all(all(m["time_confirmed"].values()) for m in done):                # (one notice for the series)
            self._tell([s["account_a"], s["account_b"], *dict.fromkeys(c for x in done for c in self.casters_of(x))],
                       {"type": "match_time", "series": series_id, "match": done[0]["id"], "time": at, "agreed": True, "message": f"The time of the series {series_id} is agreed: {{time}}."})
        return self.series_schedule(acc, series_id)

    NO_TIME_DAYS = 3
    STEP_HOURS = 24
    MISSED_HOURS = 2                          # an agreed time this long in the past is missed: the players simply choose another one (no penalty, owner 2026-12-18)

    def _behind(self, s: dict, now: str, stages: dict) -> list:
        """Why an open series is behind: [{kind, ...}] (deadline passed, a map step waiting long, no time agreed after NO_TIME_DAYS, an override that reached it)."""
        out = []
        if s.get("affected"):
            out.append({"kind": "affected", **s["affected"]})
        if s["status"] != "open":
            return out
        dl = self._deadline_of(s, stages)
        if dl and dl[:16] <= now[:16]:
            out.append({"kind": "deadline_passed", "deadline": dl})
        ms = [(self.docs.get("match", mid) or ({}, 0))[0] for mid in s["match_ids"]]
        cur = next((m for m in ms if m.get("status") == "open"), None)
        if cur is not None and s.get("mapstate"):
            step = mapproc.waiting(s["mapstate"], cur["game_no"])
            g = (s["mapstate"].get("games") or {}).get(str(cur["game_no"])) or {}
            times = [(step or {}).get("since"), (g.get("log") or [{}])[-1].get("at"), *[b.get("at") for b in s["mapstate"].get("bans") or []]]
            since = max([x for x in times if x] or [now])
            if step and step["kind"] != "admin" and _hours_between(since, now) >= self.STEP_HOURS:
                out.append({"kind": "map_step", "step": step["kind"], "sides": step.get("sides") or [step.get("side")], "since": since})
        if cur is not None and not (cur.get("match_time") and all(cur["time_confirmed"].values())) and s.get("opened_at") and _hours_between(s["opened_at"], now) >= 24 * self.NO_TIME_DAYS:
            out.append({"kind": "no_time", "since": s["opened_at"]})
        return out

    def overdue(self, acc, tournament_id) -> dict:
        """The admin's list of the series that are behind (nothing is done automatically: the admin extends, steps in or settles, plan section 8)."""
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        stages = {x: self._get("stage", x)[0] for x in t.get("stage_ids") or []}
        now = self._now_iso()
        rows = []
        for d, _ in self.docs.list("series", tournament_id=t["id"]):
            why = self._behind(d, now, stages)
            if why:
                rows.append({"series": d["id"], "label": d["label"], "stage_id": d.get("stage_id"), "round": d.get("round"), "players": [d["account_a"], d["account_b"]], "deadline": self._deadline_of(d, stages), "why": why})
        names = self._names([a for r in rows for a in r["players"]])
        for r in rows:
            r["players"] = [names.get(a, a) for a in r["players"]]
        return {"tournament": t["id"], "now": now, "series": rows}

    REMINDERS = (("48h", 48), ("24h", 24))

    def tick(self) -> dict:
        """The hourly reminders (a Worker cron calls `POST /internal/tournaments/tick`): the deadline in 48 h, in 24 h, no time agreed after NO_TIME_DAYS. Each is sent
        once per series (`reminded`, written before the notice: a repeated or a late tick sends nothing twice; a late one sends only the nearest deadline reminder)."""
        now = self._now_iso()
        sent = 0
        accepted = self._bga_tick(now)
        for t in self.tournaments():
            if t.get("archived"):
                continue
            stages = {x: (self.docs.get("stage", x) or ({}, 0))[0] for x in t.get("stage_ids") or []}
            for d, _ in self.docs.list("series", tournament_id=t["id"]):
                if d["status"] != "open":
                    continue
                had = set(d.get("reminded") or [])
                dl = self._deadline_of(d, stages)
                notices, marks = [], set()
                if dl and dl[:16] > now[:16]:
                    left = _hours_between(now, dl)
                    if left <= 24 and "24h" not in had:
                        marks |= {"24h", "48h"}
                    elif left <= 48 and "48h" not in had:
                        marks |= {"48h"}
                    if marks:
                        notices.append({"type": "reminder", "series": d["id"], "time": dl, "message": f"The deadline of your series {d['id']} is {{time}}."})
                if "no_time" not in had and any(x["kind"] == "no_time" for x in self._behind(d, now, stages)):
                    marks.add("no_time")
                    notices.append({"type": "reminder", "series": d["id"], "message": f"Your series {d['id']} has no agreed time yet: propose one on its match page."})
                if not marks:
                    continue
                mine = {}

                def mark(x):
                    if marks <= set(x.get("reminded") or []):
                        return None
                    mine["yes"] = True
                    return {**x, "reminded": sorted(set(x.get("reminded") or []) | marks)}
                self._update("series", d["id"], mark)
                if mine.get("yes"):
                    for n in notices:
                        self._tell([d["account_a"], d["account_b"]], n)
                        sent += 1
        return {"now": now, "sent": sent, "bga_accepted": accepted}

    # ---- standings (T4) and the players of the stages made from them ---------------------------------------------------------------------
    @staticmethod
    def _counted(s: dict) -> Optional[dict]:
        """A finished series as a result of the standings (a bye, an annulled series, a series without a result: none). Game wins without a head start."""
        if s.get("status") != "finished" or s.get("bye") or s.get("annulled") or not s.get("account_a") or not s.get("account_b") or s.get("winner") not in ("a", "b", "draw"):
            return None
        spec = model.spec_of(s)
        hs = spec.get("head_start") or {}
        score = s.get("score") or {"a": 0, "b": 0}
        return {"a": s["account_a"], "b": s["account_b"], "ga": score["a"] - (hs.get("wins", 0) if hs.get("slot") == "a" else 0),
                "gb": score["b"] - (hs.get("wins", 0) if hs.get("slot") == "b" else 0), "winner": s["winner"], "per_game": spec["scoring"] == "per_game"}

    def _tables(self, st: dict, stages: Optional[list] = None, series: Optional[list] = None) -> list:
        """The tables of a drawn round robin (one per group) or league (one): [{"group", "rows" (with usernames), "complete", "tiebreak_needed", ...}]."""
        draw = st.get("draw")
        if st["type"] not in standings.TABLE_TYPES or not draw:
            return []
        if series is None:
            series = [d for d, _ in self.docs.list("series", tournament_id=st["tournament_id"])]
        if stages is None:
            t = (self.docs.get("tournament", st["tournament_id"]) or ({}, 0))[0]
            stages = [self._get("stage", x)[0] for x in t.get("stage_ids") or []]
        tb_ids = {x["id"] for x in stages if x["type"] == "tiebreak" and x["config"].get("from") == st["id"]}
        tiebreaks = [r for r in (self._counted(d) for d in series if d.get("stage_id") in tb_ids) if r]
        mine = [d for d in series if d.get("stage_id") == st["id"] and d["status"] != "cancelled"]
        groups = draw.get("groups") or {"": draw["entrants"]}
        names = self._names(draw["entrants"])
        out = []
        for g, members in groups.items():
            inside = set(members)
            own = [d for d in mine if d.get("account_a") in inside and d.get("account_b") in inside]
            complete = bool(own) and all(d["status"] == "finished" for d in own)
            tbl = standings.table(members, [r for r in (self._counted(d) for d in own) if r], st["config"].get("standings"), complete, tuple(tiebreaks), draw.get("coin"))
            for row in tbl["rows"]:
                row["username"] = names.get(row["account"], row["account"])
            out.append({"group": g or None, **tbl, "tiebreak_needed": [[names.get(p, p) for p in b] for b in tbl["tiebreak_needed"]], "_needed": tbl["tiebreak_needed"]})
        return out

    def preview_stages(self, acc, raw_stages, players, settings=None, registration=None) -> dict:
        """What a chain of stages would make for `players` entrants, before anything is created (the admin's setup form): per stage its players, rounds, series,
        byes and the most games one player can play. Nothing is stored. A later stage names an earlier one by its place in the list (`from: 0`, `sources: [{stage: 0, ...}]`).
        The wizard also sends the tournament's `settings` and `registration`: checked the same way as when they are stored (an error names the part)."""
        self._admin(acc)
        if settings is not None:
            check_settings(settings)
        if registration is not None:
            _model(model.check_registration, registration)
        if not isinstance(raw_stages, list) or not 1 <= len(raw_stages) <= 12:
            raise TournamentError(422, "bad_stages", "Give 1 to 12 stages.")
        if not isinstance(players, int) or isinstance(players, bool) or not 2 <= players <= brackets.MAX_ENTRANTS:
            raise TournamentError(422, "bad_players", f"players is 2 to {brackets.MAX_ENTRANTS}.")
        out = []

        def ref(x, i):
            if not isinstance(x, int) or isinstance(x, bool) or not 0 <= x < i:
                raise TournamentError(422, "bad_config", f"Stage {i + 1} must take its players from a stage before it in the list" + (" (the first stage cannot: it has no stage before it)." if i == 0 else "."))
            return out[x]

        for i, raw in enumerate(raw_stages):
            kind, cfg = (raw or {}).get("type"), dict((raw or {}).get("config") or {})
            if kind not in brackets.TYPES or kind == "manual":
                raise TournamentError(422, "bad_type", f"Stage {i + 1}: the type is one of {', '.join(t for t in brackets.TYPES if t != 'manual')}.")
            src = cfg.get("from") if kind in brackets.FROM_TYPES else None
            srcs = cfg.get("sources") if kind not in brackets.FROM_TYPES else None
            if kind in brackets.FROM_TYPES:
                cfg["from"] = "TG0"
            if srcs is not None:
                cfg["sources"] = [{**x, "stage": "TG0"} if isinstance(x, dict) else x for x in srcs] if isinstance(srcs, list) else srcs
            try:
                whole = model.check_stage({**(raw or {}), "name": (raw or {}).get("name") or STAGE_NAMES.get(kind, kind), "config": cfg}, check_settings)  # (as create_stage checks it)
                cfg = brackets.check_config(kind, cfg, model.series_spec)
                if settings is not None:                                     # (the map packs of the tournament decide the pool: checked only when they are given)
                    self._check_maps(whole, settings)
            except (brackets.DrawError, model.ModelError) as e:
                raise TournamentError(422, e.code, f"Stage {i + 1}: {e.message}")
            except TournamentError as e:
                raise TournamentError(e.status, e.code, f"Stage {i + 1}: {e.message}")
            if kind in brackets.FROM_TYPES:
                before = ref(src, i)
                tables = before["tables"]
                n = min(cfg["top"], before["smallest"]) * tables if kind == "playoff" else 2 * tables if kind == "determination" else 0
            elif srcs is not None:
                n = 0
                for x in srcs:
                    before = ref((x or {}).get("stage"), i)
                    n += before["winners"] if (x or {}).get("take") == "winners" else len([r for r in x.get("ranks", []) if r <= before["smallest"]]) * before["tables"]
            else:
                n = players if i == 0 else out[-1]["players"]
            row = {"type": kind, "name": (raw or {}).get("name") or STAGE_NAMES.get(kind, kind), "players": n}
            if kind == "tiebreak":
                row.update(rounds=[], series=0, byes=0, games_most=0, per_player_games=0, tables=1, smallest=n, winners=0, note="played only when a tie needs it")
                out.append(row)
                continue
            if n < 2:
                raise TournamentError(422, "too_few", f"Stage {i + 1} would have {n} players.")
            ents = [{"entrant": k, "group": None} for k in range(n)]
            try:
                p = brackets.plan(kind, cfg, ents, random.Random(0))
            except brackets.DrawError as e:
                raise TournamentError(422, e.code, f"Stage {i + 1}: {e.message}")
            fmts = cfg["formats"]
            def games(role):
                return model.games_to_play(model.series_spec(fmts.get(role) or fmts["default"]))
            real = [it for it in p["items"] if not (it["a"].get("bye") or it["b"].get("bye"))]
            rounds = [{"name": name, "series": sum(1 for it in real if it["round"] == r + 1), "byes": sum(1 for it in p["items"] if it["round"] == r + 1) - sum(1 for it in real if it["round"] == r + 1)}
                      for r, name in enumerate(p["rounds"])]
            if kind in standings.TABLE_TYPES:
                per = max(sum(1 for it in real if k in (it["a"].get("entrant"), it["b"].get("entrant"))) for k in range(n))
                most = per * games("default")
                groups = p.get("groups") or {"": list(range(n))}
                tables, smallest, winners = len(groups), min(len(v) for v in groups.values()), len(groups)
            else:
                path = [it for it in real if it["role"] != "third_place"]
                most = sum(max(games(it["role"]) for it in path if it["round"] == r) for r in sorted({it["round"] for it in path}))
                tables, smallest, winners = 1, n, 1 if kind != "determination" else len(real)
            row.update(rounds=rounds, series=len(real), byes=sum(r["byes"] for r in rounds), games_most=sum(games(it["role"]) for it in real), per_player_games=most,
                       tables=tables, smallest=smallest, winners=winners)
            out.append(row)
        return {"players": players, "stages": [{k: v for k, v in r.items() if k not in ("tables", "smallest", "winners")} for r in out]}

    @staticmethod
    def _check_maps(st: dict, tour_settings: dict) -> None:
        """The map procedure of a stage for each format it plays, with the settings its games get (as `draw_stage` checks it before a draw)."""
        cfg, maps = st["config"], st["config"].get("maps")
        if not maps:
            return
        base = {**tour_settings, **(st.get("settings") or {})}
        for role, fmt in (cfg.get("formats") or {}).items():
            proc = (maps.get(role) or maps.get("default")) if isinstance(maps, dict) and "type" not in maps else maps
            if not proc:
                continue
            spec = _model(model.series_spec, fmt)
            per = [{**base, **(cfg.get("games") or {}).get(str(n), {})} for n in range(1, spec["games"] + 1)]
            _proc(mapproc.check, proc, base, model.games_to_play(spec), {x.get("game_mode") or map_select.DEFAULT_MODE for x in per}, {x.get("marine_worlds", False) for x in per})

    def standings(self, stage_id) -> dict:
        """The public standings of a round robin / league stage."""
        st, _ = self._get("stage", stage_id)
        if st["type"] not in standings.TABLE_TYPES:
            raise TournamentError(409, "no_table", "Only a round robin or a league has standings.")
        return {"stage": {"id": st["id"], "name": st["name"], "type": st["type"]}, "drawn": bool(st.get("draw")),
                "tables": [{k: v for k, v in x.items() if k != "_needed"} for x in self._tables(st)]}

    def _entrants_from(self, t: dict, st: dict) -> list:
        """The players of a stage made from the stages before it, in seed order (with `block` = the table / pair they come from, for a determination or tiebreak)."""
        cfg = st["config"]

        def tables_of(sid):
            src, _ = self._get("stage", sid)
            if not src.get("draw"):
                raise TournamentError(409, "not_drawn", f"{src['name']} has not been drawn yet.")
            return src, self._tables(src)

        def taken(tbl, ranks):
            try:
                return standings.take(tbl, ranks)
            except standings.StandingsError as e:
                names = self._names(e.players)
                who = f" ({', '.join(names.get(p, p) for p in e.players)})" if e.players else ""
                raise TournamentError(409, e.code, f"{e.message}{who}" if tbl.get("group") is None else f"Group {tbl['group']}: {e.message}{who}") from None
        out = []
        if st["type"] == "determination":
            _, tables = tables_of(cfg["from"])
            for tbl in tables:
                for p in taken(tbl, cfg["ranks"]):
                    out.append({"account": p, "block": tbl["group"] or ""})
        elif st["type"] == "tiebreak":
            _, tables = tables_of(cfg["from"])
            for tbl in tables:
                if not tbl["complete"]:
                    raise TournamentError(409, "not_complete", "The stage before has series still to play.")
                for k, block in enumerate(tbl["_needed"]):
                    for p in block:
                        out.append({"account": p, "block": f"{tbl['group'] or ''}{'' if len(tbl['_needed']) == 1 else ' ' + str(k + 1)}".strip()})
            if not out:
                raise TournamentError(409, "no_ties", "No tie of the stage before needs a tiebreak match.")
        else:
            sources = [{"stage": cfg["from"], "ranks": list(range(1, cfg["top"] + 1))}] if st["type"] == "playoff" else cfg["sources"]
            for src in sources:
                if src.get("take") == "winners":
                    other, _ = self._get("stage", src["stage"])
                    keys = list(((other.get("draw") or {}).get("series") or {}).values())
                    if not keys:
                        raise TournamentError(409, "not_drawn", f"{other['name']} has not been drawn yet.")
                    for sid in keys:
                        s, _ = self._get("series", sid)
                        if s["status"] != "finished" or s.get("winner") not in ("a", "b"):
                            raise TournamentError(409, "not_complete", f"{other['name']} has series still to decide ({sid}).")
                        out.append({"account": s["account_" + s["winner"]]})
                    continue
                _, tables = tables_of(src["stage"])
                by_rank = [taken(tbl, src["ranks"]) for tbl in tables]
                for i in range(len(src["ranks"])):                          # (by place, then by group: A1, B1, A2, B2 ...)
                    out.extend({"account": got[i]} for got in by_rank)
        if len({e["account"] for e in out}) != len(out):
            raise TournamentError(409, "twice", "A player would come into this stage twice: check the sources.")
        names = self._names([e["account"] for e in out])
        return [{**e, "username": names.get(e["account"], e["account"]), "seed": i + 1} for i, e in enumerate(out)]

    # ---- the audit log ------------------------------------------------------------------------------------------------------------------
    def _audit(self, acc, tournament_id: str, action: str, target: str, detail: Optional[dict] = None, reason: str = "", public: bool = False) -> None:
        doc = {"id": self.docs.next_id("audit"), "tournament_id": tournament_id, "account_a": acc.id, "action": action, "target": target, "detail": detail or {},
               "reason": reason or "", "public": bool(public), "at": self._now_iso()}
        self.docs.put("audit", doc["id"], doc, 0, doc["at"])

    def audit(self, acc, tournament_id) -> list[dict]:
        """Every admin change of a tournament, newest first (admins)."""
        self._admin(acc)
        rows = [d for d, _ in self.docs.list("audit", tournament_id=tournament_id, limit=5000)]
        names = self._names([d["account_a"] for d in rows])
        return [{**d, "actor": names.get(d["account_a"], d["account_a"])} for d in reversed(rows)]

    def results(self, acc, tournament_id) -> dict:
        """The stored results of a tournament (admins): every finished match in playing order and every decided series (docs/casting_plan.md 4.4; the reports are built elsewhere).
        The colleague's spreadsheets read this shape: keep it as it is (a change gets a new version and is announced first, docs/tournament_revamp_plan.md section 9)."""
        self._admin(acc)
        t, _ = self._get("tournament", tournament_id)
        return {"tournament": {"id": t["id"], "name": t["name"]},
                "matches": [d["result"] for d, _ in self.docs.list("match", tournament_id=t["id"]) if d["status"] == "finished" and d.get("result")],
                "series": [{"series_id": d["id"], "format": d["format"], "players": {"a": d["account_a"], "b": d["account_b"]}, "score": d["score"], "winner": d["winner"], "match_ids": d["match_ids"]}
                           for d, _ in self.docs.list("series", tournament_id=t["id"]) if d["status"] == "finished"]}
