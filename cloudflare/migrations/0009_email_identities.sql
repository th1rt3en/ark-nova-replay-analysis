-- Email accounts, password reset by email, Google sign-in (docs/email_sso_plan.md, section 4). The same tables as ark_nova/accounts/store.py (SQLite).
-- `password_hash` may now be empty: an account made with Google has no password until it sets one. `recovery_hash` is no longer used (the recovery code is gone, D8): always ''.
ALTER TABLE accounts ADD COLUMN email TEXT NOT NULL DEFAULT '';
ALTER TABLE accounts ADD COLUMN email_lower TEXT NOT NULL DEFAULT '';
ALTER TABLE accounts ADD COLUMN email_confirmed_at TEXT NOT NULL DEFAULT '';
CREATE UNIQUE INDEX accounts_email ON accounts (email_lower) WHERE email_lower != '';

-- A way to log in other than the password: Google's `sub` today (D6), other providers later.
CREATE TABLE auth_identities (
    provider TEXT NOT NULL,
    subject TEXT NOT NULL,
    account_id TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY (provider, subject)
);
CREATE UNIQUE INDEX auth_identities_account ON auth_identities (account_id, provider);

-- The links sent by email: only the SHA-256 of the token is kept; one use; a new link of the same purpose ends the older ones.
CREATE TABLE email_tokens (
    token_hash TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    purpose TEXT NOT NULL,
    email TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX email_tokens_account ON email_tokens (account_id, purpose, created_at);
