"""The order of a card's effects in a game played in the page (a fork, the sandbox, live play; `state.played`). Replays follow BGA's log and never come here.

- A building's placement bonuses are resolved with it (owner 2026-12-07): the effects its placement makes (`_put_building`: the placement bonuses, map 8's H, the
  Archaeologist's bonuses, map 13's area bonus) get `focus`, and so does what they lead to (a Store bonus becomes the Store effect, a Marketing bonus plays a sponsor);
  while any effect of a player has `focus`, that player's effect moves are only those of the `focus` effects.
- What resolving an effect leads to is decided first (owner 2026-12-10): every effect that joins the open effects prompt while one of its effects is resolved (`RESOLVES`;
  a conservation gain reaching 2 -> the worker / upgrade choice, reputation -> its track bonus, a worker on map 11 -> the upgrade, a Marketing -> the sponsor's effects)
  gets `focus` too, so it is a view of its own and the other open effects wait (game.apply). Not a card's own effects (a sponsor played by a Marketing: its building
  and gains join the open effects, Okapi Stable's rule above), and only while that same prompt goes on: the effects of a prompt opened after the last one (the rest
  of the action, a break's incomes) start without focus.
- A sponsor that places a building can only be played if the building can be placed (owner 2026-12-07): `can_place_sponsor` (effects.can_play) and, while effects are
  open, no move is offered that leaves a pending sponsor building (not optional) without a place for good (`keeps_buildings`). The one card that may be played without a
  place at that moment is Okapi Stable: its own Marketing (its herbivore icon) may play a sponsor first that makes room (Diversity Researcher: building over water and rock).
"""
import copy
import re

from ark_nova.engine import build_action, card_programs as prog
from ark_nova.engine.actions import Action
from ark_nova.engine.state import Building, played

OPENS_BY_MARKETING = {"S253"}          # Okapi Stable: its own herbivore icon gives a Marketing that may come before its building
RESOLVES = ("choose_effect", "skip_effect", "take_cards", "place_building", "play_animal")          # the moves that resolve (or pass) one of the open effects
MAX_TRIES = 4000                       # (placements looked at by one joint check: a bound, the answer is "no room" past it)


def pending_list(state) -> list | None:
    """The list new effects join: the open effects prompt, or the action's threshold list (bonuses.defer)."""
    if state.prompt is not None and state.prompt.kind == "effects":
        return state.prompt.args["pending"]
    if state.current_action is not None:
        return state.current_action.setdefault("threshold", [])
    return None


class _Seen(set):
    """The ids of the effects pending at one moment, holding the effects themselves: an effect resolved meanwhile stays alive, so a new effect can never get its id
    (CPython reuses the address of a freed dict) and be taken for an old one by `tag_new`."""


def ids(state) -> set:
    lst = list(pending_list(state) or [])
    seen = _Seen(id(e) for e in lst)
    seen.refs = lst
    return seen


CARD_KEY = re.compile(r"^[ASPF]\d{3}")


def tag_new(state, before: set, cards: bool = True) -> None:
    """Every effect that joined since `before` (ids) gets `focus`; with `cards` False not the effects of a card (`source` a card key: a sponsor played by a Marketing
    and its building join the open effects, owner 2026-12-07: Okapi Stable and the marketed building in any order)."""
    if not played(state.config):
        return
    lists = []
    if state.prompt is not None and state.prompt.kind == "effects":
        lists.append(state.prompt.args["pending"])
    if state.current_action is not None and state.current_action.get("threshold"):
        lists.append(state.current_action["threshold"])
    for lst in lists:
        for e in lst:
            if id(e) not in before and (cards or not CARD_KEY.match(str(e.get("source", "")))):
                e["focus"] = True


def focus_filter(state, acts: list) -> list:
    """While a player has `focus` effects, their effect moves are only those of the `focus` effects (free actions and the other seat are not held up)."""
    pr = state.prompt
    if not played(state.config) or pr is None or pr.kind != "effects":
        return acts
    pending = pr.args.get("pending") or []
    focus = {i for i, e in enumerate(pending) if e.get("focus")}
    if not focus:
        return acts
    seats = {pending[i].get("player", pr.player) for i in focus}
    builds = [pending[i] for i in focus if pending[i]["kind"] == "build"]
    takes = [pending[i] for i in focus if pending[i]["kind"] == "take"]

    def keep(a) -> bool:
        if a.player not in seats:
            return True
        if a.kind in ("choose_effect", "skip_effect", "play_animal"):          # (play_animal: map T2's placement bonus, bonus_animal.py)
            return a.args.get("index") in focus
        if a.kind == "place_building":
            return any(a.args.get("type") in e.get("types", [e["type"]]) and bool(e["rules"].get("reposition")) == bool(a.args.get("move")) for e in builds)
        if a.kind == "take_cards":
            return any(bool(e.get("snap")) == (a.args.get("mode") == "snap") for e in takes)
        if a.kind == "go_extra":
            return False
        return True                                                   # (free actions: tokens, the Harbor's sale, unstore, Undo / Restart)
    return [a for a in acts if keep(a)]


# ---- a sponsor's building must have a place -------------------------------------------------------------------------------------------------

def _sponsor_builds(state, seat: int) -> list:
    """The pending buildings of sponsors that must be placed (not optional) of `seat`."""
    pr = state.prompt
    if pr is None or pr.kind != "effects":
        return []
    return [e for e in pr.args.get("pending") or [] if e["kind"] == "build" and not e.get("optional") and str(e.get("source", "")).startswith("S")
            and e.get("player", pr.player) == seat and not e["rules"].get("reposition") and not e.get("placeback")]


def _fits_together(state, seat: int, builds: list, tries: list) -> bool:
    """All of `builds` can be placed one after the other (in this order; the caller tries the orders it needs). Placements change only the player's buildings."""
    from ark_nova.engine.effects import build_options
    if not builds:
        return True
    p = state.players[seat]
    e, rest = builds[0], builds[1:]
    for t in e.get("types", [e["type"]]):
        for x, y, k in build_options(state, seat, t, e["rules"]):
            tries[0] += 1
            if tries[0] > MAX_TRIES:
                return False
            if not rest:
                return True
            p.buildings.append(Building(id=-1 - len(p.buildings), type=t, x=x, y=y, rotation=k))
            try:
                ok = _fits_together(state, seat, rest, tries)
            finally:
                p.buildings.pop()
            if ok:
                return True
    return False


def all_fit(state, seat: int, builds: list) -> bool:
    """Every building of `builds` has a place, all of them together, in some order."""
    from itertools import permutations
    if not builds:
        return True
    from ark_nova.engine.effects import build_options
    tries = [0]
    room = {id(e): sum(len(build_options(state, seat, t, e["rules"])) for t in e.get("types", [e["type"]])) for e in builds}
    if any(n == 0 for n in room.values()):
        return False                                                  # (one of them has no place even alone)
    tight = sorted(builds, key=lambda e: room[id(e)])                 # (the building with the fewest places first: the search finds a joint fit long before MAX_TRIES)
    orders = [tuple(tight)] + [o for o in permutations(builds) if list(o) != tight] if len(builds) <= 3 else [tuple(tight)]
    return any(_fits_together(state, seat, list(o), tries) for o in orders)


def _marketing_opens(state, seat: int, builds: list, cube: str) -> bool:
    """A Marketing of `cube` (Okapi Stable) still to come can play a sponsor after which every one of `builds` has a place (the marketed sponsor's own building with them)."""
    from ark_nova.engine import animal_abilities, game
    for m in animal_abilities._marketing_options(state, seat, {"cube": cube}, without=(cube,)):          # (never the card itself: revealed and without room it would ask the same question for ever)
        sim = copy.deepcopy(state)
        if m not in sim.players[seat].hand:
            continue
        more = game.play_sponsor_outside_action(sim, seat, m)
        theirs = [e for e in more if e["kind"] == "build" and not e.get("optional")]
        if all_fit(sim, seat, list(builds) + theirs):
            return True
    return False


def keeps_buildings(state, seat: int) -> bool:
    """Every pending sponsor building of `seat` that must be placed can still be placed: now, all together, or (Okapi Stable) after its own Marketing plays a sponsor
    that makes room."""
    builds = _sponsor_builds(state, seat)
    if not builds or all_fit(state, seat, builds):
        return True
    pending = state.prompt.args.get("pending") or []
    for e in pending:
        if e["kind"] == "marketing" and e.get("cube") in OPENS_BY_MARKETING and e.get("player", state.prompt.player) == seat and any(b.get("source") == e["cube"] for b in builds):
            if _marketing_opens(state, seat, builds, e["cube"]):
                return True
    return False


def can_place_sponsor(state, seat: int, key: str, t: str, rules: dict, from_display: bool = False) -> bool:
    """A building sponsor may be played: its building has a place together with the sponsor buildings already pending, or (Okapi Stable) its own Marketing can make room."""
    me = {"kind": "build", "source": key, "type": t, "rules": rules, "optional": False, "player": seat}
    pending = _sponsor_builds(state, seat)
    if all_fit(state, seat, pending + [me]):
        return True
    if key not in OPENS_BY_MARKETING:
        return False
    sim = copy.deepcopy(state)                                         # Okapi Stable in the zoo (its herbivore icon counts for the requirements of the sponsor to market)
    p = sim.players[seat]
    if from_display and key in sim.display:
        p.money -= sim.display.index(key) + 1
        sim.display[sim.display.index(key)] = None
    elif key in p.hand:
        p.hand.remove(key)
    p.sponsors.append(key)
    return _marketing_opens(sim, seat, pending + [me], key)


def guard(state, acts: list, apply_fn) -> list:
    """While a sponsor building is pending, the effect moves of its player that would leave it without a place for good are not offered (a game played in the page)."""
    pr = state.prompt
    if not played(state.config) or pr is None or pr.kind != "effects":
        return acts
    seats = {e.get("player", pr.player) for e in pr.args.get("pending") or [] if e["kind"] == "build"}
    seats = {s for s in seats if _sponsor_builds(state, s)}
    if not seats:
        return acts
    out = []
    for a in acts:
        if a.player not in seats or a.kind not in ("place_building", "choose_effect", "skip_effect", "take_cards", "go_extra"):
            out.append(a)
            continue
        if a.kind == "place_building":
            p = state.players[a.player]
            p.buildings.append(Building(id=-999, type=a.args["type"], x=int(a.args["x"]), y=int(a.args["y"]), rotation=int(a.args["rotation"])))
            try:
                rest = list(_sponsor_builds(state, a.player))
                placed = next((e for e in rest if a.args["type"] in e.get("types", [e["type"]])), None)          # (the building this move places, if it is one of them)
                if placed is not None:
                    rest.remove(placed)
                ok = all_fit(state, a.player, rest) if rest else True
                if not ok:
                    ok = _okapi_may_wait(state, a.player, rest)
            finally:
                p.buildings.pop()
            if ok:
                out.append(a)
            continue
        if a.kind == "choose_effect" or a.kind == "skip_effect":
            e = (pr.args.get("pending") or [None])[a.args.get("index", -1)] if isinstance(a.args.get("index"), int) else None
            if e is None or e["kind"] not in ("marketing", "build"):
                out.append(a)                                          # (other effects add nothing to the map)
                continue
            try:
                new = apply_fn(state, a)
            except Exception:                                          # noqa: BLE001 (an illegal move is refused by apply anyway)
                out.append(a)
                continue
            if new.prompt is None or new.prompt.kind != "effects" or keeps_buildings(new, a.player):
                out.append(a)
            continue
        out.append(a)
    return out


def _okapi_may_wait(state, seat: int, rest: list) -> bool:
    pending = state.prompt.args.get("pending") or []
    for e in pending:
        if e["kind"] == "marketing" and e.get("cube") in OPENS_BY_MARKETING and e.get("player", state.prompt.player) == seat and any(b.get("source") == e["cube"] for b in rest):
            if _marketing_opens(state, seat, rest, e["cube"]):
                return True
    return False
