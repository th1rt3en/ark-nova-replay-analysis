"""Runs of the opponent's draws (`replay/merge.py`): merged into one step, unless the same action also takes a card in the reputation range (953650099 moves 200-203)."""
from ark_nova.replay.merge import mark_merges

CTX = {"phase": "turn", "index": 30, "seat": 1}


def _step(move, label, hidden=None):
    return {"move_id": move, "label": label, "label_pov": [hidden, None], "state": {"phase": "turn", "turn_context": CTX}}


def _draw(move, card):
    return _step(move, f"QBert draws {card} from the deck", "QBert draws 1 card from the deck")


def test_deck_only_run_is_merged():
    steps = [_step(199, "QBert chooses action card CardsII with strength 5"), _draw(200, "A"), _draw(201, "B"), _draw(202, "C"), _draw(203, "D")]
    assert mark_merges(steps, ["Tsong Chen", "QBert"]) == 1
    assert steps[-1]["merge"]["label"] == "QBert draws 4 cards from the deck"


def test_run_with_a_take_after_it_stays_split():
    steps = [_draw(200, "A"), _draw(201, "B"), _draw(202, "C"), _step(203, "QBert takes African Bush Elephant in reputation range from the display")]
    assert mark_merges(steps, ["Tsong Chen", "QBert"]) == 0
    assert not any(s.get("merge") for s in steps)


def test_run_with_a_take_before_it_stays_split():
    steps = [_step(388, "QBert takes Adventure Playground in reputation range from the display"), _step(388, "The display is replenished with Veterinarian"),
             _draw(389, "A"), _draw(390, "B"), _draw(391, "C")]
    assert mark_merges(steps, ["Tsong Chen", "QBert"]) == 0


def test_ability_names_are_capitalised_like_the_cards():
    from ark_nova.replay.view import ability_caps
    assert ability_caps("QBert draws Lemur for monkey gang effect") == "QBert draws Lemur for Monkey Gang effect"
    assert ability_caps("X discards 3 card(s) of hunter effect (no sponsor)") == "X discards 3 card(s) of Hunter effect (no sponsor)"
    assert ability_caps("Sea animal magnet effect") == "Sea Animal Magnet effect"
    assert ability_caps("(Animal magnet effect)") == "(Animal Magnet effect)" and ability_caps("Sponsor magnet effect") == "Sponsor Magnet effect"
    assert ability_caps("X draws A for scuba dive effect") == "X draws A for Scuba Dive effect"
    assert ability_caps("X pouches 2 cards") == "X pouches 2 cards"


def test_mark_and_waza_texts():
    from ark_nova.replay.view import ability_caps
    assert ability_caps("X gains 2 money for their mark on A") == "X gains 2 money for their Mark on A"
    assert ability_caps("X draws A (Waza Special Assignement effect)") == "X draws A (WAZA Special Assignment effect)"


def test_x_back_is_one_line():
    from ark_nova.replay.view import _merge_pairs
    def st(label): return {"label": label, "label_pov": None, "move_id": 41, "state": {"turn_context": 1, "phase": "turn"}}
    steps = [st("start"), st("Philo12 gains 1 xtoken"), st("Philo12 places action card Animals at position 1 (finishing action)")]
    out = _merge_pairs(steps, [True, True, True])
    assert out == [True, False, True]
    assert steps[2]["label"] == "Philo12 places action card Animals at position 1 and gains 1 xtoken (finishing action)"


def test_card_names_display_spelling():
    from ark_nova.names import nice_name
    assert nice_name("RELEASE OF PATENTS") == "Release of Patents"
    assert nice_name("WAZA SPECIAL ASSIGNMENT") == "WAZA Special Assignment"
    assert nice_name("EXPERT ON THE AMERICAS") == "Expert on the Americas"
    assert nice_name("BLUE MOUNTAINS NATIONAL PARK") == "Blue Mountains National Park"
    assert nice_name("MAP A") == "Map A"
    assert nice_name("(DOMESTIC) GOAT") == "(Domestic) Goat" and nice_name("HORSFIELD'S TARSIER") == "Horsfield's Tarsier"
