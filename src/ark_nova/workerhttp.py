"""The calls from Cloud Run to the Cloudflare Worker (keeper, store, lobbies, chat, presence): `urlopen` takes and answers like `urllib.request.urlopen`, but

- keeps one open connection per thread and host, so a call does not pay a new TCP + TLS handshake (a live move makes three calls, a logged-in page one or more);
  a kept connection that the far end has closed meanwhile is opened again and the call sent once more, only when no answer came (the request never reached the Worker);
- gzips a body over GZIP_MIN bytes of an internal route (`/internal/...`; a live move's step and views are about 30 KB of JSON, 3 KB gzipped). The signature is
  made over the plain body; the Worker unpacks a body that starts with the gzip magic bytes before it checks it (cloudflare/src/index.ts `unpackInternal`).

Errors are urllib's: HTTPError for an answer of 400 or more (its `read()` gives the body), URLError when nothing came back, TimeoutError on a timeout.
"""
import gzip
import http.client
import io
import threading
import urllib.error
import urllib.parse

GZIP_MIN = 1024
_local = threading.local()
_STALE = (http.client.RemoteDisconnected, http.client.CannotSendRequest, http.client.BadStatusLine, BrokenPipeError, ConnectionResetError, ConnectionAbortedError)


class _Answer:
    def __init__(self, status: int, body: bytes, headers):
        self.status, self._body, self.headers = status, body, headers

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _pool() -> dict:
    if not hasattr(_local, "conns"):
        _local.conns = {}
    return _local.conns


def _connect(scheme: str, netloc: str, timeout: float):
    return (http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection)(netloc, timeout=timeout)


def urlopen(req, timeout: float = 15.0) -> _Answer:
    url = urllib.parse.urlsplit(req.full_url)
    path = url.path + (f"?{url.query}" if url.query else "")
    data = req.data
    headers = {k: v for k, v in req.header_items()}
    if data and len(data) > GZIP_MIN and url.path.startswith("/internal/"):
        data = gzip.compress(data, compresslevel=1, mtime=0)
    key = (url.scheme, url.netloc)
    pool = _pool()
    for attempt in (0, 1):
        conn = pool.pop(key, None)
        reused = conn is not None
        if conn is None:
            conn = _connect(url.scheme, url.netloc, timeout)
        conn.timeout = timeout
        if conn.sock is not None:
            conn.sock.settimeout(timeout)
        try:
            conn.request(req.get_method(), path, body=data, headers=headers)
            resp = conn.getresponse()
            body = resp.read()
        except _STALE as e:
            conn.close()
            if reused and attempt == 0:                                     # (closed by the far end while it was kept: the request never got there)
                continue
            raise urllib.error.URLError(e) from e
        except TimeoutError:
            conn.close()
            raise
        except OSError as e:
            conn.close()
            raise urllib.error.URLError(e) from e
        if resp.will_close:
            conn.close()
        else:
            pool[key] = conn
        if resp.status >= 400:
            raise urllib.error.HTTPError(req.full_url, resp.status, resp.reason, resp.headers, io.BytesIO(body))
        return _Answer(resp.status, body, resp.headers)
    raise urllib.error.URLError("unreachable")                             # (the loop returns or raises)
