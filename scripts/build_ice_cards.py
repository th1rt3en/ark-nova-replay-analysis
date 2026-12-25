"""Winter theme: the icy tone of the animal (A), sponsor (S) and project (P) cards (changelog 204).

Writes web/cards/ice/<key>.webp and web/cards_large/ice/<key>.webp (and web/project_strips/ice/<key>.webp) from the regular card
pictures (from web/cards/winter/ where BGA's winter art exists). Only the card's own colours move; the photo stays:
  animals   orange band -> peach (hue -6, saturation x.62, value x1.08), cream body -> ice (80 % of #DCEAF2)
  sponsors  barely there: the blue band, the flat blue corner tab / top pill and the pale body move a hair toward cyan / ice (owner 2026-12-18: option C)
  projects  green (band, body, shields, corner badge) -> turquoise (hue +36)
  endgame   (F, changelog 214) terracotta header / body / corner tab -> pale lavender-slate, olive table cells -> turquoise sage
  shields   the conservation shield printed on animals, sponsors and endgame cards (below the photo) -> turquoise like the shield icon
The JS side (web/js/winter.js `winterCardUrl`) points every /cards/<key>.webp and /cards_large/<key>.webp at the ice folder while the Winter theme is on.
Run with the system python (needs Pillow, numpy, opencv-python):  python scripts/build_ice_cards.py [--only A401,S201]
"""
import os, re, sys
import numpy as np, cv2
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, 'web')
KEY = re.compile(r'^([APSF])\d+(_ns|_sw|_MW)?$')
ICE = np.array([0xDC, 0xEA, 0xF2], np.float32)

def hsv(a): return cv2.cvtColor(a, cv2.COLOR_RGB2HSV).astype(np.float32)
def back(h):
    h = h.copy(); h[..., 0] = np.mod(h[..., 0], 180); h[..., 1:] = np.clip(h[..., 1:], 0, 255)
    return cv2.cvtColor(h.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)
def soft(m, s=1.0): return cv2.GaussianBlur(m.astype(np.float32), (0, 0), s)[..., None]

def endgame_tab(rgb, s):
    """The corner tab of an endgame card: (width, height, soft mask of its shape, the rounded corner included). Its width differs from card to card."""
    a = rgb.astype(np.float32); y, x = int(round(92 * s)), int(round(5 * s))                     # (under the icons and left of them: only the tab's flat colour)
    away = np.sqrt(((a - a[y, x]) ** 2).sum(-1))
    w = int(np.argmax(away[y, int(60 * s):] > 45)) + int(60 * s); h = int(np.argmax(away[y:, x] > 45)) + y
    w += 1; h += 1; r = int(round(10 * s)); m = np.zeros((h + 2, w + 2), np.float32)          # (one pixel more: the soft edge belongs to the tab)
    cv2.rectangle(m, (0, 0), (w, h - r), 1, -1); cv2.rectangle(m, (0, 0), (w - r, h), 1, -1); cv2.circle(m, (w - r, h - r), r, 1, -1, cv2.LINE_AA)
    return w + 2, h + 2, m[..., None]

def tone(rgb, kind, whole=False):
    """rgb: HxWx3 uint8 of a whole card; returns the icy version."""
    H, W = rgb.shape[:2]; s = H / 503.0
    y0 = 0 if whole else int(round(252 * s))       # the photo ends here (band and body below); a strip has none
    out = rgb.astype(np.float32)
    if kind == 'S':
        regions = [(0, 0, W, H)]
    elif kind == 'F' and not whole:
        tw, th, tab = endgame_tab(rgb, s)
        regions = [(0, y0, W, H), (0, 0, tw, th)]                         # below the photo + the corner tab, exactly its shape (a fixed box left a red edge on the wide tabs and tinted the photo beside the narrow ones)
    elif kind == 'P' and not whole:
        regions = [(0, y0, W, H), (0, 0, int(150 * s), int(95 * s))]      # below the photo + the corner badge
    else:
        regions = [(0, y0, W, H)]
    for (x0, ya, x1, yb) in regions:
        r = rgb[ya:yb, x0:x1]; h = hsv(r); hu, sa, va = h[..., 0], h[..., 1], h[..., 2]
        cur = out[ya:yb, x0:x1]
        if kind == 'A':
            orange = (hu >= 8) & (hu <= 24) & (sa > 140) & (va > 150)
            mo = soft(orange, .8); h2 = h.copy(); h2[..., 0] -= 6; h2[..., 1] *= .62; h2[..., 2] *= 1.08
            cur = cur * (1 - mo) + back(h2) * mo
            wv = np.clip((va - 185) / 40, 0, 1) * np.clip((115 - sa) / 30, 0, 1) * ((hu >= 5) & (hu <= 32))
            mc = soft(wv, 1.0); t = ICE * (r.astype(np.float32).mean(-1, keepdims=True) / 245.0)
            cur = cur * (1 - mc * .8) + t * (mc * .8)
        elif kind == 'S':                                                  # (the whole card: the band, and on the photo only the flat blue parts: corner tab, top pill)
            yy = (np.arange(ya, yb)[:, None] / s)                          # rows in the 503 px layout
            k = max(3, int(round(5 * s)) | 1); g = cv2.cvtColor(r, cv2.COLOR_RGB2GRAY).astype(np.float32)
            mu = cv2.blur(g, (k, k)); sd = np.sqrt(np.maximum(cv2.blur(g * g, (k, k)) - mu * mu, 0))
            blue = (hu >= 95) & (hu <= 118) & (sa > 90) & (va > 110)
            band = blue & ((yy >= 252) | (sd < 7)); band &= ~((yy < 252) & (yy > 130))
            mb = soft(band, .8); h2 = h.copy(); h2[..., 0] -= 3; h2[..., 1] *= .95; h2[..., 2] *= 1.04
            cur = cur * (1 - mb) + back(h2) * mb
            wv = np.clip((va - 185) / 40, 0, 1) * np.clip((70 - sa) / 25, 0, 1) * ((hu >= 85) & (hu <= 125)) * (yy >= 252)
            mc = soft(wv, 1.0); t = ICE * (r.astype(np.float32).mean(-1, keepdims=True) / 240.0)
            cur = cur * (1 - mc * .30) + t * (mc * .30)
        elif kind == 'F':                                                  # endgame cards: terracotta -> pale lavender slate (saturation x.43, owner 2026-12-18), olive cells -> turquoise sage
            terr = (hu >= 3) & (hu <= 24) & (sa >= 22)
            mt = soft(terr * np.clip((sa - 18) / 30, 0, 1), .8)
            if not ya:                                                     # the tab's edge pixels, half tab and half photo, take the colour in full: no red line around the tab
                rim = (tab > 0) & (cv2.erode(tab[..., 0], np.ones((7, 7), np.uint8), borderType=cv2.BORDER_REPLICATE)[..., None] < 1)
                mt = np.maximum(mt, rim * (((hu <= 26) | (hu >= 168)) & (sa >= 12))[..., None])
            h2 = h.copy(); h2[..., 0] += 108; h2[..., 1] *= .43; h2[..., 2] *= 1.05
            cur = cur * (1 - mt) + back(h2) * mt
            cell = (hu >= 25) & (hu <= 45) & (sa >= 30)
            mc2 = soft(cell * np.clip((sa - 24) / 30, 0, 1), .8); h4 = h.copy(); h4[..., 0] += 50; h4[..., 1] *= .85; h4[..., 2] *= 1.02
            cur = cur * (1 - mc2) + back(h4) * mc2
        else:                                                              # projects: every green
            g = (hu >= 36) & (sa >= 18)                                    # (the card's own green is hue 51-62; the teal of an icon, e.g. the herbivore plate, is 77-80 and stays as drawn: icons are never tinted, owner 2026-12-19)
            m = soft(g * np.clip((sa - 14) / 40, 0, 1) * np.clip((72 - hu) / 6, 0, 1), .8); h2 = h.copy(); h2[..., 0] += 36; h2[..., 1] *= .92; h2[..., 2] *= 1.05
            cur = cur * (1 - m) + back(h2) * m
        if kind in ('A', 'S', 'F'):                                         # the conservation shield printed on the card (below the photo only): its greens -> turquoise, like the icon
            yyy = np.arange(ya, yb)[:, None] / s
            sh = (hu >= 46) & (hu <= 80) & (sa >= 50) & (yyy >= 252)
            msh = soft(sh * np.clip((sa - 40) / 40, 0, 1), .8); h3 = hsv(np.clip(cur, 0, 255).astype(np.uint8)); h3[..., 0] += 36; h3[..., 1] *= .92; h3[..., 2] *= 1.05
            cur = cur * (1 - msh) + back(h3) * msh
        out[ya:yb, x0:x1] = cur if kind != 'F' or ya else out[ya:yb, x0:x1] * (1 - tab) + cur * tab
    return np.clip(out, 0, 255).astype(np.uint8)

def one(src, dst, kind, q, whole=False):
    if os.path.exists(dst) and os.path.getsize(dst) > 0 and '--force' not in sys.argv and os.path.getmtime(dst) > os.path.getmtime(__file__): return          # (resumes an interrupted run: a non-empty file newer than this script is done; --force redoes everything)
    im = Image.open(src); alpha = im.getchannel('A') if im.mode == 'RGBA' else None
    res = Image.fromarray(tone(np.array(im.convert('RGB')), kind, whole))
    if alpha is not None: res.putalpha(alpha)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    res.save(dst + '.tmp', 'WEBP', quality=q, method=4); os.replace(dst + '.tmp', dst)          # (written under another name first: an interrupted run never leaves a cut or empty picture, changelog 227)

def main():
    only = None
    if '--only' in sys.argv: only = set(sys.argv[sys.argv.index('--only') + 1].split(','))
    n = 0
    for folder, q in (('cards', 90), ('cards_large', 88)):
        d = os.path.join(WEB, folder)
        for f in sorted(os.listdir(d)):
            k, ext = os.path.splitext(f); m = KEY.match(k)
            if ext != '.webp' or not m or (only and k not in only): continue
            w = os.path.join(d, 'winter', f)
            one(w if os.path.exists(w) else os.path.join(d, f), os.path.join(d, 'ice', f), m.group(1), q); n += 1
    d = os.path.join(WEB, 'project_strips')
    for f in sorted(os.listdir(d)):
        k, ext = os.path.splitext(f)
        if ext == '.webp' and re.match(r'^P[0-9]+(_MW)?$', k) and not (only and k not in only):
            one(os.path.join(d, f), os.path.join(d, 'ice', f), 'P', 90, whole=True); n += 1
    print('images written:', n)

if __name__ == '__main__': main()
