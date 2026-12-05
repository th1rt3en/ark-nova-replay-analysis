"""Pack the rendered park props (benches, split logs, picnic tables, rugs, flower beds) into web/assets/props/ and write
web/js/park-props.js, which places them. python pack_props.py RENDERS_DIR PLACES_JSON WEB_DIR VERSION

PLACES_JSON: a list of {id, kind, x, y, sprite, yaw, ...} (map units; x, y = the prop's ground centre). The renders are
RENDERS_DIR/<sprite>.png + .json (anchor = the prop's origin in output pixels, ppu = output pixels per unit)."""
import sys, os, json
from PIL import Image

REND, PLACES, WEB, VER = sys.argv[1:5]
OUT = os.path.join(WEB, 'assets', 'props'); os.makedirs(OUT, exist_ok=True)
SCALE = {'bench': 1.2, 'log': 1.2, 'table': 1.4, 'tartan': 1.25, 'gingham': 1.25, 'ring': 1.45, 'planter': 1.45}   # render units -> map units
FLAT = {'tartan', 'gingham'}                                                                                      # lie on the lawn: under everything that stands
NAME = {'bench': 'city park bench', 'log': 'split-log bench by the water', 'table': 'picnic table', 'tartan': 'tartan picnic rug',
        'gingham': 'gingham picnic blanket and basket', 'ring': 'sandstone flower bed', 'planter': 'lavender planter'}
items = json.load(open(PLACES))
meta, places = {}, []
for it in items:
    key = it['sprite']
    if key not in meta:
        im = Image.open(f'{REND}/{key}.png'); m = json.load(open(f'{REND}/{key}.json'))
        bb = im.getbbox(); im = im.crop(bb)
        fn = key.replace('__', '-').replace('_', '-')
        im.save(f'{OUT}/{fn}.webp', 'WEBP', quality=90, method=6)
        meta[key] = {'file': fn, 'anchor': [round(m['anchor'][0] - bb[0], 2), round(m['anchor'][1] - bb[1], 2)], 'ppu': m['ppu'], 'size': list(im.size)}
    places.append([key, it['kind'], round(it['x'], 1), round(it['y'], 1), SCALE[it['kind']], 'flat' if it['kind'] in FLAT else 'stand'])

js = f"""// [module] Park Nova's props: city park benches along the Grand Loop, two split-log benches by Mossbank Creek and its pond,
// two picnic tables, a tartan rug and a gingham blanket on the lawn, two sandstone flower beds and two lavender planters.
// Sprites rendered from small 3D models like the attractions (scripts/park_render/scene_props.py, props.py, props_more.py);
// this file is written by scripts/park_render/pack_props.py, do not edit it by hand (changelog "Park Nova: rendered benches, picnic spots and flower beds").
const DIR = '/assets/props/', V = '?v={VER}';
const f = (n) => +(+n).toFixed(2);
// per sprite: file, anchor (the prop's ground centre, in sprite pixels), ppu (sprite pixels per render unit), size (pixels)
const META = {json.dumps(meta)};
// [sprite, kind, x, y, scale (render units -> map units), layer]: benches and beds face or follow the paths; logs face the water
const PLACES = {json.dumps(places)};
const NAME = {json.dumps(NAME)};
function prop([key, kind, x, y, s]) {{
  const m = META[key], u = 1 / m.ppu;
  return `<g class="prop" data-prop="${{kind}}" transform="translate(${{x}} ${{y}}) scale(${{s}})" pointer-events="none" role="img" aria-label="${{NAME[kind]}}">`
    + `<image href="${{DIR}}${{m.file}}.webp${{V}}" x="${{f(-m.anchor[0] * u)}}" y="${{f(-m.anchor[1] * u)}}" width="${{f(m.size[0] * u)}}" height="${{f(m.size[1] * u)}}" preserveAspectRatio="none"/></g>`;
}}
// stand: [ground y, svg] pairs for the scene's depth-sorted items; flat: drawn on the lawn under them
export const PROPS = {{
  stand: PLACES.filter((p) => p[5] === 'stand').map((p) => [p[3], prop(p)]),
  flat: PLACES.filter((p) => p[5] === 'flat').map(prop),
}};
"""
open(os.path.join(WEB, 'js', 'park-props.js'), 'w', newline='\n').write(js)
print(len(meta), 'sprites', len(places), 'props ->', OUT)
