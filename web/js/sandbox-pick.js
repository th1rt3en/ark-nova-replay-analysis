// [module] The pickers of the sandbox (sandbox-edit.js): the small menu at a "+", the card picker, the bonuses, the buildings.
import { el } from './util.js';
import { S } from './state.js';
import { bindPreview, cardName, hidePreview, info, largeOf } from './cards.js';
import { bonusTile } from './shared.js';
import { spriteOf } from './board.js';
import { encUrl } from './winter.js';
import { snakeSafe } from './nosnake.js';

const zoom = () => (S.scaled && S.scale ? S.scale : 1);
const button = (cls, text) => { const b = el('button', cls, text); b.type = 'button'; return b; };

// ---- a small menu beside its anchor -------------------------------------------------------------------------------------------------------------------
let pop = null;
export function closePop() { if (pop) { pop.remove(); pop = null; } }
export function openPop(anchor, node, cls = '') {
  closePop();
  pop = el('div', 'sbpop ' + cls);
  pop.append(node);
  document.body.append(pop);
  const z = zoom(), a = anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : anchor, r = pop.getBoundingClientRect();
  const left = Math.max(8, Math.min(a.left + a.width / 2 - r.width / 2, innerWidth - r.width - 8));
  const under = a.bottom + 8 + r.height < innerHeight, top = under ? a.bottom + 8 : Math.max(8, a.top - r.height - 8);
  pop.style.left = left / z + 'px'; pop.style.top = top / z + 'px';
  return pop;
}
document.addEventListener('pointerdown', (e) => { if (pop && !pop.contains(e.target)) closePop(); }, true);
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && pop) { e.stopPropagation(); closePop(); } }, true);
// ---- a window in the middle ------------------------------------------------------------------------------------------------------------------------------
function sheet(title, build, cls = '') {
  return new Promise((resolve) => {
    const back = el('div', 'sbback'), box = el('div', 'sbsheet ' + cls), head = el('div', 'sbhead'), x = button('sbx', '\u00D7');
    const done = (v) => { back.remove(); hidePreview(); document.removeEventListener('keydown', onKey, true); resolve(v); };
    const onKey = (e) => { if (e.key === 'Escape' && back === [...document.querySelectorAll('.sbback')].pop()) { e.stopPropagation(); done(undefined); } };          // (only the window on top)
    x.setAttribute('aria-label', 'Close'); x.onclick = () => done(undefined);
    box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', title);
    head.append(el('h3', '', title), x);
    box.append(head);
    build(box, head, done);
    back.append(box);
    back.addEventListener('pointerdown', (e) => { if (e.target === back) done(undefined); });
    document.addEventListener('keydown', onKey, true);
    document.body.append(back);
  });
}
// "are you sure": Cancel (also Escape, the x, a click beside it) changes nothing; `act` may fail, its message stands in the window
export function askSure(title, text, yes, act) {
  return sheet(title, (box, head, done) => {
    const note = el('p', '', text), row = el('div', 'sbaskrow'), no = button('', 'Cancel'), go = button('go', yes);
    note.setAttribute('role', 'status');
    no.onclick = () => done(undefined);
    go.onclick = async () => {
      go.disabled = true;
      try { await act(); } catch (err) { go.disabled = false; note.textContent = 'That did not work. ' + (err.message || ''); }
    };
    row.append(no, go); box.append(note, row);
    requestAnimationFrame(() => no.focus({ preventScroll: true }));
  }, 'ask');
}
const face = (key) => {
  const c = info(key), b = button('sbcard');
  b.setAttribute('aria-label', cardName(key));
  if (c.image) { const i = el('img'); i.loading = 'lazy'; i.src = snakeSafe(c.image); i.alt = ''; i.onerror = () => { i.remove(); b.append(el('span', '', cardName(key))); }; b.append(i); } else b.append(el('span', '', cardName(key)));
  bindPreview(b, () => largeOf(c));
  return b;
};
const KINDS = [['all', 'All', () => true], ['A', 'Animals', (k) => k[0] === 'A'], ['S', 'Sponsors', (k) => k[0] === 'S'], ['P', 'Projects', (k) => k[0] === 'P']];
// one card of `keys`: resolves with its key, undefined = closed
export function pickCard(title, keys) {
  const all = [...new Set(keys)].filter((k) => k && k !== '?').sort((a, b) => cardName(a).localeCompare(cardName(b)));
  return sheet(title, (box, head, done) => {
    const q = el('input', 'sbsearch'); q.type = 'search'; q.placeholder = 'Search'; q.setAttribute('aria-label', 'Search');
    const kinds = el('div', 'sbkinds'), grid = el('div', 'sbgrid');
    let kind = KINDS[0];
    const tiles = new Map();
    const fill = () => {
      const w = q.value.trim().toLowerCase();
      grid.replaceChildren(...all.filter((k) => kind[2](k) && (!w || cardName(k).toLowerCase().includes(w) || k.toLowerCase() === w)).map((k) => { if (!tiles.has(k)) { const t = face(k); t.onclick = () => done(k); tiles.set(k, t); } return tiles.get(k); }));
      if (!grid.childNodes.length) grid.append(el('p', 'sbnone', 'No card'));
      for (const b of kinds.children) b.classList.toggle('on', b.dataset.k === kind[0]);
    };
    const some = KINDS.filter((x) => x[0] === 'all' || all.some(x[2]));
    if (some.length > 2) for (const x of some) { const b = button('', x[1]); b.dataset.k = x[0]; b.onclick = () => { kind = x; fill(); }; kinds.append(b); }
    q.oninput = fill;
    head.insertBefore(q, head.lastChild); head.insertBefore(kinds, q);
    box.append(grid);
    fill();
    setTimeout(() => q.focus(), 0);
  }, 'cards all');
}
const randomTile = () => { const b = button('sbrandom'); b.innerHTML = '<svg viewBox="0 0 48 48" aria-hidden="true"><rect x="6" y="6" width="36" height="36" rx="8"/><circle cx="16" cy="16" r="3.6"/><circle cx="32" cy="16" r="3.6"/><circle cx="24" cy="24" r="3.6"/><circle cx="16" cy="32" r="3.6"/><circle cx="32" cy="32" r="3.6"/></svg>'; b.append(el('span', '', 'Random')); return b; };
// A move draws cards: a silhouette for each (`slots` of the server, replay/sandbox.py `ask`: {kind, only}), random until a card is put into it. `st`: the engine's state. Resolves with
// [key | null, ...], undefined = closed
const PILE = { discard: 'main_discard', endgame: 'endgame_deck' };
export function pickDraw(slots, st) {
  const n = slots.length, kind = slots[0].kind, one = n === 1, reveals = slots.every((x) => x.kind === 'reveal');
  const what = kind === 'endgame' ? (one ? '1 endgame card' : n + ' endgame cards') : (one ? '1 card' : n + ' cards') + (kind === 'discard' ? ' from the discard pile' : ' from the deck');
  return sheet((reveals ? 'Reveal ' : 'Draw ') + what, (box, head, done) => {
    const picked = Array(n).fill(null), row = el('div', 'sbdraw'), foot = el('div', 'sbaskrow'), no = button('', 'Cancel'), go = button('go', reveals ? 'Reveal' : 'Draw');
    const cardsOf = (x) => x.only || st[PILE[x.kind] || 'main_deck'] || [];
    row.style.setProperty('--slot', (n > 8 ? 140 : n > 5 ? 170 : 210) + 'px');
    const choose = async (i) => { const k = await pickCard(slots[i].kind === 'endgame' ? 'Endgame cards' : slots[i].kind === 'discard' ? 'Discard pile' : 'Deck', cardsOf(slots[i]).filter((c) => c === picked[i] || !picked.includes(c))); if (k) { picked[i] = k; fill(); } go.focus({ preventScroll: true }); };
    const fill = () => {
      hidePreview();
      row.replaceChildren(...picked.map((k, i) => {
        const slot = el('div', 'sbslot'), t = k ? face(k) : randomTile();
        t.classList.add('sbcard'); if (!k) t.append(el('span', 'sbslotadd', 'Choose a card'));
        t.onclick = () => choose(i);
        slot.append(t);
        if (k) { const x = button('sbslotx', '\u00D7'); x.setAttribute('aria-label', 'Random again'); x.onclick = () => { picked[i] = null; fill(); }; slot.append(x); }
        return slot;
      }));
    };
    no.onclick = () => done(undefined); go.onclick = () => done(picked);
    foot.append(no, go); box.append(row, foot);
    fill();
    requestAnimationFrame(() => go.focus({ preventScroll: true }));
  }, 'draw');
}
// a base project: its key, null = a random one
export function pickProject(current) {
  return sheet('Base project', (box, head, done) => {
    const grid = el('div', 'sbgrid'), r = randomTile();
    r.classList.add('sbcard'); r.onclick = () => done(null);
    grid.append(r, ...(S.replay.base_pool || []).map((k) => { const t = face(k); t.disabled = k === current; t.onclick = () => done(k); return t; }));
    box.append(grid);
  }, 'cards');
}
// a bonus of the conservation / reputation track
export function pickBonus(current) {
  return sheet('Bonus', (box, head, done) => {
    const grid = el('div', 'sbbonus'), r = randomTile();
    r.onclick = () => done(null);
    grid.append(r);
    for (const b of S.replay.bonus_pool || []) {
      const [name] = Object.keys(b), t = bonusTile(name, b[name]), btn = button('');
      btn.setAttribute('aria-label', name.replace(/^bonus-/, '').replace(/-/g, ' '));
      btn.disabled = JSON.stringify(b) === JSON.stringify(current);
      if (t) { t.classList.remove('ctbonus'); btn.append(t); } else btn.textContent = name;
      btn.onclick = () => done(b);
      grid.append(btn);
    }
    box.append(grid);
  });
}
// what can be put on the map: resolves with {type, card}
const PLAIN = { 'size-1': '1', 'size-2': '2', 'size-3': '3', 'size-4': '4', 'size-5': '5', kiosk: 'Kiosk', pavilion: 'Pavilion', 'petting-zoo': 'Petting zoo', 'reptile-house': 'Reptile house', 'large-bird-aviary': 'Aviary', 'small-aquarium': 'Small aquarium', 'large-aquarium': 'Large aquarium' };
export const buildingName = (b) => (b.card ? cardName(b.card) : PLAIN[b.type] || b.type);
export function pickBuilding(player, places) {          // (places: where each may go, sandbox.js `sbPlaces`; one that fits nowhere is greyed out)
  return sheet('Buildings', (box, head, done) => {
    const part = (list) => {
      const g = el('div', 'sbbuildings');
      for (const b of list) {
        const t = button(''), sp = spriteOf({ type: b.type });
        if (sp) { const i = el('img'); i.src = encUrl(sp); i.alt = ''; i.draggable = false; t.append(i); }
        t.append(el('span', '', buildingName(b)));
        t.disabled = !(places[b.type] || []).length || (!!b.card && player.sponsors.includes(b.card));          // (a sponsor is in the zoo only once)
        if (b.card) bindPreview(t, () => largeOf(info(b.card)));
        t.onclick = () => done(b);
        g.append(t);
      }
      return g;
    };
    const all = S.replay.buildings || [];
    box.append(part(all.filter((b) => !b.card)), part(all.filter((b) => b.card)));
  }, 'build');
}
