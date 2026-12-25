-- The profile pictures the players upload (src/ark_nova/accounts/avatars.py): `accounts.avatar` = the hash in the picture's address ("" = no picture), the picture itself (a JPEG of at most
-- 60 KB as base64 text) in a table of its own, so reading an account never reads it. `blocked` = an admin has taken the right to upload; `changes` = the uploads on `changes_day`.
ALTER TABLE accounts ADD COLUMN avatar TEXT NOT NULL DEFAULT '';
CREATE TABLE account_avatars (
    account_id TEXT PRIMARY KEY,
    data TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    blocked INTEGER NOT NULL DEFAULT 0,
    changes_day TEXT NOT NULL DEFAULT '',
    changes INTEGER NOT NULL DEFAULT 0
);
