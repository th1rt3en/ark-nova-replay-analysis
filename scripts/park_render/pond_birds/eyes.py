from warp import *
from PIL import ImageDraw, ImageFilter
SS = 8
def inpaint_eye(im, c, r):
    """paint the old eye out: fill it from the feathers round it (OpenCV Telea), then lay a little feather noise back on"""
    cx, cy = c[0] + PAD, c[1] + PAD
    rgb = im[:, :, :3].clip(0, 255).astype(np.uint8).copy(); h, w = rgb.shape[:2]
    mask = np.zeros((h, w), np.uint8); cv2.circle(mask, (int(round(cx)), int(round(cy))), int(r + 2), 255, -1)
    out = cv2.inpaint(rgb, mask, 7, cv2.INPAINT_TELEA).astype(np.float32)
    rng = np.random.default_rng(7); n = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), .8) * 9
    soft = cv2.GaussianBlur((mask > 0).astype(np.float32), (0, 0), 1.6)[:, :, None]      # no hard rim: fade the fill into the feathers
    out += n[:, :, None] * soft
    im = im.copy(); im[:, :, :3] = im[:, :, :3] * (1 - soft) + out * soft; return im
def disc(d, c, r, fill):
    d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=fill)
def eye_layer(style, size=64, skin=(232, 222, 224)):
    """the new eye, painted at 8x and brought down; centre at (size/2, size/2)"""
    S = size * SS; L = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(L); c = (S / 2, S / 2); k = SS
    if style.startswith('bead'):
        sc = {'bead': 1, 'bead115': 1.15, 'bead130': 1.3}[style]; k = SS * sc
        disc(d, (c[0] + .6 * k, c[1] + .9 * k), 7.2 * k, (120, 92, 84, 90))          # a soft socket shadow
        disc(d, c, 7.6 * k, (74, 44, 26, 255)); disc(d, c, 6.6 * k, (34, 22, 16, 255)); disc(d, (c[0] - .6 * k, c[1] - .4 * k), 4.8 * k, (18, 12, 10, 255))
        disc(d, (c[0] - 2.4 * k, c[1] - 2.6 * k), 1.7 * k, (255, 252, 244, 240)); disc(d, (c[0] + 2.6 * k, c[1] + 2.4 * k), .8 * k, (255, 245, 230, 150))
    if style == 'lid':
        disc(d, (c[0] + .6 * k, c[1] + .9 * k), 7.4 * k, (120, 92, 84, 80))
        disc(d, c, 6.8 * k, (82, 50, 28, 255)); disc(d, c, 5.4 * k, (30, 20, 14, 255))
        disc(d, (c[0] - 2.2 * k, c[1] + .2 * k), 1.1 * k, (255, 252, 244, 220))
        # the upper lid: a soft pale fold over the top third, its edge a fine dark line
        lid = Image.new('RGBA', (S, S), (0, 0, 0, 0)); ld = ImageDraw.Draw(lid)
        ld.ellipse([c[0] - 9 * k, c[1] - 15 * k, c[0] + 9 * k, c[1] - 2.2 * k], fill=tuple(int(v * .9) for v in skin) + (255,))
        m = Image.new('L', (S, S), 0); ImageDraw.Draw(m).ellipse([c[0] - 7.2 * k, c[1] - 7.2 * k, c[0] + 7.2 * k, c[1] + 7.2 * k], fill=255)
        lid.putalpha(Image.fromarray(np.minimum(np.array(lid)[:, :, 3], np.array(m))))
        L.alpha_composite(lid)
        d = ImageDraw.Draw(L); d.arc([c[0] - 7 * k, c[1] - 10.2 * k, c[0] + 7 * k, c[1] - 2 * k], 15, 165, fill=(84, 58, 50, 220), width=int(.8 * k))
    if style == 'amber':
        disc(d, (c[0] + .6 * k, c[1] + .9 * k), 8.6 * k, (120, 92, 84, 80))
        disc(d, c, 8 * k, (96, 58, 24, 255)); disc(d, c, 7.2 * k, (178, 112, 46, 255)); disc(d, (c[0] - .8 * k, c[1] - .8 * k), 5.6 * k, (204, 140, 66, 255))
        disc(d, c, 5.4 * k, (22, 14, 10, 255))
        disc(d, (c[0] - 2.3 * k, c[1] - 2.5 * k), 1.6 * k, (255, 252, 244, 240)); disc(d, (c[0] + 2.4 * k, c[1] + 2.2 * k), .7 * k, (255, 240, 220, 150))
    if style == 'ring':
        disc(d, (c[0] + .6 * k, c[1] + .9 * k), 8.6 * k, (120, 92, 84, 70))
        disc(d, c, 8.4 * k, (226, 196, 118, 255)); disc(d, (c[0] - .8 * k, c[1] - .8 * k), 7.2 * k, (240, 214, 140, 255))   # the pale yellow eye-ring of a real Australian pelican
        disc(d, c, 5.6 * k, (60, 38, 26, 255)); disc(d, c, 4.6 * k, (26, 18, 14, 255))
        disc(d, (c[0] - 1.7 * k, c[1] - 1.8 * k), 1.3 * k, (255, 252, 244, 235))
    L = L.filter(ImageFilter.GaussianBlur(.45 * k)).resize((size, size), Image.LANCZOS)
    return np.array(L).astype(np.float32)
def new_eye(im, c, style):
    if style == 'cur': return im
    im = inpaint_eye(im, c, 13.5)
    yy, xx = int(c[1] + PAD), int(c[0] + PAD); skin = np.median(im[yy - 22:yy - 16, xx - 8:xx + 8, :3].reshape(-1, 3), 0)
    E = eye_layer(style, skin=skin); s = E.shape[0]; x0 = int(round(c[0] + PAD - s / 2)); y0 = int(round(c[1] + PAD - s / 2))
    reg = im[y0:y0 + s, x0:x0 + s]; a = E[:, :, 3:4] / 255
    reg[:, :, :3] = reg[:, :, :3] * (1 - a) + E[:, :, :3] * a
    return im
def neck_curve(im, pts, x_left, head=None, bill=None):
    """bend the neck: (y, dx) control points, a pixel at height y moves dx sideways; fades out left of x_left"""
    X, Y = grid(im); ys = np.array([p[0] for p in pts], np.float32) + PAD; ds = np.array([p[1] for p in pts], np.float32)
    dx = np.interp(Y, ys, ds); dx = cv2.GaussianBlur(dx, (0, 0), 6)
    if head is not None:     # the head and the whole bill move as one piece, with the top of the neck
        hc, hr = head; inside = (np.hypot(X - hc[0] - PAD, Y - hc[1] - PAD) < hr * 1.25).astype(np.float32)
        b0 = np.array(bill[0], np.float32) + PAD; b1 = np.array(bill[1], np.float32) + PAD; v = b1 - b0; L2 = (v ** 2).sum()
        t = np.clip(((X - b0[0]) * v[0] + (Y - b0[1]) * v[1]) / L2, 0, 1.08); dd = np.hypot(X - b0[0] - t * v[0], Y - b0[1] - t * v[1])
        hw = np.maximum(inside, (dd < 26).astype(np.float32)); hw = cv2.GaussianBlur(hw, (0, 0), 12)
        dx = hw * ds[0] + (1 - hw) * dx
    w = smooth((X - (x_left + PAD)) / 40)
    return remap(im, X - dx * w, Y)
