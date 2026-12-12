"""The unlock audit and the cast sessions (`cast_audit`, `cast_sessions`, D1 migration 0008) behind one interface: `MemoryCastStore` (tests), `SqliteCastStore` (the dev
server's file), `D1CastStore` (the Worker's ops `cast.*`). Times are ISO strings in UTC (`datetime.isoformat()` of an aware time), so they compare as text."""
import sqlite3
import threading
from typing import Optional, Protocol

from ark_nova.storeclient import StoreClient

LOCK_OUTCOMES = ("locked", "cleared")


class CastStore(Protocol):
    def add_audit(self, at: str, account_id: str, game_id: str, addr_hash: str, outcome: str, reason: str = "") -> None: ...

    def count(self, since: str, outcome: str, account_id: Optional[str] = None, game_id: Optional[str] = None, addr_hash: Optional[str] = None) -> int:
        """The rows of that outcome at or after `since` (of the account / game / address given)."""

    def lock_state(self, account_id: str, game_id: str) -> Optional[dict]:
        """The latest "locked" / "cleared" row of the account on the game as {outcome, at} (None: never locked)."""

    def audit_list(self, game_id: Optional[str] = None, limit: int = 200) -> list[dict]:
        """The newest rows first: {id, at, account_id, game_id, addr_hash, outcome, reason}."""

    def add_session(self, token_hash: str, account_id: str, game_id: str, registration_id: str, at: str) -> None: ...

    def get_session(self, token_hash: str) -> Optional[dict]:
        """{token_hash, account_id, game_id, registration_id, created_at} or None."""


class MemoryCastStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._audit: list[dict] = []
        self._sessions: dict = {}

    def add_audit(self, at, account_id, game_id, addr_hash, outcome, reason=""):
        with self._lock:
            self._audit.append({"id": len(self._audit) + 1, "at": at, "account_id": account_id or "", "game_id": game_id or "", "addr_hash": addr_hash or "", "outcome": outcome,
                                "reason": reason or ""})

    def count(self, since, outcome, account_id=None, game_id=None, addr_hash=None):
        with self._lock:
            return sum(1 for r in self._audit if r["at"] >= since and r["outcome"] == outcome and (account_id is None or r["account_id"] == account_id)
                       and (game_id is None or r["game_id"] == game_id) and (addr_hash is None or r["addr_hash"] == addr_hash))

    def lock_state(self, account_id, game_id):
        with self._lock:
            rows = [r for r in self._audit if r["account_id"] == account_id and r["game_id"] == game_id and r["outcome"] in LOCK_OUTCOMES]
        return {"outcome": rows[-1]["outcome"], "at": rows[-1]["at"]} if rows else None

    def audit_list(self, game_id=None, limit=200):
        with self._lock:
            rows = [dict(r) for r in self._audit if game_id is None or r["game_id"] == game_id]
        return rows[::-1][:limit]

    def add_session(self, token_hash, account_id, game_id, registration_id, at):
        with self._lock:
            self._sessions[token_hash] = {"token_hash": token_hash, "account_id": account_id, "game_id": game_id, "registration_id": registration_id, "created_at": at}

    def get_session(self, token_hash):
        with self._lock:
            hit = self._sessions.get(token_hash)
        return dict(hit) if hit else None


SCHEMA = """
CREATE TABLE IF NOT EXISTS cast_audit (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, account_id TEXT NOT NULL DEFAULT '', game_id TEXT NOT NULL DEFAULT '',
    addr_hash TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS cast_audit_by_pair ON cast_audit (account_id, game_id, at);
CREATE INDEX IF NOT EXISTS cast_audit_by_game ON cast_audit (game_id, at);
CREATE INDEX IF NOT EXISTS cast_audit_by_addr ON cast_audit (addr_hash, at);
CREATE TABLE IF NOT EXISTS cast_sessions (token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL, game_id TEXT NOT NULL, registration_id TEXT NOT NULL, created_at TEXT NOT NULL);
"""
COLS = ("id", "at", "account_id", "game_id", "addr_hash", "outcome", "reason")


class SqliteCastStore:
    def __init__(self, path: str = ":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)

    def add_audit(self, at, account_id, game_id, addr_hash, outcome, reason=""):
        with self._lock, self._db:
            self._db.execute("INSERT INTO cast_audit (at, account_id, game_id, addr_hash, outcome, reason) VALUES (?,?,?,?,?,?)",
                             (at, account_id or "", game_id or "", addr_hash or "", outcome, reason or ""))

    def count(self, since, outcome, account_id=None, game_id=None, addr_hash=None):
        sql, args = "SELECT COUNT(*) FROM cast_audit WHERE at >= ? AND outcome = ?", [since, outcome]
        for col, v in (("account_id", account_id), ("game_id", game_id), ("addr_hash", addr_hash)):
            if v is not None:
                sql += f" AND {col} = ?"
                args.append(v)
        with self._lock:
            return self._db.execute(sql, args).fetchone()[0]

    def lock_state(self, account_id, game_id):
        with self._lock:
            r = self._db.execute("SELECT outcome, at FROM cast_audit WHERE account_id = ? AND game_id = ? AND outcome IN ('locked', 'cleared') ORDER BY id DESC LIMIT 1",
                                 (account_id, game_id)).fetchone()
        return {"outcome": r[0], "at": r[1]} if r else None

    def audit_list(self, game_id=None, limit=200):
        sql, args = "SELECT " + ", ".join(COLS) + " FROM cast_audit", []
        if game_id is not None:
            sql += " WHERE game_id = ?"
            args.append(game_id)
        with self._lock:
            return [dict(zip(COLS, r)) for r in self._db.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limit))]

    def add_session(self, token_hash, account_id, game_id, registration_id, at):
        with self._lock, self._db:
            self._db.execute("INSERT INTO cast_sessions (token_hash, account_id, game_id, registration_id, created_at) VALUES (?,?,?,?,?)", (token_hash, account_id, game_id, registration_id, at))

    def get_session(self, token_hash):
        with self._lock:
            r = self._db.execute("SELECT token_hash, account_id, game_id, registration_id, created_at FROM cast_sessions WHERE token_hash = ?", (token_hash,)).fetchone()
        return dict(zip(("token_hash", "account_id", "game_id", "registration_id", "created_at"), r)) if r else None


class D1CastStore:
    def __init__(self, client: StoreClient):
        self.c = client

    def add_audit(self, at, account_id, game_id, addr_hash, outcome, reason=""):
        self.c.call("cast.audit_add", {"at": at, "account_id": account_id or "", "game_id": game_id or "", "addr_hash": addr_hash or "", "outcome": outcome, "reason": reason or ""})

    def count(self, since, outcome, account_id=None, game_id=None, addr_hash=None):
        return self.c.call("cast.count", {"since": since, "outcome": outcome, "account_id": account_id, "game_id": game_id, "addr_hash": addr_hash}, retry=True)

    def lock_state(self, account_id, game_id):
        return self.c.call("cast.lock_state", {"account_id": account_id, "game_id": game_id}, retry=True)

    def audit_list(self, game_id=None, limit=200):
        return self.c.call("cast.audit_list", {"game_id": game_id, "limit": limit}, retry=True)

    def add_session(self, token_hash, account_id, game_id, registration_id, at):
        self.c.call("cast.session_add", {"token_hash": token_hash, "account_id": account_id, "game_id": game_id, "registration_id": registration_id, "at": at}, retry=True)

    def get_session(self, token_hash):
        return self.c.call("cast.session_get", {"token_hash": token_hash}, retry=True)
