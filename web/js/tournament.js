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

// ---- the rules, written from the settings the server enforces (so the page never disagrees with what is played)
const MODE = { original: 'each player gets their own map (BGA original)', 'random-mirrored': 'both play the same random map', 'free-select': 'each player picks a map', ark960: 'Ark960 (the placement bonuses at random places)' };
const PROC = { fixed: 'a fixed map', random_mirror: 'a random map, the same for both', random_each: 'a random map for each player', sydney: 'the Sydney system (bans, blind picks, reverse rematch)',
  darwin: 'the Darwin system (bans; one player offers two maps, the other takes one)', free_pick: 'each player picks a map', admin: 'set by the admins' };
const STAGE = { manual: 'Series set by the admins', round_robin: 'Round robin', league: 'League', single_elim: 'Single elimination', double_elim: 'Double elimination', playoff: 'Playoff',
  determination: 'Determination match', tiebreak: 'Tiebreak matches' };
function fmtText(f) {
  if (typeof f === 'string') return f === 'Bo2' ? 'Bo2 (both games are played, each counts)' : f;
  if (!f) return '';
  let t = f.win_at === null ? `Bo${f.games} (every game is played, each counts)` : `Bo${f.games}`;
  if (f.head_start) t += `, the ${f.head_start.slot === 'a' ? 'better-placed / upper-bracket' : 'second'} player starts ${f.head_start.wins}-0`;
  return t;
}
const CARD = { animals: 'Animals', build: 'Build', cards: 'Cards', sponsors: 'Sponsors', association: 'Association' };
function rulesText(r = {}) {
  const out = [];
  const order = r.upgrade_order || [];
  if (order.length) out.push(`the upgrades must go to ${order.map((t) => CARD[t] || t).join(', then ')} first (nothing else can be upgraded before)`);
  if ((r.no_upgrade || []).length) out.push(`${r.no_upgrade.map((t) => CARD[t] || t).join(', ')} cannot be upgraded`);
  return out;
}
function settingsText(s = {}) {
  const tc = s.time_control === 'none' ? 'no clock' : s.time_control ? (s.time_control.speed ? `the ${s.time_control.speed} time control` : `${Math.round(s.time_control.start / 60)} min + ${s.time_control.increment} s a turn`) : 'the normal time control';
  const mo = s.map_options || {};
  const packs = ['the base maps', mo.pack1 && 'Map Pack 1', mo.pack2 && 'Map Pack 2', mo.bdw && 'the Board Design Workshop maps', mo.alt === 'include' && 'the alternative maps'].filter(Boolean);
  return [s.marine_worlds === true ? 'With Marine Worlds' : s.marine_worlds === 'coin' ? 'Marine Worlds or not by a coin flip' : 'Without Marine Worlds', MODE[s.game_mode] || '', tc,
    s.peaceful ? 'peaceful mode (the hostile animals use their peaceful effects)' : '', ...rulesText(s.rules), `maps from ${packs.join(', ')}${mo.alt === 'replace' ? ' (the alternative maps in place of 1-8)' : ''}`,
    { player_a: 'the first player of game 1 is the first-named player', white: 'White goes first in game 1', random: 'the first player of game 1 is drawn' }[s.first_player || 'random'],
    'later games alternate', 'every game is rated', (s.policies || {}).true_tie === 'draw' ? 'a true tie is a draw' : 'a true tie goes to the player who went second',
    (s.policies || {}).time_out === 'claim_or_replay' ? "when a clock runs out, the other player claims the win or asks for the game to be played again" : ''].filter(Boolean).join('; ') + '.';
}
const TB = { series_wins: 'series won', game_diff: 'game record', game_wins: 'games won', h2h: 'head-to-head (if they all met)', sb_series: 'Sonneborn-Berger', sb_game: 'Sonneborn-Berger per game',
  buchholz: 'Buchholz', tiebreak_match: 'a tiebreak match', coin: 'a coin flip' };
function stageText(st) {
  const c = st.config || {}, parts = [STAGE[st.type] || st.type];
  if (c.formats) parts.push(fmtText(c.formats.default) + (c.formats.grand_final ? `; Grand Final ${fmtText(c.formats.grand_final)}` : '') + (c.formats.third_place ? `; third place ${fmtText(c.formats.third_place)}` : ''));
  if (st.type === 'league') parts.push(`each player meets ${c.opponents} different opponents`);
  if (st.type === 'round_robin') parts.push(`${c.groups ? c.groups + ' group(s)' : 'groups of ' + c.group_size}${c.legs === 2 ? ', everyone twice' : ''}`);
  if (c.third_place) parts.push('a match for third place');
  if (st.type === 'double_elim') parts.push(`a loss in ${c.names.upper} drops you to ${c.names.lower}, a loss there ends your run`);
  if (st.type === 'playoff') parts.push(`the top ${c.top} of every table of the stage before`);
  if (st.type === 'determination') parts.push(`places ${c.ranks.join(' and ')} of every table meet`);
  if (c.standings) parts.push(`points ${c.standings.points === 'games' ? 'per game won' : c.standings.points === 'series' ? 'per series won (a draw ½)' : 'by the format'}; ties: ${c.standings.tiebreakers.map((k) => TB[k]).join(', ') || 'shared'}`);
  if (c.maps) parts.push(`maps: ${PROC[c.maps.type] || c.maps.type}`);
  if (st.settings && Object.keys(st.settings).length) parts.push('own settings: ' + settingsText(st.settings).replace(/\.$/, ''));
  return parts.join(' · ');
}

// ---- a bracket: one column per round, each series a box (players, score, a link to its game)
function bracket(st, byId, who) {
  const ids = Object.values((st.draw && st.draw.series) || {}).filter((x) => byId[x]);
  const box = el('div', { className: 'bracket' });
  for (const rd of st.rounds) {
    const col = el('div', { className: 'bcol' }, el('h4', {}, rd.name));
    for (const sid of ids.filter((x) => byId[x].round === rd.no)) {
      const s = byId[sid], m = s.matches.find((x) => x.status === 'open' || x.status === 'started') || s.matches[0];
      const hs = s.spec && s.spec.head_start;                                 // (the head start is in the score: mark it)
      const score = (x) => s.bye ? '' : String(s.score[x]) + (hs && hs.slot === x ? '*' : '');
      const line = (x) => el('div', { className: 'bline' + (s.winner === x ? ' win' : '') + (!s.players[x] ? ' tbd' : '') }, el('span', {}, who(s, x)), el('span', { title: hs && hs.slot === x ? `includes a ${hs.wins}-0 head start` : '' }, score(x)));
      const inner = el('div', {}, line('a'), line('b'));
      if (hs) inner.append(el('div', { className: 'bhs muted small' }, `* ${hs.wins}-0 head start`));
      col.append(el('div', { className: 'bbox', title: s.label || '' }, m ? el('a', { href: '/match?id=' + encodeURIComponent(m.id) }, inner) : inner));
    }
    box.append(col);
  }
  return box;
}

// the casters of a series (public): those of the whole series, then those of single games
function castText(s) {
  const names = [...(s.cast_by || [])];
  for (const m of s.matches || []) for (const n of m.cast_by || []) if (!names.includes(n)) names.push(n);
  return names.length ? ` · cast by ${names.join(', ')}` : '';
}

// ---- the games of a series: time, watch, replay
function gamesOf(s) {
  const out = el('div', { className: 'games' });
  for (const m of s.matches) {
    if (['not_needed', 'cancelled'].includes(m.status)) continue;
    const g = m.series ? `Game ${m.series.game_no}` : 'Game';
    const bits = [];
    const own = (m.cast_by || []).filter((n) => !(s.cast_by || []).includes(n));
    if (own.length) bits.push(` · cast by ${own.join(', ')}`);
    if (['starting', 'started'].includes(m.status) && m.game_id) bits.push(' · ', el('a', { href: '/play.html?game=' + encodeURIComponent(m.game_id) }, 'Watch'));
    if (m.result) {
      const r = m.result;
      const side = r.winner_side || (r.players && r.winner !== null && r.winner !== undefined && r.players[r.winner] ? (r.players[r.winner].account_id === m.players.a.id ? 'a' : 'b') : null);
      bits.push(` · ${side === 'void' ? 'void' : side ? (m.players[side].username || '?') + ' won' : 'a draw'}${r.outcome === 'admin' ? ' (set by an admin)' : ''}`);
      if (r.replay_url) bits.push(' · ', el('a', { href: r.replay_url }, 'Replay'));
    } else if (m.time && m.time.agreed) bits.push(` · ${localTime(m.time.at)}`);
    else if (['open', 'waiting'].includes(m.status)) bits.push(m.status === 'open' ? ' · to play' : ' · later');
    out.append(el('div', {}, el('a', { href: '/match?id=' + encodeURIComponent(m.id) }, g), ...bits));
  }
  return out;
}

function drawTournament(d) {
  const t = d.tournament, r = d.registration, you = r.you;
  document.title = `${t.name} - Park Nova`;
  $('title').textContent = t.name;
  $('sub').textContent = t.id;
  $('regline').textContent = regLine(r);
  const real = d.stages.filter((st) => !st.virtual);
  $('rules').replaceChildren(el('p', {}, settingsText(t.settings)), ...(real.length ? [el('ol', {}, ...real.map((st) => el('li', {}, el('b', {}, st.name), ': ', stageText(st))))] : []));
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
    const isBracket = ['single_elim', 'double_elim', 'playoff'].includes(st.type) && st.draw;
    return el('div', {}, el('h3', {}, st.name), ...(st.standings || []).map(standingsTable), isBracket ? bracket(st, byId, who) : '', ...rounds.map((rd) => {
      const list = st.series_ids.map((x) => byId[x]).filter((s) => s && (rd.no === null || s.round === rd.no));
      return el('div', {}, rd.name ? el('p', {}, el('b', {}, rd.name), rd.deadline ? ` · deadline ${localTime(rd.deadline)}` : '') : '',
        list.length ? el('ul', {}, ...list.map((s) => el('li', {}, s.matches.length ? el('a', { href: '/match?id=' + encodeURIComponent(s.matches.find((m) => m.status === 'open')?.id || s.matches[0].id) }, s.id) : s.id,
          ` ${who(s, 'a')} – ${who(s, 'b')} · ${s.format} · ${s.score.a}-${s.score.b}${s.status === 'finished' ? (s.bye ? ' (bye)' : ' · finished') : s.status === 'pending' ? ' · waiting for the players' : ''}`
          + `${s.override ? ` · ${s.override.walkover ? 'walkover' : 'set by an admin'}${s.override.reason ? ' (' + s.override.reason + ')' : ''}` : ''}${s.annulled ? ' · annulled' : ''}${castText(s)}`, gamesOf(s)))) : el('p', { className: 'empty' }, 'No series yet.'));
    }));
  }) : [el('p', { className: 'empty' }, 'Nothing yet.')]));
  $('box').hidden = false;
}

// ---- the viewer's own series with the next thing to do (GET /api/tournaments/mine; hidden when not logged in)
async function drawMine() {
  try {
    const d = await call('GET', '/mine');
    $('minebox').hidden = !d.series.length && !d.tournaments.length;
    $('mine').replaceChildren(d.series.length ? el('ul', {}, ...d.series.map((x) => {
      const text = x.action.text.replace('{time}', x.action.time ? localTime(x.action.time) : '');
      const link = x.action.kind === 'play' && x.action.game_id ? '/play.html?game=' + encodeURIComponent(x.action.game_id) : x.action.match ? '/match?id=' + encodeURIComponent(x.action.match) : '/tournament?id=' + encodeURIComponent(x.tournament.id);
      return el('li', {}, el('a', { href: link }, text), ` · ${x.tournament.name}${x.label ? ', ' + x.label : ''} · against ${x.opponent || 'a player still to be decided'} · ${x.format} ${x.score.a}-${x.score.b}${x.deadline ? ' · deadline ' + localTime(x.deadline) : ''}`);
    })) : el('p', { className: 'empty' }, 'No series to play right now.'));
  } catch (e) { $('minebox').hidden = true; }
}

async function load() {
  try {
    if (!id) {
      drawMine();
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
