import random, statistics, sys, time, tracemalloc, pickle
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService
from ark_nova.engine.state import Phase

def run(seed, max_moves=2000, mw=False):
    keeper = FakeKeeper(); svc = LiveService(keeper, engine_version="bench")
    g = svc.create(tail_seed=seed, marine_worlds=mw, time_control={"speed": "normal"})
    gid, toks = g["game_id"], g["tokens"]
    for i, t in enumerate(toks): svc.join(gid, t, f"P{i}")
    rng = random.Random(seed); mv, pv, vw = [], [], []
    for _ in range(max_moves):
        t0 = time.perf_counter(); views = [svc.view(gid, t) for t in toks]; vw.append((time.perf_counter() - t0) / 2)
        movers = [(t, v) for t, v in zip(toks, views) if v.get("decision")]
        if not movers: break
        t, v = rng.choice(movers)
        acts = [a for a in v["decision"]["actions"] if a["kind"] not in ("undo_last", "restart_turn", "concede")] or v["decision"]["actions"]
        a = rng.choice(acts)
        t0 = time.perf_counter(); svc.preview(gid, t, v["version"], a); pv.append(time.perf_counter() - t0)
        t0 = time.perf_counter(); svc.move(gid, t, v["version"], a); mv.append(time.perf_counter() - t0)
        if svc._cache[gid].status != "playing": break
    c = svc._cache[gid]
    t0 = time.perf_counter(); svc._load(gid, fresh=True); cold = time.perf_counter() - t0
    t0 = time.perf_counter(); svc._replay_from_start(gid, keeper.state(gid)["config"]); full = time.perf_counter() - t0
    size = len(pickle.dumps(c.state))
    return mv, pv, vw, cold, full, size, c.state.turn, c.status, len(mv)

allm, allp, allv = [], [], []
for seed in (1, 2, 3):
    mv, pv, vw, cold, full, size, turn, status, n = run(seed)
    allm += mv; allp += pv; allv += vw
    print(f"game {seed}: {n} moves, turn {turn}, {status}; cold load {cold*1000:.0f} ms, full replay {full*1000:.0f} ms, state {size/1024:.0f} KB pickled")
q = lambda xs, p: sorted(xs)[int(len(xs) * p) - 1] * 1000
for name, xs in (("move", allm), ("preview", allp), ("view", allv)):
    print(f"{name:8s} n={len(xs):5d}  mean {statistics.mean(xs)*1000:6.1f} ms  median {q(xs,.5):6.1f}  p90 {q(xs,.9):6.1f}  p99 {q(xs,.99):6.1f}  max {max(xs)*1000:6.1f}")
