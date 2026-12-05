"""Park Nova playground equipment painter (mock stage).
Every part is a parametric surface sampled densely, projected with the park's oblique view (sx = x + .46 z, sy = -y - .30 z),
z-buffered, then shaded in screen space (deferred): upper-left sun, ambient, painted grain/wear, dark contour lines, soft
brush noise. Ground (worn earth + cast shadow) is a separate picture. World units = map units, origin = the anchor."""
import math, numpy as np
from PIL import Image, ImageFilter

LS = np.array([-.52, .74, -.50]); LS = LS / np.linalg.norm(LS)          # toward the sun
DV = np.array([-.46, -.30, 1.]); DN = DV / np.linalg.norm(DV)           # view ray (away from the viewer)
VW = -DN
LE1 = np.cross(LS, [0, 0, 1.]); LE1 /= np.linalg.norm(LE1); LE2 = np.cross(LS, LE1); LCELL = .45; LN = int(600 / LCELL)
_rng = np.random.default_rng(7)
_T = np.asarray(Image.fromarray((_rng.random((128, 128)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255
_T = (_T - _T.min()) / (_T.max() - _T.min())


def nz(u, v):
    """smooth tileable value noise, bilinear (0..1)"""
    u = np.asarray(u, np.float32) % 128; v = np.asarray(v, np.float32) % 128
    i0 = np.floor(u).astype(int); j0 = np.floor(v).astype(int); fu = u - i0; fv = v - j0; i0 %= 128; j0 %= 128
    i1 = (i0 + 1) % 128; j1 = (j0 + 1) % 128
    return (_T[j0, i0] * (1 - fu) * (1 - fv) + _T[j0, i1] * fu * (1 - fv) + _T[j1, i0] * (1 - fu) * fv + _T[j1, i1] * fu * fv)


def fbm(u, v, o=3):
    s = 0; a = 1; t = 0
    for k in range(o):
        s = s + a * nz(u * 2 ** k + 17 * k, v * 2 ** k + 31 * k); t += a; a *= .5
    return s / t


def hexc(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def unit(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)


class Canvas:
    def __init__(s, box, px=6):
        """box = (u0, v0, u1, v1) in screen map units (u = x + .46 z, v = -y - .30 z)"""
        s.u0, s.v0, s.u1, s.v1 = box; s.px = px
        s.W, s.H = int((s.u1 - s.u0) * px), int((s.v1 - s.v0) * px)
        n = s.W * s.H
        s.dep = np.full(n, np.inf, np.float32); s.base = np.zeros((n, 3), np.float32); s.nor = np.zeros((n, 3), np.float32)
        s.wp = np.zeros((n, 3), np.float32); s.mat = np.zeros(n, np.int32); s.spec = np.zeros(n, np.float32)
        s.nmat = 1; s.k = 1.0; s.R = None
        s.lmap = np.full((LN, LN), -1e9, np.float32)

    # ---- core splat (points under the ground are dropped: posts and logs go into the earth)
    def splat(s, P, N, C, spec=0.):
        P = np.asarray(P, np.float32).reshape(-1, 3) * s.k; N = np.asarray(N, np.float32).reshape(-1, 3)
        if s.R is not None: P = P @ s.R.T; N = N @ s.R.T                          # a turned piece (the roundabout's frames)
        C = np.broadcast_to(np.asarray(C, np.float32), P.shape) if np.ndim(C) == 1 else np.asarray(C, np.float32).reshape(-1, 3)
        g = P[:, 1] > -.05
        P, N, C = P[g], N[g], C[g]
        if not len(P): s.nmat += 1; return
        # light map: the surface nearest the sun per light-space cell (self-shadows)
        la = ((P @ LE1 + 300) / LCELL).astype(np.int64); lb = ((P @ LE2 + 300) / LCELL).astype(np.int64)
        okl = (la >= 0) & (lb >= 0) & (la < LN) & (lb < LN)
        np.maximum.at(s.lmap, (lb[okl], la[okl]), (P[okl] @ LS).astype(np.float32))
        u = P[:, 0] + .46 * P[:, 2]; v = -P[:, 1] - .30 * P[:, 2]
        ix = ((u - s.u0) * s.px).astype(np.int64); iy = ((v - s.v0) * s.px).astype(np.int64)
        ok = (ix >= 0) & (iy >= 0) & (ix < s.W) & (iy < s.H)
        if not ok.any(): s.nmat += 1; return
        P, N, C, ix, iy = P[ok], N[ok], C[ok], ix[ok], iy[ok]
        d = P @ DN.astype(np.float32); idx = iy * s.W + ix
        o = np.lexsort((d, idx)); idx, d = idx[o], d[o]
        first = np.ones(len(idx), bool); first[1:] = idx[1:] != idx[:-1]
        sel = o[first]; idx = idx[first]; d = d[first]
        win = d < s.dep[idx]; sel, idx, d = sel[win], idx[win], d[win]
        n = N[sel]; flip = (n @ VW.astype(np.float32)) < 0; n[flip] *= -1          # two-sided
        s.dep[idx] = d; s.base[idx] = C[sel]; s.nor[idx] = n; s.wp[idx] = P[sel]; s.mat[idx] = s.nmat; s.spec[idx] = spec
        s.nmat += 1

    def step(s): return .32 / s.px / s.k

    # ---- primitives
    def tube(s, pts, r, col, spec=0., caps=True, grain=None):
        """col: rgb or f(t_along_units, theta, P) -> rgb"""
        pts = np.asarray(pts, float); st = s.step()
        for a, b in zip(pts[:-1], pts[1:]):
            A = b - a; L = np.linalg.norm(A); A = A / L
            e1 = unit(np.cross(A, [0, 1, 0]) if abs(A[1]) < .95 else np.cross(A, [1, 0, 0])); e2 = np.cross(A, e1)
            na = max(2, int(L / st)); nt = max(8, int(2 * math.pi * r / st))
            t = np.linspace(0, L, na)[:, None]; th = np.linspace(0, 2 * math.pi, nt, endpoint=False)[None, :]
            N = np.cos(th)[..., None] * e1 + np.sin(th)[..., None] * e2
            N = np.broadcast_to(N, (na, nt, 3)); P = a + t[..., None] * A + r * N
            C = col(np.broadcast_to(t, (na, nt)), np.broadcast_to(th, (na, nt)), P) if callable(col) else col
            s.splat(P, N, C, spec)
        if caps:
            for c in (pts[0], pts[-1]): s.ball(c, r, col, spec)
            for c in pts[1:-1]: s.ball(c, r, col, spec)

    def ball(s, c, r, col, spec=0.):
        st = s.step(); n = max(12, int(math.pi * r / st))
        a, b = np.meshgrid(np.linspace(0, math.pi, n), np.linspace(0, 2 * math.pi, 2 * n))
        N = np.stack([np.sin(a) * np.cos(b), np.cos(a), np.sin(a) * np.sin(b)], -1)
        P = np.asarray(c) + r * N
        s.splat(P, N, col(a * r, b, P) if callable(col) else col, spec)

    def quad(s, O, E1, E2, col, mask=None, spec=0., nrm=None):
        """flat face O + a E1 + b E2, a, b in 0..1; col: rgb or f(a*|E1|, b*|E2|, P) (units)"""
        O, E1, E2 = map(lambda q: np.asarray(q, float), (O, E1, E2)); st = s.step()
        l1, l2 = np.linalg.norm(E1), np.linalg.norm(E2)
        a, b = np.meshgrid(np.linspace(0, 1, max(2, int(l1 / st))), np.linspace(0, 1, max(2, int(l2 / st))))
        if mask is not None:
            m = mask(a, b); a, b = a[m], b[m]
        P = O + a[..., None] * E1 + b[..., None] * E2
        N = unit(np.cross(E1, E2)) if nrm is None else unit(nrm)
        C = col(a * l1, b * l2, P) if callable(col) else col
        s.splat(P, np.broadcast_to(N, P.shape), C, spec)

    def box(s, c, ax, ay, az, col, spec=0.):
        """box centred at c with half-axis vectors ax, ay, az; col: rgb or f(face, u, v, P)"""
        c, ax, ay, az = map(lambda q: np.asarray(q, float), (c, ax, ay, az))
        faces = [(c - ax - ay - az, 2 * ax, 2 * ay, 'z-'), (c - ax - ay + az, 2 * ax, 2 * ay, 'z+'),
                 (c - ax - ay - az, 2 * az, 2 * ay, 'x-'), (c + ax - ay - az, 2 * az, 2 * ay, 'x+'),
                 (c - ax + ay - az, 2 * ax, 2 * az, 'y+'), (c - ax - ay - az, 2 * ax, 2 * az, 'y-')]
        for O, E1, E2, f in faces:
            s.quad(O, E1, E2, (lambda f_: (lambda u, v, P: col(f_, u, v, P)))(f) if callable(col) else col, spec=spec)

    def surface(s, fn, ua, va, nu, nv, col, spec=0.):
        """generic parametric surface fn(u, v) -> P (..., 3) on a grid; normals by finite differences; col f(u, v, P)"""
        u, v = np.meshgrid(np.linspace(*ua, nu), np.linspace(*va, nv))
        P = fn(u, v); du = (ua[1] - ua[0]) * 1e-3; dv = (va[1] - va[0]) * 1e-3
        N = np.cross(fn(u + du, v) - P, fn(u, v + dv) - P); N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
        C = col(u, v, P) if callable(col) else col
        s.splat(P, N, C, spec)

    # ---- shading (deferred): sun with self-shadows, ambient, contact darkness, painted brush texture, warm contours
    def render(s, out_px=3, amb=(.47, .49, .58), sun=(1.0, .92, .78), outline=.30):
        H, W = s.H, s.W; m = np.isfinite(s.dep).reshape(H, W)
        n = s.nor.reshape(H, W, 3); b = s.base.reshape(H, W, 3); wp = s.wp.reshape(H, W, 3)
        # self-shadow: is something nearer the sun in this light-space cell?
        la = ((wp @ LE1 + 300) / LCELL).astype(int).clip(0, LN - 1); lb = ((wp @ LE2 + 300) / LCELL).astype(int).clip(0, LN - 1)
        lm = np.maximum.reduce([s.lmap, np.roll(s.lmap, 1, 0), np.roll(s.lmap, -1, 0), np.roll(s.lmap, 1, 1), np.roll(s.lmap, -1, 1)]) if False else s.lmap
        occ = (lm[lb, la] - (wp @ LS) > 1.6).astype(np.float32) * m
        occ = np.asarray(Image.fromarray((occ * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(s.px * .45)), np.float32) / 255
        ndl = n @ LS
        lam = np.clip(ndl, 0, 1) * .82 + .18 * np.clip(ndl * .5 + .5, 0, 1)
        lam = lam * (1 - .88 * occ)
        warm = np.array(sun) * .80 * lam[..., None]
        cool = np.array(amb) * (1 + .10 * n[..., 1:2])            # sky from above a little brighter
        col = b * (cool + warm)
        h = unit(LS + VW); sp = np.clip(n @ h, 0, 1) ** 30 * s.spec.reshape(H, W) * (1 - occ)
        col = col + sp[..., None] * np.array([1, .96, .88]) * .9
        # contact darkness at the ground and in creases (a surface just in front of this one)
        col *= (.70 + .30 * np.clip(wp[..., 1] / (12 * s.k), 0, 1))[..., None]
        d = s.dep.reshape(H, W).copy(); d[~m] = 1e6
        near = np.asarray(Image.fromarray(np.clip(d, -2000, 2000).astype(np.float32), 'F').filter(ImageFilter.MinFilter(int(s.px * 1.6) | 1)), np.float32)
        crease = np.clip((d - near - 1.0) / 6, 0, 1) * m
        crease = np.asarray(Image.fromarray((crease * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(s.px * .5)), np.float32) / 255
        col *= (1 - .30 * crease)[..., None]
        # painted brush texture: broad wash + dry-brush grain, a little warmer in the light and cooler in the shade
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        wash = fbm(xx / (3.5 * s.px), yy / (3.5 * s.px), 3) - .5
        dry = fbm(xx / (.55 * s.px) + 40, yy / (1.1 * s.px), 2) - .5
        col *= (1 + .16 * wash + .14 * dry * (.4 + lam))[..., None]
        col += (lam[..., None] - .45) * np.array([.025, .012, -.02])
        # contours: warm dark brown, where depth jumps (outer) and softer where parts meet
        mt = s.mat.reshape(H, W)
        edge = np.zeros((H, W), bool); part = np.zeros((H, W), bool)
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            d2 = np.roll(np.roll(d, dy, 0), dx, 1); m2 = np.roll(np.roll(mt, dy, 0), dx, 1)
            edge |= (d2 - d > 2.0 * s.k)
            part |= (m2 != mt) & (np.abs(d2 - d) < 2.0) & np.roll(np.roll(m, dy, 0), dx, 1)
        edge &= m; part &= m
        ed = np.asarray(Image.fromarray((edge * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(.6)), np.float32) / 255 * m
        pa = np.asarray(Image.fromarray((part * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.6)), np.float32) / 255 * m
        INK = np.array([.16, .11, .07])
        k = np.clip(outline * 1.9 * ed + .35 * pa, 0, .75)[..., None]
        col = col * (1 - k) + INK * k
        al = m.astype(np.float32)
        er = np.asarray(Image.fromarray((al * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)), np.float32) / 255
        sil = np.clip(al - er, 0, 1)[..., None] * .6
        col = col * (1 - sil) + INK * sil
        # lit rim: the sunward silhouette catches a thin warm highlight
        rim = (np.clip(ndl, 0, 1) > .55) & (np.roll(al, 2, 0) + np.roll(al, 2, 1) < 2) if False else None
        rgba = np.concatenate([np.clip(col, 0, 1) * al[..., None], al[..., None]], -1)
        im = Image.fromarray((rgba * 255).astype(np.uint8), 'RGBA')
        im = im.resize((int((s.u1 - s.u0) * out_px), int((s.v1 - s.v0) * out_px)), Image.LANCZOS)
        a = np.asarray(im).astype(np.float32); al2 = a[..., 3:] / 255
        a[..., :3] = np.where(al2 > 0, a[..., :3] / np.maximum(al2, 1e-3), 0)
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')

    def shadow(s, out_px=3, blur=2.0, strength=.42):
        m = np.isfinite(s.dep); P = s.wp[m]
        t = P[:, 1] / LS[1]; G = P - t[:, None] * LS
        u = G[:, 0] + .46 * G[:, 2]; v = -.30 * G[:, 2]
        ix = ((u - s.u0) * out_px).astype(int); iy = ((v - s.v0) * out_px).astype(int)
        W, H = int((s.u1 - s.u0) * out_px), int((s.v1 - s.v0) * out_px)
        ok = (ix >= 0) & (iy >= 0) & (ix < W) & (iy < H)
        a = np.zeros((H, W), np.float32); a[iy[ok], ix[ok]] = 1
        a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(blur * out_px / 3)), np.float32) / 255
        return np.clip(a * 1.3, 0, 1) * strength


# ---- materials
def wood(base, along_scale=1.0, dark=.18, seed=0):
    base = hexc(base) if isinstance(base, str) else np.asarray(base, np.float32)
    def f(a, b, P):
        g = fbm(a * .08 * along_scale + seed * 13, b * 1.3 + seed * 7, 3)
        k = fbm(a * .5 + seed, b * .5, 2)
        return base * (1 - dark * (g - .5) * 2)[..., None] * (.92 + .16 * k)[..., None]
    return f


def paint(base, wear=0., under='#8A8378', scale=.35, seed=0):
    base = hexc(base) if isinstance(base, str) else np.asarray(base, np.float32); un = hexc(under)
    def f(a, b, P):
        n = fbm(P[..., 0] * scale + seed * 5.1, (P[..., 1] + P[..., 2]) * scale + seed * 3.3, 3)
        w = np.clip((n - (1 - wear)) * 6, 0, 1)[..., None]
        t = fbm(P[..., 0] * 1.7, P[..., 2] * 1.7 + P[..., 1], 2)
        c = base * (.95 + .1 * t)[..., None]
        return c * (1 - w) + un * (.9 + .2 * t)[..., None] * w
    return f


def flat(base):
    return hexc(base) if isinstance(base, str) else np.asarray(base, np.float32)
