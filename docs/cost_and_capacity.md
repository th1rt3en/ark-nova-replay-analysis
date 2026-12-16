# Cost and capacity of the services (measured 2026-12-16)

What one replay view, one fork and one live game cost on each billed item (SKU), as a share of the free monthly allowance and in dollars past it, and how much one Cloud Run instance can carry. Prices were read from the providers' pages on 2026-12-16 (section 6). Server times were measured locally on the develop code (commit d541ded) and scaled to Cloud Run (section 1). Re-run the measurements with the scripts in `scripts/cost/` (section 7).

## 1. How it was measured, and what is assumed

- **The local copy.** The site ran on `log_examples/` with no BigQuery or Cloud Storage (`scripts/cost/meter_server.py`). Every request recorded its wall time, process CPU and response bytes after gzip, and every call to the game store (keeper) was counted. A headless Chromium opened 6 random replays and stepped through them (`replay_browse.py`). Forks were played over the API (`fork_api.py`). Live games were played with two seats over HTTP (`live_http.py`) and in-process (`live_end.py`, `append_size.py`, `move_bench.py`).
- **The machine.** AMD Ryzen 5 5600X. Cloud Run's vCPU is slower per thread. **Assumed factor ×2** (range ×1.5–2.5). This agrees with the changelog's 15–30 s on Cloud Run for the engine build, against the 12 s measured here. Not calibrated on Cloud Run yet: that needs a permitted look at the dev service's request latencies (section 8).
- **What Cloud Run bills.** Billing is request-based (`cpu-throttling`). The instance has **2 vCPU and 1 GiB** and is billed for both **for the whole time at least one request is in flight**, rounded up to 100 ms. It is not billed for the CPU actually used. A lone 20 ms request is billed as 100 ms × 2 vCPU. Requests that overlap share the billed time. An idle instance with `min-instances 0` costs nothing.
- **The GIL.** One uvicorn process means Python uses about **one core**, while 2 vCPU are paid for.
- **Shared free allowances.** The Google free tiers are per billing account, shared by prod, dev and everything else in `freestyle-190711`, including the scheduled BigQuery jobs. The Cloudflare allowances are per account (Workers Paid, $5 a month, already paid).

## 2. Replay (Observation Tower)

**What one view does:**
- **Requests to Cloud Run (5).** Each goes through the Pages Function, which counts as 1 Workers request:
  - `GET /api/auth/me`;
  - `GET /replay` with `X-Quick: 1`: the draft, 0.2–0.6 s, 14–17 KB gzipped;
  - the full `GET /replay`: **~12.4 s CPU locally**, 95–115 KB gzipped;
  - `GET /api/presence/config` ×2.
- **Requests straight to the Worker:** `POST /presence/view` once, and a heartbeat every minute while the tab is active. Each is 1 Workers request + 1 Durable Object (DO) request.
- **Stepping through the moves makes no API call.** Only static icons load, and those are free on Pages. About 330 static requests and 3.5 MB per first page load, also free.
- **BigQuery, on a lookup this instance has not cached:**
  - a table in the index copy: one query, billed the 10 MB minimum;
  - a table not in the copy yet (a game that just ended): copy 10 MB + raw-table check ~60 MB + the view ~625 MB + `MAX(table_id)` 10 MB (kept 10 min) = about 700 MB.
- **Cloud Storage:** 1 class B read of the log (free inside us-central1).
- **Caches.** The built replay is kept in memory (`CACHE_MB` 256, about 40 replays at 5–7 MB of JSON each) and in `/tmp`. Everything is lost when the instance scales to zero, so the next view of that table is cold again. A browser that has the replay gets a 304.

**One cold view** (the instance has not built this table; Cloud Run billed ≈ 25.6 s):

| SKU | per view | % of the free month | free views per month | $ per view past free |
|---|---|---|---|---|
| Cloud Run vCPU-s | 51.2 | 0.028 % | **3,516** | $0.00123 |
| Cloud Run GiB-s | 25.6 | 0.007 % | 14,062 | $0.000064 |
| Cloud Run requests | 5 | 0.0003 % | 400,000 | $0.000002 |
| Internet egress (Cloud Run → Cloudflare) | ~135 KB | 0.013 % | 7,954 | $0.000015 |
| BigQuery, indexed table | 10 MB | 0.001 % | 104,858 | $0.00006 |
| BigQuery, table not in the copy yet | ~715 MB | 0.068 % | 1,467 | **$0.0043** |
| Cloud Storage class B | 1 | 0.002 % (free tier unverified) | 50,000 | $0.0000004 |
| Workers requests (Pages Function + presence) | ~11 | 0.0001 % | 909,091 | $0.000003 |
| Durable Object requests (view + ~5 heartbeats) | ~6 | 0.0006 % | 166,667 | $0.0000009 |
| **Total** | | | | **$0.0014** (indexed) / **$0.0056** (just-ended table) |

That is **$1.38 per 1,000 cold views** ($5.58 when the tables have just ended).

**A warm view** (built already on this instance): about 22 ms on the server, billed 0.1 s. That is $0.00003 a view, about $0.03 per 1,000, almost all of it egress.

The free month runs out first on Cloud Run vCPU-seconds: about 3,500 cold views a month if nothing else used them.

## 3. Fork

**What a fork does:**
- `POST /api/tables/{id}/fork`: the replay is built again with the engine states. That is **~8.8 s locally (≈17.6 s billed)** the first time for a table on an instance. It does not reuse the replay's own build. Later forks of the same table take 80–120 ms. The response is 60–70 KB gzipped.
- **Every move:** `POST /api/fork/apply`, 16–27 ms locally (≈40 ms on Cloud Run, billed 100 ms). The browser sends the whole state, 21–26 KB, and incoming traffic is free. The response is about 4.4 KB gzipped. The server keeps nothing.

| | Cloud Run vCPU-s | % free | free per month | $ past free |
|---|---|---|---|---|
| Fork open, build not cached | 35.2 | 0.020 % | 5,114 | **$0.0009** |
| Fork open, build cached | 0.4 | 0.0002 % | 450,000 | $0.00002 |
| Fork move | 0.2 | 0.0001 % | 900,000 | **$0.000006** |

The other SKUs are negligible: 1 Cloud Run request and 1 Workers request per call, and 65 KB / 4.4 KB of egress. **A fork session of an open plus 50 moves costs about $0.0012**, or $1.20 per 1,000 sessions. A fork opened right after the replay on the same instance needs no new BigQuery or Storage read.

## 4. Live game

A real game has about **560 moves**. The 6 sample BGA games have 494–559 steps, and a live game adds the turn confirms.

**What one move does:**
- **Cloud Run requests (2):** `POST /preview` (about 5 ms locally, 72 B out) and `POST /actions` (15–34 ms locally, 2 KB out). Each passes through the Pages Function.
- **Calls from Cloud Run to the keeper Worker (3):** `append`, `update_config` (the clock) and `view`. Each is 1 Workers request + 1 Table DO request.
- **`append` sends about 30 KB of uncompressed JSON** (the step and three views; 66 KB at most). That is about **17 MB of egress per game**, and only 1.7 MB if it were gzipped.
- **DO SQLite rows written: about 9** (actions, steps, 3 views, requests, the game row twice).
- **Pushes:** the DO pushes the move to the sockets, and outgoing messages are free. The pages' `ping` is answered by the auto-response without waking the object. The object hibernates between moves, so it bills no duration.
- **Per game:**
  - create, join and page loads: a few requests;
  - wrap-up at the end: about 1 s locally;
  - a GCS write of the record: 1 class A, about 112 KB gzipped;
  - BigQuery registry streaming rows: 3, cost negligible;
  - D1 rating rows (rated games only): a few.

**One game.** The conservative case: each request is billed alone (100 ms rounding), and each keeper call takes about 40 ms from us-central1 (urllib opens a new TLS connection every time). That gives ≈0.3 s billed per move, ≈172 s per game.

| SKU | per game | % of the free month | free games per month | $ per game past free |
|---|---|---|---|---|
| Cloud Run vCPU-s | 344 | 0.19 % | 523 | **$0.0083** |
| Cloud Run GiB-s | 172 | 0.048 % | 2,093 | $0.0004 |
| Cloud Run requests | 1,135 | 0.057 % | 1,762 | $0.0005 |
| Internet egress | 18.5 MB | **1.7 %** | **58** | $0.0021 |
| Cloud Storage class A (the record) | 1 | 0.02 % | 5,000 | $0.000005 |
| Workers requests | ~2,935 | 0.029 % | 3,407 | $0.0009 |
| Durable Object requests | ~1,800 | 0.18 % | 556 | $0.0003 |
| DO rows written | ~5,070 | 0.010 % | 9,862 | **$0.0051** |
| **Total** | | | | **$0.017** (≈ $17 per 1,000 games) |

**Best case** (busy server whose requests overlap, fast keeper): 54 vCPU-s, about **$0.010 per game**. Real use falls between the two.

The free month runs out first on **egress**: about 58 games' worth of keeper bodies. Gzipping them (section 9) moves that limit to about 500 games, where Cloud Run vCPU takes over. On Cloudflare, the DO requests (about 550 games a month within the allowance) and the row writes (about 9,900) run out next. Both stay cheap past the allowance.

## 5. How much one Cloud Run instance carries

**One effective core.** Plan for about 60 % load so that moves stay quick (≈2,160 core-seconds an hour). Cloud Run time per unit:

| Work | Core time on Cloud Run | One instance at ~60 % load |
|---|---|---|
| Live game in play: 560 moves in ~50 min ≈ 0.19 moves/s × ~45 ms | ~8.5 ms per second of play (31 s per game-hour) | **~70 games at once** (~110 at full load, with lag) |
| Fork being played: ~1 move / 4 s × 40 ms | ~10 ms per second (36 s per hour) | **~60 forkers at once** |
| Fork open, build not cached | ~17.6 s | ~120 an hour if nothing else runs |
| Cold replay build | ~25 s | **~85 an hour** (≈1.4 a minute) |
| Replay already built / 304 | ~22 ms | thousands a minute |
| Replay viewers stepping through moves | 0 (no API calls) | no limit |

- **Mixing them.** Add the core-seconds per hour: for example, 40 live games (1,240 s) + 30 cold replays (750 s) fills the budget. While a cold replay builds (25 s on the one core), live moves on the same instance slow down by about 2×, not to a stop. The interpreter switches threads every 5 ms.
- **The game end** (final scoring) is the slowest live move: 0.2–0.4 s locally after the 2026-12-16 speed-up.
- **Memory is not the limit.** A replay build peaks at about 60 MB of Python heap, and a live game's cache is small. But see the `/tmp` warning in section 8.
- **Concurrent requests.** The limit of 80 in flight per instance does not bind at these numbers.
- **`--max-instances 1`.** It caps all of this: above the limits the requests queue and slow down. They are not refused.
- **This supersedes the earlier estimate** (2026-12-16, "25–30 games, 50–60 after the speed-up"). That one assumed a move every 2 s per game. A real game makes about one move every 5 s.

## 6. Prices used (read 2026-12-16)

| Product | Free allowance per month | Price past it |
|---|---|---|
| **Cloud Run, us-central1, request-based** | 180,000 vCPU-s, 360,000 GiB-s, 2 M requests; idle instances free with min 0 | $0.000024 / vCPU-s, $0.0000025 / GiB-s, $0.40 / M requests; billed time rounded up to 100 ms |
| **Egress, Premium Tier, to North America** | 1 GiB | $0.12 / GiB (1 GiB–1 TiB) |
| **BigQuery on demand** | 1 TiB of queries, 10 GiB of storage | $6.25 / TiB; at least 10 MB per query and per table; streaming (Storage Write REST) $0.01 / 200 MiB, 1 KB per row at least; storage $0.023 / GiB-month (active) |
| **Cloud Storage, us-central1 Standard** | 5 GB-month, 5,000 class A, 50,000 class B, 100 GB egress (Always Free, **not verified**: the page section did not load) | $0.02 / GB-month, class A $0.005 / 1,000, class B $0.0004 / 1,000; reads from Cloud Run in the same region free |
| **Workers Paid ($5 / month)** | 10 M requests, 30 M CPU ms | $0.30 / M requests, $0.02 / M CPU ms; static assets and egress free; Pages Functions billed as Workers |
| **Durable Objects** | 1 M requests, 400,000 GB-s; SQLite: 25 bn rows read, 50 M rows written, 5 GB-month | $0.15 / M requests, $12.50 / M GB-s, $0.001 / M rows read, $1.00 / M rows written, $0.20 / GB-month; incoming WebSocket messages count 20:1, outgoing free, hibernating objects bill no duration |
| **D1** | 25 bn rows read, 50 M rows written, 5 GB | $0.001 / M read, $1.00 / M written, $0.75 / GB-month |
| **Email Service (beta)** | 3,000 emails | $0.35 / 1,000 |
| **Turnstile** | free, unlimited | n/a |

Sources:
- https://cloud.google.com/run/pricing
- https://cloud.google.com/vpc/network-pricing
- https://cloud.google.com/bigquery/pricing
- https://cloud.google.com/storage/pricing
- https://developers.cloudflare.com/workers/platform/pricing/
- https://developers.cloudflare.com/d1/platform/pricing/
- https://developers.cloudflare.com/pages/functions/pricing/
- https://developers.cloudflare.com/email-service/platform/pricing/
- https://developers.cloudflare.com/turnstile/plans/

## 7. The other services, and fixed monthly costs

| Service | Cost driver | Estimate |
|---|---|---|
| Cloudflare Pages (all of `web/`, card images) | static requests | free, unlimited |
| Workers Paid subscription | flat | $5 / month |
| BigQuery index copy refresh (scheduled every 12 h) | ~640 MB per run | ~38 GB / month = **3.7 % of the 1 TiB free** |
| Presence DO | heartbeats (1 per active tab per minute), a sample every 5 min | 1 tab all month ≈ 43,000 requests (4 % of the DO allowance) |
| Lobbies / chat / cast DOs | per action and socket connect | small at current use |
| D1 (accounts, sessions, mini games, ratings, maps) | rows | far under the allowance |
| Email Service | signup / recovery emails | 3,000 a month included |
| Mini game cron (2 a day) | 2 Workers + 2 Cloud Run requests | negligible |
| Live archive in GCS | ~112 KB per finished game | 10,000 games ≈ 1.1 GB ≈ $0.02 / month |
| Cloud Run when idle | min-instances 0 | $0 |
| Cloud Run cold start | ~0.6 s import locally (≈1–2 s billed) per start | negligible |
| Artifact Registry (each deploy's image) and Cloud Build | storage of old images / build minutes | **not checked**: old images pile up with every deploy (0.5 GB free, then about $0.10 / GB-month); worth a look |
| Logs in `gs://…/all_games_logs`, BigQuery tables | storage | **not checked** (needs a read of the project) |

**Re-measure with:**
- `python scripts/cost/meter_server.py 8821 <repo>`, the local metered site; it never reaches GCP; `GET /__meter` returns and resets the keeper call counts.
- Then `replay_browse.py log_examples 6`, `fork_api.py <tables>`, `live_http.py 500 3`, `live_end.py`, `append_size.py` and `move_bench.py`.

## 8. Not verified (needs a permitted read of the GCP project)

1. **The Cloud Run CPU factor (×2).** Time one cold replay on dev, or read the request latencies of `/replay` in the dev or prod logs.
2. **The real monthly usage.** Billing reports, and `INFORMATION_SCHEMA.JOBS` for BigQuery, which CLAUDE.md suggests.
3. **Prod's `CACHE_DIR` / `CACHE_DISK_MB`.** `/tmp` on Cloud Run is memory, and the default disk cache of 2048 MB is larger than the instance's 1 GiB. Many built replays could run the instance out of memory unless it is lowered or `CACHE_DIR=off` is set.
4. **The Artifact Registry image storage** and the size of the stored logs.
5. **The Always Free amounts of Cloud Storage.**

## 9. Where the money would go first, and what would cut it

1. **Cold replay builds** are the largest single cost and the main capacity limit (25 s of the one core each).
   - Keep every built replay in GCS: one class B read, $0.0000004, instead of ≈51 vCPU-s, $0.0012. A table would then be built once per code version, not once per instance start.
   - Also speed up the build: most of it is `state_view` / `step_options` per step, not the engine (docs/replay_loading_plan.md).
2. **Build a replay and its fork states once.** The fork open repeats the engine run (~17.6 s). Keeping the states of the replay build would make the first fork of a table cost what a cached one does (~0.1 s).
3. **Live: gzip the keeper bodies.** The 17 MB of egress per game drops to 1.7 MB (the Worker unpacks them with `DecompressionStream`).
4. **Live: reuse the connection to the Worker** (keep-alive). This cuts the billed wall time per move, about 120 ms of TLS set-ups.
5. **Two worker processes** would use the second paid vCPU and double the capacity at the same price. But each process has its own caches: the live games' cache, the replay cache and the fork cache. Check `LiveService` across processes before doing it; the keeper's versions already guard against a stale cache.
6. **Tables that have just ended** cost ~715 MB of BigQuery per cold lookup. An earlier refresh of the index copy, or keeping the misses longer, lowers that.

## 10. The fixes of section 9 in detail (questions of 2026-12-16)

**1. Built replays kept in GCS.**
- **Size and cost.**
  - A built replay is 95–115 KB gzipped, so about 10 GB per 100,000 tables.
  - Storage: about $0.02 / GB-month (5 GB free, about 50,000 tables).
  - Each first build writes 1 class A operation ($0.005 per 1,000; 5,000 free a month).
  - Each cold view reads 1 class B operation ($0.0004 per 1,000; 50,000 free).
  - Reading from Cloud Run in the same region costs nothing.
  - 10,000 cold views a month ≈ $0.004 in operations, against ≈$12 of Cloud Run vCPU to rebuild them.
- **Delay.** None added. A read takes about 50–150 ms instead of a 25 s build; the quick view is still sent first while it is read.
- **Trade-off.** The cache key is the code version (a hash of every file under `src/`), so a deploy makes every stored replay stale: the first view after a deploy builds again. A narrower key (the replay and engine code only) would keep them across most deploys but risks serving a replay built by older code. Old versions pile up unless a lifecycle rule deletes objects after about 30 days.

**2. Fork without a second whole build.**
- The fork needs the engine state of one step, the labels and the steps before it.
- The replay build already makes all of these, but throws the states away.
- **Option a: keep the states in memory with the replay.** About 5–10 MB per table, inside the 1 GiB. It only helps while the same instance is up.
- **Option b: on a fork, run only the engine up to the fork point.** Take the steps and labels from the cached or stored replay. The engine is 1.4–2.4 s of the 9–10 s build; the rest is `state_view` / `step_options` per step, which a fork does not need. Fork open: ≈18 s → ≈2–4 s on Cloud Run, nothing stored.
  - Trade-off: a second code path that must give exactly the state the replay shows (needs a test on all of `log_examples/`).
- **Option c: store the states in GCS beside the replay.** About 1 MB gzipped per table. Fork open ≈0.2 s.
  - Trade-off: about 10× the storage of point 1, and a slower first build (about +1 s to serialise 500 states).

**3. Gzip the keeper bodies.**
- Gain: 17 MB → 1.7 MB of egress per live game, about $0.002 per game; the free month goes from ~58 games to ~500.
- Cost: gzip on Cloud Run ≈0.3–1 ms per move; decompression in the Worker ≈1 ms of Workers CPU (30 M ms included).
- No visible delay; the transfer is shorter.
- Trade-off: a change on both sides, in this order:
  1. the Worker accepts gzip and plain bodies, and checks the signature on the bytes it received;
  2. then Cloud Run sends gzip.

**4. Keep-alive to the Worker.**
- Today `urllib` opens a new TCP + TLS connection for each of the 3 keeper calls of a move.
- **Not measured from Cloud Run.** The estimate is 1–2 round trips of 5–15 ms saved per call, i.e. 20–90 ms less billed wall time per move.
- The moves get faster; there is no added delay.
- Trade-off: the pooled client (`httpx.Client` / `urllib3`, thread-safe) must retry a call whose kept connection was closed by the far end. Today only `append` retries. A retry is safe for every keeper route: `append` is guarded by its request id, and the others are reads or idempotent writes.

**Why a table that has just ended costs ~700 MB of BigQuery.**
- The app looks a table up in this order, and stops at the first that has it:
  1. The index copy: partitioned by table id, so 10 MB, BigQuery's minimum.
  2. A table missing from the copy: the newest id in the copy (10 MB, kept 10 min).
  3. The raw stats table, to check the table exists at all: `SELECT COUNT(*) … WHERE table_id = @id`, about 60 MB.
  4. The view `all_games_stat`, about 625 MB.
  5. The log mapping, about 18 MB.
- Steps 3–5 each read their whole table.
- **Why the whole table is read.** On-demand BigQuery bills the full columns a query touches unless the table is partitioned or clustered on the filtered column. The raw table is neither. The view is a window function plus a self-join over the raw table, so the `WHERE table_id = …` cannot be pushed inside it: every lookup reads every row.
- **When it happens.** A table that has been processed into the raw table but is newer than the last refresh of the copy (every 12 h). A table that is not processed yet stops at step 3 (≈70 MB).
- **Fixes:**
  - cluster (or partition) `all_games_stat_raw` by `table_id`: a lookup then costs about 10 MB, and the copy's refresh gets cheaper too;
  - query the raw table with the view's logic and the filter inside;
  - refresh the copy more often (each refresh reads ≈640 MB).

**The view's SQL (read 2026-12-16), and what it means for a lookup filtered first.**
- **What the view does:**
  - `latest_players`: one row per (`table_id`, `player_id`), the newest `processed_at`.
  - A self-join on the same `table_id` adds the opponents' ids and Elo.
  - `final` keeps one raw row per (`table_id`, `player_id`): `ORDER BY processed_at DESC, elo DESC`, after the window columns are computed.
- **Filtering first gives the same answer for every column the app reads**, because all of it stays inside one table: `map`, `is_mw`, `elo`, `thinking_time`, `pre/post_match_elo`, `pre_match_arena_rating`. Two exceptions:
  - The inner join drops a player with no opponent (a one-player table). The app refuses tables that do not have 2 players anyway.
  - `last_x_games` (`ROW_NUMBER() OVER (PARTITION BY player_id ORDER BY table_id DESC)`) ranks a player's games across all tables. Filtering first would change it, and the app does not read it.
- **The equivalent lookup:**

  ```sql
  SELECT table_id, player_id, Map AS map, is_mw, elo, `Thinking time` AS thinking_time, pre_match_elo, post_match_elo, pre_match_arena_rating
  FROM `ark_nova.all_games_stat_raw` WHERE table_id = @id
  QUALIFY ROW_NUMBER() OVER (PARTITION BY table_id, player_id ORDER BY processed_at DESC, elo DESC) = 1
  ```

  - On the raw table as it is now, it still reads those whole columns, probably several hundred MB, so it is no real saving on its own.
  - On a raw table partitioned by `table_id`, it reads one partition: 10 MB.
- **Two view columns count the duplicates.** Their window functions run before the final dedupe:
  - `total_breaks` (`SUM(...) OVER (PARTITION BY table_id)`) adds up every copy of a row, so a table stored twice shows twice the breaks;
  - `last_x_games` counts duplicate rows as games.

  `end_game_triggered` (`LOGICAL_OR`) is not affected. The fix is to compute them over `latest`-deduplicated rows, as `latest_players` does.

## 11. Done on 2026-12-16 (section 9, items 1-4 and 6, plus the build itself)

| Item | What was done | Effect |
|---|---|---|
| BigQuery (item 6) | `all_games_stat_raw` partitioned by `table_id` and clustered; the view deduplicates once (`docs/bq_raw_partitioning.md`) | a lookup of a table that has just ended: ~715 MB billed → 10 MB (the minimum) |
| Replay store (item 1) | built replays gzipped in GCS (`replay_cache/<REPLAY_VERSION>/`), read before any build; `REPLAY_VERSION` leaves out `api/`, `accounts/`, `minigames/`, `tournaments/` | a table is built once per engine/replay code version, not once per instance start; a deploy that only touches the API keeps the stored replays |
| Fork states (item 2) | the replay build keeps its engine states beside the replay (`.states.json.gz`, ~50 KB) | the first fork of a viewed table reads no log and runs no engine: about 0.1 s instead of ~8.8 s locally |
| Keeper bodies (items 3, 4) | `workerhttp.py`: keep-alive per thread and host, bodies over 1 KB gzipped; the Worker unpacks them | about 10 times less egress per live game (17 MB → ~2 MB) and no TLS set-up per call |
| Replay build | pickle copies, a read memo per view, cached hex geometry, icon and placement answers, a faster `to_jsonable` | ~11.4 s → ~3.5 s per replay locally (25 logs, byte-identical views and states, `scripts/cost/view_hashes.py`) |
| Live move | the same engine changes | mean 28.4 → 13.3 ms per move, p99 35 ms (`scripts/cost/move_bench.py`, 3 random games) |
| Edge cache | the full replay of a finished game is `public, s-maxage=3600`; the Pages proxy caches it | repeat views of a finished table within an hour never reach Cloud Run |
| Cloud Run disk cache | `CACHE_DIR` defaults to `off` on Cloud Run | no more risk of filling the memory-backed `/tmp` (2 GB default against 1 GiB of memory) |

With these, the cold replay view of section 2 costs about a third of the vCPU-seconds (~8 s on Cloud Run instead of ~25 s, so about 10,000 cold builds a month in the free tier instead of ~3,500), and only for a table never built by the current code; capacity per instance goes up about threefold for cold replays and twofold for live moves. Not done: two worker processes (item 5) and a lifecycle rule that deletes old `replay_cache/` versions (the bucket is shared: ask first).


## 12. How long opening a table takes (dev, 2026-12-16)

Measured end to end through develop.ark-nova.pages.dev on a warm dev instance (1 vCPU, 512 MiB), with the `Server-Timing` header the replay and upload answers now carry (`scripts/cost` approach: the browser's two requests, quick then full). The page shows the draft after the quick answer and the whole replay after the full one.

| | Quick view (draft) | Full replay (after the quick view) | Total |
|---|---|---|---|
| In the index, first view since the deploy | 2.6–4.9 s: index lookup 0.5–0.7, log read from GCS 1.3–3.2, build 0.3–0.8 | 8.6–12.6 s (build 7.6–11.6) | 11–17 s |
| In the index, seen before | — | 0.14–0.2 s from the edge (finished game), or about 0.1 s from the replay store | 0.2 s |
| Not in the index, base projects sent (upload, gzipped log 130–160 KB) | 1.8–2.2 s (index lookup 0.5–0.7, build 0.2) | 9.0–11.6 s (build 7.5–10) | 10–13 s |
| Not in the index, no base projects | 1.3–2.6 s (inferring them: +0 to +1.1 s) | 9.5–12.3 s (+0 to +3 s, about +1 s on average) | 11–14 s |

- A cold start adds about 10 s to the first request.
- The build on dev is about 3.5 times slower than locally (local: quick 0.1 s, full 2–4 s), more than the factor 2 assumed in section 1. Prod (2 vCPU, 1 GiB) was not measured.
- Inferred base projects were the same as the real ones in 10 of 10 local games. Their cost is small next to the full build.
- An upload is built on every request (it does not use the replay store): a table that is opened by upload twice is built twice.
