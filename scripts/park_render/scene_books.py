"""Science Library: the tower of books. Six giant hardbacks lie stacked, spines to the front: leather spines with raised
bands and gilt tooling, lit windows cut into them, a door in the bottom volume, page edges on the sides, a silk bookmark
flying from the top, a ladder up the side; a small bookshelf and a lamp post in front."""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz
import mats as M

PPU = int(sys.argv[1]) if len(sys.argv) > 1 else 8
OUT = sys.argv[2] if len(sys.argv) > 2 else 'books'
MODE = sys.argv[3] if len(sys.argv) > 3 else 'main'
PH = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
MAIN = MODE == 'main'
S = Scene(-150, 150, -262, 44, ppu=PPU)
if MAIN: S.ground(-240, 240, -90, 220)
LAYER = set()
GOLD = col('#D8B45A')


def leather(c, seed):
    c = col(c)
    def m(u, v):
        n = fbm(u * .25, v * .25, seed, 4)
        g = vnoise(u * 2.6, v * 2.6, seed + 3)
        crack = np.clip(fbm(u * .9, v * .9, seed + 5, 3) - .62, 0, 1) * 3
        a = c[None, :] * (1 + .16 * (n[:, None] - .5)) * (1 + .1 * (g[:, None] - .5)) * (1 - .25 * crack[:, None])
        wear = np.clip(fbm(u * .12, v * .12, seed + 8, 3) - .6, 0, 1) * 2.5
        a = a * (1 - wear[:, None]) + wear[:, None] * (c * 1.3)[None, :]
        return {'alb': a, 'h': .12 * g + .1 * n - .2 * crack, 'spec': .22}
    return m


def gilt(seed=1):
    def m(u, v):
        n = fbm(u * .8, v * .8, seed, 3)
        return {'alb': GOLD[None, :] * (.85 + .3 * n[:, None]), 'h': .08 * n, 'spec': .9}
    return m


def pages(seed=2, along='u'):
    """page edges: fine lines stacked through the thickness (v), a little uneven"""
    p = col('#EFE6CF')
    def m(u, v):
        t = v * 3.2 + .8 * fbm(u * .05, v * .3, seed, 2)
        line = .5 + .5 * np.sin(t * 2 * np.pi)
        n = fbm(u * .2, v * .6, seed + 1, 3)
        a = p[None, :] * (.9 + .1 * line[:, None]) * (.92 + .12 * n[:, None])
        a *= (1 - .12 * np.clip(fbm(u * .08, v * .08, seed + 4, 3) - .55, 0, 1)[:, None] * 4)       # foxing
        return {'alb': a, 'h': .05 * line, 'spec': .02}
    return m


def book(x, y, z, w, h, d, c, seed, windows=(), door=None, label=True):
    # door = (x0, x1): the doorway's span (world x); the spine is left out there and a real porch is built (see below)
    """a hardback lying flat with its spine to the front (-z); x, y, z = left, bottom, front of the spine"""
    bd = 1.4                    # board thickness
    r = h / 2
    cov = leather(c, seed)
    # boards (bottom and top), pages between them, spine as a half round bulge
    S.box(x + r * .3, y, z + r * .6, w - 1, bd, d - r * .6, {'front': cov, 'right': cov, 'top': cov, '*': cov})
    S.box(x + 1.5, y + bd, z + r * .9, w - 4.5, h - 2 * bd, d - r * .9 - 1.8, {'front': pages(seed), 'right': pages(seed + 1), 'top': pages(seed)})
    top = M.decals(cov, [(3, 3, w - 6, d - r * .6 - 4, cov, .35, 1.0, gilt(seed)), (8, 8, w - 11, d - r * .6 - 9, cov, 0, .6, gilt(seed + 1))])
    S.box(x + r * .3, y + h - bd, z + r * .6, w - 1, bd, d - r * .6, {'front': cov, 'right': cov, 'top': top})
    # the spine: v runs along x (0..w), u around the round (0 at the top, centre of the front at u = r * pi / 2)
    uc = r * np.pi / 2
    items = []
    for bx in (7, w - 9):                                           # gilt bands near the ends
        items += [(0, bx, uc * 2, bx + 1.2, gilt(seed), .1), (0, bx + 2.6, uc * 2, bx + 3.2, gilt(seed), .1)]
    for bx in np.linspace(20, w - 22, 4):                           # raised bands
        items.append((0, bx, uc * 2, bx + 2.2, leather(c, seed + 9), .55))
    if label:
        lx = 28 if w > 120 else 24
        items.append((uc - r * .5, lx, uc + r * .5, lx + 24, leather('#2A1C18', seed + 4), .15, 1.0, gilt(seed + 2)))
        items.append((uc - .5, lx + 5, uc + .5, lx + 19, gilt(seed + 3), .2))
    for wx, ww in windows:
        items.append((uc - r * .62, wx, uc + r * .62, wx + ww, M.lit_window('#FFC86A', seed), -.8, 1.2, gilt(seed + 5), 'arch' if False else None))
        items.append((uc - .4, wx + 1, uc + .4, wx + ww - 1, M.plain('#3A2418'), .2))
        items.append((uc - r * .62, wx + ww / 2 - .4, uc + r * .62, wx + ww / 2 + .4, M.plain('#3A2418'), .2))
    spine = M.decals(leather(c, seed), items)
    # rotate the decal frame: decals use (u, v) = (around, along)
    spans = [(x, x + w)] if not door else [(x, door[0]), (door[1], x + w)]
    for a_, b_ in spans:
        S.tube((a_, y + r, z + r), (b_, y + r, z + r), r, lambda u, v, o=a_ - x: spine(u + np.pi * r, v + o), caps=False, a0=-np.pi, a1=0, ref=(0, 1, 0))
        S.tube((a_, y + r, z + r), (b_, y + r, z + r), r, None, caps=False, visible=False, a0=0, a1=np.pi, ref=(0, 1, 0))


def door_mat(u, v):
    """the open doorway: a warm lit room with shelves of books (u runs up the round of the spine, v along it)"""
    t = np.clip((u - (np.pi * 18 / 2 - 18 * .9)) / (2 * 18 * .9), 0, 1)        # 0 at the sill, 1 at the lintel
    n = fbm(u * .5, v * .5, 7, 3)
    a = np.array([.42, .26, .14])[None, :] * (.55 + .45 * (1 - t))[:, None] * (.9 + .2 * n[:, None])
    boards = (np.abs(t - .42) < .035) | (np.abs(t - .74) < .035)
    row = ((t > .45) & (t < .71)) | ((t > .77) & (t < .97))
    k = np.floor(v / 2.1)
    spine_c = np.array([[.62, .2, .18], [.2, .32, .5], [.25, .45, .28], [.7, .55, .2], [.4, .25, .5]])[(k % 5).astype(int)]
    bc = np.where(row[:, None], spine_c * (.55 + .35 * (1 - t))[:, None] * (.8 + .4 * vnoise(k, k, 9))[:, None], a)
    bc = np.where(boards[:, None], np.array([[.5, .32, .18]]), bc)
    bc = np.where((t < .12)[:, None], np.array([[.62, .44, .26]]), bc)              # the floor, catching the light
    e = np.array([1.0, .78, .45])[None, :] * (.35 * (1 - t) + .1)[:, None]
    return {'alb': bc, 'h': np.zeros(len(u)), 'spec': .05, 'emis': e}


vols = [(-80, 0, 0, 160, 36, 74, '#2F5878', [(96, 16), (122, 16)], (-24, 10)),
        (-66, 36, 6, 142, 30, 66, '#8E2F34', [(82, 14), (104, 14)], None),
        (-76, 66, 3, 152, 28, 70, '#2F5E42', [(60, 16), (86, 16), (112, 16)], None),
        (-58, 94, 9, 122, 32, 60, '#B88A32', [(80, 18)], None),
        (-54, 126, 12, 112, 26, 56, '#5E3E72', [(64, 12), (84, 12)], None),
        (-44, 152, 15, 94, 30, 52, '#A4552E', [(56, 14)], None)]
for i, (x, y, z, w, h, d, c, wins, door) in enumerate(vols):
    if MAIN or i == len(vols) - 1:
        book(x, y, z, w, h, d, c, 40 + i * 7, windows=wins, door=door)

if MAIN:
    # ---- the porch and the door: a surround of the book's own leather (gilt-lined) stands proud of the round spine, so that the
    # door hangs on straight jambs; the doorway is a lit room behind; the leaf is hinged on the left jamb with iron straps and pins
    DX0, DX1, FZ, FD = -20, 6, -3.0, 12.0                  # opening x range, front plane, depth of the porch
    FY0, FY1 = 4.0, 33.6                                   # floor and lintel underside
    lea = leather('#2F5878', 41)
    def surround(w_, h_):
        return M.decals(lea, [(0, 0, w_, h_, lea, 0, .6, gilt(46)), (1.6, 1.6, w_ - 1.6, h_ - 1.6, lea, 0, .35, gilt(47))])
    S.box(DX0 - 4, 0, FZ, 4, 37, FD, {'front': surround(4, 37), 'right': M.plain('#1C3A52'), 'top': lea, '*': lea})
    S.box(DX1, 0, FZ, 4, 37, FD, {'front': surround(4, 37), 'right': lea, 'top': lea, '*': lea})
    S.box(DX0 - 4, FY1, FZ, DX1 - DX0 + 8, 37 - FY1, FD, {'front': surround(DX1 - DX0 + 8, 37 - FY1), 'right': lea, 'top': lea, '*': lea})
    # the room: floor, side walls, ceiling, back wall with shelves
    ROOMZ = 10.0
    flo = M.planks('#8A6238', pw=3.0, along='v', nails=False)
    S.quad((DX0, FY0, FZ), (DX1 - DX0, 0, 0), (0, 0, ROOMZ - FZ), lambda u, v: {**flo(u, v), 'emis': flo(u, v)['alb'] * .28}, flip=False)
    S.quad((DX0, FY1, FZ), (DX1 - DX0, 0, 0), (0, 0, ROOMZ - FZ), M.plain('#6A4A30'), flip=True)
    side = lambda u, v: {**M.planks('#7A5632', pw=3.0, along='v', nails=False)(v, u), 'emis': np.array([.30, .20, .10])[None, :] * (.6 + .4 * np.clip(v / ROOMZ, 0, 1))[:, None]}
    S.quad((DX0, FY0, FZ), (0, 0, ROOMZ - FZ), (0, FY1 - FY0, 0), lambda u, v: side(v, u), flip=False)      # left wall (faces +x)
    S.quad((DX1, FY0, FZ), (0, 0, ROOMZ - FZ), (0, FY1 - FY0, 0), lambda u, v: side(v, u), flip=True)       # right wall (faces -x)
    HR = FY1 - FY0
    def room_back(u, v):
        t = np.clip(v / HR, 0, 1)
        n = fbm(u * .5, v * .5, 7, 3)
        a = np.array([.46, .30, .17])[None, :] * (.62 + .38 * (1 - t))[:, None] * (.9 + .2 * n[:, None])
        boards = (np.abs(t - .34) < .03) | (np.abs(t - .66) < .03)
        row = ((t > .06) & (t < .31)) | ((t > .375) & (t < .63)) | ((t > .69) & (t < .95))
        k = np.floor(u / 2.1)
        sc = np.array([[.62, .2, .18], [.2, .32, .5], [.25, .45, .28], [.7, .55, .2], [.4, .25, .5]])[(k % 5).astype(int)]
        bc = np.where(row[:, None], sc * (.78 + .3 * (1 - t))[:, None] * (.8 + .4 * vnoise(k, k, 9))[:, None], a)
        bc = np.where(boards[:, None], np.array([[.52, .34, .2]]), bc)
        e = np.array([1.0, .78, .45])[None, :] * (.14 * (1 - t) + .05)[:, None]
        return {'alb': bc, 'h': np.zeros(len(u)), 'spec': .05, 'emis': e}
    S.quad((DX0, FY0, ROOMZ), (DX1 - DX0, 0, 0), (0, HR, 0), room_back, flip=True)
    # the leaf: 25 wide, 29.2 high, 2.2 thick (oak planks, iron straps, a brass ring), open 48 degrees on the left jamb
    AN = np.radians(48)
    dvec = np.array([np.cos(AN), 0, -np.sin(AN)]); nvec = np.array([np.sin(AN), 0, np.cos(AN)])
    LW, LH, LT = 25.0, 29.2, 2.2
    piv = np.array([DX0 + .1, FY0 + .2, FZ + .1])
    iron = M.plain('#2E2A26', spec=.5)
    outer = M.decals(M.planks('#6A3E24', pw=3.3, along='v', nails=False), [
        (0, 4.5, LW * .86, 7.3, iron, .5), (0, 21.0, LW * .86, 23.8, iron, .5), (LW - 7.5, 13.0, LW - 4.5, 16.0, M.plain('#C9A13E', spec=.9), .6, 0, None, 'circle')])
    inner = M.decals(M.planks('#5A3420', pw=3.3, along='v', nails=False), [(0, 4.5, LW * .86, 7.3, iron, .4), (0, 21.0, LW * .86, 23.8, iron, .4)])
    edge = M.plain('#3E2414')
    C = piv + dvec * LW / 2 + nvec * LT / 2 + np.array([0, LH / 2, 0])
    S.obox(C, (dvec, np.array([0, 1.0, 0]), nvec), (LW / 2, LH / 2, LT / 2), {'front': outer, 'back': inner, '*': edge})
    for hy in (5.2, 21.8):                                  # the hinge pins on the jamb, behind the strap ends
        S.tube((DX0 + .2, FY0 + hy - 1.5, FZ + .3), (DX0 + .2, FY0 + hy + 3.8, FZ + .3), 1.15, iron)
    # steps up to the door
    S.box(-26, 0, -12, 38, 4, 12, M.ashlar('#B9B2A4', bh=4, bw=(9, 14), seed=61, grime=0))

# the silk bookmark flying from between the top volume's pages (a layer of its own: it flutters)
yT = 182
LEN = 52
P0 = np.array([46.6, 166.0, 38.0])                  # in the page edges of the top volume (right side)
def cl(t):
    w_ = 2 * np.pi * PH
    x = P0[0] + 13 * (1 - (1 - np.clip(t / .55, 0, 1)) ** 2) + 1.6 * np.sin(w_ + t * 4) * t
    y = P0[1] - 2 * t - 40 * np.clip((t - .25) / .75, 0, 1) ** 1.25
    z = P0[2] - 3 * t + 4.5 * np.sin(w_ + t * 3.2 + .6) * t
    return np.stack([x, y, z], -1)
def ribbon(u, v):
    t = v / LEN
    ctr = cl(t)
    dc = nz((cl(t + .01) - cl(t - .01)))
    tw_ = .25 * np.sin(t * 3 + 2 * np.pi * PH)[:, None]
    zax = np.array([0, 0, 1.0])
    side = nz(zax - (dc @ zax)[:, None] * dc + nz(np.cross(dc, zax)) * tw_)
    P = ctr + (u - 4.5)[:, None] * side
    Tv = dc; Tu = side
    N = nz(np.cross(Tu, Tv))
    return P, N, Tu, Tv
silk = col('#D23447')
def rib_mat(u, v):
    a = silk[None, :] * (.85 + .3 * vnoise(u * .5, v * 1.5, 3))[:, None] * (1 - .25 * (np.abs(u - 4.5) > 3.8))[:, None]
    return {'alb': a, 'h': .1 * np.sin(v * 2.5), 'spec': .6}
a0 = S.pid
if not MAIN: S.surface(ribbon, (0, 9), (0, LEN), rib_mat, keep=lambda u, v: ~((v > LEN - 5) & (np.abs(u - 4.5) < (v - (LEN - 5)) * .9)))
if not MAIN: LAYER.update(range(a0 + 1, S.pid + 1))

if MAIN:
    # a ladder leaning on the stack's left side
    for zr in (14, 24):
        S.tube((-104, 0, zr), (-62, 150, zr), 1.4, M.planks('#9C7448', pw=40, nails=False, along='v'))
    for k in range(1, 18):
        t = k / 18
        S.tube((-104 + 42 * t, 150 * t, 14), (-104 + 42 * t, 150 * t, 24), .85, M.plain('#A88050'))
    # the small bookshelf in front (flat top, no roof)
    sx, sz = -136, -28
    rub = '#9E2B3E'
    S.box(sx, 0, sz, 36, 46, 14, {'front': M.planks(rub, pw=40, along='v', nails=False), 'right': M.planks(rub, pw=4, along='v', nails=False), 'top': M.plain(rub)})
    S.quad((sx + 3, 3, sz - .3), (30, 0, 0), (0, 40, 0), M.plain('#24150E', rough=.01), flip=True)
    for k, yy in enumerate((3, 16, 29)):
        S.box(sx + 3, yy - 1.2, sz - 1, 30, 1.2, 12, M.plain('#7A2030'))
        xx = sx + 4
        rr = np.random.default_rng(70 + k)
        while xx < sx + 32:
            bw, bh = rr.uniform(1.8, 3.2), rr.uniform(7.5, 11)
            if xx + bw > sx + 32: break
            cc = rr.choice(['#2F5878', '#8E2F34', '#2F5E42', '#B88A32', '#5E3E72', '#E8DCC0', '#4A3020'])
            S.box(xx, yy, sz - 1.5, bw, bh, 9, {'front': leather(cc, 80 + k), '*': M.plain(cc)})
            xx += bw + .25

    # a lamp post with a lit lantern
    S.tube((112, 0, -18), (112, 74, -18), 2.2, M.plain('#2E3236', spec=.5))
    S.tube((112, 0, -18), (112, 8, -18), 3.6, M.plain('#2E3236', spec=.5))
    lant = M.decals(M.lit_window('#FFD27A'), [(0, 0, 12, 14, M.lit_window('#FFD27A'), 0, 1.2, M.plain('#2E3236', spec=.5)), (5.6, 0, 6.4, 14, M.plain('#2E3236'), .3)])
    S.box(106, 74, -24, 12, 14, 12, {'front': lant, 'right': lant, 'top': M.plain('#2E3236')})
    def lcap(s):
        if isinstance(s, str): return 9 if s == 'len' else 9
        return 9 - s, s * .6, -np.ones_like(s), .6 * np.ones_like(s)
    S.revolve_axis((112, 88, -18), (0, 1, 0), lcap, M.plain('#2E3236', spec=.5))

img = S.render(out_ppu=PPU // 2, only=None if MAIN else LAYER)
img.save(OUT + '.png')
json.dump({'anchor': S.anchor(PPU // 2), 'ppu': PPU // 2, 'size': img.size}, open(OUT + '.json', 'w'))
print(img.size, S.anchor(PPU // 2))
