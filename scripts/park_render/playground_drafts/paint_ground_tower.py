"""Park Nova, Adventure Playground: worn ground inside the palisade, painted like the park's lawn (build_park_grass.py):
trodden earth laid in gouache dabs with grit and small stones, the lawn thinning into it in painted tufts, flattened and
yellowed where feet pass. python paint_ground.py OPTION OUT.png   OPTION: paths, crown, thin, yard, litter
Covers map x 540..1460, y 370..880 at 2 px per unit (the area inside the fence; outside it is transparent)."""
import os, sys, json, math, numpy as np
from PIL import Image, ImageDraw, ImageFilter

OPT, OUT = sys.argv[1], sys.argv[2]
S = '/tmp/claude-0/-home-claude/3defde72-9429-5a81-9739-ea02cbf26373/scratchpad'
PX = 2.0; SS = 2
X0, Y0, X1, Y1 = 540, 370, 1460, 880
W, H = int((X1 - X0) * PX), int((Y1 - Y0) * PX)
rng = np.random.default_rng({'gumfloor': 1, 'worn': 2, 'sand': 3, 'dry': 4, 'mulch': 5}[OPT])
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
MX, MY = X0 + xx / PX, Y0 + yy / PX                         # map units


def noise(cell, octaves=4, persist=.55, seed=0):
    r = np.random.default_rng(seed); out = np.zeros((H, W), np.float32); amp = 1; tot = 0
    for o in range(octaves):
        c = max(2, cell / 2 ** o); gw, gh = int(W / c) + 3, int(H / c) + 3
        g = Image.fromarray((r.random((gh, gw)) * 255).astype(np.uint8)).resize((int(gw * c), int(gh * c)), Image.BICUBIC).crop((0, 0, W, H))
        out += amp * np.asarray(g, np.float32) / 255; tot += amp; amp *= persist
    out /= tot; lo, hi = np.percentile(out, [1, 99]); return np.clip((out - lo) / (hi - lo), 0, 1)


def sm(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


# ---- the lawn (the park's own painted meadow) and the area inside the palisade
mead = Image.open(f'{S}/t/web/assets/park-clover-meadow.webp'); k = 5625 / 4500
grass = np.asarray(mead.crop((int((X0 + 1300) * k), int((Y0 - 100) * k), int((X1 + 1300) * k), int((Y1 - 100) * k))).resize((W, H), Image.LANCZOS)).astype(np.float32)
pts = json.load(open(f'{S}/fence/out/layout.json'))
m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).polygon([((x - X0) * PX, (y - Y0) * PX) for x, y in pts], fill=255)
inside = np.asarray(m.filter(ImageFilter.GaussianBlur(3)), np.float32) / 255


# ---- where the ground is worn (0 = lawn .. 1 = bare), per option
def ell(cx, cy, rx, ry):
    return 1 - np.hypot((MX - cx) / rx, (MY - cy) / ry)


def seg_d(pl):
    d = np.full(MX.shape, 1e9, np.float32)
    for (ax, ay), (bx, by) in zip(pl[:-1], pl[1:]):
        vx, vy = bx - ax, by - ay; t = np.clip(((MX - ax) * vx + (MY - ay) * vy) / (vx * vx + vy * vy), 0, 1)
        d = np.minimum(d, np.hypot(MX - ax - t * vx, MY - ay - t * vy))
    return d


TREE = tuple(float(v) for v in os.environ.get('PG_TREE', '1000,668').split(','))
TOWER = tuple(float(v) for v in os.environ.get('PG_TOWER', '0,0').split(','))
big = noise(160 * PX, 3, .5, 11); mid = noise(40 * PX, 3, .5, 12); fine = noise(9 * PX, 2, .5, 13)
brk = (big - .5) * .45 + (mid - .5) * .55 + (fine - .5) * .5
P_SW = [(744, 817), (800, 768), (870, 724), (TREE[0] - 70, TREE[1] + 32)]
P_NE = [(1255, 432), (1220, 472), (1150, 540), (TREE[0] + 85, TREE[1] - 68)]
pathd = np.minimum(seg_d(P_SW), seg_d(P_NE))
SWING, LADDER = (TREE[0] - 142, TREE[1] + 8), (TREE[0] - 75, TREE[1] + 26)
crown_e = ell(TREE[0] + 10, TREE[1] - 6, 190, 78)
spots = np.maximum(sm(-.05, .35, ell(*SWING, 40, 15) + brk * .5), sm(-.05, .35, ell(*LADDER, 26, 11) + brk * .5))
# the painted path of the park as the earth (the oval's sand, mirrored into a tile), the sand of the Reconstruction
def tiled(path, box, kx, ky, w_units, h_units, x0=0, y0=0):
    im = Image.open(path).convert('RGB'); kk = im.width / kx
    p = im.crop((int((box[0] - x0) * kk), int((box[1] - y0) * kk), int((box[2] - x0) * kk), int((box[3] - y0) * kk)))
    p = np.asarray(p.resize((int(w_units * PX), int(h_units * PX)), Image.LANCZOS), np.float32)
    t_ = np.concatenate([p, p[:, ::-1]], 1); t_ = np.concatenate([t_, t_[::-1]], 0)
    return np.tile(t_, (H // t_.shape[0] + 1, W // t_.shape[1] + 1, 1))[:H, :W]
hard = tiled(f'{S}/t/web/assets/park-oat-hardpack-entrance.webp', (780, 550, 1020, 650), 1820, 0, 240, 100, 112, 298)
hard = hard * (.94 + .1 * noise(50 * PX, 3, .5, 41)[..., None])
if OPT == 'gumfloor':
    wear = np.maximum(sm(-.18, .3, crown_e + brk * .55), sm(9, 3, pathd + brk * 9))
elif OPT == 'worn':
    wear = np.maximum.reduce([spots, sm(8, 2.5, pathd + brk * 8), sm(-.1, .35, ell(TREE[0] + 4, TREE[1] - 2, 52, 22) + brk * .4)])
elif OPT == 'sand':
    wear = np.maximum.reduce([sm(-.1, .25, ell(866, 682, 64, 26) + brk * .25), sm(-.1, .25, ell(942, 700, 44, 18) + brk * .25), sm(8, 2.5, pathd + brk * 8)])
elif OPT == 'dry':
    soft_spots = np.maximum(sm(-.45, .5, ell(*SWING, 52, 20) + brk * .35), sm(-.45, .5, ell(*LADDER, 36, 15) + brk * .35))
    wear = np.maximum.reduce([soft_spots * .9, sm(16, 0, pathd + brk * 8) * .75, sm(-.4, .5, ell(TREE[0] + 4, TREE[1] - 2, 62, 26) + brk * .3)])
else:  # mulch
    wear = np.maximum(sm(-.08, .22, ell(TREE[0] - 10, TREE[1] + 2, 178, 72) + brk * .22), sm(8, 2.5, pathd + brk * 8))
wear = np.clip(wear, 0, 1) * (inside > .5)
earth = hard.copy()
if TOWER[0] and OPT == 'dry':
    sandT = tiled(f'{S}/t/web/assets/park-reconstruction-sand.webp', (0, 0, 400, 300), 400, 0, 160, 120)
    sandT = sandT * .55 + np.array([232, 222, 200.]) * .45                       # paler, finer play sand
    bed = sm(-.25, .35, ell(TOWER[0] - 18, TOWER[1] + 10, 112, 48) + brk * .3)
    wear = np.maximum(wear, bed * (inside > .5))
    earth = earth * (1 - bed[..., None]) + sandT * bed[..., None]
if OPT == 'sand':
    sandT = tiled(f'{S}/t/web/assets/park-reconstruction-sand.webp', (0, 0, 400, 300), 400, 0, 160, 120)
    sa = np.maximum(sm(-.1, .25, ell(866, 682, 64, 26) + brk * .25), sm(-.1, .25, ell(942, 700, 44, 18) + brk * .25))
    earth = earth * (1 - sa[..., None]) + sandT * sa[..., None]
if OPT == 'mulch':
    f1 = noise(1.6 * PX, 2, .5, 51); f2 = noise(5 * PX, 2, .5, 52)
    ch = np.array([112, 78, 52.]) * (.55 + .8 * f1[..., None]) * (.85 + .3 * f2[..., None])
    ma = sm(-.08, .22, ell(TREE[0] - 10, TREE[1] + 2, 178, 72) + brk * .22)
    earth = earth * (1 - ma[..., None]) + ch * ma[..., None]
img = Image.fromarray(np.clip(earth, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
d = ImageDraw.Draw(img, 'RGBA')
WA = wear
def at(x, y): return WA[min(H - 1, max(0, int(y))), min(W - 1, max(0, int(x)))]
if OPT in ('gumfloor', 'worn', 'dry', 'mulch', 'sand'):
    # what a red gum drops: dry sickle leaves (straw, tan, a few still olive or red) and curls of shed bark
    n_ = {'gumfloor': W * H // 230, 'worn': W * H // 900, 'dry': W * H // 500, 'mulch': W * H // 400, 'sand': W * H // 1400}[OPT]
    cols = [np.array(c, float) for c in ((176, 156, 112), (152, 132, 92), (126, 118, 80), (150, 112, 80), (186, 172, 136), (112, 100, 72))]
    for _ in range(n_):
        x, y = rng.random() * W, rng.random() * H
        mx_, my_ = X0 + x / PX, Y0 + y / PX
        under = ell(TREE[0] + 10, TREE[1] - 6, 230, 96)[min(H - 1, int(y)), min(W - 1, int(x))]
        if under < 0 or inside[int(min(y, H - 1)), int(min(x, W - 1))] < .5: continue
        c = cols[rng.integers(len(cols))] * rng.uniform(.85, 1.1); a = rng.uniform(0, math.pi); Lf = rng.uniform(4, 7) * PX
        cv = .12 * Lf
        pts = [(x + math.cos(a) * Lf * t_ - math.sin(a) * cv * math.sin(math.pi * t_), y + (math.sin(a) * Lf * t_ + math.cos(a) * cv * math.sin(math.pi * t_)) * .6) for t_ in np.linspace(-.5, .5, 6)]
        d.line([(p[0] + 1, p[1] + 1) for p in pts], fill=(70, 56, 36, 90), width=max(1, int(1.3 * PX)))
        d.line(pts, fill=tuple(int(v) for v in np.clip(c, 0, 255)) + (240,), width=max(1, int(1.1 * PX)))
    if OPT in ('gumfloor', 'mulch', 'dry'):
        for _ in range(W * H // (4200 if OPT == 'gumfloor' else 8000)):
            x, y = rng.random() * W, rng.random() * H
            if ell(TREE[0], TREE[1], 210, 86)[min(H - 1, int(y)), min(W - 1, int(x))] < 0: continue
            a = rng.uniform(0, math.pi); Lf = rng.uniform(7, 16) * PX; c = np.array([214, 186, 150.]) * rng.uniform(.8, 1.05)
            if rng.random() < .4: c = np.array([176, 120, 80.]) * rng.uniform(.85, 1.1)
            p0, p1 = (x, y), (x + math.cos(a) * Lf, y + math.sin(a) * Lf * .55)
            d.line([(p0[0] + 1.5, p0[1] + 2), (p1[0] + 1.5, p1[1] + 2)], fill=(64, 50, 34, 110), width=int(2.6 * PX))
            d.line([p0, p1], fill=tuple(int(v) for v in c) + (250,), width=int(2.0 * PX))
            d.line([p0, p1], fill=tuple(int(v) for v in np.clip(c * 1.12, 0, 255)) + (200,), width=max(1, int(.6 * PX)))
# ---- the lawn over the earth: where worn, flattened and yellowed, breaking up into tufts
ea = np.asarray(img.convert('RGB'), np.float32)
cover = 1 - wear                                                               # how much lawn there is
solid = sm(.18, .98, cover + (mid - .5) * .22 + (fine - .5) * .12) if OPT == 'dry' else sm(.55, .85, cover + (fine - .5) * .3)
tired = np.clip(1 - cover, 0, 1) * (1 - solid * .4)
g2 = grass * (1 - .35 * tired[..., None]) + np.array([182, 172, 104.]) * .35 * tired[..., None]
if OPT == 'dry':
    straw = np.clip(sm(-.6, .5, ell(TREE[0], TREE[1] - 10, 330, 150)) * (.55 + .7 * (noise(30 * PX, 3, .5, 61) - .3)), 0, 1)
    lum = g2.mean(-1, keepdims=True)
    g2 = g2 * (1 - straw[..., None] * .75) + (lum * np.array([1.22, 1.08, .66]) + np.array([12, 4, -6.])) * straw[..., None] * .75
out = ea * (1 - solid[..., None]) + g2 * solid[..., None]
img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
DARK, MID, LIGHT = np.array([92, 134, 50.]), np.array([140, 172, 70.]), np.array([182, 202, 92.])
bigI = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0)); dd = ImageDraw.Draw(bigI, 'RGBA')
n_t = int(W * H / 22)
for _ in range(n_t):
    x, y = rng.random() * W, rng.random() * H
    cv = cover[int(y), int(x)]; sv = solid[int(y), int(x)]
    p = (cv - sv) * 1.2 + .015 * cv                                           # tufts where the lawn is breaking up
    if rng.random() > p: continue
    tv = rng.uniform(.25, .9); c = (MID + (LIGHT - MID) * (tv - .5) * 2) if tv > .5 else (DARK + (MID - DARK) * tv * 2)
    c = c * (1 - .25 * (1 - cv)) + np.array([190, 176, 100.]) * .25 * (1 - cv)
    if OPT == 'dry' and rng.random() < .6: c = c * .4 + np.array([200, 178, 110.]) * .6
    for b in range(rng.integers(3, 7)):
        a = math.radians(-90 + rng.uniform(-38, 38)); Lb = rng.uniform(3, 7) * PX * SS * (.6 + .5 * cv)
        bx, by = x * SS + rng.uniform(-2, 2), y * SS
        mx_, my_ = bx + math.cos(a) * Lb * .5, by + math.sin(a) * Lb * .5; tx, ty = bx + math.cos(a + .2) * Lb, by + math.sin(a + .2) * Lb
        dd.line([(bx, by), (mx_, my_)], fill=tuple(int(v) for v in np.clip(c * .62, 0, 255)) + (230,), width=int(2.0 * SS))
        dd.line([(mx_, my_), (tx, ty)], fill=tuple(int(v) for v in np.clip(c * 1.08 + 6, 0, 255)) + (230,), width=int(1.2 * SS))
img.alpha_composite(bigI.resize((W, H), Image.LANCZOS))
arr = np.asarray(img).copy(); arr[..., 3] = (np.clip((inside - .02) * 1.2, 0, 1) * 255).astype(np.uint8)
Image.fromarray(arr, 'RGBA').save(OUT)
print(OUT, (W, H))
