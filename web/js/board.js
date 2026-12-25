// [module] Zoo board geometry (axial hex maths, map cells, building sprites, legal-placement test) and the SVG zoo board.
import { FORK, S, params } from './state.js';
import { endPreview, turnPreview } from './bpreview.js';
import { cardName, zoneNew } from './cards.js';
import { adaptIcon, binderSvg, fitImageAttrs, marketingAttrs } from './bonusart.js';
import { hdPentagonSvg } from './ctrack.js';
import { pentagon } from './handshake.js';
import { FIT_DY, FIT_H, HD_VERSION, ICON_IDS, SHOW_VALUE, hdUrl, iconUrl, moneyOne, moneyTile, moneyTwo, pieceUrl } from './icons.js';
import { seatRawColor, svg } from './util.js';
import { encUrl, mapImageUrl } from './winter.js';
import { render, renderZoos } from './main.js';
import { playFork } from './fork.js';
import { animalSelection, bpickInfo } from './action-bar.js';

const toAxial = (x, y) => [x, (y - x - 1) / 2];
const fromAxial = (q, r) => [q, 2 * r + q + 1];
const rotateAxial = (a, k) => { let [q, r] = a; for (let i = 0; i < ((k % 6) + 6) % 6; i++) [q, r] = [-r, q + r]; return [q, r]; };
export const onMapCells = (shape, x, y, k) => { const [q0, r0] = toAxial(x, y); return shape.map((o) => { const [dq, dr] = rotateAxial(o, k); return fromAxial(q0 + dq, r0 + dr); }); };          // (the hexes a shape covers there)
export const placementCells = (type, x, y, k) => {
  const [q0, r0] = toAxial(x, y);
  return (S.replay.shapes[type] || []).map((o) => { const [dq, dr] = rotateAxial(o, k); return fromAxial(q0 + dq, r0 + dr); });
};
const cellsKey = (cells) => cells.map((c) => c[0] + ',' + c[1]).sort().join(';');
// the legal action that puts the piece on exactly these cells (a symmetric piece has several rotations that cover the same cells), or null
export function legalPlacement(p) {
  if (p.x === null) return null;
  const want = cellsKey(placementCells(p.type, p.x, p.y, p.rot));
  for (const a of p.sb ? p.sb.acts : S.replay.steps[S.step].actions || []) {          // (`sb`: a building the sandbox puts on the map with its "+", sandbox-edit.js `newBuilding`)
    if (a.kind !== 'place_building' || a.player !== p.seat || a.args.type !== p.type || !!a.args.extra !== !!p.extra || !!a.args.move !== !!p.move) continue;
    if (cellsKey(placementCells(p.type, a.args.x, a.args.y, a.args.rotation)) === want) return a;
  }
  return null;
}

// BGA's zoo map pictures (web/maps, 1122x976): hex (x, y) is centred at (MAP.x0 + x*MAP.dx, MAP.y0 + y*MAP.dy), see scripts/download_bga_maps.py
const MAP = { x0: 96, y0: 88, dx: 115, dy: 66.5 };
// the buildings are drawn with a thin gap between neighbours (ENC_GAP px cut off the outside of each outline); with the setting "Show enclosure borders" (S.encBorders) they also get a BGA-like border (ENC_BORDER px inside the outline)
let maskCount = 0;                                  // (mask / clip ids must be unique in the whole page, not per map)
let wheelAt = 0;                                    // (the last turn of a building by the mouse wheel: the placement on the zoo map)
const GLYPH = { '\u2713': 'M-14.5 0L-4.5 10L14.5-10', '\u2715': 'M-11-11L11 11M11-11L-11 11' };          // (the ✓ / ✕ of the placement ring, their box centred on 0,0)
const ENC_GAP = 3, ENC_BORDER = 8, ENC_BORDER_COLOUR = '#A68731';
const SPRITE_SCALE = (MAP.dx / 1.5) / 136;      // the building sprites are drawn with hexes of circumradius 136 px
const cellCentre = (x, y) => [MAP.x0 + x * MAP.dx, MAP.y0 + y * MAP.dy];
// the sandbox: a building that was picked up is not on the map until it is placed again (sandbox-edit.js `pickUp`), and while it is dragged the hex it was picked up at stays under the pointer, also when it is turned
const isHeld = (b) => !!(S.placement && S.placement.sb && S.placement.sb.id !== undefined && S.placement.sb.id === b.id);
export function grabAnchor(g, x, y, rot) {
  if (!g) return [x, y];
  const [q, r] = toAxial(x, y), [hq, hr] = toAxial(...g.hex), [aq, ar] = toAxial(g.x, g.y), [dq, dr] = rotateAxial([aq - hq, ar - hr], rot - g.rot);
  return fromAxial(q + dq, r + dr);
}
export function hexAt(board, clientX, clientY) {          // the hex of a zoo map under a point of the window
  const r = board.getBoundingClientRect(), px = (clientX - r.left) / r.width * 1122, py = (clientY - r.top) / r.height * 976;
  let best = null, d = 1e9;
  for (let x = 0; x < 9; x++) for (let y = (x + 1) % 2; y < 14; y += 2) { const [cx, cy] = cellCentre(x, y), m = Math.hypot(px - cx, py - cy); if (m < d) { d = m; best = [x, y]; } }
  return best;
}

// No animal is tied to an enclosure (owner, 2026-11-25): a standard enclosure is occupied or empty, a special one holds a number of cubes.
// (`animal` / `animals` / per-card `cubes`: a view saved before 2026-11-25)
export const cubeCount = (b) => (typeof b.cubes === 'number' ? b.cubes : Array.isArray(b.cubes) && b.cubes.length ? b.cubes.reduce((n, c) => n + (Array.isArray(c) ? c[1] : 1), 0) : (b.animals || []).length);
export const isOccupied = (b) => (/^size-\d$/.test(b.type) ? !!(b.occupied || b.animal) : cubeCount(b) > 0);
// sprite of a building: standard enclosures have an empty (yellow) and an occupied (green) side
export function spriteOf(b) {
  const occupied = isOccupied(b);
  const id = /^size-\d$/.test(b.type) ? b.type + (occupied ? '_occupied' : '_empty') : (b.type === 'victory' && S.replay.marine_worlds ? 'victory_mw' : b.type);
  return S.sprites[id];
}

const SPECIAL_ENCLOSURE = /aquarium|aviary|reptile-house|petting-zoo|tunnel/;       // (the building types that hold their animals as cubes)

const FULLMAP_Y = 881, FULLMAP_TICKET = 45, FULLMAP_FONT = 31;          // (the full-map plate: top of the plate, height of the ticket picture, size of the number)
export function zooBoard(map, player, seat) {
  const s = svg('svg', { class: 'board', viewBox: '0 0 1122 976', role: 'img', 'aria-label': 'Zoo map ' + map.name });
  if (map.image) s.append(svg('image', { href: mapImageUrl(map.image), 'data-map': map.image, x: 0, y: 0, width: 1122, height: 976 }));          // (winter.js: the winter picture with the Winter theme on, where there is one)
  for (const h of map.custom_terrain || []) {        // a map made in the map editor: the blank board with its rock / water hexes drawn on it, as the editor does (156 x 135 pieces on the cell)
    const [hx, hy] = cellCentre(h.x, h.y);
    s.append(svg('image', { href: '/map_editor/hex_' + h.terrain + '.png', x: hx - 78, y: hy - 67.5, width: 156, height: 135 }));
  }
  const covered = new Set();
  for (const b of player.buildings) if (!isHeld(b)) for (const c of b.cells) covered.add(c[0] + ',' + c[1]);

  // printed bonuses and upgrade flags that no building covers
  // The bonuses, upgrade flags and H hexes that a building covers are drawn too, in a hidden group of their own (`cov-bonus`, one per cell, under the buildings): card-motion.js shows them
  // while a building flies in or grows over them, so they stay until the building lands on them instead of vanishing when the flight starts. A covered hex shows nothing otherwise.
  const board = s;
  let into = board;
  const hold = (cell) => { const g = svg('g', { class: 'cov-bonus', 'data-cell': cell, style: 'display: none' }); board.append(g); return g; };
  const put = (tag, attrs, text) => {
    const e = svg(tag, attrs);
    if (text !== undefined) e.textContent = text;
    into.append(e);
  };
  const iconBox = (id, cx, cy, h, style) => {
    const [w0, h0] = S.iconSizes[id] || [h, h];
    put('image', { href: iconUrl(id), x: cx - (w0 * h / h0) / 2, y: cy - h / 2, width: w0 * h / h0, height: h, ...(style ? { style } : {}) });
  };
  // hexes that need the upgraded Build action (`upgrade_flag`), as on BGA: a red parallelogram over the upper left of the hex and BGA's own Build II badge (web/badges/BuildII.webp) in a white ring.
  // On a hex without a bonus the badge lies over the right end of the wedge (big); on a hex that also has a placement bonus the wedge is drawn BEHIND the pentagon and a small badge is pinned to
  // the pentagon's upper-left shoulder, so the bonus (a 2 money on map 3 / 3a) stays readable. The wedge is drawn first so every bonus lies on top of it.
  const flags = map.special_hexes.filter((q) => q.kind === 'upgrade_flag');
  const hasBonus = new Set(map.placement_bonuses.map((q) => q.x + ',' + q.y));
  const flagBadge = (bx, by, br) => {
    put('image', { href: '/badges/BuildII.webp', x: bx - br, y: by - br, width: 2 * br, height: 2 * br, class: 'flag-badge-img' });
    put('circle', { cx: bx, cy: by, r: br - 1, class: 'flag-ring' });
  };
  const homeOf = (x, y) => (covered.has(x + ',' + y) ? hold(x + ',' + y) : board);                  // where the things of a hex go: the board, or the hidden group when a building covers it
  for (const sh of flags) {
    into = homeOf(sh.x, sh.y);
    const [cx, cy] = cellCentre(sh.x, sh.y), R = MAP.dx / 1.5, h = R * 0.866;
    put('polygon', { points: [[cx - R * 0.95, cy], [cx - R * 0.475, cy - h * 0.95], [cx + R * 0.36, cy - h * 0.95], [cx - R * 0.115, cy]].map((q) => q.map((v) => v.toFixed(1)).join(',')).join(' '), class: 'flag-wedge' });
  }
  into = board;
  for (const pb of map.placement_bonuses) {
    const s = homeOf(pb.x, pb.y);                         // (the group of the hex shadows the board: everything below is drawn into it)
    into = s;
    const [cx, cy] = cellCentre(pb.x, pb.y);
    const bn = pb.bonus || {};
    const icon = ICON_IDS['bonus:' + bn.type];
    if (bn.type === 'Digging') { iconBox(icon, cx, cy, 80); continue; }       // r9c13 already has its own background
    if (/^play-animal-/.test(bn.type)) {                                                                    // map T2: the whole tile (pentagon, animal card and what the bonus gives)
      put('image', { href: hdUrl('tile-' + bn.type + '.svg'), x: cx - 40.7, y: cy - 40, width: 81.4, height: 80 }); continue;
    }
    if (bn.type === 'extra-shift' || (bn.type === 'Worker' && map.id === '11')) {                       // Extra Shift (map 11's hex, custom maps; "Worker" on map 11 is the old name of it): a worker comes back (13 of 13 in the logs), the whole tile of the icon sheet
      s.append(hdPentagonSvg('bonus-extra-shift', 80, cx, cy)); continue;          // (the pentagon of the track's Extra Shift bonus, HD, ctrack.js)
    }
    if (bn.type === 'conceal') {                                                                          // BGA draws the binder (conceal) without the pentagon: a black rounded square, a gold ring, four white tabs on the left
      s.append(binderSvg(cx, cy)); continue;
    }
    iconBox(ICON_IDS.pentagon, cx, cy, 80);
    if (bn.type === 'adapt') adaptIcon(s, cx, cy + 1, bn.value || 1);                    // (vector, bonusart.js)
    else if (bn.type === 'money') moneyTile(s, cx, cy + 3, 48);
    else if (bn.type === 'digging-plain' && icon && bn.value > 1) {                 // Digging 2: the number to the left of the icon, overlapping it a little
      iconBox(icon, cx + 9, cy + 3, 44);
      put('text', { x: cx - 15, y: cy + 14, class: 'bonus-number', style: 'font-size:34px;stroke-width:7px' }, bn.value);
    }
    else if (bn.type === 'Scavenging' && icon && bn.value > 1) {                 // Scavenging 3, as on BGA: the card big and centred in the pentagon, the amount small and white (no outline) on the card's black part
      iconBox(icon, cx - 1, cy + 4, 48);
      put('text', { x: cx - 15.5, y: cy + 14.5, class: 'bonus-number', style: 'font-size:24px;stroke-width:0' }, bn.value);
    }
    else if (bn.type === 'pavilion') put('image', { href: '/icons_256/bonus/pavilion.webp?v=' + HD_VERSION, x: cx - 24 * 120 / 103.923, y: cy - 22, width: 48 * 120 / 103.923, height: 48 });          // Approved pavilion artwork; same regular-hexagon size as the kiosk bonus.
    else if (bn.type === 'bonus-sponsor') put('image', marketingAttrs(cx, cy + 5, 56));          // (Marketing: the HD picture on its optical centre, see marketingAttrs)
    else if (icon && FIT_H[bn.type]) put('image', fitImageAttrs(bn.type, cx, cy + 80 * FIT_DY, 80 * FIT_H[bn.type]));          // (university, partner zoo: the same share of the pentagon as in the association panel)
    else if (icon) iconBox(icon, cx, cy + 3, bn.type === 'wave' ? 21 : 48);       // (the wave is a wide banner)
    if (bn.type === 'appeal' && !icon) put('text', { x: cx, y: cy + 6, class: 'bonus-label' }, '★');      // a bonus nobody has identified yet is just the empty pentagon
    if (bn.type === 'money' && String(bn.value).length > 1) put('text', { ...moneyTwo(bn.value, cx, cy + 3, 36, 7), class: 'bonus-number two' }, bn.value);       // (two digits: smaller, tighter and centred on the tile, `moneyTwo`)
    else if (bn.type === 'money') put('text', { ...moneyOne(bn.value, cx, cy + 3, 36, 7), class: 'bonus-number' }, bn.value);          // (one digit: centred on the tile by its ink, `moneyOne`)
    else if (SHOW_VALUE.has(bn.type)) put('text', { x: cx, y: cy + 16, class: 'bonus-number' + (bn.type === 'appeal' ? ' dk appeal' : '') }, bn.value);       // (the money number is a little smaller on the map)       // the number sits over the middle of the icon
  }
  into = board;
  for (const sh of map.special_hexes) {            // maps 8 / 8a: the H hexes (a special placement bonus without the pentagon; the picture has empty hexes there, Ark960 moves them)
    if (sh.kind !== 'hollywood_h') continue;
    into = homeOf(sh.x, sh.y);
    const [cx, cy] = cellCentre(sh.x, sh.y);
    if (S.winterTheme) put('image', { href: '/icons_256/winter/hollywood_h.webp?v=' + HD_VERSION + 'w', x: cx - 56.5, y: cy - 56.5, width: 113, height: 113, class: 'hollywood-h' });          // (the Winter theme: BGA's lit sign with its glow, scripts/build_winter_hollywood_h.py)
    else put('image', { href: '/icons_256/bonus/hollywood_h.webp?v=' + HD_VERSION, x: cx - 34, y: cy - 46, width: 69, height: 82, class: 'hollywood-h' });
  }
  into = board;
  for (const sh of flags) {            // the Build II badges, over the bonuses
    into = homeOf(sh.x, sh.y);
    const [cx, cy] = cellCentre(sh.x, sh.y), R = MAP.dx / 1.5;
    if (hasBonus.has(sh.x + ',' + sh.y)) flagBadge(cx - 27, cy - 29, 17);
    else flagBadge(cx + R * 0.02, cy - R * 0.42, R * 0.42);
  }
  into = board;

  // map 9: a slot with the continent icon on the edge of the map holds the player's cube until the marker is removed (the log line "removes <ASIA> marker");
  // a removed marker keeps its square and hexagon, only the cube goes (as on BGA). Americas and Asia sit where BGA has them: Americas up in the gap between the
  // two left hexes of the orange area, Asia a bit further out; both stick out over the board edge a little (the svg then draws outside its box: overflow visible,
  // above the panels next to it)
  if (map.id === '9') {
    s.style.overflow = 'visible'; s.style.position = 'relative';                // (positioned: painted above the strip next to it, which is not)
    const MOVED = { Americas: [24, 372], Asia: [1096, 632] };                  // centre of the whole marker (square + hexagon), board units
    const CONT = { Europe: ['#92dafd', [214, 151]], Americas: ['#fba155', [169, 231]], Africa: ['#fcf401', [193, 201]], Australia: ['#ee3a62', [176, 163]], Asia: ['#b1e2b2', [256, 235]] };      // colour, size of web/continents/<name>.png (black silhouettes cut from web/badges)
    const ORDER = ['Europe', 'Americas', 'Africa', 'Australia', 'Asia'], gone = (player.flags && player.flags.m9_removed) || 0;
    const at = Object.fromEntries((map.special_hexes || []).filter((h) => h.kind === 'continent_marker').map((h) => [h.note.split(' ')[0], cellCentre(h.x, h.y)]));
    ORDER.forEach((c, i) => {
      if (!at[c]) return;
      const removed = !!(gone >> i & 1);
      // BGA's marker: a rounded square in the colour of the continent (the player's cube sits on it) and a flat-sided hexagon with the black continent, overlapping it; side by side on the
      // top / bottom edge, one above the other on the left / right edge. BGA's proportions (measured on its board, pitch 115: square 46, hexagon 57 x 50, outline 4.5 dark grey) at 1.35 times the size (K).
      const [rx, ry] = at[c], vertical = rx < 52 || rx > 1070, [fill, sil] = CONT[c], INK = '#4b4647', SW = 4.5, K = 1.35, PW = 46 * K, HW = 57 * K, HH = 50 * K, OV = 6 * K;
      const tw = vertical ? HW : PW + HW - OV, th = vertical ? PW + HH - OV : HH;
      const [cx, cy] = MOVED[c] || [Math.max(tw / 2 + 2, Math.min(1122 - tw / 2 - 2, rx)), Math.max(th / 2 + 2, Math.min(976 - th / 2 - 2, ry))];
      const px = vertical ? cx - PW / 2 : cx - tw / 2, py = vertical ? cy - th / 2 : cy - PW / 2;                   // the square
      const hx = vertical ? cx - HW / 2 : cx + tw / 2 - HW, hy = vertical ? cy + th / 2 - HH : cy - HH / 2;        // the hexagon
      const g = svg('g', { 'data-m9seat': seat, 'data-m9cont': c, 'data-m9cube': pieceUrl('cubes', seatRawColor(seat)) });          // (card-motion.js `runMarkers`: the cube of a marker that is removed glides from here to the invisible deck)
      g.append(svg('rect', { class: 'm9slot', x: px + SW / 2, y: py + SW / 2, width: PW - SW, height: PW - SW, rx: 12 * K, fill, stroke: INK, 'stroke-width': SW }));
      const hp = [[0, .5], [.245, 0], [.755, 0], [1, .5], [.755, 1], [.245, 1]].map(([u, v]) => [hx + SW / 2 + u * (HW - SW), hy + SW / 2 + v * (HH - SW)]);
      g.append(svg('polygon', { points: hp.map((q) => q.join(',')).join(' '), fill, stroke: INK, 'stroke-width': SW, 'stroke-linejoin': 'round' }));
      const ICON = { Africa: .9, Australia: .9 }, bw = 38 * K * (ICON[c] || 1), bh = 38 * K * (ICON[c] || 1), k = Math.min(bw / sil[0], bh / sil[1]), w = sil[0] * k, h = sil[1] * k;                  // the continent, centred in the hexagon
      g.append(svg('image', { href: '/continents/' + c + '.png', x: hx + HW / 2 - w / 2, y: hy + HH / 2 - h / 2, width: w, height: h }));
      if (!removed) g.append(svg('image', { class: 'm9cube', href: pieceUrl('cubes', seatRawColor(seat)), x: px + PW / 2 - 17 * K, y: py + PW / 2 - 17 * K, width: 34 * K, height: 34 * K }));       // (class: the library's wall maps draw it black, scripts/build_library_maps.py)
      s.append(g);
    });
  }

  // map 13: the bonus of each quadrant (gained when the area is completely covered and at every break) sits on the edge of the map, on the
  // yellow / purple tag r8c11; the left one (hunter 4) is not in the geometry data
  const AREA_TAG = 'r8c11', AREA_AT = { top: [561, 46], bottom: [561, 932], left: [42, 488], right: [1080, 488] };
  for (const sh of map.special_hexes) {
    if (sh.kind !== 'area_bonus') continue;
    const side = sh.y < 0 ? 'top' : sh.y > 12 ? 'bottom' : sh.x < 0 ? 'left' : 'right';
    const bn = sh.bonus || (side === 'left' ? { type: 'Hunter', value: 4 } : null);
    if (!bn) continue;
    const [cx, cy] = AREA_AT[side];
    iconBox(AREA_TAG, cx, cy, 82);
    if (bn.type === 'Hunter') {
      iconBox('r7c7', cx + 7, cy + 2, 54);
      put('text', { x: cx - 21, y: cy + 16, class: 'bonus-number' }, bn.value);            // white with a black border, near the left edge
    } else if (bn.type === 'money') {
      moneyTile(s, cx, cy + 3, 48);
      if (String(bn.value).length > 1) put('text', { ...moneyTwo(bn.value, cx, cy + 3, 36, 8), class: 'bonus-number two' }, bn.value);
      else put('text', { x: cx, y: cy + 16, class: 'bonus-number' }, bn.value);
    } else {
      const icon = ICON_IDS['bonus:' + bn.type];
      if (icon) iconBox(icon, cx, cy + 3, 48);
      put('text', { x: cx, y: cy + 16, class: 'bonus-number' + (bn.type === 'appeal' ? ' dk appeal' : '') }, bn.value);          // (appeal: the usual black number)
    }
  }

  // the bonus for covering the whole map, in the lower right corner as on BGA: a light grey plate with a black outline (both left corners rounded, its right end under the strip) that holds the appeal
  // pentagon: the yellow bonus pentagon with the appeal ticket and 7 on every map; map 13 (no appeal for it there) a red pentagon with 0
  const FM = { x: 1032, y: FULLMAP_Y, w: 90, h: 84 }, fmx = FM.x + 47, fmy = FM.y + FM.h / 2, none = map.id === '13';
  // (map 9's svg is `overflow: visible` for the continent markers: the part of the plate that lies under the strip has to be cut off at the edge of the map, or it shows over the strip)
  const fmClip = 'fm' + (++maskCount), cp = svg('clipPath', { id: fmClip }); cp.append(svg('rect', { x: 0, y: 0, width: 1122, height: 976 })); s.append(cp);
  put('rect', { x: FM.x, y: FM.y, width: FM.w + 30, height: FM.h, rx: 20, fill: '#d0d2cd', stroke: '#000', 'stroke-width': 3.5, class: 'fullmap-plate', 'clip-path': 'url(#' + fmClip + ')' });
  if (none) put('path', { d: pentagon(fmx, fmy, 64, 6), fill: '#c9323a', stroke: '#58545a', 'stroke-width': 4, 'stroke-linejoin': 'round', class: 'fullmap-pentagon' });
  else iconBox(ICON_IDS.pentagon, fmx, fmy, 74);                       // (the sprite has a transparent edge: 74 high draws a 64 high pentagon, like the red one)
  if (ICON_IDS['bonus:appeal']) iconBox(ICON_IDS['bonus:appeal'], fmx, fmy + 1, FULLMAP_TICKET);
  put('text', { x: fmx, y: fmy + 12, class: 'bonus-number dk appeal', style: 'font-size:' + FULLMAP_FONT + 'px' }, none ? 0 : (map.full_map_appeal || 7));

  // the buildings; one that arrived (or changed: another rotation, turned over when an animal is placed / turned back when it is released) gets a green frame round its hexes, one that left (cut down, replaced) stays
  // as a ghost with a red frame; both fade like the cards
  const hexPoints = (x, y) => {
    const [hx, hy] = cellCentre(x, y);
    return [0, 1, 2, 3, 4, 5].map((i) => (hx + 76 * Math.cos(i * Math.PI / 3)).toFixed(1) + ',' + (hy + 76 * Math.sin(i * Math.PI / 3)).toFixed(1)).join(' ');
  };
  // the outline of a building: only the edges of its hexes that have no neighbour hex of the same building (flat topped hexes; the neighbour across edge i
  // lies at (+1,+1), (0,+2), (-1,+1), (-1,-1), (0,-2), (+1,-1))
  const NEIGHBOUR = [[1, 1], [0, 2], [-1, 1], [-1, -1], [0, -2], [1, -1]];
  const fillPath = (cells) => cells.map(([x, y]) => 'M' + hexPoints(x, y).split(' ').join('L') + 'Z').join('');       // (the hexes as closed shapes: an outline made of loose edges has no area, so it cannot be clicked inside)
  const outlinePath = (cells) => {
    const mine = new Set(cells.map(([x, y]) => x + ',' + y));
    const parts = [];
    for (const [x, y] of cells) {
      const [hx, hy] = cellCentre(x, y);
      NEIGHBOUR.forEach(([dx, dy], i) => {
        if (mine.has((x + dx) + ',' + (y + dy))) return;
        const pt = (k) => (hx + 76 * Math.cos(k * Math.PI / 3)).toFixed(1) + ' ' + (hy + 76 * Math.sin(k * Math.PI / 3)).toFixed(1);
        parts.push('M' + pt(i) + 'L' + pt(i + 1));
      });
    }
    return parts.join('');
  };
  const drawBuilding = (b, cls) => {
    const g = svg('g', cls ? { class: cls } : {});
    g.setAttribute('data-bseat', seat); g.setAttribute('data-bid', b.type + '|' + b.x + '|' + b.y); g.setAttribute('data-cells', b.cells.map((c) => c[0] + ',' + c[1]).join(';'));          // (card-motion.js flies the building to / from the invisible deck)
    const sp = spriteOf(b);
    if (!sp) {                                  // a building whose sprite is missing: outline its hexes
      for (const [x, y] of b.cells) g.append(svg('polygon', { points: hexPoints(x, y), class: 'nosprite' }));
    } else {
      const [cx, cy] = cellCentre(b.x, b.y);
      const img = svg('image', {
        href: encUrl(sp), x: cx - sp.anchor[0] * SPRITE_SCALE, y: cy - sp.anchor[1] * SPRITE_SCALE,
        width: sp.size[0] * SPRITE_SCALE, height: sp.size[1] * SPRITE_SCALE,
        transform: 'rotate(' + (b.rotation * 60) + ' ' + cx.toFixed(1) + ' ' + cy.toFixed(1) + ')',
      });
      const gap = ENC_GAP, bw = S.encBorders ? ENC_BORDER : 0;
      if (gap > 0 || bw > 0) {                  // a thin gap between neighbouring buildings (the outer band of the building's outline is cut off) and / or a border inside it
        const id = 'bm' + (++maskCount), od = outlinePath(b.cells);
        const mask = svg('mask', { id, maskUnits: 'userSpaceOnUse', x: -400, y: -400, width: 3000, height: 3000 });
        const cp = svg('clipPath', { id: id + 'c' });
        for (const [x, y] of b.cells) {
          mask.append(svg('polygon', { points: hexPoints(x, y), fill: '#fff', stroke: '#fff', 'stroke-width': 1.5 }));
          cp.append(svg('polygon', { points: hexPoints(x, y) }));
        }
        if (gap > 0) mask.append(svg('path', { d: od, fill: 'none', stroke: '#000', 'stroke-width': 2 * gap, 'stroke-linecap': 'round' }));
        const inner = svg('g', { mask: 'url(#' + id + ')' });
        inner.append(img);
        if (bw > 0) {
          const bg = svg('g', { 'clip-path': 'url(#' + id + 'c)' });
          bg.append(svg('path', { d: od, fill: 'none', stroke: ENC_BORDER_COLOUR, 'stroke-width': 2 * (gap + bw), 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
          inner.append(bg);
        }
        g.append(mask, cp, inner);
      } else g.append(img);
    }
    const nCubes = SPECIAL_ENCLOSURE.test(b.type) ? cubeCount(b) : 0;
    if (nCubes > 0) {                           // a special enclosure holds the player's cubes on its spaces (a count from the view, engine/cubes.py): one per space, on its hexes in turn
      const cells = b.cells.slice().sort((p, q) => p[0] - q[0] || p[1] - q[1]), size = 66;
      for (let at = 0; at < nCubes; at++) {
        const [hx, hy] = cellCentre(...cells[at % cells.length]), lap = Math.floor(at / cells.length) * 14;
        g.append(svg('image', { href: pieceUrl('cubes', seatRawColor(seat)), x: hx - size / 2 + lap, y: hy - size / 2 - lap, width: size, height: size }));
      }
    }
    if (cls) g.append(svg('path', { d: outlinePath(b.cells), class: 'frame' }));
    return g;
  };
  const keyOf = (b) => [b.type, b.x, b.y, b.rotation, isOccupied(b) ? 'full' : 'empty', SPECIAL_ENCLOSURE.test(b.type) ? cubeCount(b) : ''].join('|');
  const zone = seat + ':buildings';
  const z = zoneNew(zone, player.buildings.map(keyOf));
  S.curZoneData[zone] = Object.fromEntries(player.buildings.map((b) => [keyOf(b), b]));
  const aSel = animalSelection(), encPicks = [];                              // (the click targets of the enclosures go on top of every building, else the sprite of a later building covers them)
  for (const b of player.buildings) {
    if (isHeld(b)) continue;
    s.append(drawBuilding(b, z.isNew(keyOf(b)) ? 'tok-new' : ''));
    if (aSel && aSel.seat === seat && aSel.acts.some((a) => a.args.x === b.x && a.args.y === b.y)) {          // an enclosure the selected animal can go to: black border, click it (blue), then confirm
      const on = S.animalEnc && S.animalEnc.card === aSel.card && S.animalEnc.x === b.x && S.animalEnc.y === b.y;
      const pick = svg('path', { d: fillPath(b.cells), class: 'encpick animalpick' + (on ? ' on' : ''), style: 'stroke: none' });
      encPicks.push(svg('path', { d: outlinePath(b.cells), class: 'encpick animalpick' + (on ? ' on' : ''), style: 'fill: none; pointer-events: none' }));       // (the border, drawn apart from the clickable area)
      pick.addEventListener('click', () => { S.animalEnc = { card: aSel.card, x: b.x, y: b.y }; renderZoos(); });
      encPicks.push(pick);
    }
    if (params.has('debug')) {                  // ?debug: outline the cells the engine says the building covers
      for (const [x, y] of b.cells) s.append(svg('polygon', { points: hexPoints(x, y), fill: 'none', stroke: '#f0f', 'stroke-width': 3 }));
    }
  }
  const rp = FORK && S.releasePick && S.releasePick.step === S.step ? S.releasePick : null;
  if (rp) {                                                                     // a Release project's animal leaves one of several enclosures (fork.js `releasePick`): those enclosures like an animal's (black border, the clicked one blue), then Confirm
    const rel = (S.replay.steps[S.step].actions || []).filter((a) => a.kind === 'choose_release' && a.args.release === rp.key && Array.isArray(a.args.building) && a.player === seat);
    for (const b of player.buildings) {
      if (!rel.some((a) => a.args.building[0] === b.x && a.args.building[1] === b.y)) continue;
      const on = rp.enc === b.x + ',' + b.y;
      const pick = svg('path', { d: fillPath(b.cells), class: 'encpick animalpick' + (on ? ' on' : ''), style: 'stroke: none' });
      encPicks.push(svg('path', { d: outlinePath(b.cells), class: 'encpick animalpick' + (on ? ' on' : ''), style: 'fill: none; pointer-events: none' }));
      pick.addEventListener('click', () => { S.releasePick.enc = b.x + ',' + b.y; render(); });
      encPicks.push(pick);
    }
  }
  s.append(...encPicks);
  const bi = bpickInfo();
  if (bi && bi.seat === seat) {                                              // Cut Down / Enlarge / Reposition / Move in / Archaeologist: the enclosures to click, what is selected, and the result before it is confirmed
    const at = (b) => b.x + ',' + b.y, byAt = new Map(player.buildings.map((b) => [at(b), b]));
    const animalPick = ['move_in', 'release'].includes(bi.kind), animalOf = (a) => a.args.move || a.args.release, srcOf = (a) => (bi.kind === 'move_in' ? a.args.from : a.args.building);          // (Move in / Release: the animal is chosen among the played cards, then the enclosure it leaves)
    const movers = animalPick && bi.stage === 'enc' ? bi.acts.filter((a) => animalOf(a) === bi.sel[0] && srcOf(a)) : [];           // (the second step: the enclosures the animal can leave)
    const clickable = new Set(bi.kind === 'reposition' ? player.buildings.map(at) : ['cut_down', 'enlarge'].includes(bi.kind) ? bi.acts.filter((a) => a.args.building).map((a) => a.args.building.join(',')) : movers.map((a) => srcOf(a).join(',')));
    const ring = (cells, ok) => s.append(svg('path', { d: outlinePath(cells), class: 'placeborder ' + (ok ? 'ok' : 'bad'), 'pointer-events': 'none' }));
    for (const b of player.buildings) {
      if (!clickable.has(at(b))) continue;
      const on = animalPick ? (bi.enc || (movers.length === 1 ? srcOf(movers[0]).join(',') : null)) === at(b) : bi.sel.includes(at(b));
      s.append(svg('path', { d: outlinePath(b.cells), class: 'encpick' + (on ? ' on' : ''), style: 'fill: none; pointer-events: none' }));
      const pick = svg('path', { d: fillPath(b.cells), class: 'encpick' + (on ? ' on' : ''), style: 'stroke: none' });
      pick.addEventListener('click', () => {
        if (bi.kind === 'reposition') { const i = S.bpick.sel.indexOf(at(b)); if (i >= 0) S.bpick.sel.splice(i, 1); else if (S.bpick.sel.length < 3) S.bpick.sel.push(at(b)); }
        else if (animalPick) S.bpick.enc = at(b);
        else { S.bpick.sel = [at(b)]; S.bpick.opt = 0; }
        render();
      });
      s.append(pick);
      if (on && ['cut_down', 'reposition'].includes(bi.kind)) s.append(svg('path', { d: fillPath(b.cells), style: 'fill: rgba(200, 40, 40, .55); stroke: none', 'pointer-events': 'none' }));          // (the enclosure that goes: shown cut away)
    }
    if (bi.kind === 'enlarge' && bi.sel[0]) {
      const opts = bi.acts.filter((a) => a.args.building && a.args.building.join(',') === bi.sel[0]), o = opts.length ? opts[bi.opt % opts.length] : null, old = byAt.get(bi.sel[0]);
      if (o && old) {
        const type = 'size-' + (+old.type.slice(5) + 1), cells = placementCells(type, o.args.x, o.args.y, o.args.rotation);
        const ghost = drawBuilding({ type, x: o.args.x, y: o.args.y, rotation: o.args.rotation, cells }, '');
        ghost.setAttribute('class', 'ghost'); ghost.setAttribute('pointer-events', 'none');
        s.append(ghost); ring(cells, true);
      }
    }
    if (animalPick) {
      const dest = bi.kind === 'move_in' ? (((S.replay.steps[S.step].options || {}).effects || []).find((e) => e.index === bi.index) || {}).dest : null, mine = bi.sel[0] ? bi.acts.filter((a) => animalOf(a) === bi.sel[0]) : [];
      const sole = mine.length === 1 && srcOf(mine[0]) ? srcOf(mine[0]).join(',') : null;
      const src = bi.stage === 'enc' ? (bi.enc || sole) : sole;
      const to = dest && byAt.get(dest.join(',')), from = src && byAt.get(src);
      if (to) ring(to.cells, true);
      if (from) ring(from.cells, false);
    }
    if (bi.kind === 'archaeologist' && bi.hover) {          // the button under the pointer: the pentagons of every hex that pays what it pays turn orange (owner 2026-12-12; no border, a ring round the pentagon did not work)
      const root = s.ownerSVGElement || s, imgs = [...root.querySelectorAll('image')].filter((im) => /pentagon\.webp/.test(im.getAttribute('href') || ''));
      for (const h of bi.hover) {
        const [hx, hy] = cellCentre(h[0], h[1]);
        for (const im of imgs) if (Math.abs(+im.getAttribute('x') + +im.getAttribute('width') / 2 - hx) < 3 && Math.abs(+im.getAttribute('y') + +im.getAttribute('height') / 2 - hy) < 3) im.style.filter = 'hue-rotate(-28deg) saturate(1.5)';
      }
    }
  }
  const nowIds = new Set(player.buildings.map((b) => b.type + '|' + b.x + '|' + b.y));        // a building of the last drawing that is gone (cut down, replaced): drawn invisible, only so that card-motion.js can fly a copy of it to the deck
  for (const old of Object.values(S.prevZoneData[zone] || {})) {
    if (nowIds.has(old.type + '|' + old.x + '|' + old.y)) continue;
    const g = drawBuilding(old, 'cm-leaving');
    g.style.opacity = '0'; g.style.pointerEvents = 'none';
    s.append(g);
  }
  for (const gone of z.gone) {
    const b = (S.prevZoneData[zone] || {})[gone.key];
    if (!b) continue;
    const g = drawBuilding(b, 'tok-gone');
    g.addEventListener('animationend', () => g.remove());
    s.append(g);
  }
  if (FORK && S.placement && S.placement.seat === seat) {
    // BGA's way (owner 2026-12-11): the building's outline follows the cursor (black where it can stand, red where not) with its anchor as a crosshair and the
    // ring of buttons around it; a left click pre-places it (dark green when legal, the ✓ turns blue), the turn buttons or the mouse wheel turn it, a click on any
    // other hex moves it there (legal or not), the ✓ places it, the ✕ (ours, BGA has none) takes the pre-placement back (the outline follows the cursor again). No picture of the building, so the map's bonuses stay visible.
    const P = S.placement;
    const widget = (x, y, live) => {
      const g = svg('g', live ? { class: 'placew' } : { class: 'placew hov', 'pointer-events': 'none' });
      const cells = placementCells(P.type, x, y, P.rot);
      const legal = !!legalPlacement({ ...P, x, y });
      const tone = !legal ? 'pl-bad' : live ? 'pl-set' : 'pl-ok';          // (own classes: the other map picks keep their green / red .ok / .bad)
      g.append(svg('path', { d: outlinePath(cells), class: 'placeborder ' + tone, 'pointer-events': 'none' }));
      const [ax, ay] = cellCentre(x, y);
      const cross = svg('g', { class: 'anchormark ' + tone, 'pointer-events': 'none' });          // the anchor: a crosshair in the colour of the outline
      cross.append(svg('circle', { cx: ax, cy: ay, r: 20, class: 'anchorring' }), svg('circle', { cx: ax, cy: ay, r: 4.5, class: 'anchorpip' }));
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) cross.append(svg('line', { x1: ax + dx * 11, y1: ay + dy * 11, x2: ax + dx * 30, y2: ay + dy * 30, class: 'anchorcross' }));
      g.append(cross);
      let reach = 0;                                                                // (the ring holds every rotation: the buttons stay where they are while the piece turns)
      for (let k = 0; k < 6; k++) for (const c of placementCells(P.type, x, y, k)) { const [cx, cy] = cellCentre(c[0], c[1]); reach = Math.max(reach, Math.hypot(cx - ax, cy - ay)); }
      const r = reach + 112;
      g.append(svg('circle', { cx: ax, cy: ay, r, class: 'placering', 'pointer-events': 'none' }));
      const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
      const button = (cx, cy, glyph, cls, onclick) => {
        const b = svg('g', { class: 'placebtn ' + cls, transform: 'translate(' + clamp(cx, 40, 1082).toFixed(0) + ' ' + clamp(cy, 40, 936).toFixed(0) + ')' });
        b.append(svg('circle', { r: 36 }));
        if (GLYPH[glyph]) b.append(svg('path', { d: GLYPH[glyph], class: 'glyph' }));          // (the ✓ and the ✕ as paths whose box is centred on the circle: a font's glyph sits off centre)
        else { const gl = svg('text', { y: 14, 'text-anchor': 'middle' }); gl.textContent = glyph; b.append(gl); }
        if (live && onclick) b.addEventListener('click', (e) => { e.stopPropagation(); onclick(); });
        g.append(b);
      };
      const d = r * Math.SQRT1_2;
      button(ax - r, ay, '\u21B6', 'rot', () => { P.rot = (P.rot + 5) % 6; renderZoos(); });
      button(ax + r, ay, '\u21B7', 'rot', () => { P.rot = (P.rot + 1) % 6; renderZoos(); });
      button(ax + d, ay + d, '\u2713', 'okbtn' + (live && legal ? '' : ' off'), live && legal ? () => (P.sb ? P.sb.place(legalPlacement(P)) : playFork(legalPlacement(P))) : null);
      if (live) button(ax - d, ay + d, '\u2715', 'cancelbtn', () => { P.x = null; P.y = null; renderZoos(); });          // (only the pre-placement: the building follows the cursor again; the bar's Cancel drops the piece)
      return g;
    };
    const hover = svg('g', { class: 'hoverplace', 'pointer-events': 'none' });
    for (const h of map.hexes || []) {
      const poly = svg('polygon', { points: hexPoints(h.x, h.y), class: 'pickhex' });
      poly.addEventListener('click', () => { P.x = h.x; P.y = h.y; renderZoos(); });          // (pre-placed here, or moved here: legal or not)
      poly.addEventListener('mouseenter', () => { if (P.x !== null) return; if (P.sb) P.sb.over = [h.x, h.y]; hover.replaceChildren(widget(...grabAnchor(P.sb && P.sb.grab, h.x, h.y, P.rot), false)); });
      poly.addEventListener('mouseleave', () => { if (P.sb) P.sb.over = null; hover.replaceChildren(); });
      s.append(poly);
    }
    s.append(hover);
    if (P.x === null && P.sb && P.sb.over) hover.replaceChildren(widget(...grabAnchor(P.sb.grab, ...P.sb.over, P.rot), false));          // (turned while it is dragged)
    if (P.x !== null) {
      s.append(widget(P.x, P.y, true));
      s.addEventListener('contextmenu', (e) => { e.preventDefault(); P.x = null; P.y = null; renderZoos(); });          // (a right click takes the pre-placement back, like the ✕)
      s.addEventListener('wheel', (e) => {                                          // the mouse wheel turns a pre-placed building (one step per notch; a touchpad's stream is slowed down)
        e.preventDefault();
        const now = Date.now();
        if (now - wheelAt < 120 || !e.deltaY) return;
        wheelAt = now;
        P.rot = (P.rot + (e.deltaY > 0 ? 1 : 5)) % 6;
        renderZoos();
      }, { passive: false });
    }
  }
  if (!(FORK && S.placement) && !(S.preview && S.preview.seats.includes(seat))) {                // a right click on a map without a preview: the picker of the enclosures (bpreview.js); with the setting off the browser's menu stays
    s.addEventListener('contextmenu', (e) => {
      if (!S.previewBuilding || !(map.hexes || []).length) return;
      e.preventDefault();
      document.dispatchEvent(new CustomEvent('bpreview-menu', { detail: { seat, x: e.clientX, y: e.clientY } }));
    });
  }
  if (S.preview && S.preview.seats.includes(seat) && S.preview.error && !(FORK && S.placement)) {          // the answer of the server failed: say why (a right click ends it)
    const label = S.preview.name + ': ' + S.preview.error;
    const w = Math.min(1090, 50 + label.length * 13.5);
    const tag = svg('g', { class: 'pvtag', 'pointer-events': 'none', transform: 'translate(561 46)' });
    const txt = svg('text', { y: 9, 'text-anchor': 'middle', class: 'pvtext small' });
    txt.textContent = label;
    tag.append(svg('rect', { x: -w / 2, y: -34, width: w, height: 68, rx: 34, class: 'pvpill' }), txt);
    s.addEventListener('contextmenu', (e) => { e.preventDefault(); endPreview(); });
    s.append(tag);
  }
  if (S.preview && S.preview.seats.includes(seat) && S.preview.per[seat] && !(FORK && S.placement)) {
    // The placement preview (bpreview.js): every hex is a target for the anchor, the building (half see-through) follows the cursor, also while it is turned (R / Shift + R / wheel). Green = the building fits like this, red = it does not. Nothing is placed: there is no check mark, a right click anywhere on the map ends the preview.
    const P = S.preview, D = P.per[seat];                                                          // (D: the shape and the legal anchors of this zoo)
    const cellsOf = (x, y, k) => { const [q0, r0] = toAxial(x, y); return D.shape.map((o) => { const [dq, dr] = rotateAxial(o, k); return fromAxial(q0 + dq, r0 + dr); }); };
    const fits = (x, y, k) => D.options.has(x + ',' + y + ',' + k);
    const layer = svg('g', { class: 'pvlayer' });
    const hover = svg('g', { class: 'hoverplace', 'pointer-events': 'none' });
    const at = () => (P.hx !== null && P.hs === seat ? [P.hx, P.hy] : null);                                      // (always the hex under the cursor: the building keeps following it while it is turned)
    const ghostAt = (x, y) => {
      const cells = cellsOf(x, y, P.rot);
      const g = drawBuilding({ type: D.type, x, y, rotation: P.rot, cells }, '');
      g.setAttribute('class', 'pghost');
      return [g, svg('path', { d: outlinePath(cells), class: 'placeborder ' + (fits(x, y, P.rot) ? 'ok' : 'bad') })];
    };
    for (const h of map.hexes || []) {
      const poly = svg('polygon', { points: hexPoints(h.x, h.y), class: 'pickhex' });
      poly.addEventListener('mouseenter', () => { P.hx = h.x; P.hy = h.y; P.hs = seat; hover.replaceChildren(...ghostAt(h.x, h.y)); });
      poly.addEventListener('contextmenu', (e) => { e.preventDefault(); e.stopPropagation(); endPreview(); });
      layer.append(poly);
    }
    s.addEventListener('contextmenu', (e) => { e.preventDefault(); endPreview(); });                       // (a right click beside the hexes ends it too)
    s.addEventListener('mouseleave', () => { if (P.hs === seat) { P.hx = null; P.hy = null; P.hs = null; } hover.replaceChildren(); });
    s.addEventListener('wheel', (e) => { e.preventDefault(); turnPreview(e.deltaY > 0 ? 1 : -1); }, { passive: false });
    layer.append(hover);
    const here = at();
    if (here) hover.replaceChildren(...ghostAt(here[0], here[1]));
    s.append(layer);
  }
  return s;
}
