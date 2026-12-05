import json, os, glob
from PIL import Image
S = '/tmp/claude-0/-home-claude/3defde72-9429-5a81-9739-ea02cbf26373/scratchpad'
R = f'{S}/pr/scripts/park_render/out_pg'; O = f'{S}/pgmock/img'
SLOT = {'tower': (905, 545), 'tree': (660, 650), 'sand': (1255, 628)}
SC = {'tower': 1.4, 'tree': 1.3, 'sand': 1.6}
pieces = {}
for f in sorted(glob.glob(f'{R}/*.png')):
    k = os.path.basename(f)[:-4]; kind = k.split('_')[0]
    im = Image.open(f); m = json.load(open(f[:-4] + '.json'))
    bb = im.getbbox(); im = im.crop(bb); ax, ay = m['anchor'][0] - bb[0], m['anchor'][1] - bb[1]; ppu = m['ppu']
    im.save(f'{O}/{k}.webp', 'WEBP', quality=86, method=6)
    x, y = SLOT[kind]; c = SC[kind] / ppu
    pieces[k] = {'l': round(x - ax * c, 2), 't': round(y - ay * c, 2), 'w': round(im.width * c, 2), 'h': round(im.height * c, 2)}
Image.open(f'{S}/bgB.png').convert('RGB').save(f'{O}/bg.jpg', quality=82)
Image.open(f'{S}/front.png').save(f'{O}/front.webp', 'WEBP', quality=86, method=6)
box = json.load(open(f'{S}/ground/box.json'))
for f in sorted(glob.glob(f'{S}/ground/g*.png')):
    Image.open(f).save(f'{O}/{os.path.basename(f)[:-4]}.webp', 'WEBP', quality=84, method=6)
json.dump({'pieces': pieces, 'ground': box}, open(f'{S}/pgmock/layout.json', 'w'))
print(len(pieces), 'pieces')
