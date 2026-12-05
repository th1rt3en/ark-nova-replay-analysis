"""Park Nova, Adventure Playground: worn ground inside the palisade, painted like the park's lawn (build_park_grass.py):
trodden earth laid in gouache dabs with grit and small stones, the lawn thinning into it in painted tufts, flattened and
yellowed where feet pass. python paint_ground.py OPTION OUT.png   OPTION: paths, crown, thin, yard, litter
Covers map x 540..1460, y 370..880 at 2 px per unit (the area inside the fence; outside it is transparent)."""
import sys, json, math, numpy as np
from PIL import Image, ImageDraw, ImageFilter

OPT, OUT = sys.argv[1], sys.argv[2]
S = '/tmp/claude-0/-home-claude/3defde72-9429-5a81-9739-ea02cbf26373/scratchpad'
PX = 2.0; SS = 2
X0, Y0, X1, Y1 = 540, 370, 1460, 880
W, H = int((X1 - X0) * PX), int((Y1 - Y0) * PX)
rng = np.random.default_rng({'paths': 1, 'crown': 2, 'thin': 3, 'yard': 4, 'litter': 5}[OPT])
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


TREE = (1000, 668)
P_SW = [(744, 817), (790, 768), (860, 728), (930, 700)]
P_NE = [(1255, 432), (1220, 470), (1150, 540), (1080, 600)]
P_W = [(905, 668), (820, 640), (720, 610)]
P_E = [(1095, 672), (1180, 650), (1265, 630)]
big = noise(160 * PX, 3, .5, 11); mid = noise(40 * PX, 3, .5, 12); fine = noise(9 * PX, 2, .5, 13)
brk = (big - .5) * .5 + (mid - .5) * .6 + (fine - .5) * .45                  # how ragged the edges are
paths = [P_SW, P_NE, P_W, P_E]
pathd = np.minimum.reduce([seg_d(p) for p in paths])
if OPT == 'paths':
    # Desire lines: narrow trodden paths worn into the lawn from both gates and toward where the other pieces will stand;
    # a worn hollow under each swing and at the foot of the ladders
    wear = np.maximum(sm(9, 3, pathd + brk * 9), sm(-.05, .3, ell(TREE[0] - 125, TREE[1] - 4, 34, 13) + brk * .4))
    wear = np.maximum(wear, sm(-.05, .3, ell(TREE[0] - 50, TREE[1] - 20, 40, 16) + brk * .4))
    wear = np.maximum(wear, sm(0, .35, ell(*TREE, 46, 20) + brk * .35))
elif OPT == 'crown':
    # Under the crown the shade and the feet have killed the lawn: a big bare floor round the trunk, roots surfacing,
    # thinning out toward the drip line; trodden paths lead in
    wear = np.maximum(sm(-.15, .35, ell(TREE[0], TREE[1] - 8, 205, 82) + brk * .55), sm(10, 3, pathd + brk * 10))
elif OPT == 'thin':
    # Thin, tired lawn: no hard edges, the grass worn thin in a mottle all over the busy middle, barest by the tree
    # and along the ways people walk
    base_w = sm(-.6, .9, ell(TREE[0], TREE[1] - 10, 330, 150)) * .75
    wear = np.clip(base_w + (mid - .5) * .9 + (fine - .5) * .5, 0, 1) * .85
    wear = np.maximum(wear, sm(14, 2, pathd + brk * 12) * .8)
    wear = np.maximum(wear, sm(-.1, .5, ell(*TREE, 70, 30) + brk * .3))
elif OPT == 'yard':
    # A dusty play yard: the busy middle is bare, packed earth; the lawn survives along the palisade and in islands
    edge = noise(60 * PX, 3, .5, 21)
    din = np.asarray(m.filter(ImageFilter.GaussianBlur(1)), np.float32) / 255
    from scipy import ndimage
    dist = ndimage.distance_transform_edt(np.asarray(m) > 0) / PX
    wear = sm(22, 40, dist + (edge - .5) * 30 + brk * 10)
    for (cx, cy, rx, ry) in ((840, 735, 48, 18), (1160, 560, 52, 20), (1210, 735, 40, 15), (790, 545, 40, 16)):
        wear = np.minimum(wear, 1 - sm(-.1, .25, ell(cx, cy, rx, ry) + brk * .5))
else:
    # Litter: under the tree a floor of fallen leaves and strips of shed bark on dark earth; worn earth paths
    wear = np.maximum(sm(-.15, .3, ell(TREE[0], TREE[1] - 8, 180, 70) + brk * .5), sm(9, 3, pathd + brk * 9))
wear = np.clip(wear, 0, 1) * (inside > .5)

# ---- trodden earth, laid in gouache: dry warm grey-brown, paler dust where it is most worn, darker damp hollows
E_DARK, E_MID, E_LIGHT = np.array([104, 86, 64.]), np.array([150, 128, 98.]), np.array([196, 178, 146.])
t = np.clip(.55 + (noise(40 * PX, 3, .55, 31) - .5) * .55 + (noise(8 * PX, 2, .5, 32) - .5) * .18, 0, 1)
if OPT == 'litter': t = t * .75
earth = np.where(t[..., None] < .5, E_DARK + (E_MID - E_DARK) * (t[..., None] / .5), E_MID + (E_LIGHT - E_MID) * ((t[..., None] - .5) / .5))
earth = earth * (1 + (wear[..., None] - .5) * .12)
earth = earth + (np.random.default_rng(9).random((H, W, 1)) - .5) * 5
img = Image.fromarray(np.clip(earth, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
d = ImageDraw.Draw(img, 'RGBA')
WA = wear


def at(x, y): return WA[min(H - 1, max(0, int(y))), min(W - 1, max(0, int(x)))]


# soft, short gouache dabs (packed, dusty earth: smooth, no streaks), then a little fine grit
dl = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d2 = ImageDraw.Draw(dl, 'RGBA')
for _ in range(int(W * H / 40)):
    x, y = rng.random() * W, rng.random() * H
    if at(x, y) < .15: continue
    c = (E_MID if rng.random() < .55 else (E_LIGHT if rng.random() < .6 else E_DARK)) * rng.uniform(.94, 1.05)
    a = rng.uniform(0, math.pi); L_ = rng.uniform(2, 5) * PX; wd = rng.uniform(3, 6) * PX
    d2.line([(x - math.cos(a) * L_, y - math.sin(a) * L_ * .5), (x + math.cos(a) * L_, y + math.sin(a) * L_ * .5)], fill=tuple(int(v) for v in c) + (26,), width=int(wd))
img.alpha_composite(dl.filter(ImageFilter.GaussianBlur(1.4 * PX)))
d = ImageDraw.Draw(img, 'RGBA')
for _ in range(int(W * H / 140)):
    x, y = rng.random() * W, rng.random() * H
    if at(x, y) < .35: continue
    c = E_DARK * rng.uniform(.75, 1.0) if rng.random() < .5 else E_LIGHT * rng.uniform(.98, 1.08)
    r = rng.uniform(.25, .45) * PX
    d.ellipse((x - r, y - r * .8, x + r, y + r * .8), fill=tuple(int(v) for v in np.clip(c, 0, 255)) + (110,))
for _ in range(int(W * H / 2600)):                                        # small stones with a lit top and a shadow
    x, y = rng.random() * W, rng.random() * H
    if at(x, y) < .5: continue
    r = rng.uniform(.6, 1.6) * PX; c = np.array([150, 144, 134.]) * rng.uniform(.8, 1.15)
    d.ellipse((x - r + 1, y - r * .55 + 1.2, x + r + 1, y + r * .55 + 1.2), fill=(60, 48, 34, 120))
    d.ellipse((x - r, y - r * .6, x + r, y + r * .6), fill=tuple(int(v) for v in c) + (255,))
    d.ellipse((x - r * .6, y - r * .55, x + r * .1, y - r * .05), fill=tuple(int(v) for v in np.clip(c * 1.25, 0, 255)) + (200,))
if OPT in ('crown', 'litter'):
    # surface roots running out from the trunk, half sunk in the earth
    for kk in range(7):
        a0 = rng.uniform(0, 2 * math.pi); x, y = TREE[0] + math.cos(a0) * 30, TREE[1] + math.sin(a0) * 12
        w_ = rng.uniform(3.5, 6.5); a = a0
        for st in range(int(rng.uniform(8, 16))):
            a += rng.normal(0, .18); nx, ny = x + math.cos(a) * 7, y + math.sin(a) * 2.8
            P = [((x - X0) * PX, (y - Y0) * PX), ((nx - X0) * PX, (ny - Y0) * PX)]
            d.line(P, fill=(84, 68, 50, 150), width=int(w_ * PX + 3))
            d.line(P, fill=(128, 108, 84, 230), width=int(w_ * PX))
            d.line([(P[0][0], P[0][1] - w_ * .3 * PX), (P[1][0], P[1][1] - w_ * .3 * PX)], fill=(160, 140, 112, 200), width=max(1, int(w_ * .35 * PX)))
            x, y = nx, ny; w_ *= .9
            if w_ < 1: break
if OPT in ('crown', 'litter'):
    # fallen leaves (and, for the litter floor, strips of shed bark)
    n_ = int(W * H / (60 if OPT == 'litter' else 260))
    cols = [np.array(c, float) for c in ((128, 116, 70), (150, 120, 70), (110, 104, 66), (170, 140, 90), (96, 84, 54))]
    for _ in range(n_):
        x, y = rng.random() * W, rng.random() * H
        if at(x, y) < .4: continue
        c = cols[rng.integers(len(cols))] * rng.uniform(.85, 1.1); a = rng.uniform(0, math.pi); Lf = rng.uniform(2.5, 4.5) * PX
        d.line([(x - math.cos(a) * Lf, y - math.sin(a) * Lf * .6), (x + math.cos(a) * Lf, y + math.sin(a) * Lf * .6)], fill=tuple(int(v) for v in c) + (230,), width=max(1, int(1.1 * PX)))
    if OPT == 'litter':
        for _ in range(int(W * H / 2500)):
            x, y = rng.random() * W, rng.random() * H
            if at(x, y) < .6: continue
            a = rng.uniform(0, math.pi); Lf = rng.uniform(6, 14) * PX; c = np.array([176, 140, 96.]) * rng.uniform(.8, 1.1)
            d.line([(x, y), (x + math.cos(a) * Lf, y + math.sin(a) * Lf * .5)], fill=(90, 70, 48, 150), width=int(2.4 * PX))
            d.line([(x, y - 1), (x + math.cos(a) * Lf, y + math.sin(a) * Lf * .5 - 1)], fill=tuple(int(v) for v in c) + (240,), width=int(1.8 * PX))

# ---- the lawn over the earth: where worn, flattened and yellowed, breaking up into tufts
ea = np.asarray(img.convert('RGB'), np.float32)
cover = 1 - wear                                                               # how much lawn there is
solid = sm(.55, .85, cover + (fine - .5) * .3)
tired = np.clip(1 - cover, 0, 1) * (1 - solid * .4)
g2 = grass * (1 - .35 * tired[..., None]) + np.array([182, 172, 104.]) * .35 * tired[..., None]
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
