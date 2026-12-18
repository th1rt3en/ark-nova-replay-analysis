"""Imports the tournaments played on BGA before the site (Emu Cup S1-S4, Ostrich Owlympics 2024-2026, Snark Nova S1-S7) from the organizers' sheets as archived,
finished tournaments (`ark_nova.tournaments.archive`, docs/tournament_bga_play.md).

    python scripts/import_tournament_archive.py --sheets DIR [--download] [--dry-run] [--only emu-s2 ostrich-2025-03 ...] (--sqlite FILE | --d1)

--download fetches the public sheets into DIR first (else DIR holds the xlsx files). --sqlite writes into a SQLite file of the tournament documents (the dev server's
`build/accounts_dev.sqlite`); --d1 writes through the Worker (LIVE_KEEPER_URL and INTERNAL_SECRET in the environment, like Cloud Run). An edition already imported (same
key) is skipped. --dry-run parses and builds everything and writes nothing. Run the parse with `python -I` on downloaded files (they are untrusted input).
"""
import argparse
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import tournament_sheets  # noqa: E402
from ark_nova.tournaments import archive  # noqa: E402


def store_of(args):
    if args.sqlite:
        from ark_nova.tournaments.store import SqliteDocs
        return SqliteDocs(args.sqlite)
    if args.d1:
        from ark_nova.storeclient import StoreClient
        from ark_nova.tournaments.d1 import D1Docs
        url, secret = os.environ.get("LIVE_KEEPER_URL"), os.environ.get("INTERNAL_SECRET")
        if not url or not secret:
            sys.exit("--d1 needs LIVE_KEEPER_URL and INTERNAL_SECRET")
        return D1Docs(StoreClient(url, secret, timeout=60))
    from ark_nova.tournaments.store import MemoryDocs
    return MemoryDocs()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheets", required=True)
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--sqlite")
    ap.add_argument("--d1", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf8")
    if args.download:
        tournament_sheets.download(args.sheets)
    parsed = tournament_sheets.parse(args.sheets)
    print(tournament_sheets.summary(parsed))
    store = store_of(args)
    done = {} if args.dry_run else archive.existing(store)
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    counter = {}

    def fake_ids(kind, n):
        counter[kind] = counter.get(kind, 0) + n
        return [f"{kind}{i}" for i in range(counter[kind] - n + 1, counter[kind] + 1)]
    total = 0
    for ed in parsed["editions"]:
        if args.only and ed["key"] not in args.only:
            continue
        if ed["key"] in done:
            print(f"skip {ed['key']}: imported already as {done[ed['key']]}")
            continue
        docs = archive.build(ed, fake_ids if args.dry_run else store.reserve, at)
        total += len(docs)
        if args.dry_run:
            print(f"{ed['key']}: {len(docs)} documents (dry run)")
            continue
        archive.write(docs, store, at)
        print(f"{ed['key']}: {archive.edition_name(ed)} = {docs[0][1]} ({len(docs)} documents)")
    print(f"{total} documents")


if __name__ == "__main__":
    main()
