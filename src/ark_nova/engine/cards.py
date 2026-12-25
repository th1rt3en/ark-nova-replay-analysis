"""Card predicates and deck operations shared by the engine and the log parser."""
from typing import Optional

from ark_nova import data
from ark_nova.engine import recorder

# Search conditions: ("tag", "reptile") | ("sponsor", None) | ("person", None) | ("animal", None) | ("project", None)
Condition = tuple[str, Optional[str]]


def matches(cond: Condition, key: str) -> bool:
    card = data.cards_by_key()[key]
    kind, arg = cond
    if kind == "tag":                       # animals and sponsors carry icon tags (projects do not)
        return card["card_type"] in ("animal", "sponsor") and (arg in card.get("tags", []) or arg in ((card.get("variants") or {}).get("marine_worlds") or {}).get("tags", []))      # (Sea Turtle Tank: a sea animal in Marine Worlds)
    if kind == "sponsor":
        return card["card_type"] == "sponsor"
    if kind == "person":
        return card["card_type"] == "sponsor" and card.get("type") == "HUMAN"
    if kind == "animal":
        return card["card_type"] == "animal"
    if kind == "project":
        return card["card_type"] == "project"
    raise ValueError(cond)


def settled_discard(state, rng) -> list:
    """The discard pile in the order it is taken from, top first, in a fork (`state.discard_order` set): the cards of the fixed order still in the pile keep their order, every card discarded
    since (in `main_discard`, not in the order yet) goes to a random place of it, one after another in the order they were discarded (`rng` moves). The state is not changed. Elsewhere
    (`discard_order` None) the pile shuffled with `rng`, as the rules say."""
    if state.discard_order is None:
        pile = list(state.main_discard)
        rng.shuffle(pile)
        return pile
    present = set(state.main_discard)
    order = [c for c in state.discard_order if c in present]
    placed = set(order)
    for c in state.main_discard:
        if c not in placed:
            order.insert(rng.randbelow(len(order) + 1), c)
            placed.add(c)
    return order


def settle_discard(state):
    """A fork: puts the cards discarded since the last read into the fixed order (`settled_discard`) and returns the pile top first; the random state moves. Elsewhere it returns
    the pile shuffled (and the random state moves the same way as before)."""
    from ark_nova.engine.rng import Rng
    rng = Rng(state.rng)
    pile = settled_discard(state, rng)
    state.rng = rng.state
    if state.discard_order is not None:
        state.discard_order = list(pile)
    return pile


def take_discard(state, n: int) -> list:
    """The top `n` cards of the discard pile (Scavenging): shuffled first, or in a fork taken from the top of its fixed order. They leave `main_discard`."""
    pile = settle_discard(state)
    drawn = pile[:n]
    if state.discard_order is None:
        state.main_discard = pile[n:]                                # (the rest stays shuffled, as it always did: the next shuffle starts from this order)
        return drawn
    for c in drawn:
        state.main_discard.remove(c)
    state.discard_order = pile[n:]
    return drawn


def ensure_main_deck(state, need: int) -> None:
    """The draw pile has to hold `need` cards: when it does not, the discard pile is shuffled and goes under what is left (the rule for an empty draw pile); in a fork it goes there
    in its fixed order (`settled_discard`). It moves the random state, so a move that does it cannot be taken back."""
    if len(state.main_deck) >= need or not state.main_discard:
        return
    pile = settle_discard(state)
    state.main_discard = []
    if state.discard_order is not None:
        state.discard_order = []
    state.main_deck = state.main_deck + pile


def peek_main_deck(state, n: int) -> list:
    """The top `n` cards of the draw pile as they will be when they are drawn: `ensure_main_deck` puts the discard pile under what is left with the same random state,
    so the preview is the same (and the state is not changed). The legal moves of an effect that looks at the top cards have to be listed from this."""
    if len(state.main_deck) >= n or not state.main_discard:
        return state.main_deck[:n]
    from ark_nova.engine.rng import Rng
    return (state.main_deck + settled_discard(state, Rng(state.rng)))[:n]


def search_deck(deck: list[str], cond: Condition) -> Optional[str]:
    """Remove and return the first card of `deck` (top first) that satisfies `cond`; everything else keeps its order."""
    for i, key in enumerate(deck):
        if matches(cond, key):
            recorder.searched(deck, lambda k: matches(cond, k), key)
            return deck.pop(i)
    return None
