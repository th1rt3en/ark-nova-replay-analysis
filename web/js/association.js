// [module] Association board, conservation bonus panel and the association strip of a player.
import { seatRawColor, svg } from './util.js';
import { FORK, S, SANDBOX } from './state.js';
import { zoneNew } from './cards.js';
import { bindUniCard, UNI_CATS } from './unicard.js';
import { BONUS_HD } from './bonus_hd_data.js';
import { adaptIcon, binderSvg, fitImageAttrs, marketingAttrs, shieldNumberTransform, upgradeAttrs, GROW, SHIELD_DY } from './bonusart.js';
import { hdPentagonSvg } from './ctrack.js';
import { FIT_DY, FIT_H, ICON_IDS, SLOT_ICON, SLOT_NUMBER, iconUrl, moneyTile, moneyTwo, pieceUrl, workerScale, workerUrl } from './icons.js';
import { assocExtra, bindActs, forkActs, refreshBar } from './action-bar.js';
import { outlinedNumber } from './numoutline.js';
import { playFork } from './fork.js';
import { HANDSHAKE, UNIVERSITY, pentagon } from './handshake.js';
import { WINTER_STRIP, WINTER_STRIP_URL, assocBoardUrl, winterStripFrost, winterStripPaper, winterStripSnow } from './winter.js';
import { workerStrip } from './workerstrip.js';

const ASSOC = {
  donation: [[215, 145], [75, 245], [225, 245], [75, 343], [225, 343], [75, 441], [225, 441], [185, 540]],   // association_0_k
  // task id -> [centre x, y, x offsets of the workers]
  workers: { 2: [427, 455, [-64, 0, 64]], 3: [0, 520, [700, 890, 1080]], 4: [0, 520, [1340, 1520, 1700]], 5: [1897, 455, [-64, 0, 64]] },
  partner: { Americas: [662, 225], Europe: [880, 115], Asia: [1120, 125], Africa: [880, 345], Australia: [1120, 345] },
  university: {
    mw: { 'fac-rep-hand': [1395, 175], 'fac-generic': [1655, 175], 'fac-science-science': [1395, 370], 'fac-science-rep': [1655, 370] },
    base: { 'fac-rep-hand': [1555, 110], 'fac-science-science': [1395, 350], 'fac-science-rep': [1655, 350] },
  },
};

const BLOCKED_COLORS = ['#c028d3', '#cb7b19', '#d1c81c', '#b91b1b', '#30a638', '#1863a5'];       // (neutral cubes: six vivid BGA player colours, the pieces of web/cubes; the first one no player is close to; no brown, no grey / white / black)
export function unusedColor() {
  const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const far = (c) => S.replay.players.every((p) => !p.color || rgb(c).reduce((d, v, i) => d + Math.abs(v - rgb(p.color)[i]), 0) > 200);
  return BLOCKED_COLORS.find(far) || BLOCKED_COLORS[0];
}

export function associationBoard(st) {
  const mw = S.replay.marine_worlds;
  const s = svg('svg', { class: 'assoc', viewBox: '0 0 2000 591', role: 'img', 'aria-label': 'Association board' });
  s.append(svg('image', { href: assocBoardUrl(mw), x: 0, y: 0, width: 2000, height: 591 }));          // (winter.js: the regular address unless the Winter theme is on)
  const put = (tag, attrs, text, title) => {
    const e = svg(tag, attrs);
    if (text !== undefined) e.textContent = text;
    s.append(e);
  };
  // the fork: a tile of the board that a legal association task takes can be clicked
  const pickable = (x, y, w, h, match, tip) => {
    const acts = forkActs((a) => a.kind === 'association_task' && !a.args.supply && match(a) && (a.args.extra || 0) === assocExtra());          // (Hire Association II: only the move with the workers of the counter)
    if (!acts.length) return;
    const r = svg('rect', { x, y, width: w, height: h, rx: 14, class: 'assocpick' });
    bindActs(r, acts);
    if (acts.every((a) => a.args.category)) r.onclick = () => { if (!S.forkBusy) { S.assocMode = 'university'; S.assocSpecies = acts[0].args.kind; refreshBar(); } };          // (the free university: its species are chosen in the bar, as after a click on it there)
    s.append(r);
  };
  const at = {};                       // location -> [seat, ...] of the players' tokens there
  st.players.forEach((p, seat) => p.tokens.forEach((t) => (at[t.location] = at[t.location] || []).push(seat)));
  for (const t of st.board_tokens) {
    if (t.location === 'association_3') {
      const continent = t.type.replace('partner-', '');
      const pos = ASSOC.partner[continent];
      if (pos) {
        put('image', { href: iconUrl(ICON_IDS[continent]), x: pos[0] - 109, y: pos[1] - 87, width: 218, height: 174, 'data-supply': t.type }, undefined, t.type);
        pickable(pos[0] - 109, pos[1] - 87, 218, 174, (a) => a.args.task === 'partner' && a.args.continent === continent, 'Take this partner zoo');
      }
    } else if (t.location === 'association_4') {
      const pos = ASSOC.university[mw ? 'mw' : 'base'][t.type];
      if (pos && ICON_IDS[t.type]) {
        // the pictures are 137 x 104 (with a transparent edge) or 121 x 86 (the species university, almost no edge); the drawn part is 119 x 84 in both: every tile at the
        // same scale, its drawn part centred where the 137 px pictures put theirs, so all of them fit the board's printed slots (the animations read the box of this image)
        const id = ICON_IDS[t.type], [w0, h0] = S.iconSizes[id] || (t.type === 'fac-generic' ? [121, 86] : [137, 104]), k = 230 / 137;
        const [bx, by] = w0 === 121 ? [1, 1] : [7, 6], cx = pos[0] - 115 + (7 + 119 / 2) * k, cy = pos[1] - 87 + (6 + 84 / 2) * k;
        put('image', { href: iconUrl(id), x: cx - (bx + 119 / 2) * k, y: cy - (by + 84 / 2) * k, width: w0 * k, height: h0 * k, 'data-supply': t.type }, undefined, t.type);
        pickable(pos[0] - 115, pos[1] - 87, 230, 174, (a) => a.args.task === 'university' && a.args.kind === t.type, 'Take this university');
      }
    }
  }
  const workerAt = (cx, cy, seat, tip, extra = {}) => {          // BGA's worker meeple of the player's colour (282x277), standing on the slot
    const w = 92 * workerScale(), h = w * 277 / 282;          // (centred on the slot, also when the Winter theme draws it bigger)
    put('image', { href: workerUrl(seat), x: cx - w / 2, y: cy - h / 2, width: w, height: h, ...extra }, undefined, tip);
  };
  // a cube of the fan site's picture (web/cubes, as on the base projects), centred on (x, y)
  const cubeAt = (x, y, colour, tip, extra = {}) => {
    const g = svg('image', { href: pieceUrl('cubes', colour), x: x - 37, y: y - 39, width: 74, height: 74, ...extra });
    s.append(g);
  };
  const blocked = unusedColor();                     // 2 players: the left donation cells of 5 / 7 / 10 money are covered by cubes of a colour nobody plays
  if (!S.workerStrip) for (const k of [1, 3, 5]) cubeAt(ASSOC.donation[k][0], ASSOC.donation[k][1], blocked, 'Blocked in a 2 player game');
  if (!S.workerStrip) ASSOC.donation.forEach(([x, y], k) => (at['association_0_' + k] || []).forEach((seat) => cubeAt(x, y, seatRawColor(seat), S.replay.players[seat].name + ': donation', { 'data-dseat': seat, 'data-dk': k })));      // a donation is a cube of the player's colour
  for (const [n, [cx, cy, xs]] of Object.entries(ASSOC.workers)) {
    (at['association_' + n] || []).slice(0, 3).forEach((seat, i) => {
      workerAt(cx + xs[i], cy, seat, S.replay.players[seat].name + ': worker', { 'data-wtask': n, 'data-wseat': seat, 'data-widx': i });
    });
  }
  if (S.workerStrip) workerStrip(s, st, assocBoardUrl(mw), ASSOC.donation, blocked);          // (the setting "Show workers on association board": the available workers, the next price and the count in the donation column; last, so that its fold-out lies over the workers)
  return s;
}

// a conservation icon with its number printed over it, like the conservation tracker in the side panel (nothing for a bonus of 0)
function conservationBonus(root, cx, cy, h, value, tip) {
  if (!value) return null;
  const id = ICON_IDS.conservation, [w0, h0] = S.iconSizes[id] || [h, h];
  const g = svg('g', { class: 'consbonus' });
  g.append(svg('image', { href: iconUrl(id), x: cx - (w0 * h / h0) / 2, y: cy - h / 2, width: w0 * h / h0, height: h }));
  const t = svg('text', { x: cx, y: cy + h * 0.18, class: 'cons-number', style: 'font-size:' + (h * 0.62).toFixed(1) + 'px' });
  t.textContent = value;
  g.append(t);
  root.append(g);
  return g;
}

// The shapes of the special enclosures (5 hexes each, flat-top hex grid: the outlines of the building pictures snapped to the grid), turned and nested so that they fill the pentagon
// (coordinates in the 72 x 71 box of the pentagon picture; found by a packing search, see changelog.md section 122): the base game has two buildings, Marine Worlds three.
const SPECIAL_ENCLOSURE = [
    ['Large bird aviary', '#6b4a22', '53.2,32.7 49.8,26.8 53.2,20.8 49.8,14.9 42.9,14.9 39.4,8.9 32.6,8.9 29.1,14.9 32.6,20.8 29.1,26.8 22.2,26.8 18.8,32.7 22.2,38.7 29.1,38.7 32.6,32.7 39.4,32.7 42.9,38.7 49.8,38.7'],
    ['Reptile house', '#6b4a22', '53.2,58.2 49.8,52.3 53.2,46.3 49.8,40.3 42.9,40.3 39.4,46.3 32.6,46.3 29.1,40.3 22.2,40.3 18.8,46.3 22.2,52.3 18.8,58.2 22.2,64.2 29.1,64.2 32.6,58.2 39.4,58.2 42.9,64.2 49.8,64.2']
  ];
const SPECIAL_ENCLOSURE_MW = [
    ['Large bird aviary', '#6b4a22', '61.2,26.3 55.3,27.5 51.3,22.9 45.4,24.1 43.5,29.8 37.6,30.9 35.6,36.6 39.5,41.1 45.4,40.0 49.4,44.5 47.4,50.2 51.4,54.8 57.3,53.6 59.3,47.9 55.3,43.4 57.3,37.7 63.2,36.6 65.1,30.9'],
    ['Reptile house', '#6b4a22', '16.1,33.7 22.1,34.5 24.4,40.1 30.4,40.9 34.0,36.1 31.7,30.5 35.4,25.8 41.4,26.5 45.0,21.8 42.7,16.2 36.8,15.4 34.5,9.9 28.5,9.1 24.8,13.8 27.1,19.4 23.5,24.2 17.5,23.4 13.8,28.2'],
    ['Large aquarium', '#1b8fc4', '22.6,63.1 28.6,63.3 31.8,58.2 37.8,58.4 40.6,63.7 46.7,63.9 49.8,58.8 47.0,53.5 41.0,53.3 38.2,48.0 32.1,47.8 29.3,42.5 23.3,42.3 20.5,37.0 14.4,36.8 11.3,41.9 14.1,47.2 20.1,47.4 22.9,52.7 19.8,57.8']
  ];
// Icon heights of the bonus spaces that need their own size: the animal magnet sprite is wide and overflowed the pentagon at the usual 50, the snapping icon is 2 px bigger than the usual 44 of the
// purple square. The university and the partner zoo use the shared fit of the placement bonuses (`FIT_H` / `FIT_DY` in icons.js, the pentagon here is 71 px high).
const PANEL_GROW = 1.07;          // the panel's shield was already 50 of 71 high (the strip's 0.62 of its pentagon): 1.07 brings it to the strip's new share, 0.756 of the pentagon
const SLOT_FIT = { 'animal-magnet': 44, Snapping: 46, conservation: 50 * PANEL_GROW };          // (the shield is bigger, like on the tracks: bonusart.js `GROW`)
const PENT_H = 71;
// the picture of one bonus space: the purple income square or the yellow pentagon with its icon, centred on x 109 at height y of `root` (an svg). The bonus panel draws a column of
// them and the bar under the zoo (assocbar.js) a row, so a bonus looks the same in both.
export function slotGlyph(root, sl, y) {
  const bn = sl.bonus || {};
  const add = (tag, attrs, text) => { const e = svg(tag, attrs); if (text !== undefined) e.textContent = text; root.append(e); return e; };
  if (sl.kind === 'instant_income') add('rect', { x: 78, y: y - 31, width: 62, height: 62, rx: 12, fill: S.winterTheme ? '#6B69B8' : '#9a4ba7', stroke: S.winterTheme ? '#3E3E75' : '#5e2a6b', 'stroke-width': 3 });          // (the Winter theme: frost indigo, changelog 218)
  else if (bn.type === 'bonus-kiosk-pavilion') { /* BGA's own pentagon with the 3x icon is drawn below: no second pentagon behind it */ }
  else if (bn.type === 'border-capacity') { /* BDW4: the blue space of an ongoing effect is part of its picture below */ }
  else add('image', { href: iconUrl(ICON_IDS.pentagon), x: 74, y: y - 36, width: 72, height: 71 });
  let icon = SLOT_ICON[bn.type] || ICON_IDS['bonus:' + bn.type];
  if (bn.type === 'xtoken' && bn.value) icon = ICON_IDS['bonus:xtoken_num'] || icon;        // (a number lies on it: no white squares)
  const fit = sl.kind !== 'instant_income' && FIT_H[bn.type] ? FIT_H[bn.type] : 0, dy = fit ? FIT_DY * PENT_H - 1.5 : 0;          // (-1.5: the pentagon image starts at y - 36, its middle is y - 0.5, the others sit at y + 1)
  const size = fit ? fit * PENT_H : SLOT_FIT[bn.type] || (bn.type === 'money' ? (sl.kind === 'instant_income' ? 46 : 42) : (sl.kind === 'instant_income' ? 44 : 50));
  const nd = sl.kind !== 'instant_income' && (bn.type === 'money' || bn.type === 'xtoken') ? 2 : 0;          // money (12) and X tokens (3) in the pentagon: 2 units lower, so the corners of the tile / X clear the sloping top edges as far as the bottom ones (measured: they touched the top ones, 5 units free at the bottom)
  const xnum = bn.type === 'xtoken' && bn.value > 1 && sl.kind !== 'instant_income';   // the 3 X-tokens bonus: like the track's pentagon (shared.js bonusTile): a big X on the right, a small black number on its left, in that pentagon's units (80 high; here 71)
  if (xnum) {
    const u = 64 / 80, xs = 44 * u;          // (64, not the image's 71: its rim is thicker than the track pentagon's, so the inside is smaller)
    add('image', { href: iconUrl(ICON_IDS['bonus:xtoken']), x: 109 + 10 * u - xs / 2, y: y - .5 + 3 * u - xs / 2, width: xs, height: xs });
    add('text', { x: 109 - 21.5 * u, y: y - .5 + 14 * u, class: 'slot-number dk', style: 'font-size:' + (32 * u).toFixed(2) + 'px' }, bn.value);
  } else if (bn.type === 'money') moneyTile(root, 109, y + 1 + nd, size);
  else if (bn.type === 'bonus-kiosk-pavilion' && sl.kind !== 'instant_income') {            // BDW3 / Posturing 3: BGA's own pentagon with the 3 and the kiosk / pavilion, in place of the plain pentagon
    const [kw, kh] = S.iconSizes[ICON_IDS['bonus:bonus-kiosk-pavilion']] || [72, 71], kh2 = 82, kw2 = kw * kh2 / kh;
    add('image', { href: iconUrl(ICON_IDS['bonus:bonus-kiosk-pavilion']), x: 110 - kw2 / 2, y: y + 1 - kh2 / 2, width: kw2, height: kh2 });
  } else if (bn.type === 'size-5') {                     // BDW2: a free size 5 enclosure: its five hexes turned on their side (three above two), no number; thin white lines; 2 px (of a 1920 px page) below the middle of the pentagon's area (owner 2026-12-24)
    const hs = 10.15, w = Math.sqrt(3) * hs;
    for (const [i, row] of [[-1, -1], [0, -1], [1, -1], [-.5, 1], [.5, 1]]) {
      const hx = 110 + i * w, hy = y + 4.63 + row * .75 * hs;
      add('polygon', { points: [0, 1, 2, 3, 4, 5].map((k) => (hx + hs * Math.sin(k * Math.PI / 3)).toFixed(2) + ',' + (hy - hs * Math.cos(k * Math.PI / 3)).toFixed(2)).join(' '), fill: '#6e4e29', stroke: '#fff', 'stroke-width': 1, 'stroke-linejoin': 'round' });
    }
  } else if (bn.type === 'border-capacity') {            // BDW4: a standard enclosure on the border holds one more (an ongoing effect once it is taken): the corner of a map, its border spaces brown, as on the card Expansion Area; the +1 in the middle of the square
    add('image', { href: iconUrl('border-capacity'), x: 76.5, y: y - 32.5, width: 65, height: 65 });
    add('text', { x: 108.22, y: y + 11.21, class: 'slot-number', style: 'font-size:30px;stroke-width:5.5px' }, '+1');
  } else if (bn.type === 'special-enclosure') {            // the choice of a large bird aviary / reptile house (/ large aquarium in a Marine Worlds game): the buildings drawn as hex outlines, as big as they fit in the pentagon
    const g = svg('g', { transform: 'translate(74 ' + (y - 36) + ')' });
    for (const [, fill, pts] of (S.replay.marine_worlds ? SPECIAL_ENCLOSURE_MW : SPECIAL_ENCLOSURE)) {
      const poly = svg('polygon', { points: pts, fill, stroke: '#fff', 'stroke-width': 1.1, 'stroke-linejoin': 'round' });
      g.append(poly);
    }
    root.append(g);
  } else if (bn.type === 'project-support' && sl.kind !== 'instant_income') {          // BDW1: put a base project on the board: the green card as big as it fits: the upper corners and the bottom edge keep 1.9 units of yellow to the pentagon's border (whose picture is 72 x 71 at 74, y - 36)
    add('image', { href: iconUrl('project-card'), x: 110 - 50 * 66 / 92 / 2, y: y - 20.75, width: 50 * 66 / 92, height: 50 });
  } else if (bn.type === 'upgrade-card' && sl.kind !== 'instant_income') {          // the action card upgrade: the HD picture at its place in the track's pentagon (bonusart.js `upgradeAttrs`; the pentagon here is 71 high, centred on (110, y - 0.5))
    add('image', upgradeAttrs(110, y - 0.5, 71 / 80));
  } else if (bn.type === 'Worker' && sl.kind !== 'instant_income' && BONUS_HD.icons.Worker) {          // the worker as on the reputation track (HD, bonusart.js): smaller than the sprite, which almost filled the pentagon
    const k = 71 / 80, [bx, by, bw, bh] = BONUS_HD.icons.Worker.box;          // (the pentagon of the track is 80 high, this one 71)
    add('image', { href: iconUrl('r5c13'), x: 110 - 40 * k + bx * k, y: y - 0.5 - 40 * k + by * k, width: bw * k, height: bh * k, preserveAspectRatio: 'none' });
  } else if (icon && bn.type === 'Clever' && bn.value > 1) {          // 2 Clever abilities: the amount to the left of the icon (no overlap)
    const [w0, h0] = S.iconSizes[icon] || [size, size];
    add('image', { href: iconUrl(icon), x: 120 - (w0 * size / h0) / 2, y: y - size / 2 + 1, width: w0 * size / h0, height: size });
    add('text', { x: 90, y: y + 12, class: 'slot-number', style: 'font-size:32px' }, bn.value);
  } else if (icon && bn.type === 'Pouch' && bn.value > 1) {          // Pouch 2: the amount to the left of the icon, overlapping it a little
    const [w0, h0] = S.iconSizes[icon] || [size, size];
    add('image', { href: iconUrl(icon), x: 117 - (w0 * size / h0) / 2, y: y - size / 2 + 1, width: w0 * size / h0, height: size });
    add('text', { x: 92, y: y + 12, class: 'slot-number', style: 'font-size:32px' }, bn.value);       // (overlaps the token a little)
  } else if (bn.type === 'bonus-scoring-cards' && sl.kind !== 'instant_income') {            // Adapt 3 (map 13): the vector icon (bonusart.js), scaled to this pentagon
    adaptIcon(root, 109, y + 0.5, bn.value || 3, PENT_H / 80);
  } else if (bn.type === 'bonus-sponsor') {            // Marketing: the HD picture centred on its optical centre (marketingAttrs), 46 high in the purple square, 40 in the pentagon
    add('image', marketingAttrs(109, sl.kind === 'instant_income' ? y : y + 0.5, sl.kind === 'instant_income' ? 46 : 40));
  } else if (fit && icon) {
    add('image', fitImageAttrs(bn.type, 109, y + 1 + dy, size));
  } else if (icon) {
    const [w0, h0] = S.iconSizes[icon] || [size, size];
    add('image', { href: iconUrl(icon), x: 109 - (w0 * size / h0) / 2, y: y - size / 2 + 1 + dy + nd, width: w0 * size / h0, height: size });
  } else add('text', { x: 109, y: y + 8, class: 'slot-label' }, '?');
  if (SLOT_NUMBER.has(bn.type) && bn.value && !xnum) {
    if (bn.type === 'money' && String(bn.value).length > 1) add('text', { ...moneyTwo(bn.value, 109, y + 1 + nd, 34, 6), class: 'slot-number two' }, bn.value);      // (two digits: smaller, tighter and centred on the tile, `moneyTwo`)
    else {
      if (bn.type === 'xtoken') root.append(outlinedNumber(bn.value, 109, y + 13 + nd, 32));          // (the X token's number: paths with a sticker outline, numoutline.js, so the pockets of a 3 close instead of leaving a black loop)
      else {
        const tx = add('text', { x: 109, y: y + 13 + nd, class: 'slot-number' + (bn.type === 'conservation' ? ' dk conservation' : '') }, bn.value);
        if (bn.type === 'conservation') tx.setAttribute('transform', 'translate(0 ' + SHIELD_DY + ') translate(109 ' + (y + 13) + ') scale(' + PANEL_GROW + ') translate(-109 ' + -(y + 13) + ')');          // (the number follows the bigger, lower shield)
      }
    }
  }
  if (bn.type === 'cut-down' && icon) {                  // the Cut Down ability: a white 1 with a black border near the left edge of the icon
    const [w0, h0] = S.iconSizes[icon] || [size, size];
    add('text', { x: 109 - (w0 * size / h0) / 2 + 8, y: y + 14, class: 'slot-number', style: 'font-size:28px' }, '1');
  }
}

// the picture of any bonus {type, value} inside `g`, centred on (x, y), `h` high: the icon of its type and, for the ones with a number, the number (a map made in the map editor puts any bonus on its
// association spaces; the maps of the game have theirs drawn by hand below)
function bonusFill(g, bn, x, y, h) {
  const icon = SLOT_ICON[bn.type] || ICON_IDS['bonus:' + bn.type];
  if (bn.type === 'money') moneyTile(g, x, y, h);
  else if (icon) { const k = bn.type === 'conservation' ? GROW.conservation : 1, [w0, h0] = S.iconSizes[icon] || [h, h], w = w0 * h * k / h0; g.append(svg('image', { href: iconUrl(icon), x: x - w / 2, y: y - h * k / 2 + (k > 1 ? SHIELD_DY : 0), width: w, height: h * k })); }
  else { const t = svg('text', { x, y: y + h * 0.15, class: 'slot-label', 'text-anchor': 'middle', style: 'font-size:' + (h * 0.4).toFixed(0) + 'px' }); t.textContent = bn.type; g.append(t); }
  if (bn.value > 1 || SLOT_NUMBER.has(bn.type)) {
    const t = svg('text', { x, y: y + h * 0.3, class: 'slot-number' + (bn.type === 'conservation' ? ' dk conservation' : ''), 'text-anchor': 'middle', style: 'font-size:' + (h * 0.62).toFixed(0) + 'px' });
    t.textContent = bn.value; if (bn.type === 'conservation') t.setAttribute('transform', 'translate(0 ' + SHIELD_DY + ') translate(' + x + ' ' + y + ') scale(' + GROW.conservation + ') translate(' + -x + ' ' + -y + ')'); g.append(t);
  }
}
// The bonus of one partner zoo / university slot (key `partner_1..4`, `university_1..3`) as a small sharp tag for the bar under the open drawer (assocbar.js): the HD pentagon of the tracks with
// the bonus on it, `size` px high; null when the slot has none. Same rules as the strip: the upgrade on the 2nd partner zoo / university unless the map has sets (they have no single slot), the worker on
// the 3rd partner zoo, the map's conservation on the 4th partner zoo / 3rd university, map 12's binder on the 2nd university, a custom map's own bonuses.
export function slotBonusTag(map, key, size = 26) {
  const [kind, num] = key.split('_'), n = +num, custom = map.custom_association, bonuses = map.association_bonuses || {};
  const plan = assocPlan(map), slotKind = plan.slots[kind] && plan.slots[kind][n];
  let name = null, value = 0, tip = '', bn = null, binder = false;
  if (custom) {
    bn = (kind === 'partner' ? custom.partner_zoos : custom.universities)[n - 1];
    if (!bn) return null;
    tip = bonusTip(bn);
  } else if (kind === 'partner' && n === 3) { name = 'Worker'; tip = 'hire a worker'; }
  else if (kind === 'partner' && n === 4 && bonuses.partner4) { name = 'conservation'; value = bonuses.partner4; tip = value + ' conservation'; }
  else if (kind === 'university' && n === 3 && bonuses.university3) { name = 'conservation'; value = bonuses.university3; tip = value + ' conservation'; }
  else if (slotKind === 'binder' || (!map.assoc && kind === 'university' && n === 2 && map.id === '12')) { binder = true; tip = 'cover a binder'; }
  else if (slotKind === 'upgrade') { name = 'upgrade-card'; tip = 'upgrade an action card'; }
  else if (slotKind === 'extra-shift') { name = 'bonus-extra-shift'; tip = 'Extra Shift'; }
  else return null;
  const t = hdPentagonSvg(name || '-', size);
  if (bn) bonusFill(t, bn, 40, 41, 50);
  else if (binder) t.append(binderSvg(40, 41, 0.58));
  else if (value) {
    const x = svg('text', { x: 40, y: 55.5, 'text-anchor': 'middle', class: 'bonus-number dk conservation', style: 'font-size:36px', 'pointer-events': 'none' });          // (the number of the track's shield: same class, size 36 and place as `bonusTile`, shared.js)
    x.textContent = String(value); x.setAttribute('transform', shieldNumberTransform()); t.append(x);
  }
 
  t.classList.add('abtag');
  return t;
}
// The upgrade sets of a map for the bar under the open drawer (assocbar.js): [{ n, kind, color }], n = the number of the set (a partner zoo + a university of that number), kind = `upgrade` /
// `extra-shift` / `conservation` (map 11's second and third set), the colour is the one of the strip's lines. Empty when the map has no sets.
export const SET_COLORS = ['#b98a34', '#3b8190', '#a2597f'];
export function upgradeSetItems(map) {
  return assocPlan(map).sets.map((it) => ({ ...it, color: SET_COLORS[it.n - 1] }));
}
// the pentagon of one set's bonus for its line in the bar, `size` px high (same look as the slot tags)
export function setBonusTag(kind, size = 20) {
  let t;
  if (kind === 'binder') {                                                         // the binder is no placement bonus: its plain icon, no pentagon
    const k = size / 80;
    t = svg('svg', { viewBox: '-4 -4 88 94', width: 88 * k, height: 94 * k, overflow: 'visible' });
    t.append(binderSvg(40, 40, 80 / 76));
  } else t = hdPentagonSvg(kind === 'upgrade' ? 'upgrade-card' : kind === 'extra-shift' ? 'bonus-extra-shift' : 'conservation', size);
  if (kind === 'conservation') {
    const x = svg('text', { x: 40, y: 55.5, 'text-anchor': 'middle', class: 'bonus-number dk conservation', style: 'font-size:36px', 'pointer-events': 'none' });
    x.textContent = '1'; x.setAttribute('transform', shieldNumberTransform()); t.append(x);
  }
 
  t.classList.add('abset');
  return t;
}
// The order in which a player uncovered the bonus spaces (the cube leaves its space): read once from the steps of the replay (a bit of `flags.bonus_used` that
// appears in a step; bits set in the same step go by space number), kept on the replay object. A bit the steps do not explain (a fork's new moves) is numbered after the known ones.
export function bonusOrder(seat, used) {
  const r = S.replay;
  if (!r || !r.steps) return [];
  let cache = r._bonusOrder;
  if (!cache || cache.n !== r.steps.length) {
    cache = r._bonusOrder = { n: r.steps.length, seats: [[], []] };
    const seen = [0, 0];
    for (const st of r.steps) {
      (st.state ? st.state.players : []).forEach((pl, sd) => {
        const now = ((pl.flags || {}).bonus_used || 0), fresh = now & ~seen[sd];
        for (let i = 0; i < 16; i++) if (fresh & (1 << i)) (cache.seats[sd] = cache.seats[sd] || []).push(i);
        seen[sd] |= now;
      });
    }
  }
  const known = (cache.seats[seat] || []).filter((i) => used & (1 << i));
  for (let i = 0; i < 16; i++) if ((used & (1 << i)) && !known.includes(i)) known.push(i);
  return known;
}
const bonusTip = (bn) => bn.type.replace(/^bonus-/, '').replace(/-/g, ' ') + (bn.value > 1 ? ' ' + bn.value : '');

export const isOngoing = (sl) => (sl.bonus || {}).type === 'border-capacity';          // BDW4: a bonus space with an ongoing effect is neither income nor paid once: it stands apart in the panel and in the bar under the zoo (owner 2026-12-25)
export function bonusPanel(map, p, seat) {
  const slots = [...map.bonus_slots].sort((a, b) => a.index - b.index);
  const lead = slots.findIndex((x) => x.kind !== 'instant_income');
  const upper = lead === -1 ? slots.length : Math.max(lead, 1);              // the purple (income) slots come first, in the upper panel
  const ongoing = slots.filter(isOngoing);          // (BDW4: a third box of its own with the ongoing tag)
  const groups = [slots.slice(0, upper), slots.slice(upper).filter((x) => !isOngoing(x))];
  const used = p.flags.bonus_used || 0;
  const H = 720;                                                           // as tall as the zoo map next to it (map 1122x976 beside a panel 16% of the row)
  const boxes = ongoing.length ? 3 : 2, GAP = ongoing.length ? 9 : 13, PAD = ongoing.length ? 6 : 10;          // (three boxes: a little less space between and inside them, so that every icon keeps its size)
  const rowH = (H - 118 - 12 - GAP * (boxes - 1) - 2 * PAD * boxes) / slots.length;               // the rows share the space under the worker box
  const height1 = groups[0].length * rowH + 2 * PAD, top2 = 118 + height1 + GAP, height2 = groups[1].length * rowH + 2 * PAD, top3 = top2 + height2 + GAP;
  const s = svg('svg', { class: 'bonuspanel', viewBox: '0 0 192 ' + H, role: 'img', 'aria-label': 'Bonus spaces of ' + S.replay.players[seat].name });
  const add = (tag, attrs, text) => { const e = svg(tag, attrs); if (text !== undefined) e.textContent = text; s.append(e); return e; };
  add('rect', { x: 0, y: 0, width: 192, height: H, rx: 0, fill: S.winterTheme ? '#DDEAF5' : '#efe6cf' });          // (the Winter theme: ice-blue white instead of the cream, a touch darker than the zoo panel's #E5F1FA like the regular pair)

  // locked workers
  add('rect', { x: 14, y: 14, width: 148, height: 92, rx: 14, fill: '#f4a3a3', stroke: '#222', 'stroke-width': 3 });
  const locked = new Set(p.tokens.filter((t) => t.type === 'worker' && /^supply_\d$/.test(t.location)).map((t) => +t.location.slice(7)));
  const lockbox = add('g', { class: 'lockbox' });          // hovering the box lifts all the workers to show what unlocks under them (conservation of the 4th worker; T1: reputation of the first two)
  const lbAdd = (tag, attrs) => { const e = svg(tag, attrs); lockbox.append(e); return e; };
  // the bonus under a locked worker lies on a flat yellow pentagon with a thin black line (BGA's look, unlike the thick rim of the bonus spaces below), the size and height of map 12's binder:
  // the worker stands on its top part
  const WP_Y = 73, WP_H = 35, WP_I = 23;
  const workerPent = (cx, y = WP_Y, h = WP_H) => {
    const g = svg('g', { class: 'consbonus' });
    g.append(svg('path', { d: pentagon(cx, y, h, h * .12), fill: '#f3dc3c', stroke: '#2b2427', 'stroke-width': 1.6, 'stroke-linejoin': 'round' }));
    lockbox.append(g); return g;
  };
  [1, 2, 3].forEach((k, i) => {
    const cx = 40 + i * 48;     // slots 18..62, 66..110, 114..158 stay inside the box (x 14..162)
    lbAdd('image', { href: '/assets/worker_slot.webp', x: cx - 23, y: 37, width: 46, height: 46 });          // (the empty worker slot of the association board, scripts/build_worker_slot.py)
    if (map.id === '12' && k === 2) {                    // map 12 (AI): the third worker covers a binder (hides an action strength)
      const g = svg('g', { class: 'consbonus' }); g.append(binderSvg(cx, 73, 0.45)); lockbox.append(g);
    }
    if (map.id === '14') {                                // map 14 (Lagoon): every worker you hire finds a person sponsor card (the magnifier with the person card, BGA's picture, no pentagon); the 4th worker also gets its
      const [w0, h0] = S.iconSizes.r4c13 || [110, 110], h = 42, w = w0 * h / h0, mx = cx + 2, my = 80;          // conservation point: a small pentagon laid over the magnifier's lower left (not BGA's layout, which shrinks that magnifier)
      const g = svg('g', { class: 'consbonus personbonus' }); g.append(svg('image', { href: iconUrl('r4c13'), x: mx - w / 2, y: my - h / 2, width: w, height: h }));
      lockbox.append(g);
      const last = (map.association_bonuses || {}).last_worker;
      if (k === 3 && last) conservationBonus(workerPent(cx - 13, 84, 25), cx - 13, 85, 25 * WP_I / WP_H, last, null);
    }
    const own = map.custom_association && map.custom_association.workers[k - 1];          // a map made in the map editor: what its maker put on the space of the 2nd / 3rd / 4th worker
    if (map.custom_association) {
      if (own) {
        bonusFill(workerPent(cx), own, cx, WP_Y + 1.5, WP_I);
      }
    }
    else if (k === 3 && map.id === '14') { /* drawn above, on its person card */ }
    else if (k === 3 && (map.association_bonuses || {}).last_worker) conservationBonus(workerPent(cx), cx, WP_Y + 1.5, WP_I, (map.association_bonuses || {}).last_worker, null);
    else if (map.id === '11' && k === 2) {               // map 11 (Caves): the middle locked worker gives an action card upgrade, on its pentagon under the worker (the HD picture at its place in the track's pentagon, bonusart.js `upgradeAttrs`)
      workerPent(cx).append(svg('image', upgradeAttrs(cx, WP_Y, WP_H / 80)));
    }
    else if (map.id === 'T1') {                          // T1: the first and the second worker also give 1 reputation, on its pentagon under the worker
      const id = ICON_IDS.reputation, [w0, h0] = S.iconSizes[id] || [38, 38], h = WP_I, w = w0 * h / h0;
      const g = workerPent(cx);
      g.append(svg('image', { href: iconUrl(id), x: cx - w / 2, y: WP_Y + 1.5 - h / 2, width: w, height: h }));
      const t = svg('text', { x: cx, y: WP_Y + 1.5 + h * 0.2, class: 'cons-number rep-number', style: 'font-size:' + (h * 0.62).toFixed(1) + 'px' });
      t.textContent = '1';
      g.append(t);
    }
    if (!locked.has(k)) return;
    const w = 38 * workerScale(), h = w * 277 / 282;                     // BGA's worker meeple of the player's colour (a snowman in winter, bigger)
    const img = lbAdd('image', { href: workerUrl(seat), x: cx - w / 2, y: 61 - h / 2, width: w, height: h, class: 'lift' });
  });
  lockbox.append(svg('rect', { x: 14, y: 14, width: 148, height: 92, rx: 14, fill: 'transparent' }));      // hover area: the whole box

  const drawGroup = (list, top, height, rowY) => {
    add('rect', { x: 14, y: top, width: 148, height, rx: 14, fill: '#fff', stroke: '#222', 'stroke-width': 3 });
    list.forEach((sl, i) => {
      const y = rowY(i);
      if (map.id === 'T1' && sl.index === 0) {            // T1: the first (top) bonus space also unlocks "discard a card for +1 action strength once per turn": the blue strip of the printed board, as high as the space, its left end under the space (it is drawn first, the space covers it)
        const sg = add('g', {});
        sg.append(svg('image', { href: '/assets/t1_strength_strip.svg', x: 128.5, y: y - 32.5, width: 45.5, height: 65, preserveAspectRatio: 'none' }));
        sg.lastChild.textContent = 'Once per turn: discard a card from your hand for +1 action strength';
      }
      slotGlyph(s, sl, y);
      add('rect', { x: 20, y: y - 27, width: 52, height: 52, fill: 'none', 'pointer-events': 'none', 'data-bpos': sl.index, 'data-bpseat': seat });          // (where the cube sits, there or gone: the cube of a supported project flies from here, assoc-motion.js)
      const pick = FORK ? forkActs((a) => a.kind === 'choose_bonus' && a.player === seat && a.args.bonus === sl.index) : [];
      if (pick.length) {                                   // the fork: a bonus to unlock is chosen by clicking its slot
        const hit = add('rect', { x: 16, y: y - rowH / 2 + 1, width: 144, height: rowH - 2, rx: 12, class: 'bonuspick' });          // (the whole row of the space, cube and bonus; no mark, the chosen one shows on its button in the bar)
        hit.addEventListener('click', () => { if (!S.forkBusy) playFork(pick[0]); });          // (frees it at once, no Confirm: owner 2026-12-09)
      }
      if (!(used & (1 << sl.index))) {                     // the cube is still on the slot: its bonus has not been chosen yet
        const cx = 46, c = add('image', { href: pieceUrl('cubes', seatRawColor(seat)), x: cx - 26, y: y - 27, width: 52, height: 52, 'data-bcube': sl.index, 'data-bseat': seat, 'pointer-events': 'none' });          // (a click on the cube reaches the space's `bonuspick` under it)
      } else {                                             // the cube has left: a dashed footprint (40 px) with the number of the order it was taken in
        const nth = bonusOrder(seat, used).indexOf(sl.index) + 1;
        if (nth > 0) {
          const g = add('g', { class: 'bonusorder', 'pointer-events': 'none' });
          g.append(svg('rect', { x: 26, y: y - 20, width: 40, height: 40, rx: 7, fill: 'none', stroke: '#8f8a80', 'stroke-width': 3.5, 'stroke-dasharray': '6 4' }));
          const t = svg('text', { x: 46, y: y + 9.4, 'text-anchor': 'middle', fill: '#8f8a80', 'font-size': 26, 'font-weight': 400, 'font-family': "'Park Num', system-ui, sans-serif" });
          t.textContent = String(nth); g.append(t);
         
        }
      }
    });
  };
  drawGroup(groups[0], 118, height1, (i) => 118 + PAD + rowH / 2 + rowH * i);
  if (groups[0].length) add('image', { href: iconUrl('r1c1'), x: 144, y: 118 + height1 / 2 - 33, width: 40, height: 66 });
  drawGroup(groups[1], top2, height2, (i) => top2 + PAD + rowH / 2 + rowH * i);
  if (groups[1].length) add('image', { href: iconUrl('r8c9'), x: 148, y: top2 + PAD + rowH * 1.5 - 22, width: 38, height: 44 });
  if (ongoing.length) {
    drawGroup(ongoing, top3, ongoing.length * rowH + 2 * PAD, (i) => top3 + PAD + rowH / 2 + rowH * i);
    add('image', { href: iconUrl('ongoing'), x: 147.9, y: top3 + PAD + ongoing.length * rowH / 2 - 19.9, width: 38.2, height: 39.8 });
  }
  add('image', { href: iconUrl('r7c4'), x: 134, y: top2 - GAP / 2 - 28, width: 50, height: 56 });
  return s;
}

// the player's association board, drawn here in the layout of BGA's board (351 x 1776 units, 4 partner zoo slots over 3 university slots, bottom to top; BGA's own picture
// squeezed the universities, so only the handshakes and the worker badge are cut out of it): a box of 4 partner zoo slots, 34 units, a box of 3 university slots, 24 units of margin
const STRIP_H = 1776, STRIP_PITCH = (STRIP_H - 82) / 7, STRIP_BOX2 = 24 + 4 * STRIP_PITCH + 34;
export const STRIP = { partner: {}, university: {} };                    // y of the middle of the slots; x is always 175
for (let n = 1; n <= 4; n++) STRIP.partner[n] = 24 + (4 - n) * STRIP_PITCH + STRIP_PITCH / 2;
for (let n = 1; n <= 3; n++) STRIP.university[n] = STRIP_BOX2 + (3 - n) * STRIP_PITCH + STRIP_PITCH / 2;
export const SLOT_SIZE = { partner: [253, 198], university: [248, 175] };         // the silhouettes of the slots; a university has the proportions of its token (119 x 84)
const CONS_GROW = GROW.conservation;          // the shield on the strip's raster pentagons (the HD ones grow in bonusart.js `nudged`)
const UPGRADE_SETS = { '12': [1, 2], T1: [1, 2], '11': [1] };
const EFFECT_KIND = { upgrade: 'upgrade', extra_shift: 'extra-shift', conservation: 'conservation', binder: 'binder' };
// Where the zoo map's bonuses are: { slots: { partner: { n: kind }, university: { n: kind } }, sets: [{ n, kind }] } with kind `upgrade` / `extra-shift` / `conservation`. `slots` = a bonus on one space (the upgrade
// on the 2nd partner zoo and the 2nd university of most maps), `sets` = a bonus of the n-th partner zoo + university pair (a line joins the two). An Ark960 game draws them (`map.assoc`, from the engine's
// `PlayerState.ark960`); else the map's own: maps 12 and T1 have the upgrades on the first two pairs, map 11 the upgrade on the first pair, the Extra Shift on the second, 1 conservation on the third.
export function assocPlan(map) {
  if (map.assoc) {
    const a = map.assoc, one = (row) => Object.fromEntries(Object.entries(row || {}).map(([n, e]) => [+n, EFFECT_KIND[e]]));
    return { slots: { partner: one(a.partner), university: one(a.university) }, sets: Object.entries(a.sets || {}).map(([n, e]) => ({ n: +n, kind: EFFECT_KIND[e] })).sort((x, y) => x.n - y.n || x.kind.localeCompare(y.kind)) };
  }
  const sets = map.upgrade_sets || UPGRADE_SETS[map.id];
  if (!sets) return { slots: { partner: { 2: 'upgrade' }, university: { 2: 'upgrade' } }, sets: [] };
  const items = sets.map((n) => ({ n, kind: 'upgrade' }));
  if (map.id === '11') items.push({ n: 2, kind: 'extra-shift' }, { n: 3, kind: 'conservation' });
  return { slots: { partner: {}, university: {} }, sets: items };
}
export const stripUnits = (map) => (assocPlan(map).sets.length ? 507 : 351);          // the width of the strip's view box: 78 units on each side for the lines and bigger pentagons of the upgrade sets

// the look of the strip (the bonus pentagons have an ink edge and a hard shadow like the zoo panels)
const ST = { paper: '#ede5d3', grid: 'rgba(0,0,0,.07)', pink: '#dbadc8', blue: '#93d4e7', blue2: '#92d2e8', frame: '#000', frameW: 8, shadow: 0, plaque: ['#000', .20], dark: ['#000', .17], uni: ['#000', .30], hex: '#F2E23D', hexLine: '#17262B', hexW: 3.1, hexShadow: 3.2, hexSheen: 0 };
const BONUS_H = 129;                                                     // the height of the yellow pentagons of the worker / conservation bonuses
let stripCount = 0;                                                      // (pattern ids must be unique in the whole page: every zoo has its own strip)
export function associationStrip(p, map, seat) {
  const wide = stripUnits(map) === 507;
  const s = svg('svg', { class: 'strip', viewBox: (wide ? '-78 0 507 ' : '0 0 351 ') + STRIP_H, role: 'img', 'aria-label': 'Partner zoos and universities' });
  if (wide) s.style.cssText = 'overflow:visible;position:relative;z-index:3';        // the bonus pentagons on the set lines may reach past the left edge of the strip, above the board next to it
  const put = (tag, attrs) => { const e = svg(tag, attrs); s.append(e); return e; };
  const BGA = '/assets/association_player_board.webp';
  const W = S.winterTheme;                                                  // the Winter theme (winter.js, changelog 182): paper, colours, frost and snow of BGA's winter board; with it off every element below is the regular one
  if (W) put('image', { href: WINTER_STRIP_URL, x: -78, y: 0, width: 507, height: STRIP_H, preserveAspectRatio: 'none' });          // the Winter theme: BGA's winter player board, upscaled (changelog 194); it holds the paper, the boxes, the frames and the snowy slot silhouettes, no numbers; the same picture for the narrow strip (its view box shows x 0..351 of it)
  else {
  const grid = put('defs', {}), gridId = 'stripgrid' + (++stripCount);
  const pat = W ? winterStripPaper(gridId) : svg('pattern', { id: gridId, x: 24, y: 24, width: 48, height: 48, patternUnits: 'userSpaceOnUse' });
  if (!W) pat.append(svg('path', { d: 'M0 0H48M0 0V48', fill: 'none', stroke: ST.grid, 'stroke-width': 2 }));
  grid.append(pat);
  put('rect', { x: wide ? -78 : 0, y: 0, width: wide ? 507 : 351, height: STRIP_H, fill: W ? WINTER_STRIP.paper : ST.paper });
  put('rect', { x: wide ? -78 : 0, y: 0, width: wide ? 507 : 351, height: STRIP_H, fill: 'url(#' + gridId + ')' });
  put('rect', { x: 28, y: 24, width: 295, height: 2 * STRIP_PITCH, fill: W ? WINTER_STRIP.pink : ST.pink });            // partner zoos 3 and 4 (pink), 1 and 2 (blue), the universities (blue)
  put('rect', { x: 28, y: 24 + 2 * STRIP_PITCH, width: 295, height: 2 * STRIP_PITCH, fill: W ? WINTER_STRIP.blue : ST.blue });
  put('rect', { x: 28, y: STRIP_BOX2, width: 295, height: 3 * STRIP_PITCH, fill: W ? WINTER_STRIP.blue2 : ST.blue2 });
  if (W) winterStripFrost(s, gridId);
  const hs = svg('g', { id: 'strip-hs' + seat });                           // the handshake (vector) of a partner zoo slot: a plaque and the darker hands
  hs.append(svg('path', { d: HANDSHAKE.plaque, fill: ST.plaque[0], 'fill-opacity': W ? WINTER_STRIP.plaque : ST.plaque[1], 'fill-rule': 'evenodd' }), svg('path', { d: HANDSHAKE.dark, fill: ST.dark[0], 'fill-opacity': ST.dark[1], 'fill-rule': 'evenodd' }));
  grid.append(hs);
  for (let n = 1; n <= 4; n++) put('use', { href: '#strip-hs' + seat, transform: 'translate(' + (175 - HANDSHAKE.cx) + ' ' + (STRIP.partner[n] - HANDSHAKE.cy) + ')' });
  const uk = SLOT_SIZE.university[0] / 119;                               // the university slots: the silhouette of the token (vector)
  for (let n = 1; n <= 3; n++) put('path', { d: UNIVERSITY, transform: 'translate(' + (175 - (1 + 119 / 2) * uk) + ' ' + (STRIP.university[n] - (1 + 84 / 2) * uk) + ') scale(' + uk + ')', fill: ST.uni[0], 'fill-opacity': ST.uni[1] });
  if (W) winterStripSnow(s, gridId, [1, 2, 3, 4].map((n) => 'translate(' + (175 - HANDSHAKE.cx) + ' ' + (STRIP.partner[n] - HANDSHAKE.cy) + ')'), [1, 2, 3].map((n) => 'translate(' + (175 - (1 + 119 / 2) * uk) + ' ' + (STRIP.university[n] - (1 + 84 / 2) * uk) + ') scale(' + uk + ')'));
  if (ST.shadow) for (const [y, h] of [[24, 4 * STRIP_PITCH], [STRIP_BOX2, 3 * STRIP_PITCH]]) put('rect', { x: 28, y: y + ST.shadow, width: 295, height: h, rx: 26, fill: 'none', stroke: ST.frame, 'stroke-width': ST.frameW });
  put('rect', { x: 28, y: 24, width: 295, height: 4 * STRIP_PITCH, rx: 26, fill: 'none', stroke: ST.frame, 'stroke-width': ST.frameW });
  put('rect', { x: 28, y: STRIP_BOX2, width: 295, height: 3 * STRIP_PITCH, rx: 26, fill: 'none', stroke: ST.frame, 'stroke-width': ST.frameW });
  }
  // the badge on the border between the pink and the blue slots (a person card of level II), drawn as a vector at x 45 on the line between the two boxes
  const by = 24 + 2 * STRIP_PITCH, bg = svg('g', { class: 'stripbadge' });
  bg.append(svg('circle', { cx: 45, cy: by, r: 41, fill: '#fff' }), svg('circle', { cx: 45, cy: by, r: 36, fill: '#C466AC' }),
    svg('rect', { x: 24, y: by - 31, width: 42, height: 62, rx: 6, fill: '#fff', stroke: '#3B1034', 'stroke-width': 2.4 }),
    svg('path', { d: 'M24 ' + (by + 8) + 'H66V' + (by + 25) + 'a6 6 0 0 1-6 6H30a6 6 0 0 1-6-6Z', fill: '#9B1B83' }),
    svg('circle', { cx: 45, cy: by - 14, r: 8.4, fill: '#2B2427' }),
    svg('path', { d: 'M29 ' + (by + 8) + 'C29 ' + (by - 2) + ' 36 ' + (by - 3) + ' 41 ' + (by - 5) + 'H49C54 ' + (by - 3) + ' 61 ' + (by - 2) + ' 61 ' + (by + 8) + 'Z', fill: '#2B2427' }));
  const ii = svg('text', { x: 45, y: by + 24, 'text-anchor': 'middle', style: "font:400 19px 'Park Num',system-ui,sans-serif;fill:#F8EDCB" }); ii.textContent = 'II';
  bg.append(ii);
  bg.setAttribute('transform', 'translate(45 ' + by + ') scale(1.07) translate(-45 ' + -by + ')');          // (a touch bigger)
  s.append(bg);
  // the bonuses of the slots (worker, conservation points) sit on a yellow pentagon, the same shape as the placement bonuses of the zoo map
  const bonusHex = (cx, cy, tip, cls, fillIn, Hh) => {
    const H = Hh || BONUS_H, g = svg('g', { class: cls }), k = H / 115;
    const d = pentagon(cx, cy, H - ST.hexW * k, 9 * k);
    if (ST.hexShadow) g.append(svg('path', { d, transform: 'translate(0 ' + ST.hexShadow + ')', fill: ST.hexLine, stroke: ST.hexLine, 'stroke-width': ST.hexW * k, 'stroke-linejoin': 'round' }));
    g.append(svg('path', { d, fill: ST.hex, stroke: ST.hexLine, 'stroke-width': ST.hexW * k, 'stroke-linejoin': 'round' }));
    if (ST.hexSheen) g.append(svg('path', { d: pentagon(cx, cy, H * .72, 6 * k), fill: 'none', stroke: '#fff', 'stroke-opacity': ST.hexSheen, 'stroke-width': 2.4 * k, 'stroke-linejoin': 'round' }));
    s.append(g);
    fillIn(g, cx, cy + H * 0.0375, H * (cls === 'hirebonus' ? 0.6 : 0.62));
   
    return g;
  };
  // the upgrade and the Extra Shift: the pentagon of the 2 conservation track (ctrack.js `hdPentagonSvg`), so a bonus looks the same on the track, on the board and here
  const hdHex = (cx, cy, name, H, tip, cls) => {
    const g = svg('g', { class: cls }), t = hdPentagonSvg(name, H, cx, cy);
    g.append(t); s.append(g); return g;
  };
  const consInHex = (cx, cy, value, tip) => value && bonusHex(cx, cy, tip, 'consbonus', (g, x, y, h) => conservationBonus(g, x, y + 1, h * CONS_GROW, value, null));
  const bonuses = map.association_bonuses || {};            // conservation points of the 4th partner zoo and the 3rd university, shown on their (empty) slots
  const custom = map.custom_association;                    // a map made in the map editor: the bonus its maker put on each space, whatever it is
  if (custom) {
    custom.partner_zoos.forEach((bn, i) => bn && bonusHex(175, STRIP.partner[i + 1], 'Partner zoo ' + (i + 1) + ': ' + bonusTip(bn), 'consbonus', (g, x, y, h) => bonusFill(g, bn, x, y, h)));
    custom.universities.forEach((bn, i) => bn && bonusHex(175, STRIP.university[i + 1], 'University ' + (i + 1) + ': ' + bonusTip(bn), 'consbonus', (g, x, y, h) => bonusFill(g, bn, x, y, h)));
  } else {
    consInHex(175, STRIP.partner[4], bonuses.partner4, '4th partner zoo: ' + bonuses.partner4 + ' conservation');
    consInHex(175, STRIP.university[3], bonuses.university3, '3rd university: ' + bonuses.university3 + ' conservation');
    if (map.id === '12' && !map.assoc) {                                    // map 12 (AI): the 2nd university covers a binder (hides an action strength); an Ark960 game draws its place (the slots / sets below)
      const g = svg('g', { class: 'binderbonus' }); g.append(binderSvg(175, STRIP.university[2] + 16, 1.45)); s.append(g);
    }
  }
  const workerBonus = (cx, cy, tip, cls) => bonusHex(cx, cy, tip, cls, (g, x, y, h) => {
    const id = ICON_IDS['bonus:Worker'] || 'r5c13', [w0, h0] = S.iconSizes[id] || [h, h], w = w0 * h / h0;
    g.append(svg('image', { href: iconUrl(id), x: x - w / 2, y: y - h / 2, width: w, height: h }));
  });
  if (!custom) workerBonus(175, STRIP.partner[3], '3rd partner zoo: hire a worker', 'hirebonus');           // the 3rd partner zoo hires a worker on every map of the game
  // where the zoo map awards an action card upgrade: most maps on the 2nd partner zoo and the 2nd university; maps 12 and T1 on the first and the second *set*
  // (a partner zoo and a university), map 11 on the first set: a curved line joins the two slots of a set with the upgrade icon in its middle and an arrow from
  // each end pointing at it
  const putUpgrade = (cx, cy, h, tip) => {                                        // the action card upgrade sits on a yellow pentagon like the other bonuses
    hdHex(cx, cy, 'upgrade-card', h, tip, 'upgradebonus');
  };
  const plan = assocPlan(map);                                                    // (the map editor gives the sets itself; an Ark960 game draws the places)
  for (const kind of ['partner', 'university']) {
    for (const [n, what] of Object.entries(plan.slots[kind])) {
      const label = kind === 'partner' ? 'partner zoo' : 'university';
      if (what === 'binder') { const g = svg('g', { class: 'binderbonus' }); g.append(binderSvg(175, STRIP[kind][n] + 16, 1.45)); s.append(g); }
      else if (what === 'extra-shift') hdHex(175, STRIP[kind][n], 'bonus-extra-shift', BONUS_H, 'Extra Shift (' + n + 'nd ' + label + ')', 'extrashiftbonus');
      else putUpgrade(175, STRIP[kind][n], BONUS_H, 'Upgrade an action card (' + n + 'nd ' + label + ')');
    }
  }
  if (plan.sets.length) {
    let up = 0;                                                                  // (the first set of upgrades on the left margin, the second on the right)
    // map 11 (Caves): the second set (2 partner zoos + 2 universities) gives an Extra Shift (the Extra Shift tile), the third one 1 conservation. The sets overlap, so the lines cross once: the
    // third one bulges further out on the left
    const items = plan.sets.map((it) => (it.kind === 'upgrade' ? { ...it, side: up++ % 2 === 0 ? 1 : -1 } : it.kind === 'extra-shift' ? { ...it, side: -1 } : { ...it, side: 1, outer: true }));
    items.forEach(({ n, kind, side, outer }) => {
      const ex = side === 1 ? 15 : 351 - 15, cx = side === 1 ? (outer ? -80 : -50) : 351 + 50, PH = 118;          // the ends lie in the margin, clear of the frame of the zoo / university region (x 24 .. 327)
      const y1 = STRIP.partner[n], y2 = STRIP.university[n];
      const pt = (t) => [(1 - t) * (1 - t) * ex + 2 * (1 - t) * t * cx + t * t * ex, (1 - t) * (1 - t) * y1 + 2 * (1 - t) * t * ((y1 + y2) / 2) + t * t * y2];
      const col = SET_COLORS[n - 1], d = 'M' + ex + ' ' + y1 + ' Q' + cx + ' ' + (y1 + y2) / 2 + ' ' + ex + ' ' + y2;    // the colour is the number of the set
      s.append(svg('path', { d, fill: 'none', stroke: '#fff', 'stroke-opacity': .55, 'stroke-width': 13, 'stroke-linecap': 'round' }));     // light casing: lines stay apart where they cross
      s.append(svg('path', { d, fill: 'none', stroke: col, 'stroke-width': 10, 'stroke-linecap': 'round' }));
      for (const yy of [y1, y2]) s.append(svg('circle', { cx: ex, cy: yy, r: 8, fill: col }));
      const [mx, my] = pt(0.5);
      if (kind === 'conservation') bonusHex(mx, my, '1 conservation for the third set: a 3rd partner zoo and a 3rd university', 'consbonus', (g, x, y, h) => conservationBonus(g, x, y + 1, h * CONS_GROW, 1, null), PH);
      else if (kind === 'extra-shift') {                                                  // the Extra Shift tile of the icon sheet (its own pentagon), the one of the Worker hex of map 11
        hdHex(mx, my, 'bonus-extra-shift', PH, 'Extra Shift for the second set: a 2nd partner zoo and a 2nd university', 'extrashiftbonus');
      }
      else if (kind === 'binder') { const g = svg('g', { class: 'binderbonus' }); g.append(binderSvg(mx, my, PH / 76)); s.append(g); }          // (cover a binder for the second set; no pentagon: it is not a placement bonus)
      else putUpgrade(mx, my, PH, 'Upgrade an action card (set ' + n + ': a partner zoo and a university)');
    });
  }
  // the partner zoos and universities of the player; one that arrived gets a green frame, one that left stays as a ghost with a red frame
  // (the same fade as the cards)
  const drawToken = (kind, slot, type, cls) => {
    const y = STRIP[kind][slot];
    const id = ICON_IDS[kind === 'partner' ? type.replace('partner-', '') : type];
    if (!y || !id) return null;
    // the token moves from the association board to its slot: scaled so that its visible part (without the transparent edge of the picture) fills the slot
    const [w0, h0] = S.iconSizes[id] || [190, 152];
    const [bx, by, bw, bh] = kind === 'partner' ? [5, 4, 179, 142] : w0 === 121 ? [1, 1, 119, 84] : [7, 6, 119, 84];       // (the category universities and the generic one are 121 px wide pictures, the others 137)       // the drawn part of the picture (no transparent edge / shadow)
    const [slotW, slotH] = SLOT_SIZE[kind];
    const kx = slotW / bw, ky = kx;                                                 // (the slots have the proportions of their tokens: nothing is stretched)
    const w = w0 * kx, h = h0 * ky;
    const g = svg('g', { ...(cls ? { class: cls } : {}), ...(cls === 'tok-gone' ? {} : { 'data-assoc-token': kind + '_' + slot }) });
    g.append(svg('rect', { x: 175 - slotW / 2, y: y - slotH / 2, width: slotW, height: slotH, fill: 'none', 'pointer-events': 'none', 'data-assoc-slot': kind + '_' + slot, 'data-assoc-seat': seat }));          // (the visible part of the slot: where assoc-motion.js lands a partner zoo / university)
    const img = svg('image', { href: iconUrl(id), x: 175 - (bx + bw / 2) * kx, y: y - (by + bh / 2) * ky, width: w, height: h, preserveAspectRatio: 'none' });
    g.append(img);
    if (cls) g.append(svg('rect', { x: 175 - slotW / 2 - 4, y: y - slotH / 2 - 4, width: slotW + 8, height: slotH + 8, rx: 14, class: 'frame' }));
    return g;
  };
  const toks = p.tokens.filter((t) => /^(partner|university)_\d$/.test(t.location));
  if (SANDBOX) for (const [kind, n] of [['partner', 4], ['university', 3]]) for (let k = 1; k <= n; k++) {          // (the sandbox: a click on a free space adds a partner zoo / university, sandbox-edit.js)
    const [w, h] = SLOT_SIZE[kind];
    if (!toks.some((t) => t.location === kind + '_' + k)) s.append(svg('rect', { x: 175 - w / 2, y: STRIP[kind][k] - h / 2, width: w, height: h, rx: 20, class: 'sbfree', 'data-sbfree': kind }));
  }
  const keyOf = (t) => t.location + '|' + t.type;
  const z = zoneNew(seat + ':association', toks.map(keyOf));
  for (const t of toks) {
    const [kind, slot] = t.location.split('_');
    const g = drawToken(kind, slot, t.type, z.isNew(keyOf(t)) ? 'tok-new' : '');
    if (!g) continue;
    const cat = kind === 'university' && t.type.startsWith('fac-science-') ? t.type.slice(12) : '';
    const ucard = cat && UNI_CATS[cat] && p.uni_cards && p.uni_cards[cat];
    if (ucard) { g.classList.add('uni-hover'); bindUniCard(g, g.querySelector('image'), cat, ucard); }          // (hovering shows the card this university gave)
    s.append(g);
  }
  for (const gone of z.gone) {
    const [loc, type] = gone.key.split('|');
    const [kind, slot] = loc.split('_');
    const g = drawToken(kind, slot, type, 'tok-gone');
    if (!g) continue;
    g.addEventListener('animationend', () => g.remove());
    s.append(g);
  }
  return s;
}

