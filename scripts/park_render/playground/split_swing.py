"""Park Nova, Adventure Playground: lift the tyre swing out of gum-tree.webp so it can sway (web/js/park-playground-motion.js).
python split_swing.py  (needs GUM_PART=tree python paint_gum.py tree.png first, in this folder)
The shipped tree picture keeps its hand-darkened rope: the swing layer is taken from it (pixels that differ from the render
without the swing, in a corridor along the rope and round the tyre); behind it the swing-free render fills in.
Writes web/assets/playground/gum-tree.webp (the tree without the swing) and gum-swing.webp (the rope and tyre, cropped
160..256 x 600..846 px of the tree picture: map x 898, y 504, 32 x 82; the knot = map (910.06, 505.88))."""
import os, numpy as np
from PIL import Image, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); WEB = os.path.join(HERE, '..', '..', '..', 'web', 'assets', 'playground')
SRC = os.environ.get('GUM_SHIPPED', os.path.join(HERE, 'gum-tree-with-swing.webp'))   # the tree picture as shipped before the split (?v=gum3)
o = np.asarray(Image.open(SRC).convert('RGBA'), float)
full = Image.open(os.path.join(HERE, 'tree.png')).convert('RGBA')
t = np.asarray(full.crop((299, 564, 299 + 1352, 564 + 927)), float)      # the shipped picture is this crop of paint_gum's canvas
d = np.abs(o - t).max(-1); yy, xx = np.mgrid[0:d.shape[0], 0:d.shape[1]].astype(float)
P = np.array([196.18, 605.63]); Q = np.array([204., 760.]); v = Q - P
tt = np.clip(((xx - P[0]) * v[0] + (yy - P[1]) * v[1]) / (v @ v), 0, 1); dist = np.hypot(xx - P[0] - tt * v[0], yy - P[1] - tt * v[1])
zone = ((dist < 7) & (yy > 604)) | (np.hypot((xx - 205) / 48, (yy - 797) / 52) < 1)
m = (d > 28) & zone
m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)), float) / 255 * zone
soft = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1)), float) / 255
sw = o.copy(); sw[..., 3] *= m
tr = o * (1 - soft[..., None]) + t * soft[..., None]
Image.fromarray(np.clip(tr, 0, 255).astype(np.uint8), 'RGBA').save(os.path.join(WEB, 'gum-tree.webp'), quality=92, method=6)
Image.fromarray(np.clip(sw, 0, 255).astype(np.uint8), 'RGBA').crop((160, 600, 256, 846)).save(os.path.join(WEB, 'gum-swing.webp'), quality=92, method=6)
