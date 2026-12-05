/* painted palisade logs, each its own little picture: base centre at (0, 0), map units, the sun upper left */
const f = (n) => +(+n).toFixed(2);
const rnd = (s) => () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; };
const mix = (a, b, t) => { const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)); const A = p(a), B = p(b); return '#' + A.map((v, i) => Math.round(v + (B[i] - v) * t).toString(16).padStart(2, '0')).join(''); };
let GID = 0;
const BARKS = [['#8A5E36', '#B0814E', '#4E321C'], ['#7A5434', '#A27448', '#46301C'], ['#94683E', '#BC8E58', '#56381E'], ['#6E5034', '#98724C', '#3E2C1C']];
// one upright log: half width rw, height h, bark tones, seed
function log(rw, h, seed, o = {}) {
  const r = rnd(seed * 7919 + 17), [mid, lit, dk] = BARKS[seed % BARKS.length], id = 'g' + (GID++), cid = 'k' + (GID++);
  const ry = rw * .42;
  let s = '';
  // its shadow on the lawn, to the right and a little back
  s += `<path d="M${f(-rw * .6)} 0A${f(rw)} ${f(ry)} 0 0 0 ${f(rw)} 0L${f(rw + h * .55)} ${f(-h * .18)}L${f(rw * .2 + h * .55)} ${f(-h * .22)}Z" fill="#1C3210" opacity=".28" filter="url(#soft)"/>`;
  s += `<ellipse cx="${f(rw * .3)}" cy=".3" rx="${f(rw * 1.25)}" ry="${f(ry * 1.2)}" fill="#1C3210" opacity=".35" filter="url(#soft)"/>`;
  const top = -h, body = `M${f(-rw)} ${f(top)}L${f(-rw)} 0A${f(rw)} ${f(ry)} 0 0 0 ${f(rw)} 0L${f(rw)} ${f(top)}Z`;
  s += `<defs><linearGradient id="${id}" x1="0" x2="1"><stop offset="0" stop-color="${lit}"/><stop offset=".32" stop-color="${mix(lit, mid, .5)}"/><stop offset=".7" stop-color="${mid}"/><stop offset="1" stop-color="${dk}"/></linearGradient><clipPath id="${cid}"><path d="${body}"/></clipPath></defs>`;
  s += `<path d="${body}" fill="url(#${id})"/><g clip-path="url(#${cid})">`;
  // bark: long wavy furrows, short plates, pale flecks
  for (let i = 0; i < 9; i++) {
    let x = -rw + (i + r() * .6) * (2 * rw / 9), y = 1, d = `M${f(x)} ${f(y)}`;
    while (y > top - 1) { y -= 1.2 + r() * 1.6; x += (r() - .5) * .5; d += `L${f(x)} ${f(y)}`; }
    const sh = x / rw;                                 // furrows on the shaded side darker
    s += `<path d="${d}" stroke="${dk}" stroke-width="${f(.25 + r() * .3)}" fill="none" opacity="${f(.35 + .4 * Math.max(0, sh) + r() * .15)}" stroke-linecap="round"/>`;
  }
  for (let i = 0; i < h * 1.4; i++) { const x = -rw + r() * 2 * rw, y = -r() * h, L = .5 + r() * 1.6; s += `<path d="M${f(x)} ${f(y)}v${f(-L)}" stroke="${r() < .5 ? lit : mix(lit, '#E8D2A8', .5)}" stroke-width="${f(.2 + r() * .3)}" opacity="${f(.25 + r() * .35)}" stroke-linecap="round"/>`; }
  for (let i = 0; i < h * .5; i++) { const x = -rw + r() * 2 * rw, y = -r() * h; s += `<path d="M${f(x - .5)} ${f(y)}h${f(.6 + r())}" stroke="${dk}" stroke-width=".22" opacity=".45"/>`; }
  if (r() < .55) { const ky = -h * (.3 + r() * .4), kx = -rw * .2 + r() * rw * .6; s += `<ellipse cx="${f(kx)}" cy="${f(ky)}" rx=".75" ry="1.05" fill="${dk}" opacity=".8"/><ellipse cx="${f(kx - .15)}" cy="${f(ky - .15)}" rx=".38" ry=".55" fill="${lit}" opacity=".5"/>`; }
  // weathered grey near the top, damp and dark at the foot, a little lichen
  s += `<rect x="${f(-rw)}" y="${f(top)}" width="${f(2 * rw)}" height="${f(h * .3)}" fill="#A39C90" opacity=".14"/>`;
  s += `<rect x="${f(-rw)}" y="-2.2" width="${f(2 * rw)}" height="3" fill="#24180E" opacity=".38" filter="url(#soft1)"/>`;
  if (r() < .45) for (let i = 0; i < 6; i++) s += `<circle cx="${f(-rw * .7 + r() * rw)}" cy="${f(-r() * h * .7)}" r="${f(.25 + r() * .35)}" fill="#A9AE86" opacity=".55"/>`;
  if (r() < .4) for (let i = 0; i < 14; i++) s += `<circle cx="${f(-rw + r() * rw * 1.2)}" cy="${f(-r() * 2.4)}" r="${f(.25 + r() * .3)}" fill="${['#55653A', '#5F6F40', '#4B5A33'][Math.floor(r() * 3)]}"/>`;   // moss at the foot
  s += '</g>';
  s += `<path d="${body}" fill="none" stroke="#2A1C10" stroke-width=".35" opacity=".85"/>`;
  // the sawn top: end grain with rings, a check crack, the bark rim
  const tg = 'tg' + (GID++);
  s += `<defs><radialGradient id="${tg}" cx=".42" cy=".4" r=".7"><stop offset="0" stop-color="#E4C48E"/><stop offset=".7" stop-color="#CFA66C"/><stop offset="1" stop-color="#A97E4A"/></radialGradient></defs>`;
  s += `<ellipse cx="0" cy="${f(top)}" rx="${f(rw)}" ry="${f(ry)}" fill="${dk}"/><ellipse cx="0" cy="${f(top)}" rx="${f(rw * .86)}" ry="${f(ry * .8)}" fill="url(#${tg})"/>`;
  for (let k = 1; k < 4; k++) s += `<ellipse cx="${f((r() - .5) * .3)}" cy="${f(top + (r() - .5) * .1)}" rx="${f(rw * .86 * k / 4)}" ry="${f(ry * .8 * k / 4)}" fill="none" stroke="#8E6438" stroke-width=".14" opacity=".7"/>`;
  const ca = r() * Math.PI * 2; s += `<path d="M0 ${f(top)}l${f(Math.cos(ca) * rw * .8)} ${f(Math.sin(ca) * ry * .75)}" stroke="#5E3E20" stroke-width=".18" opacity=".8"/>`;
  s += `<ellipse cx="0" cy="${f(top)}" rx="${f(rw * .86)}" ry="${f(ry * .8)}" fill="#7A7468" opacity="${f(.08 + r() * .14)}"/>`;
  s += `<ellipse cx="0" cy="${f(top)}" rx="${f(rw)}" ry="${f(ry)}" fill="none" stroke="#2A1C10" stroke-width=".35"/>`;
  // a few blades of lawn grass in front of its foot
  for (let i = 0; i < 4 + r() * 4; i++) { const x = -rw * 1.2 + r() * rw * 2.4, hh = 1.2 + r() * 2.4, l = (r() - .5) * 1.4; s += `<path d="M${f(x)} ${f(.5 + r() * .6)}q${f(l * .4)} ${f(-hh * .6)} ${f(l)} ${f(-hh)}" stroke="${['#4E7A26', '#5E8A2E', '#6E9636'][Math.floor(r() * 3)]}" stroke-width=".32" fill="none" stroke-linecap="round"/>`; }
  return s;
}
// the lintel over a gate: a log lying across, its sawn ends showing; length L, centre at (0, 0)
function lintel(L, rw, seed) {
  const r = rnd(seed), [mid, lit, dk] = BARKS[1], id = 'l' + (GID++), cid = 'lc' + (GID++);
  const rx = rw * .42, body = `M${f(-L / 2)} ${f(-rw)}H${f(L / 2)}A${f(rx)} ${f(rw)} 0 0 1 ${f(L / 2)} ${f(rw)}H${f(-L / 2)}Z`;
  let s = `<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${lit}"/><stop offset=".45" stop-color="${mid}"/><stop offset="1" stop-color="${dk}"/></linearGradient><clipPath id="${cid}"><path d="${body}"/></clipPath></defs>`;
  s += `<path d="${body}" fill="url(#${id})"/><g clip-path="url(#${cid})">`;
  for (let i = 0; i < 7; i++) { let y = -rw + (i + r() * .6) * (2 * rw / 7), x = -L / 2 - 1, d = `M${f(x)} ${f(y)}`; while (x < L / 2 + 1) { x += 1.2 + r() * 1.8; y += (r() - .5) * .4; d += `L${f(x)} ${f(y)}`; } s += `<path d="${d}" stroke="${dk}" stroke-width="${f(.25 + r() * .3)}" fill="none" opacity="${f(.35 + r() * .3)}"/>`; }
  for (let i = 0; i < L * 1.2; i++) { const x = -L / 2 + r() * L, y = -rw + r() * rw * 1.4; s += `<path d="M${f(x)} ${f(y)}h${f(.6 + r() * 1.4)}" stroke="${lit}" stroke-width=".25" opacity=".4"/>`; }
  s += '</g>' + `<path d="${body}" fill="none" stroke="#2A1C10" stroke-width=".35"/>`;
  s += `<ellipse cx="${f(-L / 2)}" cy="0" rx="${f(rx)}" ry="${f(rw)}" fill="#D9B47C" stroke="#2A1C10" stroke-width=".35"/><ellipse cx="${f(-L / 2)}" cy="0" rx="${f(rx * .5)}" ry="${f(rw * .5)}" fill="none" stroke="#8E6438" stroke-width=".15"/>`;
  return s;
}
