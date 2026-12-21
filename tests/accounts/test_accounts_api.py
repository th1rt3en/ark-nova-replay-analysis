"""The /api/auth routes: cookie sessions, the origin check, and an account playing a mini game."""
from fastapi.testclient import TestClient

from ark_nova.accounts.seeds import BgaPlayer, ListSeedIndex
from ark_nova.accounts.service import AccountService
from ark_nova.accounts.store import MemoryStore
from ark_nova.api.main import create_app
from ark_nova.config import Settings

from account_helpers import email_of, signup, token_of
from test_accounts_service import FastHasher, GOOD

SEEDS = ListSeedIndex([BgaPlayer("89107474", "Xiao93", 447.53, 1683, 410, "2026-10-08"), BgaPlayer("7", "Twin", 100, None, 1, "2020"), BgaPlayer("8", "Twin", 200, None, 1, "2021")])


def client(**kw):
    svc = AccountService(MemoryStore(), SEEDS, FastHasher())
    return TestClient(create_app(Settings(), accounts=svc, **kw)), svc


def test_the_accounts_are_off_unless_a_store_is_configured():
    c = TestClient(create_app(Settings()))
    assert c.get("/api/auth/me").status_code in (404, 405)


def test_register_then_confirm_sets_the_cookie_and_me_returns_the_account():
    c, svc = client()
    assert c.get("/api/auth/me").json() == {"enabled": True, "account": None}
    r = c.post("/api/auth/register", json={"username": "Xiao93", "password": GOOD, "bga_player_id": "89107474", "email": "x@example.test"})
    assert r.status_code == 200 and "set-cookie" not in r.headers                                # not logged in before the email is confirmed (D4)
    body = r.json()
    assert body["account"]["id"] == "89107474" and body["account"]["rating"] == 448 and body["email_sent"] and "recovery_code" not in body
    assert "email" not in body["account"]                                                       # the public view never has it
    assert c.post("/api/auth/login", json={"username": "xiao93", "password": GOOD}).json()["status"] == "email_unconfirmed"
    r = c.post("/api/auth/email/confirm", json={"token": token_of(svc.mailer.last().link)})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert "ark_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie and "Secure" not in cookie
    assert c.get("/api/auth/me").json()["account"]["username"] == "Xiao93"
    assert "hash" not in r.text


def test_secure_cookie_behind_https():
    c, _ = client()
    r = signup(c, "Alice", headers={"X-Forwarded-Proto": "https"})
    assert "Secure" in r.headers["set-cookie"] and r.json()["account"]["id"] == "P1"


def test_check_the_name_look_up_the_bga_id_then_register():
    c, _ = client()
    chk = c.post("/api/auth/check", json={"username": "twin"}).json()
    assert chk == {"username": "twin", "available": True, "reason": ""}
    p = c.post("/api/auth/bga", json={"bga_player_id": "https://boardgamearena.com/player?id=7"}).json()
    assert p["bga_player_id"] == "7" and p["name"] == "Twin" and p["elo"] == 100 and p["available"]
    assert c.post("/api/auth/bga", json={"bga_player_id": "123"}).json()["status"] == "bga_id_unknown"
    assert c.post("/api/auth/bga", json={"bga_player_id": "nope"}).status_code == 422
    assert signup(c, "Someone Else", bga_player_id="7").json()["account"]["rating"] == 100
    assert c.post("/api/auth/bga", json={"bga_player_id": "7"}).json()["available"] is False
    assert c.post("/api/auth/check", json={"username": "SOMEONE ELSE"}).json()["available"] is False


def test_login_logout_and_errors_are_json():
    c, svc = client()
    signup(c, "Alice")
    c.post("/api/auth/logout", json={})
    assert c.get("/api/auth/me").json()["account"] is None
    bad = c.post("/api/auth/login", json={"username": "alice", "password": "wrong password!"})
    assert bad.status_code == 401 and bad.json()["status"] == "bad_login"
    assert c.post("/api/auth/login", json={"username": "alice", "password": GOOD}).status_code == 200
    assert c.get("/api/auth/me").json()["account"]["id"] == "P1"
    assert c.post("/api/auth/register", content=b"nope").json()["status"] == "bad_json"
    assert c.post("/api/auth/register", json={"username": "x", "password": GOOD, "email": "x@example.test"}).json()["status"] == "bad_username"
    assert c.post("/api/auth/register", json={"username": "Bobby", "password": GOOD}).json()["status"] == "bad_email"


def test_a_post_from_another_site_is_refused():
    c, _ = client()
    body = {"username": "Mallory", "password": GOOD, "email": "m@example.test"}
    r = c.post("/api/auth/register", json=body, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["status"] == "bad_origin"
    ok = c.post("/api/auth/register", json=body, headers={"Origin": "https://emufriends.pet", "Host": "run.app.example"})
    assert ok.status_code == 200                                                          # the site, through its /api proxy
    link = c.app.state.accounts.mailer.last().link
    assert link.startswith("https://emufriends.pet/account-confirm#token=")               # the link goes back to the site the player signed up on
    c.post("/api/auth/email/confirm", json={"token": token_of(link)})
    same = c.post("/api/auth/login", json={"username": "mallory", "password": GOOD}, headers={"Origin": "http://testserver"})
    assert same.status_code == 200


def test_email_links_never_point_to_a_site_named_only_by_the_host_header():
    c, svc = client()
    svc.public_url = "https://emufriends.pet"
    c.post("/api/auth/register", json={"username": "Eve", "password": GOOD, "email": "e@example.test"}, headers={"Host": "evil.example"})
    assert svc.mailer.last().link.startswith("https://emufriends.pet/")


def test_a_forwarded_host_cannot_point_a_reset_link_to_another_site():
    c, svc = client()
    svc.public_url = "https://emufriends.pet"
    signup(c, "Alice")
    evil = {"Origin": "https://evil.example", "X-Forwarded-Host": "evil.example", "X-Forwarded-Proto": "https"}
    r = TestClient(c.app).post("/api/auth/forgot", json={"username": "alice"}, headers=evil)
    assert r.status_code == 403                                                            # not the site: refused before any email
    r = TestClient(c.app).post("/api/auth/forgot", json={"username": "alice"}, headers={"X-Forwarded-Host": "evil.example", "X-Forwarded-Proto": "https"})
    assert r.status_code == 200                                                            # no Origin (not a browser): the email goes out...
    assert svc.mailer.last("alice@example.test").link.startswith("https://emufriends.pet/account-reset#token=")   # ...with a link to the site


def test_forgot_and_reset_over_http():
    c, svc = client()
    signup(c, "Alice")
    other = TestClient(c.app)
    assert other.post("/api/auth/forgot", json={"username": "alice@example.test"}).json() == {"status": "ok"}
    assert other.post("/api/auth/forgot", json={"username": "nobody"}).json() == {"status": "ok"}           # the same answer
    r = other.post("/api/auth/reset", json={"token": token_of(svc.mailer.last("alice@example.test").link), "password": "a brand new password"})
    assert r.status_code == 200 and "ark_session=" in r.headers["set-cookie"]
    assert c.get("/api/auth/me").json()["account"] is None                                 # the other device was logged out
    assert other.post("/api/auth/login", json={"username": "alice", "password": "a brand new password"}).status_code == 200
    assert c.post("/api/auth/recover", json={}).status_code in (404, 405)                   # the recovery code is gone (D8)


def test_the_account_settings_over_http():
    c, svc = client()
    assert c.get("/api/auth/account").status_code == 401
    signup(c, "Alice")
    s = c.get("/api/auth/account").json()
    assert s["email"] == "alice@example.test" and s["has_password"] and s["google"] is None and s["google_available"] is False
    assert c.post("/api/auth/password", json={"current": "nope nope nope", "password": "another long password"}).status_code == 401
    r = c.post("/api/auth/password", json={"current": GOOD, "password": "another long password"})
    assert r.status_code == 200 and c.get("/api/auth/me").json()["account"]["username"] == "Alice"         # still logged in here
    assert c.post("/api/auth/email", json={"password": "another long password", "email": "new@example.test"}).json() == {"status": "ok"}
    c.post("/api/auth/email/confirm", json={"token": token_of(svc.mailer.last("new@example.test").link)})
    assert c.get("/api/auth/account").json()["email"] == "new@example.test"
    assert c.post("/api/auth/google/unlink", json={}).status_code == 200


def test_an_unknown_api_path_is_a_404_answer_never_a_redirect(monkeypatch):
    monkeypatch.setenv("PAGES_URL", "https://site.example")
    c = TestClient(create_app(Settings()), follow_redirects=False)
    assert c.get("/api/does/not/exist").status_code == 404
    assert c.get("/observation-tower").status_code == 307
