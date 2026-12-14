"""Grants or revokes an account role straight in the database (docs/casting_plan.md, section 3): the way the first admin is made. There is no web route that grants a role
by a secret (security review S2): this needs the Cloudflare account (D1) or the dev server's file (SQLite).

    python scripts/grant_role.py --d1 dev  --username Alice --role admin            (the develop database, ark-nova-accounts-dev)
    python scripts/grant_role.py --d1 prod --username Alice --role admin            (production; asks for "yes")
    python scripts/grant_role.py --sqlite build/accounts_dev.sqlite --username Alice --role caster
    ... --revoke                                                                       (the last admin keeps the role)

The account is named by `--username` or `--account` (its id). The change is written to the admins' audit log with the actor "script". Needs node (npx wrangler) for --d1.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ark_nova.accounts.roles import ROLES                                  # noqa: E402
from ark_nova.accounts.service import lookup_name                          # noqa: E402

D1 = {"dev": ("ark-nova-accounts-dev", "wrangler.dev.jsonc"), "prod": ("ark-nova-accounts", "wrangler.jsonc")}
ACCOUNT_ID = re.compile(r"^(\d{1,12}|P\d{1,9})$")
SAFE_NAME = re.compile(r"^[\w .\-]{3,24}$")                                # (what a username may hold, after lookup_name: no quote can reach the SQL)


def literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def d1_sql(role: str, where: str, at: str, revoke: bool) -> str:
    target = f"(SELECT id FROM accounts WHERE {where} AND deleted_at = '')"
    if revoke:
        change = (f"UPDATE account_roles SET revoked_at = {literal(at)}, revoked_by = 'script' WHERE account_id = {target} AND role = {literal(role)} AND revoked_at = '' AND "
                  "(role != 'admin' OR (SELECT COUNT(*) FROM account_roles WHERE role = 'admin' AND revoked_at = '') > 1);")
        action = "revoke"
    else:
        change = (f"INSERT INTO account_roles (account_id, role, granted_by, granted_at) SELECT id, {literal(role)}, 'script', {literal(at)} FROM accounts WHERE {where} AND deleted_at = '' "
                  "ON CONFLICT (account_id, role) DO UPDATE SET granted_by = excluded.granted_by, granted_at = excluded.granted_at, revoked_at = '', revoked_by = '' WHERE revoked_at != '';")
        action = "grant"
    audit = (f"INSERT INTO admin_audit (at, actor_id, action, target_id, detail) SELECT {literal(at)}, 'script', {literal(action)}, id, "
             f"json_object('role', {literal(role)}, 'username', username) FROM accounts WHERE {where} AND changes() > 0;")
    show = f"SELECT a.id, a.username, r.role, r.granted_at, r.revoked_at FROM accounts a LEFT JOIN account_roles r ON r.account_id = a.id WHERE {where.replace('id =', 'a.id =').replace('username_lower =', 'a.username_lower =')};"
    return " ".join([change, audit, show])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    where_to = ap.add_mutually_exclusive_group(required=True)
    where_to.add_argument("--d1", choices=sorted(D1))
    where_to.add_argument("--sqlite", help="the SQLite file of the dev server (ACCOUNTS_DB)")
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--username")
    who.add_argument("--account", help="the account id (a BGA id or P<n>)")
    ap.add_argument("--role", required=True, choices=ROLES)
    ap.add_argument("--revoke", action="store_true")
    ap.add_argument("--yes", action="store_true", help="do not ask before changing production")
    a = ap.parse_args()
    at = datetime.now(timezone.utc).isoformat()

    if a.account is not None and not ACCOUNT_ID.match(a.account):
        ap.error("--account must be a BGA id or P<n>")
    name = lookup_name(a.username) if a.username is not None else None
    if name is not None and not SAFE_NAME.match(name):
        ap.error("that is not a username")

    if a.sqlite:
        from ark_nova.accounts.store import SqliteStore
        store = SqliteStore(a.sqlite)
        acc = store.by_id(a.account) if a.account else store.by_username(name)
        if acc is None or acc.deleted_at:
            print("no such account", file=sys.stderr)
            return 1
        if a.revoke:
            out = store.revoke_role(acc.id, a.role, "script", at)
        else:
            out = "granted" if store.grant_role(acc.id, a.role, "script", at) else "held"
        if out in ("granted", "revoked"):
            store.add_audit(at, "script", "revoke" if a.revoke else "grant", acc.id, json.dumps({"role": a.role, "username": acc.username}))
        print(f"{acc.username} ({acc.id}): {a.role} {out}; roles now {store.roles_of(acc.id)}")
        return 0 if out in ("granted", "revoked", "held", "absent") else 1

    db, config = D1[a.d1]
    if a.d1 == "prod" and not a.yes and input(f"{'Revoke' if a.revoke else 'Grant'} {a.role} for {a.username or a.account} on PRODUCTION? Type yes: ").strip() != "yes":
        print("nothing changed")
        return 1
    where = f"id = {literal(a.account)}" if a.account else f"username_lower = {literal(name)}"
    cmd = ["npx", "wrangler", "d1", "execute", db, "--remote", "--config", config, "--command", d1_sql(a.role, where, at, a.revoke)]
    return subprocess.call(cmd, cwd=ROOT / "cloudflare", shell=os.name == "nt")


if __name__ == "__main__":
    raise SystemExit(main())
