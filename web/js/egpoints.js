// [module] The strip with the points an endgame card would score right now (`points` = { conservation: n, appeal: n, count: n }; `count` = what the card counts, shown first: "7: 2"): the icon of the kind and the number, on the picture of the card (css `.egpts`,
// the last block of parkposter.css). Conservation is always shown (0 too), any other kind only when it is not 0, so a card that scores appeal needs no change here. Used by the Resistance
// lightbox (reveal.js, big cards) and by the endgame cards of the hand dock (dock.js, small cards; the enlarged preview is a picture of its own and has none).
import { el } from './util.js';
import { ICON_IDS, iconUrl } from './icons.js';

const KIND_ICON = { conservation: () => ICON_IDS.conservation, appeal: () => ICON_IDS.appeal };
export function pointsBadge(points) {
  if (!points) return null;
  const kinds = Object.keys(KIND_ICON).filter((k) => points[k] != null && (points[k] || k === 'conservation'));
  if (!kinds.length) return null;
  const b = el('div', 'egpts');
  for (const k of kinds) {
    const pt = el('span', 'pt pt-' + k);
    if (k === kinds[0] && Number.isFinite(points.count)) pt.append(el('b', 'cnt', points.count + ':'));          // ("count: points": what the card counts in the zoo, then what that scores; owner 2026-12-24)
    const ic = el('img'), id = KIND_ICON[k]();
    pt.append(el('b', '', points[k]));                                       // (the number, then its icon; owner 2026-12-24)
    if (id) { ic.src = iconUrl(id); ic.alt = k; ic.draggable = false; pt.append(ic); }
    b.append(pt);
  }
  b.title = Number.isFinite(points.count) ? 'What this card counts now: the points it scores' : 'Points this card scores now';
  return b;
}
