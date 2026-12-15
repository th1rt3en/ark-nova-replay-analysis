"""A fork at a step where the replay still waits with the display gaps of the last turn (`refill_pending`: BGA refills after the notepad tokens the player could still
use, the replay when the next action card is chosen) starts with the display filled (`replay/fork.py` `reorder_decks`; 791369985 #274, owner 2026-12-15)."""
import json
from pathlib import Path

import pytest

from ark_nova.replay import fork as forking
from ark_nova.replay.view import build_replay_view
from ark_nova.storage.index import TableRecord

LOG = Path(__file__).resolve().parents[1] / "log_examples" / "791369985.json"


@pytest.mark.skipif(not LOG.exists(), reason="sample log not present")
def test_the_fork_point_has_no_display_gaps_left_from_the_last_turn():
    view, states = build_replay_view(json.loads(LOG.read_text(encoding="utf8")), TableRecord(791369985, "x.json"), with_states=True)
    step = forking.step_of_move(view["steps"], "274")
    before = states[step]
    assert None in before.display and any(p.flags.get("refill_pending") for p in before.players)          # (the replay's own state still waits)
    for seed in (forking.FIRST_SEED, 2):
        st = forking.reorder_decks(before, seed)
        assert None not in st.display
        assert not any(p.flags.get("refill_pending") or p.flags.get("turn_window") for p in st.players)
        assert st.prompt.kind == "choose_action_card"
    assert None in before.display                                                                      # (the replay's state is not changed)
