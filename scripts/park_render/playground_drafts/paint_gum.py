"""Park Nova, Adventure Playground: the river red gum at its heart, painted (no 3D rendering). python paint_gum.py OUT.png
Trunk, limbs and roots are painted per pixel as round volumes along their centre lines (bark texture laid along them,
light from the upper left, shade in the forks, the crown's dapples on the wood); the leaves are painted stamps hanging in
clusters from thin twigs; the bush cabin is painted face by face (an oblique view maps a flat face affinely, so every
board is placed exactly). Map units; the park's view: sx = x + .46 z, sy = -y - .30 z. OUT.json: anchor (the trunk's
foot), ppu, and 'koala': the forks kept clear for koalas (map units relative to the anchor)."""
import sys, json, math, numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = sys.argv[1]
PPU, SS = 3, 2
K = PPU * SS
X0, X1, Y0, Y1 = -300, 430, -470, 110
W, H = int((X1 - X0) * K), int((Y1 - Y0) * K)
rng = np.random.default_rng(21)
L = np.array([-.52, .74, -.50]); L /= np.linalg.norm(L)
VIEW = np.array([-.46, -.30, 1.0]); VT = -VIEW / np.linalg.norm(VIEW)
SUN, AMB = np.array([1.0, .95, .84]), np.array([.50, .54, .60])


def nz(v): v = np.asarray(v, float); return v / max(np.linalg.norm(v), 1e-9)
def scr(p): p = np.asarray(p, float); return np.stack([(p[..., 0] + .46 * p[..., 2] - X0) * K, (-p[..., 1] - .30 * p[..., 2] - Y0) * K], -1)
def depth(p): return float(np.asarray(p, float) @ VIEW)
def hexc(h): h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


# ------------------------------------------------------------------------------------------------ noise tiles
def tile_noise(n=512, cell=32, oct_=4, seed=0):
    r = np.random.default_rng(seed); out = np.zeros((n, n), np.float32); amp, tot = 1, 0
    for o in range(oct_):
        c = max(2, cell // 2 ** o); g = r.random((n // c + 1, n // c + 1)).astype(np.float32)
        g[-1, :] = g[0, :]; g[:, -1] = g[:, 0]
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((n + c, n + c), Image.BICUBIC).crop((0, 0, n, n))
        out += amp * np.asarray(im, np.float32) / 255; tot += amp; amp *= .55
    out /= tot; lo, hi = np.percentile(out, [1, 99]); return np.clip((out - lo) / (hi - lo), 0, 1)


NT = [tile_noise(512, c, 4, s) for c, s in ((128, 1), (48, 2), (16, 3), (6, 4))]
def nse(u, v, i, su=1.0, sv=1.0):
    """tiled noise i (0 = broad .. 3 = fine) sampled at (u, v) units, scaled per axis"""
    a = NT[i]; n = a.shape[0]
    return a[(np.asarray(v) * sv * 4).astype(np.int64) % n, (np.asarray(u) * su * 4).astype(np.int64) % n]


# ------------------------------------------------------------------------------------------------ canvas and layers
CAN = np.zeros((H, W, 4), np.float32)          # premultiplied RGBA
def over(x0, y0, rgb, a):
    """composite a block (rgb straight, a 0..1) with its top-left at pixel (x0, y0)"""
    h, w = a.shape; xa, ya = max(0, x0), max(0, y0); xb, yb = min(W, x0 + w), min(H, y0 + h)
    if xb <= xa or yb <= ya: return
    sa = a[ya - y0:yb - y0, xa - x0:xb - x0, None]; sr = rgb[ya - y0:yb - y0, xa - x0:xb - x0]
    dst = CAN[ya:yb, xa:xb]
    dst[..., :3] = sr * sa + dst[..., :3] * (1 - sa); dst[..., 3:] = sa + dst[..., 3:] * (1 - sa)


ITEMS = []
def item(dep, f): ITEMS.append((dep, f))


# ------------------------------------------------------------------------------------------------ bark
GUM = dict(cream=hexc('#E2D6BE'), grey=hexc('#ADA698'), dkgrey=hexc('#857E70'), salmon=hexc('#D4A286'), ochre=hexc('#BE7E46'),
           olive=hexc('#9C9878'), rough=hexc('#6E6254'), rough_d=hexc('#463C32'))


def bark(u, v, y, r):
    """river red gum bark at (u around, v along) units; y = height above ground (rough, flaky bark low on the trunk)"""
    p1 = nse(u, v, 0, 1.6, .45); p2 = nse(u + 31, v, 1, 1.4, .35); p3 = nse(u, v, 2, 1.2, .25); f = nse(u, v, 3, 1.0, .15)
    c = GUM['cream'][None, None] * np.ones(u.shape + (3,))
    c = np.where((p1 < .42)[..., None], GUM['grey'], c)
    c = np.where((p1 < .25)[..., None], GUM['dkgrey'], c)
    c = np.where((p2 > .62)[..., None], GUM['salmon'], c)
    c = np.where(((p2 > .82) & (p3 > .55))[..., None], GUM['ochre'], c)
    c = np.where(((p1 > .72) & (p3 < .35))[..., None], GUM['olive'], c)
    # soft edges between the patches, fine streaks along the grain
    c = c * (.88 + .18 * p3[..., None]) * (.95 + .1 * f[..., None])
    streak = np.clip((nse(u * 1.0, v, 3, 3.0, .05) - .78) * 5, 0, 1)                 # fine dark lines along the grain
    crease = np.clip(1 - v / 16, 0, 1) * np.clip((np.abs(np.sin(v * 1.1 + 3 * nse(u, v, 1, .8, .3))) - .86) * 8, 0, 1)
    c = c * (1 - .35 * crease[..., None])                                             # wrinkles where a limb leaves the trunk
    c = c * (1 - .28 * streak[..., None])
    edge = np.clip(1 - np.abs(p1 - .42) * 22, 0, 1) + np.clip(1 - np.abs(p2 - .7) * 22, 0, 1)   # the curled edges of the shed patches
    c = c * (1 - .22 * np.clip(edge, 0, 1)[..., None])
    rough = np.clip((20 + 12 * (nse(u, 0 * v, 1, 2.0, 1) - .5) - y) / 9, 0, 1) * .85
    if rough.max() > 0:
        fl = nse(u, v, 2, 2.6, .5); cr = np.abs(np.sin(u * 1.3 + 6 * nse(u, v, 1, .6, .2)))
        rc = GUM['rough'][None, None] * (.85 + .4 * fl[..., None]) * 1.15; rc = np.where((cr < .14)[..., None], GUM['rough_d'] * 1.2, rc)
        c = c * (1 - rough[..., None]) + rc * rough[..., None]
    return c


def limb(path, radii, pid, kind='limb', fade_end=False, cap0=False, cap1=True):
    """paint a limb: path = 3D centre points (dense), radii per point (map units)"""
    P = np.asarray(path, float); R = np.asarray(radii, float); S2 = scr(P)
    seglen = np.linalg.norm(np.diff(P, axis=0), axis=1); vlen = np.concatenate([[0], np.cumsum(seglen)])
    pad = R.max() * K + 3
    x0, y0 = int(S2[:, 0].min() - pad), int(S2[:, 1].min() - pad); x1, y1 = int(S2[:, 0].max() + pad), int(S2[:, 1].max() + pad)
    def f():
        h, w = y1 - y0, x1 - x0
        if h <= 0 or w <= 0: return
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32) + .5
        best = np.full((h, w), 9e9, np.float32); s_ = np.zeros((h, w), np.float32); vv = np.zeros((h, w), np.float32)
        rr = np.zeros((h, w), np.float32); yw = np.zeros((h, w), np.float32); nx_ = np.zeros((h, w), np.float32); ny_ = np.zeros((h, w), np.float32)
        for i in range(len(P) - 1):
            a, b = S2[i], S2[i + 1]; d = b - a; l2 = max(d @ d, 1e-6)
            traw = ((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / l2; t = np.clip(traw, 0, 1)
            px, py = a[0] + t * d[0], a[1] + t * d[1]; r = (R[i] + (R[i + 1] - R[i]) * t) * K
            dx, dy = xx - px, yy - py; dist = np.hypot(dx, dy) / np.maximum(r, 1e-3)
            if i == 0 and not cap0: dist = np.where(traw < 0, 9e9, dist)
            if i == len(P) - 2 and not cap1: dist = np.where(traw > 1, 9e9, dist)
            m = dist < best
            if not m.any(): continue
            ln = math.sqrt(l2); n2 = np.array([-d[1], d[0]]) / ln
            sgn = np.sign(dx * n2[0] + dy * n2[1])
            best = np.where(m, dist, best); s_ = np.where(m, sgn * dist, s_); vv = np.where(m, vlen[i] + t * seglen[i], vv)
            rr = np.where(m, r / K, rr); yw = np.where(m, P[i][1] + (P[i + 1][1] - P[i][1]) * t, yw)
            nx_ = np.where(m, n2[0], nx_); ny_ = np.where(m, n2[1], ny_)
        # nothing beyond the limb's open ends (no round cap where it grows out of the trunk or meets the ground)
        if not cap0:
            d0 = S2[1] - S2[0]; best = np.where((xx - S2[0][0]) * d0[0] + (yy - S2[0][1]) * d0[1] < 0, 9e9, best)
        if not cap1:
            d1 = S2[-1] - S2[-2]; best = np.where((xx - S2[-1][0]) * d1[0] + (yy - S2[-1][1]) * d1[1] > 0, 9e9, best)
        inside = best < 1.0
        if not inside.any(): return
        s = np.clip(s_, -1, 1)
        # the screen normal -> a world direction, the round of the limb toward the viewer
        Nw = np.stack([nx_, -ny_, np.zeros_like(nx_)], -1); Nw /= np.maximum(np.linalg.norm(Nw, axis=-1, keepdims=True), 1e-6)
        nrm = Nw * s[..., None] + VT[None, None] * np.sqrt(np.clip(1 - s * s, 0, 1))[..., None]
        dif = np.clip(nrm @ L, 0, 1)
        u = np.arcsin(s) * rr + pid * 37.0
        col = bark(u, vv, yw, rr)
        # the crown's dapples on the wood (high up only) and shade low in the forks
        dap = np.clip((nse(xx / K, yy / K, 1, 1.0, 1.0) - .45) * 3, 0, 1) * np.clip((yw - 70) / 40, 0, 1)
        lit = dif * (1 - .7 * dap)
        shade = AMB[None, None] * (.66 + .22 * np.sqrt(np.clip(1 - s * s, 0, 1)))[..., None] + SUN[None, None] * (lit * .62)[..., None]
        rgb = col * shade
        rgb = rgb * (1 - .22 * np.clip(np.abs(s) - .78, 0, 1)[..., None] / .22)                   # the dark rim of a round limb
        a = np.clip((1 - best) * rr * K / 1.2, 0, 1)
        if fade_end:
            a = a * np.clip((vlen[-1] - vv) / (vlen[-1] * .4), 0, 1) ** .7
        if kind == 'root':
            rgb = rgb * (1 - .12 * np.clip((s + .2), 0, 1)[..., None])
        a = np.where(inside, a, 0)
        over(x0, y0, rgb.astype(np.float32), a.astype(np.float32))
    item(depth(P.mean(0)) + (6 if kind == 'root' else 0), f)


def spline(ctrl, n=40):
    """a smooth curve through control points (Catmull-Rom)"""
    C = np.asarray(ctrl, float); C = np.vstack([C[0] * 2 - C[1], C, C[-1] * 2 - C[-2]]); out = []
    for i in range(1, len(C) - 2):
        p0, p1, p2, p3 = C[i - 1], C[i], C[i + 1], C[i + 2]
        for t in np.linspace(0, 1, n // (len(C) - 3) + 2)[:-1]:
            out.append(.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(C[-2]); return np.array(out)


def taper(n, r0, r1, k=1.0): t = np.linspace(0, 1, n); return r0 + (r1 - r0) * t ** k


# ------------------------------------------------------------------------------------------------ leaves
LEAF = {}
PAL = [hexc(c) for c in ('#0E2409', '#1C4A14', '#2F7020', '#4E9A2C', '#8CC64E')]       # deep shade .. sunlit tip


def leaf_stamp(tone, ang, sz):
    key = (tone, ang, sz)
    if key in LEAF: return LEAF[key]
    Lp = (10, 12.5, 15)[sz] * SS; S_ = int(Lp * 1.3) + 3
    im = Image.new('RGBA', (2 * S_, 2 * S_), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    tt = tone / 9 * (len(PAL) - 1); i = min(int(tt), len(PAL) - 2); f = tt - i
    base = PAL[i] + (PAL[i + 1] - PAL[i]) * f
    t = np.linspace(0, 1, 22); w = .14 * np.sin(np.pi * t) ** .7 * (1 - .3 * t); c = .13 * np.sin(np.pi * t * .9)
    o = np.array([S_, S_])
    up = [tuple(o + np.array([x, y]) * Lp) for x, y in zip(t, c + w)]; mid = [tuple(o + np.array([x, y]) * Lp) for x, y in zip(t, c)]
    dn = [tuple(o + np.array([x, y]) * Lp) for x, y in zip(t, c - w)]
    C = lambda v, a=255: tuple(int(x) for x in np.clip(v * 255, 0, 255)) + (a,)
    d.polygon(up + mid[::-1], fill=C(base * 1.08 + .015)); d.polygon(mid + dn[::-1], fill=C(base * .78))
    d.line(up, fill=C(np.clip(base * 1.35 + .05, 0, 1), 140), width=1)                      # a glossy lit edge
    d.line(mid[2:-4], fill=C(base * 1.25, 120), width=1)
    d.line([tuple(o), tuple(o - np.array([3, 1]) * SS)], fill=C(hexc('#7A4A2A'), 220), width=1)   # the stalk
    im = im.rotate(ang * 15, resample=Image.BICUBIC, center=(S_, S_))
    LEAF[key] = (np.asarray(im, np.float32) / 255, S_); return LEAF[key]


def put_stamp(x, y, arr, S_):
    a = arr[..., 3]; over(int(x - S_), int(y - S_), arr[..., :3], a)


SHADOW = []
def cluster(p, d, R, n, avoid=()):
    """a hanging cluster of gum leaves on a few thin twigs from point p"""
    p = np.asarray(p, float)
    tips = [p + nz(d + rng.normal(0, .5, 3) + [0, -.3, 0]) * R * rng.uniform(.5, .9) for _ in range(rng.integers(3, 6))]
    for tp in tips: twig(p, tp)
    g = rng.normal(0, 1, (n, 3)) * .5; g[:, 1] = np.where(g[:, 1] > 0, g[:, 1] * 1.0, g[:, 1] * .55)
    pts = p + g * np.array([R, R * .7, R]) + [0, -.1 * R, 0]
    for q in pts:
        if any(np.linalg.norm(q - np.array(c)) < r and depth(q) < depth(c) + 25 for c, r in avoid): continue
        own = np.dot(nz((q - p) / [R, R * .7, R] + 1e-6), L); out_ = np.clip(np.linalg.norm((q - p) / [R, R * .7, R]) / 1.1, 0, 1)
        v = .36 + .40 * own + .2 * (out_ - .5) + (q[1] - 200) / 700 + rng.normal(0, .08)
        tone = int(np.clip(round(v * 9), 0, 9)); ang = int(round(rng.normal(5, 2.2))) % 24; sz = rng.integers(0, 3)
        x, y = scr(q)
        item(depth(q), lambda x=x, y=y, tone=tone, ang=ang, sz=sz: put_stamp(x, y, *leaf_stamp(tone, ang, sz)))
        SHADOW.append(q)


def twig(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float); m = (a + b) / 2 + [0, 2, 0]
    pts = spline([a, m, b], 8); P = scr(pts)
    def f():
        im = Image.new('RGBA', (W, 0 + 1), (0, 0, 0, 0))
    def g():
        x0, y0 = int(P[:, 0].min() - 3), int(P[:, 1].min() - 3); w, h = int(P[:, 0].max() - x0 + 4), int(P[:, 1].max() - y0 + 4)
        im = Image.new('RGBA', (max(w, 1), max(h, 1)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.line([tuple(q - [x0, y0]) for q in P], fill=(112, 70, 46, 255), width=max(1, int(.5 * K)))
        arr = np.asarray(im, np.float32) / 255; over(x0, y0, arr[..., :3], arr[..., 3])
    item(depth((a + b) / 2) + .5, g)


# ------------------------------------------------------------------------------------------------ painted carpentry (faces)
def planks_tex(u, v, base, pw=3.2, along='v', seed=0, nails=True):
    a, b = (u, v) if along == 'v' else (v, u)
    k = np.floor(a / pw); fa = a - k * pw
    tint = .86 + .22 * nse(k * 13.1 + seed, k * 7.3, 0, 1, 1)[..., None] if np.ndim(k) else 1
    gr = nse(a * 3 + k * 9, b, 3, 2.5, .12)[..., None]; st = nse(a + k * 5, b, 2, 1.5, .2)[..., None]
    c = base[None, None] * tint * (.88 + .16 * gr) * (.94 + .1 * st)
    gap = (fa < .28)[..., None]
    c = np.where(gap, c * .4, c)
    if nails:
        nl = ((np.abs(fa - pw / 2) < .32) & ((np.abs((b % 14) - 3) < .32)))[..., None]
        c = np.where(nl, c * .45, c)
    return c


def iron_tex(u, v, base):
    """corrugated iron along v (down the slope), faded paint, rust at the laps and the lower edge"""
    rib = .5 + .5 * np.sin(u * 2.6)
    rust = np.clip((nse(u, v, 1, 1.2, 1.2) - .62) * 4, 0, 1) + np.clip((nse(u, v, 2, 2, 2) - .75) * 4, 0, 1) * .6
    c = base[None, None] * (.78 + .3 * rib[..., None])
    c = c * (1 - .5 * rust[..., None]) + hexc('#8A4A28')[None, None] * .5 * rust[..., None]
    lap = ((v % 22) < .5)[..., None]
    return np.where(lap, c * .6, c)


def face(P, tex, tri_=False, edge=.55, ao_low=0.0):
    """paint a flat face (4 corners in order, or 3 for a triangle); tex(u, v) -> rgb, u, v in map units along P0->P1, P0->P3"""
    P = [np.asarray(p, float) for p in P]
    U3, V3 = P[1] - P[0], (P[3] if not tri_ else P[2]) - P[0]
    nrm = nz(np.cross(U3, V3))
    if nrm @ VT < 0: nrm = -nrm
    dif = max(0, float(nrm @ L)); shade = AMB * .68 + SUN * dif * .8
    S0, SU, SV = scr(P[0]), scr(P[1]) - scr(P[0]), scr(P[3] if not tri_ else P[2]) - scr(P[0])
    lu, lv = np.linalg.norm(U3), np.linalg.norm(V3)
    Sp = np.array([scr(p) for p in P])
    def f():
        x0, y0 = int(Sp[:, 0].min()) - 2, int(Sp[:, 1].min()) - 2; x1, y1 = int(Sp[:, 0].max()) + 3, int(Sp[:, 1].max()) + 3
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32) + .5
        M = np.array([[SU[0], SV[0]], [SU[1], SV[1]]]); det = np.linalg.det(M)
        if abs(det) < 1e-6: return
        Mi = np.linalg.inv(M); dx, dy = xx - S0[0], yy - S0[1]
        a = Mi[0, 0] * dx + Mi[0, 1] * dy; b = Mi[1, 0] * dx + Mi[1, 1] * dy
        inside = (a >= 0) & (b >= 0) & ((a + b <= 1) if tri_ else ((a <= 1) & (b <= 1)))
        if not inside.any(): return
        u, v = a * lu, b * lv
        rgb = tex(u, v) * shade[None, None]
        if ao_low: rgb = rgb * (1 - ao_low * np.clip(1 - v / 6, 0, 1))[..., None]
        # a fine dark edge, as the park draws its timber
        e = np.minimum.reduce([a * lu, b * lv] + ([(1 - a - b) * min(lu, lv)] if tri_ else [(1 - a) * lu, (1 - b) * lv]))
        rgb = rgb * (1 - edge * np.clip(1 - e * K / 1.2, 0, 1))[..., None]
        al = inside.astype(np.float32)
        over(x0, y0, rgb.astype(np.float32), al)
    item(depth(sum(P) / len(P)) - .02, f)


def boxf(x, y, z, w, h, d, tex_front, tex_side=None, tex_top=None):
    tex_side = tex_side or tex_front; tex_top = tex_top or tex_front
    face([(x, y, z), (x + w, y, z), (x + w, y + h, z), (x, y + h, z)], tex_front)
    face([(x + w, y, z), (x + w, y, z + d), (x + w, y + h, z + d), (x + w, y + h, z)], tex_side)
    face([(x, y + h, z), (x + w, y + h, z), (x + w, y + h, z + d), (x, y + h, z + d)], tex_top)


def beam(p0, p1, r, col, pid=900):
    """a round timber (a post, a rail, a rung): painted like a small limb but in sawn, weathered wood"""
    P = spline([p0, (np.asarray(p0) + np.asarray(p1)) / 2, p1], 4); R = np.full(len(P), r)
    S2 = scr(P); pad = r * K + 3
    x0, y0 = int(S2[:, 0].min() - pad), int(S2[:, 1].min() - pad); x1, y1 = int(S2[:, 0].max() + pad), int(S2[:, 1].max() + pad)
    base = hexc(col)
    def f():
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32) + .5
        a, b = S2[0], S2[-1]; d = b - a; l2 = max(d @ d, 1e-6); t = np.clip(((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / l2, 0, 1)
        dx, dy = xx - a[0] - t * d[0], yy - a[1] - t * d[1]; n2 = np.array([-d[1], d[0]]) / math.sqrt(l2)
        s = (dx * n2[0] + dy * n2[1]) / (r * K); dist = np.hypot(dx, dy) / (r * K)
        if n2[0] > 0: s = -s
        inside = dist < 1
        lit = np.clip(-s * .7 + .45, 0, 1)
        gr = nse(t * 40 + pid, s * 3, 3, 1, 1)
        rgb = base[None, None] * (AMB * .7 + SUN * .75 * lit[..., None]) * (.9 + .15 * gr[..., None])
        rgb = rgb * (1 - .3 * np.clip(np.abs(s) - .7, 0, 1)[..., None] / .3)
        over(x0, y0, rgb.astype(np.float32), (inside * np.clip((1 - dist) * r * K / 1.2, 0, 1)).astype(np.float32))
    item(depth((np.asarray(p0) + np.asarray(p1)) / 2), f)


def rope(p0, p1, r=.42, pid=700):
    P0, P1 = scr(p0), scr(p1)
    def f():
        x0, y0 = int(min(P0[0], P1[0]) - 4), int(min(P0[1], P1[1]) - 4); x1, y1 = int(max(P0[0], P1[0]) + 5), int(max(P0[1], P1[1]) + 5)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32) + .5
        d = P1 - P0; l2 = max(d @ d, 1e-6); t = np.clip(((xx - P0[0]) * d[0] + (yy - P0[1]) * d[1]) / l2, 0, 1)
        dist = np.hypot(xx - P0[0] - t * d[0], yy - P0[1] - t * d[1]) / (r * K)
        tw = .5 + .5 * np.sin(t * math.sqrt(l2) / (r * K) * 2.2)
        c = hexc('#B49868')[None, None] * (.62 + .45 * tw[..., None]) * (1 - .3 * np.clip(dist - .3, 0, 1)[..., None])
        over(x0, y0, c.astype(np.float32), (np.clip((1 - dist) * r * K / 1.0, 0, 1)).astype(np.float32))
    item(depth((np.asarray(p0) + np.asarray(p1)) / 2), f)


# ------------------------------------------------------------------------------------------------ the tree
TRUNK_TOP = np.array([10, 82, 4.0])
trunk = spline([(0, 0, 0), (2, 30, 1), (6, 58, 2), TRUNK_TOP], 30)
limb(trunk, 24 + 9 * np.exp(-trunk[:, 1] / 10) - 4 * trunk[:, 1] / 82, 1, 'trunk', cap1=False)
# buttress roots: low, flattened, running out and sinking into the ground
for k, (a, ln) in enumerate([(.2, 62), (1.1, 48), (2.2, 70), (3.0, 52), (3.9, 66), (4.8, 44), (5.6, 58)]):
    d = np.array([math.cos(a), 0, math.sin(a)]); side = np.array([-d[2], 0, d[0]]) * rng.uniform(-.25, .25)
    pts = spline([d * 16 + [0, 9, 0], d * 28 + side * 10 + [0, 4, 0], d * (ln * .7) + side * 18 + [0, 1.5, 0], d * ln + side * 22 + [0, -.5, 0]], 20)
    limb(pts, taper(len(pts), 10, 2.4, .8), 100 + k, 'root', fade_end=True, cap0=False)
# the main limbs out of the fork, each with its forks; koala seats are where two limbs part nearly level
KOALA = []
def main_limb(ctrl, r0, r1, pid):
    pts = spline(ctrl, 34); limb(pts, taper(len(pts), r0, r1, .8), pid, cap0=False); return pts
A = main_limb([TRUNK_TOP, (-22, 110, 2), (-58, 138, 6), (-104, 160, 14), (-150, 196, 22)], 15, 2.2, 2)
B = main_limb([TRUNK_TOP, (38, 112, 8), (74, 140, 16), (118, 166, 24), (168, 204, 34)], 15.5, 2.2, 3)
C = main_limb([TRUNK_TOP + [0, 4, 6], (14, 130, 30), (6, 180, 52), (-10, 236, 70)], 12.5, 2, 4)
D = main_limb([(4, 64, -6), (-34, 76, -12), (-78, 82, -20), (-128, 92, -26), (-160, 104, -28)], 11, 3.2, 5)          # the low swing limb
E = main_limb([TRUNK_TOP + [4, 2, 4], (46, 102, -4), (92, 118, -16), (140, 128, -26)], 9.5, 1.8, 6)                  # low right limb
KOALA += [A[14], B[14], C[12], D[12]]
SEC = []
def sec(base_pts, i, ctrl_rel, r0, pid):
    p0 = base_pts[i]; pts = spline([p0] + [p0 + np.array(c) for c in ctrl_rel], 22)
    limb(pts, taper(len(pts), r0, 1.2, .9), pid, cap0=False); SEC.append(pts); return pts
sec(A, 16, [(-10, 34, -8), (-22, 66, -14), (-30, 92, -10)], 6, 10)
sec(A, 24, [(-26, 8, 18), (-56, 14, 30), (-84, 26, 34)], 4.5, 11)
sec(A, 10, [(4, 40, 22), (2, 76, 40)], 5.5, 12)
sec(B, 15, [(8, 40, -6), (14, 74, -14), (22, 104, -10)], 6, 13)
sec(B, 24, [(30, 6, 14), (62, 16, 22), (92, 30, 24)], 4.5, 14)
sec(B, 9, [(-4, 44, 28), (-10, 84, 44)], 5.5, 15)
sec(C, 20, [(-28, 24, 8), (-56, 40, 14)], 4.5, 16)
sec(C, 20, [(30, 22, 6), (58, 36, 10)], 4.5, 17)
sec(D, 22, [(-12, 30, 6), (-24, 58, 14)], 4, 18)
sec(E, 18, [(10, 34, 8), (16, 66, 18)], 4, 19)
sec(A, 32, [(-24, 18, 0), (-44, 30, 6)], 3, 20); sec(B, 32, [(26, 18, 4), (48, 28, 8)], 3, 21)
# the crown: clusters on the outer parts of every branch, kept off the koala forks
AV = [(k, 26) for k in KOALA]
for pts in [A, B, C, D, E] + SEC:
    for i in range(len(pts) // 2, len(pts), 2):
        p = pts[i]
        if p[1] < 120: continue
        d = nz(pts[min(i + 1, len(pts) - 1)] - pts[i - 1]) + [0, .2, 0]
        cluster(p + rng.normal(0, 3, 3), d, rng.uniform(15, 23), int(rng.uniform(260, 420)), AV)
for k in range(14):                                                         # a little epicormic growth along the big limbs
    pts = [A, B, C][k % 3]; p = pts[rng.integers(8, 20)]; cluster(p + [0, 4, 0], np.array([0, 1.0, 0]), 9, 70, AV)
# strips of shed bark hanging from the forks
for (p, ln) in ((A[8], 14), (B[6], 18), (TRUNK_TOP + [-6, -6, -8], 16), (C[10], 12)):
    p = np.asarray(p, float); q = p + [rng.uniform(-3, 3), -ln, -2]
    pts = spline([p, (p + q) / 2 + [2, 0, 0], q], 10); limb(pts, taper(len(pts), 1.6, .6), 300 + int(ln), 'limb')

# ------------------------------------------------------------------------------------------------ the bush cabin in the fork
WOOD_SLAB, WOOD_DECK, IRON = hexc('#8C765A'), hexc('#A08060'), hexc('#A8483A')
deck_y = 84
boxf(-46, deck_y - 3, -66, 82, 3, 50, lambda u, v: planks_tex(u, v, WOOD_DECK * .8, 4, 'u', 3, False),
     tex_top=lambda u, v: planks_tex(u, v, WOOD_DECK, 3.6, 'u', 5, True))
for (x, z) in ((-44, -64), (34, -64)):
    beam((x, 0, z), (x, deck_y - 3, z), 2.0, '#7A6248', 950 + x)
    beam((x, 22, z), (x * .4 + 6, deck_y - 4, z + 22), 1.2, '#7A6248', 960 + x)
# cabin: timber slabs, a door, a window with a shutter, a gable of corrugated iron
cx0, cx1, cz0, cz1, ch = -40, 6, -58, -26, 30
def wall_front(u, v):
    c = planks_tex(u, v, WOOD_SLAB, 3.4, 'v', 7)
    door = (np.abs(u - 12) < 5.2) & (v < 21); win = (np.abs(u - 33) < 5) & (np.abs(v - 18) < 4.6)
    c = np.where(door[..., None], hexc('#2A2018')[None, None] * (1 + .2 * (v / 21))[..., None], c)
    c = np.where(win[..., None], hexc('#30413E')[None, None] + .12 * (np.abs(u - 33) + np.abs(v - 18) < 2.2)[..., None], c)
    fr = ((np.abs(np.abs(u - 33) - 5) < .7) & (np.abs(v - 18) < 5.3)) | ((np.abs(np.abs(v - 18) - 4.6) < .7) & (np.abs(u - 33) < 5.7)) | (np.abs(u - 33) < .35) & (np.abs(v - 18) < 4.6)
    fr = fr | (((np.abs(u - 6.8) < .8) | (np.abs(u - 17.2) < .8)) & (v < 21.6)) | ((np.abs(v - 21.3) < .7) & (np.abs(u - 12) < 6))
    return np.where(fr[..., None], hexc('#D2C6AE')[None, None], c)
face([(cx0, deck_y, cz0), (cx1, deck_y, cz0), (cx1, deck_y + ch, cz0), (cx0, deck_y + ch, cz0)], wall_front, ao_low=.25)
face([(cx1, deck_y, cz0), (cx1, deck_y, cz1), (cx1, deck_y + ch, cz1), (cx1, deck_y + ch, cz0)], lambda u, v: planks_tex(u, v, WOOD_SLAB, 3.4, 'v', 9), ao_low=.25)
face([(cx1, deck_y + ch, cz0), (cx1, deck_y + ch, cz1), (cx1, deck_y + ch + 14, (cz0 + cz1) / 2)], lambda u, v: planks_tex(u, v, WOOD_SLAB * .95, 3.4, 'v', 11), tri_=True)
ov = 4
face([(cx0 - ov, deck_y + ch - 2, cz0 - ov), (cx1 + ov, deck_y + ch - 2, cz0 - ov), (cx1 + ov, deck_y + ch + 14, (cz0 + cz1) / 2), (cx0 - ov, deck_y + ch + 14, (cz0 + cz1) / 2)], lambda u, v: iron_tex(u, v, IRON))
face([(cx0 - ov, deck_y + ch + 14, (cz0 + cz1) / 2), (cx1 + ov, deck_y + ch + 14, (cz0 + cz1) / 2), (cx1 + ov, deck_y + ch - 2, cz1 + ov), (cx0 - ov, deck_y + ch - 2, cz1 + ov)], lambda u, v: iron_tex(u, v, IRON * .9))
beam((cx0 - ov, deck_y + ch + 14.6, (cz0 + cz1) / 2), (cx1 + ov, deck_y + ch + 14.6, (cz0 + cz1) / 2), .9, '#6E6A64', 970)
beam((33, deck_y - 1, -52), (33, deck_y + 34, -52), .5, '#5E5A54', 975)                                         # a flag pole and its pennant
face([(33, deck_y + 34, -52), (44, deck_y + 31, -52), (33, deck_y + 28, -52)], lambda u, v: hexc('#E9662A')[None, None] * (.9 + .1 * nse(u, v, 2))[..., None] * np.ones(u.shape + (3,)), tri_=True, edge=.3)
# veranda rail on the front and right
for x in np.linspace(-44, 34, 14): beam((x, deck_y, -65), (x, deck_y + 10, -65), .55, '#7A6248', 980 + int(x))
beam((-44, deck_y + 10, -65), (34, deck_y + 10, -65), .85, '#7A6248', 990)
for z in np.linspace(-64, -18, 8): beam((35, deck_y, z), (35, deck_y + 10, z), .55, '#7A6248', 1000 + int(z))
beam((35, deck_y + 10, -65), (35, deck_y + 10, -18), .85, '#7A6248', 1010)
# the ladder up from the lawn (through a gap in the rail at the left)
for x in (-38, -28): beam((x, 0, -84), (x, deck_y, -66), .9, '#8A6E50', 1020 + x)
for k in range(1, 12):
    t = k / 12; beam((-38, deck_y * t, -84 + 18 * t), (-28, deck_y * t, -84 + 18 * t), .6, '#8A6E50', 1030 + k)

# ------------------------------------------------------------------------------------------------ the old tyre swing
TY = np.array([-120.0, 24.0, -26.0])
rope(D[26] - [0, 3, 0], TY + [0, 13.5, 0], .55)
def tyre():
    c = scr(TY); Rx, Ry, th = 11.5 * K, 13.0 * K, 4.6 * K
    def f():
        x0, y0 = int(c[0] - Rx - 6), int(c[1] - Ry - 6); x1, y1 = int(c[0] + Rx + 7), int(c[1] + Ry + 7)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32) + .5
        dx, dy = (xx - c[0]) / Rx, (yy - c[1]) / Ry; rr = np.hypot(dx, dy); ang = np.arctan2(dy, dx)
        mid = 1 - th / Rx * .55; s = (rr - mid) / (th / Rx * .55)                   # -1 inner .. +1 outer edge of the rubber
        inside = np.abs(s) < 1
        nx, ny = np.cos(ang), np.sin(ang)
        tube = np.sqrt(np.clip(1 - s * s, 0, 1))
        lit = np.clip((-nx * .55 - ny * .55) * s * .9 + tube * .5, 0, 1)
        tread = (np.abs(np.sin(ang * 34)) < .35) & (s > .35)
        rub = hexc('#2C2A28')[None, None] * (.6 + .9 * lit[..., None])
        rub = np.where(tread[..., None], rub * .62, rub)
        sc = np.clip((nse(ang * 30, s * 6, 2, 1, 1) - .62) * 4, 0, 1) * (s > -.2)          # worn grey scuffs on the tread
        rub = rub * (1 - .5 * sc[..., None]) + hexc('#77736C')[None, None] * .5 * sc[..., None]
        rub = rub + hexc('#FFFFFF')[None, None] * .12 * np.clip(lit - .75, 0, 1)[..., None] * 4      # a faint sheen
        a = np.clip((1 - np.abs(s)) * th * .55 / 1.4, 0, 1) * inside
        over(x0, y0, rub.astype(np.float32), a.astype(np.float32))
    item(depth(TY), f)
tyre()

# ------------------------------------------------------------------------------------------------ shadows on the lawn and paint
def ground_shadow():
    G = np.array(L / L[1])
    lay = Image.new('L', (W, H), 0); d = ImageDraw.Draw(lay)
    for q in SHADOW[::3]:
        g = np.array(q) - G * q[1]; x, y = scr(g); r = rng.uniform(3, 6) * K
        d.ellipse((x - r, y - r * .6, x + r, y + r * .6), fill=60)
    for pts, r0 in ((trunk, 26), (A, 12), (B, 12), (C, 10), (D, 9), (E, 8)):
        for p in pts[::2]:
            g = p - G * p[1]; x, y = scr(g); r = r0 * K * .8
            d.ellipse((x - r, y - r * .45, x + r, y + r * .45), fill=110)
    for (x, z) in ((-44, -64), (34, -64)):
        for yy in np.linspace(0, deck_y, 12):
            g = np.array([x, yy, z]) - G * yy; X, Y = scr(g); d.ellipse((X - 2 * K, Y - K, X + 2 * K, Y + K), fill=110)
    deck = [np.array(p, float) for p in ((-46, deck_y, -66), (36, deck_y, -66), (36, deck_y, -16), (-46, deck_y, -16))]
    d.polygon([tuple(scr(p - G * p[1])) for p in deck], fill=120)
    lay = lay.filter(ImageFilter.GaussianBlur(2.5 * K)); a = np.asarray(lay, np.float32) / 255
    a = np.clip(a * 1.5, 0, .45)
    over(0, 0, np.broadcast_to(np.array([.11, .20, .06], np.float32), (H, W, 3)).copy(), a.astype(np.float32))


ground_shadow()
for _, f in sorted(ITEMS, key=lambda t: -t[0]): f()
a = CAN[..., 3:]; rgb = np.where(a > 1e-4, CAN[..., :3] / np.maximum(a, 1e-4), 0)   # the canvas is premultiplied
img = Image.fromarray((np.concatenate([np.clip(rgb, 0, 1), a], -1) * 255).astype(np.uint8), 'RGBA')
img = img.resize((W // SS, H // SS), Image.LANCZOS)
img.save(OUT)
json.dump({'anchor': [-X0 * PPU, -Y0 * PPU], 'ppu': PPU, 'size': img.size,
           'koala': [[round(float(p[0]), 1), round(float(p[1]), 1), round(float(p[2]), 1)] for p in KOALA]}, open(OUT[:-4] + '.json', 'w'))
print(OUT, img.size, len(ITEMS))
