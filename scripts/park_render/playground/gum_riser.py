"""Park Nova playground gum: the thin branch that rises from the low swing limb (sec(D, 22) in paint_gum.py), repainted below the
crown so that it grows out of the limb: an opaque branch behind the limb, joined to the limb's top by a smooth fillet (a smooth
union of the two silhouettes, filled with the branch's bark and a soft crease shade), so neither outline runs across the other.
Paints into the shipped gum-tree.webp (a crop of paint_gum.py's canvas at (299, 564)).
python gum_riser.py IN.webp OUT.webp   (IN = the output of gum_roots.py, the picture before any riser change; GUM_PPU as for
paint_gum.py, 6 for the shipped picture; run in this folder; the steps are in paint_gum.py's docstring)"""
import os, sys, numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage
HERE = os.path.dirname(os.path.abspath(__file__))
SRC, DST = sys.argv[1], sys.argv[2]; PID = 7
Z = int(os.environ.get('GUM_PPU', 3)) / 3                 # the picture's scale against the PPU 3 one (px values below are at PPU 3)
FIL = float(os.environ.get('FIL', 9)) * Z        # fillet size
code = open(os.path.join(HERE, 'paint_gum.py')).read()
code = code[:code.index('# ------------------------------------------------------------------------------------------------ the tree\n')]
sys.argv = ['paint_gum.py', 'unused.png']; exec(code)
OX, OY, PW, PH = round(299 * Z), round(564 * Z), round(1352 * Z), round(927 * Z)

def run():
    CAN[...] = 0
    for _, f in sorted(ITEMS, key=lambda t: -t[0]): f()
    a = CAN[..., 3:].copy(); rgb = np.where(a > 1e-4, CAN[..., :3] / np.maximum(a, 1e-4), 0)
    img = Image.fromarray((np.concatenate([np.clip(rgb, 0, 1), a], -1) * 255).astype(np.uint8), 'RGBA').resize((W // SS, H // SS), Image.LANCZOS)
    ITEMS.clear(); return np.asarray(img, np.float32)[OY:OY + PH, OX:OX + PW] / 255

ctrl = [(4, 64, -6), (-34, 76, -12), (-78, 82, -20), (-128, 92, -26), (-160, 104, -28)]
dp = spline(ctrl, 34); P0 = np.asarray(ctrl[0], float); dn = nz(np.asarray(ctrl[1], float) - P0); dp = np.vstack([P0 - dn * 6, dp])
D = dp[1:]; p0 = D[22]
old = spline([p0] + [p0 + np.array(c) for c in [(-12, 30, 6), (-24, 58, 14)]], 22)
ob = np.vstack([p0 - nz(old[1] - old[0]) * 4, old])
limb(ob, taper(len(ob), 4, 1.2, .9), 18, cap0=False, fade_start=3.5); mask_old = run()[..., 3]
limb(dp, taper(len(dp), 11 * 1.08, 3.2, .8), 5, cap0=False, fade_start=14); Dimg = run()          # the swing limb, as shipped
# the branch: from the limb's centre line (hidden by the limb), a slight bow, onto the old branch's line in the crown
path = spline([p0, p0 + [.9, 6.0, .3], p0 + [-2.6, 14.4, 2.2], old[9], old[11], old[14], old[18], old[24]], 40)
y_ = path[:, 1] - p0[1]
rad = np.interp(y_, [0, 6, 9, 13, 22.6, 25.0, 58], [4.6, 4.2, 3.6, 3.2, 2.77, 2.55, 1.2])
limb(path, rad, PID, cap0=False); Rimg = run()

aD, aR = Dimg[..., 3], Rimg[..., 3]
inD, inR = aD > .5, aR > .5
sd = lambda m: ndimage.distance_transform_edt(~m) - ndimage.distance_transform_edt(m)    # signed distance, < 0 inside
dD, dR = sd(inD), sd(inR)
h = np.clip(.5 + .5 * (dR - dD) / FIL, 0, 1); su = dR * (1 - h) + dD * h - FIL * h * (1 - h)   # smooth union (polynomial smin)
yy, xx = np.mgrid[0:PH, 0:PW].astype(np.float32) / Z     # (in PPU 3 px)
near = (xx > 200) & (xx < 330) & (yy > 560) & (yy < 640)
# the fillet (outside both) and, under the branch and the fillet, the limb's top edge band: painted with the branch's bark,
# fully over the edge and fading out 4 px down into the limb, so the limb's outline stops at the branch
reach = (su < .5) & (dR < FIL * 2.2)
fil = near & reach & (dD > -4.5 * Z)
_, (iy, ix) = ndimage.distance_transform_edt(~inR, return_indices=True)
fc = np.where(inR[..., None], Rimg[..., :3], Rimg[iy, ix, :3] * (.86 + .14 * np.clip(-su / FIL, 0, 1))[..., None])
fa = np.clip(.5 - su, 0, 1) * np.clip((dD + 4.5 * Z) / (3.5 * Z), 0, 1) * fil
fa = np.asarray(Image.fromarray((fa * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.7 * Z)), np.float32) / 255 * near

# layers: branch behind the limb, the limb, then the fillet over the limb's top edge
def over_(top, ta, bot, ba):
    oa = ta + ba * (1 - ta); return (top * ta[..., None] + bot * ba[..., None] * (1 - ta[..., None])) / np.maximum(oa, 1e-4)[..., None], oa
c, a = over_(Dimg[..., :3], aD, Rimg[..., :3], aR)
c, a = over_(fc, fa, c, a)
ship = np.asarray(Image.open(SRC).convert('RGBA'), np.float32) / 255
w = (np.clip((yy - 516) / 12, 0, 1) * (xx > 200) * (xx < 330))[..., None]
om = np.asarray(Image.fromarray((np.clip(mask_old * 4, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(int(5 * Z) | 1)), np.float32)[..., None] / 255
ba = ship[..., 3:] * (1 - om)
na = a[..., None]; fa2 = na + ba * (1 - na)
frgb = (c * na + ship[..., :3] * ba * (1 - na)) / np.maximum(fa2, 1e-4)
oa = ship[..., 3:] * (1 - w) + fa2 * w
orgb = (ship[..., :3] * ship[..., 3:] * (1 - w) + frgb * fa2 * w) / np.maximum(oa, 1e-4)
Image.fromarray((np.concatenate([np.clip(orgb, 0, 1), oa], -1) * 255).astype(np.uint8), 'RGBA').save(DST, quality=92, method=6)
print('ok', DST)
