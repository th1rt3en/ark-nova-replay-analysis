# Reconstruction sandbox (Park Nova start page)

The picture on the park is `web/assets/reconstruction/sandbox-castle.webp` (1580 x 936 px, `SANDBOX_ART` in `web/js/landing.js`).
- `sandbox_paint.py`: paints the sandbox with its castle, moat, toys and frame (`python sandbox_paint.py [PPU] [out.png]`).
- `sandbox-castle-oat-beige.webp`: that painting in its first (oat beige) sand.
- `recolor_sand.py`: recolours it to the yellow play sand (`python recolor_sand.py I`, then WebP quality 90).
- The blue-grey water of the moat on the live picture was repainted by hand afterwards (25 November 2026); no script makes it.
  `moat_touchup.py` then removed the white dots along its banks and the pale streak on the left tower (run once on it).

The earlier experiments (castle building animation, concepts A-F, the still and big castle mocks and their layers) were moved
to `_to_delete/sandbox_experiments_2026-11-25/` on 25 November 2026.

- `twig_raft/` (25 November 2026): the bridge over the moat. `base2.py` paints the old lolly-stick bridge out of the live picture
  (saved as `orig.webp` beside it), `raft.py` drew the twig raft (needs `opts.py`). The raft was taken out again the same day: the live
  picture has no bridge now, the moat runs unbroken in front of the gate. The moat patch (x 792-992, y 574-690) is the same moat copied
  from 205 px to the left, with its rows shifted to meet both banks, the low-frequency colour matched at the two ends, the sand ball
  of the donor painted out; the sand under the gate is `base2.py`'s. Needs `orig.webp` + `base2.png` of that folder; not kept as a script.
