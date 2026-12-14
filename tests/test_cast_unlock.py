"""Passphrases and unlocking the caster view (docs/casting_plan.md, section 6): shown once, made at Show, every check before the passphrase answers one plain 403,
lockout after 5 wrong passphrases, cast tickets with their own purpose prefix."""
from fastapi.testclient import TestClient

from ark_nova.live.lobbies import make_ticket
from ark_nova.tournaments import cast as castmod
from test_cast_registrations import AT, Cast
from test_matches import _short_rated_games  # noqa: F401


class Live(Cast):
    def started(self, series=False):
        """A started tournament game with Dave as its approved caster: (match id, game id, Dave's client, his registration)."""
        tid = self.tournament()
        if series:
            s = self.admin.post(f"/api/tournaments/{tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3"}).json()
            mid, target = s["match_ids"][0], {"series": s["id"]}
        else:
            mid = self.match(tid)["id"]
            target = {"match": mid}
        self.dave = self.caster("Dave")
        reg = self.register(self.dave, **target)
        assert self.decide(self.admin, reg, "approve").json()["status"] == "approved"
        gid = self.both_ready(mid)["game_id"]
        assert gid
        return mid, gid, reg

    def show(self, client, reg):
        return client.post(f"/api/casting/registrations/{reg}/passphrase", json={})

    def unlock(self, client, gid, phrase):
        return client.post(f"/api/cast/{gid}/unlock", json={"passphrase": phrase})


def test_the_passphrase_is_made_at_show_and_shown_once():
    w = Live()
    tid = w.tournament()
    mid = w.match(tid)["id"]
    dave = w.caster("Dave")
    reg = w.register(dave, match=mid)
    w.decide(w.admin, reg, "approve")
    assert w.show(dave, reg).json()["status"] == "not_started"
    assert w.ms.docs.get("registration", reg)[0]["pass_hash"] is None                         # (nothing is stored before Show)
    gid = w.both_ready(mid)["game_id"]
    r = w.show(dave, reg)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    phrase = r.json()["passphrase"]
    parts = phrase.split("-")
    assert len(parts) == castmod.PASS_WORDS and all(p in castmod.words() for p in parts)
    assert phrase not in str(w.ms.docs.get("registration", reg)[0])                           # only the hash is kept
    again = w.show(dave, reg)
    assert again.status_code == 409 and again.json()["status"] == "shown" and "passphrase" not in again.json()
    assert w.show(w.alice, reg).status_code == 403                                             # (not hers)
    new = dave.post(f"/api/casting/registrations/{reg}/passphrase/regenerate", json={}).json()["passphrase"]
    assert new != phrase
    assert w.unlock(dave, gid, phrase).json()["status"] == "wrong_passphrase"                  # the old one stops working
    ok = w.unlock(dave, gid, new.upper().replace("-", "  "))                                   # (any case, spaces or hyphens)
    assert ok.status_code == 200, ok.text
    assert set(ok.json()) == {"session", "ticket", "expires", "match"}


def test_every_check_before_the_passphrase_answers_the_same_403():
    w = Live()
    mid, gid, reg = w.started()
    phrase = w.show(w.dave, reg).json()["passphrase"]
    plain = {"status": "forbidden", "message": "You may not do that."}
    # a player who somehow holds an approved registration and the right passphrase (an admin's mistake): refused before the passphrase is compared
    w.store.grant_role(w.id_of("Alice"), "caster", "script", AT)
    doc, ver = w.ms.docs.get("registration", reg)
    w.ms.docs.put("registration", "CR99", {**doc, "id": "CR99", "account_a": w.id_of("Alice")}, 0, AT)
    for client in (w.alice, w.bob, TestClient(w.app), w.browser("Zed")):
        r = w.unlock(client, gid, phrase)
        assert r.status_code == 403 and r.json() == plain
    assert w.unlock(w.dave, "E999", phrase).json() == plain                                    # (no such game)
    reasons = [r["reason"] for r in w.app.state.cast.store.audit_list(gid)]
    assert "seated" in reasons and "role" in reasons and "login" in reasons
    assert w.client_status(w.alice, gid) == {"can_unlock": False, "passphrase_shown": False}
    assert w.client_status(w.dave, gid)["can_unlock"] is True
    w.store.revoke_role(w.id_of("Dave"), "caster", "script", AT)                               # the role taken away
    assert w.unlock(w.dave, gid, phrase).json() == plain
    w.store.grant_role(w.id_of("Dave"), "caster", "script", AT)
    assert w.unlock(w.dave, gid, phrase).status_code == 200
    w.decide(w.admin, reg, "revoke")                                                           # the registration revoked
    assert w.unlock(w.dave, gid, phrase).json() == plain


def test_five_wrong_passphrases_lock_until_an_admin_clears_it():
    w = Live()
    mid, gid, reg = w.started()
    phrase = w.show(w.dave, reg).json()["passphrase"]
    for left in (4, 3, 2, 1):
        r = w.unlock(w.dave, gid, "maple orbit")
        assert r.status_code == 403 and r.json()["status"] == "wrong_passphrase" and f"{left} tries" in r.json()["message"]
    assert w.unlock(w.dave, gid, "maple orbit").status_code == 423
    assert w.unlock(w.dave, gid, phrase).status_code == 423                                    # locked: even the right one
    w.now[0] += 1                                                                              # (a second later)
    w.store.grant_role(w.id_of("Alice"), "admin", "script", AT)
    assert w.alice.post("/api/casting/locks/clear", json={"account": "Dave", "game": gid}).json()["status"] == "own_match"
    assert w.admin.post("/api/casting/locks/clear", json={"account": "Dave", "game": gid}).json()["status"] == "cleared"
    assert w.unlock(w.dave, gid, "wrong again").json()["status"] == "wrong_passphrase"        # (the count starts again after the clearing)
    assert w.unlock(w.dave, gid, phrase).status_code == 200
    rows = w.admin.get(f"/api/casting/attempts?game={gid}").json()["rows"]
    assert [r["outcome"] for r in rows][:3] == ["ok", "fail", "cleared"] and rows[0]["username"] == "Dave"
    assert w.bob.get("/api/casting/attempts").status_code == 403


def test_tickets_are_refreshed_only_while_the_registration_holds_and_a_lobby_ticket_is_no_cast_ticket():
    w = Live()
    mid, gid, reg = w.started(series=True)
    phrase = w.show(w.dave, reg).json()["passphrase"]
    out = w.unlock(w.dave, gid, phrase).json()
    cast = w.app.state.cast
    assert castmod.check_cast_ticket(cast.secret, out["ticket"], w.ms.clock()) == {"a": w.id_of("Dave"), "n": "Dave", "g": gid, "e": out["expires"]}
    lobby = make_ticket(cast.secret, w.store.by_id(w.id_of("Dave")))
    assert castmod.check_cast_ticket(cast.secret, lobby, w.ms.clock()) is None
    assert castmod.check_cast_ticket(cast.secret, out["ticket"], out["expires"] + 1) is None    # (expired)
    h = {"X-Cast-Session": out["session"]}
    assert w.dave.post(f"/api/cast/{gid}/ticket", json={}, headers=h).status_code == 200
    assert w.dave.post(f"/api/cast/{gid}/ticket", json={}, headers={"X-Cast-Session": "guess"}).status_code == 403
    assert w.bob.post(f"/api/cast/{gid}/ticket", json={}, headers=h).status_code == 403          # (the session is Dave's)
    w.decide(w.admin, reg, "revoke")
    assert w.dave.post(f"/api/cast/{gid}/ticket", json={}, headers=h).status_code == 403


def _status(self, client, gid):
    return client.get(f"/api/cast/{gid}/status").json()


Live.client_status = _status


def test_both_cast_stores_count_and_lock_alike():
    from ark_nova.tournaments.caststore import MemoryCastStore, SqliteCastStore
    for s in (MemoryCastStore(), SqliteCastStore()):
        s.add_audit("2026-12-12T10:00:00+00:00", "P1", "E1", "h1", "fail", "passphrase")
        s.add_audit("2026-12-12T10:05:00+00:00", "P1", "E1", "h1", "fail", "passphrase")
        s.add_audit("2026-12-12T10:06:00+00:00", "P2", "E1", "h2", "fail", "role")
        assert s.count("2026-12-12T10:01:00+00:00", "fail", account_id="P1", game_id="E1") == 1
        assert s.count("2026-12-12T09:00:00+00:00", "fail", game_id="E1") == 3
        assert s.count("2026-12-12T09:00:00+00:00", "fail", addr_hash="h2") == 1
        assert s.lock_state("P1", "E1") is None
        s.add_audit("2026-12-12T10:07:00+00:00", "P1", "E1", "h1", "locked")
        s.add_audit("2026-12-12T10:08:00+00:00", "P1", "E1", "", "cleared", "P9")
        assert s.lock_state("P1", "E1") == {"outcome": "cleared", "at": "2026-12-12T10:08:00+00:00"}
        assert [r["outcome"] for r in s.audit_list("E1", 2)] == ["cleared", "locked"]
        s.add_session("th", "P1", "E1", "CR1", "t")
        assert s.get_session("th")["registration_id"] == "CR1" and s.get_session("nope") is None


def test_the_casters_view_is_made_from_the_seat_views_and_only_a_cast_session_reads_it():
    import random
    from test_live_service import _play
    w = Live()
    mid, gid, reg = w.started()
    _play(w.players_of(gid), 6, random.Random(2))
    assert not any(role == "caster" for t, role, _ in w.keeper.pushed if t == gid)              # (nothing more is stored for a game being cast)
    made = w.service.cast_view(gid)
    assert set(made["seats"]) == {"0", "1"} and all("decision" not in s and "view" in s for s in made["seats"].values())
    assert made["seats"]["0"]["view"] == w.keeper.view(gid, "0")["view"] and made["version"] == w.keeper.view(gid, "0")["version"]
    phrase = w.show(w.dave, reg).json()["passphrase"]
    out = w.unlock(w.dave, gid, phrase).json()
    h = {"X-Cast-Session": out["session"]}
    v = w.dave.get(f"/api/cast/{gid}/view", headers=h)
    assert v.status_code == 200 and v.json()["seats"]["1"]["view"] == w.keeper.view(gid, "1")["view"]
    log = w.dave.get(f"/api/cast/{gid}/log", headers=h).json()["log"]
    assert log and set(log[-1]["seats"]) == {"0", "1"} and log[-1]["label"]
    _play(w.players_of(gid), 5, random.Random(4))                                              # the casters' log is kept: a later call reads only the new steps
    calls = []
    real = w.keeper.record
    w.keeper.record = lambda t, since=None: calls.append(since) or real(t, since)
    later = w.dave.get(f"/api/cast/{gid}/log", headers=h).json()["log"]
    w.keeper.record = real
    w.service._cast_logs.clear()
    assert calls == [log[-1]["version"]] and later == w.service.cast_log(gid)["log"] and len(later) > len(log)
    for client, headers in ((w.dave, {}), (w.alice, h), (TestClient(w.app), h)):
        assert client.get(f"/api/cast/{gid}/view", headers=headers).status_code == 403
        assert client.get(f"/api/cast/{gid}/log", headers=headers).status_code == 403
    w.decide(w.admin, reg, "revoke")                                                           # the object is told to close Dave's caster sockets
    assert (gid, w.id_of("Dave")) in w.keeper.revoked
    assert w.dave.get(f"/api/cast/{gid}/view", headers=h).status_code == 403


def test_taking_the_caster_role_closes_the_sockets_and_a_friendly_game_has_no_casters_view():
    w = Live()
    mid, gid, reg = w.started()
    r = w.admin.post("/api/admin/roles", json={"account": "Dave", "role": "caster", "action": "revoke"})
    assert r.status_code == 200, r.text
    assert (gid, w.id_of("Dave")) in w.keeper.revoked
    friendly = w.service.create()["game_id"]
    assert "caster" not in w.keeper.tables[friendly].views


def test_no_secret_no_ticket():
    assert castmod.make_cast_ticket(None, "P1", "Dave", "E1", 1000.0) == (None, 1000 + castmod.TICKET_SECONDS)       # (no socket server: the page polls)
