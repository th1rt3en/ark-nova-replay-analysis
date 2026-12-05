"""Paints the lawn of the start page ("Clover & daisies", like build_park_grass.py clover) at any sharpness, in tiles.
Usage: python3 scripts/build_park_grass_hd.py [WEB_DIR] [PX_HD]   (numpy, scipy, Pillow; seeded: the same output every run)
Writes WEB_DIR/assets/park-clover-meadow.webp (the whole lawn at 1.25 px per map unit, 5625 x 2500, as before) and
WEB_DIR/assets/meadow-hd/r<row>c<col>.webp (the same lawn at PX_HD px per map unit, default 3, in tiles of 500 x 500 map
units: 9 columns from x -1300, 4 rows from y 100). landing.js lays the tiles over the lawn while the park is zoomed in.
Every brush mark is planned once in map units (so both sharpnesses show the same lawn), then each tile is painted with a
margin and the 1.25 px picture is made from the same tiles, scaled down; then run ground_tiers.py for the portrait copies.
Differences to build_park_grass.py: everything that was a fixed number of pixels there (line widths, the jitter of a blade's
foot, the accent shadows' offset, the number of clover leaves in a patch) is in map units here, so the lawn keeps its look
at every sharpness; the per-pixel grain is scaled so the 1.25 px picture has the same grain as before."""
import sys, os, math, numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import map_coordinates

WEB = sys.argv[1] if len(sys.argv) > 1 else 'web'
PXH = float(sys.argv[2]) if len(sys.argv) > 2 else 3.0
X0, Y0, UW, UH = -1300, 100, 4500, 2000            # the lawn image's box in map units (landing.js lawn())
TILE, MARGIN, SS = 500, 30, 2
PX0 = 1.25                                          # the old picture's sharpness: the plan's pixel-based numbers refer to it
rng = np.random.default_rng(13)

def noise(w, h, cell, octaves=4, persist=.55, seed=0):
    r = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32); amp = 1; tot = 0
    for o in range(octaves):
        c = max(2, cell / 2 ** o)
        gw, gh = int(w / c) + 3, int(h / c) + 3
        g = Image.fromarray((r.random((gh, gw)) * 255).astype(np.uint8))
        g = g.resize((int(gw * c), int(gh * c)), Image.BICUBIC).crop((0, 0, w, h))
        out += amp * np.asarray(g, np.float32) / 255; tot += amp; amp *= persist
    out /= tot
    lo, hi = np.percentile(out, [1, 99]); return np.clip((out - lo) / (hi - lo), 0, 1)

DARK = np.array([92, 134, 50], np.float32); MID = np.array([140, 172, 70], np.float32); LIGHT = np.array([182, 202, 92], np.float32)
def ramp(t):
    t = np.asarray(t, np.float32)[..., None]
    return np.where(t < .5, DARK + (MID - DARK) * (t / .5), MID + (LIGHT - MID) * ((t - .5) / .5))
lift = lambda t, k: np.clip(t + k, 0, 1)

# ---- the tone field: smooth, made at 1.25 px per unit as before and sampled in map units
W0, H0 = int(UW * PX0), int(UH * PX0)
big = noise(W0, H0, 420 * PX0, 3, .5, 1); mid = noise(W0, H0, 90 * PX0, 3, .5, 2); fine = noise(W0, H0, 14 * PX0, 2, .5, 3)
TONE = np.clip(.5 + (big - .5) * .5 + (mid - .5) * .32 + (fine - .5) * .12, 0, 1)
def tone_at(ux, uy):                                 # map units relative to the lawn's corner
    return TONE[np.clip((np.asarray(uy) * PX0).astype(int), 0, H0 - 1), np.clip((np.asarray(ux) * PX0).astype(int), 0, W0 - 1)]
area = UW * UH
dens = lambda per: int(area / per)
U = 1 / PX0                                          # one old pixel in map units

# ---- the plan: every mark in map units. lines: x0 y0 x1 y1 width r g b a; ellipses: cx cy rx ry r g b a
LAYERS = []                                          # (kind, data, extra)
def plan_tufts(tshift, count, length=(6, 13), spread=34, blades=(3, 6), dark=.55, light=1.12, lean=0., lw=(2.2, 1.2), alpha=235):
    xs = rng.random(count) * UW; ys = rng.random(count) * UH; segs = []
    for x, y in zip(xs, ys):
        c = ramp(lift(tone_at(x, y), tshift))
        n = rng.integers(*blades); L0 = rng.uniform(*length)
        for i in range(n):
            a = math.radians(-90 + lean + rng.uniform(-spread, spread)); L = L0 * rng.uniform(.6, 1.1)
            bx, by = x + rng.uniform(-2, 2) * U / SS, y
            mx, my = bx + math.cos(a) * L * .5, by + math.sin(a) * L * .5
            bend = rng.uniform(-.25, .25); tx, ty = bx + math.cos(a + bend) * L, by + math.sin(a + bend) * L
            k = rng.uniform(.9, 1.1)
            c1 = np.clip(c * dark * k, 0, 255).astype(int); c2 = np.clip(c * light * k + 8, 0, 255).astype(int)
            segs.append((bx, by, mx, my, max(1, int(lw[0] * SS)) / SS * U, *c1, alpha))
            segs.append((mx, my, tx, ty, max(1, int(lw[1] * SS)) / SS * U, *c2, alpha))
    LAYERS.append(('lines', np.array(segs, np.float64), None))

def plan_occlusion(count, r=(3, 7), op=55, blur=2.2, col=(40, 70, 20)):
    ell = []
    for x, y in zip(rng.random(count) * UW, rng.random(count) * UH):
        rr = rng.uniform(*r); ell.append((x, y, rr * 1.6, rr * .6, op))
    LAYERS.append(('shade', np.array(ell, np.float64), (blur, col)))

def plan_accents(count, length=(9, 15), blades=(5, 8), spread=38, light=1.16, dark=.74, alpha=225, lw=(2.0, 1.2), lean=0, shadow=34):
    xs = rng.random(count) * UW; ys = rng.random(count) * UH; ell = []
    for x, y in zip(xs, ys):
        rr = rng.uniform(5, 8); ell.append((x + 2 * U, y + 1 * U, rr * 1.5, rr * .45, shadow))
    LAYERS.append(('shade', np.array(ell, np.float64), (2.5, (38, 66, 18))))
    segs = []
    for x, y in zip(xs, ys):
        c = ramp(tone_at(x, y)); n = rng.integers(*blades); L0 = rng.uniform(*length)
        order = sorted(rng.uniform(-spread, spread, n), key=abs, reverse=True)
        for ang in order:
            a = math.radians(-90 + lean + ang); L = L0 * (1 - abs(ang) / spread * .45) * rng.uniform(.85, 1.05)
            bx, by = x + ang * .12 * U, y; bend = math.radians(ang * .5)
            pts = [(bx + math.cos(a + bend * k / 4) * L * k / 4, by + math.sin(a + bend * k / 4) * L * k / 4) for k in range(5)]
            kk = rng.uniform(.94, 1.06)
            for seg in range(4):
                t = (seg + .5) / 4; col = np.clip(c * (dark + (light - dark) * t ** .8) * kk, 0, 255).astype(int)
                w = lw[0] + (lw[1] - lw[0]) * t
                segs.append((*pts[seg], *pts[seg + 1], max(1, int(round(w * SS))) / SS * U, *col, alpha))
    LAYERS.append(('lines', np.array(segs, np.float64), None))

def plan_clover(patches):
    ell = []
    for _ in range(patches):
        cx, cy = rng.random() * UW, rng.random() * UH; rx, ry = rng.uniform(30, 80), rng.uniform(16, 40)
        for _ in range(int(rx * PX0 * ry * PX0 / 40)):               # (the old count: per old pixel of the patch)
            a = rng.random() * 2 * math.pi; rr = math.sqrt(rng.random())
            x, y = cx + math.cos(a) * rx * rr, cy + math.sin(a) * ry * rr
            if not (0 <= x < UW and 0 <= y < UH): continue
            c = ramp(tone_at(x, y)) * np.array([.8, .9, .84])
            s = rng.uniform(2.4, 3.6); rot = rng.uniform(0, 2 * math.pi)
            for k in range(3):
                aa = rot + k * 2.094; px, py = x + math.cos(aa) * s * .8, y + math.sin(aa) * s * .55
                cc = np.clip(c * rng.uniform(.92, 1.12), 0, 255).astype(int)
                ell.append((px, py, s * .7, s * .55, *cc, 235))
    LAYERS.append(('ellss', np.array(ell, np.float64), None))

def plan_flowers(count, colours, size=(1.6, 2.6), clump=1):
    ell = []
    for _ in range(count):
        cx, cy = rng.random() * UW, rng.random() * UH
        for _ in range(clump):
            x, y = cx + rng.normal(0, 9) * (clump > 1), cy + rng.normal(0, 5) * (clump > 1)
            col = colours[rng.integers(len(colours))]; s = rng.uniform(*size)
            for k in range(5):
                a = k * 2 * math.pi / 5 + rng.uniform(0, .6)
                ell.append((x + math.cos(a) * s, y + math.sin(a) * s * .7, s * .62, s * .5, *col, 240))
            ell.append((x, y, s * .45, s * .4, 236, 176, 48, 255))
    LAYERS.append(('ells', np.array(ell, np.float64), None))

plan_occlusion(dens(120), op=28)
plan_tufts(-.06, dens(20), length=(4, 8), spread=30, alpha=150, dark=.86, light=1.0, lw=(1.7, 1.0))
plan_clover(int(area / 40000))
plan_tufts(.04, dens(30), length=(4, 9), spread=28, alpha=170, dark=.9, light=1.08, lw=(1.5, 0.9))
plan_accents(dens(520))
plan_flowers(int(area / 14000), [(250, 250, 244), (250, 250, 244), (246, 214, 80)], clump=1)
plan_flowers(int(area / 160000), [(250, 250, 244)], clump=6)
print('planned', [(k, len(d)) for k, d, _ in LAYERS], flush=True)

# ---- painting one region (map units relative to the lawn's corner) at px per unit
def paint(ux0, uy0, uw, uh, px):
    w, h = int(round(uw * px)), int(round(uh * px))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    tu = map_coordinates(TONE, [(uy0 + (yy + .5) / px) * PX0 - .5, (ux0 + (xx + .5) / px) * PX0 - .5], order=1, mode='nearest')
    g = (np.random.default_rng(int(9 + ux0 * 7 + uy0 * 13 + px * 1000)).random((h, w)) - .5) * 5 * (px / PX0)
    base = ramp(lift(tu, -.12)) + g[..., None]
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
    pick = lambda d, ext: (d[:, 0] > ux0 - ext) & (d[:, 0] < ux0 + uw + ext) & (d[:, 1] > uy0 - ext) & (d[:, 1] < uy0 + uh + ext)
    for kind, d, extra in LAYERS:
        if kind == 'shade':
            blur, col = extra; lay = Image.new('L', (w, h), 0); dr = ImageDraw.Draw(lay)
            for x, y, rx, ry, op in d[pick(d, 40)]:
                X, Y = (x - ux0) * px, (y - uy0) * px; dr.ellipse((X - rx * px, Y - ry * px, X + rx * px, Y + ry * px), fill=int(op))
            lay = lay.filter(ImageFilter.GaussianBlur(blur * px))
            sh = Image.new('RGBA', (w, h), col + (0,)); sh.putalpha(lay); img.alpha_composite(sh)
        elif kind in ('lines', 'ellss'):
            bigc = Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0)); dr = ImageDraw.Draw(bigc, 'RGBA'); s = px * SS
            for row in d[pick(d, 30)]:
                if kind == 'lines':
                    x0, y0, x1, y1, lw, r, g_, b, a = row
                    dr.line([((x0 - ux0) * s, (y0 - uy0) * s), ((x1 - ux0) * s, (y1 - uy0) * s)], fill=(int(r), int(g_), int(b), int(a)), width=max(1, int(round(lw * s))))
                else:
                    x, y, rx, ry, r, g_, b, a = row; X, Y = (x - ux0) * s, (y - uy0) * s
                    dr.ellipse((X - rx * s, Y - ry * s, X + rx * s, Y + ry * s), fill=(int(r), int(g_), int(b), int(a)))
            img.alpha_composite(bigc.resize((w, h), Image.LANCZOS))
        else:                                                          # flowers, drawn straight on the lawn
            dr = ImageDraw.Draw(img, 'RGBA')
            for x, y, rx, ry, r, g_, b, a in d[pick(d, 20)]:
                X, Y = (x - ux0) * px, (y - uy0) * px; dr.ellipse((X - rx * px, Y - ry * px, X + rx * px, Y + ry * px), fill=(int(r), int(g_), int(b), int(a)))
    return np.asarray(img.convert('RGB'), np.float32)

# ---- the tiles: sharp ones and the same region at 1.25 px (with the margin, then cropped: no seams)
COLS, ROWS = UW // TILE, UH // TILE
OUT_HD = os.path.join(WEB, 'assets', 'meadow-hd'); os.makedirs(OUT_HD, exist_ok=True)
TMP = os.path.join(OUT_HD, '_raw'); os.makedirs(TMP, exist_ok=True)
whole = np.zeros((H0, W0, 3), np.float32); sums = np.zeros(3); n = 0
for r in range(ROWS):
    for c in range(COLS):
        ux0, uy0 = c * TILE - MARGIN, r * TILE - MARGIN
        hd = paint(ux0, uy0, TILE + 2 * MARGIN, TILE + 2 * MARGIN, PXH)
        m = int(round(MARGIN * PXH)); t = int(round(TILE * PXH))
        np.save(os.path.join(TMP, f'r{r}c{c}.npy'), hd[m:m + t, m:m + t].astype(np.float16))
        lo = np.asarray(Image.fromarray(np.clip(hd, 0, 255).astype(np.uint8)).resize((int(round((TILE + 2 * MARGIN) * PX0)),) * 2, Image.LANCZOS), np.float32)
        m0, t0 = int(round(MARGIN * PX0)), int(round(TILE * PX0))
        whole[r * t0:(r + 1) * t0, c * t0:(c + 1) * t0] = lo[m0:m0 + t0, m0:m0 + t0]
        print('tile', r, c, flush=True)
# the colour family of the lawn: match its mean (one factor for the picture and the tiles)
fac = np.array([141.2, 172.4, 69.8]) / whole.reshape(-1, 3).mean(0, dtype=np.float64)
Image.fromarray(np.clip(whole * fac, 0, 255).astype(np.uint8), 'RGB').save(os.path.join(WEB, 'assets', 'park-clover-meadow.webp'), 'WEBP', quality=82, method=6)
for r in range(ROWS):
    for c in range(COLS):
        a = np.load(os.path.join(TMP, f'r{r}c{c}.npy')).astype(np.float32) * fac
        Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGB').save(os.path.join(OUT_HD, f'r{r}c{c}.webp'), 'WEBP', quality=82, method=6)
        os.remove(os.path.join(TMP, f'r{r}c{c}.npy'))
os.rmdir(TMP)
print('factor', fac.round(4), 'mean', (whole * fac).reshape(-1, 3).mean(0).round(1))
