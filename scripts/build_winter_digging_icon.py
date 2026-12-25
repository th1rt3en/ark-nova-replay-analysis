"""The digging bonus of map 10 (rescue.webp) in the Winter theme: web/icons_256/winter/rescue.webp (icons.js `WINTER_WEBP`). Its yellow becomes the frosted yellow of the other winter
bonuses (winter/pentagon.webp), its orange and greens a little paler. Needs Pillow, numpy:  python scripts/build_winter_digging_icon.py"""
from pathlib import Path

import numpy as np
from PIL import Image

WEB = Path(__file__).resolve().parents[1] / 'web' / 'icons_256'
FROST = np.array((248, 233, 142), float)


def main():
    a = np.asarray(Image.open(WEB / 'rescue.webp').convert('RGBA')).astype(float)
    c = a[..., :3]
    hi, lo = c.max(2), c.min(2)
    sat = (hi - lo) / np.maximum(hi, 1)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    hue = np.where(hi == r, 60 * (g - b) / np.maximum(hi - lo, 1), np.where(hi == g, 120 + 60 * (b - r) / np.maximum(hi - lo, 1), 240)) % 360
    yellow = np.clip((sat - 0.45) / 0.3, 0, 1) * np.clip((hue - 47) / 4, 0, 1) * np.clip((61 - hue) / 2, 0, 1)
    colour = np.clip((sat - 0.45) / 0.3, 0, 1) * ((hue > 25) & (hue < 160))
    pale = hi[..., None] + (c - hi[..., None]) * 0.72                                   # (28 % less saturated, as bright)
    out = c * (1 - colour[..., None]) + pale * colour[..., None]
    out = out * (1 - yellow[..., None]) + FROST * (hi / 252)[..., None] * yellow[..., None]
    im = np.dstack([np.clip(out, 0, 255), a[..., 3]]).round().astype(np.uint8)
    Image.fromarray(im, 'RGBA').save(WEB / 'winter' / 'rescue.webp', quality=90, method=6)


if __name__ == '__main__':
    main()
