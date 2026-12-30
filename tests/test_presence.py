"""Who is on the site: the pages beat to the Worker, Cloud Run only reads the count (`/api/admin/online`, admins only). The Worker's side is tested in cloudflare/test/presence.test.ts."""
import pytest
from fastapi.testclient import TestClient

from ark_nova.accounts.service import AccountService
from ark_nova.accounts.store import MemoryStore
from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.live.keeper import LiveError

from account_helpers import signup


class Idx:
    def find(self, table_id, fallback=True):
        return None


class Logs:
    def read(self, gcs_path, table_id):
        raise AssertionError("no log is read here")


class Stub:
    def __init__(self):
        self.asked = []

    def online(self, hours=48):
        self.asked.append(hours)
        if hours == 24 * 14:                              # (the cap: only a request for the longest history reaches the "down" Worker)
            raise LiveError("down", 502)
        return {"online": 4, "by_page": {"replay": 3, "play": 1}, "peak_24h": 9, "hourly_peaks": [], "window_s": 180}


ROUTES = ("/api/admin/online", "/api/admin/stats", "/api/admin/games")


def make_app():
    return create_app(Settings(cache_dir="off", internal_secret="s3cret"), Idx(), Logs(), accounts=AccountService(MemoryStore(), None))


def logged_in(app, name="Alice", role=None):
    """A browser logged in as a new account, with `role`."""
    c = TestClient(app)
    signup(c, name)
    if role:
        store = app.state.accounts.store
        store.grant_role(store.by_username(name.lower()).id, role, "script", "2026-12-12T10:00:00")
    return c


@pytest.fixture()
def client():
    app = make_app()
    app.state.presence = Stub()
    return logged_in(app, role="admin")


def test_the_pages_get_no_worker_without_a_keeper(client):
    assert client.get("/api/presence/config").json() == {"base": ""}              # (the dev server and the tests have no Worker: the pages send no heartbeat)


@pytest.mark.parametrize("path", ROUTES)
def test_the_statistics_are_for_admin_accounts_only(path):
    app = make_app()
    app.state.presence = StatsStub()
    secret = {"X-Admin-Secret": "s3cret"}                                          # (the secret opened them until 30 December 2026)
    assert TestClient(app).get(path).status_code == 401 and TestClient(app).get(path, headers=secret).status_code == 401
    for name, role in (("Plain", None), ("Caster", "caster")):
        c = logged_in(app, name, role)
        r = c.get(path, headers=secret)
        assert r.status_code == 403 and set(r.json()) <= {"status", "message"}
    assert app.state.presence.asked == []
    admin = logged_in(app, "Boss", "admin")
    logged_in(app, "Second", "admin")
    assert admin.get(path).status_code == 200
    store = app.state.accounts.store
    store.revoke_role(store.by_username("boss").id, "admin", "script", "2026-12-12T11:00:00")
    assert admin.get(path).status_code == 403                                      # (at once, with the same login)


def test_the_count_for_an_admin(client):
    r = client.get("/api/admin/online?hours=72")
    assert r.status_code == 200 and r.json()["online"] == 4 and r.headers["cache-control"] == "no-store"
    assert client.app.state.presence.asked == [72]


def test_the_hours_are_capped_and_a_down_worker_is_a_502(client):
    r = client.get("/api/admin/online?hours=100000")
    assert client.app.state.presence.asked == [24 * 14]
    assert r.status_code == 502 and r.json()["status"] == "presence_unavailable"


def test_without_accounts_nobody_gets_in():
    app = create_app(Settings(cache_dir="off", internal_secret="s3cret"), Idx(), Logs())
    for path in ROUTES:
        assert TestClient(app).get(path, headers={"X-Admin-Secret": "s3cret"}).status_code == 403


class StatsStub(Stub):
    def stats(self, days=30, tz=0):
        self.asked.append(("stats", days, tz))
        if days == 3650:
            raise LiveError("down", 502)
        return {"days": days, "tz_min": tz, "range": {"views": 5, "tables": 3, "viewers": 2}, "per_day": [], "top_players": [{"name": "Ann", "views": 5, "tables": 3}]}


def test_the_replay_statistics_cap_the_range():
    app = make_app()
    app.state.presence = StatsStub()
    c = logged_in(app, role="admin")
    r = c.get("/api/admin/stats?days=7&tz=540")
    assert r.status_code == 200 and r.json()["top_players"][0]["name"] == "Ann" and r.headers["cache-control"] == "no-store"
    r = c.get("/api/admin/stats?days=999999&tz=-99999")        # (the range and the time zone are capped)
    assert r.status_code == 502 and r.json()["status"] == "stats_unavailable"
    assert app.state.presence.asked == [("stats", 7, 540), ("stats", 3650, -900)]


def test_the_twin_without_a_worker_answers_empty_statistics():
    from ark_nova.live.presence import MemoryPresence
    s = MemoryPresence().stats(7, 60)
    assert s["days"] == 7 and s["range"]["views"] == 0 and s["top_players"] == []
