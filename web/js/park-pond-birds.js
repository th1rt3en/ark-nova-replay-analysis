/* Park Nova: the pond birds of the start page (web/index.html, started by web/js/landing.js): one pelican that lives in the
   pond and goes ashore now and then, and three mallards that swim in the pond and up the creek and leave the water more
   readily, always staying near it. The birds are the rigged 3D birds of pond-pelican.js (the pond lab, web/pond_lab.html).

   Drawing: one WebGL renderer draws each bird into its own small canvas inside an SVG <foreignObject>, which is moved
   through the park's depth-sorted items (g[data-walk-depth], like the emus of park-emu-walk.js), so whatever stands in
   front of a bird covers it. What lies flat (shadows, the ring at the waterline, wakes) is drawn by a second renderer
   into one canvas over the water and the ground, under everything that stands. The foreignObjects are in park units, so
   the stage's zoom and drag move them; their canvases follow the zoom's resolution (at most 4 pixels per park unit).
   The birds that changed are drawn side by side into the WebGL canvas and then copied all at once (one wait for the
   graphics card a frame), as ImageBitmaps into 'bitmaprenderer' canvases (2D canvases where that is missing); a nearly
   still bird that has not moved by a third of a pixel keeps its canvas. At most about 60 pictures a second; the flat
   layer only when something on it changed. Nothing is drawn while the pond is off screen (IntersectionObserver) or the
   tab is hidden, or while a WebGL context is lost; with reduced motion the birds keep still.

   Behaviour: every bird follows a route to a goal and only picks the next goal when it gets there; between goals it may
   rest (floating or standing, turning slowly now and then). Routes are planned (A*) on a grid of the water and the banks
   round the stones and lily pads, the jetty, the bank plants and whatever stands, with room for the bird's size, and
   round the other birds; on the way a bird passes another beside it, and when two meet head on the one later in the
   list waits (the pelican has right of way), planning a new way if it has to wait long. Depth: assets/pond-depth.json (scripts/park_render/pond_birds/build_pond_depth.py): distance from
   the bank per park unit -> depth (park units, at most 22). */
import * as THREE from './lib/three.module.min.js';
import { Pelican, loadPelicanAssets } from './pond-pelican.js?v=park5';

const ELEV = 28 * Math.PI / 180, SIN = Math.sin(ELEV), COS = Math.cos(ELEV);   // the park's view from above, as in the lab
const toW = (x, y) => new THREE.Vector3(x, 0, y / SIN);                       // park point -> world (ground)
const NS = 'http://www.w3.org/2000/svg', XH = 'http://www.w3.org/1999/xhtml';
const REGION = [-90, 250, 570, 1095];          // where the birds can be (with their wakes): the flat layer covers it
const rnd = (a, b) => a + Math.random() * (b - a);
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/* what each bird does, how fast (park units / s), how much room it needs (park units: from obstacles, from other birds)
   and how far it goes */
const CAST = [
  { species: 'pelican', at: [300, 965], heading: Math.PI,
    swimDepth: 16, speed: { swim: 45, wade: 15, walk: 16 }, box: [94, 70, 53], clear: 12, body: 24, radius: 10,
    // at these speeds: quicker to speed up, brake and turn than in the lab (internal units of the bird, rad / s)
    acc: { swim: 18, walk: 10 }, turn: { walk: 1.1, swim: 2.4, accWalk: 3, accSwim: 6 }, bend: { swim: 0.6, walk: 0.3 },
    // cruise, rest; ashore rarely: at most every 3 minutes, then only now and then
    choose: (b) => (b.since > 180 && Math.random() < 0.1 ? 'ashore' : 'cruise'),
    restP: 0.18, cruise: [80, 260], shore: 45, stroll: 28, rest: [3, 7], stand: [8, 18] },
  ...[[262, 950, 0.3], [330, 1000, 2.6], [150, 760, -1.6]].map(([x, y, h]) => ({
    species: 'mallard', at: [x, y], heading: h,
    // (walking faster than 7.5, the short legs could not keep up)
    swimDepth: 7.5, speed: { swim: 40, wade: 9, walk: 8.5, creek: 16 }, box: [40, 36, 25], clear: 4, body: 10, radius: 4,
    acc: { swim: 40, walk: 24 }, turn: { walk: 2.2, swim: 4, accWalk: 6, accSwim: 14 }, bend: { swim: 0.6, walk: 0.4 },   // on land: as tested in the lab (the feet keep up)
    gait: { swing: 0.15, step: 0.5, stepK: 0.07 },         // a hurried waddle: quicker, shorter steps, so the feet keep up
    // paddle about, travel the creek, go ashore often, rest
    choose: (b) => { const r = Math.random(); return r < 0.52 ? 'cruise' : r < 0.78 ? 'creek' : 'ashore'; },
    restP: 0.15, cruise: [50, 200], shore: 55, stroll: 30, rest: [2, 6], stand: [4, 10] })),
];

export async function startPondBirds({ map, channel, still = false, base = '/assets/' }) {
  const glCanvas = document.createElement('canvas'), flatCanvas = document.createElementNS(XH, 'canvas');
  let gl, flatGl;
  try {
    gl = new THREE.WebGLRenderer({ canvas: glCanvas, alpha: true, antialias: true });   // copied in the same task: no need to keep the picture
    flatGl = new THREE.WebGLRenderer({ canvas: flatCanvas, alpha: true, antialias: true });
  } catch (e) { return false; }                                   // no WebGL: no birds
  for (const r of [gl, flatGl]) { r.setClearColor(0x000000, 0); r.setPixelRatio(1); }

  const [D, pelicanAssets, mallardAssets] = await Promise.all([
    fetch(base + 'pond-depth.json').then((r) => r.json()),
    loadPelicanAssets(base + 'pond_lab/', { species: 'pelican' }),
    loadPelicanAssets(base + 'pond_lab/', { species: 'mallard' }),
  ]);
  const depthAt = depthField(D);
  const shared = {
    L: { value: new THREE.Vector3(-0.62, 0.74, 0.16).normalize() },
    V: { value: new THREE.Vector3(0, SIN, COS) },
    waterY: { value: 0 },
  };
  const birdScene = new THREE.Scene(), flatScene = new THREE.Scene();
  const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 4000);

  // the birds' drawing surfaces in the park
  const all = [...map.querySelectorAll('[data-walk-depth]')], scene = all[0]?.parentNode;
  if (!scene) return false;
  const depthItems = all.filter((n) => n.parentNode === scene).map((node) => ({ node, ground: Number(node.dataset.walkDepth) }))
    .sort((a, b) => a.ground - b.ground);
  const deco = [...scene.children].find((el) => el.classList.contains('deco'));
  const flatFo = foreign(REGION[0], REGION[1], REGION[2] - REGION[0], REGION[3] - REGION[1], flatCanvas);
  scene.insertBefore(flatFo, scene.querySelector('#emuloop') || depthItems[0].node);

  /* ---------------- the ground plan: where a bird may swim and walk ----------------
     A grid of CELL park units over REGION. Blocked: stones and lily pads in the water (pond-depth.json `o`), the jetty,
     the plants on the banks, the ground under whatever stands (its ground line back by part of its height), the park's
     edges and the hedge. `room` = distance (park units) from the nearest blocked cell; a bird needs room >= its `clear`. */
  const CELL = 3, GW = Math.ceil((REGION[2] - REGION[0]) / CELL), GH = Math.ceil((REGION[3] - REGION[1]) / CELL);
  const cx = (i) => REGION[0] + (i + 0.5) * CELL, cy = (j) => REGION[1] + (j + 0.5) * CELL;
  const cellOf = (x, y) => { const i = Math.floor((x - REGION[0]) / CELL), j = Math.floor((y - REGION[1]) / CELL); return i < 0 || j < 0 || i >= GW || j >= GH ? -1 : j * GW + i; };
  const depthC = new Float32Array(GW * GH), blocked = new Uint8Array(GW * GH);
  const obst = bytes(D.o), rawD = bytes(D.d);
  const rects = [];                                        // [x0, y0, x1, y1] of the ground under standing things
  for (const { node, ground } of depthItems) {
    let bb; try { bb = node.getBBox(); } catch (e) { continue; }
    if (bb.width > 0) rects.push([bb.x - 4, ground - clamp(bb.height * 0.4, 12, 90), bb.x + bb.width + 4, ground + 6]);
  }
  const polys = [];                                        // the jetty and the bank plants, as drawn
  for (const el of map.querySelectorAll('#weathered-jetty, #mossbank-water > g:not(.creek-current)')) {
    try {
      const bb = el.getBBox(), m = el.getCTM && map.getCTM() ? map.getCTM().inverse().multiply(el.getCTM()) : null;
      if (!m || bb.width === 0) continue;
      // plants: the lower half of their picture (they stand on the bank); the jetty: all of it
      const top = el.id === 'weathered-jetty' ? bb.y : bb.y + bb.height * 0.5;
      polys.push([[bb.x, top], [bb.x + bb.width, top], [bb.x + bb.width, bb.y + bb.height], [bb.x, bb.y + bb.height]]
        .map(([x, y]) => [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f]));
    } catch (e) { /* not drawn */ }
  }
  const inPoly = (P, x, y) => { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if ((P[i][1] > y) !== (P[j][1] > y) && x < ((P[j][0] - P[i][0]) * (y - P[i][1])) / (P[j][1] - P[i][1]) + P[i][0]) c = !c; return c; };
  for (let j = 0; j < GH; j++) for (let i = 0; i < GW; i++) {
    const x = cx(i), y = cy(j), k = j * GW + i, d = depthAt(x, y);
    depthC[k] = d;
    let b = x < 12 || x > 1900 || y < 345 || y > 1066;
    // a stone or lily pad out in the water, at least 3 units from the bank (the muddy rim and the stones of the bank
    // itself may be walked over)
    if (!b && d > 0) {
      for (let dy = -1; dy <= 1 && !b; dy++) for (let dx = -1; dx <= 1 && !b; dx++) {
        const ox = Math.floor(x + dx - D.x0), oy = Math.floor(y + dy - D.y0), q = oy * D.w + ox;
        if (ox >= 0 && oy >= 0 && ox < D.w && oy < D.h && obst[q] && rawD[q] >= 3) b = true;
      }
    }
    if (!b && d === 0 && rects.some(([a, b0, c, e]) => x > a && x < c && y > b0 && y < e)) b = true;
    if (!b && polys.some((P) => inPoly(P, x, y))) b = true;
    blocked[k] = b ? 1 : 0;
  }
  const room = new Float32Array(GW * GH);                  // distance to the nearest blocked cell (chamfer 3-4, two passes)
  for (let k = 0; k < room.length; k++) room[k] = blocked[k] ? 0 : 1e6;
  const relax = (k, k2, w) => { if (k2 >= 0 && room[k2] + w < room[k]) room[k] = room[k2] + w; };
  for (let j = 0; j < GH; j++) for (let i = 0; i < GW; i++) { const k = j * GW + i; if (i > 0) relax(k, k - 1, 3); if (j > 0) { relax(k, k - GW, 3); if (i > 0) relax(k, k - GW - 1, 4); if (i < GW - 1) relax(k, k - GW + 1, 4); } }
  for (let j = GH - 1; j >= 0; j--) for (let i = GW - 1; i >= 0; i--) { const k = j * GW + i; if (i < GW - 1) relax(k, k + 1, 3); if (j < GH - 1) { relax(k, k + GW, 3); if (i < GW - 1) relax(k, k + GW + 1, 4); if (i > 0) relax(k, k + GW - 1, 4); } }
  for (let k = 0; k < room.length; k++) room[k] = (room[k] / 3) * CELL;
  const shoreDist = new Float32Array(GW * GH);             // for dry cells: how far the water is (park units)
  for (let k = 0; k < room.length; k++) shoreDist[k] = depthC[k] > 0 ? 0 : 1e6;
  {
    const r2 = (k, k2, w) => { if (k2 >= 0 && shoreDist[k2] + w < shoreDist[k]) shoreDist[k] = shoreDist[k2] + w; };
    for (let j = 0; j < GH; j++) for (let i = 0; i < GW; i++) { const k = j * GW + i; if (i > 0) r2(k, k - 1, CELL); if (j > 0) { r2(k, k - GW, CELL); if (i > 0) r2(k, k - GW - 1, CELL * 1.41); if (i < GW - 1) r2(k, k - GW + 1, CELL * 1.41); } }
    for (let j = GH - 1; j >= 0; j--) for (let i = GW - 1; i >= 0; i--) { const k = j * GW + i; if (i < GW - 1) r2(k, k + 1, CELL); if (j < GH - 1) { r2(k, k + GW, CELL); if (i < GW - 1) r2(k, k + GW + 1, CELL * 1.41); if (i > 0) r2(k, k + GW - 1, CELL * 1.41); } }
  }
  // what a cell is to a bird: 'deep' (it swims), 'wet' (any water), 'any' (water or ground it may stand on), 'dry'
  const ok = (bd, k, kind) => {
    if (k < 0 || blocked[k] || room[k] < (kind === 'wet' ? Math.min(bd.spec.clear, 1.5) : bd.spec.clear)) return false;   // squeezing between the creek's stones
    const d = depthC[k];
    if (kind === 'deep') return d >= bd.spec.swimDepth * 0.8;
    if (kind === 'wet') return d > 0.5;                    // any water: wading through the creek's shallow riffles
    if (kind === 'free') return true;                      // the way home: anywhere it may be
    if (kind === 'dry') return d === 0 && shoreDist[k] <= bd.spec.shore + 10;
    return d > 0 || shoreDist[k] <= bd.spec.shore + 10;
  };
  const dry = (x, y) => depthAt(x, y) === 0;
  const land = (x, y) => { const k = cellOf(x, y); return k >= 0 && dry(x, y) && !blocked[k]; };

  // the shortest way through the cells a bird may use (A*, 8 neighbours, distances on the ground: y counts 1 / sin),
  // around the other birds; then straightened where the line between two points stays on allowed cells
  const YS = 1 / SIN;
  let A = null;                                           // the planner's work arrays, kept between plans
  // the connected stretches of the cells a bird may use, per bird size and kind (8 neighbours): a goal in another
  // stretch than any cell round the bird can never be reached, so the plan gives up at once instead of searching all
  const COMP = new Map();
  function comps(bd, kind) {
    const key = bd.spec.species + ':' + kind;
    let lab = COMP.get(key);
    if (lab) return lab;
    lab = new Int32Array(GW * GH);
    const queue = new Int32Array(GW * GH);
    let n = 0;
    for (let k0 = 0; k0 < GW * GH; k0++) {
      if (lab[k0] || !ok(bd, k0, kind)) continue;
      lab[k0] = ++n;
      let h = 0, t = 0;
      queue[t++] = k0;
      while (h < t) {
        const k = queue[h++], i = k % GW, j = (k / GW) | 0;
        for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
          const ii = i + di, jj = j + dj, k2 = jj * GW + ii;
          if (ii < 0 || jj < 0 || ii >= GW || jj >= GH || lab[k2] || !ok(bd, k2, kind)) continue;
          lab[k2] = n; queue[t++] = k2;
        }
      }
    }
    COMP.set(key, lab);
    return lab;
  }
  function plan(bd, from0, to, kind) {
    // a bird under way plans from a little ahead of itself, so it curves into the new way instead of turning on the spot
    let from = from0, lead = null;
    const v = Math.abs(bd.b.v * bd.b.k), vmax = bd.b.mode === 'swim' ? bd.spec.speed.swim : bd.spec.speed.walk;
    if (v > vmax * 0.3) {
      const d = Math.min(v * 0.45, 10 * bd.b.k + 6), hd = Math.atan2(Math.sin(bd.b.th) * SIN, Math.cos(bd.b.th));
      const q = [from0[0] + Math.cos(hd) * d, from0[1] + Math.sin(hd) * d];
      let ok2 = true;
      for (let t = 1; t <= 6 && ok2; t++) ok2 = ok(bd, cellOf(from0[0] + (q[0] - from0[0]) * t / 6, from0[1] + (q[1] - from0[1]) * t / 6), kind);
      if (ok2) { from = q; lead = from0; }
    }
    const s0 = cellOf(...from), g = cellOf(...to);
    if (s0 < 0 || g < 0 || !ok(bd, g, kind)) return null;
    {                                                      // the goal must lie in a stretch that touches the cells round the bird
      const lab = comps(bd, kind), lg = lab[g], e = Math.ceil((bd.spec.clear + 9) / CELL) + 1, i0 = s0 % GW, j0 = (s0 / GW) | 0;
      let reach = false;
      for (let j = Math.max(0, j0 - e); j <= Math.min(GH - 1, j0 + e) && !reach; j++)
        for (let i = Math.max(0, i0 - e); i <= Math.min(GW - 1, i0 + e); i++) if (lab[j * GW + i] === lg) { reach = true; break; }
      if (!reach) return null;
    }
    const N = GW * GH;
    if (!A) A = { g: new Float32Array(N), from: new Int32Array(N), seen: new Uint32Array(N), shut: new Uint32Array(N), near: new Uint32Array(N),
      pk: new Uint32Array(N), pv: new Uint8Array(N), hk: new Float64Array(1 << 16), hv: new Int32Array(1 << 16), n: 0, stamp: 0 };
    const st = ++A.stamp;                                  // stamps instead of clearing the arrays for every plan
    for (const o of birds) {                               // cells too close to another bird
      if (o === bd) continue;
      const p = park(o.b.wpos), r = (bd.spec.body + o.spec.body) * 0.9;
      if ((p[0] - from[0]) ** 2 + (p[1] - from[1]) ** 2 < r * r) continue;   // already that close: it moves away anyway
      for (let j = Math.floor((p[1] - r - REGION[1]) / CELL); j <= Math.floor((p[1] + r - REGION[1]) / CELL); j++) for (let i = Math.floor((p[0] - r - REGION[0]) / CELL); i <= Math.floor((p[0] + r - REGION[0]) / CELL); i++) {
        if (i < 0 || j < 0 || i >= GW || j >= GH) continue;
        if ((cx(i) - p[0]) ** 2 + (cy(j) - p[1]) ** 2 < r * r) A.near[j * GW + i] = st;
      }
    }
    if (A.near[g] === st) return null;
    // the cells close round the bird may be used however tight (so it can always work its way out of a corner)
    const si = s0 % GW, sj = (s0 / GW) | 0, escape = Math.ceil((bd.spec.clear + 9) / CELL);
    const pass0 = (k) => k === s0 || (A.near[k] !== st && (ok(bd, k, kind)
      || (Math.abs((k % GW) - si) <= escape && Math.abs(((k / GW) | 0) - sj) <= escape && (!blocked[k] || blocked[s0]) && (kind !== 'deep' || depthC[k] > 0))));
    const pass = (k) => { if (A.pk[k] !== st) { A.pk[k] = st; A.pv[k] = pass0(k) ? 1 : 0; } return A.pv[k] === 1; };
    const gs = A.g, from_ = A.from;
    const gOf = (k) => (A.seen[k] === st ? gs[k] : Infinity);
    A.n = 0;
    const push = (k, f) => {
      if (A.n === A.hk.length) { const hk = new Float64Array(A.n * 2), hv = new Int32Array(A.n * 2); hk.set(A.hk); hv.set(A.hv); A.hk = hk; A.hv = hv; }
      const hk = A.hk, hv = A.hv;
      let i = A.n++;
      while (i > 0) { const q = (i - 1) >> 1; if (hk[q] <= f) break; hk[i] = hk[q]; hv[i] = hv[q]; i = q; }
      hk[i] = f; hv[i] = k;
    };
    const pop = () => {
      const hk = A.hk, hv = A.hv, top = hv[0], n = --A.n, f = hk[n], k = hv[n];
      let i = 0;
      for (;;) { const l = 2 * i + 1; if (l >= n) break; const m = l + 1 < n && hk[l + 1] < hk[l] ? l + 1 : l; if (hk[m] >= f) break; hk[i] = hk[m]; hv[i] = hv[m]; i = m; }
      hk[i] = f; hv[i] = k;
      return top;
    };
    const gi = g % GW, gj = (g / GW) | 0, hdist = (k) => Math.hypot((k % GW) - gi, (((k / GW) | 0) - gj) * YS) * CELL;
    const DIAG = Math.hypot(1, YS) * CELL, VERT = YS * CELL;
    gs[s0] = 0; A.seen[s0] = st; from_[s0] = -1; push(s0, hdist(s0));
    let found = false, steps = 0;
    while (A.n && steps < 40000) {
      const k = pop();
      if (A.shut[k] === st) continue;                      // already done by a shorter way
      A.shut[k] = st; steps++;
      if (k === g) { found = true; break; }
      const i = k % GW, j = (k / GW) | 0, gk = gs[k];
      for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
        if (!di && !dj) continue;
        const ii = i + di, jj = j + dj;
        if (ii < 0 || jj < 0 || ii >= GW || jj >= GH) continue;
        const k2 = jj * GW + ii;
        if (A.shut[k2] === st || !pass(k2)) continue;
        if (di && dj && (!pass(j * GW + ii) || !pass(jj * GW + i))) continue;   // no cutting a blocked corner
        const c = gk + (di && dj ? DIAG : dj ? VERT : CELL);
        if (c < gOf(k2)) { gs[k2] = c; A.seen[k2] = st; from_[k2] = k; push(k2, c + hdist(k2)); }
      }
    }
    if (!found) return null;
    const cells = [];
    for (let k = g; k >= 0; k = from_[k]) { cells.push([cx(k % GW), cy((k / GW) | 0)]); if (k === s0) break; }
    cells.reverse(); cells[0] = from; cells[cells.length - 1] = to;
    // straighten: from each kept point, jump to the farthest point in clear sight
    const clear = (a, b) => { const n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 1.5); for (let t = 1; t < n; t++) if (!pass(cellOf(a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n))) return false; return true; };
    let out = [cells[0]];
    for (let a = 0; a < cells.length - 1;) {
      let b = cells.length - 1;
      while (b > a + 1 && !clear(cells[a], cells[b])) b--;
      out.push(cells[b]); a = b;
    }
    if (lead) out.unshift(lead);
    // round the corners off (Chaikin, three times), keeping a corner where the rounded line would leave allowed ground
    for (let it = 0; it < 3 && out.length > 2; it++) {
      const sm = [out[0]];
      for (let i = 0; i < out.length - 1; i++) {
        const a = out[i], b = out[i + 1];
        const q1 = [a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25], q2 = [a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75];
        if (i > 0) sm.push(q1);
        if (i < out.length - 2) sm.push(q2);
      }
      sm.push(out[out.length - 1]);
      let fine = true;
      for (let i = 0; i < sm.length - 1 && fine; i++) fine = clear(sm[i], sm[i + 1]) || i === 0;
      if (!fine) break;
      out = sm;
    }
    return out;
  }
  // a random cell of a kind within a distance range of a point (park units), optionally only where `extra` holds
  // (`spread`: only within that angle either side of the way the bird is heading)
  function anyCell(bd, p, lo, hi, kind, extra = () => true, spread = Math.PI) {
    const hd = Math.atan2(Math.sin(bd.b.th) * SIN, Math.cos(bd.b.th));   // the heading, on the park's map
    for (let t = 0; t < 120; t++) {
      const a = hd + rnd(-spread, spread), d = rnd(lo, hi), q = [p[0] + Math.cos(a) * d, p[1] + Math.sin(a) * d * 0.7];
      const k = cellOf(...q);
      if (k >= 0 && ok(bd, k, kind) && extra(q, k)) return [cx(k % GW), cy((k / GW) | 0)];
    }
    return null;
  }

  const birds = [];
  for (const spec of CAST) {
    const b = new Pelican(spec.species === 'pelican' ? pelicanAssets : mallardAssets, shared, spec.species);
    b.groundAt = (x, z) => -depthAt(x, z * SIN);
    b.c.acc = spec.acc; b.c.turn = { ...b.c.turn, ...spec.turn }; b.c.bend = spec.bend;
    if (spec.gait) b.c.gait = { ...b.c.gait, ...spec.gait };
    const bd = { b, spec, life: null, since: rnd(0, 120) };
    let at = spec.at;
    const k0 = cellOf(...at);
    if (!ok(bd, k0, 'deep')) {                           // start in open water: the nearest cell it can swim in
      let best = null, bd2 = 1e12;
      for (let k = 0; k < GW * GH; k++) if (ok(bd, k, 'deep')) { const d = (cx(k % GW) - at[0]) ** 2 + (cy((k / GW) | 0) - at[1]) ** 2; if (d < bd2) { bd2 = d; best = [cx(k % GW), cy((k / GW) | 0)]; } }
      if (best) at = best;
    }
    const p = toW(...at);
    b.place(p.x, p.z, spec.heading);
    birdScene.add(b.group); flatScene.add(b.flat);
    bd.cv = document.createElementNS(XH, 'canvas');
    bd.fo = foreign(0, 0, 1, 1, bd.cv);
    birds.push(bd);
  }

  // the stretches every planner will ask for, built in idle moments after the start rather than on a bird's first plan
  {
    const jobs = [];
    for (const kind of ['deep', 'wet', 'free', 'dry', 'any']) for (const sp of ['pelican', 'mallard']) { const bd = birds.find((q) => q.spec.species === sp); if (bd) jobs.push([bd, kind]); }
    const idle = window.requestIdleCallback || ((f) => setTimeout(f, 50));
    const work = () => { const j = jobs.shift(); if (j) { comps(...j); idle(work); } };
    idle(work);
  }

  /* ---------------- behaviour ---------------- */
  const park = (w) => [w.x, w.z * SIN];
  const inCreek = (q) => q[1] < 905 && q[0] < 215;           // the creek's part of the water (north-west of the pond)

  const AHEAD = [0.5, 0.9, 1.5, Math.PI];                 // a new goal: ahead first, then wider round
  function next(bd) {                                     // the bird got where it was going (or gave up): what now?
    const b = bd.b, p = park(b.wpos), S = bd.spec;
    if (bd.restNext) { bd.restNext = false; return rest(bd, S.rest); }   // this route was to end in a rest
    if (bd.ashore) {                                      // on land: stand about, stroll a little, then back into the water
      if (bd.ashore === 'out') { bd.ashore = 'about'; return rest(bd, S.stand); }
      if (Math.random() < 0.45 && (bd.strolls = (bd.strolls || 0) + 1) < 3) {
        for (const sp of AHEAD) {
          const q = anyCell(bd, p, 10, S.stroll, 'dry', undefined, sp), r = q && plan(bd, p, q, 'dry');
          if (r) return go(bd, r, 'walk');
        }
      }
      for (let t = 0; t < 8; t++) {                        // back to open water near where it came out (further if need be)
        const q = anyCell(bd, t < 4 ? bd.from || p : p, 0, 60 + 50 * t, 'deep');
        const r = q && plan(bd, p, q, 'free');
        if (r) { bd.ashore = null; bd.since = 0; bd.strolls = 0; return go(bd, r, 'back'); }
      }
      return rest(bd, [2, 4]);
    }
    if (b.mode === 'walk' && b.wdepth < S.swimDepth * 0.5) {   // standing somewhere without a plan: to open water
      for (let t = 0; t < 6; t++) { const q = anyCell(bd, p, 0, 80 + 60 * t, 'deep'), r = q && plan(bd, p, q, 'free'); if (r) return go(bd, r, 'back'); }
    }
    const what = S.choose(bd);
    if (what === 'ashore') {
      for (const sp of AHEAD.slice(1)) {
        const q = anyCell(bd, p, 20, S.shore + 90, 'dry', (_, k) => shoreDist[k] >= 6 && shoreDist[k] <= S.shore, sp);
        const r = q && plan(bd, p, q, 'any');
        if (r) { bd.ashore = 'out'; bd.from = p; return go(bd, r, 'out'); }
      }
    }
    if (what === 'creek') {                               // somewhere along the creek (or back to the pond from it)
      for (const sp of AHEAD) {
        const q = anyCell(bd, p, 60, 520, 'deep', (q2) => inCreek(q2) !== inCreek(p) || (inCreek(p) && Math.abs(q2[1] - p[1]) > 80), sp);
        const r = q && plan(bd, p, q, 'wet');
        if (r) return go(bd, r, 'creek');
      }
    }
    for (const sp of AHEAD) for (let t = 0; t < 2; t++) {
      const q = anyCell(bd, p, S.cruise[0], S.cruise[1], 'deep', undefined, sp), r = q && plan(bd, p, q, 'deep');
      if (r) return go(bd, r, 'cruise');
    }
    return rest(bd, [1, 3]);
  }
  function go(bd, pts, kind) {                          // a route through the points, a point every few units
    const route = [];
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i], b = pts[i + 1], n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 3));
      for (let t = i ? 1 : 0; t <= n; t++) route.push(toW(a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n));
    }
    if (route.length < 2) { bd.life = null; return; }      // already there
    let len = 0;
    for (let i = 1; i < route.length; i++) len += route[i].distanceTo(route[i - 1]);
    // time it should take at the slowest pace, with room to spare: past it, the bird gives the route up
    // a rest after it (decided now): only then, or going ashore / strolling, does the bird slow to a stop at the end;
    // otherwise it carries on into the next goal, which lies ahead of it
    const thenRest = kind !== 'out' && Math.random() < bd.spec.restP;
    bd.life = { kind, route, i: 0, wide: 0, wait: 0, thenRest, stop: thenRest || kind === 'out' || kind === 'walk',
      left: 25 + 3 * len / Math.min(...Object.values(bd.spec.speed)) };
  }
  function rest(bd, [lo, hi]) {
    bd.life = { kind: 'rest', t: rnd(lo, hi) };
  }

  function steer(bd, dt) {
    const b = bd.b, c = b.cmd, L = bd.life;
    c.speed = 0; c.wMax = null;
    if (!L) return next(bd);
    if (L.kind === 'rest') {                              // float or stand still (no turning on the spot)
      L.t -= dt;
      // too close to another bird: move a little way off (the one further down the list does)
      const me = park(b.wpos), i0 = birds.indexOf(bd);
      for (const o of birds) {
        if (o === bd || birds.indexOf(o) > i0) continue;
        const op = park(o.b.wpos);
        if (Math.hypot(op[0] - me[0], op[1] - me[1]) < (bd.spec.body + o.spec.body) * 1.05) {
          const kind = b.mode === 'swim' ? 'deep' : 'dry';
          for (let t = 0; t < 8; t++) {
            const q = anyCell(bd, me, bd.spec.body * 2, bd.spec.body * 5, kind, undefined, t < 4 ? 1.5 : Math.PI), r = q && plan(bd, me, q, kind);
            if (r) { go(bd, r, b.mode === 'swim' ? 'cruise' : 'walk'); return; }
          }
        }
      }
      c.heading = b.th;
      if (L.t < 0) { bd.life = null; }
      return;
    }
    const P = L.route, n = P.length, bp = b.wpos, d2 = (q) => (q.x - bp.x) ** 2 + (q.z - bp.z) ** 2;
    for (let k = 0; k < 40 && L.i < n - 1 && d2(P[L.i + 1]) <= d2(P[L.i]); k++) L.i++;
    // the aim point: a little way along the route (short, so the bird keeps to it round stones and the jetty)
    const look = clamp(Math.abs(b.v) * b.k * 0.4, 3 * b.k + 2, 7 * b.k + 4);
    let j = L.i, acc = 0, tg = P[n - 1];
    if (L.i < n - 1) {                                   // measured from the bird's own place along the current piece
      const A = P[L.i], B = P[L.i + 1], s = A.distanceTo(B) || 1;
      acc = -clamp(((bp.x - A.x) * (B.x - A.x) + (bp.z - A.z) * (B.z - A.z)) / (s * s), 0, 1) * s;
    }
    while (j < n - 1) { const s = P[j].distanceTo(P[j + 1]); if (acc + s >= look) { tg = P[j].clone().lerp(P[j + 1], (look - acc) / s); break; } acc += s; j++; }
    const end = Math.sqrt(d2(P[n - 1]));
    // the end: a bird that is to stop gets right there; one that carries on takes the next goal a little before it
    if (L.i >= n - 3 && end < (L.stop ? 1.2 * b.k + 0.5 : look)) { bd.restNext = L.thenRest; bd.life = null; return; }
    let dir = Math.atan2(tg.z - bp.z, tg.x - bp.x);
    const kindNow = L.kind === 'walk' ? 'dry' : L.kind === 'cruise' ? 'deep' : L.kind === 'creek' ? 'wet' : L.kind === 'back' ? 'free' : 'any';
    // other birds: one ahead is passed beside (each steers away from the other); when very close and head on, the bird
    // later in the list waits for the earlier one (the pelican has right of way); a side step must stay on allowed ground
    const me = park(bp), idx = birds.indexOf(bd);
    let yieldTo = false;
    for (const o of birds) {                             // already too close to one: away from it first
      if (o === bd) continue;
      const op = park(o.b.wpos), dist = Math.hypot(op[0] - me[0], op[1] - me[1]), R = bd.spec.body + o.spec.body;
      if (dist < R * 0.8) {
        const toO = Math.atan2((op[1] - me[1]) / SIN, op[0] - me[0]);
        if (Math.abs(wrap(toO - dir)) < 1.7) { dir = toO + Math.PI; break; }
      }
    }
    const base = dir;
    for (const o of birds) {
      if (o === bd) continue;
      const op = park(o.b.wpos), dist = Math.hypot(op[0] - me[0], op[1] - me[1]), R = bd.spec.body + o.spec.body;
      if (dist > R * 2.2) continue;
      const rel = wrap(Math.atan2((op[1] - me[1]) / SIN, op[0] - me[0]) - dir);
      if (Math.abs(rel) > 1.35) continue;
      dir -= Math.sign(rel || 1) * (1 - dist / (R * 2.2)) * (1.35 - Math.abs(rel)) * 1.8;
      if (dist < R * 0.95 && Math.abs(rel) < 0.8 && birds.indexOf(o) < idx) yieldTo = true;
    }
    if (dir !== base) {
      const ahead = bd.spec.clear + 6, q = [me[0] + Math.cos(dir) * ahead, me[1] + Math.sin(dir) * ahead * SIN];
      if (!ok(bd, cellOf(...q), kindNow)) dir = base;
    }
    if (yieldTo) {
      L.wait += dt;
      if (L.wait > 3) {
        const to = [P[n - 1].x, P[n - 1].z * SIN], r = plan(bd, me, to, kindNow);
        if (r) go(bd, r, L.kind); else bd.life = null;
      }
      c.heading = b.th + wrap(dir - b.th); return;
    }
    L.wait = 0;
    c.heading = b.th + wrap(dir - b.th);
    // safeguards: a bird that keeps its goal off to the side or takes far too long gives the route up
    L.left -= dt;
    L.wide = Math.abs(wrap(dir - b.th)) > 1.2 ? L.wide + dt : 0;
    if (L.wide > 3 || L.left < 0) { bd.life = null; c.speed = 0; return; }
    const S = bd.spec.speed;
    let v = b.mode === 'swim' ? (L.kind === 'creek' && S.creek ? S.creek : S.swim) : b.wdepth > 0.3 ? S.wade : S.walk;
    if (b.mode === 'swim') {                             // shallows ahead: slow to wading pace before the feet touch
      const vw = Math.abs(b.v * b.k), d = Math.max(4, vw * 0.7), hd = Math.atan2(Math.sin(b.th) * SIN, Math.cos(b.th));
      if (depthAt(me[0] + Math.cos(hd) * d, me[1] + Math.sin(hd) * d) < bd.spec.swimDepth * 0.95) v = Math.min(v, S.wade * 1.3);
    }
    // brake in time for the end of the route (from this speed)
    c.speed = v * (j === n - 1 && L.stop ? clamp(end / Math.max(8 * b.k, v * 0.6), 0.15, 1) : 1);
    // swimming, a bird turns in a curve: the slower it goes, the slower it turns (its smallest circle: `radius` park units)
    if (b.mode === 'swim') c.wMax = clamp(Math.abs(b.v * b.k) / bd.spec.radius, 0.8, b.c.turn.swim);
  }

  /* ---------------- drawing ---------------- */
  const dpr = () => Math.min(window.devicePixelRatio || 1, 2);
  function project(cx, cy, w, h) {                      // the camera for a box of the park (centre, size in park units)
    cam.left = -w / 2; cam.right = w / 2; cam.top = h / 2; cam.bottom = -h / 2;
    const t = toW(cx, cy);
    cam.position.set(t.x, 1000 * SIN, t.z + 1000 * COS); cam.lookAt(t); cam.updateProjectionMatrix();
  }
  /* what a bird's picture depends on: the matrices of all its parts, relative to its ground point (the camera is centred
     on it). A bird under way or turning always looks different (feet, head), so its parts are only compared while it is
     nearly still; then a bird whose parts moved less than a third of a pixel since its canvas was drawn keeps it. */
  const HIDDEN = 1e6;                                    // what a hidden part's matrix reads as (showing or hiding it is a change)
  function pose(bd) {
    const b = bd.b, w = b.wpos, out = bd.pose || (bd.pose = []);
    if (!bd.parts) { bd.parts = []; b.group.traverse((o) => bd.parts.push(o)); }   // the parts never change after the start
    b.group.updateMatrixWorld(true);
    let i = 0;
    for (const o of bd.parts) {
      if (!o.visible) { for (let j = 0; j < 15; j++) out[i++] = HIDDEN; continue; }
      const e = o.matrixWorld.elements;
      for (let j = 0; j < 12; j++) out[i++] = e[j];
      out[i++] = e[12] - w.x; out[i++] = e[13] - w.y; out[i++] = e[14] - w.z;
    }
    out.length = i;
    return out;
  }
  const still_ = (bd) => Math.abs(bd.b.v * bd.b.k) < 1 && Math.abs(bd.b.w) < 0.05;   // park units / s, rad / s
  function changed(bd, res) {
    const d = bd.drawn;
    if (!still_(bd)) return true;
    const a = pose(bd);
    if (!d || !d.pose || d.res !== res || d.pose.length !== a.length) return true;
    const tolT = 0.33 / res, tolR = tolT * bd.b.k / (bd.spec.box[0] / 2), q = d.pose;
    for (let i = 0; i < a.length; i += 15) {
      for (let j = 0; j < 12; j++) if (Math.abs(a[i + j] - q[i + j]) > tolR) return true;
      for (let j = 12; j < 15; j++) if (Math.abs(a[i + j] - q[i + j]) > tolT) return true;
    }
    return false;
  }

  /* how a bird's picture gets from the WebGL canvas into its own canvas: an ImageBitmap cut from the WebGL canvas (a copy
     on the graphics card) handed to a 'bitmaprenderer' canvas, which shows it as it is; where that is missing or fails, a
     2D canvas and drawImage (small 2D canvases may live in main memory, and then each copy reads the picture back). */
  let useBitmap = typeof createImageBitmap === 'function' && typeof ImageBitmapRenderingContext === 'function';
  function surface(bd) {
    const old = bd.cv, cv = document.createElementNS(XH, 'canvas');
    cv.style.cssText = 'display:block;width:100%;height:100%;pointer-events:none';
    bd.ctx = (useBitmap && cv.getContext('bitmaprenderer')) || cv.getContext('2d');
    bd.bitmap = !!bd.ctx.transferFromImageBitmap;
    bd.cv = cv; bd.drawn = null;
    if (old) old.replaceWith(cv); else bd.fo.appendChild(cv);
  }
  for (const bd of birds) { bd.cv.remove(); bd.cv = null; surface(bd); }

  let flatRes = 0, flatDirty = true, flatAt = 0, pending = false, lost = 0;
  const RES_MAX = 4;                                     // canvas pixels per park unit, at most (the bird's canvas follows the zoom)
  function setAttr(el, k, v) { if (el.getAttribute(k) !== String(v)) el.setAttribute(k, v); }
  function place(order) {                               // the birds' places in the park, in its depth order
    let prevSurface = null, prevNode = null;
    for (const { bd, p } of order) {
      const [bw, bh, up] = bd.spec.box;
      setAttr(bd.fo, 'x', +(p[0] - bw / 2).toFixed(2)); setAttr(bd.fo, 'y', +(p[1] - up).toFixed(2));
      setAttr(bd.fo, 'width', bw); setAttr(bd.fo, 'height', bh);
      // in front of everything that stands further back, behind what stands nearer
      const surf = depthItems.find((e) => e.ground >= p[1])?.node || deco;
      const before = surf === prevSurface ? prevNode.nextSibling : surf;
      if (bd.fo.parentNode !== scene || bd.fo.nextSibling !== before) scene.insertBefore(bd.fo, before);
      prevSurface = surf; prevNode = bd.fo;
    }
  }
  function draw(now = performance.now()) {
    if (lost || pending) return;                        // no context, or the last pictures are still on their way
    const ctm = map.getScreenCTM();
    if (!ctm) return;
    const s = Math.abs(ctm.a), [x0, y0, x1, y1] = REGION;
    const res = Math.round(Math.min(s * dpr(), RES_MAX) * 100) / 100;
    const order = birds.map((bd) => ({ bd, p: park(bd.b.wpos) })).sort((a, b) => a.p[1] - b.p[1]);
    const todo = [];
    let tileW = 0, tileH = 0;
    for (const o of order) {
      const { bd } = o, [bw, bh] = bd.spec.box, w = Math.ceil(bw * res), h = Math.ceil(bh * res);
      if (changed(bd, res)) { o.w = w; o.h = h; o.x = tileW; tileW += w; tileH = Math.max(tileH, h); todo.push(o); }
    }
    // the flat layer (shadows, rings, wakes): only when a bird moved, and while only wakes are spreading, at most 30 times a second
    const fr = Math.min(s * dpr(), 1.5);
    if (Math.abs(fr - flatRes) > 0.01) { flatRes = fr; flatGl.setSize(Math.round((x1 - x0) * fr), Math.round((y1 - y0) * fr), false); flatDirty = true; }
    const wakes = birds.some((bd) => bd.b.wakes.length), moved = birds.some((bd) => {
      const q = bd.b.wpos, m = bd.flatAt;
      return !m || Math.abs(q.x - m.x) + Math.abs(q.z - m.z) > 0.15 / fr;
    });
    if (flatDirty || todo.length || moved || (wakes && now - flatAt > 32)) {
      project((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0);
      flatGl.render(flatScene, cam);
      flatDirty = false; flatAt = now;
      for (const bd of birds) (bd.flatAt || (bd.flatAt = new THREE.Vector3())).copy(bd.b.wpos);
    }
    if (!todo.length) { place(order); return; }
    // the birds that changed, side by side in the one WebGL canvas, then copied: one wait for the graphics card a frame
    if (glCanvas.width < tileW || glCanvas.height < tileH) gl.setSize(Math.max(tileW, glCanvas.width), Math.max(tileH, glCanvas.height), false);
    gl.setScissorTest(true);
    for (const o of todo) {
      const { bd, p, w, h } = o, [bw, bh, up] = bd.spec.box;
      birds.forEach((q) => { q.b.group.visible = q === bd; });
      project(p[0], p[1] - up + bh / 2, bw, bh);
      gl.setViewport(o.x, 0, w, h); gl.setScissor(o.x, 0, w, h);
      gl.render(birdScene, cam);
    }
    birds.forEach((q) => { q.b.group.visible = true; });
    for (const o of todo) o.bd.drawn = { res, pose: still_(o.bd) ? o.bd.pose.slice() : null };
    const H = glCanvas.height, bm = todo.filter((o) => o.bd.bitmap), d2 = todo.filter((o) => !o.bd.bitmap);
    for (const { bd, x, w, h } of d2) {
      if (bd.cv.width !== w || bd.cv.height !== h) { bd.cv.width = w; bd.cv.height = h; } else bd.ctx.clearRect(0, 0, w, h);
      bd.ctx.drawImage(glCanvas, x, H - h, w, h, 0, 0, w, h);
    }
    if (!bm.length) { place(order); return; }
    // the snapshots are taken now (the WebGL picture is gone after this task); they arrive a moment later, and the birds
    // are placed with them, so picture and place stay together. Until then no new frame is drawn.
    pending = true;
    Promise.all(bm.map((o) => createImageBitmap(glCanvas, o.x, H - o.h, o.w, o.h))).then((shots) => {
      shots.forEach((shot, i) => {
        const { bd } = bm[i];
        if (bd.cv.width !== shot.width || bd.cv.height !== shot.height) { bd.cv.width = shot.width; bd.cv.height = shot.height; }
        bd.ctx.transferFromImageBitmap(shot);
      });
      place(order);
    }, () => {                                           // not supported after all: 2D canvases from now on
      useBitmap = false;
      for (const bd of birds) surface(bd);
    }).finally(() => { pending = false; });
  }

  // nothing is drawn while the pond is off screen (an IntersectionObserver, else measured now and then)
  let inView = true, viewCheck = 0;
  const io = 'IntersectionObserver' in window ? new IntersectionObserver((es) => { inView = es[es.length - 1].isIntersecting; }) : null;
  io?.observe(flatFo);
  function onScreen() {
    if (io) return inView;
    if (++viewCheck % 30 === 1) { const r = flatFo.getBoundingClientRect(); inView = r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight; }
    return inView;
  }
  // a lost WebGL context (the browser takes it back, e.g. after a driver reset): three.js restores it; then redraw everything
  for (const c of [glCanvas, flatCanvas]) {
    c.addEventListener('webglcontextlost', () => { lost++; });
    c.addEventListener('webglcontextrestored', () => {
      lost = Math.max(0, lost - 1);
      if (!lost) { flatRes = 0; flatDirty = true; birds.forEach((bd) => { bd.drawn = null; }); }
    });
  }

  // a few seconds of life before the first picture, so the birds are not all lined up as placed
  if (!still) for (let t = 0; t < 4; t += 1 / 30) birds.forEach((bd) => { steer(bd, 1 / 30); bd.b.update(1 / 30); });
  else birds.forEach((bd) => bd.b.update(0));
  draw();

  // at most about 60 pictures a second, also on faster screens (the birds move by the time that passed)
  let last = performance.now(), lastScale = 0, nextAt = 0;
  const frame = (now) => {
    requestAnimationFrame(frame);
    if (now < nextAt - 1) return;
    nextAt = Math.max(nextAt + 1000 / 60, now);
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    if (document.hidden || !onScreen()) return;
    if (!still) {
      const n = Math.max(1, Math.ceil(dt / (1 / 60)));
      for (let i = 0; i < n; i++) birds.forEach((bd) => { bd.since += dt / n; steer(bd, dt / n); bd.b.update(dt / n); });
      draw(now);
    } else {
      const s = Math.abs(map.getScreenCTM()?.a || 0);
      if (s !== lastScale && !pending && !lost) { lastScale = s; draw(now); }  // keep still, only follow the zoom
    }
  };
  requestAnimationFrame(frame);
  // (for checking in the console; tick(dt) runs the birds without drawing)
  window.PARK_POND = { birds, draw, depthAt, land, blocked, room, cellOf, polys, plan, anyCell, ok, park, tick: (dt) => birds.forEach((bd) => { bd.since += dt; steer(bd, dt); bd.b.update(dt); }) };
  return true;
}

/* the bottom's depth (park units) at a park point: from the distance to the bank, blurred so the bottom has no steps */
function depthField(D) {
  const raw = bytes(D.d), w = D.w, h = D.h, g = new Float32Array(w * h);
  g.set(raw);
  // three passes of a 5 x 5 box mean (cut at the edges), done as a row sum then a column sum: the same numbers as summing
  // the 25 cells one by one, in a quarter of the time
  const row = new Float64Array(w * h);
  for (let pass = 0; pass < 3; pass++) {
    for (let y = 0; y < h; y++) {
      const o = y * w;
      for (let x = 0; x < w; x++) { let s = 0; for (let X = Math.max(0, x - 2), e = Math.min(w - 1, x + 2); X <= e; X++) s += g[o + X]; row[o + x] = s; }
    }
    for (let y = 0; y < h; y++) {
      const y0 = Math.max(0, y - 2), y1 = Math.min(h - 1, y + 2), ny = y1 - y0 + 1;
      for (let x = 0; x < w; x++) { let s = 0; for (let Y = y0; Y <= y1; Y++) s += row[Y * w + x]; g[y * w + x] = s / (ny * (Math.min(w - 1, x + 2) - Math.max(0, x - 2) + 1)); }
    }
  }
  const at = (x, y) => (x < 0 || y < 0 || x >= w || y >= h ? 0 : g[y * w + x]);
  return (px, py) => {
    const fx = px - D.x0 - 0.5, fy = py - D.y0 - 0.5, x = Math.floor(fx), y = Math.floor(fy), u = fx - x, v = fy - y;
    const d = (at(x, y) * (1 - u) + at(x + 1, y) * u) * (1 - v) + (at(x, y + 1) * (1 - u) + at(x + 1, y + 1) * u) * v;
    return d < 0.35 ? 0 : Math.min(22, d);
  };
}

// base64 to bytes (a plain loop: much quicker than Uint8Array.from with a callback on half a million characters)
function bytes(b64) {
  const s = atob(b64), out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

function foreign(x, y, w, h, canvas) {
  const fo = document.createElementNS(NS, 'foreignObject');
  fo.setAttribute('x', x); fo.setAttribute('y', y); fo.setAttribute('width', w); fo.setAttribute('height', h);
  fo.setAttribute('pointer-events', 'none'); fo.setAttribute('aria-hidden', 'true');
  canvas.style.cssText = 'display:block;width:100%;height:100%;pointer-events:none';
  fo.appendChild(canvas);
  return fo;
}
