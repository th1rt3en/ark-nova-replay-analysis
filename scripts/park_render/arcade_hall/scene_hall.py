"""The Arcade page: the hall's back wall with the prize counter and five attractions, rendered like the park's attractions
(r3d: parametric surfaces, procedural materials, z-buffer, shadow map, ambient occlusion, ink edges), with the flat artwork
(signs, screens, marquees, the playfield, the cards) from tex/*.png mapped onto the surfaces and glowing.

World units = pixels of the 1920 x 1080 page. x right, y up from the floor, z away from the viewer (the wall is z = 0,
things stand in front of it at z < 0). python3 scene_hall.py PPU OUT [x0 x1 y0 y1]  (screen bounds; default the page)"""
import sys, json, numpy as np
from scipy import ndimage
from PIL import Image
import r3d
from r3d import Scene, col, fbm, vnoise, _hash, nz
import props as Pp

PPU = float(sys.argv[1]) if len(sys.argv) > 1 else 1
OUT = sys.argv[2] if len(sys.argv) > 2 else 'out/hall'
BX = [float(a) for a in sys.argv[3:7]] if len(sys.argv) > 6 else [0, 1920, 0, 1080]
WALLROW = 860.0                                     # the screen row of the foot of the wall
S = Scene(BX[0], BX[1], BX[2] - WALLROW, BX[3] - WALLROW, ppu=PPU, zrange=(-1100, 40))
DEPTHK = .42 / PPU


# ================================================================ textures
class Tex:
    def __init__(self, path):
        im = np.asarray(Image.open(path).convert('RGBA'), np.float32) / 255
        self.rgb, self.a = im[..., :3], im[..., 3]
        self.H, self.W = self.a.shape

    def sample(self, fu, fv):
        """fu, fv in 0..1 (fv = 0 at the top of the picture)"""
        x = np.clip(fu, 0, 1) * (self.W - 1); y = np.clip(fv, 0, 1) * (self.H - 1)
        co = np.stack([y, x])
        rgb = np.stack([ndimage.map_coordinates(self.rgb[..., c], co, order=1, mode='nearest') for c in range(3)], -1)
        a = ndimage.map_coordinates(self.a, co, order=1, mode='nearest')
        return rgb, a


_TEX = {}
def tex(name):
    if name not in _TEX: _TEX[name] = Tex(name if '/' in name else f'tex/{name}.png')
    return _TEX[name]


def _o(a, h, spec=.05, e=None):
    d = {'alb': np.clip(a, 0, 1), 'h': h, 'spec': spec}
    if e is not None: d['emis'] = e
    return d


def with_decals(base, items):
    """base material plus pictures laid on it: items = (texture, u0, v0, u1, v1, glow, gloss); v up"""
    def m(u, v):
        o = base(u, v)
        a, h = o['alb'].copy(), np.asarray(o['h'], float).copy()
        sp = np.broadcast_to(o.get('spec', 0), (len(u),)).astype(float).copy()
        e = o.get('emis'); e = np.zeros_like(a) if e is None else e.copy()
        for it in items:
            t, u0, v0, u1, v1, glow = it[:6]
            gloss = it[6] if len(it) > 6 else .5
            inr = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
            if not inr.any(): continue
            rgb, al = tex(t).sample((u[inr] - u0) / (u1 - u0), 1 - (v[inr] - v0) / (v1 - v0))
            A = al[:, None]
            a[inr] = a[inr] * (1 - A) + rgb * A * (1 - .55 * min(glow, 1))
            e[inr] = e[inr] * (1 - A) + rgb * A * glow
            sp[inr] = sp[inr] * (1 - al) + gloss * al
            h[inr] = h[inr] * (1 - al)
        return _o(a, h, sp, e)
    return m


def picture(t, uw, vh, glow=1.0, gloss=.6):
    return with_decals(lambda u, v: _o(np.zeros((len(u), 3)) + .02, np.zeros(len(u)), .1), [(t, 0, 0, uw, vh, glow, gloss)])


# ================================================================ materials (sizes in px)
def paint(c, seed=1, spec=.45, flake=.05, wear=0.0):
    """glossy cabinet paint over metal: soft unevenness, metal flake, a few fine scratches"""
    c = col(c) if isinstance(c, str) else c
    def m(u, v):
        n = fbm(u * .012, v * .012, seed, 4)
        f = vnoise(u * 1.3, v * 1.3, seed + 3)
        a = c[None, :] * (1 + .1 * (n[:, None] - .5)) * (1 + flake * (f[:, None] - .5) * 2)
        sc = fbm(u * .05, v * .9, seed + 5, 2)
        scr = np.clip((sc - .78) * 6, 0, 1) * wear
        a = a * (1 - scr[:, None] * .25) + scr[:, None] * .08
        return _o(a, .4 * n + .05 * f, spec)
    return m


def laminate(c='#121218', seed=2, spec=.3):
    c = col(c)
    def m(u, v):
        n = fbm(u * .02, v * .02, seed, 3); f = vnoise(u * 2.2, v * 2.2, seed + 1)
        return _o(c[None, :] * (1 + .25 * (n[:, None] - .5)) * (1 + .1 * (f[:, None] - .5)), .2 * n, spec)
    return m


def chrome(seed=3, tint='#D9D4E6'):
    c = col(tint)
    def m(u, v):
        band = .55 + .45 * np.sin(v * .08 + 1.3 * fbm(u * .01, v * .01, seed, 2) * 6)
        brush = vnoise(u * .4, v * 6, seed + 2)
        a = c[None, :] * (.45 + .55 * band[:, None]) * (.92 + .1 * brush[:, None])
        return _o(a, .05 * brush, 1.0)
    return m


def glow_mat(c, k=1.4, base=.6):
    cc = col(c)
    def m(u, v):
        n = vnoise(u * .2, v * .2, 7)
        a = cc[None, :] * (.9 + .15 * n[:, None])
        return _o(a * base, np.zeros(len(u)), .3, a * k)
    return m


def wood(c='#6A3424', seed=4):
    c = col(c)
    def m(u, v):
        g = u * .012 + 1.6 * fbm(u * .004, v * .05, seed, 3)
        grain = .5 + .5 * np.sin(g * 40 + v * .08)
        fine = vnoise(u * .3, v * 2.5, seed + 2)
        a = c[None, :] * (.78 + .3 * grain[:, None]) * (.9 + .15 * fine[:, None])
        return _o(a, .15 * grain, .55)
    return m


def wall_mat():
    """dark plum plaster above, vertical slats in the middle band, panelled wainscot below; ceiling band at the top"""
    base, slat, wains, ceil = col('#2C0E48'), col('#36125A'), col('#22093A'), col('#0A0312')
    def m(u, v):
        n = fbm(u * .006, v * .006, 11, 5); f = vnoise(u * .6, v * .6, 12)
        a = base[None, :] * (.85 + .3 * n[:, None]) * (.94 + .12 * f[:, None])
        h = .3 * n
        band = (v > 230) & (v < 650)
        su = u % 34
        groove = band & (su < 3)
        a[band] = slat * (.82 + .3 * n[band, None]) * (.94 + .12 * f[band, None])
        a[groove] = slat * .45
        h = np.where(groove, -1.2, h + np.where(band, .6 * np.clip(np.minimum(su - 3, 34 - su) / 4, 0, 1), 0))
        low = v < 214
        pu, pv = u % 82, v
        pd = np.minimum.reduce([pu - 8, 74 - pu, pv - 30, 196 - pv])
        a[low] = wains * (.85 + .3 * n[low, None])
        frame = low & (pd > -3) & (pd < 3)
        a[frame] = wains * 1.5
        h = np.where(low, np.where(frame, .8, np.where(pd > 0, .3, 0)), h)
        top = v > 830
        a[top] = ceil * (.9 + .2 * n[top, None])
        return _o(a, h, .12)
    return m


CARPET = Tex('../out/carpet_flat.png')
def carpet_mat():
    def m(u, v):
        fu = (u * .9) % CARPET.W / CARPET.W; fv = (-v * .9) % CARPET.H / CARPET.H
        rgb, _ = CARPET.sample(fu, fv)
        f = vnoise(u * 1.5, v * 1.5, 21)
        a = rgb * (.85 + .3 * f[:, None])
        bright = np.clip(rgb.max(1) - .3, 0, 1)[:, None]
        return _o(a, .4 * f, .02, rgb * bright * 1.1)           # (the pattern glows a little under the black light)
    return m


def felt(c='#2A0B47', seed=6):
    c = col(c)
    def m(u, v):
        n = fbm(u * .05, v * .05, seed, 3); f = vnoise(u * 3, v * 3, seed + 1)
        return _o(c[None, :] * (.85 + .25 * n[:, None]) * (.9 + .2 * f[:, None]), .3 * f, .02)
    return m


PURPLE = paint('#3A0F63', 21, wear=.6)
PURPLE2 = paint('#4A1680', 22, wear=.6)
ORANGEB = paint('#3A1262', 23, wear=.6)
BLACK = laminate()
CHROME = chrome()
STEEL = paint('#8E89A0', 24, spec=.8, flake=.12)
RUBBER = laminate('#1A1A20', 25, spec=.1)


# ================================================================ helpers
def box(x0, x1, y0, y1, z0, z1, mats, **kw):
    if isinstance(mats, dict):
        fm = mats.get('front') or mats.get('top') or BLACK
        mats = {'front': fm, 'right': mats.get('right') or fm, 'top': mats.get('top') or fm}
    S.box(x0, y0, z0, x1 - x0, y1 - y0, z1 - z0, mats, **kw)


def sphere(c, r, mat, scale=(1, 1, 1)):
    Pp.sphere(S, c, r, mat, scale=scale)


def tube(p0, p1, r, mat, **kw):
    S.tube(p0, p1, r, mat, **kw)


def front_picture(x0, x1, y0, y1, z, t, glow=1.0, gloss=.6, cut=True):
    """a flat picture standing at depth z (facing the viewer); cut: only where the artwork is opaque"""
    w, h = x1 - x0, y1 - y0
    keep = (lambda u, v: tex(t).sample(u / w, 1 - v / h)[1] > .06) if cut else None
    S.quad((x0, y0, z), (w, 0, 0), (0, h, 0), picture(t, w, h, glow, gloss), flip=True, keep=keep)


def neon_tube(pts, c, r=3.2, k=2.4):
    m = glow_mat(c, k)
    for a, b in zip(pts[:-1], pts[1:]):
        tube(a, b, r, m, caps=True)


def bulbs(pts, r=5.5, cols=('#FFE7A0', '#FFD93D')):
    for i, p in enumerate(pts):
        sphere(p, r, glow_mat(cols[i % len(cols)], 1.8, .9))


def arch_top(x0, x1, ybase, rise, z0, z1, mat_front, mat_top):
    """an arched header: the front face (an arch-shaped flat) and the curved top running back to z1"""
    cx, half = (x0 + x1) / 2, (x1 - x0) / 2
    keep = lambda u, v: v <= rise * np.sqrt(np.clip(1 - ((u - half) / half) ** 2, 0, 1))
    S.quad((x0, ybase, z0), (x1 - x0, 0, 0), (0, rise, 0), mat_front, flip=True, keep=keep)
    def P(t, d):
        return np.stack([cx + half * np.cos(t), ybase + rise * np.sin(t), z0 + d], -1)
    S.param(lambda u, v: P(u, v), (0, np.pi), (0, z1 - z0), mat_top)


# ================================================================ the room
S.quad((-200, 0, 0), (2400, 0, 0), (0, 1000, 0), wall_mat(), flip=True, step=.9 / PPU)                       # the back wall
S.quad((-300, 0, -1100), (2600, 0, 0), (0, 0, 1100), carpet_mat(), flip=True, step=(1.0, 3.2))             # the floor
box(-200, 2200, 0, 30, -8, 0, {'front': paint('#14051F', 31, spec=.2), 'top': paint('#4A2A6A', 32, spec=.4), 'right': BLACK})     # baseboard
neon_tube([(-200, 646, -6), (2200, 646, -6)], '#FF2FB9', 4.2, 2.2)                                            # the crown neon
neon_tube([(-200, 632, -5), (2200, 632, -5)], '#B07CFF', 2.4, 1.6)
neon_tube([(-200, 208, -5), (2200, 208, -5)], '#2EF2FF', 3.0, 1.8)                                             # the wainscot neon
box(-200, 2200, 214, 220, -9, 0, {'front': BLACK, 'top': BLACK})
# the ARCADE sign on its rail, the cable down to the transformer
box(650, 1310, 806, 818, -14, 0, {'front': BLACK, 'top': BLACK, 'right': BLACK})
for x in (680, 880, 1080, 1280): tube((x, 812, -14), (x, 790, -14), 2, STEEL)
front_picture(480, 1480, 640, 840, -18, 'sign_arcade', 1.5, .3)
box(1400, 1444, 700, 730, -16, 0, {'front': laminate('#2A2438'), 'top': laminate('#2A2438'), 'right': laminate('#2A2438')})
# track lights along the top of the wall
box(-200, 2200, 836, 846, -60, 0, {'front': laminate('#2A2140'), 'top': laminate('#2A2140')})
SPOTS = [380, 735, 1105, 1450, 1760]
for x in SPOTS:
    S.cylinder(x, -46, 14, 800, 836, STEEL)
    S.disk(x, 800, -46, 12, glow_mat('#FFF4DC', 2.0, 1), up=False)

# ================================================================ the prize counter, left
# behind it: shelves on the wall with plush animals, a star sign
box(-40, 330, 280, 300, -60, 0, {'front': wood(), 'top': wood(), 'right': wood()})
for y in (402, 498, 594):
    box(-40, 320, y - 12, y, -56, 0, {'front': wood('#5A2A1A'), 'top': wood('#7A3E28'), 'right': wood('#4A2216')})
box(304, 324, 280, 690, -60, 0, {'front': wood('#5A2A1A'), 'right': wood('#4A2216'), 'top': wood()})
box(-40, 324, 690, 706, -64, 0, {'front': wood('#5A2A1A'), 'top': wood(), 'right': wood('#4A2216')})
front_picture(40, 270, 710, 750, -12, 'stars', 1.6, .3, cut=False)
box(40, 270, 710, 750, -10, 0, {'right': BLACK, 'top': BLACK})


def plush(kind, x, y, z, k=1.0):
    fur = lambda c, s: felt(c, s)
    if kind == 'emu':
        sphere((x, y + 28 * k, z), 28 * k, fur('#6B4A2E', 41), scale=(1.15, .8, .9))
        tube((x + 14 * k, y + 40 * k, z - 4 * k), (x + 22 * k, y + 78 * k, z - 6 * k), 6.5 * k, fur('#7D8A9A', 42))
        sphere((x + 23 * k, y + 82 * k, z - 6 * k), 9 * k, fur('#7D8A9A', 43))
        tube((x + 30 * k, y + 82 * k, z - 7 * k), (x + 38 * k, y + 80 * k, z - 7 * k), 2.6 * k, fur('#333333', 44))
    elif kind == 'panda':
        sphere((x, y + 24 * k, z), 24 * k, fur('#F2F0F4', 45))
        sphere((x, y + 58 * k, z - 2 * k), 20 * k, fur('#F2F0F4', 46))
        for s in (-1, 1):
            sphere((x + s * 15 * k, y + 74 * k, z), 7 * k, fur('#151515', 47))
            sphere((x + s * 7 * k, y + 60 * k, z - 18 * k), 5 * k, fur('#151515', 48), scale=(1, 1.3, .6))
            sphere((x + s * 20 * k, y + 26 * k, z - 6 * k), 9 * k, fur('#151515', 49), scale=(1, 1.4, 1))
    elif kind == 'koala':
        sphere((x, y + 24 * k, z), 22 * k, fur('#9A9AA8', 50), scale=(1, 1.1, 1))
        sphere((x, y + 58 * k, z - 2 * k), 20 * k, fur('#A8A8B6', 51))
        for s in (-1, 1): sphere((x + s * 19 * k, y + 68 * k, z), 11 * k, fur('#A8A8B6', 52), scale=(1, 1, .6))
        sphere((x, y + 54 * k, z - 19 * k), 6 * k, fur('#222222', 53), scale=(1, 1.3, .7))
    elif kind == 'roo':
        sphere((x, y + 28 * k, z), 20 * k, fur('#C0703A', 54), scale=(1, 1.4, 1))
        sphere((x + 4 * k, y + 64 * k, z - 2 * k), 13 * k, fur('#C97A42', 55), scale=(1, 1.15, 1))
        for s in (-1, 1): sphere((x + 4 * k + s * 5 * k, y + 82 * k, z), 4 * k, fur('#C97A42', 56), scale=(1, 2.8, .7))
        sphere((x + 2 * k, y + 22 * k, z - 16 * k), 9 * k, fur('#E8B48A', 57), scale=(1, 1.3, .5))
    elif kind == 'turtle':
        sphere((x, y + 12 * k, z), 32 * k, fur('#3F8F45', 58), scale=(1, .45, .8))
        sphere((x + 34 * k, y + 12 * k, z - 4 * k), 8 * k, fur('#7CC06A', 59))
    else:
        sphere((x, y + 26 * k, z), 26 * k, fur('#FF4FA8', 60))


row = [('emu', 34), ('panda', 112), ('koala', 190), ('roo', 266)]
for j, y in enumerate((402, 498, 594)):
    kinds = [row, [('turtle', 50), ('emu', 140), ('panda', 236)], [('koala', 34), ('roo', 104), ('blob', 174), ('emu', 256)]][j]
    for kind, x in kinds:
        plush(kind, x, y, -30, .62 + .05 * ((x // 30) % 3))
# the counter itself: wooden top, a glass case in the front, a panelled base
CZ0, CZ1, CTOP = -350, -240, 340
box(-60, 240, 0, 166, CZ0, CZ1, {'front': paint('#2E0C50', 33, wear=.8), 'right': paint('#1E0836', 34, wear=.6), 'top': BLACK})
box(-60, 240, 166, CTOP, CZ0 + 44, CZ1, {'front': felt('#12041F', 61), 'right': paint('#1E0836', 34, wear=.6), 'top': BLACK})
box(-60, -48, 166, CTOP, CZ0, CZ0 + 44, {'front': paint('#2E0C50', 33), 'right': paint('#2E0C50', 33)}); box(228, 240, 166, CTOP, CZ0, CZ0 + 44, {'front': paint('#2E0C50', 33), 'right': paint('#1E0836', 34)})
box(-70, 252, CTOP, CTOP + 22, CZ0 - 12, CZ1 + 6, {'front': wood('#4A2216'), 'right': wood('#3A1810'), 'top': wood('#6A3424')})
# the glass case: a recess with tokens, sweets and a plush, lit from inside
box(-48, 228, 166, 172, CZ0 - 2, CZ0 + 44, {'top': STEEL, 'front': STEEL})
for i in range(14):
    S.cylinder(-30 + i * 18, CZ0 + 20, 8, 172, 176, paint('#FFD93D', 62, spec=.9)); S.disk(-30 + i * 18, 176, CZ0 + 20, 8, paint('#FFD93D', 62, spec=.9))
for i, c in enumerate(('#FF2FB9', '#2EF2FF', '#9DFF5A', '#FF8A3D')):
    box(70 + i * 24, 88 + i * 24, 172, 214 + 6 * (i % 2), CZ0 + 24, CZ0 + 34, paint(c, 63 + i, spec=.6))
plush('koala', 14, 172, CZ0 + 26, .5); plush('emu', 196, 172, CZ0 + 26, .5)
box(-48, 228, 312, 316, CZ0, CZ0 + 44, glow_mat('#FFF1D8', .8, 1))
box(-60, 240, 0, 22, CZ0 - 2, CZ1, {'front': BLACK, 'top': BLACK, 'right': BLACK})
neon_tube([(-60, 160, CZ0 - 3), (240, 160, CZ0 - 3)], '#2EF2FF', 2.6, 2.0)
neon_tube([(241, CTOP - 6, CZ0 - 2), (241, CTOP - 6, CZ1)], '#2EF2FF', 2.6, 2.0)
for i in range(2):
    box(-44 + i * 148, 92 + i * 148, 34, 140, CZ0 - 4, CZ0, {'front': paint('#3A1262', 35 + i, wear=.6), 'right': paint('#2A0B47', 37)})
# on the counter: cash register, a dish of tokens, a bell, a panda
ty = CTOP + 22
S.obox((92, ty + 30, CZ0 + 50), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (52, 30, 34), {'front': laminate('#3A3A48'), 'top': laminate('#4A4A58'), 'right': laminate('#2A2A34')})
S.obox((92, ty + 82, CZ0 + 62), ((1, 0, 0), nz(np.array([0, .94, .34])), nz(np.array([0, -.34, .94]))), (46, 22, 6), {'front': picture('register', 92, 44, 1.4), 'top': BLACK, 'right': BLACK})
for i in range(12):
    box(56 + (i % 4) * 20, 72 + (i % 4) * 20, ty + 60, ty + 64, CZ0 + 22 + (i // 4) * 12, CZ0 + 32 + (i // 4) * 12, {'top': laminate('#DDDDE4'), 'front': laminate('#BBBBC4')})
S.cylinder(190, CZ0 + 40, 32, ty, ty + 6, chrome()); S.disk(190, ty + 6, CZ0 + 40, 32, laminate('#BBB6CC'))
for i in range(9):
    S.cylinder(176 + (i % 5) * 8, CZ0 + 34 + (i // 5) * 10, 7, ty + 6, ty + 9 + (i % 3), paint('#FFD93D', 64, spec=.9))
    S.disk(176 + (i % 5) * 8, ty + 9 + (i % 3), CZ0 + 34 + (i // 5) * 10, 7, paint('#FFD93D', 64, spec=.9))
sphere((232, ty, CZ0 + 70), 14, chrome(), scale=(1, .8, 1)); sphere((232, ty + 13, CZ0 + 70), 3.5, chrome())
plush('panda', -30, ty, CZ0 + 60, .5)

# ================================================================ 1: upright cabinet
def upright(x0, x1, H=610, D=230):
    w = x1 - x0
    box(x0, x1, 0, 330, -D, 0, {'front': with_decals(ORANGEB, []), 'right': with_decals(ORANGEB, []), 'top': ORANGEB})
    box(x0 + w / 2 - 44, x0 + w / 2 + 44, 120, 230, -D - 4, -D, {'front': chrome(31), 'right': chrome(31)})
    for i in range(2):
        cx = x0 + w / 2 - 20 + i * 40
        box(cx - 11, cx + 11, 172, 206, -D - 8, -D - 4, {'front': glow_mat('#FF3B4F', 1.3), 'right': BLACK})
    box(x0 + w / 2 - 30, x0 + w / 2 + 30, 136, 160, -D - 6, -D - 4, {'front': BLACK})
    box(x0 - 14, x1 + 14, 330, 370, -D - 42, -D + 40, {'front': BLACK, 'right': BLACK, 'top': with_decals(paint('#7A3A10', 25), [])})          # control panel
    tube((x0 + 58, 370, -D - 20), (x0 + 56, 400, -D - 20), 4, BLACK); sphere((x0 + 56, 404, -D - 20), 11, paint('#FF3B4F', 26, spec=.9))
    for i, c in enumerate(('#FF3B4F', '#FFD93D', '#2EF2FF')):
        S.cylinder(x0 + w * (.56 + i * .14), -D - 14, 10, 370, 375, glow_mat(c, 1.2)); S.disk(x0 + w * (.56 + i * .14), 375, -D - 14, 10, glow_mat(c, 1.4))
    box(x0, x1, 370, 560, -D + 20, 0, {'front': BLACK, 'right': with_decals(ORANGEB, []), 'top': ORANGEB})                                     # screen section
    front_picture(x0 + 26, x1 - 26, 384, 552, -D + 18, 'up_screen', 1.3, .9)
    box(x0, x1, 560, H, -D - 6, 0, {'front': BLACK, 'right': with_decals(ORANGEB, []), 'top': ORANGEB})                                        # marquee box
    front_picture(x0 + 8, x1 - 8, 566, H - 6, -D - 8, 'up_marquee', 1.4, .6)
    neon_tube([(x0 - 1, 0, -D - 1), (x0 - 1, H, -D - 1)], '#FF8A3D', 2.4, 1.8); neon_tube([(x1 + 1, 0, -D - 1), (x1 + 1, H, -D - 1)], '#FF8A3D', 2.4, 1.8)
upright(380, 584)

# ================================================================ 2: The Daily Grab (claw machine)
def claw(x0, x1, D=260):
    w = x1 - x0; cx = (x0 + x1) / 2
    BASE, GL, HEAD = 240, 566, 640
    box(x0 - 16, x1 + 16, 0, BASE, -D, 0, {'front': with_decals(PURPLE, [('sticker', x0 + 10 + w * .3 - x0 + 16, 64, x0 + 10 + w * .3 - x0 + 16 + 72, 90, .2, .7)]), 'right': PURPLE, 'top': PURPLE})
    front_picture(cx - 60, cx + 60, 120, 184, -D - 2, 'claw_display', 1.5, .9)
    box(x1 - 90, x1 - 28, 30, 74, -D - 4, -D, {'front': chrome(32), 'right': chrome(32)}); box(x1 - 66, x1 - 54, 40, 66, -D - 7, -D - 4, {'front': glow_mat('#FF3B4F', 1.3)})
    box(x0 + 4, x0 + 72, 30, 82, -D - 2, -D, {'front': laminate('#05010A'), 'right': BLACK})                                                       # prize flap
    box(x0 + 2, x0 + 74, 82, 86, -D - 4, -D, {'front': glow_mat('#FF2FB9', 1.2), 'top': glow_mat('#FF2FB9', 1.2)})
    box(x0 - 26, x1 + 26, BASE - 46, BASE, -D - 40, -D + 30, {'front': PURPLE2, 'right': PURPLE2, 'top': PURPLE2})                                 # control ledge
    tube((x0 + 50, BASE, -D - 18), (x0 + 46, BASE + 34, -D - 18), 5, BLACK); sphere((x0 + 46, BASE + 40, -D - 18), 13, paint('#FF3B4F', 27, spec=.9))
    sphere((x1 - 50, BASE, -D - 16), 24, glow_mat('#9DFF5A', 1.3), scale=(1, .42, .7))
    neon_tube([(x0 - 16, 14, -D - 2), (x1 + 16, 14, -D - 2)], '#2EF2FF', 2.6, 2.0)
    # the glass box: corner posts, a lit back panel, the floor of the pit, the heap of cards
    for (px, pz) in ((x0 - 4, -D + 6), (x1 + 4, -D + 6), (x0 - 4, -10), (x1 + 4, -10)):
        box(px - 8, px + 8, BASE, GL, pz - 8, pz + 8, {'front': PURPLE, 'right': PURPLE, 'top': PURPLE})
    neon_tube([(x0 - 13, BASE, -D - 3), (x0 - 13, GL, -D - 3)], '#FF2FB9', 2.6, 2.2); neon_tube([(x1 + 13, BASE, -D - 3), (x1 + 13, GL, -D - 3)], '#FF2FB9', 2.6, 2.2)
    def backpanel(u, v):
        t = np.clip(v / (GL - BASE), 0, 1)
        a = (col('#FF5FD7')[None, :] * (1 - t)[:, None] + col('#3A1070')[None, :] * t[:, None]) * (.85 + .2 * fbm(u * .02, v * .02, 71, 3)[:, None])
        return _o(a * .7, np.zeros(len(u)), .8, a * .55)
    S.quad((x0 + 4, BASE, -14), (w - 8, 0, 0), (0, GL - BASE, 0), backpanel, flip=True)
    S.quad((x0 + 4, BASE + .5, -D + 14), (w - 8, 0, 0), (0, 0, D - 28), felt('#1A0630', 72), flip=True)
    box(x0, x1, GL - 14, GL, -D + 10, -10, {'front': glow_mat('#FFF1D8', 1.6, 1)})                                                                 # the light strip
    # the heap: cards lying on each other, layer by layer, each tilted on the mound
    rng = np.random.default_rng(5)
    hz0, hz1 = -D + 30, -40
    for k in range(7):
        n = int(16 - k * 2)
        span = (w - 40) * (1 - k * .12)
        for i in range(n):
            u = (i + .5) / n
            px = cx + 10 - span / 2 + u * span + rng.uniform(-10, 10)
            pz = rng.uniform(hz0 + k * 10, hz1 - k * 10)
            py = BASE + 4 + k * 17 + np.sin(np.pi * u) * 8 * (k > 0)
            yaw = rng.uniform(-.7, .7); tilt = rng.uniform(.25, .9)
            cw_, ch_ = 46, 64
            ex = np.array([np.cos(yaw), 0, np.sin(yaw)])
            ey = nz(np.array([-np.sin(yaw) * np.sin(tilt) * .3, np.sin(tilt), np.cos(tilt)]))
            ci = int(rng.integers(0, 40))
            back = rng.uniform() < .2
            m = picture(f'../img/cards/c{ci}.webp', cw_, ch_, .16, .18) if not back else paint('#1D5A5A', 80 + i, spec=.5)
            O = np.array([px, py, pz]) - ex * cw_ / 2
            S.quad(O, ex * cw_, ey * ch_, m, flip=True)
    # gantry, carriage, cable, claw, and the card it holds
    tube((x0 + 4, GL - 26, -120), (x1 - 4, GL - 26, -120), 6, chrome(33)); tube((x0 + 4, GL - 26, -60), (x1 - 4, GL - 26, -60), 6, chrome(33))
    kx = x0 + w * .58
    box(kx - 26, kx + 26, GL - 40, GL - 16, -130, -50, {'front': chrome(34), 'right': chrome(34), 'top': chrome(34)})
    tube((kx, GL - 40, -110), (kx, 446, -110), 1.6, chrome(35), caps=False)
    S.cylinder(kx, -110, 17, 422, 446, chrome(36)); S.disk(kx, 446, -110, 17, chrome(36))
    for a in (0, 2.1, 4.2):
        p0 = (kx + 12 * np.cos(a), 422, -110 + 12 * np.sin(a)); p1 = (kx + 30 * np.cos(a), 394, -110 + 30 * np.sin(a)); p2 = (kx + 20 * np.cos(a), 356, -110 + 20 * np.sin(a))
        tube(p0, p1, 4, chrome(37)); tube(p1, p2, 4, chrome(37))
    S.quad((kx - 24, 348, -126), (48, 0, 0), (0, 64, 14), picture('../img/cards/c1.webp', 48, 66, .06, .55), flip=True)
    # header: arched marquee box with bulbs along the arch
    box(x0 - 12, x1 + 12, GL, HEAD - 20, -D - 6, 0, {'front': PURPLE, 'right': PURPLE, 'top': PURPLE})
    arch_top(x0 - 12, x1 + 12, HEAD - 20, 46, -D - 6, 0, PURPLE, PURPLE2)
    front_picture(x0 + 4, x1 - 4, GL + 8, GL + 62, -D - 8, 'claw_marquee', 1.6, .6, cut=False)
    half = (w + 24) / 2
    bulbs([(cx + half * np.cos(t), HEAD - 20 + 46 * np.sin(t) + 2, -D - 10) for t in np.linspace(.05, np.pi - .05, 19)], 5.5)
    return (x0, x1, BASE, GL, -D)
CLAW = claw(650, 912)

# ================================================================ 3: Emu Derby (Who will win?)
def derby(x0, x1, D=250):
    w = x1 - x0; cx = (x0 + x1) / 2
    box(x0 - 18, x1 + 18, 0, 330, -D, 0, {'front': PURPLE, 'right': PURPLE, 'top': PURPLE})
    # the ball ramp: a sloping playfield with three pockets
    def ramp(u, v):
        a = col('#170828')[None, :] * (.9 + .2 * fbm(u * .03, v * .03, 81, 3)[:, None]); e = np.zeros_like(a); h = np.zeros(len(u))
        for i, c in enumerate(('#E5423A', '#B07CFF', '#2F86E8')):
            px, pv = 50 + i * 100, 70
            d = np.hypot((u - px) / 44, (v - pv) / 22)
            hole = d < .8; ring = (d >= .8) & (d < 1.0)
            a[hole] = .02; h[hole] = -2
            a[ring] = col(c); e[ring] = col(c) * 2.2
        return _o(a, h, .6, e)
    O = np.array([x0 + 10, 300, -D - 24]); U = np.array([300.0, 0, 0]); V = nz(np.array([0, -1.0, -.9])) * 130
    S.quad(O + V, U, -V, with_decals(ramp, [('derby_labels', 0, 4, 300, 40, 1.6, .6)]), flip=True)
    box(x0 - 18, x0 + 10, 160, 300, -D - 120, -D, {'front': PURPLE2, 'right': PURPLE2, 'top': PURPLE2}); box(x1 - 10, x1 + 18, 160, 300, -D - 120, -D, {'front': PURPLE2, 'right': PURPLE2, 'top': PURPLE2})
    for i in range(4): sphere((x0 + 60 + i * 24, 150, -D - 30), 10.5, chrome(41 + i))
    tube((x0 + 40, 140, -D - 40), (x0 + 150, 140, -D - 40), 2, chrome(45))
    box(cx - 46, cx + 46, 60, 124, -D - 4, -D, {'front': chrome(46), 'right': chrome(46)}); box(cx - 7, cx + 7, 74, 108, -D - 7, -D - 4, {'front': glow_mat('#FF3B4F', 1.3)})
    front_picture(x1 - 104, x1 - 14, 70, 114, -D - 2, 'pick_one', 1.5, .8, cut=False)
    neon_tube([(x0 - 18, 14, -D - 2), (x1 + 18, 14, -D - 2)], '#FFD93D', 2.6, 2.0)
    # the upper cabinet: the track screen, the odds, the arched sign with bulbs
    box(x0, x1, 330, 622, -D + 14, 0, {'front': PURPLE, 'right': PURPLE, 'top': PURPLE})
    box(x0 + 18, x1 - 18, 386, 548, -D + 6, -D + 14, {'front': laminate('#B07CFF', 82, .6), 'right': laminate('#B07CFF', 82, .6)})
    front_picture(x0 + 26, x1 - 26, 392, 542, -D + 5, 'derby_screen', 1.25, .9, cut=False)
    front_picture(x0 + 24, x0 + 142, 336, 380, -D + 12, 'odds_red', 1.6, .8); front_picture(x1 - 142, x1 - 24, 336, 380, -D + 12, 'odds_blue', 1.6, .8)
    arch_top(x0, x1, 622, 40, -D + 14, 0, PURPLE, PURPLE2)
    front_picture(x0 + 14, x1 - 14, 552, 618, -D + 12, 'derby_head', 1.5, .5, cut=False)
    half = w / 2
    bulbs([(cx + half * np.cos(t), 622 + 40 * np.sin(t) + 2, -D + 10) for t in np.linspace(.05, np.pi - .05, 25)], 6, ('#FF5FD7', '#FFD93D'))
derby(960, 1270)

# ================================================================ 4: Ark Nova slot machine
def slot(x0, x1, D=220):
    w = x1 - x0; cx = (x0 + x1) / 2
    box(x0, x1, 0, 500, -D, 0, {'front': PURPLE, 'right': PURPLE, 'top': PURPLE})
    # the reel window: a chrome bezel, three reels turning on one axle
    for (a0, a1, b0, b1) in ((x0 + 14, x1 - 14, 460, 470), (x0 + 14, x1 - 14, 300, 310), (x0 + 14, x0 + 24, 300, 470), (x1 - 24, x1 - 14, 300, 470)):
        box(a0, a1, b0, b1, -D - 30, -D, {'front': chrome(51), 'right': chrome(51), 'top': chrome(51)})
    box(x0 + 24, x1 - 24, 310, 460, -D - 2, -D, {'front': laminate('#0B0414')})
    rw = (w - 64) / 3
    for i in range(3):
        rx0 = x0 + 28 + i * (rw + 4)
        R = 76
        def reel(u, v, i=i):
            fu = np.clip(v / rw, 0, 1); fv = 1 - (u / (2 * np.pi * R) * 2.2 + .1) % 1.0
            rgb, al = tex(f'reel{i}').sample(fu, fv)
            return _o(rgb * .8, np.zeros(len(u)), .3, rgb * .45)
        def P(u, v, rx0=rx0):
            t = u / R + np.pi * .5 - .5
            return np.stack([rx0 + v, 385 + R * np.sin(t - np.pi / 2 + .5), -D - 10 - R * np.cos(t - np.pi / 2 + .5) * 0 - R * np.sin(np.pi / 2 - (t - np.pi / 2 + .5)) * 0], -1)
        # a reel as the front half of a cylinder, axis along x, centre 76 behind the window
        def Pc(u, v, rx0=rx0):
            t = u / R - np.pi / 2
            return np.stack([rx0 + v, 385 + R * np.sin(t), -D - 24 + R - R * np.cos(t)], -1)
        S.param(Pc, (np.pi * R * .25, np.pi * R * .75), (0, rw), reel, step=(.6 / PPU, .6 / PPU))
    tube((x0 + 18, 385, -D - 14), (x0 + 30, 385, -D - 14), 4, glow_mat('#FF3B4F', 1.8)); tube((x1 - 30, 385, -D - 14), (x1 - 18, 385, -D - 14), 4, glow_mat('#FF3B4F', 1.8))
    front_picture(x0 + 20, x1 - 20, 236, 276, -D - 2, 'slot_credit', 1.5, .8)
    box(x0 - 10, x1 + 10, 172, 206, -D - 36, -D, {'front': BLACK, 'right': BLACK, 'top': BLACK})
    for i, b in enumerate(('spin', 'max', 'cash')):
        bx = x0 + w * (.24 + i * .26)
        box(bx - 28, bx + 28, 206, 214, -D - 30, -D - 8, {'top': picture(f'btn_{b}', 56, 22, 1.2, .8), 'front': glow_mat(['#9DFF5A', '#FFD93D', '#2EF2FF'][i], 1.1)})
    # the coin tray
    O = np.array([x0 + 20, 96, -D - 46]); S.quad(O, (w - 40, 0, 0), (0, 40, 46), chrome(52), flip=True)
    box(x0 + 20, x1 - 20, 60, 96, -D - 48, -D, {'front': chrome(53), 'right': chrome(53), 'top': laminate('#05010A')})
    for i in range(7):
        S.cylinder(x0 + 46 + i * 26, -D - 26, 10, 96, 99, paint('#FFD93D', 54, spec=.9)); S.disk(x0 + 46 + i * 26, 99, -D - 26, 10, paint('#FFD93D', 54, spec=.9))
    neon_tube([(x0, 14, -D - 2), (x1, 14, -D - 2)], '#9DFF5A', 2.6, 2.0)
    neon_tube([(x0 - 1, 0, -D - 1), (x0 - 1, 500, -D - 1)], '#9DFF5A', 2.2, 1.5); neon_tube([(x1 + 1, 0, -D - 1), (x1 + 1, 500, -D - 1)], '#9DFF5A', 2.2, 1.5)
    # the top box with the ARK NOVA sign, the dome light
    box(x0, x1, 500, 620, -D, 0, {'front': picture('slot_top', w, 120, 1.0, .5), 'right': paint('#16361D', 55), 'top': paint('#2F6B3A', 56)})
    box(cx - 46, cx + 46, 620, 636, -D + 60, -D + 150, {'front': chrome(57), 'right': chrome(57), 'top': chrome(57)})
    sphere((cx, 636, -D + 105), 40, glow_mat('#FFD93D', 1.6, 1), scale=(1, .9, 1))
    # the lever on the right side
    box(x1, x1 + 24, 300, 380, -D + 40, -D + 110, {'front': chrome(58), 'right': chrome(58), 'top': chrome(58)})
    tube((x1 + 16, 340, -D + 75), (x1 + 32, 530, -D + 75), 5, chrome(59))
    sphere((x1 + 33, 542, -D + 75), 19, paint('#FF3B4F', 28, spec=.95))
slot(1316, 1566)

# ================================================================ 5: pinball machine, standing out into the room
def pinball(x0, x1, Z0=-70, Z1=-620):
    w = x1 - x0; cx = (x0 + x1) / 2
    def bodypat(u, v):
        a = col('#0C0D12')[None, :] * (.9 + .2 * fbm(u * .03, v * .03, 91, 3)[:, None])
        ci, rw_ = np.floor(u / 22), np.floor(v / 26)
        on = (_hash(ci, rw_, 92) > .55) & ((u % 22) < 8 + 8 * _hash(ci, rw_, 93)) & ((v % 26) < 10)
        a[on] = col('#D8DDE6') * .9
        return _o(a, np.where(on, .4, 0), .45)
    # legs
    for (lx, lz) in ((x0 + 14, Z0 - 20), (x1 - 14, Z0 - 20), (x0 + 14, Z1 + 30), (x1 - 14, Z1 + 30)):
        tube((lx, 0, lz), (lx, 250, lz), 9, chrome(61)); S.cylinder(lx, lz, 14, 0, 8, laminate('#555560')); S.disk(lx, 8, lz, 14, laminate('#555560'))
    # the table body, a little higher at the back
    TB, TF = 384, 366
    S.obox((cx, 305, (Z0 + Z1) / 2), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (w / 2, 58, (Z0 - Z1) / 2), {'front': with_decals(bodypat, []), 'right': bodypat, 'left': bodypat, 'top': BLACK, 'back': BLACK, 'bottom': BLACK})
    # side rails and the playfield under them
    PF = Tex('../out/playfield_flat.png')
    def pfm(u, v):
        rgb, _ = PF.sample(u / (w - 30), 1 - v / L_)
        return _o(rgb * .9, np.zeros(len(u)), .7, rgb * .55)
    Vp = np.array([0, TB - TF, Z0 - Z1 - 10.0]); L_ = float(np.linalg.norm(Vp))
    O = np.array([x0 + 15, TF, Z1 + 10]); S.quad(O, (w - 30, 0, 0), Vp, pfm, flip=True)
    for sx in (x0, x1 - 15):
        S.obox((sx + 7.5, 375, (Z0 + Z1) / 2), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (7.5, 14, (Z0 - Z1) / 2), {'front': BLACK, 'right': chrome(62), 'top': chrome(62), 'left': chrome(62), 'back': BLACK, 'bottom': BLACK})
    tube((x0 - 6, 392, Z1 - 4), (x1 + 6, 392, Z1 - 4), 7, chrome(63))                                       # lockdown bar
    # the front face: coin door, start button, plunger; flipper buttons on the sides
    box(cx - 46, cx + 46, 262, 340, Z1 - 4, Z1, {'front': chrome(64), 'right': chrome(64)})
    for i in range(2):
        box(cx - 30 + i * 38, cx - 8 + i * 38, 290, 326, Z1 - 7, Z1 - 4, {'front': glow_mat('#9DFF5A', 1.4)})
    sphere((x0 + 34, 330, Z1 - 4), 10, glow_mat('#FFD93D', 1.5, .9), scale=(1, 1, .5))
    tube((x1 - 34, 320, Z1), (x1 - 34, 320, Z1 - 34), 4, chrome(65)); sphere((x1 - 34, 320, Z1 - 38), 9, paint('#FF3B4F', 29, spec=.9))
    S.cylinder(x1 + 1, Z1 + 40, 8, 318, 330, glow_mat('#9DFF5A', 1.4)); S.cylinder(x0 - 1, Z1 + 40, 8, 318, 330, glow_mat('#9DFF5A', 1.4))
    # the backbox at the back, with its neck
    box(cx - 22, cx + 22, 380, 440, Z0 - 30, Z0, {'front': BLACK, 'right': BLACK})
    box(x0 + 8, x1 - 8, 420, 700, Z0, Z0 + 56, {'front': with_decals(bodypat, []), 'right': bodypat, 'top': BLACK})
    front_picture(x0 + 22, x1 - 22, 560, 690, Z0 - 2, 'pb_translite', 1.3, .7)
    front_picture(x0 + 30, x1 - 30, 440, 540, Z0 - 2, 'pb_screen', 1.4, .8)
    return (x0, x1, Z0, Z1, TB, TF)
PB = pinball(1650, 1834)

# exit sign over the counter
box(46, 246, 760, 816, -20, 0, {'front': picture('sign_park', 200, 56, 1.6, .4), 'right': BLACK, 'top': BLACK})

# ================================================================ render
img_ppu = 1


def render_hall():
    """r3d's shading for an interior: one key light from the ceiling spots (with the shadow map), purple ambient,
    the spots' pools of light, the glow of every lit thing spread around it (bloom), glass reflections"""
    W, H = S.W, S.H
    filled = S.kind > 0
    Pp_, Nn = S.pos, nz(S.nrm)
    back = (Nn @ (-nz(r3d.VIEW))) < 0
    Nn[back] *= -1
    Ps = Pp_ + Nn * (1.6 / S.sres * 1.5)
    a = (Ps @ S.e1 - S.sa0) * S.sres; b = (Ps @ S.e2 - S.sb0) * S.sres
    ld = -(Ps @ r3d.L)
    cosl = np.clip(Nn @ r3d.L, 0, 1)
    bias = .25 + .9 * np.sqrt(np.clip(1 - cosl ** 2, 0, 1)) / np.maximum(cosl, .2)
    lit = np.zeros(len(ld), np.float32)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            ia = np.clip((a + dx * .9).astype(np.int64), 0, S.SW - 1); ib = np.clip((b + dy * .9).astype(np.int64), 0, S.SH - 1)
            lit += (ld <= S.smap[ib * S.SW + ia] + bias / S.sres * 1.5 + 2.0)
    lit /= 9
    # ambient occlusion from the depth buffer (px units: wider than the park's)
    D = np.where(filled, S.zb, np.nan).reshape(H, W)
    Df = np.where(np.isnan(D), np.nanmax(D) + 40, D)
    occ = np.zeros((H, W), np.float32)
    for sig, k in ((S.ppu * 4, .5), (S.ppu * 16, .6)):
        Bl = ndimage.gaussian_filter(Df, sig)
        occ += k * np.clip((Df - Bl) / 40.0, 0, 1)
    ao = (1 - .7 * occ).ravel()
    # the spots: soft cones from the ceiling, brightest on what faces up
    pos = Pp_
    spot = np.zeros(len(ld), np.float32)
    for x in SPOTS:
        dy = np.clip(800 - pos[:, 1], 0, None)
        rad = 40 + .28 * dy
        d = np.hypot(pos[:, 0] - x, (pos[:, 2] + 46) * .8)
        spot += np.exp(-(d / rad) ** 2 * 1.6) * (.4 + .6 * np.clip(Nn[:, 1], 0, 1))
    spot = np.clip(spot, 0, 1.4)
    ny = Nn[:, 1:2]
    amb = r3d.SKY * np.clip(.55 + .45 * ny, 0, 1) + r3d.BOUNCE * np.clip(.5 - .5 * ny, 0, 1)
    dif = r3d.SUN * (cosl * lit)[:, None]
    spotc = np.array([1.0, .93, .86]) * .55
    R = 2 * (Nn @ r3d.L)[:, None] * Nn - r3d.L
    vdir = -nz(r3d.VIEW)
    sp = np.clip(R @ vdir, 0, 1) ** 28 * S.spec * lit
    # chrome and glossy paint also reflect the room: a cheap environment term by the normal (pink above, dark below)
    env = np.where(Nn[:, 1:2] > .3, np.array([.55, .30, .65]), np.array([.12, .05, .18])) * (S.spec[:, None] ** 2) * .5
    rgb = S.alb * (amb * ao[:, None] + dif + spotc * spot[:, None]) + sp[:, None] * np.array([1, .95, 1.0]) * .9 + env * S.alb * 1.5 + S.emis
    # ink edges (lighter than the park's)
    Z = Df
    jump = np.abs(ndimage.laplace(ndimage.uniform_filter(Z, 2))) > 6
    pr = S.part.reshape(H, W)
    pj = (ndimage.maximum_filter(pr, 3) != ndimage.minimum_filter(pr, 3))
    e = (jump | pj).ravel()
    rgb[e] *= .78
    img = rgb.reshape(H, W, 3)
    # bloom: everything that glows spreads its light
    E = np.clip(S.emis.reshape(H, W, 3), 0, 4)
    bl = np.zeros_like(img)
    for sig, k in ((S.ppu * 3, .55), (S.ppu * 12, .45), (S.ppu * 30, .35)):
        bl += k * np.stack([ndimage.gaussian_filter(E[..., c], sig) for c in range(3)], -1)
    img = img + bl
    img = 1 - np.exp(-img * 1.35)                          # soft tone curve (bright neon saturates gently)
    lum = img @ np.array([.3, .59, .11])
    img = np.clip(lum[..., None] + (img - lum[..., None]) * 1.18, 0, 1)
    return img


def glass_over(img, x0, x1, y0, y1, z):
    """reflections on a pane at depth z (not drawn in 3D): diagonal soft bands and a bright edge"""
    corners = np.array([[x0, y0, z], [x1, y1, z]], float)
    sx, sy = S.proj(corners)
    ix0, ix1 = int(sx.min()), int(sx.max()); iy0, iy1 = int(sy.min()), int(sy.max())
    yy, xx = np.mgrid[iy0:iy1, ix0:ix1].astype(np.float32)
    u = (xx - ix0) / max(1, ix1 - ix0); v = (yy - iy0) / max(1, iy1 - iy0)
    t = u * .8 + v * .6
    band = np.clip(1 - np.abs(((t * 3.2) % 1) - .3) / .12, 0, 1) ** 2 * .10 + np.clip(1 - np.abs(t - .35) / .05, 0, 1) * .14
    band += np.clip(1 - np.abs(t - .42) / .015, 0, 1) * .18
    edge = (np.minimum.reduce([u, 1 - u, v, 1 - v]) < .012) * .25
    tint = np.array([.92, .9, 1.0])
    reg = img[iy0:iy1, ix0:ix1]
    reg[:] = reg * (1 - .06) + (band + edge)[..., None] * tint
    return img


img = render_hall()
x0, x1, BASE, GL, Dz = CLAW
img = glass_over(img, x0 - 4, x1 + 4, BASE, GL, Dz - 2)
img = glass_over(img, 1316 + 24, 1566 - 24, 310, 460, -220 - 12)
import os
OUTPPU = float(os.environ.get('OUTPPU', '1'))
f = max(1, int(round(PPU / OUTPPU)))
H2, W2 = img.shape[0] // f * f, img.shape[1] // f * f
if f > 1:
    img = img[:H2, :W2].reshape(H2 // f, f, W2 // f, f, 3).mean((1, 3))
grain = (np.random.default_rng(1).random(img.shape[:2]) - .5)[..., None] * .025
Image.fromarray((np.clip(img + grain, 0, 1) * 255 + .5).astype(np.uint8)).save(OUT + '.png')
print('done', img.shape)
