"""The zebra's stripes as one smooth stripe field per board (even widths, flowing direction): black where sin(2 pi phi) > -0.1."""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def poly_mask(X, Y, pts):
    H, W = X.shape; x0, y1 = X[0, 0], Y[0, 0]; R = 1 / (X[0, 1] - X[0, 0])
    im = Image.new('L', (W, H), 0)
    ImageDraw.Draw(im).polygon([((x - x0) * R, (y1 - y) * R) for x, y in pts], fill=255)
    return np.asarray(im, np.float32) / 255


def field(part, X, Y):
    if part == 'front':
        # neck and chest: even bands across the neck, sloping gently down to the front, bowed a little
        phi = (Y + .28 * (X - 12) - .012 * (X - 12) ** 2) / 2.6
        # the front leg: thinner flat bands
        leg = (X > 15.0) & (Y < 23.5 - .25 * (X - 15))
        phi = np.where(leg, (Y + .04 * (X - 19.5) ** 2) / 1.65 + .3, phi)
        # the face: thin stripes running along the face, a little closer together toward the nose
        c = np.array([20.0, 46.0]); ax = np.array([.78, -.63]); n = np.array([.63, .78])
        dx, dy = X - c[0], Y - c[1]
        along = dx * ax[0] + dy * ax[1]; across = dx * n[0] + dy * n[1]
        lamf = 1.55 - .3 * ss(-2, 7, along)
        phif = (across + .045 * along ** 2) / lamf
        head = poly_mask(X, Y, [(11.2, 53.8), (16.2, 54.2), (25.6, 46), (25.2, 38.4), (20.4, 38.0), (16.2, 44.2), (12.4, 50.2)])
        head = ndi.gaussian_filter(head, 2.5) > .5
        return np.where(head, phif, phi)
    # rear: bands curving round the stifle (below the board): flat over the rump, sweeping down round the back, flat on the leg
    # arcs round a point behind and below the haunch: upright on the flank, leaning back more and more over the rump
    phi = np.sqrt((X + 31) ** 2 + ((Y - 9) / 1.35) ** 2) / 2.55
    leg = (X < -17.5) & (X > -26.5) & (Y < 20.5 + .3 * (X + 18))
    return np.where(leg, (Y - .04 * (X + 21.5) ** 2) / 1.65, phi)


def paint(part, X, Y):
    s = np.sin(2 * np.pi * field(part, X, Y))
    black = np.clip((s + .1) / .22 + .5, 0, 1)[..., None]
    return np.array([.945, .945, .925]) * (1 - black) + np.array([.137, .137, .149]) * black
