import json, numpy as np, sys
from PIL import Image, ImageDraw
from scipy import ndimage
sys.path.insert(0, 'pr/scripts/park_render')
from r3d import fbm, vnoise
from props import worley
S2 = 2.0                                   # px per park unit
X0, Y0, X1, Y1 = 540, 370, 1460, 880
W, H = int((X1 - X0) * S2), int((Y1 - Y0) * S2)
X, Y = np.meshgrid(X0 + (np.arange(W) + .5) / S2, Y0 + (np.arange(H) + .5) / S2)
# inside the palisade (its log feet), a little in
pts = json.load(open('fence/out/layout.json'))
m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).polygon([((x - X0) * S2, (y - Y0) * S2) for x, y in pts], fill=255)
inside = np.asarray(m) > 0
din = ndimage.distance_transform_edt(inside) / S2          # park units to the fence line
INS = np.clip((din - 2) / 3, 0, 1)
# textures: the park's lawn, the painted sand of its paths
mead = Image.open('t/web/assets/park-clover-meadow.webp')
k = 5625 / 4500
grass = np.asarray(mead.crop((int((X0 + 1300) * k), int((Y0 - 100) * k), int((X1 + 1300) * k), int((Y1 - 100) * k))).resize((W, H), Image.LANCZOS)).astype(np.float32) / 255
hp = Image.open('t/web/assets/park-oat-hardpack-entrance.webp').convert('RGBA'); kh = 3003 / 1820
patch = hp.crop((int((780 - 112) * kh), int((550 - 298) * kh), int((1020 - 112) * kh), int((650 - 298) * kh)))
pw, ph = int(240 * S2), int(100 * S2)
patch = np.asarray(patch.convert('RGB').resize((pw, ph), Image.LANCZOS)).astype(np.float32) / 255
tile = np.concatenate([patch, patch[:, ::-1]], 1); tile = np.concatenate([tile, tile[::-1]], 0)
sandT = np.tile(tile, (H // tile.shape[0] + 1, W // tile.shape[1] + 1, 1))[:H, :W]
n1 = fbm(X * .02, Y * .02, 3, 4)[..., None]
sandT = sandT * (.94 + .12 * n1)
f1, f2, cid = worley(X * .55, Y * .75, 21)
chip = np.clip((f2 - f1) * 3, 0, 1)
mulT = (np.array([.29, .2, .13]) + np.array([.2, .14, .08]) * cid[..., None]) * (.55 + .6 * chip[..., None]) * (.85 + .3 * fbm(X * .05, Y * .05, 22, 3)[..., None])
earthT = sandT * np.array([.86, .76, .64]) * (.9 + .15 * fbm(X * .04, Y * .04, 23, 3)[..., None])
def sm(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def blob(cx, cy, rx, ry, seed=0, wob=.16):
    r = np.hypot((X - cx) / rx, (Y - cy) / ry)
    return sm(-.05, .07, 1 - r + wob * (fbm(X * .025, Y * .025, 30 + seed, 3) - .5) * 2)
def path(pl, w, seed=0):
    d = np.full(X.shape, 1e9)
    for (ax, ay), (bx, by) in zip(pl[:-1], pl[1:]):
        vx, vy = bx - ax, by - ay; t = np.clip(((X - ax) * vx + (Y - ay) * vy) / (vx * vx + vy * vy), 0, 1)
        d = np.minimum(d, np.hypot(X - ax - t * vx, Y - ay - t * vy))
    return sm(w / 2 + 2, w / 2 - 2, d + 4 * (fbm(X * .05, Y * .05, 40 + seed, 2) - .5))
def U(*ms): out = np.zeros(X.shape)
def union(*ms):
    o = np.zeros(X.shape)
    for q in ms: o = np.maximum(o, q)
    return o
def lay(base, tex, a): return base * (1 - a[..., None]) + tex * a[..., None]
def rim_shade(img, a):          # a soft darker rim where sand / mulch meets the lawn
    e = np.clip(a * (1 - a) * 4, 0, 1)
    return img * (1 - .12 * e[..., None])
TOWER, SWING, TREE, MID, CLIMB, SAND = (870, 555, 140, 60), (765, 650, 75, 30), (655, 668, 62, 26), (1045, 705, 125, 48), (1120, 530, 85, 38), (1255, 630, 100, 42)
GATES = [[(744, 817), (790, 760), (900, 712), (980, 700)], [(1255, 432), (1215, 470), (1150, 505)], [(1090, 700), (1180, 660), (1230, 640)]]
def flowers(img, seed, dens=.0016, near=None):
    rg = np.random.default_rng(seed); n = int(W * H * dens / 40)
    cols = np.array([[.96, .95, .9], [.98, .85, .3], [.9, .55, .7], [.75, .7, .95]])
    for _ in range(n):
        x, y = rg.uniform(0, W), rg.uniform(0, H)
        if near is not None and not near[int(y), int(x)]: continue
        c = cols[rg.integers(0, 4)]; r = 2.2
        yy, xx = np.ogrid[-3:4, -3:4]; mk = (xx * xx + yy * yy) <= r * r
        y0, x0 = int(y) - 3, int(x) - 3
        if 0 <= y0 < H - 7 and 0 <= x0 < W - 7: img[y0:y0 + 7, x0:x0 + 7][mk] = c
    return img
opts = {}
# G1 lawn with sand pads under the pieces, trodden earth paths from the gates
a = union(*(blob(*b, seed=i) for i, b in enumerate((TOWER, SWING, TREE, MID, CLIMB)))); p = union(*(path(g, 15, i) for i, g in enumerate(GATES)))
img = lay(grass, earthT, p * .85); img = rim_shade(lay(img, sandT, a), a); opts['g1'] = img
# G2 a sand plaza: sand nearly everywhere, a lawn rim along the palisade and three lawn islands
isl = union(blob(840, 725, 52, 20, 5), blob(1150, 575, 58, 22, 6), blob(1010, 615, 36, 15, 7))
a = sm(24, 34, din + 8 * (fbm(X * .03, Y * .03, 50, 3) - .5)) * (1 - isl)
img = rim_shade(lay(grass, sandT, a), a); img = flowers(img, 3, near=(a < .2) & inside); opts['g2'] = img
# G3 bark mulch beds under the pieces, sandy paths from the gates
a = union(*(blob(*b, seed=10 + i) for i, b in enumerate((TOWER, SWING, TREE, MID, CLIMB)))); p = union(*(path(g, 13, 10 + i) for i, g in enumerate(GATES)))
img = lay(grass, sandT, p); img = rim_shade(lay(img, mulT, a), a); opts['g3'] = img
# G4 mixed: a sand middle, mulch under the tower and the tree, lawn with flowers round the edge
s_ = blob(1040, 655, 240, 100, 20); mu = union(blob(*TOWER, seed=21), blob(712, 655, 120, 42, 22)) * (1 - .0)
img = rim_shade(lay(grass, sandT, s_), s_); img = rim_shade(lay(img, mulT, mu), mu); img = flowers(img, 4, .003, near=(din < 60) & (s_ < .1) & (mu < .1) & inside); opts['g4'] = img
# G5 a worn meadow: lawn, bare trodden earth only where play wears it
wear = union(blob(765, 652, 50, 17, 30), blob(745, 575, 34, 14, 31), blob(885, 560, 64, 26, 32), blob(1045, 705, 70, 26, 33), blob(1120, 532, 50, 20, 34))
p = union(*(path(g, 11, 30 + i) for i, g in enumerate(GATES)))
a = union(wear, p) * (.55 + .45 * fbm(X * .06, Y * .06, 35, 3))
img = lay(grass, earthT, a); opts['g5'] = img
for k_, img in opts.items():
    out = np.dstack([np.clip(img, 0, 1), INS]) * 255
    Image.fromarray(out.astype(np.uint8), 'RGBA').save(f'ground/{k_}.png')
json.dump({'x': X0, 'y': Y0, 'w': X1 - X0, 'h': Y1 - Y0}, open('ground/box.json', 'w'))
print('ok', W, H)
