"""X-back with a Multiplier on the card (BGA): the first X-back gives 1 X token and leaves the card where it is; then only another X-back of that card
(using up the Multiplier, the card goes to slot 1) or Pass (the card goes to slot 1, the Multiplier stays). No second X-back with 5 X tokens. After an
action that was performed, the Multiplier repeats the action only: no X-back (an action and an X-back never mix)."""
import copy

from ark_nova.engine.game import apply, legal_actions
from ark_nova.engine.state import Prompt
from tests.test_action_card_choice import _turn


def _setup(x):
    st = copy.deepcopy(_turn())
    p = st.players[st.prompt.player]
    p.x_tokens = x
    card = p.action_cards[2]
    card.tokens.append("Multiplier")
    return st, p.seat, card.type


def _skip(st, seat, t):
    acts = [a for a in legal_actions(st) if a.kind == "skip_action" and a.args.get("type") == t and not a.args.get("hypnosis")]
    assert len(acts) == 1 and "repeat" not in acts[0].args
    return apply(st, acts[0])


def _card(st, seat, t):
    p = st.players[seat]
    i = next(i for i, c in enumerate(p.action_cards) if c.type == t)
    return i, p.action_cards[i]


def test_first_x_back_waits_for_the_second():
    st, seat, t = _setup(2)
    st = _skip(st, seat, t)
    assert st.players[seat].x_tokens == 3
    assert st.prompt.kind == "choose_action_card" and st.prompt.player == seat and st.prompt.args.get("xback")
    assert sorted(a.kind for a in legal_actions(st)) == ["skip_action", "skip_extra"]          # no action: X-back and action never mix
    i, c = _card(st, seat, t)
    assert i == 2 and c.tokens.count("Multiplier") == 1                                         # the card has not moved yet


def test_second_x_back_uses_the_multiplier():
    st, seat, t = _setup(2)
    st = _skip(_skip(st, seat, t), seat, t)
    assert st.players[seat].x_tokens == 4
    i, c = _card(st, seat, t)
    assert i == 0 and "Multiplier" not in c.tokens
    assert not (st.prompt is not None and st.prompt.args.get("xback"))


def test_pass_keeps_the_multiplier():
    st, seat, t = _setup(2)
    st = _skip(st, seat, t)
    st = apply(st, next(a for a in legal_actions(st) if a.kind == "skip_extra"))
    assert st.players[seat].x_tokens == 3
    i, c = _card(st, seat, t)
    assert i == 0 and c.tokens.count("Multiplier") == 1


def test_no_second_x_back_at_5_x_tokens():
    st, seat, t = _setup(4)
    st = _skip(st, seat, t)
    assert st.players[seat].x_tokens == 5
    assert not (st.prompt is not None and st.prompt.args.get("xback"))                        # the turn goes on at once
    i, c = _card(st, seat, t)
    assert i == 0 and c.tokens.count("Multiplier") == 1                                         # not used, so it stays


def test_no_x_back_in_the_repetition_of_a_performed_action():
    st, seat, t = _setup(2)
    st.prompt = Prompt(kind="choose_action_card", player=seat, args={"only": [t], "optional": True, "repeat": True, "type": t, "carry": {}})
    assert not any(a.kind == "skip_action" for a in legal_actions(st))
    assert any(a.kind == "skip_extra" for a in legal_actions(st))


def test_an_x_back_of_a_determination_action_keeps_the_next_extra_action():
    """The second action of Determination put back for an X token: the turn goes on with what waited behind it (the next extra action), like Pass."""
    st = copy.deepcopy(_turn())
    seat = st.prompt.player
    p = st.players[seat]
    p.x_tokens = 1
    types = [c.type for c in p.action_cards if c.type != "animals"]
    nxt = {"types": ["sponsors"], "optional": True}
    st.prompt = Prompt(kind="choose_action_card", player=seat, args={"only": types, "optional": False, "determination": True, "carry": {"extra": nxt}})
    for move in ([a for a in legal_actions(st) if a.kind == "skip_action" and a.args["type"] == types[0]], [a for a in legal_actions(st) if a.kind == "skip_extra"]):
        after = apply(st, move[0])
        assert after.active_player == seat and after.prompt.kind == "choose_action_card" and after.prompt.args.get("only") == ["sponsors"], move[0]
