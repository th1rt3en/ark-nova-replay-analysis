// [module] The public page of a tournament (web/tournament.html?id=TR3; without an id: the list of tournaments), docs/tournament_revamp_plan.md sections 11 and 12.
// Players sign up themselves here (Sign up / Leave while the sign-up is open, Check in during the check-in), see the entrants and the stages with their series.
// GET /api/tournaments, GET /api/tournaments/<id>, POST .../register | unregister | check_in. Every time is in the reader's own time zone; everything is drawn as text.
import { localTime } from './localtime.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const id = new URLSearchParams(location.search).get('id') || '';
const say = (text) => { $('msg').textContent = text || ''; };

async function call(method, path, body) {
  const res = await fetch('/api/tournaments' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status, code: data.status });
  return data;
}

const YOU = { registered: 'You signed up: check in when the check-in opens.', confirmed: 'You are an entrant.', waitlisted: 'You are on the waiting list: you move up when a place comes free.',
  withdrawn: 'You left this tournament.', disqualified: 'You were disqualified from this tournament.' };

function regLine(r) {
  if (r.state === 'none') return 'Players do not sign up for this tournament: the admins choose the entrants.';
  const parts = [];
  if (r.state === 'not_open') parts.push(`The sign-up opens ${localTime(r.opens_at)}.`);
  if (r.state === 'open') parts.push(r.closes_at ? `The sign-up is open until ${localTime(r.closes_at)}.` : 'The sign-up is open.');
  if (r.state === 'closed') parts.push('The sign-up is closed.');
  parts.push(`${r.count}${r.cap ? ' of ' + r.cap : ''} players${r.waitlist ? `, ${r.waitlist} on the waiting list` : ''}.`);
  if (r.check_in) parts.push(`Check-in from ${localTime(r.check_in.opens_at)} to ${localTime(r.check_in.closes_at)}: only the players who checked in play.`);
  return parts.join(' ');
}

// The standings of a round robin / league (computed by the server from the results: tournaments/standings.py); "decided by" says which tiebreaker settled each place.
const DECIDED = { points: 'points', series_wins: 'series won', game_diff: 'game record', game_wins: 'games won', h2h: 'head-to-head', sb_series: 'Sonneborn-Berger',
  sb_game: 'Sonneborn-Berger (games)', buchholz: 'Buchholz', tiebreak_match: 'tiebreak match', coin: 'coin flip' };
const num = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(2).replace(/0$/, ''));
function standingsTable(tbl) {
  const extra = tbl.tiebreakers.filter((k) => ['sb_series', 'sb_game', 'buchholz'].includes(k));
  const t = el('table', { className: 'standings' });
  t.append(el('tr', {}, ...['#', 'Player', 'Played', 'W', 'D', 'L', 'Games', 'Points', ...extra.map((k) => DECIDED[k]), 'Place decided by'].map((h) => el('th', {}, h))));
  for (const r of tbl.rows) {
    t.append(el('tr', {}, el('td', {}, String(r.rank)), el('td', {}, r.username), el('td', {}, String(r.played)), el('td', {}, String(r.won)), el('td', {}, String(r.drawn)),
      el('td', {}, String(r.lost)), el('td', {}, `${r.game_wins}-${r.game_losses}`), el('td', {}, num(r.points)), ...extra.map((k) => el('td', {}, num(r[k]))),
      el('td', {}, r.tied ? (r.pending ? 'tied: tiebreak match to play' : 'tied') : DECIDED[r.decided_by] || r.decided_by)));
  }
  const head = tbl.group ? el('p', {}, el('b', {}, `Group ${tbl.group}`), tbl.complete ? ' · final' : '') : el('p', {}, el('b', {}, 'Table'), tbl.complete ? ' · final' : '');
  return el('div', {}, head, t, el('p', { className: 'muted small' }, `Points ${tbl.points === 'games' ? 'per game won' : tbl.points === 'series' ? 'per series won' : 'by the format'}; tiebreakers: ${tbl.tiebreakers.map((k) => DECIDED[k]).join(', ') || 'none'}.`));
}

function drawTournament(d) {
  const t = d.tournament, r = d.registration, you = r.you;
  document.title = `${t.name} - Park Nova`;
  $('title').textContent = t.name;
  $('sub').textContent = t.id;
  $('regline').textContent = regLine(r);
  $('regyou').textContent = you ? YOU[you.status] || '' : '';
  const active = you && ['registered', 'confirmed', 'waitlisted'].includes(you.status);
  $('register').hidden = !(r.open && !active && (!you || you.status !== 'disqualified'));
  $('register').textContent = r.cap && r.count >= r.cap ? 'Join the waiting list' : 'Sign up';
  $('unregister').hidden = !(r.open && active);
  $('checkin').hidden = !(r.check_in_state === 'open' && you && you.status === 'registered');
  $('availform').hidden = !active;
  if (active && document.activeElement !== $('avail')) $('avail').value = you.availability || '';
  const shown = d.entrants.filter((e) => ['registered', 'confirmed', 'waitlisted'].includes(e.status));
  $('entrants').replaceChildren(shown.length ? el('ol', {}, ...shown.map((e) => el('li', {}, e.username, e.status === 'confirmed' ? '' : e.status === 'registered' ? ' (not checked in)' : ' (waiting list)')))
    : el('p', { className: 'empty' }, 'Nobody yet.'));
  const byId = Object.fromEntries(d.series.map((s) => [s.id, s]));
  const who = (s, x) => (s.players && s.players[x] ? s.players[x].username : s.slots && s.slots[x] ? (s.slots[x].bye ? 'bye' : `${s.slots[x].take || 'winner'} of ${s.slots[x].from}`) : '?');
  const stages = d.stages.filter((st) => st.series_ids.length || !st.virtual);
  $('stages').replaceChildren(...(stages.length ? stages.map((st) => {
    const rounds = st.rounds.length ? st.rounds : [{ no: null, name: '' }];
    return el('div', {}, el('h3', {}, st.name), ...(st.standings || []).map(standingsTable), ...rounds.map((rd) => {
      const list = st.series_ids.map((x) => byId[x]).filter((s) => s && (rd.no === null || s.round === rd.no));
      return el('div', {}, rd.name ? el('p', {}, el('b', {}, rd.name), rd.deadline ? ` · deadline ${localTime(rd.deadline)}` : '') : '',
        list.length ? el('ul', {}, ...list.map((s) => el('li', {}, s.matches.length ? el('a', { href: '/match?id=' + encodeURIComponent(s.matches.find((m) => m.status === 'open')?.id || s.matches[0].id) }, s.id) : s.id,
          ` ${who(s, 'a')} – ${who(s, 'b')} · ${s.format} · ${s.score.a}-${s.score.b}${s.status === 'finished' ? (s.bye ? ' (bye)' : ' · finished') : s.status === 'pending' ? ' · waiting for the players' : ''}`
          + `${s.override ? ` · ${s.override.walkover ? 'walkover' : 'set by an admin'}${s.override.reason ? ' (' + s.override.reason + ')' : ''}` : ''}${s.annulled ? ' · annulled' : ''}`))) : el('p', { className: 'empty' }, 'No series yet.'));
    }));
  }) : [el('p', { className: 'empty' }, 'Nothing yet.')]));
  $('box').hidden = false;
}

async function load() {
  try {
    if (!id) {
      const d = await call('GET', '');
      $('listbox').hidden = false;
      $('list').replaceChildren(d.tournaments.length ? el('ul', {}, ...d.tournaments.map((t) => el('li', {}, el('a', { href: '/tournament?id=' + encodeURIComponent(t.id) }, t.name),
        t.registration.open ? ' · sign-up open' : t.registration.state === 'not_open' ? ` · sign-up opens ${localTime(t.registration.opens_at)}` : '',
        t.registration.you && ['registered', 'confirmed', 'waitlisted'].includes(t.registration.you.status) ? ' · you are in' : ''))) : el('p', { className: 'empty' }, 'No tournaments yet.'));
      return;
    }
    drawTournament(await call('GET', '/' + encodeURIComponent(id)));
  } catch (e) { say(e.status === 404 ? 'No such tournament (or tournaments are not available here).' : e.message); }
}
$('availform').onsubmit = async (e) => {
  e.preventDefault(); say('');
  try { await call('POST', `/${encodeURIComponent(id)}/availability`, { text: $('avail').value }); say('Saved: your opponents see it.'); } catch (err) { say(err.message); }
};
for (const [btn, path] of [['register', 'register'], ['unregister', 'unregister'], ['checkin', 'check_in']]) {
  $(btn).onclick = async () => {
    say('');
    if (btn === 'unregister' && !confirm('Leave this tournament?')) return;
    try { await call('POST', `/${encodeURIComponent(id)}/${path}`, {}); load(); } catch (e) { say(e.status === 401 ? 'Log in first (top right).' : e.message); }
  };
}
load();
