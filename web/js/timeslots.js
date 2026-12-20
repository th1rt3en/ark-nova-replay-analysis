// [module] The match scheduler (docs/tournament_revamp_plan.md "Match scheduler", server: src/ark_nova/tournaments/timeslots.py): a week of 15-minute blocks
// (Sunday to Saturday, the dates of the current week in the header) on which a player drags to mark when they are free; the pattern repeats every week and is kept in the
// player's own time zone: {tz, slots: [[start, end], ...]} in minutes from Sunday 00:00.
// - `mountTimesEditor(root)`: the profile's table, saved as the account's default (GET / POST /api/me/timeslots).
// - `openTimesDialog(tournamentId, { onChange })`: the tournament page's table in a dialog: it opens with the times published to the tournament, else the default, else
//   empty; buttons Publish to this tournament, Save as my default, Copy from my default (GET / POST /api/tournaments/<id>/timeslots).
// - `scheduleBlock(row, { onChange })`: a series of the viewer (a row of GET /api/tournaments/mine, or GET /api/series/<id>/schedule): the proposal with Accept, the times
//   both players are free (a click proposes that time to the opponent, POST /api/series/<id>/time) or what is missing before times can be suggested.
// Everything is drawn as text; every time is shown in the reader's own zone (localtime.js). Styles: css/timeslots.css.
import { localTime } from './localtime.js';

const STEP = 15, PER_DAY = 96, DAY = 24 * 60, CELLS = 7 * PER_DAY;
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter((k) => k !== null && k !== undefined && k !== false)); return n; };
export const myZone = () => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'; } catch (e) { return 'UTC'; } };

async function api(method, path, body) {
  const res = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}

// the offset of a zone from UTC in minutes, now (for a pattern saved in another zone than the browser's: it is moved by the difference)
function offsetOf(tz, at = new Date()) {
  try {
    const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: tz, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric' })
      .formatToParts(at).map((x) => [x.type, x.value]));
    return Math.round((Date.UTC(+p.year, p.month - 1, +p.day, +p.hour, +p.minute) - Math.floor(at.getTime() / 60000) * 60000) / 60000);
  } catch (e) { return 0; }
}

// pattern <-> one flag per block, in the browser's zone
function toBits(pattern) {
  const bits = new Uint8Array(CELLS);
  if (!pattern || !Array.isArray(pattern.slots)) return bits;
  const shift = pattern.tz && pattern.tz !== myZone() ? offsetOf(myZone()) - offsetOf(pattern.tz) : 0;          // (the same moments, read in this zone)
  for (const [a, b] of pattern.slots) for (let m = a; m < b; m += STEP) bits[(((m + shift) / STEP) % CELLS + CELLS) % CELLS] = 1;
  return bits;
}
function toPattern(bits) {
  const slots = [];
  for (let i = 0; i < CELLS; i++) {
    if (!bits[i]) continue;
    let j = i; while (j < CELLS && bits[j]) j++;
    slots.push([i * STEP, j * STEP]); i = j;
  }
  return { tz: myZone(), slots };
}
const hoursOf = (bits) => bits.reduce((n, b) => n + b, 0) * STEP / 60;

// the dates of the current week, Sunday first
function weekDays() {
  const now = new Date(), sun = new Date(now.getFullYear(), now.getMonth(), now.getDate() - now.getDay());
  return Array.from({ length: 7 }, (_, k) => new Date(sun.getFullYear(), sun.getMonth(), sun.getDate() + k));
}
const hhmm = (min) => new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' }).format(new Date(2000, 0, 2, Math.floor(min / 60), min % 60));

/** The grid: drag over the blocks to mark them free (starting on a free block clears instead). Returns {get, set, root}. */
export function slotGrid(root, { pattern = null, onChange = () => {} } = {}) {
  let bits = toBits(pattern), anchor = null, mode = 1, over = null;
  const days = weekDays(), today = new Date().getDay();
  const fmtDay = new Intl.DateTimeFormat(undefined, { weekday: 'short' }), fmtDate = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
  const head = el('div', { className: 'tsghead' }, el('span', { className: 'tsgcorner' }),
    ...days.map((d, k) => el('span', { className: 'tsgday' + (k === today ? ' today' : '') }, el('b', {}, fmtDay.format(d)), el('small', {}, fmtDate.format(d)))));
  const body = el('div', { className: 'tsgbody' });
  const cells = [];
  for (let r = 0; r < PER_DAY; r++) {
    body.append(el('span', { className: 'tsgtime' + (r % 4 === 0 ? ' hour' : '') }, r % 4 === 0 ? hhmm(r * STEP) : ''));
    for (let d = 0; d < 7; d++) {
      const i = d * PER_DAY + r;
      const c = el('span', { className: 'tsgcell' + (r % 4 === 0 ? ' hour' : '') + (d === today ? ' today' : '') });
      c.dataset.i = String(i);
      cells[i] = c;
      body.append(c);
    }
  }
  const scroller = el('div', { className: 'tsgscroll' }, head, body);
  const summary = el('p', { className: 'tsgsum' });
  const clear = el('button', { type: 'button', className: 'tsgclear' }, 'Clear all');
  root.replaceChildren(scroller, el('div', { className: 'tsgfoot' }, summary, clear));
  const inRect = (i) => {
    if (anchor === null || over === null) return false;
    const [d0, r0, d1, r1] = [Math.floor(anchor / PER_DAY), anchor % PER_DAY, Math.floor(over / PER_DAY), over % PER_DAY];
    const d = Math.floor(i / PER_DAY), r = i % PER_DAY;
    return d >= Math.min(d0, d1) && d <= Math.max(d0, d1) && r >= Math.min(r0, r1) && r <= Math.max(r0, r1);
  };
  const paint = () => {
    for (let i = 0; i < CELLS; i++) {
      const on = anchor !== null && inRect(i) ? !!mode : !!bits[i];
      cells[i].classList.toggle('on', on);
      cells[i].classList.toggle('pend', anchor !== null && inRect(i));
    }
    const h = hoursOf(bits);
    summary.textContent = (h ? `${h % 1 ? h.toFixed(2).replace(/0$/, '') : h} hours a week` : 'No times marked yet') + ` · every week, in your time zone (${myZone()})`;
  };
  const cellAt = (x, y) => { const n = document.elementFromPoint(x, y); return n && n.classList && n.classList.contains('tsgcell') ? +n.dataset.i : null; };
  body.addEventListener('pointerdown', (e) => {
    const i = cellAt(e.clientX, e.clientY);
    if (i === null || e.button !== 0) return;
    e.preventDefault();
    anchor = over = i; mode = bits[i] ? 0 : 1;
    body.setPointerCapture(e.pointerId);
    paint();
  });
  body.addEventListener('pointermove', (e) => {
    if (anchor === null) return;
    const box = scroller.getBoundingClientRect(), top = box.top + head.offsetHeight;      // (at the top / bottom edge, or past it, the table scrolls along)
    if (e.clientY < top + 4) scroller.scrollTop -= 12; else if (e.clientY > box.bottom - 6) scroller.scrollTop += 12;
    const i = cellAt(e.clientX, Math.min(Math.max(e.clientY, top + 2), box.bottom - 4));
    if (i !== null && i !== over) { over = i; paint(); }
  });
  const end = () => {
    if (anchor === null) return;
    for (let i = 0; i < CELLS; i++) if (inRect(i)) bits[i] = mode;
    anchor = over = null;
    paint(); onChange();
  };
  body.addEventListener('pointerup', end);
  body.addEventListener('pointercancel', end);
  clear.onclick = () => { if (!hoursOf(bits) || confirm('Clear every marked time?')) { bits = new Uint8Array(CELLS); paint(); onChange(); } };
  paint();
  requestAnimationFrame(() => {                                                       // (opens at the earliest marked time of any day, else at 08:00)
    let first = PER_DAY;
    for (let i = 0; i < CELLS; i++) if (bits[i]) first = Math.min(first, i % PER_DAY);
    scroller.scrollTop = Math.max(0, (first < PER_DAY ? Math.max(0, Math.floor(first / 4) * 4 - 4) : 8 * 4) * (cells[0].offsetHeight || 11));
  });
  return { root, get: () => toPattern(bits), set: (p) => { bits = toBits(p); paint(); }, empty: () => !hoursOf(bits) };
}

/** The profile's table: the account's default play times. */
export async function mountTimesEditor(root) {
  let d;
  try { d = await api('GET', '/me/timeslots'); } catch (e) { return false; }
  const note = el('p', { className: 'tsnote' });
  const gridBox = el('div', { className: 'tsgrid' });
  const save = el('button', { type: 'button', className: 'go' }, 'Save my play times');
  root.replaceChildren(el('p', { className: 'muted small' }, 'Drag over the table to mark when you are usually free to play (drag over marked blocks to clear them). These are your default times: a tournament page lets you publish them to the tournament, so your opponents get suggested times.'),
    gridBox, el('div', { className: 'tsbtns' }, save, note));
  const grid = slotGrid(gridBox, { pattern: d.default, onChange: () => { note.textContent = 'Not saved yet.'; note.className = 'tsnote dirty'; } });
  note.textContent = d.default ? 'Saved.' : 'Nothing saved yet.';
  save.onclick = async () => {
    save.disabled = true;
    try { await api('POST', '/me/timeslots', { pattern: grid.get() }); note.textContent = 'Saved.'; note.className = 'tsnote ok'; }
    catch (e) { note.textContent = e.message; note.className = 'tsnote err'; }
    finally { save.disabled = false; }
  };
  return true;
}

/** The tournament page's dialog: edit, publish to the tournament, save as default, copy from default. */
export async function openTimesDialog(tournamentId, { onChange = () => {} } = {}) {
  let d;
  try { d = await api('GET', `/tournaments/${encodeURIComponent(tournamentId)}/timeslots`); } catch (e) { alert(e.message); return; }
  const shade = el('div', { className: 'tsdlgshade' });
  const note = el('p', { className: 'tsnote' });
  const gridBox = el('div', { className: 'tsgrid' });
  const publish = el('button', { type: 'button', className: 'go' }, 'Publish to this tournament');
  const saveDef = el('button', { type: 'button' }, 'Save as my default');
  const copyDef = el('button', { type: 'button' }, 'Copy from my default');
  const close = el('button', { type: 'button', className: 'tsclose', ariaLabel: 'Close' }, '×');
  const dlg = el('div', { className: 'tsdlg', role: 'dialog', ariaModal: 'true', ariaLabel: 'Your play times' }, close,
    el('h2', {}, 'Your play times'),
    el('p', { className: 'tsintro' }, 'Drag over the table to mark when you are free (drag over marked blocks to clear them). Publish them to this tournament: once you and your opponent have both published, your series gets suggested times you are both free.'),
    gridBox, note, el('div', { className: 'tsbtns' }, publish, saveDef, copyDef));
  shade.append(dlg);
  document.body.append(shade);
  const state = () => { note.className = 'tsnote'; note.textContent = d.published ? 'Published to this tournament.' : d.default ? 'Not published to this tournament yet (this is your default).' : 'Not published to this tournament yet.'; };
  const grid = slotGrid(gridBox, { pattern: d.published || d.default, onChange: () => { note.textContent = 'Changed: publish to update this tournament, or save as your default.'; note.className = 'tsnote dirty'; } });
  state();
  copyDef.disabled = !d.default;
  const busy = async (btn, fn) => { btn.disabled = true; try { await fn(); } catch (e) { note.textContent = e.message; note.className = 'tsnote err'; } finally { btn.disabled = false; copyDef.disabled = !d.default; } };
  publish.onclick = () => busy(publish, async () => {
    if (grid.empty() && !confirm('No time is marked: publish nothing (your series get no suggestions)?')) return;
    d = await api('POST', `/tournaments/${encodeURIComponent(tournamentId)}/timeslots`, { pattern: grid.empty() ? null : grid.get() });
    note.textContent = d.published ? 'Published: your opponents get suggested times.' : 'Removed from this tournament.'; note.className = 'tsnote ok';
    onChange(d);
  });
  saveDef.onclick = () => busy(saveDef, async () => { const r = await api('POST', '/me/timeslots', { pattern: grid.get() }); d.default = r.default; note.textContent = 'Saved as your default (on your profile).'; note.className = 'tsnote ok'; });
  copyDef.onclick = () => { if (d.default) { grid.set(d.default); note.textContent = 'Copied from your default: publish to use it here.'; note.className = 'tsnote dirty'; } };
  const shut = () => { shade.remove(); document.removeEventListener('keydown', key); };
  const key = (e) => { if (e.key === 'Escape') shut(); };
  close.onclick = shut;
  shade.addEventListener('pointerdown', (e) => { if (e.target === shade) shut(); });
  document.addEventListener('keydown', key);
  publish.focus();
}

const span = (a, b) => {
  const s = new Date(a), e = new Date(b);
  const day = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short' }).format(s);
  const t = (x) => new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' }).format(x);
  return { day, from: t(s), to: t(e) };
};

/** The scheduling of one series for its player: `x` = {series, opponent, side, schedule: {published, suggestions, proposal, need_minutes}}. */
export function scheduleBlock(x, { onChange = () => {}, say = () => {} } = {}) {
  const sch = x.schedule || {}, side = x.side, other = side === 'a' ? 'b' : 'a', opp = x.opponent || 'your opponent';
  const box = el('div', { className: 'tsched' });
  const p = sch.proposal;
  const act = async (btn, path, body) => { btn.disabled = true; say(''); try { await api('POST', `/series/${encodeURIComponent(x.series)}/${path}`, body); onChange(); } catch (e) { say(e.message); btn.disabled = false; } };
  if (p) {
    const mineProposed = p.by_side === side, okMe = p.confirmed && p.confirmed[side], okThem = p.confirmed && p.confirmed[other];
    const line = el('p', { className: 'tsprop' + (p.agreed && !p.passed ? ' agreed' : '') + (p.passed ? ' passed' : '') });
    const when = el('b', {}, localTime(p.time));
    if (p.agreed && p.passed) line.append('You agreed on ', when, '. That time has passed: no problem, pick another time below or press Ready on the match page when you are both there.');
    else if (p.agreed) line.append('Agreed: ', when, p.all_games ? '' : ' (the next game)', '.');
    else if (mineProposed || okMe) line.append('You proposed ', when, `. Waiting for ${opp} to accept.`);
    else {
      line.append(`${p.by || opp} proposed `, when, '. ');
      if (!okMe) { const b = el('button', { type: 'button', className: 'go' }, 'Accept'); b.onclick = () => act(b, 'accept_time', { time: p.time }); line.append(b); }
    }
    box.append(line);
  }
  const pub = sch.published || {};
  if (sch.suggestions && sch.suggestions.length) {
    box.append(el('p', { className: 'tssub' }, `You are both free${p && !p.passed ? ' (click one to propose another time)' : ' (click one to propose it)'}:`));
    const list = el('div', { className: 'tschips' });
    for (const s of sch.suggestions) {
      const t = span(s.start, s.end);
      const b = el('button', { type: 'button', className: 'tschip' + (p && p.time === s.start ? ' cur' : '') }, el('b', {}, t.day), ` ${t.from}`, el('small', {}, ` free until ${t.to}`));
      b.onclick = () => { if (confirm(`Propose ${localTime(s.start)} to ${opp}${(x.format || '') && x.format !== 'Bo1' ? ' for every game of the series still to play' : ''}?`)) act(b, 'time', { time: s.start }); };
      list.append(b);
    }
    box.append(list);
  } else if (pub[side] && pub[other]) box.append(el('p', { className: 'tssub' }, `No time in the next two weeks (before the deadline) when you are both free for ${sch.need_minutes || 60} minutes. Change your play times, or agree on a time in the series chat.`));
  else if (!pub[side] && !pub[other]) box.append(el('p', { className: 'tssub' }, `Publish your play times to get suggested times. ${opp} has not published theirs yet either.`));
  else if (!pub[side]) box.append(el('p', { className: 'tssub' }, `${opp} has published their play times: publish yours to see when you are both free.`));
  else box.append(el('p', { className: 'tssub' }, `Waiting for ${opp} to publish their play times: then you see when you are both free.`));
  return box;
}
