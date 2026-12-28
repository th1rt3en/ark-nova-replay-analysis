"""The live game service: creates tables, seats players, validates and applies moves with the engine and hands the results to the table keeper.

Cloud Run is the only place that knows the rules: a move is accepted when it is among `legal_actions(state)` for the seat that holds the token. The accepted move, the
views of both seats and of the spectators and the next decision are appended to the table's Durable Object with the version the move was made on (docs/live_game_plan.md
3.5); the keeper refuses a stale version, so two moves on the same state can never both get in. The state itself is a fold of the stored snapshot and actions, kept in a
small cache; a cache that is behind is rebuilt from the keeper.
"""
import collections
import dataclasses
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from ark_nova import data as card_data
from ark_nova.accounts import rating as elo
from ark_nova.engine import ark960, custom_map, gamestats, map_select, recorder, ruleset, turns
from ark_nova.engine.actions import Action
from ark_nova.engine.game import IllegalAction, apply, legal_actions, new_game
from ark_nova.engine.state import GameState, Phase
from ark_nova.engine.version import ENGINE_VERSION, fingerprint
from ark_nova.live import local, archive as arch
from ark_nova.live import bgalog
from ark_nova.live import clock as tc
from ark_nova.live import colors as lifecolors
from ark_nova.live import offered, projection, stepdata, substeps
from ark_nova.live import registry as reg
from ark_nova.live.keeper import Forbidden, Keeper, LiveError, NoSuchTable, StaleVersion, TableEnded
from ark_nova.replay import fork
from ark_nova.replay.view import PICTURE_OF, map_view, view_memo

SNAPSHOT_EVERY = 25                                          # (a turn-based game stores its position with every move, `_commit_memo`)
REFRESHED = "The game was updated to the rules running now: the page loads again."
LAPSED_MS = 12 * 3600 * 1000                                 # a game nobody plays any more: a clock ran out this long ago and nobody claimed the win (turn-based: `LAPSED_TURN_MS`)
LAPSED_TURN_MS = 14 * 86400 * 1000
CONCEDE_MIN_POINTS = int(os.environ.get("CONCEDE_MIN_POINTS", "40"))          # a player may concede only once the opponent has this many points (owner 2026-12-20; 0 = always, the test suite sets it)
CAST_TABLE_MAX = 4                                                             # casters let into one table at once
CAST_RETRY_MS = 600_000                                                        # a caster whose request was declined may ask again after this long
STOP_IDLE_MS = 120_000                                                         # the player who waits may stop the clock alone when the other has not moved for this long
ABANDON_COOLDOWN = int(os.environ.get("ABANDON_COOLDOWN_SECONDS", "600"))      # after a rejected proposal to abandon the proposer waits this long (10 minutes)
log = logging.getLogger(__name__)
CACHE_GAMES = 64


CAST_LOG_GAMES = 64                                                   # (the casters' logs kept in memory: one per game being cast)

class NotStarted(LiveError):
    pass


class IllegalMove(LiveError):
    pass


class RatedRefused(IllegalMove):
    """A rated game that cannot be created or joined (log in first, not against yourself, the seat is another player's, no ratings here): answered with its own status."""


class NotYourSeat(Forbidden):
    pass


class AbandonRefused(LiveError):
    """A proposal to abandon that cannot be made or answered now (the cooldown after a rejection, nothing to answer, a game that is not running)."""


class CastRefused(LiveError):
    """A request to cast a table that cannot be made or answered now (not running, a tournament game, a seated account, the cap, the wait after a refusal)."""


class EngineStopped(LiveError):
    pass


class Paused(LiveError):
    """An admin paused this tournament game (docs/admin_games_plan.md): no move, concession, overtime claim or proposal to abandon until it is resumed."""


def stats_of(record: dict) -> dict:
    """The statistics of a stored game: the engine keeps them in the state, so playing the record again gives them (`GameState.stats`)."""
    return {"schema": 1, "players": gamestats.final(arch.refold(record))}


def simultaneous(state: GameState) -> bool:
    """A position in which both players decide at the same time (the choices of the setup, the discards of a break or of the endgame): a move made on the position
    just before the other player's move is still good."""
    pr = state.prompt
    if state.phase is Phase.SETUP:
        return True
    return pr is not None and pr.kind == "effects" and any(e.get("kind") in ("break_discard", "endgame_discard") for e in pr.args.get("pending", []))


def simultaneous_match(state: GameState, act: Action) -> Action | None:
    """The legal action of the position now that is the one the player meant on the older position (the same move; the index of an effect moves up when another one
    is done), None when there is none or the position is not a simultaneous one."""
    if not simultaneous(state):
        return None
    mine = [a for a in legal_actions(state) if a.player == act.player and a.kind == act.kind]
    wanted = {k: v for k, v in act.args.items() if k != "index"}
    hits = [a for a in mine if {k: v for k, v in a.args.items() if k != "index"} == wanted]
    exact = [a for a in hits if fork._canon(a) == fork._canon(act)]
    if exact:
        return exact[0]
    return hits[0] if len(hits) == 1 else None


class NotReplayable(LiveError):
    """The table has no record to show: it is not over yet, or it ended without one (abandoned, error)."""
    def __init__(self, game_status: str):
        super().__init__(f"no replay for a game that is {game_status}", 409)
        self.game_status = game_status


@dataclass
class Cached:
    version: int
    state: GameState
    hashes: list
    status: str
    names: list
    eff: list = dataclasses.field(default_factory=list)      # the numbers of the effective steps (what an undo or a restart has not taken back)
    clock: dict | None = None                                # the time control's clocks (live/clock.py; None = a table without one)
    paused: dict | None = None                               # an admin's pause of a tournament game ({by, by_name, at, reason, note?, blocked_at?}), the config's `paused`
    think: dict | None = None                                # the thinking time of both seats (live/clock.py `think_advance`), the config's `think`


def _ark960_description() -> str:
    cfg = ark960.config()
    tc_ = cfg["time_control"]
    return (f"Both players play the same map with its placement bonuses at random places. The map is shown when the game starts: {cfg['study_seconds'] // 60} minutes to study it, "
            f"then the action card draft. The starting hands are dealt after the draft. "
            f"Time control {tc_['start'] // 60} min + {tc_['increment']} s per turn.")


GAME_MODES = {
    "random-mirrored": ("Same Map Random","Both players play on the same map, drawn at random: nothing to choose."),
    "original": ("Normal", "A standard Ark Nova game: each player is dealt two maps and keeps the one they like better."),
    "free-select": ("Free Select","Each player picks any map (the same one is allowed)."),
    ark960.MODE: ("Ark960", _ark960_description()),
    "scavenging": ("Scavenging", "Two players play an existing game again from its start, each in the place of one of the original players."),          # (not a mode of the engine: live/scavenging.py; only from a lobby)
    custom_map.MODE: ("Custom map", "Both players play a map made in the map editor, one of the host's saved maps. Everything else is as in a normal game."),
}


def _pickable_maps() -> list:
    """The maps a map pick can show: the maps of the game and the Board Design Workshop maps (a game only offers them when it asks for them)."""
    return list(card_data.maps()) + offered.bdw_maps()


def _ark960_maps() -> list:
    """The maps a host can choose for Ark960 (the pool toggles of the page filter them): id, name, the map option that adds it, and whether it needs Marine Worlds."""
    group = {**{m: "base" for m in map_select.BASE_MAPS}, **{m: "alt" for m in map_select.ALT_MAPS}, **{m: "pack1" for m in map_select.PACK1_MAPS}, **{m: "pack2" for m in map_select.PACK2_MAPS}}
    names = {m["id"]: m["name"] for m in card_data.maps()}
    return [{"id": i, "name": names.get(i, i), "group": group[i], "mw": i in map_select.MARINE_WORLDS_MAPS}
            for i in map_select.allowed_ids({"pack1": True, "pack2": True, "alt": "include"}) if i in group and ark960.applicable(i)]


def options(allowed=None) -> dict:
    """The game modes of the engine (`engine/map_select.py` is the list), with a name and a line of text each. `allowed`: the modes players may start (settings `live_modes`); empty = all."""
    modes = [m for m in map_select.MODES if m != custom_map.MODE and (not allowed or m in allowed)]     # (a custom map is chosen in a lobby, not for a table made by link)
    return {"default": map_select.DEFAULT_MODE if map_select.DEFAULT_MODE in modes or not modes else modes[0], "time_control": tc.options(), "ark960_maps": _ark960_maps(),
            "game_modes": [{"id": m, "label": GAME_MODES.get(m, (m, ""))[0], "description": GAME_MODES.get(m, (m, ""))[1], **({"fixed_time_control": ark960.time_control()} if m == ark960.MODE else {})}
                           for m in modes]}


def mode_allowed(allowed, mode) -> bool:
    """Whether a player may start a game of `mode` (None = the default mode) where only `allowed` are open (empty = every mode)."""
    return not allowed or (mode or map_select.DEFAULT_MODE) in allowed


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class LiveService:
    def __init__(self, keeper: Keeper, engine_version: str = ENGINE_VERSION, registry=None, archive=None, ratings=None, seat_secret: str | None = None):
        self.keeper, self.engine_version = keeper, engine_version
        self.seat_secret = (seat_secret or secrets.token_hex(32)).encode()       # the seats of a game between accounts get a key derived from the account (`seat_token`); the same on every instance only with a configured secret
        self.ratings = ratings                                      # the account store (accounts/store.py): the ratings of rated games; None = no rated games
        self.registry, self.archive = registry, archive            # (None: the registry rows stay in the table's keeper; nothing is exported or deleted)
        self._cache: OrderedDict[str, Cached] = OrderedDict()
        self._lock = threading.Lock()
        self._move_lock = threading.RLock()                                 # (a game goes over to a new engine: one at a time, `_carry_over`)
        self._cast_lock = threading.Lock()                                  # (the two seats answer a cast request at once: one config write at a time)
        self._stop_lock = threading.Lock()                                  # (the same for the stop-the-clock request: both players confirm at once)
        self._replays: dict = {}                                    # gcs path -> the replay built from that record (a record never changes)
        self._stat_cache: dict = {}                                 # gcs path -> the statistics of that record
        self._map_cache: dict = {}                                         # path -> the empty maps of an Ark960 game (`map_of`)
        self._wrap_tried: dict = {}                                 # game id -> when a failed wrap-up was last tried again (see `_retry_wrap_up`)
        self._wrapping: set = set()                                 # the games whose wrap-up is running
        self._cast_logs: collections.OrderedDict = collections.OrderedDict()   # game -> {upto, log}: the casters' log, read from the record step by step (`cast_log`)
        self.modes: frozenset = frozenset()                        # the game modes players may start (settings `live_modes`; empty = all): checked by the routes and the lobbies, not by `create` (a tournament's games)
        self.end_hooks: list = []                                   # f(game_id, kept, status, state) at every wrap-up of an ended table (tournaments/service.py); must be safe to call again

    # ---- creating and joining -----------------------------------------------------------------------------------------------------------
    def seat_token(self, game_id: str, seat: int, account_id: str) -> str:
        """The key of a seat that belongs to an account: derived, so nobody has to be given it (or keep it in a link): `seat_for` hands it to the account that owns the seat."""
        return hmac.new(self.seat_secret, f"seat|{game_id}|{seat}|{account_id}".encode(), hashlib.sha256).hexdigest()[:40]

    def seat_for(self, game_id: str, account) -> dict | None:
        """The seat of a logged-in account in a game between accounts (`seat_accounts` of `create`) with its key, or None (a visitor who watches)."""
        cfg = self.keeper.state(game_id)["config"]
        if account is None or not cfg.get("account_bound"):
            return None
        for seat in (0, 1):
            if cfg.get(f"account_{seat}") == account.id:
                return {"seat": seat, "token": self.seat_token(game_id, seat, account.id)}
        return None

    def create(self, marine_worlds: bool = False, tail_seed: int | None = None, game_mode: str | None = None, time_control: dict | None = None, rated: bool = False, account=None,
               seat_accounts: list | None = None, creator_seat: int | None = None, custom_map_record: dict | None = None, bdw_maps: bool = False, map_options: dict | None = None,
               tournament: dict | None = None, peaceful: bool = False, maps: list | None = None, keep_time_control: bool = False, rules: dict | None = None, ark_choose: bool = False, promo_cards: bool = False, given: dict | None = None) -> dict:
        """A new table: returns its id and the secret token of each seat (the tokens are never stored, only their hashes). Seat 0 plays first; the creator gets seat 0 or 1 by chance (`creator_seat`).
        With `seat_accounts` (the account ids by seat, from a lobby) the seats belong to those accounts: their keys are derived from them and no link carries a key.
        `tournament` (a tournament match, `tournaments/service.py`): kept in the config as it is ({match_id, ...}); with `tie_to_second` a true tie goes to seat 1, the player who went second.
        `time_control` "none" = an untimed game (no clocks, no overtime claim); Ark960 brings its own time control unless `keep_time_control` (a tournament that set one).
        `maps` = [map of seat 0, map of seat 1]: chosen before the table (a tournament's map procedure), the game skips its own map selection (`map_select.begin_given`).
        `rules`: the ruleset of the game (engine/ruleset.py, e.g. a tournament's forced first upgrade); it goes into the options, so the record replays by it.
        `given` = {options, tail_seed, scavenge: {public, outcome}} (live/scavenging.py): a game that was played before starts again; its options and its seed replace the ones made here."""
        if rated and self.ratings is None:
            raise RatedRefused("rated games are not available here", 503)
        if rated and account is None:
            raise RatedRefused("log in to create a rated game; a friendly game needs no account", 401)
        seed = secrets.randbits(52) if tail_seed is None else tail_seed         # (52 bits: the largest whole number a browser reads exactly; 31 bits could be tried out one by one to learn the deck order)
        mode = game_mode or map_select.DEFAULT_MODE
        if mode not in map_select.MODES:
            raise IllegalMove(f"the game mode must be one of {list(map_select.MODES)}", 422)
        if mode == custom_map.MODE and not custom_map_record:
            raise IllegalMove("choose a map for the game mode custom-map", 422)
        map_options = offered.map_options(map_options, bdw_maps)          # (without the packs this server does not offer; bdw_maps: the old separate flag of the BDW maps, now the map pack `bdw`; still taken from old callers)
        options = {"game_mode": mode, "marine_worlds_flag": bool(marine_worlds), "confirm_turns": True, **({"custom_map": custom_map_record} if mode == custom_map.MODE else {}),
                   **({"map_options": map_options} if map_options and mode != custom_map.MODE else {}), **({"peaceful": True} if peaceful else {}), **({"promo_cards": True} if promo_cards else {}), **({"ark_choose": True} if ark_choose and mode == ark960.MODE and maps is None else {})}    # (ark_choose: Ark960, each player chooses their own map; peaceful: the hostile abilities get their peaceful effects)
        if maps is not None:
            options["maps"] = [str(m) for m in maps]
        try:
            norm = ruleset.normalize(rules)
        except ruleset.RulesetError as e:
            raise IllegalMove(e.message, 422)
        if norm:
            options["rules"] = norm
        if mode == ark960.MODE and not keep_time_control:
            time_control = ark960.time_control()                              # (the time control is part of the mode)
        try:
            clock0 = None if time_control == tc.NONE else tc.create(time_control)
        except tc.ClockError as e:
            raise IllegalMove(str(e), 422)
        if given is not None:
            options, seed = {**given["options"], "confirm_turns": True}, int(given["tail_seed"])
        try:
            state = new_game(options, ["1", "2"], seed)
        except ValueError as e:
            if maps is None and given is None:
                raise
            raise IllegalMove(str(e), 422)
        day = time.strftime("%y%m%d", time.gmtime())                        # table ids: p<day (UTC)><number of the day, 4 digits or more>, e.g. p2612200001
        table_id = f"p{day}{self.keeper.next_number(day):04d}"
        if seat_accounts:
            tokens = [self.seat_token(table_id, s, str(seat_accounts[s])) for s in (0, 1)]
        else:
            tokens = [secrets.token_urlsafe(24), secrets.token_urlsafe(24)]
        config = {"game_id": table_id, "options": options, "tail_seed": seed, "player_ids": ["1", "2"], "maps": list(state.config.maps), **fingerprint(), "engine_version": self.engine_version,
                  "viewer": stepdata.viewer_header(state), "clock": clock0, "rated": bool(rated),
                  **({"account_bound": True, "account_0": str(seat_accounts[0]), "account_1": str(seat_accounts[1])} if seat_accounts else {}),
                  **(self._frozen_colors({0: seat_accounts[0], 1: seat_accounts[1]}) if seat_accounts else {}),
                  **({"tournament": dict(tournament)} if tournament else {}), **({"scavenge": dict(given["scavenge"])} if given is not None else {})}
        first = projection.views(state, {r: "The game starts" for r in projection.ROLES})
        self.keeper.init(table_id, config, self.engine_version, [token_hash(t) for t in tokens], views=first, snapshot={"engine": state.to_dict(), "eff": []},
                         registry_event={"status": "waiting", "n_actions": 0})
        self._remember(table_id, Cached(0, state, [token_hash(t) for t in tokens], "waiting", [None, None], clock=clock0))
        if seat_accounts:
            self._note_tables(table_id, [str(a) for a in seat_accounts], bool(rated))
        self.sync_registry(table_id)
        return {"game_id": table_id, "tokens": tokens, "creator_seat": secrets.randbelow(2) if creator_seat is None else creator_seat}

    def join(self, game_id: str, token: str, name: str, account=None) -> dict:
        """The holder of a seat link gives their name; the game starts when both seats have one. A rated game needs a logged-in account on each seat (two different ones): its name is the account's."""
        c = self._load(game_id)
        seat = self._seat_of(c, token)
        cfg = self.keeper.state(game_id)["config"]
        if cfg.get("rated"):
            if account is None:
                raise RatedRefused("log in to play this rated game", 401)
            if cfg.get(f"account_{1 - seat}") == account.id:
                raise RatedRefused("you cannot play a rated game against yourself", 409)
            if cfg.get(f"account_{seat}") not in (None, account.id):
                raise RatedRefused("this seat already belongs to another player", 409)
            self.keeper.update_config(game_id, {f"account_{seat}": account.id})
            self._note_tables(game_id, [account.id if i == seat else cfg.get(f"account_{i}") for i in (0, 1)], True)
            name = account.username
        if account is not None and cfg.get(f"colors_{seat}") is None:
            frozen = self._frozen_colors({seat: account.id})
            if frozen:
                self.keeper.update_config(game_id, frozen)
        if not name or not name.strip():
            raise IllegalMove("type a name", 422)
        names = self.keeper.seat(game_id, seat, name)
        c.names = list(names)
        if all(names) and c.status == "waiting":
            choosing = c.state.map_select is not None and c.state.map_select["stage"] != "done"          # (Ark960 with a map choice: the study time starts when both have locked in their map)
            if c.state.config.game_mode == ark960.MODE and not choosing:           # the map is shown from now on: the study time starts
                self.keeper.update_config(game_id, {"study_started_at": int(time.time() * 1000)})
            if c.clock is not None:                                      # the clocks start when both players are in and the first choices (the maps) are open; stored before the status push
                c.clock = tc.advance(c.clock, int(time.time() * 1000), self._to_act(c.state), self._turn_key(c.state), False)
                self.keeper.update_config(game_id, {"clock": c.clock})
            c.think = tc.think_advance(None, int(time.time() * 1000), [] if c.state.config.game_mode == ark960.MODE and not choosing else self._to_act(c.state), False)          # (the thinking time starts too; not during an Ark960 study)
            self.keeper.update_config(game_id, {"think": c.think})
            kept = self.keeper.state(game_id)["config"]
            if kept.get("colors_0") or kept.get("colors_1"):                 # (the record and the replay show the colours of a spectator)
                self.keeper.update_config(game_id, {"viewer": {**(kept.get("viewer") or {}), "colors": lifecolors.colors_for(kept, None)}})
            self.keeper.set_status(game_id, "playing", registry_event={"status": "playing", "started_at": int(time.time() * 1000), "n_actions": c.version})
            c.status = "playing"
            self.sync_registry(game_id)
        return {"seat": seat, "names": names, "status": c.status}

    color_prefs = None                      # (set by api/main.py: account id -> (primary, secondary) or None; `live/colors.py`)

    def _frozen_colors(self, accounts: dict) -> dict:
        """The colour settings of the accounts on the seats ({seat: account id}), as config entries `colors_<seat>`: kept when the seat is taken, so a later change of the profile does not recolour a game (or a series)."""
        out = {}
        if self.color_prefs is None:
            return out
        for seat, acc in accounts.items():
            try:
                got = self.color_prefs(str(acc))
            except Exception:                                    # noqa: BLE001
                log.exception("the colours of account %s could not be read", acc)
                got = None
            if got:
                out[f"colors_{seat}"] = [got[0], got[1]]
        return out

    def _elos(self, cfg: dict) -> list:
        """The rating of the account of each seat (rounded; None for a seat without an account, or when the ratings cannot be read: the names are shown without it)."""
        ids = [cfg.get(f"account_{i}") for i in (0, 1)]
        if self.ratings is None or not any(ids):
            return [None, None]
        try:
            got = self.ratings.ratings_of([str(i) for i in ids if i])
        except Exception:                                    # noqa: BLE001
            log.exception("the ratings of the seats could not be read")
            return [None, None]
        return [round(got[str(i)][0]) if i and str(i) in got else None for i in ids]

    def chat_seat(self, game_id: str, token: str | None) -> dict:
        """What the chat needs to know about a table: {"status", "seat" (of the token, else None), "names", "muted" (the spectators who may not write)}. One call of the keeper, no account store (the skeleton also reads the Elo)."""
        s = self.keeper.state(game_id)
        try:
            seat = self._seat_of(Cached(s["version"], None, [x["token_hash"] for x in s["seats"]], s["status"], []), token) if token else None
        except Forbidden:                                                       # (not a seat's token: a spectator)
            seat = None
        return {"status": s["status"], "seat": seat, "names": [x["name"] or f"Seat {i + 1}" for i, x in enumerate(s["seats"])], "muted": s.get("muted") or []}

    def lobby(self, game_id: str) -> dict:
        s = self.keeper.state(game_id)
        return {"game_id": game_id, "status": s["status"], "version": s["version"], "names": [x["name"] for x in s["seats"]], "elos": self._elos(s["config"]), "rated": bool(s["config"].get("rated")),
                "peaceful": bool((s["config"].get("options") or {}).get("peaceful")), "promo_cards": bool((s["config"].get("options") or {}).get("promo_cards")), **({"scavenge": {"public": s["config"]["scavenge"]["public"]}} if s["config"].get("scavenge") else {}), "tournament": bool(s["config"].get("tournament")), **({"tie_to_second": bool(s["config"]["tournament"].get("tie_to_second"))} if s["config"].get("tournament") else {}), **({"rules": ruleset.describe(s["config"]["options"]["rules"])} if (s["config"].get("options") or {}).get("rules") else {})}         # (a tournament game: the players' cursors go to the casters, cast.js)

    def is_running(self, game_id: str) -> bool:
        """Is this game still being played (the list "Spectate a game")? False: it has ended, or a clock ran out long ago and nobody came back to claim the win."""
        s = self.keeper.state(game_id)
        if s["status"] not in ("waiting", "playing"):
            return False
        clock = s["config"].get("clock")
        return not clock or min(tc.settle(clock, int(time.time() * 1000))["remaining"]) > -(LAPSED_TURN_MS if tc.of_days(clock) else LAPSED_MS)

    def study_expire(self, game_id: str) -> dict:
        """Ark960: the study time is over (a page asks for it when its countdown ends). The server checks its own clock; then every seat that is not ready is made ready, so the game
        goes on even when a player has left. Calling it early is refused, calling it twice does nothing."""
        c = self._load(game_id, fresh=True)
        self._not_paused(c)
        d = c.state.study
        if c.status != "playing" or d is None or all(d["ready"]):
            return {"version": c.version, "status": c.status, "ready": list(d["ready"]) if d else None}
        started = self.keeper.state(game_id)["config"].get("study_started_at")
        if started is None or int(time.time() * 1000) < started + d["seconds"] * 1000:
            raise NotStarted("the study time is not over", 409)
        for seat in (0, 1):
            if c.state.study is not None and not all(c.state.study["ready"]) and not c.state.study["ready"][seat]:
                act = Action(seat, "study_ready", {})
                try:
                    self._commit(game_id, c, seat, act, apply(c.state, act), None)
                except StaleVersion:                                          # (the other page asked at the same moment: its answer counts)
                    c = self._load(game_id, fresh=True)
        return {"version": c.version, "status": c.status, "ready": list(c.state.study["ready"]) if c.state.study else None}

    def _complete_header(self, game_id: str, state: GameState) -> bool:
        try:
            s = self.keeper.state(game_id)
            viewer = dict(s["config"].get("viewer") or {})
            viewer["maps"] = stepdata.viewer_header(state)["maps"]
            self.keeper.update_config(game_id, {"maps": list(state.config.maps), "viewer": viewer})
            return True
        except Exception:                                    # noqa: BLE001
            log.exception("the header of %s could not get its maps (skeleton() tries again)", game_id)
            return False

    def skeleton(self, game_id: str, token: str | None = None) -> dict:
        """What the play page needs besides the views: the maps, the card catalog, the colours, the names and the seat of the token."""
        s = self.keeper.state(game_id)
        v = s["config"].get("viewer") or {}
        cached = self._cache.get(game_id)
        if not v.get("maps") and cached is not None and cached.state.config.maps and self._complete_header(game_id, cached.state):
            s = self.keeper.state(game_id)
            v = s["config"].get("viewer") or {}
        seat = None
        if token:
            seat = self._seat_of(Cached(s["version"], None, [x["token_hash"] for x in s["seats"]], s["status"], []), token)
        ark = (s["config"].get("options") or {}).get("game_mode") == ark960.MODE
        hidden = ark and s["status"] == "waiting"                                # (Ark960: nobody sees the map before the game starts)
        no_projects = hidden                                                     # (the base projects are shown from the start, the action card draft included: owner 2026-12-21)
        shown = lifecolors.colors_for(s["config"], seat) if (s["config"].get("colors_0") or s["config"].get("colors_1")) else [c or d for c, d in zip((v.get("colors") or [None, None]), lifecolors.DEFAULTS)]          # (a viewer's own primary colour is always theirs: live/colors.py)
        elos = self._elos(s["config"])                                          # (the zoo tabs show "name (elo)" for a seat with an account: lobby, rated and tournament games)
        study = {"seconds": ark960.study_seconds(), "started_at": s["config"].get("study_started_at"), "now": int(time.time() * 1000)} if ark else None
        return {"game_id": game_id, "study": study, "clock": tc.view(s["config"]["clock"], int(time.time() * 1000)) if s["config"].get("clock") else None, "status": s["status"], "version": s["version"], "seat": seat, "rated": bool(s["config"].get("rated")), "named": [bool(x["name"]) for x in s["seats"]], "marine_worlds": bool(v.get("marine_worlds")), "peaceful": bool((s["config"].get("options") or {}).get("peaceful")), "promo_cards": bool((s["config"].get("options") or {}).get("promo_cards")), **({"rules": ruleset.describe(s["config"]["options"]["rules"])} if (s["config"].get("options") or {}).get("rules") else {}), **({"replay_on_timeout": True} if (s["config"].get("tournament") or {}).get("replay_on_timeout") else {}),
                "first_player": 0, "players": [{"seat": i, "id": str(i + 1), "name": x["name"] or f"Seat {i + 1}", "color": shown[i], "elo": elos[i]} for i, x in enumerate(s["seats"])],
                "maps": [] if hidden else v.get("maps") or [], "map_names": {m["id"]: m["name"] for m in _pickable_maps() if m.get("geometry")}, "map_images": {m["id"]: f"/maps/map-{PICTURE_OF.get(m['id'], m['id'])}.jpg" for m in _pickable_maps() if m.get("geometry")}, "map_views": self._map_views() if not v.get("maps") and not hidden else {}, "cards": v.get("cards"), "base_projects": [] if no_projects else v.get("base_projects") or [], "shapes": fork.shapes(), "engine_version": s["engine_version"],
                "abandon": self.abandon_view(s["config"]), "stopclock": self.stopclock_view(s["config"]), "concede_min": CONCEDE_MIN_POINTS, "paused": public_pause(s["config"].get("paused"))}

    def _map_views(self) -> dict:
        """The boards of the maps (picture, placement bonuses, bonus slots) for the map pick, which shows each map as it looks in play."""
        if not hasattr(self, "_map_view_cache"):
            self._map_view_cache = {m["id"]: map_view(m["id"]) for m in _pickable_maps() if m.get("geometry")}
        return self._map_view_cache

    def preview(self, game_id: str, token: str, version: int, action: dict) -> dict:
        """Check a move without playing it: is it legal now, and does it make the turn impossible to take back (the page asks the player before sending it)."""
        c = self._load(game_id)
        seat = self._seat_of(c, token)
        if c.version != version:
            c = self._load(game_id, fresh=True)
        self._not_paused(c)
        act = Action(int(action.get("player", -1)), str(action.get("kind", "")), dict(action.get("args") or {}))
        if c.version != version:
            same = simultaneous_match(c.state, act) if act.player == seat else None            # (both players decide at once: the other one's move may have come first, as in `move`)
            if same is None:
                raise StaleVersion("stale version", c.version)
            act = same
        if act.player != seat:
            raise NotYourSeat("that move is not yours", 403)
        if not fork.is_legal(c.state, act):
            raise IllegalMove("that move is not legal now", 422)
        try:
            new = apply(c.state, act)
        except IllegalAction as e:
            raise IllegalMove(str(e), 422)
        except NotImplementedError:
            raise EngineStopped("game stopped, please report", 503)
        return self._warnings(c.state, act, new)

    @staticmethod
    def _warnings(state: GameState, act: Action, new: GameState) -> dict:
        return local.warnings(state, act, new)

    # ---- reading --------------------------------------------------------------------------------------------------------------------------
    def log(self, game_id: str, token: str | None) -> dict:
        """The lines of the game log so far, as the viewer of the token reads them ({version, label} per move), for a page that is opened (or reloaded) in the middle of a game."""
        role = "spectator"
        c = self._load(game_id)
        if token:
            role = str(self._seat_of(c, token))
        rec = self.keeper.record(game_id)
        out = []
        for row in rec.get("steps") or []:
            step = row.get("step") or {}
            text = (step.get("labels") or {}).get(role)
            if text:
                n_subs = (step.get("sub_counts") or {}).get(role, 0)
                out.append({"version": int(row["n"]), "label": text, **({"subs": n_subs} if n_subs else {})})
        return {"log": out}

    def cast_view(self, game_id: str) -> dict:
        """The casters' view (both seats): made from the two stored seat views (no view of its own is stored, so a game nobody casts costs nothing more; the Table
        object makes the same for its caster sockets). Only `tournaments/cast.py` calls it, after checking the cast session."""
        c = self._load(game_id)
        seats = {r: self.keeper.view(game_id, r) for r in ("0", "1")}
        out = {"version": seats["0"].get("version"), "status": c.status, **projection.caster_view(seats)}
        if c.status == "waiting" and c.state.config.game_mode == ark960.MODE:             # (Ark960: the map is shown when the game starts, to the casters too)
            out = {**out, "seats": {r: {**item, "view": projection.hide_map(item["view"])} if isinstance(item.get("view"), dict) else item for r, item in out.get("seats", {}).items()}}
        return out

    def cast_log(self, game_id: str) -> dict:
        """The game log for a caster's page opened in the middle of a game: each move's line in the third person and as each seat reads it. Kept per game: a later
        call reads only the steps after the last one it has (`record(since=)`), so the casters' reloads do not read the whole record again."""
        kept = self._cast_logs.get(game_id) or {"upto": 0, "log": []}
        rows = (self.keeper.record(game_id, since=kept["upto"]).get("steps") or []) if kept["upto"] else (self.keeper.record(game_id).get("steps") or [])
        log, upto = list(kept["log"]), kept["upto"]
        for row in rows:
            n = int(row["n"])
            if n <= upto:
                continue
            upto = n
            step = row.get("step") or {}
            labels = step.get("labels") or {}
            if step.get("label") or labels:
                log.append({"version": n, "label": step.get("label") or labels.get("spectator") or "", "seats": {r: labels.get(r) or "" for r in ("0", "1")},
                            "subs": {r: k for r, k in (step.get("sub_counts") or {}).items() if r in ("0", "1")}})
        self._cast_logs[game_id] = {"upto": upto, "log": log}
        self._cast_logs.move_to_end(game_id)
        while len(self._cast_logs) > CAST_LOG_GAMES:
            self._cast_logs.popitem(last=False)
        return {"log": log}

    def cast_revoke(self, game_id: str, account_id: str) -> None:
        """Close the account's caster sockets on the table (a revoked registration or role)."""
        self.keeper.cast_revoke(game_id, account_id)

    def view(self, game_id: str, token: str | None) -> dict:
        """The stored view of the token's seat (a spectator without a token) with its decision."""
        role = "spectator"
        c = self._load(game_id)
        if token:
            role = str(self._seat_of(c, token))
        out = self.keeper.view(game_id, role)
        if c.status == "waiting" and c.state.config.game_mode == ark960.MODE and isinstance(out.get("view"), dict):       # (Ark960: the map is shown when the game starts)
            out = {**out, "view": projection.hide_map(out["view"])}
        self._retry_wrap_up(game_id)
        return out

    def _retry_wrap_up(self, game_id: str) -> None:
        """A finished table whose export or registry row failed (storage or BigQuery was down) is still in the keeper: the players' next requests try it again, at most once a
        minute and out of the request. A table whose wrap-up worked is gone from the cache."""
        c = self._cache.get(game_id)
        if c is None or c.status not in ("finished", "conceded", "abandoned") or (self.archive is None and self.registry is None):
            return
        now = time.monotonic()
        with self._lock:
            if game_id in self._wrapping or now - self._wrap_tried.get(game_id, -1e9) < 60:
                return
            self._wrapping.add(game_id)
            self._wrap_tried[game_id] = now

        def run() -> None:
            try:
                self.wrap_up(game_id)
            finally:
                with self._lock:
                    self._wrapping.discard(game_id)
        threading.Thread(target=run, daemon=True).start()

    # ---- moves ----------------------------------------------------------------------------------------------------------------------------
    def move(self, game_id: str, token: str, version: int, action: dict, request_id: str | None = None, check: bool = False, check_irreversible: bool = True) -> dict:
        """Play a move. With `check` a move the page must ask about first (`_warnings`) is not played: the answer is `{needs_confirm: true, ...the warnings}` and the page
        sends it again without `check` once the player agreed. This replaces the separate `/preview` request before every move (one round trip less per move);
        `check_irreversible` off: only the token questions count (the rest of a "Draw all from deck" run, asked once)."""
        try:
            with view_memo():                                                # (the position before the move and the one after: their boards and moves are worked out once)
                return self._move(game_id, token, version, action, request_id, check=check, check_irreversible=check_irreversible)
        except StaleVersion:                                                 # another move got in between the check and the keeper (two requests at once): check again
            return self._move(game_id, token, version, action, request_id, fresh=True, check=check, check_irreversible=check_irreversible)          # on the new position: the other player's move of a simultaneous decision still counts, a second copy of this one is refused

    def move_batch(self, game_id: str, token: str, version: int, moves: list) -> dict:
        """The moves the page played by itself (live/local.py, docs/live_local_moves_plan.md), in order: move i on version `version + i`. The answer is the seat's view
        after the last one, `done` = how many were played. A refusal of the first move is raised as for `move`; a later one stops the batch: `{partial: true, done,
        error}` with the view after the last move played (the page drops its own steps from there on and takes the server's)."""
        out: dict = {}
        for i, m in enumerate(moves):
            try:
                out = self.move(game_id, token, version + i, m.get("action") or {}, m.get("request_id"))
            except LiveError as e:
                if i == 0:
                    raise
                return {**out, "partial": True, "done": i, "error": str(e)}
        return {**out, "done": len(moves)}

    def _move(self, game_id: str, token: str, version: int, action: dict, request_id: str | None = None, fresh: bool = False, check: bool = False,
              check_irreversible: bool = True) -> dict:
        c = self._load(game_id, fresh=fresh)
        seat = self._seat_of(c, token)
        if c.version != version:                                             # the cache may be behind: ask the keeper before refusing
            c = self._load(game_id, fresh=True)
        if c.status == "waiting":
            c = self._load(game_id, fresh=True)                              # (the second player may have joined through another instance: the cache is behind)
            if c.status == "waiting":
                raise NotStarted("the game starts when both players have joined", 409)
        self._not_paused(c)
        if c.clock is not None and c.clock.get("halted"):                    # (the players stopped the clock: no move until it runs again; conceding and abandoning stay possible)
            raise Paused("the clock is stopped: resume it to move", 409)
        act = Action(int(action.get("player", -1)), str(action.get("kind", "")), dict(action.get("args") or {}))
        if c.version != version:
            if request_id and (done := self.keeper.request_result(game_id, request_id)) is not None:        # a retry after a lost answer: the move is in already
                return {"version": done, "duplicate": True, "status": c.status, **self.keeper.view(game_id, str(seat))}
            same = simultaneous_match(c.state, act) if act.player == seat else None
            if same is None:
                raise StaleVersion("stale version", c.version)
            act = same                                                      # the other player's move came first, this one is still what the player chose
        if act.player != seat:
            raise NotYourSeat("that move is not yours", 403)
        if not fork.is_legal(c.state, act):
            raise IllegalMove("that move is not legal now", 422)
        base = dataclasses.replace(c, eff=list(c.eff))                      # (the game as this move was checked against it, `_commit`)
        try:
            with recorder.recording() as rec:                               # (the boards between the lines of the move, live/substeps.py)
                new = apply(base.state, act)
        except IllegalAction as e:
            raise IllegalMove(str(e), 422)
        except NotImplementedError as e:
            self.keeper.set_status(game_id, "error", end_reason=f"rule not implemented: {e}", registry_event={"status": "error", "n_actions": c.version})
            self.wrap_up(game_id)
            raise EngineStopped("game stopped, please report", 503)
        if check:
            w = self._warnings(base.state, act, new)
            if w["ignore_token"] or w["icon_token"] or (w["irreversible"] and check_irreversible):
                return {"needs_confirm": True, "version": base.version, **w}           # (nothing is stored: the page asks, then sends the move again)
        return self._commit(game_id, c, seat, act, new, request_id, marks=rec.marks, base=base)

    def _commit(self, game_id: str, c: "Cached", seat: int, act: Action, new: GameState, request_id: str | None, timeout: bool = False, marks: list | None = None,
                base: "Cached | None" = None) -> dict:
        """Store the move that took the state `base.state` to `new`: the step with the views of both players and, when the game is over, its end (played out or conceded).
        `base`: the cached game as it was when the move was checked (`move`). Everything here is built from it, and the keeper is told its version: another request
        of the same game may have committed and changed the shared cache `c` in between, and then the keeper must refuse this move (StaleVersion) instead of taking it
        as the next one (a move checked on version 0 stored as version 2: the same initial discard twice, a table a cold server could no longer read)."""
        with view_memo():
            return self._commit_memo(game_id, c, seat, act, new, request_id, timeout, marks, base)

    def _commit_memo(self, game_id: str, c: "Cached", seat: int, act: Action, new: GameState, request_id: str | None, timeout: bool, marks: list | None,
                     base: "Cached | None") -> dict:
        b = base if base is not None else dataclasses.replace(c, eff=list(c.eff))
        n = b.version + 1
        names = [nm or f"Player {i + 1}" for i, nm in enumerate(c.names)]
        over = new.phase is Phase.OVER
        conceded = over and act.kind == "concede"
        eff = list(b.eff)
        step = stepdata.step_for(b.state, act, new, n, eff, names[seat])
        written = bgalog.texts(b.state, act, new, names)                     # (the log of the step in BGA's words, one text per viewer)
        labels = {role: written[role] for role in bgalog.ROLES}
        step["label"] = written["full"]
        step["labels"] = dict(labels)                                     # (what each viewer reads of the step: the log of a page opened later is built from these)
        if marks and not timeout:                                          # the lines of the move one by one with their boards: the record keeps the full ones (live/substeps.py)
            subs = substeps.record_subs(b.state, marks, written["full"])
            if subs:
                step["subs"] = subs
        if timeout:                                                        # (`seat` is the player who ran out of time)
            labels = {role: f"{names[seat]} lost on time" for role in labels}
            step["label"] = f"{names[seat]} lost on time"
            step["labels"] = dict(labels)
        if over:                                                           # the end is announced in the game log of both players
            end = stepdata.announcement(new, names)
            labels = {role: f"{text}" + chr(10) + end for role, text in labels.items()}
            step["label"] = step["label"] + chr(10) + end
            step["labels"] = dict(labels)
        end_status = "conceded" if conceded else "finished"
        all_views = projection.views(new, labels)
        clock_now = None
        now = int(time.time() * 1000)
        studying = new.study is not None and new.prompt is not None and new.prompt.kind == "study"
        think_now = tc.think_advance(b.think, now, [] if studying else all_views["spectator"]["view"].get("to_act") or [], over)          # (every game keeps the thinking time, a clock or not)
        if over:
            for item in all_views.values():
                item["view"]["end"]["think"] = tc.think_seconds(think_now)
        if b.clock is not None:                                            # the time used by this move comes off the clocks that ran; a new turn brings the increment
            clock_now = tc.advance(b.clock, now, [] if studying else all_views["spectator"]["view"].get("to_act") or [], self._turn_key(new), over)
            for item in all_views.values():
                item["view"]["clock"] = tc.view(clock_now, now)
        if timeout and over:
            for item in all_views.values():
                item["view"]["end"]["reason"] = "overtime"                 # (the end screen says why the other player won)
        if marks and not timeout:                                          # every viewer gets the lines it reads with their boards, hidden like its view (live/substeps.py)
            for role, extra in substeps.viewer_subs(b.state, act, new, names, marks, all_views).items():
                all_views[role].update(extra)
                step.setdefault("sub_counts", {})[role] = len(extra["subs"])      # (a page opened later splits this viewer's log text the same way, `log`)
                if over:                                                   # (the end of the game stays with the move's own step)
                    all_views[role]["sub_label"] = extra["sub_label"] + chr(10) + end
        result = self.keeper.append(
            game_id, b.version, request_id or uuid.uuid4().hex, {"player": act.player, "kind": act.kind, "args": act.args}, step, all_views,
            snapshot={"engine": new.to_dict(), "eff": eff} if n % SNAPSHOT_EVERY == 0 or over or tc.of_days(b.clock) else None, status=end_status if over else None,
            end_reason=((f"seat {seat + 1} ran out of time (overtime)" if timeout else f"seat {seat + 1} conceded") if conceded else "the game was played to the end") if over else None,
            registry_event={"status": end_status, "n_actions": n, "result": ({**dataclasses.asdict(new.result), "turns": sum(p.get("turns", 0) for p in new.stats), **({"reason": "overtime"} if timeout else {})}) if new.result is not None else None} if over else None,
            config_patch={"think": think_now, **({"clock": clock_now} if clock_now is not None else {}), **({"study_started_at": now} if new.study is not None and b.state.study is None else {})})          # (Ark960 with a map choice: both are locked in, the study time of the maps begins with this move)          # (the clocks are stored with the move: one call to the keeper, not two)
        if not result.get("duplicate"):
            had_maps = bool(b.state.config.maps)
            c.version, c.state, c.eff = result["version"], new, eff
            if clock_now is not None:
                c.clock = clock_now
            c.think = think_now
            if not had_maps and new.config.maps:
                self._complete_header(game_id, new)                # (the players have chosen their maps: the viewer header gets them)
            if over:
                c.status = end_status
        mine = self.keeper.view(game_id, str(seat)) if result.get("duplicate") else {"version": result["version"], **all_views[str(seat)]}          # (the view just stored is the one the keeper would send back: no third call; a retried move reads the stored one)
        out = {"version": result["version"], "duplicate": bool(result.get("duplicate")), "status": c.status, **mine}
        if over and not result.get("duplicate"):
            self.wrap_up(game_id)                              # (after the answer is read: the keeper deletes the table once the record is exported)
        return out

    # ---- the time control -------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _to_act(state: GameState) -> list:
        if state.study is not None and state.prompt is not None and state.prompt.kind == "study":      # (Ark960: the study time is not on the clocks)
            return []
        return projection.seats_to_act({s: projection.decision(state, s) for s in (0, 1)})          # (free actions alone do not run a clock)

    @staticmethod
    def _turn_key(state: GameState) -> list | None:
        """[turns completed, the player to move] while a turn is on (the clock's increment is given when it changes), None otherwise."""
        return [state.turn, state.active_player] if state.phase in turns.PLAYING else None

    def _flag(self, game_id: str, c: "Cached", seat: int) -> dict:
        """The player's clock is at zero or below and the opponent claims the win: a concession of the player (the other wins with the scores of the position), announced as overtime."""
        act = Action(seat, "concede", {})
        try:
            new = apply(c.state, act)
        except IllegalAction as e:
            raise IllegalMove(str(e), 422)
        out = self._commit(game_id, c, seat, act, new, None, timeout=True)
        return {**out, "status": "conceded", "seat": seat, "timeout": True}

    def timeout(self, game_id: str, token: str) -> dict:
        """The game ends on time: the player whose clock is at zero or below loses at once (the pages of both players ask for it the moment a clock runs out; the first call
        ends the game, a later one finds it over). Either seat may ask; the server looks at the clocks."""
        c = self._load(game_id, fresh=True)
        seat = self._seat_of(c, token)
        self._not_paused(c)
        if c.status != "playing" or c.clock is None:
            raise IllegalMove("this game has no clock running", 409)
        now = int(time.time() * 1000)
        for loser in (1 - seat, seat):
            if tc.overtime(c.clock, now, loser):
                return self._flag(game_id, c, loser)
        raise IllegalMove("nobody is out of time", 409)

    def timeout_replay(self, game_id: str, token: str) -> dict:
        """A tournament game whose policy lets the player ask for a replay when the opponent's time runs out (`tournament.replay_on_timeout`, emu_s3): the table
        ends without a result and unrated (abandoned), and the tournament opens the same game again (docs/tournament_revamp_plan.md section 9)."""
        c = self._load(game_id, fresh=True)
        seat = self._seat_of(c, token)
        self._not_paused(c)
        s = self.keeper.state(game_id)
        if not (s["config"].get("tournament") or {}).get("replay_on_timeout"):
            raise IllegalMove("this game has no replay on a time-out", 409)
        if c.status != "playing" or c.clock is None:
            raise IllegalMove("this game has no clock running", 409)
        if not tc.overtime(c.clock, int(time.time() * 1000), 1 - seat):
            raise IllegalMove("your opponent still has time on their clock", 409)
        why = f"replay asked by {s['seats'][seat]['name'] or 'a player'}: the opponent ran out of time"
        self.keeper.set_status(game_id, "abandoned", end_reason=why, registry_event={"status": "abandoned", "n_actions": s["version"], "end_reason": why})
        with self._lock:
            self._cache.pop(game_id, None)
        self.wrap_up(game_id)
        return {"status": "abandoned", "replay": True}

    # ---- abandoning by agreement ---------------------------------------------------------------------------------------------------------
    # One player proposes, the other agrees (the game ends as `abandoned`: no winner, no record) or rejects (the proposer may not propose again for ABANDON_COOLDOWN seconds).
    # The proposal and the cooldowns live in the keeper's config (`abandon`), so every server instance sees them; the Table DO tells the sockets when it changes.
    def _abandon_state(self, game_id: str) -> tuple[dict, dict]:
        s = self.keeper.state(game_id)
        a = dict(s["config"].get("abandon") or {})
        return s, {"proposal": a.get("proposal"), "cooldown": dict(a.get("cooldown") or {})}

    def abandon_view(self, config: dict, now: float | None = None) -> dict:
        """What the page needs: the open proposal (who made it) and until when each seat may not propose (milliseconds), with the server's clock."""
        a = config.get("abandon") or {}
        return {"proposal": a.get("proposal"), "cooldown": a.get("cooldown") or {}, "now": int((now if now is not None else time.time()) * 1000), "cooldown_seconds": ABANDON_COOLDOWN}

    def _abandon_store(self, game_id: str, state: dict) -> dict:
        self.keeper.update_config(game_id, {"abandon": state})
        return self.abandon_view({"abandon": state})

    def abandon_propose(self, game_id: str, token: str) -> dict:
        c = self._load(game_id, fresh=True)
        seat = self._seat_of(c, token)
        self._not_paused(c)
        s, a = self._abandon_state(game_id)
        if s["status"] != "playing":
            raise AbandonRefused("only a running game can be abandoned", 409)
        if a["proposal"] and a["proposal"]["by"] != seat:             # both players want to stop: the other's proposal is answered by this one, the table is abandoned at once
            return self._abandon_now(game_id, c, a)
        if a["proposal"]:
            raise AbandonRefused("a proposal to abandon is already open", 409, {"proposal": a["proposal"]})
        now_ms = int(time.time() * 1000)
        wait = int(a["cooldown"].get(str(seat), 0)) - now_ms
        if wait > 0:
            raise AbandonRefused(f"you cannot propose to abandon again for {-(-wait // 60000)} minute(s)", 429, {"retry_after": -(-wait // 1000)})
        a["proposal"] = {"by": seat, "at": now_ms}
        return self._abandon_store(game_id, a)

    def _abandon_now(self, game_id: str, c: "Cached", a: dict) -> dict:
        a["proposal"] = None
        self._abandon_store(game_id, a)
        self.keeper.set_status(game_id, "abandoned", end_reason="abandoned by agreement", registry_event={"status": "abandoned", "n_actions": c.version})
        c.status = "abandoned"
        self.wrap_up(game_id)
        return {"status": "abandoned"}

    def abandon_status(self, game_id: str) -> dict:
        """The open proposal and the cooldowns with the game's status (for the pages that poll: no socket server pushes them)."""
        s = self.keeper.state(game_id)
        return {"status": s["status"], **self.abandon_view(s["config"])}

    def abandon_withdraw(self, game_id: str, token: str) -> dict:
        c = self._load(game_id, fresh=True)
        seat = self._seat_of(c, token)
        s, a = self._abandon_state(game_id)
        if not a["proposal"] or a["proposal"]["by"] != seat:
            raise AbandonRefused("you have no open proposal", 409)
        a["proposal"] = None
        return self._abandon_store(game_id, a)

    def abandon_answer(self, game_id: str, token: str, agree: bool) -> dict:
        c = self._load(game_id, fresh=True)
        seat = self._seat_of(c, token)
        self._not_paused(c)
        s, a = self._abandon_state(game_id)
        prop = a["proposal"]
        if s["status"] != "playing" or not prop:
            raise AbandonRefused("there is no proposal to answer", 409)
        if prop["by"] == seat:
            raise AbandonRefused("the other player answers your proposal", 403)
        if agree:
            return self._abandon_now(game_id, c, a)
        a["proposal"] = None
        a["cooldown"][str(prop["by"])] = int(time.time() * 1000) + ABANDON_COOLDOWN * 1000
        return {"status": "playing", **self._abandon_store(game_id, a)}

    # ---- casting any table (owner 2026-12-21) ---------------------------------------------------------------------------------------------
    # An account with the caster role asks to cast a running table that is not a tournament game; both seats are asked (pushed {type: "castreq"}) and must accept, then the
    # caster opens the caster view at once (no passphrase: `tournaments/cast.py` `table_open`). Either seat can end it at any time (the caster's sockets close). The requests
    # live in the keeper's config (`cast_requests`: account id -> {name, at, answers [seat 0, seat 1] (None / True / False), status pending / accepted / declined / ended}).
    def _cast_store(self, game_id: str, reqs: dict) -> list:
        self.keeper.update_config(game_id, {"cast_requests": reqs})
        view = self.cast_requests_view(reqs)
        try:
            self.keeper.notify(game_id, {"type": "castreq"})               # (goes to every socket, spectators too: no names; a seat page reads the list, the caster's page its status)
        except Exception:                                                   # noqa: BLE001 (the pages also read the list when they load)
            log.exception("the cast request push of %s failed", game_id)
        return view

    @staticmethod
    def cast_requests_view(reqs: dict) -> list:
        return [{"account": a, "name": r.get("name"), "at": r.get("at"), "status": r.get("status"), "answers": list(r.get("answers") or [None, None])}
                for a, r in sorted((reqs or {}).items(), key=lambda kv: kv[1].get("at") or 0) if r.get("status") in ("pending", "accepted")]

    def cast_request(self, game_id: str, account_id: str, name: str) -> dict:
        with self._cast_lock:
            s = self.keeper.state(game_id)
            cfg = s["config"]
            if s["status"] != "playing":
                raise CastRefused("only a game that is being played can be cast", 409)
            if cfg.get("tournament"):
                raise CastRefused("a tournament game is cast with a registration on the casting page", 409)
            if account_id in (cfg.get("account_0"), cfg.get("account_1")):
                raise CastRefused("you play in this game", 403)
            reqs = dict(cfg.get("cast_requests") or {})
            mine = reqs.get(account_id)
            if mine and mine.get("status") in ("pending", "accepted"):
                return {"status": mine["status"], "requests": self.cast_requests_view(reqs)}
            now = int(time.time() * 1000)
            if mine and mine.get("status") == "declined" and now - int(mine.get("decided_at") or 0) < CAST_RETRY_MS:
                raise CastRefused(f"the players declined: you can ask again in {-(-(CAST_RETRY_MS - now + int(mine.get('decided_at') or 0)) // 60000)} minute(s)", 429)
            if sum(1 for r in reqs.values() if r.get("status") == "accepted") >= CAST_TABLE_MAX:
                raise CastRefused(f"this game has {CAST_TABLE_MAX} casters already", 409)
            reqs[account_id] = {"name": str(name or "")[:40], "at": now, "answers": [None, None], "status": "pending"}
            return {"status": "pending", "requests": self._cast_store(game_id, reqs)}

    def cast_requests(self, game_id: str, token: str | None) -> dict:
        """The open requests and the casters let in, for the page of a seat (spectators are not told who casts)."""
        self._seat_of(self._load(game_id), token)
        s = self.keeper.state(game_id)
        return {"requests": self.cast_requests_view(s["config"].get("cast_requests") or {})}

    def cast_answer(self, game_id: str, token: str, account_id: str, accept: bool) -> dict:
        with self._cast_lock:
            c = self._load(game_id, fresh=True)
            seat = self._seat_of(c, token)
            reqs = dict(self.keeper.state(game_id)["config"].get("cast_requests") or {})
            r = reqs.get(account_id)
            if not r or r.get("status") != "pending":
                raise CastRefused("that request is not open", 409)
            r = {**r, "answers": list(r.get("answers") or [None, None])}
            r["answers"][seat] = bool(accept)
            if not accept:
                r.update(status="declined", decided_at=int(time.time() * 1000))
            elif all(x is True for x in r["answers"]):
                r.update(status="accepted", decided_at=int(time.time() * 1000))
            reqs[account_id] = r
            return {"status": r["status"], "requests": self._cast_store(game_id, reqs)}

    def cast_end(self, game_id: str, token: str, account_id: str) -> dict:
        """A seat takes the caster view back (or withdraws its yes to an open request): the caster's sockets close."""
        with self._cast_lock:
            c = self._load(game_id, fresh=True)
            self._seat_of(c, token)
            reqs = dict(self.keeper.state(game_id)["config"].get("cast_requests") or {})
            r = reqs.get(account_id)
            if not r or r.get("status") not in ("pending", "accepted"):
                raise CastRefused("that caster is not in this game", 409)
            reqs[account_id] = {**r, "status": "ended", "decided_at": int(time.time() * 1000)}
            view = self._cast_store(game_id, reqs)
        try:
            self.cast_revoke(game_id, account_id)
        except Exception:                                                   # noqa: BLE001 (the caster's ticket refresh fails anyway, within 10 minutes)
            log.exception("closing the caster sockets of %s failed", game_id)
        return {"status": "ended", "requests": view}

    def cast_table_status(self, game_id: str, account_id: str) -> dict:
        """What a caster may do on a table that is not a tournament game: {status: none / pending / accepted / declined / ended, can_request, seated, playing}."""
        try:
            s = self.keeper.state(game_id)
        except NoSuchTable:
            return {"status": "none", "can_request": False, "seated": False, "playing": False}
        cfg = s["config"]
        seated = account_id in (cfg.get("account_0"), cfg.get("account_1"))
        r = (cfg.get("cast_requests") or {}).get(account_id) or {}
        status = r.get("status") or "none"
        playing = s["status"] == "playing" and not cfg.get("tournament")
        return {"status": status, "answers": list(r.get("answers") or [None, None]) if r else None, "seated": seated, "playing": playing,
                "can_request": playing and not seated and status not in ("pending", "accepted")}

    def cast_granted(self, game_id: str, account_id: str) -> bool:
        """Both seats have let this account into the caster view of this running table (and it does not play in it)."""
        st = self.cast_table_status(game_id, account_id)
        return st["playing"] and not st["seated"] and st["status"] == "accepted"

    # ---- stopping the clock (owner 2026-12-20) --------------------------------------------------------------------------------------------
    # Both players type STOP and confirm: then no clock runs until either of them resumes (the moves are not refused). A player who waits while the other has not moved for
    # STOP_IDLE_MS may stop the clock alone. The open request lives in the keeper's config (`stopclock`); every change is pushed to the sockets as {type: "stopclock"}.
    def stopclock_view(self, config: dict, now: float | None = None) -> dict:
        sc = config.get("stopclock") or {}
        clock = config.get("clock") or {}
        return {"request": sc.get("request"), "halted": bool(clock.get("halted")), "idle_ms": STOP_IDLE_MS, "now": int((now if now is not None else time.time()) * 1000)}

    def _stop_table(self, game_id: str, token: str) -> tuple["Cached", int, dict]:
        c = self._load(game_id, fresh=True)
        seat = self._seat_of(c, token)
        self._not_paused(c)
        s = self.keeper.state(game_id)
        if s["status"] != "playing" or c.clock is None:
            raise IllegalMove("this game has no clock running", 409)
        return c, seat, s["config"]

    def _stop_store(self, game_id: str, c: "Cached", request: dict | None, clock: dict | None = None) -> dict:
        now = int(time.time() * 1000)
        patch: dict = {"stopclock": {"request": request}}
        if clock is not None:
            c.clock = clock
            patch["clock"] = clock
        self.keeper.update_config(game_id, patch)
        view = self.stopclock_view({"stopclock": {"request": request}, "clock": c.clock}, now / 1000)
        self.keeper.notify(game_id, {"type": "stopclock", **view, "clock": tc.view(c.clock, now)})
        return view

    def stopclock_status(self, game_id: str) -> dict:
        s = self.keeper.state(game_id)
        out = {"status": s["status"], **self.stopclock_view(s["config"])}
        if s["config"].get("clock"):
            out["clock"] = tc.view(s["config"]["clock"], int(time.time() * 1000))
        return out

    def stopclock_open(self, game_id: str, token: str) -> dict:
        with self._stop_lock:
            c, seat, cfg = self._stop_table(game_id, token)
            if c.clock.get("halted"):
                raise IllegalMove("the clock is stopped already", 409)
            req = (cfg.get("stopclock") or {}).get("request")
            if req:
                return self.stopclock_view(cfg)
            return self._stop_store(game_id, c, {"by": seat, "at": int(time.time() * 1000), "confirmed": [False, False]})

    def stopclock_confirm(self, game_id: str, token: str) -> dict:
        with self._stop_lock:
            c, seat, cfg = self._stop_table(game_id, token)
            req = (cfg.get("stopclock") or {}).get("request")
            if not req:
                raise IllegalMove("nobody has asked to stop the clock", 409)
            req = {**req, "confirmed": list(req.get("confirmed") or [False, False])}
            req["confirmed"][seat] = True
            if all(req["confirmed"]):
                return self._stop_store(game_id, c, None, tc.halt(c.clock, int(time.time() * 1000)))
            return self._stop_store(game_id, c, req)

    def stopclock_cancel(self, game_id: str, token: str) -> dict:
        with self._stop_lock:
            c, seat, cfg = self._stop_table(game_id, token)
            if not (cfg.get("stopclock") or {}).get("request"):
                return self.stopclock_view(cfg)
            return self._stop_store(game_id, c, None)

    def stopclock_resume(self, game_id: str, token: str) -> dict:
        with self._stop_lock:
            c, seat, cfg = self._stop_table(game_id, token)
            if not c.clock.get("halted"):
                raise IllegalMove("the clock is not stopped", 409)
            return self._stop_store(game_id, c, None, tc.unhalt(c.clock, int(time.time() * 1000), self._to_act(c.state)))

    def stopclock_idle(self, game_id: str, token: str) -> dict:
        """The player who waits stops the clock alone: the other has not moved for two minutes."""
        with self._stop_lock:
            c, seat, cfg = self._stop_table(game_id, token)
            now = int(time.time() * 1000)
            if c.clock.get("halted"):
                raise IllegalMove("the clock is stopped already", 409)
            if seat in self._to_act(c.state):
                raise IllegalMove("it is your move", 409)
            if c.clock.get("at") is None or now - c.clock["at"] < STOP_IDLE_MS:
                raise IllegalMove("your opponent has moved less than two minutes ago", 409)
            return self._stop_store(game_id, c, None, tc.halt(c.clock, now))

    def concede(self, game_id: str, token: str) -> dict:
        """The player gives up: a move of the game like any other (the engine ends it, the other player wins with the scores of the position), announced in both game logs."""
        c = self._load(game_id, fresh=True)
        seat = self._seat_of(c, token)
        self._not_paused(c)
        if c.status == "waiting":                                         # nobody to play against yet: the table is just closed
            self.keeper.set_status(game_id, "conceded", end_reason=f"seat {seat + 1} conceded", registry_event={"status": "conceded", "n_actions": c.version})
            c.status = "conceded"
            self.wrap_up(game_id)
            return {"status": "conceded", "seat": seat}
        if c.status != "playing":
            raise IllegalMove("this game has ended", 409)
        if CONCEDE_MIN_POINTS and gamestats.scores(c.state)[1 - seat] < CONCEDE_MIN_POINTS:
            raise IllegalMove(f"you can concede once your opponent has {CONCEDE_MIN_POINTS} points", 409)
        act = Action(seat, "concede", {})
        try:
            new = apply(c.state, act)
        except IllegalAction as e:
            raise IllegalMove(str(e), 422)
        out = self._commit(game_id, c, seat, act, new, None)
        return {**out, "status": "conceded", "seat": seat}

    # ---- a finished game, read back ----------------------------------------------------------------------------------------------------
    def registry_row(self, game_id: str) -> dict | None:
        return self.registry.latest(game_id) if self.registry is not None else None

    def outcome(self, game_id: str) -> dict:
        """The end page's data: who played, how the game ended, the scores. From the registry, so it also works after the keeper has deleted the table."""
        row = self.registry_row(game_id)
        if row is None:
            raise NoSuchTable("no such game", 404)
        if row.get("status") not in reg.FINAL:
            raise NotReplayable(row.get("status", "unknown"))
        result = row.get("result")
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except ValueError:
                result = None
        stamp = lambda v: v.isoformat() if hasattr(v, "isoformat") else v        # noqa: E731 (BigQuery returns datetimes)
        try:
            cfg = json.loads(row.get("config") or "{}")
        except ValueError:
            cfg = {}
        rated = bool(cfg.get("rated"))
        tie_to_second = bool((cfg.get("tournament") or {}).get("tie_to_second"))  # (a tournament match: a true tie is the second player's win, the end page says so)
        return {"game_id": game_id, "status": row["status"], "end_reason": row.get("end_reason"), "names": list(row.get("player_names") or []), "maps": list(row.get("maps") or []),
                "marine_worlds": row.get("marine_worlds"), "result": result, "n_actions": row.get("n_actions"), "started_at": stamp(row.get("started_at")), "ended_at": stamp(row.get("ended_at")),
                "replayable": bool(row.get("gcs_path")), "engine_version": row.get("engine_version"), "stats": self._stats(row), "rated": rated, "tie_to_second": tie_to_second, "ratings": self.rating_changes(game_id) if rated else [], **({"scavenge": cfg["scavenge"]} if cfg.get("scavenge") else {})}

    def _stats(self, row: dict) -> dict | None:
        """The statistics stored in the record of the game (computed now for a record that has none)."""
        path = row.get("gcs_path")
        if not path or self.archive is None:
            return None
        hit = self._stat_cache.get(path)
        if hit is None:
            try:
                record = arch.decode(self.archive.read(path))
                hit = record.get("stats") or stats_of(record)
            except Exception:                                    # noqa: BLE001 (the end page works without the numbers)
                log.exception("the statistics of %s could not be read", path)
                return None
            with self._lock:
                self._stat_cache[path] = hit
                while len(self._stat_cache) > 64:
                    self._stat_cache.pop(next(iter(self._stat_cache)))
        return hit

    def end_elos(self, game_id: str, cfg: dict | None = None) -> dict:
        """The Elo of each seat for the results table: a rated game's new rating and its change, else the account's rating as it is now (change 0). `pending`: a rated game whose
        ratings are not written yet (the wrap-up runs a moment after the last move): ask again. A seat without an account has none."""
        over = True
        if cfg is None:
            try:
                kept = self.keeper.state(game_id)
                cfg, over = kept["config"], kept["status"] in ("finished", "conceded")
            except Exception:                                    # noqa: BLE001 (the table is gone: the registry keeps its config)
                row = self.registry_row(game_id) or {}
                over = row.get("status") in ("finished", "conceded")
                try:
                    cfg = json.loads(row.get("config") or "{}") if isinstance(row.get("config"), str) else (row.get("config") or {})
                except ValueError:
                    cfg = {}
        rated = bool(cfg.get("rated"))
        changes = {c["seat"]: c for c in self.rating_changes(game_id)} if rated else {}
        now = self._elos(cfg)
        seats = []
        for i in (0, 1):
            if i in changes:
                seats.append({"elo": changes[i]["after"], "change": changes[i]["delta"]})
            elif now[i] is not None and not rated:
                seats.append({"elo": now[i], "change": 0})
            else:
                seats.append(None)
        return {"seats": seats, "rated": rated, "pending": rated and len(changes) < 2 and any(cfg.get(f"account_{i}") for i in (0, 1)),
                **({"scavenge": cfg["scavenge"]} if over and cfg.get("scavenge") else {})}          # (a scavenged game: how the original ended, never before this one is over)

    def map_of(self, game_id: str, map_id: str = "") -> dict:
        """The map of a finished / conceded Ark960 game with its own placement bonuses and nothing built on it (the hover over "2a#" in the match lists): the one named `map_id` (each player may have chosen their own), else the first. Read from
        the record; a finished game never changes."""
        row = self.registry_row(game_id)
        if row is None:
            raise NoSuchTable("no such game", 404)
        path = row.get("gcs_path")
        if row.get("status") not in ("finished", "conceded") or not path or self.archive is None:
            raise NotReplayable(row.get("status", "unknown"))
        hit = self._map_cache.get(path)
        if hit is None:
            record = arch.decode(self.archive.read(path))
            maps = (record.get("viewer") or {}).get("maps") or []
            if (record.get("options") or {}).get("game_mode") != "ark960" or not maps:
                raise NoSuchTable("no Ark960 map for this game", 404)
            hit = maps
            with self._lock:
                self._map_cache[path] = hit
                while len(self._map_cache) > 64:
                    self._map_cache.pop(next(iter(self._map_cache)))
        return next((m for m in hit if str(m.get("id")) == map_id), hit[0])

    def recorded_replay(self, game_id: str) -> dict:
        """The replay JSON of a finished / conceded table, from its record in GCS (no engine: replay/from_record.py)."""
        from ark_nova.replay.from_record import replay_from_record
        row = self.registry_row(game_id)
        if row is None:
            raise NoSuchTable("no such game", 404)
        if row.get("status") not in ("finished", "conceded") or not row.get("gcs_path") or self.archive is None:
            raise NotReplayable(row.get("status", "unknown"))
        path = row["gcs_path"]
        hit = self._replays.get(path)
        if hit is None:
            hit = replay_from_record(arch.decode(self.archive.read(path)), game_id)
            self._replays[path] = hit
            while len(self._replays) > 8:
                self._replays.pop(next(iter(self._replays)))
        scavenge = None
        try:                                                     # the Elo of the accounts on this site (results table: the new rating and its change)
            cfg = json.loads(row.get("config") or "{}") if isinstance(row.get("config"), str) else (row.get("config") or {})
            scavenge = cfg.get("scavenge")                       # (a scavenged game: the results name the original game)
            elos = self.end_elos(game_id, cfg)["seats"]
        except Exception:                                        # noqa: BLE001 (the replay works without them)
            log.exception("the Elo of %s could not be read", game_id)
            elos = [None, None]
        players = [{**p, **({"elo_after": e["elo"], "elo_change": e["change"]} if e else {})} for p, e in zip(hit["players"], elos)]
        return {**hit, "players": players, **({"scavenge": scavenge} if scavenge else {})}

    # ---- the registry and the record ----------------------------------------------------------------------------------------------------
    def sync_registry(self, game_id: str, patch: dict | None = None) -> bool:
        """Append the keeper's pending registry events to BigQuery as complete rows, then acknowledge them. Never raises: a failure leaves the events in the keeper for the next
        try (BigQuery is not on the path of a move). `patch`: fields added to the last event (the path of the exported record)."""
        if self.registry is None:
            return True
        try:
            kept = self.keeper.state(game_id)
            events = self.keeper.registry(game_id)
            if patch and events:
                events[-1]["event"].update(patch)
            for item in events:
                self.registry.append(reg.build_row(game_id, item["seq"], kept, item["event"]))
            if events:
                self.keeper.ack_registry(game_id, events[-1]["seq"])
            return True
        except Exception:                                    # noqa: BLE001 (any failure of BigQuery or of the keeper)
            log.exception("registry sync of %s failed; the events stay in the keeper", game_id)
            return False

    def wrap_up(self, game_id: str) -> bool:
        """An ended table: export its record (finished and conceded games only), write the final registry row with the path, then let the keeper delete the table. Safe to call
        again after a failure. An abandoned table is not exported; a table in error is kept for a look. Never raises."""
        try:
            kept = self.keeper.state(game_id)
            status = kept["status"]
            if status not in reg.FINAL:
                return False
            self._run_end_hooks(game_id, kept, status)                # (a tournament match records its result; safe to repeat, so it runs on every try)
            patch = None
            if status in ("finished", "conceded"):
                if self.archive is None:
                    return False
                rec = self.keeper.record(game_id)
                last = self.keeper.registry(game_id)
                result = next((e["event"].get("result") for e in reversed(last) if e["event"].get("result") is not None), None)
                record = arch.build_record(kept, rec, result)
                try:
                    snap = kept.get("snapshot") or {}
                    moved = kept["config"].get("engine_moves") and snap.get("version") == kept["version"]          # (played under more than one version of the rules: only the final position has the numbers)
                    record["stats"] = {"schema": 1, "players": gamestats.final(GameState.from_dict(snap["state"]["engine"]))} if moved else stats_of(record)                      # the end page's numbers (a failure here must not lose the record)
                except Exception:                                    # noqa: BLE001
                    log.exception("the statistics of %s could not be computed", game_id)
                data = arch.encode(record)
                now = datetime_now()
                path = self.archive.write(arch.path_for(game_id, now), data)
                patch = {"gcs_path": path, "exported_at": int(now.timestamp() * 1000), "record_bytes": len(data), "ended_at": kept.get("ended_at")}
            self._note_end(game_id, kept, status)                   # (the accounts' lists of tables: a failure here must not hold the wrap-up back)
            if status in ("finished", "conceded"):
                self._rate(game_id, kept)                           # (before the keeper forgets the table; it is applied once, a failure here is tried again with the wrap-up)
            if not self.sync_registry(game_id, patch):
                return False
            if status != "error":
                self.keeper.finalize(game_id)
                with self._lock:
                    self._cache.pop(game_id, None)
            return True
        except Exception:                                    # noqa: BLE001
            log.exception("wrap-up of %s failed; it can be run again", game_id)
            return False

    def _run_end_hooks(self, game_id: str, kept: dict, status: str) -> None:
        if not self.end_hooks:
            return
        for hook in [h for h in self.end_hooks if not getattr(h, "needs_state", True)]:          # (a hook without the final state, the chat's seal: it runs even when the state cannot be read)
            try:
                hook(game_id, kept, status, None)
            except Exception:                                # noqa: BLE001
                log.exception("an end hook of %s failed", game_id)
        hooks = [h for h in self.end_hooks if getattr(h, "needs_state", True)]
        if not hooks:
            return
        try:
            state = self._load(game_id, fresh=True).state
        except Exception:                                    # noqa: BLE001
            log.exception("the final state of %s could not be read for the end hooks", game_id)
            return
        for hook in hooks:
            try:
                hook(game_id, kept, status, state)
            except Exception:                                # noqa: BLE001 (a hook that fails does not hold the wrap-up back; it runs again with the next try)
                log.exception("an end hook of %s failed", game_id)

    @staticmethod
    def winner_seat(cfg: dict, res) -> int | None:
        """The seat that won, by the game's result and the table's rules: the other seat of a concession (or overtime), the winner on points, and in a tournament match with
        `tie_to_second` the player who went second (seat 1) on a true tie (docs/casting_plan.md 4.6). None: a draw."""
        if res is None:
            return None
        if res.conceded is not None:
            return 1 - res.conceded
        if res.winner is None and (cfg.get("tournament") or {}).get("tie_to_second"):
            return 1
        return res.winner

    def _rate(self, game_id: str, kept: dict) -> None:
        """The ratings of a rated game that has ended: the winner (a draw counts half) by the scores, the loser of a concession (however early: owner 2026-12-18) or of overtime. A game without
        two different accounts, an abandoned or a friendly game: nothing changes. Written once (the store refuses a game that is already rated)."""
        cfg = kept.get("config") or {}
        if not cfg.get("rated") or self.ratings is None:
            return
        ids = [cfg.get("account_0"), cfg.get("account_1")]
        if None in ids or ids[0] == ids[1]:
            return
        c = self._load(game_id, fresh=True)
        res = c.state.result
        if res is None:
            return
        won = self.winner_seat(cfg, res)                                   # (a tournament's true tie is rated as the second player's win, owner 2026-12-12)
        score_a = 0.5 if won is None else (1.0 if won == 0 else 0.0)
        at = datetime_now().isoformat()
        for _ in range(4):
            now = self.ratings.ratings_of(ids)
            if len(now) < 2:
                return
            ra, rb = now[ids[0]][0], now[ids[1]][0]
            ga, gb = now[ids[0]][1], now[ids[1]][1]
            na, nb = elo.updated(ra, rb, score_a, ga, gb)
            out = self.ratings.commit_ratings(game_id, [elo.RatingChange(game_id, ids[0], 0, ids[1], score_a, ra, na, at, elo.k_for(ga)), elo.RatingChange(game_id, ids[1], 1, ids[0], 1.0 - score_a, rb, nb, at, elo.k_for(gb))])
            if out != "changed":
                return
        raise RuntimeError(f"the ratings of {game_id} kept changing while it was rated")

    # ---- the tables of an account -------------------------------------------------------------------------------------------------------
    def _note_tables(self, game_id: str, accounts: list, rated: bool) -> None:
        """Each account of a game between accounts gets the table in its list (`my_games`); the opponent is filled in as soon as both are known. Never raises."""
        if self.ratings is None:
            return
        try:
            at = datetime_now().isoformat()
            for seat, acc in enumerate(accounts):
                other = accounts[1 - seat]
                if acc:
                    self.ratings.add_table(str(acc), game_id, seat, str(other) if other else "", rated, at)
        except Exception:                                    # noqa: BLE001
            log.exception("the table %s could not be added to the accounts' lists", game_id)

    def _note_end(self, game_id: str, kept: dict, status: str) -> None:
        """The table ended: its status and, for a finished or conceded game, "win" / "loss" / "draw" for each account. Never raises."""
        cfg = kept.get("config") or {}
        ids = [cfg.get("account_0"), cfg.get("account_1")]
        if self.ratings is None or not any(ids):
            return
        try:
            results: dict = {}
            if status in ("finished", "conceded") and all(ids):
                res = self._load(game_id, fresh=True).state.result
                if res is not None:
                    won = self.winner_seat(cfg, res)
                    for seat, acc in enumerate(ids):
                        results[str(acc)] = "draw" if won is None else ("win" if won == seat else "loss")
            self.ratings.finish_table(game_id, status, datetime_now().isoformat(), results)
        except Exception:                                    # noqa: BLE001
            log.exception("the end of table %s could not be written to the accounts' lists", game_id)

    def my_games(self, account) -> list:
        """The tables of a logged-in account, newest first, each with the way back: a table in progress opens at `play_url` (the seat belongs to the account, no link needed), one that has ended at the
        end page and, when its record was kept, the replay."""
        if account is None or self.ratings is None:
            return []
        rows = self.ratings.tables_of(account.id, 50)
        names = self.ratings.usernames(sorted({r["opponent_id"] for r in rows if r["opponent_id"]}))
        out = []
        for r in rows:
            if r["status"] == "abandoned":                                    # (an abandoned table keeps its id and its rows but is not part of the history)
                continue
            g, over = r["game_id"], r["status"] != "live"
            out.append({"game_id": g, "opponent_id": r["opponent_id"], "opponent": names.get(r["opponent_id"], r["opponent_id"] or "waiting for an opponent"), "rated": bool(r["rated"]),
                        "status": r["status"], "result": r["result"], "created_at": r["created_at"], "ended_at": r["ended_at"],
                        "play_url": None if over else f"/play.html?game={g}", "end_url": f"/end.html?game={g}" if over and r["status"] in ("finished", "conceded") else None,
                        "replay_url": f"/observation-tower?table={g}" if r["status"] in ("finished", "conceded") else None})
        return out

    def completed_games(self, account) -> list:
        """Finished and conceded games for the history lightbox, with seat-relative scores and maps."""
        if account is None or self.ratings is None:
            return []
        rows = [r for r in self.ratings.tables_of(account.id, 50) if r["status"] in ("finished", "conceded")]
        if not rows:
            return []
        ids = sorted({account.id, *(r["opponent_id"] for r in rows if r["opponent_id"])})
        names = self.ratings.usernames(ids)
        ratings = self.ratings.ratings_of(ids)
        try:
            details = self.registry.latest_many([r["game_id"] for r in rows]) if self.registry else {}
        except Exception:  # noqa: BLE001 (the account's match list remains available if the registry is down)
            log.exception("The completed match details could not be read")
            details = {}

        def object_field(value):
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except ValueError:
                    return {}
            return value if isinstance(value, dict) else {}

        def entry(history):
            game_id, seat = history["game_id"], history["seat"]
            opponent = history["opponent_id"]
            row = details.get(game_id) or {}
            result = object_field(row.get("result"))
            config = object_field(row.get("config"))
            options = config.get("options") or {}
            scores = result.get("scores") or []
            maps = row.get("maps") or options.get("maps") or []
            # The turns of a game = those of the player who took fewer (28 and 28: 28; 27 and 28: 27, whoever won; owner 2026-12-22). The registry keeps the turns of
            # both together: the players alternate, so half of it, rounded down, is that number, for the games stored before too.
            turns = result["turns"] // 2 if isinstance(result.get("turns"), int) else None
            if turns is None and row.get("gcs_path"):
                players = (self._stats(row) or {}).get("players") or []
                if players and all(isinstance(p.get("turns"), int) for p in players):
                    turns = min(p["turns"] for p in players)
            reason = str(row.get("end_reason") or "").lower()
            timeout = result.get("reason") in ("overtime", "timeout") or "ran out of time" in reason
            outcome = history["result"]
            if not outcome:
                conceded = result.get("conceded")
                if conceded is None and reason.startswith(("seat 1 ", "seat 2 ")) and history["status"] == "conceded":
                    conceded = int(reason[5]) - 1
                if conceded in (0, 1):
                    outcome = "loss" if seat == conceded else "win"
                elif result.get("winner") in (0, 1):
                    outcome = "win" if seat == result["winner"] else "loss"
                elif len(scores) == 2 and scores[0] == scores[1]:
                    outcome = "draw"
            ended_at = row.get("ended_at") or history["ended_at"]
            return {
                "game_id": game_id, "status": history["status"], "rated": bool(history["rated"]),
                "opponent": names.get(opponent) or ((row.get("player_names") or [None, None])[1 - seat] if len(row.get("player_names") or []) == 2 else None),
                "your_elo": round(ratings[account.id][0]) if account.id in ratings else None,
                "opponent_elo": round(ratings[opponent][0]) if opponent in ratings else None,
                "mode": "scavenging" if config.get("scavenge") else options.get("game_mode"), "result": outcome, "turns": turns,
                "map": maps[seat] if len(maps) > seat else None,
                "score": [scores[seat], scores[1 - seat]] if len(scores) == 2 else None,
                "end_reason": "timeout" if timeout else "conceded" if history["status"] == "conceded" else None,
                "ended_at": ended_at.isoformat() if hasattr(ended_at, "isoformat") else ended_at,
                "end_url": f"/end.html?game={game_id}",
                "replay_url": f"/observation-tower?table={game_id}" if row.get("gcs_path") else None,
            }

        # Older records may need archive reads for their turn counts. Bound those reads and keep the original row order.
        if any(row.get("gcs_path") and object_field(row.get("result")).get("turns") is None for row in details.values()):
            with ThreadPoolExecutor(max_workers=4) as pool:
                return list(pool.map(entry, rows))
        return [entry(row) for row in rows]

    def rating_changes(self, game_id: str) -> list:
        """The rating changes of a rated game, for the end page: who, before, after, with the account names."""
        if self.ratings is None:
            return []
        rows = self.ratings.rating_changes(game_id)
        names = self.ratings.usernames([r.account_id for r in rows]) if rows else {}
        return [{"seat": r.seat, "account_id": r.account_id, "name": names.get(r.account_id, r.account_id), "result": r.result, "before": round(r.before), "after": round(r.after), "delta": round(r.after - r.before, 1)}
                for r in rows]

    # ---- the cache ------------------------------------------------------------------------------------------------------------------------
    def _remember(self, game_id: str, c: Cached) -> None:
        with self._lock:
            self._cache[game_id] = c
            self._cache.move_to_end(game_id)
            while len(self._cache) > CACHE_GAMES:
                self._cache.popitem(last=False)

    def _load(self, game_id: str, fresh: bool = False) -> Cached:
        with self._lock:
            hit = self._cache.get(game_id)
        if hit is not None and not fresh:
            return hit
        s = self.keeper.state(game_id)
        if s["snapshot"] is None:
            raise NoSuchTable("the table has no snapshot", 404)
        if s.get("engine_version") != self.engine_version and s["status"] in ("waiting", "playing"):
            return self._move_to_engine(game_id, s)                        # (an engine release: the game goes on under the new rules)
        snap = s["snapshot"]["state"]
        state, _, eff, _ = self._fold(GameState.from_dict(snap["engine"]), s["actions"], int(s["snapshot"]["version"]), list(snap.get("eff") or []))
        c = Cached(s["version"], state, [x["token_hash"] for x in s["seats"]], s["status"], [x["name"] for x in s["seats"]], eff, s["config"].get("clock"), s["config"].get("paused"), s["config"].get("think"))
        self._remember(game_id, c)
        if hit is None and c.status == "playing":
            self._refresh_views(game_id, c, s)
        return c

    def _decisions_differ(self, game_id: str, state: GameState) -> bool:
        """Are the stored decisions of the seats not what the rules running now offer in this position?"""
        for seat in (0, 1):
            stored = (self.keeper.view(game_id, str(seat)) or {}).get("decision") or {}
            fresh = projection.decision(state, seat) or {}
            if json.dumps(stored.get("actions") or [], sort_keys=True) != json.dumps(fresh.get("actions") or [], sort_keys=True):
                return True
        return False

    @staticmethod
    def _views_now(state: GameState, clock: dict | None, note: str) -> dict:
        """The views of every role made again from the position, with the clocks as they are."""
        views = projection.views(state, {role: note for role in projection.ROLES})
        if clock:
            now = int(time.time() * 1000)
            for item in views.values():
                item["view"]["clock"] = tc.view(clock, now)
        return views

    def _refresh_views(self, game_id: str, c: "Cached", s: dict) -> None:
        """The first load of a game by this process: when the stored seat decisions are not what the rules running now offer (a deploy changed a rule while the game
        waited, e.g. Pilfering's random card, 2026-12-18), the views are made again from the state and stored (`rewind` to the version itself deletes nothing), and the
        pages load again. Never raises: the game goes on with the stored views."""
        try:
            if not self._decisions_differ(game_id, c.state):
                return
            note = REFRESHED
            views = self._views_now(c.state, s["config"].get("clock"), note)
            self.keeper.rewind(game_id, c.version, {"engine": c.state.to_dict(), "eff": c.eff}, views=views, engine_version=s.get("engine_version") or self.engine_version,
                               message={"type": "admin", "what": "refresh", "reload": True, "note": note})
            log.info("live game %s: views refreshed for the rules running now", game_id)
        except Exception:                                                     # noqa: BLE001
            log.exception("live game %s: the views could not be refreshed", game_id)

    @staticmethod
    def _fold(state: GameState, items: list, n: int, eff: list, check: bool = False) -> tuple:
        """Play the stored actions `items` ({n, action}) on `state` (at version `n`): (the state, its version, the effective steps, None). With `check` every action must be
        legal for the engine running now: at the first one that is not, the fold stops there and the last item is that action's number (the move to a new engine, an undo)."""
        for item in items:
            a = item["action"]
            act = Action(int(a["player"]), a["kind"], dict(a.get("args") or {}))
            before = state
            if check:
                try:
                    if not fork.is_legal(state, act):
                        return state, n, eff, n + 1
                    state = apply(state, act)
                except Exception:                                           # noqa: BLE001 (a rule the new engine does not have, a broken state: not playable)
                    return state, n, eff, n + 1
            else:
                state = apply(state, act)
            n += 1
            if a["kind"] in ("undo_last", "undo_initial"):
                del eff[-1:]
            elif a["kind"] == "restart_turn":
                took = len((before.checkpoint or {}).get("actions") or [])
                if took:
                    del eff[-took:]
            else:
                eff.append(n)
        return state, n, eff, None

    def _replay_from_start(self, game_id: str, cfg: dict, upto: int | None = None) -> tuple:
        """The game played again from its seed with the engine running now, every move checked: (state, version, eff, the first move that is not legal any more or None)."""
        actions = self.keeper.record(game_id)["actions"]
        if upto is not None:
            actions = [a for a in actions if a["n"] <= upto]
        return self._fold(new_game(cfg["options"], cfg["player_ids"], cfg["tail_seed"]), actions, 0, [], check=True)

    def _move_to_engine(self, game_id: str, s: dict) -> "Cached":
        """A table made with another engine version (owner 2026-12-16): a tournament game is played again from its seed under the rules running now and moves to them; if a
        move is not legal under them, the game is paused at it for an admin to take it back (`admin_rewind`). Any other game goes on from its position (`_carry_over`)."""
        cfg, old, now = s["config"], s.get("engine_version"), int(time.time() * 1000)
        if not cfg.get("tournament"):
            return self._carry_over(game_id)
        hashes, names = [x["token_hash"] for x in s["seats"]], [x["name"] for x in s["seats"]]
        state, n, eff, bad = self._replay_from_start(game_id, cfg)
        if bad is None:
            self.keeper.update_config(game_id, {**fingerprint(), "engine_version": self.engine_version,
                                                "engine_moves": [*(cfg.get("engine_moves") or []), {"from": old, "to": self.engine_version, "at": now}]})
            self.keeper.rewind(game_id, n, {"engine": state.to_dict(), "eff": eff}, engine_version=self.engine_version)
            log.info("live table %s moved from engine %s to %s", game_id, old, self.engine_version)
            c = Cached(n, state, hashes, s["status"], names, eff, cfg.get("clock"), cfg.get("paused"), cfg.get("think"))
        else:
            paused = cfg.get("paused") or {}
            if paused.get("blocked_at") != bad:                             # (once: a later load of the same table finds it paused already)
                clock = tc.pause(cfg["clock"], now) if cfg.get("clock") else None
                paused = {**paused, "by": paused.get("by") or "engine", "by_name": paused.get("by_name") or "Park Nova", "at": paused.get("at") or now, "blocked_at": bad,
                          "reason": paused.get("reason") or f"The rules were updated (engine {self.engine_version}): move {bad} is not legal under them. An admin will take it back."}
                self.keeper.update_config(game_id, {"paused": paused, **({"clock": clock} if clock else {})})
                self.keeper.notify(game_id, {"type": "admin", "what": "pause", "paused": public_pause(paused), "clock": tc.view(clock, now) if clock else None})
                log.warning("live table %s: move %s is not legal under engine %s; paused", game_id, bad, self.engine_version)
                cfg = {**cfg, "paused": paused, **({"clock": clock} if clock else {})}
            c = Cached(s["version"], state, hashes, s["status"], names, eff, cfg.get("clock"), cfg.get("paused"), cfg.get("think"))      # (the state stops before the move: nothing is played while it is paused)
        self._remember(game_id, c)
        return c

    def _carry_over(self, game_id: str) -> "Cached":
        """A game that is not a tournament game goes on under the rules running now, from the position it is in: a release never ends a game (owner 2026-12-24). The moves up to the
        stored position are not played again, so a changed rule cannot refuse them; a turn-based game stores its position with every move (`_commit_memo`). A real-time game that was
        being played during the release can have a few moves after its stored position: at the first one the new rules refuse the game goes back to just before it. A position that
        cannot be read raises and leaves the table as it is."""
        with self._move_lock:                                                  # (one request at a time: a second one must not take back a move made after the first)
            s = self.keeper.state(game_id)
            cfg, old, now = s["config"], s.get("engine_version"), int(time.time() * 1000)
            if old == self.engine_version or s["status"] not in ("waiting", "playing"):
                return self._load(game_id, fresh=True)
            snap = s["snapshot"]["state"]
            state, n, eff, bad = self._fold(GameState.from_dict(snap["engine"]), s["actions"], int(s["snapshot"]["version"]), list(snap.get("eff") or []), check=True)
            clock, think = cfg.get("clock"), cfg.get("think")
            patch = {**fingerprint(), "engine_version": self.engine_version, "engine_moves": [*(cfg.get("engine_moves") or []), {"from": old, "to": self.engine_version, "at": now}]}
            views = message = None
            if bad is not None:
                note = f"The rules were updated: the game goes on from move {n}."
                to_act = self._to_act(state)
                if clock:
                    clock = {**tc.resume(clock, now, to_act), "turn_key": self._turn_key(state)}          # (the turn the game is back in: its increment is not given a second time)
                    patch["clock"] = clock
                if think:
                    think = patch["think"] = tc.think_advance(think, now, to_act, False)
            elif s["status"] == "playing" and self._decisions_differ(game_id, state):
                note = REFRESHED
            else:
                note = None
            if note:
                views, message = self._views_now(state, clock, note), {"type": "admin", "what": "refresh", "reload": True, "note": note}
            self.keeper.update_config(game_id, patch)
            self.keeper.rewind(game_id, n, {"engine": state.to_dict(), "eff": eff}, views=views, engine_version=self.engine_version, message=message)
            log.info("live table %s goes on under engine %s (made with %s) at version %s of %s", game_id, self.engine_version, old, n, s["version"])
            c = Cached(n, state, [x["token_hash"] for x in s["seats"]], s["status"], [x["name"] for x in s["seats"]], eff, clock, cfg.get("paused"), think)
            self._remember(game_id, c)
            self._cast_logs.pop(game_id, None)
            return c

    @staticmethod
    def _not_paused(c: "Cached") -> None:
        if c.paused:
            raise Paused("an admin has paused this game: " + (c.paused.get("reason") or "no reason given"), 409)

    # ---- an admin's tools for a tournament game (docs/admin_games_plan.md; the routes are api/admin.py, admins only) ------------------------------------------------
    def _admin_table(self, game_id: str, actor_id: str | None) -> dict:
        s = self.keeper.state(game_id)
        cfg = s["config"]
        if not cfg.get("tournament"):
            raise IllegalMove("only tournament games can be managed here", 409)
        if actor_id is not None and actor_id in (cfg.get("account_0"), cfg.get("account_1")):
            raise Forbidden("you play in this game: another admin must do this", 403)
        return s

    def admin_game(self, game_id: str, actor_id: str | None = None) -> dict:
        """What the Games tab shows of a tournament game: status, players, clocks, the pause and every move as the spectators read it (no hidden card)."""
        s = self._admin_table(game_id, actor_id)
        if s["status"] in ("waiting", "playing"):
            self._load(game_id, fresh=True)                                 # (a table of an older engine moves to the new one here)
            s = self.keeper.state(game_id)
        cfg, now = s["config"], int(time.time() * 1000)
        rec = self.keeper.record(game_id)
        acts = {a["n"]: a["action"] for a in rec["actions"]}
        moves = []
        for st in rec["steps"]:
            step = st["step"] or {}
            a = acts.get(st["n"]) or {}
            moves.append({"n": st["n"], "seat": a.get("player"), "kind": a.get("kind"), "label": (step.get("labels") or {}).get("spectator") or step.get("label") or a.get("kind") or ""})
        return {"game_id": game_id, "status": s["status"], "version": s["version"], "names": [x["name"] for x in s["seats"]], "tournament": cfg.get("tournament"),
                "paused": public_pause(cfg.get("paused")), "clock": tc.view(cfg["clock"], now) if cfg.get("clock") else None, "engine_version": s.get("engine_version"),
                "engine_now": self.engine_version, "moves": moves}

    @staticmethod
    def _reason(text) -> str:
        reason = " ".join(str(text or "").split())[:200]
        if not reason:
            raise IllegalMove("give a reason (the players see it)", 422)
        return reason

    def admin_pause(self, game_id: str, actor, reason: str) -> dict:
        s = self._admin_table(game_id, actor.id)
        if s["status"] != "playing":
            raise IllegalMove("only a running game can be paused", 409)
        c = self._load(game_id, fresh=True)
        if c.paused:
            raise IllegalMove("the game is paused already", 409)
        now = int(time.time() * 1000)
        paused = {"by": actor.id, "by_name": actor.username, "at": now, "reason": self._reason(reason)}
        clock = tc.pause(c.clock, now) if c.clock else None
        self.keeper.update_config(game_id, {"paused": paused, **({"clock": clock} if clock else {})})
        c.paused, c.clock = paused, clock
        self.keeper.notify(game_id, {"type": "admin", "what": "pause", "paused": public_pause(paused), "clock": tc.view(clock, now) if clock else None})
        return {"paused": public_pause(paused)}

    def admin_end(self, game_id: str, actor_id: str | None, reason: str) -> dict:
        """A tournament admin ends a running table without a result (a disqualification, a result the admin sets): the table is abandoned, nobody is rated, the
        tournament records what the admin decided (docs/tournament_revamp_plan.md section 10)."""
        s = self._admin_table(game_id, actor_id)
        if s["status"] not in ("waiting", "playing"):
            return {"status": s["status"]}
        why = f"ended by an admin: {self._reason(reason)}"
        self.keeper.set_status(game_id, "abandoned", end_reason=why, registry_event={"status": "cancelled", "n_actions": s["version"], "end_reason": why})
        with self._lock:
            self._cache.pop(game_id, None)
        self.wrap_up(game_id)
        return {"status": "abandoned"}

    def admin_resume(self, game_id: str, actor) -> dict:
        s = self._admin_table(game_id, actor.id)
        c = self._load(game_id, fresh=True)
        if not c.paused:
            raise IllegalMove("the game is not paused", 409)
        if c.paused.get("blocked_at") or s.get("engine_version") != self.engine_version:
            raise IllegalMove(f"move {c.paused.get('blocked_at')} is not legal under the rules now: take it back first", 409)
        now = int(time.time() * 1000)
        clock = tc.resume(c.clock, now, self._to_act(c.state)) if c.clock else None
        self.keeper.update_config(game_id, {"paused": None, **({"clock": clock} if clock else {})})
        c.paused, c.clock = None, clock
        self.keeper.notify(game_id, {"type": "admin", "what": "resume", "paused": None, "clock": tc.view(clock, now) if clock else None})
        return {"paused": None}

    def admin_clock_max(self, game_id: str, actor, seats: list) -> dict:
        s = self._admin_table(game_id, actor.id)
        if s["status"] != "playing":
            raise IllegalMove("only a running game has clocks to set", 409)
        try:
            seats = sorted({int(x) for x in seats})
        except (TypeError, ValueError):
            seats = []
        if not seats or any(x not in (0, 1) for x in seats):
            raise IllegalMove("choose seat 0, seat 1 or both", 422)
        c = self._load(game_id, fresh=True)
        if not c.clock:
            raise IllegalMove("this game has no clocks", 409)
        now = int(time.time() * 1000)
        clock = tc.set_max(c.clock, now, seats)
        self.keeper.update_config(game_id, {"clock": clock})
        c.clock = clock
        self.keeper.notify(game_id, {"type": "admin", "what": "clock", "paused": public_pause(c.paused), "clock": tc.view(clock, now)})
        return {"clock": tc.view(clock, now), "seats": seats}

    def admin_rewind(self, game_id: str, actor, to_version: int, reason: str) -> dict:
        """Force undo: the game goes back to how it was after move `to_version` (only while it is paused); the moves after it are deleted and every page reloads. The clocks
        keep their time (owner 2026-12-16; the admin can set them to the maximum). Played again from the seed under the rules running now, so it also ends a block."""
        s = self._admin_table(game_id, actor.id)
        if s["status"] != "playing":
            raise IllegalMove("only a running game can be taken back", 409)
        c = self._load(game_id, fresh=True)
        if not c.paused:
            raise IllegalMove("pause the game first", 409)
        try:
            k = int(to_version)
        except (TypeError, ValueError):
            raise IllegalMove("choose the move to go back to", 422)
        if not 0 <= k < s["version"]:
            raise IllegalMove(f"choose a move from 0 to {s['version'] - 1}", 422)
        reason = self._reason(reason)
        cfg, now = s["config"], int(time.time() * 1000)
        state, n, eff, bad = self._replay_from_start(game_id, cfg, upto=k)
        if bad is not None:
            raise IllegalMove(f"move {bad} is not legal under the rules now: go back to before it", 409)
        taken = s["version"] - k
        note = (f"An admin took back move {k + 1}" if taken == 1 else f"An admin took back moves {k + 1} to {s['version']}") + f": {reason}"
        views = projection.views(state, {role: note for role in projection.ROLES})
        clock = None
        if cfg.get("clock"):
            clock = tc.settle(cfg["clock"], now)
            clock["turn_key"] = self._turn_key(state)                      # (the turn the game is back in: its increment is not given a second time)
            for item in views.values():
                item["view"]["clock"] = tc.view(clock, now)
        paused = {**{k_: v for k_, v in c.paused.items() if k_ != "blocked_at"}, "note": note}
        patch = {"paused": paused, **({"clock": clock} if clock else {})}
        if s.get("engine_version") != self.engine_version:
            patch.update({**fingerprint(), "engine_version": self.engine_version,
                          "engine_moves": [*(cfg.get("engine_moves") or []), {"from": s.get("engine_version"), "to": self.engine_version, "at": now}]})
        self.keeper.update_config(game_id, patch)
        self.keeper.rewind(game_id, k, {"engine": state.to_dict(), "eff": eff}, views=views, engine_version=self.engine_version,
                           message={"type": "admin", "what": "rewind", "reload": True, "note": note})
        self._remember(game_id, Cached(k, state, c.hashes, c.status, c.names, eff, clock, paused))
        self._cast_logs.pop(game_id, None)
        return {"version": k, "taken": taken, "note": note}

    @staticmethod
    def _seat_of(c: Cached, token: str | None) -> int:
        h = token_hash(token or "")
        for seat, want in enumerate(c.hashes):
            if secrets.compare_digest(h, want):
                return seat
        raise Forbidden("unknown seat token", 403)


def public_pause(p: dict | None) -> dict | None:
    """What the pages see of a pause: who paused (the name), when, why, and the note of an undo; never the admin's account id."""
    if not p:
        return None
    return {"by_name": p.get("by_name"), "at": p.get("at"), "reason": p.get("reason"), "note": p.get("note"), "blocked": bool(p.get("blocked_at"))}


def datetime_now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


def new_request_id() -> str:
    return uuid.uuid4().hex


__all__ = ["LiveService", "IllegalMove", "NotStarted", "NotYourSeat", "EngineStopped", "token_hash", "new_request_id", "Any"]
