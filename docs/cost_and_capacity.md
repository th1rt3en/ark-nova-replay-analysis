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
