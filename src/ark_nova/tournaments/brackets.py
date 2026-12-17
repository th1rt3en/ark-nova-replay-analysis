"""The draw of a generated stage (docs/tournament_revamp_plan.md section 3, work package T3): which series a stage has, in an order where every series comes after the
series its slots wait for. Pure: the service creates the series (`MatchService.draw_stage`); randomness comes from `rand` (a seeded `random.Random`, its seed is stored with
the draw so it can be shown and run again).

A plan item: {"key", "round" (the stage round, from 1), "a", "b", "label", "role"} where a side is {"entrant": i} (an index of the ordered entrants), {"from": key, "take":
"winner" | "loser"} or {"bye": True}; side `a` is White. `role` picks the series format of the stage config: default / upper / lower / grand_final / third_place.
`rounds` is the list of round names. Entrants come ordered by seed (seed 1 first, the unseeded after them in random order: `order`).

Stages after the first take their players from earlier stages (T4): `sources` = [{"stage": "TG2", "ranks": [1, 2]} (those places of every table of a round robin / league,
by place, then by group), {"stage": "TG3", "take": "winners"} (the winners of a determination stage, by group)], in seed order. A `playoff` is a single elimination of
the top N of every table of `from`; a `determination` is one series per table between two places of `from` (side a = the better place, so a head start goes to it); a
`tiebreak` stage plays the ties of `from` that need a tiebreak match (a round robin among each tied block, Bo1 by default).
"""
import math
from typing import Optional

from ark_nova.tournaments import standings

TYPES = ("round_robin", "league", "single_elim", "double_elim", "playoff", "determination", "tiebreak")
TABLE_TYPES = standings.TABLE_TYPES
FROM_TYPES = ("playoff", "determination", "tiebreak")         # (made from one stage before)
MAX_ENTRANTS = 1024


class DrawError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def order(entrants: list, rand) -> list:
    """The entrants by seed (a seed is a rank: 1 is the top seed); the ones without a seed after them, shuffled."""
    seeded = sorted([e for e in entrants if isinstance(e.get("seed"), (int, float))], key=lambda e: e["seed"])
    rest = [e for e in entrants if not isinstance(e.get("seed"), (int, float))]
    rand.shuffle(rest)
    return seeded + rest


def _int(cfg: dict, key: str, default, lo: int, hi: int) -> int:
    v = cfg.get(key, default)
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise DrawError("bad_config", f"{key} is a whole number from {lo} to {hi}.")
    return v


def check_config(kind: str, cfg: dict, series_spec) -> dict:
    """The config of a generated stage, normalized (at the stage's creation). `series_spec` checks a format."""
    if not isinstance(cfg, dict):
        raise DrawError("bad_config", "config is an object.")
    out = {}
    roles = ("default",) + {"single_elim": ("final", "third_place"), "playoff": ("final", "third_place"), "double_elim": ("upper", "lower", "grand_final")}.get(kind, ())
    fmts = cfg.get("formats") or {}
    if not isinstance(fmts, dict) or set(fmts) - set(roles):
        raise DrawError("bad_config", f"formats has the keys {', '.join(roles)}.")
    if cfg.get("format") is None and fmts.get("default") is None and kind != "tiebreak":
        raise DrawError("bad_config", 'Give the series format of the stage: config.format ("Bo3" or a spec).')
    out["formats"] = {"default": cfg.get("format", fmts.get("default")) or "Bo1"}
    for r in roles[1:]:
        if fmts.get(r) is not None:
            out["formats"][r] = fmts[r]
    for r, f in out["formats"].items():
        spec = series_spec(f)
        if spec["head_start"] and not ((kind == "double_elim" and r == "grand_final") or (kind == "determination" and r == "default")):
            raise DrawError("head_start", "A head start is only for a final: the Grand Final (the upper bracket's winner) or a determination match (the better place), never in a group or league stage.")
        if spec["head_start"] and spec["head_start"]["slot"] != "a":
            raise DrawError("head_start", "The head start goes to side a: the upper bracket's winner, or the better place of a determination match.")
    if kind in FROM_TYPES:
        if not isinstance(cfg.get("from"), str) or not cfg["from"].startswith("TG"):
            raise DrawError("bad_config", f"A {kind} stage is made from a stage before: from is its id (TG4).")
        out["from"] = cfg["from"]
    elif cfg.get("sources") is not None:
        out["sources"] = check_sources(cfg["sources"])
    if kind in TABLE_TYPES:
        try:
            out["standings"] = standings.check_config(cfg.get("standings"))
        except standings.StandingsError as e:
            raise DrawError(e.code, e.message) from None
    if cfg.get("maps") is not None:
        maps = cfg["maps"]                                                     # (checked by the service, with the stage's settings)
        if isinstance(maps, dict) and "type" not in maps:                      # (a procedure per role: {"default": {...}, "lower": {...}})
            if not maps or set(maps) - set(roles):
                raise DrawError("bad_config", f"maps is a map procedure, or one per role: {', '.join(roles)}.")
        out["maps"] = maps
    if cfg.get("games") is not None:
        out["games"] = cfg["games"]                                            # (the settings of game n of every series: checked by model.check_stage)
    if kind == "round_robin":
        if cfg.get("groups") is not None and cfg.get("group_size") is not None:
            raise DrawError("bad_config", "Give the number of groups or their size, not both.")
        out["groups"] = _int(cfg, "groups", 1, 1, 64) if cfg.get("group_size") is None else None
        out["group_size"] = _int(cfg, "group_size", 4, 2, 64) if cfg.get("group_size") is not None else None
        out["legs"] = _int(cfg, "legs", 1, 1, 2)
        out["draw"] = cfg.get("draw", "snake")
        if out["draw"] not in ("snake", "random", "manual"):
            raise DrawError("bad_config", "draw is snake (by seed pots), random or manual (the entrants' groups).")
    elif kind == "league":
        out["opponents"] = _int(cfg, "opponents", 4, 1, 64)
    elif kind in ("single_elim", "playoff"):
        out["third_place"] = bool(cfg.get("third_place", False))
        if kind == "playoff":
            out["top"] = _int(cfg, "top", 4, 1, MAX_ENTRANTS)
    elif kind == "determination":
        ranks = cfg.get("ranks", [2, 3])
        if not isinstance(ranks, list) or len(ranks) != 2 or not all(isinstance(r, int) and not isinstance(r, bool) and 1 <= r <= MAX_ENTRANTS for r in ranks) or ranks[0] >= ranks[1]:
            raise DrawError("bad_config", "ranks is the two places that meet, the better one first: [2, 3].")
        out["ranks"] = ranks
    elif kind == "double_elim":
        names = cfg.get("names") or {}
        if not isinstance(names, dict) or set(names) - {"upper", "lower"} or not all(isinstance(v, str) and 0 < len(v) <= 30 for v in names.values()):
            raise DrawError("bad_config", 'names is {"upper": "Perception", "lower": "Scavenging"} (at most 30 characters each).')
        out["names"] = {"upper": names.get("upper", "Upper"), "lower": names.get("lower", "Lower")}
    return out


def check_sources(raw) -> list:
    """Where a stage's players come from (in seed order): [{"stage": "TG2", "ranks": [1, 2]} | {"stage": "TG3", "take": "winners"}]."""
    if not isinstance(raw, list) or not raw or len(raw) > 16:
        raise DrawError("bad_config", 'sources is a list of {"stage": "TG2", "ranks": [1, 2]} or {"stage": "TG3", "take": "winners"}.')
    out = []
    for x in raw:
        if not isinstance(x, dict) or not isinstance(x.get("stage"), str) or not x["stage"].startswith("TG"):
            raise DrawError("bad_config", 'A source is {"stage": "TG2", "ranks": [1, 2]} or {"stage": "TG3", "take": "winners"}.')
        if x.get("take") == "winners" and "ranks" not in x:
            out.append({"stage": x["stage"], "take": "winners"})
            continue
        ranks = x.get("ranks")
        if not isinstance(ranks, list) or not ranks or len(ranks) > MAX_ENTRANTS or not all(isinstance(r, int) and not isinstance(r, bool) and r >= 1 for r in ranks) or len(set(ranks)) != len(ranks):
            raise DrawError("bad_config", "ranks is a list of places (1 = the winner of a table).")
        out.append({"stage": x["stage"], "ranks": sorted(ranks)})
    return out


def plan(kind: str, cfg: dict, entrants: list, rand) -> dict:
    """{"rounds": [names], "items": [...], "groups": {letter: [entrant indexes]} (round robin)} for `entrants` already ordered (`order`)."""
    n = len(entrants)
    if kind == "determination":
        return determination(entrants)
    if kind == "tiebreak":
        return tiebreak(entrants)
    if n < 2:
        raise DrawError("too_few", "A stage needs at least 2 entrants.")
    if n > MAX_ENTRANTS:
        raise DrawError("too_many", f"A stage takes at most {MAX_ENTRANTS} entrants.")
    if kind == "round_robin":
        return round_robin(cfg, entrants, rand)
    if kind == "league":
        return league(cfg["opponents"], n, rand)
    if kind in ("single_elim", "playoff"):
        return single_elim(n, cfg.get("third_place", False))
    if kind == "double_elim":
        return double_elim(n, cfg["names"])
    raise DrawError("bad_stage", f"No draw for a {kind} stage.")


def _e(i):
    return {"entrant": i}


def _w(key):
    return {"from": key, "take": "winner"}


def _l(key):
    return {"from": key, "take": "loser"}


# ---- round robin: groups, each one a round robin (circle method), one or two legs -------------------------------------------------
def _letters(k: int) -> list:
    out = []
    for i in range(k):
        s, x = "", i
        while True:
            s = chr(ord("A") + x % 26) + s
            x = x // 26 - 1
            if x < 0:
                break
        out.append(s)
    return out


def circle(members: list) -> list:
    """The rounds of a round robin: [[(a, b), ...] per round]; with an odd count one member sits out each round. Every member is White (a) in half of its series
    (give or take one)."""
    xs = list(members) + ([None] if len(members) % 2 else [])
    m = len(xs)
    rounds = []
    for r in range(m - 1):
        pairs = []
        for i in range(m // 2):
            p, q = xs[i], xs[m - 1 - i]
            if p is None or q is None:
                continue
            pairs.append((p, q) if (r + i) % 2 == 0 else (q, p))
        rounds.append(pairs)
        xs = [xs[0], xs[-1]] + xs[1:-1]
    return rounds


def round_robin(cfg: dict, entrants: list, rand) -> dict:
    n = len(entrants)
    if cfg.get("draw") == "manual":
        named = {}
        for i, e in enumerate(entrants):
            g = e.get("group")
            if not g:
                raise DrawError("no_group", f"{e.get('username', 'An entrant')} has no group: give every entrant a group, or draw by seed or at random.")
            named.setdefault(str(g), []).append(i)
        letters = sorted(named)
        groups = {g: named[g] for g in letters}
    else:
        k = cfg.get("groups") or max(1, math.ceil(n / cfg["group_size"]))
        if k > n // 2:
            raise DrawError("bad_config", f"{k} groups need at least {2 * k} entrants.")
        idx = list(range(n))
        if cfg.get("draw") == "random":
            rand.shuffle(idx)
        letters = _letters(k)
        groups = {g: [] for g in letters}
        for pos, i in enumerate(idx):                                       # (snake: 1 2 3 4 4 3 2 1 ... so every group gets one of each seed pot)
            row, col = divmod(pos, k)
            groups[letters[col if row % 2 == 0 else k - 1 - col]].append(i)
    if any(len(v) < 2 for v in groups.values()):
        raise DrawError("bad_config", "Every group needs at least 2 entrants.")
    legs = cfg.get("legs", 1)
    per = max(len(circle(v)) for v in groups.values())
    rounds = [f"Round {r}" for r in range(1, per * legs + 1)]
    items = []
    for g, members in groups.items():
        for leg in range(legs):
            for r, pairs in enumerate(circle(members)):
                for j, (p, q) in enumerate(pairs):
                    a, b = (p, q) if leg == 0 else (q, p)
                    items.append({"key": f"G{g}L{leg + 1}R{r + 1}M{j + 1}", "round": leg * per + r + 1, "a": _e(a), "b": _e(b), "label": f"Group {g}", "role": "default"})
    return {"rounds": rounds, "items": items, "groups": groups}


# ---- league: each entrant plays N others, no repeats, White in half -------------------------------------------------------------------
def league(opponents: int, n: int, rand) -> dict:
    """A random N-regular draw: the entrants in a random circle, each one against its N/2 neighbours on each side (and the one across the circle when N is odd). No pair
    twice; with N even each entrant is White in exactly N/2 series. Impossible only when N and the count are both odd (every series takes two places)."""
    if opponents >= n:
        raise DrawError("too_few", f"{n} entrants cannot each play {opponents} different opponents: at least {opponents + 1} are needed.")
    if opponents % 2 == 1 and n % 2 == 1:
        raise DrawError("odd_league", f"{n} entrants x {opponents} opponents = {n * opponents} places, an odd number: every series takes two. Use {opponents - 1} or "
                        f"{opponents + 1} opponents, or one entrant more or fewer.")
    ring = list(range(n))
    rand.shuffle(ring)
    items = []
    for k in range(1, opponents // 2 + 1):
        for i in range(n):
            items.append({"a": ring[i], "b": ring[(i + k) % n]})
    if opponents % 2 == 1:
        for i in range(n // 2):
            a, b = ring[i], ring[i + n // 2]
            items.append({"a": a if i % 2 == 0 else b, "b": b if i % 2 == 0 else a})
    rand.shuffle(items)
    return {"rounds": ["League"], "items": [{"key": f"L{j + 1}", "round": 1, "a": _e(x["a"]), "b": _e(x["b"]), "label": "League", "role": "default"} for j, x in enumerate(items)]}


# ---- elimination brackets -------------------------------------------------------------------------------------------------------------
def positions(size: int) -> list:
    """The seeds in bracket order (1-based): [1, 8, 4, 5, 2, 7, 3, 6] for 8, so 1 and 2 can only meet in the final."""
    out = [1]
    while len(out) < size:
        m = 2 * len(out) + 1
        out = [x for s in out for x in (s, m - s)]
    return out


def _round_name(left: int) -> str:
    return {1: "Final", 2: "Semifinals", 4: "Quarterfinals"}.get(left, f"Round of {2 * left}")


def single_elim(n: int, third_place: bool, prefix: str = "U", name: Optional[str] = None) -> dict:
    """The bracket for `n` entrants: the next power of two, the top seeds get the byes."""
    size = 1 << max(1, (n - 1).bit_length())
    seeds = positions(size)
    k = size.bit_length() - 1
    items, rounds = [], []
    for r in range(1, k + 1):
        count = size >> r
        rounds.append(f"{name} {_round_name(count)}" if name else _round_name(count))
        for j in range(count):
            key = f"{prefix}{r}M{j + 1}"
            if r == 1:
                s1, s2 = seeds[2 * j], seeds[2 * j + 1]
                a, b = (_e(s1 - 1) if s1 <= n else {"bye": True}), (_e(s2 - 1) if s2 <= n else {"bye": True})
            else:
                a, b = _w(f"{prefix}{r - 1}M{2 * j + 1}"), _w(f"{prefix}{r - 1}M{2 * j + 2}")
            items.append({"key": key, "round": r, "a": a, "b": b, "label": rounds[-1] + (f" {j + 1}" if count > 1 else ""), "role": "upper" if name else "final" if r == k else "default"})
    if third_place and k >= 2:
        rounds.append("Third place")
        items.append({"key": "P3", "round": k + 1, "a": _l(f"{prefix}{k - 1}M1"), "b": _l(f"{prefix}{k - 1}M2"), "label": "Third place", "role": "third_place"})
    return {"rounds": rounds, "items": items, "size": size, "depth": k}


def double_elim(n: int, names: dict) -> dict:
    """The upper bracket (a single elimination), the lower bracket (the losers: a round of the first round's losers, then a drop round per upper round, where the
    upper round's losers meet the lower winners, with a round between the drops that halves the field) and the Grand Final (upper winner = side a, so a head start
    goes to them). The drops cross over (the order is reversed every other round) so two players from the same upper match meet again as late as possible."""
    up = single_elim(n, False, "U", names["upper"])
    size, k = up["size"], up["depth"]
    if k < 2:
        raise DrawError("too_few", "A double elimination needs at least 3 entrants.")
    lo = names["lower"]
    items, rounds = list(up["items"]), list(up["rounds"])
    base = len(rounds)
    lr = 0

    def add_round(label):
        nonlocal lr
        lr += 1
        rounds.append(f"{lo} Round {lr}")
        return base + lr

    rno = add_round(lo)
    prev = []
    for j in range(size >> 2):
        key = f"L1M{j + 1}"
        items.append({"key": key, "round": rno, "a": _l(f"U1M{2 * j + 1}"), "b": _l(f"U1M{2 * j + 2}"), "label": f"{lo} Round 1", "role": "lower"})
        prev.append(key)
    for jdrop in range(2, k + 1):
        rno = add_round(lo)
        losers = [f"U{jdrop}M{i + 1}" for i in range(size >> jdrop)]
        if jdrop % 2 == 0:
            losers.reverse()
        cur = []
        for i, w in enumerate(prev):
            key = f"L{lr}M{i + 1}"
            items.append({"key": key, "round": rno, "a": _w(w), "b": _l(losers[i]), "label": f"{lo} Round {lr}", "role": "lower"})
            cur.append(key)
        prev = cur
        if jdrop < k:
            rno = add_round(lo)
            cur = []
            for i in range(len(prev) // 2):
                key = f"L{lr}M{i + 1}"
                items.append({"key": key, "round": rno, "a": _w(prev[2 * i]), "b": _w(prev[2 * i + 1]), "label": f"{lo} Round {lr}", "role": "lower"})
                cur.append(key)
            prev = cur
    rounds.append("Grand Final")
    items.append({"key": "GF", "round": len(rounds), "a": _w(f"U{k}M1"), "b": _w(prev[0]), "label": "Grand Final", "role": "grand_final"})
    return {"rounds": rounds, "items": items}


# ---- stages made from the standings: determination matches and tiebreak matches --------------------------------------------------------
def _blocks(entrants: list) -> dict:
    out = {}
    for i, e in enumerate(entrants):
        out.setdefault(e.get("block") or "", []).append(i)
    return out


def determination(entrants: list) -> dict:
    """One series per table: the entrants come in pairs (the better place first, then the other) with the table's name as `block`."""
    if not entrants or len(entrants) % 2:
        raise DrawError("too_few", "A determination stage needs the two places of every table.")
    items = []
    for j in range(len(entrants) // 2):
        g = entrants[2 * j].get("block") or ""
        items.append({"key": f"D{j + 1}", "round": 1, "a": _e(2 * j), "b": _e(2 * j + 1), "label": f"Determination {g}".strip(), "role": "default"})
    return {"rounds": ["Determination"], "items": items}


def tiebreak(entrants: list) -> dict:
    """A round robin within every tied block (two tied players: one series)."""
    if not entrants:
        raise DrawError("no_ties", "Nothing needs a tiebreak match.")
    items = []
    for b, (g, members) in enumerate(_blocks(entrants).items()):
        if len(members) < 2:
            raise DrawError("bad_config", "A tied block has at least 2 players.")
        for r, pairs in enumerate(circle(members)):
            for j, (p, q) in enumerate(pairs):
                items.append({"key": f"T{b + 1}R{r + 1}M{j + 1}", "round": 1, "a": _e(p), "b": _e(q), "label": f"Tiebreak {g}".strip(), "role": "default"})
    return {"rounds": ["Tiebreak"], "items": items}
