"""Account roles (docs/casting_plan.md, section 3): `admin` (roles, tournaments, matches, caster approvals) and `caster` (registers to cast tournament matches).

The store keeps the roles (`account_roles`) and the admins' audit log (`admin_audit`); this service holds the rules:
- only an admin grants or revokes a role, and only by the routes of `api/admin.py` (the first admin is written by `scripts/grant_role.py`, never by a web route);
- the last admin cannot be revoked (checked by the store in the same step as the change);
- a deleted account holds no role;
- every grant and revocation goes to the audit log, and every admin is told of it (`notify`), so one admin cannot quietly make a caster (security review S1).
"""
import json
from datetime import datetime, timezone
from typing import Callable, Optional

from ark_nova.accounts.service import AccountError, avatar_url, lookup_name
from ark_nova.accounts.store import Account, AccountStore

ROLES = ("admin", "caster")
FORBIDDEN = AccountError(403, "forbidden", "You may not do that.")                  # (one plain refusal: it does not say which check failed)


class RoleService:
    def __init__(self, store: AccountStore, clock: Optional[Callable[[], datetime]] = None, notify: Optional[Callable[[str, dict], None]] = None):
        self.store = store
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.notify = notify                                                         # (account id, notice) -> None: the one-shot notices of the pages, when they exist
        self.revoke_hooks: list[Callable[[Account, str], None]] = []                 # called with (account, role) after a revocation (the casting closes the caster sockets)

    def roles_of(self, acc: Optional[Account]) -> list[str]:
        if acc is None or acc.deleted_at:
            return []
        return [r for r in self.store.roles_of(acc.id) if r in ROLES]

    def has(self, acc: Optional[Account], role: str) -> bool:
        return role in self.roles_of(acc)

    def require(self, acc: Optional[Account], role: str) -> Account:
        """The account, when it holds the role; 401 without a login, the plain 403 otherwise."""
        if acc is None:
            raise AccountError(401, "login_needed", "Log in first.")
        if not self.has(acc, role):
            raise FORBIDDEN
        return acc

    def _target(self, who) -> Account:
        acc = None
        if isinstance(who, str) and who.strip():
            acc = self.store.by_id(who.strip()) or self.store.by_username(lookup_name(who))
        if acc is None or acc.deleted_at:
            raise AccountError(404, "no_account", "No such account.")
        return acc

    @staticmethod
    def _role(role) -> str:
        if role not in ROLES:
            raise AccountError(422, "bad_role", "The role must be admin or caster.")
        return role

    def _log(self, actor_id: str, action: str, target: Account, role: str, at: str) -> None:
        self.store.add_audit(at, actor_id, action, target.id, json.dumps({"role": role, "username": target.username}, separators=(",", ":")))
        if self.notify is None:
            return
        actor = self.store.by_id(actor_id)
        for h in self.store.role_holders():
            if h["role"] == "admin":
                try:
                    self.notify(h["account_id"], {"type": "role_" + action, "role": role, "account": target.username, "by": actor.username if actor else actor_id,
                                                  "message": f"{actor.username if actor else actor_id} {'granted' if action == 'grant' else 'revoked'} the {role} role "
                                                             f"{'to' if action == 'grant' else 'of'} {target.username}."})
                except Exception:                                                    # noqa: BLE001  (a notice that cannot be sent does not undo the change: the audit log has it)
                    pass

    def grant(self, actor: Optional[Account], who, role) -> dict:
        self.require(actor, "admin")
        role, target = self._role(role), self._target(who)
        at = self.clock().isoformat()
        if not self.store.grant_role(target.id, role, actor.id, at):
            return {"status": "held", "account_id": target.id, "role": role}
        self._log(actor.id, "grant", target, role, at)
        return {"status": "granted", "account_id": target.id, "role": role}

    def revoke(self, actor: Optional[Account], who, role) -> dict:
        self.require(actor, "admin")
        role, target = self._role(role), self._target(who)
        at = self.clock().isoformat()
        out = self.store.revoke_role(target.id, role, actor.id, at)
        if out == "last_admin":
            raise AccountError(409, "last_admin", "The last admin cannot lose the role.")
        if out == "revoked":
            self._log(actor.id, "revoke", target, role, at)
            for hook in self.revoke_hooks:
                try:
                    hook(target, role)
                except Exception:                                                    # noqa: BLE001 (the role is gone either way: the caster's ticket cannot be renewed)
                    pass
        return {"status": out, "account_id": target.id, "role": role}

    def listing(self, actor: Optional[Account]) -> list[dict]:
        """The holders of every role, with their usernames (admins only)."""
        self.require(actor, "admin")
        rows = self.store.role_holders()
        names = self.store.usernames(sorted({r["account_id"] for r in rows} | {r["granted_by"] for r in rows}))
        return [{**r, "username": names.get(r["account_id"], r["account_id"]), "granted_by_name": names.get(r["granted_by"], r["granted_by"])} for r in rows]

    def directory(self, actor: Optional[Account], q: str, role: str, sort: str, descending: bool, page: int) -> dict:
        self.require(actor, "admin")
        if sort not in {"name", "elo", "signup", "lastOnline"} or role not in {"", "user", "caster", "admin"}:
            raise AccountError(422, "bad_directory_filter", "Choose a valid role and sort order.")
        result = self.store.directory_page(lookup_name(q)[:40], role, sort, descending, max(0, min(page, 100000)), 20)
        for row in result["accounts"]:
            row["roles"] = sorted((row["roles"] or "").split(",")) if row["roles"] else []
            row["avatar_url"] = avatar_url(row["account_id"], row.pop("avatar", ""))
        return result

    def search(self, actor: Optional[Account], q, limit: int = 10) -> list[dict]:
        """The accounts an admin can pick in the Roles tab as they type: {account_id, username, roles} (admins only; at least one character)."""
        self.require(actor, "admin")
        key = lookup_name(q)[:40]
        if not key:
            return []
        accs = self.store.search_accounts(key, max(1, min(25, int(limit))))
        held: dict[str, list[str]] = {}
        for r in self.store.role_holders():
            held.setdefault(r["account_id"], []).append(r["role"])
        return [{"account_id": a.id, "username": a.username, "roles": sorted(held.get(a.id, []))} for a in accs]

    def audit(self, actor: Optional[Account], limit: int = 100) -> list[dict]:
        self.require(actor, "admin")
        rows = self.store.audit_log(max(1, min(500, int(limit))))
        names = self.store.usernames(sorted({r["actor_id"] for r in rows}))
        out = []
        for r in rows:
            try:
                detail = json.loads(r["detail"] or "{}")
            except ValueError:
                detail = {}
            out.append({**r, "detail": detail, "actor": names.get(r["actor_id"], r["actor_id"])})
        return out
