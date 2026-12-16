"""The calls to the Worker (src/ark_nova/workerhttp.py): one kept connection per thread and host, big internal bodies gzipped, a dropped kept connection opened again."""
import gzip
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ark_nova import workerhttp


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"                                           # (keep-alive)
    seen: list = []
    close_next = [False]

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        Handler.seen.append({"port": self.client_address[1], "body": body, "path": self.path})
        if self.path.endswith("/fail"):
            out, code = b'{"message": "no"}', 409
        else:
            out, code = json.dumps({"n": len(body)}).encode(), 200
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)
        if Handler.close_next[0]:                                          # (the far end drops the kept connection after answering, without saying so)
            Handler.close_next[0] = False
            self.close_connection = True

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    Handler.seen.clear()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def post(base, path, data):
    return workerhttp.urlopen(urllib.request.Request(base + path, data=data, method="POST", headers={"Content-Type": "application/json"}), timeout=5)


def test_one_connection_is_kept_and_big_internal_bodies_are_gzipped(server):
    big = json.dumps({"x": "y" * 5000}).encode()
    with post(server, "/internal/table/E1/append", big) as r:
        assert json.loads(r.read())["n"] < len(big)                       # (sent gzipped)
    assert gzip.decompress(Handler.seen[-1]["body"]) == big
    post(server, "/internal/table/E1/view", b"{}")
    post(server, "/other", big)
    assert Handler.seen[-2]["body"] == b"{}" and Handler.seen[-1]["body"] == big       # (small, or not internal: as it is)
    assert len({s["port"] for s in Handler.seen}) == 1                     # (one connection for all three)


def test_a_kept_connection_closed_by_the_far_end_is_opened_again(server):
    post(server, "/internal/a", b"{}")
    Handler.close_next[0] = True
    post(server, "/internal/b", b"{}")                                     # (answered, then the server closes the connection)
    with post(server, "/internal/c", b"{}") as r:
        assert json.loads(r.read()) == {"n": 2}
    assert [s["path"] for s in Handler.seen] == ["/internal/a", "/internal/b", "/internal/c"]       # (c sent once, on a new connection)


def test_errors_are_urllibs(server):
    with pytest.raises(urllib.error.HTTPError) as e:
        post(server, "/internal/fail", b"{}")
    assert e.value.code == 409 and json.loads(e.value.read()) == {"message": "no"}
    with pytest.raises(urllib.error.URLError):
        post("http://127.0.0.1:9", "/internal/x", b"{}")                   # (nobody listens there)
