"""The admin routes of the account roles (docs/casting_plan.md, section 3): `/api/admin/roles`, `/api/admin/accounts?q=` (the account picker), `/api/admin/audit`, `/api/admin/games/{id}` (+ `/pause`, `/resume`, `/clock`, `/rewind`: tournament games only). Every route needs the account cookie of an admin (401 without a
login, one plain 403 otherwise); the POSTs pass the origin check of the account routes. No route grants a role by a secret: the first admin is written by `scripts/grant_role.py`.

(`/api/admin/online` and `/api/admin/stats` in `api/main.py` are something else: the site statistics, behind `X-Admin-Secret`.)
"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ark_nova.accounts.roles import RoleService
from ark_nova.accounts.service import AccountService
from ark_nova.api.accounts import json_body, session_token

import json
from datetime import datetime, timezone

NO_STORE = {"Cache-Control": "no-store"}


def add_routes(app: FastAPI, accounts: AccountService, roles: RoleService, allowed_origins: list[str], live=None) -> None:
    def who(request: Request):
        return accounts.account_for(session_token(request))

    # ---- the Games tab: an admin's tools for a tournament game (docs/admin_games_plan.md; only when live games are on) ----
    if live is not None:
        from ark_nova.api.live import _map
        from ark_nova.live.keeper import LiveError

        def audit_game(acc, action: str, game_id: str, detail: dict) -> None:
            try:
                roles.store.add_audit(datetime.now(timezone.utc).isoformat(), acc.id, action, game_id, json.dumps(detail, separators=(",", ":")))
            except Exception:                                                  # noqa: BLE001 (the change is made; the keeper and the pages have it)
                pass

        async def admin_of(request: Request):
            acc = await run_in_threadpool(who, request)
            roles.require(acc, "admin")
            return acc

        async def game_call(fn, *args):
            try:
                return JSONResponse(await run_in_threadpool(fn, *args), headers=NO_STORE)
            except (LiveError, ValueError) as e:
                return _map(e)

        @app.get("/api/admin/games/{game_id}")
        async def admin_game(request: Request, game_id: str):
            acc = await admin_of(request)
            return await game_call(live.admin_game, game_id, acc.id)

        @app.post("/api/admin/games/{game_id}/pause")
        async def admin_pause(request: Request, game_id: str):
            body = await json_body(request, allowed_origins)
            acc = await admin_of(request)
            out = await game_call(live.admin_pause, game_id, acc, body.get("reason"))
            if out.status_code == 200:
                audit_game(acc, "game_pause", game_id, {"reason": body.get("reason")})
            return out

        @app.post("/api/admin/games/{game_id}/resume")
        async def admin_resume(request: Request, game_id: str):
            await json_body(request, allowed_origins)
            acc = await admin_of(request)
            out = await game_call(live.admin_resume, game_id, acc)
            if out.status_code == 200:
                audit_game(acc, "game_resume", game_id, {})
            return out

        @app.post("/api/admin/games/{game_id}/clock")
        async def admin_clock(request: Request, game_id: str):
            body = await json_body(request, allowed_origins)
            acc = await admin_of(request)
            out = await game_call(live.admin_clock_max, game_id, acc, body.get("seats") or [])
            if out.status_code == 200:
                audit_game(acc, "game_clock_max", game_id, {"seats": body.get("seats")})
            return out

        @app.post("/api/admin/games/{game_id}/rewind")
        async def admin_rewind(request: Request, game_id: str):
            body = await json_body(request, allowed_origins)
            acc = await admin_of(request)
            before = await game_call(live.admin_game, game_id, acc.id)              # (the moves that go: the audit log keeps them)
            out = await game_call(live.admin_rewind, game_id, acc, body.get("to_version"), body.get("reason"))
            if out.status_code == 200:
                try:
                    k = int(body.get("to_version"))
                    gone = [m for m in json.loads(before.body)["moves"] if m["n"] > k]
                except Exception:                                              # noqa: BLE001
                    gone = []
                audit_game(acc, "game_rewind", game_id, {"to_version": body.get("to_version"), "reason": body.get("reason"), "moves": gone})
            return out

    @app.get("/api/admin/roles")
    async def list_roles(request: Request):
        acc = await run_in_threadpool(who, request)
        return JSONResponse({"holders": await run_in_threadpool(roles.listing, acc)}, headers=NO_STORE)

    @app.post("/api/admin/roles")
    async def change_role(request: Request):
        body = await json_body(request, allowed_origins)
        acc = await run_in_threadpool(who, request)
        if body.get("action") == "revoke":
            out = await run_in_threadpool(roles.revoke, acc, body.get("account"), body.get("role"))
        elif body.get("action") == "grant":
            out = await run_in_threadpool(roles.grant, acc, body.get("account"), body.get("role"))
        else:
            roles.require(acc, "admin")                                              # (an outsider learns nothing about the body's shape)
            return JSONResponse(status_code=422, content={"status": "bad_action", "message": "The action must be grant or revoke."})
        return JSONResponse(out, headers=NO_STORE)

    @app.get("/api/admin/accounts/directory")
    async def account_directory(request: Request, q: str = "", role: str = "", sort: str = "name",
                                descending: bool = False, page: int = 0):
        acc = await run_in_threadpool(who, request)
        result = await run_in_threadpool(roles.directory, acc, q, role, sort, descending, page)
        return JSONResponse(result, headers=NO_STORE)

    @app.get("/api/admin/accounts")
    async def search_accounts(request: Request, q: str = "", limit: int = 10):
        acc = await run_in_threadpool(who, request)
        return JSONResponse({"accounts": await run_in_threadpool(roles.search, acc, q, limit)}, headers=NO_STORE)

    @app.get("/api/admin/audit")
    async def audit(request: Request, limit: int = 100):
        acc = await run_in_threadpool(who, request)
        return JSONResponse({"rows": await run_in_threadpool(roles.audit, acc, limit)}, headers=NO_STORE)
