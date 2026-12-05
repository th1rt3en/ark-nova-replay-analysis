// lay the palisade along the inside of the Grand Loop: python-free; writes out/layout.json
import { chromium } from '/opt/npm-tools/node_modules/playwright/index.mjs';
import fs from 'fs';
const b = await chromium.launch(); const p = await b.newPage();
await p.setContent('<svg></svg>');
const res = await p.evaluate(() => {
  const f = (n) => +(+n).toFixed(1);
  const LOOP = [[1466, 630], [1405, 758], [1236, 850], [960, 884], [764, 852], [598, 750], [538, 618], [604, 490], [770, 402], [1000, 366], [1228, 396], [1400, 494]];
  const n = LOOP.length, at = (i) => LOOP[(i + n) % n];
  let d = `M${f(LOOP[0][0])} ${f(LOOP[0][1])}`;
  for (let i = 0; i < n; i++) { const p0 = at(i - 1), p1 = at(i), p2 = at(i + 1), p3 = at(i + 2); d += `C${f(p1[0] + (p2[0] - p0[0]) / 6)} ${f(p1[1] + (p2[1] - p0[1]) / 6)} ${f(p2[0] - (p3[0] - p1[0]) / 6)} ${f(p2[1] - (p3[1] - p1[1]) / 6)} ${f(p2[0])} ${f(p2[1])}`; }
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path'); path.setAttribute('d', d + 'Z'); document.querySelector('svg').appendChild(path);
  const L = path.getTotalLength(), CEN = [1000, 625], OFF = 27;
  const raw = [];
  for (let k = 0; k < 4000; k++) {
    const s = L * k / 4000, a = path.getPointAtLength(s), c = path.getPointAtLength((s + 1) % L);
    let nx = -(c.y - a.y), ny = c.x - a.x; const l = Math.hypot(nx, ny); nx /= l; ny /= l;
    if ((CEN[0] - a.x) * nx + (CEN[1] - a.y) * ny < 0) { nx = -nx; ny = -ny; }
    let x = a.x + nx * OFF, y = a.y + ny * OFF * .9;
    raw.push([x, y]);
  }
  // resample by arc length, a log every 5.8 units
  const pts = [raw[0]]; let acc = 0; const STEP = 5.8;
  for (let i = 1; i <= raw.length; i++) { const a = raw[i - 1], c = raw[i % raw.length]; let seg = Math.hypot(c[0] - a[0], c[1] - a[1]); let t0 = 0; while (acc + seg * (1 - t0) >= STEP) { const need = STEP - acc; t0 += need / seg; pts.push([a[0] + (c[0] - a[0]) * t0, a[1] + (c[1] - a[1]) * t0]); acc = 0; } acc += seg * (1 - t0); }
  pts.pop();
  return pts.map(([x, y]) => [+x.toFixed(2), +y.toFixed(2)]);
});
fs.writeFileSync('out/layout.json', JSON.stringify(res)); console.log(res.length); await b.close();
