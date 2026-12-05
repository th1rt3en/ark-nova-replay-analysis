"""Arcade: a 1950s glass hall under a boomerang roof (plum standing-seam top, orange fascia). Through the glass: rows of
arcade cabinets with lit screens and marquees, a pinball machine and an air hockey table on a confetti carpet, neon tubes
on the back wall, a neon joystick sign hung inside the left window. A concrete plinth with a step and two planters, a rain
claw machine standing beside the hall on the right.
python scene_arcade.py PPU OUT  ->  OUT.png, OUT.json, OUT_glass.png (where the glass is frontmost, for the reflections)"""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz, VIEW
import mats as M
import props as Pp

PPU = int(sys.argv[1]) if len(sys.argv) > 1 else 8
OUT = sys.argv[2] if len(sys.argv) > 2 else 'arcade'
S = Scene(-196, 252, -192, 42, ppu=PPU)
S.ground(-260, 300, -90, 220)

W2, FL, HG, D = 133.0, 9.5, 70.0, 84.0          # half width, floor level, glass height to the transom, depth
TR = FL + HG                                    # transom
PLUM, ORANGE, WHITE = '#55437F', '#E8792C', '#E9EDF0'
RT = 7.5                                        # roof slab thickness
RZ0, RZ1 = -13.0, D + 14                        # roof from front overhang to back overhang
ROOF = [(-174.0, 97.0), (-6.0, 86.0), (190.0, 142.0)]   # the underside along x: left tip, valley, right tip


def hr(x):
    (x0, y0), (x1, y1), (x2, y2) = ROOF
    x = np.asarray(x, float)
    return np.where(x <= x1, y0 + (y1 - y0) * (x - x0) / (x1 - x0), y1 + (y2 - y1) * (x - x1) / (x2 - x1))


frame = M.plain(WHITE, rough=.03, spec=.35)
steel = M.plain('#B8BEC4', rough=.03, spec=.85)
glass_faces = []                                # (O, U, V) of every pane, for the reflection layer


def pane(O, U, V, keep=None):
    glass_faces.append((np.array(O, float), np.array(U, float), np.array(V, float), keep))


# ---------------------------------------------------------------- materials
def carpet(u, v):
    """the arcade carpet: deep indigo with neon confetti"""
    base = col('#221C4A')
    n = fbm(u * .4, v * .4, 3, 3)
    a = base[None, :] * (.85 + .25 * n[:, None])
    e = np.zeros_like(a)
    g = 4.0
    cu, cv = np.floor(u / g), np.floor(v / g)
    h1, h2, h3 = _hash(cu, cv, 5), _hash(cu, cv, 6), _hash(cu, cv, 7)
    pu, pv = (u - cu * g) - (1 + 2 * h1), (v - cv * g) - (1 + 2 * h2)
    kind = (h3 * 3).astype(int)
    on = np.where(kind == 0, np.hypot(pu, pv) < .55, np.where(kind == 1, (np.abs(pu) < .25) & (np.abs(pv) < .8), (np.abs(pu + pv) < .35) & (np.abs(pu - pv) < 1.2)))
    on &= _hash(cu, cv, 8) > .35
    pal = np.array([col('#FF4FA8'), col('#38D9F0'), col('#F6CF3C'), col('#8CF06A')])
    c = pal[(_hash(cu, cv, 9) * 4).astype(int) % 4]
    a[on] = c[on] * .7
    e[on] = c[on] * .22
    e += base[None, :] * .05
    return {'alb': a, 'h': .05 * n, 'spec': .02, 'emis': e}


def neon_wall(seed):
    base = col('#2B2160')
    def m(u, v):
        n = fbm(u * .2, v * .2, seed, 4)
        a = base[None, :] * (.85 + .2 * n[:, None])
        e = base[None, :] * .1
        for y0, c in ((52, '#FF4FA8'), (56, '#38D9F0')):
            d = np.abs(v - (y0 + 1.6 * np.sin(u * .35 + seed)))
            core = d < .45
            glow = np.clip(1 - d / 3.5, 0, 1) ** 2
            e = e + col(c)[None, :] * (glow[:, None] * .35 + core[:, None] * .9)
            a[core] = col(c)
        return {'alb': a, 'h': .02 * n, 'spec': .05, 'emis': e}
    return m


def screen(c, seed):
    """a lit cabinet screen: a little pixel game, scanlines"""
    cc = col(c)
    def m(u, v):
        px = 1.1
        iu, iv = np.floor(u / px), np.floor(v / px)
        hsh = _hash(iu, iv, seed)
        sprite = (hsh > .78) | ((np.abs(iu - 4) < 1.5) & (np.abs(iv - 2) < 1))
        scan = .85 + .15 * (np.floor(v / .35) % 2)
        a = np.where(sprite[:, None], cc[None, :], cc[None, :] * .18 + .05) * scan[:, None]
        return {'alb': a * .5, 'h': np.zeros(len(u)), 'spec': .9, 'emis': a * 1.05}
    return m


def lit(c, k=1.0):
    cc = col(c)
    def m(u, v):
        n = vnoise(u * .8, v * .8, 3)
        a = cc[None, :] * (.85 + .2 * n[:, None])
        return {'alb': a * .6, 'h': np.zeros(len(u)), 'spec': .3, 'emis': a * k}
    return m


# ---------------------------------------------------------------- plinth, floor, walls
stone = M.ashlar('#B7BBBE', bh=FL, bw=(24, 40), mortar=.35, seed=31, grime=.12, mk=.8)
S.box(-W2 - 14, 0, -10, 2 * W2 + 28, FL, D + 22, {'front': stone, 'right': stone, 'top': M.ashlar('#C4C7C9', bh=12, bw=(18, 30), mortar=.3, seed=32, grime=0, mk=.86)})
S.box(-30, 0, -19, 60, 4.8, 9, {'front': stone, 'right': stone, 'top': M.ashlar('#C4C7C9', bh=12, bw=(15, 22), mortar=.3, seed=33, grime=0, mk=.86)})
mat_ = lambda u, v: {'alb': col('#2E2E32')[None, :] * (.9 + .15 * (np.sin(u * 3) > .6)[:, None]), 'h': .1 * (np.sin(u * 3) > .6), 'spec': .05}
S.quad((-16, 4.85, -17), (32, 0, 0), (0, 0, 7), mat_, flip=True)                       # rubber doormat on the step
S.quad((-W2, FL + .02, 0), (2 * W2, 0, 0), (0, 0, D), carpet, flip=True)               # floor
posters = [(14, 30, 30, 52, lit('#F6CF3C', .5), .3, 1.2, steel), (40, 30, 56, 52, lit('#38D9F0', .5), .3, 1.2, steel)]
S.quad((-W2, FL, D), (2 * W2, 0, 0), (0, 140, 0), M.decals(neon_wall(1), [(w + 160, 40, w + 176, 60, lit(c, .5), .3, 1.2, steel) for w, c in ((0, '#FF4FA8'), (40, '#8CF06A'))]), flip=True, keep=lambda u, v: v <= hr(-W2 + u) - FL)   # back wall (inside face, toward the viewer)
S.quad((-W2, FL, 0), (0, 0, D), (0, float(hr(-W2)) - FL, 0), M.decals(neon_wall(2), posters), flip=True)   # left wall (inside face)

# ---------------------------------------------------------------- the games inside
BODY = ['#2A3F8F', '#B0283A', '#1F7A5C', '#E2A02E', '#5B2D8C', '#2A7FB0', '#C2441E', '#3D3D9A']
SCR = ['#38D9F0', '#FF4FA8', '#8CF06A', '#F6CF3C', '#FF8A3D', '#B98CFF']


def cabinet(x, z, i, w=11.0):
    c = BODY[i % len(BODY)]
    body = M.plain(c, rough=.03, spec=.25, seed=i)
    side = M.decals(body, [(1, 6, 11, 9, M.plain(BODY[(i + 3) % 8], spec=.3), .1), (1, 10, 11, 12, M.plain('#F2F2F2', spec=.3), .1)])
    blk = M.plain('#141418', spec=.3)
    S.box(x - w / 2, FL, z, w, 17, 12, {'front': body, 'right': side, 'top': body})                          # lower body
    S.box(x - w / 2 - .4, FL + 17, z - 4.5, w + .8, 2.4, 6.5, {'front': blk, 'right': blk,                  # control panel
          'top': M.decals(M.plain('#18181C'), [(2.2, 1.5, 3.4, 2.7, M.plain('#E2453B', spec=.6), .5, 0, None, 'circle'), (w - 4, 2.6, w - 2.8, 3.8, M.plain('#F6CF3C', spec=.6), .5, 0, None, 'circle'), (w - 2.2, 1.4, w - 1, 2.6, M.plain('#38D9F0', spec=.6), .5, 0, None, 'circle')])})
    S.tube((x - w / 2 + 2.8, FL + 19.4, z - 2), (x - w / 2 + 2.8, FL + 22.4, z - 2), .3, blk)                 # the stick
    Pp.sphere(S, (x - w / 2 + 2.8, FL + 22.9, z - 2), .8, M.plain('#E2453B', spec=.7))
    S.box(x - w / 2, FL + 17, z + 2, w, 15, 10, {'front': M.decals(blk, [(1, 1.5, w - 1, 13, screen(SCR[i % 6], 40 + i), .1, .6, M.plain('#26262C'))]), 'right': side, 'top': body})
    S.box(x - w / 2, FL + 32, z, w, 6, 12, {'front': M.decals(body, [(.8, .9, w - .8, 5.1, lit(['#F6CF3C', '#FF4FA8', '#38D9F0', '#FFFFFF'][i % 4], .85), .2)]), 'right': side, 'top': body})   # marquee


for i, x in enumerate(np.linspace(-118, 118, 9)):                       # the row along the back wall
    cabinet(x, D - 14, i)
for i, x in enumerate([-104, -88, -72, 72, 88, 104]):                   # an island in the middle, an aisle to the door
    cabinet(x, 40, i + 3)
# a pinball machine near the left window: legs, tilted lit playfield, backbox
px, pz = -100, 10
for lx in (px - 7, px + 7):
    for lz in (pz + 1, pz + 22):
        S.tube((lx, FL, lz), (lx, FL + 14, lz), .7, steel)
S.box(px - 8, FL + 14, pz, 16, 5, 24, {'front': M.plain('#B0283A', spec=.3), 'right': M.decals(M.plain('#B0283A', spec=.3), [(2, 1.5, 22, 3.5, M.plain('#F6CF3C', spec=.4), .1)]), 'top': M.plain('#B0283A')})
def playfield(u, v):
    a = col('#1B5E8C')[None, :] * np.ones((len(u), 1))
    e = np.zeros_like(a)
    for cu, cv, c in ((5, 15, '#FF4FA8'), (10, 17, '#F6CF3C'), (8, 9, '#38D9F0')):
        on = np.hypot(u - cu, v - cv) < 1.4
        a[on] = col(c); e[on] = col(c) * .9
    lane = (np.abs(u - 8 - 3 * np.sin(v * .3)) < .3)
    a[lane] = col('#FFFFFF'); e[lane] = .5
    e += a * .25
    return {'alb': a, 'h': np.zeros(len(u)), 'spec': .6, 'emis': e}
S.quad((px - 7.5, FL + 19.1, pz + .5), (15, 0, 0), (0, 1.4, 23), playfield, flip=True)
S.box(px - 8, FL + 19, pz + 22, 16, 16, 4, {'front': M.decals(M.plain('#141418'), [(1, 2, 15, 14, lit('#FF8A3D', .8), .1, .6, M.plain('#F6CF3C', spec=.5))]), 'right': M.plain('#B0283A'), 'top': M.plain('#B0283A')})
# an air hockey table near the right window, the puck and two mallets
ax_, az = 86, 9
S.box(ax_ - 20, FL, az, 40, 14, 22, {'front': M.plain('#2A3F8F', spec=.3), 'right': M.plain('#2A3F8F', spec=.3), 'top': M.plain('#2A3F8F')})
def hockey(u, v):
    a = col('#DDF6FB')[None, :] * np.ones((len(u), 1))
    holes = (np.hypot((u % 1.6) - .8, (v % 1.6) - .8) < .16)
    a[holes] *= .75
    line = np.abs(u - 18) < .35
    a[line] = col('#E2453B')
    ring = np.abs(np.hypot(u - 18, v - 10) - 4) < .3
    a[ring] = col('#38D9F0')
    return {'alb': a, 'h': -.05 * holes, 'spec': .7, 'emis': a * .32}
S.quad((ax_ - 18, FL + 14.05, az + 1), (36, 0, 0), (0, 0, 20), hockey, flip=True)
S.cylinder(ax_ - 4, az + 9, 1.2, FL + 14, FL + 14.6, M.plain('#E2453B', spec=.6)); S.disk(ax_ - 4, FL + 14.6, az + 9, 1.2, M.plain('#E2453B', spec=.6))
for mx, c in ((ax_ - 13, '#F6CF3C'), (ax_ + 12, '#38D9F0')):
    S.cylinder(mx, az + 11, 2, FL + 14, FL + 15.4, M.plain(c, spec=.5)); S.disk(mx, FL + 15.4, az + 11, 2, M.plain(c, spec=.5))
    S.tube((mx, FL + 15.4, az + 11), (mx, FL + 17.6, az + 11), .8, M.plain(c, spec=.5))

# neon joystick sign hung inside the left window, on a dark backing board
nx, ny, nz_ = -62, 52, 4
S.box(nx - 13, ny - 11, nz_, 26, 22, 1.2, {'front': M.plain('#141020', spec=.2), 'right': M.plain('#141020'), 'top': M.plain('#141020')})
neonP, neonC = lit('#FF4FA8', 1.6), lit('#38D9F0', 1.6)
S.tube((nx - 8, ny - 6, nz_ - .8), (nx + 8, ny - 6, nz_ - .8), .55, neonC)
S.tube((nx - 8, ny - 6, nz_ - .8), (nx - 8, ny - 2, nz_ - .8), .55, neonC); S.tube((nx + 8, ny - 6, nz_ - .8), (nx + 8, ny - 2, nz_ - .8), .55, neonC)
S.tube((nx - 8, ny - 2, nz_ - .8), (nx + 8, ny - 2, nz_ - .8), .55, neonC)
S.tube((nx - 2, ny - 2, nz_ - .8), (nx + 1, ny + 5, nz_ - .8), .55, neonP)
for k in range(16):
    a0, a1 = 2 * np.pi * k / 16, 2 * np.pi * (k + 1) / 16
    S.tube((nx + 1.5 + 2.6 * np.cos(a0), ny + 7.6 + 2.6 * np.sin(a0), nz_ - .8), (nx + 1.5 + 2.6 * np.cos(a1), ny + 7.6 + 2.6 * np.sin(a1), nz_ - .8), .55, neonP, caps=False)
for bx in (nx + 4, nx + 7):
    Pp.sphere(S, (bx, ny - 4, nz_ - .9), .8, neonC)

# ---------------------------------------------------------------- glass walls: frames, mullions, doors
POSTS = np.linspace(-W2, W2, 9)
for x in POSTS:
    top = float(hr(x)) - .2
    S.box(x - 1.3, FL, -1.3, 2.6, top - FL, 2.6, frame)
S.box(-W2, TR, -1.6, 2 * W2, 3.2, 3.2, frame)                                       # transom beam
S.box(-W2, FL, -1.6, 2 * W2, 2.2, 3.2, frame)                                        # sill
for z in (D / 3, 2 * D / 3, D):                                                      # the right side
    S.box(W2 - 1.3, FL, z - 1.3, 2.6, float(hr(W2)) - FL, 2.6, frame)
S.box(W2 - 1.6, TR, 0, 3.2, 3.2, D, frame); S.box(W2 - 1.6, FL, 0, 3.2, 2.2, D, frame)
# panes (not drawn: the hall shows through; their reflections are added later)
for a, b in zip(POSTS[:-1], POSTS[1:]):
    pane((a, FL, -.2), (b - a, 0, 0), (0, TR - FL, 0))
    ya, yb = float(hr(a)), float(hr(b))
    hi = max(ya, yb)
    pane((a, TR + 3.2, -.2), (b - a, 0, 0), (0, hi - TR - 3.2, 0), keep=(lambda u, v, a=a, b=b: v <= hr(a + u) - TR - 3.2))
for za, zb in ((0, D / 3), (D / 3, 2 * D / 3), (2 * D / 3, D)):
    pane((W2 + .2, FL, za), (0, 0, zb - za), (0, TR - FL, 0))
    pane((W2 + .2, TR + 3.2, za), (0, 0, zb - za), (0, float(hr(W2)) - TR - 3.2, 0))
# the clerestory: from the transom up to the roof, the right side too (the roof is level along z)
# the doors: two leaves in the middle bays with steel frames and long push bars
for x0 in (-W2 / 4, 0):
    S.box(x0 + 1.3, FL + 2.2, -2.4, W2 / 4 - 2.6, 2.4, 1.6, steel)                           # bottom rail
    S.box(x0 + 1.3, TR - 4.2, -2.4, W2 / 4 - 2.6, 3, 1.6, steel)                             # top rail
    S.box(x0 + (W2 / 4 - 3.6 if x0 < 0 else 1.3), FL + 2.2, -2.4, 2.3, TR - FL - 6, 1.6, steel)   # meeting stile
    xb = x0 + (W2 / 4 - 7 if x0 < 0 else 7)
    S.tube((xb, FL + 26, -4), (xb, FL + 46, -4), .7, steel)
    S.tube((xb, FL + 26, -2.4), (xb, FL + 26, -4), .45, steel); S.tube((xb, FL + 46, -2.4), (xb, FL + 46, -4), .45, steel)

# ---------------------------------------------------------------- the boomerang roof
seam = M.metal(PLUM, seam=5.2, along='u', spec=.32, rivets=False, seed=51)
def roof_top(u, v):
    m = seam(u, v)
    m['alb'] = m['alb'] * (1 - .08 * np.clip(fbm(u * .08, v * .3, 52, 3) - .45, 0, 1)[:, None] * 3)
    return m
fasc = M.plain(ORANGE, rough=.03, spec=.25, seed=53)
soff = M.plain('#D6DADD', rough=.02, spec=.1, seed=54)
for (xa, ya), (xb, yb) in zip(ROOF[:-1], ROOF[1:]):
    S.quad((xa, ya + RT, RZ0), (xb - xa, yb - ya, 0), (0, 0, RZ1 - RZ0), roof_top, flip=True)                         # top (seams run front to back)
    S.quad((xa, ya, RZ0), (xb - xa, yb - ya, 0), (0, RT, 0), M.decals(fasc, [(0, RT - 1.1, 9e3, RT, M.plain('#F4A45E', spec=.3), .1)]), flip=True)   # fascia
    S.quad((xa, ya, RZ0), (xb - xa, yb - ya, 0), (0, 0, RZ1 - RZ0), soff, flip=False, visible=False)
(xe, ye) = ROOF[2]
S.quad((xe, ye, RZ0), (0, 0, RZ1 - RZ0), (0, RT, 0), fasc, flip=True)                                                 # the right end
# soffit lights under the front overhang, seen only as a glow on the glass (skip) — a scupper and a rain chain at the valley
# ---------------------------------------------------------------- planters by the step
def planter(x0, x1):
    S.box(x0, 0, -26, x1 - x0, 11, 12, {'front': stone, 'right': stone, 'top': M.plain('#C4C7C9', spec=.05)})
    S.quad((x0 + 1.2, 10.2, -24.8), (x1 - x0 - 2.4, 0, 0), (0, 0, 9.6), Pp.soil(), flip=True)
    rng = np.random.default_rng(int(abs(x0)))
    for k in range(int((x1 - x0) / 9)):
        cx = x0 + 5 + k * 9 + rng.uniform(-1, 1); cz = -21 + rng.uniform(-1, 1)
        for j in range(12):                                            # a spiky rosette (yucca-like)
            a = j / 12 * 2 * np.pi + rng.uniform(-.2, .2); L_ = rng.uniform(9, 14); up = rng.uniform(.5, .9)
            S.tube((cx, 10.5, cz), (cx + np.cos(a) * L_ * (1 - up * .6), 10.5 + L_ * up, cz + np.sin(a) * L_ * (1 - up * .6) * .6), .55, Pp.leaves('#5E8A4A', seed=70 + k * 9 + j, size=.4), caps=True)
planter(-84, -40)
planter(40, 84)

# ---------------------------------------------------------------- the claw machine, beside the hall on the right
cx0, cz0, cw, cd = 151.0, 16.0, 30.0, 26.0
red = M.plain('#D33A2E', rough=.03, spec=.35, seed=81)
reddec = M.decals(red, [(10, 5, 20, 16, M.plain('#2A2A2E', spec=.4), -.2, 1, steel), (13.5, 12, 16.5, 14.5, M.plain('#F6CF3C', spec=.6), .2), (2, 22.5, 28, 24, steel, .2)])
S.box(cx0, 0, cz0, cw, 26, cd, {'front': reddec, 'right': M.decals(red, [(2, 22.5, cd - 2, 24, steel, .2)]), 'top': M.plain('#1E1E24')})
# the prize pit
rng = np.random.default_rng(5)
for k in range(26):
    px_, pz_ = cx0 + rng.uniform(4, cw - 4), cz0 + rng.uniform(4, cd - 4)
    Pp.sphere(S, (px_, 26 + rng.uniform(2, 5), pz_), rng.uniform(2.2, 3.2), M.plain(['#F08BB0', '#F6CF3C', '#38D9F0', '#8CF06A', '#B98CFF', '#FF8A3D'][k % 6], rough=.4, spec=.05, seed=k))
# glass box: chrome corner posts, the gantry and the claw
for (x, z) in ((cx0 + 1, cz0 + 1), (cx0 + cw - 1, cz0 + 1), (cx0 + cw - 1, cz0 + cd - 1), (cx0 + 1, cz0 + cd - 1)):
    S.tube((x, 26, z), (x, 62, z), .9, steel)
pane((cx0, 26, cz0 + .3), (cw, 0, 0), (0, 36, 0)); pane((cx0 + cw - .3, 26, cz0), (0, 0, cd), (0, 36, 0))
S.tube((cx0 + 2, 59, cz0 + 12), (cx0 + cw - 2, 59, cz0 + 12), .7, steel)
S.tube((cx0 + 18, 59, cz0 + 12), (cx0 + 18, 46, cz0 + 12), .25, M.plain('#2A2A2E'))
S.cylinder(cx0 + 18, cz0 + 12, 1.6, 43.5, 46.5, steel); S.disk(cx0 + 18, 46.5, cz0 + 12, 1.6, steel)
for a in (0, 2.1, 4.2):
    S.tube((cx0 + 18 + 1.2 * np.cos(a), 43.5, cz0 + 12 + 1.2 * np.sin(a)), (cx0 + 18 + 3 * np.cos(a), 39.5, cz0 + 12 + 3 * np.sin(a)), .45, steel)
# marquee with chaser bulbs
S.box(cx0 - 1, 62, cz0 - 1, cw + 2, 11, cd + 2, {'front': M.decals(red, [(2.5, 2.2, cw - .5, 9, lit('#F6CF3C', .9), .2)]), 'right': red, 'top': M.plain('#B02E25')})
for k in range(9):
    Pp.sphere(S, (cx0 + 1.5 + k * (cw - 1) / 8, 74.3, cz0 - 1.2), .9, lit('#FFE7A0', 1.2))

# ---------------------------------------------------------------- render, and the glass layer
img = S.render(out_ppu=PPU // 2)
img.save(OUT + '.png')
json.dump({'anchor': S.anchor(PPU // 2), 'ppu': PPU // 2, 'size': img.size}, open(OUT + '.json', 'w'))

# glass reflection mask: pixels where a pane is in front of everything drawn
H_, W_ = S.H, S.W
mask = np.zeros(H_ * W_, np.float32)
for O, U, V, keep in glass_faces:
    lu, lv = np.linalg.norm(U), np.linalg.norm(V)
    us = np.arange(0, lu, .4 / PPU); vs = np.arange(0, lv, .4 / PPU)
    uu, vv = np.meshgrid(us, vs); uu, vv = uu.ravel(), vv.ravel()
    if keep is not None:
        k = keep(uu, vv); uu, vv = uu[k], vv[k]
    P = O + uu[:, None] * U / lu + vv[:, None] * V / lv
    sx, sy = S.proj(P)
    ix, iy = sx.astype(np.int64), sy.astype(np.int64)
    ok = (ix >= 0) & (ix < W_) & (iy >= 0) & (iy < H_)
    idx = iy[ok] * W_ + ix[ok]
    d = (P[ok] @ VIEW)
    front = d < S.zb[idx] + .05
    mask[idx[front]] = 1
f_ = PPU // (PPU // 2)
m2 = mask.reshape(H_, W_)
m2 = m2[:H_ // f_ * f_, :W_ // f_ * f_].reshape(H_ // f_, f_, W_ // f_, f_).mean((1, 3))
from PIL import Image
Image.fromarray((m2 * 255).astype(np.uint8), 'L').save(OUT + '_glass.png')
print(img.size, S.anchor(PPU // 2))
