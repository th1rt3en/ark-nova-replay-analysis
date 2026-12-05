"""Adventure Playground, the heart: a big old tree in the middle of the playground with a treehouse and swings.
Seven concepts, each its own tree and its own idea. python scene_trees.py NAME OUT [PPU]
NAME: oak_wrap, boab_hollow, sequoia_spiral, fig_bridge, gum_sail, linden_dance, chestnut_village.
Units = park map units, origin = the trunk's foot. The viewer looks from -z (front), the sun from the upper left."""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz, L, VIEW
import mats as M
import props as Pp

NAME = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else NAME
PPU = int(sys.argv[3]) if len(sys.argv) > 3 else 6
S = Scene(-290, 330, -370, 95, ppu=PPU, zrange=(-220, 260))
S.ground(-330, 420, -230, 300)
VDIR = nz(-VIEW)


def _o(a, h, spec=.05):
    return {'alb': np.clip(a, 0, 1), 'h': h, 'spec': spec}


# ------------------------------------------------------------------------------------------------ materials
def wood(c, seed=1, silver=.25, cracks=.5):
    hw = Pp.hardwood(c, seed=seed, silver=silver, cracks=cracks)
    return lambda u, v: hw(v, u)


def rope(c='#B79A6A'):
    c = col(c)
    def m(u, v):
        tw = .5 + .5 * np.sin(v * 2.2 + u * 3.0)
        return _o(c[None, :] * (.75 + .3 * tw[:, None]), .2 * tw, .03)
    return m


def cloth(c, seed=8):
    c = col(c)
    def m(u, v):
        n = fbm(u * .3, v * .3, seed, 3)
        return _o(c[None, :] * (.92 + .12 * n[:, None]), .02 * n, .06)
    return m


def plain(c, spec=.2):
    return M.plain(c, spec=spec)


def bark_oak(c='#5C4B3B', seed=5):
    return Pp.bark(c, seed)


def bark_smooth(c='#9C8C80', seed=6, wrinkle=.6):
    """boab / fig: smooth grey skin with soft horizontal wrinkles and a few darker streaks"""
    c = col(c)
    def m(u, v):
        n = fbm(u * .05, v * .05, seed, 4); w = .5 + .5 * np.sin(v * 1.4 + 3 * fbm(u * .08, v * .02, seed + 1, 3))
        st = np.clip((fbm(u * .3, v * .02, seed + 2, 3) - .6) * 3, 0, 1)
        a = c[None, :] * (.86 + .2 * n[:, None]) * (1 - .1 * wrinkle * w[:, None]) * (1 - .25 * st[:, None])
        return _o(a, .25 * wrinkle * w + .15 * n, .06)
    return m


def bark_fibre(c='#8E4C32', seed=7):
    """sequoia: thick, soft, deeply furrowed red-brown fibres running up the trunk"""
    c = col(c)
    def m(u, v):
        f = np.abs(np.sin(u * .9 + 2.5 * fbm(u * .05, v * .012, seed, 3)))
        n = fbm(u * .4, v * .05, seed + 1, 3)
        a = c[None, :] * (.5 + .6 * f[:, None] ** .6) * (.85 + .3 * n[:, None])
        return _o(a, .7 * f ** .6 + .2 * n, .02)
    return m


def bark_gum(seed=8):
    """river red gum: smooth, mottled in pale grey, cream-grey and ochre where the old bark has shed"""
    A, B, C = col('#C8C3B6'), col('#9C978C'), col('#B88A5A')
    def m(u, v):
        p = fbm(u * .04, v * .03, seed, 4); q = fbm(u * .05, v * .04, seed + 3, 3)
        a = A[None, :] * (1 - np.clip((p - .45) * 6, 0, 1))[:, None] + B[None, :] * np.clip((p - .45) * 6, 0, 1)[:, None]
        o = np.clip((q - .62) * 6, 0, 1)
        a = a * (1 - o[:, None]) + C[None, :] * o[:, None]
        a = a * (.92 + .1 * vnoise(u * 2, v * .5, seed + 5)[:, None])
        return _o(a, .1 * p, .08)
    return m


_TILES = {}
def leaves(c, seed, size=1.6, T=40.0, N=400):
    """Pp.leaves baked once into a mirrored tile (the full material costs a cell-noise search per point, three times)"""
    key = (c, seed, size)
    if key not in _TILES:
        g = (np.arange(N) + .5) * T / N; U, V = np.meshgrid(g, g); o = Pp.leaves(c, seed=seed, size=size, var=.26)(U.ravel(), V.ravel())
        _TILES[key] = (o['alb'].reshape(N, N, 3), np.asarray(o['h']).reshape(N, N), float(np.mean(o['spec'])))
    A, Hh, sp = _TILES[key]
    def m(u, v):
        uu = np.mod(u, 2 * T); vv = np.mod(v, 2 * T)
        uu = np.where(uu > T, 2 * T - uu, uu); vv = np.where(vv > T, 2 * T - vv, vv)
        i = np.clip((vv / T * N).astype(np.int64), 0, N - 1); j = np.clip((uu / T * N).astype(np.int64), 0, N - 1)
        return {'alb': A[i, j], 'h': Hh[i, j], 'spec': sp}
    return m


def net_keep(cell=3.2, w=.55):
    return lambda u, v: ((u % cell) < w) | ((v % cell) < w)


# ------------------------------------------------------------------------------------------------ geometry helpers
def bar(p0, p1, r, mat, caps=True):
    S.tube(np.array(p0, float), np.array(p1, float), r, mat, caps=caps)


def frustum(p0, p1, r0, r1, mat):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = p1 - p0; Lg = np.linalg.norm(d); T = d / Lg
    a = nz(np.cross(T, [0, 1.0, 0]) if abs(T[1]) < .95 else np.cross(T, [1.0, 0, 0])); b = np.cross(T, a)
    rm = max(r0, r1)
    def Pf(u, v):
        t = (v / Lg)[:, None]; r = r0 + (r1 - r0) * t; ang = (u / rm)[:, None]
        return p0 + d * t + r * (np.cos(ang) * a + np.sin(ang) * b)
    S.param(Pf, (0, 2 * np.pi * rm), (0, Lg), mat)


def ball(C, r, mat):
    Pp.sphere(S, C, r, mat)


def sweep(cf, r, mat, a0=0, a1=2 * np.pi, n=300, keep=None):
    ts = np.linspace(0, 1, n); P = cf(ts); seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    Lc = np.concatenate([[0], np.cumsum(seg)])
    def Pf(u, v):
        t = np.interp(v, Lc, ts); c = cf(t)
        T = nz(cf(np.minimum(t + 1e-3, 1)) - cf(np.maximum(t - 1e-3, 0)))
        N1 = nz(np.cross(T, [0, 1.0, 0])); N2 = np.cross(N1, T); a = u / r
        return c + r * (np.cos(a)[:, None] * N1 + np.sin(a)[:, None] * N2)
    S.param(Pf, (a0 * r, a1 * r), (0, Lc[-1]), mat, **({'keep': keep} if keep else {}))
    return P


def tri(b0, b1, apex, mat):
    b0, b1, apex = (np.array(p, float) for p in (b0, b1, apex))
    Lb = np.linalg.norm(b1 - b0); Ls = np.linalg.norm(apex - (b0 + b1) / 2)
    def Pf(u, v):
        t = np.clip(v / Ls, 0, 1)[:, None]
        return (b0 + (b1 - b0) * (u / Lb)[:, None]) * (1 - t) + apex * t
    S.param(Pf, (0, Lb), (0, Ls), mat)


def cone_roof(cx, y, cz, r, h, mat):
    def Pf(u, v):
        a = u / r; rr = r * (1 - v / np.hypot(r, h))
        return np.stack([cx + rr * np.cos(a), y + h * v / np.hypot(r, h), cz + rr * np.sin(a)], -1)
    S.param(Pf, (0, 2 * np.pi * r), (0, np.hypot(r, h)), mat)


def gable(cx, cz, w, d, y0, ridge, mat, end_mat, over=3.0):
    x0, x1 = cx - w / 2 - over, cx + w / 2 + over
    for sz in (-1, 1):
        O = np.array([x0, y0 - over * .5, cz + sz * (d / 2 + over)])
        S.quad(O, (x1 - x0, 0, 0), (0, ridge - y0 + over * .5, -sz * (d / 2 + over)), mat, flip=(sz > 0))
    for x in (cx - w / 2, cx + w / 2):
        tri((x, y0, cz - d / 2), (x, y0, cz + d / 2), (x, ridge, cz), end_mat)


def openings(base, holes):
    """holes: (u0, v0, u1, v1, colour) rectangles drawn dark on a wall (a door, windows)"""
    def m(u, v):
        o = base(u, v); a = o['alb']
        for (u0, v0, u1, v1, c) in holes:
            inn = (u > u0) & (u < u1) & (v > v0) & (v < v1)
            fr = inn & ((u < u0 + .9) | (u > u1 - .9) | (v < v0 + .9) | (v > v1 - .9))
            a = np.where(inn[:, None], col(c)[None, :], a)
            a = np.where(fr[:, None], col('#E2DCCF')[None, :] * .85, a)
        o['alb'] = a; return o
    return m


def cabin(cx, y, cz, w, d, h, wallc, roofc, roof='gable', painted=False, moss=.15):
    if painted:
        sl = Pp.painted_slat(wallc, seed=81); base = lambda u, v: sl(v, u)
    else:
        base = M.planks(wallc, pw=3.0, along='v', seed=81)
    front = openings(base, [(w / 2 - 4.5, 0, w / 2 + 4.5, h * .72, '#2E2218'), (w * .74, h * .45, w * .74 + 7, h * .8, '#2B3A3E')])
    side = openings(base, [(d / 2 - 3.5, h * .42, d / 2 + 3.5, h * .78, '#2B3A3E')])
    S.box(cx - w / 2, y, cz - d / 2, w, h, d, {'front': front, 'right': side, '*': base, 'top': base})
    rm = M.shingles(roofc, rh=2.6, tw=3.6, seed=83, moss=moss)
    if roof == 'gable': gable(cx, cz, w, d, y + h, y + h + d * .5, rm, base)
    else: cone_roof(cx, y + h, cz, max(w, d) * .72, d * .7, rm)


def deck_box(x0, x1, z0, z1, y, c='#9C7A52'):
    S.box(x0, y - 2.2, z0, x1 - x0, 2.2, z1 - z0, {'*': wood('#7E5E40', 71), 'top': wood(c, 72, .35)})


def rail_line(p0, p1, y, mat, h=10, n=None):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    n = n or max(2, int(np.linalg.norm(p1 - p0) / 7) + 1)
    for t in np.linspace(0, 1, n):
        p = p0 + (p1 - p0) * t; bar((p[0], y, p[1]), (p[0], y + h, p[1]), .55, mat)
    bar((p0[0], y + h, p0[1]), (p1[0], y + h, p1[1]), .8, mat)


def ring_deck(cx, cz, r_in, r_out, y, rail=True, posts=0, c='#9C7A52'):
    dm = wood(c, 74, .35)
    S.disk(cx, y, cz, r_out, lambda u, v: dm(v, u), r0=r_in)
    def edge(u, v):
        a = u / r_out
        return np.stack([cx + r_out * np.cos(a), y - v, cz + r_out * np.sin(a)], -1)
    S.param(edge, (0, 2 * np.pi * r_out), (0, 2.4), wood('#7E5E40', 75))
    rm = wood('#7A5A3C', 76, .3)
    if rail:
        for a in np.linspace(0, 2 * np.pi, int(2 * np.pi * r_out / 7))[:-1]:
            bar((cx + (r_out - 1) * np.cos(a), y, cz + (r_out - 1) * np.sin(a)), (cx + (r_out - 1) * np.cos(a), y + 10, cz + (r_out - 1) * np.sin(a)), .5, rm)
        def top(u, v):
            a = u / r_out; rr = r_out - 1 + v * 0
            return np.stack([cx + rr * np.cos(a), y + 10 + v, cz + rr * np.sin(a)], -1)
        S.param(top, (0, 2 * np.pi * r_out), (0, 1.3), rm)
    for a in np.linspace(0, 2 * np.pi, posts + 1)[:-1] if posts else []:
        x, z = cx + (r_out - 4) * np.cos(a), cz + (r_out - 4) * np.sin(a)
        bar((x, 0, z), (x, y - 2, z), 1.5, wood('#6E5236', 77))


def ladder(p0, p1, y0, y1, mat, rung=4.5, rr=.5, side=.7):
    for (x, z) in (p0, p1): bar((x, y0, z), (x, y1, z), side, mat, caps=False)
    for yy in np.arange(y0 + 3, y1, rung): bar((p0[0], yy, p0[1]), (p1[0], yy, p1[1]), rr, mat)


def spiral_stair(cx, cz, r0, r1, y0, y1, turns, a0, mat, rail=True):
    n = int((y1 - y0) / 4.2)
    for i in range(n):
        t = (i + .5) / n; a = a0 + t * turns * 2 * np.pi; y = y0 + (y1 - y0) * t
        rm = (r0 + r1) / 2; e = np.array([np.cos(a), 0, np.sin(a)]); tg = np.array([-np.sin(a), 0, np.cos(a)])
        S.obox((cx + rm * e[0], y, cz + rm * e[2]), [e, np.array([0, 1.0, 0]), tg], ((r1 - r0) / 2, .9, 3.4), mat)
    if rail:
        def hel(t):
            a = a0 + t * turns * 2 * np.pi
            return np.stack([cx + (r1 - .5) * np.cos(a), y0 + (y1 - y0) * t + 10, cz + (r1 - .5) * np.sin(a)], -1)
        sweep(hel, .7, wood('#7A5A3C', 78))
        for i in range(0, n, 3):
            t = (i + .5) / n; a = a0 + t * turns * 2 * np.pi; y = y0 + (y1 - y0) * t
            bar((cx + (r1 - .5) * np.cos(a), y, cz + (r1 - .5) * np.sin(a)), (cx + (r1 - .5) * np.cos(a), y + 10, cz + (r1 - .5) * np.sin(a)), .45, wood('#7A5A3C', 79))


def catenary(p0, p1, sag):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    return lambda t: p0[None, :] + (p1 - p0)[None, :] * t[:, None] - np.array([0, 1.0, 0])[None, :] * (sag * 4 * t * (1 - t))[:, None]


def rope_bridge(p0, p1, sag=6, w=9):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = p1 - p0; side = nz(np.cross(d, [0, 1.0, 0])) * w / 2
    c = catenary(p0, p1, sag)
    n = int(np.linalg.norm(d) / 3.2)
    pk = wood('#9C7A52', 91, .35)
    for i in range(n):
        t = np.array([(i + .5) / n]); p = c(t)[0]
        T = nz(c(t + .01)[0] - c(t - .01)[0]); E = nz(side); U = np.cross(E, T)
        S.obox(p, [T, U, E], (1.2, .5, w / 2), pk)
    rp = rope()
    for s in (-1, 1):
        q0, q1 = p0 + side * s, p1 + side * s
        sweep(catenary(q0 + [0, 10, 0], q1 + [0, 10, 0], sag * .7), .45, rp)
        for t in np.linspace(.1, .9, 7):
            a = catenary(q0, q1, sag)(np.array([t]))[0]; b = catenary(q0 + [0, 10, 0], q1 + [0, 10, 0], sag * .7)(np.array([t]))[0]
            bar(a, b, .3, rp, caps=False)


def plank_swing(top, seat_y=13, w=13, seed=0):
    x, y, z = top
    for dz in (-4.5, 4.5): bar((x, y, z + dz), (x, seat_y, z + dz), .45, rope(), caps=False)
    S.box(x - w / 2, seat_y - 1.6, z - 5.5, w, 1.6, 11, wood('#8C6A44', 61 + seed, .2))


def tyre_swing(top, seat_y=14):
    x, y, z = top
    bar((x, y, z), (x, seat_y + 12, z), .5, rope(), caps=False)
    for a in (0, 2.1, 4.2): bar((x, seat_y + 12, z), (x + 8 * np.cos(a), seat_y + 1, z + 8 * np.sin(a)), .35, plain('#55595E', .4), caps=False)
    def tor(u, v):
        a, b = u / 8.5, v / 3.2
        return np.stack([x + (8.5 + 3.2 * np.cos(b)) * np.cos(a), seat_y + 3.2 * np.sin(b), z + (8.5 + 3.2 * np.cos(b)) * np.sin(a)], -1)
    S.param(tor, (0, 2 * np.pi * 8.5), (0, 2 * np.pi * 3.2), plain('#2E2C2A', .15))


def nest_swing(top, seat_y=14, R=13):
    x, y, z = top
    for a in (.4, 2.0, 3.6, 5.2): bar((x + 3 * np.cos(a), y, z + 3 * np.sin(a)), (x + R * np.cos(a), seat_y, z + R * np.sin(a)), .4, rope('#C9B08A'), caps=False)
    def tor(u, v):
        a, b = u / R, v / 1.8
        return np.stack([x + (R + 1.8 * np.cos(b)) * np.cos(a), seat_y + 1.8 * np.sin(b), z + (R + 1.8 * np.cos(b)) * np.sin(a)], -1)
    S.param(tor, (0, 2 * np.pi * R), (0, 2 * np.pi * 1.8), plain('#C8402E', .25))
    S.disk(x, seat_y, z, R - 1, rope('#D9C9A0'), keep=lambda u, v: ((u % 2.4) < .5) | ((v % 2.4) < .5))


def disc_rope_swing(top, seat_y=16):
    x, y, z = top
    bar((x, y, z), (x, seat_y, z), .6, rope(), caps=False)
    for yy in np.arange(seat_y + 14, y - 10, 18): ball((x, yy, z), 1.3, rope())
    S.cylinder(x, z, 5.5, seat_y - 2, seat_y, plain('#C8402E', .3)); S.disk(x, seat_y, z, 5.5, plain('#C8402E', .3))


# ------------------------------------------------------------------------------------------------ trees
def trunk(h, r_of, bark, n_twist=0.0):
    rmax = 60
    def Pf(u, v):
        a = u / rmax; r = r_of(a, v)
        return np.stack([r * np.cos(a + n_twist * v), v, r * np.sin(a + n_twist * v)], -1)
    S.param(Pf, (0, 2 * np.pi * rmax), (0, h), bark)


def limb_path(p0, d0, length, up, wig, rng, segs=5):
    pts = [np.array(p0, float)]; d = nz(np.array(d0, float))
    for i in range(segs):
        d = nz(d + rng.normal(0, wig, 3) + np.array([0, up, 0]))
        pts.append(pts[-1] + d * length / segs)
    return pts, d


def grow(p0, d0, length, r0, depth, sp, rng, tips, bark):
    pts, d = limb_path(p0, d0, length, sp['up'], sp['wig'], rng)
    rs = np.linspace(r0, r0 * sp['taper'], len(pts))
    for i in range(len(pts) - 1):
        frustum(pts[i], pts[i + 1], rs[i], rs[i + 1], bark)
        if i: ball(pts[i], rs[i] * 1.02, bark)
    if depth == 0 or rs[-1] < 1.2:
        tips.append((pts[-1], d)); return
    for k in range(sp['kids']):
        ang = 2 * np.pi * k / sp['kids'] + rng.uniform(-.5, .5)
        ax = nz(np.cross(d, [0, 1.0, 0]) if abs(d[1]) < .95 else np.array([1.0, 0, 0])); bx = np.cross(d, ax)
        nd = nz(d * np.cos(sp['fork']) + np.sin(sp['fork']) * (np.cos(ang) * ax + np.sin(ang) * bx))
        start = pts[-1] if k == 0 or len(pts) < 4 else pts[-2]
        grow(start, nd, length * sp['shrink'] * rng.uniform(.8, 1.15), rs[-1] * .9, depth - 1, sp, rng, tips, bark)


def clump(C, R, mat, sq=.75, seed=0):
    C = np.array(C, float)
    def Pf(u, v):
        th, ph = u / R, v / R
        n = np.stack([np.sin(ph) * np.cos(th), np.cos(ph), np.sin(ph) * np.sin(th)], -1)
        s1, s2 = seed * .37, seed * 1.13
        b = 1 + .13 * np.sin(3 * th + s1) * np.sin(2 * ph + s2) + .09 * np.sin(5 * th + 2 * ph + s2) + .05 * np.sin(9 * th - 4 * ph + s1)
        return C + R * b[:, None] * n * np.array([1, sq, 1])
    def keep(u, v):
        th, ph = u / R, v / R
        n = np.stack([np.sin(ph) * np.cos(th), np.cos(ph), np.sin(ph) * np.sin(th)], -1)
        return (n @ VDIR > -.3) | (n @ L > -.3)
    S.param(Pf, (0, 2 * np.pi * R), (0.02, np.pi * R), mat, keep=keep)


def crown(tips, sp, rng, avoid=None):
    mats = [leaves(c, 13 + i) for i, c in enumerate(sp['leaf'])]
    for i, (p, d) in enumerate(tips):
        for j in range(sp['per']):
            q = p + rng.normal(0, sp['clump'] * .45, 3) + d * sp['clump'] * .3
            q[1] = max(q[1], sp['crown_min'])
            if avoid is not None and avoid(q): continue
            R = sp['clump'] * rng.uniform(.75, 1.2)
            m = mats[0] if q[1] > np.median([t[0][1] for t in tips]) or len(mats) == 1 else mats[1]
            if q[2] > 30 and len(mats) > 2: m = mats[2]
            clump(q, R, m, sp.get('sq', .75), seed=i * 7 + j)


def tree(sp, seed, avoid=None):
    rng = np.random.default_rng(seed)
    bark = sp['bark']
    trunk(sp['h'], sp['r_of'], bark)
    tips = []
    top = np.array([0, sp['h'] - 2, 0.0])
    for k in range(sp['limbs']):
        a = 2 * np.pi * k / sp['limbs'] + sp.get('a0', 0) + rng.uniform(-.25, .25)
        el = rng.uniform(*sp['spread'])
        d = np.array([np.cos(a) * np.sin(el), np.cos(el), np.sin(a) * np.sin(el) * sp.get('zk', 1)])
        y0 = top + np.array([0, -rng.uniform(0, sp.get('stagger', 0)), 0])
        grow(y0 + d * sp['rtop'] * .6, d, sp['len'] * rng.uniform(.85, 1.15), sp['rlimb'], sp['depth'], sp, rng, tips, bark)
    crown(tips, sp, rng, avoid)
    return tips


def flare(r0, top_r, h, k=.45, lobes=6, ph=0.0):
    return lambda a, v: (r0 + (top_r - r0) * np.clip(v / h, 0, 1)) * (1 + k * np.exp(-v / 14) * (.55 + .45 * np.cos(lobes * a + ph))) + .6 * np.sin(a * 3 + v * .05)


def swing_limb(p0, p1, r0, r1, bark, mid_lift=4):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    m = (p0 + p1) / 2 + [0, mid_lift, 0]
    frustum(p0, m, r0, (r0 + r1) / 2, bark); ball(m, (r0 + r1) / 2, bark); frustum(m, p1, (r0 + r1) / 2, r1, bark)
    return lambda t: (p0 + (m - p0) * 2 * t) if t < .5 else (m + (p1 - m) * (2 * t - 1))


OAK = dict(h=82, r_of=flare(25, 19, 82, .5, 7), rtop=19, limbs=5, spread=(.85, 1.25), len=118, rlimb=10, depth=2, kids=3, fork=.55, shrink=.58,
           taper=.55, up=.06, wig=.14, clump=27, per=2, crown_min=125, leaf=['#5A7E34', '#4A6C2C', '#43632A'], sq=.72)


# 1 the old oak: a deck all round the trunk, a cabin on it, a stair winding up round the trunk; two swings on a long low limb
def oak_wrap():
    sp = dict(OAK, bark=bark_oak('#5A4A3A', 21))
    tree(sp, 3, avoid=lambda q: q[1] < 140 and q[2] < -20)
    ring_deck(0, 0, 18, 48, 78, rail=True)
    for a in np.linspace(0, 2 * np.pi, 7)[:-1]:
        bar((19 * np.cos(a), 46, 19 * np.sin(a)), (44 * np.cos(a), 76, 44 * np.sin(a)), 1.4, wood('#6E5236', 31))
    cabin(-6, 78, -32, 40, 24, 26, '#9A7048', '#A04A38')
    spiral_stair(0, 0, 23, 37, 2, 76, .85, np.pi * .35, wood('#9C7A52', 32))
    f = swing_limb((14, 96, -4), (165, 104, -18), 9, 3.2, sp['bark'])
    plank_swing(tuple(f(.55) - [0, 2, 0]), seed=1); plank_swing(tuple(f(.78) - [0, 2, 0]), seed=2)


# 2 the boab: a door into its hollow trunk, a ladder up the outside to a crow's nest among the stubby branches; a tyre swing
def boab_hollow():
    bk = bark_smooth('#A09084', 22, .8)
    def hollow(u, v):
        o = bk(u, v); a = (u / 60) % (2 * np.pi)
        door = (np.abs(a - 1.5 * np.pi) < .28) & (v < 26 - 9 * np.abs(a - 1.5 * np.pi) / .28 * 0) & (v < 30 * np.sqrt(np.clip(1 - ((a - 1.5 * np.pi) / .28) ** 2, 0, 1)))
        win = (np.hypot((a - 1.25 * np.pi) * 40, v - 58) < 5.5)
        o['alb'] = np.where((door | win)[:, None], col('#241A12')[None, :], o['alb']); return o
    sp = dict(h=112, r_of=lambda a, v: 36 * (1 + .32 * np.sin(np.pi * np.clip(v / 112, 0, 1) * .85 + .15)) * (1 + .05 * np.cos(5 * a)) - 8 * np.clip((v - 96) / 16, 0, 1),
              rtop=22, limbs=7, spread=(.6, 1.2), len=62, rlimb=8, depth=1, kids=3, fork=.6, shrink=.6, taper=.4, up=.12, wig=.18,
              clump=16, per=3, crown_min=120, leaf=['#7FA04A', '#6E9040'], sq=.7, bark=hollow)
    tree(sp, 5)
    ring_deck(0, -6, 0, 30, 116, rail=True)
    for a in (.8, 2.4, 3.9, 5.5): bar((26 * np.cos(a), 116, -6 + 26 * np.sin(a)), (26 * np.cos(a), 138, -6 + 26 * np.sin(a)), .9, wood('#6E5236', 33))
    cone_roof(0, 138, -6, 32, 18, M.shingles('#4E7656', rh=2.6, tw=3.6, seed=34, moss=.2))
    bar((0, 155, -6), (0, 166, -6), .5, wood('#6E5236', 35)); S.quad((0, 166, -6), (11, -3, 0), (0, -6, 0), cloth('#E9662A'))
    ladder((40, -14), (40, -4), 0, 116, wood('#7A5A3C', 36), rung=5)
    f = swing_limb((-20, 118, -4), (-120, 124, -14), 7, 3, bk, 6)
    tyre_swing(tuple(f(.7) - [0, 2, 0])); plank_swing(tuple(f(.92) - [0, 2, 0]), seed=3)


# 3 the giant sequoia: a hexagonal lookout cabin high on the trunk, a long spiral stair round it, a fire pole down; a Tarzan rope swing
def sequoia_spiral():
    bk = bark_fibre('#94502F', 23)
    sp = dict(h=300, r_of=lambda a, v: (34 - 24 * np.clip(v / 300, 0, 1)) * (1 + .4 * np.exp(-v / 18) * (.55 + .45 * np.cos(6 * a))), bark=bk)
    trunk(sp['h'], sp['r_of'], bk)
    rng = np.random.default_rng(9)
    mats = [leaves('#3F6239', 41, 1.4), leaves('#365632', 42, 1.4), leaves('#4A6E3E', 43, 1.4)]
    for y in np.arange(150, 296, 13):
        t = (y - 150) / 146
        for k in range(5):
            a = rng.uniform(0, 2 * np.pi); ln = 72 * (1 - t) + 18
            p0 = np.array([0, y, 0.0]); d = np.array([np.cos(a), -.18 + .2 * t, np.sin(a)])
            p1 = p0 + nz(d) * ln
            if p1[2] < -10 and y < 200: continue
            frustum(p0, p1, 3.4 * (1 - t) + 1.2, .9, bk)
            for s in (.5, .85):
                q = p0 + (p1 - p0) * s
                clump(q - [0, 3, 0], (13 + 6 * (1 - t)) * rng.uniform(.8, 1.15), mats[rng.integers(0, 3)], .55, seed=int(y * 3 + k))
    clump((0, 304, 0), 12, mats[0], 1.2, 99)
    # the lookout
    ring_deck(0, 0, 20, 44, 148, rail=True)
    for a in np.linspace(0, 2 * np.pi, 7)[:-1]: bar((16 * np.cos(a), 118, 16 * np.sin(a)), (37 * np.cos(a), 146, 37 * np.sin(a)), 1.3, wood('#6E5236', 37))
    hx = [(-22 + 18 * np.cos(a), -34 + 14 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 7)[:-1]]
    wl = M.planks('#B08458', pw=3.0, along='v', seed=38)
    for i in range(6):
        a, b = np.array(hx[i]), np.array(hx[(i + 1) % 6]); d = b - a; w = np.linalg.norm(d); e = np.array([d[0] / w, 0, d[1] / w])
        m = openings(wl, [(w / 2 - 3.5, 8, w / 2 + 3.5, 16, '#2B3A3E')]) if i in (1, 2) else wl
        S.obox(((a[0] + b[0]) / 2, 160, (a[1] + b[1]) / 2), [e, np.array([0, 1.0, 0]), np.array([-e[2], 0, e[0]])], (w / 2, 12, .5), m)
    cone_roof(-22, 172, -34, 24, 16, M.shingles('#3E5F45', rh=2.6, tw=3.6, seed=39, moss=.25))
    spiral_stair(0, 0, 30, 42, 2, 146, 1.7, np.pi * .2, wood('#9C7A52', 40))
    bar((34, 0, -30), (34, 148, -30), .8, plain('#8E9296', .5))
    bar((-30, 196, -8), (-108, 192, -14), 4.5, bk)
    disc_rope_swing((-100, 192, -14))


# 4 the Moreton Bay fig: buttress roots that make hideouts, a long cabin across two low limbs, hanging aerial roots; three swings in a row
def fig_bridge():
    bk = bark_smooth('#8E877C', 24, .5)
    sp = dict(h=70, r_of=lambda a, v: 26 * (1 + 1.5 * np.exp(-v / 22) * np.clip(np.cos(5 * a + .4), 0, 1) ** 3) + 1.2 * np.sin(a * 9), rtop=24, limbs=6,
              spread=(1.1, 1.38), len=125, rlimb=11, depth=2, kids=3, fork=.55, shrink=.6, taper=.5, up=.04, wig=.1, clump=29, per=2, crown_min=120,
              leaf=['#3F6A2E', '#355C28', '#2F5224'], sq=.6, bark=bk, a0=.3)
    tips = tree(sp, 11, avoid=lambda q: q[1] < 130 and q[2] < -30)
    rng = np.random.default_rng(4)
    for (p, d) in tips[::3]:
        if p[1] > 100 and abs(p[2]) < 120: bar((p[0], p[1] - 8, p[2]), (p[0] + rng.uniform(-2, 2), 0, p[2]), .7, bk, caps=False)
    for a in (2.2, 4.0, 5.6): S.quad((40 * np.cos(a), 0.2, 40 * np.sin(a)), (6, 0, 0), (0, 14, 0), plain('#1E1610'))
    # two low limbs to the front left carry a long cabin
    for z in (-30, -52): frustum((-10, 62, z * .4), (-110, 70, z), 7, 4, bk)
    deck_box(-104, -24, -60, -22, 72)
    cabin(-64, 72, -41, 58, 24, 24, '#8E6A46', '#7A4E3A')
    ladder((-30, -62), (-22, -62), 0, 72, rope(), rung=5)
    f = swing_limb((18, 82, -2), (175, 88, -26), 10, 4, bk, 3)
    for i, t in enumerate((.5, .66, .82)):
        (plank_swing if i != 1 else tyre_swing)(tuple(f(t) - [0, 3, 0]), **({'seed': i} if i != 1 else {}))


# 5 the river red gum: two open platforms at different heights joined by a net bridge, a shade sail, a climbing net; a nest swing and a hammock
def gum_sail():
    bk = bark_gum(25)
    sp = dict(h=64, r_of=lambda a, v: (20 - 5 * np.clip(v / 64, 0, 1)) * (1 + .3 * np.exp(-v / 12) * (.5 + .5 * np.cos(4 * a))), rtop=15, limbs=4,
              spread=(.6, 1.15), len=130, rlimb=9, depth=2, kids=2, fork=.6, shrink=.62, taper=.45, up=.08, wig=.3, clump=21, per=4, crown_min=130,
              leaf=['#7D8C55', '#6C7C4A', '#8A9860'], sq=.62, bark=bk, stagger=10)
    tree(sp, 21, avoid=lambda q: q[1] < 150 and q[2] < -10)
    # low platform left, high platform right-front
    deck_box(-70, -22, -46, -12, 58); rm = wood('#7A5A3C', 51)
    for (x, z) in ((-68, -44), (-24, -44), (-68, -14)): bar((x, 0, z), (x, 56, z), 1.4, wood('#6E5236', 52))
    rail_line((-70, -46), (-22, -46), 58, rm)
    deck_box(18, 66, -50, -14, 86)
    for (x, z) in ((20, -48), (64, -48), (64, -16)): bar((x, 0, z), (x, 84, z), 1.5, wood('#6E5236', 53))
    rail_line((18, -50), (66, -50), 86, rm); rail_line((66, -50), (66, -14), 86, rm)
    for (x, z) in ((18, -50), (66, -14)): bar((x, 86, z), (x, 120, z), 1, wood('#6E5236', 54))
    tri((18, 120, -50), (66, 116, -14), (66, 126, -50), cloth('#E9662A'))
    rope_bridge((-22, 58, -30), (18, 86, -32), sag=5, w=8)
    sweep(lambda t: np.stack([-46 + 0 * t, 58 - 58 * t, -46 - 38 * t], -1), 10, rope('#C9B08A'), a0=np.pi * .5, a1=np.pi * 1.5, keep=net_keep())
    f = swing_limb((-10, 104, 0), (-150, 112, -10), 8, 3, bk, 6)
    nest_swing(tuple(f(.72) - [0, 2, 0]))
    sweep(catenary((-80, 40, 30), (-130, 40, 24), 10), 3.5, cloth('#3E78B8'), a0=np.pi, a1=2 * np.pi)
    bar((-130, 0, 24), (-130, 46, 24), 1.4, wood('#6E5236', 55))


# 6 the dance linden: a round wooden floor built into the crown on posts all round the trunk, a straight stair up; swings on the outer limbs
def linden_dance():
    bk = bark_oak('#6A5A48', 26)
    sp = dict(h=60, r_of=flare(22, 18, 60, .35, 6), rtop=18, limbs=6, spread=(.55, 1.05), len=125, rlimb=9, depth=2, kids=3, fork=.5, shrink=.6,
              taper=.5, up=.1, wig=.12, clump=26, per=2, crown_min=110, leaf=['#6C9A3C', '#5A8634', '#7AA646'], sq=.78, bark=bk)
    tree(sp, 31)
    R = 70
    ring_deck(0, 0, 18, R, 62, rail=True, posts=10)
    for a in np.linspace(0, 2 * np.pi, 11)[:-1]:
        bar((19 * np.cos(a), 61, 19 * np.sin(a)), ((R - 4) * np.cos(a), 61, (R - 4) * np.sin(a)), 1.6, wood('#6E5236', 61))
    st = wood('#9C7A52', 62)
    for i in range(14):
        y = 2 + i * 4.3; x = 76 - i * 0
        S.box(30, y, -R - 50 + i * 3.6, 16, 1.4, 4.2, st)
    for x in (30, 46):
        bar((x, 0, -R - 50), (x, 62, -R + .4), .9, wood('#6E5236', 63)); bar((x, 10, -R - 50), (x, 72, -R + .4), .7, wood('#7A5A3C', 64))
    f = swing_limb((-14, 98, 6), (-165, 104, 0), 8, 3, bk, 5)
    plank_swing(tuple(f(.72) - [0, 2, 0]), seed=4); plank_swing(tuple(f(.9) - [0, 2, 0]), seed=5)


# 7 the horse chestnut village: three little huts at different heights, a rope bridge, ladders, a slide down from the lowest
def chestnut_village():
    bk = bark_oak('#5E4E40', 27)
    sp = dict(h=78, r_of=flare(23, 18, 78, .4, 5), rtop=18, limbs=5, spread=(.8, 1.2), len=120, rlimb=10, depth=2, kids=3, fork=.55, shrink=.58,
              taper=.55, up=.07, wig=.14, clump=26, per=2, crown_min=140, leaf=['#4E7A30', '#426A2A', '#58863A'], sq=.72, bark=bk)
    tree(sp, 41, avoid=lambda q: q[1] < 160 and q[2] < -10)
    # hut A: low, front left, a cone roof
    deck_box(-82, -40, -50, -18, 50)
    for (x, z) in ((-80, -48), (-42, -48), (-80, -20)): bar((x, 0, z), (x, 48, z), 1.4, wood('#6E5236', 71))
    cabin(-61, 50, -34, 22, 20, 18, '#A0764A', '#B0563A', roof='cone')
    # hut B: right, a gable roof, against the trunk
    deck_box(14, 64, -46, -12, 82)
    for (x, z) in ((62, -44), (62, -14)): bar((x, 0, z), (x, 80, z), 1.5, wood('#6E5236', 72))
    cabin(40, 82, -30, 30, 22, 22, '#6E8A5A', '#3F5E45', painted=True)
    # hut C: high at the back left, a lookout
    deck_box(-50, -14, 6, 36, 128)
    cabin(-32, 128, 22, 20, 18, 16, '#A0764A', '#3F6E8E', roof='cone')
    rope_bridge((-40, 50, -36), (14, 82, -30), sag=6, w=8)
    ladder((-12, -16), (-6, -16), 82, 128, wood('#7A5A3C', 73), rung=4.5)
    ladder((-90, -40), (-90, -30), 0, 50, wood('#7A5A3C', 74), rung=5)
    sm = plain('#C9CCD0', .6)
    p0, p1 = np.array([-60, 50, -50.0]), np.array([-60, 3, -110.0])
    sweep(lambda t: p0[None, :] + (p1 - p0)[None, :] * t[:, None] + np.array([0, 1, 0])[None, :] * (6 * np.sin(np.pi * t))[:, None], 6, sm, a0=np.pi, a1=2 * np.pi)
    f = swing_limb((16, 98, 8), (160, 104, -10), 9, 3, bk, 4)
    plank_swing(tuple(f(.78) - [0, 2, 0]), seed=6)
    x, y, z = f(.58); bar((x, y, z), (x, 10, z), .6, rope(), caps=False)
    for yy in np.arange(16, y - 6, 10): ball((x, yy, z), 1.4, rope())


BUILD = {k: v for k, v in globals().items() if k in ('oak_wrap', 'boab_hollow', 'sequoia_spiral', 'fig_bridge', 'gum_sail', 'linden_dance', 'chestnut_village')}
BUILD[NAME]()
OUT_PPU = PPU // 2
img = S.render(out_ppu=OUT_PPU, edge=.24)
img.save(OUT + '.png')
json.dump({'anchor': S.anchor(OUT_PPU), 'ppu': OUT_PPU, 'size': img.size}, open(OUT + '.json', 'w'))
print(OUT, img.size)
