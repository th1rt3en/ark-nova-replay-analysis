"""Built replays kept in Google Cloud Storage, so a table is built once per replay version, not once per server start (docs/cost_and_capacity.md).

A built replay is its JSON gzipped (about 100 KB): `replay_cache/<replay version>/<name>.json.gz`. The replay version is a hash of the code that builds a
replay (`api.main.REPLAY_VERSION`): a change of the rules, the replay builder or the data writes new files, the old ones are never read again and the
bucket's lifecycle rule deletes them. `get` answers None on any trouble (the replay is then built as before); `put` writes in the background and
never fails the request.
"""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

log = logging.getLogger(__name__)
PREFIX = "replay_cache/"


class ReplayStore(Protocol):
    def get(self, name: str) -> bytes | None: ...
    def put(self, name: str, data: bytes) -> None: ...


class MemoryReplayStore:
    """The tests' twin."""
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.gets = 0
        self._lock = threading.Lock()

    def get(self, name: str) -> bytes | None:
        with self._lock:
            self.gets += 1
            return self.files.get(PREFIX + name)

    def put(self, name: str, data: bytes) -> None:
        with self._lock:
            self.files[PREFIX + name] = data


class GcsReplayStore:
    def __init__(self, bucket: str, client=None):
        self.name = bucket
        self._client = client
        self._bucket = None
        self._lock = threading.Lock()
        self._writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="replay-store")
        self._writing: set[str] = set()

    def _b(self):
        with self._lock:
            if self._bucket is None:
                from google.cloud import storage

                from ark_nova.storage import gcs
                self._client = self._client or storage.Client()
                self._bucket = gcs.bucket(self._client, self.name)
            return self._bucket

    def get(self, name: str) -> bytes | None:
        try:
            from google.api_core.exceptions import NotFound
            try:
                return self._b().blob(PREFIX + name).download_as_bytes(raw_download=True)       # (raw: the stored gzip bytes as they are, never unpacked on the way)
            except NotFound:
                return None
        except Exception:                                                   # noqa: BLE001  (storage trouble: the replay is built as before)
            log.warning("replay store: reading %s failed", name, exc_info=True)
            return None

    def put(self, name: str, data: bytes) -> None:
        with self._lock:
            if name in self._writing:
                return
            self._writing.add(name)
        self._writer.submit(self._put, name, data)

    def _put(self, name: str, data: bytes) -> None:
        try:
            from google.api_core.exceptions import PreconditionFailed
            try:
                self._b().blob(PREFIX + name).upload_from_string(data, content_type="application/gzip", if_generation_match=0)     # (written once: a second server's copy is the same)
            except PreconditionFailed:
                pass
        except Exception:                                                   # noqa: BLE001
            log.warning("replay store: writing %s failed", name, exc_info=True)
        finally:
            with self._lock:
                self._writing.discard(name)
