"""Colour maps and silhouettes of the 3D pelican of the pond lab (web/pond_lab.html), from the approved painted views.

    python scripts/park_render/pond_birds/build_pelican3d.py

Reads pel_12.png (standing, right profile), pel_10.png (front), pel_14.png (back) next to this script and writes
web/assets/pond_lab/: pel_side.webp (used by the bill), pel_plumage.webp (the profile without the bill, for the rest), pel_front.webp, pel_back.webp (the paintings with everything outside the bird, the
eye of the profile and the bill of the front view filled from the surrounding plumage, so a projection that misses
the painted outline still gets a plumage colour) and pelican_shape.json (the body's outline per column of the profile
and its half width per row of the front / back view, in painting pixels; web/js/pond-pelican.js carves the body from
them). Pillow + numpy only.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.normpath(os.path.join(HERE, '..', '..', '..', 'web'))
OUT = os.path.join(WEB, 'assets', 'pond_lab')

BODY_TOP = 200     # rows above belong to the neck / head (the neck tube covers the cut)
LEG_ROW_MAX = 46   # a row with fewer body pixels than this below the belly is a leg row


def load(name):
    im = np.asarray(Image.open(os.path.join(HERE, name)).convert('RGBA')).astype(np.float32)
    return im[..., :3], im[..., 3] > 128


def dilate_fill(rgb, keep):
    """Fill the pixels outside `keep` smoothly from the kept ones (push-pull over an image pyramid, no streaks)."""
    w = keep.astype(np.float32)
    return _pushpull(rgb * w[..., None], w)


def _pushpull(rw, w):
    h, wd = w.shape
    if h <= 2 or wd <= 2:
        tot = w.sum()
        c = rw.reshape(-1, 3).sum(0) / max(tot, 1e-6)
        return np.where(w[..., None] > 0, rw / np.maximum(w, 1e-6)[..., None], c)
    H2, W2 = (h + 1) // 2 * 2, (wd + 1) // 2 * 2
    rwp = np.zeros((H2, W2, 3), np.float32); rwp[:h, :wd] = rw
    wp = np.zeros((H2, W2), np.float32); wp[:h, :wd] = w
    drw = rwp.reshape(H2 // 2, 2, W2 // 2, 2, 3).sum((1, 3))
    dw = wp.reshape(H2 // 2, 2, W2 // 2, 2).sum((1, 3))
    cw = np.minimum(dw, 1.0)
    coarse = _pushpull(drw / np.maximum(dw, 1e-6)[..., None] * cw[..., None], cw)
    up = np.stack([np.asarray(Image.fromarray(coarse[..., k]).resize((W2, H2), Image.BILINEAR)) for k in range(3)], -1)[:h, :wd]
    col = rw / np.maximum(w, 1e-6)[..., None]
    return col * w[..., None] + up * (1 - w[..., None])


def _grow(mask, n):
    for _ in range(n):
        m = mask.copy()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            m |= np.roll(np.roll(mask, dy, 0), dx, 1)
        mask = m
    return mask


def erode(mask, n):
    for _ in range(n):
        m = mask.copy()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            m &= np.roll(np.roll(mask, dy, 0), dx, 1)
        mask = m
    return mask


def save(rgb, name):
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), 'RGB').save(os.path.join(OUT, name), quality=92, method=6)


def main():
    os.makedirs(OUT, exist_ok=True)
    side, sa = load('pel_12.png')
    front, fa = load('pel_10.png')
    back, ba = load('pel_14.png')

    # profile: keep a clean interior (the outline is antialiased against the backdrop) and take the painted bead eye
    # out (the model has its own 3D eye); the legs get a plain grey material, so their pixels do not matter
    keep = erode(sa, 2)
    yy, xx = np.mgrid[0:side.shape[0], 0:side.shape[1]]
    keep &= ((xx - 340) ** 2 + (yy - 103) ** 2) >= 14 ** 2
    save(dilate_fill(side, keep), 'pel_side.webp')                 # for the bill
    pink = (side[..., 0] - side[..., 1] > 30) & (yy < 215)
    save(dilate_fill(side, keep & ~_grow(pink, 3)), 'pel_plumage.webp')   # head, neck, body: no bill

    # front and back: the bill (salmon pink) and its dark edge cover the chest; the face is never textured from the front
    for rgb, a, name in ((front, fa, 'pel_front.webp'), (back, ba, 'pel_back.webp')):
        pink = (rgb[..., 0] - rgb[..., 1] > 26) | (rgb.mean(-1) < 120)
        k = erode(a, 2) & ~pink
        if name == 'pel_front.webp':
            k[:150] = False                 # the face (eyes, bill) is never textured from the front
            k[150:268, 200:266] = False     # the bill hangs over the middle of the chest
        save(dilate_fill(rgb, k), name)

    # silhouettes (original alpha)
    H, W = sa.shape
    body = sa.copy()
    body[:BODY_TOP] = False
    rows = body.sum(1)
    belly = int(np.argmax(rows))
    for v in range(belly, H):
        if rows[v] < LEG_ROW_MAX:
            body[v:] = False
            break
    top, bot = [], []
    for u in range(W):
        col = np.nonzero(body[:, u])[0]
        if len(col) < 3:
            top.append(-1)
            bot.append(-1)
        else:
            top.append(int(col[0]))
            bot.append(int(col[-1]))

    def half_width(a, centre):
        out = []
        for v in range(a.shape[0]):
            c = np.nonzero(a[v])[0]
            out.append(0 if len(c) == 0 else int(max(centre - c[0], c[-1] - centre)))
        return out

    fc = 232
    bc = 243
    shape = {
        'scale_note': 'painting pixels; model x = u - 245, y = 440 - v (ground = sole of the feet), z = sideways',
        'side_w': W, 'side_h': H, 'front_w': fa.shape[1], 'front_h': fa.shape[0], 'back_w': ba.shape[1], 'back_h': ba.shape[0],
        'front_centre': fc, 'back_centre': bc, 'body_top': BODY_TOP,
        'top': top, 'bot': bot,
        'hw_front': half_width(fa, fc), 'hw_back': half_width(ba, bc),
    }
    with open(os.path.join(OUT, 'pelican_shape.json'), 'w', newline='\n') as f:
        json.dump(shape, f, separators=(',', ':'))
    us = [u for u in range(W) if top[u] >= 0]
    print('body columns', us[0], '-', us[-1], 'belly row', belly, 'bottom', max(bot))


if __name__ == '__main__':
    sys.exit(main())
