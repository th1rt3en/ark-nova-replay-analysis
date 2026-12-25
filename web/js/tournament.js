// [module] The public page of a tournament (web/tournament.html?id=TR3; without an id: the list of tournaments), docs/tournament_revamp_plan.md sections 11 and 12.
// The list (owner 2026-12-22, the look of the Adventure Playground): the viewer's own series on top, the open tournaments as cards at the left (format, settings, how full, the viewer's own
// state), the ones underway and finished as rows at the right, the circuits below.
// A tournament's page: at the left the viewer's place (where they stand, the one thing to do next, sign-up -> check-in -> play, the places, their play times), at the right the tabs Bracket,
// Table, Matches, Players and Rules; a tab is there only when the tournament has something for it.
// GET /api/tournaments, GET /api/tournaments/<id>, POST .../register | unregister | check_in; the play times and the series' suggested times: js/timeslots.js. Every time is in the reader's own time zone. Styles: css/tournament.css.
import { localDayTime, localTime } from './localtime.js';
import { openAccountDialog } from './account.js';
import { face } from './lobby-parts.js';
import { onPush, pushReady } from './push.js';
import { seriesTable } from './series-table.js';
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
let asPlayer = null;                                                    // (an admin looks at the page as one of its players: `&as=<name>`, only what everybody may see)
const player = () => asPlayer || me();                                  // (whose matches the page shows as "yours")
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
  if (you.status === 'waitlisted') return { cls: 'wait', text: `Waiting list${you.position ? ', #' + you.position : ''}` };
  if (you.status === 'disqualified') return { cls: 'out', text: 'Disqualified' };
  return null;                                                                   // (withdrawn: like a player who never signed up)
}
const icon = (inner, cls = '') => { const t = document.createElement('template'); t.innerHTML = `<span class="ic ${cls}" aria-hidden="true"><svg viewBox="0 0 24 24">${inner}</svg></span>`; return t.content.firstChild; };          // (the fixed pictures below only)
const ICON = { cup: '<path d="M7 4h10v5a5 5 0 0 1-10 0zM7 5H3v2a4 4 0 0 0 4 4M17 5h4v2a4 4 0 0 1-4 4M12 14v4M8 20h8"/>', play: '<path d="M7 5v14l11-7z"/>', flag: '<path d="M6 21V4h11l-2 4 2 4H6"/>', soon: '<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/>' };
const badge = (b) => (b ? el('span', { className: 'tbadge ' + b.cls }, b.text) : null);

// ---- what kind of game it is, and how full it is (the cards of the list) --------------------------------------------------------------------------
const cap1 = (x) => x.charAt(0).toUpperCase() + x.slice(1);
function clockText(tc) {
  if (tc === 'none') return 'None';
  if (!tc) return 'Normal';
  return tc.speed ? cap1(tc.speed) : `${Math.round(tc.start / 60)} min + ${tc.increment} s`;
}
const PROC_BY = { fixed: 'Fixed map', random_mirror: 'Same map for both', random_each: 'One each, drawn', sydney: 'Sydney', darwin: 'Darwin', free_pick: 'Map pick', admin: 'Set by the admins' };          // (a stage's map procedure decides its maps, else the game mode)
const DEFAULT_MODE = 'random-mirrored';                                         // (engine/map_select.py: what a tournament without a mode plays)
const mapsBy = (s, stages) => [...new Set((stages.length ? stages : [{}]).flatMap((st) => (st.maps && st.maps.length ? st.maps.map((x) => PROC_BY[x] || x) : [MAPS_BY[s.game_mode || DEFAULT_MODE]])))].join(', ');
const MAPS_BY = { original: 'One each, drawn', 'random-mirrored': 'Same map for both', 'free-select': 'Map pick', ark960: 'Ark960' };
const packsOf = (mo = {}) => [mo.pack1 && 'Pack 1', mo.pack2 && 'Pack 2', mo.bdw && 'BDW', mo.alt && 'alternative maps'].filter(Boolean);
const facts = (rows) => el('span', { className: 'tfacts' }, ...rows.filter((x) => x[1]).flatMap(([k, v]) => [el('span', {}, k), el('b', {}, v)]));
function gameFacts(t) {
  const s = t.settings || {}, packs = packsOf(s.map_options), formats = [...new Set((t.stages || []).map((x) => x.format).filter(Boolean))];
  return facts([['Game', s.marine_worlds === true ? 'Marine Worlds' : s.marine_worlds === 'coin' ? 'Base or Marine Worlds' : 'Base game'], ['Clock', clockText(s.time_control)],
    ['Maps', mapsBy(s, t.stages || [])], ['Series', formats.join(', ')], ['Packs', packs.join(', ')]]);
}
const formatLine = (stages) => (stages.length ? stages.map((st) => st.name).join(', then ') : 'Series set by the admins');
const playersText = (r) => `${r.count} player${r.count === 1 ? '' : 's'}`;
const placesText = (r) => (r.cap ? `${r.count} of ${r.cap} places taken` : `${playersText(r)} signed up`) + (r.waitlist ? `, ${r.waitlist} waiting` : '');
function placesBar(r) {
  if (!r.cap) return null;
  const bar = el('span', { className: 'tbar', role: 'progressbar' }, el('i', { style: `width: ${Math.min(100, Math.round(100 * r.count / r.cap))}%` }));
  for (const [k, v] of [['aria-valuemin', 0], ['aria-valuemax', r.cap], ['aria-valuenow', r.count], ['aria-label', 'Places taken']]) bar.setAttribute(k, String(v));
  return bar;
}
function signupText(r) {
  if (r.state === 'none') return 'The admins choose the players';
  if (r.state === 'not_open') return `opens ${localDayTime(r.opens_at)}`;
  if (r.check_in_state === 'open' && r.check_in) return `check-in until ${localDayTime(r.check_in.closes_at)}`;
  if (r.state === 'open' && r.cap && r.count >= r.cap) return 'full, waiting list';
  if (r.state === 'open') return r.closes_at ? `closes ${localDayTime(r.closes_at)}` : 'sign-up open';
  return 'sign-up closed';
}

const isMe = (s, x) => !!(player() && s.players && s.players[x] && s.players[x].id === player().id);
// The standings of a round robin / league (computed by the server from the results: tournaments/standings.py).
const DECIDED = { points: 'points', series_wins: 'series won', game_diff: 'game record', game_wins: 'games won', h2h: 'head-to-head', sb_series: 'Sonneborn-Berger',
  sb_game: 'Sonneborn-Berger (games)', buchholz: 'Buchholz', tiebreak_match: 'tiebreak match', coin: 'coin flip' };
const num = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(2).replace(/0$/, ''));
function standingsTable(tbl, title) {                                  // (the look of the Matches tab, css/series-table.css; `title`: only where there are several tables)
  const extra = tbl.tiebreakers.filter((k) => ['sb_series', 'sb_game', 'buchholz'].includes(k)), mine = player() && player().id;
  const heads = [['#', 'srank'], ['Player', 'sname'], ['Played'], ['W'], ['D'], ['L'], ['Games'], ['Points'], ...extra.map((k) => [cap1(DECIDED[k])])];
  const body = el('tbody', {}, ...tbl.rows.map((r) => el('tr', { className: r.played || r.game_wins || r.game_losses ? '' : 'new', dataset: { p: r.account || '' } }, el('td', { className: 'srank' }, String(r.rank)), el('td', { className: 'sname' + (mine && r.account === mine ? ' pick' : '') }, r.username),
    ...[r.played, r.won, r.drawn, r.lost].map((v) => el('td', {}, String(v))), el('td', {}, `${r.game_wins} – ${r.game_losses}`), el('td', { className: 'spoints' }, el('b', {}, num(r.points))), ...extra.map((k) => el('td', {}, num(r[k]))))));
  const head = el('thead', {}, el('tr', {}, ...heads.map(([h, cls]) => { const th = el('th', { className: cls || '' }, h); th.scope = 'col'; return th; })));
  return [title && el('h3', { className: 'mband' }, title), el('div', { className: 'sscroll' }, el('table', { className: 'standings' }, head, body)),
    el('p', { className: 'snote' }, `${tbl.complete ? 'Final table. ' : ''}Points ${tbl.points === 'games' ? 'per game won' : tbl.points === 'series' ? 'per series won' : 'by the format'}; tiebreakers: ${tbl.tiebreakers.map((k) => DECIDED[k]).join(', ') || 'none'}.`)].filter(Boolean);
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
const CLOCK = { slow: '15 minutes + 40 seconds', normal: '10 minutes + 30 seconds', fast: '5 minutes + 20 seconds' };          // (live/clock.py PRESETS)
const clockRule = (s) => (s.time_control === 'none' ? 'no clock' : s.time_control ? (s.time_control.speed ? CLOCK[s.time_control.speed] : `${Math.round(s.time_control.start / 60)} min + ${s.time_control.increment} s a turn`) : CLOCK.normal);
function mapsRule(s) {
  const mo = s.map_options || {};
  const packs = ['the base maps', mo.pack1 && 'Map Pack 1', mo.pack2 && 'Map Pack 2', mo.bdw && 'the Board Design Workshop maps', mo.alt === 'include' && 'the alternative maps'].filter(Boolean);
  return `maps from ${packs.join(', ')}${mo.alt === 'replace' ? ' (the alternative maps in place of 1-8)' : ''}`;
}
// the settings as pairs [what, the rule], for the Rules tab; `settingsText` = the same in one sentence (a stage with settings of its own)
function rulesRows(s = {}, byMode = true) {                             // (byMode: some games take their maps by the game mode, not by a map procedure of their stage)
  return [['Game', [s.marine_worlds === true ? 'with Marine Worlds' : s.marine_worlds === 'coin' ? 'Marine Worlds or not by a coin flip' : 'without Marine Worlds', s.peaceful ? 'peaceful mode (the hostile animals use their peaceful effects)' : '', s.promo_cards ? 'with the promo cards' : '', 'every game is rated']],
    ['Maps', [byMode || s.game_mode === 'ark960' ? MODE[s.game_mode || DEFAULT_MODE] : '', mapsRule(s)]],
    ['Clock', [clockRule(s), (s.policies || {}).time_out === 'claim_or_replay' ? 'when a clock runs out, the other player claims the win or asks for the game to be played again' : '']],
    ['Upgrades', rulesText(s.rules)],
    ['First player', [{ player_a: 'the first player of game 1 is the first-named player', white: 'White goes first in game 1', random: 'the first player of game 1 is drawn' }[s.first_player || 'random'] + '; later games alternate']],
    ['Ties', [(s.policies || {}).true_tie === 'draw' ? 'a true tie is a draw' : 'a true tie goes to the player who went second']]]
    .map(([k, v]) => [k, v.filter(Boolean)]).filter(([, v]) => v.length);
}
const settingsText = (s, byMode) => rulesRows(s, byMode).flatMap(([, v]) => v).join('; ') + '.';
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const TB = { series_wins: 'series won', game_diff: 'game record', game_wins: 'games won', h2h: 'head-to-head (if they all met)', sb_series: 'Sonneborn-Berger', sb_game: 'Sonneborn-Berger per game',
  buchholz: 'Buchholz', tiebreak_match: 'a tiebreak match', coin: 'a coin flip' };
function stageText(st, base = {}) {                                     // (base: the tournament's settings, under the stage's own)
  const c = st.config || {}, parts = [STAGE[st.type] || st.type];
  const role = { upper: c.names && c.names.upper, lower: c.names && c.names.lower, final: 'Final', grand_final: 'Grand Final', third_place: 'third place' };          // (the rounds with a series length or a map procedure of their own)
  const perRole = (o, text) => {                                       // "Bo3; Final Bo5"; both brackets named: the default is used nowhere
    const own = Object.keys(role).filter((k) => o[k]), both = o.upper && o.lower;
    return [...(o.default && !both ? [text(o.default)] : []), ...own.filter((k) => both || !o.default || text(o[k]) !== text(o.default)).map((k) => `${role[k]} ${text(o[k])}`)].join('; ');
  };
  if (c.formats) parts.push(perRole(c.formats, fmtText));
  if (st.type === 'league') parts.push(c.opponents ? `each player meets ${c.opponents} different opponents` : plural((st.rounds || []).length, 'round'));   // (an archived league has its rounds, not a count of opponents)
  const drawn = ((st.draw || {}).groups || []).length;                 // (an archived stage names its groups in the draw, not in the config)
  if (st.type === 'round_robin') parts.push(`${c.groups || (!c.group_size && drawn) ? plural(c.groups || drawn, 'group') : c.group_size ? 'groups of ' + c.group_size : 'groups'}${c.legs === 2 ? ', everyone twice' : ''}`);
  if (c.third_place) parts.push('a match for third place');
  if (st.type === 'double_elim') parts.push(`a loss in ${c.names.upper} drops you to ${c.names.lower}, a loss there ends your run`);
  if (st.type === 'playoff') parts.push(`the top ${c.top} of every table of the stage before`);
  if (st.type === 'determination') parts.push(`places ${c.ranks.join(' and ')} of every table meet`);
  if (c.standings) parts.push(`points ${c.standings.points === 'games' ? 'per game won' : c.standings.points === 'series' ? 'per series won (a draw ½)' : 'by the format'}; ties: ${c.standings.tiebreakers.map((k) => TB[k]).join(', ') || 'shared'}`);
  if (c.maps) parts.push(`maps: ${c.maps.type ? PROC[c.maps.type] || c.maps.type : perRole(c.maps, (m) => PROC[m.type] || m.type)}`);
  if (st.settings && Object.keys(st.settings).length) parts.push('own settings: ' + settingsText({ ...base, ...st.settings }, !c.maps).replace(/\.$/, ''));
  return parts.join(' · ');
}

// ---- a bracket: one column per round, each series a box (players, score, a link to its game)
// (a double elimination: the upper bracket with the grand final, and the lower bracket below it)
function brackets(st, byId, who) {
  const lower = st.type === 'double_elim' && st.config && st.config.names && st.config.names.lower;
  const isLower = (rd) => rd.name.startsWith(lower + ' ');
  if (!lower || !st.rounds.some(isLower)) return [bracket(st, byId, who)];
  return [bracket(st, byId, who, st.rounds.filter((rd) => !isLower(rd))), bracket(st, byId, who, st.rounds.filter(isLower))];
}
function bracket(st, byId, who, rounds = st.rounds) {
  const ids = Object.values((st.draw && st.draw.series) || {}).filter((x) => byId[x]);
  const box = el('div', { className: 'bracket' });
  let most = 1;
  for (const rd of rounds) {
    const body = el('div', { className: 'bbody' });
    const here = ids.filter((x) => byId[x].round === rd.no);
    most = Math.max(most, here.length);
    for (const sid of here) {
      const s = byId[sid], m = s.matches.find((x) => x.status === 'open' || x.status === 'started') || s.matches[0];
      const hs = s.spec && s.spec.head_start;                                 // (the head start is in the score: mark it)
      const known = s.players && s.players.a && s.players.b;
      const score = (x) => (s.bye || !known ? '' : String(s.score[x]) + (hs && hs.slot === x ? '*' : ''));
      const line = (x) => el('span', { className: 'bline' + (s.winner === x ? ' win' : '') + (!s.players[x] ? ' tbd' : '') + (isMe(s, x) ? ' me' : ''), dataset: { p: (s.players[x] && s.players[x].id) || '' } }, el('span', {}, who(s, x)), el('span', { title: hs && hs.slot === x ? `includes a ${hs.wins}-0 head start` : '' }, score(x)));
      const inner = [line('a'), line('b'), hs ? el('span', { className: 'bhs' }, `* ${hs.wins}-0 head start`) : null];
      const cls = 'bbox' + (isMe(s, 'a') || isMe(s, 'b') ? ' mine' : '');
      body.append(m ? el('a', { className: cls, title: s.label || '', href: '/match?id=' + encodeURIComponent(m.id) }, ...inner) : el('div', { className: cls }, ...inner));
    }
    box.append(el('div', { className: 'bcol' }, el('h4', {}, rd.name), body));
  }
  box.style.setProperty('--most', String(most));                              // (the longest round gives the height)
  return box;
}

// ---- a tournament's status panel: the badge, one sentence on where the viewer stands, the next thing to do --------------------------------------
function statusPanel(d) {
  const r = d.registration, you = r.you, phase = d.phase;
  const st = you && you.status !== 'withdrawn' ? you.status : null;
  const ci = r.check_in;
  let big = '', small = '';
  const show = { login: false, register: false, checkin: false, unregister: false };
  if (d.cancelled) { big = 'This tournament was cancelled.'; small = cap1(d.cancelled.reason) + (/[.!?]$/.test(d.cancelled.reason) ? '' : '.'); }
  else if (st === 'disqualified') big = 'You were disqualified from this tournament.';
  else if (st === 'confirmed') {
    big = phase === 'finished' ? '' : phase === 'underway' ? "You're playing in this tournament." : "Your place is confirmed.";
    if (phase === 'upcoming') small = ci ? 'You checked in. The first series appear on this page and under Your series once the stage is drawn.' : 'The first series appear on this page and under Your series once the stage is drawn.';
  } else if (st === 'registered') {
    if (r.check_in_state === 'open') { big = `The check-in is open until ${localTime(ci.closes_at)}.`; small = 'Check in to keep your place: only the players who check in play.'; show.checkin = true; }
    else if (r.check_in_state === 'closed') { big = 'The check-in closed before you checked in.'; small = 'Only the players who checked in play.'; }
    else { big = "You're signed up."; small = ci ? 'Only the players who check in play.' : ''; }
  } else if (st === 'waitlisted') {
    big = you.position ? `You're #${you.position} on the waiting list.` : "You're on the waiting list.";
    small = d.stages.some((x) => x.draw) ? '' : 'You move up by yourself when a place comes free.';          // (nobody moves up once a stage is drawn)
  } else {
    if (you && you.status === 'withdrawn') small = 'You left this tournament.';
    if (r.state === 'none') big = 'The admins choose the players of this tournament.';
    else if (r.state === 'not_open') big = `The sign-up opens ${localTime(r.opens_at)}.`;
    else if (r.state === 'closed') big = 'The sign-up is closed.';
    else {
      big = r.closes_at ? `The sign-up is open until ${localTime(r.closes_at)}.` : 'The sign-up is open.';
      if (r.cap && r.count >= r.cap) small = [small, 'Every place is taken: you can join the waiting list.'].filter(Boolean).join(' ');
      if (me()) show.register = true; else if (window.arkAccountsEnabled) show.login = true;
    }
  }
  if (r.open && ACTIVE.includes(st)) show.unregister = true;
  const b = d.cancelled ? { cls: 'out' } : badgeOf(r) || {};
  // the headline is the state in a few words, the sentence below says the rest
  const headline = d.cancelled ? 'Cancelled' : { confirmed: phase === 'finished' ? 'You played' : "You're in", registered: r.check_in_state === 'open' ? 'Check in now' : r.check_in_state === 'closed' ? 'Missed the check-in' : "You're signed up", waitlisted: 'Waiting list', disqualified: 'Disqualified' }[st]
    || (r.state === 'none' ? 'By invitation' : phase === 'finished' ? 'Finished' : phase === 'underway' ? 'Underway' : 'You are not signed up');
  $('statustext').replaceChildren(el('h3', { className: 't-' + (b.cls || 'none') }, headline), el('p', {}, [big, small].filter((x) => x && x !== "You're signed up.").join(' ')));
  for (const [k, v] of Object.entries(show)) $(k).hidden = !v;
  $('actions').hidden = !Object.values(show).some(Boolean);
  $('register').textContent = r.cap && r.count >= r.cap ? 'Join the waiting list' : you && you.status === 'withdrawn' ? 'Sign up again' : 'Sign up';
  // the places
  $('places').hidden = r.state === 'none';
  $('places').replaceChildren(...[placesBar(r), el('p', { className: 'mut' }, placesText(r))].filter(Boolean));
  // sign-up -> check-in -> play: what is over, what is on now, what comes
  const steps = $('steps');
  steps.hidden = r.state === 'none' || !!d.cancelled;
  if (!steps.hidden) {
    const span = (a, z) => (a && z ? `${localDayTime(a)} to ${localDayTime(z)}` : a ? `from ${localDayTime(a)}` : z ? `until ${localDayTime(z)}` : '');
    const items = [['Sign-up', r.state === 'closed' ? (r.closes_at ? `closed on ${localDayTime(r.closes_at)}` : 'closed') : r.state === 'not_open' ? span(r.opens_at, r.closes_at) : span(null, r.closes_at) || 'open', r.state === 'closed' ? 'done' : r.state === 'open' ? 'now' : '']];
    if (ci) items.push(['Check-in', st === 'confirmed' ? 'you checked in' : span(ci.opens_at, ci.closes_at), st === 'confirmed' || r.check_in_state === 'closed' ? 'done' : r.check_in_state === 'open' ? 'now' : '']);
    items.push(['Play', phase === 'finished' ? 'finished' : phase === 'underway' ? 'underway' : 'after the draw', phase === 'finished' ? 'done' : phase === 'underway' ? 'now' : '']);
    steps.replaceChildren(...items.map(([n, w, cls]) => el('li', { className: cls }, el('b', {}, n), w)));
  }
}

// ---- the Tournament Center (owner 2026-12-25): a player of the tournament sees their matches, each with its score and, until it is over, the way to its lobby. Whoever does not play in it has no
// such panel, the tournament has the page for itself; only a tournament that players can still sign up for shows its sign-up there.
function centerPanel(d) {
  const p = player(), all = p ? d.series.filter((s) => !s.bye && s.status !== 'cancelled' && playersOf(s).split(' ').includes(p.id)) : [];
  const you = d.registration.you, entrant = !!you && ACTIVE.includes(you.status), signUp = d.phase === 'upcoming' && ['open', 'not_open'].includes(d.registration.state);
  const show = !d.tournament.archived && (all.length > 0 || entrant || signUp);
  $('statusbox').hidden = !show;
  $('box').classList.toggle('solo', !show);
  $('signbox').hidden = all.length > 0;
  $('center').hidden = !all.length;
  if (!show) return;
  if (!all.length) { statusPanel(d); return; }
  $('center').replaceChildren(...all.map((s) => {
    const mine = s.players.a && s.players.a.id === p.id ? 'a' : 'b', theirs = mine === 'a' ? 'b' : 'a', opp = s.players[theirs] ? s.players[theirs].username : 'Still to be decided';
    const over = s.status === 'finished', next = s.matches.find((m) => ['open', 'starting', 'started'].includes(m.status));
    const how = over ? (s.winner === mine ? 'won' : s.winner === theirs ? 'lost' : 'draw') : '';
    return el('li', { className: over ? 'over' : '' }, el('span', { className: 'cwho' }, el('b', {}, opp), el('small', {}, s.code || s.label || s.id)),
      el('span', { className: 'cscore ' + how }, `${s.score[mine]} – ${s.score[theirs]}`),
      !over && next ? el('a', { className: 'go', href: '/match?id=' + encodeURIComponent(next.id), target: '_blank', rel: 'noopener' }, 'Lobby') : el('span', { className: 'cend' }, { won: 'Won', lost: 'Lost', draw: 'Draw' }[how] || ''));
  }));
}

// ---- one player's matches: a click on an entrant highlights their series, bracket lines and table row (and opens the folded rounds that have them); again: off
let focus = null;
const playersOf = (s) => ['a', 'b'].map((x) => (s.players && s.players[x] && s.players[x].id) || '').join(' ');
function applyFocus() {
  const root = $('stagebox');
  root.classList.toggle('tfocusing', !!focus);
  for (const n of root.querySelectorAll('[data-p]')) n.classList.toggle('tfocus', !!focus && n.dataset.p.split(' ').includes(focus));
  for (const n of root.querySelectorAll('.tents [data-id]')) { n.classList.toggle('on', n.dataset.id === focus); n.setAttribute('aria-pressed', String(n.dataset.id === focus)); }
  if (focus) for (const dt of root.querySelectorAll('details.tfold')) if (dt.querySelector('.tfocus')) dt.open = true;
  const on = focus && root.querySelector(`.tents [data-id="${CSS.escape(focus)}"]`), note = $('focusnote');
  note.hidden = !on;
  if (on) note.replaceChildren(on.dataset.name, el('span', { ariaHidden: 'true' }, '×'));
  if (on) note.setAttribute('aria-label', `Stop highlighting ${on.dataset.name}`);
}
function entrantsPanel(d) {
  const mine = d.registration.you && d.registration.you.entrant;
  const row = (e, note) => {
    const b = el('button', { type: 'button', className: e.id === mine || (player() && e.account_a === player().id) ? 'me' : '', dataset: { id: e.account_a || '', name: e.username } }, face(e, 'tface'), el('span', {}, e.username, e.elo != null ? el('em', {}, ` (${e.elo})`) : ''), el('small', {}, [note, e.player_id || 'no ID yet'].filter(Boolean).join(' · ')));
    b.onclick = () => { focus = focus === e.account_a ? null : e.account_a; setPlayer(focus); applyFocus(); if (focus) { const t = tabs.find((x) => ['bracket', 'table', 'series'].includes(x.key) && x.panel.querySelector('.tfocus')); if (t) openTab(t.key); } };
    return el('li', {}, b);
  };
  const ci = !!d.registration.check_in;
  const inn = d.entrants.filter((e) => ['registered', 'confirmed'].includes(e.status));
  const wl = d.entrants.filter((e) => e.status === 'waitlisted').sort((a, b) => (a.signed_up_at || a.created_at || '').localeCompare(b.signed_up_at || b.created_at || ''));
  return [inn.length ? el('div', { className: 'mhead' }, ...['Player', 'Player ID', 'Player', 'Player ID'].map((x) => el('span', {}, x))) : null, inn.length ? el('ul', { className: 'tents' }, ...inn.map((e) => row(e, e.status === 'registered' && ci ? 'not checked in' : ''))) : waiting('Nobody yet', ''),
    wl.length ? el('h3', { className: 'mband' }, 'Waiting list') : null, wl.length ? el('ul', { className: 'tents' }, ...wl.map((e, i) => row(e, '#' + (i + 1)))) : null];
}

const BRACKETS = ['single_elim', 'double_elim', 'playoff'];
const waiting = (head, text) => el('div', { className: 'twaiting' }, el('b', {}, head), text ? el('p', { className: 'mut' }, text) : null);
// when a stage is played: from the opening of its first round to the last deadline ('' without dates)
function stageDates(st) {
  const from = (st.rounds || []).map((r) => r.opens_at).filter(Boolean).sort()[0], to = (st.rounds || []).map((r) => r.deadline).filter(Boolean).sort().pop();
  return from && to ? `played from ${localDayTime(from)} to ${localDayTime(to)}` : to ? `played until ${localDayTime(to)}` : from ? `starts ${localDayTime(from)}` : '';
}
function rulesPanel(d) {
  const t = d.tournament, real = d.stages.filter((st) => !st.virtual);
  const rows = [...real.map((st) => [st.name, [stageDates(st), stageText(st, t.settings)].filter(Boolean)]), ...(t.archived ? [] : rulesRows(t.settings, !real.length || real.some((st) => !(st.config || {}).maps)))];
  return [rows.length ? el('dl', { className: 'trules' }, ...rows.flatMap(([k, v]) => [el('dt', {}, k), el('dd', {}, ...v.map((x) => el('span', {}, cap1(x) + '.')))])) : waiting('No rules yet', '')];
}
// the tabs of a tournament: [key, name, what stands in it, is it worth opening first]
function stagePanels(d) {
  const byId = Object.fromEntries(d.series.map((s) => [s.id, s]));
  const who = (s, x) => (s.players && s.players[x] ? s.players[x].username : s.slots && s.slots[x] ? (s.slots[x].bye ? 'bye' : `${s.slots[x].take || 'winner'} of ${(byId[s.slots[x].from] || {}).label || s.slots[x].from}`) : 'open');
  const stages = d.stages.filter((st) => st.series_ids.length || !st.virtual);
  const br = stages.filter((st) => BRACKETS.includes(st.type)), tb = stages.filter((st) => (st.standings || []).length || ['round_robin', 'league'].includes(st.type));
  const named = (list, st) => (list.length > 1 ? el('h3', {}, st.name) : null);
  const out = [];
  if (br.length && !(d.tournament.hide_tabs || []).includes('bracket')) out.push({ key: 'bracket',          // (hide_tabs: set by hand on a single tournament)
    name: 'Bracket', drawn: br.some((st) => st.draw), kids: () => (br.some((st) => st.draw) ? br.filter((st) => st.draw).flatMap((st) => [named(br, st), ...brackets(st, byId, who)]) : [waiting('Not drawn yet', 'The bracket appears here after the draw.')]) });
  if (tb.length) out.push({ key: 'table', name: 'Table', drawn: tb.some((st) => (st.standings || []).length), kids: () => (tb.some((st) => (st.standings || []).length) ? tb.filter((st) => (st.standings || []).length).flatMap((st) => st.standings.flatMap((x) => standingsTable(x, [tb.length > 1 && st.name, x.group && `Group ${x.group}`].filter(Boolean).join(' · ')))) : [waiting('Not drawn yet', 'The tables appear here after the draw.')]) });
  const played = stages.filter((st) => st.series_ids.length), archived = !!d.tournament.archived;                // (a stage that is not drawn yet has no matches to show)
  if (d.series.length) out.push({ key: 'series', name: 'Matches', drawn: false, kids: () => {
    const only = filterNow(d), mine = player() && player().id;
    const all = played.flatMap((st) => (st.rounds.length ? st.rounds : [{ no: null, name: '' }]).map((rd) => ({ st, rd, all: st.series_ids.map((x) => byId[x]).filter((s) => s && (rd.no === null || s.round === rd.no)) }))).filter((x) => x.all.length);
    const sections = all.map(({ st, rd, all: rows }) => {
      const list = rows.filter((s) => !only || playersOf(s).split(' ').includes(only)), fold = archived && st.series_ids.length > BIG_STAGE;
      const title = [played.length > 1 && st.name, rd.name].filter(Boolean).join(' · ') || st.name;
      return { list, fold: fold ? `${st.id}/${rd.no}` : '', title: fold ? `${title} (${list.length})` : all.length > 1 ? title : '' };          // (one stage with one round needs no heading)
    }).filter((x) => x.list.length);
    return [sections.length ? seriesTable({ sections, who, me: mine, pick: only || mine, archived }) : waiting('No matches', 'This player has no matches yet.')];
  } });
  return out;
}

// ---- the Matches tab's filter (top right): the matches of one player. Until something is chosen it is the viewer, when they play in this tournament
let onlyPlayer = null, shownTour = null;                                // (onlyPlayer: null = not chosen, '' = all players, else an account id)
const inDraw = (d) => new Set(d.series.flatMap((s) => playersOf(s).split(' ')).filter(Boolean));
function filterNow(d) {
  const ids = inDraw(d);
  if (onlyPlayer !== null) return ids.has(onlyPlayer) ? onlyPlayer : '';
  return player() && ids.has(player().id) ? player().id : '';
}
function setPlayer(id) {
  onlyPlayer = id;
  const t = tabs.find((x) => x.key === 'series');
  if (!t) return;
  t.panel.replaceChildren(...t.kids());
  $('tfilter').value = filterNow(shownTour);
  applyFocus();
}
function playerFilter(d) {
  const names = new Map(d.entrants.map((e) => [e.account_a, e.username])), ids = [...inDraw(d)], mine = player() && ids.includes(player().id) ? player().id : null;
  const rest = ids.filter((x) => x !== mine).map((x) => [x, names.get(x) || x]).sort((a, b) => a[1].localeCompare(b[1], undefined, { sensitivity: 'base' }));
  const s = el('select', { id: 'tfilter', className: 'tfilter', hidden: true }, ...(mine ? [el('option', { value: mine }, `${names.get(mine) || player().username} (you)`)] : []), el('option', { value: '' }, 'All players'), ...rest.map(([v, n]) => el('option', { value: v }, n)));
  s.setAttribute('aria-label', 'Show the matches of');
  s.value = filterNow(d);
  s.onchange = () => { setPlayer(s.value); $('panels').scrollTop = 0; };
  return s;
}

let tabs = [], openKey = null;                                        // (the tab the viewer opened stays open when the page is drawn again)
function openTab(key, focusIt, top = true) {
  openKey = key;
  for (const t of tabs) {
    const on = t.key === key;
    t.btn.setAttribute('aria-selected', String(on)); t.btn.tabIndex = on ? 0 : -1; t.panel.hidden = !on;
    if (on && focusIt) t.btn.focus();
  }
  if ($('tfilter')) $('tfilter').hidden = key !== 'series';
  if (top) $('panels').scrollTop = 0;
}
function drawTabs(d) {
  const box = $('panels'), again = tabs.length > 0, was = { top: box.scrollTop, left: box.scrollLeft, tab: document.activeElement && document.activeElement.id,          // (drawn again: the place, the open rounds and the focus stay)
    open: [...box.querySelectorAll('details[open]')].map((x) => x.dataset.fold) };
  if (shownTour && shownTour.tournament.id !== d.tournament.id) onlyPlayer = null;
  shownTour = d;
  const stage = stagePanels(d);
  tabs = [...stage, { key: 'entrants', name: 'Players', kids: () => entrantsPanel(d) }, { key: 'rules', name: 'Rules', kids: () => rulesPanel(d) }];
  for (const t of tabs) {
    t.btn = el('button', { type: 'button', role: 'tab', id: 'tab-' + t.key }, t.name);
    t.btn.setAttribute('aria-controls', 'panel-' + t.key);
    t.btn.onclick = () => openTab(t.key);
    t.btn.onkeydown = (e) => {
      const i = tabs.indexOf(t), to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
      if (to !== undefined) { e.preventDefault(); openTab(tabs[(to + tabs.length) % tabs.length].key, true); }
    };
    t.panel = el('div', { role: 'tabpanel', id: 'panel-' + t.key, className: 'tpanel p-' + t.key }, ...t.kids());
    t.panel.setAttribute('aria-labelledby', t.btn.id);
  }
  const note = el('button', { type: 'button', id: 'focusnote', className: 'tfocusnote', hidden: true });          // (whose matches stand out; a click ends it)
  note.onclick = () => { focus = null; setPlayer(null); applyFocus(); };
  $('tabs').replaceChildren(...tabs.map((t) => t.btn), note, playerFilter(d));
  $('panels').replaceChildren(...tabs.map((t) => t.panel));
  // first: the bracket once it is drawn, else the table once it is, else the first tab
  const stays = tabs.some((t) => t.key === openKey);
  openTab(stays ? openKey : (stage.find((t) => t.drawn) || tabs[0]).key, false, !stays);
  if (!again || !stays) return;
  for (const x of box.querySelectorAll('details')) x.open = was.open.includes(x.dataset.fold);
  box.scrollTop = was.top; box.scrollLeft = was.left;
  if (was.tab && was.tab.startsWith('tab-') && $(was.tab)) $(was.tab).focus({ preventScroll: true });
}

function setBack(href, label) { $('back').href = href; $('back').setAttribute('aria-label', label); }
function setNotice(...kids) { $('notice').replaceChildren(...kids.filter(Boolean)); $('notice').hidden = !kids.length; }
function drawTournament(d) {
  const t = d.tournament;
  document.title = `${t.name} - Park Nova`;
  const circ = t.circuit && t.circuit.name;
  if (circ) setBack(circuitUrl(circ, t.circuit.year), `Back to ${circ}`); else setBack('/tournament', 'Back to all tournaments');
  $('title').textContent = t.name;
  if (t.archived) setNotice('Played on Board Game Arena. The results come from the organizers’ sheet', t.archived.source ? el('span', {}, ' (', el('a', { href: t.archived.source, target: '_blank', rel: 'noopener' }, 'open it'), ')') : null, '. Every game links to its BGA table and its replay here.');
  else if ((t.settings || {}).venue === 'bga') setNotice('The games are played on Board Game Arena: play each game there, then report its table on the match page.');
  else setNotice();
  $('statusbox').hidden = !!t.archived;                                 // (an archived tournament was played on BGA: there is nothing to sign up for)
  $('box').classList.toggle('archived', !!t.archived);
  centerPanel(d);
  drawTabs(d);
  applyFocus();
  $('box').hidden = false;
}

// ---- the list ------------------------------------------------------------------------------------------------------------------------------------------
const linkTo = (t) => '/tournament?id=' + encodeURIComponent(t.id);
function card(t) {
  const r = t.registration;
  return el('a', { className: 'tcard', href: linkTo(t) }, el('span', { className: 'tcardhead' }, el('h3', {}, t.name), badge(badgeOf(r))), el('span', { className: 'tfmt' }, formatLine(t.stages || [])), gameFacts(t),
    el('span', { className: 'tfill' }, placesBar(r), el('span', { className: 'tfillrow' }, el('span', {}, r.state === 'none' ? '' : placesText(r)), el('span', {}, signupText(r)))));
}
const row = (t, right) => el('a', { className: 'trow', href: linkTo(t) }, el('b', {}, t.name), right ? el('em', {}, right) : null, el('small', {}, [formatLine(t.stages || []), playersText(t.registration)].join(', ')));
const panel = (name, pic, cls, count, ...kids) => el('section', { className: 'pn ' + cls }, el('div', { className: 'ph' }, icon(ICON[pic]), el('h2', {}, name), count ? el('span', { className: 'count' }, String(count)) : null), el('div', { className: 'pb' }, ...kids));
const none = (text) => el('p', { className: 'tnone' }, text);
function drawList(all, circuits) {
  const box = $('listbox');
  const list = all.filter((t) => !t.archived);
  const key = (t) => (t.phase === 'cancelled' ? 'finished' : t.registration.state === 'open' || t.registration.check_in_state === 'open' ? 'open' : t.phase || 'upcoming');
  const of = (k) => list.filter((t) => key(t) === k);
  const open = of('open'), soon = of('upcoming'), on = of('underway'), over = of('finished');
  const playing = (t) => { const y = t.registration.you; return y && ACTIVE.includes(y.status) ? 'You play' : ''; };
  const left = el('div', { className: 'tcolumn' }, panel('Sign-up open', 'cup', 'topen', open.length, open.length ? el('div', { className: 'tcards' }, ...open.map(card)) : none(all.length ? 'No sign-up is open right now.' : 'No tournaments yet.')),
    soon.length ? panel('Coming up', 'soon', '', soon.length, el('div', { className: 'tcards' }, ...soon.map(card))) : null);
  const right = el('div', { className: 'tcolumn' }, panel('Underway', 'play', 'blue tshort', on.length, ...(on.length ? on.map((t) => row(t, playing(t))) : [none('No tournament is being played.')])),
    panel('Finished', 'flag', 'plum tshort', over.length, ...(over.length ? over.map((t) => row(t, t.phase === 'cancelled' ? 'Cancelled' : '')) : [none('None yet.')])));
  const secs = circuitSections(circuits);                                // (Emu Cup, Ostrich Owlympics, Snark Nova: js/circuits.js, from the same answer)
  box.replaceChildren(el('div', { className: 'tlist' }, left, right), ...(secs.length ? [el('div', { className: 'tcircuits' }, ...secs)] : []));
  box.hidden = false;
}

let shown = '', archived = false;                                    // (what a tournament's page shows: the same answer again changes nothing on it)
let loadedAs;                                                        // (the account the page was drawn for: undefined = not drawn yet)
const accountKey = () => (window.arkAccount ? window.arkAccount.id || window.arkAccount.username : null);
async function load() {
  loadedAs = accountKey();
  try {
    if (!id && circuitName) {
      setBack('/tournament', 'Back to all tournaments');
      await drawCircuitPage(circuitName, circuitYear, { title: $('title'), box: $('listbox'), say });
      return;
    }
    if (!id) {
      const d = await call('GET', '');                                   // (one request: the cards and the circuits; a player's matches are in the Tournament Center of the tournament, not here: owner 2026-12-25)
      drawList(d.tournaments, d.circuits);
      return;
    }
    const d = await call('GET', '/' + encodeURIComponent(id)), text = JSON.stringify(d) + loadedAs;
    archived = !!d.tournament.archived;
    const as = (new URLSearchParams(location.search).get('as') || '').toLowerCase(), e = as && me() && (me().roles || []).includes('admin') ? d.entrants.find((x) => x.username.toLowerCase() === as) : null;
    asPlayer = e ? { id: e.account_a, username: e.username } : null;
    if (text !== shown) { shown = text; drawTournament(d); }
  } catch (e) { say(e.status === 404 ? 'No such tournament (or tournaments are not available here).' : e.message); }
}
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
// The page follows the tournament by itself: the hub says when something in it changed (`tournament:TR3`, one message per change; js/push.js), and it asks now and then (a sign-up opens
// by the clock; every 30 s without a push socket). Not while the tab is in the background (it asks when it is looked at again), not for an archived one.
if (!circuitName) {
  const REST = 30000, SAFETY = 300000;
  let last = Date.now(), soon = 0;
  const refresh = () => { if (loadedAs === undefined || archived || document.hidden) return; last = Date.now(); load(); };
  if (id) {
    onPush('tournament:' + id, () => { clearTimeout(soon); soon = setTimeout(refresh, 300 + Math.random() * 1500); });          // (not every viewer in the same moment)
    setInterval(() => { if (Date.now() - last >= (pushReady() ? SAFETY : REST)) refresh(); }, 5000);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden && Date.now() - last > 10000) refresh(); });
}
// The first draw waits for account.js to say who is logged in (its first `account-changed`, or 1.5 s when the accounts are off), so the page is drawn once, not
// once as a visitor and again as the player (every request twice, and two late Circuits parts); afterwards only a real log in / log out draws it again.
document.addEventListener('account-changed', () => { if (accountKey() !== loadedAs) load(); });
if (window.arkAccount !== undefined) load();
else setTimeout(() => { if (loadedAs === undefined) load(); }, 1500);
