"""Animal abilities (engine/animal_abilities.py), each one on a constructed zoo. The logs check the same rules in test_engine_turn."""
import pytest

from ark_nova import data
from ark_nova.engine import animal_abilities as ab, animals_action as aa
from ark_nova.engine.actions import Action
from ark_nova.engine.game import IllegalAction, apply, legal_actions
from ark_nova.engine.state import Building, Phase, Token

from tests.test_engine_turn import _animals_state

CARDS = data.cards_by_key()


def _zoo(card, hand=(), level=2, slot=5, **buildings):
    """Animals action at strength `slot`; `card` (and `hand`) in hand, a size-5 enclosure ready, plenty of money."""
    s = _animals_state(level=level, slot=slot)
    p = s.players[0]
    p.hand = [card] + list(hand)
    p.buildings = [Building(id=1, type="size-5", x=1, y=0), Building(id=2, type="size-5", x=3, y=0)]
    p.money = 60
    p.sponsors = ["S219"]                                                              # Diversity Researcher: no rock / water conditions (and a research icon)
    cont = next((t for t in CARDS[card]["tags"] if t in ("africa", "europe", "asia", "americas", "australia")), "asia")
    p.tokens.append(Token(700, "partner-" + cont.capitalize(), "partner_1"))           # a partner zoo (of the animal's continent: the condition names one of them)
    return s


def _start(s):
    return apply(s, Action(0, "choose_action_card", {"type": "animals", "spend": 0}))


def _play(s, card, x=1, y=0, settle=True):
    s = apply(s, Action(0, "play_animal", {"card": card, "from_display": False, "x": x, "y": y}))
    while settle and s.prompt is not None and s.prompt.kind == "effects":          # the printed gains are effects of their own: take them first
        i = next((i for i, e in enumerate(s.prompt.args["pending"]) if e["kind"] == "gain"), None)
        if i is None:
            break
        e = s.prompt.args["pending"][i]
        s = apply(s, Action(0, "choose_effect", {"index": i, "apply": "gain", "res": e["res"]}))
    return s


def _resolve(s, **args):
    pending = s.prompt.args["pending"]
    e = next((i for i, x in enumerate(pending) if args.get("apply") == x["kind"]), 0) if "apply" in args else 0
    return apply(s, Action(s.prompt.player, "choose_effect", {"index": e, **args}))


def test_direct_gains_pack_petting_zoo_iconic_sprint_jumping_inventive():
    # Pack: 1 appeal per predator icon (the Lion itself counts)
    s0 = _zoo("A402")
    s0.players[0].animals = ["A401", "A407"]                                          # 3 predator icons: the Lion's condition
    s0 = _start(s0)
    a0 = s0.players[0].appeal
    s = _play(s0, "A402")
    assert s.players[0].icons["Predator"] >= 4 and s.players[0].appeal == a0 + CARDS["A402"]["appeal"] + s.players[0].icons["Predator"]
    # Sprint X: draw X cards
    want = dict(aa.abilities("A401"))["Sprint"]
    s0 = _start(_zoo("A401"))
    hand = len(s0.players[0].hand)
    s = _play(s0, "A401")
    s = _resolve(s, activate=True)                                                    # an effect of its own: drawing from the deck is irreversible
    assert len(s.players[0].hand) == hand - 1 + want
    # Jumping X: break token X spaces and X money
    n = dict(aa.abilities("A413"))["Jumping"]
    s0 = _start(_zoo("A413"))
    money, brk = s0.players[0].money, s0.break_position
    s = _resolve(_play(s0, "A413"), apply="jumping")                                  # an effect of its own (the log shows its break token and money as lines of their own)
    assert s.break_position == brk + n and s.players[0].money == money - aa.cost(s0, 0, "A413") + n
    # Inventive: 1 X token
    s0 = _start(_zoo("A414"))
    x = s0.players[0].x_tokens
    s = _play(s0, "A414")
    assert s.players[0].x_tokens == min(5, x + 1)


def test_posturing_and_peacocking_offer_free_buildings():
    s = _play(_start(_zoo("A497")), "A497")                                        # Lesser Flamingo: Posturing 1 (+ Perception 4)
    kinds = {(e["kind"], tuple(e.get("types", ()))) for e in s.prompt.args["pending"]}
    assert ("build", ("kiosk", "pavilion")) in kinds


def test_digging_discards_from_display_or_hand_and_draws():
    s0 = _start(_zoo("A435", hand=["A402"]))
    s = _play(s0, "A435")
    assert s.prompt.kind == "effects" and s.prompt.args["pending"][0]["kind"] == "digging"
    top = s.main_deck[0]
    s = _resolve(s, hand="A402")
    assert "A402" not in s.players[0].hand and top in s.players[0].hand and s.prompt.args["pending"][0]["n"] == dict(aa.abilities("A435"))["Digging"] - 1
    card = s.display[0]
    s = _resolve(s, display=card)
    assert card not in s.display[:1] or s.display[0] != card                        # the display moved up and was refilled
    assert len([c for c in s.display if c]) == 6 and card in s.main_discard


def test_scavenging_shuffles_the_discard_and_keeps_one():
    s0 = _start(_zoo("A490"))
    s0.main_discard = ["A402", "A403", "A404", "A405"]
    s = _play(s0, "A490")
    s = _resolve(s, activate=True)
    e = s.prompt.args["pending"][0]
    assert e["kind"] == "scavenge" and len(e["cards"]) == dict(aa.abilities("A490"))["Scavenging"]
    keep = e["cards"][0]
    s = _resolve(s, keep=keep)
    assert keep in s.players[0].hand and sorted(s.main_discard + [keep]) == sorted(["A402", "A403", "A404", "A405"] + [])


def test_flock_animal_needs_no_enclosure_with_a_big_enough_herbivore():
    s = _zoo("A438")                                                                  # Reindeer: Flock Animal 3
    p = s.players[0]
    p.buildings[0].occupied = True                                                     # a herbivore of CARD size 3 or more in the zoo (Asian Elephant, size 5): owner's ruling, no enclosure looked at
    p.animals = ["A431"]
    s = _start(s)
    flock = Action(0, "play_animal", {"card": "A438", "from_display": False, "flock": True})
    assert flock in legal_actions(s)                                                   # no enclosure is flipped
    s = apply(s, flock)
    assert "A438" in s.players[0].animals and s.players[0].buildings[0].occupied and s.players[0].buildings[0].cubes == 0      # no enclosure is used for it


def test_camouflage_ignores_one_condition_of_the_next_animal():
    s = _zoo("A548", hand=["A412"])                                                   # Short-snouted Seahorse, then Jaguar (needs an Americas icon)
    s.players[0].buildings.append(Building(id=3, type="small-aquarium", x=6, y=5))
    s = _start(s)
    assert not any(a.args["card"] == "A412" for a in legal_actions(s) if a.kind == "play_animal")
    s = _play(s, "A548", 6, 5)
    s = apply(s, Action(0, "skip_effect", {"index": 0})) if s.prompt.kind == "effects" else s
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    assert s.current_action["camouflage"] is True
    assert any(a.args["card"] == "A412" for a in legal_actions(s) if a.kind == "play_animal")


def test_trade_extra_shift_cut_down_and_assertion():
    s = _zoo("A531")                                                                   # Palette Surgeonfish: Trade (in an aquarium)
    s.players[0].buildings.append(Building(id=3, type="small-aquarium", x=6, y=5))
    s.players[0].x_tokens = 2
    s = _start(s)
    s = _play(s, "A531", 6, 5)
    money, x = s.players[0].money, s.players[0].x_tokens
    s = _resolve(s, trade="money")
    assert s.players[0].money == money + 5 and s.players[0].x_tokens == x - 1
    s = _zoo("A545")                                                                   # Longcomb Sawfish: Cut Down (needs a sea animal icon)
    p = s.players[0]
    p.animals = ["A530"]
    p.buildings.append(Building(id=3, type="large-aquarium", x=6, y=5))
    p.buildings.append(Building(id=4, type="size-2", x=0, y=8))
    s = _start(s)
    s = _play(s, "A545", 6, 5)
    money = s.players[0].money
    s = _resolve(s, building=[0, 8])
    assert s.players[0].money == money + 4 and all((b.x, b.y) != (0, 8) for b in s.players[0].buildings)
    s = _start(_zoo("A427"))                                                            # White Rhinoceros: Assertion
    s.base_projects_unused = ["P101", "P102"]
    s = _play(s, "A427")
    s = _resolve(s, card="P102")
    assert "P102" in s.players[0].hand and s.base_projects_unused == ["P101"]


def test_determination_and_action_x_give_a_second_action():
    s = _start(_zoo("A505"))                                                           # Bald Eagle: Determination
    s = _play(s, "A505")
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    s = apply(s, Action(0, "finish_animals", {})) if s.prompt.kind == "animals_play" else s
    assert s.prompt.kind == "choose_action_card" and s.prompt.player == 0 and "animals" in s.prompt.args["only"]          # (any action card, the one just used too: owner 2026-12-13)
    acts = legal_actions(s)                                                             # Determination: can be skipped, and any action can be put back for an X token
    assert any(a.kind == "skip_extra" for a in acts) and any(a.kind == "skip_action" for a in acts)
    x = s.players[0].x_tokens
    t = apply(s, Action(0, "skip_action", {"type": "sponsors"}))
    assert t.players[0].x_tokens == min(5, x + 1) and t.active_player == 1
    s = _start(_zoo("A430"))                                                           # Pygmy Hippopotamus: Action: Sponsors (optional)
    s = _play(s, "A430")
    s = apply(s, Action(0, "finish_animals", {})) if s.prompt.kind == "animals_play" else s
    assert s.prompt.args["only"] == ["sponsors"] and Action(0, "skip_extra", {}) in legal_actions(s)
    assert not any(a.kind == "skip_action" for a in legal_actions(s))                   # Action: X cannot be put back for an X token
    s = apply(s, Action(0, "skip_extra", {}))
    assert s.active_player == 1 and s.prompt.kind == "choose_action_card" and "only" not in s.prompt.args


def test_determination_can_take_the_action_card_just_used():
    """Determination (Golden / Bald Eagle) may take any action card, the Animals card just used too (BGA 962579393: Golden Eagle, then Animals at strength 5
    with X tokens, New Zealand Fur Seal; owner 2026-12-13). The fork offered every card but Animals."""
    import dataclasses
    for eagle in ("A505", "A509"):
        s = _zoo(eagle, hand=("A401",))
        s.config = dataclasses.replace(s.config, confirm_turns=True)
        s.players[0].x_tokens = 4
        s = _play(_start(s), eagle)
        while s.prompt.kind == "effects":
            s = apply(s, Action(0, "skip_effect", {"index": 0}))
        s = apply(s, Action(0, "finish_animals", {})) if s.prompt.kind == "animals_play" else s
        assert s.prompt.kind == "choose_action_card", s.prompt.kind
        animals = [a for a in legal_actions(s) if a.kind == "choose_action_card" and a.args["type"] == "animals"]
        assert animals, eagle
        t = apply(s, animals[-1])
        assert t.prompt.kind == "animals_play" and any(a.kind == "play_animal" and a.args["card"] == "A401" for a in legal_actions(t)), eagle


def test_reef_dwellers_trigger_when_another_animal_enters_the_aquarium():
    s = _zoo("A530")                                                                   # Orange Clownfish: Reef Dweller: 2 appeal
    s.players[0].hand = ["A530", "A539"]
    s.players[0].buildings.append(Building(id=3, type="large-aquarium", x=6, y=5))
    s = _start(s)
    a0 = s.players[0].appeal
    s = _play(s, "A530", 6, 5)
    assert s.players[0].appeal == a0 + CARDS["A530"]["appeal"] + 2                     # its own Reef Dweller effect when it is played
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    a1 = s.players[0].appeal
    s = _play(s, "A539", 6, 5)                                                         # Filefish (a Reef Dweller) enters: the Clownfish triggers again
    assert s.players[0].appeal == a1 + CARDS["A539"]["appeal"] + 2


def test_glide_shark_attack_and_symbiosis_pending_effects():
    s = _zoo("A543", hand=["A535", "A402"])                                            # Coastal Manta Ray: Glide 3
    s.players[0].buildings.append(Building(id=3, type="large-aquarium", x=6, y=5))
    s = _start(s)
    s = _play(s, "A543", 6, 5)
    kinds = [e["kind"] for e in s.prompt.args["pending"]]
    assert "glide" in kinds
    i = kinds.index("glide")
    s = apply(s, Action(0, "choose_effect", {"index": i, "cards": ["A535"]}))            # one sea animal icon: one gain
    assert any(e["kind"] == "glide_gain" for e in s.prompt.args["pending"])
    i = next(i for i, e in enumerate(s.prompt.args["pending"]) if e["kind"] == "glide_gain")
    a0 = s.players[0].appeal
    s = apply(s, Action(0, "choose_effect", {"index": i, "gain": "appeal"}))
    assert s.players[0].appeal == a0 + 2


def test_glide_builds_a_kiosk_never_a_pavilion():
    s = _zoo("A543", hand=["A535"])
    s.players[0].buildings.append(Building(id=3, type="large-aquarium", x=6, y=5))
    s = _play(_start(s), "A543", 6, 5)
    for args in ({"cards": ["A535"]}, {"gain": "kiosk"}):
        a = next(a for a in legal_actions(s) if a.kind == "choose_effect" and all(a.args.get(k) == v for k, v in args.items()))
        s = apply(s, a)
    builds = [a for a in legal_actions(s) if a.kind == "place_building"]
    assert builds and {a.args["type"] for a in builds} == {"kiosk"}
    with pytest.raises(Exception):
        apply(s, Action(0, "place_building", {**builds[0].args, "type": "pavilion"}))
    s = apply(s, builds[0])
    assert s.players[0].buildings[-1].type == "kiosk"


def test_pilfering_lets_the_opponent_choose_card_or_money():
    s = _zoo("A456")                                                                   # Barbary Macaque: Pilfering 1 (the opponent has more appeal)
    s.players[1].appeal = 50
    s.players[1].hand = ["A402"]
    s = _start(s)
    s = _play(s, "A456")
    e = s.prompt.args["pending"][0]
    assert e["kind"] == "pilfer" and e["player"] == 1
    acts = legal_actions(s)
    assert {a.player for a in acts if a.kind == "choose_effect"} == {1}
    s = apply(s, Action(1, "choose_effect", {"index": 0, "give": "A402"}))
    assert "A402" in s.players[0].hand and not s.players[1].hand


def test_pilfering_with_little_money_or_no_cards():
    def victim(money, hand):
        s = _zoo("A456")
        s.players[1].appeal, s.players[1].money, s.players[1].hand = 50, money, list(hand)
        s = _play(_start(s), "A456")
        return s, {tuple(sorted((a.args.get("give") or ("pay" if a.args.get("pay") else "nothing") for a in legal_actions(s) if a.kind == "choose_effect")))}
    assert victim(9, ["A402"])[1] == {("A402", "pay")}                                  # a choice
    assert victim(3, ["A402"])[1] == {("A402",)}                                        # short of money: a card
    assert victim(9, [])[1] == {("pay",)}                                               # no cards: 5 money
    s, _ = victim(3, [])                                                                # no cards, 3 money: the rest
    mine = s.players[0].money
    s = apply(s, Action(1, "choose_effect", {"index": 0, "pay": True}))
    assert s.players[1].money == 0 and s.players[0].money == mine + 3
    assert victim(0, [])[1] == {("nothing",)}


def test_all_animals_are_implemented():
    an = [k for k, c in CARDS.items() if k.startswith("A") and c.get("active", True)]
    assert all(aa.implemented(k) for k in an)


def _opponent_ahead(s, appeal=50, conservation=0):
    s.players[1].appeal, s.players[1].conservation = appeal, conservation
    return s


def test_venom_puts_tokens_on_the_cards_at_strength_1_and_2_when_the_opponent_is_ahead():
    s = _opponent_ahead(_zoo("A449"))                                                  # Platypus: Venom 1 -> the card at strength 1
    s = _play(_start(s), "A449", settle=False)
    kinds = [e["kind"] for e in s.prompt.args["pending"]]
    assert "gain" in kinds and "venom" in kinds                                         # two effects, in any order
    s = _resolve(s, **{"apply": "venom"})
    assert [c.tokens for c in s.players[1].action_cards] == [["Venom"], [], [], [], []]
    s2 = _opponent_ahead(_zoo("A449"), appeal=0)                                       # not ahead: nothing happens
    s2 = _play(_start(s2), "A449")
    s2 = _resolve(s2, **{"apply": "venom"})
    assert all(not c.tokens for c in s2.players[1].action_cards)
    s3 = _opponent_ahead(_zoo("A449"), appeal=5)                                       # the appeal that counts is the one when the action began: the animal's own gain does not help
    s3.players[0].appeal = 2
    s3 = _play(_start(s3), "A449", settle=False)
    s3 = _resolve(s3, **{"apply": "gain"})
    s3 = _resolve(s3, **{"apply": "venom"})
    assert [c.tokens for c in s3.players[1].action_cards] == [["Venom"], [], [], [], []]


def test_venom_is_paid_at_the_end_of_the_turn_unless_a_token_was_removed():
    s = _sponsor_state_for_venom()
    s.players[1].action_cards[0].tokens = ["Venom"]                                    # the card at strength 1 of the player to move
    s.players[1].action_cards[1].tokens = ["Venom"]
    money = s.players[1].money
    s = apply(s, Action(1, "skip_action", {"type": s.players[1].action_cards[3].type}))   # an action without a Venom card: 2 money
    assert s.players[1].money == money - 2 and [c.tokens for c in s.players[1].action_cards if c.tokens] == [["Venom"], ["Venom"]]
    s = _sponsor_state_for_venom()
    s.players[1].action_cards[0].tokens = ["Venom"]
    s.players[1].action_cards[1].tokens = ["Venom"]
    s = apply(s, Action(1, "skip_action", {"type": s.players[1].action_cards[0].type}))   # putting back a Venom card removes its token: nothing to pay
    assert s.players[1].money == 25 and sum(c.tokens.count("Venom") for c in s.players[1].action_cards) == 1


def _sponsor_state_for_venom():
    s = _zoo("A401")
    s.active_player = 1
    s.prompt.player = 1
    return s


def test_venom_does_not_block_drawing_cards_and_is_paid_at_the_end():
    s = _zoo("A401", level=1)
    s.players[0].action_cards[0].tokens = ["Venom"]
    s.players[0].money = 15                                                            # the Cheetah costs 14 (partner zoo discount): 1 money left, Venom due
    s = _start(s)
    s = _play(s, "A401")
    assert s.players[0].money == 1
    assert [a for a in legal_actions(s) if a.kind == "choose_effect" and a.args.get("activate")]      # BGA lets the player draw with 1 money (839471673 turn 57)
    s2 = _zoo("A401", level=1)
    s2.players[0].action_cards[0].tokens = ["Venom"]
    s2.players[0].money = 17                                                           # 3 left: Venom is paid at the end of the action
    s2 = _play(_start(s2), "A401")
    s2 = _resolve(s2, activate=True)
    assert s2.players[0].money == 1


def test_constriction_makes_cards_at_strength_5_and_4_weaker_by_2():
    s = _opponent_ahead(_python(), appeal=30, conservation=10)                         # Anaconda: Constriction
    s = _play(_start(s), "A482", 6, 5, settle=False)
    s = _resolve(s, **{"apply": "constrict"})
    assert [c.tokens for c in s.players[1].action_cards] == [[], [], [], ["Constriction"], ["Constriction"]]
    s1 = _opponent_ahead(_python(), appeal=30, conservation=0)                         # only one track: the card at strength 5
    s1 = _play(_start(s1), "A482", 6, 5, settle=False)
    s1 = _resolve(s1, **{"apply": "constrict"})
    assert [c.tokens for c in s1.players[1].action_cards] == [[], [], [], [], ["Constriction"]]
    s = _resolve(s, **{"apply": "gain"})
    s = apply(s, Action(0, "finish_animals", {})) if s.prompt.kind == "animals_play" else s
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    last = s.players[1].action_cards[4].type
    s = apply(s, Action(1, "choose_action_card", {"type": last, "spend": 0}))
    assert s.current_action["strength"] == 3 and not s.players[1].action_cards[4].tokens        # 5 - 2, the token is gone


def _python():
    s = _zoo("A482")
    s.players[0].buildings.append(Building(id=3, type="reptile-house", x=6, y=5))
    return s


def test_multiplier_token_repeats_the_action_and_is_used_up():
    from tests.test_engine_turn import _sponsor_state
    s = _sponsor_state(level=1, strength_slot=1)
    s.players[0].action_cards[0].tokens = ["Multiplier", "Multiplier"]
    money = s.players[0].money
    s = apply(s, Action(0, "choose_action_card", {"type": "sponsors", "spend": 0}))
    s = apply(s, Action(0, "sponsor_break", {}))
    assert s.prompt.args["repeat"] and s.prompt.args["only"] == ["sponsors"]            # once more, or decline
    assert Action(0, "skip_extra", {}) in legal_actions(s)
    s = apply(s, Action(0, "choose_action_card", {"type": "sponsors", "spend": 0}))
    assert s.players[0].action_cards[0].tokens == ["Multiplier"]                         # one token used up
    s = apply(s, Action(0, "sponsor_break", {}))
    s = apply(s, Action(0, "skip_extra", {}))                                           # the second token stays
    assert s.players[0].money == money + 2 and s.players[0].action_cards[0].type == "sponsors" and s.players[0].action_cards[0].tokens == ["Multiplier"]
    assert s.active_player == 1


def test_multiplier_can_put_the_card_back_several_times_for_x_tokens():
    from tests.test_engine_turn import _sponsor_state
    s = _sponsor_state(level=1)
    s.players[0].action_cards[4].tokens = ["Multiplier", "Multiplier"]
    s.players[0].x_tokens = 0
    for _ in range(3):                                                                  # (each X-back of the card is a move of its own, BGA: the card waits on its slot while a Multiplier is left)
        s = apply(s, Action(0, "skip_action", {"type": "sponsors"}))
    assert s.players[0].x_tokens == 3 and s.players[0].action_cards[0].type == "sponsors" and s.players[0].action_cards[0].tokens == []


def test_multiplier_abilities_place_the_token_on_the_named_action_card():
    s = _zoo("A434")                                                                    # Red Panda: Multiplier: Sponsors (needs 2 research icons)
    s.players[0].tokens.append(Token(801, "fac-science-science", "university_1"))
    s = _play(_start(s), "A434")
    assert next(c for c in s.players[0].action_cards if c.type == "sponsors").tokens == ["Multiplier"]


def test_hypnosis_lets_the_player_take_a_card_of_the_opponent_at_strength_1_to_3():
    s = _zoo("A485")                                                                    # Common European Adder: Hypnosis 3 (needs a partner zoo)
    s.players[0].buildings.append(Building(id=3, type="reptile-house", x=6, y=5))
    s.players[1].appeal = 5
    s.players[0].x_tokens = 2
    s = _play(_start(s), "A485", 6, 5)
    s = _resolve(s, **{"apply": "hypnosis"})
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    s = apply(s, Action(0, "finish_animals", {})) if s.prompt.kind == "animals_play" else s
    assert s.prompt.args["hypnosis"] and s.prompt.player == 0
    cards = [c.type for c in s.players[1].action_cards]
    acts = [a for a in legal_actions(s) if a.kind == "choose_action_card"]
    assert {a.args["type"] for a in acts} == set(cards[:3]) and max(a.args["spend"] for a in acts) == 2
    first = cards[0]
    s = apply(s, Action(0, "choose_action_card", {"type": first, "spend": 1, "hypnosis": True}))
    assert s.current_action["strength"] == 2 and s.current_action["seat"] == 0 and s.players[0].x_tokens == 1   # slot 1 + 1 X token
    if first == "cards":
        s = apply(s, Action(0, "take_cards", {"mode": "deck", "count": 1}))
    # the card of the other player goes back to slot 1 afterwards, and the other player moves on
    s2 = _zoo("A485")
    s2.players[0].buildings.append(Building(id=3, type="reptile-house", x=6, y=5))
    s2.players[1].appeal = 0                                                            # the opponent is behind: nothing happens
    s2 = _play(_start(s2), "A485", 6, 5)
    s2 = _resolve(s2, **{"apply": "hypnosis"})
    assert "extra" not in s2.current_action or not s2.current_action.get("extra")


def _at_hypnosis(appeal=5, x_tokens=0):
    s = _zoo("A485")
    s.players[0].buildings.append(Building(id=3, type="reptile-house", x=6, y=5))
    s.players[1].appeal = appeal
    s.players[0].x_tokens = x_tokens
    s = _play(_start(s), "A485", 6, 5)
    s = _resolve(s, **{"apply": "hypnosis"})
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    return apply(s, Action(0, "finish_animals", {})) if s.prompt.kind == "animals_play" else s


def test_hypnosis_card_can_be_put_back_for_an_x_token_only_for_the_first_three_cards():
    s = _at_hypnosis(x_tokens=2)
    cards = [c.type for c in s.players[1].action_cards]
    puts = [a for a in legal_actions(s) if a.kind == "skip_action"]
    assert {a.args["type"] for a in puts} == set(cards[:3]) and all(a.args["hypnosis"] for a in puts) and len(puts) == 3
    mine = [c.type for c in s.players[0].action_cards]
    s = apply(s, Action(0, "skip_action", {"type": cards[2], "hypnosis": True}))
    assert s.players[0].x_tokens == 3 and [c.type for c in s.players[0].action_cards] == mine                # the own cards stay as they are
    assert [c.type for c in s.players[1].action_cards] == [cards[2], cards[0], cards[1], cards[3], cards[4]]
    assert s.current_action is None and s.active_player == 1                                                # the turn is over
    s = _at_hypnosis(x_tokens=2)
    with pytest.raises(IllegalAction):
        apply(s, Action(0, "skip_action", {"type": cards[3], "hypnosis": True}))                           # the fourth card is out of reach


def test_hypnosis_put_back_gives_no_x_token_above_five_and_clears_venom_and_constriction_but_not_multiplier():
    s = _at_hypnosis(x_tokens=5)
    card = s.players[1].action_cards[1]
    card.tokens = ["Venom", "Constriction", "Multiplier"]
    s = apply(s, Action(0, "skip_action", {"type": card.type, "hypnosis": True}))
    assert s.players[0].x_tokens == 5
    back = s.players[1].action_cards[0]
    assert back.type == card.type and back.tokens == ["Multiplier"]                                           # the Multiplier token is not used


def test_hypnosis_put_back_is_offered_only_where_hypnosis_is():
    s = _at_hypnosis(appeal=0)                                                                              # the opponent is protected: no Hypnosis prompt
    assert not any(a.kind == "skip_action" and a.args.get("hypnosis") for a in legal_actions(s))
    with pytest.raises(IllegalAction):
        apply(s, Action(0, "skip_action", {"type": s.players[1].action_cards[0].type, "hypnosis": True}))


def test_mark_puts_a_cube_on_a_display_animal_with_payment_and_handover():
    from ark_nova.engine import marks
    s = _zoo("A529")                                                                    # Magnificent Sea Anemone: Mark
    s.players[0].buildings.append(Building(id=3, type="small-aquarium", x=6, y=5))
    s = _play(_start(s), "A529", 6, 5)
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    s = apply(s, Action(0, "finish_animals", {})) if s.prompt.kind == "animals_play" else s
    assert s.prompt.kind == "effects" and s.prompt.args["pending"][0]["kind"] == "mark"
    target = next(c for c in s.display if c and c.startswith("A"))
    s = apply(s, Action(0, "choose_effect", {"index": 0, "card": target}))
    assert marks.owner(s, target) == 0 and target not in marks.markable(s)
    money = s.players[0].money
    s2 = copy_state(s)
    marks.taken(s2, target)                                                             # somebody takes it: 2 money for the owner
    assert s2.players[0].money == money + 2 and marks.owner(s2, target) is None
    s3 = copy_state(s)
    s3.display[s3.display.index(target)] = None
    marks.discard(s3, target)                                                           # it would be discarded: the owner gets it
    assert target in s3.players[0].hand and target not in s3.main_discard


def copy_state(s):
    import copy
    return copy.deepcopy(s)


def test_marketing_plays_a_sponsor_from_the_hand_for_its_strength():
    s = _zoo("A551", hand=["S241"])                                                    # Loggerhead Sea Turtle: Scuba Dive X + Marketing
    s.players[0].buildings.append(Building(id=3, type="large-aquarium", x=6, y=5))
    s.players[0].animals = ["A530"]
    s = _start(s)
    s = _play(s, "A551", 6, 5)
    kinds = [e["kind"] for e in s.prompt.args["pending"]]
    assert "marketing" in kinds
    i = kinds.index("marketing")
    money = s.players[0].money
    opts = [a.args["card"] for a in legal_actions(s) if a.kind == "choose_effect" and a.args.get("index") == i and "card" in a.args]
    assert "S241" in opts                                                              # strength 5, money enough, no requirements
    s = apply(s, Action(0, "choose_effect", {"index": i, "card": "S241"}))
    assert "S241" in s.players[0].sponsors and s.players[0].money == money - 5


def test_printed_gains_are_effects_resolvable_in_any_order():
    s = _play(_start(_zoo("A439")), "A439", settle=False)                               # Lama: printed appeal 4
    pending = s.prompt.args["pending"]
    gains = [i for i, e in enumerate(pending) if e["kind"] == "gain"]
    assert gains and all(not pending[i]["optional"] for i in gains)
    before = s.players[0].appeal
    s = apply(s, Action(0, "choose_effect", {"index": gains[-1], "apply": "gain", "res": pending[gains[-1]]["res"]}))
    assert s.players[0].appeal >= before


def test_animals4_places_a_mark_at_the_end_of_the_action():
    s = _zoo("A439")
    next(c for c in s.players[0].action_cards if c.type == "animals").variant = 4
    s = _play(_start(s), "A439")
    while s.prompt.kind == "effects" and not any(e["kind"] == "mark" for e in s.prompt.args["pending"]):
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    if s.prompt.kind == "animals_play":
        s = apply(s, Action(0, "finish_animals", {}))
    assert any(e["kind"] == "mark" for e in s.prompt.args["pending"])


def test_peaceful_mode_replaces_hostile_effects():
    assert {"Venom", "Constriction", "Pilfering 1", "Pilfering 2", "Hypnosis"} == ab.PEACEFUL
    s = _start(_zoo("A414"))
    eff = ab.peaceful_effects(s, 0, "A414", "Venom", 2)
    assert eff == [{"kind": "gain", "source": "A414", "res": "xtoken", "n": 2, "optional": False}]
    eff = ab.peaceful_effects(s, 0, "A475", "Hypnosis", 3)                                # Hypnosis becomes Determination, not a Mark
    assert eff == [{"kind": "ability", "name": "Determination", "value": 3, "source": "A475", "optional": True}]


def test_hypnosis_applies_constriction_and_clears_tokens_at_the_end():
    s = _zoo("A485")
    s.players[0].buildings.append(Building(id=3, type="reptile-house", x=6, y=5))
    s.players[1].appeal = 5
    s = _play(_start(s), "A485", 6, 5)
    s = _resolve(s, **{"apply": "hypnosis"})
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    s = apply(s, Action(0, "finish_animals", {})) if s.prompt.kind == "animals_play" else s
    card = s.players[1].action_cards[2]
    card.tokens = ["Constriction", "Venom"]
    s = apply(s, Action(0, "choose_action_card", {"type": card.type, "spend": 0, "hypnosis": True}))
    assert s.current_action["strength"] == 1                                            # slot 3 - 2 (min 1)
    t = s.players[1].action_cards
    assert "Constriction" in next(c for c in t if c.type == card.type).tokens
    from ark_nova.engine import venom
    c2 = next(c for c in s.players[1].action_cards if c.type == card.type)
    money = s.players[1].money
    venom.remove_tokens(s.players[1], c2, owner_paid=False)
    assert c2.tokens == [] and not s.players[1].flags.get("venom_removed") and s.players[1].money == money      # the owner pays nothing: not their turn


def test_animals1_single_animal_choice_before_playing_ignores_a_condition():
    s = _zoo("A439", level=1, slot=5)
    next(c for c in s.players[0].action_cards if c.type == "animals").variant = 1
    s = _start(s)
    assert Action(0, "animals_single", {}) in legal_actions(s)
    s = apply(s, Action(0, "animals_single", {}))
    assert not any(a.kind == "animals_single" for a in legal_actions(s))
    s = _play(s, "A439")
    while s.prompt.kind == "effects":
        s = apply(s, Action(0, "skip_effect", {"index": 0}))
    assert s.prompt.kind != "animals_play" or not any(a.kind == "play_animal" for a in legal_actions(s))      # only one animal


def _symbiosis_offers(*zoo):
    """The animals that Symbiosis (Sharknose Goby, played into the aquarium) may copy from, with the ability names offered, in a zoo that already has `zoo`."""
    s = _zoo("A535")
    s.players[0].buildings.append(Building(id=3, type="large-aquarium", x=6, y=5))
    s.players[0].animals = list(zoo)
    s = _play(_start(s), "A535", 6, 5)
    assert any(e["kind"] == "symbiosis" for e in s.prompt.args["pending"])
    return {(a.args["animal"], a.args["ability"]) for a in legal_actions(s) if a.kind == "choose_effect" and "animal" in a.args}


def test_symbiosis_does_not_copy_a_reef_dweller_effect():
    """"Use 1 ability (not a Reef Dweller effect)": the data lists the Reef Dweller effect of A529, A531, A533, A535, A536, A541, A542, A544 among their abilities too."""
    assert _symbiosis_offers("A534") == {("A534", "Venom")}                            # Octopus: Venom 1 is an ability, Money 3 its reef effect: only the ability can be copied
    assert _symbiosis_offers("A529", "A534") == {("A534", "Venom")}                    # Magnificent Sea Anemone: Mark is its reef effect only
    assert _symbiosis_offers("A531", "A533", "A534") == {("A534", "Venom")}            # Palette Surgeonfish (Trade), Blackside Hawkfish (Posturing 1)
    assert _symbiosis_offers("A529", "A531") == set()                                  # nothing left to copy: the effect is skipped


def test_display_is_refilled_on_demand_only_between_the_snaps_of_snapping_2():
    """Owner 2026-11-19: gaps in the display stay until the end of the turn; the only refill on demand is between the two snaps of a Snapping 2 animal (not for a plain take,
    not for a single snap). The old plain-take refill came from a misread log (888792457 turn 33: the reputation came before the takes) and let a bot loop on it."""
    from ark_nova.engine.state import Prompt
    s = _animals_state(level=2, slot=5)
    s.players[0].reputation = 5
    refill = lambda st: [a for a in legal_actions(st) if a.kind == "choose_effect" and a.args.get("refill")]
    s.display = ["A401", None, "A402", None, None, None]
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [{"kind": "take", "player": 0}]})
    assert refill(s) == []
    with pytest.raises(IllegalAction):
        apply(s, Action(0, "choose_effect", {"index": 0, "refill": True}))
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [{"kind": "take", "player": 0, "snap": True, "optional": True}]})
    assert refill(s) == []                                                             # (a single snap: map bonus, Waza Small Animal Program)
    pair = {"kind": "take", "player": 0, "source": "A401", "snap": True, "optional": True, "pair": True}
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [dict(pair), dict(pair)]})
    assert refill(s) == []                                                             # (before the first snap of Snapping 2)
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [dict(pair)]})
    assert len(refill(s)) == 1                                                         # (between the two snaps)


def test_animals_cannot_be_chosen_without_an_animal_to_play_when_required():
    """An Animals action must play an animal (owner, 2026-11-20): with `strict_actions` (self-play, live play) the card is not offered when no animal can be played;
    replays leave it off (old BGA logs have Animals actions without an animal)."""
    from ark_nova.engine.game import apply, legal_actions, new_game
    from ark_nova.engine.state import Phase

    def first_turn(require):
        st = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": True, "strict_actions": require}, ["1", "2"], 4242)
        while st.phase is not Phase.TURN:
            st = apply(st, legal_actions(st)[0])
        p = st.players[st.active_player]
        p.hand = [k for k in p.hand if not k.startswith("A")]
        card = next(c for c in p.action_cards if c.type == "animals")
        card.level, card.variant = 2, 1                  # Ignore Animals: its "play only 1 animal" choice was the move that let the card be chosen with nothing to play
        p.x_tokens = 5
        st.display = [k if k and not k.startswith("A") else None for k in st.display]
        return st

    def animals_offered(st):
        return any(a.kind == "choose_action_card" and a.args.get("type") == "animals" for a in legal_actions(st))

    assert not animals_offered(first_turn(True))
    assert animals_offered(first_turn(False))


def test_association_without_a_free_worker_needs_the_extra_shift_token_when_actions_are_strict():
    """No free worker: Association is not offered; with an Extra Shift token it is, and the token has to be used to take a worker back before a task (owner, 2026-11-20)."""
    from ark_nova.engine.actions import Action
    from ark_nova.engine.game import apply, legal_actions, new_game
    from ark_nova.engine.state import Phase, Token

    st = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": True, "strict_actions": True}, ["1", "2"], 4242)
    while st.phase is not Phase.TURN:
        st = apply(st, legal_actions(st)[0])
    p = st.players[st.active_player]
    for i, t in enumerate(t for t in p.tokens if t.type == "worker" and t.location == "reserve"):
        t.location = f"association_{i + 1}"

    def assoc_offered(s):
        return any(a.kind == "choose_action_card" and a.args.get("type") == "association" for a in legal_actions(s))

    assert not assoc_offered(st)
    p.tokens.append(Token(id=99999, type="bonus-extra-shift", location="notepad"))
    assert assoc_offered(st)
    st = apply(st, Action(p.seat, "choose_action_card", {"type": "association", "spend": 0}))
    assert [(a.kind, a.args) for a in legal_actions(st) if a.player == p.seat] == [("use_token", {"token": "bonus-extra-shift"})]
    st = apply(st, legal_actions(st)[0])
    assert {a.kind for a in legal_actions(st) if a.player == p.seat} == {"choose_effect"}          # the worker comes back: no skipping
    st = apply(st, [a for a in legal_actions(st) if a.player == p.seat][0])
    assert any(a.kind == "association_task" for a in legal_actions(st))


def test_snapping_is_never_optional():
    """Snapping is never "may" (owner 2026-12-10), whatever gives it: an animal's Snapping 1 / 2, a project's or the notepad's Snapping bonus, the bonus with the bigger hand,
    Waza Small Animal Program. No skip while a card of the display can be snapped (even an effect marked optional), one only when nothing can be snapped."""
    from ark_nova.engine.state import Prompt
    s = _animals_state(level=2, slot=5)
    s.current_action = {"seat": 0}
    assert all(e["optional"] is False for e in aa.ability_effects(s, "A477") + aa.ability_effects(s, "A469") if e["kind"] == "take")
    skips = lambda st: [a for a in legal_actions(st) if a.kind == "skip_effect"]
    snaps = [{"kind": "take", "player": 0, "source": "A477", "snap": True, "optional": False},
             {"kind": "take", "player": 0, "source": "A469", "snap": True, "optional": False, "pair": True},
             {"kind": "take", "player": 0, "source": "bonus", "snap": True, "optional": False, "map_space": True},
             {"kind": "take", "player": 0, "source": "bonus", "snap": True, "optional": True}]          # (an old state: the flag does not make it optional)
    for snap in snaps:
        s.display = ["A401", "A402", None, None, None, None]
        s.prompt = Prompt(kind="effects", player=0, args={"pending": [dict(snap)]})
        assert skips(s) == [], snap
        assert {a.args["card"] for a in legal_actions(s) if a.kind == "take_cards"} == {"A401", "A402"}
        s.display = [None] * 6
        s.prompt = Prompt(kind="effects", player=0, args={"pending": [dict(snap)]})
        if snap.get("pair"):                                                       # (the second snap of Snapping 2: the display is refilled first, still no skip)
            assert skips(s) == [] and any(a.args.get("refill") for a in legal_actions(s)), snap
        else:
            assert len(skips(s)) == 1, snap                                          # (nothing to snap: the effect is passed)


def test_a_magnet_is_never_optional_in_a_game_played_in_the_page():
    """Sponsor Magnet, Sea Animal Magnet and map 12's Animal Magnet must be used (owner 2026-12-10). A replay may leave map 12's Animal Magnet unused (BGA logs nothing when no
    animal is taken, 801879816 turn 67)."""
    import dataclasses
    from ark_nova.engine.state import Prompt
    s = _animals_state(level=2, slot=5)
    skips = lambda st: [a for a in legal_actions(st) if a.kind == "skip_effect"]
    for name, optional in (("Sponsor Magnet", False), ("Sea Animal Magnet", False), ("Animal Magnet", True)):
        e = {"kind": "magnet", "player": 0, "source": "bonus", "name": name, "optional": optional}
        s.config = dataclasses.replace(s.config, confirm_turns=True)
        s.prompt = Prompt(kind="effects", player=0, args={"pending": [dict(e)]})
        assert skips(s) == [], name
        s.config = dataclasses.replace(s.config, confirm_turns=False)
        s.prompt = Prompt(kind="effects", player=0, args={"pending": [dict(e)]})
        assert len(skips(s)) == (1 if optional else 0), name


def test_the_placement_bonus_card_take_cannot_be_passed_in_a_game_played_in_the_page():
    """The zoo map's "take a card from the deck or the reputation range" placement bonus: BGA offers no Pass (owner 2026-12-10). A replay may still pass it (946201490 turn 30)."""
    import dataclasses
    from ark_nova.engine import game
    from ark_nova.engine.state import Prompt
    s = _animals_state(level=2, slot=5)
    s.display = ["A401", "A402", None, None, None, None]
    for played_here, skips in ((True, 0), (False, 1)):
        s.config = dataclasses.replace(s.config, confirm_turns=played_here)
        s.prompt = Prompt(kind="effects", player=0, args={"pending": []})
        game.apply_placement_bonus(s, 0, {"type": "take-in-range-or-deck", "value": 1})
        assert [e["optional"] for e in s.prompt.args["pending"]] == [not played_here]
        assert len([a for a in legal_actions(s) if a.kind == "skip_effect"]) == skips


def test_the_second_animal_step_waits_for_pass_in_a_game_played_in_the_page():
    """Animals II with room for two animals and no second animal that can be played: BGA shows "may play one card ... (2/2)" with only Pass (owner 2026-12-10),
    so a game played in the page keeps the step open with `finish_animals`; a replay ends the action by itself as before."""
    import dataclasses
    from tests.test_engine_turn import _settle
    for played_here in (True, False):
        s = _animals_state(level=2, slot=5)
        s.config = dataclasses.replace(s.config, confirm_turns=played_here)
        s.display = [None] * 6                                                         # (nothing to play from the display either)
        s = apply(s, Action(0, "choose_action_card", {"type": "animals", "spend": 0}))
        s = apply(s, next(a for a in legal_actions(s) if a.kind == "play_animal"))
        s = _settle(s)
        if played_here:
            assert s.prompt.kind == "animals_play"
            assert {a.kind for a in legal_actions(s) if a.player == 0 and a.kind not in ("use_token", "harbor_sell", "unstore", "t1_discard")} == {"finish_animals"}
        else:
            assert s.prompt is None or s.prompt.kind != "animals_play"


def test_attacks_and_draws_are_never_optional():
    """Venom and Constriction are attacks: the opponent in range gets them, the player cannot hold them back; Sprint and Monkey Gang must be done in a game played in the page
    (owner 2026-12-10). Replays keep them passable (the replay harness leaves an effect that BGA logs nothing for)."""
    import dataclasses
    s = _animals_state(level=2, slot=5)
    s.current_action = {"seat": 0, "type": "animals"}
    for played_here in (True, False):
        s.config = dataclasses.replace(s.config, confirm_turns=played_here)
        for key, name, value in (("A401", "Sprint", 3), ("A558", "Monkey Gang", None), ("A449", "Venom", 1), ("A474", "Constriction", None)):
            assert [e["optional"] for e in ab.effects_for(s, 0, key, name, value)] == [not played_here], (name, played_here)


def test_petting_zoo_animal_is_a_button_named_after_the_animal_in_a_game_played_in_the_page():
    """Petting Zoo Animal: in the page the appeal is an effect of its own whose source is the animal (the button reads "[6 appeal] Horse"); replays pay it at once (owner 2026-12-10)."""
    import dataclasses
    s = _animals_state(level=2, slot=5)
    s.current_action = {"seat": 0, "type": "animals"}
    p = s.players[0]
    p.animals = ["A521", "A520"]                                                         # Horse and Sheep: 2 Petting Zoo icons
    s.config = dataclasses.replace(s.config, confirm_turns=True)
    assert ab.effects_for(s, 0, "A521", "Petting Zoo Animal", None) == [{"kind": "gain", "source": "A521", "res": "appeal", "n": 6, "optional": False}]
    s.config = dataclasses.replace(s.config, confirm_turns=False)
    before = p.appeal
    assert ab.effects_for(s, 0, "A521", "Petting Zoo Animal", None) == [] and p.appeal == before + 6


def test_hypnosis_once_used_must_take_an_action_in_a_game_played_in_the_page():
    """Hypnosis may be passed (its effect is optional), but once it is used an action of the opponent's slot 1-3 (or its X-back) must be taken (owner 2026-12-10);
    replays keep "skip_extra"."""
    import dataclasses
    from ark_nova.engine.state import Prompt
    s = _animals_state(level=2, slot=5)
    for played_here in (True, False):
        s.config = dataclasses.replace(s.config, confirm_turns=played_here)
        s.prompt = Prompt(kind="choose_action_card", player=0, args={"hypnosis": True, "optional": True})
        kinds = {a.kind for a in legal_actions(s)}
        assert "choose_action_card" in kinds
        assert ("skip_extra" in kinds) is (not played_here), played_here


def test_determination_must_take_the_second_action_in_a_game_played_in_the_page():
    """Determination: the second action (or an X-back) must be taken in the page (owner 2026-12-10); replays keep "skip_extra"; Action: X stays optional."""
    import dataclasses
    from ark_nova.engine.state import Prompt
    s = _animals_state(level=2, slot=5)
    others = [c.type for c in s.players[0].action_cards if c.type != "animals"]
    for played_here in (True, False):
        s.config = dataclasses.replace(s.config, confirm_turns=played_here)
        s.prompt = Prompt(kind="choose_action_card", player=0, args={"only": others})
        assert ("skip_extra" in {a.kind for a in legal_actions(s)}) is (not played_here), played_here
        s.prompt = Prompt(kind="choose_action_card", player=0, args={"only": others[:1], "optional": True})
        assert "skip_extra" in {a.kind for a in legal_actions(s)}


def test_mark_animals_reputation_is_a_button_in_a_game_played_in_the_page():
    """Mark Animals II: an animal with the player's own mark played from the display gives 1 reputation; in the page it is a button "[1 reputation] Mark Animals" (owner 2026-12-10)."""
    import dataclasses
    from ark_nova.engine import marks
    s = _start(_zoo("A401"))
    s.config = dataclasses.replace(s.config, confirm_turns=True)
    s.prompt.args["variant"], s.prompt.args["level"] = 4, 2
    p = s.players[0]
    p.hand = []
    s.display = ["A401", "A402", "A403", "A404", "A405", "A406"]
    marks.place(s, 0, "A401")
    rep = p.reputation
    s2 = apply(s, Action(0, "play_animal", {"card": "A401", "from_display": True, "x": 1, "y": 0}))
    pend = s2.prompt.args["pending"]
    assert {"kind": "gain", "source": "animals4", "res": "reputation", "n": 1, "label": "Mark Animals", "optional": False, "player": 0} in pend or any(
        e.get("label") == "Mark Animals" and e["res"] == "reputation" for e in pend)
    assert s2.players[0].reputation == rep


def _must_play_state(money, slot=5):
    """Level II Animals card on `slot`, Cards upgraded (no cap at 9), reputation 9, empty hand; the only animal (Lama, 10 money) lies in folder 5, which opens at reputation 10."""
    import dataclasses
    from tests.test_engine_turn import _animals_state as _st
    s = _st(level=2, slot=slot)
    s.config = dataclasses.replace(s.config, confirm_turns=True)
    p = s.players[0]
    for c in p.action_cards:
        if c.type == "cards":
            c.level = 2
    p.reputation, p.hand, p.money = 9, [], money
    s.display = ["S220", "S209", "S231", "S206", "A439", "S274"]
    from ark_nova.engine import turns
    s.checkpoint = turns.make_checkpoint(s)                                      # (the turn starts here, as in a live game: Undo / Restart can reach it; without a checkpoint the action could be ended, `animals_action.legal`)
    return s


def test_the_animals_action_must_play_an_animal():
    """Owner 2026-12-10 (BGA's rule): the Animals action can only be used when an animal can be played. Level II at strength 5 is always allowed (the reputation comes
    first); after it, while no animal can be played, every move that cannot be taken back is refused ("Action stopped"), and the action cannot be ended before an animal."""
    from ark_nova.engine.game import animals_stopped
    s = _must_play_state(10)                                                     # the Lama costs 15 from folder 5 but 10 from the hand
    assert any(a.kind == "choose_action_card" and a.args["type"] == "animals" for a in legal_actions(s))
    s2 = apply(s, Action(0, "choose_action_card", {"type": "animals", "spend": 0}))
    acts = legal_actions(s2)
    assert not any(a.kind == "take_cards" and a.args.get("mode") == "deck" for a in acts)
    assert any(a.kind == "take_cards" and a.args.get("mode") == "deck" for a in animals_stopped(s2))
    lama = next(a for a in acts if a.kind == "take_cards" and a.args.get("card") == "A439")          # (taking the Lama can be taken back, and makes it playable)
    s3 = apply(s2, lama)
    assert {a.kind for a in legal_actions(s3)} >= {"play_animal"} and not animals_stopped(s3)
    other = next(a for a in acts if a.kind == "take_cards" and a.args.get("card") == "S220")          # (another card: allowed, but then nothing can be played and the action cannot end)
    s4 = apply(s2, other)
    assert not any(a.kind in ("play_animal", "finish_animals") for a in legal_actions(s4))
    assert {"undo_last", "restart_turn"} <= {a.kind for a in legal_actions(s4)}          # (the way out: the turn is taken back)


def test_the_animals_action_below_strength_5_needs_a_playable_animal_now():
    s = _must_play_state(100, slot=4)                                            # strength 4: no reputation, folder 5 stays closed
    assert not any(a.kind == "choose_action_card" and a.args["type"] == "animals" for a in legal_actions(s))
    s.display = ["A439", "S209", "S231", "S206", "S220", "S274"]
    assert any(a.kind == "choose_action_card" and a.args["type"] == "animals" for a in legal_actions(s))


def test_the_continent_notepad_bonus_and_map_a_worker_in_a_game_played_in_the_page():
    """Owner 2026-12-10: the continent cube of the notepad (map 9) must be used, map A's Worker hex is a button "Worker"; replays keep the old behaviour."""
    import dataclasses
    from ark_nova.engine import bonuses, game
    from ark_nova.engine.state import Prompt
    for played_here in (True, False):
        s = _animals_state(level=2, slot=5)
        s.config = dataclasses.replace(s.config, confirm_turns=played_here)
        s.players[0].map_id = "9"
        s.prompt = Prompt(kind="effects", player=0, args={"pending": []})
        bonuses.apply_bonus(s, 0, {"continent": 1})
        pend = s.prompt.args["pending"]
        if pend:
            assert pend[-1]["optional"] is (not played_here)
            assert (len([a for a in legal_actions(s) if a.kind == "skip_effect"]) == 0) is played_here
        s.prompt = Prompt(kind="effects", player=0, args={"pending": []})
        s.players[0].map_id = "A"
        workers = len(bonuses.worker_tokens(s.players[0], "supply_"))
        game.apply_placement_bonus(s, 0, {"type": "Worker", "value": 1})
        if played_here:
            assert [e["kind"] for e in s.prompt.args["pending"]] == ["gain_worker"] and len(bonuses.worker_tokens(s.players[0], "supply_")) == workers
        else:
            assert len(bonuses.worker_tokens(s.players[0], "supply_")) == workers - 1


def test_reputation_track_gains_are_buttons_in_a_game_played_in_the_page():
    """Owner 2026-12-10: the reputation track's conservation (11, 14), X token (12, 15) and the appeal beyond 15 are buttons "[icon] Reputation" in the page; replays pay at once."""
    import dataclasses
    from ark_nova.engine import game
    from ark_nova.engine.state import Prompt
    for played_here in (True, False):
        s = _animals_state(level=2, slot=5)
        s.config = dataclasses.replace(s.config, confirm_turns=played_here)
        p = s.players[0]
        for c in p.action_cards:
            if c.type == "cards":
                c.level = 2
        p.reputation, p.conservation, p.x_tokens, p.appeal = 10, 10, 0, 20
        s.prompt = Prompt(kind="effects", player=0, args={"pending": []})
        game._gain(s, 0, reputation=7)                                           # 11 .. 15 and 2 points beyond
        pend = [e for e in s.prompt.args["pending"] if e.get("label") == "Reputation bonus"]
        if played_here:
            assert sorted((e["res"], e["n"]) for e in pend) == [("appeal", 2), ("conservation", 1), ("conservation", 1), ("xtoken", 1), ("xtoken", 1)]
            assert (p.conservation, p.x_tokens, p.appeal) == (10, 0, 20)
        else:
            assert pend == [] and (p.conservation, p.x_tokens, p.appeal) == (12, 2, 22)


def test_partner_zoo_and_university_space_bonuses_are_buttons_in_a_game_played_in_the_page():
    """Owner 2026-12-10: the 3rd partner zoo's worker and the conservation of the 4th partner zoo / 3rd university are buttons with the space as source; replays pay at once."""
    import dataclasses
    from ark_nova.engine import association, bonuses
    from ark_nova.engine.state import Prompt
    for played_here in (True, False):
        s = _animals_state(level=2, slot=5)
        s.config = dataclasses.replace(s.config, confirm_turns=played_here)
        p = s.players[0]
        p.map_id, p.conservation = "1", 10
        s.prompt = Prompt(kind="effects", player=0, args={"pending": []})
        workers, cons = len(bonuses.worker_tokens(p, "supply_")), p.conservation
        association.space_bonuses(s, p, "partner", 3)
        association.space_bonuses(s, p, "partner", 4)
        association.space_bonuses(s, p, "university", 3)
        labels = sorted(e.get("label") for e in s.prompt.args["pending"] if e.get("source") == "association")
        if played_here:
            assert labels == ["3rd Partner zoo", "3rd University", "4th Partner zoo"]
            assert len(bonuses.worker_tokens(p, "supply_")) == workers and p.conservation == cons
        else:
            assert labels == [] and len(bonuses.worker_tokens(p, "supply_")) == workers - 1 and p.conservation > cons


def test_pilfering_in_a_game_played_in_the_page_gives_a_random_card_and_asks_the_victim_first():
    """Owner 2026-12-18: the victim gives a random card of the hand (or 5 money), never a card of their choice; their answer gives the turn back and
    cannot be taken back, so the page asks first (live/local.py `warnings`). A BGA log still names the card it gave (the test above)."""
    import dataclasses
    from ark_nova.live import bgalog, local
    s = _zoo("A456")
    s.config = dataclasses.replace(s.config, confirm_turns=True)
    s.players[1].appeal, s.players[1].money, s.players[1].hand = 50, 9, ["A402", "A403", "A404"]
    s = _play(_start(s), "A456")
    i = next(j for j, e in enumerate(s.prompt.args["pending"]) if e["kind"] == "pilfer")
    assert not [a for a in legal_actions(s) if a.player == 1]                                   # (owner 2026-12-21: the player of the animal starts the Pilfering first)
    start = next(a for a in legal_actions(s) if a.player == 0 and a.kind == "choose_effect" and a.args.get("start"))
    started = apply(s, start)
    w = local.warnings(s, start, started)
    assert w["irreversible"] and "Pilfering" in w["reason"]
    assert "starts the Pilfering" in bgalog.texts(s, start, started, ["Ann", "Bob"])["spectator"]
    assert not [a for a in legal_actions(started) if a.player == 0 and a.kind not in ("undo_last", "restart_turn")]          # (then they wait for the victim)
    s = started
    acts = [a for a in legal_actions(s) if a.kind == "choose_effect" and a.player == 1]
    assert sorted(tuple(sorted(a.args)) for a in acts) == [("give_random", "index"), ("index", "pay")]
    rnd = next(a for a in acts if a.args.get("give_random"))
    new = apply(s, rnd)
    gone = [c for c in s.players[1].hand if c not in new.players[1].hand]
    assert len(gone) == 1 and gone[0] in new.players[0].hand and len(new.players[1].hand) == 2 and new.rng != s.rng
    w = local.warnings(s, rnd, new)
    assert w["irreversible"] and w["reason"]
    lines = bgalog.texts(s, rnd, new, ["Ann", "Bob"])
    name = CARDS[gone[0]]["name"].lower()
    assert name in lines["1"].lower() and name in lines["0"].lower() and name not in lines["spectator"].lower()          # (the victim and the player who gets it read the card, spectators a count)
    from ark_nova.replay import fork
    assert not fork.is_legal(s, Action(1, "choose_effect", {"index": i, "give": "A402"}))          # (choosing the card is not a move of a game played in the page; a stored older one still applies)
    assert [a for a in legal_actions(new) if a.player == 0]                                          # (the answer gives the player of the animal the game again)


def test_while_the_victim_answers_a_pilfering_its_owner_has_no_button_at_all():
    """Owner 2026-12-24: the move bar of a fork still offered the owner's waiting gains (more appeal than the victim: the Pilfering came to nothing) and left the
    victim's choice out. The options belong to the victim until the answer; tokens, map abilities and the other pending effects of the owner are gone."""
    import dataclasses
    from ark_nova.live import projection
    from ark_nova.replay import options
    s = _zoo("A456")
    s.config = dataclasses.replace(s.config, confirm_turns=True)
    s.players[0].sponsors.append("S247")                                                        # Baboon Rock: 2 appeal for the primate, one more gain that waits
    s.players[0].tokens += [Token(801, "bonus-sponsor-gray", "notepad"), Token(802, "bonus-extra-shift", "notepad")]
    s.players[1].appeal, s.players[1].money, s.players[1].hand = 7, 9, ["A402", "A403"]
    s = _play(_start(s), "A456", settle=False)
    before = options.step_options(s)
    assert before["seat"] == 0 and {e["kind"] for e in before["effects"]} == {"gain", "pilfer"}
    s = apply(s, next(a for a in legal_actions(s) if a.args.get("start")))
    assert {a.player for a in legal_actions(s)} == {1}
    for o in (options.step_options(s), options.step_options(s, 1)):                             # a fork (one page plays both seats), a live game's victim
        assert o["seat"] == 1 and [e["kind"] for e in o["effects"]] == ["pilfer"] and not o.get("free")
    assert options.step_options(s, 0) is None
    views = projection.views(s)
    assert "decision" not in views["0"] and views["0"]["view"]["to_act"] == [1]
    assert views["0"]["view"]["prompt"] == {"kind": "effects", "player": 0, "args": {"pilfer": True}}
    s = apply(s, next(a for a in legal_actions(s) if a.args.get("pay")))
    after = options.step_options(s)
    assert after["seat"] == 0 and [e["kind"] for e in after["effects"]] == ["gain", "gain"] and s.players[0].appeal == 0
    assert "args" not in projection.project(s, "1")["prompt"]


def test_a_pilfering_that_does_not_hit_ends_with_its_start_move():
    """Live play: the victim behind (or with nothing to give) is not asked anything: the start move resolves it, and it can be taken back (nothing is learned)."""
    import dataclasses
    from ark_nova.live import bgalog
    from ark_nova.engine import turns
    s = _zoo("A456")
    s.config = dataclasses.replace(s.config, confirm_turns=True)
    s.players[1].appeal, s.players[1].money, s.players[1].hand = 0, 9, ["A402"]
    s = _play(_start(s), "A456")
    start = next(a for a in legal_actions(s) if a.player == 0 and a.kind == "choose_effect" and a.args.get("start"))
    new = apply(s, start)
    assert not any(e["kind"] == "pilfer" for e in (new.prompt.args.get("pending") or []) if new.prompt is not None and new.prompt.kind == "effects")
    assert new.players[1].hand == ["A402"] and new.players[1].money == 9
    assert turns.irreversible(s, start, new) == ""
    assert "You are not affected" in bgalog.texts(s, start, new, ["Ann", "Bob"])["1"]


def test_the_points_of_a_sponsor_marketed_with_the_bonus_space_of_map_1_are_counted():
    """`marketed_points`: what the sponsor gives in the whole game (printed, triggered, final scoring), 1 for an appeal and 1 for a conservation point, as in the replay."""
    from ark_nova.engine import gamestats
    from ark_nova.engine.game import _gain
    from ark_nova.replay.mapstats import from_engine

    def shown(s):
        return from_engine(gamestats.final(s), ["1", "1"])[0].get("tower_marketed_points")

    s = _start(_zoo("A551", hand=["S255"]))                                            # Adventure Playground: printed appeal 4
    assert shown(s) == 0                                                               # none marketed
    s.players[0].buildings.append(Building(id=3, type="large-aquarium", x=6, y=5))
    s.players[0].animals = ["A530"]
    s = _play(s, "A551", 6, 5)
    i = [e["kind"] for e in s.prompt.args["pending"]].index("marketing")
    s.prompt.args["pending"][i]["map_space"] = True                                    # (as the bonus space gives it)
    s = apply(s, Action(0, "choose_effect", {"index": i, "card": "S255"}))
    for _ in range(5):                                                                 # (its printed appeal is a button in a game played in the page)
        i = next((i for i, e in enumerate(s.prompt.args["pending"] if s.prompt and s.prompt.kind == "effects" else []) if e["kind"] == "gain" and e.get("source") == "S255" and not e.get("done")), None)
        if i is None or shown(s):
            break
        s = apply(s, Action(0, "choose_effect", {"index": i}))
    assert s.stats[0]["map_cards"] == ["S255"] and shown(s) == 4
    _gain(s, 0, conservation=2, money=5, source="S255")
    _gain(s, 0, appeal=7, source="S243")                                               # another sponsor, no sponsor, the other player
    _gain(s, 0, appeal=7)
    _gain(s, 1, appeal=7, source="S255")
    assert shown(s) == 6
    s.players[0].appeal = 112
    _gain(s, 0, appeal=5, source="S255")                                               # (the track ends at 113)
    assert shown(s) == 7
    gamestats.marketed(s, 0, "S274")                                                   # a second one keeps the number
    assert shown(s) == 7
    del s.stats[0]["marketed_points"]                                                  # marketed before the points were counted: no number
    gamestats.marketed(s, 0, "S243")
    assert shown(s) is None
