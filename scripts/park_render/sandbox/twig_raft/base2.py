# paint the lolly sticks out of the moat: the moat runs level here, so every masked pixel is copied from the same row further
# left or right (outside the mask), with the two donors cross-faded and the edge of the patch feathered
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
im = np.asarray(Image.open('orig.webp').convert('RGBA'), np.float32)
H, W = im.shape[:2]
poly = [(810, 568), (826, 558), (896, 553), (908, 558), (956, 628), (954, 642), (880, 656), (862, 652)]
m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).polygon(poly, fill=255)
mask = ndi.binary_dilation(np.asarray(m) > 0, iterations=4)
out = im.copy()
# the moat climbs a little to the right: find the top of the water on clear columns and fit a line
r, g, b_ = im[..., 0], im[..., 1], im[..., 2]
water = (b_ > r - 6) & (b_ > 80)
tops = []
for x in list(range(640, 800, 4)) + list(range(965, 1060, 4)):
    col = np.nonzero(water[560:680, x])[0]
    if len(col) > 20: tops.append((x, 560 + col.min()))
tx, ty = np.array(tops).T; k, c = np.polyfit(tx, ty, 1)
print('moat top: slope', round(k, 4), 'points', len(tops))
ys, xs = np.nonzero(mask)
Lp = im[np.clip(ys + int(round(k * -160)), 0, H - 1), xs - 160]              # the moat 160 px to the left
Rp = im[np.clip(ys + int(round(k * 110)), 0, H - 1), np.clip(xs + 110, 0, W - 1)]   # and 110 px to the right
t = np.zeros((len(xs), 1))                                                   # left donor only (the raft hides the far left seam)
out[ys, xs] = Lp * (1 - t) + Rp * t
# keep the donor's ripples but take the light and colour of the surroundings (normalized blur of what is outside the mask)
keep = ~mask; sg = (6, 6)
src = np.dstack([ndi.gaussian_filter(im[..., i], sg) for i in range(3)])     # the light around the patch, smoothed
lp_t = src.copy()
for y_, x_ in zip(*np.nonzero(mask)):                                       # interpolate along the moat (its slope k), not across it
    def walk(st):
        x = x_
        while True:
            x += st; yy = int(round(y_ + k * (x - x_)))
            if not mask[yy, x]: return x, yy
    (xa, ya), (xb, yb) = walk(-1), walk(1)
    t = (x_ - xa) / (xb - xa)
    lp_t[y_, x_] = src[ya, xa] * (1 - t) + src[yb, xb] * t
lp_d = np.dstack([ndi.gaussian_filter(out[..., i], sg) for i in range(3)])
out[..., :3] = np.where(mask[..., None], out[..., :3] - lp_d + lp_t, out[..., :3])
f = ndi.gaussian_filter(mask.astype(np.float32), 2.0)[..., None]
res = im * (1 - f) + out * f
Image.fromarray(np.clip(res, 0, 255).astype(np.uint8), 'RGBA').save('base2.png')
