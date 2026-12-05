"""Reconstruction (Park Nova start page): the sandbox with a big sand castle, painted.

One height field over the ground (sand floor, timber frame, castle, moat, heaps, prints, toys) in the park's oblique
view (screen x = x + .46 z, screen y = -y - .30 z, map units). Every pixel finds the nearest surface on its own screen
column, so walls are drawn from the sand that really stands there (no stretched columns). Light from the upper left
(L = -.52, .74, -.50), cast shadows, ambient occlusion, then sand colour: wet and dry, grains, brush mottling.
Thin things (spade, bucket bail, can spout and handle, flag, leaves, grass) are painted over it in 2D.

python sandbox_paint.py [PPU] [out.png]   -> PPU px per map unit (3 for the park); anchor = the sandbox centre,
canvas 311.33 x 166.33 map units with the anchor at (150, 109.67), as SANDBOX_ART in web/js/landing.js expects.
"""
import sys, math, time
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi
from matplotlib.path import Path as MPath

T0 = time.time()
PPU = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
OUTP = sys.argv[2] if len(sys.argv) > 2 else 'sandbox-castle.png'
SS = 2
P = PPU * SS                                     # canvas px per map unit
AX, AY, CW, CH = 150.0, 109.67, 311.33, 166.33
W, H = int(round(CW * P)), int(round(CH * P))
VMIN, VMAX = -70.0, 62.0                          # ground rows (screen y of the ground, relative to the anchor)
NR = int((VMAX - VMIN) * P)
U = -AX + (np.arange(W) + .5) / P                 # screen x of each column
V = VMIN + (np.arange(NR) + .5) / P               # ground screen y of each height-field row
UU, VV = np.meshgrid(U, V)
ZZ = -VV / .30                                     # world depth (away from the viewer)
XX = UU - .46 * ZZ                                 # world x
LV = np.array([-.52, .74, -.50]); LV = LV / np.linalg.norm(LV)

def hexc(s): return np.array([int(s[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255
def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

# ---------------------------------------------------------------- noise
_rng = np.random.default_rng(7)
_TILES = [ndi.gaussian_filter(_rng.random((256, 256)), 1.2, mode='wrap') for _ in range(6)]
for t in _TILES: t -= t.min(); t /= t.max()
def nz(a, b, f=1.0, s=0):
    a, b = np.broadcast_arrays(np.atleast_1d(np.asarray(a, np.float64)), np.atleast_1d(np.asarray(b, np.float64)))
    if a.size == 1: return float(ndi.map_coordinates(_TILES[s % 6], [b * f * 4.0 % 256, a * f * 4.0 % 256], order=1, mode='wrap')[0])
    return ndi.map_coordinates(_TILES[s % 6], [np.asarray(b) * f * 4.0 % 256, np.asarray(a) * f * 4.0 % 256], order=1, mode='wrap')
def fbm(a, b, f=1.0, s=0, o=3):
    r, amp, tot = 0.0, 1.0, 0.0
    for i in range(o):
        r = r + amp * nz(a + 13.7 * i, b - 7.1 * i, f * 2 ** i, s + i); tot += amp; amp *= .5
    return r / tot

# ---------------------------------------------------------------- the frame (hexagon in ground screen coords)
HEX = [(0, -62), (97, -33), (97, 25), (0, 54), (-97, 25), (-97, -33)]
def to_world(u, v): z = -v / .30; return u - .46 * z, z
HEXW = [to_world(*p) for p in HEX]
inside = MPath(HEX).contains_points(np.c_[UU.ravel(), VV.ravel()]).reshape(UU.shape)
# world distance to each edge (for boards) and to the corners (posts)
dist_edge = np.full(UU.shape, 1e9); along = np.zeros(UU.shape); edge_k = np.zeros(UU.shape, int)
for k in range(6):
    (ax_, az_), (bx_, bz_) = HEXW[k], HEXW[(k + 1) % 6]
    ex, ez = bx_ - ax_, bz_ - az_; L2 = ex * ex + ez * ez
    t = np.clip(((XX - ax_) * ex + (ZZ - az_) * ez) / L2, 0, 1)
    d = np.hypot(XX - ax_ - t * ex, ZZ - az_ - t * ez)
    m = d < dist_edge; dist_edge = np.where(m, d, dist_edge); along = np.where(m, t * math.sqrt(L2), along); edge_k = np.where(m, k, edge_k)
dist_post = np.min([np.maximum(np.abs(XX - cx), np.abs(ZZ - cz)) for cx, cz in HEXW], 0)

BOARD_T, BOARD_H = 4.2, 7.0
board = inside & (dist_edge < BOARD_T)
post = inside & (dist_post < 3.3)
FLOOR = 4.2                                        # the sand stands a little below the boards' top

# ---------------------------------------------------------------- height field parts (world x, z)
Hf = np.zeros(UU.shape, np.float32)                 # the height field
ID = np.zeros(UU.shape, np.int16)                   # 0 lawn, 1 floor sand, 2 castle sand, 3 water, 4 wood, 5 bucket, 6 truck yellow, 7 truck red,
                                                    # 8 tyre, 9 can, 10 sticks, 11 spill on the lawn, 12 heap sand, 13 mould tower
def put(h, ident, where=None):
    global Hf, ID
    m = h > Hf if where is None else (h > Hf) & where
    Hf = np.where(m, h, Hf); ID = np.where(m, ident, ID)

# the floor: lumpy, scuffed, drifts against the boards, lower in the middle where the kids dig
und = (fbm(XX * .05, ZZ * .05, 1, 1) - .5) * 2.0 + (fbm(XX * .16, ZZ * .16, 1, 2) - .5) * 1.3 + (nz(XX * .55, ZZ * .55, 1, 3) - .5) * .45
drift = 1.7 * np.exp(-np.maximum(dist_edge - BOARD_T, 0) / 3.2) * (.6 + .8 * fbm(along * .12, edge_k * 3.1, 1, 4))
floor = FLOOR + und + drift
# scoops and lumps (hands, spades)
rs = np.random.default_rng(11)
for i in range(40):
    u0, v0 = rs.uniform(-88, 88), rs.uniform(-50, 50)
    if not MPath(HEX).contains_point((u0, v0)): continue
    x0, z0 = to_world(u0, v0); r = rs.uniform(2.5, 6.5); d = np.hypot(XX - x0, (ZZ - z0) * .8)
    floor = floor + (rs.uniform(-1.1, .9)) * np.exp(-(d / r) ** 2)
# bare footprints walking up to the bridge, and a handprint
def footprint(u0, v0, ang, left, depth=.75):
    global floor
    x0, z0 = to_world(u0, v0); ca, sa = math.cos(ang), math.sin(ang)
    lx, lz = (XX - x0) * ca + (ZZ - z0) * sa, -(XX - x0) * sa + (ZZ - z0) * ca          # lx along the foot (toes ahead)
    lz = lz * (1 if left else -1)
    sole = np.exp(-((lx / 2.1) ** 2 + ((lz - .25 * np.clip(lx, -2, 2) * .2) / (.95 + .25 * np.clip(lx, 0, 2))) ** 2) ** 2)
    heel = np.exp(-(((lx + 1.4) / .9) ** 2 + (lz / .75) ** 2) ** 2)
    toes = sum(np.exp(-(((lx - 2.55 + abs(k - 1.2) * .25) / .38) ** 2 + ((lz - (k - 2) * .48 - .15) / (.36 - k * .03)) ** 2) ** 2) for k in range(5))
    dent = np.maximum(np.maximum(sole * .85, heel), toes * .8)
    floor = floor - depth * dent + .25 * np.exp(-(((lx) / 3.2) ** 2 + (lz / 1.9) ** 2)) * (1 - dent) * .5
steps = [(10, 50), (4, 46.5), (8, 43), (2, 39.5), (6, 36), (-1, 32.5), (3, 29)]
for i, (u0, v0) in enumerate(steps):
    ang = math.atan2(-(-(32.0) / .30 + 50 / .30), 0)      # walking away from the viewer (+z)
    footprint(u0, v0, math.pi / 2 + .12 * (-1) ** i, i % 2 == 0)
def handprint(u0, v0):
    global floor
    x0, z0 = to_world(u0, v0)
    dx, dz = XX - x0, ZZ - z0
    palm = np.exp(-((dx / 1.6) ** 2 + (dz / 1.5) ** 2) ** 2)
    fing = sum(np.exp(-(((dx - (k - 1.5) * .85) / .32) ** 2 + ((dz - 2.3 - (1 - abs(k - 1.5) * .3) * .4) / .9) ** 2) ** 2) for k in range(4))
    th = np.exp(-(((dx + 2.0) / .4) ** 2 + ((dz - .6) / .75) ** 2) ** 2)
    floor = floor - .6 * np.maximum(np.maximum(palm, fing), th)
handprint(-26, 24.5)
# rake marks behind the watering can
for k in range(7):
    x0, z0 = to_world(60, 8 + k * 1.6)
floor = floor - .22 * (np.sin((ZZ * .30) * 2 * math.pi / 1.55) > .55) * smooth(0, 1, 1 - np.abs(UU - 82) / 9) * smooth(0, 1, 1 - np.abs(VV + 16) / 9)

# the moat (dug by hand: uneven banks, the dug sand piled on the outer bank)
MCX, MCY = -2.0, -2.4
wob = (fbm(np.arctan2(VV - MCY, (UU - MCX) / 2.9) * 5, 0 * VV + 3, 1, 5) - .5) * 2.2 + (nz(XX * .25, ZZ * .25, 1, 9) - .5) * .8
e = np.hypot((UU - MCX) / 72.0, (VV - MCY) / 25.5)
e_in = np.hypot((UU - MCX) / 59.0, (VV - MCY) / 19.0)
t_ring = np.clip((e_in - 1 - .05 * wob) / np.maximum(e_in - 1 + (1 - e), 1e-3), 0, 1) * (e_in > 1 + .05 * wob) * (e < 1 + .04 * wob)
prof = np.sin(np.clip(t_ring, 0, 1) * math.pi) ** .6
moat_depth = 5.2 * prof * (1 + .25 * (fbm(XX * .2, ZZ * .2, 1, 6) - .5))
pile = 1.9 * smooth(.98, 1.05, e) * smooth(1.25, 1.07, e) * (.5 + 1.0 * fbm(XX * .18, ZZ * .18, 1, 7))   # the dug sand
isl = .7 * smooth(1.0, .9, e_in)                                                                         # the island, patted down
floor = floor - moat_depth + pile + isl
WL = FLOOR - 2.4                                                                                         # water level
ground_under = floor.copy()
put(np.where(inside & ~board, floor, -50).astype(np.float32), 1)
# water
wat = inside & (floor < WL) & ~board
water_depth = np.where(wat, WL - floor, 0)
put(np.where(wat, WL + .001, -50).astype(np.float32), 3)

# the frame: two stacked boards on each side, posts at the corners, the top edge worn and rounded
s_in = dist_edge / BOARD_T
btop = BOARD_H - .55 * smooth(.55, 1, s_in) - .45 * smooth(.35, 0, s_in) + .12 * (nz(along * .4, edge_k * 5., 1, 2) - .5)
put(np.where(board, btop, -50).astype(np.float32), 4)
put(np.where(post, BOARD_H + 1.4 - .5 * smooth(2.5, 3.3, dist_post), -50).astype(np.float32), 4)

# ---------------------------------------------------------------- the castle (bucket-moulded towers, hand-patted walls)
def tower(cx, cz, Rb, Rt, Ht, base=FLOOR, n_merl=7, seed=0, merl=True, ribs=True):
    dx, dz = XX - cx, ZZ - cz; th = np.arctan2(dz, dx)
    r0 = np.hypot(dx, dz)
    # the side is r(theta, h) = taper(h) + lumps(theta, h): solve for h by fixed point, so the lumps are real lumps on the
    # wall (both ways), not vertical grooves
    ero_f = lambda hh: (fbm(th * Rb * .16, hh * .16, 1, seed) - .5) * .55 + (nz(th * Rb * .5, hh * .5, 1, seed + 4) - .5) * .16
    h0 = Ht * np.clip((Rb - r0) / (Rb - Rt), 0, 1)
    for _ in range(3): h0 = Ht * np.clip((Rb - r0 + ero_f(h0)) / (Rb - Rt), 0, 1)
    r = r0 - ero_f(h0)
    rib = .32 * np.sin(h0 / Ht * 2 * math.pi * 5.0 + .5) if ribs else 0                   # the bucket's ribs, printed in the sand
    h = Ht * np.clip((Rb - r + rib) / (Rb - Rt), 0, 1)
    # the rim: rounded, battlements pinched by fingers (uneven), chipped
    rim = smooth(Rt - 3.4, Rt - 2.2, r)
    if merl:
        ph = (th + seed * .7) * n_merl / (2 * math.pi)
        fr = (ph + .08 * np.sin(ph * 2.3 + seed)) % 1
        notch = smooth(.30, .20, np.abs(fr - .5)) * rim
        h = h - 4.2 * notch * (1 + .3 * (nz(ph * 3, seed, 1, seed + 1) - .5))
        h = h - 2.0 * (1 - rim) * (r < Rt - 2.2)                                           # the wall walk inside
    h = h - .9 * smooth(Rt - .9, Rt + .2, r) * (h > Ht * .9)                              # rounded top edge
    chip = np.clip((fbm(th * 4 + seed, h0 * .25, 1, seed + 2) - .72) * 6, 0, 1) * smooth(Ht * .7, Ht, h0)
    h = h - 2.6 * chip * (r > Rt - 3)
    slump = 2.6 * np.exp(-np.maximum(r - Rb, 0) / 2.6) * (r > Rb - .3) * (.6 + .7 * fbm(th * 3, seed, 1, seed + 3))
    if base > FLOOR + 1: slump = slump * 0
    return np.where(h > .05, base + h, np.where(slump > .08, base + slump - .3, -50))

def wall(x0, x1, z0, z1, Ht, slots, seed=0, base=FLOOR, batter=1.6, axis='x'):
    if axis == 'x':  a, b, a0, a1, b0, b1 = XX, ZZ, x0, x1, z0, z1
    else:            a, b, a0, a1, b0, b1 = ZZ, XX, z0, z1, x0, x1
    bc, bw = (b0 + b1) / 2, (b1 - b0) / 2
    db0 = bw - np.abs(b - bc); da = np.minimum(a - a0, a1 - a)
    pat_f = lambda hh: (fbm(a * .22, hh * .22, 1, seed) - .5) * .45 + (nz(a * .6, hh * .6, 1, seed + 3) - .5) * .14   # hand-patted
    hh = Ht * np.clip(db0 / batter, 0, 1)
    for _ in range(3): hh = Ht * np.clip((db0 + pat_f(hh)) / batter, 0, 1)
    db = db0 + pat_f(hh)
    h = Ht * np.clip(db / batter, 0, 1) * smooth(-1, 1.5, da)
    for s in slots:
        w = 1.8 + .5 * nz(s, seed, 1, seed)
        h = h - 4.0 * smooth(w + .5, w - .4, np.abs(a - s)) * smooth(Ht - 6, Ht - 1, h)
    h = h - .8 * smooth(.5, 0, db - batter) * (h > Ht * .8)
    slump = 2.2 * np.exp(-np.maximum(-db, 0) / 2.4) * (db < .2) * smooth(-1, 1.5, da) * (.6 + .8 * fbm(a * .3, b, 1, seed + 2))
    if base > FLOOR + 1: slump = slump * 0
    return np.where(h > .05, base + h, np.where(slump > .08, base + slump - .3, -50))

def drip(cx, cz, base, sizes, seed=5):
    out = np.full(UU.shape, -50.0, np.float32); y = base
    for i, r in enumerate(sizes):
        ox, oz = .5 * math.sin(i * 2.1 + seed), .5 * math.cos(i * 1.7 + seed)
        y = y + r * .95
        d = np.hypot(XX - cx - ox, (ZZ - cz - oz))
        lump = (nz(XX * .9 + i, ZZ * .9, 1, seed + i) - .5) * .8
        top = y + np.sqrt(np.clip(r * r - d * d, 0, None)) * .78 + lump
        out = np.maximum(out, np.where(d < r + lump * .4, top, -50))
    return out

CAS = []
TWF = [(-33.0, -11.0), (35.0, -11.0)]
CAS.append(wall(-34, 36, 29, 37, 19, [-26, -19, -12, -5, 2, 9, 16, 23, 30], 21))           # back wall
CAS.append(np.maximum(wall(-40, -33, -11, 30, 18, [-4, 3, 10, 17, 24], 22, axis='z'), wall(34, 41, -11, 30, 18, [-4, 3, 10, 17, 24], 23, axis='z')))   # side walls
CAS.append(tower(-28.0, 33.0, 10.5, 8.4, 27.0, seed=4, n_merl=6))
CAS.append(tower(30.0, 33.0, 10.5, 8.4, 27.0, seed=5, n_merl=6))
CAS.append(tower(1.0, 18.0, 18.5, 15.5, 38.0, seed=1, n_merl=9))                             # the keep, first bucket
CAS.append(tower(1.0, 18.0, 11.5, 9.4, 21.0, base=FLOOR + 36.0, seed=2, n_merl=7))           # second bucket on top
CAS.append(drip(1.3, 18.0, FLOOR + 55.0, [4.6, 3.8, 3.1, 2.5, 1.9, 1.4], 3))                 # dribbled spire
CAS.append(wall(-22, 24, -16, -6, 21, [-17, -11, -5, 1, 7, 13, 19], 24))                     # the gate wall
for (cx, cz), sd in zip(TWF, (6, 7)): CAS.append(tower(cx, cz, 13.5, 11.0, 32.0, seed=sd, n_merl=7))
rc = np.random.default_rng(21)
FEET = [(-33, -11, 15.0), (35, -11, 15.0), (1, 18, 21.0), (-28, 33, 12.0), (30, 33, 12.0)]
for i in range(60):          # little lumps of fallen sand round the castle's feet
    cxs, czs, R_ = FEET[rc.integers(0, len(FEET))]; ang = rc.uniform(-math.pi, 0)
    rr_ = R_ + rc.uniform(.3, 4.5); x0, z0 = cxs + rr_ * math.cos(ang), czs + rr_ * math.sin(ang)
    rb = rc.uniform(.6, 1.6); d = np.hypot(XX - x0, ZZ - z0)
    CAS.append(np.where(d < rb, FLOOR + .3 + rb * .8 * np.sqrt(np.clip(1 - (d / rb) ** 2, 0, 1)), -50))
cas = np.max(CAS, 0)
put(np.where(inside & ~board, cas, -50).astype(np.float32), 2)

# heaps (loose sand) and a freshly turned-out bucket tower beside the left bank
def heap(u0, v0, Pk, Rb, seed):
    x0, z0 = to_world(u0, v0); dx, dz = XX - x0, ZZ - z0
    r = np.hypot(dx, dz * .9) * (1 + .25 * (fbm(dx * .3 + seed, dz * .3, 1, seed) - .5))
    t = np.clip(1 - r / Rb, 0, 1)
    return np.where(t > 0, FLOOR - .4 + Pk * t ** 1.4 * (1 + .18 * (nz(dx * 1.1, dz * 1.1, 1, seed) - .5)), -50)
HEAPS = [(44, 33, 7.5, 10.0, 31), (-84, 9, 5.0, 8.0, 32), (-62, 30, 3.2, 7.0, 33)]
for (u0, v0, Pk, Rb, sd) in HEAPS: put(heap(u0, v0, Pk, Rb, sd).astype(np.float32), 12, inside & ~board)
mx, mz = to_world(-83, 2.5)
put(np.where(inside & ~board, tower(mx, mz, 4.8, 4.0, 8.5, seed=9, merl=False), -50).astype(np.float32), 13)
# a starfish pressed out of a mould
sx_, sz_ = to_world(-24, 42.5); dx, dz = XX - sx_, ZZ - sz_; th = np.arctan2(dz, dx); rr = np.hypot(dx, dz)
star_r = 2.2 + 2.6 * np.clip(np.cos(5 * (th - .3)), 0, 1) ** 2.2
floor_star = np.where(rr < star_r, FLOOR + .2 + 1.1 * smooth(star_r, star_r - 1.2, rr) * (1 - rr / 9), -50)
put(floor_star.astype(np.float32), 13, inside & ~board)

# ---------------------------------------------------------------- toys (plastic)
def cyl(u0, v0, R, Ht, base, ident, rim=None, fill=None):
    x0, z0 = to_world(u0, v0); d = np.hypot(XX - x0, ZZ - z0)
    h = np.where(d < R, base + Ht, -50)
    if rim is not None: h = np.where(d < R - rim, base + fill, h)
    put(h.astype(np.float32), ident)
    return x0, z0
# the blue bucket, sunk a little, full of sand
bx, bz = cyl(16, 40.5, 5.4, 9.0, FLOOR - 1.2, 5, rim=.7, fill=7.6)
d = np.hypot(XX - bx, ZZ - bz); put(np.where(d < 4.7, FLOOR - 1.2 + 7.6 + 1.2 * np.sqrt(np.clip(1 - (d / 4.7) ** 2, 0, 1)), -50).astype(np.float32), 12)
# the green watering can
cx_, cz_ = cyl(82, 3.0, 4.3, 8.2, FLOOR - .6, 9)
# the toy dump truck (cab on the left, bed full of sand), half sunk
tx, tz = to_world(-39, 31.5)
def box(x0, x1, z0, z1, y0, y1, ident, round_=.6):
    da = np.minimum(np.minimum(XX - x0, x1 - XX), np.minimum(ZZ - z0, z1 - ZZ))
    h = np.where(da > 0, y1 - round_ * smooth(round_, 0, da), -50)
    put(h.astype(np.float32), ident)
box(tx - 7.5, tx + 7.5, tz - 3.6, tz + 3.6, FLOOR, FLOOR + 3.0, 7)                           # chassis
box(tx - 1.0, tx + 7.5, tz - 3.8, tz + 3.8, FLOOR, FLOOR + 6.6, 7)                           # the bed (red)
dd = np.hypot((XX - tx - 3.2) / 3.6, (ZZ - tz) / 3.0)
put(np.where((dd < 1) & (np.abs(XX - tx - 3.2) < 4.0) & (np.abs(ZZ - tz) < 3.3), FLOOR + 6.0 + 2.4 * np.sqrt(np.clip(1 - dd * dd, 0, 1)), -50).astype(np.float32), 12)
box(tx - 7.8, tx - 1.8, tz - 3.5, tz + 3.5, FLOOR, FLOOR + 8.8, 6, .9)                       # the cab (yellow)
for wx in (-4.6, 4.4):                                                                      # wheels: half sunk, their side toward us
    for wz in (-3.9,):
        x0, z0 = tx + wx, tz + wz
        d = np.abs(XX - x0); h = FLOOR - .6 + np.sqrt(np.clip(2.6 ** 2 - d * d, 0, None))
        put(np.where((d < 2.6) & (ZZ > z0 - 1.6) & (ZZ < z0 + .2), h, -50).astype(np.float32), 8)
# the bridge: lolly sticks laid across the moat in front of the gate
for k, off in enumerate((-3.3, -1.1, 1.1, 3.3)):
    gx, gz = 1.0 + off, -16.0
    dirx, dirz = .46, -1.0; nrm = math.hypot(dirx, dirz); dirx, dirz = dirx / nrm, dirz / nrm
    s = (XX - gx) * dirx + (ZZ - gz) * dirz; q = (XX - gx) * (-dirz) + (ZZ - gz) * dirx
    h = np.where((s > 2.0) & (s < 33.0 + .8 * k) & (np.abs(q) < .95), WL + 1.7 + .25 * (k % 2) - .15 * smooth(.6, .95, np.abs(q)), -50)
    put(h.astype(np.float32), 10)

print('height field', round(time.time() - T0, 1), 's')

# ---------------------------------------------------------------- lighting on the height field
Hs_ = ndi.gaussian_filter(Hf, (1.4 * P / 3, .9 * P / 3))
dHu = np.gradient(Hs_, axis=1) * P; dHv = np.gradient(Hs_, axis=0) * P
# limit runaway gradients at cliffs a bit so normals stay sane
dHx = dHu; dHz = .46 * dHu - .30 * dHv
N = np.stack([-dHx, np.ones_like(dHx), -dHz], -1); N /= np.linalg.norm(N, axis=-1, keepdims=True)
# shadows: march toward the sun over the height field
du, dv, dh = (LV[0] + .46 * LV[2]), -.30 * LV[2], LV[1]
step = .45; occ = np.zeros(UU.shape, np.float32)
rows, cols = np.mgrid[0:NR, 0:W].astype(np.float32)
for i in range(1, 150):
    t = i * step
    hs = ndi.map_coordinates(Hf, [rows + dv * t * P, cols + du * t * P], order=1, mode='nearest')
    occ = np.maximum(occ, np.clip((hs - (Hf + dh * t)) / (.25 + .06 * t), 0, 1))
shadow = ndi.gaussian_filter(occ, .8)
ao = np.clip((ndi.gaussian_filter(Hf, 4 * P / 3) - Hf) / 3.0, 0, 1) * .55 + np.clip((ndi.gaussian_filter(Hf, 1.2 * P / 3) - Hf) / 1.0, 0, 1) * .35
wet = np.clip(ndi.gaussian_filter((ID == 3).astype(np.float32), 2.2 * P / 3) * 2.4, 0, 1)
print('light', round(time.time() - T0, 1), 's')

# ---------------------------------------------------------------- per pixel: the nearest surface on the column
TOP = VV - Hf                                        # screen y of each height-field sample
SY = -AY + (np.arange(H) + .5) / P
K = np.full((H, W), -1, np.int32); FR = np.zeros((H, W), np.float32)
for j in range(W):
    col = TOP[:, j]; S = np.minimum.accumulate(col[::-1])[::-1]
    k = np.searchsorted(S, SY, side='right') - 1
    kk = np.clip(k, 0, NR - 2)
    t0, t1 = col[kk], col[kk + 1]
    f = np.clip((SY - t0) / np.maximum(t1 - t0, 1e-6), 0, 1); f = np.where(k >= NR - 1, 0, f)
    K[:, j] = k; FR[:, j] = f
hit = K >= 0
k0 = np.clip(K, 0, NR - 2); k1 = k0 + 1; jj = np.broadcast_to(np.arange(W)[None], (H, W))
def lerp_attr(A): return A[k0, jj] * (1 - FR) + A[k1, jj] * FR
hp = lerp_attr(Hf); vp = lerp_attr(VV); up = np.broadcast_to(U[None], (H, W))
zp = -vp / .30; xp = up - .46 * zp; yp = hp
idp = np.where(Hf[k0, jj] >= Hf[k1, jj], ID[k0, jj], ID[k1, jj])
Np = lerp_attr(N.reshape(NR, W, 3).transpose(2, 0, 1).reshape(3, NR, W).transpose(1, 2, 0)) if False else None
Ng = np.stack([lerp_attr(N[..., c]) for c in range(3)], -1); Ng /= np.linalg.norm(Ng, axis=-1, keepdims=True)
_P3 = np.stack([up - .46 * (-vp / .30), hp, -vp / .30], -1)
_ok = (hit & ~((np.abs(np.gradient(vp, axis=0)) > .6) | (np.abs(np.gradient(vp, axis=1)) > .6))).astype(np.float32)
_wsum = ndi.gaussian_filter(_ok, (1.5, 4.0)) + 1e-6
_P3 = np.stack([ndi.gaussian_filter(_P3[..., c] * _ok, (1.5, 4.0)) / _wsum for c in range(3)], -1)   # the row grid's jitter smoothed out
dPi = np.gradient(_P3, axis=0); dPj = np.gradient(_P3, axis=1)
Ns = np.cross(dPi, dPj); Ns /= np.maximum(np.linalg.norm(Ns, axis=-1, keepdims=True), 1e-6)
Ns = np.where((Ns[..., 1:2] < 0) | (Ns[..., 2:3] > .3), -Ns, Ns)
_jmp = (np.abs(np.gradient(vp, axis=0)) > .6) | (np.abs(np.gradient(vp, axis=1)) > .6) | ~hit
wall_px = (np.abs(Ng[..., 1]) < .75) & ~_jmp
Np = np.where(wall_px[..., None], Ns, Ng)
Np = np.stack([ndi.gaussian_filter(Np[..., c], 1.0) for c in range(3)], -1); Np /= np.linalg.norm(Np, axis=-1, keepdims=True)
shp = lerp_attr(shadow); aop = lerp_attr(ao); wetp = lerp_attr(wet); wdp = lerp_attr(water_depth)
def _wsmooth(A):   # the same row-jitter smoothing for the per-column shadow / AO on walls
    _o = (hit & (np.abs(Ng[..., 1]) < .75)).astype(np.float32); return np.where(_o > 0, ndi.gaussian_filter(A * _o, (1.5, 4.0)) / (ndi.gaussian_filter(_o, (1.5, 4.0)) + 1e-6), A)
shp = _wsmooth(shp); aop = _wsmooth(aop)
s_inp = lerp_attr(s_in); alongp = lerp_attr(along); ekp = np.where(FR < .5, edge_k[k0, jj], edge_k[k1, jj])
print('columns', round(time.time() - T0, 1), 's')

# ---------------------------------------------------------------- colour
dif = np.clip(Np @ LV, 0, 1)
dif = .7 * dif + .3 * np.round(dif * 4) / 4                                # a touch of gouache banding
wallness = np.clip(1 - np.abs(Np[..., 1]), 0, 1)
ta, tb = np.where(wallness > .55, xp + zp * .55, xp), np.where(wallness > .55, yp * 1.15, zp * .6)
rgb = np.zeros((H, W, 3), np.float32)
def sel(*ids): return np.isin(idp, ids) & hit

# sand: dry warm gold, damp castle, wet near water; grains and brush mottling
dry, dry2, damp, wetc = hexc('#E3BF7F'), hexc('#F0D49B'), hexc('#D6AC6F'), hexc('#9E7447')
mot = fbm(ta * .09, tb * .09, 1, 11); mot2 = fbm(ta * .35, tb * .35, 1, 12)
sand = dry[None, None] * (1 - .55 * mot2[..., None] * .5) + (dry2 - dry)[None, None] * np.clip((mot - .45) * 2, 0, 1)[..., None]
cast = damp[None, None] * (.92 + .16 * mot[..., None]) + (dry - damp)[None, None] * np.clip((Np[..., 1] - .55) * 1.6, 0, 1)[..., None] * (.4 + .5 * mot2[..., None])
cast = cast * (1 - .10 * smooth(10, 0, yp - FLOOR)[..., None])                # darker, wetter low down
s_ = np.where(sel(2, 13)[..., None], cast, sand)
s_ = s_ * (1 - .38 * wetp[..., None]) + wetc[None, None] * .18 * wetp[..., None]
heapc = s_ * 1.03
rgb = np.where(sel(1, 2, 12, 13)[..., None], s_, rgb)
rgb = np.where(sel(12)[..., None], heapc, rgb)

# castle details: gate, arrow slits, pressed shells and pebbles
gate = sel(2) & (Np[..., 2] < -.45) & (np.abs(xp - 1.0) < 4.6) & ((yp - FLOOR < 10.5) | (np.hypot(xp - 1.0, yp - FLOOR - 10.5) < 4.6)) & (zp < -12)
rgb = np.where(gate[..., None], hexc('#4E3721')[None, None] * (.75 + .35 * np.clip((yp - FLOOR) / 15, 0, 1))[..., None], rgb)
rim_g = sel(2) & (Np[..., 2] < -.45) & ~gate & (np.abs(xp - 1.0) < 5.6) & ((yp - FLOOR < 10.5) | (np.hypot(xp - 1.0, yp - FLOOR - 10.5) < 5.6)) & (zp < -12)
rgb = np.where(rim_g[..., None], rgb * 1.08, rgb)
for (cx, cz, R, hh, angs) in ((-33, -11, 12.4, 22, (-1.45,)), (35, -11, 12.4, 22, (-1.7,)), (1, 18, 16.9, 28, (-1.3, -1.95)), (1, 18, 10.3, 47, (-1.6,))):
    thp = np.arctan2(zp - cz, xp - cx)
    for a0 in angs:
        dd_ = np.hypot((thp - a0) * R, (yp - FLOOR - hh) * .85)
        hole = sel(2) & (dd_ < 1.25) & (np.hypot(xp - cx, zp - cz) < R + 3)
        rimw = sel(2) & (dd_ >= 1.25) & (dd_ < 1.75) & (np.hypot(xp - cx, zp - cz) < R + 3)
        rgb = np.where(hole[..., None], hexc('#5C4128')[None, None] * (.8 + .3 * np.clip((yp - FLOOR - hh) / 1.2, -1, 1))[..., None], rgb)
        rgb = np.where(rimw[..., None], rgb * 1.1, rgb)
rs2 = np.random.default_rng(5)
SHELLS = []
for i in range(7):
    sxw = rs2.uniform(-18, 20); syw = FLOOR + rs2.uniform(7, 15)
    if abs(sxw - 1) < 6.5: continue
    SHELLS.append((sxw, syw, rs2.choice(['#F7E2D2', '#F3EADB', '#EFC9B2', '#F8EEE0']), rs2.uniform(1.7, 2.3)))
for (sxw, syw, col, r) in SHELLS:                    # cockle shells pressed into the gate wall: fan shaped, ribbed
    dxs, dys = xp - sxw, yp - syw
    fan = (np.hypot(dxs, dys + r * .45) < r) & (dys > -r * .45)
    m = sel(2) & (Np[..., 2] < -.4) & (zp < -12) & fan
    ang_ = np.arctan2(dys + r * .45, dxs)
    rib = .9 + .14 * np.cos(ang_ * 11)
    lit = (.85 + .25 * np.clip((-dxs * .6 + dys * .8) / r, -1, 1)) * rib
    rgb = np.where(m[..., None], hexc(col)[None, None] * lit[..., None], rgb)

# water: sand showing through the shallows, murky green-brown deeper, sky streaks
deep = np.clip(wdp / 2.6, 0, 1)[..., None]
wcol = (wetc * .85)[None, None] * (1 - deep) + hexc('#5F7C6C')[None, None] * deep
streak = np.clip((fbm(up * .08, vp * .9, 1, 14) - .58) * 5, 0, 1)
wcol = wcol * (.92 + .12 * fbm(up * .2, vp * 1.4, 1, 15)[..., None]) + hexc('#CFE0D8')[None, None] * (.30 * streak * deep[..., 0])[..., None]
rgb = np.where(sel(3)[..., None], wcol, rgb)

# timber: weathered boards, grain along each side, sand dust on the top
seam = smooth(.25, 0, np.abs(yp - 3.1)) * (wallness > .4)
grain = fbm(alongp * .05, (yp * 1.6 + s_inp * 4 + ekp * 7) * .9, 1, 16)
wood = hexc('#A8835A')[None, None] * (.78 + .42 * grain[..., None]) * (1 - .35 * seam[..., None])
topw = Np[..., 1] > .6
wood = np.where(topw[..., None], wood * 1.12 + hexc('#D8BC8C')[None, None] * .18 * np.clip(fbm(alongp * .3, s_inp * 3, 1, 17) - .3, 0, 1)[..., None], wood)
knot = np.clip((fbm(alongp * .5, yp * .9 + ekp, 1, 18) - .8) * 8, 0, 1)
wood = wood * (1 - .35 * knot[..., None])
rgb = np.where(sel(4)[..., None], wood, rgb)

# plastic toys
def plastic(base): return hexc(base)[None, None] * (.96 + .08 * fbm(xp * .5, yp * .5, 1, 19)[..., None])
rgb = np.where(sel(5)[..., None], plastic('#2F78B6'), rgb)
rgb = np.where(sel(6)[..., None], plastic('#E8B52A'), rgb)
rgb = np.where(sel(7)[..., None], plastic('#C9452F'), rgb)
rgb = np.where(sel(8)[..., None], plastic('#2E2A27'), rgb)
rgb = np.where(sel(9)[..., None], plastic('#3D8C58'), rgb)
rgb = np.where(sel(10)[..., None], hexc('#D6B98A')[None, None] * (.9 + .2 * fbm(xp * .3, zp * 2, 1, 20)[..., None]), rgb)
# hubs on the wheels, the cab's window
for wx in (-4.6, 4.4):
    hub = sel(8) & (np.hypot(xp - tx - wx, (yp - FLOOR + .6) * 1.0) < 1.05)
    rgb = np.where(hub[..., None], hexc('#E8B52A')[None, None], rgb)
win = sel(6) & (np.abs(xp - tx + 4.8) < 2.4) & (yp > FLOOR + 5.0) & (yp < FLOOR + 7.8) & (Np[..., 2] < -.5)
rgb = np.where(win[..., None], hexc('#8FB4C2')[None, None], rgb)
win2 = sel(6) & (Np[..., 0] < -.5) & (yp > FLOOR + 5.0) & (yp < FLOOR + 7.8) & (np.abs(zp - tz) < 2.6)
rgb = np.where(win2[..., None], hexc('#9CC0CC')[None, None], rgb)
# sand dusting on the toys
dust = np.clip((fbm(xp * .6, yp * .9 + zp * .2, 1, 21) - .45) * 2.2, 0, 1) * sel(5, 6, 7, 9) * (.5 + .5 * smooth(FLOOR + 4, FLOOR, yp))
rgb = rgb * (1 - .5 * dust[..., None]) + dry[None, None] * .5 * dust[..., None]

# light it
sun = hexc('#FFF1D8'); amb = hexc('#B7A6B4')
lightc = amb[None, None] * .46 + sun[None, None] * (.78 * dif * (1 - .9 * shp))[..., None]
lightc = lightc * (1 - .45 * aop[..., None])
spec = (sel(5, 6, 7, 9) * np.clip(Np @ (LV + np.array([0, 0, -1.0])) / 1.6, 0, 1) ** 16 * (1 - shp))[..., None]
col = rgb * lightc + spec * .22
wspec = (sel(3) * streak * (1 - shp) * .18)[..., None]
col = col + wspec

# grains: salt and pepper, a few quartz and dark grains on the sand (per canvas pixel)
gr = np.random.default_rng(3).random((H, W)).astype(np.float32)
sandish = sel(1, 2, 12, 13)
col = col * (1 + (gr - .5)[..., None] * np.where(sandish, .16, .05)[..., None])
g2 = np.random.default_rng(4).random((H, W))
col = np.where((sandish & (g2 > .985))[..., None], col * 1.22, col)
col = np.where((sandish & (g2 < .012))[..., None], col * .7, col)

# soft dark contours where something stands in front of what is behind it
vpb = np.where(hit, vp, -999)
jump = np.zeros((H, W), bool)
jump[:, 1:] |= np.abs(vpb[:, 1:] - vpb[:, :-1]) > 2.0
jump[1:, :] |= (vpb[:-1, :] - vpb[1:, :]) > 2.0
jump &= hit & ~sel(3)
cont = ndi.gaussian_filter(jump.astype(np.float32), .7)
col = col * (1 - .28 * np.clip(cont * 2.2, 0, 1)[..., None]) + hexc('#4A3320')[None, None] * (.08 * np.clip(cont * 2.2, 0, 1))[..., None]

# the lawn: only the shadows and the contact darkening reach it, plus sand spilled over the front boards
lawn = (idp == 0) & hit
alpha = np.where(hit & ~lawn, 1.0, 0.0).astype(np.float32)
lawn_sh = np.clip(shp * .42 + aop * .5, 0, .55) * lawn
spill = (MPath(HEX).contains_points(np.c_[up.ravel(), vp.ravel()]).reshape(H, W) == False) & lawn
dist_out = np.zeros((H, W))
spillm = spill & (np.abs(vp - (25 + (54 - 25) * (up + 97) / 97)) < 5) & (up > -80) & (up < -20)
spa = np.clip((fbm(up * .25, vp * .7, 1, 22) - .5) * 3.2, 0, 1) * spillm * np.clip(1 - np.abs(vp - (25 + (54 - 25) * (up + 97) / 97) - 2.5) / 2.5, 0, 1)
col = np.where(lawn[..., None], hexc('#2E3A14')[None, None] * np.ones_like(col), col)
alpha = np.where(lawn, lawn_sh, alpha)
col = np.where((spa > .05)[..., None], (dry * .95)[None, None] * (.95 + .1 * gr[..., None]) * (amb * .46 + sun * .78 * .8)[None, None], col)
alpha = np.where(spa > .05, np.maximum(alpha, np.clip(spa * 1.4, 0, 1)), alpha)
print('colour', round(time.time() - T0, 1), 's')

# ---------------------------------------------------------------- 2D painted overlays (thin things)
canvas = np.concatenate([np.clip(col, 0, 1) * alpha[..., None], alpha[..., None]], -1).astype(np.float32)   # premultiplied
def scr(u, v, h): return ((u + AX) * P, (v - h + AY) * P)
def stroke_layer(draw_fn, blur=.6):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); draw_fn(d)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255
    return a
def comp(layer):
    global canvas
    a = layer[..., 3:4]; c = layer[..., :3]
    canvas = canvas * (1 - a) + np.concatenate([c * a, a], -1)
def rgba(c, a=1.0): v = hexc(c); return (int(v[0] * 255), int(v[1] * 255), int(v[2] * 255), int(a * 255))
def line(d, pts, w, c): d.line([scr(*p) for p in pts], fill=c, width=max(1, int(round(w * P))), joint='curve')

# ground shadows of the thin things (to the right and away)
def shadow_pts(p): u, v, h = p; return (u - 1.0 * h * (-du) / dh, v - h * (dv / dh) * 1.0, 0)
sh_layer = []
def thin_shadows(d):
    # spade handle, flag stick
    pass

# the red spade driven into the right heap
hx, hy = 44, 33
def spade(d):
    base = (hx + 1.0, hy + .5, FLOOR + 6.2); top = (hx - 6.5, hy - 1.0, FLOOR + 21.0)
    sh = [(base[0] + 1.6, base[1] - .8, FLOOR + 6.6), (top[0] + 13, top[1] - 4.0, FLOOR + 3.0)]
    line(d, sh, 1.4, (40, 30, 18, 70))
    line(d, [base, top], 1.25, rgba('#B87A3E'))
    line(d, [(base[0] - .3, base[1], base[2]), (top[0] - .3, top[1], top[2])], .45, rgba('#E2B47A', .9))
    tu, tv, th_ = top
    d.rounded_rectangle([scr(tu - 2.0, tv, th_ + 2.0)[0], scr(tu, tv, th_ + 2.0)[1], scr(tu + 2.0, tv, th_)[0], scr(tu, tv, th_ - .5)[1]], radius=int(.6 * P), fill=rgba('#C9452F'))
    bu, bv, bh = base   # the blade's top edge showing out of the sand
    d.polygon([scr(bu - 2.6, bv, bh - .2), scr(bu + 2.4, bv, bh + .3), scr(bu + 2.2, bv, bh - 1.6), scr(bu - 2.3, bv, bh - 2.0)], fill=rgba('#C9452F'))
    d.line([scr(bu - 2.6, bv, bh - .2), scr(bu + 2.4, bv, bh + .3)], fill=rgba('#E8705A'), width=max(1, int(.4 * P)))
comp(stroke_layer(spade))

# the bucket's wire bail, tipped back
def bail(d):
    pts = []
    for i in range(17):
        a = i / 16 * math.pi
        pts.append((16 - 5.6 * math.cos(a), 40.5 - 1.6 * math.sin(a), FLOOR - 1.2 + 9.0 + 4.2 * math.sin(a)))
    line(d, pts, .38, rgba('#5C5A56'))
    line(d, [(p[0] - .15, p[1], p[2] + .15) for p in pts[2:9]], .16, rgba('#C8C6BE', .8))
comp(stroke_layer(bail, .4))
# the bucket's rim highlight and the inner lip
def rim(d):
    u0, v0, y0 = 16, 40.5, FLOOR - 1.2 + 9.0
    box_ = [scr(u0 - 5.4, v0 - 1.62, y0)[0], scr(u0, v0 - 1.62, y0)[1], scr(u0 + 5.4, v0 + 1.62, y0)[0], scr(u0, v0 + 1.62, y0)[1]]
    d.arc(box_, 0, 360, fill=rgba('#7FB4DA'), width=max(1, int(.5 * P)))
comp(stroke_layer(rim, .5))

# the watering can: spout, rose, handle, filler
def can(d):
    u0, v0, b = 82, 3.0, FLOOR - .6
    line(d, [(u0 - 3.0, v0 + .8, b + 2.5), (u0 - 10.5, v0 + 1.5, b + 10.5)], 1.0, rgba('#3D8C58'))
    line(d, [(u0 - 3.0, v0 + .6, b + 2.8), (u0 - 10.3, v0 + 1.3, b + 10.8)], .35, rgba('#7CC394', .9))
    c = scr(u0 - 11.0, v0 + 1.5, b + 11.2); r = 1.5 * P
    d.ellipse([c[0] - r, c[1] - r * .8, c[0] + r, c[1] + r * .8], fill=rgba('#A9A79F'), outline=rgba('#6E6C66'), width=max(1, int(.2 * P)))
    pts = [(u0 + 3.4, v0, b + 6.5), (u0 + 6.2, v0, b + 9.2), (u0 + 5.0, v0, b + 12.0), (u0 + 1.6, v0, b + 12.2), (u0 + .2, v0, b + 8.2)]
    line(d, pts, .75, rgba('#2F7347'))
    c = scr(u0 - 1.4, v0 - .4, b + 8.3); r = 1.3 * P
    d.ellipse([c[0] - r, c[1] - r * .45, c[0] + r, c[1] + r * .45], fill=rgba('#1F4A2E'), outline=rgba('#2F7347'), width=max(1, int(.25 * P)))
comp(stroke_layer(can, .5))

# the flag on the dribbled spire: a lolly stick and a red paper flag
def flag(d):
    u0, v0 = 1.3 + .46 * 18.0, -.30 * 18.0
    yb = FLOOR + 63.0
    line(d, [(u0 + 1.4, v0 + .6, yb + 2), (u0 + 13.0, v0 - 3.0, yb - 8)], .9, (40, 28, 16, 60))          # its shadow on the spire / keep
    line(d, [(u0, v0, yb), (u0 + .6, v0, yb + 17.5)], .7, rgba('#C9A26A'))
    fl = [(u0 + .6, v0, yb + 17.4), (u0 + 7.5, v0, yb + 16.6), (u0 + 12.0, v0, yb + 14.6), (u0 + 7.0, v0, yb + 13.0), (u0 + .6, v0, yb + 12.3)]
    d.polygon([scr(*p) for p in fl], fill=rgba('#C8432E'))
    d.polygon([scr(*p) for p in [fl[0], fl[1], (u0 + 6.8, v0, yb + 15.0), (u0 + .6, v0, yb + 15.2)]], fill=rgba('#DE6A4E'))
    d.line([scr(*fl[1]), scr(u0 + 6.0, v0, yb + 13.3)], fill=rgba('#9E2F20'), width=max(1, int(.25 * P)))
comp(stroke_layer(flag, .45))

# dry gum leaves and a twig on the sand
def leaves(d):
    rl = np.random.default_rng(8)
    spots = [(-60, -14), (58, 30), (-8, 47), (70, -22), (-48, 38), (30, 45), (-75, -20), (88, 15)]
    for (u0, v0) in spots:
        a = rl.uniform(0, math.pi); L = rl.uniform(3.2, 4.6); c = rl.choice(['#9A7A3E', '#7E6A3A', '#A9884F', '#6E5A34'])
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(13):
            t = i / 12 * 2 * math.pi; x = math.cos(t) * L; y = math.sin(t) * L * .22 * (1 + .4 * math.cos(t))
            pts.append(scr(u0 + x * ca - y * sa * 1.0, v0 + (x * sa + y * ca) * .32, FLOOR + .35))
        d.polygon(pts, fill=rgba(c))
        d.line([scr(u0 - L * ca, v0 - L * sa * .32, FLOOR + .4), scr(u0 + L * ca, v0 + L * sa * .32, FLOOR + .4)], fill=rgba('#5A4528', .7), width=1)
    line(d, [(36, 46, FLOOR + .3), (44, 44.5, FLOOR + .4), (49, 45.5, FLOOR + .3)], .45, rgba('#6E5034'))
comp(stroke_layer(leaves, .45))

# grass round the outside foot of the front boards
def grass(d):
    rg = np.random.default_rng(9)
    for (a, b) in ((HEX[2], HEX[3]), (HEX[3], HEX[4]), (HEX[4], HEX[5]), (HEX[1], HEX[2])):
        for i in range(70):
            t = rg.random(); u0 = a[0] + (b[0] - a[0]) * t; v0 = a[1] + (b[1] - a[1]) * t + rg.uniform(.2, 1.6)
            if rg.random() < .3: continue
            hgt = rg.uniform(1.5, 4.2); lean = rg.uniform(-1.6, 1.6)
            c = rg.choice(['#4E7A26', '#5E8A2E', '#6E9636', '#3E6A20', '#7FA046'])
            d.line([scr(u0, v0, 0), scr(u0 + lean * .5, v0, hgt * .6), scr(u0 + lean, v0, hgt)], fill=rgba(c), width=max(1, int(.32 * P)))
comp(stroke_layer(grass, .35))

# ---------------------------------------------------------------- out: un-premultiply and bring down to PPU
a = canvas[..., 3:4]; rgbo = np.where(a > 1e-4, canvas[..., :3] / np.maximum(a, 1e-4), 0)
img = Image.fromarray(np.uint8(np.clip(np.concatenate([rgbo, a], -1), 0, 1) * 255), 'RGBA')
pre = np.asarray(img, np.float32) / 255; pm = np.concatenate([pre[..., :3] * pre[..., 3:], pre[..., 3:]], -1)
small = [np.asarray(Image.fromarray(np.uint8(pm[..., c] * 255)).resize((W // SS, H // SS), Image.LANCZOS), np.float32) / 255 for c in range(4)]
pm2 = np.stack(small, -1); a2 = pm2[..., 3:4]
out = np.concatenate([np.where(a2 > 1e-3, pm2[..., :3] / np.maximum(a2, 1e-3), 0), a2], -1)
Image.fromarray(np.uint8(np.clip(out, 0, 1) * 255), 'RGBA').save(OUTP)
print('done', OUTP, (W // SS, H // SS), round(time.time() - T0, 1), 's')
