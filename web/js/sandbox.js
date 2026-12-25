// [module] The sandbox (the Reconstruction's board), rebuilt 2026-12-22: one player alone, everything on the table can be changed on the board itself. This module: the edits sent to the
// server, the map choice before the board, saving; the clicks, the drags and the trash are in sandbox-edit.js, the pickers in sandbox-pick.js.
import { $, el, seatText } from './util.js';
import { S } from './state.js';
import { render } from './main.js';
import { commitSteps, renderForkMoves, takeBack } from './fork.js';
import { buildMoveList } from './playback.js';
import { closeMapLightbox, mapLightbox, mapMust } from './maplightbox.js';
import { byMap } from './maporder.js';

export const ME = 0;                                                         // (the engine has a second, empty seat: it never plays and is never shown)
export const sbMeta = () => (S.replay.steps[S.step] && S.replay.steps[S.step].sandbox) || S.replay.sandbox;
// an edit changes the newest position only (an older step of the log is looked at, like in a fork)
export const sbCanEdit = () => !!S.replay && !S.replay.setup && !S.forkBusy && S.step === S.replay.steps.length - 1;

export async function sbEdit(op, args = {}, fly = false) {          // (fly: the normal flights and sounds of the cards that moved)
  if (!sbCanEdit()) return false;
  S.forkBusy = true;
  try {
    const res = await fetch('/api/sandbox/edit', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ state: S.replay.steps[S.step].engine_state, meta: sbMeta(), op, args }) });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.message || 'that could not be changed');
    S.sbQuiet = !fly && !body.steps.some((s) => s.sub_steps);          // (a wave is shown line by line)                                                        // (the edit is on the board at once: no walk through the lines, no flights)
    commitSteps(body.steps);
    return true;
  } catch (err) {
    S.forkBusy = false;
    renderForkMoves(err.message);
    render();
    return false;
  } finally { S.sbQuiet = false; }
}
// where every building may go by the rules (replay/sandbox.py `places`): { type: [[x, y, rotation], ...] }, null when the server does not answer; `move` = the id of one that is dragged: only its places
export async function sbPlaces(move) {
  try {
    const res = await fetch('/api/sandbox/places', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ state: S.replay.steps[S.step].engine_state, meta: sbMeta(), move }) });
    if (res.ok) return (await res.json()).places;
  } catch (e) { /* no answer */ }
  renderForkMoves('the places on the map could not be loaded');
  return null;
}
// Undo: the last move or edit, also back over the end of a turn
const before = () => { let i = S.replay.steps.length - 2; while (i >= 0 && S.replay.steps[i].sub) i--; return i; };
export const sbCanUndo = () => !!S.replay && !S.replay.setup && before() >= 0;
export function sbUndo() { if (sbCanUndo() && !S.forkBusy) takeBack(before()); }

// Reset: a new sandbox on the same map with the same settings (asked first: Undo does not reach behind it)
const freshGame = async (maps) => {
  const res = await fetch('/api/sandbox/new', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ marine_worlds: S.replay.marine_worlds, peaceful: S.replay.peaceful, promo_cards: !!S.replay.promo_cards, map_options: S.replay.map_options || {}, maps }) });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.message);
  sessionStorage.setItem('sandboxGame', JSON.stringify(body));
  location.reload();
};
export const sbReset = () => freshGame([S.replay.maps[ME].id]);

// F5 keeps the board: the newest position is stored in the tab
export function sbSave() {
  if (!S.replay || S.replay.setup) return;
  sbSyncMap(S.replay.steps[S.replay.steps.length - 1].state);
  const { steps, sandbox, ...rest } = S.replay, last = steps[steps.length - 1];
  if (!last || !last.engine_state) return;
  const { index, subNext, ...step } = last;
  try { sessionStorage.setItem('sandboxGame', JSON.stringify({ ...rest, steps: [step], sandbox: last.sandbox })); } catch (e) { /* the storage is full: the board of the last save stays */ }
}

// ---- another map in the middle of the game: the map of a step is `map_id` of its player, so Undo and the log show the right one ------------------------------------------
export function sbSyncMap(st) {
  if (S.placement && S.placement.sb && S.placement.sb.step !== S.step) S.placement = null;          // (a building being placed belongs to the step it was begun on)
  if (S.replay.setup || !st || !st.players) return;
  const id = st.players[ME].map_id, views = S.replay.map_views || (S.replay.map_views = { [id]: S.replay.maps[ME] });
  if (views[id]) S.replay.maps[ME] = views[id];
}
export async function sbMaps() {                                             // the maps on offer: the ones of the options the sandbox was started with
  const mo = S.replay.map_options || {};
  const r = await fetch('/api/sandbox/maps?marine_worlds=' + !!S.replay.marine_worlds + '&bdw=' + !!mo.bdw + '&pack1=' + !!mo.pack1 + '&pack2=' + !!mo.pack2 + '&alt=' + (mo.alt || 'off'));
  return r.ok ? byMap((await r.json()).maps) : [];
}
// the same lightbox as at the start with the map in play chosen; the board changes with Confirm. Confirm without another map, Esc or a click beside it: nothing changes
let changing = null;                                                         // { id, busy, error } while it is open
export const sbChanging = () => !!changing;
export async function sbChangeMap() {
  if (!S.sbMapList || !S.sbMapList.length) S.sbMapList = await sbMaps().catch(() => []);
  if (!S.sbMapList.length || !sbCanEdit()) return;
  const was = S.replay.steps[S.step].state.players[ME].map_id;
  const leave = () => { changing = null; closeMapLightbox(); };
  const show = (more) => { changing = { ...changing, ...more }; mapLightbox({
    seat: ME, maps: wallMaps(), chosen: changing.id, busy: changing.busy, error: changing.error, view: viewOf, onClose: leave,
    onPick: (id) => show({ id, error: '' }),
    onConfirm: async () => {
      const id = changing.id;
      if (id === was) { leave(); return; }
      show({ busy: true, error: '' });
      const view = await viewOf(id).catch(() => null);
      if (!view) { show({ busy: false, error: 'The map could not be opened.' }); return; }
      S.replay.map_views[id] = view;
      await sbEdit('set_map', { map: id });                                  // (refused: the bar says why)
      leave();
    },
  }); };
  show({ id: was, busy: false, error: '' });
}

// ---- the map, chosen before the board opens, in the lightbox of maplightbox.js: a click shows it on the player board too, Confirm starts ------------
const mapViews = {};
let setupBusy = false, setupError = '';
async function viewOf(id) {
  if (!mapViews[id]) {
    const res = await fetch('/api/sandbox/map/' + encodeURIComponent(id));
    if (!res.ok) return null;
    mapViews[id] = await res.json();
  }
  return mapViews[id];
}
const wallMaps = () => S.sbMapList.map((m) => ({ id: m.id, name: m.name, image: '/maps/map-' + (m.id === '6a' ? '6' : m.id) + '.jpg' }));          // (6a: the same board as 6, PICTURE_OF in replay/view.py)
async function showMap(id) {
  S.replay.setup.map = id;                                                  // (marked at once; the board under the lightbox follows when it is here)
  render();
  const view = await viewOf(id);
  if (!view || !S.replay.setup || S.replay.setup.map !== id) return;
  S.replay.maps[ME] = view;
  render();
}
const button = (text, onclick, cls) => { const b = el('button', 'forkmove ' + (cls || ''), text); b.type = 'button'; b.onclick = onclick; return b; };
async function startOn(id) {
  setupBusy = true; setupError = ''; render();
  try { await freshGame([id]); } catch (err) { setupBusy = false; setupError = 'The board could not be opened. ' + (err.message || ''); render(); }
}
export function sbSetupBar(bar) {
  const set = S.replay.setup;
  bar.hidden = false;
  bar.replaceChildren(...mapMust(ME));
  if (!S.sbMapList) {
    S.sbMapList = [];
    sbMaps().then((maps) => { S.sbMapList = maps; if (S.replay.setup) render(); });
  }
  if (!S.sbMapList.length) return;
  mapLightbox({
    seat: ME, chosen: set.map, busy: setupBusy, error: setupError,
    maps: wallMaps(),
    view: viewOf, onPick: showMap, onConfirm: () => { if (set.map && !setupBusy) startOn(set.map); },
  });
}

// No action is begun while the display has an empty folder (`replenish` of the step, replay/sandbox.py `must_replenish`): the bar offers to fill it instead of the action cards
export function sbReplenishBar(bar) {
  const b = button('Replenish the display', () => { b.disabled = true; sbEdit('replenish', {}, true); }, 'forkconfirm');
  b.disabled = !!S.forkBusy;
  bar.hidden = false;
  bar.replaceChildren(el('b', '', 'The display must be full:'), b);
}

// A building of the "+" or one that was picked up (sandbox-edit.js `newBuilding`, `pickUp`) is being placed on the map: what it is, and Cancel; the ✓ on the map places it
export function sbPlaceBar(bar) {
  const w = el('span', 'who', S.replay.players[ME].name), cancel = button('Cancel', () => { S.placement = null; render(); }, 'passbtn skipcancel');
  w.style.color = seatText(ME); cancel.disabled = !!S.forkBusy;
  bar.hidden = false;
  bar.replaceChildren(w, el('b', '', ' may ' + S.placement.sb.what), cancel);
}

export function initSandbox() {
  document.title = 'Reconstruction - Park Nova';
  document.body.classList.add('forkpage');
  const box = $('forkinfo');
  box.replaceChildren(); box.hidden = true;
  S.pov = ME; S.orient = ME; S.zooTab = ME;
  if (!S.dockSel || S.dockSel.seat !== ME) S.dockSel = { seat: ME, kind: 'hand' };
  if (S.replay.setup) {
    document.body.classList.add('sbsetup');
    S.replay.setup.map = null;
    S.replay.steps[0].label = '';                                          // (choosing the map is no line of the log)
    buildMoveList();
    return;
  }
  S.replay.sandbox = S.replay.sandbox || S.replay.steps[0].sandbox;
}
