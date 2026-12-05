"""the pelican's ten painted views with the chosen look: dark bead eye 15 % larger, current head, a straighter neck"""
from eyes import *
import eyes
def fill_rgb(im):
    """give the transparent pixels the colour of the nearest bird pixels (so the eye fill never pulls in black)"""
    a = (im[:, :, 3] > 128).astype(np.float32); rgb = im[:, :, :3] * a[:, :, None]
    num = cv2.GaussianBlur(rgb, (0, 0), 6); den = cv2.GaussianBlur(a, (0, 0), 6)[:, :, None] + 1e-4
    out = im.copy(); out[:, :, :3] = np.where(a[:, :, None] > 0, im[:, :, :3], num / den); return out
def put_eye(im, c, scale, r, squash=1.0):
    im = fill_rgb(im); alpha = im[:, :, 3].copy()
    im = inpaint_eye(im, c, r)
    yy, xx = int(c[1] + PAD), int(c[0] + PAD); skin = np.median(im[yy - 22:yy - 16, xx - 8:xx + 8, :3].reshape(-1, 3), 0)
    E = eye_layer('bead', skin=skin)
    E = cv2.resize(E, None, fx=scale * squash, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = E.shape[:2]; x0 = int(round(c[0] + PAD - w / 2)); y0 = int(round(c[1] + PAD - h / 2))
    reg = im[y0:y0 + h, x0:x0 + w]; a = E[:, :, 3:4] / 255
    reg[:, :, :3] = reg[:, :, :3] * (1 - a) + E[:, :, :3] * a
    im[:, :, 3] = alpha; return im
B = 1.15
# per view: eyes [(x, y, scale, inpaint radius, squash)], neck (control ys, amplitude, x_left, head, head r, bill)
V = {
 (0, 0): dict(eyes=[(174.0, 83.5, B * .92, 12.5, 1), (224.8, 82.7, B * .92, 12.5, 1)]),
 (0, 1): dict(eyes=[(217.9, 84.3, B, 13.5, 1)], neck=([20, 95, 170, 232, 400], .75, 160, (225, 95), 52, ((238, 118), (327, 186)))),
 (0, 2): dict(eyes=[(294, 84.4, B, 13.5, 1)], neck=([20, 95, 170, 232, 400], 1, 215, (255, 95), 52, ((298, 118), (420, 166)))),
 (0, 3): dict(eyes=[(281.5, 80.4, B * .9, 9, .55)], neck=([20, 95, 170, 232, 400], .55, 215, (262, 90), 50, ((288, 100), (300, 122)))),
 (0, 4): dict(eyes=[]),
 (1, 0): dict(eyes=[(169.6, 76.5, B * .92, 12.5, 1), (220.1, 75.7, B * .92, 12.5, 1)]),
 (1, 1): dict(eyes=[(214.3, 69.4, B, 13.5, 1)], neck=([10, 80, 160, 215, 450], .75, 150, (220, 80), 52, ((233, 100), (325, 162)))),
 (1, 2): dict(eyes=[(288.4, 65.1, B, 13.5, 1)], neck=([10, 80, 160, 215, 450], 1, 205, (250, 80), 52, ((293, 100), (420, 152)))),
 (1, 3): dict(eyes=[(281.6, 66, B * .9, 9, .55)], neck=([10, 80, 160, 215, 450], .55, 210, (258, 76), 50, ((286, 88), (298, 104)))),
 (1, 4): dict(eyes=[]),
}
def view(row, col):
    im = cell(PEL, row, col); v = V[(row, col)]
    for (x, y, s, r, sq) in v['eyes']: im = put_eye(im, (x, y), s, r, sq)
    if 'neck' in v:
        ys, amp, xl, hc, hr, bl = v['neck']; hb, fw = 13 * amp, -11 * amp
        im = neck_curve(im, [(ys[0], hb), (ys[1], hb), (ys[2], fw), (ys[3], 0), (ys[4], 0)], xl, head=(hc, hr), bill=bl)
    return im
if __name__ == '__main__':
    import os; os.makedirs('views', exist_ok=True)
    for (r, c) in V: save(view(r, c), f'views/pel_{r}{c}.png')
    print('ok')
