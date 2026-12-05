# Park Nova outback

Source: `park-sunbaked-gouache.webp` (the old outback picture, a mirrored tile, kept here as the source).

1. `python ob1.py` — the vegetation mask (difference from a median-filtered ground).
2. `python ob2.py` — `bare.png`: the vegetation painted out (OpenCV inpainting + the brush grain copied from bare ground), Uluru kept.
3. `python ob3.py` — every plant / rock cut out with a soft alpha into `outback-plants.webp`, numbered in `atlas.json`.
4. `python ob4_pick.py` — the hand-picked sprites (bushes, shrubs, spinifex, rocks, dry tufts) packed into
   `park-outback-plants.webp` + `sprites.json`, and `park-outback-bare.webp`. Copy both webps to `web/assets/` and the JSON into
   `OUTBACK_SPRITES` in `web/js/landing.js` (`outbackPlants()` scatters them).

Needs numpy, scipy, Pillow, opencv-python.
