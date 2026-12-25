"""Scavenging a game (owner 2026-12-23): two players play an existing game again, from its start, each in the place of one of the original players.

A game comes in one of two ways: a random one of the database by filters (`find`: Elo, point difference, expansion, maps, dates; no conceded games), or the id of a table, of BGA
(digits) or of this site (`p2612200001`). `Source` is what is read from it:
- `public`: what the players see before and during the game: the table, the original players in seat order (name, Elo, map), the expansion, the date;
- `outcome`: how the original game ended (scores, winner, turns): shown where the game is chosen (`result` of `look` / `find`), in the lobby and when the new game is over, never at the table;
- `options` + `tail_seed`: the start of the new game (`engine/opening.py`). They hold the order of the decks: they go to the table keeper and never to a page.

The log of a BGA game is one the site has (the collected logs, the ones the extension brought: `read_log`), else the host's browser brings it with the extension, as for a replay:
not before both players are in the lobby and the host starts the game (`bring`, owner 2026-12-23). Until then the lobby knows what the search has shown of the game, or only its id.
The search runs on a table of its own (`scripts/setup_scavenging_index.py`, setting `BQ_SCAVENGING_TABLE`; without it there is no random search).
"""
import dataclasses
import datetime
import logging
import random
import re
import threading
import time
from collections import OrderedDict

from ark_nova import data
from ark_nova.data import map_quirks
from ark_nova.engine.bonuses import draw_conservation_bonuses
from ark_nova.engine.opening import without_opening
from ark_nova.engine.rng import Rng
from ark_nova.live.lobbies import SCAVENGING, LobbyError
from ark_nova.parser.log import parse_log
from ark_nova.parser.verify import verify_log
from ark_nova.replay.builder import _draft_rounds
from ark_nova.replay.config import game_from_log, infer_maps
from ark_nova.storage.index import TableRecord, map_id

log = logging.getLogger(__name__)

BGA_ID = re.compile(r"^\d{6,12}$")
PARK_ID = re.compile(r"^(E\d{1,9}|p\d{10,14})$")
LOG_SEED = 1                                   # the cards the log never shows are shuffled as in fork #000 of the table (replay/fork.py DEFAULT_SEED)
KEEP = 32                                      # sources kept in memory (a few KB each; the log itself is not kept)
ELO_RANGE, DIFF_RANGE = (0, 1200), (0, 200)


@dataclasses.dataclass(frozen=True)
class Source:
    public: dict
    outcome: dict
    options: dict
    tail_seed: int


class NeedsLog(LobbyError):
    def __init__(self, table_id: str):
        super().__init__("The log of this game is not here yet: get it from BGA first.", 409, "needs_log")
        self.table_id = table_id


def _map_name(mid: str) -> str:
    try:
        return str(data.map_by_id(mid)["name"])
    except KeyError:
        return mid


def _player(name, elo, mid) -> dict:
    return {"name": str(name or ""), "elo": elo if isinstance(elo, int) else None, "map": mid, "map_name": _map_name(mid) if mid else None}


def from_log(raw: dict, rec: TableRecord) -> Source:
    """The start of a BGA game from its log. LobbyError when the log does not tell all of it."""
    parsed = parse_log(raw)
    ids = [str(p.id) for p in parsed.players]
    maps = None
    if rec.player_maps and all(i in rec.player_maps for i in ids):
        maps = [rec.player_maps[i] for i in ids]
    elif rec.same_map:                                               # (as replay/view.py `build_replay_view`)
        one = next((m for m in infer_maps(parsed, ids) if m), None)
        maps = [one, one] if one else None
    if maps is not None and parsed.moves:                            # (`game_from_log` takes the maps in seat order: first player first)
        from ark_nova.parser.setup import extract_setup
        by_id = dict(zip(ids, maps))
        maps = [by_id[s] for s in extract_setup(parsed).seats]
    setup, cfg, seed = game_from_log(parsed, maps=maps, marine_worlds=rec.marine_worlds if rec.player_maps else None, base_projects=list(rec.base_projects) or None,
                                     arena=rec.arena, peaceful=rec.peaceful)
    if len(setup.seats) != 2:
        raise LobbyError("Only games of two players can be scavenged.", 422, "bad_game")
    if not all(cfg.map_known):
        raise LobbyError("The maps of this game could not be read.", 422, "bad_game")
    played = [map_quirks.base_map_id(m) for m in cfg.maps]           # (the map as it is printed, not BGA's old bug of 6a)
    first_order = parsed.turn_markers[0][0] if parsed.turn_markers else 10 ** 12
    first_turn = next((m.index for m in parsed.moves if any(e.order > first_order for e in m.events)), len(parsed.moves))
    offers = None
    if cfg.marine_worlds:
        rounds, _ = _draft_rounds(parsed, setup.seats, first_turn)
        first = [next((r[2] for r in seat if r[1] == "pick1"), None) for seat in rounds]
        if all(f and len(f) == 3 for f in first) and len(set(first[0] + first[1])) == 6:
            offers = first
    spare = draw_conservation_bonuses(Rng(LOG_SEED), cfg.marine_worlds)          # (a log that never shows one of the bonuses on offer: 3 of 113)
    bonuses = {th: [dict(b) for b in (cfg.conservation_bonuses or {}).get(th, [])] for th in spare}
    taken = [b for bs in bonuses.values() for b in bs]
    pool = [b for bs in spare.values() for b in bs if b not in taken]
    for th, want in spare.items():
        while len(bonuses[th]) < len(want) and pool:
            bonuses[th].append(pool.pop(0))
    names = {str(p.id): p.name for p in parsed.players}
    options = {"game_mode": "original", "marine_worlds_flag": bool(cfg.marine_worlds), "confirm_turns": True, **({"peaceful": True} if cfg.peaceful else {}),
               "opening": {"kind": "log", "maps": played, "base_projects": list(cfg.base_projects), "conservation_bonuses": bonuses, "offers": offers,
                           "action_cards": [[[c.type, c.variant] for c in seat] for seat in cfg.action_cards], "main_order": list(seed.main_order), "endgame_order": list(seed.endgame_order)}}
    turns = [max((t.number for t in parsed.normal_turns.turns if str(t.player) == pid), default=0) for pid in setup.seats]
    ranks = {str(r.get("id")): r.get("rank") for r in parsed.result or [] if isinstance(r, dict)}
    scores = [parsed.final_scores.get(pid) for pid in setup.seats]
    conceded = setup.seats.index(str(parsed.conceded)) if parsed.conceded is not None and str(parsed.conceded) in setup.seats else None
    if conceded is not None:
        winner = 1 - conceded
    else:
        rk = [ranks.get(pid) for pid in setup.seats]
        winner = rk.index(min(rk)) if None not in rk and rk[0] != rk[1] else (None if None in scores or scores[0] == scores[1] else scores.index(max(scores)))
    elos = {k: rec.elos.get(k) for k in setup.seats} if rec.elos else {}
    when = next((m.time for m in parsed.moves if m.time), None)
    public = {"table_id": str(parsed.table_id), "origin": "bga", "marine_worlds": bool(cfg.marine_worlds), "peaceful": bool(cfg.peaceful), "date": time.strftime("%Y-%m-%d", time.gmtime(when)) if when else None,
              "players": [_player(names.get(pid), elos.get(pid), played[i]) for i, pid in enumerate(setup.seats)]}
    return Source(public, {"scores": scores, "winner": winner, "conceded": conceded, "turns": turns}, options, LOG_SEED)


def from_record(record: dict, table_id: str) -> Source:
    """The start of a game of this site from its record (live/archive.py)."""
    opts = dict(record.get("options") or {})
    if not opts or record.get("tail_seed") is None or record.get("status") not in ("finished", "conceded"):
        raise LobbyError("This game cannot be scavenged.", 422, "bad_game")
    if opts.get("opening") is None:                                   # (a game that was scavenged itself keeps its opening)
        opts["opening"] = {"kind": "moves", "setup": [a["action"] for a in record.get("actions") or [] if a["action"].get("kind") == "choose_map"]}
    res = record.get("result") or {}
    stats = (record.get("stats") or {}).get("players") if isinstance(record.get("stats"), dict) else record.get("stats")
    turns = [int(s.get("turns") or 0) for s in stats] if stats and len(stats) == 2 else None
    maps = [str(m) for m in record.get("maps") or []] or [None, None]
    names = (list(record.get("names") or []) + ["", ""])[:2]
    when = record.get("created_at")
    scores = list(res.get("scores") or [None, None])
    public = {"table_id": table_id, "origin": "park", "marine_worlds": bool(opts.get("marine_worlds_flag")), "peaceful": bool(opts.get("peaceful")),
              "date": time.strftime("%Y-%m-%d", time.gmtime(when / 1000)) if isinstance(when, (int, float)) else None, "players": [_player(names[i], None, maps[i]) for i in (0, 1)],
              **({"ark960": True} if opts.get("game_mode") == "ark960" else {})}
    return Source(public, {"scores": scores, "winner": res.get("winner"), "conceded": res.get("conceded"), "turns": turns}, opts, int(record["tail_seed"]))


def filters(body: dict) -> dict:
    """The filters of a search, checked: {min_elo, max_diff, marine_worlds: None | bool, maps: None | the ids both players' maps must be among, date_from, date_to: None | YYYY-MM-DD}."""
    def number(key, default, low, high):
        v = body.get(key, default)
        if v is None:
            return default
        if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
            raise LobbyError(f"{key} must be a whole number from {low} to {high}.", 422, "bad_filter")
        return v
    def day(key):
        v = body.get(key)
        if v in (None, ""):
            return None
        try:
            return datetime.date.fromisoformat(v).isoformat()
        except (TypeError, ValueError):
            raise LobbyError(f"{key} must be a date like 2026-12-23.", 422, "bad_filter")
    mw, maps = body.get("marine_worlds"), body.get("maps")
    if mw is not None and not isinstance(mw, bool):
        raise LobbyError("marine_worlds must be true, false or null.", 422, "bad_filter")
    if maps is not None:
        known = map_ids()
        if not isinstance(maps, list) or not maps or any(m not in known for m in maps):
            raise LobbyError("maps must be a list of map ids.", 422, "bad_filter")
        maps = [m for m in known if m in maps]
        maps = None if len(maps) == len(known) else maps
    return {"min_elo": number("min_elo", 0, *ELO_RANGE), "max_diff": number("max_diff", None, *DIFF_RANGE), "marine_worlds": mw, "maps": maps, "date_from": day("date_from"), "date_to": day("date_to")}


def map_ids() -> list:
    return [m["id"] for m in data.maps() if m.get("geometry") and m["id"] not in ("0", "A")]


class BigQueryFinder:
    """Random games of the search table (one row per finished two-player game that nobody conceded). A query brings `POOL` games; the next searches with the same filters take
    from them, so "Another game" costs nothing. At most `QUERIES_PER_DAY` queries a day: the search never uses up the free terabyte of the month."""
    POOL, POOL_TTL, QUERIES_PER_DAY = 200, 3600.0, 200

    def __init__(self, table: str, client=None):
        self.table, self._client = table, client
        self._pools: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self._day, self._spent = None, 0

    def pick(self, f: dict, skip: str | None = None) -> dict | None:
        key = (f["min_elo"], f["max_diff"], f["marine_worlds"], tuple(f["maps"] or ()), f["date_from"], f["date_to"])
        with self._lock:
            hit = self._pools.get(key)
            if hit is None or not hit[1] or time.monotonic() - hit[0] > self.POOL_TTL:
                day = time.strftime("%Y-%m-%d", time.gmtime())
                if day != self._day:
                    self._day, self._spent = day, 0
                if self._spent >= self.QUERIES_PER_DAY:
                    raise LobbyError("No more new searches today: enter a table ID, or try again tomorrow.", 429, "daily_limit")
                self._spent += 1
                rows = self._query(f)
                random.shuffle(rows)
                hit = (time.monotonic(), rows)
                self._pools[key] = hit
                while len(self._pools) > 50:
                    self._pools.popitem(last=False)
            while hit[1]:
                row = hit[1].pop()
                if str(row["table_id"]) != str(skip):
                    return row
        return None

    def _query(self, f: dict) -> list:
        from google.cloud import bigquery                          # the `gcp` extra
        self._client = self._client or bigquery.Client()
        P = bigquery.ScalarQueryParameter
        where, params = ["elo_low >= @elo"], [P("elo", "INT64", f["min_elo"]), P("k", "INT64", self.POOL)]
        for name, kind, value, sql in (("diff", "INT64", f["max_diff"], "score_diff <= @diff"), ("mw", "BOOL", f["marine_worlds"], "marine_worlds = @mw"),
                                       ("date_from", "DATE", f["date_from"], "played_on >= @date_from"), ("date_to", "DATE", f["date_to"], "played_on <= @date_to")):
            if value is not None:
                where.append(sql)
                params.append(P(name, kind, value))
        if f["maps"] is not None:                                   # (both players' maps; the table has BGA's names: "Map 1a: ...")
            where.append("NOT EXISTS (SELECT 1 FROM UNNEST(players) p WHERE NOT EXISTS (SELECT 1 FROM UNNEST(@maps) m WHERE STARTS_WITH(p.map, CONCAT('Map ', m, ':'))))")
            params.append(bigquery.ArrayQueryParameter("maps", "STRING", f["maps"]))
        sql = f"SELECT table_id, played_on, marine_worlds, players FROM `{self.table}` WHERE {' AND '.join(where)} ORDER BY RAND() LIMIT @k"
        rows = self._client.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result()
        out = []
        for r in rows:
            r = dict(r)
            scores, turns = [p["score"] for p in r["players"]], [p["turns"] for p in r["players"]]
            out.append({"table_id": str(r["table_id"]), "origin": "bga", "marine_worlds": bool(r["marine_worlds"]), "date": str(r["played_on"]) if r.get("played_on") else None,
                        "players": [_player(p["name"], p["elo"], map_id(str(p["map"]))) for p in r["players"]],
                        "result": {"scores": scores, "turns": turns, "conceded": None, "winner": None if None in scores or scores[0] == scores[1] else scores.index(max(scores))}})
        return out


class ScavengeService:
    """`read_log(table_id)` -> (raw log, TableRecord) or None: a BGA log the site has. `has_log(table_id)`: whether it has one, without reading it.
    `record_of(table_id, index, base_projects, maps)`: the record of a log a browser brings. `keep(...)`: keeps such a log for the project (as an upload does)."""

    def __init__(self, live, lobbies, read_log, has_log, record_of, keep=None, finder=None):
        self.live, self.lobbies, self.finder = live, lobbies, finder
        self.read_log, self.has_log, self.record_of, self.keep = read_log, has_log, record_of, keep
        self._sources: OrderedDict = OrderedDict()
        self._found: OrderedDict = OrderedDict()                   # table id -> the row of the search (what a lobby without a log shows of the game)
        self._lock = threading.Lock()

    def available(self) -> bool:
        from ark_nova.live.service import mode_allowed
        return mode_allowed(self.live.modes, SCAVENGING)

    def config(self) -> dict:
        return {"available": self.available(), "random": self.finder is not None, "maps": [{"id": m, "name": _map_name(m)} for m in map_ids()]}

    # ---- the source of a table ------------------------------------------------------------------------------------------------------------------
    def _kept(self, table_id: str) -> Source | None:
        with self._lock:
            hit = self._sources.get(table_id)
            if hit is not None:
                self._sources.move_to_end(table_id)
            return hit

    def _keep_source(self, table_id: str, src: Source) -> Source:
        with self._lock:
            self._sources[table_id] = src
            while len(self._sources) > KEEP:
                self._sources.popitem(last=False)
        return src

    def source(self, table_id: str) -> Source:
        """NeedsLog when the site has no log of the (BGA) table."""
        table_id = self.clean_id(table_id)
        hit = self._kept(table_id)
        if hit is not None:
            return hit
        if PARK_ID.match(table_id):
            return self._keep_source(table_id, self._park(table_id))
        got = self.read_log(int(table_id))
        if got is None:
            raise NeedsLog(table_id)
        return self._keep_source(table_id, self._read(*got))

    @staticmethod
    def clean_id(value) -> str:
        text = str(value or "").strip().lstrip("#")
        if not BGA_ID.match(text) and not PARK_ID.match(text):
            raise LobbyError("That is not a table ID.", 422, "bad_id")
        return text

    @staticmethod
    def _read(raw: dict, rec: TableRecord) -> Source:
        from ark_nova.api import heavy
        try:
            return heavy.gated(from_log)(raw, rec)
        except LobbyError:
            raise
        except Exception:                                          # noqa: BLE001 (a log this reader cannot follow)
            log.exception("table %s cannot be scavenged", rec.table_id)
            raise LobbyError("The start of this game could not be read from its log.", 422, "bad_game")

    def _park(self, table_id: str) -> Source:
        from ark_nova.live import archive as arch
        row = self.live.registry_row(table_id)
        if row is None:
            raise LobbyError("There is no such game.", 404, "no_game")
        if row.get("status") not in ("finished", "conceded") or not row.get("gcs_path") or self.live.archive is None:
            raise LobbyError("Only a finished game can be scavenged.", 409, "not_finished")
        return from_record(arch.decode(self.live.archive.read(row["gcs_path"])), table_id)

    def brought(self, table_id: str, raw, index=None, base_projects=None, maps=None) -> Source:
        """A log the host's browser brings (the extension's): checked like an upload."""
        errors = verify_log(raw, int(table_id))
        if errors:
            raise LobbyError(errors[0], 422, "bad_log")
        rec = self.record_of(int(table_id), index, base_projects, maps)
        if rec is None:
            raise LobbyError("The table info is about another table.", 422, "bad_log")
        src = self._keep_source(table_id, self._read(raw, rec))
        if self.keep is not None:
            self.keep(int(table_id), raw, rec)
        return src

    # ---- what the pages ask -----------------------------------------------------------------------------------------------------------------------
    def look(self, table_id: str) -> dict:
        """The game of an entered id: {ready, ...public}. A BGA game without a log here: only its id and `ready: false`."""
        table_id = self.clean_id(table_id)
        try:
            src = self.source(table_id)
            return {**src.public, "result": src.outcome, "ready": True}
        except NeedsLog:
            return {"table_id": table_id, "origin": "bga", "players": [], "ready": False}

    def read(self, table_id: str, body: dict) -> dict:
        """The game of a log the host's browser has: the same answer as `look`."""
        table_id = self.clean_id(table_id)
        if BGA_ID.match(table_id) and self._kept(table_id) is None:
            self.brought(table_id, body.get("log"), body.get("index"), body.get("base_projects"), body.get("maps"))
        return self.look(table_id)

    def find(self, body: dict) -> dict:
        if self.finder is None:
            raise LobbyError("The search for a random game is not set up here: enter a table ID.", 503, "no_search")
        row = self.finder.pick(filters(body), str(body.get("skip") or "") or None)
        if row is None:
            raise LobbyError("No game matches these filters.", 404, "no_match")
        with self._lock:
            self._found[row["table_id"]] = row
            while len(self._found) > 2000:
                self._found.popitem(last=False)
        return {**row, "ready": bool(self.has_log(int(row["table_id"])))}

    def create(self, account, body: dict) -> dict:
        """The host opens a table for the game: the lobby, with the start of the game kept beside it when the site has the log."""
        if not self.available():
            raise LobbyError("Scavenging is not open here.", 422, "bad_mode")
        table_id = self.clean_id(body.get("table_id"))
        try:
            src = self.source(table_id)
        except NeedsLog:
            row = {k: v for k, v in (self._found.get(table_id) or {"table_id": table_id, "origin": "bga", "players": []}).items() if k != "ready"}
            src = Source(row, row.pop("result", None) or {}, None, LOG_SEED)
        return self.lobbies.create_scavenging(account, {"rated": bool(body.get("rated")), "time_control": body.get("time_control")}, src)

    def bring(self, account, lobby_id: str, body: dict) -> dict:
        """The log for a lobby that was opened without one: the one the host's browser sends, or, without `log`, one the site has got since then (else NeedsLog)."""
        view = self.lobbies.get(lobby_id, account)
        if not view.get("is_host") or not view.get("scavenge"):
            raise LobbyError("Only the host can do that.", 403, "not_host")
        if not view.get("needs_log"):
            return view
        table_id = view["scavenge"]["table_id"]
        if body.get("log") is not None and self._kept(table_id) is None:
            src = self.brought(table_id, body["log"], body.get("index"), body.get("base_projects"), body.get("maps"))
        else:
            src = self.source(table_id)
        return self.lobbies.attach_scavenging(lobby_id, account, src)
