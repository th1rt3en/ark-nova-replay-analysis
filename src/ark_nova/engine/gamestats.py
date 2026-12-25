"""The statistics of a game, kept by the engine while it is played (`GameState.stats`, one dict per player), for the end page of a live game.

They are part of the state, so a move that is taken back takes its numbers back with it, and a game that is played again gives the same numbers. What is counted:

- `turns`, `actions` (per kind of action card chosen), `passes` (an action card put back on slot 1 for an X token);
- `money_gained` / `money_spent` and `x_gained` / `x_used`, counted where the resource changes (every gain goes through `game._gain`, every payment through `spent`);
- `assoc`: the tasks of the Association action (2 reputation, partner zoo, university, project); the partner zoos and universities also count when they come free (conservation bonus, reputation track, map bonus: `association.take_tile`), the 2 reputation of such a bonus does not (it replaces no action), `animals_played`, `animals_released`, `sponsors_played`, `breaks` (triggered);
- `points`: the points of the score (appeal + conservation points) by where they were scored: Animals / Sponsors / Association (= projects) while that kind of action
  is running, the final scoring of the sponsors under `sponsors`, and everything else (build, cards, the break's income, the endgame cards) under `others`. The score at the start
  of the game (-14 and what the map gives at once) is not counted: it is kept apart as `start`, and the sources add up to the score minus `start`.
"""
import copy

from ark_nova.engine import tracks

ACTION_TYPES = ("build", "animals", "association", "sponsors", "cards")
ASSOCIATION_TASKS = ("reputation", "partner", "university", "conservation")
POINT_SOURCES = ("animals", "sponsors", "projects", "others")
_FROM_ACTION = {"animals": "animals", "sponsors": "sponsors", "association": "projects"}


# The rows of the results table that came later (the same numbers as the replay's table, web/js/results.js `countStats`, which reads them from BGA's log;
# `replay/from_record.post_stats` gives them the table's names):
# - `income`: money gained during a break; `kiosk_income`: the kiosks' part of it;
# - `spent_animals` / `spent_buildings` / `spent_donations` / `spent_range` (the folder number paid for a card of the display): parts of `money_spent`;
# - `drawn`: cards that came into the hand from the deck, the discard pile or the unused base projects (kept after a reveal, searched; not the starting hand: 8 cards, 9 on Map 14),
#   not from the display, another hand or the player's own storage; `from_range`: taken from the display within the reputation range (also Sponsor / Animal
#   magnets); `snapped`: snapped from the display, `manual_snaps` the ones of the Cards action, `project_snaps` the ones of a map's bonus space; `bonus_draws`:
#   the cards of T1's bonus space (a card from the deck or the range); `discarded`: discarded from the hand by the Cards action, in a break, by Glide, and the
#   cards a Scavenging puts back (BGA's lines "discards n card(s)");
# - `donations`, `workers_hired`, `advances` (spaces of the break track a player moved the token), `clever` (action cards moved to slot 1 by a Clever);
# - `enclosures` / `kiosks` / `pavilions` / `unique` (buildings placed), `free_twos` (free 2-space enclosures of the map's bonus space);
# - `first`: 1 for the player who played the first turn;
# - `map_cards` / `marketed_points` (maps 1 / 1a, only once a sponsor was marketed with the map's bonus space): these sponsors, and the appeal + conservation they gave.
EXTRA = {"income": 0, "kiosk_income": 0, "spent_animals": 0, "spent_buildings": 0, "spent_donations": 0, "spent_range": 0, "drawn": 0, "from_range": 0, "snapped": 0,
         "manual_snaps": 0, "project_snaps": 0, "bonus_draws": 0, "discarded": 0, "donations": 0, "workers_hired": 0, "advances": 0, "clever": 0, "enclosures": 0,
         "kiosks": 0, "pavilions": 0, "unique": 0, "free_twos": 0, "first": 0}


def blank() -> dict:
    return {"turns": 0, "actions": {t: 0 for t in ACTION_TYPES}, "passes": 0, "money_gained": 0, "money_spent": 0, "x_gained": 0, "x_used": 0,
            "assoc": {t: 0 for t in ASSOCIATION_TASKS}, "animals_played": 0, "animals_released": 0, "sponsors_played": 0, "breaks": 0,
            "points": {s: 0 for s in POINT_SOURCES}, "booked": 0, "start": 0, **EXTRA}


def ensure(state) -> list:
    """The stats of the state (made on first use: a state from before the stats existed has none; a state from before a counter existed gets it at 0)."""
    if len(state.stats) != len(state.players):
        state.stats = [blank() for _ in state.players]
        for st, p in zip(state.stats, state.players):
            st["start"] = tracks.score(p.appeal, p.conservation)      # (the score the game starts with: not part of the sources)
    elif any("first" not in st for st in state.stats):
        for st in state.stats:
            for k, v in EXTRA.items():
                st.setdefault(k, v)
    return state.stats


def final(state) -> list[dict]:
    """The stats with the icon counts of each zoo (what the end screen shows)."""
    out = copy.deepcopy(ensure(state))
    for st, p in zip(out, state.players):
        st["icons"] = {k: v for k, v in sorted(p.icons.items()) if v}
    return out


def count(state, seat: int, key: str, n: int = 1, sub: str | None = None) -> None:
    st = ensure(state)[seat]
    if sub is None:
        st[key] = st.get(key, 0) + n
    else:
        st[key][sub] += n


def map_count(state, seat: int, key: str, n: int = 1) -> None:
    """A row of the map's own statistics (`stats["map"]`, the keys of `replay/mapstats.py`: tower_appeal, harbor_money, income_map, ...)."""
    if n:
        m = ensure(state)[seat].setdefault("map", {})
        m[key] = m.get(key, 0) + n


def marketed(state, seat: int, card: str) -> None:
    """Maps 1 / 1a: a sponsor is played with the Marketing of the map's bonus space (`map_cards`); from now on its points count (`sponsor_points`)."""
    st = ensure(state)[seat]
    if not st.get("map_cards"):                       # (a game that marketed one before the points were counted has the card but no number: it stays without one)
        st["marketed_points"] = 0
    st["map_cards"] = [*(st.get("map_cards") or []), card]


def sponsor_points(state, seat: int, source: str | None, n: int) -> None:
    """The sponsor `source` gave the seat `n` points (1 for an appeal, 1 for a conservation point, as in the replay's `mapstats.sponsor_gain`): `marketed_points` sums
    those of the sponsors marketed with the bonus space of map 1 / 1a, in the whole game: everything the card gives (printed, triggered, Pouch, income, final scoring)."""
    if n and source:
        st = ensure(state)[seat]
        if "marketed_points" in st and source in (st.get("map_cards") or ()):
            st["marketed_points"] += n


SPENT_KINDS = ("animals", "buildings", "donations", "range")


def spent(state, seat: int, n: int, kind: str | None = None) -> None:
    """`n` money was paid (`kind`: on animals, buildings, donations or the folder number of a card of the display; anything else has none)."""
    if n > 0:
        st = ensure(state)[seat]
        st["money_spent"] += n
        if kind is not None:
            st["spent_" + kind] += n


def money(state, seat: int, delta: int) -> None:
    st = ensure(state)[seat]
    st["money_gained" if delta > 0 else "money_spent"] += abs(delta)
    if delta > 0 and in_break(state):
        st["income"] = st.get("income", 0) + delta


def in_break(state) -> bool:
    """The break is the current action of the type "break"."""
    ca = state.current_action
    return ca is not None and ca.get("type") == "break"


def not_income(state, seat: int, n: int) -> None:
    """Money gained in a break that is not income (a mark paid by a card taken from the display)."""
    if n > 0 and in_break(state):
        count(state, seat, "income", -n)


def card_flow(before, after) -> None:
    """After a step: the cards that came into each hand from the deck, the discard pile or the unused base projects count as `drawn` (what came from the display,
    the other player's hand or the player's own storage does not). Counted by comparing the hands, so every way of drawing is covered."""
    from collections import Counter
    if len(before.players) != len(after.players) or getattr(before.phase, "value", before.phase) == "setup":
        return                                                   # (the initial deal is not counted, as in the replay's table)
    display_out = Counter(c for c in before.display if c) - Counter(c for c in after.display if c)
    for seat, (p0, p1) in enumerate(zip(before.players, after.players)):
        new = Counter(p1.hand) - Counter(p0.hand)
        if not new:
            continue
        other = Counter()
        for q0, q1 in zip(before.players, after.players):
            if q0 is not p0:
                other += Counter(q0.hand) - Counter(q1.hand)
        own = (Counter(p0.stored) - Counter(p1.stored)) + (Counter(p0.pouched) - Counter(p1.pouched))
        for k, v in p0.under.items():
            own += Counter(v) - Counter(p1.under.get(k, []))
        n = 0
        for c, k in new.items():
            for _ in range(k):
                for src in (display_out, other, own):
                    if src[c] > 0:
                        src[c] -= 1
                        break
                else:
                    n += 1
        if n:
            ensure(after)[seat]["drawn"] += n


def xtokens(state, seat: int, delta: int) -> None:
    if delta:
        st = ensure(state)[seat]
        st["x_gained" if delta > 0 else "x_used"] += abs(delta)


def source_of(current_action) -> str:
    ca = current_action
    return _FROM_ACTION.get(ca.get("type") if ca else None, "others")


def scores(state) -> list[int]:
    return [tracks.score(p.appeal, p.conservation) for p in state.players]


def book(state, seat: int, source: str, points: int) -> None:
    """Points that were scored at once under `source` (the final scoring): the step's own accounting leaves them out."""
    st = ensure(state)[seat]
    st["points"][source] += points
    st["booked"] += points


def account_points(state, before: list[int], booked_before: list[int], running) -> None:
    """After a step: the change of each score (less what `book` has booked in it) goes to the kind of action that was running (`running`: the action before the step,
    or the one it started)."""
    source = source_of(running or state.current_action)
    for s, st in enumerate(ensure(state)):
        delta = tracks.score(state.players[s].appeal, state.players[s].conservation) - before[s] - (st["booked"] - booked_before[s])
        if delta:
            st["points"][source] += delta
