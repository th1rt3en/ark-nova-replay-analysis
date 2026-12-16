"""Account roles (docs/casting_plan.md, section 3): the store (memory and SQLite alike), the rules of `RoleService`, the admin routes, /me, the notices to the admins and
`scripts/grant_role.py` on a SQLite file."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ark_nova.accounts.roles import RoleService
from ark_nova.accounts.service import AccountError, AccountService
from ark_nova.accounts.store import MemoryStore, SqliteStore
from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.live.lobbies import LobbyError, MemoryLobbies

from test_accounts_service import FastHasher, GOOD
from account_helpers import make_account, signup

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(params=["memory", "sqlite"])
def store(request):
    return MemoryStore() if request.param == "memory" else SqliteStore()


def accounts(store, *names):
    svc = AccountService(store, None, FastHasher())
    return svc, [make_account(svc, n)[0] for n in names]


def test_the_store_grants_revokes_and_keeps_the_last_admin(store):
    _, (a, b) = accounts(store, "Alice", "Bobby")
    assert store.roles_of(a.id) == [] and store.role_holders() == []
    assert store.grant_role(a.id, "admin", "script", "2026-12-12T10:00:00") is True
    assert store.grant_role(a.id, "admin", "script", "2026-12-12T10:01:00") is False                # (held: nothing changes)
    assert store.grant_role(a.id, "caster", a.id, "2026-12-12T10:02:00") is True
    assert store.roles_of(a.id) == ["admin", "caster"]
    assert store.revoke_role(a.id, "admin", a.id, "2026-12-12T10:03:00") == "last_admin"
    assert store.revoke_role(b.id, "admin", a.id, "2026-12-12T10:03:00") == "absent"
    store.grant_role(b.id, "admin", a.id, "2026-12-12T10:04:00")
    assert store.revoke_role(a.id, "admin", b.id, "2026-12-12T10:05:00") == "revoked"
    assert store.roles_of(a.id) == ["caster"]
    assert store.revoke_role(b.id, "admin", b.id, "2026-12-12T10:06:00") == "last_admin"             # (b is the only admin now)
    assert store.grant_role(a.id, "admin", b.id, "2026-12-12T10:07:00") is True                     # (a revoked role can be given again)
    holders = store.role_holders()
    assert [(h["account_id"], h["role"]) for h in holders] == [(b.id, "admin"), (a.id, "admin"), (a.id, "caster")]          # (by role, then grant time)
    assert holders[1]["granted_by"] == b.id


def test_the_store_keeps_the_audit_log_newest_first(store):
    store.add_audit("2026-12-12T10:00:00", "script", "grant", "P1", '{"role":"admin"}')
    store.add_audit("2026-12-12T10:01:00", "P1", "grant", "P2", '{"role":"caster"}')
    rows = store.audit_log(10)
    assert [r["target_id"] for r in rows] == ["P2", "P1"] and rows[0]["actor_id"] == "P1" and json.loads(rows[0]["detail"]) == {"role": "caster"}
    assert len(store.audit_log(1)) == 1


def test_only_an_admin_grants_and_every_admin_is_told():
    store = MemoryStore()
    svc, (alice, bob, carol) = accounts(store, "Alice", "Bobby", "Carol")
    told = []
    roles = RoleService(store, notify=lambda acc, n: told.append((acc, n)))
    with pytest.raises(AccountError) as e:
        roles.grant(bob, "Carol", "caster")
    assert e.value.status == 403 and e.value.code == "forbidden"
    with pytest.raises(AccountError) as e:
        roles.grant(None, "Carol", "caster")
    assert e.value.status == 401
    store.grant_role(alice.id, "admin", "script", "2026-12-12T10:00:00")
    store.grant_role(bob.id, "admin", "script", "2026-12-12T10:00:00")
    assert roles.grant(alice, "carol", "caster") == {"status": "granted", "account_id": carol.id, "role": "caster"}          # (by username, any case)
    assert roles.grant(alice, carol.id, "caster")["status"] == "held"
    assert sorted(a for a, _ in told) == sorted([alice.id, bob.id])                      # both admins hear of it, once
    assert told[0][1] == {"type": "role_grant", "role": "caster", "account": "Carol", "by": "Alice", "message": "Alice granted the caster role to Carol."}
    with pytest.raises(AccountError) as e:
        roles.grant(alice, "Carol", "owner")
    assert e.value.code == "bad_role"
    with pytest.raises(AccountError) as e:
        roles.grant(alice, "Nobody", "caster")
    assert e.value.status == 404
    assert roles.has(carol, "caster") and not roles.has(carol, "admin")


def test_revoking_and_the_last_admin():
    store = MemoryStore()
    _, (alice, bob) = accounts(store, "Alice", "Bobby")
    roles = RoleService(store)
    store.grant_role(alice.id, "admin", "script", "2026-12-12T10:00:00")
    with pytest.raises(AccountError) as e:
        roles.revoke(alice, "Alice", "admin")
    assert e.value.code == "last_admin"
    roles.grant(alice, "Bobby", "admin")
    assert roles.revoke(alice, "Alice", "admin")["status"] == "revoked"
    with pytest.raises(AccountError):                                                    # (Alice is no admin any more)
        roles.grant(alice, "Alice", "admin")
    assert [r["action"] for r in roles.audit(bob)] == ["revoke", "grant"]


def test_a_deleted_account_holds_no_role():
    store = MemoryStore()
    svc, (alice, bob) = accounts(store, "Alice", "Bobby")
    roles = RoleService(store)
    store.grant_role(alice.id, "admin", "script", "2026-12-12T10:00:00")
    roles.grant(alice, "Bobby", "caster")
    svc.delete(bob, GOOD)
    assert roles.roles_of(store.by_id(bob.id)) == []
    with pytest.raises(AccountError) as e:
        roles.grant(alice, bob.id, "admin")
    assert e.value.status == 404


# ---- the routes
def client():
    svc = AccountService(MemoryStore(), None, FastHasher())
    return TestClient(create_app(Settings(), accounts=svc)), svc


def login(c, name):
    assert signup(c, name, GOOD).status_code == 200


def test_the_routes_need_an_admin_and_say_nothing_more():
    c, svc = client()
    assert c.get("/api/admin/roles").status_code == 401
    login(c, "Alice")
    for r in (c.get("/api/admin/roles"), c.get("/api/admin/audit"), c.post("/api/admin/roles", json={"account": "Alice", "role": "admin", "action": "grant"}),
              c.post("/api/admin/roles", json={"action": "something"})):
        assert r.status_code == 403 and r.json()["status"] == "forbidden"
    assert c.get("/api/auth/me").json()["account"]["roles"] == []


def test_an_admin_grants_and_revokes_through_the_routes():
    c, svc = client()
    login(c, "Alice")
    alice = svc.store.by_username("alice")
    svc.store.grant_role(alice.id, "admin", "script", "2026-12-12T10:00:00")             # (what scripts/grant_role.py does)
    assert c.get("/api/auth/me").json()["account"]["roles"] == ["admin"]
    make_account(svc, "Bobby")
    r = c.post("/api/admin/roles", json={"account": "Bobby", "role": "caster", "action": "grant"})
    assert r.status_code == 200 and r.json()["status"] == "granted" and r.headers["cache-control"] == "no-store"
    holders = c.get("/api/admin/roles").json()["holders"]
    assert [(h["username"], h["role"], h["granted_by_name"]) for h in holders] == [("Alice", "admin", "script"), ("Bobby", "caster", "Alice")]
    assert c.post("/api/admin/roles", json={"account": "Alice", "role": "admin", "action": "revoke"}).status_code == 409
    assert c.post("/api/admin/roles", json={"account": "Bobby", "role": "caster", "action": "revoke"}).json()["status"] == "revoked"
    rows = c.get("/api/admin/audit").json()["rows"]
    assert [(r["action"], r["actor"], r["detail"]["username"]) for r in rows] == [("revoke", "Alice", "Bobby"), ("grant", "Alice", "Bobby")]
    bad = c.post("/api/admin/roles", json={"account": "Bobby", "role": "caster", "action": "grant"}, headers={"Origin": "https://evil.example"})
    assert bad.status_code == 403 and bad.json()["status"] == "bad_origin"


def test_the_account_picker_finds_confirmed_accounts_as_you_type(store):
    svc, (alice, ali, bob) = accounts(store, "Alice", "Ali Baba", "Bob Alison")
    svc.register("Alina", GOOD, None, "", email="alina@example.com")                      # (never confirmed: cannot log in, not offered)
    gone = make_account(svc, "Alistair")[0]
    svc.delete(gone, GOOD)
    assert [a.username for a in store.search_accounts("ali", 10)] == ["Ali Baba", "Alice", "Bob Alison"]       # (starts with it, by name; then holds it)
    assert [a.username for a in store.search_accounts("alice", 10)] == ["Alice"]
    assert [a.username for a in store.search_accounts("ali", 2)] == ["Ali Baba", "Alice"]
    assert [a.username for a in store.search_accounts(bob.id.lower(), 10)] == ["Bob Alison"]                 # (an id finds its account)
    assert store.search_accounts("zzz", 10) == [] and store.search_accounts("", 10) == []
    roles = RoleService(store)
    with pytest.raises(AccountError):
        roles.search(alice, "ali")                                                         # (admins only)
    store.grant_role(alice.id, "admin", "script", "2026-12-12T10:00:00")
    assert roles.search(alice, "  ALI ") == [{"account_id": ali.id, "username": "Ali Baba", "roles": []}, {"account_id": alice.id, "username": "Alice", "roles": ["admin"]},
                                           {"account_id": bob.id, "username": "Bob Alison", "roles": []}]
    assert roles.search(alice, "%") == [] and roles.search(alice, "") == []                # (no wildcard: % is only a character)


def test_the_account_picker_route():
    c, svc = client()
    assert c.get("/api/admin/accounts?q=a").status_code == 401
    login(c, "Alice")
    assert c.get("/api/admin/accounts?q=a").status_code == 403
    svc.store.grant_role(svc.store.by_username("alice").id, "admin", "script", "2026-12-12T10:00:00")
    make_account(svc, "Bobby")
    r = c.get("/api/admin/accounts?q=bob")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and [a["username"] for a in r.json()["accounts"]] == ["Bobby"]


def test_no_route_grants_a_role_by_the_admin_secret():
    svc = AccountService(MemoryStore(), None, FastHasher())
    c = TestClient(create_app(Settings(internal_secret="s3cret"), accounts=svc))
    make_account(svc, "Alice")
    r = c.post("/api/admin/roles", json={"account": "Alice", "role": "admin", "action": "grant"}, headers={"X-Admin-Secret": "s3cret"})
    assert r.status_code == 401 and svc.store.role_holders() == []


def test_the_roles_routes_are_off_with_the_accounts():
    svc = AccountService(MemoryStore(), None, FastHasher())
    c = TestClient(create_app(Settings(disabled_features="accounts"), accounts=svc))
    assert c.get("/api/admin/roles").json()["status"] == "coming_soon"


# ---- notices: the lobby twin's `tell`
def test_a_told_notice_reaches_the_inbox_once():
    lob = MemoryLobbies()
    lob.call("tell", account_id="P1", notice={"type": "role_grant", "role": "caster"})
    box = lob.call("inbox", account={"id": "P1", "username": "Alice"})["notices"]
    assert [n["type"] for n in box] == ["role_grant"]
    assert lob.call("inbox", account={"id": "P1", "username": "Alice"})["notices"] == []
    with pytest.raises(LobbyError):
        lob.call("tell", account_id="P1", notice={"no": "type"})
    with pytest.raises(LobbyError):
        lob.call("tell", account_id="P1", notice={"type": "x", "text": "y" * 3000})


# ---- the bootstrap script
def test_grant_role_script_on_a_sqlite_file(tmp_path):
    db = tmp_path / "accounts.sqlite"
    store = SqliteStore(str(db))
    make_account(AccountService(store, None, FastHasher()), "Alice")
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "grant_role.py"), "--sqlite", str(db), *a], capture_output=True, text=True)
    out = run("--username", "alice", "--role", "admin")
    assert out.returncode == 0 and "admin granted" in out.stdout, out.stderr
    assert run("--username", "Nobody", "--role", "admin").returncode == 1
    assert "last_admin" in run("--username", "Alice", "--role", "admin", "--revoke").stdout
    fresh = SqliteStore(str(db))
    assert fresh.roles_of(fresh.by_username("alice").id) == ["admin"] and fresh.audit_log()[0]["actor_id"] == "script"


def test_grant_role_script_builds_safe_sql():
    sys.path.insert(0, str(ROOT / "scripts"))
    import grant_role
    sql = grant_role.d1_sql("caster", "username_lower = " + grant_role.literal("o'brien"), "2026-12-12T10:00:00", False)
    assert "'o''brien'" in sql and "changes() > 0" in sql and sql.count(";") == 3
    assert grant_role.SAFE_NAME.match("o'brien") is None                                  # (and a quote never gets that far)
