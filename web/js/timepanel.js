// [module] The time panel of the Adventure Playground's form (js/lobbies.js; css/playground.css "The time panel"): one line from the evening (Real-time) into the night (Turn-based), three stops
// on each side with the time and the increment below them, and a badge with the clock in force. A click (or a drag of the badge) picks a stop, a click on Real-time / Turn-based the other side
// (each side keeps its own clock), the pencil opens a small panel for any other clock: a slider and a number to type for the time and for the increment, and how long that is for a player over 30 turns.
import { clockSeconds, daysHours } from './clocktext.js';

const range = (from, to, by) => Array.from({ length: (to - from) / by + 1 }, (_, i) => from + i * by);
const VALUES = {                                                                  // what a player can choose, in minutes and seconds, or in hours (turn-based: full hours up to a day, then full days; the increment by the minute up to an hour, then full hours)
  live: [range(5, 60, 1), range(0, 90, 1)],
  turn: [[...range(6, 23, 1), ...range(24, 168, 24)], [...range(0, 59, 1).map((m) => m / 60), ...range(1, 6, 1)]],
};
const STOPS = [['live', 5, 20], ['live', 10, 30], ['live', 15, 40], ['turn', 24, 1], ['turn', 72, 2], ['turn', 120, 4]];
const TURNS = 30;                                                                 // (an average game: what "up to ... per player" counts with)
const SECONDS = { live: [60, 1], turn: [3600, 3600] };
const clock = { live: [10, 30], turn: [72, 2] };
let pace = 'live', open = false, drawn = null, sliding = null, typing = null, told = null, popAt = null, lastX = null, turnOn = true, limits = null;

const I = (d, w = 2.4) => `<svg viewBox="0 0 24 24" fill="none" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
export const PACE_ICON = {
  live: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l3 2M10 2h4"/>',
  turn: '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8.5 2.8v4M15.5 2.8v4M8 15h.01M12 15h.01M16 15h.01"/>',
};
const PENCIL = '<path d="M4 20l1-4.5L16.5 4l3.5 3.5L8.5 19z M14 6.5l3.5 3.5"/>';

const tree = (x, y, s) => `<use href="#pg-tree" transform="translate(${x} ${y}) scale(${s})"/>`;
const gradient = (id, stops) => `<linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="0" x2="1120" y1="0" y2="0">${stops.map(([o, c]) => `<stop offset="${o}" stop-color="${c}"/>`).join('')}</linearGradient>`;
const LAND = '<svg viewBox="0 0 1120 92" preserveAspectRatio="none" aria-hidden="true"><defs>'                    // (the hills have the colour of the sky above them, a little darker)
  + gradient('tp-sky', [[0, '#33747e'], [.3, '#a87558'], [.5, '#5d4c7c'], [.68, '#2b3670'], [1, '#171f4b']])
  + gradient('tp-far', [[0, '#2c656d'], [.3, '#8b6150'], [.5, '#4d406a'], [.68, '#232d5f'], [1, '#131a40']])
  + gradient('tp-near', [[0, '#25565f'], [.3, '#745045'], [.5, '#41375b'], [.68, '#1c2450'], [1, '#0f1534']]) + '</defs>'
  + '<rect width="1120" height="92" fill="url(#tp-sky)"/><g fill="#fff"><circle cx="655" cy="14" r="1.3"/><circle cx="742" cy="56" r="1.1"/><circle cx="800" cy="12" r="1.4"/><circle cx="868" cy="50" r="1.1"/><circle cx="905" cy="17" r="1.3"/><circle cx="975" cy="12" r="1.1"/><circle cx="1096" cy="20" r="1.4"/></g>'
  + `<path d="M0 66Q190 46 390 64T770 60T1120 62V92H0Z" fill="url(#tp-far)"/><g fill="#4b373c">${tree(292, 66, .27)}${tree(268, 67, .16)}</g><g fill="#0e1729" opacity=".62">${tree(838, 66, .25)}</g>`
  + '<path d="M0 74Q270 60 560 72T1120 69V92H0Z" fill="url(#tp-near)"/></svg>';

/** One part of a clock as [number, unit]: 10 m, 30 s, 18 h, 3 d; an increment below an hour in minutes. */
const inUnit = (p, k, n) => (p === 'live' ? [n, k ? 's' : 'm'] : k ? (n < 1 ? [Math.round(n * 60), 'm'] : [n, 'h']) : n < 24 ? [n, 'h'] : [n / 24, 'd']);
const unit = (p, k, n) => { const [v, u] = inUnit(p, k, n); return `${v}<i>${u}</i>`; };
const plain = (html) => html.replace(/<\/?i>/g, '');
function total(p, [a, b]) {                                                      // what a clock comes to for one player over 30 turns
  if (p === 'live') { const m = Math.round(a + b * TURNS / 60), h = Math.floor(m / 60); return h ? `${h} h${m % 60 ? ` ${m % 60} min` : ''}` : `${m} min`; }
  return daysHours(Math.round(a + b * TURNS));
}
const pos = (i) => (i > 2 ? 50 : 0) + (i % 3 + .62) / 3.24 * 50;                 // where stop `i` is on the line, in %
function where(p, a) {                                                            // a clock of the player's own lies between its two stops, or a little outside them (not right of the last one of the turn-based side: the calendar is there)
  const s = STOPS.map((x, i) => [i, ...x]).filter((x) => x[1] === p);
  if (a <= s[0][2]) return pos(s[0][0]) - (a < s[0][2] ? 2.2 : 0);
  for (let k = 1; k < s.length; k++) if (a <= s[k][2]) return pos(s[k - 1][0] + Math.log(a / s[k - 1][2]) / Math.log(s[k][2] / s[k - 1][2]));
  return pos(s[s.length - 1][0]) + (a > s[s.length - 1][2] && p === 'live' ? 2.6 : 0);
}
const values = (p, k) => {                                                        // (within the server's limits)
  const r = p === 'live' ? limits : limits && limits.turn, [lo, hi] = r ? (k ? r.increment_range : r.start_range) : [0, Infinity], per = SECONDS[p][k];
  return VALUES[p][k].filter((n) => Math.round(n * per) >= lo && Math.round(n * per) <= hi);
};
const nearestValue = (k, n) => values(pace, k).reduce((a, b) => (Math.abs(b - n) < Math.abs(a - n) ? b : a));

/* The small panel: a row for the time and one for the increment. A turn-based clock has two fields a row (days and hours, hours and minutes), of which only one counts, the
   other is 0 and dimmed. From 1 day (1 hour of increment) on the second field is locked: there is no 1 d 12 h, so nobody can try to type it. A 0 in the first field opens it again. */
const NAME = ['Time', 'Increment'], UNIT = { m: 'minutes', s: 'seconds', d: 'days', h: 'hours' };
function fields(k) {                                                              // -> [[number, unit, whether it counts now], ...]
  const [v, u] = inUnit(pace, k, clock[pace][k]);
  return (pace === 'live' ? [u] : k ? ['h', 'm'] : ['d', 'h']).map((x) => [x === u ? v : 0, x, x === u]);
}
const lock = (e, on) => { const small = e.dataset.num[2] === '1'; e.parentNode.classList.toggle('off', !on); e.parentNode.classList.toggle('locked', small && !on); e.disabled = small && !on; };
const slide = (k) => { const l = values(pace, k); return { from: l[0], long: l[l.length - 1] - l[0] }; };          // (every second, minute, hour or day is as long on the slider as it lasts)
function row(k) {
  const { from: lo, long } = slide(k), v = clock[pace][k] - lo;
  return `<div class="row"><span>${NAME[k]}</span><input type="range" data-slide="${k}" min="0" max="${long}" step="any" value="${v}" style="--f:${v / long}" aria-label="${NAME[k]}"><span class="nums">`
    + fields(k).map(([n, u, on], i, all) => `<span class="num${on ? '' : i ? ' off locked' : ' off'}"><input${on || !i ? '' : ' disabled'} inputmode="numeric" autocomplete="off" data-long="${all.length > 1 && !i ? 1 : 2}" data-num="${k},${i}" value="${n}" aria-label="${NAME[k]}, ${UNIT[u]}"><i>${u}</i></span>`).join('') + '</span></div>';
}
function refresh(pop) {                                                           // the open panel with the clock in force; what the player holds (a slider, a number) is left alone
  for (const e of pop.querySelectorAll('[data-num]')) {
    const [k, i] = e.dataset.num.split(',').map(Number), [n, , on] = fields(k)[i];
    if (e === typing) continue;
    e.value = n;
    lock(e, on);
  }
  for (const e of pop.querySelectorAll('[data-slide]')) {
    const k = +e.dataset.slide, { from: lo, long } = slide(k);
    if (sliding !== k) e.value = clock[pace][k] - lo;
    e.style.setProperty('--f', (sliding === k ? +e.value : clock[pace][k] - lo) / long);
  }
  pop.querySelector('.sum b').textContent = total(pace, clock[pace]);
}

const panel = document.createElement('div');
function draw(focus) {
  const x = where(pace, clock[pace][0]), side = (p) => (p === 'live' ? 'pl' : 'pt');
  const cap = (p, name) => `<button type="button" class="cap ${side(p)}" role="radio" aria-checked="${pace === p}" data-pace="${p}"${p === 'turn' && !turnOn ? ' disabled' : ''}>${I(PACE_ICON[p])}${name}</button>`;
  const line = (p, from, to) => `<span class="ln ${side(p)}${pace === p ? '' : ' out'}" style="left:${pos(from)}%;right:${100 - pos(to)}%"></span>`;
  const stops = STOPS.map(([p, a, b], i) => {
    const on = pace === p && clock[p][0] === a && clock[p][1] === b, cls = side(p) + (pace === p ? '' : ' out'), at = `style="left:${pos(i)}%"`;
    return `<span class="st ${cls}" ${at}${Math.abs(pos(i) - x) < 2 ? ' hidden' : ''}></span><button type="button" class="lb ${cls}${on ? ' on' : ''}" ${at} data-stop="${i}" aria-pressed="${on}"${p === 'turn' && !turnOn ? ' disabled' : ''}>${plain(unit(p, 0, a))}<small>+${plain(unit(p, 1, b))}</small></button>`;
  }).join('');
  const [a, b] = clock[pace];
  const badge = `<div class="chip" style="left:${x}%"><span class="clock-readout"><span>${unit(pace, 0, a)}</span><b>+</b><span>${unit(pace, 1, b)}</span></span><button type="button" data-edit="1" aria-label="Customize the time" aria-expanded="${open}">${I(PENCIL, 2.3)}</button></div>`;
  const pop = open ? `<div class="tpop">${row(0)}${row(1)}<div class="sum">Up to <b>${total(pace, clock[pace])}</b> per player in ${TURNS} turns</div></div>` : '';
  panel.className = `tline ${pace}${open ? ' open' : ''}${turnOn ? '' : ' noturn'}`;
  const html = `<div class="bg">${LAND}<span class="dim a${pace === 'turn' ? ' on' : ''}"></span><span class="dim b${pace === 'live' ? ' on' : ''}"></span></div>`
    + `${cap('live', 'Real-time')}<div class="lane"><span class="cut"></span>${line('live', 0, 2)}${line('turn', 3, 5)}${stops}${badge}${pop}</div>${cap('turn', 'Turn-based')}`;
  const kept = open && drawn === pace && panel.querySelector('.tpop');
  if (kept) {                                                                      // the open panel stays while its slider is dragged or a number is typed; the line is drawn anew around it
    const lane = panel.querySelector('.lane'), fresh = document.createElement('div');
    fresh.innerHTML = html;
    for (const e of [...lane.children]) if (e !== kept) e.remove();
    for (const e of [...fresh.querySelector('.lane').children]) if (!e.matches('.tpop')) lane.insertBefore(e, kept);
    refresh(kept);
  } else panel.innerHTML = html;
  drawn = open ? pace : null;
  if (told !== pace) { told = pace; panel.dispatchEvent(new CustomEvent('pace-changed', { bubbles: true })); }          // (js/lobbies.js: which tables can be created)
  const chip = panel.querySelector('.chip'), left = chip.style.left;
  if (lastX && lastX !== left) { chip.style.left = lastX; chip.getBoundingClientRect(); chip.style.left = left; }          // (it slides over from where it was)
  lastX = left;
  place();
  if (focus) { const f = panel.querySelector(focus); if (f && !f.disabled) f.focus({ preventScroll: true }); else panel.querySelector('[data-edit]').focus({ preventScroll: true }); }
}
function place() {                                                                // the small panel stays within the time panel, its tip below the badge
  const pop = panel.querySelector('.tpop');
  if (!pop) return;
  const lane = panel.querySelector('.lane'), W = lane.offsetWidth, want = where(pace, clock[pace][0]) / 100 * W, half = pop.offsetWidth / 2, over = lane.offsetLeft;
  if (popAt === null) popAt = want / W;                                           // (it stays where it was opened: its sliders do not move away while the badge follows the time)
  const x = Math.max(half - over, Math.min(W + over - half, popAt * W)), edge = half - 26;
  pop.style.left = x + 'px';
  pop.style.setProperty('--tip', Math.max(-edge, Math.min(edge, want - x)) + 'px');
}
function pick(i) {
  const [p, a, b] = STOPS[i];
  if (p === 'turn' && !turnOn || pace === p && clock[p][0] === a && clock[p][1] === b) return false;
  pace = p; clock[p] = [a, b];
  return true;
}
function nearest(x) {
  const r = panel.querySelector('.lane').getBoundingClientRect(), q = (x - r.x) / r.width * 100;
  let i = 0;
  STOPS.forEach((_, k) => { if (Math.abs(pos(k) - q) < Math.abs(pos(i) - q)) i = k; });
  return i;
}
const leave = () => { if (panel.contains(document.activeElement) && document.activeElement.dataset.num) document.activeElement.blur(); };          // (a number that is still being typed counts)
const close = () => { if (open) { leave(); open = false; draw(); } };
let drag = null, from = null;                                                      // (from: the side and the clock the drag began with)
panel.setAttribute('role', 'group'); panel.setAttribute('aria-label', 'Clock');
panel.addEventListener('pointerdown', (e) => {
  if (e.button || e.target.closest('.tpop, [data-edit]') || !e.target.closest('.lane')) return;
  drag = e.clientX; from = { pace, clock: clock[pace] };
  if (!e.target.closest('.chip, [data-stop]') && pick(nearest(e.clientX))) draw();
});
addEventListener('pointermove', (e) => { if (drag !== null && (drag === true || Math.abs(e.clientX - drag) > 6)) { drag = true; if (pick(nearest(e.clientX))) { if (pace !== from.pace) clock[from.pace] = from.clock; draw(); } } });
for (const type of ['pointerup', 'pointercancel']) addEventListener(type, () => { drag = null; });
document.addEventListener('pointerdown', (e) => {
  if (!open || e.target.closest('.tpop, [data-edit]')) return;
  const b = !e.button && panel.contains(e.target) && e.target.closest('[data-stop], [data-pace]');
  close();                                                                         // (it draws the line anew: the button under the mouse is gone before its click, so what was pressed counts at once)
  if (!b || b.disabled) return;
  if (b.dataset.pace) pace = b.dataset.pace; else pick(+b.dataset.stop);
  draw();
}, true);
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && open) { leave(); open = false; draw('[data-edit]'); } });
addEventListener('resize', place);
const set = (k, n) => { clock[pace] = clock[pace].map((v, i) => (i === k ? n : v)); draw(); };
function typed(e) {                                                               // what the row of a number field says, in the units of the clock
  const [k, i] = e.dataset.num.split(',').map(Number), f = [...e.closest('.nums').querySelectorAll('input')].map((x) => parseInt(x.value, 10) || 0);
  if (pace === 'live') return f[0];
  const [big, small] = k ? [1, 1 / 60] : [24, 1], other = 1 - i;                  // (a 0 leaves the other field in force; 60 minutes or 24 hours and more are 1 of the bigger unit)
  const worth = (x) => (x ? Math.min(big, f[1] * small) : f[0] * big);
  return worth(f[i] ? i : other);
}
panel.addEventListener('input', (e) => {
  const d = e.target.dataset;
  if (d.slide) { sliding = +d.slide; set(sliding, nearestValue(sliding, slide(sliding).from + +e.target.value)); }
  else if (d.num) {
    const digits = (x) => (x || '').replace(/\D/g, ''), full = digits(e.target.value).replace(/^0+(?=\d)/, '');
    e.target.value = full.length > +d.long ? digits(e.data).slice(-d.long) || full.slice(0, d.long) : full;          // (a digit typed into a full field begins a new number)
    const k = +d.num[0], l = values(pace, k), n = typed(e.target), some = parseInt(e.target.value, 10);
    if (some) for (const x of e.target.closest('.nums').querySelectorAll('input')) { if (x !== e.target) x.value = 0; lock(x, x === e.target); }
    typing = e.target;
    if (some && n >= l[0] && n <= l[l.length - 1]) set(k, nearestValue(k, n));     // (a number outside the limits may still be growing: it waits until the field is left)
    else if (some === 0 && d.num[2] === '0' && pace === 'turn' && fields(k)[0][2]) set(k, l[0]);          // (0 days: the hours are open)
    typing = null;
    if (some && d.num[2] === '1' && !fields(k)[1][2]) { draw(); const f = e.target.closest('.nums').querySelector('input'); f.focus(); f.select(); }          // (24 hours are 1 day at once)
  }
});
panel.addEventListener('change', (e) => { if (e.target.dataset.slide) { sliding = null; draw(); } });
panel.addEventListener('focusin', (e) => { if (e.target.dataset.num) e.target.select(); });
panel.addEventListener('mousedown', (e) => {                                       // a click selects the whole number (the browser would put the cursor into it, and drop the selection of a field that is in use already)
  const n = e.button ? null : e.target.closest('.num');
  if (n) { e.preventDefault(); const f = n.querySelector('input'); if (f.disabled) return; f.focus({ preventScroll: true }); f.select(); }
});
panel.addEventListener('focusout', (e) => {
  const d = e.target.dataset, to = e.relatedTarget && e.relatedTarget.dataset;
  if (!d.num || to && to.num && to.num[0] === d.num[0]) return;                    // (from the days to the hours: the row is still being typed)
  const k = +d.num[0], n = nearestValue(k, typed(e.target));
  clock[pace] = clock[pace].map((v, i) => (i === k ? n : v));
  setTimeout(() => { if (open) draw(); });
});
panel.addEventListener('keydown', (e) => {                                         // the arrow keys go to the next value, on a slider and in a field
  const d = e.target.dataset, by = { ArrowUp: 1, ArrowDown: -1, ...(d.slide ? { ArrowRight: 1, ArrowLeft: -1 } : {}) }[e.key];
  if (!d.slide && !d.num) return;
  if (e.key === 'Enter') { e.preventDefault(); if (d.num) e.target.blur(); }        // (it must not send the form)
  if (!by) return;
  e.preventDefault();
  const k = +(d.slide || d.num[0]), l = values(pace, k), n = l[l.indexOf(nearestValue(k, clock[pace][k])) + by];
  if (n !== undefined) set(k, n);
  if (d.num) { const f = e.target.disabled ? e.target.closest('.nums').querySelector('input') : e.target; f.focus(); f.select(); }          // (from 23 h up to 1 d: on in the days)
});
panel.addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (!b || b.disabled) return;
  const d = b.dataset;
  if (d.edit) { open = !open; popAt = null; draw('[data-edit]'); } else if (d.pace) { pace = d.pace; draw(`[data-pace="${d.pace}"]`); } else if (d.stop) { if (pick(+d.stop)) draw(`[data-stop="${d.stop}"]`); }
});

/** The panel, drawn with the clock in force; `options` = `time_control` of GET /api/live/options (a server without turn-based games has no `turn` in it: that side is locked then). */
export function timePanel(options) {
  limits = options; turnOn = !!(options && options.turn);
  if (!turnOn) pace = 'live';
  draw();
  return panel;
}
export const placePanel = place;                                                  // (after the panel was put into the page)
/** The clock in force as the API takes it: {speed} for the two presets, else {start, increment} in seconds. */
export function chosenClock() {
  const [start, increment] = clock[pace].map((n, k) => Math.round(n * SECONDS[pace][k]));
  const speed = ['fast', 'normal'].find((s) => { const [a, b] = clockSeconds({ speed: s }); return a === start && b === increment; });
  return speed ? { speed } : { start, increment };
}
