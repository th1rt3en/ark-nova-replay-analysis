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
lum = sandT.mean(-1, keepdims=True)
earthT = (lum * np.array([1.0, .88, .72]) * .62 + np.array([.55, .43, .30]) * .38) * (.9 + .15 * fbm(X * .04, Y * .04, 23, 3)[..., None])   # trodden earth: grey-brown, not orange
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
TC = (1000, 650)
def worn(fields, paths, seed):
    f = union(*fields, *paths)
    hf = fbm(X * .11, Y * .14, seed, 3); mf = fbm(X * .035, Y * .035, seed + 1, 3)
    edge = np.clip(f - .25 * (hf - .5) - .25 * (mf - .5), 0, 1)
    a = sm(.35, .62, edge)
    tuft = (fbm(X * .3, Y * .4, seed + 2, 2) > .7) & (a > .5)          # tufts of grass left standing in the bare earth
    a = np.where(tuft, a * .25, a)
    trampled = np.clip(sm(.05, .4, edge) - a, 0, 1)                       # flattened, yellowing lawn round the bare patches
    g = grass * (1 - .28 * trampled[..., None]) + np.array([.72, .66, .38]) * .28 * trampled[..., None]
    peb = (vnoise(X * 1.6, Y * 1.6, seed + 4) > .93) & (a > .6)
    e = earthT * (.93 + .1 * fbm(X * .2, Y * .2, seed + 5, 2)[..., None])
    e = np.where(peb[..., None], e * 1.25 + .04, e)
    return lay(g, e, a)
P_SW = [(744, 817), (800, 760), (880, 715), (950, 690)]
P_NE = [(1255, 432), (1210, 480), (1130, 560), (1060, 610)]
P_W = [(900, 650), (800, 620), (700, 595)]
P_E = [(1100, 660), (1190, 640), (1270, 625)]
paths = [path(P_SW, 22, 1), path(P_NE, 22, 2), path(P_W, 18, 3), path(P_E, 18, 4)]
spots = [blob(705, 590, 82, 34, 11), blob(1272, 625, 96, 38, 12), blob(1010, 790, 70, 22, 13), blob(1150, 520, 70, 28, 14), blob(860, 520, 70, 28, 15)]
opts['w1'] = worn([blob(1000, 655, 205, 72, 10, .3)] + spots, paths, 60)
opts['w2'] = worn([blob(1000, 640, 290, 112, 16, .3)] + spots, paths, 61)
for k_, img in opts.items():
    out = np.dstack([np.clip(img, 0, 1), INS]) * 255
    Image.fromarray(out.astype(np.uint8), 'RGBA').save(f'ground/{k_}.png')
json.dump({'x': X0, 'y': Y0, 'w': X1 - X0, 'h': Y1 - Y0}, open('ground/box.json', 'w'))
print('ok', W, H)
