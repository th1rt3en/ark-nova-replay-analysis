"""The production copy of the static site (scripts/deploy_pages.py): while ONLY_REPLAY is on (owner, 2026-11-27) only the extension's way in (import.html), the
replay and the fork (fork.html) are shown; every other page, the start page included, is the plain hidden page."""
import importlib.util
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _deploy():
    spec = importlib.util.spec_from_file_location("deploy_pages", ROOT / "scripts" / "deploy_pages.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_production_shows_only_the_replay_and_the_import_page(tmp_path):
    d = _deploy()
    assert d.ONLY_REPLAY and not d.FORK_PUBLIC and d.PUBLIC_PAGES == {"observation-tower.html", "replay.html", "import.html", "stats.html", "online.html"}      # (fork off: owner 2026-12-07)      # (the statistics page needs the admin secret)
    site = tmp_path / "site"
    for name in [p.relative_to(ROOT / "web").as_posix() for p in (ROOT / "web").rglob("*.html")]:
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "web" / name, site / name)
    d.only_replay(site)
    hidden = (ROOT / "pages" / "hidden.html").read_text(encoding="utf-8")
    assert "href=\"/" not in hidden.replace('href="/brand/', "").replace('href="/style.css"', "")       # (no way on from the hidden page)
    for page in site.rglob("*.html"):
        name = page.relative_to(site).as_posix()
        text = page.read_text(encoding="utf-8")
        if name in d.PUBLIC_PAGES:
            assert text != hidden and '<a class="brand" href="/"' not in text, name
        else:
            assert text == hidden, name
    replay = (site / "observation-tower.html").read_text(encoding="utf-8")             # (the viewer; replay.html is its old address, a redirect page)
    assert d.FORK_OFF_STYLE in replay and '<button id="fork" tabindex="-1" aria-disabled="true"' in replay and "display: none" not in replay      # Fork off on production (owner, 2026-12-07): the button keeps its place, paled out and unclickable (owner, 2026-12-11)
    assert (site / "fork.html").read_text(encoding="utf-8") == hidden                   # and the fork page is the hidden page
    assert "location.replace('/observation-tower'" in (site / "replay.html").read_text(encoding="utf-8")
    assert (site / "index.html").read_text(encoding="utf-8") == hidden
