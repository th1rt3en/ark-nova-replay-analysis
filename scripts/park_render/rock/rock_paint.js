/* painted rocks: faceted slabs (side facets shaded by which way they face, a lit rim, a dark damp foot), rounded
   boulders, all filled with soft tonal patches and many small brush strokes, under a wobble-and-grain filter */
const f = (n) => +(+n).toFixed(1);
const rnd = (s) => () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; };
let UID = 0;
const poly = (pts) => 'M' + pts.map((p) => `${f(p[0])} ${f(p[1])}`).join('L') + 'Z';
function smooth(pts) {
  const n = pts.length; let d = '';
  for (let i = 0; i < n; i++) {
    const p0 = pts[(i - 1 + n) % n], p1 = pts[i], p2 = pts[(i + 1) % n], p3 = pts[(i + 2) % n];
    if (!i) d += `M${f(p1[0])} ${f(p1[1])}`;
    d += `C${f(p1[0] + (p2[0] - p0[0]) / 6)} ${f(p1[1] + (p2[1] - p0[1]) / 6)} ${f(p2[0] - (p3[0] - p1[0]) / 6)} ${f(p2[1] - (p3[1] - p1[1]) / 6)} ${f(p2[0])} ${f(p2[1])}`;
  }
  return d + 'Z';
}
const mix = (a, b, t) => { const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)); const A = p(a), B = p(b); return '#' + A.map((v, i) => Math.round(v + (B[i] - v) * t).toString(16).padStart(2, '0')).join(''); };
const bbox = (pts) => [Math.min(...pts.map((p) => p[0])), Math.min(...pts.map((p) => p[1])), Math.max(...pts.map((p) => p[0])), Math.max(...pts.map((p) => p[1]))];
// jag an outline: midpoints pushed in and out a little, so edges read as broken stone
function jag(pts, r, amt = 6) {
  const out = [];
  pts.forEach((p, i) => { const q = pts[(i + 1) % pts.length]; out.push(p); const n = 1 + Math.floor(Math.hypot(q[0] - p[0], q[1] - p[1]) / 22); for (let k = 1; k <= n; k++) { const t = k / (n + 1); out.push([p[0] + (q[0] - p[0]) * t + (r() - .5) * amt, p[1] + (q[1] - p[1]) * t + (r() - .5) * amt * .6]); } });
  return out;
}
// fill a region with paint: base, soft tonal patches, brush strokes along `ang`, a few pale and dark flecks
function paintIn(d, box, base, light, dark, r, o = {}) {
  const id = 'c' + (UID++), [x0, y0, x1, y1] = box, W = x1 - x0, H = y1 - y0;
  let s = `<clipPath id="${id}"><path d="${d}"/></clipPath><path d="${d}" fill="${base}"/><g clip-path="url(#${id})">`;
  let soft = '';
  for (let i = 0; i < (o.patches || 7); i++) soft += `<ellipse cx="${f(x0 + r() * W)}" cy="${f(y0 + r() * H)}" rx="${f(W * (.12 + r() * .22))}" ry="${f(H * (.12 + r() * .25))}" fill="${r() > .5 ? light : dark}" opacity="${f(.25 + r() * .3)}"/>`;
  if (o.grad) soft += o.grad;
  s += `<g filter="url(#soft)">${soft}</g>`;
  const ang = o.ang ?? -.25, n = o.strokes ?? Math.round(W * H / 55);
  for (let i = 0; i < n; i++) {
    const x = x0 + r() * W, y = y0 + r() * H, L = 3 + r() * (o.len || 9), a = ang + (r() - .5) * .5;
    const c = r() < .55 ? light : dark;
    s += `<path d="M${f(x)} ${f(y)}l${f(Math.cos(a) * L * .45)} ${f(Math.sin(a) * L * .45)}" stroke="${c}" stroke-width="${f(1.2 + r() * 1.8)}" stroke-linecap="round" opacity="${f(.12 + r() * .2)}"/>`;
  }
  for (let i = 0; i < n * 1.6; i++) { const q = r(); s += `<circle cx="${f(x0 + r() * W)}" cy="${f(y0 + r() * H)}" r="${f(.25 + r() * .55)}" fill="${q > .6 ? light : q > .2 ? dark : '#1E1A24'}" opacity="${f(.25 + r() * .3)}"/>`; }
  return s + (o.inner || '') + '</g>';
}
/* a slab of rock: top outline (screen, clockwise from the left), its height h; returns the painted group */
function slab(top, h, pal, seed, o = {}) {
  const r = rnd(seed * 31 + 7), [L, M, D, O] = pal;
  top = jag(top, r, o.jag ?? 7);
  const foot = top.map(([x, y]) => [x + (r() - .5) * 2, y + h * (.75 + r() * .45)]);
  const c = top.reduce((a, p) => [a[0] + p[0] / top.length, a[1] + p[1] / top.length], [0, 0]);
  let s = '';
  // side facets, back to front
  const faces = [];
  for (let i = 0; i < top.length; i++) {
    const j = (i + 1) % top.length, p = top[i], q = top[j];
    let nx = q[1] - p[1], ny = -(q[0] - p[0]); const m = (p[0] + q[0]) / 2 - c[0], mm = (p[1] + q[1]) / 2 - c[1];
    if (nx * m + ny * mm < 0) { nx = -nx; ny = -ny; }
    const ln = Math.hypot(nx, ny); nx /= ln; ny /= ln;
    if (ny < -.15) continue;
    faces.push([Math.max(p[1], q[1]), [p, q, foot[j], foot[i]], nx]);
  }
  faces.sort((a, b) => a[0] - b[0]);
  for (const [, quad, nx] of faces) {
    const lit = Math.max(0, Math.min(1, .45 - nx * .45));            // facing left (toward the sun) lighter
    const base = mix(D, M, lit * .85), bb = bbox(quad);
    const grad = `<rect x="${f(bb[0])}" y="${f((bb[1] + bb[3]) / 2)}" width="${f(bb[2] - bb[0])}" height="${f((bb[3] - bb[1]) / 2 + 2)}" fill="${mix(D, '#2A2438', .45)}" opacity=".55"/>`;   // damp, darker foot
    s += `<g>${paintIn(poly(quad), bb, base, mix(base, L, .4), mix(base, O, .45), r, { ang: 1.45, len: 7, patches: 3, grad, strokes: Math.round((bb[2] - bb[0]) * (bb[3] - bb[1]) / 40) })}<path d="${poly(quad)}" fill="none" stroke="${O}" stroke-width="1.1" opacity=".55"/></g>`;
  }
  // the top face, a lit rim along its front edge, cracks
  const td = poly(top), tb = bbox(top);
  let inner = '';
  for (let i = 0; i < (o.cracks ?? 2); i++) { let x = tb[0] + 20 + r() * (tb[2] - tb[0] - 40), y = tb[1] + 6 + r() * (tb[3] - tb[1] - 12), d = `M${f(x)} ${f(y)}`; for (let k = 0; k < 3; k++) { x += 4 + r() * 7; y += (r() - .5) * 6; d += `L${f(x)} ${f(y)}`; } inner += `<path d="${d}" stroke="${O}" stroke-width="1.2" fill="none" opacity=".55"/><path d="${d}" stroke="${L}" stroke-width="1" fill="none" opacity=".5" transform="translate(.8 1.2)"/>`; }
  inner += `<path d="${poly(top)}" fill="none" stroke="${D}" stroke-width="7" opacity=".35" filter="url(#soft)"/>`;      // weathered, darker toward the rims
  for (let i = 0; i < 5; i++) { const lx = tb[0] + r() * (tb[2] - tb[0]), ly = tb[1] + r() * (tb[3] - tb[1]); inner += `<ellipse cx="${f(lx)}" cy="${f(ly)}" rx="${f(2 + r() * 4)}" ry="${f(1 + r() * 2)}" fill="${r() > .5 ? '#A8AC8E' : '#9A9488'}" opacity=".45"/>`; }   // a few pale lichen spots
  inner += o.onTop || '';
  s += paintIn(td, tb, M, L, D, r, { ang: -.2, len: 11, patches: 14, inner, grad: `<ellipse cx="${f(tb[0] + (tb[2] - tb[0]) * .3)}" cy="${f(tb[1] + (tb[3] - tb[1]) * .3)}" rx="${f((tb[2] - tb[0]) * .4)}" ry="${f((tb[3] - tb[1]) * .35)}" fill="${L}" opacity=".5"/>` });
  const front = top.filter(([x, y]) => y > c[1] - 2).sort((a, b) => a[0] - b[0]);
  if (front.length > 1) s += `<path d="M${front.map((p) => `${f(p[0])} ${f(p[1] + .6)}`).join('L')}" stroke="${L}" stroke-width="2" fill="none" opacity=".6" stroke-linecap="round"/>`;
  s += `<path d="${td}" fill="none" stroke="${O}" stroke-width="1.5" opacity=".7"/>`;
  return { svg: `<g filter="url(#paint)">${s}</g>`, top, foot };
}
function boulder(cx, cy, rx, ry, seed, pal) {
  const r = rnd(seed * 97 + 13), [L, M, D, O] = pal, pts = [];
  for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2, k = 1 + (r() - .5) * .28; pts.push([cx + Math.cos(a) * rx * k, cy + Math.sin(a) * ry * k]); }
  const d = smooth(pts), bb = [cx - rx * 1.2, cy - ry * 1.2, cx + rx * 1.2, cy + ry * 1.2];
  const grad = `<ellipse cx="${f(cx + rx * .35)}" cy="${f(cy + ry * .45)}" rx="${f(rx * .95)}" ry="${f(ry * .75)}" fill="${D}" opacity=".8"/><ellipse cx="${f(cx - rx * .25)}" cy="${f(cy - ry * .35)}" rx="${f(rx * .55)}" ry="${f(ry * .45)}" fill="${L}" opacity=".85"/>`;
  return `<g filter="url(#paint)">${paintIn(d, bb, M, L, D, r, { ang: -.6, len: 6, patches: 3, grad, strokes: Math.round(rx * ry / 9) })}<path d="${d}" fill="none" stroke="${O}" stroke-width="1.5" opacity=".75"/></g>`;
}
// the shadow a rock throws on the lawn (the sun is upper left): its foot, pushed right and a little up
const castShadow = (foot, dx = 16, dy = -4) => `<path d="${poly(foot.map(([x, y]) => [x + dx, y + dy]))}" fill="#1E3410" opacity=".32" filter="url(#soft)"/>`;
// grass blades over the rock's foot, so it sits in the lawn
function grassFringe(foot, seed, every = 3) {
  const r = rnd(seed); let s = '';
  const front = foot.filter((p, i) => i % every === 0);
  for (const [x, y] of front) for (let k = 0; k < 4; k++) { const bx = x + (r() - .5) * 10, by = y + 1 + r() * 3, h = 4 + r() * 7, lean = (r() - .5) * 6; s += `<path d="M${f(bx)} ${f(by)}q${f(lean * .4)} ${f(-h * .6)} ${f(lean)} ${f(-h)}" stroke="${r() > .5 ? '#5E8A2A' : '#86AE44'}" stroke-width="${f(1.1 + r())}" fill="none" stroke-linecap="round"/>`; }
  return `<g filter="url(#paint)">${s}</g>`;
}
function tuft(x, y, s = 1, seed = 1) { const r = rnd(seed); let p = ''; for (let k = 0; k < 9; k++) { const a = -Math.PI / 2 + (r() - .5) * 1.6, h = (8 + r() * 10) * s; p += `<path d="M${f(x + (r() - .5) * 6 * s)} ${f(y)}q${f(Math.cos(a) * h * .3)} ${f(-h * .5)} ${f(Math.cos(a) * h)} ${f(Math.sin(a) * h)}" stroke="${r() > .45 ? '#5C8828' : '#8DB24A'}" stroke-width="${f(1.4 * s + r())}" fill="none" stroke-linecap="round"/>`; } return `<g filter="url(#paint)">${p}</g>`; }
function moss(x, y, rx, ry, seed) { const r = rnd(seed); const pts = []; for (let i = 0; i < 11; i++) { const a = i / 11 * Math.PI * 2, k = 1 + (r() - .5) * .6; pts.push([x + Math.cos(a) * rx * k, y + Math.sin(a) * ry * k]); } return `<g filter="url(#paint)">${paintIn(smooth(pts), [x - rx * 1.3, y - ry * 1.3, x + rx * 1.3, y + ry * 1.3], '#6E8E3A', '#9AB85A', '#4E6E28', r, { ang: -.3, len: 4, patches: 2, strokes: Math.round(rx * ry / 4) })}</g>`; }
/* the Observation Tower's rock: a low mossy outcrop of dark grey stone, broken into plates of different heights;
   real moss (dark olive cushions of tiny bumps) and lawn grass in the joints; a low apron at the front where the path arrives */
const STONE = ['#D6D3D1', '#B5B1B3', '#888390', '#5C5764'];
// moss: a cushion of many small rounded bumps, dark olive, lit on the upper left, darker in the hollows
function mossCushion(x, y, rx, ry, seed, dens = 1) {
  const r = rnd(seed); let s = '';
  const pts = []; for (let i = 0; i < 12; i++) { const a = i / 12 * Math.PI * 2, k = 1 + (r() - .5) * .7; pts.push([x + Math.cos(a) * rx * k, y + Math.sin(a) * ry * k]); }
  const d = smooth(pts), id = 'm' + (UID++);
  s += `<path d="${d}" fill="#2E3A1A" opacity=".85"/><clipPath id="${id}"><path d="${d}"/></clipPath><g clip-path="url(#${id})">`;
  const n = Math.round(rx * ry * 1.1 * dens);
  for (let i = 0; i < n; i++) {
    const bx = x + (r() - .5) * rx * 2.2, by = y + (r() - .5) * ry * 2.2, br = .9 + r() * 1.5;
    const c = ['#3A4A20', '#46562A', '#52632E', '#5E6E34', '#3F4E24'][Math.floor(r() * 5)];
    s += `<circle cx="${f(bx)}" cy="${f(by)}" r="${f(br)}" fill="${c}"/><circle cx="${f(bx - br * .35)}" cy="${f(by - br * .4)}" r="${f(br * .45)}" fill="#7A8A44" opacity="${f(.35 + r() * .3)}"/>`;
  }
  for (let i = 0; i < n / 5; i++) s += `<circle cx="${f(x + (r() - .5) * rx * 2)}" cy="${f(y + (r() - .5) * ry * 2)}" r="${f(.3 + r() * .4)}" fill="#9AA858" opacity=".5"/>`;   // sporophyte tips catching light
  return `<g>${s}</g>`;
}
// moss creeping along an edge (a line of small cushions)
function mossEdge(pts, seed, w = 3) { const r = rnd(seed); let s = ''; for (let i = 0; i < pts.length - 1; i++) { const [a, b] = [pts[i], pts[i + 1]]; const n = Math.max(1, Math.round(Math.hypot(b[0] - a[0], b[1] - a[1]) / 9)); for (let k = 0; k < n; k++) { const t = (k + r()) / n; if (r() < .25) continue; s += mossCushion(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, w * (1.4 + r()), w * (.7 + r() * .4), seed * 13 + i * 7 + k, .9); } } return s; }
// lawn grass growing out of a joint: fine blades in the park's greens
function jointGrass(x, y, s, seed) { const r = rnd(seed); let p = ''; for (let k = 0; k < 14; k++) { const a = -Math.PI / 2 + (r() - .5) * 1.5, h = (6 + r() * 9) * s; const c = ['#4E7A26', '#5E8A2E', '#3E6620', '#6E9636'][Math.floor(r() * 4)]; p += `<path d="M${f(x + (r() - .5) * 8 * s)} ${f(y + r() * 2)}q${f(Math.cos(a) * h * .3)} ${f(-h * .5)} ${f(Math.cos(a) * h)} ${f(Math.sin(a) * h)}" stroke="${c}" stroke-width="${f(.9 * s + r() * .8)}" fill="none" stroke-linecap="round"/>`; } return `<g>${p}</g>`; }
// moss growing along a line (a joint, the foot of a plate): many tiny tufts, thick on the line and thinning away from it,
// muted olive greens, a soft haze under them; `side` > 0 grows only on one side (into the plate), 0 on both
function mossBand(a, b, w, seed, side = 0, dens = 1) {
  const r = rnd(seed); let haze = '', dots = '';
  const L = Math.hypot(b[0] - a[0], b[1] - a[1]); if (L < 2) return '';
  const tx = (b[0] - a[0]) / L, ty = (b[1] - a[1]) / L, nx = -ty, ny = tx;
  const n = Math.round(L * w * 1.6 * dens);
  for (let i = 0; i < n; i++) {
    const t = r(), patchy = .5 + .5 * Math.sin(t * L * .35 + seed);      // thicker and thinner stretches
    if (r() > .35 + .65 * patchy) continue;
    let o = (r() + r() + r() - 1.5) / 1.5 * w * (.6 + patchy * .6);       // most near the line
    if (side) o = Math.abs(o) * side;
    const x = a[0] + tx * t * L + nx * o, y = a[1] + ty * t * L + ny * o * .6, rr = .35 + r() * .7;
    const c = ['#55653A', '#5F6F40', '#4B5A33', '#687845', '#51603A'][Math.floor(r() * 5)];
    dots += `<circle cx="${f(x)}" cy="${f(y)}" r="${f(rr)}" fill="${c}"/>`;
    if (r() < .35) dots += `<circle cx="${f(x - rr * .3)}" cy="${f(y - rr * .4)}" r="${f(rr * .5)}" fill="#8C9A62" opacity=".55"/>`;
  }
  haze = `<path d="M${f(a[0])} ${f(a[1])}L${f(b[0])} ${f(b[1])}" stroke="#4E5E36" stroke-width="${f(w * 1.1)}" stroke-linecap="round" opacity=".45" filter="url(#soft2)" ${side ? `transform="translate(${f(nx * w * .4 * side)} ${f(ny * w * .25 * side)})"` : ''}/>`;
  return haze + dots;
}
const segDist = (p, a, b) => { const dx = b[0] - a[0], dy = b[1] - a[1], t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy || 1))); return Math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t); };
const inPoly = (p, pts) => { let c = false; for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) { const a = pts[i], b = pts[j]; if ((a[1] > p[1]) !== (b[1] > p[1]) && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]) c = !c; } return c; };
const polyDist = (p, pts) => Math.min(...pts.map((q, i) => segDist(p, q, pts[(i + 1) % pts.length])));
function rockLayer() {
  const P = STONE; let svgs = [], shadows = '';
  const plates = [
    [[[-96, -44], [-50, -54], [-20, -48], [-28, -26], [-70, -22], [-100, -30]], 17, 1],
    [[[-14, -58], [44, -60], [74, -46], [56, -28], [6, -26], [-18, -40]], 18, 2],
    [[[78, -42], [116, -32], [124, -10], [94, -4], [66, -18]], 13, 3],
    [[[-122, -18], [-74, -16], [-36, -14], [-40, 8], [-90, 14], [-128, 4]], 15, 4],
    [[[-30, -20], [52, -22], [62, -2], [40, 16], [-20, 18], [-36, 0]], 19, 5],
    [[[66, -2], [104, 2], [112, 22], [76, 28], [56, 14]], 12, 6],
    [[[-6, 24], [34, 20], [72, 34], [80, 56], [62, 76], [30, 80], [12, 62], [2, 42]], 6, 7],
    [[[-58, 26], [-14, 28], [-8, 48], [-44, 54], [-70, 42]], 5, 8],
  ];
  const built = plates.map(([pts, h, sd]) => { const sl = slab(pts, h, P, 400 + sd, { jag: 6, cracks: 1 }); shadows += castShadow(sl.foot, 10, -3); return sl; });
  // moss per plate, drawn right after it (so nearer plates cover it): along its joints with the other plates, on the top rim
  // and at the foot; a little on its shaded back edge
  let s = shadows.replace(/opacity="\.32"/g, 'opacity=".22"');
  built.forEach((sl, k) => {
    s += sl.svg;
    const others = built.filter((_, j) => j !== k);
    let m = '';
    const T = sl.top, F = sl.foot;
    for (let i = 0; i < T.length; i++) {
      const j = (i + 1) % T.length, mid = [(T[i][0] + T[j][0]) / 2, (T[i][1] + T[j][1]) / 2], fm = [(F[i][0] + F[j][0]) / 2, (F[i][1] + F[j][1]) / 2];
      const near = others.some((o) => polyDist(fm, o.foot) < 12 || polyDist(mid, o.top) < 12);
      const c = T.reduce((a, q) => [a[0] + q[0] / T.length, a[1] + q[1] / T.length], [0, 0]);
      const inward = Math.sign((c[0] - mid[0]) * -(T[j][1] - T[i][1]) / 1 + (c[1] - mid[1]) * (T[j][0] - T[i][0])) || 1;
      const back = mid[1] < c[1] - 4;                                    // the shaded, north edge
      if (near) {
        const id = 'mc' + (UID++);
        m += `<clipPath id="${id}"><path d="${poly(T)}"/></clipPath><g clip-path="url(#${id})">${mossBand(T[i], T[j], 4.4, 900 + k * 40 + i, inward, 1)}</g>`;   // creeping over the rim
        if (mid[1] > c[1] + 2 && !inPoly(fm, T) && !others.some((o) => inPoly(fm, o.top))) m += mossBand(F[i], F[j], 5, 950 + k * 40 + i, 0, 1.2);                                                          // in the joint, at the foot
      } else if (back && ((k * 7 + i) % 3 === 0)) {
        const id = 'mc' + (UID++);
        m += `<clipPath id="${id}"><path d="${poly(T)}"/></clipPath><g clip-path="url(#${id})">${mossBand(T[i], T[j], 2.4, 990 + k * 40 + i, inward, .8)}</g>`;
      }
    }
    s += `<g>${m}</g>`;
  });
  s += `<path d="M-38 -22L44 -32L190 -112L120 -104Z" fill="#1E1A2A" opacity=".18" filter="url(#soft)"/>`;
  for (const [x, y, sc, sd] of [[-28, -22, .5, 601], [62, -20, .45, 602], [-36, 4, .5, 603], [60, 6, .45, 604], [-132, 8, .8, 605], [122, 20, .7, 606], [-72, 30, .7, 607], [-2, 32, .5, 608], [86, 48, .6, 609], [-120, -24, .6, 611], [128, -28, .55, 612]]) s += jointGrass(x, y, sc, sd);
  return s;
}
