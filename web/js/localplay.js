// [module] Local moves of live play (docs/live_local_moves_plan.md, changelog 175). Every seat view brings the seat's own state with the piles and the other player's
// hidden cards masked (`seat_state`, live/local.py). A Web Worker runs the server's engine code on it (engine-worker.js, Pyodide): a move that needs nothing the page does
// not know (no draw, no hidden card, no decision of the other player) is shown at once and goes to the server in the background (`/actions/batch`, one request in flight,
// the moves clicked meanwhile go together). The server stays the judge: its answer must show the same view and decision, else (or when it refuses) the page drops its own
// steps and takes the server's position. A move the engine here cannot play waits until the queue is sent, then goes the usual way (play.js `playLive`).
// Off with the game menu's "Instant moves" (localStorage `playLocal`).
import { S } from './state.js';

const P = S.play;
let worker = null, ready = false, nextId = 1;
const asked = new Map();
let drainWaiters = [];
P.queue = []; P.inflight = null; P.seatState = null;
export let localOn = (() => { try { return localStorage.getItem('playLocal') !== 'off'; } catch (e) { return true; } })();

export function setLocalOn(on) {
  localOn = on;
  try { localStorage.setItem('playLocal', on ? 'on' : 'off'); } catch (e) { /* no storage */ }
}
export const localReady = () => ready;

export function startEngine(bundleUrl) {
  if (worker || !bundleUrl || P.seat === null || typeof Worker === 'undefined') return;
  try { worker = new Worker('/js/engine-worker.js'); } catch (e) { worker = null; return; }
  worker.onmessage = (e) => {
    const m = e.data || {};
    if (m.op === 'ready') ready = true;
    else if (m.op === 'failed') { console.warn('local moves off:', m.error); stopEngine(); }
    else if (m.op === 'predicted') { const f = asked.get(m.id); asked.delete(m.id); if (f) f(m.result); }
  };
  worker.onerror = () => stopEngine();
  worker.postMessage({ op: 'init', bundle: bundleUrl });
}
function stopEngine() {
  ready = false;
  if (worker) try { worker.terminate(); } catch (e) { /* gone */ }
  worker = null;
  for (const f of asked.values()) f(null);
  asked.clear();
}

// The move played on the seat state: {state, view, decision, label, warnings}, or null (it goes to the server).
export function predict(action) {
  if (!localOn || !ready || !P.seatState || P.resyncing) return Promise.resolve(null);
  const id = nextId++;
  return new Promise((resolve) => {
    asked.set(id, resolve);
    worker.postMessage({ op: 'predict', id, state: P.seatState, action: { player: action.player, kind: action.kind, args: action.args }, seat: P.seat, names: (S.replay.players || []).map((p, i) => p.name || 'Player ' + (i + 1)) });
    setTimeout(() => { if (asked.has(id)) { asked.delete(id); resolve(null); } }, 2000);          // (a stuck worker: the server plays it)
  });
}

const rid = () => (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + String(Date.now()));
// A move the page has just shown: queued for the server.
export function enqueue(action, base, pred, hooks) {
  P.seatState = pred.state;
  P.queue.push({ action: { player: action.player, kind: action.kind, args: action.args }, request_id: rid(), base, version: base + 1, view: pred.view, decision: pred.decision });
  flush(hooks);
}
export const pending = () => P.queue.length > 0 || !!P.inflight;
export function drained() { return pending() ? new Promise((r) => drainWaiters.push(r)) : Promise.resolve(); }
function wake() { if (!pending()) { const w = drainWaiters; drainWaiters = []; for (const r of w) r(); } }

const stable = (v) => (Array.isArray(v) ? '[' + v.map(stable).join(',') + ']' : v && typeof v === 'object' ? '{' + Object.keys(v).sort().map((k) => JSON.stringify(k) + ':' + stable(v[k])).join(',') + '}' : JSON.stringify(v === undefined ? null : v));
const viewKey = (view) => { const { clock: _c, ...rest } = view || {}; return stable(rest); };

// hooks: {api(path, body), resync(body|null), confirmed(body)} from play.js
async function flush(hooks) {
  if (P.inflight || !P.queue.length) return;
  const batch = P.queue.splice(0);
  P.inflight = batch;
  const body = { version: batch[0].base, moves: batch.map((m) => ({ action: m.action, request_id: m.request_id })) };
  let r = null;
  for (let tries = 0; tries < 3; tries++) {                                  // (a lost answer: the same request ids again, the server knows the moves it has)
    r = await hooks.api('/actions/batch', body).catch(() => null);
    if (r && r.status && r.status < 500) break;
    await new Promise((res) => setTimeout(res, 500 * (tries + 1)));
  }
  P.inflight = null;
  const last = batch[batch.length - 1];
  if (r && r.ok && !r.body.partial && r.body.version === last.version && viewKey(r.body.view) === viewKey(last.view) && stable(r.body.decision || null) === stable(last.decision || null)) {
    if (!P.queue.length) P.seatState = r.body.seat_state || P.seatState;     // (the server's own copy, once nothing newer is shown)
    hooks.confirmed(r.body);
  } else {
    if (r && !r.ok) console.warn('local move refused:', r.status, r.body && r.body.message);
    else if (r && r.ok) console.warn('local move differs from the server: the server position is shown');
    P.queue = [];
    P.resyncing = true;
    try { await hooks.resync(r && r.ok ? r.body : null); } finally { P.resyncing = false; }
  }
  if (P.queue.length) flush(hooks); else wake();
}

// The page is closed with moves still queued: they go out with a request that outlives the page.
export function flushOnLeave(gameId, headers) {
  if (!P.queue.length) return;
  const batch = P.queue.splice(0);
  try { fetch('/api/games/' + gameId + '/actions/batch', { method: 'POST', keepalive: true, headers, body: JSON.stringify({ version: batch[0].base, moves: batch.map((m) => ({ action: m.action, request_id: m.request_id })) }) }); } catch (e) { /* lost */ }
}
