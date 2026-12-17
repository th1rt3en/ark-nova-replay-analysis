// The daily rollover of the mini games (docs/accounts_plan.md, "Daily rollover"): at 00:00 UTC Cloudflare calls `scheduled()` (index.ts), which asks Cloud Run
// to create the day's puzzles. A second run ten minutes later is a backstop; the route is idempotent, and the first player of the day creates the puzzle anyway if both fail.
import { sign } from "./auth";

export const ROLLOVER_PATH = "/internal/minigames/rollover";
const WAITS_S = [0, 10, 30];                                  // seconds before each attempt

// Every hour (cron "0 * * * *", HOURLY): the tournament reminders (deadline in 48 h / 24 h, no time agreed), sent once each by Cloud Run (docs/tournament_revamp_plan.md T5).
export const TICK_PATH = "/internal/tournaments/tick";
export const HOURLY = "0 * * * *";

type CronEnv = { INTERNAL_SECRET?: string; CLOUD_RUN_URL?: string; DB?: D1Database };
type Sleep = (ms: number) => Promise<void>;

async function signedPost(env: CronEnv, path: string, label: string, fetchImpl: typeof fetch, sleep: Sleep): Promise<boolean> {
    if (!env.CLOUD_RUN_URL || !env.INTERNAL_SECRET) { console.error(`${label}: CLOUD_RUN_URL or INTERNAL_SECRET is missing`); return false; }
    for (const wait of WAITS_S) {
        if (wait) await sleep(wait * 1000);
        try {
            const res = await fetchImpl(env.CLOUD_RUN_URL.replace(/\/$/, "") + path, { method: "POST", headers: await sign(env.INTERNAL_SECRET, "POST", path, "") });
            if (res.ok) { console.log(`${label}:`, await res.text()); return true; }
            console.error(`${label}: Cloud Run answered`, res.status);
        } catch (e) {
            console.error(`${label}: the call failed`, String(e));
        }
    }
    return false;
}

const realSleep: Sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function rollover(env: CronEnv, fetchImpl: typeof fetch = fetch, sleep: Sleep = realSleep): Promise<boolean> {
    return signedPost(env, ROLLOVER_PATH, "rollover", fetchImpl, sleep);
}

// Cloud Run is only woken when a series is open (one indexed read of D1, where the tournament documents live: migration 0007): with no tournament running the tick
// costs one Worker request and nothing on Cloud Run (a wake there bills its whole start-up, ~720 a month otherwise). A failed read wakes it anyway.
export async function tick(env: CronEnv, fetchImpl: typeof fetch = fetch, sleep: Sleep = realSleep): Promise<boolean> {
    if (env.DB) {
        try {
            const open = await env.DB.prepare("SELECT 1 FROM tournament_docs WHERE kind = 'series' AND status = 'open' LIMIT 1").first();
            if (!open) return true;
        } catch (e) {
            console.log(`tournament tick: D1 read failed (${e}), asking Cloud Run anyway`);
        }
    }
    return signedPost(env, TICK_PATH, "tournament tick", fetchImpl, sleep);
}
