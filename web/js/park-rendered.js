/* Park Nova: the rendered attractions (Research Institute, Science Library, Drawing Board, Publications, Arcade, Observation Tower).
   Each is a sprite rendered from a small 3D model by scripts/park_render/ (textured materials, sun shadows,
   ambient occlusion); the parts that move are frame strips or light SVG overlays on top of it.
   Units: the park's own (one unit = one pixel of the 1920 x 1080 park at scale 1); x = 0, y = 0 is the ground point. */
const DIR = '/assets/attractions/';
const V = '?v=door1';
const META = {"observatory": {"anchor": [709, 587], "ppu": 4, "size": [1420, 628]}, "observatory-rotor": {"anchor": [594, 569], "ppu": 4, "size": [928, 51], "frames": 8}, "observatory-pennant": {"anchor": [533, 437], "ppu": 4, "size": [784, 44], "frames": 8}, "observatory-telescope": {"anchor": [209, 598], "ppu": 4, "size": [756, 124], "frames": 6}, "booktower": {"anchor": [599, 809], "ppu": 4, "size": [1198, 868]}, "booktower-ribbon": {"anchor": [-247, 721], "ppu": 4, "size": [624, 197], "frames": 8}, "studio": {"anchor": [889, 782], "ppu": 4, "size": [1520, 851]}, "well": {"anchor": [172, 469], "ppu": 4, "size": [539, 504]}, "well-bucket": {"anchor": [4, 254], "ppu": 4, "size": [63, 81]}, "arcade": {"anchor": [720, 716], "ppu": 4, "size": [1727, 773]}, "tower": {"anchor": [277, 1283], "ppu": 4, "size": [508, 1250]}, "tower-rock": {"anchor": [557, 470], "ppu": 4, "size": [1327, 827]}};                       // per sprite: anchor (px of the ground point), ppu (px per unit), size, frames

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
/* The click / hover area of each building is its own silhouette, traced from the sprite's alpha (scripts/park_render/trace_building_hits.py:
   opaque pixels > 150 with small gaps closed, outer contours simplified, in park units round the sprite's anchor): the whole building, its
   props and its roof take clicks, not just a foot oval; the baked ground shadow does not. */
const HITS = {
  'arcade': 'M234.8 -179.0L231.2 -179.0L229.5 -177.2L39.5 -123.0L-129.0 -134.0L-180.0 -101.0L-180.0 -93.2L-136.0 -90.2L-135.0 -89.2L-135.0 -17.8L-151.5 -6.8L-151.5 2.8L-97.8 2.8L-96.0 4.0L-96.0 7.5L-52.0 7.5L-44.8 2.8L-39.8 3.0L-38.8 4.0L-38.8 5.2L21.5 5.2L26.2 2.8L28.0 4.0L28.0 7.5L72.0 7.5L79.2 2.8L142.2 2.8L156.5 -6.2L158.2 -5.0L188.5 -5.2L200.2 -13.0L199.5 -73.2L201.5 -75.0L201.5 -86.0L175.0 -86.0L173.2 -87.2L173.2 -134.5L174.8 -135.8L184.0 -138.2L234.2 -171.0Z',
  'booktower': 'M-149.8 -37.5L-149.8 7.8L-112.8 8.0L-106.5 3.8L-106.8 -41.8L-142.8 -41.8ZM-30.5 -191.0L-34.0 -186.5L-36.8 -177.5L-37.0 -168.0L-35.8 -162.0L-38.8 -159.8L-43.5 -159.0L-45.8 -155.8L-47.5 -151.0L-48.5 -140.5L-46.8 -133.8L-50.0 -129.8L-52.5 -123.5L-53.8 -117.0L-53.5 -106.8L-63.2 -100.2L-65.0 -101.5L-49.8 -157.2L-52.2 -157.8L-54.0 -154.8L-57.2 -154.2L-99.2 -4.5L-96.5 -4.2L-94.8 -7.0L-92.0 -7.2L-91.2 -8.0L-74.2 -69.8L-72.0 -71.2L-68.0 -70.8L-66.5 -69.8L-61.2 -69.5L-60.2 -68.5L-60.2 -67.2L-62.0 -62.8L-63.2 -55.8L-62.5 -45.5L-67.2 -42.0L-71.8 -41.5L-74.2 -39.2L-77.0 -34.2L-79.0 -28.0L-80.0 -21.2L-79.8 -13.0L-78.2 -7.8L-75.8 -5.0L-71.5 -4.8L-69.8 -3.5L-32.5 -3.5L-30.8 -2.2L-31.5 -0.5L-31.5 3.2L6.5 3.2L11.8 0.0L11.8 -1.0L15.2 -3.5L89.5 -3.5L99.5 -9.8L101.2 -8.5L101.2 -3.8L99.8 -2.5L99.8 5.8L104.5 6.0L107.5 5.0L107.5 -3.2L106.0 -4.5L106.0 -14.0L118.2 -22.5L118.2 -23.8L111.8 -23.8L110.0 -25.0L110.0 -51.2L117.8 -56.5L118.2 -58.2L107.8 -59.0L106.0 -60.2L106.0 -66.0L112.2 -70.5L112.2 -82.2L113.5 -84.0L112.2 -85.2L112.5 -89.2L107.2 -89.2L105.5 -90.5L105.5 -109.8L112.5 -114.5L112.5 -116.0L93.5 -116.0L91.8 -117.2L91.8 -140.0L99.2 -145.2L99.2 -146.8L87.0 -147.8L85.2 -149.0L85.2 -166.5L91.5 -170.8L92.0 -172.5L78.5 -173.5L76.8 -174.8L76.8 -195.8L83.8 -200.5L84.0 -202.2L-10.0 -202.2L-11.2 -200.5L-12.8 -200.2L-26.2 -191.2Z',
  'observatory': 'M145.8 -97.5L139.5 -98.0L131.8 -96.2L124.5 -91.0L119.0 -85.8L114.8 -80.2L110.2 -72.2L108.0 -66.2L106.2 -54.0L108.5 -44.2L112.2 -40.5L116.2 -38.5L122.0 -38.0L126.8 -39.2L128.5 -38.0L112.0 3.8L113.5 4.2L115.5 3.2L134.0 -42.5L136.2 -44.2L138.2 -43.0L145.5 2.5L148.8 2.5L147.8 -5.5L149.5 -6.8L141.0 -48.8L146.0 -54.5L151.8 -64.0L155.0 -75.2L155.2 -84.5L154.0 -89.5L152.2 -92.8L150.0 -95.2ZM-132.2 -138.2L-136.0 -137.8L-135.5 -55.8L-137.2 -54.5L-164.5 -54.5L-177.2 -46.2L-177.2 -44.2L-175.2 -44.0L-174.2 -43.0L-174.2 -24.8L-171.2 -24.8L-169.5 -23.5L-169.5 4.0L-167.5 3.8L-167.8 -23.5L-166.0 -24.8L-163.8 -24.8L-162.0 -23.5L-162.0 -0.8L-160.2 -1.0L-160.2 -23.5L-158.5 -24.8L-151.2 -24.8L-149.5 -23.5L-149.5 4.0L-147.5 3.8L-147.8 -23.8L-143.8 -26.2L-142.0 -25.0L-142.2 -1.0L-140.2 -1.0L-140.2 -28.5L-137.2 -30.5L-135.5 -29.2L-135.5 -7.8L-132.5 -8.2L-132.8 -106.0L-131.0 -107.2L-131.0 -108.8L-132.8 -110.0ZM91.0 -101.5L29.0 -101.8L28.0 -102.8L28.0 -106.5L30.8 -109.8L30.8 -114.8L29.0 -117.0L27.0 -126.0L22.0 -134.5L15.8 -140.2L10.0 -143.5L4.5 -145.2L3.5 -146.8L-15.0 -146.8L-16.0 -145.2L-27.2 -141.0L-36.2 -134.5L-43.2 -126.2L-47.2 -118.5L-49.8 -107.8L-51.5 -105.2L-51.5 -102.8L-52.5 -101.8L-71.0 -101.5L-104.8 -79.2L-104.8 -70.5L-97.8 -70.5L-96.0 -69.2L-96.0 -9.8L-99.0 -7.5L-99.0 0.2L-51.5 0.2L-49.5 1.8L-49.5 3.2L-5.5 3.2L-0.5 0.2L57.0 0.2L58.5 -2.0L85.2 -19.5L85.2 -27.2L83.2 -27.5L82.2 -28.5L82.2 -86.5L91.0 -92.5Z',
  'studio': 'M-135.0 5.2L-138.5 3.8L-148.5 3.8L-156.8 5.5L-160.0 7.0L-161.2 8.8L-160.2 9.8L-155.2 10.8L-146.5 10.2L-136.2 7.2ZM-217.5 -5.8L-217.5 3.5L-215.0 5.0L-215.0 7.2L-209.5 7.5L-205.8 9.5L-200.8 9.0L-198.0 7.8L-198.5 -1.8L-204.5 -2.0L-208.0 -4.8L-208.5 -7.2L-213.5 -7.2ZM-168.5 -85.2L-171.5 -84.5L-175.5 -85.0L-178.5 -65.8L-179.8 -64.0L-194.5 -63.5L-194.5 -31.2L-197.5 -29.0L-197.5 -26.8L-187.2 -26.8L-185.5 -25.5L-190.0 3.0L-187.0 2.2L-182.8 -24.8L-180.8 -26.8L-168.2 -26.8L-166.2 -25.2L-164.2 -4.8L-163.0 -3.8L-162.2 3.0L-159.2 2.8L-162.2 -25.5L-160.5 -26.8L-153.2 -26.8L-151.0 -28.2L-151.0 -30.5L-153.2 -30.8L-154.2 -31.8L-154.2 -63.8L-164.8 -63.8L-166.5 -65.0ZM-122.5 -78.8L-122.2 -77.0L-119.8 -77.0L-118.0 -75.8L-118.0 -8.2L-119.5 -6.8L-119.5 0.0L-37.5 0.0L-35.8 1.2L-35.5 3.2L-1.5 3.2L4.0 0.0L74.2 0.0L77.2 1.2L111.5 -21.5L111.5 -28.5L110.0 -29.5L110.0 -100.8L111.2 -102.0L111.2 -129.8L48.0 -102.8L46.0 -104.0L46.0 -129.8L-17.2 -102.8L-19.2 -104.0L-19.8 -129.8L-83.5 -102.5L-112.8 -83.5L-122.0 -79.8ZM132.8 -195.5L131.8 -195.5L126.2 -184.5L115.8 -153.2L116.0 -17.5L116.8 -16.5L116.8 -3.8L118.0 -2.5L123.5 -1.5L136.8 -2.5L143.0 -4.0L146.8 -6.0L147.5 -7.0L147.5 -20.0L148.2 -21.0L148.5 -157.8L138.0 -186.0Z',
  'tower': 'M0.2 -320.8L-0.5 -320.8L-0.5 -307.2L-2.5 -305.0L-2.5 -299.8L-3.8 -298.5L-21.8 -293.2L-23.5 -290.8L-41.5 -279.0L-57.5 -270.0L-57.0 -266.0L-50.2 -266.0L-48.5 -264.8L-48.5 -232.8L-50.0 -231.2L-50.0 -230.0L-49.0 -229.0L-49.0 -208.8L-49.8 -208.0L-49.8 -205.5L-47.8 -205.2L-46.8 -204.2L-38.8 -189.8L-46.2 -42.5L-48.0 -41.2L-67.0 -41.2L-69.2 -40.0L-69.2 -38.5L-67.2 -38.2L-66.2 -37.2L-66.0 -18.2L-63.8 -18.5L-63.8 -26.0L-62.8 -27.0L-51.8 -27.2L-50.0 -26.0L-50.0 -18.2L-47.8 -17.0L-47.8 -15.8L-51.0 -13.2L-51.0 -8.5L-40.2 -8.5L-36.0 -13.0L-36.8 -13.8L-36.8 -16.0L-39.5 -17.2L-36.2 -24.2L-34.5 -25.5L-31.8 -24.5L-25.2 -30.5L-23.5 -29.2L-22.8 -24.0L-34.0 -13.0L-32.5 -11.5L-27.8 -15.2L-24.2 -16.8L-14.5 -26.5L-9.5 -29.2L-9.2 -31.5L9.8 -49.5L11.5 -48.2L12.2 -15.8L9.0 -13.2L9.0 -8.5L19.8 -8.5L23.2 -11.5L23.2 -16.0L21.0 -16.2L20.0 -18.2L30.0 -37.2L32.0 -37.0L37.8 -33.2L37.8 -32.2L36.5 -31.2L36.5 -26.8L46.5 -26.8L50.8 -29.5L50.8 -34.0L48.5 -34.2L47.2 -35.5L38.5 -206.0L46.2 -223.2L49.5 -225.8L49.5 -228.2L48.8 -229.0L48.8 -249.2L49.8 -250.2L49.8 -251.8L48.2 -252.8L48.2 -283.2L57.5 -289.5L57.5 -293.2L3.2 -299.5L2.2 -300.5L2.2 -305.5L0.2 -307.5Z',
  'tower-rock': 'M125.0 -9.8L120.0 -15.8L120.0 -23.8L117.8 -27.8L117.5 -29.8L114.2 -33.5L106.2 -35.2L104.5 -36.5L102.2 -36.5L99.8 -37.8L98.2 -37.2L79.0 -42.2L77.5 -42.0L75.8 -39.5L74.2 -39.5L73.2 -40.5L73.2 -44.5L74.2 -46.2L68.5 -48.8L62.0 -50.2L43.8 -60.8L30.2 -60.5L26.8 -61.2L22.8 -59.5L21.0 -60.0L18.8 -58.8L16.8 -59.0L15.5 -58.2L13.5 -59.0L6.5 -58.8L5.2 -59.5L-4.0 -60.2L-10.0 -58.5L-15.0 -58.5L-14.2 -49.2L-15.5 -46.2L-17.5 -44.8L-19.2 -46.0L-19.2 -48.0L-21.2 -49.0L-22.8 -48.5L-26.5 -49.5L-37.5 -50.0L-50.0 -54.5L-78.0 -48.2L-82.2 -48.0L-86.5 -49.0L-90.0 -46.8L-93.8 -45.8L-96.2 -44.2L-97.8 -35.8L-100.8 -29.5L-100.0 -28.2L-100.2 -19.2L-102.2 -17.8L-106.2 -17.8L-108.8 -18.5L-119.8 -18.5L-121.8 -19.8L-123.5 -16.5L-123.2 -15.0L-124.5 -13.2L-125.8 -7.0L-127.0 -5.8L-127.0 -4.5L-130.8 -1.2L-133.0 -2.2L-135.0 -1.0L-137.5 -2.2L-137.2 -0.2L-139.2 2.0L-137.5 3.2L-135.5 10.2L-133.0 9.0L-131.2 10.2L-129.5 10.0L-128.5 11.0L-128.0 20.2L-116.0 18.8L-103.8 30.0L-92.8 28.8L-89.8 29.2L-87.2 28.2L-77.5 27.2L-75.8 28.5L-74.5 31.8L-70.0 32.2L-67.5 28.2L-63.0 27.2L-62.0 28.2L-62.5 30.8L-65.0 33.2L-68.2 39.8L-70.5 42.2L-70.2 47.2L-59.5 49.8L-48.5 55.0L-45.2 58.0L-25.5 55.2L-20.5 55.5L-17.8 54.2L-9.5 53.0L-9.0 50.2L-7.5 48.2L-11.5 37.0L-6.2 34.5L-4.2 34.8L0.0 41.0L2.5 46.2L7.0 50.2L6.8 54.5L5.2 56.5L5.8 61.2L13.5 68.0L15.5 71.8L16.2 75.8L23.5 81.5L27.0 82.8L29.5 84.8L32.5 84.5L39.0 85.8L42.2 84.0L52.8 80.8L61.8 83.5L64.8 80.5L71.5 76.0L71.5 68.8L80.0 61.2L80.0 56.2L76.0 45.0L76.0 43.5L77.0 42.5L79.5 42.5L82.0 45.0L84.5 50.0L88.2 50.2L88.2 46.5L90.2 42.0L87.5 43.5L85.8 42.2L85.8 41.2L88.8 37.2L99.2 35.0L111.2 35.2L111.8 25.2L113.0 21.8L107.0 12.5L106.5 10.5L107.5 9.5L112.2 8.2L120.8 2.2L124.0 1.0L123.8 -8.2Z',
  'well': 'M-31.0 -117.2L-31.8 -112.2L-41.2 -87.0L-43.0 -85.8L-43.0 -83.2L-25.0 -83.0L-23.2 -81.8L-23.2 -54.8L-24.8 -53.5L-24.8 -45.5L-23.2 -44.5L-23.2 -37.0L-24.2 -35.5L-24.2 -30.2L-23.2 -28.8L-23.2 -13.5L-26.2 -11.2L-26.2 -5.5L-24.0 -5.2L-21.5 -0.8L-17.8 0.8L-9.2 2.0L2.0 2.0L24.2 -1.0L37.2 -5.2L41.8 -5.2L46.2 -8.2L46.2 -14.2L44.2 -14.5L43.2 -15.5L43.2 -36.5L44.2 -38.0L44.2 -43.2L43.2 -44.8L43.2 -55.0L45.0 -56.2L49.2 -56.2L49.5 -58.8L47.5 -58.8L45.8 -60.0L47.0 -68.5L46.2 -69.8L44.2 -70.0L43.2 -71.0L43.2 -97.5L45.0 -98.8L56.8 -98.8L45.8 -113.5L45.5 -117.2Z',
};
const hit = (...keys) => keys.map((k) => `<path d="${HITS[k]}" fill="transparent" pointer-events="fill"/>`).join('');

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
    pad: hit('observatory'),
    body: `${sprite('observatory')}${frames('observatory-telescope', 9, true)}${frames('observatory-rotor', .55)}${frames('observatory-pennant', 1.1)}`,
    foot: [170, 46, 4],
  }),
  library: () => ({
    pad: hit('booktower'),
    body: `${sprite('booktower')}${frames('booktower-ribbon', 1.8)}<circle class="lampglow" cx="103.7" cy="-75.6" r="13" fill="url(#lampglow)"/>
      <radialGradient id="lampglow"><stop offset="0" stop-color="#FFE3A0" stop-opacity=".75"/><stop offset="1" stop-color="#FFE3A0" stop-opacity="0"/></radialGradient>`,
    foot: [150, 40, 4],
  }),
  editor: () => ({
    pad: hit('studio'),
    body: `${sprite('studio')}${hexPaint(-174.6, -46.4, 4.6)}`,
    foot: [196, 46, 4],
  }),
  pubs: () => ({
    pad: hit('well'),
    body: `${sprite('well')}<g class="bucketsway" style="transform-origin:6.9px -63.2px">${sprite('well-bucket')}</g>${sparkle(-1.6, -28.2, 0)}${sparkle(22, -31.8, 1.3)}${sparkle(8.6, -27, 2.1)}${sparkle(-1, -32.4, 2.9)}`,
    foot: [72, 30, 6],
  }),
  mini: () => ({
    pad: hit('arcade'),
    body: `${sprite('arcade')}<circle class="bulb" style="animation-delay:0.0s" cx="159.31" cy="-78.74" r="1.1"/><circle class="bulb" style="animation-delay:0.15s" cx="162.93" cy="-78.74" r="1.1"/><circle class="bulb" style="animation-delay:0.3s" cx="166.56" cy="-78.74" r="1.1"/><circle class="bulb" style="animation-delay:0.45s" cx="170.18" cy="-78.74" r="1.1"/><circle class="bulb" style="animation-delay:0.6s" cx="173.81" cy="-78.74" r="1.1"/><circle class="bulb" style="animation-delay:0.75s" cx="177.43" cy="-78.74" r="1.1"/><circle class="bulb" style="animation-delay:0.9s" cx="181.06" cy="-78.74" r="1.1"/><circle class="bulb" style="animation-delay:1.05s" cx="184.68" cy="-78.74" r="1.1"/><circle class="bulb" style="animation-delay:1.2s" cx="188.31" cy="-78.74" r="1.1"/>`,
    foot: [196, 52, 4],
  }),
  replay: () => ({
    pad: hit('tower-rock', 'tower'),
    body: `${sprite('tower-rock')}${sprite('tower')}<g transform="translate(17.01 -288.95)"><path class="flagw" d="M0 -6L24 -1L0 4Z" fill="#1D8AA1" stroke="#17262B" stroke-width="1.4" stroke-linejoin="round"/></g>`,
    foot: [132, 66, 6],
  }),
};
