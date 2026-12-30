# Casting mode: plan

Status: being built on the branch `casting` (progress under section 10). Written against develop at 5046bb0; the owner's decisions of 2026-12-12 and the scheduling feedback of the same day (tournament matches, section 4) are
applied.

## 1. What it is

A caster is a commentator for a live tournament game between two human players. A caster sees what both players see,
hidden cards included, and switches between the two players' views the way the replay does. Spectator mode stays as
it is: the spectator view (`live/projection.py`, role `spectator`) keeps hiding every hand.

What is needed:

1. **Account roles:** `admin` and `caster`, granted by an admin.
2. **Tournament matches:** an admin creates a match in advance (unique id, the two players, the tournament it belongs
   to). A match time is optional and can be set by an admin or a player; a missed time does not stop the match from
   being played. **A match is one game; a series is several matches** between the same two players. Tournament
   matches are always rated. Each finished match keeps its result for the spreadsheet reports, which the owner's
   colleague builds (section 4.4).
3. **Caster registrations:** a caster asks to cast a tournament match and an admin approves or rejects the request. At
   most 4 casters per match.
4. **Passphrases:** when the match starts, each approved caster gets a random passphrase, shown once.
5. **Unlocking:** on the spectator page of the table, the caster enters the passphrase and the page switches to the
   caster view.
6. **Caster view:** both players' views with their hidden information, switched at will, read-only, live (no delay).
   It shows the selected player's cursor too, and the caster can hide it.
7. **Security:** neither player can get into the caster view, even if they get hold of the passphrase.

### Owner decisions (2026-12-12)

| Question | Decision |
|---|---|
| Who creates matches | Admins only (scheduling feedback; replaces "admins and casters"). |
| Match time | Optional; set by an admin or either player; a missed time does not cancel the match. |
| Broadcast delay | None: the caster view is live. |
| Chat | Casters may write in the table chat (they usually won't have time). |
| Casters per match | At most 4. |
| Passphrase | Shown once. |
| Two-factor login | Not required, for admins and casters too (security review S3). |
| Rated | Tournament matches are always rated. |
| Cursors | Always shared in a tournament match; the caster can hide or show them. |
| Players see the casters | Yes: who signed up to cast their match, and who is in the caster view right now. |
| Players accept | Superseded: an admin puts the players in a match, so there is nothing to accept; only a match time a player sets waits for the other player's confirmation (open question 1). |
| Grace period / no-show cancel | Dropped: a missed time does not cancel the match. |
| Match / series | A match is one game; a series is several matches (section 4.5). |
| Match time | Set by an admin or a player; every time, an admin's too, needs both players' confirmation. Shown in each viewer's own time zone. |
| Series formats | Bo1 / Bo3 / Bo5 / Bo7 = first to 1 / 2 / 3 / 4 wins; Bo2 = always 2 games. |
| First player | Game 1: random by default, or as the tournament settings say; then alternating. |
| True tie | The player who went second wins, and the rating counts it as their win. |
| Reports | Left to the owner's colleague; this plan only keeps the data they need (section 4.4). |
| Tournament pages | Later (long term, like LoE). For now the match id is enough; the spreadsheet reports are the colleague's. |

## 2. The threat to design for

The attacker is one of the two players, who wants the opponent's hand, endgame cards, hidden choices or anything else
the opponent's own view has. These are the ways in and the defence against each:

| Way in | Defence |
|---|---|
| Guessing the passphrase | 128 bits of randomness; unlock attempts are rate limited and logged (section 6). |
| Getting a caster's passphrase (shoulder-surfing, a leak, the caster is a friend) | The passphrase alone is useless. Unlocking also needs the session of the caster's own account, that account must have the caster role, and it must have an approved registration for this match (section 6). |
| A second account of the player's own with the caster role | Only an admin grants the role and approves registrations, so this is a trust decision for the admins. An account seated in the match is always refused, even if it was approved. |
| The caster's broadcast (Twitch / YouTube), or the chat: the player watches the stream or reads what a caster writes | No passphrase can stop this, and there is no delay (owner decision). It is a rule for the players, not something the server enforces: the match page tells both players before the start that they must not watch the broadcast. Casters see a reminder above the chat box that the players read the table chat. |
| The spectator channel or the seat channel carrying caster data by mistake | The caster view is a separate role with its own WebSocket tag in the Table Durable Object. A test checks that no spectator or seat payload ever holds a card the role may not see (section 10, C7). |
| A replayed or forwarded caster ticket | The ticket is short-lived (10 min), bound to one account and one game, signed with its own purpose prefix, and refreshed only while the registration is still approved. |
| Information that is hidden from both players (deck order, discard order, seed) | Never in the caster view. The caster gets exactly the two seat views, and those already hide it. A caster who saw the next draws could leak them through the stream. |

So the passphrase is the second factor, not the only one. The rule that decides access is: this account has the
caster role, has an approved registration for this match, is not a player of it, has a live session, and entered the
passphrase.

## 3. Account roles

**Data.** A new D1 migration `0006_roles.sql` (the casting tables come in their own later migrations) adds `account_roles` (`account_id`, `role`, `granted_by`,
`granted_at`, `revoked_at`; primary key `(account_id, role)`). The store layer gets the same table in every backend:
`accounts/store.py` (Memory / Sqlite), `accounts/d1.py`, and the `role.*` ops in `cloudflare/src/store.ts`.

**Roles.** `admin` (manages roles, tournaments and matches, approves casters) and `caster` (registers to cast). Roles are a set, so an admin can also be a caster.

**Bootstrap.** The first admin is written straight into D1 with `npx wrangler d1 execute` (`scripts/grant_role.py
ACCOUNT ROLE [--revoke]` wraps it), which needs the Cloudflare account, not a web route. There is **no** HTTP route
that grants a role with `INTERNAL_SECRET`: that secret was typed into `site-stats.html` by people (until 2026-12-30), so a route taking it would
let anyone who knows the stats secret make themselves admin, then caster (security review S2). Every grant after
that is made by an admin account in the page.

**API.**
- `GET /api/auth/me` also returns `roles`.
- A dependency `require_role(...)` for the routes (admin for the admin routes, caster for registering).
- `GET /api/admin/roles`, `POST /api/admin/roles {account, role, grant|revoke}`.
- Refuse revoking the last admin.
- Every role grant notifies all admins (a notice and the audit tab), so one admin cannot quietly make a caster.
- Role changes are written to an audit table (`admin_audit`: who, what, when).

**Page.** `web/admin.html` (not linked, like `site-stats.html`) with four tabs: Roles, Tournaments, Matches, Caster requests.

## 4. Tournament matches

This follows the scheduling feedback of 2026-12-12: an admin creates the match in advance; the time is optional; a
match can be played whenever both players are there. It replaces the earlier "scheduled match" design (casters
scheduling, players accepting, the no-show cancel).

### 4.1 Data (D1)

`tournaments`: id `TR{n}`, `name`, `settings` JSON (the default
game options of its matches), `created_by`, `created_at`. Admins create and edit them in the Tournaments tab. There
are no tournament pages for now; long term the tournament pages could live on the site, as LoE does it.

`tournament_matches`:
- id `TM{n}`: the **unique match id** the organisers use, in the spreadsheet too;
- `tournament_id`;
- `account_a`, `account_b`: the two players (two different accounts). Who plays first is decided when the game is
  created (section 4.6);
- `label` (optional, for example "Round 2, group B");
- `settings` JSON: the tournament's default game options (mode, time control, map options, Marine Worlds, BDW maps),
  overridable per match. There is no `rated` field: the match is always rated;
- `match_time` (stored in UTC, optional), `time_set_by`, `time_confirmed_a`, `time_confirmed_b`;
- `series_id`, `game_no` (empty for a match that is not part of a series; section 4.5);
- `status` (`waiting` / `open` / `started` / `finished` / `not_needed` / `cancelled`), `game_id`, `result` JSON
  (filled at the end);
- `created_by`, `created_at`.

### 4.2 Creating a match and setting a time

- **Admins only** create, edit and cancel matches (`require_role("admin")`), one by one or as a list pasted from the
  spreadsheet (match id optional; players by username).
- **An admin who is a player of a match or series has no admin rights over it** (security review S1): they cannot
  approve, reject or revoke its casters, change its players or settings, or clear its unlock lockouts. Those actions
  need another admin. Admins are often players too, and an admin who could approve a second account of their own as a
  caster of their own match would see the opponent's hand.
- **The match time** is optional. An admin or either player can set or change it on `match.html`.
  - **Every time needs both players' confirmation** (owner decision), whoever sets it. A player who sets a time
    confirms it by setting it; a time an admin sets starts with no confirmation. It shows as proposed until both
    players have confirmed it, then as agreed. Proposing another time clears both confirmations.
  - **Time zones:** the time is stored in UTC and every page shows it in the viewer's own time zone and locale (the
    browser's `Intl.DateTimeFormat`, with the zone's name, for example "Sat 19 Dec, 20:00 (CET)"). Notices carry the
    UTC time and are worded by the page that shows them, so they are local too. The time picker takes local time.
  - Whenever the time changes, both players and the approved casters get a notice.
- **A missed time changes nothing:** the match stays `open` and playable. The time is there for information and for
  a match calendar later (every match with a time, by day).
- Changing a player revokes the registration of any caster who is now one of the players and tells the player who
  was replaced.

### 4.3 Playing the match

**Why not the lobby.** A tournament match does not reuse the lobby Durable Object: a lobby closes when its host is
unseen for 90 s, and a tournament match has no host on the page. Instead:
- `web/match.html?id=TM12` shows the match: tournament, label, players, time, casters, settings, the rated badge, and
  the two notices to the players (do not watch the broadcast; your cursor is shared with the casters).
- **A Ready button is always there** for the two players while the match is `open`, at any time and whether or not a
  time was set or missed.
- When the first player presses it, the other player and the approved casters get a notice ("X is ready for TM12"),
  because without a fixed time the casters need to know when the game is about to begin.
- Ready lapses when that player's page has been gone for 2 minutes, so a player who left does not start a game
  alone.
- When both are ready, the service calls `LiveService.create(... seat_accounts=..., rated=True)` as
  `LobbyService.start` does now. Each player gets `{game_id, token}` and goes to `play.html`. The match records
  `game_id` and becomes `started`, and the casters get "TM12 has started" with their passphrase ready (section 6).
- The wrap-up (`_note_end`) writes `result` and marks the match `finished`. A game abandoned by agreement (no result)
  puts the match back to `open`, so it can be played again.
- The rating follows the rules of every rated game (`accounts/rating.py`; a concession is rated however early
  it comes).
- The players see their open matches on their profile (and in "Your tables" once played). The account's table list
  (`account_tables`) also records the match id.

### 4.4 Match reports: the colleague's part

The owner's colleague builds the reporting to the spreadsheet (owner decision, 2026-12-12): how it is sent (push to
a script, a CSV the sheet pulls, or both), its format and the sheet. This plan builds none of it. It only makes sure
the data is there for them:
- Every finished match stores its `result` JSON with what a report row needs: match id, series id and game number,
  tournament id and name, both players (in playing order), both scores, the result (winner, `true_tie`,
  `conceded`, `overtime`), **the map of each player** and **the number of turns of each player** (they can differ),
  plus the game id, the replay link and the start and end times.
- A decided series stores its own result: format, games won by each player, the winner or `draw` (a Bo2 at 1-1), its
  match ids.
- `GET /api/tournaments/{id}/results` (admins) returns these as JSON. The colleague can read it, or ask for a hook
  at the wrap-up (a function call once a match or series is decided) to send their report from.

The columns asked for so far, as the hand-off: match / series id, tournament id / name, player names, scores, result,
maps (per player), number of turns (per player).

### 4.5 Series

A match is one game. A **series** is several matches between the same two players in one tournament.

`tournament_series`:
- id `TS{n}`, `tournament_id`, `account_0`, `account_1`, `label`;
- `format` (owner decision): `Bo1` / `Bo3` / `Bo5` / `Bo7`, first to 1 / 2 / 3 / 4 wins; `Bo2`, always 2 games (the
  series can end 2-0, 1-1 = a drawn series, or 0-2);
- `settings` JSON (inherited by its matches, each match can still override, for example a different map pool per
  game);
- `status` (`open` / `finished` / `cancelled`), `score` (games won by each player), `winner`.

**Creating.** An admin creates a series, and the series creates all N matches at once (`TM31` game 1, `TM32` game
2, ...), so every match id is known in advance for the spreadsheet. Game 1 is `open`; the others are `waiting`.

**Order.** A match of a series opens when the one before it finishes. The players then see a Ready for game 2 button
straight on the end page of game 1, and the casters get a notice. Each match can still have its own optional time.

**Deciding.**
- After each game the series score is updated.
- Bo1 / 3 / 5 / 7: once a player has the wins needed, the remaining matches become `not_needed` and the series is
  `finished`.
- Bo2: both games are always played; at 1-1 the series is a draw.
- A game abandoned by agreement reopens that match, as for a single match.
- Who plays first and a true tie: section 4.6.

**Rating.** Each game is rated on its own, as for any rated game; a series has no rating of its own.

### 4.6 First player and true ties

**Who plays first** (owner decision). In the engine the first player is always seat 0 (`first_player: 0`), so
choosing the first player means choosing which account sits in seat 0 when the game is created.
- A single match, and game 1 of a series: **random by default** (`secrets.randbelow(2)` at the start), or as the
  tournament's setting `first_player` says: `random` (the default), `player_a` (the player listed first when the match
  or series was made), or set by an admin per match.
- Games 2 and later of a series **alternate**: whoever went second in the game before goes first.
- The match page shows who goes first once the game is created.

**True tie** (owner decision). The engine already breaks equal points by the number of conservation projects
supported (`endgame.winner`); a true tie is what is still level after that (`Result.winner` is None). In a tournament
match, **the player who went second wins** a true tie. This is the match result: it is what the stored result says
(`result` = that player, marked `true_tie`) and what counts in the series score.

**The rating follows it** (owner decision): a true tie in a tournament match is rated as a win for the player who
went second. `LiveService._rate` takes the tournament's winner for a tournament game (`rate_as` from the match) in
place of the game's draw. Outside tournaments nothing changes: a true tie stays a draw. The end screen says it is a
tie, then that the tournament gives the match and the rating to the player who went second.

### 4.7 Casting a series

**Casting a series.** A caster can register for a whole series (one registration covering all its matches) or for a
single match (section 5).

## 5. Caster registrations

**Data (D1).** `caster_registrations`:
- `match_id` or `series_id` (a series registration covers every match of the series), `account_id`;
- `status` (`pending` / `approved` / `rejected` / `withdrawn` / `revoked`);
- `requested_at`, `decided_by`, `decided_at`;
- `pass_hash`, `pass_issued_at`, `pass_shown_at`.

**Flow.**
1. `web/casting.html` lists the open tournament matches and series (with their time, if any) to caster-role accounts.
2. A caster registers or withdraws.
3. Admins see the pending requests in `admin.html` and approve or reject them (not an admin who plays in that match
   or series). The caster gets a notice either way. The request shows the admin a warning when the caster's account
   was created recently or has logged in from the same network as one of the players (from the sessions' address
   hashes), as a hint of a second account.
4. An admin can revoke an approval at any time, during the game too (section 7.3).

**Rules.**
- An account seated in the match (or series) cannot register.
- The cap of 4 approved casters applies to each match; a series registration counts in each of its matches.
- **At most 4 approved casters per match:** a fifth approval is refused while 4 are approved. More requests can wait
  as pending, so a revoked or withdrawn caster can be replaced.
- An approval made after the game started issues the passphrase at once.

**The players see the casters (owner decision).**
- **Who signed up:** `match.html` lists every caster who signed up to cast the match, with their state (waiting for
  approval, approved). Rejected and withdrawn casters are not listed. Both players and the casters see this list.
- **Who is watching now:** the Table object knows its caster sockets. When one opens or closes, it sends both seats
  (and the casters) the names of the casters in the caster view now. The play page shows them in a small "Casting
  now: A, B" line by the zoo headers. A caster with two tabs open counts once.
- Spectators see neither list (the plan's choice, since only the players were asked for).

## 6. Passphrase and unlocking

**Generation.** The passphrase is made **at the moment the caster presses Show** (security review S5), once the game
has started (for a series, once game 1 has started). Nothing is stored in plain text, not even for a moment, so a
look at D1, its backups or its Time Travel copies (30 days) reveals nothing. The notice at the start says the
passphrase is ready to be shown. Each approved caster gets its own passphrase: `secrets.choice` over the EFF large word list (7776 words), 10 words, so about 129 bits, for example
`maple-orbit-...`. Words are easier to read off a second screen and type than random characters.
- Per-caster passphrases make a leak traceable and let a single caster be revoked.
- Only a hash is stored (`pass_hash` = SHA-256 of the passphrase). The passphrase has enough entropy that a slow hash
  is not needed. The check uses `hmac.compare_digest`.

**Series.** A series registration gets one passphrase for the whole series, issued when game 1 starts. The caster
types it again on each new game (each game is a new table, so a new cast session), but it is shown only once, so the
caster keeps it for the whole series. A registration for a single match gets one for that match.

**Shown once (owner decision).**
- `casting.html` (behind the session cookie) has a Show passphrase button. The first press makes
  the passphrase, stores its hash and `pass_shown_at`, and returns it once (`Cache-Control: no-store`). After that the
  page only says "shown at 18:02".
- The passphrase never goes in a notice body, a URL, a log line or an email, and the unlock and Show routes never log
  their request or response bodies.
- A caster who lost it presses Regenerate. This makes a new passphrase, shown once in the same way, replaces the hash
  and is written to `cast_audit`. A cast session that is already open stays open.

**Unlocking.**
1. On the spectator page (`play.html?game=E12` without a seat), an account with the caster role and an approved
   registration for this game sees a Caster mode button. Other visitors see nothing, so the button does not invite
   guessing.
2. The caster enters the passphrase, and the page sends `POST /api/games/{id}/cast/unlock {passphrase}`.
3. The server checks, in this order: the origin (the `ALLOWED_ORIGINS` check of the account routes); the session; the
   role; an approved registration for the match of this game; the account is not one of the
   seats (`config.account_0/1`); the attempt limit; the passphrase hash. Every refusal before the passphrase check
   answers the same 403, so the route tells nobody why. A player is refused before the passphrase is even compared,
   so a player cannot try passphrases at all.
4. On success the server creates a cast session (a random token whose hash is kept server side, tied to account and
   game; it lives as long as the game) and returns it with a **cast ticket**:
   `base64url({a, g, e}).HMAC(secret, "castws|" + payload)`, 10 minutes, made like `lobbies.make_ticket`. The purpose
   prefix differs, so a lobby ticket can never pass as a cast ticket.
5. The page keeps the cast session token in `sessionStorage`, not `localStorage`, so closing the tab ends it. A reload
   keeps it, so the caster does not have to type the passphrase again.
6. `POST /cast/ticket` (cookie + cast session token) gives a new ticket. Each refresh checks the registration and the
   role again, so it is where a revocation takes effect.

**Limits and audit.**
- 5 failed attempts per account per game per 15 minutes, then a lockout until an admin clears it.
- A global cap per game against attempts from many accounts, and a per-address cap. These are the route's own: the
  site-wide limiter skips `/api/games/` paths (`api/ratelimit.py`), so it does not cover the unlock route.
- Every attempt goes to `cast_audit` (account, game, time, a hash of the address, ok / fail / reason). The admin page
  shows failures, so a player who tries is visible.

## 7. The caster view

### 7.1 Data

No new projection. The caster gets **both seat views** (`views()` already builds `"0"` and `"1"` for every move), with
the parts only a player uses removed (`decision`, `options`). The seat views already hide the deck order, the
discards and the seed, so the caster cannot see future draws.

The log needs a caster wording: a seat's labels say "You draw A, B" to the owner. A fourth label `caster` is added in
`live/bgalog.py`: the full text in the third person, which the record keeps already ("X draws A, B from the deck").
`substeps.viewer_subs` gets the same role, so the caster can also step through the lines inside a turn.

### 7.2 Transport (Table Durable Object, `cloudflare/src/table.ts`)

- A new socket tag `caster`. The ticket is sent as the socket's first message, not in the URL, so it never lands in
  Cloudflare's request logs (security review S8). It is verified with `verifyTicket`, the `castws` prefix and the
  game id; until then the socket gets nothing, and a socket that sends no valid ticket within 5 s is closed.
- The object keeps the ticket's expiry in the socket's attachment. The page sends a fresh ticket over the socket
  before the old one expires; the object closes any caster socket whose ticket has expired, checked before every
  send (security review S4). So a revocation takes effect within 10 minutes even if the revoke message is lost, and
  an open socket cannot outlive the caster's approval.
- On every append, the object sends caster sockets one message with the two seat views and the `caster` label, live.
  Spectator and seat sockets get exactly what they get today.
- `GET /cast/log` for a page opened in the middle of the game: the log with the caster labels. It is an internal route
  (signed like `/view`), reached only through Cloud Run's `/api/games/{id}/cast/log`, which checks the cast session
  and the ticket (security review S7). No caster data is readable from the object without a check.
- Python side: `LiveService.cast_view(game_id, account, cast_session)` and the `/api/games/{id}/cast/...` routes in
  `api/live.py`.

### 7.3 Revocation

When an admin revokes a caster (or the caster role, or the account is deleted), the cast session is deleted, and
Python tells the object (`/internal/.../cast-revoke {account}`), which closes that account's caster sockets. Ticket
refreshes also fail, and the object closes a socket whose ticket expired (section 7.2), so even a lost message takes
effect within 10 minutes.

### 7.4 Frontend

`web/js/cast.js` plus a `CAST` flag in `state.js`. It reuses the play page's board and the replay's point-of-view
switch (`S.pov`, the eye buttons), so the caster flips between player 1 and player 2 and both hands, endgame cards and
hidden choices show for the chosen side.
- No action bar, no Undo, no decisions.
- Clocks and the log stay, and a clear "Caster view" badge shows.
- The chat works as for any logged-in spectator, with the one-line reminder above the box that the players read it.
- A Show cursor / Hide cursor toggle (section 7.5), kept in `localStorage`.
- Leaving caster mode drops the cast session and returns to the plain spectator view.

Update `docs/frontend_architecture.md` and `changelog.md` with the frontend work.

### 7.5 The selected player's cursor, live

This is nice to have, not required: package C8, built after C1 to C7.

- **Always shared:** in every tournament match the players' cursors go to the casters. There is no player setting.
  The match page and the game page say so: "Your cursor is shared with the casters of this match".
- **Caster toggle:** each caster can hide or show the cursor on their own page.

**What the player's page sends.** In a tournament match, the player's page sends cursor samples over its existing seat
socket:
- only while a caster follows that seat (built: the caster page says whose cursor it follows, see Cost);
- a sample every 0.1 s when the cursor moved, 3 samples to a message (built: about 3 messages a second);
- the position in the 1920-px layout units the viewer is laid out in, so the zoom to the window does not matter;
- a **semantic target** where there is one: the element under the cursor, for example "hand card A427", "display
  slot 3", "map hex (4, 2)", "action card Build".

The target is needed because the two pages need not have the same layout: the hand can be a tray or a fan (setting
"Hand display") and the dock can be open or closed. The caster page draws a cursor at the position and highlights the
target, so the caster sees what the player is looking at even where the layouts differ.

**Who receives it.**
- The Table object relays the samples **only to caster sockets**, never to the other seat or to spectators. A hover
  over a card in your own hand, or over the card you are about to take, is information for the opponent.
- The samples pass straight through: never in SQL, never in the record.
- The object checks each sample before relaying it (security review S6): a fixed shape (numbers in the layout's
  range, a target from a fixed list of kinds with a short id), at most 1 KB, at most 5 messages of at most 5 samples a
  second per seat (more are dropped). The caster page draws the target as text, never as HTML: the samples come from a player's page, which a
  player controls.
- The caster page shows the cursor of the player whose view is selected, unless the caster hid it.

**Cost (built, 2026-12-13, changelog 156).** Every incoming WebSocket message wakes the Table object and is billed
(20 to 1), so the samples are batched (3 per message, the caster page plays them back at the pace they were taken) and
sent only for the seat a caster follows: the caster page sends `{type: "watch", seat}` (the chosen side; null while it
hides the cursor; also `watch` in its ticket message), the `casters` message to the seats carries `watch: [seat 0,
seat 1]`, a player's page sends only while its seat is followed, and the object drops a message nobody follows before
reading it. So at most one player sends, about 3 messages a second while the mouse moves and none while it rests (it
was 10 a second from both players while any caster was connected). The keep-alive "ping" of every page is answered by
`setWebSocketAutoResponse` without waking the object.

**The caster view costs nothing while nobody casts.** No caster view is stored: the Table object makes it from the two
seat views when a caster socket is open (`casterState`), and `GET /api/cast/{game}/view` makes it the same way
(`LiveService.cast_view`). A stored view was about 24 KB a move (27 MB of writes in a 1,144-move test game, as much
as the three other views together). The casters' log (`GET /api/cast/{game}/log`) is kept per game on Cloud Run and
reads only the new steps (`GET /record?since=n`), not the whole record (6 MB at the end of that game) at every reload.

## 8. After the game

The record and its replay (`replay/from_record.py`) are unchanged. Whether the replay of a cast match offers both
views to everyone, as a BGA replay does, follows the existing replay rules; nothing is cast-specific there. The cast
sessions end with the table (the object deletes itself after the archive). `cast_audit` and the registrations stay in
D1. The rating change shows on `end.html` as for any rated game.

## 8b. Casting any table (owner 2026-12-21)
A caster may also cast a running game that is not a tournament game, with the players' consent instead of a registration and a passphrase. The caster asks (`POST /api/cast/{game}/request`: login, caster role, not seated, the game playing and not a tournament game, at most `CAST_TABLE_MAX` = 4 per table, a declined request waits `CAST_RETRY_MS` = 10 min); both seats answer (`POST /api/games/{game}/casters/{account}/accept|decline`, seat token; `GET /api/games/{game}/casters` lists the open and accepted requests, seats only); when both accepted, `POST /api/cast/{game}/open` gives the cast session and ticket (`CastService._allowed` lets a table grant through, `LiveService.cast_granted`; `unlock` refuses it: no passphrase). The grant lasts as long as the game is being played; either player ends it (`.../end`, the caster's sockets close at once and the session's ticket refresh fails). Requests live in the keeper's config `cast_requests` (account -> name, at, answers, status pending / accepted / declined / ended); changes are pushed as `{type: "castreq"}` without names. Every request / open is in `cast_audit`. No shared cursor outside tournament games. Tests `tests/test_cast_tables.py`.

## 9. Production

Live games and accounts are off on production today (`DISABLED_FEATURES` has `live accounts`), so casting works on
develop first.
- New feature key `casting` in `DISABLED_FEATURES`.
- **A Content-Security-Policy on the site** (`pages/_headers`) before casting is on (security review S6): scripts only
  from the site itself, `connect-src` only to the API and the Worker. The site has none today. With the caster view on
  the page, any script injected through a chat message, a username, a tournament label or a cursor sample could read
  both hands and send them to a player. All user text (chat, names, labels, admin page) is rendered as text.
- The pages `admin.html`, `casting.html` and `match.html` go into `PUBLIC_PAGES` of `scripts/deploy_pages.py` only
  when casting launches.
- Deploy order, as for the earlier D1 work: the D1 migration (dev and prod databases), then the Worker (new socket tag
  in the Table object; no new Durable Object class, so no new migration tag), then Cloud Run, then Pages.

## 10. Work packages

Progress: C1 built on the branch `casting` (2026-12-12): roles, audit log, admin routes and page, `grant_role.py`, the lobby notice op `tell`.
C2 built (2026-12-12): tournaments, series, matches (`tournaments/`, migration 0007 `tournament_docs`), the match page, the admin page's Tournaments section, the result data at the wrap-up (most of C9: `GET /api/tournaments/{id}/results`).
C3 built (2026-12-12): `tournaments/casters.py` (`CasterService`). Two changes from section 5: the registrations are documents of the kind `registration` (CR{n}) in `tournament_docs` (with a `ref_id` column), not a table of their own, and the approved casters are also listed in one "cap document" (the series, or the match on its own) so the limit of 4 is checked in one compare-and-set; the second-account hint only says that the caster's account is new (under 30 days): the sessions keep no address, so the same-network hint needs an address hash on the sessions first (not built). Pages `web/casting.html`, the admin page's Caster requests, the casters list of `match.html`.
C4 built (2026-12-12): `tournaments/cast.py` (`CastService`) + `tournaments/caststore.py` (migration 0008: `cast_audit`, `cast_sessions`) + the word list `src/ark_nova/tournaments/eff_large_wordlist.txt` (in the package, not `data_manual/`, since the image only carries `src/`; 7775 words: `yo-yo` is left out because `yoyo` is in the list and the hyphens are dropped). Changes from section 6: the routes are `/api/cast/{game}/status|unlock|ticket` (not under `/api/games/`, so the `casting` gate and the site-wide limiter cover them too); a wrong passphrase answers `wrong_passphrase` with the tries left and a lock answers 423: both only reach an account that passed every check before the passphrase; an admin's clearing starts the count of 5 again; the caps are 20 failures per address and 30 per game in 15 minutes. The Caster mode button and the passphrase field on the table page come with C6.
C5 built (2026-12-12): the caster view is a fourth stored view, role `caster` (`projection.caster_view`: both seat views as their players get them, with each seat's own lines of the move and without `decision`, plus the move's line in the third person, the record's `label`), written only for a tournament game (`Cached.cast`). (Since 2026-12-13 none is stored: the Table object and `LiveService.cast_view` compose it from the two seat views; section 7.5, Cost.) The Table object (`cloudflare/src/table.ts`) takes `GET /ws?cast=1`, sends nothing until the first message `{type: "ticket", ticket}` passes `verifyCastTicket` (prefix `castws|`, the game id of the config), closes a socket without a ticket after 5 s (an alarm) and before any send once its ticket expired; `POST /cast-revoke {account}` closes an account's caster sockets (called when a registration stops being approved and when the caster role is revoked); `{type: "casters", names}` goes to the seats and the casters, not to the spectators. Changes from section 7: no `/cast/log` route on the object: Cloud Run reads the steps through the signed `/record` it already has (`LiveService.cast_log`), behind `GET /api/cast/{game}/view|log` with the cast session; the in-turn lines (`subs`) are each seat's own, so a caster who switches to a seat reads that player's wording.
C6 built (2026-12-12): `web/js/cast.js` (state `S.cast`), the `#castbar` card in the play page's Control pane (the info box is hidden on the play page), changelog section 149. The log is the chosen player's: their words and what they could not see hidden, built again at every switch of side, reload and gap after a lost connection (`rebuild` in `cast.js`, from the caster states the page saw and `GET /api/cast/{game}/log`; changelog 155, owner 2026-12-13).
C7 built (2026-12-12): the Content-Security-Policy (no inline script, `connect-src` = the site and the live Workers) is set in `pages/_headers` for the play page and the tournament pages only (`/play`, `/casting`, `/match`, `/admin`), not site-wide: the other pages still have inline scripts; the play page's inline script moved to `web/js/play-page.js` for it (`tests/test_csp.py`). `scripts/cast_audit.py SEED MODE MW MAXMOVES` plays a random tournament game through `LiveService` + `FakeKeeper` and checks after every move that the caster view holds both seat views (minus `decision`), that no seat or spectator payload or line holds a card that role may not see and the caster view no card of a pile (a card public, or the seat's own, in the position before the move is allowed: a discarded card is named by its line), and that no other push carries `seats`; `tests/test_cast_audit.py` runs two short seeds. Known blind spot: a card drawn and discarded within one move is allowed only through the seat's own lines.
C9 built (2026-12-12; the code came with C2): `tests/test_match_results.py` checks every field of a match result, each player's own map and turns (they can differ), the series' game numbers and score in `GET /api/tournaments/{id}/results`; the true tie and the concession are in `tests/test_matches.py`.
C8 built (2026-12-12): the live cursor. The "casters on / off" signal is the `casters` list the seats already get (no new message); a page knows a tournament game from `tournament` in `GET /api/games/{id}`; the targets are a card (`hand` / `display` / `card`), an action card or a building (the map's hexes have no element of their own, so a hex is only the position); the Table object (`checkCursor`, `cursorAllowed`: 20 a second per seat, 1 KB) relays to the caster sockets with a valid ticket only. Changelog 151. Also: a failed ticket request no longer leaves caster mode unless it is a 403 (the page tries again), and without `INTERNAL_SECRET` no ticket is made (the page polls).
Owner, 2026-12-13: every casting control is in the settings (gear menu; no zone of its own on the page) and the side is chosen with the eye next to a player's name, as in a replay (changelog 154). Spectators of a live game reach the settings through the game menu, which they now get with its Settings item only.
Also built: the end screens name the second player the winner of a tournament match's true tie (changelog 152; `tie_to_second` in `GET /api/games/{id}/result`, the registry's config keeps `tournament`), and the caster's chat reminder.

| # | Package | Main pieces | Tests |
|---|---|---|---|
| C1 | Roles | migration 0006 (roles + audit), store ops in Memory / Sqlite / D1 / `store.ts`, `require_role`, `grant_role.py` (D1 only, no web route) role grants notify all admins, `/me` roles, admin page Roles tab | `tests/accounts/test_roles.py`, `cloudflare/test/store.test.ts`, the D1 contract test |
| C2 | Tournament matches | `tournaments`, `tournament_series`, `tournament_matches`, `live/matches.py` (`MatchService`), `/api/tournaments...`, `/api/matches...` (admins create and edit; admins and the players set the time; a player's time waits for the other's confirmation), `match.html`, the series (all matches created at once, the next opens after the last, the score and the `not_needed` games), the always-on Ready and the rated start through `LiveService.create`, notices to players and casters, profile listing, wrap-up writes the result, abandoned game reopens the match | `tests/test_matches.py` (two scripted players against `FakeKeeper`, as in `test_live_service.py`): the game is rated; only admins create; a missed time still lets the match start; a player's time needs the other player's confirmation; an abandoned game reopens the match; a Bo3 ends at 2 wins with game 3 `not_needed`; a Bo2 plays both games and can end 1-1; game 2 opens only after game 1; the first player alternates; a true tie goes to the second player and is rated as their win; every time (an admin's too) needs both confirmations |
| C3 | Registrations | `caster_registrations`, register / withdraw / approve / reject / revoke, at most 4 approved, `casting.html`, admin Requests tab, the signed-up list on `match.html` | `tests/test_cast_registrations.py`: a seated account is refused; an admin who plays the match cannot approve its casters; a player change revokes; a fifth approval is refused; the players see the signed-up casters |
| C4 | Passphrase and unlock | word list in `data_manual/`, generation at start, show once (plain text deleted when shown) and Regenerate, unlock with every check, cast sessions, tickets, limits, `cast_audit` | `tests/test_cast_unlock.py`: a player with the right passphrase is refused; wrong role, rejected or revoked registration refused; a second Show returns nothing; lockout after 5; a lobby ticket refused as a cast ticket |
| C5 | Keeper caster role | socket tag, ticket check, caster payload on append, `/cast/log`, revocation, the "casting now" list pushed to the seats | `cloudflare/test/table.test.ts`: caster payload only on caster sockets; a socket without a valid ticket gets nothing; an expired ticket closes the socket; revoke closes sockets; the seats get the caster names when one joins or leaves, spectators do not |
| C6 | Caster page | `cast.js`, POV switch, log, badge, chat reminder | a page test in the manner of the existing `.test.mjs` files, plus a manual check on develop |
| C7 | Leak audit | the CSP header, plus `scripts/cast_audit.py`: plays a random tournament game through the service (like `live_audit.py`) and checks after every move that no spectator or seat payload or label holds a card that role may not see, and that a caster gets both seats | runs in CI as a short seed set |
| C9 | Result data (for the colleague's reports) | the match and series `result` JSON (section 4.4, maps and turns per player), `GET /api/tournaments/{id}/results`, the wrap-up hook | `tests/test_match_results.py`: the fields, per-player maps and turns, a true tie stored as the second player's win |
| C8 (nice to have) | Live cursor | throttled samples + semantic target from `play.js` in tournament matches, relay to caster sockets only, casters on / off signal to the seats, cursor and highlight on the caster page, the hide / show toggle, the notice to the players | `cloudflare/test/table.test.ts`: cursor samples never reach the other seat or spectators; nothing is sent while no caster is connected |

**Order.** C1, then C2 and C3 (they can run side by side), then C4, then C5, then C6, then C7. C7 has to pass
before casting is switched on anywhere a real match is played. C9 (the result data) can be built right after C2, since it does not depend on casting. C8 comes last.

## 11. Security review (2026-12-12)

A review of this plan against the code (develop at 5046bb0). The fixes are written into the sections named; all are part of the plan except S3 (owner decision).

| # | Severity | Problem | Fix |
|---|---|---|---|
| S1 | High | Admins are often players. An admin playing a match could approve a second account of their own as its caster (or grant it the role) and see the opponent's hand. | An admin who plays a match or series has no admin rights over it (section 4.2); every role grant notifies all admins (section 3); the approval shows a second-account warning (section 5). |
| S2 | High | The bootstrap planned a web route taking `INTERNAL_SECRET`. That secret is typed into `site-stats.html` by people, so anyone who knows it could make themselves admin. | No web route grants roles by secret; the first admin is written with `wrangler d1 execute` (section 3). |
| S3 | High | Admin and caster accounts are protected by a password only. One guessed or reused admin password gives everything. | Not fixed: two-factor login is not required (owner decision, 2026-12-12). Listed under what stays. |
| S4 | Medium | The plan said a lost revoke message takes effect within 10 minutes, but the ticket is only checked when the socket opens: an open caster socket would stay open for the rest of the game. | The object keeps each socket's ticket expiry and closes expired sockets before every send; the page refreshes the ticket over the socket (section 7.2). |
| S5 | Medium | The passphrase sat in plain text in D1 from the start of the game until it was shown, and D1's backups and Time Travel keep old rows for 30 days. | The passphrase is made when the caster presses Show; only its hash is ever stored (section 6). |
| S6 | Medium | The site has no Content-Security-Policy. With both hands on the caster's page, one injected script (chat, a name, a label, a cursor sample from a player's page) could send them to a player. | A CSP before casting is on; user text rendered as text; cursor samples checked by the object (sections 7.5, 9). |
| S7 | Medium | The object's `/cast/log` had no stated check, and the unlock route is under `/api/games/`, which the site-wide rate limiter skips. | `/cast/log` is internal, reached only through a checked Cloud Run route; the unlock route has its own per-account, per-game and per-address limits (sections 6, 7.2). |
| S8 | Low | A ticket in the WebSocket URL lands in Cloudflare's request logs. | The ticket is the socket's first message (section 7.2). The existing lobby socket (`push.js`, `?ticket=`) has the same habit; its ticket only lists lobbies, so it can stay. |
| S9 | Low | Unlock refusals that say why (no role, not approved, seated) tell a prober which check failed. | One plain 403 for every refusal before the passphrase check (section 6). |

**What stays (accepted by the owner's decisions):**
- Admin and caster accounts are protected by their password only (S3; no two-factor login). The login attempt limiter
  of `accounts/service.py` still applies.
- A player watching the live broadcast, or a caster passing on what they see. There is no delay (owner decision), so
  this rests on the tournament's rules and on trusting the approved casters.
- An admin approving a second account of a player that does not look like one. The warning in section 5 is a hint,
  not a proof.

What was checked and is fine: a player cannot try passphrases at all (the seat check comes before the passphrase
check); the seat views already hide the deck order, the discards and the seed, so the caster view cannot leak future
draws; the session cookie is `HttpOnly`, `SameSite=Lax` and `Secure` on HTTPS (`api/accounts.py`); the ticket's
purpose prefix keeps a lobby ticket from passing as a cast ticket; the cursor samples go only to caster sockets.

## 12. Open questions

None (2026-12-12). The spreadsheet reports are the colleague's (section 4.4).
