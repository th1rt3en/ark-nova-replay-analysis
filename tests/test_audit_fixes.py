"""Regression tests for the code audit of 17 November 2026 (findings A01-A35): every test fails on the code before the fix."""
import copy
import gzip
import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from ark_nova import data
from ark_nova.accounts.service import AccountService, AttemptLimiter, lookup_name
from ark_nova.accounts.store import MemoryStore
from ark_nova.api import ratelimit
from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.engine import custom_map
from ark_nova.engine.custom_map import CustomMapError
from ark_nova.engine.game import new_game
from ark_nova.engine.state import GameState
from ark_nova.storage.logs import ByteLru
from ark_nova.accounts.seeds import ListSeedIndex
from test_custom_map import editor_export
from test_live_service import Idx, Logs


GOOD = "correct horse battery"
SEEDS = ListSeedIndex([])


class FastHasher:
    def hash(self, password):
        return "h:" + password

    def verify(self, hashed, password):
        return hashed == self.hash(password)

    def needs_rehash(self, hashed):
        return False


class Clock:
    def __init__(self):
        from datetime import datetime, timezone
        self.now = datetime(2026, 10, 10, 12, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


def _client():
    return TestClient(create_app(Settings(cache_dir="off"), Idx(), Logs()))


def _fork_state():
    rec = custom_map.normalize(editor_export(), "My zoo")
    return new_game({"game_mode": "custom-map", "marine_worlds_flag": False, "custom_map": rec}, ["1", "2"], 5).to_dict()


# ---- A01: a state from a client cannot change the maps of the process -----------------------------------------------------------------------------

def test_a_rejected_fork_request_leaves_the_built_in_maps_alone():
    before = copy.deepcopy(data.map_by_id("1"))
    state = _fork_state()
    state["config"]["custom_map"] = {**copy.deepcopy(data.map_by_id("1")), "name": "AUDIT_SENTINEL"}       # (a built-in id with other content)
    r = _client().post("/api/fork/apply", json={"state": state, "action": {"player": 0, "kind": "no_such_move", "args": {}}, "names": ["a", "b"]})
    assert r.status_code == 422
    assert data.map_by_id("1") == before


def test_a_custom_map_whose_id_does_not_match_its_content_is_refused():
    rec = custom_map.normalize(editor_export(), "My zoo")
    other = custom_map.normalize(editor_export(bonuses=[("money", 3)]), "Their zoo")
    with pytest.raises(data.BadCustomMap):
        data.register_map({**other, "id": rec["id"]})                    # (another map under this one's id)
    with pytest.raises(data.BadCustomMap):
        data.register_map({**rec, "id": "2"})                            # (a built-in id)
    data.register_map(rec)
    assert data.map_by_id(rec["id"])["name"] == "My zoo"


def test_the_registry_of_custom_maps_is_bounded():
    rec = custom_map.normalize(editor_export(), "My zoo")
    data.register_map(rec)
    for i in range(data._CUSTOM_MAX + 5):
        data.register_map(custom_map.normalize(editor_export(), f"zoo {i}"))
    assert len(data._CUSTOM) <= data._CUSTOM_MAX
    s = GameState.from_dict(_fork_state())                               # (a map pushed out comes back when a state that carries it is loaded)
    assert data.map_by_id(s.config.custom_map["id"])


# ---- A02 / A05: the body limit counts the bytes that arrive; a gzip body must be whole ------------------------------------------------------------

def test_a_body_without_a_content_length_is_still_limited(monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_UPLOAD_BYTES", 1000)
    app = create_app(Settings(cache_dir="off"), Idx(), Logs())
    for m in app.user_middleware:                                         # (the middleware took the limit when it was added)
        if m.cls is ratelimit.BodyLimitMiddleware:
            m.kwargs["limit"] = 1000
    c = TestClient(app)
    r = c.post("/api/tables/5/verify", content=iter([b"x" * 600, b"x" * 600]))       # (a generator: sent chunked, no Content-Length)
    assert r.status_code == 413


def test_a_cut_off_gzip_body_is_refused():
    body = gzip.compress(b'{"log": {"data": {"logs": []}}}')
    r = _client().post("/api/tables/5/verify", content=body[:-8])
    assert r.status_code == 422


# ---- A03: valid JSON of another shape is a 422, not a 500 ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/api/sandbox/new", "/api/fork/apply", "/api/preview/placements", "/api/sandbox/apply", "/api/sandbox/edit"])
@pytest.mark.parametrize("body", [[], "x", 3, None])
def test_a_body_of_the_wrong_shape_is_a_client_error(path, body):
    r = _client().post(path, json=body)
    assert 400 <= r.status_code < 500, (path, body, r.status_code)


def test_a_state_of_the_wrong_shape_is_a_client_error():
    c = _client()
    assert c.post("/api/fork/apply", json={"state": [], "action": {}, "names": []}).status_code == 422
    state = _fork_state()
    state["players"] = 5
    assert c.post("/api/fork/apply", json={"state": state, "action": {"player": 0, "kind": "pass", "args": {}}, "names": []}).status_code == 422


# ---- A04: a malformed map is a CustomMapError, never a TypeError / AttributeError ----------------------------------------------------------------

@pytest.mark.parametrize("damage", [
    lambda m: m["hexes"][0].update(x=[1]),
    lambda m: m["hexes"][0].update(x=True),
    lambda m: m.update(association=[1, 2]),
    lambda m: m.update(placement_bonuses=7),
    lambda m: m["placement_bonuses"][0].update(y={"a": 1}),
    lambda m: m.update(special_hexes="x"),
    lambda m: m["association"].update(upgrade={"mode": "pairs", "sets": 3}),
])
def test_a_malformed_map_is_refused_with_a_sentence(damage):
    m = editor_export()
    damage(m)
    with pytest.raises(CustomMapError):
        custom_map.normalize(m, "x")


# ---- A07 / A08: the login finds the name as it was registered; the limiter forgets -------------------------------------------------------------

def test_login_and_recovery_clean_the_name_like_the_registration():
    svc = AccountService(MemoryStore(), SEEDS, FastHasher(), Clock())
    reg = svc.register("A  Test", GOOD)
    assert reg.account.username == "A Test"
    assert svc.login("A  Test", GOOD)[0].id == reg.account.id
    assert svc.login("ａ test", GOOD)[0].id == reg.account.id               # (a full-width letter: NFKC)
    assert svc.recover(" a   TEST ", reg.recovery_code, GOOD + "!").account.id == reg.account.id
    assert lookup_name(None) == ""


def test_the_attempt_limiter_forgets_names_without_failures():
    clock = Clock()
    lim = AttemptLimiter(clock)
    for i in range(500):
        lim.check(f"name{i}", "1.2.3.4")                                  # (a check alone leaves nothing behind)
    assert len(lim._hits) == 0
    lim.fail("eve", "1.2.3.4")
    assert len(lim._hits) == 2
    clock.now += timedelta(seconds=lim.window + 1)
    lim.check("eve", "1.2.3.4")
    assert len(lim._hits) == 0


# ---- A09: the cookie slides with the session -------------------------------------------------------------------------------------------------

def test_me_sends_the_cookie_again():
    c = TestClient(create_app(Settings(), accounts=AccountService(MemoryStore(), SEEDS, FastHasher())))
    r = c.post("/api/auth/register", json={"username": "Slider", "password": GOOD})
    assert r.status_code == 200, r.text
    me = c.get("/api/auth/me")
    assert me.json()["account"]["username"] == "Slider" and "ark_session" in me.headers.get("set-cookie", "")


# ---- A16: two writers of one key do not share a temporary file --------------------------------------------------------------------------------

def test_concurrent_writers_of_one_key_leave_one_whole_file(tmp_path):
    lru = ByteLru(0, tmp_path, 10 ** 9, namespace="t")
    values = [bytes([i]) * 200_000 for i in range(8)]
    threads = [threading.Thread(target=lru.put, args=("k", v)) for v in values]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    files = list(tmp_path.glob("t-*.bin"))
    assert len(files) == 1 and files[0].read_bytes() in values
    assert not list(tmp_path.glob("*.tmp"))


def test_the_spill_folder_is_trimmed_without_a_listing_per_write(tmp_path):
    lru = ByteLru(0, tmp_path, 10_000, namespace="t")
    for i in range(30):
        lru.put(i, b"x" * 1000)
    total = sum(f.stat().st_size for f in tmp_path.glob("t-*.bin"))
    assert total <= 10_000 and lru.get(29) == b"x" * 1000


# ---- A35: the draw pile is refilled from the discard pile -------------------------------------------------------------------------------------

def test_an_empty_draw_pile_is_refilled_from_the_discard_pile():
    from ark_nova.engine.cards import ensure_main_deck
    s = GameState.from_dict(new_game({"marine_worlds_flag": False}, ["1", "2"], 3).to_dict())
    s.main_discard = s.main_deck[2:]
    s.main_deck = s.main_deck[:2]
    n = len(s.main_deck) + len(s.main_discard)
    ensure_main_deck(s, 5)
    assert len(s.main_deck) == n and not s.main_discard
