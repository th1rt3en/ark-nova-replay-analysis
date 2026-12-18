// [module] The circuits of tournaments played over many editions (docs/tournament_bga_play.md): Emu Cup and Snark Nova by seasons, Ostrich Owlympics by months with a
// yearly summary. On the tournament list (circuitSections: one section per circuit with its editions as cards, the winner on each) and on their own pages,
// /tournament?circuit=Emu%20Cup (every edition) and /tournament?circuit=Ostrich%20Owlympics&year=2025 (that year's months and the summary per player).
// GET /api/tournaments/circuits, GET /api/tournaments/circuits/<name>[?year=]. Styles: css/tournament.css (.tcirc...).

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

function editionCard(e) {
  return el('a', { className: 'tcard tcirccard', href: '/tournament?id=' + encodeURIComponent(e.id) },
    el('div', { className: 'tcardhead' }, el('h3', {}, e.edition || e.name), e.archived ? el('span', { className: 'tbadge tarch', title: 'Played on BGA before the site; imported from the organizers\u2019 sheet' }, 'Archive') : null),
    el('p', { className: 'twin' }, '🏆 ', el('b', {}, who(e.winner)), e.runner_up ? el('span', {}, ` · final: ${who(e.runner_up)}`) : null),
    el('p', { className: 'tmeta' }, `${e.players} players · ${e.games} games`));
}

// the sections of the tournament list, one per circuit (newest edition first; a circuit by months shows each year with its summary link)
export async function circuitSections() {
  let list = [];
  try { list = (await get('')).circuits; } catch (e) { return []; }
  const views = await Promise.all(list.map((c) => get('/' + encodeURIComponent(c.name)).catch(() => null)));
  return list.map((c, i) => {
    const v = views[i];
    if (!v) return null;
    const head = el('h2', {}, el('a', { href: circuitUrl(c.name) }, c.name), el('span', { className: 'tcount' }, String(c.editions)));
    if (c.kind !== 'month') return el('section', { className: 'tgroup tcirc' }, head, el('div', { className: 'tcards' }, ...v.editions.slice(0, 8).map(editionCard)),
      v.editions.length > 8 ? el('p', {}, el('a', { href: circuitUrl(c.name) }, `All ${v.editions.length} editions`)) : null);
    const years = [...new Set(v.editions.map((e) => e.year))].sort((a, b) => b - a);
    return el('section', { className: 'tgroup tcirc' }, head, ...years.map((y) => el('div', { className: 'tcircyear' },
      el('h3', {}, String(y), el('a', { className: 'tcircsum', href: circuitUrl(c.name, y) }, `${y} summary`)),
      el('div', { className: 'tcards' }, ...v.editions.filter((e) => e.year === y).map(editionCard)))));
  }).filter(Boolean);
}

// a circuit's own page (every edition), or a year of a circuit by months with its summary
export async function drawCircuitPage(name, year, { title, sub, box, say }) {
  let v;
  try { v = await get('/' + encodeURIComponent(name) + (year ? '?year=' + year : '')); } catch (e) { say(e.message); return; }
  document.title = `${name}${year ? ' ' + year : ''} - Park Nova`;
  title.textContent = year ? `${name} ${year}` : name;
  sub.textContent = v.kind === 'month' ? (year ? `Every month of ${year}, and how far each player went.` : 'A tournament every month.') : 'A tournament every season.';
  const kids = [];
  if (v.kind === 'month' && !year) {
    const years = [...new Set(v.editions.map((e) => e.year))].sort((a, b) => b - a);
    kids.push(el('section', {}, el('h2', {}, 'Yearly summaries'), el('p', { className: 'tcircyears' }, ...years.map((y) => el('a', { className: 'btnlink', href: circuitUrl(name, y) }, String(y))))));
  }
  kids.push(el('section', {}, el('h2', {}, year ? 'Months' : 'Editions'), el('div', { className: 'tcards' }, ...v.editions.map(editionCard))));
  if (v.summary) {
    const months = v.months || [];
    const head = el('tr', {}, el('th', {}, '#'), el('th', {}, 'Player'), ...months.map((m) => el('th', { className: 'tm' }, MONTHS[m - 1])), el('th', {}, 'Best'), el('th', { title: 'Months won' }, '🏆'),
      el('th', { title: 'Series won-lost' }, 'Series'), el('th', { title: 'Games won-lost' }, 'Games'));
    const rows = v.summary.map((r, i) => el('tr', {}, el('td', {}, String(i + 1)), el('td', { className: 'tname' }, r.username),
      ...months.map((m) => { const f = r.months[String(m)]; return el('td', { className: 'tm' + (f === 'Winner' ? ' win' : '') + (f ? '' : ' none'), title: f || 'did not play' }, short(f) || '·'); }),
      el('td', {}, r.best || ''), el('td', {}, r.titles ? String(r.titles) : ''), el('td', {}, `${r.series_won}-${r.series_lost}${r.series_drawn ? '-' + r.series_drawn : ''}`), el('td', {}, `${r.games_won}-${r.games_lost}`)));
    kids.push(el('section', {}, el('h2', {}, `${year} summary`), el('p', { className: 'tmeta' }, '🏆 won the month · F final · SF / QF semi- / quarter-finals · R16, R32 … the round they reached · Sw / Lg the Swiss or league stage'),
      el('div', { className: 'tcircwrap' }, el('table', { className: 'tcircsumtbl' }, el('thead', {}, head), el('tbody', {}, ...rows)))));
  }
  box.replaceChildren(...kids);
  box.hidden = false;
}
