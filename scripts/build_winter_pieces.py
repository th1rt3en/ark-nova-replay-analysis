"""The Winter theme's player pieces (web/js/icons.js `pieceUrl` / `workerUrl` pick them while S.winterTheme is on; changelog 184).

- web/cubes/winter/<hex>.webp: our HD cubes (web/cubes, scripts/build_cubes_hd.py) with a snowflake on the front face, drawn at the place and size of the one on BGA's
  winter cubes (bga_ui_screenshots/winter/img/winter-cubes.png): ice blue, white towards the middle, a thin dark edge; on a white / yellow face a deeper blue, as on BGA.
- web/workers/winter/<hex>.webp: BGA's snowmen (winter-workers.png, 10 cells in BGA's colour order, the same as web/workers), each scaled to fill the 282 x 277 frame of our
  worker pictures less a margin for its baked-in icy glow, centred, so every place that draws a worker shows a snowman at the same size.
The cylinders of the tracks stay as they are (BGA keeps them in winter too).
Needs Pillow, numpy, opencv-python and cairocffi (pip install cairocffi; on Windows cairo itself must be installed): python scripts/build_winter_pieces.py
"""
import math
from pathlib import Path

import cairocffi as cairo
import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
COLORS = ['30a638', '1863a5', '7f4e30', '000000', '5a5856', 'ffffff', 'd1c81c', 'b91b1b', 'c028d3', 'cb7b19']   # BGA's colour order (scripts/build_cubes.py)
WORKERS = ROOT / 'bga_ui_screenshots' / 'winter' / 'img' / 'winter-workers.png'
FACE = (79.5, 85.5, 128)          # centre and width of the front face of our 192 px cube


def flake(size, cx, cy, R, light=False):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    c = cairo.Context(s)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)

    def path():
        for k in range(6):                                   # six arms, the first one pointing up
            a = -math.pi / 2 + k * math.pi / 3
            ux, uy = math.cos(a), math.sin(a)
            vx, vy = -uy, ux
            P = lambda t, o=0: (cx + ux * t * R + vx * o * R, cy + uy * t * R + vy * o * R)
            c.move_to(*P(0.0)); c.line_to(*P(1.0))
            for t, L in ((0.38, 0.34), (0.66, 0.26)):        # two V branches per arm
                for sg in (-1, 1):
                    c.move_to(*P(t)); c.line_to(*P(t + L * 0.62, sg * L * 0.78))
        for k in range(7):                                   # a small hexagon in the middle
            a = -math.pi / 2 + k * math.pi / 3
            (c.move_to if k == 0 else c.line_to)(cx + math.cos(a) * R * 0.17, cy + math.sin(a) * R * 0.17)

    w = R * 0.105
    path(); c.set_source_rgba(0.07, 0.20, 0.40, 0.45); c.set_line_width(w * 2.2); c.stroke()
    g = cairo.RadialGradient(cx, cy, 0, cx, cy, R)
    if light:
        stops = ((0, 0.78, 0.92, 1), (0.35, 0.45, 0.74, 0.95), (1, 0.30, 0.60, 0.90))
    else:
        stops = ((0, 1, 1, 1), (0.35, 0.80, 0.94, 1), (1, 0.58, 0.83, 0.98))
    for o, r, gg, b in stops:
        g.add_color_stop_rgba(o, r, gg, b, 1)
    path(); c.set_source(g); c.set_line_width(w * 1.3); c.stroke()
    path(); c.set_source_rgba(1, 1, 1, 0.25 if light else 0.55); c.set_line_width(w * 0.4); c.stroke()
    if not light:                                           # a soft glow in the middle
        gl = cairo.RadialGradient(cx, cy, 0, cx, cy, R * 0.45)
        gl.add_color_stop_rgba(0, 1, 1, 1, 0.55); gl.add_color_stop_rgba(1, 1, 1, 1, 0)
        c.set_source(gl); c.arc(cx, cy, R * 0.45, 0, 2 * math.pi); c.fill()
    s.flush()
    a = np.ndarray((size, size, 4), np.uint8, s.get_data()).copy()
    rgba = a[..., [2, 1, 0, 3]].astype(float)
    al = rgba[..., 3:4] / 255
    rgba[..., :3] = np.where(al > 0, rgba[..., :3] / np.maximum(al, 1e-6), 0)
    return Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8))


GLOW_M = 22          # px of the 282 x 277 frame kept free round the snowman for its glow (icons.js workerScale makes up for it: 1.25 * 277 / 233)


def _shadow(rgba, sigma, colour, opacity):
    """CSS drop-shadow(0 0 blur colour) under the picture: blur radius = 2 sigma."""
    a = rgba[..., 3].astype(np.float32) / 255
    s = cv2.GaussianBlur(a, (0, 0), sigma) * opacity
    out_a = a + s * (1 - a)
    rgb = (rgba[..., :3].astype(np.float32) * a[..., None] + np.array(colour, np.float32) * (s * (1 - a))[..., None]) / np.maximum(out_a, 1e-6)[..., None]
    return np.dstack([np.clip(rgb, 0, 255), np.clip(out_a * 255, 0, 255)]).astype(np.uint8)


def icy_glow(im):
    """The snowmen's "Icy glow" (owner 2026-12-18, mock "Snowmen: shadow or glow"): drop-shadow(0 0 .7px rgba(40,120,190,.9)) drop-shadow(0 0 2.6px rgba(110,190,255,.75))
    at the side panel's size (the frame 40 px tall there, so 1 px = 6.9 px of the picture), baked in so it is the same wherever a snowman is drawn or flies."""
    u = 277 / 40
    a = _shadow(np.asarray(im.convert('RGBA')), 0.35 * u, (40, 120, 190), 0.9)
    return Image.fromarray(_shadow(a, 1.3 * u, (110, 190, 255), 0.75))


def winter_cube(im):
    im = im.convert('RGBA')
    k = im.width / 192
    p = im.getpixel((round(79 * k), round(60 * k)))
    light = p[0] * .3 + p[1] * .6 + p[2] * .1 > 190
    out = im.copy()
    out.alpha_composite(flake(im.width, 78 * k, 84 * k, 43 * k, light))
    return out


def main():
    out = ROOT / 'web' / 'cubes' / 'winter'
    out.mkdir(parents=True, exist_ok=True)
    for c in COLORS:
        winter_cube(Image.open(ROOT / 'web' / 'cubes' / f'{c}.webp')).save(out / f'{c}.webp', lossless=True)
    sheet = Image.open(WORKERS).convert('RGBA')
    cw = sheet.width / len(COLORS)
    out = ROOT / 'web' / 'workers' / 'winter'
    out.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(COLORS):
        cell = sheet.crop((round(i * cw), 0, round((i + 1) * cw), sheet.height))
        snow = cell.crop(cell.getbbox())                     # the snowman alone, as big as the frame allows less the room of its glow (owner 2026-12-18)
        k = min((282 - 2 * GLOW_M) / snow.width, (277 - 2 * GLOW_M) / snow.height)
        snow = snow.resize((round(snow.width * k), round(snow.height * k)), Image.LANCZOS)
        frame = Image.new('RGBA', (282, 277), (0, 0, 0, 0))
        frame.alpha_composite(snow, ((282 - snow.width) // 2, 277 - GLOW_M - snow.height))      # centred
        icy_glow(frame).save(out / f'{c}.webp', quality=92)
    print('winter cubes and snowmen written')


if __name__ == '__main__':
    main()
