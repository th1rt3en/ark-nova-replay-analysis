"""Sunbathed (sold) and pouched cards are private: the other player's log says how many, not which."""
from types import SimpleNamespace as N

from ark_nova.replay import view


def _ev(log: str, n: int):
    return N(type="pDiscardCards", log=log, player="1", args={"cards": [{"id": "A1_X"}] * n, "player_name": "seowy", "bonuses_desc": "4 money"})


def test_sunbathing_is_secret_and_counted():
    one, two = _ev("You sell ${card_names} cards for ${bonuses_desc}", 1), _ev("You sell ${card_names} cards for ${bonuses_desc}", 2)
    assert view._secret(one) and view._secret(two)
    assert view._hidden_text(one) == "You sell 1 card for 4 money"
    assert view._hidden_text(two) == "You sell 2 cards for 4 money"


def test_pouching_is_secret_and_counted():
    one = _ev("You pouch ${card_names} cards for ${bonuses_desc}", 1)
    assert view._secret(one)
    assert view._hidden_text(one) == "You pouch 1 card for 4 money"


def test_marine_worlds_sponsor_cards_and_map_t1_discards_are_secret():
    for log, hidden in (("You discard ${card_names} to gain money (Sponsors3 effect)", "You discard 1 card to gain money (Sponsors3 effect)"),
                        ("You discard ${card_names} to increase Sponsors action's strength by 2 (Sponsors3 effect)", "You discard 1 card to increase Sponsors action's strength by 2 (Sponsors3 effect)"),
                        ("You discard ${card_names} to snap a Sponsor card (Sponsors4 effect)", "You discard 1 card to snap a Sponsor card (Sponsors4 effect)"),
                        ("You discard ${card_names} to play a Sponsor card for money (Sponsors4 effect)", "You discard 1 card to play a Sponsor card for money (Sponsors4 effect)"),
                        ("You discard ${card_names} for Map T1 effect", "You discard 1 card for Map T1 effect")):
        e = _ev(log, 1)
        assert view._secret(e), log
        assert view._hidden_text(e) == hidden
