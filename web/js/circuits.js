// [module] The circuits of tournaments played over many editions (docs/tournament_bga_play.md): Emu Cup and Snark Nova by seasons, Ostrich Owlympics by months with a
// yearly summary. On the tournament list (circuitSections: one panel per circuit with its editions as rows, the winner on each) and on their own pages,
// /tournament?circuit=Emu%20Cup (every edition) and /tournament?circuit=Ostrich%20Owlympics&year=2025 (that year's months and the summary per player).
// The list part comes with GET /api/tournaments (`circuits`); the circuit page reads GET /api/tournaments/circuits/<name>[?year=]. Styles: css/tournament.css (.tcirc...).

const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter((k) => k !== null && k !== undefined && k !== false)); return n; };
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const SHORT = { Winner: '🏆', Final: 'F', 'Semi-finals': 'SF', 'Quarter-finals': 'QF', Swiss: 'Sw', League: 'Lg' };

async function get(path) {
  const res = await fetch('/api/tournaments/circuits' + path, { cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}

export const circuitUrl = (name, year) => `/tournament?circuit=${encodeURIComponent(name)}${year ? '&year=' + year : ''}`;
const short = (f) => (f ? SHORT[f] || f.replace(/^Ro(\d+)$/, 'R$1') : '');
const who = (p) => (p ? p.username : '—');

const CUP = '<span class="ic" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M7 4h10v5a5 5 0 0 1-10 0zM7 5H3v2a4 4 0 0 0 4 4M17 5h4v2a4 4 0 0 1-4 4M12 14v4M8 20h8"/></svg></span>';
function panel(cls, head, ...kids) {
  const ph = el('div', { className: 'ph' });
  ph.innerHTML = CUP;                                                 // (a fixed picture)
  ph.append(...head.filter(Boolean));
  return el('section', { className: 'pn ' + cls }, ph, el('div', { className: 'pb' }, ...kids));
}
const numbers = (e) => `${e.players} players, ${e.games} games`;
const editionRow = (e) => el('a', { className: 'trow', href: '/tournament?id=' + encodeURIComponent(e.id) }, el('b', {}, e.edition || e.name), el('em', {}, who(e.winner)), el('small', {}, numbers(e)));
function editionCard(e) {
  return el('a', { className: 'tcard', href: '/tournament?id=' + encodeURIComponent(e.id) }, el('h3', {}, e.edition || e.name),
    el('span', { className: 'twin' }, '🏆 ', el('b', {}, who(e.winner)), e.runner_up ? `, final against ${who(e.runner_up)}` : ''), el('span', { className: 'mut' }, numbers(e)));
}
const yearsOf = (v) => [...new Set(v.editions.map((e) => e.year))].sort((a, b) => b - a);

// the panels of the tournament list, one per circuit (newest edition first; a circuit by months shows each year with its summary link)
export function circuitSections(list = []) {                          // (`circuits` of GET /api/tournaments: [{name, kind, years, editions: [cards]}], no request of its own)
  const looks = ['', 'blue', 'plum'];
  return list.map((c, i) => panel('tshort ' + looks[i % 3], [el('h2', {}, el('a', { href: circuitUrl(c.name) }, c.name)), el('span', { className: 'count' }, String(c.editions.length))],
    ...(c.kind !== 'month' ? c.editions.map(editionRow)
      : yearsOf(c).flatMap((y) => [el('p', { className: 'tyear' }, el('b', {}, String(y)), el('a', { className: 'lk', href: circuitUrl(c.name, y) }, 'Summary')), ...c.editions.filter((e) => e.year === y).map(editionRow)]))));
}

// a circuit's own page (every edition), or a year of a circuit by months with its summary
export async function drawCircuitPage(name, year, { title, box, say }) {
  let v;
  try { v = await get('/' + encodeURIComponent(name) + (year ? '?year=' + year : '')); } catch (e) { say(e.message); return; }
  document.title = `${name}${year ? ' ' + year : ''} - Park Nova`;
  title.textContent = year ? `${name} ${year}` : name;
  const kids = [];
  const years = v.kind === 'month' && !year ? yearsOf(v) : [];
  kids.push(panel('', [el('h2', {}, year ? 'Months' : 'Editions'), years.length ? el('span', { className: 'tyears' }, ...years.map((y) => el('a', { className: 'gh', href: circuitUrl(name, y) }, `${y} summary`))) : el('span', { className: 'count' }, String(v.editions.length))],
    el('div', { className: 'tcards tedits' }, ...v.editions.map(editionCard))));
  if (v.summary) {
    const months = v.months || [];
    const head = el('tr', {}, el('th', {}, '#'), el('th', {}, 'Player'), ...months.map((m) => el('th', { className: 'tm' }, MONTHS[m - 1])), el('th', {}, 'Best'), el('th', { title: 'Months won' }, '🏆'),
      el('th', { title: 'Series won-lost' }, 'Series'), el('th', { title: 'Games won-lost' }, 'Games'));
    const rows = v.summary.map((r, i) => el('tr', {}, el('td', {}, String(i + 1)), el('td', { className: 'tname' }, r.username),
      ...months.map((m) => { const f = r.months[String(m)]; return el('td', { className: 'tm' + (f === 'Winner' ? ' win' : '') + (f ? '' : ' none'), title: f || 'did not play' }, short(f) || '·'); }),
      el('td', {}, r.best || ''), el('td', {}, r.titles ? String(r.titles) : ''), el('td', {}, `${r.series_won}-${r.series_lost}${r.series_drawn ? '-' + r.series_drawn : ''}`), el('td', {}, `${r.games_won}-${r.games_lost}`)));
    kids.push(panel('blue', [el('h2', {}, `${year} summary`)], el('p', { className: 'mut tkey' }, '🏆 won the month · F final · SF / QF semi- / quarter-finals · R16, R32 … the round they reached · Sw / Lg the Swiss or league stage'),
      el('div', { className: 'tcircwrap' }, el('table', { className: 'tcircsumtbl' }, el('thead', {}, head), el('tbody', {}, ...rows)))));
  }
  box.replaceChildren(...kids);
  box.hidden = false;
}
