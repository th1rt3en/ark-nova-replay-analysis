# Park Nova rendered attractions

Small software renderer for the start page's attraction sprites (Research Institute, Science Library, Drawing Board,
Publications). Each `scene_*.py` builds one attraction from parametric surfaces with procedural materials (`mats.py`),
`r3d.py` z-buffers, shadow-maps and shades it, `pack.py` crops the sprites, joins animation frames into strips and writes
`web/js/park-rendered.js` (from `park-rendered.tmpl.js`) with the anchors.

Needs numpy, scipy and Pillow (system python). Run from this folder:

    bash render_all.sh                    # about 25 minutes on 2 cores, writes out/*.png
    python3 pack.py ../../web/assets/attractions ../../web/js/park-rendered.js <version>

Arguments of a scene: `PPU OUT [MODE PHASE]`; PPU 8 renders at 8 px per unit and saves at 4 px per unit. MODE is `main`
(the still sprite) or a moving part (`rotor`, `flag`, `tele` for the observatory, `ribbon` for the book tower, `bucket`
for the well) at a phase 0..1; a part is rendered with the rest of the scene around it (so it is hidden where it should
be) but only its own pixels are kept.

## Props (benches, picnic spots, flower beds)

`scene_props.py NAME YAW_DEG OUT [PPU]` renders one prop (`props.py`: materials and helpers, `props_more.py`: picnic spots and
beds; NAME e.g. `bench_iron`, `bench_log`, `picnic_table`, `picnic_tartan`, `picnic_gingham`, `bed_ring2`, `bed_planter`).
YAW turns it about the vertical so that on the map it lies along the path (a bench's long axis), with its front toward the path
or the water. `props_places.json` lists every placed prop (map position, kind, yaw, sprite). Re-render and pack:

    bash render_props.sh
    python3 pack_props.py out_props props_places.json ../../web <version>

which writes `web/assets/props/*.webp` and `web/js/park-props.js`. The sizes on the map (render units -> map units) are `SCALE`
in `pack_props.py`.

## Arcade (glass hall)

    python3 scene_arcade.py 8 out/arcade_main      # writes arcade_main.png/.json and arcade_main_glass.png (where a pane is frontmost)
    python3 glassfx.py out/arcade_main              # lays the glass reflections on: arcade_main_fx.png
    python3 pack_arcade.py out/arcade_main ../../web <version>   # web/assets/attractions/arcade.webp + META.arcade / RENDERED.mini in park-rendered.js

The panes are not drawn in 3D (the hall shows through them); `scene_arcade.py` records them and `glassfx.py` adds tint and
reflection bands. Colours: `PLUM`, `ORANGE` at the top of the scene; the roof's underside line is `ROOF`.

## Observation Tower (timber ranger lookout on its rock)

    python3 scene_tower.py 8 out/tower_main          # about 8 minutes; the .json also holds where the pennant hangs ('flag')
    python3 pack_tower.py out/tower_main ../../web <version>

The rock's outline is laid out in sheared ground coordinates (`UC, WC, UR, WR`), so it reads as a flat oval on the map;
`granite3` is its material (keep it quiet: the map's grey rock, nothing that catches the eye). `PATH_END` is where the
painted path ends on the sprite's ground; the stepping stones run from there to the steps.

The tower's rock is painted, not rendered: `rock/rock_paint.js` (painting helpers + the outcrop) is inlined into
`rock/rock_render.html` (put the script where `__JS__` stands) and rasterised with `node rock/rock_rast.mjs` (Playwright, a
transparent PNG); give that PNG to `pack_tower.py` as its fourth argument. `scene_tower.py` takes ROCK=none, TOPC, ROOFC.
