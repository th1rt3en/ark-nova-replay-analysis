"""The routes of the tournaments, series and tournament matches (docs/casting_plan.md, section 4): `/api/tournaments...`, `/api/series/...`, `/api/matches/...`, and of the
casters' registrations (section 5): `/api/casting/...`.
They only translate HTTP to `MatchService`. Reading a tournament or a match is public (nothing in it is secret); every change needs the account cookie (and the rules of the
service: admins create and edit, the two players set and confirm the time and press Ready). The POSTs pass the origin check of the account routes."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ark_nova.accounts.service import AccountService
from ark_nova.api.accounts import json_body, session_token
from ark_nova.api.ratelimit import client_key
from ark_nova.tournaments.cast import CastService
from ark_nova.tournaments.casters import CasterService
from ark_nova.tournaments.service import MatchService, TournamentError

NO_STORE = {"Cache-Control": "no-store"}


def add_routes(app: FastAPI, accounts: AccountService, matches: MatchService, allowed_origins: list[str], casters: CasterService = None, cast: CastService = None) -> None:
    @app.exception_handler(TournamentError)
    async def _tournament_error(_: Request, e: TournamentError):
        return JSONResponse(status_code=e.status, content={"status": e.code, "message": e.message})

    async def who(request: Request):
        return await run_in_threadpool(accounts.account_for, session_token(request))

    async def act(request: Request, fn, *args, body_keys=()):
        body = await json_body(request, allowed_origins)
        acc = await who(request)
        return JSONResponse(await run_in_threadpool(fn, acc, *args, *[body.get(k) for k in body_keys]), headers=NO_STORE)

    # ---- tournaments
    @app.get("/api/tournaments")
    async def list_tournaments(request: Request):
        return JSONResponse({"tournaments": await run_in_threadpool(matches.tournament_list, await who(request))}, headers=NO_STORE)

    @app.post("/api/tournaments")
    async def create_tournament(request: Request):
        return await act(request, matches.create_tournament, body_keys=("name", "settings", "registration"))

    @app.get("/api/tournaments/{tournament_id}")
    async def get_tournament(request: Request, tournament_id: str):
        return JSONResponse(await run_in_threadpool(matches.of_tournament, tournament_id, await who(request)), headers=NO_STORE)

    @app.post("/api/tournaments/{tournament_id}")
    async def edit_tournament(request: Request, tournament_id: str):
        return await act(request, matches.edit_tournament, tournament_id, body_keys=("name", "settings", "registration", "reason"))

    # ---- the players sign up (plan section 11)
    @app.post("/api/tournaments/{tournament_id}/register")
    async def register(request: Request, tournament_id: str):
        return await act(request, matches.register, tournament_id)

    @app.post("/api/tournaments/{tournament_id}/unregister")
    async def unregister(request: Request, tournament_id: str):
        return await act(request, matches.unregister, tournament_id)

    @app.post("/api/tournaments/{tournament_id}/check_in")
    async def check_in(request: Request, tournament_id: str):
        return await act(request, matches.check_in, tournament_id)

    @app.get("/api/tournaments/{tournament_id}/results")
    async def results(request: Request, tournament_id: str):
        acc = await who(request)
        return JSONResponse(await run_in_threadpool(matches.results, acc, tournament_id), headers=NO_STORE)

    @app.post("/api/tournaments/{tournament_id}/matches")
    async def create_match(request: Request, tournament_id: str):
        return await act(request, matches.create_match, tournament_id, body_keys=("a", "b", "label", "settings", "first"))

    @app.post("/api/tournaments/{tournament_id}/series")
    async def create_series(request: Request, tournament_id: str):
        return await act(request, matches.create_series, tournament_id, body_keys=("a", "b", "format", "label", "settings", "stage_id", "round", "games", "maps"))

    @app.get("/api/tournaments/{tournament_id}/audit")
    async def tournament_audit(request: Request, tournament_id: str):
        return JSONResponse({"audit": await run_in_threadpool(matches.audit, await who(request), tournament_id)}, headers=NO_STORE)

    # ---- entrants and stages (docs/tournament_revamp_plan.md T0)
    @app.post("/api/tournaments/{tournament_id}/entrants")
    async def add_entrant(request: Request, tournament_id: str):
        return await act(request, matches.add_entrant, tournament_id, body_keys=("player", "seed"))

    @app.post("/api/entrants/{entrant_id}")
    async def edit_entrant(request: Request, entrant_id: str):
        return await act(request, matches.edit_entrant, entrant_id, body_keys=("status", "seed", "group", "reason"))

    @app.post("/api/tournaments/{tournament_id}/stages")
    async def create_stage(request: Request, tournament_id: str):
        return await act(request, matches.create_stage, tournament_id, body_keys=("stage",))

    @app.post("/api/stages/{stage_id}")
    async def edit_stage(request: Request, stage_id: str):
        return await act(request, matches.edit_stage, stage_id, body_keys=("name", "settings", "rounds", "reason"))

    @app.post("/api/stages/{stage_id}/draw")
    async def draw_stage(request: Request, stage_id: str):
        """The draw of a generated stage {players: optional usernames in seed order}."""
        return await act(request, matches.draw_stage, stage_id, body_keys=("players",))

    @app.get("/api/stages/{stage_id}/standings")
    async def stage_standings(request: Request, stage_id: str):
        """The standings of a round robin / league stage (public; computed from the results every time)."""
        return JSONResponse(await run_in_threadpool(matches.standings, stage_id), headers=NO_STORE)

    @app.post("/api/stages/{stage_id}/deadline")
    async def extend_deadline(request: Request, stage_id: str):
        return await act(request, matches.extend_deadline, stage_id, body_keys=("round", "deadline", "reason"))

    # ---- series
    @app.get("/api/series/{series_id}")
    async def get_series(series_id: str):
        return JSONResponse(await run_in_threadpool(matches.series_view, series_id), headers=NO_STORE)

    @app.post("/api/series/{series_id}/cancel")
    async def cancel_series(request: Request, series_id: str):
        body = await json_body(request, allowed_origins)                         # (the origin check)
        del body
        return JSONResponse(await run_in_threadpool(matches.cancel, await who(request), "series", series_id), headers=NO_STORE)

    # ---- matches
    @app.get("/api/matches/mine")
    async def my_matches(request: Request):
        return JSONResponse({"matches": await run_in_threadpool(matches.mine, await who(request))}, headers=NO_STORE)

    @app.get("/api/matches/{match_id}")
    async def get_match(request: Request, match_id: str):
        return JSONResponse(await run_in_threadpool(matches.view, match_id, await who(request)), headers=NO_STORE)

    @app.post("/api/matches/{match_id}/edit")
    async def edit_match(request: Request, match_id: str):
        return await act(request, matches.edit_match, match_id, body_keys=("label", "settings", "first", "a", "b"))

    @app.post("/api/matches/{match_id}/cancel")
    async def cancel_match(request: Request, match_id: str):
        await json_body(request, allowed_origins)
        return JSONResponse(await run_in_threadpool(matches.cancel, await who(request), "match", match_id), headers=NO_STORE)

    @app.post("/api/matches/{match_id}/reset")
    async def reset_match(request: Request, match_id: str):
        return await act(request, matches.reset, match_id)

    @app.post("/api/matches/{match_id}/map_step")
    async def map_step(request: Request, match_id: str):
        """{kind: ban | pick | offer | take, maps: a map id (two for an offer), side: for an admin who makes the step for a player}"""
        return await act(request, matches.map_step, match_id, body_keys=("kind", "maps", "side"))

    @app.post("/api/matches/{match_id}/maps")
    async def set_game_maps(request: Request, match_id: str):
        """An admin sets the maps of the game {a, b, reason}."""
        return await act(request, matches.set_game_maps, match_id, body_keys=("a", "b", "reason"))

    @app.post("/api/matches/{match_id}/time")
    async def set_time(request: Request, match_id: str):
        return await act(request, matches.set_time, match_id, body_keys=("time",))

    @app.post("/api/matches/{match_id}/confirm_time")
    async def confirm_time(request: Request, match_id: str):
        return await act(request, matches.confirm_time, match_id, body_keys=("time",))

    @app.post("/api/matches/{match_id}/ready")
    async def ready(request: Request, match_id: str):
        body = await json_body(request, allowed_origins)
        acc = await who(request)
        return JSONResponse(await run_in_threadpool(matches.ready, acc, match_id, body.get("ready", True) is not False), headers=NO_STORE)

    if casters is None:
        return

    # ---- caster registrations
    @app.get("/api/casting/board")
    async def casting_board(request: Request):
        return JSONResponse(await run_in_threadpool(casters.board, await who(request)), headers=NO_STORE)

    @app.post("/api/casting/register")
    async def casting_register(request: Request):
        body = await json_body(request, allowed_origins)
        acc = await who(request)
        kind = "series" if body.get("series") else "match"
        return JSONResponse(await run_in_threadpool(casters.register, acc, kind, body.get(kind)), headers=NO_STORE)

    @app.get("/api/casting/requests")
    async def casting_requests(request: Request):
        return JSONResponse({"requests": await run_in_threadpool(casters.requests, await who(request))}, headers=NO_STORE)

    for name in ("withdraw", "approve", "reject", "revoke"):
        def route(fn):
            async def decide(request: Request, reg_id: str):
                return await act(request, fn, reg_id)
            return decide
        app.post(f"/api/casting/registrations/{{reg_id}}/{name}", name=f"casting_{name}")(route(getattr(casters, name)))

    if cast is None:
        return

    # ---- passphrases and the caster view's unlocking (section 6): no route logs its body, every answer is no-store
    @app.post("/api/casting/registrations/{reg_id}/passphrase")
    async def show_passphrase(request: Request, reg_id: str):
        return await act(request, cast.show, reg_id)

    @app.post("/api/casting/registrations/{reg_id}/passphrase/regenerate")
    async def regenerate_passphrase(request: Request, reg_id: str):
        return await act(request, cast.regenerate, reg_id)

    @app.get("/api/cast/{game_id}/status")
    async def cast_status(request: Request, game_id: str):
        return JSONResponse(await run_in_threadpool(cast.status, await who(request), game_id), headers=NO_STORE)

    @app.post("/api/cast/{game_id}/unlock")
    async def cast_unlock(request: Request, game_id: str):
        body = await json_body(request, allowed_origins)
        acc = await who(request)
        return JSONResponse(await run_in_threadpool(cast.unlock, acc, game_id, body.get("passphrase"), client_key(request)), headers=NO_STORE)

    @app.post("/api/cast/{game_id}/ticket")
    async def cast_ticket(request: Request, game_id: str):
        await json_body(request, allowed_origins)
        acc = await who(request)
        return JSONResponse(await run_in_threadpool(cast.ticket, acc, game_id, request.headers.get("x-cast-session")), headers=NO_STORE)

    @app.get("/api/cast/{game_id}/view")
    async def cast_view(request: Request, game_id: str):
        return JSONResponse(await run_in_threadpool(cast.view, await who(request), game_id, request.headers.get("x-cast-session")), headers=NO_STORE)

    @app.get("/api/cast/{game_id}/log")
    async def cast_log(request: Request, game_id: str):
        return JSONResponse(await run_in_threadpool(cast.log, await who(request), game_id, request.headers.get("x-cast-session")), headers=NO_STORE)

    @app.get("/api/casting/attempts")
    async def cast_attempts(request: Request, game: str = ""):
        return JSONResponse({"rows": await run_in_threadpool(cast.attempts, await who(request), game)}, headers=NO_STORE)

    @app.post("/api/casting/locks/clear")
    async def cast_clear(request: Request):
        return await act(request, cast.clear, body_keys=("account", "game"))
