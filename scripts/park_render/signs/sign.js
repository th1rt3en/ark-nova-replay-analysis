// [the composer that goes into landing.js] a trail sign: a plank painted in the attraction's colour on two log posts, the name routed in.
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
const SIGN_DEFS = `<filter id="sgsoft" x="-30%" y="-80%" width="160%" height="260%"><feGaussianBlur stdDeviation="1.8"/></filter><filter id="sgsoft1" x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation=".7"/></filter>
<filter id="routed" x="-5%" y="-25%" width="110%" height="150%"><feOffset in="SourceAlpha" dx=".7" dy=".9"/><feGaussianBlur stdDeviation=".35" result="o"/><feComposite in="SourceAlpha" in2="o" operator="out" result="wall"/><feFlood flood-color="#1A0E04" flood-opacity=".85"/><feComposite in2="wall" operator="in" result="dark"/>
<feOffset in="SourceAlpha" dx=".45" dy=".55" result="lo"/><feComposite in="lo" in2="SourceAlpha" operator="out" result="lip"/><feFlood flood-color="#FFF4DA" flood-opacity=".45"/><feComposite in2="lip" operator="in" result="light"/>
<feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="3"/><feColorMatrix values="0 0 0 0 .3 0 0 0 0 .22 0 0 0 0 .12 0 0 0 1.6 -.95"/><feComposite in2="SourceAlpha" operator="in" result="grit"/>
<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="grit"/><feMergeNode in="dark"/><feMergeNode in="light"/></feMerge></filter>`;
