"""The map selection at the start of a new game (before the action card draft of a Marine Worlds game, before the deal).

`GameConfig.game_mode`:
- `original`: each player is dealt 2 maps of the pool (4 different maps) and independently picks the one to play;
- `random-mirrored` (default): both players play on the same map drawn at random from the pool, nothing to choose;
- `free-select`: both players pick any map of the pool (the same one is allowed);
- `ark960`: like `random-mirrored`, on the maps that `ark960.applicable` allows, and the placement bonuses are at random places (`engine/ark960.py`); with `GameConfig.ark_choose` each player picks their own map (like
  `free-select`, from the maps Ark960 can be played on) and each zoo gets the layout of its own map.
The pool is the maps 1-8 and, with `GameConfig.map_options` (`normalize`): `pack1` adds the maps 9 and 10, `pack2` the maps 11-14 and T1 (the Marine Worlds maps 10-14 only in a Marine Worlds game),
`alt` = "include" adds the alternative maps 1a-8a, "replace" plays 1a-8a in place of 1-8; the beginner maps 0 / A are never in it; `bdw` adds the four Board Design Workshop maps BDW1..BDW4 (a map pack like the others; the old separate flag `GameConfig.bdw_maps` of saved states is read as `bdw`); minus
`GameConfig.maps_to_exclude`. A game that is given its `maps` (a replay, a test) skips all this; `new_game` option `maps` (a tournament's map procedure, `begin_given`) skips the choice but keeps the rest (Ark960's layout).

`GameState.map_select` (JSON): `mode`, `pool`, `offers` (per seat what it chooses from), `chosen`, `stage` (pick | done). The players pick at the same
time with `choose_map {map}`.
"""
import copy

from ark_nova import data
from ark_nova.data.map_support import UNSUPPORTED_MAPS
from ark_nova.engine import ark960, custom_map
from ark_nova.engine.actions import Action
from ark_nova.engine.rng import Rng
from ark_nova.engine.state import Phase, Prompt

MODES = ("original", "random-mirrored", "free-select", "ark960", custom_map.MODE)
DEFAULT_MODE = "random-mirrored"
MARINE_WORLDS_MAPS = frozenset({"10", "11", "12", "13", "14"})
BASE_MAPS = tuple("12345678")
ALT_MAPS = tuple(f"{n}a" for n in BASE_MAPS)
PACK1_MAPS = ("9", "10")
PACK2_MAPS = ("11", "12", "13", "14", "T1")
ALT_CHOICES = ("off", "include", "replace")


def normalize(options, bdw_maps: bool = False) -> dict:
    """The map options of a game: {"pack1": bool, "pack2": bool, "bdw": bool, "alt": "off" | "include" | "replace"}. Anything else is left out; the default (nothing set) is {}.
    `bdw_maps` is the old separate flag of the BDW maps (requests and states made before the BDW maps became a map pack): it turns `bdw` on."""
    o = options if isinstance(options, dict) else {}
    out = {}
    if o.get("pack1"):
        out["pack1"] = True
    if o.get("pack2"):
        out["pack2"] = True
    if o.get("bdw") or bdw_maps:
        out["bdw"] = True
    if o.get("alt") in ("include", "replace"):
        out["alt"] = o["alt"]
    if o.get("draft"):                                    # (a game that is given its maps may be given one that is being prepared, data/draft_maps.json: only the server sets it, live/lobbies.py `ROOMS`; it adds no map to a pool)
        out["draft"] = True
    return out


def allowed_ids(options) -> list:
    """The map ids the options allow, in the order of the data: 1-8, the alternative maps (added or in their place), the packs, then the BDW maps."""
    o = normalize(options)
    have = {m["id"] for m in data.maps() if m.get("geometry")}
    want = set(ALT_MAPS if o.get("alt") == "replace" else BASE_MAPS)
    if o.get("alt") == "replace":
        want |= {n for n in BASE_MAPS if f"{n}a" not in have}              # (a map without an alternative stays)
    if o.get("alt") == "include":
        want |= set(ALT_MAPS)
    if o.get("pack1"):
        want |= set(PACK1_MAPS)
    if o.get("pack2"):
        want |= set(PACK2_MAPS)
    ids = [m["id"] for m in data.maps() if m.get("geometry") and m["id"] in want]
    return ids + [m["id"] for m in data.bdw_maps()] if o.get("bdw") else ids
DEAL = 2


class MapSelectError(Exception):
    pass


def pool(config) -> list:
    """The maps of a new game, in the order of the data (the variants 'a' follow the numbers)."""
    excluded = {str(m) for m in (config.maps_to_exclude or [])}
    options = normalize(getattr(config, "map_options", None), getattr(config, "bdw_maps", False))
    ids = [m for m in allowed_ids(options) if m not in UNSUPPORTED_MAPS and m not in excluded and (config.marine_worlds or m not in MARINE_WORLDS_MAPS)]
    return [m for m in ids if ark960.applicable(m)] if getattr(config, "game_mode", None) == ark960.MODE else ids


def begin(state) -> None:
    """Deal the maps (or draw the shared one); the game then waits for the picks, or goes on at once when nothing is left to choose."""
    cfg = state.config
    mode = cfg.game_mode or DEFAULT_MODE
    if mode not in MODES:
        raise ValueError(f"game_mode must be one of {list(MODES)}")
    if mode == custom_map.MODE:                                  # a map made in the map editor, the same one for both players: nothing to choose
        if not cfg.custom_map:
            raise ValueError("the game mode custom-map needs a map")
        mid = custom_map.register(cfg.custom_map)
        state.map_select = {"mode": mode, "pool": [mid], "offers": [[mid], [mid]], "chosen": [mid, mid], "stage": "done"}
        _finish(state)
        return
    maps = pool(cfg)
    need = 2 * DEAL if mode == "original" else 1
    if len(maps) < need:
        raise ValueError(f"the map pool has {len(maps)} maps, the game mode {mode!r} needs {need}")
    rng = Rng(state.rng)
    if mode == "random-mirrored" or (mode == ark960.MODE and not cfg.ark_choose):
        drawn = list(maps)
        rng.shuffle(drawn)
        state.rng = rng.state
        state.map_select = {"mode": mode, "pool": maps, "offers": [[drawn[0]], [drawn[0]]], "chosen": [drawn[0], drawn[0]], "stage": "done"}
        _finish(state)
        return
    if mode == "original":
        drawn = list(maps)
        rng.shuffle(drawn)
        offers = [drawn[:DEAL], drawn[DEAL:2 * DEAL]]
    else:
        offers = [list(maps), list(maps)]
    state.rng = rng.state
    state.map_select = {"mode": mode, "pool": maps, "offers": offers, "chosen": [None, None], "stage": "pick"}
    state.phase = Phase.SETUP
    state.prompt = Prompt(kind="map_select", player=0, args={})


def check_given(config, maps, played_before: bool = False) -> list:
    """The two maps a tournament series chose for a game (`new_game` option `maps`, one per seat): known, supported, Marine Worlds maps only in a Marine Worlds game, and in
    Ark960 the same map for both that the mode can be played on. `played_before`: the maps of an old game of BGA (engine/opening.py), which had maps 10 and 13 in base games too. A custom map is not given this way (the game mode `custom-map` has its own record)."""
    if not isinstance(maps, (list, tuple)) or len(maps) != 2:
        raise ValueError("maps: give one map per seat")
    out = [str(m) for m in maps]
    mode = getattr(config, "game_mode", None) or DEFAULT_MODE
    if mode == custom_map.MODE:
        raise ValueError("the game mode custom-map takes its map from the record, not from maps")
    for m in out:
        try:
            rec = data.map_by_id(m)
        except KeyError:
            raise ValueError(f"unknown map {m!r}") from None
        if m in UNSUPPORTED_MAPS or (data.is_draft_map(m) and not normalize(config.map_options).get("draft")) or not rec.get("geometry") or m.endswith("-legacy") or m.startswith("custom-"):
            raise ValueError(f"the map {m!r} cannot be played")
        if m in MARINE_WORLDS_MAPS and not config.marine_worlds and not played_before:
            raise ValueError(f"the map {m!r} needs Marine Worlds")
    if mode == ark960.MODE and (out[0] != out[1] or not ark960.applicable(out[0])):
        raise ValueError("Ark960 needs the same map for both players, one the mode can be played on")
    return out


def begin_given(state, maps) -> None:
    """The game starts on maps chosen before the table (a tournament's map procedure): the selection is done at once, as in random-mirrored (Ark960 gets its layout)."""
    chosen = check_given(state.config, maps)
    state.map_select = {"mode": state.config.game_mode or DEFAULT_MODE, "pool": sorted(set(chosen)), "offers": [[chosen[0]], [chosen[1]]], "chosen": chosen, "stage": "done", "given": True}
    _finish(state)


def legal(state) -> list:
    d = state.map_select
    if d is None or d["stage"] == "done":
        return []
    return [Action(seat, "choose_map", {"map": m}) for seat in (0, 1) if d["chosen"][seat] is None for m in d["offers"][seat]]


def apply(state, action: Action) -> None:
    d = state.map_select
    if d is None or d["stage"] == "done":
        raise MapSelectError("no map selection is going on")
    seat = action.player
    if d["chosen"][seat] is not None:
        raise MapSelectError("this player has already chosen a map")
    m = str(action.args.get("map"))
    if m not in d["offers"][seat]:
        raise MapSelectError("pick one of the maps on offer")
    d["chosen"][seat] = m
    if all(c is not None for c in d["chosen"]):
        d["stage"] = "done"
        _finish(state)


def _finish(state) -> None:
    from ark_nova.engine import game
    chosen = list(state.map_select["chosen"])
    game.assign_maps(state, chosen)
    if state.config.game_mode == ark960.MODE:                  # the layout of the player's own map (the same layout for both players when the map is the same: it comes from the map and the seed only)
        for p, m in zip(state.players, chosen):
            p.bonus_layout = ark960.layout_for(m, state.seed.tail_seed)
            p.ark960 = ark960.extras_for(m, state.seed.tail_seed)                   # (the drawn upgrades / points of the zoo map, the quarters of map 13)
    game.continue_setup(state)
