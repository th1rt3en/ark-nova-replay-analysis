"""Paints the lawn of the start page (web/assets/park-clover-meadow.webp, chosen option "Clover & daisies"; the other looks of the mock are kept as options).
Usage: python3 scripts/build_park_grass.py clover full   (needs numpy and Pillow; writes clover_full.png in the current folder,
then: python3 -c "from PIL import Image; Image.open('clover_full.png').save('web/assets/park-clover-meadow.webp', 'WEBP', quality=82, method=6)")
The texture covers map units x -1300..3200, y 100..2100 at 1.25 px per unit (5625 x 2500), like the lawn image in landing.js lawn(); its mean colour
is matched to the lawn's colour family (141 172 70). Seeded: the same output every run.
"""

import sys, math, numpy as np
from PIL import Image, ImageDraw, ImageFilter

OPT = sys.argv[1]
MODE = sys.argv[2] if len(sys.argv) > 2 else 'preview'
PX = 1.25
if MODE == 'full':
    W, H = 5625, 2500
else:
    W, H = 1500, 800          # a 1200 x 640 unit piece
SS = 2                        # blades are drawn at twice the size and scaled down (smooth edges)
rng = np.random.default_rng({'meadow': 11, 'mown': 12, 'clover': 13, 'dapple': 14, 'gouache': 15}[OPT])

def noise(w, h, cell, octaves=4, persist=.55, seed=0):
    """smooth fractal value noise in 0..1, cell = size of the coarsest feature in px"""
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

# the colour family of the current lawn (mean about 141 172 70)
DARK = np.array([92, 134, 50], np.float32)
MID = np.array([140, 172, 70], np.float32)
LIGHT = np.array([182, 202, 92], np.float32)
def ramp(t):
    t = t[..., None]
    return np.where(t < .5, DARK + (MID - DARK) * (t / .5), MID + (LIGHT - MID) * ((t - .5) / .5))

def base_field():
    big = noise(W, H, 420 * PX, 3, .5, 1)
    mid = noise(W, H, 90 * PX, 3, .5, 2)
    fine = noise(W, H, 14 * PX, 2, .5, 3)
    return big, mid, fine

def tufts(img, tone, count, length=(6, 13), spread=34, blades=(3, 6), dark=.55, light=1.12, lean=0., lw=(2.2, 1.2), alpha=235, direction=None):
    """painted tufts: a few blades fanning up from one base, dark at the foot and light at the tips"""
    big = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(big, 'RGBA')
    xs = rng.random(count) * W; ys = rng.random(count) * H
    for x, y in zip(xs, ys):
        t = tone[min(H - 1, int(y)), min(W - 1, int(x))]
        c = ramp(np.array(t))
        n = rng.integers(*blades)
        L0 = rng.uniform(*length) * PX * SS
        lean_here = lean if direction is None else direction(x, y)
        for i in range(n):
            a = math.radians(-90 + lean_here + rng.uniform(-spread, spread))
            L = L0 * rng.uniform(.6, 1.1)
            bx, by = x * SS + rng.uniform(-2, 2), y * SS
            mx, my = bx + math.cos(a) * L * .5, by + math.sin(a) * L * .5
            bend = rng.uniform(-.25, .25)
            tx, ty = bx + math.cos(a + bend) * L, by + math.sin(a + bend) * L
            k = rng.uniform(.9, 1.1)
            c1 = tuple(int(v) for v in np.clip(c * dark * k, 0, 255)) + (alpha,)
            c2 = tuple(int(v) for v in np.clip(c * light * k + 8, 0, 255)) + (alpha,)
            d.line([(bx, by), (mx, my)], fill=c1, width=max(1, int(lw[0] * SS)))
            d.line([(mx, my), (tx, ty)], fill=c2, width=max(1, int(lw[1] * SS)))
    small = big.resize((W, H), Image.LANCZOS)
    img.alpha_composite(small)

def accents(img, tone, count, length=(9, 15), blades=(5, 8), spread=38, light=1.16, dark=.74, alpha=225, lw=(2.0, 1.2), lean=0, direction=None, shadow=34):
    """distinct painted tufts, like the leaves of the hedge: a soft shadow pool, a darker heart, sunlit tips"""
    xs = rng.random(count) * W; ys = rng.random(count) * H
    lay = Image.new('L', (W, H), 0); d0 = ImageDraw.Draw(lay)
    for x, y in zip(xs, ys):
        rr = rng.uniform(5, 8) * PX; d0.ellipse((x - rr * 1.5 + 2, y - rr * .45 + 1, x + rr * 1.5 + 2, y + rr * .45 + 1), fill=shadow)
    lay = lay.filter(ImageFilter.GaussianBlur(2.5 * PX))
    sh = Image.new('RGBA', (W, H), (38, 66, 18, 0)); sh.putalpha(lay); img.alpha_composite(sh)
    big = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(big, 'RGBA')
    for x, y in zip(xs, ys):
        c = ramp(np.array(tone[min(H - 1, int(y)), min(W - 1, int(x))]))
        n = rng.integers(*blades); L0 = rng.uniform(*length) * PX * SS
        ln_ = lean if direction is None else direction(x, y)
        order = sorted(rng.uniform(-spread, spread, n), key=abs, reverse=True)
        for j, ang in enumerate(order):
            a = math.radians(-90 + ln_ + ang); L = L0 * (1 - abs(ang) / spread * .45) * rng.uniform(.85, 1.05)
            bx, by = x * SS + ang * .12 * SS, y * SS
            bend = math.radians(ang * .5)
            pts = []
            for k in range(5):
                t = k / 4; aa = a + bend * t
                pts.append((bx + math.cos(aa) * L * t, by + math.sin(aa) * L * t))
            k = rng.uniform(.94, 1.06)
            for seg in range(4):
                t = (seg + .5) / 4
                col = c * (dark + (light - dark) * t ** .8) * k
                w = lw[0] + (lw[1] - lw[0]) * t
                d.line([pts[seg], pts[seg + 1]], fill=tuple(int(v) for v in np.clip(col, 0, 255)) + (alpha,), width=max(1, int(round(w * SS))))
    img.alpha_composite(big.resize((W, H), Image.LANCZOS))

def occlusion(img, tone, count, r=(3, 7), op=55):
    """soft darker hollows at the feet of the grass: depth without lines"""
    lay = Image.new('L', (W, H), 0); d = ImageDraw.Draw(lay)
    for x, y in zip(rng.random(count) * W, rng.random(count) * H):
        rr = rng.uniform(*r) * PX; d.ellipse((x - rr * 1.6, y - rr * .6, x + rr * 1.6, y + rr * .6), fill=op)
    lay = lay.filter(ImageFilter.GaussianBlur(2.2 * PX))
    shade = Image.new('RGBA', (W, H), (40, 70, 20, 0)); shade.putalpha(lay)
    img.alpha_composite(shade)

def flowers(img, count, colours, size=(1.6, 2.6), clump=1):
    d = ImageDraw.Draw(img, 'RGBA')
    for _ in range(count):
        cx, cy = rng.random() * W, rng.random() * H
        for _ in range(clump):
            x, y = cx + rng.normal(0, 9 * PX) * (clump > 1), cy + rng.normal(0, 5 * PX) * (clump > 1)
            col = colours[rng.integers(len(colours))]; s = rng.uniform(*size) * PX
            for k in range(5):
                a = k * 2 * math.pi / 5 + rng.uniform(0, .6)
                px, py = x + math.cos(a) * s, y + math.sin(a) * s * .7
                d.ellipse((px - s * .62, py - s * .5, px + s * .62, py + s * .5), fill=col + (240,))
            d.ellipse((x - s * .45, y - s * .4, x + s * .45, y + s * .4), fill=(236, 176, 48, 255))

def clover(img, tone, patches):
    big = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(big, 'RGBA')
    for _ in range(patches):
        cx, cy = rng.random() * W, rng.random() * H; rx, ry = rng.uniform(30, 80) * PX, rng.uniform(16, 40) * PX
        for _ in range(int(rx * ry / 40)):
            a = rng.random() * 2 * math.pi; rr = math.sqrt(rng.random())
            x, y = cx + math.cos(a) * rx * rr, cy + math.sin(a) * ry * rr
            if not (0 <= x < W and 0 <= y < H): continue
            c = ramp(np.array(tone[int(y), int(x)])) * np.array([.8, .9, .84])
            s = rng.uniform(2.4, 3.6) * PX * SS; X, Y = x * SS, y * SS; rot = rng.uniform(0, 2 * math.pi)
            for k in range(3):
                aa = rot + k * 2.094; px, py = X + math.cos(aa) * s * .8, Y + math.sin(aa) * s * .55
                cc = tuple(int(v) for v in np.clip(c * rng.uniform(.92, 1.12), 0, 255))
                d.ellipse((px - s * .7, py - s * .55, px + s * .7, py + s * .55), fill=cc + (235,))
    img.alpha_composite(big.resize((W, H), Image.LANCZOS))

def dabs(img, tone, count, length=(10, 22), width=(3, 6), alpha=70, flow=None):
    """gouache dabs: soft elongated strokes that follow a slow flow, laid in several thin coats"""
    big = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(big, 'RGBA')
    for x, y in zip(rng.random(count) * W, rng.random(count) * H):
        t = tone[int(y), int(x)]; c = ramp(np.array(min(1, max(0, t + rng.normal(0, .12)))))
        a = flow(x, y) if flow else rng.uniform(0, math.pi)
        L = rng.uniform(*length) * PX * SS; w = rng.uniform(*width) * PX * SS
        dx, dy = math.cos(a) * L / 2, math.sin(a) * L / 2
        d.line([(x * SS - dx, y * SS - dy), (x * SS + dx, y * SS + dy)], fill=tuple(int(v) for v in c) + (alpha,), width=int(w))
    img.alpha_composite(big.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(.6)))

def grain(arr, amt=6):
    return arr + (np.random.default_rng(9).random(arr.shape[:2])[..., None] - .5) * amt

def finish(arr):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')

big, mid, fine = base_field()
area = (W / PX) * (H / PX)              # in square map units
dens = lambda per: int(area / per)

lift = lambda t, k: np.clip(t + k, 0, 1)
if OPT == 'meadow':
    # Soft meadow: cloud-soft tones under a dense coat of fine painted blades (darker under, sunlit over), soft hollows
    tone = np.clip(.5 + (big - .5) * .5 + (mid - .5) * .32 + (fine - .5) * .12, 0, 1)
    img = finish(grain(ramp(lift(tone, -.12)), 5))
    occlusion(img, tone, dens(120), op=28)
    tufts(img, lift(tone, -.06), dens(16), length=(4, 8), spread=30, alpha=150, dark=.86, light=1.0, lw=(1.7, 1.0))
    tufts(img, lift(tone, .04), dens(22), length=(4, 9), spread=28, alpha=170, dark=.9, light=1.08, lw=(1.5, 0.9))
    accents(img, tone, dens(420))
elif OPT == 'mown':
    # Park lawn: soft diagonal mowing bands (light and dark), fine short blades that lean with the band
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = (xx * .82 + yy * .57) / PX + (mid - .5) * 30
    sv = np.sin(u * 2 * math.pi / 220)
    band = .5 + .5 * np.sign(sv) * np.clip(np.abs(sv) * 3, 0, 1)
    band = np.asarray(Image.fromarray((band * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6 * PX)), np.float32) / 255
    tone = np.clip(.5 + (big - .5) * .3 + (band - .5) * .24 + (fine - .5) * .1, 0, 1)
    img = finish(grain(ramp(lift(tone, -.1)), 4))
    occlusion(img, tone, dens(160), op=24)
    def lean(x, y):
        uu = (x * .82 + y * .57) / PX
        return 24 if math.sin(uu * 2 * math.pi / 220) > 0 else -24
    tufts(img, lift(tone, -.02), dens(12), length=(3, 6), spread=12, blades=(2, 4), alpha=160, dark=.88, light=1.06, direction=lean, lw=(1.5, 0.9))
    accents(img, tone, dens(900), length=(6, 10), blades=(4, 6), spread=26, direction=lean, shadow=24)
elif OPT == 'clover':
    # Meadow with clover drifts and a few small wildflowers (white, some yellow), sparse
    tone = np.clip(.5 + (big - .5) * .5 + (mid - .5) * .32 + (fine - .5) * .12, 0, 1)
    img = finish(grain(ramp(lift(tone, -.12)), 5))
    occlusion(img, tone, dens(120), op=28)
    tufts(img, lift(tone, -.06), dens(20), length=(4, 8), spread=30, alpha=150, dark=.86, light=1.0, lw=(1.7, 1.0))
    clover(img, tone, int(area / 40000))
    tufts(img, lift(tone, .04), dens(30), length=(4, 9), spread=28, alpha=170, dark=.9, light=1.08, lw=(1.5, 0.9))
    accents(img, tone, dens(520))
    flowers(img, int(area / 14000), [(250, 250, 244), (250, 250, 244), (246, 214, 80)], clump=1)
    flowers(img, int(area / 160000), [(250, 250, 244)], clump=6)
elif OPT == 'dapple':
    # Dappled light: soft sun patches and cool shade pockets, the blades catch the light in the bright parts
    dap = noise(W, H, 160 * PX, 3, .45, 7)
    dap = np.clip((dap - .5) * 2.0 + .5, 0, 1)
    tone = np.clip(.5 + (big - .5) * .25 + (dap - .5) * .5 + (fine - .5) * .1, 0, 1)
    col = ramp(lift(tone, -.1)) + np.clip((dap - .6) * 2.5, 0, 1)[..., None] * np.array([10, 7, -3])
    img = finish(grain(col, 5))
    occlusion(img, tone, dens(120), op=26)
    tufts(img, lift(tone, -.05), dens(18), length=(4, 8), spread=30, alpha=150, dark=.86, light=1.02, lw=(1.7, 1.0))
    tufts(img, lift(tone, .05), dens(26), length=(4, 9), spread=28, alpha=165, dark=.9, light=1.12, lw=(1.5, 0.9))
    accents(img, lift(tone, .04), dens(380), light=1.22)
elif OPT == 'gouache':
    # Gouache: the outback's brush language on the lawn: layered soft dabs along a slow flow, a light coat of blades on top
    tone = np.clip(.5 + (big - .5) * .5 + (mid - .5) * .4, 0, 1)
    img = finish(grain(ramp(lift(tone, -.06)), 4))
    flowf = noise(W, H, 300 * PX, 2, .5, 21)
    flow = lambda x, y: -math.pi / 2 + (flowf[int(y), int(x)] - .5) * 2.4 + rng.normal(0, .25)
    dabs(img, tone, dens(30), alpha=55, flow=flow)
    dabs(img, lift(tone, .08), dens(55), length=(6, 12), width=(2, 3.5), alpha=80, flow=flow)
    tufts(img, tone, dens(60), length=(4, 8), alpha=150, dark=.88, light=1.06, lw=(1.5, .9))
    accents(img, tone, dens(700), length=(8, 13), alpha=200)
# the colour family of the current lawn: match its mean
a = np.asarray(img.convert('RGB'), np.float32)
a = a * (np.array([141.2, 172.4, 69.8]) / a.reshape(-1, 3).mean(0, dtype=np.float64))
img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
img.convert('RGB').save(f'{OPT}_{MODE}.png')
a = np.asarray(img.convert('RGB'), np.float32).reshape(-1, 3); print(OPT, MODE, a.mean(0).round(1))
