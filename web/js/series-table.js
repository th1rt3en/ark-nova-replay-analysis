// [module] The Matches tab of a tournament's page (owner 2026-12-25): one table, a row per series: its ID, the two players, the score in games. A click on a row opens its games in the
// look of the profile's match history (js/match-history.js). Styles: css/series-table.css. Names are drawn as text (never innerHTML).
import { localTime } from './localtime.js';
import { mapCode } from './map-hover.js';

const el = (tag, cls, ...kids) => { const n = document.createElement(tag); if (cls) n.className = cls; n.append(...kids.filter((k) => k !== null && k !== undefined && k !== '')); return n; };
const NS = 'http://www.w3.org/2000/svg';
function icon(d, cls) {
  const s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); if (cls) s.setAttribute('class', cls);
  p.setAttribute('d', d); s.append(p);
  return s;
}
const ICON = { down: 'M6 9l6 6 6-6', go: 'M5 12h14 M13 6l6 6-6 6', result: 'M6 3h8l4 4v14H6z M14 3v5h5 M9 12h6 M9 16h6', replay: 'M8 5l12 7-12 7z', table: 'M4 5h16v14H4z M4 10h16 M10 10v9' };
function action(label, href, kind, main) {
  const a = el('a', 'mact' + (main ? ' main' : ''), icon(ICON[kind]), label);
  a.href = href;
  if (/^https?:|^\/match\?/.test(href)) { a.target = '_blank'; a.rel = 'noopener'; }          // (BGA and the series lobby open in a tab of their own)
  return a;
}
const pad = (n) => String(n).padStart(2, '0');
function dateCell(iso) {
  const d = iso ? new Date(typeof iso === 'number' && iso < 1e11 ? iso * 1000 : iso) : null;          // (seconds for a BGA game, milliseconds for one played here)
  if (!d || Number.isNaN(d.getTime())) return el('td', '', '—');
  return el('td', '', `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`, el('small', '', `${pad(d.getHours())}:${pad(d.getMinutes())}`));
}
const PILL = { won: ['✓', 'Won'], lost: ['×', 'Lost'], draw: ['=', 'Draw'] };
function pill(kind) {
  if (!kind) return el('td', '', '—');
  const sign = el('span', '', PILL[kind][0]);
  sign.setAttribute('aria-hidden', 'true');
  return el('td', '', el('span', 'mpill ' + kind, sign, PILL[kind][1]));
}
const HOW = { conceded: 'conceded', overtime: 'timeout', admin: 'set by an admin', default: 'by default' };

// a game that has a result
function gameRow(m, no) {
  const r = m.result, of = (x) => (r.players || []).find((p) => p.account_id === m.players[x].id) || {}, a = of('a'), b = of('b');
  const won = r.winner_side || (r.winner !== null && r.winner !== undefined && r.players && r.players[r.winner] ? (r.players[r.winner].account_id === m.players.a.id ? 'a' : 'b') : 'draw');
  const side = (x) => (won === 'draw' ? 'draw' : won === x ? 'won' : won === 'a' || won === 'b' ? 'lost' : null);
  const known = (v) => v !== null && v !== undefined && v !== '';
  const timeout = r.outcome === 'overtime' && ['a', 'b'].includes(won), sign = { conceded: 'FF', overtime: 'TO' }[r.outcome];          // (conceded: the score at that moment and FF for the turns; lost on time: 1-0 for the winner and TO; owner 2026-12-25)
  const points = timeout ? [won === 'a' ? '1' : '0', el('i', '', ' – '), won === 'a' ? '0' : '1'] : known(a.score) && known(b.score) ? [String(a.score), el('i', '', ' – '), String(b.score)] : ['—'];
  const how = [HOW[r.outcome], r.tiebreak ? 'tiebreak' : ''].filter(Boolean).join(', ');
  const turns = [a.turns, b.turns].filter(known), maps = [...new Set([a.map, b.map].filter(known))];
  const cell = (label, text) => { const td = el('td', '', text); td.dataset.l = label; return td; };
  const acts = el('div', 'macts', r.bga_url ? action('BGA table', r.bga_url, 'table') : '', r.result_url ? action('Stats', r.result_url, 'result') : '', r.replay_url ? action('Replay', r.replay_url, 'replay', true) : '');
  return el('tr', '', el('td', '', el('b', '', `Game ${no}`), r.game_id ? el('small', '', String(r.game_id)) : ''), pill(side('a')), el('td', 'mpts', ...points, how ? el('small', '', `(${how})`) : ''), pill(side('b')),
    dateCell(r.game_id ? r.ended_at : null), cell('Turns', sign ? sign : turns.length ? String(Math.min(...turns)) : '—'), cell('Map', maps.length === 1 ? mapCode(maps[0], (m.settings || {}).game_mode === 'ark960', r.game_id) : maps.join(' / ') || '—'), el('td', '', acts.childElementCount ? acts : ''));
}
// a game still to play: planned, on now, or neither; the players get the way to their match
function todoRow(m, no, plays) {
  const on = ['starting', 'started'].includes(m.status) && m.game_id;
  const text = el('td', 'mnone', on ? 'Being played now' : m.time && m.time.agreed ? `Planned for ${localTime(m.time.at)}` : 'Not played yet');
  text.colSpan = 6;
  const link = on ? action(plays ? 'Go to table' : 'Watch', '/play.html?game=' + encodeURIComponent(m.game_id), plays ? 'go' : 'replay', true)
    : plays && m.status === 'open' ? action('Go to lobby', '/match?id=' + encodeURIComponent(m.id), 'go', true) : null;
  return el('tr', 'todo', el('td', '', el('b', '', `Game ${no}`)), text, el('td', '', link ? el('div', 'macts', link) : ''));
}
function history(s, who, plays) {
  const games = s.matches.filter((m) => !['not_needed', 'cancelled'].includes(m.status)), body = el('tbody', '');
  games.forEach((m, i) => { const no = (m.series && m.series.game_no) || i + 1; body.append(m.result ? gameRow(m, no) : todoRow(m, no, plays)); });
  const table = el('table', '');
  if (games.some((m) => m.result)) {
    const tr = el('tr', '');
    for (const h of ['Game', who(s, 'a'), 'Score', who(s, 'b'), 'Date', 'Turns', 'Map', '']) { const th = el('th', '', h); th.scope = 'col'; if (!h) th.setAttribute('aria-label', 'Links'); tr.append(th); }
    table.append(el('thead', '', tr));
  }
  table.append(body);
  const cast = [...new Set([...(s.cast_by || []), ...s.matches.flatMap((m) => m.cast_by || [])])];
  const notes = [s.override && `${s.override.walkover ? 'Walkover' : 'Result set by an admin'}${s.override.reason ? ': ' + s.override.reason : ''}`, s.annulled && 'Annulled: it does not count in the table',
    !games.length && 'The players are not decided yet', cast.length && `Cast by ${cast.join(', ')}`].filter(Boolean);
  return el('div', 'mhist', games.length ? table : '', notes.length ? el('p', 'mnote', notes.join(' · ')) : '');
}

const opened = new Set();                                              // (the open rows stay open when the page is drawn again)
function item(s, o) {
  const id = (x) => (s.players && s.players[x] && s.players[x].id) || '', plays = !!o.me && [id('a'), id('b')].includes(o.me);
  const over = s.status === 'finished', side = (x) => (over && ['a', 'b'].includes(s.winner) ? (s.winner === x ? ' win' : ' lose') : '');
  const name = (x) => el('span', `mname ${x}${side(x)}${o.pick && id(x) === o.pick ? ' pick' : ''}`, o.who(s, x));
  const dash = el('i', '', '–');
  const score = s.bye ? el('span', 'mscore') : el('span', 'mscore', el('span', side('a').trim(), String(s.score.a)), dash, el('span', side('b').trim(), String(s.score.b)));
  const cells = [el('span', 'mid', s.code || (o.archived && s.label) || s.id), name('a'), score, name('b')];
  const box = el('div', 'mitem' + (over || s.matches.some((m) => m.result) ? ' played' : ''));
  box.dataset.p = [id('a'), id('b')].join(' ');
  if (s.bye) { box.append(el('div', 'mrow', ...cells)); return box; }
  const row = el('button', 'mrow', ...cells, icon(ICON.down, 'mchev')), inner = el('div', ''), more = el('div', 'mmore', inner);
  row.type = 'button';
  const set = (on) => {
    if (on && !inner.childElementCount) { inner.append(history(s, o.who, plays)); more.getBoundingClientRect(); }          // (made when it is first opened; laid out closed, so that it opens with the movement)
    box.classList.toggle('open', on); row.setAttribute('aria-expanded', String(on));
  };
  row.onclick = () => { const on = !box.classList.contains('open'); opened[on ? 'add' : 'delete'](s.id); set(on); };
  box.append(row, more);
  set(opened.has(s.id));
  return box;
}

/** The table. `sections` = [{title, fold, list}] (a title only where there are several; `fold`: folded, the key it is remembered by), `who(series, side)` = the name on that side, `me` = the
    viewer's account id, `pick` = the account whose name stands out, `archived`: the series are known by their label. */
export function seriesTable({ sections, ...o }) {
  const head = el('div', 'mhead', ...['Series', 'Player', 'Score', 'Player'].map((t) => el('span', '', t)));
  return el('div', 'mtable', head, ...sections.flatMap((x) => {
    const rows = x.list.map((s) => item(s, o));
    if (x.fold) { const d = el('details', 'tfold', el('summary', 'mband', x.title), ...rows); d.dataset.fold = x.fold; return [d]; }
    return [x.title ? el('h3', 'mband', x.title) : '', ...rows];
  }));
}
