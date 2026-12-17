# Cloud services: what runs where, and what it costs (2026-12-17)

This report lists every cloud service the site uses beyond the original replay stack (Cloud Run + the BigQuery index + the GCS logs). For each one it gives what it is for and its state in production and develop. It then estimates the monthly usage against the free allowances, and the bill past them, for three levels of traffic.

**Sources.** The per-unit figures were measured on 2026-12-16 and come from `docs/cost_and_capacity.md` (sections 2–4, after the speed-ups of section 11). The prices were read on the providers' pages the same day (that file, section 6). The tournament figures were counted on the develop code today.

**Not read.** Nothing here comes from the GCP billing reports or the Cloudflare dashboard: no permission was given to read them. Section 6 lists what such a read would confirm.

## 1. In short

- **Fixed cost today: $5 a month** (Workers Paid). Everything else is inside the free allowances at current traffic.
- **Live games are the main variable cost** once they open on production: about **$0.011 per game** past the free tier, mostly Cloud Run CPU. Replays and forks cost a fraction of a cent each.
- **First limits to be reached:**
  - Durable Object requests: about 550 live games a month;
  - Cloud Run egress: about 500 games;
  - Cloud Run CPU: about 800 games.

  These allowances are shared with everything else on the account, so in practice the limits come sooner. Past them, the bill grows slowly: a busy month (2,400 games, 50,000 replay views) comes to about **$22**.
- **Fixed today in the tournament work** (tests pass, not yet deployed):
  - the tournament page made about 1,300 store calls per view, now 9;
  - the match page asked Cloud Run every 5 s, now it gets a push and asks once a minute;
  - the hourly reminder tick woke Cloud Run even with no tournament running, now it does not;
  - the series chat's push topic was dropped by the Worker.
- **Artifact Registry:** a cleanup rule keeps the 3 newest images per service (about 4–5 GB stored, ~$0.45 a month; section 6).
- **Not checked:**
  - the BigQuery backup table of 2026-12-16 doubles the raw table's storage until it is dropped.

## 2. The services

### Cloudflare (one account, Workers Paid plan)

| Service | What it does | Production | Develop |
|---|---|---|---|
| **Pages** | The site (`web/`), card images, the custom domain `engine.emufriends.pet` | `ark-nova.pages.dev`: replay, fork, import, stats only (`ONLY_REPLAY`) | `develop.ark-nova.pages.dev`: every page |
| **Pages Function** `/api/*` | Forwards the API to Cloud Run; caches finished replays at the edge for 1 h | on | on |
| **Worker** `ark-nova-live` / `-dev` | Keeper of the live tables, lobbies, chat, presence, the store routes of D1, casting sockets, email | deployed | deployed |
| **Durable Object `Table`** | One per live game: moves, views, sockets, clocks, casters | deployed; no games (live is off) | in use |
| **Durable Object `Counter`** | The `E{n}` game ids | deployed | in use |
| **Durable Object `Lobbies`** | Lobbies, invitations, notices, and the push hub of every page (WebSocket) | deployed; idle (lobbies off) | in use |
| **Durable Object `Chat`** | One per room: table, lobby, and now tournament series (`TS7`, kept 30 days) | deployed | in use |
| **Durable Object `Presence`** | Who is on the site (a heartbeat a minute per active tab), the replay view counts | **in use** (stats page) | in use |
| **D1** `ark-nova-accounts` / `-dev` | Accounts, sessions, mini games, ratings, custom maps, account tables, roles, **tournament documents** (migration 0007), casting, email identities | migrations 0001–0009 applied; read only by the parts that are on | in use |
| **Cron triggers** | 00:00 and 00:10 UTC (mini game rollover); develop also hourly (tournament reminders) | daily only | daily + hourly |
| **Email Service** (beta) | Sign-up confirmation, recovery, from `no-reply@emufriends.pet` | bound; accounts off | in use |
| **Turnstile** | Captcha on sign-up | not set up | not set up |
| **DNS** for `emufriends.pet` | Needed by Email Service and the custom domain | free | — |

### Google Cloud (project `freestyle-190711`, one billing account)

| Service | What it does | Production | Develop |
|---|---|---|---|
| **Cloud Run** | The API: replays, forks, the engine for live moves, accounts, tournaments | `ark-nova-replay-analysis` (2 vCPU, 1 GiB, max 1 instance, min 0) | `ark-nova-replay-analysis-dev` (1 vCPU, 512 MiB, max 1 instance) |
| **Cloud Build + Artifact Registry** | Builds and keeps the image of every `--source` deploy | every deploy | every deploy (more often) |
| **BigQuery: the index** (read) | `all_games_stat` (now over the partitioned raw table), the log mapping, the index copy `table_index` | read | read (shared) |
| **BigQuery: scheduled refresh of the index copy** | `scripts/setup_table_index.py`, about 640 MB per run, every 12 h | runs | — |
| **BigQuery: `bga_player_elo`** | BGA names and Elo for sign-ups (built once, by hand) | stored | read |
| **BigQuery: live registry** | `ark_nova_engine` / `_dev`: one row per status change of a live table | idle | in use |
| **BigQuery: `base_projects_appendix`** | The base projects of logs that the extension uploads | in use | — (cannot write) |
| **BigQuery: tournament seeds** (new, T6) | One query over the games view when an admin presses Compute seeds | code only, never run | code only, never run |
| **BigQuery: backup** `all_games_stat_raw_backup_20261216` | Safety copy made when the raw table was partitioned | stored; drop after 2026-12-23 | — |
| **Cloud Storage: `temp-common-storage`** | The raw BGA logs (read), uploads `all_games_logs/` (write), the live archive `live/`, the replay store `replay_cache/` | in use | read only |
| **Cloud Storage: `ark-nova-dev-live`** | Develop's live archive (and replay store) | — | in use |
| **Google OAuth client** | "Sign in with Google" | not used (accounts off) | in use |
| **Cloud Logging** | Request and app logs of both services | automatic | automatic |

The Google free allowances are per billing account: production, develop and the scheduled BigQuery jobs share them.

## 3. What one unit of use costs

These are production figures (2 vCPU). Columns:

- **Free per month**: how many fit in the free allowance, if nothing else used it.
- **Limit**: the allowance that runs out first.
- **$ past free**: the cost of one unit once the allowance is used up.

| Unit | Main usage | Free per month | Limit | $ past free |
|---|---|---|---|---|
| Replay, first build by the current code | ~16 vCPU-s, ~130 KB egress, 10 MB BigQuery | ~11,000 | Cloud Run CPU | $0.0004 |
| Replay, stored or cached | ~0.2 vCPU-s, ~120 KB egress (none when served from the edge) | ~8,500 | egress | $0.00002 |
| Fork session (open + 50 moves) | ~10 vCPU-s, ~0.3 MB egress | ~3,500 | egress | $0.0003 |
| Live game (~560 moves) | ~224 vCPU-s (range 54–344), ~1,140 Cloud Run requests, ~2 MB egress, ~2,900 Worker requests, ~1,800 DO requests, ~5,100 DO rows written, 1 GCS write | ~550 | DO requests | **$0.011** |
| Tournament page view (after today's fix) | 1 Cloud Run request, ~9 D1 calls | very many | — | ~$0.00001 |
| Match page open, per hour (after today's fix) | ~60 safety requests (~12 vCPU-s) + pushes | ~15,000 tab-hours | Cloud Run CPU | $0.0003 |
| Series chat message | 1 Cloud Run request, 2 DO requests | very many | — | ~0 |
| Hourly reminder tick | 1 Worker request + 1 D1 read; wakes Cloud Run only while a series is open (~20 vCPU-s if it was asleep) | 720 a month at most | — | ≤ $0.35 a month |
| Compute seeds (BGA sources) | one query over the games view, estimated 0.3–0.7 GB, **not measured** | ~1,500 | BigQuery | ~$0.004 |
| Sign-up / recovery email | 1 email | 3,000 | Email Service | $0.00035 |

## 4. Monthly estimates

The three scenarios:

- **A. Today:** production with only replay and fork open. 3,000 replay views (1,000 of them first builds) and 300 fork sessions.
- **B. Launch:** accounts, live games and tournaments open on production. 10,000 views (3,000 builds), 1,000 forks, 400 live games including a 32-player tournament of about 100 games, 200 match-page hours, 2,000 tournament page views, 500 sign-ups.
- **C. Busy:** 50,000 views (10,000 builds), 5,000 forks, 2,400 live games including 4 tournaments, 1,000 match-page hours, 2,000 sign-ups.

Develop's own use is small next to these and is left out. It shares the same Google allowances.

**Percentage of the monthly free allowance:**

| Allowance | A | B | C |
|---|---|---|---|
| Cloud Run CPU (180,000 vCPU-s) | 11 % | **92 %** | 435 % |
| Cloud Run memory (360,000 GiB-s) | 3 % | 23 % | 109 % |
| Cloud Run requests (2 M) | 2 % | 28 % | 160 % |
| Egress to the internet (1 GiB) | 47 % | 240 % | 1,250 % |
| BigQuery queries (1 TiB) | 5 % | 7 % | 14 % |
| Workers requests (10 M) | 1 % | 14 % | 80 % |
| DO requests (1 M) | 10 % | ~100 % | 530 % |
| DO rows written (50 M) | 0 % | 4 % | 24 % |
| D1 rows read / written | ~0 % | <1 % | <2 % |
| Email Service (3,000) | 0 % | 17 % | 67 % |
| GCS storage (5 GB, Always Free, not verified) | grows with the replay store, see section 5 | | |

**Dollars:**

| Bill | A | B | C |
|---|---|---|---|
| Workers Paid (flat) | $5.00 | $5.00 | $5.00 |
| Cloud Run CPU + memory + requests | $0 | $0 | $15.00 |
| Egress | $0 | $0.17 | $1.40 |
| Durable Objects | $0 | ~$0.02 | $0.65 |
| BigQuery, GCS, D1, email | $0 | $0 | ~$0.10 |
| **Total per month** | **$5** | **~$5.20** | **~$22** |

- **The range of C.** The live-game CPU depends on how many requests overlap (54–344 vCPU-s per game), so C lies between about $8 and $30.
- **Capacity.** One instance (`--max-instances 1`) carries about 70 live games at the same moment. 2,400 games a month is about 3 at once on average, so C is well within it. A tournament night with 30 tables at once is also fine.
- **Not included:** Artifact Registry and the BigQuery storage (section 5).

## 5. What the tournament work adds, and today's fixes

**New:**

- **D1 `tournament_docs`.** One row per tournament, stage, series, game, entrant and audit entry. A 64-player double elimination is about 1,000 rows of a few KB: no storage concern.
- **The hourly cron** (develop only so far) and the signed `POST /internal/tournaments/tick`.
- **Series chat rooms** in the `Chat` Durable Object. They are kept 30 days, then deleted by the object's alarm.
- **The seed query** over the BigQuery games view.
- **The push topics** `match:` and `series:` on the existing `Lobbies` hub. No new object.

**Fixed today:**

| Problem | Before | After |
|---|---|---|
| The tournament page read every document and name one by one | a 16-player round robin page made **1,296 store calls** (each a Cloud Run → Worker → D1 round trip: about 13–40 s and 1,300 Worker requests per view) | 9 calls (`_ReadMemo`; a test keeps it so) |
| The match page asked Cloud Run every 5 s while open | ~720 requests and ≥144 vCPU-s per tab-hour; on a tournament night it keeps the instance busy all the time (~7,200 vCPU-s an hour) | a push on every change, one safety request a minute: ~12 vCPU-s per tab-hour |
| The hourly tick woke Cloud Run every hour | ~720 wake-ups a month on production once added, about 14,000 vCPU-s (8 % of the free month) | Cloud Run is called only while a series is open |
| The Worker's push hub accepted only `E` / `L` ids | the series chat never got its push and showed messages up to 30 s late | `TS` / `TM` ids accepted |

**Still open:**

- **The 1,000-row limit.** A tournament list returns at most 1,000 documents (the D1 route's limit), and the series list of a tournament defaults to 500. Very large tournaments (over about 250 players in groups) would need paging.
- **The hourly cron on production** is not added yet. It goes in `wrangler.jsonc` together with the production release of tournaments.

## 6. To check, in order of likely cost (each needs a read of the GCP project or the Cloudflare dashboard)

1. **Artifact Registry** (checked 2026-12-17). The repository `cloud-run-source-deploy` (us-central1) holds the images of every Cloud Run service and job of the project: the two of this site and the others (logs processing, player list, SETI, ...). It has a cleanup policy: `keep-3-latest` (the 3 newest versions of each image) + `delete-the-rest`, active (not a dry run). On 2026-12-17: 21 images, 4.2 GB, because the cleanup runs about once a day and develop had 6 images from that day. Steady state: at most 3 per service, about 4–5 GB, roughly $0.40–0.45 a month past the 0.5 GB free. The owner chose to keep 3 (a rollback to the last two revisions still works).
2. **BigQuery storage.** The backup table of 2026-12-16 doubles the raw table's storage (10 GiB free, then about $0.023 per GB-month active, half that after 90 days). It can be dropped after 2026-12-23.
3. **`replay_cache/` in GCS.** It grows by about 160 KB per table and code version: a replay plus its states. Every replay-code version leaves a full set behind. **Fix:** a lifecycle rule (delete after about 30 days). The bucket is shared, so it needs your go-ahead.
4. **The real traffic.** The Cloud Run billing report and `INFORMATION_SCHEMA.JOBS` for BigQuery would replace the assumed traffic of section 4. The Cloudflare dashboard shows the Worker, DO and D1 counts directly.
5. **The production cron calls Cloud Run twice a day** for the mini game rollover, although mini games are off there. That is about 60 wake-ups a month, roughly 1,200 vCPU-s (under 1 % of the free month). It could skip the call the way the tick now does.
6. **Email Service is beta.** Its price ($0.35 per 1,000 past 3,000) may change when it leaves beta.
7. **Cloud Build and Cloud Logging.** Both are very likely inside their free tiers (build-minutes; 50 GiB of logs). Not checked.
