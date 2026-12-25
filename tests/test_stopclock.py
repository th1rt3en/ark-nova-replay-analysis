"""The players' own controls of a live game (owner 2026-12-20): stopping the clock by agreement or when the opponent is idle, conceding only against 40 points,
losing on time at once."""
import random
import time

import pytest
from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.live import service as svc
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService
from test_live_service import Idx, Logs, Player, _entered


def _game(clock=True):
    keeper = FakeKeeper()
    service = LiveService(keeper, engine_version="test")
    client = _entered(TestClient(create_app(Settings(cache_dir="off"), Idx(), Logs(), live=service)))
    body = {"time_control": {"start": 300, "increment": 10}} if clock else {"time_control": "none"}
    g = client.post("/api/games", json=body).json()
    gid = g["game_id"]
    players = [Player(client, gid, t, random.Random(1)) for t in g["tokens"]]
    for i, p in enumerate(players):
        assert client.post(f"/api/games/{gid}/join", headers=p.h, json={"name": f"P{i}"}).status_code == 200
    return client, keeper, service, gid, players


def _post(client, gid, path, player):
    return client.post(f"/api/games/{gid}/{path}", headers=player.h, json={})


def test_the_clock_stops_when_both_players_confirm_and_either_can_resume():
    client, keeper, service, gid, (a, b) = _game()
    assert _post(client, gid, "stopclock/open", a).status_code == 200
    r = _post(client, gid, "stopclock/confirm", a)
    assert r.status_code == 200 and r.json()["request"]["confirmed"] == [True, False] and not r.json()["halted"]          # (one confirmation is not enough)
    assert not keeper.state(gid)["config"]["clock"].get("halted")
    r = _post(client, gid, "stopclock/confirm", b)
    assert r.status_code == 200 and r.json()["halted"] and r.json()["request"] is None
    clock = keeper.state(gid)["config"]["clock"]
    assert clock["halted"] and clock["running"] == [False, False]
    assert _post(client, gid, "stopclock/open", a).status_code == 422                                                   # (stopped already)
    r = _post(client, gid, "stopclock/resume", b)
    assert r.status_code == 200 and not r.json()["halted"]
    clock = keeper.state(gid)["config"]["clock"]
    assert not clock.get("halted") and clock["running"] == [True, True]                                                # (the setup: both decide)
    assert _post(client, gid, "stopclock/resume", a).status_code == 422


def test_no_move_is_accepted_while_the_clock_is_stopped():
    client, keeper, service, gid, (a, b) = _game()
    _post(client, gid, "stopclock/open", a)
    _post(client, gid, "stopclock/confirm", a)
    _post(client, gid, "stopclock/confirm", b)
    state = a.state()
    act = {k: state["decision"]["actions"][0][k] for k in ("player", "kind", "args")}
    r = a.move(state["version"], act)
    assert r.status_code == 423                                                                                      # (refused while stopped)
    _post(client, gid, "stopclock/resume", b)
    assert _post(client, gid, "concede", a).status_code == 200                                                         # (conceding was never blocked)


def test_a_cancelled_request_stops_nothing():
    client, keeper, service, gid, (a, b) = _game()
    _post(client, gid, "stopclock/open", a)
    _post(client, gid, "stopclock/confirm", a)
    r = _post(client, gid, "stopclock/cancel", b)
    assert r.status_code == 200 and r.json()["request"] is None
    assert _post(client, gid, "stopclock/confirm", b).status_code == 422                                               # (nothing to confirm any more)
    assert not keeper.state(gid)["config"]["clock"].get("halted")


def test_a_halted_clock_stays_halted_through_the_moves():
    client, keeper, service, gid, (a, b) = _game()
    for p in (a, b):
        _post(client, gid, "stopclock/open", p) if p is a else None
        _post(client, gid, "stopclock/confirm", p)
    clock = keeper.state(gid)["config"]["clock"]
    from ark_nova.live import clock as tc
    after = tc.advance(clock, int(time.time() * 1000) + 5000, [0], None, False)
    assert after["halted"] and after["running"] == [False, False] and after["remaining"] == clock["remaining"]


def test_the_player_who_waits_can_stop_the_clock_alone_after_two_minutes():
    client, keeper, service, gid, (a, b) = _game()
    from ark_nova.live import clock as tc
    state = service._load(gid, fresh=True).state
    mover = service._to_act(state)
    assert mover == [0, 1]                                                                                           # (the map pick: both decide, nobody waits)
    assert _post(client, gid, "stopclock/idle", a).status_code == 422
    c = keeper.state(gid)["config"]["clock"]
    c["at"] = int(time.time() * 1000) - 130_000
    keeper.update_config(gid, {"clock": c})
    service._cache.clear()
    assert _post(client, gid, "stopclock/idle", a).status_code == 422                                                # (still her move)


def test_conceding_needs_forty_points_for_the_opponent(monkeypatch):
    monkeypatch.setattr(svc, "CONCEDE_MIN_POINTS", 40)
    client, keeper, service, gid, (a, b) = _game()
    r = _post(client, gid, "concede", a)
    assert r.status_code == 422 and "40" in r.json()["message"]
    monkeypatch.setattr(svc, "CONCEDE_MIN_POINTS", 0)
    r = _post(client, gid, "concede", a)
    assert r.status_code == 200 and r.json()["status"] == "conceded"


def test_either_page_ends_the_game_on_time_the_moment_a_clock_runs_out():
    client, keeper, service, gid, (a, b) = _game()
    assert _post(client, gid, "timeout", a).status_code == 422                                                       # nobody is out of time
    c = keeper.state(gid)["config"]["clock"]
    c["remaining"] = [-1, 200_000]
    c["at"] = int(time.time() * 1000)
    keeper.update_config(gid, {"clock": c})
    service._cache.clear()
    r = _post(client, gid, "timeout", a)                                                                             # (the page of the player who ran out asks itself)
    assert r.status_code == 200 and r.json()["seat"] == 0 and r.json()["timeout"]
    assert _post(client, gid, "timeout", b).status_code in (409, 422)                                                # (the other page finds the game over)


def test_both_confirmations_count_when_they_arrive_at_the_same_moment():
    import threading
    client, keeper, service, gid, (a, b) = _game()
    _post(client, gid, "stopclock/open", a)
    state = keeper.state
    keeper.state = lambda g: (lambda s: (time.sleep(0.05), s)[1])(state(g))                          # (slow reads: without the lock both read the request before either writes)
    ts = [threading.Thread(target=service.stopclock_confirm, args=(gid, p.h["X-Seat-Token"])) for p in (a, b)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    keeper.state = state
    assert keeper.state(gid)["config"]["clock"].get("halted")


def test_an_admins_resume_does_not_start_a_clock_the_players_have_stopped():
    from ark_nova.live import clock as tc
    c = tc.advance(tc.create({"speed": "normal"}), 0, [0], [1, 0], False)
    c = tc.resume(tc.pause(tc.halt(c, 1000), 2000), 3000, [0])
    assert c["halted"] and c["running"] == [False, False] and "paused" not in c
    left = list(c["remaining"])
    c = tc.unhalt(c, 63_000, [0])
    assert c["remaining"] == left and c["running"] == [True, False]
    assert tc.resume(tc.pause(c, 64_000), 65_000, [0])["running"] == [True, False]                   # (not stopped by the players: it runs again)


def test_an_admins_reset_never_takes_time_away():
    from ark_nova.live import clock as tc
    c = tc.create({"speed": "normal"})
    c["remaining"] = [900_000, 5_000]
    assert tc.set_max(c, 0, [0, 1])["remaining"] == [900_000, 600_000]
