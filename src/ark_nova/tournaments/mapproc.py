"""The map procedure of a series (docs/tournament_revamp_plan.md section 6): which maps each game of a series is played on, decided before the game's table is made,
so picks and bans never run on the game clock. Pure: the service stores the state in the series document and calls these functions; randomness comes from `rand`
(a `random.Random`-like object with `shuffle`), times from the caller.

Procedures (`check` normalizes the config):
- `fixed` {map}: every game on that map.
- `random_mirror` {pool, no_repeat (on)}: one map drawn for both players per game, when the game starts (owner 2026-12-25: never before, and nobody sees it before).
- `random_each` {pool, no_repeat (off)}: each player gets a map of their own, the two different (BGA's "original"); drawn when the game starts too.
- `sydney` {pool, random_bans, player_bans, ban_order, first_banner, no_repeat (on), reverse_rematch (on)}: blind picks per game; the same map = a mirror game and a free pick next,
  different maps = an asymmetric game and the reverse rematch next (forced).
- `darwin` {pool, random_bans, player_bans, ban_order, first_banner}: before each game the offerer (White in the odd games, Black in the even ones) offers two maps, the other
  player takes one and the offerer plays the other. No repeats.
- `free_pick` {pool, no_repeat (on)}: each player picks a map of their own, blind, for every game.
- `admin`: the admin enters the maps of each game.
Bans (sydney / darwin): `random_bans` maps are drawn out first, then `player_bans` per player in the turns of `ban_order` ("1-2-1": the first banner bans 1, the other 2, the
first 1), starting with `first_banner` (white / black). White is a series label (`white`: random / a / b / balanced / higher_seed / lower_seed; balanced = slot a, which the league and round robin draws give every player in half of its series; a seed is a rank, 1 is the top seed).

The state (JSON): {"proc", "pool", "white", "bans": [{"map", "by": "random" | "a" | "b", "at"}], "ban_turns": ["b", "a", "a", "b"], "games": {"1": {"maps": {"a", "b"} | None,
"how", "commits": {"a", "b"}, "offer", "since", "log": [...]}}, "since"}. The commits of a blind pick are secret until both are in (`public` never shows them, not even to an admin).
"""
from typing import Optional

from ark_nova import data
from ark_nova.data.map_support import UNSUPPORTED_MAPS
from ark_nova.engine import ark960, map_select
from ark_nova.live import offered

TYPES = ("fixed", "random_mirror", "random_each", "sydney", "darwin", "free_pick", "admin")
SYMMETRIC = ("fixed", "random_mirror", "admin")            # the procedures that can give both players the same map every game (the only ones Ark960 can be played with)
DRAWN_AT_START = ("random_mirror", "random_each")
WHITE_RULES = ("random", "a", "b", "balanced", "higher_seed", "lower_seed")
FIRST_BANNER = ("white", "black")
POOL_TYPES = ("random_mirror", "random_each", "sydney", "darwin", "free_pick")
MAX_BANS = 20


class ProcError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _bool(raw: dict, key: str, default: bool) -> bool:
    v = raw.get(key, default)
    if not isinstance(v, bool):
        raise ProcError("bad_procedure", f"{key} is true or false.")
    return v


def _count(raw: dict, key: str) -> int:
    v = raw.get(key, 0)
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= MAX_BANS:
        raise ProcError("bad_procedure", f"{key} is a whole number from 0 to {MAX_BANS}.")
    return v


def playable(map_id: str, marine_worlds: bool) -> bool:
    try:
        rec = data.map_by_id(map_id)
    except KeyError:
        return False
    return bool(rec.get("geometry")) and map_id not in UNSUPPORTED_MAPS and offered.offered(map_id) and not data.is_draft_map(map_id) and not map_id.startswith("custom-") and (marine_worlds or map_id not in map_select.MARINE_WORLDS_MAPS)


def settings_pool(settings: dict) -> list:
    """The pool the game settings give (map_options + marine_worlds), when the procedure has no list of its own."""
    mw = settings.get("marine_worlds") is True
    return [m for m in map_select.allowed_ids(settings.get("map_options")) if playable(m, mw)]


def every_map(marine_worlds: bool) -> list:
    """Every map a game can be played on (the admin's choice when setting the maps by hand)."""
    return [m for m in map_select.allowed_ids({"pack1": True, "pack2": True, "bdw": True, "alt": "include"}) if playable(m, marine_worlds)]


def ban_turns(order: Optional[str], player_bans: int, first: str) -> list:
    """The side of every player ban, in order. `order` "1-2-1" = turns of 1, 2, 1 bans, the first turn the first banner's; without an order they alternate one at a time."""
    other = "b" if first == "a" else "a"
    if not order:
        return [first if i % 2 == 0 else other for i in range(2 * player_bans)]
    turns = [int(x) for x in order.split("-")]
    out = []
    for i, k in enumerate(turns):
        out += [first if i % 2 == 0 else other] * k
    return out


def check_order(order, player_bans: int) -> Optional[str]:
    if order in (None, ""):
        return None
    if not isinstance(order, str) or not all(x.isdigit() and 0 < int(x) <= MAX_BANS for x in order.split("-")):
        raise ProcError("bad_procedure", 'ban_order is like "1-2-1": the bans of each turn, the turns alternating.')
    sides = ban_turns(order, player_bans, "a")
    if sides.count("a") != player_bans or sides.count("b") != player_bans:
        raise ProcError("bad_procedure", f"ban_order {order} does not give each player {player_bans} bans.")
    return order


def worst_case(proc: dict, games: int) -> int:
    """How many maps the procedure can use up in a series of `games` games at most (bans included): what the pool must hold."""
    t = proc["type"]
    bans = proc.get("random_bans", 0) + 2 * proc.get("player_bans", 0)
    if t == "random_mirror":
        return games if proc["no_repeat"] else 1
    if t == "random_each":
        return 2 * games if proc["no_repeat"] else 2
    if t == "sydney":
        need = 2 * ((games + 1) // 2) if proc["reverse_rematch"] else 2 * games        # (an asymmetric game and its rematch use the same two maps)
        return bans + (need if proc["no_repeat"] else 2)
    if t == "darwin":
        return bans + 2 * games
    if t == "free_pick":
        return 2 * games if proc["no_repeat"] else 2
    return 0


def check(raw, settings: dict, games: int, modes: set, mw_values: set) -> Optional[dict]:
    """The procedure of a series, normalized; None = none (the engine picks the maps by the game mode, as before). `settings` = the series' resolved settings,
    `games` = the games the series can have, `modes` = the game modes its games can have, `mw_values` = the marine_worlds values of its games (True / False / "coin")."""
    if raw in (None, {}):
        return None
    if not isinstance(raw, dict) or raw.get("type") not in TYPES:
        raise ProcError("bad_procedure", f"The map procedure is one of {', '.join(TYPES)}.")
    t = raw["type"]
    known = {"type", "map", "pool", "exclude", "no_repeat", "random_bans", "player_bans", "ban_order", "first_banner", "reverse_rematch", "white"}
    if set(raw) - known:
        raise ProcError("bad_procedure", f"Unknown keys of the map procedure: {', '.join(sorted(set(raw) - known))}.")
    if "ark960" in modes and t not in SYMMETRIC:
        raise ProcError("ark960_asymmetric", "Ark960 is played with the same map for both players: use a fixed map, a random mirror or the admin's maps.")
    mw_only = mw_values == {True}
    out = {"type": t, "white": raw.get("white", "random")}
    if out["white"] not in WHITE_RULES:
        raise ProcError("bad_procedure", f"white is one of {', '.join(WHITE_RULES)}.")
    if t == "fixed":
        m = str(raw.get("map") or "")
        if not playable(m, mw_only):
            raise ProcError("bad_map", f"The map {m or '(none)'} cannot be played" + ("" if mw_only else " (a Marine Worlds map needs every game of the series in Marine Worlds)") + ".")
        if "ark960" in modes and not ark960.applicable(m):
            raise ProcError("bad_map", f"Ark960 cannot be played on the map {m}.")
        out["map"] = m
        return out
    if t == "admin":
        return out
    if raw.get("pool") not in (None, []):
        if not isinstance(raw["pool"], list) or not all(isinstance(m, (str, int)) for m in raw["pool"]):
            raise ProcError("bad_pool", "pool is a list of map ids.")
        pool = list(dict.fromkeys(str(m) for m in raw["pool"]))
        bad = [m for m in pool if not playable(m, mw_only)]
        if bad:
            raise ProcError("bad_pool", f"These maps cannot be in the pool: {', '.join(bad)}" + ("" if mw_only else " (Marine Worlds maps need every game of the series in Marine Worlds)") + ".")
    else:
        pool = settings_pool({**settings, "marine_worlds": mw_only})
    excl = {str(m) for m in raw.get("exclude") or []}
    pool = [m for m in pool if m not in excl]
    if "ark960" in modes:
        pool = [m for m in pool if ark960.applicable(m)]
    out["pool"] = pool
    out["no_repeat"] = _bool(raw, "no_repeat", t != "random_each")
    if t in ("sydney", "darwin"):
        out["random_bans"] = _count(raw, "random_bans")
        out["player_bans"] = _count(raw, "player_bans")
        out["ban_order"] = check_order(raw.get("ban_order"), out["player_bans"])
        out["first_banner"] = raw.get("first_banner", "white")
        if out["first_banner"] not in FIRST_BANNER:
            raise ProcError("bad_procedure", "first_banner is white or black.")
        if t == "darwin":
            out["no_repeat"] = True
    if t == "sydney":
        out["reverse_rematch"] = _bool(raw, "reverse_rematch", True)
    need = worst_case(out, games)
    if len(pool) < max(need, 1 if t == "random_mirror" else 2):
        raise ProcError("pool_too_small", f"The pool has {len(pool)} maps; this procedure can need {max(need, 2)} in a series of {games} games.")
    return out


# ---- the state ------------------------------------------------------------------------------------------------------------------------------
def start(proc: dict, white: str, rand, at: str) -> dict:
    """The state when the series opens: the random bans are drawn and the player bans wait (sydney / darwin)."""
    st = {"proc": proc, "pool": list(proc.get("pool") or []), "white": white, "bans": [], "ban_turns": [], "games": {}, "since": at}
    if proc["type"] in ("sydney", "darwin"):
        drawn = list(st["pool"])
        rand.shuffle(drawn)
        st["bans"] = [{"map": m, "by": "random", "at": at} for m in drawn[:proc["random_bans"]]]
        first = white if proc["first_banner"] == "white" else other(white)
        st["ban_turns"] = ban_turns(proc.get("ban_order"), proc["player_bans"], first)
    return st


def other(side: str) -> str:
    return "b" if side == "a" else "a"


def played(st: dict) -> list:
    out = []
    for g in st["games"].values():
        for m in (g.get("maps") or {}).values():
            if m not in out:
                out.append(m)
    return out


def available(st: dict) -> list:
    """The maps that can still be banned / picked / offered / drawn."""
    banned = {b["map"] for b in st["bans"]}
    used = set(played(st)) if st["proc"].get("no_repeat") else set()
    return [m for m in st["pool"] if m not in banned and m not in used]


def bans_done(st: dict) -> bool:
    return len([b for b in st["bans"] if b["by"] != "random"]) >= len(st["ban_turns"])


def offerer(st: dict, n: int) -> str:
    """Darwin: White offers in the odd games, Black in the even ones."""
    return st["white"] if n % 2 == 1 else other(st["white"])


def prepare(st: dict, n: int, rand, at: str, starting: bool = False) -> None:
    """Game `n` comes up: the maps that need no player are set now (fixed, the reverse rematch); the others wait for their step. The random ones are drawn only when the
    game starts (`starting`), anew when it is started again."""
    key = str(n)
    if st["proc"]["type"] in DRAWN_AT_START:
        if not starting:
            return
        if (st["games"].get(key) or {}).get("how") == "random":
            del st["games"][key]
    if key in st["games"] and st["games"][key].get("maps"):
        return
    t = st["proc"]["type"]
    g = st["games"].setdefault(key, {"maps": None, "how": None, "commits": {}, "offer": None, "since": at, "log": []})
    if t == "fixed":
        g.update(maps={"a": st["proc"]["map"], "b": st["proc"]["map"]}, how="fixed")
    elif t == "random_mirror":
        free = available(st)
        rand.shuffle(free)
        g.update(maps={"a": free[0], "b": free[0]}, how="random")
    elif t == "random_each":
        free = available(st)
        rand.shuffle(free)
        g.update(maps={"a": free[0], "b": free[1]}, how="random")
    elif t == "sydney" and st["proc"]["reverse_rematch"] and n > 1:
        prev = st["games"].get(str(n - 1)) or {}
        pm = prev.get("maps") or {}
        if prev.get("how") == "asymmetric" and pm:
            g.update(maps={"a": pm["b"], "b": pm["a"]}, how="rematch")


def waiting(st: dict, n: int) -> Optional[dict]:
    """The step that game `n` waits for: {"kind": "ban", "side"} | {"kind": "pick", "sides": [...]} | {"kind": "offer", "side"} | {"kind": "take", "side", "offer"} |
    {"kind": "admin"}; None when its maps are known."""
    g = st["games"].get(str(n))
    if g is not None and g.get("maps"):
        return None
    t = st["proc"]["type"]
    if t in ("sydney", "darwin") and not bans_done(st):
        i = len([b for b in st["bans"] if b["by"] != "random"])
        return {"kind": "ban", "side": st["ban_turns"][i], "since": st["since"]}
    since = (g or {}).get("since") or st["since"]
    if t in ("sydney", "free_pick"):
        return {"kind": "pick", "sides": [s for s in ("a", "b") if s not in (g or {}).get("commits", {})], "since": since}
    if t == "darwin":
        if (g or {}).get("offer"):
            return {"kind": "take", "side": other(offerer(st, n)), "offer": list(g["offer"]), "since": since}
        return {"kind": "offer", "side": offerer(st, n), "since": since}
    if t == "admin":
        return {"kind": "admin", "since": since}
    return None


def act(st: dict, n: int, side: str, kind: str, maps, at: str, by: str) -> None:
    """A player's step (or an admin's on a player's behalf, `by` = who did it). `maps`: one map (ban / pick / take) or two (offer)."""
    step = waiting(st, n)
    if step is None:
        raise ProcError("no_step", "The maps of this game are known.")
    if step["kind"] != kind:
        raise ProcError("wrong_step", f"This game waits for a {step['kind']}, not a {kind}.")
    mine = step.get("side") == side or side in step.get("sides", [])
    if kind == "admin" or not mine:
        raise ProcError("not_your_step", "It is not this player's turn.")
    free = available(st)
    g = st["games"].setdefault(str(n), {"maps": None, "how": None, "commits": {}, "offer": None, "since": at, "log": []})
    if kind == "offer":
        if not isinstance(maps, list) or len(maps) != 2 or len({str(m) for m in maps}) != 2:
            raise ProcError("bad_map", "Offer two different maps.")
        pair = [str(m) for m in maps]
        if any(m not in free for m in pair):
            raise ProcError("bad_map", "Offer two maps that can still be played.")
        g["offer"] = pair
        g["log"].append({"at": at, "side": side, "kind": "offer", "maps": pair, "by": by})
        return
    m = str(maps[0] if isinstance(maps, list) and len(maps) == 1 else maps)
    if kind == "take":
        if m not in g["offer"]:
            raise ProcError("bad_map", "Take one of the two maps on offer.")
        g["log"].append({"at": at, "side": side, "kind": "take", "maps": [m], "by": by})
        rest = next(x for x in g["offer"] if x != m)
        g.update(maps={side: m, other(side): rest}, how="offer")
        return
    if m not in free:
        raise ProcError("bad_map", "That map is banned, played or not in the pool.")
    if kind == "ban":
        st["bans"].append({"map": m, "by": side, "at": at, "by_account": by})
        if bans_done(st):
            for g2 in st["games"].values():
                g2["since"] = at
        return
    g["commits"][side] = m                                                  # (kind == "pick": secret until both are in)
    g["log"].append({"at": at, "side": side, "kind": "pick", "by": by})
    if len(g["commits"]) == 2:
        ca, cb = g["commits"]["a"], g["commits"]["b"]
        how = "pick" if st["proc"]["type"] == "free_pick" else ("mirror" if ca == cb else "asymmetric")
        g.update(maps={"a": ca, "b": cb}, how=how)
        for e in g["log"]:
            if e["kind"] == "pick" and "maps" not in e:
                e["maps"] = [g["commits"][e["side"]]]


def set_maps(st: dict, n: int, a: str, b: str, at: str, by: str, how: str = "admin") -> None:
    """The admin sets the maps of game `n` (the `admin` procedure, or an override of any other before the game starts)."""
    g = st["games"].setdefault(str(n), {"maps": None, "how": None, "commits": {}, "offer": None, "since": at, "log": []})
    g.update(maps={"a": str(a), "b": str(b)}, how=how, commits={}, offer=None)
    g["log"].append({"at": at, "kind": "set", "maps": [str(a), str(b)], "by": by})


def names(ids) -> dict:
    out = {}
    for m in ids:
        try:
            out[m] = data.map_by_id(m).get("name") or m
        except KeyError:
            out[m] = m
    return out


def public(st: Optional[dict], n_games: int, side: Optional[str] = None) -> Optional[dict]:
    """What anyone may see: the pool, the bans, the maps of the games decided, the step waiting; a blind pick only as "picked" (the viewer's own pick is shown to that player)."""
    if st is None or st["proc"]["type"] in DRAWN_AT_START:                   # (nothing to show: the map is drawn when the game starts, the game shows it)
        return None
    games = {}
    for k, g in st["games"].items():
        done = bool(g.get("maps"))
        games[k] = {"maps": g.get("maps"), "how": g.get("how"), "offer": g.get("offer"), "picked": [] if done else sorted(g.get("commits", {})),
                    "log": list(g.get("log", []))}                       # (a pick's entry gets its map only at the reveal)
        if side in ("a", "b") and not done and side in g.get("commits", {}):
            games[k]["your_pick"] = g["commits"][side]
    steps = {}
    for n in range(1, n_games + 1):
        w = waiting(st, n) if str(n) in st["games"] or n == 1 else None
        if w is not None:
            steps[str(n)] = w
    return {"type": st["proc"]["type"], "proc": st["proc"], "names": names(set(st["pool"]) | set(played(st)) | {b["map"] for b in st["bans"]}), "white": st["white"], "pool": st["pool"], "bans": [{k: v for k, v in b.items() if k != "by_account"} for b in st["bans"]],
            "available": available(st), "played": played(st), "games": games, "steps": steps}
