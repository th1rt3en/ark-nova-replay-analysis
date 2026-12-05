# Interim check: fork and engine backend (refreshed for the PR)

The changes to the engine and to the backend code of the fork (and the live play backend it shares) on the local copy since the last merged PR (#15, 21 November 2026), for Thong's final check. Frontend changes (move bar, pop-ups, layout) are tested by the owner and not listed. First made on 3 December; refreshed on 5 December 2026 for the PR, against GitHub `develop` at `d0fd88a` (still its newest commit). Section 2b lists what is new since 3 December.

- **1,164**: tests passed in the full suite (1 failed: 941429583 needs `data_manual/sample_maps.json`, not in the repository)
- **51 = 51**: BGA problem list, 41 games: identical on `develop` and on the PR, none new
- **718**: files in the PR (236 changed, 480 new incl. this report, 2 deleted)

**Short version** No bug was found in the fork or engine changes. The merge is clean: `develop` has no commit after `d0fd88a`, which is merged into the local copy. Decided by the owner: **the Fork goes public on production**, so the PR replaces develop's "Fork soon" code on purpose. Still open: the **fork export bucket** on production. Since 3 December the engine got three more changes (an X-back with a Multiplier one X token at a time, no Commercial Harbor sale during a break, a player's break income can be taken back in live play) and live play's undo was audited; section 2b. Section 5 lists what to check.

## 1. Before the PR: merging

The PR is the local copy against `develop` `d0fd88a`: 236 changed and 480 new files (this report included), 2 deleted (`web/js/library_sound.js`, removed on purpose when the library sounds moved to `library_audio.js`, and `web/assets/library-emu-cup-naturalist.webp`). No local file is an older version of a develop file; every difference is a local change. The 36 files also changed on `develop` since PR #15 were checked on 3 December (every develop change is in the local copy; the 14 files edited on both sides were merged three ways and every conflict region was read).

| Files | State |
|---|---|
| 22 files (engine `game.py`, `animal_abilities.py`, `animals_action.py`, `breaks.py`, `project_effects.py`; `api/main.py`, `bgalog.py`, `builder.py`, `options.py`, `sandbox.py`, `view.py`; 9 web files; 2 tests) | Contain every develop change (a three-way merge gives the local file unchanged). |
| `bonuses.py`, `effects.py`, `state.py`, `differential.py`, `replay/fork.py`, `main.js` | Both sides edited the same lines; every line develop added is in the local copy. Merged by hand on 27 Nov, 1 Dec and 3 Dec. |
| `action-bar.js`, `assocbar.js`, `fork.js`, `play.js` | The develop lines missing locally were changed on purpose: the tooltips removed on 3 Dec; the end-of-game show and map-reveal lines rewritten for the per-line steps (the behaviour is kept). |
| `scripts/deploy_pages.py`, `tests/test_deploy_pages.py`, `CLAUDE.md` | Develop's version plus the park page names, with the "Fork soon" code removed: the Fork goes public (box below). |

One point for Thong in `play.js`: develop follows a new live move only when the player was looking at the newest step (`wasLast`). Live play no longer lets anyone step back, so the owner made "always follow" definitive (3 Dec): `wasLast` is removed, so the PR replaces this part of Thong's version on purpose.

New in the repository with this PR (owner, 5 Dec): `assets_src/` (39 MB: the lossless originals of the HD icons, the approved placement art, sound sources) and `scripts/park_render/` (21 MB: the scripts and source pictures of the start page art). Neither was in the repository before; `.gcloudignore` keeps both out of the Cloud Run upload (`assets_src/`, `scripts/`).

**Decided: the Fork goes public on production (owner, 3 Dec)** `develop` (`3ca1f76`) keeps the Fork paled out on production (`soon_fork`). The local copy makes it fully public: `fork.html` is in `PUBLIC_PAGES` and `soon_fork` is gone. The local file also uses the park page names (`observation-tower.html`, `reconstruction.html`, `arcade/…`, `science-library/…`), and `replay.html` stays as a redirect. `CLAUDE.md` says so too.

**Open: exporting a fork on production** "Export as replay" needs `FORK_GCS_BUCKET`, which is only set on develop. With the Fork public, the button answers "coming soon" there until the bucket is set. Before switching it on: limits per player and per day (today only `MAX_ACTIONS` 3000 and `MAX_BODY` 6 MB per fork), and a clean-up of old exported forks (an export is about 30–52 KB).

## 2. Engine changes up to 3 December (Thong's area)

`ENGINE_VERSION` stays `0.3.0-dev`; nothing was released. The changes marked "rule" are confirmed by the owner: only their code is listed here.

| Change | What and where | Risk |
|---|---|---|
| **Rule:** no X-back with 5 X tokens | `game.py legal_actions`: `skip_action` is offered only while `x_tokens < 5`. Cards or the Sponsors break is always playable, so no fallback is needed. Test `test_no_x_back_with_5_x_tokens`. | low |
| **Rule:** the species university comes back at every break | `breaks.py _replenish_board`: the blank species tile returns while a species is free (BGA: 21 times in the sample logs). Test `test_species_university.py`. | medium |
| Fixed discard pile order in a fork | `cards.py` `settled_discard` / `settle_discard` / `take_discard`, `state.discard_order`, `fork.py fix_discard`. Replays, live games and the sandbox shuffle as before (the RNG use is the same when `discard_order` is None). Test `test_fork_discard.py`. | medium |
| Recorder: a board per log line | New `recorder.py`; `mark(state, tag)` calls in `game.py`, `bonuses.py`, `effects.py`, `animals_action.py`, `animal_abilities.py`, `association.py`. Off unless `recording()` wraps `apply`. 1.2 ms per move without, 2.5 ms with. One order change: `_refill_display` holds the Wave card for a moment before `marks.discard`. | low |
| Statistics: every row of the results table | `gamestats.py` `EXTRA`, `map_count`, `spent(kind)`, `card_flow`. Counting only: no rule reads them. | low |
| Hardening | `GameState.from_dict` answers bad input with `ValueError`; `custom_map.normalize` refuses lists or objects where numbers belong. | low |
| Already on develop | The animal-enclosure link, S225 / `bga_break_tokens` (`d0fd88a`), the recursion fix (`fb08c95`): merged, nothing to review. | – |

## 2b. New since 3 December

| Change | What and where | Risk |
|---|---|---|
| **Rule:** X-back with a Multiplier, one X token at a time (like BGA) | `game.py _end_turn`: while a Multiplier lies on the card and the player has fewer than 5 X tokens, an X-back opens `choose_action_card` with `xback: True`; its moves are another `skip_action` of that card (uses one Multiplier, +1 X token) and `skip_extra` (Pass). The card goes to slot 1 after the last X-back or the Pass; an unused Multiplier stays. `skip_action` lost its `repeat` argument (it gave every X token in one move and could waste a Multiplier at 4 X tokens). `replay/actions.py` turns a logged Multiplier X-back into one `skip_action` per X token. Problem list of the 22 logs with a Multiplier unchanged (26 before and after). Test `test_xback_multiplier.py`. | medium |
| Commercial Harbor: no sale during a break | `game.py harbor_ready`: `turn_window` stayed set through a break, so both players were offered the sale during the break's income and discards. Now nobody sells while a break is resolved or waits to start (`break_window`, `final_window`) or after it (`post_break`), except the player whose turn triggered it, at that turn's Confirm (BGA keeps the Sell button there). Checked against all 35 sales of the three map-4a logs: every one in the seller's own turn, none in a break. Test `test_harbor_turn.py`. | medium |
| Live play: a player's break income can be taken back | `turns.py`: each player's break income gets a checkpoint of its own (`seat` = that player, `break: True`), made when their income is laid out and dropped when the break ends; `undo_last` / `restart_turn` / `irreversible` use the checkpoint's seat. A draw from the deck still ends the undo. `live/service.py preview` warns the checkpoint's player. Test `test_turns.py` (`test_a_players_break_income_can_be_taken_back_but_not_a_draw`). | medium |
| Live play undo audit (4 Dec) | `turns.irreversible`: the other seat's moves are never taken back, and a move that gives the other seat a decision (both players' scoring card discard, Pilfering) or opens an effect that names hidden cards (Adapt, Horse Whisperer: `SHOWING_EFFECTS`) ends the undo. `game.py _revealed_first` (live only): while a Hunter / Perception / Scuba Dive reveal is open, its player's only moves are that choice and taking the turn back (two Hunters of one animal could peek and take back). Tests `test_turns.py`. | medium |
| Data: "Duplicate Association" | `data/action_cards.json`: the Association variant 1 is named "Duplicate Association" (`scripts/import_data.py` keeps the name on a re-import). Name only. | low |
| Log lines (`live/bgalog.py`) | With a Multiplier, "places action card X at position 1" waits for the last repetition or the Pass (it came after the first run); an action that triggers the break now gets its slot-1 line. Commercial Harbor: "X sells Giant Panda cards for 3 money" (the other seat and spectators: "sells 1 card"). Test `test_bgalog.py`. | low |
| Options and replay view | `replay/options.py` passes an effect's `snap`, `x` and `area` to the page (the break income buttons). `replay/view.py`: the turn rows of `normal_turns` carry `start` (the metrics at the turn's start), so Points per turn leaves out a break's points. | low |

## 3. Fork server and API

| Change | What and where | Risk |
|---|---|---|
| Fork addressed by move and a seed counter | `POST /api/tables/{id}/fork` takes `move` ("145.2", `fork.move_addresses` / `step_of_move`) or `step`. `FIRST_SEED` 2 is the page's \#001, `MAX_SEED` 1,000,000 (before: random up to 2^63). An old link with a long seed gets the next number (`load.js`). | medium |
| History before the fork point | The fork response carries `history`, `fork.history` and `fork.stats_missing`; no longer `normal_turns`, `turn_start`, `break_markers`, `map_stats` or `result`. A results table comes at the end of a fork (`fork.end_stats`). | low |
| Lines of a move as steps | `fork.play` and the sandbox record the move; `add_sub_steps` adds `sub_steps` / `sub_label`. Lines are matched to boards by regular expressions on the log wording (`_LINE_TAGS`). **If a sentence of `bga_label` / `bgalog` changes, its boards silently fall back to one step.** `test_fork_substeps.py` catches the common cases. | medium |
| Export and fork of a fork | `fork_export.sub_patches` keeps the lines (`subs`); `from_record` turns them into steps; a line is refused as fork point. | low |
| API hardening and caching | `_json_object` / `_objects` answer 422 to JSON of the wrong shape; `BodyLimitMiddleware`; a gzip body must be complete. The code version hashes every .py / .json under `src` (about 6 MB read once at start: **look at the Cloud Run cold start**). Replay cache key and ETag: table + row digest. | medium |
| Names | `names.nice_name`: card names in fork and sandbox texts are no longer in capitals; the magnet button uses the effect's own name. | low |

## 4. Live play backend (shares the fork's engine code)

| Change | What and where | Risk |
|---|---|---|
| Race between two moves at once | `live/service.py`: a move is applied to a snapshot taken under the check, and on `StaleVersion` retried once on the fresh state. **Tested only against FakeKeeper**. | high |
| Each line with its board, for every viewer | `live/substeps.py`: the lines as each viewer reads them, with boards made by the same hiding as the move's view (`projection.project`), sent as patches. Limit 200 KB per viewer per move (measured about 0.4 KB typical, 1.8 KB max). | medium |
| Patches tell 1 and true apart | `jsonpatch.diff` sent no patch for 1 → true. Fixed. | low |
| Undo in live play | See section 2b (break income checkpoint, the undo audit, `preview` warns the checkpoint's player). | medium |

## 5. What to check

Only the engine and backend changes. Table 714192218 move 55 is a good fork point (map 1, Marine Worlds); 941298700 step 80 for the Commercial Harbor (map 4a); `scripts/dev_server.py` serves them locally.

### A. Deploy

1. The export bucket: set `FORK_GCS_BUCKET` on production (and the service account's write access), or keep the export off there. Agree on limits and a clean-up first (section 1).
2. Cold start on Cloud Run: `api/main.py _code_version` hashes every .py / .json under `src` at start (about 6 MB).
3. The repository grows by about 60 MB (`assets_src/`, `scripts/park_render/`); `.gcloudignore` already leaves both out of the Cloud Run upload.

### B. Engine

4. Discard pile order in a fork: with `discard_order` None (replays, live, sandbox) the RNG use must stay exactly as before.
5. Recorder and the new statistics: read-only for the rules? One order change in `_refill_display`.
6. X-back with a Multiplier (`_end_turn`, the `xback` prompt, `skip_action` without `repeat`): a live table or a stored state that still sends `skip_action` with `repeat` gets it refused.
7. `harbor_ready` during a break; the break income checkpoint in `turns.py` (made, kept by `undo_last`, dropped when the break ends); `irreversible` and `_revealed_first` (live only).

### C. Fork server and API

8. The seed scheme (`FIRST_SEED` 2, `MAX_SEED` 1,000,000) and the fork found by its move address (must number steps like the page).
9. The fork response: `history`, `stats_missing`, the fields no longer sent, `end_stats` at the end.
10. Per-line boards: a wording change in `bga_label` / `bgalog` loses boards silently.
11. Export and its replay with the line steps, a fork of an exported fork.
12. Input checks in `api/main.py` and the replay cache key / ETag.

### D. Live play backend

13. The race fix in `live/service.py` against the real Cloudflare keeper: two moves at the same moment, only one stored.
14. `live/substeps.py`: every in-between board goes through `projection.project` for its viewer; the 200 KB limit.
15. Undo across a break income against the real keeper: Undo / Restart of the income, no take-back after a deck draw, the end of the break drops the checkpoint.

## 6. What was tested (5 December, on a fresh clone of `develop` with the PR's files applied)

| Check | Result |
|---|---|
| Full Python test suite | 1,164 passed, 1 failed, 268 skipped (13 min). The failure is 941429583, which needs `data_manual/sample_maps.json` (made from BigQuery, not in the repository); it failed the same way on 3 December. The `argon2` tests ran this time. |
| BGA problem list (differential test) | 41 games, run on `develop` `d0fd88a` and on the PR: 51 problems in 6 games on both, the same list, none new and none gone. (51 rather than the 140 of 3 December: this setup has no `data_manual/sample_maps.json`, so the maps are inferred from the logs and more turns are skipped; the comparison before / after is what counts.) |
| Fork API playout (3 Dec) | 6 forks on 4 tables, random legal moves through `/api/fork/apply`: 1,840 moves, 2 games played to their end, no move refused, no server error. Not repeated on 5 Dec. |
| Export (3 Dec) | 150 moves exported, its replay 346 steps incl. 119 line steps; a fork of the export works; a line refused as fork point (422). |
| Code review | Every server-side diff against develop was read on 3 Dec. Of the changes since (section 2b), the diffs of `turns.py`, `live/service.py` and `harbor_ready` were read on 5 Dec; the X-back with a Multiplier, the log lines and the options from their change notes and tests. Nothing found besides the points in this report. |

## 7. Not tested

- Live play against the real Cloudflare Worker and Durable Object (only the in-memory twin): the race fix and the break income undo.
- Two suite tests cannot run in this test setup (the `argon2` package for accounts; `data_manual/sample_maps.json` for 941429583): run them where those are available.

Made from the local copy `C:\Users\ascri\Desktop\ark-nova-replay-analysis-main` as of 5 December 2026; baseline GitHub `develop` `d0fd88a`; last merged PR \#15 (`df47a24`, 21 November 2026).
