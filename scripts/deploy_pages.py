"""Deploy the static site (web/) to Cloudflare Pages, with the /api/* proxy function from pages/ (needs node, cloudflare/.env with the API token).

    python scripts/deploy_pages.py [--project ark-nova] [--branch main]

web/ is copied to a temp folder next to pages/_headers and pages/_routes.json, so Cloud Run's own copy of web/ stays free of them. The first run
needs the Pages project (`wrangler pages project create ark-nova --production-branch main`) with the variable CLOUD_RUN_URL set to the Cloud Run
service URL (the same value as in cloudflare/wrangler.jsonc).
"""
import argparse
import json
import os
import re
import shutil
import sys
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CF = ROOT / "cloudflare"


def load_env() -> dict:
    env = dict(os.environ)
    for line in (CF / ".env").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
    env["PATH"] = r"C:\Program Files\nodejs" + os.pathsep + env["PATH"]
    return env


# The live site (the production branch) shows only the replay and the fork: every other feature is "coming soon" in the copy that is uploaded. The API switches the same
# features off with DISABLED_FEATURES on Cloud Run (src/ark_nova/config.py). The repository keeps every page: develop shows them all.
PRODUCTION_BRANCH = "main"
COMING_SOON = {                                             # standalone page -> (title, text)
    "play.html": ("Play a live game", "Playing a live game against a friend is coming soon."),
    "adventure-playground.html": ("Adventure Playground", "The Adventure Playground, with its custom games and lobbies, is coming soon."),
    "lobby.html": ("Custom game lobby", "Custom games and their lobbies are coming soon."),
    "reconstruction.html": ("Reconstruction", "The Reconstruction is coming soon."),
    "arcade.html": ("Arcade", "The Arcade and its daily mini games are coming soon."),
    "arcade/daily-hand.html": ("Daily starting hand", "The daily starting hand puzzle is coming soon."),
    "arcade/who-is-winning.html": ("Who's ahead", "The Who's ahead puzzle is coming soon."),
    "profile.html": ("Player profile", "Player profiles are coming soon."),
    "ratings.html": ("Ratings", "The ratings board is coming soon."),
    "end.html": ("Game result", "The results of live games are coming soon."),
    "drawing-board.html": ("Drawing Board", "The Drawing Board is coming soon."),
    "planning.html": ("Planning", "This page is coming soon."),
    "science-library.html": ("Science Library", "The Science Library is coming soon."),
    "science-library/cards/index.html": ("Card library", "The card library is coming soon."),
    "science-library/actions/index.html": ("Action card library", "The action card library is coming soon."),
}
START_COMING_SOON = ["custom", "sandbox", "mini", "editor", "library"]    # the options of the start page (landing.js) that are coming soon on the production site
LANDING_SCRIPT = re.compile(r'<script type="module" src="/js/landing\.js(?:\?v=[^"]*)?"></script>')   # (index.html may add a version, ?v=..., to refresh the browser's copy)


def coming_soon(site: Path) -> None:
    """The production copy: the pages of the features that are switched off say so; the start page marks its options as coming soon (window.ARK_COMING_SOON, read by landing.js)."""
    template = (ROOT / "pages" / "coming-soon.html").read_text(encoding="utf-8")
    for name, (title, text) in COMING_SOON.items():
        (site / name).write_text(template.replace("{{TITLE}}", title).replace("{{TEXT}}", text), encoding="utf-8")
    for page in site.rglob("*.html"):                       # the logo of the viewer pages leads to the start page (the park) only in the develop copy: here it is a plain picture
        text = page.read_text(encoding="utf-8")
        plain = re.sub(r'<a class="brand" href="/"[^>]*>(.*?)</a>', r'<span class="brand">\1</span>', text, flags=re.S)
        if plain != text:
            page.write_text(plain, encoding="utf-8")
    index = site / "index.html"
    html = index.read_text(encoding="utf-8")
    found = LANDING_SCRIPT.findall(html)
    assert len(found) == 1, "start page: the landing script not found"
    html = html.replace(found[0], '<script>window.ARK_COMING_SOON = ' + json.dumps(START_COMING_SOON) + ';</script>' + chr(10) + found[0])
    index.write_text(html, encoding="utf-8")


# Owner, 2026-11-27: "Hide the main page in production until further notice. The only thing that users should be able to see is the replay page redirected by the plugin."
# While ONLY_REPLAY is on, the production copy keeps only the pages of the extension's way in (import.html, which hands the log over and goes on to the replay) and the replay:
# the viewer is observation-tower.html since the park's places were renamed, replay.html is its old address (a redirect page, kept so old links and the extension still arrive);
# every other page, the start page included, is a plain "not available" page without links (pages/hidden.html). Set it to False to go back to the coming-soon copy above.
ONLY_REPLAY = True
FORK_PUBLIC = True                  # owner 2026-12-11: fork enabled on production again. Before: owner 2026-12-07: "Fork is enabled on prod by mistake, disable it now": fork.html is the hidden page and the replay's Fork button is paled out and cannot be clicked (owner 2026-12-11: it keeps its place, so the control panel looks the same as with the fork on). Set it to True to turn the fork on (and drop "fork" from Cloud Run's DISABLED_FEATURES)
FORK_OFF_STYLE = '<style>#fork, .forkbtn { opacity: .45; pointer-events: none; }</style>'      # (the look of a disabled Fork button, parkposter.css `.forkbtn:disabled`; no hover, no click)
# Owner 2026-12-20: the accounts and the Adventure Playground (lobbies, live play of Ark960, the Ark960 generator) open on production; the start page, the tournaments, the casting,
# the sandbox, the mini games, the map editor and the library stay hidden. The pages of that way in: the playground and its lobby, the play page and the result page, the accounts.
PLAYGROUND_PAGES = {"adventure-playground.html", "lobbies.html", "playground.html", "lobby.html", "play.html", "end.html", "generate-960.html", "profile.html", "ratings.html", "terms.html",
                    "match-history.html", "account-confirm.html", "account-reset.html", "account-settings.html", "account-welcome.html"}      # (lobbies.html / playground.html: old addresses that send to the playground)
# Owner 2026-12-21: the tournaments, the casting and the admin pages open on production too (DISABLED_FEATURES without "casting").
TOURNAMENT_PAGES = {"tournament.html", "match.html", "casting.html", "admin.html"}
PUBLIC_PAGES = {"observation-tower.html", "replay.html", "import.html", "site-stats.html", "online.html"} | ({"fork.html"} if FORK_PUBLIC else set()) | PLAYGROUND_PAGES | TOURNAMENT_PAGES      # (fork.html: only while FORK_PUBLIC; site-stats.html: the site statistics, moved from stats.html on 2026-12-15 so that emufriends.pet/stats can redirect to the stats dashboard, owner 2026-12-01; it shows nothing without the admin secret, INTERNAL_SECRET; online.html sends there)


# Maps that are not released (owner 2026-12-25): their pictures stay out of the production copy too. Empty the list for a map that is released (and see src/ark_nova/live/offered.py).
HIDDEN_MAPS = ("BDW1", "BDW2", "BDW3", "BDW4", "T2")


def only_replay(site: Path) -> None:
    """The production copy while ONLY_REPLAY is on: every page but PUBLIC_PAGES is replaced by pages/hidden.html; the replay's logo is a plain picture; no pictures of HIDDEN_MAPS."""
    for map_id in HIDDEN_MAPS:
        for picture in (site / "maps").rglob(f"map-{map_id}.*"):
            picture.unlink()
    hidden = (ROOT / "pages" / "hidden.html").read_text(encoding="utf-8")
    for page in site.rglob("*.html"):
        name = page.relative_to(site).as_posix()
        if name in PUBLIC_PAGES:
            text = page.read_text(encoding="utf-8")
            plain = re.sub(r'<a class="brand" href="/"[^>]*>(.*?)</a>', r'<span class="brand">\1</span>', text, flags=re.S)
            if not FORK_PUBLIC and 'id="fork"' in plain:                   # (the Fork button keeps its place in the control panel, paled out, out of the tab order and unclickable)
                plain = plain.replace('<button id="fork"', '<button id="fork" tabindex="-1" aria-disabled="true"', 1)
                plain = plain.replace("</head>", FORK_OFF_STYLE + "\n</head>", 1)
            if plain != text:
                page.write_text(plain, encoding="utf-8")
        else:
            page.write_text(hidden, encoding="utf-8")


def engine_bundle(site: Path) -> None:
    """The engine the play page plays its own moves with (src/ark_nova/live/bundle.py): `py/engine-<hash>.zip`, the name `/api/live/config` gives."""
    sys.path.insert(0, str(ROOT / "src"))
    from ark_nova.live import bundle
    (site / "py").mkdir(exist_ok=True)
    (site / "py" / bundle.file_name()).write_bytes(bundle.build()[1])
    sys.path.insert(0, str(ROOT / "scripts"))
    import fetch_pyodide
    shutil.copytree(fetch_pyodide.ensure(), site / "py" / "pyodide")          # (Pyodide itself, pinned and checked: the worker loads it from our own site)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="ark-nova")
    ap.add_argument("--branch", default="main")
    args = ap.parse_args()
    env = load_env()
    wrangler = str(CF / "node_modules" / ".bin" / ("wrangler.cmd" if os.name == "nt" else "wrangler"))
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / "site"
        shutil.copytree(ROOT / "web", site)
        for name in ("_headers", "_routes.json"):
            shutil.copy(ROOT / "pages" / name, site / name)
        engine_bundle(site)
        if args.branch == PRODUCTION_BRANCH:
            only_replay(site) if ONLY_REPLAY else coming_soon(site)
        subprocess.run([wrangler, "pages", "deploy", str(site), "--project-name", args.project, "--branch", args.branch, "--commit-dirty=true"],
                       env=env, cwd=ROOT / "pages", check=True)


if __name__ == "__main__":
    main()
