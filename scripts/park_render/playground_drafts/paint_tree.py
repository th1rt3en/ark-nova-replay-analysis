"""Park Nova, Adventure Playground: the big tree at its heart, PAINTED (no 3D rendering): every leaf is a small painted
stamp (lit half, shaded half, midrib), the crown is built from clusters of them along a branch skeleton, the trunk and
limbs are laid in bark strokes, the treehouse is painted plank by plank. The park's oblique view (sx = x + .46 z,
sy = -y - .30 z, map units) only places the strokes; the light comes from the upper left as everywhere in the park.
python paint_tree.py gum|oak|sequoia OUT.png      (OUT.json: anchor = the trunk's foot, ppu = pixels per map unit)"""
import sys, json, math, numpy as np
from PIL import Image, ImageDraw, ImageFilter

KIND = sys.argv[1]; OUT = sys.argv[2]
PPU = 3                    # output pixels per map unit
SS = 2                     # painted at twice that, then scaled down
K = PPU * SS
X0, X1, Y0, Y1 = -300, 430, -470, 110          # screen box in map units (sy down)
W, H = int((X1 - X0) * K), int((Y1 - Y0) * K)
rng = np.random.default_rng({'gum': 3, 'oak': 5, 'sequoia': 7}[KIND])
L = np.array([-.52, .74, -.50]); L /= np.linalg.norm(L)
VIEW = np.array([-.46, -.30, 1.0])
GROUND_L = L / L[1]


def scr(p):
    p = np.asarray(p, float)
    return ((p[..., 0] + .46 * p[..., 2] - X0) * K, (-p[..., 1] - .30 * p[..., 2] - Y0) * K)


def depth(p):
    return float(np.asarray(p, float) @ VIEW)


def hexc(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def rgba(c, a=255):
    return tuple(int(v) for v in np.clip(c, 0, 255)) + (int(a),)


def mixc(a, b, t):
    return a + (b - a) * t


ITEMS = []                 # (depth, draw(d, img))


def item(dep, f):
    ITEMS.append((dep, f))


# ------------------------------------------------------------------------------------------------ leaf stamps
def leaf_shape(kind, n=24):
    """outline of one leaf, pointing along +x from (0, 0), length 1 (the base at the stem)"""
    t = np.linspace(0, 1, n)
    if kind == 'gum':          # long, narrow, sickle-curved eucalyptus leaf
        w = .13 * np.sin(np.pi * t) ** .75 * (1 - .25 * t); c = .12 * np.sin(np.pi * t * .9)
    elif kind == 'oak':        # lobed oak leaf
        w = (.26 * np.sin(np.pi * t) ** .6) * (1 + .38 * np.cos(t * 2 * np.pi * 3.5)) * (.55 + .45 * t); c = 0 * t
    else:                      # sequoia: a flat spray, drawn separately
        w = .08 * np.sin(np.pi * t); c = 0 * t
    up = np.stack([t, c + w], 1); dn = np.stack([t, c - w], 1)[::-1]
    return up, dn, np.stack([t, c], 1)


STAMPS = {}


def stamp(kind, tone, ang_bin, size_bin, pal):
    key = (kind, tone, ang_bin, size_bin)
    if key in STAMPS: return STAMPS[key]
    Lpx = {'gum': [13, 17, 21], 'oak': [10, 12.5, 15], 'sequoia': [15, 19, 23]}[kind][size_bin] * SS
    S_ = int(Lpx * 1.3) + 4
    im = Image.new('RGBA', (S_ * 2, S_ * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    t = tone / 7
    dark, mid, light = pal
    base = mixc(dark, mid, min(1, t * 2)) if t < .5 else mixc(mid, light, (t - .5) * 2)
    o = np.array([S_, S_], float)
    if kind == 'sequoia':
        d.line([tuple(o), tuple(o + [Lpx, 0])], fill=rgba(base * .7), width=max(1, SS))
        for k in np.linspace(.08, .95, 9):
            nl = Lpx * .2 * (1 - k * .5)
            for s in (-1, 1):
                p0 = o + [Lpx * k, 0]; p1 = p0 + [nl * .55, s * nl]
                d.line([tuple(p0), tuple(p1)], fill=rgba(base * (1.08 if s < 0 else .86)), width=max(1, int(SS * 1.3)))
    else:
        up, dn, mid_ = leaf_shape(kind)
        sc = np.array([Lpx, Lpx])
        upper = [tuple(o + p * sc) for p in up] + [tuple(o + p * sc) for p in mid_[::-1]]
        lower = [tuple(o + p * sc) for p in mid_] + [tuple(o + p * sc) for p in dn]
        d.polygon(upper, fill=rgba(base * 1.03))
        d.polygon(lower, fill=rgba(base * .8))
        d.line([tuple(o + p * sc) for p in np.concatenate([up, dn])], fill=rgba(base * .6, 90), width=1)
        d.line([tuple(o + p * sc) for p in mid_[2:-3]], fill=rgba(base * .7, 190), width=1)
    im = im.rotate(ang_bin * 360 / 24, resample=Image.BICUBIC, center=(S_, S_))
    STAMPS[key] = (im, S_)
    return STAMPS[key]


# ------------------------------------------------------------------------------------------------ bark strokes
BARK = {
    'gum': dict(base='#B9B2A2', dark='#6A645A', light='#E2DCCE', patch=['#8E897E', '#B07E50', '#CFC8B8', '#9C8E7A'], furrow=0.0),
    'oak': dict(base='#6E5C4A', dark='#3A2E24', light='#9A8670', patch=['#5A6A3A'], furrow=1.0),
    'sequoia': dict(base='#9A5434', dark='#5A2C1A', light='#C88058', patch=['#7A4028'], furrow=.8),
}[KIND]


def limb_seg(p0, p1, r0, r1, lit=1.0):
    """a tapered piece of limb, painted in strokes along it: lit side left, shaded side right"""
    a, b = np.array(scr(p0)), np.array(scr(p1))
    v = b - a; ln = np.hypot(*v)
    if ln < 1: return
    n = np.array([-v[1], v[0]]) / ln
    if n[0] > 0: n = -n                                  # n points to the lit (left) side
    base, dark, light = hexc(BARK['base']), hexc(BARK['dark']), hexc(BARK['light'])
    seed = int(abs(a[0] * 7 + a[1] * 13)) % 9999
    def f(d, img):
        rr = np.random.default_rng(seed)
        R0, R1 = r0 * K, r1 * K
        poly = [tuple(a + n * R0), tuple(b + n * R1), tuple(b - n * R1), tuple(a - n * R0)]
        d.polygon(poly, fill=rgba(base * .78 * lit))
        m = max(3, int(max(R0, R1) / (1.2 * SS)))
        for i in range(m):
            s = (i + .5) / m * 2 - 1                      # +1 lit edge .. -1 shaded edge
            sh = .55 + .55 * (s + 1) / 2
            col = mixc(dark, mixc(base, light, max(0, s) * .7), (s + 1) / 2 * .9 + .1) * lit
            col = col * rr.uniform(.92, 1.06)
            q0, q1 = a + n * R0 * s * .92, b + n * R1 * s * .92
            d.line([tuple(q0), tuple(q1)], fill=rgba(col, 235), width=max(1, int(max(R0, R1) * 2 / m * 1.1)))
        if BARK['furrow']:
            for _ in range(int(ln / (2.5 * SS) * BARK['furrow'])):
                t = rr.uniform(0, 1); s = rr.uniform(-.85, .85); Lf = rr.uniform(3, 8) * SS
                p = a + v * t + n * (R0 + (R1 - R0) * t) * s; e = v / ln * Lf
                d.line([tuple(p), tuple(p + e)], fill=rgba(dark * .9, 200), width=max(1, SS))
        else:
            for _ in range(int(ln / (6 * SS)) + 1):
                t = rr.uniform(0, 1); s = rr.uniform(-.7, .7); c = hexc(BARK['patch'][rr.integers(len(BARK['patch']))])
                p = a + v * t + n * (R0 + (R1 - R0) * t) * s; e = v / ln * rr.uniform(4, 10) * SS
                d.line([tuple(p), tuple(p + e)], fill=rgba(c * (.8 + .3 * (s + 1) / 2), 200), width=max(1, int(rr.uniform(1.5, 3.5) * SS)))
        d.line([tuple(a - n * R0), tuple(b - n * R1)], fill=rgba(dark * .7, 220), width=max(1, SS))
    item(depth((np.array(p0) + np.array(p1)) / 2), f)


def trunk(h, r_of, steps=26):
    ys = np.linspace(0, h, steps)
    for i in range(steps - 1):
        y0, y1 = ys[i], ys[i + 1]
        limb_seg((0, y0, 0), (0, y1 + .5, 0), r_of(y0), r_of(y1))
    # root flares
    for k in range(7):
        a = k / 7 * 2 * np.pi + .4
        p = np.array([np.cos(a), 0, np.sin(a)])
        limb_seg(p * r_of(0) * .6 + [0, 10, 0], p * r_of(0) * 1.7 + [0, -1, 0], r_of(0) * .32, r_of(0) * .08, lit=.95)


# ------------------------------------------------------------------------------------------------ skeleton and crown
def nz(v): v = np.asarray(v, float); return v / max(np.linalg.norm(v), 1e-9)


def grow(p0, d0, length, r0, depth_, sp, tips):
    pts = [np.array(p0, float)]; d = nz(d0)
    for i in range(5):
        d = nz(d + rng.normal(0, sp['wig'], 3) + [0, sp['up'], 0])
        if pts[-1][1] < sp.get('floor', 0): d = nz(d + [0, .35, 0])
        pts.append(pts[-1] + d * length / 5)
    rs = np.linspace(r0, r0 * sp['taper'], 6)
    for i in range(5): limb_seg(pts[i], pts[i + 1], rs[i], rs[i + 1])
    if depth_ == 0 or rs[-1] < .8:
        tips.append((pts[-1], d)); tips.append((pts[3], d)); return
    for k in range(sp['kids']):
        ang = 2 * np.pi * k / sp['kids'] + rng.uniform(-.6, .6)
        ax = nz(np.cross(d, [0, 1, 0]) if abs(d[1]) < .95 else [1, 0, 0]); bx = np.cross(d, ax)
        nd = nz(d * math.cos(sp['fork']) + math.sin(sp['fork']) * (math.cos(ang) * ax + math.sin(ang) * bx))
        grow(pts[-1] if k == 0 else pts[rng.integers(3, 5)], nd, length * sp['shrink'] * rng.uniform(.8, 1.2), rs[-1] * .85, depth_ - 1, sp, tips)


def crown(tips, sp, centre, avoid=None):
    pal = [hexc(c) for c in sp['pal']]
    C = np.array(centre, float)
    for (p, d) in tips:
        n = int(sp['leaves'] * rng.uniform(.45, 1.3))
        R = sp['cl'] * rng.uniform(.6, 1.3)
        g = rng.normal(0, 1, (n, 3)) * .55
        g[:, 1] = np.where(g[:, 1] < 0, g[:, 1] * .45, g[:, 1])          # the underside of a leaf mass is flatter than its top
        pts = p + g * np.array([R, R * sp['flat'], R]) + [0, sp['drop'] * R, 0]
        for q in pts:
            if avoid is not None and avoid(q): continue
            # light: the crown's own side toward the sun, the cluster's outside, a little noise
            outer = np.clip(np.linalg.norm((q - p) / [R, R * sp['flat'], R]) / 1.2, 0, 1)
            sunny = np.dot(nz((q - C) / [1, .8, 1]), L)
            own = np.dot(nz((q - p) / [R, R * sp['flat'], R] + 1e-6), L)
            v = .34 + .2 * sunny + .42 * own + .2 * (outer - .5) + (q[1] - C[1]) / 700 + rng.normal(0, .08)
            tone = int(np.clip(round(v * 7), 0, 7))
            if KIND == 'gum': ang = int(rng.normal(18, 2.2)) % 24          # gum leaves hang
            elif KIND == 'sequoia': ang = int(rng.choice([0, 12]) + rng.normal(0, 1.5)) % 24
            else: ang = rng.integers(0, 24)
            sb = rng.integers(0, 3)
            x, y = scr(q)
            def f(d, img, x=x, y=y, tone=tone, ang=ang, sb=sb):
                im, S_ = stamp(KIND, tone, ang, sb, pal)
                img.alpha_composite(im, (int(x - S_), int(y - S_)))
            item(depth(q), f)
            SHADOW.append(q)


SHADOW = []


def ground_shadow(img):
    """the crown's dappled shadow on the lawn, cast to the lower right"""
    lay = Image.new('L', (W, H), 0); d = ImageDraw.Draw(lay)
    for q in SHADOW[::2]:
        g = np.array(q) - GROUND_L * q[1]; x, y = scr(g)
        r = rng.uniform(2.5, 5.5) * K
        d.ellipse((x - r, y - r * .6, x + r, y + r * .6), fill=70)
    for yy in np.linspace(0, TRUNK_H, 30):
        g = np.array([0, yy, 0]) - GROUND_L * yy; x, y = scr(g); r = TRUNK_R(yy) * K
        d.ellipse((x - r, y - r * .5, x + r, y + r * .5), fill=120)
    lay = lay.filter(ImageFilter.GaussianBlur(2.2 * K))
    a = np.asarray(lay, np.float32) / 255
    a = np.clip(a * 1.6, 0, .42)
    sh = np.zeros((H, W, 4), np.uint8); sh[..., :3] = (28, 52, 16); sh[..., 3] = (a * 255).astype(np.uint8)
    img.alpha_composite(Image.fromarray(sh, 'RGBA'))


# ------------------------------------------------------------------------------------------------ painted carpentry
def face(P, col, planks='u', pw=3.2, kind='plank', seed=0):
    """a flat face P = 4 corners (3D, in order), painted: shade by facing, boards with joints and tint"""
    P = [np.array(p, float) for p in P]
    nrm = nz(np.cross(P[1] - P[0], P[3] - P[0]))
    if np.dot(nrm, -VIEW) < 0: nrm = -nrm
    sh = .62 + .48 * max(0, float(np.dot(nrm, L)))
    base = hexc(col) * sh
    def f(d, img):
        rr = np.random.default_rng(seed + 11)
        q = [scr(p) for p in P]
        d.polygon(q, fill=rgba(base))
        U, V = (P[1] - P[0], P[3] - P[0]) if planks == 'u' else (P[3] - P[0], P[1] - P[0])
        n = max(1, int(np.linalg.norm(V) / pw))
        for i in range(n):
            t0, t1 = i / n, (i + 1) / n
            c = base * rr.uniform(.88, 1.1)
            quad = [P[0] + V * t0, P[0] + V * t0 + U, P[0] + V * t1 + U, P[0] + V * t1]
            d.polygon([scr(x) for x in quad], fill=rgba(c))
            if kind == 'shingle':
                for j in range(int(np.linalg.norm(U) / 3.6) + 1):
                    s = (j + .5 * (i % 2)) / max(1, np.linalg.norm(U) / 3.6)
                    a_, b_ = P[0] + V * t0 + U * min(s, 1), P[0] + V * t1 + U * min(s, 1)
                    d.line([scr(a_), scr(b_)], fill=rgba(c * .62, 200), width=1)
                d.line([scr(P[0] + V * t0), scr(P[0] + V * t0 + U)], fill=rgba(c * .55, 230), width=max(1, SS))
            else:
                d.line([scr(P[0] + V * t0), scr(P[0] + V * t0 + U)], fill=rgba(c * .6, 210), width=1)
                for _ in range(2):
                    s = rr.uniform(.1, .9); a_ = P[0] + V * (t0 + (t1 - t0) * rr.uniform(.3, .7)) + U * s
                    d.line([scr(a_), scr(a_ + U * rr.uniform(.05, .2))], fill=rgba(c * .8, 160), width=1)
        d.line(q + [q[0]], fill=rgba(hexc('#2A1C10'), 150), width=max(1, SS // 2 + 1))
    item(depth(sum(P) / 4) - .01, f)


def box(x, y, z, w, h, dz, col, top=None, planks='u', pw=3.2, seed=0):
    face([(x, y, z), (x + w, y, z), (x + w, y + h, z), (x, y + h, z)], col, planks, pw, seed=seed)
    face([(x + w, y, z), (x + w, y, z + dz), (x + w, y + h, z + dz), (x + w, y + h, z)], col, planks, pw, seed=seed + 1)
    face([(x, y + h, z), (x + w, y + h, z), (x + w, y + h, z + dz), (x, y + h, z + dz)], top or col, 'v' if planks == 'u' else 'u', pw, seed=seed + 2)


def post(p0, p1, r, col='#6E5236'):
    limb_like(p0, p1, r, col)


def limb_like(p0, p1, r, col):
    a, b = np.array(scr(p0)), np.array(scr(p1)); v = b - a; ln = np.hypot(*v)
    if ln < .5: return
    n = np.array([-v[1], v[0]]) / ln
    if n[0] > 0: n = -n
    c = hexc(col)
    def f(d, img):
        R = max(r * K, 1.2)
        d.polygon([tuple(a + n * R), tuple(b + n * R), tuple(b - n * R), tuple(a - n * R)], fill=rgba(c * .8))
        d.line([tuple(a + n * R * .45), tuple(b + n * R * .45)], fill=rgba(c * 1.15), width=max(1, int(R * .7)))
        d.line([tuple(a - n * R * .7), tuple(b - n * R * .7)], fill=rgba(c * .55), width=max(1, int(R * .5)))
    item(depth((np.array(p0) + np.array(p1)) / 2), f)


def rope(p0, p1, r=.45, col='#B89A68'):
    limb_like(p0, p1, r, col)


def curve_rope(pts, r=.45, col='#B89A68'):
    for a, b in zip(pts[:-1], pts[1:]): rope(a, b, r, col)


def gable(cx, cz, w, dz, y0, ridge, col, wallcol, over=3.0):
    x0, x1 = cx - w / 2 - over, cx + w / 2 + over
    face([(x0, y0 - over * .5, cz - dz / 2 - over), (x1, y0 - over * .5, cz - dz / 2 - over), (x1, ridge, cz), (x0, ridge, cz)], col, 'v', 3.0, 'shingle', 5)
    face([(x0, ridge, cz), (x1, ridge, cz), (x1, y0 - over * .5, cz + dz / 2 + over), (x0, y0 - over * .5, cz + dz / 2 + over)], col, 'v', 3.0, 'shingle', 6)
    tri([(x1 - over, y0, cz - dz / 2), (x1 - over, y0, cz + dz / 2), (x1 - over, ridge - 1, cz)], wallcol)


def tri(P, col, alpha=255, edge=True):
    P = [np.array(p, float) for p in P]
    nrm = nz(np.cross(P[1] - P[0], P[2] - P[0]))
    if np.dot(nrm, -VIEW) < 0: nrm = -nrm
    c = hexc(col) * (.62 + .48 * max(0, float(np.dot(nrm, L))))
    def f(d, img):
        q = [scr(p) for p in P]
        d.polygon(q, fill=rgba(c, alpha))
        if edge: d.line(q + [q[0]], fill=rgba(hexc('#2A1C10'), 140), width=max(1, SS // 2 + 1))
    item(depth(sum(P) / 3), f)


def openings(cx, y, z, w, h):
    """a door and a window painted on a front wall (z = the wall's plane)"""
    for (u0, v0, u1, v1, c) in ((w / 2 - 4.5, 0, w / 2 + 4.5, h * .74, '#2E2218'), (w * .72, h * .42, w * .72 + 7, h * .8, '#2B3A3E')):
        P = [(cx - w / 2 + u0, y + v0, z - .2), (cx - w / 2 + u1, y + v0, z - .2), (cx - w / 2 + u1, y + v1, z - .2), (cx - w / 2 + u0, y + v1, z - .2)]
        def f(d, img, P=P, c=c):
            q = [scr(p) for p in P]; d.polygon(q, fill=rgba(hexc(c))); d.line(q + [q[0]], fill=rgba(hexc('#D8D0BE')), width=max(1, SS))
        item(depth(sum(np.array(P)) / 4) - .05, f)


def cabin(cx, y, cz, w, dz, h, wall, roof):
    box(cx - w / 2, y, cz - dz / 2, w, h, dz, wall, planks='v', pw=3.0, seed=21)
    openings(cx, y, cz - dz / 2, w, h)
    gable(cx, cz, w, dz, y + h, y + h + dz * .55, roof, wall)


def deck(x0, x1, z0, z1, y, col='#9C7A52'):
    box(x0, y - 2.4, z0, x1 - x0, 2.4, z1 - z0, '#7E5E40', top=col, planks='u', pw=2.8, seed=31)


def rail(p0, p1, y, h=10, col='#7A5A3C'):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    n = max(2, int(np.linalg.norm(p1 - p0) / 6) + 1)
    for t in np.linspace(0, 1, n):
        p = p0 + (p1 - p0) * t; post((p[0], y, p[1]), (p[0], y + h, p[1]), .5, col)
    post((p0[0], y + h, p0[1]), (p1[0], y + h, p1[1]), .75, col)


def ring_deck(r_in, r_out, y, col='#9C7A52'):
    n = 28
    for i in range(n):
        a0, a1 = 2 * np.pi * i / n, 2 * np.pi * (i + 1) / n
        P = [(r_in * np.cos(a0), y, r_in * np.sin(a0)), (r_out * np.cos(a0), y, r_out * np.sin(a0)), (r_out * np.cos(a1), y, r_out * np.sin(a1)), (r_in * np.cos(a1), y, r_in * np.sin(a1))]
        face(P, col, 'u', 30, seed=40 + i)
        face([(r_out * np.cos(a0), y - 2.4, r_out * np.sin(a0)), (r_out * np.cos(a1), y - 2.4, r_out * np.sin(a1)), (r_out * np.cos(a1), y, r_out * np.sin(a1)), (r_out * np.cos(a0), y, r_out * np.sin(a0))], '#7E5E40', 'u', 9, seed=70 + i)
        post(((r_out - 1) * np.cos(a0), y, (r_out - 1) * np.sin(a0)), ((r_out - 1) * np.cos(a0), y + 10, (r_out - 1) * np.sin(a0)), .5, '#7A5A3C')
        post(((r_out - 1) * np.cos(a0), y + 10, (r_out - 1) * np.sin(a0)), ((r_out - 1) * np.cos(a1), y + 10, (r_out - 1) * np.sin(a1)), .75, '#7A5A3C')


def ladder(p0, p1, y0, y1, col='#7A5A3C', rung=4.6, r=.6):
    for (x, z) in (p0, p1): post((x, y0, z), (x, y1, z), r, col)
    for yy in np.arange(y0 + 3, y1, rung): post((p0[0], yy, p0[1]), (p1[0], yy, p1[1]), r * .75, col)


def stair_spiral(R0, R1, y0, y1, turns, a0, col='#9C7A52'):
    n = int((y1 - y0) / 4.3)
    for i in range(n):
        t = (i + .5) / n; a = a0 + t * turns * 2 * np.pi; y = y0 + (y1 - y0) * t; da = 3.6 / ((R0 + R1) / 2)
        P = [(R0 * np.cos(a - da), y, R0 * np.sin(a - da)), (R1 * np.cos(a - da), y, R1 * np.sin(a - da)), (R1 * np.cos(a + da), y, R1 * np.sin(a + da)), (R0 * np.cos(a + da), y, R0 * np.sin(a + da))]
        face(P, col, 'u', 30, seed=100 + i)
        if i % 2 == 0: post((R1 * np.cos(a), y, R1 * np.sin(a)), (R1 * np.cos(a), y + 10, R1 * np.sin(a)), .45, '#7A5A3C')
    hel = [(R1 * np.cos(a0 + t * turns * 2 * np.pi), y0 + (y1 - y0) * t + 10, R1 * np.sin(a0 + t * turns * 2 * np.pi)) for t in np.linspace(0, 1, 60)]
    curve_rope(hel, .7, '#7A5A3C')


def plank_swing(top, seat=13):
    x, y, z = top
    for dz in (-4.5, 4.5): rope((x, y, z + dz), (x, seat, z + dz))
    box(x - 6.5, seat - 1.6, z - 5.5, 13, 1.6, 11, '#8C6A44', seed=50)


def nest_swing(top, seat=14, R=13):
    x, y, z = top
    for a in (.4, 2.0, 3.6, 5.2): rope((x, y, z), (x + R * np.cos(a), seat, z + R * np.sin(a)), .4, '#C9B08A')
    ring = [(x + R * np.cos(a), seat, z + R * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 40)]
    curve_rope(ring, 1.6, '#C8402E')
    for k in np.linspace(-R + 2, R - 2, 8):
        hw = math.sqrt(max(R * R - k * k, 0)) - 1
        rope((x + k, seat - .3, z - hw), (x + k, seat - .3, z + hw), .25, '#D9C9A0'); rope((x - hw, seat - .3, z + k), (x + hw, seat - .3, z + k), .25, '#D9C9A0')


def net(P, cell=3.4, col='#C9B08A'):
    P = [np.array(p, float) for p in P]; U, V = P[1] - P[0], P[3] - P[0]
    nu, nv = int(np.linalg.norm(U) / cell), int(np.linalg.norm(V) / cell)
    for i in range(nu + 1): rope(P[0] + U * i / nu, P[0] + U * i / nu + V, .3, col)
    for j in range(nv + 1): rope(P[0] + V * j / nv, P[0] + V * j / nv + U, .3, col)


def catenary(p0, p1, sag, n=24):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    return [p0 + (p1 - p0) * t - np.array([0, sag * 4 * t * (1 - t), 0]) for t in np.linspace(0, 1, n)]


# ------------------------------------------------------------------------------------------------ the three trees
if KIND == 'gum':
    # River red gum: a short, massive, leaning trunk, crooked limbs spreading wide, an open crown of drooping olive leaves
    TRUNK_H, TRUNK_R = 70, (lambda y: 26 * (1 - .28 * y / 70) * (1 + .55 * math.exp(-y / 9)))
    trunk(TRUNK_H, TRUNK_R)
    sp = dict(up=.11, wig=.22, taper=.5, kids=3, fork=.6, shrink=.64, cl=30, leaves=520, flat=.62, drop=-.05, floor=135,
              pal=['#202C1A', '#5E7644', '#A2B474'])
    tips = []
    for k, (a, el, ln) in enumerate([(.3, .95, 140), (1.6, .7, 115), (2.9, .95, 145), (4.1, .65, 105), (5.2, .85, 125)]):
        d = [math.cos(a) * math.sin(el), math.cos(el), math.sin(a) * math.sin(el)]
        grow((0, TRUNK_H - 6, 0), d, ln, 11 if k != 3 else 9, 2, sp, tips)
    crown(tips, sp, (0, 220, 30), avoid=lambda q: q[1] < 160 and q[2] < -20)
    # the house: two open platforms joined by a net bridge, a shade sail, a climbing net; a nest swing, a hammock
    deck(-80, -30, -54, -18, 62)
    for (x, z) in ((-78, -52), (-32, -52), (-78, -20)): post((x, 0, z), (x, 60, z), 1.5)
    rail((-80, -54), (-30, -54), 62)
    deck(22, 74, -58, -18, 92)
    for (x, z) in ((24, -56), (72, -56), (72, -20)): post((x, 0, z), (x, 90, z), 1.6)
    rail((22, -58), (74, -58), 92); rail((74, -58), (74, -18), 92)
    for (x, z) in ((22, -58), (74, -18), (74, -58)): post((x, 92, z), (x, 128, z), 1.0)
    tri([(22, 126, -58), (74, 122, -18), (74, 132, -58)], '#E9662A', edge=True)
    for z_ in (-40, -32): curve_rope(catenary((-30, 62, z_), (22, 92, z_), 5), .45)
    for t in np.linspace(.05, .95, 12):
        a_, b_ = catenary((-30, 62, -40), (22, 92, -40), 5), catenary((-30, 62, -32), (22, 92, -32), 5)
        i = int(t * 23); post(a_[i], b_[i], .9, '#9C7A52')
    net([(-62, 62, -54), (-46, 62, -54), (-46, 0, -96), (-62, 0, -96)])
    nest_swing((-120, 108, -6))
    curve_rope([(-125, 108, -6) + np.array([0, 0, 0]), (-120, 14, -6)], .1)
    hm = catenary((-150, 40, 34), (-196, 40, 28), 10, 16)
    for i in range(len(hm) - 1):
        a_, b_ = hm[i], hm[i + 1]
        face([a_ + [0, 0, -3], b_ + [0, 0, -3], b_ + [0, 0, 3], a_ + [0, 0, 3]], '#3E78B8', 'u', 2.5, seed=80 + i)
    post((-196, 0, 28), (-196, 48, 28), 1.6)
    swing_limb = [(-6, 104, 0), (-60, 112, -4), (-130, 110, -8), (-170, 116, -6)]
    for a_, b_ in zip(swing_limb[:-1], swing_limb[1:]): limb_seg(a_, b_, 7, 4.5)
    rope((-120, 110, -6), (-120, 108, -6))
elif KIND == 'oak':
    TRUNK_H, TRUNK_R = 95, (lambda y: 31 * (1 - .22 * y / 95) * (1 + .5 * math.exp(-y / 11)))
    trunk(TRUNK_H, TRUNK_R)
    sp = dict(up=.1, wig=.16, taper=.55, kids=3, fork=.6, shrink=.56, cl=34, leaves=700, flat=.62, drop=.05, floor=140,
              pal=['#1E3216', '#507430', '#A2C05A'])
    tips = []
    for k in range(6):
        a = k / 6 * 2 * np.pi + .4; el = rng.uniform(.9, 1.25)
        grow((0, TRUNK_H - 8, 0), [math.cos(a) * math.sin(el), math.cos(el), math.sin(a) * math.sin(el)], rng.uniform(105, 130), 12, 2, sp, tips)
    crown(tips, sp, (0, 220, 20), avoid=lambda q: q[1] < 160 and q[2] < -25)
    # the house: a deck all round the trunk, a cabin on it, a stair winding up the trunk; two swings on a low limb
    ring_deck(24, 58, 92)
    for a in np.linspace(0, 2 * np.pi, 7)[:-1]: post((26 * np.cos(a), 58, 26 * np.sin(a)), (54 * np.cos(a), 90, 54 * np.sin(a)), 1.4)
    cabin(-8, 92, -40, 48, 28, 30, '#9A7048', '#A04A38')
    stair_spiral(32, 46, 2, 90, .8, np.pi * .3)
    lb = [(20, 112, -4), (80, 120, -10), (150, 118, -18), (196, 124, -20)]
    for a_, b_ in zip(lb[:-1], lb[1:]): limb_seg(a_, b_, 9, 5)
    plank_swing((125, 118, -14)); plank_swing((165, 119, -18))
else:
    TRUNK_H, TRUNK_R = 430, (lambda y: (42 - 34 * min(1, y / 430)) * (1 + .5 * math.exp(-y / 16)))
    trunk(TRUNK_H, TRUNK_R, steps=60)
    pal = ['#18301E', '#36593A', '#7E9C5E']
    tips = []
    for y in np.arange(200, 425, 13):
        t = (y - 200) / 225
        for k in range(4):
            a = rng.uniform(0, 2 * np.pi); ln = 62 * math.sin(math.pi * (.25 + .75 * (1 - t))) + 18
            p0 = np.array([0, y, 0.0]); d = nz([math.cos(a), -.25 + .25 * t, math.sin(a)])
            p1 = p0 + d * ln
            if p1[2] < -10 and y < 230: continue
            limb_seg(p0, p1, 3.5 * (1 - t) + 1.4, .8)
            for s in (.6, 1.0): tips.append((p0 + (p1 - p0) * s + [0, 3, 0], d))
    sp = dict(cl=21, leaves=150, flat=.6, drop=.1, pal=pal)
    crown(tips, sp, (0, 300, 0))
    # the house: a lookout ring and cabin high on the trunk, a long spiral stair, a fire pole; a Tarzan rope swing
    ring_deck(30, 60, 168)
    for a in np.linspace(0, 2 * np.pi, 7)[:-1]: post((32 * np.cos(a), 134, 32 * np.sin(a)), (56 * np.cos(a), 166, 56 * np.sin(a)), 1.4)
    cabin(-10, 168, -46, 40, 24, 26, '#B08458', '#3E5F45')
    stair_spiral(42, 56, 2, 166, 1.6, np.pi * .25)
    post((58, 0, -42), (58, 168, -42), .8, '#9A9EA2')
    limb_seg((-30, 226, -8), (-96, 222, -16), 6, 3.5)
    rope((-92, 222, -16), (-92, 18, -16), .7)
    for yy in np.arange(30, 210, 22): limb_like((-92, yy, -16), (-92, yy + 2.2, -16), 1.6, '#B89A68')
    box(-98, 14, -21, 12, 2, 10, '#C8402E', seed=90)

img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
ground_shadow(img)
d = ImageDraw.Draw(img, 'RGBA')
ITEMS.sort(key=lambda t: -t[0])
for _, f in ITEMS: f(d, img)
# grass tufts round the foot of the trunk
for _ in range(160):
    a = rng.uniform(0, 2 * np.pi); r = TRUNK_R(0) * rng.uniform(1.0, 1.9)
    x, y = scr((r * math.cos(a), 0, r * math.sin(a)))
    if math.sin(a) > 0.2: continue
    c = hexc('#5E8A32') * rng.uniform(.75, 1.2)
    for k in range(3):
        ang = math.radians(-90 + rng.uniform(-35, 35)); Lb = rng.uniform(3, 7) * K
        d.line([(x, y), (x + math.cos(ang) * Lb, y + math.sin(ang) * Lb)], fill=rgba(c), width=max(1, SS))
out = img.resize((W // SS, H // SS), Image.LANCZOS)
out.save(OUT)
json.dump({'anchor': [-X0 * PPU, -Y0 * PPU], 'ppu': PPU, 'size': out.size, 'items': len(ITEMS)}, open(OUT[:-4] + '.json', 'w'))
print(OUT, out.size, len(ITEMS), 'items')
