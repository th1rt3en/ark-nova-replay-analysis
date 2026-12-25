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


def add_routes(app: FastAPI, accounts: AccountService, matches: MatchService, allowed_origins: list[str], casters: CasterService = None, cast: CastService = None, internal_secret: str = "") -> None:
    @app.exception_handler(TournamentError)
    async def _tournament_error(_: Request, e: TournamentError):
        return JSONResponse(status_code=e.status, content={"status": e.code, "message": e.message})

    async def who(request: Request):
        return await run_in_threadpool(accounts.account_for, session_token(request))

    def told(fn, *args):
        with matches.telling():
            return fn(*args)

    async def act(request: Request, fn, *args, body_keys=()):
        body = await json_body(request, allowed_origins)
        acc = await who(request)
        return JSONResponse(await run_in_threadpool(told, fn, acc, *args, *[body.get(k) for k in body_keys]), headers=NO_STORE)

    # ---- tournaments
    @app.get("/api/tournaments")
    async def list_tournaments(request: Request):
        """The list page in one answer: `tournaments` (the cards; the admin page reads only these), `circuits` (the edition cards), `mine` (the viewer's series, logged in)."""
        return JSONResponse(await run_in_threadpool(matches.list_page, await who(request)), headers=NO_STORE)

    @app.get("/api/tournaments/circuits")
    async def circuits(request: Request):
        """The circuits (Emu Cup, Ostrich Owlympics, Snark Nova): name, how the editions go (season / month), how many, the years."""
        return JSONResponse({"circuits": await run_in_threadpool(matches.circuits)}, headers=NO_STORE)

    @app.get("/api/tournaments/circuits/{name}")
    async def circuit(request: Request, name: str, year: int | None = None):
        """Every edition of a circuit; `?year=` (a circuit by months): that year's and the yearly summary per player."""
        return JSONResponse(await run_in_threadpool(matches.circuit_view, name, year), headers=NO_STORE)

    @app.post("/api/tournaments")
    async def create_tournament(request: Request):
        return await act(request, matches.create_tournament, body_keys=("name", "settings", "registration"))

    @app.get("/api/tournaments/templates")
    async def template_list(request: Request):
        return JSONResponse({"templates": await run_in_threadpool(matches.template_list, await who(request))}, headers=NO_STORE)

    @app.get("/api/tournaments/templates/{key}")
    async def template(request: Request, key: str):
        return JSONResponse(await run_in_threadpool(matches.template, await who(request), key), headers=NO_STORE)

    @app.post("/api/tournaments/templates/{key}/delete")
    async def delete_template(request: Request, key: str):
        return await act(request, matches.delete_template, key)

    @app.post("/api/tournaments/{tournament_id}/template")
    async def save_template(request: Request, tournament_id: str):
        """{name}: keeps the tournament's settings and stages as a template for the wizard (admins)."""
        return await act(request, matches.save_template, tournament_id, body_keys=("name",))

    @app.post("/api/tournaments/preview")
    async def preview_stages(request: Request):
        """{stages: [{type, name, config}], players, settings?, registration?}: what the stages would make (admins; nothing is stored; the wizard's checks)."""
        return await act(request, matches.preview_stages, body_keys=("stages", "players", "settings", "registration"))

    @app.post("/api/tournaments/build")
    async def build_tournament(request: Request):
        """{name, settings, stages, registration, players}: the admin wizard creates a tournament with its stages (checked by the preview first)."""
        return await act(request, matches.build_tournament, body_keys=("name", "settings", "stages", "registration", "players"))

    @app.get("/api/tournaments/mine")
    async def my_tournaments(request: Request):
        """The viewer's series that are not over, with the next thing to do, and their tournaments (declared before /{tournament_id})."""
        return JSONResponse(await run_in_threadpool(matches.my_tournaments, await who(request)), headers=NO_STORE)

    @app.get("/api/tournaments/{tournament_id}")
    async def get_tournament(request: Request, tournament_id: str):
        return JSONResponse(await run_in_threadpool(matches.of_tournament, tournament_id, await who(request)), headers=NO_STORE)

    @app.post("/api/tournaments/{tournament_id}")
    async def edit_tournament(request: Request, tournament_id: str):
        return await act(request, matches.edit_tournament, tournament_id, body_keys=("name", "settings", "registration", "reason"))

    @app.post("/api/tournaments/{tournament_id}/cancel")
    async def cancel_tournament(request: Request, tournament_id: str):
        """{reason}: the tournament is called off; what was played stays."""
        return await act(request, matches.cancel_tournament, tournament_id, body_keys=("reason",))

    @app.post("/api/tournaments/{tournament_id}/delete")
    async def delete_tournament(request: Request, tournament_id: str):
        """{reason}: takes away a tournament no game was played in."""
        return await act(request, matches.delete_tournament, tournament_id, body_keys=("reason",))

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
        return await act(request, matches.add_entrant, tournament_id, body_keys=("player", "seed", "player_id"))

    @app.post("/api/entrants/{entrant_id}/player_id")
    async def set_player_id(request: Request, entrant_id: str):
        """{player_id}: the account of a player an admin entered by name only."""
        return await act(request, matches.set_player_id, entrant_id, body_keys=("player_id",))

    @app.post("/api/entrants/{entrant_id}")
    async def edit_entrant(request: Request, entrant_id: str):
        return await act(request, matches.edit_entrant, entrant_id, body_keys=("status", "seed", "group", "reason"))

    @app.post("/api/tournaments/{tournament_id}/stages")
    async def create_stage(request: Request, tournament_id: str):
        return await act(request, matches.create_stage, tournament_id, body_keys=("stage",))

    @app.post("/api/stages/{stage_id}")
    async def edit_stage(request: Request, stage_id: str):
        return await act(request, matches.edit_stage, stage_id, body_keys=("name", "settings", "rounds", "reason"))

    @app.post("/api/stages/{stage_id}/remove")
    async def remove_stage(request: Request, stage_id: str):
        """{reason}: takes a stage out while none of its series has started."""
        return await act(request, matches.remove_stage, stage_id, body_keys=("reason",))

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

    @app.post("/api/stages/{stage_id}/replace")
    async def replace_player(request: Request, stage_id: str):
        """A reserve takes a player's place {out, in, reason} before that player's first game of the stage."""
        return await act(request, matches.replace_player, stage_id, body_keys=("out", "in", "reason"))

    @app.post("/api/stages/{stage_id}/redraw")
    async def redraw_stage(request: Request, stage_id: str):
        return await act(request, matches.redraw_stage, stage_id, body_keys=("reason", "players"))

    # ---- seeds (T6)
    @app.get("/api/tournaments/{tournament_id}/seed_sources")
    async def seed_sources(request: Request, tournament_id: str):
        return JSONResponse(await run_in_threadpool(matches.seed_sources), headers=NO_STORE)

    @app.post("/api/tournaments/{tournament_id}/seeds")
    async def compute_seeds(request: Request, tournament_id: str):
        """{definition: {source, window | order}, reason}: seeds every active entrant."""
        return await act(request, matches.compute_seeds, tournament_id, body_keys=("definition", "reason"))

    # ---- the admin powers of plan section 10 (T5)
    @app.post("/api/tournaments/{tournament_id}/remove")
    async def remove_player(request: Request, tournament_id: str):
        """Disqualify / withdraw {player, how: disqualified | withdrawn, played: keep | annul, reason, public}."""
        return await act(request, matches.remove_player, tournament_id, body_keys=("player", "how", "played", "reason", "public"))

    @app.get("/api/tournaments/{tournament_id}/overdue")
    async def overdue(request: Request, tournament_id: str):
        return JSONResponse(await run_in_threadpool(matches.overdue, await who(request), tournament_id), headers=NO_STORE)

    @app.post("/api/tournaments/{tournament_id}/availability")
    async def availability(request: Request, tournament_id: str):
        return await act(request, matches.set_availability, tournament_id, body_keys=("text",))

    # ---- the scheduler (tournaments/timeslots.py): a player's play times, the suggested times of a series, accepting a proposed time
    @app.get("/api/me/colors")
    async def my_colors(request: Request):
        """{primary, secondary, palette, names}: the account's preferred player colours (live/colors.py), null until set."""
        return JSONResponse(await run_in_threadpool(matches.my_colors, await who(request)), headers=NO_STORE)

    @app.post("/api/me/colors")
    async def save_colors(request: Request):
        """{primary, secondary}: two different colours of the BGA palette."""
        return await act(request, matches.save_colors, body_keys=("primary", "secondary"))

    @app.get("/api/me/timeslots")
    async def my_timeslots(request: Request):
        """{default}: the account's own play times (the profile's table), or null."""
        return JSONResponse(await run_in_threadpool(matches.my_timeslots, await who(request)), headers=NO_STORE)

    @app.post("/api/me/timeslots")
    async def save_timeslots(request: Request):
        """{pattern: {tz, slots: [[start, end], ...]} | null}: saves the default play times."""
        return await act(request, matches.save_default_timeslots, body_keys=("pattern",))

    @app.get("/api/tournaments/{tournament_id}/timeslots")
    async def tournament_timeslots(request: Request, tournament_id: str):
        """{published, default}: the entrant's play times for this tournament and their default."""
        return JSONResponse(await run_in_threadpool(matches.tournament_timeslots, await who(request), tournament_id), headers=NO_STORE)

    @app.post("/api/tournaments/{tournament_id}/timeslots")
    async def publish_timeslots(request: Request, tournament_id: str):
        """{pattern | null}: publishes the play times to this tournament (the suggestions of the entrant's series are made from them)."""
        return await act(request, matches.publish_timeslots, tournament_id, body_keys=("pattern",))

    @app.get("/api/series/{series_id}/schedule")
    async def series_schedule(request: Request, series_id: str):
        """{side, published: {a, b}, suggestions: [{start, end}], proposal, need_minutes}: for the two players (and the admins)."""
        return JSONResponse(await run_in_threadpool(matches.series_schedule, await who(request), series_id), headers=NO_STORE)

    @app.post("/api/series/{series_id}/override")
    async def override_series(request: Request, series_id: str):
        """{winner: a | b | draw | null (take it back), score: {a, b}, reason, public, walkover}."""
        return await act(request, matches.override_series, series_id, body_keys=("winner", "score", "reason", "public", "walkover"))

    @app.post("/api/series/{series_id}/affected")
    async def resolve_affected(request: Request, series_id: str):
        return await act(request, matches.resolve_affected, series_id, body_keys=("choice", "reason"))

    @app.post("/api/series/{series_id}/deadline")
    async def series_deadline(request: Request, series_id: str):
        return await act(request, matches.set_series_deadline, series_id, body_keys=("deadline", "reason"))

    @app.post("/api/series/{series_id}/time")
    async def series_time(request: Request, series_id: str):
        return await act(request, matches.propose_series_time, series_id, body_keys=("time",))

    @app.post("/api/matches/{match_id}/override")
    async def override_game(request: Request, match_id: str):
        """{winner: a | b | void, reason, public}."""
        return await act(request, matches.override_game, match_id, body_keys=("winner", "reason", "public"))

    @app.post("/internal/tournaments/tick")
    async def tick(request: Request):
        """The hourly reminders, called by the Worker's cron (signed with INTERNAL_SECRET, like the mini games' rollover)."""
        from ark_nova.api.minigames import valid_signature
        body = await request.body()
        if not internal_secret or not valid_signature(internal_secret, "POST", request.url.path, body, request.headers):
            return JSONResponse(status_code=401, content={"status": "bad_signature", "message": "The signature is missing or wrong."})
        return JSONResponse(await run_in_threadpool(matches.tick), headers=NO_STORE)

    # ---- series
    @app.get("/api/series/{series_id}")
    async def get_series(series_id: str):
        return JSONResponse(await run_in_threadpool(matches.series_view, series_id), headers=NO_STORE)

    @app.post("/api/series/{series_id}/cancel")
    async def cancel_series(request: Request, series_id: str):
        body = await json_body(request, allowed_origins)                         # (the origin check)
        del body
        return JSONResponse(await run_in_threadpool(told, matches.cancel, await who(request), "series", series_id), headers=NO_STORE)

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
        return JSONResponse(await run_in_threadpool(told, matches.cancel, await who(request), "match", match_id), headers=NO_STORE)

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

    @app.post("/api/matches/{match_id}/bga_report")
    async def bga_report(request: Request, match_id: str):
        """A game played on BGA: {table (its link or number), winner: a | b | draw, scores?: {a, b}, reason? (an admin correcting a result)} (bgaplay.py)."""
        return await act(request, matches.report_bga, match_id, body_keys=("table", "winner", "scores", "reason"))

    @app.post("/api/matches/{match_id}/bga_answer")
    async def bga_answer(request: Request, match_id: str):
        """{accept: true | false, reason?}: the other player confirms or disputes a report; the reporter takes it back with accept: false."""
        return await act(request, matches.answer_bga, match_id, body_keys=("accept", "reason"))

    @app.post("/api/matches/{match_id}/seat")
    async def seat(request: Request, match_id: str):
        """{on: true | false}: a player takes (and every 30 s renews) or leaves their seat in the series lobby."""
        body = await json_body(request, allowed_origins)
        return JSONResponse(await run_in_threadpool(matches.seat, await who(request), match_id, body.get("on", True) is not False), headers=NO_STORE)

    @app.post("/api/matches/{match_id}/ready")
    async def ready(request: Request, match_id: str):
        body = await json_body(request, allowed_origins)
        acc = await who(request)

        def ready_told():                                                       # (the tournament's page hears that a game starts, not every renewed Ready)
            out = {}
            with matches.telling(lambda: out.get("status") not in (None, "open")):
                out.update(matches.ready(acc, match_id, body.get("ready", True) is not False))
            return out
        return JSONResponse(await run_in_threadpool(ready_told), headers=NO_STORE)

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

    @app.post("/api/cast/{game_id}/request")
    async def cast_table_request(request: Request, game_id: str):             # (casting any table: both seats are asked, api/live.py `/api/games/{id}/casters/...`)
        await json_body(request, allowed_origins)
        return JSONResponse(await run_in_threadpool(cast.table_request, await who(request), game_id), headers=NO_STORE)

    @app.post("/api/cast/{game_id}/open")
    async def cast_table_open(request: Request, game_id: str):
        await json_body(request, allowed_origins)
        acc = await who(request)
        return JSONResponse(await run_in_threadpool(cast.table_open, acc, game_id, client_key(request)), headers=NO_STORE)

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
