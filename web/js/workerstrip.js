// [module] The setting "Show workers on association board" (Board tab, settings.js; owner 2026-12-24, off by default): the donation column of the association board becomes two parts,
// like the paper strip beside BGA's board. On top a sheet of lined paper with every player's available workers (the size they have on the tasks), below it the price of the next donation and how
// often each player has donated. While the pointer is on the column (a tap on a touch screen) the normal donation column of the board is there instead, in the same place and size. association.js draws nothing of it while the
// setting is off. Units: the 2000 x 591 of the association board; the column is W x H.
import { S } from './state.js';
import { seatRawColor, svg } from './util.js';
import { pieceUrl, workerScale, workerUrl } from './icons.js';
import { seatOrder } from './pov.js';

const W = 316, H = 591, PAPER_H = 390;
const ART = (name) => '/assets/donations/' + name + '.webp?v=1';          // the printed price tiles and the "1x / Association II" of the board, cut out of its picture
const COST = [2, null, 5, null, 7, null, 10, 12];                          // association_0_k -> money (1, 3, 5 are blocked in a 2 player game, 7 is the endless one)
const INK = '#251f2b', LINE = '#3d474d';
const OPEN_MS = 120;                                                       // the pointer has to rest this long, so that passing over the column opens nothing

const rect = (x, y, width, height, fill, extra = {}) => svg('rect', { x, y, width, height, fill, ...extra });
const image = (href, x, y, width, height, extra = {}) => svg('image', { href, x, y, width, height, ...extra });
const text = (t, x, y, size, extra = {}) => { const e = svg('text', { x, y, class: 'wsnum', style: 'font-size:' + size + 'px', ...extra }); e.textContent = t; return e; };
const cube = (seat, x, y, size, extra = {}) => image(pieceUrl('cubes', seatRawColor(seat)), x - size / 2, y - size * .527, size, size, extra);
const donated = (p) => p.tokens.filter((t) => /^association_0_\d$/.test(t.location));

function defs() {
  const d = svg('defs'), winter = S.winterTheme;                           // (the Winter theme: ice-blue paper)
  const grad = (id, ...stops) => { const g = svg('linearGradient', { id }); for (const [offset, c, o = 1] of stops) g.append(svg('stop', { offset, 'stop-color': c, 'stop-opacity': o })); return g; };
  const p = svg('pattern', { id: 'ws-lined', width: 40, height: 29, patternUnits: 'userSpaceOnUse' });
  p.append(rect(0, 0, 40, 29, winter ? '#e2eef8' : '#eff2f3'), rect(0, 26, 40, 2.4, winter ? '#b3cbe0' : '#c3d0d8'));
  d.append(p, grad('ws-shade', [0, '#2b3a42', .16], [.07, '#2b3a42', 0], [.94, '#2b3a42', 0], [1, '#2b3a42', .12]),
    grad('ws-dark', [0, '#cfa2c4'], [.35, '#daaed1'], [1, '#dcabcf']), grad('ws-light', [0, '#dfc2d7'], [.35, '#e9cde1'], [1, '#eacfe2']));
  return d;
}

// a player's available workers in one row round (W / 2, cy); four of them move together until they fit
function freeWorkers(root, seat, n, cy) {
  const k = workerScale(), w = 92 * k, h = w * 277 / 282, seen = 92 * (k > 1 ? 1.25 : 1);          // (`seen`: the drawn part; the snowmen's picture keeps room for its glow, icons.js)
  const step = n > 1 ? Math.min(seen + 6, (W - 18 - seen) / (n - 1)) : 0;
  for (let i = 0; i < n; i++) root.append(image(workerUrl(seat), W / 2 + (i - (n - 1) / 2) * step - w / 2, cy - h / 2, w, h, { 'data-wfree': seat }));
}
// "2x" and the cube of every player
function tally(root, st, seats, cy) {
  seats.forEach((seat, i) => {
    const x = W / 2 + (i - (seats.length - 1) / 2) * 150;
    root.append(text(donated(st.players[seat]).length + 'x', x - 39, cy + 16, 47, { 'data-dcount': seat }), cube(seat, x + 33, cy, 68, { 'data-dcube': seat }));
  });
}

// the donation column as it is without the setting (association.js): the printed board with the cubes on it, in the same place and size, over the paper and the prices
function plainColumn(st, seats, boardUrl, cells, blocked) {
  const g = svg('svg', { class: 'wsfold', x: 0, y: 0, width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, overflow: 'hidden' });
  const cubeOn = (k, colour) => g.append(image(pieceUrl('cubes', colour), cells[k][0] - 37, cells[k][1] - 39, 74, 74));
  g.append(image(boardUrl, 0, 0, 2000, 591));
  for (const k of [1, 3, 5]) cubeOn(k, blocked);
  for (const seat of seats) for (const d of donated(st.players[seat])) cubeOn(Number(d.location.slice(-1)), seatRawColor(seat));
  return g;
}

let shut = null;                                                           // takes the normal column away again
document.addEventListener('pointerdown', (e) => { if (shut && e.pointerType !== 'mouse' && !e.target.closest('.wscol')) shut(); });

// the column for `associationBoard` (association.js): `root` its svg, `cells` the places of the printed donation cells, `blocked` the colour of the neutral cubes
export function workerStrip(root, st, boardUrl, cells, blocked) {
  shut = null;
  const seats = seatOrder().filter((s) => st.players[s]), g = svg('g', { class: 'wscol' });
  g.append(defs(), rect(0, 0, W, PAPER_H, 'url(#ws-lined)'), rect(0, 0, W, PAPER_H, 'url(#ws-shade)'));
  seats.forEach((seat, i) => freeWorkers(g, seat, st.players[seat].tokens.filter((t) => t.type === 'worker' && t.location === 'reserve').length, seats.length > 1 ? 100 + i * 190 : PAPER_H / 2));
  const taken = new Set(st.players.flatMap((p) => donated(p).map((t) => Number(t.location.slice(-1))))), next = [0, 2, 4, 6].find((k) => !taken.has(k)) ?? 7;
  g.append(rect(0, PAPER_H, W, 103, 'url(#ws-dark)'), rect(0, 493, W, 98, 'url(#ws-light)'), rect(0, PAPER_H - 2, W, 5, LINE),
    image(ART('onex'), 24, 401, 122, 84, { preserveAspectRatio: 'none' }), image(ART('p' + COST[next]), 172, 403, 126, 78.6, { preserveAspectRatio: 'none' }));
  tally(g, st, seats, 543);
  let fold = null, wait = 0;
  const open = () => { clearTimeout(wait); if (fold || !g.isConnected) return; fold = plainColumn(st, seats, boardUrl, cells, blocked); g.append(fold); shut = close; };
  const close = () => { clearTimeout(wait); if (fold) fold.remove(); fold = null; shut = null; };
  g.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') { clearTimeout(wait); wait = setTimeout(open, OPEN_MS); } });
  g.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') close(); });
  g.addEventListener('click', (e) => { if (e.pointerType && e.pointerType !== 'mouse') { if (fold) close(); else open(); } });
  root.append(g);
}
