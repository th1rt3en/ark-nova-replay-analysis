"""Passphrases and unlocking the caster view (docs/casting_plan.md, section 6).

- A passphrase is 10 words drawn by `secrets.choice` from the EFF large word list (7775 words here: about 129 bits). It is MADE when the approved caster presses Show, once the
  game has started (for a series registration: once its game 1 has started): nothing but its SHA-256 is ever stored (security review S5). It is returned once; after that only
  `pass_shown_at`. Regenerate makes a new one in the same way (an open cast session stays open). A series registration has one passphrase for the whole series.
- Unlocking (`unlock`) checks, in this order: the address and game caps, the session (the account), the caster role, an approved registration for the match of this game, that
  the account is not seated in the game, the lock, the passphrase. Every refusal before the lock answers the same plain 403 (S9), so a player cannot even try a passphrase.
  5 wrong passphrases of an account on a game within 15 minutes lock it until an admin clears it (not an admin who plays the match). Every attempt goes to `cast_audit`.
- Success opens a cast session (a random token; only its hash is kept, tied to the account, the game and the registration) and gives a cast ticket
  `<base64url {a, n, g, e}>.<hex HMAC-SHA256(secret, "castws|" + that)>` (10 minutes; the purpose prefix keeps a lobby ticket from passing; `n` is the caster's name for the
  players' "Casting now" line). `ticket` gives a new one for the session after checking the role, the registration and the seat again: that is where a revocation takes
  effect. `view` / `log` (the page's first view and the log so far) need the same checks. The Table object takes the ticket as a caster socket's first message (C5).
- A registration that stops being approved (revoked, withdrawn, a player change) closes the account's caster sockets on the game being played (`LiveService.cast_revoke`).
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from ark_nova.tournaments.casters import CasterService
from ark_nova.tournaments.service import TournamentError

WORDS_FILE = Path(__file__).with_name("eff_large_wordlist.txt")
PASS_WORDS = 10
TICKET_SECONDS = 600
WINDOW = timedelta(minutes=15)
ACCOUNT_FAILS = 5                                   # wrong passphrases of one account on one game within WINDOW: then locked until an admin clears it
GAME_FAILS = 30                                     # failed attempts on one game within WINDOW (any account): then every attempt on it waits
ADDR_FAILS = 20                                     # failed attempts from one address within WINDOW
FORBIDDEN = TournamentError(403, "forbidden", "You may not do that.")
_WORDS: list[str] = []


def words() -> list[str]:
    if not _WORDS:
        _WORDS.extend(w.strip() for w in WORDS_FILE.read_text(encoding="utf8").splitlines() if w.strip() and not w.startswith("#"))
    return _WORDS


def normalize(text) -> str:
    """How a typed passphrase is compared: lower case, the words separated by one space (spaces, hyphens or anything else between them)."""
    return " ".join(re.findall(r"[a-z]+", str(text or "").lower()))


def digest(passphrase: str) -> str:
    return hashlib.sha256(normalize(passphrase).encode()).hexdigest()


def make_passphrase() -> str:
    w = words()
    return "-".join(secrets.choice(w) for _ in range(PASS_WORDS))


def make_cast_ticket(secret: str | None, account_id: str, name: str, game_id: str, now: float) -> tuple[str | None, int]:
    """No secret (no socket server, e.g. a dev server without INTERNAL_SECRET): no ticket, the page polls `/view`."""
    exp = int(now + TICKET_SECONDS)
    if not secret:
        return None, exp
    payload = base64.urlsafe_b64encode(json.dumps({"a": account_id, "n": name, "g": game_id, "e": exp}, separators=(",", ":")).encode()).rstrip(b"=").decode()
    return payload + "." + hmac.new(secret.encode(), ("castws|" + payload).encode(), hashlib.sha256).hexdigest(), exp


def check_cast_ticket(secret: str, ticket: str, now: float) -> Optional[dict]:
    """The Python twin of the Worker's check (`cloudflare/src/auth.ts` verifyCastTicket): {a, n, g, e} or None."""
    try:
        payload, sig = ticket.split(".")
        if not hmac.compare_digest(hmac.new(secret.encode(), ("castws|" + payload).encode(), hashlib.sha256).hexdigest(), sig):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        ok = all(isinstance(data.get(k), str) for k in ("a", "n", "g")) and isinstance(data.get("e"), int) and data["e"] >= now
        return data if ok else None
    except (ValueError, AttributeError):
        return None


class CastService:
    def __init__(self, casters: CasterService, store, secret: Optional[str] = None):
        self.c, self.m, self.store = casters, casters.m, store
        self.secret = secret or secrets.token_hex(32)                  # (without INTERNAL_SECRET: a key of this process; the Worker cannot check its tickets then)
        casters.revoke_hooks.append(self._on_revoke)
        if hasattr(self.m.roles, "revoke_hooks"):
            self.m.roles.revoke_hooks.append(self._on_role_revoked)

    def _on_role_revoked(self, acc, role: str) -> None:
        if role == "caster":
            for reg, _ in self.m.docs.list("registration", account=acc.id, status="approved", limit=1000):
                self._on_revoke(reg)

    def _on_revoke(self, reg: dict) -> None:
        """A registration stopped being approved: the account's caster sockets on the game being played close at once (the ticket refresh fails anyway)."""
        target = self.m.docs.get(reg["target_kind"], reg["ref_id"])
        if target is None or self.m.live is None:
            return
        ids = target[0]["match_ids"] if reg["target_kind"] == "series" else [reg["ref_id"]]
        for mid in ids:
            hit = self.m.docs.get("match", mid)
            if hit and hit[0]["status"] == "started" and hit[0].get("game_id"):
                try:
                    self.m.live.cast_revoke(hit[0]["game_id"], reg["account_a"])
                except Exception:                                          # noqa: BLE001 (a lost message: the socket closes when its ticket expires, within 10 minutes)
                    pass

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self.m.clock(), timezone.utc)

    def _since(self) -> str:
        return (self._now() - WINDOW).isoformat()

    def addr_hash(self, addr: str) -> str:
        return hmac.new(self.secret.encode(), ("castaddr|" + (addr or "")).encode(), hashlib.sha256).hexdigest()[:32]

    def _audit(self, acc, game_id: str, addr_hash: str, outcome: str, reason: str = "") -> None:
        self.store.add_audit(self._now().isoformat(), acc.id if acc is not None else "", game_id or "", addr_hash, outcome, reason)

    # ---- which registration lets an account cast a game ------------------------------------------------------------------------------------
    def _game(self, game_id) -> Optional[tuple[dict, dict]]:
        """(the game's config, its tournament match) while the match is being played with this game, else None."""
        if not isinstance(game_id, str) or not game_id or self.m.live is None:
            return None
        try:
            cfg = self.m.live.keeper.state(game_id)["config"]
        except Exception:                                                  # noqa: BLE001 (no such table, or it is gone: nobody casts it)
            return None
        t = cfg.get("tournament") or {}
        hit = self.m.docs.get("match", t.get("match_id")) if isinstance(t.get("match_id"), str) else None
        if hit is None or hit[0]["status"] != "started" or hit[0]["game_id"] != game_id:
            return None
        return cfg, hit[0]

    def _registration(self, acc, match: dict) -> Optional[dict]:
        """The account's approved registration that covers the match (its own, or its series')."""
        refs = {match["id"], match.get("series_id")} - {None}
        for r, _ in self.m.docs.list("registration", account=acc.id, status="approved", limit=1000):
            if r["ref_id"] in refs and r["account_a"] == acc.id:
                return r
        return None

    def _allowed(self, acc, game_id) -> tuple[Optional[str], Optional[dict], Optional[dict]]:
        """(the reason of a refusal or None, the registration, the match): the checks before the passphrase, in the plan's order."""
        if acc is None:
            return "login", None, None
        if not self.m.roles.has(acc, "caster"):
            return "role", None, None
        g = self._game(game_id)
        if g is None:                                                      # not a tournament game being played: both seats may have let this caster in (casting any table)
            if self.m.live is not None and isinstance(game_id, str) and game_id and self.m.live.cast_granted(game_id, acc.id):
                return None, None, None
            return "game", None, None
        cfg, match = g
        reg = self._registration(acc, match)
        if reg is None:
            return "registration", None, match
        if acc.id in (cfg.get("account_0"), cfg.get("account_1"), match["account_a"], match["account_b"]):
            return "seated", reg, match
        return None, reg, match

    def status(self, acc, game_id) -> dict:
        """Whether the spectator page shows the Caster mode button (only to an account that would pass every check before the passphrase), and for a caster on a
        table that is not a tournament game, the state of its request to the players (`table`: none / pending / accepted / declined / ended, can_request)."""
        why, reg, match = self._allowed(acc, game_id)
        out = {"can_unlock": why is None and reg is not None, "passphrase_shown": bool(reg and reg.get("pass_hash")) if why is None else False}
        if acc is not None and self.m.roles.has(acc, "caster") and match is None and self.m.live is not None and isinstance(game_id, str) and game_id:
            t = self.m.live.cast_table_status(game_id, acc.id)
            if t["playing"]:
                out["table"] = {"status": t["status"], "answers": t["answers"], "can_request": t["can_request"], "can_open": why is None and reg is None}
        return out

    # ---- casting any table (owner 2026-12-21): the players accept, then the caster view opens at once ---------------------------------------
    def table_request(self, acc, game_id) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        if not self.m.roles.has(acc, "caster"):
            raise FORBIDDEN
        if self.m.live is None or not isinstance(game_id, str) or not game_id:
            raise FORBIDDEN
        from ark_nova.live.service import CastRefused, NoSuchTable
        try:
            out = self.m.live.cast_request(game_id, acc.id, acc.username)
        except CastRefused as e:
            raise TournamentError(e.status or 409, "cast", str(e)) from None
        except NoSuchTable:
            raise TournamentError(404, "no_game", "No such game.") from None
        self._audit(acc, game_id, "", "request", out.get("status", ""))
        return {"status": out.get("status")}

    def table_open(self, acc, game_id, addr: str) -> dict:
        """Both players have accepted: a cast session and a ticket, as `unlock` gives them after the passphrase."""
        ah = self.addr_hash(addr)
        why, reg, _ = self._allowed(acc, game_id)
        if why is not None or reg is not None:
            self._audit(acc, str(game_id), ah, "fail", why or "tournament")
            raise FORBIDDEN
        token = secrets.token_urlsafe(32)
        self.store.add_session(hashlib.sha256(token.encode()).hexdigest(), acc.id, game_id, "table", self._now().isoformat())
        self._audit(acc, game_id, ah, "ok", "table")
        ticket, exp = make_cast_ticket(self.secret, acc.id, acc.username, game_id, self.m.clock())
        return {"session": token, "ticket": ticket, "expires": exp}

    # ---- Show / Regenerate -------------------------------------------------------------------------------------------------------------------
    def _started(self, reg: dict) -> bool:
        target = self.m.docs.get(reg["target_kind"], reg["ref_id"])
        if target is None:
            return False
        ids = target[0]["match_ids"] if reg["target_kind"] == "series" else [reg["ref_id"]]
        for mid in ids:
            hit = self.m.docs.get("match", mid)
            if hit and (hit[0]["status"] in ("started", "finished") or hit[0].get("games")):
                return True
        return False

    def _issue(self, acc, reg_id, again: bool) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        reg = self.c._reg(reg_id)
        if reg["account_a"] != acc.id or reg["status"] != "approved" or not self.m.roles.has(acc, "caster"):
            raise FORBIDDEN
        if acc.id in self.c._players(reg):
            raise FORBIDDEN
        if not self._started(reg):
            raise TournamentError(409, "not_started", "The passphrase can be shown once the game has started.")
        phrase = make_passphrase()
        now = self._now().isoformat()

        def change(r):
            if r["status"] != "approved" or r["account_a"] != acc.id:
                raise FORBIDDEN
            if bool(r.get("pass_hash")) != again:
                raise TournamentError(409, "shown" if not again else "not_shown",
                                      f"The passphrase was shown at {r.get('pass_shown_at')}: press Regenerate for a new one." if not again else "Press Show first.")
            return {**r, "pass_hash": digest(phrase), "pass_shown_at": now}
        self.m._update("registration", reg["id"], change)
        self._audit(acc, "", "", "regenerate" if again else "show", reg["id"])
        return {"passphrase": phrase, "shown_at": now}

    def show(self, acc, reg_id) -> dict:
        return self._issue(acc, reg_id, again=False)

    def regenerate(self, acc, reg_id) -> dict:
        return self._issue(acc, reg_id, again=True)

    # ---- unlocking ---------------------------------------------------------------------------------------------------------------------------
    def unlock(self, acc, game_id, passphrase, addr: str) -> dict:
        ah, since = self.addr_hash(addr), self._since()
        if self.store.count(since, "fail", addr_hash=ah) >= ADDR_FAILS or self.store.count(since, "fail", game_id=str(game_id)) >= GAME_FAILS:
            raise TournamentError(429, "busy", "Too many attempts: wait a few minutes.")
        why, reg, match = self._allowed(acc, game_id)
        if why is None and reg is None:                                    # (a table the players let this caster into: no passphrase, `table_open`)
            why = "table"
        if why is not None:
            self._audit(acc, str(game_id), ah, "fail", why)
            raise FORBIDDEN
        lock = self.store.lock_state(acc.id, game_id)
        if lock and lock["outcome"] == "locked":
            self._audit(acc, game_id, ah, "fail", "locked")
            raise TournamentError(423, "locked", "Too many wrong passphrases: an admin must clear the lock.")
        if not reg.get("pass_hash") or not hmac.compare_digest(digest(passphrase), reg["pass_hash"]):
            self._audit(acc, game_id, ah, "fail", "passphrase")
            fails = self.store.count(max(since, lock["at"]) if lock else since, "fail", account_id=acc.id, game_id=game_id)      # (an admin's clearing starts the count again)
            if fails >= ACCOUNT_FAILS:
                self._audit(acc, game_id, ah, "locked", "passphrase")
                raise TournamentError(423, "locked", "Too many wrong passphrases: an admin must clear the lock.")
            raise TournamentError(403, "wrong_passphrase", f"That is not the passphrase ({ACCOUNT_FAILS - fails} tries left).")
        token = secrets.token_urlsafe(32)
        self.store.add_session(hashlib.sha256(token.encode()).hexdigest(), acc.id, game_id, reg["id"], self._now().isoformat())
        self._audit(acc, game_id, ah, "ok")
        ticket, exp = make_cast_ticket(self.secret, acc.id, acc.username, game_id, self.m.clock())
        return {"session": token, "ticket": ticket, "expires": exp, "match": match["id"]}

    def _session(self, acc, game_id, session_token) -> None:
        """An open cast session of this account on this game, and every check before the passphrase still holds: else the plain 403."""
        s = self.store.get_session(hashlib.sha256(str(session_token or "").encode()).hexdigest()) if session_token else None
        if s is None or acc is None or s["account_id"] != acc.id or s["game_id"] != game_id:
            raise FORBIDDEN
        why, _, _ = self._allowed(acc, game_id)
        if why is not None:
            raise FORBIDDEN

    def ticket(self, acc, game_id, session_token) -> dict:
        """A new cast ticket for an open cast session: the role, the registration and the seat are checked again (a revocation takes effect here)."""
        self._session(acc, game_id, session_token)
        ticket, exp = make_cast_ticket(self.secret, acc.id, acc.username, game_id, self.m.clock())
        return {"ticket": ticket, "expires": exp}

    def view(self, acc, game_id, session_token) -> dict:
        """The casters' view now (both seats), for a caster page that opens or reloads."""
        self._session(acc, game_id, session_token)
        return self.m.live.cast_view(game_id)

    def log(self, acc, game_id, session_token) -> dict:
        self._session(acc, game_id, session_token)
        return self.m.live.cast_log(game_id)

    # ---- admins ------------------------------------------------------------------------------------------------------------------------------
    def attempts(self, acc, game_id=None) -> list[dict]:
        self.m._admin(acc)
        rows = self.store.audit_list(game_id if isinstance(game_id, str) and game_id else None, 300)
        names = self.m._names([r["account_id"] for r in rows])
        return [{**{k: r[k] for k in ("id", "at", "game_id", "outcome", "reason")}, "account_id": r["account_id"], "username": names.get(r["account_id"], r["account_id"]),
                 "address": r["addr_hash"][:8]} for r in rows]

    def clear(self, acc, who, game_id) -> dict:
        """An admin clears a caster's lock on a game (not an admin who plays its match)."""
        self.m._admin(acc)
        target = self.m._account(who)
        if not isinstance(game_id, str) or not game_id:
            raise TournamentError(422, "bad_game", "Which game?")
        try:
            cfg = self.m.live.keeper.state(game_id)["config"]
        except Exception:                                                  # noqa: BLE001
            cfg = {}
        if acc.id in (cfg.get("account_0"), cfg.get("account_1")):
            raise TournamentError(403, "own_match", "An admin who plays in a match has no admin rights over it: ask another admin.")
        if (self.store.lock_state(target.id, game_id) or {}).get("outcome") != "locked":
            return {"status": "not_locked"}
        self._audit(target, game_id, "", "cleared", acc.id)
        return {"status": "cleared"}
