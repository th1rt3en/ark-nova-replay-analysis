"""The tournament documents in Cloudflare D1, through the Worker (`cloudflare/src/store.ts`, operations `tdoc.*`). Same interface as `MemoryDocs` / `SqliteDocs`."""
import json

from ark_nova.storeclient import StoreClient


class D1Docs:
    def __init__(self, client: StoreClient):
        self.c = client

    def next_id(self, kind):
        return self.c.call("tdoc.next_id", {"kind": kind})                         # (not retried: a repeat would skip a number, which is harmless but untidy)

    def get(self, kind, doc_id):
        r = self.c.call("tdoc.get", {"kind": kind, "id": doc_id}, retry=True)
        return (json.loads(r["data"]), r["version"]) if r else None

    def put(self, kind, doc_id, doc, expected, at):
        return self.c.call("tdoc.put", {"kind": kind, "id": doc_id, "data": json.dumps(doc), "expected": expected, "at": at,
                                         "tournament_id": str(doc.get("tournament_id") or ""), "account_a": str(doc.get("account_a") or ""), "account_b": str(doc.get("account_b") or ""),
                                         "status": str(doc.get("status") or ""), "ref_id": str(doc.get("ref_id") or "")}, retry=True)       # (a repeat after a lost answer finds the version moved: None, and the caller reads again)

    def list(self, kind, tournament_id=None, account=None, limit=500, ref_id=None, status=None):
        rows = self.c.call("tdoc.list", {"kind": kind, "tournament_id": tournament_id, "account": account, "limit": limit, "ref_id": ref_id, "status": status}, retry=True)
        return [(json.loads(r["data"]), r["version"]) for r in rows]
