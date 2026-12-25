"""Cut the icon of what an endgame card counts out of the card's own picture (the tab at its top left) into `web/endgame_icons/<key>.webp` (the Winter theme's
icy cards into `web/endgame_icons/ice/`), for the strip with the count
and the points on the card (`web/js/egpoints.js`). Run it again (system python with Pillow and numpy) after `build_cards.py` / `build_ice_cards.py` when an endgame card changed:

    python scripts/build_endgame_icons.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

WEB = Path(__file__).resolve().parents[1] / "web"
OUT = WEB / "endgame_icons"
SKIP = {"F004", "F009", "F017"}             # 1 point for each: these cards never show a count (egpoints.js `EACH`)
LEFT, TOP, BOTTOM = 125, 14, 188            # the part of the tab right of the hourglass, on the 745 x 1040 card


def cut(path: Path) -> Image.Image:
    a = np.asarray(Image.open(WEB / "cards_large" / path.name).convert("RGB")).astype(float)      # (the shape comes from the normal card: the tab of an icy one keeps a red rim)
    tab = a[190, 30]                                                                # the flat colour of the tab
    away = np.sqrt(((a - tab) ** 2).sum(2))
    end = int(np.argmax(away[190, 60:] > 45)) + 60                                  # where the tab ends
    part = (slice(TOP, BOTTOM), slice(LEFT, end - 6))
    crop, away = a[part], away[part]
    mask = Image.new("L", (crop.shape[1] + 2, crop.shape[0] + 2), 255)              # (a frame of 1 px, so that the fill reaches every side)
    mask.paste(Image.fromarray(np.where(away < 22, 255, 0).astype("uint8")), (1, 1))
    ImageDraw.floodfill(mask, (0, 0), 128)                                          # the tab around the icon, never a similar colour inside it
    outside = Image.fromarray(np.where(np.asarray(mask) == 128, 255, 0).astype("uint8"))
    near = np.asarray(outside.filter(ImageFilter.MaxFilter(5)))[1:-1, 1:-1] > 0
    outside = np.asarray(outside)[1:-1, 1:-1] > 0
    alpha = np.where(outside, 0, np.where(near, np.clip(away / 90, 0, 1), 1))       # soft edges, without the tab's colour in them
    rgb = np.clip((crop - tab * (1 - alpha[..., None])) / np.maximum(alpha[..., None], .05), 0, 255)
    if path.parent.name == "ice":
        ice = np.asarray(Image.open(path).convert("RGB")).astype(float)[part]
        rgb = np.where(near[..., None], rgb, ice)
    icon = Image.fromarray(np.dstack([rgb, alpha * 255]).astype("uint8"), "RGBA")
    return icon.crop(Image.fromarray((alpha > .3).astype("uint8") * 255).getbbox())


def main() -> None:
    for path in sorted((WEB / "cards_large").glob("F0*.webp")) + sorted((WEB / "cards_large" / "ice").glob("F0*.webp")):
        key = path.stem
        if key.endswith("_MW") or key in SKIP:                                      # (the Marine Worlds cards have the same icon)
            continue
        icon = cut(path)
        out = OUT / "ice" if path.parent.name == "ice" else OUT
        out.mkdir(parents=True, exist_ok=True)
        icon.save(out / f"{key}.webp", quality=92, method=6)
        print(out.name, key, icon.size)


if __name__ == "__main__":
    main()
