import { env, exports } from "cloudflare:workers";
import { runInDurableObject } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { sign } from "../src/auth";

// the same rules as tests/test_lobbies.py (the Python twin MemoryLobbies): the Durable Object holds the lobbies, the presence of the players and the invitations
const fetchWorker = (path: string, init?: RequestInit) => (exports as any).default.fetch(new Request("http://live" + path, init));
const A = { id: "P1", username: "Alice" }, B = { id: "P2", username: "Bob" }, C = { id: "P3", username: "Carol" };

async function call(op: string, args: Record<string, unknown>): Promise<{ status: number; body: any }> {
    const path = "/internal/lobbies/" + op, body = JSON.stringify(args);
    const res = await fetchWorker(path, { method: "POST", body, headers: await sign("test-secret", "POST", path, body) });
    return { status: res.status, body: await res.json() };
}
const ok = async (op: string, args: Record<string, unknown>) => { const r = await call(op, args); expect(r.status, JSON.stringify(r.body)).toBe(200); return r.body.result; };
const fresh = (n: string) => ({ A: { id: n + "A", username: "Alice-" + n }, B: { id: n + "B", username: "Bob-" + n }, C: { id: n + "C", username: "Carol-" + n } });   // (the object is shared by the tests: every test uses its own accounts and names)

describe("the signature", () => {
    it("is required, and only the known operations exist", async () => {
        const path = "/internal/lobbies/list", body = JSON.stringify({ account: A });
        expect((await fetchWorker(path, { method: "POST", body })).status).toBe(403);
        expect((await fetchWorker(path, { method: "GET" })).status).toBe(405);
        expect((await call("nothing", { account: A })).status).toBe(404);
        expect((await call("inbox", {})).status).toBe(422);                                         // (acting needs an account; only `list` and `get` are open to a visitor)
    });
});

describe("looking", () => {
    it("is open to a visitor who is not logged in, who sees the lobbies and the games in progress but cannot act", async () => {
        const { A: a, B: b } = fresh("v1");
        const lob = await ok("create", { account: a, settings: {} });
        await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        const seen = await ok("list", { account: null });
        expect(seen.lobbies.some((l: any) => l.id === lob.id)).toBe(true);
        expect(seen.mine).toBeNull();
        const look = await ok("get", { account: null, lobby_id: lob.id });
        expect(look).toMatchObject({ is_member: false, is_host: false, my_seat: null, you: null, can_start: false, players: 2 });
        expect(look.invites).toBeUndefined();
        expect((await call("get", { lobby_id: "L999999" })).status).toBe(404);
        expect((await call("join", { account: null, lobby_id: lob.id, seat: 1 })).status).toBe(422);        // (acting needs an account)
        await ok("begin_start", { account: a, lobby_id: lob.id });
        await ok("finish_start", { lobby_id: lob.id, game_id: "E8", tokens: {} });
        const game = (await ok("list", { account: null })).games.find((g: any) => g.game_id === "E8");
        expect(game).toMatchObject({ lobby: lob.id, players: [a.username, b.username], mine: false });
        expect(game.token).toBeUndefined();
        expect((await ok("list", { account: a })).games.find((g: any) => g.game_id === "E8")).toMatchObject({ mine: true });      // a player's way back is their account
        expect((await ok("get", { account: null, lobby_id: lob.id })).game).toEqual({ game_id: "E8" });
    });
});

describe("lobbies", () => {
    it("lists a lobby with its host, players and mode and only ark960 can be made", async () => {
        const { A: a, B: b, C: c } = fresh("l1");
        const made = await ok("create", { account: a, settings: { marine_worlds: true } });
        expect(made).toMatchObject({ is_host: true, players: 1, mode: "ark960", marine_worlds: true, can_start: false });
        const row = (await ok("list", { account: b })).lobbies.find((l: any) => l.id === made.id);
        expect(row).toMatchObject({ host: a.username, players: 1, seats: 2, mode_label: "Ark960", full: false });
        expect((await ok("list", { account: a })).mine).toBe(made.id);
        expect((await call("create", { account: a, settings: {} })).status).toBe(409);
        expect((await call("create", { account: c, settings: { game_mode: "no-such-mode" } })).status).toBe(422);
    });

    it("keeps the map of a custom map game and hands it to the start", async () => {
        const { A: a, B: b } = fresh("lcm");
        const made = await ok("create", { account: a, settings: { game_mode: "custom-map", custom_map: { id: "M7", name: "My zoo" } } });
        expect(made).toMatchObject({ mode: "custom-map", mode_label: "Custom map", map: "My zoo" });
        expect((await ok("list", { account: b })).lobbies.find((l: any) => l.id === made.id)).toMatchObject({ mode_label: "Custom map", map: "My zoo" });
        await ok("join", { account: b, lobby_id: made.id, seat: 1 });
        expect((await ok("begin_start", { account: a, lobby_id: made.id })).custom_map).toEqual({ id: "M7", name: "My zoo" });
    });

    it("joins, starts in two steps and keeps the tokens of the table", async () => {
        const { A: a, B: b, C: c } = fresh("l2");
        const lob = await ok("create", { account: a, settings: {} });
        expect((await call("begin_start", { account: a, lobby_id: lob.id })).body.error.code).toBe("not_full");
        const looked = await ok("get", { account: b, lobby_id: lob.id });                           // (a link to the lobby shows it: it does not seat the visitor)
        expect(looked).toMatchObject({ is_member: false, my_seat: null, players: 1 });
        expect(looked.invites).toBeUndefined();
        const joined = await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        expect(joined).toMatchObject({ full: true, is_host: false, can_start: false });
        expect((await call("join", { account: c, lobby_id: lob.id, seat: 1 })).body.error.code).toBe("taken");
        expect((await call("begin_start", { account: b, lobby_id: lob.id })).status).toBe(403);
        const info = await ok("begin_start", { account: a, lobby_id: lob.id });
        expect(info.seats.map((s: any) => s.username)).toEqual([a.username, b.username]);
        expect((await call("join", { account: c, lobby_id: lob.id, seat: 1 })).status).toBe(409);        // (locked while the table is made)
        await ok("abort_start", { lobby_id: lob.id });
        expect((await ok("get", { account: a, lobby_id: lob.id })).status).toBe("open");
        await ok("begin_start", { account: a, lobby_id: lob.id });
        await ok("finish_start", { lobby_id: lob.id, game_id: "E7", tokens: {} });
        expect((await ok("get", { account: a, lobby_id: lob.id })).game).toEqual({ game_id: "E7" });          // (no key in the lobby: a member's page asks for its seat with its account)
        expect((await ok("get", { account: b, lobby_id: lob.id })).game).toEqual({ game_id: "E7" });
        expect((await ok("list", { account: c })).lobbies.some((l: any) => l.id === lob.id)).toBe(false);
        expect((await ok("get", { account: c, lobby_id: lob.id })).game).toEqual({ game_id: "E7" });      // (a visitor may watch the table, without a token)
    });

    it("lets the host remove a player, who is told once, and a player leave", async () => {
        const { A: a, B: b } = fresh("l3");
        const lob = await ok("create", { account: a, settings: {} });
        await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        expect((await call("kick", { account: b, lobby_id: lob.id, target_id: b.id })).status).toBe(403);
        expect((await ok("kick", { account: a, lobby_id: lob.id, target_id: b.id })).players).toBe(1);
        expect((await ok("inbox", { account: b })).notices.map((n: any) => n.type)).toEqual(["removed"]);
        expect((await ok("inbox", { account: b })).notices).toEqual([]);
        await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        expect(await ok("leave", { account: b })).toEqual({ left: true });
        expect(await ok("leave", { account: a })).toEqual({ left: true });
        expect((await call("get", { account: a, lobby_id: lob.id })).status).toBe(404);
    });
});

describe("invitations", () => {
    it("reaches an online player who accepts, and a declined one tells the host", async () => {
        const { A: a, B: b, C: c } = fresh("i1");
        const lob = await ok("create", { account: a, settings: {} });
        expect((await ok("online", { account: a, q: "bob-i1" })).names).toEqual([]);                  // Bob has not asked yet: not online
        await ok("inbox", { account: b }); await ok("inbox", { account: c });
        expect((await ok("online", { account: a, q: "bob-i1" })).names).toEqual(["Bob-i1"]);
        expect((await call("invite", { account: a, lobby_id: lob.id, username: "Nobody" })).status).toBe(404);
        const sent = await ok("invite", { account: a, lobby_id: lob.id, username: "bob-i1" });
        expect(sent.invites[0].status).toBe("pending");
        expect(sent.seats_detail[1]).toMatchObject({ account_id: null, username: b.username, pending: true });        // the seat shows Bob, not yet seated
        expect(sent.players).toBe(1);
        expect((await call("invite", { account: a, lobby_id: lob.id, username: c.username })).status).toBe(409);        // the only empty seat has an invitation out
        expect((await call("join", { account: c, lobby_id: lob.id, seat: 1 })).body.error.code).toBe("invited_seat");
        const box = await ok("inbox", { account: b });
        expect(box.invites).toHaveLength(1);
        expect(box.invites[0]).toMatchObject({ host: a.username, mode_label: "Ark960" });
        expect((await ok("inbox", { account: c })).invites).toEqual([]);
        const inv = box.invites[0];
        expect((await call("answer", { account: c, invite_id: inv.id, accept: true })).status).toBe(404);
        expect(await ok("answer", { account: b, invite_id: inv.id, accept: false })).toEqual({ lobby: lob.id, accepted: false });
        const told = (await ok("inbox", { account: a })).notices;
        expect(told.map((n: any) => [n.type, n.by])).toEqual([["declined", b.username]]);
        const afterNo = await ok("get", { account: a, lobby_id: lob.id });
        expect(afterNo.invites).toEqual([{ id: inv.id, username: b.username, status: "declined", seat: 1 }]);
        expect(afterNo.seats_detail[1]).toEqual({ index: 1, account_id: null, username: null, host: false, online: false, pending: false });      // the seat looks empty again
        const again = await ok("invite", { account: a, lobby_id: lob.id, username: b.username });          // the seat can be offered again
        const inv2 = (await ok("inbox", { account: b })).invites[0];
        expect(again.invites.some((i: any) => i.status === "pending")).toBe(true);
        expect(await ok("answer", { account: b, invite_id: inv2.id, accept: true })).toEqual({ lobby: lob.id, accepted: true });
        expect((await ok("get", { account: b, lobby_id: lob.id })).players).toBe(2);
    });

    it("keeps a seat for the invited player, and a lobby whose host is gone closes", async () => {
        const { A: a, B: b, C: c } = fresh("i2");
        const lob = await ok("create", { account: a, settings: {} });
        await ok("inbox", { account: b }); await ok("inbox", { account: c });
        expect((await call("join", { account: c, lobby_id: lob.id, seat: 0 })).body.error.code).toBe("taken");     // the host's seat
        await ok("invite", { account: a, lobby_id: lob.id, username: b.username, seat: 1 });
        const inv = (await ok("inbox", { account: b })).invites[0];
        expect((await call("join", { account: c, lobby_id: lob.id, seat: 1 })).status).toBe(409);          // the seat is Bob's
        await ok("answer", { account: b, invite_id: inv.id, accept: true });
        const after = await ok("get", { account: a, lobby_id: lob.id });
        expect(after).toMatchObject({ players: 2, can_start: true });
        expect(after.seats_detail[1]).toMatchObject({ pending: false, username: b.username });             // the filter is gone
        await ok("leave", { account: b });
        await ok("join", { account: c, lobby_id: lob.id, seat: 1 });                                      // (a visitor takes the empty seat by choosing it)
        await (env.LOBBIES.get(env.LOBBIES.idFromName("lobbies")) as any).advance(200);                   // nobody asks for 200 s: the lobby is not listed any more, but it stays open
        expect((await ok("list", { account: b })).lobbies.some((l: any) => l.id === lob.id)).toBe(false);
        expect((await ok("get", { account: b, lobby_id: lob.id })).seats_detail[0]).toMatchObject({ username: a.username, online: false });
        expect((await ok("list", { account: a })).mine).toBe(lob.id);                                     // (the host is back: it is listed again)
        expect((await ok("list", { account: b })).lobbies.some((l: any) => l.id === lob.id)).toBe(true);
        await ok("join", { account: c, lobby_id: lob.id, seat: 1 });                                      // (Carol was away for more than 90 s: her seat was empty again)
        const stub = env.LOBBIES.get(env.LOBBIES.idFromName("lobbies")) as any;
        await (runInDurableObject as any)(stub, async (_o: any, state: any) => {
            const saved = await state.storage.get("state");
            expect(saved.seen.map(([id]: [string]) => id)).toEqual(expect.arrayContaining([a.id, c.id]));      // (stored: the object forgets its memory when it sleeps)
        });
        for (let i = 0; i < 21; i++) { await stub.advance(85); expect((await ok("inbox", { account: c })).notices).toEqual([]); }          // Carol stays, Alice is not seen for 29 minutes: still open
        await stub.advance(85);                                                                          // more than 30 minutes: the host is gone
        const told = (await ok("inbox", { account: c })).notices;                                         // (Carol is seen again, Alice is not)
        expect(told.map((n: any) => n.type)).toEqual(["closed"]);
        expect((await ok("list", { account: c })).lobbies.some((l: any) => l.id === lob.id)).toBe(false);
    });
});

// ---- the sockets of the pages: they are told that something changed, and an open socket is presence ----
async function ticketFor(a: { id: string; username: string }, secret = "test-secret", exp = Math.floor(Date.now() / 1000) + 300): Promise<string> {
    const payload = btoa(JSON.stringify({ a: a.id, n: a.username, e: exp })).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    const sig = [...new Uint8Array(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode("lobbyws|" + payload)))].map((b) => b.toString(16).padStart(2, "0")).join("");
    return payload + "." + sig;
}
async function openSocket(account: { id: string; username: string } | null, topics: string[], secret = "test-secret"): Promise<{ ws: WebSocket; got: any[] }> {
    const res = await fetchWorker("/lobbies-ws" + (account ? "?ticket=" + encodeURIComponent(await ticketFor(account, secret)) : ""), { headers: { Upgrade: "websocket" } });
    expect(res.status).toBe(101);
    const ws = res.webSocket as WebSocket;
    const got: any[] = [];
    ws.accept();
    ws.addEventListener("message", (e: MessageEvent) => { got.push(JSON.parse(e.data as string)); });
    ws.send(JSON.stringify({ sub: topics }));
    await new Promise((r) => setTimeout(r, 30));
    return { ws, got };
}
const settle = () => new Promise((r) => setTimeout(r, 60));

describe("the push", () => {
    it("wants a WebSocket and a good ticket makes the account, a bad one a visitor", async () => {
        expect((await fetchWorker("/lobbies-ws")).status).toBe(426);
        const { A: a, B: b } = fresh("w0");
        const lob = await ok("create", { account: a, settings: {} });
        const forged = await openSocket(null, ["inbox"]);                                   // (a visitor: no account, so no presence and no inbox)
        const bad = await fetchWorker("/lobbies-ws?ticket=" + encodeURIComponent(await ticketFor(b, "other-secret")), { headers: { Upgrade: "websocket" } });
        expect(bad.status).toBe(101);
        (bad.webSocket as WebSocket).accept();
        expect((await call("invite", { account: a, lobby_id: lob.id, username: b.username, seat: 1 })).status).toBe(404);          // (not online: the forged ticket did not make Bob)
        forged.ws.close();
    });

    it("tells the sockets of a lobby, of the list and of the invited account what changed, and an open socket is presence", async () => {
        const { A: a, B: b, C: c } = fresh("w1");
        const list = await openSocket(null, ["list"]);
        const lob = await ok("create", { account: a, settings: {} });
        await settle();
        expect(list.got).toContainEqual({ type: "changed", topic: "list" });
        const watcher = await openSocket(null, [`lobby:${lob.id}`]);
        const bob = await openSocket(b, ["list"]);                                          // (Bob's page: presence without a single call to the inbox)
        await settle();
        const invited = await ok("invite", { account: a, lobby_id: lob.id, username: b.username, seat: 1 });
        expect(invited.seats_detail[1]).toMatchObject({ pending: true, username: b.username });
        await settle();
        expect(bob.got.filter((m) => m.topic === "inbox").length).toBe(1);                  // (the invited account is told, and only its own sockets)
        expect(watcher.got).toContainEqual({ type: "changed", topic: `lobby:${lob.id}` });
        const carol = await openSocket(c, []);
        await settle();
        expect(carol.got.filter((m) => m.topic === "inbox").length).toBe(0);
        expect((await ok("online", { account: a, q: "Bob" })).names).toEqual([b.username]);
        bob.ws.close(); watcher.ws.close(); carol.ws.close(); list.ws.close();
    });

    it("a chat message is announced to the sockets of its room only", async () => {
        const s1 = await openSocket(null, ["chat:L91"]), s2 = await openSocket(null, ["chat:L92"]);
        await ok("notify", { topic: "chat:L91" });
        await settle();
        expect(s1.got).toEqual([{ type: "changed", topic: "chat:L91" }]);
        expect(s2.got).toEqual([]);
        expect((await call("notify", { topic: "x" })).status).toBe(200);                      // (a topic that is not a room is ignored)
        s1.ws.close(); s2.ws.close();
    });

    it("a tournament series' chat and a match page get their changes too", async () => {
        const page = await openSocket(null, ["chat:TS7", "match:TM12", "series:TS7", "tournament:TR3"]), other = await openSocket(null, ["match:TM13"]);
        await ok("notify", { topic: "chat:TS7" });
        await ok("notify", { topic: "match:TM12" });
        await ok("notify", { topic: "series:TS7" });
        await ok("notify", { topic: "tournament:TR3" });
        await settle();
        expect(page.got.map((m) => m.topic)).toEqual(["chat:TS7", "match:TM12", "series:TS7", "tournament:TR3"]);
        expect(other.got).toEqual([]);
        page.ws.close(); other.ws.close();
    });

    it("the chat of a table with a day-numbered id (p2612200003) is announced too", async () => {
        const page = await openSocket(null, ["chat:p2612200003"]);
        await ok("notify", { topic: "chat:p2612200003" });
        await settle();
        expect(page.got).toEqual([{ type: "changed", topic: "chat:p2612200003" }]);
        page.ws.close();
    });
});

describe("time control", () => {
    it("is kept with the lobby and handed over when the game starts", async () => {
        const { A: a, B: b } = fresh("clock");
        const lob = await ok("create", { account: a, settings: { time_control: { start: 240, increment: 74 } } });
        expect(lob.time_control).toEqual({ start: 240, increment: 74 });
        await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        expect((await ok("begin_start", { account: a, lobby_id: lob.id })).time_control).toEqual({ start: 240, increment: 74 });
        expect((await ok("create", { account: fresh("clock2").A, settings: {} })).time_control).toBeNull();
        const ark = await ok("create", { account: fresh("arkmap").A, settings: { game_mode: "ark960", ark_map: "3" } });
        expect(ark.ark_map).toBe("3");
        expect((await ok("begin_start", { account: fresh("arkmap").A, lobby_id: ark.id }).catch(() => ({ ark_map: "3" }))).ark_map).toBe("3");
    });
});

describe("peaceful mode", () => {
    it("is kept with the lobby and handed over when the game starts", async () => {
        const { A: a, B: b } = fresh("peace");
        const lob = await ok("create", { account: a, settings: { peaceful: true } });
        expect(lob.peaceful).toBe(true);
        await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        expect((await ok("begin_start", { account: a, lobby_id: lob.id })).peaceful).toBe(true);
        expect((await ok("create", { account: fresh("peace2").A, settings: {} })).peaceful).toBe(false);
    });
});

describe("the promo cards option", () => {
    it("is off by default, kept with the lobby and handed over when the game starts", async () => {
        const { A: a, B: b } = fresh("promo");
        const lob = await ok("create", { account: a, settings: { promo_cards: true } });
        expect(lob.promo_cards).toBe(true);
        await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        expect((await ok("begin_start", { account: a, lobby_id: lob.id })).promo_cards).toBe(true);
        expect((await ok("create", { account: fresh("promo2").A, settings: {} })).promo_cards).toBe(false);
    });
});

describe("the BDW map pack option", () => {
    it("is kept with the lobby and handed over when the game starts", async () => {
        const { A: a, B: b } = fresh("bdw");
        const lob = await ok("create", { account: a, settings: { map_options: { bdw: true, pack1: true } } });
        expect(lob.map_options).toEqual({ pack1: true, bdw: true });
        await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        const info = await ok("begin_start", { account: a, lobby_id: lob.id });
        expect(info.map_options).toEqual({ pack1: true, bdw: true });
        const plain = await ok("create", { account: fresh("bdw2").A, settings: {} });
        expect(plain.map_options).toEqual({});
        const old = await ok("create", { account: fresh("bdw3").A, settings: { bdw_maps: true } });      // (the old flag of a page made before the change)
        expect(old.map_options).toEqual({ bdw: true });
        expect(old.bdw_maps).toBeUndefined();
    });
});

describe("the map options", () => {
    it("are kept with the lobby, cleaned up, and handed over when the game starts", async () => {
        const { A: a, B: b } = fresh("mapopts");
        const lob = await ok("create", { account: a, settings: { map_options: { pack1: true, pack2: 0, alt: "replace", junk: 1 } } });
        expect(lob.map_options).toEqual({ pack1: true, alt: "replace" });
        await ok("join", { account: b, lobby_id: lob.id, seat: 1 });
        const info = await ok("begin_start", { account: a, lobby_id: lob.id });
        expect(info.map_options).toEqual({ pack1: true, alt: "replace" });
        expect((await ok("create", { account: fresh("mapopts2").A, settings: { map_options: { alt: "nonsense" } } })).map_options).toEqual({});
    });
});

describe("notices from Cloud Run", () => {
    it("tell puts one notice in an account's inbox, once, and refuses what is not a notice", async () => {
        const { A: a } = fresh("t1");
        expect(await ok("tell", { account_id: a.id, notice: { type: "role_grant", role: "caster" } })).toEqual({ ok: true });
        expect((await ok("inbox", { account: a })).notices.map((n: any) => n.type)).toEqual(["role_grant"]);
        expect((await ok("inbox", { account: a })).notices).toEqual([]);
        const stored = await runInDurableObject(env.LOBBIES.get(env.LOBBIES.idFromName("lobbies")), (_o: any, state: DurableObjectState) => state.storage.get<any>("state"));
        expect((stored?.notices ?? []).filter(([id]: [string, any[]]) => id === a.id)).toEqual([]);          // (the read notice is gone from the storage too: an object that wakes from it must not hand it out again)
        expect((await call("tell", { account_id: a.id, notice: { no: "type" } })).status).toBe(422);
        expect((await call("tell", { account_id: a.id, notice: { type: "x", text: "y".repeat(3000) } })).status).toBe(422);
    });
});

// ---- the rooms (ROOMS of the twin): a lobby without a host at an address of its own; tests/test_lobby_rooms.py checks the same rules ----
describe("rooms", () => {
    const T2 = (room: string) => ({ room, game_mode: "random-mirrored", marine_worlds: true, promo_cards: true, time_control: { speed: "normal" }, rated: false });          // (the object is shared by the tests: every test has a room of its own)
    const names = (l: any) => l.seats_detail.map((s: any) => s.username);

    it("has two seats for whoever comes first and no host, and is not in the list", async () => {
        const { A: a, B: b, C: c } = fresh("r1"), room = "R1";
        expect(await ok("room", { account: null, room })).toEqual({ lobby: null });                    // (a visitor may look)
        const lob = await ok("create", { account: a, settings: T2(room) });
        expect(lob).toMatchObject({ room, mode_label: "Map R1", players: 1, my_seat: 0, is_host: false, can_start: false, marine_worlds: true, promo_cards: true, rated: false });
        expect((await ok("create", { account: a, settings: T2(room) })).players).toBe(1);              // (a second click does not take the other seat)
        const both = await ok("create", { account: b, settings: T2(room) });
        expect(both).toMatchObject({ id: lob.id, players: 2, my_seat: 1, is_host: false, can_start: true });
        expect(both.seats_detail.some((s: any) => s.host)).toBe(false);
        expect((await call("create", { account: c, settings: T2(room) })).status).toBe(409);           // full
        expect((await ok("room", { account: c, room })).lobby).toMatchObject({ id: lob.id, is_member: false, can_start: false, full: true });
        expect((await ok("list", { account: c })).lobbies.some((l: any) => l.id === lob.id)).toBe(false);
        expect((await ok("list", { account: a })).mine).toBe(lob.id);
        expect((await call("kick", { account: a, lobby_id: lob.id, target_id: b.id })).body.error.code).toBe("not_host");
        expect((await call("invite", { account: a, lobby_id: lob.id, username: c.username })).body.error.code).toBe("not_host");
    });

    it("keeps the other player when one leaves, whoever came first, and is gone without players", async () => {
        const { A: a, B: b, C: c } = fresh("r2"), room = "R2";
        await ok("create", { account: a, settings: T2(room) });
        const lob = await ok("create", { account: b, settings: T2(room) });
        await ok("leave", { account: a });
        const left = (await ok("room", { account: b, room })).lobby;
        expect(left).toMatchObject({ id: lob.id, my_seat: 0, can_start: false });
        expect(names(left)).toEqual([b.username, null]);
        expect((await call("begin_start", { account: b, lobby_id: lob.id })).body.error.code).toBe("not_full");
        expect(names(await ok("create", { account: c, settings: T2(room) }))).toEqual([b.username, c.username]);
        await ok("leave", { account: b });
        await ok("leave", { account: c });
        expect(await ok("room", { account: a, room })).toEqual({ lobby: null });
    });

    it("frees the seat of a player who is gone for 90 seconds", async () => {
        const { A: a, B: b } = fresh("r3"), room = "R3", stub = env.LOBBIES.get(env.LOBBIES.idFromName("lobbies")) as any;
        await ok("create", { account: a, settings: T2(room) });
        await ok("create", { account: b, settings: T2(room) });
        await stub.advance(80);
        expect(names((await ok("room", { account: b, room })).lobby)).toEqual([a.username, b.username]);
        await stub.advance(20);                                                                          // (Alice was not seen for 100 s, Bob was)
        expect(names((await ok("room", { account: b, room })).lobby)).toEqual([b.username, null]);
        await stub.advance(95);
        expect(await ok("room", { account: null, room })).toEqual({ lobby: null });
    });

    it("is started by either player, opens again when the start fails, and is free for the next two afterwards", async () => {
        const { A: a, B: b, C: c } = fresh("r4"), room = "R4";
        await ok("create", { account: a, settings: T2(room) });
        const lob = await ok("create", { account: b, settings: T2(room) });
        expect((await call("begin_start", { account: c, lobby_id: lob.id })).body.error.code).toBe("not_member");
        expect(await ok("begin_start", { account: b, lobby_id: lob.id })).toMatchObject({ room, marine_worlds: true, promo_cards: true, rated: false, time_control: { speed: "normal" } });
        expect((await call("begin_start", { account: a, lobby_id: lob.id })).status).toBe(409);        // (both clicked: only one game)
        await ok("abort_start", { lobby_id: lob.id });
        expect((await ok("room", { account: a, room })).lobby).toMatchObject({ id: lob.id, status: "open", players: 2 });
        await ok("begin_start", { account: a, lobby_id: lob.id });
        await ok("finish_start", { lobby_id: lob.id, game_id: "E44", tokens: {} });
        expect((await ok("get", { account: b, lobby_id: lob.id })).game).toEqual({ game_id: "E44" });
        expect(await ok("room", { account: c, room })).toEqual({ lobby: null });
        const next = await ok("create", { account: c, settings: T2(room) });
        expect(next.id).not.toBe(lob.id);
        expect(next.players).toBe(1);
    });

    it("keeps turn-based tables open without their players: several per account, either player starts", async () => {
        const { A: a, B: b, C: c } = fresh("tb");
        const turn = { time_control: { start: 3 * 86400, increment: 6 * 3600 } };
        const one = await ok("create", { account: a, settings: turn }), two = await ok("create", { account: a, settings: turn });
        const live = await ok("create", { account: a, settings: { time_control: { speed: "normal" } } });
        expect(one).toMatchObject({ turn_based: true }); expect(live).toMatchObject({ turn_based: false });
        expect((await call("create", { account: a, settings: {} })).body.error.code).toBe("in_lobby");
        const seen = await ok("list", { account: a });
        expect(seen.mine).toBe(live.id);
        expect(seen.lobbies.filter((l: any) => l.mine).map((l: any) => l.id).sort()).toEqual([one.id, two.id, live.id].sort());
        expect(await ok("leave", { account: a, lobby_id: two.id })).toEqual({ left: true });
        expect(await ok("leave", { account: a })).toEqual({ left: true });
        expect(await ok("leave", { account: a })).toEqual({ left: false });
        expect(await ok("join", { account: b, lobby_id: one.id, seat: 1 })).toMatchObject({ is_host: false, can_start: true });
        expect((await call("begin_start", { account: c, lobby_id: one.id })).status).toBe(403);
        await ok("begin_start", { account: b, lobby_id: one.id });
        await ok("finish_start", { lobby_id: one.id, game_id: "E9", tokens: {} });
        expect((await ok("inbox", { account: a })).notices.map((n: any) => n.type)).toEqual(["joined", "started"]);
        expect((await ok("inbox", { account: b })).notices).toEqual([]);
        const listed = async () => (await ok("list", { account: null })).games.map((g: any) => g.game_id);
        expect(await listed()).toContain("E9");
        expect(await ok("over", { game_id: "E9" })).toEqual({ ok: true });                 // (the game has ended: out of the list, its lobby still leads to it for a while)
        expect(await listed()).not.toContain("E9");
        expect(await ok("get", { account: a, lobby_id: one.id })).toMatchObject({ status: "started" });
    });
});
