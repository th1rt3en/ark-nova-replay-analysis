// The lobbies of the custom games: one Durable Object holds every open lobby, the presence of the players and the invitations (docs/live_game_plan.md, the custom games).
// It holds no game rule and makes no table: Cloud Run authenticates the player (the session cookie), sends the account with every call (`POST /internal/lobbies/<op>`,
// signed like the other internal routes) and, when the host starts a game, makes the live table between `begin_start` and `finish_start`.
// `src/ark_nova/live/lobbies.py` (`MemoryLobbies`) is the twin of this file in Python for tests and the dev server: keep the two the same.
import { DurableObject } from "cloudflare:workers";

export const MODES = ["original", "random-mirrored", "free-select", "ark960", "custom-map", "scavenging"];           // ("original" is the Normal game: each player is dealt two maps and keeps one)
const MODE_LABELS: Record<string, string> = { original: "Normal", "random-mirrored": "Same Map Random", "free-select": "Free Select", ark960: "Ark960", "custom-map": "Custom map", scavenging: "Scavenging" };
export const SEATS = 2;
export const ONLINE_SECONDS = 45;          // a player whose page asked for the inbox this recently is online
export const IDLE_SECONDS = 90;            // a member who has not been seen for this long is taken out of the lobby; a lobby whose host has not been seen for this long is not listed
export const HOST_SECONDS = 30 * 60;       // a lobby whose host has not been seen for this long is closed (owner 2026-12-24)
export const TURN_OPEN_SECONDS = 14 * 86400;       // a turn-based table that has not started is closed this long after it was opened
export const TURN_TABLES = 10;             // the turn-based tables an account can sit at before they start
const TURN_START_SECONDS = 6 * 3600;       // a clock that starts with this much or more is a turn-based one (`TURN_START_RANGE` of live/clock.py)
const KEEP_SEEN_SECONDS = 60;              // the last time a member of an open lobby was seen is stored this often at most (the object sleeps between the calls and forgets its memory)
export const INVITE_SECONDS = 600;
export const STARTED_KEEP_SECONDS = 12 * 3600;      // a started lobby stays as long as its game runs (everybody finds the game in the list of the games in progress) and this long after its end (op `over`)
const NOTICE_KEEP = 20;

type MapOptions = { pack1?: boolean; pack2?: boolean; bdw?: boolean; alt?: "include" | "replace" };
// the map options of a lobby (the same rule as engine/map_select.py `normalize`): the packs (Map Pack 1, 2, the BDW maps) and the alternative maps; nothing set = the maps 1-8.
// `bdwMaps`: the old separate flag of the BDW maps (a request of an old page, a lobby stored before the change), read as the pack `bdw`
type TimeControl = { speed: string } | { start: number; increment: number };
/** The clock choice kept with a lobby: Cloud Run has checked it (`live/clock.py`), this only keeps its short form. */
function timeControl(t: any): TimeControl | null {
    if (!t || typeof t !== "object") return null;
    if ("start" in t || "increment" in t) return { start: Math.round(Number(t.start)) || 0, increment: Math.round(Number(t.increment)) || 0 };
    return typeof t.speed === "string" ? { speed: t.speed.slice(0, 16) } : null;
}

/** A turn-based table (the clock runs for days): it does not need its players to be there, see the docstring of live/lobbies.py. */
const turnClock = (t: TimeControl | null | undefined): boolean => !!t && "start" in t && t.start >= TURN_START_SECONDS;

function mapOptions(o: any, bdwMaps?: boolean): MapOptions {
    const out: MapOptions = {};
    if (o && o.pack1) out.pack1 = true;
    if (o && o.pack2) out.pack2 = true;
    if ((o && o.bdw) || bdwMaps) out.bdw = true;
    if (o && (o.alt === "include" || o.alt === "replace")) out.alt = o.alt;
    return out;
}
type Account = { id: string; username: string };
type Seat = Account | null;
type Invite = { id: string; to_id: string; to_name: string; seat: number; status: "pending" | "declined" | "accepted" | "expired"; at: number };
type Lobby = {
    id: string; room?: string | null /* a room: no host, see `quit` */; mode: string; custom_map?: { id: string; name: string } | null; ark_map?: string | null; marine_worlds: boolean; bdw_maps?: boolean /* old lobbies only */; map_options?: MapOptions; peaceful?: boolean; promo_cards?: boolean; time_control?: TimeControl | null; rated: boolean; status: "open" | "starting" | "started"; created_at: number; started_at?: number; over?: number /* when its game ended */; starter?: string /* who started the game */;
    seats: Seat[]; invites: Invite[]; game: { game_id: string; tokens: Record<string, string> } | null;
} & Scavenged;
/** Scavenging (`src/ark_nova/live/scavenging.py`): the original game (`public`: what everybody may see, `outcome`: how it ended, for the table), its start (`given`: holds the order of the
 *  decks, never in a view; null = the site has no log yet, the host brings it when the game starts, `source`; `fetching` = the host is getting it) and the original player each seat of the lobby takes the place of (0 / 1, null = by chance). */
type Scavenged = { scavenge?: { public: Record<string, unknown>; outcome: Record<string, unknown> }; given?: Record<string, unknown> | null; sides?: (number | null)[]; fetching?: boolean };
type Args = Record<string, any>;
const turnBased = (l: Lobby): boolean => !l.room && turnClock(l.time_control);
const labelOf = (l: Lobby): string => (l.room ? `Map ${l.room}` : MODE_LABELS[l.mode] ?? l.mode);

export class LobbyError extends Error {
    constructor(message: string, public status = 409, public code = "lobby") { super(message); }
}

export const OPS = ["create", "list", "get", "join", "leave", "kick", "invite", "cancel_invite", "answer", "side", "fetching", "source", "inbox", "online", "room", "begin_start", "finish_start", "abort_start", "notify", "tell", "over"];
const SWEEP_MS = 30_000;                   // while a lobby is open the object wakes this often to close the lobbies whose host left
const TURN_SWEEP_MS = 3_600_000;           // while only turn-based tables are open (they wait for days, without anybody there)

/** What a socket of a page says about itself: who (a visitor has no account) and the topics it wants to hear about (`list`, `lobby:L3`, `chat:E7`; `inbox` is its account's own). */
type Attachment = { id: string | null; name: string | null; topics: string[] };

// The pages hold a WebSocket to this object (`/lobbies-ws`, `index.ts`) and are told *that* something changed ({type: "changed", topic}), then they ask Cloud Run for the view, which
// stays per viewer. A player is online while a socket of theirs is open (the older way, a page that asks for the inbox every few seconds, still counts: `seen`).
export class Lobbies extends DurableObject<Env> {
    private lobbies = new Map<string, Lobby>();
    private seen = new Map<string, { name: string; at: number }>();       // account id -> the last time its page asked (presence of a page that polls; stored for the members of the open lobbies only, `save`)
    private kept = new Map<string, number>();                            // account id -> the `at` of `seen` that is stored
    private notices = new Map<string, any[]>();                          // one-shot messages for the pages
    private next = 0;
    private dirty = false;
    /** Tests move the clock with this (seconds). */
    clockOffset = 0;

    constructor(ctx: DurableObjectState, env: Env) {
        super(ctx, env);
        ctx.blockConcurrencyWhile(async () => {
            const saved = await ctx.storage.get<{ lobbies: Lobby[]; next: number; notices?: [string, any[]][]; seen?: [string, { name: string; at: number }][] }>("state");
            if (saved) {
                this.next = saved.next;
                for (const l of saved.lobbies) this.lobbies.set(l.id, l);
                for (const [id, box] of saved.notices ?? []) this.notices.set(id, box);
                for (const [id, s] of saved.seen ?? []) { this.seen.set(id, s); this.kept.set(id, s.at); }
            }
        });
        ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));          // (the pages' keep-alive does not wake the object)
    }

    private now(): number { return Date.now() / 1000 + this.clockOffset; }

    /** Tests only: the clock runs this many seconds ahead. */
    async advance(seconds: number): Promise<void> { this.clockOffset += seconds; }

    async fetch(request: Request): Promise<Response> {
        const url = new URL(request.url);
        const op = url.pathname.replace(/^\//, "");
        if (op === "ws") return this.openSocket(request, url);
        if (request.method !== "POST" || !OPS.includes(op)) return Response.json({ error: { status: 404, code: "no_op", message: "no such operation" } }, { status: 404 });
        const args = (await request.json<Args>().catch(() => null)) ?? {};
        try {
            const result = this.run(op, args);
            if (this.dirty) { this.dirty = false; await this.save(); }
            await this.schedule();
            return Response.json({ result });
        } catch (e) {
            if (e instanceof LobbyError) return Response.json({ error: { status: e.status, code: e.code, message: e.message } }, { status: e.status });
            throw e;
        }
    }

    private async save(): Promise<void> {
        const seen = [...this.seen].filter(([id]) => this.lobbyOf(id));
        this.kept = new Map(seen.map(([id, s]) => [id, s.at]));
        await this.ctx.storage.put("state", { lobbies: [...this.lobbies.values()], next: this.next, notices: [...this.notices], seen });
    }

    // ---- the sockets of the pages ----
    private openSocket(request: Request, url: URL): Response {
        if (request.headers.get("Upgrade") !== "websocket") return new Response("a WebSocket is expected here", { status: 426 });
        const pair = new WebSocketPair();
        const [client, server] = Object.values(pair);
        this.ctx.acceptWebSocket(server);
        server.serializeAttachment({ id: url.searchParams.get("a") || null, name: url.searchParams.get("n") || null, topics: [] } satisfies Attachment);
        const who = url.searchParams.get("a");
        if (who) this.presenceChanged(who);
        return new Response(null, { status: 101, webSocket: client });
    }
    private sockets(): { ws: WebSocket; at: Attachment }[] {
        return this.ctx.getWebSockets().filter((ws) => ws.readyState === WebSocket.OPEN).map((ws) => ({ ws, at: (ws.deserializeAttachment() ?? { id: null, name: null, topics: [] }) as Attachment }));
    }
    async webSocketMessage(ws: WebSocket, message: string | ArrayBuffer): Promise<void> {
        let data: any = null;
        try { data = JSON.parse(typeof message === "string" ? message : new TextDecoder().decode(message)); } catch { return; }
        if (data && Array.isArray(data.sub)) {                                                    // {sub: ["list", "lobby:L3", "chat:L3"]}: what this page wants to hear about
            const at = (ws.deserializeAttachment() ?? { id: null, name: null, topics: [] }) as Attachment;
            at.topics = data.sub.filter((t: unknown) => typeof t === "string" && /^[a-z]+(:(?:(?:E|L|TR|TS|TM|o)\d{1,9}|p\d{10,}))?$/.test(t)).slice(0, 10);
            ws.serializeAttachment(at);
        }
    }
    async webSocketClose(ws: WebSocket): Promise<void> { await this.socketGone(ws); }
    async webSocketError(ws: WebSocket): Promise<void> { await this.socketGone(ws); }
    private async socketGone(ws: WebSocket): Promise<void> {
        const at = (ws.deserializeAttachment() ?? null) as Attachment | null;
        try { ws.close(); } catch { /* closed already */ }
        if (at && at.id) { this.saw(at.id, at.name ?? ""); this.presenceChanged(at.id); }       // (it is online for another 45 s: a page that moves to another page reconnects within seconds)
        if (this.dirty) { this.dirty = false; await this.save(); }
        await this.schedule();
    }
    /** Somebody went online or away: the lobby they sit in shows their dot. */
    private presenceChanged(id: string): void {
        const lob = this.lobbyOf(id);
        if (lob) this.push(`lobby:${lob.id}`);
    }
    /** Tell every socket that listens to `topic` that it changed; `inbox` goes to the sockets of the account only. */
    private push(topic: string, account?: string): void {
        const msg = JSON.stringify({ type: "changed", topic });
        for (const { ws, at } of this.sockets()) {
            if (account !== undefined ? at.id === account : at.topics.includes(topic)) { try { ws.send(msg); } catch { /* going away */ } }
        }
    }
    /** After a change: the sockets of the lobbies that changed and of the list hear about it; the accounts concerned (members, invited, a notice for them) get an `inbox` poke. */
    private announce(before: Map<string, string>, noticesBefore: Map<string, number>): void {
        const changed: string[] = [];
        for (const [id, lob] of this.lobbies) if (before.get(id) !== JSON.stringify(lob)) changed.push(id);
        for (const id of before.keys()) if (!this.lobbies.has(id)) changed.push(id);
        const touched = new Set<string>();
        for (const id of changed) {
            const lob = this.lobbies.get(id) ?? (JSON.parse(before.get(id)!) as Lobby);
            for (const m of lob.seats) if (m) touched.add(m.id);
            for (const i of lob.invites) touched.add(i.to_id);
            const was = before.get(id) ? (JSON.parse(before.get(id)!) as Lobby) : null;
            if (was) { for (const m of was.seats) if (m) touched.add(m.id); for (const i of was.invites) touched.add(i.to_id); }
            this.push(`lobby:${id}`);
        }
        if (changed.length) this.push("list");
        for (const [acc, box] of this.notices) if (noticesBefore.get(acc) !== box.length) touched.add(acc);
        for (const acc of touched) this.push("inbox", acc);
    }
    /** The lobbies that wait for their host are checked every 30 s (a host who left is noticed without anybody asking). */
    private async schedule(): Promise<void> {
        const open = [...this.lobbies.values()].filter((l) => l.status !== "started");
        if (!open.length) return;
        const at = Date.now() + (open.every(turnBased) ? TURN_SWEEP_MS : SWEEP_MS), set = await this.ctx.storage.getAlarm();
        if (set === null || set > at) await this.ctx.storage.setAlarm(at);
    }
    async alarm(): Promise<void> {
        const before = this.snapshot(), nb = this.noticeCounts();
        for (const { at } of this.sockets()) if (at.id && this.lobbyOf(at.id)) this.saw(at.id, at.name ?? "");          // (an open page: remembered, should the object start anew without its sockets)
        this.sweep();
        this.announce(before, nb);
        if (JSON.stringify([...this.snapshot()]) !== JSON.stringify([...before])) this.dirty = true;
        if (this.dirty) { this.dirty = false; await this.save(); }
        await this.schedule();
    }
    private snapshot(): Map<string, string> { return new Map([...this.lobbies].map(([id, l]) => [id, JSON.stringify(l)])); }
    private noticeCounts(): Map<string, number> { return new Map([...this.notices].map(([id, box]) => [id, box.length])); }

    run(op: string, a: Args): any {
        const before = this.snapshot(), nb = this.noticeCounts();
        try {
            return this.runOp(op, a);
        } finally {
            this.announce(before, nb);
        }
    }

    private runOp(op: string, a: Args): any {
        const m: Record<string, (a: Args) => any> = {
            create: (x) => this.create(x.account, x.settings ?? {}), list: (x) => this.list(x.account), get: (x) => this.getView(x.account, x.lobby_id), join: (x) => this.join(x.account, x.lobby_id, x.seat),
            leave: (x) => this.leave(x.account, x.lobby_id ?? null), kick: (x) => this.kick(x.account, x.lobby_id, x.target_id), invite: (x) => this.invite(x.account, x.lobby_id, x.username, x.seat),
            cancel_invite: (x) => this.cancelInvite(x.account, x.lobby_id, x.invite_id), answer: (x) => this.answer(x.account, x.invite_id, x.accept), side: (x) => this.side(x.account, x.lobby_id, x.side ?? null),
            fetching: (x) => this.fetching(x.account, x.lobby_id, !!x.on), source: (x) => this.source(x.account, x.lobby_id, x.source), inbox: (x) => this.inbox(x.account),
            online: (x) => this.online(x.account, x.q ?? ""), room: (x) => this.roomView(x.account, String(x.room ?? "")), begin_start: (x) => this.beginStart(x.account, x.lobby_id), finish_start: (x) => this.finishStart(x.lobby_id, x.game_id, x.tokens),
            abort_start: (x) => this.abortStart(x.lobby_id), notify: (x) => this.notify(x.topic), tell: (x) => this.tellOp(x.account_id, x.notice), over: (x) => this.over(String(x.game_id ?? "")),
        };
        const anonymousOk = op === "list" || op === "get" || op === "room";                                    // (anybody may look: `account` is null for a visitor who is not logged in)
        if (op !== "finish_start" && op !== "abort_start" && op !== "notify" && op !== "tell" && op !== "over" && !(a.account && typeof a.account.id === "string" && typeof a.account.username === "string") && !(anonymousOk && !a.account)) throw new LobbyError("send {account}", 422, "bad_request");
        const before = JSON.stringify([...this.lobbies.values()]) + this.next;
        const out = m[op](a);
        if (JSON.stringify([...this.lobbies.values()]) + this.next !== before) this.dirty = true;
        return out;
    }

    /** A one-shot notice for one account from Cloud Run (role changes, tournament matches): the page gets it with its next `inbox` (and its socket is poked). */
    private tellOp(accountId: unknown, notice: unknown): any {
        if (typeof accountId !== "string" || !accountId || accountId.length > 40 || !notice || typeof notice !== "object" || Array.isArray(notice) || typeof (notice as any).type !== "string" || JSON.stringify(notice).length > 2000)
            throw new LobbyError("send {account_id, notice: {type, ...}} (at most 2000 bytes)", 422, "bad_request");
        this.tell(accountId, notice as Record<string, unknown>);
        return { ok: true };
    }

    /** Somebody else's page wants the topic's sockets woken (Cloud Run tells it that a chat message was written). */
    private notify(topic: string): any {
        if (typeof topic === "string" && /^[a-z]+:(?:(?:E|L|TR|TS|TM|o)\d{1,9}|p\d{10,})$/.test(topic)) this.push(topic);
        return { ok: true };
    }

    // ---- presence: an open socket, or (a page that polls) a recent call ----
    private heartbeat(a: Account): void { this.saw(a.id, a.username); }
    private saw(id: string, name: string): void {
        const at = this.now();
        this.seen.set(id, { name, at });
        if (at - (this.kept.get(id) ?? 0) > KEEP_SEEN_SECONDS && this.lobbyOf(id)) this.dirty = true;
    }
    private hasSocket(id: string): boolean { return this.sockets().some(({ at }) => at.id === id); }
    private lastSeen(id: string): number { return this.hasSocket(id) ? this.now() : (this.seen.get(id)?.at ?? 0); }
    private isOnline(id: string): boolean { return this.now() - this.lastSeen(id) <= ONLINE_SECONDS; }
    /** Everybody who is online: id -> name. */
    private presence(): Map<string, string> {
        const out = new Map<string, string>();
        const now = this.now();
        for (const [id, s] of this.seen) if (now - s.at <= ONLINE_SECONDS) out.set(id, s.name);
        for (const { at } of this.sockets()) if (at.id && at.name) out.set(at.id, at.name);
        return out;
    }
    private online(a: Account, q: string): any {
        const query = q.trim().toLowerCase();
        const names = [...this.presence()].filter(([id, n]) => id !== a.id && n.toLowerCase().startsWith(query)).map(([, n]) => n).sort();
        return { names: names.slice(0, 8) };
    }

    // ---- lobbies ----
    private sweep(): void {
        const now = this.now();
        for (const [id, lob] of [...this.lobbies]) {
            if (lob.status === "started") { if (lob.over && now - lob.over > STARTED_KEEP_SECONDS) this.lobbies.delete(id); continue; }
            lob.invites = lob.invites.filter((i) => i.status !== "pending" || now - i.at <= INVITE_SECONDS);
            if (lob.room) {
                if (lob.status === "open") { for (let k = SEATS - 1; k >= 0; k--) { const s = lob.seats[k]; if (s && now - this.lastSeen(s.id) > IDLE_SECONDS) this.quit(lob, k); } }
                else if (lob.seats.every((s) => !s || now - this.lastSeen(s.id) > IDLE_SECONDS)) this.lobbies.delete(id);          // (a start that never came to an end)
                continue;
            }
            if (turnBased(lob)) { if (now - lob.created_at > TURN_OPEN_SECONDS) this.close(lob, "the game was not started in time"); continue; }
            if (now - this.lastSeen(lob.seats[0]!.id) > HOST_SECONDS) { this.close(lob, "its host left"); continue; }
            for (let k = 1; k < SEATS; k++) { const s = lob.seats[k]; if (s && now - this.lastSeen(s.id) > (lob.fetching ? HOST_SECONDS : IDLE_SECONDS)) this.empty(lob, k); }
        }
    }
    private empty(lob: Lobby, k: number): void {
        lob.seats[k] = null;
        if (lob.sides) { lob.sides[k] = null; lob.fetching = false; }
    }
    /** A room (`ROOMS` of the twin: a lobby without a host at an address of its own, for the next two players after every start): a player leaves, the other one has the first seat then;
     *  without players there is no lobby. */
    private quit(lob: Lobby, k: number): void {
        lob.seats[k] = null;
        lob.seats.sort((x, y) => Number(x === null) - Number(y === null));
        if (!lob.seats[0]) this.lobbies.delete(lob.id);
    }
    private room(room: string): Lobby | undefined { return [...this.lobbies.values()].find((l) => l.room === room && l.status === "open"); }
    /** The lobby of a room as this viewer sees it: the one they sit in, else the open one; null = nobody is there. */
    private roomView(a: Account | null, room: string): any {
        this.sweep(); if (a) this.heartbeat(a);
        const mine = a ? this.lobbyOf(a.id) : undefined;
        const lob = mine && mine.room === room ? mine : this.room(room);
        return { lobby: lob ? this.view(lob, a) : null };
    }
    private close(lob: Lobby, why: string): void {
        for (const m of lob.seats.slice(1)) if (m) this.tell(m.id, { type: "closed", lobby: lob.id, message: `The lobby of ${lob.seats[0]!.username} was closed: ${why}.` });
        this.lobbies.delete(lob.id);
    }
    private tell(id: string, notice: Record<string, unknown>): void {
        const box = this.notices.get(id) ?? [];
        box.push({ ...notice, at: this.now() });
        this.notices.set(id, box.slice(-NOTICE_KEEP));
        this.dirty = true;                                          // (kept in the storage: the object may sleep between the notice and the page's call)
    }
    /** May the player sit down at one more table: one real-time lobby at a time, `TURN_TABLES` turn-based ones next to it. */
    private needFree(a: Account, turn: boolean, message: string): void {
        if (!turn && this.lobbyOf(a.id)) throw new LobbyError(message, 409, "in_lobby");
        if (turn && [...this.lobbies.values()].filter((l) => turnBased(l) && l.status !== "started" && l.seats.some((m) => m && m.id === a.id)).length >= TURN_TABLES)
            throw new LobbyError(`You have ${TURN_TABLES} turn-based tables waiting already.`, 409, "too_many");
    }
    /** A room has no host; the host of a turn-based table may be away for days (only the host can bring the log of a scavenged game). */
    private anyoneStarts(lob: Lobby): boolean { return !!lob.room || turnBased(lob) && !(lob.scavenge && !lob.given); }
    /** The real-time lobby (or room) the player sits in. */
    private lobbyOf(id: string): Lobby | undefined {
        return [...this.lobbies.values()].find((l) => !turnBased(l) && (l.status === "open" || l.status === "starting") && l.seats.some((m) => m && m.id === id));
    }
    private get(id: string): Lobby {
        const lob = this.lobbies.get(id);
        if (!lob) throw new LobbyError("No such lobby: it was closed.", 404, "no_lobby");
        return lob;
    }
    private member(lob: Lobby, a: Account): number {
        const k = lob.seats.findIndex((m) => m && m.id === a.id);
        if (k < 0) throw new LobbyError("You are not in this lobby.", 403, "not_member");
        return k;
    }
    private needHost(lob: Lobby, a: Account): void { if (lob.room) throw new LobbyError("This lobby has no host.", 403, "not_host"); if (this.member(lob, a) !== 0) throw new LobbyError("Only the host can do that.", 403, "not_host"); }
    private needOpen(lob: Lobby): void { if (lob.status !== "open") throw new LobbyError("This lobby has started.", 409, "started"); }

    private create(a: Account, s: Args): any {
        const mode = s.game_mode || "ark960";
        if (!MODES.includes(mode)) throw new LobbyError(`The game mode must be one of ${JSON.stringify(MODES)}.`, 422, "bad_mode");
        this.sweep(); this.heartbeat(a);
        const room = s.room ? String(s.room).slice(0, 16) : null;
        const there = room ? this.room(room) : undefined;
        if (there) return this.joinLobby(there, a);                         // (somebody sits in the room already)
        this.needFree(a, !room && turnClock(timeControl(s.time_control)), "You are in a lobby already: leave it first.");
        this.next += 1;
        const lob: Lobby = { id: `L${this.next}`, room, mode, custom_map: s.custom_map ? { id: String(s.custom_map.id), name: String(s.custom_map.name) } : null, ark_map: s.ark_map ? String(s.ark_map).slice(0, 16) : null, marine_worlds: !!s.marine_worlds, map_options: mapOptions(s.map_options, !!s.bdw_maps), peaceful: !!s.peaceful, promo_cards: !!s.promo_cards, time_control: timeControl(s.time_control), rated: !!s.rated, status: "open", created_at: this.now(), seats: [{ id: a.id, username: a.username }, null], invites: [], game: null };
        if (mode === "scavenging") {
            if (!s.scavenge || typeof s.scavenge !== "object" || typeof (s.given ?? null) !== "object") throw new LobbyError("Choose the game to scavenge.", 422, "bad_game");
            lob.scavenge = s.scavenge; lob.given = s.given ?? null; lob.sides = Array(SEATS).fill(null); lob.fetching = false;
        }
        this.lobbies.set(lob.id, lob);
        return this.view(lob, a);
    }

    private row(lob: Lobby): any {
        const players = lob.seats.filter((m) => m).length;
        return { id: lob.id, host: lob.seats[0]!.username, host_id: lob.seats[0]!.id, players, seats: SEATS, room: lob.room ?? null, mode: lob.mode, mode_label: labelOf(lob), marine_worlds: lob.marine_worlds, map_options: mapOptions(lob.map_options, lob.bdw_maps), peaceful: !!lob.peaceful, promo_cards: !!lob.promo_cards, time_control: lob.time_control ?? null, turn_based: turnBased(lob), rated: lob.rated, full: players >= SEATS, created_at: lob.created_at, map: lob.custom_map?.name ?? null, ark_map: lob.ark_map ?? null, ...(lob.scavenge ? { scavenge: lob.scavenge.public } : {}) };
    }

    /** The open lobbies and the games in progress; anybody may look (`a` null = a visitor who is not logged in). */
    private list(a: Account | null): any {
        this.sweep(); if (a) this.heartbeat(a);
        const mine = a ? this.lobbyOf(a.id) : undefined;
        const here = (l: Lobby) => l === mine || turnBased(l) || !l.room && this.now() - this.lastSeen(l.seats[0]!.id) <= IDLE_SECONDS;          // (nobody should wait for a host who is gone: listed again when the host is back)
        const rows = [...this.lobbies.values()].filter((l) => l.status === "open" && here(l)).map((l) => ({ ...this.row(l), mine: !!a && l.seats.some((m) => m && m.id === a.id) })).sort((x, y) => y.created_at - x.created_at);
        const games = [...this.lobbies.values()].filter((l) => l.status === "started" && l.game && !l.over).sort((x, y) => (y.started_at ?? 0) - (x.started_at ?? 0)).map((l) => {
            const mineGame = !!a && l.seats.some((m) => m && m.id === a.id);             // (a player of the game goes back to it with their account)
            return { lobby: l.id, game_id: l.game!.game_id, players: l.seats.map((m) => m!.username), player_ids: l.seats.map((m) => m!.id), mode_label: labelOf(l), marine_worlds: l.marine_worlds, time_control: l.time_control ?? null, rated: l.rated, started_at: l.started_at, mine: mineGame };
        });
        return { lobbies: rows, games, mine: mine ? mine.id : null, modes: MODES };
    }

    /** Anybody may look at a lobby, logged in or not (a link to it does not seat them: a logged-in player takes an empty seat, `join`). */
    private getView(a: Account | null, id: string): any {
        this.sweep(); if (a) this.heartbeat(a);
        return this.view(this.get(id), a);
    }

    private pendingOn(lob: Lobby, seat: number): Invite | undefined { return lob.invites.find((i) => i.status === "pending" && i.seat === seat); }

    private view(lob: Lobby, a: Account | null): any {
        const idx = a ? lob.seats.findIndex((m) => m && m.id === a.id) : -1;
        const k = idx < 0 ? null : idx, hosted = !lob.room;
        const out: any = {
            ...this.row(lob), status: lob.status, is_host: hosted && k === 0, is_member: k !== null, my_seat: k, you: a ? a.id : null, can_start: (k === 0 || k !== null && this.anyoneStarts(lob)) && lob.seats.every((m) => m) && lob.status === "open",
            seats_detail: lob.seats.map((m, i) => {
                const inv = m ? undefined : this.pendingOn(lob, i);                      // (a pending seat shows the invited player, not yet seated)
                return { index: i, account_id: m ? m.id : null, username: m ? m.username : (inv ? inv.to_name : null), host: hosted && i === 0, online: !!m && this.isOnline(m.id), pending: !!inv };
            }),
        };
        if (lob.sides) { out.sides = [...lob.sides]; out.needs_log = lob.status !== "started" && !lob.given; out.fetching = !!lob.fetching; out.scavenge = { ...lob.scavenge!.public, result: Object.keys(lob.scavenge!.outcome ?? {}).length ? lob.scavenge!.outcome : null }; }          // (the lobby shows how the original game ended, the table does not)
        if (out.is_host) out.invites = lob.invites.filter((i) => i.status === "pending" || i.status === "declined").map((i) => ({ id: i.id, username: i.to_name, status: i.status, seat: i.seat }));
        if (lob.status === "started" && lob.game) out.game = { game_id: lob.game.game_id };      // (a member's page asks for its seat with its account; the others may watch the table)
        return out;
    }

    private join(a: Account, id: string, seat?: number): any {
        this.sweep(); this.heartbeat(a);
        return this.joinLobby(this.get(id), a, seat);
    }
    /** The player takes an empty seat: the one they click, or (an accepted invitation) the one the host offered. A seat with an invitation out is for the invited player only. */
    private joinLobby(lob: Lobby, a: Account, seat?: number | null): any {
        if (lob.seats.some((m) => m && m.id === a.id)) return this.view(lob, a);
        this.needOpen(lob);
        this.needFree(a, turnBased(lob), "You are in another lobby: leave it first.");
        const mine = lob.invites.find((i) => i.status === "pending" && i.to_id === a.id);
        if (seat === undefined || seat === null) seat = mine ? mine.seat : lob.seats.findIndex((m, k) => m === null && !this.pendingOn(lob, k));
        if (!Number.isInteger(seat) || (seat as number) < 0 || (seat as number) >= SEATS) throw new LobbyError("This lobby is full.", 409, "full");
        const s = seat as number;
        if (lob.seats[s] !== null) throw new LobbyError("That seat is taken.", 409, "taken");
        const held = this.pendingOn(lob, s);
        if (held && held.to_id !== a.id) throw new LobbyError("That seat has an invitation out for another player.", 409, "invited_seat");
        lob.seats[s] = { id: a.id, username: a.username };
        for (const i of lob.invites) if (i.to_id === a.id && i.status === "pending") i.status = "accepted";
        if (turnBased(lob)) this.tell(lob.seats[0]!.id, { type: "joined", lobby: lob.id, message: `${a.username} joined your turn-based table.` });
        return this.view(lob, a);
    }

    /** The player leaves the lobby `id`; without one, the real-time lobby they sit in. */
    private leave(a: Account, id: string | null): any {
        const lob = id ? this.lobbies.get(id) : this.lobbyOf(a.id);
        if (!lob || lob.status === "started" || !lob.seats.some((m) => m && m.id === a.id)) return { left: false };
        if (lob.status === "starting") throw new LobbyError("The game is starting.", 409, "starting");
        if (lob.room) this.quit(lob, this.member(lob, a));
        else if (lob.seats[0]!.id === a.id) this.close(lob, "the host left");
        else this.empty(lob, this.member(lob, a));
        return { left: true };
    }

    private kick(a: Account, id: string, target: string): any {
        const lob = this.get(id);
        this.needHost(lob, a); this.needOpen(lob);
        const k = lob.seats.findIndex((m) => m && m.id === target);
        if (k < 1) throw new LobbyError("There is nobody to remove there.", 404, "no_member");
        const gone = lob.seats[k]!;
        this.empty(lob, k);
        this.tell(gone.id, { type: "removed", lobby: lob.id, message: `${a.username} removed you from the lobby.` });
        return this.view(lob, a);
    }

    /** Scavenging: whose place the player takes, 0 / 1 = the original first / second player, null = by chance (what is left when the other player has chosen). */
    private side(a: Account, id: string, side: unknown): any {
        const lob = this.get(id);
        const k = this.member(lob, a);
        this.needOpen(lob);
        if (!lob.sides) throw new LobbyError("Only a scavenged game has players to choose from.", 409, "no_sides");
        if (side !== null && side !== 0 && side !== 1) throw new LobbyError("side must be 0, 1 or null.", 422, "bad_side");
        if (side !== null && lob.sides[1 - k] === side) throw new LobbyError("The other player has chosen that side.", 409, "side_taken");
        lob.sides[k] = side;
        return this.view(lob, a);
    }

    /** Scavenging: the host is getting the log of the game from BGA (both players' pages show it), or has stopped. */
    private fetching(a: Account, id: string, on: boolean): any {
        const lob = this.get(id);
        this.needHost(lob, a); this.needOpen(lob);
        if (!lob.sides) throw new LobbyError("Only a scavenged game needs a log.", 409, "no_sides");
        if (on && !lob.seats.every((m) => m)) throw new LobbyError("Both seats must be taken before the game can start.", 409, "not_full");
        lob.fetching = on;
        return this.view(lob, a);
    }

    /** Scavenging: the start of the game, read from the log the host has brought: {scavenge, given, marine_worlds, peaceful}, of the same table. */
    private source(a: Account, id: string, s: any): any {
        const lob = this.get(id);
        this.needHost(lob, a); this.needOpen(lob);
        if (!lob.sides) throw new LobbyError("Only a scavenged game needs a log.", 409, "no_sides");
        if (!s || !s.scavenge || !s.given || typeof s.given !== "object" || s.scavenge.public?.table_id !== lob.scavenge!.public.table_id) throw new LobbyError("That is the log of another game.", 422, "bad_game");
        lob.scavenge = s.scavenge; lob.given = s.given; lob.marine_worlds = !!s.marine_worlds; lob.peaceful = !!s.peaceful;
        return this.view(lob, a);
    }

    // ---- invitations ----
    private invite(a: Account, id: string, username: string, seat?: number | null): any {
        this.sweep();
        const lob = this.get(id);
        this.needHost(lob, a); this.needOpen(lob);
        const name = (username ?? "").trim().toLowerCase();
        const target = [...this.presence()].find(([, n]) => name && n.toLowerCase() === name);
        if (!target) throw new LobbyError("That player is not online (only players who are logged in and on the site can be invited).", 404, "not_online");
        const [tid, tname] = target;
        if (tid === a.id || lob.seats.some((m) => m && m.id === tid)) throw new LobbyError("That player is in the lobby already.", 409, "in_lobby");
        if (lob.invites.some((i) => i.status === "pending" && i.to_id === tid)) throw new LobbyError("That player has been invited already.", 409, "invited");
        if (seat === undefined || seat === null) seat = lob.seats.findIndex((m, k) => m === null && !this.pendingOn(lob, k));           // (no seat named: the first empty seat without an invitation)
        if (!Number.isInteger(seat) || (seat as number) < 1 || (seat as number) >= SEATS || lob.seats[seat as number] !== null) throw new LobbyError("There is no empty seat to invite a player to.", 409, "no_empty_seat");
        if (this.pendingOn(lob, seat as number)) throw new LobbyError("That seat has an invitation out: wait for the answer or cancel it.", 409, "no_empty_seat");
        lob.invites.push({ id: crypto.randomUUID().replace(/-/g, "").slice(0, 12), to_id: tid, to_name: tname, seat: seat as number, status: "pending", at: this.now() });
        return this.view(lob, a);
    }

    private cancelInvite(a: Account, id: string, inviteId: string): any {
        const lob = this.get(id);
        this.needHost(lob, a);
        lob.invites = lob.invites.filter((i) => i.id !== inviteId);
        return this.view(lob, a);
    }

    private answer(a: Account, inviteId: string, accept: boolean): any {
        this.sweep(); this.heartbeat(a);
        for (const lob of this.lobbies.values()) {
            const inv = lob.invites.find((i) => i.id === inviteId && i.to_id === a.id && i.status === "pending");
            if (!inv) continue;
            if (accept) { this.joinLobby(lob, a, inv.seat); return { lobby: lob.id, accepted: true }; }       // (throws when the lobby is full or has started: the page shows that it is gone)
            inv.status = "declined";
            this.tell(lob.seats[0]!.id, { type: "declined", lobby: lob.id, by: a.username, message: `${a.username} declined your invitation.` });
            return { lobby: lob.id, accepted: false };
        }
        throw new LobbyError("That invitation is no longer open.", 404, "no_invite");
    }

    private inbox(a: Account): any {
        this.heartbeat(a); this.sweep();
        const invites = [...this.lobbies.values()].filter((l) => l.status === "open").flatMap((lob) => lob.invites.filter((i) => i.status === "pending" && i.to_id === a.id).map((i) => ({
            id: i.id, lobby: lob.id, host: lob.seats[0]!.username, mode: lob.mode, mode_label: MODE_LABELS[lob.mode] ?? lob.mode, marine_worlds: lob.marine_worlds, rated: lob.rated })));
        const notices = this.notices.get(a.id) ?? [];
        if (this.notices.delete(a.id)) this.dirty = true;                 // (saved: the notices live in the storage too, and an object that wakes from it would hand them out again)
        return { invites, notices };
    }

    // ---- starting: Cloud Run makes the table between begin_start and finish_start ----
    private beginStart(a: Account, id: string): any {
        this.sweep();
        const lob = this.get(id);
        if (this.anyoneStarts(lob)) this.member(lob, a); else this.needHost(lob, a);
        this.needOpen(lob);
        if (!lob.seats.every((m) => m)) throw new LobbyError("Both seats must be taken before the game can start.", 409, "not_full");
        if (lob.scavenge && !lob.given) throw new LobbyError("The log of this game still has to be fetched from BGA.", 409, "needs_log");
        lob.status = "starting"; lob.starter = a.id;
        return { room: lob.room ?? null, mode: lob.mode, custom_map: lob.custom_map ?? null, ark_map: lob.ark_map ?? null, marine_worlds: lob.marine_worlds, map_options: mapOptions(lob.map_options, lob.bdw_maps), peaceful: !!lob.peaceful, promo_cards: !!lob.promo_cards, time_control: lob.time_control ?? null, rated: lob.rated, seats: lob.seats.map((m) => ({ ...m! })), ...(lob.scavenge ? { scavenge: lob.scavenge, given: lob.given, sides: lob.sides } : {}) };
    }
    private finishStart(id: string, gameId: string, tokens: Record<string, string>): any {
        const lob = this.get(id);
        lob.status = "started"; lob.started_at = this.now(); lob.game = { game_id: gameId, tokens: { ...tokens } };
        delete lob.given;                                                    // (the table has it now)
        if (turnBased(lob)) lob.seats.forEach((m, k) => { if (m!.id !== lob.starter) this.tell(m!.id, { type: "started", lobby: lob.id, game_id: gameId, message: `Your turn-based game against ${lob.seats[1 - k]!.username} has started.` }); });
        for (const i of lob.invites) if (i.status === "pending") i.status = "expired";
        return { ok: true };
    }
    /** The game of a started lobby is not played any more: it leaves the list of the games in progress. */
    private over(gameId: string): any {
        for (const lob of this.lobbies.values()) if (lob.status === "started" && lob.game?.game_id === gameId && !lob.over) lob.over = this.now();
        return { ok: true };
    }
    private abortStart(id: string): any {
        const lob = this.lobbies.get(id);
        if (lob && lob.status === "starting") { lob.status = "open"; lob.fetching = false; }
        return { ok: true };
    }
}
