// The Table Durable Object: the keeper of one game (docs/live_game_plan.md, 3.2 / 3.3 / 3.5).
//
// It orders the moves, stores them in its own SQLite database and pushes the new view to every open WebSocket. It knows no rule: Cloud Run decides whether a move is
// legal, applies it with the engine and sends the result (`/append`) together with the views of both seats and of the spectators. Nothing else runs on the object while
// a request is handled, and an append is one SQLite transaction, so the version check needs no lock.
//
// Internal routes (reached through the Worker, which has checked the signature of Cloud Run):
//   POST /init       {config, engine_version, seats: [{token_hash}, {token_hash}], views?, snapshot?}      create the table (version 0, status `waiting`)
//   POST /config     {patch}: merge keys into the stored config (the maps and the viewer header once the players have chosen their maps; `abandon` = the proposal to
//                    abandon and the cooldowns, which is also pushed to the sockets as {type: "abandon"})
//   GET  /state      latest snapshot + the actions since, the game row, the seat hashes                      what Cloud Run folds to get the state
//   POST /append     {expected_version, request_id, action, step, views, snapshot?, status?, end_reason?, registry_event?, config_patch?}
//   GET  /view?seat= the latest stored view of 0 | 1 | spectator
//   GET  /request?id= the version a request id was appended at (a retry after a lost answer asks this), 404 when it is not known
//   POST /seat       {seat, name}                                                                            a player took a seat
//   POST /status     {status, end_reason?, registry_event?}                                                  concede, abandon, error, ...
//   GET  /record?since=n  every action and step (for the export to GCS); with `since`, only those after version n (the casters' log, read step by step)
//   GET  /registry, POST /registry/ack {up_to_seq}                                                           registry events BigQuery has not acknowledged
//   POST /finalize   delete everything (after the export is confirmed)
//   POST /cast-revoke {account}: close that account's caster sockets (its registration or role was taken back)
//   POST /notify     {message}: push the message as it is to every socket (an admin paused / resumed a tournament game or set a clock: {type: "admin", ...})
//   POST /rewind     {to_version, snapshot: {state}, views?, engine_version?, message?}: an admin's force undo (docs/admin_games_plan.md): the actions, steps and request
//                    ids after `to_version` are deleted, `snapshot` is the state at it, `views` replace the stored ones, `engine_version` moves the table to another
//                    engine (to_version = the version: nothing is deleted, the move of a tournament game to a new engine); then `message` goes to every socket
// The WebSocket is `GET /ws` with the subprotocols `arknova, seat.<seat token>` (no token: a spectator; the token never goes in the URL, which ends up in logs: security audit F7), or `GET /ws?cast=1` for a caster (docs/casting_plan.md 7.2): such a socket gets nothing until its
// first message is a valid cast ticket ({type: "ticket", ticket}, never in the URL), is closed when it shows none within 5 s, and is closed before any send once its ticket
// has expired (the page sends a fresh one over the socket). It gets both seat views without their options (`casterState`, made from the stored rows "0" and "1" when
// a caster socket is open: no view of its own is stored, so a game nobody casts costs nothing more). The seats and the casters get {type: "casters", names, watch}: who
// is in the caster view now and which seats' cursors a caster follows (`watch` = [seat 0, seat 1]).
// The spectators: a spectator's page says who it is with its first message ({type: "iam", ticket?, visitor?}: the lobbies' ticket of a logged-in account, `verifyTicket`, and the
// browser's random visitor id, which is only kept as a hash and shown as "Guest 48213"). Every socket gets {type: "viewers", total, list: [{id, name, guest, muted}]} when somebody comes, goes
// or is muted (`POST /mute {key, muted}`; the key is `a:<account>` or `g:<hash>`; `GET /state` lists the muted keys, live/chat.py refuses their messages). The casters are not in it.
// The live cursor (docs/casting_plan.md 7.5): a caster says whose cursor it follows ({type: "watch", seat: 0 | 1 | null}, also `watch` in its ticket message); a seat's
// page sends only while its seat is followed, a few samples at a time ({type: "cursor", s: [{x, y, t?: {k, id}}, ...]} or {type: "cursor", off: true}); the object
// drops a message nobody follows before reading it, checks the shape (checkCursor), drops more than CURSOR_PER_SECOND messages a second per seat, and relays it only to
// the casters that follow that seat as {type: "cursor", seat, ...}. It is never stored. "ping" is answered without waking the object (setWebSocketAutoResponse).
import { DurableObject } from "cloudflare:workers";
import { sha256Hex, timingSafeEqual, verifyCastTicket, verifyTicket } from "./auth";

export const FINAL_STATUSES = ["finished", "conceded", "abandoned", "error"];
const ROLES = ["0", "1", "spectator"];
export const PROTOCOL = "arknova";                                            // (the WebSocket subprotocol the page offers; the seat token is a second one, `seat.<token>`)
export const SEAT_PROTOCOL_PREFIX = "seat.";
const CAST_HELLO_MS = 5000;                                                      // a caster socket must show its ticket within this

// The live cursor's fixed shape (security review S6): x / y in the 1920-px layout, a target from a fixed list of kinds with a short id.
// The cards a seat must choose from now, for the casters' lightbox: Hunter / Perception / Scuba Dive / Scavenging (the revealed cards), Assertion (the base projects on offer),
// Adapt / Resistance (the endgame cards that can go), Horse Whisperer (the Petting Zoo animals of the discard pile). Only the cards the seat itself sees in its choice, never its
// options or moves (the twin of live/projection.py `caster_reveal`, owner 2026-12-21).
export function casterReveal(payloads: any[]): Record<string, unknown> | null {
    const uniq = (xs: unknown[]) => [...new Set(xs.filter((x): x is string => typeof x === "string"))];
    for (let r = 0; r < payloads.length; r++) {
        const d = payloads[r]?.decision;
        const effects = d?.options?.effects;
        if (!Array.isArray(effects)) continue;
        const acts: any[] = (Array.isArray(d?.actions) ? d.actions : []).filter((a: any) => a && a.kind === "choose_effect").map((a: any) => a.args || {});
        for (const e of effects) {
            if (!e) continue;
            if ((e.kind === "reveal" || e.kind === "scavenge") && Array.isArray(e.cards) && e.cards.length) return { seat: r, kind: e.kind, filter: e.filter ?? null, cards: [...e.cards] };
            const mine = acts.filter((x) => x.index === e.index);
            if (e.kind === "assertion") { const cards = uniq(mine.map((x) => x.card)); if (cards.length) return { seat: r, kind: "assertion", cards }; }
            else if (e.kind === "adapt") { const cards = uniq(mine.flatMap((x) => (Array.isArray(x.discard) ? x.discard : []))); if (cards.length) return { seat: r, kind: "adapt", cards, points: e.pts && typeof e.pts === "object" ? e.pts : null }; }
            else if (e.kind === "search_discard") { const cards = uniq(mine.map((x) => x.card)); if (cards.length) return { seat: r, kind: "horse", cards, pile: Array.isArray(e.pile) ? [...e.pile] : [] }; }
        }
    }
    return null;
}

export const CURSOR_KINDS = ["hand", "display", "card", "action", "building"];
const CURSOR_W = 1920, CURSOR_H = 8000, CURSOR_PER_SECOND = 5, CURSOR_BYTES = 1024, CURSOR_BATCH = 5;
const CURSOR_ID = /^[A-Za-z0-9_|.,:#-]{1,32}$/;

function checkSample(m: any): Record<string, unknown> | null {
    const { x, y } = m ?? {};
    if (typeof x !== "number" || typeof y !== "number" || !(x >= 0 && x <= CURSOR_W && y >= 0 && y <= CURSOR_H)) return null;
    const out: Record<string, unknown> = { x: Math.round(x), y: Math.round(y) };
    if (m.t !== undefined && m.t !== null) {
        if (typeof m.t !== "object" || !CURSOR_KINDS.includes(m.t.k) || typeof m.t.id !== "string" || !CURSOR_ID.test(m.t.id)) return null;
        out.t = { k: m.t.k, id: m.t.id };
    }
    return out;
}

// {type: "cursor", off: true} or {type: "cursor", s: [1 to CURSOR_BATCH samples]}; anything else (one bad sample included) is null.
export function checkCursor(m: any): Record<string, unknown> | null {
    if (m?.type !== "cursor") return null;
    if (m.off === true) return { off: true };
    if (!Array.isArray(m.s) || !m.s.length || m.s.length > CURSOR_BATCH) return null;
    const s = m.s.map(checkSample);
    return s.every(Boolean) ? { s } : null;
}

// At most CURSOR_PER_SECOND messages a second per seat; the rest are dropped.
export function cursorAllowed(rate: Map<string, { s: number; n: number }>, seat: string, nowMs: number): boolean {
    const sec = Math.floor(nowMs / 1000), r = rate.get(seat);
    if (r && r.s === sec && r.n >= CURSOR_PER_SECOND) return false;
    rate.set(seat, r && r.s === sec ? { s: sec, n: r.n + 1 } : { s: sec, n: 1 });
    return true;
}

type CastTag = { at: number; a: string | null; n: string | null; e: number; w?: string | null };   // the attachment of a caster socket: opened at, account, name, ticket expiry (s), the seat whose cursor it follows
type SpecTag = { k: string | null; n: string; c: number };          // the attachment of a spectator socket: who it is (null: has not said), the name shown, how often it said so
const SPEC_KEY = /^(a:[A-Za-z0-9_-]{1,40}|g:[0-9a-f]{12})$/;
const SPEC_SAYS = 20, SPEC_LIST = 200, MUTED_MAX = 500;            // a socket says who it is at most so often (log in / out); names sent; muted spectators of one table
const SNAPSHOT_EVERY = 25;

// The seat a caster follows: "0" | "1" for 0 / 1 (number or text), null for null; anything else keeps `keep` (a ticket message without `watch`).
function watchOf(v: unknown, keep: string | null | undefined): string | null {
    if (v === null) return null;
    if (v === 0 || v === 1 || v === "0" || v === "1") return String(v);
    return keep ?? null;
}

class HttpError extends Error {
    constructor(public status: number, message: string, public extra: Record<string, unknown> = {}) {
        super(message);
    }
}

const json = (data: unknown, status = 200): Response => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });

export class Table extends DurableObject<Env> {
    private sql: SqlStorage;
    private cursorRate = new Map<string, { s: number; n: number }>();     // per seat: the second and the samples in it (in memory: lost when the object sleeps, which is fine)

    constructor(ctx: DurableObjectState, env: Env) {
        super(ctx, env);
        this.sql = ctx.storage.sql;
        ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));   // (the pages' keep-alive: answered without waking the object)
        ctx.blockConcurrencyWhile(async () => this.createSchema());
    }

    private createSchema() {
        {
            this.sql.exec(`
                CREATE TABLE IF NOT EXISTS game (
                    id INTEGER PRIMARY KEY CHECK (id = 1), config TEXT NOT NULL, engine_version TEXT NOT NULL, status TEXT NOT NULL, end_reason TEXT,
                    version INTEGER NOT NULL, seat_hash_0 TEXT NOT NULL, seat_hash_1 TEXT NOT NULL, name_0 TEXT, name_1 TEXT, created_at INTEGER NOT NULL, ended_at INTEGER);
                CREATE TABLE IF NOT EXISTS actions (n INTEGER PRIMARY KEY, action TEXT NOT NULL, request_id TEXT NOT NULL, at INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS steps (n INTEGER PRIMARY KEY, step TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS views (role TEXT PRIMARY KEY, version INTEGER NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS snapshots (version INTEGER PRIMARY KEY, state TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS requests (request_id TEXT PRIMARY KEY, version INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS registry_events (seq INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL, acked INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS muted (key TEXT PRIMARY KEY, at INTEGER NOT NULL);
            `);
        }
    }

    // ---- HTTP -----------------------------------------------------------------------------------------------------------------------------
    async fetch(request: Request): Promise<Response> {
        const url = new URL(request.url);
        try {
            if (url.pathname === "/ws") return await this.openSocket(request, url);
            const body = request.method === "POST" ? await request.json<any>().catch(() => { throw new HttpError(400, "the body must be JSON"); }) : null;
            switch (`${request.method} ${url.pathname}`) {
                case "POST /init": return json(this.init(body));
                case "POST /config": return json(this.patchConfig(body));
                case "GET /state": return json(this.state());
                case "POST /append": return this.append(body);
                case "GET /view": return this.view(url.searchParams.get("seat") ?? "");
                case "GET /request": return this.requestResult(url.searchParams.get("id") ?? "");
                case "POST /seat": return json(this.seat(body));
                case "POST /status": return json(this.setStatus(body));
                case "GET /record": return json(this.record(Number(url.searchParams.get("since") ?? 0) || 0));
                case "GET /registry": return json({ events: this.sql.exec("SELECT seq, payload FROM registry_events WHERE acked = 0 ORDER BY seq").toArray().map((r) => ({ seq: r.seq, event: JSON.parse(r.payload as string) })) });
                case "POST /registry/ack": this.sql.exec("UPDATE registry_events SET acked = 1 WHERE seq <= ?", Number(body.up_to_seq)); return json({ ok: true });
                case "POST /finalize": return json(await this.finalize());
                case "POST /cast-revoke": return json(this.castRevoke(body));
                case "POST /notify": return json(this.notify(body));
                case "POST /mute": return json(this.mute(body));
                case "POST /rewind": return json(this.rewind(body));
                default: throw new HttpError(404, `no route ${request.method} ${url.pathname}`);
            }
        } catch (e) {
            if (e instanceof HttpError) return json({ status: "error", message: e.message, ...e.extra }, e.status);
            throw e;
        }
    }

    private game() {
        const rows = this.sql.exec("SELECT * FROM game WHERE id = 1").toArray();
        if (!rows.length) throw new HttpError(404, "no such table");
        return rows[0] as Record<string, any>;
    }

    private init(body: any) {
        if (this.sql.exec("SELECT 1 FROM game").toArray().length) throw new HttpError(409, "the table already exists");
        const seats = body?.seats;
        if (!body?.config || !body?.engine_version || !Array.isArray(seats) || seats.length !== 2 || !seats.every((s: any) => typeof s?.token_hash === "string")) {
            throw new HttpError(422, "send {config, engine_version, seats: [{token_hash}, {token_hash}]}");
        }
        const now = Date.now();
        this.ctx.storage.transactionSync(() => {
            this.sql.exec("INSERT INTO game (id, config, engine_version, status, version, seat_hash_0, seat_hash_1, created_at) VALUES (1, ?, ?, 'waiting', 0, ?, ?, ?)",
                JSON.stringify(body.config), String(body.engine_version), seats[0].token_hash, seats[1].token_hash, now);
            this.storeViews(body.views, 0);
            if (body.snapshot) this.sql.exec("INSERT INTO snapshots (version, state) VALUES (0, ?)", JSON.stringify(body.snapshot.state));
            if (body.registry_event) this.sql.exec("INSERT INTO registry_events (payload) VALUES (?)", JSON.stringify(body.registry_event));
        });
        return { version: 0 };
    }

    private patchConfig(body: any) {
        const g = this.game();
        if (!body?.patch || typeof body.patch !== "object") throw new HttpError(422, "send {patch}");
        this.sql.exec("UPDATE game SET config = ? WHERE id = 1", JSON.stringify({ ...JSON.parse(g.config), ...body.patch }));
        if ("abandon" in body.patch) {                                            // a proposal to abandon was made, answered or withdrawn: the sockets show it at once
            const a = body.patch.abandon ?? {};
            const msg = JSON.stringify({ type: "abandon", proposal: a.proposal ?? null, cooldown: a.cooldown ?? {}, now: Date.now() });
            for (const ws of this.liveSockets()) ws.send(msg);
        }
        return { ok: true };
    }

    private notify(body: any) {
        this.game();
        if (!body?.message || typeof body.message !== "object") throw new HttpError(422, "send {message}");
        const msg = JSON.stringify(body.message);
        for (const ws of this.liveSockets()) ws.send(msg);
        return { ok: true };
    }

    private rewind(body: any) {
        const g = this.game();
        if (FINAL_STATUSES.includes(g.status)) throw new HttpError(409, "the table has ended", { status_now: g.status });
        const k = body?.to_version;
        if (!Number.isInteger(k) || k < 0 || k > g.version) throw new HttpError(422, `to_version must be 0 to ${g.version}`);
        if (!body?.snapshot || body.snapshot.state === undefined) throw new HttpError(422, "send {to_version, snapshot: {state}}");
        this.ctx.storage.transactionSync(() => {
            this.sql.exec("DELETE FROM actions WHERE n > ?", k);
            this.sql.exec("DELETE FROM steps WHERE n > ?", k);
            this.sql.exec("DELETE FROM requests WHERE version > ?", k);
            this.sql.exec("DELETE FROM snapshots WHERE version >= ?", k);
            this.sql.exec("INSERT INTO snapshots (version, state) VALUES (?, ?)", k, JSON.stringify(body.snapshot.state));
            if (body.views) this.storeViews(body.views, k);
            this.sql.exec("UPDATE game SET version = ? WHERE id = 1", k);
            if (typeof body.engine_version === "string" && body.engine_version) this.sql.exec("UPDATE game SET engine_version = ? WHERE id = 1", body.engine_version);
        });
        if (body.message && typeof body.message === "object") {
            const msg = JSON.stringify(body.message);
            for (const ws of this.liveSockets()) ws.send(msg);
        }
        return { version: k, removed: g.version - k };
    }

    private state() {
        const g = this.game();
        const snap = this.sql.exec("SELECT version, state FROM snapshots ORDER BY version DESC LIMIT 1").toArray()[0];
        const since = snap ? Number(snap.version) : 0;
        const actions = this.sql.exec("SELECT n, action FROM actions WHERE n > ? ORDER BY n", since).toArray().map((r) => ({ n: r.n, action: JSON.parse(r.action as string) }));
        return {
            version: g.version, status: g.status, end_reason: g.end_reason, engine_version: g.engine_version, config: JSON.parse(g.config), created_at: g.created_at, ended_at: g.ended_at,
            seats: [{ name: g.name_0, token_hash: g.seat_hash_0 }, { name: g.name_1, token_hash: g.seat_hash_1 }],
            snapshot: snap ? { version: snap.version, state: JSON.parse(snap.state as string) } : null, actions, muted: [...this.mutedKeys()],
        };
    }

    private storeViews(views: Record<string, unknown> | undefined, version: number) {
        for (const [role, payload] of Object.entries(views ?? {})) {
            if (!ROLES.includes(role)) throw new HttpError(422, `unknown view ${role}`);
            this.sql.exec("INSERT INTO views (role, version, payload) VALUES (?, ?, ?) ON CONFLICT(role) DO UPDATE SET version = excluded.version, payload = excluded.payload",
                role, version, JSON.stringify(payload));
        }
    }

    private append(body: any): Response {
        if (typeof body?.request_id !== "string" || !Number.isInteger(body?.expected_version) || body.action === undefined || !body.views) {
            throw new HttpError(422, "send {expected_version, request_id, action, step, views}");
        }
        let outcome: { version: number; duplicate: boolean };
        this.ctx.storage.transactionSync(() => {
            const done = this.sql.exec("SELECT version FROM requests WHERE request_id = ?", body.request_id).toArray()[0];
            if (done) { outcome = { version: Number(done.version), duplicate: true }; return; }               // a retry after a lost answer: the stored result
            const g = this.game();
            if (FINAL_STATUSES.includes(g.status)) throw new HttpError(409, "the table has ended", { status_now: g.status });
            if (g.version !== body.expected_version) throw new HttpError(409, "stale version", { current_version: g.version });
            const n = g.version + 1, now = Date.now();
            this.sql.exec("INSERT INTO actions (n, action, request_id, at) VALUES (?, ?, ?, ?)", n, JSON.stringify(body.action), body.request_id, now);
            this.sql.exec("INSERT INTO steps (n, step) VALUES (?, ?)", n, JSON.stringify(body.step ?? null));
            this.storeViews(body.views, n);
            if (body.config_patch && typeof body.config_patch === "object") {          // (keys merged into the config with the move, e.g. the clocks: one call from Cloud Run instead of /append + /config)
                this.sql.exec("UPDATE game SET config = ? WHERE id = 1", JSON.stringify({ ...JSON.parse(g.config), ...body.config_patch }));
            }
            if (body.snapshot) {                                                      // (only the newest one is ever read: a turn-based game stores one with every move)
                this.sql.exec("DELETE FROM snapshots");
                this.sql.exec("INSERT INTO snapshots (version, state) VALUES (?, ?)", n, JSON.stringify(body.snapshot.state));
            }
            this.sql.exec("INSERT INTO requests (request_id, version) VALUES (?, ?)", body.request_id, n);
            this.sql.exec("UPDATE game SET version = ? WHERE id = 1", n);
            if (body.status) this.applyStatus(body.status, body.end_reason, now);
            if (body.registry_event) this.sql.exec("INSERT INTO registry_events (payload) VALUES (?)", JSON.stringify(body.registry_event));
            outcome = { version: n, duplicate: false };
        });
        if (!outcome!.duplicate) this.broadcast();
        return json({ ...outcome!, snapshot_due: outcome!.version % SNAPSHOT_EVERY === 0 });
    }

    private applyStatus(status: string, endReason: string | undefined, now: number) {
        this.sql.exec("UPDATE game SET status = ?, end_reason = COALESCE(?, end_reason), ended_at = CASE WHEN ? THEN ? ELSE ended_at END WHERE id = 1",
            status, endReason ?? null, FINAL_STATUSES.includes(status) ? 1 : 0, now);
    }

    private setStatus(body: any) {
        if (typeof body?.status !== "string") throw new HttpError(422, "send {status}");
        const g = this.game();
        if (FINAL_STATUSES.includes(g.status)) throw new HttpError(409, "the table has ended", { status_now: g.status });
        this.ctx.storage.transactionSync(() => {
            this.applyStatus(body.status, body.end_reason, Date.now());
            if (body.registry_event) this.sql.exec("INSERT INTO registry_events (payload) VALUES (?)", JSON.stringify(body.registry_event));
        });
        this.broadcastStatus();
        return { status: body.status };
    }

    private seat(body: any) {
        if (![0, 1].includes(body?.seat) || typeof body?.name !== "string" || !body.name.trim()) throw new HttpError(422, "send {seat: 0 | 1, name}");
        this.game();
        this.sql.exec(`UPDATE game SET name_${body.seat} = ? WHERE id = 1`, body.name.trim().slice(0, 40));
        const g = this.game();
        this.broadcastLobby();
        return { names: [g.name_0, g.name_1] };
    }

    private view(role: string): Response {
        if (!ROLES.includes(role)) throw new HttpError(422, "seat must be 0, 1 or spectator");
        const row = this.sql.exec("SELECT version, payload FROM views WHERE role = ?", role).toArray()[0];
        if (!row) throw new HttpError(404, "no view yet");
        return json({ version: row.version, ...JSON.parse(row.payload as string) });
    }

    private requestResult(id: string): Response {
        this.game();
        const row = this.sql.exec("SELECT version FROM requests WHERE request_id = ?", id).toArray()[0];
        if (!row) throw new HttpError(404, "no such request");
        return json({ version: row.version });
    }

    private record(since = 0) {
        const g = this.game();
        return {
            game: { config: JSON.parse(g.config), engine_version: g.engine_version, status: g.status, end_reason: g.end_reason, version: g.version, names: [g.name_0, g.name_1], created_at: g.created_at, ended_at: g.ended_at },
            actions: this.sql.exec("SELECT n, action, request_id, at FROM actions WHERE n > ? ORDER BY n", since).toArray().map((r) => ({ n: r.n, action: JSON.parse(r.action as string), request_id: r.request_id, at: r.at })),
            steps: this.sql.exec("SELECT n, step FROM steps WHERE n > ? ORDER BY n", since).toArray().map((r) => ({ n: r.n, step: JSON.parse(r.step as string) })),
        };
    }

    private async finalize() {
        this.game();
        for (const ws of this.ctx.getWebSockets()) ws.close(1000, "the table is closed");
        await this.ctx.storage.deleteAll();
        this.createSchema();                                                         // (an empty table again: every later call answers "no such table")
        return { deleted: true };
    }

    // ---- WebSockets (hibernation API: an idle table costs nothing) -------------------------------------------------------------------------
    private async openSocket(request: Request, url: URL): Promise<Response> {
        if (request.headers.get("Upgrade") !== "websocket") throw new HttpError(426, "a WebSocket is expected here");
        const g = this.game();
        if (url.searchParams.get("cast") === "1") {
            const pair = new WebSocketPair();
            this.ctx.acceptWebSocket(pair[1], ["caster"]);
            pair[1].serializeAttachment({ at: Date.now(), a: null, n: null, e: 0 } satisfies CastTag);
            await this.armAlarm(Date.now() + CAST_HELLO_MS);
            return new Response(null, { status: 101, webSocket: pair[0] });
        }
        if (url.searchParams.has("s")) throw new HttpError(400, "the seat token goes in the Sec-WebSocket-Protocol header, never in the URL");   // (security audit F7: URLs end up in logs)
        const offered = (request.headers.get("Sec-WebSocket-Protocol") || "").split(",").map((x) => x.trim()).filter(Boolean);
        const token = (offered.find((x) => x.startsWith(SEAT_PROTOCOL_PREFIX)) || "").slice(SEAT_PROTOCOL_PREFIX.length) || null;
        let role = "spectator";
        if (token) {
            const h = await sha256Hex(token);
            role = timingSafeEqual(h, g.seat_hash_0) ? "0" : timingSafeEqual(h, g.seat_hash_1) ? "1" : "";
            if (!role) throw new HttpError(403, "unknown seat token");
        }
        const pair = new WebSocketPair();
        this.ctx.acceptWebSocket(pair[1], [role]);
        pair[1].send(this.hello(role));
        if (role !== "spectator" && this.casterNames().length) pair[1].send(this.castersMessage());
        const viewers = this.viewers();
        if (viewers.length) pair[1].send(this.viewersMessage(viewers));
        // (a browser fails the socket unless the answer names one of the protocols it offered: the page offers `arknova` next to the token)
        return new Response(null, { status: 101, webSocket: pair[0], headers: offered.includes(PROTOCOL) ? { "Sec-WebSocket-Protocol": PROTOCOL } : {} });
    }

    private hello(role: string): string {
        const g = this.game();
        if (role === "caster") return this.casterState(g);
        const row = this.sql.exec("SELECT version, payload FROM views WHERE role = ?", role).toArray()[0];
        return JSON.stringify(row ? { type: "state", version: row.version, status: g.status, ...JSON.parse(row.payload as string) } : { type: "waiting", status: g.status, names: [g.name_0, g.name_1] });
    }

    // The casters' state: both seat views as their players get them, without what only the player uses (`decision`, the options; `seat_state`, the redacted state of local moves; projection.caster_view on Cloud Run).
    // Nothing before the game starts (an Ark960 map is hidden until then; the page reads /api/cast/<id>/view).
    private casterState(g = this.game()): string {
        const rows = new Map(this.sql.exec("SELECT role, version, payload FROM views WHERE role IN ('0', '1')").toArray().map((r) => [r.role as string, r]));
        const r0 = rows.get("0"), r1 = rows.get("1");
        if (g.status === "waiting" || !r0 || !r1) return JSON.stringify({ type: "waiting", status: g.status, names: [g.name_0, g.name_1] });
        const p0 = JSON.parse(r0.payload as string), p1 = JSON.parse(r1.payload as string);
        const seat = (p: Record<string, unknown>) => { const { decision: _, seat_state: _s, ...rest } = p; return rest; };
        const reveal = casterReveal([p0, p1]);
        return JSON.stringify({ type: "state", version: r0.version, status: g.status, seats: { "0": seat(p0), "1": seat(p1) }, ...(reveal ? { reveal } : {}) });
    }

    private broadcast() {
        const g = this.game();
        const views = new Map<string, string>();
        for (const r of this.sql.exec("SELECT role, version, payload FROM views").toArray()) {
            views.set(r.role as string, JSON.stringify({ type: "state", version: r.version, status: g.status, ...JSON.parse(r.payload as string) }));
        }
        let caster: string | null = null;
        for (const ws of this.liveSockets()) {
            const role = this.ctx.getTags(ws)[0];
            const msg = role === "caster" ? (caster ??= this.casterState(g)) : views.get(role);      // (made only when a caster socket is open)
            if (msg) ws.send(msg);
        }
    }

    // ---- the casters' sockets ----------------------------------------------------------------------------------------------------------------
    // The sockets a message may go to: every seat and spectator socket, and the caster sockets with a valid ticket. A caster socket whose ticket has expired, or that has
    // shown none within CAST_HELLO_MS, is closed here, before anything is sent (security review S4).
    private liveSockets(): WebSocket[] {
        const now = Date.now(), out: WebSocket[] = [];
        let closed = false;
        for (const ws of this.ctx.getWebSockets()) {
            if (this.ctx.getTags(ws)[0] !== "caster") { out.push(ws); continue; }
            const t = ws.deserializeAttachment() as CastTag | null;
            if (t?.a && t.e * 1000 > now) out.push(ws);
            else if (!t || t.a || now - t.at >= CAST_HELLO_MS) { try { ws.close(4001, t?.a ? "the ticket has expired" : "no ticket"); } catch { /* gone */ } closed = closed || !!t?.a; }
        }
        if (closed) this.sendCasters(out);
        return out;
    }

    private casterNames(except?: WebSocket): string[] {
        const now = Date.now(), seen = new Map<string, string>();
        for (const ws of this.ctx.getWebSockets("caster")) {
            if (ws === except) continue;
            const t = ws.deserializeAttachment() as CastTag | null;
            if (t?.a && t.n && t.e * 1000 > now) seen.set(t.a, t.n);               // (two tabs of one caster count once)
        }
        return [...seen.values()].sort();
    }

    // The seats a caster with a valid ticket follows the cursor of: [seat 0, seat 1].
    private watched(except?: WebSocket): boolean[] {
        const now = Date.now(), out = [false, false];
        for (const ws of this.ctx.getWebSockets("caster")) {
            if (ws === except) continue;
            const t = ws.deserializeAttachment() as CastTag | null;
            if (t?.a && t.e * 1000 > now && (t.w === "0" || t.w === "1")) out[Number(t.w)] = true;
        }
        return out;
    }

    private castersMessage(except?: WebSocket): string {
        return JSON.stringify({ type: "casters", names: this.casterNames(except), watch: this.watched(except) });
    }

    private sendCasters(to?: WebSocket[], except?: WebSocket) {
        const msg = this.castersMessage(except);
        for (const ws of to ?? this.liveSockets()) {
            if (ws === except || this.ctx.getTags(ws)[0] === "spectator") continue;  // (the spectators are not told who casts)
            try { ws.send(msg); } catch { /* closing */ }
        }
    }

    private async castTicket(ws: WebSocket, ticket: unknown, watch: unknown) {
        const t = ws.deserializeAttachment() as CastTag;
        const g = this.game();
        if (FINAL_STATUSES.includes(g.status)) { ws.close(4004, "the table has ended"); return; }
        const who = await verifyCastTicket(this.env.INTERNAL_SECRET, ticket, String(JSON.parse(g.config).game_id ?? ""));
        if (!who || (t.a && t.a !== who.id)) { ws.close(4003, "not a valid cast ticket"); this.sendCasters(undefined, ws); return; }
        const first = !t.a, w = watchOf(watch, t.w);
        ws.serializeAttachment({ ...t, a: who.id, n: who.name, e: who.exp, w } satisfies CastTag);
        await this.armAlarm(who.exp * 1000 + 1000);
        if (first) { ws.send(this.hello("caster")); ws.send(this.viewersMessage()); }
        if (first || w !== (t.w ?? null)) this.sendCasters();
    }

    // {type: "watch", seat}: the caster now follows that seat's cursor (null: none). The seats hear of it only when what is followed changes.
    private castWatch(ws: WebSocket, seat: unknown) {
        const t = ws.deserializeAttachment() as CastTag | null;
        if (!t?.a || t.e * 1000 <= Date.now()) return;
        const w = watchOf(seat, null), before = this.watched().join();
        ws.serializeAttachment({ ...t, w } satisfies CastTag);
        if (this.watched().join() !== before) this.sendCasters();
    }

    private castRevoke(body: any) {
        if (typeof body?.account !== "string") throw new HttpError(422, "send {account}");
        let n = 0;
        for (const ws of this.ctx.getWebSockets("caster")) {
            const t = ws.deserializeAttachment() as CastTag | null;
            if (t?.a === body.account) { try { ws.close(4003, "the caster view was taken back"); } catch { /* gone */ } n++; }
        }
        if (n) this.sendCasters();
        return { closed: n };
    }

    // ---- the spectators ------------------------------------------------------------------------------------------------------------------------
    private mutedKeys(): Set<string> { return new Set(this.sql.exec("SELECT key FROM muted ORDER BY at").toArray().map((r) => r.key as string)); }

    // Who watches now: one line per account or guest (two tabs count once), the accounts first. The players themselves (a second tab without the seat token) are not spectators.
    private viewers(except?: WebSocket): { id: string; name: string; guest: boolean; muted: boolean }[] {
        const row = this.sql.exec("SELECT config FROM game WHERE id = 1").toArray()[0];
        if (!row) return [];
        const cfg = JSON.parse(row.config as string), players = [cfg.account_0, cfg.account_1].filter(Boolean).map((a) => "a:" + a);
        const muted = this.mutedKeys(), seen = new Map<string, string>();
        for (const ws of this.ctx.getWebSockets("spectator")) {
            const t = ws === except ? null : (ws.deserializeAttachment() as SpecTag | null);
            if (t?.k && !players.includes(t.k)) seen.set(t.k, t.n);
        }
        return [...seen].map(([id, name]) => ({ id, name, guest: id.startsWith("g:"), muted: muted.has(id) }))
            .sort((a, b) => Number(a.guest) - Number(b.guest) || a.name.localeCompare(b.name));
    }

    private viewersMessage(list = this.viewers()): string {
        return JSON.stringify({ type: "viewers", total: list.length, list: list.slice(0, SPEC_LIST) });
    }

    private sendViewers(except?: WebSocket) {
        const msg = this.viewersMessage(this.viewers(except));
        for (const ws of this.liveSockets()) { if (ws !== except) { try { ws.send(msg); } catch { /* closing */ } } }
    }

    private async spectatorIs(ws: WebSocket, m: any) {
        const said = (ws.deserializeAttachment() as SpecTag | null)?.c ?? 0;
        if (said >= SPEC_SAYS) return;
        const visitor = typeof m.visitor === "string" && /^[a-z0-9]{16,40}$/.test(m.visitor) ? m.visitor : null;
        const hash = visitor ? await sha256Hex("guest|" + visitor) : null, guest = hash ? "g:" + hash.slice(0, 12) : null;
        const who = await verifyTicket(this.env.INTERNAL_SECRET, typeof m.ticket === "string" ? m.ticket : null);
        const key = who ? "a:" + who.id : guest;
        const before = ws.deserializeAttachment() as SpecTag | null;            // (read again: the checks above waited)
        if (!key || !SPEC_KEY.test(key)) return;
        const name = who ? who.name.slice(0, 40) : "Guest " + (10000 + (parseInt(hash!.slice(0, 8), 16) % 90000));
        ws.serializeAttachment({ k: key, n: name, c: (before?.c ?? 0) + 1 } satisfies SpecTag);
        if (who && guest && this.mutedKeys().has(guest)) {                      // (a muted guest who logs in stays muted)
            this.sql.exec("INSERT OR IGNORE INTO muted (key, at) VALUES (?, ?)", key, Date.now());
            this.sql.exec("DELETE FROM muted WHERE key = ?", guest);
        }
        if (before?.k !== key || before?.n !== name) this.sendViewers();
    }

    private mute(body: any) {
        const g = this.game();
        if (typeof body?.key !== "string" || !SPEC_KEY.test(body.key) || typeof body.muted !== "boolean") throw new HttpError(422, "send {key, muted}");
        if (FINAL_STATUSES.includes(g.status)) throw new HttpError(409, "the table has ended", { status_now: g.status });
        if (!body.muted) this.sql.exec("DELETE FROM muted WHERE key = ?", body.key);
        else {
            if (this.mutedKeys().size >= MUTED_MAX) throw new HttpError(422, "too many muted spectators");
            this.sql.exec("INSERT OR IGNORE INTO muted (key, at) VALUES (?, ?)", body.key, Date.now());
        }
        this.sendViewers();
        return { ok: true };
    }

    private async armAlarm(at: number) {
        const now = await this.ctx.storage.getAlarm();
        if (now === null || now > at) await this.ctx.storage.setAlarm(at);
    }

    // The sweep: closes the caster sockets without a ticket after CAST_HELLO_MS and those whose ticket expired, then waits for the next one that can lapse.
    async alarm(): Promise<void> {
        this.liveSockets();
        let next = Infinity;
        for (const ws of this.ctx.getWebSockets("caster")) {
            const t = ws.deserializeAttachment() as CastTag | null;
            if (t) next = Math.min(next, t.a ? t.e * 1000 + 1000 : t.at + CAST_HELLO_MS);
        }
        if (next !== Infinity) await this.ctx.storage.setAlarm(Math.max(next, Date.now() + 100));
    }

    private broadcastStatus() {
        const g = this.game();
        const msg = JSON.stringify({ type: "status", status: g.status, end_reason: g.end_reason });
        for (const ws of this.liveSockets()) ws.send(msg);
    }

    private broadcastLobby() {
        const g = this.game();
        const msg = JSON.stringify({ type: "lobby", names: [g.name_0, g.name_1], status: g.status });
        for (const ws of this.liveSockets()) ws.send(msg);
    }

    async webSocketMessage(ws: WebSocket, message: string | ArrayBuffer): Promise<void> {
        if (message === "ping") { ws.send("pong"); return; }                     // (normally answered by the auto response without waking the object)
        const role = this.ctx.getTags(ws)[0];
        if (typeof message !== "string") return;
        if (role === "0" || role === "1") { if (message.length <= CURSOR_BYTES) this.cursor(role, message); return; }
        if (message.length > 2000) return;
        let msg: any;
        try { msg = JSON.parse(message); } catch { return; }
        if (role === "spectator") { if (msg?.type === "iam") await this.spectatorIs(ws, msg); return; }     // (a spectator sends nothing else)
        if (msg?.type === "ticket") await this.castTicket(ws, msg.ticket, msg.watch);
        else if (msg?.type === "watch") this.castWatch(ws, msg.seat);
    }

    private cursor(seat: string, message: string) {
        const now = Date.now(), to: WebSocket[] = [];
        for (const ws of this.ctx.getWebSockets("caster")) {                  // (only the casters with a valid ticket that follow this seat: never the other seat, never a spectator)
            const t = ws.deserializeAttachment() as CastTag | null;
            if (t?.a && t.e * 1000 > now && t.w === seat) to.push(ws);
        }
        if (!to.length || !cursorAllowed(this.cursorRate, seat, now)) return;    // (nobody follows it: dropped before it is read)
        let m: unknown;
        try { m = JSON.parse(message); } catch { return; }
        const c = checkCursor(m);
        if (!c) return;
        const msg = JSON.stringify({ type: "cursor", seat: Number(seat), ...c });
        for (const ws of to) { try { ws.send(msg); } catch { /* closing */ } }
    }

    webSocketClose(ws: WebSocket, code: number): void {
        try { ws.close(code, "bye"); } catch { /* already closed */ }
        if (this.ctx.getTags(ws)[0] === "caster" && (ws.deserializeAttachment() as CastTag | null)?.a) this.sendCasters(undefined, ws);
        if (this.ctx.getTags(ws)[0] === "spectator" && (ws.deserializeAttachment() as SpecTag | null)?.k) this.sendViewers(ws);
    }
}
