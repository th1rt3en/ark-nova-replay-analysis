"""Small park props for r3d: benches, picnic spots, flower beds. Every builder takes the scene and a yaw (radians,
rotation about y; 0 = long axis along x, front facing the viewer at -z) and builds around the origin on the ground."""
import numpy as np
from r3d import col, fbm, vnoise, _hash, nz, cell
import mats as M


# ----------------------------------------------------------------------------------------------- frame
class Frame:
    """local -> world: rotate about y by yaw, then translate"""
    def __init__(self, yaw=0.0, at=(0, 0, 0)):
        c, s = np.cos(yaw), np.sin(yaw)
        self.R = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
        self.t = np.array(at, float)

    def p(self, P):
        P = np.asarray(P, float)
        return P @ self.R.T + self.t

    def v(self, V):
        return np.asarray(V, float) @ self.R.T

    def obox(self, S, C, half, mats, ax=None, **kw):
        ax = ax or ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        S.obox(self.p(C), [nz(self.v(a)) for a in ax], half, mats, **kw)

    def tube(self, S, p0, p1, r, mat, **kw):
        S.tube(self.p(p0), self.p(p1), r, mat, **kw)

    def param(self, S, Pf, ur, vr, mat, **kw):
        S.param(lambda u, v: self.p(Pf(u, v)), ur, vr, mat, **kw)


def rotx(a):
    return np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])


# ----------------------------------------------------------------------------------------------- materials
def worley(x, y, seed=0):
    """cellular noise: distance to the nearest feature point (F1), the second (F2) and the nearest cell's id (0..1)"""
    xi, yi = np.floor(x), np.floor(y)
    f1 = np.full(x.shape, 9.0); f2 = np.full(x.shape, 9.0); idv = np.zeros(x.shape)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            cx, cy = xi + dx, yi + dy
            px = cx + _hash(cx, cy, seed); py = cy + _hash(cx, cy, seed + 1)
            d = np.hypot(x - px, y - py)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            idv = np.where(closer, _hash(cx, cy, seed + 2), idv)
            f1 = np.where(closer, d, f1)
    return f1, f2, idv


def _o(a, h, spec=.05):
    return {'alb': np.clip(a, 0, 1), 'h': h, 'spec': spec}


def hardwood(c='#8E7A62', seed=1, silver=.35, cracks=.6, scale=1.0):
    """weathered hardwood, grain along u: long wavy grain lines (they vary across the board, v), a silvering
    patina in soft patches, a few dark checks along the grain"""
    c = col(c); sv = col('#9E9B93')
    def m(u, v):
        u = u / scale; v = v / scale
        g = v * 1.9 + 1.4 * fbm(u * .025, v * .35, seed, 3)
        grain = .5 + .5 * np.sin(g * 5.5)
        streak = vnoise(u * .35, v * 5.0, seed + 2)
        patina = np.clip(fbm(u * .05, v * .2, seed + 4, 3) * 1.5 - .3, 0, 1) * silver
        a = c[None, :] * (1 - .11 * grain[:, None]) * (.95 + .08 * streak[:, None])
        a = a * (1 - patina[:, None]) + sv[None, :] * patina[:, None] * (.93 + .08 * streak[:, None])
        cw = np.abs(np.sin(v * 1.3 + 1.2 * fbm(u * .03, v * .1, seed + 6, 2)))
        ck = (cw < .022 * cracks) & (fbm(u * .05, v * .3, seed + 8, 2) > .5)
        a = np.where(ck[:, None], a * .45, a)
        h = .05 * grain + .03 * streak - np.where(ck, .3, 0)
        return _o(a, h, .05)
    return m


def painted_slat(c='#3F5E44', wood='#8A6A48', seed=3):
    """painted timber, the paint worn at random patches down to the wood"""
    c = col(c); w = col(wood)
    base = hardwood(wood, seed, silver=.1, cracks=.3)
    def m(u, v):
        b = base(u, v)
        n = fbm(u * .12, v * .5, seed + 5, 4)
        worn = np.clip((n - .66) * 8, 0, 1)
        fine = vnoise(u * 3, v * 3, seed + 1)
        p = c[None, :] * (.94 + .1 * fine[:, None])
        a = p * (1 - worn[:, None]) + b['alb'] * worn[:, None]
        return _o(a, b['h'] * worn + .03 * fine, .12 * (1 - worn) + .04)
    return m


def iron(c='#2B2A28', seed=4):
    c = col(c)
    def m(u, v):
        n = fbm(u * .5, v * .5, seed, 3); f = vnoise(u * 4, v * 4, seed + 1)
        rust = np.clip((fbm(u * .3, v * .3, seed + 3, 3) - .68) * 5, 0, 1) * .5
        a = c[None, :] * (.9 + .2 * n[:, None]) * (1 - rust[:, None]) + col('#6A3E22')[None, :] * rust[:, None]
        return _o(a, .05 * f + .04 * n, .35 * (1 - rust))
    return m


def bark(c='#5E4E3E', seed=5):
    """u around, v along: long fissured plates"""
    c = col(c); hi = col('#8C7A62')
    def m(u, v):
        w = fbm(u * .25, v * .04, seed, 3)
        f = np.abs(np.sin(u * 1.15 + w * 5))
        plate = f ** .5
        n = fbm(u * .8, v * .6, seed + 2, 3)
        a = c[None, :] * (.55 + .5 * plate[:, None]) * (.85 + .3 * n[:, None])
        a = a + (hi - c)[None, :] * np.clip(plate - .8, 0, 1)[:, None] * 2 * n[:, None]
        moss = np.clip((fbm(u * .15, v * .15, seed + 7, 3) - .62) * 4, 0, 1) * .6
        a = a * (1 - moss[:, None]) + col('#5F7A34')[None, :] * moss[:, None] * (.8 + .3 * n[:, None])
        return _o(a, .5 * plate + .2 * n, .03)
    return m


def endgrain(c='#C9A178', seed=6):
    """for a disk: u = radius, v = arc. Growth rings, a darker heart, radial checks"""
    c = col(c)
    def m(u, v):
        r = u + .6 * fbm(v * .2, u * .1, seed, 2)
        ring = .5 + .5 * np.sin(r * 4.2)
        a = c[None, :] * (1 - .15 * ring[:, None]) * (1 - .25 * np.exp(-u / 2.2)[:, None])
        t = v / np.maximum(u, .5)
        chk = (np.abs(np.sin(t * 3 + seed)) < .03) & (u > 1.2)
        a = np.where(chk[:, None], a * .4, a)
        return _o(a, .05 * ring - .3 * chk, .04)
    return m


def sandstone(c='#C9A26E', seed=7, strata=True, stain=1.0, footk=1.0):
    """dressed sandstone: soft colour drifts, faint bedding lines, fine diagonal chisel marks, a little weathering"""
    c = col(c)
    def m(u, v):
        n = fbm(u * .06, v * .06, seed, 4); f = fbm(u * .8, v * .8, seed + 1, 2)
        a = c[None, :] * (.9 + .18 * n[:, None]) * (.97 + .05 * f[:, None])
        if strata:
            s_ = .5 + .5 * np.sin(v * .9 + 1.2 * fbm(u * .04, v * .04, seed + 3, 2))
            a = a * (1 - .06 * s_[:, None])
        chis = .5 + .5 * np.sin((u + .3 * v) * 1.6 + 2 * vnoise(u * .3, v * .3, seed + 4))
        a = a * (1 - .015 * chis[:, None])
        foot = np.exp(-np.maximum(v, 0) / 2.5) * (.6 + .4 * n)           # damp, darker at the foot
        a = a * (1 - .28 * footk * foot[:, None]) + col('#5E6A3A')[None, :] * .1 * footk * foot[:, None]
        tan_ = np.clip((fbm(u * .09, v * .09, seed + 5, 3) - .58) * 3, 0, 1)
        a = a * (1 - .22 * stain * tan_[:, None]) + col('#A4643A')[None, :] * .22 * stain * tan_[:, None]
        return _o(a, .015 * chis + .18 * f + .12 * n, .04)
    return m


def gingham(c='#C23A30', sq=2.6, seed=8):
    """woven cotton gingham: red over white; folds come from the geometry"""
    c = col(c); w = col('#F4F3F0'); mid = (c + w) / 2
    def m(u, v):
        a_ = (np.floor(u / sq) % 2) == 0; b_ = (np.floor(v / sq) % 2) == 0
        both, one = a_ & b_, a_ ^ b_
        a = np.where(both[:, None], c[None, :], np.where(one[:, None], mid[None, :] * np.array([1.02, .86, .86]), w[None, :]))
        weave = .5 + .5 * np.sin(u * 9) * np.sin(v * 9)
        n = fbm(u * .2, v * .2, seed, 3)
        a = a * (.93 + .08 * weave[:, None]) * (.96 + .06 * n[:, None])
        return _o(a, .04 * weave, .02)
    return m


def tartan(seed=9):
    """a woollen tartan rug: forest green ground, navy blocks, thin red and yellow lines, twill"""
    G, N, R, Y = col('#2F5B3B'), col('#20304C'), col('#A8352E'), col('#D7B54A')
    def band(t):
        t = np.mod(t, 16)
        out = np.zeros((len(t), 3)) + G
        out[(t > 4) & (t < 10)] = N
        out[np.abs(t - 7) < .45] = G * 1.1
        out[np.abs(t - 13) < .35] = R
        out[np.abs(t - 1.5) < .25] = Y
        return out
    def m(u, v):
        tw = (np.floor(u * 3) + np.floor(v * 3)) % 4 < 2
        a = np.where(tw[:, None], band(u), band(v))
        a = .55 * a + .45 * np.where(tw[:, None], band(v), band(u))
        fuzz = fbm(u * 3, v * 3, seed, 2)
        a = a * (.88 + .2 * fuzz[:, None])
        return _o(a, .06 * fuzz + .03 * tw, .01)
    return m


def wicker(c='#B88A52', seed=10):
    """u around, v up: fine woven willow, over-under round the stakes, each withy a slightly different tone"""
    c = col(c)
    def m(u, v):
        rh = .62
        row = np.floor(v / rh); off = (row % 2) * .9
        k = np.floor((u + off) / 1.8); t = (u + off) / 1.8 - k
        bump = np.sin(np.pi * t) ** .7 * np.sin(np.pi * np.clip(v / rh - row, 0, 1)) ** .5
        tone = .88 + .2 * _hash(row, row, seed)[:, None] + .08 * fbm(u * .3, v * .3, seed + 1, 2)[:, None]
        a = c[None, :] * (.62 + .45 * bump[:, None]) * tone
        return _o(a, .25 * bump, .07)
    return m


def mulch(seed=11):
    def m(u, v):
        f1, f2, k = worley(u * 1.1, v * 1.6, seed)
        chip = np.clip((f2 - f1) * 3, 0, 1)
        base = col('#4A3424')[None, :] + (col('#7A5536') - col('#4A3424'))[None, :] * k[:, None]
        n = fbm(u * .4, v * .4, seed + 2, 3)
        a = base * (.45 + .65 * chip[:, None]) * (.85 + .3 * n[:, None])
        return _o(a, .5 * chip, .03)
    return m


def soil(seed=12):
    def m(u, v):
        n = fbm(u * .5, v * .5, seed, 4); f = vnoise(u * 4, v * 4, seed + 1)
        a = col('#4E3A2A')[None, :] * (.7 + .5 * n[:, None]) * (.9 + .2 * f[:, None])
        return _o(a, .3 * n + .15 * f, .02)
    return m


def leaves(c='#4E7A34', seed=13, size=1.0, var=.22, soft=0.0):
    """a leafy mass seen from outside: overlapping small leaves (cell noise), lit tops, dark gaps"""
    c = col(c)
    def m(u, v):
        s = 1.1 / size
        f1, f2, k = worley(u * s, v * s * 1.3, seed)
        leaf = np.clip((f2 - f1) * 2.2, 0, 1) ** .7
        n = fbm(u * .15, v * .15, seed + 3, 3)
        a = c[None, :] * (1 + var * (k[:, None] - .5) * 2) * ((.45 + .25 * soft) + (.7 - .4 * soft) * leaf[:, None]) * (.85 + .3 * n[:, None])
        a = a * (1 + .1 * (col('#C9D46A') - c)[None, :] * leaf[:, None])
        return _o(a, (.55 - .3 * soft) * leaf + .3 * n, .12 - .08 * soft)
    return m


def flat(c, spec=.1, seed=14, k=.08):
    c = col(c)
    def m(u, v):
        n = fbm(u * .4, v * .4, seed, 3)
        return _o(c[None, :] * (1 + k * (n[:, None] - .5) * 2), .02 * n, spec)
    return m


# ----------------------------------------------------------------------------------------------- primitives
def sphere(S, C, r, mat, scale=(1, 1, 1), **kw):
    C = np.array(C, float); sx, sy, sz = scale
    def P(u, v):
        th, ph = u, v
        return np.stack([C[0] + r * sx * np.sin(ph) * np.cos(th), C[1] + r * sy * np.cos(ph), C[2] + r * sz * np.sin(ph) * np.sin(th)], -1)
    rs = r * max(sx, sy, sz)
    S.param(lambda u, v: P(u / rs, v / rs), (0, 2 * np.pi * rs), (0.0, np.pi * rs), mat, **kw)     # real-size surface coordinates (the bump step is in them)


def flower(S, C, R, petal, centre='#E8B830', n=5, tilt=0.0, seed=0):
    """a small open flower: a petal disk cut to n rounded petals, a raised centre"""
    C = np.array(C, float)
    ph = _hash(np.array([seed]), np.array([seed + 3]), 21)[0] * 6.28
    def keep(u, v):
        t = v / R + ph
        return u < R * (.5 + .5 * np.abs(np.cos(n * t / 2)) ** .6)
    pm = flat(petal, spec=.15, seed=seed)
    def pmat(u, v):
        o = pm(u, v); o['alb'] = o['alb'] * (.8 + .25 * np.clip(u / R, 0, 1))[:, None]; return o
    S.disk(C[0], C[1], C[2], R, pmat, keep=keep)
    S.disk(C[0], C[1] + .15, C[2], R * .32, flat(centre, .1, seed + 1))
