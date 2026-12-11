"""Commercial Harbor (maps 4 / 4a): a card is sold only during the player's own turn. The turn is not over when the action card is back on slot 1 (the
engine already passes it on): until the next player acts the sale is still possible (BGA: 27 of the 35 sales of the sample logs). A break is nobody's
turn: no sale during it, before it starts or after it (BGA: none of the 35), except by the player whose turn triggered it, at that turn's Confirm
(BGA keeps the Sell button there; the fork has already started the break, its page offers the sale in the Confirm gate only)."""
import copy
from pathlib import Path

import pytest

from ark_nova.engine.game import apply, harbor_ready, legal_actions
from ark_nova.engine.state import Prompt
from ark_nova.parser import parse_log
from ark_nova.replay.builder import build_replay
from ark_nova.replay.config import game_from_log

LOG = Path("log_examples/941298700.json")          # both players on map 4a


@pytest.fixture(scope="module")
def harbor_state():
    if not LOG.exists():
        pytest.skip("log_examples/941298700.json is not in this checkout")
    parsed = parse_log(str(LOG))
    setup, cfg, seed = game_from_log(parsed)
    for st in build_replay(parsed, setup, cfg, seed).turn_snapshots:
        if st.prompt is not None and st.prompt.kind == "choose_action_card" and harbor_ready(st, st.active_player):
            return st                              # the replay's own state: it passes the turn at once (`turn_window`); forks wait at `confirm_turn` like live play (last test, tests/test_fork_confirm.py)
    pytest.skip("no position with a connected harbor")


def _sells(st, seat):
    return any(a.kind == "harbor_sell" and a.player == seat for a in legal_actions(st))


def _ended(st):
    """The turn of the active player has just ended: the next player has not acted yet."""
    st = copy.deepcopy(st)
    me = st.active_player
    st.active_player = 1 - me
    st.turn += 1
    st.prompt = Prompt(kind="choose_action_card", player=1 - me)
    st.players[me].flags["turn_window"] = 1
    return st, me


def test_own_turn_sells(harbor_state):
    assert _sells(harbor_state, harbor_state.active_player)


def test_after_the_action_card_went_back(harbor_state):
    st, me = _ended(harbor_state)
    assert _sells(st, me)                           # still the player's turn (the replay's window; a fork waits at its Confirm instead)
    nxt = next(a for a in legal_actions(st) if a.kind == "choose_action_card" and a.player == 1 - me)
    assert not _sells(apply(st, nxt), me)            # the next player has acted: over


def test_once_a_turn(harbor_state):
    st, me = _ended(harbor_state)
    st.players[me].flags["harbor_turn"] = st.turn - 1
    assert not _sells(st, me)


def test_break_only_the_player_who_triggered_it(harbor_state):
    st, me = _ended(harbor_state)
    st.current_action = {"seat": me, "type": "break", "strength": 0}           # the turn of `me` triggered the break
    assert harbor_ready(st, me)                                                # (the turn's Confirm, before the break: BGA too)
    assert not harbor_ready(st, 1 - me)                                        # the other player: a break is nobody's turn
    st.players[me].flags.pop("turn_window")
    assert not harbor_ready(st, me)
    st, me = _ended(harbor_state)
    st.prompt = Prompt(kind="break_window", player=me)
    assert harbor_ready(st, me) and not harbor_ready(st, 1 - me)
    st.prompt = Prompt(kind="choose_action_card", player=1 - me)
    st.players[me].flags["post_break"] = 1                                     # the break is over, the next player has not acted yet
    assert not harbor_ready(st, me)
    st, me = _ended(harbor_state)
    st.config.confirm_turns = True                                             # live play: the turn waits at its Confirm before the break, the player is still the active one
    st.current_action = {"seat": me, "type": "break", "strength": 0}
    assert not harbor_ready(st, me)
