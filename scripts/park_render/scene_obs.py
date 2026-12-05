"""Research Institute: the observatory (the current design, rendered): a white stone lab with a navy roof band, chart
screens, a blue double door; a dome on a drum with the slit open and the telescope out; a weather mast with an anemometer
and a louvred instrument screen; a radio dish on a tripod."""
import sys, json, numpy as np
from r3d import Scene, col, fbm, vnoise, _hash, nz
import mats as M

PPU = int(sys.argv[1]) if len(sys.argv) > 1 else 8
OUT = sys.argv[2] if len(sys.argv) > 2 else 'obs'
MODE = sys.argv[3] if len(sys.argv) > 3 else 'main'          # main | rotor | flag | tele
PH = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0           # phase 0..1 of a layer frame
MAIN = MODE == 'main'
S = Scene(-178, 178, -188, 44, ppu=PPU)
if MAIN: S.ground(-260, 260, -90, 220)
LAYER = set()
def mark(f):
    a = S.pid; f(); LAYER.update(range(a + 1, S.pid + 1))
NAVY = '#2B4A7E'

def screen(u0, v0, w, h, kind):
    base = col('#15202C')
    def m(u, v):
        x, y = (u - u0) / w, (v - v0) / h
        n = fbm(u * .3, v * .3, 5, 3)
        a = base[None, :] * (.9 + .2 * n[:, None]) + np.clip(.25 - y, 0, 1)[:, None] * .1
        e = np.zeros_like(a)
        if kind == 'bars':
            for i, (hh, c) in enumerate([(.38, '#6FC3DC'), (.62, '#F2C04A'), (.5, '#E9733A'), (.82, '#8CD47E')]):
                bx0 = .1 + i * .21
                on = (x > bx0) & (x < bx0 + .15) & (y > .12) & (y < .12 + hh * .76)
                e[on] = col(c) * .9
            e[(y > .1) & (y < .12) & (x > .06) & (x < .94)] = .5
        else:
            px = np.array([.06, .3, .48, .66, .94]); py = np.array([.2, .45, .36, .62, .86])
            yy = np.interp(x, px, py)
            on = np.abs(y - yy) < .035
            e[on] = col('#7FE0A0')
            e[(np.abs(y - yy) < .09) & ~on] = col('#7FE0A0') * .25
            gr = ((np.abs(x * 5 - np.round(x * 5)) < .03) | (np.abs(y * 4 - np.round(y * 4)) < .04))
            e[gr & ~on] += .06
        glare = np.clip(1 - np.abs((x * .8 + y) - .9) * 6, 0, 1) * .12
        return {'alb': a + glare[:, None], 'h': np.zeros(len(u)), 'spec': .8, 'emis': e}
    return m

def door_mat(u0, w):
    blue = col('#2E5FA8')
    def m(u, v):
        x = u - u0
        n = fbm(u * .4, v * .4, 21, 3)
        a = blue[None, :] * (.94 + .1 * n[:, None])
        h = np.zeros(len(u))
        mid = np.abs(x - w / 2) < .45
        h[mid] = -.4; a[mid] *= .5
        for half in (0, 1):
            xl = half * w / 2
            # recessed panels
            for (pv0, pv1) in ((3, 17), (20, 30)):
                inp = (x > xl + 2.2) & (x < xl + w / 2 - 2.2) & (v > pv0) & (v < pv1)
                h[inp] = -.25; a[inp] *= .9
            gl = (x > xl + 2.6) & (x < xl + w / 2 - 2.6) & (v > 33) & (v < 41)
            a[gl] = col('#9CC0CC') * (.6 + .4 * ((v[gl] - 33) / 8))[:, None]; h[gl] = -.4
        kn = (np.hypot(x - (w / 2 - 2), v - 20) < .8) | (np.hypot(x - (w / 2 + 2), v - 20) < .8)
        a[kn] = col('#D9B45A'); h[kn] = .4
        return {'alb': a, 'h': h, 'spec': np.where(kn, .9, .25)}
    return m

if MAIN:
    # ---- the building
    x0, w, H, D = -96, 150, 72, 62
    wall_items = [(14, 26, 48, 54, screen(14, 26, 34, 28, 'bars'), -.5, 1.6, M.plain('#F0EEE8', rough=.03, spec=.2)),
                  (104, 26, 138, 54, screen(104, 26, 34, 28, 'line'), -.5, 1.6, M.plain('#F0EEE8', rough=.03, spec=.2)),
                  (12, 24, 50, 26, M.plain('#DAD6CC'), .8), (102, 24, 140, 26, M.plain('#DAD6CC'), .8),
                  (60, 8, 90, 52, door_mat(60, 30), -.7, 1.4, M.plain('#ECE9E2', rough=.03))]
    front = M.decals(M.ashlar('#F4F2EC', bh=9, bw=(16, 26), grime=.1, mk=.82), wall_items)
    side = M.decals(M.ashlar('#F4F2EC', bh=9, bw=(16, 26), grime=.1, seed=7, mk=.82), [(14, 30, 32, 44, M.decals(M.plain('#C9CCCC', spec=.3), [(14 + i * 2.4, 30, 15.2 + i * 2.4, 44, M.plain('#8E9494'), -.3) for i in range(7)]), .5, 1, M.plain('#B8BCBC'))])
    S.box(x0 - 2, 0, -2, w + 4, 8, D + 4, M.ashlar('#B9B3A6', bh=8, bw=(14, 20), seed=12, grime=.25))
    S.box(x0, 8, 0, w, H - 8, D, {'front': lambda u, v: front(u, v + 8), 'right': lambda u, v: side(u, v + 8), 'top': M.plain('#5C6168')})
    S.box(x0 - 6, H, -6, w + 12, 9, D + 12, {'front': M.metal(NAVY, seam=12, spec=.35), 'right': M.metal(NAVY, seam=12, spec=.35, seed=3), 'top': lambda u, v: {'alb': col('#7A7C7C')[None, :] * (.8 + .4 * vnoise(u * 2.2, v * 2.2, 3))[:, None], 'h': .15 * vnoise(u * 2.2, v * 2.2, 3), 'spec': 0}})
    # door canopy and steps
    S.box(-41, 54, -10, 38, 3, 12, {'front': M.metal(NAVY, seam=40, rivets=False), 'right': M.plain(NAVY), 'top': M.metal(NAVY, seam=8, rivets=False)})
    for i, (dx, dz) in enumerate([(0, -12), (3, -8)]):
        S.box(-44 + dx, i * 4, dz, 44 - 2 * dx, 4, 12, M.ashlar('#C9C4B8', bh=4, bw=(10, 16), seed=30 + i, grime=0))
    # wall lamp, downpipe
    S.box(-50, 44, -3, 4, 6, 3, {'front': M.lit_window('#FFE2A0'), '*': M.plain('#2E3338')})
    S.tube((x0 + w + 2.5, 0, -2), (x0 + w + 2.5, H, -2), 1.3, M.plain('#8A9098', spec=.4))
cx, cz, R = -24, 30, 36
ts = 3 * np.pi / 2 - .32
H = 72
y0 = H + 28
if MAIN or MODE == 'tele':
    # ---- drum, dome, slit and telescope
    cx, cz, R = -24, 30, 36
    S.cylinder(cx, cz, R - 1, H + 10, H + 26, M.metal('#E6E4DE', seam=9, along='u', spec=.4))
    S.cylinder(cx, cz, R + 1.5, H + 25, H + 28, M.plain('#D6D3CB', spec=.3))
    ts = 3 * np.pi / 2 - .32
    y0 = H + 28
    def dome_prof(s):
        if isinstance(s, str): return np.pi / 2 * R if s == 'len' else R
        ph = s / R
        return R * np.cos(ph), y0 + R * np.sin(ph), -np.sin(ph), np.cos(ph)
    slit = lambda u, v: ~((np.abs(u / R - ts) < 6.5 / R) & (v > 3))
    S.revolve(cx, cz, dome_prof, M.metal('#EDEBE6', seam=R * np.pi / 8, along='u', spec=.6), keep=slit)
    def inner_prof(s):
        if isinstance(s, str): return np.pi / 2 * (R - 2) if s == 'len' else R - 2
        ph = s / (R - 2)
        return (R - 2) * np.cos(ph), y0 + (R - 2) * np.sin(ph), -np.sin(ph), np.cos(ph)
    S.revolve(cx, cz, inner_prof, M.plain('#2A2C30', rough=.02, spec=0))
    # slit shutter rails
    for side_ in (-1, 1):
        tt = ts + side_ * 7.2 / R
        def rail(s, tt=tt):
            if isinstance(s, str): return np.pi / 2 * (R + .8) if s == 'len' else R + .8
            ph = s / (R + .8)
            return (R + .8) * np.cos(ph), y0 + (R + .8) * np.sin(ph), -np.sin(ph), np.cos(ph)
        S.revolve(cx, cz, rail, M.plain('#B9B6AE', spec=.5), a0=tt - 1.2 / R, a1=tt + 1.2 / R)
def telescope():
    el = .5 + .26 * PH                                                       # it slowly tilts up and down
    d = np.array([np.cos(ts) * np.cos(el), np.sin(el), np.sin(ts) * np.cos(el)])
    c0 = np.array([cx, y0 + 8, cz])
    S.tube(c0, c0 + d * 54, 4.4, M.plain('#F2F0EA', spec=.6))
    S.tube(c0 + d * 50, c0 + d * 56, 5.2, M.plain('#2A2C30', spec=.4))
    S.tube(c0 + d * 20, c0 + d * 30, 5, M.plain('#2B4A7E', spec=.5))
if MODE == 'tele': mark(telescope)
# ---- weather mast with an anemometer (a layer of its own: it spins) and a pennant (it flutters)
mx, mz = -146, 26
hub = np.array([mx, 128, mz])
if MAIN:
    S.tube((mx, 0, mz), (mx, 126, mz), 1.4, M.plain('#9AA0A6', spec=.5))
    S.tube(hub - [0, 2, 0], hub + [0, 2, 0], 1.8, M.plain('#5A6068'))
    S.tube((mx, 100, mz), (mx + 3, 100, mz), .8, M.plain('#5A6068'))
    lv = lambda u, v: {'alb': col('#F1EFE9')[None, :] * (1 - .18 * ((v % 2.2) < .6))[:, None], 'h': -.3 * ((v % 2.2) < .6), 'spec': .1}
    for lx, lz in [(-162, -14), (-142, -14), (-162, 2), (-142, 2)]:
        S.tube((lx, 0, lz), (lx, 30, lz), .9, M.plain('#E9E6DE'))
    S.box(-166, 30, -18, 28, 20, 24, {'front': lv, 'right': lv, 'top': M.plain('#F1EFE9')})
    S.box(-168, 50, -20, 32, 2, 28, M.plain('#E4E1D8'))
def rotor():
    for k in range(3):
        a = k * 2 * np.pi / 3 + PH * 2 * np.pi / 3
        e = hub + 10 * np.array([np.cos(a), 0, np.sin(a)])
        S.tube(hub, e, .5, M.plain('#5A6068'))
        def cup(s, rr=2.6):
            if isinstance(s, str): return np.pi / 2 * rr if s == 'len' else rr
            ph = s / rr
            return rr * np.cos(ph), rr * np.sin(ph), -np.sin(ph), np.cos(ph)
        S.revolve_axis(e, (np.cos(a + np.pi / 2), 0, np.sin(a + np.pi / 2)), cup, M.plain('#E8E6E0', spec=.4))
def pennant():
    red = col('#C8553D')
    def cloth(u, v):
        t = u / 22.0
        wave = 2.6 * t * np.sin(2 * np.pi * (t * 1.2 - PH))
        P = np.stack([mx + 1.5 + u, 100 - v * (1 - .55 * t) - 1.5 * t + .6 * wave, mz + wave], -1)
        Tu = nz(np.stack([np.ones_like(u), .4 * np.cos(2 * np.pi * (t * 1.2 - PH)) * .07, 2.6 * 2 * np.pi * 1.2 / 22 * t * np.cos(2 * np.pi * (t * 1.2 - PH)) + 2.6 / 22 * np.sin(2 * np.pi * (t * 1.2 - PH))], -1))
        Tv = np.broadcast_to(np.array([0, -1.0, 0]), P.shape)
        N = nz(np.cross(Tu, Tv))
        return P, N, Tu, Tv
    def mat(u, v):
        n = fbm(u * .4, v * .4, 3, 3)
        a = red[None, :] * (.9 + .15 * n[:, None])
        stripe = np.abs(v - 4.5) < .9
        a[stripe] = col('#F1EFE9')
        return {'alb': a, 'h': .05 * np.sin(v * 3), 'spec': .25}
    S.surface(cloth, (0, 22), (0, 9), mat, keep=lambda u, v: v <= 9 * (1 - u / 22 * .55) + .01)
if MODE == 'rotor': mark(rotor)
if MODE == 'flag': mark(pennant)

if MAIN:
    # ---- the radio dish on a tripod
    hub2 = np.array([136, 54, 4])
    for gx, gz in [(120, -14), (152, -10), (138, 22)]:
        S.tube((gx, 0, gz), hub2, 1.5, M.plain('#5E646C', spec=.4))
    S.tube(hub2, hub2 + [0, 8, 0], 3.5, M.plain('#7A8088', spec=.4))
    ax = nz(np.array([-.38, .52, -.76]))
    C = hub2 + [0, 10, 0]
    fl = 24.0
    def dish(s):
        if isinstance(s, str): return 30 if s == 'len' else 30
        return s, s * s / (4 * fl), np.ones_like(s), s / (2 * fl)
    S.revolve_axis(C, ax, dish, M.metal('#F2F0EB', seam=30 * np.pi / 6, along='u', spec=.5, rivets=False))
    S.tube(C, C + ax * 22, 1.6, M.plain('#5E646C'))
    for k in range(3):
        a1v = nz(np.cross(ax, [0, 1, 0])); a2v = np.cross(ax, a1v)
        t = k * 2 * np.pi / 3
        rim = C + 30 * (np.cos(t) * a1v + np.sin(t) * a2v) + ax * (900 / (4 * fl))
        S.tube(rim, C + ax * 22, .6, M.plain('#8A9098'))
    S.tube(C + ax * 21, C + ax * 25, 2.6, M.plain('#D9573F', spec=.5))
img = S.render(out_ppu=PPU // 2, only=None if MAIN else LAYER)
img.save(OUT + '.png')
json.dump({'anchor': S.anchor(PPU // 2), 'ppu': PPU // 2, 'size': img.size}, open(OUT + '.json', 'w'))
print(img.size, S.anchor(PPU // 2))
