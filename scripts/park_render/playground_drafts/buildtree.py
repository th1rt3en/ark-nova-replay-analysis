import json, os, glob
from PIL import Image
S = '/tmp/claude-0/-home-claude/3defde72-9429-5a81-9739-ea02cbf26373/scratchpad'
R = f'{S}/pr/scripts/park_render/out_tr'; O = f'{S}/treemock/img'
X, Y, SC = 1000, 660, 1.5
pieces = {}
for k in ['oak_wrap', 'boab_hollow', 'sequoia_spiral', 'fig_bridge', 'gum_sail', 'linden_dance', 'chestnut_village']:
    f = f'{R}/{k}.png'
    if not os.path.exists(f): continue
    im = Image.open(f); m = json.load(open(f[:-4] + '.json'))
    bb = im.getbbox(); im = im.crop(bb); ax, ay = m['anchor'][0] - bb[0], m['anchor'][1] - bb[1]; c = SC / m['ppu']
    im.save(f'{O}/{k}.webp', 'WEBP', quality=86, method=6)
    pieces[k] = {'l': round(X - ax * c, 2), 't': round(Y - ay * c, 2), 'w': round(im.width * c, 2), 'h': round(im.height * c, 2)}
Image.open(f'{S}/bg2B.png').convert('RGB').save(f'{O}/bg.jpg', quality=82)
Image.open(f'{S}/front2.png').save(f'{O}/front.webp', 'WEBP', quality=86, method=6)
for g in ('w1', 'w2'): Image.open(f'{S}/ground/{g}.png').save(f'{O}/{g}.webp', 'WEBP', quality=84, method=6)
lay = {'pieces': pieces, 'ground': json.load(open(f'{S}/ground/box.json'))}
t = open(f'{S}/treemock/tmpl.html').read().replace('__LAYOUT__', json.dumps(lay))
open(f'{S}/treemock/index.html', 'w').write(t)
print(len(pieces), 'trees')
