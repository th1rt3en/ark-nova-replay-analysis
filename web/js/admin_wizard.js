// [module] The admin's step-by-step tournament wizard (docs/tournament_revamp_plan.md, the setup flow): start (blank or a template) -> stages -> formats -> maps ->
// settings and policies -> sign-up -> preview and create. One object `W` holds the whole definition; every step edits it in place (fields the forms do not show, e.g. a
// template's per-role map procedures, are kept as they are). "Next" asks the server to check what is filled in so far (POST /api/tournaments/preview with the stages,
// the players and, once reached, the settings and the sign-up); an error stops there and is shown in the step. The last step creates it all at once
// (POST /api/tournaments/build: checked again by the server, so a mistake creates nothing). Everything is drawn as text (never innerHTML).
import { fromLocalInput, toLocalInput } from '/js/localtime.js';
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
async function api(method, path, body) {
  const res = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}

const STEPS = ['Start', 'Stages', 'Formats', 'Maps', 'Settings and policies', 'Sign-up', 'Preview and create'];
const TYPES = { round_robin: 'Round robin (groups)', league: 'League', single_elim: 'Single elimination', double_elim: 'Double elimination', playoff: 'Playoff (top N of a stage)',
  determination: 'Determination (places of a stage)', tiebreak: 'Tiebreak (ties of a stage)' };
const FROM_TYPES = ['playoff', 'determination', 'tiebreak'];
const TABLE_TYPES = ['round_robin', 'league'];
const FORMATS = ['Bo1', 'Bo2', 'Bo3', 'Bo5', 'Bo7'];
const PROCS = { '': 'No procedure (each game draws its maps)', fixed: 'Fixed map', random_mirror: 'Random, same map for both', random_each: 'Random, each its own', sydney: 'Sydney (bans, then random)',
  darwin: 'Darwin (offer two, take one)', free_pick: 'Free pick', admin: 'Set by an admin' };
const WHITE = { random: 'by chance', a: 'player A', b: 'player B', balanced: 'balanced (league / round robin)', higher_seed: 'the higher seed', lower_seed: 'the lower seed' };
const TIEBREAKERS = 'series_wins game_diff game_wins h2h sb_series sb_game buchholz tiebreak_match coin';

let W = null, step = 0, templates = [];

function fresh() { return { name: '', players: 8, settings: {}, stages: [{ type: 'single_elim', name: 'Knockout', config: { formats: { default: 'Bo3' } } }], registration: null }; }
const say = (t, ok) => { const n = $('wzmsg'); n.textContent = t || ''; n.className = ok ? 'small' : 'small err'; };
const cfgOf = (st) => (st.config = st.config || {});
function fmtOf(st, role = 'default') { const c = cfgOf(st); return (c.formats && c.formats[role]) || (role === 'default' ? c.format : null) || null; }
function setFmt(st, role, v) {
  const c = cfgOf(st);
  if (role === 'default' && c.format !== undefined) { c.formats = { ...(c.formats || {}), default: c.format }; delete c.format; }
  c.formats = { ...(c.formats || {}) };
  if (v === null || v === '') delete c.formats[role]; else c.formats[role] = v;
}
// a small form control bound to a getter / setter
function input(label, get, set, props = {}) {
  const i = el('input', { value: get() ?? '', ...props });
  i.onchange = () => set(props.type === 'number' ? (i.value === '' ? undefined : Number(i.value)) : i.type === 'checkbox' ? i.checked : i.value.trim());
  if (props.type === 'checkbox') { i.checked = !!get(); i.onchange = () => set(i.checked); return el('label', {}, i, ' ' + label); }   // (the box before its words)
  return el('label', {}, label + ' ', i);
}
function select(label, opts, get, set) {
  const s = el('select', {}, ...Object.entries(opts).map(([v, t]) => el('option', { value: v }, t)));
  s.value = get() ?? Object.keys(opts)[0];
  s.onchange = () => set(s.value);
  return el('label', {}, label ? label + ' ' : '', s);
}

// ---- the steps ---------------------------------------------------------------------------------------------------------------------------
function stepStart() {
  const tpl = select('Start from', { '': 'a blank tournament', ...Object.fromEntries(templates.map((t) => [t.key, `the template ${t.name}`])) }, () => W._template || '', async (v) => {
    if (!v) { W = { ...fresh(), name: W.name }; draw(); return; }
    try {
      const t = await api('GET', '/tournaments/templates/' + encodeURIComponent(v));
      W = { name: W.name || t.name, players: t.players || W.players, settings: structuredClone(t.settings || {}), stages: structuredClone(t.stages || []), registration: W.registration, _template: v };
      draw(); say(t.note || 'Template loaded: change anything in the next steps.', true);
    } catch (e) { say(e.message); }
  });
  return [el('p', { className: 'muted small' }, 'A name, how many players you expect (for the checks and the preview), and a blank tournament or a past one to start from.'),
    el('div', { className: 'row' }, input('Name', () => W.name, (v) => { W.name = v; }, { maxLength: 80, size: 40 }),
      input('Players', () => W.players, (v) => { W.players = v; }, { type: 'number', min: 2, max: 1024, style: 'width:6em' }), tpl)];
}

function stepStages() {
  const rows = W.stages.map((st, i) => {
    const c = cfgOf(st);
    const parts = [el('b', {}, `${i + 1}.`), input('Name', () => st.name, (v) => { st.name = v; }, { maxLength: 60 }),
      select('', TYPES, () => st.type, (v) => { st.type = v; if (FROM_TYPES.includes(v) && typeof c.from !== 'number') c.from = Math.max(0, i - 1); draw(); })];
    if (FROM_TYPES.includes(st.type)) {
      const earlier = Object.fromEntries(W.stages.slice(0, i).map((s, k) => [String(k), `from stage ${k + 1} (${s.name || TYPES[s.type]})`]));
      parts.push(i ? select('', earlier, () => String(c.from ?? i - 1), (v) => { c.from = Number(v); }) : el('span', { className: 'err small' }, 'needs a stage before it'));
    }
    if (st.type === 'league') parts.push(input('Opponents', () => c.opponents, (v) => { c.opponents = v; }, { type: 'number', min: 1, max: 30, style: 'width:4em' }));
    if (st.type === 'round_robin') parts.push(input('Groups', () => c.groups, (v) => { c.groups = v; }, { type: 'number', min: 1, max: 64, style: 'width:4em' }),
      input('Twice', () => c.legs === 2, (v) => { if (v) c.legs = 2; else delete c.legs; }, { type: 'checkbox' }));
    if (st.type === 'playoff') parts.push(input('Top', () => c.top, (v) => { c.top = v; }, { type: 'number', min: 2, max: 64, style: 'width:4em' }));
    if (st.type === 'determination') parts.push(input('Places', () => (c.ranks || []).join(' '), (v) => { c.ranks = v.split(/[\s,]+/).filter(Boolean).map(Number); }, { size: 8, placeholder: '2 3' }));
    if (st.type === 'single_elim') parts.push(input('Third place match', () => c.third_place, (v) => { c.third_place = v; }, { type: 'checkbox' }));
    const up = el('button', { type: 'button', className: 'linkbtn', disabled: !i }, 'Up');
    up.onclick = () => { [W.stages[i - 1], W.stages[i]] = [W.stages[i], W.stages[i - 1]]; draw(); };
    const rm = el('button', { type: 'button', className: 'linkbtn', disabled: W.stages.length < 2 }, 'Remove');
    rm.onclick = () => { W.stages.splice(i, 1); draw(); };
    if (c.sources) parts.push(el('span', { className: 'muted small' }, ` (takes players from ${c.sources.map((x) => 'stage ' + (Number(x.stage) + 1)).join(', ')}: kept as the template has it)`));
    return el('div', { className: 'row wzrow' }, ...parts, up, rm);
  });
  const add = el('button', { type: 'button' }, 'Add a stage');
  add.onclick = () => { W.stages.push({ type: 'playoff', name: 'Playoff', config: { from: W.stages.length - 1, top: 4, formats: { default: 'Bo3' } } }); draw(); };
  return [el('p', { className: 'muted small' }, 'The stages in the order they are played. A playoff, determination or tiebreak takes its players from a stage before it.'), ...rows, add];
}

function fmtControl(st, role, label) {
  const cur = fmtOf(st, role);
  const games = typeof cur === 'object' && cur ? cur.games : Number((/^bo(\d+)$/i.exec(cur || '') || [])[1]) || null;
  const hs = typeof cur === 'object' && cur && cur.head_start;
  const opts = role === 'default' ? Object.fromEntries(FORMATS.map((f) => [f, f])) : { '': 'as the stage', ...Object.fromEntries(FORMATS.map((f) => [f, f])) };
  const parts = [select(label, opts, () => (games ? 'Bo' + games : role === 'default' ? 'Bo1' : ''), (v) => {
    if (!v) setFmt(st, role, null);
    else setFmt(st, role, hs ? { games: Number(v.slice(2)), head_start: hs } : v);
    draw();
  })];
  const final = (st.type === 'double_elim' && role === 'grand_final') || (st.type === 'determination' && role === 'default');
  if (final && games) parts.push(input('1-0 head start for the better place', () => !!hs, (v) => { setFmt(st, role, v ? { games, head_start: { slot: 'a', wins: 1 } } : 'Bo' + games); draw(); }, { type: 'checkbox' }));
  return el('span', { className: 'wzfmt' }, ...parts);
}

function stepFormats() {
  return [el('p', { className: 'muted small' }, 'The series format of each stage (Bo3 = best of three). A head start is only for a final: the Grand Final of a double elimination or a determination match.'),
    ...W.stages.map((st, i) => {
      const c = cfgOf(st), parts = [el('b', {}, `${i + 1}. ${st.name || TYPES[st.type]}`)];
      if (st.type !== 'tiebreak') parts.push(fmtControl(st, 'default', 'Format'));
      else parts.push(fmtControl(st, 'default', 'Format (a tiebreak match)'));
      if (st.type === 'double_elim') parts.push(fmtControl(st, 'upper', 'Upper'), fmtControl(st, 'lower', 'Lower'), fmtControl(st, 'grand_final', 'Grand Final'));
      if (['single_elim', 'playoff'].includes(st.type)) parts.push(fmtControl(st, 'final', 'Final'));
      if (c.third_place) parts.push(fmtControl(st, 'third_place', 'Third place'));
      if (TABLE_TYPES.includes(st.type)) {
        c.standings = c.standings || { points: 'auto' };
        parts.push(select('Points', { auto: 'by the format', series: 'per series won', games: 'per game won' }, () => c.standings.points, (v) => { c.standings.points = v; }),
          input('Tiebreakers', () => (c.standings.tiebreakers || []).join(' '), (v) => { c.standings.tiebreakers = v.split(/[\s,]+/).filter(Boolean); }, { size: 36, placeholder: 'game_diff h2h coin', title: 'In order, from: ' + TIEBREAKERS }));
      }
      return el('div', { className: 'row wzrow' }, ...parts);
    })];
}

function stepMaps() {
  return [el('p', { className: 'muted small' }, 'How the maps of each series are chosen, and who is White (White bans / offers first and plays first in game 1). "Balanced": every player is White in half of its league series.'),
    ...W.stages.map((st, i) => {
      const c = cfgOf(st), m = c.maps;
      const head = el('b', {}, `${i + 1}. ${st.name || TYPES[st.type]}`);
      if (m && typeof m === 'object' && !m.type) return el('div', { className: 'row wzrow' }, head, el('span', { className: 'muted small' }, ` one procedure per part (${Object.keys(m).join(', ')}), kept as the template has it.`));
      const p = m || {};
      const set = (k, v) => { c.maps = { ...(c.maps || {}), [k]: v }; if (v === undefined || v === '' || v === null) delete c.maps[k]; };
      const parts = [head, select('', PROCS, () => p.type || '', (v) => { if (v) c.maps = { ...(c.maps || {}), type: v }; else delete c.maps; draw(); })];
      if (p.type) {
        parts.push(select('White:', WHITE, () => p.white || 'random', (v) => set('white', v)));
        if (p.type === 'fixed') parts.push(input('Map', () => p.map, (v) => set('map', v), { size: 5 }));
        if (!['fixed', 'admin'].includes(p.type)) parts.push(input('Exclude', () => (p.exclude || []).join(' '), (v) => set('exclude', v ? v.split(/[\s,]+/).filter(Boolean) : undefined), { size: 10, placeholder: '9 10' }));
        if (['sydney', 'darwin'].includes(p.type)) parts.push(input('Random bans', () => p.random_bans, (v) => set('random_bans', v), { type: 'number', min: 0, max: 20, style: 'width:4em' }),
          input('Bans each', () => p.player_bans, (v) => set('player_bans', v), { type: 'number', min: 0, max: 10, style: 'width:4em' }),
          input('Ban order', () => p.ban_order, (v) => set('ban_order', v || undefined), { size: 6, placeholder: '1-2-1' }),
          select('', { white: 'White bans first', black: 'Black bans first' }, () => p.first_banner || 'white', (v) => set('first_banner', v)));
      }
      return el('div', { className: 'row wzrow' }, ...parts);
    })];
}

function stepSettings() {
  const s = W.settings, mo = () => (s.map_options = s.map_options || {}), pol = () => (s.policies = s.policies || {}), rules = () => (s.rules = s.rules || {});
  const tcNow = s.time_control === 'none' ? 'none' : (s.time_control && s.time_control.speed) || 'normal';
  const cards = (v) => v.split(/[\s,]+/).map((x) => x.trim().toLowerCase()).filter(Boolean);
  return [el('p', { className: 'muted small' }, 'The defaults of every game. Every tournament game is rated. A stage or a series can still have settings of its own (edit them after creating).'),
    el('div', { className: 'row wzrow' },
      select('Mode', { 'random-mirrored': 'the same random map for both', original: 'each player its own map', 'free-select': 'each player picks', ark960: 'Ark960' },
        () => s.game_mode || 'random-mirrored', (v) => { if (v === 'random-mirrored') delete s.game_mode; else s.game_mode = v; }),
      select('Clock', { normal: 'normal', slow: 'slow', fast: 'fast', none: 'untimed' }, () => tcNow, (v) => { if (v === 'normal') delete s.time_control; else s.time_control = v === 'none' ? 'none' : { speed: v }; }),
      input('Marine Worlds', () => s.marine_worlds, (v) => { s.marine_worlds = v; }, { type: 'checkbox' }),
      input('Peaceful', () => s.peaceful, (v) => { if (v) s.peaceful = true; else delete s.peaceful; }, { type: 'checkbox' }),
      select('First player', { random: 'by chance', player_a: 'the player listed first', white: 'White' }, () => s.first_player || 'random', (v) => { s.first_player = v; })),
    el('div', { className: 'row wzrow' }, el('b', {}, 'Maps:'),
      input('Map Pack 1', () => (s.map_options || {}).pack1, (v) => { mo().pack1 = v; }, { type: 'checkbox' }),
      input('Map Pack 2', () => (s.map_options || {}).pack2, (v) => { mo().pack2 = v; }, { type: 'checkbox' }),
      input('Board Design Workshop', () => (s.map_options || {}).bdw, (v) => { mo().bdw = v; }, { type: 'checkbox' }),
      select('Alternative maps', { '': 'no', include: 'included', replace: 'in place of 1-8' }, () => (s.map_options || {}).alt || '', (v) => { if (v) mo().alt = v; else delete mo().alt; })),
    el('div', { className: 'row wzrow' }, el('b', {}, 'Rules:'),
      input('Upgrades first', () => ((s.rules || {}).upgrade_order || []).join(' '), (v) => { if (cards(v).length) rules().upgrade_order = cards(v); else delete rules().upgrade_order; }, { size: 18, placeholder: 'build' }),
      input('No upgrade', () => ((s.rules || {}).no_upgrade || []).join(' '), (v) => { if (cards(v).length) rules().no_upgrade = cards(v); else delete rules().no_upgrade; }, { size: 18, placeholder: 'sponsors' })),
    el('div', { className: 'row wzrow' }, el('b', {}, 'Policies:'),
      select('A true tie', { second: 'the second player wins', draw: 'a draw' }, () => (s.policies || {}).true_tie || 'second', (v) => { if (v === 'second') delete pol().true_tie; else pol().true_tie = v; }),
      select('A clock runs out', { claim: 'the other player claims the win', claim_or_replay: 'claim the win or ask for a replay' }, () => (s.policies || {}).time_out || 'claim', (v) => { if (v === 'claim') delete pol().time_out; else pol().time_out = v; }))];
}

function stepSignup() {
  const r = W.registration;
  const on = input('Players sign up themselves', () => !!r, (v) => { W.registration = v ? { opens_at: null, closes_at: null, cap: null, check_in: null } : null; draw(); }, { type: 'checkbox' });
  if (!r) return [el('p', { className: 'muted small' }, 'Without a sign-up an admin adds the entrants.'), on];
  const dt = (k, obj = r) => input('', () => (obj[k] ? toLocalInput(obj[k]) : ''), (v) => { obj[k] = v ? fromLocalInput(v) : null; }, { type: 'datetime-local', title: k });
  r._ci = r._ci || { opens_at: null, closes_at: null };
  return [on, el('div', { className: 'row wzrow' }, el('span', {}, 'Opens'), dt('opens_at'), el('span', {}, 'closes'), dt('closes_at'),
    input('Cap', () => r.cap, (v) => { r.cap = v ?? null; }, { type: 'number', min: 2, max: 1024, style: 'width:6em' }),
    el('span', {}, 'Check-in from'), dt('opens_at', r._ci), el('span', {}, 'to'), dt('closes_at', r._ci)),
  el('p', { className: 'muted small' }, 'Empty times: open now / until an admin closes it. Times are your local time.')];
}

function payload() {
  const reg = W.registration ? { opens_at: W.registration.opens_at, closes_at: W.registration.closes_at, cap: W.registration.cap,
    check_in: W.registration._ci && (W.registration._ci.opens_at || W.registration._ci.closes_at) ? { ...W.registration._ci } : null } : null;
  return { name: W.name, players: W.players, settings: W.settings, stages: W.stages, registration: reg };
}

function previewTable(p) {
  const t = el('table');
  t.append(el('tr', {}, ...['Stage', 'Players', 'Rounds', 'Series', 'Byes', 'Most games of a player'].map((h) => el('th', {}, h))));
  for (const s of p.stages) t.append(el('tr', {}, el('td', {}, s.name), el('td', { className: 'count' }, String(s.players)), el('td', {}, s.note || (s.rounds || []).map((r) => `${r.name} (${r.series})`).join(', ')),
    el('td', { className: 'count' }, String(s.series)), el('td', { className: 'count' }, String(s.byes)), el('td', { className: 'count' }, String(s.per_player_games))));
  return t;
}

function stepPreview() {
  const box = el('div', {}, el('p', { className: 'muted' }, 'Checking...'));
  const p = payload();
  api('POST', '/tournaments/preview', { stages: p.stages, players: p.players, settings: p.settings, registration: p.registration })
    .then((d) => box.replaceChildren(el('p', {}, `${W.name || '(no name yet)'} for ${d.players} players:`), previewTable(d), el('p', { className: 'muted small' }, 'Settings as they will be stored: ' + JSON.stringify(W.settings))))
    .catch((e) => box.replaceChildren(el('p', { className: 'err' }, e.message)));
  return [box];
}

const DRAW = [stepStart, stepStages, stepFormats, stepMaps, stepSettings, stepSignup, stepPreview];

// the check before moving on: what is filled in so far, by the server
async function check(from) {
  if (from === 0) { if (!W.name) throw new Error('Give the tournament a name.'); if (!(W.players >= 2)) throw new Error('Give the number of players (2 or more).'); return; }
  const p = payload();
  await api('POST', '/tournaments/preview', { stages: p.stages, players: p.players, ...(from >= 3 ? { settings: p.settings } : {}), ...(from >= 5 ? { registration: p.registration } : {}) });
}

function draw() {
  const box = $('wizard');
  const crumbs = el('ol', { className: 'wzsteps' }, ...STEPS.map((s, i) => el('li', { className: i === step ? 'on' : i < step ? 'done' : '' }, s)));
  const back = el('button', { type: 'button', disabled: !step }, 'Back');
  back.onclick = () => { step -= 1; say(''); draw(); };
  const last = step === STEPS.length - 1;
  const next = el('button', { type: 'button', className: 'go' }, last ? 'Create the tournament' : 'Next');
  next.onclick = async () => {
    say('');
    if (last) {
      try {
        const t = await api('POST', '/tournaments/build', payload());
        say(`Created ${t.id}.`, true);
        document.dispatchEvent(new CustomEvent('tournament-created', { detail: t.id }));
        W = fresh(); step = 0; draw(); say(`Created ${t.id}: it is selected below.`, true);
      } catch (e) { say(e.message); }
      return;
    }
    try { await check(step); step += 1; draw(); } catch (e) { say(e.message); }
  };
  const cancel = el('button', { type: 'button', className: 'linkbtn' }, 'Close');
  cancel.onclick = () => { box.hidden = true; $('wzopen').hidden = false; };
  box.replaceChildren(crumbs, el('h3', {}, `${step + 1}. ${STEPS[step]}`), ...DRAW[step](), el('div', { className: 'row' }, back, next, cancel), el('p', { id: 'wzmsg', className: 'small' }));
}

export function mountWizard() {
  const open = $('wzopen');
  if (!open) return;
  open.onclick = async () => {
    if (!W) W = fresh();
    if (!templates.length) templates = (await api('GET', '/tournaments/templates').catch(() => ({ templates: [] }))).templates || [];
    open.hidden = true; $('wizard').hidden = false; draw();
  };
}
mountWizard();
