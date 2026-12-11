"""The order of a card's effects in a game played in the page (engine/order.py, owner 2026-12-07): a sponsor's printed reputation / appeal / conservation are effects
with a button; a building's placement bonuses are resolved with it; a sponsor building cannot be played without a place for its building, and no move leaves a pending
one without a place (Okapi Stable: its own Marketing may make room first, Diversity Researcher). Replays are not affected (`state.played` is off)."""
import copy

from ark_nova.engine import build_action, game
from ark_nova.engine.board import board_of
from ark_nova.engine.effects import build_options, build_rules
from ark_nova.engine.state import Building

_BASE = {}


def _start(hand, money=60, seed=4):
    if seed not in _BASE:
        st = game.new_game({"confirm_turns": True}, ["a", "b"], seed)
        while st.prompt.kind != "choose_action_card":
            st = game.apply(st, game.legal_actions(st)[0])
        _BASE[seed] = st
    st = copy.deepcopy(_BASE[seed])
    seat = st.prompt.player
    p = st.players[seat]
    p.hand += hand
    p.money, p.x_tokens = money, 5
    for c in p.action_cards:
        if c.type == "sponsors":
            c.level = 2
    ch = [a for a in game.legal_actions(st) if a.kind == "choose_action_card" and a.args.get("type") == "sponsors"]
    return game.apply(st, max(ch, key=lambda a: a.args.get("spend", 0))), seat


def _play(st, card):
    return game.apply(st, next(a for a in game.legal_actions(st) if a.kind == "play_sponsor" and a.args["card"] == card))


def _only_room_on_terrain(st, seat):
    """Fills the map with size-1 buildings so that Okapi Stable fits only where it covers water / rock (with Diversity Researcher)."""
    p = st.players[seat]
    t, rules = build_rules("S253", st.config.marine_worlds)
    p.sponsors.append("S219")
    terrain = [o for o in build_options(st, seat, t, rules)]
    p.sponsors.remove("S219")
    plain = set(build_options(st, seat, t, rules))
    keep = set(build_action.footprint(t, *next(o for o in terrain if o not in plain)))
    while True:
        opts = [o for o in build_options(st, seat, "size-1", {}) if (o[0], o[1]) not in keep]
        if not opts:
            break
        x, y, k = opts[0]
        p.buildings.append(Building(id=1000 + len(p.buildings), type="size-1", x=x, y=y, rotation=k))
    for _ in range(80):
        left = build_options(st, seat, t, rules)
        cells = [c for c in build_action.footprint(t, *left[0]) if c not in keep] if left else []
        if not cells:
            break
        p.buildings.append(Building(id=3000 + len(p.buildings), type="size-1", x=cells[0][0], y=cells[0][1], rotation=0))
    assert not build_options(st, seat, t, rules)


def test_a_sponsors_printed_gains_are_effects_with_a_button():
    st, seat = _start(["S254"])
    before = (st.players[seat].reputation, st.players[seat].conservation)
    st = _play(st, "S254")                                                   # Zoo School: 1 reputation, 1 conservation, a card, the building
    assert (st.players[seat].reputation, st.players[seat].conservation) == before
    kinds = sorted((e["kind"], e.get("res", "")) for e in st.prompt.args["pending"])
    assert kinds == [("build", ""), ("gain", "conservation"), ("gain", "reputation"), ("take", "")]


def test_okapi_stable_and_the_marketed_building_in_any_order():
    st, seat = _start(["S253", "S255"])
    st = _play(st, "S253")
    st = game.apply(st, next(a for a in game.legal_actions(st) if a.kind == "choose_effect" and a.args.get("card") == "S255"))
    assert {a.args["type"] for a in game.legal_actions(st) if a.kind == "place_building"} == {"okapi", "adventure"}


def test_a_sponsor_building_without_a_place_cannot_be_played_okapi_only_with_a_marketing_that_makes_room():
    st, seat = _start(["S253"])
    _only_room_on_terrain(st, seat)
    assert "S253" not in {a.args["card"] for a in game.legal_actions(st) if a.kind == "play_sponsor"}
    st, seat = _start(["S253", "S219"])
    _only_room_on_terrain(st, seat)
    assert "S253" in {a.args["card"] for a in game.legal_actions(st) if a.kind == "play_sponsor"}
    st = _play(st, "S253")
    moves = [a for a in game.legal_actions(st) if a.player == seat and a.kind not in ("undo_last", "restart_turn")]
    assert [(a.kind, a.args.get("card")) for a in moves] == [("choose_effect", "S219")]          # only the Marketing that makes room: no skip, no other sponsor
    st = game.apply(st, moves[0])
    assert any(a.kind == "place_building" and a.args["type"] == "okapi" for a in game.legal_actions(st))


def test_a_building_bonus_cannot_take_the_only_place_of_a_pending_sponsor_building():
    from ark_nova.engine import effects
    st, seat = _start(["S253"], seed=2)                                     # (a map where the kiosk's only places would block the Okapi Stable)
    p = st.players[seat]
    t, rules = build_rules("S253", st.config.marine_worlds)
    keep = set(build_action.footprint(t, *build_options(st, seat, t, rules)[0]))
    while True:
        opts = [o for o in build_options(st, seat, "size-1", {}) if (o[0], o[1]) not in keep]
        if not opts:
            break
        p.buildings.append(Building(id=1000 + len(p.buildings), type="size-1", x=opts[0][0], y=opts[0][1], rotation=opts[0][2]))
    st = _play(st, "S253")
    st.prompt.args["pending"] = [e for e in st.prompt.args["pending"] if e["kind"] != "marketing"]          # (no Marketing that could make room)
    st.prompt.args["pending"].append({"kind": "build", "source": "bonus", "type": "kiosk", "rules": {}, "optional": True, "double": False, "player": seat})
    raw = [a for a in effects.legal(st, st.players[seat]) if a.kind == "place_building" and a.args["type"] == "kiosk"]
    offered = [a for a in game.legal_actions(st) if a.kind == "place_building" and a.args["type"] == "kiosk"]
    for a in offered:                                                        # every kiosk that is offered leaves the Okapi Stable a place
        p.buildings.append(Building(id=-1, type="kiosk", x=a.args["x"], y=a.args["y"], rotation=a.args["rotation"]))
        assert build_options(st, seat, t, rules)
        p.buildings.pop()
    blocked = [a for a in raw if a not in offered]
    assert blocked                                                           # (and the ones that would take its only place are not)


def test_a_buildings_placement_bonuses_are_resolved_with_it():
    st, seat = _start(["S254"])
    st = _play(st, "S254")
    bd = board_of(st.players[seat])
    two = next((a for a in game.legal_actions(st) if a.kind == "place_building"
                and len(build_action.placement_bonuses(bd, build_action.footprint(a.args["type"], a.args["x"], a.args["y"], a.args["rotation"]))) >= 2), None)
    if two is None:
        return                                                               # (no place covers two bonuses on this map)
    st = game.apply(st, two)
    pending = st.prompt.args["pending"]
    focus = {i for i, e in enumerate(pending) if e.get("focus")}
    assert focus and {e["kind"] for i, e in enumerate(pending) if i in focus} == {"pbonus"}
    moves = [a for a in game.legal_actions(st) if a.player == seat and a.kind not in ("undo_last", "restart_turn")]
    assert moves and all(a.kind in ("choose_effect", "skip_effect") and a.args["index"] in focus for a in moves)


def test_replays_are_not_affected():
    st, seat = _start(["S254"])
    st.config.confirm_turns = False
    st.config.reveal_first = False
    rep = st.players[seat].reputation
    st = _play(st, "S254")
    assert st.players[seat].reputation == rep + 1                            # (a replay pays the printed gains at once, as BGA's log does)


def _cp_to_two(seat_cp=1):
    """Zoo School played (its 1 conservation is an open effect) with an upgrade open beside it, as a map 11 project bonus leaves it; the player at `seat_cp`."""
    st, seat = _start(["S254"])
    st = _play(st, "S254")
    st.players[seat].conservation = seat_cp
    st.prompt.args["pending"].append({"kind": "upgrade", "player": seat, "optional": False})
    i = next(j for j, e in enumerate(st.prompt.args["pending"]) if e["kind"] == "gain" and e.get("res") == "conservation")
    return st, seat, next(a for a in game.legal_actions(st) if a.kind == "choose_effect" and a.args["index"] == i)


def test_a_decision_an_effect_leads_to_is_decided_first():
    """Owner 2026-12-10: the conservation gain reaches 2; the worker / upgrade choice is a view of its own, the upgrade that was open already waits until it is made."""
    st, seat, gain = _cp_to_two()
    st = game.apply(st, gain)
    pending = st.prompt.args["pending"]
    focus = {i for i, e in enumerate(pending) if e.get("focus")}
    assert [pending[i]["kind"] for i in focus] == ["threshold2"]
    assert not any(e.get("focus") for e in pending if e["kind"] == "upgrade")
    moves = [a for a in game.legal_actions(st) if a.player == seat and a.kind in ("choose_effect", "skip_effect", "place_building", "take_cards")]
    assert moves and all(a.kind == "choose_effect" and a.args["index"] in focus for a in moves)
    st = game.apply(st, next(a for a in moves if a.args.get("hire")))           # the worker: the open effects come back
    pending = st.prompt.args["pending"]
    if not any(e.get("focus") for e in pending):                                 # (a map whose new worker brings an upgrade of its own, 11 / T1: that one is decided first)
        kinds = {pending[a.args["index"]]["kind"] for a in game.legal_actions(st) if a.player == seat and a.kind == "choose_effect"}
        assert "upgrade" in kinds and len(kinds) > 1


def test_an_effect_that_leads_to_nothing_gives_no_focus():
    st, seat, gain = _cp_to_two(seat_cp=5)                                       # (5 -> 6: no conservation space reached)
    st = game.apply(st, gain)
    assert not any(e.get("focus") for e in st.prompt.args["pending"])
