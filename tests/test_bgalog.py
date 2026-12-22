"""The live game log in BGA's words, and what each viewer may read of it (src/ark_nova/live/bgalog.py)."""
import random

from ark_nova.engine.game import apply, legal_actions, new_game
from ark_nova.live import bgalog

NAMES = ["Alice", "Bob"]


def _game(seed, steps):
    rng = random.Random(seed)
    st = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": False, "confirm_turns": True}, ["1", "2"], seed)
    for _ in range(steps):
        acts = legal_actions(st)
        if not acts:
            return
        a = rng.choice([x for x in acts if x.kind not in ("undo_last", "restart_turn")] or acts)
        new = apply(st, a)
        yield st, a, new, bgalog.texts(st, a, new, NAMES)
        st = new


def test_sentences_follow_the_bga_templates():
    seen = set()
    for _, a, _, t in _game(3, 500):
        full = t["full"]
        if a.kind == "choose_action_card":
            assert " chooses action card " in full and " with strength " in full
        if a.kind == "play_animal":
            assert " for " in full and " and places it in " in full
        if a.kind == "take_cards" and a.args.get("mode") == "deck":
            assert " from the deck" in full
        seen.add(a.kind)
    assert {"choose_action_card", "take_cards"} <= seen


def test_cards_of_a_private_draw_or_discard_are_only_read_by_their_owner():
    checked = 0
    for old, a, new, t in _game(7, 900):
        mine, theirs = str(a.player), str(1 - a.player)
        if a.kind == "take_cards" and a.args.get("mode") == "deck":
            drawn = set(new.players[a.player].hand) - set(old.players[a.player].hand)
            for c in drawn:
                assert bgalog.card(c) in t[mine] and bgalog.card(c) not in t[theirs] and bgalog.card(c) not in t["spectator"]
                checked += 1
            assert t[theirs].startswith(f"{NAMES[a.player]} draws ") and "card(s) from the deck" in t[theirs]
        if a.kind == "initial_discard":                   # (short for everyone: "X discards 4 cards")
            assert all(t[v].split(chr(10))[0] == f"{NAMES[a.player]} discards {len(a.args['cards'])} cards" for v in (mine, theirs, "spectator"))       # (the display refill that follows the second discard has a line of its own)
        if a.kind == "discard_cards":
            for c in a.args["cards"]:
                assert bgalog.card(c) in t[mine] and bgalog.card(c) not in t[theirs] and bgalog.card(c) not in t["spectator"]
                checked += 1
    assert checked > 10


def test_a_card_that_is_played_or_taken_from_the_display_is_public():
    for old, a, new, t in _game(11, 900):
        if a.kind in ("play_animal", "play_sponsor"):
            assert bgalog.card(a.args["card"]) in t[str(1 - a.player)] and bgalog.card(a.args["card"]) in t["spectator"]
        if a.kind == "take_cards" and a.args.get("mode") in ("snap", "range"):
            assert bgalog.card(a.args["card"]) in t[str(1 - a.player)]


def test_a_played_sponsor_logs_every_gain_it_brings_even_when_money_is_gained():
    """Federal Grants gives money on play: the line must not net the gain against a payment that was never made."""
    checked = 0
    for seed in range(1, 40):
        for old, a, new, t in _game(seed, 600):
            if a.kind != "play_sponsor":
                continue
            seat = a.player
            paid = old.display.index(a.args["card"]) + 1 if a.args.get("from_display") else 0
            gained = new.players[seat].money - old.players[seat].money + paid
            if gained > 0:
                import re
                lines = sum(int(n) for n in re.findall(r"gains (\d+) money", t["full"]))          # (a gain may come in several lines: two Science Library triggers, 2 + 2)
                assert f"gains {gained} money" in t["full"] or f"{gained} money" in t["full"] or lines == gained, (seed, t["full"])
                checked += 1
    assert checked, "no sponsor with a money gain was played in the sample games"


def test_a_building_over_a_placement_bonus_logs_the_gain_and_the_real_price():
    seen = 0
    for seed in range(1, 40):
        for old, a, new, t in _game(seed, 600):
            if a.kind != "place_building":
                continue
            gain = bgalog._placement_gains(old, a.player, a.args)
            for res, n in gain.items():
                word = "xtoken" if res == "x_tokens" else res
                assert f"gains {n} {word} (placement bonus)" in t["full"], (seed, t["full"])
                seen += 1
            if a.args["type"] == "pavilion":
                assert "gains 1 appeal (pavilion)" in t["full"]
    assert seen, "no building covered a simple placement bonus in the sample games"


def test_a_wave_card_among_the_replenished_cards_triggers_its_own_wave_with_its_own_lines():
    from types import SimpleNamespace
    from ark_nova import data
    from ark_nova.live.bgalog import Lines, _display_refill
    plain = [k for k, c in data.cards_by_key().items() if k.startswith("A") and not c.get("wave")][:8]
    wave = next(k for k, c in data.cards_by_key().items() if k.startswith("A") and c.get("wave"))
    old = SimpleNamespace(display=plain[:3] + [None] * 3, main_deck=[plain[3], wave, plain[4], plain[5], plain[6]])
    new = SimpleNamespace(display=[plain[2], plain[3], wave, plain[4], plain[5], plain[6]], main_deck=[])
    L = Lines(0, 'X')
    _display_refill(old, new, L, start=plain[1:3])
    text = " | ".join(i[2] for i in L.items)
    assert "has a Wave icon" in text and text.count("replenished with") == 2


def test_rows_are_the_lines_of_texts_one_by_one():
    checked = 0
    for st, a, new, t in _game(5, 400):
        rows = bgalog.rows(st, a, new, NAMES)
        if rows is None:
            continue
        for role in ("full", "0", "1", "spectator"):
            assert "\n".join(r[role] for r in rows if r[role]) == t[role]
        checked += 1
    assert checked > 100


def test_a_multiplier_card_goes_to_slot_1_only_after_the_last_repetition_or_the_pass():
    """Owner, 4 December 2026: with a Multiplier on the card the first run of the action logged "places action card ... at position 1" although the card stays for the
    repetition (as on BGA, and as the X-back with a Multiplier already did). And an action that triggers the break logged no such line at all (the break is the new
    current action)."""
    import copy
    from ark_nova.engine.game import apply, legal_actions
    from tests.test_action_card_choice import _turn
    st = copy.deepcopy(_turn())
    seat = st.prompt.player
    next(c for c in st.players[seat].action_cards if c.type == "sponsors").tokens.append("Multiplier")
    placed = "places action card Sponsors at position 1"

    def go(s, pred):
        a = next(a for a in legal_actions(s) if pred(a))
        n = apply(s, a)
        return n, bgalog.texts(s, a, n, ["A", "B"])["full"]

    def sponsors_with_break(s):
        s, t1 = go(s, lambda a: a.kind == "choose_action_card" and a.args.get("type") == "sponsors" and not a.args.get("spend"))
        s, t2 = go(s, lambda a: a.kind == "sponsor_break")
        t3 = ""
        if s.prompt.kind == "sponsors_play":                                # (the variant's side action could still follow)
            s, t3 = go(s, lambda a: a.kind == "finish_sponsors")
        return s, "\n".join([t1, t2, t3])

    st, text = sponsors_with_break(st)
    assert st.prompt.kind == "choose_action_card" and st.prompt.args.get("repeat")
    assert placed not in text                                               # the card waits for the repetition
    again, text2 = sponsors_with_break(st)
    assert "causing the break" in text2 and placed in text2                 # the second run triggers the break: the card goes back, with its line
    assert again.players[seat].action_cards[0].type == "sponsors"
    passed, text3 = go(st, lambda a: a.kind == "skip_extra")
    assert placed in text3 and passed.players[seat].action_cards[0].type == "sponsors"


def test_a_sponsor_s_break_income_names_the_sponsor_not_the_map():
    """BGA: "X gains 3 money (Federal Grants)"; the line said "(map income)" for every income but kiosk and appeal (Fork UI audit, map 1)."""
    checked = 0
    for seed in range(1, 60):
        for old, a, new, t in _game(seed, 900):
            if a.kind != "choose_effect" or a.args.get("apply") != "income_sponsor":
                continue
            name = bgalog.card(a.args["source"])
            if " gains " in t["full"]:                                         # (a sponsor that pays nothing has no line; the break's own lines may share the step)
                assert f"({name})" in t["full"] and "map income" not in t["full"], (seed, t["full"])
                checked += 1
        if checked >= 3:
            break
    assert checked, "no sponsor income was collected in the sample games"


def test_every_reward_of_the_reputation_track_has_the_source_reputation_bonus():
    """Owner 2026-12-13: the upgrade (5), worker (8), card (10, 13), conservation (11, 14), X token (12, 15) of the reputation track are logged "(reputation bonus)"."""
    import dataclasses
    from ark_nova.engine import game
    from ark_nova.engine.game import apply, legal_actions
    from ark_nova.engine.state import Prompt
    from ark_nova.live import bgalog
    from tests.test_engine_turn import _animals_state
    s = _animals_state(level=2, slot=5)
    s.config = dataclasses.replace(s.config, confirm_turns=True)
    p = s.players[0]
    for c in p.action_cards:
        if c.type == "cards":
            c.level = 2
    p.reputation, p.conservation, p.x_tokens, p.appeal = 4, 10, 0, 20
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [], "resume": {"kind": "end", "seat": 0}})
    game._gain(s, 0, reputation=11)
    lines = []
    for _ in range(8):
        act = legal_actions(s)[0]
        old, s = s, apply(s, act)
        lines.append(bgalog.texts(old, act, s, ["A", "B"])["full"])
        if not (s.prompt.args.get("pending") or []):
            break
    assert len(lines) >= 7 and all(x.endswith("(reputation bonus)") for x in lines), lines


def _venom_turn(seed, confirm=True):
    """A game at the start of a turn whose player has a Venom token on the card at strength 2 (and the money to pay for it). `confirm`: a live game (no "pay Venom"
    button there: the money goes by itself at the end of the action or of the turn); without it, the button of the fork / sandbox."""
    rng = random.Random(seed)
    st = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": False, "confirm_turns": confirm}, ["1", "2"], seed)
    for _ in range(400):
        if st.prompt is not None and st.prompt.kind == "choose_action_card" and st.phase == "turn":
            break
        acts = legal_actions(st)
        st = apply(st, rng.choice([x for x in acts if x.kind not in ("undo_last", "restart_turn")] or acts))
    p = st.players[st.active_player]
    p.action_cards[1].tokens.append("Venom")
    p.money = max(p.money, 5)
    return st


def test_paying_for_venom_is_logged_whether_the_button_or_the_end_of_the_turn_pays():
    st = _venom_turn(5, confirm=False)
    seat = st.active_player
    pay = next(a for a in legal_actions(st) if a.kind == "pay_venom")
    new = apply(st, pay)
    t = bgalog.texts(st, pay, new, NAMES)
    assert f"{NAMES[seat]} pays 2 money for Venom" in t["full"] and f"{NAMES[seat]} pays 2 money for Venom" in t[str(1 - seat)] and "You pay 2 money for Venom" in t[str(seat)]
    # a live game: a card without the token is played, the 2 money go at the end of the action or of the turn, and a line says so
    st = _venom_turn(5)
    seat, rng, said = st.active_player, random.Random(2), []
    for _ in range(60):
        acts = [a for a in legal_actions(st) if a.kind not in ("undo_last", "restart_turn", "pay_venom", "concede")]
        if st.active_player != seat or not acts:
            break
        first = [a for a in acts if not (a.kind == "choose_action_card" and a.args.get("type") == st.players[seat].action_cards[1].type)]
        a = rng.choice(first or acts)
        new = apply(st, a)
        said += [line for line in bgalog.texts(st, a, new, NAMES)["full"].split("\n") if "Venom" in line]
        st = new
    assert said == [f"{NAMES[seat]} pays 2 money for Venom"], said


def test_the_animal_waza_special_assignment_takes_from_the_deck_is_logged_for_everybody():
    """Owner 2026-12-21: the first animal of the chosen size comes from the deck and is public (BGA logs it), so every viewer reads its name."""
    from ark_nova import data
    from ark_nova.engine.actions import Action
    from ark_nova.engine.game import apply
    from ark_nova.engine.sponsor_extras import size_class
    from ark_nova.engine.state import Prompt
    from ark_nova.live import bgalog
    from tests.test_engine_turn import _animals_state
    s = _animals_state(level=2, slot=5)
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [{"kind": "waza", "source": "S227", "optional": False}], "resume": {"kind": "end", "seat": 0}})
    want = next(k for k in s.main_deck if k.startswith("A") and size_class(data.cards_by_key()[k]) == "large")
    act = Action(0, "choose_effect", {"index": 0, "waza": "large"})
    new = apply(s, act)
    assert want in new.players[0].hand
    t = bgalog.texts(s, act, new, ["A", "B"])
    name = data.cards_by_key()[want]["name"]
    for role in ("full", "0", "1", "spectator"):
        text = t[role] if role in t else t["full"]
        assert "focuses on large animals" in text.replace("You focus", "focuses") and name.lower() in text.lower() and "(Waza Special Assignment)" in text, (role, text)


def test_the_card_found_by_a_management_plan_is_public():
    from ark_nova.engine.state import Prompt
    st = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": True}, ["1", "2"], 5)
    while st.phase.value != "turn":
        st = apply(st, legal_actions(st)[0])
    st.prompt = Prompt("effects", 0, {"pending": [{"kind": "tutor", "source": "P136", "tag": "primate", "optional": False, "player": 0}], "resume": {"kind": "end", "seat": 0}})
    a = next(x for x in legal_actions(st) if x.args.get("apply") == "tutor")
    new = apply(st, a)
    found = (set(new.players[0].hand) - set(st.players[0].hand)).pop()
    t = bgalog.texts(st, a, new, NAMES)
    assert all(bgalog.card(found) in t[v] and "<SEARCH-PRIMATE>" in t[v] for v in ("0", "1", "spectator", "full"))
