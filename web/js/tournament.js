// [module] The public page of a tournament (web/tournament.html?id=TR3; without an id: the list of tournaments), docs/tournament_revamp_plan.md sections 11 and 12.
// The list groups the tournaments by phase (sign-up open, coming up, underway, finished) as cards with the format, the settings that matter, the sign-up and the viewer's own badge.
// A tournament's page: the status panel (the viewer's state as a badge, the one thing to do next, the places, sign-up -> check-in -> play), the rules, the entrants, the stages.
// GET /api/tournaments, GET /api/tournaments/<id>, POST .../register | unregister | check_in; the play times and the series' suggested times: js/timeslots.js. Every time is in the reader's own time zone. Styles: css/tournament.css.
import { localTime, localShort } from './localtime.js';
import { openAccountDialog } from './account.js';
import { openTimesDialog, scheduleBlock } from './timeslots.js';
import { circuitSections, circuitUrl, drawCircuitPage } from './circuits.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const { dataset, role, ...rest } = props || {};                     // (`dataset` is read-only on an element: its keys are copied one by one; `role` is an attribute)
  const n = Object.assign(document.createElement(tag), rest);
  if (dataset) Object.assign(n.dataset, dataset);
  if (role) n.setAttribute('role', role);
  n.append(...kids.filter((k) => k !== null && k !== undefined && k !== false));
  return n;
};
const params = new URLSearchParams(location.search);
const id = params.get('id') || '';
const circuitName = params.get('circuit') || '';                                // (a circuit's page: js/circuits.js)
const circuitYear = Number(params.get('year')) || null;
const BIG_STAGE = 60;                                                           // (a stage with more series than this shows its rounds folded: the archived group stages have hundreds)
const say = (text) => { $('msg').textContent = text || ''; };
const me = () => window.arkAccount || null;                                     // (undefined until account.js has asked the server; null = logged out)

async function call(method, path, body) {
  const res = await fetch('/api/tournaments' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status, code: data.status });
  return data;
}

// ---- the viewer's own state: one badge (list cards and the status panel) ----------------------------------------------------------------------
const ACTIVE = ['registered', 'confirmed', 'waitlisted'];
function badgeOf(r) {
  const you = r.you;
  if (!you) return null;
  if (you.status === 'confirmed') return { cls: 'in', text: "You're in" };
  if (you.status === 'registered') return r.check_in_state === 'open' ? { cls: 'act', text: 'Check in now' } : r.check_in_state === 'closed' ? { cls: 'out', text: 'Missed the check-in' } : { cls: 'signed', text: 'Signed up' };
  if (you.status === 'waitlisted') return { cls: 'wait', text: `Waiting list${you.position ? ' · #' + you.position : ''}` };
  if (you.status === 'disqualified') return { cls: 'out', text: 'Disqualified' };
  return null;                                                                   // (withdrawn: like a player who never signed up)
}
const badge = (b) => (b ? el('span', { className: 'tbadge ' + b.cls }, b.text) : null);

// ---- the chips: what kind of game it is, and how full it is --------------------------------------------------------------------------------------
const cap1 = (x) => x.charAt(0).toUpperCase() + x.slice(1);
function clockText(tc) {
  if (tc === 'none') return 'No clock';
  if (!tc) return 'Normal clock';
  return tc.speed ? `${cap1(tc.speed)} clock` : `${Math.round(tc.start / 60)} min + ${tc.increment} s`;
}
const MODE_CHIP = { 'random-mirrored': 'Same map for both', 'free-select': 'Map pick', ark960: 'Ark960' };
function chips(s = {}, r = null) {
  const out = [];
  if (s.marine_worlds === true) out.push(['Marine Worlds', 'mw']);
  else if (s.marine_worlds === 'coin') out.push(['Marine Worlds: coin flip', 'mw']);
  else out.push(['Base game', '']);
  out.push([clockText(s.time_control), '']);
  if (MODE_CHIP[s.game_mode]) out.push([MODE_CHIP[s.game_mode], '']);
  const mo = s.map_options || {};
  const packs = [mo.pack1 && 'Pack 1', mo.pack2 && 'Pack 2', mo.bdw && 'BDW', mo.alt && 'alt maps'].filter(Boolean);
  if (packs.length) out.push(['Maps: base + ' + packs.join(', '), '']);
  if (r && r.state !== 'none') {
    out.push([r.cap ? `${r.count} / ${r.cap} players` : `${r.count} player${r.count === 1 ? '' : 's'}`, '']);
    if (r.cap && r.count >= r.cap && r.state === 'open') out.push(['Full: waiting list', 'full']);
  }
  return out.map(([t, c]) => el('li', { className: 'tchip' + (c ? ' ' + c : '') }, t));
}
function formatLine(stages) {
  if (!stages.length) return el('p', { className: 'tfmt' }, 'Series set by the admins');
  const p = el('p', { className: 'tfmt' });
  stages.forEach((st, i) => p.append(...(i ? [' → '] : []), el('b', {}, st.name), st.format ? ` ${st.format}` : ''));
  return p;
}
function signupLine(r) {
  if (r.state === 'none') return 'The admins choose the entrants';
  if (r.state === 'not_open') return `Sign-up opens ${localTime(r.opens_at)}`;
  if (r.state === 'open') return r.closes_at ? `Sign-up closes ${localTime(r.closes_at)}` : 'Sign-up open';
  return 'Sign-up closed';
}

const isMe = (s, x) => !!(me() && s.players && s.players[x] && s.players[x].id === me().id);
// The standings of a round robin / league (computed by the server from the results: tournaments/standings.py); "decided by" says which tiebreaker settled each place.
const DECIDED = { points: 'points', series_wins: 'series won', game_diff: 'game record', game_wins: 'games won', h2h: 'head-to-head', sb_series: 'Sonneborn-Berger',
  sb_game: 'Sonneborn-Berger (games)', buchholz: 'Buchholz', tiebreak_match: 'tiebreak match', coin: 'coin flip' };
const num = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(2).replace(/0$/, ''));
function standingsTable(tbl) {
  const extra = tbl.tiebreakers.filter((k) => ['sb_series', 'sb_game', 'buchholz'].includes(k));
  const t = el('table', { className: 'standings' });
  t.append(el('tr', {}, ...['#', 'Player', 'Played', 'W', 'D', 'L', 'Games', 'Points', ...extra.map((k) => DECIDED[k]), 'Place decided by'].map((h) => el('th', {}, h))));
  for (const r of tbl.rows) {
    t.append(el('tr', { className: me() && r.username === me().username ? 'me' : '', dataset: { p: r.account || '' } }, el('td', {}, String(r.rank)), el('td', {}, r.username), el('td', {}, String(r.played)), el('td', {}, String(r.won)), el('td', {}, String(r.drawn)),
      el('td', {}, String(r.lost)), el('td', {}, `${r.game_wins}-${r.game_losses}`), el('td', {}, num(r.points)), ...extra.map((k) => el('td', {}, num(r[k]))),
      el('td', {}, r.tied ? (r.pending ? 'tied: tiebreak match to play' : 'tied') : DECIDED[r.decided_by] || r.decided_by)));
  }
  const head = el('p', { className: 'tsub' }, tbl.group ? `Group ${tbl.group}` : 'Table', tbl.complete ? el('span', {}, ' · final') : null);
  return el('div', {}, head, el('div', { className: 'tscroll' }, t), el('p', { className: 'tnote' }, `Points ${tbl.points === 'games' ? 'per game won' : tbl.points === 'series' ? 'per series won' : 'by the format'}; tiebreakers: ${tbl.tiebreakers.map((k) => DECIDED[k]).join(', ') || 'none'}.`));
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
function rulesList(s = {}) {
  const mo = s.map_options || {};
  const packs = ['the base maps', mo.pack1 && 'Map Pack 1', mo.pack2 && 'Map Pack 2', mo.bdw && 'the Board Design Workshop maps', mo.alt === 'include' && 'the alternative maps'].filter(Boolean);
  const tc = s.time_control === 'none' ? 'no clock' : s.time_control ? (s.time_control.speed ? `the ${s.time_control.speed} time control` : `${Math.round(s.time_control.start / 60)} min + ${s.time_control.increment} s a turn`) : 'the normal time control';
  return [s.marine_worlds === true ? 'with Marine Worlds' : s.marine_worlds === 'coin' ? 'Marine Worlds or not by a coin flip' : 'without Marine Worlds', MODE[s.game_mode] || '', tc,
    s.peaceful ? 'peaceful mode (the hostile animals use their peaceful effects)' : '', ...rulesText(s.rules), `maps from ${packs.join(', ')}${mo.alt === 'replace' ? ' (the alternative maps in place of 1-8)' : ''}`,
    { player_a: 'the first player of game 1 is the first-named player', white: 'White goes first in game 1', random: 'the first player of game 1 is drawn' }[s.first_player || 'random'] + '; later games alternate',
    'every game is rated', (s.policies || {}).true_tie === 'draw' ? 'a true tie is a draw' : 'a true tie goes to the player who went second',
    (s.policies || {}).time_out === 'claim_or_replay' ? 'when a clock runs out, the other player claims the win or asks for the game to be played again' : ''].filter(Boolean);
}
const settingsText = (s) => rulesList(s).join('; ') + '.';
const TB = { series_wins: 'series won', game_diff: 'game record', game_wins: 'games won', h2h: 'head-to-head (if they all met)', sb_series: 'Sonneborn-Berger', sb_game: 'Sonneborn-Berger per game',
  buchholz: 'Buchholz', tiebreak_match: 'a tiebreak match', coin: 'a coin flip' };
function stageText(st) {
  const c = st.config || {}, parts = [STAGE[st.type] || st.type];
  if (c.formats) parts.push(fmtText(c.formats.default) + (c.formats.grand_final ? `; Grand Final ${fmtText(c.formats.grand_final)}` : '') + (c.formats.third_place ? `; third place ${fmtText(c.formats.third_place)}` : ''));
  if (st.type === 'league') parts.push(c.opponents ? `each player meets ${c.opponents} different opponents` : `${(st.rounds || []).length} round(s)`);   // (an archived league has its rounds, not a count of opponents)
  const drawn = ((st.draw || {}).groups || []).length;                 // (an archived stage names its groups in the draw, not in the config)
  if (st.type === 'round_robin') parts.push(`${c.groups ? c.groups + ' group(s)' : c.group_size ? 'groups of ' + c.group_size : drawn ? drawn + ' group(s)' : 'groups'}${c.legs === 2 ? ', everyone twice' : ''}`);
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
      const line = (x) => el('div', { className: 'bline' + (s.winner === x ? ' win' : '') + (!s.players[x] ? ' tbd' : '') + (isMe(s, x) ? ' me' : ''), dataset: { p: (s.players[x] && s.players[x].id) || '' } }, el('span', {}, who(s, x)), el('span', { title: hs && hs.slot === x ? `includes a ${hs.wins}-0 head start` : '' }, score(x)));
      const inner = el('div', {}, line('a'), line('b'));
      if (hs) inner.append(el('div', { className: 'bhs' }, `* ${hs.wins}-0 head start`));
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
      bits.push(` · ${side === 'void' ? 'void' : side ? (m.players[side].username || '?') + ' won' : 'a draw'}${r.outcome === 'admin' ? ' (set by an admin)' : r.outcome === 'default' ? ' (by default)' : ''}${r.tiebreak ? ' (tiebreak)' : ''}`);
      if (r.venue === 'bga' && r.players && r.players[0].score !== null && r.players[0].score !== undefined) bits.push(` · ${r.players[0].score}-${r.players[1].score}`);
      if (r.bga_url) bits.push(' · ', el('a', { href: r.bga_url, target: '_blank', rel: 'noopener' }, 'BGA table'));
      if (r.result_url) bits.push(' · ', el('a', { href: r.result_url }, 'Result'));
      if (r.replay_url) bits.push(' · ', el('a', { href: r.replay_url }, 'Replay'));
    } else if (m.time && m.time.agreed) bits.push(` · ${localTime(m.time.at)}`);
    else if (['open', 'waiting'].includes(m.status)) bits.push(m.status === 'open' ? ' · to play' : ' · later');
    out.append(el('div', {}, el('a', { href: '/match?id=' + encodeURIComponent(m.id) }, g), ...bits));
  }
  return out;
}

// ---- a tournament's status panel: the badge, one sentence on where the viewer stands, the next thing to do --------------------------------------
function statusPanel(d) {
  const r = d.registration, you = r.you, phase = d.phase;
  const st = you && you.status !== 'withdrawn' ? you.status : null;
  const ci = r.check_in;
  let big = '', small = '';
  const show = { login: false, register: false, checkin: false, unregister: false };
  if (st === 'disqualified') big = 'You were disqualified from this tournament.';
  else if (st === 'confirmed') {
    big = phase === 'finished' ? 'You played in this tournament.' : phase === 'underway' ? "You're playing in this tournament." : "You're an entrant: your place is confirmed.";
    if (phase === 'upcoming') small = ci ? 'You checked in. The first series appear on this page and under Your series once the stage is drawn.' : 'The first series appear on this page and under Your series once the stage is drawn.';
  } else if (st === 'registered') {
    if (r.check_in_state === 'open') { big = `The check-in is open until ${localTime(ci.closes_at)}.`; small = 'Check in to keep your place: only the players who check in play.'; show.checkin = true; }
    else if (r.check_in_state === 'closed') { big = 'The check-in closed before you checked in.'; small = 'Only the players who checked in play.'; }
    else { big = "You're signed up."; small = ci ? `Check in from ${localTime(ci.opens_at)} to ${localTime(ci.closes_at)}: only the players who check in play.` : ''; }
  } else if (st === 'waitlisted') {
    big = you.position ? `You're #${you.position} on the waiting list.` : "You're on the waiting list.";
    small = 'You move up by yourself when a place comes free.';
  } else {
    if (you && you.status === 'withdrawn') small = 'You left this tournament.';
    if (r.state === 'none') big = 'The admins choose the entrants of this tournament.';
    else if (r.state === 'not_open') big = `The sign-up opens ${localTime(r.opens_at)}.`;
    else if (r.state === 'closed') big = 'The sign-up is closed.';
    else {
      big = r.closes_at ? `The sign-up is open until ${localTime(r.closes_at)}.` : 'The sign-up is open.';
      if (r.cap && r.count >= r.cap) small = [small, 'Every place is taken: you can join the waiting list.'].filter(Boolean).join(' ');
      if (me()) show.register = true; else if (window.arkAccountsEnabled) show.login = true;
    }
  }
  if (r.open && ACTIVE.includes(st)) show.unregister = true;
  $('statustext').replaceChildren(...[badge(badgeOf(r)) && el('p', {}, badge(badgeOf(r))), el('p', { className: 'tbig' }, big), small && el('p', { className: 'tsmall' }, small)].filter(Boolean));
  for (const [k, v] of Object.entries(show)) $(k).hidden = !v;
  $('register').textContent = r.cap && r.count >= r.cap ? 'Join the waiting list' : you && you.status === 'withdrawn' ? 'Sign up again' : 'Sign up';
  // the places
  const places = $('places');
  places.hidden = r.state === 'none';
  if (!places.hidden) {
    const kids = [];
    if (r.cap) kids.push(el('div', { className: 'tbar', role: 'progressbar', ariaValueMin: 0, ariaValueMax: r.cap, ariaValueNow: r.count, ariaLabel: 'Places taken' },
      el('span', { style: `width: ${Math.min(100, Math.round(100 * r.count / r.cap))}%` })));
    kids.push(el('small', {}, `${r.cap ? `${r.count} of ${r.cap} places taken` : `${r.count} player${r.count === 1 ? '' : 's'} signed up`}${r.waitlist ? ` · ${r.waitlist} on the waiting list` : ''}`));
    places.replaceChildren(...kids);
  }
  // sign-up -> check-in -> play
  const steps = $('steps');
  steps.hidden = r.state === 'none';
  if (!steps.hidden) {
    const span = (a, b) => (a && b ? `${localShort(a)} – ${localShort(b)}` : a ? `from ${localShort(a)}` : b ? `until ${localShort(b)}` : '');
    const items = [['Sign-up', span(r.opens_at, r.closes_at) || (r.state === 'open' ? 'open, no closing date' : ''), r.state === 'open']];
    if (ci) items.push(['Check-in', span(ci.opens_at, ci.closes_at), r.check_in_state === 'open']);
    items.push(['Play', phase === 'finished' ? 'finished' : phase === 'underway' ? 'under way' : 'after the draw', phase === 'underway']);
    steps.replaceChildren(...items.map(([n, w, now]) => el('li', { className: now ? 'now' : '' }, el('b', {}, n + (now ? ' · now' : '')), w)));
  }
  // your play times (the scheduler, js/timeslots.js): published to this tournament or not
  const active = ACTIVE.includes(st) && phase !== 'finished';
  $('timesrow').hidden = !active;
  if (active) {
    $('timesnote').textContent = you.slots_published ? 'Published to this tournament: your series get suggested times when your opponent has published theirs too.' : 'Not published yet: publish when you are free, so your series get suggested times.';
    $('timesbtn').textContent = you.slots_published ? 'View or edit' : 'Set up and publish';
    $('timesbtn').className = you.slots_published ? '' : 'go';
  }
}

// ---- the viewer's series in this tournament: the proposal and the suggested times (scheduleBlock, js/timeslots.js)
async function drawSched(d) {
  const box = $('schedbox');
  if (!me() || d.phase === 'finished') { box.hidden = true; return; }
  let rows = [];
  try { rows = (await call('GET', '/mine')).series.filter((x) => x.tournament.id === d.tournament.id); } catch (e) { rows = []; }
  box.hidden = !rows.length;
  $('sched').replaceChildren(...rows.map((x) => {
    const link = x.action.match ? el('a', { href: '/match?id=' + encodeURIComponent(x.action.match) }, 'Match page') : null;
    return el('li', {}, el('div', { className: 'tschedhead' }, el('b', {}, `Against ${x.opponent || 'a player still to be decided'}`),
      el('span', { className: 'tmeta' }, `${x.label ? x.label + ' · ' : ''}${x.format} ${x.score.a}-${x.score.b}${x.deadline ? ' · deadline ' + localTime(x.deadline) : ''}`), link),
      x.opponent ? scheduleBlock(x, { onChange: () => load(), say }) : el('p', { className: 'tssub' }, 'Your opponent is not known yet.'));
  }));
}

// ---- one player's matches: a click on an entrant highlights their series, bracket lines and table row (and opens the folded rounds that have them); again: off
let focus = null;
const playersOf = (s) => ['a', 'b'].map((x) => (s.players && s.players[x] && s.players[x].id) || '').join(' ');
function applyFocus() {
  const root = $('box');
  root.classList.toggle('tfocusing', !!focus);
  for (const n of root.querySelectorAll('[data-p]')) n.classList.toggle('tfocus', !!focus && n.dataset.p.split(' ').includes(focus));
  for (const n of root.querySelectorAll('.tents li[data-id]')) n.classList.toggle('on', n.dataset.id === focus);
  if (focus) for (const dt of root.querySelectorAll('details.tfold')) if (dt.querySelector('.tfocus')) dt.open = true;
  const note = $('focusnote');
  if (note) {
    const on = focus && root.querySelector(`.tents li[data-id="${CSS.escape(focus)}"]`);
    note.hidden = !on;
    if (on) note.replaceChildren(`Highlighting the matches of ${on.dataset.name}. `, Object.assign(el('button', { type: 'button', className: 'linkbtn' }, 'Clear'), { onclick: () => { focus = null; applyFocus(); } }));
  }
}
const ENTS_HIDDEN = 'tournament.entrantsHidden';
function entrantsToggle() {                                             // (the list of entrants can be folded away; the choice is kept in this browser)
  const box = $('entrants'), head = box.previousElementSibling;
  let btn = head.querySelector('.tentstoggle');
  if (!btn) { btn = el('button', { type: 'button', className: 'linkbtn tentstoggle' }); head.append(' ', btn); }
  const set = (hidden) => { box.hidden = hidden; btn.textContent = hidden ? 'Show' : 'Hide'; btn.setAttribute('aria-expanded', String(!hidden)); try { localStorage.setItem(ENTS_HIDDEN, hidden ? '1' : ''); } catch (e) { /* no storage */ } };
  btn.onclick = () => set(!box.hidden);
  let hidden = false; try { hidden = localStorage.getItem(ENTS_HIDDEN) === '1'; } catch (e) { /* no storage */ }
  set(hidden);
}
function drawEntrants(d) {
  const mine = d.registration.you && d.registration.you.entrant;
  const chip = (e, note) => {
    const li = el('li', { className: (e.id === mine ? 'me' : '') + (e.status === 'waitlisted' ? ' wl' : ''), dataset: { id: e.account_a || '', name: e.username }, tabIndex: 0, role: 'button',
                          title: 'Highlight their matches' }, e.username, note && el('small', {}, note));
    const pick = () => { focus = focus === e.account_a ? null : e.account_a; applyFocus(); };
    li.onclick = pick; li.onkeydown = (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(); } };
    return li;
  };
  const ci = !!d.registration.check_in;
  const inn = d.entrants.filter((e) => ['registered', 'confirmed'].includes(e.status));
  const wl = d.entrants.filter((e) => e.status === 'waitlisted').sort((a, b) => (a.signed_up_at || a.created_at || '').localeCompare(b.signed_up_at || b.created_at || ''));
  const kids = [];
  if (inn.length) kids.push(el('ul', { className: 'tents' }, ...inn.map((e) => chip(e, e.status === 'registered' && ci ? 'not checked in' : ''))));
  else kids.push(el('p', { className: 'empty' }, 'Nobody yet.'));
  if (wl.length) kids.push(el('p', { className: 'tentsub' }, 'Waiting list'), el('ul', { className: 'tents' }, ...wl.map((e, i) => chip(e, '#' + (i + 1)))));
  kids.push(el('p', { id: 'focusnote', className: 'tfocusnote', hidden: true }));
  $('entrants').replaceChildren(...kids);
  entrantsToggle();
}

function drawStages(d) {
  const byId = Object.fromEntries(d.series.map((s) => [s.id, s]));
  const who = (s, x) => (s.players && s.players[x] ? s.players[x].username : s.slots && s.slots[x] ? (s.slots[x].bye ? 'bye' : `${s.slots[x].take || 'winner'} of ${s.slots[x].from}`) : '?');
  const stages = d.stages.filter((st) => st.series_ids.length || !st.virtual);
  const seriesItem = (s) => {
    const link = s.matches.length ? el('a', { href: '/match?id=' + encodeURIComponent(s.matches.find((m) => m.status === 'open')?.id || s.matches[0].id) }, s.label || s.id) : el('span', {}, s.label || s.id);
    const state = s.status === 'finished' ? (s.bye ? 'bye' : 'finished') : s.status === 'pending' ? 'waiting for the players' : 'playing';
    const extra = `${s.override ? ` · ${s.override.walkover ? 'walkover' : 'set by an admin'}${s.override.reason ? ' (' + s.override.reason + ')' : ''}` : ''}${s.annulled ? ' · annulled' : ''}${castText(s)}`;
    return el('li', { className: isMe(s, 'a') || isMe(s, 'b') ? 'me' : '', dataset: { p: playersOf(s) } }, el('div', { className: 'tsline' }, link, el('span', { className: 'tvs' }, `${who(s, 'a')} – ${who(s, 'b')}`),
      s.bye ? null : el('span', { className: 'tscore' }, `${s.score.a}-${s.score.b}`), el('span', { className: 'tsm' }, `${s.format} · ${state}${extra}`)), gamesOf(s));
  };
  $('stages').replaceChildren(...(stages.length ? stages.map((st) => {
    const rounds = st.rounds.length ? st.rounds : [{ no: null, name: '' }];
    const isBracket = ['single_elim', 'double_elim', 'playoff'].includes(st.type) && st.draw;
    return el('div', { className: 'tstage' }, el('h3', {}, st.name), ...(st.standings || []).map(standingsTable), isBracket ? bracket(st, byId, who) : null, ...rounds.map((rd) => {
      const list = st.series_ids.map((x) => byId[x]).filter((s) => s && (rd.no === null || s.round === rd.no));
      const body = list.length ? el('ul', { className: 'tseries' }, ...list.map(seriesItem)) : el('p', { className: 'empty' }, st.draw ? 'No series in this round.' : 'Not drawn yet.');
      if (st.series_ids.length > BIG_STAGE && list.length) {
        return el('details', { className: 'tfold' }, el('summary', { className: 'tsub' }, rd.name || 'Series', el('span', {}, ` · ${list.length} series`)), body);
      }
      return el('div', {}, rd.name ? el('p', { className: 'tsub' }, rd.name, rd.deadline ? el('span', {}, ` · deadline ${localTime(rd.deadline)}`) : null) : null, body);
    }));
  }) : [el('p', { className: 'empty' }, 'Nothing yet.')]));
}

function drawTournament(d) {
  const t = d.tournament, r = d.registration;
  document.title = `${t.name} - Park Nova`;
  const circ = t.circuit && t.circuit.name;
  $('back').textContent = circ ? `← ${circ}` : '← All tournaments'; $('back').href = circ ? circuitUrl(circ, t.circuit.year) : '/tournament';
  $('title').textContent = t.name;
  $('sub').hidden = !t.archived;
  if (t.archived) {
    $('sub').replaceChildren('Played on Board Game Arena; the results come from the organizers’ sheet', t.archived.source ? el('span', {}, ' (', el('a', { href: t.archived.source, target: '_blank', rel: 'noopener' }, 'open it'), ')') : null,
      '. Every game links to its BGA table and its replay here.');
  } else if ((t.settings || {}).venue === 'bga') {
    $('sub').hidden = false;
    $('sub').textContent = 'The games are played on Board Game Arena: play each game there, then report its table on the match page.';
  }
  $('fmt').replaceWith(Object.assign(formatLine(d.brief || []), { id: 'fmt' }));
  $('chips').replaceChildren(...(t.archived ? [] : chips(t.settings, r))); $('chips').hidden = !!t.archived;   // (an archived tournament was played on BGA: the site's settings never applied)
  $('statusbox').hidden = !!t.archived;
  if (!t.archived) statusPanel(d);
  const real = d.stages.filter((st) => !st.virtual);
  $('rules').replaceChildren(t.archived ? '' : el('ul', { className: 'trules' }, ...rulesList(t.settings).map((x) => el('li', {}, cap1(x)))),
    ...(real.length ? [el('ol', { className: 'tstagelist' }, ...real.map((st) => el('li', {}, el('span', {}, el('b', {}, st.name), ': ', stageText(st)))))] : []));
  drawEntrants(d);
  drawStages(d);
  applyFocus();
  drawSched(d);
  $('box').hidden = false;
}

// ---- the list ------------------------------------------------------------------------------------------------------------------------------------------
const GROUPS = [['open', 'Sign-up open'], ['upcoming', 'Coming up'], ['underway', 'Underway'], ['finished', 'Finished']];
function card(t) {
  return el('a', { className: 'tcard', href: '/tournament?id=' + encodeURIComponent(t.id) },
    el('div', { className: 'tcardhead' }, el('h3', {}, t.name), badge(badgeOf(t.registration))),
    formatLine(t.stages || []), el('ul', { className: 'tchips' }, ...chips(t.settings, t.registration)),
    t.phase === 'upcoming' || t.registration.state === 'open' ? el('p', { className: 'treg' }, signupLine(t.registration)) : null);      // (once it is under way the sign-up is old news)
}
function drawList(all, circuits) {
  const box = $('listbox');
  const list = all.filter((t) => !t.archived);
  if (!all.length) { box.replaceChildren(el('section', {}, el('p', { className: 'empty' }, 'No tournaments yet.'))); box.hidden = false; return; }
  const key = (t) => (t.registration.state === 'open' ? 'open' : t.phase || 'upcoming');
  box.replaceChildren(...GROUPS.map(([k, name]) => {
    const items = list.filter((t) => key(t) === k);
    return items.length ? el('section', { className: 'tgroup' }, el('h2', {}, name, el('span', { className: 'tcount' }, String(items.length))), el('div', { className: 'tcards' }, ...items.map(card))) : null;
  }).filter(Boolean));
  const secs = circuitSections(circuits);                                // (Emu Cup, Ostrich Owlympics, Snark Nova: js/circuits.js, from the same answer)
  if (secs.length) box.append(el('h2', { className: 'tcirchead' }, 'Circuits'), ...secs);
  box.hidden = false;
}

// ---- the viewer's own series with the next thing to do (`mine` of GET /api/tournaments, logged in only; shown only when there is one)
function drawMine(d) {
  if (!d) { $('minebox').hidden = true; return; }
  try {
    $('minebox').hidden = !d.series.length;
    $('mine').replaceChildren(...d.series.map((x) => {
      const text = x.action.text.replace('{time}', x.action.time ? localTime(x.action.time) : '');
      const link = x.action.kind === 'play' && x.action.game_id ? '/play.html?game=' + encodeURIComponent(x.action.game_id) : x.action.match ? '/match?id=' + encodeURIComponent(x.action.match) : '/tournament?id=' + encodeURIComponent(x.tournament.id);
      const todo = !['wait', 'soon'].includes(x.action.kind);                    // (a series waiting for someone else: a plain line, not a button)
      return el('li', {}, todo ? el('a', { className: 'btnlink', href: link }, text) : el('a', { className: 'twait', href: link }, text),
        el('span', { className: 'tmeta' }, `${x.tournament.name}${x.label ? ', ' + x.label : ''} · against ${x.opponent || 'a player still to be decided'} · ${x.format} ${x.score.a}-${x.score.b}${x.deadline ? ' · deadline ' + localTime(x.deadline) : ''}`));
    }));
  } catch (e) { $('minebox').hidden = true; }
}

let loadedAs;                                                        // (the account the page was drawn for: undefined = not drawn yet)
const accountKey = () => (window.arkAccount ? window.arkAccount.id || window.arkAccount.username : null);
async function load() {
  loadedAs = accountKey();
  try {
    if (!id && circuitName) {
      $('back').textContent = '← All tournaments'; $('back').href = '/tournament';
      await drawCircuitPage(circuitName, circuitYear, { title: $('title'), sub: $('sub'), box: $('listbox'), say });
      return;
    }
    if (!id) {
      const d = await call('GET', '');                                   // (one request: the cards, the circuits and the viewer's series)
      drawMine(d.mine);
      drawList(d.tournaments, d.circuits);
      return;
    }
    drawTournament(await call('GET', '/' + encodeURIComponent(id)));
  } catch (e) { say(e.status === 404 ? 'No such tournament (or tournaments are not available here).' : e.message); }
}
$('timesbtn').onclick = () => openTimesDialog(id, { onChange: () => load() });
$('login').onclick = () => openAccountDialog('login');
for (const [btn, path] of [['register', 'register'], ['unregister', 'unregister'], ['checkin', 'check_in']]) {
  $(btn).onclick = async () => {
    say('');
    if (btn === 'unregister' && !confirm('Leave this tournament? You lose your place.')) return;
    $(btn).disabled = true;
    try { await call('POST', `/${encodeURIComponent(id)}/${path}`, {}); await load(); }
    catch (e) { if (e.status === 401) openAccountDialog('login'); else say(e.message); }
    finally { $(btn).disabled = false; }
  };
}
// The first draw waits for account.js to say who is logged in (its first `account-changed`, or 1.5 s when the accounts are off), so the page is drawn once, not
// once as a visitor and again as the player (every request twice, and two late Circuits parts); afterwards only a real log in / log out draws it again.
document.addEventListener('account-changed', () => { if (accountKey() !== loadedAs) load(); });
if (window.arkAccount !== undefined) load();
else setTimeout(() => { if (loadedAs === undefined) load(); }, 1500);
