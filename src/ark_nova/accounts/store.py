"""The account tables (docs/accounts_plan.md, "Data model") behind one interface. `MemoryStore` (tests) and `SqliteStore` (a local file: the dev server) implement it;
the production store is the same tables in Cloudflare D1 reached through the Worker.

The account id is a BGA player id (digits) or `P{n}`; `create_account` allocates the `P{n}` in the same step as the insert, so two signups never get the same one.
"""
import sqlite3
import threading
from dataclasses import dataclass, replace
from typing import Optional, Protocol

from ark_nova.accounts.rating import RatingChange


class UsernameTaken(Exception):
    pass


class IdTaken(Exception):
    pass


class EmailTaken(Exception):
    pass


@dataclass(frozen=True)
class Account:
    id: str                                  # "89107474" (a BGA player id) or "P12"
    id_source: str                           # "bga" or "new"
    username: str
    username_lower: str
    password_hash: str
    recovery_hash: str
    created_at: str
    last_login_at: str = ""
    bga_elo_seed: Optional[float] = None     # written once, never changed
    rating: float = 0.0
    rated_games: int = 0
    rated_wins: int = 0
    deleted_at: str = ""
    email: str = ""                          # as typed (or Google's); "" only for an account made before email accounts (docs/email_sso_plan.md)
    email_lower: str = ""                    # the lookup key, unique among the accounts that have one
    email_confirmed_at: str = ""             # "" = not confirmed: the account cannot log in yet (D4)
    avatar: str = ""                         # the profile picture (accounts/avatars.py): the hash of an uploaded one, or the key of an animal ("A514"); "" = none


def search_rank(a: Account, q: str) -> int:
    """0 = the username or the id is `q`, 1 = the username or the id starts with it, 2 = the username only holds it (the order of `search_accounts`)."""
    if a.username_lower == q or a.id.lower() == q:
        return 0
    return 1 if a.username_lower.startswith(q) or a.id.lower().startswith(q) else 2


# the same query in SqliteStore and the Worker's `acct.search` (cloudflare/src/store.ts): keep the two alike
SEARCH_SQL = ("SELECT * FROM accounts WHERE deleted_at = '' AND email_confirmed_at != '' AND (instr(username_lower, :q) > 0 OR substr(lower(id), 1, :n) = :q) "
              "ORDER BY CASE WHEN username_lower = :q OR lower(id) = :q THEN 0 WHEN substr(username_lower, 1, :n) = :q OR substr(lower(id), 1, :n) = :q THEN 1 ELSE 2 END, "
              "username_lower LIMIT :limit")


@dataclass(frozen=True)
class Session:
    token_hash: str
    account_id: str
    created_at: str
    expires_at: str
    user_agent: str = ""


class AccountStore(Protocol):
    def create_account(self, account: Account, bga_id: Optional[str]) -> Account:
        """Inserts the account with the id `bga_id` (a BGA player id) or, when it is None, the next `P{n}`. Raises UsernameTaken or IdTaken; the `id` of `account` is ignored."""

    def by_id(self, account_id: str) -> Optional[Account]: ...

    def by_username(self, username_lower: str) -> Optional[Account]: ...

    def held_ids(self, ids: list[str]) -> set[str]:
        """Which of these ids already belong to an account."""

    def usernames(self, ids: list[str]) -> dict[str, str]:
        """The username of each of these ids that has an account (one call, for the leaderboards)."""

    def set_passwords(self, account_id: str, password_hash: str, recovery_hash: str) -> None: ...

    def touch_login(self, account_id: str, at: str) -> None: ...

    def add_session(self, session: Session) -> None: ...

    def get_session(self, token_hash: str) -> Optional[Session]: ...

    def extend_session(self, token_hash: str, expires_at: str) -> None: ...

    def delete_session(self, token_hash: str) -> None: ...

    def delete_sessions_of(self, account_id: str) -> None: ...

    # ---- ratings (rated live games), profiles, the ratings board, deleting an account
    def ratings_of(self, ids: list[str]) -> dict[str, tuple[float, int, int]]:
        """{account id: (rating, rated games, rated wins)} of the accounts that exist."""

    def commit_ratings(self, game_id: str, changes: list[RatingChange]) -> str:
        """Writes the rating changes of one game and moves the ratings, all or nothing: "applied", "exists" (that game was rated before: nothing changes) or "changed" (a rating is no longer
        the `before` of the change: read again and retry)."""

    def rating_changes(self, game_id: str) -> list[RatingChange]: ...

    def rating_history(self, account_id: str, limit: int = 20) -> list[RatingChange]:
        """The latest rated games of an account, newest first."""

    def add_table(self, account_id: str, game_id: str, seat: int, opponent_id: str, rated: bool, created_at: str) -> None:
        """Remembers that the account has a seat at a live table (a game between accounts), so the account can find it again without the link. Written again, it only fills in an opponent that was unknown."""

    def finish_table(self, game_id: str, status: str, ended_at: str, results: dict) -> None:
        """The table has ended: its status and, per account id, "win" / "loss" / "draw" or "" (no result)."""

    def tables_of(self, account_id: str, limit: int = 50) -> list[dict]:
        """The tables of an account, newest first: {game_id, seat, opponent_id, rated, status ("live" until it ends), result, created_at, ended_at}."""

    def ratings_board(self, min_games: int, limit: int = 100) -> list[dict]:
        """{id, username, rating, rated_games, rated_wins} of the accounts with at least `min_games` rated games, best first (not the deleted ones)."""

    def delete_account(self, account_id: str, at: str) -> None:
        """Anonymizes the account: it is called "Deleted player", has no password, no email, no sessions, no linked Google account and no email links; its ratings and results stay."""

    # ---- email and other ways to log in (docs/email_sso_plan.md, migration 0009)
    def by_email(self, email_lower: str) -> Optional[Account]: ...

    def directory_page(self, q: str, role: str, sort: str, descending: bool, page: int, size: int) -> dict: ...

    def search_accounts(self, q: str, limit: int) -> list[Account]:
        """The confirmed, not deleted accounts whose username holds `q` (already `lookup_name`d) or whose id starts with it: the exact match first, then the
        usernames that start with it, then the rest, by username; at most `limit` (the admin page's account picker)."""

    def set_email(self, account_id: str, email: str, email_lower: str, confirmed_at: str) -> None:
        """Replaces the account's email (confirmed at `confirmed_at`, "" = not yet). Raises EmailTaken when another account has it."""

    def confirm_email(self, account_id: str, email_lower: str, at: str) -> bool:
        """Marks the email confirmed, only while it is still `email_lower` (a link to an address that was changed since does nothing). True when it is confirmed now."""

    def identity(self, provider: str, subject: str) -> Optional[dict]:
        """{provider, subject, account_id, email, created_at} of a linked outside account (Google's `sub`), or None."""

    def identities_of(self, account_id: str) -> list[dict]: ...

    def add_identity(self, provider: str, subject: str, account_id: str, email: str, at: str) -> bool:
        """Links an outside account; False when that subject is linked already or the account already has one of that provider (nothing changes)."""

    def delete_identity(self, account_id: str, provider: str) -> bool: ...

    def add_email_token(self, token_hash: str, account_id: str, purpose: str, email: str, created_at: str, expires_at: str) -> None:
        """Keeps a link sent by email (`purpose` "confirm" / "reset" / "email"); the unused links of the same account and purpose stop working."""

    def use_email_token(self, token_hash: str, purpose: str, at: str) -> Optional[dict]:
        """Uses a link once: its row {account_id, purpose, email, ...} when it exists, has that purpose, is unused and has not expired at `at`; None otherwise (then nothing changes)."""

    def count_email_tokens(self, account_id: str, purpose: str, since: str) -> int:
        """Links of that purpose sent to the account since `since` (the limit on emails)."""

    def purge_unconfirmed(self, before: str, account_id: Optional[str] = None) -> int:
        """Deletes for good the accounts whose email was never confirmed and that were made before `before` (their name and email are free again), with their sessions and links
        (only `account_id` when given). Returns how many."""

    # ---- saved maps (maps made in the map editor, `accounts/maps.py`): at most MAX_MAPS per account, each with a name and an id `M{n}`
    def maps_of(self, account_id: str) -> list[dict]:
        """The saved maps of an account, newest first: {id, account_id, name, data (the editor's JSON as text), created_at, updated_at}."""

    def map_by_id(self, map_id: str) -> Optional[dict]: ...

    def create_map(self, account_id: str, name: str, data: str, at: str, limit: int) -> Optional[dict]:
        """Saves a new map under the next `M{n}`; None when the account already has `limit` maps (counted in the same step as the insert)."""

    def update_map(self, account_id: str, map_id: str, name: str, data: str, at: str) -> Optional[dict]:
        """Replaces the name and the map of `map_id` when it is the account's; None otherwise."""

    def delete_map(self, account_id: str, map_id: str) -> bool: ...

    # ---- profile pictures (`accounts/avatars.py`): the hash on the account, the picture (base64 text) in a table of its own
    def reserve_avatar(self, account_id: str, day: str, limit: int) -> str:
        """Counts one upload of that day: "ok", "limit" (`limit` uploads already) or "blocked"."""

    def save_avatar(self, account_id: str, avatar: str, data: str, at: str) -> bool:
        """Keeps the picture after `reserve_avatar`; False when the account is blocked or gone (nothing changes)."""

    def remove_avatar(self, account_id: str, avatar: str = "") -> None:
        """Forgets the uploaded picture; the account has `avatar` from now on ("" = none, or the key of an animal, "A514")."""

    def block_avatar(self, account_id: str, blocked: bool) -> None: ...

    def avatar_data(self, account_id: str) -> Optional[dict]:
        """{avatar, data} of an account that has uploaded one."""

    def avatars_named(self, names_lower: list[str]) -> dict[str, tuple[str, str]]:
        """{username_lower: (account id, avatar)} of the accounts with a picture."""

    def take_counter(self, name: str, limit: int) -> bool:
        """Counts one use of `name`; False, and nothing counted, when it was used `limit` times."""

    # ---- roles (`accounts/roles.py`, docs/casting_plan.md section 3) and the admins' audit log
    def roles_of(self, account_id: str) -> list[str]:
        """The roles the account holds now (not the revoked ones), sorted."""

    def role_holders(self) -> list[dict]:
        """{account_id, role, granted_by, granted_at} of every role held now, by role then grant time."""

    def grant_role(self, account_id: str, role: str, by: str, at: str) -> bool:
        """Gives the role; False when the account holds it already (nothing changes)."""

    def revoke_role(self, account_id: str, role: str, by: str, at: str) -> str:
        """Takes the role away: "revoked", "absent" (not held) or "last_admin" (the only admin left keeps the role; checked in the same step as the change)."""

    def add_audit(self, at: str, actor_id: str, action: str, target_id: str, detail: str) -> None:
        """One line of the admins' audit log (`detail` is JSON text)."""

    def audit_log(self, limit: int = 100) -> list[dict]:
        """{id, at, actor_id, action, target_id, detail} newest first."""


class MemoryStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._accounts: dict[str, Account] = {}
        self._by_name: dict[str, str] = {}
        self._sessions: dict[str, Session] = {}
        self._p = 0
        self._history: list[RatingChange] = []
        self._tables: dict[tuple, dict] = {}
        self._maps: dict[str, dict] = {}
        self._m = 0
        self._roles: dict[tuple, dict] = {}                               # (account id, role) -> the row, revoked ones too
        self._audit: list[dict] = []
        self._identities: dict[tuple, dict] = {}                          # (provider, subject) -> the row
        self._tokens: dict[str, dict] = {}
        self._avatars: dict[str, dict] = {}                               # account id -> {data, blocked, day, changes}
        self._counters: dict[str, int] = {}

    def create_account(self, account, bga_id):
        with self._lock:
            if account.username_lower in self._by_name:
                raise UsernameTaken(account.username)
            if account.email_lower and any(a.email_lower == account.email_lower for a in self._accounts.values()):
                raise EmailTaken(account.email)
            if bga_id is not None and bga_id in self._accounts:
                raise IdTaken(bga_id)
            if bga_id is None:
                self._p += 1
                new_id = f"P{self._p}"
            else:
                new_id = bga_id
            acc = replace(account, id=new_id, id_source="bga" if bga_id is not None else "new")
            self._accounts[new_id] = acc
            self._by_name[acc.username_lower] = new_id
            return acc

    def by_id(self, account_id):
        return self._accounts.get(account_id)

    def by_username(self, username_lower):
        i = self._by_name.get(username_lower)
        return self._accounts.get(i) if i else None

    def held_ids(self, ids):
        return {i for i in ids if i in self._accounts}

    def usernames(self, ids):
        return {i: self._accounts[i].username for i in ids if i in self._accounts}

    def set_passwords(self, account_id, password_hash, recovery_hash):
        with self._lock:
            self._accounts[account_id] = replace(self._accounts[account_id], password_hash=password_hash, recovery_hash=recovery_hash)

    def touch_login(self, account_id, at):
        with self._lock:
            self._accounts[account_id] = replace(self._accounts[account_id], last_login_at=at)

    def add_session(self, session):
        self._sessions[session.token_hash] = session

    def get_session(self, token_hash):
        return self._sessions.get(token_hash)

    def extend_session(self, token_hash, expires_at):
        with self._lock:
            if token_hash in self._sessions:
                self._sessions[token_hash] = replace(self._sessions[token_hash], expires_at=expires_at)

    def delete_session(self, token_hash):
        self._sessions.pop(token_hash, None)

    def delete_sessions_of(self, account_id):
        with self._lock:
            self._sessions = {k: v for k, v in self._sessions.items() if v.account_id != account_id}

    def ratings_of(self, ids):
        return {i: (a.rating, a.rated_games, a.rated_wins) for i in ids if (a := self._accounts.get(i))}

    def commit_ratings(self, game_id, changes):
        with self._lock:
            if any(h.game_id == game_id for h in self._history):
                return "exists"
            if any(c.account_id not in self._accounts or self._accounts[c.account_id].rating != c.before for c in changes):
                return "changed"
            for c in changes:
                acc = self._accounts[c.account_id]
                self._accounts[c.account_id] = replace(acc, rating=c.after, rated_games=acc.rated_games + 1, rated_wins=acc.rated_wins + (1 if c.result == 1 else 0))
                self._history.append(c)
            return "applied"

    def rating_changes(self, game_id):
        return sorted((h for h in self._history if h.game_id == game_id), key=lambda h: h.seat)

    def rating_history(self, account_id, limit=20):
        return sorted((h for h in self._history if h.account_id == account_id), key=lambda h: h.at, reverse=True)[:limit]

    def add_table(self, account_id, game_id, seat, opponent_id, rated, created_at):
        with self._lock:
            row = self._tables.get((account_id, game_id))
            if row is None:
                self._tables[(account_id, game_id)] = {"game_id": game_id, "seat": seat, "opponent_id": opponent_id or "", "rated": 1 if rated else 0, "status": "live", "result": "", "created_at": created_at, "ended_at": ""}
            elif opponent_id:
                row["opponent_id"] = opponent_id

    def finish_table(self, game_id, status, ended_at, results):
        with self._lock:
            for (account_id, g), row in self._tables.items():
                if g == game_id:
                    row.update(status=status, ended_at=ended_at, result=results.get(account_id, ""))

    def tables_of(self, account_id, limit=50):
        with self._lock:
            return [dict(r) for (a, _), r in sorted(((k, r) for k, r in self._tables.items() if k[0] == account_id), key=lambda kr: kr[1]["created_at"], reverse=True)[:limit]]

    def ratings_board(self, min_games, limit=100):
        rows = [a for a in self._accounts.values() if a.rated_games >= min_games and not a.deleted_at]
        rows.sort(key=lambda a: (-a.rating, -a.rated_games, a.id))
        return [{"id": a.id, "username": a.username, "rating": a.rating, "rated_games": a.rated_games, "rated_wins": a.rated_wins} for a in rows[:limit]]

    def delete_account(self, account_id, at):
        with self._lock:
            acc = self._accounts.get(account_id)
            if acc is None:
                return
            self._by_name.pop(acc.username_lower, None)
            self._by_name["deleted:" + account_id] = account_id
            self._accounts[account_id] = replace(acc, username="Deleted player", username_lower="deleted:" + account_id, password_hash="", recovery_hash="", deleted_at=at,
                                                 email="", email_lower="", email_confirmed_at="", avatar="")
            self._avatars.pop(account_id, None)
            self._sessions = {k: v for k, v in self._sessions.items() if v.account_id != account_id}
            self._identities = {k: v for k, v in self._identities.items() if v["account_id"] != account_id}
            self._tokens = {k: v for k, v in self._tokens.items() if v["account_id"] != account_id}

    def by_email(self, email_lower):
        with self._lock:
            return next((a for a in self._accounts.values() if email_lower and a.email_lower == email_lower), None)

    def directory_page(self, q, role, sort, descending, page, size):
        with self._lock:
            rows = []
            held = {}
            for (account_id, name), row in self._roles.items():
                if not row["revoked_at"]:
                    held.setdefault(account_id, []).append(name)
            for account in self._accounts.values():
                if account.deleted_at or (q not in account.username_lower and q not in account.id.lower()):
                    continue
                roles = sorted(held.get(account.id, []))
                if role and role not in (roles or ["user"]):
                    continue
                rows.append(dict(account_id=account.id, username=account.username, rating=account.rating,
                                 created_at=account.created_at, last_login_at=account.last_login_at,
                                 confirmed=bool(account.email_confirmed_at), roles=",".join(roles), avatar=account.avatar,
                                 avatar_blocked=self._avatars.get(account.id, {}).get("blocked", 0)))
        rows.sort(key=lambda row: (row["username"].lower(), row["account_id"]))
        field = {"name": "username", "elo": "rating", "signup": "created_at", "lastOnline": "last_login_at"}[sort]
        known = [row for row in rows if row[field] != ""]
        unknown = [row for row in rows if row[field] == ""]
        known.sort(key=lambda row: row[field].lower() if sort == "name" else row[field], reverse=descending)
        ordered = known + unknown
        start = page * size
        return {"accounts": ordered[start:start + size], "total": len(rows)}

    def search_accounts(self, q, limit):
        if not q:
            return []
        with self._lock:
            hits = [a for a in self._accounts.values() if not a.deleted_at and a.email_confirmed_at and (q in a.username_lower or a.id.lower().startswith(q))]
        return sorted(hits, key=lambda a: (search_rank(a, q), a.username_lower))[:limit]

    def set_email(self, account_id, email, email_lower, confirmed_at):
        with self._lock:
            if email_lower and any(a.email_lower == email_lower and a.id != account_id for a in self._accounts.values()):
                raise EmailTaken(email)
            self._accounts[account_id] = replace(self._accounts[account_id], email=email, email_lower=email_lower, email_confirmed_at=confirmed_at)

    def confirm_email(self, account_id, email_lower, at):
        with self._lock:
            acc = self._accounts.get(account_id)
            if acc is None or not email_lower or acc.email_lower != email_lower:
                return False
            if not acc.email_confirmed_at:
                self._accounts[account_id] = replace(acc, email_confirmed_at=at)
            return True

    def identity(self, provider, subject):
        with self._lock:
            r = self._identities.get((provider, subject))
            return dict(r) if r else None

    def identities_of(self, account_id):
        with self._lock:
            return sorted((dict(r) for r in self._identities.values() if r["account_id"] == account_id), key=lambda r: r["provider"])

    def add_identity(self, provider, subject, account_id, email, at):
        with self._lock:
            if (provider, subject) in self._identities or any(r["account_id"] == account_id and r["provider"] == provider for r in self._identities.values()):
                return False
            self._identities[(provider, subject)] = {"provider": provider, "subject": subject, "account_id": account_id, "email": email, "created_at": at}
            return True

    def delete_identity(self, account_id, provider):
        with self._lock:
            keys = [k for k, r in self._identities.items() if r["account_id"] == account_id and r["provider"] == provider]
            for k in keys:
                del self._identities[k]
            return bool(keys)

    def add_email_token(self, token_hash, account_id, purpose, email, created_at, expires_at):
        with self._lock:
            for r in self._tokens.values():
                if r["account_id"] == account_id and r["purpose"] == purpose and not r["used_at"]:
                    r["used_at"] = created_at
            self._tokens[token_hash] = {"token_hash": token_hash, "account_id": account_id, "purpose": purpose, "email": email, "created_at": created_at, "expires_at": expires_at, "used_at": ""}

    def use_email_token(self, token_hash, purpose, at):
        with self._lock:
            r = self._tokens.get(token_hash)
            if r is None or r["purpose"] != purpose or r["used_at"] or r["expires_at"] <= at:
                return None
            r["used_at"] = at
            return dict(r)

    def count_email_tokens(self, account_id, purpose, since):
        with self._lock:
            return sum(1 for r in self._tokens.values() if r["account_id"] == account_id and r["purpose"] == purpose and r["created_at"] >= since)

    def purge_unconfirmed(self, before, account_id=None):
        with self._lock:
            gone = [a.id for a in self._accounts.values() if not a.email_confirmed_at and not a.deleted_at and a.created_at < before and account_id in (None, a.id)]
            for i in gone:
                acc = self._accounts.pop(i)
                self._by_name.pop(acc.username_lower, None)
            ids = set(gone)
            self._sessions = {k: v for k, v in self._sessions.items() if v.account_id not in ids}
            self._tokens = {k: v for k, v in self._tokens.items() if v["account_id"] not in ids}
            self._identities = {k: v for k, v in self._identities.items() if v["account_id"] not in ids}
            return len(gone)

    def maps_of(self, account_id):
        with self._lock:
            return sorted((dict(m) for m in self._maps.values() if m["account_id"] == account_id), key=lambda m: (m["created_at"], int(m["id"][1:])), reverse=True)

    def map_by_id(self, map_id):
        with self._lock:
            m = self._maps.get(map_id)
            return dict(m) if m else None

    def create_map(self, account_id, name, data, at, limit):
        with self._lock:
            if sum(1 for m in self._maps.values() if m["account_id"] == account_id) >= limit:
                return None
            self._m += 1
            m = {"id": f"M{self._m}", "account_id": account_id, "name": name, "data": data, "created_at": at, "updated_at": at}
            self._maps[m["id"]] = m
            return dict(m)

    def update_map(self, account_id, map_id, name, data, at):
        with self._lock:
            m = self._maps.get(map_id)
            if m is None or m["account_id"] != account_id:
                return None
            m.update(name=name, data=data, updated_at=at)
            return dict(m)

    def delete_map(self, account_id, map_id):
        with self._lock:
            m = self._maps.get(map_id)
            if m is None or m["account_id"] != account_id:
                return False
            del self._maps[map_id]
            return True

    def _picture(self, account_id):
        return self._avatars.setdefault(account_id, {"data": "", "blocked": 0, "day": "", "changes": 0})

    def reserve_avatar(self, account_id, day, limit):
        with self._lock:
            row = self._picture(account_id)
            if row["blocked"]:
                return "blocked"
            n = row["changes"] if row["day"] == day else 0
            if n >= limit:
                return "limit"
            row.update(day=day, changes=n + 1)
            return "ok"

    def save_avatar(self, account_id, avatar, data, at):
        with self._lock:
            acc, row = self._accounts.get(account_id), self._avatars.get(account_id)
            if acc is None or acc.deleted_at or row is None or row["blocked"]:
                return False
            row["data"] = data
            self._accounts[account_id] = replace(acc, avatar=avatar)
            return True

    def remove_avatar(self, account_id, avatar=""):
        with self._lock:
            acc = self._accounts.get(account_id)
            if acc is not None and not acc.deleted_at:
                self._accounts[account_id] = replace(acc, avatar=avatar)
            if account_id in self._avatars:
                self._avatars[account_id]["data"] = ""

    def block_avatar(self, account_id, blocked):
        with self._lock:
            self._picture(account_id)["blocked"] = 1 if blocked else 0

    def avatar_data(self, account_id):
        with self._lock:
            acc, row = self._accounts.get(account_id), self._avatars.get(account_id)
            return {"avatar": acc.avatar, "data": row["data"]} if acc and row else None

    def avatars_named(self, names_lower):
        with self._lock:
            got = {n: self._accounts[self._by_name[n]] for n in names_lower if n in self._by_name}
            return {n: (a.id, a.avatar) for n, a in got.items() if a.avatar}

    def take_counter(self, name, limit):
        with self._lock:
            if self._counters.get(name, 0) >= limit:
                return False
            self._counters[name] = self._counters.get(name, 0) + 1
            return True

    def roles_of(self, account_id):
        with self._lock:
            return sorted(r for (a, r), row in self._roles.items() if a == account_id and not row["revoked_at"])

    def role_holders(self):
        with self._lock:
            rows = [{"account_id": a, "role": r, "granted_by": row["granted_by"], "granted_at": row["granted_at"]} for (a, r), row in self._roles.items() if not row["revoked_at"]]
        return sorted(rows, key=lambda x: (x["role"], x["granted_at"], x["account_id"]))

    def grant_role(self, account_id, role, by, at):
        with self._lock:
            row = self._roles.get((account_id, role))
            if row is not None and not row["revoked_at"]:
                return False
            self._roles[(account_id, role)] = {"granted_by": by, "granted_at": at, "revoked_at": "", "revoked_by": ""}
            return True

    def revoke_role(self, account_id, role, by, at):
        with self._lock:
            row = self._roles.get((account_id, role))
            if row is None or row["revoked_at"]:
                return "absent"
            if role == "admin" and sum(1 for (_, r), x in self._roles.items() if r == "admin" and not x["revoked_at"]) <= 1:
                return "last_admin"
            row.update(revoked_at=at, revoked_by=by)
            return "revoked"

    def add_audit(self, at, actor_id, action, target_id, detail):
        with self._lock:
            self._audit.append({"id": len(self._audit) + 1, "at": at, "actor_id": actor_id, "action": action, "target_id": target_id, "detail": detail})

    def audit_log(self, limit=100):
        with self._lock:
            return [dict(x) for x in reversed(self._audit[-limit:])]


SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, id_source TEXT NOT NULL, username TEXT NOT NULL, username_lower TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    recovery_hash TEXT NOT NULL, created_at TEXT NOT NULL, last_login_at TEXT NOT NULL DEFAULT '', bga_elo_seed REAL, rating REAL NOT NULL DEFAULT 0,
    rated_games INTEGER NOT NULL DEFAULT 0, rated_wins INTEGER NOT NULL DEFAULT 0, deleted_at TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL, user_agent TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS rating_history (game_id TEXT NOT NULL, account_id TEXT NOT NULL, seat INTEGER NOT NULL, opponent_id TEXT NOT NULL, result REAL NOT NULL, rating_before REAL NOT NULL,
    rating_after REAL NOT NULL, delta REAL NOT NULL, k INTEGER NOT NULL, at TEXT NOT NULL, PRIMARY KEY (game_id, account_id));
CREATE TABLE IF NOT EXISTS custom_maps (id TEXT PRIMARY KEY, account_id TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS custom_maps_by_account ON custom_maps (account_id);
CREATE TABLE IF NOT EXISTS account_avatars (account_id TEXT PRIMARY KEY, data TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '', blocked INTEGER NOT NULL DEFAULT 0,
    changes_day TEXT NOT NULL DEFAULT '', changes INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS account_tables (account_id TEXT NOT NULL, game_id TEXT NOT NULL, seat INTEGER NOT NULL, opponent_id TEXT NOT NULL DEFAULT '', rated INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'live', result TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, ended_at TEXT NOT NULL DEFAULT '', PRIMARY KEY (account_id, game_id));
CREATE INDEX IF NOT EXISTS account_tables_by_account ON account_tables (account_id, created_at);
CREATE TABLE IF NOT EXISTS account_roles (account_id TEXT NOT NULL, role TEXT NOT NULL, granted_by TEXT NOT NULL, granted_at TEXT NOT NULL, revoked_at TEXT NOT NULL DEFAULT '',
    revoked_by TEXT NOT NULL DEFAULT '', PRIMARY KEY (account_id, role));
CREATE INDEX IF NOT EXISTS account_roles_by_role ON account_roles (role, revoked_at);
CREATE TABLE IF NOT EXISTS auth_identities (provider TEXT NOT NULL, subject TEXT NOT NULL, account_id TEXT NOT NULL, email TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
    PRIMARY KEY (provider, subject));
CREATE UNIQUE INDEX IF NOT EXISTS auth_identities_account ON auth_identities (account_id, provider);
CREATE TABLE IF NOT EXISTS email_tokens (token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL, purpose TEXT NOT NULL, email TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
    used_at TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS email_tokens_account ON email_tokens (account_id, purpose, created_at);
CREATE TABLE IF NOT EXISTS admin_audit (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor_id TEXT NOT NULL, action TEXT NOT NULL, target_id TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '{}');
"""
FIELDS = ("id", "id_source", "username", "username_lower", "password_hash", "recovery_hash", "created_at", "last_login_at", "bga_elo_seed", "rating", "rated_games", "rated_wins", "deleted_at",
          "email", "email_lower", "email_confirmed_at", "avatar")


class SqliteStore:
    def __init__(self, path: str = ":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)
            for col in ("deleted_at", "email", "email_lower", "email_confirmed_at", "avatar"):         # a file made before these columns
                try:
                    self._db.execute(f"ALTER TABLE accounts ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
                except sqlite3.OperationalError:
                    pass
            self._db.execute("CREATE UNIQUE INDEX IF NOT EXISTS accounts_email ON accounts (email_lower) WHERE email_lower != ''")

    @staticmethod
    def _acc(r) -> Account:
        return Account(**{f: r[f] for f in FIELDS})

    def create_account(self, account, bga_id):
        with self._lock:
            try:
                with self._db:                                     # one transaction: the counter and the insert go together
                    if bga_id is None:
                        self._db.execute("INSERT INTO counters (name, value) VALUES ('account_p', 1) ON CONFLICT(name) DO UPDATE SET value = value + 1")
                        new_id = "P%d" % self._db.execute("SELECT value FROM counters WHERE name = 'account_p'").fetchone()[0]
                    else:
                        new_id = bga_id
                        if self._db.execute("SELECT 1 FROM accounts WHERE id = ?", (bga_id,)).fetchone():
                            raise IdTaken(bga_id)
                    acc = replace(account, id=new_id, id_source="bga" if bga_id is not None else "new")
                    self._db.execute(f"INSERT INTO accounts ({', '.join(FIELDS)}) VALUES ({', '.join('?' * len(FIELDS))})", tuple(getattr(acc, f) for f in FIELDS))
                    return acc
            except sqlite3.IntegrityError as e:
                taken = self._db.execute("SELECT 1 FROM accounts WHERE username_lower = ?", (account.username_lower,)).fetchone()     # the name first, as MemoryStore and D1 say
                if "email_lower" in str(e) and not taken:
                    raise EmailTaken(account.email)
                raise UsernameTaken(account.username)

    def by_id(self, account_id):
        with self._lock:
            r = self._db.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        return self._acc(r) if r else None

    def by_username(self, username_lower):
        with self._lock:
            r = self._db.execute("SELECT * FROM accounts WHERE username_lower = ?", (username_lower,)).fetchone()
        return self._acc(r) if r else None

    def held_ids(self, ids):
        if not ids:
            return set()
        with self._lock:
            return {r[0] for r in self._db.execute(f"SELECT id FROM accounts WHERE id IN ({', '.join('?' * len(ids))})", list(ids))}

    def usernames(self, ids):
        if not ids:
            return {}
        with self._lock:
            return {r[0]: r[1] for r in self._db.execute(f"SELECT id, username FROM accounts WHERE id IN ({', '.join('?' * len(ids))})", list(ids))}

    def set_passwords(self, account_id, password_hash, recovery_hash):
        with self._lock, self._db:
            self._db.execute("UPDATE accounts SET password_hash = ?, recovery_hash = ? WHERE id = ?", (password_hash, recovery_hash, account_id))

    def touch_login(self, account_id, at):
        with self._lock, self._db:
            self._db.execute("UPDATE accounts SET last_login_at = ? WHERE id = ?", (at, account_id))

    def add_session(self, s):
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO sessions (token_hash, account_id, created_at, expires_at, user_agent) VALUES (?,?,?,?,?)", (s.token_hash, s.account_id, s.created_at, s.expires_at, s.user_agent))

    def get_session(self, token_hash):
        with self._lock:
            r = self._db.execute("SELECT * FROM sessions WHERE token_hash = ?", (token_hash,)).fetchone()
        return Session(r["token_hash"], r["account_id"], r["created_at"], r["expires_at"], r["user_agent"]) if r else None

    def extend_session(self, token_hash, expires_at):
        with self._lock, self._db:
            self._db.execute("UPDATE sessions SET expires_at = ? WHERE token_hash = ?", (expires_at, token_hash))

    def delete_session(self, token_hash):
        with self._lock, self._db:
            self._db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_sessions_of(self, account_id):
        with self._lock, self._db:
            self._db.execute("DELETE FROM sessions WHERE account_id = ?", (account_id,))

    def ratings_of(self, ids):
        if not ids:
            return {}
        with self._lock:
            return {r[0]: (r[1], r[2], r[3]) for r in self._db.execute(f"SELECT id, rating, rated_games, rated_wins FROM accounts WHERE id IN ({', '.join('?' * len(ids))})", list(ids))}

    def commit_ratings(self, game_id, changes):
        with self._lock, self._db:
            if self._db.execute("SELECT 1 FROM rating_history WHERE game_id = ?", (game_id,)).fetchone():
                return "exists"
            for c in changes:
                r = self._db.execute("SELECT rating FROM accounts WHERE id = ?", (c.account_id,)).fetchone()
                if r is None or r[0] != c.before:
                    return "changed"
            for c in changes:
                self._db.execute("INSERT INTO rating_history (game_id, account_id, seat, opponent_id, result, rating_before, rating_after, delta, k, at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                 (game_id, c.account_id, c.seat, c.opponent_id, c.result, c.before, c.after, c.after - c.before, c.k, c.at))
                self._db.execute("UPDATE accounts SET rating = ?, rated_games = rated_games + 1, rated_wins = rated_wins + ? WHERE id = ?", (c.after, 1 if c.result == 1 else 0, c.account_id))
            return "applied"

    @staticmethod
    def _change(r) -> RatingChange:
        return RatingChange(r["game_id"], r["account_id"], r["seat"], r["opponent_id"], r["result"], r["rating_before"], r["rating_after"], r["at"], r["k"])

    def rating_changes(self, game_id):
        with self._lock:
            return [self._change(r) for r in self._db.execute("SELECT * FROM rating_history WHERE game_id = ? ORDER BY seat", (game_id,))]

    def rating_history(self, account_id, limit=20):
        with self._lock:
            return [self._change(r) for r in self._db.execute("SELECT * FROM rating_history WHERE account_id = ? ORDER BY at DESC LIMIT ?", (account_id, limit))]

    def add_table(self, account_id, game_id, seat, opponent_id, rated, created_at):
        with self._lock:
            self._db.execute("INSERT INTO account_tables (account_id, game_id, seat, opponent_id, rated, created_at) VALUES (?,?,?,?,?,?) ON CONFLICT (account_id, game_id) DO UPDATE SET "
                             "opponent_id = CASE WHEN excluded.opponent_id != '' THEN excluded.opponent_id ELSE opponent_id END", (account_id, game_id, seat, opponent_id or "", 1 if rated else 0, created_at))
            self._db.commit()

    def finish_table(self, game_id, status, ended_at, results):
        with self._lock:
            for (account_id,) in self._db.execute("SELECT account_id FROM account_tables WHERE game_id = ?", (game_id,)).fetchall():
                self._db.execute("UPDATE account_tables SET status = ?, ended_at = ?, result = ? WHERE account_id = ? AND game_id = ?", (status, ended_at, results.get(account_id, ""), account_id, game_id))
            self._db.commit()

    def tables_of(self, account_id, limit=50):
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT game_id, seat, opponent_id, rated, status, result, created_at, ended_at FROM account_tables WHERE account_id = ? ORDER BY created_at DESC LIMIT ?", (account_id, limit))]

    def ratings_board(self, min_games, limit=100):
        with self._lock:
            rows = self._db.execute("SELECT id, username, rating, rated_games, rated_wins FROM accounts WHERE rated_games >= ? AND deleted_at = '' ORDER BY rating DESC, rated_games DESC, id LIMIT ?", (min_games, limit))
            return [dict(r) for r in rows]

    def delete_account(self, account_id, at):
        with self._lock, self._db:
            self._db.execute("UPDATE accounts SET username = 'Deleted player', username_lower = ?, password_hash = '', recovery_hash = '', deleted_at = ?, email = '', email_lower = '', "
                             "email_confirmed_at = '', avatar = '' WHERE id = ?", ("deleted:" + account_id, at, account_id))
            for t in ("sessions", "auth_identities", "email_tokens", "account_avatars"):
                self._db.execute(f"DELETE FROM {t} WHERE account_id = ?", (account_id,))

    def by_email(self, email_lower):
        if not email_lower:
            return None
        with self._lock:
            r = self._db.execute("SELECT * FROM accounts WHERE email_lower = ?", (email_lower,)).fetchone()
        return self._acc(r) if r else None

    def directory_page(self, q, role, sort, descending, page, size):
        column = {"name": "a.username_lower", "elo": "a.rating", "signup": "a.created_at",
                  "lastOnline": "a.last_login_at"}[sort]
        direction = "DESC" if descending else "ASC"
        where = """FROM accounts a WHERE a.deleted_at = ''
    AND (instr(a.username_lower, ?1) > 0 OR instr(lower(a.id), ?1) > 0)
    AND (?2 = '' OR EXISTS (SELECT 1 FROM account_roles r WHERE r.account_id = a.id AND r.revoked_at = '' AND r.role = ?2)
         OR (?2 = 'user' AND NOT EXISTS (SELECT 1 FROM account_roles r WHERE r.account_id = a.id AND r.revoked_at = '')))"""
        with self._lock:
            total = self._db.execute("SELECT COUNT(*) " + where, (q, role)).fetchone()[0]
            rows = self._db.execute(
                """SELECT a.id AS account_id, a.username, a.rating, a.created_at, a.last_login_at,
    a.email_confirmed_at != '' AS confirmed, a.avatar, COALESCE((SELECT v.blocked FROM account_avatars v WHERE v.account_id = a.id), 0) AS avatar_blocked,
    (SELECT group_concat(r.role) FROM account_roles r WHERE r.account_id = a.id AND r.revoked_at = '') AS roles """ + where
                + f" ORDER BY ({column} = ''), {column} {direction}, a.username_lower, a.id LIMIT ?3 OFFSET ?4",
                (q, role, size, page * size),
            ).fetchall()
        return {"accounts": [dict(row) for row in rows], "total": total}

    def search_accounts(self, q, limit):
        if not q:
            return []
        with self._lock:
            rows = self._db.execute(SEARCH_SQL, {"q": q, "n": len(q), "limit": limit}).fetchall()
        return [self._acc(r) for r in rows]

    def set_email(self, account_id, email, email_lower, confirmed_at):
        try:
            with self._lock, self._db:
                self._db.execute("UPDATE accounts SET email = ?, email_lower = ?, email_confirmed_at = ? WHERE id = ?", (email, email_lower, confirmed_at, account_id))
        except sqlite3.IntegrityError:
            raise EmailTaken(email)

    def confirm_email(self, account_id, email_lower, at):
        if not email_lower:
            return False
        with self._lock, self._db:
            self._db.execute("UPDATE accounts SET email_confirmed_at = ? WHERE id = ? AND email_lower = ? AND email_confirmed_at = ''", (at, account_id, email_lower))
            return self._db.execute("SELECT 1 FROM accounts WHERE id = ? AND email_lower = ?", (account_id, email_lower)).fetchone() is not None

    def identity(self, provider, subject):
        with self._lock:
            r = self._db.execute("SELECT * FROM auth_identities WHERE provider = ? AND subject = ?", (provider, subject)).fetchone()
        return dict(r) if r else None

    def identities_of(self, account_id):
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM auth_identities WHERE account_id = ? ORDER BY provider", (account_id,))]

    def add_identity(self, provider, subject, account_id, email, at):
        with self._lock, self._db:
            return self._db.execute("INSERT OR IGNORE INTO auth_identities (provider, subject, account_id, email, created_at) VALUES (?, ?, ?, ?, ?)",
                                    (provider, subject, account_id, email, at)).rowcount > 0

    def delete_identity(self, account_id, provider):
        with self._lock, self._db:
            return self._db.execute("DELETE FROM auth_identities WHERE account_id = ? AND provider = ?", (account_id, provider)).rowcount > 0

    def add_email_token(self, token_hash, account_id, purpose, email, created_at, expires_at):
        with self._lock, self._db:
            self._db.execute("UPDATE email_tokens SET used_at = ? WHERE account_id = ? AND purpose = ? AND used_at = ''", (created_at, account_id, purpose))
            self._db.execute("INSERT INTO email_tokens (token_hash, account_id, purpose, email, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                             (token_hash, account_id, purpose, email, created_at, expires_at))

    def use_email_token(self, token_hash, purpose, at):
        with self._lock, self._db:
            if self._db.execute("UPDATE email_tokens SET used_at = ? WHERE token_hash = ? AND purpose = ? AND used_at = '' AND expires_at > ?", (at, token_hash, purpose, at)).rowcount == 0:
                return None
            return dict(self._db.execute("SELECT * FROM email_tokens WHERE token_hash = ?", (token_hash,)).fetchone())

    def count_email_tokens(self, account_id, purpose, since):
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM email_tokens WHERE account_id = ? AND purpose = ? AND created_at >= ?", (account_id, purpose, since)).fetchone()[0]

    PURGE_WHERE = "email_confirmed_at = '' AND deleted_at = '' AND created_at < ? AND (? IS NULL OR id = ?)"

    def purge_unconfirmed(self, before, account_id=None):
        args = (before, account_id, account_id)
        with self._lock, self._db:
            for t in ("sessions", "auth_identities", "email_tokens"):
                self._db.execute(f"DELETE FROM {t} WHERE account_id IN (SELECT id FROM accounts WHERE {self.PURGE_WHERE})", args)
            return self._db.execute(f"DELETE FROM accounts WHERE {self.PURGE_WHERE}", args).rowcount

    def maps_of(self, account_id):
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM custom_maps WHERE account_id = ? ORDER BY created_at DESC, rowid DESC", (account_id,))]

    def map_by_id(self, map_id):
        with self._lock:
            r = self._db.execute("SELECT * FROM custom_maps WHERE id = ?", (map_id,)).fetchone()
        return dict(r) if r else None

    def create_map(self, account_id, name, data, at, limit):
        with self._lock, self._db:                                  # one transaction: the count, the counter and the insert go together
            if self._db.execute("SELECT COUNT(*) FROM custom_maps WHERE account_id = ?", (account_id,)).fetchone()[0] >= limit:
                return None
            self._db.execute("INSERT INTO counters (name, value) VALUES ('custom_map', 1) ON CONFLICT(name) DO UPDATE SET value = value + 1")
            map_id = "M%d" % self._db.execute("SELECT value FROM counters WHERE name = 'custom_map'").fetchone()[0]
            self._db.execute("INSERT INTO custom_maps (id, account_id, name, data, created_at, updated_at) VALUES (?,?,?,?,?,?)", (map_id, account_id, name, data, at, at))
            return {"id": map_id, "account_id": account_id, "name": name, "data": data, "created_at": at, "updated_at": at}

    def update_map(self, account_id, map_id, name, data, at):
        with self._lock, self._db:
            cur = self._db.execute("UPDATE custom_maps SET name = ?, data = ?, updated_at = ? WHERE id = ? AND account_id = ?", (name, data, at, map_id, account_id))
            if cur.rowcount == 0:
                return None
            return dict(self._db.execute("SELECT * FROM custom_maps WHERE id = ?", (map_id,)).fetchone())

    def delete_map(self, account_id, map_id):
        with self._lock, self._db:
            return self._db.execute("DELETE FROM custom_maps WHERE id = ? AND account_id = ?", (map_id, account_id)).rowcount > 0

    # (the same statements as `avatar.*` and `counter.take` in cloudflare/src/store.ts)
    def reserve_avatar(self, account_id, day, limit):
        with self._lock, self._db:
            if self._db.execute("INSERT INTO account_avatars (account_id, changes_day, changes) VALUES (?1, ?2, 1) ON CONFLICT (account_id) DO UPDATE SET "
                                "changes = CASE WHEN changes_day = excluded.changes_day THEN changes + 1 ELSE 1 END, changes_day = excluded.changes_day "
                                "WHERE blocked = 0 AND (changes_day != excluded.changes_day OR changes < ?3)", (account_id, day, limit)).rowcount > 0:
                return "ok"
            return "blocked" if self._db.execute("SELECT blocked FROM account_avatars WHERE account_id = ?", (account_id,)).fetchone()[0] else "limit"

    def save_avatar(self, account_id, avatar, data, at):
        with self._lock, self._db:
            if self._db.execute("UPDATE account_avatars SET data = ?, updated_at = ? WHERE account_id = ? AND blocked = 0 AND EXISTS (SELECT 1 FROM accounts WHERE id = account_id AND deleted_at = '')",
                                (data, at, account_id)).rowcount == 0:
                return False
            self._db.execute("UPDATE accounts SET avatar = ? WHERE id = ?", (avatar, account_id))
            return True

    def remove_avatar(self, account_id, avatar=""):
        with self._lock, self._db:
            self._db.execute("UPDATE accounts SET avatar = ? WHERE id = ? AND deleted_at = ''", (avatar, account_id))
            self._db.execute("UPDATE account_avatars SET data = '' WHERE account_id = ?", (account_id,))

    def block_avatar(self, account_id, blocked):
        with self._lock, self._db:
            self._db.execute("INSERT INTO account_avatars (account_id, blocked) VALUES (?, ?) ON CONFLICT (account_id) DO UPDATE SET blocked = excluded.blocked", (account_id, 1 if blocked else 0))

    def avatar_data(self, account_id):
        with self._lock:
            r = self._db.execute("SELECT a.avatar, v.data FROM accounts a JOIN account_avatars v ON v.account_id = a.id WHERE a.id = ?", (account_id,)).fetchone()
        return dict(r) if r else None

    def avatars_named(self, names_lower):
        if not names_lower:
            return {}
        with self._lock:
            return {r[0]: (r[1], r[2]) for r in self._db.execute(f"SELECT username_lower, id, avatar FROM accounts WHERE avatar != '' AND username_lower IN ({', '.join('?' * len(names_lower))})", list(names_lower))}

    def take_counter(self, name, limit):
        with self._lock, self._db:
            if limit < 1:
                return False
            return self._db.execute("INSERT INTO counters (name, value) VALUES (?, 1) ON CONFLICT (name) DO UPDATE SET value = value + 1 WHERE value < ?", (name, limit)).rowcount > 0

    def roles_of(self, account_id):
        with self._lock:
            return [r[0] for r in self._db.execute("SELECT role FROM account_roles WHERE account_id = ? AND revoked_at = '' ORDER BY role", (account_id,))]

    def role_holders(self):
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT account_id, role, granted_by, granted_at FROM account_roles WHERE revoked_at = '' ORDER BY role, granted_at, account_id")]

    def grant_role(self, account_id, role, by, at):
        with self._lock, self._db:
            cur = self._db.execute("INSERT INTO account_roles (account_id, role, granted_by, granted_at) VALUES (?, ?, ?, ?) ON CONFLICT (account_id, role) DO UPDATE SET "
                                   "granted_by = excluded.granted_by, granted_at = excluded.granted_at, revoked_at = '', revoked_by = '' WHERE revoked_at != ''", (account_id, role, by, at))
            return cur.rowcount > 0

    def revoke_role(self, account_id, role, by, at):
        with self._lock, self._db:                                  # one statement: the count of admins is read where the row is changed
            cur = self._db.execute("UPDATE account_roles SET revoked_at = ?, revoked_by = ? WHERE account_id = ? AND role = ? AND revoked_at = '' AND "
                                   "(role != 'admin' OR (SELECT COUNT(*) FROM account_roles WHERE role = 'admin' AND revoked_at = '') > 1)", (at, by, account_id, role))
            if cur.rowcount:
                return "revoked"
            held = self._db.execute("SELECT 1 FROM account_roles WHERE account_id = ? AND role = ? AND revoked_at = ''", (account_id, role)).fetchone()
            return "last_admin" if held else "absent"

    def add_audit(self, at, actor_id, action, target_id, detail):
        with self._lock, self._db:
            self._db.execute("INSERT INTO admin_audit (at, actor_id, action, target_id, detail) VALUES (?, ?, ?, ?, ?)", (at, actor_id, action, target_id, detail))

    def audit_log(self, limit=100):
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT id, at, actor_id, action, target_id, detail FROM admin_audit ORDER BY id DESC LIMIT ?", (limit,))]
