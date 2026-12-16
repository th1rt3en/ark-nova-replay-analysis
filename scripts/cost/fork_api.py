import json, random, sys, time, urllib.request, gzip
BASE = "http://127.0.0.1:8821"
def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json", "Accept-Encoding": "gzip", "User-Agent": "meter"})
    with urllib.request.urlopen(req, timeout=600) as r:
        raw = r.read(); txt = gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw
        return json.loads(txt), len(raw), len(data or b"")
rng = random.Random(7); res = []
for t in sys.argv[1:]:
    rep, _, _ = call("GET", f"/api/tables/{t}/replay")
    steps = rep["steps"]; ok = [i for i, s in enumerate(steps) if s.get("fork")]
    at = ok[int(len(ok) * 0.6)]
    t0 = time.perf_counter(); fk, nbytes, _ = call("POST", f"/api/tables/{t}/fork", {"step": at}); open_s = time.perf_counter() - t0
    cur = fk["steps"][-1] if "steps" in fk else fk
    names = [p["name"] for p in fk.get("players", rep["players"])]
    print(t, "fork keys", sorted(fk)[:12], "open", round(open_s, 2), "s", nbytes, "bytes", flush=True)
    moves = []
    for _ in range(int(60)):
        acts = [a for a in cur.get("actions") or [] if a.get("kind") not in ("concede",) and not a.get("blocked")]
        if not acts: break
        a = rng.choice(acts); a = {k: a[k] for k in ("player", "kind", "args")}
        t0 = time.perf_counter()
        try: cur, nb, nin = call("POST", "/api/fork/apply", {"state": cur["engine_state"], "action": a, "names": names})
        except Exception as e: print("err", e); break
        moves.append((time.perf_counter() - t0, nb, nin))
    res.append({"table": t, "step": at, "open_s": open_s, "open_bytes": nbytes, "moves": moves})
    ws = sorted(m[0] for m in moves)
    print(t, len(moves), "moves; median", round(ws[len(ws)//2]*1000), "ms, out", sum(m[1] for m in moves)//max(1,len(moves)), "B/move, in", sum(m[2] for m in moves)//max(1,len(moves)), "B/move", flush=True)
json.dump(res, open(__file__.replace("fork_api.py", "fork_api.json"), "w"))
