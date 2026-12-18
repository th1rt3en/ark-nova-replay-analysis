// [module] Conservation project panel: project cards, worker / owner markers, blocked cubes.
import { el, seatRawColor, svg } from './util.js';
import { S } from './state.js';
import { bindPreview, info, largeOf, zoneNew } from './cards.js';
import { iconUrl, pieceImage } from './icons.js';
import { unusedColor } from './association.js';
import { winterStripUrl } from './winter.js';


// support tokens of both players on a conservation project card: [{seat, slot}]
function projectTokens(st, key) {
  const out = [];
  const re = new RegExp('^' + key + '_.*_(\\d+)$');
  st.players.forEach((p, seat) => p.tokens.forEach((t) => {
    const m = re.exec(t.location);
    if (m) out.push({ seat, slot: +m[1] });
  }));
  return out;
}
// a beige panel with a shield icon and `count` slots, like BGA's project holders; the cards in `keys` go left to right
// a cube (colour nobody plays) over one of the three slots of a base project card; in a 2 player game card k has its slot k covered: left, middle, right
const SLOT_X = [0.375, 0.625, 0.875];       // (a cube on a card of the track areas / when a strip has no entry in cubes.json: the middle of the three slots of a strip)
const STRIP_CUBES = await fetch('/project_strips/cubes.json').then((r) => r.json()).catch(() => ({}));       // {key: [[x, y, width], ...]}: where the cube of each slot of a project strip goes (fractions of the strip; made by scripts/build_cards.py, the slots are centred and enlarged)
const stripOf = (c) => (c.image && c.image.startsWith('/cards/') ? winterStripUrl(c.image.replace('/cards/', '/project_strips/')) : '');       // (the Winter theme's turquoise copy, winter.js)
export function blockedCube(i, colour, spot, kind = 'cubes') {            // colour: a cube of a player who supports the project at slot i; spot: [x, y, width] on a project strip; kind 'cylinders' for the tracks
  const c = colour || unusedColor();
  const g = svg('svg', { class: 'blockcube', viewBox: '-24 -24 48 48' });
  g.style.left = ((spot ? spot[0] : SLOT_X[i]) * 100) + '%';
  if (spot) { g.style.top = (spot[1] * 100) + '%'; g.style.width = (spot[2] * 100) + '%'; }
  g.append(pieceImage(kind, c, 48));
  return g;
}

// The slot choice of a conservation project (fork.js, `S.slotPick` = {key, slots, pick}): the free slots of the project's strip can be clicked like BGA's card, a box over each
// slot (invisible; it reaches from halfway to the slot symbol before to halfway to the one after, the cube's spots of cubes.json). `line`: one strip; without it every strip on the page.
export const SLOT_NAMES = ['First slot', 'Second slot', 'Third slot'];          // (BGA's words, also on the buttons of the bar)
const baseKey = (k) => String(k || '').split('_')[0];
function addSlotTargets(line) {
  const sp = S.slotPick;
  if (!sp || baseKey(line.dataset.key) !== baseKey(sp.key)) return;
  const spots = STRIP_CUBES[line.dataset.key] || STRIP_CUBES[baseKey(line.dataset.key)] || SLOT_X.map((x) => [x, 0.44, 0.15]);
  const gap = spots.length > 1 ? spots[1][0] - spots[0][0] : 0.22;
  for (const i of sp.slots) {
    const s = spots[i];
    if (!s) continue;
    const hit = el('div', 'slotpick');
    const l = i === 0 ? s[0] - gap / 2 : (spots[i - 1][0] + s[0]) / 2;                // (the boxes meet halfway between two slot symbols, never overlap; the last one ends with the strip)
    const r = i === spots.length - 1 ? Math.min(1, s[0] + gap / 2) : (s[0] + spots[i + 1][0]) / 2;
    hit.style.left = (l * 100) + '%'; hit.style.width = ((r - l) * 100) + '%';
    hit.addEventListener('click', (e) => { e.stopPropagation(); sp.pick(i); });
    line.append(hit);
  }
}
export function slotTargets(line = null) {
  if (line) { addSlotTargets(line); return; }
  for (const x of document.querySelectorAll('.projstrip .slotpick')) x.remove();
  for (const l of document.querySelectorAll('.projstrip')) addSlotTargets(l);
}

export function projectPanel(st, keys, count, iconName, title, blocked) {
  const panel = el('div', 'projpanel' + (count < 3 ? ' pair' : ''));
  const icon = el('img', 'icon projicon');
  icon.src = iconUrl(S.iconNames[iconName] || ''); icon.alt = title; icon.height = 44;
  panel.append(icon);
  const zn = zoneNew('projects:' + iconName, keys), isNew = zn.isNew;
  for (let i = 0; i < count; i++) {
    const slot = el('div', 'projslot' + (keys[i] ? '' : ' projempty'));
    if (keys[i]) {
      const wrap = el('div', 'withtokens');
      const pc = info(keys[i]);
      const line = el('div', 'projline projstrip' + (isNew(keys[i]) ? ' card-new' : ''));       // like BGA: the dark green part with the icon(s) of the project left, the light green part with its three slots right; the green base is CSS, the icons and slots are the picture
      line.dataset.key = keys[i];          // (card-motion.js flips the played card into this strip)
      if (stripOf(pc)) {
        const art = el('img', 'projstripart'); art.src = stripOf(pc); art.alt = pc.name;
        line.append(art);
        bindPreview(line, () => largeOf(pc));         // (the whole card)
      }
      const spots = STRIP_CUBES[keys[i]] || [];
      if (blocked) line.append(blockedCube(i, undefined, spots[i]));
      for (const t of projectTokens(st, keys[i])) {         // a supporter's cube blocks its slot
        const cube = blockedCube(t.slot, seatRawColor(t.seat), spots[t.slot]);
        cube.dataset.pkey = keys[i].slice(0, keys[i].indexOf('_') < 0 ? undefined : keys[i].indexOf('_')); cube.dataset.pseat = String(t.seat); cube.dataset.pslot = String(t.slot);          // (assoc-motion.js: the cube glides to its slot)
        line.append(cube);
      }
      slotTargets(line);
      wrap.append(line);
      slot.append(wrap);
    }
    panel.append(slot);
  }
  return panel;
}

// the player whose Mark cube is on this display card (a token located on `A###_Name`), or -1
export function markOwner(st, key) {
  return st.players.findIndex((p) => p.tokens.some((t) => t.type === 'token' && t.location.slice(0, 5) === key + '_'));
}
export function markCube(seat) {
  const g = svg('svg', { class: 'markcube', viewBox: '-24 -24 48 48' });
  g.append(pieceImage('cubes', seatRawColor(seat), 48));
  return g;
}
