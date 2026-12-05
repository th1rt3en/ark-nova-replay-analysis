"""Crops the rendered sprites, joins the frames of each moving part into a strip, writes the webp files and park-rendered.js."""
import json, sys, os
from PIL import Image

OUT = sys.argv[1]                                  # folder for the webp files
JS = sys.argv[2]                                   # path of the generated park-rendered.js
VER = sys.argv[3]
os.makedirs(OUT, exist_ok=True)
META = {}

def meta_of(n): return json.load(open(f'out/{n}.json'))

def single(src, key):
    im = Image.open(f'out/{src}.png'); bb = im.getbbox(); m = meta_of(src)
    im = im.crop(bb); im.save(f'{OUT}/{key}.webp', 'WEBP', quality=90, method=6)
    META[key] = {'anchor': [round(m['anchor'][0] - bb[0], 2), round(m['anchor'][1] - bb[1], 2)], 'ppu': m['ppu'], 'size': list(im.size)}

def strip(srcs, key):
    ims = [Image.open(f'out/{s}.png') for s in srcs]; m = meta_of(srcs[0])
    bbs = [i.getbbox() for i in ims]
    bb = (min(b[0] for b in bbs) - 2, min(b[1] for b in bbs) - 2, max(b[2] for b in bbs) + 2, max(b[3] for b in bbs) + 2)
    fw, fh = bb[2] - bb[0], bb[3] - bb[1]
    sheet = Image.new('RGBA', (fw * len(ims), fh), (0, 0, 0, 0))
    for i, im in enumerate(ims): sheet.paste(im.crop(bb), (i * fw, 0))
    sheet.save(f'{OUT}/{key}.webp', 'WEBP', quality=90, method=6)
    META[key] = {'anchor': [round(m['anchor'][0] - bb[0], 2), round(m['anchor'][1] - bb[1], 2)], 'ppu': m['ppu'], 'size': list(sheet.size), 'frames': len(ims)}

single('obs_main', 'observatory')
strip([f'obs_rotor_{k}' for k in range(8)], 'observatory-rotor')
strip([f'obs_flag_{k}' for k in range(8)], 'observatory-pennant')
strip([f'obs_tele_{k}' for k in range(6)], 'observatory-telescope')
single('books_main', 'booktower')
strip([f'books_rib_{k}' for k in range(8)], 'booktower-ribbon')
single('studio_main', 'studio')
single('well_main', 'well')
single('well_bucket', 'well-bucket')
js = open('park-rendered.tmpl.js').read().replace('__META__', json.dumps(META)).replace('__VER__', VER)
open(JS, 'w').write(js)
print(json.dumps(META, indent=1))
