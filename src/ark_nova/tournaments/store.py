"""The tournament documents (`tournament_docs`, D1 migration 0007) behind one interface: `MemoryDocs` (tests), `SqliteDocs` (the dev server's file), `D1Docs` (`tournaments/d1.py`).

A document is a JSON object of a `kind` (tournament / series / match) with an id TR{n} / TS{n} / TM{n}. The columns `tournament_id`, `account_a`, `account_b`, `status` are copied from
the document so the lists can be read by them. Every write names the version it replaces (0 for a new document) and fails (None) when somebody else wrote first: the caller reads
again and decides again.
"""
import json
import sqlite3
import threading
from typing import Optional, Protocol

KINDS = {"tournament": "TR", "series": "TS", "match": "TM"}


class DocStore(Protocol):
    def next_id(self, kind: str) -> str:
        """The next free id of the kind (TR1, TR2, ...): never given twice."""

    def get(self, kind: str, doc_id: str) -> Optional[tuple[dict, int]]:
        """(the document, its version), or None."""

    def put(self, kind: str, doc_id: str, doc: dict, expected: int, at: str) -> Optional[int]:
        """Writes the document if its stored version is still `expected` (0: it must not exist yet): the new version, or None when it changed meanwhile."""

    def list(self, kind: str, tournament_id: Optional[str] = None, account: Optional[str] = None, limit: int = 500) -> list[tuple[dict, int]]:
        """The documents of the kind (of one tournament / with this account as a or b), oldest first."""


def _cols(doc: dict) -> tuple:
    return str(doc.get("tournament_id") or ""), str(doc.get("account_a") or ""), str(doc.get("account_b") or ""), str(doc.get("status") or "")


def _check(kind: str) -> None:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind}")


class MemoryDocs:
    def __init__(self):
        self._lock = threading.Lock()
        self._docs: dict = {}                                       # (kind, id) -> (json text, version, order)
        self._counters: dict = {}
        self._order = 0

    def next_id(self, kind):
        _check(kind)
        with self._lock:
            self._counters[kind] = self._counters.get(kind, 0) + 1
            return f"{KINDS[kind]}{self._counters[kind]}"

    def get(self, kind, doc_id):
        with self._lock:
            hit = self._docs.get((kind, doc_id))
        return (json.loads(hit[0]), hit[1]) if hit else None

    def put(self, kind, doc_id, doc, expected, at):
        _check(kind)
        with self._lock:
            hit = self._docs.get((kind, doc_id))
            if (hit[1] if hit else 0) != expected:
                return None
            if hit is None:
                self._order += 1
            self._docs[(kind, doc_id)] = (json.dumps(doc), expected + 1, hit[2] if hit else self._order)
            return expected + 1

    def list(self, kind, tournament_id=None, account=None, limit=500):
        with self._lock:
            rows = sorted(((json.loads(t), v, o) for (k, _), (t, v, o) in self._docs.items() if k == kind), key=lambda r: r[2])
        out = [(d, v) for d, v, _ in rows if (tournament_id is None or d.get("tournament_id") == tournament_id) and (account is None or account in (d.get("account_a"), d.get("account_b")))]
        return out[:limit]


SCHEMA = """
CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS tournament_docs (kind TEXT NOT NULL, id TEXT NOT NULL, tournament_id TEXT NOT NULL DEFAULT '', account_a TEXT NOT NULL DEFAULT '', account_b TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY (kind, id));
CREATE INDEX IF NOT EXISTS tournament_docs_by_tournament ON tournament_docs (kind, tournament_id);
CREATE INDEX IF NOT EXISTS tournament_docs_by_a ON tournament_docs (kind, account_a);
CREATE INDEX IF NOT EXISTS tournament_docs_by_b ON tournament_docs (kind, account_b);
"""


class SqliteDocs:
    def __init__(self, path: str = ":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)

    def next_id(self, kind):
        _check(kind)
        with self._lock, self._db:
            self._db.execute("INSERT INTO counters (name, value) VALUES (?, 1) ON CONFLICT(name) DO UPDATE SET value = value + 1", ("tdoc_" + kind,))
            return KINDS[kind] + str(self._db.execute("SELECT value FROM counters WHERE name = ?", ("tdoc_" + kind,)).fetchone()[0])

    def get(self, kind, doc_id):
        with self._lock:
            r = self._db.execute("SELECT data, version FROM tournament_docs WHERE kind = ? AND id = ?", (kind, doc_id)).fetchone()
        return (json.loads(r[0]), r[1]) if r else None

    def put(self, kind, doc_id, doc, expected, at):
        _check(kind)
        t, a, b, s = _cols(doc)
        with self._lock, self._db:
            if expected == 0:
                cur = self._db.execute("INSERT OR IGNORE INTO tournament_docs (kind, id, tournament_id, account_a, account_b, status, version, data, created_at, updated_at) VALUES (?,?,?,?,?,?,1,?,?,?)",
                                       (kind, doc_id, t, a, b, s, json.dumps(doc), at, at))
            else:
                cur = self._db.execute("UPDATE tournament_docs SET tournament_id = ?, account_a = ?, account_b = ?, status = ?, version = version + 1, data = ?, updated_at = ? "
                                       "WHERE kind = ? AND id = ? AND version = ?", (t, a, b, s, json.dumps(doc), at, kind, doc_id, expected))
            return expected + 1 if cur.rowcount else None

    def list(self, kind, tournament_id=None, account=None, limit=500):
        sql, args = "SELECT data, version FROM tournament_docs WHERE kind = ?", [kind]
        if tournament_id is not None:
            sql += " AND tournament_id = ?"
            args.append(tournament_id)
        if account is not None:
            sql += " AND (account_a = ? OR account_b = ?)"
            args += [account, account]
        with self._lock:
            return [(json.loads(r[0]), r[1]) for r in self._db.execute(sql + " ORDER BY rowid LIMIT ?", (*args, limit))]
