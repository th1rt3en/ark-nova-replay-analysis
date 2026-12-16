# Admin tools for tournament games

Status: built 2026-12-16 (develop). The Games tab of `web/admin.html`.

## Decisions (owner, 2026-12-16)

| # | Question | Decision |
|---|---|---|
| G1 | Which games | Tournament games only (a table whose config has `tournament`). |
| G2 | Clocks after a force undo | Keep their current values; a button sets one or both players' clocks to the maximum (the starting time). |
| G3 | An engine release | Every running tournament game moves to the new engine version automatically; any other running game is cancelled. |
| G4 | Hidden cards after an undo | Accepted risk: the players have seen the cards they drew, and playing again from the seed gives the same draws. |

## Pause / resume

- `POST /api/admin/games/{id}/pause {reason}` (a reason is required, the players see it): `LiveService.admin_pause` stops both clocks (`live/clock.py pause`: settled, `running` off, `paused: true`) and keeps the pause in the keeper's config (`paused: {by, by_name, at, reason}`).
- While paused, the service refuses every move, preview, concession, overtime claim, proposal or answer to abandon and the Ark960 study expiry (`Paused`, HTTP 423 `paused`; not 409, which the play page reads as "another move got in first").
- `POST .../resume`: the clocks of the players who must decide run again (`clock.resume`). Refused while a move is not legal under the engine running now (see below).
- The Table DO pushes `{type: "admin", what: "pause" | "resume" | "clock", paused, clock}` to every socket (`POST /notify`); the play page shows `#pausebox` (`play.js setPaused`) and redraws the clocks; `/setup` carries `paused` for a page opened later. The caster view reloads.

## Clock to the maximum

`POST .../clock {seats: [0], [1] or [0, 1]}`: `clock.set_max` sets those clocks to `start`; allowed paused or not.

## Force undo

- `POST .../rewind {to_version, reason}`, only while paused: the game is played again from its seed (`new_game(options, player_ids, tail_seed)`) up to `to_version` under the engine running now, every move checked; then the keeper (`POST /rewind`) deletes the actions, steps and request ids after it, stores the state as the snapshot at `to_version`, replaces the stored views and pushes `{type: "admin", what: "rewind", reload: true, note}`; every page loads again.
- The pause gets a `note` ("An admin took back moves 7 to 12: reason"), shown in the banner. The clocks keep their time; `turn_key` is set to the turn the game is back in, so its increment is not given twice.
- The audit log keeps the moves that were deleted (`game_rewind`, with their spectator labels).
- The Games tab lists the moves as the spectators read them (no hidden card) with "Go back to before this" (to_version = move - 1).

## A new engine version

`LiveService._load` (a cache miss, so the first request after a deploy) compares the table's `engine_version` with the one running:

- not a tournament game: the table is set `abandoned` (registry event `cancelled`, end reason "cancelled: the rules were updated") and wrapped up; the request answers 410 `cancelled` and the play page goes to the end page.
- a tournament game: played again from its seed under the new rules (`_replay_from_start`). If every move is legal, the keeper's `rewind` with `to_version` = the version deletes nothing and stores the new state and engine version; the config gets the new fingerprint and `engine_moves` [{from, to, at}].
- if a move is not legal under the new rules, the game is paused at it (`paused.blocked_at` = the move, by "Park Nova"); resume is refused until an admin takes that move back, and the undo moves the table to the new engine.

## Who may

Admins only (`roles.require(..., "admin")`), never an admin seated in the game (`account_0` / `account_1`: 403). Every action is a line of the admins' audit log (`game_pause`, `game_resume`, `game_clock_max`, `game_rewind`), shown in the Games tab.

## Tests

`tests/test_admin_games.py` (service + routes on the in-memory keeper), `cloudflare/test/table.test.ts` (the DO's `/rewind` and `/notify`).
