"""The action card draft when a player takes a selection back (BGA sends the selection again with `selection` null) and selects again before the
round is over: only the last choice of each round counts (parser/log.py `_drop_retracted_draft_choices`)."""
from pathlib import Path

import pytest

from ark_nova.parser.log import parse_log
from ark_nova.replay.builder import _draft_rounds

LOGS = Path(__file__).resolve().parent.parent / "log_examples"


@pytest.mark.parametrize("table, seats", [
    ("953650099", ["94423370", "2658233"]),          # Tsong Chen selects Mark Animals, takes it back twice, selects it again (first pick)
    ("931947993", None),                             # a keep taken back and made again
])
def test_one_choice_per_round(table, seats):
    path = LOGS / f"{table}.json"
    if not path.exists():
        pytest.skip("sample log not present")
    parsed = parse_log(path)
    seats = seats or [p.id for p in parsed.players]
    rounds, done_at = _draft_rounds(parsed, seats, len(parsed.moves))
    assert done_at is not None
    for seat_rounds in rounds:
        assert [r[1] for r in seat_rounds] == ["pick1", "pick2", "keep"]
        assert all(r[4] for r in seat_rounds)                    # every round ends with a choice
