# Security audit of live play, and performance benchmarks (2026-12-18)

Scope: everything a player can reach while playing a live game (the play page, `/api/games/...`, the Table Durable Object and its sockets), with the new moves played in the page (changelog 174-175), plus the parts around a game that decide who wins what: ratings, accounts linked to BGA, tournaments, casting. The question asked: where can a player gain an advantage they should not have? Code state: develop at `1000258`, deployed to dev (Cloud Run revision 00140, Worker `1ed162a1`, Pages develop).

Method: code reading of every live route and of what each one hands a player; scripted checks against the engine (random games through `LiveService`, the same code the server runs); browser checks on dev. The scripts are listed at the end.

## 1. Summary

| # | Severity | Finding | Status |
|---|---|---|---|
| F1 | High | A new account can claim any BGA player id without proving it owns it: it starts with that player's Elo, gets that player's tournament seed, and the real owner can no longer link their id | open |
| F2 | Medium | No limit on moves per seat: the game routes are exempt from the rate limit, a batch holds 50 moves, a table has no cap on its actions; one client can keep the single Cloud Run instance busy and grow a game record without end | open |
| F3 | Medium | Rating farming with fresh accounts: a new account starts at 0, below the floor, so it never loses points; beating it again and again (conceding at turn 4) lifts a rating to ~440 in 100 games and ~550 in 200 | not an issue (owner 2026-12-18) |
| F4 | Low-Medium | Free abort of a rated game: a concession before 4 turns is not rated, so a player can drop every rated game whose opening they dislike | fixed: every concession of a rated game is rated (owner 2026-12-18) |
| F5 | Low-Medium | A rated game may be untimed: a losing player can stop moving; nothing ends the game, so the loss is never recorded | not an issue (owner 2026-12-18) |
| F6 | Low | The warning before an Assertion / Dominance tells whether the opponent still holds a base project (asked with `/preview` or `check`, without playing the move) | partly fixed (local moves no longer use it); the count is public in the log anyway; not an issue (owner 2026-12-18) |
| F7 | Low | Seat tokens travel in URL queries (`?s=`): they end up in Cloud Run / Worker request logs and the browser history | fixed (section F7) |
| F8 | Accepted | The caster view shows both hands live, without delay; a caster can pass information to a player | owner decision (docs/casting_plan.md section 2) |
| F9 | Inherent | A player can run an engine or a bot next to the game (the page now has the engine and the player's own state; the fork and the sandbox already offered the same) | cannot be prevented |
| F10 | Info | The engine bundle is public: code and card data only; it no longer carries the server's settings or storage modules | fixed in `1000258` |

Verified safe (section 3): the seat state never shows a card the seat cannot see, nor anything of the decks and discard piles; casters and spectators never get it; the server checks every move the page played itself; no move that shows a new card can be taken back; study expiry, overtime claims and abandoning are decided by the server; request ids, seat tokens and the deck seed cannot be guessed.

## 2. Findings

### F1 (High): BGA player ids are claimed without proof

`accounts/service.py` `register` / `_bga`: the signup form takes a BGA player id, looks it up in the seed index and creates the account with `rating = that player's BGA Elo`, `bga_elo_seed` and the id held for this account (`IdTaken` for anyone later). Nothing checks that the person signing up is that BGA player.

Abuse:
- Take a strong player's id: start at their Elo (e.g. 1900), stand near the top of the ratings board after 5 games, and get their seed in any tournament seeded from BGA (`tournaments/seeding.py` reads the peak / latest BGA Elo of the linked id).
- Take a weak player's id (or none: start at 0) to look weaker than one is (sandbagging), in a tournament seeded or limited by rating.
- Squat a known player's id: the real owner gets "An account already uses that BGA player id" and has no way to get it back without an admin.

Fix options, in order of strength:
1. Prove ownership: show a one-time code that the player puts into their BGA profile text (or sends to a bot account by BGA private message); the server reads the public profile page and checks it. Until then the account starts unseeded.
2. Seed but mark it "unverified" (profile, ratings board, tournament entrant lists), let admins verify, and let a dispute free the id.
3. At least: tournaments seed only from verified ids, and an admin tool releases a claimed id.

### F2 (Medium): moves are not rate limited

- `api/ratelimit.py` exempts `/api/games/`, `/api/lobbies` and `/api/chat` from the per-client limit (to keep polling cheap).
- `/actions/batch` takes up to 50 moves; every move is a full `LiveService.move` (engine, views, one keeper write).
- Undo and take-back are legal moves, so a seat can loop "pick a card / undo" forever. Measured (`spam_cost.py`): 50 such moves = 618 ms of server CPU plus 50 sequential keeper writes on Cloud Run (~90 ms each on dev: ~5 s per batch), and ~2.7 KB of game record per move.
- Cloud Run runs at most one instance: a few such clients slow every game and every replay on the site. The opponent's page also gets a push (and a redraw) for every move.

Anyone can do it: a friendly game needs no account (only `POST /api/games` itself is rate limited).

Fix: a token bucket per seat in the service (e.g. 30 moves per 10 s, refusing with 429 beyond); batches of at most 20 moves; a cap on the actions of one turn (e.g. 300) and of a table (e.g. 5,000), after which only confirm / concede are accepted. The page never comes close to these numbers in normal play (a busy turn is 20-40 moves).

### F3 (Medium): rating farming with fresh accounts (not an issue: owner 2026-12-18)

`accounts/rating.py`: a new account starts at 0; below `FLOOR` (100) a loss costs nothing. Its opponent still gains `K x (1 - expected)` for the win. A concession counts once 4 turns are played (`MIN_RATED_TURNS`). Simulated with the real rating code (one second account that keeps losing and stays at 0):

| Main account starts at | after 20 wins | 50 | 100 | 200 |
|---|---|---|---|---|
| 0 | 252 | 343 | 438 | 548 |
| 300 | 395 | 445 | 505 | 587 |
| 600 | 623 | 639 | 662 | 701 |

Each game is about two turns per player (a few minutes). The gain flattens out, but a few hundred points are cheap. Every second account needs a confirmed email (Turnstile is not on yet).

Fix: a win against an opponent below the floor (or with fewer than N rated games) gives nothing or counts the opponent at the floor; at most a few rated games per pair of accounts per day; Turnstile on signup.

### F4 (Low-Medium): free abort before turn 4 (fixed)

Fixed (owner 2026-12-18: rated games stay rated even if conceded before turn 4): `MIN_RATED_TURNS` and its check in `LiveService._rate` are gone; a concession of a rated game is rated whenever it comes. Abandoning by agreement and an admin's end stay unrated.


`LiveService._rate`: a game conceded before `MIN_RATED_TURNS` (4, both players together) changes no rating. The draft, the opening hand and the map are known by then. A player can concede every rated game with a weak start at no cost (the opponent loses their time too).

Fix: rate an early concession once the setup is over (the draft and the opening discard done), maybe with a lower K; or count early concessions per account and rate them after the second one in a day.

### F5 (Low-Medium): untimed rated games can be stalled (not an issue: owner 2026-12-18)

`LiveService.create` accepts `time_control: "none"` together with `rated: true` (tournaments too: "untimed is fine"). Nothing ends a game by itself; without clocks there is no overtime claim. A losing player stops moving and the loss is never written.

Fix: a rated game must have a time control; or an inactivity rule for untimed games (the opponent may claim the win after e.g. 72 h without a move); tournaments already have admin tools to settle a match.

### F6 (Low): the Assertion / Dominance warning (not an issue: owner 2026-12-18)

`engine/turns.py` `irreversible`: the Assertion reveal and an applied Dominance are irreversible only when the opponent holds a base project (`_opponent_holds_base_project` reads the opponent's hand). `/preview` and `/actions` with `check` answer with that warning without playing the move, so a player learns "does the opponent still hold a base project?" for free.

The same fact follows from the public log (the opponent took one and has not played it), except after a hidden discard of it. Low.

Done: the page's own moves never use it (`live/local.py` sends Assertion and Dominance to the server, `1000258`): with the opponent's hand masked the page would have skipped the warning.
To do: decide the warning from public facts only (the opponent took a base project that is not on show).

### F7 (Low): seat tokens in URLs (fixed)

Fixed (owner 2026-12-18: "this is bad, fix it"):
- The seat links carry the token in the fragment: `play.html?game=E7#s=<token>`. A browser never sends the fragment to a server, so it is in no request log and in no Referer.
- `play-page.js` reads it (or `?s=` of an older link), keeps it in `localStorage` (`playToken.E7`, as before) and takes it out of the address bar at once (`history.replaceState`): not in the history, a bookmark or a copied address.
- The page's requests send it only in `X-Seat-Token`; `api/live.py` no longer reads `?s=` (a token in the query is ignored: the request is a spectator's; `tests/test_live_service.py`).
- The socket offers it as a subprotocol (`new WebSocket(url, ["arknova", "seat.<token>"])`, the `Sec-WebSocket-Protocol` header); the Table object answers `arknova` and refuses a socket URL with `?s=` (400; `cloudflare/test/table.test.ts`).
- Still in a URL: the lobby socket's ticket (`/lobbies-ws?ticket=`), a short-lived signed ticket for the account's notices, not a seat token (a caster's ticket already goes over the socket).

What follows was the finding:


The seat link is `play.html?game=E7&s=<token>`, and the page sends the token in the query of `/setup`, `/state`, `/log` and the socket URL. Request logs of Cloud Run and of the Worker keep full URLs: anybody with read access to the logs can take over a seat. The browser history of a shared computer keeps it too. Cross-site Referer headers carry only the origin (the browser default `strict-origin-when-cross-origin`, no external resources on the play page).

Fix: send `X-Seat-Token` (already accepted) on every fetch, and the token as the socket's first message instead of the URL; keep `?s=` only for the link the player opens, and drop it from the address bar once read (`history.replaceState`).

### F8 (Accepted): casters see both hands live

docs/casting_plan.md: owner decision, no delay; the match page tells the players not to watch the broadcast. A caster cannot cast a match they play in (`tournaments/casters.py`: a caster who becomes a player loses the registration), and admins who play have no rights over their own match.

### F9 (Inherent): engine assistance

The play page now holds the player's own state and the engine; a script could search moves with it. The fork and the sandbox already let anyone set up any position, so nothing new is given away; it is the same for every online board game. Only behavioural checks (move timing, agreement with a bot) could detect it.

### F10 (Info): what the engine bundle shows

`/py/engine-<hash>.zip` (483 KB) is public: the engine, the card data, the projection and the log lines. Since `1000258` it leaves out `config.py` and every storage module but the replay index's data class: no bucket names or settings. The docstring of `storage/index.py` still names the BigQuery tables (harmless).

## 3. Checked and holding

| What | How it was checked |
|---|---|
| The seat state hides the main deck, the endgame deck, both discard piles, the unused base projects (sizes only) and the other player's hand, endgame cards, stored / pouched cards and opening offer; the random state and the deck seed are constants; every card key the seat's view does not show is `?` | `tests/test_live_local.py` (2 random games, every move); a scan of 400 seat states for long numbers and secret-looking strings: none |
| Spectators and casters never get a seat state | `projection.PLAYER_ONLY`; the Worker's caster state drops it (`cloudflare/src/table.ts`, test in `table.test.ts`); `scripts/cast_audit.py` flags it |
| A move the page played itself decides nothing | `/actions/batch` plays each move with `LiveService.move` (legality, seat, version); a wrong prediction or a refusal makes the page take the server's position (browser checks: a tampered prediction, a move another client got in first) |
| The page's engine is the server's | the bundle's name is a hash of its content; `/api/live/config` names the one the server runs |
| No move that shows a new card can be taken back (no "look, then undo") | `peek_undo.py`: 24 random games; 530 moves showed the seat a card it had never seen; none of them left Undo / Take back on offer |
| The questions before a move (`/preview`, `check`) do not depend on the cards a move would draw | code review of `turns.irreversible`, `fork.ignore_token_info`, `fork.icon_token_info` (exception: F6) |
| Ark960 study time, overtime claims, abandoning | server clocks (`study_expire` refuses an early call; `timeout` checks the opponent's clock); abandoning needs both players |
| Seats and ids cannot be guessed | seat tokens `secrets.token_urlsafe(24)` (192 bits), compared with `compare_digest`; tail seed 52 random bits; a repeated `request_id` only returns the caller's own view |

## 4. Performance benchmarks (dev, 2026-12-18)

### 4.1 A click on the play page

Measured with `effect_timing_local.py` (Chromium, this machine to us-central1: ~255 ms round trip).

| Move | Before (preview + 3 keeper calls, line replay) | Now |
|---|---|---|
| Played in the page (action card, building, animal, association, sponsors, most effects, undo) | 1.7-3.8 s until the bar was back | 45-86 ms (median ~55 ms) |
| Server moves without a question (end of turn, draft, opening discard) | 0.7-5.1 s | ~0.42 s |
| Server moves with a question first (a draw: two requests) | ~1.8 s | ~0.7 s + the time to answer |

### 4.2 Server

| Measure | Value |
|---|---|
| `/actions` on Cloud Run (request log, 292 moves) | median 91 ms, p90 124 ms (was ~230 ms with three keeper calls) |
| `/actions/batch` (105 batches) | median 92 ms, p90 137 ms |
| CPU per move (`bench_server.py`, 2,400 moves, this machine) | median 11.2 ms, p90 15.3 ms |
| of which the two seat states | median 2.0 ms, p90 4.9 ms |
| Keeper body per move (all views) | 55 KB raw, 2.8 KB gzipped (it is sent gzipped) |
| Push per seat per move (socket, not compressed) | 24.5 KB (was ~8 KB without the seat state) |
| Seat state | 16 KB raw, 1.9 KB gzipped |

### 4.3 The engine in the page

Measured with `bench_browser.py` (headless Chromium on this machine against develop.ark-nova.pages.dev; one live game per run, seat 0 in the page, seat 1 through the API; every legal move of each position of seat 0 was predicted, then one was played). The second run slows the page's CPU 4x with `Emulation.setCPUThrottlingRate` as a stand-in for a low-end phone.

| Measure | Normal CPU | CPU slowed 4x |
|---|---|---|
| Engine ready after opening the page, empty cache | 6.3 s | 7.8 s |
| Engine ready, files already cached | 4.2 s | 5.5 s |
| Pyodide + engine bundle (`/py/`, compressed) | 2.9 MB | 2.9 MB |
| Worker memory (Pyodide heap) | 34.6 MB | 34.6 MB |
| A move played in the page: prediction (worker round trip) | median 11.3 ms, p90 24.2 ms, max 54 ms (137 moves) | median 14.8 ms, p90 28.7 ms, max 46 ms (57 moves) |
| A move the page leaves to the server: answer "ask the server" | median 0 ms, p90 6.6 ms (57 moves) | median 0 ms, p90 0.2 ms (51 moves) |

Reading it:
- The clicks stay far inside the 0.1-0.3 s goal: even the slowest prediction (54 ms) plus drawing the board (section 4.1: 45-86 ms in all) is under 0.15 s.
- The cost is the start: 4-8 s until the engine is ready. Until then every move goes the server way (~0.42 s), so a player who clicks in the first seconds sees server timing, not an error. Most of it is Pyodide starting up (the warm-cache start is still 4.2 s), not the download.
- 2.9 MB once per engine version (the bundle name carries its hash, so it stays cached until a release) and 35 MB of memory in the worker; acceptable on a phone, worth watching on very old ones.
- Caveat: the 4x throttle certainly slows the page; it is less clear that Chromium applies it to the Web Worker (the prediction times barely moved), so the slowed column may flatter the predictions on a real slow phone. A run on a real low-end Android phone would settle it.
- Earlier runs of this script failed for a reason in the script, not the site: it imported the page's modules before `play-page.js` had set `window.PLAY_MODE`, so the viewer started as a replay without a table and went to `/`. The script now waits for the page's own start.

## 5. Recommended order

Owner 2026-12-18: F3, F5 and F6 are not an issue; F4 and F7 are fixed. Left:

1. F1 (claimed BGA ids): verification before seeding; mark and release disputed ids.
2. F2 (move flooding): a per-seat move budget and caps; it protects the one Cloud Run instance.

Push size (24.5 KB per move) is the one cost the seat state added; if mobile data matters, push the seat state as a JSON patch against the last one, or only to a page that asked for it.

## 6. Scripts

In the session scratchpad (not committed): `peek_undo.py` (reveal then undo), `listed_illegal.py` (moves offered but refused), `spam_cost.py` (cost of a move flood), `bench_server.py` (server CPU and sizes), `bench_browser.py` (engine load and prediction in Chromium, with CPU throttling), `effect_timing_local.py` (per click timing on dev), `resync_check.py` / `refuse_check.py` (the page takes the server's position).
