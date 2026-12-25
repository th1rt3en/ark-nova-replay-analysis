"""Generated stages, work package T3 (docs/tournament_revamp_plan.md section 3): the draws of a round robin, a league, a single and a double elimination (`tournaments/brackets.py`),
and over the routes a draw that fills its later series as the results come in, byes included."""
import random
from collections import Counter

import pytest

from ark_nova.tournaments import brackets
from test_tournament_structure import Cup, _iso, _ok


def _pairs(items):
    return [(x["a"]["entrant"], x["b"]["entrant"]) for x in items]


def test_a_league_gives_everyone_n_different_opponents_and_white_in_half():
    for n, k in ((7, 4), (5, 4), (23, 4), (9, 2), (8, 3), (40, 6)):
        p = brackets.league(k, n, random.Random(n))
        pairs = _pairs(p["items"])
        assert len(pairs) == n * k // 2 and len({frozenset(x) for x in pairs}) == len(pairs)
        count = Counter(i for x in pairs for i in x)
        assert set(count.values()) == {k} and len(count) == n
        if k % 2 == 0:
            assert set(Counter(a for a, _ in pairs).values()) == {k // 2}
    with pytest.raises(brackets.DrawError) as e:
        brackets.league(3, 7, random.Random(1))
    assert e.value.code == "odd_league" and "Use 2 or 4 opponents" in e.value.message
    with pytest.raises(brackets.DrawError):
        brackets.league(4, 4, random.Random(1))


def test_a_round_robin_by_seed_pots_and_its_rounds():
    p = brackets.round_robin({"groups": 2, "legs": 1, "draw": "snake"}, [{} for _ in range(8)], random.Random(1))
    assert p["groups"] == {"A": [0, 3, 4, 7], "B": [1, 2, 5, 6]} and len(p["items"]) == 12 and p["rounds"] == ["Round 1", "Round 2", "Round 3"]
    for g, members in p["groups"].items():
        mine = [x for x in p["items"] if x["label"] == f"Group {g}"]
        assert {frozenset(x) for x in _pairs(mine)} == {frozenset((a, b)) for a in members for b in members if a < b}
        for r in (1, 2, 3):
            played = [i for x in mine if x["round"] == r for i in (x["a"]["entrant"], x["b"]["entrant"])]
            assert sorted(played) == sorted(members)
    odd = brackets.round_robin({"groups": 1, "legs": 2, "draw": "random"}, [{} for _ in range(5)], random.Random(2))
    assert len(odd["items"]) == 20 and len(odd["rounds"]) == 10


def test_brackets_seed_byes_and_the_double_elimination_shape():
    assert brackets.positions(8) == [1, 8, 4, 5, 2, 7, 3, 6]
    se = brackets.single_elim(5, True)
    first = [x for x in se["items"] if x["round"] == 1]
    assert [("bye" in x["b"]) for x in first] == [True, False, True, True]            # seeds 1, 2 and 3 have a bye; 4 plays 5
    assert se["rounds"] == ["Quarterfinals", "Semifinals", "Final", "Third place"]
    for n in (4, 8, 24, 64):
        de = brackets.double_elim(n, {"upper": "Perception", "lower": "Scavenging"})
        size = 1 << (n - 1).bit_length()
        assert len(de["items"]) == 2 * size - 2 and de["items"][-1]["key"] == "GF"
        keys = set()
        for x in de["items"]:                                                           # (every series comes after the ones it waits for)
            for s in (x["a"], x["b"]):
                assert "from" not in s or s["from"] in keys
            keys.add(x["key"])
        losers = Counter(s["from"] for x in de["items"] for s in (x["a"], x["b"]) if s.get("take") == "loser")
        assert set(losers) == {x["key"] for x in de["items"] if x["key"].startswith("U")} and set(losers.values()) == {1}


def _seeded_cup(n=4):
    w = Cup()
    for i, name in enumerate(["Alice", "Bobby", "Catty", "Danny"][:n]):
        _ok(w.admin.post(f"/api/tournaments/{w.tid}/entrants", json={"player": name, "seed": i + 1}))
    return w


def _series_by_label(w):
    d = _ok(w.admin.get(f"/api/tournaments/{w.tid}"))
    return {s["label"]: s for s in d["series"]}


def test_a_single_elimination_draw_fills_the_final_and_the_third_place_match():
    w = _seeded_cup()
    st = w.stage(type="single_elim", config={"format": "Bo1", "third_place": True})
    assert st["config"]["third_place"] is True
    drawn = _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    assert drawn["series_count"] == 4 and [r["name"] for r in drawn["rounds"]] == ["Semifinals", "Final", "Third place"] and drawn["draw"]["seed"] is not None
    assert w.admin.post(f"/api/stages/{st['id']}/draw", json={}).json()["status"] == "drawn"
    s = _series_by_label(w)
    sf1, sf2 = s["Semifinals 1"], s["Semifinals 2"]
    assert {sf1["players"]["a"]["username"], sf1["players"]["b"]["username"]} == {"Alice", "Danny"}       # (1 against 4)
    w.win(sf1["id"], "Danny")
    w.win(sf2["id"], "Bobby")
    s = _series_by_label(w)
    assert [s["Final"]["players"][x]["username"] for x in "ab"] == ["Danny", "Bobby"]
    assert [s["Third place"]["players"][x]["username"] for x in "ab"] == ["Alice", "Catty"]
    assert any(a["action"] == "stage_drawn" for a in _ok(w.admin.get(f"/api/tournaments/{w.tid}/audit"))["audit"])


def test_a_bye_puts_the_top_seed_into_the_final_at_once():
    w = _seeded_cup(3)
    st = w.stage(type="single_elim", config={"format": "Bo1"})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    s = _series_by_label(w)
    assert s["Semifinals 1"]["status"] == "finished" and s["Semifinals 1"]["bye"] is True
    assert s["Final"]["players"]["a"]["username"] == "Alice" and s["Final"]["status"] == "pending"
    w.win(s["Semifinals 2"]["id"], "Catty")
    assert _series_by_label(w)["Final"]["status"] == "open"


def test_a_double_elimination_sends_the_losers_down_and_the_grand_final_has_a_head_start():
    w = _seeded_cup()
    st = w.stage(type="double_elim", config={"format": "Bo1", "formats": {"grand_final": {"games": 3, "head_start": {"slot": "a", "wins": 1}}},
                                             "names": {"upper": "Perception", "lower": "Scavenging"}})
    assert w.admin.post(f"/api/tournaments/{w.tid}/stages", json={"stage": {"name": "G", "type": "league", "config": {"format": {"games": 3, "head_start": {"slot": "a", "wins": 1}}}}}).json()["status"] == "head_start"
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    s = _series_by_label(w)
    assert len(s) == 6
    w.win(s["Perception Semifinals 1"]["id"], "Alice")
    w.win(s["Perception Semifinals 2"]["id"], "Bobby")
    s = _series_by_label(w)
    assert {s["Scavenging Round 1"]["players"][x]["username"] for x in "ab"} == {"Danny", "Catty"}
    w.win(s["Perception Final"]["id"], "Bobby")
    w.win(s["Scavenging Round 1"]["id"], "Catty")
    s = _series_by_label(w)
    assert {s["Scavenging Round 2"]["players"][x]["username"] for x in "ab"} == {"Catty", "Alice"}
    w.win(s["Scavenging Round 2"]["id"], "Alice")
    gf = _series_by_label(w)["Grand Final"]
    assert [gf["players"][x]["username"] for x in "ab"] == ["Bobby", "Alice"] and gf["score"] == {"a": 1, "b": 0} and gf["format"] == "Bo3, 1-0 head start for A"


def test_a_league_draw_from_a_list_of_players():
    w = Cup()
    st = w.stage(type="league", config={"format": "Bo3", "opponents": 2})
    assert w.admin.post(f"/api/stages/{st['id']}/draw", json={"players": ["Alice", "Bobby"]}).json()["status"] == "too_few"
    d = _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={"players": ["Alice", "Bobby", "Catty", "Danny"]}))
    assert d["series_count"] == 4 and [r["name"] for r in d["rounds"]] == ["League"]
    series = _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["series"]
    count = Counter(s["players"][x]["username"] for s in series for x in "ab")
    assert set(count.values()) == {2} and all(s["format"] == "Bo3" and s["stage_id"] == st["id"] for s in series)
    assert w.admin.post(f"/api/tournaments/{w.tid}/stages", json={"stage": {"name": "P", "type": "playoff"}}).json()["status"] == "bad_config"        # (a playoff is made from a stage before)


def test_drawing_a_stage_ends_the_sign_up_so_nobody_leaves_joins_or_moves_up_afterwards():
    w = Cup()
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"registration": {"cap": 2}, "reason": "sign-up"}))        # (no closing time)
    for c in (w.alice, w.bob, w.cat):
        _ok(c.post(f"/api/tournaments/{w.tid}/register", json={}))
    st = w.stage(type="single_elim", config={"format": "Bo1"})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    assert _ok(w.alice.get(f"/api/tournaments/{w.tid}"))["registration"]["state"] == "closed"
    assert w.alice.post(f"/api/tournaments/{w.tid}/unregister", json={}).json()["status"] == "registration_closed"
    assert w.dan.post(f"/api/tournaments/{w.tid}/register", json={}).json()["status"] == "registration_closed"
    _ok(w.admin.post(f"/api/tournaments/{w.tid}/remove", json={"player": "Alice", "how": "withdrawn", "played": "keep", "reason": "asked to leave"}))
    status = {e["username"]: e["status"] for e in _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["entrants"]}
    assert status == {"Alice": "withdrawn", "Bobby": "confirmed", "Catty": "waitlisted"}


def test_an_admin_removes_a_player_who_has_not_checked_in_and_one_on_the_waiting_list():
    w = Cup()
    reg = {"cap": 2, "check_in": {"opens_at": _iso(w, 60), "closes_at": _iso(w, 120)}}
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"registration": reg}))
    for c in (w.alice, w.bob, w.cat, w.dan):
        _ok(c.post(f"/api/tournaments/{w.tid}/register", json={}))
    for name, how in (("Catty", "disqualified"), ("Alice", "withdrawn")):                                      # (waiting list, then signed up: Danny moves up)
        _ok(w.admin.post(f"/api/tournaments/{w.tid}/remove", json={"player": name, "how": how, "played": "keep", "reason": "no show"}))
    status = {e["username"]: e["status"] for e in _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["entrants"]}
    assert status == {"Alice": "withdrawn", "Bobby": "registered", "Catty": "disqualified", "Danny": "registered"}
