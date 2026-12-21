// [module] The Adventure Playground (web/adventure-playground.html, css/playground.css): the open tables and the games in progress of the custom games, and the form "Create a game" (the game mode
// cards and eight picture tiles). Anybody can look (no account needed); opening a lobby and, in a lobby, taking a seat or writing in the chat need an account: without one the button asks to log in.
// What the form means for the server: game mode Normal + Map selection Random mirror / Choose / Classic = the engine modes random-mirrored / free-select / original, game mode Ark960 = ark960
// (its map layout and its clock are its own, so those two tiles are locked); the Rated tile = `rated`; the map pool = `map_options` {pack1, pack2, alt} (owner 2026-12-19);
// the clock = `time_control` ({speed} or {start, increment} in seconds, like POST /api/games; the lobby keeps it and hands it to the game).
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
import { mapOptionTags, SHOW_BDW } from '/js/mapopts.js';
import { onPush, pushReady } from './push.js';
// The whole page is laid out at 1920 px and zoomed to the window, like the play page (layout.js fitScale), so the band, the panels and the tiles are as big there; below 980 px (the
// single-column layout of playground.css) nothing is zoomed.
const fitPage = () => {
  const root = document.documentElement, w = root.clientWidth, k = w >= 980 ? Math.round(w / 1920 * 10000) / 10000 : 1;
  document.body.style.zoom = k === 1 ? '' : String(k);
  root.style.setProperty('--vh1', window.innerHeight / k / 100 + 'px');
};
fitPage(); addEventListener('resize', fitPage); new ResizeObserver(fitPage).observe(document.documentElement);
const POLL_MS = 5000, SAFETY_MS = 30000;
let account = null, options = { game_modes: [] }, timer = 0, mine = null;

async function call(path, body) {
  const res = await fetch('/api/lobbies' + path, { method: body === undefined ? 'GET' : 'POST', headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}

// ---- pictures: small line icons for the panel heads and the tiles, the hex maps of the mode cards --------------------------------------------------------------------------------------------
const I = (d, c = '#17262B', w = 2.4) => `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICON = {
  open: '<path d="M4 10h16M6 10l-2 8M18 10l2 8M3 14h18M8 6h8"/>',
  live: '<circle cx="7" cy="14" r="4"/><circle cx="17" cy="14" r="4"/><path d="M11 13h2M5 10l2-5h2l1 5M19 10l-2-5h-2l-1 5"/>',
  new: '<path fill="#17262B" stroke="none" d="M6 3.5Q6 2 7.5 3L21 11Q22.5 12 21 13L7.5 21Q6 22 6 20Z"/>',
  kind: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM7 6H4v2a3 3 0 0 0 3 3M17 6h3v2a3 3 0 0 1-3 3"/>',
  exp: '<path d="M3 14c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 19c2-2 4-2 6 0s4 2 6 0 4-2 6 0M12 4v6M9 7l3-3 3 3"/>',
  clock: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l3 2M10 2h4"/>',
  peace: '<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',
  sel: '<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r="1.2" fill="#fff"/><circle cx="15" cy="15" r="1.2" fill="#fff"/><circle cx="15" cy="9" r="1.2" fill="#fff"/><circle cx="9" cy="15" r="1.2" fill="#fff"/>',
  alt: '<path d="M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z"/>',
  pack: '<path d="M8 4l4 2.3v4.6L8 13.2 4 10.9V6.3zM16 4l4 2.3v4.6l-4 2.3-4-2.3V6.3zM12 11l4 2.3v4.6L12 20.2 8 17.9v-4.6z"/>',
};
const NORMAL_BONUSES = [0, 3, 11];
const ARK960_BONUS_FRAMES = [[1, 3, 11, 17], [2, 5, 10, 16], [4, 6, 12, 15]];
function hexes(shuffle) {
  const radius = 14, width = radius * Math.sqrt(3);
  const position = index => {
    const row = Math.floor(index / 5);
    return [13 + (index % 5 + (row % 2 ? .5 : 0)) * width, 16 + row * radius * 1.5];
  };
  const terrain = Array.from({ length: 20 }, (_, index) => {
    const [x, y] = position(index);
    const points = Array.from({ length: 6 }, (_, point) => {
      const angle = point * Math.PI / 3 - Math.PI / 2;
      return (x + radius * Math.cos(angle)).toFixed(1) + ',' + (y + radius * Math.sin(angle)).toFixed(1);
    }).join(' ');
    const water = index === 8 || index === 9;
    const rock = (index % 5 + Math.floor(index / 5)) % 5 === 0;
    return `<polygon points="${points}" fill="${water ? '#3B86C4' : rock ? '#927D69' : '#5FA36A'}" stroke="#0B3D49" stroke-width="2"/>`;
  }).join('');
  const dots = layout => layout.map(index => {
    const [x, y] = position(index);
    return `<circle cx="${x.toFixed(1)}" cy="${y}" r="5.5" fill="#F4B63F" stroke="#17262B" stroke-width="2"/>`;
  }).join('');
  const bonuses = shuffle
    ? ARK960_BONUS_FRAMES.map((layout, frame) => `<g class="ark-bonus-frame" style="--frame-delay: ${-frame * 1.6}s">${dots(layout)}</g>`).join('')
    : dots(NORMAL_BONUSES);
  return `<svg viewBox="0 0 120 102" aria-hidden="true">${terrain}${bonuses}</svg>`;
}

// ---- the form ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const S = { mode: 'ark960', kind: 'rated', exp: 'mw', clock: 'normal', start: 10, inc: 30, peace: 'off', sel: 'mirror', alt: 'replace', p1: 'on', p2: 'on', bdw: 'off', arkmap: '' };
const ONOFF = [['off', 'Disabled'], ['on', 'Enabled']];
const CHOICES = {                                                              // tile key -> [value, text in the big line, text in the strip]
  kind: [['rated', 'Rated'], ['friendly', 'Friendly']],
  exp: [['base', 'Base'], ['mw', 'MW']],
  clock: [['fast', 'Fast'], ['normal', 'Normal'], ['custom', 'Custom']],
  peace: ONOFF,
  sel: [['mirror', 'Random mirror', 'Random'], ['choose', 'Choose'], ['classic', 'Classic']],
  alt: [['off', '1–8'], ['replace', '1a–8a'], ['include', 'Both']],
  p1: ONOFF, p2: ONOFF, bdw: ONOFF,
};
const TILES = [                                                                // the grid, row by row: key, title, icon, colour, light colour
  ['clock', 'Clock', 'clock', '#D9541A', '#FFA066'], ['kind', 'Ranking', 'kind', '#B8860B', '#F4D27A'], ['exp', 'Expansion', 'exp', '#1F67B0', '#8FC6F0'], ['peace', 'Peaceful', 'peace', '#B83AB0', '#F0A0EA'],
  ['sel', 'Map selection', 'sel', '#1E8C7E', '#7FE0CF'], ['alt', 'Alternate maps', 'alt', '#4C9A2A', '#B5E37A'], ['p1', 'Map Pack 1', 'pack', '#6C4CC4', '#B8A4F5'], ['p2', 'Map Pack 2', 'pack', '#C0283F', '#FF8FA3'],
  ...(SHOW_BDW ? [['bdw', 'BDW maps', 'pack', '#2F7D5B', '#9FE3C0']] : []),                  // (the fan-map pack: hidden until `SHOW_BDW` in mapopts.js is true)
];
const NORMAL_ENABLED = false;                                                  // (the Normal game mode cannot be chosen for now: set this to true to bring it back)
const MODE_TEXT = { normal: ['Normal', 'Standard rules'], ark960: ['Ark960', 'Bonuses on random hexes'] };
const ENGINE = { mirror: 'random-mirrored', choose: 'free-select', classic: 'original' };

const serverModes = () => options.game_modes.map((m) => m.id);
const arkMode = () => options.game_modes.find((m) => m.id === 'ark960');
const engineMode = () => (S.mode === 'ark960' ? 'ark960' : ENGINE[S.sel]);
const tcOpts = () => options.time_control || { presets: [], start_range: [300, 3600], increment_range: [0, 120] };
const presets = () => { const p = {}; for (const x of tcOpts().presets || []) p[x.id] = [x.start, x.increment]; return { fast: [300, 20], normal: [600, 30], ...p }; };
const fmtClock = (start, inc) => `${start / 60} min + ${inc} s`;
const clockOf = (t) => { if (!t) return ''; const [s, i] = t.speed ? (presets()[t.speed] || [0, 0]) : [t.start, t.increment]; return s ? fmtClock(s, i) : ''; };
const ARK960_FIXED_CLOCK = false;                                                // (Ark960 has its own clock on the server unless the lobby sends one: the lobby does, so the choice is free)
const fixedClock = () => { const f = ARK960_FIXED_CLOCK && S.mode === 'ark960' && (arkMode() || {}).fixed_time_control; return f ? (typeof f.start === 'number' && typeof f.increment === 'number' ? fmtClock(f.start > 1000 ? f.start / 1000 : f.start, f.increment > 1000 ? f.increment / 1000 : f.increment) : 'Set by Ark960') : null; };
const locked = (k) => k === 'clock' && fixedClock() !== null;
// Ark960: Map selection = Random (one map for both) or Choose (each player picks their own map when the game starts, so the two zoos can differ; Classic is a Normal-game mode)
const arkChoose = () => S.mode === 'ark960' && S.sel === 'choose';

function tileHtml([k, title, ic, c1, c2], index) {
  const lock = locked(k);
  const lit = (k === 'peace' || k === 'p1' || k === 'p2' || k === 'bdw') && S[k] === 'on';
  const strip = CHOICES[k].filter((o) => !(k === 'sel' && S.mode === 'ark960' && o[0] === 'classic')).map(([v, t, short]) => `<button type="button" role="radio" aria-checked="${S[k] === v}" class="${S[k] === v ? 'on' : ''}" data-k="${k}" data-v="${v}"${lock ? ' disabled' : ''}${k === 'clock' && v === 'custom' ? ' aria-haspopup="dialog"' : ''}>${short || t}</button>`).join('');
  const sceneTransform = index % 2 ? ' transform="translate(270 0) scale(-1 1)"' : '';
  const scene = `<svg class="pg-scene" viewBox="0 0 270 80" preserveAspectRatio="none" aria-hidden="true"><use href="#pg-badge-scene"${sceneTransform}/></svg>`;
  const clockValue = k === 'clock' ? clockReadout() : '';
  return `<div class="tile${lit ? ' lit' : ''}${lock ? ' locked' : ''}" data-setting="${k}" style="--tc:${c1};--tc2:${c2}">`
    + `<div class="thd">${scene}<span class="ti">${I(ICON[ic], '#fff', 2.2)}${clockValue}</span><span class="tl">${title}</span></div>`
    + `<div class="tstrip" role="radiogroup" aria-label="${title}">${strip}</div></div>`;
}
function modeCard(v) {
  const [name, text] = MODE_TEXT[v], ids = serverModes();
  const off = v === 'ark960' ? !ids.includes('ark960') : !NORMAL_ENABLED || !Object.values(ENGINE).some((m) => ids.includes(m));
  const paused = v === 'normal' && !NORMAL_ENABLED;                                // (not `disabled`, so that it can show its tooltip)
  const button = `<button type="button" class="mc${S.mode === v ? ' on' : ''}${paused ? ' off' : ''}" data-k="mode" data-v="${v}"${paused ? ' aria-disabled="true" aria-describedby="normal-mode-note"' : off ? ' disabled' : ''}>${hexes(v === 'ark960')}<span class="t"><b>${name}</b><span>${text}</span></span>`
    + `<span class="ck">${I('<path d="M5 12.5l4.5 4.5L19 7"/>', '#fff', 3)}</span></button>`;
  const note = paused ? '<span id="normal-mode-note" class="mode-tooltip" role="tooltip">Normal games are not available right now.</span>' : '';
  return `<div class="mode-option">${button}${note}</div>`;
}

function clockReadout() {
  const fixed = fixedClock();
  if (fixed !== null) return `<span class="clock-readout">${fixed}</span>`;
  const [start, increment] = S.clock === 'custom' ? [S.start * 60, S.inc] : presets()[S.clock];
  return `<span class="clock-readout" role="status" aria-label="${fmtClock(start, increment)} per player"><span>${start / 60}<i>m</i></span><b>+</b><span>${increment}<i>s</i></span></span>`;
}

const editor = el('dialog', {className: 'clock-editor'});
editor.setAttribute('aria-labelledby', 'clock-editor-title');
document.body.append(editor);
window.addEventListener('resize', positionEditor);
window.addEventListener('scroll', positionEditor, {passive: true});

function timeField(id, label, min, max, value, unit) {
 const input = el('input', {id,type:'number',min,max,step:1,value,required:true})
 const adjust = (direction, symbol, action) => {
  const button = el('button', {className:'adjust',type:'button',onclick:() => input.stepUp(direction)}, symbol)
  button.setAttribute('aria-label', action + ' ' + label)
  return button
 }
 input.setAttribute('aria-label', label + ' in ' + (unit === 'min' ? 'minutes' : 'seconds'))
 return {input, row:el('div', {className:'clock-editor-field'},
  el('label', {htmlFor:id}, label),
  el('div', {className:'digits'}, adjust(-1,'−','Decrease'),
   el('span', {className:'clock-entry'}, input, el('span', {}, unit)), adjust(1,'+','Increase')))}
}

function positionEditor() {
 if (!editor.open) return
 const listing = document.querySelector('#listing')
 const column = listing.parentElement
 const bounds = column.getBoundingClientRect()
 const formBounds = document.querySelector('#createform').getBoundingClientRect()
 const alongside = bounds.width >= 300 && bounds.left >= formBounds.right
 const zoom = Number(getComputedStyle(document.body).zoom) || 1
 const width = Math.min(426, (alongside ? bounds.width - 16 : innerWidth - 24) / zoom)
 const centerX = alongside ? bounds.left + bounds.width / 2 : innerWidth / 2
 editor.style.setProperty('--clock-width', width + 'px')
 const halfHeight = editor.getBoundingClientRect().height / 2
 const centerY = alongside ? bounds.top + bounds.height / 2 : innerHeight / 2
 const y = Math.max(12 + halfHeight, Math.min(centerY, innerHeight - 12 - halfHeight))
 editor.style.setProperty('--clock-x', (centerX / zoom) + 'px')
 editor.style.setProperty('--clock-y', (y / zoom) + 'px')
}

function openClockEditor() {
 const {start_range: [minStart, maxStart], increment_range: [minIncrement, maxIncrement]} = tcOpts()
 const time = timeField('editor-start','Time', Math.ceil(minStart / 60), Math.floor(maxStart / 60), S.start, 'min')
 const increment = timeField('editor-increment','Increment', minIncrement, maxIncrement, S.inc, 's')
 const form = el('form', {method:'dialog'})
 form.append(time.row, increment.row, el('div', {className:'clock-editor-actions'},
  el('button', {type:'button',onclick:() => editor.close()}, 'Cancel'),
  el('button', {type:'submit',className:'clock-apply'}, 'Use custom time')))
 form.onsubmit = event => {
  event.preventDefault()
  S.start = time.input.valueAsNumber
  S.inc = increment.input.valueAsNumber
  S.clock = 'custom'
  editor.close()
  drawForm()
  document.querySelector('[data-k="clock"][data-v="custom"]').focus()
 }
 editor.replaceChildren(el('h2', {id:'clock-editor-title'}, 'Custom clock'), form)
 editor.showModal()
 positionEditor()
}

function drawForm() {
  $('createform').innerHTML = `<div class="pgmodes">${modeCard('normal')}${modeCard('ark960')}</div><div class="tiles">${TILES.map(tileHtml).join('')}</div>`
    + `<p class="pgmsg" id="pgmsg" role="alert"></p>`;
}
function timeControl() {
  if (fixedClock() !== null) return undefined;
  return S.clock === 'custom' ? { start: S.start * 60, increment: S.inc } : { speed: S.clock };
}

// ---- the lists --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const AV = ['#F4B63F', '#6FD3A8', '#9EC9F2', '#F0A6CF', '#F2B59E', '#C5ADF2', '#B5E37A'];
const avatar = (name) => el('span', { className: 'av', style: `background:${AV[[...String(name)].reduce((a, c) => a + c.charCodeAt(0), 0) % AV.length]}` }, (String(name)[0] || '?').toUpperCase());
const emptyOpen = () => {
  const d = el('div', { className: 'empty' });
  d.innerHTML = '<svg class="empty-bench" width="60" height="50" viewBox="0 0 64 54" aria-hidden="true"><path fill="#6fd3a8" d="M13 13h38a4 4 0 0 1 4 4v3a4 4 0 0 1-4 4H13a4 4 0 0 1-4-4v-3a4 4 0 0 1 4-4Z"/>    <path d="M16 24v4m32-4v4M13 36v9m38-9v9" stroke="#6fd3a8" stroke-width="4" stroke-linecap="round"/>    <path fill="#9fe6c8" d="M10 28h44a4 4 0 0 1 0 8H10a4 4 0 0 1 0-8Z"/></svg><div><b>No open tables yet</b>Create a table and it shows up here.</div>';
  return d;
};

function render(lobbies) {
  const box = $('rows');
  $('opencount').textContent = lobbies.length ? lobbies.length + ' waiting' : '';
  if (!lobbies.length) { box.replaceChildren(emptyOpen()); return; }
  box.replaceChildren(...lobbies.map((l) => {
    const what = [l.marine_worlds ? 'Marine Worlds' : 'Base game', ...(l.peaceful ? ['Peaceful'] : []), ...mapOptionTags(l.map_options), ...(clockOf(l.time_control) ? [clockOf(l.time_control)] : []), l.rated ? 'Rated' : 'Friendly'].join(' · ');
    const seats = el('span', { className: 'seats' }, ...Array.from({ length: l.seats || 2 }, (_, i) => el('i', { className: i < l.players ? 'f' : '' })));
    return el('div', { className: 'tr' }, avatar(l.host),
      el('div', {}, el('div', { className: 'who' }, l.host, el('em', {}, l.mode_label + (l.map ? ': ' + l.map : ''))), el('div', { className: 'what' }, what)),
      seats, el('a', { href: '/lobby.html?id=' + encodeURIComponent(l.id), className: 'btn' }, l.full ? 'View' : 'Join'));       // (opening a lobby does not seat you: you take an empty seat there)
  }));
}

function emptySpectateIcon() {
  const icon = el('span', {className: 'empty-spectate'});
  icon.setAttribute('aria-hidden', 'true');
  icon.innerHTML = '<svg width="60" height="50" viewBox="0 0 64 54" aria-hidden="true"><path d="M31 31v5m0-2-9 12m9-12 9 12" fill="none" stroke="#f3a8ca" stroke-width="3.8" stroke-linecap="round" stroke-linejoin="round"/>    <path d="M10 31l4 7 11-6-4-7z" fill="#cd79a6"/>    <path d="M17 25l29-16 7 12-29 16z" fill="#f3a8ca"/>    <path d="M43 10l7-4a2 2 0 0 1 2.7.7l7 12a2 2 0 0 1-.7 2.7l-7 4z" fill="#f9bed8"/></svg>';
  return icon;
}

function renderGames(games) {                                                     // the games in progress: anybody may watch, a player of one gets the link back into it
  $('livecount').textContent = games.length ? games.length + ' live' : '';
  if (!games.length) { $('games').replaceChildren(el('div', { className: 'empty' }, emptySpectateIcon(), el('div', {}, el('b', {}, 'No live games right now'), 'Games that are being played show up here.'))); return; }
  const elo = (g) => (g.elo == null ? '' : ' · Elo ' + g.elo);
  $('games').replaceChildren(...games.map((g) => {
    const what = [g.mode_label, g.marine_worlds ? 'Marine Worlds' : 'Base game', g.rated ? 'Rated' : 'Friendly'].join(' · ') + elo(g);
    const cast = !g.mine && account && Array.isArray(account.roles) && account.roles.includes('caster')        // (a caster asks both players to let them in: cast.js, `?castreq=1`)
      ? el('a', { href: '/play.html?game=' + encodeURIComponent(g.game_id) + '&castreq=1', className: 'btn', title: 'Both players are asked; the caster view opens once both accept' }, 'Request to cast') : el('span');
    return el('div', { className: 'tr' }, avatar(g.players[0] || '?'), el('div', {}, el('div', { className: 'who' }, g.players.join(' vs ')), el('div', { className: 'what' }, what)), cast,
      el('a', { href: '/play.html?game=' + encodeURIComponent(g.game_id), className: 'btn' }, g.mine ? 'Your game' : 'Spectate'));
  }));
}

async function refresh() {
  clearTimeout(timer);
  try {
    const d = await call('');
    mine = account ? d.mine : null;
    $('mine').hidden = !mine;
    $('minebtn').onclick = () => { location.href = '/lobby.html?id=' + encodeURIComponent(mine); };
    render(d.lobbies);
    renderGames(d.games || []);
  } catch (e) { $('rows').replaceChildren(el('p', { className: 'errline' }, e.status === 404 ? 'The Adventure Playground is not available here.' : e.message)); }
  if (!document.hidden) timer = setTimeout(refresh, pushReady() ? SAFETY_MS : POLL_MS);       // (with the push socket the hub says when the list changed)
}
onPush('list', () => refresh());
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });

function setAccount(a) {
  account = a;
  if ($('createbtn')) { $('createbtn').disabled = !a; $('createbtn').textContent = a ? 'Create table' : 'Log in to create a table'; }
  refresh();
}

async function boot() {
  $('ic-new').innerHTML = I(ICON.new); $('ic-open').innerHTML = I(ICON.open); $('ic-live').innerHTML = I(ICON.live);
  options = await fetch('/api/live/options').then((r) => (r.ok ? r.json() : Promise.reject(r))).catch(() => ({ game_modes: [] }));          // (live games off: 404, read as no options)
  options.game_modes = options.game_modes.filter((m) => ['original', 'random-mirrored', 'free-select', 'ark960'].includes(m.id));             // (the modes that can be played from a lobby)
  $('creating').hidden = !options.game_modes.length;                              // (a server without live games has no mode to offer: no form, the list says the playground is not available)
  const ids = serverModes();
  if (!ids.includes(ENGINE[S.sel])) S.sel = Object.keys(ENGINE).find((k) => ids.includes(ENGINE[k])) || S.sel;
  if ((!NORMAL_ENABLED || !Object.values(ENGINE).some((m) => ids.includes(m))) && ids.includes('ark960')) S.mode = 'ark960';
  const form = $('createform');
  const resetTooltip = event => event.target.closest?.('.mode-option')?.classList.remove('tooltip-dismissed');
  form.addEventListener('focusin', resetTooltip);
  form.addEventListener('pointerenter', resetTooltip, true);
  form.addEventListener('keydown', event => {
    if (event.key === 'Escape') event.target.closest('.mode-option')?.classList.add('tooltip-dismissed');
  });
  const guide = $('ark960-guide');
  const fitGuide = () => {
    const zoom = parseFloat(getComputedStyle(document.body).zoom) || 1;
    guide.style.zoom = String(1 / zoom);
    guide.style.setProperty('--ark-dialog-width', Math.min(780, innerWidth - 24) + 'px');
    guide.style.setProperty('--ark-dialog-height', (innerHeight - 24) + 'px');
  };
  $('ark960-help').addEventListener('click', () => {
    fitGuide();
    guide.showModal();
  });
  addEventListener('resize', () => {
    if (guide.open) requestAnimationFrame(fitGuide);
  });
  drawForm();
  form.addEventListener('click', (e) => {
    const o = e.target.closest('[data-k]');
    if (!o || o.disabled) return;
    e.preventDefault();
    if (o.classList.contains('off')) return;
    if (o.dataset.k === 'clock' && o.dataset.v === 'custom') {
      openClockEditor();
      return;
    }
    const {k, v} = o.dataset;
    S[k] = v;
    drawForm();
    form.querySelector(`[data-k="${k}"][data-v="${v}"]`)?.focus({preventScroll: true});
  });
  form.onsubmit = async (e) => {
    e.preventDefault();
    $('pgmsg').textContent = ''; $('createbtn').disabled = true;
    try {
      const body = { game_mode: engineMode(), marine_worlds: S.exp === 'mw', peaceful: S.peace === 'on', map_options: { pack1: S.p1 === 'on', pack2: S.p2 === 'on', alt: S.alt, ...(SHOW_BDW ? { bdw: S.bdw === 'on' } : {}) }, rated: S.kind === 'rated' };
      if (arkChoose()) body.ark_map = 'choose';                        // (each player picks their own map when the game starts)
      const tc = timeControl(); if (tc) body.time_control = tc;
      const v = await call('', body);
      location.href = '/lobby.html?id=' + encodeURIComponent(v.id);
    } catch (err) { $('pgmsg').textContent = err.message; $('createbtn').disabled = !account; }
  };
  document.addEventListener('account-changed', (e) => setAccount(e.detail));
  const me = await fetch('/api/auth/me').then((r) => (r.ok ? r.json() : null)).catch(() => null);
  setAccount(me && me.account ? me.account : null);
}
boot();
