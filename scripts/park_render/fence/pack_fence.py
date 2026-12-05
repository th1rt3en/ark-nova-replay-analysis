"""Pack the palisade round the playground: python pack_fence.py OUT_DIR WEB_DIR VERSION
(OUT_DIR holds the painted sprites (atlas.mjs) and layout.json (layout.mjs); writes WEB/assets/fence/*.webp and WEB/js/park-fence.js)"""
import sys, os, json, math
from PIL import Image
OUT, WEB, VER = sys.argv[1:4]
meta = json.load(open(f'{OUT}/meta.json')); pts = json.load(open(f'{OUT}/layout.json'))
os.makedirs(f'{WEB}/assets/fence', exist_ok=True)
M = {}
for k, m in meta.items():
    im = Image.open(f'{OUT}/{k}.png'); bb = im.getbbox(); im = im.crop(bb)
    im.save(f'{WEB}/assets/fence/{k}.webp', 'WEBP', quality=88, method=6)
    M[k] = [round(m['anchor'][0] - bb[0], 1), round(m['anchor'][1] - bb[1], 1), im.size[0], im.size[1]]
POST_TOP = meta['post']['anchor'][1] / meta['post']['ppu'] - 4 + 1.5   # the lintel's middle: just over the gate posts' tops
N = len(pts)
def nearest(q): return min(range(N), key=lambda i: math.hypot(pts[i][0] - q[0], pts[i][1] - q[1]))
GATES = [nearest((743.8, 817)), nearest((1255.7, 432.4))]    # southwest, northeast (the south stretch stays closed: the Park Nova arch stands in front of it)
HALF = 3                                                     # logs left out on each side of a gate's middle
gap = set()
for g in GATES:
    for d in range(-HALF, HALF + 1): gap.add((g + d) % N)
logs = []
for i, (x, y) in enumerate(pts):
    if i in gap: continue
    v = (i * 7 + (i * i) % 5) % 12
    logs.append([i, f'log{v}', x, y])
# chunks of consecutive logs, each one item of the depth-sorted scene (its ground line = its lowest log)
items = []
chunk = []
def flush():
    if chunk: items.append([max(c[3] for c in chunk), [[c[1], c[2], c[3]] for c in chunk]])
prev = None
for c in logs:
    if prev is not None and (c[0] != prev + 1 or len(chunk) >= 4): flush(); chunk = []
    chunk.append(c); prev = c[0]
flush()
gates = []
for g in GATES:
    a, b = pts[(g - HALF - 1) % N], pts[(g + HALF + 1) % N]
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    if ang > 90: ang -= 180
    if ang < -90: ang += 180
    gates.append([[round(a[0], 1), round(a[1], 1)], [round(b[0], 1), round(b[1], 1)], round(ang, 1)])
js = f"""// [module] Park Nova: the log palisade round the playground, on the inside of the Grand Loop, with a southwest and a northeast gate
// (the south stretch, behind the Park Nova arch, has none). Painted log sprites (scripts/park_render/fence/);
// this file is written by scripts/park_render/fence/pack_fence.py, do not edit it by hand.
const DIR = '/assets/fence/', V = '?v={VER}', PPU = 4;
const f = (n) => +(+n).toFixed(2);
// per sprite: anchor x, y (the log's foot, sprite pixels), width, height
const M = {json.dumps(M)};
const img = (k, x, y, extra = '') => {{ const m = M[k]; return `<image href="${{DIR}}${{k}}.webp${{V}}" x="${{f(x - m[0] / PPU)}}" y="${{f(y - m[1] / PPU)}}" width="${{f(m[2] / PPU)}}" height="${{f(m[3] / PPU)}}" ${{extra}}/>`; }};
// [ground y of the chunk, [[sprite, x, y], ...]]
const CHUNKS = {json.dumps([[round(d, 2), [[k, round(x, 1), round(y, 1)] for k, x, y in c]] for d, c in items])};
// [post a, post b, angle of the lintel]
const GATES = {json.dumps(gates)};
const fence = CHUNKS.map(([y, logs]) => [y, `<g pointer-events="none" aria-hidden="true">${{logs.map(([k, x, yy]) => img(k, x, yy)).join('')}}</g>`]);
for (const [a, b, ang] of GATES) {{
  fence.push([a[1], `<g pointer-events="none" aria-hidden="true">${{img('post', a[0], a[1])}}</g>`]);
  fence.push([b[1], `<g pointer-events="none" aria-hidden="true">${{img('post', b[0], b[1])}}</g>`]);
  const cx = (a[0] + b[0]) / 2, cy = (a[1] + b[1]) / 2 - {POST_TOP:g};
  fence.push([Math.max(a[1], b[1]) + .2, `<g pointer-events="none" aria-hidden="true" transform="rotate(${{ang}} ${{f(cx)}} ${{f(cy)}})">${{img('lintel', cx, cy)}}</g>`]);
}}
export const FENCE = {{ stand: fence }};
"""
open(f'{WEB}/js/park-fence.js', 'w', newline='\n').write(js)
print(len(logs), 'logs', len(items), 'chunks', 'gates', gates)
