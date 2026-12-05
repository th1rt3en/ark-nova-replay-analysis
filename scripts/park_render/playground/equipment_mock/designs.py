"""Seesaw (S1-S5) and roundabout (R1-R5) concepts. python designs.py ID [px] -> out/ID_body.png, out/ID_ground.png, out/ID.json"""
import sys, os, json, math, numpy as np
from PIL import Image, ImageFilter
sys.path.insert(0, os.path.dirname(__file__))
from pp import *

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)
WEB = os.path.join(HERE, '..', 'live', 'web')
Y = np.array([0, 1., 0])
STEEL = '#4D6B8A'; RED = '#A8382B'; GREEN = '#2F5E4E'; RUST = '#B2452F'; OCHRE = '#D09A3A'; TEAL = '#3E7C7A'


def frame(phi):
    a = np.array([math.cos(phi), 0, math.sin(phi)]); c = np.array([-math.sin(phi), 0, math.cos(phi)]); return a, c


def bark(base='#6B5A48'):
    b = hexc(base)
    def f(t, th, P):
        s = fbm(t * .25, th * 3.2, 3); k = fbm(t * .9 + 3, th * 9, 2)
        return b * (.72 + .5 * s)[..., None] * (.85 + .25 * k)[..., None]
    return f


def rubber(t, th, P):
    k = (np.sin(th * 40) > .3) * .12
    return hexc('#2B2927') * (1 - k)[..., None] * (.9 + .2 * fbm(t, th * 5))[..., None]


def torus(cv, c, axis, R, r, col, half_up=False):
    axis = unit(axis); e1 = unit(np.cross(axis, [0, 1, 0]) if abs(axis[1]) < .9 else np.cross(axis, [1, 0, 0])); e2 = np.cross(axis, e1)
    def fn(u, v):
        ring = np.cos(u)[..., None] * e1 + np.sin(u)[..., None] * e2
        return c + (R + r * np.cos(v))[..., None] * ring + (r * np.sin(v))[..., None] * axis
    ua = (0, 2 * math.pi)
    nu = int(2 * math.pi * (R + r) / cv.step()); nv = int(2 * math.pi * r / cv.step()) + 4
    cv.surface(fn, ua, (0, 2 * math.pi), nu, nv, (lambda u, v, P: col(u * R, v, P)) if callable(col) else col)


def disc_top(cv, c, R, col, spec=0.):
    c = np.asarray(c, float)
    cv.quad(c + [-R, 0, -R], [2 * R, 0, 0], [0, 0, 2 * R], col, mask=lambda a, b: (a - .5) ** 2 + (b - .5) ** 2 < .25, spec=spec, nrm=[0, 1, 0])


def cyl_side(cv, c, R, h0, h1, col, spec=0.):
    c = np.asarray(c, float)
    fn = lambda u, v: np.stack([c[0] + R * np.cos(u), v, c[2] + R * np.sin(u)], -1)
    cv.surface(fn, (0, 2 * math.pi), (h0, h1), int(2 * math.pi * R / cv.step()), max(3, int((h1 - h0) / cv.step())), col, spec)


def plank_box(cv, c, A, N, Z, hl, ht, hw, col):
    cv.box(c, hl * A, ht * N, hw * Z, (lambda f, u, v, P: col(u, v, P)) if callable(col) else col)


# ================= seesaws
def S1(cv):
    """classic: a pine plank on a red steel A-frame, green T-handles, half-buried tyres under the ends"""
    a, z = frame(math.radians(-18)); th = math.radians(11)
    A = math.cos(th) * a + math.sin(th) * Y; N = -math.sin(th) * a + math.cos(th) * Y
    pv = np.array([0, 26., 0])
    for s in (-1, 1):                                                                  # A-frames
        top = pv + s * 11 * z
        for l in (-1, 1):
            cv.tube([top, l * 17 * a + s * 14 * z + [0, 0, 0]], 2.0, paint(RED, .35, seed=1))
        cv.tube([-17 * a + s * 14 * z + [0, 1.5, 0], 17 * a + s * 14 * z + [0, 1.5, 0]], 1.8, paint(RED, .4, seed=2))
    cv.tube([pv - 14 * z, pv + 14 * z], 2.6, flat('#77746E'), spec=.5)
    c = pv + 3.2 * N
    plank_box(cv, c, A, N, z, 92, 1.6, 7, wood('#B9824E', seed=1))
    for s in (-1, 1):
        sc = c + s * 76 * A + 2.6 * N; plank_box(cv, sc, A, N, z, 9, 1.4, 8.5, wood('#8C5A35', seed=2 + s))
        hb = c + s * 60 * A + 1.6 * N; ht = hb + 17 * Y
        cv.tube([hb, ht], 1.5, paint(GREEN, .2, seed=3))
        cv.tube([ht - 7 * z, ht + 7 * z], 1.5, paint(GREEN, .2, seed=4))
        torus(cv, s * 86 * a + [0, -2, 0], z, 8.5, 3.4, rubber)


def S2(cv):
    """bush log: a split log on a crossed-log trestle, wooden peg handles, a stump under the low end"""
    a, z = frame(math.radians(-14)); th = math.radians(9)
    A = math.cos(th) * a + math.sin(th) * Y; N = -math.sin(th) * a + math.cos(th) * Y
    pv = np.array([0, 30., 0])
    for s in (-1, 1):
        for l in (-1, 1):
            cv.tube([l * 18 * a + s * 12 * z + [0, -1, 0], -l * 6 * a + s * 12 * z + [0, 37, 0]], 4.2, bark('#6E5B47'))
    cv.tube([pv - 15 * z, pv + 15 * z], 1.8, flat('#5E5A55'), spec=.4)
    lc = pv + 7.5 * N
    cv.tube([lc - 94 * A, lc + 94 * A], 7.0, bark('#735E48'), caps=False)
    for s in (-1, 1):                                                                  # cut ends (rings)
        e = lc + s * 94 * A
        cv.quad(e - 7 * N - 7 * z, 14 * N, 14 * z, lambda u, v, P: hexc('#C9A577') * (.8 + .25 * np.sin(np.hypot(u - 7, v - 7) * 1.6))[..., None],
                mask=lambda p, q: (p - .5) ** 2 + (q - .5) ** 2 < .25, nrm=A)
    plank_box(cv, lc + 6.4 * N, A, N, z, 90, .8, 5.2, wood('#C39A6B', seed=5))
    for s in (-1, 1):
        hb = lc + s * 62 * A + 4 * N
        cv.tube([hb, hb + 15 * Y], 1.7, wood('#9C7048', seed=6))
        cv.tube([hb + 15 * Y - 6 * z, hb + 15 * Y + 6 * z], 1.6, wood('#9C7048', seed=7))
    st = -84 * a
    cyl_side(cv, st, 8.5, 0, 6.5, lambda u, v, P: bark('#6E5B47')(v * 3, u, P))
    disc_top(cv, st + [0, 6.5, 0], 8.5, lambda u, v, P: hexc('#C9A577') * (.82 + .2 * np.sin(np.hypot(P[..., 0] - st[0], P[..., 2] - st[2]) * 1.8))[..., None])


def S3(cv):
    """spring seesaw: a short teal board on a big red coil spring, ochre seats with backrests, green hoop handles"""
    a, z = frame(math.radians(-22)); th = math.radians(5)
    A = math.cos(th) * a + math.sin(th) * Y; N = -math.sin(th) * a + math.cos(th) * Y
    cyl_side(cv, [0, 0, 0], 17, 0, 3, flat('#9A958C')); disc_top(cv, [0, 3, 0], 17, lambda u, v, P: hexc('#A39E95') * (.9 + .15 * fbm(P[..., 0] * .4, P[..., 2] * .4))[..., None])
    t = np.linspace(0, 6.5 * 2 * math.pi, 900)
    pts = np.stack([7.5 * np.cos(t), 4 + 19 * t / t[-1], 7.5 * np.sin(t)], -1)
    cv.tube(pts, 1.9, paint('#B33A2E', .15, seed=8), caps=False)
    cv.box([0, 24, 0], 9 * a, 1.2 * Y, 9 * z, flat('#5E5A55'))
    c = np.array([0, 26.5, 0])
    plank_box(cv, c, A, N, z, 62, 1.6, 8, paint(TEAL, .25, seed=9))
    for s in (-1, 1):
        sc = c + s * 46 * A + 2.8 * N; plank_box(cv, sc, A, N, z, 9, 1.2, 9, paint(OCHRE, .2, seed=10 + s))
        bk = c + s * 55.5 * A + 9 * N; plank_box(cv, bk, A, N, z, 1.2, 7.5, 9, paint(OCHRE, .2, seed=12 + s))
        hb = c + s * 32 * A
        cv.tube([hb - 7 * z, hb - 7 * z + 13 * N, hb + 7 * z + 13 * N, hb + 7 * z], 1.4, paint(GREEN, .2, seed=14))


def S4(cv):
    """four-way: two timber beams crossing on a blue-grey swivel post, a seat and handle at each of the four ends"""
    a, z = frame(math.radians(-25))
    cv.tube([[0, 0, 0], [0, 27, 0]], 4.2, paint(STEEL, .2, seed=15), spec=.3)
    cyl_side(cv, [0, 0, 0], 9, 0, 2.5, flat('#8D877E')); disc_top(cv, [0, 2.5, 0], 9, flat('#99938A'))
    cv.ball([0, 29, 0], 5.5, paint(STEEL, .1, seed=16), spec=.4)
    for k, (dirv, side, tl, hl, sc) in enumerate(((a, z, 9, 76, RUST), (z, a, -7, 70, OCHRE))):
        th = math.radians(tl); A = math.cos(th) * dirv + math.sin(th) * Y; N = -math.sin(th) * dirv + math.cos(th) * Y
        c = np.array([0, 30 + 3 * k, 0])
        plank_box(cv, c, A, N, side, hl, 1.5, 5.5, wood('#B9824E', seed=17 + k))
        for s in (-1, 1):
            q = c + s * (hl - 8) * A + 2.6 * N; plank_box(cv, q, A, N, side, 7.5, 1.6, 7, paint(sc, .25, seed=19 + k + s))
            hb = c + s * (hl - 22) * A + 1.5 * N
            cv.tube([hb - 5 * side, hb - 5 * side + 12 * N, hb + 5 * side + 12 * N, hb + 5 * side], 1.3, paint(GREEN, .2, seed=21))


def S5(cv):
    """rocking boat: a little clinker hull on curved timber rockers, two benches; two children rock it like a seesaw"""
    a, z = frame(math.radians(-16)); HL = 76
    R = 190.
    rock = lambda x: 3 + R - np.sqrt(R * R - x * x)
    for s in (-1, 1):
        xs = np.linspace(-HL * .95, HL * .95, 24)
        pts = [x * a + s * 15 * z + Y * rock(x) for x in xs]
        cv.tube(pts, 2.8, wood('#7E5636', seed=23), caps=True)
    for x in (-40, 0, 40):
        cv.tube([x * a - 15 * z + Y * (rock(x) + 2), x * a + 15 * z + Y * (rock(x) + 2)], 2.2, wood('#7E5636', seed=24))
    def hull(off, colf):
        def fn(u, v):
            x = u * HL; w = 25 * np.clip(1 - np.abs(u) ** 5, 0, 1) ** .5 - off
            top = rock(x) + 31 + 7 * u * u; dd = (16 - 4 * u * u) - off
            return x[..., None] * a + (w * np.cos(v))[..., None] * z + (top - dd * np.sin(v))[..., None] * Y
        cv.surface(fn, (-1, 1), (0, math.pi), int(2 * HL / cv.step()), int(math.pi * 25 / cv.step()), colf)
    def outer(u, v, P):
        band = np.floor(np.sin(v) * 4.5) % 2
        c = paint('#3C7D86', .3, seed=25)(u, v, P)
        return c * (1 - .1 * band)[..., None] * (1 - .25 * (np.abs(np.sin(v) * 4.5 - np.round(np.sin(v) * 4.5)) < .07))[..., None]
    hull(0, outer)
    hull(1.3, lambda u, v, P: wood('#B98A5A', seed=26)(u * HL, v * 6, P))
    xs = np.linspace(-1, 1, 80)
    for s in (-1, 1):
        pts = [x * HL * a + s * 25 * np.sqrt(np.clip(1 - abs(x) ** 5, 0, 1)) * z + Y * (rock(x * HL) + 31 + 7 * x * x) for x in xs]
        cv.tube(pts, 1.9, paint('#8E3B2F', .25, seed=27), caps=False)
    for s in (-1, 1):
        x = s * .52 * HL; top = rock(x) + 31 + 7 * .27
        cv.box(x * a + Y * (top - 7), 8 * a, 1.3 * Y, 22 * z, wood('#A87748', seed=28 + s) if False else flat('#A87748'))
        hb = x * a - s * 12 * a + Y * (top - 6)
        cv.tube([hb - 8 * z, hb - 8 * z + 10 * Y, hb + 8 * z + 10 * Y, hb + 8 * z], 1.4, paint(GREEN, .2, seed=29))


# ================= roundabouts
def seg_deck(cols, rot=.4, wear=.35):
    cs = [hexc(c) for c in cols]
    def f(u, v, P):
        ang = (np.arctan2(P[..., 2], P[..., 0]) + rot) % (2 * math.pi); k = (ang / (2 * math.pi / len(cs))).astype(int) % len(cs)
        base = np.stack(cs)[k]
        r = np.hypot(P[..., 0], P[..., 2])
        n = fbm(P[..., 0] * .3, P[..., 2] * .3 + 5, 3); w = np.clip((n - (1 - wear) + .25 * (r / 48) ** 4) * 5, 0, 1)
        tread = ((np.sin(P[..., 0] * 1.3 + P[..., 2] * 1.3) * np.sin(P[..., 0] * 1.3 - P[..., 2] * 1.3)) > .55) * .08
        line = (np.abs(((ang + 1e-3) % (2 * math.pi / len(cs))) * r) < .9) * .45
        c = base * (1 - w[..., None]) + hexc('#8A8378') * w[..., None]
        return c * (1 - tread - line)[..., None]
    return f


def plank_deck(base='#B07D4E', width=7.5):
    b = hexc(base)
    def f(u, v, P):
        i = np.floor(P[..., 2] / width); fr = P[..., 2] / width - i
        tint = .86 + .22 * nz(i * 7.3, i * 3.1)
        g = fbm(P[..., 0] * .07 + i * 5, fr * 1.3 + i, 3)
        gap = (fr < .07) * .55
        nail = ((np.abs(np.abs(P[..., 0]) % 30 - 15) < .9) & (np.abs(fr - .5) < .18)) * .3
        return b * (tint * (1 - .2 * (g - .5) * 2))[..., None] * (1 - gap - nail)[..., None]
    return f


def deck(cv, R, hd, top, rimcol, skirt='#55524D'):
    disc_top(cv, [0, hd, 0], R, top)
    cyl_side(cv, [0, 0, 0], R, hd - 3, hd, rimcol, spec=.3)
    cyl_side(cv, [0, 0, 0], R * .42, 0, hd - 3, flat(skirt))


def R1(cv):
    """classic steel roundabout: a low painted disc in four colour segments, four blue-grey handrails meeting at a capped hub"""
    R, hd = 48, 15
    deck(cv, R, hd, seg_deck([TEAL, OCHRE, RUST, '#5E8A3E']), paint('#6E6A63', .2, seed=31))
    cv.tube([[0, hd, 0], [0, hd + 41, 0]], 3.4, paint(STEEL, .15, seed=32), spec=.3)
    cv.ball([0, hd + 43, 0], 5, paint(STEEL, .1, seed=33), spec=.4)
    for k in range(4):
        g = math.radians(45 + 90 * k); e = np.array([math.cos(g), 0, math.sin(g)])
        cv.tube([.93 * R * e + [0, hd, 0], .93 * R * e + [0, hd + 30, 0], .78 * R * e + [0, hd + 37, 0], .1 * R * e + [0, hd + 40, 0]], 1.8,
                paint(STEEL, .25, seed=34 + k), spec=.35)


def R2(cv):
    """timber deck roundabout: a plank disc with a steel band, a turned-wood ring rail on six posts, low steel hub"""
    R, hd = 50, 14
    deck(cv, R, hd, plank_deck(), paint('#4A4743', .1, seed=40))
    rr = .74 * R; hr = hd + 27
    for k in range(6):
        g = math.radians(30 + 60 * k); e = np.array([math.cos(g), 0, math.sin(g)])
        cv.tube([rr * e + [0, hd, 0], rr * e + [0, hr, 0]], 2.0, wood('#8F6240', seed=41 + k))
    pts = [rr * np.array([math.cos(t), 0, math.sin(t)]) + [0, hr, 0] for t in np.linspace(0, 2 * math.pi, 120)]
    cv.tube(pts, 2.4, wood('#9C6B43', seed=47), caps=False)
    cyl_side(cv, [0, 0, 0], 7, hd, hd + 3, flat('#5E5A55'), spec=.4); cv.ball([0, hd + 3, 0], 4.5, flat('#6C6863'), spec=.5)


def R3(cv):
    """spinning bowl: a shallow steel dish on a short stem that one child spins in, grip dots inside, rolled rim"""
    Rb, d0, dep = 46, 9, 17
    cyl_side(cv, [0, 0, 0], 12, 0, 2.5, flat('#8D877E')); disc_top(cv, [0, 2.5, 0], 12, flat('#99938A'))
    cv.tube([[0, 0, 0], [0, d0 + 1, 0]], 5, flat('#5E5A55'), spec=.4)
    f = lambda r: d0 + dep * (r / Rb) ** 1.7
    def surf(off, col):
        def fn(u, v):
            r = 5 + (Rb - 5) * u; y = f(r)
            dr = dep * 1.7 * (r / Rb) ** .7 / Rb; nrm = 1 / np.sqrt(1 + dr * dr)
            rr = r - off * dr * nrm; yy = y + off * nrm
            return np.stack([rr * np.cos(v), yy, rr * np.sin(v)], -1)
        cv.surface(fn, (0, 1), (0, 2 * math.pi), int(Rb * 1.2 / cv.step()), int(2 * math.pi * Rb / cv.step()), col)
    surf(0, paint('#2F6D6A', .3, seed=50))
    def inner(u, v, P):
        c = paint('#4F9690', .3, seed=51)(u, v, P)
        r = np.hypot(P[..., 0], P[..., 2]); a = np.arctan2(P[..., 2], P[..., 0])
        dots = (np.hypot((r % 7) - 3.5, ((a * r) % 7) - 3.5) < 1.2) * .22
        return c * (1 - dots)[..., None]
    surf(1.2, inner)
    pts = [Rb * np.array([math.cos(t), 0, math.sin(t)]) + [0, f(Rb) + .6, 0] for t in np.linspace(0, 2 * math.pi, 160)]
    cv.tube(pts, 2.2, paint(OCHRE, .2, seed=52), caps=False, spec=.2)


def shingles(base='#5B5650'):
    b = hexc(base)
    def f(u, v, P):
        r = np.hypot(P[..., 0], P[..., 2]); a = np.arctan2(P[..., 2], P[..., 0])
        row = np.floor(P[..., 1] / 3.2); fr = P[..., 1] / 3.2 - row
        col_ = np.floor(a * r / 5 + row * .5); t = .82 + .3 * nz(col_ * 3.7, row * 5.3)
        return b * t[..., None] * (.75 + .3 * fr)[..., None] * (1 - .35 * (fr < .12))[..., None]
    return f


def R4(cv):
    """canopy roundabout: a plank deck under a shingle cone roof like the slide tower's, six red poles, a pennant on top"""
    R, hd = 46, 14
    deck(cv, R, hd, plank_deck('#B58456', 7), paint(RED, .2, seed=60))
    cv.tube([[0, hd, 0], [0, 128, 0]], 3, paint(STEEL, .1, seed=61), spec=.3)
    rp = .88 * R
    for k in range(6):
        g = math.radians(60 * k); e = np.array([math.cos(g), 0, math.sin(g)])
        cv.tube([rp * e + [0, hd, 0], rp * e + [0, 99, 0]], 1.7, paint(RED, .25, seed=62 + k))
    pts = [rp * np.array([math.cos(t), 0, math.sin(t)]) + [0, hd + 30, 0] for t in np.linspace(0, 2 * math.pi, 120)]
    cv.tube(pts, 1.4, paint(GREEN, .15, seed=69), caps=False)
    Rr = 58
    fn = lambda u, v: np.stack([(Rr * (1 - u)) * np.cos(v), 98 + 30 * u, (Rr * (1 - u)) * np.sin(v)], -1)
    cv.surface(fn, (0, 1), (0, 2 * math.pi), int(Rr * 1.3 / cv.step()), int(2 * math.pi * Rr / cv.step()), shingles())
    pts = [Rr * np.array([math.cos(t), 0, math.sin(t)]) + [0, 97.5, 0] for t in np.linspace(0, 2 * math.pi, 140)]
    cv.tube(pts, 1.4, flat('#3E3A36'), caps=False)
    cv.ball([0, 131, 0], 3.2, paint(OCHRE, .1, seed=70), spec=.3)
    cv.tube([[0, 128, 0], [0, 147, 0]], .8, flat('#4A4743'))
    cv.quad([0, 146, 0], [14, -3, 0], [0, -7, 0], paint(RED, .1, seed=71), mask=lambda p, q: q < 1 - p * .9 + .05)


def R5(cv):
    """rope spinner: a green tread-plate disc with a tall steel mast and a cone of red climbing ropes to the rim"""
    R, hd = 47, 14; top = 128
    deck(cv, R, hd, seg_deck(['#5E8A3E'], wear=.25), paint('#6E6A63', .2, seed=80))
    rr = .92 * R; hb = hd + 7
    pts = [rr * np.array([math.cos(t), 0, math.sin(t)]) + [0, hb, 0] for t in np.linspace(0, 2 * math.pi, 140)]
    cv.tube(pts, 2.2, paint(STEEL, .2, seed=81), caps=False, spec=.3)
    for k in range(8):
        g = math.radians(22.5 + 45 * k); e = np.array([math.cos(g), 0, math.sin(g)])
        cv.tube([rr * e + [0, hd, 0], rr * e + [0, hb, 0]], 1.6, paint(STEEL, .2, seed=82), spec=.3)
    cv.tube([[0, hd, 0], [0, top, 0]], 3.2, flat('#8A8781'), spec=.6)
    cv.ball([0, top + 2, 0], 4.5, paint(RED, .1, seed=83), spec=.3)
    rope = lambda t, th, P: hexc('#8E3B2F') * (.85 + .3 * (np.sin(t * 2.2 + th * 2) > 0))[..., None]
    for k in range(10):
        g = math.radians(36 * k); e = np.array([math.cos(g), 0, math.sin(g)])
        cv.tube([[0, top, 0], rr * e + [0, hb, 0]], 1.1, rope)
    for y in (48, 82):
        r = rr * (top - y) / (top - hb)
        pts = [r * np.array([math.cos(t), 0, math.sin(t)]) + [0, y, 0] for t in np.linspace(0, 2 * math.pi, 120)]
        cv.tube(pts, 1.0, rope, caps=False)
        for k in range(10):
            g = math.radians(36 * k); cv.ball(r * np.array([math.cos(g), 0, math.sin(g)]) + [0, y, 0], 1.9, flat('#7A3328'))


DESIGNS = dict(S1=S1, S2=S2, S3=S3, S4=S4, S5=S5, R1=R1, R2=R2, R3=R3, R4=R4, R5=R5)
BOX = dict(S=(-130, -112, 130, 52), R=(-78, -170, 140, 52))
SCALE = dict(S=1.15, R=1.05)       # u0, v0, u1, v1 (screen units round the anchor)


# ---- ground: worn earth of the park's path picture, soft fluid edge, plus the cast shadow
def ground(kind, cv, shadow, out_px):
    u0, v0, u1, v1 = cv.u0, cv.v0, cv.u1, cv.v1; W, H = int((u1 - u0) * out_px), int((v1 - v0) * out_px)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); U = u0 + xx / out_px; V = v0 + yy / out_px
    Z = -V / .30; X = U - .46 * Z; X, Z = X / cv.k, Z / cv.k
    hp = Image.open(os.path.join(WEB, 'assets', 'park-oat-hardpack-entrance.webp')).convert('RGB'); k = hp.width / 1820
    p = hp.crop((int((780 - 112) * k), int((560 - 298) * k), int((980 - 112) * k), int((640 - 298) * k))).resize((int(200 * out_px), int(80 * out_px)), Image.LANCZOS)
    p = np.asarray(p, np.float32); t = np.concatenate([p, p[:, ::-1]], 1); t = np.concatenate([t, t[::-1]], 0)
    tex = np.tile(t, (H // t.shape[0] + 1, W // t.shape[1] + 1, 1))[:H, :W]
    brk = (fbm(X * .05, Z * .05, 3) - .5) * .5 + (fbm(X * .2 + 9, Z * .2, 2) - .5) * .3
    if kind == 'R':
        r = np.hypot(X, Z); e = 1 - r / 70
    else:
        a, z = frame(math.radians(-18)); along = X * a[0] + Z * a[2]; side = X * z[0] + Z * z[2]
        e = np.maximum(1 - np.hypot((np.abs(along) - 80) / 26, side / 20), 1 - np.hypot(along / 40, side / 16))
    m = np.clip((e + brk) * 3.2, 0, 1) * .92
    a_ = np.maximum(m, 0)
    col = tex * (1 - shadow[..., None] * .55)
    alpha = np.clip(a_ + shadow * (1 - a_), 0, 1)
    rgb = np.where(alpha[..., None] > 0, (tex * a_[..., None] * (1 - shadow[..., None] * .55) + np.array([40, 52, 26.]) * (shadow * (1 - a_))[..., None]) / np.maximum(alpha, 1e-3)[..., None], 0)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8), 'RGBA')


if __name__ == '__main__':
    ID = sys.argv[1]; px = int(sys.argv[2]) if len(sys.argv) > 2 else 6; out_px = 3
    cv = Canvas(BOX[ID[0]], px); cv.k = SCALE[ID[0]]
    DESIGNS[ID](cv)
    body = cv.render(out_px); body.save(os.path.join(OUT, f'{ID}_body.png'))
    sh = cv.shadow(out_px)
    ground(ID[0], cv, sh, out_px).save(os.path.join(OUT, f'{ID}_ground.png'))
    json.dump(dict(box=BOX[ID[0]], px=out_px, doc=DESIGNS[ID].__doc__), open(os.path.join(OUT, f'{ID}.json'), 'w'))
    print(ID, body.size)
