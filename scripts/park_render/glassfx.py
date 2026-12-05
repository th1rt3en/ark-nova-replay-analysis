"""Lay the glass over a render: a cool tint, a sky gradient and soft diagonal reflection bands, only where a pane is frontmost.
python glassfx.py BASE  (reads BASE.png + BASE_glass.png, writes BASE_fx.png)"""
import sys, numpy as np
from PIL import Image, ImageFilter
B = sys.argv[1]
im = np.asarray(Image.open(B + '.png').convert('RGBA')).astype(np.float32) / 255
m = np.asarray(Image.open(B + '_glass.png').filter(ImageFilter.GaussianBlur(.6))).astype(np.float32) / 255
H, W = m.shape
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
s = max(W, H) / 900
t = (xx * .75 + yy) / s
band = np.clip(1 - np.abs(((t % 260) - 70) / 30), 0, 1) ** 1.5 * .55 + np.clip(1 - np.abs(((t % 260) - 118) / 9), 0, 1) * .45
sky = np.clip(1 - yy / H * 1.3, 0, 1)
refl = np.array([.80, .90, .97])
k = m * (.12 + .10 * sky + .32 * band)
rgb = im[..., :3] * (1 - k[..., None]) + refl * k[..., None]
rgb = rgb * (1 - m[..., None] * .05) + np.array([.0, .02, .05]) * m[..., None]
out = np.concatenate([np.clip(rgb, 0, 1), im[..., 3:]], -1)
Image.fromarray((out * 255 + .5).astype(np.uint8), 'RGBA').save(B + '_fx.png')
