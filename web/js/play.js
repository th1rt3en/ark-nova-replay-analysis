// [module] Live play (play.html): the game is kept by the server (the Table Durable Object); the page draws every pushed state with the code of the fork, turns a click into one of the
// legal actions and posts it. Also the clocks, the end of the game, abandoning by agreement, the turn alert and the game menu. State: `S.play` (state.js).
import { stageBreaks } from './break-stages.js';
import { passBusy, passSteps, stopPass } from './bar-pass.js';
import { flightsBusy } from './card-motion.js';
import { $, el, seatText } from './util.js';
import { labelNode } from './log-labels.js';
import { shortDraw, stepText } from './frames.js';
import { S, params } from './state.js';
import { render } from './main.js';
import { buildMoveList, go, goFree } from './playback.js';
import { assocViewOf, draftMarks, markAutoRun, refreshBar, reopenAfterUndo, restartHeld, undoLast, undoMoves, venomNote } from './action-bar.js';
import { confirmTokens, keepSel, playFork, renderForkMoves, warnIrreversible } from './fork.js';
import { cardMarks } from './cards.js';
import { sameDecision } from './live-choice.js';
import { CHOICE_KEYS, parkChoice } from './park.js';          // (the keys: park.js)
import { liveLineSteps, logLines } from './live-lines.js';
import { effectiveSteps } from './live-history.js';
import { mountChat } from './chat.js';
import { chatWindow } from './chatwin.js';
import { identify, viewersPushed } from './spectators.js';
import { expandLagoonDeal, personStep } from './lagoon-deal.js';
import { expandMapReveal, mapRevealLabels } from './map-reveal.js';
import { showEngineEnd } from './endshow.js';
import { castBoot, castersPushed, castRequestsPushed } from './cast.js';
import { autoFlag, initLive, setAbandon, setStop, updateLive } from './livecontrols.js';
import { longTime, TURN_START } from './clocktext.js';
import { drained, enqueue, flushOnLeave, localOn, localReady, pending, predict, startEngine } from './localplay.js';

const P = S.play;

// ---- live play ---------------------------------------------------------------------------------------------------------------------------
// The server keeps the game (the Table Durable Object) and pushes a view + the seat's legal actions after every move; the page draws them with the same code as the fork and
// turns a click into one of the legal actions, which it posts. A step is a pushed state; the latest one is the position. The game id and the seat token come from the url
// (`play.html?game=E12#s=<token>`, the token in the fragment; no token = a spectator).
// ---- the clocks (time control): the server sends the time left at one moment and who runs; the page counts down by itself ----------------------------------------
function setClock(c) {
  if (!c) return;
  P.clock = c;
  P.clockSkew = (c.now || Date.now()) - Date.now();
  tickClocks();
}
function clockLeft(seat) {                                                  // milliseconds left on a seat's clock now (may be below zero)
  if (!P.clock) return null;
  const spent = P.clock.running[seat] && P.status === 'playing' ? Math.max(0, Date.now() + P.clockSkew - P.clock.at) : 0;
  return P.clock.remaining[seat] - spent;
}
const turnBased = () => !!P.clock && P.clock.start >= TURN_START * 1000;          // (a clock of hours and days, like correspondence chess)
function clockText(seat) {
  const ms = clockLeft(seat);
  if (ms === null) return '';
  const s = Math.ceil(Math.abs(ms) / 1000), sign = ms < 0 && s > 0 ? '-' : '';          // (a clock below zero is shown with a minus sign)
  if (turnBased()) return sign + longTime(s);
  return sign + Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
}
export function tickClocks() {
  updateLive();                                                              // (first: it puts the viewer's own clock on the left, livecontrols.js)
  for (const n of document.querySelectorAll('.livetime[data-seat]')) {
    const seat = +n.dataset.seat, ms = clockLeft(seat);
    n.textContent = clockText(seat);
    n.classList.toggle('running', !!(P.clock && P.clock.running[seat] && P.status === 'playing'));
    n.classList.toggle('low', ms !== null && ms < (turnBased() ? 3600000 : 30000));
  }
  for (const n of document.querySelectorAll('.studyclock')) n.textContent = studyText();
  studyExpiry();
  autoFlag();
}
// ---- Ark960: the study time of the map before the draft ------------------------------------------------------------------------------------
// The server says when the study time began (the moment both players had joined) and how long it is; the page counts down by itself. At zero a page asks the server to end it
// (`/study/expire`: the server checks its own clock, then makes every seat that is not ready ready), so a player who left does not hold the game up.
function setStudy(s) {
  if (!s) return;
  P.study = s;
  P.studySkew = (s.now || Date.now()) - Date.now();
}
function studyLeft() {                                                      // milliseconds of study time left (null: not running)
  if (!P.study || !P.study.started_at) return null;
  return P.study.started_at + P.study.seconds * 1000 - (Date.now() + P.studySkew);
}
function studyText() {
  const ms = studyLeft();
  if (ms === null) return '';
  const s = Math.max(0, Math.ceil(ms / 1000));
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
}
function studyExpiry() {
  const left = studyLeft(), last = S.replay && S.replay.steps[S.replay.steps.length - 1], d = last && last.state.study;
  if (left === null || left > 0 || P.studyAsked || P.seat === null || P.status !== 'playing' || !d || (d.ready || []).every(Boolean)) return;
  P.studyAsked = true;
  playApi('/study/expire', {}).then((r) => { if (!r.ok) setTimeout(() => { P.studyAsked = false; }, 2000); });       // (not over by the server's clock yet: ask again in a moment)
}
export function studyBar(bar, act) {                                        // the bar while the viewer studies the map: the time left, and the button to say they are ready (or not any more)
  const ready = act.kind === 'study_unready';                               // (the legal action of a ready player is to take it back)
  bar.hidden = false;
  bar.replaceChildren(el('b', '', 'Study your map. Time left: '), Object.assign(el('b', 'studyclock'), { textContent: studyText() }),
                      el('span', 'studystate', ' ' + (ready ? 'You are ready.' : '') + ' '));          // (what the other player did stays unsaid)
  const ok = el('button', 'forkmove' + (ready ? '' : ' forkconfirm'), ready ? 'Not ready' : "I'm ready");
  ok.type = 'button'; ok.disabled = S.forkBusy; ok.title = ready ? 'Take your "ready" back' : 'The game starts as soon as both players are ready';
  ok.onclick = () => playFork(act);
  bar.append(ok);
}
async function reloadStart() {                                              // the game has just started: the map (hidden until now) and the state of the seat
  const [setup, state] = await Promise.all([playApi('/setup'), playApi('/state')]).catch(() => [null, null]);
  if (!setup || !state || !setup.ok || !state.ok) return;
  setStudy(setup.body.study);
  setClock(setup.body.clock);
  setPaused(setup.body.paused);
  if (setup.body.maps && setup.body.maps.length) Object.assign(S.replay, { maps: setup.body.maps, map_names: setup.body.map_names, map_images: setup.body.map_images, map_views: setup.body.map_views, cards: setup.body.cards, base_projects: setup.body.base_projects });
  if (state.body.version >= P.version) {
    P.version = state.body.version;
    const last = S.replay.steps.length - 1;
    S.replay.steps[last] = playStep(state.body, last);
    go(last);
  }
  playHeadline();
}
const onStarted = () => { if (!P.started) { P.started = true; reloadStart(); } else refreshClock(); };
async function refreshClock() {
  const r = await playApi('/setup').catch(() => null);
  if (r && r.ok && r.body.clock) setClock(r.body.clock);
}
const playHeaders = () => (P.token ? { 'X-Seat-Token': P.token, 'Content-Type': 'application/json' } : { 'Content-Type': 'application/json' });
async function playApi(path, body) {
  const res = await fetch('/api/games/' + P.id + path, body === undefined ? { headers: playHeaders() } : { method: 'POST', headers: playHeaders(), body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, body: data };
}
export function playStep(p, index) {
  return { index, move_id: null, label: p.label || (index === 0 ? 'The game starts' : ''), state: { ...p.view, main_deck_known: 0 }, engine: { source: 'engine', status: 'ok', detail: '' }, options: (p.decision && p.decision.options) || null,
           actor: null, label_pov: null, fork: false, actions: (p.decision && p.decision.actions) || [], version: p.version };
}
export async function playLoad() {
  P.id = params.get('game');
  if (!/^(E\d+|p\d{10,})$/.test(P.id || '')) { location.replace('/play.html'); return null; }
  P.token = window.PLAY_TOKEN || null;                                   // (play-page.js took it out of the address: #s= of the seat link, kept in localStorage)
  if (!P.token) {                                                      // a game between accounts: the seat belongs to the logged-in account, whose page asks the server for the key (kept in memory only)
    const mine = await fetch('/api/games/' + P.id + '/seat', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (mine && mine.token) P.token = mine.token;
  }
  else try { localStorage.setItem('playToken.' + P.id, P.token); } catch (e) { /* no storage */ }
  if (!P.token) try { P.token = localStorage.getItem('playToken.' + P.id); } catch (e) { /* no storage */ }       // (a seat link of an older game, opened before)
  const setup = await playApi('/setup');
  if (!setup.ok && (setup.status === 404 || setup.status === 410)) { location.replace('/end.html?game=' + encodeURIComponent(P.id)); return null; }       // the table is gone: it ended and was exported (410: cancelled by an engine release)
  if (!setup.ok) throw new Error(setup.body.message || 'no such game');
  if (['finished', 'conceded', 'abandoned'].includes(setup.body.status)) { location.replace('/end.html?game=' + encodeURIComponent(P.id)); return null; }
  const state = await playApi('/state');
  if (!state.ok) throw new Error(state.body.message || 'the game could not be read');
  P.seat = setup.body.seat;
  S.orient = P.seat === 1 ? 1 : 0;                                         // (a player always has their own map on the left / top, their info box above and their action card draft on the left; a spectator sees seat 0 first; pov.js `seatOrder`)
  P.version = state.body.version;
  P.seatState = state.body.seat_state || null;                             // (the moves the page can play itself from the first one on, localplay.js)
  P.status = state.body.status || setup.body.status;
  setAbandon(setup.body.abandon);
  setStop(setup.body.stopclock);
  P.concedeMin = setup.body.concede_min;
  setClock(setup.body.clock);
  setPaused(setup.body.paused);
  setStudy(setup.body.study);
  P.replayOnTimeout = !!setup.body.replay_on_timeout;                     // (the tournament's time-out policy lets the player ask for a replay)
  P.started = P.status !== 'waiting';
  let saved = [];                                                      // the log of the moves before this page was opened: the server has it, each line as this viewer reads it
  const logRes = await playApi('/log').catch(() => null);
  if (logRes && logRes.ok && Array.isArray(logRes.body.log)) saved = logRes.body.log;
  saved = (Array.isArray(saved) ? saved : []).filter((e) => e && typeof e.label === 'string' && e.version < state.body.version);
  const past = saved.flatMap((e) => (mapRevealLabels(e.label) ? mapRevealLabels(e.label).map((label) => ({ label, subNext: false })) : logLines(e))          // (a move's lines one by one when it was shown so live, live-lines.js)
    .map((x) => ({ label: x.label, subNext: x.subNext, label_pov: mapRevealLabels(e.label) ? null : e.label_pov || null, version: e.version })))
    .map((e, i) => ({ ...playStep(state.body, i), label: e.label, label_pov: e.label_pov, log_only: true, options: null, actions: [], version: e.version, ...(e.subNext ? { subNext: true } : {}) }));       // (text only: they show the current board)
  const steps = [...past, ...liveLineSteps(state.body, playStep(state.body, past.length))];          // (the newest move with its lines one by one, as a page that was open saw it)
  steps.forEach((st, i) => { st.index = i; });
  return { ...setup.body, table_id: P.id, result: [], setup_steps: 0, steps };
}
// Ark960 reveals the base projects and the rewards of the conservation / reputation tracks after the action card draft: the page learns them from the first view that has them
function learnReveal(view) {
  if (view.base_projects && view.base_projects.length && !(S.replay.base_projects || []).length) S.replay.base_projects = view.base_projects;
  const first = S.replay.steps[0] && S.replay.steps[0].state;
  if (first && view.conservation_options && Object.keys(view.conservation_options).length && !Object.keys(first.conservation_options || {}).length) first.conservation_options = view.conservation_options;
}
// A view more than one version ahead (the page polls every 2 seconds without a socket, or a socket came back after a gap): the moves in between are only in the server's
// log. They come in first as text steps (like the moves before the page was opened, `playLoad`), so the log shows every move of the other player (owner, 2026-11-25:
// the bot's appeal gains, snaps and draws were missing). Views that arrive while the log is read wait; only the newest is kept, and the gap is filled up to that one: the moves
// between the first view and the newest (the first view's own move included) were lost before (2026-12-14). A log asked for before the newest view came may not hold its moves
// yet, so it is asked for again (3 reads at most).
async function fillGap(p) {
  if (P.filling) { if (!P.pendingPush || p.version > P.pendingPush.version) P.pendingPush = p; return; }
  P.filling = true;
  const from = P.version;
  const passFrom = p.passFrom ?? S.replay.steps.length;                       // (the bar passes the filled-in lines too, not only the newest move's: owner 2026-12-20)
  let target = p, log = null;
  try {
    for (let tries = 0; tries < 3; tries++) {
      const r = await playApi('/log');
      if (r.ok && Array.isArray(r.body.log)) log = r.body.log;
      if (!P.pendingPush || P.pendingPush.version <= target.version) break;          // (no newer view came while reading: this log is recent enough)
      target = P.pendingPush; P.pendingPush = null;                                   // (a newer view came: fill up to it, with a log read after it came)
    }
    const lines = log ? log.filter((e) => e && typeof e.label === 'string' && e.version > from && e.version < target.version) : [];
    for (const e of lines) {
      for (const { label, subNext } of (mapRevealLabels(e.label) ? mapRevealLabels(e.label).map((label) => ({ label, subNext: false })) : logLines(e))) {
        // (built like the text steps of `playLoad`: a step object and a state object of its own; copies of the last step shared its state and the move list folded them away)
        const st = { ...playStep(target, S.replay.steps.length), label, label_pov: mapRevealLabels(e.label) ? null : e.label_pov || null, log_only: true, options: null, actions: [], version: e.version, ...(subNext ? { subNext: true } : {}) };
        S.replay.steps.push(st);
      }
    }
  } catch (e) { /* no log: the newest view still comes in */ }
  P.filling = false;
  const next = P.pendingPush && P.pendingPush.version > target.version ? P.pendingPush : target;
  P.pendingPush = null;
  if (next !== target) { pushLive({ ...target, gapFilled: true, passFrom }); pushLive({ ...next, passFrom }); }          // (a view newer still came during the last read: it gets a gap fill of its own)
  else pushLive({ ...next, gapFilled: true, passFrom });
}
// What the viewer has selected for a decision (cards, draft picks, an open menu or mode, a building being placed). Going to another step clears it (playback.js `go`); in live
// play the other player's move must not: when both decide at once (the initial discard, the draft, the discards of a break) the viewer keeps the selection as long as the new
// position offers the same moves on the same hand and display (live-choice.js `sameDecision`).
const saveChoice = () => ({ s: Object.fromEntries(CHOICE_KEYS.map((k) => [k, S[k]])), cards: [...cardMarks], draft: [...draftMarks], keep: [...keepSel] });
function restoreChoice(c) {
  for (const k of CHOICE_KEYS) S[k] = c.s[k];
  for (const m of c.cards) cardMarks.add(m);
  for (const m of c.draft) draftMarks.add(m);
  for (const [k, v] of c.keep) keepSel.set(k, v);
}
// A move's lines with their boards: the page goes to the FIRST line with the card motion on and the bar walks forward from there, as the fork does (fork.js `commitSteps`).
// Going to the last step first (as before 2026-12-21) painted the final board for a frame and then stepped back, so the first line's flights were never planned (a step
// back captures nothing, card-motion.js `beforeRender`): Science Lab's draw, a size-2 enclosure's building. A move of one step, a gap read from the log, Animations = None: as before.
function passMove(from, last) {
  const first = S.replay.steps[from];
  if (from < last && first && first.sub && S.animations !== 'none') { goFree(from, 0, true); passSteps(from, last); return; }
  go(last);
  passSteps(from, last);
}
const FREE_KINDS = new Set(['harbor_sell', 'unstore', 'use_token', 'pay_venom', 't1_discard', 'undo_initial']);          // (engine/game.py `_FREE_ACTIONS`: moves beside any prompt, never a turn of their own)
const realMoves = (acts) => (acts || []).some((a) => !FREE_KINDS.has(a.kind));
// The next move of the other player is shown only when the move before has been shown: its lines walked through and its cards landed. A new move used to cancel the
// flights of the one before at once (card-motion.js `beforeRender` -> `stop`) and drop its lines, which read as moves out of order (audit 2026-12-21, cause C). A move
// waits at most LIVE_WAIT_MS, and once LIVE_WAIT_MOVES are waiting all of them are shown at once, so a viewer never falls far behind. A spectator / caster waits for every
// move; a player only while they have nothing to decide and the move brings them nothing to decide: their own moves, and a move that gives them a decision, come at once
// (with every move waiting before it).
const LIVE_WAIT_MS = 3500, LIVE_WAIT_MOVES = 3;
const liveQueue = [];
let liveTimer = 0;
const liveBusy = () => passBusy() || flightsBusy();
export const liveVersion = () => (liveQueue.length ? Math.max(P.version, liveQueue[liveQueue.length - 1].p.version) : P.version);          // (the newest move taken in, shown or waiting: cast.js counts gaps from it)
export function dropLiveQueue() { liveQueue.length = 0; clearTimeout(liveTimer); liveTimer = 0; }
function drainLive() {
  liveTimer = 0;
  if (!liveQueue.length) return;
  if (performance.now() - liveQueue[0].at >= LIVE_WAIT_MS || liveQueue.length >= LIVE_WAIT_MOVES) { while (liveQueue.length) applyLive(liveQueue.shift().p); return; }
  if (!liveBusy()) applyLive(liveQueue.shift().p);
  if (liveQueue.length) liveTimer = setTimeout(drainLive, 100);
}
const chatMe = () => (P.seat !== null && S.replay && S.replay.players[P.seat] ? { name: S.replay.players[P.seat].name, kind: 'player', seat: P.seat } : null);          // (who writes in the chat: a player's message is on the page at once)
const mayWait = (p) => !p.own && !p.local && (P.seat === null || (!realMoves(p.decision && p.decision.actions) && !realMoves((S.replay.steps[S.replay.steps.length - 1] || {}).actions)));
export function pushLive(p) {
  if (p.version <= liveVersion()) return;
  if (!mayWait(p) || (!liveQueue.length && !liveBusy())) { if (liveQueue.length) { while (liveQueue.length) applyLive(liveQueue.shift().p); } applyLive(p); return; }
  liveQueue.push({ p, at: performance.now() });
  if (!liveTimer) liveTimer = setTimeout(drainLive, 100);
}
function applyLive(p) {
  if (p.version <= P.version) return;
  if (P.filling) { fillGap(p); return; }                                    // (a log is being read: this view waits for it)
  if (p.version > P.version + 1 && !p.gapFilled) { fillGap(p); return; }
  if (p.view) learnReveal(p.view);
  if (P.sendingOwn && p.version === P.version + 1) p = { ...p, own: true };          // (the socket's copy of the player's own move can come before the answer: still the player's own)
  P.version = p.version;
  if (!p.local) P.seatState = p.seat_state || null;                         // (the seat's own state for the moves the page plays itself, localplay.js; a local move brings its own)
  if (p.status) P.status = p.status;
  if (p.view && p.view.clock) setClock(p.view.clock);
  stopPass();                                                                // (a move that arrives while the last one's lines are still being shown: the page goes on to the new one, it never stays behind: live play has no way back to a step, playback.js `openClamp`)
  const hadMove = S.replay.steps.some((st) => realMoves(st.actions));          // (free actions alone, e.g. a stored card of map 11 in the other player's break, are no turn)
  const prev = S.replay.steps[S.replay.steps.length - 1], prevActs = prev.actions || [], choice = saveChoice();          // (before the old steps lose their moves)
  for (const st of S.replay.steps) st.actions = [];                          // (only the latest position can be played)
  const lastState = S.replay.steps[S.replay.steps.length - 1].state;
  const lined = Array.isArray(p.subs) && p.subs.length > 0;                  // (the move's lines one by one with their boards, live-lines.js: then the page does not split it itself)
  const mapSteps = lined ? liveLineSteps(p, playStep(p, S.replay.steps.length)) : expandMapReveal([playStep(p, S.replay.steps.length)]), batch = lined ? mapSteps : expandLagoonDeal(lastState, mapSteps);          // (Map 14: the starting hands come with the person sponsors, steps of their own)
  const firstNew = S.replay.steps.length, next = batch[batch.length - 1];
  if (p.castReveal !== undefined) next.castReveal = p.castReveal;           // (the caster page: the cards a seat revealed, on the move's own step; cast.js `castItem`)
  const keep = (lined || batch.length === 1) && sameDecision(P.seat, prevActs, next.actions, prev.state, next.state);          // (the other player moved while this viewer is choosing: the choice stays, no step-through)
  for (const st of batch) { st.index = S.replay.steps.length; S.replay.steps.push(st); }
  S.assocLast = S.assocPending ? { ...S.assocPending, at: S.replay.steps.length - 1 } : null; S.assocPending = null;          // (a university: the choice it was taken from, action-bar.js `assocBack`)
  markAutoRun(firstNew);                                                     // (a choice in a view a placement bonus opened: one Undo with the click, action-bar.js)
  stageBreaks(S.replay);
  buildMoveList();
  $('jump').max = S.replay.steps.length - 1;
  S.forkBusy = false;
  if ((!S.replay.maps || S.replay.maps.length < 2) && p.view.players[0].map_id) {            // the maps have just been chosen: the page gets them (and the cards)
    playApi('/setup').then((r) => {
      if (r.ok && r.body.maps.length) { setStudy(r.body.study); Object.assign(S.replay, { maps: r.body.maps, map_names: r.body.map_names, map_images: r.body.map_images, map_views: r.body.map_views, cards: r.body.cards, base_projects: r.body.base_projects }); go(S.replay.steps.length - 1); }
    });
  }
  const end = p.view && p.view.end;
  if (end) P.endInfo = end;                                                  // (the move that ends the game: the final scoring show first, then the end screen; endshow.js)
  const shown = !!end && showEngineEnd(S.replay.steps.length - 1, (i) => goFree(i), () => showGameEnd(end));
  if (shown) { /* the show goes to the last step itself */ } else if (batch.length > 1 && mapSteps.length === 1) goFree(firstNew, 0, true); else if (keep) go(S.replay.steps.length - 1, 0, false, () => restoreChoice(choice)); else passMove(p.passFrom ?? firstNew, S.replay.steps.length - 1);          // (every move's lines go through the bar, the player's own too, as before changelog 175; owner 2026-12-20. `passFrom`: a gap filled from the log starts at its first line, `fillGap`)          // (live play always follows the newest move: nobody can step back, so nobody is ever left on an older step; owner 2026-12-03, develop's `wasLast` is gone)
  if (end) { if (!shown) showGameEnd(end); }
  else playEndCheck();
  if (!hadMove && realMoves(next.actions) && !(prevActs.some((a) => a.kind === 'undo_initial') && p.view.prompt && p.view.prompt.kind === 'initial_discard')) turnAlert('It is your turn');                  // the turn has just passed to this player (not after the player's own move)
}
// ---- an admin's pause of a tournament game (docs/admin_games_plan.md) ------------------------------------------------------------------------------------------
// The server refuses every move while it lasts and the clocks stand still (their `running` is off); `#pausebox` says who paused and why. A force undo makes the page load again.
function setPaused(p) {
  P.paused = p || null;
  const box = $('pausebox');
  if (!box) return;
  box.replaceChildren();
  box.hidden = !P.paused;
  if (!P.paused) return;
  box.append(el('b', '', '⏸ The game is paused by ' + (P.paused.by_name || 'an admin') + '. '), document.createTextNode(P.paused.reason || ''));
  if (P.paused.note) box.append(el('div', 'small', P.paused.note));
}
function adminPushed(m) {
  if (m.reload) {
    setPaused({ ...(P.paused || {}), note: m.note || 'An admin took back moves: the game is loaded again.' });
    setTimeout(() => location.reload(), 1500);
    return;
  }
  if (m.clock) setClock(m.clock);
  setPaused(m.paused);
  if (m.what === 'pause') turnAlert('An admin has paused the game');
  if ($('actionbar')) refreshBar();
}
function playMessage(m) {
  if (m.type === 'admin') { adminPushed(m); return; }
  if (m.type === 'abandon') setAbandon(m, true);
  else if (m.type === 'stopclock') setStop(m, true);
  else if (m.type === 'state') pushLive(m);
  else if (m.type === 'lobby') { (m.names || []).forEach((n, i) => { if (n) S.replay.players[i].name = n; }); if (m.status) P.status = m.status; playHeadline(); render(); if (P.status === 'playing') onStarted(); refreshElos(); }
  else if (m.type === 'status') { P.status = m.status; render(); playEndCheck(); if (P.status === 'playing') onStarted(); }
  else if (m.type === 'castreq') castRequestsPushed();                  // (a caster asks to cast this table / an answer: cast.js)
  else if (m.type === 'casters') castersPushed(m.names, m.watch);                  // (a tournament game: who is in the caster view now, cast.js)
  else if (m.type === 'viewers') viewersPushed(m);                                // (who watches the table: the list under the player boxes and the number in the chat window)
}
// The Elo of each seat with an account (shown in the zoo tabs as "name (elo)"): in the skeleton, and from the lobby view when a player joins later (the pushed lobby message has only the names).
function setElos(elos) {
  let changed = false;
  (elos || []).forEach((e, i) => { const p = S.replay.players[i]; if (p && e != null && p.elo !== e) { p.elo = e; changed = true; } });
  return changed;
}
async function refreshElos() {
  const r = await playApi('').catch(() => null);
  if (r && r.ok && setElos(r.body.elos)) render();
}
export async function playConnect() {
  let base = '';
  try { const cfg = await (await fetch('/api/live/config')).json(); base = cfg.ws_base || ''; if (P.seat !== null && P.seat !== undefined) startEngine(cfg.engine_bundle); } catch (e) { /* no config: poll */ }
  const open = () => {
    const ws = P.token ? new WebSocket(base + '/ws/' + P.id, ['arknova', 'seat.' + P.token]) : new WebSocket(base + '/ws/' + P.id);   // (the seat token as a subprotocol, never in the URL: security audit F7)
    P.socket = ws;
    let ping = null;
    ws.onopen = () => {
      P.backoff = 1000; ping = setInterval(() => { try { ws.send('ping'); } catch (e) { /* closed */ } }, 25000);
      if (!P.token) identify(ws);                                           // (a spectator says who it is: the list of spectators, spectators.js)
      catchUp();                                                            // (what was pushed before the socket was open is asked once: a Resume of the clock in the second the page loaded was lost, p2612210001 02:45)
    };
    ws.onmessage = (e) => { if (e.data === 'pong') return; try { playMessage(JSON.parse(e.data)); } catch (err) { /* not for us */ } };
    ws.onclose = () => { clearInterval(ping); if (P.socket === ws) viewersPushed(null); if (P.status === 'playing' || P.status === 'waiting') setTimeout(open, P.backoff = Math.min(P.backoff * 2, 15000)); };
  };
  const catchUp = async () => {
    if (P.status !== 'playing') return;
    const r = await playApi('/state').catch(() => null);
    if (r && r.ok && r.body.version > P.version) pushLive(r.body);
    const sc = await playApi('/stopclock').catch(() => null);
    if (sc && sc.ok && P.status === 'playing') setStop(sc.body, false);
    const ab = await playApi('/abandon').catch(() => null);
    if (ab && ab.ok && P.status === 'playing' && !(ab.body.status && ab.body.status !== P.status)) setAbandon(ab.body, false);
  };
  if (base) { open(); return; }
  P.poll = setInterval(async () => {                                      // (no socket server configured: ask every 2 seconds)
    const r = await playApi('/state').catch(() => null);
    if (r && r.ok) { if (r.body.version > P.version) pushLive(r.body); else if (r.body.status && r.body.status !== P.status) { const was = P.status; P.status = r.body.status; render(); if (was === 'waiting') onStarted(); else if (P.status === 'playing') refreshClock(); } }
    const lobby = await playApi('').catch(() => null);                      // (and the names of the seats, which a socket would push)
    if (lobby && lobby.ok) {
      let changed = false;
      (lobby.body.names || []).forEach((n, i) => { if (n && S.replay.players[i] && S.replay.players[i].name !== n) { S.replay.players[i].name = n; changed = true; } });
      if (setElos(lobby.body.elos)) changed = true;
      if (changed) { playHeadline(); render(); }
      if (lobby.body.status && lobby.body.status !== P.status && ['waiting', 'playing'].includes(lobby.body.status)) {       // (the status comes with the names: the game has started)
        const was = P.status; P.status = lobby.body.status; render();
        if (was === 'waiting' && P.status === 'playing') onStarted();
      }
    }
    if (r && r.ok && P.status === 'playing') {                            // (and the proposal to abandon, which a socket would push)
      const ab = await playApi('/abandon').catch(() => null);
      if (ab && ab.ok) { if (ab.body.status && ab.body.status !== P.status) { P.status = ab.body.status; render(); playEndCheck(); } else setAbandon(ab.body, true); }
      const sc = await playApi('/stopclock').catch(() => null);
      if (sc && sc.ok && P.status === 'playing') setStop(sc.body, true);
    }
    else if (r && r.status === 404) { clearInterval(P.poll); P.status = 'closed'; render(); playEndCheck(); }
    if (['finished', 'conceded', 'abandoned', 'closed'].includes(P.status)) clearInterval(P.poll);        // (over: nothing more to ask)
  }, 2000);
}
// ---- the end of the game ------------------------------------------------------------------------------------------------------------
// The results table of the replays (results.js: Compare | Graph, the switch Final board | Game stats in the move bar) opens in place of the boards. The engine's numbers come
// with the last view (`end.post_stats`, `end.map_stats`, live/projection.py), the thinking time the server measured (`end.think`, seconds, live/clock.py `think_advance`), the
// Elo of the accounts from `/api/games/{id}/elo` (a rated game's new rating and its change once the wrap-up wrote them, else the account's rating). An abandoned game has none.
function showGameEnd(end) {
  if (P.endShown) return;
  P.endShown = true;
  if (end.abandoned) { render(); return; }                                  // (the move bar says the game was abandoned: playWaitingBar)
  S.replay.post_stats = end.post_stats || null;
  S.replay.map_stats = end.map_stats || null;
  (end.think || []).forEach((t, i) => { if (S.replay.players[i]) S.replay.players[i].thinking_time = t; });
  S.replay.graph_steps = effectiveSteps(S.replay.steps);
  S.results = true;
  render();
  loadElos();
  loadGraphSteps();
}
// The graphs of the results are drawn from the saved replay of the game: it has the whole game (this page may have been opened in the middle of it) and no move that was taken back. It is
// written by the wrap-up a moment after the last move: a few tries, further and further apart; without it the graphs stay as the page can draw them itself (live-history.js).
async function loadGraphSteps() {
  for (const wait of [1500, 2500, 5000, 10000, 20000, 40000]) {
    await new Promise((ok) => setTimeout(ok, wait));
    const r = await fetch('/api/tables/' + encodeURIComponent(P.id) + '/replay').catch(() => null), d = r && r.ok ? await r.json().catch(() => null) : null;
    if (!d || !Array.isArray(d.steps) || !d.steps.length) continue;
    S.replay.graph_steps = d.steps;
    if (S.results) render();
    return;
  }
}
async function loadElos() {
  for (let i = 0; i < 12; i++) {
    const r = await playApi('/elo').catch(() => null);
    if (r && r.ok) {
      if (r.body.scavenge) S.replay.scavenge = r.body.scavenge;                // (a scavenged game: how the original one ended, results.js `scavengedBox`)
      (r.body.seats || []).forEach((e, k) => { const p = S.replay.players[k]; if (p && e) { p.elo_after = e.elo; p.elo_change = e.change; } });
      if (S.results) render();
      if (!r.body.pending) return;
    }
    await new Promise((ok) => setTimeout(ok, 1500));                       // (a rated game: the ratings are written by the wrap-up a moment after the last move)
  }
}

// the game has ended but its last position did not reach the page (the socket closed first, or there is none): ask for the result instead
export function playEndCheck() {
  if (['finished', 'conceded', 'abandoned', 'closed'].includes(P.status) && !P.endShown && !P.leaving) { P.leaving = true; setTimeout(endFromResult, 1500); }
}
async function endFromResult() {
  for (let i = 0; i < 15 && !P.endShown; i++) {
    const r = await fetch('/api/games/' + encodeURIComponent(P.id) + '/result').catch(() => null);
    if (r && r.ok) {
      const d = await r.json();
      if (d.status === 'abandoned') { showGameEnd({ abandoned: true }); return; }
      if (d.status === 'finished' || d.status === 'conceded') { location.replace('/end.html?game=' + encodeURIComponent(P.id)); return; }       // (the end page opens the replay of the game, with its results)
    }
    await new Promise((ok) => setTimeout(ok, 1000));
  }
}

// ---- the turn alert ---------------------------------------------------------------------------------------------------------------------
// When the turn passes to the player: a short sound, the tab title flashes while the page is in the background and, when allowed, a browser notification.
let alertsOn = true, audioCtx = null, titleTimer = null;
try { alertsOn = localStorage.getItem('playAlerts') !== 'off'; } catch (e) { /* no storage */ }
function beep() {
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === 'suspended') audioCtx.resume();
    const t = audioCtx.currentTime;
    [660, 880].forEach((f, i) => {
      const o = audioCtx.createOscillator(), g = audioCtx.createGain();
      o.type = 'sine'; o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t + i * 0.16); g.gain.exponentialRampToValueAtTime(0.18, t + i * 0.16 + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + i * 0.16 + 0.15);
      o.connect(g).connect(audioCtx.destination);
      o.start(t + i * 0.16); o.stop(t + i * 0.16 + 0.16);
    });
  } catch (e) { /* the browser does not allow sound yet */ }
}
document.addEventListener('alertsound', beep);                              // (the setting "Alert sound" was switched on: the sound once, settings.js)
function stopTitleFlash() {
  if (titleTimer) { clearInterval(titleTimer); titleTimer = null; document.title = 'Play ' + P.id + ' - Park Nova'; }
}
function turnAlert(text) {
  if (!alertsOn || P.seat === null) return;
  if (S.alertSound) beep();                                                   // (the setting "Alert sound", default off; the flashing title and the notification stay)
  if (document.hidden || !document.hasFocus()) {
    if (!titleTimer) {
      let on = false;
      titleTimer = setInterval(() => { on = !on; document.title = on ? '\u{1F514} ' + text : 'Play ' + P.id + ' - Park Nova'; }, 1000);
    }
    try { if (window.Notification && Notification.permission === 'granted') new Notification('Ark Nova', { body: text, tag: 'ark-nova-turn-' + P.id }); } catch (e) { /* not allowed */ }
  }
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) stopTitleFlash(); });
window.addEventListener('focus', stopTitleFlash);

export async function playLive(action) {
  if (S.forkBusy) return;
  if (P.clock && P.clock.halted) { renderForkMoves('The clock is stopped: resume it to move.'); return; }          // (the players stopped the clock: no moves until it runs again)
  parkChoice(action);                                                       // (a free action: the open decision comes back after it, park.js)
  S.assocPending = assocViewOf(action);                                     // (a university: its Cancel / Undo reopen the choice it came from; consumed by `pushLive`)
  S.forkBusy = true;
  renderForkMoves();
  if (await playLocal(action)) return;                                      // (played at once in the page, sent in the background: localplay.js)
  if (pending()) await drained();                                           // (a move only the server can play waits for the moves shown before it)
  const last = S.replay.steps[S.replay.steps.length - 1];
  const post = (check) => playApi('/actions', { version: last.version, action: { player: action.player, kind: action.kind, args: action.args }, request_id: (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)),
                                               ...(check ? { check: true, check_irreversible: !S.irrRun } : {}) });          // (S.irrRun: the rest of a "Draw all from deck" run of a bonus's cards, asked once for the first card; action-bar.js `drawAllBonusCards`)
  const send = async (check) => { P.sendingOwn = true; try { return await post(check); } finally { P.sendingOwn = false; } };          // (only while the request runs: a push then is this move)
  const refused = (r) => new Error(r.status === 409 ? 'Another move got in first: look at the new position.' : r.body.message || 'that move cannot be played');
  let irr = !!S.irrRun;                                                    // (the move cannot be taken back: the server's warning below, or the rest of a draw run)
  try {
    let done = await send(true);                                             // one request: the move is played at once unless the player must be asked first (changelog 173; it was /preview, then /actions)
    if (!done.ok) throw refused(done);
    if (done.body.needs_confirm) {                                           // (nothing was played: ask, then send it again without the check)
      if (!(await confirmTokens(done.body))) { S.forkBusy = false; S.soleRun = null; S.keepSpend = 0; S.notPlayed = true; S.assocPending = null; refreshBar(); return; }          // (declined: nothing was played)
      if (done.body.irreversible) irr = true;
      if (done.body.irreversible && !S.irrRun) {
        S.forkBusy = false;
        const ok = await warnIrreversible(done.body.reason);
        if (!ok) { S.soleRun = null; S.keepSpend = 0; S.notPlayed = true; S.assocPending = null; refreshBar(); return; }          // (declined: nothing was played, action-bar.js `tickSole` / fork.js `t1Bar` keep nothing for it)
        S.forkBusy = true;
      }
      done = await send(false);
      if (!done.ok) throw refused(done);
    }
    S.forkBusy = false;
    pushLive({ ...done.body, own: true });
    if (irr) for (const st of S.replay.steps) if (st.version === done.body.version) st.irreversible = true;          // (Undo never goes back past it: action-bar.js `undoTarget`, owner 2026-12-17)
  } catch (err) {
    S.forkBusy = false; S.soleRun = null; S.keepSpend = 0; S.notPlayed = true; S.assocPending = null;                 // (the move failed: as a declined warning)
    renderForkMoves(err.message);
  }
}
// ---- moves the page plays itself (localplay.js) -------------------------------------------------------------------------------------------------------------------
const localHooks = {
  api: (path, body) => playApi(path, body),
  confirmed: (body) => { if (body.view && body.view.clock) setClock(body.view.clock); },
  resync: async (body) => {                                                  // the server refused a move shown already, or its position differs: its position is shown
    let sb = body && body.view ? body : null;
    if (!sb) { const r = await playApi('/state').catch(() => null); sb = r && r.ok && r.body.view ? r.body : null; }
    const steps = S.replay.steps, cut = sb ? steps.findIndex((st) => st.version >= sb.version) : -1;
    if (!sb || cut === 0) { location.reload(); return; }
    if (cut > 0) steps.splice(cut);                                          // (the steps of the server's version and later: the page's own, made again from the server's)
    P.version = steps[steps.length - 1].version;
    S.forkBusy = false;
    pushLive({ ...sb, own: true });
    renderForkMoves('The server did not accept a move as shown: its position is on the board.');
  },
};
async function playLocal(action) {
  if (!localOn || !localReady() || P.paused) return false;
  const pred = await predict(action);
  if (!pred) return false;
  const w = pred.warnings || {};
  if (w.ignore_token || w.icon_token || (w.irreversible && !S.irrRun)) {     // (asked as for a move the server plays, play.js `playLive`)
    S.forkBusy = false;
    if (!(await confirmTokens(w))) { S.soleRun = null; S.keepSpend = 0; S.notPlayed = true; S.assocPending = null; refreshBar(); return true; }
    if (w.irreversible && !S.irrRun && !(await warnIrreversible(w.reason))) { S.soleRun = null; S.keepSpend = 0; S.notPlayed = true; S.assocPending = null; refreshBar(); return true; }
  }
  const base = P.version;
  enqueue(action, base, pred, localHooks);
  S.forkBusy = false;
  pushLive({ version: base + 1, view: pred.view, decision: pred.decision, label: pred.label, local: true });
  return true;
}
window.addEventListener('pagehide', () => { if (P.id) flushOnLeave(P.id, playHeaders()); });

// What the player the game waits for must do (owner 2026-12-20): the first words of their own bar ("must choose an action card"), with their name in their colour; the
// prompt of the other seat comes without its arguments (live/projection.py), so the words follow its kind only. At the end of a turn (confirm / undo / restart) the
// other player reads the last line of that turn, as the replay shows it.
const MUST = {
  choose_action_card: 'must choose an action card', build_place: 'must build', cards_take: 'must draw cards', cards_discard: 'must discard cards',
  sponsors_play: 'must break or play sponsors', animals_play: 'must play an animal', association_tasks: 'must choose an association task to perform', effects: 'must choose an effect',
  map_select: 'must choose a map', break_window: 'must resolve the break', final_window: 'must resolve the end of the game', draft: 'must draft action cards',
};
function mustWords(pr, seat, st) {
  if (pr.kind === 'initial_discard') { const keep = st.players[seat] && st.players[seat].map_id === '14' ? 5 : 4; return 'must choose ' + keep + ' cards to keep'; }
  return MUST[pr.kind] || 'must decide';
}
function waitingNodes(seats, pr, st) {
  if (!pr || !seats.length) return [el('b', '', 'Waiting for the other player…')];
  if (pr.kind === 'confirm_turn') {                                          // the last line of the turn (a step without a line of its own shows the line before it: frames.js `stepText`)
    const lines = String(stepText(S.step) || '').split('\n').filter((l) => l.trim());
    if (lines.length) return [labelNode(shortDraw(lines[lines.length - 1]), S.replay.steps[S.step])];
  }
  if (pr.args && pr.args.pilfer) {                                          // (a started Pilfering: its owner can do nothing until the victim has answered; owner 2026-12-24)
    const who = el('span', 'who', S.replay.players[seats[0]] ? S.replay.players[seats[0]].name : 'the other player');
    who.style.color = seatText(seats[0]);
    return [el('b', '', 'Pilfering: waiting for '), who, el('b', '', ' to make a decision')];
  }
  const out = [];
  seats.forEach((s, k) => {
    if (k) out.push(el('b', 'and', 'and'));
    const who = el('span', 'who', S.replay.players[s] ? S.replay.players[s].name : 'a player');
    who.style.color = seatText(s);
    out.push(who);
  });
  const words = [...new Set(seats.map((s) => mustWords(pr, s, st)))];          // (both keep their starting cards and one of them is on Lagoon: 5 cards there, 4 elsewhere, so no number fits both, owner 2026-12-24)
  out.push(el('b', '', ' ' + (words.length > 1 ? 'must choose their starting hand' : words[0])));
  return out;
}
export function playWaitingBar(bar) {
  bar.hidden = false;
  bar.replaceChildren();
  const st = S.replay.steps[S.step].state, pr = st.prompt;
  const name = (seat) => (S.replay.players[seat] ? S.replay.players[seat].name : 'a player');
  const toAct = Array.isArray(st.to_act) ? st.to_act : [];            // the seats that have a move now (both when both discard at once)
  let text = '';
  if (['finished', 'conceded', 'abandoned', 'closed'].includes(P.status)) {
    const ot = P.endInfo && P.endInfo.reason === 'overtime' && P.endInfo.conceded !== null && P.endInfo.conceded !== undefined ? name(P.endInfo.conceded) + ' lost on time' : null;
    text = ot || (P.status === 'abandoned' ? 'The game was abandoned: no winner.' : 'The game is over.');          // (the results table replaces the boards: showGameEnd, results.js)
  }
  else if (['error'].includes(P.status)) text = 'The game is over (' + P.status + ').';
  else if (P.status === 'waiting') text = 'Waiting for the other player to join…';
  else if (pr && pr.kind === 'study') text = (P.seat === null ? 'The players are studying the map. Time left: ' : 'You are ready. Time left: ');          // (not who else is ready)
  else if (P.seat !== null && personStep(S.replay.steps[S.step + 1] || {})) text = String(S.replay.steps[S.step].label || '').split('\n').filter((l) => l.trim()).pop().replace(/<[A-Z-]+>/g, '').trim();          // (the Lagoon deal is still being shown, step by step: the bar tells that line, not who the game waits for)
  else {
    const seats = toAct.length ? toAct.filter((s) => s !== P.seat) : pr && pr.player !== P.seat ? [pr.player] : [];
    bar.append(...waitingNodes(seats, pr, st));
  }
  if (text) bar.append(el('b', '', text));
  const redo = (S.replay.steps[S.step].actions || []).find((a) => a.kind === 'undo_initial');          // (the starting hand is chosen, the other player still chooses: the choice can be taken back)
  if (redo && P.status === 'playing') {
    const b = el('button', 'turnbtn undo', 'Undo');
    b.type = 'button'; b.disabled = S.forkBusy; b.onclick = () => playFork(redo);
    bar.append(b);
  }
  if (S.forkError) bar.append(el('span', 'forkerror', S.forkError));        // (a refused proposal to abandon, a concession...: the player who waits has no other place to read it)
  if (pr && pr.kind === 'study' && P.status === 'playing') bar.append(Object.assign(el('b', 'studyclock'), { textContent: studyText() }));
  if (['finished', 'conceded'].includes(P.status)) {
    const a = el('a', '', 'Open the replay');
    a.href = '/observation-tower?table=' + encodeURIComponent(P.id);
    a.title = 'The record is ready a moment after the end of the game';
    bar.append(a);
  }
}
// confirm the turn / take it back: legal actions of the engine, drawn like the buttons of the replay's confirm bar
export function playTurnButtons(bar, acts) {
  const find = (k) => acts.find((a) => a.kind === k);
  if (!find('confirm_turn') && !find('undo_last') && !find('restart_turn')) return;
  for (const [cls, label, kind] of [['confirm', 'Confirm', 'confirm_turn'], ['undo', 'Undo', 'undo_last'], ['restart', 'Restart', 'restart_turn']]) {
    const a = find(kind);
    if (!a && cls === 'confirm') continue;
    const b = el('button', 'turnbtn ' + cls, label);
    b.type = 'button'; b.disabled = !a || S.forkBusy || (cls === 'undo' && !undoMoves());          // (Undo: nothing of the player's own to take back, only moves the page made after a move that cannot be taken back: off)
    if (a) b.onclick = async () => { if (cls === 'confirm') { playFork(a); return; } if (cls === 'restart') { restartHeld(a); return; } const re = reopenAfterUndo(); await undoLast(a); if (re) re(); };          // (a run of the break's "All" income is taken back as a whole)
    if (cls === 'confirm') venomNote(bar);
    bar.append(b);
  }
}

export function playHeadline() {                                             // who is who and who plays first (known as soon as the game has started)
  const t = $('forkinfo'); if (!t) return;
  const me = P.seat === null ? 'spectating' : 'you are ' + S.replay.players[P.seat].name;
  const started = P.status !== 'waiting';
  t.hidden = false;
  t.dataset.live = '1';
  const text = 'Live game ' + P.id + ' · ' + me + (S.replay.marine_worlds ? ' · Marine Worlds' : '') + (started && S.replay.players[0] ? ' · First player: ' + S.replay.players[0].name + (P.seat === 0 ? ' (you)' : '') : '');
  let line = t.querySelector('.playline');
  if (!line) { line = el('span', 'playline'); t.prepend(line); }
  line.textContent = text;
}
export function initPlay() {
  document.title = 'Play ' + P.id + ' - Park Nova';
  if ($('chatroot') && !P.chat) {                                              // the chat of the table: the players write with their seat token, a spectator needs an account
    P.chat = mountChat($('chatroot'), { kind: 'tables', id: P.id, token: P.token, me: chatMe, ...chatWindow() });
  }
  const box = $('forkinfo');
  box.hidden = false;
  box.replaceChildren();
  playHeadline();
  if (P.seat !== null) { S.dockSel = { seat: P.seat, kind: 'hand' }; S.dockHidden = false; }
  document.body.classList.add('forkpage', 'playpage');
  initLive({ api: playApi, render, say: renderForkMoves, endCheck: playEndCheck, pushLive, alert: turnAlert, setClock, clockLeft });
  playConnect();
  castBoot();                                                                    // (a tournament game: the casters, cast.js)
  setInterval(tickClocks, 500);
}
