"""Park Nova: the Observation Tower's path in the painted paths picture now meets the rock at its east side (by the sign's right
end) instead of running up to the sign: the old spur is taken out (the loop kept), and a new spur from the loop's north-west bend
to the rock's east side is painted with the old spur's own texture (sampled along it, by distance from its centre line).
python tower_path.py IN.webp OUT.webp   (the picture lies at map (112, 298), its width is 1820 map units)"""
import sys, numpy as np
from PIL import Image
from scipy import ndimage
src, dst = sys.argv[1], sys.argv[2]
im = Image.open(src); icc = im.info.get('icc_profile')
A = np.asarray(im.convert('RGBA')).astype(np.float32) / 255
H, W = A.shape[:2]; K = W / 1820; OX, OY = 112, 298
def bez(P, n=600):
    t = np.linspace(0, 1, n)[:, None]; P = [np.array(p, float) for p in P]
    return (1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t * t * P[2] + t ** 3 * P[3]
LOOP = [[1466, 630], [1405, 758], [1236, 850], [960, 884], [764, 852], [598, 750], [538, 618], [604, 490], [770, 402], [1000, 366], [1228, 396], [1400, 494]]
loop = []
n = len(LOOP)
for i in range(n):
    p0, p1, p2, p3 = (np.array(LOOP[(i + k) % n], float) for k in (-1, 0, 1, 2))
    loop.append(bez([p1, p1 + (p2 - p0) / 6, p2 - (p3 - p1) / 6, p2], 200))
loop = np.vstack(loop)
OLD = bez([(604, 490), (552, 453), (487, 416), (432, 403)])          # the old spur as painted (erase_tower_pad.py)
J = loop[np.argmin(np.hypot(loop[:, 0] - 668, loop[:, 1] - 432))]          # where it leaves the loop (on its centre line)
NEW = bez([J, (632, 398), (582, 366), (528, 346)])                     # the new spur: from the loop to the rock's east side
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
x0, x1, y0, y1 = int((400 - OX) * K), int((720 - OX) * K), int((300 - OY) * K), int((530 - OY) * K)
sub = (slice(y0, y1), slice(x0, x1))
mx, my = xx[sub] / K + OX, yy[sub] / K + OY
def near(C, mx, my):
    from scipy.spatial import cKDTree
    t = cKDTree(C); d, i = t.query(np.stack([mx.ravel(), my.ravel()], -1)); return d.reshape(mx.shape), i.reshape(mx.shape)
dL, _ = near(loop, mx, my)
dO, iO = near(OLD, mx, my)
dN, iN = near(NEW, mx, my)
P = A[sub].copy(); P[..., :3] *= P[..., 3:]                               # premultiplied
# 1) take the old spur out (the loop and its edge stay)
kill = np.clip((24 - dO) / 3, 0, 1) * np.clip((dL - 17) / 4, 0, 1)
base = P * (1 - kill[..., None])
# 2) the new spur, its texture sampled from the original old spur at the same distance from the centre line
def arclen(C): return np.concatenate([[0], np.cumsum(np.hypot(*np.diff(C, axis=0).T))])
sO, sN = arclen(OLD), arclen(NEW)
nrm = lambda C: (lambda d: np.stack([-d[:, 1], d[:, 0]], -1) / np.maximum(np.hypot(*d.T), 1e-9)[:, None])(np.gradient(C, axis=0))
nO, nN = nrm(OLD), nrm(NEW)
q = np.stack([mx, my], -1); off = ((q - NEW[iN]) * nN[iN]).sum(-1)            # signed distance from the new centre line
s = sN[iN]
tE = -nN[-1][[1, 0]] * [-1, 1]                                                 # the tangent at the end
past = np.maximum(((q - NEW[-1]) * tE).sum(-1), 0) * (iN == len(NEW) - 1)      # how far past the end
s = s + past
t0 = -nN[0][[1, 0]] * [-1, 1]
before = (((q - NEW[0]) * t0).sum(-1) < 0) & (iN == 0)                      # behind the start (in the loop): nothing
lo, hi = 32.0, 112.0                                                     # take the texture from the old spur's middle (not its ends)
span = hi - lo; k = np.mod(s, 2 * span); s2 = lo + np.where(k < span, k, 2 * span - k)   # ping-pong along it
j = np.clip(np.searchsorted(sO, s2), 0, len(OLD) - 1)
sp = OLD[j] + nO[j] * off[..., None]
px, py = (sp[..., 0] - OX) * K, (sp[..., 1] - OY) * K
samp = np.stack([ndimage.map_coordinates(A[..., c] * (A[..., 3] if c < 3 else 1), [py, px], order=1, mode='nearest') for c in range(4)], -1)
# where the new spur runs: not past its ends (the end rounded off under the rock), and blending into the loop at its start
dE = np.hypot(mx - NEW[-1][0], my - NEW[-1][1])
endfade = np.clip(1 - past / 9, 0, 1) ** 1.5                                   # the end frays out over 9 units (the start lies in the loop)
startw = np.clip((dL - 6) / 8, 0, 1)
w = np.clip((20 - np.abs(off)) / 2, 0, 1) * endfade * ~before * np.clip((dL - 6) / 9, 0, 1)
new = samp * w[..., None]
out = new + base * (1 - new[..., 3:])
rgb = np.where(out[..., 3:] > 1e-4, out[..., :3] / np.maximum(out[..., 3:], 1e-4), 0)
A[sub] = np.concatenate([rgb, out[..., 3:]], -1)
img = Image.fromarray((np.clip(A, 0, 1) * 255 + .5).astype(np.uint8), 'RGBA')
img.save(dst, quality=90, method=6, alpha_quality=100, **({'icc_profile': icc} if icc else {}))
print('ok', dst, round(sO[-1], 1), round(sN[-1], 1))
