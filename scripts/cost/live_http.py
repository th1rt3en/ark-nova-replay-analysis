import json, random, sys, time, urllib.request, gzip, urllib.error
BASE = "http://127.0.0.1:8821"
def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json", "Accept-Encoding": "gzip", "User-Agent": "meter", "Origin": BASE}
    if token: h["X-Seat-Token"] = token
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            raw = r.read(); txt = gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw
            return json.loads(txt), len(raw)
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read()[:200].decode(errors="replace")}, 0
def meter(): return call("GET", "/__meter")[0]
N = int(sys.argv[1]); rng = random.Random(int(sys.argv[2]))
meter()
g, _ = call("POST", "/api/games", {"time_control": {"speed": "normal"}})
gid, toks = g["game_id"], g["tokens"]
for i, t in enumerate(toks): call("POST", f"/api/games/{gid}/join", {"name": f"P{i}"}, t)
setup = meter(); print("create+join keeper calls", setup)
tot = {}; moves = 0; t_start = time.time()
while moves < N:
    vs = [call("GET", f"/api/games/{gid}/state", token=t)[0] for t in toks]
    movers = [(t, v) for t, v in zip(toks, vs) if v.get("decision")]
    if not movers: break
    meter()                                            # (the two GETs above are the test's own polling: not counted)
    t, v = rng.choice(movers)
    a = rng.choice([x for x in v["decision"]["actions"] if x["kind"] != "concede"])
    a = {k: a[k] for k in ("player", "kind", "args")}
    call("POST", f"/api/games/{gid}/preview", {"version": v["version"], "action": a}, t)
    r, nb = call("POST", f"/api/games/{gid}/actions", {"version": v["version"], "action": a, "request_id": f"r{moves}"}, t)
    for k, n in meter().items(): tot[k] = tot.get(k, 0) + n
    moves += 1
    if r.get("status") not in (None, "playing"): print("ended", r.get("status")); break
print(moves, "moves; keeper calls per move", {k: round(n / moves, 2) for k, n in tot.items()}, "in", round(time.time() - t_start), "s")
