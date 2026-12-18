"""Winter pavilion in BGA's salmon (owner 2026-12-18, mock "Winter pavilion colours", option "BGA colour, paper grain").

Takes our recreation (assets_src/winter_candidates/pavilion_recreated.png, made by scripts/winter_pavilion_lights.py: the approved HD pavilion + vector
fairy lights) and replaces its pale pink fill (227,182,165) by the median fill of BGA's winter pavilion (234,166,132) with a soft paper grain (sigma 2.2 px,
amplitude 3). Pixels are found by their hue (the fill mixed with the black outline keeps the ratios), so the outline's antialiasing and the yellow lights stay.
Output: web/enclosures/winter/pavilion_hd.webp (1289 x 1116, same logical size 272 x 236 as the regular pavilion_hd.webp).
Needs Pillow, numpy, opencv-python:  python scripts/build_winter_pavilion.py
"""
from pathlib import Path
import numpy as np, cv2
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
r = np.asarray(Image.open(ROOT / "assets_src" / "winter_candidates" / "pavilion_recreated.png").convert("RGBA")).astype(np.float32)
R, G, B, A = (r[..., i] for i in range(4))
OLD = np.array([227, 182, 165], np.float32)
NEW = np.array([234, 166, 132], np.float32)
hue = (np.abs(G / (R + 1e-3) - 182 / 227) < 0.07) & (np.abs(B / (R + 1e-3) - 165 / 227) < 0.07) & (R > 8) & (A > 0)
t = np.clip(R / 227, 0, 1) * hue
rng = np.random.default_rng(5)
paper = cv2.GaussianBlur(rng.standard_normal(R.shape).astype(np.float32), (0, 0), 2.2)
paper /= paper.std()
new = (NEW[None, None, :] + paper[..., None] * 3.0) - OLD[None, None, :]
out = r.copy()
out[..., :3] = np.clip(r[..., :3] + new * t[..., None], 0, 255)
Image.fromarray(out.astype(np.uint8)).save(ROOT / "web" / "enclosures" / "winter" / "pavilion_hd.webp", quality=95)
