// [module] The page of a tournament match (web/match.html?id=TM12, docs/casting_plan.md section 4): who plays, the series, the time (in the reader's own time zone; every time
// needs both players' confirmation), Ready (renewed every 30 s while the page is open; the game starts when both are ready and the page goes to the table), the result.
// The casters who signed up (`m.casters`: given to the players, the casters and the admins only, null for anybody else).
// GET /api/matches/<id>, POST .../time {time}, .../confirm_time {time}, .../ready {ready}. Everything is drawn as text.
import { fromLocalInput, localTime, toLocalInput } from './localtime.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const id = new URLSearchParams(location.search).get('id') || '';
const RENEW_MS = 30000, POLL_MS = 5000;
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
  $('seriesline').textContent = m.series ? `Game ${m.series.game_no} of the series ${m.series.id} (${m.series.format}), score ${m.series.score.a}-${m.series.score.b}` : '';
  $('status').textContent = STATUS[m.status] || m.status;
  const s = m.settings || {};
  $('settings').textContent = [s.game_mode && `Mode ${s.game_mode}`, s.marine_worlds === 'coin' ? 'Marine Worlds or not: a coin flip, shown when the game before ends' : s.marine_worlds === true && 'Marine Worlds', s.peaceful && 'Peaceful mode', s.time_control && 'Own time control', s.first_player === 'player_a' ? `${a} goes first in game 1` : 'First player drawn by chance'].filter(Boolean).join(' · ');

  const t = m.time;
  if (!t.at) $('time').textContent = 'No time set.';
  else {
    const who = (side) => (t.confirmed[side] ? '✓ ' : '… ') + m.players[side].username;
    $('time').textContent = `${localTime(t.at)} — ${t.agreed ? 'agreed' : 'proposed'} (${who('a')}, ${who('b')})`;
  }
  $('timeform').hidden = !you.can_set_time;
  if (you.can_set_time && document.activeElement !== $('when')) $('when').value = toLocalInput(t.at);
  $('confirm').hidden = !(you.side && t.at && !t.confirmed[you.side] && ['open', 'waiting'].includes(m.status));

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
  $('castbox').hidden = !Array.isArray(m.casters);
  $('cursornote').hidden = !you.side;                                      // (a player's cursor goes to the casters, docs/casting_plan.md 7.5)
  if (Array.isArray(m.casters)) {
    $('casters').replaceChildren(...(m.casters.length ? m.casters.map((c) => el('li', {}, `${c.username}: ${c.status === 'approved' ? 'approved' : 'waiting for approval'}${c.series ? ' (whole series)' : ''}`))
      : [el('li', { className: 'muted' }, 'Nobody yet.')]));
  }
  const r = m.result;
  $('result').replaceChildren();
  if (r) {
    const win = r.winner === null || r.winner === undefined ? 'A draw' : `${r.players[r.winner].username} won`;
    const how = { points: 'on points', true_tie: 'on a true tie (the player who went second wins)', conceded: 'by concession', overtime: 'on time' }[r.outcome] || '';
    $('result').append(el('h2', {}, 'Result'), el('p', {}, `${win} ${how}: ${r.players.map((p) => `${p.username} ${p.score ?? '–'}`).join(' · ')}`),
      el('p', {}, el('a', { href: r.replay_url }, 'Replay')));
  }
}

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
  try { m = await call('POST', '/time', { time: at }); render(); say(''); } catch (err) { say(err.message); }
};
$('cleartime').onclick = async () => { try { m = await call('POST', '/time', { time: null }); render(); } catch (err) { say(err.message); } };
$('confirm').onclick = async () => { try { m = await call('POST', '/confirm_time', { time: m.time.at }); render(); } catch (err) { say(err.message); load(); } };
document.addEventListener('account-changed', load);
window.addEventListener('pagehide', () => {                      // (leaving the page takes the Ready back at once; else it lapses after 2 minutes)
  if (wantReady) fetch('/api/matches/' + encodeURIComponent(id) + '/ready', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: '{"ready":false}' }).catch(() => {});
});

if (!id) say('No match id in the address.');
else { load(); setInterval(() => { if (!document.hidden) load(); }, POLL_MS); }
