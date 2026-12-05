"""Park Nova playground, the right koala (the mother with her joey): she sits up a little, head and shoulders lifted (HEAD_UP 5
sprite px of the 154 x 142 sprite), back drawn up; paws on the branch, feet, joey and far paw stay put. Works at any size of the
art (the points are in the 154 x 142 sprite and scaled). Step 1 of 2, then mother_fur.py:
python mother_sit_up.py koala-mother-hug-source.webp sat.webp 5   (koala-mother-hug-source.webp as it was before: the backup in
_backup_before_arcade_svg_20261129/, or make_koalas.py --rebuild-mother-source)"""
import sys, numpy as np
from PIL import Image
from skimage.transform import PiecewiseAffineTransform, warp
I, O = sys.argv[1], sys.argv[2]; H = float(sys.argv[3]) if len(sys.argv) > 3 else 7
im = np.asarray(Image.open(I).convert('RGBA'), np.float64) / 255
h, w = im.shape[:2]; k = w / 154.0
# (x, y) in the 154 x 142 sprite: where a point is now -> where it goes
fixed = [(0, 0), (153, 0), (0, 141), (153, 141), (76, 0), (0, 70), (153, 70), (76, 141),
         (110, 62), (102, 60), (114, 68), (100, 72),            # the near paw on the branch
         (128, 32), (134, 28), (124, 38),                        # the far paw
         (60, 115), (72, 112), (40, 118), (25, 110),             # feet and haunch on the limb
         (72, 86), (78, 90), (66, 92), (14, 95), (18, 80), (30, 100), (50, 100)]  # joey, the low back and thigh
moved = [((90, 38), (-1.5, -H)), ((70, 30), (-2, -H)), ((60, 22), (-2, -H)), ((100, 22), (-1, -H)), ((86, 48), (-1, -H * .85)),   # head
         ((100, 45), (-.5, -H * .7)), ((55, 52), (-1.5, -H * .7)), ((45, 50), (-2, -H * .6)),                                   # neck, shoulders
         ((35, 60), (-2, -H * .45)), ((25, 70), (-1.5, -H * .25)), ((70, 62), (-1, -H * .5)), ((85, 68), (0, -H * .3))]          # back, chest, arm
fixed = [(x if x < 153 else 153, y if y < 141 else 141) for x, y in fixed]
src = np.array(fixed + [p for p, _ in moved], float); dst = np.array(fixed + [(p[0] + d[0], p[1] + d[1]) for p, d in moved], float)
src *= k; dst *= k; src = np.where(src >= [w - 1, h - 1], [w - 1, h - 1], src); dst = np.where(dst >= [w - 1, h - 1], [w - 1, h - 1], dst)
t = PiecewiseAffineTransform.from_estimate(dst, src)            # output -> input
out = np.stack([warp(im[..., c], t, output_shape=(h, w), order=3, mode='constant', cval=0) for c in range(4)], -1)
Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8)).save(O, lossless=True)
