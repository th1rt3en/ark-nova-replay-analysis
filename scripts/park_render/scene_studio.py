"""Drawing Board (the current design, rendered): a white studio with a green sawtooth roof glazed on its steep sides,
a window and a green door with drawings pinned beside it; an easel with a hex map on the left, a palette and paint pots;
the giant pencil tower with porthole windows on the right."""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz
import mats as M

PPU = int(sys.argv[1]) if len(sys.argv) > 1 else 8
OUT = sys.argv[2] if len(sys.argv) > 2 else 'studio'
S = Scene(-226, 158, -236, 44, ppu=PPU)
S.ground(-300, 260, -90, 220)
GREEN = '#2F7A4A'


def paper(c, seed, kind):
    pc = col('#F6F1E6'); cc = col(c)
    def m(u, v):
        n = fbm(u * .3, v * .3, seed, 3)
        a = pc[None, :] * (.94 + .08 * n[:, None])
        if kind == 0:
            blob = np.hypot((u % 12 - 6) / 3.5, (v % 15 - 8) / 3.4) < 1
            a[blob] = cc * (.9 + .15 * n[blob, None])
        else:
            for k in range(3):
                ln_ = np.abs((v % 15) - (4 + k * 3.4) - .8 * np.sin(u * .9 + k)) < .6
                a[ln_] = cc
        return {'alb': a, 'h': .03 * n, 'spec': .05}
    return m


def hexmap(u0, v0, w, h):
    canvas = col('#F4EFE3')
    cells = {(0, 0): '#E8D8A6', (1, 0): '#7CC0D8', (-1, 0): '#A8A298', (0, -1): '#E8D8A6', (1, -1): '#4E9A5E', (-1, 1): '#E8D8A6', (0, 1): '#7CC0D8', (2, 0): '#4E9A5E', (-2, 1): '#A8A298'}
    R = 4.6
    def m(u, v):
        x, y = u - (u0 + w / 2), v - (v0 + h / 2)
        n = fbm(u * .5, v * .5, 3, 3)
        weave = .5 + .25 * np.sin(u * 9) + .25 * np.sin(v * 9)
        a = canvas[None, :] * (.92 + .06 * weave[:, None] + .04 * n[:, None])
        # pointy-top hex grid (axial coordinates)
        q = (np.sqrt(3) / 3 * x - y / 3) / R
        r = (2 / 3 * y) / R
        xq, zq = q, r; yq = -xq - zq
        rx, ry, rz = np.round(xq), np.round(yq), np.round(zq)
        dx, dy, dz = np.abs(rx - xq), np.abs(ry - yq), np.abs(rz - zq)
        rx = np.where((dx > dy) & (dx > dz), -ry - rz, rx)
        rz = np.where(~((dx > dy) & (dx > dz)) & ~(dy > dz), -rx - ry, rz)
        edge = np.maximum.reduce([dx, dy, dz])
        known = np.zeros(len(u), bool)
        for (cq, cr), c in cells.items():
            known |= (rx == cq) & (rz == cr)
        a[known & (edge > .45)] = a[known & (edge > .45)] * .78
        return {'alb': a, 'h': .03 * weave, 'spec': .05}
    return m


# ---- the studio
x0, w, H, D = -118, 196, 80, 70
pin = M.plain('#D8CFBE')
cards = [(124, 30, 138, 48, paper('#E9733A', 1, 0), .3, .6, pin), (140, 33, 154, 51, paper('#3E8FB0', 2, 1), .3, .6, pin), (130, 52, 144, 68, paper('#4E9A5E', 3, 1), .3, .6, pin)]
door = (92, 6, 118, 58, M.planks(GREEN, pw=3.6, along='v', nails=False), -.6, 1.4, M.plain('#F0EEE8', spec=.2))
knob = (113, 30, 115.4, 32.4, M.plain('#D9B45A', spec=.9), .6, 0, None, 'circle')
front = M.decals(M.render('#F2F0EA', grime=.18), M.window(14, 28, 46, 38, mullions=(2, 1), frame='#F7F5EF') + M.window(160, 28, 26, 38, mullions=(1, 1), frame='#F7F5EF') + [door, knob] + cards)
side = M.decals(M.render('#F2F0EA', seed=7, grime=.18), M.window(22, 30, 26, 32, mullions=(1, 1), frame='#F7F5EF'))
S.box(x0 - 1, 0, -1, w + 2, 7, D + 2, M.brick('#8E5A46', bh=3, bw=7, seed=21))
S.box(x0, 7, 0, w, H - 7, D, {'front': lambda u, v: front(u, v + 7), 'right': lambda u, v: side(u, v + 7), 'top': M.plain('#777777')})
S.box(x0 + 88, 0, -12, 34, 4, 12, M.ashlar('#C2BBAD', bh=4, bw=(9, 14), seed=5, grime=0))
# ---- the sawtooth roof: three teeth; the steep right faces are rows of tall north-light windows, warm inside
tw, th, ov = w / 3, 28, 3
seam = M.metal(GREEN, seam=4.6, along='v', spec=.35, rivets=False)
inside = lambda u, v: {'alb': col('#E9DCC0')[None, :] * (.75 + .3 * (v / th))[:, None], 'h': np.zeros(len(u)), 'spec': .5, 'emis': col('#FFE2A8')[None, :] * (.12 + .1 * (v / th))[:, None]}
GF = M.plain('#2A6A40', spec=.3)
for i in range(3):
    a = x0 + i * tw
    b = a + tw
    S.quad((a, H, -ov), (tw, th, 0), (0, 0, D + 2 * ov), seam, flip=True)
    L_ = D + 2 * ov
    wins = []
    n_ = 5
    for k in range(n_):
        u0 = L_ * k / n_ + 2.2; u1 = L_ * (k + 1) / n_ - 2.2
        wins.append((u0, 3, u1, th - 3, inside, -.6, 1.2, M.plain('#F4F2EC', spec=.2)))
        wins.append(((u0 + u1) / 2 - .45, 3, (u0 + u1) / 2 + .45, th - 3, M.plain('#F4F2EC'), .2))
        wins.append((u0, th / 2 - .45, u1, th / 2 + .45, M.plain('#F4F2EC'), .2))
    gl = M.decals(M.planks(GREEN, pw=3.2, along='u', nails=False), wins)
    S.quad((b, H, -ov), (0, 0, L_), (0, th, 0), gl, flip=True)
    S.quad((a, H, -ov), (tw, 0, 0), (0, th, 0), M.planks(GREEN, pw=3.2, along='v', nails=False), flip=True, keep=lambda u, v: v <= u * th / tw + .01)
    S.quad((a, H, D + ov), (tw, 0, 0), (0, th, 0), None, visible=False, keep=lambda u, v: v <= u * th / tw)
    S.tube((a - .5, H + .5, -ov - .6), (b + .5, H + th + .5, -ov - .6), .9, GF)          # the verge trim of each tooth
S.tube((x0 - 2, H - .5, -ov - 1), (x0 + w + 2, H - .5, -ov - 1), 1.4, M.plain('#8A9098', spec=.5))
S.tube((x0 + w + 1, H - .5, -ov - 1), (x0 + w + 1, 0, -ov - 1), 1.2, M.plain('#8A9098', spec=.5))

# ---- the easel with the hex map
ex, ez = -170, -6
wood = M.planks('#B07A46', pw=40, along='v', nails=False)
S.tube((ex - 14, 0, ez - 4), (ex - 2, 86, ez + 2), 1.4, wood)
S.tube((ex + 14, 0, ez - 4), (ex + 2, 86, ez + 2), 1.4, wood)
S.tube((ex, 0, ez + 22), (ex, 84, ez + 4), 1.4, wood)
S.box(ex - 22, 30, ez - 6, 44, 2.4, 6, M.planks('#9C6A3A', pw=40, along='u', nails=False))
S.box(ex - 20, 32.4, ez - 4, 40, 34, 1.6, {'front': hexmap(0, 0, 40, 34), 'right': M.plain('#D9CDB4'), 'top': M.plain('#D9CDB4')})
for k, c in enumerate(['#E9733A', '#3E8FB0', '#4E9A5E', '#E8B83C']):
    S.tube((ex - 18 + k * 3, 32.6, ez - 6.5), (ex - 18 + k * 3 + 1.2, 32.6, ez - 2), .55, M.plain(c, spec=.4))
# palette on the ground, paint pots
pal = col('#C9A06A')
def palm(u, v):
    a = pal[None, :] * (.9 + .15 * fbm(u * .4, v * .4, 9, 3)[:, None])
    h = np.zeros(len(u))
    for k, (pu, pv, c) in enumerate([(5, 8, '#E9733A'), (8, 22, '#3E8FB0'), (7, 36, '#4E9A5E'), (4, 50, '#E8B83C'), (8, 64, '#D9568E')]):
        on = np.hypot(u - pu, (v - pv) * .5) < 2.4
        a[on] = col(c); h[on] = .5
    return {'alb': a, 'h': h, 'spec': np.where(h > 0, .7, .1)}
S.disk(-136, .6, -26, 12, palm)
for k, (px, pz, c) in enumerate([(-200, -22, '#C8553D'), (-190, -28, '#3E8FB0'), (-208, -10, '#E8B83C')]):
    S.cylinder(px, pz, 4.5, 0, 9, M.metal('#B9BCC0', seam=3, rivets=False, spec=.6))
    S.disk(px, 9, pz, 4.5, M.plain(c, spec=.7))

# ---- the pencil tower
pcx, pcz, PR = 124, 18, 15
y_er, y_fe, y_top = 14, 26, 150
S.cylinder(pcx, pcz, PR - 1, 0, y_er, M.plain('#E7A0A8', rough=.2, spec=.1))
ferr = lambda u, v: {'alb': col('#C9CCD0')[None, :] * (1 - .25 * ((v % 3) < .8))[:, None], 'h': .35 * ((v % 3) >= .8), 'spec': .85}
S.cylinder(pcx, pcz, PR - .4, y_er, y_fe, lambda u, v: ferr(u, v - y_er))
hexc = col('#F2C230')
for k in range(6):
    a0, a1 = k * np.pi / 3 + np.pi / 6, (k + 1) * np.pi / 3 + np.pi / 6
    p0 = np.array([pcx + PR * np.cos(a0), y_fe, pcz + PR * np.sin(a0)])
    p1 = np.array([pcx + PR * np.cos(a1), y_fe, pcz + PR * np.sin(a1)])
    fw = np.linalg.norm(p1 - p0)
    items = []
    if k in (3, 4):
        for wy in (44, 84):
            items.append((fw / 2 - 5, wy, fw / 2 + 5, wy + 10, M.glass(seed=wy, tint_c='#3E5A66'), -.6, 1.4, M.plain('#5A5A5A', spec=.6), 'circle'))
    face = M.decals(lambda u, v: {'alb': hexc[None, :] * (.92 + .1 * fbm(u * .3, v * .05, k, 3)[:, None]) * (1 - .2 * np.clip(.8 - np.minimum(u, fw - u), 0, 1))[:, None], 'h': .02 * vnoise(u, v * .2, k), 'spec': .45}, items)
    # faces wind counter-clockwise seen from above: normal = (p1 - p0) x up points outward
    S.quad(p0, p1 - p0, (0, y_top - y_fe, 0), lambda u, v, fc=face: fc(u, v), flip=True)
# the sharpened tip: bare wood cone and the graphite point
def cone(r0, r1, ylo, yhi):
    L_ = np.hypot(r0 - r1, yhi - ylo)
    def prof(s):
        if isinstance(s, str): return L_ if s == 'len' else r0
        t = s / L_
        return r0 + (r1 - r0) * t, ylo + (yhi - ylo) * t, np.full_like(s, (r1 - r0) / L_), np.full_like(s, (yhi - ylo) / L_)
    return prof
woodc = lambda u, v: {'alb': col('#E6C08C')[None, :] * (.9 + .12 * np.sin(u * 2.4 + 3 * fbm(u * .2, v * .2, 4, 2))[:, None]), 'h': .04 * np.sin(u * 2.4), 'spec': .05}
S.revolve(pcx, pcz, cone(PR * .98, 5.2, y_top, y_top + 30), woodc)
S.revolve(pcx, pcz, cone(5.2, .2, y_top + 30, y_top + 40), M.plain('#3A3A3C', spec=.8))

img = S.render(out_ppu=PPU // 2)
img.save(OUT + '.png')
json.dump({'anchor': S.anchor(PPU // 2), 'ppu': PPU // 2, 'size': img.size}, open(OUT + '.json', 'w'))
print(img.size, S.anchor(PPU // 2))
