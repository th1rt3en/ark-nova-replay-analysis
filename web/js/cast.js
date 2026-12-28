// [module] The caster view of a tournament game on the play page (docs/casting_plan.md 7.4): a spectator whose account may cast this game finds a "Caster view" row in
// the Control tab of the settings (gear), types the passphrase (POST /api/cast/<id>/unlock) and gets a cast session (kept in sessionStorage: closing the tab ends it, a reload keeps it). The page then drops the spectator
// socket and opens a caster socket (`/ws/<id>?cast=1`, the cast ticket is its first message, renewed over the socket before it expires). Every pushed caster state holds
// both seat views: the page draws the chosen side's view (both hands stay shown); the eyes next to the names switch the side. The log is the chosen player's: their
// words and what they could not see hidden (each seat's lines, kept for every move the page saw and read from GET /api/cast/<id>/log for the others), built again for
// every switch of side, every reload and every gap after a lost connection (`rebuild`). No action bar, no decisions (the page stays a spectator: S.play.seat is null). State: S.cast (state.js). Everything is drawn as text.
// The live cursor (7.5): a caster page tells the Table object whose cursor it follows ({type: "watch", seat}: the chosen side, null while the cursor is hidden); a
// player's page sends its cursor over the seat socket only while its seat is followed (pushed `casters` message, `watch`): a sample every SAMPLE_MS when it moved by
// MOVE_PX or reached another target, BATCH samples to a message (so a few messages a second): the position in the 1920-px layout and the card / action card / building
// under it. The Table object relays it to the casters that follow that seat; the caster page plays a batch back at the pace it was taken, draws the cursor
// (no label: no tooltips, owner 2026-12-22) and outlines the same thing on its own page (its layout may differ). A caster can hide it (localStorage `cast.cursor`, which also stops the player's page sending).
import { chatCasters } from './chatwin.js';
import { castersChanged, viewersPushed } from './spectators.js';
import { $, el, seatRawColor } from './util.js';
import { S } from './state.js';
import { render } from './main.js';
import { dropLiveQueue, liveVersion, playStep, pushLive } from './play.js';
import { applyPatch, liveLineSteps, logLines } from './live-lines.js';
import { stageBreaks } from './break-stages.js';
import { buildMoveList, go } from './playback.js';
import { settingsChip } from './settings.js';
import { closeWin, confirmWin } from './livewin.js';

const C = S.cast, P = S.play;
const RENEW_MS = 8 * 60 * 1000;                                              // (a cast ticket lasts 10 minutes)
const key = () => 'cast.' + P.id;
const SAMPLE_MS = 100, BATCH = 3, MOVE_PX = 3, CURSOR_KEY = 'cast.cursor', CURSOR_ID = /^[A-Za-z0-9_|.,:#-]{1,32}$/;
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
  const other = 1 - pov, td = theirs && theirs.view && theirs.view.draft, tm = theirs && theirs.view && theirs.view.map_select;
  if (v.draft && td && v.draft.stage !== 'done') {                          // (the action card draft: each seat's view has only its own offers, picks and choice; the casters see both, whatever side is chosen; owner 2026-12-21)
    for (const k of ['offers', 'picked', 'kept', 'choice', 'chosen']) if (Array.isArray(v.draft[k]) && Array.isArray(td[k])) v.draft[k][other] = clone(td[k][other]);
  }
  if (v.map_select && tm && Array.isArray(v.map_select.offers) && Array.isArray(tm.offers)) v.map_select.offers[other] = clone(tm.offers[other]);          // (the map offers, the same way)
  return v;
}

// ---- the log of the chosen side ---------------------------------------------------------------------------------------------------------------
const seen = new Map();                                                      // version -> the caster state of that move (both seats), for every move the page saw
let logEntries = [];                                                         // GET /api/cast/<id>/log: [{version, label, seats: {0, 1}, subs: {0, 1}}], every move of the game
let queue = Promise.resolve();                                               // (the pushes are taken one after the other: a gap waits for the log)

async function loadLog() {
  const r = await api('/log').catch(() => null);
  if (r && r.ok && Array.isArray(r.body.log)) logEntries = r.body.log.filter((e) => e && typeof e.version === 'number');
}
// What the page of seat `pov` was sent for this move (its line, its lines one by one with its boards), without its decision.
function item(m, pov) {
  const s = (m.seats && m.seats[String(pov)]) || {};
  return { version: m.version, status: m.status, label: s.label || '', view: s.view, subs: s.subs, sub_label: s.sub_label };
}
// What the caster page draws for a move: the chosen seat's lines, every board with both hands (the move's own view merged, and each line's board merged with the other
// seat's board of the same line), and the revealed cards on the last step. It all goes into the steps before they are drawn: drawing the last step again afterwards (as
// before 2026-12-21) cancelled every card flight of the move (card-motion.js `beforeRender`), and the other hand flipped between hidden (the lines) and open (the last step).
function castItem(m, pov) {
  const p = item(m, pov), full = merged(m.seats, pov);
  if (!p.view || !full) return null;
  const other = (m.seats && m.seats[String(1 - pov)]) || {}, mine = Array.isArray(p.subs) ? p.subs : [], theirs = Array.isArray(other.subs) && other.view && other.subs.length === mine.length ? other.subs : null;
  const subs = mine.map((x, k) => {
    const board = applyPatch(p.view, x.patch), seats = { [String(pov)]: { view: board } };
    if (theirs) seats[String(1 - pov)] = { view: applyPatch(other.view, theirs[k].patch) };          // (the same line on the other seat's page: its own hand is open there)
    return { label: x.label, patch: { '=': merged(seats, pov) || board } };
  });
  return { ...p, view: full, subs, castReveal: revealOf(m, pov) };
}
// A move the page saw (for `rebuild`): the same steps as when it was pushed.
function stepsOf(m, pov, index) {
  const p = castItem(m, pov);
  if (!p) return [];
  const out = liveLineSteps(p, playStep(p, index)).map((st) => ({ ...st, actions: [], options: null }));
  if (out.length) out[out.length - 1].castReveal = p.castReveal;
  return out;
}
// The cards a seat has revealed and must choose from (Hunter / Perception / Scuba Dive / Scavenging, `reveal` of the caster state, live/projection.py `caster_reveal`): the lightbox of the
// replay without its Back / Next (action-bar.js), owner 2026-12-21. Only the followed player's (`pov`), as in a replay: the other player's reveal opens no lightbox (owner 2026-12-22).
function revealOf(m, pov) {
  const r = m && m.reveal;
  if (!r || r.seat !== pov || !Array.isArray(r.cards) || !r.cards.length || (r.seat !== 0 && r.seat !== 1)) return null;
  const seat = r.seat, view = m.seats && m.seats[String(seat)] && m.seats[String(seat)].view;
  if (r.kind === 'assertion') return { seat, effect: 'assertion', cards: r.cards.slice(), kept: null };
  if (r.kind === 'adapt') {                                                 // (Adapt / Resistance: the endgame cards held, then the ones just drawn, as on the player's page)
    const held = ((view && view.players && view.players[seat] && view.players[seat].endgame_hand) || []).filter((k) => typeof k === 'string' && k !== '?');
    const cards = held.concat(r.cards.filter((k) => !held.includes(k)));
    return { seat, effect: 'adapt', cards, fresh: cards.filter((k) => !held.includes(k)), out: null, points: r.points || null };
  }
  if (r.kind === 'horse') return { seat, effect: 'horse', cards: r.cards.slice().reverse(), pile: (r.pile && r.pile.length ? r.pile : view && view.main_discard) || [], kept: null, held: [] };
  const effect = r.kind === 'scavenge' ? 'scavenging' : r.filter === 'animal' ? 'hunter' : r.filter === 'sponsor' ? 'scuba dive' : 'perception';
  return { seat, effect, cards: r.cards.slice(), kept: null };
}
// Every step again, for the chosen side, up to the version `upTo`: the moves the page saw with their boards, the others as text steps on the board of now (as a page
// opened in the middle of a game shows them). The page stays on the move it showed, or goes to the end when it was there.
function rebuild(upTo) {
  const now = C.latest && merged(C.latest.seats, C.pov);
  if (!now) return;
  const pov = String(C.pov), out = [], byLog = new Map(logEntries.map((e) => [e.version, e]));
  const versions = [...new Set([...byLog.keys(), ...seen.keys()])].filter((v) => v <= upTo).sort((x, y) => x - y);
  for (const v of versions) {
    if (seen.has(v)) { out.push(...stepsOf(seen.get(v), C.pov, out.length)); continue; }
    const e = byLog.get(v), label = (e.seats && e.seats[pov]) || e.label;
    if (!label) continue;
    for (const x of logLines({ label, subs: (e.subs && e.subs[pov]) || 0 })) {
      out.push({ ...playStep({ version: v, label: x.label, view: now }, out.length), label: x.label, log_only: true, options: null, actions: [], ...(x.subNext ? { subNext: true } : {}) });
    }
  }
  if (!out.length) out.push(playStep({ version: upTo, label: '', view: now }, 0));
  out.forEach((st, i) => { st.index = i; });
  const was = S.replay.steps[S.step], atEnd = !was || S.step >= S.replay.steps.length - 1;
  S.replay.steps.splice(0, S.replay.steps.length, ...out);
  stageBreaks(S.replay);
  buildMoveList();
  const jump = $('jump');
  if (jump) jump.max = out.length - 1;
  let to = out.length - 1;
  if (!atEnd && was && typeof was.version === 'number') { const k = out.findLastIndex((st) => st.version === was.version); if (k >= 0) to = k; }
  go(to);
}

function redraw() {
  S.pov = C.pov;
  S.dockSel = { seat: C.pov, kind: 'hand' };
  S.dockHidden = false;
  const upTo = liveVersion();
  dropLiveQueue();                                                           // (a switch of side: the waiting moves are built again for the new side)
  rebuild(upTo);
  P.version = upTo;
  render();
  drawBar();
  paintCursor(cursors[C.pov]);
}

// A caster state (pushed or read): the chosen seat's push (its line and its boards), then its last step gets the board with both hands. A version that skips some (the
// socket was lost, the page polls) reads the log and builds every step again first, so no move shows in a spectator's words.
async function castPushNow(m) {
  if (!m || !m.seats || typeof m.version !== 'number') return;
  seen.set(m.version, m);
  if (m.version <= liveVersion()) return;                                  // (moves waiting to be shown count as taken in: play.js `pushLive`)
  C.latest = m;
  if (m.version > liveVersion() + 1) {
    dropLiveQueue();                                                         // (the waiting moves are in `seen`: the rebuild makes their steps)
    await loadLog();
    rebuild(m.version - 1);
    P.version = m.version - 1;
  }
  const it = castItem(m, C.pov);
  if (it) pushLive(it);
  paintCursor(cursors[C.pov]);                                              // (the page was drawn again: outline the target again)
}
function castPush(m) { queue = queue.then(() => castPushNow(m)).catch(() => {}); return queue; }

// ---- the live cursor ---------------------------------------------------------------------------------------------------------------------------
// The thing under a player's cursor, in words both pages know: a card (in the hand dock, the shared area or elsewhere), an action card, a building.
function targetOf(node) {
  const e = node && node.closest ? node.closest('[data-key],[data-action-type],[data-bid]') : null;
  if (!e) return null;
  const t = e.dataset.key ? { k: e.closest('#dock') ? 'hand' : e.closest('#shared') ? 'display' : 'card', id: e.dataset.key }
    : e.dataset.actionType ? { k: 'action', id: e.dataset.actionType } : { k: 'building', id: e.getAttribute('data-bid') || '' };
  return CURSOR_ID.test(t.id) ? t : null;
}

let pending = null, last = null, batch = [], timer = null, offSent = true;
const castLetIn = () => T.reqs.some((q) => q.status === 'accepted');          // (a table that is not a tournament game: the players let a caster in, its cursor goes too; owner 2026-12-21)
const sending = () => P.seat !== null && (P.tournament || castLetIn()) && !!P.watch[P.seat] && P.socket && P.socket.readyState === 1;
function send(m) { try { P.socket.send(JSON.stringify({ type: 'cursor', ...m })); } catch (e) { /* closing */ } }
const sameTarget = (a, b) => (!a && !b) || (a && b && a.k === b.k && a.id === b.id);
// Every SAMPLE_MS: the newest position joins the batch if it moved enough; a full batch, or one that has waited BATCH steps, is sent.
function tick() {
  timer = null;
  if (!sending()) { pending = null; batch = []; return; }
  const p = pending;
  pending = null;
  if (p && (!last || Math.abs(p.x - last.x) >= MOVE_PX || Math.abs(p.y - last.y) >= MOVE_PX || !sameTarget(p.t, last.t))) { batch.push(p); last = p; }
  if (batch.length && (batch.length >= BATCH || !p)) { send({ s: batch }); batch = []; offSent = false; }
  if (batch.length || p) timer = setTimeout(tick, SAMPLE_MS);
}
function onMove(e) {
  if (!sending()) return;
  const z = S.scaled ? S.scale : 1;
  const x = Math.round(Math.min(DESIGN_W, Math.max(0, (e.clientX + window.scrollX) / z))), y = Math.round((e.clientY + window.scrollY) / z);
  if (!(y >= 0 && y <= DESIGN_H)) return;
  const t = targetOf(e.target);
  pending = t ? { x, y, t } : { x, y };
  if (!timer) timer = setTimeout(tick, SAMPLE_MS);
}
function startSending() {
  document.addEventListener('mousemove', onMove, { passive: true });
  document.documentElement.addEventListener('mouseleave', () => {
    pending = null; batch = []; last = null;
    if (sending() && !offSent) { send({ off: true }); offSent = true; }
  });
}

const cursors = {};                                                          // seat -> its last sample (the caster page)
let outlined = null;
const shown = () => { try { return localStorage.getItem(CURSOR_KEY) !== 'off'; } catch (e) { return true; } };
function findTarget(t, seat) {
  const q = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s.replace(/["\\]/g, ''));
  if (t.k === 'action') return document.querySelector('[data-action-type="' + q(t.id) + '"][data-action-seat="' + seat + '"]:not(.cm-action-shell)');
  if (t.k === 'building') return document.querySelector('[data-bid="' + q(t.id) + '"][data-bseat="' + seat + '"]');
  const scope = (t.k === 'hand' ? $('dock') : t.k === 'display' ? $('shared') : null) || document;
  return scope.querySelector('[data-key="' + q(t.id) + '"]');
}
// The followed player's cursor is in their colour with a halo that breathes, to tell it from the caster's own (owner 2026-12-22, chosen from a mock): page colour (live/colors.py PALETTE) ->
// [the arrow and the outline of the thing under it, the glow]. Black is a dark grey with a light glow (black vanishes on the dark page and looks like the caster's own cursor).
const CURSOR_COLORS = {
  '#b91b1b': ['#d8302c', '255 86 70'], '#1863a5': ['#2a7fd0', '84 172 255'], '#30a638': ['#30a638', '96 232 110'], '#d1c81c': ['#e6dc2a', '255 242 88'], '#cb7b19': ['#e88d1e', '255 172 64'],
  '#c028d3': ['#c028d3', '236 104 255'], '#7f4e30': ['#8d5735', '214 146 98'], '#ffffff': ['#ffffff', '255 255 255'], '#5a5856': ['#8a8784', '232 230 228'], '#000000': ['#43494e', '218 228 236'],
};
function cursorColor(seat) {
  const c = String(seatRawColor(seat) || '').toLowerCase(), rgb = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/.exec(c);
  return CURSOR_COLORS[c] || [c, rgb ? rgb.slice(1).map((v) => parseInt(v, 16)).join(' ') : '255 255 255'];
}
function paintCursor(m) {
  if (!C.on) return;
  let dot = $('castcursor');
  if (!dot) {
    dot = el('div', 'castcursor');
    dot.id = 'castcursor';
    dot.setAttribute('aria-hidden', 'true');
    const arrow = el('b');
    arrow.append(el('i'));
    dot.append(el('u'), arrow);                                              // (the halo, then the arrow: its edge is a shadow of the cut-out shape, so it needs an element round it)
    document.body.append(dot);
  }
  if (outlined) { outlined.classList.remove('casthl'); outlined = null; }
  if (!m || m.off || !shown()) { dot.hidden = true; return; }
  dot.hidden = false;
  dot.style.left = m.x + 'px';
  dot.style.top = m.y + 'px';
  const [colour, glow] = cursorColor(m.seat);
  document.body.style.setProperty('--castc', colour);                       // (on the page: the outlined card, action card or building has it too)
  document.body.style.setProperty('--castglow', glow);
  const node = m.t ? findTarget(m.t, m.seat) : null;
  if (node) { node.classList.add('casthl'); outlined = node; }
}
const playing = {};                                                          // seat -> the timers playing its last batch back
function cursorPushed(m) {
  if (m.seat !== 0 && m.seat !== 1) return;
  (playing[m.seat] || []).forEach(clearTimeout);                            // (a newer batch: the rest of the old one is skipped)
  const show = (c) => { cursors[m.seat] = c; if (m.seat === C.pov) paintCursor(c); };
  if (m.off || !Array.isArray(m.s)) { playing[m.seat] = []; show({ seat: m.seat, off: true }); return; }
  playing[m.seat] = m.s.map((c, i) => setTimeout(() => show({ ...c, seat: m.seat }), i * SAMPLE_MS));
}

// Whose cursor this caster page follows: the chosen side, none while the cursor is hidden. Told to the Table object (it relays only that seat's cursor here).
const watchSeat = () => (C.on && shown() ? C.pov : null);
function sendWatch() { if (C.socket && C.socket.readyState === 1) { try { C.socket.send(JSON.stringify({ type: 'watch', seat: watchSeat() })); } catch (e) { /* closing */ } } }

function setCasters(names, watch) {
  P.casters = Array.isArray(names) ? names.filter((n) => typeof n === 'string') : [];
  chatCasters(P.casters);
  castersChanged();
  if (Array.isArray(watch)) P.watch = [watch[0] === true, watch[1] === true];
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
      if (r.body.version > liveVersion()) castPush(r.body);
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
    ws.onopen = () => { ws.send(JSON.stringify({ type: 'ticket', ticket: t, watch: watchSeat() })); ping = setInterval(() => { try { ws.send('ping'); } catch (e) { /* closed */ } }, 25000); };
    ws.onmessage = (e) => {
      if (e.data === 'pong') return;
      let m;
      try { m = JSON.parse(e.data); } catch (err) { return; }
      if (m.type === 'state') castPush(m);
      else if (m.type === 'casters') setCasters(m.names, m.watch);
      else if (m.type === 'viewers') viewersPushed(m);
      else if (m.type === 'cursor') cursorPushed(m);
      else if (m.type === 'status') { P.status = m.status; render(); }
      else if (m.type === 'admin') setTimeout(() => location.reload(), m.reload ? 1200 : 300);       // (an admin paused, resumed, set a clock or took moves back: the caster view reads it all again)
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
    if (t && C.socket && C.socket.readyState === 1) C.socket.send(JSON.stringify({ type: 'ticket', ticket: t, watch: watchSeat() }));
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
  document.dispatchEvent(new Event('castmode'));                            // (settings.js: the building preview works for a caster)
  const chat = $('chatroot'), form = chat && chat.querySelector('.chatform');
  if (form && !chat.querySelector('.castchatwarn')) chat.insertBefore(el('p', 'castchatwarn', 'The players read this chat: say nothing about the hidden cards.'), form);
  try { const v = sessionStorage.getItem(key() + '.pov'); if (v === '0' || v === '1') C.pov = Number(v); } catch (e) { /* no storage */ }
  seen.set(r.body.version, r.body);
  C.latest = r.body;
  P.version = r.body.version;
  await loadLog();
  redraw();                                                                 // (every step again in the chosen player's words: the spectator's steps are gone)
  connect();
  return true;
}

function leave(why) {
  C.on = false;
  try { sessionStorage.removeItem(key()); sessionStorage.removeItem(key() + '.pov'); } catch (e) { /* none */ }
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
  if (P.seat !== null && (P.tournament || castLetIn())) rows.push(row('cursor', 'Your cursor', value('Shared with the casters')));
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
      sendWatch();                                                          // (hidden: the player's page stops sending)
      paintCursor(cursors[C.pov]);
    };
    const cur = el('label', 'setrow castrow');
    cur.htmlFor = sw.id;
    cur.append(settingsChip('cursor'), el('span', 'setlabel', "Player's cursor"), sw);
    const out = button('Leave caster view', () => leave(''));
    out.style.marginLeft = 'auto';
    rows.push(cur);
    rows.push(row('cast', 'Sides: the eyes by the names', out));
  }
  if (!P.tournament) rows.push(...tableRows());
  box.replaceChildren(...rows);
  box.hidden = !rows.length;
}

// ---- casting any table (owner 2026-12-21; docs/casting_plan.md 9): a caster asks from the spectator page, both seats
// are asked in a popup, and once both have accepted the caster's page opens the caster view at once (POST /api/cast/<id>/open, no passphrase). Either player ends it in the
// Control tab of the settings. The requests travel as {type: "castreq", requests} pushes to every socket and GET /api/games/<id>/casters for a seat page that loads.
const T = { status: null, reqs: [], poll: null, asked: new Set() };
const seatHeaders = () => ({ 'Content-Type': 'application/json', 'X-Seat-Token': P.token || '' });

async function tableStatus() {
  const r = await api('/status').catch(() => null);
  const t = r && r.ok ? r.body.table : null;
  T.status = t || null;
  if (t && t.status === 'accepted' && t.can_open && !C.on) {
    const o = await api('/open', 'POST', {}, null).catch(() => null);
    if (o && o.ok && (await enter(o.body.session))) { stopPoll(); return; }
  }
  if (t && t.status === 'pending') startPoll(); else stopPoll();
  drawBar();
}
function startPoll() { if (!T.poll) T.poll = setInterval(tableStatus, 4000); }
function stopPoll() { clearInterval(T.poll); T.poll = null; }

async function requestCast() {
  const r = await api('/request', 'POST', {}, null).catch(() => null);
  if (r && !r.ok) alert(r.body.message || 'The request was refused.');
  await tableStatus();
}

async function answer(acc, what) {
  const r = await fetch('/api/games/' + encodeURIComponent(P.id) + '/casters/' + encodeURIComponent(acc) + '/' + what, { method: 'POST', headers: seatHeaders(), body: '{}', cache: 'no-store' }).catch(() => null);
  if (r && r.ok) { const b = await r.json().catch(() => null); if (b && Array.isArray(b.requests)) castRequests(b.requests); }
}

// A seat page: the requests now (pushed or read). A popup for each one this seat has not answered; a popup whose request was answered elsewhere closes.
async function readRequests() {
  const r = await fetch('/api/games/' + encodeURIComponent(P.id) + '/casters', { headers: seatHeaders(), cache: 'no-store' }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
  if (r) castRequests(r.requests);
}
function castRequests(list) {
  T.reqs = Array.isArray(list) ? list.filter((q) => q && typeof q.account === 'string') : [];
  const open = new Set();
  for (const q of T.reqs) {
    if (q.status !== 'pending' || q.answers[P.seat] !== null) continue;
    open.add(q.account);
    if (T.asked.has(q.account)) continue;
    T.asked.add(q.account);
    confirmWin('castreq-' + q.account, (q.name || 'A caster') + ' asks to cast this game', 'Accept',
      { text: 'A caster sees both hands and every hidden card, and your cursor, live, until the end of the game. Both players must accept; either of you can end it at any time in the settings (Control).', no: 'Decline' })
      .then((yes) => { T.asked.delete(q.account); if (T.reqs.some((x) => x.account === q.account && x.status === 'pending' && x.answers[P.seat] === null)) answer(q.account, yes ? 'accept' : 'decline'); });
  }
  for (const acc of [...T.asked]) if (!open.has(acc)) { T.asked.delete(acc); closeWin('castreq-' + acc); }
  drawBar();
}

function tableRows() {
  const rows = [];
  if (P.seat !== null) {
    for (const q of T.reqs) {
      if (q.status === 'accepted') {
        const end = button('End', () => answer(q.account, 'end'));
        end.style.marginLeft = 'auto';
        rows.push(row('cast', 'Caster: ' + (q.name || q.account), end));
      } else rows.push(row('cast', 'Caster: ' + (q.name || q.account), value(q.answers[P.seat] === true ? 'Waiting for your opponent' : 'Asked')));
    }
    return rows;
  }
  const t = T.status;
  if (!t || C.on) return rows;
  if (t.status === 'pending') rows.push(row('cast', 'Caster view', value('Waiting for the players (' + t.answers.filter((a) => a === true).length + '/2 accepted)')));
  else if (t.can_request) {
    if (t.status === 'declined') rows.push(row('cast', 'Caster view', value('A player declined')));
    rows.push(row('cast', 'Caster view', button('Request to cast', requestCast)));
  }
  return rows;
}

// The play page calls this once it has booted: a seat only learns who casts (pushed `casters`), a spectator may be a caster.
export async function castBoot() {
  drawBar();
  const lobby = await fetch('/api/games/' + encodeURIComponent(P.id), { cache: 'no-store' }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
  P.tournament = !!(lobby && lobby.tournament);                             // (a tournament game: a player's cursor goes to the casters)
  P.tieToSecond = !!(lobby && lobby.tie_to_second);                         // (the tournament's true-tie policy: the second player's win, or a draw)
  if (P.seat !== null) {
    startSending();                                                         // (sent only while a caster follows this seat: a tournament game, or a caster both players let in)
    if (!P.tournament) await readRequests();
    drawBar();
    return;
  }
  let stored = null;
  try { stored = sessionStorage.getItem(key()); } catch (e) { /* no storage */ }
  if (stored && (await enter(stored))) return;
  const r = await api('/status').catch(() => null);
  C.can = !!(r && r.ok && r.body.can_unlock);
  T.status = (r && r.ok && r.body.table) || null;
  if (T.status && T.status.status === 'accepted' && T.status.can_open) { await tableStatus(); if (C.on) return; }
  if (T.status && T.status.status === 'pending') startPoll();
  drawBar();
}

// A request or an answer changed (pushed {type: "castreq"} without names): a seat reads the list, a caster who asked reads its status.
export function castRequestsPushed() {
  if (P.tournament || C.on) return;
  if (P.seat !== null) readRequests();
  else if (T.status) tableStatus();
}

export function castersPushed(names, watch) { setCasters(names, watch); }

document.addEventListener('castpov', (e) => {
  if (!C.on || (e.detail !== 0 && e.detail !== 1) || C.pov === e.detail) return;
  C.pov = e.detail;
  try { sessionStorage.setItem(key() + '.pov', String(C.pov)); } catch (err) { /* no storage */ }        // (a reload keeps the side)
  sendWatch();
  redraw();
});
