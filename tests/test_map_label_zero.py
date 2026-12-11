"""BGA's index labels the T1 layout "Map 0" in some tables: where the log's first-building list fingerprints T1, `game_from_log` plays T1 (790873577: 35 turns disagreed with Map 0)."""
from pathlib import Path

import pytest

from ark_nova.parser import parse_log
from ark_nova.replay.config import game_from_log

LOGS = Path(__file__).resolve().parents[1] / "log_examples"


@pytest.mark.skipif(not (LOGS / "790873577.json").exists(), reason="log not available")
def test_a_map_0_label_with_a_t1_log_plays_t1():
    parsed = parse_log(str(LOGS / "790873577.json"))
    _, cfg, _ = game_from_log(parsed, maps=["0", "0"], marine_worlds=True)
    assert cfg.maps == ["T1", "T1"]


@pytest.mark.skipif(not (LOGS / "607674960.json").exists(), reason="log not available")
def test_other_labels_are_left_alone():
    parsed = parse_log(str(LOGS / "607674960.json"))
    _, cfg, _ = game_from_log(parsed, maps=["3a", "3a"], marine_worlds=True)
    assert cfg.maps == ["3a", "3a"]


@pytest.mark.skipif(not (LOGS / "941429583.json").exists(), reason="log not available")
def test_a_map_1_label_with_a_map_13_log_plays_map_13():
    """BGA's index labels map 13 (Drawing Board) "Map 1" (941429583, 945658811, 954026935). The log tells it: map 13 starts with a 2-space enclosure on the
    two centre spaces (BGA's building ids 1 and 2), so the first size-1 list is the 4 spaces next to it; the fingerprint now counts the map's start buildings."""
    from ark_nova.replay.config import infer_maps
    parsed = parse_log(str(LOGS / "941429583.json"))
    _, cfg, _ = game_from_log(parsed, maps=["1", "1"], marine_worlds=True)
    assert cfg.maps == ["13", "13"]
    assert infer_maps(parsed, cfg.player_ids) == ["13", "13"]
