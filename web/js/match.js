// [module] The page of a tournament match (web/match.html?id=TM12, docs/casting_plan.md section 4): who plays, the series, the time (in the reader's own time zone; every time
// needs both players' confirmation), Ready (renewed every 30 s while the page is open; the game starts when both are ready and the page goes to the table), the result.
// The casters who signed up (`m.casters`: given to the players, the casters and the admins only, null for anybody else).
// GET /api/matches/<id>, POST .../time {time}, .../confirm_time {time}, .../ready {ready}. Everything is drawn as text.
// The map procedure of the series (`m.maps`, tournaments/mapproc.py): the bans, the maps of this game, the step it waits for (ban / blind pick / offer / take) with a map
// chooser for the player whose step it is, POST .../map_step {kind, maps, side}; an admin can make the step for a player (side) or set the maps, POST .../maps {a, b, reason}.
import { fromLocalInput, localTime, toLocalInput } from './localtime.js';
import { mountChat } from './chat.js';
import { scheduleBlock } from './timeslots.js';
import { onPush, pushReady } from './push.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const id = new URLSearchParams(location.search).get('id') || '';
const RENEW_MS = 30000, POLL_MS = 5000, SAFETY_MS = 60000;      // (every 5 s without the push socket; with it the hub says when the match or its series changed)
let m = null, wantReady = false, renewTimer = null;

async function call(method, path, body) {
  const res = await fetch('/api/matches/' + encodeURIComponent(id) + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}
const say = (text) => { $('msg').textContent = text || ''; };
const STATUS = { open: 'Open: it can be played whenever both players are ready.', waiting: 'Waiting for the game before it in the series.', starting: 'Starting…',
  started: 'Being played.', finished: 'Finished.', cancelled: 'Cancelled.', not_needed: 'Not needed: the series was decided before this game.' };

function render() {
  const a = m.players.a.username, b = m.players.b.username, you = m.you || {};
  document.title = `${m.id} ${a} – ${b} - Park Nova`;
  $('title').textContent = `${m.tournament.name || 'Tournament'}: ${m.id}`;
  $('sub').textContent = m.label || '';
  $('players').textContent = `${a} against ${b}`;
  const av = ['a', 'b'].filter((x) => m.players[x].availability).map((x) => `${m.players[x].username} can play: ${m.players[x].availability}`);
  $('time').title = av.join('\n');
  $('availline').textContent = av.join(' · ');
  $('seriesline').textContent = m.series ? `Game ${m.series.game_no} of the series ${m.series.id} (${m.series.format}), score ${m.series.score.a}-${m.series.score.b}` : '';
  $('status').textContent = STATUS[m.status] || m.status;
  const s = m.settings || {};
  $('settings').textContent = [s.game_mode && `Mode ${s.game_mode}`, s.marine_worlds === 'coin' ? 'Marine Worlds or not: a coin flip, shown when the game before ends' : s.marine_worlds === true && 'Marine Worlds', s.peaceful && 'Peaceful mode', s.rules && (s.rules.upgrade_order || []).length && `Upgrade ${s.rules.upgrade_order.join(', then ')} first`, s.rules && (s.rules.no_upgrade || []).length && `No upgrade: ${s.rules.no_upgrade.join(', ')}`, s.time_control === 'none' ? 'No clock' : s.time_control && 'Own time control',
    s.first_player === 'player_a' ? `${a} goes first in game 1` : s.first_player === 'white' ? 'White goes first in game 1' : 'First player drawn by chance'].filter(Boolean).join(' · ');

  const t = m.time;
  if (!t.at) $('time').textContent = 'No time set.';
  else {
    const who = (side) => (t.confirmed[side] ? '✓ ' : '… ') + m.players[side].username;
    $('time').textContent = `${localTime(t.at)} — ${t.agreed ? 'agreed' : 'proposed'} (${who('a')}, ${who('b')})`;
  }
  $('timeform').hidden = !you.can_set_time;
  if (you.can_set_time && document.activeElement !== $('when')) $('when').value = toLocalInput(t.at);
  $('confirm').hidden = !(you.side && t.at && !t.confirmed[you.side] && ['open', 'waiting'].includes(m.status));

  drawSched(you);
  renderMaps(a, b, you);
  renderBga(a, b, you);
  $('playbox').hidden = !you.can_ready;
  const other = you.side === 'a' ? 'b' : 'a';
  if (you.can_ready) {
    $('readyline').textContent = `You: ${m.ready[you.side] ? 'ready' : 'not ready'} · ${m.players[other].username}: ${m.ready[other] ? 'ready' : 'not ready'}`;
    $('ready').textContent = wantReady ? 'Not ready any more' : 'I am ready';
  }
  $('gameline').replaceChildren();
  if (m.game_id && m.status === 'started') {
    $('gameline').append(you.side ? el('a', { className: 'btnlink', href: '/play.html?game=' + encodeURIComponent(m.game_id) }, 'Go to your table')
      : el('a', { className: 'btnlink', href: '/play.html?game=' + encodeURIComponent(m.game_id) }, 'Watch the game'));
  }
  const castBy = m.cast_by || [];                                          // (the approved casters: public, owner 2026-12-17)
  $('castby').hidden = !castBy.length;
  $('castby').textContent = castBy.length ? `Cast by ${castBy.join(', ')}` : '';
  $('castbox').hidden = !Array.isArray(m.casters);
  $('cursornote').hidden = !you.side;                                      // (a player's cursor goes to the casters, docs/casting_plan.md 7.5)
  if (Array.isArray(m.casters)) {
    $('casters').replaceChildren(...(m.casters.length ? m.casters.map((c) => el('li', {}, `${c.username}: ${c.status === 'approved' ? 'approved' : 'waiting for approval'}${c.series ? ' (whole series)' : ''}`))
      : [el('li', { className: 'muted' }, 'Nobody yet.')]));
  }
  $('allgames').hidden = !m.series;
  const chatOk = m.series && (you.side || you.admin);                       // (the series chat: its two players and the admins)
  $('chatbox').hidden = !chatOk;
  if (chatOk && chatFor !== m.series.id) { chatFor = m.series.id; mountChat($('serieschat'), { kind: 'series', id: m.series.id }); }
  const r = m.result;
  $('result').replaceChildren();
  if (r) {
    const win = r.winner === null || r.winner === undefined ? 'A draw' : `${r.players[r.winner].username} won`;
    const how = { points: 'on points', true_tie: 'on a true tie (the player who went second wins)', conceded: 'by concession', overtime: 'on time', admin: 'set by an admin',
      bga: r.reported && r.reported.by === 'archive' ? 'on BGA (from the organizers\u2019 sheet)' : `on BGA${r.reported && r.reported.verified ? ' (checked against BGA)' : r.reported && r.reported.auto ? ' (not answered in 48 hours)' : r.reported && r.reported.by_admin ? ' (reported by an admin)' : ' (confirmed by the other player)'}`,
      default: 'by default' }[r.outcome] || '';
    const why = r.outcome === 'admin' && r.admin && r.admin.reason ? ` (${r.admin.reason})` : '';
    $('result').append(el('h2', {}, 'Result'), el('p', {}, `${win} ${how}${why}: ${r.players.map((p) => `${p.username} ${p.score ?? '–'}`).join(' · ')}`),
      r.replay_url || r.bga_url || r.result_url ? el('p', {}, ...[r.bga_url ? el('a', { href: r.bga_url, target: '_blank', rel: 'noopener' }, `BGA table ${r.game_id}`) : null,
        r.result_url ? el('a', { href: r.result_url }, 'Result') : null, r.replay_url ? el('a', { href: r.replay_url }, 'Replay') : null].filter(Boolean).flatMap((a, i) => i ? [' · ', a] : [a])) : '');
  }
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
    const row = el('p', {});
    if (you.can_answer) {
      row.append(el('button', { type: 'button', className: 'go', onclick: () => answer(true) }, 'Confirm'), ' ');
      if (you.side) row.append(el('button', { type: 'button', className: 'danger', onclick: () => { const why = prompt('What is wrong with this report?'); if (why !== null) answer(false, why); } }, 'Dispute'));
    }
    if (you.can_withdraw) row.append(el('button', { type: 'button', onclick: () => answer(false) }, 'Take my report back'));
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
const HOW = { fixed: 'fixed', random: 'drawn at random', mirror: 'both picked it: a mirror game', asymmetric: 'different picks: the next game is the reverse rematch', rematch: 'the reverse rematch',
  offer: 'offered and taken', pick: 'picked', admin: 'set by the admin', override: 'set by an admin' };
const VERB = { ban: 'ban a map', pick: 'pick a map (blind: hidden until both have picked)', offer: 'offer two maps', take: 'take one of the two maps on offer' };
let mapKey = '';
// the series' scheduler for its players (js/timeslots.js): the proposal with Accept and the times both are free; asked again when the time changes, at most once a minute otherwise
let schedKey = '', schedAt = 0;
async function drawSched(you) {
  const box = $('schedline');
  if (!m.series || !you.side || !['open', 'waiting'].includes(m.status)) { box.hidden = true; return; }
  const key = JSON.stringify([m.series.id, m.time]);
  if (key === schedKey && Date.now() - schedAt < 60000) return;
  schedKey = key; schedAt = Date.now();
  try {
    const res = await fetch('/api/series/' + encodeURIComponent(m.series.id) + '/schedule', { cache: 'no-store' });
    if (!res.ok) { box.hidden = true; return; }
    const sch = await res.json();
    const other = you.side === 'a' ? 'b' : 'a';
    const block = scheduleBlock({ series: m.series.id, side: you.side, opponent: m.players[other].username, format: m.series.format, schedule: sch }, { onChange: () => { schedKey = ''; load(); }, say });
    const link = el('a', { href: '/tournament?id=' + encodeURIComponent(m.tournament.id) }, 'Your play times');
    box.replaceChildren(block, el('p', { className: 'muted small' }, 'Suggested times come from the play times both of you published on the tournament page: ', link, '.'));
    box.hidden = false;
  } catch (e) { box.hidden = true; }
}
let chatFor = '';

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
  $('mapgame').textContent = g.maps ? `This game: ${a} on ${nm(g.maps.a)}, ${b} on ${nm(g.maps.b)} (${HOW[g.how] || g.how})`
    : g.offer ? `On offer: ${g.offer.map(nm).join(' and ')}` : g.your_pick ? `Your pick: ${nm(g.your_pick)} (hidden from ${who(you.side === 'a' ? 'b' : 'a')} until they pick)` : '';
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
      const opts = st.kind === 'take' ? st.offer : mp.available || [];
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
      const all = mp.choices;
      for (const sel of [$('mapa'), $('mapb')]) sel.replaceChildren(...all.map((x) => el('option', { value: x }, nm(x))));
    }
  }
}
$('mapadmin').onsubmit = async (e) => {
  e.preventDefault();
  try { m = await call('POST', '/maps', { a: $('mapa').value, b: $('mapb').value, reason: $('mapreason').value || null }); say(''); mapKey = ''; render(); } catch (err) { say(err.message); }
};

async function load() {
  try {
    m = await call('GET', '');
    $('box').hidden = false;
    say('');
    if (m.status === 'started' && m.game_id && m.you && m.you.side && wantReady) { location.href = '/play.html?game=' + encodeURIComponent(m.game_id); return; }
    if (m.status !== 'open') stopReady();
    render();
  } catch (e) { say(e.status === 404 ? 'No such match.' : e.message); }
}

async function sendReady(on) {
  try {
    m = await call('POST', '/ready', { ready: on });
    if (on && m.status === 'started' && m.game_id) { location.href = '/play.html?game=' + encodeURIComponent(m.game_id); return; }
    render();
  } catch (e) { say(e.message); stopReady(); }
}
function stopReady() { wantReady = false; clearInterval(renewTimer); renewTimer = null; }

$('ready').onclick = () => {
  wantReady = !wantReady;
  clearInterval(renewTimer);
  if (wantReady) renewTimer = setInterval(() => sendReady(true), RENEW_MS);           // (a Ready lapses after 2 minutes without a renewal: a player who left does not start a game)
  sendReady(wantReady);
};
$('timeform').onsubmit = async (e) => {
  e.preventDefault();
  const at = fromLocalInput($('when').value);
  if (!at) { say('Choose a day and a time.'); return; }
  try {
    if ($('seriestime').checked && m.series) {
      const res = await fetch('/api/series/' + encodeURIComponent(m.series.id) + '/time', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ time: at }), cache: 'no-store' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.message || 'Something went wrong.');
      m = await call('GET', '');
    } else m = await call('POST', '/time', { time: at });
    render(); say('');
  } catch (err) { say(err.message); }
};
$('cleartime').onclick = async () => { try { m = await call('POST', '/time', { time: null }); render(); } catch (err) { say(err.message); } };
$('confirm').onclick = async () => { try { m = await call('POST', '/confirm_time', { time: m.time.at }); render(); } catch (err) { say(err.message); load(); } };
document.addEventListener('account-changed', load);
window.addEventListener('pagehide', () => {                      // (leaving the page takes the Ready back at once; else it lapses after 2 minutes)
  if (wantReady) fetch('/api/matches/' + encodeURIComponent(id) + '/ready', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: '{"ready":false}' }).catch(() => {});
});

if (!id) say('No match id in the address.');
else {
  load();
  onPush('match:' + id, () => { if (!document.hidden) load(); });
  let pushedSeries = '';
  let last = Date.now();
  const listen = () => { if (m && m.series && m.series.id !== pushedSeries) { pushedSeries = m.series.id; onPush('series:' + pushedSeries, () => { if (!document.hidden) load(); }); } };
  setInterval(() => {
    listen();
    if (document.hidden || Date.now() - last < (pushReady() ? SAFETY_MS : POLL_MS) - 100) return;
    last = Date.now(); load();
  }, POLL_MS);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { last = Date.now(); load(); } });
}
