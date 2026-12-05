"""Where the exported forks are kept: one gzipped JSON file per fork, `forks/<table id>/<n>.json.gz`, `n` = 1, 2, 3 ... counted per table.

`save` gives the record the next number of its table and returns it. The numbers never repeat: the Google Cloud Storage store creates a file only if it does not exist yet and
tries the next number when another export took the one it wanted at the same moment.

`take(player, day, limit)` counts the exports of one player on one day (UTC) and says whether one more is allowed (owner 2026-12-06: a limit per player per day). The count is a
small file next to the forks, `fork_quota/<day>/<hash of the player>`, so it survives a restart of the server; the player (an account id or an address) is stored only as a hash.
"""
import gzip
import hashlib
import json
import re
import threading
from pathlib import Path
from typing import Protocol


class ForkStore(Protocol):
    def save(self, table_id: str, record: dict) -> int: ...
    def load(self, table_id: str, n: int) -> dict | None: ...
    def take(self, player: str, day: str, limit: int) -> bool: ...


def quota_path(player: str, day: str) -> str:
    return f"fork_quota/{day}/{hashlib.sha256(player.encode('utf-8')).hexdigest()[:32]}"


def encode(record: dict) -> bytes:
    return gzip.compress(json.dumps(record, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), mtime=0)


def decode(data: bytes) -> dict:
    return json.loads(gzip.decompress(data))


def path_for(table_id: str, n: int) -> str:
    return f"forks/{table_id}/{n}.json.gz"


class MemoryForkStore:
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def take(self, player: str, day: str, limit: int) -> bool:
        with self._lock:
            key = quota_path(player, day)
            if limit and self.counts.get(key, 0) >= limit:
                return False
            self.counts[key] = self.counts.get(key, 0) + 1
            return True

    def save(self, table_id: str, record: dict) -> int:
        with self._lock:
            n = 1 + max([int(p.rsplit("/", 1)[1].split(".")[0]) for p in self.files if p.startswith(f"forks/{table_id}/")], default=0)
            record["fork_id"] = n
            self.files[path_for(table_id, n)] = encode(record)
            return n

    def load(self, table_id: str, n: int) -> dict | None:
        data = self.files.get(path_for(table_id, n))
        return decode(data) if data is not None else None


class FileForkStore:
    """The development server: the files live in a folder (build/forks)."""
    def __init__(self, root):
        self.root = Path(root)
        self._lock = threading.Lock()

    def take(self, player: str, day: str, limit: int) -> bool:
        p = self.root / quota_path(player, day)
        with self._lock:
            n = int(p.read_text()) if p.is_file() else 0
            if limit and n >= limit:
                return False
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(n + 1))
            return True

    def save(self, table_id: str, record: dict) -> int:
        folder = self.root / table_id
        folder.mkdir(parents=True, exist_ok=True)
        with self._lock:
            n = 1 + max([int(p.name.split(".")[0]) for p in folder.glob("*.json.gz") if p.name.split(".")[0].isdigit()], default=0)
            record["fork_id"] = n
            (folder / f"{n}.json.gz").write_bytes(encode(record))
            return n

    def load(self, table_id: str, n: int) -> dict | None:
        p = self.root / table_id / f"{n}.json.gz"
        return decode(p.read_bytes()) if p.is_file() else None


class GcsForkStore:
    def __init__(self, bucket: str, client=None):
        from google.cloud import storage

        from ark_nova.storage import gcs
        self.client = client or storage.Client()
        self.bucket = gcs.bucket(self.client, bucket)
        self.name = bucket

    def _taken(self, table_id: str) -> int:
        from ark_nova.storage import gcs

        prefix = f"forks/{table_id}/"
        best = 0
        for blob in gcs.list_blobs(self.client, self.name, prefix=prefix):
            m = re.fullmatch(r"(\d+)\.json\.gz", blob.name[len(prefix):])
            if m:
                best = max(best, int(m.group(1)))
        return best

    def save(self, table_id: str, record: dict) -> int:
        from google.api_core.exceptions import PreconditionFailed
        n = self._taken(table_id) + 1
        for _ in range(25):
            record["fork_id"] = n
            try:
                self.bucket.blob(path_for(table_id, n)).upload_from_string(encode(record), content_type="application/gzip", if_generation_match=0)       # (only if the number is still free)
                return n
            except PreconditionFailed:
                n += 1
        raise RuntimeError("no free fork number")

    def take(self, player: str, day: str, limit: int) -> bool:
        """One more export of `player` today, if under the limit. The count is written only if the file is still the one that was read (generation match), so two exports
        at the same moment cannot both take the last one."""
        from google.api_core.exceptions import NotFound, PreconditionFailed
        for _ in range(25):
            try:
                blob = self.bucket.get_blob(quota_path(player, day))
            except NotFound:
                blob = None
            n, gen = (int(blob.download_as_bytes(if_generation_match=blob.generation)), blob.generation) if blob is not None else (0, 0)
            if limit and n >= limit:
                return False
            try:
                self.bucket.blob(quota_path(player, day)).upload_from_string(str(n + 1), content_type="text/plain", if_generation_match=gen)
                return True
            except (PreconditionFailed, NotFound):
                continue
        raise RuntimeError("the export count of this player kept changing")

    def load(self, table_id: str, n: int) -> dict | None:
        from google.api_core.exceptions import NotFound
        try:
            return decode(self.bucket.blob(path_for(table_id, n)).download_as_bytes())
        except NotFound:
            return None
