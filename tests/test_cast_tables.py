"""Casting any table (owner 2026-12-21, docs/casting_plan.md section 9): a caster asks, both seats accept, the caster view opens without a passphrase; a decline waits
10 minutes before a new request; either player ends it; a seat, a tournament game and an account without the caster role are refused."""
import random

from fastapi.testclient import TestClient

from test_cast_unlock import Live
from test_live_service import _join_both, _play, _start


def _table(w):
    gid, players = _start(TestClient(w.app))
    _join_both(players[0].c, gid, players)
    _play(players, 3, random.Random(7))
    assert w.keeper.state(gid)["status"] == "playing"
    return gid, players


def _answer(p, gid, acc, what):
    return p.c.post(f"/api/games/{gid}/casters/{acc}/{what}", headers=p.h, json={})


def test_both_players_accept_then_the_caster_view_opens_and_either_player_ends_it():
    w = Live()
    gid, players = _table(w)
    dave = w.caster("Dave")
    st = dave.get(f"/api/cast/{gid}/status").json()
    assert st["can_unlock"] is False and st["table"]["status"] == "none" and st["table"]["can_request"] is True
    assert dave.post(f"/api/cast/{gid}/open", json={}).status_code == 403                    # (nobody has accepted yet)
    assert dave.post(f"/api/cast/{gid}/request", json={}).json()["status"] == "pending"
    pushed = [m for t, m in w.keeper.notices if t == gid and m.get("type") == "castreq"]
    acc = w.id_of("Dave")
    seen = players[0].c.get(f"/api/games/{gid}/casters", headers=players[0].h).json()["requests"]
    assert [(q["account"], q["name"], q["status"], q["answers"]) for q in seen] == [(acc, "Dave", "pending", [None, None])]
    assert TestClient(w.app).get(f"/api/games/{gid}/casters").status_code in (401, 403)       # (a spectator does not read the requests)
    assert _answer(players[0], gid, acc, "accept").status_code == 200
    assert dave.get(f"/api/cast/{gid}/status").json()["table"]["status"] == "pending"
    assert dave.post(f"/api/cast/{gid}/open", json={}).status_code == 403
    assert _answer(players[1], gid, acc, "accept").json()["requests"][0]["status"] == "accepted"
    st = dave.get(f"/api/cast/{gid}/status").json()["table"]
    assert st["status"] == "accepted" and st["can_open"] is True
    assert dave.post(f"/api/cast/{gid}/unlock", json={"passphrase": "x"}).status_code == 403  # (no passphrase on a table: `open`)
    out = dave.post(f"/api/cast/{gid}/open", json={}).json()
    h = {"X-Cast-Session": out["session"]}
    v = dave.get(f"/api/cast/{gid}/view", headers=h)
    assert v.status_code == 200 and set(v.json()["seats"]) == {"0", "1"}
    assert dave.post(f"/api/cast/{gid}/ticket", json={}, headers=h).status_code == 200
    assert w.alice.post(f"/api/cast/{gid}/open", json={}).status_code == 403                 # (another account, no grant)
    assert _answer(players[1], gid, acc, "end").json()["status"] == "ended"
    assert (gid, acc) in w.keeper.revoked
    assert dave.get(f"/api/cast/{gid}/view", headers=h).status_code == 403
    assert dave.post(f"/api/cast/{gid}/ticket", json={}, headers=h).status_code == 403
    assert dave.get(f"/api/cast/{gid}/status").json()["table"]["can_request"] is True        # (an ended cast may be asked again)
    assert pushed and pushed[0] == {"type": "castreq"}


def test_a_decline_waits_before_a_new_request_and_refusals():
    w = Live()
    gid, players = _table(w)
    dave = w.caster("Dave")
    acc = w.id_of("Dave")
    assert w.alice.post(f"/api/cast/{gid}/request", json={}).status_code == 403              # (no caster role)
    assert TestClient(w.app).post(f"/api/cast/{gid}/request", json={}).status_code == 401
    dave.post(f"/api/cast/{gid}/request", json={})
    assert _answer(players[0], gid, acc, "accept").status_code == 200
    r = _answer(players[1], gid, acc, "decline")
    assert r.status_code == 200 and r.json()["requests"] == []
    assert dave.get(f"/api/cast/{gid}/status").json()["table"]["status"] == "declined"
    assert dave.post(f"/api/cast/{gid}/open", json={}).status_code == 403
    assert dave.post(f"/api/cast/{gid}/request", json={}).status_code == 429
    assert _answer(players[0], gid, "nobody", "accept").status_code in (404, 409)
    assert _answer(players[0], gid, acc, "dance").status_code == 404
    t = Live()                                                                                 # a tournament game: cast with a registration and its passphrase
    mid, tgid, reg = t.started()
    eve = t.caster("Eve")
    assert eve.post(f"/api/cast/{tgid}/request", json={}).status_code == 409
    assert "table" not in eve.get(f"/api/cast/{tgid}/status").json()
