"""A small software renderer for the park's attraction sprites.

Every part is a parametric surface sampled densely; samples are projected with the park's oblique view, z-buffered into
G-buffers (albedo, normal, position, specular, emission), shadow-mapped from the sun and shaded once at the end with
ambient occlusion and a crisp ink edge. Materials are procedural (u, v in world units on the surface) and return albedo,
a height map (turned into a bumped normal), specular strength and emission.

World: x right, y up, z away from the viewer. Screen (units): sx = x + OX*z, sy = -y + OY*z.
"""
import numpy as np
from scipy import ndimage
from PIL import Image

OX, OY = -.10, -.22          # the arcade hall: seen from the front, a little from above and from the left
L = np.array([-.34, .80, -.50]); L /= np.linalg.norm(L)          # the ceiling spots: above, in front, a little left          # toward the sun: upper left, a little in front
VIEW = np.array([-OX, OY, 1.0])                                    # depth = p . VIEW (smaller = nearer)
SUN = np.array([1.0, .90, .92]) * .62
SKY = np.array([.50, .36, .74]) * .40
BOUNCE = np.array([.62, .24, .70]) * .22


def nz(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-9)


# ---------------------------------------------------------------- noise
def _hash(ix, iy, seed):
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFF) / float(0xFFFFFF)


def vnoise(x, y, seed=0):
    xi, yi = np.floor(x), np.floor(y)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash(xi, yi, seed), _hash(xi + 1, yi, seed)
    c, d = _hash(xi, yi + 1, seed), _hash(xi + 1, yi + 1, seed)
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(x, y, seed=0, oct=4, lac=2.0, gain=.5):
    s, a, f, n = 0, 1, 1, 0
    for i in range(oct):
        s += a * vnoise(x * f, y * f, seed + i * 17)
        n += a; a *= gain; f *= lac
    return s / n


def cell(x, y, seed=0):
    """value per integer cell"""
    return _hash(np.floor(x), np.floor(y), seed)


def col(hexs):
    h = hexs.lstrip('#')
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


# ---------------------------------------------------------------- scene
class Scene:
    def __init__(self, x0, x1, y0, y1, ppu=8, zrange=(-120, 160)):
        """screen bounds in units: sx in x0..x1, sy in y0..y1 (sy down)"""
        self.x0, self.y0, self.ppu = x0, y0, ppu
        self.W, self.H = int(round((x1 - x0) * ppu)), int(round((y1 - y0) * ppu))
        W, H = self.W, self.H
        self.zb = np.full(H * W, np.inf, np.float32)
        self.alb = np.zeros((H * W, 3), np.float32)
        self.nrm = np.zeros((H * W, 3), np.float32)
        self.pos = np.zeros((H * W, 3), np.float32)
        self.spec = np.zeros(H * W, np.float32)
        self.emis = np.zeros((H * W, 3), np.float32)
        self.kind = np.zeros(H * W, np.uint8)            # 0 empty, 1 object, 2 ground
        self.part = np.zeros(H * W, np.int32)            # part id (for the ink edges)
        self.pid = 0
        # the shadow map, in a light space that covers the scene
        up = np.array([0, 1.0, 0])
        self.e1 = nz(np.cross(L, up)); self.e2 = np.cross(self.e1, L)
        sxr, syr = (x0 - 40, x1 + 40), (-(y1 + 40), -(y0 - 60))
        cs = np.array([[x, y, z] for x in (sxr[0] - 160, sxr[1] + 160) for y in (-10, 1000) for z in zrange])
        a, b = cs @ self.e1, cs @ self.e2
        self.sres = ppu * .9
        self.sa0, self.sb0 = a.min(), b.min()
        self.SW, self.SH = int((a.max() - a.min()) * self.sres) + 2, int((b.max() - b.min()) * self.sres) + 2
        self.smap = np.full(self.SW * self.SH, np.inf, np.float32)

    # project world points to pixel indices
    def proj(self, P):
        sx = (P[:, 0] + OX * P[:, 2] - self.x0) * self.ppu
        sy = (-P[:, 1] + OY * P[:, 2] - self.y0) * self.ppu
        return sx, sy

    def splat(self, P, N, alb, spec, emis, kind=1, visible=True, cast=True):
        P = P.astype(np.float32)
        if cast:
            a = ((P @ self.e1 - self.sa0) * self.sres).astype(np.int64)
            b = ((P @ self.e2 - self.sb0) * self.sres).astype(np.int64)
            ok = (a >= 0) & (a < self.SW) & (b >= 0) & (b < self.SH)
            ld = -(P[ok] @ L)
            idx = b[ok] * self.SW + a[ok]
            o = np.lexsort((ld, idx)); idx, ld = idx[o], ld[o]          # by texel, nearest first
            first = np.ones(len(idx), bool); first[1:] = idx[1:] != idx[:-1]
            u, m = idx[first], ld[first].astype(np.float32)
            self.smap[u] = np.minimum(self.smap[u], m)
        if not visible:
            return
        sx, sy = self.proj(P)
        ix, iy = sx.astype(np.int64), sy.astype(np.int64)
        ok = (ix >= 0) & (ix < self.W) & (iy >= 0) & (iy < self.H)
        idx = (iy * self.W + ix)[ok]
        d = (P[ok] @ VIEW).astype(np.float32)
        keep = d < self.zb[idx]
        idx, d = idx[keep], d[keep]
        sel = np.nonzero(ok)[0][keep]
        o = np.argsort(-d)
        idx, d, sel = idx[o], d[o], sel[o]
        self.zb[idx] = d
        self.alb[idx] = alb[sel]; self.nrm[idx] = N[sel]; self.pos[idx] = P[sel]; self.spec[idx] = spec[sel]; self.emis[idx] = emis[sel]
        self.kind[idx] = kind; self.part[idx] = self.pid

    # ------------------------------------------------------------ surfaces
    def surface(self, fpos, u_rng, v_rng, mat, kind=1, visible=True, cast=True, step=None, flip=False, keep=None):
        """fpos(u, v) -> (P, N, Tu, Tv); u, v in world units along the surface"""
        self.pid += 1
        su, sv = (step if isinstance(step, tuple) else ((step or 1.0), (step or 1.0)))
        if not isinstance(step, tuple) and step is None: su = sv = 1.0
        base = .42 / self.ppu if visible else .6 / self.sres            # shadow casters only need a coarse grid
        if not isinstance(step, tuple) and step is not None: base = step
        us = np.arange(u_rng[0], u_rng[1] + 1e-6, base * su)
        vs = np.arange(v_rng[0], v_rng[1] + 1e-6, base * sv)
        rows = max(1, int(2_000_000 / max(1, len(us))))
        for r0 in range(0, len(vs), rows):
            U, V = np.meshgrid(us, vs[r0:r0 + rows])
            U, V = U.ravel(), V.ravel()
            if keep is not None:
                k = keep(U, V); U, V = U[k], V[k]
                if not len(U): continue
            P, N, Tu, Tv = fpos(U, V)
            if flip: N = -N
            if not visible:
                self.splat(P, N, None, None, None, visible=False, cast=cast); continue
            m = mat(U, V)
            e = .12
            hu = mat(U + e, V)['h']; hv = mat(U, V + e)['h']
            du, dv = (hu - m['h']) / e, (hv - m['h']) / e
            Nb = nz(N - du[:, None] * Tu - dv[:, None] * Tv)
            emis = m.get('emis'); emis = np.zeros_like(m['alb']) if emis is None else emis
            spec = m.get('spec'); spec = np.zeros(len(U)) if spec is None else np.broadcast_to(spec, (len(U),))
            self.splat(P, Nb, m['alb'], spec, emis, kind=kind, visible=True, cast=cast)

    def quad(self, O, U, V, mat, **kw):
        """a flat face from corner O spanned by vectors U, V (normal = U x V)"""
        O, U, V = np.array(O, float), np.array(U, float), np.array(V, float)
        lu, lv = np.linalg.norm(U), np.linalg.norm(V)
        Ue, Ve = U / lu, V / lv
        N = nz(np.cross(Ue, Ve))

        def fpos(u, v):
            P = O + u[:, None] * Ue + v[:, None] * Ve
            n = len(u)
            return P, np.broadcast_to(N, (n, 3)).copy(), np.broadcast_to(Ue, (n, 3)), np.broadcast_to(Ve, (n, 3))
        self.surface(fpos, (0, lu), (0, lv), mat, **kw)

    def box(self, x, y, z, w, h, d, mats, hidden=True, **kw):
        """x, y, z = left, bottom, front; mats: dict front/right/top/left/back/bottom (or one material)"""
        M = (lambda k: mats.get(k) or mats.get('*')) if isinstance(mats, dict) else (lambda k: mats)
        self.quad((x, y, z), (w, 0, 0), (0, h, 0), M('front'), flip=True, **kw)                     # normal -z
        self.quad((x + w, y, z), (0, 0, d), (0, h, 0), M('right'), flip=True, **kw)                 # normal +x
        self.quad((x, y + h, z), (w, 0, 0), (0, 0, d), M('top'), flip=True, **kw)                   # normal +y
        if hidden:
            for O, U, V in [((x, y, z + d), (w, 0, 0), (0, h, 0)), ((x, y, z), (0, 0, d), (0, h, 0)), ((x, y, z), (w, 0, 0), (0, 0, d))]:
                self.quad(O, U, V, None, visible=False)

    def cylinder(self, cx, cz, r, y0, y1, mat, a0=0, a1=2 * np.pi, inside=False, **kw):
        def fpos(u, v):
            t = u / r
            c, s = np.cos(t), np.sin(t)
            P = np.stack([cx + r * c, v, cz + r * s], -1)
            N = np.stack([c, np.zeros_like(c), s], -1)
            Tu = np.stack([-s, np.zeros_like(s), c], -1)
            Tv = np.broadcast_to(np.array([0, 1.0, 0]), P.shape)
            return P, (-N if inside else N), Tu, Tv
        self.surface(fpos, (a0 * r, a1 * r), (y0, y1), mat, **kw)

    def disk(self, cx, y, cz, r, mat, r0=0, up=True, **kw):
        def fpos(u, v):          # u = radius, v = arc at the rim
            t = v / r
            P = np.stack([cx + u * np.cos(t), np.full_like(u, y), cz + u * np.sin(t)], -1)
            n = len(u)
            N = np.broadcast_to(np.array([0, 1.0 if up else -1.0, 0]), (n, 3))
            Tu = np.stack([np.cos(t), np.zeros_like(t), np.sin(t)], -1)
            Tv = np.stack([-np.sin(t), np.zeros_like(t), np.cos(t)], -1)
            return P, N, Tu, Tv
        self.surface(fpos, (r0, r), (0, 2 * np.pi * r), mat, **kw)

    def revolve(self, cx, cz, prof, mat, a0=0, a1=2 * np.pi, **kw):
        """surface of revolution; prof(s) -> (radius, y, dr/ds, dy/ds) for arc length s in 0..S; u = angle*Rmax"""
        S, Rm = prof('len'), prof('rmax')

        def fpos(u, v):
            t = u / Rm
            r, y, dr, dy = prof(v)
            c, s = np.cos(t), np.sin(t)
            P = np.stack([cx + r * c, y, cz + r * s], -1)
            Tv = nz(np.stack([dr * c, dy, dr * s], -1))
            Tu = np.stack([-s, np.zeros_like(s), c], -1)
            N = nz(np.cross(Tv, Tu))
            return P, N, Tu, Tv
        self.surface(fpos, (a0 * Rm, a1 * Rm), (0, S), mat, **kw)

    def revolve_axis(self, C, axis, prof, mat, a0=0, a1=2 * np.pi, ref=None, **kw):
        """surface of revolution around an arbitrary axis through C; prof(s) -> (r, y along axis, dr, dy)"""
        C = np.array(C, float); ax = np.array(axis, float); ax /= np.linalg.norm(ax)
        ref = np.array(ref if ref is not None else ([0, 0, -1.0] if abs(ax[2]) < .9 else [1.0, 0, 0]))
        a1v = nz(ref - (ref @ ax) * ax); a2v = np.cross(ax, a1v)
        S, Rm = prof('len'), prof('rmax')

        def fpos(u, v):
            t = u / Rm
            r, y, dr, dy = prof(v)
            c, s = np.cos(t)[:, None], np.sin(t)[:, None]
            radial = c * a1v + s * a2v
            P = C + r[:, None] * radial + y[:, None] * ax
            Tv = nz(dr[:, None] * radial + dy[:, None] * ax)
            Tu = -s * a1v + c * a2v
            N = nz(np.cross(Tu, Tv))
            return P, N, Tu, Tv
        self.surface(fpos, (a0 * Rm, a1 * Rm), (0, S), mat, **kw)

    def tube(self, p0, p1, r, mat, caps=True, a0=0, a1=2 * np.pi, ref=None, **kw):
        p0, p1 = np.array(p0, float), np.array(p1, float)
        ln_ = np.linalg.norm(p1 - p0)
        def prof(s):
            if isinstance(s, str): return ln_ if s == 'len' else r
            return np.full_like(s, r), s, np.zeros_like(s), np.ones_like(s)
        self.revolve_axis(p0, p1 - p0, prof, mat, a0, a1, ref=ref, **kw)
        if caps:
            for pc, sg in ((p1, -1), (p0, 1)):
                def capf(s, pc=pc):
                    if isinstance(s, str): return r if s == 'len' else r
                    return s, np.zeros_like(s), np.ones_like(s), np.zeros_like(s)
                self.revolve_axis(pc, (p1 - p0) * sg, capf, mat, **kw)

    def param(self, Pf, u_rng, v_rng, mat, eps=.05, **kw):
        """any surface P(u, v) -> (n,3); tangents and normal by finite differences (normal = dP/du x dP/dv).
        The sampling step follows the surface's real size (u, v need not be in world units)."""
        uu, vv = np.meshgrid(np.linspace(u_rng[0], u_rng[1] - eps, 24), np.linspace(v_rng[0], v_rng[1] - eps, 24))
        uu, vv = uu.ravel(), vv.ravel()
        P0 = Pf(uu, vv)
        du = np.linalg.norm(Pf(uu + eps, vv) - P0, axis=1).max() / eps
        dv = np.linalg.norm(Pf(uu, vv + eps) - P0, axis=1).max() / eps
        kw.setdefault('step', (1 / max(du, 1e-6), 1 / max(dv, 1e-6)))
        def fpos(u, v):
            P = Pf(u, v)
            Tu = nz(Pf(u + eps, v) - Pf(u - eps, v))
            Tv = nz(Pf(u, v + eps) - Pf(u, v - eps))
            N = nz(np.cross(Tu, Tv))
            return P, N, Tu, Tv
        self.surface(fpos, u_rng, v_rng, mat, **kw)

    def obox(self, C, ax, half, mats, hidden=True, **kw):
        """an oriented box: centre C, axes ax = (ex, ey, ez) unit vectors, half sizes (hx, hy, hz); mats like box()"""
        C = np.array(C, float); ex, ey, ez = (np.array(a, float) for a in ax); hx, hy, hz = half
        M = (lambda k: mats.get(k) or mats.get('*')) if isinstance(mats, dict) else (lambda k: mats)
        faces = {'front': (C - ez * hz - ex * hx - ey * hy, ex * 2 * hx, ey * 2 * hy, True), 'back': (C + ez * hz - ex * hx - ey * hy, ex * 2 * hx, ey * 2 * hy, False),
                 'right': (C + ex * hx - ez * hz - ey * hy, ez * 2 * hz, ey * 2 * hy, True), 'left': (C - ex * hx - ez * hz - ey * hy, ez * 2 * hz, ey * 2 * hy, False),
                 'top': (C + ey * hy - ex * hx - ez * hz, ex * 2 * hx, ez * 2 * hz, True), 'bottom': (C - ey * hy - ex * hx - ez * hz, ex * 2 * hx, ez * 2 * hz, False)}
        for k, (O, U, V, fl) in faces.items():
            m = M(k) or M('front')
            self.quad(O, U, V, m, flip=fl, **kw)

    def ground(self, x0, x1, z0, z1):
        self.quad((x0, 0, z0), (x1 - x0, 0, 0), (0, 0, z1 - z0), lambda u, v: {'alb': np.ones((len(u), 3)), 'h': np.zeros(len(u))}, kind=2, cast=False)

    # ------------------------------------------------------------ shading
    def render(self, out_ppu=4, edge=.32, ao_k=.55, only=None):
        W, H = self.W, self.H
        filled = self.kind > 0
        Pp, Nn = self.pos, nz(self.nrm)
        back = (Nn @ (-nz(VIEW))) < 0
        Nn[back & (self.kind == 1)] *= -1                          # thin shells: light the side we see
        # sun shadow with a soft 3x3 filter
        Ps = Pp + Nn * (1.6 / self.sres * 1.5)                      # normal offset against shadow acne
        a = (Ps @ self.e1 - self.sa0) * self.sres
        b = (Ps @ self.e2 - self.sb0) * self.sres
        ld = -(Ps @ L)
        cosl = np.clip(Nn @ L, 0, 1)
        bias = .25 + .9 * np.sqrt(np.clip(1 - cosl ** 2, 0, 1)) / np.maximum(cosl, .2)
        lit = np.zeros(len(ld), np.float32)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                ia = np.clip((a + dx * .9).astype(np.int64), 0, self.SW - 1)
                ib = np.clip((b + dy * .9).astype(np.int64), 0, self.SH - 1)
                lit += (ld <= self.smap[ib * self.SW + ia] + bias / self.sres * 1.5 + .4)
        lit /= 9
        self._lit = lit
        # ambient occlusion from the depth buffer
        D = np.where(filled, self.zb, np.nan).reshape(H, W)
        Df = np.where(np.isnan(D), np.nanmax(D) + 40, D)
        occ = np.zeros((H, W), np.float32)
        obj = (self.kind == 1).reshape(H, W)
        Do = np.where(obj, Df, np.nan)
        Dfo = np.where(obj, Df, np.nanmax(D) + 40)
        for sig, k in ((self.ppu * 1.2, .5), (self.ppu * 4, .5)):
            Bl = ndimage.gaussian_filter(Dfo, sig)
            occ += k * np.clip((Dfo - Bl) / 6.0, 0, 1)
        occ[~obj] = 0
        # contact darkness on the ground: near the feet of things
        low = obj & (self.pos[:, 1].reshape(H, W) < 4)
        cont = ndimage.gaussian_filter(low.astype(np.float32), self.ppu * 2.5)
        gnd = (self.kind == 2).reshape(H, W)
        occ[gnd] = np.clip(cont[gnd] * 1.6, 0, 1) * .5
        ao = (1 - ao_k * occ).ravel()
        self._ao = ao
        # light
        ny = Nn[:, 1:2]
        amb = SKY * np.clip(.55 + .45 * ny, 0, 1) + BOUNCE * np.clip(.5 - .5 * ny, 0, 1)
        dif = SUN * (cosl * lit)[:, None] + np.array([.66, .70, .78])[None, :] * .34 * np.clip(Nn @ nz(np.array([.8, .3, -.5])), 0, 1)[:, None]
        R = 2 * (Nn @ L)[:, None] * Nn - L
        vdir = -nz(VIEW)
        sp = np.clip((R @ vdir), 0, 1) ** 24 * self.spec * lit
        rgb = self.alb * (amb * ao[:, None] + dif) + sp[:, None] * SUN * .8 + self.emis
        # ground: only its shadow and contact darkness survive, as alpha
        g = self.kind == 2
        shadow_a = np.clip((1 - lit) * .34 + (1 - ao) * .9, 0, .5)
        yy, xx = np.mgrid[0:H, 0:W]
        fade = np.clip(np.minimum.reduce([xx, W - 1 - xx, yy, H - 1 - yy]) / (self.ppu * 14), 0, 1).ravel()
        shadow_a = shadow_a * fade
        # ink edges where depth or part jumps
        Z = Df
        jump = np.abs(ndimage.laplace(ndimage.uniform_filter(Z, 2))) > 2.5
        pr = self.part.reshape(H, W)
        pj = (ndimage.maximum_filter(pr, 3) != ndimage.minimum_filter(pr, 3))
        sil = ndimage.binary_dilation(~(self.kind.reshape(H, W) == 1)) & (self.kind.reshape(H, W) == 1)
        e = (jump | pj | sil).ravel() & (self.kind == 1)
        self._e = e
        rgb[e] *= (1 - edge)
        rgb = np.clip(rgb, 0, 1)
        # tone: a touch of warmth and contrast
        lum = rgb @ np.array([.3, .59, .11])
        rgb = np.clip(lum[:, None] + (rgb - lum[:, None]) * 1.12, 0, 1)
        rgb = np.clip((rgb - .5) * 1.03 + .5 + np.array([.014, .006, -.014]), 0, 1)
        A = np.where(self.kind == 1, 1.0, np.where(g, shadow_a, 0.0)).astype(np.float32)
        if only is not None:
            A = (np.isin(self.part, list(only)) & (self.kind == 1)).astype(np.float32)
        C = np.where(g[:, None], np.array([.10, .16, .05]), rgb)
        img = np.concatenate([C * A[:, None], A[:, None]], 1).reshape(H, W, 4)
        f = int(round(self.ppu / out_ppu))
        if f > 1:
            h2, w2 = H // f * f, W // f * f
            img = img[:h2, :w2].reshape(h2 // f, f, w2 // f, f, 4).mean((1, 3))
        a = img[..., 3:4]
        rgbo = np.where(a > 1e-4, img[..., :3] / np.maximum(a, 1e-4), 0)
        out = np.concatenate([rgbo, a], -1)
        return Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8), 'RGBA')

    def anchor(self, out_ppu=4):
        """pixel of the world origin in the output"""
        return (-self.x0 * out_ppu, -self.y0 * out_ppu)
