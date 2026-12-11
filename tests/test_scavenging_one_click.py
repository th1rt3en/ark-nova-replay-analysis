"""An animal's Scavenging in a game played in the page is one button ("Scavenging 3"): its click is the reveal move that draws from the discard pile. Before,
it was first a deferred "ability" effect whose click only turned it into the scavenge effect, a second button without the number (owner 2026-12-10).
Replays keep the deferred "ability" effect (BGA's log)."""
from ark_nova.engine import animal_abilities
from ark_nova.engine.game import new_game

KEY = "A401"


def _game(confirm):
    return new_game({"game_mode": "random-mirrored", "marine_worlds_flag": False, "confirm_turns": confirm}, ["1", "2"], 1)


def test_played_in_the_page_scavenging_is_the_scavenge_effect_at_once():
    st = _game(True)
    st.main_discard = list(st.main_deck[:5])
    out = animal_abilities.effects_for(st, 0, KEY, "Scavenging", 3)
    assert out == [{"kind": "scavenge", "source": KEY, "x": 3, "optional": False}]
    assert len(st.main_discard) == 5                  # (nothing drawn yet: the reveal is a move of its own)


def test_a_replay_keeps_the_deferred_ability():
    st = _game(False)
    out = animal_abilities.effects_for(st, 0, KEY, "Scavenging", 3)
    assert out == [{"kind": "ability", "name": "Scavenging", "value": 3, "source": KEY, "optional": True}]


def test_sprint_stays_one_deferred_click():
    st = _game(True)
    out = animal_abilities.effects_for(st, 0, KEY, "Sprint", 2)
    assert out == [{"kind": "ability", "name": "Sprint", "value": 2, "source": KEY, "optional": False}]          # (Sprint is mandatory in a game played in the page, owner 2026-12-10)
