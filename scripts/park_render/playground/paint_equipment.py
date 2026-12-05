"""Park Nova, Adventure Playground: the bush-log seesaw and the classic steel roundabout (painted, not rendered).
python paint_equipment.py [seesaw|roundabout|all] [PX]  -> web/assets/playground/{seesaw,roundabout}-frames.webp (the animation
frames in a grid), {seesaw,roundabout}-ground.webp (worn earth; the roundabout's with the deck's shadow), seesaw-shadow.webp (the
seesaw's moving shadow, one frame per tilt) and {seesaw,roundabout}.json (box, frame cell and grid; landing.js PLAYGROUND_EQUIP).
The seesaw tilts between -MAXT and +MAXT (FRAMES frames), the roundabout turns over a quarter (four-fold symmetry).
The roundabout's deck colours are NOT four-fold symmetric: after this, run split_roundabout.py, which replaces
roundabout-frames.webp by the rails only and writes the turning deck (roundabout-deck.webp).
The parts are parametric surfaces in the park's oblique view, shaded in screen space by equiplib.py (sun from the upper
left with self-shadows, crease darkness, brush texture, warm contours). World units = map units, origin = the anchor."""
import sys, os, json, math, numpy as np
from PIL import Image, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from equiplib import *

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('PARK_ROOT', os.path.abspath(os.path.join(HERE, '..', '..', '..')))
WEB = os.path.join(ROOT, 'web'); OUT = os.environ.get('EQUIP_OUT', os.path.join(WEB, 'assets', 'playground'))
Y = np.array([0, 1., 0])
ANCHOR = dict(seesaw=(980, 782), roundabout=(1245, 503))
MAXT = 8.5                     # the seesaw tilts between -MAXT and +MAXT degrees (each end comes down on its stump)
FRAMES = dict(seesaw=21, roundabout=24)   # seesaw: tilts from -MAXT to +MAXT; roundabout: turns over a quarter (it has four-fold symmetry)
BOX = dict(seesaw=(-132, -112, 132, 54), roundabout=(-80, -172, 142, 54))     # u0, v0, u1, v1 round the anchor
SCALE = dict(seesaw=1.15, roundabout=1.05)


def frame(phi):
    return np.array([math.cos(phi), 0, math.sin(phi)]), np.array([-math.sin(phi), 0, math.cos(phi)])


# ---------------- materials
def bark(r, base='#86613F', seed=0):
    b = hexc(base); lich = hexc('#A3A585'); crest = hexc('#A88A68')
    def f(t, th, P):
        ar = th * r
        n1 = fbm(ar * .42 + seed * 11, t * .028 + seed, 3)                       # long ridges along the log
        ridge = np.clip((n1 - .5) * 3.0, -1, 1)
        n3 = fbm(ar * 1.7 + 40 + seed, t * .055 + seed * 2, 2)
        crack = np.clip(1 - np.abs(n3 - .5) / .032, 0, 1) * (ridge > -.2)
        n2 = fbm(ar * 2.2 + 7, t * .5 + 3, 2)
        c = b * (.80 + .42 * ridge)[..., None] * (.90 + .2 * n2)[..., None] * (1 - .5 * crack)[..., None]
        hi = np.clip(ridge - .35, 0, 1)[..., None] * .55
        c = c * (1 - hi) + crest * (.9 + .2 * n2[..., None]) * hi
        li = np.clip((fbm(ar * .22 + 50 + seed, t * .07 + 20) - .68) * 6, 0, 1) * (n2 > .42)
        return c * (1 - .6 * li[..., None]) + lich * (.6 * li * (.8 + .4 * n2))[..., None]
    return f


def endgrain(radius, base='#C7A06E', seed=0):
    b = hexc(base); grey = hexc('#9E968A'); dark = hexc('#5A4330')
    def f(rr, ang):
        w = fbm(rr * .35 + seed, ang * 2 + seed, 2)
        rings = .5 + .5 * np.sin(rr * 1.55 + 3 * w)
        c = b * (.70 + .32 * rings)[..., None] * (.92 + .1 * (1 - rr / radius))[..., None]
        c = c * (1 - .35 * (rr < .9)[..., None])                                     # pith
        crack = (np.abs(np.sin(ang * 2.5 + 1.7 * w + seed)) < .07 + .03 * rr / radius) & (rr > 1.2) & (rr < radius * .92)
        c = c * (1 - .7 * crack[..., None])
        weather = np.clip((fbm(rr * .2 + 9, ang * 1.3) - .45) * 3, 0, 1)[..., None] * .35
        c = c * (1 - weather) + grey * weather
        edge = np.clip((rr - (radius - 1.4)) / 1.0, 0, 1)[..., None]               # the bark ring
        return c * (1 - edge) + dark * edge
    return f


def splitface(base='#B48F66', worn=None):
    b = hexc(base); pol = hexc('#CDAA7C'); grey = hexc('#A59C8E')
    def f(t, w, P):
        g = fbm(t * .045, w * 1.1, 3); fine = fbm(t * .4 + 7, w * 3, 2)
        c = b * (.82 + .3 * g)[..., None] * (.93 + .12 * fine)[..., None]
        check = (np.abs(fbm(t * .02 + 3, w * .6 + 2) - .5) < .012)
        c = c * (1 - .5 * check[..., None])
        wt = np.clip((fbm(t * .08 + 30, w * .4) - .5) * 3, 0, 1)[..., None] * .3
        c = c * (1 - wt) + grey * wt
        if worn is not None:
            pw = worn(t)[..., None] * .55; c = c * (1 - pw) + pol * (.95 + .1 * fine[..., None]) * pw
        return c
    return f


def dowel(base='#9C7048'):
    b = hexc(base)
    def f(t, th, P):
        g = fbm(t * .25, th * 2, 2)
        return b * (.82 + .3 * g)[..., None]
    return f


def chipped(base, chips=.18, rust=True, seed=0, scale=.55, under='#6B665E'):
    b = hexc(base); st = hexc(under); ru = hexc('#9A5530')
    def f(a_, b_, P, extra=0.):
        n = fbm(P[..., 0] * scale + seed * 3.1, (P[..., 1] * .8 + P[..., 2]) * scale + seed * 1.7, 3)
        th = 1 - chips - extra
        chip = np.clip((n - th) * 30, 0, 1)[..., None]
        halo = np.clip(1 - np.abs(n - th + .02) * 40, 0, 1)[..., None] * (.6 if rust else 0)
        tone = fbm(P[..., 0] * 2.2 + 5, P[..., 2] * 2.2 + P[..., 1] * 1.5, 2)
        c = b * (.93 + .14 * tone)[..., None]
        c = c * (1 - halo) + ru * halo
        return c * (1 - chip) + st * (.85 + .3 * tone)[..., None] * chip
    return f


def disc_top(cv, c, R, col, spec=0.):
    c = np.asarray(c, float)
    cv.quad(c + [-R, 0, -R], [2 * R, 0, 0], [0, 0, 2 * R], col, mask=lambda a, b: (a - .5) ** 2 + (b - .5) ** 2 < .25, spec=spec, nrm=[0, 1, 0])


def cyl_side(cv, c, R, h0, h1, col, spec=0.):
    c = np.asarray(c, float)
    fn = lambda u, v: np.stack([c[0] + R * np.cos(u), v + c[1], c[2] + R * np.sin(u)], -1)
    cv.surface(fn, (0, 2 * math.pi), (h0, h1), int(2 * math.pi * R / cv.step()), max(3, int((h1 - h0) / cv.step())), col, spec)


# ---------------- the bush-log seesaw
def seesaw(cv, tilt=8.5):
    """a split log on two crossed-log trestles with a steel pin and an iron strap, peg handles, a stump under each end"""
    a, z = frame(math.radians(-14)); th = math.radians(tilt)
    A = math.cos(th) * a + math.sin(th) * Y; N = -math.sin(th) * a + math.cos(th) * Y
    R, HL, T0 = 7.4, 95, math.radians(52)                       # log radius, half length, half angle of the split top
    pv = np.array([0, 31., 0]); lc = pv + 6.5 * N              # the pin, the log's axis centre
    # trestles: two crossed logs each side, sunk in the ground, flat-cut tops
    for s in (-1, 1):
        for l in (-1, 1):
            p0 = l * 21 * a + s * 12.5 * z + [0, -8, 0]; p1 = -l * 7 * a + s * 12.5 * z + [0, 41, 0]
            cv.tube([p0, p1], 3.9, bark(3.9, '#735638', seed=3 + s + 2 * l), caps=False)
            ax_ = unit(p1 - p0); e1 = unit(np.cross(ax_, z)); e2 = np.cross(ax_, e1)
            eg = endgrain(3.9, seed=l + s)
            def capcol(p, q, P, e1=e1, e2=e2, c=p1, eg=eg):
                d = P - c; x = d @ e1; y = d @ e2; return eg(np.hypot(x, y), np.arctan2(y, x))
            cv.quad(p1 - 3.9 * e1 - 3.9 * e2, 7.8 * e1, 7.8 * e2, capcol, mask=lambda p, q: (p - .5) ** 2 + (q - .5) ** 2 < .25, nrm=ax_)
    # the pin and its bolt heads with washers
    cv.tube([pv - 16.5 * z, pv + 16.5 * z], 1.7, flat('#5E5A55'), spec=.5, caps=False)
    for s in (-1, 1):
        q = pv + s * 16.6 * z
        cv.surface(lambda u, v, q=q, s=s: q + (v * s * 1.2)[..., None] * z + (3.4 * np.cos(u))[..., None] * a + (3.4 * np.sin(u))[..., None] * Y,
                   (0, 2 * math.pi), (0, 1), 140, 6, flat('#6A6660'), spec=.4)
        cv.quad(q + s * 1.2 * z - 3.4 * a - 3.4 * Y, 6.8 * a, 6.8 * Y, chipped('#6A6660', .25, seed=9), mask=lambda p, q_: (p - .5) ** 2 + (q_ - .5) ** 2 < .25, spec=.4, nrm=s * z)
        cv.ball(q + s * 1.3 * z, 1.15, flat('#77736C'), spec=.6)
    # the log: round underside with bark, split flat top, end grain at both ends
    worn = lambda t: np.clip(1 - np.abs(np.abs(t - HL) - 72) / 18, 0, 1)
    def logfn(u, v):
        t = -HL + 2 * HL * u
        return lc + t[..., None] * A + (R * np.cos(v))[..., None] * N + (R * np.sin(v))[..., None] * z
    bk = bark(R, '#7A5A3E', seed=1)
    cv.surface(logfn, (0, 1), (T0, 2 * math.pi - T0), int(2 * HL / cv.step()), int(2 * math.pi * R / cv.step()),
               lambda u, v, P: bk(u * 2 * HL, v, P))
    hw = R * math.sin(T0); hh = R * math.cos(T0)
    cv.quad(lc - HL * A + hh * N - hw * z, 2 * HL * A, 2 * hw * z, splitface(worn=worn), nrm=N)
    for s in (-1, 1):
        e = lc + s * HL * A; eg = endgrain(R, seed=5 + s)
        def ecol(p, q, P, e=e, eg=eg):
            d = P - e; x = d @ N; y = d @ z; return eg(np.hypot(x, y), np.arctan2(y, x))
        cv.quad(e - R * N - R * z, 2 * R * N, 2 * R * z, ecol, mask=lambda p, q: ((p - .5) ** 2 + (q - .5) ** 2 < .25) & (p * 2 * R - R <= hh), nrm=s * A)
    # iron strap round the log over the pin
    for off in (-3.2, 3.2):
        c0 = lc + off * A
        cv.surface(lambda u, v, c0=c0: c0 + (v * 1.4)[..., None] * A + ((R + .45) * np.cos(u))[..., None] * N + ((R + .45) * np.sin(u))[..., None] * z,
                   (T0, 2 * math.pi - T0), (-1, 1), 220, 8, chipped('#4A4642', .3, seed=12), spec=.3)
        cv.quad(c0 - 1.4 * A + (hh + .45) * N - hw * z, 2.8 * A, 2 * hw * z, chipped('#4A4642', .3, seed=13), nrm=N, spec=.3)
        for w in (-.6, .6):
            cv.ball(c0 + (hh + .9) * N + w * hw * z, .9, flat('#7A766F'), spec=.6)
    # peg handles: a dowel through the log and a cross peg, the tops polished by hands
    for s in (-1, 1):
        hb = lc + s * 61 * A + (hh - 1) * N; ht = hb + 15 * Y
        cv.tube([hb, ht], 1.55, dowel('#8E6440'), caps=False)
        cv.tube([ht - 6.5 * z, ht + 6.5 * z], 1.5, dowel('#A97C52'))
    # a stump under each end; the low end rests on its stump
    for s in (-1, 1):
        tm = math.radians(MAXT); lcm = pv + 6.5 * (-math.sin(tm) * a + math.cos(tm) * Y)        # the height the low end comes down to
        x = s * 84.0; h = lcm[1] - 84 / math.cos(tm) * math.sin(tm) - R / math.cos(tm) * .98
        st = x * a; Rs = 9.8; sb = bark(Rs, '#6E5235', seed=20 + s)
        cyl_side(cv, st + [0, -3, 0], Rs, 0, h + 3, lambda u, v, P, sb=sb: sb(v, u, P))
        eg = endgrain(Rs, '#C29B69', seed=30 + s)
        def tcol(p, q, P, st=st, eg=eg):
            d = P - st; return eg(np.hypot(d[..., 0], d[..., 2]), np.arctan2(d[..., 2], d[..., 0]))
        disc_top(cv, st + [0, h, 0], Rs, tcol)


# ---------------- the classic steel roundabout
SEG = ['#3E7C7A', '#D19A3C', '#B2452F', '#5E8A3E']


def deck_top(R):
    cs = np.stack([hexc(c) for c in SEG]); steel = hexc('#6B665E'); ru = hexc('#9A5530')
    def f(u, v, P):
        x, zz = P[..., 0], P[..., 2]; r = np.hypot(x, zz); ang = (np.arctan2(zz, x) + .4) % (2 * math.pi)
        k = (ang / (math.pi / 2)).astype(int) % 4; base = cs[k]
        tone = fbm(x * .12 + 3, zz * .12, 3); fine = fbm(x * 1.6, zz * 1.6 + 9, 2)
        c = base * (.88 + .22 * tone)[..., None] * (.95 + .1 * fine)[..., None]
        walk = np.clip(1 - np.abs(r / R - .8) / .17, 0, 1)                       # where feet run and push
        c = c * (1 - .18 * walk[..., None]) + np.array([.55, .52, .47]) * (.18 * walk)[..., None]
        n = fbm(x * .5 + 2, zz * .5 + 7, 3); thr = .80 - .10 * walk
        chip = np.clip((n - thr) * 30, 0, 1)[..., None]
        halo = np.clip(1 - np.abs(n - thr + .02) * 40, 0, 1)[..., None] * .55
        c = c * (1 - halo) + ru * halo; c = c * (1 - chip) + steel * (.85 + .3 * fine[..., None]) * chip
        diam = ((np.sin((x + zz) * 1.35) > .86) | (np.sin((x - zz) * 1.35) > .86)) * .07
        c = c * (1 - diam)[..., None]
        seg_d = np.abs(((ang + math.pi / 4) % (math.pi / 2)) - math.pi / 4) * r            # distance to the seam
        seam = (np.abs(seg_d - (math.pi / 4) * r) < .7)
        c = c * (1 - .5 * seam[..., None])
        riv = (np.abs(r - .94 * R) < 1.0) & (np.hypot(np.sin(ang * 24) * 3, np.abs(r - .94 * R)) < .9)
        c = c * (1 - .35 * riv[..., None])
        return c
    return f


def rim_side(R):
    b = hexc('#6E6A63'); ru = hexc('#8E4F2C')
    def f(u, v, P):
        ang = np.arctan2(P[..., 2], P[..., 0])
        streak = fbm(ang * R * .45, P[..., 1] * .05 + 3, 3)
        c = b * (.85 + .3 * fbm(ang * R * .2, P[..., 1] * .3))[..., None]
        rs = np.clip((streak - .6) * 5, 0, 1)[..., None] * .7
        return c * (1 - rs) + ru * rs
    return f


def rail_col(hd):
    base = chipped('#4D6B8A', .14, seed=40); steel = hexc('#A9ABA8')
    def f(t, th, P):
        c = base(t, th, P)
        grip = np.clip((P[..., 1] - (hd + 25)) / 6, 0, 1) * np.clip((fbm(P[..., 0] * .4, P[..., 2] * .4 + P[..., 1] * .4) - .35) * 3, 0, 1)
        return c * (1 - grip[..., None]) + steel * grip[..., None]
    return f


def roundabout(cv, rails=True):
    """a low steel disc painted in four worn colour segments, four blue-grey handrails meeting at a capped hub"""
    R, hd = 48, 15
    cyl_side(cv, [0, 0, 0], R * .42, -2, hd - 3, flat('#4E4B47'))
    cv.quad([-R * .42, hd - 3, -R * .42], [R * .84, 0, 0], [0, 0, R * .84], flat('#3E3C39'), mask=lambda a, b: (a - .5) ** 2 + (b - .5) ** 2 < .25, nrm=[0, -1, 0])
    cv.quad([-R, hd - 3, -R], [2 * R, 0, 0], [0, 0, 2 * R], flat('#45423E'), mask=lambda a, b: (a - .5) ** 2 + (b - .5) ** 2 < .25, nrm=[0, -1, 0])
    disc_top(cv, [0, hd, 0], R, deck_top(R))
    cyl_side(cv, [0, 0, 0], R, hd - 3, hd, rim_side(R), spec=.25)
    rc = rail_col(hd)
    cv.tube([[0, hd, 0], [0, hd + 41, 0]], 3.4, rc, spec=.3, caps=False)
    cyl_side(cv, [0, hd, 0], 6, 0, 1.6, chipped('#4D6B8A', .2, seed=44), spec=.3)
    disc_top(cv, [0, hd + 1.6, 0], 6, chipped('#4D6B8A', .2, seed=45), spec=.3)
    cv.ball([0, hd + 43.5, 0], 5, chipped('#4D6B8A', .22, seed=46, under='#A9ABA8'), spec=.5)
    for k in range(4 if rails else 0):
        g = math.radians(45 + 90 * k); e = np.array([math.cos(g), 0, math.sin(g)])
        pts = [.93 * R * e + [0, hd - 1, 0], .93 * R * e + [0, hd + 27, 0]]
        for t in np.linspace(0, 1, 9)[1:]:                                       # a smooth bend over the top
            ang_ = t * math.pi / 2; rr = .93 * R - 7 * (1 - math.cos(ang_)); yy = hd + 27 + 9 * math.sin(ang_)
            pts.append(rr * e + [0, yy, 0])
        pts.append(.12 * R * e + [0, hd + 39.5, 0])
        cv.tube(pts, 1.85, rc, spec=.35)
        foot = .93 * R * e + [0, hd, 0]
        cyl_side(cv, foot, 3, 0, .9, flat('#5A5652'), spec=.3); disc_top(cv, foot + [0, .9, 0], 3, flat('#625E59'), spec=.3)


# ---------------- ground: the park's path surface worn into the lawn, soft fluid edges, the cast shadow from the light map
def ground(kind, cv, out_px, shadow=True):
    u0, v0, u1, v1 = cv.u0, cv.v0, cv.u1, cv.v1; W, H = int((u1 - u0) * out_px), int((v1 - v0) * out_px)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); U = u0 + xx / out_px; V = v0 + yy / out_px
    Z = -V / .30; X = U - .46 * Z
    hp = Image.open(os.path.join(WEB, 'assets', 'park-oat-hardpack-entrance.webp')).convert('RGB'); kk = hp.width / 1820
    p = hp.crop((int((780 - 112) * kk), int((560 - 298) * kk), int((980 - 112) * kk), int((640 - 298) * kk))).resize((int(200 * out_px), int(80 * out_px)), Image.LANCZOS)
    p = np.asarray(p, np.float32); t = np.concatenate([p, p[:, ::-1]], 1); t = np.concatenate([t, t[::-1]], 0)
    tex = np.tile(t, (H // t.shape[0] + 1, W // t.shape[1] + 1, 1))[:H, :W] * (.95 + .1 * fbm(X * .03, Z * .03))[..., None]
    k = cv.k; Xl, Zl = X / k, Z / k
    brk = (fbm(Xl * .045, Zl * .045, 3) - .5) * .55 + (fbm(Xl * .16 + 9, Zl * .16, 2) - .5) * .3
    if kind == 'roundabout':
        r = np.hypot(Xl, Zl); e = np.minimum(1 - np.abs(r - 50) / 20, 1.0); e = np.maximum(e, 1 - r / 54)
    else:
        a, z = frame(math.radians(-14)); al = Xl * a[0] + Zl * a[2]; sd = Xl * z[0] + Zl * z[2]
        e = np.maximum.reduce([1 - np.hypot((np.abs(al) - 86) / 24, sd / 19), 1 - np.hypot(al / 30, sd / 22) - .15])
    m = np.clip((e + brk) * 3.0, 0, 1) * .93
    # shadow: is the ground point under something nearer the sun?
    G = np.stack([X, np.zeros_like(X), Z], -1)
    la = ((G @ LE1 + 300) / LCELL).astype(int).clip(0, LN - 1); lb = ((G @ LE2 + 300) / LCELL).astype(int).clip(0, LN - 1)
    sh = (cv.lmap[lb, la] > (G @ LS) + .8).astype(np.float32) * shadow
    sh = np.asarray(Image.fromarray((sh * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(out_px * .9)), np.float32) / 255 * .46
    dark = np.array([38, 50, 24.])
    alpha = np.clip(m + sh * (1 - m), 0, 1)
    rgb = (tex * (m * (1 - sh * 1.05))[..., None] + dark * (sh * (1 - m))[..., None]) / np.maximum(alpha, 1e-3)[..., None]
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8), 'RGBA')


def shadow_alpha(cv, out_px):
    """the cast shadow alone (alpha 0..1) on the canvas box, for the seesaw's moving shadow"""
    u0, v0, u1, v1 = cv.u0, cv.v0, cv.u1, cv.v1; W, H = int((u1 - u0) * out_px), int((v1 - v0) * out_px)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); U = u0 + xx / out_px; V = v0 + yy / out_px
    Z = -V / .30; X = U - .46 * Z; G = np.stack([X, np.zeros_like(X), Z], -1)
    la = ((G @ LE1 + 300) / LCELL).astype(int).clip(0, LN - 1); lb = ((G @ LE2 + 300) / LCELL).astype(int).clip(0, LN - 1)
    sh = (cv.lmap[lb, la] > (G @ LS) + .8).astype(np.float32)
    return np.asarray(Image.fromarray((sh * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(out_px * .9)), np.float32) / 255 * .46


def frame_param(kind, i):
    n = FRAMES[kind]
    return -MAXT + 2 * MAXT * i / (n - 1) if kind == 'seesaw' else 90.0 * i / n


def render_frame(job):
    kind, i, px = job; cv = Canvas(BOX[kind], px); cv.k = SCALE[kind]; q = frame_param(kind, i)
    if kind == 'seesaw':
        seesaw(cv, q)
    else:
        g = math.radians(q); c, s_ = math.cos(g), math.sin(g); cv.R = np.array([[c, 0, -s_], [0, 1, 0], [s_, 0, c]], np.float32)
        roundabout(cv)
    body = np.asarray(cv.render(3))
    sh = shadow_alpha(cv, 3) if kind == 'seesaw' else None
    return body, sh


def sheet(arrs, path, q=86):
    """crop every frame to the union of their alpha, pack them in a grid (at most 4096 px wide); returns the cell and grid"""
    al = np.maximum.reduce([a[..., 3] for a in arrs]); ys, xs = np.nonzero(al > 2)
    y0, y1, x0, x1 = max(0, ys.min() - 2), min(al.shape[0], ys.max() + 3), max(0, xs.min() - 2), min(al.shape[1], xs.max() + 3)
    fw, fh = x1 - x0, y1 - y0; cols = max(1, min(len(arrs), 4096 // fw)); rows = -(-len(arrs) // cols)
    S = Image.new('RGBA', (cols * fw, rows * fh), (0, 0, 0, 0))
    for k, a in enumerate(arrs):
        S.paste(Image.fromarray(np.ascontiguousarray(a[y0:y1, x0:x1]), 'RGBA'), ((k % cols) * fw, (k // cols) * fh))
    S.save(path, quality=q, method=6)
    if os.environ.get('EQUIP_PNG'): S.save(path[:-5] + '.png')
    return dict(cx=int(x0), cy=int(y0), fw=int(fw), fh=int(fh), cols=int(cols), rows=int(rows), n=len(arrs))


def make(kind, px, procs=2):
    from multiprocessing import Pool
    os.makedirs(OUT, exist_ok=True)
    jobs = [(kind, i, px) for i in range(FRAMES[kind])]
    with Pool(procs) as pool: res = pool.map(render_frame, jobs)
    ax, ay = ANCHOR[kind]; u0, v0, u1, v1 = BOX[kind]
    info = dict(anchor=[ax, ay], box=[ax + u0, ay + v0, u1 - u0, v1 - v0], ppu=3)
    info['frames'] = sheet([r[0] for r in res], os.path.join(OUT, f'{kind}-frames.webp'))
    cv = Canvas(BOX[kind], px); cv.k = SCALE[kind]
    if kind == 'roundabout': roundabout(cv, rails=False)               # the deck and hub cast the same shadow at every turn
    gr = ground(kind, cv, 3, shadow=(kind == 'roundabout'))
    gr.save(os.path.join(OUT, f'{kind}-ground.webp'), quality=88, method=6)
    if kind == 'seesaw':
        sh = [np.dstack([np.full(r[1].shape + (3,), (38, 50, 24), np.uint8), (r[1] * 255).astype(np.uint8)]) for r in res]
        info['shadow'] = sheet(sh, os.path.join(OUT, 'seesaw-shadow.webp'), q=80)
    json.dump(info, open(os.path.join(OUT, f'{kind}.json'), 'w'))
    print(kind, json.dumps(info))
    return info


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'all'; px = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    for k in (['seesaw', 'roundabout'] if which == 'all' else [which]): make(k, px)
