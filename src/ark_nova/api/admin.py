"""The admin routes of the account roles (docs/casting_plan.md, section 3): `/api/admin/roles`, `/api/admin/accounts?q=` (the account picker), `/api/admin/audit`. Every route needs the account cookie of an admin (401 without a
login, one plain 403 otherwise); the POSTs pass the origin check of the account routes. No route grants a role by a secret: the first admin is written by `scripts/grant_role.py`.

(`/api/admin/online` and `/api/admin/stats` in `api/main.py` are something else: the site statistics, behind `X-Admin-Secret`.)
"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ark_nova.accounts.roles import RoleService
from ark_nova.accounts.service import AccountService
from ark_nova.api.accounts import json_body, session_token

NO_STORE = {"Cache-Control": "no-store"}


def add_routes(app: FastAPI, accounts: AccountService, roles: RoleService, allowed_origins: list[str]) -> None:
    def who(request: Request):
        return accounts.account_for(session_token(request))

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

    @app.get("/api/admin/accounts")
    async def search_accounts(request: Request, q: str = "", limit: int = 10):
        acc = await run_in_threadpool(who, request)
        return JSONResponse({"accounts": await run_in_threadpool(roles.search, acc, q, limit)}, headers=NO_STORE)

    @app.get("/api/admin/audit")
    async def audit(request: Request, limit: int = 100):
        acc = await run_in_threadpool(who, request)
        return JSONResponse({"rows": await run_in_threadpool(roles.audit, acc, limit)}, headers=NO_STORE)
