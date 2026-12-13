"""Make the small copies of the HD icons that the site loads: web/icons_256/<name>.webp (longest side 256 px).

web/icons_hd keeps every icon at its full resolution (about 1000-1400 px; the lossless originals are in assets_src/icons_hd_lossless/), but the
page shows them at 28-120 px, so it loads these copies instead (owner 2026-12-12): 256 px is sharp up to 128 px on a 2x screen and the files are
a fraction of the size. The vector pictures (web/icons_hd/*.svg) stay where they are. The placement bonus pictures of web/bonus/ (pavilion,
Hollywood H) get copies in web/icons_256/bonus/.

    python scripts/compress_hd_icons.py      # (when an HD picture changed) then
    python scripts/build_icons_256.py        # writes web/icons_256/ from web/icons_hd/ (the lossless original when there is one) and web/bonus/

Needs Pillow. The pictures are scaled premultiplied (no dark fringe at the transparent edge), saved as WebP quality 90 with lossless alpha.
Add a new icon to web/icons_hd/ and run this; the page code points at /icons_256/ for every .webp (iconUrl in web/js/icons.js and the literal paths).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
HD = WEB / "icons_hd"
LOSSLESS = ROOT / "assets_src" / "icons_hd_lossless"
OUT = WEB / "icons_256"
SIZE = 256
EXTRA = {"bonus/pavilion.webp": WEB / "bonus" / "pavilion.webp", "bonus/hollywood_h.webp": WEB / "bonus" / "hollywood_h.webp"}


def small(src: Path, dst: Path) -> None:
    im = Image.open(src).convert("RGBA")
    w, h = im.size
    f = SIZE / max(w, h)
    if f < 1:
        im = im.convert("RGBa").resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS).convert("RGBA")
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "WEBP", quality=90, alpha_quality=100, method=6)


def main() -> None:
    jobs = {}
    for p in sorted(HD.glob("*.webp")):
        orig = LOSSLESS / p.name
        jobs[p.name] = orig if orig.exists() else p
    for name, p in EXTRA.items():
        jobs[name] = p
    total_in = total_out = 0
    for name, src in jobs.items():
        dst = OUT / name
        small(src, dst)
        web = HD / name if (HD / name).exists() else src
        total_in += web.stat().st_size
        total_out += dst.stat().st_size
        print(f"{name:40s} {Image.open(dst).size[0]:4d} x {Image.open(dst).size[1]:<4d} {web.stat().st_size // 1024:5d} KB -> {dst.stat().st_size // 1024:3d} KB")
    print(f"{len(jobs)} pictures: {total_in // 1024} KB -> {total_out // 1024} KB")


if __name__ == "__main__":
    main()
