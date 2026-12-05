// [module] Park Nova: what moves on the Adventure Playground. The roundabout turns (one turn in ROUND_TURN s), the bush-log
// seesaw rocks from stump to stump (SEESAW_CYCLE s, resting a moment on each), the tyre swing sways under its limb in the wind.
// The roundabout and the seesaw are painted frame sequences in a grid (scripts/park_render/playground/paint_equipment.py):
// a frame is shown by moving the viewBox of a nested <svg> over the grid. The swing is one picture turned about the knot of
// its rope. The elements carry their grid in data-* (landing.js PLAYGROUND_EQUIP, PLAYGROUND_SWING). The roundabout's frames are
// only its rails and hub (they look the same every quarter turn); its coloured deck is one picture under them, turned to the
// frame's angle by its transform (pg-roundabout-deck, the same deckMatrix as landing.js). The spring riders (pg-rider-*) are
// frame grids too, from nose up to nose down (RIDER_AMP degrees): each rocks at its own pace, a little livelier now and then,
// as if a child were riding it, but only after a click on it (RIDE_SECONDS, then it settles level again); its shadow (pg-rider-*-shadow) follows frame for frame.
const ROUND_TURN = 4.5;      // seconds per full turn: brisk, but slow enough to hop on
const SEESAW_CYCLE = 3.8;    // seconds for down-up-down
const SWING_SWAY = 3.2;      // seconds for one sway of the tyre
const RIDER_AMP = 7;         // degrees of the riders' first and last frame
const RIDES = [{ p: 1.25, o: 0, a: 6.2 }, { p: 1.45, o: 2.1, a: 5.4 }, { p: 1.1, o: 4.0, a: 6.6 }];   // period s, phase, degrees
const RIDE_SECONDS = 5;      // a click sets a rider rocking for this long, easing in and out

function deckMatrix(deg, d) {
  const g = deg * Math.PI / 180, c = Math.cos(g), s = Math.sin(g), m = 3 * d.k * 2 * d.Rt / d.T;
  const ux = c + .46 * s, uz = -s + .46 * c, vx = -.3 * s, vz = -.3 * c;
  return `matrix(${(m * ux).toFixed(5)} ${(m * vx).toFixed(5)} ${(m * uz).toFixed(5)} ${(m * vz).toFixed(5)} `
    + `${(-d.Rt * 3 * d.k * (ux + uz) - 3 * d.u0 - d.cx).toFixed(3)} ${(-d.Rt * 3 * d.k * (vx + vz) + 3 * (-d.k * d.hd - d.v0) - d.cy).toFixed(3)})`;
}

function turnDeck(el, deg) {
  if (el._deg === deg) return;
  el._deg = deg;
  if (!el._d) { const s = el.dataset; el._d = { T: +s.t, Rt: +s.rt, k: +s.k, hd: +s.hd, u0: +s.u0, v0: +s.v0, cx: +s.cx, cy: +s.cy }; el._img = el.querySelector('image'); }
  el._img.setAttribute('transform', deckMatrix(deg, el._d));
}

function cell(el, k) {
  const d = el.dataset, cols = +d.cols, fw = +d.fw, fh = +d.fh;
  const key = k + ',' + d.n;
  if (el._k === key) return;
  el._k = key;
  el.setAttribute('viewBox', `${(k % cols) * fw} ${Math.floor(k / cols) * fh} ${fw} ${fh}`);
}

export function startPlaygroundMotion({ map, still }) {
  const q = (id) => map.querySelector('#' + id);
  let els = {};
  const refresh = () => {
    els = { round: q('pg-roundabout'), deck: q('pg-roundabout-deck'), saw: q('pg-seesaw'), sawSh: q('pg-seesaw-shadow'), swing: q('pg-swing'),
      riders: [...map.querySelectorAll('svg[id^="pg-rider-"]:not([id$="-shadow"])')].map((el) => [el, q(el.id + '-shadow')]) };
  };
  refresh();
  const seesawFrame = (t) => {
    const n = +(els.saw?.dataset.n || 1);
    const a = Math.max(-1, Math.min(1, 1.22 * Math.sin(2 * Math.PI * t / SEESAW_CYCLE)));   // flat tops: each end rests on its stump
    return Math.round((a + 1) / 2 * (n - 1));
  };
  if (still) {                                                     // reduced motion: the seesaw rests on one stump, nothing moves
    if (els.saw) { cell(els.saw, 0); if (els.sawSh) cell(els.sawSh, 0); }
    for (const [el, sh] of els.riders) { const k = (+el.dataset.n - 1) >> 1; cell(el, k); if (sh) cell(sh, k); }   // riders stand level
    return;
  }
  const t0 = performance.now();
  const rides = new Map();                                         // rider element -> time (ms) of its last click
  const alpha = new Map();                                         // rider element -> its frames' pixels, to tell the animal from the air round it
  const style = document.createElement('style');                   // over a rider the arrow stays (the playground's link area lies under it)
  style.textContent = '#map.on-rider, #map.on-rider * { cursor: var(--cur-arrow, default) !important; }';
  document.head.appendChild(style);
  const load = (el) => {
    if (alpha.has(el)) return; alpha.set(el, null);
    const im = new Image();
    im.onload = () => { try { const c = document.createElement('canvas'); c.width = im.naturalWidth; c.height = im.naturalHeight;
      const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(im, 0, 0); alpha.set(el, g); } catch { /* no pixels: the rider just does not react */ } };
    im.src = el.querySelector('image').getAttribute('href');
  };
  const riderAt = (e) => {                                         // the rider whose painted pixel lies under the pointer, or null
    const pt = map.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
    const m = map.getScreenCTM(); if (!m) return null;
    const p = pt.matrixTransform(m.inverse());
    for (const [el] of els.riders) {
      const x = +el.getAttribute('x'), y = +el.getAttribute('y'), w = +el.getAttribute('width'), h = +el.getAttribute('height');
      if (p.x < x || p.x > x + w || p.y < y || p.y > y + h) continue;
      load(el); const g = alpha.get(el); if (!g) continue;
      const [vx, vy, fw, fh] = el.getAttribute('viewBox').split(' ').map(Number);
      const lx = Math.round(vx + (p.x - x) / w * fw), ly = Math.round(vy + (p.y - y) / h * fh);
      const d = g.getImageData(Math.max(0, lx - 2), Math.max(0, ly - 2), 5, 5).data;
      for (let i = 3; i < d.length; i += 4) if (d[i] > 60) return el;
    }
    return null;
  };
  map.addEventListener('pointermove', (e) => map.classList.toggle('on-rider', !!riderAt(e)));
  map.addEventListener('pointerleave', () => map.classList.remove('on-rider'));
  map.addEventListener('click', (e) => {                           // capture: a click on a rider rocks it and opens nothing else
    const el = riderAt(e); if (!el) return;
    rides.set(el, performance.now()); e.stopPropagation(); e.preventDefault();
  }, true);
  const tick = (now) => {
    if (!els.round || !els.round.isConnected || (els.riders[0] && !els.riders[0][0].isConnected)) refresh();
    const t = (now - t0) / 1000;
    if (els.round) {
      const n = +els.round.dataset.n, k = Math.floor(t / ROUND_TURN * 4 * n);
      cell(els.round, k % n);
      if (els.deck) turnDeck(els.deck, (k % (4 * n)) * 90 / n);      // the deck turns on with the rails, step for step
    }
    if (els.saw) { const k = seesawFrame(t); cell(els.saw, k); if (els.sawSh) cell(els.sawSh, k); }
    els.riders.forEach(([el, sh], i) => {
      const r = RIDES[i % RIDES.length], n = +el.dataset.n;
      const tt = rides.has(el) ? (now - rides.get(el)) / 1000 : RIDE_SECONDS;
      const on = tt < RIDE_SECONDS ? Math.min(1, tt / 0.35) * Math.min(1, (RIDE_SECONDS - tt) / 1.6) : 0;   // ease in, ease out
      const a = on ? on * r.a * (0.85 + 0.15 * Math.sin(tt * 1.3 + r.o)) * Math.sin(2 * Math.PI * tt / r.p) : 0;
      const k = Math.max(0, Math.min(n - 1, Math.round((a / RIDER_AMP + 1) / 2 * (n - 1))));
      cell(el, k); if (sh) cell(sh, k);
    });
    if (els.swing) {
      const d = els.swing.dataset;
      const a = 4.2 * Math.sin(2 * Math.PI * t / SWING_SWAY) + 1.6 * Math.sin(2 * Math.PI * t / 7.9 + 1.3) * (0.6 + 0.4 * Math.sin(t / 5.1));
      els.swing.setAttribute('transform', `rotate(${a.toFixed(2)} ${d.px} ${d.py})`);
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
