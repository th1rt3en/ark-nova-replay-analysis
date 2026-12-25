// [module] The map choice at the start of a game as a lightbox (owner 2026-12-24): a wall of the maps on offer, edge to edge, each with its number and name; a click chooses one, Confirm starts.
// The magnifier of a map shows the whole board, big in the middle, while the pointer is on it (a tap on a touch screen). Used by a live game whose players choose their maps (fork.js) and by the
// sandbox (sandbox.js), there also for another map in the middle of the game: then it can be left without a change (`onClose`: Esc or a click beside it). The move bar only says who must choose (`mapMust`). Only this player's own choice is ever drawn: the other player's is not sent before both have chosen
// (live/projection.py). Look: parkposter.css `.mapbox`.
import { el, seatText } from './util.js';
import { S } from './state.js';
import { byMap } from './maporder.js';
import { mapImageUrl } from './winter.js';
import { pickView } from './main.js';
import { renderZoo } from './zoo.js';

const GAP = 4, RATIO = 800 / 1300;                                          // (the space between two maps; the height of a whole board per width)
const GLASS = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.8"/><path d="M15.7 15.7L21 21"/></svg>';
let box = null, now = null, zoomed = null, fxTimer = 0;                     // `now`: what the lightbox shows, see `mapLightbox`

// "<player> must choose a map" for the move bar (never a line of the log)
export function mapMust(seat) {
  const who = el('span', 'who', S.replay.players[seat] ? S.replay.players[seat].name : 'a player');
  who.style.color = seatText(seat);
  return [who, el('b', '', ' must choose a map')];
}

export function closeMapLightbox() { if (!box) return; box.remove(); box = null; now = null; zoomed = null; clearTimeout(fxTimer); }

// o = { seat, maps: [{ id, name, image }], chosen: id | null, view: id -> the map view or a promise of it, onPick(id), onConfirm(), onClose() (only when no map has to be chosen), busy, error }
export function mapLightbox(given) {
  const o = { ...given, maps: byMap(given.maps) };
  const same = box && now && now.maps.map((m) => m.id).join() === o.maps.map((m) => m.id).join();
  now = o;
  if (!same) build();
  for (const cell of box.querySelectorAll('.mwtile')) { const on = cell.dataset.map === o.chosen; cell.classList.toggle('on', on); cell.setAttribute('aria-pressed', String(on)); }
  box.querySelector('.mwall').classList.toggle('has', !!o.chosen);
  box.querySelector('.mwgo').disabled = !o.chosen || !!o.busy;
  const note = box.querySelector('.mwnote'); note.textContent = o.error || ''; note.hidden = !o.error;
}

function build() {
  closeKeep();
  box = el('div', 'draftbox mapbox lbopen'); box.id = 'mapbox'; box.tabIndex = -1;
  box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', 'Choose your map');
  const pop = el('div', 'mwpop'), wall = el('div', 'mwall'), go = el('button', 'mwgo', 'Confirm'), note = el('div', 'mwnote');
  for (const m of now.maps) {
    const cell = el('div', 'mwcell'), tile = el('button', 'mwtile'), pic = el('span', 'mwpic'), cap = el('span', 'mwcap'), glass = el('button', 'mwzoom');
    tile.type = glass.type = 'button'; tile.dataset.map = glass.dataset.zoom = m.id;
    pic.style.backgroundImage = 'url("' + mapImageUrl(m.image) + '")';
    cap.append(el('span', 'mwnum', m.id), el('span', 'mwname', m.name));
    tile.append(pic, cap); glass.innerHTML = GLASS; glass.setAttribute('aria-label', 'Show map ' + m.id);
    tile.onclick = () => { unzoom(); if (!now.busy) now.onPick(m.id); };
    glass.onpointerenter = (e) => { if (e.pointerType === 'mouse') zoom(m.id, glass); };
    glass.onpointerleave = (e) => { if (e.pointerType === 'mouse') unzoom(); };
    glass.onclick = (e) => { if (e.pointerType && e.pointerType !== 'mouse') { if (zoomed && zoomed.id === m.id) unzoom(); else zoom(m.id, glass); } };
    glass.onfocus = () => { if (glass.matches(':focus-visible')) zoom(m.id, glass); };
    glass.onblur = unzoom;
    cell.append(tile, glass); wall.append(cell);
  }
  go.type = 'button'; go.onclick = () => { unzoom(); now.onConfirm(); };
  note.setAttribute('role', 'alert');
  pop.append(el('div', 'mwrib', 'Choose your map'), wall, note, go);
  box.onpointerdown = (e) => { if (e.target === box && now.onClose && !now.busy) now.onClose(); };
  box.append(pop); document.body.append(box);
  fit();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);          // (the names are measured: again with the real fonts)
  box.focus({ preventScroll: true });
  fxTimer = setTimeout(() => { if (box) box.classList.remove('lbopen'); }, 1700);          // (the dim and the wall fade in once, parkposter.css)
}
function closeKeep() { const o = now; closeMapLightbox(); now = o; }

// as many columns as make the maps biggest in this window; the names as big as the longest one allows, the same for all
function fit() {
  if (!box) return;
  const n = now.maps.length, wall = box.querySelector('.mwall'), W = box.clientWidth - 40, H = box.clientHeight - 210, q = n > 15 ? .66 : .8, cap = n < 3 ? 600 : 270;
  let cols = 1, w = 0;
  for (let c = n === 8 ? 4 : Math.min(2, n); c <= Math.min(n, 9); c++) {
    const rows = Math.ceil(n / c), t = Math.min(cap, (W - (c - 1) * GAP) / c, (H - (rows - 1) * GAP) / rows / q);
    if (t > w + .5) { cols = c; w = t; }
  }
  if (w < 150) { cols = Math.max(1, Math.min(n, Math.floor((W + GAP) / (150 + GAP)))); w = Math.min(cap, (W - (cols - 1) * GAP) / cols); }          // (a small window: the wall scrolls)
  wall.style.setProperty('--c', cols); wall.style.setProperty('--tw', Math.floor(w) + 'px'); wall.style.setProperty('--th', Math.floor(w * q) + 'px'); wall.style.maxHeight = Math.max(160, H + 12) + 'px';
  let size = 20;
  const names = [...wall.querySelectorAll('.mwname')], wide = () => names.some((e) => e.offsetLeft + e.offsetWidth > e.parentNode.offsetWidth - 9);
  wall.style.setProperty('--fs', size + 'px');
  while (size > 10 && wide()) { size -= .5; wall.style.setProperty('--fs', size + 'px'); }
}
// (over a running game the keys belong to the lightbox: no Undo, no step to another move behind it)
window.addEventListener('keydown', (e) => {
  if (!box || !now || !now.onClose) return;
  if (e.key === 'Escape' && !now.busy) { e.preventDefault(); now.onClose(); }
  if (e.key !== 'F11') e.stopImmediatePropagation();          // (what the browser does with a key stays: Tab, Enter, Space, F5)
}, true);
window.addEventListener('resize', () => { unzoom(); if (box) requestAnimationFrame(fit); });

function unzoom() { if (!zoomed) return; zoomed.glass.classList.remove('up'); if (zoomed.node) zoomed.node.remove(); zoomed = null; }
async function zoom(id, glass) {
  if (zoomed && zoomed.id === id) return;
  unzoom();
  const mine = zoomed = { id, glass, node: null };
  glass.classList.add('up');
  let view = null;
  try { view = await now.view(id); } catch (e) { /* no view: nothing to show */ }
  if (!view || zoomed !== mine || !box) return;
  const node = el('div', 'mwbig'), W = box.clientWidth, H = box.clientHeight, w = Math.min(1300, W - 24, (H - 40) / RATIO);
  node.style.width = Math.floor(w) + 'px';
  node.append(board(view));
  mine.node = node; box.append(node);
}
// the board of a map as the table draws it for this player, with nothing on it yet (in the middle of a game too: the buildings do not come along to another map)
function board(view) {
  const real = S.replay.maps, seat = now.seat, st = { ...S.replay.steps[S.step].state, conservation_options: {}, projects_in_play: [], base_projects: [] };
  S.replay.maps = [null, null]; S.replay.maps[seat] = pickView(view);
  st.players = st.players.map((p, i) => (i === seat && p ? { ...p, map_id: view.id || p.map_id, buildings: [], stored: [] } : p));
  try { return renderZoo(st, seat); } finally { S.replay.maps = real; }
}
