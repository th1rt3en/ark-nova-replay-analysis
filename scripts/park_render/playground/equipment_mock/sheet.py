import json, os, sys
from PIL import Image
H = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(H, 'out')
POS = dict(S=(1125, 772), R=(962, 758)); CL = (800, 520)


def comp(ids, base=None):
    im = (base or Image.open(os.path.join(H, 'base_close.png'))).convert('RGBA')
    for layer in ('ground', 'body'):
        for i in sorted(ids, key=lambda i: POS[i[0]][1]):
            m = json.load(open(os.path.join(O, f'{i}.json'))); u0, v0 = m['box'][:2]; ax, ay = POS[i[0]]
            L = Image.open(os.path.join(O, f'{i}_{layer}.png'))
            im.alpha_composite(L, (int((ax + u0 - CL[0]) * 3), int((ay + v0 - CL[1]) * 3)))
    return im


if __name__ == '__main__':
    tiles = [comp([f'S{k}', f'R{k}']).convert('RGB') for k in range(1, 6)]
    w, h = tiles[0].size; sc = .5
    sh = Image.new('RGB', (int(w * sc) * 3, int(h * sc) * 2), 'white')
    for n, t in enumerate(tiles):
        sh.paste(t.resize((int(w * sc), int(h * sc)), Image.LANCZOS), ((n % 3) * int(w * sc), (n // 3) * int(h * sc)))
    sh.save(os.path.join(H, sys.argv[1] if len(sys.argv) > 1 else 'sheet.png'))
