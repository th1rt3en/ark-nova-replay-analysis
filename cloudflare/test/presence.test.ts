import { env, exports } from "cloudflare:workers";
import { describe, expect, it } from "vitest";
import { sign } from "../src/auth";

// the heartbeat of the pages and the count Cloud Run reads (src/presence.ts)
const fetchWorker = (path: string, init?: RequestInit) => (exports as any).default.fetch(new Request("http://live" + path, init));
const beat = (id: string, page = "replay") => fetchWorker("/presence", { method: "POST", body: JSON.stringify({ id, page }), headers: { "Content-Type": "text/plain" } });
async function online(args: Record<string, unknown> = {}): Promise<{ status: number; body: any }> {
    const path = "/internal/presence/online", body = JSON.stringify(args);
    const res = await fetchWorker(path, { method: "POST", body, headers: await sign("test-secret", "POST", path, body) });
    return { status: res.status, body: await res.json() };
}
const object = () => env.PRESENCE.get(env.PRESENCE.idFromName("presence")) as any;
const id = (n: number) => "visitor-" + String(n).padStart(10, "0");

describe("the presence of the pages", () => {
    it("takes a heartbeat from anywhere and only reads the count with the signature", async () => {
        const res = await beat(id(1));
        expect(res.status).toBe(204);
        expect(res.headers.get("Access-Control-Allow-Origin")).toBe("*");
        expect((await fetchWorker("/presence", { method: "OPTIONS" })).status).toBe(204);
        expect((await fetchWorker("/presence", { method: "GET" })).status).toBe(405);
        expect((await fetchWorker("/internal/presence/online", { method: "POST", body: "{}" })).status).toBe(403);
        expect((await fetchWorker("/internal/presence/online", { method: "GET" })).status).toBe(405);
    });

    it("counts each id once, by page, and forgets the ones not seen for three minutes", async () => {
        await object().advance(10 * 60 * 1000);                                                       // (the ids of the other tests are gone)
        const base = (await online()).body.result.online;
        expect(base).toBe(0);
        await beat(id(10), "replay"); await beat(id(11), "play"); await beat(id(10), "replay");            // (the same id twice is one person)
        let r = (await online()).body.result;
        expect(r.online - base).toBe(2);
        expect(r.by_page.play).toBeGreaterThanOrEqual(1);
        await object().advance(2 * 60 * 1000);
        await beat(id(11), "play");                                                                   // (id 11 is still there, id 10 is not)
        await object().advance(90 * 1000);
        r = (await online()).body.result;
        expect(r.online - base).toBe(1);
    });

    it("refuses an id that is no random id and files an unknown page as other", async () => {
        expect((await beat("short")).status).toBe(422);
        expect((await beat("x".repeat(60))).status).toBe(422);
        expect((await fetchWorker("/presence", { method: "POST", body: "not json" })).status).toBe(422);
        const before = (await online()).body.result.by_page.other;
        expect((await beat(id(20), "nonsense")).status).toBe(204);
        expect((await online()).body.result.by_page.other).toBe(before + 1);
    });

    it("keeps a sample of the count and answers with the busiest of each hour", async () => {
        for (let i = 30; i < 33; i++) await beat(id(i));
        await object().sample();
        const r = (await online({ hours: 3 })).body.result;
        expect(r.peak_24h).toBeGreaterThanOrEqual(3);
        expect(r.hourly_peaks.length).toBeGreaterThanOrEqual(1);
        expect(r.hourly_peaks.at(-1).peak).toBeGreaterThanOrEqual(3);
        expect(r.window_s).toBe(180);
        // the timeline: 5-minute samples for a short range, hourly ones for a long range
        expect(r.step_ms).toBe(300000);
        expect(r.samples.at(-1)).toMatchObject({ users: expect.any(Number), replay: expect.any(Number), play: expect.any(Number) });
        expect(r.samples.at(-1).users).toBeGreaterThanOrEqual(3);
        const long = (await online({ hours: 24 * 7 })).body.result;
        expect(long.step_ms).toBe(3600000);
        expect(long.samples.every((s: any) => s.at % 3600000 === 0)).toBe(true);
    });

    it("lets the history survive: an old sample is kept for two weeks, then dropped", async () => {
        await object().sample();
        await object().advance(15 * 24 * 3600 * 1000);
        await object().sample();
        const r = (await online({ hours: 24 * 14 })).body.result;
        expect(r.hourly_peaks.every((h: any) => h.hour > r.now - 14 * 24 * 3600 * 1000)).toBe(true);
    });
});

// the replays watched (the statistics page): a view from a replay page, the backfill from Cloud Run's request logs, the stats Cloud Run reads
const view = (vid: string, table: string, names: unknown = ["Alice", "Bob"]) => fetchWorker("/presence/view", { method: "POST", body: JSON.stringify({ id: vid, table, names }), headers: { "Content-Type": "text/plain" } });
async function signed(op: string, args: Record<string, unknown>, secret = "test-secret"): Promise<{ status: number; body: any }> {
    const path = "/internal/presence/" + op, body = JSON.stringify(args);
    const res = await fetchWorker(path, { method: "POST", body, headers: await sign(secret, "POST", path, body) });
    return { status: res.status, body: await res.json() };
}

describe("the replays watched", () => {
    it("takes a view from anywhere and reads the stats and imports only with the signature", async () => {
        const res = await view(id(100), "123456789");
        expect(res.status).toBe(204);
        expect(res.headers.get("Access-Control-Allow-Origin")).toBe("*");
        expect((await fetchWorker("/presence/view", { method: "OPTIONS" })).status).toBe(204);
        expect((await fetchWorker("/presence/view", { method: "GET" })).status).toBe(405);
        expect((await signed("stats", {}, "wrong")).status).toBe(403);
        expect((await signed("import", { rows: [] }, "wrong")).status).toBe(403);
        expect((await fetchWorker("/internal/presence/stats", { method: "POST", body: "{}" })).status).toBe(403);
    });

    it("refuses a bad visitor id or table id", async () => {
        expect((await view("short", "123")).status).toBe(422);
        expect((await view(id(101), "not-a-table")).status).toBe(422);
        expect((await view(id(101), "E12")).status).toBe(204);                                      // (a live table)
    });

    it("counts a reload within 30 minutes once, then again; tables, visitors and the players watched most", async () => {
        await object().advance(400 * 24 * 3600 * 1000);                                               // (the views of the other tests are out of a 1-day range)
        const base = (await signed("stats", { days: 1 })).body.result;
        expect(base.range.views).toBe(0);
        await view(id(110), "900000001", ["Ann", "Ben"]);
        await view(id(110), "900000001", ["Ann", "Ben"]);                                           // (a reload: the same view)
        await view(id(111), "900000001", ["Ann", "Ben"]);                                           // (another visitor)
        await view(id(111), "900000002", ["Ann", "Cid", "", 7, "x".repeat(80)]);                     // (names are cleaned: no empty, no number, at most 40 characters)
        let r = (await signed("stats", { days: 1 })).body.result;
        expect(r.range).toEqual({ views: 3, tables: 2, viewers: 2 });
        expect(r.top_players[0]).toEqual({ name: "Ann", views: 3, tables: 2 });
        expect(r.top_players.map((p: any) => p.name)).toEqual(["Ann", "Ben", "Cid", "x".repeat(40)]);
        expect(r.per_day.at(-1)).toMatchObject({ views: 3, tables: 2, viewers: 2, logged: 0 });
        expect(r.pages_from).toBeGreaterThan(0);
        await object().advance(31 * 60 * 1000);
        await view(id(110), "900000001", ["Ann", "Ben"]);                                           // (more than 30 minutes later: a new view)
        r = (await signed("stats", { days: 1 })).body.result;                                     // (a new view drops the cached answer)
        expect(r.range.views).toBe(4);
        expect(r.all_time.views).toBeGreaterThanOrEqual(r.range.views);
    });

    it("imports the backfill once: a second run replaces the first", async () => {
        const now = (await signed("stats", { days: 1 })).body.result.now;
        const rows = [{ at: now - 3 * 86400000, table: "800000001", names: ["Dee"] }, { at: now - 3 * 86400000 + 1000, table: "800000002", names: [] }, { at: now, table: "bad id", names: [] }];
        expect((await signed("import", { rows, clear: true })).body.result.imported).toBe(2);
        expect((await signed("import", { rows, clear: true })).body.result.imported).toBe(2);
        const r = (await signed("stats", { days: 7 })).body.result;
        const day = r.per_day.find((d: any) => d.logged > 0);
        expect(day).toMatchObject({ views: 2, tables: 2, viewers: 0, logged: 2 });
        expect(r.top_players.find((p: any) => p.name === "Dee")).toEqual({ name: "Dee", views: 1, tables: 1 });
        expect(r.logs_to).toBe(now - 3 * 86400000 + 1000);
    });

    it("counts the days in the viewer's time zone", async () => {
        const r0 = (await signed("stats", { days: 7, tz: 0 })).body.result, r9 = (await signed("stats", { days: 7, tz: 540 })).body.result;
        expect(r9.tz_min).toBe(540);
        for (const d of r9.per_day) expect(d.start).toBe(d.day * 86400000 - 540 * 60000);
        expect(r9.range.views).toBeGreaterThanOrEqual(r0.range.views - 3);
    });
});
