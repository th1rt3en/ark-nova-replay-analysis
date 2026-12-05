"""Park Nova: smaller copies of the park's big ground pictures, for windows that show the park small and cannot zoom (portrait
phones and tablets). python ground_tiers.py WEB_DIR  -> WEB_DIR/assets/ground/<name>@<ppu>.webp (ppu = pixels per map unit)
for every tier below the picture's own sharpness. landing.js GROUND / GROUND_TIERS pick one by window width x pixel ratio."""
import sys, os
from PIL import Image
WEB = sys.argv[1]
PICS = {  # name: (file under web/, width in map units)
    'outback': ('assets/park-outback-bare.webp', 4720),
    'meadow': ('assets/park-clover-meadow.webp', 4500),
    'hedge': ('assets/park-plants/uncut-flowering-hedge.webp', 4506),
    'creek': ('assets/mossbank-creek.webp', 1966),
    'paths': ('assets/park-oat-hardpack-entrance.webp', 1820),
}
TIERS = [0.5, 0.75, 1, 1.5, 2]
os.makedirs(os.path.join(WEB, 'assets', 'ground'), exist_ok=True)
for name, (f, units) in PICS.items():
    im = Image.open(os.path.join(WEB, f)); im.load(); W, H = im.size; full = W / units
    for t in TIERS:
        if t >= full: continue
        w = round(units * t); h = round(H * w / W)
        out = os.path.join(WEB, 'assets', 'ground', f'{name}@{t:g}.webp')
        im.resize((w, h), Image.LANCZOS).save(out, quality=90, method=6, alpha_quality=100)
        print(name, f'@{t:g}', (w, h), os.path.getsize(out) // 1024, 'KB')
    print(name, 'full', round(full, 2), 'ppu', os.path.getsize(os.path.join(WEB, f)) // 1024, 'KB')
