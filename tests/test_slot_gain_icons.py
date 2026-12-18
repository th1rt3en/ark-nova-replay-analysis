"""The gains of each slot, for the buttons of "Which slot of <project>?" (owner 2026-12-17)."""
from ark_nova.engine import association, project_effects
from ark_nova.engine.game import new_game


def _gains(key, icons=None):
    s = new_game({"confirm_turns": True}, [1, 2], 5)
    if icons:
        from collections import Counter
        from ark_nova.engine import icons as I
        orig = I.icon_counts
        project_effects.icon_counts = lambda st, seat: Counter(icons)
    try:
        card = association.project(key, False)
        return [project_effects.slot_gain_icons(s, 0, card, i) for i in range(len(card["slots"]))]
    finally:
        if icons:
            project_effects.icon_counts = orig


def test_predator_plan():
    g = _gains("P134", {"Predator": 5, "Science": 7})
    assert g[0] == {"cons": 2, "also": [{"k": "hunter", "n": 5}]}
    assert g[1] == {"cons": 2, "also": [{"k": "rep", "n": 3}]}
    assert g[2] == {"cons": 2, "also": [{"k": "search", "tag": "predator"}]}


def test_bird_plan_posturing_and_reef_and_clever():
    assert _gains("P135")[0]["also"] == [{"k": "posturing", "n": 1}]
    assert _gains("P138")[0]["also"] == [{"k": "reef"}]
    assert _gains("P139")[0]["also"] == [{"k": "clever"}]


def test_breeding_program_reputation():
    g = _gains("P123")
    assert g[0] == {"cons": 2, "also": [{"k": "rep", "n": 2}]}
    assert g[2] == {"cons": 2, "also": []}


def test_plan_with_too_few_science_icons_shows_no_rep():
    assert _gains("P134", {"Science": 1})[1] == {"cons": 2, "also": []}
