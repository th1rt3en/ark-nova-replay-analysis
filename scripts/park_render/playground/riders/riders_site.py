"""Park Nova, Adventure Playground: the three spring riders (zebra, ibex, tapir) for the start page.
python riders_site.py [OUTDIR] -> rider-<animal>-frames.webp (the rocking frames in a grid), rider-<animal>-shadow.webp (its moving
shadow, one frame per rock), rider-<animal>-ground.webp (the worn earth round the base) and riders.json (landing.js PLAYGROUND_EQUIP).
Frames go from nose up (-AMP) to nose down (+AMP); 3 px per map unit; rendered by rider3d.py (+ boards.py, zstripes.py, equiplib.py)."""
import sys, os, json, math, numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rider3d as R3
from equiplib import fbm, hexc

OUT = sys.argv[1] if len(sys.argv) > 1 else 'site'; os.makedirs(OUT, exist_ok=True)
RIDERS = dict(zebra=dict(anchor=(995, 676), phi=-15), ibex=dict(anchor=(1052, 700), phi=195), tapir=dict(anchor=(1112, 672), phi=-15))
N, AMP, OP, COLS = 11, 7.0, 3, 6
only = os.environ.get('ONLY')


def earth(cv):
    W, H = int((cv.u1 - cv.u0) * OP), int((cv.v1 - cv.v0) * OP)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); u = xx / OP + cv.u0; v = yy / OP + cv.v0
    d = np.sqrt((u / 15.5) ** 2 + (v / 6.4) ** 2); n = fbm(u * .35, v * .7, 3)
    a = np.clip((1.05 - d + (n - .5) * .55) * 2.0, 0, 1) * .85
    ec = hexc('#A9865E') * (.9 + .2 * fbm(u * 1.2, v * 1.2, 3))[..., None]
    return np.dstack([ec, a])


def shadow(cv):
    sh = cv.shadow(OP, blur=1.6, strength=.42)
    return np.dstack([np.broadcast_to(hexc('#2E3A1E'), sh.shape + (3,)), sh])


def union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def grid(ims, bb):
    fw, fh = bb[2] - bb[0], bb[3] - bb[1]; rows = math.ceil(len(ims) / COLS)
    G = Image.new('RGBA', (COLS * fw, rows * fh), (0, 0, 0, 0))
    for k, im in enumerate(ims): G.paste(im.crop(bb), ((k % COLS) * fw, (k // COLS) * fh))
    return G, fw, fh, rows


meta = json.load(open(f'{OUT}/riders.json')) if os.path.exists(f'{OUT}/riders.json') else {}
for a, r in RIDERS.items():
    if only and a != only: continue
    bodies, shadows = [], []
    for i in range(N):
        cv = R3.build(a, r['phi'], th=math.radians(-AMP + 2 * AMP * i / (N - 1)))
        bodies.append(cv.render(OP)); shadows.append(Image.fromarray((np.clip(shadow(cv), 0, 1) * 255).astype(np.uint8), 'RGBA'))
        if i == 0: ground = Image.fromarray((np.clip(earth(cv), 0, 1) * 255).astype(np.uint8), 'RGBA')
        print(a, i, flush=True)
    u0, v0 = R3.BOX[0], R3.BOX[1]; ax, ay = r['anchor']
    bb = union([b.getbbox() for b in bodies]); G, fw, fh, rows = grid(bodies, bb)
    G.save(f'{OUT}/rider-{a}-frames.webp', quality=88, method=6)
    sb = union([s.getbbox() for s in shadows]); S, sw, shh, srows = grid(shadows, sb)
    S.save(f'{OUT}/rider-{a}-shadow.webp', quality=85, method=6)
    gb = ground.getbbox(); ground.crop(gb).save(f'{OUT}/rider-{a}-ground.webp', quality=85, method=6)
    pos = lambda b: (round(ax + u0 + b[0] / OP, 3), round(ay + v0 + b[1] / OP, 3), round((b[2] - b[0]) / OP, 3), round((b[3] - b[1]) / OP, 3))
    x, y, w, h = pos(bb); gx, gy, gw, gh = pos(gb); sx, sy, sw_, sh_ = pos(sb)
    meta[f'rider-{a}'] = dict(ay=ay, x=x, y=y, w=w, h=h, fw=fw, fh=fh, cols=COLS, rows=rows, n=N, ground=[gx, gy, gw, gh],
                              shadow=dict(x=sx, y=sy, w=sw_, h=sh_, fw=sw, fh=shh, cols=COLS, rows=srows, n=N))
    json.dump(meta, open(f'{OUT}/riders.json', 'w'), indent=4)
