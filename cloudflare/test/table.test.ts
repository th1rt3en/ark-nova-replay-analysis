import { env, exports } from "cloudflare:workers";
import { describe, expect, it } from "vitest";
import { hmacHex, sha256Hex, sign } from "../src/auth";
import { checkCursor, cursorAllowed } from "../src/table";

// A socket as the page opens it: "?s=<token>" in a test becomes the subprotocols `arknova, seat.<token>` (the token is never in the URL: security audit F7).
const wsInit = (q: string): [string, RequestInit] => {
    const tok = /^\?s=(.*)$/.exec(q);
    return tok ? ["http://table/ws", { headers: { Upgrade: "websocket", "Sec-WebSocket-Protocol": "arknova, seat." + tok[1] } }] : ["http://table/ws" + q, { headers: { Upgrade: "websocket" } }];
};

let counter = 0;
const newTable = () => env.TABLE.get(env.TABLE.idFromName("T" + ++counter + "-" + Math.random()));
const call = async (stub: DurableObjectStub, method: string, path: string, body?: unknown) => {
    const res = await stub.fetch("http://table" + path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
    return { status: res.status, body: (await res.json()) as any };
};
const views = (n: number) => ({ "0": { view: { for: 0, n }, decision: { n }, seat_state: { n } }, "1": { view: { for: 1, n } }, spectator: { view: { for: "spectator", n } } });
const move = (expected: number, id: string, extra: Record<string, unknown> = {}) => ({ expected_version: expected, request_id: id, action: { kind: "x", n: expected + 1 }, step: { label: "step " + (expected + 1) }, views: views(expected + 1), ...extra });

async function created(token0 = "tok0", token1 = "tok1") {
    const stub = newTable();
    const r = await call(stub, "POST", "/init", { config: { seed: 7, maps: ["1", "2"] }, engine_version: "1.0.0", seats: [{ token_hash: await sha256Hex(token0) }, { token_hash: await sha256Hex(token1) }], views: views(0) });
    expect(r.status).toBe(200);
    return stub;
}

describe("the Table Durable Object", () => {
    it("is created once and answers its state", async () => {
        const stub = await created();
        expect((await call(stub, "POST", "/init", { config: {}, engine_version: "1", seats: [{ token_hash: "a" }, { token_hash: "b" }] })).status).toBe(409);
        const s = await call(stub, "GET", "/state");
        expect(s.body).toMatchObject({ version: 0, status: "waiting", engine_version: "1.0.0", config: { seed: 7 }, snapshot: null, actions: [] });
        expect((await call(newTable(), "GET", "/state")).status).toBe(404);
        expect((await call(await created(), "POST", "/init", { config: {} })).status).toBe(409);
    });

    it("appends moves in order and refuses a stale version", async () => {
        const stub = await created();
        expect((await call(stub, "POST", "/append", move(0, "r1"))).body.version).toBe(1);
        expect((await call(stub, "POST", "/append", move(1, "r2"))).body.version).toBe(2);
        const stale = await call(stub, "POST", "/append", move(1, "r3"));
        expect(stale.status).toBe(409);
        expect(stale.body.current_version).toBe(2);
        const s = (await call(stub, "GET", "/state")).body;
        expect(s.version).toBe(2);
        expect(s.actions.map((a: any) => a.n)).toEqual([1, 2]);
    });

    it("completes its config on request", async () => {
        const stub = await created();
        expect((await call(stub, "POST", "/config", { patch: { maps: ["3", "4"] } })).status).toBe(200);
        expect((await call(stub, "GET", "/state")).body.config).toEqual({ seed: 7, maps: ["3", "4"] });
        expect((await call(stub, "POST", "/config", {})).status).toBe(422);
    });

    it("merges a config patch sent with a move (the clocks), and a retried move changes nothing", async () => {
        const stub = await created();
        expect((await call(stub, "POST", "/append", move(0, "c1", { config_patch: { clock: { ms: [100, 200] } } }))).body.version).toBe(1);
        expect((await call(stub, "GET", "/state")).body.config).toEqual({ seed: 7, maps: ["1", "2"], clock: { ms: [100, 200] } });
        await call(stub, "POST", "/append", move(0, "c1", { config_patch: { clock: { ms: [1, 2] } } }));
        expect((await call(stub, "GET", "/state")).body.config.clock).toEqual({ ms: [100, 200] });
    });

    it("repeats the stored answer for a request id it already has", async () => {
        const stub = await created();
        await call(stub, "POST", "/append", move(0, "same"));
        const again = await call(stub, "POST", "/append", move(0, "same"));
        expect(again.status).toBe(200);
        expect(again.body).toMatchObject({ version: 1, duplicate: true });
        expect((await call(stub, "GET", "/state")).body.version).toBe(1);
        expect((await call(stub, "GET", "/request?id=same")).body.version).toBe(1);
        expect((await call(stub, "GET", "/request?id=other")).status).toBe(404);
    });

    it("lets exactly one of two simultaneous moves on the same version in", async () => {
        const stub = await created();
        const results = await Promise.all([call(stub, "POST", "/append", move(0, "a")), call(stub, "POST", "/append", move(0, "b"))]);
        expect(results.map((r) => r.status).sort()).toEqual([200, 409]);
        expect((await call(stub, "GET", "/state")).body.version).toBe(1);
    });

    it("keeps the latest view of each seat and the snapshot, and state returns only the actions since the snapshot", async () => {
        const stub = await created();
        await call(stub, "POST", "/append", move(0, "r1"));
        await call(stub, "POST", "/append", move(1, "r2", { snapshot: { state: { s: 2 } } }));
        await call(stub, "POST", "/append", move(2, "r3"));
        expect((await call(stub, "GET", "/view?seat=1")).body).toMatchObject({ version: 3, view: { for: 1, n: 3 } });
        expect((await call(stub, "GET", "/view?seat=0")).body.decision).toEqual({ n: 3 });
        expect((await call(stub, "GET", "/view?seat=spectator")).body.view.for).toBe("spectator");
        const s = (await call(stub, "GET", "/state")).body;
        expect(s.snapshot).toEqual({ version: 2, state: { s: 2 } });
        expect(s.actions.map((a: any) => a.n)).toEqual([3]);
    });

    it("pushes to each socket its own view only, and refuses an unknown token", async () => {
        const stub = await created("seat-zero", "seat-one");
        const open = async (q: string) => {
            const res = await stub.fetch(...wsInit(q));
            if (res.status !== 101) return { status: res.status, ws: null, inbox: [] as any[] };
            const ws = res.webSocket!;
            const inbox: any[] = [];
            ws.accept();
            ws.addEventListener("message", (e: MessageEvent) => { inbox.push(JSON.parse(e.data as string)); });
            return { status: 101, ws, inbox };
        };
        const a = await open("?s=seat-zero"), b = await open("?s=seat-one"), spectator = await open(""), bad = await open("?s=nope");
        expect(bad.status).toBe(403);
        await call(stub, "POST", "/append", move(0, "r1"));
        await new Promise((r) => setTimeout(r, 50));
        expect(a.inbox.at(-1)).toMatchObject({ type: "state", version: 1, view: { for: 0 }, decision: { n: 1 } });
        expect(b.inbox.at(-1)).toMatchObject({ type: "state", version: 1, view: { for: 1 } });
        expect(spectator.inbox.at(-1)).toMatchObject({ type: "state", view: { for: "spectator" } });
        expect(a.inbox.at(-1).view.for).not.toBe(1);
        const late = await open("?s=seat-one");                                   // a returning browser gets the latest view of its seat at once
        await new Promise((r) => setTimeout(r, 50));
        expect(late.inbox[0]).toMatchObject({ type: "state", version: 1, view: { for: 1 } });
    });

    it("an admin's rewind deletes the moves after a version, stores the new position and engine, and tells every socket (docs/admin_games_plan.md)", async () => {
        const stub = await created("seat-zero", "seat-one");
        for (let v = 0; v < 5; v++) await call(stub, "POST", "/append", move(v, "r" + v, v === 2 ? { snapshot: { state: { s: 3 } } } : {}));
        const res = await stub.fetch(...wsInit("?s=seat-zero"));
        const ws = res.webSocket!, inbox: any[] = [];
        ws.accept();
        ws.addEventListener("message", (e: MessageEvent) => { inbox.push(JSON.parse(e.data as string)); });
        expect((await call(stub, "POST", "/rewind", { to_version: 6, snapshot: { state: {} } })).status).toBe(422);
        expect((await call(stub, "POST", "/rewind", { to_version: 2 })).status).toBe(422);
        const r = await call(stub, "POST", "/rewind", { to_version: 2, snapshot: { state: { s: "two" } }, views: views(2), engine_version: "2.0.0", message: { type: "admin", what: "rewind", reload: true } });
        expect(r.body).toEqual({ version: 2, removed: 3 });
        const s = (await call(stub, "GET", "/state")).body;
        expect([s.version, s.engine_version, s.snapshot, s.actions]).toEqual([2, "2.0.0", { version: 2, state: { s: "two" } }, []]);
        const rec = (await call(stub, "GET", "/record")).body;
        expect([rec.actions.map((a: any) => a.n), rec.steps.map((x: any) => x.n)]).toEqual([[1, 2], [1, 2]]);
        expect((await call(stub, "GET", "/request?id=r3")).status).toBe(404);              // (a request id of a deleted move is forgotten)
        expect((await call(stub, "GET", "/view?seat=0")).body.version).toBe(2);
        expect((await call(stub, "POST", "/append", move(2, "again"))).body.version).toBe(3);   // (play goes on from version 2)
        expect((await call(stub, "POST", "/notify", { message: { type: "admin", what: "pause" } })).status).toBe(200);
        expect((await call(stub, "POST", "/notify", {})).status).toBe(422);
        await new Promise((r) => setTimeout(r, 50));
        expect(inbox.filter((m) => m.type === "admin").map((m) => m.what)).toEqual(["rewind", "pause"]);
    });

    it("takes the seat token from the WebSocket subprotocols, never from the URL (security audit F7)", async () => {
        const stub = await created("seat-zero", "seat-one");
        expect((await stub.fetch("http://table/ws?s=seat-zero", { headers: { Upgrade: "websocket" } })).status).toBe(400);
        const res = await stub.fetch(...wsInit("?s=seat-zero"));
        expect(res.status).toBe(101);
        expect(res.headers.get("Sec-WebSocket-Protocol")).toBe("arknova");
        const ws = res.webSocket!, inbox: any[] = [];
        ws.accept();
        ws.addEventListener("message", (e: MessageEvent) => { inbox.push(JSON.parse(e.data as string)); });
        await new Promise((r) => setTimeout(r, 20));
        expect(inbox[0].type).toBe("state");
        expect((await stub.fetch("http://table/ws", { headers: { Upgrade: "websocket", "Sec-WebSocket-Protocol": "arknova, seat.nope" } })).status).toBe(403);
    });

    it("pushes a proposal to abandon to every socket", async () => {
        const stub = await created("seat-zero", "seat-one");
        const res = await stub.fetch(...wsInit("?s=seat-one"));
        const ws = res.webSocket!;
        const inbox: any[] = [];
        ws.accept();
        ws.addEventListener("message", (e: MessageEvent) => { inbox.push(JSON.parse(e.data as string)); });
        await call(stub, "POST", "/config", { patch: { abandon: { proposal: { by: 0, at: 5 }, cooldown: { "1": 99 } } } });
        await new Promise((r) => setTimeout(r, 50));
        expect(inbox.at(-1)).toMatchObject({ type: "abandon", proposal: { by: 0, at: 5 }, cooldown: { "1": 99 } });
        expect((await call(stub, "GET", "/state")).body.config.abandon.proposal.by).toBe(0);
    });

    it("stops taking moves once the table has ended, and forgets everything when finalized", async () => {
        const stub = await created();
        await call(stub, "POST", "/append", move(0, "r1"));
        expect((await call(stub, "POST", "/seat", { seat: 0, name: "Ann" })).body.names).toEqual(["Ann", null]);
        expect((await call(stub, "POST", "/status", { status: "conceded", end_reason: "Ann conceded", registry_event: { status: "conceded" } })).status).toBe(200);
        const late = await call(stub, "POST", "/append", move(1, "r2"));
        expect(late.status).toBe(409);
        expect(late.body.status_now).toBe("conceded");
        const rec = (await call(stub, "GET", "/record")).body;
        expect(rec.game).toMatchObject({ status: "conceded", end_reason: "Ann conceded", version: 1, names: ["Ann", null] });
        expect(rec.actions).toHaveLength(1);
        expect(rec.steps[0].step.label).toBe("step 1");
        expect((await call(stub, "GET", "/record?since=1")).body).toMatchObject({ actions: [], steps: [] });     // (the casters' log reads only the steps it lacks)
        expect((await call(stub, "GET", "/record?since=0")).body.steps).toHaveLength(1);
        const reg = (await call(stub, "GET", "/registry")).body.events;
        expect(reg).toHaveLength(1);
        await call(stub, "POST", "/registry/ack", { up_to_seq: reg[0].seq });
        expect((await call(stub, "GET", "/registry")).body.events).toHaveLength(0);
        expect((await call(stub, "POST", "/finalize", {})).body.deleted).toBe(true);
        expect((await call(stub, "GET", "/state")).status).toBe(404);
    });
});

describe("the spectators of a table", () => {
    const open = async (stub: DurableObjectStub, q = "") => {
        const res = await stub.fetch(...wsInit(q)), ws = res.webSocket!, inbox: any[] = [];
        ws.addEventListener("message", (e) => inbox.push(JSON.parse(e.data as string)));
        ws.accept();
        return { ws, seen: () => inbox.filter((m) => m.type === "viewers").at(-1) };
    };
    const ticket = async (a: string, n: string) => {
        const p = btoa(JSON.stringify({ a, n, e: Math.floor(Date.now() / 1000) + 60 })).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
        return p + "." + (await hmacHex(env.INTERNAL_SECRET, "lobbyws|" + p));
    };
    const until = async (ok: () => boolean) => { for (let i = 0; i < 100 && !ok(); i++) await new Promise((r) => setTimeout(r, 10)); expect(ok()).toBe(true); };
    const names = (s: { seen: () => any }) => (s.seen()?.list ?? []).map((v: any) => v.name);

    it("lists accounts by name and people without one as guests, once each, and never the players", async () => {
        const stub = await created("seat-zero");
        await call(stub, "POST", "/config", { patch: { account_0: "77" } });
        const player = await open(stub, "?s=seat-zero"), a = await open(stub), b = await open(stub), tab = await open(stub), self = await open(stub), silent = await open(stub);
        a.ws.send(JSON.stringify({ type: "iam", visitor: "a".repeat(18), ticket: await ticket("P5", "Carol") }));
        await until(() => names(player).length === 1);
        b.ws.send(JSON.stringify({ type: "iam", visitor: "b".repeat(18), ticket: "forged.ticket" }));
        tab.ws.send(JSON.stringify({ type: "iam", visitor: "b".repeat(18) }));
        self.ws.send(JSON.stringify({ type: "iam", visitor: "c".repeat(18), ticket: await ticket("77", "Player One") }));
        await until(() => names(player).length === 2 && names(silent).length === 2);
        const list = player.seen().list;
        expect(list[0]).toEqual({ id: "a:P5", name: "Carol", guest: false, muted: false });
        expect(list[1].name).toMatch(/^Guest \d{5}$/);
        expect(list[1]).toMatchObject({ guest: true, muted: false });
        expect(JSON.stringify(list)).not.toContain("b".repeat(18));                    // (the visitor id itself is nobody's business)
        const late = await open(stub, "?s=seat-zero");
        await until(() => names(late).length === 2);                                    // (who connects later gets the list at once)
        a.ws.close();
        await until(() => names(player).length === 1);
    });

    it("mutes and unmutes a spectator, tells everybody, and a muted guest who logs in stays muted", async () => {
        const stub = await created("seat-zero");
        const player = await open(stub, "?s=seat-zero"), g = await open(stub);
        g.ws.send(JSON.stringify({ type: "iam", visitor: "d".repeat(18) }));
        await until(() => names(player).length === 1);
        const id = player.seen().list[0].id;
        expect((await call(stub, "POST", "/mute", { key: id, muted: true })).status).toBe(200);
        await until(() => player.seen().list[0].muted === true && g.seen().list[0].muted === true);
        g.ws.send(JSON.stringify({ type: "iam", visitor: "d".repeat(18), ticket: await ticket("P6", "Dave") }));
        await until(() => names(player)[0] === "Dave");
        expect(player.seen().list).toEqual([{ id: "a:P6", name: "Dave", guest: false, muted: true }]);
        expect((await call(stub, "GET", "/state")).body.muted).toEqual(["a:P6"]);
        await call(stub, "POST", "/mute", { key: "a:P6", muted: false });
        await until(() => player.seen().list[0].muted === false);
        expect((await call(stub, "GET", "/state")).body.muted).toEqual([]);
        for (const bad of [{}, { key: "a:P6" }, { key: "seat0", muted: true }, { key: "a:'; DROP", muted: true }]) expect((await call(stub, "POST", "/mute", bad)).status).toBe(422);
    });
});

describe("the signature", () => {
    it("is the one the Python client computes (the same vector is asserted in tests/test_live.py)", async () => {
        const h = await sign("s", "POST", "/internal/table/E1/append", '{"a":1}', 1700000000);
        expect(h).toEqual({ "X-Timestamp": "1700000000", "X-Signature": "127f9b797948dc1a76c60629a7c43f434ad061a2b25c16751e55a55db223698a" });
    });
});

describe("the Worker", () => {
    const fetchWorker = (path: string, init?: RequestInit) => (exports as any).default.fetch(new Request("http://live" + path, init));
    const signed = async (method: string, path: string, body = "") => ({ method, body: body || undefined, headers: await sign("test-secret", method, path, body) });

    it("refuses internal calls without a valid signature and takes the ones with it", async () => {
        const path = "/internal/table/E1/state";
        expect((await fetchWorker(path)).status).toBe(403);
        expect((await fetchWorker(path, { headers: await sign("wrong", "GET", path, "") })).status).toBe(403);
        expect((await fetchWorker(path, { headers: await sign("test-secret", "GET", path, "", Math.floor(Date.now() / 1000) - 3600) })).status).toBe(403);
        expect((await fetchWorker(path, await signed("GET", path))).status).toBe(404);                // signed, but the table does not exist yet
        const init = JSON.stringify({ config: {}, engine_version: "1", seats: [{ token_hash: "a" }, { token_hash: "b" }] });
        expect((await fetchWorker("/internal/table/E1/init", await signed("POST", "/internal/table/E1/init", init))).status).toBe(200);
        expect((await (await fetchWorker(path, await signed("GET", path))).json()).version).toBe(0);
        const tampered = await signed("POST", "/internal/table/E1/append", "{}");
        expect((await fetchWorker("/internal/table/E1/append", { ...tampered, body: '{"x":1}' })).status).toBe(403);       // the body is part of the signature
    });

    it("takes a gzipped internal body (Cloud Run gzips the big ones) and checks the signature on the plain body", async () => {
        const gz = async (text: string) => new Uint8Array(await new Response(new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer());
        const init = JSON.stringify({ config: { pad: "x".repeat(3000) }, engine_version: "1", seats: [{ token_hash: "a" }, { token_hash: "b" }] });
        const path = "/internal/table/E901/init";
        const ok = await fetchWorker(path, { method: "POST", body: await gz(init), headers: await sign("test-secret", "POST", path, init) });
        expect(ok.status).toBe(200);
        const st = "/internal/table/E901/state";
        expect((await (await fetchWorker(st, await signed("GET", st))).json()).config.pad).toHaveLength(3000);
        const other = JSON.stringify({ config: {}, engine_version: "1", seats: [] });
        expect((await fetchWorker("/internal/table/E902/init", { method: "POST", body: await gz(other), headers: await sign("test-secret", "POST", "/internal/table/E902/init", init) })).status).toBe(403);
    });

    it("hands out strictly increasing table numbers, all different under concurrency", async () => {
        const next = async () => (await (await fetchWorker("/internal/counter/next", await signed("POST", "/internal/counter/next"))).json()).n as number;
        const first = await next();
        const many = await Promise.all(Array.from({ length: 20 }, next));
        expect(new Set(many).size).toBe(20);
        expect(Math.min(...many)).toBeGreaterThan(first);
        const ens = await fetchWorker("/internal/counter/ensure", await signed("POST", "/internal/counter/ensure", '{"n": 1000}'));
        expect((await ens.json()).n).toBe(1000);
        expect(await next()).toBe(1001);
    });

    it("numbers the tables of each day from 1 on its own, and refuses a bad day", async () => {
        const day = async (d: string) => fetchWorker("/internal/counter/next", await signed("POST", "/internal/counter/next", JSON.stringify({ day: d })));
        expect((await (await day("261220")).json()).n).toBe(1);
        expect((await (await day("261220")).json()).n).toBe(2);
        expect((await (await day("261221")).json()).n).toBe(1);
        expect((await day("2026-12-20")).status).toBe(422);
    });

    it("answers /api without a Cloud Run URL, a plain GET on /ws and a bad table id", async () => {
        expect((await fetchWorker("/api/games/E1")).status).toBe(502);
        expect((await fetchWorker("/ws/E1")).status).toBe(426);
        expect((await fetchWorker("/ws/12", { headers: { Upgrade: "websocket" } })).status).toBe(404);
        expect((await fetchWorker("/healthz")).status).toBe(200);
    });
});

describe("the caster sockets (docs/casting_plan.md 7.2)", () => {
    const b64 = (o: unknown) => btoa(JSON.stringify(o)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    const ticket = async (a: string, n: string, g: string, e: number, prefix = "castws|") => { const p = b64({ a, n, g, e }); return p + "." + (await hmacHex("test-secret", prefix + p)); };
    const soon = () => Math.floor(Date.now() / 1000) + 600;
    async function castTable() {
        const stub = newTable();
        await call(stub, "POST", "/init", { config: { game_id: "E77", tournament: { match_id: "TM1" } }, engine_version: "1", seats: [{ token_hash: await sha256Hex("s0") }, { token_hash: await sha256Hex("s1") }], views: views(0) });
        return stub;
    }
    const open = async (stub: DurableObjectStub, q: string) => {
        const ws = (await stub.fetch(...wsInit(q))).webSocket!;
        const inbox: any[] = [], closed: number[] = [];
        ws.accept();
        ws.addEventListener("message", (e: MessageEvent) => { if (e.data !== "pong") inbox.push(JSON.parse(e.data as string)); });
        ws.addEventListener("close", (e: CloseEvent) => { closed.push(e.code); });
        return { ws, inbox, closed };
    };
    const tick = () => new Promise((r) => setTimeout(r, 60));

    it("sends a caster nothing before a valid ticket, then both seats, and tells the seats who casts", async () => {
        const stub = await castTable();
        const early = await open(stub, "?cast=1");                                               // (before the game starts: no state, the map of an Ark960 game is hidden)
        early.ws.send(JSON.stringify({ type: "ticket", ticket: await ticket("P7", "Fay", "E77", soon()) }));
        await tick();
        expect(early.inbox[0]).toMatchObject({ type: "waiting" });
        early.ws.close();
        await call(stub, "POST", "/status", { status: "playing" });
        const seat = await open(stub, "?s=s0"), spectator = await open(stub, ""), caster = await open(stub, "?cast=1");
        await call(stub, "POST", "/append", move(0, "r1"));
        await tick();
        expect(caster.inbox).toEqual([]);                                                       // (no ticket yet: nothing)
        caster.ws.send(JSON.stringify({ type: "ticket", ticket: await ticket("P5", "Dave", "E77", soon()) }));
        await tick();
        expect(caster.inbox[0]).toEqual({ type: "state", version: 1, status: "playing", seats: { "0": { view: { for: 0, n: 1 } }, "1": { view: { for: 1, n: 1 } } } });   // (made from the seat views, without the options)
        expect(seat.inbox.at(-1)).toEqual({ type: "casters", names: ["Dave"], watch: [false, false] });
        expect(spectator.inbox.some((m) => m.type === "casters")).toBe(false);
        await call(stub, "POST", "/append", move(1, "r2"));
        await tick();
        expect(caster.inbox.at(-1)).toMatchObject({ type: "state", version: 2, seats: { "0": { view: { n: 2 } } } });
        expect(caster.inbox.at(-1).seats["0"].decision).toBeUndefined();
        expect(caster.inbox.at(-1).seats["0"].seat_state).toBeUndefined();          // (the redacted state of local moves is the player's only)
        expect(spectator.inbox.at(-1).seats).toBeUndefined();
        expect((await call(stub, "POST", "/cast-revoke", { account: "P5" })).body.closed).toBe(1);
        await tick();
        expect(caster.closed).toEqual([4003]);
        expect(seat.inbox.at(-1)).toEqual({ type: "casters", names: [], watch: [false, false] });
    });

    it("closes a caster socket with a lobby ticket, another game's ticket or an expired one", async () => {
        const stub = await castTable();
        await call(stub, "POST", "/status", { status: "playing" });
        const lobby = await open(stub, "?cast=1"), other = await open(stub, "?cast=1");
        lobby.ws.send(JSON.stringify({ type: "ticket", ticket: await ticket("P5", "Dave", "E77", soon(), "lobbyws|") }));
        other.ws.send(JSON.stringify({ type: "ticket", ticket: await ticket("P5", "Dave", "E78", soon()) }));
        await tick();
        expect(lobby.closed).toEqual([4003]);
        expect(other.closed).toEqual([4003]);
        const short = await open(stub, "?cast=1");
        short.ws.send(JSON.stringify({ type: "ticket", ticket: await ticket("P6", "Erin", "E77", Math.floor(Date.now() / 1000) + 1) }));
        await tick();
        expect(short.inbox[0].type).toBe("state");
        await new Promise((r) => setTimeout(r, 2100));
        await call(stub, "POST", "/append", move(0, "r1"));           // (checked before the send: the expired ticket closes the socket)
        await tick();
        expect(short.closed).toEqual([4001]);
        expect(short.inbox.filter((m) => m.type === "state").length).toBe(1);                   // (it also got the casters list when it opened)
    });

    it("relays a seat's cursor only to the casters that follow it, and tells the seats whether they are followed", async () => {
        const stub = await castTable();
        const s0 = await open(stub, "?s=s0"), s1 = await open(stub, "?s=s1"), spectator = await open(stub, ""), caster = await open(stub, "?cast=1"), other = await open(stub, "?cast=1"), late = await open(stub, "?cast=1");
        const sample = (x: number, y: number) => JSON.stringify({ type: "cursor", s: [{ x, y }] });
        s0.ws.send(sample(10, 20));                                                              // (no caster with a ticket yet: nobody gets it)
        caster.ws.send(JSON.stringify({ type: "ticket", ticket: await ticket("P5", "Dave", "E77", soon()), watch: 0 }));
        other.ws.send(JSON.stringify({ type: "ticket", ticket: await ticket("P6", "Erin", "E77", soon()) }));   // (follows nobody)
        await tick();
        const cursors = (b: { inbox: any[] }) => b.inbox.filter((m) => m.type === "cursor");
        expect(cursors(caster)).toEqual([]);
        expect(s0.inbox.at(-1)).toMatchObject({ type: "casters", watch: [true, false] });
        expect(s1.inbox.at(-1)).toMatchObject({ type: "casters", watch: [true, false] });
        s0.ws.send(JSON.stringify({ type: "cursor", s: [{ x: 100.4, y: 200.6, t: { k: "hand", id: "A427" } }, { x: 110, y: 210 }] }));
        s1.ws.send(sample(5, 5));                                                                // (seat 1 is not followed: dropped)
        s0.ws.send(JSON.stringify({ type: "cursor", s: [{ x: 1, y: 1 }], pad: "x".repeat(1100) }));   // (over 1 KB)
        spectator.ws.send(sample(7, 7));                                                         // (a spectator's is ignored)
        await tick();
        expect(cursors(caster)).toEqual([{ type: "cursor", seat: 0, s: [{ x: 100, y: 201, t: { k: "hand", id: "A427" } }, { x: 110, y: 210 }] }]);
        for (const b of [s0, s1, spectator, other, late]) expect(cursors(b)).toEqual([]);      // (never a seat, a spectator, a caster that follows another seat or none)
        caster.ws.send(JSON.stringify({ type: "watch", seat: 1 }));
        await tick();
        expect(s0.inbox.at(-1)).toMatchObject({ type: "casters", watch: [false, true] });
        s0.ws.send(sample(9, 9));
        s1.ws.send(JSON.stringify({ type: "cursor", off: true }));
        await tick();
        expect(cursors(caster).slice(1)).toEqual([{ type: "cursor", seat: 1, off: true }]);
        const n = s0.inbox.length;
        caster.ws.send(JSON.stringify({ type: "watch", seat: 1 }));                              // (nothing changed: the seats are not told again)
        await tick();
        expect(s0.inbox.length).toBe(n);
    });

    it("checks the shape of a cursor message", () => {
        expect(checkCursor({ type: "cursor", off: true })).toEqual({ off: true });
        expect(checkCursor({ type: "cursor", s: [{ x: 1.2, y: 3 }] })).toEqual({ s: [{ x: 1, y: 3 }] });
        for (const bad of [{ type: "cursor", x: 5, y: 5 }, { type: "cursor", s: [] }, { type: "cursor", s: Array(6).fill({ x: 1, y: 1 }) },
                           { type: "cursor", s: [{ x: 1, y: 1 }, { x: -1, y: 5 }] }, { type: "cursor", s: [{ x: 5, y: "5" }] }, { type: "cursor", s: [{ x: 5, y: 5, t: { k: "html", id: "x" } }] },
                           { type: "cursor", s: [{ x: 5, y: 5, t: { k: "hand", id: "<img src=x>" } }] }, { type: "cursor", s: [{ x: 5e9, y: 5 }] }, { type: "move", s: [{ x: 1, y: 1 }] }]) {
            expect(checkCursor(bad)).toBeNull();
        }
    });

    it("takes at most 5 cursor messages a second per seat", () => {
        const rate = new Map<string, { s: number; n: number }>();
        const took = (seat: string, ms: number) => cursorAllowed(rate, seat, ms);
        expect(Array.from({ length: 12 }, (_, i) => took("0", 5000 + i)).filter(Boolean).length).toBe(5);
        expect(took("1", 5100)).toBe(true);                                                     // (each seat has its own count)
        expect(took("0", 5999)).toBe(false);
        expect(took("0", 6000)).toBe(true);                                                     // (a new second)
    
});
});
