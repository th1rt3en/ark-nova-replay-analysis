"""The twig raft over the moat, refined: lies on both banks, its ends pressed into the sand, a little sand on the twigs, the water
darkened under it and catching a thin light line along its edges; the twigs take some of the sand's colour and the picture's
softness and grain, so they belong to the painting."""
import math, numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi
import opts as O
from opts import SS, CX0, CY0, CX1, CY1, to_ss
D = np.array([30.0, 95.0]); D /= np.linalg.norm(D); P = np.array([D[1], -D[0]])
O.D, O.P = D, P
line_pts = O.line_pts

C0 = np.array([846.0, 606.0])
rng = np.random.default_rng(5)
base_full = Image.open('base2.png').convert('RGBA')
cv = O.Canvas(base_full)
B = np.asarray(cv.base, np.float32)
r_, g_, b_ = B[..., 0], B[..., 1], B[..., 2]
water = ndi.gaussian_filter(((b_ > r_ - 6) & (b_ > 80)).astype(np.float32), 1.0)


def base_at(p):
    x, y = int(np.clip(p[0] - CX0, 0, cv.w - 1)), int(np.clip(p[1] - CY0, 0, cv.h - 1))
    return B[y, x, :3]


# ---- the twigs (layout of option B, a bit fuller, ends staggered, every one long enough to rest on both banks)
twigs = []
offs = np.linspace(-34, 34, 8) + rng.uniform(-1.2, 1.2, 8)
for k, off in enumerate(offs):
    l0, l1 = -rng.uniform(50, 57), rng.uniform(53, 61)
    pts = line_pts(C0 + P * off, l0, l1, 1.1, rng)
    w = rng.uniform(8.0, 10.5)
    col = np.array([(118, 86, 58), (132, 100, 66), (112, 84, 60), (126, 96, 70)][k % 4], float) * rng.uniform(.94, 1.06)
    twigs.append((pts, w, col))
# paint in an order that lets some overlap their neighbours
for pts, w, col in twigs:
    cv.stick(pts, w, w * .78, col, rng, ends=(rng.choice(['cut', 'broken']), rng.choice(['broken', 'cut'])), knots=0, grain=6,
             inner=(196, 160, 112), stubs=int(rng.random() < .3), lift=1.5)

# ---- render the layers ourselves (instead of Canvas.render) to add the integration passes
w, h = cv.w, cv.h
top = cv.top.resize((w, h), Image.LANCZOS)
ta = np.asarray(top, np.float32)
A = ta[..., 3:4] / 255
# 1. the twigs take some colour from what is around them (sand light bouncing up), the picture's softness and grain
amb = ndi.gaussian_filter(B[..., :3], (6, 6, 0))
tc = ta[..., :3] * .84 + amb * .16
tc = ndi.gaussian_filter(tc, (.6, .6, 0))
tc = tc * (1 + (rng.random((h, w, 1)) - .5) * .07)
A = ndi.gaussian_filter(A[..., 0], .55)[..., None]
# 2. shadows: the cast shadow (down right, soft) and a tight contact shadow right under the raft
foot = ndi.gaussian_filter(A[..., 0], 1.0)
cast = np.asarray(cv.shadow.filter(ImageFilter.GaussianBlur(2.4 * SS)).resize((w, h), Image.LANCZOS), np.float32) / 255
contact = np.clip(ndi.gaussian_filter(A[..., 0], 2.2) * 1.4, 0, 1)
shade = np.clip(cast * (.55 + .3 * water) + contact * .34, 0, .72)
ground = B[..., :3].copy()
tint = np.array([.55, .6, .72]) * water[..., None] + np.array([.62, .55, .45]) * (1 - water[..., None])  # bluish over water
ground = ground * (1 - shade[..., None]) + ground * tint * shade[..., None]
# 3. water: a thin light line where the twigs meet it (downstream, lower edge), and the water just beside them a touch darker
edge = np.clip(ndi.gaussian_filter(A[..., 0], 1.2) - A[..., 0], 0, 1)
low = np.roll(edge, 2, axis=0) * water
ground = ground + low[..., None] * np.array([70, 78, 84]) * .9
# 4. the ends pressed into the sand: sand drifts over the last pixels of each twig on both banks
img = ground * (1 - A) + tc * A
drift = Image.new('L', (w * SS, h * SS), 0); dd = ImageDraw.Draw(drift)
for pts, tw, col in twigs:
    for end, inward in ((pts[0], pts[1] - pts[0]), (pts[-1], pts[-2] - pts[-1])):
        d_ = inward / np.linalg.norm(inward)
        if water[int(np.clip(end[1] - CY0, 0, h - 1)), int(np.clip(end[0] - CX0, 0, w - 1))] > .3: continue
        for _ in range(9):
            c = end + d_ * rng.uniform(-1.5, 4.5) + P * rng.uniform(-.6, .6) * tw
            rr = rng.uniform(1.4, 3.2)
            X, Y = to_ss(c); dd.ellipse((X - rr * SS * 1.3, Y - rr * SS * .8, X + rr * SS * 1.3, Y + rr * SS * .8), fill=int(rng.uniform(150, 235)))
drift = ndi.gaussian_filter(np.asarray(drift.resize((w, h), Image.LANCZOS), np.float32) / 255, .7)
sand = amb * 1.0 * (1 + (rng.random((h, w, 1)) - .5) * .12)
dshade = np.roll(drift, -2, axis=0) * .25                                         # the drift's soft lower edge
img = img * (1 - drift[..., None]) + sand * drift[..., None]
# 5. a dusting of sand grains on the twigs, more toward the banks
spk = (rng.random((h, w)) < .018) * A[..., 0] * (1 - water * .8)
img = img * (1 - spk[..., None] * .5) + amb * spk[..., None] * .5
out = np.dstack([np.clip(img, 0, 255), B[..., 3:4]])
patch = Image.fromarray(out.astype(np.uint8), 'RGBA')
full = base_full.copy(); full.paste(patch, (CX0, CY0))
full.save('raft_full.png')
bg = Image.new('RGBA', full.size, (106, 146, 58, 255)); bg.alpha_composite(full)
bg.convert('RGB').crop((740, 500, 1020, 690)).resize((840, 570), Image.LANCZOS).save('raft_zoom.png')
