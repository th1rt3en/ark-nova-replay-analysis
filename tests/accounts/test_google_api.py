"""Continue with Google over HTTP (docs/email_sso_plan.md 3.3), with a fake token endpoint: start -> Google -> callback -> logged in, linked, or asked for a username."""
import base64
import json
import time
import urllib.parse

from fastapi.testclient import TestClient

from ark_nova.accounts.oidc import GoogleClient, Signer
from ark_nova.accounts.seeds import ListSeedIndex
from ark_nova.accounts.service import AccountService
from ark_nova.accounts.store import MemoryStore
from ark_nova.api.main import create_app
from ark_nova.config import Settings

from account_helpers import signup
from test_accounts_service import FastHasher

CLIENT_ID = "cid.apps.googleusercontent.com"


def b64(d: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


class FakeGoogle:
    """Google's token endpoint: answers an ID token for the player of the next sign-in."""

    def __init__(self):
        self.who = {"sub": "g-1", "email": "alice@example.test", "email_verified": True, "name": "Alice A."}
        self.claims = {}
        self.forms = []

    def post(self, url, form):
        self.forms.append(form)
        claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "exp": time.time() + 3600, "nonce": self.nonce, **self.who, **self.claims}
        return {"id_token": "h." + b64(claims) + ".sig", "access_token": "x"}


def app_with():
    fake = FakeGoogle()
    svc = AccountService(MemoryStore(), ListSeedIndex([]), FastHasher())
    c = TestClient(create_app(Settings(), accounts=svc, google=GoogleClient(CLIENT_ID, "secret", post=fake.post)), follow_redirects=False)
    return c, svc, fake


def go_to_google(c, fake, next_page="/profile", mode="login", origin="https://emufriends.pet"):
    r = c.get("/api/auth/google/start", params={"origin": origin, "next": next_page, "mode": mode})
    assert r.status_code == 303, r.text
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["location"]).query))
    assert q["client_id"] == CLIENT_ID and q["redirect_uri"] == origin + "/api/auth/google/callback" and q["code_challenge_method"] == "S256" and q["scope"] == "openid email profile"
    fake.nonce = q["nonce"]
    return q["state"]


def come_back(c, state, code="the-code"):
    return c.get("/api/auth/google/callback", params={"code": code, "state": state})


def test_the_google_button_shows_only_when_configured():
    c, _, _ = app_with()
    assert c.get("/api/auth/config").json()["google"] is True
    plain = TestClient(create_app(Settings(), accounts=AccountService(MemoryStore(), ListSeedIndex([]), FastHasher())))
    assert plain.get("/api/auth/config").json()["google"] is False
    assert plain.get("/api/auth/google/start", params={"origin": "https://emufriends.pet"}).status_code == 404


def test_a_new_player_chooses_a_username_then_is_logged_in():
    c, svc, fake = app_with()
    r = come_back(c, go_to_google(c, fake))
    assert r.status_code == 303 and r.headers["location"].startswith("/account-welcome#next=")
    assert fake.forms[0]["code_verifier"] and fake.forms[0]["redirect_uri"] == "https://emufriends.pet/api/auth/google/callback"
    assert c.get("/api/auth/me").json()["account"] is None
    assert c.get("/api/auth/google/pending").json() == {"email": "alice@example.test", "name": "Alice A.", "next": "/profile"}
    r = c.post("/api/auth/google/finish", json={"username": "Alice"})
    assert r.status_code == 200 and r.json()["next"] == "/profile"
    me = c.get("/api/auth/me").json()["account"]
    assert me["username"] == "Alice"
    acc = svc.store.by_id(me["id"])
    assert acc.email_confirmed_at and acc.password_hash == ""
    assert c.get("/api/auth/google/pending").status_code == 401                               # the pending cookie is gone
    c.post("/api/auth/logout", json={})
    r = come_back(c, go_to_google(c, fake, next_page="/arcade"))
    assert r.headers["location"] == "/arcade" and c.get("/api/auth/me").json()["account"]["username"] == "Alice"


def test_google_logs_into_the_confirmed_account_of_its_email():
    c, svc, fake = app_with()
    signup(c, "Alice")
    c.post("/api/auth/logout", json={})
    come_back(c, go_to_google(c, fake))
    assert c.get("/api/auth/me").json()["account"]["username"] == "Alice"
    assert c.get("/api/auth/account").json()["google"] == {"email": "alice@example.test"}


def test_a_wrong_state_a_wrong_nonce_or_another_audience_is_refused():
    c, _, fake = app_with()
    go_to_google(c, fake)
    assert come_back(c, "not-the-state").headers["location"] == "/account-welcome#error=google_state"
    state = go_to_google(c, fake)
    fake.claims = {"nonce": "another"}
    assert come_back(c, state).headers["location"] == "/account-welcome#error=google_bad_token"
    state = go_to_google(c, fake)
    fake.claims = {"aud": "someone-else"}
    assert come_back(c, state).headers["location"] == "/account-welcome#error=google_bad_token"
    state = go_to_google(c, fake)
    fake.claims = {"email_verified": False}
    assert come_back(c, state).headers["location"] == "/account-welcome#error=google_unverified"
    assert c.get("/api/auth/me").json()["account"] is None
    fresh = TestClient(c.app, follow_redirects=False)                                        # no flow cookie: started in another browser, or too late
    assert come_back(fresh, "x").headers["location"] == "/account-welcome#error=google_expired"


def test_only_known_sites_may_start_and_the_next_page_stays_on_the_site():
    c, _, fake = app_with()
    assert c.get("/api/auth/google/start", params={"origin": "https://evil.example"}).status_code == 400
    for bad in ("https://evil.example", "//evil.example", "/\\evil.example"):
        state = go_to_google(c, fake, next_page=bad)
        signup_needed = come_back(c, state)
        assert signup_needed.headers["location"] == "/account-welcome#next=%2F"


def test_linking_google_from_the_profile():
    c, svc, fake = app_with()
    signup(c, "Bob", email="bob@example.test")
    r = come_back(c, go_to_google(c, fake, next_page="/profile", mode="link"))
    assert r.headers["location"] == "/profile"
    assert c.get("/api/auth/account").json()["google"] == {"email": "alice@example.test"}      # a Google account with another address may be linked
    c.post("/api/auth/logout", json={})
    come_back(c, go_to_google(c, fake))
    assert c.get("/api/auth/me").json()["account"]["username"] == "Bob"


def test_the_signed_cookies_cannot_be_forged_or_reused_after_their_time():
    now = [1000.0]
    s = Signer(b"k" * 32, clock=lambda: now[0])
    v = s.dump("google-new", {"sub": "1"}, 60)
    assert s.load("google-new", v) == {"sub": "1"}
    assert s.load("google-flow", v) is None                                                   # another purpose
    assert s.load("google-new", v[:-1] + ("0" if v[-1] != "0" else "1")) is None
    assert Signer(b"j" * 32).load("google-new", v) is None
    now[0] += 61
    assert s.load("google-new", v) is None
