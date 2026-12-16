import json, os, random, sys, time
from playwright.sync_api import sync_playwright
BASE = "http://127.0.0.1:8821"
logs = sorted(f[:-5] for f in os.listdir(sys.argv[1]) if f.endswith(".json") and f[:-5].isdigit())
random.seed(20261216); tables = random.sample(logs, int(sys.argv[2]))
out = []
with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1920, "height": 1080})
    for t in tables + tables[:2]:                                   # the first two again: the browser (and server) caches warm
        pg = ctx.new_page(); reqs = []
        def on_done(r):
            try:
                resp = r.response(); size = r.sizes()
                reqs.append({"url": r.url.replace(BASE, ""), "status": resp.status if resp else None, "bytes": size.get("responseBodySize", 0) + size.get("responseHeadersSize", 0), "type": r.resource_type})
            except Exception as e: reqs.append({"url": r.url, "err": str(e)[:60]})
        pg.on("requestfinished", on_done)
        t0 = time.time(); pg.goto(f"{BASE}/observation-tower?table={t}")
        try:
            pg.wait_for_function("!document.getElementById('app').hidden && !document.getElementById('restnote')", timeout=300000)
        except Exception as e: print("timeout", t, e)
        loaded = time.time() - t0
        n0 = len(reqs)
        for _ in range(40): pg.keyboard.press("ArrowRight"); time.sleep(0.05)     # step through moves
        pg.keyboard.press("End"); time.sleep(2)
        out.append({"table": t, "loaded_s": round(loaded, 1), "reqs": reqs, "after_load_reqs": reqs[n0:]})
        print(t, f"{loaded:.1f}s", len(reqs), "requests,", sum(r.get("bytes", 0) for r in reqs if "/api/" in r["url"]), "api bytes;", len(reqs) - n0, "while stepping", flush=True)
        pg.close()
    br.close()
json.dump(out, open(os.path.join(os.path.dirname(__file__), "replay_browse.json"), "w"), indent=1)
