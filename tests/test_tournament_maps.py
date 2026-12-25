"""The map procedures of a series, work package T2 (docs/tournament_revamp_plan.md section 6): fixed, random mirror / each, Sydney (bans, blind picks, the reverse
rematch, no repeats), Darwin (offer and take, the roles switch), the admin's maps; the checks at creation; the table is made on the chosen maps. Over the routes."""
import random

import pytest

from ark_nova.engine import map_select
from ark_nova.engine.game import new_game
from ark_nova.tournaments import mapproc
from test_tournament_structure import Cup, _ok


POOL8 = ["1", "2", "3", "4", "5", "6", "7", "8"]


def _match(w, sid, n):
    return _ok(w.admin.get(f"/api/series/{sid}"))["matches"][n - 1]


def _step(client, mid, kind, maps, **kw):
    return client.post(f"/api/matches/{mid}/map_step", json={"kind": kind, "maps": maps, **kw})


def _played_maps(w, sid, n):
    """The maps game `n` of the series was played on, by side a / b (from the match result: the table is gone after its wrap-up)."""
    m = _match(w, sid, n)
    by_acc = {p["account_id"]: p["map"] for p in m["result"]["players"]}
    return {x: by_acc[m["players"][x]["id"]] for x in "ab"}


def test_ban_turns_pool_sizes_and_the_refused_combinations(monkeypatch):
    assert mapproc.ban_turns("1-2-1", 2, "b") == ["b", "a", "a", "b"]
    assert mapproc.ban_turns(None, 2, "a") == ["a", "b", "a", "b"]
    with pytest.raises(mapproc.ProcError):
        mapproc.check_order("1-2", 2)                                       # (3 bans, not 2 each)
    s = {"marine_worlds": True, "map_options": {"pack1": True, "pack2": True, "alt": "include"}}
    p = mapproc.check({"type": "sydney", "random_bans": 4, "player_bans": 2, "ban_order": "1-2-1"}, s, 3, {"original"}, {True})
    assert len(p["pool"]) == 23 and p["no_repeat"] and p["reverse_rematch"] and mapproc.worst_case(p, 3) == 4 + 4 + 4
    with pytest.raises(mapproc.ProcError) as e:
        mapproc.check({"type": "darwin", "pool": POOL8, "random_bans": 2, "player_bans": 1}, {}, 3, {"original"}, {False})       # 2 + 2 + 3 x 2 = 10 > 8
    assert e.value.code == "pool_too_small"
    with pytest.raises(mapproc.ProcError) as e:
        mapproc.check({"type": "sydney", "pool": POOL8}, {}, 3, {"ark960"}, {False})
    assert e.value.code == "ark960_asymmetric"
    with pytest.raises(mapproc.ProcError) as e:
        mapproc.check({"type": "random_mirror", "pool": ["1", "11"]}, {}, 1, {"original"}, {True, "coin"})      # (map 11 needs Marine Worlds in every game)
    assert e.value.code == "bad_pool"
    assert mapproc.check({"type": "fixed", "map": "T1"}, {}, 3, {"original"}, {True})["map"] == "T1"
    monkeypatch.setenv("DRAFT_MAPS", "1")                    # (the BDW maps are offered only there, live/offered.py)
    assert "BDW1" in mapproc.check({"type": "random_mirror"}, {"map_options": {"bdw": True}}, 1, {"original"}, {False})["pool"]


def test_the_engine_starts_on_given_maps_and_refuses_bad_ones():
    st = new_game({"game_mode": "original", "marine_worlds_flag": False, "maps": ["3", "7"]}, ["1", "2"], 5)
    assert [p.map_id for p in st.players] == ["3", "7"] and st.map_select["given"]
    st = new_game({"game_mode": "ark960", "marine_worlds_flag": True, "maps": ["4", "4"]}, ["1", "2"], 5)
    assert st.players[0].bonus_layout and st.players[0].bonus_layout == st.players[1].bonus_layout
    for bad in (["3"], ["3", "11"], ["3", "nope"]):
        with pytest.raises(ValueError):
            new_game({"game_mode": "original", "marine_worlds_flag": False, "maps": bad}, ["1", "2"], 5)
    with pytest.raises(ValueError):
        new_game({"game_mode": "ark960", "marine_worlds_flag": True, "maps": ["4", "5"]}, ["1", "2"], 5)
    assert map_select.check_given(st.config, ["BDW2", "BDW2"]) == ["BDW2", "BDW2"]


def test_sydney_bans_blind_picks_the_reverse_rematch_and_no_repeats():
    w = Cup()
    w.ms.rand = random.Random(1)
    s = w.series("Alice", "Bobby", "Bo3", maps={"type": "sydney", "pool": POOL8, "random_bans": 1, "player_bans": 1, "white": "a"})
    assert s["maps"]["white"] == "a" and len(s["maps"]["bans"]) == 1
    rnd = s["maps"]["bans"][0]["map"]
    m1 = s["matches"][0]
    assert m1["maps"]["step"]["kind"] == "ban" and m1["maps"]["step"]["side"] == "a"
    assert w.alice.post(f"/api/matches/{m1['id']}/ready", json={}).json()["status"] == "maps_pending"
    assert _step(w.bob, m1["id"], "ban", "1").json()["status"] == "not_your_step"
    assert _step(w.alice, m1["id"], "ban", rnd).json()["status"] == "bad_map"
    free = [m for m in POOL8 if m != rnd]
    _ok(_step(w.alice, m1["id"], "ban", free[0]))
    v = _ok(_step(w.bob, m1["id"], "ban", free[1]))
    assert v["maps"]["step"] == {"kind": "pick", "sides": ["a", "b"], "since": v["maps"]["step"]["since"]}
    x, y = free[2], free[3]
    mine = _ok(_step(w.alice, m1["id"], "pick", x))
    assert mine["maps"]["game"]["your_pick"] == x and mine["maps"]["step"]["sides"] == ["b"]
    theirs = _ok(w.bob.get(f"/api/matches/{m1['id']}"))
    seen_admin = _ok(w.admin.get(f"/api/series/{s['id']}"))
    assert "your_pick" not in (theirs["maps"]["game"] or {}) and theirs["maps"]["game"]["picked"] == ["a"]
    g_admin = seen_admin["maps"]["games"]["1"]
    assert g_admin["maps"] is None and "your_pick" not in g_admin and all("maps" not in e for e in g_admin["log"]) and "mapstate" not in seen_admin
    assert _step(w.bob, m1["id"], "pick", free[0]).json()["status"] == "bad_map"              # (banned)
    v = _ok(_step(w.bob, m1["id"], "pick", y))
    assert v["maps"]["game"]["maps"] == {"a": x, "b": y} and v["maps"]["game"]["how"] == "asymmetric" and v["you"]["can_ready"]
    w.win(s["id"], "Alice")
    assert _played_maps(w, s["id"], 1) == {"a": x, "b": y}
    m2 = _match(w, s["id"], 2)
    assert m2["maps"]["game"]["how"] == "rematch" and m2["maps"]["game"]["maps"] == {"a": y, "b": x} and m2["maps"]["step"] is None
    w.win(s["id"], "Bobby")
    assert _played_maps(w, s["id"], 2) == {"a": y, "b": x}
    m3 = _match(w, s["id"], 3)
    assert m3["maps"]["step"]["kind"] == "pick" and x not in m3["maps"]["available"] and y not in m3["maps"]["available"]
    assert _step(w.alice, m3["id"], "pick", x).json()["status"] == "bad_map"                  # (no repeats)
    z = m3["maps"]["available"][0]
    _ok(_step(w.alice, m3["id"], "pick", z))
    v = _ok(_step(w.bob, m3["id"], "pick", z))
    assert v["maps"]["game"]["how"] == "mirror"
    w.win(s["id"], "Alice")
    assert _played_maps(w, s["id"], 3) == {"a": z, "b": z}
    assert _ok(w.admin.get(f"/api/series/{s['id']}"))["winner"] == "a"


def test_darwin_offer_and_take_and_the_roles_switch():
    w = Cup()
    s = w.series("Alice", "Bobby", "Bo3", maps={"type": "darwin", "pool": POOL8, "white": "b"})
    m1 = s["matches"][0]
    assert m1["maps"]["step"]["kind"] == "offer" and m1["maps"]["step"]["side"] == "b"
    assert _step(w.bob, m1["id"], "offer", ["3", "3"]).json()["status"] == "bad_map"
    _ok(_step(w.bob, m1["id"], "offer", ["3", "6"]))
    assert _step(w.alice, m1["id"], "take", "7").json()["status"] == "bad_map"
    v = _ok(_step(w.alice, m1["id"], "take", "6"))
    assert v["maps"]["game"]["maps"] == {"a": "6", "b": "3"}
    w.win(s["id"], "Bobby")
    m2 = _match(w, s["id"], 2)
    assert m2["maps"]["step"] == {"kind": "offer", "side": "a", "since": m2["maps"]["step"]["since"]}
    assert _step(w.alice, m2["id"], "offer", ["3", "1"]).json()["status"] == "bad_map"        # (3 was played)


def test_fixed_and_random_mirror_need_no_step_and_ark960_gets_the_same_map():
    w = Cup()
    f = w.series("Alice", "Bobby", "Bo1", maps={"type": "fixed", "map": "T1"}, settings={"marine_worlds": True})
    assert f["matches"][0]["maps"]["game"]["maps"] == {"a": "T1", "b": "T1"}
    w.win(f["id"], "Alice")
    assert _played_maps(w, f["id"], 1) == {"a": "T1", "b": "T1"}
    r = w.series("Alice", "Bobby", "Bo1", maps={"type": "random_mirror", "pool": ["4", "5"]}, settings={"game_mode": "ark960"})
    assert r["matches"][0]["maps"] is None and r["maps"] is None                               # (drawn when the game starts: nobody sees or holds a map before, owner 2026-12-25)
    assert w.ms._get("series", r["id"])[0]["mapstate"]["games"] == {}
    mid = r["matches"][0]["id"]
    _ok(w.alice.post(f"/api/matches/{mid}/ready", json={}))
    assert w.ms._get("series", r["id"])[0]["mapstate"]["games"] == {}
    gid = _ok(w.bob.post(f"/api/matches/{mid}/ready", json={}))["game_id"]
    mm = w.ms._get("series", r["id"])[0]["mapstate"]["games"]["1"]["maps"]
    assert mm["a"] == mm["b"] in ("4", "5") and gid and _match(w, r["id"], 1)["maps"] is None
    assert w.admin.post(f"/api/tournaments/{w.tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3", "settings": {"game_mode": "ark960"},
                                                                  "maps": {"type": "darwin", "pool": POOL8}}).json()["status"] == "ark960_asymmetric"


def test_an_admin_steps_in_for_a_player_and_sets_the_maps_with_a_reason():
    w = Cup()
    s = w.series("Alice", "Bobby", "Bo1", maps={"type": "free_pick", "pool": POOL8})
    mid = s["matches"][0]["id"]
    assert _step(w.admin, mid, "pick", "2").json()["status"] == "bad_side"
    v = _ok(_step(w.admin, mid, "pick", "2", side="a"))
    assert "your_pick" not in v["maps"]["game"] and v["maps"]["game"]["picked"] == ["a"]
    audit = _ok(w.admin.get(f"/api/tournaments/{w.tid}/audit"))["audit"]
    step = next(e for e in audit if e["action"] == "map_step_for_player")
    assert "maps" not in (step.get("detail") or {})
    assert _ok(w.alice.get(f"/api/matches/{mid}"))["maps"]["game"]["your_pick"] == "2"
    assert w.admin.post(f"/api/matches/{mid}/maps", json={"a": "5", "b": "6"}).json()["status"] == "bad_reason"
    v = _ok(w.admin.post(f"/api/matches/{mid}/maps", json={"a": "5", "b": "6", "reason": "Bobby is away; agreed in chat"}))
    assert v["maps"]["game"]["maps"] == {"a": "5", "b": "6"} and v["maps"]["game"]["how"] == "override" and v["maps"]["step"] is None
    a = _ok(w.admin.get(f"/api/series/{s['id']}"))
    adm = w.series("Alice", "Bobby", "Bo1", maps={"type": "admin"})
    m = adm["matches"][0]
    assert m["maps"]["step"]["kind"] == "admin" and not m["you"]["can_ready"]
    v = _ok(w.admin.post(f"/api/matches/{m['id']}/maps", json={"a": "8", "b": "8"}))
    assert v["maps"]["game"]["how"] == "admin" and a["status"] == "open"
