"""Map T2 (Tournament 2, data/draft_maps.json): prepared, in no map selection, and its three placement bonuses that play an animal at once (engine/bonus_animal.py)."""
import copy
import json

import pytest

from ark_nova import data
from ark_nova.engine import animals_action as aa, ark960, bonus_animal, bonuses, build_action, game, map_select, turns
from ark_nova.engine.actions import Action
from ark_nova.engine.game import apply, legal_actions
from ark_nova.engine.state import SeedSpec
from ark_nova.engine.state import Building, GameConfig, GameState, Phase, Prompt, Token
from ark_nova.live import bgalog
from ark_nova.replay import fork, sandbox
from ark_nova.tournaments import mapproc

CARDS = data.cards_by_key()
CELL = {"discount": (3, 2), "appeal": (1, 10), "ignore": (6, 11)}
COUGAR, KOALA, LYNX, EAGLE, PELICAN, RACCOON, FENNEC = "A413", "A448", "A418", "A505", "A515", "A415", "A405"


def _state(hand=(), money=60, build_slot=5, live=True):
    """A game on T2 as the pages play it (confirm_turns), seat 0 to choose an action card."""
    config = GameConfig(marine_worlds=False, player_ids=["1", "2"], maps=["T2", "T2"], base_projects=["P101", "P102", "P103"], conservation_bonuses={"5": [], "8": [], "99": []},
                        draft_action_cards=False, confirm_turns=live)
    s = game.initial_state(config, SeedSpec(tail_seed=7))
    s.main_deck = [k for k in s.main_deck if k not in hand]
    s.display = [s.main_deck.pop(0) for _ in range(6)]
    s.phase, s.active_player, s.prompt = Phase.TURN, 0, Prompt(kind="choose_action_card", player=0)
    p = s.players[0]
    p.hand, p.money = list(hand), money
    card = next(c for c in p.action_cards if c.type == "build")
    p.action_cards.remove(card)
    p.action_cards.insert(build_slot - 1, card)
    s.checkpoint = turns.make_checkpoint(s)
    return s


def _cover(s, cell, size=3):
    """The Build action covers the hex `cell` with an enclosure."""
    s = apply(s, Action(0, "choose_action_card", {"type": "build", "spend": 0}))
    t = f"size-{size}"
    spaces = game.board_of(s.players[0]).bonuses
    a = next(a for a in legal_actions(s) if a.kind == "place_building" and a.args["type"] == t and not a.args.get("extra")
             and [c for c in build_action.footprint(t, a.args["x"], a.args["y"], a.args["rotation"]) if c in spaces] == [cell])          # (this bonus only)
    return apply(s, a)


def _kinds(s):
    return [e["kind"] for e in s.prompt.args["pending"]] if s.prompt.kind == "effects" else []


def _plays(s):
    return {a.args["card"] for a in legal_actions(s) if a.kind == "play_animal"}


def _play(s, card):
    return apply(s, next(a for a in legal_actions(s) if a.kind == "play_animal" and a.args["card"] == card))


def _settle(s, stop=("confirm_turn", "choose_action_card")):
    """Every open effect is taken (its first choice) until the turn waits."""
    for _ in range(40):
        if s.prompt.kind in stop:
            return s
        acts = [a for a in legal_actions(s) if a.kind not in ("undo_last", "restart_turn", "use_token")]
        s = apply(s, next((a for a in acts if a.kind == "choose_effect"), acts[0]))
    raise AssertionError("the turn does not end")


# ---- the map: known by its id, in no selection

def test_t2_is_in_no_map_selection(monkeypatch):
    assert data.map_by_id("T2")["name"] == "Tournament 2" and data.is_draft_map("T2") and not data.is_draft_map("T1")
    assert "T2" not in [m["id"] for m in data.maps()] + [m["id"] for m in data.bdw_maps()]
    every = {"pack1": True, "pack2": True, "bdw": True, "alt": "include"}
    assert "T2" not in map_select.allowed_ids(every)
    assert not ark960.applicable("T2") and not mapproc.playable("T2", True)
    monkeypatch.delenv("DRAFT_MAPS", raising=False)
    assert "T2" not in [m["id"] for m in sandbox.available_maps(True, every)]
    with pytest.raises(sandbox.SandboxError):
        sandbox.new_game(False, ["T2"])
    monkeypatch.setenv("DRAFT_MAPS", "1")
    bonus = {"bdw": True}                                                              # (the Sandbox setting "Bonus maps": the BDW maps and the draft maps)
    assert [m["id"] for m in sandbox.available_maps(False, bonus)][-5:] == ["BDW1", "BDW2", "BDW3", "BDW4", "T2"]
    assert sandbox.new_game(False, ["T2"], map_options=bonus)[0].players[0].map_id == "T2"
    assert [m["id"] for m in sandbox.available_maps(False)] == list("12345678")        # (switched off)
    with pytest.raises(sandbox.SandboxError):
        sandbox.new_game(False, ["T2"])


def test_a_game_that_asks_for_t2_is_refused():
    with pytest.raises(Exception, match="(?i)map"):
        game.new_game({"marine_worlds_flag": False, "maps": ["T2", "T2"]}, ["1", "2"], tail_seed=3)


def test_the_record_is_the_geometry_file():
    from pathlib import Path
    geo = data.map_by_id("T2")["geometry"]
    assert geo == json.loads((Path(__file__).resolve().parents[1] / "data_manual" / "maps_geometry" / "T2.json").read_text("utf8"))
    assert len(geo["hexes"]) == 58 and [h["terrain"] for h in geo["hexes"]].count("rock") == 7 and [h["terrain"] for h in geo["hexes"]].count("water") == 9
    assert [s["bonus"]["type"] for s in geo["bonus_slots"]] == ["take-in-range-or-deck", "size-2", "money", "Multiplier", "Worker", "money", "xtoken"]


# ---- the three bonuses in the player's own turn

def test_six_money_less_with_the_other_discounts_and_never_below_zero():
    s = _cover(_state([COUGAR, FENNEC]), CELL["discount"])
    assert _kinds(s) == ["bonus_animal"]
    e, money = s.prompt.args["pending"][0], s.players[0].money
    assert aa.cost(s, 0, COUGAR, 0, e) == 4 and aa.cost(s, 0, COUGAR) == 10
    t = copy.deepcopy(s)
    t.players[0].tokens.append(Token(900, "partner-Americas", "partner_1"))
    assert aa.cost(t, 0, COUGAR, 0, e) == 1                                            # (a partner zoo's 3 as well)
    t.players[0].tokens.append(Token(901, "partner-Africa", "partner_2"))
    assert aa.cost(t, 0, FENNEC, 0, e) == 0                                            # 8 - 3 - 6
    s = _play(s, COUGAR)
    assert s.players[0].money == money - 4 and s.players[0].animals == [COUGAR] and s.players[0].buildings[-1].occupied


def test_the_discount_decides_what_can_be_paid():
    s = _cover(_state([COUGAR], money=6 + 5), CELL["discount"])
    assert _plays(s) == {COUGAR}
    assert _plays(_cover(_state([COUGAR], money=6 + 5), CELL["appeal"])) == set()       # 5 money for a Cougar of 10


@pytest.mark.parametrize("key", [COUGAR, KOALA])
def test_half_the_printed_appeal_on_top_rounded_down(key):
    s = _state([key])
    s.players[0].tokens.append(Token(900, "partner-Australia", "partner_1"))           # (the Koala's icon)
    s = _play(_cover(s, CELL["appeal"]), key)
    gains = [(e["n"], e["source"]) for e in s.prompt.args["pending"] if e["kind"] == "gain" and e["res"] == "appeal"]
    assert gains == [(CARDS[key]["appeal"], key), (CARDS[key]["appeal"] // 2, "mapT2")]


def test_one_condition_is_ignored_not_two():
    s = _cover(_state([COUGAR, KOALA, LYNX]), CELL["ignore"])
    assert _plays(s) == {COUGAR, KOALA}                                                # the Koala lacks 1 icon, the Lynx 2
    assert KOALA not in _plays(_cover(_state([KOALA]), CELL["appeal"]))


def test_animals_ii_can_be_the_ignored_condition():
    s = _state([EAGLE], money=99)
    s.players[0].sponsors = ["S219"]                                                   # (no water needed)
    assert _plays(_cover(s, CELL["ignore"], 4)) == {EAGLE}
    assert _plays(_cover(s, CELL["appeal"], 4)) == set()
    next(c for c in s.players[0].action_cards if c.type == "animals").level = 2
    assert _plays(_cover(s, CELL["appeal"], 4)) == {EAGLE}


def test_the_bonus_can_be_passed_and_is_gone():
    s = _cover(_state([COUGAR]), CELL["discount"])
    s = apply(s, Action(0, "skip_effect", {"index": 0}))
    assert s.players[0].hand == [COUGAR] and s.players[0].animals == [] and "bonus_animal" not in _kinds(s)


def test_no_animal_in_hand_only_the_pass():
    s = _cover(_state([]), CELL["discount"])
    assert {a.kind for a in legal_actions(s)} - {"undo_last", "restart_turn"} == {"skip_effect"}


def test_only_one_animal_and_only_from_the_hand():
    s = _state([COUGAR, FENNEC])
    s.players[0].buildings = [Building(id=99, type="size-1", x=1, y=12)]
    s = _cover(s, CELL["appeal"])
    assert all(not a.args["from_display"] for a in legal_actions(s) if a.kind == "play_animal")
    s = _play(s, COUGAR)
    assert "bonus_animal" not in _kinds(s) and _plays(s) == set()


# ---- the break is nobody's turn

@pytest.mark.parametrize("name", ["discount", "appeal", "ignore"])
def test_covered_in_a_break_the_bonus_is_lost(name):
    s = _state([COUGAR, KOALA])
    p = s.players[0]
    p.flags["bonus_used"] = 1 << 1                                                     # the free size-2 enclosure is unlocked: it comes in every break
    p.buildings = [Building(id=1, type="size-1", x=x, y=y) for x, y in [{"discount": (3, 0), "appeal": (1, 12), "ignore": (6, 9)}[name]]]
    s.prompt = None
    s.current_action = {"seat": 0, "type": "break", "strength": 0, "after": []}
    game._put_building(s, 0, "size-2", *_spot(s, CELL[name]))
    assert not any(e["kind"] == "bonus_animal" for e in s.current_action.get("threshold", []))
    assert bonuses.archaeologist_cells(s, p) == sorted(set(bonuses.archaeologist_cells(s, p)) - set(CELL.values()))


def _spot(s, cell, t="size-2"):
    return next(c for c in build_action.valid_placements(game.board_of(s.players[0]), [(b.type, b.x, b.y, b.rotation) for b in s.players[0].buildings], t, 2) if cell in build_action.footprint(t, *c))


def test_a_whole_break_with_the_free_enclosure_on_the_bonus():
    """The real way through: the turn fills the break track, the income's size-2 enclosure covers the bonus; the break goes on and no animal is offered."""
    s = _state([COUGAR], build_slot=2)
    p = s.players[0]
    p.flags["bonus_used"] = 1 << 1
    p.buildings = [Building(id=1, type="size-1", x=3, y=0)]
    s.break_position = 8
    card = next(c for c in p.action_cards if c.type == "sponsors")
    p.action_cards.remove(card)
    p.action_cards.insert(4, card)
    s = apply(s, Action(0, "choose_action_card", {"type": "sponsors", "spend": 0}))
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "sponsor_break"))
    placed = False
    for _ in range(60):
        assert "bonus_animal" not in _kinds(s)
        acts = [a for a in legal_actions(s) if a.kind not in ("undo_last", "restart_turn", "use_token")]
        assert not any(a.kind == "play_animal" for a in acts)
        a = next((a for a in acts if a.kind == "place_building" and CELL["discount"] in build_action.footprint(a.args["type"], a.args["x"], a.args["y"], a.args["rotation"])), None)
        if a is None:
            if placed or not acts or s.active_player == 1 and s.prompt.kind == "choose_action_card":
                break
            a = next((a for a in acts if a.kind != "skip_effect"), acts[0])
        else:
            placed = True
        s = apply(s, a)
    assert placed and s.players[0].animals == [] and COUGAR in s.players[0].hand


# ---- the sponsors that copy or double a placement bonus

def _take(s, kind, **want):
    """The move that takes the effect `kind` with these arguments."""
    pending = s.prompt.args["pending"]
    return apply(s, next(a for a in legal_actions(s) if a.kind == "choose_effect" and pending[a.args["index"]]["kind"] == kind and all(a.args.get(k) == v for k, v in want.items())))


def test_archaeologist_can_copy_an_animal_bonus():
    s = _state([COUGAR, FENNEC])
    s.players[0].sponsors = ["S221"]
    s = _cover(s, CELL["ignore"])                                                      # (a hex of the border: one free bonus on top)
    assert sorted(_kinds(s)) == ["archaeologist", "pbonus"]                            # (two bonuses: the player orders them, a button each)
    s = _take(s, "pbonus")
    i = _kinds(s).index("archaeologist")
    copies = [a for a in legal_actions(s) if a.kind == "choose_effect" and a.args["index"] == i]
    s = apply(s, next(a for a in copies if (a.args.get("x"), a.args.get("y")) == CELL["discount"] or list(CELL["discount"]) in [list(v) for v in a.args.values() if isinstance(v, (list, tuple))]))
    assert sorted(e["type"] for e in s.prompt.args["pending"] if e["kind"] == "bonus_animal") == ["play-animal-discount", "play-animal-ignore"]


def test_a_doubled_placement_bonus_plays_two_animals():
    """Excavation Site (S271): the bonuses under it count twice."""
    from ark_nova.engine import effects
    s = _state([COUGAR, FENNEC])
    p = s.players[0]
    p.buildings = [Building(id=90, type="size-3", x=5, y=0), Building(id=91, type="size-1", x=1, y=0)]
    s = apply(s, Action(0, "choose_action_card", {"type": "build", "spend": 0}))
    effects.open_prompt(s, 0, [{"kind": "build", "source": "S271", "type": "excavation", "rules": {}, "optional": True, "double": True, "player": 0}], {"kind": "end", "seat": 0})
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "place_building"
                      and [c for c in build_action.footprint("excavation", a.args["x"], a.args["y"], a.args["rotation"]) if c in game.board_of(p).bonuses] == [CELL["discount"]]))
    assert _kinds(s) == ["pbonus", "pbonus"]
    s = _play(_take(s, "pbonus"), COUGAR) if _plays(_take(s, "pbonus")) else s
    assert s.players[0].animals == [COUGAR]
    while "pbonus" not in _kinds(s)[:1]:
        s = _take(s, _kinds(s)[0])
    s = _play(_take(s, "pbonus"), FENNEC)
    assert s.players[0].animals == [COUGAR, FENNEC]


# ---- what the animal leaves for the end of the action

def test_an_extra_action_of_the_animal_follows_the_build_action():
    s = _state([PELICAN])
    s.players[0].sponsors = ["S219"]
    s = _settle(_play(_cover(s, CELL["discount"], 4), PELICAN))
    assert s.prompt.kind == "choose_action_card" and s.prompt.player == 0 and s.prompt.args["only"] == ["build"] and s.active_player == 0


def test_an_after_finishing_effect_waits_for_the_end_of_the_action():
    s = _state([RACCOON])
    s.players[0].buildings = [Building(id=99, type="size-1", x=1, y=12, occupied=True)]
    s = _cover(s, CELL["appeal"], 1)
    s = _play(s, RACCOON)
    assert all(e["kind"] != "boost" for e in s.prompt.args["pending"])
    seen = []
    for _ in range(20):
        if s.prompt.kind == "confirm_turn":
            break
        seen += _kinds(s)
        acts = [a for a in legal_actions(s) if a.kind not in ("undo_last", "restart_turn", "use_token")]
        s = apply(s, next((a for a in acts if a.kind == "choose_effect"), acts[0]))
    assert "boost" in seen


@pytest.mark.parametrize("late", [False, True])
def test_an_animal_played_outside_an_action_keeps_its_extra_action(late):
    """A Marketing token used before the action card is chosen, or among the last effects of the action, can cover the bonus with a sponsor's building."""
    from ark_nova.engine import effects
    s = _state([PELICAN])
    p = s.players[0]
    p.sponsors = ["S219"]
    p.buildings = [Building(id=5, type="size-4", x=5, y=0)]
    e = bonus_animal.effect({"type": "play-animal-discount", "value": 6}, 0)
    if late:
        s.prompt, s.current_action = None, None
        effects.open_prompt(s, 0, [e], {"kind": "end", "seat": 0})
    else:
        s.current_action = {"seat": 0, "type": "window", "strength": 0, "after": [], "pre_card": True}
        effects.open_prompt(s, 0, [e], {"kind": "restore", "player": 0, "prompt_kind": "choose_action_card", "args": {}})
    s = _settle(_play(s, PELICAN))
    assert s.prompt.kind == "choose_action_card" and s.active_player == 0
    if late:
        assert s.prompt.args["only"] == ["build"]
        return
    assert "only" not in s.prompt.args and s.prompt.args["carry"]["extra"]["types"] == ["build"]          # the turn's own action first
    s = apply(s, Action(0, "choose_action_card", {"type": "cards", "spend": 0}))
    s = _settle(s)
    assert s.prompt.kind == "choose_action_card" and s.prompt.args.get("only") == ["build"] and s.active_player == 0


# ---- live play, undo, the log

def test_the_open_choice_survives_the_store_and_undo_takes_it_back():
    s = _cover(_state([COUGAR]), CELL["discount"])
    back = GameState.from_dict(json.loads(json.dumps(s.to_dict())))
    assert [a.to_dict() if hasattr(a, "to_dict") else (a.kind, a.args) for a in legal_actions(back)] == [a.to_dict() if hasattr(a, "to_dict") else (a.kind, a.args) for a in legal_actions(s)]
    s = _play(back, COUGAR)
    s = apply(s, next(a for a in legal_actions(s) if a.kind == "restart_turn"))
    assert s.players[0].hand == [COUGAR] and s.players[0].buildings == [] and s.players[0].money == 60 and s.prompt.kind == "choose_action_card"


def test_an_illegal_play_is_refused():
    s = _cover(_state([COUGAR, KOALA]), CELL["discount"])
    good = next(a for a in legal_actions(s) if a.kind == "play_animal")
    for args in ({**good.args, "card": KOALA}, {**good.args, "index": 1}, {**good.args, "x": 8, "y": 1}, {k: v for k, v in good.args.items() if k != "index"}):
        with pytest.raises(Exception) as ex:
            apply(s, Action(0, "play_animal", args))
        assert isinstance(ex.value, (game.IllegalAction, ValueError)), args


def test_the_words_of_the_log_and_of_the_move():
    old = _cover(_state([COUGAR]), CELL["appeal"])
    act = next(a for a in legal_actions(old) if a.kind == "play_animal")
    assert fork.describe_action(act, old).startswith("Play Cougar at (") and "index" not in fork.describe_action(act, old)
    new = apply(old, act)
    assert "plays Cougar for 10 and places it" in str(bgalog.texts(old, act, new, ["Ann", "Bob"]))
    i = next(i for i, e in enumerate(new.prompt.args["pending"]) if e.get("source") == "mapT2")
    gain = next(a for a in legal_actions(new) if a.kind == "choose_effect" and a.args["index"] == i)
    assert "gains 2 appeal (Map T2)" in str(bgalog.texts(new, gain, apply(new, gain), ["Ann", "Bob"]))
