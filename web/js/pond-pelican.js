/* The pond's pelican as a rigged 3D bird (prototype; only web/pond_lab.html uses it so far).

   Model: carved from the approved painted views (scripts/park_render/pond_birds/build_pelican3d.py writes the colour maps
   and silhouettes into assets/pond_lab/). The body (with the folded wings and the tail) is the volume inside the profile,
   the front / back outline and an egg-shaped plan; the neck is a tube between the body and the head that is rebuilt every
   frame; head, bill with pouch, bead eyes, two-segment legs and webbed feet are separate parts. Every vertex keeps its
   place in the paintings (attribute restPos, painting pixels), so the plumage is projected from the paintings in the
   bird's own rest pose and stays on the feathers while the bird moves. The shader lights it like the park (soft warm light
   from the upper left, cool lilac shade, a painted edge, brush and paper grain), no gloss.

   Motion: continuous heading with turn rate and turn acceleration limits, speed with acceleration limits. On land the feet
   are planted in the world and only one lifts at a time: a foot steps when its distance (and twist) from where it would
   rest under the moving / turning body passes a threshold, and lands where it will rest half a stance later, so walking,
   curving and turning on the spot are the same mechanism. Sway, roll, bob and the landing dip of the body are computed
   from the feet (weight over the supporting foot); the head is stabilised in the world on a spring and looks into turns.
   In the water the body floats at a fixed waterline (everything under it is cut), bobs, and the feet paddle.

   Units: park units (the park's 1920 x 1080 layout); one painting pixel = PX park units. World: x = park x, y = up,
   z = park y / sin(elevation) (the park is seen from above at an angle, see pond-lab.js). Heading th: forward = (cos th, 0, sin th). */
import * as THREE from './lib/three.module.min.js';
import { readGlb } from './glb-lite.js?v=lab2';

export const PX = 0.077;                       // park units per painting pixel (30 units nose to tail when swimming)
const U0 = 245, V0 = 440;                      // painting pixel of the model origin: on the ground, between the feet
const HIP_V = 362, HIP_Z = 33;                 // hip joints (inside the body)
const HIP_H = (V0 - HIP_V) * PX;
const HEAD = [297, 112];                       // centre of the head
const HEAD_R = [52, 47, 44];
const WATER_V = 352;                           // waterline on the body when swimming
export const FLOAT_H = (V0 - WATER_V) * PX;

/* Species. Every bird is rigged in the pelican's painting frame (painting pixels, PX park units each) at pelican size and
   drawn `scale` times as big; positions, speeds and depths outside the class are park units. */
export const SPECIES = {
  pelican: {
    scale: 2, model: 'pelican_model.glb',
    head: [300, 140], hipU: 230, hipZ: 26, hipV: HIP_V, waterV: WATER_V, legs: [50, 42], foot: 1,
    colours: ['#e8a07a', '#df9270', '#cf8062'],
    // skin: bill + pouch and head rigid with the head, the neck and the nape blended (painting pixels u, v)
    rigid: (u, v) => (u > 345 && v < 228) || (v < 188 && u > 240),
    blend: (u, v, sm) => Math.max(sm(258, 196, v) * sm(250, 285, u), sm(214, 190, v) * sm(222, 246, u)),
    // gait: swing time, step length (at rest, per unit of speed), weight shift, roll, bob, hip twist
    gait: { swing: 0.46, swingK: 0.025, step: 0.9, stepK: 0.22, shift: 0.34, roll: 0.055, bob: 0.1, bobK: 0.05, twist: 0.03, stance: [0.24, 0.42] },
    // turning (rad / s, rad / s^2), paddle rate, speeds the page uses (park units / s)
    turn: { walk: 1.0, swim: 1.25, spin: 0.95, spinSwim: 0.7, accWalk: 2.0, accSwim: 1.2 }, paddle: 1,
    speed: { swim: 22, wade: 8, walk: 12 },
  },
  mallard: {
    scale: 1, model: 'mallard_model.glb',
    // the model's own eyes are painted over (an even green head, no red iris or dark rim): bead eyes with a highlight in
    // their place (read off the model: forward 0.318, up 0.282, 0.049 to the side), a touch larger
    eyes: { at: [345, 202], z: 18, r: 4.2 },
    head: [325, 216], hipU: 215, hipZ: 36, hipV: 384, waterV: 356, legs: [32, 30], foot: 1.55,
    colours: ['#ef8a3a', '#e98232', '#d8742a'],
    rigid: (u, v) => (u > 352 && v < 252) || (v < 250 && u > 292),
    blend: (u, v, sm) => Math.max(sm(302, 256, v) * sm(266, 292, u), sm(262, 246, v) * sm(278, 296, u)),
    // a quicker, shorter step with the mallard's side-to-side waddle
    // short legs: short, quick steps (about three a second), the body rolling over each foot
    gait: { swing: 0.17, swingK: 0, step: 0.5, stepK: 0.08, shift: 0.6, roll: 0.16, bob: 0.06, bobK: 0.01, twist: 0.08, stance: [0.08, 0.3] },
    turn: { walk: 2.2, swim: 2.0, spin: 2.0, spinSwim: 1.6, accWalk: 5, accSwim: 3 }, paddle: 1.9,
    speed: { swim: 16, wade: 5, walk: 7 },
  },
};
const L1 = 50 * PX, L2 = 42 * PX;              // upper leg (from the hip, partly hidden) and lower leg (tarsus)
const ANKLE_H = 5 * PX;

const toM = (u, v, z) => new THREE.Vector3((u - U0) * PX, (V0 - v) * PX, z * PX);
const toP = (p) => [p.x / PX + U0, V0 - p.y / PX, p.z / PX];
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const ease = (t) => t * t * (3 - 2 * t);

/* critically damped spring (implicit), s = {x, v} */
function spring(s, target, w, dt) {
  const f = 1 + 2 * dt * w, oo = w * w, hoo = dt * oo, hhoo = dt * hoo, det = 1 / (f + hhoo);
  const x = det * (f * s.x + dt * s.v + hhoo * target);
  s.v = det * (s.v + hoo * (target - s.x));
  s.x = x;
}
const sp = (x = 0) => ({ x, v: 0 });

/* ---------------- shading ---------------- */

const VERT = `
attribute vec3 restPos; attribute vec3 restNormal; attribute float skinW;
uniform float skinOn; uniform mat4 mB, mH;    // the skin: each vertex follows the body (mB) and the head (mH) by its weight
varying vec3 vRest; varying vec3 vRestN; varying vec3 vN; varying vec3 vW; varying vec2 vUv;
void main(){
  vUv = uv;
  vec3 p = position, n = normal;
  if (skinOn > 0.5) {
    vec4 q = vec4(position, 1.0);
    p = mix((mB * q).xyz, (mH * q).xyz, skinW);
    n = mix(mat3(mB) * normal, mat3(mH) * normal, skinW);
  }
  vec4 w = modelMatrix * vec4(p, 1.0);
  vW = w.xyz; vN = normalize(mat3(modelMatrix) * n); vRest = restPos; vRestN = restNormal;
  gl_Position = projectionMatrix * viewMatrix * w;
}`;

const FRAG = `
uniform sampler2D tSide, tFront, tBack;
uniform vec4 sz; uniform vec4 fb; uniform vec2 ctr;
uniform float useFB, useB, useTex, useUV, gloss, wet;
uniform sampler2D tMap;
uniform vec3 flatCol, L, V;
uniform float waterY;
varying vec3 vRest; varying vec3 vRestN; varying vec3 vN; varying vec3 vW; varying vec2 vUv;
float h3(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vn(vec3 x){ vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(h3(i), h3(i + vec3(1,0,0)), f.x), mix(h3(i + vec3(0,1,0)), h3(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(h3(i + vec3(0,0,1)), h3(i + vec3(1,0,1)), f.x), mix(h3(i + vec3(0,1,1)), h3(i + vec3(1,1,1)), f.x), f.y), f.z); }
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
void main(){
  if (vW.y < waterY) discard;
  vec3 alb = flatCol;
  vec3 g = vW * 1.6;
  if (useUV > 0.5) { alb = texture2D(tMap, vUv).rgb; g = vRest * 0.07; }
  else if (useTex > 0.5) {
    vec3 n = normalize(vRestN);
    float up2 = max(n.y, 0.0) * max(n.y, 0.0);
    float rear = useFB * (1.0 - smoothstep(250.0, 320.0, vRest.x));   // the back behind the neck is painted in the back view
    float ws = n.z * n.z + 0.7 * up2 * (1.0 - rear) + 0.45 * max(-n.y, 0.0) * max(-n.y, 0.0) + 0.03;
    float wf = useFB * pow(max(n.x, 0.0), 2.0) * 1.3;
    float wb = max(useFB, useB) * pow(max(-n.x, 0.0), 2.0) * 1.3 + 0.9 * up2 * rear;
    ws = ws * ws; wf = wf * wf; wb = wb * wb;
    vec3 cs = texture2D(tSide, vec2(vRest.x / sz.x, 1.0 - vRest.y / sz.y)).rgb;
    vec3 cf = texture2D(tFront, vec2((ctr.x - vRest.z) / fb.x, 1.0 - vRest.y / fb.y)).rgb;
    vec3 cb = texture2D(tBack, vec2((ctr.y + vRest.z) / fb.z, 1.0 - vRest.y / fb.w)).rgb;
    alb = (cs * ws + cf * wf + cb * wb) / (ws + wf + wb);
    g = vRest * 0.07;
  }
  vec3 N = normalize(vN);
  if (!gl_FrontFacing) N = -N;
  float d = dot(N, L);
  float lit = smoothstep(-0.3, 0.7, d);
  vec3 shade = mix(vec3(0.74, 0.75, 0.87), vec3(1.05, 1.01, 0.94), lit);
  shade *= mix(0.88, 1.0, 0.5 + 0.5 * N.y);
  float fr = 1.0 - abs(dot(N, V));
  shade *= 1.0 - 0.14 * smoothstep(0.62, 0.98, fr);
  vec3 col = alb * shade + alb * vec3(0.05, 0.045, 0.0) * max(-N.y, 0.0);
  float dk = 1.0 - smoothstep(0.25, 0.65, dot(alb, vec3(0.333)));
  col *= 0.965 + (0.07 * vn(g) + 0.03 * vn(g * 3.1)) * (1.0 + 1.6 * dk) - 0.05 * dk * vn(g * 1.7 + 3.0);
  if (gloss > 0.0) col += vec3(1.0, 0.98, 0.92) * gloss * smoothstep(0.9, 0.97, dot(reflect(-L, N), V));
  col *= mix(1.0, 0.84, wet * (1.0 - smoothstep(0.0, 0.5, vW.y - waterY)));
  col += (hash(gl_FragCoord.xy) - 0.5) * 0.03;
  gl_FragColor = vec4(col, 1.0);
}`;

/* ---------------- geometry ---------------- */

/* closed tube through rings of points (each ring = NA vertices) with optional end points; rest = same layout in
   painting pixels. Normals point outwards (the winding is checked). */
function loft(rings, rest, capA, capB, restCapA, restCapB) {
  const NA = rings[0].length, NR = rings.length;
  const pos = [], rp = [], idx = [];
  const push = (p, r) => { pos.push(p.x, p.y, p.z); rp.push(r[0], r[1], r[2]); };
  rings.forEach((ring, i) => ring.forEach((p, j) => push(p, rest[i][j])));
  const a0 = pos.length / 3; push(capA, restCapA);
  const b0 = pos.length / 3; push(capB, restCapB);
  for (let i = 0; i < NR - 1; i++) for (let j = 0; j < NA; j++) {
    const a = i * NA + j, b = i * NA + (j + 1) % NA, c = a + NA, d = b + NA;
    idx.push(a, b, c, b, d, c);
  }
  for (let j = 0; j < NA; j++) {
    idx.push(a0, (j + 1) % NA, j);
    idx.push(b0, (NR - 1) * NA + j, (NR - 1) * NA + (j + 1) % NA);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('restPos', new THREE.Float32BufferAttribute(rp, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  // outwards? compare a middle vertex's normal with its offset from the ring centre
  const mid = Math.floor(NR / 2), P = g.attributes.position, Nn = g.attributes.normal;
  const c = new THREE.Vector3();
  rings[mid].forEach((p) => c.add(p)); c.multiplyScalar(1 / NA);
  const v = new THREE.Vector3().fromBufferAttribute(P, mid * NA).sub(c);
  if (v.dot(new THREE.Vector3().fromBufferAttribute(Nn, mid * NA)) < 0) {
    for (let k = 0; k < idx.length; k += 3) { const t = idx[k + 1]; idx[k + 1] = idx[k + 2]; idx[k + 2] = t; }
    g.setIndex(idx);
    g.computeVertexNormals();
  }
  g.setAttribute('restNormal', g.attributes.normal.clone());
  return g;
}

function bodyGeometry(S) {
  const col = (u) => { u = clamp(Math.round(u), 0, S.top.length - 1); return [S.top[u], S.bot[u]]; };
  const hw = (v) => { v = clamp(Math.round(v), 0, S.hw_front.length - 1); return 0.5 * (S.hw_front[v] + (S.hw_back[v] || S.hw_front[v])); };
  const plan = (u) => { const t = (u - 262) / 176; return 102 * Math.pow(Math.max(0, 1 - t * t), 0.55); };
  const inside = (u, v, z) => {
    const [t, b] = col(u);
    if (t < 0 || v < t || v > b) return false;
    return Math.abs(z) <= Math.min(hw(v), plan(u));
  };
  let ua = 0, ub = S.top.length - 1;
  while (S.top[ua] < 0) ua++;
  while (S.top[ub] < 0) ub--;
  const NU = 46, NA = 36;
  const us = [], C = [], R = [];
  for (let i = 0; i < NU; i++) {
    const s = i / (NU - 1);
    const u = ua + 2 + (ub - ua - 4) * (0.5 - 0.5 * Math.cos(Math.PI * s));
    const [t, b] = col(u);
    const yc = (t + b) / 2;
    us.push(u); C.push(yc);
    const row = [];
    for (let j = 0; j < NA; j++) {
      const a = (2 * Math.PI * j) / NA, dv = -Math.cos(a), dz = Math.sin(a);
      let r = 0.5;
      while (r < 170 && inside(u, yc + dv * (r + 0.5), dz * (r + 0.5))) r += 0.5;
      row.push(r);
    }
    R.push(row);
  }
  // round off the carved edges (a visual hull has creases where the outlines meet)
  for (let k = 0; k < 4; k++) R.forEach((row, i) => { R[i] = row.map((r, j) => 0.25 * row[(j + NA - 1) % NA] + 0.5 * r + 0.25 * row[(j + 1) % NA]); });
  for (let k = 0; k < 2; k++) {
    const R2 = R.map((row) => row.slice()), C2 = C.slice();
    for (let i = 1; i < NU - 1; i++) {
      C2[i] = 0.25 * C[i - 1] + 0.5 * C[i] + 0.25 * C[i + 1];
      for (let j = 0; j < NA; j++) R2[i][j] = 0.25 * R[i - 1][j] + 0.5 * R[i][j] + 0.25 * R[i + 1][j];
    }
    R.splice(0, NU, ...R2); C.splice(0, NU, ...C2);
  }
  const rings = [], rest = [];
  for (let i = 0; i < NU; i++) {
    const ring = [], rr = [];
    for (let j = 0; j < NA; j++) {
      const a = (2 * Math.PI * j) / NA, r = R[i][j];
      const v = C[i] - Math.cos(a) * r, z = Math.sin(a) * r;
      ring.push(toM(us[i], v, z)); rr.push([us[i], v, z]);
    }
    rings.push(ring); rest.push(rr);
  }
  const ca = [ua, C[0], 0], cb = [ub, C[NU - 1], 0];
  return loft(rings, rest, toM(...ca), toM(...cb), ca, cb);
}

/* bill with the pouch, in head-local model coordinates (origin = head centre) */
function billGeometry() {
  const B = [330, 124], tip = [468, 186];
  const du = tip[0] - B[0], dv = tip[1] - B[1], Lb = Math.hypot(du, dv);
  const d = [du / Lb, dv / Lb], up = [d[1], -d[0]];              // painting axes (v down); up points away from v
  const T = [0, 0.25, 0.55, 0.85, 1];
  const prof = (arr, t) => { for (let k = 1; k < T.length; k++) if (t <= T[k]) return lerp(arr[k - 1], arr[k], (t - T[k - 1]) / (T[k] - T[k - 1])); return arr[arr.length - 1]; };
  const W = [16, 14, 11, 8, 4], UP = [12, 9, 7, 5, 3], DN = [24, 23, 14, 6, 3];
  const NB = 22, NA = 20, rings = [], rest = [];
  for (let i = 0; i < NB; i++) {
    const t = 0.02 + 0.96 * (i / (NB - 1));
    const hook = t > 0.88 ? (t - 0.88) * 55 : 0;
    const cu = B[0] + d[0] * Lb * t - up[0] * hook, cv = B[1] + d[1] * Lb * t - up[1] * hook;
    const w = prof(W, t), uq = prof(UP, t), dn = prof(DN, t);
    const ring = [], rr = [];
    for (let j = 0; j < NA; j++) {
      const a = (2 * Math.PI * j) / NA, s = Math.sin(a), c = Math.cos(a);
      const h = s >= 0 ? uq * Math.pow(s, 0.8) : dn * -Math.pow(-s, 1.15);
      const z = w * c * (s >= 0 ? 1 : 0.88);
      const u = cu + up[0] * h, v = cv + up[1] * h;
      ring.push(toM(u, v, z).sub(toM(HEAD[0], HEAD[1], 0))); rr.push([u, v, z]);
    }
    rings.push(ring); rest.push(rr);
  }
  const ea = [B[0] - d[0] * 4, B[1] - d[1] * 4, 0], eb = [tip[0] + d[0] * 2 - up[0] * 7, tip[1] + d[1] * 2 - up[1] * 7, 0];
  const h0 = toM(HEAD[0], HEAD[1], 0);
  return loft(rings, rest, toM(...ea).sub(h0), toM(...eb).sub(h0), ea, eb);
}

function headGeometry() {
  const g = new THREE.SphereGeometry(1, 30, 22);
  const P = g.attributes.position, rp = [];
  for (let k = 0; k < P.count; k++) {
    let x = P.getX(k) * HEAD_R[0], y = P.getY(k) * HEAD_R[1], z = P.getZ(k) * HEAD_R[2];
    if (x < 0) x *= 1 - 0.12 * Math.max(0, -y / HEAD_R[1]);      // the nape narrows a little into the neck
    P.setXYZ(k, x * PX, y * PX, z * PX);
    rp.push(HEAD[0] + x, HEAD[1] - y, z);
  }
  g.computeVertexNormals();
  g.setAttribute('restPos', new THREE.Float32BufferAttribute(rp, 3));
  g.setAttribute('restNormal', g.attributes.normal.clone());
  return g;
}

function footGeometry() {
  // webbed foot in foot-local painting pixels: x forward, z sideways; origin under the ankle
  const toes = [[-0.5, 33], [0, 38], [0.5, 33]];
  const tipOf = ([a, l]) => [Math.cos(a) * l, Math.sin(a) * l];
  const s = new THREE.Shape();
  s.moveTo(-5, -6);
  const t0 = tipOf(toes[0]), t1 = tipOf(toes[1]), t2 = tipOf(toes[2]);
  s.lineTo(t0[0] - 2, t0[1] - 2);
  s.quadraticCurveTo(t0[0] + 3, t0[1], t0[0], t0[1] + 2);
  s.quadraticCurveTo(22, -7, t1[0] - 3, t1[1] - 2.5);
  s.quadraticCurveTo(t1[0] + 3, 0, t1[0] - 3, t1[1] + 2.5);
  s.quadraticCurveTo(22, 7, t2[0], t2[1] - 2);
  s.quadraticCurveTo(t2[0] + 3, t2[1], t2[0] - 2, t2[1] + 2);
  s.lineTo(-5, 6);
  s.quadraticCurveTo(-9, 0, -5, -6);
  const g = new THREE.ExtrudeGeometry(s, { depth: 1.6, bevelEnabled: true, bevelThickness: 0.7, bevelSize: 0.7, bevelSegments: 2, curveSegments: 6 });
  g.rotateX(-Math.PI / 2);
  g.scale(PX, PX, PX);
  return { g, toes: toes.map(tipOf) };
}

/* ---------------- the bird ---------------- */

export async function loadPelicanAssets(base = 'assets/pond_lab/', { model = true, species = 'pelican' } = {}) {
  const tl = new THREE.TextureLoader();
  const tex = (n) => new Promise((ok, no) => tl.load(base + n, (t) => { t.anisotropy = 4; ok(t); }, undefined, no));
  const [bill, front, back, side, shape] = await Promise.all([
    tex('pel_side.webp'), tex('pel_front.webp'), tex('pel_back.webp'), tex('pel_plumage.webp'),
    fetch(base + 'pelican_shape.json').then((r) => r.json()),
  ]);
  // the modelled body (scripts/park_render/pond_birds/build_pelican_model.py); without it the procedural one is used
  const glb = model ? await fetch(base + SPECIES[species].model).then((r) => (r.ok ? r.arrayBuffer() : null)).then((b) => (b ? readGlb(b) : null)).catch(() => null) : null;
  return { side, bill, front, back, shape, model: glb };
}

export class Pelican {
  constructor(assets, shared, species = 'pelican') {
    const S = assets.shape;
    const C = this.c = { ...SPECIES[species] };
    C.hipH = (V0 - C.hipV) * PX; C.floatH = (V0 - C.waterV) * PX;
    C.swimIn = C.floatH - 0.05; C.swimOut = C.floatH - 0.7;  // water depth where the feet lose / find the bottom
    C.l1 = C.legs[0] * PX; C.l2 = C.legs[1] * PX;
    this.k = C.scale;
    const HIP_H = C.hipH;
    this.shared = shared;            // {L, V, waterY} uniform objects shared by every bird
    const uni = (o) => ({
      skinOn: { value: o.skin ? 1 : 0 }, mB: { value: new THREE.Matrix4() }, mH: { value: new THREE.Matrix4() },
      tSide: { value: o.bill ? assets.bill : assets.side }, tFront: { value: assets.front }, tBack: { value: assets.back },
      sz: { value: new THREE.Vector4(S.side_w, S.side_h, 0, 0) },
      fb: { value: new THREE.Vector4(S.front_w, S.front_h, S.back_w, S.back_h) },
      ctr: { value: new THREE.Vector2(S.front_centre, S.back_centre) },
      useUV: { value: o.map ? 1 : 0 }, tMap: { value: o.map || null },
      useFB: { value: o.fb ? 1 : 0 }, useB: { value: o.back ? 1 : 0 }, useTex: { value: o.flat ? 0 : 1 }, gloss: { value: o.gloss || 0 },
      wet: { value: o.wet ?? 1 },
      flatCol: { value: new THREE.Color(o.flat || '#ffffff') },
      L: shared.L, V: shared.V, waterY: shared.waterY,
    });
    const mat = (o = {}) => new THREE.ShaderMaterial({ uniforms: uni(o), vertexShader: VERT, fragmentShader: FRAG });

    this.group = new THREE.Group();
    this.group.scale.setScalar(this.k);                // the bird's own space: world = k x internal
    // what lies flat on the ground or the water (shadows, the ring at the waterline, wakes): a group of its own, so a
    // page can draw it under everything that stands (the park) or with the bird (the lab)
    this.flat = new THREE.Group();
    this.flat.scale.setScalar(this.k);
    this.root = new THREE.Group();                // ground point under the bird, turned to the heading
    this.pelvis = new THREE.Group();              // the body, moved by the gait
    this.root.add(this.pelvis);
    this.group.add(this.root);

    this.pelvis.position.y = HIP_H;
    // rig points (painting pixels): the procedural body's, or the modelled body's
    const M = !!assets.model;
    this.headP = M ? C.head : HEAD;
    this.hipU = M ? C.hipU : U0; this.hipZ = M ? C.hipZ : HIP_Z;
    const HEADM = toM(this.headP[0], this.headP[1], 0);
    this.head = new THREE.Group();
    this.headRest = HEADM.clone().sub(new THREE.Vector3(0, HIP_H, 0));   // in pelvis space
    this.group.add(this.head);
    if (M) {
      this.setupSkin(assets.model, mat, HEADM);
      if (C.eyes) {
        const eyeMat = mat({ flat: '#2e1d14', gloss: 0.9 });
        for (const sd of [-1, 1]) {
          const e = new THREE.Mesh(new THREE.SphereGeometry(C.eyes.r * PX, 16, 12), eyeMat);
          e.position.copy(toM(C.eyes.at[0], C.eyes.at[1], sd * C.eyes.z).sub(HEADM));
          this.head.add(e);
        }
      }
    }
    else {
    const body = new THREE.Mesh(bodyGeometry(S), mat({ fb: true }));
    body.position.y = -HIP_H;
    this.pelvis.add(body);

    // head with bill and eyes
    this.head.add(new THREE.Mesh(headGeometry(), mat({ back: true })));
    this.head.add(new THREE.Mesh(billGeometry(), mat({ bill: true })));
    const eyeMat = mat({ flat: '#3a2418', gloss: 0.9 });
    for (const z of [-24, 24]) {
      const e = new THREE.Mesh(new THREE.SphereGeometry(7.2 * PX, 16, 12), eyeMat);
      e.position.copy(toM(339, 103, z * 1.02).sub(toM(HEAD[0], HEAD[1], 0)));
      this.head.add(e);
    }

    // neck: a tube between a point inside the body and one inside the head, rebuilt every frame
    this.neckA = toM(338, 238, 0).sub(new THREE.Vector3(0, HIP_H, 0));              // pelvis space
    this.neckA2 = toM(342, 190, 0).sub(new THREE.Vector3(0, HIP_H, 0));
    this.neckB = toM(306, 132, 0).sub(toM(HEAD[0], HEAD[1], 0));                     // head space
    this.neckB2 = toM(328, 156, 0).sub(toM(HEAD[0], HEAD[1], 0));
    this.NR = 12; this.NS = 18;
    this.neckRadius = (t) => lerp(41, 32, t) * PX;
    const restRings = this.neckRings(this.neckA.clone().add(new THREE.Vector3(0, HIP_H, 0)), this.neckA2.clone().add(new THREE.Vector3(0, HIP_H, 0)),
      this.neckB.clone().add(toM(HEAD[0], HEAD[1], 0)), this.neckB2.clone().add(toM(HEAD[0], HEAD[1], 0)), new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, 0, 1));
    const restPx = restRings.rings.map((r) => r.map(toP));
    this.neckGeo = loft(restRings.rings, restPx, restRings.capA, restRings.capB, toP(restRings.capA), toP(restRings.capB));
    this.neck = new THREE.Mesh(this.neckGeo, mat({ fb: true }));
    this.neck.frustumCulled = false;
    this.group.add(this.neck);
    }

    // legs
    const legMat = mat({ flat: C.colours[0], wet: 0 }), webMat = mat({ flat: C.colours[1], wet: 0 }), toeMat = mat({ flat: C.colours[2], wet: 0 });
    const cyl = (r0, r1) => new THREE.Mesh(new THREE.CylinderGeometry(r1, r0, 1, 10, 1), legMat);
    const ball = (r) => new THREE.Mesh(new THREE.SphereGeometry(r, 10, 8), legMat);
    const fg = footGeometry();
    this.legs = [0, 1].map((i) => {
      const side = i ? 1 : -1;
      const g = { side, upper: cyl(4.6 * PX, 3.4 * PX), lower: cyl(3.2 * PX, 2.9 * PX), knee: ball(3.6 * PX), ankle: ball(3.1 * PX), foot: new THREE.Group() };
      const web = new THREE.Mesh(fg.g, webMat);
      g.foot.add(web);
      for (const [tx, tz] of fg.toes) {
        const toe = new THREE.Mesh(new THREE.CylinderGeometry(1.2 * PX, 2.2 * PX, 1, 6, 1), toeMat);
        const len = Math.hypot(tx, tz) * PX;
        toe.position.set(tx * PX / 2, 2.6 * PX, tz * PX / 2);
        toe.scale.y = len;
        toe.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(tx, 0, tz).normalize());
        g.foot.add(toe);
      }
      g.foot.scale.setScalar(C.foot);
      g.hip = toM(this.hipU, C.hipV, side * this.hipZ).sub(new THREE.Vector3(0, HIP_H, 0));   // pelvis space
      for (const k of ['upper', 'lower', 'knee', 'ankle', 'foot']) this.group.add(g[k]);
      return g;
    });

    // contact shadows (land) and the ring where the body meets the water (swimming)
    const blob = blobTexture();
    const shadowMat = (o) => new THREE.MeshBasicMaterial({ map: blob, color: 0x22300f, transparent: true, opacity: o, depthWrite: false });
    const flatQuad = () => { const q = new THREE.PlaneGeometry(1, 1); q.rotateX(-Math.PI / 2); return q; };
    this.bodyShadow = new THREE.Mesh(flatQuad(), shadowMat(0.32));
    this.footShadows = [0, 1].map(() => new THREE.Mesh(flatQuad(), shadowMat(0.4)));
    this.flat.add(this.bodyShadow, ...this.footShadows);
    this.ring = new THREE.Mesh(flatQuad(), new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, uniforms: { t: { value: 0 }, a: { value: 1 } },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: `varying vec2 vUv; uniform float t; uniform float a;
        void main(){ vec2 q = vUv * 2.0 - 1.0; float d = length(q);
          float ang = atan(q.y, q.x);
          float wob = 0.012 * sin(ang * 7.0 + t * 2.3) + 0.01 * sin(ang * 3.0 - t * 1.7);
          float rim = smoothstep(0.80, 0.86, d + wob) * (1.0 - smoothstep(0.86, 0.97, d + wob));
          float shade = smoothstep(0.55, 0.84, d) * (1.0 - smoothstep(0.84, 0.88, d));
          vec3 c = mix(vec3(0.16, 0.30, 0.38), vec3(0.93, 0.97, 0.98), rim / max(rim + shade * 0.6, 1e-3));
          gl_FragColor = vec4(c, a * max(rim * 0.75, shade * 0.22)); }`,
    }));
    this.flat.add(this.ring);
    this.wakes = [];
    this.wakeGeo = flatQuad();

    this.groundAt = () => 0;                         // the world's ground height; the page sets it (pond-lab.js)
    this.place(0, 0, 0);
  }

  neckRings(A, A2, B, B2, sideA, sideB) {
    // cubic Bezier A -> A2 ... B2 -> B; ring frames twist from the body's side axis to the head's
    const P = (t) => {
      const s = 1 - t;
      return A.clone().multiplyScalar(s * s * s).add(A2.clone().multiplyScalar(3 * s * s * t)).add(B2.clone().multiplyScalar(3 * s * t * t)).add(B.clone().multiplyScalar(t * t * t));
    };
    const rings = [];
    for (let i = 0; i < this.NR; i++) {
      const t = i / (this.NR - 1);
      const c = P(t), T = P(Math.min(1, t + 0.01)).sub(P(Math.max(0, t - 0.01))).normalize();
      const side = sideA.clone().lerp(sideB, t);
      const Nn = side.sub(T.clone().multiplyScalar(side.dot(T))).normalize();
      const Bn = new THREE.Vector3().crossVectors(T, Nn);
      const r = this.neckRadius(t), ring = [];
      for (let j = 0; j < this.NS; j++) {
        const a = (2 * Math.PI * j) / this.NS;
        ring.push(c.clone().addScaledVector(Bn, Math.cos(a) * r).addScaledVector(Nn, Math.sin(a) * r));
      }
      rings.push(ring);
    }
    return { rings, capA: P(0), capB: P(1) };
  }

  /* put the bird somewhere, standing or floating, feet under it */
  /* put the bird somewhere; it floats or stands depending on the water under it (groundAt: height of the ground or
     the pond's bottom, 0 = the bank, negative under water) */
  place(x, z, heading) {
    x /= this.k; z /= this.k;                      // world (park units) -> the bird's own space
    this.pos = new THREE.Vector3(x, 0, z);
    this.mode = -this.gAt(x, z) > this.c.swimIn ? 'swim' : 'walk';
    this.yS = sp(this.mode === 'swim' ? -this.c.floatH : this.gAt(x, z));
    this.th = heading; this.w = 0; this.v = 0; this.acc = 0; this.time = 0;
    this.cmd = { speed: 0, heading, wMax: null };
    this.lat = sp(); this.hy = sp(); this.look = sp(); this.nod = sp(); this.bank = sp();
    this.ph = 0; this.lastLand = -1; this.lastFoot = 1; this.wakeT = 0;
    this.feet = [0, 1].map((i) => {
      const r = this.restFoot(i, 0);
      return { p: r.p.clone(), yaw: r.yaw, planted: true, t: 0, sp: r.p.clone(), syaw: r.yaw, tp: r.p.clone(), tyaw: r.yaw, arc: 1, spread: 1, pitch: 0, w: 1 };
    });
    this.hp = null;
    this.wakes.forEach((w) => this.flat.remove(w.m));
    this.wakes = [];
    this.depth = -this.gAt(x, z);
    this.update(0);
    this.hp = null;
  }

  gAt(x, z) { return this.groundAt(x * this.k, z * this.k) / this.k; }
  get wpos() { return this.pos.clone().multiplyScalar(this.k); }   // park-unit world position
  get wdepth() { return this.depth * this.k; }

  restFoot(i, lead) {
    const side = i ? 1 : -1;
    const th = this.th + this.w * lead, thm = this.th + this.w * lead * 0.5;
    const d = this.v * lead;
    const px = this.pos.x + Math.cos(thm) * d, pz = this.pos.z + Math.sin(thm) * d;
    const fz = side * this.hipZ * PX * 1.05, fx = (this.hipU - U0) * PX + 0.15;
    return {
      p: (() => { const x = px + Math.cos(th) * fx - Math.sin(th) * fz, z = pz + Math.sin(th) * fx + Math.cos(th) * fz; return new THREE.Vector3(x, this.gAt(x, z), z); })(),
      yaw: th + side * 0.14,
    };
  }

  update(dt) {
    this.time += dt;
    const c = this.cmd, walk = this.mode === 'walk';
    // heading: turn rate and turn acceleration limits
    const err = c.heading - this.th;
    const T = this.c.turn, wMax = c.wMax ?? (walk ? T.walk : T.swim);
    const wDes = clamp(err * 2.2, -wMax, wMax);
    const aMax = walk ? T.accWalk : T.accSwim;
    if (dt > 0) this.w += clamp(wDes - this.w, -aMax * dt, aMax * dt);
    this.th += this.w * dt;
    // speed
    let vDes = c.speed / this.k;                     // the page asks in park units per second
    const bd0 = this.c.bend, bend = bd0 == null ? (walk ? 0.35 : 0.4) : typeof bd0 === 'object' ? bd0[walk ? 'walk' : 'swim'] : bd0;
    vDes *= clamp(1 - Math.max(0, Math.abs(err) - 0.2) / (walk ? 1.4 : 1.0), bend, 1);   // slower into a bend
    const acc = walk ? (this.c.acc?.walk ?? 3.5) : (this.c.acc?.swim ?? 2.2);   // (internal units / s^2; a page may set c.acc)
    const dv = clamp(vDes - this.v, -acc * (walk ? 3 : 1) * dt, acc * dt);   // on foot it brakes hard (feet on the ground)
    this.v += dv;
    if (dt > 0) this.acc += ((dv / dt) - this.acc) * Math.min(1, dt / 0.35);   // smoothed: the lean must not flicker
    let vEff = this.v;
    if (!walk) {
      const drive = Math.min(1, Math.abs(this.v) * this.k / (this.c.speed.swim * 0.4) + Math.abs(this.w) * 0.8);
      this.ph += dt * 2 * Math.PI * lerp(0.35, 1.1, drive) * this.c.paddle;
      // a smooth glide: the paddling feet are under water, the body does not surge with each stroke
    }
    this.pos.x += Math.cos(this.th) * vEff * dt;
    this.pos.z += Math.sin(this.th) * vEff * dt;
    // water under the bird: it floats where its feet cannot reach the bottom and stands / walks where they can
    const gh = this.gAt(this.pos.x, this.pos.z);
    this.depth = -gh;
    if (this.mode === 'swim' && this.depth < this.c.swimOut) this.toWalk();
    else if (this.mode === 'walk' && this.depth > this.c.swimIn) this.mode = 'swim';
    spring(this.yS, this.mode === 'swim' ? -this.c.floatH : gh, this.mode === 'swim' ? 3 : 8, dt);
    this.root.position.set(this.pos.x, this.yS.x, this.pos.z);
    this.root.rotation.y = -this.th;
    if (this.mode === 'walk') this.gait(dt); else this.swim(dt);
    this.root.updateMatrixWorld(true);
    this.updateHead(dt);
    this.updateNeck();
    this.updateLegs();
    this.updateGround(dt);
  }

  /* the feet find the bottom: both stand where they are, the gait takes over from there */
  toWalk() {
    this.mode = 'walk';
    this.feet.forEach((f) => { f.p.y = this.gAt(f.p.x, f.p.z); f.planted = true; f.w = 1; f.spread = 1; f.pitch = 0; });
    this.lastLand = this.time;
  }

  gait(dt) {
    const v = Math.abs(this.v), moving = v > 0.12 || Math.abs(this.w) > 0.06;
    const G = this.c.gait;
    this.swingT = G.swing - G.swingK * Math.min(v, 4);
    this.stepD = G.step + G.stepK * v;
    const halfStance = clamp(this.stepD / Math.max(v, 0.01), G.stance[0], G.stance[1]);
    let swinging = -1;
    this.feet.forEach((f, i) => {
      if (f.planted) { f.w = Math.min(1, f.w + dt / 0.12); return; }
      swinging = i;
      f.t += dt / this.swingT;
      const remain = Math.max(0, 1 - f.t) * this.swingT;
      if (f.t < 0.75) { const r = this.restFoot(i, remain + halfStance * (moving ? 1 : 0)); f.tp.copy(r.p); f.tyaw = r.yaw; }
      const t = Math.min(1, f.t), s = ease(t);
      f.p.x = lerp(f.sp.x, f.tp.x, s); f.p.z = lerp(f.sp.z, f.tp.z, s);
      f.p.y = lerp(f.sp.y, f.tp.y, s) + f.arc * Math.sin(Math.PI * Math.pow(t, 0.85));
      f.yaw = f.syaw + wrap(f.tyaw - f.syaw) * s;
      f.spread = 1 - 0.5 * Math.sin(Math.PI * t);                  // the web folds while the foot is in the air
      f.pitch = -0.55 * Math.sin(Math.PI * Math.min(1, t * 1.15)) * (1 - 0.4 * t);   // toes hang, then reach forward
      f.w = 0;
      if (f.t >= 1) {
        f.planted = true; f.p.y = this.gAt(f.p.x, f.p.z); f.pitch = 0; f.spread = 1;
        if (f.p.y < -0.2) this.ripple(f.p, 0.35);                  // a step in the shallows rings the water
        this.lastLand = this.time; this.lastFoot = i;
        this.hy.v -= 0.35 + 0.12 * v;                             // weight settles onto the new foot
      }
    });
    // a planted foot left far behind (a quick turn while walking): it steps at once, even while the other is in the air
    if (swinging >= 0) {
      const o = 1 - swinging, f = this.feet[o];
      if (f.planted) {
        const r = this.restFoot(o, 0);
        if (Math.hypot(f.p.x - r.p.x, f.p.z - r.p.z) + 2.4 * Math.abs(wrap(f.yaw - r.yaw)) > Math.max(2.2 * this.stepD, 0.75 * (this.c.l1 + this.c.l2))) {
          const q = this.restFoot(o, this.swingT * 0.7);
          f.planted = false; f.t = 0.15; f.sp.copy(f.p); f.syaw = f.yaw; f.tp.copy(q.p); f.tyaw = q.yaw;
          f.arc = clamp(0.32 * Math.hypot(q.p.x - f.p.x, q.p.z - f.p.z), 0.45, 1.25);
        }
      }
    }
    if (swinging < 0 && this.time - this.lastLand > (moving ? 0.06 : 0.22)) {
      const err = this.feet.map((f, i) => { const r = this.restFoot(i, 0); return Math.hypot(f.p.x - r.p.x, f.p.z - r.p.z) + 2.4 * Math.abs(wrap(f.yaw - r.yaw)); });
      const th = moving ? this.stepD : 0.35;
      const o = 1 - this.lastFoot, l = this.lastFoot;
      let pick = -1;
      if (v > 0.6) {
        // steady walking: the other foot lifts half a cycle after this one landed, so the steps stay even
        const stance = (halfStance * v + this.stepD) / v, d = Math.max(0.05, (stance - this.swingT) / 2);
        if ((this.time - this.lastLand >= d && err[o] > th * 0.3) || err[o] > th * 1.3) pick = o;
      } else if (err[o] > th * 0.55 && Math.max(err[o], err[l]) > th) pick = o;
      else if (err[l] > th * 1.5) pick = l;
      if (pick >= 0) {
        const f = this.feet[pick];
        const r = this.restFoot(pick, this.swingT + halfStance * (moving ? 1 : 0));
        f.planted = false; f.t = 0; f.sp.copy(f.p); f.syaw = f.yaw; f.tp.copy(r.p); f.tyaw = r.yaw;
        f.arc = clamp(0.32 * Math.hypot(r.p.x - f.p.x, r.p.z - f.p.z), 0.45, 1.25);
        swinging = pick;
      }
    }
    // the body over the feet: weight shifts over the supporting foot, rises as it vaults over it, dips on landing
    const s = new THREE.Vector3(-Math.sin(this.th), 0, Math.cos(this.th));
    let latT = 0, n = 0;
    this.feet.forEach((f) => { if (f.planted) { latT += f.p.clone().sub(this.pos).dot(s) * f.w; n += f.w; } });
    latT = n > 0 ? (latT / n) * G.shift : 0;
    spring(this.lat, latT, 7, dt);
    let bobT = 0, wig = 0;
    if (swinging >= 0) {
      const f = this.feet[swinging], k = Math.sin(Math.PI * Math.min(1, f.t));
      bobT = (G.bob + G.bobK * v) * k;
      wig = this.legs[swinging].side * G.twist * k;
    }
    spring(this.hy, bobT, 11, dt);
    spring(this.bank, wig, 9, dt);
    this.pelvis.position.set(0, this.c.hipH + this.hy.x, this.lat.x);
    // on a slope the body leans with it (down into the water, up out of it)
    const fx = Math.cos(this.th) * 3, fz = Math.sin(this.th) * 3;
    const slope = (this.gAt(this.pos.x + 2 * fx, this.pos.z + 2 * fz) - this.gAt(this.pos.x - 2 * fx, this.pos.z - 2 * fz)) / 12;
    spring(this.nodS ??= sp(), clamp(Math.atan(slope) * 0.5, -0.1, 0.1), 2, dt);
    this.pelvis.rotation.set(this.lat.x * G.roll, this.bank.x, -(0.02 + 0.008 * v) - clamp(this.acc * 0.012, -0.03, 0.03) + this.hy.x * 0.05 + this.nodS.x);
  }

  swim(dt) {
    const t = this.time;
    spring(this.bank, clamp(-this.w * 0.06, -0.05, 0.05), 3, dt);
    spring(this.lat, 0, 4, dt);
    spring(this.hy, 0.05 * Math.sin(2 * Math.PI * 0.42 * t), 6, dt);
    this.root.position.y = this.yS.x + this.hy.x;
    this.root.updateMatrixWorld(true);
    this.pelvis.position.set(0, this.c.hipH, 0);
    this.pelvis.rotation.set(this.bank.x + 0.012 * Math.sin(t * 1.3), 0, -0.01 + 0.008 * Math.sin(t * 0.9));
    // paddling: each foot strokes back with the web open, comes forward folded
    this.feet.forEach((f, i) => {
      const q = this.ph + i * Math.PI, power = Math.cos(q) < 0;
      const lx = -1.4 + 1.5 * Math.sin(q), ly = this.c.hipH - 5.0, lz = (i ? 1 : -1) * this.hipZ * PX * 1.2;
      f.p.copy(this.root.localToWorld(new THREE.Vector3(lx, ly, lz))).multiplyScalar(1 / this.k);
      f.yaw = this.th + (i ? 1 : -1) * 0.25;
      f.spread = power ? 1 : 0.45; f.pitch = power ? 0.2 : -0.5; f.planted = false;
      f.p.y = Math.max(f.p.y, this.gAt(f.p.x, f.p.z) + 0.3);
    });
  }

  updateHead(dt) {
    this.pelvis.updateMatrixWorld(true);
    const target = this.pelvis.localToWorld(this.headRest.clone()).multiplyScalar(1 / this.k);
    if (!this.hp || dt === 0) this.hp = { x: sp(target.x), y: sp(target.y), z: sp(target.z) };
    const k = this.mode === 'walk' ? 18 : 12;
    for (const a of ['x', 'y', 'z']) spring(this.hp[a], target[a], k, dt);
    const p = new THREE.Vector3(this.hp.x.x, this.hp.y.x, this.hp.z.x);
    const off = p.clone().sub(target);
    if (off.length() > 0.3) p.copy(target).add(off.setLength(0.3));
    spring(this.look, clamp(this.w * 0.5, -0.5, 0.5), 5, dt);
    spring(this.nod, clamp(-this.hy.v * 0.06, -0.06, 0.06), 8, dt);
    this.head.position.copy(p);
    this.head.rotation.set(this.pelvis.rotation.x * (this.skin ? 0.9 : 0.25), -this.th - this.look.x, this.pelvis.rotation.z * 0.3 + this.nod.x, 'YXZ');
    this.head.updateMatrixWorld(true);
  }

  /* the modelled body: one mesh, each vertex follows the body, the head, or a blend of the two along the neck */
  setupSkin(model, mat, HEADM) {
    const geo = model.geometry.clone(), P = geo.attributes.position, n = P.count;   // own copy: several birds share a model
    this.skinRest = Float32Array.from(P.array);
    this.skinW = new Float32Array(n);
    const rp = new Float32Array(n * 3);
    const sm = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
    const key = new Map(), weld = new Int32Array(n), rigid = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      const u = P.getX(i) / PX + U0, v = V0 - P.getY(i) / PX, z = P.getZ(i) / PX;
      rp[3 * i] = u; rp[3 * i + 1] = v; rp[3 * i + 2] = z;
      // head, face and bill move as one rigid piece; the neck and the nape blend (smoothed over the surface below)
      const core = this.c.rigid(u, v);
      rigid[i] = core ? 1 : 0;
      this.skinW[i] = core ? 1 : this.c.blend(u, v, sm);
      const k = `${P.getX(i).toFixed(4)},${P.getY(i).toFixed(4)},${P.getZ(i).toFixed(4)}`;
      if (!key.has(k)) key.set(k, key.size);
      weld[i] = key.get(k);                                     // uv seams split vertices; normals are shared across them
    }
    this.weld = weld; this.weldN = new Float32Array(key.size * 3);
    // smooth the weights over the surface (welded neighbours), so no triangle is pulled apart between head and body
    const nb = Array.from({ length: key.size }, () => new Set()), idx = geo.index.array;
    for (let f = 0; f < idx.length; f += 3) for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) if (a !== b) nb[weld[idx[f + a]]].add(weld[idx[f + b]]);
    let ww = new Float32Array(key.size), rg = new Uint8Array(key.size);
    for (let i = 0; i < n; i++) { ww[weld[i]] = this.skinW[i]; rg[weld[i]] |= rigid[i]; }
    for (let it = 0; it < 10; it++) {
      const nx = new Float32Array(key.size);
      for (let k = 0; k < key.size; k++) {
        if (rg[k]) { nx[k] = 1; continue; }
        let sum = ww[k], c = 1;
        for (const j of nb[k]) { sum += ww[j]; c++; }
        nx[k] = sum / c;
      }
      ww = nx;
    }
    for (let i = 0; i < n; i++) this.skinW[i] = ww[weld[i]];
    geo.setAttribute('restPos', new THREE.BufferAttribute(rp, 3));
    geo.setAttribute('restNormal', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    model.texture.anisotropy = 4;
    this.skin = new THREE.Mesh(geo, mat({ map: model.texture, skin: true }));
    this.skin.frustumCulled = false;
    this.group.add(this.skin);
    this.headM = HEADM;
    this.mB = new THREE.Matrix4(); this.mH = new THREE.Matrix4();
  }

  /* the skin follows the body and the head on the graphics card (VERT: skinOn, mB, mH, skinW). The first call also
     poses it once on the processor, for the normals the painting is looked up with (restNormal), then hands over. */
  updateSkin() {
    const T = this.skinT || (this.skinT = new THREE.Matrix4());
    const ik = 1 / this.k;
    this.mB.makeScale(ik, ik, ik).multiply(this.pelvis.matrixWorld).multiply(T.makeTranslation(0, -this.c.hipH, 0));
    this.mH.makeScale(ik, ik, ik).multiply(this.head.matrixWorld).multiply(T.makeTranslation(-this.headM.x, -this.headM.y, -this.headM.z));
    if (!this.skinGPU) {
      const mB = this.mB.elements, mH = this.mH.elements;
      const geo = this.skin.geometry, n = this.skinW.length, R = this.skinRest, W = this.skinW, out = new Float32Array(R.length);
      for (let i = 0; i < n; i++) {
        const x = R[3 * i], y = R[3 * i + 1], z = R[3 * i + 2], w = W[i], b = 1 - w;
        out[3 * i] = b * (mB[0] * x + mB[4] * y + mB[8] * z + mB[12]) + w * (mH[0] * x + mH[4] * y + mH[8] * z + mH[12]);
        out[3 * i + 1] = b * (mB[1] * x + mB[5] * y + mB[9] * z + mB[13]) + w * (mH[1] * x + mH[5] * y + mH[9] * z + mH[13]);
        out[3 * i + 2] = b * (mB[2] * x + mB[6] * y + mB[10] * z + mB[14]) + w * (mH[2] * x + mH[6] * y + mH[10] * z + mH[14]);
      }
      geo.attributes.restNormal.array.set(this.weldNormals(out)); geo.attributes.restNormal.needsUpdate = true;
      // from now on: the rest shape with its own normals, moved by the shader
      geo.attributes.position.array.set(R); geo.attributes.position.needsUpdate = true;
      geo.attributes.normal.array.set(this.weldNormals(R)); geo.attributes.normal.needsUpdate = true;
      geo.setAttribute('skinW', new THREE.BufferAttribute(Float32Array.from(W), 1));
      this.skinGPU = true;
    }
    const u = this.skin.material.uniforms;
    u.mB.value.copy(this.mB); u.mH.value.copy(this.mH);
  }

  weldNormals(pos) {                                    // smooth normals of a shape of the skin, shared over the welded vertices
    const idx = this.skin.geometry.index.array, WN = this.weldN.fill(0), wd = this.weld, N = new Float32Array(wd.length * 3);
    for (let f = 0; f < idx.length; f += 3) {
      const a = 3 * idx[f], b2 = 3 * idx[f + 1], c = 3 * idx[f + 2];
      const ux = pos[b2] - pos[a], uy = pos[b2 + 1] - pos[a + 1], uz = pos[b2 + 2] - pos[a + 2];
      const vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      for (const k of [idx[f], idx[f + 1], idx[f + 2]]) { const q = 3 * wd[k]; WN[q] += nx; WN[q + 1] += ny; WN[q + 2] += nz; }
    }
    for (let i = 0; i < wd.length; i++) {
      const q = 3 * wd[i], l = Math.hypot(WN[q], WN[q + 1], WN[q + 2]) || 1;
      N[3 * i] = WN[q] / l; N[3 * i + 1] = WN[q + 1] / l; N[3 * i + 2] = WN[q + 2] / l;
    }
    return N;
  }

  updateNeck() {
    if (this.skin) { this.updateSkin(); return; }
    const ik = 1 / this.k, A = this.pelvis.localToWorld(this.neckA.clone()).multiplyScalar(ik), A2 = this.pelvis.localToWorld(this.neckA2.clone()).multiplyScalar(ik);
    const B = this.head.localToWorld(this.neckB.clone()).multiplyScalar(ik), B2 = this.head.localToWorld(this.neckB2.clone()).multiplyScalar(ik);
    const sA = new THREE.Vector3(0, 0, 1).transformDirection(this.pelvis.matrixWorld);
    const sB = new THREE.Vector3(0, 0, 1).transformDirection(this.head.matrixWorld);
    const { rings, capA, capB } = this.neckRings(A, A2, B, B2, sA, sB);
    const P = this.neckGeo.attributes.position;
    let k = 0;
    for (const ring of rings) for (const q of ring) P.setXYZ(k++, q.x, q.y, q.z);
    P.setXYZ(k++, capA.x, capA.y, capA.z);
    P.setXYZ(k++, capB.x, capB.y, capB.z);
    P.needsUpdate = true;
    this.neckGeo.computeVertexNormals();
  }

  updateLegs() {
    const fwd = new THREE.Vector3(Math.cos(this.th), 0, Math.sin(this.th));
    const side = new THREE.Vector3(-Math.sin(this.th), 0, Math.cos(this.th));
    this.legs.forEach((g, i) => {
      const f = this.feet[i];
      const H = this.pelvis.localToWorld(g.hip.clone()).multiplyScalar(1 / this.k);
      const A = f.p.clone(); A.y += ANKLE_H;
      const pole = fwd.clone().multiplyScalar(-1).addScaledVector(side, g.side * 0.25);
      const K = twoBone(H, A, this.c.l1, this.c.l2, pole);
      place(g.upper, H, K); place(g.lower, K, A);
      g.knee.position.copy(K); g.ankle.position.copy(A);
      g.foot.position.copy(f.p);
      g.foot.rotation.set(0, -f.yaw, f.pitch, 'YXZ');
      g.foot.scale.set(1, 1, f.spread);
    });
  }

  updateGround(dt) {
    const lx = 0.55, lz = 0.75;                                  // the light comes from the upper left
    const sm = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
    // contact shadows where the ground is dry, fading out as the water gets deeper
    const dryAt = (x, z) => 1 - sm(0.05, 0.5, -this.gAt(x, z));
    const walk = this.mode === 'walk';
    const b = this.bodyShadow;
    b.position.set(this.pos.x + lx + Math.cos(this.th) * 0.3, 0.02, this.pos.z + lz + Math.sin(this.th) * 0.3);
    b.rotation.y = -this.th; b.scale.set(20, 1, 11);
    b.material.opacity = 0.32 * dryAt(b.position.x, b.position.z);
    b.visible = walk && b.material.opacity > 0.01;
    this.feet.forEach((f, i) => {
      const m = this.footShadows[i], h = Math.max(0, f.p.y - this.gAt(f.p.x, f.p.z));
      m.position.set(f.p.x + Math.cos(f.yaw) * 1.2 + h * 0.4, 0.03, f.p.z + Math.sin(f.yaw) * 1.2 + h * 0.5);
      m.rotation.y = -f.yaw; m.scale.set(4.2 + h, 1, 3.2 * f.spread + h);
      m.material.opacity = 0.42 / (1 + h * 1.4) * dryAt(f.p.x, f.p.z);
      m.visible = walk && m.material.opacity > 0.01;
    });
    // the ring where the water meets the body: full when floating, smaller while wading, none on land
    const wet = this.mode === 'swim' ? 1 : sm(3.8, 5.4, this.depth);
    const k = Math.sqrt(clamp((this.depth - 3.8) / (this.c.floatH - 3.8), 0.35, 1));
    this.ring.visible = wet > 0.01;
    this.ring.position.set(this.pos.x + Math.cos(this.th) * 0.6, 0.02, this.pos.z + Math.sin(this.th) * 0.6);
    this.ring.rotation.y = -this.th;
    this.ring.scale.set(25.5 * k, 1, 13.5 * k);
    this.ring.material.uniforms.t.value = this.time;
    this.ring.material.uniforms.a.value = wet;
    // rings left behind on the water while the bird swims or turns
    this.wakeT += dt * Math.min(1, Math.abs(this.v) / 2 + Math.abs(this.w)) * (wet > 0.3 ? 1 : 0);
    if (this.wakeT > 0.7) {
      this.wakeT = 0;
      this.addRing(this.ring.position, this.ring.rotation.y, 25.5 * k, 13.5 * k, 0.45, 2.4, 0.55 * wet);
    }
    this.wakes = this.wakes.filter((w) => {
      w.age += dt;
      const g = 1 + w.age * w.grow;
      w.m.scale.set(w.sx * g, 1, w.sz * g);
      w.m.material.uniforms.a.value = Math.max(0, w.a0 * (1 - w.age / w.life));
      w.m.material.uniforms.t.value = this.time;
      if (w.age > w.life) { this.flat.remove(w.m); (this.wakePool || (this.wakePool = [])).push(w.m); return false; }   // kept for the next wake
      return true;
    });
  }

  addRing(p, yaw, sx, sz, grow, life, a0) {
    const m = this.wakePool?.pop() || new THREE.Mesh(this.wakeGeo, this.ring.material.clone());   // a used one if there is one
    m.position.set(p.x, 0.02, p.z); m.rotation.y = yaw;
    this.flat.add(m);
    this.wakes.push({ m, age: 0, sx, sz, grow, life, a0 });
  }

  /* a foot set down in shallow water */
  ripple(p, a0) { this.addRing(p, 0, 4, 4, 1.6, 1.3, a0 * 1.6); }
}

function twoBone(H, A, a, b, pole) {
  const d = A.clone().sub(H);
  const len = clamp(d.length(), Math.abs(a - b) + 1e-3, a + b - 1e-3);
  const dir = d.normalize();
  const ca = (a * a + len * len - b * b) / (2 * a * len);
  const perp = pole.clone().sub(dir.clone().multiplyScalar(pole.dot(dir))).normalize();
  return H.clone().addScaledVector(dir, a * ca).addScaledVector(perp, a * Math.sqrt(Math.max(0, 1 - ca * ca)));
}

const Y = new THREE.Vector3(0, 1, 0);
function place(m, P, Q) {
  const d = Q.clone().sub(P);
  m.position.copy(P).addScaledVector(d, 0.5);
  m.scale.set(1, d.length(), 1);
  m.quaternion.setFromUnitVectors(Y, d.normalize());
}

function blobTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.5, 'rgba(255,255,255,.55)'); g.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = g; x.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(c);
}
