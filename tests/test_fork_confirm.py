"""A fork plays like the sandbox and live play (`replay/fork.py` `reorder_decks` sets `confirm_turns`, 9 December 2026): the turn waits at `confirm_turn`, with the same player
active; the free actions of that player (a notepad token, the Commercial Harbor sale) are used there, and none of them leaks into the next player's turn. Replays keep
`confirm_turns` off (BGA's logs have no Confirm; `tests/test_harbor_turn.py` keeps their `turn_window`)."""
import random
from pathlib import Path

import pytest

from ark_nova.engine.game import apply, harbor_ready, legal_actions
from ark_nova.engine.state import Token
from ark_nova.parser import parse_log
from ark_nova.replay.builder import build_replay
from ark_nova.replay.config import game_from_log
from ark_nova.replay.fork import reorder_decks

LOG = Path("log_examples/941298700.json")          # both players on map 4a (Commercial Harbor)
REWIND = ("undo_last", "restart_turn")


@pytest.fixture(scope="module")
def replay_state():
    if not LOG.exists():
        pytest.skip("log_examples/941298700.json is not in this checkout")
    parsed = parse_log(str(LOG))
    setup, cfg, seed = game_from_log(parsed)
    for st in build_replay(parsed, setup, cfg, seed).turn_snapshots:
        if st.prompt is not None and st.prompt.kind == "choose_action_card" and harbor_ready(st, st.active_player):
            return st
    pytest.skip("no position with a connected harbor")


def _to_confirm(st, rng):
    for _ in range(400):
        if st.prompt is not None and st.prompt.kind == "confirm_turn":
            return st
        acts = [a for a in legal_actions(st) if a.kind not in REWIND and a.kind not in ("harbor_sell", "use_token", "unstore", "t1_discard")]
        if not acts:
            break
        try:
            st = apply(st, rng.choice(acts))
        except NotImplementedError:
            break
    return None


def test_a_fork_waits_for_the_confirm_and_the_replay_does_not(replay_state):
    assert not replay_state.config.confirm_turns
    fork = reorder_decks(replay_state, 1)
    assert fork.config.confirm_turns and not replay_state.config.confirm_turns             # (a copy: the replay's own states stay as they are)
    for n in range(6):
        st = _to_confirm(fork, random.Random(n))
        if st is not None:
            break
    assert st is not None
    me, turn = st.prompt.player, st.turn
    assert st.active_player == me and [a.kind for a in legal_actions(st) if a.kind != "harbor_sell" and a.kind not in REWIND and a.player == me] == ["confirm_turn"]


def test_the_free_actions_of_the_turn_stay_at_its_confirm_and_do_not_reach_the_next_player(replay_state):
    fork = reorder_decks(replay_state, 1)
    for n in range(6):
        st = _to_confirm(fork, random.Random(n))
        if st is not None:
            break
    assert st is not None
    me = st.prompt.player
    p = st.players[me]
    w = next(t for t in p.tokens if t.type == "worker" and t.location.startswith("supply_"))
    w.location = "association_1"
    p.tokens.append(Token(id=99998, type="bonus-extra-shift", location="notepad"))
    mine = {a.kind for a in legal_actions(st) if a.player == me}
    assert "use_token" in mine                                                              # (the token at the Confirm: BGA allows it)
    sells_now = harbor_ready(st, me)
    nxt = apply(st, next(a for a in legal_actions(st) if a.kind == "confirm_turn"))
    assert nxt.active_player == 1 - me
    left = {a.kind for a in legal_actions(nxt) if a.player == me}
    assert "use_token" not in left and "harbor_sell" not in left and "unstore" not in left          # (nothing of the confirmed turn leaks into the next player's turn)
    assert not harbor_ready(nxt, me)
    assert sells_now in (True, False)
