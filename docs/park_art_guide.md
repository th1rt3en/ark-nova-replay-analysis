# Park Nova art guide: style and working method (for AI agents)

Read this before you make or change anything that is drawn on the Park Nova start page (`web/index.html`, `web/js/landing.js`,
`web/css/landing.css`, `web/assets/`). It sums up what the owner approved and what they rejected, so a new contributor gets it
right the first time.

---

## 1. The look

- **Painted, textured, storybook, semi-realistic.** Everything should look hand-painted in gouache or watercolour, like a
  botanical illustration or a good children's-book map: individual leaves you can see, grass blades, bark, grain in timber,
  soft brush texture. Detailed and warm, never flat vector cartoon and never a "3D prototype".
- **Reference assets (match these):** the bushes (`web/assets/park-plants/*.webp`), the flowering hedge, the lawn
  (`park-clover-meadow.webp`), the paths (`park-oat-hardpack-entrance.webp`), the log palisade (`web/assets/fence/`), the
  trail signs (`web/assets/signs/`), the river red gum with its bush cabin (`web/assets/playground/`). Put your piece next to
  them and compare before you show it.
- **Light** comes from the upper left everywhere (`L = (-.52, .74, -.50)` in world terms): lit left and top faces, shade to
  the lower right, cast shadows to the right.
- **View:** the park's oblique projection, in map units: `sx = x + .46 z`, `sy = -y - .30 z` (x right, y up, z away). A
  thing stands on its ground point (anchor). It is depth-sorted with everything else that stands by the y of that point.
- **Scale:** pieces must hold their own next to the buildings, the emu (about 90 map units) and the palisade (logs 24 to 33
  units). If something looks like a toy in the full park view, it is too small. The playground's tree fills the middle of
  the ring.
- **Colour:**
  - Natural and believable. A eucalyptus is grey-green, not neon.
  - The owner rejected leaves that were both too pale and too saturated: aim for healthy and natural.
  - Keep enough contrast against the lawn (a crown needs deep darks inside it).
  - **No cream** for UI or large fills, and no "chips" (small rounded pill badges): there are already plenty on the page.
- **Ground** must look real:
  - Reuse the park's own painted surfaces: the lawn, the path surface (hardpack), the Reconstruction's sand.
  - Worn areas fade into the lawn with soft, fluid edges, with grass tufts breaking up into the earth and things lying on
    the ground (dry gum leaves, bark).
  - Never flat coloured blobs (the owner called them "brown puddles").

## 2. Hard rules

1. **Do not 3D-render park art.** The software renderer in `scripts/park_render/r3d.py` makes smooth, plasticky blobs.
   - The owner rejected rendered trees outright ("virtual molten futuristic"). Only the pond birds are 3D (WebGL), because
     they turn through 360° while moving; nothing else is. The one other exception is the emu family (`web/assets/emu/`): it
     also turns through 360° while walking, so its 96 views come from a painted-texture model rendered by
     `scripts/park_render/emu/` (build and sources: its `README.md`), not from `r3d.py`.
   - Paint in 2D with scripts (Python + numpy + Pillow, or canvas / SVG in headless Chromium), as described in section 3.
2. If you are not sure what the owner means, ask before building. Ask whether a change is for one mode or all modes (the
   owner usually wants all).
3. Mocks are never code changes. A mock is a published, clickable artifact (section 4). Code changes come only after the
   owner picks an option, or tells you to implement.
4. Never push. The owner's Desktop folder is not a git checkout: work there through the device tools and test there.

## 3. How to paint (techniques that worked, and their pitfalls)

The reference implementation is `scripts/park_render/playground/paint_gum.py` (the river red gum, its cabin, tyre swing,
shadow and koala forks) and `paint_ground.py` (the ground inside the palisade). Copy their building blocks.

**Canvas.** Paint at 2× supersampling (`SS = 2`) on a float RGBA canvas, premultiplied. Downscale with LANCZOS to the output
(3 px per map unit for big pieces). Un-premultiply at the end (`rgb / alpha`); forgetting this darkens all the edges. Gather
every stroke as an item `(depth, draw)` with `depth = p · (-.46, -.30, 1)` and draw from far to near.

**Foliage = thousands of painted leaf stamps, never spheres.**
- Make a small atlas of leaf stamps: shape per species (eucalyptus: long, sickle-curved), a lit half and a shaded half, a
  midrib, a glossy lit edge, a stalk, 10 tones and 24 angles, a few sizes.
- Put the stamps in clusters along a branch skeleton (domed tops, flatter undersides), hanging from thin twigs.
- Tone per leaf = the cluster's own side toward the sun + the crown's side + outer versus inner + a little noise, so a
  crown has volume: dark inside, bright tips.
- Leave gaps: the playground behind should still show, and limbs show through.

**Trunk, limbs, roots = per-pixel round volumes along a centre line.**
- For each pixel, find the nearest point on the polyline: you get `s` (−1..1 across), the length along the limb, the radius
  and the height.
- From those, build the normal: the screen perpendicular mapped to the world, plus a component toward the viewer. Light it
  with Lambert and ambient light, add a dark rim, add the crown's dapples high up.
- Bark is a texture function of (around, along). Make relief with the difference of a height map in the light direction
  (an emboss).
- Pitfalls, all hit once:
  - **End caps:** a capsule per segment makes round discs where a limb leaves the trunk or the trunk meets the ground. Cut
    the open ends (`cap0` / `cap1`) along the curve's direction.
  - **Blocky texture:** sample noise tiles bilinearly, never by nearest texel.
  - **Rectangular patches:** domain-warp the coordinates and soften the thresholds, so shed-bark patches become organic.
  - **Stripes at the silhouette:** `arcsin(s)` stretches the texture. Blend it with linear `s`.
  - **Seams between parts:** where parts meet (the trunk's foot and the roots), use one shared, undistorted map-plane
    texture (`ROUGH(y, pu, pv)`) and a wide, uneven blend. Separate (around, along) coordinates give a hard colour break.
  - **Repetition:** regular patterns (`sin`) read as zebra stripes or planks. Use noise networks for cracks.

**Carpentry = flat faces mapped affinely.** In an oblique view a flat face maps affinely, so every board can be placed
exactly:
- Solve (u, v) per pixel from the 2×2 matrix of the face's two edge vectors.
- Texture in map units: planks with joints, per-board tint, grain, nails; corrugated iron with ribs, laps and rust.
- Shade each face by its normal and draw a fine dark edge.
- Add the details that give it artistry: painted trims, shutters, a window box with flowers, barge boards and a finial,
  a stove pipe, a lantern, bunting, a pulley and bucket, a door with a Z-brace.
- Check usability: a ladder meets the door, and the railing has an opening there.

**Shadows on the ground are their own picture, laid in the flat ground layer.** Never bake them into the standing sprite:
the depth sort would let them darken things that stand behind.

**Speed.** If one piece takes minutes, profile it (`python -m cProfile -s tottime`). Expensive procedural materials called
per sample can be baked once into tiles.

## 4. Working method: mock, then implement

**Mocks**
1. Start with **5 to 7 concept mocks that differ in idea and structure**: a different tree species, a different
   treehouse idea, a different ground idea. Colour reskins of one idea are rejected.
2. Concept mocks are **medium quality**, but they must already show how the result will really look in the park's style.
   Not basic, and not fully detailed. Refine only the chosen option, and at the owner's request take it to full texture in
   the mock before implementing.
3. A mock is **a clickable HTML artifact** (published), never the Claude Design canvas:
   - a sticky bar with one row of options per element, mix and match;
   - a short description line per option;
   - **Full park / Close-up** buttons.
4. Show options **on the real page**:
   - take a Playwright screenshot of the actual start page from a copy of the Desktop files, with the old art hidden
     (`style.display = 'none'` on its group);
   - layer the candidate pictures over it at their real map positions;
   - put a front layer on top for what stands in front (for example the south stretch of the palisade, made from the
     difference of two screenshots with and without it).
   - Leave out what the owner said to leave out (signs, other equipment).
5. Before publishing, check **one contact sheet** of the options (not many single screenshots): scale, framing (the
   close-up must not cut off tall pieces), edges and colour.

**Implementing (after the owner says go)**
1. Check md5s of the files you will change: other agents edit the same files. Make targeted edits and keep their changes.
2. Back up every changed file to `_backup_before_<topic>_<date>/` in the project.
3. Assets go to `web/assets/<area>/`, scripts to `scripts/park_render/<area>/`. Keep both reproducible: the script writes
   the asset.
4. In `landing.js`:
   - the attraction's `ART[id]` returns `{pad, body, foot}`; the picture gets `pointer-events="none"`;
   - the click area (`pad`) is **separate** shapes (several `<ellipse>` / `<rect>`). One path of overlapping subpaths with
     opposite winding cancels into holes, and clicks fall through.
   - Place it in `PARK.att`, with the sign's offset chosen so the sign covers nothing.
   - Lay ground and shadow pictures right after the paths picture.
5. Add a changelog entry on top of `changelog.md` (`## Title — D Month 2026`, LF endings) describing the final state.
6. Bump the `?v=` cache strings of everything changed (`index.html` → `landing.js` → assets).
7. Verify:
   - pack the exact Desktop files and serve them;
   - Playwright: no page errors, the pictures load, `elementFromPoint` hits the attraction on the trunk, the crown and the
     cabin (and the neighbour still gets its own), hover sets `.on`;
   - one screenshot crop.
8. Move temporary bundles to `_to_delete/` (deleting needs a permission prompt).
9. Tell the owner to reload with **Ctrl+F5**.

**Working economy (the owner is on the $20 plan):**
- few large steps;
- low-resolution tests before full renders;
- one contact sheet instead of many screenshots;
- no long narration;
- save scripts to the Desktop folder early, because the cloud container can restart and lose work.

## 5. Lessons from the playground (what was rejected, and why)

- **3D-rendered equipment and trees:** "3D blobs", "big bonsai", "virtual molten futuristic". Everything must be painted.
- **Leaves:** a few sparse clusters looked bare. Lime/neon leaves were "too much". Very pale leaves lacked life. The
  approved look is a dense, natural eucalyptus green with deep shade inside.
- **Ground:** flat orange or grey patches read as "brown puddles" or concrete, and long earth streaks read as straw. The
  approved look is the park's own path surface, soft fluid edges and tufts. Hard edges were sent back once more.
- **Bark:** smooth and "glatt" was rejected. Stripes, blocks and a colour break between trunk and roots were each sent back.
- **Treehouse:** bare platforms are not a house. It needs a real cabin with craft details, a door you can reach, and an
  opening in the railing.
- **Layout:** the heart piece (the tree) stands in the middle. Keep as much space as possible for the other equipment, and
  keep the park behind visible. Koala forks are recorded as data (`PLAYGROUND_GUM.koala`) for later.
- **No humans** on the playground; swings and roundabouts move on their own (baby animals may come later).
