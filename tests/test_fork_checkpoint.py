"""Undo / Restart can never be missing in a fork's first turn, and an Animals action with no animal to play can always be left (owner 2026-12-15, 963140897 #401.3):
- `replay/fork.py fork_checkpoint`: the fork point is a checkpoint (a replay's states carry none, `turns.track` makes one only when a turn begins);
- `engine/animals_action.legal` / `game.legal_actions`: in a game played in the page the Animals action must play an animal and is taken back with Undo / Restart, but
  when the turn cannot be taken back the player may end the action (a safety net: never a prompt without a move)."""
import json
from pathlib import Path

import pytest

from ark_nova.engine.game import apply, legal_actions
from ark_nova.replay import fork as forking
from ark_nova.replay.view import build_replay_view
from ark_nova.storage.index import TableRecord

LOG = Path(__file__).resolve().parents[1] / "log_examples" / "963140897.json"


@pytest.fixture(scope="module")
def fork_point():
    if not LOG.exists():
        pytest.skip("sample log not present")
    view, states = build_replay_view(json.loads(LOG.read_text(encoding="utf8")), TableRecord(963140897, "x.json"), with_states=True)
    step = forking.step_of_move(view["steps"], "401.3")
    assert states[step].checkpoint is None                                         # (the replay's own state)
    return forking.reorder_decks(states[step], forking.FIRST_SEED)


def _to_animals_play(st):
    st = apply(st, next(a for a in legal_actions(st) if a.kind == "choose_action_card" and a.args.get("type") == "animals"))
    for _ in range(6):
        if st.prompt.kind == "animals_play":
            return st
        acts = legal_actions(st)
        st = apply(st, next((a for a in acts if a.kind == "skip_effect"), acts[0]))          # (the reputation bonus is passed)
    raise AssertionError("no Animals prompt")


def test_the_fork_point_is_a_checkpoint(fork_point):
    assert fork_point.checkpoint is not None and fork_point.checkpoint["actions"] == []
    assert fork_point.prompt.kind == "choose_action_card"


def test_an_animals_action_with_nothing_to_play_can_be_taken_back(fork_point):
    st = _to_animals_play(fork_point)
    kinds = {a.kind for a in legal_actions(st)}
    assert kinds == {"undo_last", "restart_turn"}
    back = apply(st, next(a for a in legal_actions(st) if a.kind == "restart_turn"))
    assert back.prompt.kind == "choose_action_card" and back.display == fork_point.display


def test_without_a_checkpoint_the_action_can_still_be_ended(fork_point):
    st = _to_animals_play(fork_point)
    st.checkpoint = None
    assert {a.kind for a in legal_actions(st)} == {"finish_animals"}
