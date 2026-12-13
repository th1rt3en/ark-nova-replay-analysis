# Park emu family (web/assets/emu)

The walking emu and her two chicks on the start page. The runtime is `web/js/park-emu-walk.js` (loaded by `web/js/landing.js` after the attractions appear); it needs four images in `web/assets/emu/`:

| file | what it is |
|---|---|
| `adult09.webp` | 96 views of the adult, a 10 x 10 sheet of 224 px cells |
| `chicks09.webp` | the chicks, 49 views (mirrored for the other half), a 7 x 7 sheet of 112 x 104 px cells |
| `depth09.png` | 96 depth planes of 112 x 112 px (8 x 12 grid, lossless grey) for the feather tips and the turn blending |
| `tips09.webp` | the painted feather tips: 26 strips of 32 x 112 px |

The adult is a software-rendered 3D model (no 3D engine in the site): `model.cjs` builds it from the five painted turntable views in `PNG/` plus `heads.png` and `rear.png`; `quills.cjs`, `crown.cjs`, `plumes.cjs` and `coat.cjs` add the crown, the split feather locks and the coat; `render.cjs` draws the 96 views (`final/0.png` ... `final/95.png`). `chickfull.webp` is the chicks' painted source sheet (7 x 7 views, 280 x 260 px each).

## Rebuild

Needs Node.js 22.2 or newer (`zlib.crc32`) and Playwright with a Chromium (the sheets are packed and WebP-encoded in a headless browser). From this folder:

```
npm install
npx playwright install chromium        # or set CHROME_PATH to a local Chrome
node cache.cjs                         # the model's geometry, once (geometry.bin, ~45 MB)
CACHED=1 node render.cjs atlas         # the 96 views (final/)         PowerShell: $env:CACHED=1; node render.cjs atlas
CACHED=1 node depth.cjs depth          # depth planes (depth.gz)
node cards.cjs                         # the feather strips (cards.json, locks.png)
node compress.cjs                      # locks.png -> locks.webp
node ship-art.cjs                      # writes the four images to web/assets/emu (OUT=<folder> writes them elsewhere)
```

A few minutes in all (the rendering is the long step). Everything the steps write (`final/`, `geometry.bin`, `depth.gz`, `cards.json`, `locks.*`) is git-ignored; only the sources and the four shipped images are versioned. Bump the `?v=` of the `park-emu-walk.js` import in `web/js/landing.js` after changing the images (`/assets/*` is cached for 30 days).

Checked 2026-12-13: the rebuild reproduces `depth09.png` byte for byte and the other three within the lossy WebP encoder's noise (largest colour step 22 of 255, alpha within 1).

The runtime's own constants (cell sizes, 96 headings, 26 strips) are checked when the images load (`image()` in `park-emu-walk.js` throws on a wrong size), so a changed sheet size needs the matching change there.

## Where it came from

Study 09 of the emu (README and production notes of the study archive, `assets_src/emu-09.zip` on the owner's machine, not versioned): the older Python build of the adult (`build.py` with `emu-adult-edges.webp` and `chick-approved.webp`, which wrote `adult.webp` / `chick.webp`) is gone; those two images are not used any more. The study's comparison players, benchmarks and scenery references stay in the archive.
