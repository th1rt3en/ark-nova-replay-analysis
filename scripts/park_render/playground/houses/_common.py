# shared pieces of the tree house concepts (exec'd into paint_gum.py's namespace)
WOOD_SLAB, WOOD_DECK, IRON = hexc('#8C765A'), hexc('#A08060'), hexc('#A8483A')
TEAL = '#4A7A68'
def on_wall(n0, wc, extra=0.0):
    """the pieces just added (a door, a window) are drawn right after the wall they sit on (wc = that wall's centre)"""
    if wc is None: return
    base = depth(np.asarray(wc, float)) - .05 - extra
    ITEMS[n0:] = [(base - i * .001, f) for i, (dp, f) in enumerate(ITEMS[n0:])]

def solid(col, var=.08):
    c = hexc(col) if isinstance(col, str) else col
    return lambda u, v: c[None, None] * (1 - var / 2 + var * nse(u, v, 2)[..., None]) * np.ones(u.shape + (3,))
def rope_ladder(x0, x1, z, y_top, y_bot=0, n=None, sway=0.0):
    n = n or int((y_top - y_bot) / 7)
    rope((x0, y_top, z), (x0 + sway, y_bot, z), .4); rope((x1, y_top, z), (x1 + sway, y_bot, z), .4)
    for k in range(1, n + 1):
        y = y_top - k * (y_top - y_bot) / (n + .6); t = (y_top - y) / (y_top - y_bot)
        beam((x0 + sway * t, y, z - .2), (x1 + sway * t, y, z - .2), .55, '#8A6E50', 1200 + k)
def rail_line(p0, p1, n, h=9, r=.5, pid=1300):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    for k in range(n + 1):
        p = p0 + (p1 - p0) * k / n; beam(p, p + [0, h, 0], r, '#7A6248', pid + k)
    beam(p0 + [0, h, 0], p1 + [0, h, 0], .8, '#7A6248', pid + 99)
def deck(x0, x1, z0, z1, y, th=2.5):
    boxf(x0, y - th, z0, x1 - x0, th, z1 - z0, lambda u, v: planks_tex(u, v, WOOD_DECK * .8, 4, 'u', 3, False),
         tex_top=lambda u, v: planks_tex(u, v, WOOD_DECK, 3.4, 'u', 5, True))
def window(cx, cy, z, w=8, h=8, col='#30413E', wc=None):
    n0 = len(ITEMS)
    face([(cx - w / 2, cy - h / 2, z - .3), (cx + w / 2, cy - h / 2, z - .3), (cx + w / 2, cy + h / 2, z - .3), (cx - w / 2, cy + h / 2, z - .3)],
         lambda u, v: hexc(col)[None, None] * (1 + .5 * (np.abs(u - w * .3) + np.abs(v - h * .65) < 1.6))[..., None] * np.ones(u.shape + (3,)), edge=0)
    fr = '#E4DAC4'
    beam((cx - w / 2, cy - h / 2, z - .5), (cx + w / 2, cy - h / 2, z - .5), .5, fr); beam((cx - w / 2, cy + h / 2, z - .5), (cx + w / 2, cy + h / 2, z - .5), .5, fr)
    beam((cx - w / 2, cy - h / 2, z - .5), (cx - w / 2, cy + h / 2, z - .5), .5, fr); beam((cx + w / 2, cy - h / 2, z - .5), (cx + w / 2, cy + h / 2, z - .5), .5, fr)
    beam((cx, cy - h / 2, z - .6), (cx, cy + h / 2, z - .6), .3, fr)
    on_wall(n0, wc)
def flowerbox(x0, x1, y, z, wc=None):
    n0 = len(ITEMS)
    boxf(x0, y - 2.6, z - 3.2, x1 - x0, 2.6, 3.2, lambda u, v: planks_tex(u, v, hexc(TEAL) * .9, 1.3, 'u', 25, False))
    for i in range(int((x1 - x0) * 1.2)):
        dot((x0 + .5 + (x1 - x0 - 1) * rng.random(), y + rng.random() * 1.2, z - 3 + 2.6 * rng.random()), rng.uniform(.6, .9), ['#C8402E', '#E9A23A', '#F2EDE0', '#D45A7A', '#3E6A34'][i % 5])
    on_wall(n0, wc, .2)
def bunting(p0, p1, sag=2.5, n=14):
    bt = catenary(p0, p1, sag, n)
    for a_, b_ in zip(bt[:-1], bt[1:]): rope(a_, b_, .22)
    for i in range(1, n - 1, 2):
        p_ = bt[i]; col_ = ['#E9662A', '#F6CF3C', '#3E9A55', '#6FB3C9', '#C8402E'][(i // 2) % 5]
        face([p_ + [-1.5, 0, 0], p_ + [1.5, 0, 0], p_ + [0, -3.4, 0]], lambda u, v, c=col_: hexc(c)[None, None] * np.ones(u.shape + (3,)), tri_=True, edge=.25)
def gable_roof(x0, x1, z0, z1, y, rise, ov=3, col=IRON):
    mz = (z0 + z1) / 2
    face([(x0 - ov, y - 1.5, z0 - ov), (x1 + ov, y - 1.5, z0 - ov), (x1 + ov, y + rise, mz), (x0 - ov, y + rise, mz)], lambda u, v: iron_tex(u, v, col))
    face([(x0 - ov, y + rise, mz), (x1 + ov, y + rise, mz), (x1 + ov, y - 1.5, z1 + ov), (x0 - ov, y - 1.5, z1 + ov)], lambda u, v: iron_tex(u, v, col * .9))
    face([(x1, y, z0), (x1, y, z1), (x1, y + rise, mz)], lambda u, v: planks_tex(u, v, WOOD_SLAB * .95, 3.4, 'v', 11), tri_=True)
    beam((x0 - ov, y + rise + .6, mz), (x1 + ov, y + rise + .6, mz), .8, '#6E6A64', 1400)
    beam((x1 + ov + .3, y - 1.2, z0 - ov), (x1 + ov + .3, y + rise + .6, mz), .75, TEAL, 1401)
    beam((x1 + ov + .3, y + rise + .6, mz), (x1 + ov + .3, y - 1.2, z1 + ov), .75, TEAL, 1402)
def door(x, y, z, w=9, h=17, col=TEAL, wc=None):
    n0 = len(ITEMS)
    face([(x, y, z - .3), (x + w, y, z - .3), (x + w, y + h, z - .3), (x, y + h, z - .3)], lambda u, v: planks_tex(u, v, hexc(col), 2.4, 'v', 17, False), edge=.6)
    dot((x + w - 2, y + h * .5, z - .8), .55, '#D8B048')
    on_wall(n0, wc)
def ground_ellipse(d, G, x, z, rx, rz, y=0, fill=100):
    X, Y = scr(np.array([x, y, z]) - G * y); d.ellipse((X - rx * K, Y - rz * .3 * K, X + rx * K, Y + rz * .3 * K), fill=fill)


def wall_tex(base, seed, doors=(), wins=(), pw=3.2, along='v', round_door=False):
    """slab wall with its doors and windows painted in (so they never sort behind the wall): doors (uc, w, h, col),
    windows (uc, vc, w, h); frames in cream, a Z brace on the doors, a glint on the glass"""
    cream = hexc('#E4DAC4')
    def t(u, v):
        c = planks_tex(u, v, base, pw, along, seed)
        fr = np.zeros(u.shape, bool)
        for (uc, w, h, col) in doors:
            if round_door: m = ((np.abs(u - uc) < w / 2) & (v < h - w / 2)) | (np.hypot(u - uc, v - (h - w / 2)) < w / 2)
            else: m = (np.abs(u - uc) < w / 2) & (v < h)
            dp = planks_tex(u, v, hexc(col), 2.4, 'v', seed + 17, False)
            lu = u - (uc - w / 2)
            zb = ((np.abs(v - 3) < .7) | (np.abs(v - h * .72) < .7) | ((np.abs((v - 3) - lu * (h * .72 - 3) / w) < .9) & (v > 3) & (v < h * .72))) & m & (not round_door)
            dp = np.where(zb[..., None], dp * 1.2, dp)
            c = np.where(m[..., None], dp, c)
            c = np.where((np.hypot(u - (uc + w / 2 - 1.6), v - h * .48) < .65)[..., None], hexc('#D8B048')[None, None] * np.ones_like(c), c)
            if round_door: ring = (((np.abs(np.abs(u - uc) - w / 2) < .7) & (v < h - w / 2)) | (np.abs(np.hypot(u - uc, v - (h - w / 2)) - w / 2) < .7))
            else: ring = ((np.abs(np.abs(u - uc) - w / 2) < .75) & (v < h + .6)) | ((np.abs(v - h) < .7) & (np.abs(u - uc) < w / 2 + .7))
            fr |= ring
        for (uc, vc, w, h) in wins:
            m = (np.abs(u - uc) < w / 2) & (np.abs(v - vc) < h / 2)
            gl = hexc('#30413E')[None, None] * (1 + .45 * ((np.abs(u - uc + w * .2) + np.abs(v - vc - h * .15)) < min(w, h) * .28))[..., None]
            c = np.where(m[..., None], gl * np.ones_like(c), c)
            fr |= ((np.abs(np.abs(u - uc) - w / 2) < .7) & (np.abs(v - vc) < h / 2 + .7)) | ((np.abs(np.abs(v - vc) - h / 2) < .7) & (np.abs(u - uc) < w / 2 + .7))
            fr |= (np.abs(u - uc) < .35) & (np.abs(v - vc) < h / 2) | (np.abs(v - vc) < .35) & (np.abs(u - uc) < w / 2)
        return np.where(fr[..., None], cream[None, None] * (.95 + .08 * nse(u, v, 3)[..., None]), c)
    return t
def shutters(x_left, x_right, yc, h, z, w=4.4, wc=None, col=TEAL):
    n0 = len(ITEMS)
    for x0_ in (x_left - w, x_right):
        face([(x0_, yc - h / 2, z - .4), (x0_ + w, yc - h / 2, z - .4), (x0_ + w, yc + h / 2, z - .4), (x0_, yc + h / 2, z - .4)],
             lambda u, v: planks_tex(u, v, hexc(col), 1.5, 'v', 23, False) * (1 - .25 * (np.abs(v - h / 2) < .45))[..., None], edge=.5)
    on_wall(n0, wc)
def lantern(p, wc=None):
    n0 = len(ITEMS); p = np.asarray(p, float)
    rope(p, p - [0, 2.4, 0], .22)
    boxf(p[0] - 1.3, p[1] - 6.4, p[2] - 1.3, 2.6, 3.8, 2.6, solid('#F4CC66', .15))
    beam(p - [1.6, 2.5, 0], p + [1.6, -2.5, 0], .35, '#3A3632', 1990)
    on_wall(n0, wc, .3)
