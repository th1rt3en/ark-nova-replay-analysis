// [module] The admin's step-by-step tournament wizard (docs/tournament_revamp_plan.md, the setup flow): start (groups, league, knockout or a saved template) -> stages -> formats -> maps ->
// settings and policies -> sign-up -> review and create. One object `W` holds the whole definition; every step edits it in place (fields the forms do not show, e.g. a
// template's per-role map procedures, are kept as they are). "Next" asks the server to check what is filled in so far (POST /api/tournaments/preview with the stages,
// the players and, once reached, the settings and the sign-up); an error stops there and is shown above the buttons. The last step creates it all at once
// (POST /api/tournaments/build: checked again by the server, so a mistake creates nothing). Everything is drawn as text (never innerHTML).
// Styles: css/admin.css (.wz...).
import { fromLocalInput, toLocalInput } from '/js/localtime.js';
import { SHOW_BDW } from '/js/mapopts.js';
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter((k) => k !== null && k !== undefined && k !== false)); return n; };
async function api(method, path, body) {
  const res = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}

const STEPS = [
  ['Start', 'Name the tournament and choose what it starts with. You can add and change stages in the next step.'],
  ['Stages', 'The stages in the order they are played. A playoff, a determination or a tiebreak takes its players from a stage before it.'],
  ['Formats', 'How long each series is. A head start (the better place starts 1-0) is only for a Grand Final or a determination match.'],
  ['Maps', 'Choose the map pool and the selection procedure for each stage.'],
  ['Rules', 'The defaults of every game. Every tournament game is rated; a stage or a series can still get settings of its own later.'],
  ['Sign-up', 'Let the players sign up on the tournament page, or add the entrants yourself.'],
  ['Review', 'What the tournament makes for the players you expect (an example when you do not know yet). Nothing is created until you press Create.'],
];
const TYPES = { round_robin: ['Round robin', 'groups, everyone meets everyone'], league: ['League', 'each player meets N others'], single_elim: ['Single elimination', 'a knockout bracket'],
  double_elim: ['Double elimination', 'upper and lower brackets'], playoff: ['Playoff', 'the top N of a stage'], determination: ['Determination', 'places of a stage play off'],
  tiebreak: ['Tiebreak', 'only when a tie needs it'] };
const FROM_TYPES = ['playoff', 'determination', 'tiebreak'];
const TABLE_TYPES = ['round_robin', 'league'];
const FORMATS = ['Bo1', 'Bo2', 'Bo3', 'Bo5', 'Bo7'];
const PROCS = { '': 'Each game draws its maps', fixed: 'A fixed map', random_mirror: 'Random, the same map for both', random_each: 'Random, a map for each', sydney: 'Sydney: bans, then blind picks',
  darwin: 'Darwin: one offers two, the other takes one', free_pick: 'Each player picks', admin: 'Set by an admin' };
const WHITE = { random: 'By chance', a: 'Player A', b: 'Player B', balanced: 'Balanced', higher_seed: 'Higher seed', lower_seed: 'Lower seed' };
const TIEBREAKERS = { series_wins: 'Series won', game_diff: 'Game record', game_wins: 'Games won', h2h: 'Head-to-head', sb_series: 'Sonneborn-Berger', sb_game: 'S-B per game',
  buchholz: 'Buchholz', tiebreak_match: 'Tiebreak match', coin: 'Coin flip' };
const MODES = { 'random-mirrored': 'Same random map', original: 'A map for each', 'free-select': 'Players pick', ark960: 'Ark960' };
const CLOCKS = { normal: 'Normal', slow: 'Slow', fast: 'Fast', none: 'Untimed' };

// what a new tournament starts with: one stage of the kind (more are added in the next step)
const STARTS = { groups: { type: 'round_robin', name: 'Groups', config: { groups: 2, formats: { default: 'Bo3' } } }, league: { type: 'league', name: 'League', config: { opponents: 4, formats: { default: 'Bo3' } } },
  knockout: { type: 'single_elim', name: 'Knockout', config: { formats: { default: 'Bo3' } } } };
let W = null, step = 0, reached = 0, templates = [], msg = { text: '', ok: false };

// (players: how many are expected, empty = not known yet, the sign-up decides; example: the number the checks and the review use then)
function fresh() { return { name: '', players: 8, example: 8, settings: {}, stages: [structuredClone(STARTS.knockout)], registration: null, _start: 'knockout', _template: '' }; }
const say = (text, ok) => { msg = { text: text || '', ok: !!ok }; const n = $('wzmsg'); if (n) { n.textContent = msg.text; n.className = 'wzmsg' + (msg.ok ? ' ok' : ''); n.hidden = !msg.text; } };
const cfgOf = (st) => (st.config = st.config || {});
const stageName = (st, i) => st.name || (TYPES[st.type] || [st.type])[0] || `Stage ${i + 1}`;
function fmtOf(st, role = 'default') { const c = cfgOf(st); return (c.formats && c.formats[role]) || (role === 'default' ? c.format : null) || null; }
function setFmt(st, role, v) {
  const c = cfgOf(st);
  if (c.format !== undefined) { c.formats = { ...(c.formats || {}), default: c.formats?.default ?? c.format }; delete c.format; }
  c.formats = { ...(c.formats || {}) };
  if (v === null || v === '') delete c.formats[role]; else c.formats[role] = v;
}
const gamesOf = (f) => (f && typeof f === 'object' ? f.games : Number((/^bo(\d+)$/i.exec(f || '') || [])[1]) || null);

// A new order of the stages (moved, or one taken out): a stage names an earlier one by its place in the list, so every such place is written anew. A stage whose source is gone:
// `from` is empty until the admin chooses another one, `sources` loses that part (none left: the stage starts from all the entrants).
function reorder(next) {
  const old = W.stages, lost = [];
  const at = (i) => next.indexOf(old[i]);
  for (const st of next) {
    const c = cfgOf(st);
    if (typeof c.from === 'number') { const k = at(c.from); if (k < 0) delete c.from; else c.from = k; }
    if (c.sources) {
      const kept = c.sources.map((x) => ({ ...x, stage: at(Number(x.stage)) })).filter((x) => x.stage >= 0);
      if (kept.length < c.sources.length) lost.push(st);
      if (kept.length) c.sources = kept; else delete c.sources;
    }
  }
  W.stages = next;
  draw();
  say(lost.map((st) => `${stageName(st, next.indexOf(st))} took players from the stage you removed. It takes them from ${cfgOf(st).sources ? 'the other stages' : 'all the entrants'} now.`).join(' '));
}
const swapped = (i, k) => { const l = [...W.stages]; [l[i], l[k]] = [l[k], l[i]]; return l; };

// ---- the pieces --------------------------------------------------------------------------------------------------------------------------
// a field: its label above the control, an optional hint under it
function field(label, control, hint, wide) {
  return el('label', { className: 'wzfield' + (wide ? ' wide' : '') }, el('span', { className: 'wzlabel' }, label), control, hint ? el('small', {}, hint) : null);
}
function text(get, set, props = {}) {
  const i = el('input', { type: 'text', value: get() ?? '', ...props });
  i.oninput = () => set(i.value.trim());
  return i;
}
function num(get, set, props = {}) {
  const i = el('input', { type: 'number', value: get() ?? '', ...props });
  i.oninput = () => set(i.value === '' ? undefined : Number(i.value));
  return i;
}
function pick(opts, get, set, onAfter) {
  const s = el('select', {}, ...Object.entries(opts).map(([v, t]) => el('option', { value: v }, Array.isArray(t) ? t[0] : t)));
  s.value = get() ?? Object.keys(opts)[0];
  s.onchange = () => { set(s.value); if (onAfter) onAfter(); };
  return s;
}
// a switch tile (the lobby form's): a title, a line under it, the switch on the right
function tile(title, sub, get, set, onAfter) {
  const i = el('input', { type: 'checkbox' });
  i.checked = !!get();
  i.onchange = () => { set(i.checked); if (onAfter) onAfter(); };
  return el('label', { className: 'wztile' }, el('span', {}, el('b', {}, title), sub ? el('small', {}, sub) : null), i);
}
// pill choices (one of them)
function pills(opts, get, set, onAfter, small) {
  const name = 'wz' + Math.random().toString(36).slice(2);
  return el('div', { className: 'wzpills' + (small ? ' small' : ''), role: 'radiogroup' }, ...Object.entries(opts).map(([v, t]) => {
    const i = el('input', { type: 'radio', name, value: v });
    i.checked = (get() ?? Object.keys(opts)[0]) === v;
    i.onchange = () => { if (i.checked) { set(v); if (onAfter) onAfter(); } };
    return el('label', {}, i, el('span', {}, ...(Array.isArray(t) ? [el('b', {}, t[0]), el('small', {}, t[1])] : [t])));
  }));
}
// a card per stage: its number, its name, buttons on the right, the body under it
function card(i, title, sub, body, actions) {
  return el('div', { className: 'wzcard' }, el('div', { className: 'wzcardhead' }, el('span', { className: 'wznum' }, String(i + 1)),
    el('span', { className: 'wzcardtitle' }, el('b', {}, title), sub ? el('small', {}, sub) : null), actions ? el('span', { className: 'wzcardacts' }, ...actions) : null), body);
}
const grid = (...kids) => el('div', { className: 'wzgrid' }, ...kids);
// a group of the step: a small label over its content (the groups are spaced by the step, css .wzstep gap)
const group = (label, ...kids) => el('div', { className: 'wzgroup' }, label ? el('div', { className: 'wzsub' }, label) : null, ...kids);
const line = (label, ctl, extra) => el('div', { className: 'wzfmtrow' }, el('span', { className: 'wzlabel' }, label), ctl, extra);
const smallBtn = (label, onclick, props = {}) => { const b = el('button', { type: 'button', className: 'wzsmall', ...props }, label); b.onclick = onclick; return b; };

// ---- the steps ---------------------------------------------------------------------------------------------------------------------------
function stepStart() {
  const opts = { groups: ['Groups', 'everyone meets everyone in their group'], league: ['League', 'one table, each player meets some of the others'], knockout: ['Knockout', 'lose a series and you are out'],
    template: ['Template', 'a tournament you saved'] };
  const start = pills(opts, () => W._start, (v) => {
    if (W._template) W.settings = {};                                                        // (the rules came with the template)
    W._start = v; W._template = '';
    if (STARTS[v]) W.stages = [structuredClone(STARTS[v])];
    say(''); draw();
  });
  return [grid(field('Tournament name', text(() => W.name, (v) => { W.name = v; }, { maxLength: 80, placeholder: 'Spring Cup 2027' }), null, true),
    field('Players expected', num(() => W.players, (v) => { W.players = v; }, { min: 2, max: 1024, placeholder: 'not known yet' }), 'optional: only for the checks and the review')),
  group('Start from', start, W._start === 'template' ? templatePicker() : null)];
}
// the saved templates: choose one (its stages and rules are filled in) or delete it
function templatePicker() {
  if (!templates.length) return el('p', { className: 'wznote' }, 'No templates yet. To save one, open a tournament and press Save as template in its Overview.');
  const list = pick(Object.fromEntries([['', 'Choose a template'], ...templates.map((t) => [t.key, `${t.name} (${t.stages.map((s) => s.name).join(' → ')})`])]), () => W._template || '', async (v) => {
    if (!v) { W._template = ''; draw(); return; }
    try {
      const t = await api('GET', '/tournaments/templates/' + encodeURIComponent(v));
      W.settings = t.settings || {}; W.stages = t.stages; W._template = v; delete W._house;
      draw(); say('Template loaded: change anything in the next steps.', true);
    } catch (e) { list.value = W._template || ''; say(e.message); }
  });
  const del = smallBtn('Delete this template', async () => {
    if (!del.dataset.sure) { del.dataset.sure = '1'; del.textContent = 'Press again to delete it'; return; }
    try {
      await api('POST', `/tournaments/templates/${encodeURIComponent(W._template)}/delete`, {});
      templates = templates.filter((t) => t.key !== W._template);
      W.settings = {}; W._template = '';
      draw(); say('The template was deleted.', true);
    } catch (e) { say(e.message); }
  }, { className: 'wzsmall danger' });
  return el('div', { className: 'wzgroup' }, field('Template', list), W._template ? el('div', { className: 'row' }, del) : null);
}

function stepStages() {
  const cards = W.stages.map((st, i) => {
    const c = cfgOf(st);
    const fields = [field('Name', text(() => st.name, (v) => { st.name = v; }, { maxLength: 60 })),
      field('Kind', pick(TYPES, () => st.type, (v) => { st.type = v; if (!FROM_TYPES.includes(v)) delete c.from; else if (typeof c.from !== 'number') c.from = Math.max(0, i - 1); }, draw))];
    if (FROM_TYPES.includes(st.type)) {
      const known = typeof c.from === 'number' && c.from < i, before = W.stages.slice(0, i).map((s, k) => [k + ' ', `${k + 1}. ${stageName(s, k)}`]);          // (keys with a space: a plain number would jump in front of the empty choice)
      fields.push(i ? field('Players from', pick(Object.fromEntries([...(known ? [] : [['', 'Choose a stage']]), ...before]), () => (known ? c.from + ' ' : ''), (v) => { if (v) c.from = Number(v); else delete c.from; }, draw))
        : el('div', { className: 'wzwarn' }, 'This kind takes its players from a stage before it: move it down or add a stage first.'));
    }
    if (st.type === 'league') fields.push(field('Opponents each', num(() => c.opponents, (v) => { c.opponents = v; }, { min: 1, max: 30, placeholder: '4' })));
    if (st.type === 'round_robin') fields.push(field('Groups', num(() => c.groups, (v) => { c.groups = v; }, { min: 1, max: 64, placeholder: '1' })));
    if (st.type === 'playoff') fields.push(field('Top', num(() => c.top, (v) => { c.top = v; }, { min: 2, max: 64, placeholder: '4' }), 'of every table'));
    if (st.type === 'determination') fields.push(field('Places', text(() => (c.ranks || []).join(' '), (v) => { c.ranks = v.split(/[\s,]+/).filter(Boolean).map(Number); }, { placeholder: '2 3' }), 'which places play off'));
    const toggles = [];
    if (st.type === 'round_robin') toggles.push(tile('Everyone twice', 'two legs', () => c.legs === 2, (v) => { if (v) c.legs = 2; else delete c.legs; }));
    if (st.type === 'single_elim') toggles.push(tile('Match for third place', 'the two semifinal losers', () => c.third_place, (v) => { c.third_place = v; }, draw));
    if (c.sources) toggles.push(el('div', { className: 'wznote' }, `Takes players from ${c.sources.map((x) => 'stage ' + (Number(x.stage) + 1)).join(' and ')}, as the template says.`));
    const acts = [smallBtn('↑', () => reorder(swapped(i, i - 1)), { disabled: !i, title: 'Move up', ariaLabel: 'Move up' }),
      smallBtn('↓', () => reorder(swapped(i, i + 1)), { disabled: i === W.stages.length - 1, title: 'Move down', ariaLabel: 'Move down' }),
      smallBtn('Remove', () => reorder(W.stages.filter((x) => x !== st)), { disabled: W.stages.length < 2, className: 'wzsmall danger' })];
    return card(i, stageName(st, i), (TYPES[st.type] || [])[1], el('div', { className: 'wzcardbody' }, grid(...fields), toggles.length ? el('div', { className: 'wztiles' }, ...toggles) : null), acts);
  });
  const add = el('button', { type: 'button', className: 'wzadd' }, '+ Add a stage');
  add.onclick = () => { W.stages.push({ type: 'playoff', name: 'Playoff', config: { from: W.stages.length - 1, top: 4, formats: { default: 'Bo3' } } }); draw(); };
  return [...cards, add];
}

function fmtPills(st, role) {
  const cur = fmtOf(st, role), games = gamesOf(cur), hs = cur && typeof cur === 'object' && cur.head_start;
  const opts = role === 'default' ? Object.fromEntries(FORMATS.map((f) => [f, f])) : { '': 'Same', ...Object.fromEntries(FORMATS.map((f) => [f, f])) };
  return pills(opts, () => (games ? 'Bo' + games : role === 'default' ? 'Bo1' : ''), (v) => { setFmt(st, role, !v ? null : hs ? { games: Number(v.slice(2)), head_start: hs } : v); }, draw, true);
}
function headStart(st, role) {
  const cur = fmtOf(st, role), games = gamesOf(cur), hs = cur && typeof cur === 'object' && cur.head_start;
  if (!games) return null;
  return tile('1-0 head start', st.type === 'double_elim' ? 'for the upper bracket winner' : 'for the better place', () => !!hs, (v) => { setFmt(st, role, v ? { games, head_start: { slot: 'a', wins: 1 } } : 'Bo' + games); }, draw);
}
function tiebreakChips(c) {
  const chosen = () => c.standings.tiebreakers || [];
  return el('div', { className: 'wzchips' }, ...Object.entries(TIEBREAKERS).map(([k, t]) => {
    const at = chosen().indexOf(k);
    const b = el('button', { type: 'button', className: 'wzchip' + (at >= 0 ? ' on' : ''), title: at >= 0 ? 'Click to take it out' : 'Click to add it at the end' }, el('span', { className: 'wzchipn' }, at >= 0 ? String(at + 1) : ''), t);
    b.setAttribute('aria-pressed', String(at >= 0));
    b.onclick = () => { const l = chosen(); c.standings.tiebreakers = at >= 0 ? l.filter((x) => x !== k) : [...l, k]; draw(); };
    return b;
  }));
}
function stepFormats() {
  return W.stages.map((st, i) => {
    const c = cfgOf(st), rows = [], row = line;
    rows.push(row(st.type === 'tiebreak' ? 'Tiebreak match' : st.type === 'double_elim' ? 'Every series' : 'Series', fmtPills(st, 'default'), st.type === 'determination' ? headStart(st, 'default') : null));
    if (st.type === 'double_elim') rows.push(row('Upper bracket', fmtPills(st, 'upper')), row('Lower bracket', fmtPills(st, 'lower')), row('Grand Final', fmtPills(st, 'grand_final'), headStart(st, 'grand_final')));
    if (['single_elim', 'playoff'].includes(st.type)) rows.push(row('Final', fmtPills(st, 'final')));
    if (c.third_place) rows.push(row('Third place', fmtPills(st, 'third_place')));
    if (TABLE_TYPES.includes(st.type)) {
      c.standings = c.standings || { points: 'auto' };
      rows.push(row('Points', pills({ auto: 'By the format', series: 'Per series won', games: 'Per game won' }, () => c.standings.points, (v) => { c.standings.points = v; }, null, true)),
        row('Ties decided by', tiebreakChips(c)));
    }
    return card(i, stageName(st, i), (TYPES[st.type] || [])[1], el('div', { className: 'wzcardbody' }, ...rows));
  });
}

function mapOptions(s) {
  const mo = () => (s.map_options = s.map_options || {});
  return [field('Maps of a game', pick(MODES, () => s.game_mode || 'random-mirrored', (v) => { if (v === 'random-mirrored') delete s.game_mode; else s.game_mode = v; })),
    group('Map pool',
      el('div', { className: 'wztiles' }, tile('Map Pack 1', 'maps 9 and 10', () => (s.map_options || {}).pack1, (v) => { mo().pack1 = v; }),
        tile('Map Pack 2', 'maps 11-14 and T1', () => (s.map_options || {}).pack2, (v) => { mo().pack2 = v; }),
        SHOW_BDW ? tile('Board Design Workshop', 'BDW1-BDW4', () => (s.map_options || {}).bdw, (v) => { mo().bdw = v; }) : null),
      line('Alternative maps', pills({ '': 'Not used', include: 'Added', replace: 'Instead of 1-8' }, () => (s.map_options || {}).alt || '', (v) => { if (v) mo().alt = v; else delete mo().alt; }, null, true))),
  ];
}

function stepMaps() {
  return mapOptions(W.settings).concat(W.stages.map((st, i) => {
    const c = cfgOf(st), m = c.maps;
    if (m && typeof m === 'object' && !m.type) return card(i, stageName(st, i), null, el('div', { className: 'wznote' }, `One procedure per part (${Object.keys(m).join(', ')}), as the template says.`));
    const p = m || {};
    const set = (k, v) => { c.maps = { ...(c.maps || {}), [k]: v }; if (v === undefined || v === '' || v === null) delete c.maps[k]; };
    const fields = [field('Maps', pick(PROCS, () => p.type || '', (v) => { if (v) c.maps = { ...(c.maps || {}), type: v }; else delete c.maps; }, draw), null, true)];
    const parts = [grid(...fields)];
    if (p.type) {
      const more = [];
      if (p.type === 'fixed') more.push(field('Map', text(() => p.map, (v) => set('map', v), { placeholder: '4a' })));
      if (!['fixed', 'admin'].includes(p.type)) more.push(field('Maps left out', text(() => (p.exclude || []).join(' '), (v) => set('exclude', v ? v.split(/[\s,]+/).filter(Boolean) : undefined), { placeholder: '9 10' })));
      if (['sydney', 'darwin'].includes(p.type)) more.push(field('Random bans', num(() => p.random_bans, (v) => set('random_bans', v), { min: 0, max: 20, placeholder: '0' })),
        field('Bans per player', num(() => p.player_bans, (v) => set('player_bans', v), { min: 0, max: 10, placeholder: '0' })),
        field('Ban order', text(() => p.ban_order, (v) => set('ban_order', v || undefined), { placeholder: '1-2-1' })),
        field('Bans first', pick({ white: 'White', black: 'Black' }, () => p.first_banner || 'white', (v) => set('first_banner', v))));
      if (more.length) parts.push(grid(...more));
    }
    return card(i, stageName(st, i), (TYPES[st.type] || [])[0], el('div', { className: 'wzcardbody' }, ...parts));
  }));
}

function stepRules() {
  const parts = gameOptions(W, draw);
  W.stages.forEach((st, i) => {
    const p = cfgOf(st).maps;
    if (!p?.type) return;
    const set = (key, value) => { p[key] = value; };
      parts.push(line(stageName(st, i) + ' · White', pills(WHITE, () => p.white || 'random', (v) => set('white', v), draw, true)));
      if (p.white === 'balanced' && !TABLE_TYPES.includes(st.type)) parts.push(el('div', { className: 'wzwarn' }, 'Balanced only means something in a league or a round robin: here it is player A.'));
  });
  return parts;
}

function gameOptions(state, refresh) {
  const s = state.settings, pol = () => (s.policies = s.policies || {}), rules = () => (s.rules = s.rules || {});
  const cards = (v) => v.split(/[\s,]+/).map((x) => x.trim().toLowerCase()).filter(Boolean);
  const tcNow = s.time_control === 'none' ? 'none' : (s.time_control && s.time_control.speed) || 'normal';
  if (state._house === undefined) state._house = !!(s.rules && (s.rules.upgrade_order || s.rules.no_upgrade));      // (open when the template has some)
  const house = [el('div', { className: 'wztiles' }, tile('House rules', 'optional: limits on upgrading the action cards', () => state._house, (v) => { state._house = v; if (!v) delete s.rules; }, refresh))];
  if (state._house) house.push(grid(field('Upgrade first', text(() => ((s.rules || {}).upgrade_order || []).join(' '), (v) => { if (cards(v).length) rules().upgrade_order = cards(v); else delete rules().upgrade_order; }, { placeholder: 'build' }), 'action cards, in order'),
    field('Never upgraded', text(() => ((s.rules || {}).no_upgrade || []).join(' '), (v) => { if (cards(v).length) rules().no_upgrade = cards(v); else delete rules().no_upgrade; }, { placeholder: 'sponsors' }), 'animals, build, cards, sponsors, association')));
  return [
    group('Games',
      grid(field('First player of game 1', pick({ random: 'By chance', player_a: 'The player listed first', white: 'White' }, () => s.first_player || 'random', (v) => { s.first_player = v; }))),
      line('Clock', pills(CLOCKS, () => tcNow, (v) => { if (v === 'normal') delete s.time_control; else s.time_control = v === 'none' ? 'none' : { speed: v }; }, null, true)),
      el('div', { className: 'wztiles' }, tile('Marine Worlds', 'the expansion\'s cards, maps and projects', () => s.marine_worlds, (v) => { s.marine_worlds = v; }),
        tile('Peaceful mode', 'hostile animals use their peaceful effects', () => s.peaceful, (v) => { if (v) s.peaceful = true; else delete s.peaceful; }),
        tile('Promo cards', 'Capybara and Promotion Team are in the deck', () => s.promo_cards, (v) => { if (v) s.promo_cards = true; else delete s.promo_cards; }))),
    group('Policies',
      line('A true tie', pills({ second: ['Second player wins', 'the player who went second'], draw: ['A draw', 'half a point each'] },
        () => (s.policies || {}).true_tie || 'second', (v) => { if (v === 'second') delete pol().true_tie; else pol().true_tie = v; })),
      line('A clock runs out', pills({ claim: ['Claim the win', 'the other player ends the game'], claim_or_replay: ['Claim or replay', 'or the game is played again'] },
        () => (s.policies || {}).time_out || 'claim', (v) => { if (v === 'claim') delete pol().time_out; else pol().time_out = v; }))),
    group(null, ...house),
  ];
}

function stepSignup() {
  const r = W.registration;
  const on = el('div', { className: 'wztiles' }, tile('Players sign up themselves', 'on the tournament page; without it you add the entrants', () => !!r,
    (v) => { W.registration = v ? { opens_at: null, closes_at: null, cap: null, check_in: null } : null; }, draw));
  if (!r) return [on];
  r._ci = r._ci || { opens_at: null, closes_at: null };
  const when = (obj, k) => { const i = el('input', { type: 'datetime-local', value: obj[k] ? toLocalInput(obj[k]) : '' }); i.onchange = () => { obj[k] = i.value ? fromLocalInput(i.value) : null; }; return i; };
  return [on, group('Sign-up', grid(field('Opens', when(r, 'opens_at'), 'empty: now'), field('Closes', when(r, 'closes_at'), 'empty: when an admin closes it'),
    field('Most players', num(() => r.cap, (v) => { r.cap = v ?? null; }, { min: 2, max: 1024, placeholder: 'no limit' }), 'then a waiting list'))),
  group('Check-in (optional)', grid(field('From', when(r._ci, 'opens_at')), field('Until', when(r._ci, 'closes_at'), 'only checked-in players play'))),
  el('p', { className: 'wznote' }, 'Times are your local time.')];
}

function payload() {
  const reg = W.registration ? { opens_at: W.registration.opens_at, closes_at: W.registration.closes_at, cap: W.registration.cap,
    check_in: W.registration._ci && (W.registration._ci.opens_at || W.registration._ci.closes_at) ? { ...W.registration._ci } : null } : null;
  return { name: W.name, players: W.players ?? W.example, settings: W.settings, stages: W.stages, registration: reg };
}

function rulesSummary() {
  const s = W.settings, mo = s.map_options || {}, pol = s.policies || {}, ru = s.rules || {};
  const packs = ['base maps', mo.pack1 && 'Map Pack 1', mo.pack2 && 'Map Pack 2', mo.bdw && 'BDW', mo.alt === 'include' && 'alternative maps', mo.alt === 'replace' && 'alternative maps instead of 1-8'].filter(Boolean);
  return [
    ['Games', [{ 'random-mirrored': 'the same random map for both', original: 'a random map for each player', 'free-select': 'the players pick their maps', ark960: 'Ark960' }[s.game_mode || 'random-mirrored'], s.marine_worlds ? 'Marine Worlds' : 'no Marine Worlds', s.peaceful && 'peaceful', s.promo_cards && 'promo cards', `${CLOCKS[s.time_control === 'none' ? 'none' : (s.time_control && s.time_control.speed) || 'normal']} clock`, 'every game rated'].filter(Boolean).join(' · ')],
    ['Map pool', packs.join(', ')],
    ['House rules', [ru.upgrade_order && `upgrade ${ru.upgrade_order.join(', then ')} first`, ru.no_upgrade && `never upgrade ${ru.no_upgrade.join(', ')}`].filter(Boolean).join(' · ') || 'none'],
    ['True tie', pol.true_tie === 'draw' ? 'a draw' : 'the second player wins'],
    ['Clock runs out', pol.time_out === 'claim_or_replay' ? 'claim the win or replay the game' : 'claim the win'],
    ['Sign-up', W.registration ? `players sign up${W.registration.cap ? `, at most ${W.registration.cap}` : ''}` : 'the admins add the entrants'],
  ];
}

function stepReview() {
  const box = el('div', {}, el('p', { className: 'wznote' }, 'Checking...'));
  const p = payload();
  api('POST', '/tournaments/preview', { stages: p.stages, players: p.players, settings: p.settings, registration: p.registration })
    .then((d) => {
      const total = d.stages.reduce((a, s) => a + s.series, 0);
      const facts = el('div', { className: 'wzfacts' }, ...[[String(d.players), W.players === undefined ? 'players, as an example' : 'players'], [String(d.stages.length), d.stages.length === 1 ? 'stage' : 'stages'], [String(total), 'series at most'],
        [String(d.stages.reduce((a, s) => a + s.per_player_games, 0)), 'most games for one player']].map(([n, t]) => el('div', {}, el('b', {}, n), el('span', {}, t))));
      const t = el('table', { className: 'wztable' });
      t.append(el('tr', {}, ...['Stage', 'Players', 'Rounds', 'Series', 'Byes', 'Games at most'].map((h) => el('th', {}, h))));
      for (const s of d.stages) t.append(el('tr', {}, el('td', {}, s.name), el('td', {}, String(s.players)), el('td', {}, s.note || (s.rounds || []).map((r) => `${r.name} (${r.series})`).join(', ')),
        el('td', {}, String(s.series)), el('td', {}, String(s.byes)), el('td', {}, String(s.games_most))));
      const dl = el('dl', { className: 'wzsummary' }, ...rulesSummary().flatMap(([k, v]) => [el('dt', {}, k), el('dd', {}, v)]));
      box.replaceChildren(el('div', { className: 'wzbig' }, W.name || '(no name)'), facts,
        W.players === undefined ? el('p', { className: 'wznote' }, `The number of players is not known yet: the numbers here are an example with ${d.players}. The stages are drawn from the players who are in when you draw them.`) : '',
        group('Stages', t), group('Rules', dl));
      box.className = 'wzreview';
    })
    .catch((e) => box.replaceChildren(el('div', { className: 'wzmsg' }, e.message)));
  return [box];
}

const DRAW = [stepStart, stepStages, stepFormats, stepMaps, stepRules, stepSignup, stepReview];

// the check before moving on: what is filled in so far, by the server
async function check(from) {
  if (from === 0) { if (!W.name) throw new Error('Give the tournament a name.'); if (W._start === 'template' && !W._template) throw new Error('Choose a template, or start from groups, a league or a knockout.'); if (W.players !== undefined && !(W.players >= 2)) throw new Error('Give 2 or more expected players, or leave it empty.'); return; }
  const p = payload();
  await api('POST', '/tournaments/preview', { stages: p.stages, players: p.players, ...(from >= 4 ? { settings: p.settings } : {}), ...(from >= 5 ? { registration: p.registration } : {}) });
}

function tracker() {
  return el('ol', { className: 'wzsteps' }, ...STEPS.map(([name], i) => {
    const li = el('li', { className: i === step ? 'on' : i < step ? 'done' : i <= reached ? 'seen' : '' }, el('span', { className: 'wzdot' }, i < step ? '✓' : String(i + 1)), el('span', { className: 'wzstepname' }, name));
    if (i !== step && i <= reached) { li.tabIndex = 0; li.title = 'Go to ' + name; li.onclick = () => go(i); li.onkeydown = (e) => { if (e.key === 'Enter') go(i); }; }
    return li;
  }));
}
async function go(i) {
  if (i < step) { step = i; say(''); draw(); return; }
  for (let k = step; k < i; k++) { try { await check(k); } catch (e) { step = k; draw(); say(e.message); return; } }
  step = i; say(''); draw();
}

// Every choice draws the window anew: the scroll position and the focus stay, only another step starts at the top.
let drawnStep = -1;
const controls = (box) => [...box.querySelectorAll('button, input, select')];
function draw() {
  const box = $('wizard'), same = drawnStep === step, top = same ? box.scrollTop : 0;
  const at = same ? controls(box).indexOf(document.activeElement) : -1, had = at >= 0 ? document.activeElement.tagName : '';
  drawnStep = step;
  const [title, hint] = STEPS[step];
  const last = step === STEPS.length - 1;
  const back = el('button', { type: 'button', disabled: !step }, '← Back');
  back.onclick = () => go(step - 1);
  const next = el('button', { type: 'button', className: 'go' }, last ? 'Create the tournament' : 'Next →');
  next.onclick = async () => {
    say('');
    next.disabled = true;
    if (last) {
      try {
        const t = await api('POST', '/tournaments/build', payload());
        document.dispatchEvent(new CustomEvent('tournament-created', { detail: t.id }));
        W = fresh(); step = 0; reached = 0; say(''); box.close();
      } catch (e) { next.disabled = false; say(e.message); }
      return;
    }
    try { await check(step); step += 1; reached = Math.max(reached, step); say(''); draw(); } catch (e) { next.disabled = false; say(e.message); }
  };
  const close = el('button', { type: 'button', className: 'wzclose', title: 'Close (what you filled in is kept)', ariaLabel: 'Close' });
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');               // (a drawn cross: the × glyph sits off centre in the Park fonts)
  svg.setAttribute('viewBox', '0 0 16 16'); svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', 'M3.5 3.5l9 9M12.5 3.5l-9 9');
  svg.append(path); close.append(svg);
  close.onclick = () => { box.close(); };
  const m = el('div', { id: 'wzmsg', className: 'wzmsg' + (msg.ok ? ' ok' : ''), role: 'status' }, msg.text);
  m.hidden = !msg.text;
  box.replaceChildren(el('div', { className: 'wzhead' }, el('h3', {}, 'New tournament'), close), tracker(),
    el('div', { className: 'wzstep' }, el('h4', {}, title), el('p', { className: 'wzhint' }, hint), ...DRAW[step]()),
    m, el('div', { className: 'wzfoot' }, back, el('span', { className: 'wzcount' }, `Step ${step + 1} of ${STEPS.length}`), next));
  const now = at >= 0 ? controls(box)[at] : null;
  if (now && now.tagName === had && !now.classList.contains('danger')) now.focus({ preventScroll: true });
  box.scrollTop = top;
}

export function mountWizard() {
  const open = $('wzopen');
  if (!open) return;
  open.onclick = async () => {
    if (!W) W = fresh();
    templates = (await api('GET', '/tournaments/templates').catch(() => ({ templates: [] }))).templates || [];
    if ($('adminui').hidden || $('wizard').open) return;
    draw(); $('wizard').showModal();
    $('wizard').scrollTop = 0;
  };
}
mountWizard();

export function editSettings(settings) {
  const state = { settings };
  const sync = () => { $('tsettings').value = JSON.stringify(settings, null, 4); };
  const refresh = () => {
    $('game-options').replaceChildren(...gameOptions(state, refresh));
    $('map-options').replaceChildren(...mapOptions(settings));
    sync();
  };
  refresh();
  for (const id of ['game-options', 'map-options']) {
    $(id).oninput = sync;
    $(id).onchange = sync;
  }
}
