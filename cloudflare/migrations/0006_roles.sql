-- Account roles (docs/casting_plan.md, section 3): `admin` and `caster`. One row per account and role; a revoked role keeps its row with `revoked_at` set, a new grant clears it.
-- The first admin is written with `scripts/grant_role.py` (wrangler d1 execute): no web route grants a role by secret.
CREATE TABLE account_roles (
    account_id TEXT NOT NULL,
    role TEXT NOT NULL,
    granted_by TEXT NOT NULL,
    granted_at TEXT NOT NULL,
    revoked_at TEXT NOT NULL DEFAULT '',
    revoked_by TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (account_id, role)
);
CREATE INDEX account_roles_by_role ON account_roles (role, revoked_at);

-- What the admins did (role grants and revocations now; matches and caster approvals later): newest first in the admin page.
CREATE TABLE admin_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target_id TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX admin_audit_by_at ON admin_audit (at);
