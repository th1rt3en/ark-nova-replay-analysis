"""Accounts: check a name, register with an email, confirm it, log in and out, reset a forgotten password by email, Google sign-in, the account settings
(docs/accounts_plan.md, docs/email_sso_plan.md). No HTTP here (`api/accounts.py`), no storage (`store.py`) and no Google protocol (`oidc.py`)."""
import hashlib
import re
import secrets
import threading
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Protocol

from ark_nova.accounts import mailer as mails
from ark_nova.accounts import rating as elo
from ark_nova.accounts.mailer import MailError, Mailer, MemoryMailer
from ark_nova.accounts.seeds import BgaPlayer, BgaSeedIndex, NoSeeds

NEW_PLAYER_RATING = 100.0          # a new account without a BGA Elo starts here (owner 2026-12-18; it was 0): the rating floor, accounts/rating.py FLOOR
from ark_nova.accounts.store import Account, AccountStore, EmailTaken, IdTaken, Session, UsernameTaken

SESSION_DAYS = 30
SLIDE_AFTER = timedelta(days=1)                       # a session that is used is pushed forward at most once a day
RESERVED = {"admin", "administrator", "system", "moderator", "mod", "root", "support", "bot", "ark nova", "anonymous", "guest", "deleted player", "emu", "staff"}
USERNAME = re.compile(r"^[^\W_](?:[\w .\-]{1,22})[^\W_]$")        # letters and digits (any script) at both ends; letters, digits, space, _ . - inside
MIN_PASSWORD, MAX_PASSWORD = 10, 128
COMMON = {"password12", "password123", "1234567890", "12345678910", "qwertyuiop", "qwerty1234", "iloveyou12", "abcdefghij", "0123456789", "password1234", "letmein1234", "welcome123", "1q2w3e4r5t"}
EMAIL = re.compile(r"^[^@\s\"<>(),;:\[\]\\]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")
CONFIRM_HOURS = 24                                    # the confirmation link of a signup or of a new address
RESET_MINUTES = 30                                    # the password reset link
UNCONFIRMED_DAYS = 7                                  # an account whose email is not confirmed by then is deleted (its name and email are free again)
MAILS_PER_HOUR = 3                                    # links of one kind sent to one account in an hour
GOOGLE = "google"


class AccountError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Hasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, hashed: str, password: str) -> bool: ...

    def needs_rehash(self, hashed: str) -> bool: ...


class Argon2Hasher:
    """argon2id with the OWASP minimum settings (19 MiB, 2 passes, 1 lane)."""

    def __init__(self):
        from argon2 import PasswordHasher
        self._ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)

    def hash(self, password):
        return self._ph.hash(password)

    def verify(self, hashed, password):
        from argon2.exceptions import InvalidHashError, VerificationError
        try:
            return self._ph.verify(hashed, password)
        except (VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, hashed):
        return self._ph.check_needs_rehash(hashed)


class AttemptLimiter:
    """Too many failures of one name or one address in a window: 429 (the per-minute limiter of the middleware does not cover `/api/auth`)."""

    def __init__(self, clock, limit_user: int = 8, limit_ip: int = 40, window: int = 900):
        self.clock, self.limit_user, self.limit_ip, self.window = clock, limit_user, limit_ip, window
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    SWEEP_AT = 10_000                     # keys kept before the ones without a failure in the window are dropped (a name or an address with recent failures is never dropped)

    def _recent(self, key):
        """The failures of `key` in the window; a key left with none is forgotten (names typed once must not stay in memory forever)."""
        now = self.clock().timestamp()
        hits = [t for t in self._hits.get(key, []) if now - t < self.window]
        if hits:
            self._hits[key] = hits
        else:
            self._hits.pop(key, None)
        return hits

    def _sweep(self, now: float) -> None:
        if len(self._hits) > self.SWEEP_AT:
            for k in [k for k, v in self._hits.items() if not v or now - v[-1] >= self.window]:
                del self._hits[k]

    def check(self, user: str, ip: str) -> None:
        with self._lock:
            if len(self._recent("u:" + user)) >= self.limit_user or (ip and len(self._recent("i:" + ip)) >= self.limit_ip):
                raise AccountError(429, "too_many_attempts", "Too many attempts. Wait a few minutes and try again.")

    def fail(self, user: str, ip: str) -> None:
        with self._lock:
            now = self.clock().timestamp()
            for key in ["u:" + user] + (["i:" + ip] if ip else []):
                self._hits[key] = self._recent(key) + [now]
            self._sweep(now)

    def reset(self, user: str) -> None:
        with self._lock:
            self._hits.pop("u:" + user, None)


@dataclass(frozen=True)
class Registered:
    account: Account
    email_sent: bool            # False when the confirmation email could not be sent (the player can ask for it again)


@dataclass(frozen=True)
class GoogleUser:
    """What Google's ID token says about the player (`oidc.py` checked it)."""
    subject: str
    email: str
    email_verified: bool
    name: str = ""


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalise_username(raw) -> tuple[str, str]:
    """(the name as typed, cleaned; its case-folded form). AccountError when it is not allowed."""
    if not isinstance(raw, str):
        raise AccountError(422, "bad_username", "Type a username.")
    name = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", raw).strip())
    if not 3 <= len(name) <= 24 or not USERNAME.match(name):
        raise AccountError(422, "bad_username", "A username has 3 to 24 letters, digits, spaces, dots, dashes or underscores, and starts and ends with a letter or digit.")
    if name.casefold() in RESERVED:
        raise AccountError(422, "reserved_username", "That username is reserved.")
    return name, name.casefold()


def lookup_name(raw) -> str:
    """The key an account is found by: the same cleaning as `normalise_username` (NFKC, runs of spaces made one, case folded), without its checks, so a name
    typed at login or recovery finds the account it was registered as ("A  Test" = "A Test")."""
    if not isinstance(raw, str):
        return ""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", raw).strip()).casefold()


def normalise_email(raw) -> tuple[str, str]:
    """(the address as typed, trimmed; its lookup key, lower case). AccountError when it does not look like an address."""
    if not isinstance(raw, str) or not raw.strip():
        raise AccountError(422, "bad_email", "Type your email address.")
    email = unicodedata.normalize("NFKC", raw).strip()
    if len(email) > 254 or not EMAIL.match(email):
        raise AccountError(422, "bad_email", "That does not look like an email address.")
    return email, email.lower()


def check_password(password, username: str = "") -> None:
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AccountError(422, "bad_password", f"A password has {MIN_PASSWORD} to {MAX_PASSWORD} characters.")
    if password.casefold() in COMMON or len(set(password)) < 4 or (username and password.casefold() == username.casefold()):
        raise AccountError(422, "weak_password", "That password is too easy to guess.")


def mail_failed() -> AccountError:
    return AccountError(502, "email_failed", "The email could not be sent. Try again in a few minutes.")



def parse_bga_id(raw) -> str:
    """A BGA player id from what a player typed: the number, or the address of their BGA profile (boardgamearena.com/player?id=89107474)."""
    text = str(raw).strip() if isinstance(raw, (str, int)) and not isinstance(raw, bool) else ""
    m = re.search(r"[?&]id=(\d{1,12})\b", text) or re.fullmatch(r"(\d{1,12})", text)
    if not m:
        raise AccountError(422, "bad_bga_id", "A BGA player id is a number: the one at the end of the address of your BGA profile (boardgamearena.com/player?id=12345678).")
    return str(int(m.group(1)))

ANIMAL_KEY = re.compile(r"^[AS]\d{3}$")


def avatar_url(account_id: str, avatar: str) -> Optional[str]:
    """The address of a profile picture (accounts/avatars.py, api/avatars.py); None = the account has none."""
    if ANIMAL_KEY.match(avatar or ""):                          # (an animal, or a person of a sponsor card, of web/animal_faces; an uploaded picture has a hash of 20 hex digits)
        return f"/animal_faces/{avatar}.webp"
    return f"/api/avatars/{account_id}/{avatar}.jpg" if avatar else None


class AccountService:
    def __init__(self, store: AccountStore, seeds: Optional[BgaSeedIndex] = None, hasher: Optional[Hasher] = None, clock: Optional[Callable[[], datetime]] = None,
                 mailer: Optional[Mailer] = None, public_url: str = ""):
        self.store, self.seeds = store, seeds or NoSeeds()
        self.hasher = hasher or Argon2Hasher()
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.limiter = AttemptLimiter(self.clock)
        self.mail_limiter = AttemptLimiter(self.clock, limit_user=MAILS_PER_HOUR * 2, limit_ip=20, window=3600)       # forgot / resend asked per address typed and per IP
        self.mailer = mailer if mailer is not None else MemoryMailer()
        self.public_url = public_url.rstrip("/")                  # the site address of the email links when the request does not say which site it came from
        self._dummy = self.hasher.hash("not-a-real-password")          # verified when the name is unknown, so a miss takes as long as a hit

    def _now(self) -> str:
        return self.clock().isoformat()

    def _site(self, base_url: str) -> str:
        return (base_url or self.public_url or "").rstrip("/")

    def _purge(self) -> None:
        """Accounts never confirmed within UNCONFIRMED_DAYS are deleted (asked at every signup and name check: there is no other job to do it)."""
        self.store.purge_unconfirmed((self.clock() - timedelta(days=UNCONFIRMED_DAYS)).isoformat())

    def _link(self, acc: Account, purpose: str, email: str, life: timedelta, base_url: str, page: str) -> str:
        token = secrets.token_urlsafe(32)
        now = self.clock()
        self.store.add_email_token(token_hash(token), acc.id, purpose, email, now.isoformat(), (now + life).isoformat())
        return f"{self._site(base_url)}/{page}#token={token}"           # in the fragment: it never reaches a server log or a Referer

    def _send(self, mail) -> bool:
        try:
            self.mailer.send(mail)
            return True
        except MailError:
            return False

    def _sent_lately(self, acc: Account, purpose: str) -> int:
        return self.store.count_email_tokens(acc.id, purpose, (self.clock() - timedelta(hours=1)).isoformat())

    def _find(self, identifier) -> Optional[Account]:
        """The account of a username or an email address typed in a form."""
        if not isinstance(identifier, str) or not identifier.strip():
            return None
        if "@" in identifier:
            acc = self.store.by_email(identifier.strip().lower())
        else:
            key = lookup_name(identifier)
            acc = self.store.by_username(key) if key else None
        return acc if acc is not None and not acc.deleted_at else None

    # ---- signup
    def check(self, username) -> dict:
        """What the signup form needs before the account exists: is the name free. (The BGA player is asked by its id, `bga_player`.)"""
        name, lower = normalise_username(username)
        self._purge()
        if self.store.by_username(lower) is not None:
            return {"username": name, "available": False, "reason": "taken"}
        return {"username": name, "available": True, "reason": ""}

    def bga_player(self, raw) -> dict:
        """The BGA player of the id a new player typed (or the address of their BGA profile), for the signup form to show before the account is made."""
        p = self._bga(raw)
        return {"bga_player_id": p.bga_player_id, "name": p.name, "elo": round(p.elo), "peak_elo": round(p.peak_elo) if p.peak_elo is not None else None,
                "start_elo": round(p.start_elo), "games": p.games, "last_game_at": p.last_game_at, "as_of": p.as_of,
                "available": not self.store.held_ids([p.bga_player_id])}

    def _bga(self, raw) -> Optional[BgaPlayer]:
        """None for no id; else the BGA player of that id in the index (AccountError when the id is not a number or not in the index)."""
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            return None
        bga_id = parse_bga_id(raw)
        chosen = self.seeds.by_id(bga_id)
        if chosen is None:
            raise AccountError(422, "bga_id_unknown", "No Ark Nova player with that BGA id in our index (it lists the players with a finished game on BGA, and is updated every day). "
                               "Check the number, or leave it empty to start as a new player.")
        return chosen

    def _create(self, name: str, lower: str, password_hash: str, email: str, confirmed_at: str, chosen: Optional[BgaPlayer]) -> Account:
        # (the starting rating: the chosen BGA player's current Elo or peak Elo minus 100, whichever is higher (`BgaPlayer.start_elo`), else NEW_PLAYER_RATING)
        now = self._now()
        draft = Account("", "new", name, lower, password_hash, "", now, "", bga_elo_seed=chosen.start_elo if chosen else None, rating=chosen.start_elo if chosen else NEW_PLAYER_RATING,
                        email=email, email_lower=email.lower(), email_confirmed_at=confirmed_at)
        try:
            return self.store.create_account(draft, chosen.bga_player_id if chosen else None)
        except UsernameTaken:
            raise AccountError(409, "username_taken", "That username is taken.")
        except EmailTaken:
            raise AccountError(409, "email_taken", "An account already uses that email address. Log in, or use Forgot password.")
        except IdTaken:
            raise AccountError(409, "bga_id_taken", "An account already uses that BGA player id.")

    def register(self, username, password, bga_player_id: Optional[str] = None, user_agent: str = "", email=None, base_url: str = "") -> Registered:
        """A new account with an email that is not confirmed yet (D4): it cannot log in until the link of the email is opened. Nobody is logged in here."""
        name, lower = normalise_username(username)
        address, _ = normalise_email(email)
        check_password(password, name)
        chosen = self._bga(bga_player_id)
        self._purge()
        acc = self._create(name, lower, self.hasher.hash(password), address, "", chosen)
        return Registered(acc, self._send_confirm(acc, base_url))

    def _send_confirm(self, acc: Account, base_url: str) -> bool:
        link = self._link(acc, "confirm", acc.email, timedelta(hours=CONFIRM_HOURS), base_url, "account-confirm")
        return self._send(mails.confirm_mail(acc.email, acc.username, link, CONFIRM_HOURS))

    def resend_confirmation(self, identifier, ip: str = "", base_url: str = "") -> None:
        """Sends the confirmation link again (the same answer whether or not the account exists: nobody learns who has an account)."""
        key = lookup_name(identifier) if isinstance(identifier, str) else ""
        self.mail_limiter.check(key, ip)
        self.mail_limiter.fail(key, ip)
        acc = self._find(identifier)
        if acc is None or acc.email_confirmed_at or not acc.email or self._sent_lately(acc, "confirm") >= MAILS_PER_HOUR:
            return
        if not self._send_confirm(acc, base_url):
            raise mail_failed()

    def confirm_email(self, token, user_agent: str = "") -> tuple[Account, str]:
        """Opens the link of a signup (or of a new address): the address is confirmed and the player is logged in."""
        if not isinstance(token, str) or not token:
            raise AccountError(400, "bad_link", "This link is not complete. Open it again from the email.")
        now = self._now()
        row = self.store.use_email_token(token_hash(token), "confirm", now) or self.store.use_email_token(token_hash(token), "email", now)
        acc = self.store.by_id(row["account_id"]) if row else None
        if row is None or acc is None or acc.deleted_at:
            raise AccountError(400, "bad_link", "This link has expired or was used already. Log in to get a new one.")
        if row["purpose"] == "email":                                  # a change of address: the new one replaces the old one, which is told
            old = acc.email
            try:
                self.store.set_email(acc.id, row["email"], row["email"].lower(), now)
            except EmailTaken:
                raise AccountError(409, "email_taken", "Another account uses that email address now.")
            if old and old.lower() != row["email"].lower():
                self._send(mails.email_changed_mail(old, acc.username, row["email"]))
        elif not self.store.confirm_email(acc.id, row["email"].lower(), now):
            raise AccountError(400, "bad_link", "This link is for an address the account no longer has.")
        acc = self.store.by_id(acc.id)
        self.store.touch_login(acc.id, now)
        return acc, self._new_session(acc.id, user_agent)

    # ---- sessions
    def _new_session(self, account_id: str, user_agent: str) -> str:
        token = secrets.token_urlsafe(32)
        now = self.clock()
        self.store.add_session(Session(token_hash(token), account_id, now.isoformat(), (now + timedelta(days=SESSION_DAYS)).isoformat(), user_agent[:200]))
        return token

    def login(self, username, password, ip: str = "", user_agent: str = "") -> tuple[Account, str]:
        """By username or email (D4: only once the email is confirmed)."""
        key = lookup_name(username)
        self.limiter.check(key, ip)
        acc = self._find(username)
        ok = self.hasher.verify(acc.password_hash if acc and acc.password_hash else self._dummy, password if isinstance(password, str) else "")
        if acc is None or not acc.password_hash or not ok:
            self.limiter.fail(key, ip)
            raise AccountError(401, "bad_login", "The username, the email or the password is wrong.")
        self.limiter.reset(key)
        if not acc.email_confirmed_at:
            raise AccountError(403, "email_unconfirmed", "Confirm your email address first: open the link we sent you." if acc.email else
                               "This account was made before email addresses were needed and can no longer log in. Sign up again.")
        if self.hasher.needs_rehash(acc.password_hash):
            self.store.set_passwords(acc.id, self.hasher.hash(password), "")
        self.store.touch_login(acc.id, self._now())
        return acc, self._new_session(acc.id, user_agent)

    def account_for(self, token: Optional[str]) -> Optional[Account]:
        """The account of a session cookie, or None (no cookie, unknown, expired). A session that is used slides forward."""
        if not token:
            return None
        h = token_hash(token)
        s = self.store.get_session(h)
        now = self.clock()
        if s is None or datetime.fromisoformat(s.expires_at) <= now:
            if s is not None:
                self.store.delete_session(h)
            return None
        if datetime.fromisoformat(s.expires_at) - now < timedelta(days=SESSION_DAYS) - SLIDE_AFTER:
            self.store.extend_session(h, (now + timedelta(days=SESSION_DAYS)).isoformat())
        return self.store.by_id(s.account_id)

    def logout(self, token: Optional[str]) -> None:
        if token:
            self.store.delete_session(token_hash(token))

    # ---- forgotten password
    def forgot(self, identifier, ip: str = "", base_url: str = "") -> None:
        """Sends a reset link to the confirmed email of the account (by username or email). Always the same answer, sent or not."""
        key = lookup_name(identifier) if isinstance(identifier, str) else ""
        self.mail_limiter.check(key, ip)
        self.mail_limiter.fail(key, ip)
        acc = self._find(identifier)
        if acc is None or not acc.email_confirmed_at or self._sent_lately(acc, "reset") >= MAILS_PER_HOUR:
            return
        link = self._link(acc, "reset", acc.email, timedelta(minutes=RESET_MINUTES), base_url, "account-reset")
        if not self._send(mails.reset_mail(acc.email, acc.username, link, RESET_MINUTES)):
            raise mail_failed()

    def reset(self, token, new_password, user_agent: str = "") -> tuple[Account, str]:
        """A new password with the link of the email: every session ends, the player is logged in here and told by email."""
        if not isinstance(token, str) or not token:
            raise AccountError(400, "bad_link", "This link is not complete. Open it again from the email.")
        check_password(new_password)                                    # before the link is used up (the check against the username comes after: the name is known then)
        row = self.store.use_email_token(token_hash(token), "reset", self._now())
        acc = self.store.by_id(row["account_id"]) if row else None
        if row is None or acc is None or acc.deleted_at:
            raise AccountError(400, "bad_link", "This link has expired or was used already. Ask for a new one with Forgot password.")
        check_password(new_password, acc.username)
        return self._set_password(acc, new_password, user_agent)

    def _set_password(self, acc: Account, new_password: str, user_agent: str) -> tuple[Account, str]:
        self.store.set_passwords(acc.id, self.hasher.hash(new_password), "")
        self.store.delete_sessions_of(acc.id)
        if acc.email:
            self._send(mails.password_changed_mail(acc.email, acc.username))
        self.limiter.reset(acc.username_lower)
        return self.store.by_id(acc.id), self._new_session(acc.id, user_agent)

    # ---- Google (docs/email_sso_plan.md 3.3)
    def google_login(self, g: GoogleUser, user_agent: str = "") -> tuple[Optional[Account], Optional[str]]:
        """(account, session token) when the Google account is linked or its email is a confirmed account's (D5: linked then); (None, None) when a new account must be made
        (`google_signup` after the player chose a username)."""
        if not g.email_verified:
            raise AccountError(403, "google_unverified", "Google has not verified the email address of that Google account.")
        link = self.store.identity(GOOGLE, g.subject)
        acc = self.store.by_id(link["account_id"]) if link else None
        if acc is not None and not acc.deleted_at:
            self.store.touch_login(acc.id, self._now())
            return acc, self._new_session(acc.id, user_agent)
        lower = g.email.lower()
        acc = self.store.by_email(lower)
        if acc is not None and not acc.email_confirmed_at:
            # an account made with this address but never confirmed: whoever made it did not prove the address, the Google player did. It is deleted (its password
            # could belong to someone else: linking it would let them in), and the Google player makes their own account.
            self.store.purge_unconfirmed("9999", acc.id)
            acc = None
        if acc is not None and not acc.deleted_at:
            self.store.add_identity(GOOGLE, g.subject, acc.id, g.email, self._now())
            self.store.touch_login(acc.id, self._now())
            return acc, self._new_session(acc.id, user_agent)
        return None, None

    def google_signup(self, g: GoogleUser, username, bga_player_id: Optional[str] = None, user_agent: str = "") -> tuple[Account, str]:
        """The account of a Google player who chose a username: the email is confirmed (Google verified it) and there is no password."""
        if not g.email_verified:
            raise AccountError(403, "google_unverified", "Google has not verified the email address of that Google account.")
        if self.store.identity(GOOGLE, g.subject):
            raise AccountError(409, "google_in_use", "That Google account already has an account here: log in with Google.")
        name, lower = normalise_username(username)
        email, _ = normalise_email(g.email)
        chosen = self._bga(bga_player_id)
        self._purge()
        acc = self._create(name, lower, "", email, self._now(), chosen)
        self.store.add_identity(GOOGLE, g.subject, acc.id, g.email, self._now())
        self.store.touch_login(acc.id, self._now())
        return acc, self._new_session(acc.id, user_agent)

    def link_google(self, acc: Account, g: GoogleUser) -> None:
        if not g.email_verified:
            raise AccountError(403, "google_unverified", "Google has not verified the email address of that Google account.")
        other = self.store.identity(GOOGLE, g.subject)
        if other is not None:
            if other["account_id"] == acc.id:
                return
            raise AccountError(409, "google_in_use", "That Google account is linked to another account.")
        if not self.store.add_identity(GOOGLE, g.subject, acc.id, g.email, self._now()):
            raise AccountError(409, "google_linked", "This account is linked to another Google account. Unlink it first.")

    def unlink_google(self, acc: Account) -> None:
        if not acc.password_hash:
            raise AccountError(409, "last_login_way", "Set a password first: Google is the only way to log in to this account.")
        self.store.delete_identity(acc.id, GOOGLE)

    # ---- account settings (the own profile page)
    def settings(self, acc: Account) -> dict:
        g = next((i for i in self.store.identities_of(acc.id) if i["provider"] == GOOGLE), None)
        return {"email": acc.email, "email_confirmed": bool(acc.email_confirmed_at), "has_password": bool(acc.password_hash), "google": {"email": g["email"]} if g else None}

    def _check_current(self, acc: Account, password) -> None:
        if acc.password_hash and (not isinstance(password, str) or not self.hasher.verify(acc.password_hash, password)):
            raise AccountError(401, "bad_password", "The password is wrong.")

    def change_password(self, acc: Account, current, new_password, user_agent: str = "") -> tuple[Account, str]:
        """Sets (Google-only account) or changes the password: the other sessions end, this one goes on with a new token."""
        self._check_current(acc, current)
        check_password(new_password, acc.username)
        return self._set_password(acc, new_password, user_agent)

    def change_email(self, acc: Account, password, new_email, base_url: str = "") -> None:
        """Sends a link to the new address; the address changes when it is opened (the old one is told then)."""
        if not acc.password_hash:
            raise AccountError(409, "password_needed", "Set a password first, then change the email address.")
        self._check_current(acc, password)
        email, lower = normalise_email(new_email)
        if lower == acc.email_lower:
            raise AccountError(422, "same_email", "That is the address the account has already.")
        other = self.store.by_email(lower)
        if other is not None and other.id != acc.id:
            raise AccountError(409, "email_taken", "Another account uses that email address.")
        if self._sent_lately(acc, "email") >= MAILS_PER_HOUR:
            raise AccountError(429, "too_many_emails", "Too many emails were sent to change the address. Try again in an hour.")
        link = self._link(acc, "email", email, timedelta(hours=CONFIRM_HOURS), base_url, "account-confirm")
        if not self._send(mails.change_email_mail(email, acc.username, link, CONFIRM_HOURS)):
            raise mail_failed()

    # ---- profiles, the ratings board, deleting an account
    def profile(self, account_id: str) -> Optional[dict]:
        """What anybody may see of a player: the rating, the numbers of rated games and the last rated games with the opponent's name. None for an id nobody has (or a deleted account)."""
        acc = self.store.by_id(account_id)
        if acc is None or acc.deleted_at or not acc.email_confirmed_at:
            return None
        history = self.store.rating_history(acc.id, 20)
        names = self.store.usernames(sorted({h.opponent_id for h in history}))
        return {**self.public(acc), "rated_wins": acc.rated_wins, "member_since": acc.created_at[:10], "listed": acc.rated_games >= elo.MIN_LISTED_GAMES,
                "history": [{"game_id": h.game_id, "opponent_id": h.opponent_id, "opponent": names.get(h.opponent_id, h.opponent_id), "result": h.result, "before": round(h.before), "after": round(h.after),
                             "delta": round(h.after - h.before, 1), "at": h.at} for h in history]}

    def ratings_board(self, limit: int = 100) -> list[dict]:
        """The best ratings, for players with at least MIN_LISTED_GAMES rated games (a seeded rating alone does not list anyone)."""
        rows = self.store.ratings_board(elo.MIN_LISTED_GAMES, limit)
        return [{"rank": i, "id": r["id"], "username": r["username"], "rating": round(r["rating"]), "rated_games": r["rated_games"], "rated_wins": r["rated_wins"]} for i, r in enumerate(rows, 1)]

    def delete(self, acc: Account, password, confirm_name=None) -> None:
        """Anonymizes the account after the password was typed again (an account without a password types its username): the name becomes "Deleted player", the
        password, the email, the Google link and the sessions go; the ratings and the games stay."""
        if acc.password_hash:
            if not isinstance(password, str) or not self.hasher.verify(acc.password_hash, password):
                raise AccountError(401, "bad_password", "The password is wrong.")
        elif lookup_name(confirm_name) != acc.username_lower:
            raise AccountError(401, "bad_confirm", "Type your username to confirm.")
        self.store.delete_account(acc.id, self._now())

    @staticmethod
    def public(acc: Account) -> dict:
        """What the page may know about an account: never a hash, never the email (the profile is public)."""
        return {"id": acc.id, "username": acc.username, "rating": round(acc.rating), "seeded_from_bga": acc.bga_elo_seed is not None, "id_source": acc.id_source,
                "rated_games": acc.rated_games, "avatar_url": avatar_url(acc.id, acc.avatar)}
