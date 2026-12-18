# Brief: recreate the winter association player strip

For another agent. Read `CLAUDE.md` and `changelog.md` sections 160-174 first (the winter theme, step by step).

## Task

Make the **association strip** of the Winter theme (the tall strip beside each player's zoo map: 4 partner zoo slots, 3 university slots) look as good as BGA's winter one, or better. The owner does not like the current result:

- it is **not snowy / rough enough**;
- the snow on top of the university roofs and the partner zoo handshakes looks **like a thin white line**.

The owner said we may be creative and need not stay close to BGA, but staying close is preferred.

## The BGA original

- `bga_ui_screenshots/winter/img/winter-association-player-board.jpg` (351 x 1776 px, same size as our strip's view box). The regular one is `web/assets/association_player_board.webp`.
- Looks to copy: light ceramic tiles with dark seams, pink box on top (partner zoos 3 and 4), blue box below it (partner zoos 1 and 2), a second blue box for the universities; frost ferns in the box corners, sparkles, soft frost clouds; **thick, lumpy snow piled on the top edge of every handshake and every roof**, with a shaded underside.
- It has the slot numbers 1-4 / 1-3 painted in. We do not want them (see below).
- `assets_src/winter_candidates/association_player_board_fitted.png` is that picture with the numbers painted out and fitted to our proportions (`scripts/winter_strip_candidate.py`). It is kept but NOT used; the proportions still do not fit.

## Why BGA's picture cannot be used 1:1

1. **Our strip is a live vector drawing, not a picture** (`web/js/association.js`, `associationStrip(p, map, seat)`, `viewBox 0 0 351 1776`; 507 wide with 78 units added on each side for the maps with upgrade sets: 11, 12, T1 and custom maps). Everything on it is drawn on top of the background at fixed slot positions: the partner zoo / university tokens that arrived (green frame) or left (red ghost), the yellow bonus pentagons (conservation points, hire a worker, upgrade, Extra Shift, binder on map 12, map editor bonuses), the curved set lines with their upgrade icon, the "II" person badge on the pink/blue border. A flat BGA picture would have to line up with all of these.
2. **Slot geometry differs.** Checked against BGA's picture: our partner zoo box is 22 units taller; our university houses are about 10 % smaller and further apart. Our positions come from `STRIP_H = 1776`, `STRIP_PITCH = (1776 - 82) / 7`, `STRIP_BOX2 = 24 + 4 * STRIP_PITCH + 34`, `STRIP.partner[n]`, `STRIP.university[n]`, x always 175, boxes x 28, width 295, rx 26. The slot silhouettes are `HANDSHAKE.plaque` / `HANDSHAKE.dark` and `UNIVERSITY` from `web/js/handshake.js`, drawn with `SLOT_SIZE` (partner 253 x 198, university 248 x 175).
3. **No slot numbers.** The owner decided the slots carry no numbers (also not on other pieces); BGA paints them into the picture.
4. **Per map content.** Which slots hold which bonus differs per map (`map.association_bonuses`, `UPGRADE_SETS`, `map.custom_association`), so the background must not hold anything slot-specific.
5. **The regular theme must stay byte-identical.** Everything for winter sits behind `const W = S.winterTheme` (`html[data-theme="winter"]`). Owner's hard rule: *"make sure that nothing from the normal settings is affected even in the slightest, the winter theme is only an extra"* and *"what we implement from the winter theme shall interact like a regular-themed entity"* (same placement, animations, tokens).

## What exists now (changelog 165)

`web/js/winter.js`: `WINTER_STRIP` (colours measured on BGA's picture: paper `#d3d9de`, pink `#d7abcd`, blue `#96cbe7`, blue2 `#93d1eb`, plaque opacity 0.14), `winterStripPaper(id)` (tile pattern), `winterStripFrost(s, id)` (clouds, ferns, sparkles, clipped to both boxes), `winterStripSnow(s, id, hs, uni)` (called by `associationStrip` after the silhouettes: a blurred white stroke along the top of each handshake and a thin roof line - **this is the part that looks like a white line**). `main.js` redraws on the `wintertheme` event.

## What the owner has seen (mock "Winter association strip options")

Three experiments were drawn with the real strip code (options kept only in a scratch copy of `winter.js`, NOT in the repo):

- **A** thick lumpy caps on every upward-facing outline point (circles of radius 9-14 placed along the outline where the point above is outside the shape, `isPointInFill`; a blue-grey `#7f98b0` copy 6 units lower for the underside), light powder.
- **B** radius 14-22, snow drifts along the bottom of each box, heavier powder.
- **C** like A plus rough shape edges (`feTurbulence` + `feDisplacementMap`), big frost crystals along the sides, blue-white grain.

The owner's reaction: the earlier, more line-like version with grain and ferns was "not bad" only in C's direction; the caps in A / B were judged **worse**; he wants something that reads as real piled snow (BGA's look: irregular, thick, soft shaded, with clumps), not cartoon clouds and not a line. The lower corner bumps on the university caps looked odd.

## What to do

1. Look at BGA's picture at 100 % and 300 % and describe the snow precisely (thickness, edge irregularity, shading, sparkle) before drawing anything.
2. Redraw the snow (and the frost / grain) so it matches: either as vectors in `winter.js`, or as **static pre-rendered textures** (webp under `web/assets/winter/`, loaded behind `S.winterTheme`) clipped to the slot silhouettes. A baked texture is fine and probably better.
3. Keep the real strip's structure: do not touch `STRIP` positions, tokens, bonuses, set lines, badge, or the regular branch.
4. **Performance:** do not run live `feTurbulence` / large filters on a 351 x 1776 svg per player (the owner's page hung on a mock that did). Prefer small repeating patterns or baked images.
5. Both strip widths (351 and 507), both seats, replay / fork / sandbox / live play (they share the drawing).
6. Follow project conventions: no tooltips, JSON 4-space indent, a `changelog.md` entry (next number 175), say whether a change needs an F5 only or a server restart (static files: F5; Python changes: restart).

## Mock rules (owner's standing instructions, the previous mocks broke them)

- A mock is **always a full artifact**: a close-up **and** the real full viewport (1920 x 1080 layout) side by side, options chosen by **buttons**, no scrolling, the viewport as realistic as possible (the strip drawn by the real code, placed on the owner's real screenshot).
- Build mocks from the real code (`web/h.html` style harness, headless Chrome), not from re-implementations. Pre-render images; do not make the artifact page draw heavy SVG itself.
- Be fast: the owner is impatient; the last mock rounds took too long and got worse each time. Show one good option rather than three mediocre ones if unsure.
- Tell the owner at the end whether he sees a change with F5 or needs a restart.
