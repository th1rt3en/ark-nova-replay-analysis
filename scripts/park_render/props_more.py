"""Picnic spots and flower beds for scene_props.py"""
import numpy as np
from r3d import col, fbm, vnoise, _hash, nz
import props as Pp


CAST_COPING = True

def builders(S, F, P):
    rng = np.random.default_rng(11)

    # ------------------------------------------------------------------ shared pieces
    def cloth(Wd, Dp, mat, seed=1, lift=.35, fold=False):
        """a rug lying on the grass: soft wrinkles, the edge sagging a little into the turf, one corner turned back"""
        def Pf(u, v):
            x = -Wd / 2 + u; z = -Dp / 2 + v
            edge = np.minimum.reduce([u, Wd - u, v, Dp - v])
            sag = np.clip(edge / 3.0, 0, 1)
            y = lift * sag + .55 * fbm(u * .07, v * .07, seed, 3) * sag + .18 * np.sin(u * .45 + 2 * fbm(u * .03, v * .1, seed + 2, 2)) * sag
            return np.stack([x, y, z], -1)
        F.param(S, Pf, (0, Wd), (0, Dp), mat)
        if fold:                                   # the front left corner turned back over itself
            k = 9.0
            def Pc(u, v):                          # a triangle (u + v < k) folded about the diagonal, lying on top
                w = np.minimum(v, k - u)
                x = -Wd / 2 + (k - w); z = -Dp / 2 + (k - u - w * 0) * 0 + (u * 0) + (k - (k - w)) * 0
                x = -Wd / 2 + k - v; z = -Dp / 2 + k - u
                keep = u + v <= k
                y = .9 + .25 * np.sin(u * .5) + np.where(keep, 0, -50)
                return np.stack([x, y, z], -1)
            F.param(S, Pc, (0, k), (0, k), lambda u, v: _under(mat, u, v))

    def _under(mat, u, v):
        o = mat(u, v); o = dict(o); o['alb'] = o['alb'] * .86; return o

    def basket(C, w=15, d=10, h=8, yaw_open=False):
        C = np.array(C, float)
        wk = Pp.wicker('#B98A52', seed=4)
        # walls: four sides of wicker (u along the side, v up)
        corners = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
        run = 0
        for i in range(4):
            a, b = np.array(corners[i]), np.array(corners[(i + 1) % 4]); ln = np.linalg.norm(b - a)
            def Pf(u, v, a=a, b=b, ln=ln):
                t = u / ln; p = a + (b - a) * t[:, None]
                bulge = .35 * np.sin(np.pi * t)
                n_ = np.array([(b - a)[1], -(b - a)[0]]) / ln
                return np.stack([C[0] + p[:, 0] - n_[0] * bulge, C[1] + v, C[2] + p[:, 1] - n_[1] * bulge], -1)
            F.param(S, Pf, (0, ln), (0, h), lambda u, v, r=run: wk(u + r, v))
            run += ln
        # the lid: two flaps, one opened up
        lid = Pp.wicker('#A97C48', seed=6)
        F.obox(S, C + (-w / 4, h + .5, 0), (w / 4, .5, d / 2 + .3), lambda u, v: lid(u, v))
        ang = 1.15
        F.obox(S, C + (w / 4 + np.cos(ang) * 0, h + .5 + np.sin(ang) * w / 4, 0), (w / 4, .5, d / 2 + .3), lambda u, v: lid(u, v),
               ax=((np.cos(ang), np.sin(ang), 0), (-np.sin(ang), np.cos(ang), 0), (0, 0, 1)))
        # inside: a checked napkin and a baguette poking out
        F.obox(S, C + (w / 4, h - .6, 0), (w / 4 - .4, .3, d / 2 - .5), Pp.gingham('#3C6A9A', 1.2))
        F.tube(S, C + (w / 4 - 3, h - .5, -1), C + (w / 4 + 5, h + 4.5, 1.5), 1.2, Pp.flat('#C98A46', .08, seed=5))
        # the handle, a bent cane hoop over the closed half
        hp = Pp.wicker('#8F6438', seed=7)
        def Ph(u, v):
            a = u; r = .55
            cx = C[0] - w / 4; cy = C[1] + h + 1 + np.sin(a) * 5.5; cz = C[2] + np.cos(a) * (d / 2 - .5)
            return np.stack([cx + r * np.cos(v), cy + r * np.sin(v), cz + 0 * v], -1)
        F.param(S, Ph, (0, np.pi), (0, 2 * np.pi), lambda u, v: hp(u * 3, v))
        # two leather straps
        for zz in (-d / 4, d / 4):
            F.obox(S, C + (-w / 4 - .2, h + .55, zz), (w / 4 + .05, .58, .55), Pp.flat('#6B3E24', .25, seed=9))

    def plate(C, r=3.6, c='#F2F1EC', rim='#2F5E8A'):
        C = np.array(C, float); pc = F.p(C)
        def m(u, v):
            a = np.where((u > r * .82)[:, None], col(rim)[None, :], col(c)[None, :])
            return {'alb': a * (.95 + .05 * vnoise(u * 2, v, 3)[:, None]), 'h': np.zeros(len(u)), 'spec': .55}
        S.disk(pc[0], pc[1] + .35, pc[2], r, m)
        S.cylinder(pc[0], pc[2], r, pc[1], pc[1] + .35, Pp.flat(rim, .5))

    def apple(C, c='#B5302A', r=1.4, seed=1):
        pc = F.p(C)
        def m(u, v):
            n = fbm(u * 3, v * 3, seed, 2)
            stripe = .5 + .5 * np.sin(u * 7 + 2 * n)
            a = col(c)[None, :] * (.8 + .3 * stripe[:, None]) + (col('#D9A23A') - col(c))[None, :] * np.clip(v - 1.9, 0, 1)[:, None] * .5
            return {'alb': np.clip(a, 0, 1), 'h': .02 * n, 'spec': .5}
        Pp.sphere(S, pc + (0, r * .9, 0), r, m, scale=(1, .9, 1))
        S.tube(pc + (0, r * 1.7, 0), pc + (.25, r * 2.3, 0), .14, Pp.flat('#5A3A22'))

    # ------------------------------------------------------------------ picnic spots
    def picnic_gingham():
        cloth(54, 40, Pp.gingham('#B24A40', 2.7), seed=3)
        basket((10, .9, 6))
        plate((-10, .9, -6)); plate((-2.5, .9, -9), r=3.2)
        apple((-10, 1.2, -6)); apple((-11.5, 1.2, -4.6), '#8FAE3A', 1.3, 2); apple((-19, .9, 7), '#B5302A', 1.4, 3)
        # a glass bottle of lemonade lying on its side
        F.tube(S, (-17, 1.9, -2), (-9, 1.9, 2), 1.5, lambda u, v: {'alb': np.tile(col('#CFE6B8') * .85, (len(u), 1)), 'h': np.zeros(len(u)), 'spec': .9})
        F.tube(S, (-9, 1.9, 2), (-6.5, 1.9, 3.2), .6, Pp.flat('#CFE6B8', .9))

    def picnic_tartan():
        cloth(56, 42, Pp.tartan(), seed=5, lift=.5)
        # a steel thermos and two enamel mugs
        t = F.p((9, .8, 4))
        S.cylinder(t[0], t[2], 1.9, t[1], t[1] + 5.6, Pp.iron('#8A948E'))
        S.cylinder(t[0], t[2], 2.05, t[1] + 5.6, t[1] + 7.2, Pp.flat('#2C5A3C', .3))
        S.disk(t[0], t[1] + 7.2, t[2], 2.05, Pp.flat('#2C5A3C', .3))
        for (x, z, c) in ((3, -4, '#F1F0EA'), (14.5, -3, '#2C5A8A')):
            m = F.p((x, .8, z))
            S.cylinder(m[0], m[2], 1.8, m[1], m[1] + 3.4, Pp.flat(c, .45))
            S.cylinder(m[0], m[2], 1.55, m[1] + 1, m[1] + 3.4, Pp.flat('#3A2416', .3), inside=True)
            S.disk(m[0], m[1] + 3.0, m[2], 1.55, Pp.flat('#4A2C18', .6))
            S.tube(m + (1.8, 2.6, 0), m + (2.9, 1.7, 0), .35, Pp.flat(c, .45))
        # an open book face down and a folded newspaper
        F.obox(S, (-12, 1.3, 5), (7, .5, 4.8), {'*': Pp.flat('#EDEAE0', .05), 'top': Pp.flat('#8A3A2E', .2)}, ax=((np.cos(.25), .12, np.sin(.25)), (0, 1, 0), (-np.sin(.25), 0, np.cos(.25))))
        F.obox(S, (-14, .9, -8), (6, .25, 4), lambda u, v: {'alb': np.tile(col('#E6E3DA'), (len(u), 1)) * (1 - .25 * ((np.mod(v, .9) < .25) & (u > 1) & (u < 10)))[:, None], 'h': np.zeros(len(u)), 'spec': .02})
        apple((-1, 1.2, 9), '#B5302A', 1.5, 4); apple((1.6, 1.2, 9.6), '#C64A2C', 1.4, 5)

    def picnic_table():
        """a timber picnic table with its two benches joined by the frame, a basket on top"""
        wood = Pp.hardwood('#8E7056', seed=61, silver=.45, cracks=.8)
        end = Pp.endgrain('#9C7E60', 62)
        Lt, Ht = 46.0, 13.5
        for i in range(4):                                      # table top boards
            F.obox(S, (0, Ht, -6 + i * 4), (Lt / 2, .7, 1.85), {'*': wood, 'right': end, 'left': end})
        for z in (-15.5, 15.5):                                 # benches
            for j in range(2):
                F.obox(S, (0, 8, z - 1.9 + j * 3.8), (Lt / 2, .6, 1.75), {'*': wood, 'right': end, 'left': end})
        for x in (-Lt / 2 + 6, Lt / 2 - 6):                     # A-frames
            for sg in (-1, 1):
                F.tube(S, (x, 0, sg * 11), (x, Ht - .6, sg * 2), .9, wood)
            F.obox(S, (x, 7.2, 0), (.9, .7, 17.5), wood)
            F.obox(S, (x, Ht - 1.4, 0), (.9, .6, 8), wood)
        basket((6, Ht + .7, 0), 13, 9, 7)
        plate((-10, Ht + .7, -4)); apple((-10, Ht + 1, -4)); apple((-15, Ht + .7, 3), '#8FAE3A', 1.3, 6)

    def picnic_mat():
        """a round woven seagrass mat, two cushions, a low tray with watermelon"""
        R = 24
        def mat(u, v):                                          # u = radius, v = arc
            ring = .5 + .5 * np.sin(u * 2.6)
            ang = v / np.maximum(u, .5)
            twist = .5 + .5 * np.sin(ang * np.maximum(u, 1) * 2.4 + u * 3)
            n = fbm(u * .6, v * .3, 8, 2)
            a = col('#C2A26A')[None, :] * (.72 + .22 * ring[:, None] + .1 * twist[:, None]) * (.9 + .2 * n[:, None])
            band = (np.abs(u - 15) < 1.1) | (np.abs(u - 21.5) < .7)
            a = np.where(band[:, None], col('#7A4E2E')[None, :] * (.85 + .3 * twist[:, None]), a)
            return {'alb': np.clip(a, 0, 1), 'h': .3 * ring + .2 * twist, 'spec': .04}
        S.disk(0, .5, 0, R, mat)
        S.cylinder(0, 0, R, 0, .5, Pp.flat('#A88654', .05))
        for (x, z, c, sd) in ((-11, 9, '#3E6E6A', 1), (12, 11, '#A8532E', 2)):            # floor cushions: woven cotton, a piped seam, a button
            def cm(u, v, c=c, sd=sd):
                w_ = .5 + .5 * np.sin(u * 14) * np.sin(v * 14)
                n = fbm(u * 1.2, v * 1.2, sd, 3)
                seam = np.abs(v - np.pi / 2) < .06
                btn = v < .16
                a = col(c)[None, :] * (.86 + .1 * w_[:, None] + .1 * n[:, None])
                a = np.where(seam[:, None], a * .7, a); a = np.where(btn[:, None], a * .55, a)
                return {'alb': np.clip(a, 0, 1), 'h': .05 * w_ - .5 * btn + .3 * seam, 'spec': .03}
            pc = F.p((x, 2.3, z))
            def Pcu(u, v, pc=pc):
                r = 5.4 * (1 + .05 * np.cos(4 * u))
                yy = 2.0 * np.cos(v) * (1 - .25 * np.exp(-(v / .45) ** 2))
                return np.stack([pc[0] + r * np.sin(v) * np.cos(u) * 1.15, pc[1] + yy, pc[2] + r * np.sin(v) * np.sin(u)], -1)
            S.param(Pcu, (0, 2 * np.pi), (0, np.pi), cm)
        tr = F.p((2, .5, -3))                                                               # timber tray
        F.obox(S, (2, 1.3, -3), (10.5, .8, 6.5), Pp.hardwood('#8A5E3A', seed=63, silver=.1, cracks=.2))
        for k in range(3):                                                                  # watermelon slices
            x0 = -4.5 + k * 6.6
            def Pw(u, v, x0=x0):
                a = u; r = v
                return np.stack([x0 + r * np.cos(a), np.full_like(u, 2.25), -4.5 + r * np.sin(a)], -1)
            def wm(u, v):
                rr = v
                a = np.where((rr > 3.25)[:, None], col('#3E7A32')[None, :], np.where((rr > 2.75)[:, None], col('#E4EBCB')[None, :], col('#D8384A')[None, :] * (.9 + .15 * vnoise(u * 5, v * 3, k)[:, None])))
                seed_ = (vnoise(u * 9, v * 3, k) > .88) & (rr < 2.3) & (rr > 1.1)
                a = np.where(seed_[:, None], col('#221A16')[None, :], a)
                return {'alb': a, 'h': np.zeros(len(u)), 'spec': .35}
            F.param(S, Pw, (0, np.pi), (0, 3.6), wm)
            F.param(S, lambda u, v, x0=x0: np.stack([x0 + 3.6 * np.cos(u), 2.25 - v, -4.5 + 3.6 * np.sin(u)], -1), (0, np.pi), (0, .7), Pp.flat('#3E7A32', .3))
        # a glass jug of lemonade
        j = F.p((15, .5, -8))
        S.cylinder(j[0], j[2], 2.3, j[1], j[1] + 7, lambda u, v: {'alb': np.tile(np.where(v < 5.5, 1, 0)[:, None], (1, 3)) * col('#E9D86A') + np.tile(np.where(v < 5.5, 0, 1)[:, None], (1, 3)) * col('#D6E6E2'), 'h': np.zeros(len(u)), 'spec': .9})

    # ------------------------------------------------------------------ flower beds
    def foliage_mound(R, h, c, seed, cx=0, cz=0, y0=0, size=1.0, squash=1.0, soft=0.0):
        def Pf(u, v):                                          # u = angle, v = 0..1 radius
            rr = R * v
            bump = .9 * fbm(rr * np.cos(u) * .25 + seed, rr * np.sin(u) * .25, seed, 3)
            y = y0 + h * np.sqrt(np.clip(1 - v ** 2, 0, 1)) + bump * (1 - v ** 3) * 1.6
            return np.stack([cx + rr * np.cos(u), y, cz + rr * np.sin(u) * squash], -1)
        lv = Pp.leaves(c, seed, size, soft=soft)
        F.param(S, lambda u, v: Pf(u / R, v / R), (0, 2 * np.pi * R), (0, R), lv)      # real-size surface coordinates
        return Pf

    def surface_points(Pf, n, rmax=.92, seed=0):
        r = np.random.default_rng(seed)
        u = r.uniform(0, 2 * np.pi, n); v = np.sqrt(r.uniform(0, rmax ** 2, n))
        return Pf(u, v), r

    def bed_ring():
        """a round raised bed edged with dressed sandstone blocks, a dome of mixed summer flowers"""
        R = 20
        n = 14
        for i in range(n):                                     # the ring of blocks, each a little turned
            a = 2 * np.pi * i / n
            c = (R * np.cos(a), 2.4, R * np.sin(a) * .95)
            F.obox(S, c, (4.3, 2.4, 2.1), Pp.sandstone('#C3A27A', seed=70 + i),
                   ax=((-np.sin(a), 0, np.cos(a)), (0, 1, 0), (np.cos(a), 0, np.sin(a))))
        S.disk(0, 4.0, 0, R - 2, Pp.soil(71))
        Pf = foliage_mound(R - 2.4, 4.5, '#4C7A34', 72, y0=4.2, size=.9)
        pts, r = surface_points(Pf, 120, seed=3)
        cols = ['#D23A3A', '#F2C230', '#E77AA6', '#F5F4F0', '#D23A3A', '#F09A2C', '#9C5BC4']
        for k, p in enumerate(pts):
            c = cols[k % len(cols)]
            Pp.flower(S, p + (0, .6, 0), r.uniform(1.0, 1.5), c, '#E0A622' if c != '#F2C230' else '#9A5A1A', n=5 if k % 3 else 8, seed=k)


    def bed_ring2():
        """a round bed in a continuous coping of curved dressed sandstone: rounded top, fine joints; drifts of planting"""
        R, Wc, Hc = 20.5, 4.2, 4.6                       # radius to the coping's centre, its width and height
        nseg = 11
        rr = np.random.default_rng(21)
        segs = [(2 * np.pi * k / nseg, 2 * np.pi * (k + 1) / nseg, rr.uniform(-.25, .25), rr.uniform(.92, 1.08)) for k in range(nseg)]
        def coping_mat(seg_i, tone):
            st = Pp.sandstone('#CDB491', seed=200 + seg_i, stain=.25, footk=0.0)
            def m(u, v):
                o = st(u, v); o = dict(o); o['alb'] = np.clip(o['alb'] * tone, 0, 1); return o
            return m
        for k, (a0, a1, dh, tone) in enumerate(segs):
            gap = .045                                    # joint, a sliver of mortar shows between the stones
            def Pf(u, v, a0=a0 + gap / 2, a1=a1 - gap / 2, dh=dh):
                # u: 0..1 along the segment, v: 0..1 round the profile (outer face up, over the rounded top, down the inner face)
                a = a0 + (a1 - a0) * u
                h = Hc + dh
                t = v * 3.0
                r_ = np.where(t < 1, R + Wc / 2, np.where(t < 2, R + Wc / 2 * np.cos((t - 1) * np.pi), R - Wc / 2))
                y_ = np.where(t < 1, h * .78 * t, np.where(t < 2, h * .78 + h * .22 * np.sin((t - 1) * np.pi), h * .78 * (3 - t)))
                # chamfer the ends of each stone a little
                e = np.minimum(u, 1 - u) * (a1 - a0) * R
                y_ = y_ - np.clip(.5 - e, 0, .5) * 1.2 * (y_ > h * .7)
                return np.stack([r_ * np.cos(a), y_, r_ * np.sin(a) * .97], -1)
            mat = coping_mat(k, tone)
            L_ = (a1 - a0) * R
            F.param(S, lambda u, v, Pf=Pf, L_=L_: Pf(u / L_, v / 9), (0, L_), (0, 9), mat, cast=CAST_COPING)     # real-size surface coordinates (the bump step is in them)
        # the mortar bed under the joints
        S.cylinder(0, 0, R - Wc / 2 + .05, 0, Hc - .8, Pp.flat('#A39682', .05, seed=230), inside=True)   # mortar behind the joints, seen only through them
        # soil and the planting, in drifts
        S.disk(0, Hc - .9, 0, R - Wc / 2 + .2, Pp.soil(231))
        base = Hc - .7
        Pf_c = foliage_mound(R - 10.5, 3.4, '#5A8A3C', 232, y0=base, size=.9, soft=.7)
        lv2 = Pp.leaves('#6A9A46', 233, .7, var=.12, soft=.8)
        S.disk(0, base + .2, 0, R - Wc / 2, Pp.leaves('#4E7A34', 234, .8, var=.12, soft=.8))     # low ground cover between the drifts
        # outer ring of low alyssum mounds spilling onto the coping: froths of tiny florets
        for k in range(24):
            a = 2 * np.pi * k / 24 + rr.uniform(-.08, .08)
            c = np.array([(R - 2.6) * np.cos(a), Hc + .2, (R - 2.6) * np.sin(a) * .97])
            Pp.sphere(S, F.p(c), 2.2, lv2, scale=(1.1, .42, 1.1))
            for j in range(34):
                d = rr.normal(0, 1, 3); d[1] = abs(d[1]) * .6 + .25; d /= np.linalg.norm(d)
                q = c + d * np.array([2.3, .95, 2.3]) * rr.uniform(.75, 1.0)
                Pp.sphere(S, F.p(q), .27, Pp.flat('#F4F3EE' if j % 6 else '#E6DAF0', .05, seed=k * 34 + j))
        # a band of marigolds
        for k in range(16):
            a = 2 * np.pi * (k + .5) / 16 + rr.uniform(-.1, .1)
            c = np.array([(R - 8.2) * np.cos(a), base + 3.1, (R - 8.2) * np.sin(a) * .97])
            Pp.sphere(S, F.p(c - (0, 1.3, 0)), 3.0, lv2, scale=(1, .42, 1))
            for j in range(3):
                q = c + (rr.normal(0, .9), rr.uniform(.2, .8), rr.normal(0, .9))
                col_ = ['#F0A020', '#E8841C', '#F4C430'][(k + j) % 3]
                Pp.flower(S, F.p(q), rr.uniform(1.0, 1.25), col_, '#B5651A', n=14, seed=300 + k * 3 + j)
                Pp.sphere(S, F.p(q) + (0, .35, 0), .55, Pp.flat(col_, .1, seed=k), scale=(1, .6, 1))
        # red salvia spikes in the middle
        for k in range(30):
            a = rr.uniform(0, 2 * np.pi); d = np.sqrt(rr.uniform(0, 1)) * 7.0
            b = np.array([d * np.cos(a), base + 3.0, d * np.sin(a)])
            top = b + (rr.normal(0, .5), rr.uniform(4.0, 5.6), rr.normal(0, .5))
            mid = b + (top - b) * .4
            F.tube(S, b, mid, .12, Pp.flat('#5E7E3E', .1), caps=False)
            def spike(u, v, s_=k):
                bud = vnoise(u * 5, v * 6, s_)
                a_ = col('#B8262C')[None, :] * (.6 + .6 * bud[:, None])
                return {'alb': np.clip(a_, 0, 1), 'h': .6 * bud, 'spec': .08}
            F.tube(S, mid, top, .27, spike)

    def bed_planter():
        """a square raised planter of weathered sleepers, lavender spikes over grey-green foliage"""
        Wb = 34
        wood = Pp.hardwood('#7E6A54', seed=80, silver=.5, cracks=.9)
        end = Pp.endgrain('#8E7458', 81)
        for row in range(2):
            y = 1.6 + row * 3.2
            F.obox(S, (0, y, -Wb / 2), (Wb / 2 + 2, 1.6, 2), {'*': wood, 'right': end, 'left': end})
            F.obox(S, (0, y, Wb / 2), (Wb / 2 + 2, 1.6, 2), {'*': wood, 'right': end, 'left': end})
            F.obox(S, (-Wb / 2, y, 0), (2, 1.6, Wb / 2 - 2), {'*': wood, 'front': end, 'back': end})
            F.obox(S, (Wb / 2, y, 0), (2, 1.6, Wb / 2 - 2), {'*': wood, 'front': end, 'back': end})
        F.obox(S, (0, 6.2, 0), (Wb / 2 - 1.9, .1, Wb / 2 - 1.9), Pp.mulch(82))
        r = np.random.default_rng(5)
        clumps = [(x, z) for x in (-9, 0, 9) for z in (-9, 0, 9)]
        for i, (x, z) in enumerate(clumps):
            x += r.uniform(-1.5, 1.5); z += r.uniform(-1.5, 1.5)
            foliage_mound(6.2, 3.2, '#7E9474', 83 + i, cx=x, cz=z, y0=6.0, size=.55)
            for k in range(22):                                 # flower spikes: a thin stem, a short spike of tiny buds
                a = r.uniform(0, 2 * np.pi); d = r.uniform(0, 4.8)
                b = np.array([x + d * np.cos(a), 8.0, z + d * np.sin(a)])
                lean = np.array([np.cos(a), 0, np.sin(a)]) * r.uniform(.4, 1.6)
                top = b + (0, r.uniform(5.0, 7.0), 0) + lean
                mid = b + (top - b) * .58
                F.tube(S, b, mid, .09, Pp.flat('#8A9A72', .1), caps=False)
                def spike(u, v, s_=k):
                    bud = vnoise(u * 5, v * 6, s_)
                    a_ = col('#8B74C4')[None, :] * (.6 + .6 * bud[:, None])
                    a_ = a_ + (col('#B9A6E0') - col('#8B74C4'))[None, :] * np.clip(bud - .7, 0, 1)[:, None] * 2
                    return {'alb': np.clip(a_, 0, 1), 'h': .6 * bud, 'spec': .06}
                F.tube(S, mid, top, .32, spike)

    def bed_native():
        """no edging: a low mound of bark mulch with kangaroo paw, everlasting daisies, a grass tussock and two boulders"""
        def Pm(u, v):
            rr = 22 * v
            return np.stack([rr * np.cos(u), 2.2 * np.sqrt(np.clip(1 - v ** 2, 0, 1)) + .3, rr * np.sin(u) * .8], -1)
        mu = Pp.mulch(90)
        F.param(S, Pm, (0, 2 * np.pi), (0, 1), lambda u, v: mu(u * 22 * v, v * 22))
        for (x, z, rr, sd) in ((-14, 4, 4.5, 91), (13, -6, 3.2, 92)):                    # boulders
            Pp.sphere(S, F.p((x, .6, z)), rr, Pp.sandstone('#9C9284', seed=sd, strata=False), scale=(1.3, .62, 1.05))
        r = np.random.default_rng(9)
        for (x, z) in ((-4, -2), (6, 4), (-10, -7)):                                    # kangaroo paw clumps
            for k in range(14):                                                         # long strappy leaves, arching out
                a = r.uniform(0, 2 * np.pi); ln = r.uniform(6, 10)
                mid = (x + 1.6 * np.cos(a), 2 + ln * .7, z + 1.2 * np.sin(a))
                tip = (x + 3.6 * np.cos(a), 2 + ln * .8, z + 2.7 * np.sin(a))
                F.tube(S, (x, 1.8, z), mid, .32, Pp.flat('#4F6E44', .12), caps=False)
                F.tube(S, mid, tip, .22, Pp.flat('#5E7E4E', .12))
            for k in range(6):                                                          # flower stems and their claws
                a = r.uniform(0, 2 * np.pi); d = r.uniform(0, 1.6)
                base = np.array([x + d * np.cos(a), 2, z + d * np.sin(a)])
                top = base + (r.uniform(-1.5, 1.5), r.uniform(13, 17), r.uniform(-1, 1))
                F.tube(S, base, top, .17, Pp.flat('#6E2A24', .08), caps=False)
                for jj in range(6):
                    ang = (jj / 5 - .5) * 2.2 + r.uniform(-.2, .2)
                    b2 = top + (0, -.4 * abs(ang), 0)
                    tp = b2 + (2.6 * np.sin(ang), 1.6 + .8 * np.cos(ang), r.uniform(-.5, .5))
                    fz = lambda u, v, s_=jj: {'alb': np.clip(col('#C9342C')[None, :] * (.8 + .35 * vnoise(u * 8, v * 8, s_)[:, None]) + (col('#E2C24A') - col('#C9342C'))[None, :] * np.clip((v - 2.2) * 1.5, 0, 1)[:, None], 0, 1), 'h': .4 * vnoise(u * 8, v * 8, s_), 'spec': .04}
                    F.tube(S, b2, tp, .3, fz)
        Pf = foliage_mound(6, 1.6, '#6E8A56', 93, cx=8, cz=-12, y0=1.5, size=.6)        # everlastings in a low mat
        pts, rr_ = surface_points(Pf, 26, seed=7)
        for k, p in enumerate(pts):
            Pp.flower(S, p + (0, .6, 0), 1.25, '#F3B3C6' if k % 2 else '#F6F4EE', '#E2A82A', n=12, seed=k + 40)
        Pf = foliage_mound(5, 1.6, '#6E8A56', 94, cx=-15, cz=-6, y0=1.0, size=.6)
        pts, rr_ = surface_points(Pf, 18, seed=8)
        for k, p in enumerate(pts):
            Pp.flower(S, p + (0, .6, 0), 1.2, '#F2D23A', '#B07A1A', n=12, seed=k + 70)
        for k in range(40):                                                             # a tussock of fine grass
            a = r.uniform(0, 2 * np.pi)
            F.tube(S, (14, 2, 8), (14 + 5 * np.cos(a) * r.uniform(.4, 1), r.uniform(5, 9), 8 + 4 * np.sin(a) * r.uniform(.4, 1)), .18, Pp.flat('#A7A66A', .05), caps=False)

    def bed_barrel():
        """half an oak wine barrel, iron hoops, red geraniums spilling over with trailing ivy"""
        R0, R1, Hb = 13.5, 14.8, 10.5
        def prof(s):
            if isinstance(s, str): return Hb if s == 'len' else R1
            t = s / Hb
            return R0 + (R1 - R0) * np.sin(t * np.pi / 2), s, np.full_like(s, (R1 - R0) * np.pi / 2 / Hb), np.ones_like(s)
        st = Pp.hardwood('#6E5038', seed=100, silver=.3, cracks=.5)
        def staves(u, v):
            k = np.floor(u / 3.4); o = st(v * 3 + k * 17, u - k * 3.4)
            gap = (u - k * 3.4) < .16
            o = dict(o); o['alb'] = np.where(gap[:, None], o['alb'] * .35, o['alb']); return o
        p0 = F.p((0, 0, 0))
        S.revolve(p0[0], p0[2], prof, staves)
        for y in (2.2, 8.6):
            def hprof(s, y=y):
                if isinstance(s, str): return 1.4 if s == 'len' else R1 + .3
                t = (y + s) / Hb
                return R0 + (R1 - R0) * np.sin(t * np.pi / 2) + .25, y + s, np.zeros_like(s), np.ones_like(s)
            S.revolve(p0[0], p0[2], hprof, Pp.iron('#3A3632'))
        S.disk(p0[0], Hb - .6, p0[2], R1 - .6, Pp.soil(101))
        S.cylinder(p0[0], p0[2], R1 - .1, Hb - .8, Hb, Pp.endgrain('#8E6A4A', 102))
        S.disk(p0[0], Hb, p0[2], R1, Pp.endgrain('#8E6A4A', 102), r0=R1 - 1.0)
        Pf = foliage_mound(R1 + .8, 3.6, '#3A6228', 103, y0=Hb - 1.0, size=1.25)     # spills a little over the rim
        pts, r = surface_points(Pf, 24, rmax=.86, seed=11)
        for k, p in enumerate(pts):                                                     # geranium heads: loose balls of small florets
            hc = col('#C8262F') if k % 5 else col('#DE4C7A')
            for j in range(26):
                d = r.normal(0, 1, 3); d /= np.linalg.norm(d); d[1] = abs(d[1]) * .8
                q = p + (0, .9, 0) + d * 1.3 * r.uniform(.7, 1)
                cc = hc * r.uniform(.8, 1.12)
                Pp.sphere(S, q, .38, Pp.flat('#%02x%02x%02x' % tuple(int(255 * min(1, x)) for x in cc), .12, seed=k * 30 + j))

    return {'picnic_gingham': picnic_gingham, 'picnic_tartan': picnic_tartan, 'picnic_table': picnic_table, 'picnic_mat': picnic_mat,
            'bed_ring': bed_ring, 'bed_ring2': bed_ring2, 'bed_planter': bed_planter, 'bed_native': bed_native, 'bed_barrel': bed_barrel}
