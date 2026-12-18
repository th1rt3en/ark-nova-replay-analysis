"""A sponsor's gain trigger pays ONCE per card, multiplied by the card's matching icons, in the gameplay modes (owner 2026-12-16): Aquarium + a card
with 2 water icons = one "4 appeal" effect. Other triggers (Hunter, build, reveal ...) stay one per icon; replays keep one per icon like BGA's log."""
from collections import Counter

import pytest

from ark_nova.engine import effects
from ark_nova.engine.game import new_game


def _fire(played_in_page, sponsors, icons):
    s = new_game({"confirm_turns": played_in_page}, [1, 2], 5)
    s.players[0].sponsors = list(sponsors)
    pend = effects.fire_icon_counter(s, 0, Counter(icons))
    return [(e["kind"], e["source"], e.get("res"), e.get("n")) for e in pend], s


@pytest.mark.parametrize("sponsor, icon, res, n", [
    ("S245", "Water", "appeal", 4),          # Aquarium
    ("S202", "Science", "reputation", 2),    # Spokesperson
    ("S204", "Science", "conservation", 2),  # Science Museum
    ("S247", "Primate", "appeal", 4),        # Baboon Rock
])
def test_two_icons_one_gain(sponsor, icon, res, n):
    pend, _ = _fire(True, [sponsor], {icon: 2})
    assert pend == [("gain", sponsor, res, n)]


def test_rhesus_two_x_tokens_at_once():
    pend, s = _fire(True, ["S248"], {"Primate": 2})
    assert pend == [] and s.players[0].x_tokens == 2


def test_each_sponsor_keeps_its_own_gain():
    pend, _ = _fire(True, ["S245", "S247"], {"Water": 2, "Primate": 2})
    assert pend == [("gain", "S245", "appeal", 4), ("gain", "S247", "appeal", 4)]


def test_hunter_stays_one_per_icon():
    pend, _ = _fire(True, ["S252"], {"Predator": 2})
    assert [k for k, *_ in pend] == ["reveal", "reveal"]


def test_replay_keeps_one_gain_per_icon():
    pend, _ = _fire(False, ["S245"], {"Water": 2})
    assert pend == [("gain", "S245", "appeal", 2), ("gain", "S245", "appeal", 2)]
