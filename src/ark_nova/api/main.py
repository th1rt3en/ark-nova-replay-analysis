"""FastAPI app: /healthz, table lookup (landing page flow), log fetch / verification and the static frontend."""
import secrets
import dataclasses
import functools
import gzip
import time
import hashlib
import hmac
import json
import logging
import os
import stat
import re
import threading
import zlib
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from ark_nova.api.accounts import client_ip
from ark_nova.api.ratelimit import BodyLimitMiddleware, rate_limit_middleware
from ark_nova.api.tableid import parse_table_id
from ark_nova.config import Settings
from ark_nova.parser.verify import verify_log
from ark_nova.engine import map_select
from ark_nova.engine.game import IllegalAction
from ark_nova.live import colors as lifecolors
from ark_nova.live import offered
from ark_nova.engine.state import GameState
from ark_nova.live.keeper import LiveError
from ark_nova.replay import fork as forking
from ark_nova.replay import fork_export, from_record
from ark_nova.replay import preview as building_preview
from ark_nova.replay import sandbox
from ark_nova.api import heavy
from ark_nova.replay.view import build_replay_view as _build_replay_view

from ark_nova.storage.index import NotConfiguredIndex, TableIndex, TableRecord
from ark_nova.storage.tableinfo import elo_changes_from_tableinfo, elos_after_from_tableinfo, elos_from_tableinfo, is_known_map, maps_from_tableinfo, marine_worlds_of, peaceful_of, same_map_of
from ark_nova.storage.logs import ByteLru, CachedLogStore, LogNotFound, LogStore, NotConfiguredLogStore, default_cache_dir
from ark_nova.storage.contributions import Contributions
from ark_nova.storage.requests import request_log

_gated_build = heavy.gated(_build_replay_view)               # (every full replay build of the server: at most heavy.SLOTS at a time, the memory given back after; api/heavy.py)


def build_replay_view(raw_log, record, *args, quick: bool = False, **kwargs):
    """A replay build. The quick view (the draft: 5-25 MB, under a second) is not held up behind the full builds in the gate: it is what the page shows first, and
    in the logs of 2026-12-14..21 it waited up to 25 s for a slot while two full builds ran."""
    if quick:
        return _build_replay_view(raw_log, record, *args, quick=True, **kwargs)
    return _gated_build(raw_log, record, *args, **kwargs)

ROOT = Path(__file__).resolve().parents[3]
WEB_DIR = Path(os.environ.get("WEB_DIR") or ROOT / "web")       # the Docker image installs the package into site-packages, so it sets WEB_DIR
IMG_DIR = ROOT / "vendor" / "Next-Ark-Nova-Cards" / "public" / "img"       # card / map images; not in the Docker image yet

log = logging.getLogger(__name__)


FORK_ROUTE = re.compile(r"^/api/(fork(/|$)|tables/[^/]+/forks?(/|$))")       # the fork's routes (DISABLED_FEATURES "fork"): open, apply, export, an exported fork


def _bq_index_class():
    try:
        from ark_nova.storage.index import BigQueryIndex
        return BigQueryIndex
    except Exception:                                                              # noqa: BLE001
        return type(None)


def _default_index(settings: Settings) -> TableIndex:
    if not (settings.bq_table and settings.bq_logs_table):
        return NotConfiguredIndex()
    from ark_nova.storage.index import BigQueryIndex
    return BigQueryIndex(settings.bq_table, settings.bq_logs_table, settings.bq_index_table, settings.bq_raw_table)


def _code_version(skip: tuple = ()) -> str:
    """Changes whenever the code or its data does, so a cached replay of older code is never served: a hash of the path and the content of every .py / .json
    under src (the newest modification time missed a file restored to an older version, or a deploy that keeps the timestamps). About 6 MB, read once at start.
    `skip`: top folders of the package left out (REPLAY_VERSION)."""
    src = Path(__file__).resolve().parents[1]
    h = hashlib.sha1()
    for f in sorted(f for pattern in ("*.py", "*.json") for f in src.rglob(pattern) if "__pycache__" not in f.parts and f.relative_to(src).parts[0] not in skip):
        h.update(f.relative_to(src).as_posix().encode() + b"\0")
        h.update(f.read_bytes())
        h.update(b"\0")
    return h.hexdigest()[:12]


VERSION = _code_version()
# the code a built replay depends on: everything but the web routes, the accounts, the mini games and the tournaments (a deploy of only those keeps the replays
# built before it, in the browsers and in the replay store; a change anywhere else, the engine, the replay builder, the data, the live game code, builds them again)
REPLAY_VERSION = _code_version(skip=("api", "accounts", "minigames", "tournaments"))
CACHE_CONTROL = "private, max-age=0, must-revalidate"      # the browser asks every time but gets a 304 (no body, no work) while the tag is the same
EDGE_CACHE_CONTROL = "public, max-age=0, must-revalidate, s-maxage=3600"       # the replay of a finished game: the same for everybody, so Cloudflare's edge (the Pages proxy) keeps it an hour
                                                                                # and answers the repeat views without waking Cloud Run; the browser still revalidates every time


def _finished(rec) -> bool:
    """Every player of the table has the Elo after the game: the index row will not change any more (a game in the index without it is not processed yet or unrated)."""
    return bool(rec.player_maps) and all(pid in rec.elos_after for pid in rec.player_maps)


def _etag(kind: str, table_id: int | str) -> str:
    return f'"{VERSION}-{kind}-{table_id}"'


def _pack_states(states) -> bytes:
    return gzip.compress(json.dumps([s.to_dict() if s is not None else None for s in states], separators=(",", ":")).encode(), compresslevel=6, mtime=0)


class LazyStates:
    """The engine states of a stored replay: a list of their dicts, each made a GameState when it is first asked for (a fork needs one of ~500)."""
    def __init__(self, dicts: list):
        self._dicts, self._made = dicts, {}

    def __len__(self) -> int:
        return len(self._dicts)

    def __getitem__(self, i: int):
        if i < 0:
            i += len(self._dicts)
        if i not in self._made:
            from ark_nova.engine.state import GameState
            d = self._dicts[i]
            self._made[i] = GameState.from_dict(d) if d is not None else None
        return self._made[i]


def _entry_of(view: dict, states) -> tuple:
    """What the fork routes keep of a built replay: (view without its steps, the engine states, the labels, the steps)."""
    return ({k: v for k, v in view.items() if k != "steps"}, states, [st["label"] for st in view["steps"]], view["steps"])


def _gzipped_json(request: Request, packed: bytes, headers: dict) -> Response:
    """A JSON body kept gzipped, sent as it is to a client that takes gzip (every browser: no work per request), unpacked for one that does not."""
    if "gzip" in request.headers.get("accept-encoding", "").lower():
        return Response(content=packed, media_type="application/json", headers={**headers, "Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
    return Response(content=gzip.decompress(packed), media_type="application/json", headers=headers)


class _Timer:
    """The phases of one request for the `Server-Timing` header (the browser's network tab shows them): index, store, log, build, ... in ms."""
    def __init__(self):
        self.parts, self.t = [], time.perf_counter()

    def mark(self, name: str) -> None:
        now = time.perf_counter()
        self.parts.append((name, (now - self.t) * 1000))
        self.t = now

    def put(self, res: Response) -> Response:
        res.headers["Server-Timing"] = ", ".join(f"{n};dur={d:.0f}" for n, d in self.parts)
        return res


def _not_modified(request: Request, tag: str) -> Response | None:
    if tag in [t.strip() for t in request.headers.get("if-none-match", "").split(",")]:
        return Response(status_code=304, headers={"ETag": tag, "Cache-Control": CACHE_CONTROL})
    return None


MAX_BODY = 64 * 1024 * 1024


def _json_object(raw) -> dict:
    """The body as a JSON object: valid JSON of another shape ([], "x", 3, null) is a ValueError, so every route answers it with its 422 instead of failing on `.get`."""
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError("the body must be a JSON object")
    return obj


def _objects(body: dict, *keys: str) -> list:
    """The members `keys` of a body, each of which must be a JSON object (a ValueError, so a 422, when one is missing or of another shape)."""
    out = [body.get(k) for k in keys]
    if not all(isinstance(v, dict) for v in out):
        raise ValueError(f"{', '.join(keys)} must be JSON objects")
    return out


async def _body(request: Request) -> bytes:
    """The request body; one that starts with the gzip magic bytes is unpacked (the page sends a 10 MB log as a few hundred KB; a ValueError when it is not gzip or too large)."""
    raw = await request.body()                                  # (at most MAX_UPLOAD_BYTES: BodyLimitMiddleware has counted them)
    if len(raw) > MAX_BODY:
        raise ValueError("body too large")
    if raw[:2] != b"\x1f\x8b":
        return raw
    unpacker = zlib.decompressobj(31)
    try:
        out = unpacker.decompress(raw, MAX_BODY + 1)
    except zlib.error as e:
        raise ValueError("not a gzip body") from e
    if len(out) > MAX_BODY:
        raise ValueError("body too large")
    if not unpacker.eof:                                        # (a cut-off stream: the start of a log is not the log, even when it happens to be valid JSON)
        raise ValueError("the gzip body is incomplete")
    if unpacker.unused_data.strip(b"\x00"):                     # (bytes after the end of the stream: one gzip member is what the page sends)
        raise ValueError("the gzip body has data after its end")
    return out


def _cache_dir(settings: Settings) -> str | None:
    return None if settings.cache_dir.strip().lower() == "off" else (settings.cache_dir or default_cache_dir())


def _default_logs(settings: Settings) -> LogStore:
    if not settings.gcs_bucket:
        return NotConfiguredLogStore()
    from ark_nova.storage.logs import GcsLogStore
    return GcsLogStore(settings.gcs_bucket)


def _config(rec: TableRecord) -> dict:
    return {"table_id": rec.table_id, "logged": rec.logged, "player_maps": rec.player_maps, "marine_worlds": rec.marine_worlds}


def _d1_client(st: Settings):
    from ark_nova.storeclient import StoreClient
    if not (st.live_keeper_url and st.internal_secret):
        raise RuntimeError("STORE_BACKEND=d1 needs LIVE_KEEPER_URL and INTERNAL_SECRET (the Worker holds the D1 database)")
    return StoreClient(st.live_keeper_url, st.internal_secret)


def _default_accounts(st: Settings):
    """The accounts, only when a persistent store is configured (`STORE_BACKEND=d1`, or a SQLite file in `ACCOUNTS_DB`): an account kept in memory would be lost on the next restart."""
    if not (st.store_backend == "d1" or st.accounts_db):
        return None
    from ark_nova.accounts.seeds import BigQuerySeedIndex, NoSeeds
    from ark_nova.accounts.service import AccountService
    if st.store_backend == "d1":
        from ark_nova.accounts.d1 import D1AccountStore
        store = D1AccountStore(_d1_client(st))
    else:
        from ark_nova.accounts.store import SqliteStore
        store = SqliteStore(st.accounts_db)
    return AccountService(store, BigQuerySeedIndex(st.bga_seed_table) if st.bga_seed_table else NoSeeds(), mailer=_mailer(st), public_url=st.public_url)


def _mailer(st: Settings):
    """Where the account emails go (MAIL_BACKEND): the Worker's send_email binding, a folder (dev), or nowhere (the signup then answers that email is not available)."""
    from ark_nova.accounts import mailer
    if st.mail_backend == "cloudflare":
        if not (st.live_keeper_url and st.internal_secret):
            raise RuntimeError("MAIL_BACKEND=cloudflare needs LIVE_KEEPER_URL and INTERNAL_SECRET (the Worker sends the emails)")
        return mailer.CloudflareMailer(st.live_keeper_url, st.internal_secret, st.mail_from)
    if st.mail_backend.startswith("file:"):
        return mailer.FileMailer(st.mail_backend[5:])
    return mailer.NoMailer()


def _auth_signer(st: Settings):
    """The key of the Google sign-in cookies: AUTH_SECRET, else one derived from INTERNAL_SECRET (never the secret itself), else random (dev, tests: lost on restart)."""
    import hashlib
    import hmac
    import secrets
    from ark_nova.accounts.oidc import Signer
    if st.auth_secret:
        return Signer(st.auth_secret.encode())
    if st.internal_secret:
        return Signer(hmac.new(st.internal_secret.encode(), b"ark-nova auth cookies", hashlib.sha256).digest())
    return Signer(secrets.token_bytes(32))


def _default_minigames(app: FastAPI):
    """The mini game platform with the games of `src/ark_nova/minigames/manifest.json`: puzzles from BigQuery when it is reachable, logs from the app's own log store."""
    from ark_nova.minigames.platform.contract import GameLog
    from ark_nova.minigames.platform.manifest import load_games, load_manifest
    from ark_nova.minigames.platform.service import MiniGameService
    from ark_nova.minigames.platform.sources import BigQuerySourceIndex, ListSourceIndex
    from ark_nova.minigames.platform.store import MemoryStore, SqliteStore
    from ark_nova.storage.elos import BigQueryElos, NoElos
    st = app.state.settings
    elos = BigQueryElos(st.bq_table, app.state.index) if st.bq_table else NoElos()
    entries = load_manifest()
    games = load_games(entries)

    def read_log(table_id: int) -> GameLog:
        rec = app.state.index.find(table_id)
        if rec is None or not rec.logged:
            raise LookupError(f"no log for table {table_id}")
        return GameLog(json.loads(app.state.logs.read(rec.gcs_path, table_id)), table_id, record=rec, elos=elos.get(table_id))

    sources = BigQuerySourceIndex() if st.bq_table and games else ListSourceIndex([])
    if st.store_backend == "d1":
        from ark_nova.minigames.platform.d1 import D1MiniGameStore
        store = D1MiniGameStore(_d1_client(st))
    else:
        store = SqliteStore(st.minigames_db) if st.minigames_db else MemoryStore()
    return MiniGameService(store, sources, read_log, games, entries)


def _error(status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"status": code, "message": message, **extra})


class PageFiles(StaticFiles):
    """web/ with the addresses the live site (Cloudflare Pages) uses: /observation-tower serves web/observation-tower.html, /arcade/daily-hand web/arcade/daily-hand.html
    (a path whose last part has no dot and names an .html file); everything else as StaticFiles serves it."""

    async def get_response(self, path, scope):
        last = path.rstrip("/").rsplit("/", 1)[-1]
        if last and "." not in last and not path.endswith("/"):
            _, st = self.lookup_path(path + ".html")
            if st is not None and stat.S_ISREG(st.st_mode):
                path += ".html"
        return await super().get_response(path, scope)


def _tournament_docs(st: Settings, accounts):
    """Where the tournament documents are kept: next to the accounts (D1 through the Worker, or the dev server's SQLite file), else in memory (tests)."""
    from ark_nova.tournaments.store import MemoryDocs, SqliteDocs
    store = accounts.store
    if type(store).__name__ == "D1AccountStore":
        from ark_nova.tournaments.d1 import D1Docs
        return D1Docs(store.c)
    if type(store).__name__ == "SqliteStore" and st.accounts_db:
        return SqliteDocs(st.accounts_db)
    return MemoryDocs()


def _cast_store(st: Settings, accounts):
    """The unlock audit and the cast sessions, next to the tournament documents."""
    from ark_nova.tournaments.caststore import D1CastStore, MemoryCastStore, SqliteCastStore
    store = accounts.store
    if type(store).__name__ == "D1AccountStore":
        return D1CastStore(store.c)
    if type(store).__name__ == "SqliteStore" and st.accounts_db:
        return SqliteCastStore(st.accounts_db)
    return MemoryCastStore()


def create_app(settings: Settings | None = None, index: TableIndex | None = None, logs: LogStore | None = None, live=None, minigames=None, accounts=None, contributions=None, fork_store=None,
               google=None, replay_store=None) -> FastAPI:
    app = FastAPI(title="Ark Nova replay")
    app.state.settings = settings or Settings.from_env()
    if "fork_export" in app.state.settings.disabled_features:                     # (production until further notice, owner 2026-12-06: the bucket is set but exporting stays off)
        fork_store = None
    elif fork_store is None and app.state.settings.fork_gcs_bucket:              # exporting a fork as a replay: only where a bucket is set
        from ark_nova.storage.forks import GcsForkStore
        fork_store = GcsForkStore(app.state.settings.fork_gcs_bucket)
    app.state.fork_store = fork_store
    app.state.contributions = contributions or Contributions(app.state.settings.upload_gcs_bucket, app.state.settings.upload_bq_table)
    app.state.index = index or _default_index(app.state.settings)
    app.state.logs = logs or _default_logs(app.state.settings)
    st = app.state.settings
    if logs is None and st.cache_mb > 0 and not isinstance(app.state.logs, NotConfiguredLogStore):       # (a store handed in, e.g. by a test, is used as it is)
        app.state.logs = CachedLogStore(app.state.logs, st.cache_mb * 1024 * 1024 // 2, _cache_dir(st), st.cache_disk_mb * 1024 * 1024 // 2)
    # the built replays (5-7 MB of JSON, ~100 KB gzipped, 10-25 s of work each), kept gzipped: memory first, files (not on Cloud Run), then the replay store in GCS,
    # which outlives the server (storage/replays.py); the replay version is part of the key
    app.state.replays = ByteLru(st.cache_mb * 1024 * 1024 // 2, _cache_dir(st) if st.cache_mb > 0 else None, st.cache_disk_mb * 1024 * 1024 // 2, namespace="replay")
    if replay_store is None and st.replay_gcs_bucket and st.replay_gcs_bucket.lower() != "off":
        from ark_nova.storage.replays import GcsReplayStore
        replay_store = GcsReplayStore(st.replay_gcs_bucket)
    app.state.replay_store = replay_store
    app.state.forks = OrderedDict()                                      # table id -> (view without its steps, the engine state of every step, the labels): the last few tables
    app.state.forks_lock = threading.Lock()
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.middleware("http")(rate_limit_middleware)
    app.add_middleware(BodyLimitMiddleware)                                    # (added last, so it runs first: the bytes that arrive are counted, whatever the headers say)
    # Features switched off (DISABLED_FEATURES): their public routes answer "coming soon". The replay and the fork stay; the internal routes (the daily rollover) keep working.
    gated = {"live": ("/api/games", "/api/live", "/api/lobbies", "/api/chat", "/api/scavenging"), "accounts": ("/api/scavenging", "/api/auth", "/api/players", "/api/leaderboard", "/api/maps", "/api/avatars", "/api/admin/avatars", "/api/admin/roles", "/api/admin/audit"), "minigames": ("/api/minigames",), "sandbox": ("/api/sandbox",)}
    gated["casting"] = ("/api/tournaments", "/api/series", "/api/matches", "/api/stages", "/api/entrants", "/api/casting", "/api/cast/")             # (the tournaments need the live games and the accounts too: off with any of the three)
    for needs in ("live", "accounts"):
        gated[needs] = gated[needs] + gated["casting"]
    blocked = tuple(path for name, paths in gated.items() if name in st.disabled_features for path in paths)
    fork_off = "fork" in st.disabled_features                                  # (owner 2026-12-07: the fork off on production; the replay stays)
    if blocked or fork_off:
        @app.middleware("http")
        async def coming_soon(request: Request, call_next):
            if request.url.path.startswith(blocked) or (fork_off and FORK_ROUTE.match(request.url.path)):
                return JSONResponse(status_code=404, content={"status": "coming_soon", "message": "This feature is coming soon."})
            return await call_next(request)
    if accounts is None:
        accounts = _default_accounts(st)                                      # (first: the rated games keep their ratings in the account store)
    if live is None and st.live_keeper_url and st.internal_secret:                 # the live games: only when the keeper (the Cloudflare Worker) is configured
        from ark_nova.live.keeper import HttpKeeper
        from ark_nova.live.service import LiveService
        registry = archive = None
        try:                                                                        # (without the Google libraries or credentials the keeper still keeps the rows)
            from ark_nova.live.registry import BigQueryRegistry
            registry = BigQueryRegistry(st.live_bq_project, st.live_bq_dataset)
            if st.live_gcs_bucket:
                from ark_nova.live.archive import GcsArchive
                archive = GcsArchive(st.live_gcs_bucket)
        except Exception:                                                           # noqa: BLE001
            log.exception("the live registry / archive are not available")
        live = LiveService(HttpKeeper(st.live_keeper_url, st.internal_secret), registry=registry, archive=archive, ratings=accounts.store if accounts is not None else None, seat_secret=st.internal_secret)
    if live is not None:
        live.modes = st.live_modes                                                  # (the modes players may start: production plays Ark960 only, LIVE_MODES)
        from ark_nova.api.live import add_routes
        add_routes(app, live, st.live_keeper_url.replace("https://", "wss://").replace("http://", "ws://") if st.live_keeper_url else "")
    app.state.live = live
    app.state.accounts = accounts
    app.state.roles = None
    if accounts is not None:
        from ark_nova.accounts.roles import RoleService
        from ark_nova.api.accounts import add_routes as add_account_routes
        from ark_nova.api.accounts import turnstile_verifier
        from ark_nova.api.admin import add_routes as add_admin_routes
        origins = [o.strip().rstrip("/") for o in st.allowed_origins.split(",") if o.strip()]
        app.state.roles = RoleService(accounts.store)                              # (the notices to the admins are wired with the lobbies below, when they exist)
        from ark_nova.accounts.mailer import NoMailer
        from ark_nova.accounts.oidc import GoogleClient
        if google is None and st.google_client_id and st.google_client_secret:
            google = GoogleClient(st.google_client_id, st.google_client_secret)
        add_account_routes(app, accounts, origins, st.turnstile_site_key, turnstile_verifier(st.turnstile_secret) if st.turnstile_secret and st.turnstile_site_key else None, roles=app.state.roles,
                           google=google, signer=_auth_signer(st), email_on=not isinstance(accounts.mailer, NoMailer))
        add_admin_routes(app, accounts, app.state.roles, origins, live=live)
    app.state.maps = None
    if accounts is not None:                                                        # the maps made in the map editor, saved per account
        from ark_nova.accounts.maps import MapService
        from ark_nova.api.maps import add_routes as add_map_routes
        app.state.maps = MapService(accounts.store)
        add_map_routes(app, app.state.maps, accounts, [o.strip().rstrip("/") for o in st.allowed_origins.split(",") if o.strip()])
    app.state.avatars = None
    if accounts is not None:                                                        # the profile pictures
        from ark_nova.accounts.avatars import AvatarService
        from ark_nova.accounts.imagecheck import SafeSearch
        from ark_nova.api.avatars import add_routes as add_avatar_routes
        app.state.avatars = AvatarService(accounts.store, SafeSearch() if st.avatar_checks_per_month > 0 else None, st.avatar_checks_per_month)
        add_avatar_routes(app, app.state.avatars, accounts, app.state.roles, origins)
    if live is not None and accounts is not None:                                  # the lobbies of the custom games need both the tables and the accounts
        from ark_nova.api.lobbies import add_routes as add_lobby_routes
        from ark_nova.live.lobbies import HttpLobbies, LobbyService, MemoryLobbies
        # the lobbies live in the Worker's `Lobbies` Durable Object when the keeper is configured; otherwise (tests, the dev server) in memory
        keeper_on = bool(st.live_keeper_url and st.internal_secret)
        app.state.lobbies = LobbyService(live, HttpLobbies(st.live_keeper_url, st.internal_secret) if keeper_on else MemoryLobbies(),
                                         ws_url=st.live_keeper_url.replace("https://", "wss://").replace("http://", "ws://").rstrip("/") + "/lobbies-ws" if keeper_on else None, secret=st.internal_secret if keeper_on else None, maps=app.state.maps, custom_maps=st.custom_map_lobbies)       # (the pages' push socket: the Worker's /lobbies-ws)
        app.state.lobbies.pictures = app.state.avatars.urls
        add_lobby_routes(app, app.state.lobbies, [o.strip().rstrip("/") for o in st.allowed_origins.split(",") if o.strip()])
        app.state.roles.notify = app.state.lobbies.tell                            # (a role change is told to every admin: the one-shot notices of the pages)
        from ark_nova.api.tournaments import add_routes as add_tournament_routes
        from ark_nova.tournaments.service import MatchService
        from ark_nova.tournaments.casters import CasterService
        app.state.matches = MatchService(_tournament_docs(st, accounts), accounts.store, app.state.roles, live=live, notify=app.state.lobbies.tell)
        app.state.matches.changed = app.state.lobbies.notify
        app.state.lobbies.more_games = app.state.matches.live_games                # (the running tournament games are in the list of games to spectate too)
        app.state.matches.pictures = app.state.avatars.urls
        app.state.matches.discord_webhook = st.discord_results_webhook
        if live is not None:
            live.color_prefs = app.state.matches.colors_of                           # (the players' profile colours, frozen into a game when a seat is taken: live/colors.py)
        if not isinstance(app.state.index, NotConfiguredIndex):                    # (a game played on BGA is checked against the replay index: its players, who won)
            from ark_nova.tournaments.bgaplay import lookup_from_index
            app.state.matches.bga_lookup = lookup_from_index(app.state.index)
            from ark_nova.tournaments.bgaplay import logged_from
            app.state.matches.logged_tables = logged_from(app.state.index, app.state.contributions)     # (a BGA table's Replay link only when its log is collected)
        if st.bq_table and isinstance(app.state.index, _bq_index_class()):                       # (the seeds by BGA Elo read the games view: only where the replay index is BigQuery)
            from ark_nova.tournaments.seeding import BigQueryEloHistory
            app.state.matches.bga_history = BigQueryEloHistory(st.bq_table)
        app.state.casters = CasterService(app.state.matches)
        from ark_nova.tournaments.cast import CastService
        app.state.cast = CastService(app.state.casters, _cast_store(st, accounts), secret=st.internal_secret or None)
        add_tournament_routes(app, accounts, app.state.matches, [o.strip().rstrip("/") for o in st.allowed_origins.split(",") if o.strip()], casters=app.state.casters, cast=app.state.cast, internal_secret=st.internal_secret)
    if live is not None:                                                            # the chat of the tables (and, with the accounts, of the lobbies)
        from ark_nova.api.chat import add_routes as add_chat_routes
        from ark_nova.live.chat import ChatService, HttpChat, MemoryChat
        app.state.chat = ChatService(live, getattr(app.state, "lobbies", None), HttpChat(st.live_keeper_url, st.internal_secret) if st.live_keeper_url and st.internal_secret else MemoryChat())
        if getattr(app.state, "matches", None) is not None:
            app.state.chat.series_access = app.state.matches.chat_access          # (the private chat of a tournament series)
        add_chat_routes(app, app.state.chat, [o.strip().rstrip("/") for o in st.allowed_origins.split(",") if o.strip()], roles=app.state.roles)
    if minigames is None:
        minigames = _default_minigames(app)
    app.state.minigames = minigames
    from ark_nova.api.minigames import add_routes as add_minigame_routes
    add_minigame_routes(app, minigames, st.internal_secret)

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    # who is on the site: the pages send their heartbeat to the Worker (live/presence.py), the count is read here
    from ark_nova.live.presence import HttpPresence, MemoryPresence
    app.state.presence = HttpPresence(st.live_keeper_url, st.internal_secret) if st.live_keeper_url and st.internal_secret else MemoryPresence()

    @app.get("/api/presence/config")
    def presence_config():
        """Where the pages send their heartbeat ("" = nowhere: the dev server and the tests have no Worker)."""
        return {"base": st.live_keeper_url.rstrip("/") if st.live_keeper_url and st.internal_secret else ""}

    def admins_only(request: Request):
        """The site statistics are for logged-in accounts with the admin role: None for them, else the answer (401 without a login, 403 for everybody else)."""
        from ark_nova.accounts.service import AccountError
        from ark_nova.api.accounts import session_token
        if app.state.accounts is None or app.state.roles is None:                   # (no accounts on this server: nobody is an admin)
            return _error(403, "forbidden", "This page is for admins.")
        try:
            app.state.roles.require(app.state.accounts.account_for(session_token(request)), "admin")
        except AccountError as e:
            return _error(e.status, e.code, e.message)
        return None

    @app.get("/api/admin/online")
    async def admin_online(request: Request, hours: int = 48):
        """The count of people on the site now, by page, with the busiest sample of each hour. Admins only (`admins_only`)."""
        if (refused := await run_in_threadpool(admins_only, request)) is not None:
            return refused
        try:
            return JSONResponse(await run_in_threadpool(app.state.presence.online, max(1, min(hours, 24 * 14))), headers={"Cache-Control": "no-store"})
        except LiveError as e:
            return _error(502, "presence_unavailable", str(e))

    @app.get("/api/admin/stats")
    async def admin_stats(request: Request, days: int = 30, tz: int = 0):
        """The replays watched (web/site-stats.html): totals of the range and of all time, one row per day, the 10 players watched most. `tz`: the page's offset from UTC in
        minutes (days are the viewer's days). Admins only (`admins_only`)."""
        if (refused := await run_in_threadpool(admins_only, request)) is not None:
            return refused
        try:
            return JSONResponse(await run_in_threadpool(app.state.presence.stats, max(1, min(days, 3650)), max(-900, min(tz, 900))), headers={"Cache-Control": "no-store"})
        except LiveError as e:
            return _error(502, "stats_unavailable", str(e))

    from ark_nova.live.sitestats import SiteGames
    app.state.site_games = SiteGames(getattr(live, "registry", None), getattr(getattr(app.state, "matches", None), "docs", None))

    @app.get("/api/admin/games")
    async def admin_games(request: Request, days: int = 30, tz: int = 0):
        """The games played on the site (live/sitestats.py, web/site-stats.html): per day, by type, playground and tournament. Parameters and access as for `/api/admin/stats`."""
        if (refused := await run_in_threadpool(admins_only, request)) is not None:
            return refused
        try:
            return JSONResponse(await run_in_threadpool(app.state.site_games.stats, max(1, min(days, 3650)), max(-900, min(tz, 900))), headers={"Cache-Control": "no-store"})
        except Exception:                                                           # noqa: BLE001 (BigQuery or the tournament store is down: the rest of the page works)
            log.exception("the statistics of the games could not be read")
            return _error(502, "games_unavailable", "The games could not be read.")

    @app.get("/api/lookup")
    def lookup(q: str = ""):
        """Landing page: table id or BGA url -> what to do next (`ready` | `needs_log` | `not_indexed` | `unsupported` | `invalid`)."""
        live_id = re.fullmatch(r"\s*(?:[Ee](\d{1,9})|[Pp](\d{10,}))\s*", q)
        if live_id and app.state.live is not None:                                     # a table of the live games: the registry knows it
            gid = f"E{int(live_id.group(1))}" if live_id.group(1) else f"p{live_id.group(2)}"
            row = app.state.live.registry_row(gid)
            if row is None:
                return _error(404, "not_found", "No live game has this id.", table_id=gid)
            if row.get("status") in ("finished", "conceded") and row.get("gcs_path"):
                return {"status": "ready", "table_id": gid, "next": f"/observation-tower?table={gid}"}
            return _error(409, "not_replayable", "This game is not over yet: its replay opens when it has ended." if row.get("status") in ("waiting", "playing")
                          else "This game ended without a record to replay.", table_id=gid, game_status=row.get("status"))
        table_id = parse_table_id(q)
        if table_id is None:
            return _error(400, "invalid", "Enter a table id (e.g. 924000095) or a table url (https://boardgamearena.com/table?table=924000095).")
        rec = app.state.index.find(table_id)
        if rec is None:
            request_log(table_id)
            return _error(404, "not_indexed", "This table is not in our index yet. You can still replay it: bring its log from Board Game Arena with the browser extension or the upload guide (/guide.html).",
                          table_id=table_id)
        if not rec.two_players:
            return _error(422, "unsupported", "Only finished 2-player Ark Nova tables are supported.", table_id=table_id)
        if rec.logged:
            return {"status": "ready", "table_id": table_id, "next": f"/observation-tower?table={table_id}"}
        return {"status": "needs_log", "table_id": table_id, "next": f"/submit.html?table={table_id}"}

    @app.get("/api/tables/{table_id}")
    def get_table(table_id: int):
        """Table config from the index (maps, Marine Worlds); the replay page needs it for both log sources."""
        rec = app.state.index.find(table_id)
        if rec is None:
            return _error(404, "not_indexed", "This table has not been indexed yet.", table_id=table_id)
        return {"status": "logged" if rec.logged else "indexed", **_config(rec)}

    @app.get("/api/tables/{table_id}/log")
    def get_log(table_id: int, request: Request):
        """The raw log of a logged table, downloaded from GCS."""
        rec = app.state.index.find(table_id)
        if rec is None or not rec.logged:
            return _error(404, "not_logged", "No log has been collected for this table.", table_id=table_id)
        tag = _etag("log", table_id)
        if (cached := _not_modified(request, tag)) is not None:
            return cached
        try:
            body = app.state.logs.read(rec.gcs_path, table_id)
        except LogNotFound:
            return _error(502, "log_missing", "The log is indexed but could not be found in storage.", table_id=table_id)
        return Response(content=body, media_type="application/json", headers={"ETag": tag, "Cache-Control": CACHE_CONTROL})

    def _build_packed(raw: dict, rec: TableRecord) -> bytes:
        return gzip.compress(JSONResponse(build_replay_view(raw, rec)).body, compresslevel=6, mtime=0)

    def _replay(table_id: int, rec: TableRecord, raw: dict, quick: bool = False) -> JSONResponse:
        try:
            return JSONResponse(build_replay_view(raw, rec, quick=quick))
        except Exception as e:  # noqa: BLE001 - a log the replay builder cannot handle must not become a 500 page
            log.exception("replay build failed for table %s", table_id)
            return _error(500, "replay_failed", f"The replay could not be built ({type(e).__name__}).", table_id=table_id)

    KEPT = "kept:"                                                                  # gcs_path of a record made from a kept log (see _kept_record)

    def _kept_record(table_id: int) -> TableRecord | None:
        """The record of a table whose log the extension brought earlier (storage/contributions.py), from its row (maps, Elo, base projects, flags); None when the table
        has no complete row. What the index knows about the table (an indexed table whose log was not collected) wins over the row. Blocking."""
        try:
            row = app.state.contributions.record(table_id)
        except Exception:  # noqa: BLE001 - storage trouble: the table then goes the upload way
            log.exception("reading the kept row of table %s failed", table_id)
            return None
        if row is None:
            return None
        base = app.state.index.find(table_id, fallback=False) or TableRecord(table_id)     # (the row stands in for the index: no lookup in the view)
        return dataclasses.replace(base, gcs_path=f"{KEPT}{table_id}", player_maps=base.player_maps or row["maps"], marine_worlds=row["marine_worlds"] if not base.player_maps else base.marine_worlds,
                                   same_map=base.same_map or row["same_map"], elos=base.elos or row["elos"], elos_after=base.elos_after or row["elos_after"],
                                   elo_changes=base.elo_changes or row["elo_changes"], base_projects=base.base_projects or [k for k in row["base_projects"] if k],
                                   peaceful=base.peaceful if base.peaceful is not None else row["peaceful"])

    def _raw_of(rec: TableRecord, table_id: int) -> dict:
        """The log of a logged record, or of a kept one (LogNotFound when it is gone)."""
        if rec.gcs_path.startswith(KEPT):
            raw = app.state.contributions.read(table_id)
            if raw is None:
                raise LogNotFound(table_id)
            return raw
        return json.loads(app.state.logs.read(rec.gcs_path, table_id))

    @app.get("/api/tables/{table_id}/replay")
    def get_replay(table_id: int, request: Request):
        """Replay data (players, maps, cards, one state per step) of a logged table, built from the GCS log. A table the extension brought and kept (log in GCS, data in BigQuery)
        is replayed the same way, with the same cache."""
        timer = _Timer()
        rec = app.state.index.find(table_id)
        if rec is None or not rec.logged:
            rec = _kept_record(table_id)
            if rec is None:
                return timer.put(_error(404, "not_logged", "No log has been collected for this table.", table_id=table_id))
        timer.mark("index")
        kept = rec.gcs_path.startswith(KEPT)
        digest, name = _replay_name(rec, table_id)
        tag = f'"{REPLAY_VERSION}-replay-{table_id}-{digest}"'      # (the tag follows what the replay is built from: a corrected row of the index or a kept table's new row is a new tag)
        if (cached := _not_modified(request, tag)) is not None:                     # the browser has it: nothing is read or built
            return cached
        packed = _stored(name + ".json.gz")
        timer.mark("store")
        if packed is None:
            try:
                raw = _raw_of(rec, table_id)
            except LogNotFound:
                return timer.put(_error(502, "log_missing", "The log is indexed but could not be found in storage.", table_id=table_id))
            timer.mark("log")
            if request.headers.get("x-quick") == "1":                               # the viewer opens on the draft at once and asks for the whole replay next
                res = _replay(table_id, rec, raw, True)
                res.headers["Cache-Control"] = "no-store"
                timer.mark("build")
                return timer.put(res)
            try:
                packed = _build_full(table_id, rec, raw, name)
            except Exception as e:  # noqa: BLE001 - a log the replay builder cannot handle must not become a 500 page
                log.exception("replay build failed for table %s", table_id)
                return timer.put(_error(500, "replay_failed", f"The replay could not be built ({type(e).__name__}).", table_id=table_id))
            timer.mark("build")
        return timer.put(_gzipped_json(request, packed, {"ETag": tag, "Cache-Control": EDGE_CACHE_CONTROL if _finished(rec) else CACHE_CONTROL}))

    def _replay_name(rec: TableRecord, table_id: int) -> tuple[str, str]:
        """(digest of what the replay is built from, its name in the replay caches without the extension)."""
        digest = hashlib.sha1(json.dumps([rec.player_maps, rec.marine_worlds, rec.same_map, rec.elos, rec.elos_after, rec.elo_changes, rec.base_projects, rec.peaceful], sort_keys=True).encode()).hexdigest()[:10]
        return digest, f"{REPLAY_VERSION}/{table_id}-{digest}-{hashlib.sha1((rec.gcs_path or "").encode()).hexdigest()[:8]}"

    def _stored(file: str) -> bytes | None:
        """A file of the replay caches: memory (or this server's files), then the replay store in GCS (about 100 KB read)."""
        packed = app.state.replays.get(file)
        if packed is None and app.state.replay_store is not None:
            packed = app.state.replay_store.get(file)
            if packed is not None:
                app.state.replays.put(file, packed)
        return packed

    def _fork_key(rec: TableRecord, table_id: int):
        """The key of a server-side table in the fork cache (`_fork_source`)."""
        if rec.gcs_path.startswith(KEPT):
            return (table_id, rec.gcs_path, json.dumps([rec.player_maps, rec.elos, rec.base_projects, rec.marine_worlds], sort_keys=True))
        return table_id

    def _build_full(table_id: int, rec: TableRecord, raw: dict, name: str) -> bytes:
        """Builds the whole replay once with the engine state of every step: the replay (gzipped) goes to the caches and the store, the states (about 50 KB gzipped)
        beside it, so a fork of the table, here or on a later server, starts without building it again (`_fork_entry`)."""
        view, states = build_replay_view(raw, rec, with_states=True)
        packed = gzip.compress(JSONResponse(view).body, compresslevel=6, mtime=0)
        packed_states = _pack_states(states)
        for file, data in ((name + ".json.gz", packed), (name + ".states.json.gz", packed_states)):
            app.state.replays.put(file, data)
            if app.state.replay_store is not None:
                app.state.replay_store.put(file, data)                         # (in the background: the answer does not wait for it)
        _remember_fork(_fork_key(rec, table_id), _entry_of(view, states))
        return packed

    def _remember_fork(key, entry) -> None:
        with app.state.forks_lock:
            app.state.forks[key] = entry
            app.state.forks.move_to_end(key)
            while len(app.state.forks) > 3:
                app.state.forks.popitem(last=False)

    def _fork_entry(table_id: int, rec: TableRecord, raw, key=None, stored: bool = False):
        """(view without its steps, the engine state of every step, the labels, the steps) of a table. `raw` is the log or a function that reads it (only called when
        the replay must be built). `stored`: a table of the server (indexed or kept), whose built replay and states may be in the replay caches."""
        key = table_id if key is None else key                           # (a log that the player brought along is kept under its own key: it may differ from another player's)
        with app.state.forks_lock:
            hit = app.state.forks.get(key)
            if hit is not None:
                app.state.forks.move_to_end(key)
                return hit
        if stored:
            _, name = _replay_name(rec, table_id)
            packed_states = _stored(name + ".states.json.gz")
            packed = _stored(name + ".json.gz") if packed_states is not None else None
            if packed is not None:
                entry = _entry_of(json.loads(gzip.decompress(packed)), LazyStates(json.loads(gzip.decompress(packed_states))))
                _remember_fork(key, entry)
                return entry
            _build_full(table_id, rec, raw() if callable(raw) else raw, name)
            with app.state.forks_lock:
                return app.state.forks[_fork_key(rec, table_id)]
        view, states = build_replay_view(raw() if callable(raw) else raw, rec, with_states=True)
        entry = _entry_of(view, states)
        _remember_fork(key, entry)
        return entry

    def _same_move(first: dict, replay_step: dict) -> None:
        """The fork's first step is the replay's step it starts from: it keeps that step's move number, so the page numbers the fork point as the replay does (#145.2, not
        the next move) and finds the replay's address of it without `at` in its own address (web/js/forksave.js)."""
        for k in ("move_id", "move_from"):
            if replay_step.get(k) is not None:
                first[k] = replay_step[k]

    async def _fork_of_fork(table_id: int, body: dict, step: int | None, seed, move: str | None = None):
        if app.state.fork_store is None:
            return _error(404, "coming_soon", "This feature is coming soon.")
        try:
            n = int(body["fork_id"])
        except (ValueError, TypeError):
            return _error(422, "invalid", "Send the number of the fork.", table_id=table_id)
        record = await run_in_threadpool(app.state.fork_store.load, str(table_id), n)
        if record is None:
            return _error(404, "not_found", "There is no such fork.", table_id=table_id)
        replay = from_record.replay_from_record(record, table_id=str(table_id))
        if move is not None:                                                # (the address of the fork's replay: its steps as that replay page numbers them)
            step = forking.step_of_move(replay["steps"], move)
            if step is None:
                return _error(422, "not_forkable", f"This fork has no move #{move}.", table_id=table_id)
        offset = int((record.get("origin") or {}).get("step") or 0) if record.get("prefix") else 0         # (the replay of a fork starts with the steps of the game up to the fork point: its own moves come after them)
        if step < offset:
            return _error(422, "not_forkable", "That step belongs to the game the fork began from: fork the table at that step instead.", table_id=table_id)
        try:
            if not 0 <= step < len(replay["steps"]):
                raise fork_export.ForkExportError("this fork has no such step")
            if replay["steps"][step].get("sub"):
                raise fork_export.ForkExportError("this step is a line of a move, not a position to fork from")
            moves = sum(1 for s in replay["steps"][offset + 1:step + 1] if not s.get("sub"))          # (the lines of a move are steps of their own, not moves: from_record.py)
            state = await run_in_threadpool(fork_export.position_at, record, moves)
        except fork_export.ForkExportError as e:
            return _error(422, "not_forkable", str(e), table_id=table_id)
        default_seed = state.seed.tail_seed
        try:
            seed = forking.FIRST_SEED if seed in (None, "", 0) else int(seed)
        except (ValueError, TypeError):
            return _error(422, "invalid", "Send {step, seed}.", table_id=table_id)
        if not 1 <= seed <= forking.MAX_SEED:
            return _error(422, "invalid", f"The seed must be a number from 1 to {forking.MAX_SEED}.", table_id=table_id)
        label = replay["steps"][step]["label"].split("\n")[0]
        move_at = forking.move_addresses(replay["steps"])[step]
        first = forking.step_payload(forking.reorder_decks(state, seed), f"Fork of fork #{n} of table #{table_id} after move {move_at}: {label}")
        _same_move(first, replay["steps"][step])
        skeleton = {k: v for k, v in replay.items() if k not in ("steps", "post_stats", "fork_replay", "recorded", "engine")}
        history = replay["steps"][:step]
        return JSONResponse({**_fork_skeleton(skeleton), "steps": [first], "history": history, "shapes": forking.shapes(),
                             "fork": {"table_id": table_id, "step": step, "move": move_at, "seed": seed, "default_seed": default_seed, "label": label, "parent_fork": n,
                                      "history": len(history), "stats_missing": _stats_missing(history)}})

    def _fork_skeleton(skeleton: dict) -> dict:
        """What a fork keeps of the replay it starts from: not what describes the rest of that game (its turns, breaks, map statistics and result: the fork plays its own)."""
        out = {k: v for k, v in skeleton.items() if k not in ("normal_turns", "turn_start", "break_markers", "map_stats", "result")}
        out["result"] = []
        out["setup_steps"] = 0                                          # (the fork's own steps: none of them is a setup step of the replay; the history keeps its own)
        return out

    def _stats_missing(history: list) -> int:
        """The steps before the fork point that the engine did not play (skipped, illegal or not matching the log): the statistics of the fork miss what happened in them."""
        return sum(1 for st in history if ((st.get("engine") or {}).get("status") or "ok") not in ("ok", "log"))

    async def _fork_source(table_id: int, body: dict):
        """Where the replay of a table comes from for a fork or an export: (record, raw log, cache key), or an error response. The log is the server's (indexed, or kept in GCS) or the one the page brings."""
        rec = app.state.index.find(table_id)
        key = None
        if body.get("log") or body.get("kept"):              # a log that the page brings (the extension, or a table that is not indexed) or that is kept in GCS: with the table info, when there is one
            kept = not body.get("log")
            index_info = body.get("index")
            if kept:
                raw = await _kept_log(table_id)
                if raw is None:
                    return _error(409, "not_kept", "No log is kept for this table: send it.", table_id=table_id)
                text = f"kept:{table_id}"                    # (a kept log is never overwritten: the table id stands for its content in the key)
            else:
                text = body["log"] if isinstance(body["log"], str) else json.dumps(body["log"])
                try:
                    raw = json.loads(text)
                except ValueError:
                    return _error(422, "invalid", "The log is not valid JSON.", table_id=table_id)
            rec = _record_for_upload(table_id, index_info, body.get("base_projects"), body.get("maps"))
            if rec is None:
                return _error(422, "invalid", "The table info is about another table.", table_id=table_id)
            key = (table_id, hashlib.sha1((text + json.dumps(index_info, sort_keys=True) + json.dumps(rec.base_projects) + json.dumps(rec.player_maps, sort_keys=True) + json.dumps(rec.elos, sort_keys=True)).encode()).hexdigest())
            if key not in app.state.forks and not kept:      # (checked once: a log that was built before is the one that passed; a kept one was verified when it was kept)
                errors = await run_in_threadpool(verify_log, raw, table_id)
                if errors:
                    return JSONResponse(status_code=422, content={"status": "invalid", "message": errors[0], "errors": errors})
        else:
            if rec is None or not rec.logged:
                rec = await run_in_threadpool(_kept_record, table_id)
                if rec is None:
                    return _error(404, "not_logged", "No log has been collected for this table.", table_id=table_id)
                key = _fork_key(rec, table_id)
            raw = functools.partial(_raw_of, rec, table_id)             # (read only when the replay must be built: a stored one needs no log)
        return rec, raw, key

    @app.post("/api/tables/{table_id}/fork")
    async def fork_table(table_id: int, request: Request):
        """Fork a replay: the position of `move` (the address the fork page shows, "145.2": `forking.step_of_move`; or the step index `step`) where the engine played it, with the
        deck order of `seed` (FIRST_SEED, the page's #001, when none is sent). Everything the viewer needs comes back, with `fork.move` = the address of the fork point; the engine
        state travels with each step."""
        try:
            body = _json_object(await _body(request))
            move = body.get("move")
            move = None if move in (None, "") else str(move)
            step = int(body["step"]) if move is None else None
            seed = int(body["seed"]) if body.get("seed") else forking.FIRST_SEED
        except (ValueError, KeyError, TypeError):
            return _error(422, "invalid", "Send {move, seed}.", table_id=table_id)
        if not 1 <= seed <= forking.MAX_SEED:
            return _error(422, "invalid", f"The seed must be a number from 1 to {forking.MAX_SEED}.", table_id=table_id)
        if body.get("fork_id") is not None:                    # a fork of an exported fork: the position is made by playing the moves of that fork again
            return await _fork_of_fork(table_id, body, step, body.get("seed"), move)
        src = await _fork_source(table_id, body)
        if isinstance(src, Response):
            return src
        rec, raw, key = src
        try:
            skeleton, states, labels, view_steps = await run_in_threadpool(_fork_entry, table_id, rec, raw, key, callable(raw))
        except LogNotFound:
            return _error(502, "log_missing", "The log is indexed but could not be found in storage.", table_id=table_id)
        except Exception:  # noqa: BLE001
            log.exception("fork build failed for table %s", table_id)
            return _error(500, "replay_failed", "The replay could not be built.", table_id=table_id)
        if move is not None:
            step = forking.step_of_move(view_steps, move)
            if step is None:
                return _error(422, "not_forkable", f"The replay has no move #{move}.", table_id=table_id)
        if not 0 <= step < len(states) or states[step] is None or states[step].prompt is None:
            return _error(422, "not_forkable", "The engine did not play this step, so it cannot be forked. Pick a step marked as played by the engine.", table_id=table_id)
        state = forking.reorder_decks(states[step], seed)
        move_at = forking.move_addresses(view_steps)[step]
        first = forking.step_payload(state, f"Fork of table #{table_id} after move {move_at}: {labels[step]}")
        _same_move(first, view_steps[step])
        history = view_steps[:step]                                     # (the game up to the fork point: the page shows it read-only before the fork's own steps, whose numbering goes on from it)
        return JSONResponse({**_fork_skeleton(skeleton), "steps": [first], "history": history, "shapes": forking.shapes(),
                             "fork": {"table_id": table_id, "step": step, "move": move_at, "seed": seed, "default_seed": forking.DEFAULT_SEED, "label": labels[step],
                                      "history": len(history), "stats_missing": _stats_missing(history)}})

    @app.post("/api/preview/placements")
    async def preview_placements(request: Request):
        """Where the building of a sponsor card in a hand would fit (a preview, nothing is placed): {card, map_id, marine_worlds, buildings: [{type, x, y, rotation}], build_level, overbuild, terrain_build (enclosures only)};
        returns {type, shape, options: [[x, y, rotation], ...]}."""
        raw_body = await request.body()
        if len(raw_body) > 200_000:
            return _error(413, "too_large", "That request is too large.")
        try:
            result = await run_in_threadpool(building_preview.from_view, _json_object(raw_body))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            return _error(422, "invalid", f"Could not preview this building ({type(e).__name__}: {e}).")
        return JSONResponse(result)

    @app.get("/api/sandbox/maps")
    async def sandbox_maps(marine_worlds: bool = False, bdw: bool = False, bdw_maps: bool = False, pack1: bool = False, pack2: bool = False, alt: str = "off"):
        return JSONResponse({"maps": sandbox.available_maps(marine_worlds, {"pack1": pack1, "pack2": pack2, "bdw": bdw or bdw_maps, "alt": alt})})       # (bdw_maps: the old name, a page loaded before the change)

    @app.get("/api/ark960/layout")
    async def ark960_layout(map: str = "", seed: int | None = None):
        """A test page (`web/generate-960.html`): the Ark960 layout and the drawn extras of a map for a seed (random when none is given); no map = the list of maps only."""
        from ark_nova.engine import ark960
        from ark_nova.replay.view import map_view as _map_view
        maps = [m for m in sandbox.available_maps(True, {"pack1": True, "pack2": True, "bdw": offered.bdw_on(), "alt": "include"}) if ark960.applicable(m["id"])]
        if not map:
            return JSONResponse({"maps": [{"id": m["id"], "name": m.get("name", m["id"])} for m in maps]})
        if map not in {m["id"] for m in maps}:
            return _error(404, "no_map", "Ark960 cannot be played on that map.")
        seed = secrets.randbits(31) if seed is None else seed
        layout = ark960.layout_for(map, seed)
        extras = ark960.extras_for(map, seed)
        cells = [(e["x"], e["y"]) for e in layout if not ark960.is_h(e)]
        return JSONResponse({"seed": seed, "view": _map_view(map, layout, extras), "extras": extras, "problems": ark960.check_layout(map, layout), "measure": ark960.measure(map, cells)})

    @app.get("/api/ark960/map/{map_id}")
    async def ark960_map(map_id: str):
        """The standard configuration of an Ark960 map for `web/generate-960.html`. Its own route (not /api/sandbox/map), so the page keeps working when the sandbox is switched off (DISABLED_FEATURES)."""
        from ark_nova.engine import ark960
        if map_id not in {m["id"] for m in sandbox.available_maps(True, {"pack1": True, "pack2": True, "bdw": offered.bdw_on(), "alt": "include"}) if ark960.applicable(m["id"])}:
            return _error(404, "no_map", "Ark960 cannot be played on that map.")
        return JSONResponse(sandbox.map_view(map_id))

    @app.get("/api/sandbox/map/{map_id}")
    async def sandbox_map(map_id: str):
        if map_id not in {m["id"] for m in sandbox.available_maps(True, {"pack1": True, "pack2": True, "bdw": True, "alt": "include"})} | {"0", "A"}:       # (any map can be shown, whatever the options of the game)
            return _error(404, "no_map", "No such map.")
        return JSONResponse(sandbox.map_view(map_id))

    @app.post("/api/sandbox/new")
    async def sandbox_new(request: Request):
        """Start a sandbox game (one player alone): {marine_worlds, maps: [the map]}. With {marine_worlds, setup: true} a game on a placeholder map comes back with
        `setup`: the viewer then lets the player choose the map and starts the real game with this call."""
        try:
            body = _json_object(await request.body())
            setup = bool(body.get("setup"))
            options = map_select.normalize(body.get("map_options"), bool(body.get("bdw_maps")))              # (bdw_maps: the old separate flag, a page loaded before the change)
            placeholder = (sandbox.available_maps(bool(body.get("marine_worlds")), options) or [{"id": "1"}])[0]["id"]          # (the setup starts on the first map the options allow)
            state, meta = sandbox.new_game(bool(body.get("marine_worlds")), [placeholder] if setup else [str(m) for m in body["maps"]], map_options=options, peaceful=bool(body.get("peaceful")), promo_cards=bool(body.get("promo_cards")))
            steps = await run_in_threadpool(sandbox.first_step, state, meta)
        except (ValueError, KeyError, TypeError) as e:
            return _error(422, "invalid", str(e) if isinstance(e, sandbox.SandboxError) else "Send {marine_worlds, maps}.")
        final = GameState.from_dict(steps[-1]["engine_state"])
        mine = None                                                             # (the player's profile colours; live/colors.py)
        try:
            acc = await run_in_threadpool(app.state.accounts.account_for, request.cookies.get("ark_session")) if app.state.accounts is not None and getattr(app.state, "matches", None) is not None else None
            prefs = await run_in_threadpool(app.state.matches.colors_of, acc.id) if acc is not None else None
            if prefs:
                mine = lifecolors.colors_for({"colors_0": list(prefs)}, 0)
        except Exception:                                                       # noqa: BLE001 (the default colours)
            mine = None
        return JSONResponse({**sandbox.skeleton(final, mine), "steps": steps, "sandbox": meta, **({"setup": {"stage": "map"}} if setup else {})})

    @app.post("/api/sandbox/apply")
    async def sandbox_apply(request: Request):
        """A move of the player on the state posted by the browser: {state, meta, action}; returns {steps}."""
        raw_body = await request.body()
        if len(raw_body) > 3_000_000:
            return _error(413, "too_large", "That state is too large.")
        try:
            body = _json_object(raw_body)
            state_in, meta_in, action_in = _objects(body, "state", "meta", "action")
            if action_in.get("ask"):                                            # (a move that draws cards is not played yet: {draw: [slot]}; the page asks which cards it shall be and sends
                slots = await run_in_threadpool(sandbox.ask, state_in, meta_in, action_in)          # it again without `ask`, with `draw`: a card or null (random) for every slot)
                if slots:
                    return JSONResponse({"draw": slots})
            steps = await run_in_threadpool(sandbox.play, state_in, meta_in, action_in)
        except IllegalAction as e:
            return _error(422, "illegal", str(e))
        except NotImplementedError as e:
            return _error(422, "not_implemented", f"The engine does not implement this rule yet: {e}")
        except (ValueError, KeyError, TypeError) as e:
            return _error(422, "invalid", f"Could not read the state or the action ({type(e).__name__}).")
        return JSONResponse({"steps": steps})

    @app.post("/api/sandbox/edit")
    async def sandbox_edit(request: Request):
        """An edit of the controller: {state, meta, op, args}; returns {steps: [the new step]}."""
        raw_body = await request.body()
        if len(raw_body) > 3_000_000:
            return _error(413, "too_large", "That state is too large.")
        try:
            body = _json_object(raw_body)
            state_in, meta_in = _objects(body, "state", "meta")
            step = await run_in_threadpool(sandbox.edit_payload, state_in, meta_in, str(body["op"]), dict(body.get("args") or {}))
        except sandbox.SandboxError as e:
            return _error(422, "invalid", str(e))
        except (IllegalAction, NotImplementedError) as e:
            return _error(422, "illegal", str(e))
        except (ValueError, KeyError, TypeError) as e:
            return _error(422, "invalid", f"Could not read the state or the edit ({type(e).__name__}).")
        return JSONResponse({"steps": [step]})

    @app.post("/api/sandbox/places")
    async def sandbox_places(request: Request):
        """Where every building may be put by the rules: {state, meta}, with `move` (the id of a building that is dragged) only that one; returns {places: {building: [[x, y, rotation], ...]}}."""
        raw_body = await request.body()
        if len(raw_body) > 3_000_000:
            return _error(413, "too_large", "That state is too large.")
        try:
            body = _json_object(raw_body)
            state_in, meta_in = _objects(body, "state", "meta")
            return JSONResponse({"places": await run_in_threadpool(sandbox.all_places, state_in, meta_in, body.get("move"))})
        except (ValueError, KeyError, TypeError) as e:
            return _error(422, "invalid", f"Could not read the state ({type(e).__name__}).")

    @app.post("/api/fork/apply")
    async def fork_apply(request: Request):
        """Play one action of a fork. The body carries the whole engine state (the server keeps nothing): {state, action, names}."""
        raw_body = await request.body()
        if len(raw_body) > 3_000_000:
            return _error(413, "too_large", "That state is too large.")
        try:
            body = _json_object(raw_body)
            names = [str(n) for n in body.get("names") or []]
            step = await run_in_threadpool(forking.play, *_objects(body, "state", "action"), names)
        except IllegalAction as e:
            return _error(422, "illegal", str(e))
        except NotImplementedError as e:
            return _error(422, "not_implemented", f"The engine does not implement this rule yet: {e}")
        except (ValueError, KeyError, TypeError) as e:
            return _error(422, "invalid", f"Could not read the state or the action ({type(e).__name__}).")
        return JSONResponse(step)

    async def _prefix_of(table_id: int, body: dict, origin: dict):
        """The steps of the replay up to and including the step the fork began at: from the table's own replay, or, for a fork of an exported fork, from that fork's replay (which has them already)."""
        try:
            step = int(origin["step"])
        except (ValueError, TypeError, KeyError):
            return _error(422, "invalid", "Send the step the fork began at.", table_id=table_id)
        if origin.get("parent_fork"):
            record = await run_in_threadpool(app.state.fork_store.load, str(table_id), int(origin["parent_fork"]))
            if record is None:
                return _error(404, "not_found", "There is no such fork.", table_id=table_id)
            steps = from_record.replay_from_record(record, table_id=str(table_id))["steps"]
            return steps[:step + 1] if 0 <= step < len(steps) else _error(422, "invalid", "The fork began at a step this fork does not have.", table_id=table_id)
        src = await _fork_source(table_id, body)
        if isinstance(src, Response):
            return src
        rec, raw, key = src
        try:
            _, states, _, steps = await run_in_threadpool(_fork_entry, table_id, rec, raw, key, callable(raw))
        except LogNotFound:
            return _error(502, "log_missing", "The log is indexed but could not be found in storage.", table_id=table_id)
        except Exception:  # noqa: BLE001
            log.exception("fork build failed for table %s", table_id)
            return _error(500, "replay_failed", "The replay could not be built.", table_id=table_id)
        if not 0 <= step < len(steps):
            return _error(422, "invalid", "The fork began at a step this table does not have.", table_id=table_id)
        return steps[:step + 1]

    @app.post("/api/tables/{table_id}/forks")
    async def export_fork(table_id: int, request: Request):
        """Keep a fork as a replay of its own. The body carries the position the fork began at and the moves made since: {start_state, actions, players: [{id, name, color}], origin: {step, seed, label}}.
        The engine plays the moves again (an illegal one is refused); the answer is {id, url}: the fork's number among the forks of this table and the address of its replay."""
        if app.state.fork_store is None:
            return _error(404, "coming_soon", "This feature is coming soon.")
        raw_body = await request.body()
        try:
            body = _json_object(await _body(request))
            players = [{"id": str(p.get("id")), "name": str(p.get("name") or ""), "color": p.get("color")} for p in body["players"]]
            origin = {**{k: body["origin"].get(k) for k in ("step", "seed", "label", "parent_fork")}, "table_id": str(table_id)}
            actions = list(body["actions"])
            start = GameState.from_dict(body["start_state"])
        except (ValueError, KeyError, TypeError, AttributeError):
            return _error(422, "invalid", "Send {start_state, actions, players, origin}.", table_id=table_id)
        if len(raw_body) > fork_export.MAX_BODY:
            return _error(413, "too_large", "That fork is too large.")
        prefix = await _prefix_of(table_id, body, origin)                       # (the steps of the game from its start up to the fork point)
        if isinstance(prefix, Response):
            return prefix
        try:
            record = await run_in_threadpool(fork_export.build_record, table_id, start, actions, players, origin, prefix)
        except fork_export.ForkExportError as e:
            return _error(422, "illegal", str(e), table_id=table_id)
        except NotImplementedError as e:
            return _error(422, "not_implemented", f"The engine does not implement this rule yet: {e}")
        except (ValueError, KeyError, TypeError) as e:
            return _error(422, "invalid", f"Could not read the fork ({type(e).__name__}).", table_id=table_id)
        limit = app.state.settings.fork_export_daily_limit                       # (a limit per player per day, owner 2026-12-06: only forks that are saved count)
        taken = None
        if limit > 0:
            acc = await run_in_threadpool(app.state.accounts.account_for, request.cookies.get("ark_session")) if app.state.accounts is not None else None
            player = f"account:{acc.id}" if acc is not None else f"address:{client_ip(request)}"       # (Cloudflare's address of the browser, as the accounts use: X-Forwarded-For's first entry is whatever the browser sent)
            day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            if not await run_in_threadpool(app.state.fork_store.take, player, day, limit):
                return _error(429, "daily_limit", f"You have exported {limit} forks today, the most a player can. Try again tomorrow (the day changes at midnight UTC).")
            taken = (player, day)
        try:
            n = await run_in_threadpool(app.state.fork_store.save, str(table_id), record)
        except Exception:
            if taken is not None:                                                # (the export was not saved: it does not count, owner 2026-12-06)
                try:
                    await run_in_threadpool(app.state.fork_store.give_back, *taken)
                except Exception:                                                # noqa: BLE001 (the save's error is the one to report)
                    logging.getLogger(__name__).exception("could not give back the export count")
            raise
        return JSONResponse({"id": n, "table_id": table_id, "url": f"/observation-tower?table={table_id}&fork={n}", "n_actions": record["n_actions"], "stopped": record["result"]["stopped"]})

    @app.get("/api/tables/{table_id}/forks/{n}/replay")
    def get_fork_replay(table_id: int, n: int, request: Request):
        """The replay of an exported fork: the same JSON as a replay of a logged table (steps with their states), made without the engine from the record."""
        if app.state.fork_store is None:
            return _error(404, "coming_soon", "This feature is coming soon.")
        tag = _etag("fork", f"{table_id}-{n}")
        if (cached := _not_modified(request, tag)) is not None:
            return cached
        record = app.state.fork_store.load(str(table_id), n)
        if record is None:
            return _error(404, "not_found", "There is no such fork.", table_id=table_id)
        body = from_record.replay_from_record(record, table_id=str(table_id))
        return Response(content=json.dumps(body, separators=(",", ":"), ensure_ascii=False), media_type="application/json", headers={"ETag": tag, "Cache-Control": CACHE_CONTROL})

    @app.post("/api/tables/{table_id}/replay")
    async def post_replay(table_id: int, request: Request):
        """Replay data for a manually submitted log (verified first)."""
        rec = app.state.index.find(table_id)
        if rec is None:
            return _error(404, "not_indexed", "This table has not been indexed yet.", table_id=table_id)
        try:
            raw = json.loads(await request.body())
        except ValueError:
            return _error(422, "invalid", "The file is not valid JSON.", table_id=table_id)
        errors = await run_in_threadpool(verify_log, raw, table_id)               # (seconds of work: not on the event loop, which serves every other request)
        if errors:
            return JSONResponse(status_code=422, content={"status": "invalid", "message": errors[0], "errors": errors})
        return await run_in_threadpool(_replay, table_id, rec, raw)

    def _clean_base_projects(value) -> list[str]:
        """The base projects the extension read off BGA's replay: 3 different keys like 'P103', in the order of the board (else [])."""
        if not isinstance(value, list) or len(value) != 3 or not all(isinstance(k, str) and re.fullmatch(r"P\d{3}", k) for k in value) or len(set(value)) != 3:
            return []
        return list(value)

    def _clean_maps(value) -> dict[str, str]:
        """The maps the extension read off BGA's replay when the table info masks them (no BGA premium): {player id: map id} of known maps (else {})."""
        if not isinstance(value, dict):
            return {}
        return {str(pid): str(m) for pid, m in value.items() if re.fullmatch(r"\d{1,12}", str(pid)) and isinstance(m, str) and is_known_map(m)}

    def _record_for_upload(table_id: int, index_info, base_projects=None, maps=None):
        """The record of an uploaded log: the index's when the table has one, else built from the table info of the extension (None: that table info is about another table).
        `base_projects` are the three base projects the extension saw on BGA's replay (the log does not show them all); `maps` the maps of the players that it read there
        when BGA masks them in the table info or there is no table info (a review page opened directly)."""
        projects = _clean_base_projects(base_projects)
        seen_maps = _clean_maps(maps)
        if index_info is None:
            base = app.state.index.find(table_id, fallback=False) or TableRecord(table_id)     # (the extension's upload: no lookup in the view, see BigQueryIndex)
            changes = {"base_projects": projects}
            if seen_maps and not base.player_maps:
                changes.update(player_maps=seen_maps, marine_worlds=None)       # (no table info: the log tells whether it is Marine Worlds)
            return dataclasses.replace(base, **changes)
        if not isinstance(index_info, dict) or str(index_info.get("id")) != str(table_id):
            return None
        base = app.state.index.find(table_id, fallback=False) or TableRecord(table_id)
        changes = {"elos": elos_from_tableinfo(index_info), "elos_after": elos_after_from_tableinfo(index_info), "elo_changes": elo_changes_from_tableinfo(index_info), "same_map": same_map_of(index_info), "base_projects": projects, **({"peaceful": peaceful_of(index_info)} if peaceful_of(index_info) is not None else {})}
        if not base.player_maps:                              # the table is not indexed: its table info tells the maps and the Marine Worlds flag
            changes.update(player_maps={**maps_from_tableinfo(index_info), **seen_maps}, marine_worlds=marine_worlds_of(index_info))
        return dataclasses.replace(base, **changes)

    async def _kept_log(table_id: int) -> dict | None:
        """The log the extension brought earlier (storage/contributions.py), or None."""
        try:
            return await run_in_threadpool(app.state.contributions.read, table_id)
        except Exception:  # noqa: BLE001 - storage trouble: the page then uploads the log as usual
            log.exception("reading the kept log of table %s failed", table_id)
            return None

    @app.get("/api/tables/{table_id}/kept")
    async def kept_log(table_id: int):
        """Whether the log of this table is already kept in GCS: then the page need not upload it (`kept: true` in the body of /upload and /fork). `complete`: its data
        (maps, Elo, base projects) is kept too, so the table opens like a logged one (GET /replay, cached): the page sends nothing."""
        if not app.state.contributions.enabled:
            return JSONResponse({"kept": False, "complete": False}, headers={"Cache-Control": "no-store"})
        try:
            kept = await run_in_threadpool(app.state.contributions.has, table_id)
            complete = kept and await run_in_threadpool(_kept_record, table_id) is not None
        except Exception:  # noqa: BLE001
            log.exception("looking for the kept log of table %s failed", table_id)
            kept = complete = False
        return JSONResponse({"kept": kept, "complete": complete}, headers={"Cache-Control": "no-store"})

    @app.post("/api/tables/{table_id}/upload")
    async def upload_replay(table_id: int, request: Request):
        """Replay of a log the browser brings: {log, index}. `index` is the table info that the extension collected (optional): it gives the Elo of the
        players and stands in for the index, so a table that is not indexed yet can be replayed. With `kept: true` the log is not in the body: it is read from
        the copy kept in GCS (409 `not_kept` when there is none: the page then sends the log)."""
        timer = _Timer()
        try:
            body_bytes = await _body(request)                          # (gzip or plain)
            body = _json_object(body_bytes)
            kept = bool(body.get("kept"))
            raw = None if kept else body["log"]
            index_info = body.get("index")
            base_projects = body.get("base_projects")
            seen_maps = body.get("maps")
            quick = bool(body.get("quick"))                       # only the draft and the starting hand (see build_replay_view)
        except (ValueError, KeyError, TypeError, AttributeError):
            return _error(422, "invalid", "Send {log, index}.", table_id=table_id)
        if kept:
            raw = await _kept_log(table_id)                       # (verified when it was kept, and never overwritten)
            if raw is None:
                return _error(409, "not_kept", "No log is kept for this table: send it.", table_id=table_id)
        else:
            timer.mark("body")
            errors = await run_in_threadpool(verify_log, raw, table_id)
            if errors:
                return JSONResponse(status_code=422, content={"status": "invalid", "message": errors[0], "errors": errors})
            timer.mark("verify")
        rec = await run_in_threadpool(_record_for_upload, table_id, index_info, base_projects, seen_maps)      # (a thread: the index lookup may ask BigQuery, which must not hold up the other requests)
        timer.mark("index")
        if rec is None:
            return _error(422, "invalid", "The table info is about another table.", table_id=table_id)
        built = None if quick else f"{REPLAY_VERSION}/upload/{table_id}-{hashlib.sha1(body_bytes).hexdigest()[:16]}-{_replay_name(rec, table_id)[0]}.json.gz"
        if built is not None and (packed := app.state.replays.get(built)) is not None:          # (the same log and table info again: a reload, a second tab; 55% of the uploads
            timer.mark("cached")                                                                  # of 2026-12-14..21 were of a table uploaded before)
            return timer.put(_gzipped_json(request, packed, {"Cache-Control": "no-store"}))
        if not quick:                                          # (kept for the project on a thread of its own, while the replay is built: the player does not wait for it)
            def keep_data():
                view = build_replay_view(raw, rec, quick=True)
                return view["base_projects"], {"maps": rec.player_maps, "elos": rec.elos, "elos_after": rec.elos_after, "elo_changes": rec.elo_changes,
                                               "same_map": rec.same_map, "marine_worlds": bool(view["marine_worlds"]), "peaceful": rec.peaceful}
            app.state.contributions.submit(table_id, None if kept else raw, keep_data)       # (a log that is kept already: only a row with the maps is added, when there is none)
        if built is None:
            res = await run_in_threadpool(_replay, table_id, rec, raw, quick)
            timer.mark("build")
            return timer.put(res)
        try:
            packed = await run_in_threadpool(_build_packed, raw, rec)
        except Exception as e:  # noqa: BLE001 - a log the replay builder cannot handle must not become a 500 page
            log.exception("replay build failed for table %s", table_id)
            return timer.put(_error(500, "replay_failed", f"The replay could not be built ({type(e).__name__}).", table_id=table_id))
        app.state.replays.put(built, packed)
        timer.mark("build")
        return timer.put(_gzipped_json(request, packed, {"Cache-Control": "no-store"}))

    app.state.scavenging = None
    if getattr(app.state, "lobbies", None) is not None:                              # Scavenging: an existing game played again from its start (live/scavenging.py)
        from ark_nova.api.scavenging import add_routes as add_scavenging_routes
        from ark_nova.live.scavenging import BigQueryFinder, ScavengeService

        def _scavenge_record(table_id: int) -> TableRecord | None:
            try:
                rec = app.state.index.find(table_id)
            except Exception:                                    # noqa: BLE001 (the index cannot be read, e.g. a local copy without BigQuery: the host's browser can still bring the log)
                log.exception("scavenging: the index lookup of table %s failed", table_id)
                rec = None
            return rec if rec is not None and rec.logged else _kept_record(table_id)

        def _scavenge_log(table_id: int):
            rec = _scavenge_record(table_id)
            if rec is None:
                return None
            try:
                return _raw_of(rec, table_id), rec
            except LogNotFound:
                return None

        def _scavenge_upload_record(table_id: int, index_info, base_projects, maps):
            try:
                return _record_for_upload(table_id, index_info, base_projects, maps)
            except Exception:                                    # noqa: BLE001 (as above: the log and the table info alone)
                log.exception("scavenging: the index lookup of table %s failed", table_id)
                return TableRecord(table_id, base_projects=_clean_base_projects(base_projects), player_maps=_clean_maps(maps))

        def _scavenge_keep(table_id: int, raw: dict, rec: TableRecord) -> None:       # (a log the host's browser brought is kept for the project, as `/upload` keeps it)
            def keep_data():
                view = build_replay_view(raw, rec, quick=True)
                return view["base_projects"], {"maps": rec.player_maps, "elos": rec.elos, "elos_after": rec.elos_after, "elo_changes": rec.elo_changes,
                                               "same_map": rec.same_map, "marine_worlds": bool(view["marine_worlds"]), "peaceful": rec.peaceful}
            app.state.contributions.submit(table_id, raw, keep_data)

        app.state.scavenging = ScavengeService(live, app.state.lobbies, _scavenge_log, lambda t: _scavenge_record(t) is not None, _scavenge_upload_record, keep=_scavenge_keep,
                                               finder=BigQueryFinder(st.bq_scavenging_table) if st.bq_scavenging_table else None)
        add_scavenging_routes(app, app.state.scavenging, [o.strip().rstrip("/") for o in st.allowed_origins.split(",") if o.strip()], _body)

    @app.post("/api/tables/{table_id}/verify")
    async def verify(table_id: int, request: Request):
        """Manual submission: check the uploaded log is a finished 2p Ark Nova log of this table. The table need not be indexed (its table info comes with the upload)."""
        try:
            raw = json.loads(await _body(request))
        except ValueError:
            return JSONResponse(status_code=422, content={"ok": False, "errors": ["The file is not valid JSON."]})
        errors = await run_in_threadpool(verify_log, raw, table_id)
        return JSONResponse(status_code=200 if not errors else 422, content={"ok": not errors, "errors": errors})

    if IMG_DIR.is_dir():
        app.mount("/img", StaticFiles(directory=IMG_DIR), name="img")

    @app.get("/py/pyodide/{name}", include_in_schema=False)
    def pyodide_file(name: str):                                                    # (local runs: the files scripts/fetch_pyodide.py keeps in build/; on Pages they are files of the deploy)
        folder = ROOT / "build" / "pyodide-0.29.0"
        path = folder / name
        if "/" in name or "\\" in name or not path.is_file():
            return _error(404, "not_found", "Run scripts/fetch_pyodide.py.")
        kind = {".js": "text/javascript", ".wasm": "application/wasm", ".json": "application/json", ".zip": "application/zip"}.get(path.suffix, "application/octet-stream")
        return Response(path.read_bytes(), media_type=kind, headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/py/{name}", include_in_schema=False)
    def engine_bundle(name: str):                                                   # the engine for the play page's own moves (live/bundle.py; on Pages a file of the deploy)
        from ark_nova.live import bundle
        if name != bundle.file_name():
            return _error(404, "not_found", "No such engine bundle.")
        return Response(bundle.build()[1], media_type="application/zip", headers={"Cache-Control": "public, max-age=31536000, immutable"})
    pages_url = os.environ.get("PAGES_URL", "").rstrip("/")
    if pages_url:                                                                   # the site lives on Cloudflare Pages: old links to this service go there
        @app.get("/{path:path}", include_in_schema=False)
        def to_pages(path: str, request: Request):
            if path.startswith(("api/", "internal/")):                                  # an API path that does not exist: an answer, never a redirect (the Pages proxy would loop)
                return _error(404, "not_found", "No such API route.")
            return RedirectResponse(pages_url + "/" + path + (("?" + request.url.query) if request.url.query else ""), status_code=307)
    elif WEB_DIR.is_dir():
        app.mount("/", PageFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
