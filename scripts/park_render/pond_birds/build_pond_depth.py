"""Depth of the pond and the creek for the pond birds: web/assets/mossbank-creek.webp -> web/assets/pond-depth.json.

    python scripts/park_render/pond_birds/build_pond_depth.py

Water = the blue of the painted creek and pond (the picture lies at park x -1500 to 466, y 269 to 1078), stones and lily
pads inside it filled in; per park unit of the part the park shows (x -80 to 470), the distance to the bank (8-neighbour
steps, at most 40), stored as bytes (base64) on a 1-unit grid (`d`). `o`: the obstacles in and at the water, 1 per unit
they cover: everything of the picture that is not open water and is not thinner than the muddy rim along the bank
(the stones and lily pads; an opening of the not-water by 2.5 units removes the rim). web/js/park-pond-birds.js (the park) and web/js/pond-lab.js
turn it into the height of the bottom under the birds (it slopes down from the bank). Pillow + numpy.
"""
import base64
import json
import os

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.normpath(os.path.join(HERE, '..', '..', '..', 'web'))
SRC = os.path.join(WEB, 'assets', 'mossbank-creek.webp')
OUT = os.path.join(WEB, 'assets', 'pond-depth.json')
PIC = (-1500, 269, 1966, 809)          # where the picture lies in the park (x, y, width, height)
X0, X1 = -80, 470                       # the part of it the birds use
CAP = 40


def _erode(m, n):
    for _ in range(n):
        e = m.copy()
        e[1:] &= m[:-1]; e[:-1] &= m[1:]; e[:, 1:] &= m[:, :-1]; e[:, :-1] &= m[:, 1:]
        m = e
    return m


def _dilate(m, n):
    for _ in range(n):
        e = m.copy()
        e[1:] |= m[:-1]; e[:-1] |= m[1:]; e[:, 1:] |= m[:, :-1]; e[:, :-1] |= m[:, 1:]
        m = e
    return m


def main():
    im = Image.open(SRC).convert('RGBA')
    ppu = im.width / PIC[2]
    w, h = X1 - X0, PIC[3]
    crop = im.crop((round((X0 - PIC[0]) * ppu), 0, round((X1 - PIC[0]) * ppu), im.height)).resize((w * 4, h * 4), Image.BILINEAR)
    p = np.asarray(crop).astype(int)
    blue = (p[..., 3] > 128) & (p[..., 2] > p[..., 0] + 25) & (p[..., 2] > p[..., 1] - 5)
    # stones and lily pads: the picture's not-water that survives an opening (the thin rim along the bank does not)
    rest = (p[..., 3] > 128) & ~blue
    blobs = _dilate(_erode(rest, 10), 10)
    obst = blobs.reshape(h, 4, w, 4).mean((1, 3)) > 0.3
    water = blue.reshape(h, 4, w, 4).mean((1, 3)) > 0.5
    # land reachable from the border; everything else (stones, lily pads) counts as water
    land = np.zeros_like(water)
    land[0, :] = ~water[0, :]; land[-1, :] = ~water[-1, :]; land[:, 0] = ~water[:, 0]; land[:, -1] = ~water[:, -1]
    while True:
        g = land.copy()
        g[1:] |= land[:-1]; g[:-1] |= land[1:]; g[:, 1:] |= land[:, :-1]; g[:, :-1] |= land[:, 1:]
        g &= ~water
        if (g == land).all():
            break
        land = g
    water = ~land
    dist = np.zeros((h, w), np.int32)
    cur = water.copy()
    for k in range(1, CAP + 1):
        dist[cur] = k
        e = cur.copy()
        e[1:] &= cur[:-1]; e[:-1] &= cur[1:]; e[:, 1:] &= cur[:, :-1]; e[:, :-1] &= cur[:, 1:]
        if k % 2 == 0:
            e[1:, 1:] &= cur[:-1, :-1]; e[:-1, :-1] &= cur[1:, 1:]; e[1:, :-1] &= cur[:-1, 1:]; e[:-1, 1:] &= cur[1:, :-1]
        cur = e
        if not cur.any():
            break
    data = {'x0': X0, 'y0': PIC[1], 'w': w, 'h': h, 'step': 1, 'cap': CAP,
            'note': 'distance from the bank in park units per cell, row by row, 0 = land',
            'd': base64.b64encode(dist.astype(np.uint8).tobytes()).decode(),
            'o': base64.b64encode(obst.astype(np.uint8).tobytes()).decode()}
    with open(OUT, 'w', newline='\n') as f:
        json.dump(data, f)
    print(w, 'x', h, 'cells, max distance', dist.max(), 'obstacle cells', int(obst.sum()), '->', OUT)


if __name__ == '__main__':
    main()
