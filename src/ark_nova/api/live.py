"""The routes of the live games (docs/live_game_plan.md section 6). The seat token comes in the `X-Seat-Token` header (or `token` in the body), never in the query: URLs end up in the request logs."""
import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ark_nova.live import bundle
from ark_nova.live.keeper import AlreadyExists, Forbidden, LiveError, NoSuchTable, StaleVersion, TableEnded
from ark_nova.live.service import AbandonRefused, CastRefused, EngineStopped, IllegalMove, LiveService, NotReplayable, NotStarted, Paused, RatedRefused

MAX_BODY = 20_000
GAME_ID = r"^(E\d{1,9}|p\d{10,})$"


def _error(status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"status": code, "message": message, **extra})


def _map(e: Exception) -> JSONResponse:
    if isinstance(e, StaleVersion):
        return _error(409, "stale", "Another move got in first: refresh and choose again.", current_version=e.current_version)
    if isinstance(e, TableEnded):
        return _error(409, "ended", "This game has ended.", game_status=e.status_now)
    if isinstance(e, NotReplayable):
        msg = "This game is not over yet: its replay opens when it has ended." if e.game_status in ("waiting", "playing") else "This game ended without a record to replay."
        return _error(409, "not_replayable", msg, game_status=e.game_status)
    if isinstance(e, NotStarted):
        return _error(409, "not_started", str(e))
    if isinstance(e, Paused):                                     # (not 409: the play page reads that as "another move got in first")
        return _error(423, "paused", str(e))
    if isinstance(e, NoSuchTable):
        return _error(404, "no_game", "No such game.")
    if isinstance(e, Forbidden):
        return _error(403, "forbidden", str(e))
    if isinstance(e, RatedRefused):
        return _error(e.status, "rated", str(e))
    if isinstance(e, IllegalMove):
        if e.status == 413:                                       # (the body was too large: that is not an illegal move)
            return _error(413, "too_large", str(e))
        return _error(422, "illegal", str(e))                    # (other statuses some refusals carry, e.g. 409, stay 422: the play page reads a 409 as "another move got in first")
    if isinstance(e, CastRefused):
        return _error(e.status or 409, "cast", str(e))
    if isinstance(e, AbandonRefused):
        return _error(e.status or 409, "abandon", str(e), **e.body)
    if isinstance(e, EngineStopped):
        return _error(503, "engine_stopped", str(e))
    if isinstance(e, AlreadyExists):
        return _error(409, "exists", str(e))
    return _error(502, "keeper_failed", "The game keeper could not be reached, try again.")


def add_routes(app: FastAPI, service: LiveService, ws_base: str = "") -> None:
    import re
    valid = re.compile(GAME_ID)

    async def body_of(request: Request) -> dict:
        raw = await request.body()
        if len(raw) > MAX_BODY:
            raise IllegalMove("that request is too large", 413)
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            raise IllegalMove("the body must be JSON", 422)
        if not isinstance(data, dict):
            raise IllegalMove("the body must be a JSON object", 422)
        return data

    def token_of(request: Request, body: dict | None = None) -> str | None:
        return request.headers.get("X-Seat-Token") or (body or {}).get("token")      # (never the query: URLs end up in the request logs, security audit F7)

    async def run(fn, *args):
        try:
            return JSONResponse(await run_in_threadpool(fn, *args))
        except (LiveError, ValueError) as e:
            return _map(e)

    async def account_of(request: Request):
        """The logged-in account; the store is asked in the thread pool (with the D1 store it is a network call, which must not hold up the event loop)."""
        accounts = getattr(request.app.state, "accounts", None)
        return await run_in_threadpool(accounts.account_for, request.cookies.get("ark_session")) if accounts is not None else None

    def game_or_404(game_id: str):
        return None if valid.match(game_id) else _error(404, "no_game", "No such game.")

    @app.get("/api/tables/E{number:int}/replay")
    async def recorded_replay(number: int):
        """The replay of a recorded live game of the first kind (`E12`): built from its record, not from a BGA log."""
        return await run(service.recorded_replay, f"E{number}")

    @app.get("/api/tables/p{number:int}/replay")
    async def recorded_replay_by_day(number: int):
        """The same for a table id of the new kind (`p2612200001`: the day and the number of the day)."""
        return await run(service.recorded_replay, f"p{number}")

    @app.get("/api/live/options")
    async def live_options():
        from ark_nova.live.service import options
        return options(service.modes)

    @app.post("/api/games")
    async def create_game(request: Request):
        try:
            body = await body_of(request)
        except LiveError as e:
            return _map(e)
        from ark_nova.live.service import mode_allowed, options
        if not mode_allowed(service.modes, body.get("game_mode")):
            return _error(422, "bad_mode", "This game mode is not available here: " + ", ".join(m["label"] for m in options(service.modes)["game_modes"]) + " only.")
        return await run(service.create, bool(body.get("marine_worlds")), None, body.get("game_mode"), body.get("time_control"), bool(body.get("rated")), await account_of(request), None, None, None, bool(body.get("bdw_maps")), body.get("map_options"), None, bool(body.get("peaceful")), None, False, None, False, bool(body.get("promo_cards")))

    @app.get("/api/games/{game_id}")
    async def lobby(game_id: str):
        return game_or_404(game_id) or await run(service.lobby, game_id)

    @app.post("/api/games/{game_id}/join")
    async def join(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        try:
            body = await body_of(request)
        except LiveError as e:
            return _map(e)
        return await run(service.join, game_id, token_of(request, body) or "", str(body.get("name") or ""), await account_of(request))

    @app.get("/api/live/config")
    async def live_config():
        return {"ws_base": ws_base, "engine_bundle": f"/py/{bundle.file_name()}"}          # (the engine the page may play its own moves with: the code this server runs, live/bundle.py)

    @app.get("/api/games/{game_id}/setup")
    async def setup(game_id: str, request: Request):
        return game_or_404(game_id) or await run(service.skeleton, game_id, token_of(request))

    @app.post("/api/games/{game_id}/preview")
    async def preview(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        try:
            body = await body_of(request)
            if not isinstance(body.get("version"), int) or not isinstance(body.get("action"), dict):
                raise IllegalMove("send {version, action}", 422)
        except LiveError as e:
            return _map(e)
        return await run(service.preview, game_id, token_of(request, body) or "", body["version"], body["action"])

    @app.get("/api/games/{game_id}/elo")
    async def end_elos(game_id: str):
        return game_or_404(game_id) or await run(service.end_elos, game_id)

    @app.get("/api/games/{game_id}/result")
    async def outcome(game_id: str):
        return game_or_404(game_id) or await run(service.outcome, game_id)

    @app.get("/api/games/{game_id}/map")
    async def game_map(game_id: str, map: str = ""):
        """The empty map of a finished Ark960 game, with the placement bonuses it was played with (`map`: which one, when each player chose their own)."""
        return game_or_404(game_id) or await run(service.map_of, game_id, map)

    @app.post("/api/games/{game_id}/study/expire")
    async def study_expire(game_id: str):
        return game_or_404(game_id) or await run(service.study_expire, game_id)

    @app.get("/api/games/{game_id}/log")
    async def game_log(game_id: str, request: Request):
        return game_or_404(game_id) or await run(service.log, game_id, token_of(request))

    @app.get("/api/games/{game_id}/state")
    async def state(game_id: str, request: Request):
        return game_or_404(game_id) or await run(service.view, game_id, token_of(request))

    @app.post("/api/games/{game_id}/actions/batch")
    async def actions_batch(game_id: str, request: Request):              # the moves the page played by itself, in order (live/local.py)
        if (bad := game_or_404(game_id)):
            return bad
        try:
            body = await body_of(request)
            version, moves = body.get("version"), body.get("moves")
            if not isinstance(version, int) or not isinstance(moves, list) or not 0 < len(moves) <= 50 or not all(isinstance(m, dict) and isinstance(m.get("action"), dict) for m in moves):
                raise IllegalMove("send {version, moves: [{action, request_id}]}", 422)
        except LiveError as e:
            return _map(e)
        return await run(service.move_batch, game_id, token_of(request, body) or "", version, moves)

    @app.post("/api/games/{game_id}/actions")
    async def actions(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        try:
            body = await body_of(request)
            version, action = body.get("version"), body.get("action")
            if not isinstance(version, int) or not isinstance(action, dict):
                raise IllegalMove("send {version, action, request_id}", 422)
        except LiveError as e:
            return _map(e)
        return await run(service.move, game_id, token_of(request, body) or "", version, action, body.get("request_id"), bool(body.get("check")), body.get("check_irreversible", True) is not False)

    @app.post("/api/games/{game_id}/timeout")
    async def timeout(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        return await run(service.timeout, game_id, token_of(request) or "")

    @app.post("/api/games/{game_id}/timeout_replay")
    async def timeout_replay(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        return await run(service.timeout_replay, game_id, token_of(request) or "")

    @app.get("/api/games/{game_id}/seat")
    async def my_seat(game_id: str, request: Request):
        """The seat of the logged-in account in a game between accounts (a lobby's game) and its key: the page keeps it in memory, no link carries it. 404 when the account has no seat."""
        if (bad := game_or_404(game_id)):
            return bad
        try:
            seat = await run_in_threadpool(service.seat_for, game_id, await account_of(request))
        except NoSuchTable:                                                  # (the table has ended and is gone from the keeper: the page goes to its result)
            return _error(404, "no_game", "No such game.")
        return JSONResponse(seat) if seat else _error(404, "no_seat", "This account has no seat in this game.")

    @app.get("/api/me/games")
    async def my_games(request: Request, completed: bool = False):
        """The tables of the logged-in account (the way back to a table that was left without its link)."""
        account = await account_of(request)
        if account is None:
            return _error(401, "not_logged_in", "Log in to see your tables.")
        games = await run_in_threadpool(service.completed_games if completed else service.my_games, account)
        return JSONResponse({"games": games}, headers={"Cache-Control": "no-store"})

    @app.get("/api/games/{game_id}/abandon")
    async def abandon_state(game_id: str):
        return game_or_404(game_id) or await run(service.abandon_status, game_id)

    @app.post("/api/games/{game_id}/abandon")
    async def abandon(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        return await run(service.abandon_propose, game_id, token_of(request) or "")

    @app.post("/api/games/{game_id}/abandon/withdraw")
    async def abandon_withdraw(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        return await run(service.abandon_withdraw, game_id, token_of(request) or "")

    @app.post("/api/games/{game_id}/abandon/answer")
    async def abandon_answer(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        try:
            body = await body_of(request)
            if not isinstance(body.get("agree"), bool):
                raise IllegalMove("send {agree: true | false}", 422)
        except LiveError as e:
            return _map(e)
        return await run(service.abandon_answer, game_id, token_of(request, body) or "", body["agree"])

    @app.get("/api/games/{game_id}/stopclock")
    async def stopclock_state(game_id: str):
        return game_or_404(game_id) or await run(service.stopclock_status, game_id)

    for _name, _fn in (("open", "stopclock_open"), ("confirm", "stopclock_confirm"), ("cancel", "stopclock_cancel"), ("resume", "stopclock_resume"), ("idle", "stopclock_idle")):
        def _make(fn_name):
            async def handler(game_id: str, request: Request):
                if (bad := game_or_404(game_id)):
                    return bad
                try:
                    body = await body_of(request)
                except LiveError as e:
                    return _map(e)
                return await run(getattr(service, fn_name), game_id, token_of(request, body) or "")
            return handler
        app.post("/api/games/{game_id}/stopclock/" + _name)(_make(_fn))

    # ---- the casters a seat lets in (casting any table, owner 2026-12-21; the caster's side: /api/cast/{id}/request and /open, api/tournaments.py)
    @app.get("/api/games/{game_id}/casters")
    async def cast_requests(game_id: str, request: Request):
        return game_or_404(game_id) or await run(service.cast_requests, game_id, token_of(request))

    @app.post("/api/games/{game_id}/casters/{account_id}/{what}")
    async def cast_answer(game_id: str, account_id: str, what: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        if what not in ("accept", "decline", "end") or not 0 < len(account_id) <= 40:
            return _error(404, "no_route", "No such route.")
        try:
            body = await body_of(request)
        except LiveError as e:
            return _map(e)
        token = token_of(request, body) or ""
        if what == "end":
            return await run(service.cast_end, game_id, token, account_id)
        return await run(service.cast_answer, game_id, token, account_id, what == "accept")

    @app.post("/api/games/{game_id}/concede")
    async def concede(game_id: str, request: Request):
        if (bad := game_or_404(game_id)):
            return bad
        try:
            body = await body_of(request)
        except LiveError as e:
            return _map(e)
        return await run(service.concede, game_id, token_of(request, body) or "")
