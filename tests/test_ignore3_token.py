"""The Ignore 3 token: it covers up to 3 conditions of one animal that no credit covers, and a move that spends it is flagged for the page's pop-up."""
from ark_nova.engine import animals_action as aa
from ark_nova.engine.actions import Action
from ark_nova.engine.game import apply
from ark_nova.engine.state import Token
from ark_nova.replay import fork
from tests.test_animal_abilities import _start, _zoo




def test_the_token_covers_at_most_three_conditions(monkeypatch):
    s = _start(_zoo(_any_animal()))
    p = s.players[0]
    p.tokens.append(Token(701, "bonus-ignore-conditions", "notepad"))
    k = p.hand[0]
    for n, ok in ((1, True), (3, True), (4, False)):
        monkeypatch.setattr(aa, "failed_conditions", lambda *a, n=n: ["x"] * n)
        assert aa.conditions_met(s, 0, k, 2) is ok
    monkeypatch.setattr(aa, "failed_conditions", lambda *a: ["x"] * 4)
    monkeypatch.setattr(aa, "credits", lambda *a: ["institute"])
    assert aa.conditions_met(s, 0, k, 2)                      # a credit covers one, the token the other three
    assert aa.token_need(s, 0, k, 2) == 3


def _any_animal():
    from ark_nova import data
    return next(k for k, c in data.cards_by_key().items() if k.startswith("A") and not c.get("requirements") and "asia" in c.get("tags", []) and c.get("size") == 3 and aa.implemented(k))


def test_a_move_that_spends_the_token_is_flagged(monkeypatch):
    k = _any_animal()
    s = _start(_zoo(k))
    s.players[0].tokens.append(Token(701, "bonus-ignore-conditions", "notepad"))
    monkeypatch.setattr(aa, "failed_conditions", lambda *a: ["x", "y"])
    act = Action(0, "play_animal", {"card": k, "from_display": False, "x": 1, "y": 0})
    new = apply(s, act)
    assert fork.ignore_token_info(s, act, new) == {"card": k, "ignored": 2}
    monkeypatch.setattr(aa, "failed_conditions", lambda *a: [])
    new = apply(s, act)
    assert fork.ignore_token_info(s, act, new) is None


def _slot_state(key):
    from types import SimpleNamespace as NS
    return NS(prompt=NS(args={"project": {"key": key, "step": "slot"}}), config=NS(marine_worlds=False))


def test_the_slot_choice_that_spends_the_icon_token_is_flagged_with_the_level_it_is_supported_at():
    s = _slot_state("P112")                                                    # Birds 5-4-2
    spend = Action(0, "choose_slot", {"slot": 1, "icon": True})
    assert fork.icon_token_info(s, spend, None) == {"name": "Birds 4", "icon": "Bird"}
    assert fork.icon_token_info(s, Action(0, "choose_slot", {"slot": 0, "icon": True}), None)["name"] == "Birds 5"
    assert fork.icon_token_info(s, Action(0, "choose_slot", {"slot": 1}), None) is None          # level 4 with 4 birds: no token, no warning
    assert fork.icon_token_info(_slot_state("P101"), Action(0, "choose_slot", {"slot": 2, "icon": True}), None) == {"name": "Species 3", "icon": ""}
    assert fork.icon_token_info(_slot_state("P102"), Action(0, "choose_slot", {"slot": 0, "icon": True}), None) == {"name": "Habitat 5", "icon": ""}
    assert fork.icon_token_info(_slot_state("P133"), Action(0, "choose_slot", {"slot": 1, "icon": True}), None) == {"name": "Sea Animals 4", "icon": "Sea Animal"}
