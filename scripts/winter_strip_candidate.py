"""Winter player board candidate "BGA picture" (owner 2026-12-17: kept for later, NOT used; the Winter theme draws our vector strip in winter colours,
web/js/winter.js `winterStrip*`).

BGA's winter player board (bga_ui_screenshots/winter/img/winter-association-player-board.jpg, 351 x 1776) with the 1-4 / 1-3 number discs painted out
(OpenCV inpainting) and stretched to the proportions of our strip (web/js/association.js `associationStrip`): ours has a partner zoo box 22 units taller and
university houses about 10 % smaller and further apart than BGA's, so the picture is resampled vertically, piecewise linear, with anchors at the box edges
and at the top / bottom of every house (BGA's badge then lands on ours as well). Checked by drawing our outlines over the result.
Output: assets_src/winter_candidates/association_player_board_fitted.png. Needs numpy + opencv-python:  python scripts/winter_strip_candidate.py
"""
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "bga_ui_screenshots" / "winter" / "img" / "winter-association-player-board.jpg"
OUT = ROOT / "assets_src" / "winter_candidates" / "association_player_board_fitted.png"
DISCS = [(176.1, 98.9), (176.2, 336.0), (176.2, 572.4), (176.3, 809.1), (176.3, 1084.8), (176.1, 1319.4), (176.3, 1554.2)]   # centres of the number discs
BOXES = [(0, 0), (24, 26), (992, 970), (1026, 1004), (1752, 1750), (1776, 1776)]          # (our y, BGA's y): the two boxes
HOUSES = [(0, 0), (1026, 1026), (1059.5, 1067), (1232, 1259), (1301.5, 1297), (1474, 1487), (1543.5, 1524), (1716, 1714), (1752, 1752), (1776, 1776)]   # (ours, box-fitted)


def remap_y(img, anchors):
    ys = np.arange(img.shape[0], dtype=np.float32)
    src_y = np.interp(ys, [a for a, _ in anchors], [b for _, b in anchors]).astype(np.float32)
    map_y = np.repeat(src_y[:, None], img.shape[1], 1)
    map_x = np.repeat(np.arange(img.shape[1], dtype=np.float32)[None, :], img.shape[0], 0)
    return cv2.remap(img, map_x, map_y, cv2.INTER_CUBIC)


def main() -> None:
    img = cv2.imread(str(SRC))
    mask = np.zeros(img.shape[:2], np.uint8)
    for x, y in DISCS:
        cv2.circle(mask, (round(x), round(y)), 21, 255, -1)
    img = cv2.inpaint(img, mask, 6, cv2.INPAINT_NS)
    img = remap_y(remap_y(img, BOXES), HOUSES)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT), img)
    print("saved", OUT)


if __name__ == "__main__":
    main()
