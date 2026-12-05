"""Park Nova playground: give the mother koala the left koala's fur: colour, lightness and fur detail (koala-perch-one).
 - lightness: the broad shading histogram-matched to the left koala's (blurred lightness, CDF match), so lights and darks spread
   the same; the fine fur detail sharpened and scaled to the left koala's strength (its fine strokes are crisper);
 - colour (a, b): the left koala's mean colour at the same lightness;
 - the dark halo round her outline becomes fur, except where she touches the branch (right side) and sits (bottom), where the
   painted contact shade stays; (a cream bib under the chin, BIB, is off by default).
Step 2 of 2, after mother_sit_up.py (at the source's 308 x 284; FULL=1 keeps that size):
FULL=1 python mother_fur.py ../../../../web/assets/playground/koala-perch-one.webp sat.webp koala-mother-hug-source.webp
then python make_koalas.py (renders the 154 x 142 sprite from the source). Also: the nose toned as dark and even as the left
koala's (NX, NY), and a soft contact shade fills the gap that sitting up opened between her chin and the branch."""
import sys, numpy as np
from PIL import Image
from skimage import color
from scipy import ndimage
P, M, O = sys.argv[1:4]; BIB = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
import os; NX, NY = float(os.environ.get('NX', 89)), float(os.environ.get('NY', 37)); HALO = float(os.environ.get('HALO', 2.4)); SHARP = float(os.environ.get('SHARP', 1.6))
p = np.asarray(Image.open(P).convert('RGBA'), np.float64) / 255
m = np.asarray(Image.open(M).convert('RGBA'), np.float64) / 255
lp, lm = color.rgb2lab(p[..., :3]), color.rgb2lab(m[..., :3])
mp, mm = p[..., 3] > .97, ndimage.distance_transform_edt(m[..., 3] > .5) > 3 * m.shape[1] / 154
def split(L, a, s):
    w = ndimage.gaussian_filter(a, s); low = ndimage.gaussian_filter(L * a, s) / np.maximum(w, 1e-6); return low, L - low
K = m.shape[1] / 135.0                                    # mother px per displayed px
sp, sm = 2.5, 2.5 * K                              # the same blur at the size each is shown
lowp, detp = split(lp[..., 0], p[..., 3], sp)
lowm, detm = split(lm[..., 0], (m[..., 3] > .5).astype(float), sm)
q = np.linspace(0, 1, 201)
Lb = np.interp(lowm, np.quantile(lowm[mm], q), np.quantile(lowp[mp], q))
# fine detail: sharpen (the left koala's strokes are crisp), then the left koala's strength
_, fine_m = split(lm[..., 0], (m[..., 3] > .5).astype(float), .9 * K); _, fine_p = split(lp[..., 0], p[..., 3], .9)
det = detm + SHARP * fine_m
Ld = det * (detp[mp].std() / det[mm].std())
L = np.clip(Lb + Ld, 0, 100)
bins = np.linspace(0, 100, 41); c = (bins[:-1] + bins[1:]) / 2; idx = np.digitize(lp[..., 0][mp], bins) - 1
A = np.array([lp[..., 1][mp][idx == i].mean() if (idx == i).sum() > 15 else np.nan for i in range(40)])
B = np.array([lp[..., 2][mp][idx == i].mean() if (idx == i).sum() > 15 else np.nan for i in range(40)])
ok = ~np.isnan(A); a_ = np.interp(L, c[ok], A[ok]); b_ = np.interp(L, c[ok], B[ok])
# the cream bib under the chin (sprite px of the 154 x 142 mother, after the sitting-up warp: chin near (86, 47))
yy, xx = np.mgrid[0:m.shape[0], 0:m.shape[1]].astype(float) * (154.0 / m.shape[1])
bib = np.exp(-(((xx - 85) / 8.0) ** 2 + ((yy - 51) / 6.0) ** 2)) * BIB
L = L + bib * np.clip(82 - L, 0, None) * .55; a_ = a_ * (1 - .5 * bib); b_ = b_ + bib * 3
# the nose, eyes and claws keep their own darkness (the fur mapping would lift them to grey)
dark = np.clip((34 - ndimage.gaussian_filter(lm[..., 0], .6 * K)) / 12, 0, 1)
# the nose: as dark and even as the left koala's (its painted highlight on the bridge toned down)
nose = np.clip(1.6 - np.hypot((xx - NX) / 5.2, (yy - NY) / 6.2) * 1.6, 0, 1)
dark = np.maximum(dark, nose)
lm = lm.copy(); lm[..., 0] = lm[..., 0] * (1 - nose) + np.minimum(lm[..., 0], 26 + .35 * (lm[..., 0] - 26)) * nose
L = L * (1 - dark) + np.minimum(lm[..., 0], L) * dark; a_ = a_ * (1 - dark) + lm[..., 1] * dark; b_ = b_ * (1 - dark) + lm[..., 2] * dark
rgb = np.clip(color.lab2rgb(np.stack([L, a_, b_], -1)), 0, 1)
# contact shade kept only toward the branch (right) and under her (bottom); elsewhere the edge is fur
contact = np.clip((xx - 80) / 6, 0, 1) + np.clip((yy - 118) / 8, 0, 1)   # the branch side (face, chin and arm against it) and under her
keep = (np.clip((.92 - m[..., 3]) / .4, 0, 1) * np.clip(contact, 0, 1))[..., None]
out = rgb * (1 - keep) + m[..., :3] * keep
# the dark halo outside the fur: its opacity drops away from the branch, so no dark outline remains on the free side
inside = ndimage.distance_transform_edt(m[..., 3] > .5) * (154.0 / m.shape[1])
free = 1 - np.clip(contact, 0, 1)
alpha = m[..., 3] * (1 - free + free * np.clip((inside - HALO) / 1.3, 0, 1))   # cut the 2-3 px dark rim off the free side
# sitting up lifted her chin off the branch: a soft contact shade fills the gap between chin, neck and the branch (as the
# painted shade did before), so the pale bark does not shine through next to her face
outside = ndimage.distance_transform_edt(m[..., 3] < .5) * (154.0 / m.shape[1])
zone = np.clip((xx - 86) / 4, 0, 1) * np.clip((yy - 14) / 4, 0, 1) * np.clip((66 - yy) / 4, 0, 1) * np.clip((107 - xx) / 3, 0, 1)
sa = .78 * np.exp(-outside / 2.6) * zone * (outside > 0)
shade = np.array([.18, .15, .11])
na = sa + alpha * (1 - sa)
out = (shade * sa[..., None] * (1 - alpha[..., None]) + out * alpha[..., None]) / np.maximum(na, 1e-6)[..., None]
alpha = na
im = Image.fromarray((np.concatenate([np.clip(out, 0, 1), alpha[..., None]], -1) * 255 + .5).astype(np.uint8))
if im.width != 154 and not os.environ.get("FULL"): im = im.resize((154, 142), Image.LANCZOS)
im.save(O, lossless=True)
