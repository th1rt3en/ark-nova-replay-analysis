"""The board picture of map T2 (Tournament 2), `web/maps/map-T2.jpg`, 1122 x 976 like the others: there is only a small photo of the printed board, so the picture is put together from
our own HD boards. The plain hexes are web/map_editor/blank_map.png; every rock and water area is taken whole from a board that has one of the same shape (mirrored where none has),
the one that looks most like the photo. Hex (x, y) is at (96 + 115 x, 88 + 66.5 y).

    python scripts/build_map_t2.py [--root .] [--out web/maps/map-T2.jpg]          (Pillow + numpy)
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
# the hexes of T2, the board they come from, how it is mirrored ('h' left-right, 'v' top-bottom), its first hex minus T2's (after the mirror)
AREAS = [
    ([(0, 7), (1, 8)], '0', '', (2, -6)),          # rock
    ([(6, 7), (7, 8)], '2', 'h', (-3, -7)),          # rock
    ([(3, 4)], '14', '', (0, 0)),          # rock
    ([(3, 12)], '14', '', (-2, -4)),          # rock
    ([(4, 1)], '5a', '', (-2, 2)),          # rock
    ([(7, 2), (8, 1)], '8', 'v', (-6, 6)),          # water
    ([(8, 7)], '4', 'v', (-7, -7)),          # water
    ([(4, 9), (4, 11), (5, 12)], '10', 'hv', (-4, -6)),          # water
    ([(1, 4), (2, 3)], 'A', '', (4, 4)),          # water
    ([(0, 11)], '11', 'h', (2, -4)),          # water
]


def centre(x, y):
    return 96 + 115 * x, 88 + 66.5 * y


def hexes(cells, grow):
    m = Image.new("L", (1122, 976), 0)
    d = ImageDraw.Draw(m)
    r, h = 115 / 1.5 + grow, 66.5 + grow * 0.87
    for c in cells:
        x, y = centre(*c)
        d.polygon([(x + r, y), (x + r / 2, y + h), (x - r / 2, y + h), (x - r, y), (x - r / 2, y - h), (x + r / 2, y - h)], fill=255)
    return np.asarray(m) > 128


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    web = Path(a.root) / "web"
    board = hexes([(x, y) for x in range(9) for y in range(1 - x % 2, 13, 2)], -1)          # (nothing is painted over the lawn around the board)
    out = np.asarray(Image.open(web / "map_editor" / "blank_map.png").convert("RGB")).astype(float)
    for cells, src, flip, (dx, dy) in AREAS:
        pic = np.asarray(Image.open(web / "maps" / f"map-{src}.jpg").convert("RGB")).astype(float)
        ox = oy = 0
        if "h" in flip:
            pic, ox = pic[:, ::-1], 9
        if "v" in flip:
            pic, oy = pic[::-1], 1
        pic = np.roll(pic, (-int(round(dy * 66.5 + oy)), -int(round(dx * 115 + ox))), (0, 1))
        m = Image.fromarray(((hexes(cells, 2) & board) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0))
        m = (np.asarray(m) / 255.0)[..., None]
        out = out * (1 - m) + pic * m
    Image.fromarray(out.round().clip(0, 255).astype(np.uint8)).save(a.out or web / "maps" / "map-T2.jpg", quality=95, subsampling=0)


if __name__ == "__main__":
    main()
