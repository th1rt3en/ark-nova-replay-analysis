"""Park Nova spring riders (zebra, ibex, tapir; emu and panda were early tries): painted plywood boards (a profile board in front, a tail board behind) on a steel spring, a grey seat
between the boards on a steel bracket, wooden turned handle and foot pegs, a grey base. The boards come from boards.py (SVG).
python rider3d.py ANIMAL PHI_DEG -> out2/<animal>_{body,ground}@{3,9}.png + <animal>.json"""
import sys, os, json, math, numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # equiplib.py lives one folder up
from equiplib import *

OUT = 'out2'
BOX = (-50, -96, 100, 18)
T = 1.8                       # board thickness
GAP = 3.2                     # each board moves this far out from the seat (the drawings start at x = +-4.5)
SEAT_Y = 23.4
PEGS = dict(zebra=dict(hand=(11.6, 43), foot=(19.2, 18.4)), ibex=dict(hand=(9.8, 37), foot=(18.6, 18.4)), emu=dict(hand=(16.6, 50), foot=(11, 19.2)), panda=dict(hand=(17, 54.9), foot=(20.4, 18.4)),
            tapir=dict(hand=(9, 39), foot=(19.4, 18.4)))
GRAIN = dict(front='v', rear='h')
CONCRETE = '#8E8F89'


class Frame:
    """local -> world; th: the rock (radians, + = nose down) round the foot of the spring; bend: the spring's coils turn
    gradually from none at its foot to the full rock at its top"""
    def __init__(s, phi, th=0., bend=False, piv=(0., 2.6)):
        s.a = np.array([math.cos(phi), 0, math.sin(phi)]); s.c = np.array([-math.sin(phi), 0, math.cos(phi)])
        s.R = np.stack([s.a, [0, 1., 0], s.c], 1); s.th = th; s.bend = bend; s.piv = piv

    def _rot(s, L, a):
        x, y = L[..., 0] - s.piv[0], L[..., 1] - s.piv[1]; c, n = np.cos(a), np.sin(a)
        return np.stack([s.piv[0] + x * c - y * n, s.piv[1] + x * n + y * c, L[..., 2]], -1)

    def w(s, L):
        L = np.asarray(L, float)
        if s.th:
            a = -s.th * (np.clip((L[..., 1] - 3) / 16.5, 0, 1) if s.bend else 1.)
            L = s._rot(L, a)
        return L @ s.R.T

    def wn(s, V):
        V = np.asarray(V, float)
        if s.th:
            c, n = math.cos(-s.th), math.sin(-s.th)
            V = np.stack([V[..., 0] * c - V[..., 1] * n, V[..., 0] * n + V[..., 1] * c, V[..., 2]], -1)
        return V @ s.R.T

    def l(s, W):
        L = np.asarray(W, float) @ s.R
        return s._rot(L, s.th) if s.th else L


def board_texture(name, part):
    j = json.load(open(f'boards/{name}_{part}.json')); x0, y0, x1, y1 = j['box']; R = j['R']
    A = np.asarray(Image.open(f'boards/{name}_{part}_sil.png').convert('RGBA'), np.float32)[..., 3] / 255
    P4 = np.asarray(Image.open(f'boards/{name}_{part}_paint.png').convert('RGBA'), np.float32) / 255
    H, W = A.shape
    jj, ii = np.mgrid[0:H, 0:W].astype(np.float32)
    X = x0 + (ii + .5) / R; Y = -(y0 + (jj + .5) / R)
    if name == 'zebra':          # the stripes come from one smooth stripe field (zstripes.py), the details lie over them
        import zstripes
        P = zstripes.paint(part, X, Y) * (1 - P4[..., 3:]) + P4[..., :3] * P4[..., 3:]
    else:
        P = P4[..., :3]
    # birch plywood face veneer: fine grain along the board, a few soft growth bands
    if GRAIN[part] == 'v': a, b = X, Y
    else: a, b = Y, X
    warp = fbm(a * .2 + 3, b * .05, 3) * 3
    g = .75 * fbm(a * 3.2 + warp, b * .06, 3) + .25 * fbm(a * 9 + warp * 2, b * .2, 2)
    # paint over the wood: the grain shows through a little, brush strokes along the grain, a few chips near the cut
    col = P * (.9 + .16 * g)[..., None] * (1 + .05 * (fbm(a * .6, b * 1.6 + 9, 2) - .5))[..., None]
    inside = A > .5
    dist = ndi.distance_transform_edt(inside) / R
    chip = (fbm(X * .9 + 4, Y * .9, 3) > .72) & (dist < .5)
    wood = hexc('#C9A272') * (.85 + .3 * g)[..., None]
    col = np.where(chip[..., None], wood, col)
    grime = (np.clip((24 - Y) / 10, 0, 1) * (.5 + .5 * fbm(X * .7, Y * 1.4, 3)))[..., None] * .22
    col = col * (1 - grime) + hexc('#6B5A44') * grime
    rub = np.clip(1 - dist / .9, 0, 1)[..., None] * .18 * fbm(X * 2, Y * 2, 2)[..., None]
    col = col * (1 - rub) + wood * rub
    return dict(A=A, C=col, X=X, Y=Y, R=R, inside=inside)


def board(cv, F, tex, dx, spec=.12):
    m = tex['inside']; X = tex['X'][m] + dx; Y = tex['Y'][m]; C = tex['C'][m]
    for zs in (-1, 1):
        P = F.w(np.stack([X, Y, np.full_like(X, zs * T / 2)], -1)); N = np.broadcast_to(F.wn([0, 0, zs]), P.shape)
        cv.splat(P, N, C, spec)
    # the cut edge: plywood layers (pale birch, thin dark glue lines), its normal from the outline
    er = ndi.binary_erosion(tex['inside'], iterations=2); ring = tex['inside'] & ~er
    gA = ndi.gaussian_filter(tex['A'], 2.0); gy, gx = np.gradient(gA)
    nx, ny = -gx[ring], gy[ring]; nn = np.hypot(nx, ny) + 1e-9; nx, ny = nx / nn, ny / nn
    X = tex['X'][ring] + dx; Y = tex['Y'][ring]
    nl = int(T * cv.px * cv.k * 3)
    for z in np.linspace(-T / 2, T / 2, nl):
        f = (z + T / 2) / T
        layer = (f * 7) % 1 < .14
        c = hexc('#CDB089') * (.9 + .15 * fbm(X * 3, Y * 3 + z * 9, 2))[..., None]
        c = np.where(layer, hexc('#8E7353')[None], c)
        rz = (abs(z) / (T / 2)) ** 3 * .6
        N = F.wn(np.stack([nx * (1 - rz), ny * (1 - rz), np.full_like(nx, np.sign(z) * rz)], -1))
        cv.splat(F.w(np.stack([X, Y, np.full_like(X, z)], -1)), N, c, .05)


def disc(cv, F, y0, h, rx, rz, top, rim, spec=.2, sq=2.0, rim_frac=.82):
    """a slab with a superelliptic outline; top colour/rim colour"""
    st = cv.step()
    def fn(u, v):
        cs, sn = np.cos(v), np.sin(v)
        r = (np.abs(cs) ** sq + np.abs(sn) ** sq) ** (-1 / sq)
        k = np.where(u < rim_frac, u / rim_frac, 1.)
        yy = np.where(u < rim_frac, y0 + h, y0 + h - (u - rim_frac) / (1 - rim_frac) * h)
        # round the top edge a little
        yy = yy - np.where(u < rim_frac, np.clip((k - .9) / .1, 0, 1) ** 2 * .35, 0)
        return F.w(np.stack([r * cs * rx * k, yy, r * sn * rz * k], -1))
    def col(u, v, P):
        n1 = fbm(P[..., 0] * 2.2, P[..., 2] * 2.2, 3); n2 = fbm(P[..., 0] * 9 + 3, P[..., 2] * 9, 2)
        t = hexc(top) * (.9 + .14 * n1 + .1 * (n2 - .5))[..., None]
        r = hexc(rim) * (.9 + .16 * fbm(v * 20, P[..., 1] * 3, 2))[..., None]
        if top == CONCRETE:                 # speckled, a little earth splashed on at the edge
            t = t * (1 - .12 * (n2 > .7))[..., None]; r = r * .96
            dirt = np.clip((u - .55) * 2.5, 0, 1)[..., None] * .35 * n1[..., None]
            t = t * (1 - dirt) + hexc('#8C6E4E') * dirt
        return np.where((u < rim_frac)[..., None], t, r)
    cv.surface(fn, (0, 1), (0, 2 * math.pi), int(max(rx, rz) * 1.6 / st), int(2 * math.pi * max(rx, rz) * 1.1 / st), col, spec)


def spring(cv, F, y0, y1):
    st = cv.step(); turns = 5.0; R = 4.6; rw = 1.05
    def fn(u, v):
        th = u * turns * 2 * math.pi; y = y0 + rw + u * (y1 - y0 - 2 * rw)
        c = np.stack([R * np.cos(th), y, R * np.sin(th)], -1)
        tng = np.stack([-R * np.sin(th) * turns * 2 * math.pi, np.full_like(th, y1 - y0), R * np.cos(th) * turns * 2 * math.pi], -1)
        tng /= np.linalg.norm(tng, axis=-1, keepdims=True)
        rad = np.stack([np.cos(th), 0 * th, np.sin(th)], -1); b = np.cross(tng, rad)
        return F.w(c + rw * (np.cos(v)[..., None] * rad + np.sin(v)[..., None] * b))
    def col(u, v, P):
        steel = hexc('#8A9196') * (.9 + .16 * fbm(u * 60, v * 1.2, 3))[..., None]
        n = fbm(u * 34 + 7, v * 1.3 + 2, 3) + .22 * (1 - np.clip(u / .25, 0, 1)) + .12 * (np.sin(v) < -.3)
        rust = np.clip((n - .585) * 5, 0, 1)[..., None]
        rc = hexc('#8B5232') * (1 - rust * .2) + hexc('#A86C40') * fbm(u * 90, v * 4, 2)[..., None] * .35
        return steel * (1 - rust * .85) + rc * rust * .85
    cv.surface(fn, (0, 1), (0, 2 * math.pi), int(turns * 2 * math.pi * R / st * 1.3), int(2 * math.pi * rw / st) + 12, col, .12)


def wbox(cv, F, c, h, col, spec=.3):
    c = np.asarray(c, float)
    cv.box(F.w(c), F.wn([h[0], 0, 0]), F.wn([0, h[1], 0]), F.wn([0, 0, h[2]]), col, spec)


def peg(cv, F, x, y, out, r=.72):
    """a turned wooden dowel through the board, a round knob at each end"""
    w = wood('#C08A52', along_scale=3, dark=.12, seed=4)
    sweep(cv, F, [(x, y, -out), (x, y, out)], [r, r], lambda L: w(L[..., 2] * 3, np.arctan2(L[..., 1] - y, L[..., 0] - x), L), .25)
    for z in (-out, out):
        ell(cv, F, (x, y, z), (1.25, 1.25, .95), lambda L: hexc('#B98048') * (.93 + .1 * fbm(L[..., 0] * 3, L[..., 1] * 3, 2))[..., None], .3)
        sweep(cv, F, [(x, y, z * .86), (x, y, z * .9)], [1.0, 1.0], lambda L: hexc('#A9733F')[None] * np.ones(L.shape), .2)


def ell(cv, F, c, r, colf, spec=0.):
    c = np.asarray(c, float); r = np.asarray(r, float)
    def fn(u, v):
        p = np.stack([np.sin(u) * np.cos(v) * r[0], np.cos(u) * r[1], np.sin(u) * np.sin(v) * r[2]], -1)
        return F.w(p + c)
    st = cv.step(); R = r.max()
    cv.surface(fn, (0, math.pi), (0, 2 * math.pi), int(math.pi * R / st) + 8, int(2 * math.pi * R / st) + 8, lambda u, v, P: colf(F.l(P)), spec)


def sweep(cv, F, pts, rad, colf, spec=0.):
    pts = np.asarray(pts, float); rad = np.asarray(rad, float)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); s = np.concatenate([[0], np.cumsum(seg)]); L = s[-1]
    def at(t): return np.stack([np.interp(t, s, pts[:, k]) for k in range(3)], -1)
    def fn(u, v):
        p = at(u); d = at(np.clip(u + .05, 0, L)) - at(np.clip(u - .05, 0, L)); d /= np.linalg.norm(d, axis=-1, keepdims=True) + 1e-9
        ref = np.where(np.abs(d[..., 1:2]) < .9, np.array([0, 1., 0]), np.array([1., 0, 0]))
        e1 = np.cross(d, ref); e1 /= np.linalg.norm(e1, axis=-1, keepdims=True); e2 = np.cross(d, e1)
        r = np.interp(u, s, rad)[..., None]
        return F.w(p + r * (np.cos(v)[..., None] * e1 + np.sin(v)[..., None] * e2))
    st = cv.step()
    cv.surface(fn, (0, L), (0, 2 * math.pi), int(L / st) + 4, int(2 * math.pi * rad.max() / st) + 8, lambda u, v, P: colf(F.l(P)), spec)


def build(animal, phi, px=12, th=0.):
    F0 = Frame(math.radians(phi)); Fs = Frame(math.radians(phi), th, bend=True); F = Frame(math.radians(phi), th)
    cv = Canvas(BOX, px=px)
    STEEL = '#4D6B8A'
    pst = paint(STEEL, wear=.28, under='#6E6258', scale=.9, seed=2)
    disc(cv, F0, 0, 2.2, 8.6, 6.4, CONCRETE, '#7D7E79', .03, sq=4)                 # base
    for bx, bz in ((-6, -4.4), (6, -4.4), (-6, 4.4), (6, 4.4)):
        ell(cv, F0, (bx, 2.3, bz), (.55, .3, .55), lambda L: hexc('#6A5444')[None] * np.ones(L.shape), .1)
    disc(cv, F0, 2.2, .9, 5.6, 5.6, '#6F7579', '#5E6367', .08)                       # spring seat on the base
    spring(cv, Fs, 3.0, 19.0)
    disc(cv, F, 18.8, .9, 5.6, 5.6, '#6F7579', '#5E6367', .08)
    # the steel bracket under the seat, with a cheek plate either side of each board where it is bolted
    wbox(cv, F, (0, 20.6, 0), (8.6 + GAP * .55, .9, 3.2), lambda f, u, v, P: pst(u, v, P), .12)
    for xs in (-1, 1):
        cx = xs * (4.5 + GAP + 1.8)
        for zs in (-1, 1):
            wbox(cv, F, (cx, 21.6, zs * (T / 2 + .28)), (2.4, 2.0, .28), lambda f, u, v, P: pst(u, v, P), .12)
            for bx in (-1.1, 1.1):
                ell(cv, F, (cx + bx, 21.9, zs * (T / 2 + .6)), (.42, .42, .3), lambda L: hexc('#2F3439')[None] * np.ones(L.shape), .5)
    disc(cv, F, SEAT_Y - 1.7, 1.7, 7.6 + GAP * .25, 7.4, '#62666A', '#2E3033', .06, sq=2.3, rim_frac=.86)   # the seat
    for part, dx in (('front', GAP), ('rear', -GAP)):
        board(cv, F, board_texture(animal, part), dx)
    hx, hy = PEGS[animal]['hand']; fx, fy = PEGS[animal]['foot']
    peg(cv, F, hx + GAP, hy, 5.2); peg(cv, F, fx + GAP, fy, 4.4)
    return cv


def ground(cv, out_px):
    W, H = int((cv.u1 - cv.u0) * out_px), int((cv.v1 - cv.v0) * out_px)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / out_px + cv.u0; v = yy / out_px + cv.v0
    d = np.sqrt((u / 15.5) ** 2 + (v / 6.4) ** 2)
    n = fbm(u * .35, v * .7, 3)
    earth = np.clip((1.05 - d + (n - .5) * .55) * 2.0, 0, 1) * .85
    sh = cv.shadow(out_px, blur=1.6, strength=.42)
    ec = hexc('#A9865E') * (.9 + .2 * fbm(u * 1.2, v * 1.2, 3))[..., None]
    a = np.clip(earth + sh - earth * sh, 0, 1)
    rgb = (ec * earth[..., None] * (1 - sh[..., None] * .9) + hexc('#2E3A1E') * sh[..., None] * (1 - earth[..., None] * .5)) / np.maximum(a[..., None], 1e-3)
    return Image.fromarray((np.dstack([np.clip(rgb, 0, 1), a]) * 255).astype(np.uint8), 'RGBA')


if __name__ == '__main__' and len(sys.argv) > 3:      # rocking frames: ANIMAL PHI NFRAMES AMP_DEG
    animal, phi, nf, amp = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
    O3 = 'out3'; os.makedirs(O3, exist_ok=True)
    for i in range(nf):
        th = math.radians(-amp + 2 * amp * i / (nf - 1))
        cv = build(animal, phi, th=th)
        for op in (3, 9):
            cv.render(op, outline=.22).save(f'{O3}/{animal}_{i:02d}_body@{op}.png'); ground(cv, op).save(f'{O3}/{animal}_{i:02d}_ground@{op}.png')
    json.dump(dict(box=list(BOX), phi=phi, n=nf, amp=amp), open(f'{O3}/{animal}.json', 'w'))
elif __name__ == '__main__':
    animal, phi = sys.argv[1], float(sys.argv[2]); os.makedirs(OUT, exist_ok=True)
    cv = build(animal, phi)
    for op in (3, 9):
        cv.render(op, outline=.22).save(f'{OUT}/{animal}_body@{op}.png'); ground(cv, op).save(f'{OUT}/{animal}_ground@{op}.png')
    json.dump(dict(box=list(BOX), phi=phi), open(f'{OUT}/{animal}.json', 'w'))
