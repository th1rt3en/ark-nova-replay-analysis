// [module] The lobby of a tournament series (web/match.html?id=TM12, docs/casting_plan.md section 4), in the look of a custom game's lobby (lobby.js; the shared parts: lobby-parts.js): the time above
// the seats, the casters above the series chat. The two seats belong to the two players of the series: their names are there from the start and only they can sit down. A seat is renewed every 30 s
// while the page is open and lapses after 2 minutes; whoever sits can click Ready, and when both are ready the game starts and the page goes to the table. A tab per game of the series: the
// game to play now is the active one, and when it is over the page moves on to the next (`m.next`). The time is for every game of the series still to play, set by either player, binding for nobody (it is there for the casters).
// GET /api/matches/<id>, POST .../seat {on}, .../ready {ready}, /api/series/<id>/time {time}. Everything is drawn as text. The casters who signed up (`m.casters`) are given to
// the players, the casters and the admins only, null for anybody else.
// The map procedure of the series (`m.maps`, tournaments/mapproc.py; null for random maps, which are drawn when the game starts): a panel below the lobby with the bans, the maps of this game and
// the step it waits for (ban / blind pick / offer / take), POST .../map_step {kind, maps, side}; an admin can make the step for a player (side) or set the maps, POST .../maps {a, b, reason}.
import { fromLocalInput, localTime, toLocalInput } from './localtime.js';
import { drawRules, drawSeat } from './lobby-parts.js';
import { mountChat } from './chat.js';
import { onPush, pushReady } from './push.js';
import { byMap } from './maporder.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
let id = new URLSearchParams(location.search).get('id') || '';
const RENEW_MS = 30000, POLL_MS = 5000, SAFETY_MS = 60000;      // (every 5 s without the push socket; with it the hub says when the match or its series changed)
let m = null, seated = false, renewTimer = null, busy = false;

async function api(method, path, body) {
  const res = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}
async function call(method, path, body) {
  const v = await api(method, '/matches/' + encodeURIComponent(id) + path, body);
  if (v.maps && /^random/.test(v.maps.type || '')) v.maps = null;           // (random maps are drawn when the game starts: nothing to choose, nothing to show before)
  return v;
}
const say = (text) => { $('msg').textContent = text || ''; };
const table = (game) => '/play.html?game=' + encodeURIComponent(game);
const name = (side) => m.players[side].username;
const otherOf = (side) => (side === 'a' ? 'b' : 'a');
const live = () => ['open', 'waiting'].includes(m.status);
const sitting = (side) => !!((m.seated || {})[side] || m.ready[side]);
const mapsPending = () => !!m.maps && (!!m.maps.step || !(m.maps.game || {}).maps);
const canSit = () => m.status === 'open' && m.venue !== 'bga' && !mapsPending();
const logIn = () => { const b = document.querySelector('#acctbar button'); if (b) b.click(); };

function render() {
  const a = name('a'), b = name('b'), you = m.you || {}, s = m.series;
  const code = s ? s.code || s.id : m.id;
  document.title = `${code} ${a} – ${b} - Park Nova`;
  $('title').textContent = m.tournament.name || 'Tournament';
  if (m.tournament.id) $('back').href = '/tournament?id=' + encodeURIComponent(m.tournament.id);
  $('players').replaceChildren(s ? 'Series ' : 'Match ', el('span', { className: 'code' }, code));
  drawTabs(s);
  drawSeats(you);
  drawActions(you);
  drawTime(you);
  drawCasters(you);
  drawTiles();
  renderMaps(a, b, you);
  renderBga(a, b, you);
  $('more').hidden = $('mapbox').hidden && $('bgabox').hidden;
  drawChat(you);
}

// ---- a tab per game: the game to play now is the active one, the others cannot be opened (the page moves on by itself: `load`)
function drawTabs(s) {
  const games = (s && s.matches) || [];
  $('games').hidden = games.length < 2;
  $('games').replaceChildren(...games.map((g) => {
    const on = g.id === m.id, tab = el('button', { type: 'button', role: 'tab', disabled: !on }, `Game ${g.game_no}`);
    tab.setAttribute('aria-selected', String(on));
    return tab;
  }));
}

// ---- the seats and the button -----------------------------------------------------------------------------------------------------------------
let seatsKey = '';
function drawSeats(you) {
  const visitor = !window.arkAccount, r = m.result, playing = ['starting', 'started'].includes(m.status);
  const key = JSON.stringify([m.players, m.ready, m.seated, m.status, r, you.side, visitor, canSit()]);
  if (key === seatsKey) return;                                             // (redrawn only when something changed: a button keeps the focus)
  seatsKey = key;
  $('seats').replaceChildren(...['a', 'b'].map((side, index) => {
    const p = m.players[side], sits = sitting(side) || playing || !!r, mine = you.side === side;
    const at = r ? (r.players || []).findIndex((x) => x.account_id === p.id) : -1, points = at < 0 ? null : r.players[at].score;
    const text = r ? [r.winner == null ? 'Draw' : r.winner === at ? 'Won' : 'Lost', points != null ? `${points} ${Math.abs(points) === 1 ? 'point' : 'points'}` : '']
      : [playing ? 'Playing' : m.ready[side] ? 'Ready' : sits ? 'Seated' : 'Not seated yet', mine ? 'You' : ''];
    const seat = drawSeat({ index, username: p.username, avatar_url: p.avatar_url, elo: p.elo, account_id: sits && !r ? p.id : null, online: true }, text.filter(Boolean).join(' · '));
    seat.classList.toggle('free', !sits);
    if (r && r.winner === at && at >= 0) seat.classList.add('won');
    if (!sits && canSit() && (mine || visitor)) {
      const take = el('button', { type: 'button', className: 'quiet join' }, mine ? 'Take your seat' : 'Take this seat');
      take.onclick = () => { if (!mine) { say(`Log in as ${p.username} to take this seat.`); logIn(); return; } sit(true); };
      seat.append(el('div', { className: 'seat-action' }, take));
    }
    return seat;
  }));
}

const HOW = { points: 'on points', true_tie: 'on a true tie (the player who went second wins)', conceded: 'by concession', overtime: 'on time', admin: 'set by an admin', bga: 'on BGA', default: 'by default' };
const GAME_STATUS = { cancelled: 'This game was cancelled.', not_needed: 'The series was decided before this game.' };
function drawActions(you) {
  const out = [], go = $('createbtn'), note = (t) => out.push(el('span', { className: 'note' }, t)), link = (t, href, away) => out.push(el('a', { href, ...(away ? { target: '_blank', rel: 'noopener' } : {}) }, t));
  let next = null;
  if (m.status === 'started' && m.game_id) next = [you.side ? 'Go to your table' : 'Watch the game', table(m.game_id)];
  if (m.result) {
    const r = m.result;
    note(`${r.winner == null ? 'A draw' : `${r.players[r.winner].username} won`} ${HOW[r.outcome] || ''}${r.outcome === 'admin' && r.admin && r.admin.reason ? ` (${r.admin.reason})` : ''}`.trim() + '.');
    if (r.bga_url) link('BGA table', r.bga_url, true);
    if (r.result_url) link('Stats', r.result_url);
    if (r.replay_url) link('Replay', r.replay_url);
  } else if (m.status === 'starting' || busy === 'start') note('Setting up the table…');
  else if (GAME_STATUS[m.status]) note(GAME_STATUS[m.status]);
  else if (m.status === 'waiting') note('The game before this one comes first.');
  else if (m.status === 'open') {
    if (m.venue === 'bga') note('This game is played on BGA: report its table below.');
    else if (mapsPending()) note('Ban or pick your maps below first.');
    else if (you.side && sitting(you.side)) {
      out.push(el('button', { type: 'button', className: 'quiet leave', onclick: () => sit(false) }, 'Leave seat'));
    } else if (!window.arkAccount) note('Log in to take your seat.');
  }
  $('actions').replaceChildren(...out);
  drawReady(you);
  go.hidden = !next;
  if (next) { go.textContent = next[0]; go.href = next[1]; }
}

// Ready: a dot per player, filled with a tick when that player has clicked it, as in the action card draft; both ready = the game starts. Only a player who sits can click it.
function drawReady(you) {
  const b = $('readybtn'), show = !!you.side && canSit() && busy !== 'start', mine = show && m.ready[you.side];
  b.hidden = !show;
  if (!show) return;
  b.disabled = !sitting(you.side) || mine;
  b.classList.toggle('waiting', mine);
  $('readylabel').textContent = mine ? 'Waiting…' : 'Ready';
  ['a', 'b'].forEach((side, k) => $('readydots').children[k].classList.toggle('ok', !!m.ready[side]));
  b.setAttribute('aria-label', `${mine ? 'You are ready' : 'Ready'}. ${name(otherOf(you.side))} is ${m.ready[otherOf(you.side)] ? 'ready' : 'not ready yet'}.`);
}
$('readybtn').onclick = async () => {
  if (busy) return;
  busy = m.ready[otherOf(m.you.side)] ? 'start' : 'ready';
  say(''); drawActions(m.you);
  await send('/ready', { ready: true });
  busy = false;
  if (m) render();
};

async function send(path, body) {
  try {
    m = await call('POST', path, body);
    if (toTable()) return;
    render();
  } catch (e) { stopSeat(); say(e.message); load(true); }
}
function toTable() {                                                       // (whoever sat here when the game started goes to the table by itself)
  if (!seated || m.status !== 'started' || !m.game_id) return false;
  location.href = table(m.game_id);
  return true;
}
function stopSeat() { seated = false; clearInterval(renewTimer); renewTimer = null; }
async function sit(on) {
  if (busy) return;
  busy = 'seat';
  say(''); stopSeat(); seated = on;
  if (on) renewTimer = setInterval(() => send('/seat', { on: true }), RENEW_MS);       // (a seat, and the Ready with it, lapses after 2 minutes without a renewal: a player who left does not start a game)
  await send('/seat', { on });
  busy = false;
  if (m) render();
}

// ---- the time: either player (or an admin) sets it, it counts at once and binds nobody: it tells the casters when the game is planned -----------------------
let editing = false;
function drawTime(you) {
  const t = m.time, by = ['a', 'b'].find((x) => m.players[x].id === t.set_by), can = you.can_set_time && live(), over = t.at && Date.now() - new Date(t.at).getTime() > 2 * 3600 * 1000;
  const form = can && (!t.at || editing);
  $('time').textContent = t.at ? localTime(t.at) : live() ? 'No time set yet' : 'No time was set';
  $('timenote').textContent = !live() ? '' : over ? 'This time has passed.' : t.at ? `Set by ${by ? (by === you.side ? 'you' : name(by)) : 'an admin'}` : can ? 'Tells the casters when you plan to play.' : '';
  if (form && $('timeform').hidden) $('when').value = toLocalInput(t.at);
  $('timeform').hidden = !form;
  $('timeback').hidden = $('cleartime').hidden = !t.at;
  $('timeedit').hidden = !(can && t.at && !editing);
}
async function sendTime(time) {                                            // (one time for every game of the series still to play)
  say('');
  try {
    if (m.series) await api('POST', `/series/${encodeURIComponent(m.series.id)}/time`, { time }); else await call('POST', '/time', { time });
    editing = false; $('when').value = '';
  } catch (e) { say(e.message); }
  load(true);
}
$('timeedit').onclick = () => { editing = true; drawTime(m.you); $('when').focus(); };
$('timeback').onclick = () => { editing = false; drawTime(m.you); };
$('timeform').onsubmit = (e) => {
  e.preventDefault();
  const at = fromLocalInput($('when').value);
  if (!at) say('Choose a day and a time.');
  else if (new Date(at) < new Date()) say('This time has passed: choose a later one.');
  else sendTime(at);
};
$('cleartime').onclick = () => sendTime(null);

// ---- the casters, the settings, the chat ---------------------------------------------------------------------------------------------------------
function drawCasters(you) {
  const ok = m.cast_by || [], waiting = (m.casters || []).filter((c) => c.status !== 'approved').map((c) => c.username);
  $('casters').replaceChildren(...(ok.length ? [el('b', {}, ok.join(', '))] : waiting.length ? [] : [el('b', { className: 'none' }, 'No casters yet')]),
    ...(waiting.length ? [el('span', { className: 'wait' }, `${ok.length ? ' ' : ''}${waiting.join(', ')} (not approved yet)`)] : []));
  $('cursornote').hidden = !(you.side && ok.length);                       // (a player's cursor goes to the casters, docs/casting_plan.md 7.5)
  $('cursornote').textContent = 'They see your cursor. Do not watch their stream.';
}
const MAP_RULE = { fixed: 'Fixed map', random_each: 'Random · one each', sydney: 'Sydney system', darwin: 'Darwin system', free_pick: 'Each player picks', admin: 'Set by an admin' };
const MODES = { ark960: 'Ark960', original: 'Normal', 'random-mirrored': 'Same Map Random', 'free-select': 'Free Select', 'custom-map': 'Custom map' };          // (only when the server does not name it)
let tilesKey = '';
function drawTiles() {
  const s = m.settings || {}, rules = s.rules || {}, key = JSON.stringify([s, m.mode_label, m.series && m.series.map_rule]);
  if (key === tilesKey) return;
  tilesKey = key;
  drawRules({ mode: s.game_mode, mode_label: m.mode_label || MODES[s.game_mode] || 'Ark Nova', time_control: s.time_control === 'none' ? null : s.time_control || { speed: 'normal' }, rated: true, marine_worlds: s.marine_worlds, promo_cards: !!s.promo_cards,
    map_options: { ...(s.map_options || {}), ...(s.bdw_maps ? { bdw: true } : {}) }, peaceful: s.peaceful, map_text: m.series ? MAP_RULE[m.series.map_rule] : '' });
  const dd = $('ruleset').querySelectorAll('dd');
  if (s.marine_worlds === 'coin') dd[2].textContent = 'Coin flip';         // (shown when the game before has ended)
  const special = [(rules.upgrade_order || []).length && `Upgrade ${rules.upgrade_order.join(', then ')} first`, (rules.no_upgrade || []).length && `No upgrade: ${rules.no_upgrade.join(', ')}`].filter(Boolean);
  if (special.length) {
    const tile = $('ruleset').lastElementChild.cloneNode(true);
    tile.querySelector('dt').textContent = 'Special rule'; tile.querySelector('dd').textContent = special.join(' · ');
    $('ruleset').append(tile);
  }
}
let chatKey = '', chat = null;
function drawChat(you) {
  const ok = !!m.series && !!(you.side || you.admin), key = `${ok}|${(window.arkAccount || {}).username || ''}|${m.series ? m.series.id : ''}`;
  if (key === chatKey) return;
  chatKey = key;
  if (chat) { chat.stop(); chat = null; }
  if (ok) {                                                                 // (the series chat: its two players and the admins)
    chat = mountChat($('serieschat'), { kind: 'series', id: m.series.id, me: () => (window.arkAccount ? { name: window.arkAccount.username, kind: m.you.side ? 'player' : 'admin', seat: m.you.side ? (m.you.side === 'a' ? 0 : 1) : null } : null) });
    return;
  }
  $('serieschat').replaceChildren(el('p', { className: 'private' }, 'Only the two players and the admins can read this chat.'));
}

// a game played on BGA (the venue "bga", docs/tournament_bga_play.md): the report form, the report that waits for the other player, confirm / dispute / take back
function renderBga(a, b, you) {
  const on = m.venue === 'bga' && !m.tournament.archived;
  $('bgabox').hidden = !on || !(you.can_report || m.report);
  if ($('bgabox').hidden) return;
  const rep = m.report;
  const kids = [];
  if (rep) {
    const by = m.players[rep.by_side] ? m.players[rep.by_side].username : 'An admin';
    const won = rep.winner === 'draw' ? 'a draw' : `${m.players[rep.winner].username} won`;
    const pts = rep.scores ? ` (${rep.scores.a}-${rep.scores.b})` : '';
    kids.push(el('p', {}, `${by} reported BGA table `, el('a', { href: 'https://boardgamearena.com/table?table=' + rep.table, target: '_blank', rel: 'noopener' }, rep.table), `: ${won}${pts}. `,
      rep.status === 'disputed' ? el('b', {}, `Disputed${rep.dispute ? ': ' + rep.dispute : ''} — an admin settles it.`) : 'Waiting for the other player.'));
    const row = el('p', { className: 'rowbtns' });
    if (you.can_answer) {
      row.append(el('button', { type: 'button', className: 'go', onclick: () => answer(true) }, 'Confirm'), ' ');
      if (you.side) row.append(el('button', { type: 'button', className: 'gh', onclick: () => { const why = prompt('What is wrong with this report?'); if (why !== null) answer(false, why); } }, 'Dispute'));
    }
    if (you.can_withdraw) row.append(el('button', { type: 'button', className: 'gh', onclick: () => answer(false) }, 'Take my report back'));
    if (row.childNodes.length) kids.push(row);
  }
  $('bgareport').replaceChildren(...kids);
  const form = you.can_report && (!rep || you.admin);
  $('bgaform').hidden = !form;
  $('bgareason').hidden = !you.admin;
  $('bgareason').required = !!you.admin && m.status === 'finished';
  const key = `${a}|${b}`;
  if ($('bgawinner').dataset.key !== key) {
    $('bgawinner').dataset.key = key;
    $('bgawinner').replaceChildren(el('option', { value: '' }, 'BGA knows it'), el('option', { value: 'a' }, a), el('option', { value: 'b' }, b), el('option', { value: 'draw' }, 'a draw'));
  }
}
async function answer(accept, reason) {
  try { m = await call('POST', '/bga_answer', { accept, reason: reason || null }); render(); say(''); } catch (err) { say(err.message); }
}
$('bgaform').onsubmit = async (e) => {
  e.preventDefault();
  const sa = $('bgasa').value, sb = $('bgasb').value;
  const body = { table: $('bgatable').value, winner: $('bgawinner').value || null, scores: sa !== '' && sb !== '' ? { a: Number(sa), b: Number(sb) } : null, reason: $('bgareason').value || null };
  try { m = await call('POST', '/bga_report', body); $('bgatable').value = ''; render(); say(''); } catch (err) { say(err.message); }
};

const PROC = { fixed: 'Fixed map', random_mirror: 'Random map, the same for both', random_each: 'A random map for each player', sydney: 'Sydney system (blind picks, reverse rematch)',
  darwin: 'Darwin system (one player offers two maps, the other takes one)', free_pick: 'Each player picks a map', admin: 'The admin sets the maps' };
const HOW_MAP = { fixed: 'fixed', random: 'drawn at random', mirror: 'both picked it: a mirror game', asymmetric: 'different picks: the next game is the reverse rematch', rematch: 'the reverse rematch',
  offer: 'offered and taken', pick: 'picked', admin: 'set by the admin', override: 'set by an admin' };
const VERB = { ban: 'ban a map', pick: 'pick a map (blind: hidden until both have picked)', offer: 'offer two maps', take: 'take one of the two maps on offer' };
let mapKey = '';

function renderMaps(a, b, you) {
  const mp = m.maps;
  $('mapbox').hidden = !mp;
  if (!mp) return;
  const nm = (x) => (mp.names && mp.names[x] && mp.names[x] !== x ? `${x} ${mp.names[x]}` : x);
  const who = (side) => m.players[side].username;
  $('mapproc').textContent = [PROC[mp.type] || mp.type, mp.white && `White: ${who(mp.white)}`].filter(Boolean).join(' · ');
  const bans = (mp.bans || []).map((x) => `${nm(x.map)} (${x.by === 'random' ? 'drawn' : who(x.by)})`);
  $('mapbans').textContent = [bans.length && `Banned: ${bans.join(', ')}`, mp.played && mp.played.length && `Played: ${mp.played.map(nm).join(', ')}`].filter(Boolean).join(' · ');
  const g = mp.game || {};
  $('mapgame').textContent = g.maps ? `This game: ${a} on ${nm(g.maps.a)}, ${b} on ${nm(g.maps.b)} (${HOW_MAP[g.how] || g.how})`
    : g.offer ? `On offer: ${byMap(g.offer).map(nm).join(' and ')}` : g.your_pick ? `Your pick: ${nm(g.your_pick)} (hidden from ${who(you.side === 'a' ? 'b' : 'a')} until they pick)` : '';
  const st = mp.step;
  const sides = st ? (st.side ? [st.side] : st.sides || []) : [];
  const mine = st && you.side && sides.includes(you.side);
  const forPlayer = st && you.admin && st.kind !== 'admin';
  $('mapstep').textContent = !st ? '' : st.kind === 'admin' ? 'Waiting for the admin to set the maps.'
    : mine ? `Your turn: ${VERB[st.kind]}.` : `Waiting for ${sides.map(who).join(' and ')} to ${VERB[st.kind]}.`;
  const key = JSON.stringify([st, mp.available, you.side, you.admin]);
  if (key !== mapKey) {                                                // (redrawn only when the step changes: the poll would reset a choice being made)
    mapKey = key;
    const form = $('mapform');
    form.replaceChildren();
    if (mine || forPlayer) {
      const opts = byMap(st.kind === 'take' ? st.offer : mp.available || []);
      const pick = () => el('select', {}, ...opts.map((x) => el('option', { value: x }, nm(x))));
      const s1 = pick(), s2 = st.kind === 'offer' ? pick() : null;
      if (s2 && opts.length > 1) s2.selectedIndex = 1;
      const side = forPlayer ? el('select', {}, ...sides.map((x) => el('option', { value: x }, `for ${who(x)}`))) : null;
      form.append(...[side, s1, s2, el('button', { type: 'submit', className: 'go' }, { ban: 'Ban', pick: 'Pick', offer: 'Offer', take: 'Take' }[st.kind])].filter(Boolean));
      form.onsubmit = async (e) => {
        e.preventDefault();
        const body = { kind: st.kind, maps: s2 ? [s1.value, s2.value] : s1.value, ...(side ? { side: side.value } : {}) };
        try { m = await call('POST', '/map_step', body); say(''); render(); } catch (err) { say(err.message); }
      };
    }
    form.hidden = !(mine || forPlayer);
    const adm = you.admin && ['open', 'waiting'].includes(m.status) && mp.choices && mp.game !== undefined;
    $('mapadmin').hidden = !adm;
    if (adm) {
      const all = byMap(mp.choices);
      $('mapaname').textContent = a; $('mapbname').textContent = b;
      for (const sel of [$('mapa'), $('mapb')]) sel.replaceChildren(...all.map((x) => el('option', { value: x }, nm(x))));
    }
  }
}
$('mapadmin').onsubmit = async (e) => {
  e.preventDefault();
  try { m = await call('POST', '/maps', { a: $('mapa').value, b: $('mapb').value, reason: $('mapreason').value || null }); say(''); mapKey = ''; render(); } catch (err) { say(err.message); }
};

async function load(keep = false) {
  try {
    m = await call('GET', '');
    $('matchbox').hidden = false; $('gone').hidden = true;
    if (!keep && !busy) say('');
    if (toTable()) return;
    if (m.next && m.next.id !== id) {                                      // (this game is over, or its turn has not come: the lobby shows the game to play now)
      stopSeat(); id = m.next.id; history.replaceState(null, '', '/match?id=' + encodeURIComponent(id));
      return load(keep);
    }
    if (!['open', 'starting'].includes(m.status)) stopSeat();
    render();
  } catch (e) {
    if (!e.status) console.error(e);
    if (m && e.status !== 404) { say(e.message); return; }
    $('matchbox').hidden = true; $('gone').hidden = false; $('gone').textContent = e.status === 404 ? 'There is no such series.' : e.message;
  }
}
const away = () => document.hidden && !seated;                              // (a player who sits is taken to the table even when the page is in the background)

document.addEventListener('account-changed', () => { seatsKey = ''; load(); });
window.addEventListener('pagehide', () => {                      // (leaving the page takes the seat back at once; else it lapses after 2 minutes)
  if (seated) fetch('/api/matches/' + encodeURIComponent(id) + '/seat', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: '{"on":false}' }).catch(() => {});
});
window.addEventListener('pageshow', (e) => { if (e.persisted) { stopSeat(); load(); } });          // (back from another page: the seat was given up when leaving)

if (!id) { $('gone').hidden = false; $('gone').textContent = 'There is no such series.'; }
else {
  load();
  let pushedMatch = '', pushedSeries = '';
  let last = Date.now();
  const listen = () => {
    if (id !== pushedMatch) { pushedMatch = id; onPush('match:' + id, () => { if (!away()) load(true); }); }
    if (m && m.series && m.series.id !== pushedSeries) { pushedSeries = m.series.id; onPush('series:' + pushedSeries, () => { if (!away()) load(true); }); }
  };
  listen();
  setInterval(() => {
    listen();
    if (away() || Date.now() - last < (pushReady() ? SAFETY_MS : POLL_MS) - 100) return;
    last = Date.now(); load(true);
  }, POLL_MS);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { last = Date.now(); load(true); } });
}
