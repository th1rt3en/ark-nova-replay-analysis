/* painted textures for the park's trail signs (scripts/park_render/signs/): a long weathered plank (wood), the paint that covers it
   (a mask: white where the paint holds), the brush texture laid over the paint, chipped paint at the two ends, and sign posts.
   All in map units, PPU pixels per unit; the sun upper left. */
const PPU = 4, L = 340, H = 36;                     // plank length and height (map units); a sign uses a window of it
const R = (s) => () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; };
const F = (n) => +(+n).toFixed(2);
function wood(seed) {
  const r = R(seed); let s = `<defs><linearGradient id="wg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#B08A5E"/><stop offset=".5" stop-color="#977350"/><stop offset="1" stop-color="#6E5236"/></linearGradient>
    <filter id="wn" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency=".02 .9" numOctaves="4" seed="${seed}"/><feColorMatrix values="0 0 0 0 .22  0 0 0 0 .14  0 0 0 0 .07  0 0 0 1.3 -.45"/><feComposite in2="SourceGraphic" operator="in"/></filter>
    <filter id="wl" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency=".03 .6" numOctaves="3" seed="${seed + 9}"/><feColorMatrix values="0 0 0 0 .92  0 0 0 0 .82  0 0 0 0 .64  0 0 0 1.2 -.6"/><feComposite in2="SourceGraphic" operator="in"/></filter></defs>`;
  s += `<rect width="${L}" height="${H}" fill="url(#wg)"/><rect width="${L}" height="${H}" filter="url(#wn)"/><rect width="${L}" height="${H}" filter="url(#wl)" opacity=".5"/>`;
  for (let i = 0; i < 70; i++) { let y = r() * H, x = -5, d = `M${F(x)} ${F(y)}`; while (x < L + 5) { x += 3 + r() * 7; y += (r() - .5) * .7; d += `L${F(x)} ${F(y)}`; } s += `<path d="${d}" stroke="${r() < .7 ? '#4A3220' : '#C9A878'}" stroke-width="${F(.15 + r() * .35)}" fill="none" opacity="${F(.25 + r() * .45)}"/>`; }
  for (let i = 0; i < 6; i++) { const x = 10 + r() * (L - 20), y = 6 + r() * (H - 12), rx = 1.6 + r() * 2.2; s += `<ellipse cx="${F(x)}" cy="${F(y)}" rx="${F(rx * 2.2)}" ry="${F(rx * .9)}" fill="none" stroke="#4A3220" stroke-width=".35" opacity=".6"/><ellipse cx="${F(x)}" cy="${F(y)}" rx="${F(rx)}" ry="${F(rx * .6)}" fill="#4A2E18" opacity=".8"/><ellipse cx="${F(x - .3)}" cy="${F(y - .2)}" rx="${F(rx * .5)}" ry="${F(rx * .3)}" fill="#8C6440" opacity=".7"/>`; }
  for (let i = 0; i < 8; i++) { const x = r() * L, y = 3 + r() * (H - 6), l = 8 + r() * 30; s += `<path d="M${F(x)} ${F(y)}l${F(l)} ${F((r() - .5) * 1.2)}" stroke="#2A1A0C" stroke-width="${F(.3 + r() * .4)}" opacity=".7"/>`; }   // checks
  s += `<rect width="${L}" height="${H}" fill="#9A9488" opacity=".12"/>`;   // weathered grey
  return s;
}
// paint mask: white = paint holds. Brush streaks thin it, the top and bottom edges are worn, a few chips and scratches.
function paint(seed) {
  const r = R(seed); let s = `<defs>
    <filter id="pb" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency=".012 .55" numOctaves="3" seed="${seed}"/><feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 -1.6 1.55"/><feComposite in2="SourceGraphic" operator="in"/></filter>
    <filter id="chip" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency=".09 .22" numOctaves="3" seed="${seed + 3}" result="n"/><feColorMatrix in="n" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -14 7.4" result="c"/><feComposite in="c" in2="SourceGraphic" operator="in"/></filter>
    <linearGradient id="edge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset=".2" stop-color="#fff" stop-opacity="0"/><stop offset=".78" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff"/></linearGradient></defs>`;
  s += `<rect width="${L}" height="${H}" fill="#fff"/>`;
  // brush strokes: the paint is thinner along some strokes, so the grain shows through a little
  for (let i = 0; i < 120; i++) { let y = r() * H, x = r() * L - 30, d = `M${F(x)} ${F(y)}`; const e = x + 15 + r() * 70; while (x < e) { x += 2 + r() * 4; y += (r() - .5) * .35; d += `L${F(x)} ${F(y)}`; } s += `<path d="${d}" stroke="#000" stroke-width="${F(.3 + r() * 1.1)}" fill="none" opacity="${F(.08 + r() * .2)}" stroke-linecap="round"/>`; }
  const flake = (x, y, rx, ry) => `<path d="M${F(x - rx)} ${F(y)}q${F(rx * .3)} ${F(-ry * .9)} ${F(rx * .9)} ${F(-ry * .7)}t${F(rx * 1.1)} ${F(ry * .6)}q${F(-rx * .2)} ${F(ry)} ${F(-rx * 1.1)} ${F(ry * .8)}q${F(-rx * .6)} ${F(-ry * .1)} ${F(-rx * .9)} ${F(-ry * .7)}Z" fill="#000"/>`;
  for (let i = 0; i < 170; i++) { const top = r() < .45, t = Math.pow(r(), 2.2) * 3.2, y = top ? t : H - t, big = r() < .08, rx = big ? 2 + r() * 3.5 : .4 + r() * 1.6, ry = rx * (.35 + r() * .35); s += flake(r() * L, y, rx, ry); }
  for (let i = 0; i < 10; i++) s += flake(r() * L, 5 + r() * (H - 10), .6 + r() * 1.4, .4 + r() * .6);
  for (let i = 0; i < 9; i++) { const x = r() * L, y = 6 + r() * (H - 12), l = 4 + r() * 14; s += `<path d="M${F(x)} ${F(y)}l${F(l)} ${F((r() - .5) * 2)}" stroke="#000" stroke-width="${F(.25 + r() * .4)}" opacity=".85" stroke-linecap="round"/>`; }
  for (let i = 0; i < 40; i++) s += `<circle cx="${F(r() * L)}" cy="${F(r() * H)}" r="${F(.15 + r() * .35)}" fill="#000" opacity=".8"/>`;
  return s;
}
// brush texture over the paint, multiplied: near white, darker strokes and grime low down
function shade(seed) {
  const r = R(seed); let s = `<defs><filter id="sb" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency=".015 .7" numOctaves="4" seed="${seed}"/><feColorMatrix values="0 0 0 0 .55  0 0 0 0 .48  0 0 0 0 .4  0 0 0 1.1 -.35"/><feComposite in2="SourceGraphic" operator="in"/></filter>
    <linearGradient id="grime" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset=".55" stop-color="#F4EEE6"/><stop offset="1" stop-color="#B8A890"/></linearGradient>
    <filter id="sp" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency="1.1" numOctaves="2" seed="${seed + 5}"/><feColorMatrix values="0 0 0 0 .4  0 0 0 0 .34  0 0 0 0 .26  0 0 0 2 -1.25"/><feComposite in2="SourceGraphic" operator="in"/></filter></defs>`;
  s += `<rect width="${L}" height="${H}" fill="url(#grime)"/><rect width="${L}" height="${H}" filter="url(#sb)" opacity=".5"/><rect width="${L}" height="${H}" filter="url(#sp)" opacity=".5"/>`;
  for (let i = 0; i < 40; i++) { let y = r() * H, x = r() * L - 20, d = `M${F(x)} ${F(y)}`; const e = x + 20 + r() * 60; while (x < e) { x += 3 + r() * 5; y += (r() - .5) * .4; d += `L${F(x)} ${F(y)}`; } s += `<path d="${d}" stroke="#8A7A66" stroke-width="${F(.3 + r() * .6)}" fill="none" opacity="${F(.12 + r() * .2)}"/>`; }
  return s;
}
// chipped paint at an end of the board: black chips (for the mask), dense at the end edge; dir 1 = left end, -1 = right end
function ends(seed, dir) {
  const r = R(seed), W = 26; let s = '';
  for (let i = 0; i < 48; i++) { const t = Math.pow(r(), 1.8), x = dir > 0 ? t * W : W - t * W, y = r() * H, rx = (.5 + r() * 2.4) * (1 - t * .6); s += `<path d="M${F(x - rx)} ${F(y)}q${F(rx * .3)} ${F(-rx * .8)} ${F(rx)} ${F(-rx * .4)}t${F(rx * .9)} ${F(rx * .5)}q${F(-rx * .4)} ${F(rx * .7)} ${F(-rx * 1.1)} ${F(rx * .3)}Z" fill="#000"/>`; }
  const ex = dir > 0 ? 0 : W - 2.2; s += `<rect x="${ex}" y="0" width="2.2" height="${H}" fill="#000"/>`;
  return [s, W];
}
const SPR = {};
SPR.wood = [wood(11), [0, 0, L, H]];
SPR.paint = [paint(23), [0, 0, L, H]];
SPR.shade = [shade(37), [0, 0, L, H]];
{ const [a, W] = ends(51, 1); SPR.endL = [a, [0, 0, W, H]]; const [b] = ends(67, -1); SPR.endR = [b, [0, 0, W, H]]; }
let GID = 0;
SPR.post0 = [log(4, 46, 5), [-6, -50, 34, 4]];
SPR.post1 = [log(4, 46, 8), [-6, -50, 34, 4]];
const out = document.getElementById('out');
for (const [k, [svg, b]] of Object.entries(SPR)) {
  const w = (b[2] - b[0]) * PPU, h = (b[3] - b[1]) * PPU;
  out.insertAdjacentHTML('beforeend', `<svg id="${k}" xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="${b[0]} ${b[1]} ${b[2] - b[0]} ${b[3] - b[1]}"><defs><filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation=".9"/></filter><filter id="soft1" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation=".5"/></filter></defs>${svg}</svg>`);
}
window.META = Object.fromEntries(Object.entries(SPR).map(([k, [, b]]) => [k, { anchor: [-b[0] * PPU, -b[1] * PPU], size: [(b[2] - b[0]) * PPU, (b[3] - b[1]) * PPU], ppu: PPU }]));
