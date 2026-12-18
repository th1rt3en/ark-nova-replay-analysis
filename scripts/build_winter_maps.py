"""The Winter theme's zoo map pictures: web/maps/winter/map-<id>.jpg (winter.js `mapImageUrl` uses them while S.winterTheme is on; changelog 188).

BGA has a real winter picture only for some maps (bga_ui_screenshots/winter/img/maps/winter/: the others are the regular pictures); the owner wanted these (2026-12-18):
1a, 2a, 3a, 4 (also map 4a, which has the same board and uses the same picture), 5a, 6 (also 6a), 7a, 8a, T1. Same size and framing as web/maps/, the
placement bonuses and build II zones are drawn on top by board.js as on the regular ones.
On 8a BGA's winter picture has the three Hollywood H signs printed; the viewer draws them itself (scripts/blank_hollywood_h.py does the same for the regular
picture), so each H hex is replaced by a plain snowy hex of the same picture (a plain hex away from the H signs, moved onto the H hex: the hex lattice is the same).
Maps 11, 12, 14 (BGA has no winter picture for them, owner 2026-12-18, mock "Our own winter maps 11, 12, 14") are assembled from BGA's winter art
hex by hex (`assemble`; the hex lattice of every picture is the same): every plain hex is a clean snowy plain hex of a donor map (one whose six
neighbours are plain too and that has no grey frame), turned by a random multiple of 60 degrees; every rock / water group is a donor group of the same
shape (or turned by 180 degrees; on 12 the 3-hex rock chain is a pair and a single); the rim of the board is BGA's winter T1. Seeded, so a run gives
the same pictures.
Needs Pillow, numpy, opencv-python:  python scripts/build_winter_maps.py
"""
import json
import math
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'bga_ui_screenshots' / 'winter' / 'img' / 'maps' / 'winter'
OUT = ROOT / 'web' / 'maps' / 'winter'
MAPS = ['1a', '2a', '3a', '4', '5a', '6', '7a', '8a', 'T1']                  # BGA's own winter pictures


def centre(x, y):
    return 96 + 115 * x, 88 + 66.5 * y


def hexmask(cx, cy, r):
    m = Image.new('L', (1122, 976), 0)
    ImageDraw.Draw(m).polygon([(cx + r * math.cos(k * math.pi / 3), cy + r * math.sin(k * math.pi / 3)) for k in range(6)], fill=255)
    return np.asarray(m)


def blank_h(path, geometry):
    g = json.loads(geometry.read_text())
    hs = [(s['x'], s['y']) for s in g['special_hexes'] if s['kind'] == 'hollywood_h']
    terrain = {(h['x'], h['y']): h['terrain'] for h in g['hexes']}
    im = np.asarray(Image.open(path).convert('RGB')).copy()
    src = im.copy()
    donors = [k for k, t in sorted(terrain.items()) if t == 'plain' and k not in hs and 1 <= k[0] <= 7 and 2 <= k[1] <= 12
              and all(abs(k[0] - h[0]) + abs(k[1] - h[1]) > 2 for h in hs)]
    picks = [donors[len(donors) * (i + 1) // (len(hs) + 1)] for i in range(len(hs))]
    for (x, y), d in zip(hs, picks):
        (sx, sy), (tx, ty) = centre(*d), centre(x, y)
        moved = cv2.warpAffine(src, np.float32([[1, 0, tx - sx], [0, 1, ty - sy]]), (1122, 976), borderMode=cv2.BORDER_REFLECT)
        m = cv2.GaussianBlur(hexmask(tx, ty, 74), (0, 0), 1.2).astype(float)[..., None] / 255
        im = (im * (1 - m) + moved * m).astype(np.uint8)
    Image.fromarray(im).save(path, quality=92)


# ---- the assembled maps -----------------------------------------------------------------------------------------------
ASSEMBLED = ['11', '12', '14']
DONORS = ['2a', '3a', '4', '6', '8a', 'T1', '1a', '5a', '7a', '0', 'A']
PLAIN_DONORS = ['2a', '3a', '4', '6', '8a', 'T1']                     # (their plain hexes line up with T1 to the pixel)
SHIFT = {'2a': (1.1, -0.1), '3a': (1.1, 0), '0': (1.56, -0.4), '5a': (0.33, 0.25)}   # (px, measured against T1 by phase correlation of the fine detail)
NB = [(1, 1), (0, 2), (-1, 1), (-1, -1), (0, -2), (1, -1)]


def geometry(m):
    return json.loads((ROOT / 'data_manual' / 'maps_geometry' / f'{m}.json').read_text())


def terrain(m):
    return {(h['x'], h['y']): h['terrain'] for h in geometry(m)['hexes']}


def clusters(t):
    seen, out = set(), []
    for k, v in t.items():
        if v == 'plain' or k in seen:
            continue
        stack, c = [k], []
        seen.add(k)
        while stack:
            p = stack.pop()
            c.append(p)
            for dx, dy in NB:
                q = (p[0] + dx, p[1] + dy)
                if t.get(q) == v and q not in seen:
                    seen.add(q)
                    stack.append(q)
        out.append((v, sorted(c)))
    return out


def shape(c):
    mx = min(x for x, y in c)
    my = min(y for x, y in c if x == mx)
    return tuple(sorted((x - mx, y - my) for x, y in c))


def hexes_mask(cells, grow, feather):
    m = Image.new('L', (1122, 976), 0)
    d = ImageDraw.Draw(m)
    r = 76.67 + grow
    for x, y in cells:
        cx, cy = centre(x, y)
        d.polygon([(cx + r * math.cos(k * math.pi / 3), cy + r * math.sin(k * math.pi / 3)) for k in range(6)], fill=255)
    a = np.asarray(m).astype(np.float32) / 255
    if feather:
        a = cv2.GaussianBlur(a, (0, 0), feather)
    return a[..., None]


class Donors:
    def __init__(self):
        self.pics, self.t, self.sp = {}, {}, {}
        for m in DONORS:
            p = np.asarray(Image.open(OUT / 'map-8a.jpg' if m == '8a' else SRC / f'map-{m}.jpg').convert('RGB')).astype(np.float32)
            dx, dy = SHIFT.get(m, (0, 0))
            if dx or dy:
                p = cv2.warpAffine(p, np.float32([[1, 0, -dx], [0, 1, -dy]]), (1122, 976), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            self.pics[m] = p
            self.t[m] = terrain(m)
            self.sp[m] = {(s['x'], s['y']) for s in geometry(m).get('special_hexes', [])}
        self.lum = {m: cv2.cvtColor(p.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32) for m, p in self.pics.items()}
        self.groups = {}
        for m in DONORS:
            for v, c in clusters(self.t[m]):
                if any(k in self.sp[m] for k in c):
                    continue
                self.groups.setdefault((v, shape(c)), []).append((m, c, False))
                self.groups.setdefault((v, shape([(-x, -y) for x, y in c])), []).append((m, c, True))
        self.pool = [(m, k) for m in PLAIN_DONORS for k in self.t[m] if self.clean_plain(m, k)]

    def ring(self, m, k):                     # how much darker the hex is along its edge than inside (some hexes have a grey frame)
        band = (hexes_mask([k], -4, 0)[..., 0] > 0.5) & ~(hexes_mask([k], -14, 0)[..., 0] > 0.5)
        inner = hexes_mask([k], -20, 0)[..., 0] > 0.5
        return self.lum[m][inner].mean() - self.lum[m][band].mean()

    def clean_plain(self, m, k):
        t = self.t[m]
        if t.get(k) != 'plain' or k in self.sp[m]:
            return False
        if not all(t.get((k[0] + dx, k[1] + dy), 'plain') == 'plain' for dx, dy in NB):
            return False
        return self.ring(m, k) < 7


def split_chain(d, v, c):
    """A group with no donor of its shape: a connected pair that has one, and the rest."""
    for i in range(len(c)):
        pair = [p for j, p in enumerate(c) if j != i]
        if len(pair) == 2 and (pair[1][0] - pair[0][0], pair[1][1] - pair[0][1]) in NB + [(-a, -b) for a, b in NB] and d.groups.get((v, shape(pair))):
            return [pair, [c[i]]]
    raise SystemExit(f'no donor for a {v} group of {len(c)} hexes')


def assemble(d, target, seed=1):
    rnd = random.Random(seed)
    t = terrain(target)
    out = d.pics['T1'].copy()                                                      # the rim and frame of the board
    for k in t:                                                                    # every hex as a plain one first
        m, kk = rnd.choice(d.pool)
        (sx, sy), (tx, ty) = centre(*kk), centre(*k)
        M = cv2.getRotationMatrix2D((sx, sy), 60 * rnd.randrange(6), 1.0)
        M[0, 2] += tx - sx
        M[1, 2] += ty - sy
        src = cv2.warpAffine(d.pics[m], M, (1122, 976), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        w = hexes_mask([k], -2.5, 0.7)
        out = out * (1 - w) + src * w
    for v, c in clusters(t):                                                       # rock / water groups of the same shape on top
        opts = d.groups.get((v, shape(c)))
        pieces = [(c, opts)] if opts else [(p, d.groups.get((v, shape(p)))) for p in split_chain(d, v, c)]
        for cells, opts in pieces:
            good = [o for o in opts if o[0] in PLAIN_DONORS]
            m, dc, rot = rnd.choice(good or opts)
            if rot:                                                                 # turned by 180 degrees about the group's centre, then moved
                gx, gy = np.mean([centre(*p)[0] for p in dc]), np.mean([centre(*p)[1] for p in dc])
                tx, ty = np.mean([centre(*p)[0] for p in cells]), np.mean([centre(*p)[1] for p in cells])
                M = np.float32([[-1, 0, gx + tx], [0, -1, gy + ty]])
            else:
                (sx, sy), (tx, ty) = centre(*min(dc)), centre(*min(cells))
                M = np.float32([[1, 0, tx - sx], [0, 1, ty - sy]])
            moved = cv2.warpAffine(d.pics[m], M, (1122, 976), borderMode=cv2.BORDER_REFLECT)
            w = hexes_mask(cells, 10, 5)
            out = out * (1 - w) + moved * w
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(OUT / f'map-{target}.jpg', quality=92)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for m in MAPS:
        (OUT / f'map-{m}.jpg').write_bytes((SRC / f'map-{m}.jpg').read_bytes())
    blank_h(OUT / 'map-8a.jpg', ROOT / 'data_manual' / 'maps_geometry' / '8a.json')
    d = Donors()
    for m in ASSEMBLED:
        assemble(d, m)
    print(f'{len(MAPS) + len(ASSEMBLED)} winter maps written to {OUT}')


if __name__ == '__main__':
    main()
