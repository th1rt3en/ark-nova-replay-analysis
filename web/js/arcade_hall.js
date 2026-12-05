// The Arcade hall (web/arcade.html): the whole room drawn as one SVG (viewBox 0 0 1600 900) in the Science Library's manner,
// ink outlines, shaded fills, every object built from its parts, but in one-point perspective (world units cm, the camera at x -20,
// eye height 160 cm, looking down +z; the back wall at z 660). The floor is the carpet of the first arcade render, pre-warped to this
// camera (assets/arcade/floor.webp, scripts/park_render/arcade_hall/floor.py). The two machines with a game and the exit sign are
// links (<a class="spot">); the text is centred on its ink box (measure / centre below), so it waits for the fonts.
// Park Nova arcade: the hall drawn as one SVG (viewBox 0 0 1600 900), like the Science Library: ink outlines, shaded fills, every object built from its parts.
// Unlike the library it is drawn in one-point perspective: world units are cm, the camera stands at x 0, eye height 125 cm, looking down +z.
// Everything on a plane is drawn in that plane's own cm coordinates and mapped with an affine matrix (exact for planes that face the viewer).
const ASSET = {
    "card_A483": "/cards/A483.webp",
    "card_A439": "/cards/A439.webp",
    "card_A502": "/cards/A502.webp",
    "card_A413": "/cards/A413.webp",
    "card_A419": "/cards/A419.webp",
    "card_A538": "/cards/A538.webp",
    "card_A425": "/cards/A425.webp",
    "card_A494": "/cards/A494.webp",
    "card_A550": "/cards/A550.webp",
    "card_A415": "/cards/A415.webp",
    "card_A530": "/cards/A530.webp",
    "card_A455": "/cards/A455.webp",
    "card_A410": "/cards/A410.webp",
    "card_A423": "/cards/A423.webp",
    "card_S256": "/cards/S256.webp",
    "card_S254": "/cards/S254.webp",
    "card_S209": "/cards/S209.webp",
    "card_S231": "/cards/S231.webp",
    "b_Africa": "/badges/Africa.webp",
    "b_Asia": "/badges/Asia.webp",
    "b_Americas": "/badges/Americas.webp",
    "b_Australia": "/badges/Australia.webp",
    "b_Europe": "/badges/Europe.webp",
    "b_Bird": "/badges/Bird.webp",
    "b_Predator": "/badges/Predator.webp",
    "b_Primate": "/badges/Primate.webp",
    "b_Reptile": "/badges/Reptile.webp",
    "b_Herbivore": "/badges/Herbivore.webp",
    "b_SeaAnimal": "/badges/SeaAnimal.webp",
    "b_Bear": "/badges/Bear.webp",
    "floor": "/assets/arcade/floor.webp?v=20261129c"
};
const f = 1300, HZ = 325, CX = 800, EYE = 160, WZ = 660, CAMX = -20;   // (HZ 325: a thin strip of ceiling, more floor)
const F = (n) => Math.round(n * 100) / 100;
const INK = '#12081f';
let P = (x, y, z) => [CX + f * (x - CAMX) / z, HZ - f * (y - EYE) / z];   // (let: pinball() turns it for the time it draws)
const pt = (q) => `${F(q[0])} ${F(q[1])}`;
const path3 = (pts) => 'M' + pts.map((q) => pt(P(...q))).join('L') + 'Z';
const poly = (pts, fill, extra = '') => `<path d="${path3(pts)}" fill="${fill}" ${extra}/>`;
const ink = (w = 1.3, c = INK) => `stroke="${c}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
function rng(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
// plane(o, u, v, w, h): content in local units (u to the right, v down) on the 3D plane with origin o
function plane(o, u, v, w, h, content, extra = '') {
  const p0 = P(...o), p1 = P(o[0] + u[0] * w, o[1] + u[1] * w, o[2] + u[2] * w), p2 = P(o[0] + v[0] * h, o[1] + v[1] * h, o[2] + v[2] * h);
  const a = (p1[0] - p0[0]) / w, b = (p1[1] - p0[1]) / w, c = (p2[0] - p0[0]) / h, d = (p2[1] - p0[1]) / h;
  return `<g transform="matrix(${F(a * 1e4) / 1e4} ${F(b * 1e4) / 1e4} ${F(c * 1e4) / 1e4} ${F(d * 1e4) / 1e4} ${F(p0[0])} ${F(p0[1])})" ${extra}>${content}</g>`;
}
// a face parallel to the screen: left x, top y, depth z; local x right, y down (cm)
const front = (x, y, z, content, extra) => plane([x, y, z], [1, 0, 0], [0, -1, 0], 100, 100, content, extra);
// a slanted face from a top edge (y1,z1) to a bottom edge (y2,z2), between x0 and x0+w; local v runs from the top edge down, in cm along the face
function slant(x0, w, y1, z1, y2, z2, content, extra) { const L = Math.hypot(y2 - y1, z2 - z1); return plane([x0, y1, z1], [1, 0, 0], [0, (y2 - y1) / L, (z2 - z1) / L], w, L, content, extra); }
// the right (x = x1) or left side face of a machine, local u runs from front (z0) to back, v down from y top
const sideFace = (x, z0, yTop, content, extra) => plane([x, yTop, z0], [0, 0, 1], [0, -1, 0], 60, 60, content, extra);

/* ---------- light ---------- */
// neon tube on a path, in the local units of the group it sits in: wide soft glow, tight glow, the coloured tube, a pale hot core
const neon = (d, c, w = 1.2, glow = 1) => `<g class="neon"><path d="${d}" fill="none" stroke="${c}" stroke-width="${F(w * 5)}" stroke-linecap="round" stroke-linejoin="round" opacity="${F(.32 * glow)}" filter="url(#gl3)"/><path d="${d}" fill="none" stroke="${c}" stroke-width="${F(w * 2.2)}" stroke-linecap="round" stroke-linejoin="round" opacity="${F(.7 * glow)}" filter="url(#gl1)"/><path d="${d}" fill="none" stroke="${c}" stroke-width="${F(w)}" stroke-linecap="round" stroke-linejoin="round"/><path d="${d}" fill="none" stroke="#fff" stroke-width="${F(w * .38)}" stroke-linecap="round" stroke-linejoin="round" opacity=".85"/></g>`;
const neonText = (x, y, txt, size, c, fam, w = .7, anchor = 'middle', ls = 0, glow = 1) => {
  const t = (sw, extra) => `<text x="${x}" y="${y}" font-family="${fam}" font-size="${size}" text-anchor="${anchor}" letter-spacing="${ls}" fill="none" stroke="${c}" stroke-width="${sw}" stroke-linejoin="round" ${extra}>${txt}</text>`;
  return `<g class="neon">${t(F(w * 5), `opacity="${F(.3 * glow)}" filter="url(#gl3)"`)}${t(F(w * 2.2), `opacity="${F(.75 * glow)}" filter="url(#gl1)"`)}${t(w, '')}<text x="${x}" y="${y}" font-family="${fam}" font-size="${size}" text-anchor="${anchor}" letter-spacing="${ls}" fill="none" stroke="#fff" stroke-width="${F(w * .36)}" stroke-linejoin="round" opacity=".9">${txt}</text></g>`;
};
// lit text (a printed or backlit label): the letters stay sharp, a soft halo behind them
const litText = (x, y, txt, size, c, fam, anchor = 'middle', ls = 0, halo = .55, weight = '') => `<text x="${x}" y="${y}" font-family="${fam}" font-size="${size}" text-anchor="${anchor}" letter-spacing="${ls}" fill="${c}" opacity="${halo}" filter="url(#gl1)" ${weight}>${txt}</text><text x="${x}" y="${y}" font-family="${fam}" font-size="${size}" text-anchor="${anchor}" letter-spacing="${ls}" fill="${c}" ${weight}>${txt}</text>`;
const bulb = (x, y, r, c, on = 1) => `<circle cx="${x}" cy="${y}" r="${F(r * 2.6)}" fill="${c}" opacity="${F(.32 * on)}" filter="url(#gl1)"/><circle cx="${x}" cy="${y}" r="${r}" fill="${on ? c : '#4a3a5a'}" stroke="${INK}" stroke-width="${F(r * .3)}"/><circle cx="${F(x - r * .3)}" cy="${F(y - r * .3)}" r="${F(r * .38)}" fill="#fff" opacity="${on ? .9 : .3}"/>`;
const screw = (x, y, r = .55) => `<circle cx="${x}" cy="${y}" r="${r}" fill="url(#chromeR)" stroke="${INK}" stroke-width="${F(r * .35)}"/><path d="M${F(x - r * .6)} ${F(y - r * .6)}L${F(x + r * .6)} ${F(y + r * .6)}" stroke="${INK}" stroke-width="${F(r * .3)}"/>`;
const grille = (x, y, w, h, gap = 1.3, r = .42) => { let s = `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${F(Math.min(w, h) * .12)}" fill="#3a3450" stroke="${INK}" stroke-width=".5"/>`; for (let yy = y + gap; yy < y + h - gap * .5; yy += gap) for (let xx = x + gap * ((Math.round((yy - y) / gap)) % 2 ? .5 : 1); xx < x + w - gap * .5; xx += gap) s += `<circle cx="${F(xx)}" cy="${F(yy)}" r="${r}" fill="#0a0612"/>`; return s + `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${F(Math.min(w, h) * .12)}" fill="url(#hiV)" opacity=".5"/>`; };
const vents = (x, y, w, n, gap = 1.6) => { let s = ''; for (let i = 0; i < n; i++) s += `<rect x="${x}" y="${F(y + i * gap)}" width="${w}" height="${F(gap * .45)}" rx="${F(gap * .22)}" fill="#0a0612"/><rect x="${x}" y="${F(y + i * gap + gap * .45)}" width="${w}" height="${F(gap * .18)}" fill="#fff" opacity=".07"/>`; return s; };
const cardReader = (x, y, w = 9, h = 12, c = '#3ee0ff', label = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="1.2" fill="#1b1826" stroke="${INK}" stroke-width=".5"/><rect x="${x + .9}" y="${y + .9}" width="${w - 1.8}" height="${h * .42}" rx=".6" fill="#05030a"/><text x="${F(x + w / 2)}" y="${F(y + h * .32)}" font-family="AMono" font-size="${F(w * .16)}" fill="${c}" text-anchor="middle">${label}</text><circle cx="${F(x + w / 2)}" cy="${F(y + h * .72)}" r="${F(w * .22)}" fill="none" stroke="${c}" stroke-width=".45" opacity=".9"/><path d="M${F(x + w / 2 - w * .08)} ${F(y + h * .72 - w * .1)}q${F(w * .1)} ${F(w * .1)} 0 ${F(w * .2)}M${F(x + w / 2 + w * .02)} ${F(y + h * .72 - w * .15)}q${F(w * .14)} ${F(w * .15)} 0 ${F(w * .3)}" fill="none" stroke="${c}" stroke-width=".35"/><rect x="${F(x + w * .3)}" y="${F(y + h - 1.6)}" width="${F(w * .4)}" height=".6" rx=".3" fill="${c}" opacity=".9"/>`;
const coinSlot = (x, y) => `<rect x="${x}" y="${y}" width="6" height="9" rx=".8" fill="url(#chromeV)" stroke="${INK}" stroke-width=".45"/><rect x="${x + 2.6}" y="${y + 1.5}" width=".8" height="4" rx=".3" fill="#000"/><rect x="${x + 1.2}" y="${y + 6.4}" width="3.6" height="1.4" rx=".3" fill="#ff4f7a"/><rect x="${x + 1.2}" y="${y + 6.4}" width="3.6" height="1.4" rx=".3" fill="#ff4f7a" filter="url(#gl1)" opacity=".7"/>`;
// a round arcade push button seen from the front (a bezel ring and a dome)
const pushBtn = (x, y, r, c, hi = '#fff') => `<ellipse cx="${x}" cy="${F(y + r * .18)}" rx="${F(r * 1.28)}" ry="${F(r * .62)}" fill="#0b0812"/><ellipse cx="${x}" cy="${y}" rx="${F(r * 1.22)}" ry="${F(r * .56)}" fill="url(#chromeV)" stroke="${INK}" stroke-width="${F(r * .12)}"/><ellipse cx="${x}" cy="${F(y - r * .2)}" rx="${r}" ry="${F(r * .52)}" fill="${c}" stroke="${INK}" stroke-width="${F(r * .12)}"/><ellipse cx="${x}" cy="${F(y - r * .3)}" rx="${F(r * .8)}" ry="${F(r * .34)}" fill="${hi}" opacity=".28"/><ellipse cx="${F(x - r * .35)}" cy="${F(y - r * .42)}" rx="${F(r * .28)}" ry="${F(r * .12)}" fill="#fff" opacity=".85"/>`;
const joystick = (x, y, s, c = '#e8345a') => `<ellipse cx="${x}" cy="${y}" rx="${F(s * 2.2)}" ry="${F(s * .9)}" fill="#0b0812"/><ellipse cx="${x}" cy="${F(y - s * .15)}" rx="${F(s * 1.7)}" ry="${F(s * .65)}" fill="#2a2633" stroke="${INK}" stroke-width="${F(s * .12)}"/><path d="M${F(x - s * .9)} ${F(y - s * .2)}q${F(s * .9)} ${F(s * .8)} ${F(s * 1.8)} 0l-.1 ${F(-s * .5)}q${F(-s * .8)} ${F(s * .5)} ${F(-s * 1.6)} 0z" fill="#111" opacity=".9"/><rect x="${F(x - s * .2)}" y="${F(y - s * 4.2)}" width="${F(s * .4)}" height="${F(s * 4)}" fill="url(#chromeH)" stroke="${INK}" stroke-width="${F(s * .08)}"/><circle cx="${x}" cy="${F(y - s * 4.6)}" r="${F(s * 1.25)}" fill="${c}" stroke="${INK}" stroke-width="${F(s * .14)}"/><circle cx="${F(x)}" cy="${F(y - s * 4.6)}" r="${F(s * 1.2)}" fill="url(#ballSh)"/><ellipse cx="${F(x - s * .45)}" cy="${F(y - s * 5.05)}" rx="${F(s * .42)}" ry="${F(s * .28)}" fill="#fff" opacity=".9"/>`;
// seven-segment-ish LED readout
const led = (x, y, w, h, txt, c, size, anchor = 'middle') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${F(h * .14)}" fill="#0b0408" stroke="${INK}" stroke-width=".5"/><text x="${F(anchor === 'middle' ? x + w / 2 : x + w - 1)}" y="${F(y + h * .74)}" font-family="AMono" font-size="${size}" fill="${c}" opacity=".16" text-anchor="${anchor}">${txt.replace(/[^ ]/g, '8')}</text>${litText(F(anchor === 'middle' ? x + w / 2 : x + w - 1), F(y + h * .74), txt, size, c, 'AMono', anchor, 0, .7)}<rect x="${x}" y="${y}" width="${w}" height="${F(h * .45)}" rx="${F(h * .14)}" fill="#fff" opacity=".06"/>`;

/* ---------- Ark Nova cards in the claw machine ---------- */
const CARDS = Object.keys(ASSET).filter((k) => k.startsWith('card_'));
const card = (key, x, y, w, rot, skewY = 0, shade = 0) => { const h = w * 1.395; return `<g transform="translate(${F(x)} ${F(y)}) rotate(${F(rot)}) skewY(${F(skewY)})"><rect x="${F(-w / 2 - .25)}" y="${F(-h / 2 - .25)}" width="${F(w + .5)}" height="${F(h + .5)}" rx="${F(w * .06)}" fill="#0c0612"/><image href="${ASSET[key]}" x="${F(-w / 2)}" y="${F(-h / 2)}" width="${F(w)}" height="${F(h)}" preserveAspectRatio="none"/><rect x="${F(-w / 2)}" y="${F(-h / 2)}" width="${F(w)}" height="${F(h)}" rx="${F(w * .05)}" fill="url(#cardGloss)"/>${shade ? `<rect x="${F(-w / 2)}" y="${F(-h / 2)}" width="${F(w)}" height="${F(h)}" fill="#1a0830" opacity="${shade}"/>` : ''}<rect x="${F(-w / 2)}" y="${F(-h / 2)}" width="${F(w)}" height="${F(h)}" rx="${F(w * .05)}" fill="none" stroke="${INK}" stroke-width=".22"/></g>`; };

/* ---------- centred text: the ink box (not the em box) is centred on a point, so caps sit in the middle of their sign ---------- */
const _cv = document.createElement('canvas').getContext('2d');
function measure(txt, fam, size, ls = 0) { _cv.font = `${size * 10}px '${fam}'`; _cv.letterSpacing = `${ls * 10}px`; const m = _cv.measureText(txt.replace(/&#183;/g, '·')); return { L: m.actualBoundingBoxLeft / 10, R: m.actualBoundingBoxRight / 10, A: m.actualBoundingBoxAscent / 10, D: m.actualBoundingBoxDescent / 10 }; }
function centre(txt, fam, size, cx, cy, ls = 0) { const m = measure(txt, fam, size, ls); return [F(cx - (m.R - m.L) / 2), F(cy + (m.A - m.D) / 2)]; }
const neonC = (cx, cy, txt, size, c, fam, w, ls = 0, glow = 1) => { const [x, y] = centre(txt, fam, size, cx, cy, ls); return neonText(x, y, txt, size, c, fam, w, 'start', ls, glow); };
const litC = (cx, cy, txt, size, c, fam, ls = 0, halo = .55) => { const [x, y] = centre(txt, fam, size, cx, cy, ls); return litText(x, y, txt, size, c, fam, 'start', ls, halo); };

/* ---------- shared paint ---------- */
const DEFS = `<defs>
<filter id="gl1" filterUnits="userSpaceOnUse" x="-3000" y="-3000" width="8000" height="8000"><feGaussianBlur stdDeviation="1"/></filter>
<filter id="gl3" filterUnits="userSpaceOnUse" x="-3000" y="-3000" width="8000" height="8000"><feGaussianBlur stdDeviation="3.4"/></filter>
<filter id="gl8" filterUnits="userSpaceOnUse" x="-3000" y="-3000" width="8000" height="8000"><feGaussianBlur stdDeviation="9"/></filter>
<filter id="soft" filterUnits="userSpaceOnUse" x="-3000" y="-3000" width="8000" height="8000"><feGaussianBlur stdDeviation="5"/></filter>
<filter id="fuzz" x="-10%" y="-10%" width="120%" height="120%"><feTurbulence type="fractalNoise" baseFrequency="1.6" numOctaves="2" seed="4" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale=".8" xChannelSelector="R" yChannelSelector="G" result="d"/><feTurbulence type="fractalNoise" baseFrequency="3.2" numOctaves="1" seed="9" result="n2"/><feColorMatrix in="n2" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.1 .62" result="spk"/><feComposite in="spk" in2="d" operator="in" result="spk2"/><feMerge><feMergeNode in="d"/><feMergeNode in="spk2"/></feMerge></filter>
<filter id="grain" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="2"/><feColorMatrix type="matrix" values="0 0 0 0 .5  0 0 0 0 .45  0 0 0 0 .6  0 0 0 .09 0"/></filter>
<linearGradient id="chromeV" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#fbf9ff"/><stop offset=".28" stop-color="#b9b3d2"/><stop offset=".5" stop-color="#6b6584"/><stop offset=".62" stop-color="#e6e1f6"/><stop offset="1" stop-color="#8a84a6"/></linearGradient>
<linearGradient id="chromeH" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#7a7496"/><stop offset=".3" stop-color="#f6f3ff"/><stop offset=".55" stop-color="#9590ae"/><stop offset=".8" stop-color="#d9d4ec"/><stop offset="1" stop-color="#5e5878"/></linearGradient>
<radialGradient id="chromeR" cx=".35" cy=".3" r=".75"><stop offset="0" stop-color="#fff"/><stop offset=".5" stop-color="#a9a3c4"/><stop offset="1" stop-color="#4e4866"/></radialGradient>
<radialGradient id="ballSh" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#fff" stop-opacity=".45"/><stop offset=".55" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".45"/></radialGradient>
<linearGradient id="hiV" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".22"/><stop offset=".4" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".25"/></linearGradient>
<linearGradient id="hiH" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".16"/><stop offset=".25" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".3"/></linearGradient>
<linearGradient id="cardGloss" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".28"/><stop offset=".35" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient>
<linearGradient id="glassSt" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".42" stop-color="#fff" stop-opacity="0"/><stop offset=".46" stop-color="#fff" stop-opacity=".28"/><stop offset=".5" stop-color="#fff" stop-opacity=".05"/><stop offset=".56" stop-color="#fff" stop-opacity=".16"/><stop offset=".58" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<linearGradient id="glassTint" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#c6b6ff" stop-opacity=".16"/><stop offset="1" stop-color="#6a3aa8" stop-opacity=".1"/></linearGradient>
<radialGradient id="fEmu" cx=".4" cy=".3" r=".8"><stop offset="0" stop-color="#a98264"/><stop offset="1" stop-color="#5e4030"/></radialGradient>
<radialGradient id="fGrey" cx=".4" cy=".3" r=".8"><stop offset="0" stop-color="#cfcbdc"/><stop offset="1" stop-color="#8a869c"/></radialGradient>
<radialGradient id="fWhite" cx=".4" cy=".3" r=".8"><stop offset="0" stop-color="#fffcff"/><stop offset="1" stop-color="#cfc6de"/></radialGradient>
<radialGradient id="fRoo" cx=".4" cy=".3" r=".8"><stop offset="0" stop-color="#e0a06a"/><stop offset="1" stop-color="#a0602e"/></radialGradient>
<radialGradient id="fShell" cx=".4" cy=".3" r=".8"><stop offset="0" stop-color="#8ccf5a"/><stop offset="1" stop-color="#3e7a2a"/></radialGradient>
<radialGradient id="fPink" cx=".4" cy=".3" r=".8"><stop offset="0" stop-color="#ffb6cc"/><stop offset="1" stop-color="#e0668c"/></radialGradient>
<radialGradient id="fLion" cx=".4" cy=".3" r=".8"><stop offset="0" stop-color="#f2c07a"/><stop offset="1" stop-color="#c8843e"/></radialGradient>
<linearGradient id="wallG" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#2c1554"/><stop offset=".45" stop-color="#2a1450"/><stop offset="1" stop-color="#1a0c34"/></linearGradient>
<linearGradient id="panelG" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#3a1d6c"/><stop offset=".55" stop-color="#2c165a"/><stop offset="1" stop-color="#1e0f40"/></linearGradient>
<linearGradient id="panelEdge" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".12"/><stop offset=".08" stop-color="#fff" stop-opacity="0"/><stop offset=".92" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".35"/></linearGradient>
<linearGradient id="ceilG" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#170b30"/><stop offset="1" stop-color="#21103f"/></linearGradient>
<radialGradient id="scal" cx=".5" cy="0" r="1" fx=".5" fy="0"><stop offset="0" stop-color="#fff4ea" stop-opacity=".42"/><stop offset=".35" stop-color="#e2ccff" stop-opacity=".16"/><stop offset="1" stop-color="#b89aff" stop-opacity="0"/></radialGradient>
<radialGradient id="canIn" cx=".5" cy=".7" r=".6"><stop offset="0" stop-color="#fff6ea"/><stop offset=".5" stop-color="#c8bcd8"/><stop offset="1" stop-color="#4a4258"/></radialGradient>
<linearGradient id="beam" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#fff0e0" stop-opacity=".1"/><stop offset="1" stop-color="#d8c0ff" stop-opacity="0"/></linearGradient>
<linearGradient id="ceilWash" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#a86bff" stop-opacity="0"/><stop offset="1" stop-color="#a86bff" stop-opacity=".16"/></linearGradient>
<radialGradient id="plushSh" cx=".35" cy=".3" r=".75"><stop offset="0" stop-color="#fff" stop-opacity=".34"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#1a0a30" stop-opacity=".28"/></radialGradient>
<linearGradient id="skyG" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#0b0726"/><stop offset=".6" stop-color="#1c0f4a"/><stop offset="1" stop-color="#3a1670"/></linearGradient>
<radialGradient id="planetG" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#ffd38a"/><stop offset=".5" stop-color="#f08a5a"/><stop offset="1" stop-color="#6a2a5a"/></radialGradient>
<radialGradient id="moonG" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#d8f6ff"/><stop offset=".6" stop-color="#6ac8e8"/><stop offset="1" stop-color="#22407a"/></radialGradient>
<radialGradient id="pool" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".9"/><stop offset=".5" stop-color="#fff" stop-opacity=".35"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<radialGradient id="shadowR" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#05010c" stop-opacity=".85"/><stop offset=".7" stop-color="#05010c" stop-opacity=".45"/><stop offset="1" stop-color="#05010c" stop-opacity="0"/></radialGradient>
<radialGradient id="vig" cx=".5" cy=".42" r=".78"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#07021a" stop-opacity=".7"/></radialGradient>
<linearGradient id="cabP" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#4a2a86"/><stop offset=".5" stop-color="#3a1f6e"/><stop offset="1" stop-color="#26134c"/></linearGradient>
<linearGradient id="cabD" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#2e2a3c"/><stop offset="1" stop-color="#17141f"/></linearGradient>
<linearGradient id="sideP" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#3a1e6c"/><stop offset="1" stop-color="#1c0e3a"/></linearGradient>
<linearGradient id="sideD" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#2a2636"/><stop offset="1" stop-color="#121018"/></linearGradient>
<pattern id="hexP" width="6" height="10.392" patternUnits="userSpaceOnUse"><path d="M3 0l3 1.732v3.464L3 6.928 0 5.196V1.732zM0 8.66l3 1.732M6 8.66l-3 1.732" fill="none" stroke="#fff" stroke-opacity=".05" stroke-width=".35"/></pattern>
<pattern id="perf" width="1.6" height="1.6" patternUnits="userSpaceOnUse"><circle cx=".8" cy=".8" r=".38" fill="#000" opacity=".45"/></pattern>
</defs>`;

/* ---------- the room ---------- */
const DOWN = [-330, -175, -20, 135, 290];   // x of the downlights
const emuD = (k) => { const X = (v) => F(v * k); return `M${X(-11)} -15C${X(-15)} -22 ${X(-8)} -30 ${X(0)} -30C${X(5)} -30 ${X(8)} -28 ${X(9.6)} -24L${X(10.4)} -38C${X(10.6)} -42 ${X(13.4)} -43.4 ${X(15.6)} -41.8L${X(19.6)} -40.6L${X(15.2)} -39.4C${X(13.2)} -38.8 ${X(12.6)} -36.6 ${X(12.8)} -24C${X(12.2)} -17 ${X(6)} -13.4 ${X(0)} -13.4C${X(-4)} -13.4 ${X(-8)} -13.6 ${X(-11)} -15ZM${X(-2)} -13.4L${X(-4)} 0L${X(-7.6)} 0M${X(4)} -13.4L${X(5.4)} -6L${X(3.4)} 0L${X(7)} 0`; };
function room() {
  let s = '';
  // the back wall, in wall cm: wx 0..720 (x = wx - 360), wy 0 (ceiling, y 300) .. 300 (floor)
  let w = `<rect x="-140" y="-10" width="1000" height="320" fill="url(#wallG)"/>`;
  // lower wall: tall acoustic panels with reveals, a hex perforation, a soft edge light
  for (let i = -2; i < 15; i++) {
    const x = -20 + i * 60;
    w += `<rect x="${x + 1}" y="102" width="58" height="186" rx="1.5" fill="url(#panelG)"/><rect x="${x + 1}" y="102" width="58" height="186" rx="1.5" fill="url(#hexP)"/><rect x="${x + 1}" y="102" width="58" height="186" rx="1.5" fill="url(#panelEdge)"/><rect x="${x + 1}" y="102" width="58" height="186" rx="1.5" fill="none" stroke="${INK}" stroke-width=".6"/>`;
    w += `<rect x="${x - 1}" y="102" width="2" height="186" fill="#0c0520"/>`;
  }
  // a cyan rail at hand height, a magenta cove under the frieze, a cyan floor wash
  w += `<rect x="-140" y="184" width="1000" height="5" fill="#120826"/><rect x="-140" y="184" width="1000" height="1" fill="#fff" opacity=".08"/>` + neon('M-140 186.6H860', '#38e6ff', .8, .8);
  w += `<rect x="-140" y="94" width="1000" height="9" fill="#120826"/><rect x="-140" y="102" width="1000" height="1" fill="#000" opacity=".5"/>` + neon('M-140 98.5H860', '#ff4fd8', 1.3, 1);
  w += `<rect x="-140" y="288" width="1000" height="14" fill="#0b0518"/>` + neon('M-140 289H860', '#38e6ff', .9, .9);
  // the frieze: a recessed sky panel (space mural) with the Emu in the Sky drawn in its stars
  const r = rng(11);
  w += `<rect x="-140" y="6" width="1000" height="88" fill="#241046"/>`;
  w += `<rect x="128" y="13" width="464" height="76" rx="3" fill="#120624"/><rect x="132" y="16" width="456" height="70" rx="2" fill="url(#skyG)"/>`;
  w += `<ellipse cx="300" cy="62" rx="120" ry="26" fill="#8a3ad8" opacity=".35" filter="url(#gl8)"/><ellipse cx="470" cy="40" rx="90" ry="18" fill="#3a9adf" opacity=".25" filter="url(#gl8)"/>`;
  for (let i = 0; i < 150; i++) { const x = 134 + r() * 452, y = 18 + r() * 66, k = r(); w += `<circle cx="${F(x)}" cy="${F(y)}" r="${F(.18 + k * k * .55)}" fill="${k > .85 ? '#ffe9a8' : '#e8e4ff'}" opacity="${F(.4 + k * .6)}"/>`; }
  // a small blue moon, a comet
  w += `<circle cx="508" cy="27" r="5" fill="url(#moonG)" stroke="${INK}" stroke-width=".5"/><path d="M262 28l-30 9" stroke="#bff0ff" stroke-width="1.2" stroke-linecap="round" opacity=".45" filter="url(#gl1)"/><circle cx="262" cy="28" r="1.4" fill="#fff"/>`;
  w += `<rect x="132" y="16" width="456" height="70" rx="2" fill="none" stroke="#000" stroke-opacity=".55" stroke-width="3"/><path d="M132 86H588V16" fill="none" stroke="#fff" stroke-opacity=".1" stroke-width="1"/>`;
  // the ARCADE sign: acrylic letters on standoffs, outlined by a magenta tube, centred in the mural
  const [ax, ay] = centre('ARCADE', 'ABowl', 46, 360, 51, 3);
  const sign = (extra) => `<text x="${ax}" y="${ay}" font-family="ABowl" font-size="46" letter-spacing="3" ${extra}>ARCADE</text>`;
  w += sign(`fill="#000" opacity=".45" transform="translate(2.2 2.6)" filter="url(#gl1)"`);
  w += sign(`fill="#2a0a3a" stroke="${INK}" stroke-width="1.2"`) + sign(`fill="#ff4fd8" opacity=".12"`);
  w += neonText(ax, ay, 'ARCADE', 46, '#ff5ee0', 'ABowl', 1.15, 'start', 3, 1.1);
  // ceiling soffit with a violet cove line
  w += `<rect x="-140" y="-10" width="1000" height="16" fill="#120828"/>` + neon('M-140 5.5H860', '#a86bff', .7, .7);
  // the scallops the downlights throw on the wall: a bright cusp at the top fading into a long soft arc
  for (const x of DOWN) { const wx = x + 360;
    // a faint beam in the air, then the scallop: a bright cusp under the can opening into a long soft arc
    w += `<path d="M${wx - 7} -2L${wx - 40} 150H${wx + 40}L${wx + 7} -2Z" fill="url(#beam)" filter="url(#gl3)" style="mix-blend-mode:screen"/>`;
    w += `<path d="M${wx - 46} 6C${wx - 44} 60 ${wx - 26} 120 ${wx} 132C${wx + 26} 120 ${wx + 44} 60 ${wx + 46} 6Z" fill="url(#scal)" filter="url(#gl3)" style="mix-blend-mode:screen"/><path d="M${wx - 30} 6C${wx - 26} 40 ${wx - 14} 70 ${wx} 76C${wx + 14} 70 ${wx + 26} 40 ${wx + 30} 6Z" fill="url(#scal)" opacity=".8" filter="url(#gl3)" style="mix-blend-mode:screen"/><path d="M${wx - 12} 6Q${wx} 34 ${wx + 12} 6Z" fill="#fff2e6" opacity=".45" filter="url(#gl3)" style="mix-blend-mode:screen"/>`; }
  // the exit sign back to the park, top left: a backlit box, arrow and name centred together
  { const cx = -4, cy = 35, m = measure('PARK NOVA', 'AHead', 10.6, .3), gw = 12 + 6 + m.L + m.R, gx = cx - gw / 2, ty = F(cy + (m.A - m.D) / 2);
    w += `<a href="/" class="spot" aria-label="Back to Park Nova"><g><rect x="${cx - 56}" y="${cy - 15}" width="112" height="30" rx="3" fill="#0c2a18" stroke="${INK}" stroke-width="1"/><rect x="${cx - 53}" y="${cy - 12}" width="106" height="24" rx="2" fill="#2fe07a" opacity=".55" filter="url(#gl3)"/><rect x="${cx - 53}" y="${cy - 12}" width="106" height="24" rx="2" fill="#1fc865"/><rect x="${cx - 53}" y="${cy - 12}" width="106" height="10" rx="2" fill="#fff" opacity=".14"/><path d="M${F(gx)} ${cy}h12M${F(gx)} ${cy}l5 -5M${F(gx)} ${cy}l5 5" fill="none" stroke="#f2fff6" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/><text x="${F(gx + 18 + m.L)}" y="${ty}" font-family="AHead" font-size="10.6" fill="#f6fff8" letter-spacing=".3">PARK NOVA</text><rect x="${cx - 24}" y="12" width="1.2" height="8" fill="url(#chromeH)"/><rect x="${cx + 23}" y="12" width="1.2" height="8" fill="url(#chromeH)"/></g></a>`; }
  // behind the counter: a backlit acrylic panel (136 x 80 cm, landscape, its foot where it was) with a big neon arcade token (the coin the machines take)
  w += `<rect x="606" y="120" width="136" height="80" rx="3" fill="#0e0620" stroke="${INK}" stroke-width="1"/><rect x="610" y="124" width="128" height="72" rx="2" fill="url(#tokPanel)"/><rect x="610" y="124" width="128" height="22" rx="2" fill="#fff" opacity=".07"/>`;
  w += `<g transform="translate(674 160) scale(.66)">${neon('M0 -32a32 32 0 1 0 .01 0Z', '#ffcf3a', 1.3, 1)}${neon('M0 -24a24 24 0 1 0 .01 0Z', '#ffcf3a', .7, .8)}${neon('M0 -13l3.8 7.7 8.5 1.2 -6.1 6 1.4 8.4 -7.6 -4 -7.6 4 1.4 -8.4 -6.1 -6 8.5 -1.2z', '#ff6ad8', .9, 1)}</g>`;
  for (const [x, y] of [[622, 136], [622, 184], [726, 136], [726, 184]]) w += `<g transform="translate(${x} ${y})">${neon('M0 -4v8M-4 0h8', '#4fe6ff', .6, .8)}</g>`;
  s += front(-360, 300, WZ, w);
  // the ceiling: dark acoustic panels and one row of recessed downlights close to the wall
  const cy0 = P(0, 300, WZ)[1];
  s += `<rect x="0" y="0" width="1600" height="${F(cy0)}" fill="url(#ceilG)"/>`;
  for (let x = -780; x <= 780; x += 120) s += `<path d="M${pt(P(x, 300, WZ))}L${pt(P(x, 300, 300))}" stroke="#000" stroke-opacity=".35" stroke-width="1"/>`;
  for (const z of [560, 470]) { const y = P(0, 300, z)[1]; if (y > 2) s += `<path d="M0 ${F(y)}H1600" stroke="#000" stroke-opacity=".35" stroke-width="1"/>`; }
  s += `<rect x="0" y="${F(cy0 - 26)}" width="1600" height="26" fill="url(#ceilWash)"/>`;
  for (const x of DOWN) {
    const c = P(x, 300, 612), e = P(x + 8, 300, 612), z1 = P(x, 300, 604), z2 = P(x, 300, 620), rx = e[0] - c[0], ry = Math.abs(z2[1] - z1[1]) / 2;
    s += `<ellipse cx="${F(c[0])}" cy="${F(c[1])}" rx="${F(rx * 1.25)}" ry="${F(ry * 1.25)}" fill="#0a0612"/><ellipse cx="${F(c[0])}" cy="${F(c[1])}" rx="${F(rx * 1.12)}" ry="${F(ry * 1.12)}" fill="#3a3448"/><ellipse cx="${F(c[0])}" cy="${F(c[1])}" rx="${F(rx)}" ry="${F(ry)}" fill="url(#canIn)"/><ellipse cx="${F(c[0])}" cy="${F(c[1] + ry * .35)}" rx="${F(rx * .55)}" ry="${F(ry * .45)}" fill="#fffaf2"/><ellipse cx="${F(c[0])}" cy="${F(c[1] + ry * .4)}" rx="${F(rx * 1.6)}" ry="${F(ry * 1.6)}" fill="#fff4e8" opacity=".45" filter="url(#gl1)"/><ellipse cx="${F(c[0])}" cy="${F(c[1] + ry * 1.5)}" rx="${F(rx * 3)}" ry="${F(ry * 4)}" fill="#f0e0ff" opacity=".22" filter="url(#gl8)"/>`;
  }
  // the floor (the approved carpet, warped to this camera)
  if (ASSET.floor) s += `<image href="${ASSET.floor}" x="0" y="620" width="1600" height="280" preserveAspectRatio="none"/>`;
  s += `<path d="M0 ${F(P(0, 0, WZ)[1])}H1600" stroke="#000" stroke-opacity=".6" stroke-width="2"/>`;
  return s;
}
// light on the floor: a coloured pool in front of a machine (x0..x1 at depth z0..z1), and the dark contact shadow under it
const pool = (x0, x1, z0, z1, c, o = .35) => { const a = P(x0, 0, z0), b = P(x1, 0, z0), t = P(x0, 0, z1); const cx = (a[0] + b[0]) / 2, cy = (a[1] + t[1]) / 2; return `<ellipse cx="${F(cx)}" cy="${F(cy)}" rx="${F((b[0] - a[0]) / 2)}" ry="${F(Math.abs(a[1] - t[1]) / 2)}" fill="${c}" opacity="${o}" style="mix-blend-mode:screen" filter="url(#soft)"/>`; };
const shadow = (x0, x1, z0, z1, grow = 6) => `<path d="${path3([[x0 - grow, 0, z0 - grow], [x1 + grow, 0, z0 - grow], [x1 + grow, 0, z1 + grow], [x0 - grow, 0, z1 + grow]])}" fill="#05010c" opacity=".55" filter="url(#gl3)"/><path d="${path3([[x0, 0, z0], [x1, 0, z0], [x1, 0, z1], [x0, 0, z1]])}" fill="#05010c" opacity=".75"/>`;

/* ---------- machines ---------- */
// a box: draws the side face that faces the camera, the top if it is below eye level, then the front
function box(x0, x1, y0, y1, z0, z1, o = {}) {
  let s = '';
  const st = o.stroke === false ? '' : ink(o.sw || 1.1);
  if (x1 < CAMX && o.side !== false) s += poly([[x1, y0, z0], [x1, y1, z0], [x1, y1, z1], [x1, y0, z1]], o.side || 'url(#sideP)', st);
  if (x0 > CAMX && o.side !== false) s += poly([[x0, y0, z0], [x0, y1, z0], [x0, y1, z1], [x0, y0, z1]], o.side || 'url(#sideP)', st);
  if (y1 < EYE && o.top !== false) s += poly([[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]], o.top || '#4a2c80', st);
  if (y0 > EYE && o.bottom) s += poly([[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]], o.bottom, st);
  if (o.front !== false) s += poly([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]], o.front || 'url(#cabP)', st);
  return s;
}
const line3 = (pts) => 'M' + pts.map((q) => pt(P(...q))).join('L');
const neon3 = (pts, c, w = 1.6, glow = 1) => neon(line3(pts), c, w, glow);

/* --- the prize counter --- */
function counter() {
  const x0 = 180, x1 = 330, z0 = 480, z1 = 560, H = 100;   // (right of the slot machine; its left side faces the room)
  let s = shadow(x0, x1, z0, z1);
  // body
  s += box(x0, x1, 0, H - 4, z0 + 3, z1, { front: 'url(#cabD)', side: 'url(#sideD)', top: false });
  // the lit acrylic front: a panel of lavender light with a pattern of little stars and emu tracks
  let fp = `<rect x="3" y="10" width="${x1 - x0 - 6}" height="62" rx="2" fill="#2a1250" stroke="${INK}" stroke-width=".8"/><rect x="5" y="12" width="${x1 - x0 - 10}" height="58" rx="1.5" fill="#7a4ad0"/><rect x="5" y="12" width="${x1 - x0 - 10}" height="58" rx="1.5" fill="url(#hiV)"/>`;
  const r = rng(5);
  for (let i = 0; i < 24; i++) { const x = 10 + r() * (x1 - x0 - 22), y = 17 + r() * 48; fp += i % 3 ? `<path d="M${F(x)} ${F(y - 2.2)}l.7 1.5 1.5 .7 -1.5 .7 -.7 1.5 -.7 -1.5 -1.5 -.7 1.5 -.7z" fill="#e8d8ff" opacity=".7"/>` : `<g transform="translate(${F(x)} ${F(y)}) rotate(${F(r() * 60 - 30)})" fill="#2a1250" opacity=".35"><path d="M0 0l-1.6 -3M0 0l0 -3.4M0 0l1.6 -3" stroke="#2a1250" stroke-width=".8" stroke-linecap="round"/></g>`; }
  fp += `<rect x="5" y="12" width="${x1 - x0 - 10}" height="58" rx="1.5" fill="#c8a8ff" opacity=".35" filter="url(#gl3)"/>`;
  fp += `<rect x="0" y="80" width="${x1 - x0}" height="16" fill="#0d0a14"/>`;
  s += front(x0, H - 4, z0 + 3, fp);
  s += neon3([[x0, 4, z0 + 3], [x1, 4, z0 + 3]], '#38e6ff', 1.6, .9);
  // the counter top slab overhangs a little, with a cyan light under its lip
  s += box(x0 - 3, x1 + 3, H - 4, H, z0 - 2, z1 + 2, { front: '#3a3548', side: '#24202e', top: 'url(#topSlab)' });
  s += neon3([[x0 - 1, H - 5, z0 + 1], [x1 + 1, H - 5, z0 + 1]], '#38e6ff', 1.3, .8);
  // the cash register (Kasse): a dark base with a drawer, a screen tilted toward the customer, a card terminal beside it
  const kx = x0 + 60;
  s += box(kx, kx + 36, H, H + 10, z0 + 20, z0 + 50, { front: '#2a2638', side: '#1a1724', top: '#3a3548' });
  s += front(kx, H + 10, z0 + 20, `<rect x="2" y="3.4" width="32" height="5" rx=".8" fill="#1a1724" stroke="${INK}" stroke-width=".4"/><rect x="15" y="5.2" width="6" height="1.2" rx=".6" fill="url(#chromeH)"/><rect x="0" y="0" width="36" height="1.2" fill="#fff" opacity=".12"/>`);
  s += box(kx + 16, kx + 20, H + 10, H + 17, z0 + 34, z0 + 38, { front: 'url(#chromeH)', side: '#6a6488', top: false, sw: .5 });
  s += slant(kx + 4, 28, H + 34, z0 + 40, H + 16, z0 + 32, `<rect width="28" height="19.7" rx="1.6" fill="#16131f" stroke="${INK}" stroke-width=".7"/><rect x="1.6" y="1.6" width="24.8" height="16.5" rx=".8" fill="#14082c"/><rect x="1.6" y="1.6" width="24.8" height="16.5" rx=".8" fill="#7a4aff" opacity=".18"/>${[[7.4, 10, 3.2], [14, 10, 3.2], [20.6, 10, 3.2]].map(([cx, cy, r], n) => `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="#ffcf3a" stroke-width=".7"/><circle cx="${cx}" cy="${cy}" r="${r}" fill="#ffcf3a" opacity=".25" filter="url(#gl1)"/>${[...Array(n + 1)].map((_, d) => `<circle cx="${F(cx - n * .9 + d * 1.8)}" cy="${cy + 5.4}" r=".55" fill="#ff6ad8"/>`).join('')}`).join('')}<rect x="1.6" y="1.6" width="24.8" height="6" fill="#fff" opacity=".06"/>`);
  s += box(kx - 14, kx - 6, H, H + 3, z0 + 26, z0 + 38, { front: '#1a1724', side: '#120e1a', top: '#2a2638', sw: .5 });
  s += slant(kx - 14, 8, H + 14, z0 + 34, H + 3, z0 + 28, cardReader(0, 0, 8, 12.4, '#4fe6ff', ''));
  // arcade tokens: three stacks and a few loose ones at the front of the counter top (brass coins with a pink star)
  const stack = (cx, base, n, r = 2.4) => { let t = ''; for (let i = 0; i < n; i++) { const y = base - i * .62; t += `<path d="M${F(cx - r)} ${F(y - .62)}V${F(y)}A${r} ${F(r * .3)} 0 0 0 ${F(cx + r)} ${F(y)}V${F(y - .62)}Z" fill="url(#tokSide)" stroke="#6a4a10" stroke-width=".18"/>`; } const ty = base - n * .62; return t + `<ellipse cx="${cx}" cy="${F(ty)}" rx="${r}" ry="${F(r * .3)}" fill="url(#tokTop)" stroke="#6a4a10" stroke-width=".2"/><ellipse cx="${cx}" cy="${F(ty)}" rx="${F(r * .62)}" ry="${F(r * .19)}" fill="none" stroke="#a87a1e" stroke-width=".2"/><path d="M${cx} ${F(ty - .45)}l.25 .3.45 .05-.33 .2.08 .35-.45-.17-.45 .17.08-.35-.33-.2.45-.05z" fill="#ff6ad8"/>`; };
  s += front(x0 + 8, H + 12, z0 + 8, stack(6, 12, 9) + stack(12.4, 12, 6) + stack(18.6, 12, 12) + stack(25, 12.1, 1) + stack(30.4, 12.3, 1) + stack(9.4, 12.6, 1));
  return s;
}

/* --- machine 1: the upright cabinet (no game yet: an attract screen) --- */
function upright() {
  const x0 = -215.6, x1 = -151.6, z0 = 540, D = 74, w = x1 - x0;
  const prof = [[0, 0], [0, 80], [-19, 85], [-19, 95], [-4, 99], [8, 150], [2, 154], [2, 188], [D, 188], [D, 0]];
  let s = shadow(x0, x1, z0 - 18, z0 + D);
  // back of the cabinet (only the far side's front edge could show; draw the inner body as one dark mass)
  s += box(x0 + 2, x1 - 2, 0, 186, z0 + 6, z0 + D, { front: '#140c24', side: false, top: false });
  // kick panel with the coin door
  let kick = `<rect x="0" y="0" width="${w - 4}" height="80" fill="url(#cabP)"/><rect x="0" y="0" width="${w - 4}" height="80" fill="url(#hexP)"/>`;
  kick += `<rect x="12" y="10" width="${w - 28}" height="38" rx="2" fill="url(#chromeV)" stroke="${INK}" stroke-width=".7"/><rect x="14" y="12" width="${w - 32}" height="34" rx="1.4" fill="#1a1624"/>` + coinSlot(w / 2 - 9, 17) + coinSlot(w / 2 + 1, 17);
  kick += `<rect x="18" y="31" width="${w - 40}" height="12" rx="1" fill="#0b0812"/>${screw(15.5, 13.5)}${screw(w - 18.5, 13.5)}${screw(15.5, 44.5)}${screw(w - 18.5, 44.5)}`;
  kick += vents(14, 56, w - 32, 7, 2) + `<rect x="0" y="74" width="${w - 4}" height="6" fill="url(#chromeV)" stroke="${INK}" stroke-width=".5"/>`;
  s += front(x0 + 2, 80, z0 + 1, kick);
  // control panel: the front lip and the deck
  s += front(x0 + 2, 95, z0 - 19, `<rect width="${w - 4}" height="10" fill="#1a1028" stroke="${INK}" stroke-width=".6"/><path d="M0 4h${w - 4}" stroke="#ff4fd8" stroke-width="1.2"/><path d="M0 6.2h${w - 4}" stroke="#4fe6ff" stroke-width=".8"/>`);
  let deck = `<rect width="${w - 4}" height="16.5" fill="#241640"/><path d="M0 2H${w - 4}" stroke="#ffcf3a" stroke-width=".6" opacity=".7"/>`;
  for (const [x, c] of [[30, '#ff4fd8'], [38, '#ffcf3a'], [46, '#4fe6ff'], [34, '#7cff6a'], [42, '#ff6a3a']]) deck += `<ellipse cx="${x}" cy="${x === 34 || x === 42 ? 11.5 : 7}" rx="3.2" ry="3" fill="#0b0812"/><ellipse cx="${x}" cy="${(x === 34 || x === 42 ? 11.5 : 7) - .4}" rx="2.6" ry="2.4" fill="${c}"/><ellipse cx="${x - .7}" cy="${(x === 34 || x === 42 ? 11.5 : 7) - 1.2}" rx="1" ry=".7" fill="#fff" opacity=".8"/>`;
  
  s += slant(x0 + 2, w - 4, 95, z0 - 19, 99, z0 - 4, deck);
  s += front(x0 + 14, 99 + 14, z0 - 12, joystick(0, 14, 1.7, '#e8345a'));
  // the screen bezel, the monitor and its game
  let scr = `<rect width="${w - 4}" height="51.4" fill="#120a20"/><rect x="4" y="3" width="${w - 12}" height="44" rx="3" fill="#05030a" stroke="#2a2040" stroke-width="1"/>`;
  scr += `<rect x="6" y="5" width="${w - 16}" height="40" rx="2" fill="#07041a"/>`;
  const rr = rng(3);
  for (let i = 0; i < 40; i++) scr += `<rect x="${F(7 + rr() * (w - 18))}" y="${F(6 + rr() * 38)}" width=".35" height=".35" fill="#fff" opacity="${F(.3 + rr() * .7)}"/>`;
  
  // invaders: little pixel koalas, pandas and flamingos
  const sprite = (x, y, rows, c) => rows.map((rw, j) => [...rw].map((ch, i) => ch === '#' ? `<rect x="${F(x + i * .62)}" y="${F(y + j * .62)}" width=".64" height=".64" fill="${c}"/>` : '').join('')).join('');
  const koalaPx = ['#.....#', '##.#.##', '.#####.', '.#.#.#.', '..###..'], pandaPx = ['##...##', '.#####.', '#.#.#.#', '.#####.', '#.....#'];
  for (let j = 0; j < 3; j++) for (let i = 0; i < 6; i++) scr += sprite(12 + i * 7, 13 + j * 5.2, j === 1 ? pandaPx : koalaPx, ['#ff6ad8', '#7cff6a', '#4fe6ff'][j]);
  scr += sprite(29, 38, ['...#...', '..###..', '.#####.', '##.#.##', '#..#..#'], '#ffcf3a');
  scr += `<rect x="31.9" y="33" width=".5" height="2.6" fill="#fff"/>`;
  scr += `<rect x="6" y="5" width="${w - 16}" height="40" rx="2" fill="url(#scan)" opacity=".5"/><rect x="6" y="5" width="${w - 16}" height="40" rx="2" fill="url(#glassSt)"/><rect x="6" y="5" width="${w - 16}" height="40" rx="2" fill="#7a5aff" opacity=".12" filter="url(#gl3)"/>`;
  s += slant(x0 + 2, w - 4, 150, z0 + 8, 99, z0 - 4, scr);
  // light from the screen on the deck
  s += slant(x0 + 2, w - 4, 95, z0 - 19, 99, z0 - 4, `<ellipse cx="${(w - 4) / 2}" cy="14" rx="26" ry="9" fill="#8a6aff" opacity=".25" filter="url(#gl3)"/>`);
  // the marquee: backlit art, a planet and the name
  let mq = `<rect width="${w - 4}" height="34" fill="#140a22"/><rect x="2" y="3" width="${w - 8}" height="27" rx="1" fill="#ff9a3a"/><rect x="2" y="3" width="${w - 8}" height="27" rx="1" fill="url(#mqSun)"/>`;
  mq += `<circle cx="14" cy="16" r="7.5" fill="#ffe0a0" stroke="${INK}" stroke-width=".5"/><ellipse cx="14" cy="16" rx="12" ry="2.6" fill="none" stroke="#fff6dc" stroke-width="1.1" transform="rotate(-14 14 16)"/>`;
  mq += `<path d="M2 24q10 -5 20 -2t20 -3t${w - 46} 2V30H2z" fill="#6a1a6a" opacity=".55"/>${[[30, 8], [38, 13], [46, 7], [52, 15], [24, 12]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r=".6" fill="#fff8e0"/>`).join('')}`;
  mq += `<rect x="2" y="3" width="${w - 8}" height="27" rx="1" fill="#ffb870" opacity=".55" filter="url(#gl3)"/><rect x="2" y="3" width="${w - 8}" height="9" fill="#fff" opacity=".18"/>`;
  s += front(x0 + 2, 188, z0 + 2, mq);
  // the right side panel (the one we see), with its art, then the T-molding light along its front edge
  const sidePts = prof.map(([dz, y]) => `${dz} ${188 - y}`).join('L');
  let side = `<clipPath id="upSide"><path d="M${sidePts}Z"/></clipPath><path d="M${sidePts}Z" fill="url(#sideP)"/><g clip-path="url(#upSide)"><path d="M-30 150L90 40V62L-30 172Z" fill="#ff4fd8" opacity=".85"/><path d="M-30 176L90 66V74L-30 184Z" fill="#4fe6ff" opacity=".85"/><path d="M-30 120L90 10V16L-30 126Z" fill="#ffcf3a" opacity=".7"/><path d="M0 0H${D}V188H0Z" fill="url(#hiH)"/></g><path d="M${sidePts}Z" fill="none" stroke="${INK}" stroke-width="1.2"/>`;
  s += sideFace(x1, z0, 188, side);
  s += neon3(prof.slice(0, 9).map(([dz, y]) => [x1 - .5, y, z0 + dz - .3]), '#4fe6ff', 1.3, .9);
  return s;
}

/* --- machine 2: The Daily Grab (claw machine) --- */
function claw() {
  const x0 = -120.4, x1 = -42.4, z0 = 540, z1 = 620, w = x1 - x0;
  let s = shadow(x0, x1, z0 - 16, z1);
  // the interior: the back panel and the floor of the prize bed (drawn first; everything else sits in front)
  s += front(x0 + 3, 178, z1 - 3, `<rect width="${w - 6}" height="82" fill="#3a1666"/><rect width="${w - 6}" height="82" fill="url(#clawBack)"/><circle cx="${(w - 6) / 2}" cy="34" r="22" fill="none" stroke="#ffb0f0" stroke-width=".8" opacity=".5"/><circle cx="${(w - 6) / 2}" cy="34" r="16" fill="none" stroke="#ffb0f0" stroke-width=".6" opacity=".35"/>${[...Array(9)].map((_, i) => `<path d="M${(w - 6) / 2} 34L${F((w - 6) / 2 + Math.cos(i * .7 - 2.6) * 60)} ${F(34 + Math.sin(i * .7 - 2.6) * 60)}" stroke="#fff" stroke-opacity=".06" stroke-width="3"/>`).join('')}`);
  s += poly([[x0 + 3, 96, z0 + 3], [x1 - 3, 96, z0 + 3], [x1 - 3, 96, z1 - 3], [x0 + 3, 96, z1 - 3]], '#2a1048');
  // gantry: two rails front-to-back, a cross bar, the carriage
  s += box(x0 + 4, x0 + 7, 172, 175, z0 + 6, z1 - 4, { front: 'url(#chromeV)', side: '#6a6488', top: false, sw: .6 });
  s += box(x1 - 7, x1 - 4, 172, 175, z0 + 6, z1 - 4, { front: 'url(#chromeV)', side: '#6a6488', top: false, sw: .6 });
  s += box(x0 + 4, x1 - 4, 170, 173, 583, 587, { front: 'url(#chromeV)', top: false, side: false, sw: .6 });
  const cx = (x0 + x1) / 2;
  s += box(cx - 5, cx + 5, 164, 171, 580, 590, { front: '#2a2638', side: '#1a1724', top: false, sw: .6 });
  // the pile of cards (Ark Nova cards), heaped and leaning, back layers in shadow; plush tucked in
  const r = rng(21); let pile = '';
  const layers = [[0, 46, 30, .5], [1, 50, 25, .38], [2, 54, 19, .24], [3, 56, 13, .1], [4, 58, 7, 0]];
  let ci = 0;
  for (const [L, n, top, shade] of layers) {
    const cnt = 11 - L;
    for (let i = 0; i < cnt; i++) {
      const t = (i + .5) / cnt, x = 6 + t * (w - 12) + (r() - .5) * 4, hump = Math.sin(t * Math.PI), y = 76 - hump * (top + 4) + L * 3 + r() * 3;
      pile += card(CARDS[ci++ % CARDS.length], x, y, 12.5 - L * .4, (t - .5) * 70 + (r() - .5) * 26, (r() - .5) * 18, shade);
    }
  }
  pile += `<ellipse cx="${w / 2}" cy="40" rx="30" ry="22" fill="#ff9ad8" opacity=".14" filter="url(#gl8)" style="mix-blend-mode:screen"/>`;
  s += front(x0 + 3, 178, 586, pile);
  // the prize chute: a clear acrylic box with a chrome rim at the front left
  const ch = (z) => [[x0 + 4, 96, z], [x0 + 26, 96, z], [x0 + 26, 122, z], [x0 + 4, 122, z]];
  s += poly([[x0 + 4, 122, z0 + 4], [x0 + 26, 122, z0 + 4], [x0 + 26, 122, z0 + 26], [x0 + 4, 122, z0 + 26]], '#ffd8ff', `opacity=".22" ${ink(.6, '#fff')}`);
  s += poly(ch(z0 + 4), 'url(#glassTint)', ink(.7, '#f0e0ff'));
  s += front(x0 + 4, 122, z0 + 4, `<rect width="22" height="2" fill="url(#chromeV)"/><rect x="0" y="5" width="22" height="3" fill="#ff4fd8" opacity=".8"/><rect x="0" y="0" width="22" height="26" fill="url(#glassSt)"/>`);
  // the claw: a cable, a chrome hub, three prongs; a soft spot of light below it
  s += front(cx - 20, 171, 585, `<path d="M20 0V18" stroke="#d8d4e8" stroke-width=".55"/><path d="M20 0V18" stroke="#000" stroke-width=".2" stroke-dasharray=".6 .6" opacity=".5"/><rect x="16" y="17" width="8" height="5" rx="1.4" fill="url(#chromeH)" stroke="${INK}" stroke-width=".5"/><ellipse cx="20" cy="22.6" rx="5.6" ry="1.8" fill="url(#chromeV)" stroke="${INK}" stroke-width=".5"/><path d="M16 23q-6 4 -5 11l2 2.4M24 23q6 4 5 11l-2 2.4M20 24v12l1.8 2" fill="none" stroke="${INK}" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/><path d="M16 23q-6 4 -5 11l2 2.4M24 23q6 4 5 11l-2 2.4M20 24v12l1.8 2" fill="none" stroke="url(#chromeH)" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/><path d="M15.4 24q-4.6 3 -4 9" fill="none" stroke="#fff" stroke-width=".4" opacity=".8"/>`);
  // the inner LED strip along the top front, lighting the bed
  s += neon3([[x0 + 4, 175.5, z0 + 5], [x1 - 4, 175.5, z0 + 5]], '#ffe6ff', 1.2, .9);
  // the right side glass and its frame
  s += poly([[x1, 96, z0 + 2], [x1, 178, z0 + 2], [x1, 178, z1], [x1, 96, z1]], 'url(#glassTint)', ink(.8));
  s += sideFace(x1, z0 + 2, 178, `<rect width="${z1 - z0 - 2}" height="82" fill="url(#glassSt)" opacity=".8"/>`);
  s += box(x1 - 2.5, x1, 96, 178, z1 - 3, z1, { front: '#1a1428', side: '#120e1c', top: false, sw: .6 });
  // the base cabinet
  s += box(x0, x1, 0, 96, z0, z1, { front: 'url(#cabP)', side: 'url(#sideP)', top: false });
  let base = `<rect width="${w}" height="96" fill="url(#hexP)"/><rect width="${w}" height="3" fill="url(#chromeV)"/>`;
  base += `<rect x="16" y="7" width="${w - 32}" height="22" rx="3" fill="#0c0618" stroke="#3a2a5a" stroke-width=".8"/><rect x="16" y="7" width="${w - 32}" height="9" rx="3" fill="#fff" opacity=".06"/>`;
  base += neonC(w / 2, 15, 'GRAB 4', 7, '#4fe6ff', 'AHead', .38, .8, .85);
  for (let i = 0; i < 4; i++) { const cx = w / 2 - 7.5 + i * 5; base += `<rect x="${F(cx - 1.6)}" y="21.4" width="3.2" height="4.4" rx=".5" fill="#ff9ad8" opacity=".45" filter="url(#gl1)"/><rect x="${F(cx - 1.6)}" y="21.4" width="3.2" height="4.4" rx=".5" fill="#ffd8f2" stroke="#ff6ad8" stroke-width=".3"/>`; }
  // prize door: a recessed opening with a smoked flap
  base += `<rect x="8" y="34" width="26" height="30" rx="2" fill="url(#chromeV)" stroke="${INK}" stroke-width=".7"/><rect x="10" y="36" width="22" height="26" rx="1.2" fill="#07040e"/><path d="M10.5 37h21v15q-10.5 4 -21 0z" fill="#4a3a6a" opacity=".85" stroke="#8a7aaa" stroke-width=".4"/><path d="M12 38.5l5 10" stroke="#fff" stroke-width=".6" opacity=".35"/><rect x="10" y="57" width="22" height="5" fill="#ff4fd8" opacity=".35"/>`;
  
  base += grille(42, 34, 32, 30, 1.6, .5) + `<rect x="0" y="86" width="${w}" height="10" fill="#0d0a14"/>`;
  s += front(x0, 96, z0, base);
  s += neon3([[x0, 87, z0 - .5], [x1, 87, z0 - .5]], '#38e6ff', 1.4, .9);
  s += neon3([[x1 + .2, 2, z0 + .2], [x1 + .2, 94, z0 + .2]], '#ff4fd8', 1, .8);
  // the control ledge with a joystick and the grab button
  s += box(x0 + 3, x1 - 3, 90, 97, z0 - 16, z0, { front: '#1a1028', side: '#120a1e', top: '#2e1a52' });
  s += front(x0 + 3, 97, z0 - 16, `<rect width="${w - 6}" height="2" fill="url(#chromeV)"/>`);
  s += front(x0 + 18, 112, z0 - 9, joystick(0, 15, 1.8, '#e8345a'));
  s += slant(x0 + 3, w - 6, 97, z0 - 16, 97, z0, `<ellipse cx="58" cy="8" rx="7" ry="6" fill="#0b0812"/><ellipse cx="58" cy="7.2" rx="5.8" ry="5" fill="url(#chromeV)"/><ellipse cx="58" cy="6.4" rx="4.6" ry="4" fill="#7cff6a"/><ellipse cx="58" cy="6.4" rx="7" ry="6" fill="#7cff6a" opacity=".4" filter="url(#gl1)"/><ellipse cx="56.4" cy="4.8" rx="1.6" ry="1" fill="#fff" opacity=".85"/>`);
  s += front(x0 + 3, 105, z0 - 8, `<path d="M56 3.5a4.8 2.2 0 0 0 9.6 0V7a4.8 2.2 0 0 1 -9.6 0z" fill="#3aa83a"/><ellipse cx="60.8" cy="3.5" rx="4.8" ry="2.2" fill="#9aff8a"/><ellipse cx="59.4" cy="2.9" rx="1.6" ry=".6" fill="#fff" opacity=".9"/><ellipse cx="60.8" cy="3.5" rx="8" ry="4" fill="#7cff6a" opacity=".3" filter="url(#gl1)"/>`);
  // front glass, the corner posts with their light
  s += front(x0 + 3, 178, z0 + 2, `<rect width="${w - 6}" height="82" fill="url(#glassTint)"/><rect width="${w - 6}" height="82" fill="url(#glassSt)"/><path d="M4 80L18 2" stroke="#fff" stroke-width=".5" opacity=".2"/><rect width="${w - 6}" height="82" fill="none" stroke="#e8dcff" stroke-opacity=".35" stroke-width=".4"/>`);
  for (const px of [x0, x1 - 3]) s += box(px, px + 3, 96, 178, z0, z0 + 3, { front: '#1a1428', side: '#120e1c', top: false, sw: .7 });
  s += neon3([[x0 + 1.5, 97, z0 - .4], [x0 + 1.5, 177, z0 - .4]], '#ff4fd8', 1.2, 1) + neon3([[x1 - 1.5, 97, z0 - .4], [x1 - 1.5, 177, z0 - .4]], '#ff4fd8', 1.2, 1);
  // the canopy and its marquee with chaser bulbs
  s += box(x0 - 2, x1 + 2, 178, 206, z0 - 4, z1, { front: '#1a0e30', side: 'url(#sideP)', top: false });
  let mq = `<rect x="3" y="3" width="${w - 2}" height="22" rx="2" fill="#2a0a4a" stroke="${INK}" stroke-width=".7"/><rect x="5" y="5" width="${w - 6}" height="18" rx="1.4" fill="url(#mqClaw)"/>`;
  { const a = measure('The Daily', 'AFred', 7.2), b = measure('GRAB', 'AHead', 11, .6), gap = 2.4, tw = a.L + a.R + gap + b.L + b.R, gx = (w + 2) / 2 + 1 - tw / 2, cy = 14, by = F(cy + (b.A - b.D) / 2);
    mq += litText(F(gx + a.L), by, 'The Daily', 7.2, '#ffe6a0', 'AFred', 'start', 0, .5) + neonText(F(gx + a.L + a.R + gap + b.L), by, 'GRAB', 11, '#4fe6ff', 'AHead', .45, 'start', .6, .9); }
  for (let i = 0; i < 17; i++) mq += bulb(F(3 + i * (w - 2) / 16), 1.4, .9, i % 2 ? '#ffe6a0' : '#ff9ad8');
  for (let i = 0; i < 17; i++) mq += bulb(F(3 + i * (w - 2) / 16), 26.6, .9, i % 2 ? '#ff9ad8' : '#ffe6a0');
  s += front(x0 - 2, 206, z0 - 4, mq);
  s += neon3([[x0 - 2, 178.3, z0 - 4.3], [x1 + 2, 178.3, z0 - 4.3]], '#ff4fd8', 1.1, .8);
  return s;
}

/* --- machine 3: Emu Derby (the game Who will win?; the marquee says only EMU DERBY, the hover caption the game's name) --- */
function derby() {
  const x0 = -22.5, x1 = 55.5, z0 = 540, z1 = 615, w = x1 - x0;
  let s = shadow(x0, x1, z0 - 20, z1);
  s += box(x0, x1, 0, 100, z0, z1, { front: 'url(#cabP)', top: false });
  let low = `<rect width="${w}" height="100" fill="url(#hexP)"/>`;
  low += grille(5, 18, 17, 44, 1.6, .5) + grille(w - 22, 18, 17, 44, 1.6, .5);
  low += `<rect x="26" y="18" width="30" height="44" rx="2" fill="#160c28" stroke="${INK}" stroke-width=".6"/>` + coinSlot(38, 28) + `<rect x="0" y="66" width="${w}" height="34" fill="#1d1036"/>${vents(14, 76, w - 28, 8, 1.9)}`;
  s += front(x0, 100, z0, low);
  s += neon3([[x0, 3, z0 - .4], [x1, 3, z0 - .4]], '#7cff6a', 1.4, .9);
  s += box(x0, x1, 100, 172, z0 + 4, z1, { front: '#160c28', side: false, top: false });
  // the button deck: a slanted panel with three big domes, their names on the lip
  s += box(x0 + 2, x1 - 2, 92, 100, z0 - 20, z0, { front: '#1a1028', side: false, top: false });
  s += front(x0 + 2, 100, z0 - 20, `<rect width="${w - 4}" height="8" fill="#140a22"/><rect width="${w - 4}" height="1.2" fill="url(#chromeV)"/><path d="M0 4.5H${w - 4}" stroke="#7cff6a" stroke-width=".6" opacity=".6"/>`);
  s += slant(x0 + 2, w - 4, 100, z0 - 20, 106, z0 - 2, `<rect width="${w - 4}" height="19" fill="#241640"/><rect width="${w - 4}" height="19" fill="url(#hiV)" opacity=".6"/>`);
  for (const [x, c] of [[14, '#ff3a5a'], [(w - 4) / 2, '#d8c8ff'], [w - 18, '#3a8aff']]) s += front(x0 + 2, 110, z0 - 11, `<ellipse cx="${x}" cy="8.6" rx="7.2" ry="2.6" fill="#0b0812"/><ellipse cx="${x}" cy="8" rx="6.6" ry="2.3" fill="url(#chromeV)" stroke="${INK}" stroke-width=".4"/><path d="M${F(x - 5.6)} 7.8a5.6 5.6 0 0 1 11.2 0a5.6 1.8 0 0 1 -11.2 0z" fill="${c}" stroke="${INK}" stroke-width=".45"/><path d="M${F(x - 5.6)} 7.8a5.6 5.6 0 0 1 11.2 0" fill="url(#ballSh)"/><ellipse cx="${F(x - 2)}" cy="4.2" rx="1.6" ry=".9" fill="#fff" opacity=".85"/><ellipse cx="${x}" cy="5" rx="8" ry="5" fill="${c}" opacity=".35" filter="url(#gl1)"/>`);
  // monitor housing, screen and the race
  let scr = `<rect width="${w - 8}" height="54" rx="2.5" fill="#05030a"/><rect x="2.5" y="2.5" width="${w - 13}" height="49" rx="1.5" fill="url(#raceSky)"/>`;
  
  // crowd stand and bunting
  for (let i = 0; i < 26; i++) scr += `<circle cx="${F(5 + i * 2.6)}" cy="${F(13 + (i % 3) * .5)}" r="1" fill="${['#ff6ad8', '#ffcf3a', '#4fe6ff', '#7cff6a', '#c8b8ef'][i % 5]}" opacity=".75"/>`;
  scr += `<path d="M2.5 16H${w - 10.5}" stroke="#fff" stroke-opacity=".5" stroke-width=".3"/>`;
  const lane = (y, c) => { let l = `<rect x="2.5" y="${y}" width="${w - 13}" height="14" fill="${c}"/><rect x="2.5" y="${y}" width="${w - 13}" height="14" fill="url(#hiV)" opacity=".5"/>`; for (let i = 0; i < 12; i++) l += `<rect x="${F(6 + i * 5.6)}" y="${F(y + 9.6)}" width="2.4" height=".4" fill="#fff" opacity=".22"/>`; return l; };
  // a running emu, side on, facing right: shaggy body, tail plume, long neck, beak, legs mid-stride
  const runner = (ex, ey, col, dark) => `<g transform="translate(${F(ex)} ${F(ey)})" stroke="#140a1e" stroke-width=".28" stroke-linejoin="round" stroke-linecap="round"><path d="M-.6 -4.4L-2.4 -2.2L-4.2 -.6M-4.2 -.6h-1.1" fill="none" stroke="${dark}" stroke-width=".6"/><path d="M.8 -4.4L2.6 -2.4L2.9 0M2.9 0h1.3" fill="none" stroke="${dark}" stroke-width=".6"/><path d="M-4.6 -6.4Q-6.4 -7.6 -6.8 -6Q-5.6 -5.6 -4.8 -5.2ZM-4.2 -5.4Q-4.6 -8.6 -.6 -9Q3.2 -9.2 3.8 -6.6Q3.6 -4.2 .2 -3.9Q-3.4 -3.8 -4.2 -5.4Z" fill="${col}"/><path d="M-3 -4.4l.5 .8.4 -.8.5 .8.4 -.8.5 .8.4 -.8.5 .8.4 -.8" fill="none" stroke="${dark}" stroke-width=".22"/><path d="M2.6 -8.2Q3.4 -10.6 4 -12.2Q4.6 -13.2 5.6 -12.8L7.4 -12.5L5.8 -12Q5.2 -11.6 5 -10.4Q4.6 -8.6 3.8 -7.2Z" fill="${col}"/><circle cx="5.3" cy="-12.65" r=".26" fill="#140a1e" stroke="none"/><path d="M-1.6 -7.8q1.6 -.6 3.2 0" fill="none" stroke="#fff" stroke-width=".3" opacity=".6"/></g>`;
  scr += lane(18, '#8a1a3a') + lane(33, '#1a3a8a');
  scr += runner(6 + .62 * (w - 26), 31, '#ff8a96', '#b8303e') + runner(6 + .55 * (w - 26), 46, '#7ac4ff', '#2a5ab8');
  scr += `<path d="M${F(6 + .62 * (w - 26) - 9)} 29.6h-5M${F(6 + .62 * (w - 26) - 10)} 27.6h-3.4M${F(6 + .55 * (w - 26) - 9)} 44.6h-5M${F(6 + .55 * (w - 26) - 10)} 42.6h-3.4" stroke="#fff" stroke-width=".4" opacity=".45" stroke-linecap="round"/>`;
  scr += `<g>${[...Array(10)].map((_, i) => `<rect x="${w - 17}" y="${18 + i * 2.9}" width="1.4" height="1.4" fill="${i % 2 ? '#fff' : '#000'}"/><rect x="${w - 15.6}" y="${18 + i * 2.9 + 1.45}" width="1.4" height="1.4" fill="${i % 2 ? '#fff' : '#000'}"/>`).join('')}</g>`;
  scr += `<rect x="2.5" y="48" width="${w - 13}" height="3.5" fill="#120a2a"/>`;
  scr += `<rect x="2.5" y="2.5" width="${w - 13}" height="49" rx="1.5" fill="url(#glassSt)"/><rect width="${w - 8}" height="54" rx="2.5" fill="none" stroke="#3a2a5a" stroke-width="1"/>`;
  s += slant(x0 + 4, w - 8, 163, z0 + 12, 108, z0 + 5, scr);
  s += slant(x0 + 2, w - 4, 100, z0 - 20, 106, z0 - 2, `<ellipse cx="${(w - 4) / 2}" cy="15" rx="30" ry="9" fill="#ff6a9a" opacity=".2" filter="url(#gl3)"/>`);
  // the visor over the screen, the frame lights
  s += box(x0 - 1, x1 + 1, 163, 172, z0 - 4, z0 + 8, { front: '#2a1650', top: false, side: false, bottom: '#120a22' });
  s += neon3([[x0 + .8, 100, z0 + 3.6], [x0 + .8, 163, z0 + 3.6]], '#7cff6a', 1.1, .8) + neon3([[x1 - .8, 100, z0 + 3.6], [x1 - .8, 163, z0 + 3.6]], '#7cff6a', 1.1, .8);
  // the marquee and its crest of bulbs
  s += box(x0 - 2, x1 + 2, 172, 196, z0 - 4, z1, { front: '#1a0e30', side: false, top: false });
  let mq = `<rect x="3" y="2.5" width="${w - 2}" height="19" rx="2" fill="#2a0a4a" stroke="${INK}" stroke-width=".7"/><rect x="5" y="4.5" width="${w - 6}" height="15" rx="1.4" fill="url(#mqDerby)"/>`;
  mq += neonC((w + 4) / 2, 12, 'EMU DERBY', 8.4, '#ffe23a', 'AHead', .42, .8, .9);
  s += front(x0 - 2, 196, z0 - 4, mq);
  let crest = `<path d="M0 22Q${(w + 4) / 2} -6 ${w + 4} 22Z" fill="#1a0e30" stroke="${INK}" stroke-width=".8"/><path d="M4 20Q${(w + 4) / 2} -1 ${w} 20" fill="none" stroke="#2a1650" stroke-width="4"/>`;
  for (let i = 0; i <= 16; i++) { const t = i / 16, x = 4 + t * (w - 4), y = 20 - Math.sin(t * Math.PI) * 10.6 - (1 - Math.sin(t * Math.PI)) * 0; crest += bulb(F(x), F(y), .95, i % 2 ? '#ffe23a' : '#7cff6a'); }
  s += front(x0 - 2, 214, z0 - 2, crest);
  return s;
}

/* --- machine 4: the Ark Nova slot machine (no game yet) --- */
function slot() {
  const x0 = 85, x1 = 151, z0 = 540, z1 = 612, w = x1 - x0;
  let s = shadow(x0, x1, z0 - 16, z1);
  // left side face (we see it): dark metal with a chrome edge and a light strip
  s += box(x0, x1, 0, 172, z0, z1, { front: '#1c1830', side: 'url(#sideD)', top: false });
  s += sideFace(x0, z0, 172, `<rect width="${z1 - z0}" height="172" fill="url(#sideD)"/><rect x="3" y="20" width="${z1 - z0 - 6}" height="128" rx="3" fill="#241f34" stroke="#3a3450" stroke-width=".8"/><path d="M8 40H${z1 - z0 - 8}M8 120H${z1 - z0 - 8}" stroke="#7cff6a" stroke-width="1" opacity=".35"/><rect width="${z1 - z0}" height="172" fill="url(#hiH)"/>`);
  s += neon3([[x0 - .3, 6, z0 + .4], [x0 - .3, 168, z0 + .4]], '#7cff6a', 1.2, .9);
  // belly: zoo art behind glass, the payout tray
  let belly = `<rect width="${w}" height="64" fill="#14101e"/><rect x="4" y="4" width="${w - 8}" height="30" rx="2" fill="url(#zooG)" stroke="${INK}" stroke-width=".6"/>`;
  belly += `<path d="M4 26q8 -6 16 -1t16 -3t16 2t${w - 60} -2V34H4z" fill="#1e5a2a" opacity=".8"/><path d="M10 25q2 -10 4 -12q2 2 1 12zM50 24q3 -12 6 -14q1 4 -2 14z" fill="#2a7a3a"/>`;
  belly += `<circle cx="${w - 18}" cy="12" r="4" fill="#fff6c8" opacity=".9"/><rect x="4" y="4" width="${w - 8}" height="30" rx="2" fill="url(#glassSt)"/>`;
  belly += `<rect x="0" y="58" width="${w}" height="6" fill="#0b0812"/>`;
  s += front(x0, 64, z0, belly);
  s += neon3([[x0, 2, z0 - .4], [x1, 2, z0 - .4]], '#ffcf3a', 1.3, .8);
  s += box(x0 + 8, x1 - 8, 12, 26, z0 - 12, z0, { front: 'url(#chromeV)', side: '#8a84a6', top: '#2a2638', sw: .7 });
  s += poly([[x0 + 10, 26, z0 - 10], [x1 - 10, 26, z0 - 10], [x1 - 10, 26, z0 - 1], [x0 + 10, 26, z0 - 1]], '#07040e');
  // the button panel: three lit buttons with their names
  s += box(x0 + 1, x1 - 1, 60, 66, z0 - 14, z0, { front: '#1a1028', side: false, top: false });
  s += slant(x0 + 1, w - 2, 72, z0, 66, z0 - 14, `<rect width="${w - 2}" height="15.2" fill="#241640"/><rect width="${w - 2}" height="15.2" fill="url(#hiV)" opacity=".5"/>`);
  const btn = (x, bw, c, t) => `<rect x="${x}" y="2.4" width="${bw}" height="9.6" rx="1.4" fill="#0b0812"/><rect x="${x + .6}" y="2.8" width="${bw - 1.2}" height="8.4" rx="1.1" fill="${c}"/><rect x="${x + .6}" y="2.8" width="${bw - 1.2}" height="3.2" rx="1" fill="#fff" opacity=".35"/><rect x="${x}" y="2.4" width="${bw}" height="9.6" rx="1.4" fill="${c}" opacity=".45" filter="url(#gl1)"/>`;
  s += front(x0 + 1, 74.6, z0 - 7, btn(4, 16, '#ffcf3a', '') + btn(23, 18, '#4fe6ff', '') + btn(44, 18, '#7cff6a', ''));
  // credit / bet / win readouts
  s += front(x0, 82, z0, `<rect width="${w}" height="12" fill="#14101e"/><rect x="3" y="4" width="${w - 6}" height="2.4" rx="1" fill="url(#chromeV)"/>`);
  // the reels behind a chrome window
  const B = ['b_Africa', 'b_Predator', 'b_Bird', 'b_Asia', 'b_Primate', 'b_Reptile', 'b_Europe', 'b_Herbivore', 'b_SeaAnimal'];
  let reels = `<rect width="${w}" height="44" fill="#14101e"/><rect x="3" y="2" width="${w - 6}" height="40" rx="3" fill="url(#chromeV)" stroke="${INK}" stroke-width=".7"/><rect x="5.5" y="4.5" width="${w - 11}" height="35" rx="1.6" fill="#05030a"/>`;
  for (let i = 0; i < 3; i++) {
    const rx = 7 + i * 18.4, rw = 17;
    reels += `<rect x="${rx}" y="5.5" width="${rw}" height="33" fill="#f6f0ff"/>`;
    reels += `<clipPath id="reel${i}"><rect x="${rx}" y="5.5" width="${rw}" height="33"/></clipPath><g clip-path="url(#reel${i})">`;
    // three symbols on a drum of radius 17: each sits at its angle, squashed by the curve and slid toward the edges
    for (let j = -1; j <= 1; j++) { const k = B[(i * 3 + j + 5) % B.length], a = j * 40 * Math.PI / 180, cy = 22 + 17 * Math.sin(a), h = 10.5 * Math.cos(a); reels += ASSET[k] ? `<image href="${ASSET[k]}" x="${F(rx + rw / 2 - 5.25)}" y="${F(cy - h / 2)}" width="10.5" height="${F(h)}" preserveAspectRatio="none"/>` : ''; }
    reels += `</g>`;
    reels += `<rect x="${rx}" y="5.5" width="${rw}" height="33" fill="url(#reelSh)"/><rect x="${rx}" y="5.5" width="${rw}" height="33" fill="none" stroke="${INK}" stroke-width=".4"/>`;
  }
  reels += `<path d="M5.5 22H${w - 5.5}" stroke="#ff3a5a" stroke-width=".6"/><path d="M4 22l2.4 -1.6v3.2zM${w - 4} 22l-2.4 -1.6v3.2z" fill="#ff3a5a"/><rect x="5.5" y="4.5" width="${w - 11}" height="35" rx="1.6" fill="url(#glassSt)"/>`;
  s += front(x0, 126, z0, reels);
  // the topper: ARK NOVA lit sign with a leaf border, a beacon dome
  s += box(x0 - 2, x1 + 2, 126, 164, z0 - 4, z0 + 30, { front: '#14301e', side: '#0e2214', top: false });
  let top = `<rect x="2" y="2" width="${w}" height="34" rx="2.4" fill="#0b2214" stroke="${INK}" stroke-width=".7"/><rect x="4" y="4" width="${w - 4}" height="30" rx="1.6" fill="url(#zooTop)"/>`;
  const rl = rng(8);
  for (let i = 0; i < 18; i++) { const x = 6 + i * (w - 8) / 17, y = i % 2 ? 6 : 32; top += `<path d="M${F(x)} ${y}q2 -1.6 3.6 0q-2 1.6 -3.6 0z" fill="#9aff8a" opacity=".55" transform="rotate(${F(rl() * 40 - 20)} ${F(x)} ${y})"/>`; }
  top += `<g transform="translate(${(w + 4) / 2} 19)">${neon('M-5 4.6C-5 .6 -2.6 -1 0 -1C2.6 -1 5 .6 5 4.6C5 7 2.6 7.6 0 6.6C-2.6 7.6 -5 7 -5 4.6Z', '#ffe23a', .75, .9)}${[[-7.2, -2.4], [-2.6, -6.4], [2.6, -6.4], [7.2, -2.4]].map(([px, py]) => neon(`M${px} ${py - 2.1}a2.1 2.6 0 1 0 .01 0Z`, '#ffe23a', .7, .9)).join('')}</g>`;
  for (let i = 0; i < 12; i++) top += bulb(F(4 + i * (w - 4) / 11), 2.4, .75, '#ffe23a');
  s += front(x0 - 2, 164, z0 - 4, top);
  s += front(x0 + w / 2 - 10, 176, z0 + 6, `<rect x="2" y="9" width="16" height="3.4" rx=".6" fill="url(#chromeV)" stroke="${INK}" stroke-width=".5"/><path d="M3.6 9a6.4 6.4 0 0 1 12.8 0z" fill="#ffb03a" stroke="${INK}" stroke-width=".5"/><path d="M3.6 9a6.4 6.4 0 0 1 12.8 0z" fill="url(#ballSh)"/><ellipse cx="10" cy="6" rx="9" ry="6" fill="#ffb03a" opacity=".45" filter="url(#gl3)"/><ellipse cx="8" cy="5" rx="1.8" ry="1.1" fill="#fff" opacity=".85"/>`);
  // the lever on the left side (the side we see), on a chrome hub
  s += box(x0 - 4, x0, 88, 102, 562, 572, { front: '#2a2638', side: '#3a3548', top: '#4a4658', sw: .6 });
  s += front(x0 - 12, 160, 562, `<circle cx="8.4" cy="65" r="4.2" fill="url(#chromeR)" stroke="${INK}" stroke-width=".6"/><path d="M8.4 65L4.6 14" stroke="${INK}" stroke-width="2.6" stroke-linecap="round"/><path d="M8.4 65L4.6 14" stroke="url(#chromeH)" stroke-width="1.6" stroke-linecap="round"/><circle cx="4.4" cy="11.4" r="3.8" fill="#e8345a" stroke="${INK}" stroke-width=".6"/><circle cx="4.4" cy="11.4" r="3.8" fill="url(#ballSh)"/><ellipse cx="3.2" cy="10" rx="1.2" ry=".8" fill="#fff" opacity=".9"/>`);
  return s;
}

/* --- machine 5: the pinball, standing out into the room --- */
function pinball() {
  // full size (62 x 130 cm), turned 10.0 deg about its middle so its front swings toward the room's centre: less of its side shows
  const P0 = P, YAW = 10.0 * Math.PI / 180, x0 = -319.0, x1 = x0 + 62, zf = 490, zb = 620, w = x1 - x0, pcx = (x0 + x1) / 2, pcz = (zf + zb) / 2;
  P = (x, y, z) => { const dx = x - pcx, dz = z - pcz; return P0(pcx + dx * Math.cos(YAW) - dz * Math.sin(YAW), y, pcz + dx * Math.sin(YAW) + dz * Math.cos(YAW)); };
  try { return '<g id="pinball">' + pinballDrawn(x0, x1, zf, zb, w) + '</g>'; } finally { P = P0; }
}
function pinballDrawn(x0, x1, zf, zb, w) {
  const sx = x0 > CAMX ? x0 : x1, out = x0 > CAMX ? -1 : 1;   // the side face we see, and which way is outward
  const yb = (z) => 64 + (z - zf) / (zb - zf) * 8;          // cabinet bottom
  const yt = (z) => 92 + (z - zf) / (zb - zf) * 14;         // top of the side rails
  const pf = (u, v) => { const z = zf + 4 + v, y = yt(z) - 3.2; return P(x0 + 3 + u, y, z); };
  const pp = (pts) => 'M' + pts.map(([u, v]) => pt(pf(u, v))).join('L');
  const ell = (u, v, r) => { const c = pf(u, v), a = pf(u + r, v), b = pf(u, v + r); return [c[0], c[1], Math.abs(a[0] - c[0]), Math.abs(b[1] - c[1])]; };
  const W = w - 6, L = zb - zf - 22;
  let s = shadow(x0, x1, zf, zb);
  // legs (back first)
  const leg = (x, z) => { const top = yb(z); return box(x - 1.6, x + 1.6, 3, top, z - 1.6, z + 1.6, { front: 'url(#chromeH)', side: '#8a84a6', top: false, sw: .6 }) + box(x - 3, x + 3, 0, 3, z - 3, z + 3, { front: '#2a2638', side: '#1a1724', top: '#4a4658', sw: .6 }) + box(x - 2.6, x + 2.6, top - 10, top, z - 2, z + 2.2, { front: '#3a3548', side: '#2a2638', top: false, sw: .5 }) + front(x - 2.6, top - 2, z - 2.1, screw(1.3, 4, .5) + screw(3.9, 4, .5)); };
  s += leg(x0 + 4, zb - 4) + leg(x1 - 4, zb - 4);
  // the cabinet side facing us, with its art, the front with the coin door
  const sideOutline = [[0, 92 - 92], [zb - zf, 92 - 106]];
  let sd = `<clipPath id="pbSide"><path d="M0 0L${zb - zf} -14V${72 - 106 + 14 + 28}L0 28Z"/></clipPath>`;
  s += poly([[sx, yb(zf), zf], [sx, yt(zf), zf], [sx, yt(zb), zb], [sx, yb(zb), zb]], 'url(#pbSideG)', ink(1.2));
  { const sp = (u, v) => [sx, yt(zf) - v, zf + u], L = zb - zf;          // u along the side from the front, v down from the front top
    s += poly([sp(0, 18), sp(L, 0), sp(L, 6), sp(0, 24)], '#7cff6a', 'opacity=".85"') + poly([sp(0, 24), sp(L, 6), sp(L, 8.5), sp(0, 26.5)], '#ffcf3a', 'opacity=".85"');
    for (let i = 0; i < 14; i++) { const u = 10 + i * 8.4, v = 6 - i * .9 + (i % 3) * 1.6, c = P(...sp(u, v)), k = f / (zf + u) * .55; s += `<path d="M${F(c[0])} ${F(c[1] - 2 * k)}l${F(.5 * k)} ${F(1.5 * k)} ${F(1.5 * k)} ${F(.5 * k)} ${F(-1.5 * k)} ${F(.5 * k)} ${F(-.5 * k)} ${F(1.5 * k)} ${F(-.5 * k)} ${F(-1.5 * k)} ${F(-1.5 * k)} ${F(-.5 * k)} ${F(1.5 * k)} ${F(-.5 * k)}z" fill="#fff" opacity=".75"/>`; }
    s += poly([[sx, yb(zf), zf], [sx, yt(zf), zf], [sx, yt(zb), zb], [sx, yb(zb), zb]], 'url(#hiH)', 'opacity=".6"'); }
  s += neon3([[sx + out * .2, yt(zf) - .4, zf], [sx + out * .2, yt(zb) - .4, zb]], '#ff4fd8', 1.1, .9);
  // flipper button on the side
  s += plane([sx + out * .4, yt(zf) - 8, zf + 6], [0, 0, 1], [0, -1, 0], 10, 10, `<ellipse cx="2" cy="2" rx="2.2" ry="2.2" fill="#ff3a5a" stroke="${INK}" stroke-width=".5"/><ellipse cx="1.4" cy="1.4" rx=".8" ry=".6" fill="#fff" opacity=".8"/>`);
  s += box(x0, x1, yb(zf), yt(zf), zf, zf + 2, { front: '#1c1430', side: false, top: false });
  let fr = `<rect width="${w}" height="28" fill="#1c1430"/><rect x="${w / 2 - 14}" y="6" width="28" height="19" rx="1.6" fill="url(#chromeV)" stroke="${INK}" stroke-width=".6"/><rect x="${w / 2 - 12}" y="8" width="24" height="15" rx="1" fill="#14101e"/>` + coinSlot(w / 2 - 8, 10) + coinSlot(w / 2 + 2, 10);
  fr += `<circle cx="8" cy="12" r="2.6" fill="url(#chromeV)" stroke="${INK}" stroke-width=".5"/><circle cx="8" cy="12" r="1.9" fill="#ffe23a"/><circle cx="8" cy="12" r="3.4" fill="#ffe23a" opacity=".4" filter="url(#gl1)"/>`;
  s += front(x0, yt(zf), zf, fr);
  // the playfield under the glass
  let pfd = `<path d="${pp([[0, 0], [W, 0], [W, L], [0, L]])}Z" fill="url(#pfG)"/>`;
  const r = rng(17);
  for (let i = 0; i < 26; i++) { const e = ell(4 + r() * (W - 8), 6 + r() * (L - 12), .9); pfd += `<ellipse cx="${F(e[0])}" cy="${F(e[1])}" rx="${F(e[2])}" ry="${F(e[3])}" fill="${['#7cff6a', '#ffcf3a', '#ff6ad8', '#4fe6ff'][i % 4]}" opacity=".85"/>`; }
  // the centre ring, lit inserts, arrows
  { const e = ell(W / 2, 40, 13); pfd += `<ellipse cx="${F(e[0])}" cy="${F(e[1])}" rx="${F(e[2])}" ry="${F(e[3])}" fill="#2ec8f0" opacity=".75"/><ellipse cx="${F(e[0])}" cy="${F(e[1])}" rx="${F(e[2] * .7)}" ry="${F(e[3] * .7)}" fill="#bff6ff"/>`; for (let i = 0; i < 14; i++) { const a = i / 14 * Math.PI * 2, q = ell(W / 2 + Math.cos(a) * 11, 40 + Math.sin(a) * 11, .9); pfd += `<ellipse cx="${F(q[0])}" cy="${F(q[1])}" rx="${F(q[2])}" ry="${F(q[3])}" fill="${i % 3 ? '#ff8a2a' : '#ffe23a'}"/>`; } }
  for (const [u, v, c] of [[W / 2 - 4, 22, '#ff3a5a'], [W / 2 - 4, 26, '#ffcf3a'], [10, 40, '#4fe6ff'], [W - 16, 44, '#7cff6a'], [W / 2 - 4, 58, '#ff6ad8']]) pfd += `<path d="${pp([[u - 2.6, v], [u + 2.6, v], [u, v + 4]])}Z" fill="${c}"/>`;
  for (let i = 0; i < 4; i++) pfd += `<path d="${pp([[W - 20 + i * 3, 64 - i * 1.2], [W - 18 + i * 3, 64 - i * 1.2]])}" stroke="#ffe23a" stroke-width="2.2"/>`;
  // plunger lane, top arch rail, guides
  pfd += `<path d="${pp([[W - 6, 0], [W - 6, L - 18]])}" stroke="#d8d4e8" stroke-width="1.4" fill="none"/><path d="${pp([[W - 6, L - 18], [W - 10, L - 8], [W - 20, L - 3], [20, L - 3], [8, L - 10], [3, L - 22], [3, 20]])}" stroke="url(#chromeH)" stroke-width="2" fill="none"/>`;
  pfd += `<path d="${pp([[3, 20], [16, 10], [22, 6]])}M${pt(pf(W - 9, 20))}L${pt(pf(W - 20, 10))}L${pt(pf(W - 25, 6))}" stroke="#d8d4e8" stroke-width="1.4" fill="none"/>`;
  // slingshots
  pfd += `<path d="${pp([[8, 24], [8, 14], [16, 10]])}Z" fill="#ff3a5a" stroke="#fff" stroke-width=".8"/><path d="${pp([[W - 14, 24], [W - 14, 14], [W - 22, 10]])}Z" fill="#ff3a5a" stroke="#fff" stroke-width=".8"/>`;
  // pop bumpers (white caps on red rings)
  for (const [u, v] of [[W / 2 - 10, 72], [W / 2 + 6, 76], [W / 2 - 2, 86]]) { const e = ell(u, v, 3.4), top = P(x0 + 3 + u, yt(zf + 4 + v) - 3.2 + 2.4, zf + 4 + v); pfd += `<ellipse cx="${F(e[0])}" cy="${F(e[1])}" rx="${F(e[2])}" ry="${F(e[3])}" fill="#000" opacity=".5"/><path d="M${F(e[0] - e[2])} ${F(e[1])}V${F(top[1])}A${F(e[2])} ${F(e[3])} 0 0 0 ${F(e[0] + e[2])} ${F(top[1])}V${F(e[1])}A${F(e[2])} ${F(e[3])} 0 0 1 ${F(e[0] - e[2])} ${F(e[1])}z" fill="#e8483a" stroke="${INK}" stroke-width=".5"/><ellipse cx="${F(e[0])}" cy="${F(top[1])}" rx="${F(e[2])}" ry="${F(e[3])}" fill="#f4ecff" stroke="${INK}" stroke-width=".5"/><ellipse cx="${F(e[0])}" cy="${F(top[1])}" rx="${F(e[2] * .45)}" ry="${F(e[3] * .45)}" fill="#3a3ab0"/><ellipse cx="${F(e[0])}" cy="${F(top[1])}" rx="${F(e[2] * 1.4)}" ry="${F(e[3] * 1.6)}" fill="#ffd0f0" opacity=".35" filter="url(#gl1)"/>`; }
  // a lime ramp
  pfd += `<path d="${pp([[6, 50], [10, 80], [20, 100], [30, 104], [28, 98], [18, 92], [12, 76], [11, 50]])}Z" fill="#9aff8a" opacity=".55" stroke="#eaffd8" stroke-width=".6"/>`;
  // flippers and the ball
  pfd += `<path d="${pp([[W / 2 - 15, 17], [W / 2 - 5, 12]])}" stroke="#fff" stroke-width="3.6" stroke-linecap="round"/><path d="${pp([[W / 2 + 7, 17], [W / 2 - 3, 12]])}" stroke="#fff" stroke-width="3.6" stroke-linecap="round"/><path d="${pp([[W / 2 - 15, 17], [W / 2 - 5, 12]])}" stroke="#ff3a5a" stroke-width="1" stroke-linecap="round"/><path d="${pp([[W / 2 + 7, 17], [W / 2 - 3, 12]])}" stroke="#ff3a5a" stroke-width="1" stroke-linecap="round"/>`;
  { const e = ell(W / 2 - 4, 30, 1.4); pfd += `<circle cx="${F(e[0])}" cy="${F(e[1] - e[2] * .6)}" r="${F(e[2])}" fill="url(#chromeR)" stroke="${INK}" stroke-width=".4"/>`; }
  pfd += `<path d="${pp([[0, 0], [W, 0], [W, L], [0, L]])}Z" fill="#6a4aff" opacity=".1"/>`;
  s += pfd;
  // the apron at the front of the playfield
  s += `<path d="${pp([[0, -2], [W, -2], [W, 9], [W / 2 + 12, 9], [W / 2 + 7, 4], [W / 2 - 15, 4], [W / 2 - 20, 9], [0, 9]])}Z" fill="#2a1650" stroke="${INK}" stroke-width=".6"/>`;
  // side rails and the lockdown bar
  s += poly([[x0, yt(zf), zf], [x0 + 3, yt(zf), zf], [x0 + 3, yt(zb), zb], [x0, yt(zb), zb]], 'url(#chromeH)', ink(.6));
  s += poly([[x1 - 3, yt(zf), zf], [x1, yt(zf), zf], [x1, yt(zb), zb], [x1 - 3, yt(zb), zb]], 'url(#chromeH)', ink(.6));
  s += box(x0, x1, yt(zf) - 1, yt(zf) + 1.4, zf - 1, zf + 5, { front: 'url(#chromeV)', side: false, top: '#e8e4f8', sw: .6 });
  // glass over the playfield: tint and a long reflection
  s += `<path d="${path3([[x0 + 3, yt(zf) - .2, zf + 5], [x1 - 3, yt(zf) - .2, zf + 5], [x1 - 3, yt(zb) - .2, zb - 18], [x0 + 3, yt(zb) - .2, zb - 18]])}" fill="#d8c8ff" opacity=".1"/>`;
  s += `<path d="${path3([[x0 + 14, yt(zf) - .2, zf + 8], [x0 + 22, yt(zf) - .2, zf + 8], [x0 + 40, yt(zb) - .2, zb - 22], [x0 + 34, yt(zb) - .2, zb - 22]])}" fill="#fff" opacity=".12"/>`;
  // the backbox: drawn after the cabinet so it hides the rails and the side behind its front face; a lit backglass with the title and a score display
  const bz = zb - 18;
  // the head is as wide as the cabinet and shares its side: same purple, the accent stripe and stars carried up, the pink edge neon turning the corner
  const hb = yt(bz), hp = (u, v) => [sx, 182 - v, bz + u], HL = zb - bz, HH = 182 - hb;   // u from the head's front back, v down from its top
  s += box(x0, x1, hb, 182, bz, zb, { front: '#1c1430', side: false, top: false });
  s += poly([hp(0, 0), hp(HL, 0), hp(HL, HH), hp(0, HH)], 'url(#pbSideG)', ink(1.2));
  s += poly([hp(0, HH - 34), hp(HL, HH - 38), hp(HL, HH - 32), hp(0, HH - 28)], '#7cff6a', 'opacity=".85"') + poly([hp(0, HH - 28), hp(HL, HH - 32), hp(HL, HH - 29.5), hp(0, HH - 25.5)], '#ffcf3a', 'opacity=".85"');
  for (const [u, v] of [[5, 10], [12, 16], [7, 24], [13, 44]]) { const c = P(...hp(u, v)), k = f / (bz + u) * .55; s += `<path d="M${F(c[0])} ${F(c[1] - 2 * k)}l${F(.5 * k)} ${F(1.5 * k)} ${F(1.5 * k)} ${F(.5 * k)} ${F(-1.5 * k)} ${F(.5 * k)} ${F(-.5 * k)} ${F(1.5 * k)} ${F(-.5 * k)} ${F(-1.5 * k)} ${F(-1.5 * k)} ${F(-.5 * k)} ${F(1.5 * k)} ${F(-.5 * k)}z" fill="#fff" opacity=".75"/>`; }
  s += poly([hp(0, 0), hp(HL, 0), hp(HL, HH), hp(0, HH)], 'url(#hiH)', 'opacity=".6"');
  let bg = `<rect x="2" y="2" width="${w - 6}" height="40" rx="1.4" fill="url(#pbGlass)" stroke="${INK}" stroke-width=".6"/>`;
  const rb = rng(4); for (let i = 0; i < 40; i++) bg += `<circle cx="${F(3 + rb() * (w - 8))}" cy="${F(3 + rb() * 38)}" r="${F(.15 + rb() * .35)}" fill="#fff" opacity="${F(.4 + rb() * .6)}"/>`;
  bg += `<circle cx="${w - 14}" cy="12" r="7" fill="url(#planetG)"/><ellipse cx="${w - 14}" cy="12" rx="11" ry="2.4" fill="none" stroke="#ffe0b8" stroke-width=".9" transform="rotate(-16 ${w - 14} 12)"/>`;
  bg += `<path d="M8 34L30 18" stroke="#bff0ff" stroke-width="2.4" stroke-linecap="round" opacity=".35" filter="url(#gl1)"/><path d="M10 33L30 18" stroke="#e8f8ff" stroke-width=".7" stroke-linecap="round" opacity=".8"/><circle cx="30.4" cy="17.7" r="1.6" fill="#fff"/><circle cx="30.4" cy="17.7" r="4" fill="#bff0ff" opacity=".45" filter="url(#gl1)"/>`;
  bg += '' && neonText((w - 2) / 2 + 5, 27, 'MULTIBALL', 7, '#ff6ad8', 'AHead', .38, 'middle', .3, .85);
  bg += grille(6, 46, w - 14, 12, 1.5, .45);
  bg += `<rect x="2" y="2" width="${w - 6}" height="40" rx="1.4" fill="url(#glassSt)"/>`;
  // the front: a chrome trim round the face, the backglass and grille set in it
  s += front(x0, 182, bz, `<rect width="${w}" height="${F(HH)}" fill="#1c1430"/><rect x=".6" y=".6" width="${w - 1.2}" height="${F(HH - 1.2)}" fill="none" stroke="url(#chromeV)" stroke-width="1.2"/><g transform="translate(1 0)">${bg}</g>`);
  // a chrome hinge plate where the head stands on the cabinet, and the pink neon: up the head's front corner and along its top, from where the cabinet's edge neon passes under
  s += box(x0 - .4, x1 + .4, hb - 1.4, hb + 1.6, bz - .8, zb, { front: 'url(#chromeV)', side: 'url(#chromeH)', top: false, sw: .6 });
  s += neon3([[sx + out * .2, hb + 1.6, bz], [sx + out * .2, 181.6, bz], [sx + out * .2, 181.6, zb]], '#ff4fd8', 1.1, .9);
  // front legs last
  s += leg(x0 + 4, zf + 4) + leg(x1 - 4, zf + 4);
  return s;
}

/* ---------- the machines' colours: the shared purple bodies and pink / blue neon, plus one accent per machine ---------- */
// pinball red, upright yellow, The Daily Grab cyan, Emu Derby green, slot machine orange. The accent takes each machine's edge light, its marquee or
// topper, its trims and the light it throws on the floor; recolour() swaps the drawn colours of a machine for its accent.
const ACCENT = { pinball: '#ff3a4a', upright: '#ffd23a', claw: '#38e6ff', derby: '#4aff8a', slot: '#ff8a2a' };
const shade = (hex, k) => '#' + [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join('');
const grad = (id, a, b, c) => `<linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${a}"/><stop offset=".5" stop-color="${b}"/><stop offset="1" stop-color="${c}"/></linearGradient>`;
const ACCENT_DEFS = '<defs>' + grad('accUpright', shade(ACCENT.upright, .45), shade(ACCENT.upright, .3), shade(ACCENT.upright, .18)) + grad('accSlotTop', shade(ACCENT.slot, .45), shade(ACCENT.slot, .3), shade(ACCENT.slot, .18)) + grad('accSlotBelly', '#3a2a8a', '#2a1a6a', '#1a1046') + '</defs>';
const RECOLOR = {
  pinball: { '#7cff6a': ACCENT.pinball, '#ffcf3a': shade(ACCENT.pinball, .75), '#4fe6ff': ACCENT.pinball, '#ff4fd8': ACCENT.pinball },
  upright: { '#4fe6ff': ACCENT.upright, 'url(#mqSun)': 'url(#accUpright)', '#ff9a3a': ACCENT.upright, '#ffb870': ACCENT.upright },
  claw: { '#38e6ff': ACCENT.claw, '#ff4fd8': ACCENT.claw, '#4fe6ff': ACCENT.claw, '#ff9ad8': ACCENT.claw },
  derby: { '#7cff6a': ACCENT.derby, '#ffe23a': ACCENT.derby },
  slot: { 'url(#zooTop)': 'url(#accSlotTop)', 'url(#zooG)': 'url(#accSlotBelly)', '#7cff6a': ACCENT.slot, '#9aff8a': ACCENT.slot, '#1e5a2a': '#2a1a6a', '#2a7a3a': '#3a2a8a',
    '#14301e': shade(ACCENT.slot, .18), '#0e2214': shade(ACCENT.slot, .12), '#0b2214': '#0b0820', '#ffcf3a': ACCENT.slot, '#ffe23a': ACCENT.slot },
};
const recolour = (name, str) => { for (const [a, b] of Object.entries(RECOLOR[name])) str = str.split(a).join(b); return str; };

function machines() {
  let s = ACCENT_DEFS;
  const L = [ACCENT.pinball, ACCENT.upright, ACCENT.claw, ACCENT.derby, ACCENT.slot, '#38e6ff'];
  // light pools on the carpet (screen blend) under the shadows' soft edge, and the glow each machine throws on the wall
  s += pool(-327.6, -265.6, 465, 515, L[0], .14) + pool(-225.6, -141.6, 460, 545, L[1], .14) + pool(-128.4, -34.4, 460, 545, L[2], .2) + pool(-30.5, 63.5, 460, 545, L[3], .14) + pool(77, 159, 460, 545, L[4], .13) + pool(180, 330, 420, 490, L[5], .16);
  for (const [x, y, c, o] of [[-297, 180, L[0], .18], [-184, 190, L[1], .2], [-81, 205, L[2], .28], [16, 205, L[3], .18], [118, 175, L[4], .22]]) { const q = P(x, y, WZ - 2), k = f / WZ; s += `<ellipse cx="${F(q[0])}" cy="${F(q[1])}" rx="${F(70 * k)}" ry="${F(45 * k)}" fill="${c}" opacity="${o}" filter="url(#gl8)" style="mix-blend-mode:screen"/>`; }
  // drawn from the left edge toward the camera, then from the right edge toward it (the counter, the slot machine, the derby)
  s += recolour('pinball', pinball()) + recolour('upright', upright()) + `<a href="/arcade/daily-hand" class="spot" data-cap="Daily starting hand" aria-label="The Daily Grab: Daily starting hand">${recolour('claw', claw())}</a>` + counter() + recolour('slot', slot()) + `<a href="/arcade/who-is-winning" class="spot" data-cap="Who will win?" aria-label="Emu Derby: Who will win?">${recolour('derby', derby())}</a>`;
  return s;
}

// gradients the machines need
const DEFS2 = `<defs>
<linearGradient id="tokPanel" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#4a2490"/><stop offset="1" stop-color="#26104e"/></linearGradient>
<linearGradient id="tokSide" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#8a5a12"/><stop offset=".3" stop-color="#f4cf6a"/><stop offset=".6" stop-color="#c8902a"/><stop offset="1" stop-color="#6a4410"/></linearGradient>
<radialGradient id="tokTop" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#fff0b0"/><stop offset=".6" stop-color="#e8b84a"/><stop offset="1" stop-color="#a8781e"/></radialGradient>
<linearGradient id="topSlab" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#4a4460"/><stop offset="1" stop-color="#2a2638"/></linearGradient>
<linearGradient id="mqSun" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#ffd86a"/><stop offset=".5" stop-color="#ff8a5a"/><stop offset="1" stop-color="#d8428a"/></linearGradient>
<pattern id="scan" width="1" height=".8" patternUnits="userSpaceOnUse"><rect width="1" height=".3" fill="#000" opacity=".5"/></pattern>
<radialGradient id="clawBack" cx=".5" cy=".42" r=".7"><stop offset="0" stop-color="#ff9ae8"/><stop offset=".55" stop-color="#b048d8"/><stop offset="1" stop-color="#3a1666"/></radialGradient>
<linearGradient id="mqClaw" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#5a1a8a"/><stop offset=".5" stop-color="#8a2ab8"/><stop offset="1" stop-color="#5a1a8a"/></linearGradient>
<linearGradient id="mqDerby" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#3a1a8a"/><stop offset=".5" stop-color="#6a2ac8"/><stop offset="1" stop-color="#3a1a8a"/></linearGradient>
<linearGradient id="raceSky" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#2a1a6a"/><stop offset=".3" stop-color="#4a2a9a"/><stop offset="1" stop-color="#1a0a3a"/></linearGradient>
<linearGradient id="zooG" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#7ae0a0"/><stop offset="1" stop-color="#2a8a5a"/></linearGradient>
<linearGradient id="zooTop" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#3ac86a"/><stop offset=".6" stop-color="#1e8a4a"/><stop offset="1" stop-color="#145a30"/></linearGradient>
<linearGradient id="reelSh" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity=".6"/><stop offset=".25" stop-color="#000" stop-opacity="0"/><stop offset=".75" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".6"/></linearGradient>
<linearGradient id="pbGlass" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#1a1060"/><stop offset="1" stop-color="#5a1a8a"/></linearGradient>
<linearGradient id="pbSideG" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#3a1e6c"/><stop offset="1" stop-color="#22103e"/></linearGradient>
<linearGradient id="pfG" x1="0" x2="0" y1="1" y2="0"><stop offset="0" stop-color="#1c2462"/><stop offset="1" stop-color="#2a3486"/></linearGradient>
<linearGradient id="potG" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#4a4460"/><stop offset=".4" stop-color="#3a3550"/><stop offset="1" stop-color="#1e1a2a"/></linearGradient>
<pattern id="dmd" width=".8" height=".8" patternUnits="userSpaceOnUse"><rect width=".8" height=".8" fill="#000"/><circle cx=".4" cy=".4" r=".28" fill="#000" opacity="0"/></pattern>
</defs>`;

/* ---------- render ---------- */
// the sound control: a disco ball hanging from the ceiling in the top right corner, at the height of the PARK NOVA sign. It is the sound patch of
// park-sound.js (click or M mutes / unmutes, hover opens the volume strip, the mouse wheel turns it; the site's volume, 50 % by default) with the
// speaker replaced by the ball (no tooltip): it turns while there is sound and stops, a little darker, with the muted icon in front at volume 0. The soundscape is sounds/ambience/arcade.mp3 (15 min loop).
const corner = document.querySelector('.corner');
import('./park-sound.js?v=set4').then(({ mountSoundCorner }) => { mountSoundCorner(corner, { ambience: 'arcade', gear: false, tooltip: false }); discoBall(corner); });
function discoBall(host) {
  const group = host.querySelector('.pk-sound'), btn = host.querySelector('.pk-snd');
  const cable = document.createElement('i'); cable.className = 'disco-cable'; group.prepend(cable);
  // drawn on a canvas (redrawn about 20 times a second while it turns: an SVG of ~900 tiles rebuilt that often kept the page busy and slowed clicks)
  const ball = document.createElement('canvas'); ball.className = 'disco'; ball.setAttribute('aria-hidden', 'true'); btn.append(ball);
  const ctx = ball.getContext('2d');
  const fitCanvas = () => { const r = ball.getBoundingClientRect(), dpr = devicePixelRatio || 1; ball.width = Math.max(1, Math.round(r.width * dpr)); ball.height = Math.max(1, Math.round(r.height * dpr)); };
  // The mosaic: 28 rows of 6 deg latitude, each row as many tiles as keep them about 6 deg of arc wide, every row with a tile centred on longitude 0,
  // so the icon's columns line up. The volume icon (9 x 8 tiles, cyan, a tile flashing now and then) is part of the mosaic, twice: at 0 and 180 deg.
  // Muted, it shows the speaker with a red X and the rest of the ball is a little darker. The other tiles are plain silver.
  const ICON_ON = ['...#.....', '..##..#..', '####...#.', '####.#.#.', '####.#.#.', '####...#.', '..##..#..', '...#.....'];
  const ICON_OFF = ['...#.....', '..##.....', '####.#.#.', '####..#..', '####.#.#.', '####.....', '..##.....', '...#.....'];
  const nrm = (x, y, z) => { const l = Math.hypot(x, y, z); return [x / l, y / l, z / l]; };
  const Lt = nrm(-.45, .55, .7), Hv = nrm(Lt[0], Lt[1], Lt[2] + 1), R = 46, D = Math.PI / 180;
  const hash = (a, b) => { let h = (a * 374761393 + b * 668265263) | 0; h = Math.imul(h ^ (h >>> 13), 1274126177); return ((h ^ (h >>> 16)) >>> 0) / 4294967296; };
  const cellOf = (row, la, lo0, map) => {
    const v = row - 10; if (v < 0 || v > 7) return null;                   // rows 10..17 = latitude -21 .. 21
    let rel = ((lo0 % 180) + 180) % 180; if (rel > 90) rel -= 180;         // relative to the nearer copy (0 or 180)
    const col = Math.round(rel * Math.cos(la * D) / 6) + 4;
    return col >= 0 && col <= 8 && map[7 - v][col] === '#' ? { col } : null;
  };
  const draw = (rot, muted, now) => {
    const map = muted ? ICON_OFF : ICON_ON, flick = Math.floor(now / 140), k0 = ball.width / 100;
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, ball.width, ball.height);
    ctx.setTransform(k0, 0, 0, k0, 50 * k0, 56 * k0);                     // the drawing's units: the ball's centre at 0 0, radius 46 (viewBox -50 -56 100 106)
    ctx.lineJoin = 'round';
    ctx.fillStyle = '#cfc9e4'; ctx.strokeStyle = '#12081f'; ctx.lineWidth = 1.4; ctx.beginPath(); ctx.roundRect(-4, -55, 8, 8, 1.5); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#1a1428'; ctx.beginPath(); ctx.arc(0, 0, R, 0, Math.PI * 2); ctx.fill();
    for (let row = 0; row < 28; row++) {
      const la = -81 + row * 6, n = Math.max(6, Math.round(60 * Math.cos(la * D)));
      for (let k = 0; k < n; k++) {
        const lo0 = k * 360 / n, lo = lo0 + rot, cz = Math.cos(la * D) * Math.cos(lo * D);
        if (cz < .03) continue;
        const dl = 180 / n * .84, dla = 2.55;
        const nv = [Math.cos(la * D) * Math.sin(lo * D), Math.sin(la * D), cz], d = Math.max(0, nv[0] * Lt[0] + nv[1] * Lt[1] + nv[2] * Lt[2]);
        const sp = Math.pow(Math.max(0, nv[0] * Hv[0] + nv[1] * Hv[1] + nv[2] * Hv[2]), 60), j = hash(row, k), ic = cellOf(row, la, lo0, map);
        let c;
        if (ic) {
          c = muted && ic.col >= 5 ? [255, 70, 90] : [0, 232, 255];
          const k2 = .72 + .38 * d; c = c.map((v) => v * k2);
          if (!muted && hash(row * 31 + k, flick) < .07) c = [235, 255, 255];
        } else {
          c = [70 + 150 * d + (j - .5) * 50, 66 + 146 * d + (j - .5) * 50, 84 + 160 * d + (j - .5) * 50].map((v) => v + sp * 255);
          if (muted) { const g = (c[0] + c[1] + c[2]) / 3; c = c.map((v) => (v * .5 + g * .5) * .7); }
        }
        c = c.map((v) => Math.round(Math.min(255, Math.max(0, v))));
        ctx.beginPath();
        [[la - dla, lo - dl], [la - dla, lo + dl], [la + dla, lo + dl], [la + dla, lo - dl]].forEach(([a, o], i) => {
          const x = R * Math.cos(a * D) * Math.sin(o * D), y = -R * Math.sin(a * D); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        });
        ctx.closePath(); ctx.fillStyle = `rgb(${c})`; ctx.fill();
        if (ic) { ctx.strokeStyle = '#0a0414'; ctx.lineWidth = .3; ctx.stroke(); }
      }
    }
    let g = ctx.createRadialGradient(0, 0, 0, 0, 0, R); g.addColorStop(.6, 'rgba(0,0,0,0)'); g.addColorStop(1, 'rgba(10,4,24,.7)');
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, R, 0, Math.PI * 2); ctx.fill();
    g = ctx.createRadialGradient(-15.6, -13.8, 0, -15.6, -13.8, 27.6); g.addColorStop(0, `rgba(255,255,255,${muted ? .35 : .55})`); g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, R, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = '#12081f'; ctx.lineWidth = 1.6; ctx.beginPath(); ctx.arc(0, 0, R, 0, Math.PI * 2); ctx.stroke();
  };
  // Turning: clockwise seen from above (the front moves to the left, rot goes down) while there is any sound. At volume 0 it keeps turning slowly
  // until a copy of the icon faces the viewer (rot a multiple of 180), then stops. Under reduced motion it does not turn; muted, it jumps to the icon.
  let rot = 25, last = 0, drawn = '';
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const tick = (now) => {
    if (now - last > 50 && !document.hidden) {
      const muted = group.classList.contains('muted');
      if (!muted) { if (!still.matches) rot -= 1; }
      else { const r = ((rot % 180) + 180) % 180; if (r > .01) rot -= still.matches ? r : Math.min(1.6, r); }
      const key = `${rot.toFixed(2)}|${muted}`;
      if (key !== drawn || !muted) { draw(rot, muted, now); drawn = key; }
      last = now;
    }
    requestAnimationFrame(tick);
  };
  fitCanvas(); draw(rot, group.classList.contains('muted'), 0);
  addEventListener('resize', () => { fitCanvas(); draw(rot, group.classList.contains('muted'), performance.now()); });
  // a click (or M) shows the new state at once, without waiting for the next frame
  new MutationObserver(() => { draw(rot, group.classList.contains('muted'), performance.now()); drawn = ''; }).observe(group, { attributes: true, attributeFilter: ['class'] });
  requestAnimationFrame(tick);
}
const fit = () => { const w = Math.min(innerWidth, innerHeight * 16 / 9); document.querySelector('.hall').style.setProperty('--k', w / 1920); };
fit(); addEventListener('resize', fit);
const svg = document.getElementById('arcade');
const FONTS = ['AHead', 'ABowl', 'AFred', 'ALab', 'AMono'];
Promise.all(FONTS.map((f) => document.fonts.load(`20px '${f}'`))).catch(() => {}).then(() => {
  svg.innerHTML = DEFS + DEFS2 + `<g id="hall">${room()}${machines()}<rect width="1600" height="900" fill="url(#vig)" pointer-events="none"/></g>`;
  // a caption under each game machine, shown on hover / focus (HTML, placed from the link's box in the drawing)
  const hall = svg.parentElement;
  for (const a of svg.querySelectorAll('a.spot[data-cap]')) {
    const b = a.getBBox(), cap = document.createElement('span');
    cap.className = 'cap'; cap.textContent = a.dataset.cap;
    cap.style.left = `${(b.x + b.width / 2) / 16}%`; cap.style.top = `${Math.min(b.y + b.height, 880) / 9}%`;
    hall.append(cap);
    const on = () => cap.classList.add('on'), off = () => cap.classList.remove('on');
    a.addEventListener('mouseenter', on); a.addEventListener('mouseleave', off); a.addEventListener('focus', on); a.addEventListener('blur', off);
  }
  // No link preview (as everywhere in the park, see science-library.js): the address moves to data-href, the link stays a tab stop with
  // role="link"; a click or Enter follows it in the same tab, a Ctrl/Cmd/Shift click or a middle click opens a new tab.
  for (const a of svg.querySelectorAll('a.spot[href]')) { a.dataset.href = a.getAttribute('href'); a.removeAttribute('href'); a.setAttribute('role', 'link'); a.setAttribute('tabindex', '0'); }
  const follow = (link, newTab) => { const url = new URL(link.dataset.href, location.href); if (newTab) window.open(url, '_blank', 'noopener'); else location.href = url.href; };
  svg.addEventListener('click', (e) => { const l = e.target.closest('[data-href]'); if (!l || e.button) return; e.preventDefault(); follow(l, e.ctrlKey || e.metaKey || e.shiftKey); });
  svg.addEventListener('auxclick', (e) => { const l = e.target.closest('[data-href]'); if (!l || e.button !== 1) return; e.preventDefault(); follow(l, true); });
  svg.addEventListener('keydown', (e) => { if (e.key !== 'Enter' || e.repeat) return; const l = e.target.closest?.('[data-href]'); if (!l) return; e.preventDefault(); follow(l, e.ctrlKey || e.metaKey); });
  document.body.dataset.ready = '1';
});
