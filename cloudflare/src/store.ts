// The account and mini game tables in D1 (docs/accounts_plan.md), as named operations behind `POST /internal/store/<op>`, signed like the other internal routes.
// There is no SQL from outside: Cloud Run sends an operation and its arguments, this file holds every statement. The rules (names, passwords, scoring) stay in Cloud Run.
//
// An answer is `{ result }`; a refusal that the caller must tell apart is `{ error: "<code>" }` with status 409 (a taken username, a taken BGA id).

type Args = Record<string, any>;
type Op = (db: D1Database, a: Args) => Promise<unknown>;

const ACCOUNT_FIELDS = ["id", "id_source", "username", "username_lower", "password_hash", "recovery_hash", "created_at", "last_login_at", "bga_elo_seed", "rating", "rated_games", "rated_wins", "email", "email_lower", "email_confirmed_at"];

export class Conflict extends Error {
    constructor(public code: string) { super(code); }
}

const str = (v: unknown): string => { if (typeof v !== "string") throw new Error("a string was expected"); return v; };
const optStr = (v: unknown): string | null => (v === null || v === undefined ? null : str(v));
const num = (v: unknown): number => { if (typeof v !== "number" || !Number.isFinite(v)) throw new Error("a number was expected"); return v; };
const optNum = (v: unknown): number | null => (v === null || v === undefined ? null : num(v));
const strs = (v: unknown): string[] => { if (!Array.isArray(v)) throw new Error("a list was expected"); return v.map(str); };

const first = async (db: D1Database, sql: string, ...args: unknown[]) => (await db.prepare(sql).bind(...args).first()) ?? null;
// `SELECT <cols> FROM accounts WHERE id IN (...)` for any number of ids: D1 binds at most 100 values per statement, so the ids go in parts of 90 (one batch).
async function accountsIn<T>(db: D1Database, cols: string, ids: string[]): Promise<T[]> {
    if (!ids.length) return [];
    const parts: string[][] = [];
    for (let i = 0; i < ids.length; i += 90) parts.push(ids.slice(i, i + 90));
    const res = await db.batch(parts.map((p) => db.prepare(`SELECT ${cols} FROM accounts WHERE id IN (${p.map(() => "?").join(", ")})`).bind(...p)));
    return res.flatMap((r) => r.results as T[]);
}

async function createAccount(db: D1Database, a: Args): Promise<unknown> {
    const acc = a.account;
    const bgaId = optStr(a.bga_id);
    const values = [bgaId === null ? "new" : "bga", str(acc.username), str(acc.username_lower), str(acc.password_hash), str(acc.recovery_hash), str(acc.created_at), str(acc.last_login_at ?? ""), optNum(acc.bga_elo_seed), num(acc.rating ?? 0), 0, 0,
        str(acc.email ?? ""), str(acc.email_lower ?? ""), str(acc.email_confirmed_at ?? "")];
    const cols = ACCOUNT_FIELDS.join(", ");
    try {
        if (bgaId === null) {                                                      // a new player: the counter and the insert are one batch, so a refused name does not use a number
            await db.batch([
                db.prepare("INSERT INTO counters (name, value) VALUES ('account_p', 1) ON CONFLICT(name) DO UPDATE SET value = value + 1"),
                db.prepare(`INSERT INTO accounts (${cols}) SELECT 'P' || value, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ? FROM counters WHERE name = 'account_p'`).bind(...values),
            ]);
        } else {
            await db.prepare(`INSERT INTO accounts (${cols}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`).bind(bgaId, ...values).run();
        }
    } catch (e) {
        const m = String((e as Error).message);
        if (m.includes("accounts.username_lower")) throw new Conflict("username_taken");
        if (m.includes("accounts.email_lower")) {                                   // the name is reported first when both are taken (as the Python stores do)
            throw new Conflict((await first(db, "SELECT 1 AS x FROM accounts WHERE username_lower = ?", str(acc.username_lower))) ? "username_taken" : "email_taken");
        }
        if (m.includes("accounts.id")) throw new Conflict("id_taken");
        throw e;
    }
    return first(db, "SELECT * FROM accounts WHERE username_lower = ?", str(acc.username_lower));
}

const OPS: Record<string, Op> = {
    // ---- accounts
    "acct.create": createAccount,
    "acct.by_id": (db, a) => first(db, "SELECT * FROM accounts WHERE id = ?", str(a.id)),
    "acct.by_username": (db, a) => first(db, "SELECT * FROM accounts WHERE username_lower = ?", str(a.username_lower)),
    "acct.held_ids": async (db, a) => {
        const ids = strs(a.ids);
        if (!ids.length) return [];
        return (await accountsIn<{ id: string }>(db, "id", ids)).map((r) => r.id);
    },
    "acct.usernames": async (db, a) => {
        const ids = strs(a.ids);
        if (!ids.length) return [];
        return accountsIn<{ id: string; username: string }>(db, "id, username", ids);           // (an archived circuit names hundreds of players)
    },
    "acct.set_passwords": async (db, a) => { await db.prepare("UPDATE accounts SET password_hash = ?, recovery_hash = ? WHERE id = ?").bind(str(a.password_hash), str(a.recovery_hash), str(a.id)).run(); return null; },
    "acct.touch_login": async (db, a) => { await db.prepare("UPDATE accounts SET last_login_at = ? WHERE id = ?").bind(str(a.at), str(a.id)).run(); return null; },
    "acct.add_session": async (db, a) => {
        const s = a.session;
        await db.prepare("INSERT OR REPLACE INTO sessions (token_hash, account_id, created_at, expires_at, user_agent) VALUES (?, ?, ?, ?, ?)").bind(str(s.token_hash), str(s.account_id), str(s.created_at), str(s.expires_at), str(s.user_agent ?? "")).run();
        return null;
    },
    "acct.get_session": (db, a) => first(db, "SELECT * FROM sessions WHERE token_hash = ?", str(a.token_hash)),
    "acct.extend_session": async (db, a) => { await db.prepare("UPDATE sessions SET expires_at = ? WHERE token_hash = ?").bind(str(a.expires_at), str(a.token_hash)).run(); return null; },
    "acct.delete_session": async (db, a) => { await db.prepare("DELETE FROM sessions WHERE token_hash = ?").bind(str(a.token_hash)).run(); return null; },
    "acct.delete_sessions_of": async (db, a) => { await db.prepare("DELETE FROM sessions WHERE account_id = ?").bind(str(a.account_id)).run(); return null; },

    // ---- ratings, the ratings board, deleting an account
    "rating.of": async (db, a) => {
        const ids = strs(a.ids);
        if (!ids.length) return [];
        return accountsIn(db, "id, rating, rated_games, rated_wins", ids);
    },
    // The two changes of one game, all or nothing. Every statement is guarded: the first only when the game has no rating yet and both ratings are still the `before` ones, the others only when
    // the one before changed a row (`changes()`), so nothing is written twice and nothing is written half. Answers "applied", "exists" or "changed".
    "rating.commit": async (db, a) => {
        const game = str(a.game_id), ch = a.changes as any[];
        if (!Array.isArray(ch) || ch.length !== 2) throw new Error("two changes were expected");
        const ratingsStill = ch.map((c) => `(SELECT rating FROM accounts WHERE id = ?) = ?`).join(" AND ");
        const guardArgs = ch.flatMap((c) => [str(c.account_id), num(c.before)]);
        const insert = (c: any, first: boolean) => db.prepare(
            `INSERT INTO rating_history (game_id, account_id, seat, opponent_id, result, rating_before, rating_after, delta, k, at) SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ? WHERE ${first ? "NOT EXISTS (SELECT 1 FROM rating_history WHERE game_id = ?)" : "changes() > 0"} AND ${ratingsStill}`)
            .bind(game, str(c.account_id), num(c.seat), str(c.opponent_id), num(c.result), num(c.before), num(c.after), num(c.after) - num(c.before), num(c.k), str(c.at), ...(first ? [game] : []), ...guardArgs);
        const update = (c: any) => db.prepare("UPDATE accounts SET rating = ?, rated_games = rated_games + 1, rated_wins = rated_wins + ? WHERE id = ? AND changes() > 0 AND rating = ?")
            .bind(num(c.after), num(c.result) === 1 ? 1 : 0, str(c.account_id), num(c.before));
        const out = await db.batch([insert(ch[0], true), insert(ch[1], false), update(ch[0]), update(ch[1])]);
        if (out[0].meta.changes > 0 && out[1].meta.changes > 0 && out[2].meta.changes > 0 && out[3].meta.changes > 0) return "applied";
        return (await first(db, "SELECT 1 AS x FROM rating_history WHERE game_id = ?", game)) ? "exists" : "changed";
    },
    "rating.changes": async (db, a) => (await db.prepare("SELECT * FROM rating_history WHERE game_id = ? ORDER BY seat").bind(str(a.game_id)).all()).results,
    "rating.history": async (db, a) => (await db.prepare("SELECT * FROM rating_history WHERE account_id = ? ORDER BY at DESC LIMIT ?").bind(str(a.account_id), Math.min(100, num(a.limit))).all()).results,
    "tables.add": async (db, a) => {
        await db.prepare("INSERT INTO account_tables (account_id, game_id, seat, opponent_id, rated, created_at) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (account_id, game_id) DO UPDATE SET opponent_id = CASE WHEN excluded.opponent_id != '' THEN excluded.opponent_id ELSE opponent_id END")
            .bind(str(a.account_id), str(a.game_id), num(a.seat), str(a.opponent_id ?? ""), num(a.rated), str(a.created_at)).run();
        return null;
    },
    "tables.finish": async (db, a) => {
        const results = (a.results ?? {}) as Record<string, string>;
        const rows = (await db.prepare("SELECT account_id FROM account_tables WHERE game_id = ?").bind(str(a.game_id)).all()).results as { account_id: string }[];
        await db.batch(rows.map((r) => db.prepare("UPDATE account_tables SET status = ?, ended_at = ?, result = ? WHERE account_id = ? AND game_id = ?")
            .bind(str(a.status), str(a.ended_at), String(results[r.account_id] ?? ""), r.account_id, str(a.game_id))));
        return null;
    },
    "tables.list": async (db, a) => (await db.prepare("SELECT game_id, seat, opponent_id, rated, status, result, created_at, ended_at FROM account_tables WHERE account_id = ? ORDER BY created_at DESC LIMIT ?")
        .bind(str(a.account_id), Math.min(100, num(a.limit))).all()).results,
    "rating.board": async (db, a) => (await db.prepare("SELECT id, username, rating, rated_games, rated_wins FROM accounts WHERE rated_games >= ? AND deleted_at = '' ORDER BY rating DESC, rated_games DESC, id LIMIT ?")
        .bind(num(a.min_games), Math.min(200, num(a.limit))).all()).results,
    "acct.delete": async (db, a) => {
        const id = str(a.id);
        await db.batch([
            db.prepare("UPDATE accounts SET username = 'Deleted player', username_lower = ?, password_hash = '', recovery_hash = '', deleted_at = ?, email = '', email_lower = '', email_confirmed_at = '', avatar = '' WHERE id = ?")
                .bind("deleted:" + id, str(a.at), id),
            ...["sessions", "auth_identities", "email_tokens", "account_avatars"].map((t) => db.prepare(`DELETE FROM ${t} WHERE account_id = ?`).bind(id)),
        ]);
        return null;
    },

    // ---- email and other ways to log in (migrations/0009_email_identities.sql)
    "acct.by_email": (db, a) => first(db, "SELECT * FROM accounts WHERE email_lower = ? AND email_lower != ''", str(a.email_lower)),
    // the admin page's account picker (the same query as SEARCH_SQL in src/ark_nova/accounts/store.py): ?1 = the text, ?2 = its length, ?3 = the limit
    "acct.directory": async (db, a) => {
        const sort = str(a.sort);
        const column = new Map([
            ["name", "a.username_lower"], ["elo", "a.rating"],
            ["signup", "a.created_at"], ["lastOnline", "a.last_login_at"],
        ]).get(sort);
        if (!column) throw new Error("Unknown directory sort");
        const direction = a.descending === true ? "DESC" : "ASC";
        const where = `FROM accounts a WHERE a.deleted_at = ''
    AND (instr(a.username_lower, ?1) > 0 OR instr(lower(a.id), ?1) > 0)
    AND (?2 = '' OR EXISTS (SELECT 1 FROM account_roles r WHERE r.account_id = a.id AND r.revoked_at = '' AND r.role = ?2)
         OR (?2 = 'user' AND NOT EXISTS (SELECT 1 FROM account_roles r WHERE r.account_id = a.id AND r.revoked_at = '')))`;
        const q = str(a.q), role = str(a.role);
        const [count, rows] = await db.batch([
            db.prepare("SELECT COUNT(*) AS total " + where).bind(q, role),
            db.prepare(`SELECT a.id AS account_id, a.username, a.rating, a.created_at, a.last_login_at,
    a.email_confirmed_at != '' AS confirmed, a.avatar, COALESCE((SELECT v.blocked FROM account_avatars v WHERE v.account_id = a.id), 0) AS avatar_blocked,
    (SELECT group_concat(r.role) FROM account_roles r WHERE r.account_id = a.id AND r.revoked_at = '') AS roles ${where}
                ORDER BY (${column} = ''), ${column} ${direction}, a.username_lower, a.id LIMIT ?3 OFFSET ?4`)
                .bind(q, role, num(a.size), num(a.page) * num(a.size)),
        ]);
        return { total: (count.results[0] as { total: number } | undefined)?.total ?? 0, accounts: rows.results };
    },
    "acct.search": async (db, a) => {
        const q = str(a.q);
        if (!q) return [];
        const limit = Math.max(1, Math.min(25, Number(a.limit) || 10));
        return (await db.prepare("SELECT * FROM accounts WHERE deleted_at = '' AND email_confirmed_at != '' AND (instr(username_lower, ?1) > 0 OR substr(lower(id), 1, ?2) = ?1) "
            + "ORDER BY CASE WHEN username_lower = ?1 OR lower(id) = ?1 THEN 0 WHEN substr(username_lower, 1, ?2) = ?1 OR substr(lower(id), 1, ?2) = ?1 THEN 1 ELSE 2 END, "
            + "username_lower LIMIT ?3").bind(q, q.length, limit).all()).results;
    },
    "acct.set_email": async (db, a) => {
        try {
            await db.prepare("UPDATE accounts SET email = ?, email_lower = ?, email_confirmed_at = ? WHERE id = ?").bind(str(a.email), str(a.email_lower), str(a.confirmed_at), str(a.id)).run();
        } catch (e) {
            if (String((e as Error).message).includes("accounts.email_lower")) throw new Conflict("email_taken");
            throw e;
        }
        return null;
    },
    "acct.confirm_email": async (db, a) => {
        const id = str(a.id), lower = str(a.email_lower);
        if (!lower) return false;
        await db.prepare("UPDATE accounts SET email_confirmed_at = ? WHERE id = ? AND email_lower = ? AND email_confirmed_at = ''").bind(str(a.at), id, lower).run();
        return (await first(db, "SELECT 1 AS x FROM accounts WHERE id = ? AND email_lower = ?", id, lower)) !== null;
    },
    "ident.get": (db, a) => first(db, "SELECT * FROM auth_identities WHERE provider = ? AND subject = ?", str(a.provider), str(a.subject)),
    "ident.of": async (db, a) => (await db.prepare("SELECT * FROM auth_identities WHERE account_id = ? ORDER BY provider").bind(str(a.account_id)).all()).results,
    "ident.add": async (db, a) => (await db.prepare("INSERT OR IGNORE INTO auth_identities (provider, subject, account_id, email, created_at) VALUES (?, ?, ?, ?, ?)")
        .bind(str(a.provider), str(a.subject), str(a.account_id), str(a.email ?? ""), str(a.at)).run()).meta.changes > 0,
    "ident.delete": async (db, a) => (await db.prepare("DELETE FROM auth_identities WHERE account_id = ? AND provider = ?").bind(str(a.account_id), str(a.provider)).run()).meta.changes > 0,
    // a new link ends the unused older ones of the same account and purpose (one batch)
    "etoken.add": async (db, a) => {
        await db.batch([
            db.prepare("UPDATE email_tokens SET used_at = ? WHERE account_id = ? AND purpose = ? AND used_at = ''").bind(str(a.created_at), str(a.account_id), str(a.purpose)),
            db.prepare("INSERT INTO email_tokens (token_hash, account_id, purpose, email, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)")
                .bind(str(a.token_hash), str(a.account_id), str(a.purpose), str(a.email), str(a.created_at), str(a.expires_at)),
        ]);
        return null;
    },
    // used once: the UPDATE is the check (unused, that purpose, not expired), so two clicks at once cannot both use it
    "etoken.use": async (db, a) => {
        const out = await db.prepare("UPDATE email_tokens SET used_at = ? WHERE token_hash = ? AND purpose = ? AND used_at = '' AND expires_at > ? RETURNING *")
            .bind(str(a.at), str(a.token_hash), str(a.purpose), str(a.at)).first();
        return out ?? null;
    },
    "etoken.count": async (db, a) => (await db.prepare("SELECT COUNT(*) AS n FROM email_tokens WHERE account_id = ? AND purpose = ? AND created_at >= ?")
        .bind(str(a.account_id), str(a.purpose), str(a.since)).first<{ n: number }>())!.n,
    "acct.purge_unconfirmed": async (db, a) => {
        const where = "email_confirmed_at = '' AND deleted_at = '' AND created_at < ? AND (?2 IS NULL OR id = ?2)", before = str(a.before), id = optStr(a.account_id);
        const out = await db.batch([
            ...["sessions", "auth_identities", "email_tokens"].map((t) => db.prepare(`DELETE FROM ${t} WHERE account_id IN (SELECT id FROM accounts WHERE ${where})`).bind(before, id)),
            db.prepare(`DELETE FROM accounts WHERE ${where}`).bind(before, id),
        ]);
        return out[3].meta.changes;
    },

    // ---- saved maps: at most `limit` per account; the id is the next `M{n}`, the counter moves only when the insert goes through (one batch)
    "cmap.of": async (db, a) => (await db.prepare("SELECT * FROM custom_maps WHERE account_id = ? ORDER BY created_at DESC, rowid DESC").bind(str(a.account_id)).all()).results,
    "cmap.get": (db, a) => first(db, "SELECT * FROM custom_maps WHERE id = ?", str(a.id)),
    "cmap.create": async (db, a) => {
        const acct = str(a.account_id), at = str(a.at), limit = num(a.limit);
        const out = await db.batch([
            db.prepare("INSERT INTO counters (name, value) SELECT 'custom_map', 1 WHERE (SELECT COUNT(*) FROM custom_maps WHERE account_id = ?) < ? ON CONFLICT(name) DO UPDATE SET value = value + 1").bind(acct, limit),
            db.prepare("INSERT INTO custom_maps (id, account_id, name, data, created_at, updated_at) SELECT 'M' || value, ?, ?, ?, ?, ? FROM counters WHERE name = 'custom_map' AND changes() > 0").bind(acct, str(a.name), str(a.data), at, at),
        ]);
        if (out[1].meta.changes === 0) return null;
        return first(db, "SELECT * FROM custom_maps WHERE id = (SELECT 'M' || value FROM counters WHERE name = 'custom_map')");
    },
    "cmap.update": async (db, a) => {
        const out = await db.prepare("UPDATE custom_maps SET name = ?, data = ?, updated_at = ? WHERE id = ? AND account_id = ?").bind(str(a.name), str(a.data), str(a.at), str(a.id), str(a.account_id)).run();
        return out.meta.changes > 0 ? first(db, "SELECT * FROM custom_maps WHERE id = ?", str(a.id)) : null;
    },
    "cmap.delete": async (db, a) => (await db.prepare("DELETE FROM custom_maps WHERE id = ? AND account_id = ?").bind(str(a.id), str(a.account_id)).run()).meta.changes > 0,

    // ---- profile pictures (migrations/0010_avatars.sql): the same statements as SqliteStore in src/ark_nova/accounts/store.py
    "avatar.reserve": async (db, a) => {
        const id = str(a.account_id);
        const out = await db.prepare(`INSERT INTO account_avatars (account_id, changes_day, changes) VALUES (?1, ?2, 1) ON CONFLICT (account_id) DO UPDATE SET
            changes = CASE WHEN changes_day = excluded.changes_day THEN changes + 1 ELSE 1 END, changes_day = excluded.changes_day
            WHERE blocked = 0 AND (changes_day != excluded.changes_day OR changes < ?3)`).bind(id, str(a.day), num(a.limit)).run();
        if (out.meta.changes > 0) return "ok";
        return (await first(db, "SELECT blocked FROM account_avatars WHERE account_id = ?", id) as { blocked: number } | null)?.blocked ? "blocked" : "limit";
    },
    "avatar.save": async (db, a) => {
        const id = str(a.account_id);
        const out = await db.batch([
            db.prepare("UPDATE account_avatars SET data = ?, updated_at = ? WHERE account_id = ? AND blocked = 0 AND EXISTS (SELECT 1 FROM accounts WHERE id = account_id AND deleted_at = '')").bind(str(a.data), str(a.at), id),
            db.prepare("UPDATE accounts SET avatar = ? WHERE id = ? AND changes() > 0").bind(str(a.avatar), id),
        ]);
        return out[1].meta.changes > 0;
    },
    "avatar.remove": async (db, a) => {
        const id = str(a.account_id);
        await db.batch([db.prepare("UPDATE accounts SET avatar = ? WHERE id = ? AND deleted_at = ''").bind(str(a.avatar ?? ""), id), db.prepare("UPDATE account_avatars SET data = '' WHERE account_id = ?").bind(id)]);
        return null;
    },
    "avatar.block": async (db, a) => { await db.prepare("INSERT INTO account_avatars (account_id, blocked) VALUES (?, ?) ON CONFLICT (account_id) DO UPDATE SET blocked = excluded.blocked").bind(str(a.account_id), num(a.blocked)).run(); return null; },
    "avatar.get": (db, a) => first(db, "SELECT a.avatar, v.data FROM accounts a JOIN account_avatars v ON v.account_id = a.id WHERE a.id = ?", str(a.account_id)),
    "avatar.named": async (db, a) => {
        const names = strs(a.names), parts: string[][] = [];
        if (!names.length) return [];
        for (let i = 0; i < names.length; i += 90) parts.push(names.slice(i, i + 90));
        const res = await db.batch(parts.map((p) => db.prepare(`SELECT username_lower, id, avatar FROM accounts WHERE avatar != '' AND username_lower IN (${p.map(() => "?").join(", ")})`).bind(...p)));
        return res.flatMap((r) => r.results);
    },
    // one use of a counter with a limit (the checks of the pictures per month): false, and nothing counted, when the limit is reached
    "counter.take": async (db, a) => num(a.limit) >= 1 && (await db.prepare("INSERT INTO counters (name, value) VALUES (?, 1) ON CONFLICT (name) DO UPDATE SET value = value + 1 WHERE value < ?").bind(str(a.name), num(a.limit)).run()).meta.changes > 0,

    // ---- roles (migrations/0006_roles.sql): a revoked role keeps its row (revoked_at set); the last admin cannot be revoked, checked in the statement that revokes
    "role.of": async (db, a) => (await db.prepare("SELECT role FROM account_roles WHERE account_id = ? AND revoked_at = '' ORDER BY role").bind(str(a.account_id)).all<{ role: string }>()).results.map((r) => r.role),
    "role.holders": async (db) => (await db.prepare("SELECT account_id, role, granted_by, granted_at FROM account_roles WHERE revoked_at = '' ORDER BY role, granted_at, account_id").all()).results,
    "role.grant": async (db, a) => (await db.prepare("INSERT INTO account_roles (account_id, role, granted_by, granted_at) VALUES (?, ?, ?, ?) ON CONFLICT (account_id, role) DO UPDATE SET granted_by = excluded.granted_by, granted_at = excluded.granted_at, revoked_at = '', revoked_by = '' WHERE revoked_at != ''")
        .bind(str(a.account_id), str(a.role), str(a.by), str(a.at)).run()).meta.changes > 0,
    "role.revoke": async (db, a) => {
        const acct = str(a.account_id), role = str(a.role);
        const out = await db.prepare("UPDATE account_roles SET revoked_at = ?, revoked_by = ? WHERE account_id = ? AND role = ? AND revoked_at = '' AND (role != 'admin' OR (SELECT COUNT(*) FROM account_roles WHERE role = 'admin' AND revoked_at = '') > 1)")
            .bind(str(a.at), str(a.by), acct, role).run();
        if (out.meta.changes > 0) return "revoked";
        return (await first(db, "SELECT 1 AS x FROM account_roles WHERE account_id = ? AND role = ? AND revoked_at = ''", acct, role)) ? "last_admin" : "absent";
    },
    "audit.add": async (db, a) => {
        await db.prepare("INSERT INTO admin_audit (at, actor_id, action, target_id, detail) VALUES (?, ?, ?, ?, ?)").bind(str(a.at), str(a.actor_id), str(a.action), str(a.target_id ?? ""), str(a.detail ?? "{}")).run();
        return null;
    },
    "audit.list": async (db, a) => (await db.prepare("SELECT id, at, actor_id, action, target_id, detail FROM admin_audit ORDER BY id DESC LIMIT ?").bind(Math.min(500, num(a.limit))).all()).results,
    // ---- tournament documents (migrations/0007_tournaments.sql): a write names the version it replaces (0 = new), so two writes at once cannot both win
    "tdoc.next_id": async (db, a) => {
        const kind = str(a.kind), prefix = ({ tournament: "TR", series: "TS", match: "TM", registration: "CR", entrant: "TE", stage: "TG", audit: "TA" } as Record<string, string>)[kind];
        if (!prefix) throw new Error("unknown kind");
        const row = await db.prepare("INSERT INTO counters (name, value) VALUES (?, 1) ON CONFLICT(name) DO UPDATE SET value = value + 1 RETURNING value").bind("tdoc_" + kind).first<{ value: number }>();
        return prefix + row!.value;
    },
    "tdoc.reserve": async (db, a) => {                       // n new ids at once (the archive import): returns the first, the rest follow it
        const kind = str(a.kind), n = num(a.n), prefix = ({ tournament: "TR", series: "TS", match: "TM", registration: "CR", entrant: "TE", stage: "TG", audit: "TA" } as Record<string, string>)[kind];
        if (!prefix || !(n >= 1 && n <= 100000)) throw new Error("bad reserve");
        const row = await db.prepare("INSERT INTO counters (name, value) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET value = value + ? RETURNING value").bind("tdoc_" + kind, n, n).first<{ value: number }>();
        return prefix + (row!.value - n + 1);
    },
    "tdoc.put_new_many": async (db, a) => {                  // new documents at once (version 1); one that exists already stays as it is
        const docs = Array.isArray(a.docs) ? (a.docs as Record<string, unknown>[]) : [];
        if (docs.length > 500) throw new Error("too many documents");
        const at = str(a.at);
        const stmt = db.prepare("INSERT OR IGNORE INTO tournament_docs (kind, id, tournament_id, account_a, account_b, status, ref_id, version, data, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)");
        if (docs.length) await db.batch(docs.map((d) => stmt.bind(str(d.kind), str(d.id), str(d.tournament_id ?? ""), str(d.account_a ?? ""), str(d.account_b ?? ""), str(d.status ?? ""), str(d.ref_id ?? ""), str(d.data), at, at)));
        return docs.length;
    },
    "tdoc.get": (db, a) => first(db, "SELECT data, version FROM tournament_docs WHERE kind = ? AND id = ?", str(a.kind), str(a.id)),
    "tdoc.put": async (db, a) => {
        const expected = num(a.expected), at = str(a.at);
        const cols = [str(a.tournament_id ?? ""), str(a.account_a ?? ""), str(a.account_b ?? ""), str(a.status ?? ""), str(a.ref_id ?? "")];
        const out = expected === 0
            ? await db.prepare("INSERT OR IGNORE INTO tournament_docs (kind, id, tournament_id, account_a, account_b, status, ref_id, version, data, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)")
                .bind(str(a.kind), str(a.id), ...cols, str(a.data), at, at).run()
            : await db.prepare("UPDATE tournament_docs SET tournament_id = ?, account_a = ?, account_b = ?, status = ?, ref_id = ?, version = version + 1, data = ?, updated_at = ? WHERE kind = ? AND id = ? AND version = ?")
                .bind(...cols, str(a.data), at, str(a.kind), str(a.id), expected).run();
        return out.meta.changes > 0 ? expected + 1 : null;
    },
    "tdoc.list": async (db, a) => {
        let sql = "SELECT data, version FROM tournament_docs WHERE kind = ?";
        const args: unknown[] = [str(a.kind)];
        if (a.tournament_id != null) { sql += " AND tournament_id = ?"; args.push(str(a.tournament_id)); }
        if (a.ref_id != null) { sql += " AND ref_id = ?"; args.push(str(a.ref_id)); }
        if (a.status != null) { sql += " AND status = ?"; args.push(str(a.status)); }
        if (a.account != null) { sql += " AND (account_a = ? OR account_b = ?)"; args.push(str(a.account), str(a.account)); }
        return (await db.prepare(sql + " ORDER BY rowid LIMIT ?").bind(...args, Math.min(5000, num(a.limit ?? 500))).all()).results;
    },
    // ---- the caster view's unlocking (migrations/0008_cast.sql)
    "cast.audit_add": async (db, a) => {
        await db.prepare("INSERT INTO cast_audit (at, account_id, game_id, addr_hash, outcome, reason) VALUES (?, ?, ?, ?, ?, ?)")
            .bind(str(a.at), str(a.account_id ?? ""), str(a.game_id ?? ""), str(a.addr_hash ?? ""), str(a.outcome), str(a.reason ?? "")).run();
        return null;
    },
    "cast.count": async (db, a) => {
        let sql = "SELECT COUNT(*) AS n FROM cast_audit WHERE at >= ? AND outcome = ?";
        const args: unknown[] = [str(a.since), str(a.outcome)];
        for (const col of ["account_id", "game_id", "addr_hash"]) if (a[col] != null) { sql += ` AND ${col} = ?`; args.push(str(a[col])); }
        return (await db.prepare(sql).bind(...args).first<{ n: number }>())!.n;
    },
    "cast.lock_state": (db, a) => first(db, "SELECT outcome, at FROM cast_audit WHERE account_id = ? AND game_id = ? AND outcome IN ('locked', 'cleared') ORDER BY id DESC LIMIT 1",
        str(a.account_id), str(a.game_id)),
    "cast.audit_list": async (db, a) => {
        const limit = Math.min(500, num(a.limit ?? 200));
        const q = a.game_id != null
            ? db.prepare("SELECT id, at, account_id, game_id, addr_hash, outcome, reason FROM cast_audit WHERE game_id = ? ORDER BY id DESC LIMIT ?").bind(str(a.game_id), limit)
            : db.prepare("SELECT id, at, account_id, game_id, addr_hash, outcome, reason FROM cast_audit ORDER BY id DESC LIMIT ?").bind(limit);
        return (await q.all()).results;
    },
    "cast.session_add": async (db, a) => {
        await db.prepare("INSERT OR IGNORE INTO cast_sessions (token_hash, account_id, game_id, registration_id, created_at) VALUES (?, ?, ?, ?, ?)")
            .bind(str(a.token_hash), str(a.account_id), str(a.game_id), str(a.registration_id), str(a.at)).run();
        return null;
    },
    "cast.session_get": (db, a) => first(db, "SELECT token_hash, account_id, game_id, registration_id, created_at FROM cast_sessions WHERE token_hash = ?", str(a.token_hash)),
    // ---- mini games
    "mg.get_puzzle": (db, a) => first(db, "SELECT * FROM minigame_puzzles WHERE game_key = ? AND day = ?", str(a.game_key), str(a.day)),
    "mg.create_puzzle": async (db, a) => {
        const p = a.puzzle;
        const out = await db.batch([
            db.prepare("INSERT OR IGNORE INTO minigame_puzzles (game_key, day, source_ref, moment, builder_version, public_cache, created_at, answer_cache) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")
                .bind(str(p.game_key), str(p.day), num(p.source_ref), str(p.moment), str(p.builder_version ?? ""), optStr(p.public_cache), str(p.created_at ?? ""), optStr(p.answer_cache)),
            db.prepare("INSERT OR IGNORE INTO minigame_used_sources (game_key, source_ref) SELECT ?, ? WHERE changes() > 0").bind(str(p.game_key), num(p.source_ref)),
        ]);
        return out[0].meta.changes > 0;
    },
    "mg.used_sources": async (db, a) => (await db.prepare("SELECT source_ref FROM minigame_used_sources WHERE game_key = ?").bind(str(a.game_key)).all<{ source_ref: number }>()).results.map((r) => r.source_ref),
    "mg.set_public_cache": async (db, a) => { await db.prepare("UPDATE minigame_puzzles SET public_cache = ?, builder_version = ?, answer_cache = NULL WHERE game_key = ? AND day = ?").bind(str(a.public_cache), str(a.builder_version), str(a.game_key), str(a.day)).run(); return null; },
    "mg.set_answer_cache": async (db, a) => { await db.prepare("UPDATE minigame_puzzles SET answer_cache = ? WHERE game_key = ? AND day = ?").bind(str(a.answer_cache), str(a.game_key), str(a.day)).run(); return null; },
    "mg.puzzle_days": async (db, a) => (await db.prepare("SELECT day FROM minigame_puzzles WHERE game_key = ? AND day LIKE ? ORDER BY day").bind(str(a.game_key), str(a.month) + "-%").all<{ day: string }>()).results.map((r) => r.day),
    "mg.get_submission": (db, a) => {
        const account = optStr(a.account_id), anon = optStr(a.anon_id);
        if (account !== null) return first(db, "SELECT * FROM minigame_submissions WHERE game_key = ? AND day = ? AND account_id = ?", str(a.game_key), str(a.day), account);
        if (anon !== null) return first(db, "SELECT * FROM minigame_submissions WHERE game_key = ? AND day = ? AND account_id IS NULL AND anon_id = ?", str(a.game_key), str(a.day), anon);
        return Promise.resolve(null);
    },
    "mg.player_scores": async (db, a) => {
        const account = optStr(a.account_id), anon = optStr(a.anon_id), month = str(a.month) + "-%";
        if (account !== null) return (await db.prepare("SELECT day, score FROM minigame_submissions WHERE game_key = ? AND day LIKE ? AND account_id = ?").bind(str(a.game_key), month, account).all()).results;
        if (anon !== null) return (await db.prepare("SELECT day, score FROM minigame_submissions WHERE game_key = ? AND day LIKE ? AND account_id IS NULL AND anon_id = ?").bind(str(a.game_key), month, anon).all()).results;
        return [];
    },
    "mg.add_submission": async (db, a) => {
        const s = a.submission;
        try {
            await db.prepare("INSERT INTO minigame_submissions (game_key, day, account_id, anon_id, payload, score, detail, submitted_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")
                .bind(str(s.game_key), str(s.day), optStr(s.account_id), optStr(s.anon_id), str(s.payload), num(s.score), str(s.detail ?? "{}"), str(s.submitted_at)).run();
            return true;
        } catch (e) {
            if (String((e as Error).message).includes("UNIQUE")) return false;
            throw e;
        }
    },
    "mg.submissions": async (db, a) => {
        let sql = "SELECT * FROM minigame_submissions WHERE game_key = ?";
        const args: unknown[] = [str(a.game_key)];
        if (a.day != null) { sql += " AND day = ?"; args.push(str(a.day)); }
        if (a.month != null) { sql += " AND submitted_at LIKE ?"; args.push(str(a.month) + "%"); }
        if (a.ranked_only) sql += " AND account_id IS NOT NULL";
        return (await db.prepare(sql + " ORDER BY id").bind(...args).all()).results;
    },
    "mg.purge": async (db, a) => {
        const k = str(a.game_key);
        await db.batch(["minigame_puzzles", "minigame_used_sources", "minigame_submissions"].map((t) => db.prepare(`DELETE FROM ${t} WHERE game_key = ?`).bind(k)));
        return null;
    },
};

/** Runs one operation; the caller has already checked the signature. */
export async function runStoreOp(db: D1Database, op: string, args: Args): Promise<Response> {
    const fn = OPS[op];
    if (!fn) return Response.json({ status: "error", message: "no such operation" }, { status: 404 });
    try {
        return Response.json({ result: await fn(db, args) });
    } catch (e) {
        if (e instanceof Conflict) return Response.json({ error: e.code }, { status: 409 });
        return Response.json({ status: "error", message: String((e as Error).message) }, { status: 422 });
    }
}
