// [module] Tiny DOM / SVG helpers ($, el, svg, title, section) and colour helpers used by every module.
import { S } from './state.js';

export const $ = (id) => document.getElementById(id);
export const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

// The multi-word conservation projects, as the cards write them (BGA's log writes them in sentence case: "Blue mountains national park"); the small words of a name stay in lower case ("Release of Patents").
const PROJECT_NAMES = ['Species Diversity', 'Habitat Diversity', 'Bavarian Forest National Park', 'Yosemite National Park', 'Angthong National Park', 'Serengeti National Park', 'Blue Mountains National Park', 'Low Mountain Range', 'Bamboo Forest', 'Sea Cave',
  'Predator Management Plan', 'Bird Management Plan', 'Reptile Management Plan', 'Herbivore Management Plan', 'Sea Animal Management Plan', 'Primate Management Plan'];
const PROJECT_RE = new RegExp('\\b(' + PROJECT_NAMES.join('|') + ')\\b', 'gi'), PROJECT_BY = Object.fromEntries(PROJECT_NAMES.map((n) => [n.toLowerCase(), n]));
const SMALL_WORD_RE = /(?<=[^\s(] )(?:The|In|On|Of|And|Or|For|To|At|By|A|An)(?= \S)/g;          // (a name never starts with one; "Map A" ends with the A: it stays)
const lowerSmall = (s) => s.replace(SMALL_WORD_RE, (w) => w.toLowerCase());
// ---- card helpers ---------------------------------------------------------------------------------------------
// How the frontend writes card names, wherever they come from (BGA's log, the engine, the card data): the five breeding programs as titles ("Bird Breeding Program", BGA writes
// "Bird breeding program"), "(Domestic) Goat", "WAZA" in capitals, "Horsfield's" (not Python's .title() "Horsfield'S"), "on" / "in" / "the" in lower case in the Expert and Conference sponsors ("Expert on the Americas", "Conference in ...") and BGA's typo "Assignement" corrected. Only the text shown
// is changed: the steps' labels keep BGA's words (the parsers read those), so call this where text is put on the page (log-labels.js `labelNode`, `title` below).
export const niceNames = (s) => String(s).replace(PROJECT_RE, (m) => PROJECT_BY[m.toLowerCase()]).replace(/\bRelease Of Patents\b/gi, 'Release of Patents').replace(/\b(Bird|Predator|Reptile|Herbivore|Primate) breeding program\b/gi, (m, t) => t[0].toUpperCase() + t.slice(1).toLowerCase() + ' Breeding Program')
  .replace(/\(domestic\) goat\b/gi, '(Domestic) Goat').replace(/\bwaza\b/gi, 'WAZA').replace(/\bBird-Of-Paradise\b/g, 'Bird-of-paradise').replace(/\b(Expert|Conference) (On|In)( The)?\b/g, (m, a, w, t) => a + ' ' + w.toLowerCase() + (t ? ' the' : '')).replace(/\bAssignement\b/g, 'Assignment').replace(/([a-z])'S\b/g, "$1's");
export const title = (s) => niceNames(lowerSmall(String(s).toLowerCase().replace(/(^|[\s(-])(\w)/g, (m, a, b) => a + b.toUpperCase())));     // (a capital also after "(": "(Domestic) Goat")
export const section = (heading, node, cls) => {
  const s = el('div', cls || 'sect');
  s.append(el('h3', '', heading), node);
  return s;
};

// ---- zoo board ------------------------------------------------------------------------------------------------
const SVG = 'http://www.w3.org/2000/svg';
export const svg = (tag, attrs) => {
  const e = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  return e;
};

// ---- association board ----------------------------------------------------------------------------------------
// Slot positions in the 2000x591 rendering of web/assets/association_board_*.webp (the PNGs are 3335x986, scaled 0.6).
// A player's colour: BGA's own colour of that player from the log (`players[].color`). BGA's white (all channels >= 235) is shown as a mid grey (WHITE_AS) instead: the white
// font of the info box header and the pale paper of the panels would swallow a white player. `seatRawColor` is the colour as BGA has it (the worker picture is chosen with it).
const WHITE_AS = '#767c82';          // (white font on it: contrast 4.4:1; clearly lighter and cooler than BGA's own dark grey 5a5856)
export const seatRawColor = (seat) => (S.replay.players[seat] && S.replay.players[seat].color) || ['#c0392b', '#2980b9'][seat];
export const seatColor = (seat) => {
  const c = seatRawColor(seat), m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(c || '');
  return m && Math.min(...[1, 2, 3].map((i) => parseInt(m[i], 16))) >= 235 ? WHITE_AS : c;
};
// A player's colour as TEXT on the pale paper (names in the move bar, the action choices, the hand tray): a light colour (yellow, grey) is darkened step by step until it
// has a contrast of 4.5:1 with the paper, a dark one stays as it is.
const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
const luminance = (hex) => { const m = [1, 3, 5].map((i) => lin(parseInt(hex.slice(i, i + 2), 16))); return 0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]; };
// the name a prompt shows for a seat: "You" for the viewer's own seat in a live game, the player's name for the opponent and for spectators
export const seatName = (seat) => (S.play && S.play.seat === seat && S.play.seat !== null ? 'You' : (S.replay.players[seat] || {}).name || 'A player');
export const onColour = (c) => {                                         // ink or white text, whichever reads better on the colour `c` (#rrggbb)
  const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(c || ''); if (!m) return '#fff';
  const l = [1, 2, 3].map((i) => { const v = parseInt(m[i], 16) / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2] > 0.4 ? '#17262B' : '#fff';
};
const PAPER = '#F8EDCB';
export const seatText = (seat, target = 4.5) => {                  // `target`: the contrast with the paper: 4.5 for names (small text), 3 for the big bold numbers of the Type view (move-hover.js)
  const c = seatColor(seat);
  if (!/^#[0-9a-f]{6}$/i.test(c || '')) return c;
  for (let t = 0; t <= 0.9; t += 0.05) {
    const m = mix(c, '#000000', t);
    if ((luminance(PAPER) + 0.05) / (luminance(m) + 0.05) >= target) return m;
  }
  return '#000000';
};
export const mix = (hex, other, t) => {
  const a = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const b = [1, 3, 5].map((i) => parseInt(other.slice(i, i + 2), 16));
  return '#' + a.map((v, i) => Math.round(v + (b[i] - v) * t).toString(16).padStart(2, '0')).join('');
};
