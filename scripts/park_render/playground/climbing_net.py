"""Park Nova, Adventure Playground: the rope pyramid (a climbing net round a steel mast) in the northwest corner, between the
tower and the gum. Painted like the seesaw, the roundabout and the spring riders (equiplib.py: the park's oblique view,
upper-left sun, painted grain, warm contours), 3 px per map unit.
python climbing_net.py [OUTDIR] -> climbing-net.webp (the net), climbing-net-ground.webp (the trodden bark mulch under it with
the net's cast shadow) and climbing-net.json (the numbers for landing.js PLAYGROUND_NET)."""
import sys, os, json, math, numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from equiplib import Canvas, fbm, hexc, paint, flat, unit

OUT = sys.argv[1] if len(sys.argv) > 1 else 'site'; os.makedirs(OUT, exist_ok=True)
ANCHOR = (858, 500)                 # map: the foot of the mast
OP, PX = 3, 12                      # output and painting px per map unit
H, RX, RZ, NS = 92.0, 46.0, 39.0, 6 # apex height, base radii, sides
BOX = (-62, -118, 72, 24)           # u0, v0, u1, v1 (screen map units round the anchor)
RED, HEMP, STEEL = '#8E3B2E', '#B58D58', '#9AA0A2'


def rope(base, twist=2.4, seed=0):
    """a twisted three-strand rope: strands spiral along it, darker in the grooves, a little fluff"""
    c = hexc(base)
    def f(t, th, P):
        s = np.sin(3 * th + t * twist + seed)
        groove = np.clip(s * .5 + .5, 0, 1) ** .7
        fl = fbm(t * 1.9 + seed * 7, th * 2.2, 2)
        return c * (.68 + .42 * groove)[..., None] * (.92 + .16 * fl)[..., None]
    return f


def galv(base=STEEL, seed=0):
    p = paint(base, wear=.18, under='#5E6468', scale=.5, seed=seed)
    def f(a, b, P):
        g = fbm(P[..., 1] * .9 + seed, P[..., 0] * 2.0 + P[..., 2] * 2.0, 2)
        return p(a, b, P) * (.94 + .1 * g)[..., None]
    return f


def build():
    cv = Canvas(BOX, px=PX)
    base = [np.array([RX * math.cos(k * 2 * math.pi / NS + .25), 0, RZ * math.sin(k * 2 * math.pi / NS + .25)]) for k in range(NS)]
    apex = np.array([0, H, 0])
    # the mast: a galvanised pole on a foot plate, a red ball cap, the crown ring the ropes hang from
    cv.tube([(0, -2, 0), (0, H + 7, 0)], 2.3, galv(), spec=.35, caps=False)
    cv.tube([(0, -2, 0), (0, 2.2, 0)], 4.2, galv('#6E777B', 3), spec=.2, caps=False)
    cv.ball((0, H + 8.2, 0), 3.4, paint('#B2402E', wear=.08, seed=2), spec=.5)
    cv.tube([(0, H + 4.2, 0), (0, H + 5.2, 0)], 3.1, galv('#6E777B', 4), spec=.3, caps=False)
    ring = [apex + np.array([3.6 * math.cos(a), .2, 3.6 * math.sin(a)]) for a in np.linspace(0, 2 * math.pi, 25)]
    cv.tube(ring, .75, galv('#6E777B', 5), spec=.4, caps=False)
    # main ropes from the crown to the ground anchors
    for k, b in enumerate(base):
        top = apex + (b - apex) * .04
        cv.tube([top, b + np.array([0, 1.4, 0])], 1.05, rope(RED, seed=k), spec=.05)
        # the anchor: a steel tensioner on a concrete pad, mostly sunk in the mulch
        cv.tube([b + np.array([0, -1, 0]), b + np.array([0, 2.4, 0])], 1.6, galv('#6E777B', 6 + k), spec=.3)
        cv.tube([b + np.array([0, -1, 0]), b + np.array([0, .5, 0])], 3.0, paint('#A39E92', wear=.0, seed=k), caps=False)
    # rings of hemp rope round the net, and diagonals between them, with aluminium crossing clamps
    LV = np.linspace(.13, .88, 7)
    clamp = paint('#B4B8BA', wear=.0, seed=9)
    for i, lv in enumerate(LV):
        pts = [apex + (b - apex) * lv for b in base]
        for k in range(NS):
            a, b2 = pts[k], pts[(k + 1) % NS]
            mid = (a + b2) / 2 - np.array([0, .5 + .8 * lv, 0])          # a little sag between the main ropes
            cv.tube([a, mid, b2], .78, rope(HEMP, seed=i * 7 + k), spec=.04, caps=False)
            cv.ball(a, 1.25, clamp, spec=.45)
    for i, lv in enumerate(LV[:-1]):
        l2 = (lv + LV[i + 1]) / 2
        for k in range(NS):
            m = apex + ((base[k] + base[(k + 1) % NS]) / 2 - apex) * LV[i + 1] - np.array([0, .5 + .8 * LV[i + 1], 0])
            a1 = apex + (base[k] - apex) * lv; a2 = apex + (base[(k + 1) % NS] - apex) * lv
            cv.tube([a1, m], .58, rope(HEMP, seed=i * 11 + k + 3), spec=.03, caps=False)
            cv.tube([a2, m], .58, rope(HEMP, seed=i * 13 + k + 5), spec=.03, caps=False)
            cv.ball(m, .95, clamp, spec=.45)
    return cv


def ground(cv):
    """trodden bark mulch round the net (soft, noisy edge) under the net's cast shadow"""
    W, Hh = int((cv.u1 - cv.u0) * OP), int((cv.v1 - cv.v0) * OP)
    yy, xx = np.mgrid[0:Hh, 0:W].astype(np.float32); u = xx / OP + cv.u0; v = yy / OP + cv.v0
    # a ground ellipse: world x = u - .46 z, z = -v / .30 -> ellipse in (x, z)
    z = -v / .30; x = u - .46 * z
    d = np.sqrt((x / (RX + 9)) ** 2 + (z / (RZ + 9)) ** 2); n = fbm(u * .22, v * .5, 3)
    a = np.clip((1.04 - d + (n - .5) * .32) * 4.0, 0, 1) * .92
    chips = fbm(u * 1.6 + 5, v * 3.2, 3); fine = fbm(u * 4.5, v * 9, 2)
    mc = hexc('#9C7A55') * (1 - .35 * (chips[..., None] - .5)) * (.9 + .2 * fine[..., None])
    trod = np.clip(1 - d * 1.15, 0, 1)[..., None] * .18                    # worn paler where children land
    mc = mc * (1 - trod) + hexc('#B59A74') * trod
    sh = cv.shadow(OP, blur=1.5, strength=.46)
    sc = hexc('#2E3A1E')
    col = mc * a[..., None] * (1 - sh[..., None]) + sc * sh[..., None] * (1 - a[..., None]) + sc * sh[..., None] * a[..., None] * .0
    al = np.clip(a + sh * (1 - a), 0, 1)
    col = np.where(al[..., None] > 0, (mc * a[..., None] * (1 - sh[..., None]) + sc * sh[..., None]) / np.maximum(al[..., None], 1e-3), 0)
    return Image.fromarray((np.clip(np.dstack([col, al]), 0, 1) * 255).astype(np.uint8), 'RGBA')


cv = build()
body = cv.render(OP)
gr = ground(cv)
ax, ay = ANCHOR; u0, v0 = BOX[0], BOX[1]
bb = body.getbbox(); gb = gr.getbbox()
body.crop(bb).save(f'{OUT}/climbing-net.webp', quality=90, method=6)
gr.crop(gb).save(f'{OUT}/climbing-net-ground.webp', quality=86, method=6)
pos = lambda b: [round(ax + u0 + b[0] / OP, 3), round(ay + v0 + b[1] / OP, 3), round((b[2] - b[0]) / OP, 3), round((b[3] - b[1]) / OP, 3)]
meta = dict(ay=ay, body=pos(bb), ground=pos(gb))
json.dump(meta, open(f'{OUT}/climbing-net.json', 'w'), indent=4)
print(meta)
