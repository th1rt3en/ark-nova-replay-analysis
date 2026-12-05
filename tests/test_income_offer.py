"""The break's income prompt lists every notepad income space whose cube is gone, also an optional one the player skips (parser `income_offer` checks,
`replay/differential.py` `_fit_income_slots`): 953775603, Philo12 (map 3a) skips the free size-2 enclosure in the break of move 343, and the space stays used."""
import json
from pathlib import Path

import pytest

LOGS = Path(__file__).resolve().parents[1] / "log_examples"


@pytest.mark.skipif(not (LOGS / "953775603.json").exists(), reason="log not available")
def test_a_skipped_optional_income_space_stays_used():
    from ark_nova.replay.view import build_replay_view
    from ark_nova.storage.index import TableRecord
    v = build_replay_view(json.loads((LOGS / "953775603.json").read_text(encoding="utf-8")), TableRecord(953775603))
    seen = [s["state"]["players"][1]["flags"].get("bonus_used", 0) for s in v["steps"] if int(s["move_id"]) >= 284]
    assert set(seen) == {7}
