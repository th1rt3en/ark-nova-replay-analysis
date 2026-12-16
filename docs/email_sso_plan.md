# Email accounts, password reset by email, Google sign-in: plan

Status: **built (2026-12-16, branch `email-sso`): E1-E7 with the dev server's file mailer and a fake Google in the tests. Real emails wait for the Workers Paid plan and the onboarding of emufriends.pet in Email Service; Google sign-in waits for the OAuth client (section 7).** emufriends.pet moved to Cloudflare on 2026-12-16. Owner, 2026-12-15: "we need to implement account creation using email and password recovery via email, as well as quick login using google account sso or something similar".

It extends `docs/accounts_plan.md` (username + password, no email, a recovery code shown once). Accounts are switched off on production (`DISABLED_FEATURES` has `accounts`), so everything here runs on dev first and reaches production when accounts are turned on there.

## 1. What changes for a player

| Today | After |
| --- | --- |
| Sign up: username + password, a recovery code to write down | Sign up: **email** + username + password, or **Continue with Google** (then only a username) |
| Log in: username + password | Log in: username **or email** + password (once the email is confirmed), or **Continue with Google** |
| Forgot password: type the recovery code | **Forgot password?** -> a reset link by email (the recovery code goes, D8) |
| Nothing to manage | The profile page gets an **Account** section: add / change email, link / unlink Google, set or change the password |

The username stays: it is the name shown in games, on the ratings board and in lobbies, and it is what links an account to a BGA player and their Elo (`accounts_plan.md`, BGA Elo copy). Google never sets it; a Google sign-up asks for it once.

## 2. Decisions (owner, 2026-12-15)

| # | Question | Decision |
| --- | --- | --- |
| D1 | Email provider | **Cloudflare Email Service**, sent from the Worker we already have (a `send_email` binding). Needs the **Workers Paid plan** (US$5 a month, about 3,000 emails a month included, then about $0.35 per 1,000: check the live price page) and the sending domain on **Cloudflare DNS** (D2). Still marked beta by Cloudflare. |
| D2 | Sender address | `no-reply@emufriends.pet`. The domain's DNS is at WordPress.com today; the colleague who owns it moves the name servers to Cloudflare (instructions sent to the owner, 2026-12-15). Cloudflare then adds the sending records itself (SPF, DKIM, DMARC on a `cf-bounce` subdomain). Done 2026-12-16: the apex `emufriends.pet` is the main address; `engine.emufriends.pet` was removed. |
| D3 | Email required for new accounts | **Yes** (typed, or from Google). |
| D4 | Email confirmed before the account works | **Yes**: an email sign-up creates the account, but it cannot log in (or play rated games, or take a seat in a lobby) until the link in the email is opened. Opening the link logs the player in. A Google sign-up is confirmed at once (Google has verified the address). |
| D5 | A Google sign-in whose email belongs to an existing account | **Linked automatically**: our account's email is confirmed (D4) and Google says its email is verified. |
| D6 | Other providers | **Google only** for now. |
| D7 | Existing accounts (username only) | **Deleted**: they are test accounts. Done as part of E1, with their sessions, ratings, maps, tables and roles, on dev (and on production's store, which has accounts switched off). The list is shown before the deletion. |
| D8 | Recovery code | **Dropped**: every account has a confirmed email. The recovery-code route and its column go. |
| D9 | Bot protection | **Turnstile** on signup and forgot password (needs an API token with the Turnstile permission). |

## 3. How it works

### 3.1 Email sign-up and confirmation
1. The signup dialog (`web/js/account.js`) gets an Email field. `POST /api/auth/register` takes `email`; the address is trimmed, lower-cased for lookups, checked for shape, and must not belong to another account (409 `email_taken`: unavoidable on a signup form, and rate limited).
2. The account is created **unconfirmed** and not logged in (D4); a **confirmation email** goes out with a link `/account/confirm?token=...`. Logging in to an unconfirmed account answers 403 `email_unconfirmed` with a "send the link again" button. An unconfirmed account that is not confirmed within 7 days is deleted, so its username and email are free again.
3. The token: 32 random bytes, only its SHA-256 is stored, one use, 24 h. The page posts it to `POST /api/auth/email/confirm` (which confirms the address and logs the player in) and removes it from the address bar (`history.replaceState`, `Referrer-Policy: no-referrer`).
4. "Send the link again" in the login dialog (at most 3 an hour).

### 3.2 Forgot password
1. "Forgot password?" in the login dialog asks for the username or the email. `POST /api/auth/forgot` always answers "If an account with a confirmed email matches, we sent a link" (no telling who has an account), with limits per address, per account and per IP (Turnstile too).
2. The email has a link `/account/reset?token=...` (30 minutes, one use, hashed like above).
3. `web/account-reset.html` asks for the new password twice, `POST /api/auth/reset {token, password}`: the password is changed, **every session of the account is ended**, the player is logged in on this device, and a second email says "your password was changed" (with a line to write if it was not them).
4. The recovery-code route of today is removed (D8).

### 3.3 Continue with Google (OpenID Connect)
The server side "authorization code" flow, so no Google script runs on our pages and the client secret never leaves Cloud Run:

1. The button goes to `GET /api/auth/google/start?next=<page>`: it makes `state`, a `nonce` and a PKCE verifier, keeps them in a short signed cookie (10 minutes, HttpOnly, SameSite=Lax), and redirects to Google with the scopes `openid email profile`.
2. Google sends the player back to `GET /api/auth/google/callback?code&state`. Cloud Run checks `state`, swaps the code for tokens at Google, and checks the ID token (signature against Google's published keys, issuer, audience = our client id, expiry, nonce, `email_verified`).
3. Then (D5, D6: Google is the only provider):
   - the Google account (`sub`) is already linked: log in;
   - else the email matches an account with a confirmed email (D5): link it and log in;
   - else: a one-step **choose your username** page (with the BGA player picker of today), then the account is created with the email confirmed and no password.
4. The callback lives under `/api/`, so it runs through the Pages proxy on the same origin as the page and the session cookie works as today. Every address the site is reached at is a redirect URI in Google's console: `https://emufriends.pet`, `https://www.emufriends.pet`, `https://ark-nova.pages.dev`, `https://develop.ark-nova.pages.dev`, `http://127.0.0.1:8000` (dev).
5. A Google-only account can set a password later. A login way can be removed only while another one is left.

### 3.4 Account settings (profile page, own account only)
Email (change: needs the password or a fresh Google login, the link goes to the new address, the old address is told); Google (link / unlink); password (set / change; a change ends the other sessions). Deleting the account (exists) also deletes its email, its links and its tokens.

## 4. Data and code

### D1 migration `0009_email_identities.sql`
- `accounts`: new columns `email` (as typed), `email_lower` (unique where not empty), `email_confirmed_at`. `password_hash` may be empty (a Google-only account; SQLite cannot drop NOT NULL, so empty = none).
- `auth_identities (provider, subject, account_id, email, created_at)`, primary key `(provider, subject)`: Google's `sub`, later Discord's id.
- `email_tokens (token_hash PK, account_id, purpose ['confirm' | 'reset'], email, created_at, expires_at, used_at)`; old rows swept by the daily cron.
- New store operations on the Worker (`cloudflare/src/store.ts`), the same in `accounts/store.py` (Memory / Sqlite) and `accounts/d1.py`, checked by `tests/accounts/test_d1_contract.py`.

### Python
- `accounts/mailer.py`: `Mailer` interface; `CloudflareMailer` (a signed internal call to the Worker, which sends with its `send_email` binding: Cloud Run needs no email key); `FileMailer` for the dev server (writes each email to `build/mail_dev/` and logs the link); `MemoryMailer` for tests. Plain text + simple HTML templates (confirm, reset, password changed, email changed).
- `accounts/oidc.py`: the Google flow (authorization URL, code exchange, ID token check with cached keys). Uses `PyJWT[crypto]` or `authlib` (one new dependency).
- `accounts/service.py`: `register(..., email)`, `confirm_email`, `forgot`, `reset`, `google_login`, `link` / `unlink`, `set_password`, `change_email`; login by email.
- `api/accounts.py`: the new routes; settings `EMAIL_FROM`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `PUBLIC_BASE_URL` (the address used in email links, per environment). Without the email settings the email features answer "not available"; without the Google settings the button is hidden (`GET /api/auth/config` says which are on).

### Web
`web/js/account.js` (fields, Google button, forgot password, confirm reminder), `web/account-reset.html`, `web/account-confirm.html`, `web/account-welcome.html` (username after Google), an Account section in `web/profile.html`, `web/terms.html` (we now keep an email address and a Google account id).

## 5. Security checklist
- Tokens: random, stored hashed, one use, short lives; new reset link = the older ones die.
- No account enumeration on forgot password and login ("wrong username / email or password").
- Limits: the existing attempt limiter for logins; new ones for forgot / resend / confirm; Turnstile (D9).
- Password reset and change end all other sessions; the player is told by email.
- OIDC: state, nonce, PKCE, ID token signature and audience checked; only `email_verified` Google emails are trusted.
- Origin check on every changing route (exists); the callback is a GET from Google and is protected by `state`.
- Emails hold no secret except the one link; links expire.

## 6. Work packages and order

| Step | What | Size |
| --- | --- | --- |
| E1 | Migration 0009, store operations (Worker + Python twins), contract tests; delete the test accounts (D7) and the recovery code (D8) | 1 day |
| E2 | Mailer (Worker `send_email` route, file, memory), templates | 0.5 day |
| E3 | Email at signup, login by email, confirmation | 1 day |
| E4 | Forgot / reset password, "password changed" email | 1 day |
| E5 | Google sign-in: OIDC flow, linking, username step | 1.5 days |
| E6 | Profile Account section (email, Google, password), terms | 1 day |
| E7 | Tests end to end with a fake Google and the memory mailer; dev deploy (D1 migration, Worker, Cloud Run, Pages) | 0.5 day |

About 6-7 working days. Each step ships to dev when it is done; production only when you turn accounts on there.

## 7. What is needed before building
1. **The domain move** (D2): the colleague who owns emufriends.pet moves its name servers to Cloudflare (the steps went to the owner as `emufriends_dns_to_cloudflare.md`). We first add the domain to our Cloudflare account.
2. **The Workers Paid plan** on the Cloudflare account (D1, US$5 a month).
3. **Permission to create a Google OAuth client** in the GCP project `freestyle-190711` (consent screen "Park Nova", scopes `openid email profile`, the redirect URIs of 3.3) and to store its secret on Cloud Run. With only these basic scopes Google should not need a review to publish the app (to be confirmed when it is set up); while it is in "Testing" only listed test users can sign in.
4. A Cloudflare API token with the Turnstile permission (D9).

E1-E4 and E6 can be built and tested on dev before 1 and 2 are done (the dev server writes the emails to files); real emails need 1 and 2, Google sign-in needs 3.

## 8. As built (2026-12-16)

- Data: `cloudflare/migrations/0009_email_identities.sql`; store operations `acct.by_email|set_email|confirm_email|purge_unconfirmed`, `ident.get|of|add|delete`, `etoken.add|use|count` (`cloudflare/src/store.ts`), the same in `accounts/store.py` (Memory, Sqlite) and `accounts/d1.py`. `recovery_hash` stays as a column, always empty.
- Email: `accounts/mailer.py` (`CloudflareMailer` -> the Worker's `POST /internal/mail/send`, `cloudflare/src/mail.ts`, binding `EMAIL` with `allowed_sender_addresses: ["no-reply@emufriends.pet"]` in both wrangler files; `FileMailer` for the dev server, `build/mail_dev/`; `MemoryMailer` for tests; `NoMailer` when `MAIL_BACKEND` is empty). The links carry the token in the fragment (`/account-confirm#token=...`, `/account-reset#token=...`) and point to the site of the request's Origin when it is in `ALLOWED_ORIGINS`, else `PUBLIC_URL`: never to a site named only by the Host header.
- Google: `accounts/oidc.py` (code flow with state, nonce, PKCE; the ID token comes straight from Google's token endpoint over TLS, so its claims are checked without a signature check, OpenID Connect Core 3.1.3.7; no new dependency). Cookies `ark_google_flow` (10 min, path `/api/auth/google`) and `ark_google_new` (15 min, a new player choosing a username), signed with `AUTH_SECRET` or a key derived from `INTERNAL_SECRET`. An unconfirmed account that has the Google email is deleted, not linked (its password may belong to someone who never owned the address).
- Routes (`api/accounts.py`): `register` (email, no session), `email/resend`, `email/confirm`, `login` (username or email), `forgot`, `reset`, `account` (GET), `password`, `email`, `google/start|callback|pending|finish|unlink`; `recover` is gone. `config` says `google` and `email`.
- Pages: `web/js/account.js` (Google button, email at signup, "Check your email", resend after an unconfirmed login, Forgot password), `web/account-confirm.html`, `account-reset.html`, `account-welcome.html` (`web/js/account-pages.js`), the Account section of the own profile (`web/js/account-settings.js`), `web/terms.html`.
- Settings: `MAIL_BACKEND` (`cloudflare` | `file:<dir>` | empty), `MAIL_FROM`, `PUBLIC_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `AUTH_SECRET`; `ALLOWED_ORIGINS` now lists emufriends.pet, www, engine and the develop Pages address.
- D7: `scripts/delete_legacy_accounts.py dev|prod [--yes]` (lists, then deletes the accounts without a confirmed email and their rows).
- Tests: `tests/accounts/test_accounts_service.py` (both stores), `test_accounts_api.py`, `test_google_api.py` (a fake token endpoint), `tests/account_helpers.py` (`signup`, `make_account`: sign up and follow the link), `cloudflare/test/store.test.ts`, `cloudflare/test/mail.test.ts`.
