"""Making a confirmed account in a test: sign up with an email, follow the link of the confirmation email (MemoryMailer), and be logged in (docs/email_sso_plan.md, D4)."""
import re

GOOD = "correct horse battery"


def email_of(username: str) -> str:
    return re.sub(r"[^a-z0-9]+", ".", username.lower()).strip(".") + "@example.test"


def token_of(link: str) -> str:
    return link.split("#token=", 1)[1]


def make_account(svc, username, password=GOOD, bga_player_id=None, email=None, user_agent=""):
    """(account, session token) of a new confirmed account, through the service."""
    email = email or email_of(username)
    svc.register(username, password, bga_player_id, user_agent, email=email)
    return svc.confirm_email(token_of(svc.mailer.last(email).link), user_agent)


def signup(client, username, password=GOOD, bga_player_id=None, email=None, headers=None):
    """Signs up over HTTP and opens the confirmation link: the client is logged in. Returns the answer of the confirmation (its `account`)."""
    email = email or email_of(username)
    body = {"username": username, "password": password, "email": email}
    if bga_player_id is not None:
        body["bga_player_id"] = bga_player_id
    r = client.post("/api/auth/register", json=body, headers=headers or {})
    assert r.status_code == 200, r.text
    svc = client.app.state.accounts
    r = client.post("/api/auth/email/confirm", json={"token": token_of(svc.mailer.last(email).link)}, headers=headers or {})
    assert r.status_code == 200, r.text
    return r
