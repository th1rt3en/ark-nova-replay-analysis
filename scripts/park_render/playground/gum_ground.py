"""Park Nova, Adventure Playground: worn earth for the grown gum (landing.js PLAYGROUND_GUM.k = 1.75).
The gum's roots now spread much wider and the tyre swing hangs further in: this paints trodden earth (the colour and grit of the
playground's other worn patches, with fallen twigs and bark strips) round the grown root flare and a little further left under the
swing, on both copies of the playground ground.
python gum_ground.py IN_DIR OUT_DIR   (IN_DIR has ground-tower.webp (2 px per map unit) and ground-tower@3.webp)"""
import sys, os, math, numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from equiplib import fbm

IN, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
BOX = (540, 370)                                   # the ground picture's top left corner (map)
# patches: (cx, cy, rx, ry) in map units, screen ellipses (the ground's oblique view is already in them)
PATCHES = [(1040, 597, 118, 27), (1118, 590, 52, 16), (968, 604, 40, 15), (872, 598, 27, 11.5)]
EARTH = np.array([222, 167, 112], np.float32) / 255


def layer(W, H, px):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); x = xx / px + BOX[0]; y = yy / px + BOX[1]
    n = fbm(x * .09, y * .2, 3); d = np.full((H, W), 9.0, np.float32)
    for cx, cy, rx, ry in PATCHES:
        d = np.minimum(d, np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2))
    a = np.clip((1.0 - d + (n - .5) * .45) / .22, 0, 1)                 # soft, ragged edge
    tuft = fbm(x * .9 + 7, y * 1.8, 2)
    a *= np.clip(1 - (tuft - .55) * 3.2 * (1 - np.clip((1 - d) * 3, 0, 1)), 0, 1)   # grass tufts break into the rim
    grit = fbm(x * 2.6, y * 5.0, 2); broad = fbm(x * .05 + 3, y * .1, 3)
    col = EARTH[None, None, :] * (1 + .10 * (broad[..., None] - .5) + .12 * (grit[..., None] - .5))
    return col, a


def twigs(img, px, seed=3):
    """fallen gum twigs and bark strips on the new earth"""
    rng = np.random.default_rng(seed); dr = ImageDraw.Draw(img, 'RGBA')
    for cx, cy, rx, ry in PATCHES:
        n = int(rx * ry / 22)
        for _ in range(n):
            t = rng.uniform(0, 2 * math.pi); r = math.sqrt(rng.uniform(0, 1)) * .92
            x, y = cx + math.cos(t) * rx * r, cy + math.sin(t) * ry * r
            L = rng.uniform(1.5, 4.2); a = rng.uniform(0, math.pi); dx, dy = math.cos(a) * L / 2, math.sin(a) * L * .45 / 2
            P = [((x - dx - BOX[0]) * px, (y - dy - BOX[1]) * px), ((x + dx - BOX[0]) * px, (y + dy - BOX[1]) * px)]
            w = max(1, int(rng.uniform(.35, .6) * px))
            dark = [(58, 42, 30), (74, 56, 40), (92, 80, 70)][int(rng.integers(3))]
            dr.line([(P[0][0], P[0][1] + px * .3), (P[1][0], P[1][1] + px * .3)], fill=(90, 60, 35, 70), width=w)   # its little shadow
            dr.line(P, fill=dark + (235,), width=w)
            if rng.random() < .5: dr.line([(P[0][0], P[0][1] - w * .4), (P[1][0], P[1][1] - w * .4)], fill=(170, 150, 120, 120), width=max(1, w // 2))


for name, px in (('ground-tower@3.webp', 3), ('ground-tower.webp', 2)):
    im = Image.open(os.path.join(IN, name)).convert('RGBA'); W, H = im.size
    base = np.asarray(im).astype(np.float32) / 255
    col, a = layer(W, H, px)
    out = base.copy(); out[..., :3] = base[..., :3] * (1 - a[..., None]) + col * a[..., None]
    res = Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8), 'RGBA')
    tw = Image.new('RGBA', res.size, (0, 0, 0, 0)); twigs(tw, px)
    m = Image.fromarray((np.clip(a * 1.4 - .3, 0, 1) * 255).astype(np.uint8))
    tw.putalpha(Image.fromarray((np.asarray(tw)[..., 3].astype(np.float32) * np.asarray(m, np.float32) / 255).astype(np.uint8)))
    res = Image.alpha_composite(res, tw)
    res.save(os.path.join(OUT, name), quality=90, method=6)
    print(name, res.size)
