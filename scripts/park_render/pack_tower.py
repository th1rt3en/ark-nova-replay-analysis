"""Put the Observation Tower into the park: python pack_tower.py RENDER_BASE WEB_DIR VERSION [ROCK_PNG]
(the rock is painted: rockmock/render_full.html rasterised at 4 px per unit, its origin at (720, 600))
(RENDER_BASE.png + .json -> WEB/assets/attractions/tower.webp; park-rendered.js: META.tower and RENDERED.replay with the waving pennant)"""
import sys, json, re
from PIL import Image
B, WEB, VER = sys.argv[1:4]
im = Image.open(B + '.png'); m = json.load(open(B + '.json'))
bb = im.getbbox(); im = im.crop(bb)
im.save(f'{WEB}/assets/attractions/tower.webp', 'WEBP', quality=90, method=6)
meta = {'anchor': [round(m['anchor'][0] - bb[0], 2), round(m['anchor'][1] - bb[1], 2)], 'ppu': m['ppu'], 'size': list(im.size)}
fx, fy = m['flag']
if len(sys.argv) > 4:
    rk = Image.open(sys.argv[4]); rb = rk.getbbox(); rk = rk.crop(rb)
    rk.save(f'{WEB}/assets/attractions/tower-rock.webp', 'WEBP', quality=90, method=6)
    rmeta = {'anchor': [720 - rb[0], 600 - rb[1]], 'ppu': 4, 'size': list(rk.size)}
p = f'{WEB}/js/park-rendered.js'; s = open(p, newline='').read()
i = s.index('const META = ') + len('const META = '); j = s.index(';', i)
M = json.loads(s[i:j]); M['tower'] = meta
if len(sys.argv) > 4: M['tower-rock'] = rmeta
s = s[:i] + json.dumps(M) + s[j:]
s = re.sub(r"const V = '\?v=[^']*';", f"const V = '?v={VER}';", s)
s = s.replace('Drawing Board, Publications, Arcade).', 'Drawing Board, Publications, Arcade, Observation Tower).')
entry = f"""  replay: () => ({{
    pad: `${{hit(132, 66, 6)}}<rect x="-40" y="-300" width="88" height="280" fill="transparent" pointer-events="fill"/>`,
    body: `${{sprite('tower-rock')}}${{sprite('tower')}}<g transform="translate({fx} {fy})"><path class="flagw" d="M0 -6L24 -1L0 4Z" fill="#1D8AA1" stroke="#17262B" stroke-width="1.4" stroke-linejoin="round"/></g>`,
    foot: [132, 66, 6],
  }}),
"""
if '  replay: () => ({' in s:
    a = s.index('  replay: () => ({'); b = s.index('  }),\n', a) + len('  }),\n'); s = s[:a] + entry + s[b:]
else:
    k = s.rindex('};'); s = s[:k] + entry + s[k:]
open(p, 'w', newline='').write(s)
print(meta, 'flag', fx, fy)
