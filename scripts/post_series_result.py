"""Posts the result of one finished series of the local site to Discord, now: python scripts/post_series_result.py O270121
Asks for the webhook's address unless DISCORD_RESULTS_WEBHOOK has it; the address is not stored. The series is marked as posted, so the site does not post it again."""
import os
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ark_nova.accounts.store import SqliteStore                             # noqa: E402
from ark_nova.tournaments import discord                                    # noqa: E402
from ark_nova.tournaments.service import MatchService                       # noqa: E402
from ark_nova.tournaments.store import SqliteDocs                           # noqa: E402


def ask() -> str:
    print("Paste the webhook address and press Enter:", flush=True)          # (no hidden input: it does not work in Git Bash)
    return input()


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    db = str(ROOT / "build" / "accounts_dev.sqlite")
    m = MatchService(SqliteDocs(db), SqliteStore(db), types.SimpleNamespace(has=lambda *a: False))
    hit = [d for d, _ in m.docs.list("series", status="finished", limit=5000)
           if sys.argv[1] in (d["id"], d.get("code")) and m._get("tournament", d["tournament_id"])[0].get("discord")]
    text = discord.message(m.series_view(hit[0]["id"])) if hit else None
    if not text:
        print(f"{sys.argv[1]}: no finished series with this ID whose games were all played.")
        return 1
    if hit[0].get("posted"):
        print(f"{sys.argv[1]} was posted already.")
        return 1
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(text + "\n")
    hook = os.environ.get("DISCORD_RESULTS_WEBHOOK") or ask()
    if not hook.strip().startswith("https://discord.com/api/webhooks/"):
        print("That is not a Discord webhook address. Nothing was sent.")
        return 1
    if not discord.post(hook.strip(), text):
        print("Discord did not take the message.")
        return 1
    m._update("series", hit[0]["id"], lambda x: {**x, "posted": datetime.now(timezone.utc).isoformat()})
    print("Sent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
