// [module] The caster view of a tournament game on the play page (docs/casting_plan.md 7.4): a spectator whose account may cast this game finds a "Caster view" row in
// the Control tab of the settings (gear), types the passphrase (POST /api/cast/<id>/unlock) and gets a cast session (kept in sessionStorage: closing the tab ends it, a reload keeps it). The page then drops the spectator
// socket and opens a caster socket (`/ws/<id>?cast=1`, the cast ticket is its first message, renewed over the socket before it expires). Every pushed caster state holds
// both seat views: the page draws the chosen side's view (both hands stay shown); the eyes next to the names switch the side and redraw every step. No action bar,
// no decisions (the page stays a spectator: S.play.seat is null). State: S.cast (state.js). Everything is drawn as text.
// The live cursor (7.5): a player's page of a tournament game sends its cursor over the seat socket while casters are in the view (at most every CURSOR_MS, only when it
// moved): the position in the 1920-px layout and the card / action card / building under it. The Table object relays it to the casters only; the caster page draws the
// cursor of the chosen side with a label and outlines the same thing on its own page (its layout may differ). A caster can hide it (localStorage `cast.cursor`).
import { $, el, title } from './util.js';
import { S } from './state.js';
import { render } from './main.js';
import { pushLive } from './play.js';
import { cardName } from './cards.js';
import { buildMoveList, go } from './playback.js';
import { settingsChip } from './settings.js';

const C = S.cast, P = S.play;
const RENEW_MS = 8 * 60 * 1000;                                              // (a cast ticket lasts 10 minutes)
const key = () => 'cast.' + P.id;
const CURSOR_MS = 100, CURSOR_KEY = 'cast.cursor', CURSOR_ID = /^[A-Za-z0-9_|.,:#-]{1,32}$/;
const DESIGN_W = 1920, DESIGN_H = 8000;                                      // (the Table object refuses a sample outside these)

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
  paintCursor(cursors[C.pov]);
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
  paintCursor(cursors[C.pov]);                                              // (the page was drawn again: outline the target again)
}

// ---- the live cursor ---------------------------------------------------------------------------------------------------------------------------
// The thing under a player's cursor, in words both pages know: a card (in the hand dock, the shared area or elsewhere), an action card, a building.
function targetOf(node) {
  const e = node && node.closest ? node.closest('[data-key],[data-action-type],[data-bid]') : null;
  if (!e) return null;
  const t = e.dataset.key ? { k: e.closest('#dock') ? 'hand' : e.closest('#shared') ? 'display' : 'card', id: e.dataset.key }
    : e.dataset.actionType ? { k: 'action', id: e.dataset.actionType } : { k: 'building', id: e.getAttribute('data-bid') || '' };
  return CURSOR_ID.test(t.id) ? t : null;
}

let sentAt = 0, pending = null, sendTimer = null;
const sending = () => P.seat !== null && P.tournament && P.casters.length > 0 && P.socket && P.socket.readyState === 1;
function send(m) { try { P.socket.send(JSON.stringify({ type: 'cursor', ...m })); } catch (e) { /* closing */ } }
function flush() {
  sendTimer = null;
  const p = pending;
  pending = null;
  if (!p || !sending()) return;
  sentAt = Date.now();
  send(p);
}
function onMove(e) {
  if (!sending()) return;
  const z = S.scaled ? S.scale : 1;
  const x = Math.min(DESIGN_W, Math.max(0, (e.clientX + window.scrollX) / z)), y = (e.clientY + window.scrollY) / z;
  if (!(y >= 0 && y <= DESIGN_H)) return;
  const t = targetOf(e.target);
  pending = t ? { x, y, t } : { x, y };
  if (!sendTimer) sendTimer = setTimeout(flush, Math.max(0, CURSOR_MS - (Date.now() - sentAt)));
}
function startSending() {
  document.addEventListener('mousemove', onMove, { passive: true });
  document.documentElement.addEventListener('mouseleave', () => { pending = null; if (sending()) send({ off: true }); });
}

const cursors = {};                                                          // seat -> its last sample (the caster page)
let outlined = null;
const shown = () => { try { return localStorage.getItem(CURSOR_KEY) !== 'off'; } catch (e) { return true; } };
function labelOf(t) {
  if (t.k === 'action') return 'Action card: ' + title(t.id);
  if (t.k === 'building') return title(t.id.split('|')[0].replace(/_/g, ' '));
  let name = t.id;
  try { name = cardName(t.id) || t.id; } catch (e) { /* not a card we know */ }
  return (t.k === 'hand' ? 'Hand: ' : t.k === 'display' ? 'Display: ' : '') + name;
}
function findTarget(t, seat) {
  const q = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s.replace(/["\\]/g, ''));
  if (t.k === 'action') return document.querySelector('[data-action-type="' + q(t.id) + '"][data-action-seat="' + seat + '"]:not(.cm-action-shell)');
  if (t.k === 'building') return document.querySelector('[data-bid="' + q(t.id) + '"][data-bseat="' + seat + '"]');
  const scope = (t.k === 'hand' ? $('dock') : t.k === 'display' ? $('shared') : null) || document;
  return scope.querySelector('[data-key="' + q(t.id) + '"]');
}
function paintCursor(m) {
  if (!C.on) return;
  let dot = $('castcursor');
  if (!dot) {
    dot = el('div', 'castcursor');
    dot.id = 'castcursor';
    dot.setAttribute('aria-hidden', 'true');
    dot.append(el('i'), el('span', 'castcursorlabel'));
    document.body.append(dot);
  }
  if (outlined) { outlined.classList.remove('casthl'); outlined = null; }
  if (!m || m.off || !shown()) { dot.hidden = true; return; }
  dot.hidden = false;
  dot.style.left = m.x + 'px';
  dot.style.top = m.y + 'px';
  dot.lastChild.textContent = m.t ? labelOf(m.t) : '';                     // (text: a sample comes from a player's page)
  const node = m.t ? findTarget(m.t, m.seat) : null;
  if (node) { node.classList.add('casthl'); outlined = node; }
}
function cursorPushed(m) {
  if (m.seat !== 0 && m.seat !== 1) return;
  cursors[m.seat] = m;
  if (m.seat === C.pov) paintCursor(m);
}

// The moves before the page was opened are text steps in the spectator's words (play.js `playLoad`). A caster reads them in full (GET /api/cast/<id>/log: the line of
// the record, cards named), one step per move like the moves pushed later.
async function relabelPast() {
  const r = await api('/log').catch(() => null);
  if (!r || !r.ok || !Array.isArray(r.body.log)) return;
  const full = new Map(r.body.log.filter((e) => e && typeof e.label === 'string' && e.label && typeof e.version === 'number').map((e) => [e.version, e.label]));
  const out = [], done = new Set();
  for (const st of S.replay.steps) {
    if (!st.log_only || !full.has(st.version)) { out.push(st); continue; }
    if (done.has(st.version)) continue;                                     // (the other lines of that move: one step now)
    done.add(st.version);
    const step = { ...st, label: full.get(st.version), label_pov: null };
    delete step.subNext;
    out.push(step);
  }
  if (!done.size) return;
  out.forEach((st, i) => { st.index = i; });
  S.replay.steps.splice(0, S.replay.steps.length, ...out);
  buildMoveList();
  const jump = $('jump');
  if (jump) jump.max = out.length - 1;
  go(out.length - 1);
}

function setCasters(names) {
  P.casters = Array.isArray(names) ? names.filter((n) => typeof n === 'string') : [];
  drawBar();
}

async function ticket() {
  const r = await api('/ticket', 'POST', {}).catch(() => null);
  if (r && r.status === 403) { leave('The caster view was taken back.'); return null; }
  return r && r.ok ? r.body.ticket : null;                                  // (any other failure: try again later)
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
    if (!C.on) return;
    if (!t) { setTimeout(open, 5000); return; }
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
      else if (m.type === 'cursor') cursorPushed(m);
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
  const chat = $('chatroot'), form = chat && chat.querySelector('.chatform');
  if (form && !chat.querySelector('.castchatwarn')) chat.insertBefore(el('p', 'castchatwarn', 'The players read this chat: say nothing about the hidden cards.'), form);
  await relabelPast();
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

// The casting rows of the settings' Control tab (#castSettings, settings.js): no zone of their own on the page. A player of a tournament game reads that the cursor is
// shared and who casts now; a spectator who may cast unlocks the caster view there; a caster turns the cursor on / off and leaves. The side is chosen with the eyes
// next to the players' names (pov.js, event `castpov`), as in a replay.
const row = (icon, label, ...rest) => { const r = el('div', 'setrow castrow'); r.append(settingsChip(icon), el('span', 'setlabel', label), ...rest); return r; };
const value = (text) => el('span', 'setvalue', text);
function button(text, onclick) { const b = el('button', 'castbtn', text); b.type = 'button'; b.onclick = onclick; return b; }

function unlockRows() {
  const form = el('form', 'castunlock');
  const input = el('input');
  Object.assign(input, { type: 'password', autocomplete: 'off', placeholder: 'Passphrase', required: true, spellcheck: false });
  input.setAttribute('aria-label', 'Caster passphrase');
  const go = el('button', 'castbtn', 'Open');
  go.type = 'submit';
  form.append(input, go);
  const msg = el('div', 'setrow castmsg');
  msg.hidden = true;
  form.onsubmit = async (e) => {
    e.preventDefault();
    msg.hidden = true;
    go.disabled = true;
    const r = await api('/unlock', 'POST', { passphrase: input.value }, null);
    input.value = '';
    go.disabled = false;
    if (r.ok && (await enter(r.body.session))) return;
    msg.textContent = r.ok ? 'The caster view could not be opened.' : r.body.message || 'Refused.';
    msg.hidden = false;
  };
  return [row('cast', 'Caster view', form), msg];
}

function drawBar() {
  const box = $('castSettings');
  if (!box) return;
  if (box.querySelector('.castunlock input') === document.activeElement) return;      // (someone is typing the passphrase: the rows stay)
  const rows = [];
  if (P.seat !== null && P.tournament) rows.push(row('cursor', 'Your cursor', value('Shared with the casters')));
  if (P.casters.length && (P.seat !== null || C.on)) rows.push(row('cast', 'Casting now', value(P.casters.join(', '))));
  if (C.can && !C.on) rows.push(...unlockRows());
  if (C.on) {
    const sw = el('input');
    sw.type = 'checkbox';
    sw.className = 'setswitch';
    sw.checked = shown();
    sw.id = 'castCursorSwitch';
    sw.onchange = () => {
      try { localStorage.setItem(CURSOR_KEY, sw.checked ? 'on' : 'off'); } catch (e) { /* no storage: this page only */ }
      paintCursor(cursors[C.pov]);
    };
    const cur = el('label', 'setrow castrow');
    cur.htmlFor = sw.id;
    cur.append(settingsChip('cursor'), el('span', 'setlabel', "Player's cursor"), sw);
    const out = button('Leave caster view', () => leave(''));
    out.style.marginLeft = 'auto';
    rows.push(cur, row('cast', 'Sides: the eyes by the names', out));
  }
  box.replaceChildren(...rows);
  box.hidden = !rows.length;
}

// The play page calls this once it has booted: a seat only learns who casts (pushed `casters`), a spectator may be a caster.
export async function castBoot() {
  drawBar();
  const lobby = await fetch('/api/games/' + encodeURIComponent(P.id), { cache: 'no-store' }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
  P.tournament = !!(lobby && lobby.tournament);                             // (a tournament game: a player's cursor goes to the casters; a true tie is the second player's win)
  if (P.seat !== null) {
    if (P.tournament) startSending();
    drawBar();
    return;
  }
  let stored = null;
  try { stored = sessionStorage.getItem(key()); } catch (e) { /* no storage */ }
  if (stored && (await enter(stored))) return;
  const r = await api('/status').catch(() => null);
  C.can = !!(r && r.ok && r.body.can_unlock);
  drawBar();
}

export function castersPushed(names) { setCasters(names); }

document.addEventListener('castpov', (e) => { if (C.on && (e.detail === 0 || e.detail === 1) && C.pov !== e.detail) { C.pov = e.detail; redraw(); } });
