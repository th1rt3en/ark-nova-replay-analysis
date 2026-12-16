"""Deletes the accounts made before email accounts (docs/email_sso_plan.md, D7: "delete existing accounts. Those are test accounts anyway", owner 2026-12-15).

An account without a confirmed email can no longer log in (D4), so these accounts are dead weight. They are deleted for good, with their sessions, ratings history,
tables, saved maps and roles. Run it after migration 0009 is applied (it adds `email_confirmed_at`).

    python scripts/delete_legacy_accounts.py dev            # lists them (nothing is changed)
    python scripts/delete_legacy_accounts.py dev --yes      # deletes them
    python scripts/delete_legacy_accounts.py prod --yes

Needs node (wrangler) and the Cloudflare API token in cloudflare/.env.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CF = ROOT / "cloudflare"
DBS = {"dev": ("ark-nova-accounts-dev", "wrangler.dev.jsonc"), "prod": ("ark-nova-accounts", "wrangler.jsonc")}
LEGACY = "SELECT id FROM accounts WHERE email_confirmed_at = '' AND deleted_at = ''"
TABLES = [("sessions", "account_id"), ("rating_history", "account_id"), ("account_tables", "account_id"), ("custom_maps", "account_id"), ("account_roles", "account_id"),
          ("auth_identities", "account_id"), ("email_tokens", "account_id")]


def env_with_token() -> dict:
    env = dict(os.environ)
    for line in (CF / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env.setdefault(k.strip(), v.strip())
    env["PATH"] = r"C:\Program Files\nodejs" + os.pathsep + env.get("PATH", "")
    return env


def d1(db: str, config: str, sql: str) -> list[dict]:
    out = subprocess.run(["npx", "wrangler", "d1", "execute", db, "--remote", "--json", "--command", sql, "-c", config], cwd=CF, env=env_with_token(),
                         capture_output=True, text=True, shell=os.name == "nt")
    text = out.stdout[out.stdout.find("["):] if "[" in out.stdout else ""
    if out.returncode != 0 or not text:
        raise RuntimeError((out.stdout + out.stderr)[-800:])
    return json.loads(text)[0]["results"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("env", choices=sorted(DBS))
    ap.add_argument("--yes", action="store_true", help="delete (without it the accounts are only listed)")
    a = ap.parse_args()
    db, config = DBS[a.env]
    rows = d1(db, config, f"SELECT id, username, created_at, rated_games FROM accounts WHERE id IN ({LEGACY}) ORDER BY created_at")
    print(f"{len(rows)} account(s) without a confirmed email in {db}:")
    for r in rows:
        print(f"  {r['id']:>10}  {r['username']:<24} made {r['created_at'][:10]}  rated games {r['rated_games']}")
    if not rows or not a.yes:
        return 0
    for table, col in TABLES:
        try:
            d1(db, config, f"DELETE FROM {table} WHERE {col} IN ({LEGACY})")
        except RuntimeError as e:
            if "no such table" not in str(e):
                raise
    d1(db, config, f"DELETE FROM accounts WHERE id IN ({LEGACY})")
    print(f"deleted; {len(d1(db, config, LEGACY))} left")
    return 0


if __name__ == "__main__":
    sys.exit(main())
