// [module] The caster view of a tournament game on the play page (docs/casting_plan.md 7.4): a spectator whose account may cast this game sees "Caster mode", types the
// passphrase (POST /api/cast/<id>/unlock) and gets a cast session (kept in sessionStorage: closing the tab ends it, a reload keeps it). The page then drops the spectator
// socket and opens a caster socket (`/ws/<id>?cast=1`, the cast ticket is its first message, renewed over the socket before it expires). Every pushed caster state holds
// both seat views: the page draws the chosen side's view with the other player's own record put in, so both hands show; the side switch redraws every step. No action bar,
// no decisions (the page stays a spectator: S.play.seat is null). State: S.cast (state.js). Everything is drawn as text.
import { $, el } from './util.js';
import { S } from './state.js';
import { render } from './main.js';
import { pushLive } from './play.js';

const C = S.cast, P = S.play;
const RENEW_MS = 8 * 60 * 1000;                                              // (a cast ticket lasts 10 minutes)
const key = () => 'cast.' + P.id;

async function api(path, method = 'GET', body, session = C.session) {
  const headers = { 'Content-Type': 'application/json', ...(session ? { 'X-Cast-Session': session } : {}) };
  const res = await fetch('/api/cast/' + encodeURIComponent(P.id) + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  return { ok: res.ok, status: res.status, body: await res.json().catch(() => ({})) };
}

const clone = (x) => JSON.parse(JSON.stringify(x));
// The view to draw for the side `pov`: that seat's view (its prompt, its hidden choices), with the other seat's player record taken from that seat's own view (its hand,
// its endgame cards, what only it knows).
function merged(seats, pov) {
  const mine = seats && seats[String(pov)], theirs = seats && seats[String(1 - pov)];
  if (!mine || !mine.view) return null;
  const v = clone(mine.view);
  if (theirs && theirs.view && Array.isArray(theirs.view.players) && Array.isArray(v.players) && theirs.view.players[1 - pov]) v.players[1 - pov] = clone(theirs.view.players[1 - pov]);
  return v;
}

function redraw() {
  for (const st of S.replay.steps) {
    const v = st.castSeats && merged(st.castSeats, C.pov);
    if (v) st.state = { ...v, main_deck_known: 0 };
  }
  S.pov = C.pov;
  S.dockSel = { seat: C.pov, kind: 'hand' };
  S.dockHidden = false;
  render();
  drawBar();
}

// A caster state (pushed or read): becomes the push of a spectator, drawn from the chosen side.
function castPush(m) {
  if (!m || !m.seats || typeof m.version !== 'number') return;
  C.latest = m;
  const view = merged(m.seats, C.pov);
  if (!view) return;
  const before = S.replay.steps.length;
  pushLive({ version: m.version, status: m.status, label: m.label, view });
  for (let i = before; i < S.replay.steps.length; i++) S.replay.steps[i].castSeats = m.seats;
}

function setCasters(names) {
  P.casters = Array.isArray(names) ? names.filter((n) => typeof n === 'string') : [];
  drawBar();
}

async function ticket() {
  const r = await api('/ticket', 'POST', {});
  if (!r.ok) { leave(r.status === 403 ? 'The caster view was taken back.' : ''); return null; }
  return r.body.ticket;
}

async function connect() {
  let base = '';
  try { base = (await (await fetch('/api/live/config')).json()).ws_base || ''; } catch (e) { /* no config: poll */ }
  if (!base) {                                                              // (no socket server: ask every 2 seconds, the session is checked every time)
    C.refresh = setInterval(async () => {
      const r = await api('/view');
      if (!r.ok) { if (r.status === 403) leave('The caster view was taken back.'); return; }
      if (r.body.version > P.version) castPush(r.body);
    }, 2000);
    return;
  }
  const open = async () => {
    const t = await ticket();
    if (!t || !C.on) return;
    const ws = new WebSocket(base + '/ws/' + encodeURIComponent(P.id) + '?cast=1');
    C.socket = ws;
    let ping = null;
    ws.onopen = () => { ws.send(JSON.stringify({ type: 'ticket', ticket: t })); ping = setInterval(() => { try { ws.send('ping'); } catch (e) { /* closed */ } }, 25000); };
    ws.onmessage = (e) => {
      if (e.data === 'pong') return;
      let m;
      try { m = JSON.parse(e.data); } catch (err) { return; }
      if (m.type === 'state') castPush(m);
      else if (m.type === 'casters') setCasters(m.names);
      else if (m.type === 'status') { P.status = m.status; render(); }
    };
    ws.onclose = (e) => {
      clearInterval(ping);
      if (!C.on) return;
      if (e.code === 4003) { leave('The caster view was taken back.'); return; }
      if (['playing', 'waiting'].includes(P.status)) setTimeout(open, 3000);
    };
  };
  await open();
  C.refresh = setInterval(async () => {                                     // a fresh ticket before the old one expires (the object closes a socket whose ticket has expired)
    const t = await ticket();
    if (t && C.socket && C.socket.readyState === 1) C.socket.send(JSON.stringify({ type: 'ticket', ticket: t }));
  }, RENEW_MS);
}

async function enter(session) {
  C.session = session;
  const r = await api('/view');
  if (!r.ok) { C.session = null; try { sessionStorage.removeItem(key()); } catch (e) { /* none */ } return false; }
  try { sessionStorage.setItem(key(), session); } catch (e) { /* no storage: the tab keeps it in memory */ }
  if (P.socket) { P.socket.onclose = null; try { P.socket.close(); } catch (e) { /* closed */ } P.socket = null; }
  if (P.poll) { clearInterval(P.poll); P.poll = null; }
  C.on = true;
  document.body.classList.add('castpage');
  for (const st of S.replay.steps) st.castSeats = r.body.seats;            // (the moves before: text steps on the board of now)
  if (r.body.version > P.version) castPush(r.body);
  redraw();
  connect();
  return true;
}

function leave(why) {
  C.on = false;
  try { sessionStorage.removeItem(key()); } catch (e) { /* none */ }
  if (C.socket) { C.socket.onclose = null; try { C.socket.close(); } catch (e) { /* closed */ } }
  clearInterval(C.refresh);
  if (why) alert(why);
  location.reload();                                                        // (back to the plain spectator view)
}

function unlockForm(box) {
  const form = el('form', 'castunlock');
  const input = el('input');
  Object.assign(input, { type: 'password', autocomplete: 'off', placeholder: 'Passphrase', required: true, spellcheck: false });
  input.setAttribute('aria-label', 'Caster passphrase');
  const go = el('button', 'turnbtn confirm', 'Open the caster view');
  go.type = 'submit';
  const cancel = el('button', 'turnbtn', 'Cancel');
  cancel.type = 'button';
  cancel.onclick = () => drawBar();
  const msg = el('span', 'forkerror');
  form.append(input, go, cancel, msg);
  form.onsubmit = async (e) => {
    e.preventDefault();
    msg.textContent = '';
    go.disabled = true;
    const r = await api('/unlock', 'POST', { passphrase: input.value }, null);
    input.value = '';
    go.disabled = false;
    if (!r.ok) { msg.textContent = r.body.message || 'Refused.'; return; }
    if (!(await enter(r.body.session))) msg.textContent = 'The caster view could not be opened.';
  };
  box.replaceChildren(form);
  input.focus();
}

function drawBar() {                                                         // (its own card under the hidden info box of the Control pane, kept across renders)
  let box = $('castbar');
  if (!box) {
    const info = $('forkinfo');
    if (!info) return;
    box = el('div', 'castbar');
    box.id = 'castbar';
    box.setAttribute('aria-live', 'polite');
    info.after(box);
  }
  box.replaceChildren();
  if (P.casters.length && (P.seat !== null || C.on)) box.append(el('span', 'castnow', 'Casting now: ' + P.casters.join(', ')));
  if (!C.can && !C.on) return;
  if (!C.on) {
    const b = el('button', 'turnbtn', 'Caster mode');
    b.type = 'button';
    b.onclick = () => unlockForm(box);
    box.append(b);
    return;
  }
  box.append(el('b', 'castbadge', 'Caster view'));
  for (const seat of [0, 1]) {
    const name = S.replay.players[seat] ? S.replay.players[seat].name : 'Player ' + (seat + 1);
    const b = el('button', 'turnbtn' + (C.pov === seat ? ' confirm' : ''), name);
    b.type = 'button';
    b.title = 'See the game as ' + name + ' sees it';
    b.setAttribute('aria-pressed', String(C.pov === seat));
    b.onclick = () => { if (C.pov !== seat) { C.pov = seat; redraw(); } };
    box.append(b);
  }
  const out = el('button', 'turnbtn', 'Leave caster mode');
  out.type = 'button';
  out.onclick = () => leave('');
  box.append(out);
}

// The play page calls this once it has booted: a seat only learns who casts (pushed `casters`), a spectator may be a caster.
export async function castBoot() {
  drawBar();
  if (P.seat !== null) return;
  let stored = null;
  try { stored = sessionStorage.getItem(key()); } catch (e) { /* no storage */ }
  if (stored && (await enter(stored))) return;
  const r = await api('/status').catch(() => null);
  C.can = !!(r && r.ok && r.body.can_unlock);
  drawBar();
}

export function castersPushed(names) { setCasters(names); }
