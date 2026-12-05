/* Park Nova: the rendered attractions (Research Institute, Science Library, Drawing Board, Publications).
   Each is a sprite rendered from a small 3D model by scripts/park_render/ (textured materials, sun shadows,
   ambient occlusion); the parts that move are frame strips or light SVG overlays on top of it.
   Units: the park's own (one unit = one pixel of the 1920 x 1080 park at scale 1); x = 0, y = 0 is the ground point. */
const DIR = '/assets/attractions/';
const V = '?v=__VER__';
const META = __META__;                       // per sprite: anchor (px of the ground point), ppu (px per unit), size, frames

const f = (n) => +n.toFixed(2);
function sprite(key, cls = '') {
  const m = META[key], u = 1 / m.ppu;
  return `<image${cls ? ` class="${cls}"` : ''} href="${DIR}${key}.webp${V}" x="${f(-m.anchor[0] * u)}" y="${f(-m.anchor[1] * u)}" width="${f(m.size[0] * u)}" height="${f(m.size[1] * u)}" preserveAspectRatio="none" pointer-events="none"/>`;
}
/* a strip of frames shown one at a time (steps); alternate = back and forth */
function frames(key, dur, alternate = false) {
  const m = META[key], u = 1 / m.ppu, n = m.frames, fw = m.size[0] / n;
  const to = alternate ? -(n - 1) / n * 100 : -100, steps = alternate ? n - 1 : n;
  return `<svg x="${f(-m.anchor[0] * u)}" y="${f(-m.anchor[1] * u)}" width="${f(fw * u)}" height="${f(m.size[1] * u)}" viewBox="0 0 ${fw} ${m.size[1]}" overflow="hidden" pointer-events="none">
    <image class="frames" style="--n:${steps};--to:${to}%;--dur:${dur}s${alternate ? ';animation-direction:alternate' : ''}" href="${DIR}${key}.webp${V}" width="${m.size[0]}" height="${m.size[1]}" preserveAspectRatio="none"/></svg>`;
}
const hit = (rx, ry, cy) => `<ellipse cx="0" cy="${cy}" rx="${rx}" ry="${ry}" fill="transparent" pointer-events="fill"/>`;

/* the hex map that paints itself on the easel's canvas (centre cx, cy; cell radius r) */
function hexPaint(cx, cy, r) {
  const cells = [[0, 0, '#E8D8A6'], [1, 0, '#7CC0D8'], [-1, 0, '#A8A298'], [0, -1, '#E8D8A6'], [1, -1, '#4E9A5E'], [-1, 1, '#E8D8A6'], [0, 1, '#7CC0D8']];
  return cells.map(([q, s, c], i) => {
    const x = cx + r * Math.sqrt(3) * (q + s / 2), y = cy - r * 1.5 * s;   // s counts rows upward (as on the canvas)
    const pts = Array.from({ length: 6 }, (_, k) => { const a = (k * 60 + 30) * Math.PI / 180; return `${f(x + Math.cos(a) * (r - .5))},${f(y + Math.sin(a) * (r - .5))}`; }).join(' ');
    return `<polygon class="paint" style="animation-delay:${f(i * .55)}s" points="${pts}" fill="${c}" stroke="#5A4A3A" stroke-width=".6" stroke-linejoin="round"/>`;
  }).join('');
}
const sparkle = (x, y, d) => `<path class="twinkle" style="animation-delay:${d}s" d="M${x} ${y - 2.6}L${x + .6} ${y - .6}L${x + 2.6} ${y}L${x + .6} ${y + .6}L${x} ${y + 2.6}L${x - .6} ${y + .6}L${x - 2.6} ${y}L${x - .6} ${y - .6}Z" fill="#FFF6D0"/>`;

export const RENDERED = {
  research: () => ({
    pad: hit(170, 46, 4),
    body: `${sprite('observatory')}${frames('observatory-telescope', 9, true)}${frames('observatory-rotor', .55)}${frames('observatory-pennant', 1.1)}`,
    foot: [170, 46, 4],
  }),
  library: () => ({
    pad: hit(150, 40, 4),
    body: `${sprite('booktower')}${frames('booktower-ribbon', 1.8)}<circle class="lampglow" cx="103.7" cy="-75.6" r="13" fill="url(#lampglow)"/>
      <radialGradient id="lampglow"><stop offset="0" stop-color="#FFE3A0" stop-opacity=".75"/><stop offset="1" stop-color="#FFE3A0" stop-opacity="0"/></radialGradient>`,
    foot: [150, 40, 4],
  }),
  editor: () => ({
    pad: hit(196, 46, 4),
    body: `${sprite('studio')}${hexPaint(-174.6, -46.4, 4.6)}`,
    foot: [196, 46, 4],
  }),
  pubs: () => ({
    pad: hit(72, 30, 6),
    body: `${sprite('well')}<g class="bucketsway" style="transform-origin:6.9px -63.2px">${sprite('well-bucket')}</g>${sparkle(-1.6, -28.2, 0)}${sparkle(22, -31.8, 1.3)}${sparkle(8.6, -27, 2.1)}${sparkle(-1, -32.4, 2.9)}`,
    foot: [72, 30, 6],
  }),
};
