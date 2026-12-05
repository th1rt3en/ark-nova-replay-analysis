"""Take the old grey pad of the Observation Tower out of the painted ground (the rendered rock replaces it); the path keeps
its course and ends where the rock's steps begin. python erase_tower_pad.py IN.webp OUT.webp END_X"""
import sys, numpy as np
from PIL import Image
src, dst, END_X = sys.argv[1], sys.argv[2], float(sys.argv[3])
im = Image.open(src); icc = im.info.get('icc_profile')
a = np.asarray(im.convert('RGBA')).astype(np.float32)
K = im.width / 1820                                     # image px per map unit; the image lies at (112, 298)
H, W = a.shape[:2]
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
mx, my = xx / K + 112, yy / K + 298
# the pad (its sandy rim included)
e = ((mx - 430) / 84) ** 2 + ((my - 398) / 40) ** 2
inpad = np.clip((1.12 - e) / .12, 0, 1)                 # 1 inside, feathered to 0 at the rim
# the path's corridor (the old centre line), kept from END_X on, feathered over 8 units
t = np.linspace(0, 1, 400)[:, None]
P0, P1, P2, P3 = np.array([604, 490]), np.array([552, 453]), np.array([487, 416]), np.array([432, 403])
C = (1 - t) ** 3 * P0 + 3 * (1 - t) ** 2 * t * P1 + 3 * (1 - t) * t * t * P2 + t ** 3 * P3
d = np.full(mx.shape, 1e9, np.float32)
for cx, cy in C[::2]:
    d = np.minimum(d, np.hypot(mx - cx, my - cy))
keep = (d < 16) * np.clip((mx - END_X) / 8 + .5, 0, 1)
rgb = a[..., :3]
sat = (rgb.max(-1) - rgb.min(-1)) / np.maximum(rgb.max(-1), 1)
grey = np.clip((.22 - sat) / .08, 0, 1)                 # the pad's grey (the path's oat is warmer)
wisp = np.hypot(mx - 487, my - 404) < 7                  # a corner of the pad's rim left over the path's end
grey = np.maximum(grey, wisp * np.clip((.4 - sat) / .1, 0, 1))
kill = np.maximum(inpad * (1 - keep), np.clip(inpad * 3, 0, 1) * grey)
a[..., 3] *= (1 - kill)
out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
out.save(dst, 'WEBP', quality=92, method=6, icc_profile=icc) if icc else out.save(dst, 'WEBP', quality=92, method=6)
i = np.argmin(np.abs(C[:, 0] - END_X)); print('path end at', C[i].round(1))
