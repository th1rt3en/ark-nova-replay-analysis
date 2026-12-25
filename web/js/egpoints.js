// [module] The strip on an endgame card (`points` = { conservation: n, appeal: n, count: n }, what the card would score right now): at the left what the card counts in the zoo with
// the card's own icon ("14" and an empty space), at the right the points with their shield; both halves are centred by what is drawn (css `.egpts`, parkposter.css). A card that gives 1
// point for each has no count: it would say the same number twice. Conservation is always shown (0 too), any other kind only when it is not 0, so a card that scores appeal needs no change
// here. Used by the Resistance lightbox (reveal.js, big cards) and by the endgame cards of the hand dock (dock.js, small cards; the enlarged preview is a picture of its own and has none).
import { el } from './util.js';
import { S } from './state.js';
import { ICON_IDS, iconUrl } from './icons.js';

const KIND_ICON = { conservation: () => ICON_IDS.conservation, appeal: () => ICON_IDS.appeal };
const EACH = ['F004', 'F009', 'F017'];                                       // 1 point for each: Architectural, Diverse Species, International; in Marine Worlds Large Animal (F001) too
const LEFT = [33, 84, 33, 33, 16, 33, 33, 33, 33, 33], RIGHT = [28, 26, 43, 28, 25, 28, 28, 32, 25, 28];      // the empty room of the digits 0-9 beside what is drawn (Park Num, 1/1000 em)
function number(n) {
  const t = String(n), b = el('b', '', t);
  b.style.margin = '0 -' + (RIGHT[t.at(-1)] || 0) / 1000 + 'em 0 -' + (LEFT[t[0]] || 0) / 1000 + 'em';
  return b;
}
function half(cls, n, src, alt) {
  const pt = el('span', 'pt ' + cls), ic = el('img');
  ic.src = src; ic.alt = alt; ic.draggable = false;
  pt.append(number(n), ic);
  return pt;
}
export function pointsBadge(points, key) {
  if (!points) return null;
  const kinds = Object.keys(KIND_ICON).filter((k) => points[k] != null && (points[k] || k === 'conservation'));
  if (!kinds.length) return null;
  const b = el('div', 'egpts');
  if (Number.isFinite(points.count) && /^F\d{3}$/.test(key || '') && !EACH.includes(key) && !(key === 'F001' && S.replay?.marine_worlds))
    b.append(half('pt-count', points.count, '/endgame_icons/' + (S.winterTheme ? 'ice/' : '') + key + '.webp', ''));
  for (const k of kinds) b.append(half('pt-' + k, points[k], iconUrl(KIND_ICON[k]()), k));
  return b;
}
