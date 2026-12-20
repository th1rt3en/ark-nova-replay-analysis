// The id counter: one object that hands out the numbers of the table ids (E1, E2, ... in the old days, now p<YYMMDD><0001> per day). Allocation does not depend on BigQuery (docs/live_game_plan.md 9.2).
import { DurableObject } from "cloudflare:workers";

export class Counter extends DurableObject<Env> {
    constructor(ctx: DurableObjectState, env: Env) {
        super(ctx, env);
        ctx.storage.sql.exec("CREATE TABLE IF NOT EXISTS counter (id INTEGER PRIMARY KEY CHECK (id = 1), n INTEGER NOT NULL)");
        ctx.storage.sql.exec("INSERT OR IGNORE INTO counter (id, n) VALUES (1, 0)");
        ctx.storage.sql.exec("CREATE TABLE IF NOT EXISTS daily (day TEXT PRIMARY KEY, n INTEGER NOT NULL)");
    }

    /** The next number of a day (`YYMMDD`, UTC): 1 for the first table of the day. Table ids are p<day><n, at least 4 digits>. */
    nextOfDay(day: string): number {
        this.ctx.storage.sql.exec("INSERT OR IGNORE INTO daily (day, n) VALUES (?, 0)", day);
        return this.ctx.storage.sql.exec<{ n: number }>("UPDATE daily SET n = n + 1 WHERE day = ? RETURNING n", day).one().n;
    }

    /** The next number: one statement, so two callers can never get the same one. */
    next(): number {
        return this.ctx.storage.sql.exec<{ n: number }>("UPDATE counter SET n = n + 1 WHERE id = 1 RETURNING n").one().n;
    }

    /** After a loss of the counter: continue after `n` (the highest table number of the registry) unless it is already further. */
    ensureAtLeast(n: number): number {
        return this.ctx.storage.sql.exec<{ n: number }>("UPDATE counter SET n = MAX(n, ?) WHERE id = 1 RETURNING n", n).one().n;
    }
}
