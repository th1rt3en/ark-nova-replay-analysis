// [module] The parts of a lobby that the lobby of a custom game (lobby.js) and the series lobby of a tournament (match.js) share, so both look alike: a player's picture, a seat, the settings.
// Styles: css/lobby-room.css. The page brings the drawings (`#pg-badge-scene`, `#room-rule-0` ...).
import { clockLabel } from './clocktext.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };

const PERSON = '<svg width="55%" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3"><circle cx="24" cy="14" r="8"/><path d="M8 41a16 16 0 0 1 32 0"/></svg>';
export function face(s, className) {                                                 // the player's picture, else the letter of the name; an empty seat = the outline of a person
  const portrait = el('span', { className });
  portrait.setAttribute('aria-hidden', 'true');
  if (s && s.username) {
    portrait.textContent = Array.from(s.username)[0].toUpperCase();
    if (s.avatar_url) {                                                 // (the picture lies on the letter: a picture that is gone shows the letter)
      const img = el('img', { src: s.avatar_url, alt: '' });
      img.onerror = () => img.remove();
      portrait.append(img);
    }
  } else portrait.innerHTML = PERSON;
  return portrait;
}

/** A seat with its player: the picture, "Seat 1", "name (elo)" and a line of text below; `s.account_id` = somebody sits there (the dot: `s.online`). The caller adds the button. */
export function drawSeat(s, line) {
  const seat = el('article', { className: 'place' + (s.index ? ' second' : '') });
  const portrait = face(s, 'portrait');
  if (s.account_id) {
    const presence = el('span', { className: s.online ? 'presence online' : 'presence' });
    presence.setAttribute('aria-label', s.online ? 'Online' : 'Away');
    portrait.append(presence);
  }
  const identity = el('div', { className: 'identity' },
    el('small', {}, 'Seat ' + (s.index + 1)),
    el('strong', {}, s.username || 'Open seat', ...(s.elo != null ? [el('span', { className: 'elo' }, ' (' + s.elo + ')')] : [])),
    el('span', {}, line || '\u00a0'));                // (the line is kept when it is empty, so both seats look alike)
  seat.innerHTML = '<svg class="land" aria-hidden="true" viewBox="0 0 270 80" preserveAspectRatio="none"><use href="#pg-badge-scene"/></svg>';
  seat.append(portrait, identity);
  return seat;
}

/** The settings as tiles (`#ruleset`, `#mode-label`). `view` = the lobby's view; the series lobby gives the same fields and, for a map rule of its own, `map_text`. */
export function drawRules(view) {
  const mode = view.mode;
  const map = view.room ? 'Map ' + view.room : view.map || (view.ark_map && view.ark_map !== 'choose' ? 'Map ' + view.ark_map : '');
  const selection = view.map_text || map || (view.ark_map === 'choose' || mode === 'free-select' ? 'Each player chooses' :
    mode === 'original' ? 'Standard maps' : 'Random · mirrored');
  const options = view.map_options || {};
  const alternate = { include: '1–8 and 1a–8a', replace: '1a–8a' };
  const enabled = value => value ? 'Enabled' : 'Disabled';
  const fields = [
    ['Clock', view.time_control ? clockLabel(view.time_control) : 'Untimed', '#ffab72', 0],
    ['Ranking', view.rated ? 'Rated' : 'Friendly', '#f4d27a', 1],
    ['Expansion', view.marine_worlds ? 'Marine Worlds' : 'Base', '#8fc6f0', 2],
    ['Promo Cards', enabled(view.promo_cards), '#f0a0ea', 8],
    ['Map selection', selection, '#7fe0cf', 4],
    ['Alternate maps', alternate[options.alt] || '1–8', '#b5e37a', 5],
    ['Map Pack 1', enabled(options.pack1), '#b8a4f5', 6],
    ['Map Pack 2', enabled(options.pack2), '#ff8fa3', 7],
  ];
  if (view.room) fields.splice(5);                                                  // (one map: no pool)
  if (view.scavenge) {                                                              // (the original game brings the maps and the cards with it)
    const link = el('a', { href: /^\d+$/.test(view.scavenge.table_id) ? 'https://boardgamearena.com/table?table=' + view.scavenge.table_id : '/end.html?game=' + view.scavenge.table_id, target: '_blank', rel: 'noopener' }, '#' + view.scavenge.table_id);
    fields.splice(3, 5, ['Original game', link, '#7fe0cf', 4], ...(view.scavenge.date ? [['Played', view.scavenge.date, '#b5e37a', 0]] : []));
  }
  if (view.scavenge && !view.scavenge.players.length) fields.splice(2, 1);           // (only its id is known until the log is here)
  if (view.peaceful) fields.push(['Peaceful', 'Enabled', '#f5a3c0', 3]);          // (only named when it is on)
  if (options.bdw) fields.push(['BDW maps', 'Enabled', '#9fe3c0', 7]);
  $('mode-label').textContent = view.mode_label;
  document.querySelector('.modeArt').classList.toggle('hexes', !!view.scavenge);          // (Scavenging has one row of settings, too low for the map: three hexes that get their colours back, as on its card in the playground)
  $('ruleset').replaceChildren(...fields.map(([label, value, color, icon]) => {
    const rule = el('div', { className: 'rule' });
    rule.style.setProperty('--t', color);
    rule.innerHTML = '<svg aria-hidden="true" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><use href="#room-rule-' + icon + '"/></svg>';
    rule.append(el('div', {}, el('dt', {}, label), el('dd', {}, value)));
    return rule;
  }));
}
