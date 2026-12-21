// [module] The control box of live play (owner 2026-12-20): both clocks, the stop-the-clock button, Concede and Abandon, each with its confirm window (livewin.js).
//  - Concede: only once the opponent has `P.concedeMin` points (40); the server checks it too.
//  - Abandon: confirm, then the other player gets a window and must confirm too; only then the table is abandoned (no winner, no history entry, the table id stays).
//  - Stop the clock: both players type STOP and confirm; either can resume alone (with a confirm window); a player who waits while the other has not moved for two minutes
//    stops it alone (confirm window). The moves go on while it is stopped.
//  - A clock that runs out ends the game at once: the page of each player asks the server (`/timeout`), the server looks at the clocks.
// The server state: `P.abandon` (proposal, cooldowns), `P.stop` ({request, halted, idle_ms}) and `P.clock.halted`; pushes {type: "abandon"} and {type: "stopclock"}.
import { $, el, onColour, seatColor } from './util.js';
import { S } from './state.js';
import { closeWin, confirmWin, showWin, winBtn, winOpen, winRow } from './livewin.js';

const P = S.play;
let ctx = null;
const icon = (html) => { const w = document.createElement('span'); w.innerHTML = html; return w.firstChild; };
const ICON = {
  pause: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 3h4v14H4zM12 3h4v14h-4z"/></svg>',
  play: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 2l13 8-13 8z"/></svg>',
  flag: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 2h2v16H4zM7 3h9l-2.5 3.5L16 10H7z"/></svg>',
  ban: '<svg class="st" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M5.6 5.6l12.8 12.8"/></svg>',
};
const name = (seat) => (S.replay && S.replay.players && S.replay.players[seat] ? S.replay.players[seat].name : 'The other player');
const lastState = () => { const st = S.replay && S.replay.steps && S.replay.steps[S.replay.steps.length - 1]; return st ? st.state : null; };

export function initLive(c) {
  ctx = c;
  P.stop = P.stop || { request: null, halted: false, idle_ms: 120000, skew: 0 };
  const stop = $('stopclock'), concede = $('concede'), abandon = $('abandon');
  if (!stop || !concede || !abandon) return;
  stop.replaceChildren(icon(ICON.pause));
  concede.replaceChildren(icon(ICON.flag));
  abandon.replaceChildren(icon(ICON.ban));
  stop.onclick = onStop;
  concede.onclick = onConcede;
  abandon.onclick = onAbandon;
  updateLive();
}

// ---- what the box shows ---------------------------------------------------------------------------------------------------------------
function opponentScore() {
  const st = lastState(), p = st && st.players && st.players[1 - P.seat];
  if (!p) return 0;
  if (p.score !== undefined) return p.score;
  const a = Math.max(0, Math.min(113, p.appeal || 0)), c = p.conservation || 0;
  return a + (c <= 10 ? 2 * c - 14 : 3 * Math.min(41, c) - 24);
}
export function updateLive() {
  const row = $('livetop');
  if (!row || !S.replay || !S.replay.players) return;
  const timed = !!P.clock;
  row.hidden = !timed;
  const halted = !!(P.clock && P.clock.halted);
  row.classList.toggle('halted', halted);
  const times = row.querySelectorAll('.livetime');
  if (times.length === 2) { const first = S.orient === 1 ? 1 : 0; times[0].dataset.seat = String(first); times[1].dataset.seat = String(1 - first); }          // (the player's own clock on the left, like their map, draft side and info box: S.orient; owner 2026-12-21)
  times.forEach((n) => {
    const seat = +n.dataset.seat, col = seatColor(seat);
    n.style.setProperty('--c', col);
    n.style.setProperty('--ct', onColour(col));
  });
  const playing = P.status === 'playing', mine = P.seat !== null;
  const stop = $('stopclock'), concede = $('concede'), abandon = $('abandon');
  if (stop) {
    stop.style.visibility = mine ? '' : 'hidden';
    stop.disabled = !playing || !timed;
    stop.classList.toggle('on', halted);
    stop.replaceChildren(icon(halted ? ICON.play : ICON.pause));
  }
  if (concede) {
    concede.hidden = !mine; concede.disabled = !(playing && mine && opponentScore() >= (P.concedeMin == null ? 40 : P.concedeMin));
    concede.title = concede.disabled ? `Concede (only possible\nafter the opponent\nreaches ${P.concedeMin == null ? 40 : P.concedeMin} points)` : 'Concede';          // (owner 2026-12-20: the only tooltips of the control box)
  }
  if (abandon) { abandon.hidden = !mine; abandon.disabled = !(playing && mine) || abandonWait() > 0; abandon.title = 'Abandon'; }
}

// ---- Concede ----------------------------------------------------------------------------------------------------------------------------
async function onConcede() {
  if (P.seat === null || P.status !== 'playing') return;
  if (!(await confirmWin('concede', 'Concede the game?', 'Concede', { cls: 'soft' }))) return;
  const r = await ctx.api('/concede', {});
  if (r.ok) { if (r.body.view) ctx.pushLive(r.body); P.status = 'conceded'; ctx.render(); ctx.endCheck(); }
  else ctx.say(r.body.message || 'could not concede');
}

// ---- Abandon (by agreement) ------------------------------------------------------------------------------------------------------------
export function setAbandon(a, fromSocket) {
  if (!a) return;
  const was = P.abandon.proposal;
  P.abandon = { proposal: a.proposal || null, cooldown: a.cooldown || {}, skew: (a.now || Date.now()) - Date.now() };
  clearTimeout(P.abandonTimer);
  const wait = P.seat === null ? 0 : abandonWait();
  if (wait > 0) P.abandonTimer = setTimeout(updateLive, wait * 1000 + 300);          // (the button is enabled again when the cooldown is over)
  if (fromSocket && P.abandon.proposal && (!was || was.at !== P.abandon.proposal.at) && P.abandon.proposal.by !== P.seat && P.seat !== null) ctx.alert('Your opponent wants to abandon the game');
  abandonWindows();
  updateLive();
}
const abandonWait = () => {                                                         // seconds until this seat may propose again (0 = now)
  const until = +(P.abandon.cooldown[String(P.seat)] || 0);
  return Math.max(0, Math.ceil((until - (Date.now() + P.abandon.skew)) / 1000));
};
async function abandonCall(path, body) {
  const r = await ctx.api('/abandon' + path, body || {});
  if (r.ok && r.body.status === 'abandoned') { P.status = 'abandoned'; setAbandon({ proposal: null, cooldown: {} }); ctx.render(); ctx.endCheck(); }          // (answered yes, or both proposed: the table is closed)
  else if (r.ok && r.body.proposal !== undefined) setAbandon(r.body);
  else if (!r.ok) ctx.say(r.body.message || 'The game server did not answer (HTTP ' + r.status + '): try again in a moment.');
  return r;
}
async function onAbandon() {
  if (P.seat === null || P.status !== 'playing' || P.abandon.proposal) return;
  if (await confirmWin('abandonask', 'Abandon the game?', 'Confirm', { cls: 'go' })) await abandonCall('');
}
function abandonWindows() {
  const pr = P.abandon.proposal, live = pr && P.status === 'playing' && P.seat !== null;
  if (!live) { closeWin('abandonwait'); closeWin('abandonreply'); return; }
  if (pr.by === P.seat) {
    closeWin('abandonreply');
    if (!winOpen('abandonwait')) showWin('abandonwait', 'Waiting for ' + name(1 - P.seat) + '\u2026', [winRow(winBtn('Withdraw', 'no', () => abandonCall('/withdraw')))]);
    return;
  }
  closeWin('abandonwait');
  if (!winOpen('abandonreply')) showWin('abandonreply', name(pr.by) + ' wants to abandon the game', [winRow(
    winBtn('Confirm', 'go', () => abandonCall('/answer', { agree: true })), winBtn('Decline', 'no', () => abandonCall('/answer', { agree: false })))]);
}

// ---- the clock ---------------------------------------------------------------------------------------------------------------------------
export function setStop(s, fromSocket) {
  if (!s) return;
  const was = P.stop.request;
  P.stop = { request: s.request || null, halted: !!s.halted, idle_ms: s.idle_ms || 120000, skew: (s.now || Date.now()) - Date.now() };
  if (s.clock && ctx) ctx.setClock(s.clock);
  if (fromSocket && P.stop.request && !was && P.stop.request.by !== P.seat && P.seat !== null && ctx) ctx.alert(name(P.stop.request.by) + ' asks to stop the clock');
  stopWindow();
  updateLive();
}
function idleAvailable() {
  if (!P.clock || P.clock.halted) return false;
  const st = lastState(), toAct = st && Array.isArray(st.to_act) ? st.to_act : [];
  if (toAct.includes(P.seat) || !toAct.length) return false;
  return Date.now() + (P.clockSkew || 0) - P.clock.at >= P.stop.idle_ms;
}
async function stopCall(path) {
  const r = await ctx.api('/stopclock' + path, {});
  if (r.ok) setStop(r.body);
  else ctx.say(r.body.message || 'could not change the clock');
  return r;
}
async function onStop() {
  if (P.seat === null || P.status !== 'playing' || !P.clock) return;
  if (P.clock.halted) { if (await confirmWin('resume', 'Resume the clock?', 'Resume')) await stopCall('/resume'); return; }
  if (idleAvailable()) {
    if (await confirmWin('idlestop', 'Stop the clock?', 'Confirm', { text: name(1 - P.seat) + ' has not moved for 2 minutes' })) await stopCall('/idle');
    return;
  }
  if (P.stop.request) { stopWindow(); return; }
  await stopCall('/open');
}
// the window where both players type STOP: shown to both while a request is open, closed when the clock is stopped or the request is cancelled
function stopWindow() {
  const rq = P.stop.request;
  if (!rq || P.stop.halted || P.status !== 'playing' || P.seat === null) { closeWin('stop'); P.stopKey = null; return; }
  const key = JSON.stringify(rq.confirmed);
  if (P.stopKey === key && winOpen('stop')) return;
  P.stopKey = key;
  const mine = (rq.confirmed || [])[P.seat], theirs = (rq.confirmed || [])[1 - P.seat];
  const line = (seat, inner) => {
    const l = el('div', 'stopline'), dot = el('span', 'stopdot');
    dot.style.background = seatColor(seat);
    l.append(dot, el('b', '', name(seat)), inner);
    return l;
  };
  const tick = (ok) => el('span', 'stoptick' + (ok ? ' ok' : ''), ok ? '\u2713' : '');
  const input = el('input', 'stopinput');
  input.maxLength = 4; input.autocomplete = 'off'; input.spellcheck = false; input.placeholder = 'STOP';
  input.value = P.stopTyped || '';
  const go = winBtn('Confirm', 'go', async () => { P.stopTyped = ''; await stopCall('/confirm'); });
  const sync = () => { go.disabled = mine || input.value.toUpperCase() !== 'STOP'; };
  input.oninput = () => { input.value = input.value.toUpperCase(); P.stopTyped = input.value; sync(); };
  input.onkeydown = (e) => { if (e.key === 'Enter' && !go.disabled) go.click(); };
  const rows = el('div', 'stoprows');
  rows.dataset.stop = '1';
  rows.append(line(P.seat, el('span', 'stopcell', '')), line(1 - P.seat, el('span', 'stopcell', '')));
  rows.children[0].querySelector('.stopcell').append(...(mine ? [] : [input]), tick(mine));
  rows.children[1].querySelector('.stopcell').append(...(theirs ? [] : [el('span', 'stopwait', 'waiting')]), tick(theirs));
  showWin('stop', 'Type STOP to stop the clock', [rows, winRow(go, winBtn('Cancel', 'no', async () => { P.stopTyped = ''; await stopCall('/cancel'); }))]);
  sync();
  if (!mine) input.focus();
}

// ---- a clock that runs out: the game ends at once -------------------------------------------------------------------------------------
export function autoFlag() {
  if (!ctx || P.seat === null || P.status !== 'playing' || !P.clock || P.clock.halted || P.flagging) return;          // (!ctx: the clocks tick before initLive runs)
  for (const seat of [0, 1]) {
    if (!(P.clock.running[seat] && ctx.clockLeft(seat) <= 0)) continue;
    P.flagging = true;
    ctx.api('/timeout', {}).then((r) => { if (r.ok) { if (r.body.view) ctx.pushLive(r.body); P.status = 'conceded'; ctx.render(); ctx.endCheck(); } }).catch(() => {})
      .finally(() => setTimeout(() => { P.flagging = false; }, 3000));
    return;
  }
}
