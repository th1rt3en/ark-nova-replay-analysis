"""The admins' tools for a tournament game (docs/admin_games_plan.md): pause / resume, a clock set to the maximum, the force undo, and the move of a tournament game to a
new engine version (any other game goes on from its position), on the in-memory twin of the table keeper; then the routes of the Games tab."""
import hashlib
import random
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ark_nova.accounts.service import AccountService
from ark_nova.accounts.store import MemoryStore
from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.live import service as live_service
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.keeper import Forbidden
from ark_nova.live.service import IllegalMove, LiveService, Paused

from account_helpers import GOOD, signup


class FastHasher:
    def hash(self, p):
        return hashlib.sha256(p.encode()).hexdigest()

    def verify(self, h, p):
        return h == self.hash(p)

    def needs_rehash(self, h):
        return False

ADMIN = SimpleNamespace(id="P9", username="Referee")


def table(tournament=True, keeper=None, seat_accounts=None, version="test", time_control=None):
    keeper = keeper or FakeKeeper()
    svc = LiveService(keeper, engine_version=version)
    g = svc.create(tail_seed=7, tournament={"match_id": "M1"} if tournament else None, time_control=time_control or {"speed": "normal"}, seat_accounts=seat_accounts)
    for i, t in enumerate(g["tokens"]):
        svc.join(g["game_id"], t, f"Player {i}")
    return keeper, svc, g


def play(svc, g, moves, rng):
    for _ in range(moves):
        views = [svc.view(g["game_id"], t) for t in g["tokens"]]
        movers = [(t, v) for t, v in zip(g["tokens"], views) if v.get("decision")]
        t, v = rng.choice(movers)
        svc.move(g["game_id"], t, v["version"], rng.choice(v["decision"]["actions"]))


def mover(svc, g):
    for t in g["tokens"]:
        v = svc.view(g["game_id"], t)
        if v.get("decision"):
            return t, v
    raise AssertionError("nobody to move")


def test_a_pause_stops_the_clocks_and_every_move_until_it_is_resumed():
    keeper, svc, g = table()
    gid = g["game_id"]
    play(svc, g, 3, random.Random(1))
    t, v = mover(svc, g)
    out = svc.admin_pause(gid, ADMIN, "  a dispute   about Hunter ")
    assert out["paused"]["reason"] == "a dispute about Hunter" and out["paused"]["by_name"] == "Referee" and "by" not in out["paused"]
    cfg = keeper.state(gid)["config"]
    assert cfg["clock"]["running"] == [False, False] and cfg["paused"]["by"] == "P9"
    assert keeper.notices[-1][1]["type"] == "admin" and keeper.notices[-1][1]["what"] == "pause"
    for call in (lambda: svc.move(gid, t, v["version"], v["decision"]["actions"][0]), lambda: svc.concede(gid, t), lambda: svc.timeout(gid, t),
                 lambda: svc.abandon_propose(gid, t), lambda: svc.preview(gid, t, v["version"], v["decision"]["actions"][0])):
        with pytest.raises(Paused):
            call()
    assert svc.skeleton(gid)["paused"]["reason"] == "a dispute about Hunter"
    with pytest.raises(IllegalMove):
        svc.admin_pause(gid, ADMIN, "again")
    with pytest.raises(IllegalMove):
        LiveService(keeper, engine_version="test").admin_pause(gid, ADMIN, "")       # (a reason is needed; another instance sees the pause too)
    svc.admin_resume(gid, ADMIN)
    cfg = keeper.state(gid)["config"]
    assert cfg["paused"] is None and any(cfg["clock"]["running"]) and "paused" not in cfg["clock"]
    svc.move(gid, t, v["version"], v["decision"]["actions"][0])                       # (the game goes on)
    with pytest.raises(IllegalMove):
        svc.admin_resume(gid, ADMIN)


def test_only_tournament_games_and_not_by_an_admin_who_plays_in_it():
    _, svc, g = table(tournament=False)
    for call in (lambda: svc.admin_game(g["game_id"]), lambda: svc.admin_pause(g["game_id"], ADMIN, "x")):
        with pytest.raises(IllegalMove):
            call()
    _, svc, g = table(seat_accounts=["P9", "P8"])
    with pytest.raises(Forbidden):
        svc.admin_pause(g["game_id"], ADMIN, "x")
    svc.admin_pause(g["game_id"], SimpleNamespace(id="P7", username="Other"), "x")


def test_a_clock_is_set_to_its_maximum():
    keeper, svc, g = table()
    gid = g["game_id"]
    clock = keeper.state(gid)["config"]["clock"]
    keeper.update_config(gid, {"clock": {**clock, "remaining": [5000, 7000]}})
    svc._cache.clear()
    out = svc.admin_clock_max(gid, ADMIN, [1])
    assert out["clock"]["remaining"][1] == clock["start"] and out["clock"]["remaining"][0] <= 5000
    svc.admin_clock_max(gid, ADMIN, [0, 1])
    assert keeper.state(gid)["config"]["clock"]["remaining"][0] == clock["start"]
    with pytest.raises(IllegalMove):
        svc.admin_clock_max(gid, ADMIN, [2])


def test_force_undo_goes_back_to_a_move_and_the_game_goes_on_from_there():
    keeper, svc, g = table()
    gid = g["game_id"]
    play(svc, g, 12, random.Random(2))
    keeper2, svc2, g2 = table(keeper=FakeKeeper())                                    # (the same game played to version 6 on its own: what the undo must give)
    for item in keeper.record(gid)["actions"][:6]:
        t = g2["tokens"][item["action"]["player"]]
        svc2.move(g2["game_id"], t, keeper2.state(g2["game_id"])["version"], item["action"])
    want = svc2._load(g2["game_id"], fresh=True).state.to_dict()
    with pytest.raises(IllegalMove):
        svc.admin_rewind(gid, ADMIN, 6, "pause first")
    svc.admin_pause(gid, ADMIN, "Hunter showed the wrong cards")
    with pytest.raises(IllegalMove):
        svc.admin_rewind(gid, ADMIN, 12, "nothing to take back")
    clock_before = keeper.state(gid)["config"]["clock"]["remaining"]
    out = svc.admin_rewind(gid, ADMIN, 6, "an engine bug")
    assert out == {"version": 6, "taken": 6, "note": "An admin took back moves 7 to 12: an engine bug"}
    s = keeper.state(gid)
    assert s["version"] == 6 and len(keeper.record(gid)["steps"]) == 6 and s["config"]["paused"]["note"] == out["note"]
    assert s["config"]["clock"]["remaining"] == clock_before                          # (the clocks keep their time)
    assert keeper.notices[-1][1] == {"type": "admin", "what": "rewind", "reload": True, "note": out["note"]}
    assert svc._load(gid).state.to_dict() == want
    assert LiveService(keeper, engine_version="test")._load(gid).state.to_dict() == want          # (a cold server folds the same state from the keeper)
    assert svc.view(gid, None)["version"] == 6
    svc.admin_resume(gid, ADMIN)
    play(svc, g, 4, random.Random(3))
    assert keeper.state(gid)["version"] == 10


def test_an_engine_release_moves_a_tournament_game_and_lets_any_other_go_on():
    keeper, svc, g = table()
    play(svc, g, 8, random.Random(4))
    k2, s2, g2 = table(tournament=False)
    play(s2, g2, 3, random.Random(5))
    new = LiveService(keeper, engine_version="test-2")
    assert new.view(g["game_id"], g["tokens"][0])["version"] == 8
    s = keeper.state(g["game_id"])
    assert s["engine_version"] == "test-2" and s["config"]["engine_version"] == "test-2" and s["config"]["engine_moves"][-1]["from"] == "test"
    play(new, g, 3, random.Random(6))
    assert LiveService(keeper, engine_version="test-2")._load(g["game_id"]).version == 11
    want = s2._load(g2["game_id"], fresh=True).state.to_dict()
    new2 = LiveService(k2, engine_version="test-2")
    assert new2.view(g2["game_id"], None)["version"] == 3 and new2._load(g2["game_id"]).state.to_dict() == want
    s = k2.state(g2["game_id"])
    assert s["status"] == "playing" and s["engine_version"] == "test-2" and s["config"]["engine_moves"][-1]["from"] == "test" and not s["config"].get("paused")
    play(new2, g2, 3, random.Random(6))
    assert LiveService(k2, engine_version="test-2")._load(g2["game_id"]).version == 6


def test_a_turn_based_game_keeps_every_move_through_a_release_whatever_the_new_rules_refuse(monkeypatch):
    keeper, svc, g = table(tournament=False, time_control={"start": 3 * 86400, "increment": 7200})
    gid = g["game_id"]
    play(svc, g, 9, random.Random(8))
    want, clock = svc._load(gid, fresh=True).state.to_dict(), keeper.state(gid)["config"]["clock"]
    s = keeper.state(gid)
    assert s["snapshot"]["version"] == 9 and s["actions"] == []                      # (the position is stored with every move: nothing is played again)
    with monkeypatch.context() as m:
        m.setattr(live_service.fork, "is_legal", lambda st, act: False)
        assert LiveService(keeper, engine_version="test-2")._load(gid).state.to_dict() == want
    s = keeper.state(gid)
    assert s["version"] == 9 and s["status"] == "playing" and s["engine_version"] == "test-2" and s["config"]["clock"] == clock and len(keeper.record(gid)["steps"]) == 9
    play(LiveService(keeper, engine_version="test-3"), g, 3, random.Random(9))       # (and through the next one)
    assert keeper.state(gid)["version"] == 12


def test_a_real_time_game_goes_back_to_before_the_move_the_new_rules_refuse(monkeypatch):
    keeper, svc, g = table(tournament=False)
    gid = g["game_id"]
    play(svc, g, 6, random.Random(8))
    real, seen = live_service.fork.is_legal, []
    monkeypatch.setattr(live_service.fork, "is_legal", lambda st, act: (seen.append(1), len(seen) <= 4 and real(st, act))[1])
    new = LiveService(keeper, engine_version="test-2")
    assert new.view(gid, None)["version"] == 4
    monkeypatch.undo()
    s = keeper.state(gid)
    assert s["status"] == "playing" and s["version"] == 4 and not s["config"].get("paused") and any(s["config"]["clock"]["running"])
    assert keeper.notices[-1][1]["reload"] is True
    play(new, g, 3, random.Random(9))
    assert keeper.state(gid)["version"] == 7


def test_a_move_the_new_engine_refuses_pauses_the_game_until_an_admin_takes_it_back(monkeypatch):
    keeper, svc, g = table()
    gid = g["game_id"]
    play(svc, g, 8, random.Random(7))
    actions = keeper.record(gid)["actions"]
    key = lambda a: (a["player"], a["kind"], repr(a.get("args")))
    i = next(i for i in range(3, len(actions)) if key(actions[i]["action"]) not in {key(x["action"]) for x in actions[:i]})      # (a move played once: an undo can repeat a move)
    bad, at = actions[i]["action"], i + 1                                            # (refused by the "new rules" in the position it was played in)
    cfg0 = keeper.state(gid)["config"]
    before5 = svc._fold(live_service.new_game(cfg0["options"], cfg0["player_ids"], cfg0["tail_seed"]), actions[:i], 0, [])[0].to_dict()
    real = live_service.fork.is_legal
    monkeypatch.setattr(live_service.fork, "is_legal", lambda st, act: False if (act.player, act.kind, act.args) == (bad["player"], bad["kind"], bad["args"]) and st.to_dict() == before5 else real(st, act))
    new = LiveService(keeper, engine_version="test-2")
    new.view(gid, None)
    cfg = keeper.state(gid)["config"]
    assert cfg["paused"]["blocked_at"] == at and cfg["clock"]["running"] == [False, False] and keeper.state(gid)["engine_version"] == "test"
    assert new.skeleton(gid)["paused"]["blocked"] is True
    t, v = g["tokens"][0], new.view(gid, g["tokens"][0])
    with pytest.raises(Paused):
        new.concede(gid, t)
    with pytest.raises(IllegalMove):
        new.admin_resume(gid, ADMIN)
    with pytest.raises(IllegalMove):
        new.admin_rewind(gid, ADMIN, at, "too late")                                  # (the refused move is still in it)
    new.admin_rewind(gid, ADMIN, at - 1, "the rules were fixed")
    s = keeper.state(gid)
    assert s["version"] == at - 1 and s["engine_version"] == "test-2" and "blocked_at" not in s["config"]["paused"]
    new.admin_resume(gid, ADMIN)
    assert keeper.state(gid)["config"]["paused"] is None


def test_the_games_tab_routes():
    keeper = FakeKeeper()
    live = LiveService(keeper, engine_version="test")
    accounts = AccountService(MemoryStore(), None, FastHasher())
    c = TestClient(create_app(Settings(), accounts=accounts, live=live))
    g = live.create(tail_seed=3, tournament={"match_id": "M2"})
    for i, t in enumerate(g["tokens"]):
        live.join(g["game_id"], t, f"Player {i}")
    gid = g["game_id"]
    assert c.get(f"/api/admin/games/{gid}").status_code == 401
    assert signup(c, "Alice", GOOD).status_code == 200
    assert c.get(f"/api/admin/games/{gid}").status_code == 403
    accounts.store.grant_role(accounts.store.by_username("alice").id, "admin", "script", "2026-12-16T10:00:00")
    r = c.get(f"/api/admin/games/{gid}")
    assert r.status_code == 200 and r.json()["status"] == "playing" and r.json()["paused"] is None and r.headers["cache-control"] == "no-store"
    assert c.post(f"/api/admin/games/{gid}/pause", json={"reason": "a check"}).json()["paused"]["by_name"] == "Alice"
    t = g["tokens"][0]
    assert c.post(f"/api/games/{gid}/concede", headers={"X-Seat-Token": t}).status_code == 423
    assert c.post(f"/api/admin/games/{gid}/clock", json={"seats": [0]}).status_code == 200
    assert c.post(f"/api/admin/games/{gid}/resume", json={}).status_code == 200
    assert c.get("/api/admin/games/E999").status_code == 404
    rows = c.get("/api/admin/audit").json()["rows"]
    assert [r["action"] for r in rows][:3] == ["game_resume", "game_clock_max", "game_pause"]
    bad = c.post(f"/api/admin/games/{gid}/pause", json={"reason": "x"}, headers={"Origin": "https://evil.example"})
    assert bad.status_code == 403
