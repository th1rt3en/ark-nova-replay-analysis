"""Run the website with the local `log_examples/` first (every table with a file there counts as indexed and logged); other tables go to
BigQuery / GCS when they are available.

Usage: python scripts/dev_server.py [--port 8000] [--no-live]
Live games are always on (owner 2026-12-17): in-memory twins of the keeper, the registry and the archive (the Adventure Playground, /play.html; no socket server,
the page asks every 2 seconds; games are lost on restart). --no-live switches them off; --live is still accepted and changes nothing.
Maps and the Marine Worlds flag are inferred from the log, as the replay config does in tests.
"""
import argparse
import os
from pathlib import Path

import uvicorn

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.storage.index import TableRecord
from ark_nova.storage.logs import LogNotFound

LOG_DIR = Path(__file__).resolve().parents[1] / "log_examples"


def _remote_index(settings: Settings):
    """BigQuery / GCS for the tables that are not in log_examples (needs the `gcp` extra and gcloud credentials); None when unavailable."""
    try:
        from ark_nova.storage.index import BigQueryIndex
        from ark_nova.storage.logs import GcsLogStore
        return BigQueryIndex(settings.bq_table, settings.bq_logs_table, settings.bq_index_table), GcsLogStore(settings.gcs_bucket)
    except Exception as ex:                                  # noqa: BLE001
        print(f"BigQuery / GCS not available ({ex}): only the tables in log_examples work")
        return None, None


class _PlaceholderElos(dict):
    """Local only: every player has the Elo 123, so the Elo pill of the player boxes can be seen without BigQuery."""
    def __bool__(self):
        return True

    def get(self, key, default=None):
        return 123


class LocalIndex:
    def __init__(self, remote=None):
        self.remote = remote

    def find(self, table_id, fallback=True):
        if (LOG_DIR / f"{table_id}.json").exists():
            return TableRecord(table_id, f"{table_id}.json", elos=_PlaceholderElos())           # (placeholder Elo 123 for every player, local only; maps are inferred from the log, or read from data_manual/sample_maps.json)
        return self.remote.find(table_id) if self.remote is not None else None


class LocalLogs:
    def __init__(self, remote=None):
        self.remote = remote

    def read(self, gcs_path, table_id):
        path = LOG_DIR / gcs_path
        if path.exists():
            return path.read_bytes()
        if self.remote is not None:
            return self.remote.read(gcs_path, table_id)
        raise LogNotFound(gcs_path)


class LocalFinder:
    """The random game of Scavenging out of `log_examples/` (each log looked at is read: a second or two). The Elo filter does nothing here: the local copies have no Elo."""
    def __init__(self, service):
        self.service = service

    def pick(self, f, skip=None):
        import random
        tables = [p.stem for p in LOG_DIR.glob("*.json") if p.stem.isdigit() and p.stem != skip]
        random.shuffle(tables)
        for t in tables[:20]:
            try:
                src = self.service.source(t)
            except Exception as ex:                                  # noqa: BLE001
                print(f"scavenging: table {t} left out ({ex})")
                continue
            p, o = src.public, src.outcome
            if o["conceded"] is not None or None in o["scores"] or (f["max_diff"] is not None and abs(o["scores"][0] - o["scores"][1]) > f["max_diff"]):
                continue
            if (f["marine_worlds"] is not None and p["marine_worlds"] != f["marine_worlds"]) or (f["maps"] and any(x["map"] not in f["maps"] for x in p["players"])) \
                    or (f["date_from"] and (p["date"] or "") < f["date_from"]) or (f["date_to"] and (p["date"] or "9") > f["date_to"]):
                continue
            return dict(p, result=o)
        return None


PLANNING_DIR = Path(__file__).resolve().parents[1] / "data_manual" / "planning"
PLANNING_SHEETS = ("visibility", "reversibility")


def _planning_routes(app) -> None:
    """Development only: `web/planning.html` reads and saves the planning sheets (data_manual/planning/*.json, 4 space indent) through these."""
    import json

    from fastapi import HTTPException, Request
    from fastapi.responses import JSONResponse

    @app.get("/api/dev/planning/{name}")
    def get_sheet(name: str):
        if name not in PLANNING_SHEETS or not (PLANNING_DIR / f"{name}.json").exists():
            raise HTTPException(404)
        return JSONResponse(json.loads((PLANNING_DIR / f"{name}.json").read_text(encoding="utf-8")))

    @app.put("/api/dev/planning/{name}")
    async def put_sheet(name: str, request: Request):
        if name not in PLANNING_SHEETS:
            raise HTTPException(404)
        sheet = await request.json()
        if not isinstance(sheet, dict) or not isinstance(sheet.get("items"), list) or sheet.get("sheet") != name:
            raise HTTPException(422, "not a planning sheet")
        (PLANNING_DIR / f"{name}.json").write_text(json.dumps(sheet, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
        return {"ok": True}

    @app.post("/api/dev/minigames/rollover")
    def dev_rollover(day: str | None = None):
        """Development only: create today's (or `day`'s) puzzles now instead of waiting for the cron trigger."""
        return {"day": day or app.state.minigames.today(), "games": app.state.minigames.rollover(day)}

    routes = app.router.routes                       # the static files are mounted at "/": these routes must come first
    mine = [r for r in routes if getattr(r, "path", "").startswith("/api/dev/")]
    app.router.routes[:] = mine + [r for r in routes if r not in mine]


def _minigames(index, logs):
    """The mini games of src/ark_nova/minigames/manifest.json on the local logs: puzzles come from the tables in log_examples, results are kept in build/minigames_dev.sqlite."""
    import json

    from ark_nova.minigames.platform.contract import GameLog
    from ark_nova.minigames.platform.manifest import load_games, load_manifest
    from ark_nova.minigames.platform.service import MiniGameService
    from ark_nova.minigames.platform.sources import ListSourceIndex
    from ark_nova.minigames.platform.store import SqliteStore
    from ark_nova.storage.elos import BigQueryElos
    elos = BigQueryElos(Settings().bq_table)                  # (the Elo of the players: BigQuery when it can be reached, else none)

    def read_log(table_id):
        rec = index.find(table_id)
        if rec is None or not rec.logged:
            raise LookupError(f"no log for table {table_id}")
        return GameLog(json.loads(logs.read(rec.gcs_path, table_id)), table_id, record=rec, elos=elos.get(table_id))

    db = Path(__file__).resolve().parents[1] / "build" / "minigames_dev.sqlite"
    db.parent.mkdir(exist_ok=True)
    entries = load_manifest()
    tables = [int(p.stem) for p in LOG_DIR.glob("*.json") if p.stem.isdigit()]
    return MiniGameService(SqliteStore(str(db)), ListSourceIndex(tables), read_log, load_games(entries), entries)


def _accounts():
    """Accounts on a local SQLite file (build/accounts_dev.sqlite). BGA player ids to try the signup with: 89107474 (Xiao93), 111 / 222 / 333 (three players named
    Eagles Gaming); the real BGA data is only read in production."""
    from ark_nova.accounts.seeds import BgaPlayer, ListSeedIndex
    from ark_nova.accounts.service import AccountService
    from ark_nova.accounts.store import SqliteStore

    db = Path(__file__).resolve().parents[1] / "build" / "accounts_dev.sqlite"
    db.parent.mkdir(exist_ok=True)
    seeds = ListSeedIndex([BgaPlayer("89107474", "Xiao93", 447.53, 1683, 410, "2026-10-08T17:54:00+00:00"),
                           BgaPlayer("111", "Eagles Gaming", 300.2, 1500, 20, "2025-01-01T00:00:00+00:00"), BgaPlayer("222", "Eagles Gaming", 512.9, 1600, 90, "2026-09-01T00:00:00+00:00"),
                           BgaPlayer("333", "Eagles Gaming", 150.0, 1400, 3, "2024-01-01T00:00:00+00:00")])
    from ark_nova.accounts.mailer import FileMailer
    mail_dir = db.parent / "mail_dev"                    # the emails are written here and their link printed (docs/email_sso_plan.md): nothing is sent
    return AccountService(SqliteStore(str(db)), seeds, mailer=FileMailer(mail_dir))


def build_app():
    os.environ.setdefault("DRAFT_MAPS", "1")                                  # (the sandbox also offers the maps that are being prepared, data/draft_maps.json; here, not below: `Start Ark Nova.bat` comes in through dev_server_nocache.py)
    settings = Settings(accounts_db=str(Path(__file__).resolve().parents[1] / "build" / "accounts_dev.sqlite"))      # (the tournaments and their templates are kept in this file too: without it they are gone at a restart)
    index, logs = _remote_index(settings)
    accounts = _accounts()
    live = None
    if os.environ.get("DEV_LIVE", "1") != "0":                               # (on unless --no-live: `--reload` builds the app in a child process, which reads this)
        from ark_nova.live import archive as arch, registry as reg
        from ark_nova.live.fake import FakeKeeper
        from ark_nova.live.service import LiveService
        live = LiveService(FakeKeeper(), engine_version="dev", registry=reg.FakeRegistry(), archive=arch.FakeArchive(), ratings=accounts.store)
    local_index, local_logs = LocalIndex(index), LocalLogs(logs)
    from ark_nova.storage.forks import FileForkStore
    forks_dir = Path(__file__).resolve().parents[1] / "build" / "forks"            # (forks exported as replays: build/forks/<table>/<n>.json.gz)
    app = create_app(settings, local_index, local_logs, live=live, minigames=_minigames(local_index, local_logs), accounts=accounts, fork_store=FileForkStore(forks_dir))
    if app.state.scavenging is not None:
        app.state.scavenging.finder = LocalFinder(app.state.scavenging)
    _planning_routes(app)

    @app.middleware("http")
    async def no_browser_cache(request, call_next):          # the files under web/ change all the time here: the browser must fetch them fresh on every load (no stale ES modules / CSS)
        response = await call_next(request)
        if not request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response
    return app


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1", help="address to listen on; 0.0.0.0 makes the server reachable from other devices on the network (it can then also save the planning sheets for them)")
    ap.add_argument("--reload", action="store_true", help="restart the server when a Python file under src/ changes (the web/ files are always read from disk)")
    ap.add_argument("--live", action="store_true", help="(the default: live games are always on; kept so older commands still work)")
    ap.add_argument("--no-live", action="store_true", help="switch the live games off (the Adventure Playground and play.html then say they are not available)")
    args = ap.parse_args()
    os.environ["DEV_LIVE"] = "0" if args.no_live else "1"
    if args.reload:
        uvicorn.run("dev_server:build_app", factory=True, app_dir=str(Path(__file__).resolve().parent), host=args.host, port=args.port,
                    reload=True, reload_dirs=[str(Path(__file__).resolve().parents[1] / "src")], reload_includes=["*.py", "*.json"])
    else:
        uvicorn.run(build_app(), host=args.host, port=args.port)
