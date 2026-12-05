"""Park Nova, Reconstruction: touch-up of the hand-repainted moat (25 November 2026), run once on that picture.
python moat_touchup.py IN.webp OUT.webp
- the white dots along both banks of the moat: found as bright, unsaturated pixels in a band round the water, inpainted;
- the pale streak of the old water on the left tower's wall (box x 432-476, y 385-462 px): the wall's texture cloned from
  20 px to its right at the brightness the inpainting gives there.
The water is found as the large unsaturated grey-blue areas (the bucket is left out)."""
import numpy as np, cv2
from PIL import Image
import sys
SRC, DST = sys.argv[1], sys.argv[2]
im = np.asarray(Image.open(SRC).convert('RGBA')).copy(); rgb = im[..., :3].astype(np.float32); al = im[..., 3]
R, G, B = rgb[..., 0], rgb[..., 1], rgb[..., 2]
L = rgb.mean(-1)
sat0 = rgb.max(-1) - rgb.min(-1)
water = (sat0 < 48) & (L > 70) & (L < 200) & (al > 200)
water = cv2.morphologyEx(water.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
n, lab, st, _ = cv2.connectedComponentsWithStats(water)
big = np.zeros_like(water); 
for i in range(1, n):
    if st[i, cv2.CC_STAT_AREA] > 5000: big[lab == i] = 1
water = cv2.morphologyEx(big, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
water[:260, :330] = 0                                   # not the bucket
band = cv2.dilate(water, np.ones((11, 11), np.uint8)) & (1 - cv2.erode(water, np.ones((9, 9), np.uint8)))
med = cv2.medianBlur(rgb.astype(np.uint8), 9).astype(np.float32).mean(-1)
sat = rgb.max(-1) - rgb.min(-1)
dots = (band > 0) & (L > med + 14) & (sat < 70)
dots = cv2.dilate(dots.astype(np.uint8), np.ones((3, 3), np.uint8))
# the pale streak of old water on the left tower's wall
box = np.zeros_like(dots); box[385:462, 432:476] = 1
wall = np.median(L[400:450, 470:500])
smear = (box > 0) & (L > wall + 5) & (sat < sat[400:450, 470:500].mean() - 4) & (water == 0)
smear = cv2.morphologyEx(smear.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
smear = cv2.dilate(smear, np.ones((7, 7), np.uint8)) & box
mask = ((dots > 0) | (smear > 0)).astype(np.uint8) * 255
out = cv2.inpaint(np.ascontiguousarray(rgb.astype(np.uint8)), mask, 4, cv2.INPAINT_TELEA).astype(np.float32)
# give the filled pixels back some grain from nearby
rng = np.random.default_rng(3); grain = cv2.GaussianBlur(rng.normal(0, 6, L.shape).astype(np.float32), (0, 0), .7)
m = (mask > 0)
out[m] += grain[m][:, None]
# the streak: the wall's own texture cloned from beside it, at the brightness the inpainting gives there
sm = cv2.GaussianBlur(smear.astype(np.float32), (0, 0), 2.0); sm = np.clip(sm * 1.6, 0, 1)
clone = np.roll(rgb, -20, axis=1)
lo = lambda a: cv2.GaussianBlur(a, (0, 0), 4)
tex = clone - lo(clone) + lo(out)
out = out * (1 - sm[..., None]) + tex * sm[..., None]
res = im.copy(); res[..., :3] = np.clip(out, 0, 255).astype(np.uint8)
Image.fromarray(res).save(DST, quality=90, method=6) if DST.endswith('.webp') else Image.fromarray(res).save(DST)
print('dots px', int((dots > 0).sum()), 'smear px', int((smear > 0).sum()))
