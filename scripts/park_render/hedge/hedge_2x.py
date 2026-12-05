"""Park Nova: the flowering hedge (web/assets/park-plants/uncut-flowering-hedge.webp) at twice its resolution, looking the same.
1) Real-ESRGAN x2plus (ONNX, esrgan_onnx.py) upscales the colour (transparent pixels filled with the nearest leaf colour
   first, so no halo) and the alpha, in overlapping tiles; 2) back-projection: the 2x picture is corrected until scaling it
   back down (Lanczos) gives the original picture again (premultiplied), so at normal size it is the same picture and only
   the detail between its pixels is new.
python scripts/park_render/hedge/hedge_2x.py [IN.webp OUT_DIR]   (default: web/assets/park-plants/uncut-flowering-hedge.webp ->
web/assets/hedge-hd/c0..c9.webp: strips of 500 map units = 1500 px, the last one narrower; landing.js HEDGE_HD loads them while zoomed). Needs numpy, scipy, Pillow, onnxruntime and onnx (pip install onnxruntime onnx; no
torch). The model (Real-ESRGAN x2plus, 67 MB) is downloaded once into vendor/realesrgan/ (git-ignored) and turned into ONNX
there by esrgan_onnx.py. Edit the hedge on the 1x picture, then run this again."""
import os, sys, subprocess, urllib.request, numpy as np, onnxruntime as ort
from PIL import Image
from scipy import ndimage as ndi
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'web', 'assets', 'park-plants', 'uncut-flowering-hedge.webp')
dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'web', 'assets', 'hedge-hd')
TILE = 1500                                                               # px of the 2x picture per strip (500 map units)
VEN = os.path.join(ROOT, 'vendor', 'realesrgan'); os.makedirs(VEN, exist_ok=True)
pth, model = os.path.join(VEN, 'RealESRGAN_x2plus.pth'), os.path.join(VEN, 'RealESRGAN_x2plus.onnx')
if not os.path.exists(model):
    if not os.path.exists(pth):
        print('downloading the model (67 MB) ...', flush=True)
        urllib.request.urlretrieve('https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth', pth)
    subprocess.run([sys.executable, os.path.join(HERE, 'esrgan_onnx.py'), pth, model], check=True)
O = np.asarray(Image.open(src).convert('RGBA'), np.float32) / 255
H, W = O.shape[:2]
rows = np.where(O[..., 3].max(1) > 0)[0]; y0 = max(0, rows.min() - 8) // 2 * 2; y1 = min(H - H % 2, (rows.max() + 10) // 2 * 2)   # (even: the model halves the tile)
B = O[y0:y1]; a = B[..., 3]
# colour with the transparent area filled from the nearest visible pixel (no dark or light fringe at the edge)
_, (iy, ix) = ndi.distance_transform_edt(a < .02, return_indices=True)
col = B[..., :3][iy, ix]
sess = ort.InferenceSession(model, providers=['CPUExecutionProvider'])
def sr(img, T=448, P=16):
    h, w = img.shape[:2]; out = np.zeros((2 * h, 2 * w, 3), np.float32); wt = np.zeros((2 * h, 2 * w, 1), np.float32)
    xs = list(range(0, max(1, w - T), T - 2 * P)) + [max(0, w - T)]
    for x in sorted(set(xs)):
        tile = img[:, x:x + T]; y = sess.run(None, {'input': tile.transpose(2, 0, 1)[None].astype(np.float32)})[0][0].transpose(1, 2, 0)
        tw = tile.shape[1]; r = np.ones((1, 2 * tw, 1), np.float32)
        ramp = np.linspace(0, 1, 4 * P)[None, :, None]
        if x > 0: r[:, :4 * P] = ramp
        if x + tw < w: r[:, -4 * P:] = ramp[:, ::-1]
        out[:, 2 * x:2 * x + 2 * tw] += y * r; wt[:, 2 * x:2 * x + 2 * tw] += r
        print('tile', x, '/', w, flush=True)
    return out / np.maximum(wt, 1e-6)
C2 = np.clip(sr(col), 0, 1)
A2 = np.clip(sr(np.repeat(a[..., None], 3, -1)).mean(-1), 0, 1)
P2 = np.concatenate([C2 * A2[..., None], A2[..., None]], -1)              # premultiplied
target = np.concatenate([B[..., :3] * a[..., None], a[..., None]], -1)
def down(x): return np.stack([np.asarray(Image.fromarray(x[..., c]).resize((x.shape[1] // 2, x.shape[0] // 2), Image.LANCZOS)) for c in range(4)], -1)
def up(x): return np.stack([np.asarray(Image.fromarray(x[..., c]).resize((x.shape[1] * 2, x.shape[0] * 2), Image.BICUBIC)) for c in range(4)], -1)
for it in range(12):
    e = target - down(P2.astype(np.float32)); P2 = P2 + up(e.astype(np.float32))
    P2[..., 3] = np.clip(P2[..., 3], 0, 1); P2[..., :3] = np.clip(P2[..., :3], 0, P2[..., 3:])
    print('backproj', it, float(np.abs(e).mean()), float(np.abs(e).max()), flush=True)
A = P2[..., 3]; rgb = np.where(A[..., None] > 1e-4, P2[..., :3] / np.maximum(A[..., None], 1e-4), 0)
full = np.zeros((2 * H, 2 * W, 4), np.float32); full[2 * y0:2 * y1] = np.concatenate([np.clip(rgb, 0, 1), A[..., None]], -1)
img = Image.fromarray((full * 255 + .5).astype(np.uint8), 'RGBA'); os.makedirs(dst, exist_ok=True)
for c in range((img.width + TILE - 1) // TILE):
    img.crop((c * TILE, 0, min((c + 1) * TILE, img.width), img.height)).save(os.path.join(dst, f'c{c}.webp'), quality=92, method=6, alpha_quality=100)
print('ok', dst, img.size, (img.width + TILE - 1) // TILE, 'strips')
