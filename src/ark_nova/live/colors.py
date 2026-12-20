"""Player colours (owner 2026-12-20): every account may set a primary and a secondary colour in its profile, from the colours BGA offers (`PALETTE`).

* You always see your own primary colour as yours, even when the opponent has the same primary colour.
* With the same primary colour on both seats the opponent shows in their secondary colour (from each player's own point of view).
* Spectators and casters see the first player in their primary colour; when both primaries are the same, the second player shows in their secondary colour.
  In a series the first player of game 1 stays "the first player" for every viewer without a seat, so the colours do not change from game to game.
Pure functions: `config` is the keeper's config of the table (`colors_0` / `colors_1` = [primary, secondary] frozen when the seat is taken, `tournament.series_first` = account id)."""

PALETTE = ["#30a638", "#1863a5", "#7f4e30", "#000000", "#5a5856", "#ffffff", "#d1c81c", "#b91b1b", "#c028d3", "#cb7b19"]       # green, blue, brown, black, grey, white, yellow, red, purple, orange
NAMES = ["Green", "Blue", "Brown", "Black", "Grey", "White", "Yellow", "Red", "Purple", "Orange"]
DEFAULTS = ["#b91b1b", "#1863a5"]                                                                                          # the colours of a seat without a setting (red, blue)


def clean(primary, secondary) -> tuple[str, str]:
    """The two colours of a profile; raises ValueError for a colour outside the palette or the same colour twice."""
    p, s = str(primary or "").lower(), str(secondary or "").lower()
    if p not in PALETTE or s not in PALETTE:
        raise ValueError("choose a colour from the list")
    if p == s:
        raise ValueError("the primary and the secondary colour must differ")
    return p, s


def _pair(config: dict, seat: int):
    got = (config or {}).get(f"colors_{seat}")
    if isinstance(got, (list, tuple)) and len(got) == 2 and got[0] in PALETTE and got[1] in PALETTE:
        return got[0], got[1]
    return None


def _primary(config: dict, seat: int) -> str:
    pair = _pair(config, seat)
    return pair[0] if pair else DEFAULTS[seat]


def _other_than(taken: str, *wanted: str) -> str:
    for c in (*wanted, *DEFAULTS, *PALETTE):
        if c and c != taken:
            return c
    return DEFAULTS[0]


def _shown(config: dict, seat: int, mine: str) -> str:
    """The colour of the seat `seat` next to a seat that shows `mine`: its primary unless that is the same colour, then its secondary."""
    pair = _pair(config, seat)
    p = pair[0] if pair else DEFAULTS[seat]
    if p != mine:
        return p
    return _other_than(mine, pair[1] if pair else None)


def first_seat(config: dict, accounts: list | None = None) -> int:
    """The seat of the player that spectators see as the first player: seat 0, but in a series the player who went first in game 1."""
    first = ((config or {}).get("tournament") or {}).get("series_first")
    if first is None:
        return 0
    for seat in (0, 1):
        if str((config or {}).get(f"account_{seat}")) == str(first):
            return seat
    return 0


def colors_for(config: dict, viewer: int | None) -> list:
    """The colours of seat 0 and seat 1 as `viewer` (a seat, or None for a spectator / caster) sees them."""
    if viewer in (0, 1):
        mine = _primary(config, viewer)
        out = [None, None]
        out[viewer] = mine
        out[1 - viewer] = _shown(config, 1 - viewer, mine)
        return out
    f = first_seat(config)
    top = _primary(config, f)
    out = [None, None]
    out[f] = top
    out[1 - f] = _shown(config, 1 - f, top)
    return out
