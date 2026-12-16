"""Continue with Google: the OpenID Connect "authorization code" flow run by the server (docs/email_sso_plan.md 3.3). No Google script runs on our pages and the client
secret stays on Cloud Run.

1. `start`: a random `state`, `nonce` and PKCE verifier go into a short signed cookie (`FlowCookie`), and the browser is sent to Google.
2. Google sends the browser back to `/api/auth/google/callback?code&state`: the state must match the cookie's, the code is swapped for tokens at Google's token endpoint
   (with the verifier), and the ID token's claims are checked: issuer, audience = our client id, expiry, nonce.

The ID token is not checked against Google's signing keys: it comes straight from Google's token endpoint over TLS, which OpenID Connect Core 1.0 section 3.1.3.7 (item 6)
allows in place of the signature ("the TLS server validation MAY be used to validate the issuer in place of checking the token signature"). That saves a JWT library.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional

from ark_nova.accounts.service import AccountError, GoogleUser

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
CALLBACK = "/api/auth/google/callback"
FLOW_SECONDS = 600                     # the time a player has at Google's page
PENDING_SECONDS = 900                  # the time a new Google player has to choose a username


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class Signer:
    """Signed, expiring little JSON values for cookies (`<payload>.<HMAC-SHA256>`), each kind under its own purpose so one can never pass as another."""

    def __init__(self, secret: bytes, clock: Callable[[], float] = time.time):
        self.secret, self.clock = secret, clock

    def dump(self, purpose: str, data: dict, seconds: int) -> str:
        payload = _b64(json.dumps({**data, "_e": int(self.clock()) + seconds}, separators=(",", ":")).encode())
        return payload + "." + hmac.new(self.secret, f"{purpose}|{payload}".encode(), hashlib.sha256).hexdigest()

    def load(self, purpose: str, value: Optional[str]) -> Optional[dict]:
        if not value or "." not in value:
            return None
        payload, sig = value.rsplit(".", 1)
        if not hmac.compare_digest(hmac.new(self.secret, f"{purpose}|{payload}".encode(), hashlib.sha256).hexdigest(), sig):
            return None
        try:
            data = json.loads(_unb64(payload))
        except ValueError:
            return None
        if not isinstance(data, dict) or not isinstance(data.get("_e"), int) or data["_e"] < self.clock():
            return None
        data.pop("_e")
        return data


@dataclass(frozen=True)
class Flow:
    """What the cookie of one sign-in keeps until Google sends the player back."""
    state: str
    nonce: str
    verifier: str
    origin: str             # the site the player started from (the redirect URI is on it, so the session cookie lands there)
    next: str               # the page to go back to
    mode: str               # "login" or "link" (the profile page links Google to the account that is logged in)


def new_flow(origin: str, next_page: str, mode: str) -> Flow:
    return Flow(secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48), origin, next_page, mode)


def authorization_url(client_id: str, flow: Flow) -> str:
    challenge = _b64(hashlib.sha256(flow.verifier.encode()).digest())
    q = {"client_id": client_id, "redirect_uri": flow.origin + CALLBACK, "response_type": "code", "scope": "openid email profile", "state": flow.state, "nonce": flow.nonce,
         "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account"}
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def _post_form(url: str, form: dict, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), method="POST", headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "ark-nova/1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
        except ValueError:
            body = {}
        raise AccountError(502, "google_failed", f"Google refused the sign-in ({body.get('error', e.code)}). Try again.")
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
        raise AccountError(502, "google_failed", "Google did not answer. Try again.")


class GoogleClient:
    def __init__(self, client_id: str, client_secret: str, post: Callable[[str, dict], dict] = _post_form, clock: Callable[[], float] = time.time):
        self.client_id, self.client_secret, self.post, self.clock = client_id, client_secret, post, clock

    def exchange(self, code: str, flow: Flow) -> GoogleUser:
        """Swaps the code for the ID token and checks its claims."""
        out = self.post(TOKEN_URL, {"code": code, "client_id": self.client_id, "client_secret": self.client_secret, "redirect_uri": flow.origin + CALLBACK,
                                    "grant_type": "authorization_code", "code_verifier": flow.verifier})
        token = out.get("id_token") if isinstance(out, dict) else None
        if not isinstance(token, str) or token.count(".") != 2:
            raise AccountError(502, "google_failed", "Google did not send an ID token. Try again.")
        try:
            claims = json.loads(_unb64(token.split(".")[1]))
        except ValueError:
            raise AccountError(502, "google_failed", "Google's ID token could not be read. Try again.")
        aud = claims.get("aud")
        if claims.get("iss") not in ISSUERS or (aud != self.client_id and not (isinstance(aud, list) and self.client_id in aud)):
            raise AccountError(403, "google_bad_token", "That sign-in was not for this site.")
        if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < self.clock() - 60:
            raise AccountError(403, "google_bad_token", "That sign-in has expired. Try again.")
        if not hmac.compare_digest(str(claims.get("nonce", "")), flow.nonce):
            raise AccountError(403, "google_bad_token", "That sign-in does not belong to this browser. Try again.")
        if not isinstance(claims.get("sub"), str) or not isinstance(claims.get("email"), str):
            raise AccountError(403, "google_bad_token", "Google did not say which account this is.")
        verified = claims.get("email_verified")
        return GoogleUser(claims["sub"], claims["email"], verified is True or verified == "true", str(claims.get("name") or "")[:80])
