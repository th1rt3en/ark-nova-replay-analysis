// [module] The sandbox's board is edited where the things lie (2026-12-22). Clicks: a number of the info box, a worker, an action card, a bonus, a base project, a free space of a partner zoo /
// university, a "+". Drags: cards of the hand and the display, played cards, buildings, the cubes on the two tracks, the action cards (both views), partner zoos / universities; what is dropped on
// the trash leaves the table, what is dragged from the deck beside it is a random card (owner 2026-12-24; the "+" chooses one). One listener on the document reads what is under the pointer, so nothing has to be wired again when the boards are drawn anew; `sandboxDraw` / `sandboxDock` add the
// few buttons a normal board does not have. A new building is placed like a bought one (S.placement, `newBuilding`); one that is dragged is picked up and placed the same way (`pickUp`).
import { $, el } from './util.js';
import { S } from './state.js';
import { render } from './main.js';
import { curState } from './pov.js';
import { hidePreview } from './cards.js';
import { ICON_IDS, iconUrl } from './icons.js';
import { TRACK_X } from './shared.js';
import { grabAnchor, hexAt, onMapCells, spriteOf } from './board.js';
import { encUrl } from './winter.js';
import { ME, sbCanEdit, sbCanUndo, sbChangeMap, sbEdit, sbMeta, sbPlaces, sbReset, sbUndo } from './sandbox.js';
import { askSure, buildingName, closePop, openPop, pickBonus, pickBuilding, pickCard, pickProject } from './sandbox-pick.js';

const zoom = () => (S.scaled && S.scale ? S.scale : 1);
const me = () => curState().players[ME];
const plus = (cls, label, fn) => {
  const b = el('button', 'sbplus ' + cls); b.type = 'button'; b.setAttribute('aria-label', label);
  b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v16M4 12h16"/></svg>';
  b.onclick = (e) => { e.stopPropagation(); if (sbCanEdit()) fn(b); };
  return b;
};

// ---- what the board gets on top ------------------------------------------------------------------------------------------------------------------------------
const FIELDS = ['money', 'x_tokens', 'reputation', 'appeal', 'conservation'];
export function sandboxDraw(st) {
  const on = sbCanEdit();
  document.body.classList.toggle('sbedit', on);
  const undo = $('sbundo'); if (undo) undo.disabled = !sbCanUndo();
  for (const id of ['sbdeck', 'sbpile']) if ($(id)) $(id).disabled = S.step !== S.replay.steps.length - 1;          // (an older step is only looked at)
  if (S.replay.setup) return;
  document.querySelectorAll('.side .pp .ppres > .rt').forEach((t, i) => { t.dataset.sbfield = FIELDS[i]; });
  document.querySelectorAll('.projpanel').forEach((p, i, all) => { if (i === all.length - 1) p.querySelectorAll('.projslot').forEach((s, n) => { s.dataset.sbproject = n; }); });
  document.querySelectorAll('.displaycol .folder').forEach((f, i) => {
    f.dataset.sbslot = i;
    if (!f.querySelector('.card') && !(st.display || [])[i]) f.append(plus('infolder', 'Choose a card', async () => {
      const now = curState(), card = await pickCard('Display', [...loose(now, true), ...now.players[ME].hand]);
      if (card) sbEdit('display_add', { index: i, card }, true);
    }));
  });
  // the places of bonuses that were taken
  const meta = sbMeta();
  for (const [th, bs] of Object.entries(meta.initial)) bs.forEach((b, slot) => {
    if (document.querySelector('.ctbonus[data-ctopt="' + th + '"][data-ctslot="' + slot + '"]')) return;
    const host = document.querySelector(th === '99' ? '.reptrackwrap' : '.ctrackwrap'); if (!host) return;
    const p = plus('ontrack' + (th === '99' ? ' rep16' : ''), 'Add a bonus', () => bonusChoice(th, slot, null));
    p.style.left = TRACK_X.bonus(th, slot) * 100 + '%';
    host.append(p);
  });
  // a card straight into the zoo: the last row of the box of its kind
  const mine = (k) => (c) => c[0] === k, ca = st.current_action;
  document.querySelectorAll('.cardsbox .pkind').forEach((box, i) => {
    if (box.querySelector('.inzoo')) return;
    const zone = i ? 'sponsors' : 'animals', title = i ? 'Sponsors' : 'Animals';
    const b = plus('inzoo', 'Add to ' + title, async () => {
      const now = curState(), k = await pickCard(title, [...loose(now, true), ...now.players[ME].hand].filter(mine(i ? 'S' : 'A')));
      if (k) sbEdit('add_played', { zone, card: k }, true);
    });
    b.disabled = !!i && (!st.prompt || st.prompt.player !== ME || (!!ca && (ca.type === 'break' || ca.seat !== ME)));          // (a sponsor's effects need a moment of the player's own: replay/sandbox.py `_add_played`)
    box.append(b);
  });
  const tab = document.querySelector('.zoo .zootab-switch'), pile = $('sbpile');          // (no other board to switch to)
  if (tab) tab.remove();
  if (pile && !pile.children.length) pile.append(...['size-3', 'pavilion', 'kiosk'].map((type) => { const i = el('img'); i.src = encUrl(spriteOf({ type })); i.alt = ''; i.draggable = false; return i; }));
  const badge = document.querySelector('.zoo h2 .mapbadge');
  if (badge) {
    const b = el('button', 'sbmapchange'); b.type = 'button'; b.setAttribute('aria-label', 'Change the map');
    b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8,10V13H14V18H8V21L2,15.5L8,10M22,8.5L16,3V6H10V11H16V14L22,8.5Z"/></svg>';          // (Material Design Icons "swap-horizontal-bold")
    b.disabled = !on || !!st.current_action || !st.prompt || st.prompt.kind !== 'choose_action_card';          // (between two actions)
    b.onclick = () => { closePop(); hidePreview(); sbChangeMap(); };
    badge.after(b);
  }
}
// the "+" of the hand and of the endgame cards, next to the buttons of the hand (dock.js)
export function sandboxDock(dock) {
  if ($('sbdeck')) { $('sbdeck').classList.toggle('eg', openZone() === 'endgame'); $('sbdeck').setAttribute('aria-label', openZone() === 'endgame' ? 'Random endgame card' : 'Random card'); }
  if (!S.replay || S.replay.setup) return;
  const bar = dock.querySelector('.traybtns') || dock.querySelector('.dockbar'), eg = S.dockSel && S.dockSel.kind === 'endgame';
  if (!bar || (S.dockSel && !['hand', 'endgame'].includes(S.dockSel.kind))) return;
  const tray = dock.querySelector('.handtray');
  if (tray) tray.style.setProperty('--nb', String(bar.children.length + 1));          // (the tray is never narrower than its round buttons)
  bar.append(plus('inhand', 'Choose a card', async () => {
    const st = curState(), card = await pickCard(eg ? 'Endgame cards' : 'Hand', eg ? [...st.endgame_deck, ...(st.endgame_discard || [])] : loose(st, true));
    if (card) { S.dockHidden = false; sbEdit('add_hand', { zone: eg ? 'endgame' : 'hand', card }, true); }
  }));
}
// the deck beside the trash: a click = a random card into the hand (into the endgame cards while those are open), a drag = into an empty folder or the hand. Its back shows which deck it is
const openZone = () => (S.dockSel && S.dockSel.kind === 'endgame' ? 'endgame' : 'hand');
const backOf = (zone) => (zone === 'endgame' ? '/card_back_endgame.webp' : '/card_back.webp');
async function deal(op, args, at) {          // (at: where the card's flight begins, card-motion.js `deckPoint`)
  S.deckFrom = at;
  try { return await sbEdit(op, { ...args, card: null }, true); } finally { S.deckFrom = null; }
}
const loose = (st, display) => [...st.main_deck, ...(st.main_discard || []), ...(display ? st.display : [])];
async function bonusChoice(threshold, slot, current) { const b = await pickBonus(current); if (b !== undefined) sbEdit('set_bonus', { threshold, slot, bonus: b }); }
// A new building: chosen in the window, then placed like one that is bought (board.js, `S.placement`: the outline under the pointer, the turn buttons, ✓ and ✕), on the places the rules allow
const pieceName = (b) => (b.card ? buildingName(b) : /^size-/.test(b.type) ? b.type + ' enclosure' : b.type.replace(/-/g, ' '));          // (the words of a normal build, fork.js)
async function newBuilding() {
  const step = S.step, places = await sbPlaces();
  if (!places || step !== S.step || !sbCanEdit()) return;
  const b = await pickBuilding(me(), places);
  if (!b || step !== S.step) return;
  S.placement = { seat: ME, type: b.type, extra: false, move: false, x: null, y: null, rot: 0, sb: {
    step, what: 'build ' + (b.card ? 'the ' : 'a ') + pieceName(b),
    acts: places[b.type].map(([x, y, rotation]) => ({ kind: 'place_building', player: ME, args: { type: b.type, x, y, rotation } })),
    place: (a) => sbEdit('build', a.args),
  } };
  render();
}

// ---- numbers -----------------------------------------------------------------------------------------------------------------------------------------------------
const LIMIT = { money: 999, x_tokens: 5, reputation: 15, appeal: 113, conservation: 41 };
function typeNumber(tile, field) {
  if (tile.querySelector('input')) return;
  const b = tile.querySelector('b'), inp = el('input', 'sbnum'), was = me()[field];
  inp.type = 'text'; inp.inputMode = 'numeric'; inp.maxLength = 3; inp.value = was; inp.setAttribute('aria-label', field.replace('_', ' '));
  b.style.visibility = 'hidden';
  let over = false;
  const end = (save) => {
    if (over) return; over = true;
    const v = parseInt(inp.value, 10);
    inp.remove(); b.style.visibility = '';
    if (save && Number.isFinite(v) && v !== was) sbEdit('set_value', { field, value: Math.max(0, Math.min(LIMIT[field], v)) });
  };
  const by = (d) => { inp.value = Math.max(0, Math.min(LIMIT[field], (parseInt(inp.value, 10) || 0) + d)); };
  inp.onkeydown = (e) => {
    e.stopPropagation();
    if (e.key === 'Enter') end(true); else if (e.key === 'Escape') end(false);
    else if (e.key === 'ArrowUp') { e.preventDefault(); by(1); } else if (e.key === 'ArrowDown') { e.preventDefault(); by(-1); }
  };
  inp.addEventListener('wheel', (e) => { e.preventDefault(); by(e.deltaY > 0 ? -1 : 1); }, { passive: false });
  inp.onblur = () => end(true);
  tile.append(inp);
  inp.focus({ preventScroll: true }); inp.select();
}
function workersPop(anchor) {
  const box = el('div', 'sbsteps'), go = (t, what) => { const b = el('button', '', t); b.type = 'button'; b.onclick = () => { closePop(); sbEdit('workers', { what }); }; return b; };
  const p = me(), less = go('\u2212', 'remove'), more = go('+', 'add');
  less.disabled = !p.tokens.some((t) => t.type === 'worker' && t.location === 'reserve'); more.disabled = !p.tokens.some((t) => t.type === 'worker' && /^supply_/.test(t.location));
  box.append(less, more);
  openPop(anchor, box);
}
function actionPop(anchor, type) {
  const a = me().action_cards.find((c) => c.type === type), box = el('div', 'sbvariants');
  for (const level of [1, 2]) for (const v of S.replay.marine_worlds ? [0, 1, 2, 3, 4] : [0]) {
    const b = el('button', a.level === level && (a.variant || 0) === v ? 'on' : ''), i = el('img');
    b.type = 'button'; i.src = '/action_cards/' + type + '_' + v + '_' + level + '.webp'; i.alt = type + ' ' + (level === 2 ? 'II' : 'I') + (v ? ', variant ' + v : '');
    b.append(i);
    b.onclick = () => { closePop(); sbEdit('set_card', { type, level, variant: v }); };
    box.append(b);
  }
  box.style.setProperty('--n', box.children.length / 2);
  openPop(anchor, box);
}
function tilePop(anchor, kind) {
  const box = el('div', 'sbtilepick');
  const names = kind === 'partner' ? ['Africa', 'Europe', 'Asia', 'Americas', 'Australia'] : ['fac-rep-hand', 'fac-science-rep', 'fac-science-science', ...['bird', 'predator', 'herbivore', 'primate', 'reptile', ...(S.replay.marine_worlds ? ['marine'] : [])]];
  const have = new Set(me().tokens.map((t) => t.type.replace('partner-', '')));
  for (const n of names) {
    const id = ICON_IDS[n] || ICON_IDS['fac-science-' + n], b = el('button'), i = el('img');
    b.type = 'button'; b.disabled = have.has(n) || have.has('fac-science-' + n); b.setAttribute('aria-label', n);
    i.src = iconUrl(id); i.alt = ''; b.append(i);
    b.onclick = () => { closePop(); sbEdit('add_tile', { tile: kind, name: n }); };
    box.append(b);
  }
  openPop(anchor, box);
}

// ---- clicks ------------------------------------------------------------------------------------------------------------------------------------------------------
let dragged = 0;                                                             // (when a drag ended: its click is not a click)
document.addEventListener('click', (e) => { if (performance.now() - dragged < 60) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
document.addEventListener('click', (e) => {
  if (!sbCanEdit() || !(e.target instanceof Element)) return;
  const at = (q) => e.target.closest(q);
  let n;
  if ((n = at('[data-sbfield]'))) { if (!at('small') || at('small').classList.contains('eg')) typeNumber(n, n.dataset.sbfield); else typeNumber(n, n.dataset.sbfield); }
  else if ((n = at('.pp .rt.wk'))) workersPop(n);
  else if ((n = at('.ppactions [data-action-type], .actstrip [data-action-type]'))) { hidePreview(); actionPop(n, n.dataset.actionType); }
  else if ((n = at('.ctbonus[data-ctopt]'))) { const m = sbMeta().initial[n.dataset.ctopt]; bonusChoice(n.dataset.ctopt, +n.dataset.ctslot, m && m[+n.dataset.ctslot]); }
  else if ((n = at('[data-sbproject]')) && !S.slotPick && !at('button')) { hidePreview(); const i = +n.dataset.sbproject; pickProject(curState().base_projects[i]).then((k) => { if (k !== undefined) sbEdit('set_project', { slot: i, card: k }); }); }
  else if ((n = at('[data-sbfree]'))) tilePop(n, n.dataset.sbfree);
});
document.addEventListener('bpreview-menu', () => { if (sbCanEdit()) newBuilding(); });          // (a right click on the map)

// ---- a building that stands already ----------------------------------------------------------------------------------------------------------------------------
// A drag picks it up; where it is let go, legal or not, it is pre-placed, and from there it is placed anew like any building: turned, moved with a click, ✓, ✕ (board.js, `S.placement`). Cancel in
// the bar, or letting go beside the map, puts it back. It goes where the rules let it be built beside the others; until the server has said where that is: on free plain spaces, and always where it stood
function pickUp(b, grab) {
  closePop();
  const shape = S.replay.shapes[b.type] || [[0, 0]], act = (x, y, rotation) => ({ kind: 'place_building', player: ME, args: { type: b.type, x, y, rotation } }), home = act(b.x, b.y, b.rotation);
  const hexes = S.replay.maps[ME].hexes || [], free = new Set(hexes.filter((h) => h.terrain === 'plain').map((h) => h.x + ',' + h.y));
  for (const o of me().buildings) if (o.id !== b.id) for (const c of o.cells) free.delete(c[0] + ',' + c[1]);
  const guess = hexes.flatMap((h) => [0, 1, 2, 3, 4, 5].filter((k) => onMapCells(shape, h.x, h.y, k).every((c) => free.has(c[0] + ',' + c[1]))).map((k) => act(h.x, h.y, k)));
  const P = S.placement = { seat: ME, type: b.type, extra: false, move: false, x: null, y: null, rot: b.rotation, sb: {
    step: S.step, id: b.id, grab, over: null, what: 'move the ' + pieceName((S.replay.buildings || []).find((o) => o.type === b.type) || b), acts: [home, ...guess],
    place: (a) => { if (a === home) putBack(); else sbEdit('move', { id: b.id, x: a.args.x, y: a.args.y, rotation: a.args.rotation }); },
  } };
  render();
  sbPlaces(b.id).then((places) => {
    if (S.placement !== P) return;
    if (!places) { S.placement = null; render(); return; }
    P.sb.acts = [home, ...(places[b.type] || []).map((q) => act(...q))];
    render();
  });
}
const putBack = () => { if (S.placement && S.placement.sb) S.placement = null; render(); };
function letGo() {
  const P = S.placement;
  if (!P || !P.sb || !P.sb.over) { putBack(); return; }
  [P.x, P.y] = grabAnchor(P.sb.grab, ...P.sb.over, P.rot);
  P.sb.grab = P.sb.over = null;
  render();
}
let turnedAt = 0;
function turnHeld(d) { const P = S.placement; if (P && P.sb) { P.rot = (P.rot + d + 6) % 6; render(); } }
window.addEventListener('wheel', (e) => {                                          // (while it is dragged; once it is pre-placed the map has its own wheel)
  if (!drag || !drag.on || !drag.building) return;
  e.preventDefault();
  if (Date.now() - turnedAt < 120 || !e.deltaY) return;
  turnedAt = Date.now(); turnHeld(e.deltaY > 0 ? 1 : -1);
}, { passive: false });

// ---- drags -------------------------------------------------------------------------------------------------------------------------------------------------------
const trash = () => $('sbtrash');
const over = (n, x, y, pad = 0) => { if (!n) return false; const r = n.getBoundingClientRect(); return r.width > 0 && x >= r.left - pad && x <= r.right + pad && y >= r.top - pad && y <= r.bottom + pad; };
const onTrash = (x, y) => over(trash(), x, y, 6);
function ghostOf(node, src) {                                                  // the thing in the hand: a copy that follows the pointer
  const z = zoom(), r = node.getBoundingClientRect(), g = el('div', 'sbghost');
  if (src) { const i = el('img'); i.src = src; g.append(i); } else g.append(node.cloneNode(true));
  g.style.width = r.width / z + 'px'; g.style.height = r.height / z + 'px';
  return { g, dx: r.left, dy: r.top };
}
// the neighbours make room: from = the slot that is dragged, to = where it would go; `mid` = the middles of the slots as they lay when the drag began (they glide, so they are not measured again)
const middles = (slots) => slots.map((s) => { const r = s.getBoundingClientRect(); return r.left + r.width / 2; });
const nearest = (mid, x) => mid.reduce((b, m, i) => (Math.abs(x - m) < Math.abs(x - mid[b]) ? i : b), 0);
function makeRoom(cards, mid, from, to, k = 1) {
  cards.forEach((t, i) => {
    if (!t || i === from) return;
    const j = from < to && i > from && i <= to ? i - 1 : from > to && i >= to && i < from ? i + 1 : i;
    t.classList.add('sbroom');
    t.style.transform = j === i ? '' : 'translateX(' + (mid[j] - mid[i]) / zoom() / k + 'px)';
  });
}

function dragOf(t) {                                                             // what is under the pointer and what a drag of it does: { ghost, move(x, y, bin), drop(x, y, bin), end() }
  let n;
  const st = curState();
  if (t.closest('#sbdeck')) {
    const folders = [...document.querySelectorAll('.displaycol .folder')].filter((f) => f.querySelector('.infolder')), hand = document.querySelector('#dock .trayframe') || $('dock');
    let to = null;
    const aim = (n2, on) => { if (n2) n2.classList.toggle('sbaim', on); };
    return { deck: true, move: (x, y) => {
      const now = folders.find((f) => over(f, x, y)) || (over(hand, x, y, 20) ? hand : null);
      if (now === to) return;
      aim(to, false); aim(now, true); to = now;
      drag.g.firstChild.src = backOf(now === hand ? openZone() : now ? 'hand' : openZone());
    }, drop: async (x, y) => {
      if (to === hand) { S.dockHidden = false; await deal('add_hand', { zone: openZone() }, { x, y }); } else if (to) await deal('display_add', { index: +to.dataset.sbslot }, { x, y });
    }, end: () => aim(to, false) };
  }
  if ((n = t.closest('.trackcube'))) {
    const rep = n.dataset.track === 'rep', field = rep ? 'reputation' : 'conservation', xs = rep ? TRACK_X.rep : TRACK_X.cons, wrap = n.parentElement, tile = document.querySelector('[data-sbfield="' + field + '"] > b');
    let v = me()[field];
    return { move: (x) => {
      const r = wrap.getBoundingClientRect(), f = (x - r.left) / r.width;
      let best = rep ? 1 : 0; xs.forEach((q, i) => { if (!(rep && i === 0) && Math.abs(q - f) < Math.abs(xs[best] - f)) best = i; });
      v = best; n.style.left = xs[v] * 100 + '%'; if (tile) tile.textContent = v;
    }, drop: () => (v !== me()[field] ? sbEdit('set_value', { field, value: v }) : render()), end: render };
  }
  if ((n = t.closest('.folder > .card')) && n.parentElement.dataset.sbslot !== undefined) {
    const f = n.parentElement, from = +f.dataset.sbslot, slots = [...document.querySelectorAll('.displaycol .folder')], row = f.parentElement, mid = middles(slots), cards = slots.map((q) => q.querySelector(':scope > .card')), k = parseFloat(document.querySelector('.displaybox').style.zoom) || 1;
    let to = from;
    return { node: n, move: (x, y, bin) => { to = !bin && over(row, x, y, 60) ? nearest(mid, x) : from; makeRoom(cards, mid, from, to, k); },
      drop: (x, y, bin) => (bin ? sbEdit('display_remove', { index: from }) : to !== from ? sbEdit('display_move', { index: from, to }) : over($('dock'), x, y) ? sbEdit('add_hand', { zone: 'hand', card: st.display[from] }) : render()), end: render };
  }
  if ((n = t.closest('.ppactions > .ac[data-action-type], .actstrip > .asl'))) {
    const slots = [...n.parentElement.children], from = slots.indexOf(n), mid = middles(slots), order = st.players[ME].action_cards.map((c) => c.type);
    let to = from;
    return { node: n.querySelector('.acard') || n, hide: n, move: (x) => { to = nearest(mid, x); makeRoom(slots, mid, from, to); }, drop: () => { if (to === from) { render(); return; } order.splice(to, 0, order.splice(from, 1)[0]); sbEdit('reorder', { order }); }, end: render };
  }
  if ((n = t.closest('[data-assoc-token]'))) return { node: n.querySelector('image') || n, src: (n.querySelector('image') || n).getAttribute('href'), hide: n, drop: (x, y, bin) => (bin ? sbEdit('remove_tile', { location: n.dataset.assocToken }) : render()), end: render };
  if ((n = t.closest('.zoo .card[data-key]'))) { const card = n.dataset.key; return { node: n, drop: (x, y, bin) => (bin ? sbEdit('discard', { zone: card[0] === 'A' ? 'animals' : 'sponsors', card }) : render()), end: render }; }
  if ((n = t.closest('#dock .card[data-key]')) && S.dockSel) {
    const card = n.dataset.key, kind = S.dockSel.kind === 'played' ? (card[0] === 'A' ? 'animals' : 'sponsors') : S.dockSel.kind;
    const own = n.closest('.cards') && n.closest('.cards').querySelectorAll('.card[data-key]').length > 1 && ['hand', 'endgame'].includes(kind);          // (the hand sorts itself by dragging, cards.js: only the end of that drag is read here)
    return { node: own ? null : n, own: own ? n : null, drop: (x, y, bin) => { if (bin) sbEdit('discard', { zone: kind, card }); else if (!own) render(); }, end: () => { if (!own) render(); } };
  }
  if ((n = t.closest('.board g[data-bid]')) && !S.placement && !S.preview && !S.bpick && !S.animalEnc) {
    const [type, x, y] = n.dataset.bid.split('|'), b = me().buildings.find((o) => o.type === type && o.x === +x && o.y === +y);
    if (b) return { building: b };
  }
  return null;
}
let drag = null;
document.addEventListener('pointerdown', (e) => {
  if (e.button !== 0 || !(e.target instanceof Element) || !sbCanEdit() || drag || (e.target.closest('button, input') && !e.target.closest('#sbdeck'))) return;
  const d = dragOf(e.target);
  if (!d) return;
  drag = { ...d, x0: e.clientX, y0: e.clientY, id: e.pointerId, on: false };
  if (d.building || !e.target.closest('#dock')) e.preventDefault();                 // (no picking of text or pictures)
  if (e.target.hasPointerCapture && e.target.hasPointerCapture(e.pointerId)) e.target.releasePointerCapture(e.pointerId);
});
document.addEventListener('dragstart', (e) => e.preventDefault());                    // (the browser's own drag of a picture would cancel ours)
const mark = (x, y) => { const bin = onTrash(x, y) && !(drag && drag.deck), t = trash(); if (t) t.classList.toggle('over', bin); return bin; };
function begin(e) {
  const d = drag;
  d.on = true;
  hidePreview(); closePop();
  document.body.classList.add('sbdrag');
  if (S.sbTab === 'log' && $('paneControl').hidden) $('tabControl').click();          // (the trash is on the Control side)
  if (d.building) {
    const b = d.building, svg = document.querySelector('.zoo .board'), hex = hexAt(svg, d.x0, d.y0);
    const sp = spriteOf(b), g = el('div', 'sbghost bld');
    if (sp) { const i = el('img'); i.src = encUrl(sp); g.append(i); }
    d.g = g; d.gx = -30; d.gy = -30; document.body.append(g);
    pickUp(b, hex ? { hex, rot: b.rotation, x: b.x, y: b.y } : null);
    return;
  }
  if (d.deck) {
    document.body.classList.add('sbdeal');
    const z = zoom(), g = el('div', 'sbghost deal'), i = el('img');
    i.src = backOf(openZone()); g.append(i);
    d.g = g; d.gx = -75 * z; d.gy = -105 * z; document.body.append(g);
    return;
  }
  if (d.own) {                                                              // (over the trash the card gets small around the pointer, sandbox-board.css)
    const r = d.own.getBoundingClientRect();
    d.own.style.setProperty('--gx', d.x0 - r.left + 'px'); d.own.style.setProperty('--gy', d.y0 - r.top + 'px');
  }
  if (d.node) {
    const { g, dx, dy } = ghostOf(d.node, d.src);
    d.g = g; d.gx = dx - d.x0; d.gy = dy - d.y0;
    g.style.transformOrigin = -d.gx / zoom() + 'px ' + -d.gy / zoom() + 'px';
    document.body.append(g);
    (d.hide || d.node).classList.add('sbheld');
  }
}
window.addEventListener('pointermove', (e) => {
  const d = drag;
  if (!d || e.pointerId !== d.id) return;
  if (!d.on) { if (Math.hypot(e.clientX - d.x0, e.clientY - d.y0) < 6) return; begin(e); }
  const z = zoom(), bin = mark(e.clientX, e.clientY);
  if (d.g) {
    d.g.classList.toggle('bin', bin && !d.building);
    d.g.style.left = (e.clientX + d.gx) / z + 'px'; d.g.style.top = (e.clientY + d.gy) / z + 'px';
    if (d.building) d.g.hidden = over(document.querySelector('.zoo .board'), e.clientX, e.clientY);          // (over the map its outline is drawn, hex by hex)
  }
  if (d.move) d.move(e.clientX, e.clientY, bin);
}, true);
function finish(e, commit) {
  const d = drag;
  if (!d || (e && e.pointerId !== undefined && e.pointerId !== d.id)) return;
  drag = null;
  if (!d.on) return;
  dragged = performance.now();
  document.body.classList.remove('sbdrag', 'sbdeal');
  const bin = commit && mark(e.clientX, e.clientY);
  if (trash()) trash().classList.remove('over');
  if (d.deck) {                                                             // (the back stays where it was dropped until the card is there)
    const gone = () => { d.g.remove(); d.end(); };
    if (commit) d.drop(e.clientX, e.clientY).finally(gone); else gone();
    return;
  }
  if (d.g) d.g.remove();
  if (d.building) {
    if (bin) { S.placement = null; sbEdit('demolish', { id: d.building.id }); } else if (commit) letGo(); else putBack();
    return;
  }
  if (commit) setTimeout(() => d.drop(e.clientX, e.clientY, bin), 0); else d.end();          // (after the hand has ended its own drag, cards.js)
}
window.addEventListener('pointerup', (e) => finish(e, true), true);
window.addEventListener('pointercancel', (e) => finish(e, false), true);
window.addEventListener('blur', () => finish(null, false));
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && drag && drag.on) { e.stopPropagation(); finish(null, false); return; }
  if ((e.key === 'r' || e.key === 'R') && drag && drag.on && drag.building) { e.preventDefault(); e.stopPropagation(); turnHeld(e.shiftKey ? -1 : 1); return; }
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && (e.key === 'z' || e.key === 'Z') && !/^(INPUT|TEXTAREA)$/.test(e.target.tagName)) { e.preventDefault(); sbUndo(); }
}, true);
if ($('sbdeck')) $('sbdeck').onclick = () => {
  if (!sbCanEdit()) return;
  const r = $('sbdeck').getBoundingClientRect();
  S.dockHidden = false;
  deal('add_hand', { zone: openZone() }, { x: r.left + r.width / 2, y: r.top + r.height / 2 });
};
if ($('sbpile')) $('sbpile').onclick = () => { if (sbCanEdit()) newBuilding(); };          // (the pile of buildings between the deck and the trash, owner 2026-12-24)
if ($('sbundo')) $('sbundo').onclick = sbUndo;
if ($('sbreset')) $('sbreset').onclick = () => { if (S.replay && !S.replay.setup && !S.forkBusy) askSure('Reset the sandbox?', 'Everything on the board will be lost.', 'Reset', sbReset); };
