"""The foot of gum-tree.webp: the render's foot (rows 790+ of the picture, x 300-900, feathered) is put into a base picture, the
roots' soil line is smoothed (no notches or spikes) and a thin contact shadow is laid on the ground under them.
GUM_PART=tree python paint_gum.py tree.png, then python gum_roots.py crop.png tree.png gum-tree.webp, crop.png being tree.png
cropped to (299, 564, 1651, 1491): since gum7 (the fork cabin) the whole picture is the render. (Before it, the base was the
shipped picture in _backup_before_gum_roots_2026-11-25.) GUM_PPU: the PPU the render was made at (6 for the shipped picture: every
position and size below is in PPU 3 pixels and scaled by GUM_PPU / 3; the crop is then (598, 1128, 3302, 2982))."""
import os, sys, numpy as np
Z = int(os.environ.get('GUM_PPU', 3)) // 3                # the picture's scale against the PPU 3 one (px values below are at PPU 3)
from PIL import Image
from scipy import ndimage as ndi
o = np.asarray(Image.open(sys.argv[1]).convert('RGBA'), np.float32)
t = np.asarray(Image.open(sys.argv[2]).convert('RGBA').crop((299 * Z, 564 * Z, (299 + 1352) * Z, (564 + 927) * Z)), np.float32)
m = np.zeros(o.shape[:2], np.float32); m[790 * Z:, 300 * Z:900 * Z] = 1; m = ndi.gaussian_filter(m, 5 * Z)
out = o * (1 - m[..., None]) + t * m[..., None]
A = out[..., 3] / 255; rgb = out[..., :3]
yy, xx = np.mgrid[0:A.shape[0], 0:A.shape[1]] / Z
wood = ndi.binary_dilation((A > .5) & (rgb[..., 0] - rgb[..., 2] > 22) & (rgb[..., 0] > 60), iterations=3 * Z) & ((xx < 450) | ((xx > 600) & (xx < 640)))
zone = (yy >= 830) & (xx > 300) & (xx < 900) & ~wood
# the soil line: notches filled, spikes taken off (alpha median), new pixels get the bark round them
As = np.where(zone, ndi.median_filter(A, size=7 * Z), A)
As = np.where(zone, ndi.gaussian_filter(As, .6 * Z), As)
w = (A > .6).astype(np.float32); fill = np.dstack([ndi.gaussian_filter(rgb[..., c] * w, 2.5 * Z) for c in range(3)]) / (ndi.gaussian_filter(w, 2.5 * Z)[..., None] + 1e-4)
new = zone & (As > A + .05)
rgb = np.where(new[..., None], fill * .8, rgb)          # (the filled notch is low on the root: in its soil shade)
# a thin contact shadow on the ground just under the roots
body = (As > .5) & zone
under = np.zeros_like(body)
for k in range(1, 5 * Z + 1): under |= np.roll(body, k, axis=0)
sh = np.where(~body & under & zone, .4 * np.exp(-ndi.distance_transform_edt(~body) / (1.7 * Z)), 0)
S_rgb = np.array([46, 30, 18], np.float32)
A2 = As + sh * (1 - As)
rgb = (rgb * As[..., None] + S_rgb * (sh * (1 - As))[..., None]) / np.maximum(A2, 1e-4)[..., None]
res = np.dstack([rgb, A2 * 255])
Image.fromarray(np.clip(res + .5, 0, 255).astype(np.uint8), 'RGBA').save(sys.argv[3], quality=92, method=6)
