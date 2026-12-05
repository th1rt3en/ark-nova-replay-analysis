"""Park Nova, Adventure Playground: worn ground inside the palisade, painted like the park's lawn (build_park_grass.py):
trodden earth laid in gouache dabs with grit and small stones, the lawn thinning into it in painted tufts, flattened and
yellowed where feet pass. python paint_ground.py OPTION OUT.png   OPTION: paths, crown, thin, yard, litter
Covers map x 540..1460, y 370..880 at PG_PX px per unit (default 3; the area inside the fence; outside it is transparent).
Every random mark (leaves, bark, the grain of the sand bed) is planned on the 2 px grid the picture was first painted at, so
a sharper copy has the same marks in the same places, only drawn with more pixels. The lawn is taken from the sharp meadow
tiles (web/assets/meadow-hd, 3 px per unit; PG_GRASS=old uses the 1.25 px park-clover-meadow.webp of before).
Shipped (both sizes: PG_PX=2 -> ground-tower.webp, PG_PX=3 -> ground-tower@3.webp, WebP quality 85): PG_TREE=1045,586 PG_TOWER=752,618 PG_BED=690,636,125,46 python paint_ground.py dry ground-tower.png"""
import os, sys, json, math, subprocess, tempfile, numpy as np
from PIL import Image, ImageDraw, ImageFilter

OPT, OUT = sys.argv[1], sys.argv[2]
ROOT = os.environ.get('PG_ROOT') or os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))   # the repo
WEB = os.path.join(ROOT, 'web')


def fence_polygon():
    """The palisade's log positions in order round the ring (the CHUNKS of web/js/park-fence.js: [[arc, [[log, x, y] ...]] ...])."""
    src = open(os.path.join(WEB, 'js', 'park-fence.js'), encoding='utf-8').read()
    a = src.index('const CHUNKS = ') + len('const CHUNKS = '); b = src.index('\n', a)
    chunks = json.loads(src[a:b].rstrip().rstrip(';'))
    return [(x, y) for _, logs in chunks for _, x, y in logs]

PX = float(os.environ.get('PG_PX', '3')); SS = 2
X0, Y0, X1, Y1 = 540, 370, 1460, 880
W, H = int((X1 - X0) * PX), int((Y1 - Y0) * PX)
P0 = 2.0; S = PX / P0; W0, H0 = int((X1 - X0) * P0), int((Y1 - Y0) * P0)      # the plan grid of the random marks
def up(a, how=Image.NEAREST):                                                 # a plan-grid array at the picture's size
    return a if a.shape == (H, W) else np.asarray(Image.fromarray(a.astype(np.float32), 'F').resize((W, H), how), np.float32)
def lw(w): return max(1, int(round(w * S)))                                   # a line width of the 2 px picture, scaled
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
if os.environ.get('PG_GRASS', 'hd') == 'old':
    mead = Image.open(f'{WEB}/assets/park-clover-meadow.webp'); k = 5625 / 4500
    grass = np.asarray(mead.crop((int((X0 + 1300) * k), int((Y0 - 100) * k), int((X1 + 1300) * k), int((Y1 - 100) * k))).resize((W, H), Image.LANCZOS)).astype(np.float32)
else:   # the meadow tiles: 500 units each from (-1300, 100), 1500 px
    lx0, ly0, lx1, ly1 = X0 + 1300, Y0 - 100, X1 + 1300, Y1 - 100
    c0, c1, r0, r1 = int(lx0 // 500), int((lx1 - 1e-6) // 500), int(ly0 // 500), int((ly1 - 1e-6) // 500)
    mosaic = Image.new('RGB', ((c1 - c0 + 1) * 1500, (r1 - r0 + 1) * 1500))
    for r_ in range(r0, r1 + 1):
        for c_ in range(c0, c1 + 1):
            mosaic.paste(Image.open(f'{WEB}/assets/meadow-hd/r{r_}c{c_}.webp').convert('RGB'), ((c_ - c0) * 1500, (r_ - r0) * 1500))
    box = tuple(int(round(v * 3)) for v in (lx0 - c0 * 500, ly0 - r0 * 500, lx1 - c0 * 500, ly1 - r0 * 500))
    g_ = mosaic.crop(box)
    grass = np.asarray(g_ if g_.size == (W, H) else g_.resize((W, H), Image.LANCZOS)).astype(np.float32)
pts = fence_polygon()
m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).polygon([((x - X0) * PX, (y - Y0) * PX) for x, y in pts], fill=255)
inside = np.asarray(m.filter(ImageFilter.GaussianBlur(3 * S)), np.float32) / 255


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
BED = None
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
hard = tiled(f'{WEB}/assets/park-oat-hardpack-entrance.webp', (780, 550, 1020, 650), 1820, 0, 240, 100, 112, 298)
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
    sandT = tiled(f'{WEB}/assets/park-reconstruction-sand.webp', (0, 0, 400, 300), 400, 0, 160, 120)
    sandT = sandT * .45 + np.array([226, 204, 158.]) * .55                       # warm play sand
    g1 = up(rng.random((H0, W0))); g2_ = np.asarray(Image.fromarray((rng.random((H0 // 2, W0 // 2)) * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32) / 255
    sandT = sandT * (.9 + .16 * g1[..., None] + .08 * g2_[..., None]) * (.94 + .12 * (fine[..., None] - .5) + .1 * (mid[..., None] - .5))
    pk = up(rng.random((H0, W0))); sandT = np.where((pk < .012)[..., None], sandT * .72, np.where((pk > .992)[..., None], np.minimum(sandT * 1.12, 255), sandT))
    BEDE = [float(v) for v in os.environ.get('PG_BED', f'{TOWER[0] - 18},{TOWER[1] + 10},112,48').split(',')]   # the sand bed: cx, cy, rx, ry
    bed = sm(-.25, .35, ell(*BEDE) + brk * .3)
    BED = bed
    wear = np.maximum(wear, bed * (inside > .5))
    earth = earth * (1 - bed[..., None]) + sandT * bed[..., None]
if OPT == 'sand':
    sandT = tiled(f'{WEB}/assets/park-reconstruction-sand.webp', (0, 0, 400, 300), 400, 0, 160, 120)
    sa = np.maximum(sm(-.1, .25, ell(866, 682, 64, 26) + brk * .25), sm(-.1, .25, ell(942, 700, 44, 18) + brk * .25))
    earth = earth * (1 - sa[..., None]) + sandT * sa[..., None]
if OPT == 'mulch':
    f1 = noise(1.6 * PX, 2, .5, 51); f2 = noise(5 * PX, 2, .5, 52)
    ch = np.array([112, 78, 52.]) * (.55 + .8 * f1[..., None]) * (.85 + .3 * f2[..., None])
    ma = sm(-.08, .22, ell(TREE[0] - 10, TREE[1] + 2, 178, 72) + brk * .22)
    earth = earth * (1 - ma[..., None]) + ch * ma[..., None]
if os.environ.get('PG_DUMP'):                                                 # the plan grid's masks, for a sharper copy
    np.savez(os.environ['PG_DUMP'], inside=inside, bed=BED if BED is not None else np.zeros(0)); sys.exit(0)
if S == 1:
    inside0, BED0 = inside, BED
else:                                                                          # the same masks the 2 px picture decides by
    tmp = os.path.join(tempfile.mkdtemp(), 'plan.npz')
    subprocess.run([sys.executable, os.path.abspath(__file__), OPT, tmp], check=True, env={**os.environ, 'PG_PX': str(P0), 'PG_DUMP': tmp})
    z = np.load(tmp); inside0 = z['inside']; BED0 = z['bed'] if z['bed'].size else None
def ell0(cx, cy, rx, ry, x, y):                                                # ell() at a pixel of the plan grid
    return 1 - math.hypot((X0 + int(x) / P0 - cx) / rx, (Y0 + int(y) / P0 - cy) / ry)
img = Image.fromarray(np.clip(earth, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
d = ImageDraw.Draw(img, 'RGBA')
WA = wear
def at(x, y): return WA[min(H - 1, max(0, int(y))), min(W - 1, max(0, int(x)))]
if OPT in ('gumfloor', 'worn', 'dry', 'mulch', 'sand'):
    # what a red gum drops: dry sickle leaves (straw, tan, a few still olive or red) and curls of shed bark
    n_ = {'gumfloor': W0 * H0 // 230, 'worn': W0 * H0 // 900, 'dry': W0 * H0 // 500, 'mulch': W0 * H0 // 400, 'sand': W0 * H0 // 1400}[OPT]
    cols = [np.array(c, float) for c in ((176, 156, 112), (152, 132, 92), (126, 118, 80), (150, 112, 80), (186, 172, 136), (112, 100, 72))]
    for _ in range(n_):
        x0, y0 = rng.random() * W0, rng.random() * H0; x, y = x0 * S, y0 * S
        under = ell0(TREE[0] + 10, TREE[1] - 6, 230, 96, min(W0 - 1, x0), min(H0 - 1, y0))
        if under < 0 or inside0[int(min(y0, H0 - 1)), int(min(x0, W0 - 1))] < .5: continue
        if BED0 is not None and BED0[min(H0 - 1, int(y0)), min(W0 - 1, int(x0))] > .08: continue
        c = cols[rng.integers(len(cols))] * rng.uniform(.85, 1.1); a = rng.uniform(0, math.pi); Lf = rng.uniform(4, 7) * PX
        cv = .12 * Lf
        pts = [(x + math.cos(a) * Lf * t_ - math.sin(a) * cv * math.sin(math.pi * t_), y + (math.sin(a) * Lf * t_ + math.cos(a) * cv * math.sin(math.pi * t_)) * .6) for t_ in np.linspace(-.5, .5, 6)]
        d.line([(p[0] + S, p[1] + S) for p in pts], fill=(70, 56, 36, 90), width=lw(int(1.3 * P0)))
        d.line(pts, fill=tuple(int(v) for v in np.clip(c, 0, 255)) + (240,), width=lw(int(1.1 * P0)))
    if OPT in ('gumfloor', 'mulch', 'dry'):
        for _ in range(W0 * H0 // (4200 if OPT == 'gumfloor' else 8000)):
            x0, y0 = rng.random() * W0, rng.random() * H0; x, y = x0 * S, y0 * S
            if ell0(TREE[0], TREE[1], 210, 86, min(W0 - 1, x0), min(H0 - 1, y0)) < 0: continue
            if BED0 is not None and BED0[min(H0 - 1, int(y0)), min(W0 - 1, int(x0))] > .08: continue
            a = rng.uniform(0, math.pi); Lf = rng.uniform(7, 16) * PX; c = np.array([214, 186, 150.]) * rng.uniform(.8, 1.05)
            if rng.random() < .4: c = np.array([176, 120, 80.]) * rng.uniform(.85, 1.1)
            p0, p1 = (x, y), (x + math.cos(a) * Lf, y + math.sin(a) * Lf * .55)
            d.line([(p0[0] + 1.5 * S, p0[1] + 2 * S), (p1[0] + 1.5 * S, p1[1] + 2 * S)], fill=(64, 50, 34, 110), width=lw(int(2.6 * P0)))
            d.line([p0, p1], fill=tuple(int(v) for v in c) + (250,), width=lw(int(2.0 * P0)))
            d.line([p0, p1], fill=tuple(int(v) for v in np.clip(c * 1.12, 0, 255)) + (200,), width=lw(max(1, int(.6 * P0))))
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
n_t = 0 if os.environ.get('PG_TUFTS', '0') == '0' else int(W * H / 22)   # the painted grass tufts on the worn earth are off (they read as a disease); PG_TUFTS=1 brings them back
for _ in range(n_t):
    x, y = rng.random() * W, rng.random() * H
    cv = cover[int(y), int(x)]; sv = solid[int(y), int(x)]
    p = (cv - sv) * 1.2 + .015 * cv                                           # tufts where the lawn is breaking up
    if rng.random() > p: continue
    if BED is not None and BED[int(y), int(x)] > .15: continue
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
