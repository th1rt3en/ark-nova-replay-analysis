"""The lit Hollywood H of maps 8 / 8a in the Winter theme: web/icons_256/winter/hollywood_h.webp (board.js). It is BGA's own sign: its winter picture of map 8a has it
printed three times on different snow, the middle value of the three and the outline of the sign give the sign, the colour round it the glow, without the snow.
The picture is 113 x 113 px of the map around the middle of the hex, times 4. Needs Pillow, numpy, opencv-python:  python scripts/build_winter_hollywood_h.py"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'bga_ui_screenshots' / 'winter' / 'img' / 'maps' / 'winter' / 'map-8a.jpg'
OUT = ROOT / 'web' / 'icons_256' / 'winter' / 'hollywood_h.webp'
SIZE, K = 113, 4
SIGNS = [(211, 753), (899.5, 630.5), (556.5, 818)]                                # the same point of the three signs (the first: the middle of its hex)
SIGN = [(131, 50), (193, 44), (201, 147), (296, 139), (289, 38), (352, 35), (372, 297), (308, 302), (300, 196), (206, 202), (214, 312), (149, 318)]
POSTS = [(182, 314, 185, 355), (338, 298, 341, 353)]
SNOW_BLUE, GLOW = 217, (249, 190, 50)


def shape(points):
    m = Image.new('L', (SIZE * K * 4,) * 2)
    ImageDraw.Draw(m).polygon([(x * 4, y * 4) for x, y in points], fill=255)
    return np.asarray(m.resize((SIZE * K,) * 2, Image.BOX)).astype(np.float32) / 255


def main():
    pic = np.asarray(Image.open(SRC).convert('RGB')).astype(np.float32)
    sign = np.median([cv2.resize(cv2.getRectSubPix(pic, (SIZE, SIZE), c), None, fx=K, fy=K, interpolation=cv2.INTER_CUBIC) for c in SIGNS], 0)
    body = shape(SIGN)
    far = cv2.distanceTransform((body < 0.5).astype(np.uint8), cv2.DIST_L2, 5) / K
    free = np.ones(far.shape, bool)                                               # (without the posts)
    free[312:, 170:200] = free[295:, 325:352] = False
    steps = np.arange(0, 16, 0.5)
    glow = [(SNOW_BLUE - np.median(sign[(far > x) & (far <= x + 0.5) & free][:, 2])) / (SNOW_BLUE - GLOW[2]) for x in steps]
    glow = np.minimum.accumulate(cv2.GaussianBlur(np.clip(glow, 0, 1)[None], (0, 0), 1).ravel())
    glow -= glow[-1]
    al = cv2.GaussianBlur(np.interp(far, steps + 0.25, glow, right=0).astype(np.float32), (0, 0), 3) * (far > 0)
    al = np.where(body > 0.5, glow[0], al)[..., None]
    out = np.array(GLOW, float) * al
    posts = np.max([shape([(a - 3.2, b), (a + 3.2, b), (c + 3.2, d), (c - 3.2, d)]) for a, b, c, d in POSTS], 0)
    for colour, m in ((np.array((72, 70, 62)), posts[..., None]), (np.maximum(sign, 0), body[..., None])):
        out, al = out * (1 - m) + colour * m, al * (1 - m) + m
    im = np.dstack([out / np.maximum(al, 1e-4), al * 255]).clip(0, 255).astype(np.uint8)
    Image.fromarray(im).save(OUT, quality=95, method=6)


if __name__ == '__main__':
    main()
