// [module] The price of an animal after the discounts (setting "Apply discounts to animals", S.applyDiscounts): the card keeps its picture and its printed price, which is crossed out, with the new price beside it.
// The rule is the engine's `animals_action.cost` without the display folder and the bonuses of an action in progress: the card price - 3 per partner zoo icon of the animal's continents
// (a continent icon counts once per icon on the card), - 3 with the sponsor Expert in Small Animals (S229, size 1-2), - 4 with Expert in Large Animals (S230, size 4-5), never below 0.
// The badges (web/price_badges/<n>.webp, geometry.json) are made from BGA's money icon by scripts/cardgen/shoot.mjs; the box of a card's badge is `pbox` of its catalog entry (fractions of the card).
import { PLAY, S } from './state.js';

const CONTINENTS = new Set(['africa', 'europe', 'asia', 'americas', 'australia']);

// The display belongs to nobody: its prices are those of the player who looks at it, whoever's turn it is: the own seat in a live game (S.pov is null there), else the point of view on show.
// A spectator of a live game has neither and sees the printed prices (owner 2026-12-26).
const isSeat = (s) => s === 0 || s === 1;
const displaySeat = () => (PLAY && S.play && isSeat(S.play.seat) ? S.play.seat : isSeat(S.pov) ? S.pov : null);

// the discounted price of animal `key` for seat `seat` (the seat whose partner zoos and sponsors count), or null when it is the printed price / the setting is off / the card is no animal
export function discounted(seat, key) {
  if (!S.applyDiscounts || !S.replay || !S.replay.steps[S.step]) return null;
  const c = S.replay.cards[key];
  if (!c || c.type !== 'animal' || typeof c.price !== 'number' || !c.pbox) return null;
  const st = S.replay.steps[S.step].state;
  const s = seat === 'display' ? displaySeat() : seat;
  const p = st.players && st.players[s];
  if (!p) return null;
  const zoos = {};
  for (const t of p.tokens || []) if (t.type.startsWith('partner-')) { const k = t.type.slice(8).toLowerCase(); zoos[k] = (zoos[k] || 0) + 1; }
  let price = c.price;
  for (const tag of c.tags || []) if (CONTINENTS.has(tag)) price -= 3 * (zoos[tag] || 0);
  const sponsors = p.sponsors || [];
  if (sponsors.includes('S229') && c.size <= 2) price -= 3;
  if (sponsors.includes('S230') && c.size >= 4) price -= 4;
  price = Math.max(0, price);
  return price === c.price ? null : price;
}

// The reduced price as on BGA (owner 2026-12-24): the printed badge stays, darkened and crossed out, and the grey price field is longer for a second badge with the price to pay. Two pictures over the
// card: the field with the line (web/price_badges/reduced.svg) and the new badge. Their boxes [x, y, w, h] as fractions of the card, from the box of the printed badge (50 x 50 px at (17, 74) in BGA's
// styles, so they shrink with the smaller price field of the animals with 3 requirements): the picture is 152 x 80 px at (0, 60), the new badge 63 px to the right of the printed one.
const boxes = ([x, y, w, h]) => ({ field: [x - 17 * w / 50, y - 14 * h / 50, 152 * w / 50, 80 * h / 50], badge: [x + 63 * w / 50, y, w, h] });
const FIELD = '/price_badges/reduced.svg', badgeSrc = (price) => '/price_badges/' + price + '.webp';
// both for a card on the table (<img>s in % of the card, so they follow every card size)
export function priceBadge(key, price) {
  const at = boxes(S.replay.cards[key].pbox), out = document.createDocumentFragment();
  for (const [src, [x, y, w, h]] of [[FIELD, at.field], [badgeSrc(price), at.badge]]) {
    const b = document.createElement('img');
    b.className = 'cprice'; b.alt = ''; b.draggable = false; b.src = src;
    b.style.cssText = `left:${x * 100}%;top:${y * 100}%;width:${w * 100}%;height:${h * 100}%`;
    out.append(b);
  }
  return out;
}

// the large card of the hover preview with the same two pictures drawn into it (a canvas, so the enlarged picture is one image as before): `src` + '#price=N:x,y,w,h' -> a blob URL (kept per card and price)
const MADE = new Map();
export function withPrice(src, done) {
  const m = /^(.*)#price=(\d+):([\d.]+),([\d.]+),([\d.]+),([\d.]+)$/.exec(src);
  if (!m) { done(src); return; }
  if (MADE.has(src)) { done(MADE.get(src)); return; }
  const [, base, price, x, y, w, h] = m;
  const card = new Image(), field = new Image(), badge = new Image(), at = boxes([+x, +y, +w, +h]);
  let n = 0;
  const go = () => {
    if (++n < 3) return;
    const cv = document.createElement('canvas'); cv.width = card.naturalWidth; cv.height = card.naturalHeight;
    const g = cv.getContext('2d'); g.drawImage(card, 0, 0);
    for (const [img, [bx, by, bw, bh]] of [[field, at.field], [badge, at.badge]]) g.drawImage(img, bx * cv.width, by * cv.height, bw * cv.width, bh * cv.height);
    cv.toBlob((blob) => { const u = URL.createObjectURL(blob); MADE.set(src, u); done(u); }, 'image/webp', 0.95);
  };
  card.onload = field.onload = badge.onload = go;
  card.onerror = field.onerror = badge.onerror = () => done(base);
  card.src = base; field.src = FIELD; badge.src = badgeSrc(price);
}
export const priceSrc = (base, key, price) => (price == null ? base : base + '#price=' + price + ':' + S.replay.cards[key].pbox.join(','));
