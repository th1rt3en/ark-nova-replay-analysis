"""The routes of Scavenging (`live/scavenging.py`): `/api/scavenging...`. Everything but the settings needs a logged-in account."""
import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ark_nova.api.accounts import same_origin
from ark_nova.live.keeper import LiveError
from ark_nova.live.lobbies import LobbyError
from ark_nova.live.scavenging import ScavengeService
from ark_nova.live.service import IllegalMove, RatedRefused


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"status": code, "message": message})


def add_routes(app: FastAPI, service: ScavengeService, allowed_origins: list[str], read_body) -> None:
    """`read_body(request)`: the body, unpacked when it is gzipped (a log is some 10 MB; api/main.py `_body`)."""
    async def call(request: Request, fn, post: bool):
        try:
            accounts = getattr(request.app.state, "accounts", None)
            account = await run_in_threadpool(accounts.account_for, request.cookies.get("ark_session")) if accounts is not None else None
            if account is None:                                      # (before the body: a log is large)
                raise LobbyError("Log in to scavenge a game.", 401, "login_needed")
            body = {}
            if post:
                if not same_origin(request, allowed_origins):
                    raise LobbyError("This request did not come from the site.", 403, "bad_origin")
                try:
                    body = json.loads(await read_body(request) or b"{}")
                except ValueError:
                    raise LobbyError("The body must be JSON.", 422, "bad_json")
                if not isinstance(body, dict):
                    raise LobbyError("The body must be a JSON object.", 422, "bad_json")
            return JSONResponse(await run_in_threadpool(fn, account, body), headers={"Cache-Control": "no-store"})
        except RatedRefused as e:
            return _error(e.status, "rated", str(e))
        except IllegalMove as e:
            return _error(422, "illegal", str(e))
        except LobbyError as e:
            return _error(e.status or 409, e.code, str(e))
        except LiveError:
            return _error(502, "keeper_failed", "The game keeper could not be reached, try again.")

    @app.get("/api/scavenging/config")
    async def scavenging_config():
        return service.config()

    @app.get("/api/scavenging/games/{table_id}")
    async def scavenging_game(table_id: str, request: Request):
        return await call(request, lambda a, b: service.look(table_id), False)

    @app.post("/api/scavenging/games/{table_id}")
    async def scavenging_read(table_id: str, request: Request):
        """{log, index?, base_projects?, maps?} (a log the browser has) -> the game, as GET answers it."""
        return await call(request, lambda a, b: service.read(table_id, b), True)

    @app.post("/api/scavenging/find")
    async def scavenging_find(request: Request):
        return await call(request, lambda a, b: service.find(b), True)

    @app.post("/api/scavenging/tables")
    async def scavenging_table(request: Request):
        """{table_id, rated, time_control} -> the lobby (`needs_log` in it: the site has no log of the game, the host brings it when the game starts)."""
        return await call(request, lambda a, b: service.create(a, b), True)

    @app.post("/api/scavenging/lobbies/{lobby_id}/log")
    async def scavenging_log(lobby_id: str, request: Request):
        """{log?, index?, base_projects?, maps?} of the lobby's game, from the host -> the lobby. 409 `needs_log`: no log sent and the site has none."""
        return await call(request, lambda a, b: service.bring(a, lobby_id, b), True)
