"""Ark960, the first custom game mode: the placement bonuses of the map are at random places.

Both players play on the same map (like `random-mirrored`) with the same layout: the bonuses of the map are moved to other hexes, their number and kinds stay, and the
rock / water zones, the upgrade flags and everything else printed on the map stay where they are. The rules of a layout are in `data/ark960.json` (edit the numbers there; the
file is part of the rules fingerprint of `engine/version.py`):

- `min_distinct_x` / `min_distinct_y`: how many of the 9 columns (x 0..8) and of the 13 rows (y 0..12) hold a bonus at least;
- `max_adjacent_pairs`: pairs of bonuses on neighbouring hexes; `max_one_hex_apart_pairs`: pairs with one hex between them (`one_hex_apart`: "straight" = the hex between
  them is on the line through both, "any" = every pair at hex distance 2); `null` = no limit, which is how it is now: put a number there to bring the rule back;
- `min_border` / `max_border`: bonuses on the border of the board (a hex with a neighbour off the board);
- `min_next_to_rock_share` / `min_next_to_water_share`: the share of the bonuses that touch a rock / water hex;
- `allowed_terrain`, `forbidden_special_kinds`: where a bonus may be put (the printed bonuses of the standard maps are on plain hexes only, none on a flag or a feature);
- `search_steps`, `search_restarts`: the effort of the search; `excluded_maps`: maps that never get this mode; `study_seconds`, `time_control`: the format of the game;
- `map_overrides`: `{map id: {layout key: number}}`, rules of one map that differ from the ones above (map 2a has 7 bonuses, so it asks for 7 rows instead of 8);
- `rules_to_come`: `{map id: text}`, the maps whose own rules are not written yet (none now). They are all drawn with the common rules;
- `map_special`: `{map id: {...}}`, bonuses that follow rules of their own. `h`: the H hexes of the Hollywood maps (8 / 8a: `hollywood_h` entries of the layout, not placement bonuses of the board:
  they pay nothing, covering one reveals cards) are at least `min_distance` hexes from each other and may lie next to any other bonus; the rules above count the other bonuses only.
  `fixed` (3 / 3a): the placement bonuses of these types (`types`) keep their printed hexes; `apart` (7 / 7a): the bonuses of this `type` (the kiosks) are at least `min_distance` from each other; neither
  counts for the adjacent-pairs rule (the other rules count them). `quarters` (13): the groups `groups` (bonus types: the 3 X-tokens, the 2 appeal, the 2 money, the 2 marks) each fill one quarter (a different one each), the `free` types
  (clever, card draw) lie anywhere but in the quarter of the first group. `must_hold` (map 11): at least `min` of the hexes `cells` hold a placement bonus (any). `far` (2 / 2a, 4 / 4a, 6 / 6a): the bonus of this `type` (partner zoo, x2, university) is at least `min_distance` hexes from every hex of the kind `from` (harbor, institute) or, with `around`, from every hex next to it (the gate); it counts for every other rule. `association`: the draw of the zoo map's upgrades and conservation points (`draw_extras`). `bonus_areas` (map 12): the bonus `bonus` (the binder, `conceal`) lies in the areas of one of the `options` (a list of area pairs), one in each area, on a hex of the area's list that may hold a bonus.

A layout is stored as a list of placement bonus entries (the format of `placement_bonuses` in the map geometry) in `PlayerState.bonus_layout`; `board.board_of(player)`
reads it. The search uses `Rng` only and integers, so a layout is reproducible from the seed on any platform.
"""
import copy
import json
import math
from functools import lru_cache
from pathlib import Path

from ark_nova import data
from ark_nova.data.map_support import UNSUPPORTED_MAPS
from ark_nova.engine.actions import Action
from ark_nova.engine.board import board, hex_distance, neighbours
from ark_nova.engine.rng import Rng
from ark_nova.engine.state import Phase, Prompt

MODE = "ark960"
H_KIND = "hollywood_h"                                  # the bonus type of an H entry of a layout (maps 8 / 8a)
H_MAX_TRIES = 400
CONFIG_PATH = Path(__file__).resolve().parents[1] / "data" / "ark960.json"
SEED_OFFSET = 360360                                    # the layout has a stream of its own, so the decks keep their order
STRAIGHT_GAPS = ((0, 4), (2, 2))                        # (|dx|, |dy|) of two hexes with exactly one hex between them on a straight line
ASSIGN_TRIES = 200                                        # deals of the bonuses onto a found set of hexes before the search starts again (same types never side by side)
WORSE_ODDS = 12                                         # the search takes a move that is one worse in 1 of this many tries
_NUMBERS = ("min_distinct_x", "min_distinct_y", "max_adjacent_pairs", "min_border", "max_border", "search_steps", "search_restarts")


class Ark960Error(ValueError):
    pass


@lru_cache(maxsize=None)
def config() -> dict:
    """`data/ark960.json`, checked."""
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    check_config(cfg)
    return cfg


def check_config(cfg: dict) -> None:
    check_rules(cfg.get("layout") or {})
    for map_id, over in (cfg.get("map_overrides") or {}).items():
        if not isinstance(over, dict) or not over or not set(over) <= set(cfg["layout"]):
            raise Ark960Error(f"ark960.json: map_overrides[{map_id!r}] must name rules of `layout`")
        check_rules({**cfg["layout"], **over})
    if not isinstance(cfg.get("excluded_maps"), list) or not isinstance(cfg.get("study_seconds"), int) or cfg["study_seconds"] < 0:
        raise Ark960Error("ark960.json: excluded_maps must be a list and study_seconds a number of seconds")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in (cfg.get("rules_to_come") or {}).items()):
        raise Ark960Error("ark960.json: rules_to_come maps a map id to a text")
    for map_id, sp in (cfg.get("map_special") or {}).items():
        h, areas = sp.get("h"), sp.get("bonus_areas")
        if not set(sp) <= {"h", "bonus_areas", "fixed", "apart", "quarters", "keep_clear", "must_hold", "far"} or not sp:
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}] may have `h`, `bonus_areas`, `fixed`, `apart`, `quarters`, `keep_clear`, `must_hold` and `far`")
        mh = sp.get("must_hold")
        if mh is not None and not (isinstance(mh.get("cells"), list) and mh["cells"] and all(isinstance(c, list) and len(c) == 2 for c in mh["cells"])
                                   and isinstance(mh.get("min"), int) and 1 <= mh["min"] <= len(mh["cells"])):
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}].must_hold needs a list of `cells` ([x, y]) and a `min` (how many of them hold a bonus, at least)")
        fr = sp.get("far")
        if fr is not None and not (isinstance(fr.get("type"), str) and isinstance(fr.get("from"), str) and isinstance(fr.get("min_distance"), int) and fr["min_distance"] >= 1
                                   and isinstance(fr.get("around", False), bool)):
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}].far needs a `type`, a `from` (kind of special hex), a `min_distance` and optionally `around` (true: the hexes next to it)")
        kc = sp.get("keep_clear")
        if kc is not None and not (isinstance(kc.get("kinds"), list) and kc["kinds"]):
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}].keep_clear needs a list of `kinds` (special hexes whose neighbours hold no bonus)")
        fixed, apart, quarters = sp.get("fixed"), sp.get("apart"), sp.get("quarters")
        if fixed is not None and not (isinstance(fixed.get("types"), list) and fixed["types"]):
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}].fixed needs a list of `types`")
        if apart is not None and not (isinstance(apart.get("type"), str) and isinstance(apart.get("min_distance"), int) and apart["min_distance"] >= 1):
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}].apart needs a `type` and a `min_distance` of 1 or more")
        if quarters is not None and not (isinstance(quarters.get("groups"), list) and len(quarters["groups"]) == 4 and isinstance(quarters.get("free"), list)):
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}].quarters needs 4 `groups` and a list of `free` types")
        if h is not None and (not isinstance(h.get("min_distance"), int) or h["min_distance"] < 1):
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}].h.min_distance must be a whole number of 1 or more")
        if areas is not None and not (isinstance(areas.get("bonus"), str) and isinstance(areas.get("areas"), dict) and isinstance(areas.get("options"), list)
                                      and all(isinstance(o, list) and len(o) == 2 and set(o) <= set(areas["areas"]) for o in areas["options"]) and areas["options"]):
            raise Ark960Error(f"ark960.json: map_special[{map_id!r}].bonus_areas needs `bonus`, `areas` ({{name: [[x, y], ...]}}) and `options` (pairs of area names)")
    a = cfg.get("association") or {}
    if not isinstance(a.get("split_one_in"), int) or a["split_one_in"] < 1 or not all(isinstance(t, list) and len(t) == 3 and sum(t) == 3 for t in a.get("triples") or [()]) \
            or not all(isinstance(t, list) and len(t) == 2 and sum(t) == 2 for t in a.get("map11_pairs") or [()]):
        raise Ark960Error("ark960.json: association needs split_one_in, `triples` (3 numbers that add up to 3) and `map11_pairs` (2 numbers that add up to 2)")
    tc = cfg.get("time_control") or {}
    if not isinstance(tc.get("start"), int) or not isinstance(tc.get("increment"), int):
        raise Ark960Error("ark960.json: time_control needs start and increment, in seconds")


def check_rules(lay: dict) -> None:
    gap = lay.get("max_one_hex_apart_pairs")
    if gap is not None and (not isinstance(gap, int) or isinstance(gap, bool) or gap < 0):
        raise Ark960Error("ark960.json: layout.max_one_hex_apart_pairs must be a whole number of 0 or more, or null for no limit")
    for k in _NUMBERS:
        if not isinstance(lay.get(k), int) or lay[k] < 0:
            raise Ark960Error(f"ark960.json: layout.{k} must be a whole number of 0 or more")
    for k in ("min_next_to_rock_share", "min_next_to_water_share"):
        if not isinstance(lay.get(k), (int, float)) or not 0 <= lay[k] <= 1:
            raise Ark960Error(f"ark960.json: layout.{k} must be a number from 0 to 1")
    if lay["min_border"] > lay["max_border"]:
        raise Ark960Error("ark960.json: layout.min_border is above layout.max_border")
    if lay.get("one_hex_apart") not in ("straight", "any"):
        raise Ark960Error('ark960.json: layout.one_hex_apart must be "straight" or "any"')
    if not lay.get("allowed_terrain") or not set(lay["allowed_terrain"]) <= {"plain", "rock", "water"}:
        raise Ark960Error("ark960.json: layout.allowed_terrain must list plain, rock and / or water")


def rules(map_id: str, cfg: dict | None = None) -> dict:
    """The layout rules of one map: `layout`, with the `map_overrides` of the map on top."""
    cfg = cfg or config()
    return {**cfg["layout"], **(cfg.get("map_overrides") or {}).get(str(map_id), {})}


def special(map_id: str, cfg: dict | None = None) -> dict:
    """The special rules of one map (`map_special`): `h`, `bonus_areas`, `fixed`, `apart`, `quarters`, `keep_clear`."""
    return ((cfg or config()).get("map_special") or {}).get(str(map_id), {})


def exempt_split(map_id: str, entries: list, cfg: dict | None = None):
    """`(fixed, apart, min_distance)`: the entries whose hexes are not part of the adjacent-pairs rule: the ones that stay where the map prints them (`fixed`, maps 3 / 3a) and the ones with a
    distance rule of their own (`apart`, maps 7 / 7a; `min_distance`). The other rules count them like any bonus. Lists of the same dict objects as `entries`."""
    sp = special(map_id, cfg)
    ft = set((sp.get("fixed") or {}).get("types", []))
    ap = sp.get("apart") or {}
    fixed = [e for e in entries if e["bonus"]["type"] in ft]
    apart = [e for e in entries if ap and e["bonus"]["type"] == ap["type"] and e["bonus"]["type"] not in ft]
    return fixed, apart, int(ap.get("min_distance", 1))


def apart_keeps_neighbour_rule(map_id: str, cfg: dict | None = None) -> bool:
    """Whether the bonuses kept apart still count for the adjacent-pairs rule (map 10's rescue bonuses do; the kiosks of 7 / 7a do not)."""
    return bool((special(map_id, cfg).get("apart") or {}).get("neighbour_rule"))


def far_rule(map_id: str, cfg: dict | None = None):
    """`(type, points, min_distance)` of the map's `far` rule (maps 2 / 2a, 4 / 4a, 6 / 6a: a bonus of this `type` is at least `min_distance` hexes from every one of the `points`: the special hex of the
    kind `from` (the harbor, the institute), or with `around` the board hexes next to it (the gate)), or None."""
    r = special(map_id, cfg).get("far")
    if not r:
        return None
    bd = board(map_id)
    pts = []
    for sh in data.map_by_id(map_id)["geometry"]["special_hexes"]:
        if sh["kind"] == r["from"]:
            pts += [c for c in neighbours((sh["x"], sh["y"])) if c in bd.cells] if r.get("around") else [(sh["x"], sh["y"])]
    return r["type"], pts, r["min_distance"]


def far_ok(rule, cell) -> bool:
    return all(hex_distance(cell, p) >= rule[2] for p in rule[1])


def same_type_neighbours(entries: list, fixed_ids: set = frozenset()) -> list:
    """The pairs of neighbouring bonuses of the same type (owner 2026-12-19: never allowed); a pair of two fixed bonuses (map 3's printed money) does not count. H hexes are not bonuses."""
    es = [e for e in entries if not is_h(e)]
    return [(a, b) for i, a in enumerate(es) for b in es[i + 1:] if a["bonus"]["type"] == b["bonus"]["type"] and hex_distance((a["x"], a["y"]), (b["x"], b["y"])) == 1
            and not (id(a) in fixed_ids and id(b) in fixed_ids)]


def study_seconds(cfg: dict | None = None) -> int:
    return (cfg or config())["study_seconds"]


def time_control(cfg: dict | None = None) -> dict:
    return dict((cfg or config())["time_control"])


# ---- where a bonus may be and what makes a layout valid ---------------------------------------------------------------------------------------

def is_h(entry: dict) -> bool:
    return entry["bonus"]["type"] == H_KIND


def base_h(map_id: str) -> list:
    """The H hexes the map prints (maps 8 / 8a) as layout entries."""
    return [{"x": s["x"], "y": s["y"], "bonus": {"type": H_KIND, "value": 1}, "note": "H"}
            for s in data.map_by_id(map_id)["geometry"]["special_hexes"] if s["kind"] == H_KIND]


def base_entries(map_id: str, with_h: bool = False) -> list:
    """The placement bonuses as the map prints them (copies); `with_h`: the H hexes of the map too."""
    return copy.deepcopy(data.map_by_id(map_id)["geometry"]["placement_bonuses"]) + (base_h(map_id) if with_h else [])


def candidates(map_id: str, cfg: dict | None = None) -> list:
    """The hexes that may hold a bonus: the allowed terrain, not a hex with a feature of the map (flag, tower, gate ...), not blocked."""
    lay = rules(map_id, cfg)
    bd = board(map_id)
    hexes = data.map_by_id(map_id)["geometry"]["special_hexes"]
    clear = set((special(map_id, cfg).get("keep_clear") or {}).get("kinds", []))              # (maps 1 / 1a: no bonus on the hexes next to the observation tower)
    banned = {(s["x"], s["y"]) for s in hexes if s["kind"] in lay["forbidden_special_kinds"] and not s.get("off_board")}
    banned |= {c for s in hexes if s["kind"] in clear for c in neighbours((s["x"], s["y"]))}
    return sorted(c for c in bd.cells if bd.terrain[c] in lay["allowed_terrain"] and c not in banned and c not in bd.blocked)


def applicable(map_id: str, cfg: dict | None = None) -> bool:
    """Whether the mode can be played on the map: it has a geometry, it is not excluded, and its bonuses can meet its rules at all (enough bonuses for the columns and rows asked, enough
    hexes to put them on)."""
    cfg = cfg or config()
    if str(map_id) in {str(m) for m in cfg["excluded_maps"]} or str(map_id) in UNSUPPORTED_MAPS:
        return False
    try:
        geo = data.map_by_id(map_id)["geometry"]
    except KeyError:
        return False
    if not geo:
        return False
    n = len(geo["placement_bonuses"])
    lay = rules(map_id, cfg)
    return n >= max(lay["min_distinct_x"], lay["min_distinct_y"], lay["min_border"]) and n <= len(candidates(map_id, cfg))


def _share(share: float, n: int) -> int:
    return math.ceil(round(share * n, 9))


def measure(map_id: str, cells: list, cfg: dict | None = None, reg: list | None = None, skip: tuple = ()) -> dict:
    """The numbers the rules are about, for the hexes of the bonuses. `reg`: the indexes of `cells` that count for the adjacent-pairs rules (None = all)."""
    lay = rules(map_id, cfg)
    bd = board(map_id)
    cells = [tuple(c) for c in cells]
    adjacent = apart = 0
    rc = cells if reg is None else [cells[i] for i in reg]
    for i, a in enumerate(rc):
        for b in rc[i + 1:]:
            d = hex_distance(a, b)
            if d == 1:
                adjacent += 1
            elif d == 2 and (lay["one_hex_apart"] == "any" or (abs(a[0] - b[0]), abs(a[1] - b[1])) in STRAIGHT_GAPS):
                apart += 1
    touching = lambda kind: sum(1 for i, c in enumerate(cells) if i not in skip and any(bd.terrain.get(k) == kind for k in neighbours(c)))
    return {"bonuses": len(cells), "shared": len(cells) - len(skip), "x": len({c[0] for c in cells}), "y": len({c[1] for c in cells}), "adjacent_pairs": adjacent, "one_hex_apart_pairs": apart,
            "border": sum(1 for c in cells if c in bd.border), "next_to_rock": touching("rock"), "next_to_water": touching("water")}


def shortfalls(map_id: str, cells: list, cfg: dict | None = None, reg: list | None = None, skip: tuple = ()) -> dict:
    """How far each rule is broken (nothing in the result = a valid layout), by name."""
    cfg = cfg or config()
    lay = rules(map_id, cfg)
    m = measure(map_id, cells, cfg, reg, skip)
    n = m["shared"]                                           # (the share rules of rock and water count the bonuses that are not fixed)
    out = {"distinct x": lay["min_distinct_x"] - m["x"], "distinct y": lay["min_distinct_y"] - m["y"],
           "adjacent pairs": m["adjacent_pairs"] - lay["max_adjacent_pairs"],
           "one-hex-apart pairs": 0 if lay["max_one_hex_apart_pairs"] is None else m["one_hex_apart_pairs"] - lay["max_one_hex_apart_pairs"],
           "too few on the border": lay["min_border"] - m["border"], "too many on the border": m["border"] - lay["max_border"],
           "next to rock": _share(lay["min_next_to_rock_share"], n) - m["next_to_rock"], "next to water": _share(lay["min_next_to_water_share"], n) - m["next_to_water"]}
    return {k: v for k, v in out.items() if v > 0}


def _area_cells(map_id: str, cfg: dict | None = None) -> dict:
    """map 12: `{area name: [hexes of the area that may hold a bonus]}`."""
    areas = special(map_id, cfg).get("bonus_areas")
    if not areas:
        return {}
    ok = set(candidates(map_id, cfg))
    return {name: [tuple(c) for c in cells if tuple(c) in ok] for name, cells in areas["areas"].items()}


def _quarter_of(map_id: str) -> dict:
    from ark_nova.engine import map_rules
    return {c: q for q, cells in map_rules.quarters(map_id).items() for c in cells}


def check_layout(map_id: str, entries: list, cfg: dict | None = None) -> list:
    """What is wrong with a layout (a list of texts; empty = valid): the bonuses must be the map's own (same number, same kinds, the H hexes of maps 8 / 8a among them), on hexes that
    may hold one, one to a hex, and the rules of the mode must hold (the H hexes, the binder, the fixed money bonuses of 3 / 3a, the kiosks of 7 / 7a and the quarters of 13 have rules of their own)."""
    cfg = cfg or config()
    problems = []
    key = lambda e: json.dumps({"bonus": e["bonus"], "note": e.get("note")}, sort_keys=True)
    if sorted(key(e) for e in entries) != sorted(key(e) for e in base_entries(map_id, with_h=True)):
        problems.append("the bonuses are not the map's own")
    cells = [(e["x"], e["y"]) for e in entries]
    if len(set(cells)) != len(cells):
        problems.append("two bonuses on one hex")
    fixed_e, apart_e, apart_min = exempt_split(map_id, entries, cfg)
    fixed_ids = {id(e) for e in fixed_e}
    base_fixed = sorted((e["x"], e["y"]) for e in exempt_split(map_id, base_entries(map_id), cfg)[0])
    if base_fixed and sorted((e["x"], e["y"]) for e in fixed_e) != base_fixed:
        problems.append("the fixed bonuses are not where the map prints them")
    allowed = set(candidates(map_id, cfg))
    problems += [f"a bonus on ({x}, {y}), which may not hold one" for e in entries if id(e) not in fixed_ids for x, y in [(e["x"], e["y"])] if (x, y) not in allowed]
    exempt_ids = fixed_ids | (set() if apart_keeps_neighbour_rule(map_id, cfg) else {id(e) for e in apart_e})
    problems += [f"two {a['bonus']['type']} bonuses side by side at ({a['x']}, {a['y']}) and ({b['x']}, {b['y']})" for a, b in same_type_neighbours(entries, fixed_ids)]
    regular = [(e["x"], e["y"]) for e in entries if not is_h(e) and id(e) not in exempt_ids]
    others = [(e["x"], e["y"]) for e in entries if not is_h(e) and id(e) in exempt_ids]
    problems += [f"{name}: {v} too many / few" for name, v in shortfalls(map_id, regular + others, cfg, list(range(len(regular))), tuple(len(regular) + k for k, e in enumerate(x for x in entries if not is_h(x) and id(x) in exempt_ids) if id(e) in fixed_ids)).items()]
    ac = [(e["x"], e["y"]) for e in apart_e]
    problems += [f"the {apart_e[0]['bonus']['type']} bonuses {a} and {b} are closer than {apart_min}" for k, a in enumerate(ac) for b in ac[k + 1:] if hex_distance(a, b) < apart_min]
    fr = far_rule(map_id, cfg)
    if fr:
        problems += [f"the {fr[0]} bonus at ({e['x']}, {e['y']}) is closer than {fr[2]} to {p}" for e in entries if e["bonus"]["type"] == fr[0] for p in fr[1] if hex_distance((e["x"], e["y"]), p) < fr[2]]
    mh = must_hold(map_id, cfg)
    if mh:
        held = sum(1 for e in entries if not is_h(e) and (e["x"], e["y"]) in mh[0])
        if held < mh[1]:
            problems.append(f"only {held} of the hexes {sorted(mh[0])} hold a bonus, {mh[1]} needed")
    h = [(e["x"], e["y"]) for e in entries if is_h(e)]
    rule = special(map_id, cfg).get("h")
    if rule:
        problems += [f"the H hexes {a} and {b} are closer than {rule['min_distance']}" for k, a in enumerate(h) for b in h[k + 1:] if hex_distance(a, b) < rule["min_distance"]]
    areas = special(map_id, cfg).get("bonus_areas")
    if areas:
        where = _area_cells(map_id, cfg)
        found = sorted(next((n for n, cs in where.items() if (e["x"], e["y"]) in cs), "?") for e in entries if e["bonus"]["type"] == areas["bonus"])
        if not any(found == sorted(o) for o in areas["options"]):
            problems.append(f"the {areas['bonus']} bonuses are in the areas {found}, which is not one of the allowed pairs")
    qr = special(map_id, cfg).get("quarters")
    if qr:
        qo = _quarter_of(map_id)
        used: dict = {}
        for t in qr["groups"]:
            qs = {qo.get((e["x"], e["y"]), "?") for e in entries if e["bonus"]["type"] == t}
            if len(qs) != 1 or "?" in qs:
                problems.append(f"the {t} bonuses are not all in one quarter")
            elif next(iter(qs)) in used:
                problems.append(f"the {t} bonuses share a quarter with the {used[next(iter(qs))]} bonuses")
            else:
                used[next(iter(qs))] = t
        xq = next((q for q, t in used.items() if t == qr["groups"][0]), None)
        problems += [f"a {e['bonus']['type']} bonus in the quarter of the {qr['groups'][0]} bonuses" for e in entries if e["bonus"]["type"] in qr["free"] and qo.get((e["x"], e["y"])) == xq]
    return problems


# ---- the search -----------------------------------------------------------------------------------------------------------------------------

def must_hold(map_id: str, cfg: dict | None = None):
    """`(cells, min)` of the map's `must_hold` rule (map 11: at least one of three hexes holds a placement bonus), or None."""
    r = special(map_id, cfg).get("must_hold")
    return ({tuple(c) for c in r["cells"]}, r["min"]) if r else None


def _cost(map_id: str, n: int, cfg: dict, reg: list | None = None, apart_idx: list = (), apart_min: int = 2, skip: tuple = (), far_idx: list = ()):
    """The cost function of a search over `cells`: `reg` = the indexes that count for the adjacent-pairs rules (None = all), `apart_idx` = the indexes that must be `apart_min` from each other."""
    lay = rules(map_id, cfg)
    bd = board(map_id)
    near = {kind: {c for c in bd.cells if any(bd.terrain.get(k) == kind for k in neighbours(c))} for kind in ("rock", "water")}
    need = {"rock": _share(lay["min_next_to_rock_share"], n - len(skip)), "water": _share(lay["min_next_to_water_share"], n - len(skip))}
    straight = lay["one_hex_apart"] == "straight"
    mh = must_hold(map_id, cfg)
    fr = far_rule(map_id, cfg)

    def cost(cells: list) -> int:
        adjacent = apart = 0
        rc = cells if reg is None else [cells[i] for i in reg]
        for i, a in enumerate(rc):
            for b in rc[i + 1:]:
                d = hex_distance(a, b)
                if d == 1:
                    adjacent += 1
                elif d == 2 and (not straight or (abs(a[0] - b[0]), abs(a[1] - b[1])) in STRAIGHT_GAPS):
                    apart += 1
        border = sum(1 for c in cells if c in bd.border)
        return (max(0, lay["min_distinct_x"] - len({c[0] for c in cells})) + max(0, lay["min_distinct_y"] - len({c[1] for c in cells}))
                + max(0, adjacent - lay["max_adjacent_pairs"]) + (0 if lay["max_one_hex_apart_pairs"] is None else max(0, apart - lay["max_one_hex_apart_pairs"]))
                + max(0, lay["min_border"] - border) + max(0, border - lay["max_border"])
                + max(0, need["rock"] - sum(1 for i, c in enumerate(cells) if i not in skip and c in near["rock"])) + max(0, need["water"] - sum(1 for i, c in enumerate(cells) if i not in skip and c in near["water"]))
                + sum(1 for k, i in enumerate(apart_idx) for j in apart_idx[k + 1:] if hex_distance(cells[i], cells[j]) < apart_min)
                + (max(0, mh[1] - sum(1 for c in cells if tuple(c) in mh[0])) if mh else 0)
                + sum(1 for i in far_idx if not far_ok(fr, cells[i])))
    return cost


def _draw_h(map_id: str, rng: Rng, taken: set, cand: list, cfg: dict) -> list:
    """The cells of the H hexes: on free hexes that may hold a bonus, at least `min_distance` from each other (any distance to the other bonuses)."""
    count = len(base_h(map_id))
    rule = special(map_id, cfg).get("h")
    if not count:
        return []
    far = rule["min_distance"] if rule else 1
    free = [c for c in cand if c not in taken]
    for _ in range(H_MAX_TRIES):
        rng.shuffle(free)
        chosen: list = []
        for c in free:
            if all(hex_distance(c, o) >= far for o in chosen):
                chosen.append(c)
                if len(chosen) == count:
                    return chosen
    raise Ark960Error(f"no places found for the H hexes of map {map_id}")


def generate(map_id: str, rng: Rng, cfg: dict | None = None) -> list:
    """A layout of the map's own bonuses that meets the rules, from `rng` (its state moves on). Raises Ark960Error when the search finds none: the rules are too tight
    for the map (see `scripts/check_ark960.py`). The H hexes of maps 8 / 8a come last, drawn on the hexes the bonuses left; the binder of map 12 lies in two areas first; the money bonuses of
    maps 3 / 3a stay where they are; the kiosks of maps 7 / 7a are drawn with the others but kept `min_distance` apart; map 13 draws its quarters first (`_generate_quarters`)."""
    cfg = cfg or config()
    if not applicable(map_id, cfg):
        raise Ark960Error(f"the mode cannot be played on map {map_id}")
    if special(map_id, cfg).get("quarters"):
        return _generate_quarters(map_id, rng, cfg)
    lay = rules(map_id, cfg)
    areas = special(map_id, cfg).get("bonus_areas")
    entries = base_entries(map_id)
    n = len(entries)
    cand = candidates(map_id, cfg)
    fixed_e, apart_e, apart_min = exempt_split(map_id, entries, cfg)
    fr = far_rule(map_id, cfg)
    far_e = [e for e in entries if fr and e["bonus"]["type"] == fr[0] and e not in fixed_e and e not in apart_e]                # (the bonus kept far from a feature of the map: it counts for every other rule)
    exempt_ids = {id(e) for e in fixed_e + apart_e}
    pinned = [e for e in entries if areas and e["bonus"]["type"] == areas["bonus"]]                # (the binders: their hexes are drawn from the areas and stay)
    pinned_ids = {id(e) for e in pinned}
    far_ids = {id(e) for e in far_e}
    loose = [e for e in entries if id(e) not in exempt_ids and id(e) not in pinned_ids and id(e) not in far_ids]
    fx_cells = [(e["x"], e["y"]) for e in fixed_e]
    where = _area_cells(map_id, cfg) if areas else {}
    for _ in range(lay["search_restarts"]):
        fixed: list = []
        if areas:
            pair = areas["options"][rng.randbelow(len(areas["options"]))]
            if len(pair) != len(pinned) or any(not where[a] for a in pair):
                raise Ark960Error(f"map {map_id}: the binder areas do not fit the map")
            fixed = [where[a][rng.randbelow(len(where[a]))] for a in pair]
        pre = fixed + fx_cells                                                         # (hexes that stay: the binders, the fixed bonuses)
        kreg, kap, kfar = len(loose), len(apart_e), len(far_e)
        k = kreg + kap + kfar
        base = len(pre)
        reg = list(range(len(fixed))) + list(range(base, base + (kreg + kap if apart_keeps_neighbour_rule(map_id, cfg) else kreg))) + list(range(base + kreg + kap, base + k))          # (the fixed bonuses, and the apart ones of 7 / 7a, are not part of the adjacent-pairs rules)
        cost = _cost(map_id, n, cfg, reg, list(range(len(pre) + kreg, len(pre) + kreg + kap)), apart_min, tuple(range(len(fixed), len(pre))), list(range(base + kreg + kap, base + k)))
        pool = [c for c in cand if c not in pre]
        rng.shuffle(pool)
        cells, free = pool[:k], pool[k:]
        c = cost(pre + cells)
        for _ in range(lay["search_steps"]):
            if c == 0:
                break
            i, j = rng.randbelow(k), rng.randbelow(len(free))
            old = cells[i]
            cells[i] = free[j]
            nc = cost(pre + cells)
            if nc <= c or (nc == c + 1 and rng.randbelow(WORSE_ODDS) == 0):
                free[j], c = old, nc
            else:
                cells[i] = old
        if c == 0:
            rest = [{**e, "x": x, "y": y} for e, (x, y) in zip(apart_e + far_e, cells[kreg:])] + [{**e, "x": x, "y": y} for e, (x, y) in zip(pinned, fixed)]
            stay = [dict(e) for e in fixed_e]
            for _ in range(ASSIGN_TRIES):                 # which bonus lies where is drawn too: never two of a type side by side
                rng.shuffle(loose)
                placed = [{**e, "x": x, "y": y} for e, (x, y) in zip(loose, cells[:kreg])] + rest + stay
                if not same_type_neighbours(placed, {id(e) for e in stay}):
                    break
            else:
                continue                                  # (no way to deal the bonuses onto these hexes: search again)
            placed += [{**h, "x": x, "y": y} for h, (x, y) in zip(base_h(map_id), _draw_h(map_id, rng, set(cells) | set(pre), cand, cfg))]
            return sorted(placed, key=lambda e: (e["y"], e["x"]))
    raise Ark960Error(f"no layout found for map {map_id}: the rules in data/ark960.json are too tight for it")


def _generate_quarters(map_id: str, rng: Rng, cfg: dict) -> list:
    """Map 13: the groups of `quarters.groups` (3 X-tokens, 2 appeal, 2 money, 2 marks) each fill a quarter of their own (which one is drawn), the `free` bonuses lie anywhere but in the quarter of the
    first group; the other rules of the mode hold as on every map."""
    from ark_nova.engine import map_rules
    sp = special(map_id, cfg)["quarters"]
    lay = rules(map_id, cfg)
    entries = base_entries(map_id)
    cand = candidates(map_id, cfg)
    qs = map_rules.quarters(map_id)
    names = sorted(qs)
    dom = {q: sorted(c for c in cand if c in qs[q]) for q in names}
    groups, free_types = sp["groups"], set(sp["free"])
    base_cost = _cost(map_id, len(entries), cfg)
    for _ in range(lay["search_restarts"]):
        order = list(names)
        rng.shuffle(order)
        qof = dict(zip(groups, order))
        slots = [(e, dom[qof[t]]) for t in groups for e in entries if e["bonus"]["type"] == t]
        anywhere = [c for c in cand if c not in qs[qof[groups[0]]]]
        slots += [(e, anywhere) for e in entries if e["bonus"]["type"] in free_types]
        if len(slots) != len(entries):
            raise Ark960Error(f"map {map_id}: the quarter groups do not cover its bonuses")
        used: set = set()
        cells: list = []
        for _e, d in slots:
            choices = [c for c in d if c not in used]
            if not choices:
                break
            cells.append(choices[rng.randbelow(len(choices))])
            used.add(cells[-1])
        if len(cells) != len(slots):
            continue
        cost = lambda cs: base_cost(cs) + len(same_type_neighbours([{**e, "x": x, "y": y} for (e, _d), (x, y) in zip(slots, cs)]))          # (never two of a type side by side)
        c = cost(cells)
        for _ in range(lay["search_steps"]):
            if c == 0:
                break
            i = rng.randbelow(len(slots))
            choices = [x for x in slots[i][1] if x not in used]
            if not choices:
                continue
            new = choices[rng.randbelow(len(choices))]
            old = cells[i]
            cells[i] = new
            nc = cost(cells)
            if nc <= c or (nc == c + 1 and rng.randbelow(WORSE_ODDS) == 0):
                used.discard(old)
                used.add(new)
                c = nc
            else:
                cells[i] = old
        if c == 0:
            return sorted([{**e, "x": x, "y": y} for (e, _d), (x, y) in zip(slots, cells)], key=lambda e: (e["y"], e["x"]))
    raise Ark960Error(f"no layout found for map {map_id}: the rules in data/ark960.json are too tight for it")


def layout_for(map_id: str, tail_seed: int, cfg: dict | None = None) -> list:
    """The layout of a game: drawn from the game's seed on a stream of its own."""
    return generate(map_id, Rng(tail_seed + SEED_OFFSET), cfg)


# ---- the other draws of the mode: the upgrades and conservation points of the zoo map, the bonuses of the quarters of map 13 ----------------------------------------------------------
#
# Both players get the same ones (like the layout), from a stream of their own, so the layout of a seed does not depend on them. The result is kept in `PlayerState.ark960`:
# `{"assoc": {...} | None, "quarters": {...} | None}`. `assoc`: `partner` / `university`: {"<space>": effect} for a bonus that sits on one space (the upgrade on the 2nd partner zoo and the 2nd university
# of most maps); `sets`: {"<n>": effect} for a bonus of the n-th partner zoo + university pair; the effects are `upgrade`, `extra_shift`, `conservation` (1 point); `partner4`, `university3`,
# `last_worker`: the conservation points of those spaces. `engine/association.py` reads it (`space_bonuses`, `bonus_of`). `quarters` (map 13): {top, right, bottom, left: the bonus of that quarter}.

SEED_EXTRAS = 360361


def _pick(rng: Rng, options: list):
    return options[rng.randbelow(len(options))]


def draw_association(map_id: str, rng: Rng, cfg: dict | None = None) -> dict | None:
    """The upgrades and the conservation points of the zoo map's association spaces, drawn. None for a map that has an association record of its own (a map of the editor, a BDW map).
    Normal (3 in 4): the upgrade on the 2nd partner zoo and on the 2nd university; split (1 in 4): on the 1st and the 2nd partner zoo + university pair. Map 11 has an upgrade and an Extra Shift
    to place (its upgrade of the third worker and its 1 conservation for the third pair stay): normal = one on the 2nd partner zoo, the other on the 2nd university, either way round;
    split = the upgrade on the first pair, the Extra Shift on the second (never the other way round). Map 12: its fourth binder (2 on the map, 1 on the 3rd worker) is drawn with the upgrades: normal = on the second pair (`sets["2"] = "binder"`, the 2nd partner zoo and
    the 2nd university both taken), split = on the 2nd university or the 2nd partner zoo, 50/50."""
    from ark_nova.data import map_quirks
    if data.has_association_record(map_id):
        return None
    cfg = cfg or config()
    a = cfg["association"]
    base = map_quirks.base_map_id(map_id)
    split = rng.randbelow(a["split_one_in"]) == 0
    out = {"partner": {}, "university": {}, "sets": {}}
    if base == "11":
        if split:
            out["sets"].update({"1": "upgrade", "2": "extra_shift"})
        else:
            first, second = ("upgrade", "extra_shift") if rng.randbelow(2) == 0 else ("extra_shift", "upgrade")
            out["partner"]["2"], out["university"]["2"] = first, second
        out["sets"]["3"] = "conservation"
        worker, partner4 = _pick(rng, a["map11_pairs"])
        out.update(partner4=partner4, university3=0, last_worker=worker)
        return out
    if split:
        out["sets"].update({"1": "upgrade", "2": "upgrade"})
    else:
        out["partner"]["2"] = out["university"]["2"] = "upgrade"
    uni3, partner4, worker = _pick(rng, a["triples"])
    out.update(partner4=partner4, university3=uni3, last_worker=worker)
    if base == "12":
        if split:
            out[("university", "partner")[rng.randbelow(2)]]["2"] = "binder"
        else:
            out["sets"]["2"] = "binder"
    return out


def draw_quarters(rng: Rng) -> dict:
    """Map 13: the four bonuses of the quarters (3 money, 2 appeal, 1 reputation, hunter 4) in a drawn order."""
    from ark_nova.engine import map_rules
    names = ["top", "right", "bottom", "left"]
    bonuses = [dict(map_rules.QUARTER_BONUS[q]) for q in names]
    rng.shuffle(bonuses)
    return dict(zip(names, bonuses))


def extras_for(map_id: str, tail_seed: int, cfg: dict | None = None) -> dict:
    """What `PlayerState.ark960` holds for a game on this map (the same for both players)."""
    rng = Rng(tail_seed + SEED_EXTRAS)
    return {"assoc": draw_association(map_id, rng, cfg), "quarters": draw_quarters(rng) if str(map_id) == "13" else None}


# ---- the game: setup order and the study time --------------------------------------------------------------------------------------------------
#
# After the map is drawn (map_select) the starting hands and the endgame cards are dealt (but kept face down: they, the base projects and the rewards of the conservation and reputation
# tracks are revealed when the action card draft is over, `pre_draft`); then both players study the map
# (`study`: `seconds` is what the clients count down; each player says `study_ready` and may take it back with `study_unready` until the other one is ready too: when both
# are ready the study is over; the engine does not measure time), then the draft (Marine Worlds) and the initial discard.

def pre_draft(state) -> bool:
    """Whether the game is still before the end of the action card draft (the study time and the draft itself; without Marine Worlds there is no draft: the study time only). What the
    players know then: the map and the action card offers; the starting hands, the base projects and the rewards of the conservation and reputation tracks are revealed when the
    draft is over (`live/projection.py` hides them until then)."""
    if state.config.game_mode != MODE or state.phase is not Phase.SETUP:
        return False
    if state.prompt is not None and state.prompt.kind == "study":
        return True
    return state.draft is not None and state.draft["stage"] != "done"


def begin_study(state) -> None:
    state.study = {"seconds": study_seconds(), "ready": [False, False]}
    state.phase = Phase.SETUP
    state.prompt = Prompt(kind="study", player=0, args={})


def legal_study(state) -> list:
    d = state.study
    if d is None or all(d["ready"]):
        return []
    return [Action(seat, "study_unready" if d["ready"][seat] else "study_ready", {}) for seat in (0, 1)]


def apply_study(state, action) -> None:
    d = state.study
    if d is None or all(d["ready"]):
        raise Ark960Error("no study time is going on")
    if action.kind == "study_unready":
        if not d["ready"][action.player]:
            raise Ark960Error("this player is not ready")
        d["ready"][action.player] = False
        return
    if d["ready"][action.player]:
        raise Ark960Error("this player is ready already")
    d["ready"][action.player] = True
    if all(d["ready"]):
        from ark_nova.engine import draft, game
        if state.config.draft_action_cards:
            draft.begin(state)
        else:
            game.start_initial_discard(state)
