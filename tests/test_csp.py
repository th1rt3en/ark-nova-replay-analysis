"""The Content-Security-Policy of the live play and tournament pages (docs/casting_plan.md section 9, security review S6): the header is set for each page, it allows no
inline script, and the pages have no inline script or inline event handler that it would block."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("play", "casting", "match", "admin", "match-history", "account-settings")          # (the account pages of the account menu, owner 2026-12-18)


def _rules() -> dict:
    out, path = {}, None
    for line in (ROOT / "pages" / "_headers").read_text(encoding="utf8").splitlines():
        if line.startswith("/"):
            path = line.strip()
        elif line.strip().startswith("Content-Security-Policy:") and path:
            out[path] = line.split(":", 1)[1].strip()
    return out


def test_every_page_has_the_policy_and_it_allows_no_inline_script():
    rules = _rules()
    for page in PAGES:
        for path in (f"/{page}", f"/{page}.html"):
            csp = rules.get(path)
            assert csp, path
            directives = dict((d.strip().split(" ", 1) + [""])[:2] for d in csp.split(";") if d.strip())
            assert "'unsafe-inline'" not in directives["script-src"] and "'unsafe-eval'" not in directives["script-src"]
            assert directives["object-src"] == "'none'" and "frame-ancestors" in directives
            assert all(h.endswith("workers.dev") or h == "'self'" for h in directives["connect-src"].split() if not h.startswith("'self'")), directives["connect-src"]


def test_the_pages_have_no_inline_script():
    for page in PAGES:
        html = (ROOT / "web" / f"{page}.html").read_text(encoding="utf8")
        for tag in re.findall(r"<script\b[^>]*>", html):
            assert "src=" in tag, (page, tag)
        assert not re.search(r"<[a-z][^>]*\son[a-z]+\s*=", html), page                     # (no onclick= and the like)
        assert "javascript:" not in html, page
