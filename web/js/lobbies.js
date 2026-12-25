// [module] The Adventure Playground (web/adventure-playground.html, css/playground.css): the open tables and the games in progress of the custom games, and the form "Create a game" (the game mode
// cards, the time panel and eight picture tiles). Anybody can look (no account needed); opening a lobby and, in a lobby, taking a seat or writing in the chat need an account: without one the button asks to log in.
// What the form means for the server: game mode Normal + Map selection Random mirror / Choose / Classic = the engine modes random-mirrored / free-select / original, game mode Ark960 = ark960
// (its map layout is its own); the Rated tile = `rated`; the map pool = `map_options` {pack1, pack2, alt} (owner 2026-12-19);
// the clock (the time panel above the tiles, js/timepanel.js) = `time_control` ({speed} or {start, increment} in seconds, like POST /api/games; the lobby keeps it and hands it to the game).
// A turn-based table (a clock of days) needs nobody on the page: a player can have several of them open, they are in the list as "Your table" (`mine` of a row); the banner is for the real-time lobby.
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
import { letterColor, nameLetter } from '/js/account.js';
import { SHOW_BDW } from '/js/mapopts.js';
import { clockLabel, isTurnBased } from './clocktext.js';
import { onPush, pushReady } from './push.js';
import { createScavenging, findGame, loadScavenging, lookUp, SC, scArt, scBoard } from './scavenging.js';
import { chosenClock, PACE_ICON, placePanel, timePanel } from './timepanel.js';
// The whole page is laid out at 1920 px and zoomed to the window, like the play page (layout.js fitScale), so the band, the panels and the tiles are as big there; below 980 px (the
// single-column layout of playground.css) nothing is zoomed.
const fitPage = () => {
  const root = document.documentElement, w = root.clientWidth, k = w >= 980 ? Math.round(w / 1920 * 10000) / 10000 : 1;
  document.body.style.zoom = k === 1 ? '' : String(k);
  root.style.setProperty('--vh1', window.innerHeight / k / 100 + 'px');
};
fitPage(); addEventListener('resize', fitPage); new ResizeObserver(fitPage).observe(document.documentElement);
const POLL_MS = 5000, SAFETY_MS = 30000;
let account = null, options = { game_modes: [] }, timer = 0, mine = null, waiting = 0, sending = false;          // (mine: the real-time lobby the player sits in; waiting: their turn-based tables)

async function call(path, body) {
  const res = await fetch('/api/lobbies' + path, { method: body === undefined ? 'GET' : 'POST', headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status, code: data.status });
  return data;
}

// ---- pictures: small line icons for the panel heads and the tiles, the hex maps of the mode cards --------------------------------------------------------------------------------------------
const I = (d, c = '#17262B', w = 2.4) => `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICON = {
  open: '<g fill="#17262B" stroke="none"><circle cx="8.3" cy="7" r="4.1"/><path d="M1 20.5a7.3 7.3 0 0 1 14.6 0z"/></g><path d="M19 6.5v7M15.5 10h7" stroke-width="2.7"/>',          // (a player and a plus: somebody waits for an opponent)
  live: '<circle cx="7" cy="14" r="4"/><circle cx="17" cy="14" r="4"/><path d="M11 13h2M5 10l2-5h2l1 5M19 10l-2-5h-2l-1 5"/>',
  new: '<path fill="#17262B" stroke="none" d="M6 3.5Q6 2 7.5 3L21 11Q22.5 12 21 13L7.5 21Q6 22 6 20Z"/>',
  kind: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM7 6H4v2a3 3 0 0 0 3 3M17 6h3v2a3 3 0 0 1-3 3"/>',
  exp: '<path d="M3 14c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 19c2-2 4-2 6 0s4 2 6 0 4-2 6 0M12 4v6M9 7l3-3 3 3"/>',
  lock: '<rect x="5" y="11" width="14" height="9.5" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  peace: '<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',
  promo: '<path fill="#fff" stroke-width="1" d="M15.8 2.8L14.8 9.2L21.2 8.2L16.0 12.0L21.2 15.8L14.8 14.8L15.8 21.2L12.0 16.0L8.2 21.2L9.2 14.8L2.8 15.8L8.0 12.0L2.8 8.2L9.2 9.2L8.2 2.8L12.0 8.0z"/>',          // (the star of the promo cards)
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
const S = { mode: 'ark960', kind: 'rated', exp: 'mw', promo: 'off', peace: 'off', sel: 'mirror', alt: 'replace', p1: 'on', p2: 'on', bdw: 'off', arkmap: '' };
const ONOFF = [['off', 'Disabled'], ['on', 'Enabled']];
const CHOICES = {                                                              // tile key -> [value, text in the big line, text in the strip]
  kind: [['rated', 'Rated'], ['friendly', 'Friendly']],
  exp: [['base', 'Base'], ['mw', 'MW']],
  promo: ONOFF, peace: ONOFF,
  sel: [['mirror', 'Random mirror', 'Random'], ['choose', 'Choose'], ['classic', 'Classic']],
  alt: [['off', '1–8'], ['replace', '1a–8a'], ['include', 'Both']],
  p1: ONOFF, p2: ONOFF, bdw: ONOFF,
};
const TILES = [                                                                // the grid, row by row: key, title, icon, colour, light colour
  ['kind', 'Ranking', 'kind', '#B8860B', '#F4D27A'], ['exp', 'Expansion', 'exp', '#1F67B0', '#8FC6F0'], ['promo', 'Promo Cards', 'promo', '#C75522', '#F29C68'], ['peace', 'Peaceful', 'peace', '#A8456B', '#F5A3C0'],
  ['sel', 'Map selection', 'sel', '#1E8C7E', '#7FE0CF'], ['alt', 'Alternate maps', 'alt', '#4C9A2A', '#B5E37A'], ['p1', 'Map Pack 1', 'pack', '#6C4CC4', '#B8A4F5'], ['p2', 'Map Pack 2', 'pack', '#C0283F', '#FF8FA3'],
  ...(SHOW_BDW ? [['bdw', 'BDW maps', 'pack', '#2F7D5B', '#9FE3C0']] : []),                  // (the fan-map pack: hidden until `SHOW_BDW` in mapopts.js is true)
];
const NORMAL_ENABLED = false;                                                  // (the Normal game mode cannot be chosen for now: set this to true to bring it back)
const MODE_TEXT = { normal: ['Normal', 'Standard rules'], ark960: ['Ark960', 'Random setup'], scavenging: ['Scavenging', 'Replay an old game'] };
const ENGINE = { mirror: 'random-mirrored', choose: 'free-select', classic: 'original' };

const serverModes = () => options.game_modes.map((m) => m.id);
const engineMode = () => (S.mode === 'ark960' ? 'ark960' : ENGINE[S.sel]);
// Ark960: Map selection = Random (one map for both) or Choose (each player picks their own map when the game starts, so the two zoos can differ; Classic is a Normal-game mode)
const arkChoose = () => S.mode === 'ark960' && S.sel === 'choose';

function tileHtml([k, title, ic, c1, c2], index) {
  const lit = (k === 'promo' || k === 'peace' || k === 'p1' || k === 'p2' || k === 'bdw') && S[k] === 'on';
  const strip = CHOICES[k].filter((o) => !(k === 'sel' && S.mode === 'ark960' && o[0] === 'classic')).map(([v, t, short]) => `<button type="button" role="radio" aria-checked="${S[k] === v}" class="${S[k] === v ? 'on' : ''}" data-k="${k}" data-v="${v}">${short || t}</button>`).join('');
  const sceneTransform = index % 2 ? ' transform="translate(270 0) scale(-1 1)"' : '';
  const scene = `<svg class="pg-scene" viewBox="0 0 270 80" preserveAspectRatio="none" aria-hidden="true"><use href="#pg-badge-scene"${sceneTransform}/></svg>`;
  return `<div class="tile${lit ? ' lit' : ''}" data-setting="${k}" style="--tc:${c1};--tc2:${c2}">`
    + `<div class="thd">${scene}<span class="ti">${I(ICON[ic], '#fff', 2.2)}</span><span class="tl">${title}</span></div>`
    + `<div class="tstrip" role="radiogroup" aria-label="${title}">${strip}</div></div>`;
}
function drawScavenging() {
  $('createform').innerHTML = `<div class="pgmodes">${modeCards()}</div><p class="pgmsg" id="pgmsg" role="alert"></p>`;
  $('pgmsg').before(scBoard({ find: () => work(findGame),
    kind: () => { S.kind = S.kind === 'rated' ? 'friendly' : 'rated'; drawForm(); document.querySelector('[data-own="kind"]').focus({ preventScroll: true }); } }, account, { kind: S.kind === 'rated' ? 'Rated' : 'Friendly' }));
  addTimePanel();
  gateCreate();
}
const addTimePanel = () => { $('createform').querySelector('.pgmodes').after(timePanel(options.time_control)); placePanel(); };
const TURN_TABLES = 10;                                                        // (as in live/lobbies.py)
/** Create table is off while the player cannot open one more (one real-time table at a time, `TURN_TABLES` turn-based ones next to it); a hover says why (owner 2026-12-25: no message in the form for it). */
function gateCreate() {
  const turn = isTurnBased(chosenClock());
  const why = !account ? '' : turn ? (waiting >= TURN_TABLES ? `You already have ${TURN_TABLES} turn-based tables open` : '') : mine ? 'You already have a table open' : '';
  $('createnote').textContent = why;
  $('createbtn').disabled = sending || !account || !!why || (S.mode === 'scavenging' && !(SC.game && !SC.busy));
}
async function work(job) {
  if (SC.busy) return;
  SC.busy = true; drawForm();
  let error = '';
  try { await job(); } catch (e) { error = e.status === 401 ? 'Log in to scavenge a game.' : e.message; }
  SC.busy = false; drawForm();
  $('pgmsg').textContent = error;
}

// the large pale symbol at the right edge of a mode card: a die (the random setup), a play sign in a turning arrow (an old game again)
const SYMBOL = {
  ark960: '<g transform="translate(206 74) rotate(16)"><rect x="-48" y="-48" width="96" height="96" rx="20"/><g fill="currentColor" stroke="none"><circle cx="-23" cy="-23" r="8.5"/><circle cx="23" cy="-23" r="8.5"/><circle r="8.5"/><circle cx="-23" cy="23" r="8.5"/><circle cx="23" cy="23" r="8.5"/></g></g>',
  scavenging: '<g transform="translate(228 76) scale(.86)"><path d="M-40 -28A49 49 0 1 1 -48 10"/><path d="M-46 -54L-42 -27L-15 -30"/><path d="M-12 -21L22 0L-12 21Z" fill="currentColor"/></g>',
};
const symbol = (v) => (SYMBOL[v] ? `<span class="mbg"><svg viewBox="0 0 246 138" preserveAspectRatio="xMaxYMid slice" fill="none" stroke="currentColor" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${SYMBOL[v]}</svg></span>` : '');
const modeCards = () => modeCard('normal') + modeCard('ark960') + (SC.config.available ? modeCard('scavenging') : '');
function modeCard(v) {
  const [name, text] = MODE_TEXT[v], ids = serverModes();
  const off = v === 'scavenging' ? false : v === 'ark960' ? !ids.includes('ark960') : !NORMAL_ENABLED || !Object.values(ENGINE).some((m) => ids.includes(m));
  const paused = v === 'normal' && !NORMAL_ENABLED;                                // (not `disabled`, so that it can show its tooltip)
  const button = `<button type="button" class="mc${S.mode === v ? ' on' : ''}${paused ? ' off' : ''}" data-k="mode" data-v="${v}"${paused ? ' aria-disabled="true" aria-describedby="normal-mode-note"' : off ? ' disabled' : ''}>${symbol(v)}${v === 'scavenging' ? scArt() : hexes(v === 'ark960')}<span class="t"><b>${name}</b><span>${text}</span></span>`
    + `<span class="ck">${I('<path d="M5 12.5l4.5 4.5L19 7"/>', '#fff', 3)}</span>${paused ? `<span class="lock">${I(ICON.lock, 'currentColor', 2.2)}</span>` : ''}</button>`;
  const note = paused ? '<span id="normal-mode-note" class="mode-tooltip" role="tooltip">Normal games are not available right now.</span>' : '';
  return `<div class="mode-option">${button}${note}</div>`;
}

function drawForm() {
  if (S.mode === 'scavenging') { drawScavenging(); return; }
  gateCreate();
  $('createform').innerHTML = `<div class="pgmodes">${modeCards()}</div><div class="tiles">${TILES.map(tileHtml).join('')}</div>`
    + `<p class="pgmsg" id="pgmsg" role="alert"></p>`;
  addTimePanel();
}

// ---- the lists --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const letter = (name) => el('span', { className: 'av', style: `background:${letterColor(name)}` }, nameLetter(name));
const avatar = (name, url) => {                                                    // (the player's picture, else the letter)
  if (!url) return letter(name);
  const img = el('img', { className: 'av', src: url, alt: '' });
  img.onerror = () => img.replaceWith(letter(name));
  return img;
};
const named = (name, elo) => (elo == null ? [name] : [name, el('span', { className: 'elo' }, ' (' + elo + ')')]);          // a player's name with the Elo in brackets
const emptyOpen = () => {
  const d = el('div', { className: 'empty' });
  d.innerHTML = '<svg class="empty-table" width="68" height="57" viewBox="0 0 64 54" aria-hidden="true"><ellipse cx="32" cy="46" rx="13" ry="4" fill="#5fa9da"/><path d="M32 24V45" stroke="#9bd4fb" stroke-width="6" stroke-linecap="round"/><path d="M5 15v4c0 5 12 9 27 9s27-4 27-9v-4z" fill="#5fa9da"/><ellipse cx="32" cy="15" rx="27" ry="9" fill="#cfeafe"/></svg><div><b>No open tables yet</b>Create a table and it shows up here.</div>';
  return d;
};

const clockIcon = (t) => { const s = el('span', { className: 'pace ' + (isTurnBased(t) ? 'pt' : 'pl') }); s.innerHTML = I(PACE_ICON[isTurnBased(t) ? 'turn' : 'live'], 'currentColor'); return s; };
/** The mode as the lists name it: Ark960 and Scavenging, every other one is a Normal game (owner 2026-12-24). */
const modeName = (label) => (['Ark960', 'Scavenging'].includes(label) ? label : 'Normal');
/** The line of a table: Base / MW, the clock with its sign (a stopwatch, or a calendar for a turn-based game), Rated / Friendly, joined by dots. Nothing else (owner 2026-12-24): the rest is on the table's own page. */
const whatLine = (before, clock, rated) => el('div', { className: 'what' }, before.map((x) => x + ' · ').join(''), ...(clock ? [clockIcon(clock), clockLabel(clock) + ' · '] : []), rated ? 'Rated' : 'Friendly');
const expansion = (mw) => (mw ? 'MW' : 'Base');

function render(all) {
  const lobbies = [...all].sort((x, y) => !!y.mine - !!x.mine);                   // (the player's own tables first)
  const box = $('rows');
  $('opencount').textContent = lobbies.length ? lobbies.length + ' waiting' : '';
  if (!lobbies.length) { box.replaceChildren(emptyOpen()); return; }
  box.replaceChildren(...lobbies.map((l) => {
    const what = l.scavenge && !l.scavenge.players.length ? [] : [expansion(l.marine_worlds)];          // (an old game whose log nobody has fetched yet: the site does not know its expansion)
    const seats = el('span', { className: 'seats' }, ...Array.from({ length: l.seats || 2 }, (_, i) => el('i', { className: i < l.players ? 'f' : '' })));
    return el('div', { className: 'tr' }, avatar(l.host, l.avatar_url),
      el('div', {}, el('div', { className: 'who' }, ...named(l.host, l.elo), el('span', { className: 'sep' }, ' · '), el('em', {}, modeName(l.mode_label))), whatLine(what, l.time_control, l.rated)),
      seats, el('a', { href: '/lobby.html?id=' + encodeURIComponent(l.id), className: 'btn' }, l.mine ? 'Your table' : l.full ? 'View' : 'Join'));       // (opening a lobby does not seat you: you take an empty seat there)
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
  $('games').replaceChildren(...games.map((g) => el('div', { className: 'tr' }, avatar(g.players[0] || '?', g.avatar_url),          // (a caster asks at the table itself: cast.js `requestCast`)
    el('div', {}, el('div', { className: 'who' }, ...g.players.flatMap((n, i) => [...(i ? [' vs '] : []), ...named(n, (g.elos || [])[i])])), whatLine([modeName(g.mode_label), expansion(g.marine_worlds)], g.time_control, g.rated)),
    el('a', { href: '/play.html?game=' + encodeURIComponent(g.game_id), className: 'btn' }, g.mine ? 'Your game' : 'Spectate'))));
}

async function refresh() {
  clearTimeout(timer);
  try {
    const d = await call('');
    mine = account ? d.mine : null;
    waiting = account ? d.lobbies.filter((l) => l.mine && isTurnBased(l.time_control)).length : 0;
    $('mine').hidden = !mine;
    gateCreate();
    $('minebtn').onclick = () => { location.href = '/lobby.html?id=' + encodeURIComponent(mine); };
    render(d.lobbies);
    renderGames(d.games || []);
  } catch (e) { $('rows').replaceChildren(el('p', { className: 'errline' }, e.status === 404 ? 'The Adventure Playground is not available here.' : e.message)); }
  if (!document.hidden) timer = setTimeout(refresh, pushReady() ? SAFETY_MS : POLL_MS);       // (with the push socket the hub says when the list changed)
}
onPush('list', () => refresh());
document.addEventListener('visibilitychange', () => { if (!document.hidden) { refresh(); waitForLog(); } });

function setAccount(a) {
  account = a;
  if ($('createbtn')) { if (S.mode === 'scavenging' && $('createform').children.length) drawForm(); else gateCreate(); $('createbtn').textContent = a ? 'Create table' : 'Log in to create a table'; }
  refresh();
}

async function boot() {
  $('ic-new').innerHTML = I(ICON.new); $('ic-open').innerHTML = I(ICON.open); $('ic-live').innerHTML = I(ICON.live);
  options = await fetch('/api/live/options').then((r) => (r.ok ? r.json() : Promise.reject(r))).catch(() => ({ game_modes: [] }));          // (live games off: 404, read as no options)
  options.game_modes = options.game_modes.filter((m) => ['original', 'random-mirrored', 'free-select', 'ark960'].includes(m.id));             // (the modes that can be played from a lobby)
  await loadScavenging();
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
  const wanted = new URLSearchParams(location.search).get('scavenge');             // (a link to a game)
  if (wanted && SC.config.available) { S.mode = 'scavenging'; SC.id = wanted; history.replaceState(null, '', location.pathname); }
  drawForm();
  form.addEventListener('click', (e) => {
    const o = e.target.closest('[data-k]');
    if (!o || o.disabled) return;
    e.preventDefault();
    if (o.classList.contains('off')) return;
    const {k, v} = o.dataset;
    S[k] = v;
    drawForm();
    form.querySelector(`[data-k="${k}"][data-v="${v}"]`)?.focus({preventScroll: true});
  });
  form.addEventListener('pace-changed', gateCreate);
  form.addEventListener('change', (e) => {
    const k = e.target.dataset && e.target.dataset.sc;
    if (k === 'id' && e.target.value.trim()) { const v = e.target.value; work(() => lookUp(v)); }
  });
  form.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.dataset && e.target.dataset.sc === 'id') { e.preventDefault(); e.target.blur(); } });          // (Enter looks the game up, it does not open the table)
  form.onsubmit = async (e) => {
    e.preventDefault();
    $('pgmsg').textContent = ''; sending = true; gateCreate();
    try {
      if (S.mode === 'scavenging') {
        const v = await createScavenging({ rated: S.kind === 'rated', time_control: chosenClock() });
        location.href = '/lobby.html?id=' + encodeURIComponent(v.id);
        return;
      }
      const body = { game_mode: engineMode(), marine_worlds: S.exp === 'mw', promo_cards: S.promo === 'on', peaceful: S.peace === 'on', map_options: { pack1: S.p1 === 'on', pack2: S.p2 === 'on', alt: S.alt, ...(SHOW_BDW ? { bdw: S.bdw === 'on' } : {}) }, rated: S.kind === 'rated', time_control: chosenClock() };
      if (arkChoose()) body.ark_map = 'choose';                        // (each player picks their own map when the game starts)
      const v = await call('', body);
      location.href = '/lobby.html?id=' + encodeURIComponent(v.id);
    } catch (err) {
      sending = false; gateCreate();
      if (['in_lobby', 'too_many'].includes(err.code)) refresh(); else $('pgmsg').textContent = err.message;          // (a table opened in another tab a moment ago: the button goes off)
    }
  };
  document.addEventListener('account-changed', (e) => setAccount(e.detail));
  const me = await fetch('/api/auth/me').then((r) => (r.ok ? r.json() : null)).catch(() => null);
  setAccount(me && me.account ? me.account : null);
  if (wanted && SC.config.available) { if (account) work(() => lookUp(wanted)); else $('pgmsg').textContent = 'Log in to scavenge a game.'; }
}
boot();
