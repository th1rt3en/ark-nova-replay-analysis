import json, random, gzip
from ark_nova.live import fake
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService
sizes = []
orig = FakeKeeper.append
def app(self, table_id, expected_version, request_id, action, step, views, snapshot=None, status=None, end_reason=None, registry_event=None):
    body = {"expected_version": expected_version, "request_id": request_id, "action": action, "step": step, "views": views, "snapshot": {"state": snapshot} if snapshot is not None else None}
    b = json.dumps(body, separators=(",", ":")).encode(); sizes.append((len(b), len(gzip.compress(b))))
    return orig(self, table_id, expected_version, request_id, action, step, views, snapshot, status, end_reason, registry_event)
FakeKeeper.append = app
keeper = FakeKeeper(); svc = LiveService(keeper, engine_version="bench")
g = svc.create(tail_seed=4, time_control={"speed": "normal"}); gid, toks = g["game_id"], g["tokens"]
for i, t in enumerate(toks): svc.join(gid, t, f"P{i}")
rng = random.Random(4)
for n in range(560):
    vs = [svc.view(gid, t) for t in toks]; mv = [(t, v) for t, v in zip(toks, vs) if v.get("decision")]
    if not mv: break
    t, v = rng.choice(mv); act = rng.choice([x for x in v["decision"]["actions"] if x["kind"] not in ("concede", "undo_last", "restart_turn")] or v["decision"]["actions"])
    svc.move(gid, t, v["version"], act)
raw = sum(s[0] for s in sizes); gz = sum(s[1] for s in sizes)
print(f"{len(sizes)} appends: mean {raw/len(sizes)/1024:.0f} KB raw ({gz/len(sizes)/1024:.1f} KB if gzipped), max {max(s[0] for s in sizes)/1024:.0f} KB; game total {raw/1e6:.0f} MB raw, {gz/1e6:.1f} MB gzipped")
