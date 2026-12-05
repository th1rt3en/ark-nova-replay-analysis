"""The modelled birds of the pond lab: model/<species>.glb (image-to-3D, TRELLIS) -> web/assets/pond_lab/<species>_model.glb.

    python scripts/park_render/pond_birds/build_bird_model.py [pelican|mallard ...]   (default: both)

Every bird is placed in the pelican's painting frame at pelican size (web/js/pond-pelican.js draws it `scale` times as big).

- turns the model so the bird faces +x (FORWARD: the model axis its bill points along), scales and places it (painting
  pixel = PX park units; origin on the ground; x forward, y up): S painting pixels per model unit, the model's FEET
  coordinate along the forward axis under the origin, its soles on the ground;
- cuts off the legs and feet (every triangle wholly below the belly, CUT_V): the rig's animated legs replace them;
- matches the texture's colours to the approved paintings (REFS): lightness, red-green and yellow-blue by quantile matching
  in Lab (the pelican: dark feathers and white plumage separately), the bill gets the painting's bill colour, and the
  feather detail is strengthened (local contrast; the pelican most in the dark feathers);
- writes a GLB (positions in park units, uv, uint32 indices, the texture as WebP) that web/js/glb-lite.js reads.
Pillow, numpy, scikit-image.
"""
import io
import json
import os
import struct

import numpy as np
from PIL import Image
from skimage import color

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.normpath(os.path.join(HERE, '..', '..', '..', 'web', 'assets', 'pond_lab'))

PX = 0.077             # park units per painting pixel (as in pond-pelican.js)
U0, V0 = 245, 440      # painting pixel of the model origin
SPECIES = {
    'pelican': dict(forward='x', S=430, feet=-0.083, cut=386, split=True, detail=(0.6, 1.6),
                    refs=[f'pel_{n}.png' for n in ('10', '11', '12', '14', '02')],
                    # the bill in the model: warm, some chroma; in the paintings: the salmon pink
                    bill_tex=lambda L, a, b: np.clip((np.hypot(a, b) - 6) / 8, 0, 1) * (a > -2),
                    bill_ref=lambda L, a, b: (np.hypot(a, b) > 18) & (a > 8)),
    'mallard': dict(forward='z', S=380, feet=0.055, cut=398, split=False, detail=(0.35, 0.2),
                    # painted detail laid onto the texture: each painted view fitted to the model's outline (painting
                    # pixel = model coordinate x scale + offset; side: forward / up, front: sideways / up, back: -sideways / up)
                    paint=dict(side=('mallard/mallard_12.png', 360, 510, 182.7, 164.0),
                               front=('mallard/mallard_10.png', 460, 510, 107.0, 156.0),
                               back=('mallard/mallard_14.png', 460, 540, 110.5, 149.7), strength=1.1),
                    # the head (above the white ring, model y > 0.135) an even green from the painted head
                    head_y=0.135, head_lab=None,
                    refs=[f'mallard/mallard_{n}.png' for n in ('10', '11', '12', '13', '14', '02')],
                    # the bill: the model's is greenish yellow (hue 82-118 degrees in Lab, some chroma); it gets the warm
                    # yellow measured on the painted profile's bill (mallard_12.png: L 71, a 12.5, b 52)
                    bill_tex=lambda L, a, b: _band(np.degrees(np.arctan2(b, a)), 76, 82, 118, 126) * np.clip((np.hypot(a, b) - 24) / 8, 0, 1) * np.clip((L - 40) / 8, 0, 1),
                    bill_lab=(71.0, 12.5, 52.0), bill_L=1.0),
}


def read_glb(path):
    b = open(path, 'rb').read()
    n = struct.unpack('<I', b[12:16])[0]
    J = json.loads(b[20:20 + n])
    off = 20 + n + 8

    def acc(i):
        a = J['accessors'][i]
        v = J['bufferViews'][a['bufferView']]
        o = off + v.get('byteOffset', 0) + a.get('byteOffset', 0)
        k = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[a['type']]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a['componentType']]
        arr = np.frombuffer(b, dt, a['count'] * k, o)
        return arr.reshape(a['count'], k).copy() if k > 1 else arr.copy()

    p = J['meshes'][0]['primitives'][0]
    img = J['images'][J['textures'][0]['source']]
    v = J['bufferViews'][img['bufferView']]
    tex = Image.open(io.BytesIO(b[off + v.get('byteOffset', 0): off + v.get('byteOffset', 0) + v['byteLength']])).convert('RGB')
    return acc(p['attributes']['POSITION']), acc(p['indices']).reshape(-1, 3), acc(p['attributes']['TEXCOORD_0']), tex


def _band(x, a, b, c, d):
    """1 between b and c, falling to 0 at a and d"""
    return np.clip((x - a) / (b - a), 0, 1) * np.clip((d - x) / (d - c), 0, 1)


def grade(tex, sp):
    ref = []
    for n in sp['refs']:
        im = np.asarray(Image.open(os.path.join(HERE, n)).convert('RGBA')).astype(np.float32) / 255
        ref.append(im[im[..., 3] > 0.9][:, :3])
    lr = color.rgb2lab(np.concatenate(ref)[None])[0]
    lt = color.rgb2lab(np.asarray(tex).astype(np.float32) / 255)
    q = np.linspace(0, 100, 257)
    out = np.empty_like(lt)
    dk_t, dk_r = lt[..., 0] < 52, lr[:, 0] < 52
    groups = ((dk_t, dk_r), (~dk_t, ~dk_r)) if sp['split'] else ((np.ones_like(dk_t), np.ones_like(dk_r)),)
    for mt, mr in groups:
        for c in range(3):
            out[..., c][mt] = np.interp(lt[..., c][mt], np.percentile(lt[..., c][mt], q), np.percentile(lr[mr, c], q))
    a, b = lt[..., 1], lt[..., 2]
    bill = sp['bill_tex'](lt[..., 0], a, b)
    tgt = np.array(sp['bill_lab']) if 'bill_lab' in sp else lr[sp['bill_ref'](lr[:, 0], lr[:, 1], lr[:, 2])].mean(0)
    kL = sp.get('bill_L', 0.5)
    src = lt[bill > 0.5].mean(0)
    for c in (1, 2):
        out[..., c] = out[..., c] * (1 - bill) + (lt[..., c] - src[c] + tgt[c]) * bill
    out[..., 0] = out[..., 0] * (1 - bill * kL) + (lt[..., 0] - src[0] + tgt[0]) * bill * kL
    # the generated texture is nearly flat in the dark feathers: bring out its own detail (local contrast), mostly there
    from skimage.filters import gaussian
    L = out[..., 0]
    detail = L - gaussian(L, 5)
    dark = 1 - np.clip((L - 35) / 30, 0, 1)
    out[..., 0] = np.clip(L + detail * (sp['detail'][0] + sp['detail'][1] * dark), 0, 100)
    return Image.fromarray((np.clip(color.lab2rgb(out), 0, 1) * 255).astype(np.uint8))


def write_glb(path, pos, uv, idx, webp):
    pos = pos.astype(np.float32)
    parts, views, off = [], [], 0
    for data in (idx.astype(np.uint32).tobytes(), pos.tobytes(), uv.astype(np.float32).tobytes(), webp):
        views.append({'buffer': 0, 'byteOffset': off, 'byteLength': len(data)})
        pad = (4 - len(data) % 4) % 4
        parts.append(data + b'\0' * pad)
        off += len(data) + pad
    binb = b''.join(parts)
    J = {
        'asset': {'version': '2.0', 'generator': 'build_pelican_model.py'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 1, 'TEXCOORD_0': 2}, 'indices': 0, 'material': 0}]}],
        'materials': [{'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicFactor': 0}}],
        'textures': [{'source': 0}], 'images': [{'bufferView': 3, 'mimeType': 'image/webp'}],
        'accessors': [
            {'bufferView': 0, 'componentType': 5125, 'count': idx.size, 'type': 'SCALAR'},
            {'bufferView': 1, 'componentType': 5126, 'count': len(pos), 'type': 'VEC3', 'min': pos.min(0).tolist(), 'max': pos.max(0).tolist()},
            {'bufferView': 2, 'componentType': 5126, 'count': len(uv), 'type': 'VEC2'},
        ],
        'bufferViews': views, 'buffers': [{'byteLength': len(binb)}],
    }
    js = json.dumps(J, separators=(',', ':')).encode()
    js += b' ' * ((4 - len(js) % 4) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binb)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A) + js)
        f.write(struct.pack('<II', len(binb), 0x004E4942) + binb)


def _fill(rgb, keep):
    """push-pull fill outside `keep` (as build_pelican3d.py)"""
    w = keep.astype(np.float32)
    return _pp(rgb * w[..., None], w)


def _pp(rw, w):
    h, wd = w.shape
    if h <= 2 or wd <= 2:
        c = rw.reshape(-1, rw.shape[-1]).sum(0) / max(w.sum(), 1e-6)
        return np.where(w[..., None] > 0, rw / np.maximum(w, 1e-6)[..., None], c)
    H2, W2 = (h + 1) // 2 * 2, (wd + 1) // 2 * 2
    rwp = np.zeros((H2, W2, rw.shape[-1]), np.float32); rwp[:h, :wd] = rw
    wp = np.zeros((H2, W2), np.float32); wp[:h, :wd] = w
    drw = rwp.reshape(H2 // 2, 2, W2 // 2, 2, -1).sum((1, 3)); dw = wp.reshape(H2 // 2, 2, W2 // 2, 2).sum((1, 3))
    cw = np.minimum(dw, 1.0)
    coarse = _pp(drw / np.maximum(dw, 1e-6)[..., None] * cw[..., None], cw)
    up = np.stack([np.asarray(Image.fromarray(coarse[..., k].astype(np.float32)).resize((W2, H2), Image.BILINEAR)) for k in range(rw.shape[-1])], -1)[:h, :wd]
    return (rw / np.maximum(w, 1e-6)[..., None]) * w[..., None] + up * (1 - w[..., None])


def surface(P, F, UV, n):
    """per texel of an n x n texture: the model point and its normal (rasterised in uv space), and a coverage mask"""
    vn = np.zeros_like(P)
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    for k in range(3):
        np.add.at(vn, F[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
    pos = np.zeros((n, n, 3), np.float32); nor = np.zeros((n, n, 3), np.float32); cov = np.zeros((n, n), bool)
    T = UV * n - 0.5
    for f in F:
        t = T[f]
        x0, y0 = np.floor(t.min(0)).astype(int); x1, y1 = np.ceil(t.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, n - 1), min(y1, n - 1)
        if x1 < x0 or y1 < y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        d = (t[1, 1] - t[2, 1]) * (t[0, 0] - t[2, 0]) + (t[2, 0] - t[1, 0]) * (t[0, 1] - t[2, 1])
        if abs(d) < 1e-12:
            continue
        a = ((t[1, 1] - t[2, 1]) * (gx - t[2, 0]) + (t[2, 0] - t[1, 0]) * (gy - t[2, 1])) / d
        b = ((t[2, 1] - t[0, 1]) * (gx - t[2, 0]) + (t[0, 0] - t[2, 0]) * (gy - t[2, 1])) / d
        c = 1 - a - b
        m = (a >= -0.02) & (b >= -0.02) & (c >= -0.02)
        if not m.any():
            continue
        yy, xx = gy[m], gx[m]
        w = np.stack([a[m], b[m], c[m]], 1)
        pos[yy, xx] = w @ P[f]; nor[yy, xx] = w @ vn[f]; cov[yy, xx] = True
    nor /= np.maximum(np.linalg.norm(nor, axis=-1, keepdims=True), 1e-9)
    return pos, nor, cov


def paint_detail(sp, pos, nor, cov):
    """the painted views' fine detail (lightness minus its blur) projected onto the texels, weighted by facing"""
    from skimage.filters import gaussian
    pd = sp['paint']
    X, Y, Z = pos[..., 0], pos[..., 1], pos[..., 2]
    nx, ny, nz = nor[..., 0], nor[..., 1], nor[..., 2]
    views = {'side': (X, nz ** 2 + 0.35 * np.maximum(ny, 0) ** 2),
             'front': (Z, np.maximum(nx, 0) ** 2),
             'back': (-Z, np.maximum(-nx, 0) ** 2)}
    acc = np.zeros(X.shape, np.float32); wsum = np.full(X.shape, 1e-6, np.float32)
    for key, (H, w) in views.items():
        f, sx, sy, ox, oy = pd[key]
        im = np.asarray(Image.open(os.path.join(HERE, f)).convert('RGBA')).astype(np.float32) / 255
        keep = im[..., 3] > 0.9
        L = color.rgb2lab(_fill(im[..., :3], keep))[..., 0]
        det = (L - gaussian(L, 3)) * keep
        u = H * sx + ox; v = -Y * sy + oy
        ui = np.clip(np.round(u).astype(int), 0, det.shape[1] - 1); vi = np.clip(np.round(v).astype(int), 0, det.shape[0] - 1)
        inside = (u >= 0) & (v >= 0) & (u < det.shape[1]) & (v < det.shape[0])
        w = w * inside * cov
        acc += det[vi, ui] * w; wsum += w
    return acc / wsum * pd['strength']


def build(name):
    sp = SPECIES[name]
    S = sp['S']
    P, F, UV, tex = read_glb(os.path.join(HERE, 'model', f'{name}.glb'))
    if sp['forward'] == 'z':                     # bill along +z: turn the model a quarter round
        P = np.stack([P[:, 2], P[:, 1], -P[:, 0]], 1)   # a rotation: the triangles keep facing out
    u = U0 + (P[:, 0] - sp['feet']) * S
    v = V0 - (P[:, 1] - P[:, 1].min()) * S
    z = P[:, 2] * S
    keep = ~(v[F] > sp['cut']).all(1)
    F = F[keep]
    used = np.unique(F)
    remap = np.full(len(P), -1, np.int64)
    remap[used] = np.arange(len(used))
    pos = np.stack([(u - U0) * PX, (V0 - v) * PX, z * PX], 1)[used]
    bio = io.BytesIO()
    graded = grade(tex, sp)
    if 'paint' in sp:
        n = graded.size[0]
        tpos, nor, cov = surface(P, F, UV, n)
        lab = color.rgb2lab(np.asarray(graded).astype(np.float32) / 255)
        l0 = color.rgb2lab(np.asarray(tex).astype(np.float32) / 255)            # the bill as found in the original
        bill = sp['bill_tex'](l0[..., 0], l0[..., 1], l0[..., 2]) > 0.2
        # the head an even green: the painted head's colour, the texture's own shading softened
        head = cov & (tpos[..., 1] > sp['head_y']) & ~bill
        from skimage.filters import gaussian
        im = np.asarray(Image.open(os.path.join(HERE, sp['paint']['side'][0])).convert('RGBA')).astype(np.float32) / 255
        pl = color.rgb2lab(im[..., :3])
        g = (im[..., 3] > 0.9) & (pl[..., 1] < -8) & (pl[..., 0] > 18)        # the painted head's green
        tgt = pl[g].mean(0)
        Ls = gaussian(lab[..., 0], 6)
        hk = gaussian(head.astype(np.float32), 2)                             # soft edge at the ring
        newL = tgt[0] + 0.35 * (Ls - Ls[head].mean())
        for c, val in ((0, newL), (1, tgt[1]), (2, tgt[2])):
            lab[..., c] = lab[..., c] * (1 - hk) + val * hk
        lab[..., 0] += paint_detail(sp, tpos, nor, cov)
        graded = Image.fromarray((np.clip(color.lab2rgb(lab), 0, 1) * 255).astype(np.uint8))
        print(f'{name}: painted head green Lab', np.round(tgt, 1))
    graded.save(bio, 'WEBP', quality=90, method=6)
    out = os.path.join(WEB, f'{name}_model.glb')
    os.makedirs(WEB, exist_ok=True)
    write_glb(out, pos, UV[used], remap[F], bio.getvalue())
    print(f'{name}: {len(used)} vertices, {len(F)} triangles, texture {len(bio.getvalue()) // 1024} KB, {os.path.getsize(out) // 1024} KB ->', out)


if __name__ == '__main__':
    import sys
    for n in sys.argv[1:] or SPECIES:
        build(n)
