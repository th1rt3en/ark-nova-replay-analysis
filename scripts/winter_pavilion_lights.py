"""Winter pavilion candidate "recreated" (owner 2026-12-17: kept for later, NOT used; the Winter theme shows BGA's own winter pavilion).

The approved HD pavilion (web/enclosures/pavilion_hd.webp) + fairy lights drawn as vectors after BGA's winter design: a scalloped garland under
the eaves and a spiral round each post. Geometry measured on the HD picture (1289 x 1116). Output: assets_src/winter_candidates/pavilion_recreated.png.
Needs Pillow, numpy and cairocffi:  python scripts/winter_pavilion_lights.py
To use it one day: save it as web/enclosures/winter/pavilion_hd.webp (or similar) and point the winter pavilion there (build_enclosure_sprites.py
--theme writes the pavilion into winter/sprites.json; web/js/winter.js maps the regular image name to it).
"""
import math, sys
from pathlib import Path
import cairocffi as cairo
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
src = sys.argv[1] if len(sys.argv) > 1 else ROOT / "web" / "enclosures" / "pavilion_hd.webp"
out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "assets_src" / "winter_candidates" / "pavilion_recreated.png"
out.parent.mkdir(parents=True, exist_ok=True)
base = Image.open(src).convert('RGBA')
W, H = base.size
POSTS = [434, 575, 714.5, 855]
EAVE_Y, RAIL_Y = 427, 596
TIPS = [(322, 418), (968, 418)]

def bezier_pts(p0, c, p1, n=60):
    return [((1-t)**2*p0[0]+2*(1-t)*t*c[0]+t*t*p1[0], (1-t)**2*p0[1]+2*(1-t)*t*c[1]+t*t*p1[1]) for t in [i/n for i in range(n+1)]]

# the garland: tip -> post -> post -> post -> post -> tip, each span sags
anchors = [TIPS[0]] + [(x, EAVE_Y + 2) for x in POSTS] + [TIPS[1]]
curve = []
for a, b in zip(anchors, anchors[1:]):
    sag = 9 if abs(b[0] - a[0]) > 120 else 6
    c = ((a[0]+b[0])/2, max(a[1], b[1]) + sag * 2)
    seg = bezier_pts(a, c, b)
    curve += seg if not curve else seg[1:]
# bulbs evenly along the garland
def resample(pts, step):
    out_, acc = [pts[0]], 0.0
    for p, q in zip(pts, pts[1:]):
        d = math.dist(p, q)
        while acc + d >= step:
            t = (step - acc) / d
            p = (p[0] + (q[0]-p[0])*t, p[1] + (q[1]-p[1])*t); out_.append(p); d = math.dist(p, q); acc = 0.0
        acc += d
    return out_
bulbs = resample(curve, 37)
# the spirals: a wire crossing each post, bulbs on alternating sides
wraps = []
for x in POSTS:
    pts, side = [], -1
    y = EAVE_Y + 26
    while y < RAIL_Y - 8:
        pts.append((x + side * 15, y)); side = -side; y += 24
    wraps.append(pts)

surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
cr = cairo.Context(surf)
# wire (dark, mostly lost on the silhouette, visible on the salmon between posts)
cr.set_source_rgba(0.16, 0.11, 0.08, 1); cr.set_line_width(3.2); cr.set_line_cap(cairo.LINE_CAP_ROUND); cr.set_line_join(cairo.LINE_JOIN_ROUND)
cr.move_to(*curve[0]); [cr.line_to(*p) for p in curve[1:]]; cr.stroke()
cr.set_source_rgba(0.93, 0.66, 0.22, 0.9); cr.set_line_width(4)
for pts in wraps:
    cr.move_to(*pts[0]); [cr.line_to(*p) for p in pts[1:]]; cr.stroke()
allb = bulbs + [p for w in wraps for p in w]
for (x, y) in allb:                                   # glow
    g = cairo.RadialGradient(x, y, 0, x, y, 38)
    g.add_color_stop_rgba(0, 1.0, 0.82, 0.30, 0.70); g.add_color_stop_rgba(0.4, 1.0, 0.70, 0.15, 0.28); g.add_color_stop_rgba(1, 1.0, 0.7, 0.2, 0)
    cr.set_source(g); cr.arc(x, y, 38, 0, 2*math.pi); cr.fill()
for (x, y) in allb:                                   # bulb
    g = cairo.RadialGradient(x - 3, y - 3, 0, x, y, 13)
    g.add_color_stop_rgb(0, 1.0, 0.99, 0.88); g.add_color_stop_rgb(0.55, 1.0, 0.86, 0.38); g.add_color_stop_rgb(1, 0.95, 0.62, 0.12)
    cr.set_source(g); cr.arc(x, y, 12.5, 0, 2*math.pi); cr.fill()
surf.flush()
import numpy as np
buf = np.ndarray((H, W, 4), np.uint8, surf.get_data())
rgba = buf[..., [2, 1, 0, 3]].astype(np.float32) / 255           # premultiplied BGRA -> RGBA
a = rgba[..., 3:4]
lay = np.zeros_like(rgba); lay[..., :3] = np.divide(rgba[..., :3], a, out=np.zeros_like(rgba[..., :3]), where=a > 0); lay[..., 3:] = a
overlay = Image.fromarray((lay * 255).round().astype(np.uint8), 'RGBA')
res = base.copy(); res.alpha_composite(overlay)
res.save(out)
print(len(bulbs), 'garland bulbs,', sum(map(len, wraps)), 'post bulbs')
