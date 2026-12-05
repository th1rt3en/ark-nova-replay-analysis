"""The painted plywood boards of the spring riders, drawn as SVG in board units (x forward = the animal's nose, svg y = -height).
Each board: <g id=sil> (the cut outline, filled) and the paint drawn over it (clipped to the outline).
python boards.py -> boards/<animal>_<front|rear>.svg + .json (viewBox)"""
import os, json
os.makedirs('boards', exist_ok=True)
R = 16          # px per unit of the textures

# palettes (painted wood)
INK = '#26221F'
D = {}

# ---------------- EMU
emu_front_sil = '''
<path d="M5,-15 L7.5,-12.8 L9.4,-15.2 L11.6,-12.6 L13.6,-15 L15.8,-12.9 L17.6,-14.8 L19.4,-13.6
 C22.4,-16.6 23.6,-23.5 21.6,-29.5 C20.4,-33.4 19.3,-37 19.4,-42 C19.5,-48 20.6,-53.5 21.6,-57.6
 C22.4,-60.4 23.5,-61.6 25.2,-62.2 L31.2,-63.3 C32.2,-63.5 32.4,-64.6 31.5,-65.1 L26.4,-67.6
 C25.7,-71.6 22.6,-74.2 18.8,-74 C14.6,-73.8 12.2,-70.6 12.6,-66.4 C12.9,-63.2 14.2,-60.6 14.5,-57
 C14.8,-52 13.8,-46.5 12.6,-42 C11.6,-38.2 9.6,-35.4 7.2,-33.6 C5.6,-32.2 5,-29 5,-25 Z"/>'''
emu_front_paint = f'''
<!-- body feathers: dark brown, a shaggy lighter rim of strokes -->
<rect x="0" y="-80" width="40" height="80" fill="#5C4636"/>
<defs><linearGradient id="ng" x1="0" y1="-74" x2="0" y2="-40" gradientUnits="userSpaceOnUse">
 <stop offset="0" stop-color="#7F9DB4"/><stop offset=".55" stop-color="#7896AE"/><stop offset=".78" stop-color="#6A6A6C"/><stop offset="1" stop-color="#5C4636"/></linearGradient></defs>
<path d="M10,-40 C12.6,-48 14.6,-56 14,-62 L12,-76 L30,-76 L27,-62 C23,-61 21,-57 20.4,-52 L21,-40 Z" fill="url(#ng)"/>
<path d="M14.6,-66 C16.5,-63 20,-61.5 24,-62.4 L23,-60 C19.5,-59.6 16,-61 14.4,-63.2 Z" fill="#6A8AA3" opacity=".7"/>
<!-- head crown: dark feathery cap -->
<path d="M12.6,-67.5 C13,-72.5 16.4,-74.4 19.6,-74 C22.6,-73.6 24.8,-71.8 25.6,-69 C22.6,-70.4 19,-70.6 15.6,-69.6 Z" fill="#45372D"/>
<!-- beak -->
<path d="M25.6,-62.6 L31.2,-63.3 C32.2,-63.5 32.4,-64.6 31.5,-65.1 L26.3,-67.6 C25.2,-66 25,-64 25.6,-62.6 Z" fill="#3A3633"/>
<path d="M26,-64.5 L31.6,-64.3" stroke="#1E1C1A" stroke-width=".35" fill="none"/>
<!-- eye: big and friendly -->
<ellipse cx="21" cy="-67.6" rx="2.35" ry="2.5" fill="#F3F2EC"/>
<ellipse cx="21.5" cy="-67.4" rx="1.65" ry="1.85" fill="#5A3A22"/>
<ellipse cx="21.6" cy="-67.3" rx="1.05" ry="1.2" fill="{INK}"/>
<circle cx="22.15" cy="-68.05" r=".45" fill="#FFFFFF"/>
<path d="M18.6,-69.6 C19.8,-70.6 22,-70.8 23.4,-69.9" stroke="{INK}" stroke-width=".4" fill="none" stroke-linecap="round"/>
<!-- feather strokes on the body (lighter tips) and the neck -->
__FEATHERS_FRONT__
<!-- a painted outline just inside the cut -->
'''


def feathers(box, n, seed, colors=('#7A6250', '#8A7260', '#3E2F25'), sw=.5, ln=(2.2, 3.6), ang=(-115, -65)):
    import random, math
    rnd = random.Random(seed); out = []
    x0, y0, x1, y1 = box
    for _ in range(n):
        x = rnd.uniform(x0, x1); y = rnd.uniform(y0, y1); L = rnd.uniform(*ln); a = math.radians(rnd.uniform(*ang))
        c = rnd.choice(colors)
        xm, ym = x + math.cos(a) * L * .5 + rnd.uniform(-.4, .4), y - math.sin(a) * L * .5
        out.append(f'<path d="M{x:.2f},{y:.2f} Q{xm:.2f},{ym:.2f} {x + math.cos(a) * L:.2f},{y - math.sin(a) * L:.2f}" stroke="{c}" stroke-width="{sw}" fill="none" stroke-linecap="round" opacity=".9"/>')
    return '\n'.join(out)


emu_front_paint = emu_front_paint.replace('__FEATHERS_FRONT__',
    feathers((5, -34, 22, -15), 120, 1, ang=(-120, -60)) + '\n' +
    feathers((13, -50, 20, -42), 30, 2, ln=(1.4, 2.4), sw=.4))

emu_rear_sil = '''
<path d="M-5,-20 L-5,-31.5 C-8.6,-35.8 -15.6,-37.4 -21.4,-35.2 C-26.6,-33.2 -29.6,-28.6 -29.4,-23.4
 L-28.6,-17.6 L-26.8,-19.6 L-25.6,-15.4 L-23.4,-18.2 L-21.8,-14.2 L-19.6,-17.4 L-17.8,-13.6 L-15.6,-16.8
 L-13.6,-13.8 L-11.6,-16.6 L-9.6,-14.6 L-7.8,-17.6 L-6,-16.4 Z"/>'''
emu_rear_paint = f'''
<rect x="-40" y="-60" width="40" height="60" fill="#5C4636"/>
<path d="M-28,-26 C-22,-31 -14,-33 -6,-31 L-6,-36 L-30,-36 Z" fill="#665041"/>
{feathers((-29, -35, -6, -15), 170, 3, ang=(-125, -70))}
'''

# ---------------- PANDA
panda_front_sil = '''
<ellipse cx="17" cy="-46" rx="11.6" ry="10.6"/>
<circle cx="8.6" cy="-54.6" r="3.9"/><circle cx="25.4" cy="-54.6" r="3.9"/>
<path d="M4.5,-18.5 L4.5,-30 C5.2,-35.6 9.6,-38.6 15,-38 C20.8,-37.4 24.2,-33.4 24.8,-27.6 L25.4,-17.2
 C25.6,-14.4 23.2,-13 20.4,-13 C17.6,-13 16.2,-14.4 16.1,-17 L15.8,-21 C12.4,-19.2 8.4,-18.4 4.5,-18.5 Z"/>'''
panda_front_paint = f'''
<rect x="0" y="-70" width="40" height="70" fill="#EDEEEA"/>
<!-- black shoulders and front leg -->
<path d="M4.5,-18.5 L4.5,-30 C5.2,-35.6 9.6,-38.6 15,-38 C20.8,-37.4 24.2,-33.4 24.8,-27.6 L25.4,-17.2
 C25.6,-14.4 23.2,-13 20.4,-13 C17.6,-13 16.2,-14.4 16.1,-17 L15.8,-21 C12.4,-19.2 8.4,-18.4 4.5,-18.5 Z" fill="#2A2A2D"/>
<path d="M18.4,-14.6 C19.4,-15.6 21.6,-15.8 23.2,-14.8" stroke="#55555A" stroke-width=".45" fill="none" stroke-linecap="round"/>
<path d="M17.2,-30 C18.6,-26 19,-22 18.8,-18.4" stroke="#47474C" stroke-width=".5" fill="none" stroke-linecap="round"/>
<!-- the head again over the shoulders (white face, a soft shading at the jaw) -->
<ellipse cx="17" cy="-46" rx="11.6" ry="10.6" fill="#EFF0EC"/>
<ellipse cx="17" cy="-41.2" rx="9.6" ry="5.2" fill="#E3E4E0"/>
<!-- ears -->
<circle cx="8.6" cy="-54.6" r="3.9" fill="#2A2A2D"/><circle cx="25.4" cy="-54.6" r="3.9" fill="#2A2A2D"/>
<circle cx="9.0" cy="-54.2" r="1.9" fill="#3D3D42"/><circle cx="25.0" cy="-54.2" r="1.9" fill="#3D3D42"/>
<!-- eye patches (tilted drops), eyes with a shine -->
<ellipse cx="12.4" cy="-46.4" rx="2.9" ry="3.9" transform="rotate(32 12.4 -46.4)" fill="#2A2A2D"/>
<ellipse cx="21.6" cy="-46.4" rx="2.9" ry="3.9" transform="rotate(-32 21.6 -46.4)" fill="#2A2A2D"/>
<circle cx="12.9" cy="-47.1" r="1.35" fill="#F6F6F2"/><circle cx="21.1" cy="-47.1" r="1.35" fill="#F6F6F2"/>
<circle cx="13.1" cy="-46.9" r=".85" fill="{INK}"/><circle cx="20.9" cy="-46.9" r=".85" fill="{INK}"/>
<circle cx="13.4" cy="-47.3" r=".32" fill="#FFF"/><circle cx="21.2" cy="-47.3" r=".32" fill="#FFF"/>
<!-- nose and smile, cheeks -->
<path d="M15.4,-42.6 C15.4,-43.6 18.6,-43.6 18.6,-42.6 C18.6,-41.6 17.6,-40.9 17,-40.9 C16.4,-40.9 15.4,-41.6 15.4,-42.6 Z" fill="#2A2A2D"/>
<path d="M17,-40.9 L17,-39.9 M14.9,-39.6 C15.8,-38.7 16.6,-39 17,-39.9 C17.4,-39 18.2,-38.7 19.1,-39.6" stroke="#2A2A2D" stroke-width=".42" fill="none" stroke-linecap="round"/>
<ellipse cx="10.4" cy="-41.4" rx="1.8" ry="1.1" fill="#E7A7A2" opacity=".55"/>
<ellipse cx="23.6" cy="-41.4" rx="1.8" ry="1.1" fill="#E7A7A2" opacity=".55"/>
<!-- fur strokes along the face edge -->
<path d="M6.4,-41 C6.2,-44 6.6,-47.4 8,-50" stroke="#D6D7D2" stroke-width=".5" fill="none"/>
'''
panda_rear_sil = '''
<path d="M-4.5,-19.5 L-4.5,-28 C-6.6,-35.4 -12.6,-39.2 -19.4,-38.2 C-25.4,-37.2 -28.6,-32.8 -28.8,-27.2
 C-29,-22.8 -27.4,-19.4 -24.6,-17.4 L-24.8,-15.6 C-24.8,-13.4 -22.8,-12.6 -20.6,-12.6 L-14.6,-12.6
 C-12.4,-12.6 -11.2,-14 -11.4,-15.8 L-11.6,-18.4 C-9.6,-19.2 -7,-19.6 -4.5,-19.5 Z"/>
<circle cx="-27.6" cy="-34.4" r="2.5"/>'''
panda_rear_paint = f'''
<rect x="-40" y="-60" width="40" height="60" fill="#EDEEEA"/>
<path d="M-26.4,-27.6 C-22.6,-31.8 -15.4,-31.6 -12.2,-27 C-10.6,-24.6 -10.8,-21 -11.4,-18.6 L-11.4,-15.8
 C-11.2,-14 -12.4,-12.6 -14.6,-12.6 L-20.6,-12.6 C-22.8,-12.6 -24.8,-13.4 -24.8,-15.6 L-24.6,-17.4 C-27.4,-19.6 -28.4,-24.6 -26.4,-27.6 Z" fill="#2A2A2D"/>
<path d="M-23,-15 C-21.4,-16 -18.4,-16.2 -15.4,-15.2" stroke="#55555A" stroke-width=".45" fill="none" stroke-linecap="round"/>
<path d="M-20,-36.6 C-15,-37.6 -9.4,-35 -6.4,-30.4" stroke="#D6D7D2" stroke-width=".55" fill="none"/>
'''

# ---------------- TAPIR (Malayan: black head and legs, white saddle)
tapir_front_sil = '''
<path d="M5.4,-19.5 L5.2,-31 C5.2,-38 7.4,-43.2 11.6,-45.4 C15,-47 18.6,-46.6 21.6,-44.8 C25.4,-42.6 29.6,-39.6 33.2,-37
 C35.4,-35.4 36.8,-33.4 36.8,-31.2 C36.8,-29.6 35.8,-28.8 34.8,-29.2 C34,-29.6 33.8,-30.6 33.6,-31.6
 C32.6,-32.6 30.8,-32.8 29,-32.6 C27,-32.4 25.4,-31.8 23.8,-31.2 C22.6,-30.6 21.8,-29.8 21.6,-28.8
 C22.6,-26.6 23.2,-24.4 23.2,-21.6 L23.6,-16.4 C23.8,-13.8 21.6,-12.8 19.4,-12.8 C17.2,-12.8 15.8,-13.8 15.8,-16
 L15.6,-21.4 C12.2,-19.8 8.6,-19.2 5.4,-19.5 Z"/>
<ellipse cx="10.6" cy="-46.4" rx="2.5" ry="3.5" transform="rotate(-24 10.6 -46.4)"/>'''
tapir_front_paint = f'''
<rect x="0" y="-60" width="40" height="60" fill="#2C2C31"/>
<ellipse cx="10.6" cy="-46.4" rx="2.5" ry="3.5" transform="rotate(-24 10.6 -46.4)" fill="#ECEDEA"/>
<ellipse cx="10.75" cy="-46.0" rx="1.75" ry="2.75" transform="rotate(-24 10.75 -46.0)" fill="#2C2C31"/>
<ellipse cx="10.9" cy="-45.7" rx=".95" ry="1.75" transform="rotate(-24 10.9 -45.7)" fill="#4A4A52"/>
<path d="M13.4,-43.8 C17,-45 21,-44 24.6,-41.6" stroke="#4A4A52" stroke-width=".6" fill="none" stroke-linecap="round"/>
<path d="M12.4,-36.4 C14.8,-34 18,-32.8 21.2,-32.6" stroke="#46464E" stroke-width=".55" fill="none" stroke-linecap="round"/>
<path d="M29.6,-38.4 C30.2,-37.4 30.3,-36.2 29.9,-35 M31.6,-36.8 C32.2,-35.8 32.3,-34.6 31.9,-33.6 M33.6,-35.2 C34.2,-34.2 34.3,-33 33.9,-32.2" stroke="#4A4A52" stroke-width=".4" fill="none" stroke-linecap="round"/>
<path d="M24.4,-40.2 C27.6,-38.8 30.6,-37 33.4,-35" stroke="#43434B" stroke-width=".45" fill="none" stroke-linecap="round"/>
<ellipse cx="36.0" cy="-30.3" rx=".45" ry=".7" fill="#141416"/>
<path d="M28.6,-32.7 C27,-32.3 25.6,-31.8 24.6,-31.2" stroke="#56565E" stroke-width=".4" fill="none" stroke-linecap="round"/>
<ellipse cx="19.4" cy="-40.6" rx="1.7" ry="1.85" fill="#E9E8E2"/>
<ellipse cx="19.7" cy="-40.5" rx="1.2" ry="1.4" fill="#4B3020"/>
<ellipse cx="19.8" cy="-40.45" rx=".78" ry=".92" fill="{INK}"/>
<circle cx="20.2" cy="-41" r=".36" fill="#FFF"/>
<path d="M17.7,-42.2 C18.9,-43.1 20.6,-43.1 21.6,-42.2" stroke="#5A5A62" stroke-width=".35" fill="none" stroke-linecap="round"/>
<path d="M16.4,-14.4 L16.6,-13.2 M19.6,-14.6 L19.6,-13 M22.6,-14.4 L22.4,-13.2" stroke="#6A6A72" stroke-width=".45" stroke-linecap="round"/>
<path d="M15.8,-14.6 C18,-15.4 21.4,-15.4 23.6,-14.6" stroke="#58585F" stroke-width=".4" fill="none"/>
'''

# ---------------- ZEBRA (horse-like)
def poly(pts): return 'M' + ' L'.join(f'{x},{y}' for x, y in pts) + ' Z'


def stripes(clip_id, p0, d, n, gap, w, curve=0., col='#232326', phase=0.):
    import math
    out = []; nx, ny = -d[1], d[0]
    for k in range(n):
        o = (k - n / 2) * gap + phase
        ax, ay = p0[0] + nx * o - d[0] * 30, p0[1] + ny * o - d[1] * 30
        bx, by = p0[0] + nx * o + d[0] * 30, p0[1] + ny * o + d[1] * 30
        cx, cy = (ax + bx) / 2 + nx * curve, (ay + by) / 2 + ny * curve
        ww = w * (.8 + .4 * ((k * 37) % 7) / 7)
        out.append(f'<path d="M{ax:.2f},{ay:.2f} Q{cx:.2f},{cy:.2f} {bx:.2f},{by:.2f}" stroke="{col}" stroke-width="{ww:.2f}" fill="none"/>')
    return f'<g clip-path="url(#{clip_id})">' + ''.join(out) + '</g>'


zebra_mane = 'M12.2,-53.4 L10.6,-55.6 L9.8,-52.8 L8.2,-54.2 L8,-51 L6.2,-52 L6.6,-48.8 L4.6,-49.4 L5.4,-46 L3.6,-46.2 L4.6,-43 L3,-42.8 L4.2,-40 L2.8,-39.4 L4.4,-37 L3.6,-35.4 L5.4,-33.6 L8.4,-33.6 L9.8,-42 L12.8,-50.4 Z'
zebra_front_sil = f'''
<path d="M5.2,-20 L5.2,-30 C5.4,-38 7,-45 10.6,-51.4 C11.6,-53.2 13.2,-54 15,-53.4 C18.6,-52.2 22.6,-49 26,-45.6
 C28.4,-43.2 30,-41.4 30,-39.4 C30,-37.4 28.6,-36.4 26.6,-36.6 C24.4,-36.8 22.4,-37.6 20.4,-38 C18.8,-36.6 18.2,-34.4 18.6,-31.6
 C19.4,-29.6 21.6,-27.8 22.4,-25 L22.8,-16 C22.9,-13.8 21.2,-12.8 19.4,-12.8 C17.6,-12.8 16,-13.6 15.9,-15.6
 L15.7,-21 C12.4,-19.6 8.6,-19.6 5.2,-20 Z"/>
<ellipse cx="13.2" cy="-56.2" rx="1.5" ry="3.3" transform="rotate(-14 13.2 -56.2)"/>
<path d="{zebra_mane}"/>'''
zebra_front_paint = f'''
<defs>
 <clipPath id="zneck"><path d="{poly([(2, -12), (25, -12), (25, -33), (19.4, -37.6), (13.6, -49.6), (11.4, -53.6), (2, -58)])}"/></clipPath>
 <clipPath id="zleg"><path d="{poly([(14, -24), (25, -24), (25, -12), (14, -12)])}"/></clipPath>
 <clipPath id="zhead"><path d="{poly([(11.4, -53.6), (16, -54), (25.4, -46), (25, -38.6), (20.6, -38.2), (16.4, -44), (12.6, -50)])}"/></clipPath>
 <clipPath id="zmane"><path d="{zebra_mane}"/></clipPath>
</defs>
<!-- muzzle, nostril, mouth -->
<path d="M25,-44.6 C27.8,-43 30,-41.4 30,-39.4 C30,-37.4 28.6,-36.4 26.6,-36.6 C25,-36.8 23.6,-37.2 22.8,-37.6 C23.4,-40 24,-42.6 25,-44.6 Z" fill="#2E2E32"/>
<ellipse cx="28.3" cy="-40.6" rx=".55" ry=".85" transform="rotate(-30 28.3 -40.6)" fill="#141416"/>
<path d="M28.4,-37.4 C27.4,-37.1 26.2,-37.2 25.2,-37.6" stroke="#4E4E55" stroke-width=".35" fill="none" stroke-linecap="round"/>
<!-- ear: dark rim, pale inside -->
<ellipse cx="13.2" cy="-56.2" rx="1.5" ry="3.3" transform="rotate(-14 13.2 -56.2)" fill="#2A2A2D"/>
<ellipse cx="13.35" cy="-55.6" rx=".85" ry="2.3" transform="rotate(-14 13.35 -55.6)" fill="#D9D8D2"/>
<!-- big eye with a shine and lashes -->
<ellipse cx="18.6" cy="-48.2" rx="1.95" ry="2.05" fill="#F6F6F2"/>
<ellipse cx="18.95" cy="-48.1" rx="1.4" ry="1.55" fill="#4B3020"/>
<ellipse cx="19.05" cy="-48.05" rx=".9" ry="1.02" fill="{INK}"/>
<circle cx="19.5" cy="-48.6" r=".42" fill="#FFF"/>
<path d="M16.6,-49.6 C17.6,-50.8 19.8,-51 21,-50 M17,-50.3 L16.4,-51.1 M18.2,-50.8 L17.9,-51.7 M19.6,-50.9 L19.6,-51.8" stroke="{INK}" stroke-width=".35" fill="none" stroke-linecap="round"/>
<!-- hoof -->
<path d="M15.9,-15 C18,-15.6 20.8,-15.6 22.9,-15" stroke="#2A2A2D" stroke-width="2.4" fill="none"/>
'''
zebra_rear_sil = '''
<path d="M-5,-20 L-5,-31 C-8,-34.6 -14,-35.8 -19.4,-34.4 C-24.4,-33 -27.4,-29 -27.4,-24.6 C-27.4,-21.6 -26.4,-19.4 -25,-18
 L-25.2,-15.6 C-25.2,-13.6 -23.6,-12.8 -21.8,-12.8 C-20,-12.8 -18.6,-13.6 -18.6,-15.6 L-18.8,-19.8 C-14,-19.4 -9.4,-19.8 -5,-20 Z"/>
<path d="M-26.2,-31.8 C-28.4,-31 -29.2,-28.6 -29.2,-25.8 L-30.8,-21 C-31.2,-19.8 -30.6,-18.8 -29.6,-18.8 L-28,-19
 C-27.2,-19.2 -27,-20.2 -27.4,-21 L-27.6,-25.6 C-27.4,-27.8 -26.6,-29.6 -25,-30.4 Z"/>'''
zebra_rear_paint = f'''
<defs>
 <clipPath id="zr1"><path d="{poly([(-16, -36), (-4, -36), (-4, -19), (-16, -19)])}"/></clipPath>
 <clipPath id="zr2"><path d="{poly([(-16, -36), (-26, -36), (-28, -24), (-20, -19), (-16, -19)])}"/></clipPath>
 <clipPath id="zr3"><path d="{poly([(-27, -20), (-18, -20), (-18, -12), (-27, -12)])}"/></clipPath>
</defs>
<path d="M-29.4,-25.8 L-30.8,-21 C-31.2,-19.8 -30.6,-18.8 -29.6,-18.8 L-28,-19 C-27.2,-19.2 -27,-20.2 -27.4,-21 L-27.6,-25.6 Z" fill="#232326"/>
<path d="M-25.2,-15 C-23,-15.6 -20.6,-15.6 -18.6,-15" stroke="#2A2A2D" stroke-width="2.4" fill="none"/>
'''

# ---------------- IBEX: big ridged horns that curve back over the neck and end in round, blunt tips
ibex_horn = ('M17.6,-45.6 C18.6,-53.6 12.6,-60.6 5.6,-58.4 C1.6,-57 0,-52.6 1.8,-49.4 C2.6,-48 4.4,-47.8 5.2,-49 '
             'C5.6,-49.6 5.4,-50.4 5.2,-51.2 C5.6,-54 9.4,-55.2 11.8,-52.6 C13.4,-50.8 13.6,-48.4 13.4,-46.4 Z')
ibex_front_sil = f'''
<path d="M5.2,-20 L5.2,-31 C5.6,-37 7.6,-42 11.2,-45.4 C13.4,-47.4 16.6,-47.2 19,-45.6 C21.6,-44 24.4,-41.8 26.4,-39.6
 C27.6,-38.2 27.6,-36.6 26.4,-35.8 C25.2,-35 23.4,-35.2 21.8,-35.6 C21.4,-34.4 21,-32.8 20.4,-31.8 C20,-31.2 19.4,-31.4 19.2,-32.2
 L18.8,-33.8 C18.2,-32.4 18.6,-30.6 19.8,-28.6 C21,-26.4 21.6,-24 21.6,-21.6 L22,-16 C22.1,-13.8 20.4,-12.8 18.6,-12.8
 C16.8,-12.8 15.4,-13.6 15.3,-15.6 L15.2,-21 C11.8,-19.6 8.4,-19.6 5.2,-20 Z"/>
<path d="{ibex_horn}" transform="translate(1.3 -.7)"/>
<path d="{ibex_horn}"/>
<ellipse cx="11" cy="-43.6" rx="2.8" ry="1.25" transform="rotate(28 11 -43.6)"/>'''


def ridges():
    # rounded ridges across the horn, following its curve (centre line points and the horn's width there)
    import math
    out = []
    cl = [(15.6, -46.4, 3.6), (15.9, -50, 3.5), (14.6, -53.4, 3.3), (12, -55.8, 3.1), (8.8, -56.6, 2.9), (5.8, -55.4, 2.6), (3.8, -53, 2.4)]
    for (x0, y0, w0), (x1, y1, w1) in zip(cl[:-1], cl[1:]):
        dx, dy = x1 - x0, y1 - y0; L = math.hypot(dx, dy); nx, ny = -dy / L, dx / L
        for t in (.25, .75):
            x, y, w = x0 + dx * t, y0 + dy * t, (w0 + (w1 - w0) * t) / 2
            out.append(f'<path d="M{x - nx * w:.2f},{y - ny * w:.2f} Q{x + dx / L * .5:.2f},{y + dy / L * .5:.2f} {x + nx * w:.2f},{y + ny * w:.2f}" stroke="#4E4134" stroke-width=".42" fill="none" stroke-linecap="round"/>')
            out.append(f'<path d="M{x - nx * w + dx / L * .45:.2f},{y - ny * w + dy / L * .45:.2f} Q{x + dx / L * .95:.2f},{y + dy / L * .95:.2f} {x + nx * w + dx / L * .45:.2f},{y + ny * w + dy / L * .45:.2f}" stroke="#A8957C" stroke-width=".3" fill="none" stroke-linecap="round"/>')
    return ''.join(out)


ibex_front_paint = f'''
<rect x="0" y="-62" width="40" height="62" fill="#8E7155"/>
<!-- the far horn, darker, then the near horn with its ridges -->
<path d="{ibex_horn}" transform="translate(1.3 -.7)" fill="#5C4E40"/>
<path d="{ibex_horn}" fill="#7B6A57"/>
<path d="M5.4,-57.2 C9.6,-58.6 14.4,-57 16.4,-52" stroke="#93826C" stroke-width=".7" fill="none" stroke-linecap="round"/>
{ridges()}
<!-- dark chest stripe and leg front, a paler belly line and muzzle -->
<path d="M18.6,-33.6 C18,-31.4 18.8,-29.4 20.2,-27.4 C21.2,-25.6 21.6,-23.4 21.7,-21 L22,-16 L19.6,-16 L19.4,-21.4 C19.2,-25.2 18,-28 16.8,-30.4 C16.4,-31.6 17.4,-33.2 18.6,-33.6 Z" fill="#4E3D2E"/>
<path d="M5,-20 C8.6,-19.6 12,-19.8 15.3,-21.2 L15.3,-23 C12,-21.6 8.4,-21.4 5,-21.8 Z" fill="#B49A7C"/>
<path d="M23.4,-41.8 C25,-40.6 26.6,-39.6 27,-38 C27.4,-36.6 26.4,-35.6 25,-35.4 C23.6,-35.3 22.4,-35.6 21.8,-36 C22,-38 22.6,-40.2 23.4,-41.8 Z" fill="#B09378"/>
<ellipse cx="25.9" cy="-38.4" rx=".42" ry=".62" transform="rotate(-35 25.9 -38.4)" fill="#3A2C22"/>
<path d="M25.6,-36.2 C24.8,-36 24,-36.1 23.2,-36.4" stroke="#5A4535" stroke-width=".35" fill="none" stroke-linecap="round"/>
<!-- a little beard -->
<path d="M21.8,-35.6 C21.4,-34.4 21,-32.8 20.4,-31.8 C20,-31.2 19.4,-31.4 19.2,-32.2 L18.8,-33.8 C19.6,-34.8 20.6,-35.4 21.8,-35.6 Z" fill="#4E3D2E"/>
<!-- ear -->
<ellipse cx="11" cy="-43.6" rx="2.8" ry="1.25" transform="rotate(28 11 -43.6)" fill="#7A604A"/>
<ellipse cx="11.3" cy="-43.4" rx="1.8" ry=".6" transform="rotate(28 11.3 -43.4)" fill="#C7AF94"/>
<!-- big friendly eye -->
<ellipse cx="17.9" cy="-42.2" rx="1.85" ry="1.95" fill="#F4F2EA"/>
<ellipse cx="18.2" cy="-42.1" rx="1.35" ry="1.5" fill="#8A5A22"/>
<ellipse cx="18.3" cy="-42.05" rx=".85" ry=".98" fill="{INK}"/>
<circle cx="18.75" cy="-42.6" r=".4" fill="#FFF"/>
<path d="M16,-43.6 C17,-44.7 19,-44.8 20.2,-43.9" stroke="{INK}" stroke-width=".35" fill="none" stroke-linecap="round"/>
<path d="M12.6,-36.6 C14.4,-34.6 16.4,-33.8 18.2,-33.8" stroke="#7A5E45" stroke-width=".5" fill="none" stroke-linecap="round"/>
<!-- hoof -->
<path d="M15.3,-15 C17.4,-15.6 19.8,-15.6 22,-15" stroke="#3A2E25" stroke-width="2.4" fill="none"/>
<path d="M18.6,-13.4 L18.6,-14.4" stroke="#6A5A4C" stroke-width=".4"/>
'''
ibex_rear_sil = '''
<path d="M-5,-20 L-5,-31.6 C-8,-34.8 -13.6,-35.8 -18.8,-34.6 C-23.6,-33.4 -26.6,-29.6 -26.6,-25.2 C-26.6,-22.2 -25.6,-20 -24.4,-18.6
 L-24.6,-15.6 C-24.6,-13.6 -23,-12.8 -21.2,-12.8 C-19.4,-12.8 -18,-13.6 -18,-15.6 L-18.2,-19.8 C-13.6,-19.4 -9.2,-19.8 -5,-20 Z"/>
<path d="M-25.4,-32.4 C-27.2,-33.6 -28.6,-33.4 -28.8,-32.2 C-28.9,-31.2 -27.8,-30.4 -26.2,-30.2 Z"/>'''
ibex_rear_paint = '''
<rect x="-40" y="-60" width="40" height="60" fill="#8E7155"/>
<path d="M-25.4,-32.4 C-27.2,-33.6 -28.6,-33.4 -28.8,-32.2 C-28.9,-31.2 -27.8,-30.4 -26.2,-30.2 Z" fill="#4E3D2E"/>
<path d="M-24.6,-26 C-24,-22 -22,-20.4 -20,-20 L-18.2,-19.8 L-18.2,-21.6 C-20.4,-22 -22.6,-23.6 -23.6,-26.6 Z" fill="#7A604A"/>
<path d="M-5,-20 C-9.2,-19.8 -13.6,-19.4 -18.2,-19.8 L-18.2,-21.6 C-13.6,-21.2 -9.2,-21.6 -5,-21.8 Z" fill="#B49A7C"/>
<path d="M-20.8,-34.4 C-15.6,-35.6 -9.6,-34.6 -6.2,-31.6" stroke="#A38668" stroke-width=".6" fill="none"/>
<path d="M-24.6,-15 C-22.4,-15.6 -20.2,-15.6 -18,-15" stroke="#3A2E25" stroke-width="2.4" fill="none"/>
'''

tapir_rear_sil = '''
<path d="M-4.5,-19.5 L-4.5,-33.6 C-9,-37.4 -17.6,-38.6 -23.6,-36 C-28.4,-33.8 -30.2,-29.4 -29.6,-25
 C-29.2,-22.6 -27.8,-20.6 -26,-19.4 L-26,-16.2 C-26,-13.8 -24,-12.8 -21.8,-12.8 C-19.6,-12.8 -18.2,-13.8 -18.2,-16
 L-18.4,-19.6 C-13.6,-19.4 -9,-19.8 -4.5,-19.5 Z"/>
<path d="M-29.4,-28.4 C-31,-28.8 -31.8,-27.6 -31.2,-26.4 C-30.8,-25.8 -30,-25.8 -29.4,-26.2 Z"/>'''
tapir_rear_paint = f'''
<rect x="-40" y="-60" width="40" height="60" fill="#2C2C31"/>
<!-- the white saddle over the back and rump -->
<path d="M-4.5,-33.6 C-9,-37.4 -17.6,-38.6 -23.6,-36 C-28.4,-33.8 -30.2,-29.4 -29.6,-25 C-29.4,-23.6 -28.8,-22.4 -28,-21.6
 C-25.4,-24.4 -21.6,-25.4 -18,-24 C-15.4,-23 -13.6,-21.6 -12,-20.2 L-4.5,-20.4 Z" fill="#ECEDEA"/>
<path d="M-27.6,-22 C-24.8,-24.8 -20.6,-25.4 -17.4,-23.8" stroke="#C9CAC6" stroke-width=".5" fill="none"/>
<path d="M-23.4,-14.4 L-23.4,-13.2 M-20.6,-14.4 L-20.6,-13.2" stroke="#6A6A72" stroke-width=".45" stroke-linecap="round"/>
<path d="M-25.8,-14.6 C-24,-15.4 -20.4,-15.4 -18.4,-14.6" stroke="#58585F" stroke-width=".4" fill="none"/>
<path d="M-24.6,-20 C-23.2,-18 -22.8,-16.4 -22.6,-15.4" stroke="#44444C" stroke-width=".5" fill="none" stroke-linecap="round"/>
'''

BOARDS = dict(
    emu_front=(emu_front_sil, emu_front_paint, (3, -76, 34, -11)),
    emu_rear=(emu_rear_sil, emu_rear_paint, (-31, -39, -3, -11)),
    panda_front=(panda_front_sil, panda_front_paint, (3, -60, 30, -11)),
    panda_rear=(panda_rear_sil, panda_rear_paint, (-31, -40, -3, -11)),
    tapir_front=(tapir_front_sil, tapir_front_paint, (3, -51, 38, -11)),
    zebra_front=(zebra_front_sil, zebra_front_paint, (2, -60, 31, -11)),
    zebra_rear=(zebra_rear_sil, zebra_rear_paint, (-32, -37, -3, -11)),
    ibex_front=(ibex_front_sil, ibex_front_paint, (0, -61, 29, -11)),
    ibex_rear=(ibex_rear_sil, ibex_rear_paint, (-30, -37, -3, -11)),
    tapir_rear=(tapir_rear_sil, tapir_rear_paint, (-33, -40, -3, -11)),
)

for k, (sil, paint, (x0, y0, x1, y1)) in BOARDS.items():
    w, h = x1 - x0, y1 - y0
    for kind in ('sil', 'paint'):
        body = (f'<g fill="#000">{sil}</g>' if kind == 'sil' else
                f'<defs><clipPath id="c">{sil}</clipPath></defs><g clip-path="url(#c)">{paint}</g>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * R}" height="{h * R}" viewBox="{x0} {y0} {w} {h}">{body}</svg>')
        open(f'boards/{k}_{kind}.svg', 'w').write(svg)
    json.dump(dict(box=[x0, y0, x1, y1], R=R), open(f'boards/{k}.json', 'w'))
print('ok')
