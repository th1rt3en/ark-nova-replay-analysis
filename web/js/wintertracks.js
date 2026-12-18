// [module] The winter look of the conservation track and the reputation track (BGA's winter pictures). Only drawn while S.winterTheme is on (shared.js picks them); the regular ones stay as they are.
// Conservation track: BGA's winter picture (arrows to the side bonus spaces, frosted tabs, snow) with its shields, bonus pentagons, fives and the "discard an end of game card" sign painted out (the
// green shields only partly: ours lie on top, bigger), and OUR shields with our numerals, our pentagons, fives, arrow and discard sign drawn on top. It is 207 units high (BGA's picture; the
// regular drawing is 188), the places differ: shield row y 79 (the 0 hangs lower, y 122), pentagon row y 147, the fives y 159, the sign y 160, the side bonuses 93 from the shield (BGA's arrows end there).
// Reputation track: BGA's winter picture with its numerals and the graduation cap painted out; our numerals and our cap on top (the same drawing code as the regular track); BGA's own ticket at the end stays.
import { svg } from './util.js';
import { CT_W, CT_X, INK, arrow, endSign, pentagonShape, shield, smallFive } from './ctrack.js';
import { drawHdBonus } from './bonusart.js';
import { reputationTrackSvg, REP_W, REP_H } from './reptrack.js';

export const WINTER_TRACK_V = '?v=winter20261217c';
export const WCT_H = 207;                                              // 330 * 2000 / 3188
export const WCT_BONUS_DX = 93;                                        // the two random bonus tiles of 5 and 8 lie this far left / right of their shield (regular 110)
export const WCT_SHIELD_Y = (n) => (n === 0 ? 122 : 79);               // centre of the shield of the space n (the 0 hangs below its tab)
export const WCT_CUBE_Y = (n) => (n === 0 ? 116 : 79);                // a cube stands there: as in the regular track the shield's centre (the 0: 6 above it)
export const WCT_PENT_Y = 147, WCT_FIVE_Y = 159, WCT_SIGN_Y = 158;

export function winterConservationSvg() {
  const W = CT_W, H = WCT_H;
  const s = svg('svg', { class: 'ctrack', viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'Conservation track' });
  const defs = svg('defs', {}); s.append(defs);
  const filt = (id, extra, ...kids) => { const f = svg('filter', Object.assign({ id, x: '-10%', y: '-10%', width: '120%', height: '120%', 'color-interpolation-filters': 'sRGB' }, extra)); f.append(...kids); defs.append(f); return f; };
  const m = filt('ctink', {}, svg('feMorphology', { in: 'SourceAlpha', operator: 'dilate', radius: 1.1, result: 'd' }), svg('feFlood', { 'flood-color': INK, 'flood-opacity': .26, result: 'c' }), svg('feComposite', { in: 'c', in2: 'd', operator: 'in', result: 'o' }), svg('feMerge', {}));
  m.lastChild.append(svg('feMergeNode', { in: 'o' }), svg('feMergeNode', { in: 'SourceGraphic' }));
  { const f = filt('ctegink', { x: '-30%', y: '-30%', width: '160%', height: '160%' }, svg('feMorphology', { in: 'SourceAlpha', operator: 'dilate', radius: 2.6, result: 'd' }), svg('feFlood', { 'flood-color': INK, result: 'c' }), svg('feComposite', { in: 'c', in2: 'd', operator: 'in', result: 'o' }), svg('feOffset', { in: 'o', dx: 0, dy: 3, result: 's' }), svg('feMerge', {}));
    f.lastChild.append(svg('feMergeNode', { in: 's' }), svg('feMergeNode', { in: 'o' }), svg('feMergeNode', { in: 'SourceGraphic' })); }
  filt('ctrough', {}, svg('feTurbulence', { type: 'fractalNoise', baseFrequency: '0.09', numOctaves: 2, seed: 5, result: 'n' }), svg('feDisplacementMap', { in: 'SourceGraphic', in2: 'n', scale: 2.6, xChannelSelector: 'R', yChannelSelector: 'G' }));
  s.append(svg('image', { href: '/assets/winter/conservation_track.webp' + WINTER_TRACK_V, x: 0, y: 0, width: W, height: H, preserveAspectRatio: 'none' }));
  const HEX = 86;
  for (const n of [0, 2, 5, 8, 10]) {
    const cx = CT_X(n), sy = WCT_SHIELD_Y(n);
    if (n === 5 || n === 8) arrow(s, [cx, sy + 30], [cx, sy + 40], [cx, WCT_FIVE_Y - 39], 8);
    shield(s, cx, sy, n);
    if (n === 5 || n === 8) smallFive(s, cx, WCT_FIVE_Y);
    if (n === 10) endSign(s, cx, WCT_SIGN_Y);
  }
  for (const [side, name] of [[-1, 'upgrade-card'], [1, 'Worker']]) {      // the fixed bonuses of 2: upgrade an action card, hire a worker
    const cx = CT_X(2) + side * WCT_BONUS_DX, k = HEX / 80;
    pentagonShape(s, cx, WCT_PENT_Y, HEX);
    const art = svg('g', { transform: 'translate(' + (cx - 40 * k) + ' ' + (WCT_PENT_Y - 40 * k) + ') scale(' + k + ')' });
    drawHdBonus(art, name);
    s.append(art);
  }
  return s;
}

// the reputation track: the regular drawing's numerals and cap, on BGA's winter picture instead of the cream frame and the coloured spaces
export function winterReputationSvg() {
  const r = reputationTrackSvg();
  const s = svg('svg', { class: 'reptrack', viewBox: '0 0 ' + REP_W + ' ' + REP_H, preserveAspectRatio: 'none', role: 'img', 'aria-label': 'Reputation track' });
  s.append(svg('image', { href: '/assets/winter/reputation_track.webp' + WINTER_TRACK_V, x: 0, y: 0, width: REP_W, height: REP_H, preserveAspectRatio: 'none' }));
  for (const k of [...r.children]) if (k.tagName === 'text' || k.tagName === 'defs' || k.classList.contains('repcap')) s.append(k);
  return s;
}
