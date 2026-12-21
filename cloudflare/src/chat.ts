// The chat of a lobby (L12), a table (E7) or a tournament series (TS12, the two players and the admins, kept 30 days): one Durable Object per room keeps the last messages. It holds no rule about who may write or read: Cloud Run decides that
// (a seat token or a logged-in account), checks the text and calls `POST /internal/chat/<room>/<post|list>` (signed like the other internal routes).
// `src/ark_nova/live/chat.py` (`MemoryChat`) is the twin of this file in Python for tests and the dev server: keep the two the same.
import { DurableObject } from "cloudflare:workers";

export const KEEP = 300;                   // the messages that are kept per room
export const MAX_TEXT = 500;
export const MIN_GAP_MS = 800;             // one sender writes at most one message in this time
export const ROOM_TTL_MS = 24 * 3600 * 1000;       // a room with no new message for this long is deleted (a post may ask for more: `keep_days`, at most MAX_KEEP_DAYS)
export const MAX_KEEP_DAYS = 60;

type Message = { seq: number; at: number; name: string; kind: "player" | "spectator" | "admin"; seat: number | null; text: string };

export class Chat extends DurableObject<Env> {
    private last = new Map<string, number>();       // sender key -> the time of its last message (ms)
    /** Tests move the clock with this (milliseconds). */
    clockOffset = 0;

    constructor(ctx: DurableObjectState, env: Env) {
        super(ctx, env);
        ctx.storage.sql.exec("CREATE TABLE IF NOT EXISTS messages (seq INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, name TEXT NOT NULL, kind TEXT NOT NULL, seat INTEGER, text TEXT NOT NULL)");
        ctx.storage.sql.exec("CREATE TABLE IF NOT EXISTS seats (seat INTEGER PRIMARY KEY, hash TEXT NOT NULL, name TEXT NOT NULL)");      // (a table's room after the game: `seal`)
    }

    private now(): number { return Date.now() + this.clockOffset; }
    async advance(ms: number): Promise<void> { this.clockOffset += ms; }

    async fetch(request: Request): Promise<Response> {
        const op = new URL(request.url).pathname.replace(/^\//, "");
        const body = (await request.json<Record<string, any>>().catch(() => null)) ?? {};
        if (request.method !== "POST" || !["post", "list", "seal", "who"].includes(op)) return Response.json({ error: { status: 404, code: "no_op", message: "no such operation" } }, { status: 404 });
        if (op === "list") return Response.json({ result: this.list(Number(body.since) || 0) });
        if (op === "seal") return Response.json({ result: await this.seal(body.seats) });
        if (op === "who") return Response.json({ result: this.who(typeof body.hash === "string" ? body.hash : "") });
        const text = typeof body.text === "string" ? body.text.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, " ").trim() : "";
        const name = typeof body.name === "string" ? body.name.slice(0, 40) : "";
        if (!text || text.length > MAX_TEXT || !name || !["player", "spectator", "admin"].includes(body.kind) || typeof body.sender !== "string")
            return Response.json({ error: { status: 422, code: "bad_message", message: `Write a message of 1 to ${MAX_TEXT} characters.` } }, { status: 422 });
        const now = this.now(), key = body.sender;
        if (now - (this.last.get(key) ?? 0) < MIN_GAP_MS) return Response.json({ error: { status: 429, code: "slow_down", message: "You are writing too fast." } }, { status: 429 });
        this.last.set(key, now);
        if (this.last.size > 200) this.last.clear();
        const seat = Number.isInteger(body.seat) ? body.seat : null;
        const seq = this.ctx.storage.sql.exec<{ seq: number }>("INSERT INTO messages (at, name, kind, seat, text) VALUES (?, ?, ?, ?, ?) RETURNING seq", now, name, body.kind, seat, text).one().seq;
        this.ctx.storage.sql.exec("DELETE FROM messages WHERE seq <= ?", seq - KEEP);
        const days = Number.isInteger(body.keep_days) ? Math.min(Math.max(body.keep_days, 1), MAX_KEEP_DAYS) : 1;
        await this.ctx.storage.setAlarm(Date.now() + days * ROOM_TTL_MS);
        return Response.json({ result: { message: { seq, at: now, name, kind: body.kind, seat, text } } });
    }

    private list(since: number): { messages: Message[]; last: number; ended?: true } {
        const rows = this.ctx.storage.sql.exec<Message>("SELECT seq, at, name, kind, seat, text FROM messages WHERE seq > ? ORDER BY seq LIMIT 200", since).toArray();
        const last = this.ctx.storage.sql.exec<{ m: number | null }>("SELECT MAX(seq) AS m FROM messages").one().m ?? 0;
        return { messages: rows, last, ...(this.sealed() ? { ended: true as const } : {}) };
    }

    // The game of a table's room has ended and the table is deleted: Cloud Run hands over the two seats (the hash of each seat token and the name) so the players can still
    // write ("gg") with their seat token; the room lives at least a day from now. `who` answers which seat a token hash is.
    private sealed(): boolean { return this.ctx.storage.sql.exec<{ n: number }>("SELECT COUNT(*) AS n FROM seats").one().n > 0; }
    private async seal(seats: unknown): Promise<{ ended: true }> {
        if (Array.isArray(seats))
            seats.slice(0, 2).forEach((s: any, i: number) => {
                if (s && typeof s.hash === "string" && s.hash && typeof s.name === "string")
                    this.ctx.storage.sql.exec("INSERT OR REPLACE INTO seats (seat, hash, name) VALUES (?, ?, ?)", i, s.hash, s.name.slice(0, 40));
            });
        const until = Date.now() + ROOM_TTL_MS, alarm = await this.ctx.storage.getAlarm();
        if (alarm === null || alarm < until) await this.ctx.storage.setAlarm(until);
        return { ended: true };
    }
    private who(hash: string): { ended: boolean; seat: number | null; name: string | null } {
        const row = hash ? this.ctx.storage.sql.exec<{ seat: number; name: string }>("SELECT seat, name FROM seats WHERE hash = ?", hash).toArray()[0] : undefined;
        return { ended: this.sealed(), seat: row ? row.seat : null, name: row ? row.name : null };
    }

    async alarm(): Promise<void> { await this.ctx.storage.deleteAll(); }
}
