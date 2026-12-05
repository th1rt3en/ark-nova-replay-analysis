# Spring riders (Park Nova, Adventure Playground)

Three spring riders on the lawn between the tree and the seesaw: a zebra, an ibex and a Malayan tapir. Each is a painted
plywood profile board in front and a tail board behind, a grey seat on a blue-grey steel bracket, turned wooden handle and
foot pegs, a matte steel coil spring with a little rust and a concrete base. They rock nose-up to nose-down
(`js/park-playground-motion.js`, `PLAYGROUND_EQUIP['rider-*']` in `js/landing.js`).

- `boards.py`: the board artwork as SVG (outline + paint, in board units; svg y = -height). Writes `boards/<animal>_<front|rear>_{sil,paint}.svg`.
- `rast.mjs`: rasterizes those SVGs to PNG (Playwright: `node rast.mjs`).
- `zstripes.py`: the zebra's stripes, one smooth stripe field per board (even widths, flowing direction).
- `rider3d.py`: builds a rider in the park's oblique view and paints it with `../equiplib.py` (same shading as the seesaw and roundabout).
- `riders_site.py`: renders the 11 rocking frames (-7 to +7 degrees, the spring bending) of each rider at 3 px per map unit and writes
  `rider-<animal>-frames.webp`, `rider-<animal>-shadow.webp`, `rider-<animal>-ground.webp` and `riders.json` (the numbers for landing.js).

Run in this folder: `python boards.py && node rast.mjs && python riders_site.py OUTDIR` (about 5 minutes; `ONLY=zebra` for one rider).
The places (anchor = the foot of the spring) and facings are `RIDERS` in `riders_site.py`.
