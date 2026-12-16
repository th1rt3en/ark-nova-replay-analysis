"""Local copy of the site for cost measurement: dev_server's app on log_examples only (no BigQuery / GCS), live games on the in-memory keeper,
every request metered (wall, process CPU, bytes out after gzip) to meter.jsonl, keeper calls counted (GET /__meter returns and resets them)."""
import collections, json, os, sys, time
os.environ["DEV_LIVE"] = "1"
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.path.join(os.path.dirname(__file__), "no_such_file.json")
os.environ["GCE_METADATA_HOST"] = "127.0.0.1:9"; os.environ["GCE_METADATA_IP"] = "127.0.0.1:9"
sys.path.insert(0, sys.argv[2] + "/scripts")
import dev_server
dev_server._remote_index = lambda settings: (None, None)
from ark_nova.storage import elos as elos_mod
elos_mod.BigQueryElos.get = lambda self, *a, **k: {}
from ark_nova.live import fake
COUNTS = collections.Counter()
for name in ("append", "update_config", "view", "state", "set_status", "record", "init", "seat", "next_number", "registry", "ack_registry", "request_result", "finalize", "notify", "rewind"):
    orig = getattr(fake.FakeKeeper, name, None)
    if orig is None: continue
    def wrap(orig=orig, name=name):
        def f(self, *a, **k):
            COUNTS[name] += 1
            return orig(self, *a, **k)
        return f
    setattr(fake.FakeKeeper, name, wrap())
app = dev_server.build_app()
OUT = open(os.path.join(os.path.dirname(__file__), "meter.jsonl"), "a", buffering=1)

class Meter:
    def __init__(self, app): self.app = app
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if scope["path"] == "/__meter":
            body = json.dumps(dict(COUNTS)).encode(); COUNTS.clear()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
            return await send({"type": "http.response.body", "body": body})
        info = {"m": scope["method"], "p": scope["path"], "q": scope.get("query_string", b"").decode()[:80], "in": 0, "out": 0}
        async def rcv():
            msg = await receive()
            if msg["type"] == "http.request": info["in"] += len(msg.get("body", b""))
            return msg
        async def snd(msg):
            if msg["type"] == "http.response.start":
                info["s"] = msg["status"]
                info["enc"] = dict(msg.get("headers", [])).get(b"content-encoding", b"").decode()
            elif msg["type"] == "http.response.body": info["out"] += len(msg.get("body", b""))
            await send(msg)
        w0, c0 = time.perf_counter(), time.process_time()
        try:
            await self.app(scope, rcv, snd)
        finally:
            info["wall"], info["cpu"] = round((time.perf_counter() - w0) * 1000, 1), round((time.process_time() - c0) * 1000, 1)
            OUT.write(json.dumps(info) + "\n")

import uvicorn
uvicorn.run(Meter(app), host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
