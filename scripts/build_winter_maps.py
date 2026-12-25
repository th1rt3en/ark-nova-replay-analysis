"""The Winter theme's zoo map pictures: web/maps/winter/map-<id>.jpg (winter.js `mapImageUrl` uses them while S.winterTheme is on; changelog 188).

BGA has a real winter picture only for some maps (bga_ui_screenshots/winter/img/maps/winter/: the others are the regular pictures):
0, A, 1a, 2a, 3a, 4 (also map 4a, which has the same board and uses the same picture), 5a, 6 (also 6a), 7a, 8a, T1. Same size and framing as web/maps/, the
placement bonuses and build II zones are drawn on top by board.js as on the regular ones.
On 8a BGA's winter picture has the three Hollywood H signs printed; the viewer draws them itself (scripts/blank_hollywood_h.py does the same for the regular
picture, the lit winter sign is scripts/build_winter_hollywood_h.py), so each H hex is replaced by a plain snowy hex of the same picture (a plain hex away from the H signs, moved onto the H hex: the hex lattice is the same).

Our own winter maps (`OWN`: 1, 2, 3, 5, 7, 8, 9-14, T2, BDW1-BDW4; owner 2026-12-24, mock "Winter maps mock") are put together from BGA's winter art, the hex lattice of every picture is the
same. scripts/winter_maps_layout.json says which piece goes where (`{"ground": {"x,y": [donor map, x, y, 1 = the hex only]}, "pieces": [[[donor map, its hexes, turned by (degrees), the hexes here], ...], ...]}`):
- ground: every plain hex is a plain hex of a donor, never turned, most of them from the same place of the board, where the edges fit the neighbours (snow against rock, water, the
  rim). No drawing is on a map twice, also not turned: the donors have 216 different ones, but the same drawing is on several of them, so compare the pictures, not the places.
- pieces: every rock / water group is a donor group of the same shape (or turned by 180 degrees; '2a~' = donor 2a mirrored, lakes only). A shape no donor has is made of 2-hex
  groups that overlap by one hex; in the middle of the shared hex one passes into the next along the line where they differ least (`seam`). Where three water hexes
  meet, 2-hex groups leave a hole: there take a donor lake that has such a triangle. A fifth entry [x, y] = the piece gives only the outer half of this hex (a fuller
  end for the lake that is listed before it and has both hexes).
- the symbols printed on the regular pictures (tower on map 1, gate on 2, restaurant on 5) are drawn from web/icons_hd (`SYMBOLS`).
- map 9: the continents tinted, frosty (strong at the edge, pale inside); map 13: a dark grey frame round the four areas; BDW2: the crane drawn (`crane`).
Needs Pillow, numpy, opencv-python:  python scripts/build_winter_maps.py [ids of `OWN`: only these]
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'bga_ui_screenshots' / 'winter' / 'img' / 'maps' / 'winter'
OUT = ROOT / 'web' / 'maps' / 'winter'
MAPS = ['0', 'A', '1a', '2a', '3a', '4', '5a', '6', '7a', '8a', 'T1']                  # BGA's own winter pictures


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


# ---- our own maps -----------------------------------------------------------------------------------------------------
W, H = 1122, 976
OWN = json.loads((ROOT / 'scripts' / 'winter_maps_layout.json').read_text(encoding='utf-8'))
BDW = {m['id']: m['geometry'] for m in json.loads((ROOT / 'src' / 'ark_nova' / 'data' / 'bdw_maps.json').read_text(encoding='utf-8'))}
SHIFT = {'2a': (1.1, -0.1), '3a': (1.1, 0), '0': (1.56, -0.4), '5a': (0.33, 0.25)}   # (px, measured against T1 by phase correlation of the fine detail)
NB = [(1, 1), (0, 2), (-1, 1), (-1, -1), (0, -2), (1, -1)]
HALF, REACH = 30, 78                                                              # a seam runs at most so far from the middle of the hex; half its length
CONTINENTS = {'Europe': ((150, 206, 232), (70, 140, 186)), 'Americas': ((250, 190, 128), (204, 112, 30)), 'Africa': ((250, 226, 96), (196, 158, 10)),
              'Australia': ((240, 140, 140), (190, 52, 60)), 'Asia': ((176, 216, 160), (84, 142, 72))}          # map 9: the tint, its darker edge
SYMBOLS = {'1': ('observation-tower', (194.2, 433.8), 47), '2': ('outdoor-gate', (619.6, 582.2), 107), '5': ('park-restaurant', (507, 388.3), 103.6)}   # (left, top, width)
CENTRE_13 = {(4, 5), (4, 7)}                                                      # (the two hexes in the middle of map 13 belong to no area, engine/board.py `CENTRE_CELLS`)


def geometry(m):
    if m in BDW:
        return BDW[m]
    return json.loads((ROOT / 'data_manual' / 'maps_geometry' / f'{m}.json').read_text())


def terrain(m):
    return {(h['x'], h['y']): h['terrain'] for h in geometry(m)['hexes']}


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


_PICS = {}


def donor(m):
    """A donor picture, moved so that its hex lattice lies on T1's."""
    if m not in _PICS:
        if m.endswith('~'):
            _PICS[m] = cv2.warpAffine(donor(m[:-1]), np.float32([[-1, 0, 1112], [0, 1, 0]]), (W, H), borderMode=cv2.BORDER_REFLECT)
        else:
            p = np.asarray(Image.open(OUT / 'map-8a.jpg' if m == '8a' else SRC / f'map-{m}.jpg').convert('RGB')).astype(np.float32)
            dx, dy = SHIFT.get(m, (0, 0))
            if dx or dy:
                p = cv2.warpAffine(p, np.float32([[1, 0, -dx], [0, 1, -dy]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            _PICS[m] = p
    return _PICS[m]


def place(m, there, turned, here):
    """Donor m moved (and turned by 60, 120, 180 ... degrees) so that its hexes `there` lie on the hexes `here`."""
    if turned:
        a, b = np.mean([centre(*p) for p in there], 0), np.mean([centre(*p) for p in here], 0)
        M = cv2.getRotationMatrix2D((float(a[0]), float(a[1])), turned, 1.0) if turned != 180 else np.array([[-1, 0, 2 * a[0]], [0, -1, 2 * a[1]]])
        M[:, 2] += b - a
    else:
        a, b = centre(*min(there)), centre(*min(here))
        M = [[1, 0, b[0] - a[0]], [0, 1, b[1] - a[1]]]
    return cv2.warpAffine(donor(m), np.float32(M), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def nearest(cells):
    """For every pixel the index of the nearest of the hexes, and how far its middle is."""
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.stack([np.hypot(X - centre(*c)[0], Y - centre(*c)[1]) for c in cells])
    return d.argmin(0), d.min(0)


def ground(m, t):
    own, near = nearest(list(t))
    num, den = np.zeros((H, W, 3), np.float32), np.zeros((H, W, 1), np.float32)
    for i, k in enumerate(t):
        g = OWN[m]['ground'].get(f'{k[0]},{k[1]}')
        if g is None:
            continue
        w = cv2.GaussianBlur((own == i).astype(np.float32), (0, 0), 0.8)[..., None]          # (a hex at the rim brings its part of the rim along)
        if len(g) > 3:
            w = w * hexes_mask([k], 0.5, 0.7)
        num += place(g[0], [(g[1], g[2])], False, [k]) * w
        den += w
    w = np.clip(den, 0, 1) * np.clip((104 - near) / 16, 0, 1)[..., None]
    return donor('T1') * (1 - w) + num / np.maximum(den, 1e-3) * w


def seam(p, q, cell, ax):
    """The best line from picture p to picture q across the direction `ax` in the middle of `cell`: its offset along `ax` for every step across."""
    cx, cy = centre(*cell)
    U, V = np.meshgrid(np.arange(-HALF, HALF + 1), np.arange(-REACH, REACH + 1))
    X, Y = (cx + U * ax[0] - V * ax[1]).astype(np.float32), (cy + U * ax[1] + V * ax[0]).astype(np.float32)
    a, b = (cv2.GaussianBlur(cv2.remap(x, X, Y, cv2.INTER_LINEAR), (0, 0), 1) for x in (p, q))
    cost = ((a - b) ** 2).sum(2) + 1e5 * (np.abs(U) > np.maximum(4, (74 - np.abs(V)) * 0.8))
    n = cost.shape[1]
    for i in range(1, len(cost)):
        prev = cost[i - 1]
        cost[i] += np.minimum(prev, np.minimum(np.r_[1e12, prev[:-1]], np.r_[prev[1:], 1e12]))
    j = int(cost[-1].argmin())
    path = [j]
    for i in range(len(cost) - 2, -1, -1):
        lo = max(0, j - 1)
        j = lo + int(cost[i][lo:min(n, j + 2)].argmin())
        path.append(j)
    return np.array(path[::-1]) - HALF


def past(cell, ax, path):
    """A mask: 1 behind the seam (seen along `ax`), 0 before it."""
    cx, cy = centre(*cell)
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = (X - cx) * ax[0] + (Y - cy) * ax[1], -(X - cx) * ax[1] + (Y - cy) * ax[0]
    s = np.interp(v.ravel(), np.arange(-REACH, REACH + 1), cv2.GaussianBlur(path.astype(np.float32)[None], (0, 0), 1).ravel()).reshape(H, W)
    return np.clip((u - s) / 3 + 0.5, 0, 1).astype(np.float32)[..., None]


def group(parts):
    """The picture of a rock / water group: one donor group, or several joined in the hexes they share."""
    halves, parts = [p for p in parts if len(p) > 4], [p for p in parts if len(p) == 4]
    pics = [place(*p) for p in parts]
    for *p, cell in halves:
        i = next(i for i, x in enumerate(parts) if set(p[3]) <= set(x[3]))
        ax = np.array(centre(*cell)) - centre(*next(c for c in p[3] if c != cell))
        ax /= np.linalg.norm(ax)
        end = place(*p)
        w = past(cell, ax, seam(pics[i], end, cell, ax)) * hexes_mask([cell], 9, 3)
        pics[i] = pics[i] * (1 - w) + end * w
    if len(pics) == 1:
        return pics[0]
    cells = sorted({c for p in parts for c in p[3]})
    own, _ = nearest(cells)
    num, den = np.zeros((H, W, 3), np.float32), np.zeros((H, W, 1), np.float32)
    for k, c in enumerate(cells):
        ii = [i for i, p in enumerate(parts) if c in p[3]]
        im = pics[ii[0]]
        if len(ii) == 2:                                                          # from the hex before to the hex behind; the seam halves the angle between them
            mid = np.array(centre(*c))
            a, b = (np.sum([np.array(centre(*x)) - mid for x in parts[i][3] if (x[0] - c[0], x[1] - c[1]) in NB], 0) for i in ii)
            ax = b / np.linalg.norm(b) - a / np.linalg.norm(a)
            ax /= np.linalg.norm(ax)
            w = past(c, ax, seam(pics[ii[0]], pics[ii[1]], c, ax))
            im = im * (1 - w) + pics[ii[1]] * w
        w = cv2.GaussianBlur((own == k).astype(np.float32), (0, 0), 1)[..., None]
        num += im * w
        den += w
    return num / den


def rough(sigma):
    n = cv2.GaussianBlur(np.random.default_rng(4).standard_normal((H, W)).astype(np.float32), (0, 0), sigma)
    return n / n.std()


def inside(cells):
    a = (hexes_mask(cells, 0.8, 0)[..., 0] > 0.5).astype(np.uint8)
    return cv2.distanceTransform(a, cv2.DIST_L2, 5), cv2.GaussianBlur(a.astype(np.float32), (0, 0), 0.8)[..., None]          # how far from the edge, a soft mask


def continents(out):
    n = rough(6)
    areas = [s for s in geometry('9')['special_hexes'] if s['kind'] == 'continent_area']
    for name, (tint, edge) in CONTINENTS.items():
        dist, soft = inside([(s['x'], s['y']) for s in areas if name in str(s)])
        k = (0.17 + 0.42 * np.exp(-np.clip(dist + n * 4, 0, None) / 26))[..., None] * soft
        out = out * (1 - k) + (out.mean(2, keepdims=True) * 0.35 + out * 0.65) / 235 * np.array(tint, np.float32) * k
        s = (np.clip(1 - (dist + n * 1.6) / 20, 0, 1) ** 1.2 * 0.72)[..., None] * soft
        out = out * (1 - s) + (out / 255) ** 0.5 * np.array(edge, np.float32) * s
    return out


def frames(out, t):
    n = rough(5)
    left = {k for k, v in t.items() if v == 'plain'} - CENTRE_13
    while left:
        area, todo = set(), [min(left)]
        while todo:
            c = todo.pop()
            if c in left:
                left.remove(c)
                area.add(c)
                todo += [(c[0] + dx, c[1] + dy) for dx, dy in NB]
        dist, soft = inside(sorted(area))
        s = (np.clip(1 - (dist + n * 2.6) / 26, 0, 1) ** 1.15 * 0.9)[..., None] * soft
        out = out * (1 - s) + (out / 255) ** 0.55 * np.array((52, 58, 64), np.float32) * s          # (the drawing of the snow stays visible)
    return out


def crane():
    """The crane that is printed on a rock hex of BDW2, redrawn after the regular picture (coordinates: its part (490, 750)-(630, 976) times 7)."""
    k = 8
    big = Image.new('RGBA', (140 * k, 226 * k), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)

    def at(pts):
        return [(x / 7 * k, y / 7 * k) for x, y in pts]

    def line(pts, width, colour, closed=False):
        w = max(1, round(width / 7 * k))
        pts = at(pts + ([pts[0]] if closed else []))
        draw.line(pts, fill=colour, width=w, joint='curve')
        for x, y in pts:
            draw.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=colour)

    jib = [(190, 258), (830, 258), (865, 325), (150, 325)]
    mast = [(572, 180), (704, 180), (735, 822), (545, 822)]
    hook = [(213 + 33 * math.cos(a), 608 + 33 * math.sin(a)) for a in np.linspace(0, 1.5 * math.pi, 40)]
    white, black = (255, 255, 255, 255), (0, 0, 0, 255)
    for colour, more in ((white, 58), (black, 0)):                                     # the white outline, then the crane
        draw.polygon(at(jib), fill=white)
        line(jib, 27 + more, colour, True)
        line([(210, 330), (210, 575)], 24 + more, colour)
        line(hook, 22 + more, colour)
        if not more:
            line([(150, 325), (190, 258), (232, 325), (272, 258), (314, 325), (354, 258), (396, 325), (436, 258), (478, 325), (518, 258), (560, 325)], 17, colour)
            line([(715, 325), (747, 258), (787, 325), (828, 258), (865, 325)], 17, colour)
        draw.polygon(at(mast), fill=white)
        line(mast, 27 + more, colour, True)
        if not more:
            line([(704, 185), (568, 258), (706, 335), (572, 425), (712, 515), (560, 615), (720, 715), (550, 818)], 21, colour)
    im = Image.new('RGBA', (1122, 976), (0, 0, 0, 0))
    im.paste(big.resize((140, 226), Image.LANCZOS), (490, 750))
    return im


def symbol(m):
    """The symbol of maps 1, 2, 5 at its place: the black drawing of web/icons_hd on white with a white outline, the windows lit."""
    name, (x, y), w = SYMBOLS[m]
    k, pad = 6, 8
    im = Image.open(ROOT / 'web' / 'icons_hd' / f'{name}.webp').convert('RGBA')
    im = im.crop(im.getbbox())
    a = np.asarray(im.resize((round(w * k), round(w * im.height / im.width * k)), Image.LANCZOS))[..., 3].astype(np.float32) / 255
    a = np.pad(a, pad * k)
    solid = (a > 0.5).astype(np.uint8)
    n, lab, st, mid = cv2.connectedComponentsWithStats(1 - solid, connectivity=4)
    holes = [i for i in range(1, n) if i != lab[0, 0] and st[i][4] > k * k * 2]
    white = cv2.dilate(solid, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(3.6 * k) + 1,) * 2))
    lit = []
    if m != '2':                                                                  # (the gate stays open)
        for i in holes:
            white[lab == i] = 1
        door = max(holes, key=lambda i: st[i][1] + st[i][3])
        lit = [min(holes, key=lambda i: mid[i][1])] if m == '1' else [i for i in holes if i != door]
    rgb = np.ones((*a.shape, 3), np.float32) * np.array((236, 240, 246))
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    far, light = np.zeros_like(a), np.zeros_like(a)
    for i in lit:
        far = np.where(lab == i, np.clip(np.hypot((xx - mid[i][0]) / st[i][2], (yy - mid[i][1]) / st[i][3]) * 2, 0, 1), far)
        light[lab == i] = 1
    if lit:
        light = cv2.GaussianBlur(light, (0, 0), k * 0.25)[..., None]
        rgb = rgb * (1 - light) + np.stack([255 - far * 10, 222 - far * 46, 104 - far * 66], -1) * light
    rgb = rgb * (1 - a[..., None]) + np.array((24, 24, 26)) * a[..., None]
    al = np.maximum(cv2.GaussianBlur(white.astype(np.float32), (0, 0), k * 0.35), a)[..., None]
    big = cv2.GaussianBlur(np.dstack([rgb * al, al]).astype(np.float32), (0, 0), k * 0.42)
    out = cv2.warpAffine(big, np.float32([[1 / k, 0, x - pad], [0, 1 / k, y - pad]]), (W, H), flags=cv2.INTER_LINEAR)
    return out[..., :3], out[..., 3:]


def build(m):
    t = terrain(m)
    out, board = ground(m, t), hexes_mask(t, 0.5, 0.7)
    groups = [[(p[0], [tuple(c) for c in p[1]], p[2], [tuple(c) for c in p[3]], *(tuple(c) for c in p[4:])) for p in g] for g in OWN[m]['pieces']]
    cells = [sorted({c for p in g for c in p[3]}) for g in groups]
    for g, mine in zip(groups, cells):
        w = hexes_mask(mine, 10, 5) * board
        near = [c for o in cells if o is not mine for c in o if t[c] == t[mine[0]] and any((c[0] + dx, c[1] + dy) in mine for dx, dy in NB)]
        if near:                                                                  # (does not reach into the next group of the same chain, BDW3)
            w = w * (1 - hexes_mask(near, -1, 0.7))
        out = out * (1 - w) + group(g) * w
    if m == '9':
        out = continents(out)
    if m == '13':
        out = frames(out, t)
    if m in SYMBOLS:
        drawn, al = symbol(m)
        out = out * (1 - al) + drawn
    im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    if m == 'BDW2':
        im.paste(crane(), (0, 0), crane())
    im.save(OUT / f'map-{m}.jpg', quality=92)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not sys.argv[1:]:
        for m in MAPS:
            (OUT / f'map-{m}.jpg').write_bytes((SRC / f'map-{m}.jpg').read_bytes())
        blank_h(OUT / 'map-8a.jpg', ROOT / 'data_manual' / 'maps_geometry' / '8a.json')
    for m in sys.argv[1:] or OWN:
        build(m)
    print(f'{len(sys.argv[1:]) or len(MAPS) + len(OWN)} winter maps written to {OUT}')


if __name__ == '__main__':
    main()
