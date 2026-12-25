"""The three "play an animal" placement bonuses of map T2 as vector pictures, made from our own HD pictures (nothing is taken from the photo of the board):
the animal card and the "-1" tag of `bonus-ignore-conditions`, the money tile, the appeal ticket, the vector pentagon.

    python scripts/build_t2_icons.py

Writes web/icons_hd/<name>.svg (card + tag, for the buttons of the move bar) and tile-<name>.svg (the whole bonus with its pentagon, for the zoo map; in web/icons_hd/winter/ with
the frosted yellow of the other winter bonuses, pentagon.webp), <name> =
play-animal-discount (6 money less), play-animal-appeal (half of its appeal on top), play-animal-ignore (one condition ignored). SVG, so the browser draws the numbers sharp at their real size
(about 28 to 44 px); only the elephant, the money tile, the ticket and the red tag are small pictures inside. Needs Pillow and numpy.
"""
import argparse
import base64
import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PEN = "M 52.5 5 Q 58.5 0.8 64.5 5 L 109.5 38 Q 115 42 112.9 49 L 95.7 103 Q 93.5 111.5 84.5 111.5 L 32.5 111.5 Q 23.5 111.5 21.3 103 L 4.1 49 Q 2 42 7.5 38 Z"      # (assets_src/placement_approved/pentagon.svg)
CARD = (1, 19.5, 56, 75.1)          # x, y, w, h of the animal card in the pentagon's units (117 x 115), as on the printed board
SCALE = {"discount": 1.1, "appeal": 1.1, "ignore": 1.2}          # the tag next to the card is that much larger than printed (owner, 2026-12-24: hard to read)
# The digits: Archivo ExtraBold (800, normal width) as outlines, 1 unit high, centred on (0, 0)
DIGIT = {
    "1": "M-.3011 .5V.3155H-.0665V-.2096H-.3026V-.3484Q-.2454 -.3526 -.1774 -.3727Q-.1094 -.3927 -.0429 -.422Q.0236 -.4514 .0765 -.4843H.1681V.3155H.3898V.5Z",
    "2": "M-.3755 .5V.4413Q-.3755 .3784 -.3512 .3255Q-.3269 .2725 -.2854 .2268Q-.2439 .181 -.1931 .1388Q-.1423 .0966 -.0908 .0579Q-.0322 .015 .0193 -.025Q.0708 -.0651 .103 -.1094Q.1352 -.1538 .1352 -.2082Q.1352 -.2368 .1216 -.2632Q.108 -.2897 .0787 -.3069Q.0494 -.324 .0007 -.324Q-.0479 -.324 -.0808 -.3062Q-.1137 -.2883 -.1309 -.2568Q-.1481 -.2253 -.1481 -.1824V-.1395H-.3655Q-.367 -.1481 -.3677 -.1588Q-.3684 -.1695 -.3684 -.1838Q-.3684 -.2868 -.3212 -.3569Q-.274 -.427 -.1874 -.4635Q-.1009 -.5 .0193 -.5Q.1109 -.5 .1774 -.4757Q.2439 -.4514 .2868 -.4099Q.3298 -.3684 .3505 -.3162Q.3712 -.2639 .3712 -.2082Q.3712 -.1409 .3469 -.0866Q.3226 -.0322 .2797 .0157Q.2368 .0637 .1795 .1073Q.1223 .1509 .0565 .1953Q.0236 .2182 -.0029 .2375Q-.0293 .2568 -.0451 .2711Q-.0608 .2854 -.068 .2969H.3798V.5Z",
    "6": "M.015 .5172Q-.0823 .5172 -.1559 .49Q-.2296 .4628 -.2804 .4056Q-.3312 .3484 -.3562 .2561Q-.3813 .1638 -.3813 .0351Q-.3813 -.1123 -.3562 -.2146Q-.3312 -.3169 -.2818 -.3798Q-.2325 -.4428 -.1588 -.4714Q-.0851 -.5 .0107 -.5Q.1237 -.5 .2024 -.4607Q.2811 -.4213 .3226 -.3498Q.3641 -.2783 .3641 -.1795H.1452Q.1452 -.2296 .1295 -.2625Q.1137 -.2954 .0837 -.3126Q.0536 -.3298 .0107 -.3298Q-.0522 -.3298 -.0858 -.2983Q-.1195 -.2668 -.1316 -.2046Q-.1438 -.1423 -.1438 -.0479Q-.1237 -.068 -.0908 -.0866Q-.0579 -.1052 -.0172 -.1166Q.0236 -.128 .0665 -.128Q.1667 -.128 .2396 -.0901Q.3126 -.0522 .3526 .0172Q.3927 .0866 .3927 .1824Q.3927 .2883 .3448 .3627Q.2969 .4371 .2124 .4771Q.128 .5172 .015 .5172ZM.0107 .3469Q.0608 .3469 .0937 .3276Q.1266 .3083 .1431 .2725Q.1595 .2368 .1595 .1896Q.1595 .1409 .1431 .1052Q.1266 .0694 .0937 .0486Q.0608 .0279 .0107 .0279Q-.0379 .0279 -.0715 .0479Q-.1052 .068 -.1216 .103Q-.1381 .1381 -.1381 .1881Q-.1381 .2353 -.1216 .2711Q-.1052 .3069 -.0715 .3269Q-.0379 .3469 .0107 .3469Z",
}


def uri(im, w):
    im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "WEBP", quality=92, method=6)
    return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()


def digit(x, y, d, cap, line=0.0):                                                      # white with a dark edge `line` wide, or plain black
    look = f'fill="#fff" stroke="#10151a" stroke-width="{line / cap:.4f}" stroke-linejoin="round" paint-order="stroke"' if line else 'fill="#000"'
    return f'<path transform="translate({x:.3f} {y:.3f}) scale({cap})" d="{DIGIT[d]}" {look}/>'


def minus(x, y, w, h, line):
    return f'<rect x="{x:.3f}" y="{y:.3f}" width="{w}" height="{h}" rx=".8" fill="#fff" stroke="#10151a" stroke-width="{line}" paint-order="stroke"/>'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    root = Path(a.root)
    src = root / "assets_src" / "icons_hd_lossless"
    out = Path(a.out) if a.out else root / "web" / "icons_hd"
    pic = lambda n: Image.open(src / (n + ".webp")).convert("RGBA")

    ign = pic("bonus-ignore-conditions")
    arr = np.asarray(ign).copy()
    card = arr[640 + 38:640 + 651, 31:489]                                             # the animal card of the picture
    inner = card[18:343, 19:437, :3].astype(float)                                     # its picture field: the elephant is black on yellow -> an alpha mask
    lum = inner.mean(2)
    mask = np.clip((190 - lum) / 150, 0, 1)
    mask[:26] = 0; mask[:, 408:] = 0                                                   # (what is left of the card's rounded corners)
    ele = np.zeros((*mask.shape, 4), np.uint8)
    ele[..., :3] = (33, 31, 33)
    ele[..., 3] = (mask * 255).round()
    ele = Image.fromarray(ele)
    alpha = arr[..., 3] > 128
    col = alpha[:, 800]
    rows = np.flatnonzero(col)
    h3 = (rows[-1] - rows[0] + 1) / 3                                                  # the three "-1" tags stand on top of each other: the middle one
    y0, y1 = rows[0] + h3, rows[0] + 2 * h3
    red = arr[int(y0) + 12:int(y1) - 11]
    xs = np.flatnonzero((red[..., 3] > 128).any(0) & (np.arange(red.shape[1]) > 500))
    tag = Image.fromarray(red[:, xs[0] + 6:xs[-1] + 1])

    W, H = tag.size
    ring = (.646 * W, .505 * H, .325 * W)                                              # its circle: centre and inner radius; the printed number is painted over, ours is drawn on top
    red = tuple(int(v) for v in np.median(np.asarray(tag)[40:360, 20:120, :3].reshape(-1, 3), 0))
    ImageDraw.Draw(tag).ellipse((ring[0] - ring[2], ring[1] - ring[2], ring[0] + ring[2], ring[1] + ring[2]), fill=red + (255,))
    ele, money, ticket, tag = uri(ele, 260), uri(pic("money"), 220), uri(pic("appeal"), 280), uri(tag, 280)
    o = 2.4

    def card_svg(q, cut):                                                              # the animal card; `cut`: in the pentagon, whose edge cuts it (the elephant stands lower and further right, as printed, so
        x, y, w, h = CARD                                                              # the whole head shows), and `q` further left, which makes room for the larger tag
        x -= 6 * q
        ew = 47.6 - 3.6 * q
        ex, ey, ew, band, bh = (6.6 - 3.4 * q, 69.2 - ew * 325 / 418, ew, 69, 9.4) if cut else (x + 19 * w / 458, y + 18 * h / 613, 418 * w / 458, y + 343 * h / 613, 78 * h / 613)
        return (f'<clipPath id="c"><rect x="{x + o:.3f}" y="{y + o}" width="{w - 2 * o}" height="{h - 2 * o}" rx="6.2"/></clipPath>'
                f'<rect x="{x:.3f}" y="{y}" width="{w}" height="{h}" rx="8.4" fill="#211f21"/>'
                f'<g clip-path="url(#c)"><rect x="{x:.3f}" y="{y}" width="{w}" height="{h}" fill="#ece2cf"/>'
                f'<image href="{ele}" x="{ex:.3f}" y="{ey:.3f}" width="{ew:.3f}" height="{ew * 325 / 418:.3f}" preserveAspectRatio="none"/>'
                f'<rect x="{x:.3f}" y="{band:.3f}" width="{w}" height="{bh:.3f}" fill="#f9ab12"/></g>')

    # the tags at the printed size: (the point they are scaled from, right edge, how far down they move on the tile so the pentagon cuts nothing off, svg)
    th = 45.5 * H / W
    X, Y = 56.4 + ring[0] / W * 45.5, 31 + ring[1] / H * th
    hh = 38.2 * 1355 / 1045
    U, V = 57.2 + 38.2 * .7, 31.4 + hh / 2
    tags = {
        "discount": ((57, 52.5), 98.2, 4.2,
            f'<clipPath id="m"><rect x="57.2" y="32" width="41" height="41" rx="8"/></clipPath><image href="{money}" x="57.2" y="32" width="41" height="41" clip-path="url(#m)"/>'
            f'<rect x="58" y="32.8" width="39.4" height="39.4" rx="7.4" fill="none" stroke="#c9ced2" stroke-width="1.7"/>'
            + minus(60.9, 50.2, 10.2, 4.9, 2.4) + digit(84.4, 52.6, "6", 23.4, 2.3)),
        "appeal": ((57, 56), 95.4, 5,
            f'<image href="{ticket}" x="57.2" y="31.4" width="38.2" height="{hh:.3f}" preserveAspectRatio="none"/>'
            f'<path d="M60.4 {V:.3f}h12M66.4 {V - 6:.3f}v12" stroke="#000" stroke-width="4.3"/><rect x="{U - 8.4:.3f}" y="{V - 1.7:.3f}" width="16.8" height="3.4"/>'
            + digit(U, V - 11.5, "1", 14.9) + digit(U, V + 11.5, "2", 14.9)),
        "ignore": ((57, 47), 101.9, 2.5,
            f'<image href="{tag}" x="56.4" y="31" width="45.5" height="{th:.3f}"/><clipPath id="r"><rect x="56.4" y="31" width="45.5" height="{th:.3f}"/></clipPath>'
            f'<circle cx="{X:.3f}" cy="{Y:.3f}" r="15.7" fill="none" stroke="#f6f0e2" stroke-width="2" clip-path="url(#r)"/>'
            + minus(X - 12, Y - 2.1, 7.8, 4.2, 2.2) + digit(X + 4.3, Y, "1", 18.2, 2.1)),
    }
    (out / "winter").mkdir(parents=True, exist_ok=True)

    def save(name, box, body):
        x, y, w, h = box
        s = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * 4:.2f}" height="{h * 4:.2f}" viewBox="{x} {y} {w:.3f} {h}">{body}</svg>\n'
        (out / (name + ".svg")).write_text(s, encoding="utf-8", newline="\n")
        print(name, len(s) // 1024, "KB")

    for name, ((px, py), right, down, body) in tags.items():
        k = SCALE[name]
        q = (k - 1) / .2
        put = lambda dx, dy: f'<g transform="translate({px + dx:.3f} {py + dy:.3f}) scale({k}) translate({-px} {-py})">{body}</g>'
        save("play-animal-" + name, (1, 19.5, 57 + (right - 57) * k - 1, 75.1), card_svg(0, False) + put(0, 0))
        for folder, yellow in (("", "#F8E84D"), ("winter/", "#F8E98E")):
            save(folder + "tile-play-animal-" + name, (0, 0, 117, 115),
             f'<clipPath id="p"><path d="{PEN}"/></clipPath><path d="{PEN}" fill="{yellow}"/><g clip-path="url(#p)">{card_svg(q, True)}{put(-6.2 * q, down * q)}</g>'
             f'<path d="{PEN}" fill="none" stroke="#55524B" stroke-width="5.2" stroke-linejoin="round"/>')


if __name__ == "__main__":
    main()
