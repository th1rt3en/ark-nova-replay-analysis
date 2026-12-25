"""Creates a prepared tournament once, from its file in data_manual/tournaments/ (players by name, stages, the drawn series and their games, results so far).

    python scripts/create_tournament.py data_manual/tournaments/o2701.json [--dry-run] (--sqlite FILE | --d1)

--sqlite writes into a SQLite file of the tournament documents; --d1 writes through the Worker (LIVE_KEEPER_URL and INTERNAL_SECRET in the environment, like Cloud Run).
The tournament keeps its id, everything else gets new ids. A tournament that exists already is left alone. All documents go in one write (one transaction in SQLite and
in D1), the tournament last: a run that breaks off leaves nothing behind. --dry-run checks and counts, and writes nothing.
"""
import argparse
import json
import os
import re
import secrets
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from ark_nova.tournaments.archive import BY  # noqa: E402
from ark_nova.tournaments.standings import TABLE_TYPES  # noqa: E402

PARTS = (("stage", "stages"), ("entrant", "entrants"), ("match", "matches"), ("series", "series"))      # (kind, its list in the file), in the order they are written
MAX_DOCS = 500                                                              # (what the Worker takes in one write: cloudflare/src/store.ts, tdoc.put_new_many)
OLD_ID = re.compile(r"~?(TG|TE|TS|TM)\d+")


def store_of(args):
    if args.sqlite:
        from ark_nova.tournaments.store import SqliteDocs
        return SqliteDocs(args.sqlite)
    from ark_nova.storeclient import StoreClient
    from ark_nova.tournaments.d1 import D1Docs
    url, secret = os.environ.get("LIVE_KEEPER_URL"), os.environ.get("INTERNAL_SECRET")
    if not url or not secret:
        sys.exit("--d1 needs LIVE_KEEPER_URL and INTERNAL_SECRET")
    return D1Docs(StoreClient(url, secret, timeout=60))


def renamed(x, ids: dict):
    """The document with every old id replaced, keys and values, also as a player entered by name ("~TE4"). An id that is not in the file is an error."""
    if isinstance(x, dict):
        return {renamed(k, ids): renamed(v, ids) for k, v in x.items()}
    if isinstance(x, list):
        return [renamed(v, ids) for v in x]
    if isinstance(x, str) and OLD_ID.fullmatch(x):
        return "~" + ids[x[1:]] if x.startswith("~") else ids[x]
    return x


def build(data: dict, reserve) -> list:
    """[(kind, id, document)], the tournament last. `reserve(kind, n)` gives n new ids."""
    ids = {}
    for kind, part in PARTS:
        ids.update(zip((d["id"] for d in data[part]), reserve(kind, len(data[part])), strict=True))
    docs = []
    for kind, part in PARTS:
        for d in data[part]:
            d = {**renamed(d, ids), "created_by": BY}
            if kind == "entrant":
                d["added_by"] = d.pop("created_by")
            if kind == "stage" and d.get("draw"):                          # (the coin decides a tie at the end of the stage: secret, so not in the file)
                d["draw"] = {**d["draw"], "by": BY, **({"coin": secrets.randbits(64)} if d["type"] in TABLE_TYPES else {})}
            if kind == "series" and d.get("mapstate") and d["mapstate"].get("white") is None:      # (secret as well until the games are played)
                d["mapstate"]["white"] = "ab"[secrets.randbelow(2)]
            docs.append((kind, d["id"], d))
    t = {**renamed(data["tournament"], ids), "created_by": BY}
    return [*docs, ("tournament", t["id"], t)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--dry-run", action="store_true")
    to = ap.add_mutually_exclusive_group(required=True)
    to.add_argument("--sqlite")
    to.add_argument("--d1", action="store_true")
    args = ap.parse_args()
    with open(args.file, encoding="utf-8") as f:
        data = json.load(f)
    t = data["tournament"]
    store = store_of(args)
    if store.get("tournament", t["id"]) is not None:
        print(f"{t['id']} exists already: nothing written.")
        return 0
    left = [kind for kind, _ in PARTS if store.list(kind, tournament_id=t["id"], limit=1)]
    if left:
        print(f"There are documents of {t['id']} without the tournament itself ({', '.join(left)}): remove them first. Nothing written.")
        return 1
    n = 1 + sum(len(data[part]) for _, part in PARTS)
    if n > MAX_DOCS:
        print(f"{n} documents: more than the {MAX_DOCS} of one write. Nothing written.")
        return 1
    if args.dry_run:
        build(data, lambda kind, k: [f"{kind}{i}" for i in range(k)])
        print(f"{t['id']} {t['name']}: {n} documents (dry run, nothing written).")
        return 0
    store.put_new_many(build(data, store.reserve), datetime.now(timezone.utc).isoformat(timespec="seconds"))
    print(f"{t['id']} {t['name']}: {n} documents written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
