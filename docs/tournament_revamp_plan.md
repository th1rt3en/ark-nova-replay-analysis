# Tournament management revamp: plan

Status: draft, owner's answers folded in (2026-12-17). Nothing here is built yet. Decisions are in section 14.

## 0. Why, and what exists today

Today's system (`src/ark_nova/tournaments/service.py`, `api/tournaments.py`, `web/admin.html`, `web/match.html`, docs/casting_plan.md section 4) has these parts:

- **Tournament `TR{n}`.** A name plus default settings. The settings are `game_mode`, `time_control`, `marine_worlds`, `bdw_maps`, `map_options` and `first_player` (random / player_a). `bdw_maps` becomes a map pack inside `map_options` (section 5).
- **Series `TS{n}`.** Formats are Bo1 / Bo2 / Bo3 / Bo5 / Bo7. Who plays first alternates. A true tie goes to the player who went second.
- **Match `TM{n}`.** One game. The time is agreed by the players. A Ready button on each side; when both are ready, a rated live game starts with both accounts on their seats. Up to 4 casters.
- **Documents.** Everything is stored in D1 `tournament_docs`. An admin creates every series and match by hand.
- **Results JSON.** For the colleague's spreadsheets.

Every past tournament (`tournament_configs/`, 18 distinct configs) was run on BGA. Brackets lived on Challonge and Google Sheets, sign-ups and results on Discord and Google Forms, and map picks and bans were done by hand in chat.

The revamp should do three things:

1. Run all of those formats on the platform, from sign-up to the final standings.
2. Make the map procedures (Sydney, Darwin, bans) part of the system instead of a chat ritual.
3. Offer what BGA cannot: Ark960, the BDW maps, forced rules such as "build first upgrade", and per-game settings within a series.

## 1. What the past configs need

| Config | Stages | Series | Maps | Settings | Special |
|---|---|---|---|---|---|
| emu_s1 | groups (Bo1 games) → knockout | Bo1 in groups, Bo5 KO | same map random; Map Pack 1; 10 banned; 4 bans in KO | base, normal speed | — |
| emu_s2 | Initial Stage: groups of 16, 15 Bo1 each, 3 phases with deadlines → later stages | Bo1 | same map random | base | phase gating and a contact person per group (artifacts of scheduling by hand, not carried over: section 8) |
| emu_s3 | 8 groups × 8, single round robin → determination match (#2 vs #3) → 16-player double elimination | Bo3 groups; Bo5 determination (#2 starts 1-0); upper Bo5, lower Bo3; Grand Final Bo7 (upper winner starts 1-0) | Sydney, bans P2-1 / P1-2 / P2-1, blind picks, reverse rematch, no repeats; pool 1-9 + 1a-8a, no 10 | base | checkpoint (3/7 matches by a date; replaced by reminders, section 8); time violation = the opponent may ask for a replay; tiebreakers: game diff, H2H, Sonneborn-Berger, Bo1 tiebreak match |
| emu_s4 | groups → 24-player double elimination ("Perception" / "Scavenging" brackets), group #1 gets a bye | upper Bo5, lower Bo3, Grand Final Bo7 (upper winner 1-0); optional break | Sydney: Bo3 4 random + 2 each [1-2-1], Bo5 0 random + 3 each [1-2-2-1], White bans first; all maps incl. 10 | Marine Worlds, Map Pack 1+2, alt maps | time-out = loss (except server issues); expelled = loss; no turn-based play; White has the first player advantage (FPA) in game 1 |
| ostrich_feb_25 | single elimination R32 → final, weekly deadlines | Bo3 | same map random 1a-8a | base | — |
| ostrich_mar_25 | single elimination | Bo3, final Bo5 | Sydney 1-2-1, lower seed bans first (Bo5: 1 ban each); pool 1a-8a + 9 | Marine Worlds | seeds |
| ostrich_may_25 | (file is a copy of aug_25; the real one is not needed) | — | — | — | — |
| ostrich_aug_25 | single elimination | Bo3 | every game on 7a | base | — |
| ostrich_sep_25 | single elimination | Bo3 | 1a-8a random mirror | base | — |
| ostrich_oct_25 | single elimination | Bo3 | 1a-8a random mirror | Marine Worlds, fast | — |
| ostrich_nov_25 | single elimination | Bo3 | 1a-8a random mirror | G1 base, G2 MW, G3 by an earlier coin flip; fast | per-game settings |
| ostrich_dec_25 | single elimination, longer final deadline | Bo3 | Sydney without bans; 11-14 + T1 | MW, Friendly, no timer | untimed (rated on our platform: every tournament game is) |
| ostrich_jan_26 | single elimination | Bo3 | "Sydney 2.0" (rules on Discord); 1a-8a + 9 | mixed G1 base / G2 MW / G3 random; fast | — |
| ostrich_feb_26 | single elimination | Bo3 | every game on 14 (Lagoon) | MW | — |
| ostrich_jul_26 | league: 4 opponents each → top 4 SF / F | Bo3 | Darwin, no bans; all maps | MW | picks before the table (not on the clock); colours alternate; tiebreakers: match wins, game record, H2H, SB |
| ostrich_aug_26 | league (4 opponents) → top 4 | Bo3 | Sydney, no bans; 9 and 10 off | MW | **mandatory: build first upgrade** (else the game is lost); each player is White in 2 of 4 matches |
| ostrich_sep_26 | league Bo2 (1 point per game) → top-4 Bo3 | Bo2, Bo3 | T1 only, same map | — | Bo2: FPA random in G1 then alternating; Bo3: White has FPA in G1; tiebreakers: Bo3 series wins, H2H, SB |
| ostrich_oct_26 | league Bo2 vs 4 random opponents → top 4 | Bo2, Bo3 | MW mirror random | MW | SB defined per game (1-1 counts once, 2-0 twice); the higher seed is White |
| ostrich_nov_26 | league Bo2 (4 random opponents) → Final Four Bo3 | Bo2, Bo3 | Sydney 2 random bans + 2 each (6 in all); 1a-8a, 11-14, T1 | MW | — |

Requirements that follow (every one is covered below):

- **R1. Stages.** Round robin in groups, a league with N drawn opponents, single elimination, double elimination, playoff (top N), a determination match, and a tiebreak match.
- **R2. Advancement between stages.** Group ranks go to bracket slots, with byes and seeds.
- **R3. Series formats.** Best-of N, a fixed number of games (Bo2, one point per game), and a head start (1-0).
- **R4. Settings per game.** Different settings within a series, including a coin flip revealed after the game before.
- **R5. Map procedures.** Fixed map, random mirror from a pool, Sydney (blind picks, reverse rematch, no repeats, random and player bans with a ban order, who bans first), Darwin, free pick. The pool can be an explicit list.
- **R6. Colours.** White / Black and the first player: random, alternating, higher seed, balanced across league matches, "White has FPA in game 1".
- **R7. Scheduling.** Rounds with deadlines and a longer final deadline. The players arrange their games on the platform, so the crutches of hand-run scheduling (phase gating, contact persons, checkpoints) are not needed (section 8).
- **R8. Standings.** Points, configurable tiebreaker chains, and Sonneborn-Berger (SB) per game or per series.
- **R9. Policies.** True tie, time-outs (loss, or loss with a replay option), forced conditions, server-issue replays, walkovers.
- **R10. Timed or untimed.** Every tournament game is rated on our platform (owner 2026-12-17: no friendly tournament games; dec_25 was Friendly only on BGA).
- **R11. Registration, seeding, group draw, public pages** (replacing Challonge, Sheets and Forms).
- **R12. Platform-only content.** Ark960, the BDW maps, peaceful mode, engine rule flags (forced and disallowed upgrades).
- **R13. Admin powers at any point.** Extend deadlines, disqualify players, override game and series results.
- **R14. Local time.** Every time on every page is shown in the viewer's local time.

## 2. Concepts and data model

```
Tournament TR
 ├─ entrants TE (account, seed, group, status: registered / confirmed / withdrawn / disqualified)
 ├─ stages TG (ordered; type + config + advancement rule)
 │    └─ rounds (inside the stage document: number, name, opens_at, deadline)
 │         └─ series TS (two slots → two entrants once known; format; map procedure state)
 │              └─ games TM (one live game)
 ├─ ruleset (defaults: settings, policies, tiebreakers), overridable per stage / round / series / game
 └─ audit log (every admin action: who, when, what before, what after, reason)
```

- **Naming (decided).** **Series** is the meeting of two players (Bo3 ...), everywhere in the UI and docs. **Game** is one table. The code's "match" for one game becomes "game" in the UI. The ids stay TS / TM, so stored documents and links keep working.
- **Platform only (decided).** Every game of a tournament is played on the platform. There is no BGA result entry and no mixed tournament.
- **Storage.** Keep D1 `tournament_docs` (kind, id, tournament_id, account_a, account_b, status, ref_id, version, data JSON).
  - New kinds: `entrant` (TE), `stage` (TG) and `audit` (TA).
  - Map picks and bans live inside the series document (a `procedure` block), so one versioned write covers a pick. Rounds live inside the stage document.
  - All writes stay compare-and-swap on `version`, as today.
- **Settings resolution.** Settings resolve in the order tournament → stage → round → series → game number (`games[n]` overrides). The resolved settings are frozen into the game when it is created, as `LiveService.create` does today.
- **Slots.** A bracket series is created when its stage is generated, with slots such as `{from: "G3#1"}` (winner of group 3), `{from: "TS41", take: "winner"}` or `{bye: true}`. A slot is filled when its source is decided. A series with both slots filled opens, and a bye advances at once.

## 3. Stage types

Every stage has a `type`, a `config`, the series format (per round where it differs), and `advance` (who goes on, and into which slot of the next stage).

| Type | Config | Covers |
|---|---|---|
| `round_robin` | groups (count, size), single / double round robin, the group draw (by seed pots / random / by hand) | emu_s1-s4 groups |
| `league` | N opponents per entrant, the draw (random, seeded random, Swiss later), no repeats, colour balance | ostrich_jul_26 onward |
| `single_elim` | size, seeding (standard 1-v-16 / random / by hand), byes for the top seeds, third-place match on / off | most ostrich, emu KOs |
| `double_elim` | size, byes, upper / lower formats per round, Grand Final format + head start for the upper winner, names of the two brackets ("Perception" / "Scavenging") | emu_s3, emu_s4 |
| `playoff` | top N from the previous stage, then a `single_elim` | league → top 4 |
| `determination` | a series between given ranks (for example #2 vs #3 of each group), format, head start for the higher rank | emu_s3 |
| `tiebreak` | made on demand by the standings when the tiebreaker chain ends in "tiebreak match" (Bo1 by default) | emu_s3 |
| `manual` | the admin creates series by hand (today's behaviour; also what old tournaments become) | one-offs, show matches |

**League draw.** Each entrant gets exactly N opponents, with no repeats.
- Each entrant is White in N/2 series when N is even. The higher seed is White when the rule says so.
- The draw is a small matching problem: try a seeded random draw, retry, and fall back to a solver. Its seed is stored, so the draw can be shown and re-run.

N defaults to 4 (every past league, and almost every future one). An odd number of entrants is fine whenever N is even. With N = 4, 5, 7, 9 or 23 entrants all work: 7 entrants × 4 opponents = 28 player slots = 14 series. The draw is impossible only when N and the entrant count are both odd, because every series uses two slots:
- 7 entrants × 3 opponents = 21 slots, which would be 10.5 series.
- So one entrant has to play 2 or 4.

In that case the wizard refuses the setup and suggests N ± 1 or a field of ±1 entrant. The draw is run on the confirmed entrants only (after check-in), so a late withdrawal before the draw cannot cause it.

## 4. Series formats

```json
{"games": 3, "win_at": 2, "scoring": "series", "head_start": null}
{"games": 2, "win_at": null, "scoring": "per_game"}
{"games": 7, "win_at": 4, "head_start": {"slot": "upper", "wins": 1}}
```

- **Best-of (Bo1/3/5/7).** The series stops as soon as `win_at` is reached.
- **Fixed length (Bo2).** All games are played, and each game counts in the standings. 1-1 is a drawn series (SB counts it once, oct_26).
- **Head start.** Pre-credited wins, for finals only: the Grand Final and the determination match. They never meet a standings table. Validation refuses a head start in a `round_robin` or `league` stage.
- **Optional break between games.** A countdown shown on the series page (emu_s4).

## 5. Game settings, including what only our platform has

The settings block is the current `SETTING_KEYS` plus new keys:

| Key | Values | Notes |
|---|---|---|
| `game_mode` | `original`, `random-mirrored`, `free-select`, `ark960` (not `custom-map`: refused) | the map procedure (section 6) decides the maps; `game_mode` decides what else changes |
| `marine_worlds` | bool, or `"coin"` | `"coin"` is a coin flip that decides whether a game is played with Marine Worlds or the base game (nov_25 / jan_26 game 3). The flip is drawn when the series is created and stored, but nobody sees it, the players included, until game n-1 ends (decided: game 3's flip is revealed after game 2). Then it shows on the series page and in a notice. If the series ends before that game, it is never revealed |
| `map_pool` | an explicit list of map ids, or `map_options` + `exclude` | e.g. "1a-8a + 9", "11-14 + T1", "all but 9 and 10". `map_options` = {pack1, pack2, bdw, alt}: the BDW maps are a map pack like Map Pack 1 and 2, with no separate setting. Only admin-approved map packs: the official maps (base, Map Pack 1 and 2, the alternative maps) and BDW; no map made by a player |
| `time_control` | preset / custom / `"none"` | `"none"` is new (dec_25 had no timer): no clock, no overtime claim |
| `rated` | — | not a setting: every tournament game is rated (owner 2026-12-17) |
| `peaceful` | bool, default `false` | peaceful mode: the animals with hostile abilities get their peaceful effects instead (Venom, Constriction, Pilfering, Hypnosis). The engine already has it (`GameConfig.peaceful`, `animal_abilities.peaceful_effects`, fitted to BGA's peaceful logs), but only replays use it. Work package T0c makes it reachable from live games |
| `rules` | ruleset block (docs/custom_rulesets_plan.md) | engine rule flags; the first ones are `upgrade_order` and `no_upgrade` (see below) |
| `draft_action_cards` | bool | if a tournament wants the action card draft |

The platform-only content in a tournament:

- **Ark960.** Only with procedures that give both players the same map: fixed or random mirror. It is also allowed with Sydney or free pick, but only if both players must pick the same map; asymmetric Sydney picks and Darwin are refused (decided: refuse the combination for now). The study phase stays off the clock. The fixed Ark960 time control (10 min + 30 s) is the default but can be overridden.
- **BDW maps.** A map pack: "Include Board Design Workshop" (`map_options.bdw`) puts `BDW1`-`BDW4` in the pool next to Map Pack 1 / 2 and the alternative maps, and an explicit list can name them one by one. The separate `bdw_maps` setting goes away everywhere on the platform, not only in tournaments (work package T0b).
- **No custom maps (owner 2026-12-17).** Tournaments use only admin-approved map packs, chosen as settings: the official maps (base, Map Pack 1 and 2, the alternative maps) and the BDW pack. The maps players make in the map editor are never in a tournament (the settings refuse `game_mode: custom-map`, a pool takes only known map ids).
- **Engine rule flags.** A general mechanism for future formats. Nothing is hard-coded to one card.
  - **Forced upgrade order.** `rules: {"upgrade_order": ["build"]}` lists the action cards whose upgrades must come first, in order.
    - Any of the five cards can be named: animals, build, cards, sponsors, association.
    - The list can be longer: `["build", "animals"]` = the first upgrade must be Build, the second Animals.
    - aug_26's "Mandatory: build 1st upgrade" is `["build"]`.
  - **What the engine does.** While the order is not done, every upgrade, from any source, can only go to the next card of the list. Another upgrade is not a legal action: it is not offered, and the engine refuses it if sent. A source that lets the player choose (the 2nd partner zoo / 2nd university bonus, the upgrade placement bonuses, the sponsors and projects that upgrade, Ark960 bonuses) offers only that card. Because of this, nobody can lose by mistake and nobody has to check, so there is no "game lost" rule. After the list, upgrades are free as usual.
  - **Disallowed upgrades.** `rules: {"no_upgrade": ["sponsors"]}` (custom_rulesets_plan item 3) uses the same switch. The linter refuses a card that is in both lists.
  - **Where the rule shows.** The rule is part of the ruleset id. It shows in the game's setup banner and in the rules on the tournament page, and it is in the record, so a replay of the game plays by it.
  - **Built on** the ruleset foundation of custom_rulesets_plan (items 1 and 3), so later flags reuse it.
- **Per-game overrides.** For example `games: {"1": {"marine_worlds": false}, "2": {"marine_worlds": true}, "3": {"marine_worlds": "coin"}}`.

## 6. Map procedures

A procedure is a small state machine stored in the series document. It runs before each game's table is created, so picks and bans never use the game clock (jul_26 asked for this explicitly).

The steps have no deadline and no automatic action (decided). A step that has been waiting for a long time shows up in the admin's overdue list. The admin can wait, extend, make the step on the player's behalf, or settle the series (section 10).

| Procedure | Config | Steps |
|---|---|---|
| `fixed` | `map` | none; every game on that map (aug_25 7a, feb_26 14, sep_26 T1) |
| `random_mirror` | `pool`, `no_repeat` | the server draws one map for both from the pool (no repeats within the series by default) |
| `random_each` | `pool` | each player gets their own random map (BGA's "original") |
| `sydney` | `pool`, `random_bans`, `player_bans` (per player), `ban_order` (bans per turn, e.g. `"1-2-1"`, `"1-2-2-1"`), `first_banner` (`white` / `lower_seed` / `higher_seed` / `slot_b`), `no_repeat` (on), `reverse_rematch` (on) | see below |
| `darwin` | `pool`, `random_bans`, `player_bans`, `ban_order`, `first_banner`, `no_repeat` (on) | see below |
| `free_pick` | `pool` | each player picks their own map when the table opens (today's `free-select` mode, inside the game, no repeats) |
| `admin` | — | the admin enters the maps of each game (fallback, show matches) |

**Sydney steps** (the same rules as `tournament_configs/sydney_2.0.md`; "Sydney 2.0" is just `random_bans` + `player_bans`):
1. Random bans are drawn and shown.
2. Player bans follow, in the order given, one at a time. For example, emu_s3's P2-1 / P1-2 / P2-1 is `ban_order "1-2-1"` with `first_banner` = P2.
3. For each game, both players pick blind. A commit stays hidden until both have picked.
4. The same map gives a mirror game, and the next game is a free pick again. Different maps give an asymmetric game, and the next game is the reverse rematch (forced, no pick).
5. Played maps leave the pool.

**Darwin steps:**
1. The bans work as in Sydney.
2. Before each game, White offers two maps. Black takes one for themselves and White plays the other.
3. The roles switch after each game.
4. There are no repeats.

Other rules for the procedures:

- **Pool checks at creation.** The pool must hold enough maps for the worst case: the bans plus what the games can use up. Sydney: 2 maps per pair of games (an asymmetric game and its reverse rematch share them), so a Bo3 with 2 random + 2 × 2 player bans needs at least 6 + 4 = 10 maps. Darwin: 2 per game. A pool that is too small is refused with the count (`pool_too_small`).
- **Engine side.** The game is created with `GameConfig.maps = [map_a, map_b]`, which is already supported per seat, plus `game_mode` for what else changes. The engine's own map selection step (`map_select.begin`) is skipped when the maps are given. Sydney and Darwin need nothing new in the engine, only in the service.
- **Blind picks.** They are hidden from everyone, admins included, until both players have picked (decided: never shown early). A pick an admin makes on a player's behalf is blind in the same way.
- **Audit trail.** Every ban and pick is stored with a time stamp and shown to casters and spectators after the reveal, so casters can narrate the draft.

## 7. Colours and the first player

Two things are decided separately:

- **White / Black** is a series-level label: it decides who bans first and who offers in Darwin. The rule is one of: random, slot A, higher seed, lower seed, or balanced (league).
- **The first player of each game.** In game 1 it is White, random or a coin flip. Later games alternate, which is today's rule.

The rematch option that the configs mention is covered by the alternation. A true tie goes to the player who went second, as today (`tie_to_second`).

## 8. Times and scheduling

**Every time is shown in the viewer's local time.** This covers deadlines, round openings, the agreed game times, the schedule, time proposals, notices, the audit log and the admin pages.
- **Stored:** in UTC (ISO 8601 with `Z`), as `_iso_time` already does.
- **Shown:** by the browser with `Intl.DateTimeFormat` in the browser's own time zone. The zone's short name is shown next to the time ("Sun 21 Dec, 23:59 CET"), and the full UTC time is in a tooltip.
- **Entered:** time inputs (admin deadlines, a player's proposal) take local time and are converted to UTC before sending.
- **One helper** (`web/js/localtime.js`) is used by every page, so no page formats a time by itself.
- **Server text:** text that the server writes and that holds a time (a notice such as "deadline extended to ...") carries the UTC time as data, and the page formats it. The server never formats a time into a sentence.
- **Discord:** for the colleague's Discord side, the results JSON and any events carry UTC times. Discord's `<t:unix>` tags then show them in each reader's local time too.

Scheduling:

- **Rounds** have an `opens_at` and a `deadline`. A series is open once both its slots are filled and its round is open.
- **Not carried over: phase gating, contact persons, checkpoints** (emu_s2, emu_s3). They existed because the players had to find each other on Discord to schedule each game, and the organisers had to chase them. The platform replaces them:
  - **Finding each other**: every open series is on both players' "my tournaments" view, with a time proposal, the opponent's availability and the series chat. Nobody needs a contact person to reach an opponent.
  - **Pace**: the system knows who has not proposed or accepted a time. It sends reminders (a series open for 3 days with no time agreed; the deadline in 48 h / 24 h). The admin page lists the series that are behind. No phase dates or checkpoint dates are needed for this.
  - **Order within a round robin**: any open series can be played in any order before the stage's deadline, and the standings are live.
- **Arranging the time.** Today's propose / confirm flow stays, per game. A series-level proposal is added ("we play all games on Sat 20:00"), plus an availability field per entrant: free text, shown to the opponent.
- **Missed deadline: flag only (decided).** The series shows "overdue" and goes on the admin's list. The system never forfeits, skips or draws on its own. The admin settles it with the overrides of section 10.

## 9. Results and standings

- **Game result**: `win` (score, by points), `true_tie` (goes to the second player), `overtime` (claim), `concede`, `replay` (the game is voided and replayed: a server issue, or the opponent's choice after a time-out), `admin` (set by an admin, with a reason).
- **Series result**: the winner, the game score, and flags for a head start, a walkover and an admin override.
- **Policies** (per tournament, with defaults):

  | Policy | Options | Default |
  |---|---|---|
  | true tie | second player wins / draw | second player wins (every config) |
  | time-out | the opponent can claim a win (today) / claim a win or ask for a replay (emu_s3) | claim only |
  | disconnect / server issue | the admin voids the game and it is replayed | on |
  | abandon by agreement | voids the game, the same game is replayed | on |
  | turn-based play | - | not offered (the platform is real-time only) |
  | rated | per tournament / stage | rated |
- **Standings per group / league**: `points` (series win 1 / draw 0.5 / loss 0, or per-game points for Bo2), then a configurable tiebreaker chain:
  - `series_wins`, `game_diff`, `game_wins`, `h2h` (among the tied, recursively), `sb_series` / `sb_game` (Sonneborn-Berger on series results or per game, as in oct_26), `buchholz` (for a later Swiss format), `tiebreak_match`, `coin`.
  - Every computed standing shows which tiebreaker decided each place.
  - Standings are always computed from the results, never stored, so an override changes them at once.
- **Brackets** are drawn on the tournament page: the upper / lower trees, byes and head starts.
- **Exports**: today's results JSON stays stable for the colleague, who handles Discord, Challonge and the Google Sheets. Any change to its shape is versioned (`"version": 2`) and announced to the colleague first.

## 10. Admin powers (at any point of the lifecycle)

Only admins create and run tournaments (decided). An admin can do the following from registration until the tournament is closed. An admin who is a player of a series still has no power over that series (security review S1).

| Action | Where | Effect |
|---|---|---|
| **Extend a deadline** | registration close, a round, one series, a map step | the new time is in UTC, entered in local time; the series leaves the overdue list; both players get a notice |
| **Disqualify a player** | any stage, also mid-series and mid-game | a running game is ended (as `cancel` does today) and scored per the admin's choice; their unplayed series become walkovers for the opponents; their played results are **kept or annulled**: the admin decides each time, there is no default, and the dialog asks (annulled series vanish from the standings, SB and H2H included); in a bracket the opponent advances |
| **Override a game result** | any game, played or not | sets the winner (and the score if wanted), or voids it for a replay; the series and the standings are recomputed |
| **Override a series result** | any series | sets the winner and the game score directly (e.g. a walkover 2-0, a coin flip); recomputed as above |
| **Withdraw a player** (on their request) | any stage | like a disqualification, labelled "withdrew" |
| **Replace a player** | before their first game in a stage | a reserve takes the slot (from the waiting list) |
| **Re-run the league draw / regenerate a stage** | only while no series of that stage has started | |

**What an override changes further down:**
- When an override changes who advances and the next series has **not started**, its slot simply changes.
- If it **has started or been played**, the series is marked "affected by an override", and the admin chooses one of two things:
  - **reset**: the series is voided, the right player is put in and it is played again;
  - **keep**: the played result stands, and only the record notes the change.
- The system never chains such changes on its own.

**Ratings:** a game's rating change was applied when it ended. An override changes the tournament result, not the rating, so ratings always follow the games as they were played. A voided and replayed game is rated when the replay ends (decided).

**Audit log:** every admin action is recorded with the admin, the time, the old and new values and a reason (the reason is required). Admins see the log on the admin page. The public page marks a result "set by an admin" and shows the reason if the admin ticked "public".

## 11. Entrants, registration, seeding

- **Registration**: open / close dates, a cap, a waiting list, a check-in window before the start (to drop no-shows before the draw), and admin add / remove.
- **Account requirement**: a platform account. Seeding by BGA Elo needs the account's BGA player id. An account without one (`P{n}`) is seeded by hand or goes last.
- **Seed sources** (a pluggable list: a new definition is one function `seed_source(entrants, params) -> {account: value}` plus a label in the wizard):
  - `bga_peak`: the highest BGA Elo (`post_match_elo`) in a window: a BGA season (BGA's own season dates, decided), a calendar month, or a custom date range. BGA's season dates are kept in `src/ark_nova/tournaments/bga_seasons.json` (name, start, end in UTC), added by hand when BGA starts a new season; the wizard lists them;
  - `emu_elo`: the mean of `bga_peak` over the window and the current BGA Elo (the latest `post_match_elo`);
  - `platform_elo`: the platform rating;
  - `manual`: the admin's order.
- **How seeds are computed:** once, when the admin presses "compute seeds", by one BigQuery query over the entrants' player ids (cheap: `all_games_stat_raw` is clustered by player id). The values and the definition are stored in the entrant documents, so a later recompute never changes a running tournament silently. The admin can edit any seed by hand afterwards (audit log).
- **Group draw**: by pots of seeds, random within the pots.

## 12. Pages

- **Admin** (`web/admin.html` → a Tournaments area):
  - **A wizard.** It goes template → stages → formats → map procedure → policies → registration, then shows a preview of the generated schedule. The checks run in the wizard: the pool size, a league with odd N × odd count, a head start in a group stage, Ark960 with an asymmetric procedure.
  - **Live controls.** Seed, draw groups, generate the next stage, plus every action of section 10 and the overdue list.
  - **Templates.** A template library holds the past configs ("Ostrich Owlympics (Bo2)", "Emu Double Elim", ...). A tournament is created from a template and then edited.
- **Public tournament page**: the overview and the rules (rendered from the settings, so they never disagree with what is enforced), the entrants, the group and league tables, the brackets, the schedule with watch and replay links, and the casters.
- **Series page** (today's `match.html`, grown):
  - the ban / pick board;
  - the list of games;
  - per game: Ready → table;
  - the chat between the two players (admins can read and write in it).
- **Player view**: "my tournaments", with the next action ("ban a map", "propose a time", "your game starts in 10 min").
- **Notifications**: the existing bottom-right notices and the push socket carry "your turn to ban", "opponent picked", "series opens", "deadline in 24 h" and "deadline extended". Discord is the colleague's side: the platform gives them the results JSON with UTC times.

## 13. Work packages (suggested order)

1. **T0 Model.** Entrants, stages and the audit log in `tournament_docs`; settings resolution; slots and advancement; migration of today's TR / TS / TM docs (each old tournament gets one `manual` stage). Tests: every old document still opens.
2. **T0b BDW as a map pack.** `map_options.bdw` (`engine/map_select.py` `normalize` / `allowed_ids`) replaces `GameConfig.bdw_maps` and the `bdw_maps` options of:
   - `POST /api/games` and `/api/sandbox/new`;
   - the lobby settings (the Python twin and `cloudflare/src/lobbies.ts`);
   - the tournament settings.

   `web/js/mapopts.js` gets a fourth checkbox, and the separate BDW toggle on the sandbox, lobby and play pages goes away. An old `bdw_maps: true` (in saved states, running lobbies, stored tournament docs) is read as `map_options.bdw = true`, so nothing stored breaks. Replays are not affected, because they give their maps.
3. **T0c Peaceful in live games.** `peaceful` on `LiveService.create`, the lobby settings, the sandbox and the tournament settings, passed to `GameConfig.peaceful`. A badge on the board shows "Peaceful". The tests play the four hostile abilities in both modes.
4. **T0d Local time everywhere.** `web/js/localtime.js`, used by every page that shows or takes a time (the admin and match pages first). The server never formats a time into text.
5. **T1 Series formats and per-game settings.** Fixed-length series, head start (finals only), `games[n]` overrides, coin settings, `time_control: "none"`, `rated: false`.
6. **T2 Map procedures.** Fixed, random mirror, random each, Sydney (random + player bans, ban orders), Darwin, free pick, admin; blind commits; picks made on a player's behalf. Tests per procedure, including pool exhaustion.
7. **T3 Stages.** Round robin, league draw, single elimination, double elimination, playoff, determination, tiebreak; advancement; byes.
8. **T4 Standings and tiebreakers**, including the SB variants and recursive H2H.
9. **T5 Scheduling and admin powers.** Rounds, deadlines, time proposals per series, reminders, the overdue list, all the actions of section 10 with the audit log and the downstream rule.
10. **T6 Registration and seeding**, with the seed sources.
11. **T7 Pages.** Admin wizard and templates, public page with brackets, series page, notifications.
12. **T8 Engine rule flags.** The ruleset foundation (custom_rulesets_plan items 1 and 3) plus `upgrade_order` / `no_upgrade`. Tests cover every source of an upgrade, every card as the forced one, a list of two, plus the differential test with the flag off (byte-identical).
13. **T9 Template library.** One template per past config, each with a test that builds it and simulates a full run with scripted results (a 64-player emu_s3 and a 24-player emu_s4 included), plus admin overrides in the middle of a run.

T0-T3 are enough to run an Ostrich-style monthly tournament. T4-T6 are needed for the Emu seasons.

### Progress

| Package | State |
|---|---|
| T0 Model | built 2026-12-17 (commit after 7ec5082): entrants, stages (manual only), rounds, the audit log, settings resolution, slots and byes, old tournaments read as one manual stage; the admin page's Tournaments tab |
| T0b BDW as a map pack | built and on dev 2026-12-17 (7ec5082) |
| T0c Peaceful in live games | built and on dev 2026-12-17 (7ec5082); the board itself shows no badge (no new zones on the board), the lobbies and the join title do |
| T0d Local time | built and on dev 2026-12-17 (7ec5082): `web/js/localtime.js` already existed; the admin page, the map list and the account dialog use it now |
| T1 Series formats, per-game settings | built 2026-12-17: specs with a head start (finals only), per-game settings, the hidden coin; `time_control: "none"` (an untimed table: no clocks, no overtime claim) at any level of the settings (no `rated: false`: every tournament game is rated, owner 2026-12-17), and a tournament's own time control is kept for Ark960 |
| T6 Registration and seeding | built 2026-12-17: the sign-up (players register / leave / check in, cap, waiting list, admin exceptions, `web/tournament.html`) and the seeds (`tournaments/seeding.py`: peak BGA Elo / Emu Elo in a BGA season, a month or a range, the platform rating, the admin's order; computed when the admin presses Compute seeds, by one query over the games view; the value and the definition stay in the entrant documents; a seed is a rank, an entrant without a value goes last; edited by hand afterwards). BGA's season dates live in `src/ark_nova/tournaments/bga_seasons.json` (not `data_manual/`: that folder is not in the Cloud Run image) and the list is empty until the owner adds them |
| T2 Map procedures | built 2026-12-17: `tournaments/mapproc.py` (fixed, random_mirror, random_each, sydney, darwin, free_pick, admin; bans with a ban order and who bans first; White by chance / slot / seed; the pool checks; Ark960 only with a symmetric procedure), the engine starts on given maps (`new_game` option `maps`, `map_select.begin_given`), the match page's steps and the admin's override. The worst case of the pool check is exact: Sydney uses at most 2 maps per pair of games (an asymmetric game and its rematch share them), Darwin 2 per game. A pool takes only the approved packs' maps (no custom maps, owner 2026-12-17) |
| T3 Stages | round robin (groups by seed pots / at random / by hand, one or two legs, circle-method rounds), league (N opponents, default 4, a random ring: no repeats, White in N/2; odd N x odd count refused with the suggestion), single elimination (standard seeding, byes to the top seeds, third place) and double elimination (upper / lower brackets named as the config says, crossed drops, Grand Final with a head start for the upper winner) built 2026-12-17: `tournaments/brackets.py` + `MatchService.draw_stage` (`POST /api/stages/{id}/draw`, once, all or nothing, the seed kept). Playoff (top N of every table), determination (two places of every table, a head start for the better place) and tiebreak stages (the ties sent to a tiebreak match), and `sources` (any drawn stage takes a table's places or a determination stage's winners, by place then group) built with T4. A stage is drawn when the admin presses Draw it (refused while the source is being played or a needed place is shared) |
| T4 Standings and tiebreakers | built 2026-12-17: `tournaments/standings.py` (points per series / per game / by the format; series_wins, game_diff, game_wins, recursive h2h "if applicable" = every pair of the tied met, sb_series, sb_game as oct_26 defines it, buchholz, tiebreak_match (the place stays open until the tiebreak stage is played), coin (a secret of the stage's draw)); every row says what decided its place; computed from the results on every read, so an override (T5) changes them at once; `GET /api/stages/{id}/standings`, tables on the public tournament page |
| T5 Scheduling and admin powers | built 2026-12-17: game results set / voided and series results set (walkovers) by an admin, the series recomputed from its games; the downstream rule (a waiting series that has not started gets the right player, a started one is marked affected: keep or reset); disqualify / withdraw (a running game ended without a rating, unplayed series as walkovers, played ones kept or annulled: asked every time; a bracket place becomes a bye); a reserve before the player's first game of a stage; a new draw while nothing of the stage has started; deadlines per round or series; the overdue list (deadline passed, a map step waiting over 24 h, no time after 3 days, affected); reminders 48 h / 24 h / no time, each once, from an hourly Worker cron (dev only so far); a time proposal for the whole series and each entrant's availability text. Notices go to the players only (not to Discord: the colleague's side) |
| T7 Pages and players | built 2026-12-17: the public page writes the rules from the settings, draws the brackets, lists the games with time / watch / replay links and "Your series" with the next thing to do (`GET /api/tournaments/mine`); the private chat of a series (its two players and the admins, 30 days); the admin's stage preview (`POST /api/tournaments/preview`: rounds, series, byes, the most games for one player, before the stage is created). The wizard of templates comes with T9 (the preview is its last step). The approved casters' names are public (owner 2026-12-17: match page and series lines) |
| T8 Engine rule flags | built 2026-12-17 (engine 0.3.0-dev, not released): `engine/ruleset.py` + `GameConfig.rules`; `upgrade_order` / `no_upgrade` through `bonuses.upgradable`, the one filter of every upgrade source; a tournament setting `rules`, shown on the tournament, match and join pages; tests drive the upgrade effect for every card, a list of two, forbidden cards, a refused card, three seeded random games, and a tournament game. The differential and golden tests are unchanged with no rules. The release of the rules version comes with the production release |
| Policies, wizard, rest of the plan | built 2026-12-17: the policies of section 9 as the setting `policies` {true_tie: second \| draw, time_out: claim \| claim_or_replay} (a replay asked on a time-out ends the table unrated and opens the same game again: `POST /api/games/{id}/timeout_replay`, the game menu's "Ask for a replay"); White `balanced`; the admin's step-by-step wizard (start / template, stages, formats, maps, settings and policies, sign-up, preview and create: `POST /api/tournaments/build`, every Next checked by `POST /api/tournaments/preview`, which now also checks the settings, the sign-up and each stage's map procedure against the settings); the head start marked on the bracket boxes; the settings of an existing tournament edited on the admin page (audited `settings_changed`); the casters public |
| T9 Template library | built 2026-12-17: `tournaments/templates.py`, one template per past configuration (emu_s1-s4, the Ostrich cups and leagues; ostrich_may_25 is a copy of aug_25 and has none), created with `POST /api/tournaments/from_template` and edited afterwards; the admin page picks one, previews it for N players and creates it. Added on the way: settings per game on a drawn stage (`config.games`), a map procedure per role (`config.maps.lower`, ...), and the role `final` (a final with its own format, mar_25). Each template is played through in a test with scripted results, a voided game and a walkover (emu_s3: 64 players; emu_s4: 36 players into a 24-player double elimination). What a template cannot say is in its `note` (emu_s1's knockout bans with a mirrored map, the unknown group sizes of emu_s1 / s2, Sydney 2.0's details) |
| Match scheduler | built 2026-12-18 (owner's request): each player keeps preferred play times (a week of 15-minute blocks, Sunday to Saturday, dragged on a table) as a default on the profile and publishes a copy to each tournament (button in the tournament's status panel: Publish to this tournament / Save as my default / Copy from my default); once both players of a series have published, the series gets suggested times (both free for an hour, the next 14 days or until the deadline); a click proposes one to the opponent for every game still to play, who accepts with one click; a missed time is no penalty: they choose another one. Replaces the free-text availability field |


## 14. Decisions taken (2026-12-17)

| Topic | Decision |
|---|---|
| naming | "series" for the meeting of two players |
| BGA | platform only, no BGA results |
| Sydney 2.0 | the rules of `tournament_configs/sydney_2.0.md` (random + player bans, blind picks, reverse rematch, no repeats) |
| seeding | peak BGA Elo in a season / month, Emu Elo (mean of peak and current BGA Elo), more definitions later |
| missed deadlines, overdue map steps | flagged for the admin, nothing automatic |
| league with an odd count | fine with an even N; refused only for odd N × odd count |
| head starts | finals only, so they never affect standings |
| forced first upgrade | a general engine rule flag `upgrade_order` (any action card, a list for more than one); aug_26 = Build |
| coin flip of a game | revealed after the game before (game 3's after game 2) |
| ratings after an override | follow the games as played; an override changes only the tournament result |
| disqualification | the admin decides each time whether played results are kept or annulled |
| BGA season | BGA's own season dates |
| league opponents | 4 almost always (default N = 4) |
| peaceful | an engine flag for live games (off by default); the engine already has the rules |
| Ark960 with asymmetric maps | refused for now |
| reset final | none: the Grand Final is one series with a head start for the upper winner (emu_s3 / s4), owner 2026-12-17 |
| custom maps | never in tournaments: only admin-approved map packs (official 1 / 2 / alternative, BDW) as settings |
| blind picks | never shown early, admins included |
| Discord, Challonge, Sheets | the colleague's side; the results JSON stays stable |
| who creates tournaments | admins only |
| admin powers | at any point: extend deadlines, disqualify, override game / series results |
| times | always shown in the viewer's local time |
| casters | the approved casters of a series / game are public (their names on the match page and the tournament page's series lines), owner 2026-12-17; who signed up and was not approved stays private |
| balanced White | `white: "balanced"`: slot a, which the league and round robin draws give every player in half of its series (jul_26 / aug_26 leagues) |
| new pages on the landing page | not linked by us: the colleague links `/tournament`, `/tournament?id=`, `/match?id=` and the admin's Tournaments tab himself (changelog 161) |

## 15. Questions left

None for now. New ones go here as the work packages start.
