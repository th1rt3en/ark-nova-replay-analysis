"""The rule and wording fixes of the audit of 22 December 2026 (maps, cards, move bar), one test per fix. Rule changes hold only in games played on the site (`state.played`):
the replay of a BGA log keeps BGA's behaviour."""
from collections import Counter
from types import SimpleNamespace

import pytest

from ark_nova import data
from ark_nova.engine import animals_action, cubes, effects, game, order, venom
from ark_nova.engine.actions import Action
from ark_nova.engine.board import board_of
from ark_nova.engine.game import apply, legal_actions
from ark_nova.engine.state import Building, GameState, Phase, Prompt, clone
from ark_nova.live import bgalog
from ark_nova.replay import fork
from ark_nova.replay.options import step_options

NAMES = ["Ann", "Bob"]


def _state(played=True, seed=4, maps=("1", "1")):
    s = game.new_game({"confirm_turns": played}, list(NAMES), seed)
    s.phase, s.active_player = Phase.TURN, 0
    for p, m in zip(s.players, maps):
        p.map_id, p.buildings, p.hand, p.sponsors, p.animals = m, [], [], [], []
        p.appeal, p.money = 10, 50
    return s


def _effects(s, *pending, seat=0):
    s.prompt = Prompt(kind="effects", player=seat, args={"pending": [{"player": seat, "optional": False, **e} for e in pending], "resume": {"kind": "end", "seat": seat}})
    return s


# ---- A: errors

@pytest.mark.parametrize("map_id", ["1a", "3a", "12"])
def test_okapi_stable_among_the_revealed_cards_does_not_ask_for_itself(map_id):
    s = _state(maps=(map_id, map_id))
    p = s.players[0]
    bd = board_of(p)
    p.buildings = [Building(id=i, type="size-1", x=x, y=y) for i, (x, y) in enumerate(sorted(bd.cells))]          # no room at all
    _effects(s, {"kind": "marketing", "source": "A535", "optional": True}, {"kind": "reveal", "source": "A535", "filter": "sponsor", "x": 4, "n": 1, "revealed": True})
    s.main_deck = ["S253"] + [k for k in s.main_deck if k != "S253"]          # (the revealed cards are the top of the deck)
    acts = legal_actions(s)          # (was a RecursionError)
    assert not any(a.args.get("card") == "S253" for a in acts)
    kept = apply(s, next(a for a in acts if a.kind == "choose_effect" and a.args["index"] == 1))          # (the choice among the revealed cards, then Marketing can be passed)
    assert any(a.kind == "skip_effect" for a in legal_actions(kept))
    assert not order.can_place_sponsor(s, 0, "S253", *effects.build_rules("S253", s.config.marine_worlds))


def test_a_break_lists_every_income():
    s = _effects(_state(), *[{"kind": "income_sponsor", "source": f"S2{n:02d}", "n": 1} for n in range(1, 16)])
    o = step_options(s, 0)
    assert len(o["effects"]) == len(o["pending"]) == 15


@pytest.mark.parametrize("pavilions", [0, 2])
def test_landscape_gardener_shows_what_it_pays_now(pavilions):
    s = _state()
    s.players[0].buildings = [Building(id=i, type="pavilion", x=2 * i, y=0) for i in range(pavilions)]
    _effects(s, {"kind": "gain", "source": "S276", "res": "appeal", "n": 0, "per_pavilion": True})
    (e,) = step_options(s, 0)["effects"]
    assert e["n"] == pavilions
    new = apply(s, next(a for a in legal_actions(s) if a.kind == "choose_effect"))
    assert new.players[0].appeal - 10 == pavilions


def test_replenishing_between_two_snaps_has_its_own_words():
    s = _effects(_state(), {"kind": "take", "source": "A435", "snap": True})
    s.display[0] = None
    a = Action(0, "choose_effect", {"index": 0, "refill": True})
    assert fork.describe_action(a, s) == "Replenish the display"


@pytest.mark.parametrize("rep, missing", [(0, 1), (2, 1), (3, 0), (9, 0)])
def test_compass_jellyfish_needs_3_reputation(rep, missing):
    key = next(k for k, c in data.cards_by_key().items() if k.startswith("A") and c["name"].lower() == "compass jellyfish")
    s = _state()
    s.players[0].reputation = rep
    assert "reputation_3" in str(data.cards_by_key()[key])
    base = _state()
    base.players[0].reputation = 9
    assert len(animals_action.failed_conditions(s, 0, key, 2)) - len(animals_action.failed_conditions(base, 0, key, 2)) == missing


@pytest.mark.parametrize("allowed, second", [(None, 1), ({(0, 0)}, 0), ({(0, 0), (5, 1)}, 1)])
def test_cubes_go_only_into_the_aquariums_the_animal_can_live_in(allowed, second):
    a, b = Building(id=1, type="aquarium-small", x=0, y=0), Building(id=2, type="aquarium-large", x=5, y=1)
    for q in (a, b):
        if q.type not in cubes.AQUARIUMS:
            q.type = sorted(cubes.AQUARIUMS)[0 if q is a else -1]
    p = SimpleNamespace(buildings=[a, b])
    n = cubes.free(a) + 1
    before = cubes.free(b)
    cubes.put(p, a, n, True, allowed)
    assert before - cubes.free(b) == second


# ---- B: words and buttons

def test_the_appeal_of_an_enlarged_occupied_enclosure_is_a_step_of_its_own():
    for played in (True, False):
        for occupied in (True, False):
            s = _state(played)
            p = s.players[0]
            p.sponsors = ["S269"]
            p.buildings = [Building(id=1, type="size-1", x=2, y=4, occupied=occupied)]
            _effects(s, {"kind": "enlarge", "source": "S269", "optional": True})
            a = next(a for a in legal_actions(s) if a.args.get("building"))
            new = apply(s, a)
            pending = (new.prompt.args.get("pending") or []) if new.prompt else []
            gain = [e for e in pending if e["kind"] == "gain" and e.get("source") == "S269"]
            line = bgalog.texts(s, a, new, NAMES)["full"]
            assert "enlarged an enclosure (1 -> 2)" in line
            if played:
                assert len(gain) == int(occupied) and new.players[0].appeal == 10 and "2 appeal" not in line
                if gain:
                    b = next(x for x in legal_actions(new) if x.kind == "choose_effect" and x.args.get("res") == "appeal")
                    end = apply(new, b)
                    assert end.players[0].appeal == 12
                    assert "gains 2 appeal (Conference On Australia)" in bgalog.texts(new, b, end, NAMES)["full"]
            else:
                assert not gain and new.players[0].appeal == 10 + 2 * occupied and ("and gained 2 appeal" in line) == occupied


def test_the_strength_shown_after_the_discard_of_sponsors_3():
    s = _state()
    s.players[0].hand = ["A401", "S201"]
    s.prompt = Prompt(kind="sponsors_play", player=0, args={"strength": 5, "left": 6, "level": 2, "variant": 3, "played": []})
    s.current_action = {"type": "sponsors", "seat": 0, "strength": 5, "level": 2, "slot": 5}
    assert step_options(s, 0)["sponsors"]["bonus"] == 0
    new = apply(s, Action(0, "sponsor_side", {"op": "discard_strength", "card": "A401"}))
    sp = step_options(new, 0)["sponsors"]
    assert (sp["strength"], sp["bonus"], sp["left"]) == (5, 2, 8)


@pytest.mark.parametrize("flags, note", [({}, None), ({"venom_paid": 1, "venom_early": 1}, 2), ({"venom_paid": 1, "venom_owed": 1}, None), ({"venom_removed": 1}, None)])
def test_the_confirm_says_that_venom_was_paid(flags, note):
    s = _state()
    s.players[0].flags.update(flags)
    s.prompt = Prompt(kind="confirm_turn", player=0, args={})
    assert step_options(s, 0).get("venom_paid") == note


def test_log_words_of_sources_and_abilities():
    s = _effects(_state(), {"kind": "gain", "source": "map1", "res": "appeal", "n": 1}, {"kind": "jumping", "source": "A413", "n": 3},
                 {"kind": "gain_worker", "source": next(k for k, c in data.cards_by_key().items() if c["name"].lower() == "talented communicator")},
                 {"kind": "gain_worker", "source": "reputation track"}, {"kind": "gain_worker", "source": "map"}, {"kind": "wave", "source": "map14"})
    s.current_action = {"type": "build", "seat": 0, "slot": 1}
    def line(i, **args):
        a = next(x for x in legal_actions(s) if x.kind == "choose_effect" and x.args["index"] == i)
        return bgalog.texts(s, a, apply(s, a), NAMES)["full"]
    assert "(Map 1 effect)" in line(0)
    jump = line(1).split("\n")
    assert jump[0] == "Ann jumps 3" and any(x.startswith("Ann gains 3 money") for x in jump)
    assert "(Talented Communicator)" in line(2) and "(reputation bonus)" in line(3) and "(placement bonus)" in line(4)
    assert line(5).startswith("Ann triggers a wave")


def test_log_names_a_sponsors_own_building_by_its_card():
    s = _effects(_state(), {"kind": "build", "source": "S274", "type": "victory", "free": True, "rules": {}, "double": False})
    a = next(x for x in legal_actions(s) if x.kind == "place_building")
    full = bgalog.texts(s, a, apply(s, a), NAMES)["full"]
    assert "Ann adds Mascot Statue for free" in full.split("\n")
    assert next(t for t, rx in fork._LINE_TAGS if rx.search("Ann adds Mascot Statue for free")) == "build"


def test_the_herd_line_is_still_an_animal_line():
    text = "Ann plays Red Deer for 9 and adds it to the herd"
    assert next(t for t, rx in fork._LINE_TAGS if rx.search(text)) == "animal"
    assert next(t for t, rx in fork._LINE_TAGS if rx.search("Ann plays Red Deer for 9 and places it in a size-3 enclosure")) == "animal"


# ---- C: the owner's rules

def _attack(played, kind, n, slots):
    """The tokens per slot after Venom n / a Constriction of n cards on a player who has `slots` = {slot: [tokens]}."""
    s = _state(played)
    me, other = s.players
    me.appeal, other.appeal, me.conservation, other.conservation = 5, 30, 0, 3 if n == 2 else 0
    for i, c in enumerate(other.action_cards, 1):
        c.tokens = list(slots.get(i, []))
    venom.give_venom(s, 0, n) if kind == "Venom" else venom.give_constriction(s, 0)
    return {i: c.tokens for i, c in enumerate(other.action_cards, 1) if c.tokens}


V, C, M = "Venom", "Constriction", "Multiplier"


@pytest.mark.parametrize("kind, n, before, after", [
    (V, 1, {}, {1: [V]}), (V, 2, {}, {1: [V], 2: [V]}), (C, 1, {}, {5: [C]}), (C, 2, {}, {4: [C], 5: [C]}),
    (V, 1, {1: [V]}, {1: [V]}), (V, 1, {1: [C]}, {1: [C]}), (C, 1, {5: [V]}, {5: [V]}), (C, 1, {5: [C]}, {5: [C]}),
    (V, 2, {1: [C]}, {1: [C], 2: [V]}), (C, 2, {5: [V]}, {4: [C], 5: [V]}), (V, 1, {1: [M]}, {1: [M, V]})])
def test_one_attack_token_per_action_card(kind, n, before, after):
    assert _attack(True, kind, n, before) == after


def test_attack_tokens_in_a_bga_replay_follow_the_logs():
    assert _attack(False, V, 1, {1: [V]}) == {1: [V], 2: [V]}
    assert _attack(False, C, 1, {5: [C]}) == {5: [C, C]}


@pytest.mark.parametrize("played, new, appeal", [(True, {"Reptile": 1, "SeaAnimal": 1}, 2), (False, {"Reptile": 1, "SeaAnimal": 1}, 1), (True, {"Reptile": 1}, 1), (True, {}, 0)])
def test_explorer_pays_every_new_icon_of_the_sea_turtle_tank(played, new, appeal, monkeypatch):
    s = _state(played)
    s.players[0].sponsors = ["S262"]
    after = Counter({"Reptile": 1, "SeaAnimal": 1})
    monkeypatch.setattr(effects, "icon_counts", lambda state, seat: Counter({**after, **{k: 2 for k in after if k not in new}}))
    pending = effects.fire_icon_counter(s, 0, after, "S250")
    paid = sum(e["n"] for e in pending if e.get("source") == "S262") if played else s.players[0].appeal - 10
    money = sum(e["also"]["money"] for e in pending if e.get("source") == "S262") if played else s.players[0].money - 50
    assert (paid, money) == (appeal, 2 * appeal)


@pytest.mark.parametrize("key, optional", [("S265", True), ("S272", True), ("S276", True), ("S263", True), ("S274", False)])
def test_may_place_a_building_can_be_passed(key, optional):
    s = _state()
    s.players[0].hand = [key]
    pending = effects.on_play(s, 0, key)
    build = [e for e in pending if e["kind"] == "build"]
    assert build and all(bool(e.get("optional")) == optional for e in build)


def _spot(map_id, size, border, gate):
    """A place of an empty enclosure of the size on the map that touches the border / the gate, or not."""
    from ark_nova.engine.build_action import footprint
    s = _state(maps=(map_id, map_id))
    bd = board_of(s.players[0])
    for x, y in sorted(bd.cells):
        for k in range(6):
            try:
                cells = footprint(f"size-{size}", x, y, k)
            except Exception:                                    # noqa: BLE001 (no such rotation)
                continue
            if any(c not in bd.cells for c in cells):
                continue
            at_gate = any(g in animals_action.neighbours(c) for c in cells for g in animals_action._gates(map_id))
            if any(c in bd.border for c in cells) == border and at_gate == gate:
                return s, Building(id=1, type=f"size-{size}", x=x, y=y, rotation=k)
    raise AssertionError("no such place")


@pytest.mark.parametrize("map_id, border, gate, expansion, counts", [
    ("1", False, False, False, 3), ("2a", False, True, False, 5), ("1", True, False, True, 5), ("2", True, True, True, 7), ("2a", True, True, True, 7)])
def test_cut_down_pays_for_the_size_the_enclosure_counts_as(map_id, border, gate, expansion, counts):
    s, b = _spot(map_id, 3, border, gate)
    p = s.players[0]
    p.buildings, p.sponsors = [b], ["S272"] if expansion else []
    assert animals_action.effective_size(p, b, board_of(p)) == counts
    _effects(s, {"kind": "cut_down", "source": "A401"})
    new = apply(s, next(a for a in legal_actions(s) if a.args.get("building")))
    assert new.players[0].money - 50 == 2 * counts


@pytest.mark.parametrize("expansion, counts", [(False, 4), (True, 6)])
def test_cut_down_on_vast_valley_with_the_blue_space(expansion, counts):
    from tests.test_bdw_maps import _bdw4
    s = _bdw4(True)
    s = s[0] if isinstance(s, tuple) else s
    p = s.players[0]
    bd = board_of(p)
    from ark_nova.engine.build_action import footprint
    x, y, k = next((x, y, k) for x, y in sorted(bd.border) for k in range(6) if all(c in bd.cells for c in footprint("size-3", x, y, k)))
    b = Building(id=1, type="size-3", x=x, y=y, rotation=k)
    p.buildings, p.sponsors, p.money = [b], ["S272"] if expansion else [], 0
    assert animals_action.effective_size(p, b, bd) == counts
    _effects(s, {"kind": "cut_down", "source": "A401"})
    assert apply(s, next(a for a in legal_actions(s) if a.args.get("building"))).players[0].money == 2 * counts


# ---- C2: Venom has to be paid in full

def _venom(money, played=True, on=0, x=0, **kw):
    """The start of Ann's turn with Venom on her card at slot `on` + 1."""
    from ark_nova.engine import turns
    s = _state(played=played, **kw)
    s.prompt, s.current_action = Prompt(kind="choose_action_card", player=0, args={}), None
    p = s.players[0]
    p.money, p.x_tokens = money, x
    p.action_cards[on].tokens = ["Venom"]
    s.checkpoint = turns.make_checkpoint(s) if played else None
    return s


def _choose(s, type_, spend=0, slot=None, level=None):
    from ark_nova.engine import turns
    cards = s.players[0].action_cards
    c = next(c for c in cards if c.type == type_)
    if slot is not None:
        cards.remove(c)
        cards.insert(slot - 1, c)
    if level:
        c.level = level
    if s.checkpoint:
        s.checkpoint = turns.make_checkpoint(s)
    return apply(s, Action(0, "choose_action_card", {"type": type_, "spend": spend}))


def _venom_on(s, type_):
    for c in s.players[0].action_cards:
        c.tokens = ["Venom"] if c.type == type_ else []
    return s


def _confirms(s):
    return s.prompt.kind == "confirm_turn" and any(a.kind == "confirm_turn" for a in legal_actions(s))


def test_venom_stops_a_draw_that_leaves_no_way_to_pay():
    s = _choose(_venom_on(_venom(1), "animals"), "cards", slot=3)
    assert not any(a.kind == "take_cards" and a.args["mode"] == "deck" for a in legal_actions(s))
    stopped = [a for a in fork.encode_actions(s) if a.get("blocked")]
    assert stopped and all(a["blocked"] == "venom" for a in stopped) and any(a["args"].get("mode") == "deck" for a in stopped)
    assert any(a.kind == "undo_last" for a in legal_actions(s))
    enough = _choose(_venom_on(_venom(2), "animals"), "cards", slot=3)
    assert any(a.kind == "take_cards" and a.args["mode"] == "deck" for a in legal_actions(enough)) and not game.venom_stopped(enough)


def test_venom_a_replay_of_a_bga_log_stops_nothing():
    s = _choose(_venom_on(_venom(1, played=False), "animals"), "cards", slot=3)
    assert any(a.kind == "take_cards" and a.args["mode"] == "deck" for a in legal_actions(s))
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "take_cards"))
    while s.active_player == 0:
        s = apply(s, legal_actions(s)[0])
    assert s.players[0].money == 0


def test_venom_paid_with_the_money_of_an_own_marked_card():
    from ark_nova.engine import marks
    s = _venom_on(_venom(1), "animals")
    card = "A401"
    for q in s.players:
        q.hand = [c for c in q.hand if c != card]
    s.main_deck = [c for c in s.main_deck if c != card]
    s.display = [card] + [c for c in s.main_deck[:5]]
    del s.main_deck[:5]
    marks.place(s, 0, card)
    s = _choose(s, "cards", slot=5, level=2)
    acts = legal_actions(s)
    assert not any(a.kind == "take_cards" and a.args["mode"] == "deck" and a.args["count"] == s.prompt.args["remaining"] for a in acts)
    s = apply(s, next(a for a in acts if a.kind == "take_cards" and a.args.get("card") == card))
    assert s.players[0].money == 3


def test_venom_paid_after_the_break_for_money():
    s = _choose(_venom_on(_venom(0), "animals"), "sponsors", slot=3)
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "sponsor_break"))
    assert _confirms(s) and s.players[0].money == 1          # 3 - 2


def test_venom_the_card_with_the_token_and_the_x_token_settle_it():
    s = _choose(_venom_on(_venom(0), "cards"), "cards", slot=3)
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "take_cards"))
    while s.prompt.kind != "confirm_turn":
        s = apply(s, next(a for a in legal_actions(s) if a.kind not in ("undo_last", "restart_turn")))
    assert _confirms(s) and s.players[0].money == 0
    s = apply(_venom_on(_venom(0), "build"), Action(0, "skip_action", {"type": "build"}))
    assert _confirms(s) and s.players[0].money == 0 and s.players[0].x_tokens == 1


def test_venom_no_confirm_without_the_money_only_undo_and_restart():
    s = _choose(_venom_on(_venom(3), "animals"), "build", slot=1)
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "place_building" and a.args["type"] == "size-1" and not game.turns.irreversible(s, a, apply(s, a)) and apply(s, a).players[0].money == 1
                      and apply(s, a).prompt.kind == "confirm_turn"))
    assert not _confirms(s) and {a.kind for a in legal_actions(s)} == {"undo_last", "restart_turn"}
    assert step_options(s, 0)["venom_short"] == 2
    with pytest.raises(game.IllegalAction):
        apply(s, Action(0, "confirm_turn", {}))
    assert apply(s, Action(0, "restart_turn", {})).players[0].money == 3


def test_venom_with_2_money_pays_them():
    s = _choose(_venom_on(_venom(2), "animals"), "cards", slot=3)
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "take_cards"))
    while s.prompt.kind != "confirm_turn":
        s = apply(s, next(a for a in legal_actions(s) if a.kind not in ("undo_last", "restart_turn")))
    assert _confirms(s) and s.players[0].money == 0


def test_venom_stops_the_step_to_10_conservation():
    """10 conservation starts the discard of scoring cards, a decision of both players: it cannot be taken back."""
    s = _venom(1)
    p = s.players[0]
    s = _venom_on(s, "animals")
    p.conservation = s.players[1].conservation = 9
    p.endgame_hand, s.players[1].endgame_hand = s.endgame_deck[:2], s.endgame_deck[2:4]
    del s.endgame_deck[:4]
    s.current_action = {"seat": 0, "type": "build", "slot": 2, "strength": 2}
    _effects(s, {"kind": "gain", "source": "A401", "res": "conservation", "n": 1})
    from ark_nova.engine import turns
    s.checkpoint = turns.make_checkpoint(s)
    s.checkpoint["state"]["players"][0]["money"] = 5          # (a way back exists)
    s.checkpoint["actions"] = [{"player": 0, "kind": "x", "args": {}}]
    assert [a.kind for a in game.venom_stopped(s)] == ["choose_effect"]
    p.money = 2
    assert not game.venom_stopped(s)


def test_venom_a_choice_that_the_other_player_can_make_final_is_stopped():
    """While the other player has a scoring card to discard, their answer ends the Undo: a bonus that brings no money is refused, the one with 5 money stays (forced game 910609)."""
    s = _venom_on(_venom(1), "animals")
    for p in s.players:
        p.conservation = 8
        p.endgame_hand = [s.endgame_deck.pop(), s.endgame_deck.pop()]
    s.current_action = {"seat": 0, "type": "build", "slot": 2, "strength": 2}
    _effects(s, {"kind": "gain", "source": "A401", "res": "money", "n": 5, "optional": True}, {"kind": "endgame_discard", "player": 1})
    from ark_nova.engine import turns
    s.checkpoint = turns.make_checkpoint(s)
    s.checkpoint["actions"] = [{"player": 0, "kind": "x", "args": {}}]
    assert [a.kind for a in game.venom_stopped(s)] == ["skip_effect"]
    assert any(a.kind == "choose_effect" and a.player == 0 for a in legal_actions(s))
    s.prompt.args["pending"].pop()                                       # (the other player is done: passing can be taken back again)
    assert not game.venom_stopped(s)


def test_venom_an_extra_action_is_still_a_way_to_pay():
    s = _venom_on(_venom(0), "animals")
    s.current_action = {"seat": 0, "type": "build", "slot": 2, "strength": 2, "extra": {"types": ["animals", "sponsors"], "optional": False}}
    s = _effects(s, {"kind": "take", "source": "A401"})
    s.prompt.args["resume"]["extra"] = s.current_action["extra"]
    assert not game.venom_stopped(s)


def test_venom_a_sale_at_the_harbor_at_the_confirm_pays_it():
    s = _venom_on(_venom(3, maps=("4", "4")), "animals")
    p = s.players[0]
    p.buildings = [Building(id=9, type="size-1", x=0, y=11)]
    p.hand = ["A401"]
    s = _choose(s, "cards", slot=3)
    s.players[0].money = 1
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "take_cards"))          # (the draw is allowed: the sale is a certain way to pay)
    while s.prompt.kind != "confirm_turn":
        s = apply(s, next(a for a in legal_actions(s) if a.kind == "discard_cards"))
    assert not _confirms(s)
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "harbor_sell"))
    assert _confirms(s) and s.players[0].money == 2          # 1 + 3 - 2


def test_venom_what_is_stopped_never_depends_on_the_deck():
    s = _choose(_venom_on(_venom(1), "animals"), "cards", slot=5, level=2)
    want = [str(a) for a in game.venom_stopped(s)]
    for k in ("S203", "S227", "A401", "P128"):
        t = GameState.from_dict(clone(s.to_dict()))
        if k in t.main_deck:
            t.main_deck.remove(k)
            t.main_deck.insert(0, k)
        assert [str(a) for a in game.venom_stopped(t)] == want
