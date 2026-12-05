"""Bridge options for the sandbox castle: sticks painted in 2D over the picture with the old bridge removed (base.png)."""
import math, sys, numpy as np
from PIL import Image, ImageDraw, ImageFilter

SS = 4
CX0, CY0, CX1, CY1 = 760, 520, 1000, 690              # working crop of the picture (px)
D = np.array([44.0, 76.0]); D /= np.linalg.norm(D)      # along the old planks (castle -> outer bank)
P = np.array([D[1], -D[0]])                             # across them (to the upper right)
C0 = np.array([868.0, 602.0])                           # the middle of the old bridge
LIGHT = np.array([-.6, -.8])


def to_ss(p): return ((p[0] - CX0) * SS, (p[1] - CY0) * SS)


def line_pts(c, along0, along1, wob, rng, n=15):
    """A slightly crooked centre line from c + D*along0 to c + D*along1 (picture px)."""
    out = []; ph = rng.uniform(0, 6.28); ph2 = rng.uniform(0, 6.28)
    for t in np.linspace(0, 1, n):
        s = along0 + (along1 - along0) * t
        q = wob * (math.sin(ph + t * 3.1) * .7 + math.sin(ph2 + t * 7.3) * .3)
        out.append(c + D * s + P * q)
    return out


def outline(pts, widths):
    L, R = [], []
    for i, p in enumerate(pts):
        a = pts[max(0, i - 1)]; b = pts[min(len(pts) - 1, i + 1)]
        d = (b - a) / (np.linalg.norm(b - a) + 1e-9); n = np.array([d[1], -d[0]])
        L.append(p + n * widths[i] / 2); R.append(p - n * widths[i] / 2)
    return L, R


class Canvas:
    def __init__(self, base):
        self.base = base.crop((CX0, CY0, CX1, CY1)).convert('RGBA')
        self.w, self.h = self.base.size
        self.shadow = Image.new('L', (self.w * SS, self.h * SS), 0)
        self.top = Image.new('RGBA', (self.w * SS, self.h * SS), (0, 0, 0, 0))
        self.sd = ImageDraw.Draw(self.shadow); self.td = ImageDraw.Draw(self.top, 'RGBA')

    def stick(self, pts, w0, w1, col, rng, ends=('cut', 'broken'), knots=2, grain=6, inner=(196, 160, 112), lift=1.0, stubs=0):
        n = len(pts); widths = [w0 + (w1 - w0) * i / (n - 1) for i in range(n)]
        sm = rng.uniform(.84, 1.14, n); sm = np.convolve(np.pad(sm, 1, mode='edge'), [.25, .5, .25], 'valid')
        widths = [w * k for w, k in zip(widths, sm)]
        knots = 0
        L, R = outline(pts, widths)
        sh = [to_ss(p + np.array([3.2, 4.2]) * lift) for p in L + R[::-1]]
        self.sd.polygon(sh, fill=150)
        col = np.array(col, float)
        # body in bands across the width: dark rim (lower right), body, lit side (upper left)
        bands = [(1.0, .62), (.86, .8), (.68, 1.0), (.42, 1.14), (.2, 1.24)]
        for frac, k in bands:
            off = (1 - frac) * .5
            pp = []
            for i, p in enumerate(pts):
                a = pts[max(0, i - 1)]; b = pts[min(n - 1, i + 1)]
                d = (b - a) / (np.linalg.norm(b - a) + 1e-9); nn = np.array([d[1], -d[0]])
                lit = nn if np.dot(nn, LIGHT) > 0 else -nn
                pp.append(p + lit * widths[i] * off * .9)
            Lb, Rb = outline(pp, [w * frac for w in widths])
            self.td.polygon([to_ss(p) for p in Lb + Rb[::-1]], fill=tuple(int(v) for v in np.clip(col * k, 0, 255)) + (255,))
        # grain: thin darker and lighter lines along the stick
        for g in range(grain):
            q = rng.uniform(-.38, .38); t0, t1 = sorted(rng.uniform(0, 1, 2)); t1 = min(1, t0 + rng.uniform(.25, .8))
            seg = []
            for t in np.linspace(t0, t1, 6):
                i = t * (n - 1); i0 = int(min(n - 2, i)); f = i - i0
                p = pts[i0] * (1 - f) + pts[i0 + 1] * f; w = widths[i0] * (1 - f) + widths[i0 + 1] * f
                d = pts[i0 + 1] - pts[i0]; d = d / np.linalg.norm(d); nn = np.array([d[1], -d[0]])
                seg.append(to_ss(p + nn * q * w))
            c2 = col * (rng.choice([.6, .7, .8, 1.2]))
            self.td.line(seg, fill=tuple(int(v) for v in np.clip(c2, 0, 255)) + (int(rng.uniform(90, 170)),), width=max(1, int(SS * rng.uniform(.35, .8))))
        for _ in range(int(len(pts) * 2.5)):                                   # bark: blotches, short cracks
            t = rng.uniform(.05, .95); i = t * (n - 1); i0 = int(min(n - 2, i)); f = i - i0
            p = pts[i0] * (1 - f) + pts[i0 + 1] * f; w = widths[i0]; q = rng.uniform(-.35, .35)
            d = pts[i0 + 1] - pts[i0]; d = d / np.linalg.norm(d); nn = np.array([d[1], -d[0]]); c3 = p + nn * q * w
            X, Y = to_ss(c3)
            if rng.random() < .55:
                r = w * rng.uniform(.05, .11) * SS; k = rng.choice([.78, .88, 1.1]); tint = np.array([1, 1.02, .96]) if rng.random() < .3 else 1
                self.td.ellipse((X - r * 1.6, Y - r, X + r * 1.6, Y + r), fill=tuple(int(v) for v in np.clip(col * k * tint, 0, 255)) + (80,))
            else:
                a_, b_ = to_ss(c3 - nn * w * .12), to_ss(c3 + nn * w * .12 + d * .6)
                self.td.line([a_, b_], fill=tuple(int(v) for v in col * .55) + (150,), width=max(1, SS // 2))
        # knots
        for _ in range(knots):
            t = rng.uniform(.15, .85); i = t * (n - 1); i0 = int(min(n - 2, i)); f = i - i0
            p = pts[i0] * (1 - f) + pts[i0 + 1] * f; w = widths[i0]
            p = p + P * rng.uniform(-.2, .2) * w
            a, b = to_ss(p - D * w * .35), to_ss(p + D * w * .35)                   # a knot: a short dark swelling along the grain
            self.td.line([a, b], fill=tuple(int(v) for v in col * .68) + (120,), width=max(1, int(w * .28 * SS)))
            self.td.line([a, b], fill=tuple(int(v) for v in col * .5) + (150,), width=max(1, int(w * .1 * SS)))
        # side stubs (little broken-off twigs)
        for _ in range(stubs):
            t = rng.uniform(.2, .8); i0 = int(t * (n - 1)); p = pts[i0]; w = widths[i0]
            sgn = rng.choice([-1, 1]); d2 = (D * .6 + P * sgn).astype(float); d2 /= np.linalg.norm(d2)
            a = p + P * sgn * w * .3; b = a + d2 * rng.uniform(4, 7)
            self.sd.line([to_ss(a + np.array([3, 4])), to_ss(b + np.array([3, 4]))], fill=120, width=int(SS * w * .4))
            self.td.line([to_ss(a), to_ss(b)], fill=tuple(int(v) for v in col * .9) + (255,), width=int(SS * w * .38))
        # ends: a cut end shows the pale wood with rings; a broken end is splintered
        for end, idx, other in ((ends[0], 0, 1), (ends[1], n - 1, n - 2)):
            p = pts[idx]; d = p - pts[other]; d = d / np.linalg.norm(d); nn = np.array([d[1], -d[0]]); w = widths[idx]
            if end == 'cut':
                X, Y = to_ss(p); rx, ry = w * .5 * SS, w * .28 * SS
                ang = math.atan2(nn[1], nn[0])
                poly = [(X + math.cos(ang) * rx * math.cos(t) - math.sin(ang) * ry * math.sin(t), Y + math.sin(ang) * rx * math.cos(t) + math.cos(ang) * ry * math.sin(t)) for t in np.linspace(0, 6.28, 20)]
                self.td.polygon(poly, fill=tuple(int(v) for v in inner) + (255,))
                poly2 = [((x - X) * .5 + X, (y - Y) * .5 + Y) for x, y in poly]
                self.td.line(poly2 + [poly2[0]], fill=tuple(int(v * .82) for v in inner) + (200,), width=max(1, SS // 2))
            elif end == 'broken':
                tip = []
                for k in range(5):
                    q = -.5 + k / 4
                    tip.append(to_ss(p + nn * q * w + d * rng.uniform(.5, 3.2)))
                base = [to_ss(p + nn * .5 * w), *tip, to_ss(p - nn * .5 * w)]
                self.td.polygon(base, fill=tuple(int(v) for v in np.clip(np.array(inner) * .92, 0, 255)) + (255,))
                self.sd.polygon([(x + 3 * SS, y + 4 * SS) for x, y in base], fill=120)

    def slab(self, c, length, width, col, inner, rng):
        """A curved piece of bark lying hollow side up."""
        n = 11; pts = line_pts(c, -length / 2, length / 2, 1.5, rng, n)
        widths = [width * (.85 + .15 * math.sin(math.pi * i / (n - 1))) * rng.uniform(.94, 1.06) for i in range(n)]
        L, R = outline(pts, widths)
        jag = lambda pl: [p + P * rng.uniform(-1.2, 1.2) + D * rng.uniform(-.6, .6) for p in pl]
        L, R = jag(L), jag(R)
        self.sd.polygon([to_ss(p + np.array([3.5, 4.5])) for p in L + R[::-1]], fill=150)
        self.td.polygon([to_ss(p) for p in L + R[::-1]], fill=tuple(int(v) for v in np.array(col) * .7) + (255,))   # the rim (bark)
        Li, Ri = outline([p + P * -.6 for p in pts], [w * .8 for w in widths])
        Li, Ri = jag(Li), jag(Ri)
        self.td.polygon([to_ss(p) for p in Li + Ri[::-1]], fill=tuple(int(v) for v in inner) + (255,))         # the inside
        # the hollow: darker toward the lit rim (it casts into the hollow), lighter on the far side
        for frac, k, sh in ((.8, .86, -.22), (.55, 1.0, .05), (.3, 1.1, .16)):
            Lh, Rh = outline([p + P * w * sh for p, w in zip(pts, widths)], [w * frac for w in widths])
            self.td.polygon([to_ss(p) for p in Lh + Rh[::-1]], fill=tuple(int(v) for v in np.clip(np.array(inner) * k, 0, 255)) + (200,))
        for _ in range(14):                                      # long grain
            q = rng.uniform(-.35, .35); t0 = rng.uniform(0, .5); t1 = min(1, t0 + rng.uniform(.3, .7))
            seg = [to_ss(pts[0] + D * (length * t) + P * q * width + D * 0) for t in np.linspace(t0, t1, 5)]
            self.td.line(seg, fill=tuple(int(v) for v in np.array(inner) * rng.choice([.8, 1.12])) + (140,), width=SS // 2)

    def render(self):
        sh = self.shadow.filter(ImageFilter.GaussianBlur(2.2 * SS)).resize((self.w, self.h), Image.LANCZOS)
        out = self.base.copy()
        dark = Image.new('RGBA', out.size, (40, 34, 24, 255)); dark.putalpha(sh.point(lambda v: int(v * .55)))
        a0 = out.getchannel('A'); out.alpha_composite(dark); out.putalpha(a0)
        top = self.top.resize((self.w, self.h), Image.LANCZOS)
        out.alpha_composite(top)
        return out


def option(name, base):
    cv = Canvas(base); rng = np.random.default_rng({'A': 3, 'B': 5, 'C': 8, 'D': 11}[name])
    if name == 'A':      # three pieces of driftwood, pale and weathered
        for off, l0, l1, w, e in ((-23, -47, 45, 15, ('broken', 'cut')), (-1, -52, 48, 17, ('cut', 'broken')), (22, -44, 52, 14, ('cut', 'cut'))):
            pts = line_pts(C0 + P * off, l0, l1, 2.2, rng)
            cv.stick(pts, w, w * .82, (150, 128, 100), rng, ends=e, knots=1, grain=28, inner=(204, 178, 136))
    elif name == 'B':    # a raft of thin brown twigs
        for k, off in enumerate((-30, -19.5, -9.5, .5, 10.5, 20.5, 30)):
            l0, l1 = -rng.uniform(42, 52), rng.uniform(40, 52)
            pts = line_pts(C0 + P * off, l0, l1, 1.2, rng)
            w = rng.uniform(8, 10.5)
            cv.stick(pts, w, w * .75, (118, 84, 56) if k % 2 else (132, 98, 64), rng, ends=(rng.choice(['cut', 'broken']), 'broken'), knots=1, grain=4, inner=(190, 150, 100), stubs=int(rng.integers(0, 2)))
    elif name == 'C':    # a gathered handful: two thick sticks, thinner twigs between, one lying across
        for off, w, col, l0, l1 in ((-26, 12, (132, 104, 74), -48, 46), (-11, 7, (110, 80, 54), -44, 52), (1, 13.5, (146, 122, 92), -52, 44),
                                    (15, 6.5, (124, 90, 60), -40, 50), (27, 10, (118, 92, 66), -46, 47)):
            pts = line_pts(C0 + P * off, l0, l1, 2.0, rng)
            cv.stick(pts, w, w * .8, col, rng, ends=(rng.choice(['cut', 'broken']), 'broken'), knots=1, grain=int(w), inner=(200, 170, 126), stubs=int(w < 8))
        c = C0 + D * 18
        pts = [c + P * q + D * q * .22 for q in np.linspace(-36, 34, 6)]
        cv.stick(pts, 7, 5.5, (104, 76, 52), rng, ends=('broken', 'broken'), knots=0, grain=4, inner=(190, 150, 100), lift=2.2)
    elif name == 'D':    # two thin branches with short sticks laid across them
        for off in (-25, 25):
            pts = line_pts(C0 + P * off, -52, 52, 1.6, rng)
            cv.stick(pts, 9, 7.5, (112, 80, 54), rng, ends=('broken', 'cut'), knots=1, grain=4, inner=(190, 150, 100), lift=.8)
        for s in np.linspace(-40, 40, 6):
            c = C0 + D * s + D * rng.uniform(-1.5, 1.5)
            pts = [c + P * q + D * q * rng.uniform(-.06, .06) for q in np.linspace(-37, 37, 5)]
            cv.stick(pts, 8.5, 8, (150, 116, 80), rng, ends=(rng.choice(['cut', 'broken']), rng.choice(['cut', 'broken'])), knots=0, grain=3, inner=(204, 168, 120), lift=1.6)
    return cv.render()


if __name__ == '__main__':
    base = Image.open('base.png').convert('RGBA')
    orig = Image.open('orig.webp').convert('RGBA').crop((CX0, CY0, CX1, CY1))
    orig.save('opt_orig.png')
    for nm in 'ABCD':
        option(nm, base).save(f'opt_{nm}.png')
    sheet = Image.new('RGB', (5 * 480 + 40, 340), 'white')
    for i, nm in enumerate(['orig', 'A', 'B', 'C', 'D']):
        sheet.paste(Image.open(f'opt_{nm}.png').convert('RGB').resize((480, 340), Image.BICUBIC), (i * 490, 0))
    sheet.save('opts_sheet.png')
