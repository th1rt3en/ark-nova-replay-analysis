# The arcade floor (web/assets/arcade/floor.webp): the carpet tile carpet_flat.png (from the first arcade render) warped onto the floor plane
# of the camera in web/js/arcade_hall.js (f, HZ, CX, EYE, the wall at z 660, the camera at x -20). Run: python scripts/park_render/arcade_hall/floor.py
import numpy as np, io, os
HERE = os.path.dirname(os.path.abspath(__file__))
from PIL import Image
f, HZ, CX, EYE, WALLZ = 1300, 325, 800, 160, 660
SS = 2                                  # output pixels per scene unit
Y0, Y1 = 620, 900
tex = np.asarray(Image.open(os.path.join(HERE, 'carpet_flat.png')).convert('RGB')).astype(np.float32) / 255
TH, TW = tex.shape[:2]
K = 3.2                                 # texture px per cm
W, H = 1600 * SS, (Y1 - Y0) * SS
acc = np.zeros((H, W, 3), np.float32)
N = 3                                   # supersampling
for i in range(N):
    for j in range(N):
        sy = Y0 + (np.arange(H)[:, None] + (i + .5) / N) / SS
        sx = (np.arange(W)[None, :] + (j + .5) / N) / SS
        Z = f * EYE / np.maximum(sy - HZ, 1e-3)
        X = (sx - CX) * Z / f - 20
        u = (X * K + 600) % (2 * TW); v = (Z * K) % (2 * TH)
        u = np.where(u >= TW, 2 * TW - u - 1e-3, u); v = np.where(v >= TH, 2 * TH - v - 1e-3, v)
        u0 = u.astype(int); v0 = v.astype(int); fu = (u - u0)[..., None]; fv = (v - v0)[..., None]
        u0 = np.clip(u0, 0, TW - 1); v0 = np.clip(v0, 0, TH - 1); u1 = np.minimum(u0 + 1, TW - 1); v1 = np.minimum(v0 + 1, TH - 1)
        c = tex[v0, u0] * (1 - fu) * (1 - fv) + tex[v0, u1] * fu * (1 - fv) + tex[v1, u0] * (1 - fu) * fv + tex[v1, u1] * fu * fv
        acc += np.broadcast_to(c, (H, W, 3))
acc /= N * N
sy = Y0 + (np.arange(H)[:, None] + .5) / SS
Z = f * EYE / np.maximum(sy - HZ, 1e-3)
dark = np.clip(1.05 - (Z - 440) / 220 * .35, .6, 1.05)          # the floor gets a little darker toward the wall
rgb = np.clip(acc * dark[..., None], 0, 1)
alpha = (Z <= WALLZ + .5).astype(np.float32)
img = np.dstack([rgb, np.broadcast_to(alpha[..., None], (H, W, 1))])
im = Image.fromarray((img * 255).astype(np.uint8), 'RGBA')
im.save(os.path.join(HERE, '..', '..', '..', 'web', 'assets', 'arcade', 'floor.webp'), 'WEBP', quality=86)
