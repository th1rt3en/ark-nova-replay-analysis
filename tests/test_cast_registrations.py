"""Caster registrations (docs/casting_plan.md, section 5): casters register for a tournament match or series, admins approve, at most 4 approved per match."""
from fastapi.testclient import TestClient

from test_matches import Tour

AT = "2026-12-12T10:00:00"


class Cast(Tour):
    def caster(self, name):
        c = self.browser(name)
        self.store.grant_role(self.id_of(name), "caster", "script", AT)
        return c

    def register(self, client, **target):
        r = client.post("/api/casting/register", json=target)
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def decide(self, client, reg, what):
        return client.post(f"/api/casting/registrations/{reg}/{what}", json={})


def test_only_a_caster_who_does_not_play_registers():
    w = Cast()
    mid = w.match(w.tournament())["id"]
    r = w.alice.post("/api/casting/register", json={"match": mid})
    assert r.status_code == 403 and r.json()["status"] == "not_caster"
    w.store.grant_role(w.id_of("Alice"), "caster", "script", AT)                             # (a player with the caster role)
    r = w.alice.post("/api/casting/register", json={"match": mid})
    assert r.status_code == 403 and r.json()["status"] == "plays"
    assert TestClient(w.app).post("/api/casting/register", json={"match": mid}).status_code == 401
    dave = w.caster("Dave")
    reg = w.register(dave, match=mid)
    assert dave.post("/api/casting/register", json={"match": mid}).json()["status"] == "registered"
    assert "cast_request" in w.inbox("Carol")
    row = next(x for x in dave.get("/api/casting/board").json()["rows"] if x["id"] == mid)
    assert row["mine"] == {"id": reg, "status": "pending", "shown_at": None} and row["players"] == ["Alice", "Bobby"] and row["started"] is False
    assert row["time"] is None and w.alice.get("/api/casting/board").json()["rows"] == []      # (without a time it is there for the caster who asked, for nobody else)
    assert w.bob.post(f"/api/matches/{mid}/time", json={"time": "2026-12-19T19:00:00Z"}).status_code == 200
    assert w.alice.get("/api/casting/board").json()["rows"][0]["plays"] is True


def test_an_admin_who_plays_cannot_decide_and_nobody_approves_themselves():
    w = Cast()
    tid = w.tournament()
    erin = w.browser("Erin")
    w.store.grant_role(w.id_of("Erin"), "admin", "script", AT)
    r = w.admin.post(f"/api/tournaments/{tid}/matches", json={"a": "Erin", "b": "Bobby"})
    mid = r.json()["id"]
    reg = w.register(w.caster("Dave"), match=mid)
    for what in ("approve", "reject", "revoke"):
        r = w.decide(erin, reg, what)
        assert r.status_code == 403 and r.json()["status"] == "own_match", what
    assert next(x for x in erin.get("/api/casting/requests").json()["requests"] if x["id"] == reg)["can_decide"] is False
    assert "cast_request" not in w.inbox("Erin")                                              # (the playing admin is not asked)
    w.store.grant_role(w.id_of("Carol"), "caster", "script", AT)                              # Carol: admin and caster
    own = w.register(w.admin, match=mid)
    assert w.decide(w.admin, own, "approve").json()["status"] == "own_registration"
    assert w.decide(w.admin, reg, "approve").json()["status"] == "approved"
    assert "cast_approved" in w.inbox("Dave")
    assert [a["action"] for a in w.admin.get("/api/admin/audit").json()["rows"]][0] == "cast_approve"
    assert w.decide(w.bob, reg, "revoke").status_code == 403                                  # (not an admin)


def test_at_most_four_approved_casters_per_match():
    w = Cast()
    mid = w.match(w.tournament())["id"]
    casters = [w.caster(n) for n in ("Dave", "Fred", "Gina", "Hank", "Ivan")]
    regs = [w.register(c, match=mid) for c in casters]
    for reg in regs[:4]:
        assert w.decide(w.admin, reg, "approve").json()["status"] == "approved"
    r = w.decide(w.admin, regs[4], "approve")
    assert r.status_code == 409 and r.json()["status"] == "full"
    assert casters[1].post(f"/api/casting/registrations/{regs[1]}/withdraw", json={}).json()["status"] == "withdrawn"
    assert w.decide(w.admin, regs[4], "approve").json()["status"] == "approved"
    assert sorted(w.ms.casters_of(w.ms.docs.get("match", mid)[0])) == sorted(w.id_of(n) for n in ("Dave", "Gina", "Hank", "Ivan"))


def test_a_series_registration_counts_in_every_match_of_the_series():
    w = Cast()
    s = w.admin.post(f"/api/tournaments/{w.tournament()}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3"}).json()
    sid, m1 = s["id"], s["match_ids"][0]
    casters = [w.caster(n) for n in ("Dave", "Fred", "Gina", "Hank", "Ivan")]
    regs = [w.register(c, series=sid) for c in casters[:3]] + [w.register(casters[3], match=m1)]
    assert casters[0].post("/api/casting/register", json={"match": m1}).json()["status"] == "registered"     # (already in through the series)
    for reg in regs:
        assert w.decide(w.admin, reg, "approve").json()["status"] == "approved"
    late = w.register(casters[4], series=sid)
    assert w.decide(w.admin, late, "approve").json()["status"] == "full"                       # game 1 has 4 (3 of the series + 1 of the match)
    m2 = w.ms.docs.get("match", s["match_ids"][1])[0]
    assert len(w.ms.casters_of(m2)) == 3                                                       # game 2 only has the series' three
    assert w.decide(w.admin, regs[3], "revoke").json()["status"] == "revoked"
    assert "cast_revoked" in w.inbox("Hank")
    assert w.decide(w.admin, late, "approve").json()["status"] == "approved"


def test_a_player_change_revokes_a_caster_who_now_plays():
    w = Cast()
    mid = w.match(w.tournament())["id"]
    dave = w.caster("Dave")
    reg = w.register(dave, match=mid)
    w.decide(w.admin, reg, "approve")
    w.inbox("Dave")
    r = w.admin.post(f"/api/matches/{mid}/edit", json={"a": "Alice", "b": "Dave"})
    assert r.status_code == 200, r.text
    assert w.ms.docs.get("registration", reg)[0]["status"] == "revoked"
    assert w.ms.casters_of(w.ms.docs.get("match", mid)[0]) == []
    assert "cast_revoked" in w.inbox("Dave")


def test_the_players_see_who_signed_up_and_spectators_do_not():
    w = Cast()
    mid = w.match(w.tournament())["id"]
    d, f, g = w.caster("Dave"), w.caster("Fred"), w.caster("Gina")
    a = w.register(d, match=mid)
    w.register(f, match=mid)
    rej = w.register(g, match=mid)
    w.decide(w.admin, a, "approve")
    w.decide(w.admin, rej, "reject")
    seen = w.alice.get(f"/api/matches/{mid}").json()["casters"]
    assert seen == [{"username": "Dave", "status": "approved", "series": False}, {"username": "Fred", "status": "pending", "series": False}]
    assert w.bob.get(f"/api/matches/{mid}").json()["casters"] == seen
    assert TestClient(w.app).get(f"/api/matches/{mid}").json()["casters"] is None
    assert w.browser("Zed").get(f"/api/matches/{mid}").json()["casters"] is None
    w.alice.post(f"/api/matches/{mid}/time", json={"time": "2026-12-19T20:00:00Z"})
    assert "match_time" in w.inbox("Dave") and "match_time" not in w.inbox("Fred")             # (the approved casters get the match's notices)


def test_both_stores_list_registrations_by_ref_and_status():
    from ark_nova.tournaments.store import MemoryDocs, SqliteDocs
    for docs in (MemoryDocs(), SqliteDocs()):
        assert docs.next_id("registration") == "CR1"
        for i, (ref, status) in enumerate((("TM1", "pending"), ("TM1", "approved"), ("TS1", "pending")), 1):
            docs.put("registration", f"CR{i}", {"id": f"CR{i}", "ref_id": ref, "status": status, "account_a": "P5"}, 0, AT)
        assert len(docs.list("registration", ref_id="TM1")) == 2
        assert [d["id"] for d, _ in docs.list("registration", status="pending")] == ["CR1", "CR3"]
        docs.put("registration", "CR1", {"id": "CR1", "ref_id": "TM1", "status": "withdrawn", "account_a": "P5"}, 1, AT)
        assert [d["id"] for d, _ in docs.list("registration", ref_id="TM1", status="approved")] == ["CR2"]
        assert [d["id"] for d, _ in docs.list("registration", status="pending")] == ["CR3"]
