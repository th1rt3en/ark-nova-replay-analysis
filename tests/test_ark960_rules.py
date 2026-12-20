"""The map rules of Ark960 added on 2026-12-19: the money bonuses of maps 3 / 3a stay, the kiosks of maps 7 / 7a are kept apart, the quarters of map 13, and the drawn upgrades and
conservation points of the zoo map (`ark960.draw_association`) with their effect in the game."""
import collections

import pytest

from ark_nova.engine import ark960, association, map_rules
from ark_nova.engine.board import hex_distance
from ark_nova.engine.rng import Rng
from ark_nova.engine.state import Token
from test_partner_zoo_bonuses import in_action, partner

SEEDS = range(1, 41)


def cells_of(layout, kind):
    return sorted((e["x"], e["y"]) for e in layout if e["bonus"]["type"] == kind)


@pytest.mark.parametrize("map_id", ["3", "3a"])
def test_the_money_bonuses_of_the_lake_maps_stay_and_the_neighbour_rule_counts_the_others(map_id):
    printed = cells_of(ark960.base_entries(map_id), "money")
    moved = set()
    for seed in SEEDS:
        layout = ark960.layout_for(map_id, seed)
        assert cells_of(layout, "money") == printed and ark960.check_layout(map_id, layout) == []
        rest = [(e["x"], e["y"]) for e in layout if e["bonus"]["type"] != "money"]
        assert sum(1 for i, a in enumerate(rest) for b in rest[i + 1:] if hex_distance(a, b) == 1) <= 1          # the neighbour rule is on
        assert not set(rest) & set(printed)
        moved.add(tuple(rest))
    assert len(moved) > 20                                                                                     # the others are drawn


@pytest.mark.parametrize("map_id", ["7", "7a"])
def test_the_kiosks_are_kept_three_apart_and_do_not_count_for_the_neighbour_rule(map_id):
    spots = set()
    for seed in SEEDS:
        layout = ark960.layout_for(map_id, seed)
        k = cells_of(layout, "kiosk")
        assert len(k) == 3 and all(hex_distance(a, b) >= 3 for i, a in enumerate(k) for b in k[i + 1:]) and ark960.check_layout(map_id, layout) == []
        spots.add(tuple(k))
    assert len(spots) > 20
    layout = ark960.layout_for(map_id, 3)
    close = [dict(e) for e in layout]
    a = next(e for e in close if e["bonus"]["type"] == "kiosk")
    b = [e for e in close if e["bonus"]["type"] == "kiosk"][1]
    b["x"], b["y"] = next(c for c in ((a["x"], a["y"] + 2), (a["x"], a["y"] - 2)) if c not in {(e["x"], e["y"]) for e in close})
    assert any("kiosk" in p for p in ark960.check_layout(map_id, close))


def test_map_13_puts_each_group_in_a_quarter_of_its_own_and_the_rest_outside_the_x_token_quarter():
    qs = map_rules.quarters("13")
    owner = lambda c: next((q for q, cells in qs.items() if c in cells), None)            # (None: a hex on a diagonal, which belongs to no quarter)
    of_x, seen = collections.Counter(), set()
    for seed in SEEDS:
        layout = ark960.layout_for("13", seed)
        assert ark960.check_layout("13", layout) == []
        where = {t: {owner((e["x"], e["y"])) for e in layout if e["bonus"]["type"] == t} for t in ("xtoken", "appeal", "money", "Mark")}
        assert all(len(v) == 1 for v in where.values()) and len({next(iter(v)) for v in where.values()}) == 4
        xq = next(iter(where["xtoken"]))
        of_x[xq] += 1
        assert all(owner((e["x"], e["y"])) != xq for e in layout if e["bonus"]["type"] in ("Clever", "take-in-range-or-deck"))
        seen.add(tuple(sorted((t, next(iter(v))) for t, v in where.items())))
    assert len(of_x) == 4 and len(seen) > 10                                                                    # every quarter can hold the X-tokens, the groups are drawn
    broken = ark960.layout_for("13", 5)
    broken[0]["x"], broken[0]["y"] = next(e for e in broken if e["bonus"]["type"] == "xtoken")["x"], -1
    assert ark960.check_layout("13", broken)


def test_the_quarter_bonuses_of_map_13_are_drawn_among_the_four_quarters():
    seen = set()
    for seed in range(100):
        q = ark960.extras_for("13", seed)["quarters"]
        assert sorted(map(str, q.values())) == sorted(map(str, map_rules.QUARTER_BONUS.values())) and set(q) == {"top", "right", "bottom", "left"}
        seen.add(tuple(map(str, q.values())))
    assert len(seen) > 12
    assert ark960.extras_for("1", 5)["quarters"] is None


def test_the_drawn_upgrades_and_points():
    split = collections.Counter()
    triples = set()
    for seed in range(2000):
        a = ark960.extras_for("1", seed)["assoc"]
        assert a["partner"] == ({} if a["sets"] else {"2": "upgrade"}) and a["university"] == a["partner"]
        split[bool(a["sets"])] += 1
        assert a["sets"] in ({}, {"1": "upgrade", "2": "upgrade"})
        triples.add((a["university3"], a["partner4"], a["last_worker"]))
    assert triples == {(2, 1, 0), (2, 0, 1), (1, 2, 0), (1, 0, 2), (1, 1, 1), (0, 2, 1), (0, 1, 2)}
    assert 0.21 < split[True] / 2000 < 0.29                                                                       # one game in four has the split upgrades


def test_map_11_keeps_its_third_pair_point_and_draws_the_upgrade_and_the_extra_shift():
    normal, pairs, ways = collections.Counter(), set(), set()
    for seed in range(2000):
        a = ark960.extras_for("11", seed)["assoc"]
        assert a["university3"] == 0 and a["sets"]["3"] == "conservation" and a["partner4"] + a["last_worker"] == 2
        pairs.add((a["last_worker"], a["partner4"]))
        if a["sets"].get("1"):
            assert a["sets"] == {"1": "upgrade", "2": "extra_shift", "3": "conservation"} and a["partner"] == {} and a["university"] == {}      # split: never the other way round
            normal["split"] += 1
        else:
            assert set(a["sets"]) == {"3"}
            ways.add((a["partner"]["2"], a["university"]["2"]))
            normal["normal"] += 1
    assert pairs == {(2, 0), (0, 2), (1, 1)} and ways == {("upgrade", "extra_shift"), ("extra_shift", "upgrade")}
    assert 0.21 < normal["split"] / 2000 < 0.29


def test_map_12_draws_its_fourth_binder_with_the_upgrades_and_a_map_of_the_editor_is_left_alone():
    split = normal = 0
    seen = set()
    for s in range(200):
        a = ark960.extras_for("12", s)["assoc"]
        assert "binder" not in a
        binders = [(k, n) for k in ("partner", "university", "sets") for n, e in a[k].items() if e == "binder"]
        assert len(binders) == 1                                                                          # (2 on the map + 1 on the 3rd worker + this one = 4)
        if a["sets"].get("1") == "upgrade":
            split += 1
            assert a["sets"] == {"1": "upgrade", "2": "upgrade"} and binders[0][1] == "2" and binders[0][0] in ("partner", "university")
            seen.add(binders[0][0])
        else:
            normal += 1
            assert binders == [("sets", "2")] and a["partner"] == {"2": "upgrade"} and a["university"] == {"2": "upgrade"}
    assert seen == {"university", "partner"} and 20 < split < 80 and normal > 100
    assert ark960.extras_for("BDW1", 3)["assoc"] is None


def test_the_fourth_binder_counts_where_it_was_drawn():
    from types import SimpleNamespace as N
    from ark_nova.engine import map_rules
    tok = lambda loc: N(location=loc, type="token")
    p = N(ark960={"assoc": {"partner": {"2": "binder"}, "university": {}, "sets": {}}}, buildings=[], tokens=[tok("partner_1"), tok("partner_2")], map_id="12", bonus_layout=[])
    assert map_rules.conceal_markers(p) == 1
    p.ark960 = {"assoc": {"partner": {}, "university": {"2": "binder"}, "sets": {}}}
    assert map_rules.conceal_markers(p) == 0
    p.ark960 = {"assoc": {"partner": {"2": "upgrade"}, "university": {"2": "upgrade"}, "sets": {"2": "binder"}}}
    assert map_rules.conceal_markers(p) == 0                                       # (the pair needs both)
    p.tokens += [tok("university_1"), tok("university_2")]
    assert map_rules.conceal_markers(p) == 1


def _effects(state):
    return [e["kind"] for e in state.current_action.get("threshold", []) if e["kind"] in ("upgrade", "extra_shift")]


def _place(s, p, order):
    seen = {"p": 0, "u": 0}
    for what in order:
        seen[what] += 1
        if what == "p":
            association.place_partner(s, p, partner(seen["p"], ("Africa", "Asia", "Europe", "Americas")[seen["p"] - 1]))
        else:
            association.place_university(s, p, Token(800 + seen["u"], ("fac-science-rep", "fac-science-money", "fac-science-xtoken")[seen["u"] - 1], "association_4"))


def test_the_drawn_upgrades_are_paid_where_they_were_drawn():
    for order, want in (("pp", ["upgrade"]), ("uu", ["upgrade"]), ("pu", []), ("ppuu", ["upgrade", "upgrade"])):
        s = in_action()
        p = s.players[0]
        p.map_id, p.ark960 = "1", {"assoc": {"partner": {"2": "upgrade"}, "university": {"2": "upgrade"}, "sets": {}, "partner4": 1, "university3": 2, "last_worker": 0}, "quarters": None}
        _place(s, p, order)
        assert _effects(s) == want
    for order, want in (("pu", ["upgrade"]), ("ppuu", ["upgrade", "upgrade"]), ("pp", []), ("uu", [])):          # split: the pairs
        s = in_action()
        p = s.players[0]
        p.map_id, p.ark960 = "1", {"assoc": {"partner": {}, "university": {}, "sets": {"1": "upgrade", "2": "upgrade"}, "partner4": 1, "university3": 2, "last_worker": 0}, "quarters": None}
        _place(s, p, order)
        assert _effects(s) == want


def test_map_11_with_the_extra_shift_on_the_universities():
    s = in_action()
    p = s.players[0]
    p.map_id, p.ark960 = "11", {"assoc": {"partner": {"2": "upgrade"}, "university": {"2": "extra_shift"}, "sets": {"3": "conservation"}, "partner4": 2, "university3": 0, "last_worker": 0}, "quarters": None}
    _place(s, p, "ppuu")
    assert _effects(s) == ["upgrade", "extra_shift"]
    s = in_action()
    p = s.players[0]
    p.map_id, p.ark960 = "11", {"assoc": {"partner": {}, "university": {}, "sets": {"3": "conservation"}, "partner4": 2, "university3": 0, "last_worker": 0}, "quarters": None}
    before = p.conservation
    _place(s, p, "pppuuu")
    assert p.conservation - before == 1                                                                            # the third pair, nothing from the 3rd university alone


def test_the_drawn_points_of_the_fourth_partner_zoo_and_the_third_university():
    s = in_action()
    p = s.players[0]
    p.ark960 = {"assoc": {"partner": {}, "university": {}, "sets": {}, "partner4": 2, "university3": 1, "last_worker": 0}, "quarters": None}
    before = p.conservation
    _place(s, p, "pppp")
    assert p.conservation - before == 2
    before = p.conservation
    _place_universities = [association.place_university(s, p, Token(800 + k, t, "association_4")) for k, t in enumerate(("fac-science-rep", "fac-science-money", "fac-science-xtoken"))]
    assert p.conservation - before == 1


def test_a_game_gives_both_players_the_same_drawn_extras():
    from ark_nova.engine.game import new_game
    s = new_game({"game_mode": "ark960", "marine_worlds_flag": True, "maps": ["13", "13"]}, ["1", "2"], 77)
    a, b = s.players
    assert a.ark960 == b.ark960 == ark960.extras_for("13", s.seed.tail_seed) and a.ark960["quarters"] and a.ark960["assoc"]
    assert new_game({"game_mode": "random-mirrored"}, ["1", "2"], 5).players[0].ark960 is None


def test_the_fixed_money_of_map_3_does_not_count_for_the_rock_and_water_shares():
    for seed in SEEDS[:15]:
        layout = ark960.layout_for("3", seed)
        loose = [(e["x"], e["y"]) for e in layout if e["bonus"]["type"] != "money"]
        m = ark960.measure("3", loose)
        assert m["next_to_rock"] >= -(-len(loose) * 4 // 10) and m["next_to_water"] >= -(-len(loose) * 4 // 10)


@pytest.mark.parametrize("map_id", ["1", "1a"])
def test_no_bonus_next_to_the_observation_tower(map_id):
    from ark_nova import data
    from ark_nova.engine.board import neighbours
    tower = next((s["x"], s["y"]) for s in data.map_by_id(map_id)["geometry"]["special_hexes"] if s["kind"] == "observation_tower")
    near = set(neighbours(tower))
    assert not near & set(ark960.candidates(map_id))
    layouts = set()
    for seed in range(60):
        layout = ark960.layout_for(map_id, seed)
        assert not near & {(e["x"], e["y"]) for e in layout} and ark960.check_layout(map_id, layout) == []
        layouts.add(tuple(sorted((e["x"], e["y"]) for e in layout)))
    assert len(layouts) > 55


ALL_MAPS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "T1", "1a", "2a", "3a", "4a", "5a", "6a", "7a", "8a"]


@pytest.mark.parametrize("map_id", ALL_MAPS)
def test_two_bonuses_of_a_type_are_never_side_by_side(map_id):
    fixed_types = set((ark960.special(map_id).get("fixed") or {}).get("types", []))
    for seed in range(25):
        layout = [e for e in ark960.layout_for(map_id, seed) if not ark960.is_h(e)]
        for i, a in enumerate(layout):
            for b in layout[i + 1:]:
                if a["bonus"]["type"] == b["bonus"]["type"] and a["bonus"]["type"] not in fixed_types:
                    assert hex_distance((a["x"], a["y"]), (b["x"], b["y"])) > 1, (map_id, seed, a, b)


def test_the_check_refuses_two_bonuses_of_a_type_side_by_side():
    layout = [dict(e) for e in ark960.layout_for("1", 4)]
    a = next(e for e in layout if e["bonus"]["type"] == "xtoken")
    b = [e for e in layout if e["bonus"]["type"] == "xtoken"][1]
    taken = {(e["x"], e["y"]) for e in layout}
    b["x"], b["y"] = next(c for c in ((a["x"], a["y"] + 2), (a["x"], a["y"] - 2), (a["x"] + 1, a["y"] + 1), (a["x"] - 1, a["y"] - 1)) if c not in taken)
    assert any("side by side" in p for p in ark960.check_layout("1", layout))


def test_the_rescue_bonuses_of_map_10_are_four_apart_and_keep_the_neighbour_rule():
    for seed in SEEDS:
        layout = ark960.layout_for("10", seed)
        r = cells_of(layout, "Digging")
        assert len(r) == 3 and all(hex_distance(a, b) >= 4 for i, a in enumerate(r) for b in r[i + 1:]) and ark960.check_layout("10", layout) == []
        cells = [(e["x"], e["y"]) for e in layout]
        assert sum(1 for i, a in enumerate(cells) for b in cells[i + 1:] if hex_distance(a, b) == 1) <= 1


def test_the_store_bonuses_of_map_11_are_three_apart_and_one_of_the_three_marked_hexes_holds_a_bonus():
    marked = {(3, 2), (4, 3), (3, 4)}
    hit = set()
    for seed in SEEDS:
        layout = ark960.layout_for("11", seed)
        st = cells_of(layout, "store")
        assert len(st) == 3 and all(hex_distance(a, b) >= 3 for i, a in enumerate(st) for b in st[i + 1:]) and ark960.check_layout("11", layout) == []
        on = {(e["x"], e["y"]) for e in layout} & marked
        assert on
        hit |= on
    assert hit == marked                                                                                        # (each of the three gets used)
    bare = [e for e in ark960.layout_for("11", 1) if (e["x"], e["y"]) not in marked]
    moved = [{**e} for e in ark960.layout_for("11", 1)]
    free = [c for c in ark960.candidates("11") if c not in {(e["x"], e["y"]) for e in moved} and c not in marked]
    for e in moved:
        if (e["x"], e["y"]) in marked:
            e["x"], e["y"] = free.pop()
    assert any("hold a bonus" in p for p in ark960.check_layout("11", moved))


def test_the_partner_zoo_x2_and_university_bonuses_keep_their_distance_from_the_gate_harbor_and_institute():
    for maps, kind, special, far in ((("2", "2a"), "Partner-Zoo", "gate", 2), (("4", "4a"), "Multiplier", "commercial_harbor", 8), (("6", "6a"), "Fac", "research_institute", 8)):
        for m in maps:
            sp = [s for s in ark960.data.map_by_id(m)["geometry"]["special_hexes"] if s["kind"] == special][0]
            pts = [c for c in ark960.neighbours((sp["x"], sp["y"])) if c in ark960.board(m).cells] if special == "gate" else [(sp["x"], sp["y"])]
            for seed in SEEDS:
                layout = ark960.layout_for(m, seed)
                e = [x for x in layout if x["bonus"]["type"] == kind]
                assert len(e) == 1 and all(hex_distance((e[0]["x"], e[0]["y"]), p) >= far for p in pts) and ark960.check_layout(m, layout) == []
            bad = [{**x, "x": pts[0][0], "y": pts[0][1]} if x["bonus"]["type"] == kind else x for x in ark960.layout_for(m, 1)]
            assert any("closer than" in p for p in ark960.check_layout(m, bad))
