"""Render the vector redraws of the partner zoo / university tiles, the Map 9 continents and the species / continent badges.

The SVG masters are in assets_src/icons_vector/ (made by another artist from the sprites of BGA's sheet, owner 2026-12-19; each keeps the canvas size of
the sprite it replaces, so the geometry of the page does not change). They are rendered in headless Chromium and written to:

* the 15 association tiles (partner zoos r1c2..r1c6, universities r7c14, r7c15, r8c1..r8c8): 4x lossless in assets_src/icons_hd_lossless/tile-*.webp, the
  full size copy web/icons_hd/ (WebP 95) and the 256 px copy web/icons_256/ that the page loads; icons.js `HD_ICON` points the sprite ids there. The partner zoo
  buttons use the same tile with a thinner outline (`tile-partner-<name>_plain.webp`, the old `r1cN_plain.webp`: action-bar.js `tilePic`).
* the 5 continent silhouettes of the Map 9 markers: web/continents/<name>.png (4x, same aspect as before: board.js `CONT`).
* the 14 badges (5 continents, 6 species, Bear, Bear2, Pet, Species, Continents): web/badges/<name>.webp (3x, the "Original" layout with its background).

    python scripts/build_vector_icons.py [--root DIR]

Needs Pillow and playwright (Chromium). Run it again after changing a master. `scripts/build_icons.py` does not cut these ids again (they are
in HD_ICON) and `scripts/build_badges.py` must not be run over the 14 badges (it would bring back BGA's sprites).
"""
from __future__ import annotations

import argparse
import io
import re
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

TILES = {                                           # sprite id -> (folder of the master, file stem of the page's picture)
    "r1c2": ("PartnerZoos", "tile-partner-africa"), "r1c3": ("PartnerZoos", "tile-partner-americas"), "r1c4": ("PartnerZoos", "tile-partner-asia"),
    "r1c5": ("PartnerZoos", "tile-partner-australia"), "r1c6": ("PartnerZoos", "tile-partner-europe"),
    "r7c14": ("Universities", "tile-university-generic"), "r7c15": ("Universities", "tile-university-reputation-hand"),
    "r8c1": ("Universities", "tile-university-science-bird"), "r8c2": ("Universities", "tile-university-science-herbivore"),
    "r8c3": ("Universities", "tile-university-science-marine"), "r8c4": ("Universities", "tile-university-science-predator"),
    "r8c5": ("Universities", "tile-university-science-primate"), "r8c6": ("Universities", "tile-university-science-reputation"),
    "r8c7": ("Universities", "tile-university-science-reptile"), "r8c8": ("Universities", "tile-university-science-science"),
}
CONTINENTS = ["Africa", "Americas", "Asia", "Australia", "Europe"]
BADGES = ["Africa", "Americas", "Asia", "Australia", "Europe", "Bird", "Herbivore", "Predator", "Primate", "Reptile", "SeaAnimal", "Bear", "Bear2", "Pet", "Species", "Continents"]
TILE_SCALE, CONTINENT_SCALE, BADGE_SCALE = 4, 4, 3
THIN_BY = 2.0                                       # sprite px the partner zoo outline is made thinner by for the plain copy (as before: 6.2 thick, 4.2 plain)
SIZE_256 = 256


def render(page, svg: Path, scale: int, thinner: bool = False) -> Image.Image:
    text = svg.read_text(encoding="utf-8")
    if thinner:                                     # the partner zoo outline is the last path, a stroke of 6.1 (the thick board look); the plain copy has 4.1
        text = re.sub(r'stroke-width="6\.1"(?=[^>]*/>\s*</svg>)', f'stroke-width="{6.1 - THIN_BY}"', text)
        assert f'stroke-width="{6.1 - THIN_BY}"' in text
    m = re.search(r'<svg[^>]*\swidth="(\d+(?:\.\d+)?)"[^>]*\sheight="(\d+(?:\.\d+)?)"', text)
    w, h = round(float(m.group(1))), round(float(m.group(2)))
    page.set_viewport_size({"width": w, "height": h})
    page.set_content('<body style="margin:0;background:transparent">' + text + "</body>")
    png = page.screenshot(omit_background=True, clip={"x": 0, "y": 0, "width": w, "height": h})
    return Image.open(io.BytesIO(png)).convert("RGBA")


def small(im: Image.Image) -> Image.Image:
    w, h = im.size
    f = SIZE_256 / max(w, h)
    return im.convert("RGBa").resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS).convert("RGBA") if f < 1 else im


def save_tile(im: Image.Image, root: Path, stem: str) -> None:
    lossless = root / "assets_src" / "icons_hd_lossless"
    hd, s256 = root / "web" / "icons_hd", root / "web" / "icons_256"
    for d in (lossless, hd, s256):
        d.mkdir(parents=True, exist_ok=True)
    im.save(lossless / f"{stem}.webp", "WEBP", lossless=True, method=6)
    im.save(hd / f"{stem}.webp", "WEBP", quality=95, alpha_quality=100, method=6)
    small(im).save(s256 / f"{stem}.webp", "WEBP", quality=90, alpha_quality=100, method=6)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    root = Path(ap.parse_args().root)
    src = root / "assets_src" / "icons_vector"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(device_scale_factor=TILE_SCALE)
        for sid, (folder, stem) in TILES.items():
            im = render(page, src / folder / f"{sid}.svg", TILE_SCALE)
            save_tile(im, root, stem)
            if folder == "PartnerZoos":
                save_tile(render(page, src / folder / f"{sid}.svg", TILE_SCALE, thinner=True), root, stem + "_plain")
            print(f"{sid:6s} {stem:40s} {im.size}")
        page = browser.new_page(device_scale_factor=CONTINENT_SCALE)
        for name in CONTINENTS:
            im = render(page, src / "Map9" / f"{name}.svg", CONTINENT_SCALE)
            (root / "web" / "continents").mkdir(parents=True, exist_ok=True)
            im.save(root / "web" / "continents" / f"{name}.png", optimize=True)
            print(f"continent {name:10s} {im.size}")
        page = browser.new_page(device_scale_factor=BADGE_SCALE)
        for name in BADGES:
            im = render(page, src / "Badges" / "Original" / f"{name}.svg", BADGE_SCALE)
            (root / "web" / "badges").mkdir(parents=True, exist_ok=True)
            im.save(root / "web" / "badges" / f"{name}.webp", "WEBP", quality=92, alpha_quality=100, method=6)
            print(f"badge {name:10s} {im.size}")
        browser.close()


if __name__ == "__main__":
    main()
