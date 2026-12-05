// [module] The start page (web/index.html): an illustrated park map drawn from scratch in SVG, a theme park in the outback where every tool is an attraction (Grand Loop layout).
// The loop in the middle holds the Adventure Playground (live games) and the Reconstruction (sandbox); round it, each at the end of its own path: the Observation Tower (replays, by Uluru),
// the Arcade (mini games), Publications (support), the Research Institute (statistics), the Science Library and the Drawing Board (map editor). Hover lights an attraction and its sign,
// one click opens it (the tower first asks for the BGA table). Laid out at 1920 x 1080 and zoomed to the window; wider or taller windows see more land round it; a portrait window gets a plain list.
// changelog.md "Start page (park map)", "The park becomes a theme park: the Grand Loop".

import { mountSoundCorner, parkSetting } from './park-sound.js?v=set1';
import { paintEmuFamily } from './park-emu-walk.js?v=emu-walk2';
import { CREEK_SRC, MOSSBANK_BASIN, MOSSBANK_CHANNEL, creeksideShrub, mossbankCreek, mossbankWater, weatheredJetty } from './park-mossbank.js?v=ground1';
import { HEDGE_SRC, PARK_BUSHES, bushPlanting, companionPlantings, floweringHedge, wattleFoliage } from './park-planting.js?v=ground1';
import { RENDERED } from './park-rendered.js?v=door1';
import { PROPS } from './park-props.js?v=props2';
import { FENCE } from './park-fence.js?v=fence7';
mountSoundCorner(document.querySelector('.account'), { ambience: 'park-nova', settings: [{ id: 'here', label: 'You are here', hint: 'The red dot that follows your pointer along the paths', def: true }] });   // the front page's soundscape (Park Nova) under the sound patch of the top right corner (park-sound.js: volume strip, M, mouse wheel)

const INK = '#17262B';
const f = (n) => Math.round(n * 10) / 10;
const P = (pts) => pts.map((p) => f(p[0]) + ' ' + f(p[1])).join(' ');
function rng(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function smooth(pts, closed = true) {
  const n = pts.length, at = (i) => closed ? pts[(i + n) % n] : pts[Math.max(0, Math.min(n - 1, i))];
  let d = `M${f(pts[0][0])} ${f(pts[0][1])}`;
  for (let i = 0; i < (closed ? n : n - 1); i++) {
    const p0 = at(i - 1), p1 = at(i), p2 = at(i + 1), p3 = at(i + 2);
    d += `C${f(p1[0] + (p2[0] - p0[0]) / 6)} ${f(p1[1] + (p2[1] - p0[1]) / 6)} ${f(p2[0] - (p3[0] - p1[0]) / 6)} ${f(p2[1] - (p3[1] - p1[1]) / 6)} ${f(p2[0])} ${f(p2[1])}`;
  }
  return d + (closed ? 'Z' : '');
}
const hexPts = (cx, cy, r, start = 30) => [0, 1, 2, 3, 4, 5].map((i) => { const a = (start + 60 * i) * Math.PI / 180; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; });

/* ================= palette ================= */
const C = {
  tree: '#62A050', treeL: '#97C96B', water: '#6EC3DC', waterD: '#3F9CC0', waterL: '#A9DFEC',
  wood: '#9A6236', woodD: '#6B4223', woodL: '#C58C57',
  floor: '#86BE60', glass: '#DFF3EE',
};

/* ================= defs ================= */
function defs() {
  return `<defs>${SIGN_DEFS}
  <linearGradient id="grass-ground" gradientUnits="userSpaceOnUse" x1="310" y1="175" x2="1520" y2="1310">
    <stop offset="0" stop-color="#B3C64B"/><stop offset=".5" stop-color="#92B147"/><stop offset="1" stop-color="#7C9D41"/>
  </linearGradient>
  <radialGradient id="cloud"><stop offset="0" stop-color="#2E4A2A" stop-opacity=".16"/><stop offset=".6" stop-color="#2E4A2A" stop-opacity=".08"/><stop offset="1" stop-color="#2E4A2A" stop-opacity="0"/></radialGradient>
  </defs>`;
}

/* ================= trees, bushes ================= */
function bush(x, y, s = 1, seed = 1) {
  const { type, art } = bushPlanting(s, seed);
  return `<g transform="translate(${x} ${y})" class="bush" data-bush="${x} ${y} ${s}" data-bush-type="${type}" aria-hidden="true">${art}</g>`;
}
function wattle(x, y, s = 1, seed = 3) {
  const r = rng(seed);
  let dots = '';
  for (let i = 0; i < 9; i++) { const a = r() * 6.28, d = 14 * s * r(); dots += `<circle cx="${f(Math.cos(a) * d)}" cy="${f(Math.sin(a) * d)}" r="${f(2.6 * s)}" fill="#F6CF3C" stroke="#C99A1E" stroke-width=".8"/>`; }
  return `<g transform="translate(${x} ${y})" pointer-events="none" aria-hidden="true" data-flight-obstacle>${wattleFoliage(s, seed)}${dots}</g>`;
}
// rocks, in several kinds: round boulder (default, also used in the domes and the construction site), a flat slab, and an angular rock with facets

/* ================= entrance ================= */
// The station stands to the right of the entrance, with the main path visible through the arch.
function entrance() {
  return `<g pointer-events="none">
    <defs><radialGradient id="entrance-contact"><stop stop-color="#544e2b" stop-opacity=".43"/><stop offset=".58" stop-color="#605236" stop-opacity=".20"/><stop offset="1" stop-color="#6c5e39" stop-opacity="0"/></radialGradient></defs>
    <g fill="url(#entrance-contact)" aria-hidden="true">
      <ellipse cx="863.93" cy="1018" rx="36.64" ry="6"/>
      <ellipse cx="1068.07" cy="1018" rx="36.64" ry="6"/>
      <ellipse cx="1158" cy="1027" rx="45.56" ry="7"/>
    </g>
    <image role="img" aria-label="Park Nova entrance arch" href="/assets/park-entrance-ochre-ridge.webp" x="829.14" y="815" width="261.73" height="202"/>
    <image role="img" aria-label="Ticket pavilion" href="/assets/park-entrance-reed-pavilion.webp" x="1116.26" y="920" width="73.48" height="106"/>
  </g>`;
}

function emuAdult(step = .9, phase = 0, crown = true) {
  const leg = (col, off) => `<g transform="translate(-4 -50)"><g><animateTransform attributeName="transform" type="rotate" values="-24;22;-24" keyTimes="0;.5;1" calcMode="spline" keySplines=".4 0 .6 1;.4 0 .6 1" dur="${step}s" begin="${f(phase + off)}s" repeatCount="indefinite"/>
    <path d="M0 0C2 14 4 24 1 32L-1 48" fill="none" stroke="${INK}" stroke-width="8.5" stroke-linecap="round"/><path d="M-1 48l12 1M-1 48l8 5M-1 48l-7 1" stroke="${INK}" stroke-width="6" stroke-linecap="round"/>
    <path d="M0 0C2 14 4 24 1 32L-1 48" fill="none" stroke="${col}" stroke-width="5" stroke-linecap="round"/><path d="M-1 48l12 1M-1 48l8 5M-1 48l-7 1" stroke="${col}" stroke-width="2.8" stroke-linecap="round"/></g></g>`;
  return `<g>${leg('#5A4D42', -step / 2)}
    <g><animateTransform attributeName="transform" type="translate" values="0 0;0 -3;0 0" dur="${step / 2}s" begin="${phase}s" repeatCount="indefinite"/>
      <path d="M16 -46Q12 -39 7 -45Q2 -38 -3 -45Q-8 -38 -13 -45Q-18 -38 -23 -45Q-28 -39 -33 -46Q-40 -42 -44 -50C-50 -62 -40 -84 -14 -88C8 -91 28 -82 30 -66C31 -56 25 -48 16 -46Z" fill="#4E3A2B" stroke="${INK}" stroke-width="2.4" stroke-linejoin="round"/>
      <path d="M-32 -70q9 6 18 1M-18 -79q9 6 18 1M-30 -57q8 5 16 1M-12 -64q9 6 18 1M4 -76q7 5 14 1M-40 -60q4 4 8 4" stroke="#7A5A42" stroke-width="2.2" fill="none" stroke-linecap="round"/>
      <g><animateTransform attributeName="transform" type="rotate" values="0 18 -80;-5 18 -80;0 18 -80" dur="${step}s" begin="${phase}s" repeatCount="indefinite"/>
        <path d="M18 -78C26 -94 24 -112 31 -127" fill="none" stroke="${INK}" stroke-width="12.5" stroke-linecap="round"/><path d="M18 -78C26 -94 24 -112 31 -127" fill="none" stroke="#9BB2BE" stroke-width="8" stroke-linecap="round"/>
        <path d="M24 -100C26 -110 27 -118 31 -126" stroke="#5B4636" stroke-width="3" fill="none" stroke-linecap="round" opacity=".6"/>
        <ellipse cx="33" cy="-130" rx="9.6" ry="8.2" fill="#5B4636" stroke="${INK}" stroke-width="2"/>
        <ellipse cx="37.5" cy="-129" rx="5" ry="4.4" fill="#A9C0CC"/>
        <circle cx="37.6" cy="-131" r="3" fill="#fff" stroke="${INK}" stroke-width="1"/><circle class="blink" cx="38.2" cy="-131" r="1.7" fill="${INK}"/><circle cx="38.8" cy="-131.8" r=".6" fill="#fff"/>
        <path d="M41 -129C46 -129 50 -127 52 -125C48 -124 44 -124 41 -125Z" fill="#4A3A2E" stroke="${INK}" stroke-width="1.5" stroke-linejoin="round"/>
        ${crown ? `<path d="M25.5 -136.5L26.5 -147L31 -141.5L34 -149L37.5 -141.5L41.5 -146L40.5 -135.5Z" fill="#F2B63D" stroke="${INK}" stroke-width="1.7" stroke-linejoin="round"/><circle cx="34" cy="-139" r="1.3" fill="#E2453B"/>` : ''}
      </g></g>
    ${leg('#7A6A5A', 0)}</g>`;
}
let chickN = 0;
function emuChick(step = .55, phase = 0) {
  const id = 'chk' + chickN++;
  const leg = (col, off) => `<g transform="translate(-2 -20)"><g><animateTransform attributeName="transform" type="rotate" values="-26;24;-26" dur="${step}s" begin="${f(phase + off)}s" repeatCount="indefinite"/><path d="M0 0V18M0 18l6 1M0 18l-4 1" stroke="${INK}" stroke-width="4.6" stroke-linecap="round" fill="none"/><path d="M0 0V18M0 18l6 1M0 18l-4 1" stroke="${col}" stroke-width="2.4" stroke-linecap="round" fill="none"/></g></g>`;
  return `<g>${leg('#6A5A4C', -step / 2)}<g><animateTransform attributeName="transform" type="translate" values="0 0;0 -2;0 0" dur="${step / 2}s" begin="${phase}s" repeatCount="indefinite"/>
    <clipPath id="${id}"><ellipse cx="-3" cy="-30" rx="15" ry="11.5"/></clipPath>
    <ellipse cx="-3" cy="-30" rx="15" ry="11.5" fill="#E7CF9C"/>
    <g clip-path="url(#${id})" stroke="#6B4E36" stroke-width="3.4" fill="none"><path d="M-22 -36Q-3 -31 16 -36"/><path d="M-22 -28Q-3 -23 16 -28"/><path d="M-22 -20Q-3 -15 16 -20"/></g>
    <ellipse cx="-3" cy="-30" rx="15" ry="11.5" fill="none" stroke="${INK}" stroke-width="1.9"/>
    <path d="M8 -36C11 -41 12 -45 14 -48" stroke="${INK}" stroke-width="6.5" stroke-linecap="round" fill="none"/><path d="M8 -36C11 -41 12 -45 14 -48" stroke="#E7CF9C" stroke-width="3.6" stroke-linecap="round" fill="none"/>
    <circle cx="15" cy="-51" r="7" fill="#E7CF9C" stroke="${INK}" stroke-width="1.9"/><path d="M10 -56Q15 -53 20 -56" stroke="#6B4E36" stroke-width="2.4" fill="none"/>
    <circle cx="17.5" cy="-51.5" r="1.5" fill="${INK}"/><path d="M21.5 -50.5L26 -49.5L21.5 -48Z" fill="#4A3A2E"/></g>${leg('#8A7A6A', 0)}</g>`;
}

function clouds() {
  return [[300, 0, 110], [700, -40, 140], [180, -75, 120]].map(([y, b, d]) => `<g class="drift" style="animation-duration:${d}s;animation-delay:${b}s"><ellipse cx="0" cy="${y}" rx="300" ry="160" fill="url(#cloud)"/><ellipse cx="190" cy="${y + 40}" rx="220" ry="130" fill="url(#cloud)"/></g>`).join('');
}

// a trail sign: a plank painted in the attraction's colour on two log posts, the name routed in.
// The board is centred on (0, -20), the posts stand on y = 22 (the sign's ground line). w = board width (map units).
const SG = '/assets/signs/', SGV = '?v=signs1', SGH = 33, SGY = -20, SGL = 340, SGTH = 36;
function signShape(w, id, col, seed) {
  const f2 = (n) => +(+n).toFixed(2), x0 = -w / 2, y0 = SGY - SGH / 2, ox = -(seed * 53 % (SGL - w - 4)) - 2;   // window of the long plank
  const r = (k) => { const s = Math.sin(seed * 12.9898 + k * 78.233) * 43758.5453; return s - Math.floor(s); };
  // a hand-cut outline: the corners eased off, the long edges not quite straight
  const j = (k, a) => f2((r(k) - .5) * a);
  const P = `M${f2(x0 + 2)} ${f2(y0 + j(1, .6))}L${f2(-w / 4)} ${f2(y0 + j(2, .5))}L${f2(w / 4)} ${f2(y0 + j(3, .5))}L${f2(-x0 - 2)} ${f2(y0 + j(4, .6))}Q${f2(-x0)} ${f2(y0)} ${f2(-x0 + j(5, .4))} ${f2(y0 + 2.2)}L${f2(-x0 + j(6, .5))} ${f2(y0 + SGH - 2)}Q${f2(-x0)} ${f2(y0 + SGH)} ${f2(-x0 - 2.4)} ${f2(y0 + SGH + j(7, .5))}L${f2(w / 5)} ${f2(y0 + SGH + j(8, .5))}L${f2(-w / 3)} ${f2(y0 + SGH + j(9, .5))}L${f2(x0 + 2.2)} ${f2(y0 + SGH)}Q${f2(x0)} ${f2(y0 + SGH)} ${f2(x0 + j(10, .4))} ${f2(y0 + SGH - 2.2)}L${f2(x0 + j(11, .5))} ${f2(y0 + 2)}Q${f2(x0)} ${f2(y0)} ${f2(x0 + 2)} ${f2(y0)}Z`;
  const img = (k, x, y, ww, hh, extra = '') => `<image href="${SG}${k}.webp${SGV}" x="${f2(x)}" y="${f2(y)}" width="${f2(ww)}" height="${f2(hh)}" preserveAspectRatio="none" ${extra}/>`;
  const px = [x0 + Math.min(14, w * .16), -x0 - Math.min(14, w * .16)], post = (x, k) => img('post' + k, x - 6, 22 - 50, 40, 54);
  let s = `<ellipse cx="${f2(w * .1)}" cy="23" rx="${f2(w / 2 + 6)}" ry="5" fill="#1C3210" opacity=".28" filter="url(#sgsoft)"/>`;
  s += `<path d="M${f2(x0 + 4)} 23L${f2(-x0 + 4)} 23L${f2(-x0 + 22)} 14L${f2(x0 + 22)} 14Z" fill="#1C3210" opacity=".16" filter="url(#sgsoft)"/>`;   // the board's shadow on the grass, back and right
  s += post(px[0], seed % 2) + post(px[1], (seed + 1) % 2);
  s += `<path d="${P}" transform="translate(1.2 1.8)" fill="#120C06" opacity=".38" filter="url(#sgsoft1)"/>`;                // its shadow on the posts
  s += `<g class="bd"><clipPath id="sgc-${id}"><path d="${P}"/></clipPath><mask id="sgm-${id}" maskUnits="userSpaceOnUse" x="${f2(x0 - 1)}" y="${f2(y0 - 1)}" width="${f2(w + 2)}" height="${SGH + 2}">${img('paint', x0 + ox, y0 - 1.5, SGL, SGTH)}${img('endL', x0, y0 - 1.5, 26, SGTH)}${img('endR', -x0 - 26, y0 - 1.5, 26, SGTH)}</mask>`;
  s += `<g clip-path="url(#sgc-${id})">${img('wood', x0 + ox * .7, y0 - 1.5, SGL, SGTH)}<rect x="${f2(x0)}" y="${f2(y0 - 1)}" width="${f2(w)}" height="${SGH + 2}" fill="${col}" mask="url(#sgm-${id})"/>`;
  s += `${img('shade', x0 + ox, y0 - 1.5, SGL, SGTH, 'style="mix-blend-mode:multiply"')}`;
  s += `<rect x="${f2(x0)}" y="${f2(y0)}" width="${f2(w)}" height="2.2" fill="#FFF6E0" opacity=".26"/><rect x="${f2(x0)}" y="${f2(y0 + SGH - 3)}" width="${f2(w)}" height="3" fill="#1A1008" opacity=".28"/></g>`;
  s += `<path d="${P}" fill="none" stroke="#24160B" stroke-width=".8" opacity=".9"/></g>`;
  // the plank's top face (we look a little down on it): bare weathered wood
  s += `<path d="M${f2(x0 + 2.4)} ${f2(y0 - .2)}L${f2(x0 + 4)} ${f2(y0 - 2.2)}H${f2(-x0 - 3)}L${f2(-x0 - 1.6)} ${f2(y0 - .2)}Z" fill="#A88A64" stroke="#24160B" stroke-width=".5"/><path d="M${f2(x0 + 5)} ${f2(y0 - 1.3)}H${f2(-x0 - 4)}" stroke="#6E5438" stroke-width=".3" opacity=".7" stroke-dasharray="${f2(6 + r(50) * 9)} ${f2(2 + r(51) * 4)}"/>`;
  for (const x of px) for (const y of [y0 + 6, y0 + SGH - 6]) s += `<circle cx="${f2(x)}" cy="${f2(y)}" r="1.25" fill="#3A332C"/><circle cx="${f2(x - .35)}" cy="${f2(y - .35)}" r=".5" fill="#8E857A"/><path d="M${f2(x + .4)} ${f2(y + 1)}l.3 2.4" stroke="#6E3A1C" stroke-width=".45" opacity=".55"/>`;
  // a few blades of grass in front of each post
  for (const x of px) for (let i = 0; i < 6; i++) { const gx = x - 4 + r(20 + i) * 8, h = 2 + r(30 + i) * 3.5, l = (r(40 + i) - .5) * 2; s += `<path d="M${f2(gx)} ${f2(22.6)}q${f2(l * .4)} ${f2(-h * .6)} ${f2(l)} ${f2(-h)}" stroke="${['#4E7A26', '#5E8A2E', '#6E9636'][i % 3]}" stroke-width=".55" fill="none" stroke-linecap="round"/>`; }
  return s;
}
// defs the signs share (put once in the scene's defs): soft shadows, and the routed letters (cut in: dark wall at the top left, a lit lip at the bottom right)
const SIGN_DEFS = `<pattern id="uc-haz" patternUnits="userSpaceOnUse" width="15" height="15" patternTransform="rotate(-40)"><rect width="15" height="15" fill="#EBCB1E"/><rect width="7.5" height="15" fill="#1A1714"/></pattern><filter id="tape-lie" x="-5%" y="-30%" width="110%" height="160%"><feDropShadow dx=".25" dy=".45" stdDeviation=".35" flood-color="#120C06" flood-opacity=".5"/></filter><filter id="sgsoft" x="-30%" y="-80%" width="160%" height="260%"><feGaussianBlur stdDeviation="1.8"/></filter><filter id="sgsoft1" x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation=".7"/></filter>
<filter id="routed" x="-5%" y="-25%" width="110%" height="150%"><feOffset in="SourceAlpha" dx=".7" dy=".9"/><feGaussianBlur stdDeviation=".35" result="o"/><feComposite in="SourceAlpha" in2="o" operator="out" result="wall"/><feFlood flood-color="#1A0E04" flood-opacity=".85"/><feComposite in2="wall" operator="in" result="dark"/>
<feOffset in="SourceAlpha" dx=".45" dy=".55" result="lo"/><feComposite in="lo" in2="SourceAlpha" operator="out" result="lip"/><feFlood flood-color="#FFF4DA" flood-opacity=".45"/><feComposite in2="lip" operator="in" result="light"/>
<feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="3"/><feColorMatrix values="0 0 0 0 .3 0 0 0 0 .22 0 0 0 0 .12 0 0 0 1.6 -.95"/><feComposite in2="SourceAlpha" operator="in" result="grit"/>
<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="grit"/><feMergeNode in="dark"/><feMergeNode in="light"/></feMerge></filter>`;
// the compass rose with the scale bar under it: an overlay in the bottom left corner of the window (#compass in #wrap, like the name badge), not part of the map
function compass() {
  const L = (x, y, s) => `<text x="${x}" y="${y}" text-anchor="middle" font-size="16" font-weight="800" fill="${INK}" style="font-family:'Land Head',sans-serif">${s}</text>`;
  const seg = [0, 1, 2, 3].map((i) => `<rect x="${12 + i * 29}" y="148" width="29" height="9" fill="${i % 2 ? '#FFF3DA' : INK}" stroke="${INK}" stroke-width="2"/>`).join('');
  const T = (x, s, a) => `<text x="${x}" y="176" text-anchor="${a}" font-size="13" font-weight="600" fill="${INK}" style="font-family:'Land Text',sans-serif">${s}</text>`;
  return `<svg viewBox="0 0 140 182" width="140" height="182" aria-hidden="true"><g transform="translate(70 68)"><g class="rose">
    <circle r="46" fill="#FFF3DA" stroke="${INK}" stroke-width="3"/><circle r="38" fill="none" stroke="#C9B58C" stroke-width="1.6" stroke-dasharray="2 4"/>
    <path d="M0 -40L7 -7L0 0Z" fill="#E9662A" stroke="${INK}" stroke-width="1.6" stroke-linejoin="round"/><path d="M0 -40L-7 -7L0 0Z" fill="#F7A57D" stroke="${INK}" stroke-width="1.6" stroke-linejoin="round"/>
    <path d="M0 40L7 7L0 0Z" fill="${INK}"/><path d="M0 40L-7 7L0 0Z" fill="#53626A"/>
    <path d="M40 0L7 -7L0 0ZM-40 0L-7 7L0 0Z" fill="${INK}"/><path d="M40 0L7 7L0 0ZM-40 0L-7 -7L0 0Z" fill="#53626A"/>
    <circle r="4" fill="#FFF3DA" stroke="${INK}" stroke-width="1.6"/>
    <g paint-order="stroke" stroke="#FFF3DA" stroke-width="4" stroke-linejoin="round">${L(0, -52, 'N')}${L(0, 64, 'S')}${L(60, 6, 'E')}${L(-60, 6, 'W')}</g></g></g>
    ${seg}${T(12, '0 m', 'start')}${T(70, '50 m', 'middle')}${T(128, '100 m', 'end')}</svg>`;
}

/* ================= the attractions ================= */
const OPTS = [
  { id: 'replay', name: 'Observation Tower', c: '#1D8AA1', d: '#12667A', href: '/observation-tower', short: 'Step through a finished BGA game' },
  { id: 'custom', name: 'Adventure Playground', c: '#E9662A', d: '#B44A19', href: '/adventure-playground', short: 'Open a lobby or join one' },
  { id: 'sandbox', name: 'Reconstruction', c: '#E0A02A', d: '#A9740F', href: '/reconstruction', short: 'Set up and edit any board' },
  { id: 'mini', name: 'Arcade', c: '#8058C4', d: '#5C3B98', href: '/arcade', short: 'Daily puzzles on real games' },
  { id: 'editor', name: 'Drawing Board', c: '#3E9A55', d: '#2A6E3C', href: '/drawing-board', short: 'Design your own zoo map' },
  { id: 'library', name: 'Science Library', c: '#C2344D', d: '#8E2236', href: '/science-library', short: 'Every card, with filters' },
  { id: 'research', name: 'Research Institute', c: '#2F5DA8', d: '#1E3F7A', href: '/research-institute', short: 'Statistics on cards, actions and players' },
  { id: 'pubs', name: 'Publications', c: '#D9568E', d: '#A63A69', href: '/publications', short: 'Support Park Nova' },
];
const ATT = Object.fromEntries(OPTS.map((o) => [o.id, o]));
let map = null, GEN = 0, VIS = [0, 0, 1920, 1080];
/* The big world (switched off for now, BIG_WORLD = true brings it back): 3 x 3 screens of the 1920 x 1080 core, the core in the
   middle (outback north, meadow round the rest), dragged round at any zoom, zoomed out to the whole world, the ground mirrored to its
   edges and planted sparsely, and a taller draggable map above the list on narrow screens. Off: the old viewport (the core fitted
   to the window, a little land round it, zoom 1x-4x, dragging only while zoomed, no zoom in portrait). */
const BIG_WORLD = false;
const WORLD = BIG_WORLD ? [-1920, -1080, 3840, 2160] : [-1400, -1000, 3320, 2100];   // (off: the land the old viewport can show)

/* ================= icons (drawn in a -22..22 box) ================= */
const MEEPLE = 'M0 -14C3.2 -14 5 -11.6 5 -9C5 -7.4 4.3 -6.2 3.4 -5.4C7 -5 13 -4 13 -.8C13 1.6 10 2.4 6.8 2.2L9.6 10.6C10.1 12.2 9.2 13 7.8 13H2.6L0 7.6L-2.6 13H-7.8C-9.2 13 -10.1 12.2 -9.6 10.6L-6.8 2.2C-10 2.4 -13 1.6 -13 -.8C-13 -4 -7 -5 -3.4 -5.4C-4.3 -6.2 -5 -7.4 -5 -9C-5 -11.6 -3.2 -14 0 -14Z';
const ICON = {
  replay(c) {
    const r = 13.5, a0 = -120 * Math.PI / 180, a1 = 168 * Math.PI / 180;
    const p0 = [r * Math.cos(a0), r * Math.sin(a0)], p1 = [r * Math.cos(a1), r * Math.sin(a1)];
    const d = [Math.sin(a0), -Math.cos(a0)], n = [-d[1], d[0]];
    const tip = [p0[0] + d[0] * 7, p0[1] + d[1] * 7], b1 = [p0[0] - d[0] * 1.5 + n[0] * 5.6, p0[1] - d[1] * 1.5 + n[1] * 5.6], b2 = [p0[0] - d[0] * 1.5 - n[0] * 5.6, p0[1] - d[1] * 1.5 - n[1] * 5.6];
    return `<path d="M${P([p0])}A${r} ${r} 0 1 1 ${P([p1])}" fill="none" stroke="${INK}" stroke-width="3.8" stroke-linecap="round"/>
      <path d="M${P([tip])}L${P([b1])}L${P([b2])}Z" fill="${INK}" stroke="${INK}" stroke-width="1.8" stroke-linejoin="round"/>
      <path d="M-4.2 -7.2L7.6 0L-4.2 7.2Z" fill="${c}" stroke="${INK}" stroke-width="2.3" stroke-linejoin="round"/>`;
  },
  custom(c) {
    return `<g transform="translate(6.2 -3.6) scale(.8)"><path d="${MEEPLE}" fill="#FFE6BF" stroke="${INK}" stroke-width="2.8" stroke-linejoin="round"/></g>
      <g transform="translate(-4.6 3.4) scale(.9)"><path d="${MEEPLE}" fill="${c}" stroke="${INK}" stroke-width="2.6" stroke-linejoin="round"/><path d="M-1.5 -11.5C-.4 -12.2 1.2 -12.3 2.2 -11.6" stroke="#fff" stroke-width="1.6" fill="none" stroke-linecap="round" opacity=".7"/></g>`;
  },
  sandbox(c) {
    return `<path d="M-13.5 -5C-13.5 -15.5 2.5 -15.5 2.5 -5" fill="none" stroke="${INK}" stroke-width="2.2"/>
      <g transform="translate(11 -1) rotate(16)"><path d="M0 -16V4" stroke="${INK}" stroke-width="5.4" stroke-linecap="round"/><path d="M0 -16V4" stroke="#C99560" stroke-width="2.8" stroke-linecap="round"/><path d="M-4 -16H4" stroke="${INK}" stroke-width="3.4" stroke-linecap="round"/><path d="M-4.6 2.5H4.6L4 9.5C3 13.6 -3 13.6 -4 9.5Z" fill="#B9CBD2" stroke="${INK}" stroke-width="2" stroke-linejoin="round"/></g>
      <path d="M-15.5 -5L-13 11.5H.6L3.2 -5Z" fill="${c}" stroke="${INK}" stroke-width="2.4" stroke-linejoin="round"/>
      <path d="M-14.6 2H2.1" stroke="#FFF1D6" stroke-width="3"/>
      <path d="M-16.5 -6.6H4.2" stroke="${INK}" stroke-width="3.6" stroke-linecap="round"/>
      <path d="M-15 14C-11 8 -3 7 2 10C7 7 12.5 8 15.5 14Z" fill="#F4D892" stroke="${INK}" stroke-width="2.3" stroke-linejoin="round"/>
      <circle cx="-6" cy="11.4" r=".9" fill="#C8A55C"/><circle cx="7" cy="11.6" r=".9" fill="#C8A55C"/><circle cx="1" cy="12.6" r=".9" fill="#C8A55C"/>`;
  },
  mini(c) {
    return `<g transform="translate(-1.6 1.6)"><path d="M-12 -12H-4.5C-5.5 -14 -5.5 -19 0 -19C5.5 -19 5.5 -14 4.5 -12H12V-4.5C14 -5.5 19 -5.5 19 0C19 5.5 14 5.5 12 4.5V12H4.5C5.5 10 5.5 6 0 6C-5.5 6 -5.5 10 -4.5 12H-12Z" fill="${c}" stroke="${INK}" stroke-width="2.6" stroke-linejoin="round"/>
      <path d="M-8.5 -8.5H-3" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".6"/>
      <path d="M-4 -2.5l1.3 2.7 3 .4 -2.2 2.1 .5 3 -2.6 -1.4 -2.7 1.4 .5 -3 -2.1 -2.1 3 -.4Z" fill="#FFD84D" stroke="${INK}" stroke-width="1.3" stroke-linejoin="round"/></g>`;
  },
  editor(c) {
    const hx = (cx, cy, fill) => `<polygon points="${P(hexPts(cx, cy, 8.2, 30))}" fill="${fill}" stroke="${INK}" stroke-width="2.1" stroke-linejoin="round"/>`;
    return `<g transform="translate(-3.6 -.9)">${hx(-7.4, -4.5, c)}${hx(7.4, -4.5, '#78C3DB')}${hx(0, 8.3, '#F3E1B5')}
      <path d="M-9.5 -6.5l3 -2.5 3 2.5" stroke="#fff" stroke-width="1.4" fill="none" opacity=".7"/>
      <path d="M4.2 -4.5q1.6 -1.6 3.2 0t3.2 0" stroke="#fff" stroke-width="1.5" fill="none" stroke-linecap="round"/>
      <g transform="translate(6.5 3.5) rotate(38)"><rect x="-3.2" y="-16" width="6.4" height="17" fill="#F6CF3C" stroke="${INK}" stroke-width="1.9"/><path d="M-3.2 1L3.2 1L0 7.6Z" fill="#EFD2A8" stroke="${INK}" stroke-width="1.9" stroke-linejoin="round"/><path d="M-1.1 5.3L1.1 5.3L0 7.6Z" fill="${INK}"/><rect x="-3.2" y="-20.5" width="6.4" height="4.5" rx="1.2" fill="#EE8FA0" stroke="${INK}" stroke-width="1.9"/></g></g>`;
  },
  research(c) {                                                           // a bar chart
    return `<path d="M-14 12H14" stroke="${INK}" stroke-width="2.6" stroke-linecap="round"/><rect x="-12" y="1" width="7" height="11" fill="#6FB3C9" stroke="${INK}" stroke-width="2.2"/><rect x="-3.5" y="-7" width="7" height="19" fill="${c}" stroke="${INK}" stroke-width="2.2"/><rect x="5" y="-14" width="7" height="26" fill="#F6CF3C" stroke="${INK}" stroke-width="2.2"/>`;
  },
  pubs(c) {                                                               // a coin with a heart
    return `<circle r="13.5" fill="#F2B63D" stroke="${INK}" stroke-width="2.6"/><circle r="9.5" fill="none" stroke="#C98A1E" stroke-width="1.6"/><path d="M0 7C-6 2 -8 -1 -8 -4C-8 -7 -4 -8 0 -4C4 -8 8 -7 8 -4C8 -1 6 2 0 7Z" fill="${c}" stroke="${INK}" stroke-width="1.8" stroke-linejoin="round"/>`;
  },
  library(c) {                                                            // an open book, its lines in the library's ruby
    return `<path d="M-15 -9C-9 -12 -4 -11 0 -7C4 -11 9 -12 15 -9V11C9 8 4 9 0 12C-4 9 -9 8 -15 11Z" fill="#FFF7E6" stroke="${INK}" stroke-width="2.6" stroke-linejoin="round"/><path d="M0 -7V12" stroke="${INK}" stroke-width="2.4"/>
      <path d="M-11 -4C-8 -5 -5 -5 -3 -3M-11 1C-8 0 -5 0 -3 2M-11 6C-8 5 -5 5 -3 7M3 -3C5 -5 8 -5 11 -4M3 2C5 0 8 0 11 1M3 7C5 5 8 5 11 6" fill="none" stroke="${c}" stroke-width="2" stroke-linecap="round"/>`;
  },
};
const badge = (o, size = 48) => `<svg viewBox="-26 -26 52 52" width="${size}" height="${size}" aria-hidden="true"><circle r="24.5" fill="${o.c}" stroke="${INK}" stroke-width="2.6"/><circle r="19.6" fill="#FFF7E6" stroke="${INK}" stroke-width="2"/><g transform="scale(.86)">${ICON[o.id](o.c)}</g></svg>`;

// The ground artwork supplies the visible clearing. This shape keeps it clickable.
/* --- Adventure Playground: a slide tower (varnished larch on blue-grey steel posts, a shingle roof, a stainless spiral tube slide
   that runs out into an open chute over a play-sand bed) is the attraction: only it opens /adventure-playground and hovers. Painted,
   not rendered (scripts/park_render/playground/paint_tower.py + paintlib.py); its shadow lies on the ground (PLAYGROUND_GROUND). --- */
const PLAYGROUND_TOWER = { ax: 190, ay: 245, w: 440, h: 315, v: 'brushed-pewter1' };
function playgroundArt() {
  const t = PLAYGROUND_TOWER;
  return {
    // the click area: the tower with its roof, the spiral slide and the chute, the posts' foot (the picture itself takes no clicks)
    pad: `<rect x="-60" y="-200" width="120" height="215" fill="transparent" pointer-events="fill"/><rect x="-152" y="-145" width="108" height="178" fill="transparent" pointer-events="fill"/><ellipse cx="-20" cy="10" rx="95" ry="30" fill="transparent" pointer-events="fill"/>`,
    body: `<image href="/assets/playground/slide-tower.webp?v=${t.v}" x="${-t.ax}" y="${-t.ay}" width="${t.w}" height="${t.h}" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>`,
    foot: [80, 34, 6],
  };
}
/* The old river red gum with a bush cabin in its fork (slab walls, a corrugated iron roof, shutters, a window box, bunting, a lantern,
   a bucket on a pulley) and an old tyre swing; scenery only (no click, no hover), painted by scripts/park_render/playground/paint_gum.py. */
const PLAYGROUND_GUM = { x: 1045, y: 586, ax: 200.33, ay: 282, w: 450.67, h: 309, v: 'gum12', k: 1.75 };   // k: the tree is drawn 1.75 times its painted size, grown from the foot of the trunk (x, y); the koalas keep their size (koalaAt)
// a koala keeps its size on the grown tree: drawn at 1 / k round the point it sits on (fx, fy, in the tree picture's px), with its own shadows and the bark in front of its paws
const koalaAt = (fx, fy) => `translate(${fx} ${fy}) scale(${(1 / PLAYGROUND_GUM.k).toFixed(5)}) translate(${-fx} ${-fy})`;
// The koalas, contact shadows, and foreground bark use the gum sprite's pixel coordinates. The perching koala keeps its size
// (koalaAt) and has the gum's own sharpness (one pixel per sprite pixel; scripts/park_render/playground/koalas/make_koalas.py).
// The mother hugging the side branch of the right fork (koala-mother-hug.webp, its contact shading painted in) is drawn at the
// grown tree's scale, registered to gum7.
const PLAYGROUND_GUM_STAND = [PLAYGROUND_GUM.y, `<g transform="translate(${PLAYGROUND_GUM.x} ${PLAYGROUND_GUM.y}) scale(${PLAYGROUND_GUM.k})" pointer-events="none" aria-hidden="true">
  <svg x="${-PLAYGROUND_GUM.ax}" y="${-PLAYGROUND_GUM.ay}" width="${PLAYGROUND_GUM.w}" height="${PLAYGROUND_GUM.h}" viewBox="0 0 1352 927" preserveAspectRatio="none">
    <defs>
      <clipPath id="koala-front-bark">
        <path transform="${koalaAt(492, 452.2)}" d="M 544 393 Q 533 429 523 452 Q 517 474 510 490 L 531 496 Q 541 465 551 442 L 565 395 Z"/>
        <path transform="${koalaAt(492, 452.2)}" d="M 462 457 Q 472 456 481 462 Q 485 465 490 469 L 493 478 Q 476 469 462 465 Z"/>
      </clipPath>
      <filter id="koala-soft-contact" x="-70%" y="-100%" width="240%" height="300%"><feGaussianBlur stdDeviation="2.1"/></filter>
    </defs>
    <image id="playground-gum-art" href="/assets/playground/gum-tree.webp?v=${PLAYGROUND_GUM.v}" width="1352" height="927"/>
    <g fill="#282215" opacity=".42" filter="url(#koala-soft-contact)">
      <g transform="${koalaAt(492, 452.2)}"><path d="M 476 452 Q 494 461 524 465 L 521 471 Q 496 468 472 455 Z"/>
      <path d="M 443 399 Q 447 401 451 411 L 448 414 Q 445 408 443 399 Z"/></g>
    </g>
    <image href="/assets/playground/koala-perch-one.webp?v=koalas3" x="430" y="350" width="124" height="131" transform="${koalaAt(492, 452.2)}"/>
    <!-- Approved grip and contact shading registered to the gum7 fork. -->
    <image href="/assets/playground/koala-mother-hug.webp?v=fur-situp" x="750" y="467" width="77" height="71"/>
    <use href="#playground-gum-art" clip-path="url(#koala-front-bark)"/>
  </svg>
</g>`];
// the worn, dry summer lawn inside the palisade with the tower's sand bed (it covers the old sand oval of the paths picture),
// the gum's dappled shadow and the tower's shadow
/* The ground inside the palisade comes at 2 px per unit; past that (zoomed in) its 3 px copy takes over, like the meadow tiles. */
const PG_GROUND = { lo: '/assets/playground/ground-tower.webp?v=hd2', hi: '/assets/playground/ground-tower@3.webp?v=hd2', box: [540, 370, 1460, 880] };
const PLAYGROUND_GROUND = `<image id="pg-ground" href="${PG_GROUND.lo}" x="540" y="370" width="920" height="510" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>`
  + `<image href="/assets/playground/gum-shadow.webp?v=gum7" x="964.33" y="500.67" width="510.67" height="111.33" transform="translate(${PLAYGROUND_GUM.x} ${PLAYGROUND_GUM.y}) scale(${PLAYGROUND_GUM.k}) translate(${-PLAYGROUND_GUM.x} ${-PLAYGROUND_GUM.y})" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>`
  + `<image href="/assets/playground/slide-tower-shadow.webp?v=slide-exit2" x="562" y="373" width="440" height="315" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>`;
/* --- Adventure Playground equipment: a bush-log seesaw (a split log on crossed-log trestles, a stump under each end) and a classic
   steel roundabout (four painted segments, blue-grey handrails), painted by scripts/park_render/playground/paint_equipment.py
   (+ equiplib.py). Scenery only (no click, no hover). Both move (js/park-playground-motion.js): each is a grid of painted frames
   (the seesaw tilting from stump to stump, the roundabout's rails and hub turning a quarter) shown through a nested <svg> whose
   viewBox moves from cell to cell. The roundabout's coloured deck is not in the frames (its four colours repeat only once a
   turn): it is one flat top-down picture (roundabout-deck.webp, scripts/park_render/playground/split_roundabout.py) under the
   rails, turned by its transform (deckMatrix); the frames carry the rails' shadows on the deck as a darkening. They stand at their anchors (ay) and are depth-sorted with the plantings; the worn earth under each and the
   roundabout's deck shadow are flat ground pictures, the seesaw's moving shadow is a frame grid in the ground layer too.
   x, y, w, h: the frame's place in map units; fw, fh: a cell of the grid in px (3 px per map unit); cols, rows, n: the grid.
   The three spring riders (zebra, ibex, tapir: painted plywood boards on a steel spring, scripts/park_render/playground/riders/)
   stand on the lawn between the tree and the seesaw and rock nose-up to nose-down (rock: 1; frames from -7 to +7 degrees),
   each with its moving shadow; their ground is the worn earth round the base. --- */
const PLAYGROUND_EQUIP = {
  roundabout: { ay: 503, x: 1188, y: 433.667, w: 114, h: 77.333, fw: 342, fh: 232, cols: 11, rows: 3, n: 24,
    ground: [1165, 331, 222, 226], v: 'eq3',
    deck: { T: 400, Rt: 48.6, k: 1.05, hd: 15, u0: -80, v0: -172, cx: 69, cy: 308, v: 'deck1' } },
  seesaw: { ay: 782, x: 878.667, y: 697, w: 202.667, h: 97, fw: 608, fh: 291, cols: 6, rows: 4, n: 21,
    ground: [848, 670, 264, 166], v: 'eq2',
    shadow: { x: 883, y: 757, w: 229, h: 38, fw: 687, fh: 114, cols: 5, rows: 5, n: 21 } },
  'rider-zebra': { ay: 676, x: 963, y: 614.667, w: 65.333, h: 64.333, fw: 196, fh: 193, cols: 6, rows: 2, n: 11,
    ground: [978.667, 669, 33, 14.333], v: 'r1', rock: 1,
    shadow: { x: 977.667, y: 662.333, w: 97, h: 17.667, fw: 291, fh: 53, cols: 6, rows: 2, n: 11 } },
  'rider-ibex': { ay: 700, x: 1013.333, y: 638.667, w: 78, h: 64.333, fw: 234, fh: 193, cols: 6, rows: 2, n: 11,
    ground: [1035.667, 693, 33, 14.333], v: 'r1', rock: 1,
    shadow: { x: 1033, y: 686, w: 88.667, h: 18, fw: 266, fh: 54, cols: 6, rows: 2, n: 11 } },
  'rider-tapir': { ay: 672, x: 1079, y: 620.333, w: 71, h: 54.667, fw: 213, fh: 164, cols: 6, rows: 2, n: 11,
    ground: [1095.67, 665, 33, 14.333], v: 'r2', rock: 1,
    shadow: { x: 1095, y: 660, w: 88.667, h: 16, fw: 266, fh: 48, cols: 6, rows: 2, n: 11 } },
};
function frameSprite(id, href, f) {
  return `<svg id="${id}" x="${f.x}" y="${f.y}" width="${f.w}" height="${f.h}" viewBox="0 0 ${f.fw} ${f.fh}" preserveAspectRatio="none" overflow="hidden" `
    + `data-fw="${f.fw}" data-fh="${f.fh}" data-cols="${f.cols}" data-n="${f.n}" pointer-events="none" aria-hidden="true">`
    + `<image href="${href}" x="0" y="0" width="${f.cols * f.fw}" height="${f.rows * f.fh}" preserveAspectRatio="none"/></svg>`;
}
const PLAYGROUND_EQUIP_GROUND = Object.entries(PLAYGROUND_EQUIP).map(([id, e]) => `<image href="/assets/playground/${id}-ground.webp?v=${e.v}" x="${e.ground[0]}" y="${e.ground[1]}" width="${e.ground[2]}" height="${e.ground[3]}" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>`).join('');
const PLAYGROUND_EQUIP_SHADOWS = Object.entries(PLAYGROUND_EQUIP).filter(([, e]) => e.shadow)
  .map(([id, e]) => frameSprite(`pg-${id}-shadow`, `/assets/playground/${id}-shadow.webp?v=${e.v}`, e.shadow)).join('');
/* the roundabout's deck: texture px (tx, ty) -> frame cell px for a turn of deg degrees, in the painter's oblique view
   (u = x + .46 z, v = -y - .30 z, 3 px per map unit); the same function is in js/park-playground-motion.js */
function deckMatrix(deg, d) {
  const g = deg * Math.PI / 180, c = Math.cos(g), s = Math.sin(g), m = 3 * d.k * 2 * d.Rt / d.T;
  const ux = c + .46 * s, uz = -s + .46 * c, vx = -.3 * s, vz = -.3 * c;
  return `matrix(${(m * ux).toFixed(5)} ${(m * vx).toFixed(5)} ${(m * uz).toFixed(5)} ${(m * vz).toFixed(5)} `
    + `${(-d.Rt * 3 * d.k * (ux + uz) - 3 * d.u0 - d.cx).toFixed(3)} ${(-d.Rt * 3 * d.k * (vx + vz) + 3 * (-d.k * d.hd - d.v0) - d.cy).toFixed(3)})`;
}
function deckSprite(id, e) {
  const d = e.deck;
  return `<svg id="${id}" x="${e.x}" y="${e.y}" width="${e.w}" height="${e.h}" viewBox="0 0 ${e.fw} ${e.fh}" preserveAspectRatio="none" overflow="hidden" `
    + `data-t="${d.T}" data-rt="${d.Rt}" data-k="${d.k}" data-hd="${d.hd}" data-u0="${d.u0}" data-v0="${d.v0}" data-cx="${d.cx}" data-cy="${d.cy}" pointer-events="none" aria-hidden="true">`
    + `<image href="/assets/playground/roundabout-deck.webp?v=${d.v}" x="0" y="0" width="${d.T}" height="${d.T}" transform="${deckMatrix(0, d)}"/></svg>`;
}
const PLAYGROUND_EQUIP_STAND = Object.entries(PLAYGROUND_EQUIP).map(([id, e]) => [e.ay,
  (e.deck ? deckSprite(`pg-${id}-deck`, e) : '') + frameSprite(`pg-${id}`, `/assets/playground/${id}-frames.webp?v=${e.v}`, e)]);
/* the rope pyramid in the northwest corner between the tower and the gum: a climbing net of rust-red main ropes and hemp rings
   round a galvanised mast (scripts/park_render/playground/climbing_net.py, painted like the other equipment, 3 px per map unit).
   Scenery only; it stands at the mast's foot (ay), its trodden bark mulch and cast shadow are a ground picture. */
const PLAYGROUND_NET = { ay: 500, body: [804.667, 395.333, 106.667, 117.667], ground: [798.667, 482.333, 131.333, 32.667], v: 'net2' };
const netImage = (href, [x, y, w, h], id) => `<image${id ? ` id="${id}"` : ''} href="${href}" x="${x}" y="${y}" width="${w}" height="${h}" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>`;
const PLAYGROUND_NET_GROUND = netImage(`/assets/playground/climbing-net-ground.webp?v=${PLAYGROUND_NET.v}`, PLAYGROUND_NET.ground);
const PLAYGROUND_NET_STAND = [PLAYGROUND_NET.ay, netImage(`/assets/playground/climbing-net.webp?v=${PLAYGROUND_NET.v}`, PLAYGROUND_NET.body, 'pg-climbing-net')];
/* the gum's tyre swing, lifted out of the tree picture (scripts/park_render/playground/split_swing.py) so it can sway in the wind:
   turned about the knot of its rope (px, py); it hangs in front of the trunk (stands at the tyre's ground point). On the grown gum
   (PLAYGROUND_GUM.k) it is tied further in on the same branch (tree picture px (310, 625.6)); the tyre keeps its size and its height
   above the ground (tyre: the picture's rows 158-246 at x, ty), the rope (rows 10-160) is stretched from the knot down to the tyre. */
const PLAYGROUND_SWING = { x: 863.2, ty: 565.667, w: 32, px: 875.26, py: 457.43, ay: 594, v: 'swing1' };
const PLAYGROUND_SWING_STAND = [PLAYGROUND_SWING.ay, `<g id="pg-swing" data-px="${PLAYGROUND_SWING.px}" data-py="${PLAYGROUND_SWING.py}" pointer-events="none">`
  + `<svg x="${PLAYGROUND_SWING.x}" y="${PLAYGROUND_SWING.py}" width="${PLAYGROUND_SWING.w}" height="${(PLAYGROUND_SWING.ty - PLAYGROUND_SWING.py + 1).toFixed(3)}" viewBox="0 10 96 150" preserveAspectRatio="none" overflow="hidden" aria-hidden="true"><image href="/assets/playground/gum-swing.webp?v=${PLAYGROUND_SWING.v}" width="96" height="246"/></svg>`
  + `<svg x="${PLAYGROUND_SWING.x}" y="${PLAYGROUND_SWING.ty}" width="${PLAYGROUND_SWING.w}" height="29.333" viewBox="0 158 96 88" preserveAspectRatio="none" overflow="hidden" aria-hidden="true"><image href="/assets/playground/gum-swing.webp?v=${PLAYGROUND_SWING.v}" width="96" height="246"/></svg></g>`];

/* --- Reconstruction: the painted sandbox in yellow play sand (scripts/park_render/sandbox/recolor_sand.py; the moat's water
   repainted by hand, then scripts/park_render/sandbox/moat_touchup.py), anchored at map (1262, 616). Shown at the picture's own shape (1580 x 936 px). --- */
const SANDBOX_ART = { ax: 98.866, ay: 67.939, w: 197.731, h: 117.137, v: 'moat1' };
function sandboxArt() {
  const t = SANDBOX_ART;
  return {
    // the click area: the outline of the frame, the castle and its flag (traced from the picture's alpha; the picture takes no clicks)
    pad: `<path d="M-94.7 -24.5L-98.9 26.4L-6.8 49.1L3 49.1L98.7 26.5L98.7 12.3L92.1 -25.3L-0.1 -46.9L-2.4 -51.7L-8.8 -52.8L-8.5 -56.4L6.1 -57.7L3.5 -61.4L6.3 -63.1L-5.8 -65.3L-6.5 -67.9L-8.4 -67.9L-11.1 -53L-19.1 -51.4L-22.2 -43.4L-72.2 -32Z" fill="transparent" pointer-events="fill"/>`,
    body: `<defs><filter id="sandbox-ground-shade" x="-18%" y="-24%" width="136%" height="150%"><feGaussianBlur stdDeviation="2.5"/></filter></defs><path d="M0 -47.3L98 -25.4L99 27.2L2 50.9L-95 27.2L-95 -24.6Z" fill="#3a471e" opacity=".24" filter="url(#sandbox-ground-shade)" pointer-events="none" aria-hidden="true"/><image href="/assets/reconstruction/sandbox-castle.webp?v=${t.v}" x="${-t.ax}" y="${-t.ay}" width="${t.w}" height="${t.h}" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>`,
    foot: [100, 48, 1],
  };
}

/* --- bridges --- */
function bridge(x, y, rot, len = 90, w = 34) {
  let pl = '';
  for (let i = -len / 2 + 6; i < len / 2 - 2; i += 9) pl += `<path d="M${i} ${-w / 2 + 2}V${w / 2 - 2}" stroke="${C.wood}" stroke-width="1.6"/>`;
  return `<g transform="translate(${x} ${y}) rotate(${rot})"><rect x="${-len / 2 + 6}" y="${-w / 2 + 8}" width="${len}" height="${w}" fill="#2B4A55" opacity=".25"/><rect x="${-len / 2}" y="${-w / 2}" width="${len}" height="${w}" rx="3" fill="${C.woodL}" stroke="${INK}" stroke-width="2.6"/>${pl}
    <path d="M${-len / 2 - 4} ${-w / 2}H${len / 2 + 4}M${-len / 2 - 4} ${w / 2}H${len / 2 + 4}" stroke="${INK}" stroke-width="7" stroke-linecap="round"/><path d="M${-len / 2 - 4} ${-w / 2}H${len / 2 + 4}M${-len / 2 - 4} ${w / 2}H${len / 2 + 4}" stroke="${C.wood}" stroke-width="3.6" stroke-linecap="round"/></g>`;
}
function walkers(path, dur = 64) {
  const walker = (inner, begin, shadow = 12) => `<g class="emu"><animateMotion dur="${dur}s" begin="${begin}s" repeatCount="indefinite" path="${path}" keyPoints="0;1;1;0;0" keyTimes="0;.46;.5;.96;1" calcMode="linear"/>
    <ellipse rx="${shadow}" ry="${f(shadow / 4.5)}" fill="#2B3A1C" opacity=".22"/><g><animateTransform attributeName="transform" type="scale" values="1 1;-1 1;1 1" keyTimes="0;.48;.98" calcMode="discrete" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>${inner}</g></g>`;
  return walker(`<g transform="scale(.82)">${emuAdult(.9, 0)}</g>`, -12, 26) + walker(`<g transform="scale(.82)">${emuChick(.5, 0)}</g>`, -9.6) + walker(`<g transform="scale(.76)">${emuChick(.5, -.2)}</g>`, -8);
}


/* ================= the outback and park grounds ================= */
const LAWN0 = [[-3400, 340], [-2900, 345], [-2300, 350], [-1900, 370], [-1300, 380], [-700, 370], [-300, 350], [-60, 330], [200, 300], [470, 252], [700, 205], [960, 174], [1200, 222], [1420, 296], [1700, 352], [2000, 368], [2400, 380], [3200, 390], [4000, 380], [4400, 368], [5000, 372], [5600, 375]];
let LAWN_TOP = LAWN0;
const lawnTopAt = (x) => { for (let i = 1; i < LAWN_TOP.length; i++) { const [x0, y0] = LAWN_TOP[i - 1], [x1, y1] = LAWN_TOP[i]; if (x <= x1) return y0 + (y1 - y0) * (x - x0) / (x1 - x0); } return 390; };
function lawn() {
  const top = smooth(LAWN_TOP, false).slice(1);
  const d = 'M' + top + `L5600 2400L-3400 2400Z`;
  return `<defs><clipPath id="grass-boundary" clipPathUnits="userSpaceOnUse"><path d="${d}"/></clipPath></defs>
    <path d="${d}" fill="url(#grass-ground)"/>
    <g clip-path="url(#grass-boundary)" pointer-events="none" aria-hidden="true">${MIRRORS([-1300, 100, 3200, 2100]).map((t) => `<image data-ground="meadow" href="${groundSrc('meadow')}" x="-1300" y="100" width="4500" height="2000" preserveAspectRatio="none"${t}/>`).join('')}<g id="meadow-hd"></g></g>
    <g id="bird-flight-ridge" aria-hidden="true" pointer-events="none"></g>
    <mask id="hedge-lo-mask" maskUnits="userSpaceOnUse" x="${HEDGE_HD.x}" y="${HEDGE_HD.y}" width="${HEDGE_HD.w}" height="${HEDGE_HD.h}"><rect x="${HEDGE_HD.x}" y="${HEDGE_HD.y}" width="${HEDGE_HD.w}" height="${HEDGE_HD.h}" fill="#fff"/></mask>
    <g mask="url(#hedge-lo-mask)">${floweringHedge(groundSrc('hedge'))}</g><g id="hedge-hd" pointer-events="none" aria-hidden="true"></g>${BIG_WORLD ? `<g transform="translate(-2606 0) scale(-1 1)">${floweringHedge(groundSrc('hedge'))}</g><g transform="translate(6406 0) scale(-1 1)">${floweringHedge(groundSrc('hedge'))}</g>` : ''}`;
}
/* a box [x0, y0, x1, y1] of a picture and its mirror images round it, as transform attributes: west, east, north, south and the
   corners (`sides` picks them); the world is filled by the same pictures mirrored, with no new download */
function MIRRORS([x0, y0, x1, y1], sides = 'wens') {
  if (!BIG_WORLD) return [''];
  const xs = [['', ''], ...(sides.includes('w') ? [[`translate(${2 * x0} 0) scale(-1 1)`, 'w']] : []), ...(sides.includes('e') ? [[`translate(${2 * x1} 0) scale(-1 1)`, 'e']] : [])];
  const ys = [['', ''], ...(sides.includes('n') ? [[`translate(0 ${2 * y0}) scale(1 -1)`, 'n']] : []), ...(sides.includes('s') ? [[`translate(0 ${2 * y1}) scale(1 -1)`, 's']] : [])];
  const out = [];
  for (const [tx] of xs) for (const [ty] of ys) { const t = [ty, tx].filter(Boolean).join(' '); out.push(t ? ` transform="${t}"` : ''); }
  return out;
}
/* The outback: the bare painted desert (scripts/park_render/outback/, the vegetation of the old picture painted out, Uluru kept),
   mirrored round to the world's edges, and its plants and rocks (cut out of the old picture into one atlas) scattered at random:
   dense by the hedge, thinner and drier the further from the park. The hedge is drawn over their feet. */
const OUTBACK_ATLAS = '/assets/park-outback-plants.webp?v=1', OUTBACK_PX = 1.4;       // atlas pixels per map unit
const OUTBACK_SPRITES = {"bush": [[559, 0, 336, 134], [1329, 0, 234, 125], [0, 144, 299, 115]], "shrub": [[897, 0, 233, 126], [1132, 0, 195, 126], [301, 144, 215, 96], [518, 144, 217, 96], [737, 144, 205, 92], [944, 144, 165, 91], [1111, 144, 150, 83], [1263, 144, 149, 83], [1414, 144, 145, 77]], "grass": [[0, 0, 277, 142], [279, 0, 278, 140]], "rock": [[0, 261, 190, 73], [192, 261, 189, 70], [383, 261, 185, 67], [570, 261, 157, 65]], "tuft": [[729, 261, 137, 59], [868, 261, 123, 58], [993, 261, 72, 55], [1067, 261, 52, 55], [1121, 261, 66, 52], [1189, 261, 108, 49], [1299, 261, 60, 49], [1361, 261, 137, 48], [1500, 261, 99, 48], [0, 336, 76, 48], [78, 336, 88, 47], [168, 336, 53, 47], [223, 336, 66, 46], [291, 336, 73, 42], [366, 336, 44, 36], [412, 336, 50, 34]]};
function outbackPlants() {
  const r = rng(2611), pts = [], cell = 60, grid = new Map();
  const key = (x, y) => `${Math.floor(x / cell)},${Math.floor(y / cell)}`;
  const far = (x, y) => Math.hypot((x - 960) / 1.35, y - 250);           // distance from the park's north edge
  const spacing = (d) => 70 + d * .12;                                     // the gap between plants grows with the distance
  const free = (x, y, sp) => { const gx = Math.floor(x / cell), gy = Math.floor(y / cell), n = Math.ceil(sp / cell);
    for (let i = -n; i <= n; i++) for (let j = -n; j <= n; j++) for (const q of grid.get(`${gx + i},${gy + j}`) || []) if (Math.hypot(q[0] - x, q[1] - y) < Math.min(sp, q[2])) return false;
    return true; };
  for (let t = 0; t < 24000; t++) {
    const x = WORLD[0] + r() * (WORLD[2] - WORLD[0]), y = WORLD[1] + r() * (lawnTopAt(x) + 40 - WORLD[1]);
    if (((x - 370) / 400) ** 2 + ((y - 115) / 120) ** 2 < 1) continue;                 // Uluru
    const d = far(x, y), sp = spacing(d);
    if (!free(x, y, sp)) continue;
    const k = key(x, y); if (!grid.has(k)) grid.set(k, []); grid.get(k).push([x, y, sp]); pts.push([x, y, d]);
  }
  pts.sort((a, b) => a[1] - b[1]);
  return pts.map(([x, y, d]) => {
    const u = Math.min(1, d / 1600), q = r();
    // near the park: bushes and shrubs among the grass; far out: mostly dry tufts and stones
    const w = { bush: .10 - .08 * u, shrub: .26 - .18 * u, grass: .16 - .08 * u, rock: .12 + .10 * u };
    let kind = 'tuft', acc = 0; for (const [kk, v] of Object.entries(w)) { acc += v; if (q < acc) { kind = kk; break; } }
    const list = OUTBACK_SPRITES[kind], [ax, ay, aw, ah] = list[Math.floor(r() * list.length)];
    const sc = (.82 + r() * .32) / OUTBACK_PX, ww = aw * sc, hh = ah * sc, flip = r() < .5;
    return `<svg x="${f(x - ww / 2)}" y="${f(y - hh * .8)}" width="${f(ww)}" height="${f(hh)}" viewBox="${ax} ${ay} ${aw} ${ah}" preserveAspectRatio="none" overflow="hidden"${flip ? ` transform="translate(${f(2 * x)} 0) scale(-1 1)"` : ''}><image href="${OUTBACK_ATLAS}" width="${1600}" height="${384}"/></svg>`;
  }).join('');
}
/* The planted outskirts outside the 1920 x 1080 park core. */
function outskirts() {
  const r = rng(404); let g = '';
  const core = (x, y, m) => x > -m && x < 1920 + m && y > -m && y < 1080 + m;
  for (let y = -60; y < 1700; y += 120) for (let x = -1100; x < 3000; x += 130) {
    let X = x + (r() - .5) * 90, Y = y + (r() - .5) * 70;
    if (core(X, Y, 40) || Y < lawnTopAt(X) + 60 || r() < .45) continue;
    if ((X < 40 && Y > 840 && Y < 1110) || (X > -40 && X < 320 && Y > 1040)) continue;   // the compass sits in the bottom left corner of the window: left of the park in wide windows, under it in taller ones
    // Set plants and rocks just outside the entrance apron.
    const dx = (f(X) - 960) / 268, dy = (f(Y) - 1086) / 128;
    const distance = Math.hypot(dx, dy);
    if (distance > 0 && distance < 1.13) {
      X = 960 + 268 * dx * 1.22 / distance;
      Y = 1086 + 128 * dy * 1.22 / distance;
    }
    const k = r();
    if (k < .55) g += bush(...creeksideShrub(f(X), f(Y)), .7 + r() * .5, 100 + Math.floor(r() * 50));
    else if (k < .75) g += wattle(f(X), f(Y), .7 + r() * .3, 3 + Math.floor(r() * 20));
    else if (k < .85) r();                                     // (was a drawn flower bed: its draw stays, so nothing else in the outskirts moves)
    else {
      // the third kind was a cluster of pebbles (removed): its draws stay, so nothing else in the outskirts moves
      r(); r();                                                // (was a rock: its draws stay)
    }
  }
  if (!BIG_WORLD) return g;
  // the land beyond the old outskirts (the big world): scattered bushes and wattles, sparser further out
  const r2 = rng(909);
  for (let y = -60; y < WORLD[3] - 40; y += 140) for (let x = WORLD[0] + 40; x < WORLD[2] - 40; x += 150) {
    const X = x + (r2() - .5) * 110, Y = y + (r2() - .5) * 90, k = r2(), keep = r2();
    if (X > -1160 && X < 3060 && Y < 1760) continue;                       // the old outskirts and the park
    if (Y < lawnTopAt(X) + 60 || keep < .5) continue;
    if (k < .6) g += bush(f(X), f(Y), .7 + r2() * .6, 100 + Math.floor(r2() * 50));
    else if (k < .85) g += wattle(f(X), f(Y), .7 + r2() * .4, 3 + Math.floor(r2() * 20));
  }
  // the creek comes out of a thicket at the old west edge
  for (const [X, Y, s, seed] of [[-1335, 296, 1.15, 121], [-1300, 352, 1, 133], [-1372, 340, .9, 140], [-1262, 372, .8, 117]]) g += bush(X, Y, s, seed);
  return g;
}

/* ================= placing an attraction ================= */
const ART = { replay: RENDERED.replay, custom: playgroundArt, sandbox: sandboxArt, mini: RENDERED.mini, editor: RENDERED.editor, library: RENDERED.library, research: RENDERED.research, pubs: RENDERED.pubs };
function place(id, [x, y, s, v, signOffset, signDx = 0]) {
  const o = ATT[id], a = ART[id](o, v);
  const [rx, ry, cy] = a.foot;
  const g = `<g class="att" data-opt="${id}" tabindex="0" role="link" aria-label="${o.name}" transform="translate(${x} ${y}) scale(${s})">
    <ellipse class="halo" cx="0" cy="${cy}" rx="${rx + 15}" ry="${ry + 12}" fill="none" stroke="${o.c}" stroke-width="${f(10 / s)}"/>
    ${a.pad}<g class="lift">${a.body}</g></g>`;
  const signY = y + signOffset;
  const lab = `<g transform="translate(${f(x + signDx)} ${f(signY)})"><g class="lab" data-opt="${id}" style="--c:${o.c}">
    <g class="sign"></g><text y="-13" text-anchor="middle" font-size="20" filter="url(#routed)">${o.name}</text></g></g>`;
  return { g, lab, signY, box: [x - rx * s, y - 340 * s, x + rx * s, y + ry * s] };
}

/* ================= a whole park ================= */
function scene(cf) {
  LAWN_TOP = cf.lawnTop || LAWN0;
  {                                                         // the lawn's top edge runs on level to the world's edges (the hedge is mirrored there too)
    const a = LAWN_TOP[0], z = LAWN_TOP[LAWN_TOP.length - 1];
    if (a[0] > WORLD[0] - 400) LAWN_TOP = [[WORLD[0] - 1500, a[1]], [WORLD[0] - 1000, a[1]], [WORLD[0] - 400, a[1]], ...LAWN_TOP];
    if (z[0] < WORLD[2] + 400) LAWN_TOP = [...LAWN_TOP, [WORLD[2] + 400, z[1]], [WORLD[2] + 1000, z[1]]];
  }
  const placed = Object.entries(cf.att).map(([id, p]) => ({ id, y: p[1], ...place(id, p) }));
  const out = outskirts();
  const items = [];                                         // everything that stands up, drawn back to front by its ground line
  for (const p of placed) items.push([p.y, p.g]);
  for (const planting of cf.bushes || []) items.push([planting[1], bush(...planting)]);
  for (const w of cf.wattles || []) items.push([w[1], wattle(...w)]);
  for (const [y, s] of cf.stand || []) items.push([y, s]);
  // The signs ground at the feet of their posts, independently of the attraction footprint.
  for (const p of placed) items.push([p.signY + 22, p.lab]);
  if (cf.entrance !== false) {
    items.push([1017, `<g transform="translate(${cf.entrance || 0} 0)">${entrance()}</g>`]);
  }
  items.sort((a, b) => a[0] - b[0]);
  return defs() + `
  <g class="intro">
  <g id="park-rest" class="loading">
  ${mossbankWater()}
  ${PLAYGROUND_EQUIP_SHADOWS}
  ${(cf.flat || []).join('')}
  ${(cf.bridges || []).map((b) => bridge(...b)).join('')}${weatheredJetty()}
  <g id="emuloop"></g>
  <defs><radialGradient id="flight-shadow-tone"><stop stop-color="#26381c" stop-opacity=".18"/><stop offset="1" stop-color="#26381c" stop-opacity="0"/></radialGradient></defs><g id="bird-flight-shadows" aria-hidden="true" pointer-events="none"></g><g id="bird-flight-canopy" aria-hidden="true" pointer-events="none"></g>
  ${out}
  ${items.map(([depth, art]) => `<g data-walk-depth="${depth}">${art}</g>`).join('')}
  ${(cf.over || []).join('')}
  <g class="deco">${cf.emus ? walkers(cf.emus) : ''}${(cf.moving || []).join('')}${clouds()}</g>
  <g id="bird-flight-open" aria-hidden="true" pointer-events="none"></g>
  ${hereDot(cf.here0 || [1106, 978])}
  </g>
  </g>`;
}
/* The big ground pictures in smaller copies (assets/ground/<name>@<ppu>.webp, scripts/park_render/ground_tiers.py) while the park
   cannot be zoomed (portrait: the map is a banner above the list): the smallest copy with at least as many pixels per map unit as
   the window shows (window width / 1920 x pixel ratio). Wherever the park can be zoomed it uses the full pictures, as before; a
   window that turns from portrait to landscape (or grows) gets the sharper copy, decoded first, then swapped in (fit()). */
// the hedge's zoom strips (hedgeSharp, below): where they lie, their size in map units, their resolution
const HEDGE_HD = { x: -1303, y: -60, w: 4506, h: 420, tile: 500, cols: 10, ppu: 3, v: 1 };
const GROUND = {                      // name: [full picture, its width in map units, in pixels]
  outback: ['/assets/park-outback-bare.webp?v=1', 4720, 6608],
  meadow: ['/assets/park-clover-meadow.webp?v=hd1', 4500, 5625],
  hedge: [HEDGE_SRC, 4506, 6759],
  creek: [CREEK_SRC, 1966, 6587],
  paths: ['/assets/park-oat-hardpack-entrance.webp?v=towerpath1', 1820, 3003],
};
const GROUND_TIERS = [0.5, 0.75, 1, 1.5, 2];
const groundNeed = () => (BIG_WORLD || innerWidth >= innerHeight * .9) ? Infinity : innerWidth / 1920 * (window.devicePixelRatio || 1);   // (the portrait test and scale of fit())
function groundSrc(name, need = groundNeed()) {
  const [src, units, px] = GROUND[name], t = GROUND_TIERS.find((v) => v >= need && v < px / units);
  return t ? `/assets/ground/${name}@${t}.webp?v=${name === 'paths' ? 'towerpath1' : 2}` : src;
}
function sharpenGround() {
  for (const name of Object.keys(GROUND)) {
    const els = [...document.querySelectorAll(`#map-ground [data-ground="${name}"]`)], want = groundSrc(name);
    if (!els.length || els[0].getAttribute('href') === want) continue;
    const ppu = (h) => { const m = h.match(/@([\d.]+)\.webp/); return m ? +m[1] : Infinity; };
    if (ppu(want) <= ppu(els[0].getAttribute('href'))) continue;                       // never a softer copy (a narrower window keeps what it has)
    const im = new Image(); im.src = want;
    im.decode().catch(() => {}).then(() => els.forEach((e) => e.setAttribute('href', want)));
  }
}

/* The park's ground: a second SVG under #map (the same box and view box), with everything that lies under all that moves and
   hardly changes itself: the outback, the meadow and the hedge (the ridge flights between them), then, shown with #park-rest, the
   creek, the paths, the playground's worn earth and shadows and the entrance courtyard. #map lies above it in a layer of its own
   (landing.css), so what moves there is painted again without these large pictures under it. Their order is the old one; the
   paths, the playground grounds and the courtyard used to come after the creek's current and bank plants (now in #map), which they
   do not touch, and the courtyard after the seesaw's shadow, which it does not touch either. */
function groundScene(cf) {
  return `<g class="intro">
  <rect x="${WORLD[0] - 200}" y="${WORLD[1] - 200}" width="${WORLD[2] - WORLD[0] + 400}" height="${WORLD[3] - WORLD[1] + 400}" fill="#CA894D"/>
  ${MIRRORS([-1400, -640, 3320, 365], 'wen').map((t, i) => `<image${i ? '' : ' id="park-outback"'} data-ground="outback" href="${groundSrc('outback')}" x="-1400" y="-640" width="4720" height="1005" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"${t}/>`).join('')}
  <g pointer-events="none" aria-hidden="true">${outbackPlants()}</g>
  ${lawn()}
  <g id="park-rest-ground" class="loading">
  ${(cf.ground || []).join('')}
  ${mossbankCreek(groundSrc('creek'))}
  <image id="park-oat-hardpack" data-ground="paths" href="${groundSrc('paths')}" x="112" y="298" width="1820" height="932" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>
  ${PLAYGROUND_GROUND}${PLAYGROUND_EQUIP_GROUND}${PLAYGROUND_NET_GROUND}
  ${cf.entrance === false ? '' : '<image href="/assets/park-entrance-emu-courtyard.webp" x="680" y="924" width="560" height="185" pointer-events="none" aria-hidden="true"/>'}
  </g>
  </g>`;
}
function hereDot([x, y]) {
  return `<g id="here" transform="translate(${x} ${y})"><circle class="pulse" r="11" fill="none" stroke="#E2453B" stroke-width="3"/><circle r="9" fill="#E2453B" stroke="#fff" stroke-width="3"/><circle r="11" fill="none" stroke="${INK}" stroke-width="1.6"/>
    <text class="here-label" x="18" y="5" font-size="16" font-weight="700" fill="#C2311F" stroke="#FFF7E6" stroke-width="4" stroke-opacity=".8" stroke-linejoin="round" paint-order="stroke" style="font-family:'Land Text',sans-serif">You are here</text></g>`;
}


/* ================= the park: the Grand Loop ================= */
// The loop holds the Adventure Playground and the Reconstruction; every other attraction stands outside it at the end of its own short path. The emu family walks round the loop,
// so no sign stands on it. Uluṟu sits beyond the hedge, and Mossbank Creek feeds the pond in the bottom left corner.
const LOOP = [[1466, 630], [1405, 758], [1236, 850], [960, 884], [764, 852], [598, 750], [538, 618], [604, 490], [770, 402], [1000, 366], [1228, 396], [1400, 494]];
const LOOP_D = 'M' + smooth(LOOP, true).slice(1);
const PARK = {
  lawnTop: [[-1300, 250], [-800, 236], [-200, 230], [160, 254], [380, 264], [600, 244], [780, 206], [960, 176], [1320, 182], [1620, 196], [1920, 216], [2400, 236], [3200, 250]],
  // The centre lines of the painted paths.
  paths: [
    [LOOP_D, 32],
    ['M960 1180V884', 47],                                               // from the gate
    ['M674 442C632 398 582 366 528 346', 24],                            // Observation Tower (from the loop's north-west bend to the east side of its rock, by the sign's right end)
    ['M538 618C476 641 384 677 311 688', 24],                            // Arcade
    ['M756 848C714 869 644 877 586 910', 24],                            // Publications
    ['M1400 494C1500 460 1600 420 1700 406', 24],                        // Research Institute
    ['M1466 630C1570 646 1670 670 1760 678', 22],                        // Science Library
    ['M1405 758C1450 840 1510 920 1566 964', 24],                        // Drawing Board
  ],
  // id: [x, y (ground line), scale, variant, sign offset from the ground line, optional sign x offset]
  att: {
    custom: [752, 618, 1, null, 47, -30],           // the slide tower in the ring's south-west; its sign right in front, centred under the slide and its tower
    sandbox: [1262, 616, 1, null, 68],               // the sandbox with the castle; its sign right in front of the frame's tip, a little over it (as close as the other signs)
    replay: [440, 352, .8, 1, 38, -7],                 // on its rock, nearer the hedge; the sign stands on the front of the rock, centred under the tower (6th value: the sign's x offset)
    mini: [311, 683, .84, null, 37],
    pubs: [586, 908, .92, null, 34],
    research: [1700, 400, .98, null, 35, -17],      // (the sign centred under the main building, not the weather station and the dish)
    library: [1760, 680, 1, null, 34],
    editor: [1566, 964, .74, null, 39, -5],         // (the sign centred under the house, not the pencil)
  },
  bushes: PARK_BUSHES,
  stand: [...companionPlantings(), ...PROPS.stand, ...FENCE.stand, PLAYGROUND_GUM_STAND, PLAYGROUND_SWING_STAND, ...PLAYGROUND_EQUIP_STAND, PLAYGROUND_NET_STAND],   // ...and the log palisade round the playground             // the props that stand (benches, logs, picnic tables, beds) are depth-sorted with the plantings
  wattles: [[1310, 488, .7, 8], [1820, 760, .7, 13], [430, 560, .66, 14]],   // (none inside the playground's ring)
  flat: PROPS.flat,                                               // the picnic rugs, on the lawn
  here0: [1319, 1036],
};

map = document.getElementById('map');
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
map.innerHTML = scene(PARK);
map.insertAdjacentHTML('beforebegin', `<svg id="map-ground" width="1920" height="1080" viewBox="0 0 1920 1080" aria-hidden="true">${groundScene(PARK)}</svg>`);
/* loading: the ground (outback, meadow, hedge) shows as soon as it comes; the creek, the paths and every attraction are held back
   and shown together once all their pictures are decoded (and the emu family is painted), at most after 12 s */
const parkRest = map.querySelector('#park-rest'), parkRestGround = document.getElementById('park-rest-ground');
let emuReady = null;
const pictureReady = (h) => new Promise((ok) => { const im = new Image(); im.onload = im.onerror = () => ok(); im.src = h; if (im.decode) im.decode().then(ok, ok); });
queueMicrotask(() => Promise.race([
  Promise.all([...new Set([...parkRest.querySelectorAll('image'), ...parkRestGround.querySelectorAll('image')].map((i) => i.getAttribute('href')).filter(Boolean))].map(pictureReady)
    .concat(document.fonts ? document.fonts.ready : [], emuReady || [])),
  new Promise((ok) => setTimeout(ok, 12000)),
]).then(() => { parkRest.classList.remove('loading'); parkRestGround.classList.remove('loading'); setTimeout(meadowPrefetch, 1500); }));

/* the attractions that are not open yet (in progress, or no page yet): their sign is wrapped in hazard tape, the building and sign
   link nowhere and do not light up; hovering either says "Under construction". The production site adds its own list
   (window.ARK_COMING_SOON, scripts/deploy_pages.py) */
const NOT_BUILT = ['custom', 'sandbox', 'research', 'pubs', 'editor'];
const off = (id) => NOT_BUILT.includes(id) || (window.ARK_COMING_SOON || []).includes(id);

/* hover lights the building and its sign; one click on either opens the attraction. The Observation Tower first asks for the BGA table (a small field by its sign). */
function setOn(id, on) { map.querySelectorAll(`[data-opt="${id}"]`).forEach((e) => e.classList.toggle('on', on)); }
const field = document.getElementById('tablefield'), fieldIn = document.getElementById('tfi'), fieldMsg = document.getElementById('tfmsg');
function signAt(id) { const l = map.querySelector(`.lab[data-opt="${id}"]`); return l ? l.parentNode.transform.baseVal.consolidate().matrix : null; }
function openField() {
  const m = signAt('replay'); if (!m) return;
  field.style.left = m.e + 'px'; field.style.top = (m.f + 26) + 'px';
  field.hidden = false; setOn('replay', true); say('');
  fieldIn.focus({ preventScroll: true });
}
function closeField() { if (field.hidden) return; field.hidden = true; setOn('replay', false); }
function go(id) {
  if (id === 'replay') { field.hidden ? openField() : closeField(); return; }
  location.href = ATT[id].href;
}
const closedT = {};
map.querySelectorAll('[data-opt]').forEach((e) => {
  const id = e.dataset.opt;
  if (off(id)) {                                            // closed: no link, no hand; hovering lights its ring (dashed) and pins the "Under Construction" notice to its sign
    e.classList.add('closed'); e.removeAttribute('role'); e.setAttribute('tabindex', '-1'); e.setAttribute('aria-hidden', 'true');
    e.addEventListener('pointerenter', (ev) => { if (ev.pointerType === 'mouse') setOn(id, true); });
    e.addEventListener('pointerleave', (ev) => { if (ev.pointerType === 'mouse') setOn(id, false); });
    e.addEventListener('click', (ev) => { ev.stopPropagation(); if (ev.pointerType === 'mouse') return; clearTimeout(closedT[id]); setOn(id, true); closedT[id] = setTimeout(() => setOn(id, false), 1800); });   // (a tap shows it for a moment)
    return;
  }
  if (e.classList.contains('att')) { e.setAttribute('tabindex', '0'); e.setAttribute('role', 'link'); e.setAttribute('aria-label', ATT[id].name); }   // the building is the one tab stop; its sign is for the mouse
  else { e.setAttribute('tabindex', '-1'); e.setAttribute('aria-hidden', 'true'); }   // (Chrome makes an SVG element with focus listeners a tab stop of its own: keep the sign out)
  e.addEventListener('pointerenter', () => setOn(id, true));
  e.addEventListener('pointerleave', () => { if (id !== 'replay' || field.hidden) setOn(id, false); });
  e.addEventListener('focus', () => setOn(id, true));
  e.addEventListener('blur', () => { if (id !== 'replay' || field.hidden) setOn(id, false); });
  e.addEventListener('click', (ev) => { ev.stopPropagation(); go(id); });
  e.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); go(id); } });
});
field.addEventListener('click', (e) => e.stopPropagation());
document.addEventListener('click', (e) => { if (!e.target.closest('#acctdlg, #acctbar')) closeField(); });
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || document.querySelector('#acctdlg[open]') || field.hidden) return;
  const inside = field.contains(document.activeElement);
  closeField();
  if (inside) map.querySelector('.att[data-opt="replay"]').focus({ preventScroll: true });   // back to the tower, not to the page's start
});
function say(text, kind) { fieldMsg.textContent = text; fieldMsg.className = 'tk-msg ' + (kind || ''); fieldMsg.hidden = !text; }
document.getElementById('tff').addEventListener('submit', async (e) => {
  e.preventDefault();
  const btn = document.getElementById('tfgo');
  btn.disabled = true; say('Checking the table…', 'loading');
  try {
    const res = await fetch('/api/lookup?q=' + encodeURIComponent(fieldIn.value));
    const body = await res.json();
    if (body.status === 'ready') { say('Table found, opening the replay…', 'loading'); location.href = body.next; }
    else if (body.status === 'needs_log') {
      say('This table is indexed but its log has not been collected yet. Taking you to the page that shows how to open it with our browser extension…', 'ok');
      setTimeout(() => { location.href = body.next; }, 1200);
    } else say(body.message || 'Something went wrong.', 'error');
  } catch (err) { say('Could not reach the server, try again.', 'error'); }
  finally { btn.disabled = false; }
});

/* the emu family walks round the loop, always the same way, and faces where it goes */
function emuLoop() {
  const host = map.querySelector('#emuloop'); if (!host) return;
  const ns = 'http://www.w3.org/2000/svg', path = document.createElementNS(ns, 'path');
  path.setAttribute('d', LOOP_D); path.setAttribute('fill', 'none'); host.appendChild(path);
  const len = path.getTotalLength();
  const fam = [[`<g transform="scale(.82)">${emuAdult(.9, 0)}</g>`, 0, 26], [`<g transform="scale(.82)">${emuChick(.5, 0)}</g>`, 74, 12], [`<g transform="scale(.76)">${emuChick(.5, -.2)}</g>`, 124, 12]];
  const els = fam.map(([inner, off0, sh]) => { const g = document.createElementNS(ns, 'g'); g.innerHTML = `<ellipse rx="${sh}" ry="${f(sh / 4.5)}" fill="#2B3A1C" opacity=".22"/><g class="face">${inner}</g>`; host.appendChild(g); return [g, g.querySelector('.face'), off0]; });
  const speed = 34; let t = len * .62, last = performance.now();
  const step = (now) => {
    t += speed * Math.min(.1, (now - last) / 1000); last = now;
    for (const [g, face, off0] of els) {
      const L = ((t - off0) % len + len) % len, p = path.getPointAtLength(L), q = path.getPointAtLength((L + 3) % len);
      g.setAttribute('transform', `translate(${f(p.x)} ${f(p.y)})`);
      face.setAttribute('transform', q.x < p.x ? 'scale(-1 1)' : '');
    }
    if (!still) requestAnimationFrame(step);
  };
  step(performance.now());
}

/* you are here: the red dot follows the pointer along the paths, the water, the gate plaza */
function followHere() {
  const el = map.querySelector('#here'), label = el.querySelector('.here-label');
  const ns = 'http://www.w3.org/2000/svg', g = document.createElementNS(ns, 'g'), pts = [];
  g.setAttribute('visibility', 'hidden'); map.appendChild(g);
  for (const d of [...PARK.paths.map((p) => p[0]), MOSSBANK_CHANNEL]) {
    const p = document.createElementNS(ns, 'path'); p.setAttribute('d', d); g.appendChild(p);
    for (let l = 0, n = p.getTotalLength(); l <= n; l += 6) { const q = p.getPointAtLength(l); if (q.x > -900 && q.x < 2800 && q.y > -200 && q.y < 1500) pts.push([q.x, q.y]); }
  }
  g.remove();
  const area = (cx, cy, rx, ry, step) => { for (let y = cy - ry; y <= cy + ry; y += step) for (let x = cx - rx; x <= cx + rx; x += step) if (((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1) pts.push([x, y]); };
  const [cx, cy, rx, ry] = MOSSBANK_BASIN;
  area(cx, cy, rx * .8, ry * .75, 10);
  area(960, 1086, 250, 112, 10);                                       // gate plaza
  let c = PARK.here0.slice(), goal = c.slice(), raf = 0, left = false;
  let on = parkSetting('here', true);                                  // the setting "You are here" (park-sound.js settings panel)
  const show = () => { el.style.display = on ? '' : 'none'; };
  show();
  addEventListener('parksetting', (e) => { if (e.detail.id !== 'here') return; on = !!e.detail.value; show(); });
  const draw = () => { el.setAttribute('transform', `translate(${f(c[0])} ${f(c[1])})`); const flip = c[0] > 1740; if (flip !== left) { left = flip; label.setAttribute('x', flip ? -18 : 18); label.setAttribute('text-anchor', flip ? 'end' : 'start'); } };
  const step = () => { const dx = goal[0] - c[0], dy = goal[1] - c[1]; if (still || Math.hypot(dx, dy) < .5) { c = goal.slice(); draw(); raf = 0; return; } c[0] += dx * .22; c[1] += dy * .22; draw(); raf = requestAnimationFrame(step); };
  addEventListener('pointermove', (e) => {
    if (!on) return;
    if (document.body.classList.contains('portrait') && e.target.closest && !e.target.closest('#map')) return;
    const m = map.getScreenCTM(); if (!m) return;
    const q = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
    let best = goal, bd = Infinity;
    for (const p of pts) { const d = (p[0] - q.x) ** 2 + (p[1] - q.y) ** 2; if (d < bd) { bd = d; best = p; } }
    goal = best; if (!raf) raf = requestAnimationFrame(step);
  }, { passive: true });
}

/* the signs fit their text */
// each board is painted in its attraction's colour (Reconstruction's yellow a little darker, so the cream letters read)
const SIGN_COL = { sandbox: '#C2841A' };
// a closed attraction's sign: thick black and yellow hazard tape wound once round the board, from its bottom left corner to its top
// right (so it crosses only the board's ends), round both ends and on behind. We see the sign a little from the left and from
// above, so the board's right end face shows (its back edge 1.9 right, 2.4 up) and the tape runs onto it in shade; the left end
// is hidden behind the front. The tape lies flat on the wood (a tight shadow) and has a soft glossy wave along its lower half.
// P: the board's outline (its clip path, signShape), w: its width.
function hazardTape(w, id, P) {
  const f2 = (n) => +(+n).toFixed(2), x0 = -w / 2, y0 = SGY - SGH / 2, H = 20;
  const slope = Math.atan(Math.max(SGH - H - 3, 1.5) / w), deg = -slope * 180 / Math.PI, L = w / Math.cos(slope) + 12, cy = SGY + .5;
  const tape = `<g transform="translate(0 ${f2(cy)}) rotate(${f2(deg)})"><rect x="${f2(-L / 2)}" y="${-H / 2}" width="${f2(L)}" height="${H}" fill="url(#uc-haz)"/>
    <path d="M${f2(-L / 2)} ${f2(H * .05)}C${f2(-L / 4)} ${f2(-H * .12)} ${f2(-L / 8)} ${f2(H * .28)} ${f2(L / 8)} ${f2(H * .12)}S${f2(L * .38)} ${f2(-H * .1)} ${f2(L / 2)} ${f2(H * .06)}V${H / 2}H${f2(-L / 2)}Z" fill="#FFF" opacity=".2"/>
    <rect x="${f2(-L / 2)}" y="${-H / 2}" width="${f2(L)}" height="1.1" fill="#FFF" opacity=".25"/><rect x="${f2(-L / 2)}" y="${H / 2 - 1.2}" width="${f2(L)}" height="1.2" fill="#000" opacity=".25"/></g>`;
  // the tape crinkles a little where it is pulled round each end
  let crinkle = '';
  for (const sx of [-1, 1]) { const ex = sx * w / 2, ey = cy + Math.tan(deg * Math.PI / 180) * ex;
    for (let i = 0; i < 4; i++) { const yy = ey - H / 2 + H * (i + .7) / 4.4, len = 4 + (i % 2) * 2.5;
      crinkle += `<path d="M${f2(ex - sx * 1.2)} ${f2(yy)}l${f2(-sx * len)} ${f2(-.6 + i * .35)}" stroke="#6B5000" stroke-width=".55" opacity=".35"/><path d="M${f2(ex - sx * 1.2)} ${f2(yy + .6)}l${f2(-sx * len * .8)} ${f2(-.4 + i * .3)}" stroke="#FFF7C8" stroke-width=".4" opacity=".35"/>`; } }
  // the right end face, the tape running round it (in shade, its stripes darker)
  const ex = w / 2 - .3, ey = cy + Math.tan(deg * Math.PI / 180) * ex, hh = H / Math.cos(slope), dx = 1.9, dy = -2.4;
  const quad = (ya, yb) => `M${f2(ex)} ${f2(ya)}L${f2(ex + dx)} ${f2(ya + dy)}L${f2(ex + dx)} ${f2(yb + dy)}L${f2(ex)} ${f2(yb)}Z`;
  const endFace = `<path d="${quad(y0 + 2, y0 + SGH - 1.5)}" fill="#3E2614" stroke="#24160B" stroke-width=".5"/><path d="${quad(ey - hh / 2, ey + hh / 2)}" fill="#C99C12" stroke="#5A4200" stroke-width=".35"/>`
    + [0, 1, 2].map((i) => `<path d="${quad(ey - hh / 2 + hh * (i * 2 + .3) / 6, ey - hh / 2 + hh * (i * 2 + 1.3) / 6)}" fill="#1E1A14" opacity=".75"/>`).join('');
  return `${endFace}<clipPath id="tape-${id}"><path d="${P}"/></clipPath><g filter="url(#tape-lie)"><g clip-path="url(#tape-${id})">${tape}${crinkle}</g></g>`;
}
// a closed attraction's sign, on hover: a cream paper notice pinned to the middle of the board over the tape, a little askew, its
// bottom right corner dog-eared, a thin stripe of the attraction's colour along its top, "Under Construction" in dark ink in the
// sign lettering, the pin in the attraction's darker colour (shown by .lab.on, landing.css)
function closedNotice(id) {
  const o = ATT[id], pw = 158, ph = 30;
  return `<g class="notice" transform="translate(0 ${SGY + 2}) rotate(-3)"><rect x="${-pw / 2 + 1.5}" y="${-ph / 2 + 2.2}" width="${pw}" height="${ph}" fill="#120C06" opacity=".4" filter="url(#sgsoft1)"/>
    <path d="M${-pw / 2} ${-ph / 2}H${pw / 2}V${ph / 2 - 3}L${pw / 2 - 5} ${ph / 2}H${-pw / 2}Z" fill="#FBF3DE"/><path d="M${pw / 2} ${ph / 2 - 3}L${pw / 2 - 5} ${ph / 2 - 3}L${pw / 2 - 5} ${ph / 2}Z" fill="#D9CDAF"/>
    <path d="M${-pw / 2} ${-ph / 2}H${pw / 2}V${ph / 2 - 3}L${pw / 2 - 5} ${ph / 2}H${-pw / 2}Z" fill="none" stroke="#8A7A5C" stroke-width=".5"/>
    <rect x="${-pw / 2 + 4}" y="${-ph / 2 + 4}" width="${pw - 8}" height="2.4" fill="${o.c}"/>
    <text y="${ph / 2 - 7.5}" text-anchor="middle" font-size="14">Under Construction</text>
    <circle cx="0" cy="${-ph / 2 + 1}" r="2.3" fill="${o.d}"/><circle cx="-.6" cy="${-ph / 2 + .4}" r=".9" fill="#fff" opacity=".6"/></g>`;
}
function fitLabels() {
  map.querySelectorAll('.lab').forEach((g, i) => {
    const id = g.dataset.opt, w = g.querySelector('text').getComputedTextLength() + 30;
    g.querySelector('.sign').innerHTML = signShape(w, id, SIGN_COL[id] || ATT[id].c, i * 7 + 3);
    let t = g.querySelector('.tape');
    if (!off(id)) { if (t) t.remove(); return; }
    if (!t) { t = document.createElementNS('http://www.w3.org/2000/svg', 'g'); t.setAttribute('class', 'tape'); g.appendChild(t); }   // (over the name)
    const cp = g.querySelector(`#sgc-${id} path`); t.innerHTML = hazardTape(w, id, cp ? cp.getAttribute('d') : '') + closedNotice(id);
    const att = map.querySelector(`.att[data-opt="${id}"]`), sc = att ? att.transform.baseVal.consolidate().matrix.a : 1;
    if (att) att.querySelector('.halo').style.strokeDasharray = `${(14 / sc).toFixed(1)} ${(8 / sc).toFixed(1)}`;   // the closed attraction's ring is dashed, like a site boundary (14 / 8 on screen)
  });
}
fitLabels(); if (document.fonts) document.fonts.ready.then(fitLabels);

emuReady = paintEmuFamily(map.querySelector('#emuloop'), LOOP_D, still).catch(error => {
  console.warn('Could not load the painted emu family.', error);
  emuLoop();
});
// the pond birds: the rigged 3D pelican and mallards (js/park-pond-birds.js, three.js loaded only here; without WebGL
// the pond has no birds)
// the playground's roundabout, seesaw, tyre swing and spring riders move (js/park-playground-motion.js)
import('./park-playground-motion.js?v=riders3').then((m) => m.startPlaygroundMotion({ map, still })).catch(() => {});
import('./park-pond-birds.js?v=pond8').then((m) => m.startPondBirds({ map, channel: MOSSBANK_CHANNEL, still }))
  .catch((error) => console.warn('Could not start the 3D pond birds.', error));
followHere();

document.getElementById('compass').innerHTML = compass();
// an easter egg: a click spins the compass rose a few turns, it wobbles and settles on north again
const rose = document.querySelector('#compass .rose');
rose.addEventListener('click', () => {
  if (still) return;
  const turns = (2 + Math.floor(Math.random() * 3)) * 360 * (Math.random() < .5 ? -1 : 1);
  rose.getAnimations().forEach((a) => a.cancel());
  rose.animate([{ transform: 'rotate(0deg)' }, { transform: `rotate(${turns + Math.sign(turns) * 24}deg)`, offset: .72 }, { transform: `rotate(${turns - Math.sign(turns) * 10}deg)`, offset: .86 }, { transform: `rotate(${turns}deg)` }],
    { duration: 2200, easing: 'cubic-bezier(.2,.7,.3,1)' });
});

/* ================= narrow screens: the attractions as a list under the map ================= */
document.getElementById('plist').innerHTML = `<div class="brand"><img src="/brand/logo.svg" alt=""><div><h1>Park Nova</h1><p>Maintained by the United Emu Friends Association</p></div></div>`
  + `<form class="tk-form" id="pform"><input id="pq" type="text" placeholder="BGA table id or url" aria-label="BGA table id or url" autocomplete="off" required><button class="btn" type="submit" style="--c:${ATT.replay.c}">Open replay</button></form>`
  + OPTS.filter((o) => o.id !== 'replay').map((o) => `<a class="row" href="${off(o.id) ? '#' : o.href}" style="--c:${o.c}">${badge(o)}<span><b>${o.name}</b><small>${off(o.id) ? 'Under construction' : o.short}</small></span></a>`).join('');
document.getElementById('pform').addEventListener('submit', async (e) => {
  e.preventDefault();
  try { const body = await (await fetch('/api/lookup?q=' + encodeURIComponent(document.getElementById('pq').value))).json(); if (body.next) location.href = body.next; else alertRow(body.message || 'Something went wrong.'); } catch (err) { alertRow('Could not reach the server, try again.'); }
});
function alertRow(t) { let p = document.getElementById('pmsg'); if (!p) { p = document.createElement('p'); p.id = 'pmsg'; p.className = 'tk-msg error'; document.getElementById('pform').after(p); } p.textContent = t; }

/* ================= the account widget (account.js) goes into the top right corner ================= */
const acctSlot = document.querySelector('.account');
const labelBar = (b) => { const btn = b.querySelector('button:not(.linkbtn)'); if (btn && !btn.title) { btn.title = btn.textContent; btn.setAttribute('aria-label', btn.textContent); } };   // (the ticket shows no text)
const grabBar = () => { const b = document.getElementById('acctbar'); if (!b) return false; if (b.parentNode !== acctSlot) { acctSlot.append(b); new MutationObserver(() => labelBar(b)).observe(b, { childList: true }); } labelBar(b); return true; };
if (!grabBar()) { const mo = new MutationObserver(() => { if (grabBar()) mo.disconnect(); }); mo.observe(document.body, { childList: true }); }

/* paper grain */
(() => { try { const c = document.createElement('canvas'); c.width = c.height = 220; const x = c.getContext('2d'), im = x.createImageData(220, 220); for (let i = 0; i < im.data.length; i += 4) { const v = 200 + Math.random() * 55; im.data[i] = v; im.data[i + 1] = v * .97; im.data[i + 2] = v * .9; im.data[i + 3] = 255; } x.putImageData(im, 0, 0); document.getElementById('grain').style.backgroundImage = `url(${c.toDataURL()})`; } catch (e) { /* no canvas */ } })();

/* uniform scaling: the park is laid out at 1920 x 1080 and zoomed to the window; a wider or taller window sees more land round it (outskirts) */
const stage = document.getElementById('stage'), wrap = document.getElementById('wrap');
/* zoom: the mouse wheel or Ctrl +/- (Ctrl 0 back to 1x) zooms the park from 1x to 4x round the pointer (round the middle of the
   window for the keys); while zoomed, dragging the map looks round. The view never leaves what 1x shows. Not in portrait. */
let BASE = null, Z = 1, ZX = 0, ZY = 0;                                 // window px = Z * (the 1x view's px) + (ZX, ZY)
const ZMAX = 4;
// the smallest zoom shows the whole world (it still covers the window)
const zmin = () => BIG_WORLD ? Math.max(BASE.vw / ((WORLD[2] - WORLD[0]) * BASE.k), BASE.vh / ((WORLD[3] - WORLD[1]) * BASE.k)) : 1;
function applyZoom(smooth = false) {
  const { k, ox, oy, vw, vh } = BASE, s = k * Z;
  if (BIG_WORLD) {                                                     // the window never shows past the world's edge
    ZX = Math.min(-Z * ox - WORLD[0] * s, Math.max(vw - Z * ox - WORLD[2] * s, ZX));
    ZY = Math.min(-Z * oy - WORLD[1] * s, Math.max(vh - Z * oy - WORLD[3] * s, ZY));
  } else { ZX = Math.min(0, Math.max(vw - vw * Z, ZX)); ZY = Math.min(0, Math.max(vh - vh * Z, ZY)); }   // the view never leaves what 1x shows
  stage.style.transition = smooth && !still ? 'transform .22s ease-out' : '';
  stage.style.transform = `translate(${ZX + Z * ox}px,${ZY + Z * oy}px) scale(${k * Z})`;
  meadowSoon();
}
/* The lawn when zoomed: the same lawn painted at 3 px per map unit (the 1x picture has 1.25) in tiles of 500 x 500 map units
   (assets/meadow-hd/r<row>c<col>.webp, scripts/build_park_grass_hd.py, which also makes the 1x picture from them, so a tile fading in
   only sharpens the grass). A tile is laid on the lawn (inside its clip, #meadow-hd) once the zoom needs more than the 1x picture
   has and the tile is in view, decoded first, then faded in; back at 1x they go again (their memory with them). After the park
   has appeared, a window that can zoom fetches the tiles it can show in the background (low priority, into the browser's cache),
   one after another, so zooming in usually finds them there. */
const MEADOW_HD = { x: -1300, y: 100, tile: 500, cols: 9, rows: 4, ppu: 3, v: 1 };
const meadowURL = (r, c) => `/assets/meadow-hd/r${r}c${c}.webp?v=${MEADOW_HD.v}`;
function meadowTilesIn([x0, y0, x1, y1]) {
  const { x, y, tile, cols, rows } = MEADOW_HD, out = [];
  for (let r = Math.max(0, Math.floor((y0 - y) / tile)); r <= Math.min(rows - 1, Math.floor((y1 - y) / tile)); r++)
    for (let c = Math.max(0, Math.floor((x0 - x) / tile)); c <= Math.min(cols - 1, Math.floor((x1 - x) / tile)); c++) out.push([r, c]);
  return out;
}
let meadowT = 0;
function meadowSoon() { clearTimeout(meadowT); meadowT = setTimeout(meadowSharp, 120); }
function meadowSharp() {
  const host = document.getElementById('meadow-hd');
  if (!host || !BASE) return;
  const { k, ox, oy, vw, vh } = BASE, s = k * Z, need = s * (window.devicePixelRatio || 1);
  const left = -(ZX + Z * ox) / s, top = -(ZY + Z * oy) / s, [bx0, by0, bx1, by1] = PG_GROUND.box;
  playgroundSharp(Z !== 1 && need > 2 * 1.15 && bx1 > left && bx0 < left + vw / s && by1 > top && by0 < top + vh / s);
  hedgeSharp(Z !== 1 && need > HEDGE_HD.ppu / 2 * 1.15, [left - 40, top - 40, left + vw / s + 40, top + vh / s + 40]);
  if (Z === 1 || need <= 1.25 * 1.15) { host.replaceChildren(); return; }        // the 1x picture is sharp enough
  for (const [r, c] of meadowTilesIn([left - 40, top - 40, left + vw / s + 40, top + vh / s + 40])) {
    const id = `mhd-${r}-${c}`;
    if (host.querySelector('#' + id)) continue;
    const el = document.createElementNS('http://www.w3.org/2000/svg', 'image'), url = meadowURL(r, c);
    el.id = id; el.setAttribute('x', MEADOW_HD.x + c * MEADOW_HD.tile); el.setAttribute('y', MEADOW_HD.y + r * MEADOW_HD.tile);
    el.setAttribute('width', MEADOW_HD.tile); el.setAttribute('height', MEADOW_HD.tile); el.setAttribute('preserveAspectRatio', 'none');
    el.style.opacity = 0; if (!still) el.style.transition = 'opacity .35s ease-out';
    host.appendChild(el);
    const im = new Image(); im.src = url;
    im.decode().catch(() => {}).then(() => { if (!el.isConnected) return; el.setAttribute('href', url); requestAnimationFrame(() => { el.style.opacity = 1; }); });
  }
}
/* The hedge when zoomed: the same hedge at 3 px per map unit (the 1x picture has 1.5) in strips of 500 map units
   (assets/hedge-hd/c<col>.webp, scripts/park_render/hedge/hedge_2x.py: an AI upscale corrected until it scales back down to the 1x
   picture, so a strip only sharpens it). Like the lawn's tiles: a strip is laid over the hedge once the zoom needs more than the 1x
   picture has and the strip is in view, decoded first; the 1x picture is masked out under it (#hedge-lo-mask: two copies of the
   soft top edge on top of each other would look denser); back at 1x the strips go again (their memory with them). Only the hedge
   itself, not its mirrored copies in a very wide window. */
const hedgeURL = (c) => `/assets/hedge-hd/c${c}.webp?v=${HEDGE_HD.v}`;
const hedgeTilesIn = ([x0, , x1]) => { const out = []; for (let c = Math.max(0, Math.floor((x0 - HEDGE_HD.x) / HEDGE_HD.tile)); c <= Math.min(HEDGE_HD.cols - 1, Math.floor((x1 - HEDGE_HD.x) / HEDGE_HD.tile)); c++) out.push(c); return out; };
function hedgeSharp(want, view) {
  const host = document.getElementById('hedge-hd'), mask = document.getElementById('hedge-lo-mask');
  if (!host || !mask) return;
  if (!want || view[1] > HEDGE_HD.y + HEDGE_HD.h) { host.replaceChildren(); mask.querySelectorAll('.hd').forEach((e) => e.remove()); return; }
  for (const c of hedgeTilesIn(view)) {
    if (host.querySelector(`[data-c="${c}"]`)) continue;
    const x = HEDGE_HD.x + c * HEDGE_HD.tile, w = Math.min(HEDGE_HD.tile, HEDGE_HD.x + HEDGE_HD.w - x);
    const el = document.createElementNS('http://www.w3.org/2000/svg', 'image'), url = hedgeURL(c);
    el.dataset.c = c; el.setAttribute('x', x); el.setAttribute('y', HEDGE_HD.y); el.setAttribute('width', w); el.setAttribute('height', HEDGE_HD.h);
    el.setAttribute('preserveAspectRatio', 'none'); host.appendChild(el);
    const im = new Image(); im.src = url;
    im.decode().then(() => {                                    // (a strip that fails to load leaves the 1x picture as it is)
      if (!el.isConnected) return;
      el.setAttribute('href', url);
      const r = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      r.setAttribute('class', 'hd'); r.setAttribute('x', x); r.setAttribute('y', HEDGE_HD.y); r.setAttribute('width', w); r.setAttribute('height', HEDGE_HD.h); r.setAttribute('fill', '#000');
      mask.appendChild(r);
    }, () => el.remove());
  }
}
function playgroundSharp(want) {                                                // swap the playground's ground once decoded; back at 1x the small one again
  const el = document.getElementById('pg-ground'), url = want ? PG_GROUND.hi : PG_GROUND.lo;
  if (!el || el.dataset.want === url || (!want && !el.dataset.want)) return;
  el.dataset.want = url;
  if (!want) { el.setAttribute('href', url); return; }
  const im = new Image(); im.src = url;
  im.decode().catch(() => {}).then(() => { if (el.dataset.want === url) el.setAttribute('href', url); });
}
function meadowPrefetch() {
  if (!BASE || BASE.portrait || BIG_WORLD || navigator.connection?.saveData) return;
  const list = [PG_GROUND.hi, ...meadowTilesIn(VIS).map(([r, c]) => meadowURL(r, c)), ...hedgeTilesIn(VIS).map(hedgeURL)];
  (async () => { for (const url of list) { try { const res = await fetch(url, { priority: 'low' }); await res.arrayBuffer(); } catch { return; } } })();
}
function zoomAt(nz, cx, cy, smooth) {
  if (!BASE || (!BIG_WORLD && BASE.portrait)) return;
  nz = Math.min(ZMAX, Math.max(zmin(), nz));
  if (nz === Z) return;
  ZX = cx - (cx - ZX) * nz / Z; ZY = cy - (cy - ZY) * nz / Z; Z = nz;
  applyZoom(smooth);
}
function fit() {
  const vw = innerWidth, vh = innerHeight, portrait = vw < vh * .9;
  document.body.classList.toggle('portrait', portrait);
  const k = portrait ? vw / 1920 : Math.min(vw / 1920, vh / 1080);    // the 1920 x 1080 core always whole and centred; more land round it in wider or taller windows
  const bh = !portrait ? vh : BIG_WORLD ? Math.round(Math.max(1080 * k, Math.min(vh * .58, 1080 * k * 2.2))) : 1080 * k;   // narrow screens: the map above the list (big world: a taller window into the park)
  const ox = portrait ? 0 : (vw - 1920 * k) / 2, oy = (bh - 1080 * k) / 2;
  BASE = { k, ox, oy, vw, vh: bh, portrait };
  applyZoom();
  wrap.style.setProperty('--k', k);                                    // (the name sign, account widget and compass keep to the window's edges, zoomed alike)
  wrap.style.height = portrait ? bh + 'px' : '';
  VIS = [-ox / k, -oy / k, (vw - ox) / k, (bh - oy) / k];
  sharpenGround();
}
document.body.classList.toggle('big-world', BIG_WORLD);
fit(); addEventListener('resize', fit);

// Flying birds have their own clock. Use the current camera bounds when starting a crossing.
const flightView = () => {
  if (Z === 1 && !ZX && !ZY) return VIS;
  const {k,ox,oy,vw,vh}=BASE, scale=Z*k;
  const left=-(ZX+Z*ox)/scale, top=-(ZY+Z*oy)/scale;
  return [left,top,left+vw/scale,top+vh/scale];
};
import('./park-flight-birds.js?v=flights4').then(({startParkFlights})=>startParkFlights({map,view:flightView}))
  .catch(error=>console.warn('Could not start park flights.',error));

addEventListener('wheel', (e) => {
  if (!BASE || e.target.closest('#acctdlg, .tablefield, .plist') || (BASE.portrait && (!BIG_WORLD || !e.target.closest('#wrap')))) return;
  e.preventDefault();                                                   // (Ctrl + wheel too: the park zooms, not the browser)
  const d = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
  const r = wrap.getBoundingClientRect();
  zoomAt(Z * Math.exp(-d * .0016), e.clientX - r.left, e.clientY - r.top, false);
}, { passive: false });
addEventListener('keydown', (e) => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || !BASE || (!BIG_WORLD && BASE.portrait)) return;
  const step = { '+': 1.5, '=': 1.5, '-': 1 / 1.5, '_': 1 / 1.5, '0': 0 }[e.key];
  if (step === undefined) return;
  e.preventDefault();
  if (!step) { Z = 1; ZX = ZY = 0; applyZoom(true); return; }             // Ctrl 0: back to the landing view
  zoomAt(Z * step, innerWidth / 2, innerHeight / 2, true);
});
let drag = null, dragged = false;
const touches = new Map(); let pinch = null;
wrap.addEventListener('pointerdown', (e) => {
  dragged = false;                                                      // (a drag whose end fired no click must not swallow the next click)
  if (e.button !== 0 || (!BIG_WORLD && Z === 1) || e.target.closest('.tablefield, #acctbar, #acctdlg, .account, .compass')) return;   // (old viewport: dragging only while zoomed)
  touches.set(e.pointerId, [e.clientX, e.clientY]);
  if (BIG_WORLD && touches.size === 2) {                                             // two fingers: pinch to zoom round their middle
    const [[x1, y1], [x2, y2]] = [...touches.values()];
    pinch = { d: Math.hypot(x2 - x1, y2 - y1), z: Z, mx: (x1 + x2) / 2, my: (y1 + y2) / 2 }; drag = null; dragged = true; return;
  }
  drag = { x: e.clientX, y: e.clientY, zx: ZX, zy: ZY, id: e.pointerId }; dragged = false;
});
addEventListener('pointermove', (e) => {
  if (touches.has(e.pointerId)) touches.set(e.pointerId, [e.clientX, e.clientY]);
  if (BIG_WORLD && pinch && touches.size === 2) {
    const [[x1, y1], [x2, y2]] = [...touches.values()], mx = (x1 + x2) / 2, my = (y1 + y2) / 2, r = wrap.getBoundingClientRect();
    ZX += mx - pinch.mx; ZY += my - pinch.my; pinch.mx = mx; pinch.my = my;
    zoomAt(pinch.z * Math.hypot(x2 - x1, y2 - y1) / pinch.d, mx - r.left, my - r.top, false); applyZoom(); return;
  }
  if (!drag || e.pointerId !== drag.id) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (!dragged && Math.hypot(dx, dy) < 5) return;
  if (!dragged) wrap.classList.add('dragging');
  dragged = true; ZX = drag.zx + dx; ZY = drag.zy + dy; applyZoom();
});
const lift = (e) => { touches.delete(e.pointerId); if (touches.size < 2) pinch = null; drag = null; wrap.classList.remove('dragging'); };
addEventListener('pointerup', lift);
addEventListener('pointercancel', lift);
addEventListener('click', (e) => { if (dragged) { e.stopPropagation(); e.preventDefault(); dragged = false; } }, true);   // the end of a drag opens nothing
wrap.addEventListener('dragstart', (e) => e.preventDefault());          // (a picture or selection is never dragged away by the browser: the drag pans the map)
/* arrow keys pan while zoomed in (held keys move on smoothly, about 900 px per second; Shift = twice as fast) */
const panKeys = new Set(); let panRaf = 0, panLast = 0, panShift = false;
const panBlocked = (e) => e.ctrlKey || e.metaKey || e.altKey || !BASE || Z <= 1 || (!BIG_WORLD && BASE.portrait)
  || e.target.closest?.('input, textarea, select, [contenteditable], #acctdlg, .tablefield, .plist') || document.querySelector('#acctdlg[open]');
function panStep(now) {
  const dt = Math.min(.05, (now - panLast) / 1000); panLast = now;
  const v = 900 * dt * (panShift ? 2 : 1);
  ZX += ((panKeys.has('ArrowLeft') ? 1 : 0) - (panKeys.has('ArrowRight') ? 1 : 0)) * v;
  ZY += ((panKeys.has('ArrowUp') ? 1 : 0) - (panKeys.has('ArrowDown') ? 1 : 0)) * v;
  applyZoom();
  panRaf = panKeys.size && Z > 1 ? requestAnimationFrame(panStep) : 0;
}
addEventListener('keydown', (e) => {
  if (!e.key.startsWith('Arrow') || panBlocked(e)) return;
  e.preventDefault(); panShift = e.shiftKey; panKeys.add(e.key);
  if (!panRaf) { panLast = performance.now(); panRaf = requestAnimationFrame(panStep); }
});
addEventListener('keyup', (e) => { panKeys.delete(e.key); });
addEventListener('blur', () => panKeys.clear());
/* near the window's edge the page uses smaller cursors (css/landing.css html.cur-edge) */
const edgeCursor = (e) => document.documentElement.classList.toggle('cur-edge', e.clientX < 36 || e.clientY < 36 || e.clientX > innerWidth - 36 || e.clientY > innerHeight - 36);
addEventListener('pointermove', edgeCursor, { passive: true });
document.documentElement.addEventListener('pointerleave', () => document.documentElement.classList.remove('cur-edge'));
if (still) map.pauseAnimations();
