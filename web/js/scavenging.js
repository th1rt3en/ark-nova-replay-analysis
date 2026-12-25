// [module] Scavenging on the Adventure Playground (server: live/scavenging.py): an existing game is played again from its start, each player in the place of one of the original players.
// The game is a random one by filters (POST /api/scavenging/find) or the one of an entered table id (GET /api/scavenging/games/<id>). A table can be created
// without the log of the game: when the site has none, the host gets it from BGA when the game starts, in the lobby (scavenge-log.js, owner 2026-12-23).
import { byMap } from './maporder.js';
import { localLog, logBody } from './scavenge-log.js';

const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };

// The filters: `diff` null = any point gap, `from` / `to` '' = any date, `maps` = the chosen maps (both players' maps are among them), `packs` = which map packs the map window offers.
export const SC = { config: { available: false, random: false, maps: [] }, exp: 'mw', elo: 600, diff: 10, from: '', to: '', maps: new Set(), packs: { legacy: false, mp1: true, mp2: true }, id: '', game: null, busy: false };
const ELO = [300, 700], GAP = 30, ANY = GAP + 4;                                  // (ANY: the right end of the point gap's slider)
const packOf = (id) => (/^[1-8]$/.test(id) ? 'legacy' : id === '9' || id === '10' ? 'mp1' : /^(1[1-4]|T1)$/.test(id) ? 'mp2' : '');          // ('' = 1a to 8a, always offered)
const offered = () => SC.config.maps.map((m) => m.id).filter((id) => !packOf(id) || SC.packs[packOf(id)]);
const allMaps = () => { SC.maps = new Set(offered()); };
const anyMap = () => offered().every((id) => SC.maps.has(id));

async function call(path, body) {
  const res = await fetch('/api/scavenging' + path, body === undefined ? { cache: 'no-store' } : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: typeof body === 'string' || body instanceof Blob ? body : JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status, code: data.status });
  return data;
}
export async function loadScavenging() {
  try { const r = await fetch('/api/scavenging/config'); if (r.ok) { SC.config = await r.json(); SC.config.maps = byMap(SC.config.maps); allMaps(); } } catch (e) { /* not here */ }
}

// ---- the game -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
export async function findGame() {
  const f = { min_elo: SC.elo, max_diff: SC.diff, marine_worlds: SC.exp === 'any' ? null : SC.exp === 'mw', maps: [...SC.maps], date_from: SC.from || null, date_to: SC.to || null, skip: SC.game && SC.game.table_id };
  SC.game = await withLocal(await call('/find', f));
  SC.id = '';
}
export async function lookUp(id) {
  const text = String(id || '').trim().replace(/^#/, '');
  const m = /[?&]table=(\w+)/.exec(text);                                        // (a pasted address of BGA or of a replay)
  SC.id = m ? m[1] : text;
  SC.game = null;
  SC.game = await withLocal(await call('/games/' + encodeURIComponent(SC.id)));
}
async function withLocal(g) {                                                     // (a log in this browser: the server reads the players, the maps and the result out of it)
  if (g.ready) return g;
  const text = await localLog(g.table_id);
  if (!text) return g;
  return g.result ? g : call('/games/' + encodeURIComponent(g.table_id), await logBody(g.table_id));
}
export const createScavenging = (settings) => call('/tables', { table_id: SC.game.table_id, ...settings });          // (without a log on the site too: the host brings it when the game starts, js/scavenge-log.js)

// ---- drawing ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
export function scArt() {                                                         // the picture of the mode card: the map of Normal, faded, gets its colours back hex by hex, its bonuses too (.sc-new in playground.css)
  const r = 14, w = r * Math.sqrt(3), rock = [0, 13, 17], water = [8, 9], bonuses = [0, 3, 11];
  const place = (i) => { const row = Math.floor(i / 5); return [13 + (i % 5 + (row % 2 ? .5 : 0)) * w, 16 + row * r * 1.5]; };
  const fresh = ([x, y]) => `class="sc-new" style="--at: ${(x / 70 + y / 200 - 2.4).toFixed(2)}s"`;
  const hex = (i, colours, more = '') => {
    const [x, y] = place(i), pts = Array.from({ length: 6 }, (_, k) => { const a = k * Math.PI / 3 - Math.PI / 2; return (x + r * Math.cos(a)).toFixed(1) + ',' + (y + r * Math.sin(a)).toFixed(1); }).join(' ');
    return `<polygon points="${pts}" fill="${colours[water.includes(i) ? 1 : rock.includes(i) ? 2 : 0]}" stroke="#0B3D49" stroke-width="2" ${more}/>`;
  };
  const dot = (i, fill, more = '') => { const [x, y] = place(i); return `<circle cx="${x.toFixed(1)}" cy="${y}" r="5.5" fill="${fill}" stroke="#17262B" stroke-width="2" ${more}/>`; };
  const all = Array.from({ length: 20 }, (_, i) => i);
  return `<svg viewBox="0 0 120 102" aria-hidden="true">${all.map((i) => hex(i, ['#4D625A', '#4F6470', '#5C5A57'])).join('')}${all.map((i) => hex(i, ['#5FA36A', '#3B86C4', '#927D69'], fresh(place(i)))).join('')}`
    + `${bonuses.map((i) => dot(i, '#85877F')).join('')}${bonuses.map((i) => dot(i, '#F4B63F', fresh(place(i)))).join('')}</svg>`;
}
const DIE = '<svg viewBox="0 0 40 40" aria-hidden="true"><rect x="5" y="5" width="30" height="30" rx="7" fill="#1b2233"/><g fill="#ffc478"><circle cx="13" cy="13" r="3"/><circle cx="27" cy="13" r="3"/><circle cx="20" cy="20" r="3"/><circle cx="13" cy="27" r="3"/><circle cx="27" cy="27" r="3"/></g></svg>';
const mapPicture = (id) => (/^\w{1,4}$/.test(id || '') ? `url(/maps/map-${id === '6a' ? '6' : id}.jpg)` : 'none');          // (6a: the same board as 6, see PICTURE_OF in replay/view.py)
const player = (p, side) => el('span', { className: 'scp ' + side },
  el('b', {}, p.name || (side === 'l' ? 'First player' : 'Second player')),
  el('small', {}, p.map ? 'Map ' + p.map : ''));
function result(r, n) {                                                           // the score of one of the original players, the turns below it
  const word = r.conceded == null ? null : r.conceded === n ? 'Conceded' : 'Won', score = r.scores && r.scores[n];
  return el('span', { className: 'scres' + (r.winner === n ? ' won' : '') + (word ? ' word' : '') }, el('b', {}, word || (score == null ? '–' : String(score))), el('small', {}, r.turns && r.turns[n] ? r.turns[n] + ' turns' : ''));
}
// The two zoos of the chosen game facing each other, the die between them (a random game), and below them the bar with the filters and the table id, and whether the table is rated.
// `on`: {find, kind} (the clicks), `account`: whether the player is logged in, `table`: {kind: text} (what the setting is now; the clock is in the time panel above, timepanel.js).
export function scBoard(on, account, table) {
  closePop();
  const g = SC.game, players = g && g.players.length === 2 ? g.players : null;
  const maps = el('div', { className: 'scmaps' });
  for (const n of [0, 1]) {                                                       // (no map known yet: the same dimmed map on both sides, most games are played on a mirrored map)
    const picture = mapPicture(players && players[n].map), m = el('span', { className: 'scmap' + (picture === 'none' ? ' dim' : '') });
    m.style.setProperty('--map', picture); maps.append(m);
  }
  if (SC.config.random) {
    const die = el('button', { type: 'button', className: 'scdie', innerHTML: DIE, disabled: SC.busy || !account }, el('span', {}, SC.busy ? 'Searching' : g ? 'Another' : 'Random'));
    die.onclick = on.find; maps.append(die);
  }
  const pair = el('div', { className: 'scpair' }, maps);
  if (g) {
    const what = [g.marine_worlds === undefined ? '' : g.marine_worlds ? 'MW' : 'Base', g.ark960 ? 'Ark960' : '', g.date || ''].filter(Boolean).join(' · ');
    const id = el('span', { className: 'scid' }, el('b', {}, '#' + g.table_id), el('small', {}, what));
    const at = (n, side) => (players ? player(players[n], side) : el('span')), end = (n) => (g.result ? result(g.result, n) : el('span'));
    pair.append(el('div', { className: 'scnames' }, at(0, 'l'), end(0), id, end(1), at(1, 'r')));
  } else {                                                                        // (pale bars where the names, the points and the table will be; the maps and the die on them do not move when a game is found)
    const bars = (cls) => el('span', { className: cls }, el('i', { className: 'bar' }), el('small', { className: 'bar' })), points = () => el('span', { className: 'scres' }, el('b', {}, '–'), el('small', { className: 'bar' }));
    const strip = el('div', { className: 'scnames wait' }, bars('scp l'), points(), bars('scid'), points(), bars('scp r'));
    strip.setAttribute('aria-hidden', 'true'); pair.append(strip);
  }
  const bar = el('div', { className: 'scbar' });
  for (const [k, title, colour] of SC.config.random ? FILTERS : []) {
    const cell = el('button', { type: 'button', className: 'sccell' }, el('b', {}, title), el('i', {}, now(k)));
    cell.dataset.filter = k; cell.style.setProperty('--c', colour); fitText(cell, k);
    cell.onclick = () => openFilter(k, cell); bar.append(cell);
  }
  const input = el('input', { autocomplete: 'off', spellcheck: false, placeholder: '#', value: SC.id });
  input.dataset.sc = 'id'; input.setAttribute('aria-label', 'Table ID');
  bar.append(el('label', { className: 'sccell scidcell' }, el('b', {}, 'Table ID'), input));
  const kind = el('button', { type: 'button', className: 'sccell' }, el('b', {}, 'Ranking'), el('i', {}, table.kind));
  kind.dataset.own = 'kind';
  kind.onclick = on.kind;
  return el('div', { className: 'scduel' }, pair, el('div', { className: 'scfoot' }, bar, el('div', { className: 'scbar own' }, kind)));
}

// ---- the filters ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const FILTERS = [['exp', 'Expansion', '#8FC6F0'], ['elo', 'Elo', '#B8A4F5'], ['diff', 'Point gap', '#FF8FA3'], ['maps', 'Map', '#B5E37A'], ['date', 'Date', '#F0A0EA']];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const iso = (y, m, d) => `${y}-${String(m + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
const today = () => { const d = new Date(); return iso(d.getFullYear(), d.getMonth(), d.getDate()); };
function now(k) {                                                                 // what a filter is set to, as its cell says it
  if (k === 'exp') return { any: 'Any', base: 'Base', mw: 'MW' }[SC.exp];
  if (k === 'elo') return SC.elo + '+';
  if (k === 'diff') return SC.diff === null ? 'Any' : '≤ ' + SC.diff;
  if (k === 'maps') return anyMap() ? 'Any' : SC.maps.size === 1 ? [...SC.maps][0] : 'Custom';
  if (!SC.from && !SC.to) return 'Any';
  const year = today().slice(0, 4), to = SC.to || today(), far = (SC.from || to).slice(0, 4) !== year;
  const say = (d) => (far ? d.slice(5, 7) + '/' + d.slice(2, 4) : MONTHS[+d.slice(5, 7) - 1].slice(0, 3) + ' ' + +d.slice(8));
  return !SC.from ? '≤ ' + say(to) : SC.from === to ? say(to) : say(SC.from) + ' – ' + say(to);
}
const fitText = (cell, k) => cell.classList.toggle('long', k === 'date' && now(k).length > 8);
function changed(k) {
  const cell = document.querySelector(`.sccell[data-filter="${k}"]`);
  if (cell) { cell.querySelector('i').textContent = now(k); fitText(cell, k); }
}
function openFilter(k, cell) {
  const open = pop && pop.dataset.filter === k;
  closePop();
  if (k === 'exp') { SC.exp = { any: 'base', base: 'mw', mw: 'any' }[SC.exp]; changed(k); }
  else if (k === 'maps' || k === 'date') openWindow(k);
  else if (!open) openSlider(k, cell);
}

// Elo and point gap: a small window over the cell, a number to type in and a slider.
let pop = null;
function closePop() { if (pop) { pop.remove(); pop = null; document.querySelectorAll('.sccell.open').forEach((n) => n.classList.remove('open')); } }
document.addEventListener('pointerdown', (e) => { if (pop && !pop.contains(e.target) && !e.target.closest('.sccell[data-filter]')) closePop(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closePop(); });
function openSlider(k, cell) {
  const elo = k === 'elo', [min, max] = elo ? ELO : [0, ANY], pc = (x) => (x - min) / (max - min) * 100, name = elo ? 'Lowest Elo' : 'Largest point gap';
  const slider = el('input', { type: 'range', min, max, step: elo ? 10 : 1, className: elo ? 'up' : 'down' }), field = el('input', { type: 'text', inputMode: 'numeric', autocomplete: 'off', maxLength: 3, placeholder: 'Any' });
  slider.setAttribute('aria-label', name); field.setAttribute('aria-label', name);
  pop = el('div', { className: 'scpop' }, el('label', {}, elo ? '' : '≤', field, elo ? '+' : ''), slider, el('div', { className: 'ticks' }, ...(elo ? [300, 400, 500, 600, 700] : [0, 10, 20, 30, ANY]).map((x) => el('span', { style: `left:${pc(x)}%` }, x === ANY ? 'Any' : String(x)))));
  pop.dataset.filter = k; pop.style.setProperty('--c', cell.style.getPropertyValue('--c'));
  const show = () => { const v = SC[k] === null ? ANY : SC[k]; slider.value = v; field.value = SC[k] === null ? '' : v; pop.style.setProperty('--p', pc(v) + '%'); changed(k); };
  slider.oninput = () => {
    const v = Number(slider.value);
    SC[k] = elo || v <= GAP ? v : SC[k] === null && v < ANY ? GAP : null;           // (between 30 and Any there is nothing: the handle goes to the one or the other)
    show();
  };
  field.onchange = () => { const v = parseInt(field.value, 10); SC[k] = elo ? Math.max(ELO[0], Math.min(ELO[1], isNaN(v) ? ELO[0] : v)) : isNaN(v) || v > GAP ? null : Math.max(0, v); show(); };
  field.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); field.onchange(); } };
  show();
  const foot = cell.closest('.scfoot'); foot.append(pop); cell.classList.add('open');
  const mid = cell.offsetLeft + cell.offsetWidth / 2, left = Math.max(0, Math.min(mid - pop.offsetWidth / 2, foot.offsetWidth - pop.offsetWidth));
  pop.style.left = left + 'px'; pop.style.setProperty('--tip', mid - left + 'px');
}

// Maps and dates: a lightbox each.
const win = el('dialog');
let shown = '', month = null;                                                     // (month: the right one of the two months of the date window, counted from year 0)
document.body.append(win);
win.addEventListener('click', (e) => {
  if (e.target === win) { const r = win.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) win.close(); return; }
  const b = e.target.closest('button'); if (!b) return;
  const d = b.dataset;
  if (d.close) { win.close(); return; }
  if (d.pack) {
    holdTop();
    SC.packs[d.pack] = !SC.packs[d.pack];
    for (const { id } of SC.config.maps) if (packOf(id) === d.pack) SC.maps[SC.packs[d.pack] ? 'add' : 'delete'](id);
    if (!SC.maps.size) allMaps();
  } else if (d.only !== undefined) { if (d.only) SC.maps = new Set([d.only]); else allMaps(); }
  else if (d.map) { if (!SC.maps.has(d.map)) SC.maps.add(d.map); else if (SC.maps.size > 1) SC.maps.delete(d.map); }          // (one map always stays chosen)
  else if (d.move) month = Math.min(month + Number(d.move), monthOf(today()));
  else if (d.any) SC.from = SC.to = '';
  else if (d.today) { SC.to = today(); month = monthOf(SC.to); }                        // (Today is only ever the end)
  else if (d.day) pickDay(d.day);
  drawWindow(b);
});
win.addEventListener('change', (e) => {
  const side = e.target.dataset.date; if (!side) return;
  const text = e.target.value.trim(), day = text ? readDay(text) : '';
  if (day === null) { e.target.classList.add('bad'); return; }
  SC[side] = day;
  if (SC.from && SC.to && SC.from > SC.to) [SC.from, SC.to] = [SC.to, SC.from];
  if (day) month = Math.min(monthOf(day) + (side === 'from' ? 1 : 0), monthOf(today()));
  drawWindow();
  if (side === 'from' && day) win.querySelector('[data-date="to"]').focus();
});
win.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.dataset.date) { e.preventDefault(); e.target.blur(); } });
win.addEventListener('wheel', (e) => { const list = shown === 'maps' ? e.target.closest('.scwmaps') : e.target !== win && win; if (!list || list.scrollHeight <= list.clientHeight) e.preventDefault(); }, { passive: false });          // (the page behind stays where it is)
// The windows are centred; one that gets taller or shorter while it is open (a map pack switched on or off) keeps its upper edge, so the switches stay under the mouse.
function holdTop() {
  if (win.style.marginTop) return;
  const top = win.getBoundingClientRect().top / (parseFloat(getComputedStyle(document.body).zoom) || 1);
  win.style.marginTop = top + 'px'; win.style.marginBottom = 'auto';
  win.style.maxHeight = `calc(var(--vh1) * 98 - ${top}px)`;
}
function openWindow(k) { shown = k; win.removeAttribute('style'); if (k === 'date') month = monthOf(SC.to || today()); drawWindow(); win.showModal(); }
function drawWindow(clicked) {
  const top = win.querySelector('.scwmaps')?.scrollTop || 0, attr = clicked && [...clicked.attributes].find((a) => a.name.startsWith('data-'));
  win.className = 'scwin ' + shown; win.setAttribute('aria-label', shown === 'maps' ? 'Map' : 'Date');
  win.innerHTML = '<button type="button" class="x" data-close="1" aria-label="Close">×</button>' + (shown === 'maps' ? mapWindow() : dateWindow());
  const list = win.querySelector('.scwmaps'); if (list) list.scrollTop = top;
  if (attr) win.querySelector(`${clicked.className.includes('code') ? '.code' : ''}[${attr.name}="${attr.value}"]`)?.focus({ preventScroll: true });
  changed(shown);
}
function mapWindow() {
  const packs = [['legacy', 'Legacy Maps', '1–8'], ['mp1', 'Map Pack 1', '9–10'], ['mp2', 'Map Pack 2', '11–14, T1']].map(([k, name, ids]) => `<button type="button" role="switch" aria-checked="${SC.packs[k]}" data-pack="${k}"><span class="sw"></span><b>${name}</b><small>${ids}</small></button>`);
  const tiles = offered().map((id) => { const on = SC.maps.has(id); return `<div class="${on ? 'on' : ''}"><button type="button" class="pic" data-only="${id}" aria-label="Only map ${id}" style="background-image:${mapPicture(id)}"><span>only</span></button><button type="button" class="code" data-map="${id}" role="checkbox" aria-checked="${on}" aria-label="Map ${id}">${id}</button></div>`; });
  return `<div class="scwpacks">${packs.join('')}</div><div class="scwmaps">${tiles.join('')}<div class="${anyMap() ? 'on' : ''}"><button type="button" class="pic q" data-only="" tabindex="-1" aria-hidden="true">?</button><button type="button" class="code" data-only="">Any</button></div></div>`;
}
const monthOf = (day) => +day.slice(0, 4) * 12 + +day.slice(5, 7) - 1;
function pickDay(day) {                                                           // the first click is the start, the second one the end
  if (!SC.from || SC.to) { SC.from = day; SC.to = ''; } else if (day < SC.from) { SC.to = SC.from; SC.from = day; } else SC.to = day;
}
function readDay(text) {                                                          // 2026-12-23 or 23.12.2026; null: not a date
  let m = /^(\d{4})[-./](\d{1,2})[-./](\d{1,2})$/.exec(text);
  if (!m) { const g = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(text); m = g && [text, g[3], g[2], g[1]]; }
  if (!m) return null;
  const day = iso(+m[1], +m[2] - 1, +m[3]), d = new Date(day + 'T00:00:00Z');
  return isNaN(d) || d.toISOString().slice(0, 10) !== day ? null : day > today() ? today() : day;
}
function dateWindow() {
  const last = month >= monthOf(today()), move = (n, sign, name) => `<button type="button" data-move="${n}" aria-label="${name}"${n > 0 && last ? ' disabled' : ''}>${sign}</button>`;
  const field = (side, name) => `<label class="${side}"><span>${name}</span><input data-date="${side}" autocomplete="off" maxlength="10" placeholder="YYYY-MM-DD" value="${SC[side]}"></label>`;
  const end = SC.to || SC.from, daysOf = (n) => new Date(Date.UTC(Math.floor(n / 12), n % 12 + 1, 0)).getUTCDate();
  const page = (n, before, after) => {                                            // (always six whole weeks, so the window keeps its size: the days of the months around it are dimmed)
    const skip = (new Date(Date.UTC(Math.floor(n / 12), n % 12, 1)).getUTCDay() + 6) % 7, name = (m) => `${MONTHS[m % 12]} ${Math.floor(m / 12)}`;
    const day = (_, i) => {
      let m = n, q = i - skip + 1;
      if (q < 1) { m -= 1; q += daysOf(m); } else if (q > daysOf(n)) { q -= daysOf(n); m += 1; }
      const d = iso(Math.floor(m / 12), m % 12, q), on = end && d >= SC.from && d <= end;
      return `<button type="button" data-day="${d}" aria-label="${q} ${name(m)}" class="${m !== n ? 'out' : ''}${on ? ' in' : ''}${d === SC.from ? ' first' : ''}${d === SC.to ? ' last' : ''}"${d > today() ? ' disabled' : ''}>${q}</button>`;
    };
    return `<section><header>${before}<h3>${name(n)}</h3>${after}</header><div class="week">${['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].map((d) => `<i>${d}</i>`).join('')}</div><div class="days">${Array.from({ length: 42 }, day).join('')}</div></section>`;
  };
  return `<div class="range">${field('from', 'From')}<em></em>${field('to', 'To')}<button type="button" class="now" data-today="1">Today</button><button type="button" class="any${SC.from || SC.to ? '' : ' on'}" data-any="1">Any</button></div>`
    + `<div class="months">${page(month - 1, move(-12, '«', 'A year back') + move(-1, '‹', 'A month back'), '<u></u><u></u>')}${page(month, '<u></u><u></u>', move(1, '›', 'A month on') + move(12, '»', 'A year on'))}</div>`;
}
