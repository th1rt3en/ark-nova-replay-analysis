// The Worker: the front door of live.<domain> (docs/live_game_plan.md, 3 and 3.5).
//   /ws/E12 (subprotocols arknova, seat.<token>) -> the Table Durable Object of E12 (WebSocket)
//   /internal/table/E12/<route>       -> the same object's internal routes, only with a valid signature of Cloud Run
//   /internal/counter/<next|ensure>   -> the id counter, same rule
//   /lobbies-ws?ticket=<ticket>       -> the Lobbies Durable Object's WebSocket (pushes; the ticket is made by Cloud Run, see auth.ts verifyTicket)
//   /internal/lobbies/<op>            -> the lobbies of the custom games (the Lobbies Durable Object), same rule
//   /internal/chat/<L12|E7|TS12>/<post|list|seal|who> -> the chat of a lobby or a table (the Chat Durable Object of the room), same rule
//   /internal/store/<op>              -> the accounts and mini game tables in D1 (src/store.ts), same signature rule
//   /internal/mail/send               -> one account email (confirmation, password reset), sent with the send_email binding (src/mail.ts), same signature rule
//   /presence                         -> a page's anonymous heartbeat (the Presence Durable Object, src/presence.ts); Cloud Run is not involved
//   /presence/view                    -> a replay page was opened (table, players), for the statistics page
//   /internal/presence/online         -> the count now and its history, signed by Cloud Run
//   /internal/presence/stats|import   -> the replays watched (web/site-stats.html) / the backfill from Cloud Run's request logs, signed
//   /api/*                            -> Cloud Run
import { verify, verifyTicket } from "./auth";
export { Table } from "./table";
export { Counter } from "./counter";
export { Lobbies } from "./lobbies";
export { Chat } from "./chat";
export { Presence } from "./presence";
import { runStoreOp } from "./store";
import { sendMail } from "./mail";
import { rollover, tick, HOURLY } from "./cron";

const TABLE_ID = /^(E\d{1,9}|p\d{6}\d{4,})$/;                    // E12 (the first tables) or p2612200001 (day + number of the day)
const json = (data: unknown, status = 200): Response => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });

/** An internal call from Cloud Run may come gzipped (src/ark_nova/workerhttp.py: a body over 1 KB, e.g. a live move's step and views): a body that starts with the gzip
 *  magic bytes is unpacked here, before the signature (made over the plain body) is checked and the request is passed on. Plain bodies pass as they are. */
export async function unpackInternal(request: Request): Promise<Request> {
    if (request.method === "GET" || request.method === "HEAD" || request.body === null) return request;
    const buf = new Uint8Array(await request.arrayBuffer());
    let body: ArrayBuffer | Uint8Array = buf;
    if (buf.length >= 2 && buf[0] === 0x1f && buf[1] === 0x8b) {
        body = await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
    }
    const headers = new Headers(request.headers);
    headers.delete("Content-Encoding");
    headers.delete("Content-Length");
    return new Request(request.url, { method: request.method, headers, body });
}

export default {
    async fetch(request: Request, env: Env): Promise<Response> {
        const url = new URL(request.url);
        const path = url.pathname;
        if (path.startsWith("/internal/")) request = await unpackInternal(request);

        if (path === "/healthz") return json({ ok: true });

        if (path === "/presence") {                                    // the heartbeat of a page: the body is text/plain JSON { id, page } (no preflight), the answer is not read
            const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type" };
            if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
            if (request.method !== "POST") return new Response(null, { status: 405, headers: cors });
            const text = await readLimited(request, 400);          // (at most 400 bytes are read: a bigger body is cut there, the rest is never buffered)
            const res = await env.PRESENCE.get(env.PRESENCE.idFromName("presence")).fetch(new Request(new URL("/beat", request.url), { method: "POST", body: text }));
            return new Response(null, { status: res.ok ? 204 : res.status, headers: cors });
        }
        if (path === "/presence/view") {                               // a replay page was opened: text/plain JSON { id, table, names } (no preflight), the answer is not read
            const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type" };
            if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
            if (request.method !== "POST") return new Response(null, { status: 405, headers: cors });
            const text = (await request.text()).slice(0, 600);
            const res = await env.PRESENCE.get(env.PRESENCE.idFromName("presence")).fetch(new Request(new URL("/view", request.url), { method: "POST", body: text }));
            return new Response(null, { status: res.ok ? 204 : res.status, headers: cors });
        }
        const pm = /^\/internal\/presence\/(online|stats|import)$/.exec(path);
        if (pm) {
            if (request.method !== "POST") return json({ status: "error", message: "wrong method" }, 405);
            if (!(await verify(env.INTERNAL_SECRET, request, path))) return json({ status: "error", message: "forbidden" }, 403);
            return env.PRESENCE.get(env.PRESENCE.idFromName("presence")).fetch(rewrite(request, "/" + pm[1], ""));
        }

        let m = /^\/ws\/([^/]+)$/.exec(path);
        if (m) {
            if (!TABLE_ID.test(m[1])) return json({ status: "error", message: "no such table" }, 404);
            if (request.headers.get("Upgrade") !== "websocket") return json({ status: "error", message: "a WebSocket is expected here" }, 426);
            return env.TABLE.get(env.TABLE.idFromName(m[1])).fetch(rewrite(request, "/ws", url.search));
        }

        if (path === "/lobbies-ws") {                                  // the socket of a page: lobbies, invitations and chat messages are pushed to it (src/lobbies.ts)
            if (request.headers.get("Upgrade") !== "websocket") return json({ status: "error", message: "a WebSocket is expected here" }, 426);
            const who = await verifyTicket(env.INTERNAL_SECRET, url.searchParams.get("ticket"));
            const qs = new URLSearchParams(who ? { a: who.id, n: who.name } : {}).toString();
            return env.LOBBIES.get(env.LOBBIES.idFromName("lobbies")).fetch(rewrite(request, "/ws", qs ? "?" + qs : ""));
        }

        m = /^\/internal\/table\/([^/]+)(\/.+)$/.exec(path);
        if (m) {
            if (!(await verify(env.INTERNAL_SECRET, request, path))) return json({ status: "error", message: "forbidden" }, 403);
            if (!TABLE_ID.test(m[1])) return json({ status: "error", message: "no such table" }, 404);
            return env.TABLE.get(env.TABLE.idFromName(m[1])).fetch(rewrite(request, m[2], url.search));
        }

        m = /^\/internal\/counter\/(next|ensure)$/.exec(path);
        if (m) {
            if (!(await verify(env.INTERNAL_SECRET, request, path))) return json({ status: "error", message: "forbidden" }, 403);
            const counter = env.COUNTER.get(env.COUNTER.idFromName("counter"));
            if (m[1] === "next" && request.method === "POST") {
                const day = ((await request.json<{ day?: string }>().catch(() => ({}) as { day?: string })).day ?? "").toString();
                if (day === "") return json({ n: await counter.next() });
                if (!/^\d{6}$/.test(day)) return json({ status: "error", message: "send {day: YYMMDD}" }, 422);
                return json({ n: await counter.nextOfDay(day) });
            }
            if (m[1] === "ensure" && request.method === "POST") {
                const n = Number((await request.json<{ n?: number }>().catch(() => ({}) as { n?: number })).n);
                if (!Number.isInteger(n) || n < 0) return json({ status: "error", message: "send {n}" }, 422);
                return json({ n: await counter.ensureAtLeast(n) });
            }
            return json({ status: "error", message: "wrong method" }, 405);
        }

        m = /^\/internal\/lobbies\/([a-z_]+)$/.exec(path);             // the lobbies of the custom games: one Durable Object (src/lobbies.ts)
        if (m) {
            if (request.method !== "POST") return json({ status: "error", message: "wrong method" }, 405);
            if (!(await verify(env.INTERNAL_SECRET, request, path))) return json({ status: "error", message: "forbidden" }, 403);
            return env.LOBBIES.get(env.LOBBIES.idFromName("lobbies")).fetch(rewrite(request, "/" + m[1], ""));
        }

        m = /^\/internal\/chat\/((?:E|L|TS)\d{1,9}|p\d{10,})\/(post|list|seal|who)$/.exec(path);          // the chat of a lobby or a table: one Durable Object per room (src/chat.ts)
        if (m) {
            if (request.method !== "POST") return json({ status: "error", message: "wrong method" }, 405);
            if (!(await verify(env.INTERNAL_SECRET, request, path))) return json({ status: "error", message: "forbidden" }, 403);
            return env.CHAT.get(env.CHAT.idFromName(m[1])).fetch(rewrite(request, "/" + m[2], ""));
        }

        m = /^\/internal\/store\/([a-z_.]+)$/.exec(path);
        if (m) {
            if (request.method !== "POST") return json({ status: "error", message: "wrong method" }, 405);
            if (!(await verify(env.INTERNAL_SECRET, request, path))) return json({ status: "error", message: "forbidden" }, 403);
            const args = await request.json<Record<string, unknown>>().catch(() => null);
            if (args === null || typeof args !== "object") return json({ status: "error", message: "send a JSON object" }, 422);
            return runStoreOp(env.DB, m[1], args);
        }

        if (path === "/internal/mail/send") {
            if (request.method !== "POST") return json({ status: "error", message: "wrong method" }, 405);
            if (!(await verify(env.INTERNAL_SECRET, request, path))) return json({ status: "error", message: "forbidden" }, 403);
            return sendMail(env.EMAIL, await request.json().catch(() => null));
        }

        if (path.startsWith("/api/")) {
            if (!env.CLOUD_RUN_URL) return json({ status: "error", message: "the API is not configured" }, 502);
            return fetch(new Request(env.CLOUD_RUN_URL.replace(/\/$/, "") + path + url.search, request));
        }

        return json({ status: "error", message: "not found" }, 404);
    },
    // 00:00 UTC (and a backstop at 00:10): the daily puzzles of the mini games, created by Cloud Run; every hour (where the config has HOURLY): the tournament reminders
    async scheduled(event: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
        ctx.waitUntil(event.cron === HOURLY ? tick(env) : rollover(env));
    },
} satisfies ExportedHandler<Env>;

function rewrite(request: Request, path: string, search: string): Request {
    const u = new URL(request.url);
    u.pathname = path;
    u.search = search;
    return new Request(u, request);
}

/** The start of a request body, at most `limit` bytes, read from its stream: what comes after is not read into memory (the stream is cancelled). */
async function readLimited(request: Request, limit: number): Promise<string> {
    if (!request.body) return "";
    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    while (size < limit) {
        const { done, value } = await reader.read();
        if (done || !value) break;
        chunks.push(value.subarray(0, limit - size));
        size += Math.min(value.byteLength, limit - size);
    }
    reader.cancel().catch(() => {});
    const out = new Uint8Array(size);
    let at = 0;
    for (const c of chunks) { out.set(c, at); at += c.byteLength; }
    return new TextDecoder().decode(out);
}
