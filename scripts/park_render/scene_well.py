"""Publications: the wishing well. A round wall of fieldstones with a cap course and moss, dark water with coins, two
timber posts with a log winch, rope and crank, an iron-banded bucket, and a little shingled gable roof."""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz
import mats as M

PPU = int(sys.argv[1]) if len(sys.argv) > 1 else 8
OUT = sys.argv[2] if len(sys.argv) > 2 else 'well'
MODE = sys.argv[3] if len(sys.argv) > 3 else 'main'
MAIN = MODE == 'main'
S = Scene(-92, 92, -142, 36, ppu=PPU)
if MAIN: S.ground(-160, 160, -70, 140)
CX, CZ, R = 0, 22, 30


def fieldstone(c='#A49A88', seed=3, moss=.35):
    c = col(c)
    def m(u, v):
        rh = 5.2
        row = np.floor(v / rh)
        uu = u + _hash(row, row, seed) * 30
        w = 7 + 5 * _hash(np.floor(uu / 9), row, seed + 1)
        ci = np.floor(uu / 9)
        cu = uu - ci * 9
        vy = v - row * rh
        # rounded stones: distance to an ellipse in each cell
        ex = (cu - 4.5) / 4.3
        ey = (vy - rh / 2) / (rh * .46)
        d = 1 - np.hypot(ex, ey * (1 + .2 * vnoise(u * .7, v * .7, seed)))
        stone = d > .08
        bc = _hash(ci, row, seed + 2)
        tex = fbm(u * 1.4, v * 1.4, seed + 3, 3)
        a = c[None, :] * (1 + .22 * (bc[:, None] - .5)) * (.9 + .2 * tex[:, None])
        a = np.where((bc > .8)[:, None], a * np.array([1.05, .95, .85]), a)
        mortar = col('#6E6658')[None, :] * (.8 + .3 * tex[:, None])
        a = np.where(stone[:, None], a, mortar)
        mm = fbm(u * .2, v * .3, seed + 7, 4) + .25 * np.exp(-v / 6)
        mk = np.clip((mm - (1 - moss)) * 4, 0, 1) * np.clip(1 - d * 2.5, 0, 1)
        a = a * (1 - mk[:, None]) + mk[:, None] * col('#5E7432')[None, :] * (.8 + .3 * tex[:, None])
        h = np.where(stone, .9 * np.sqrt(np.clip(d, 0, 1)) + .15 * tex, -.2)
        return {'alb': a, 'h': h, 'spec': .06}
    return m


rope = lambda u, v: {'alb': col('#C9B080')[None, :] * (.75 + .35 * (.5 + .5 * np.sin(v * 3 + u * 2.2)))[:, None], 'h': .3 * np.sin(v * 3 + u * 2.2), 'spec': .05}
if MAIN:
    # the round wall, the cap course, the inner wall and the water
    S.cylinder(CX, CZ, R, 0, 28, fieldstone())
    S.cylinder(CX, CZ, R - 4, 22, 31, fieldstone('#7A7264', seed=8, moss=.5), inside=True)
    cap = lambda u, v: M.ashlar('#B8AE9C', bh=4, bw=(8, 12), seed=12, grime=0)(u, v + 1)
    S.cylinder(CX, CZ, R + 1.2, 28, 32, cap)
    S.disk(CX, 32, CZ, R + 1.2, lambda u, v: M.ashlar('#C4BAA8', bh=60, bw=(6, 9), seed=13, grime=0, mk=.7)(v, u), r0=R - 4.2)
    water = col('#1E3A40')
    def water_m(u, v):
        n = fbm(u * .4, v * .02, 4, 3)
        a = water[None, :] * (.8 + .4 * n[:, None])
        ring = np.abs(np.sin(u * 1.2)) * .06
        coin = (_hash(np.floor(u * 1.1), np.floor(v * .18), 9) > .965) & (u > 3)
        a[coin] = col('#D8B45A')
        return {'alb': a + ring[:, None], 'h': np.where(coin, .3, 0), 'spec': np.where(coin, .95, .85)}
    S.disk(CX, 24, CZ, R - 4, water_m)

    # the posts
    post = M.planks('#7A5636', pw=40, along='v', nails=False, seed=5)
    for px in (-R - 2, R - 4):
        S.box(px, 0, CZ - 3, 6, 106, 6, {'front': post, 'right': M.planks('#6E4C30', pw=40, along='v', nails=False, seed=6), 'top': M.plain('#8C6A44')})
        S.box(px - 2, 0, CZ - 5, 10, 6, 10, M.plain('#5E4A36'))
    # the winch log with rope wound on it, and the crank
    log = lambda u, v: {'alb': col('#8C6A44')[None, :] * (.85 + .2 * np.sin(v * 1.4 + 2 * fbm(u * .2, v * .1, 7, 2))[:, None]), 'h': .1 * np.sin(v * 1.4), 'spec': .05}
    S.tube((-R, 62, CZ), (R - 2, 62, CZ), 3.6, log)
    S.tube((-10, 62, CZ), (8, 62, CZ), 4.8, rope)
    S.tube((R + 2, 62, CZ), (R + 6, 62, CZ), 1.2, M.plain('#4A4A4C', spec=.6))
    S.tube((R + 6, 62, CZ), (R + 6, 52, CZ - 4), 1.0, M.plain('#4A4A4C', spec=.6))
    S.tube((R + 6, 52, CZ - 4), (R + 11, 52, CZ - 4), 1.3, M.plain('#6E4C30'))
if MODE == 'bucket':
    # the rope down to the bucket
    S.tube((-1, 58, CZ - 4.8), (-1, 54, CZ - 4.8), .7, rope)
    def bucket(s):
        if isinstance(s, str): return 14 if s == 'len' else 7
        r = 5.6 + (7 - 5.6) * s / 14
        return r, s, np.full_like(s, 1.4 / 14), np.ones_like(s)
    def stave(u, v):
        k = np.floor(u / 2.6)
        a = col('#9C7448')[None, :] * (.85 + .25 * _hash(k, k, 4)[:, None]) * (.9 + .15 * np.sin(v * 2 + k)[:, None])
        band = (np.abs(v - 2.5) < .9) | (np.abs(v - 11) < .9)
        a[band] = col('#3E3A36')
        h = np.where(band, .4, 0) - .2 * ((u % 2.6) < .25)
        return {'alb': a, 'h': h, 'spec': np.where(band, .5, .05)}
    S.revolve_axis((-1, 40, CZ - 4.8), (0, 1, 0), bucket, stave)
    S.disk(-1, 40.2, CZ - 4.8, 5.6, M.plain('#6E4C30'), up=False, visible=False)
    S.tube((-7.2, 54, CZ - 4.8), (5.2, 54, CZ - 4.8), .5, M.plain('#3E3A36', spec=.5))
if MAIN:

    # the roof: a shingled gable running along x
    ry0, rh_, ov = 84, 24, 10
    half = 26
    for sgn in (-1, 1):
        O = (-R - 6 - ov / 2, ry0, CZ)
        # each slope: from the ridge (z = CZ) down to the eave (z = CZ -/+ half)
        U = (2 * R + 6 + ov, 0, 0)
        V = (0, -rh_, sgn * -half)
        O = (-R - 6 - ov / 2, ry0 + rh_, CZ)
        sm = M.shingles('#7A4E3A', rh=3.2, tw=4.4, seed=20 + sgn, moss=.25)
        Lv = np.hypot(rh_, half)
        S.quad(O, U, V, lambda u, v, sm=sm, Lv=Lv: sm(u, Lv - v), flip=sgn < 0)
    # ridge board and bargeboards
    S.box(-R - 6 - ov / 2, ry0 + rh_ - 1, CZ - 1.5, 2 * R + 6 + ov, 3, 3, M.plain('#6E4C30'))
    # a small heart plaque on the left post
    S.box(-R - 3, 40, CZ - 4.2, 8, 8, 1, {'front': lambda u, v: {'alb': np.where((np.hypot(u - 2.8, v - 5) < 1.8) | (np.hypot(u - 5.2, v - 5) < 1.8) | ((v < 5) & (np.abs(u - 4) < (v - 1.2) * .9)), 1, 0)[:, None] * col('#D9568E')[None, :] + np.where((np.hypot(u - 2.8, v - 5) < 1.8) | (np.hypot(u - 5.2, v - 5) < 1.8) | ((v < 5) & (np.abs(u - 4) < (v - 1.2) * .9)), 0, 1)[:, None] * col('#C9A06A')[None, :], 'h': np.zeros(len(u)), 'spec': .3}, '*': M.plain('#9C7448')})

img = S.render(out_ppu=PPU // 2, only=None if MAIN else set(range(1, S.pid + 1)))
img.save(OUT + '.png')
json.dump({'anchor': S.anchor(PPU // 2), 'ppu': PPU // 2, 'size': img.size}, open(OUT + '.json', 'w'))
print(img.size, S.anchor(PPU // 2))
