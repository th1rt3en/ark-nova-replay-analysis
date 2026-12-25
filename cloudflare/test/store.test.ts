import { applyD1Migrations } from "cloudflare:test";
import { env, exports } from "cloudflare:workers";
import { beforeAll, describe, expect, it } from "vitest";
import { sign } from "../src/auth";

beforeAll(async () => { await applyD1Migrations(env.DB, env.TEST_MIGRATIONS); });

const fetchWorker = (path: string, init?: RequestInit) => (exports as any).default.fetch(new Request("http://live" + path, init));
async function op(name: string, args: Record<string, unknown>): Promise<{ status: number; body: any }> {
    const path = "/internal/store/" + name, body = JSON.stringify(args);
    const res = await fetchWorker(path, { method: "POST", body, headers: await sign("test-secret", "POST", path, body) });
    return { status: res.status, body: await res.json() };
}
const account = (username: string, extra: Record<string, unknown> = {}) => ({ id_source: "new", username, username_lower: username.toLowerCase(), password_hash: "h", recovery_hash: "r", created_at: "2026-10-10T00:00:00+00:00", last_login_at: "", bga_elo_seed: null, rating: 0, ...extra });

describe("the signature", () => {
    it("is required, fresh and for this path", async () => {
        const path = "/internal/store/acct.by_id", body = '{"id":"x"}';
        expect((await fetchWorker(path, { method: "POST", body })).status).toBe(403);
        expect((await fetchWorker(path, { method: "POST", body, headers: await sign("wrong", "POST", path, body) })).status).toBe(403);
        expect((await fetchWorker(path, { method: "POST", body, headers: await sign("test-secret", "POST", "/internal/store/acct.by_username", body) })).status).toBe(403);
        expect((await fetchWorker(path, { method: "POST", body, headers: await sign("test-secret", "POST", path, body, Math.floor(Date.now() / 1000) - 3600) })).status).toBe(403);
        expect((await fetchWorker(path, { method: "GET" })).status).toBe(405);
        expect((await op("no.such_op", {})).status).toBe(404);
    });
});

describe("accounts", () => {
    it("allocates P ids in order and refuses a taken username without using a number", async () => {
        const a = await op("acct.create", { account: account("Alice"), bga_id: null });
        const b = await op("acct.create", { account: account("Bob"), bga_id: null });
        expect([a.body.result.id, b.body.result.id]).toEqual(["P1", "P2"]);
        const dup = await op("acct.create", { account: account("alice"), bga_id: null });
        expect(dup.status).toBe(409);
        expect(dup.body.error).toBe("username_taken");
        expect((await op("acct.create", { account: account("Carol"), bga_id: null })).body.result.id).toBe("P3");
    });

    it("takes a BGA id once", async () => {
        const x = await op("acct.create", { account: account("Xiao93", { bga_elo_seed: 447.53, rating: 447.53 }), bga_id: "89107474" });
        expect(x.body.result).toMatchObject({ id: "89107474", id_source: "bga", rating: 447.53, bga_elo_seed: 447.53 });
        const again = await op("acct.create", { account: account("Another"), bga_id: "89107474" });
        expect(again.status).toBe(409);
        expect(again.body.error).toBe("id_taken");
        expect((await op("acct.held_ids", { ids: ["89107474", "5", "P1"] })).body.result.sort()).toEqual(["89107474", "P1"]);
        expect((await op("acct.held_ids", { ids: [] })).body.result).toEqual([]);
    });

    it("gives the usernames of a list of ids in one call", async () => {
        const r = (await op("acct.usernames", { ids: ["P1", "89107474", "nope"] })).body.result;
        expect(r.sort((a: any, b: any) => a.id.localeCompare(b.id))).toEqual([{ id: "89107474", username: "Xiao93" }, { id: "P1", username: "Alice" }]);
        expect((await op("acct.usernames", { ids: [] })).body.result).toEqual([]);
        const many = [...Array.from({ length: 250 }, (_, i) => `name:${i}`), "P1", "89107474"];   // (more than D1's 100 bound values: an archived circuit's players)
        expect((await op("acct.usernames", { ids: many })).body.result.length).toBe(2);
    });

    it("finds, updates and keeps sessions", async () => {
        const got = (await op("acct.by_username", { username_lower: "alice" })).body.result;
        expect(got).toMatchObject({ id: "P1", username: "Alice" });
        expect((await op("acct.by_id", { id: "nope" })).body.result).toBeNull();
        await op("acct.set_passwords", { id: "P1", password_hash: "h2", recovery_hash: "r2" });
        await op("acct.touch_login", { id: "P1", at: "2026-10-11T00:00:00+00:00" });
        expect((await op("acct.by_id", { id: "P1" })).body.result).toMatchObject({ password_hash: "h2", recovery_hash: "r2", last_login_at: "2026-10-11T00:00:00+00:00" });
        for (const t of ["t1", "t2"]) await op("acct.add_session", { session: { token_hash: t, account_id: "P1", created_at: "c", expires_at: "e", user_agent: "ua" } });
        await op("acct.extend_session", { token_hash: "t1", expires_at: "later" });
        expect((await op("acct.get_session", { token_hash: "t1" })).body.result).toMatchObject({ account_id: "P1", expires_at: "later" });
        await op("acct.delete_session", { token_hash: "t1" });
        expect((await op("acct.get_session", { token_hash: "t1" })).body.result).toBeNull();
        await op("acct.delete_sessions_of", { account_id: "P1" });
        expect((await op("acct.get_session", { token_hash: "t2" })).body.result).toBeNull();
    });

    it("refuses what it cannot read", async () => {
        expect((await op("acct.by_id", { id: 5 })).status).toBe(422);
    });
});

const puzzle = (game: string, day: string, source: number) => ({ game_key: game, day, source_ref: source, moment: '{"seat":1}', builder_version: "1", public_cache: '{"cards":[]}', created_at: "t", answer_cache: '{"keep":["a"]}' });
const sub = (game: string, day: string, account: string | null, anon: string | null, score: number, at = "2026-10-10T10:00:00+00:00") => ({ game_key: game, day, account_id: account, anon_id: anon, payload: '{"picks":[]}', score, detail: "{}", submitted_at: at });

describe("mini games", () => {
    it("creates a puzzle once per game and day and remembers the source", async () => {
        expect((await op("mg.create_puzzle", { puzzle: puzzle("g", "2026-10-10", 111) })).body.result).toBe(true);
        expect((await op("mg.create_puzzle", { puzzle: puzzle("g", "2026-10-10", 222) })).body.result).toBe(false);
        expect((await op("mg.used_sources", { game_key: "g" })).body.result).toEqual([111]);                       // the refused one was not remembered
        expect((await op("mg.create_puzzle", { puzzle: puzzle("h", "2026-10-10", 111) })).body.result).toBe(true);   // another game may use the same table
        expect((await op("mg.get_puzzle", { game_key: "g", day: "2026-10-10" })).body.result).toMatchObject({ source_ref: 111, moment: '{"seat":1}', answer_cache: '{"keep":["a"]}' });
        expect((await op("mg.get_puzzle", { game_key: "g", day: "2026-10-11" })).body.result).toBeNull();
        await op("mg.set_public_cache", { game_key: "g", day: "2026-10-10", public_cache: '{"v":2}', builder_version: "2" });
        expect((await op("mg.get_puzzle", { game_key: "g", day: "2026-10-10" })).body.result).toMatchObject({ public_cache: '{"v":2}', builder_version: "2", answer_cache: null });      // a new payload clears the answer
        await op("mg.set_answer_cache", { game_key: "g", day: "2026-10-10", answer_cache: '{"keep":["b"]}' });
        expect((await op("mg.get_puzzle", { game_key: "g", day: "2026-10-10" })).body.result.answer_cache).toBe('{"keep":["b"]}');
        await op("mg.create_puzzle", { puzzle: puzzle("g", "2026-10-12", 333) });
        expect((await op("mg.puzzle_days", { game_key: "g", month: "2026-10" })).body.result).toEqual(["2026-10-10", "2026-10-12"]);
        expect((await op("mg.puzzle_days", { game_key: "g", month: "2026-09" })).body.result).toEqual([]);
    });

    it("accepts one submission per account and per anonymous id", async () => {
        expect((await op("mg.add_submission", { submission: sub("g", "2026-10-10", "P1", null, 3) })).body.result).toBe(true);
        expect((await op("mg.add_submission", { submission: sub("g", "2026-10-10", "P1", null, 4) })).body.result).toBe(false);
        expect((await op("mg.add_submission", { submission: sub("g", "2026-10-10", null, "anon-1", 2) })).body.result).toBe(true);
        expect((await op("mg.add_submission", { submission: sub("g", "2026-10-10", null, "anon-1", 2) })).body.result).toBe(false);
        expect((await op("mg.add_submission", { submission: sub("g", "2026-10-11", "P1", null, 1, "2026-11-01T00:00:00+00:00") })).body.result).toBe(true);
        expect((await op("mg.get_submission", { game_key: "g", day: "2026-10-10", account_id: "P1", anon_id: null })).body.result.score).toBe(3);
        expect((await op("mg.get_submission", { game_key: "g", day: "2026-10-10", account_id: null, anon_id: "anon-1" })).body.result.score).toBe(2);
        expect((await op("mg.get_submission", { game_key: "g", day: "2026-10-10", account_id: null, anon_id: "anon-2" })).body.result).toBeNull();
        expect((await op("mg.get_submission", { game_key: "g", day: "2026-10-10", account_id: null, anon_id: null })).body.result).toBeNull();
    });

    it("gives the scores of a player for a month of puzzles in one call", async () => {
        expect((await op("mg.player_scores", { game_key: "g", month: "2026-10", account_id: "P1", anon_id: null })).body.result.map((r: any) => [r.day, r.score]).sort()).toEqual([["2026-10-10", 3], ["2026-10-11", 1]]);
        expect((await op("mg.player_scores", { game_key: "g", month: "2026-10", account_id: null, anon_id: "anon-1" })).body.result.map((r: any) => [r.day, r.score])).toEqual([["2026-10-10", 2]]);
        expect((await op("mg.player_scores", { game_key: "g", month: "2026-09", account_id: "P1", anon_id: null })).body.result).toEqual([]);
        expect((await op("mg.player_scores", { game_key: "g", month: "2026-10", account_id: null, anon_id: null })).body.result).toEqual([]);
    });

    it("lists submissions by day, by the month of the submission and by ranked only", async () => {
        const all = (await op("mg.submissions", { game_key: "g" })).body.result;
        expect(all.length).toBe(3);
        expect((await op("mg.submissions", { game_key: "g", day: "2026-10-10" })).body.result.length).toBe(2);
        expect((await op("mg.submissions", { game_key: "g", month: "2026-11" })).body.result.length).toBe(1);
        expect((await op("mg.submissions", { game_key: "g", ranked_only: true })).body.result.every((r: any) => r.account_id !== null)).toBe(true);
    });

    it("purges one game and leaves the others", async () => {
        await op("mg.purge", { game_key: "g" });
        expect((await op("mg.submissions", { game_key: "g" })).body.result).toEqual([]);
        expect((await op("mg.used_sources", { game_key: "g" })).body.result).toEqual([]);
        expect((await op("mg.get_puzzle", { game_key: "h", day: "2026-10-10" })).body.result).toMatchObject({ source_ref: 111 });
    });
});

describe("ratings", () => {
    const acct = async (name: string, rating = 0) => (await op("acct.create", { account: account(name, { rating }), bga_id: null })).body.result.id as string;
    const ch = (game: string, a: string, b: string, seat: number, result: number, before: number, after: number) => ({ account_id: a, seat, opponent_id: b, result, before, after, at: "2026-10-11T10:00:00+00:00", k: 40 });
    const pair = (game: string, a: string, b: string, ra: number, rb: number, na: number, nb: number) => ({ game_id: game, changes: [ch(game, a, b, 0, 1, ra, na), ch(game, b, a, 1, 0, rb, nb)] });

    it("applies a game once, moves both ratings and refuses what is stale", async () => {
        const a = await acct("RateA"), b = await acct("RateB"), c = await acct("RateC");
        expect((await op("rating.commit", pair("G1", a, b, 0, 0, 10, -10))).body.result).toBe("applied");
        expect((await op("rating.of", { ids: [a, b, "nope"] })).body.result.sort((x: any, y: any) => x.id.localeCompare(y.id))).toEqual([{ id: a, rating: 10, rated_games: 1, rated_wins: 1 }, { id: b, rating: -10, rated_games: 1, rated_wins: 0 }].sort((x, y) => x.id.localeCompare(y.id)));
        expect((await op("rating.commit", pair("G1", a, b, 10, -10, 20, -20))).body.result).toBe("exists");           // the same game again
        expect((await op("rating.of", { ids: [a] })).body.result[0].rating).toBe(10);
        expect((await op("rating.commit", pair("G2", a, c, 0, 0, 10, -10))).body.result).toBe("changed");               // a's rating is 10 now, not 0
        expect((await op("rating.changes", { game_id: "G2" })).body.result).toEqual([]);
        expect((await op("rating.of", { ids: [c] })).body.result[0]).toEqual({ id: c, rating: 0, rated_games: 0, rated_wins: 0 });
        const rows = (await op("rating.changes", { game_id: "G1" })).body.result;
        expect(rows.map((r: any) => [r.account_id, r.result, r.rating_before, r.rating_after, r.delta, r.k])).toEqual([[a, 1, 0, 10, 10, 40], [b, 0, 0, -10, -10, 40]]);
        expect((await op("rating.history", { account_id: a, limit: 5 })).body.result.map((r: any) => r.game_id)).toEqual(["G1"]);
    });

    it("keeps the tables of an account, fills in the opponent and marks the end", async () => {
        const a = await acct("TabA"), b = await acct("TabB");
        await op("tables.add", { account_id: a, game_id: "T1", seat: 0, opponent_id: "", rated: 0, created_at: "2026-11-08T10:00:00+00:00" });
        await op("tables.add", { account_id: a, game_id: "T1", seat: 0, opponent_id: b, rated: 0, created_at: "2026-11-08T10:00:00+00:00" });
        await op("tables.add", { account_id: b, game_id: "T1", seat: 1, opponent_id: a, rated: 0, created_at: "2026-11-08T10:00:00+00:00" });
        await op("tables.add", { account_id: a, game_id: "T2", seat: 1, opponent_id: b, rated: 1, created_at: "2026-11-08T11:00:00+00:00" });
        expect((await op("tables.list", { account_id: a, limit: 10 })).body.result.map((r: any) => [r.game_id, r.opponent_id, r.rated, r.status])).toEqual([["T2", b, 1, "live"], ["T1", b, 0, "live"]]);
        await op("tables.finish", { game_id: "T1", status: "finished", ended_at: "2026-11-08T10:30:00+00:00", results: { [a]: "win", [b]: "loss" } });
        const done = (await op("tables.list", { account_id: a, limit: 10 })).body.result.find((r: any) => r.game_id === "T1");
        expect([done.status, done.result]).toEqual(["finished", "win"]);
        expect((await op("tables.list", { account_id: b, limit: 10 })).body.result[0].result).toBe("loss");
    });

    it("lists the board and anonymizes a deleted account", async () => {
        const a = await acct("BoardA", 300), b = await acct("BoardB", 200);
        for (let i = 0; i < 5; i++) await op("rating.commit", pair("B" + i, a, b, i === 0 ? 300 : 300 + i * 10 - 10, i === 0 ? 200 : 200 - i * 10 + 10, 300 + i * 10, 200 - i * 10));
        const board = (await op("rating.board", { min_games: 5, limit: 10 })).body.result;
        expect(board.map((r: any) => r.username)).toEqual(["BoardA", "BoardB"]);
        await op("acct.delete", { id: a, at: "2026-10-12T00:00:00+00:00" });
        expect((await op("rating.board", { min_games: 5, limit: 10 })).body.result.map((r: any) => r.username)).toEqual(["BoardB"]);
        const gone = (await op("acct.by_id", { id: a })).body.result;
        expect(gone).toMatchObject({ username: "Deleted player", username_lower: "deleted:" + a, password_hash: "", recovery_hash: "" });
        expect(gone.deleted_at).toBeTruthy();
        expect((await op("acct.by_username", { username_lower: "boarda" })).body.result).toBeNull();
        expect((await op("rating.changes", { game_id: "B0" })).body.result.length).toBe(2);
    });
});

describe("saved maps", () => {
    const make = (acct: string, name: string, limit = 3) => op("cmap.create", { account_id: acct, name, data: '{"x":1}', at: "2026-11-02T10:00:00Z", limit });

    it("numbers the maps M1, M2 ..., keeps at most `limit` per account and moves the counter only when a map is saved", async () => {
        const made = [(await make("u1", "One")).body.result, (await make("u1", "Two")).body.result, (await make("u1", "Three")).body.result];
        expect(made.map((m) => m.id)).toEqual(["M1", "M2", "M3"]);
        expect((await make("u1", "Four")).body.result).toBeNull();                                  // (the limit: nothing is written, no number is used)
        expect((await make("u2", "Other")).body.result.id).toBe("M4");
        expect((await op("cmap.of", { account_id: "u1" })).body.result.map((m: any) => m.name)).toEqual(["Three", "Two", "One"]);
        expect((await op("cmap.get", { id: "M2" })).body.result).toMatchObject({ account_id: "u1", name: "Two", data: '{"x":1}' });
    });

    it("changes and deletes a map only for its owner", async () => {
        const id = (await make("u3", "Mine")).body.result.id;
        expect((await op("cmap.update", { account_id: "u9", id, name: "Stolen", data: "{}", at: "t" })).body.result).toBeNull();
        expect((await op("cmap.update", { account_id: "u3", id, name: "Renamed", data: "{}", at: "2026-11-03T00:00:00Z" })).body.result).toMatchObject({ name: "Renamed", data: "{}", updated_at: "2026-11-03T00:00:00Z" });
        expect((await op("cmap.delete", { account_id: "u9", id })).body.result).toBe(false);
        expect((await op("cmap.delete", { account_id: "u3", id })).body.result).toBe(true);
        expect((await op("cmap.get", { id })).body.result).toBeNull();
        expect((await make("u3", "Again")).body.result.id).not.toBe(id);                             // (an id is not used twice)
    });
});

describe("roles", () => {
    it("grants, keeps the last admin, revokes and grants again", async () => {
        const res = async (name: string, a: Record<string, unknown>) => (await op(name, a)).body.result;
        expect(await res("role.grant", { account_id: "r1", role: "admin", by: "script", at: "2026-12-12T10:00:00" })).toBe(true);
        expect(await res("role.grant", { account_id: "r1", role: "admin", by: "script", at: "2026-12-12T10:01:00" })).toBe(false);
        expect(await res("role.revoke", { account_id: "r1", role: "admin", by: "r1", at: "t" })).toBe("last_admin");
        expect(await res("role.revoke", { account_id: "r2", role: "admin", by: "r1", at: "t" })).toBe("absent");
        await res("role.grant", { account_id: "r2", role: "admin", by: "r1", at: "2026-12-12T10:02:00" });
        await res("role.grant", { account_id: "r2", role: "caster", by: "r1", at: "2026-12-12T10:03:00" });
        expect(await res("role.revoke", { account_id: "r1", role: "admin", by: "r2", at: "2026-12-12T10:04:00" })).toBe("revoked");
        expect(await res("role.of", { account_id: "r1" })).toEqual([]);
        expect(await res("role.of", { account_id: "r2" })).toEqual(["admin", "caster"]);
        expect(await res("role.revoke", { account_id: "r2", role: "admin", by: "r2", at: "t" })).toBe("last_admin");
        expect(await res("role.grant", { account_id: "r1", role: "admin", by: "r2", at: "2026-12-12T10:05:00" })).toBe(true);
        expect((await res("role.holders", {})).map((h: any) => [h.account_id, h.role])).toEqual([["r2", "admin"], ["r1", "admin"], ["r2", "caster"]]);
    });

    it("keeps the audit log newest first", async () => {
        await op("audit.add", { at: "2026-12-12T11:00:00", actor_id: "script", action: "grant", target_id: "r1", detail: '{"role":"admin"}' });
        await op("audit.add", { at: "2026-12-12T11:01:00", actor_id: "r1", action: "grant", target_id: "r2", detail: '{"role":"caster"}' });
        const rows = (await op("audit.list", { limit: 2 })).body.result;
        expect(rows.map((r: any) => r.target_id)).toEqual(["r2", "r1"]);
    });
});

describe("tournament documents", () => {
    it("numbers ids per kind, refuses a stale write and lists by tournament and by player", async () => {
        const res = async (name: string, a: Record<string, unknown>) => (await op(name, a)).body.result;
        expect([await res("tdoc.next_id", { kind: "match" }), await res("tdoc.next_id", { kind: "match" }), await res("tdoc.next_id", { kind: "tournament" })]).toEqual(["TM1", "TM2", "TR1"]);
        expect((await op("tdoc.next_id", { kind: "lobby" })).status).toBe(422);
        expect([await res("tdoc.next_id", { kind: "entrant" }), await res("tdoc.next_id", { kind: "stage" }), await res("tdoc.next_id", { kind: "audit" })]).toEqual(["TE1", "TG1", "TA1"]);
        const doc = (status: string) => ({ kind: "match", id: "TM1", data: JSON.stringify({ status }), tournament_id: "TR1", account_a: "P1", account_b: "P2", status, at: "t" });
        expect(await res("tdoc.put", { ...doc("open"), expected: 0 })).toBe(1);
        expect(await res("tdoc.put", { ...doc("again"), expected: 0 })).toBeNull();
        expect(await res("tdoc.put", { ...doc("started"), expected: 1 })).toBe(2);
        expect(await res("tdoc.put", { ...doc("late"), expected: 1 })).toBeNull();
        expect(await res("tdoc.get", { kind: "match", id: "TM1" })).toEqual({ data: '{"status":"started"}', version: 2 });
        expect((await res("tdoc.list", { kind: "match", account: "P2", limit: 10 })).length).toBe(1);
        expect(await res("tdoc.list", { kind: "match", tournament_id: "TR9", limit: 10 })).toEqual([]);
    });

    it("reserves ids in a block and writes many new documents at once (the archive import)", async () => {
        const res = async (name: string, a: Record<string, unknown>) => (await op(name, a)).body.result;
        expect(await res("tdoc.next_id", { kind: "series" })).toBe("TS1");
        expect(await res("tdoc.reserve", { kind: "series", n: 3 })).toBe("TS2");
        expect(await res("tdoc.next_id", { kind: "series" })).toBe("TS5");
        expect((await op("tdoc.reserve", { kind: "series", n: 0 })).status).toBe(422);
        const docs = ["TS2", "TS3", "TS4"].map((id) => ({ kind: "series", id, data: JSON.stringify({ id }), tournament_id: "TR7", account_a: "11", account_b: "12", status: "finished" }));
        expect(await res("tdoc.put_new_many", { at: "t", docs })).toBe(3);
        expect(await res("tdoc.put_new_many", { at: "t", docs: [{ ...docs[0], data: '{"changed":1}' }] })).toBe(1);       // (one that exists stays as it is)
        expect(await res("tdoc.get", { kind: "series", id: "TS2" })).toEqual({ data: '{"id":"TS2"}', version: 1 });
        expect((await res("tdoc.list", { kind: "series", tournament_id: "TR7", limit: 5000 })).length).toBe(3);
    });

    it("lists the registrations of a match by ref_id and status", async () => {
        const res = async (name: string, a: Record<string, unknown>) => (await op(name, a)).body.result;
        expect(await res("tdoc.next_id", { kind: "registration" })).toBe("CR1");
        const reg = (id: string, ref: string, status: string) => ({ kind: "registration", id, data: JSON.stringify({ id, status }), tournament_id: "TR1", account_a: "P5", ref_id: ref, status, at: "t", expected: 0 });
        await res("tdoc.put", reg("CR1", "TM1", "pending"));
        await res("tdoc.put", reg("CR2", "TM1", "approved"));
        await res("tdoc.put", reg("CR3", "TS1", "pending"));
        expect((await res("tdoc.list", { kind: "registration", ref_id: "TM1", limit: 10 })).length).toBe(2);
        expect((await res("tdoc.list", { kind: "registration", status: "pending", limit: 10 })).map((r: any) => JSON.parse(r.data).id)).toEqual(["CR1", "CR3"]);
        expect((await res("tdoc.list", { kind: "registration", ref_id: "TM1", status: "approved", limit: 10 })).length).toBe(1);
    });
});

describe("cast audit and sessions", () => {
    it("counts failures, keeps the latest lock row and the sessions", async () => {
        const res = async (name: string, a: Record<string, unknown>) => (await op(name, a)).body.result;
        const row = (at: string, account_id: string, outcome: string, addr_hash = "h1") => res("cast.audit_add", { at, account_id, game_id: "E1", addr_hash, outcome, reason: "passphrase" });
        await row("2026-12-12T10:00:00+00:00", "P1", "fail");
        await row("2026-12-12T10:05:00+00:00", "P1", "fail");
        await row("2026-12-12T10:06:00+00:00", "P2", "fail", "h2");
        expect(await res("cast.count", { since: "2026-12-12T10:01:00+00:00", outcome: "fail", account_id: "P1", game_id: "E1" })).toBe(1);
        expect(await res("cast.count", { since: "2026-12-12T09:00:00+00:00", outcome: "fail", addr_hash: "h2" })).toBe(1);
        expect(await res("cast.lock_state", { account_id: "P1", game_id: "E1" })).toBeNull();
        await row("2026-12-12T10:07:00+00:00", "P1", "locked");
        await row("2026-12-12T10:08:00+00:00", "P1", "cleared");
        expect(await res("cast.lock_state", { account_id: "P1", game_id: "E1" })).toEqual({ outcome: "cleared", at: "2026-12-12T10:08:00+00:00" });
        expect((await res("cast.audit_list", { game_id: "E1", limit: 2 })).map((r: any) => r.outcome)).toEqual(["cleared", "locked"]);
        await res("cast.session_add", { token_hash: "th", account_id: "P1", game_id: "E1", registration_id: "CR1", at: "t" });
        await res("cast.session_add", { token_hash: "th", account_id: "P1", game_id: "E1", registration_id: "CR1", at: "t" });   // (a repeat after a lost answer changes nothing)
        expect((await res("cast.session_get", { token_hash: "th" })).registration_id).toBe("CR1");
        expect(await res("cast.session_get", { token_hash: "nope" })).toBeNull();
    });
});

describe("email accounts and Google links (migrations/0009)", () => {
    const res = async (name: string, a: Record<string, unknown>) => (await op(name, a)).body.result;
    const withEmail = (username: string, email: string, confirmed = "") => account(username, { email, email_lower: email.toLowerCase(), email_confirmed_at: confirmed });

    it("keeps one account per email, the name reported first when both are taken", async () => {
        const a = await res("acct.create", { account: withEmail("Mailer1", "M1@example.test"), bga_id: null });
        expect([a.email, a.email_lower, a.email_confirmed_at]).toEqual(["M1@example.test", "m1@example.test", ""]);
        const dup = await op("acct.create", { account: withEmail("Mailer2", "m1@EXAMPLE.test"), bga_id: null });
        expect([dup.status, dup.body.error]).toEqual([409, "email_taken"]);
        const both = await op("acct.create", { account: withEmail("mailer1", "m1@example.test"), bga_id: null });
        expect(both.body.error).toBe("username_taken");
        expect((await res("acct.by_email", { email_lower: "m1@example.test" })).id).toBe(a.id);
        expect(await res("acct.by_email", { email_lower: "" })).toBeNull();
        const b = await res("acct.create", { account: withEmail("Mailer3", "m3@example.test"), bga_id: null });
        expect((await op("acct.set_email", { id: b.id, email: "M1@example.test", email_lower: "m1@example.test", confirmed_at: "" })).body.error).toBe("email_taken");
        await res("acct.set_email", { id: b.id, email: "New@example.test", email_lower: "new@example.test", confirmed_at: "t1" });
        expect((await res("acct.by_id", { id: b.id })).email_confirmed_at).toBe("t1");
    });

    it("confirms only the address the account still has", async () => {
        const a = await res("acct.create", { account: withEmail("Confirm1", "c1@example.test"), bga_id: null });
        expect(await res("acct.confirm_email", { id: a.id, email_lower: "other@example.test", at: "t" })).toBe(false);
        expect(await res("acct.confirm_email", { id: a.id, email_lower: "c1@example.test", at: "t2" })).toBe(true);
        expect(await res("acct.confirm_email", { id: a.id, email_lower: "c1@example.test", at: "t3" })).toBe(true);
        expect((await res("acct.by_id", { id: a.id })).email_confirmed_at).toBe("t2");                 // the first confirmation stays
    });

    it("uses a link once, before it expires, and a new link ends the older ones", async () => {
        const a = await res("acct.create", { account: withEmail("Token1", "t1@example.test"), bga_id: null });
        const add = (h: string, at: string) => res("etoken.add", { token_hash: h, account_id: a.id, purpose: "reset", email: "t1@example.test", created_at: at, expires_at: "2026-10-10T01:00:00" });
        await add("h1", "2026-10-10T00:00:00");
        await add("h2", "2026-10-10T00:10:00");
        expect(await res("etoken.use", { token_hash: "h1", purpose: "reset", at: "2026-10-10T00:20:00" })).toBeNull();      // ended by h2
        expect(await res("etoken.use", { token_hash: "h2", purpose: "confirm", at: "2026-10-10T00:20:00" })).toBeNull();    // another purpose
        expect(await res("etoken.use", { token_hash: "h2", purpose: "reset", at: "2026-10-10T02:00:00" })).toBeNull();      // expired
        expect((await res("etoken.use", { token_hash: "h2", purpose: "reset", at: "2026-10-10T00:30:00" })).account_id).toBe(a.id);
        expect(await res("etoken.use", { token_hash: "h2", purpose: "reset", at: "2026-10-10T00:31:00" })).toBeNull();      // once
        expect(await res("etoken.count", { account_id: a.id, purpose: "reset", since: "2026-10-10T00:05:00" })).toBe(1);
    });

    it("links one Google account per account and per subject", async () => {
        const a = await res("acct.create", { account: withEmail("Goo1", "g1@example.test", "t"), bga_id: null });
        const b = await res("acct.create", { account: withEmail("Goo2", "g2@example.test", "t"), bga_id: null });
        expect(await res("ident.add", { provider: "google", subject: "s1", account_id: a.id, email: "g1@example.test", at: "t" })).toBe(true);
        expect(await res("ident.add", { provider: "google", subject: "s1", account_id: b.id, email: "x", at: "t" })).toBe(false);
        expect(await res("ident.add", { provider: "google", subject: "s2", account_id: a.id, email: "x", at: "t" })).toBe(false);
        expect((await res("ident.get", { provider: "google", subject: "s1" })).account_id).toBe(a.id);
        expect((await res("ident.of", { account_id: a.id })).map((r: any) => r.subject)).toEqual(["s1"]);
        await res("acct.delete", { id: a.id, at: "t9" });
        expect(await res("ident.get", { provider: "google", subject: "s1" })).toBeNull();
        expect(await res("acct.by_email", { email_lower: "g1@example.test" })).toBeNull();
        expect(await res("ident.delete", { account_id: b.id, provider: "google" })).toBe(false);
    });

    it("purges the accounts never confirmed, and only those", async () => {
        const old = await res("acct.create", { account: { ...withEmail("Purge1", "p1@example.test"), created_at: "2026-01-01T00:00:00" }, bga_id: null });
        const kept = await res("acct.create", { account: { ...withEmail("Purge2", "p2@example.test", "t"), created_at: "2026-01-01T00:00:00" }, bga_id: null });
        const fresh = await res("acct.create", { account: { ...withEmail("Purge3", "p3@example.test"), created_at: "2026-06-01T00:00:00" }, bga_id: null });
        await res("acct.add_session", { session: { token_hash: "ps1", account_id: old.id, created_at: "t", expires_at: "t", user_agent: "" } });
        expect(await res("acct.purge_unconfirmed", { before: "2026-03-01T00:00:00", account_id: fresh.id })).toBe(0);
        expect(await res("acct.purge_unconfirmed", { before: "2026-03-01T00:00:00" })).toBeGreaterThanOrEqual(1);
        expect(await res("acct.by_id", { id: old.id })).toBeNull();
        expect(await res("acct.get_session", { token_hash: "ps1" })).toBeNull();
        expect((await res("acct.by_id", { id: kept.id })).id).toBe(kept.id);
        expect(await res("acct.purge_unconfirmed", { before: "9999", account_id: fresh.id })).toBe(1);
        expect(await res("acct.by_id", { id: fresh.id })).toBeNull();
    });
});

describe("the admin page's account picker (acct.search)", () => {
    const res = async (name: string, a: Record<string, unknown>) => (await op(name, a)).body.result;
    const make = (username: string, confirmed = "t0") => res("acct.create", { account: account(username, { email: username + "@pick.test", email_lower: username.toLowerCase() + "@pick.test", email_confirmed_at: confirmed }), bga_id: null });

    it("finds confirmed accounts by a part of the name or the start of the id, best first", async () => {
        await make("Pickali Baba");
        const alice = await make("Pickalice");
        await make("Bob Pickalison");
        await make("Pickalina", "");                                      // never confirmed: not offered
        const names = async (q: string, limit = 10) => ((await res("acct.search", { q, limit })) as any[]).map((r) => r.username);
        expect(await names("pickali")).toEqual(["Pickali Baba", "Pickalice", "Bob Pickalison"]);
        expect(await names("pickalice")).toEqual(["Pickalice"]);
        expect(await names("pickali", 2)).toEqual(["Pickali Baba", "Pickalice"]);
        expect(await names(String(alice.id).toLowerCase())).toContain("Pickalice");
        expect(await names("%")).toEqual([]);
        expect(await res("acct.search", { q: "" })).toEqual([]);
    });
});

describe("the profile pictures", () => {
    const make = async (name: string) => (await op("acct.create", { account: account(name, { email_confirmed_at: "t" }), bga_id: null })).body.result.id as string;
    const reserve = async (id: string, day = "2026-12-22") => (await op("avatar.reserve", { account_id: id, day, limit: 2 })).body.result;
    const save = async (id: string, avatar = "abc") => (await op("avatar.save", { account_id: id, avatar, data: "QUJD", at: "t" })).body.result;

    it("keeps one per account, at most so many a day", async () => {
        const id = await make("PicOne");
        expect((await op("acct.by_id", { id })).body.result.avatar).toBe("");
        expect(await save(id)).toBe(false);                                  // (nothing reserved)
        expect([await reserve(id), await save(id)]).toEqual(["ok", true]);
        expect((await op("acct.by_id", { id })).body.result.avatar).toBe("abc");
        expect((await op("avatar.get", { account_id: id })).body.result).toEqual({ avatar: "abc", data: "QUJD" });
        expect((await op("avatar.named", { names: ["picone", "nobody"] })).body.result).toEqual([{ username_lower: "picone", id, avatar: "abc" }]);
        expect([await reserve(id), await reserve(id), await reserve(id, "2026-12-23")]).toEqual(["ok", "limit", "ok"]);
        await op("avatar.remove", { account_id: id });
        expect((await op("avatar.get", { account_id: id })).body.result).toEqual({ avatar: "", data: "" });
        expect((await op("avatar.named", { names: ["picone"] })).body.result).toEqual([]);
        await op("avatar.remove", { account_id: id, avatar: "A514" });               // (an animal of the cards)
        expect((await op("avatar.get", { account_id: id })).body.result).toEqual({ avatar: "A514", data: "" });
    });

    it("blocks, allows again, and goes with the account", async () => {
        const id = await make("PicTwo");
        await reserve(id);
        await op("avatar.block", { account_id: id, blocked: 1 });
        expect([await reserve(id), await save(id)]).toEqual(["blocked", false]);
        const dir = async () => (await op("acct.directory", { q: "pictwo", role: "", sort: "name", descending: false, page: 0, size: 20 })).body.result.accounts[0];
        expect(await dir()).toMatchObject({ avatar: "", avatar_blocked: 1 });
        await op("avatar.block", { account_id: id, blocked: 0 });
        expect([await reserve(id), await save(id)]).toEqual(["ok", true]);
        expect(await dir()).toMatchObject({ avatar: "abc", avatar_blocked: 0 });
        await op("acct.delete", { id, at: "2026-12-22" });
        expect((await op("acct.by_id", { id })).body.result.avatar).toBe("");
        expect((await op("avatar.get", { account_id: id })).body.result).toBeNull();
        expect([await reserve(id), await save(id)]).toEqual(["ok", false]);
    });

    it("counts the uses of a counter up to its limit", async () => {
        const take = async (name: string, limit: number) => (await op("counter.take", { name, limit })).body.result;
        expect([await take("c1", 2), await take("c1", 2), await take("c1", 2), await take("c2", 1), await take("c3", 0)]).toEqual([true, true, false, true, false]);
    });
});
