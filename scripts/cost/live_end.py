import random, time
from ark_nova.live import archive as arch, registry as reg
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService
for seed in (4, 9):
    keeper, a, r = FakeKeeper(), arch.FakeArchive(), reg.FakeRegistry()
    svc = LiveService(keeper, engine_version="bench", registry=r, archive=a)
    g = svc.create(tail_seed=seed, time_control={"speed": "normal"}); gid, toks = g["game_id"], g["tokens"]
    for i, t in enumerate(toks): svc.join(gid, t, f"P{i}")
    rng = random.Random(seed); n = 0; walls = []
    while True:
        vs = [svc.view(gid, t) for t in toks]; mv = [(t, v) for t, v in zip(toks, vs) if v.get("decision")]
        if not mv: break
        t, v = rng.choice(mv); act = rng.choice([x for x in v["decision"]["actions"] if x["kind"] not in ("concede", "undo_last", "restart_turn")] or v["decision"]["actions"])
        t0 = time.perf_counter(); svc.preview(gid, t, v["version"], act); svc.move(gid, t, v["version"], act); walls.append(time.perf_counter() - t0); n += 1
        if svc._cache[gid].status != "playing": break
        if n >= 560: break
    t0 = time.perf_counter(); svc.concede(gid, toks[0]); end = time.perf_counter() - t0
    size = sum(len(b) for b in a.files.values())
    print(f"seed {seed}: {n} moves, turn {svc._cache.get(gid).state.turn if gid in svc._cache else '?'}, move+preview mean {sum(walls)/n*1000:.1f} ms, last 100 mean {sum(walls[-100:])/100*1000:.1f} ms; concede+wrap-up {end*1000:.0f} ms; archive {size/1024:.0f} KB gz; registry rows {len(getattr(r, 'events', getattr(r, 'rows', [])))}")
