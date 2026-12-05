"""Adventure Playground drafts (batch 1): the tower with the tube slide, the treehouse tree with its swings, the sandbox.
python scene_playground.py NAME OUT [PPU]   NAME e.g. tower_t1, tree_h2, sand_s3. Units = park map units; the origin is the
piece's ground point (where it stands on the map). Drafts: simpler than the finished sprites, same renderer and light."""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz
import mats as M
import props as Pp

NAME = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else NAME
PPU = int(sys.argv[3]) if len(sys.argv) > 3 else 5
KIND = NAME.split('_')[0]
EXT = {'tower': (-125, 105, -190, 40), 'tree': (-120, 175, -265, 45), 'sand': (-95, 120, -110, 55)}
S = Scene(*EXT[KIND], ppu=PPU, zrange=(-140, 200))
S.ground(-200, 260, -120, 220)


# ------------------------------------------------------------------------------------------------ materials
def _o(a, h, spec=.05):
    return {'alb': np.clip(a, 0, 1), 'h': h, 'spec': spec}


def steel(c, seed=1):
    c = col(c)
    def m(u, v):
        n = fbm(u * .3, v * .3, seed, 3); f = vnoise(u * 3, v * 3, seed + 1)
        scuff = np.clip((fbm(u * .2, v * .9, seed + 2, 3) - .64) * 5, 0, 1) * .35
        a = c[None, :] * (.92 + .14 * n[:, None]) * (1 - scuff[:, None]) + col('#8E9296')[None, :] * scuff[:, None]
        return _o(a, .03 * f, .4)
    return m


def wood(c, seed=1, silver=.25, cracks=.5):
    hw = Pp.hardwood(c, seed=seed, silver=silver, cracks=cracks)
    return lambda u, v: hw(v, u)                      # grain along v


def diag_panel(c, w, h, seed=1, frame=1.7, bw=2.3):
    """the tower's panels: a frame of boards round diagonal boards (as on the photo)"""
    base = Pp.hardwood(c, seed=seed, silver=.18, cracks=.3)
    def m(u, v):
        inner = (u > frame) & (u < w - frame) & (v > frame) & (v < h - frame)
        d = (u + v) / 1.414
        k = d % bw
        gap = inner & (k < .22)
        edge = ~inner & ((np.abs(u - frame) < .18) | (np.abs(u - (w - frame)) < .18) | (np.abs(v - frame) < .18) | (np.abs(v - (h - frame)) < .18))
        o = base(np.where(inner, d * 3, np.where((u < frame) | (u > w - frame), v, u)), np.where(inner, (u - v) / 1.414, np.where((u < frame) | (u > w - frame), u, v)))
        a = o['alb'] * np.where(inner[:, None], .93 + .1 * _hash(np.floor(d / bw), np.floor(d / bw) * 0 + 3, seed)[:, None], 1.04)
        a = np.where((gap | edge)[:, None], a * .45, a)
        return _o(a, o['h'] - .25 * (gap | edge), .05)
    return m


def tube_metal(c='#C8CCD0', seed=3, band=5.0):
    c = col(c)
    def m(u, v):                                       # u round, v along
        r = (v % band) < .5
        n = fbm(u * .2, v * .1, seed, 3)
        a = c[None, :] * (.86 + .2 * n[:, None])
        a = np.where(r[:, None], a * .62, a)
        return _o(a, -.3 * r, .7)
    return m


def plastic(c, seed=4):
    c = col(c)
    def m(u, v):
        n = fbm(u * .15, v * .15, seed, 3)
        return _o(c[None, :] * (.93 + .1 * n[:, None]), .01 * n, .45)
    return m


def sand(seed=5, c='#D9BE86'):
    c = col(c)
    def m(u, v):
        n = fbm(u * .08, v * .08, seed, 4); f = vnoise(u * 2.5, v * 2.5, seed + 1); g = vnoise(u * 9, v * 9, seed + 2)
        a = c[None, :] * (.88 + .18 * n[:, None]) * (.96 + .06 * f[:, None]) * (.99 + .02 * g[:, None])
        return _o(a, .1 * n + .02 * f, .02)
    return m


def rope(c='#B79A6A', seed=6):
    c = col(c)
    def m(u, v):
        tw = .5 + .5 * np.sin((v * 2.2 + u * 3.0))
        return _o(c[None, :] * (.75 + .3 * tw[:, None]), .2 * tw, .03)
    return m


def thatch(c='#B79458', seed=7):
    c = col(c)
    def m(u, v):                                       # straw along v (down the slope)
        s = vnoise(u * 2.2, v * .15, seed); t = fbm(u * .4, v * .4, seed + 1, 3)
        a = c[None, :] * (.7 + .4 * s[:, None]) * (.9 + .15 * t[:, None])
        return _o(a, .4 * s, .03)
    return m


def cloth(c, seed=8):
    c = col(c)
    def m(u, v):
        n = fbm(u * .3, v * .3, seed, 3)
        return _o(c[None, :] * (.92 + .12 * n[:, None]), .02 * n, .06)
    return m


BARK = Pp.bark('#5E4C3A', seed=11)
ENDG = Pp.endgrain('#C29A6A', 12)


# ------------------------------------------------------------------------------------------------ helpers
def wall(p0, p1, y0, y1, mat_of_wh, t=.8, out=None):
    """a thin vertical panel from ground point p0 to p1 (x, z), y0..y1; mat_of_wh(w, h) gives its material"""
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = p1 - p0; w = np.linalg.norm(d); e = np.array([d[0] / w, 0, d[1] / w])
    nrm = np.array([-e[2], 0, e[0]])
    C = np.array([(p0[0] + p1[0]) / 2, (y0 + y1) / 2, (p0[1] + p1[1]) / 2])
    m = mat_of_wh(w, y1 - y0)
    S.obox(C, [e, np.array([0, 1.0, 0]), nrm], (w / 2, (y1 - y0) / 2, t / 2), {'front': m, 'back': m, '*': m})


def bar(p0, p1, r, mat, caps=True):
    S.tube(np.array(p0, float), np.array(p1, float), r, mat, caps=caps)


def sweep(cf, r, mat, t0=0.0, t1=1.0, a0=0, a1=2 * np.pi, n=400):
    """a tube along the centre line cf(t) (t 0..1 -> (n,3)); u = angle * r, v = length along"""
    ts = np.linspace(t0, t1, n); P = cf(ts); seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    Lc = np.concatenate([[0], np.cumsum(seg)]); Ltot = Lc[-1]
    def Pf(u, v):
        t = np.interp(v, Lc, ts)
        c = cf(t); dt = 1e-3
        T = nz(cf(np.minimum(t + dt, t1)) - cf(np.maximum(t - dt, t0)))
        up = np.array([0, 1.0, 0])
        N1 = nz(np.cross(T, up)); N2 = np.cross(N1, T)
        a = u / r
        return c + r * (np.cos(a)[:, None] * N1 + np.sin(a)[:, None] * N2)
    S.param(Pf, (a0 * r, a1 * r), (0, Ltot), mat)
    return P


def tri(b0, b1, apex, mat):
    b0, b1, apex = (np.array(p, float) for p in (b0, b1, apex))
    Lb = np.linalg.norm(b1 - b0); mid = (b0 + b1) / 2; Ls = np.linalg.norm(apex - mid)
    def Pf(u, v):
        t = np.clip(v / Ls, 0, 1)[:, None]
        base = b0 + (b1 - b0) * (u / Lb)[:, None]
        return base * (1 - t) + apex * t
    S.param(Pf, (0, Lb), (0, Ls), mat)


def pyramid(cx, cz, half, y0, apex_y, mat, over=0.0):
    h = half + over
    c = [(cx - h, cz - h), (cx + h, cz - h), (cx + h, cz + h), (cx - h, cz + h)]
    A = (cx, apex_y, cz)
    for i in range(4):
        a, b = c[i], c[(i + 1) % 4]
        tri((a[0], y0, a[1]), (b[0], y0, b[1]), A, mat)


def gable(cx, cz, w, d, y0, ridge, mat, end_mat, over=2.5):
    """a gable roof, ridge along x"""
    x0, x1 = cx - w / 2 - over, cx + w / 2 + over
    for sz in (-1, 1):
        O = np.array([x0, y0 - over * .5, cz + sz * (d / 2 + over)])
        S.quad(O, (x1 - x0, 0, 0), (0, ridge - y0 + over * .5, -sz * (d / 2 + over)), mat, flip=(sz > 0))
    for x in (cx - w / 2, cx + w / 2):
        tri((x, y0, cz - d / 2), (x, y0, cz + d / 2), (x, ridge, cz), end_mat)


# ------------------------------------------------------------------------------------------------ the tower (photo)
TOWER = {
    't1': dict(post='#3C4B58', panel='#B7863F', bars='#B8303F', roof='#5C5A50', tube='steel', logs=False, extra=False),
    't2': dict(post='#6B5038', panel='#4F7254', bars='#3A4A3A', roof='#4E7656', tube='steel', logs=False, extra=False, painted=True),
    't3': dict(post='#2F6FA8', panel='#E9852A', bars='#F2C230', roof='#C8402E', tube='#F2C230', logs=False, extra=False, painted=True),
    't4': dict(post='#6E5640', panel='#A88459', bars='#7A5A3C', roof='#5E6A48', tube='#4E8A3E', logs=True, extra=False),
    't5': dict(post='#3C4B58', panel='#B7863F', bars='#B8303F', roof='#5C5A50', tube='steel', logs=False, extra=True),
}


def tower(o):
    H1, H2, H3, EAVE, TOP = 30.0, 60.0, 90.0, 120.0, 160.0
    B = 24.0
    posts = [(x, z) for x in (-B, 0, B) for z in (-B, 0, B) if (x, z) != (0, 0)]
    pm = wood(o['post'], 21, .3) if o['logs'] else steel(o['post'], 21)
    for (x, z) in posts:
        if o['logs']:
            S.cylinder(x, z, 2.2, 0, EAVE + 1, Pp.bark(o['post'], seed=int(x * 3 + z)))
        else:
            S.box(x - 1.2, 0, z - 1.2, 2.4, EAVE + 1, 2.4, pm)
    if o.get('painted'):
        pw = lambda w, h, s=1: (lambda u, v, m_=Pp.painted_slat(o['panel'], seed=s): m_(v, u))
    else:
        pw = lambda w, h, s=1: diag_panel(o['panel'], w, h, seed=s)
    deck = wood('#8C6A44', 31, .3)
    for y in (H1, H2, H3):
        S.box(-B - 1, y - 1.6, -B - 1, 2 * B + 2, 1.6, 2 * B + 2, {'*': deck, 'top': wood('#9A7650', 32, .35)})
    redb = M.plain(o['bars'], spec=.35) if not o['logs'] else wood(o['bars'], 33)
    # panels and bars, storey by storey (the front storeys staggered as on the photo)
    sides = []
    for z in (-B, B):
        sides += [((-B, z), (0, z)), ((0, z), (B, z))]
    for x in (-B, B):
        sides += [((x, -B), (x, 0)), ((x, 0), (x, B))]
    for i, (a, b) in enumerate(sides):
        k = i % 4
        # ground storey: a low panel on some bays
        if k in (1, 3): wall(a, b, H1 - 13, H1 - 1.6, lambda w, h: pw(w, h, 40 + i))
        # middle storey: panels, bars on one bay
        if k != 2: wall(a, b, H2, H2 + 18, lambda w, h: pw(w, h, 50 + i))
        else:
            for yy in np.arange(H2 + 3, H2 + 18, 3.5): bar((a[0], yy, a[1]), (b[0], yy, b[1]), .6, redb)
        # top storey: red bars, then the cabin's panels up to the eave
        for yy in np.arange(H3 + 2.5, H3 + 12, 3.0): bar((a[0], yy, a[1]), (b[0], yy, b[1]), .6, redb)
        wall(a, b, H3 + 12.5, EAVE - 1, lambda w, h: pw(w, h, 60 + i))
        # the upper part of the second storey (photo: panels in two rows)
        if k in (0, 3): wall(a, b, H2 + 18.5, H3 - 2, lambda w, h: pw(w, h, 70 + i))
    # the side landing on the left, where the slide starts
    LX = -B - 20
    S.box(LX, H3 - 1.6, -10, 20, 1.6, 22, {'*': deck, 'top': wood('#9A7650', 34, .35)})
    for (x, z) in ((LX, -10), (LX, 12)):
        if o['logs']: S.cylinder(x, z, 1.8, 0, H3 + 14, Pp.bark(o['post'], seed=91))
        else: S.box(x - 1, 0, z - 1, 2, H3 + 14, 2, pm)
    for yy in np.arange(H3 + 2.5, H3 + 13, 3.0):
        bar((LX, yy, -10), (LX, yy, 12), .55, redb); bar((LX, yy, 12), (-B, yy, 12), .55, redb)
    # roof
    rm = M.shingles(o['roof'], rh=3.0, tw=4.2, seed=9, var=.16, moss=.25 if o['logs'] else .08)
    pyramid(0, 0, B, EAVE, TOP, lambda u, v: rm(u, v), over=5)
    S.box(-B - 5, EAVE - 2, -B - 5, 2 * B + 10, 2, 2 * B + 10, wood('#6A5038', 35), hidden=False)
    bar((0, TOP - 1, 0), (0, TOP + 7, 0), .9, M.plain('#C8A040', spec=.5))
    Pp.sphere(S, (0, TOP + 8, 0), 1.6, M.plain('#C8A040', spec=.5))
    # the spiral tube slide: from the landing, one and a quarter turns round an axis beside it, then a straight run and
    # an open chute toward the front left
    tm = tube_metal() if o['tube'] == 'steel' else plastic(o['tube'])
    R, AX, AZ = 18.0, LX - 14, 2.0
    y_top, y_bot, turns = H3 + 4, 22.0, 1.5
    def helix(t):
        a = -np.pi * .1 + t * turns * 2 * np.pi
        return np.stack([AX + R * np.cos(a), y_top + (y_bot - y_top) * t, AZ - R * np.sin(a)], -1)
    hp = sweep(helix, 6.5, tm)
    end = hp[-1]
    tgt = np.array([AX - 18, 9.0, -58.0])
    sweep(lambda t: end[None, :] + (tgt - end)[None, :] * t[:, None], 6.5, tm)
    ch_end = tgt + nz(tgt - end) * np.array([1, 0, 1]) * 20 + np.array([0, -6.5, 0])
    sweep(lambda t: tgt[None, :] + (ch_end - tgt)[None, :] * t[:, None], 6.5, tm, a0=np.pi * 1.05, a1=np.pi * 1.95)
    bar(tuple(ch_end + [0, -1, 0]), tuple(ch_end + [0, -3.5, 0]), .7, steel('#55595E'))
    for t in (.35, .7):                                # supports of the spiral
        p = helix(np.array([t]))[0]
        bar((p[0], 0, p[2]), (p[0], p[1] - 6, p[2]), .8, pm)
    # the steps up the inside are hidden; a short ladder on the right side
    for yy in np.arange(4, H1, 5): bar((B + 2, yy, -6), (B + 2, yy, 6), .5, redb)
    bar((B + 2, 0, -6), (B + 2, H1, -6), .7, pm); bar((B + 2, 0, 6), (B + 2, H1, 6), .7, pm)
    if o['extra']:                                     # a second, open wave slide from the middle deck, to the right front
        wm = M.plain('#C8CCD0', spec=.6)
        p0 = np.array([B, H2 - 1, -12.0]); p1 = np.array([B + 52, 4.0, -40.0])
        def wave(t):
            p = p0[None, :] + (p1 - p0)[None, :] * t[:, None]
            p[:, 1] = p0[1] + (p1[1] - p0[1]) * t + 5 * np.sin(t * np.pi * 3) * (1 - t) * t * 4
            return p
        sweep(wave, 6.0, wm, a0=np.pi * 1.0, a1=np.pi * 2.0)


# ------------------------------------------------------------------------------------------------ the treehouse tree
def tree_base(canopy='#557A36', seed=0):
    # trunk: a tapering, slightly leaning column
    def trunk(u, v):
        r = 10.5 - 3.5 * (v / 150) + 1.2 * np.exp(-v / 8)
        a = u / 10.5
        return np.stack([r * np.cos(a) + v * .02, v, r * np.sin(a)], -1)
    S.param(trunk, (0, 2 * np.pi * 10.5), (0, 150), lambda u, v: BARK(u, v))
    for k in range(7):                                  # root flares
        a = k / 7 * 2 * np.pi + .3
        bar((np.cos(a) * 9, 3, np.sin(a) * 9), (np.cos(a) * 17, -.5, np.sin(a) * 17), 2.6, BARK)
    # limbs into the crown
    for (x, y, z, r) in ((-38, 150, 10, 4.5), (36, 160, 18, 4.5), (-6, 175, 34, 4), (20, 140, -16, 3.6), (-24, 132, -10, 3.4)):
        bar((0, 118, 0), (x, y, z), r, BARK)
    # the swing branch: long, nearly level, to the right
    bar((6, 92, 0), (52, 98, -2), 4.2, BARK); bar((52, 98, -2), (96, 96, -4), 3.2, BARK, caps=True)
    # crown: leafy masses, high and behind the house
    lv = Pp.leaves(canopy, seed=13 + seed, size=1.2)
    lv2 = Pp.leaves('#4A6E30', seed=17 + seed, size=1.2)
    rg = np.random.default_rng(40 + seed)
    for i in range(16):
        a = rg.uniform(0, 2 * np.pi); rr = rg.uniform(0, 1) ** .6
        x, z = 58 * rr * np.cos(a), 20 + 34 * rr * np.sin(a)
        y = 168 + 30 * (1 - rr) + rg.uniform(-8, 8)
        r = rg.uniform(17, 26)
        Pp.sphere(S, (x, y, z), r, lv if z < 22 else lv2, scale=(1.15, .72, 1.0))
    return 98.0


def swing_plank(x, ytop, z, seat='#8C6A44', n=0):
    rp = rope()
    for dz in (-4.5, 4.5):
        bar((x, ytop, z + dz), (x, 13, z + dz), .45, rp, caps=False)
    S.box(x - 6.5, 11.5, z - 5.5, 13, 1.6, 11, wood(seat, 61 + n, .2))


def swing_tyre(x, ytop, z):
    rp = rope(); rub = M.plain('#2E2C2A', spec=.15)
    bar((x, ytop, z), (x, 26, z), .5, rp, caps=False)
    for a in (0, 2.1, 4.2): bar((x, 26, z), (x + 8 * np.cos(a), 15, z + 8 * np.sin(a)), .4, M.plain('#55595E', spec=.4), caps=False)
    def tor(u, v):
        R, r = 8.5, 3.2
        a, b = u / R, v / r
        return np.stack([x + (R + r * np.cos(b)) * np.cos(a), 14 + r * np.sin(b), z + (R + r * np.cos(b)) * np.sin(a)], -1)
    S.param(tor, (0, 2 * np.pi * 8.5), (0, 2 * np.pi * 3.2), rub)


def swing_nest(x, ytop, z):
    rp = rope('#C9B08A')
    for a in (.4, 2.0, 3.6, 5.2):
        bar((x + 3 * np.cos(a), ytop, z + 3 * np.sin(a)), (x + 13 * np.cos(a), 15, z + 13 * np.sin(a)), .4, rp, caps=False)
    def tor(u, v):
        R, r = 13.0, 1.8
        a, b = u / R, v / r
        return np.stack([x + (R + r * np.cos(b)) * np.cos(a), 14 + r * np.sin(b), z + (R + r * np.cos(b)) * np.sin(a)], -1)
    S.param(tor, (0, 2 * np.pi * 13), (0, 2 * np.pi * 1.8), M.plain('#3E6E9E', spec=.25))
    net = rope('#D9C9A0')
    def netm(u, v):
        g = ((u % 2.6) < .5) | ((v % 2.6) < .5)
        o = net(u, v); a = np.where(g[:, None], o['alb'], col('#2E4A2A')[None, :] * .6)
        return _o(a, .2 * g, .03)
    S.disk(x, 13.2, z, 12.5, netm)


def ladder(x0, z0, x1, z1, y0, y1, mat, rung=4.0, rr=.45, side=.6):
    for (xa, za) in ((x0, z0), (x1, z1)):
        bar((xa, y0, za), (xa, y1, za), side, mat, caps=False)
    for yy in np.arange(y0 + 3, y1, rung): bar((x0, yy, z0), (x1, yy, z1), rr, mat)


def platform(y, x0, x1, z0, z1, rail=True):
    dk = wood('#8E6C46', 71, .35)
    S.box(x0, y - 2, z0, x1 - x0, 2, z1 - z0, {'*': dk, 'top': wood('#9C7A52', 72, .4)})
    for x in (x0 + 1, x1 - 1):                         # knee braces to the trunk
        bar((x, y - 2, z1 - 3), (x * .3, y - 22, 0), 1.1, wood('#7A5A3C', 73))
    if rail:
        rm = wood('#7A5A3C', 74, .3)
        for x in np.linspace(x0 + 1, x1 - 1, 7): bar((x, y, z0 + 1), (x, y + 9, z0 + 1), .55, rm)
        bar((x0 + 1, y + 9, z0 + 1), (x1 - 1, y + 9, z0 + 1), .8, rm)
        bar((x0 + 1, y + 9, z0 + 1), (x0 + 1, y + 9, z1 - 2), .8, rm)


def door_mat(base, w, h, dw=9, dh=15, dc='#3A2A1E'):
    dc = col(dc)
    def m(u, v):
        o = base(u, v)
        d = (np.abs(u - w / 2) < dw / 2) & (v < dh)
        o['alb'] = np.where(d[:, None], dc[None, :] * (.8 + .2 * o['alb'] / np.maximum(o['alb'].max(), 1e-3)), o['alb'])
        return o
    return m


def window_mat(base, w, h, cx, cy, ww=8, wh=7, frame='#E6E0D2'):
    fr = col(frame); gl = col('#2E3E44')
    def m(u, v):
        o = base(u, v)
        du, dv = np.abs(u - cx), np.abs(v - cy)
        inside = (du < ww / 2) & (dv < wh / 2)
        fr_ = inside & ((du > ww / 2 - 1) | (dv > wh / 2 - 1) | (du < .4) | (dv < .4))
        o['alb'] = np.where(inside[:, None], np.where(fr_[:, None], fr[None, :], gl[None, :]), o['alb'])
        return o
    return m


def cabin(y, cx, cz, w, d, hgt, wallc, roofc, painted=False, moss=.1, porch=True):
    if painted:
        sl = Pp.painted_slat(wallc, seed=81); base = lambda u, v: sl(v, u)
    else:
        pk = M.planks(wallc, pw=3.2, along='v', seed=81)
        base = pk
    front = door_mat(window_mat(base, w, hgt, w * .78, hgt * .62), w, hgt, dw=8, dh=14)
    side = window_mat(base, d, hgt, d / 2, hgt * .6)
    S.box(cx - w / 2, y, cz - d / 2, w, hgt, d, {'front': lambda u, v: front(u, v), 'right': lambda u, v: side(u, v), '*': base, 'top': base})
    gable(cx, cz, w, d, y + hgt, y + hgt + d * .55, M.shingles(roofc, rh=2.6, tw=3.6, seed=83, moss=moss), lambda u, v: base(u, v), over=3)


def tree_h1():
    ys = tree_base()
    platform(66, -34, 36, -50, 2)
    cabin(66, 0, -26, 42, 32, 28, '#9A7048', '#A8483A')
    ladder(-28, -52, -20, -52, 0, 66, rope(), rung=5)
    swing_plank(58, 97, -3, n=1); swing_plank(84, 96, -4, n=2)


def tree_h2():
    tree_base('#5E8238', 1)
    platform(66, -34, 36, -50, 2)
    cabin(66, 0, -26, 40, 30, 27, '#3F6248', '#4E6650', painted=True, moss=.5)
    ladder(-28, -52, -20, -52, 0, 66, wood('#7A5A3C', 75), rung=5, rr=.6, side=.9)
    swing_tyre(60, 97, -3); swing_plank(86, 96, -4, n=3)


def tree_h3():
    tree_base('#557A36', 2)
    platform(64, -30, 32, -44, 4, rail=False)
    # a round woven hut with a thatched cone
    def hut(u, v):
        a = u / 19; r = 19 - v * .04
        return np.stack([1 + r * np.cos(a), 64 + v, -18 + r * np.sin(a)], -1)
    wk = Pp.wicker('#B08452', seed=85)
    S.param(hut, (0, 2 * np.pi * 19), (0, 25), lambda u, v: wk(u, v))
    def door(u, v):
        o = wk(u, v); a = u / 19
        d = (np.abs(a - (-np.pi / 2) % (2 * np.pi)) < .32) & (v < 14)
        o['alb'] = np.where(d[:, None], col('#2E2418')[None, :], o['alb']); return o
    S.param(hut, (0, 2 * np.pi * 19), (0, 25), door)
    def cone(u, v):
        a = u / 24; r = 24 * (1 - v / 28)
        return np.stack([1 + r * np.cos(a), 89 + v * .82, -18 + r * np.sin(a)], -1)
    S.param(cone, (0, 2 * np.pi * 24), (0, 28), thatch())
    ladder(-18, -42, -10, -42, 0, 64, rope(), rung=5)
    swing_nest(68, 97, -4)
    swing_plank(90, 96, -4, n=4)


def tree_h4():
    tree_base('#557A36', 3)
    platform(62, -34, 36, -50, 2)
    cabin(62, 0, -26, 40, 30, 26, '#9A7048', '#3F6E8E')
    # the crow's nest higher up: a round deck with a rail and a pennant
    S.disk(-4, 128, -18, 14, wood('#9C7A52', 76, .4))
    S.cylinder(-4, -18, 14, 124, 128, wood('#8E6C46', 77))
    rm = wood('#7A5A3C', 78)
    for a in np.linspace(0, 2 * np.pi, 13)[:-1]:
        bar((-4 + 13 * np.cos(a), 128, -18 + 13 * np.sin(a)), (-4 + 13 * np.cos(a), 137, -18 + 13 * np.sin(a)), .5, rm)
    def railr(u, v):
        a = u / 13
        return np.stack([-4 + 13 * np.cos(a) + 0 * v, 137 + v, -18 + 13 * np.sin(a)], -1)
    S.param(railr, (0, 2 * np.pi * 13), (0, 1.2), rm)
    bar((-4, 128, -18), (-4, 160, -18), .6, rm)
    S.quad((-4, 158, -18), (14, -3, 0), (0, -7, 0), cloth('#E9662A'))
    ladder(10, -10, 16, -10, 84, 128, wood('#7A5A3C', 79), rung=4.5, rr=.5, side=.7)
    ladder(-28, -52, -20, -52, 0, 62, rope(), rung=5)
    swing_plank(58, 97, -3, n=5); swing_tyre(84, 96, -4)


# ------------------------------------------------------------------------------------------------ the sandbox
def sand_fill(shape_r, y=3.2, seed=0):
    """the sand: a heaped disk within radius function shape_r(angle)"""
    sm = sand(51 + seed)
    def Pf(u, v):
        a = v; t = u
        r = shape_r(a) * t
        hgt = y + 1.4 * (1 - t ** 2) + .8 * fbm(r * np.cos(a) * .08, r * np.sin(a) * .08, 7, 3)
        return np.stack([r * np.cos(a), hgt, r * np.sin(a) * .9], -1)
    S.param(Pf, (0, 1), (0, 2 * np.pi), lambda u, v: sm(u * 60 * np.cos(v), u * 60 * np.sin(v)))


def castle(x, z, s=1.35):
    sm = sand(61, '#D4B47A')
    for (dx, dz, r, h) in ((-9, 4, 3.6, 15), (9, 4, 3.6, 15), (-9, -8, 3.6, 13), (9, -8, 3.6, 13), (0, -1, 4.6, 20)):
        X, Z = x + dx * s, z + dz * s
        S.cylinder(X, Z, r * s, 3, 3 + h * s, sm)
        S.disk(X, 3 + h * s, Z, r * s, sm)
        for k in range(6):
            a = k / 6 * 2 * np.pi
            S.box(X + (r - .9) * s * np.cos(a) - .7 * s, 3 + h * s, Z + (r - .9) * s * np.sin(a) - .7 * s, 1.4 * s, 1.6 * s, 1.4 * s, sm)
    for (a, b) in (((-9, 4), (9, 4)), ((-9, -8), (9, -8)), ((-9, -8), (-9, 4)), ((9, -8), (9, 4))):
        p0 = np.array([x + a[0] * s, z + a[1] * s]); p1 = np.array([x + b[0] * s, z + b[1] * s])
        wall(p0, p1, 3, 3 + 8 * s, lambda w, h: sm, t=2.2 * s)
    bar((x, 3 + 20 * s, z - 1 * s), (x, 3 + 28 * s, z - 1 * s), .35, M.plain('#6A5038'))
    S.quad((x, 3 + 28 * s, z - 1 * s), (6 * s, -1.5 * s, 0), (0, -3.5 * s, 0), cloth('#E0A02A'))


def toys(x, z):
    red, blue, yel = plastic('#C8402E'), plastic('#3E78B8'), plastic('#F2C230')
    def bucket(u, v):
        a = u / 3.4; r = 3.4 - v * .12
        return np.stack([x + r * np.cos(a), 3 + v, z + r * np.sin(a)], -1)
    S.param(bucket, (0, 2 * np.pi * 3.4), (0, 6), red)
    bar((x + 6, 4, z + 2), (x + 13, 4.5, z - 3), .35, blue)
    S.box(x + 12, 3, z - 6, 4, .6, 3.4, blue)
    S.box(x - 16, 3, z - 10, 9, 4, 6, yel)                                 # a toy digger
    S.box(x - 14, 7, z - 9, 4.4, 3.6, 4.4, yel)
    bar((x - 9, 6, z - 7), (x - 4, 9, z - 7), .5, yel); bar((x - 4, 9, z - 7), (x - 2, 4.5, z - 7), .5, yel)
    for (dx, dz) in ((-14, -10.4), (-9, -10.4), (-14, -3.6), (-9, -3.6)):
        S.cylinder(x + dx, z + dz, 1.4, 3, 5.6, M.plain('#2E2C2A'))


def sand_s1():
    """hexagonal timber frame (square beams, two courses), the castle, toys"""
    R = 58.0
    bm = wood('#9A7650', 91, .35, .6)
    pts = [(R * np.cos(a), R * np.sin(a) * .9) for a in np.linspace(0, 2 * np.pi, 7)[:-1] + np.pi / 6]
    for i in range(6):
        a, b = np.array(pts[i]), np.array(pts[(i + 1) % 6])
        for yy in (0, 4.2):
            wall(a, b, yy, yy + 4, lambda w, h: bm, t=4.5)
    sand_fill(lambda a: np.full_like(a, R - 3))
    castle(6, 8); toys(-16, -16)


def sand_s2():
    """round, edged with upright log stumps; a sail on three posts over the back"""
    R = 56.0
    for k, a in enumerate(np.linspace(0, 2 * np.pi, 40)[:-1]):
        x, z = R * np.cos(a), R * np.sin(a) * .9
        h = 5 + 2.5 * _hash(np.array([k]), np.array([k]), 3)[0]
        S.cylinder(x, z, 4.4, 0, h, Pp.bark('#6A5440', seed=100 + k))
        S.disk(x, h, z, 4.4, ENDG)
    sand_fill(lambda a: np.full_like(a, R - 4))
    castle(-4, 6); toys(-14, -20)
    pm = wood('#7A5A3C', 95)
    P = [(-50, 18), (6, 52), (52, 14)]
    for (x, z) in P: bar((x, 0, z), (x, 44, z), 1.3, pm)
    sail = cloth('#E9E2D0')
    tri((P[0][0], 42, P[0][1]), (P[2][0], 42, P[2][1]), (P[1][0], 48, P[1][1]), sail)


def sand_s3():
    """a sandbox built as a boat: a planked hull, a mast with a flag"""
    L_, W_ = 62.0, 30.0
    hm = M.planks('#7E5A3A', pw=3.4, along='u', seed=97)
    def hull(u, v):                                    # u along the side (angle), v up
        a = u / 50; r = 1.0
        x = L_ * np.cos(a) * (1 + .08 * (np.cos(a) > 0))
        z = W_ * np.sin(a) * (np.abs(np.cos(a)) ** .35 if False else 1)
        z = W_ * np.sin(a) * (1 - .55 * np.clip(np.cos(a), 0, 1) ** 4)
        return np.stack([x, v, z], -1)
    S.param(hull, (0, 2 * np.pi * 50), (0, 11), lambda u, v: hm(u, v))
    def rim(u, v):
        p = hull(u, np.full_like(u, 11.0)); p[:, 1] += v * 0
        return p + np.stack([np.zeros_like(u), v, np.zeros_like(u)], -1)
    S.param(rim, (0, 2 * np.pi * 50), (0, 1.6), wood('#5E4430', 98))
    sand_fill(lambda a: np.hypot(L_ * np.cos(a) * .95, W_ * np.sin(a) * (1 - .55 * np.clip(np.cos(a), 0, 1) ** 4) * .95 / .9), y=8.5)
    S.box(-8, 3, -2, 4, 1, 4, wood('#5E4430', 99))
    bar((-8, 9, 0), (-8, 70, 0), 1.2, wood('#6E5236', 101))
    bar((-22, 56, 0), (8, 56, 0), .7, wood('#6E5236', 102))
    S.quad((-21, 55, 1), (28, 0, 0), (2, -30, 0), cloth('#EDE6D6'))
    S.quad((-8, 70, 0), (10, -2.5, 0), (0, -6, 0), cloth('#C8402E'))
    castle(26, 2, 1.0); toys(-30, -10)


def sand_s4():
    """a natural sand area rimmed with sandstone boulders, a ride-on sand digger and a sand table"""
    R = 58.0
    for k, a in enumerate(np.linspace(0, 2 * np.pi, 22)[:-1]):
        h = _hash(np.array([k]), np.array([k]), 9)[0]
        r = 5 + 3.5 * h
        Pp.sphere(S, (R * np.cos(a), r * .5, R * np.sin(a) * .9), r, Pp.sandstone('#C4A274', seed=110 + k), scale=(1.25, .7, 1.0))
    sand_fill(lambda a: np.full_like(a, R - 5))
    castle(-10, 10)
    # the sand digger: a post, a seat, an arm with a scoop
    yl, gr = plastic('#E9B52A'), M.plain('#4A5056', spec=.4)
    bar((26, 3, -10), (26, 16, -10), 1.4, gr)
    S.box(22, 16, -14, 8, 1.4, 8, yl)
    bar((26, 18, -6), (36, 22, -2), .9, yl); bar((36, 22, -2), (42, 8, 0), .9, yl)
    S.box(40, 4, -2, 5, 4, 4, yl)
    # sand table: a trough on legs
    tw = wood('#9A7650', 111)
    for (x, z) in ((-40, -22), (-22, -22), (-40, -12), (-22, -12)): bar((x, 3, z), (x, 16, z), .9, tw)
    S.box(-42, 16, -24, 22, 3, 14, tw)
    toys(10, -26)


def sand_s5():
    """a square timber sandbox under a small shingled shade roof on four posts"""
    A = 46.0
    bm = wood('#9A7650', 121, .35)
    for (a, b) in (((-A, -A * .9), (A, -A * .9)), ((A, -A * .9), (A, A * .9)), ((A, A * .9), (-A, A * .9)), ((-A, A * .9), (-A, -A * .9))):
        wall(a, b, 0, 6, lambda w, h: bm, t=6)
        wall(a, b, 6, 7.2, lambda w, h: wood('#B08860', 122, .4), t=9)
    sand_fill(lambda a: np.minimum(np.abs((A - 4) / np.maximum(np.abs(np.cos(a)), 1e-3)), np.abs((A - 4) * .9 / .9 / np.maximum(np.abs(np.sin(a)), 1e-3))))
    castle(6, 6); toys(-18, -20)
    pm = wood('#6E5236', 123)
    for (x, z) in ((-A + 2, -A * .9 + 2), (A - 2, -A * .9 + 2), (A - 2, A * .9 - 2), (-A + 2, A * .9 - 2)):
        bar((x, 0, z), (x, 52, z), 1.5, pm)
    gable(0, 0, 2 * A - 4, 2 * A * .9 - 4, 52, 70, M.shingles('#A8483A', rh=2.8, tw=4.0, seed=125, moss=.1), wood('#8C6A44', 126), over=4)


BUILD = {f'tower_{k}': (lambda k=k: tower(TOWER[k])) for k in TOWER}
BUILD.update({'tree_h1': tree_h1, 'tree_h2': tree_h2, 'tree_h3': tree_h3, 'tree_h4': tree_h4,
              'sand_s1': sand_s1, 'sand_s2': sand_s2, 'sand_s3': sand_s3, 'sand_s4': sand_s4, 'sand_s5': sand_s5})
BUILD[NAME]()
OUT_PPU = max(2, PPU * 3 // 5)
img = S.render(out_ppu=OUT_PPU, edge=.26)
img.save(OUT + '.png')
json.dump({'anchor': S.anchor(OUT_PPU), 'ppu': OUT_PPU, 'size': img.size}, open(OUT + '.json', 'w'))
print(OUT, img.size)
