"""Paint a short path from the Grand Loop up to the playground's south gate into the ground picture: a stretch of the
loop's own painted path (cut from its straight part east of the entrance), turned upright, its top end feathered.
python add_gate_path.py IN.webp OUT.webp"""
import sys, numpy as np
from PIL import Image
src, dst = sys.argv[1:3]
im = Image.open(src); icc = im.info.get('icc_profile'); K = im.width / 1820
px = lambda x, y: (int(round((x - 112) * K)), int(round((y - 298) * K)))
a, b = px(1004, 859), px(1064, 899)
piece = im.convert('RGBA').crop(a + b).rotate(90, expand=True)                 # now 40 wide, 60 long, upright
arr = np.asarray(piece).astype(np.float32)
H = arr.shape[0]
yy = np.arange(H)[:, None] / H                                                  # 0 at the top (the gate), 1 at the loop
arr[..., 3] *= np.clip(yy / .2, 0, 1) ** 1.4                                    # the end at the gate fades into the lawn
piece = Image.fromarray(arr.clip(0, 255).astype(np.uint8), 'RGBA')
base = im.convert('RGBA')
cx, top = px(960, 806)
base.alpha_composite(piece, (cx - piece.width // 2, top - int(2 * K)))
base.save(dst, 'WEBP', quality=92, method=6, icc_profile=icc) if icc else base.save(dst, 'WEBP', quality=92, method=6)
print('gate path at', cx, top, piece.size)
