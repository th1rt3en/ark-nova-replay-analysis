/* Pond lab (web/pond_lab.html, not linked): the rigged 3D pelican of js/pond-pelican.js over the painted pond, at park size
   or enlarged, with three motion tests (a full turn on the spot, a straight walk, a 90 degree turn while walking; Walk /
   Swim puts them on the grass or in the pond) and three pond routes (the swim loop, going ashore on the east bank,
   going back into the water), which Loop plays one after the other. The pond's depth (assets/pond_lab/pond_depth.json)
   decides where the bird floats, wades or walks. Pelican / Mallard picks the bird (?bird=mallard). The canvas is transparent and orthographic, seen from above at ELEV degrees like the park; park point
   (x, y) is world (x, 0, y / sin ELEV). URL: ?elev=28 (camera elevation), ?procedural (the hand-built body instead of the model), ?manual (no clock: window.LAB.step drives it). */
import * as THREE from './lib/three.module.min.js';
import { Pelican, loadPelicanAssets, SPECIES } from './pond-pelican.js?v=lab14';

const Q = new URLSearchParams(location.search);
const ELEV = ((+Q.get('elev')) || 28) * Math.PI / 180, SIN = Math.sin(ELEV), COS = Math.cos(ELEV);
const MANUAL = Q.has('manual');
const toW = (x, y) => new THREE.Vector3(x, 0, y / SIN);
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const clamp01 = (x) => Math.max(0, Math.min(1, x));

const stage = document.getElementById('stage'), pond = document.getElementById('pond'), canvas = document.getElementById('gl');
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
} catch (e) {
  document.getElementById('nogl').hidden = false;
  throw e;
}
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
const scene = new THREE.Scene();
const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 4000);
const shared = {
  L: { value: new THREE.Vector3(-0.62, 0.74, 0.16).normalize() },
  V: { value: new THREE.Vector3(0, SIN, COS) },
  waterY: { value: 0 },                                         // the pond's surface; the bird is cut below it
};

// tests: park units; walking on the grass east of the pond, swimming in it
const TESTS = {
  turn: { walk: { at: [520, 1030], h: Math.PI * 0.85 }, swim: { at: [285, 962], h: Math.PI * 0.85 } },
  straight: { walk: { pts: [[455, 1050], [640, 1050]] }, swim: { pts: [[195, 984], [345, 984]] } },
  corner: { walk: { pts: [[500, 1068], [535, 1068], [537, 1034]] }, swim: { pts: [[205, 1004], [262, 1004], [266, 940]] } },
};
// pond routes (park units, smooth curves through the points): the swim loop of the sprite mock, the way ashore below the
// rock by the jetty and back; each ends where the next begins
const ROUTES = {
  loop: { closed: true, pts: [[233, 985], [221, 966], [230, 946], [257, 929], [292, 927], [314, 939], [322, 953], [326, 974], [310, 993], [278, 1003], [250, 1000]] },
  ashore: { pts: [[233, 985], [250, 1000], [278, 1003], [312, 996], [348, 989], [378, 994], [397, 995], [407, 995], [418, 994], [431, 992], [450, 990]] },
  enter: { pts: [[450, 990], [431, 992], [418, 994], [407, 995], [397, 995], [378, 994], [350, 986], [322, 972], [300, 960], [268, 956], [242, 966], [233, 985]] },
};
const ORDER = ['loop', 'ashore', 'enter'];

// the pond's depth: distance from the bank per park unit -> height of the bottom (0 on land)
let depthAt = () => 0;
async function loadDepth() {
  const D = await fetch('assets/pond-depth.json').then((r) => r.json());     // the pond and the creek (build_pond_depth.py)
  const raw = Uint8Array.from(atob(D.d), (c) => c.charCodeAt(0)), w = D.w, h = D.h, g = new Float32Array(w * h);
  g.set(raw);
  for (let pass = 0; pass < 3; pass++) {                                   // 5 x 5 blur, three times: a smooth bottom
    const src = g.slice();
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      let s = 0, n = 0;
      for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) { const X = x + dx, Y = y + dy; if (X >= 0 && Y >= 0 && X < w && Y < h) { s += src[Y * w + X]; n++; } }
      g[y * w + x] = s / n;
    }
  }
  const at = (x, y) => (x < 0 || y < 0 || x >= w || y >= h ? 0 : g[y * w + x]);
  depthAt = (px, py) => {
    const fx = px - D.x0 - 0.5, fy = py - D.y0 - 0.5, x = Math.floor(fx), y = Math.floor(fy), u = fx - x, v = fy - y;
    const d = (at(x, y) * (1 - u) + at(x + 1, y) * u) * (1 - v) + (at(x, y + 1) * (1 - u) + at(x + 1, y + 1) * u) * v;
    return Math.min(22, 1.0 * d);                                          // deep enough for the big pelican to float
  };
}

/* a dense polyline in world units: Catmull-Rom through the points (or straight segments) */
function dense(pts, { closed = false, curve = true } = {}) {
  const P = closed ? [...pts, pts[0]] : pts, out = [];
  const get = (i) => (closed ? P[(i + P.length - 1) % (P.length - 1)] : P[Math.max(0, Math.min(P.length - 1, i))]);
  for (let i = 0; i < P.length - 1; i++) {
    const a = get(i - 1), b = P[i], c = P[i + 1], d = closed ? get(i + 2) : get(i + 2);
    const n = Math.max(2, Math.ceil(Math.hypot(c[0] - b[0], c[1] - b[1])));
    for (let k = 0; k < n; k++) {
      const t = k / n;
      if (!curve) { out.push(toW(b[0] + (c[0] - b[0]) * t, b[1] + (c[1] - b[1]) * t)); continue; }
      const t2 = t * t, t3 = t2 * t;
      const f = (j) => 0.5 * (2 * b[j] + (-a[j] + c[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t2 + (-a[j] + 3 * b[j] - 3 * c[j] + d[j]) * t3);
      out.push(toW(f(0), f(1)));
    }
  }
  out.push(toW(...P[P.length - 1]));
  return out;
}

const S = { view: 'park', mode: 'walk', test: 'turn', slow: 1, run: null, camC: null, auto: false, species: 'pelican' };
let bird;

function setCam() {
  const W = innerWidth, H = innerHeight;
  let cx, cy, k;
  if (S.view === 'big') {
    const w = bird.wpos, p = [w.x, w.z * SIN - 12 * bird.k];
    if (!S.camC) S.camC = p.slice();
    S.camC[0] += (p[0] - S.camC[0]) * 0.08; S.camC[1] += (p[1] - S.camC[1]) * 0.08;
    [cx, cy] = S.camC; k = Math.min(W, H) / (70 * Math.max(bird.k, 0.55));
  } else {
    const T = ROUTES[S.test] || TESTS[S.test][S.mode], pts = T.pts || [T.at];
    cx = pts.reduce((a, p) => a + p[0], 0) / pts.length; cy = pts.reduce((a, p) => a + p[1], 0) / pts.length - 10; k = 1;
  }
  cam.left = -W / 2 / k; cam.right = W / 2 / k; cam.top = H / 2 / k; cam.bottom = -H / 2 / k;
  const t = toW(cx, cy);
  cam.position.set(t.x, 1000 * SIN, t.z + 1000 * COS);
  cam.lookAt(t);
  cam.updateProjectionMatrix();
  pond.style.transform = `translate(${W / 2 + (150 - cx) * k}px, ${H / 2 + (880 - cy) * k}px) scale(${k / 4})`;
  stage.style.backgroundSize = `${120 * k}px ${47.5 * k}px`;
  stage.style.backgroundPosition = `${W / 2 - cx * k}px ${H / 2 - cy * k}px`;
}

function start(test = S.test, mode = S.mode) {
  S.test = test; S.mode = mode; S.camC = null;
  if (ROUTES[test]) {
    const T = ROUTES[test], pts = dense(T.pts, { closed: T.closed });
    // carry on from where the bird is when the route starts there (Loop), else put it at the start
    if (!(S.run === null && bird.wpos.distanceTo(pts[0]) < 3)) bird.place(pts[0].x, pts[0].z, Math.atan2(pts[4].z - pts[0].z, pts[4].x - pts[0].x));
    S.run = { kind: 'route', pts, i: 0, hold: 0.6 };
  } else {
    const T = TESTS[test][mode];
    if (T.at) {
      const p = toW(...T.at);
      bird.place(p.x, p.z, T.h);
      S.run = { kind: 'turn', h0: T.h, hold: 1.0 };
    } else {
      const pts = dense(T.pts, { curve: false });
      bird.place(pts[0].x, pts[0].z, Math.atan2(pts[4].z - pts[0].z, pts[4].x - pts[0].x));
      S.run = { kind: 'route', pts, i: 0, hold: 0.8 };
    }
  }
  sync();
}

function brain(dt) {
  const R = S.run, c = bird.cmd;
  c.speed = 0; c.wMax = null;
  if (!R) return;
  if (R.hold > 0) { R.hold -= dt; return; }                     // stand still a moment first
  if (R.kind === 'turn') {
    c.heading = R.h0 + 2 * Math.PI;
    c.wMax = bird.mode === 'walk' ? bird.c.turn.spin : bird.c.turn.spinSwim;
    return;
  }
  // follow the route: aim at the point a few units ahead of the nearest one (smooth curves, corners rounded)
  const bp = bird.wpos, P = R.pts, n = P.length, d2 = (q) => (q.x - bp.x) ** 2 + (q.z - bp.z) ** 2;
  for (let k = 0; k < 40 && R.i < n - 1 && d2(P[R.i + 1]) <= d2(P[R.i]); k++) R.i++;
  // the aim point slides along the route (interpolated between its points), so the steering does not twitch
  const look = Math.max(7 * bird.k + 2, Math.abs(bird.v) * bird.k * 0.9);
  let j = R.i, acc = 0, tg = P[n - 1];
  if (R.i < n - 1) {                                            // start from the bird's place along the current segment
    const A = P[R.i], B = P[R.i + 1], L = A.distanceTo(B) || 1;
    acc = -clamp01(((bp.x - A.x) * (B.x - A.x) + (bp.z - A.z) * (B.z - A.z)) / (L * L)) * L;
  }
  while (j < n - 1) {
    const L = P[j].distanceTo(P[j + 1]);
    if (acc + L >= look) { tg = P[j].clone().lerp(P[j + 1], (look - acc) / L); break; }
    acc += L; j++;
  }
  const end = Math.sqrt(d2(P[n - 1]));
  if (R.i >= n - 4 && end < 0.8 * bird.k + 0.2) { S.run = null; return; }
  c.heading = bird.th + wrap(Math.atan2(tg.z - bp.z, tg.x - bp.x) - bird.th);
  const SP = bird.c.speed, v = bird.mode === 'swim' ? SP.swim : bird.wdepth > 0.3 ? SP.wade : SP.walk;
  c.speed = v * (j === n - 1 ? Math.min(1, end / (6 * bird.k)) : 1);
}

let idle = 0;
function step(dt) {
  if (!S.run && S.auto) {                                       // Loop: the next route after a short pause
    idle += dt;
    if (idle > 1.5) { idle = 0; start(ORDER[(ORDER.indexOf(S.test) + 1) % ORDER.length], S.mode); }
  } else idle = 0;
  const n = Math.max(1, Math.ceil(dt / (1 / 60)));
  for (let i = 0; i < n; i++) { brain(dt / n); bird.update(dt / n); }
}

function render() {
  const W = innerWidth, H = innerHeight;
  renderer.setSize(W, H, false);
  setCam();
  renderer.render(scene, cam);
}

function sync() {
  document.querySelectorAll('[data-k]').forEach((b) => {
    const [k, v] = b.dataset.k.split(':');
    b.classList.toggle('on', k === 'test' ? S.test === v && !!S.run : k === 'slow' ? S.slow < 1 : k === 'auto' ? S.auto : k === 'ref' ? !document.getElementById('ref')?.hidden : S[k] === v);
  });
}

document.getElementById('bar').addEventListener('click', (e) => {
  const b = e.target.closest('[data-k]');
  if (!b) return;
  const [k, v] = b.dataset.k.split(':');
  if (k === 'view') { S.view = v; S.camC = null; }
  if (k === 'species') { setSpecies(v); return; }
  if (k === 'mode') start(S.test, v);
  if (k === 'test') start(v, S.mode);
  if (k === 'slow') S.slow = S.slow < 1 ? 1 : 0.25;
  if (k === 'auto') { S.auto = !S.auto; if (S.auto && !ROUTES[S.test]) start('loop', S.mode); }
  if (k === 'ref') { const r = document.getElementById('ref'); if (r) r.hidden = !r.hidden; }
  sync();
});

await loadDepth();
const birds = {};
async function setSpecies(sp) {
  // one bird at a time; each species is loaded once
  if (!birds[sp]) {
    const assets = await loadPelicanAssets('assets/pond_lab/', { model: sp !== 'pelican' || !Q.has('procedural'), species: sp });
    birds[sp] = new Pelican(assets, shared, sp);
    birds[sp].groundAt = (x, z) => -depthAt(x, z * SIN);
  }
  if (bird) scene.remove(bird.group, bird.flat);
  bird = birds[sp]; S.species = sp;
  document.body.dataset.bird = sp;
  scene.add(bird.group, bird.flat);
  S.run = null;
  start(S.test, S.mode);
}
await setSpecies(Q.get('bird') === 'mallard' ? 'mallard' : 'pelican');
if (Q.has('loop')) { S.auto = true; S.view = 'big'; start('loop'); } else start('turn', 'walk');

window.LAB = {
  start, step, render, bird: () => bird, S,
  view(v) { S.view = v; S.camC = null; },
  screen() {                                     // the bird's ground point on screen (CSS px)
    const p = bird.wpos.project(cam);
    return [(p.x + 1) / 2 * innerWidth, (1 - p.y) / 2 * innerHeight];
  },
};

if (!MANUAL) {
  let last = performance.now();
  const frame = (now) => {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    if (!document.hidden) { step(dt * S.slow); render(); }
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
} else render();
