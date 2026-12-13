"""Park Nova, Adventure Playground: the slide tower, painted after the photo of a real adventure playground tower: a square
tower of blue-grey steel posts, honey-coloured timber panels (a board frame round diagonal boards), bands of red bars, a
weathered shingle pyramid roof with a gilt finial, a side landing from which a stainless steel tube slide spirals down and
runs out into an open chute. python paint_tower.py OPTION OUT.png   OPTION: a (square on, slide left), b (mirrored, slide
right), c (turned 45 degrees, a corner to the viewer, like the photo). Writes OUT, OUT_shadow.png, OUT.json (anchor, ppu)."""
import os, sys, json, math
os.environ['PAINT_BOX'] = '-190,250,-245,70'   # wide to the right: room for the whole cast shadow
OPT, OUT = sys.argv[1], sys.argv[2]
sys.argv = [sys.argv[0]]
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'paintlib.py')).read())
rng = np.random.default_rng(7)

YAW = {'a': 0.0, 'b': 0.0, 'c': math.radians(40)}[OPT]
MIR = -1.0 if OPT == 'b' else 1.0
cY, sY = math.cos(YAW), math.sin(YAW)
def T(p):
    """local tower coordinates -> world: mirror (option b), then turn about the vertical (option c)"""
    p = np.asarray(p, float); x, y, z = p[..., 0] * MIR, p[..., 1], p[..., 2]
    return np.stack([x * cY - z * sY, y, x * sY + z * cY], -1)

SHADOWPTS = []                                                          # what casts a shadow (world points, polygons)
def face_t(P, tex, **kw):
    W_ = [T(p) for p in P]; SHADOWPTS.append(W_); face(W_, tex, **kw)


def box_t(c, h, tex, tex_top=None):
    """an axis box in local coordinates (centre, half sizes); only the faces turned to the viewer are painted"""
    c = np.asarray(c, float); hx, hy, hz = h
    F = {(1, 0, 0): [(hx, -hy, -hz), (hx, -hy, hz), (hx, hy, hz), (hx, hy, -hz)], (-1, 0, 0): [(-hx, -hy, hz), (-hx, -hy, -hz), (-hx, hy, -hz), (-hx, hy, hz)],
         (0, 0, -1): [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz)], (0, 0, 1): [(hx, -hy, hz), (-hx, -hy, hz), (-hx, hy, hz), (hx, hy, hz)],
         (0, 1, 0): [(-hx, hy, -hz), (hx, hy, -hz), (hx, hy, hz), (-hx, hy, hz)]}
    for n, P in F.items():
        nw = T(np.array(n, float) * [1, 1, 1]) if MIR > 0 else T(np.array([n[0] * -1 * -1, n[1], n[2]], float))
        nw = T(np.array([n[0], n[1], n[2]], float))
        if nw @ VT <= 0.02: continue
        face_t([c + p for p in P], tex_top if (n == (0, 1, 0) and tex_top) else tex)


def beam_t(p0, p1, r, col, pid=0):
    a, b = T(p0), T(p1); SHADOWPTS.append([a, b, r]); beam(a, b, r, col, pid)


# ------------------------------------------------------------------------------------------------ materials
STEEL = hexc('#465A6C'); HONEY = hexc('#DC8C4A'); HONEY_L = hexc('#E69C58'); RED = '#B42C3E'     # varnished larch: warm amber-orange, the playground's colour in wood
def steel(u, v):
    n = nse(u, v, 2, 2, .3); chip = np.clip((nse(u + 5, v, 3, 3, 1) - .82) * 6, 0, 1)
    c = STEEL[None, None] * (.86 + .22 * n[..., None]); c = c * (1 - chip[..., None]) + hexc('#8C9298')[None, None] * chip[..., None]
    rust = np.clip((nse(u, v, 1, 2, .6) - .8) * 4, 0, 1) * np.clip(1 - v / 14, 0, 1)                        # a little rust at the feet
    return c * (1 - .4 * rust[..., None]) + hexc('#7A4A2C')[None, None] * .4 * rust[..., None]


def panel(w, h, base=HONEY, seed=0):
    """the photo's panels: a frame of boards round boards laid on the diagonal, weathered honey-coloured timber"""
    fr = 2.2
    def tex(u, v):
        inner = (u > fr) & (u < w - fr) & (v > fr) & (v < h - fr)
        d = (u + v) / 1.414; k = np.floor(d / 2.6); fd = d - k * 2.6
        tint = .88 + .2 * nse(k * 7.7 + seed, k * 3.1, 0, 1, 1)
        gr_in = nse((u - v) * 2 + k * 9, d, 3, 2.0, .12) ** 1.6; gr_fr = nse(u * 3, v, 3, 2.5, .12) ** 1.6     # clear dark grain lines
        c_in = base[None, None] * tint[..., None] * (.86 + .18 * gr_in[..., None]); c_in = np.where((fd < .3)[..., None], c_in * .5, c_in)
        horiz = (v < fr) | (v > h - fr)
        c_fr = HONEY_L[None, None] * (.9 + .16 * np.where(horiz, nse(v * 3, u, 3, 2.5, .12), gr_fr)[..., None])
        c = np.where(inner[..., None], c_in, c_fr)
        seam = ((np.abs(u - fr) < .3) | (np.abs(u - (w - fr)) < .3) | (np.abs(v - fr) < .3) | (np.abs(v - (h - fr)) < .3))
        c = np.where(seam[..., None], c * .55, c)
        weather = np.clip((nse(u, v, 1, 1, 1) - .7) * 2, 0, 1) * .08                                    # hardly weathered: varnished
        c = c * (1 - weather[..., None]) + hexc('#A89C86')[None, None] * weather[..., None]
        sheen = np.exp(-((u * .8 - v * .55 - w * .25) / (w * .22 + 2)) ** 2) * .16                       # the varnish catching the light
        c = c * (1 + sheen[..., None])
        lip = ((v > h - fr) & (v < h - fr + .55)) | ((u > .1) & (u < .65))                               # light along the top and left edge of each board
        c = np.where(lip[..., None], np.clip(c * 1.16, 0, 1), c)
        bolt = np.zeros(u.shape, bool)
        for bx in (fr / 2, w / 2, w - fr / 2):
            for by in (fr / 2, h - fr / 2):
                bolt |= np.hypot(u - bx, v - by) < .5
        c = np.where(bolt[..., None], hexc('#5A5248')[None, None] * (1 + .4 * ((u + v) % 1 < .3))[..., None], c)
        return c * (1 - .16 * np.clip(1 - v / 4, 0, 1))[..., None]
    return tex


def deck_tex(u, v): return planks_tex(u, v, HONEY_L * .92, 3.0, 'u', 4, True)


def shingles(u, v):
    """weathered timber shingles, grey-brown, rows up the slope (v), a little moss"""
    row = np.floor(v / 3.2); fv = v - row * 3.2; off = (row % 2) * 2.1
    k = np.floor((u + off) / 4.2); fu = (u + off) - k * 4.2
    tint = .82 + .3 * nse(k * 5.3 + row, row * 2.7, 0, 1, 1)
    c = hexc('#6E6658')[None, None] * tint[..., None] * (.9 + .15 * nse(u * 2, v, 3, 1, .3)[..., None])
    c = c * (1 - .45 * np.clip(1 - fv / .9, 0, 1)[..., None])                         # the shadow under each row's butt
    c = np.where((fu < .35)[..., None], c * .6, c)
    moss = np.clip((nse(u, v, 1, 1.2, 1.2) - .62) * 4, 0, 1) * .5
    return c * (1 - moss[..., None]) + hexc('#6E7A44')[None, None] * moss[..., None]


# ------------------------------------------------------------------------------------------------ the tower
B = 31.0
H0, H1, H2, CAB1, EAVE, APEX = 46.0, 84.0, 118.0, 150.0, 152.0, 190.0
POSTS = [(x, z) for x in (-B, 0, B) for z in (-B, 0, B) if (x, z) != (0, 0)]
for (x, z) in POSTS:
    box_t((x, EAVE / 2, z), (1.7, EAVE / 2, 1.7), steel)
    box_t((x, .8, z), (2.4, .8, 2.4), lambda u, v: hexc('#5E6A72')[None, None] * np.ones(u.shape + (3,)))            # the feet
# Each deck has its own timber slab and steel perimeter. Offset ladder
# openings leave a clear landing between the two flights.
def fascia(u, v):
    return planks_tex(u, v, HONEY * .70, 4.0, 'u', 3, False)

def floor_rect(x0, x1, z0, z1, level):
    box_t(((x0+x1)/2, level-1.25, (z0+z1)/2),
          ((x1-x0)/2, 1.25, (z1-z0)/2), fascia, deck_tex)

for level, hatch in ((H0, None), (H1,(-15,1,5,24)), (H2,(7,22,-24,-2))):
    for z in (-B,B):
        box_t((0,level-2.9,z),(B,1.8,1.35),steel)
    for x in (-B,B):
        box_t((x,level-2.9,0),(1.35,1.8,B),steel)
    if hatch is None:
        floor_rect(-B,B,-B,B,level)
    else:
        x0,x1,z0,z1=hatch
        floor_rect(-B,x0,-B,B,level)
        floor_rect(x1,B,-B,B,level)
        floor_rect(x0,x1,-B,z0,level)
        floor_rect(x0,x1,z1,B,level)
        for x in (x0,x1):
            box_t((x,level-2.55,(z0+z1)/2),(.75,1.5,(z1-z0)/2),steel)
# bays: (side, which half); the panels and bars on every bay, staggered as on the photo
SIDES = {'front': lambda t, y: (-B + 2 * B * t, y, -B - .2), 'right': lambda t, y: (B + .2, y, -B + 2 * B * t),
         'back': lambda t, y: (B - 2 * B * t, y, B + .2), 'left': lambda t, y: (-B - .2, y, B - 2 * B * t)}
def bay_panel(side, half, y0, y1, seed):
    f = SIDES[side]; t0, t1 = half * .5 + .012, half * .5 + .488
    w = 2 * B * (t1 - t0); face_t([f(t0, y0), f(t1, y0), f(t1, y1), f(t0, y1)], panel(w, y1 - y0, HONEY if seed % 3 else HONEY * .9, seed))
def bay_bars(side, half, y0, y1, n):
    f = SIDES[side]; t0, t1 = half * .5, half * .5 + .5
    for yy in np.linspace(y0 + 2, y1 - 1, n): beam_t(f(t0, yy), f(t1, yy), .75, RED, int(yy * 3))
LAYOUT = {   # side: [(half, kind, y0, y1), ...]
    'front': [(0, 'p', H0 - .3, H0 + 20), (1, 'p', H0 - .3, H0 + 20), (0, 'b', H1, H1 + 14), (1, 'p', H1, H1 + 32), (0, 'p', H1 + 14, H2 - 2),
              (0, 'b', H2, H2 + 9), (1, 'b', H2, H2 + 9), (0, 'p', H2 + 9, CAB1), (1, 'p', H2 + 9, CAB1)],
    'right': [(0, 'p', H0 - .3, H0 + 20), (1, 'b', H0 - .3, H0 + 20), (0, 'p', H1, H1 + 16), (1, 'p', H1, H1 + 32), (0, 'p', H1 + 16, H2 - 2),
              (0, 'b', H2, H2 + 9), (1, 'b', H2, H2 + 9), (0, 'p', H2 + 9, CAB1), (1, 'p', H2 + 9, CAB1)],
    'left': [(0, 'p', H0 - .3, H0 + 21), (1, 'p', H0 - .3, H0 + 20),
             (0, 'p', H1 - .3, H1 + 18), (1, 'b', H1, H1 + 16),
             (0, 'b', H2, H2 + 10), (0, 'p', H2 + 10, CAB1)],
    'back': [(0, 'p', H1, H2 - 2), (1, 'p', H1, H2 - 2), (0, 'b', H2, H2 + 9), (1, 'b', H2, H2 + 9), (0, 'p', H2 + 9, CAB1), (1, 'p', H2 + 9, CAB1)],
}
for side, items in LAYOUT.items():
    for i, (half, kind, y0, y1) in enumerate(items):
        if kind == 'p': bay_panel(side, half, y0, y1, (sum(map(ord, side)) + 17*i) % 97)
        else: bay_bars(side, half, y0, y1, max(2, int((y1 - y0) / 3.5)))
# the red climbing frame at the foot (front right) and red rungs up to the first deck
for k in range(4):
    yy = 6 + k * 10; beam_t((B + 1.5, yy, -B + 4), (B + 1.5, yy, -B + 26), .8, RED, 200 + k)
beam_t((B + 1.5, 2, -B + 4), (B + 1.5, H0 - 2, -B + 4), .8, RED, 210); beam_t((B + 1.5, 2, -B + 26), (B + 1.5, H0 - 2, -B + 26), .8, RED, 211)
# Ladder flights end at their framed openings and extend above the floor as grips.
def ladder(level0, level1, xc, z0, z1, seed):
    for x in (xc-5,xc+5):
        beam_t((x,level0,z0),(x,level1,z1),.76,'#B27542',seed+int(x))
        beam_t((x,level1,z1),(x,level1+7,z1),.76,'#B27542',seed+31+int(x))
    for i in range(1,9):
        t=i/9
        y=level0+(level1-level0)*t
        z=z0+(z1-z0)*t
        beam_t((xc-5,y,z),(xc+5,y,z),.59,'#D49D60',seed+i)

ladder(H0,H1,-7,8,21,700)
ladder(H1,H2,14,-7,-21,750)
LX, LY, ENTRY_Z = -B-23, H2, -B/2

# the roof: an overhanging pyramid of shingles, its eave board, a gilt finial
O = 7.0
cor = [(-B - O, EAVE, -B - O), (B + O, EAVE, -B - O), (B + O, EAVE, B + O), (-B - O, EAVE, B + O)]
for i in range(4):
    a, b_ = cor[i], cor[(i + 1) % 4]
    face_t([a, b_, (0, APEX, 0)], shingles, tri_=True, edge=.4)
for i in range(4):
    a, b_ = np.array(cor[i]), np.array(cor[(i + 1) % 4])
    face_t([a, b_, b_ + [0, -2.4, 0], a + [0, -2.4, 0]], lambda u, v: planks_tex(u, v, hexc('#7A6046'), 30, 'u', 9, False))
for c_ in cor: beam_t(c_ + np.array([0, 1.2, 0]) * 0 + np.array([0, .9, 0]), (0, APEX + .6, 0), 1.0, '#8A6A48', 310 + int(c_[0]))
beam_t((0, APEX - 1, 0), (0, APEX + 8, 0), .7, '#C8A040', 300)
for (yy, r_) in ((APEX + 3, 1.6), (APEX + 9, 1.1)):
    P = T((0, yy, 0)); dot_c = hexc('#D8B04A')
    def f(P=P, r_=r_):
        c = scr(P); n = int(2 * r_ * K + 6); x0_, y0_ = int(c[0] - n / 2), int(c[1] - n / 2)
        yy_, xx_ = np.mgrid[y0_:y0_ + n, x0_:x0_ + n].astype(np.float32) + .5
        d_ = np.hypot(xx_ - c[0], yy_ - c[1]) / (r_ * K); lit = np.clip(1.1 - np.hypot(xx_ - c[0] + r_ * K * .35, yy_ - c[1] + r_ * K * .35) / (r_ * K), 0, 1)
        over(x0_, y0_, (dot_c[None, None] * (.6 + .6 * lit[..., None])).astype(np.float32), np.clip((1 - d_) * r_ * K, 0, 1).astype(np.float32))
    item(depth(P) - 1, f)

# ------------------------------------------------------------------------------------------------ the slide (a swept mesh)
# The slide is a cross-section swept along a centre line; the mesh is painted per pixel with its own depth test, so the
# spiral hides itself where it passes behind, and every post and rail is tested against it (paintlib's z-buffer).
def frames(P):
    t = np.gradient(P, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True)
    s_ = np.cross(t, [0, 1, 0]); s_ /= np.maximum(np.linalg.norm(s_, axis=1, keepdims=True), 1e-9)
    b_ = np.cross(s_, t); return t, s_, b_

def sweep(P, prof):
    """P: centre line (n, 3) local; prof(i) -> (m, 2) points (side, up) of the cross-section at i. Returns world grid (n, m, 3)"""
    t, s_, b_ = frames(P); G = []
    for i in range(len(P)):
        q = prof(i); G.append(P[i][None] + q[:, :1] * s_[i][None] + q[:, 1:] * b_[i][None])
    return T(np.array(G))

def round_prof(R, th0, th1, m=26):
    th = np.radians(np.linspace(th0, th1, m)); return np.stack([R * np.sin(th), -R * np.cos(th)], -1)

def mesh(Gw, mat, closed=False, edge=.35, dep_bias=0.0, path_distance=None):
    """paint a world grid (n, m, 3) as a smooth satin-steel surface, both sides, with a fine dark painted outline"""
    n, m, _ = Gw.shape
    if closed: Gw = np.concatenate([Gw, Gw[:, :1]], 1); m += 1
    S = scr(Gw); D = Gw @ VIEW
    du = np.gradient(Gw, axis=0); dv = np.gradient(Gw, axis=1); N = np.cross(du, dv); N /= np.maximum(np.linalg.norm(N, axis=-1, keepdims=True), 1e-9)
    alongv = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Gw.mean(1), axis=0), axis=1))])
    alongv = np.broadcast_to(alongv[:,None],(n,m)) if path_distance is None else path_distance
    around = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(Gw, axis=1), axis=-1), 1)], 1)
    x0, y0 = int(S[..., 0].min()) - 3, int(S[..., 1].min()) - 3; x1, y1 = int(S[..., 0].max()) + 4, int(S[..., 1].max()) + 4
    def f():
        h, w = y1 - y0, x1 - x0
        zb = np.full((h, w), np.inf, np.float32); NB = np.zeros((h, w, 3), np.float32); UB = np.zeros((h, w), np.float32); VB = np.zeros((h, w), np.float32)
        def tri(ia, ib, ic):
            p = np.array([S[ia], S[ib], S[ic]]); lo = np.floor(p.min(0)).astype(int); hi = np.ceil(p.max(0)).astype(int) + 1
            xs = np.arange(lo[0], hi[0]) + .5; ys = np.arange(lo[1], hi[1]) + .5
            if len(xs) == 0 or len(ys) == 0: return
            X, Y = np.meshgrid(xs, ys)
            den = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (p[0, 1] - p[2, 1])
            if abs(den) < 1e-9: return
            l0 = ((p[1, 1] - p[2, 1]) * (X - p[2, 0]) + (p[2, 0] - p[1, 0]) * (Y - p[2, 1])) / den
            l1 = ((p[2, 1] - p[0, 1]) * (X - p[2, 0]) + (p[0, 0] - p[2, 0]) * (Y - p[2, 1])) / den; l2 = 1 - l0 - l1
            ins = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4)
            if not ins.any(): return
            d = l0 * D[ia] + l1 * D[ib] + l2 * D[ic]
            ya, xa = lo[1] - y0, lo[0] - x0; sl = (slice(ya, ya + len(ys)), slice(xa, xa + len(xs)))
            zz = zb[sl]; mm = ins & (d < zz)
            if not mm.any(): return
            zz[mm] = d[mm]
            nn = l0[..., None] * N[ia] + l1[..., None] * N[ib] + l2[..., None] * N[ic]; NB[sl][mm] = nn[mm]
            UB[sl][mm] = (l0 * around[ia] + l1 * around[ib] + l2 * around[ic])[mm]; VB[sl][mm] = (l0 * alongv[ia] + l1 * alongv[ib] + l2 * alongv[ic])[mm]
        for i in range(n - 1):
            for j in range(m - 1):
                tri((i, j), (i + 1, j), (i + 1, j + 1)); tri((i, j), (i + 1, j + 1), (i, j + 1))
        mask = np.isfinite(zb)
        if not mask.any(): return
        nrm = NB / np.maximum(np.linalg.norm(NB, axis=-1, keepdims=True), 1e-6)
        nrm = np.where(((nrm @ VT) < 0)[..., None], -nrm, nrm)                       # both sides: the inside of a trough is seen from above
        col, spec = mat(UB, VB)
        dif = np.clip(nrm @ L, 0, 1)
        refl = 2 * (nrm @ L)[..., None] * nrm - L; hi_ = np.clip(refl @ VT, 0, 1) ** 8 * spec
        rv = 2 * (nrm @ VT)[..., None] * nrm - VT; up = np.clip((rv[..., 1] + .15) / .45, 0, 1)[..., None]
        env = hexc('#9AA88A')[None, None] * (1 - up) + hexc('#E4EAEE')[None, None] * up
        shade = AMB[None, None] * .66 + SUN[None, None] * (dif * .46)[..., None]
        rgb = col * shade * .86 + env * .24 + hi_[..., None] * .55
        # a painted outline: the silhouette and the folds where the surface turns away (depth steps)
        zf = np.where(mask, zb, 1e4); gz = np.maximum(np.abs(np.diff(zf, axis=0, prepend=zf[:1])), np.abs(np.diff(zf, axis=1, prepend=zf[:, :1])))
        fold = (gz > 2.2) & mask
        er = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))) > 0
        line = (fold | (mask & ~er)).astype(np.float32)
        line = np.asarray(Image.fromarray((line * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.6)), np.float32) / 255
        rgb = rgb * (1 - edge * np.clip(line * 1.4, 0, 1))[..., None] + hexc('#2E3640')[None, None] * (edge * .25 * np.clip(line, 0, 1))[..., None]
        a = mask.astype(np.float32)
        a = np.maximum(a, np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.5)), np.float32) / 255 * (a > 0))
        over(x0, y0, np.clip(rgb, 0, 1).astype(np.float32), a, np.where(mask, zb, 1e6).astype(np.float32), tolerance=.012)
    item(float(np.median(D)) + dep_bias, f)

R = 8.1

def deck_landing():
    """The exterior landing and the upper deck share the same floor datum."""
    near, far = ENTRY_Z-12, ENTRY_Z+12
    floor_rect(LX-1.35,-B+1.0,near,far,LY)
    for z in (near,far):
        box_t(((LX-B)/2,LY-3.15,z),((-B-LX)/2,1.45,1.35),steel)
        box_t((LX,(LY+18)/2,z),(1.5,(LY+18)/2,1.5),steel)
        box_t((LX,.65,z),(2.5,.65,2.4),steel)
        for y in (LY+4,LY+8,LY+12,LY+16):
            beam_t((LX,y,z),(-B,y,z),.67,RED,260+int(y+z))
        for dz in (-1,1):
            if (z==near and dz<0) or (z==far and dz>0): continue
            stem=z+1.9*dz
            beam_t((LX,LY+3,stem),(LX,LY+17,stem),.65,RED,297+int(z))
            for y in (LY+5,LY+10,LY+15):
                beam_t((LX,y,z),(LX,y,stem),.62,RED,270+int(y+z))
    # A narrow threshold plate bridges the deck fascia to the bottom of the collar.
    box_t((LX-.85,LY-.18,ENTRY_Z),(1.15,.20,6.7),steel,lambda u,v: steel(u,v)*1.30)

def settle(t):
    t=np.clip(t,0,1)
    return t*t*t*(10+t*(-15+6*t))

def integrated_ease(t):
    t=np.clip(t,0,1)
    return t**4*(2.5+t*(-3+t))

def integral_ramp(s, origin, width):
    u=(s-origin)/width
    return width*(integrated_ease(u)+np.maximum(0,u-1))

def slide_course():
    """Ramp curvature into a constant-radius spiral, then ease into a tangent runout."""
    entry, ramp, unwind = 22, 17, 21
    bend_radius = 23.8
    sweep_angle = 4*np.pi-.60
    sweep_length = sweep_angle*bend_radius+(ramp+unwind)/2
    tangent = entry+sweep_length
    length=tangent+44
    s=np.linspace(0,length,550)
    yaw=(integral_ramp(s,entry,ramp)-integral_ramp(s,tangent-unwind,unwind))/bend_radius
    # Integrating the midpoint heading preserves the horizontal station spacing.
    yawm=(yaw[1:]+yaw[:-1])*.5
    ds=np.diff(s)
    x=LX-1.2-np.r_[0,np.cumsum(ds*np.cos(yawm))]
    z=ENTRY_Z+np.r_[0,np.cumsum(ds*np.sin(yawm))]
    drop=integral_ramp(s,0,16)-integral_ramp(s,length-22,22)
    y=LY+R-(LY+R-(R+4.2))*drop/drop[-1]
    return s,np.stack((x,y,z),axis=-1),tangent

# The slide's sheet metal: formed stainless sections bolted together. Each section has its own brushing and a slightly
# different tone (sheets from different batches); every section joint is a lapped flange ring with a row of bolts; the closed
# tube is made of two half shells, bolted along flanges on both sides. Only the finish: the course and section do not change.
SEC = 23.0                                    # the length of one formed section (the joints sit at v = 2.5 + 23 k)
def _hash(k, s=0.0):
    return np.modf(np.abs(np.sin(k * 12.9898 + s * 78.233) * 43758.5453))[0]

def sheet(u, v, radius, a0, inside=False):
    """u: distance round the section from angle a0 (0 = bottom, +-pi = crown), v: distance along the course"""
    ang = a0 + u / radius
    k = np.floor((v - 2.5) / SEC); d = (v - 2.5) - (k + .5) * SEC          # d: signed distance from the middle of the section
    dj = (v - 2.5) - np.round((v - 2.5) / SEC) * SEC                          # signed distance from the nearest joint
    h1, h2, h3 = _hash(k), _hash(k, 1.0), _hash(k, 2.0)
    warm = hexc('#CBC8C1')[None, None]; cool = hexc('#C2CACE')[None, None]
    base = warm * h2[..., None] + cool * (1 - h2[..., None])
    # brushing along the run (long fine streaks), the grain a touch different on every sheet
    streak = nse(u * 9 + h3 * 37, v * .11 + h1 * 19, 3, 1.0, 1.0)
    fine = nse(u * 22 + h1 * 11, v * .3, 3, 1.0, 1.0)
    mott = nse(u * .35 + h2 * 5, v * .22, 1, 1.0, 1.0)
    smudge = np.clip((nse(u * .6 + 3 * h3, v * .5, 2, 1.0, 1.0) - .62) * 3.2, 0, 1)
    tone = (.87 + .14 * h1) * (.9 + .13 * streak + .05 * fine) * (.95 + .07 * mott) * (1 - .1 * smudge)
    spec = .48 + .22 * h2 - .2 * smudge + .1 * streak
    # the section joints: a flange ring standing a little proud; upstream lip bright, the lap and its shadow dark
    ring = np.abs(dj) < .95
    lip = (dj > -.95) & (dj < -.55); lap = (dj >= -.12) & (dj < .3); shade_j = (dj >= .3) & (dj < .95)
    tone = np.where(ring, tone * 1.05, tone)
    tone = np.where(lip, tone * 1.16, tone); tone = np.where(lap, tone * .48, tone); tone = np.where(shade_j, tone * (.8 + .2 * (dj - .3) / .65), tone)
    spec = np.where(lip, .9, np.where(lap, .05, spec))
    # bolts round each joint ring (on the outside of the tube only)
    if not inside:
        su = u % 3.1; bolt = ring & (np.abs(su - 1.55) < .36) & (np.abs(dj + .32) < .3)
        head = ring & (np.abs(su - 1.48) < .17) & (np.abs(dj + .38) < .14)
        tone = np.where(bolt, tone * .55, tone); tone = np.where(head, tone * 2.1, tone)
        spec = np.where(bolt, .2, np.where(head, 1.0, spec))
    # the long side flanges of the two half shells (the closed tube only): a split line, a band, bolts every 2.6 units
    side = radius * (np.abs(np.abs(ang) - np.pi / 2))
    if a0 < -3:                                                           # only the full tube mesh reaches the crown
        fl = side < .75; split = side < .14
        tone = np.where(fl, tone * 1.06, tone); tone = np.where(split, tone * .5, tone)
        tone = np.where(fl & ~split & (np.abs(side - .75) < .12), tone * .72, tone)
        if not inside:
            sv = v % 4.4; fb = fl & (np.abs(sv - 2.2) < .34) & (np.abs(side - .42) < .26)
            fh = fl & (np.abs(sv - 2.12) < .15) & (np.abs(side - .46) < .12)
            tone = np.where(fb, tone * .55, tone); tone = np.where(fh, tone * 2.0, tone)
            spec = np.where(fb, .2, np.where(fh, 1.0, spec))
    # light scuffs where the rider slides (the floor of the inside), a few hairline scratches
    if inside:
        floor_ = np.clip(1 - np.abs(ang) / 1.1, 0, 1)
        wear = floor_ * (.5 + .5 * nse(u * 1.5, v * .08, 2, 1.0, 1.0))
        tone = tone * (1 + .12 * wear); spec = spec + .15 * wear
    scr_ = np.clip((nse(u * 3 + v * .9, v * .2 - u * .4, 3, 1.0, 1.0) - .86) * 8, 0, 1)
    tone = tone * (1 + .1 * scr_)
    return base * np.clip(tone, 0, 1.6)[..., None], np.clip(spec, 0, 1)

def satin(u, v):
    return sheet(u, v, R, -np.pi)

def satin_run(u, v):
    return sheet(u, v, R, -rail_angle)

def _cavity(u, v, a0):
    color, gloss = sheet(u, v, R - .42, a0, inside=True)
    exposure = settle((v - (opening - 8)) / (length - opening - 3))
    return color * (.65 + .31 * exposure[..., None]), gloss * .72

def cavity(u, v):
    return _cavity(u, v, -np.pi)

def cavity_run(u, v):
    return _cavity(u, v, -rail_angle)

def trim_metal(u,v):
    grain=.88+.085*nse(u,v,3,1,.22)
    return hexc('#D2D5D0')[None,None]*grain[...,None],np.full(u.shape,.56)

def bead(line,radii):
    """Roll the sheet edge over a round section with a soft metal highlight."""
    _,side,up=frames(line)
    t=np.linspace(0,2*np.pi,13)
    band=line[:,None,:]+np.asarray(radii)[:,None,None]*(
        np.cos(t)[None,:,None]*side[:,None,:]+np.sin(t)[None,:,None]*up[:,None,:])
    mesh(T(band),trim_metal,edge=.20)

deck_landing()
stations,P,tangent=slide_course()
length=stations[-1]
# A plane cuts across the already-straight cylinder. Its crown ends first,
# and the same steel continues below the cut into the open channel.
mouth_center=tangent+12
bevel=9.2
opening=mouth_center-bevel
sill=mouth_center+bevel
rail_angle=np.pi/3
angles=np.linspace(-np.pi,np.pi,73)
low_angles=angles[24:49]
assert np.allclose(low_angles[[0,-1]],[-rail_angle,rail_angle])
_,side,up=frames(P)

def along(values, distance):
    return np.stack([np.interp(distance,stations,values[:,i])
                     for i in range(values.shape[1])],axis=-1)

def section(distance, angle, radius):
    """Sample the same centreline and section frame for every sheet edge."""
    center=along(P,distance)
    right=along(side,distance)
    above=along(up,distance)
    return center+radius*(np.sin(angle)[...,None]*right-np.cos(angle)[...,None]*above)

# Each strip of the tube stops exactly at the physical cut plane. The
# lower 120 degrees are then carried through to the common runout section.
cut_station=mouth_center+bevel*np.cos(angles)
u=np.linspace(0,1,380)[:,None]
wall_stations=u*cut_station[None,:]
v=np.linspace(0,1,36)[:,None]
low_cut=mouth_center+bevel*np.cos(low_angles)
join_stations=low_cut[None,:]*(1-v)+(sill+1)*v
run_stations=np.linspace(sill+1,length,72)[:,None]
rail_width=R*np.sin(rail_angle)

def runout(stations_run, thickness=0):
    # The last few units ease into an even discharge sill. Width and
    # centreline stay fixed, so both side edges finish in the same plane.
    radius=R-thickness
    across=np.sin(low_angles)*radius
    bottom=-radius
    curve=radius*(1-np.cos(low_angles))
    f=settle((stations_run-(length-14))/14)
    cross=across[None,:]*np.ones_like(f)
    rise=bottom+curve[None,:]*(1-.65*f)
    return along(P,stations_run)+cross[...,None]*along(side,stations_run)+rise[...,None]*along(up,stations_run)

outer=section(wall_stations,angles,R)
inner=section(wall_stations,angles,R-.42)
join_outer=section(join_stations,low_angles,R)
join_inner=section(join_stations,low_angles,R-.42)
run_outer=runout(run_stations)
run_inner=runout(run_stations,.42)
for wall,join,channel,mat,mat_run in ((outer,join_outer,run_outer,satin,satin_run),(inner,join_inner,run_inner,cavity,cavity_run)):
    mesh(T(wall),mat,edge=0,path_distance=wall_stations)
    mesh(T(np.concatenate([join,channel[1:]],axis=0)),mat_run,edge=0,
         path_distance=np.concatenate([join_stations,np.broadcast_to(run_stations[1:],(len(run_stations)-1,len(low_angles)))],axis=0))

# One rounded, elliptical hood rim follows the actual cut from rail to rail,
# without drawing a bar across the rider's path.
hood=np.linspace(rail_angle,2*np.pi-rail_angle,78)
hood_edge=section(mouth_center+bevel*np.cos(hood),hood,R-.13)
bead(hood_edge,np.full(len(hood),.49))
rails=np.concatenate([join_outer,run_outer[1:]],axis=0)
for index in (0,-1):
    edge=rails[:,index]
    bead(edge,np.full(len(edge),.43))
# A broad rolled apron drops over the end of the sheet like the reference.
# All points share one end station across the channel, with a level nose.
tail=run_outer[-1]
direction=P[-1]-P[-3]
direction[1]=0
direction/=np.linalg.norm(direction)
arc=np.linspace(0,np.radians(94),20)
apron_radius=2.35
apron_center=tail[None,:,:]+(apron_radius*np.sin(arc))[:,None,None]*direction[None,None,:]
apron_center[...,1]-=(apron_radius*(1-np.cos(arc)))[:,None]
mesh(T(apron_center),trim_metal,edge=.22)
# Concentric entrance collar and its two flange faces.
ring_idx=np.flatnonzero((stations>2)&(stations<4.5))
collar=section(stations[ring_idx,None],angles,R+.78)
mesh(T(collar),trim_metal,edge=.25)
for index in (0,-1):
    wall=np.stack((section(stations[ring_idx[index]],angles,R),collar[index]))
    mesh(T(wall),trim_metal,edge=.23)
# The short runout saddles follow the underside of the straight channel.
for j,support_station in enumerate((sill+6,length-7)):
    center=along(P,support_station)-R*along(up,support_station)
    cross=along(side,support_station)
    for sign in (-1,1):
        p=center+cross*sign*4.45
        beam_t((p[0],.25,p[2]),(p[0],center[1]-.46,p[2]),.77,'#536674',490+2*j+sign)
    beam_t(center-cross*5.9+[0,-.68,0],center+cross*5.9+[0,-.68,0],.64,'#68797D',511+j)
# Two short brackets carry the inside returns back to the landing frame.
for j,station in enumerate((148,298)):
    i=int(np.argmin(abs(stations-station)))
    center=P[i]-R*up[i]+[0,-.86,0]
    bolt=(LX-1.1,center[1],ENTRY_Z+12)
    beam_t(bolt,center,.66,'#536674',540+j)
    beam_t((bolt[0],bolt[1]-5.4,bolt[2]),center,.60,'#536674',545+j)
    beam_t(center-side[i]*3.4,center+side[i]*3.4,.62,'#68797D',550+j)
for i in range(0,len(stations)-2,3):
    SHADOWPTS.append([T(P[i]),T(P[min(i+3,len(P)-1)]),R])
SHADOWPTS.append([T(tail[0]),T(tail[-1]),2.5])

floor=P[:,1]-R*up[:,1]
assert abs(floor[0]-LY)<.12 and np.max(np.diff(floor))<.04
assert 3.8<floor[-1]<4.6 and np.min(apron_center[-1,:,1])>0
assert np.allclose(outer[-1,24:49],join_outer[0])
assert np.allclose(join_outer[-1],run_outer[0])
assert np.allclose(join_inner[-1],run_inner[0])
straight=P[stations>=opening][:,[0,2]]
cross_error=np.abs((straight[:,0]-straight[0,0])*direction[2]-(straight[:,1]-straight[0,1])*direction[0])
assert cross_error.max()<.002
apart=np.abs(stations[:,None]-stations[None,:])>65
assert np.linalg.norm(P[:,None,:]-P[None,:,:],axis=-1)[apart].min()>2*R
print('Exit projection:',np.round(scr(T(tail[12]))/K+[X0,Y0],1),'straight plan deviation:',cross_error.max())

# ------------------------------------------------------------------------------------------------ shadow (its own picture) and paint
def shadow_layer():
    G = L / L[1] * .5; lay = Image.new('L', (W, H), 0); d = ImageDraw.Draw(lay)
    for P in SHADOWPTS:
        if len(P) == 3 and np.isscalar(P[2]):
            a, b_, r = np.asarray(P[0]), np.asarray(P[1]), P[2]
            ga, gb = scr(a - G * a[1]), scr(b_ - G * b_[1]); d.line([tuple(ga), tuple(gb)], fill=170, width=max(1, int(2 * r * K * .8)))
        else:
            q = [tuple(scr(np.asarray(p) - G * np.asarray(p)[1])) for p in P]; d.polygon(q, fill=170)
    lay = lay.filter(ImageFilter.GaussianBlur(2.6 * K)); a = np.clip(np.asarray(lay, np.float32) / 255 * .42, 0, .34)   # a high sun: a short, soft shadow
    sh = np.zeros((H, W, 4), np.uint8); sh[..., :3] = (28, 50, 16); sh[..., 3] = (a * 255).astype(np.uint8)
    Image.fromarray(sh, 'RGBA').resize((W // SS, H // SS), Image.LANCZOS).save(OUT[:-4] + '_shadow.png')


shadow_layer()
for _, f in sorted(ITEMS, key=lambda t: -t[0]): f()
a = CAN[..., 3:]; rgb = np.where(a > 1e-4, CAN[..., :3] / np.maximum(a, 1e-4), 0)
img = Image.fromarray((np.concatenate([np.clip(rgb, 0, 1), a], -1) * 255).astype(np.uint8), 'RGBA').resize((W // SS, H // SS), Image.LANCZOS)
img.save(OUT)
json.dump({'anchor': [-X0 * PPU, -Y0 * PPU], 'ppu': PPU, 'size': img.size}, open(OUT[:-4] + '.json', 'w'))
print(OUT, img.size, len(ITEMS))
