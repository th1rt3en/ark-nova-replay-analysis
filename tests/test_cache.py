"""Caches for the logs read from GCS and the replays built from them: a finished game never changes, so a refresh must not read or build again."""
from pathlib import Path

from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.storage.index import TableRecord
from ark_nova.storage.logs import ByteLru, CachedLogStore, LogNotFound

LOG_DIR = Path(__file__).resolve().parents[1] / "log_examples"


class CountingStore:
    def __init__(self, files):
        self.files, self.reads = files, 0

    def read(self, gcs_path, table_id):
        self.reads += 1
        if gcs_path not in self.files:
            raise LogNotFound(gcs_path)
        return self.files[gcs_path]


def test_byte_lru_evicts_the_least_recently_used_from_memory():
    c = ByteLru(10)
    c.put("a", b"1234")
    c.put("b", b"5678")
    assert c.get("a") == b"1234"                   # a is now the most recent
    c.put("c", b"abcd")                            # 12 bytes > 10: b goes
    assert c.get("b") is None and c.get("a") == b"1234" and c.get("c") == b"abcd"
    c.put("big", b"x" * 11)                        # larger than the whole cache: not kept
    assert c.get("big") is None


def test_entries_that_do_not_fit_in_memory_spill_to_files(tmp_path):
    c = ByteLru(10, spill=tmp_path, namespace="t")
    c.put("a", b"1234")
    c.put("b", b"5678")
    c.put("c", b"abcd")                            # a leaves memory (in a new cache it is read from its file)
    fresh = ByteLru(10, spill=tmp_path, namespace="t")
    assert fresh.get("a") == b"1234" and fresh.get("b") == b"5678" and fresh.get("c") == b"abcd"
    c.put("huge", b"x" * 50)                       # too big for memory: it still lives in its file
    assert ByteLru(10, spill=tmp_path, namespace="t").get("huge") == b"x" * 50


def test_the_files_are_bounded_and_the_oldest_go_first(tmp_path):
    import os
    c = ByteLru(4, spill=tmp_path, spill_bytes=9, namespace="t")
    for i, key in enumerate("ab"):
        c.put(key, key.upper().encode() * 4)
        os.utime(c._file(key), (1000 + i, 1000 + i))             # (file times a second apart, so "oldest" is certain)
    c.put("c", b"CCCC")                                            # 12 bytes of files > 9: the oldest, a, is removed
    fresh = ByteLru(4, spill=tmp_path, spill_bytes=9, namespace="t")
    assert fresh.get("a") is None
    assert fresh.get("b") == b"BBBB" and fresh.get("c") == b"CCCC"


def test_cached_log_store_reads_each_log_once(tmp_path):
    inner = CountingStore({"x.json": b'{"a": 1}'})
    store = CachedLogStore(inner, 1024, str(tmp_path))
    assert [store.read("x.json", 7) for _ in range(3)] == [b'{"a": 1}'] * 3
    assert inner.reads == 1 and store.hits == 2
    again = CachedLogStore(inner, 1024, str(tmp_path))          # a new process: the file is still there
    assert again.read("x.json", 7) == b'{"a": 1}' and inner.reads == 1


def test_a_log_that_is_not_found_is_not_cached(tmp_path):
    inner = CountingStore({})
    store = CachedLogStore(inner, 1024, str(tmp_path))
    for _ in range(2):
        try:
            store.read("missing.json", 1)
        except LogNotFound:
            pass
    assert inner.reads == 2


class Idx:
    def __init__(self, *records):
        self.records = {r.table_id: r for r in records}

    def find(self, table_id, fallback=True):
        return self.records.get(table_id)


def _sample():
    path = next(p for p in sorted(LOG_DIR.glob("*.json")) if p.stat().st_size < 12_000_000 and p.stem != "573904205")
    return path, int(path.stem)


def test_a_refresh_reads_and_builds_nothing_more(tmp_path):
    path, table_id = _sample()
    logs = CountingStore({"x.json": path.read_bytes()})
    app = create_app(Settings(cache_dir=str(tmp_path)), Idx(TableRecord(table_id, "x.json")), logs)
    c = TestClient(app)
    first = c.get(f"/api/tables/{table_id}/replay")
    assert first.status_code == 200 and logs.reads == 1
    tag = first.headers["etag"]
    second = c.get(f"/api/tables/{table_id}/replay")                         # no tag: served from the server's cache
    assert second.status_code == 200 and second.content == first.content and logs.reads == 1
    third = c.get(f"/api/tables/{table_id}/replay", headers={"If-None-Match": tag})        # the browser's refresh
    assert third.status_code == 304 and not third.content and logs.reads == 1
    assert c.get(f"/api/tables/{table_id}/replay", headers={"If-None-Match": '"other"'}).status_code == 200


def test_the_replay_survives_a_restart_through_the_files(tmp_path):
    path, table_id = _sample()
    logs = CountingStore({"x.json": path.read_bytes()})
    rec = Idx(TableRecord(table_id, "x.json"))
    body = TestClient(create_app(Settings(cache_dir=str(tmp_path)), rec, logs)).get(f"/api/tables/{table_id}/replay").content
    after = TestClient(create_app(Settings(cache_dir=str(tmp_path)), rec, logs)).get(f"/api/tables/{table_id}/replay")
    assert after.content == body and logs.reads == 1


def test_a_failed_build_is_not_cached(tmp_path):
    logs = CountingStore({"x.json": b"{}"})
    c = TestClient(create_app(Settings(cache_dir=str(tmp_path)), Idx(TableRecord(9, "x.json")), logs))
    assert c.get("/api/tables/9/replay").status_code == 500 and c.get("/api/tables/9/replay").status_code == 500
    assert logs.reads == 2


def test_the_raw_log_endpoint_has_a_tag_too(tmp_path):
    logs = CountingStore({"x.json": b'{"k": 1}'})
    c = TestClient(create_app(Settings(cache_dir=str(tmp_path)), Idx(TableRecord(3, "x.json")), logs))
    r = c.get("/api/tables/3/log")
    assert r.status_code == 200 and c.get("/api/tables/3/log", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert logs.reads == 1


def test_the_replay_store_outlives_the_server_and_is_read_before_any_build():
    from ark_nova.storage.replays import MemoryReplayStore
    path, table_id = _sample()
    logs = CountingStore({"x.json": path.read_bytes()})
    rec, store = Idx(TableRecord(table_id, "x.json")), MemoryReplayStore()
    first = TestClient(create_app(Settings(cache_dir="off"), rec, logs, replay_store=store)).get(f"/api/tables/{table_id}/replay")
    assert first.status_code == 200 and logs.reads == 1 and len(store.files) == 2          # (the replay and its states)
    for quick in ("1", None):                                                   # a new server (no memory, no files): the stored replay, whole, even when the page asks for the quick view
        c = TestClient(create_app(Settings(cache_dir="off"), rec, logs, replay_store=store))
        again = c.get(f"/api/tables/{table_id}/replay", headers={"X-Quick": quick} if quick else {})
        assert again.status_code == 200 and again.content == first.content and logs.reads == 1
        assert "partial" not in again.json()


def test_the_replay_is_sent_gzipped_as_kept_or_plain_to_a_client_that_does_not_take_gzip(tmp_path):
    import gzip
    import json
    path, table_id = _sample()
    c = TestClient(create_app(Settings(cache_dir=str(tmp_path)), Idx(TableRecord(table_id, "x.json")), CountingStore({"x.json": path.read_bytes()})))
    zipped = c.get(f"/api/tables/{table_id}/replay", headers={"Accept-Encoding": "gzip"})
    assert zipped.headers["content-encoding"] == "gzip"
    raw = c.get(f"/api/tables/{table_id}/replay", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in raw.headers and json.loads(raw.content) == zipped.json()
    assert gzip.decompress(gzip.compress(raw.content)) == raw.content


def test_cloud_run_keeps_no_cache_files_unless_told(monkeypatch):
    monkeypatch.setenv("K_SERVICE", "ark-nova")
    monkeypatch.delenv("CACHE_DIR", raising=False)
    assert Settings.from_env().cache_dir == "off"                           # (/tmp is memory there: the instance's 1 GiB)
    monkeypatch.setenv("CACHE_DIR", "/data")
    assert Settings.from_env().cache_dir == "/data"


def test_a_fork_starts_from_the_stored_replay_and_states_exactly_as_from_a_build():
    from ark_nova.storage.replays import MemoryReplayStore
    path, table_id = _sample()
    rec, store = Idx(TableRecord(table_id, "x.json")), MemoryReplayStore()
    built = CountingStore({"x.json": path.read_bytes()})
    fresh = TestClient(create_app(Settings(cache_dir="off"), rec, built))         # no store: the fork builds the replay itself
    steps = fresh.get(f"/api/tables/{table_id}/replay").json()["steps"]
    forkable = [i for i, s in enumerate(steps) if s.get("fork")]
    picks = [forkable[len(forkable) // 3], forkable[-2]]
    want = [fresh.post(f"/api/tables/{table_id}/fork", json={"step": i, "seed": 7}).json() for i in picks]
    TestClient(create_app(Settings(cache_dir="off"), rec, CountingStore({"x.json": path.read_bytes()}), replay_store=store)).get(f"/api/tables/{table_id}/replay")
    assert len(store.files) == 2                                                  # (the replay and its states)
    logs = CountingStore({"x.json": path.read_bytes()})
    later = TestClient(create_app(Settings(cache_dir="off"), rec, logs, replay_store=store))       # another server: nothing in memory
    got = [later.post(f"/api/tables/{table_id}/fork", json={"step": i, "seed": 7}).json() for i in picks]
    assert got == want and logs.reads == 0                                        # (no log read, no build)


def test_a_replay_view_leaves_the_fork_ready_on_the_same_server(monkeypatch):
    from ark_nova.api import main
    path, table_id = _sample()
    logs = CountingStore({"x.json": path.read_bytes()})
    c = TestClient(create_app(Settings(cache_dir="off"), Idx(TableRecord(table_id, "x.json")), logs))
    steps = c.get(f"/api/tables/{table_id}/replay").json()["steps"]
    step = next(i for i, s in enumerate(steps) if s.get("fork"))
    calls = []
    monkeypatch.setattr(main, "build_replay_view", lambda *a, **k: calls.append(1))
    assert c.post(f"/api/tables/{table_id}/fork", json={"step": step}).status_code == 200 and not calls and logs.reads == 1


def test_only_the_replay_of_a_finished_game_may_be_kept_by_the_edge():
    from ark_nova.api.main import _finished
    path, table_id = _sample()
    c = TestClient(create_app(Settings(cache_dir="off"), Idx(TableRecord(table_id, "x.json")), CountingStore({"x.json": path.read_bytes()})))
    r = c.get(f"/api/tables/{table_id}/replay")
    assert r.status_code == 200 and "s-maxage" not in r.headers["cache-control"] and "public" not in r.headers["cache-control"]      # (no Elo after the game: the row may still change)
    done = TableRecord(1, "x", player_maps={"7": "1", "8": "2"}, elos_after={"7": 300, "8": 290})
    assert _finished(done)
    assert not _finished(TableRecord(1, "x", player_maps={"7": "1", "8": "2"}, elos_after={"7": 300}))
    assert not _finished(TableRecord(1, "x"))
