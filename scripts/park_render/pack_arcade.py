"""Put the rendered Arcade into the park: python pack_arcade.py RENDER_BASE WEB_DIR VERSION
(RENDER_BASE_fx.png + .json -> WEB/assets/attractions/arcade.webp; patches WEB/js/park-rendered.js: META.arcade and RENDERED.mini)"""
import sys, json, re
from PIL import Image
B, WEB, VER = sys.argv[1:4]
im = Image.open(B + '_fx.png'); m = json.load(open(B + '.json'))
bb = im.getbbox(); im = im.crop(bb)
im.save(f'{WEB}/assets/attractions/arcade.webp', 'WEBP', quality=90, method=6)
meta = {'anchor': [round(m['anchor'][0] - bb[0], 2), round(m['anchor'][1] - bb[1], 2)], 'ppu': m['ppu'], 'size': list(im.size)}
p = f'{WEB}/js/park-rendered.js'; s = open(p, newline='').read()
i = s.index('const META = ') + len('const META = '); j = s.index(';', i)
M = json.loads(s[i:j]); M['arcade'] = meta
s = s[:i] + json.dumps(M) + s[j:]
s = re.sub(r"const V = '\?v=[^']*';", f"const V = '?v={VER}';", s)
s = s.replace('/* Park Nova: the rendered attractions (Research Institute, Science Library, Drawing Board, Publications).', '/* Park Nova: the rendered attractions (Research Institute, Science Library, Drawing Board, Publications, Arcade).')
# the claw machine's chaser bulbs, over the sprite (world x = 152.5 + 3.625 k, y = 74.3, z = 14.8)
bulbs = ''.join(f'<circle class="bulb" style="animation-delay:{round(k * .15, 2)}s" cx="{round(152.5 + 3.625 * k + .46 * 14.8, 2)}" cy="{round(-74.3 - .3 * 14.8, 2)}" r="1.1"/>' for k in range(9))
entry = f"""  mini: () => ({{
    pad: hit(196, 52, 4),
    body: `${{sprite('arcade')}}{bulbs}`,
    foot: [196, 52, 4],
  }}),
"""
if '  mini: () => ({' in s:
    a = s.index('  mini: () => ({'); b = s.index('  }),\n', a) + len('  }),\n'); s = s[:a] + entry + s[b:]
else:
    k = s.rindex('};'); s = s[:k] + entry + s[k:]
open(p, 'w', newline='').write(s)
print(meta)
