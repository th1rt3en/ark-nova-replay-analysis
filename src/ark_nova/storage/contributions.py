"""Logs that players bring (the browser extension) are kept for the project: the raw log in GCS (all_games_logs/<table>.txt) and what the replay needs besides the log
(the table's three base projects, the players' maps and Elo, the same-map and Marine Worlds flags) in a BigQuery table, one row per table (a later row replaces an earlier,
incomplete one). With both, a kept table is replayed like a logged one (`api/main.py` `_kept_record`: same cache, same ETag). It runs on a thread of its own, started
while the replay is built, so it never makes the player wait; it is best effort (a failure is logged and tried again the next time the same log is brought)."""
import json
import logging
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

log = logging.getLogger(__name__)

PREFIX = "all_games_logs"
JSON_FIELDS = ("maps", "elos", "elos_after", "elo_changes")          # dict columns, stored as JSON text
FLAG_FIELDS = ("same_map", "marine_worlds", "peaceful")             # BOOL columns (`peaceful`: BGA's option 103, NULL = not known)
MAX_BUSY = 64                       # tables being kept at once at most; more are skipped (and kept the next time their log is brought) instead of piling up work
MAX_ROWS = 2000                     # complete rows kept in memory (the least recently read go first)
MISS_SECONDS = 600.0                # a table without a complete row is not asked again for this long (each query is billed 10 MB; a row written here clears it)


class Contributions:
    """`bucket` and `bq_table` ("project.dataset.table") empty: nothing is kept."""

    def __init__(self, bucket: str = "", bq_table: str = ""):
        self.bucket, self.bq_table = bucket, bq_table
        self._gcs = self._bq = None
        self._lock = threading.Lock()
        self._busy: set[int] = set()                    # tables being kept right now (a reload sends the same log again)
        self._rows: OrderedDict[int, dict] = OrderedDict()      # complete rows already read (a row is never changed: a later one replaces it, and a complete row is the last word); at most MAX_ROWS
        self._missing: OrderedDict[int, float] = OrderedDict()   # table -> until when it is known to have no complete row (MISS_SECONDS)
        self._pool: ThreadPoolExecutor | None = None    # two workers for the uploads (made at the first one): a bounded number of threads, whatever the number of tables

    @property
    def enabled(self) -> bool:
        return bool(self.bucket)

    def submit(self, table_id: int, raw: dict | None, data) -> None:
        """Starts keeping the log and its data and returns at once. `raw` is None when the log is kept already (the page did not send it).
        `data`: (the three base project keys, extras) or a function that returns it (called on the thread). `extras`: maps, elos, elos_after, elo_changes, same_map, marine_worlds."""
        if not self.enabled:
            return
        with self._lock:
            if table_id in self._busy:
                return
            if len(self._busy) >= MAX_BUSY:
                log.warning("not keeping the log of table %s now: %d tables are being kept already", table_id, len(self._busy))
                return
            self._busy.add(table_id)
            if self._pool is None:
                self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="keep-log")
            pool = self._pool
        pool.submit(self._run, table_id, raw, data)

    def _run(self, table_id: int, raw: dict | None, data) -> None:
        try:
            projects, extras = data() if callable(data) else data
            self.keep(table_id, raw, projects, extras)
        except Exception:  # noqa: BLE001 - the player's replay must not depend on this
            log.exception("keeping the log of table %s failed", table_id)
        finally:
            with self._lock:
                self._busy.discard(table_id)

    def _blob(self, table_id: int):
        if self._gcs is None:                           # (the library is needed only to make the client: tests hand in their own)
            from google.cloud import storage
            self._gcs = storage.Client()
        from ark_nova.storage import gcs
        return gcs.bucket(self._gcs, self.bucket).blob(f"{PREFIX}/{table_id}.txt")

    def has(self, table_id: int) -> bool:
        """Whether a log is kept for `table_id`. Blocking: call it off the event loop."""
        return self.enabled and self._blob(table_id).exists()

    def read(self, table_id: int) -> dict | None:
        """The log kept for `table_id`, or None (nothing kept, or storage off). Blocking: call it off the event loop."""
        if not self.enabled:
            return None
        blob = self._blob(table_id)
        if not blob.exists():
            return None
        return json.loads(blob.download_as_bytes())

    def record(self, table_id: int) -> dict | None:
        """What the newest complete row (one with the maps) holds for the table: {base_projects, maps, elos, elos_after, elo_changes, same_map, marine_worlds, peaceful}, or None.
        Blocking: call it off the event loop."""
        if not (self.enabled and self.bq_table):
            return None
        with self._lock:
            if (hit := self._rows.get(table_id)) is not None:
                self._rows.move_to_end(table_id)
                return hit
            if self._missing.get(table_id, 0.0) > time.monotonic():
                return None
        try:
            from google.cloud import bigquery
        except ImportError:                             # (only a client handed in, as in the tests, can run without the library)
            bigquery = None
        if self._bq is None:
            self._bq = bigquery.Client()
        config = bigquery.QueryJobConfig(query_parameters=[bigquery.ScalarQueryParameter("t", "INT64", int(table_id))]) if bigquery else None
        job = self._bq.query(f"SELECT * FROM `{self.bq_table}` WHERE table_id = @t AND maps IS NOT NULL ORDER BY created_at DESC LIMIT 1", job_config=config)
        rows = list(job.result())
        if not rows:
            self._note_missing(table_id)
            return None
        row = dict(rows[0].items()) if hasattr(rows[0], "items") else dict(rows[0])
        out = {"base_projects": [row.get(f"base_{i}") for i in range(3)]}
        for field in JSON_FIELDS:
            out[field] = json.loads(row[field]) if row.get(field) else {}
        for field in FLAG_FIELDS:
            out[field] = bool(row.get(field)) if field != "peaceful" or row.get(field) is not None else None
        if not out["maps"]:
            self._note_missing(table_id)
            return None
        with self._lock:
            self._rows[table_id] = out
            while len(self._rows) > MAX_ROWS:
                self._rows.popitem(last=False)
        return out

    def kept_among(self, table_ids) -> set[int]:
        """The tables among `table_ids` that have a complete row (their log was brought and kept): one query for the ones not known yet. Blocking."""
        if not (self.enabled and self.bq_table):
            return set()
        now, out, ask = time.monotonic(), set(), []
        with self._lock:
            for t in {int(x) for x in table_ids}:
                if t in self._rows:
                    out.add(t)
                elif self._missing.get(t, 0.0) <= now:
                    ask.append(t)
        if ask:
            from google.cloud import bigquery
            if self._bq is None:
                self._bq = bigquery.Client()
            config = bigquery.QueryJobConfig(query_parameters=[bigquery.ArrayQueryParameter("t", "INT64", sorted(ask))])
            got = {int(dict(r.items())["table_id"])
                   for r in self._bq.query(f"SELECT DISTINCT table_id FROM `{self.bq_table}` WHERE table_id IN UNNEST(@t) AND maps IS NOT NULL", job_config=config).result()}
            for t in ask:
                if t not in got:
                    self._note_missing(t)
            out |= got
        return out

    def _note_missing(self, table_id: int) -> None:
        with self._lock:
            self._missing[table_id] = time.monotonic() + MISS_SECONDS
            self._missing.move_to_end(table_id)
            while len(self._missing) > MAX_ROWS:
                self._missing.popitem(last=False)

    def keep(self, table_id: int, raw: dict | None, projects, extras: dict | None = None) -> bool:
        """Writes the log and the row. Returns False when nothing new was written. A log that is kept already is not written again, but a row with the maps is added
        when the table has none yet (the log was kept before the maps were: an older extension, or a review page opened without the table page)."""
        blob = self._blob(table_id)
        wrote = False
        if not blob.exists():
            if raw is None:
                return False
            blob.upload_from_string(json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), content_type="text/plain; charset=utf-8", if_generation_match=0)
            wrote = True
        if not (self.bq_table and isinstance(projects, (list, tuple)) and len(projects) == 3):
            return wrote
        extras = extras or {}
        if not wrote:
            kept_row = self.record(table_id) if extras.get("maps") else None
            if not extras.get("maps") or (kept_row is not None and not (extras.get("peaceful") is not None and kept_row.get("peaceful") is None)):
                return False                            # (a row with the maps is added when there is none, or when it lacks BGA's peaceful option that this upload knows)
        try:
            self._insert(table_id, projects, extras)
        except Exception:
            if wrote:
                blob.delete()                           # (the next time this log is brought, both are written again)
            raise
        return True

    def _insert(self, table_id: int, projects, extras: dict) -> None:
        if self._bq is None:
            from google.cloud import bigquery
            self._bq = bigquery.Client()
        row = {"table_id": int(table_id), "base_0": projects[0], "base_1": projects[1], "base_2": projects[2], "created_at": datetime.now(timezone.utc).isoformat()}
        for field in JSON_FIELDS:
            row[field] = json.dumps(extras[field], sort_keys=True) if extras.get(field) else None
        for field in FLAG_FIELDS:
            row[field] = bool(extras[field]) if extras.get(field) is not None else None
        errors = self._bq.insert_rows_json(self.bq_table, [row])
        if errors:
            raise RuntimeError(f"BigQuery refused the row: {errors}")
        with self._lock:
            self._rows.pop(int(table_id), None)         # (the newest row changed)
            self._missing.pop(int(table_id), None)
