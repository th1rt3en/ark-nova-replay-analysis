"""The routes of the profile pictures (`accounts/avatars.py`): `POST /api/avatars` {image: base64 JPEG}, `POST /api/avatars/animal` {animal: "A514"} (or "S202", a person of the sponsor cards) and `POST /api/avatars/remove` for the logged-in player, `GET /api/avatars/<account>/<hash>.jpg`
for everybody, `POST /api/admin/avatars` {account, action: remove | block | allow} for the admins (written to the audit log)."""
import json
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from ark_nova.accounts.avatars import MAX_BODY, AvatarService
from ark_nova.accounts.service import AccountError, AccountService
from ark_nova.api.accounts import json_body, session_token


def add_routes(app: FastAPI, avatars: AvatarService, accounts: AccountService, roles, allowed_origins: list[str]) -> None:
    async def who(request: Request):
        acc = await run_in_threadpool(accounts.account_for, session_token(request))
        if acc is None:
            raise AccountError(401, "not_logged_in", "Log in first.")
        return acc

    def fresh(account_id: str) -> dict:
        acc = accounts.store.by_id(account_id)
        return {"account": {**accounts.public(acc), "roles": roles.roles_of(acc)}}          # (what `/api/auth/me` answers)

    @app.post("/api/avatars")
    async def upload(request: Request):
        body = await json_body(request, allowed_origins, MAX_BODY)
        acc = await who(request)
        await run_in_threadpool(avatars.upload, acc, body.get("image"))
        return await run_in_threadpool(fresh, acc.id)

    @app.post("/api/avatars/animal")
    async def animal(request: Request):
        body = await json_body(request, allowed_origins)
        acc = await who(request)
        await run_in_threadpool(avatars.choose_animal, acc, body.get("animal"))
        return await run_in_threadpool(fresh, acc.id)

    @app.post("/api/avatars/remove")
    async def remove(request: Request):
        await json_body(request, allowed_origins)
        acc = await who(request)
        await run_in_threadpool(avatars.remove, acc.id)
        return await run_in_threadpool(fresh, acc.id)

    @app.get("/api/avatars/{account_id}/{name}.jpg")
    def picture(account_id: str, name: str):
        data = avatars.picture(account_id, name)
        if data is None:
            return JSONResponse(status_code=404, content={"status": "no_picture", "message": "No such picture."}, headers={"Cache-Control": "no-store"})
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'"})

    @app.post("/api/admin/avatars")
    async def moderate(request: Request):
        body = await json_body(request, allowed_origins)
        actor = await run_in_threadpool(accounts.account_for, session_token(request))
        await run_in_threadpool(roles.require, actor, "admin")
        action, target = body.get("action"), await run_in_threadpool(accounts.store.by_id, str(body.get("account") or ""))
        if action not in ("remove", "block", "allow"):
            raise AccountError(422, "bad_action", "The action must be remove, block or allow.")
        if target is None or target.deleted_at:
            raise AccountError(404, "no_player", "No such player.")
        await run_in_threadpool(*((avatars.remove, target.id) if action == "remove" else (avatars.block, target.id, action == "block")))
        await run_in_threadpool(accounts.store.add_audit, datetime.now(timezone.utc).isoformat(), actor.id, "picture_" + action, target.id, json.dumps({}))
        return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})
