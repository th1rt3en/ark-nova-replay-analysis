"""The routes of the accounts (docs/accounts_plan.md "API and pages", docs/email_sso_plan.md): `/api/auth/*`. They only translate HTTP to `AccountService` and `oidc.py`.

The session is a cookie (`ark_session`, HttpOnly, SameSite=Lax, 30 days); the site and the API share an origin through the Pages proxy, so the browser sends it by itself.
The links in the emails are on the site the player is on: the request's Origin when it is one of ALLOWED_ORIGINS, else PUBLIC_URL (else the first of ALLOWED_ORIGINS;
the request's own host only for a local server). X-Forwarded-Host is never read: anybody can send it to Cloud Run's own address, and a reset link that points to
another site hands that site the token.
"""
import json
import re
import urllib.parse
import urllib.request
from typing import Callable, Optional
from urllib.parse import urlsplit

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from ark_nova.accounts.rating import MIN_LISTED_GAMES
from ark_nova.accounts.service import AccountError, AccountService, GoogleUser, SESSION_DAYS

COOKIE = "ark_session"
FLOW_COOKIE = "ark_google_flow"            # the state / nonce / PKCE verifier of one Google sign-in (oidc.Flow), path /api/auth/google
PENDING_COOKIE = "ark_google_new"          # a Google player who has to choose a username, path /api/auth
MAX_BODY = 4_000
WELCOME = "/account-welcome"


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"status": code, "message": message})


def client_ip(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or (request.headers.get("x-forwarded-for", "").split(",")[0].strip()) or (request.client.host if request.client else "")


def own_origin(request: Request) -> str:
    host = request.headers.get("host") or ""
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    return f"{scheme}://{host}" if host else ""


def same_origin(request: Request, allowed: list[str]) -> bool:
    """A browser POST must come from this site: no Origin header (not a browser) passes, otherwise the origin is the request's own host or one of the configured sites."""
    origin = request.headers.get("origin")
    if not origin:
        return True
    host = request.headers.get("host") or ""
    return urlsplit(origin).netloc == host or origin.rstrip("/") in allowed


def site_of(request: Request, allowed: list[str], fallback: str) -> str:
    """The site address for the links of an email: the page's own site when it is a configured one. Never a site that only the request's headers name
    (Host, X-Forwarded-Host): the token in the link would go to it. The request's own host counts only for a server on this machine (the dev server)."""
    origin = (request.headers.get("origin") or "").rstrip("/")
    if origin and origin in allowed:
        return origin
    if fallback:
        return fallback
    own = own_origin(request)
    if own and urlsplit(own).hostname in ("localhost", "127.0.0.1", "::1", "testserver"):
        return own
    return allowed[0] if allowed else ""


def session_token(request: Request) -> Optional[str]:
    return request.cookies.get(COOKIE)


def safe_next(raw) -> str:
    """A page of this site to go back to: a path, never another site ("//x", "/\\x")."""
    if not isinstance(raw, str) or not raw.startswith("/") or raw.startswith("//") or raw.startswith("/\\") or len(raw) > 300 or any(c in raw for c in "\r\n"):
        return "/"
    return raw


async def json_body(request: Request, allowed_origins: list[str], max_body: int = MAX_BODY) -> dict:
    """The JSON object of a POST from this site (the origin check, the size limit): AccountError otherwise."""
    if not same_origin(request, allowed_origins):
        raise AccountError(403, "bad_origin", "This request did not come from the site.")
    raw = await request.body()
    if len(raw) > max_body:
        raise AccountError(413, "too_large", "That request is too large.")
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        raise AccountError(422, "bad_json", "The body must be JSON.")
    if not isinstance(data, dict):
        raise AccountError(422, "bad_json", "The body must be a JSON object.")
    return data


def turnstile_verifier(secret: str) -> Callable[[str, str], bool]:
    """Asks Cloudflare whether a Turnstile token is valid (the signup and forgot-password forms show the widget when TURNSTILE_SITE_KEY is set)."""
    def verify(token: str, ip: str) -> bool:
        data = urllib.parse.urlencode({"secret": secret, "response": token, "remoteip": ip}).encode()
        try:
            req = urllib.request.Request("https://challenges.cloudflare.com/turnstile/v0/siteverify", data=data, headers={"User-Agent": "ark-nova/1"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return bool(json.loads(r.read()).get("success"))
        except Exception:                                                           # noqa: BLE001
            return False
    return verify


PLAYER_ID = re.compile(r"^(\d{1,12}|P\d{1,9})$")


def add_routes(app: FastAPI, service: AccountService, allowed_origins: list[str], turnstile_site_key: str = "", verify_turnstile: Optional[Callable[[str, str], bool]] = None, roles=None,
               google=None, signer=None, email_on: bool = True) -> None:
    """`google`: an `oidc.GoogleClient` (None = no Google button); `signer`: an `oidc.Signer` for the Google cookies; `email_on`: a mailer is configured (the page says so)."""
    from ark_nova.accounts import oidc

    @app.exception_handler(AccountError)
    async def _account_error(_: Request, e: AccountError):
        return _error(e.status, e.code, e.message)

    async def body_of(request: Request) -> dict:
        return await json_body(request, allowed_origins)

    def secure(request: Request) -> bool:
        return request.headers.get("x-forwarded-proto", request.url.scheme) == "https"

    def set_session(request: Request, resp, token: Optional[str]):
        if token:
            resp.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax", secure=secure(request), path="/")
        else:
            resp.delete_cookie(COOKIE, path="/")
        return resp

    def with_cookie(request: Request, content: dict, token: Optional[str]) -> JSONResponse:
        return set_session(request, JSONResponse(content), token)

    async def captcha(request: Request, body: dict) -> None:
        if verify_turnstile is not None and not await run_in_threadpool(verify_turnstile, str(body.get("turnstile_token") or ""), client_ip(request)):
            raise AccountError(403, "captcha_failed", "The check that you are not a robot failed: reload the page and try again.")

    async def logged_in(request: Request):
        acc = await run_in_threadpool(service.account_for, session_token(request))
        if acc is None:
            raise AccountError(401, "not_logged_in", "Log in first.")
        return acc

    def site(request: Request) -> str:
        return site_of(request, allowed_origins, service.public_url)

    @app.get("/api/auth/me")
    def me(request: Request):
        token = session_token(request)
        acc = service.account_for(token)
        content = {"enabled": True, "account": {**service.public(acc), "roles": roles.roles_of(acc) if roles is not None else []} if acc else None}
        if token:                                  # the login slides on the server when it is used (account_for): the cookie slides with it (every page asks `me`),
            return with_cookie(request, content, token if acc else None)          # and a cookie of a session that has ended is taken away
        return content

    @app.post("/api/auth/check")
    async def check(request: Request):
        body = await body_of(request)
        return await run_in_threadpool(service.check, body.get("username"))

    @app.post("/api/auth/bga")
    async def bga_player(request: Request):
        """The BGA player of an id typed at signup {bga_player_id}: name, Elo, games, whether an account already holds it."""
        body = await body_of(request)
        return await run_in_threadpool(service.bga_player, body.get("bga_player_id"))

    @app.get("/api/auth/config")
    def config():
        return {"turnstile_site_key": turnstile_site_key if verify_turnstile else "", "google": google is not None and signer is not None, "email": email_on}

    @app.get("/api/players/{player_id}")
    def player(player_id: str):
        prof = service.profile(player_id) if PLAYER_ID.match(player_id) else None
        if prof is None:
            return _error(404, "no_player", "No such player.")
        return JSONResponse(prof, headers={"Cache-Control": "public, max-age=60"})

    @app.get("/api/leaderboard/ratings")
    def ratings(fresh: Optional[str] = Query(None, alias="_")):
        return JSONResponse({"min_games": MIN_LISTED_GAMES, "rows": service.ratings_board()}, headers={"Cache-Control": "no-store" if fresh is not None else "public, max-age=60"})

    @app.post("/api/auth/delete")
    async def delete(request: Request):
        body = await body_of(request)
        acc = await logged_in(request)
        await run_in_threadpool(service.delete, acc, body.get("password"), body.get("confirm"))
        return with_cookie(request, {"account": None}, None)

    # ---- email accounts
    @app.post("/api/auth/register")
    async def register(request: Request):
        body = await body_of(request)
        await captcha(request, body)
        bga = body.get("bga_player_id")
        out = await run_in_threadpool(service.register, body.get("username"), body.get("password"), str(bga) if bga not in (None, "") else None,
                                      request.headers.get("user-agent", ""), body.get("email"), site(request))
        return {"account": service.public(out.account), "email_sent": out.email_sent, "confirm_needed": True}

    @app.post("/api/auth/email/resend")
    async def resend(request: Request):
        body = await body_of(request)
        await run_in_threadpool(service.resend_confirmation, body.get("username"), client_ip(request), site(request))
        return {"status": "ok"}

    @app.post("/api/auth/email/confirm")
    async def confirm(request: Request):
        body = await body_of(request)
        acc, token = await run_in_threadpool(service.confirm_email, body.get("token"), request.headers.get("user-agent", ""))
        return with_cookie(request, {"account": service.public(acc)}, token)

    @app.post("/api/auth/login")
    async def login(request: Request):
        body = await body_of(request)
        acc, token = await run_in_threadpool(service.login, body.get("username"), body.get("password"), client_ip(request), request.headers.get("user-agent", ""))
        return with_cookie(request, {"account": service.public(acc)}, token)

    @app.post("/api/auth/logout")
    async def logout(request: Request):
        await body_of(request)
        await run_in_threadpool(service.logout, session_token(request))
        return with_cookie(request, {"account": None}, None)

    @app.post("/api/auth/forgot")
    async def forgot(request: Request):
        body = await body_of(request)
        await captcha(request, body)
        await run_in_threadpool(service.forgot, body.get("username"), client_ip(request), site(request))
        return {"status": "ok"}

    @app.post("/api/auth/reset")
    async def reset(request: Request):
        body = await body_of(request)
        acc, token = await run_in_threadpool(service.reset, body.get("token"), body.get("password"), request.headers.get("user-agent", ""))
        return with_cookie(request, {"account": service.public(acc)}, token)

    # ---- the account settings of the own profile page
    @app.get("/api/auth/account")
    async def account(request: Request):
        acc = await logged_in(request)
        return {**service.public(acc), **await run_in_threadpool(service.settings, acc), "google_available": google is not None and signer is not None}

    @app.post("/api/auth/password")
    async def password(request: Request):
        body = await body_of(request)
        acc = await logged_in(request)
        acc, token = await run_in_threadpool(service.change_password, acc, body.get("current"), body.get("password"), request.headers.get("user-agent", ""))
        return with_cookie(request, {"account": service.public(acc)}, token)

    @app.post("/api/auth/email")
    async def change_email(request: Request):
        body = await body_of(request)
        acc = await logged_in(request)
        await run_in_threadpool(service.change_email, acc, body.get("password"), body.get("email"), site(request))
        return {"status": "ok"}

    @app.post("/api/auth/google/unlink")
    async def unlink(request: Request):
        await body_of(request)
        acc = await logged_in(request)
        await run_in_threadpool(service.unlink_google, acc)
        return {"status": "ok"}

    # ---- Continue with Google
    def flow_cookie(request: Request, resp, value: Optional[str], name: str = FLOW_COOKIE, path: str = "/api/auth/google", seconds: int = oidc.FLOW_SECONDS):
        if value:
            resp.set_cookie(name, value, max_age=seconds, httponly=True, samesite="lax", secure=secure(request), path=path)
        else:
            resp.delete_cookie(name, path=path)
        return resp

    def back(request: Request, page: str, error: str = "", next_page: str = "/"):
        """Back to the site after Google (a relative address: the browser stays on the site it came through). Only the welcome page gets a fragment (the error, or the page to
        go on to): any other page is opened as it was (a replay's fragment is its move)."""
        if page == WELCOME:
            page += "#" + urllib.parse.urlencode({"error": error} if error else {"next": next_page})
        return flow_cookie(request, RedirectResponse(page, status_code=303), None)

    @app.get("/api/auth/google/start")
    def google_start(request: Request, origin: str = "", next: str = "/", mode: str = "login"):
        if google is None or signer is None:
            return _error(404, "google_off", "Google sign-in is not available here.")
        origin = origin.rstrip("/")
        if origin not in allowed_origins and origin != own_origin(request):
            return _error(400, "bad_origin", "Google sign-in is not set up for this site.")
        flow = oidc.new_flow(origin, safe_next(next), "link" if mode == "link" else "login")
        resp = RedirectResponse(oidc.authorization_url(google.client_id, flow), status_code=303)
        return flow_cookie(request, resp, signer.dump("google-flow", flow.__dict__, oidc.FLOW_SECONDS))

    @app.get("/api/auth/google/callback")
    async def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
        if google is None or signer is None:
            return _error(404, "google_off", "Google sign-in is not available here.")
        data = signer.load("google-flow", request.cookies.get(FLOW_COOKIE))
        if data is None:
            return back(request, WELCOME, "google_expired")
        flow = oidc.Flow(**data)
        if error or not code:
            return back(request, flow.next if flow.mode == "link" else WELCOME, "google_cancelled")
        if not state or state != flow.state:
            return back(request, WELCOME, "google_state")
        try:
            g = await run_in_threadpool(google.exchange, code, flow)
            if flow.mode == "link":
                acc = await logged_in(request)
                await run_in_threadpool(service.link_google, acc, g)
                return back(request, flow.next, next_page=flow.next)
            acc, token = await run_in_threadpool(service.google_login, g, request.headers.get("user-agent", ""))
        except AccountError as e:
            return back(request, WELCOME, e.code)
        if acc is not None:
            return set_session(request, back(request, flow.next, next_page=flow.next), token)
        pending = signer.dump("google-new", {"sub": g.subject, "email": g.email, "name": g.name, "next": flow.next}, oidc.PENDING_SECONDS)
        resp = back(request, WELCOME, next_page=flow.next)
        return flow_cookie(request, resp, pending, PENDING_COOKIE, "/api/auth", oidc.PENDING_SECONDS)

    def pending_of(request: Request) -> dict:
        data = signer.load("google-new", request.cookies.get(PENDING_COOKIE)) if signer is not None else None
        if data is None:
            raise AccountError(401, "google_expired", "The Google sign-in has expired. Start again with Continue with Google.")
        return data

    @app.get("/api/auth/google/pending")
    def google_pending(request: Request):
        p = pending_of(request)
        return {"email": p["email"], "name": p["name"], "next": p["next"]}

    @app.post("/api/auth/google/finish")
    async def google_finish(request: Request):
        body = await body_of(request)
        p = pending_of(request)
        bga = body.get("bga_player_id")
        acc, token = await run_in_threadpool(service.google_signup, GoogleUser(p["sub"], p["email"], True, p["name"]), body.get("username"),
                                             str(bga) if bga not in (None, "") else None, request.headers.get("user-agent", ""))
        resp = with_cookie(request, {"account": service.public(acc), "next": p["next"]}, token)
        return flow_cookie(request, resp, None, PENDING_COOKIE, "/api/auth")
