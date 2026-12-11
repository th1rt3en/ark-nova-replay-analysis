"""Give the partner zoo sprites (web/icons/r1c2..r1c6.webp, the continent tiles) the same dark outline as the
university sprites. Drawn on the board they are scaled 1.15x, the universities 1.68x, so the same 4.2 px outline looked
thin on the partner zoos; the outline is thickened to 6.2 sprite px (about 7.1 px on the association board, like the
universities). The band is painted inward, so the silhouette does not change. Also keeps the plain sprite as r1cN_plain.webp. Run once on the fresh output of build_icons.py (a second run resamples the edge again).
(python scripts/thicken_partner_outline.py; needs Pillow, numpy, scipy)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt as edt

ICONS = Path(__file__).resolve().parent.parent / "web" / "icons"
IDS = ["r1c2", "r1c3", "r1c4", "r1c5", "r1c6"]     # Africa, Americas, Asia, Australia, Europe
K = 4                                              # work at 4x for sub pixel precision
CURRENT, TARGET = 4.2, 6.2                         # outline width in sprite px (measured on the university sprites)


def thicken(im: Image.Image) -> Image.Image:
    w, h = im.size
    a = np.asarray(im.convert("RGBA").resize((w * K, h * K), Image.LANCZOS)).astype(float) / 255
    alpha = a[..., 3]
    mask = alpha > 0.5
    d = edt(mask)
    cur, tgt = CURRENT * K, TARGET * K
    core = (d > cur * 0.35) & (d < cur * 0.7) & mask & (alpha > 0.99)
    dark = a[..., :3][core].mean(0)
    wgt = np.where(d >= cur * 0.55, np.clip(tgt - d, 0, 1), 0) * mask
    out = a.copy()
    out[..., :3] = a[..., :3] * (1 - wgt[..., None]) + dark * wgt[..., None]
    out = (np.clip(out, 0, 1) * 255 + 0.5).astype("uint8")
    return Image.fromarray(out, "RGBA").resize((w, h), Image.LANCZOS)


def main() -> None:
    for name in IDS:
        path = ICONS / f"{name}.webp"
        plain = Image.open(path)
        plain.save(ICONS / f"{name}_plain.webp", lossless=True)       # the buttons keep the plain sprite (tilePic in action-bar.js): they draw it small, with a shadow
        thicken(plain).save(path, lossless=True)
        print("thickened", path.name)


if __name__ == "__main__":
    sys.exit(main())
