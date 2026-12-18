# Tournaments played on BGA, and the archive of the past ones

Owner's requests (2026-12-18):

- Import the past results of Emu Cup, Ostrich Owlympics and Snark Nova from the organizers' Google Sheets as finished tournaments here. Each player is linked by their
  BGA id. Emu Cup and Snark Nova run by seasons; Ostrich Owlympics runs by months, with a yearly summary.
- Let a series be played on BGA, with the results posted here by either of its players or by an admin.

## 1. Playing on BGA (`tournaments/bgaplay.py`)

- **Venue.** `venue: "bga"` is a setting like the others (tournament, stage, round, series or game; a later one overrides an earlier one). A game of a BGA series has no
  Ready button: its players play it on BGA and report it here. Proposing and confirming a time, the map procedure, the series chat and the casters work as for a game
  played here.
- **Reporting.** `POST /api/matches/{id}/bga_report` takes `{table, winner, scores?, reason?}`. The table can be its link or its number. The winner is a, b or draw, and
  can be left out when BGA's record knows it. Who may report: one of the two players, or an admin.
  - **Checked against BGA.** The table index (the one the replays read, `lookup_from_index`) may know the table, both players were at it and it says who won (the one
    player whose Elo went up). Then the result counts at once, marked "checked against BGA".
  - **Refused.** A table not played by one of the two players (only accounts with a BGA id can be checked) is refused, and so is a winner that BGA's record contradicts.
  - **Waiting for the other player.** Otherwise the report waits. `POST /api/matches/{id}/bga_answer {accept}`: the other player confirms it (it counts) or disputes it
    (the admins settle it), and the reporter can take it back. A report nobody answered counts after 48 hours (the hourly `tick`).
  - **Admins.** An admin's report counts at once. An admin may also report again on a game that already has a result, with a reason: a correction.
  - **One table, one game.** A table counts for one game of a tournament only.
- **The result** has `venue: "bga"`, `game_id` = the BGA table, `bga_url`, `replay_url` (our replay of that table), the points when given, the maps when the index knows
  them, and `reported` (by whom, checked against BGA or confirmed or not answered in time). The series, the standings, the brackets and the stages made from them go on as
  with a game played here (`_recompute_series`).
- **Ratings.** A game on BGA changes no rating here; BGA rates it.
- **Pages.** The match page has a "Played on BGA" box: the report form, the report waiting for an answer with Confirm / Dispute / Take it back, and the result with the
  BGA table and the replay. "Your series" says "Play game N on BGA, then report the table" or "Confirm X's report".

## 2. The archive (`tournaments/archive.py`, `scripts/tournament_sheets.py`, `scripts/import_tournament_archive.py`)

- **Source.** The sheets are public: the import downloads them as xlsx (`--download`) and parses every tab of games:
  - Emu Cup S1 (league + final stage), S2 (initial groups, elimination gauntlet, advanced groups, the two final brackets Perception / Scavenging), S3 and S4 (groups and
    the two brackets).
  - Ostrich Owlympics: one tab per month, 2024-09 to 2026-11. Some months of 2026 open with a Swiss or a league stage before the playoffs.
  - Snark Nova S1-S7: Bo1 knockouts.
  - The Overview, Participants, form-response and template tabs are only read for the players' links.
- **Players.**
  - A player is their BGA id, taken from the hyperlinks of the sheets (`player?id=`). A name with no link is matched to a known one when it is a near typo (one or two
    letters, or a unique prefix, e.g. "Maro07" = Maro97); the import lists every such match.
  - JSZW, Guerilla Gorilla and Boostlord have no link anywhere: they are kept by name (`name:<name>`).
  - An account made later with the same BGA id gets the history, because the account id is the BGA id. The names of the players without an account come from the
    tournament's `players`.
- **Results.** A series header ("A vs. B: 2-0") is the official result. When the games under it disagree (a walkover, a default loss, a game missing from the sheet), the
  header wins as an admin result (`override`, with the sheet's note as the reason). A tied game takes the winner the header needs (BGA breaks ties), marked `tiebreak`.
  About 10 series in all the sheets still disagree with their games after that; the import prints them.
- **Shape of an edition.** Each edition becomes one finished tournament: `archived {source, key, imported_at, aliases, final_stage}`, `circuit {name, edition, season |
  year + month}`, `settings {venue: bga}`, an entrant per player. Its stages:
  - groups: a drawn round robin, whose standings are computed like any other;
  - a league or Swiss: a league;
  - the tiebreak and determination rounds of a group stage: a manual stage of their own;
  - a knockout: a single elimination, drawn as a bracket;
  - a double elimination ("W - R1"), and Emu S2's gauntlet: a manual stage.

  The format of each round is the most games a series of it needed (Bo2 and the leagues score per game). The standings use our tiebreakers, which can order a tied group
  differently from the sheet's.
- **Writing it.** The documents are written in one go. `reserve` (a block of ids) and `put_new_many` (200 at a time) are on all three stores; the Worker has the ops
  `tdoc.reserve` / `tdoc.put_new_many`, and `tdoc.list` now returns up to 5,000 rows. Totals: 37 editions, about 7,400 documents, about 5,100 BGA games. An edition
  already imported (same key) is skipped.
- **Circuits.** `GET /api/tournaments/circuits` and `GET /api/tournaments/circuits/{name}[?year=]` give every edition with its winner and runner-up and, for a year of
  Ostrich Owlympics, the summary: per player how far they went each month, their best, their titles, series and games won and lost. A player's finish is Winner, Final,
  or the round they reached in the deciding stage (Emu Cup: the upper bracket, which ends in the Grand Emu Final), else the stage they went out in.
  - The tournament list shows the archived tournaments under their circuit, not in "Finished".
  - `/tournament?circuit=Emu%20Cup` and `/tournament?circuit=Ostrich%20Owlympics&year=2025` are the circuit pages (`web/js/circuits.js`).
  - An archived tournament's page says where the results come from; stages with more than 60 series fold their rounds.
- **Running it.**
  - Dev server: `python scripts/import_tournament_archive.py --sheets build/tsheets --download --sqlite build/accounts_dev.sqlite`.
  - D1 (dev or production): the same with `--d1` and `LIVE_KEEPER_URL` / `INTERNAL_SECRET` of that Worker in the environment.
  - `--dry-run` writes nothing.
