"""Who is on the site right now. The pages send an anonymous heartbeat (a random id in the browser, `web/js/presence.js`) straight to the Cloudflare Worker (`POST /presence`):
Cloud Run never sees it, so the heartbeats do not keep the service awake, and the count lives in the Worker's `Presence` Durable Object (`cloudflare/src/presence.ts`), so a
restart or a deploy of Cloud Run loses nothing. Cloud Run only reads the count (`HttpPresence.online`, a signed internal call) for the admin route and the page `web/online.html`.
`MemoryPresence` is the twin for tests and the dev server (no Worker): it counts nothing, as no heartbeat reaches it.
"""
import json
import urllib.error
import urllib.request

from ark_nova.live.keeper import USER_AGENT, LiveError, sign
from ark_nova import workerhttp

EMPTY = {"online": 0, "by_page": {"replay": 0, "fork": 0, "play": 0, "sandbox": 0, "other": 0}, "peak_24h": 0, "hourly_peaks": [], "samples": [], "window_s": 180}


EMPTY_STATS = {"now": 0, "days": 30, "tz_min": 0, "range": {"views": 0, "tables": 0, "viewers": 0}, "all_time": {"views": 0, "tables": 0, "viewers": 0}, "per_day": [],
               "top_players": [], "first_at": None, "pages_from": None, "logs_to": None, "view_gap_s": 1800}


class MemoryPresence:
    def online(self, hours: int = 48) -> dict:
        return dict(EMPTY, now=0)

    def stats(self, days: int = 30, tz: int = 0) -> dict:
        return dict(EMPTY_STATS, days=days, tz_min=tz)

    def import_views(self, rows: list, clear: bool = False) -> dict:
        return {"imported": 0}


class HttpPresence:
    """`POST /internal/presence/online` of the Worker (the signature of `HttpKeeper`)."""

    def __init__(self, base_url: str, secret: str, timeout: float = 15.0):
        self.base, self.secret, self.timeout = base_url.rstrip("/"), secret, timeout

    def online(self, hours: int = 48) -> dict:
        return self._call("/internal/presence/online", {"hours": hours})

    def stats(self, days: int = 30, tz: int = 0) -> dict:
        """The replays watched (the replay pages send a view to the Worker, `/presence/view`): totals, one row per day, the 10 players watched most."""
        return self._call("/internal/presence/stats", {"days": days, "tz": tz})

    def import_views(self, rows: list, clear: bool = False) -> dict:
        """The backfill from Cloud Run's request logs (scripts/backfill_view_stats.py): rows [{at (ms), table, names}]; `clear` drops the earlier backfill first."""
        return self._call("/internal/presence/import", {"rows": rows, "clear": clear}, timeout=120.0)

    def _call(self, path: str, body: dict, timeout: float | None = None) -> dict:
        data = json.dumps(body, separators=(",", ":")).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST", headers={**sign(self.secret, "POST", path, data), "Content-Type": "application/json", "User-Agent": USER_AGENT})
        try:
            with workerhttp.urlopen(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")["result"]
        except urllib.error.HTTPError as e:
            raise LiveError(f"the site statistics could not be read (HTTP {e.code})", 502)
        except (urllib.error.URLError, TimeoutError, ConnectionError, KeyError, ValueError) as e:
            raise LiveError(f"the site statistics did not answer: {e}", 502)
