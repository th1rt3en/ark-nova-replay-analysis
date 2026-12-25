// [module] Step navigation: timeline, autoplay, speed, keyboard, move list.
import { $, el, seatColor } from './util.js';
import { S } from './state.js';
import { askSpectated, canChoosePov, labelOf, mergedAway, mergedFrom, povState, silentStep } from './pov.js';
import { cardMarks } from './cards.js';
import { draftMarks, openTurnStart, turnEnds } from './action-bar.js';
import { engineBadge, labelNode, stepLabelNode } from './log-labels.js';
import { render } from './main.js';
import { keepSel } from './fork.js';
import { framesOf } from './frames.js';
import { revealAt } from './reveal.js';
import { FORK, PLAY, SANDBOX, MINIGAME } from './state.js';
import { groupsOf, NEUTRAL_COLOR } from './log-filter.js';
import { closeResults, openResults, resultsAvailable } from './results.js';
import { cardAnimationsBusy } from './card-motion.js';
import { stepSounds } from './animal-sounds.js';
import { restoreParked } from './park.js';
import { blockAt, finalShowRunning, playFinalShow, wantFinalShow } from './endshow.js';

const PLAY_SVG = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 2l13 8-13 8z"/></svg>', PAUSE_SVG = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 3h4v14H4zM12 3h4v14h-4z"/></svg>';
export function setPlaying(on) {
  if (PLAY && on) return;                                                // (live play: no autoplay through the game)
  if (S.timer) { clearInterval(S.timer); S.timer = null; }
  if (on && atEnd()) go(0);                                              // started at the end: play again from the start
  if (on) S.timer = setInterval(() => { if (cardAnimationsBusy()) return; if (atEnd()) setPlaying(false); else stepBy(1); }, 1000 / S.speed);
  const b = $('play');
  b.innerHTML = on ? PAUSE_SVG : PLAY_SVG;
  b.title = on ? 'Stop autoplay (Space)' : 'Start autoplay (Space)';
  b.setAttribute('aria-label', on ? 'Stop autoplay' : 'Start autoplay');
  b.classList.toggle('on', on);
}
export function setSpeed(x) {
  S.speed = x;
  if (S.timer) setPlaying(true);                                       // restart the timer at the new rate
}

// ---- timeline: |----|------|----|, each | is the start of a round (the step after a break ends) ---------------------
function roundStarts() {
  const starts = [0], steps = S.replay.steps;
  if (SANDBOX) {                                                         // (the sandbox's steps are the engine's: a round starts at the first step whose state has a higher round number)
    steps.forEach((s, i) => { if (i && s.state && steps[i - 1].state && s.state.round > steps[i - 1].state.round) starts.push(i); });
    return starts;
  }
  steps.forEach((s, i) => {
    if (FORK && i > S.forkAt) { if (s.state && steps[i - 1].state && s.state.round > steps[i - 1].state.round) starts.push(i); return; }          // (a fork's own steps are the engine's, like the sandbox's)
    if (/^End of the break/im.test(s.label || '') && i + 1 < steps.length) starts.push(i + 1);
  });
  return starts;
}
// Jumping by rounds (replay, fork and sandbox; not the live game): right click on the timeline, Ctrl + Left / Right, Ctrl (or Alt) + 1-9.
export const roundJumps = () => !PLAY && !MINIGAME;
const roundOf = (step) => { const st = roundStarts(); let k = 0; st.forEach((a, i) => { if (a <= step) k = i; }); return k; };      // (0-based round that holds a step)
// The round jumps start round 1 after the starting hands are chosen: the first step after the starting discards (`merge_group` 'discard'); the action card draft and the starting hand selection
// belong to no round (Ctrl + 0 goes there: step 0). Without starting discards in the steps (the sandbox) round 1 starts at step 0 as before. (The timeline keeps its first segment from step 0.)
function jumpStarts() {
  const st = roundStarts(), steps = S.replay.steps;
  let last = -1;
  steps.forEach((s, i) => { if (s.merge_group === 'discard') last = i; });
  if (last >= 0 && last + 1 < steps.length && (st.length < 2 || last + 1 < st[1])) st[0] = last + 1;
  return st;
}
export function goStart() {                                               // Ctrl + 0: the first step, with the choice of the spectated player (replay)
  if (S.timer) setPlaying(false);
  go(0, 0);
  if (canChoosePov()) askSpectated(true);
}
// Where a round jump lands: the frame that asks the first player to choose an action card (the decision frame at the end of the step before the round's first turn, frames.js), else the
// round's first step itself. [step, frame]
function decisionSpot(t) {                                                // the frame that asks the player of the turn starting at step t to choose an action card ('decision', the end of the step before), or null
  const p = t - 1;
  if (p >= 0 && !mergedAway(S.replay.steps[p]) && !dealMerged(p)) { const f = framesOf(p); if (f[f.length - 1] === 'decision') return [p, f.length - 1]; }
  return null;
}
function roundSpot(i) {
  const t = turnStarts().find((a) => a >= i);          // (the round's first turn: a round can begin with steps of its own before it, e.g. the display refilled after the break)
  return decisionSpot(t === undefined ? i : t) || [i, 0];
}
const turnSpot = (t) => decisionSpot(t) || [t, 0];          // a turn jump lands where the turn asks for its action card ("X must choose an action card"), like the round jumps
const spotBefore = (a, b) => a[0] < b[0] || (a[0] === b[0] && a[1] < b[1]);
export function goRound(n) {                                              // the start of round n (1-based); past the last round: nothing
  const st = jumpStarts();
  if (n < 1 || n > st.length) return;
  if (S.timer) setPlaying(false);
  const [i, ph] = roundSpot(st[n - 1]);
  go(i, ph);
}
// Shift + Right / Ctrl + Right past the last turn / round of a finished game: the final scoring show starts (Animations "All") instead of the results table; `goTurnBy` / `goRoundBy` call it
// where they used to go to the end. The board behind the show is the frame before it, as when › steps into it. False: no show (animations off, nothing to show, already inside the end).
function finalShowJump() {
  const n = S.replay.steps.length - 1, fb = !MINIGAME && wantFinalShow() ? blockAt(n) : null;
  if (!fb || S.step >= fb.start || finalShowRunning()) return false;
  let f = [fb.start, 0];
  do { f = frameAfter(f[0], f[1], -1); } while (f && skipFrame(f[0], f[1]));
  if (!f) return false;
  go(f[0], f[1]);
  const at = [S.step, S.phase];
  return playFinalShow(() => { if (S.timer) setPlaying(false); go(fb.end, 99); if (resultsAvailable()) openResults(); }, () => go(at[0], at[1]), fb);
}
export function goRoundBy(d) {
  if (PLAY) return;                                                      // (live play: no stepping through the game, `openClamp`)                                            // d = -1: the start of this round (the one before when already there); d = 1: the start of the next round (the end of the game from the last round)
  const st = jumpStarts().map(roundSpot), cur = [S.step, S.phase];
  if (spotBefore(cur, st[0])) { if (d < 0) { if (S.timer) setPlaying(false); return go(0, 0); } return goRound(1); }          // (before round 1: back to step 0, forward to round 1)
  let k = 0; st.forEach((a, i) => { if (!spotBefore(cur, a)) k = i; });
  const atStartOfK = cur[0] === st[k][0] && cur[1] === st[k][1];
  if (d < 0) { navBack = true; try { return goRound(atStartOfK ? Math.max(1, k) : k + 1); } finally { navBack = false; } }
  if (k + 1 < st.length) return goRound(k + 2);
  if (S.timer) setPlaying(false);
  if (finalShowJump()) return;
  go(S.replay.steps.length - 1, 99);
}
// Jumping by turns (Shift + Left / Right, same pages as the round jumps): a turn is one player's turn, from its first step. The replay's steps carry the log's turn (`turn_context`, the same turn
// keeps its `index`; the break and the setup belong to no turn); the engine's steps of the sandbox have none: there a turn is the active player and the state's turn number, and the step that puts the
// action card back (`turnEnds`, it already passes the turn on) still belongs to the turn it ends.
function turnStarts() {
  const starts = [], steps = S.replay.steps;
  let prev = null;
  steps.forEach((s, i) => {
    const st = s.state;
    if (!st || (st.phase !== 'turn' && st.phase !== 'final_turns')) return;
    const tc = st.turn_context;
    let key;
    if (tc) { if (tc.phase !== 'turn' && tc.phase !== 'final_turns') return; key = 'c' + tc.index; }
    else if (turnEnds(i)) return;
    else key = 'e' + st.active_player + ':' + st.turn;
    if (key !== prev) starts.push(i);
    prev = key;
  });
  return starts;
}
export function goTurnBy(d) {
  if (PLAY) return;                                             // d = -1: the start of this turn (the one before when already there, or the first step before the first turn); d = 1: the start of the next turn (the end of the game after the last one); the start is `turnSpot`
  const st = turnStarts().map(turnSpot), cur = [S.step, S.phase];
  if (S.timer) setPlaying(false);
  if (d < 0) {
    const back = st.filter((a) => spotBefore(a, cur));
    const [i, ph] = back.length ? back[back.length - 1] : [0, 0];
    return goBack(i, ph);
  }
  const next = st.find((a) => spotBefore(cur, a));
  if (next !== undefined) return go(next[0], next[1]);
  if (finalShowJump()) return;
  go(S.replay.steps.length - 1, 99);
}
export function buildTimeline() {
  const tl = $('timeline'), n = S.replay.steps.length, starts = roundStarts();
  if (!tl) return;                                                       // (no timeline element on the page)
  tl.replaceChildren();
  tl.append(el('div', 'tlfill'));                                        // (the part of the game that is over, left of the head; under the round marks)
  starts.forEach((a, k) => {
    const b = k + 1 < starts.length ? starts[k + 1] : n;
    const seg = el('div', 'tlseg');
    seg.style.flexGrow = b - a;
    tl.append(seg);
  });
  if (FORK && !SANDBOX && !PLAY && S.forkAt > 0 && n > 1) {                // a fork: the game it was forked from is hatched and a mark like the round marks stands at the fork point (parkposter.css `.tlhist`, `.tlforkmark`)
    const at = S.forkAt / (n - 1) * 100 + '%', hist = el('div', 'tlhist'), mark = el('div', 'tlforkmark');
    hist.style.width = at; mark.style.left = at;
    tl.append(hist, mark);
  }
  tl.append(el('div', 'tlhead'));
  // a click goes to the step under the pointer; the head (or the whole bar) can be dragged: the board follows while the pointer moves (at most one redraw per frame)
  const stepAt = (e) => { const r = tl.getBoundingClientRect(); return Math.round(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * (n - 1)); };
  let dragging = false, want = -1, frame = 0;
  const flush = () => { frame = 0; if (want >= 0 && want !== S.step) go(want); want = -1; };
  tl.onpointerdown = (e) => {
    if (e.button !== 0 && e.pointerType === 'mouse') return;
    dragging = true; tl.setPointerCapture(e.pointerId); tl.classList.add('dragging');
    if (S.timer) setPlaying(false);                                       // (autoplay would fight the hand that holds the head)
    want = stepAt(e); flush(); e.preventDefault();
  };
  tl.onpointermove = (e) => { if (!dragging) return; want = stepAt(e); if (!frame) frame = requestAnimationFrame(flush); };
  const end = (e) => { if (!dragging) return; dragging = false; tl.classList.remove('dragging'); if (tl.hasPointerCapture(e.pointerId)) tl.releasePointerCapture(e.pointerId); if (frame) { cancelAnimationFrame(frame); flush(); } };
  tl.onpointerup = end; tl.onpointercancel = end;
  tl.oncontextmenu = (e) => { if (!roundJumps()) return; e.preventDefault(); goRound(roundOf(stepAt(e)) + 1); };          // (right click: the start of the round under the pointer)
}
export function updateTimeline() {
  const head = document.querySelector('#timeline .tlhead'), fill = document.querySelector('#timeline .tlfill');
  const pct = (S.replay.steps.length > 1 ? S.step / (S.replay.steps.length - 1) * 100 : 0) + '%';
  if (head) head.style.left = pct;
  if (fill) fill.style.width = pct;
}

// ---- frames: a step is shown in consecutive frames (frames.js); the keys, buttons and autoplay go frame by frame, the timeline, log and jump box step by step ----
export const atEnd = () => S.step >= S.replay.steps.length - 1 && S.phase >= framesOf(S.step).length - 1;
export const atStart = () => S.step === 0 && S.phase === 0;
// The action card draft, seen from a player's point of view, shows nothing of what the opponent chooses (pov.js hides it): the opponent's steps ("X chooses action cards
// (action card draft)") would be frames that look exactly like the one before, and Next would seem to do nothing. The keys, buttons and autoplay skip them: a draft frame
// whose lightbox (the draft as the point of view sees it) is the same as the step before. They stay in the log, and the log, the timeline and the jump box still go there.
function draftSeen(i) {
  const st = S.replay.steps[i].state;
  if (!(st && st.phase === 'setup' && st.draft)) return null;
  const d = povState(st).draft;
  return JSON.stringify({ ...d, stage: d.stage === 'done' ? 'keep' : d.stage });          // ('done' only says that the opponent's keep, which is hidden, ended the draft: the lightbox looks the same)
}
// The step is the viewed player's own choice (its label starts with that player's name): never skipped, the viewer sees what they chose.
const ownChoice = (n) => { const me = S.replay.players[S.pov]; return !!me && String(S.replay.steps[n].label || '').startsWith(me.name + ' '); };
// The starting hands are dealt in one step: the log has one step per player ("X draws 8 cards and 2 endgame cards", `log_only`), the viewer shows them together whoever the point of view
// is (or none): the first draw of the pair leads to the second, whose state has both hands. The next step is the discard of both and the display's first replenish.
const dealMerged = (n) => { const a = S.replay.steps[n], b = S.replay.steps[n + 1]; return !!a.log_only && !!b?.log_only && a.merge_group === b.merge_group; };       // (the two starting draws, or the three steps of the starting discards)
function skipFrame(n, ph) {
  if (mergedAway(S.replay.steps[n])) return true;                         // (a draw of a run that is one step for this viewer, pov.js `mergedAway`)
  if (silentStep(S.replay.steps[n]) && n < S.replay.steps.length - 1) return true;          // (a step without text shows the board of the step before: ‹ › pass over it, the last step stays reachable)
  if (dealMerged(n)) return true;                                            // (the starting hands: both draws are one step, see `dealMerged`)
  if (S.pov === null || ph !== 0 || n < 1 || framesOf(n)[0] !== 'draft' || ownChoice(n)) return false;
  const seen = draftSeen(n);
  return seen !== null && seen === draftSeen(n - 1);
}
function frameAfter(n, ph, d) {
  if (d > 0) return ph < framesOf(n).length - 1 ? [n, ph + 1] : n < S.replay.steps.length - 1 ? [n + 1, 0] : null;
  return ph > 0 ? [n, ph - 1] : n > 0 ? [n - 1, framesOf(n - 1).length - 1] : null;
}
// Home: the starting hand selection (the step of the two starting draws, `merge_group` 'deal', shown as one step at the end of the run), or the action card draft (step 0) when the shown step is
// already the starting hand. A game without starting draws in its steps (a fork without history, a live game, the sandbox) or without a draft before them goes to step 0.
function dealRun() {
  const steps = S.replay.steps, run = [];
  steps.forEach((s, i) => { if (s.merge_group === 'deal') run.push(i); });
  return run;
}
export function homeTarget() {                                             // { step, kind: 'hand' | 'draft' | 'first' }
  const run = dealRun();
  if (!run.length || run[0] === 0) return { step: 0, kind: 'first' };
  return S.step >= run[0] && S.step <= run[run.length - 1] ? { step: 0, kind: 'draft' } : { step: run[0], kind: 'hand' };
}
export function goHome() { if (S.timer) setPlaying(false); go(homeTarget().step, 0); }
const HOME_TITLE = { hand: 'Jump to starting hand', draft: 'Jump to action card draft', first: 'Jump to first step' };
function syncHomeTitle() {                                                 // (the Home button says where it goes from the shown step)
  const b = $('first'); if (!b) return;
  const t = HOME_TITLE[homeTarget().kind];
  b.title = t + ' (Home)'; b.setAttribute('aria-label', t);
}
export function stepBy(d) {
  if (PLAY) return;                                                      // (live play: ‹ › and the arrow keys do nothing, `openClamp`)
  if (S.results) { if (d < 0) closeResults(); return; }                  // (the results of a finished replay sit after the last step: ‹ goes back to the final board)
  if (d > 0 && atEnd() && resultsAvailable()) { openResults(); return; }  // (› on the last step opens them, results.js)
  if (finalShowRunning()) return;                                        // (the final scoring show keeps the keys and autoplay while it plays, endshow.js)
  let f = frameAfter(S.step, S.phase, d);
  while (f && skipFrame(f[0], f[1])) { const g = frameAfter(f[0], f[1], d); if (!g) break; f = g; }
  const fb = d > 0 && f && !MINIGAME && wantFinalShow() ? blockAt(f[0]) : null;           // (replays, forks, live games and the sandbox: owner, 2026-11-25)
  if (fb && S.step < fb.start && f[0] >= fb.start) {                       // one step forward into the final scoring: the show plays it, then the last step and the results
    const at = [S.step, S.phase];
    if (playFinalShow(() => { if (S.timer) setPlaying(false); go(fb.end, 99); if (resultsAvailable()) openResults(); }, () => go(at[0], at[1]), fb)) return;
  }
  if (f) { S.backStep = d < 0 && f[0] < S.step; navBack = d < 0; go(f[0], f[1], d > 0); navBack = false; S.backStep = false; }
  else if (d < 0 && atStart() && canChoosePov()) askSpectated(true);       // (back from the very first step: the choice of the spectated player again, replay only)
}

// An unsuccessful Hunter / Scuba Dive (nothing of the revealed cards can be taken: the draw step is followed by the "discards ... (no animal)" step with no card kept): the replay
// shows the lightbox for 2 seconds and goes on to the step after the discard by itself, the viewer has no empty frames to click through. Only when the draw frame was reached by
// going forward (back, the timeline, the log and the jump box show every frame); a key press inside the 2 seconds simply goes on, the timer is dropped with the step.
let closeTimer = 0;
const CLOSE_MS = 2000;
function autoClose(forward) {
  clearTimeout(closeTimer); closeTimer = 0;
  if (!forward || FORK || PLAY || SANDBOX || MINIGAME || S.phase !== 0) return;
  const i = S.step, r = revealAt(i);
  if (!r || r.kept || (r.effect !== 'hunter' && r.effect !== 'scuba dive')) return;
  const next = revealAt(i + 1);
  if (!next || next.seat !== r.seat || next.effect !== r.effect || !next.kept || next.kept.length) return;
  if (i + 2 >= S.replay.steps.length) return;
  closeTimer = setTimeout(() => {
    closeTimer = 0;
    if (S.step === i && S.phase === 0 && !S.results) go(i + 2, 0, true);
  }, CLOSE_MS / (Number(S.animationSpeed) || 1));
}
// Lagoon (map 14): after the starting hands each player draws a person sponsor, one step per player (`merge_group` "person<seat>", replay/view.py). They are steps of their own (the
// move bar names each card) but the replay plays them on by itself: reached forward from the deal (or from the first sponsor) with animations on, the next step follows once the
// cards have landed. Not during autoplay (it steps on anyway), not with Animations = None (each is a step to click), dropped with any other move.
let chainTimer = 0;
function personChain(forward) {
  clearTimeout(chainTimer); chainTimer = 0;
  if (!forward || MINIGAME || S.timer || S.animations === 'none') return;
  const i = S.step, next = S.replay.steps[i + 1];
  if (!next || !/^person\d+$/.test(String(next.merge_group || '')) || S.phase !== framesOf(i).length - 1) return;
  const t0 = performance.now(), speed = Number(S.animationSpeed) || 1;
  const tick = () => {
    chainTimer = 0;
    if (S.step !== i || S.results) return;
    if (cardAnimationsBusy() && performance.now() - t0 < 20000) { chainTimer = setTimeout(tick, 80); return; }
    chainTimer = setTimeout(() => { chainTimer = 0; if (S.step === i && !S.results) goFree(i + 1, 0, true); }, 350 / speed);       // (a short rest on the landed cards, so the text of the step can be read)
  };
  chainTimer = setTimeout(tick, 120);
}
// Fork (not the sandbox): the open turn's steps before the newest one are never shown (action-bar.js `openTurnStart`, owner 2026-12-02). Stepping back (‹, the turn / round before) lands on
// the last finished step, any other way (›, autoplay, the log, the timeline, the jump box, the address, Go to the fork) on the newest step. `goFree` is for the page's own moves that pass through
// them (the Lagoon deal's person sponsors).
let navBack = false, navFree = false;
function openClamp(n, phase) {
  if (navFree) return [n, phase];
  if (PLAY) { const L = S.replay.steps.length - 1; return n === L ? [n, phase] : [L, 99]; }          // live play has no replay (owner 2026-12-02): the page stays on the newest step, only its own moves (`goFree`: a new move's lines, the Lagoon deal, the final scoring show) pass through others; the game log is the only record
  const L = S.replay.steps.length - 1, a = openTurnStart();
  if (a < 0 || n < a || n >= L) return [n, phase];
  return navBack ? [Math.max(0, a - 1), 99] : [L, 0];
}
export function goFree(n, phase = 0, animateCards = false) { navFree = true; try { go(n, phase, animateCards); } finally { navFree = false; } }
function goBack(n, phase = 0, animateCards = false) { navBack = true; try { go(n, phase, animateCards); } finally { navBack = false; } }
export function go(n, phase = 0, animateCards = false, prep = null) {          // (prep: called after the step's choices were cleared, right before the one render: play.js `pushLive` puts a viewer's open choice back there)
  S.cardMotionForward = animateCards;
  const before = S.step;
  S.results = false;                                                     // (going to any step, the last one included, leaves the results)
  n = Math.max(0, Math.min(S.replay.steps.length - 1, n));
  [n, phase] = openClamp(n, phase);
  while (n < S.replay.steps.length - 1 && (mergedAway(S.replay.steps[n]) || dealMerged(n))) n++;          // (a step inside a merged run leads to the end of the run)
  S.step = n;
  S.phase = Math.max(0, Math.min(framesOf(S.step).length - 1, phase));
  autoClose(animateCards);
  personChain(animateCards);
  stepSounds(animateCards);                                              // (an animal that entered a zoo plays its call: one step forward only, animal-sounds.js)
  syncHomeTitle();
  if (S.step !== before) { S.takeOpen = null; S.thresholdMode = null; S.marketMode = null; S.harborMode = null; S.t1Mode = false; S.unstoreMode = null; S.multiplierMode = null; S.slot1Mode = null; S.assertOpen = null; S.revealHidden = false; S.bpick = null; S.animalsMode = null; S.assocSpecies = null; S.assocMode = null; S.slotPick = null; S.forkMenu = null; S.tradeMode = false; S.snapMode = null; S.snapCard = null; S.pickOpen = null; S.forkError = ''; draftMarks.clear(); cardMarks.clear(); keepSel.clear(); S.forkSpend = S.keepSpend || 0; S.keepSpend = 0; S.skipMode = false; S.animalEnc = null; S.placement = null;  restoreParked(); }          // (the decision a free action was played from comes back: park.js)
  if (prep) prep();
  render();
}
// BGA's move numbers (the log's `move_id`): a step that joins several BGA moves has `move_from` (its first move) and `move_id` (its last); steps without one (a fork, the sandbox, a live
// game) go on counting from the last number. `show[i]`: the step starts a move that no earlier step has shown (only these have a number in the move list, the others stay blank),
// `cur[i]`: the number of the step for the jump box, `first[i]` / `last[i]`: the BGA moves it holds.
let moveCache = null;                                           // (the numbers depend on the steps and on the merged runs of the point of view only; the page asks for them on every render)
export function moveNumbers() {
  const key = S.replay.steps.length + ':' + S.pov;
  if (moveCache && moveCache.replay === S.replay && moveCache.key === key) return moveCache.value;
  const value = computeMoveNumbers();
  moveCache = { replay: S.replay, key, value };
  return value;
}
function computeMoveNumbers() {
  let top = -1;
  const first = [], last = [], show = [], cur = [];
  for (const s of S.replay.steps) {
    const has = s.move_id !== null && s.move_id !== undefined;
    const hi = has ? Number(s.move_id) : s.subNext || silentStep(s) ? Math.max(top, 0) : top + 1;          // (a step without text shares the number too: pov.js `silentStep`)          // (a later line of the same fork move shares its number: fork.js `expandSubSteps`)
    const mf = mergedFrom(s);
    const lo = mf !== null ? mf : has && s.move_from !== null && s.move_from !== undefined ? Number(s.move_from) : hi;
    first.push(lo); last.push(hi);
    if (mergedAway(s)) { show.push(false); cur.push(hi); continue; }                 // (a step inside a merged run has no number of its own: the run is shown under the number of its first move)
    show.push(lo > top); cur.push(lo > top ? lo : hi);
    top = Math.max(top, hi);
  }
  return { first, last, show, cur };
}
// the step a move number leads to: the first step that holds it, or the next one when BGA has no such move (-1: past the end)
export function stepOfMove(n) {
  const { last } = moveNumbers();
  let i = last.findIndex((x) => x >= n);
  while (i >= 0 && i < last.length - 1 && mergedAway(S.replay.steps[i])) i++;
  return i;
}
// the address of a position: BGA's move number (`#641`), then `.k` for the k-th later step of the same move (`#641.1`), then `.f` for a frame inside the step (`#641.1.2`, a decision frame, playback `frames.js`);
// trailing zeros are left out. Links of the earlier kind (the step index) now mean the move with that number.
export function moveHash(step, phase, results = false) {
  const { cur } = moveNumbers();
  const n = cur[step];
  let sub = 0;
  for (let j = step - 1; j >= 0 && cur[j] === n; j--) sub++;
  if (results) return String(n) + '.' + (sub + 1);                          // (the results sit one step after the last one: #456.12 when the final board is #456.11)
  const f = phase || 0;
  return String(n) + (f ? '.' + sub + '.' + f : sub ? '.' + sub : '');
}
// the [step, frame] an address leads to (a move BGA has no number for leads to the next step, a number past the end to the last step)
export function stepOfHash(h) {
  const [a, b, c] = String(h || '').replace(/^#/, '').split('.').map((x) => parseInt(x, 10));
  if (!Number.isFinite(a)) return [0, 0];
  const { cur } = moveNumbers();
  const same = [];
  cur.forEach((v, i) => { if (v === a) same.push(i); });
  let step;
  if (same.length) step = same[Math.min(Number.isFinite(b) ? b : 0, same.length - 1)];
  else { step = stepOfMove(a); if (step < 0) step = S.replay.steps.length - 1; }
  const results = same.includes(S.replay.steps.length - 1) && b === same.length;          // (one step past the last: the results)
  return [step, Number.isFinite(c) ? c : 0, results];
}
export function buildMoveList() {
  buildTimeline();                                                       // (the timeline is built again with the list: a fork / the sandbox adds steps)
  const list = $('moves');
  list.replaceChildren();
  const mv = moveNumbers(), turns = groupsOf(S.replay.steps);
  S.replay.steps.forEach((s, i) => {
    // the step that finishes an action passes the turn in its state, but it still belongs to the player who acted
    const prev = i > 0 ? S.replay.steps[i - 1].state : null;
    const named = S.replay.players.findIndex((pl) => (s.label || '').startsWith(pl.name + ' '));        // (a label that starts with a player's name is that player's)
    const actor = s.actor !== null && s.actor !== undefined ? s.actor : named >= 0 ? named            // the player the log names for this line (a Boost / Clever effect after the turn passed is still the acting player's)
      : prev && s.state.turn > prev.turn && s.state.active_player !== prev.active_player ? prev.active_player : s.state.active_player;
    const li = el('li', 'seat' + actor);
    li.style.borderLeftColor = turns[i] && turns[i].owner === null ? NEUTRAL_COLOR : seatColor(actor);      // (a neutral step, no player's: the draft, the break, the final scoring, log-filter.js `groupsOf`)
    if (FORK && !SANDBOX && !PLAY && S.forkAt && i === S.forkAt) { li.classList.add('forkline'); li.style.borderLeftColor = NEUTRAL_COLOR; }      // (the fork's first line, "Fork of table #… after move …": no player's, and a double rule above and below it marks the caesura, parkposter.css)
    li.append(el('span', 'n', mv.show[i] ? mv.first[i] : ''), stepLabelNode(labelOf(s) || '…', s), engineBadge(s.engine));
    li._step = s;
    li.style.setProperty('--i', String(i));                                         // (setting Log order = newest first: parkposter.css sorts the lines by it)
    if (mergedAway(s) || silentStep(s)) li.style.display = 'none';                   // (inside a merged run: the last step of the run is the line; a step without text has no line, pov.js `silentStep`)
    if (PLAY) li.style.cursor = 'default';                                          // (live play: a line of the log is text to read, not a place to go)
    else li.onclick = () => {                                                            // (a click that ends a text selection inside this line is the end of a drag to copy, not a jump: the jump redraws the list and the search marks, which would drop the selection)
      const sel = getSelection();
      if (sel && !sel.isCollapsed && sel.toString().trim() && (li.contains(sel.anchorNode) || li.contains(sel.focusNode))) return;
      go(i);
    };
    list.append(li);
  });
}
