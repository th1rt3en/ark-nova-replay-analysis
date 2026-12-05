# Input pictures for an image-to-3D pelican (23 November 2026)

The approved painted pelican (standing views) on a transparent 1024 x 1024 square, all at the same scale with the feet on the same line, for a multi-view image-to-3D tool (Tripo, Meshy, Rodin):

- `1_front.png` (the bird faces the camera)
- `2_side_facing_right.png` (`pel_12.png`)
- `3_back.png`
- `4_side_facing_left.png` (the same profile, mirrored)

Settings: multi-view, symmetry on, textured (base colour; PBR maps are not used), about 15 000 to 30 000 triangles, export **GLB without Draco / meshopt compression**. Legs and feet do not matter (the animated legs of `web/js/pond-pelican.js` replace them). Put the chosen model at `../model/pelican.glb`; `web/js/glb-lite.js` reads it. Made by hand from `pel_10.png`, `pel_12.png`, `pel_14.png` (scale 2.2, the soles at 92 % of the height).
