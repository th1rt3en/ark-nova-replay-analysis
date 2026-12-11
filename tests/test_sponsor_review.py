"""The sponsor effects as the owner reviewed them (10 December 2026): appeal / conservation of a sponsor's own effect is a button in a game played in the page, the other
player's money and the X token of Rhesus Monkey Park are silent, Talented Communicator's worker is a button. Replays pay as BGA's log does."""
import dataclasses
from collections import Counter

from ark_nova.engine import effects, sponsor_extras
from tests.test_engine_turn import _animals_state


def _state(played_here):
    s = _animals_state(level=2, slot=5)
    s.config = dataclasses.replace(s.config, confirm_turns=played_here)
    return s


def test_basic_research_conservation_is_a_button_and_the_money_of_the_other_player_is_silent():
    for played_here in (True, False):
        s = _state(played_here)
        me, other = s.players[0], s.players[1]
        me.conservation = 10                                                             # (no conservation threshold on the way)
        cons, money = me.conservation, other.money
        pending = sponsor_extras.special_on_play(s, 0, "S207", Counter({"Africa": 1, "Bird": 1, "Asia": 1, "Reptile": 1}))
        assert other.money == money + 4
        if played_here:
            assert pending == [{"kind": "gain", "source": "S207", "res": "conservation", "n": 2, "optional": False}] and me.conservation == cons
        else:
            assert pending == [] and me.conservation == cons + 2


def test_talented_communicator_hires_with_a_button_in_the_page():
    s = _state(True)
    assert {"kind": "gain_worker", "source": "S216", "optional": False, "player": 0} in effects.on_play(s, 0, "S216")


def test_rhesus_monkey_park_x_token_is_silent_in_the_page():
    s = _state(True)
    p = s.players[0]
    p.sponsors = ["S248"]
    x = p.x_tokens
    pending = effects.fire_icon_counter(s, 0, Counter({"Primate": 1}), "A452")
    assert not [e for e in pending if e.get("source") == "S248"] and p.x_tokens == min(5, x + 1)
