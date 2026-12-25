"""The standings of a group or a league (docs/tournament_revamp_plan.md section 9, work package T4). Pure: the service hands in the results of the finished series
(`MatchService.standings`); standings are always computed from the results, never stored, so an override changes them at once.

A result: {"a": account, "b": account, "ga": game wins of a, "gb": game wins of b (a head start not counted), "winner": "a" | "b" | "draw", "per_game": the series scores per game}.

Points (`points` of the config): `series` = a series win 1, a draw 0.5, a loss 0; `games` = one point per game won (the Bo2 leagues); `auto` = per game for a series that
scores per game (its format), else per series.

The tiebreaker chain is applied after the points, in order:
- `series_wins`, `game_diff` (game wins - game losses, "the game record"), `game_wins`: the whole table's numbers.
- `h2h`: the points of the series among the tied players only, when every pair of them has met ("if applicable"); recursive: a smaller block that is still tied starts the
  chain again (its own mini table can split it).
- `sb_series`: Sonneborn-Berger on series: the points of every opponent you beat, half of the ones you drew with.
- `sb_game`: Sonneborn-Berger per game: an opponent's points for every game you won against them (oct_26: 1-1 counts once, 2-0 twice).
- `buchholz`: the points of every opponent you played (for a later Swiss format).
- `tiebreak_match`: the series of the tiebreak stage among the tied players (a mini table of their own); until they are played the place stays open (the chain stops there,
  the block is `pending`), so the criteria after it never decide before the match.
- `coin`: a coin flip drawn with the stage (a secret of the stage document, the same every time the table is computed).

Every row says which criterion decided its place (`decided_by`: "points", a tiebreaker, or None when it is still tied: `tied`).
"""
import hashlib
from typing import Optional

TIEBREAKERS = ("series_wins", "game_diff", "game_wins", "h2h", "sb_series", "sb_game", "buchholz", "tiebreak_match", "coin")
POINTS = ("auto", "series", "games")
DEFAULT = {"points": "auto", "tiebreakers": ["series_wins", "game_diff", "h2h", "sb_series"]}
TABLE_TYPES = ("round_robin", "league")


class StandingsError(ValueError):
    def __init__(self, code: str, message: str, players: Optional[list] = None):
        super().__init__(message)
        self.code, self.message, self.players = code, message, players or []


def check_config(raw) -> dict:
    """{"points": auto | series | games, "tiebreakers": [...]} of a table stage, normalized (missing = the defaults)."""
    if raw is None:
        return {"points": DEFAULT["points"], "tiebreakers": list(DEFAULT["tiebreakers"])}
    if not isinstance(raw, dict) or set(raw) - {"points", "tiebreakers"}:
        raise StandingsError("bad_standings", 'standings is {"points": "auto" | "series" | "games", "tiebreakers": [...]}.')
    points = raw.get("points", DEFAULT["points"])
    if points not in POINTS:
        raise StandingsError("bad_standings", f"points is one of {', '.join(POINTS)}.")
    chain = raw.get("tiebreakers", DEFAULT["tiebreakers"])
    if not isinstance(chain, list) or len(chain) > len(TIEBREAKERS) or any(c not in TIEBREAKERS for c in chain):
        raise StandingsError("bad_standings", f"tiebreakers is a list of {', '.join(TIEBREAKERS)}.")
    if len(set(chain)) != len(chain):
        raise StandingsError("bad_standings", "A tiebreaker is listed twice.")
    if "coin" in chain and chain[-1] != "coin":
        raise StandingsError("bad_standings", "The coin flip decides everything: it can only be the last tiebreaker.")
    return {"points": points, "tiebreakers": list(chain)}


def _points_of(res: dict, side: str, mode: str) -> float:
    mine = res["ga"] if side == "a" else res["gb"]
    if mode == "games" or (mode == "auto" and res.get("per_game")):
        return float(mine)
    w = res["winner"]
    return 1.0 if w == side else 0.5 if w == "draw" else 0.0


def _num(x: float):
    return int(x) if float(x).is_integer() else round(x, 2)


def _coin(seed, account: str) -> int:
    return int.from_bytes(hashlib.sha256(f"{seed}:{account}".encode()).digest()[:8], "big")


def _mini(group: list, results: list, mode: str) -> Optional[dict]:
    """The points among `group` from `results`, or None when a pair of them has not met."""
    inside = set(group)
    met, pts = set(), {p: 0.0 for p in group}
    for r in results:
        if r["a"] in inside and r["b"] in inside:
            met.add(frozenset((r["a"], r["b"])))
            pts[r["a"]] += _points_of(r, "a", mode)
            pts[r["b"]] += _points_of(r, "b", mode)
    n = len(group)
    return pts if len(met) == n * (n - 1) // 2 else None


def table(players: list, results: list, cfg: Optional[dict] = None, complete: bool = False, tiebreaks: tuple = (), coin_seed=None) -> dict:
    """The standings of `players` (accounts) from `results` (the counted series among them). `tiebreaks` = the results of the tiebreak stage's series;
    A result that is `partial` (a series of which only some games are played) gives its games and, where the points count per game, its points at once; the series itself
    (played, won, drawn, lost) and every tiebreaker between players wait until it is over (owner 2026-12-25).
    `complete` = every series of the table has ended (only then is a tie at the end reported as needing a tiebreak match)."""
    cfg = check_config(cfg)
    mode, chain = cfg["points"], ["points"] + cfg["tiebreakers"]
    st = {p: {"account": p, "played": 0, "won": 0, "drawn": 0, "lost": 0, "game_wins": 0, "game_losses": 0, "points": 0.0} for p in players}
    opp = {p: [] for p in players}                                          # (opponent, my result share, my game wins) per series
    full = {p: 0.0 for p in players}                                        # (the points of the finished series: what the tiebreakers count with)
    for r in results:
        if r["a"] not in st or r["b"] not in st:
            continue
        for side, me, them in (("a", r["a"], r["b"]), ("b", r["b"], r["a"])):
            row = st[me]
            mine, theirs = (r["ga"], r["gb"]) if side == "a" else (r["gb"], r["ga"])
            if r.get("partial") and not (mode == "games" or (mode == "auto" and r.get("per_game"))):
                continue
            row["game_wins"] += mine
            row["game_losses"] += theirs
            row["points"] += _points_of(r, side, mode)
            if r.get("partial"):
                continue
            full[me] += _points_of(r, side, mode)
            row["played"] += 1
            share = 1.0 if r["winner"] == side else 0.5 if r["winner"] == "draw" else 0.0
            row["won" if share == 1.0 else "drawn" if share == 0.5 else "lost"] += 1
            opp[me].append((them, share, mine))
    for p, row in st.items():
        row["series_wins"] = row["won"]
        row["game_diff"] = row["game_wins"] - row["game_losses"]
        row["sb_series"] = sum(share * full[o] for o, share, _ in opp[p])
        row["sb_game"] = sum(g * full[o] for o, _, g in opp[p])
        row["buchholz"] = sum(full[o] for o, _, _ in opp[p])

    over = [r for r in results if not r.get("partial")]

    def key(c: str, group: list):
        """member -> value for the criterion (higher is better); None = not applicable here; "pending" = a tiebreak match still to play."""
        if c in ("points", "series_wins", "game_diff", "game_wins", "sb_series", "sb_game", "buchholz"):
            return {p: st[p][c] for p in group}
        if c == "h2h":
            return _mini(group, over, mode)
        if c == "tiebreak_match":
            got = _mini(group, list(tiebreaks), "series")
            return got if got is not None else "pending"
        if c == "coin":
            return {p: _coin(coin_seed, p) for p in group} if coin_seed is not None else None
        return None

    def order(group: list) -> list:
        """-> [(block, decided_by, pending)] best first."""
        if len(group) == 1:
            return [(group, None, False)]
        for c in chain:
            keys = key(c, group)
            if keys == "pending":
                return [(sorted(group, key=lambda p: players.index(p)), None, True)]
            if keys is None:
                continue
            values = sorted(set(keys.values()), reverse=True)
            if len(values) == 1:
                continue
            out = []
            for v in values:
                for block, by, pending in order([p for p in group if keys[p] == v]):
                    out.append((block, by or c, pending))
            return out
        return [(sorted(group, key=lambda p: players.index(p)), None, False)]

    rows, needs, place = [], [], 1
    for block, by, pending in order(list(players)):
        tied = len(block) > 1
        for p in block:
            rows.append({**{k: _num(v) if isinstance(v, float) else v for k, v in st[p].items()}, "rank": place, "decided_by": None if tied else (by or "points"), "tied": tied,
                         **({"pending": "tiebreak_match"} if tied and pending and complete else {})})          # (said only once the table is complete)
        if tied and pending and complete:
            needs.append(list(block))
        place += len(block)
    return {"points": mode, "tiebreakers": cfg["tiebreakers"], "complete": complete, "rows": rows, "tiebreak_needed": needs}


def take(tbl: dict, ranks: list) -> list:
    """The accounts at `ranks` (1-based places) of a finished table, in that order. Refused while the table is still being played or a needed place is shared."""
    if not tbl["complete"]:
        raise StandingsError("not_complete", "The stage before has series still to play.")
    rows = tbl["rows"]
    out = []
    for r in ranks:
        if r > len(rows):
            raise StandingsError("too_few", f"The table has only {len(rows)} places, not {r}.")
        row = rows[r - 1]
        if row["tied"]:
            block = [x["account"] for x in rows if x["rank"] == row["rank"]]
            raise StandingsError("tied", f"Place {r} is shared ({len(block)} players are tied)" + (": a tiebreak match decides it." if row.get("pending") else ": an admin decides it."), block)
        out.append(row["account"])
    return out
