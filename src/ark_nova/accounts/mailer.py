"""The emails of the accounts (docs/email_sso_plan.md, section 4): the confirmation link, the password reset link, "your password was changed", the change of address.

`CloudflareMailer` asks the Worker to send (`POST /internal/mail/send`, signed like the store routes; the Worker sends with its `send_email` binding, Cloudflare Email Service), so
Cloud Run holds no email key. `FileMailer` (the dev server) writes each email to a folder and prints the link; `MemoryMailer` (tests) keeps them in a list; `NoMailer` refuses.
"""
import html
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

SITE = "Park Nova"


class MailError(Exception):
    """The email could not be sent (no mailer configured, or the provider refused it)."""


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    html: str
    link: str = ""             # the one link of the email, if any (the dev server prints it, the tests follow it)


class Mailer:
    def send(self, mail: Mail) -> None:
        raise NotImplementedError


class NoMailer(Mailer):
    def send(self, mail):
        raise MailError("no mailer is configured")


class MemoryMailer(Mailer):
    def __init__(self):
        self.outbox: list[Mail] = []

    def send(self, mail):
        self.outbox.append(mail)

    def last(self, to: Optional[str] = None) -> Mail:
        for m in reversed(self.outbox):
            if to is None or m.to.lower() == to.lower():
                return m
        raise LookupError(f"no email to {to}")


class FileMailer(Mailer):
    """Writes each email as a .txt file (headers, the text, the HTML) to `folder` and prints the link: the dev server sends nothing."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def send(self, mail):
        self.folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        safe = re.sub(r"[^A-Za-z0-9]+", "_", mail.to)[:40]
        path = self.folder / f"{stamp}-{safe}.txt"
        n = 1
        while path.exists():
            n += 1
            path = self.folder / f"{stamp}-{safe}-{n}.txt"
        path.write_text(f"To: {mail.to}\nSubject: {mail.subject}\n\n{mail.text}\n\n---- HTML ----\n{mail.html}\n", encoding="utf-8")
        print(f"[mail] to {mail.to}: {mail.subject} -> {path}" + (f"\n[mail] link: {mail.link}" if mail.link else ""), flush=True)


class CloudflareMailer(Mailer):
    """Through the Worker (cloudflare/src/mail.ts): one signed POST per email."""

    def __init__(self, base_url: str, secret: str, sender: str, timeout: float = 15.0):
        self.base, self.secret, self.sender, self.timeout = base_url.rstrip("/"), secret, sender, timeout

    def send(self, mail):
        from ark_nova.live.keeper import USER_AGENT, sign
        path = "/internal/mail/send"
        data = json.dumps({"to": mail.to, "from": {"email": self.sender, "name": SITE}, "subject": mail.subject, "text": mail.text, "html": mail.html}, separators=(",", ":")).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST", headers={**sign(self.secret, "POST", path, data), "Content-Type": "application/json", "User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                r.read()
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read())
            except ValueError:
                body = {}
            raise MailError(f"{e.code} {body.get('code') or body.get('message') or ''}".strip())
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise MailError(str(e))


# ---- the emails ----------------------------------------------------------------------------------------------------------------------------------------------------------------------

def _page(title: str, paragraphs: list[str], link: str = "", button: str = "") -> str:
    """A plain email body: a few paragraphs and at most one button (no images, no tracking)."""
    parts = [f'<p style="margin:0 0 14px">{p}</p>' for p in paragraphs]
    if link:
        parts.append(f'<p style="margin:22px 0"><a href="{html.escape(link)}" style="background:#2f6b3f;color:#ffffff;padding:11px 20px;border-radius:6px;text-decoration:none;font-weight:bold">'
                     f'{html.escape(button)}</a></p><p style="margin:0 0 14px;font-size:13px;color:#555">If the button does not work, copy this address into your browser:<br>'
                     f'<span style="word-break:break-all">{html.escape(link)}</span></p>')
    return (f'<!DOCTYPE html><html><body style="margin:0;padding:24px;background:#f4f1e8;font-family:Arial,Helvetica,sans-serif;color:#222">'
            f'<div style="max-width:520px;margin:0 auto;background:#ffffff;border-radius:10px;padding:26px 28px">'
            f'<h1 style="font-size:20px;margin:0 0 18px">{html.escape(title)}</h1>{"".join(parts)}'
            f'<p style="margin:24px 0 0;font-size:12px;color:#777">{SITE} · this email was sent because of an action on your account. Replies are not read.</p></div></body></html>')


def confirm_mail(to: str, username: str, link: str, hours: int) -> Mail:
    name = html.escape(username)
    text = (f"Hello {username},\n\nPlease confirm your email address to start using your {SITE} account:\n\n{link}\n\n"
            f"The link works for {hours} hours. If you did not sign up, ignore this email: the account is deleted after a few days.\n")
    return Mail(to, f"Confirm your {SITE} account", text,
                _page("Confirm your email", [f"Hello {name},", f"Please confirm your email address to start using your {SITE} account.",
                                             f"The link works for {hours} hours. If you did not sign up, ignore this email: the account is deleted after a few days."], link, "Confirm my email"), link)


def reset_mail(to: str, username: str, link: str, minutes: int) -> Mail:
    name = html.escape(username)
    text = (f"Hello {username},\n\nSomeone (hopefully you) asked to reset the password of your {SITE} account. Choose a new password here:\n\n{link}\n\n"
            f"The link works for {minutes} minutes and only once. If you did not ask for it, ignore this email: your password stays the same.\n")
    return Mail(to, f"Reset your {SITE} password", text,
                _page("Reset your password", [f"Hello {name},", f"Someone (hopefully you) asked to reset the password of your {SITE} account.",
                                              f"The link works for {minutes} minutes and only once. If you did not ask for it, ignore this email: your password stays the same."], link, "Choose a new password"), link)


def password_changed_mail(to: str, username: str) -> Mail:
    name = html.escape(username)
    text = (f"Hello {username},\n\nThe password of your {SITE} account was just changed, and every other device was logged out.\n\n"
            f"If this was not you, reset your password at once with \"Forgot password?\" in the login window.\n")
    return Mail(to, f"Your {SITE} password was changed", text,
                _page("Your password was changed", [f"Hello {name},", f"The password of your {SITE} account was just changed, and every other device was logged out.",
                                                    "If this was not you, reset your password at once with <b>Forgot password?</b> in the login window."]))


def change_email_mail(to: str, username: str, link: str, hours: int) -> Mail:
    name = html.escape(username)
    text = f"Hello {username},\n\nConfirm that this is the new email address of your {SITE} account:\n\n{link}\n\nThe link works for {hours} hours. If you did not ask for this, ignore this email.\n"
    return Mail(to, f"Confirm your new {SITE} email address", text,
                _page("Confirm your new email address", [f"Hello {name},", f"Confirm that this is the new email address of your {SITE} account.",
                                                         f"The link works for {hours} hours. If you did not ask for this, ignore this email."], link, "Confirm this address"), link)


def email_changed_mail(to: str, username: str, new_email: str) -> Mail:
    name, masked = html.escape(username), mask(new_email)
    text = (f"Hello {username},\n\nThe email address of your {SITE} account was changed to {masked}. Emails about the account now go there.\n\n"
            f"If this was not you, contact the {SITE} team at once.\n")
    return Mail(to, f"Your {SITE} email address was changed", text,
                _page("Your email address was changed", [f"Hello {name},", f"The email address of your {SITE} account was changed to <b>{html.escape(masked)}</b>. Emails about the account now go there.",
                                                         f"If this was not you, contact the {SITE} team at once."]))


def mask(email: str) -> str:
    """j***@example.com: enough to recognise one's own address, not enough to read someone else's."""
    local, _, domain = email.partition("@")
    return (local[:1] + "***@" + domain) if domain else "***"
