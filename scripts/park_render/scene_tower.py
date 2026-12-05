"""Observation Tower: the icon of map 1a brought to life as a timber ranger lookout on a flat granite rock.
Four battered hardwood legs with girts at every storey and X braces on the sides; the switchback stair zigzags up inside
behind the open front (the icon's zigzag); a deck on knee braces with a board-and-batten parapet in ranger green (the icon's
solid band); a cabin glazed all round on corner posts; a wide eave and a green corrugated pyramid roof with a finial.
The rock: a low, flat outcrop of lichened granite with loose boulders and spinifex at its foot; stone steps climb it from
the path (front right). python scene_tower.py PPU OUT"""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz
import mats as M
import props as Pp

import os
PPU = int(sys.argv[1]) if len(sys.argv) > 1 else 8
OUT = sys.argv[2] if len(sys.argv) > 2 else 'tower'
ROCK = os.environ.get('ROCK', 'hex')                     # the rock's kind: hex, tor, sand, dome, iron, marbles
TOPC = os.environ.get('TOPC', '#3E5F45')                 # the parapet's paint
ROOFC = os.environ.get('ROOFC', '#4E7656')               # the roof's
FULL = os.environ.get('MODE', 'full') == 'full'          # 'top': only the parapet, cabin and roof (a layer for the mock)
S = Scene(-130, 160, -355, 100, ppu=PPU, zrange=(-420, 160))
if FULL and os.environ.get('ROCK', 'hex') != 'none': S.ground(-150, 260, -300, 200)

RH = 20.0                                        # the rock's top
GREEN, GREEN_L = TOPC, ROOFC
H = 198.0                                        # the deck, above the rock
LV = [0, 40, 80, 120, 160, H]
B0, B1 = 30.0, 23.0                              # half width of the frame at its foot and under the deck
hw = lambda y: B0 + (B1 - B0) * min(y, H) / H


# ---------------------------------------------------------------- materials
def wood(c='#8A6646', seed=1, silver=.3, cracks=.7):
    hw_ = Pp.hardwood(c, seed=seed, silver=silver, cracks=cracks)
    return lambda u, v: hw_(v, u)                 # grain along v: the beams' long axis


def granite3(P, seed=5):
    """the grey rock of the Ark Nova maps: soft lilac-grey, broad gentle tonal drifts, a fine even grain, nothing that
    catches the eye (no cracks, lichen or patches); darker and a touch greener at the damp foot"""
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    a_, b_ = x + .4 * y, z * .45 + .6 * y
    base = col('#8A8592')
    n = fbm(a_ * .012, b_ * .012, seed, 3)
    g = vnoise(a_ * 1.6, b_ * 1.6, seed + 1)
    a = base[None, :] * (.9 + .14 * n[:, None]) * (.985 + .03 * g[:, None])
    foot = np.exp(-np.maximum(y, 0) / 3.0)
    a = a * (1 - .18 * foot[:, None]) + col('#6E7A5A')[None, :] * .06 * foot[:, None]
    return {'alb': np.clip(a, 0, 1), 'h': .12 * n + .02 * g, 'spec': .04}


def dressed(seed=9):
    """dressed granite slabs for the steps"""
    base = col('#948F99')
    def m(u, v):
        n = fbm(u * .08, v * .08, seed, 3); f = fbm(u * 1.1, v * 1.1, seed + 1, 2)
        sp = _hash(np.floor(u * 2.5), np.floor(v * 2.5), seed + 2)
        a = base[None, :] * (.88 + .18 * n[:, None]) * (.96 + .06 * f[:, None])
        a = np.where((sp > .92)[:, None], a * .6, a)
        return {'alb': a, 'h': .12 * f + .1 * n, 'spec': .05}
    return m


def corrugated(c, seed=3):
    cc = col(c)
    def m(u, v):
        r = np.sin(u * 2.4)
        n = fbm(u * .05, v * .05, seed, 3)
        rust = np.clip((fbm(u * .08, v * .3, seed + 1, 3) - .66) * 4, 0, 1)
        a = cc[None, :] * (.9 + .12 * r[:, None]) * (.94 + .1 * n[:, None])
        a = a * (1 - .35 * rust[:, None]) + col('#7E4E2E')[None, :] * .35 * rust[:, None]
        return {'alb': a, 'h': .35 * r, 'spec': .3}
    return m


def batten(c, seed=4):
    """board and batten, painted: vertical boards with a batten over every joint, the paint a little worn"""
    cc = col(c)
    def m(u, v):
        k = u % 4.2
        bat = k < 1.1
        n = fbm(u * .2, v * .06, seed, 3)
        worn = np.clip((fbm(u * .3, v * .3, seed + 2, 3) - .68) * 4, 0, 1)
        a = cc[None, :] * (.92 + .12 * n[:, None]) * np.where(bat, 1.08, .96)[:, None]
        a = a * (1 - worn[:, None]) + col('#8E7458')[None, :] * worn[:, None]
        h = np.where(bat, .45, 0) + .04 * n
        return {'alb': a, 'h': h, 'spec': .12}
    return m


TIMBER = wood('#8A6646', 1)
TIMBER2 = wood('#7E5C3E', 7, silver=.4)
END = Pp.endgrain('#A98058', 3)
STEEL = M.plain('#3A3A3A', spec=.6)


def beam(p0, p1, hx, hz, mat=TIMBER, ref=None):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    ey = p1 - p0; L = np.linalg.norm(ey); ey /= L
    r = np.array(ref if ref is not None else ((1.0, 0, 0) if abs(ey[1]) > .8 else (0, 1.0, 0)))
    ex = nz(r - (r @ ey) * ey); ez = np.cross(ex, ey)
    S.obox((p0 + p1) / 2, (ex, ey, ez), (hx, L / 2, hz), {'*': mat, 'top': END, 'bottom': END})


# ---------------------------------------------------------------- the rock (one of several kinds, ROCK)
# a natural outcrop: a broad rounded slab (flat on top where the tower stands, bulging sides) laid out in sheared ground
# coordinates (u = x + .46 z, w = z) so it reads as an oval round the tower on the map; per kind boulders round it;
# rough stone steps climb it at the front right, stepping stones lead to them from the end of the path
UR, WR = 92.0, 165.0
N_ST = 4


def rock_colour(kind):
    return {'hex': '#878196', 'tor': '#8E8A96', 'sand': '#9C6A52', 'dome': '#8F8B86', 'iron': '#62504A', 'marbles': '#A06446'}[kind]


def rockmat(kind, P, seed=5):
    """natural stone, from world positions: broad soft drifts, a fine even grain; per kind its own character"""
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    a_, b_ = x + .4 * y, z * .45 + .6 * y
    base = col(rock_colour(kind))
    n = fbm(a_ * .015, b_ * .015, seed, 3)
    g = vnoise(a_ * 1.4, b_ * 1.4, seed + 1)
    a = base[None, :] * (.88 + .18 * n[:, None]) * (.975 + .05 * g[:, None])
    h = .15 * n + .03 * g
    if kind in ('hex', 'tor'):
        sp = _hash(np.floor(a_ * 2.4), np.floor(b_ * 2.4), seed + 2)
        a = np.where((sp > .92)[:, None], a * .92 + .08, a)
        mv = np.clip(.55 - n, 0, 1)
        a = a * (1 - .35 * mv[:, None]) + col('#77698E')[None, :] * .35 * mv[:, None]
    elif kind == 'sand':
        st = .5 + .5 * np.sin(y * 1.3 + 1.5 * fbm(a_ * .03, b_ * .03, seed + 3, 2))
        a = a * (1 - .1 * st[:, None])
        crust = np.clip((fbm(a_ * .05, b_ * .05, seed + 4, 3) - .5) * 3, 0, 1)
        a = a * (1 - .18 * crust[:, None])
        h = h + .1 * st
    elif kind == 'dome':
        rs = np.clip((fbm(a_ * .05, b_ * .02, seed + 5, 3) - .55) * 3, 0, 1)
        a = a * (1 - .28 * rs[:, None]) + col('#A87A50')[None, :] * .28 * rs[:, None]
        wk = np.clip((fbm(a_ * .2, y * .03 + b_ * .002, seed + 6, 2) - .62) * 4, 0, 1) * np.clip(1 - y / 30, 0, 1)
        a = a * (1 - .2 * wk[:, None])
    elif kind == 'iron':
        f1, f2, idv = Pp.worley(a_ * .25, b_ * .25, seed + 7)
        pit = np.clip(.3 - f1, 0, 1) * 2
        a = a * (1 - .3 * pit[:, None])
        rs = np.clip((fbm(a_ * .06, b_ * .06, seed + 8, 3) - .5) * 3, 0, 1)
        a = a * (1 - .3 * rs[:, None]) + col('#94502E')[None, :] * .3 * rs[:, None]
        h = h - .2 * pit
    elif kind == 'marbles':
        vn = np.clip((fbm(a_ * .03, b_ * .03, seed + 9, 3) - .45) * 2.5, 0, 1)
        a = a * (1 - .28 * vn[:, None]) + col('#5E3222')[None, :] * .15 * vn[:, None]
    foot = np.exp(-np.maximum(y, 0) / 3.0)
    a = a * (1 - .22 * foot[:, None])
    # no bump: these surfaces are parametric (u, v are not world units), so a height map would tilt the normals wildly
    return {'alb': np.clip(a, 0, 1), 'h': np.zeros(len(x)), 'spec': .05}


def kof(t, seed=0):
    return 1 + .08 * np.sin(3 * t + 1.1 + seed) + .06 * np.sin(5 * t + 2.3 + 2 * seed) + .03 * np.sin(9 * t + .4)


def slab(cu, cw, ur, wr, ht, kind, seed=0, p=.22, q=.55, y0=0.0):
    """a rounded slab: flat on top (height ht above y0), bulging rounded sides; outline an irregular oval in (u, w).
    Parametrised along its profile (a: 0 = centre of the top, .7 = the shoulder, 1 = the foot) so the sampling stays even;
    p sets how wide the shoulder is (0.1 tight, 0.45 a dome), q how much the top bulges"""
    sh = 1 - p
    def Pf(th, a):
        a = np.clip(a, 0, 1)
        k = kof(th, seed) * (1 + .05 * (fbm(np.cos(th) * 3 + seed, np.sin(th) * 3, 31 + seed, 2) - .5))
        top = a < .7
        psi = np.clip((a - .7) / .3, 0, 1) * np.pi / 2
        rad = np.where(top, sh * a / .7, sh + p * np.sin(psi))
        wgt = np.clip((rad - .42) / .2, 0, 1) ** 2 * (3 - 2 * np.clip((rad - .42) / .2, 0, 1))      # 0 under the tower, 1 beyond
        dome = 1 + q * .25 * (1 - (rad / sh) ** 2) * wgt                     # a little rise between the flat middle and the shoulder
        yy = y0 + np.where(top, ht * np.minimum(dome, 1 + q * .25), ht * np.cos(psi))
        yy = yy + .06 * ht * (fbm(np.cos(th) * 4, a * 3, 33 + seed, 2) - .5) * wgt
        u = cu + ur * k * rad * np.cos(th); w = cw + wr * k * rad * np.sin(th)
        return np.stack([u - .46 * w, yy, w], -1)
    S.param(Pf, (0, 2 * np.pi), (0, 1), lambda u, v: rockmat(kind, Pf(u, v), seed=5 + seed))
    return Pf


def boulder(C, R, sc, seed, kind):
    C = np.array(C, float)
    def Pf(u, v):
        rr = R * (1 + .14 * (fbm(np.cos(u) * 2 + seed, np.sin(v) * 2 + np.cos(v), seed, 2) - .5))
        return np.stack([C[0] + rr * np.sin(v) * np.cos(u) * sc[0], C[1] + rr * np.cos(v) * sc[1], C[2] + rr * np.sin(v) * np.sin(u) * sc[2]], -1)
    S.param(Pf, (0, 2 * np.pi), (0, np.pi * .62), lambda u, v: rockmat(kind, Pf(u, v), seed=seed))


def at(t_, rr, ur=UR, wr=WR):
    k = kof(t_); u = ur * rr * k * np.cos(t_); w = wr * rr * k * np.sin(t_)
    return u - .46 * w, w


if FULL and ROCK != 'none':
    # the body of the rock, per kind
    if ROCK == 'sand':                                     # a bedded sandstone ledge: steep sides, the strata in the stone
        slab(0, 0, UR, WR, RH, ROCK, seed=0, p=.12, q=.3)
    elif ROCK == 'dome':
        slab(0, 0, UR, WR, RH, ROCK, seed=0, p=.45, q=.8)
    elif ROCK == 'marbles':
        slab(0, 0, UR * .92, WR * .92, RH, ROCK, seed=0, p=.3, q=.55)
    else:
        slab(0, 0, UR, WR, RH, ROCK, seed=0, p=.22, q=.55)
    # boulders: on the back and sides (never on the steps, the front or under the tower)
    piles = {'hex': ((.95, .95, 24), (1.45, 1.0, 28), (1.95, .98, 22), (2.45, .96, 19), (2.9, .95, 15), (.45, .97, 16), (3.4, 1.02, 12), (5.8, 1.06, 9), (4.35, 1.05, 8)),
             'tor': ((1.3, .97, 15), (2.2, .98, 12), (.4, 1.0, 9), (3.3, 1.04, 7)),
             'marbles': ((.9, .98, 30), (1.55, 1.02, 34), (2.25, .98, 26), (2.85, .97, 20), (.3, 1.02, 18), (3.5, 1.05, 14)),
             'iron': ((1.2, 1.0, 10), (1.9, 1.02, 8), (2.6, 1.0, 9), (.6, 1.04, 6)),
             'sand': ((1.6, 1.02, 10), (2.4, 1.04, 7)), 'dome': ((1.8, 1.08, 7), (.8, 1.1, 5))}[ROCK]
    for t_, rr, R_ in piles:
        x0, z0 = at(t_, rr)
        sc = (1.15, .85 if ROCK != 'marbles' else 1.0, 1.9)
        boulder((x0, R_ * .25, z0), R_, sc, int(t_ * 10), ROCK)
    # loose stones and grass tufts at the foot, so the rock sits in the lawn
    rng = np.random.default_rng(3)
    for t_, R_ in ((2.35, 4.5), (2.7, 3), (4.0, 4), (4.9, 3), (5.3, 2.5), (3.7, 2.5)):
        x0, z0 = at(t_, 1.2)
        boulder((x0, 0, z0), R_, (1.2, .7, 1.9), int(t_ * 7), ROCK)
    tuft = Pp.leaves('#7E9A3E', seed=40, size=.35)
    for t_ in (.2, .9, 1.7, 2.5, 3.2, 3.9, 4.4, 5.1, 5.8):
        x0, z0 = at(t_, 1.12)
        for j in range(12):
            a = j / 12 * 2 * np.pi + rng.uniform(-.2, .2); L_ = rng.uniform(4, 8); up = rng.uniform(.5, .9)
            S.tube((x0, .3, z0), (x0 + np.cos(a) * L_ * (1 - up), L_ * up, z0 + np.sin(a) * L_ * (1 - up)), .35, tuft, caps=False)
    # rough stone steps up the front right: blocks of the same stone, climbing straight up the screen
    dirv = nz(np.array([-.46, 0, 1.0])); perp = np.array([dirv[2], 0, -dirv[0]])
    t_st = -np.pi / 2 + .55
    ex, ez = at(t_st, .98)                                   # where the steps meet the top
    top_pt = np.array([ex, 0, ez])
    run = 34.0
    p_end = top_pt - dirv * run
    for i in range(N_ST):                                    # each step a flat, irregular stone, set a little higher than the last
        top = RH * (i + 1) / N_ST
        c_ = p_end + dirv * ((i + .5) * run / N_ST)
        boulder((c_[0], top - 4.5, c_[2]), 12.5 - i * .8, (1.15, .36, 1.9), 30 + i, ROCK)
    # stepping stones over the lawn from the end of the path to the foot of the steps
    PATH_END = np.array([189.8, 0, -287.5])
    for k in range(1, 4):
        tt = k / 4.0 - .06
        c_ = PATH_END + (p_end - PATH_END) * tt
        r_ = 7.0 + .8 * np.sin(k * 2.1)
        boulder((c_[0], -.6, c_[2]), r_, (1.3, .3, 1.9), 50 + k, ROCK)
    print('steps foot (local screen)', round(p_end[0] + .46 * p_end[2], 1), round(-.30 * p_end[2], 1))

# ---------------------------------------------------------------- the tower: footings, legs, girts, braces
CORN = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
for sx, sz in CORN:
    S.box(sx * B0 - 5, RH - 1, sz * B0 - 5, 10, 4.5, 10, M.plain('#B3AEA6', rough=.08, spec=.05, grime=.3))
    beam((sx * B0, RH + 3.5, sz * B0), (sx * B1, RH + H, sz * B1), 2.7, 2.7)
for y in LV[1:]:
    w_ = hw(y)
    for (a, b) in ((CORN[0], CORN[1]), (CORN[1], CORN[2]), (CORN[2], CORN[3]), (CORN[3], CORN[0])):
        beam((a[0] * w_, RH + y, a[1] * w_), (b[0] * w_, RH + y, b[1] * w_), 1.3, 2.3, TIMBER2)
# X braces on the sides and the back (the front stays open on the stair, as in the icon)
for i in range(len(LV) - 1):
    y0, y1 = LV[i] + 3, LV[i + 1] - 3
    for (a, b) in ((CORN[1], CORN[2]), (CORN[3], CORN[0])):
        beam((a[0] * hw(y0), RH + y0, a[1] * hw(y0)), (b[0] * hw(y1), RH + y1, b[1] * hw(y1)), .9, 1.6, TIMBER2)
        beam((b[0] * hw(y0), RH + y0, b[1] * hw(y0)), (a[0] * hw(y1), RH + y1, a[1] * hw(y1)), .9, 1.6, TIMBER2)

# ---------------------------------------------------------------- the switchback stair (the icon's zigzag)
treadm = wood('#B08A5E', 11, silver=.2, cracks=.3)
STAIRW = wood('#A27A50', 13, silver=.2)
for i in range(len(LV) - 1):
    d = 1 if i % 2 == 0 else -1
    y0, y1 = LV[i], LV[i + 1]
    xa, xb = -d * (hw(y0) - 9), d * (hw(y1) - 9)
    zc = -hw((y0 + y1) / 2) + 12
    for zz in (zc - 6.5, zc + 6.5):
        beam((xa, RH + y0, zz), (xb, RH + y1, zz), 1.1, 2.6, STAIRW)
    n = 11
    for k in range(1, n):
        t = k / n; x = xa + (xb - xa) * t; y = RH + y0 + (y1 - y0) * t
        S.box(x - 1.8, y - .5, zc - 6.4, 3.6, 1.0, 12.8, {'*': treadm})
    beam((xa, RH + y0 + 12, zc - 7.5), (xb, RH + y1 + 12, zc - 7.5), .6, .6, TIMBER)       # handrail
    beam((xb, RH + y1, zc - 7.5), (xb, RH + y1 + 12, zc - 7.5), .7, .7, TIMBER)
    if i < len(LV) - 2:                                                                      # landing
        S.box(xb - (6 if d > 0 else -6) - 6, RH + y1 - 1.2, zc - 8, 12, 1.2, 16, wood('#9C7650', 12))
# a little ranger noticeboard by the foot of the stair (a map pinned to it, no words)
nb = np.array([-62.0, RH, -6.0])
beam(nb, nb + [0, 20, 0], .8, .8); beam(nb + [16, 0, 0], nb + [16, 20, 0], .8, .8)
def notice(u, v):
    a = np.ones((len(u), 3)) * col('#5E4630')
    inn = (u > 1) & (u < 15) & (v > 1) & (v < 11)
    paper = col('#E4DCC8')[None, :] * (.95 + .05 * vnoise(u * .5, v * .5, 3)[:, None])
    a[inn] = paper[inn]
    mp = inn & (u > 2.5) & (u < 9) & (v > 2.5) & (v < 9.5)
    a[mp] = col('#7FA0A8') * .9
    land = mp & (fbm(u * .4, v * .4, 7, 2) > .48)
    a[land] = col('#B9A46A')
    ln_ = inn & (u > 10) & (u < 14) & (np.abs((v - 3) % 2 - .5) < .2)
    a[ln_] = col('#6E6656')
    return {'alb': a, 'h': np.where(inn, .2, 0), 'spec': .05}
S.box(nb[0] - 1, RH + 9, nb[2] - 1, 18, 12, 2, {'front': notice, 'right': TIMBER, 'top': END})
S.box(nb[0] - 3, RH + 21, nb[2] - 3, 22, 1.4, 5, M.plain(ROOFC, spec=.2))

# ---------------------------------------------------------------- the deck, its knee braces, the parapet
DY = RH + H
DW = 34.0
deckm = M.planks('#9C7650', pw=3.0, along='u', nails=True, seed=14)
S.box(-DW, DY - 2.5, -DW, 2 * DW, 2.5, 2 * DW, {'front': TIMBER2, 'right': TIMBER2, 'top': deckm})
for sx, sz in CORN:
    beam((sx * B1, DY - 26, sz * B1), (sx * (DW - 3), DY - 2.5, sz * (DW - 3)), 1.2, 1.8, TIMBER2)
PW, PH = DW - .5, 22.0
TOP0 = S.pid
par = batten(GREEN, 4)
cap = wood('#9C7650', 15, silver=.3)
S.box(-PW, DY, -PW, 2 * PW, PH, 1.6, {'front': par, 'right': par, 'top': cap})                 # front
S.box(PW - 1.6, DY, -PW, 1.6, PH, 2 * PW, {'front': par, 'right': par, 'top': cap})            # right
S.box(-PW, DY, PW - 1.6, 2 * PW, PH, 1.6, {'front': par, 'right': par, 'top': cap})            # back
S.box(-PW, DY, -PW, 1.6, PH, 2 * PW, {'front': par, 'right': par, 'top': cap})                 # left
S.box(-PW - .8, DY + PH, -PW - .8, 2 * PW + 1.6, 1.4, 2 * PW + 1.6, {'*': cap})               # the rail capping it

# ---------------------------------------------------------------- the cabin: corner posts, glazing, mullions
CY0, CH = DY + PH + 1.4, 36.0
CW = PW - 2.0
glassm = M.glass(seed=21, tint_c='#4E6E7C')
def pane(u, v):
    m = glassm(u, v)
    m['alb'] = m['alb'] * .75
    return m
for (O, U) in (((-CW, CY0, -CW), (2 * CW, 0, 0)), ((CW, CY0, -CW), (0, 0, 2 * CW)), ((-CW, CY0, CW), (2 * CW, 0, 0)), ((-CW, CY0, -CW), (0, 0, 2 * CW))):
    S.quad(O, U, (0, CH, 0), pane, flip=True)
for sx, sz in CORN:
    beam((sx * CW, CY0, sz * CW), (sx * CW, CY0 + CH, sz * CW), 1.8, 1.8)
for k in (-1, 1):                                                                             # mullions
    x = k * CW / 3
    beam((x, CY0, -CW - .3), (x, CY0 + CH, -CW - .3), .8, .8)
    beam((CW + .3, CY0, x), (CW + .3, CY0 + CH, x), .8, .8)
for y in (CY0 + 1, CY0 + CH - 1):
    beam((-CW, y, -CW - .5), (CW, y, -CW - .5), 1.2, 1.0, TIMBER2)
    beam((CW + .5, y, -CW), (CW + .5, y, CW), 1.2, 1.0, TIMBER2)
beam((-CW, CY0 + CH * .62, -CW - .5), (CW, CY0 + CH * .62, -CW - .5), .6, .6)
beam((CW + .5, CY0 + CH * .62, -CW), (CW + .5, CY0 + CH * .62, CW), .6, .6)

# ---------------------------------------------------------------- eave and the corrugated pyramid roof
EY = CY0 + CH
EW = 39.0
fascia = batten(GREEN, 9)
S.box(-EW, EY, -EW, 2 * EW, 3.2, 2 * EW, {'front': wood('#7E5C3E', 16), 'right': wood('#7E5C3E', 16), 'top': M.plain('#6E5238')})
RY, RT = EY + 3.2, 18.0
roof = corrugated(GREEN_L, 5)
apex = np.array([0, RY + RT, 0])
for (a, b) in (((-EW, -EW), (EW, -EW)), ((EW, -EW), (EW, EW)), ((EW, EW), (-EW, EW)), ((-EW, EW), (-EW, -EW))):
    A = np.array([a[0], RY, a[1]]); Bv = np.array([b[0] - a[0], 0, b[1] - a[1]]); L_ = np.linalg.norm(Bv)
    Vv = apex - (A + Bv / 2)
    S.quad(A, Bv, Vv, roof, flip=True, keep=(lambda L_: (lambda u, v: np.abs(u - L_ / 2) <= (L_ / 2) * (1 - v / np.linalg.norm(Vv)) + .3))(L_))
for (a, b) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):                                           # hip cappings
    beam((a * EW, RY, b * EW), apex, .9, .9, M.plain(GREEN_L, spec=.3))
S.cylinder(0, 0, 2.2, RY + RT - 1, RY + RT + 4, M.plain('#6E5238', spec=.2))
Pp.sphere(S, (0, RY + RT + 5.5, 0), 2.4, M.plain('#C9A23A', spec=.8))
S.tube((0, RY + RT + 7, 0), (0, RY + RT + 22, 0), .45, STEEL)                                  # lightning rod
# the flagpole on the deck's front right corner (its pennant is drawn over the sprite and waves)
FP = (PW - 2, DY + PH + 1.4, -PW + 2)
S.tube(FP, (FP[0], FP[1] + 58, FP[2]), .7, M.plain('#D9DCDE', spec=.6))
Pp.sphere(S, (FP[0], FP[1] + 59, FP[2]), 1.3, M.plain('#C9A23A', spec=.8))

img = S.render(out_ppu=PPU // 2, only=None if FULL else range(TOP0 + 1, S.pid + 1))
img.save(OUT + '.png')
fx, fy = FP[0] + .46 * FP[2], -(FP[1] + 57) - .30 * FP[2]
json.dump({'anchor': S.anchor(PPU // 2), 'ppu': PPU // 2, 'size': img.size, 'flag': [round(fx, 2), round(fy, 2)]}, open(OUT + '.json', 'w'))
print(img.size, S.anchor(PPU // 2), 'flag at', fx, fy)
