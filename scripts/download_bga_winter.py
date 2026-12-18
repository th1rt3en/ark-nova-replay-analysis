"""Download BGA's Ark Nova winter theme (setting Layout > Theme = Winter, released 2026-12-17) into bga_ui_screenshots/winter/.

Every image of the theme is named in BGA's arknova.css: the script reads the stylesheet of one release, takes each url(...) with
"winter" in it and saves the file under the same path (bga_ui_screenshots/winter/img/...), plus the stylesheet itself
(bga_ui_screenshots/winter/arknova.css: the sprite positions of winter-workers.png, winter-cubes.png, winter-enclosures.jpg, ...).

What the release 261217-1547 has (275 files, about 23 MB):
  img/animals/winter/A401..A560_*.jpg      winter photos of the 160 animals (the top part of the card, .ark-card-top)
  img/sponsors/winter/S201..S281_*.jpg     winter photos of the 81 sponsors (+ S250_MW)
  img/maps/winter/map-<id>.jpg             23 maps (0-14, A, T1, 1a/2a/3a/5a/7a/8a; no 4a / 6a), same framing as web/maps/
  img/winter-enclosures.jpg                the enclosure / building sprites
  img/winter-workers.png                   the snowman workers
  img/winter-cubes.png                     the player cubes with the snowflake
  img/winter-projects.jpg                  the conservation project sheet
  img/winter-association-board(-marine).jpg, winter-association-player-board.jpg,
  img/winter-reputation-track.jpg, winter-score-board-conservation.jpg

Run from the repo root with the system python:  python scripts/download_bga_winter.py [--release 261217-1547] [--force]
Existing files are kept unless --force. A later BGA release has a new number: take it from the arknova.css address in the
browser's network tab (.../games/arknova/<release>/arknova.css).
"""
import argparse
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "bga_ui_screenshots" / "winter"
BASE = "https://x.boardgamearena.net/data/themereleases/current/games/arknova/{release}/"
HEADERS = {"User-Agent": "Mozilla/5.0"}          # the default urllib agent gets a 403


def fetch(url: str) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60).read()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default="261217-1547")
    ap.add_argument("--force", action="store_true", help="download files that already exist again")
    args = ap.parse_args()
    base = BASE.format(release=args.release)

    css = fetch(base + "arknova.css")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "arknova.css").write_bytes(css)
    paths = sorted({m.group(1) for m in re.finditer(r"url\([\"']?([^\"')]+)[\"']?\)", css.decode("utf8"))
                    if "winter" in m.group(1) and not m.group(1).startswith("http")})
    print(f"{len(paths)} winter files in arknova.css of {args.release}")

    got = kept = 0
    failed = []
    for i, p in enumerate(paths, 1):
        target = OUT / p
        if target.exists() and not args.force:
            kept += 1
            continue
        try:
            data = fetch(base + p)
        except (urllib.error.URLError, TimeoutError) as e:
            failed.append(f"{p}: {e}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        got += 1
        if i % 25 == 0:
            print(f"  {i}/{len(paths)}")
    print(f"downloaded {got}, kept {kept}, failed {len(failed)}")
    for f in failed:
        print("  " + f)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
