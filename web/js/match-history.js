import { mapCode } from './map-hover.js';

const el = (tag, cls, ...children) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children);
  return node;
};
const outcomes = { win: ['✓', 'Won'], loss: ['×', 'Lost'], draw: ['=', 'Draw'] };
const fmt = new Intl.DateTimeFormat('en-GB', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});
const localDate = iso => {
  if (!iso) return '—';
  const date = new Date(typeof iso === 'number' ? iso * 1000 : iso);
  if (Number.isNaN(date.getTime())) return '—';
  const parts = Object.fromEntries(fmt.formatToParts(date).map(({type, value}) => [type, value]));
  const time = el('time', 'date-value', parts.year + '-' + parts.month + '-' + parts.day, el('span', 'history-sub', parts.hour + ':' + parts.minute));
  time.dateTime = date.toISOString();
  time.title = fmt.resolvedOptions().timeZone;
  return time;
};
const icons = {
  Stats: 'M6 3h8l4 4v14H6z M14 3v5h5 M9 12h6 M9 16h6',
  Replay: 'M8 5l12 7-12 7z',
};
const makeAction = (label, href) => {
  const button = el(href ? 'a' : 'span', 'history-action ' + label.toLowerCase(), label);
  if (href) {
    button.href = href;
    button.target = '_blank';
    button.rel = 'noopener';
  }
  else {
    button.setAttribute('aria-disabled', 'true');
    button.title = 'Replay unavailable';
  }
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '1.8');
  svg.setAttribute('aria-hidden', 'true');
  const icon = document.createElementNS(ns, 'path');
  icon.setAttribute('d', icons[label]);
  svg.append(icon);
  button.prepend(svg);
  return button;
};

export async function mountMatchHistory(root) {
  const response = await fetch('/api/me/games?completed=true', { cache: 'no-store' });
  if (!response.ok) throw new Error('Match history could not be loaded.');
  const { games } = await response.json();
  const matches = (games || []).filter(match => ['finished', 'conceded'].includes(match.status));
  if (!matches.length) {
    root.replaceChildren(el('p', 'muted', 'No completed matches yet.'));
    return;
  }
  const header = el('tr', '');
  for (const label of ['Table', 'Opponent', 'Type', 'Mode', 'Date', 'Result', 'Score', 'Turns', 'Map', '']) {
    const th = el('th', '', label);
    if (!label) th.setAttribute('aria-label', 'Match actions');
    th.scope = 'col';
    header.append(th);
  }
  const body = el('tbody', '');
  for (const match of matches) {
    const [icon, label] = outcomes[match.result] || ['·', 'Ended'];
    const symbol = el('span', 'outcome-symbol', icon);
    symbol.setAttribute('aria-hidden', 'true');
    const actions = el('div', 'history-actions', makeAction('Stats', match.end_url), makeAction('Replay', match.replay_url));
    const elo = el('span', 'history-sub', 'Elo ' + (match.opponent_elo ?? '—') + ' · You ' + (match.your_elo ?? '—'));
    elo.title = 'Current player Elo';
    const opponent = el('td', '', el('span', 'opponent-name', match.opponent || '—'), elo);
    const score = el('td', 'score');
    if (match.score?.length === 2) {
      score.append(String(match.score[0]), el('span', 'score-separator', ' – '),
        el('span', 'opponent-score', String(match.score[1])));
      score.setAttribute('aria-label', 'Your score ' + match.score[0] + ', opponent score ' + match.score[1] +
        (match.end_reason ? ', ' + match.end_reason : ''));
    } else score.textContent = '—';
    if (match.end_reason) score.append(el('span', 'history-sub', '(' + match.end_reason + ')'));
    const mode = match.mode === 'ark960' ? 'Ark960' : match.mode === 'scavenging' ? 'Scavenging' : match.mode ? 'Normal' : '—';
    body.append(el('tr', '', el('td', 'table-id', match.game_id), opponent,
      el('td', 'history-type', match.rated ? 'Rated' : 'Friendly'),
      el('td', mode === 'Ark960' ? 'ark-mode' : '', mode),
      el('td', '', localDate(match.ended_at)), el('td', '', el('span', 'outcome ' + (match.result || ''), symbol, label)),
      score,
      el('td', 'history-turns', String(match.turns ?? '—')), el('td', 'history-map', mapCode(match.map, match.mode === 'ark960', match.game_id)),
      el('td', '', actions)));
  }
  const table = el('table', '', el('thead', '', header), body);
  const scroll = el('div', 'account-scroll', table);
  scroll.tabIndex = 0;
  scroll.setAttribute('aria-label', 'Completed matches');
  root.replaceChildren(scroll);
}
