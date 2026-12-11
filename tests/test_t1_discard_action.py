"""Map T1: the discard for +1 strength is the move `t1_discard` (once a turn, before the action card is chosen); the next action card gets +1."""
import json
from pathlib import Path

import pytest

from ark_nova.replay.view import build_replay_view
from ark_nova.storage.index import TableRecord

LOG = Path(__file__).resolve().parents[1] / "log_examples" / "930781276.json"


@pytest.mark.skipif(not LOG.exists(), reason="log not available")
def test_every_t1_discard_of_a_log_is_replayed_by_the_engine():
    steps = build_replay_view(json.loads(LOG.read_text(encoding="utf-8")), TableRecord(930781276, "930781276.json"))["steps"]
    found = [i for i, s in enumerate(steps) if "for Map T1 effect" in s["label"]]
    assert len(found) >= 5
    for i in found:
        assert steps[i]["engine"]["source"] == "engine" and steps[i]["engine"]["status"] == "ok", steps[i]["engine"]
        assert steps[i + 1]["engine"]["status"] == "ok", steps[i + 1]["engine"]       # the card choice that follows takes the +1 (the strength matches the log)
        acts = steps[i]["options"].get("actions") or []
        assert not any((a.get("args") or {}).get("t1") for a in acts if isinstance(a, dict))     # no permutations any more
