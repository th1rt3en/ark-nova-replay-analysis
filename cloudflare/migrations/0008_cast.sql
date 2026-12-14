-- The caster view's unlocking (docs/casting_plan.md, section 6). `cast_audit`: every unlock attempt (ok / fail with its reason), every lock and its clearing by an admin,
-- every Show / Regenerate of a passphrase; `addr_hash` is a keyed hash of the client's address, never the address. The attempt limits are counted from it. `cast_sessions`:
-- the cast sessions (the hash of the token the caster's tab keeps), tied to an account, a game and the registration that allowed it; they end with the game.
CREATE TABLE cast_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    account_id TEXT NOT NULL DEFAULT '',
    game_id TEXT NOT NULL DEFAULT '',
    addr_hash TEXT NOT NULL DEFAULT '',
    outcome TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX cast_audit_by_pair ON cast_audit (account_id, game_id, at);
CREATE INDEX cast_audit_by_game ON cast_audit (game_id, at);
CREATE INDEX cast_audit_by_addr ON cast_audit (addr_hash, at);
CREATE TABLE cast_sessions (
    token_hash TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    game_id TEXT NOT NULL,
    registration_id TEXT NOT NULL,
    created_at TEXT NOT NULL
);
