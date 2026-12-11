"""A take within the reputation range reads "X takes A from reputation range" in every mode (owner 2026-12-11): BGA's "X takes A in reputation range from the display" is
reworded for the viewer (replay/merge.py `reword_take`), the live log and the fork say it that way, and the checks that read the line accept both."""
from ark_nova.replay import fork
from ark_nova.replay.from_record import _step
from ark_nova.replay.merge import _takes, reword_take


def test_reword_take():
    assert reword_take("QBert takes African Bush Elephant in reputation range from the display") == "QBert takes African Bush Elephant from reputation range"
    assert reword_take("A takes P in reputation range from the display · The display is replenished with Q") == "A takes P from reputation range · The display is replenished with Q"
    assert reword_take("QBert snaps Lion from the display") == "QBert snaps Lion from the display"
    assert reword_take(None) is None


def test_merge_reads_both_wordings():
    assert _takes({"label": "A takes P in reputation range from the display"}, "A")
    assert _takes({"label": "A takes P from reputation range"}, "A")
    assert not _takes({"label": "A snaps P from the display"}, "A")


def test_fork_line_tag_reads_both_wordings():
    take = dict(fork._LINE_TAGS)["take"]
    assert take.search("A takes P from reputation range")
    assert take.search("A takes P in reputation range from the display")


def test_old_record_reworded():
    assert _step(0, "A takes P in reputation range from the display", {}, None, 0, {})["label"] == "A takes P from reputation range"
