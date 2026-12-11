"""Map 11 (Caves): several stored cards are taken back into the hand in one move (`unstore` with `cards`, owner 2026-12-10; BGA's pUnstoreCard carries a list too).
`legal_actions` offers one move per card; `replay/fork.py is_legal` accepts the list when every card alone is legal (the copies the storage holds)."""
import pytest

from ark_nova.engine import game
from ark_nova.engine.actions import Action
from ark_nova.engine.game import IllegalAction
from ark_nova.engine.state import GameConfig, SeedSpec
from ark_nova.live import bgalog
from ark_nova.replay import fork


def _turn_with_stored(n=2):
    st = game.start_game(GameConfig(marine_worlds=True, confirm_turns=True, player_ids=["1", "2"], maps=["11", "4"], base_projects=["P101", "P102", "P103"]), SeedSpec(tail_seed=7))
    while st.prompt.kind != "choose_action_card":
        st = game.apply(st, game.legal_actions(st)[0])
    p = st.players[st.prompt.player]
    for _ in range(n):
        p.stored.append(p.hand.pop(0))
    return st, p.seat


def test_several_stored_cards_come_back_in_one_move():
    st, seat = _turn_with_stored(3)
    keys = list(st.players[seat].stored[:2])
    act = Action(seat, "unstore", {"cards": keys})
    assert fork.is_legal(st, act)
    new = game.apply(st, act)
    assert new.players[seat].stored == st.players[seat].stored[2:] and new.players[seat].hand[-2:] == keys
    assert new.prompt.kind == st.prompt.kind                                          # (a free action: the decision is still the same one)


def test_a_card_that_is_not_stored_is_refused():
    st, seat = _turn_with_stored(2)
    stored = st.players[seat].stored
    for cards in ([stored[0], stored[0]] if stored[0] != stored[1] else [stored[0]] * 3, [stored[0], st.players[seat].hand[0]], []):
        act = Action(seat, "unstore", {"cards": cards})
        assert not fork.is_legal(st, act)
        with pytest.raises(IllegalAction):
            game.apply(st, act)
    assert not fork.is_legal(st, Action(1 - seat, "unstore", {"cards": [stored[0]]}))          # (the other seat's turn: no window)


def test_the_log_line_names_the_cards_for_the_owner_only():
    st, seat = _turn_with_stored(2)
    keys = list(st.players[seat].stored)
    act = Action(seat, "unstore", {"cards": keys})
    t = bgalog.texts(st, act, game.apply(st, act), ["Ann", "Bob"] if seat == 0 else ["Bob", "Ann"])
    assert t[str(seat)].startswith("You take ") and t[str(seat)].endswith(" back into your hand (Map 11 Effect)")
    assert t[str(1 - seat)] == t["spectator"] == "Ann takes 2 stored cards back into their hand (Map 11 Effect)"
    one = Action(seat, "unstore", {"card": keys[0]})
    assert game.apply(st, one).players[seat].hand[-1] == keys[0]
    assert bgalog.texts(st, one, game.apply(st, one), ["Ann", "Bob"] if seat == 0 else ["Bob", "Ann"])["spectator"] == "Ann takes 1 stored card back into their hand (Map 11 Effect)"


def test_the_fork_plays_the_move():
    st, seat = _turn_with_stored(2)
    out = fork.play(st.to_dict(), {"player": seat, "kind": "unstore", "args": {"cards": list(st.players[seat].stored)}}, ["Ann", "Bob"])
    assert not out["engine_state"]["players"][seat]["stored"]
