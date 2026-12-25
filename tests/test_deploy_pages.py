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
    assert d.ONLY_REPLAY and d.FORK_PUBLIC and d.PUBLIC_PAGES == {"observation-tower.html", "replay.html", "import.html", "site-stats.html", "online.html", "fork.html"} | d.PLAYGROUND_PAGES | d.TOURNAMENT_PAGES      # (fork on again: owner 2026-12-11)      # (the statistics page needs the admin secret)
    site = tmp_path / "site"
    for name in [p.relative_to(ROOT / "web").as_posix() for p in (ROOT / "web").rglob("*.html")]:
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "web" / name, site / name)
    for name in ("maps/map-BDW1.jpg", "maps/winter/map-T2.jpg", "maps/map-1.jpg"):
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        (site / name).write_bytes(b"x")
    d.only_replay(site)
    assert [p.name for p in (site / "maps").rglob("*.jpg")] == ["map-1.jpg"]                 # (no pictures of the maps that are not released, owner 2026-12-25)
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
    assert d.FORK_OFF_STYLE not in replay and 'aria-disabled="true"' not in replay       # Fork on in production (owner, 2026-12-11): the button works
    assert (site / "fork.html").read_text(encoding="utf-8") != hidden                   # and the fork page is served
    assert "location.replace('/observation-tower'" in (site / "replay.html").read_text(encoding="utf-8")
    assert (site / "index.html").read_text(encoding="utf-8") == hidden
    assert "play.html" in d.PLAYGROUND_PAGES and "generate-960.html" in d.PLAYGROUND_PAGES               # (owner 2026-12-20: the accounts and the playground are open)
    for name in ("tournament", "match", "casting", "admin"):                                        # (owner 2026-12-21: the tournaments, the casting and the admin pages are open)
        assert (site / (name + ".html")).read_text(encoding="utf-8") != hidden, name
    for name in ("park", "arcade", "library", "science-library", "reconstruction", "drawing-board"):          # (the park's short addresses and the other features stay hidden on production)
        assert (site / (name + ".html")).read_text(encoding="utf-8") == hidden, name
