"""Procedural materials for r3d: every material is f(u, v) -> {'alb': (N,3), 'h': (N,), 'spec', 'emis'}, u, v in world units."""
import numpy as np
from r3d import vnoise, fbm, cell, col, _hash


def _out(alb, h, spec=0.0, emis=None):
    d = {'alb': np.clip(alb, 0, 1), 'h': h, 'spec': spec}
    if emis is not None: d['emis'] = emis
    return d


def tint(c, n, k):
    """colour c varied by noise n (0..1) with strength k"""
    return c[None, :] * (1 + k * (n[:, None] - .5) * 2)


def plain(c, rough=.05, spec=.05, grime=0, seed=1, scale=1.0):
    c = col(c) if isinstance(c, str) else c
    def m(u, v):
        n = fbm(u * .35 / scale, v * .35 / scale, seed, 4)
        fine = vnoise(u * 3.1 / scale, v * 3.1 / scale, seed + 5)
        a = tint(c, n, .07) * (1 + .06 * (fine[:, None] - .5))
        if grime: a *= (1 - grime * np.exp(-np.maximum(v, 0) / 9)[:, None] * (.6 + .4 * fbm(u * .2, v * .2, seed + 9)[:, None]))
        return _out(a, rough * (fine + .5 * n), spec)
    return m


def render(c='#E8E4DA', seed=3, grime=.22):
    """painted render / plaster, a little uneven, darker and streaked near the foot"""
    c = col(c)
    def m(u, v):
        n = fbm(u * .12, v * .12, seed, 5)
        f = fbm(u * 1.6, v * 1.6, seed + 3, 3)
        streak = fbm(u * .9, v * .05, seed + 7, 3)
        a = tint(c, n, .05) * (1 - .05 * (f[:, None] - .5))
        a *= (1 - grime * np.exp(-np.maximum(v, 0) / 10)[:, None] * (.5 + .5 * streak[:, None]))
        a *= (1 - .05 * np.clip(streak - .55, 0, 1)[:, None] * 4)
        return _out(a, .12 * f + .25 * n, .04)
    return m


def ashlar(c='#E6E1D6', bh=7.0, bw=(9, 17), mortar=.45, seed=4, grime=.18, mk=.72):
    """dressed stone blocks; each course has its own block length and offset"""
    c = col(c)
    def m(u, v):
        row = np.floor(v / bh)
        w = bw[0] + (bw[1] - bw[0]) * _hash(row, row * 0 + 1, seed)
        uu = u + _hash(row, row * 0 + 3, seed) * 40
        ci = np.floor(uu / w)
        dx = np.minimum(uu - ci * w, (ci + 1) * w - uu)
        vy = v - row * bh
        dy = np.minimum(vy, bh - vy)
        d = np.minimum(dx, dy)
        bevel = np.clip(d / .9, 0, 1)
        groove = d < mortar
        bc = _hash(ci, row, seed + 2)
        chip = fbm(u * .8, v * .8, seed + 5, 3)
        tex = fbm(u * 1.3, v * 1.3, seed + 6, 3)
        a = c[None, :] * (1 + .08 * (bc[:, None] - .5) * 2) * (1 + .08 * (tex[:, None] - .5))
        a = np.where(groove[:, None], c[None, :] * mk, a)
        a *= (1 - grime * np.exp(-np.maximum(v, 0) / 9)[:, None] * (.5 + .5 * chip[:, None]))
        h = np.where(groove, -.35, .28 * bevel ** .5 + .12 * tex - .2 * np.clip(chip - .72, 0, 1) * 3)
        return _out(a, h, .05)
    return m


def brick(c='#A4533F', bh=3.4, bw=8.0, mortar=.38, mc='#CFC3AE', seed=6, grime=.15, var=.14):
    c, mcl = col(c), col(mc)
    def m(u, v):
        row = np.floor(v / bh)
        uu = u + (row % 2) * bw * .5
        ci = np.floor(uu / bw)
        dx = np.minimum(uu - ci * bw, (ci + 1) * bw - uu)
        vy = v - row * bh
        dy = np.minimum(vy, bh - vy)
        d = np.minimum(dx, dy)
        groove = d < mortar
        bc = _hash(ci, row, seed)
        b2 = _hash(ci, row, seed + 1)
        tex = fbm(u * 1.4, v * 1.4, seed + 3, 3)
        chip = fbm(u * .9, v * .9, seed + 4, 3)
        base = c[None, :] * (1 + var * (bc[:, None] - .5) * 2)
        base = np.where((b2 > .86)[:, None], base * np.array([.82, .78, .8]), base)          # a few burnt bricks
        base *= (1 + .1 * (tex[:, None] - .5))
        a = np.where(groove[:, None], mcl[None, :] * (1 + .08 * (tex[:, None] - .5)), base)
        a *= (1 - grime * np.exp(-np.maximum(v, 0) / 8)[:, None] * (.5 + .5 * chip[:, None]))
        h = np.where(groove, -.28, .1 * np.clip(d / .6, 0, 1) + .08 * tex - .25 * np.clip(chip - .75, 0, 1) * 3)
        return _out(a, h, .04)
    return m


def planks(c='#8B6A48', pw=4.0, along='v', seed=8, gap=.22, nails=True, var=.12):
    """planks running along u (along='u') or v; pw = plank width"""
    c = col(c)
    def m(u, v):
        a_, c_ = (u, v) if along == 'u' else (v, u)          # a_ along the grain, c_ across
        k = np.floor(c_ / pw)
        cc = c_ - k * pw
        d = np.minimum(cc, pw - cc)
        off = _hash(k, k, seed) * 50
        g = a_ * .35 + 2.2 * fbm(a_ * .05 + off, cc * .4, seed + 1, 3)
        grain = .5 + .5 * np.sin(g * 6 + cc * 1.7)
        knot = fbm(a_ * .2 + off, cc * .6, seed + 2, 2)
        bc = _hash(k, k + 7, seed + 3)
        a = c[None, :] * (1 + var * (bc[:, None] - .5) * 2) * (1 - .14 * grain[:, None]) * (1 - .25 * np.clip(knot - .7, 0, 1)[:, None] * 3)
        gp = d < gap
        a = np.where(gp[:, None], c[None, :] * .35, a)
        h = np.where(gp, -.3, .06 * grain + .1 * np.clip(d / .5, 0, 1))
        if nails:
            seg = 12.0
            na = a_ - np.round(a_ / seg) * seg
            nd = np.hypot(na, cc - pw / 2)
            nl = nd < .32
            a = np.where(nl[:, None], np.array([.25, .24, .22])[None, :], a)
            h = np.where(nl, .12, h)
        return _out(a, h, .06)
    return m


def shingles(c='#4E5A63', rh=3.0, tw=4.2, seed=9, var=.16, moss=0.0):
    """roof shingles / slates: rows across u, overlapping courses along v (v runs up the slope)"""
    c = col(c)
    def m(u, v):
        row = np.floor(v / rh)
        uu = u + (row % 2) * tw * .5 + _hash(row, row, seed) * 3
        ci = np.floor(uu / tw)
        dx = np.minimum(uu - ci * tw, (ci + 1) * tw - uu)
        vy = v - row * rh                 # 0 at the lower (exposed) edge
        bc = _hash(ci, row, seed + 1)
        tex = fbm(u * 1.5, v * 1.5, seed + 2, 3)
        a = c[None, :] * (1 + var * (bc[:, None] - .5) * 2) * (1 + .1 * (tex[:, None] - .5))
        a *= (.78 + .22 * np.clip(vy / (rh * .5), 0, 1))[:, None]        # shade under the course above
        gp = dx < .22
        a = np.where(gp[:, None], a * .55, a)
        if moss:
            mm = fbm(u * .25, v * .25, seed + 5, 4)
            mk = np.clip((mm - (1 - moss)) * 5, 0, 1) * (vy < rh * .6)
            a = a * (1 - mk[:, None]) + mk[:, None] * np.array([.42, .5, .22])[None, :]
        h = .45 * vy / rh + np.where(gp, -.25, 0) + .05 * tex
        return _out(a, h, .08)
    return m


def metal(c='#E2E0DA', seam=10.0, seed=10, spec=.55, rivets=True, along='u'):
    c = col(c)
    def m(u, v):
        a_ = u if along == 'u' else v
        k = np.floor(a_ / seam)
        d = np.minimum(a_ - k * seam, (k + 1) * seam - a_)
        tex = fbm(u * .3, v * .3, seed, 4)
        a = c[None, :] * (1 + .06 * (tex[:, None] - .5)) * (1 + .04 * (_hash(k, k, seed)[:, None] - .5))
        a *= (1 - .12 * np.clip(fbm(u * .15, v * .6, seed + 3, 3) - .6, 0, 1)[:, None] * 3)   # rain streaks
        h = np.where(d < .35, .35 - d, 0.0) + .02 * tex
        if rivets:
            b = v if along == 'u' else u
            rb = b - np.round(b / 3.0) * 3.0
            rd = np.hypot(np.minimum(d, 2) - .9, rb)
            h = h + np.where(rd < .3, .25 * (1 - rd / .3), 0)
        return _out(a, h, spec)
    return m


def glass(seed=11, tint_c='#5E7F8C', interior=None):
    tc = col(tint_c)
    def m(u, v):
        n = fbm(u * .1, v * .1, seed, 3)
        sky = np.clip(.5 + .04 * v, 0, 1)
        a = tc[None, :] * (.55 + .5 * sky[:, None]) * (1 + .1 * (n[:, None] - .5))
        streak = np.clip(1 - np.abs(((u * .7 + v * .9) % 14) - 4) / 1.6, 0, 1)
        a = a + .25 * streak[:, None]
        return _out(a, np.zeros(len(u)), .9)
    return m


def lit_window(c='#FFD27A', seed=12):
    c = col(c)
    def m(u, v):
        n = fbm(u * .2, v * .2, seed, 3)
        a = c[None, :] * (.75 + .3 * n[:, None])
        return _out(a * .4, np.zeros(len(u)), .3, emis=a * .75)
    return m


def decals(base, items):
    """base material plus rectangles in u, v: items = [(u0, v0, u1, v1, material, height_offset, frame_w, frame_mat)]"""
    def m(u, v):
        out = base(u, v)
        alb, h, spec = out['alb'].copy(), out['h'].copy(), np.broadcast_to(out.get('spec', 0), (len(u),)).copy()
        emis = out.get('emis'); emis = np.zeros_like(alb) if emis is None else emis.copy()
        for it in items:
            u0, v0, u1, v1, mat, hoff = it[:6]
            fw = it[6] if len(it) > 6 else 0
            fmat = it[7] if len(it) > 7 else None
            shape = it[8] if len(it) > 8 else None
            inr = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
            if shape == 'circle':
                cu, cv, rr = (u0 + u1) / 2, (v0 + v1) / 2, (u1 - u0) / 2
                inr &= np.hypot(u - cu, v - cv) <= rr
            elif shape == 'arch':
                ra = (u1 - u0) / 2; cu, cv = u0 + ra, v1 - ra
                inr &= (v <= cv) | (np.hypot(u - cu, v - cv) <= ra)
            if not inr.any(): continue
            uu, vv = u[inr], v[inr]
            if shape == 'circle':
                dd = rr - np.hypot(uu - cu, vv - cv)
            elif shape == 'arch':
                dd = np.minimum.reduce([uu - u0, u1 - uu, vv - v0, np.where(vv > cv, ra - np.hypot(uu - cu, vv - cv), v1 - vv)])
            else:
                dd = np.minimum.reduce([uu - u0, u1 - uu, vv - v0, v1 - vv])
            inner = dd >= fw
            sub = mat(uu, vv)
            se = sub.get('emis'); se = np.zeros_like(sub['alb']) if se is None else se
            ssp = np.broadcast_to(sub.get('spec', 0), (len(uu),))
            # recess shadow inside a frame: darker near the top and left edges
            if fw:
                ins = np.clip(np.minimum(v1 - fw - vv, uu - u0 - fw) / 1.4, 0, 1)
                sub_alb = sub['alb'] * (.62 + .38 * ins)[:, None]
            else:
                sub_alb = sub['alb']
            A, Hh, S, E = alb[inr], h[inr], spec[inr], emis[inr]
            A[inner] = sub_alb[inner]; Hh[inner] = sub['h'][inner] + hoff; S[inner] = ssp[inner]; E[inner] = se[inner]
            if fw and fmat is not None:
                fr = ~inner
                fm = fmat(uu[fr], vv[fr])
                A[fr] = fm['alb']; Hh[fr] = fm['h'] + .45 + .25 * np.clip(dd[fr] / max(fw, 1e-3), 0, 1); S[fr] = np.broadcast_to(fm.get('spec', 0), (fr.sum(),))
                E[fr] = 0
            alb[inr], h[inr], spec[inr], emis[inr] = A, Hh, S, E
        return _out(alb, h, spec, emis)
    return m


def window(u0, v0, w, h, glass_mat=None, frame='#F2EEE4', fw=1.1, mullions=(1, 1), lit=False, shape=None, sill=True):
    """a framed window as a decal list entry plus mullion bars"""
    fm = plain(frame, rough=.04, spec=.15)
    gm = glass_mat or (lit_window() if lit else glass())
    items = [(u0, v0, u0 + w, v0 + h, gm, -.6, fw, fm, shape)]
    mx, my = mullions if shape != 'circle' else (0, 0)
    for i in range(1, mx + 1):
        x = u0 + w * i / (mx + 1)
        items.append((x - .35, v0, x + .35, v0 + h, fm, .2))
    for i in range(1, my + 1):
        y = v0 + h * i / (my + 1)
        items.append((u0, y - .35, u0 + w, y + .35, fm, .2))
    if sill: items.append((u0 - 1.2, v0 - 1.2, u0 + w + 1.2, v0, plain('#E6E0D2', rough=.05), .7))      # sill
    return items
