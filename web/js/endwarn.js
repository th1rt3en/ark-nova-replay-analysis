// The title "Last turn" across the table for one second when a player has triggered the end of the game (100 points), with the emu running to the finish line (owner 2026-12-24; the pill under
// the move bar before it is gone). All viewers: live play once at the trigger, also when the page is opened during the last turn; replay, fork and sandbox when the player steps forward over
// that moment (the step "End of game triggered: ..."), not when they jump there. The mini games have none. Styles: parkposter.css "The title Last turn".
import { MINIGAME, PLAY, S, SANDBOX } from './state.js';
import { el, seatName, seatRawColor } from './util.js';

const SHOW_MS = 1000, EMU = '/assets/emu_finish.svg?v=1';
const isSet = (x) => x !== null && x !== undefined;
let steps = null, count = 0, at = -1, last = null;                                // (the steps the moment was looked for in, how many, its index, the step on show before)
let box = null, timer = 0;

if (!MINIGAME) setTimeout(() => { new Image().src = EMU; }, 3000);                 // (ready when it is needed: the title is there for a second only)

/** The step the end is triggered on (-1: not yet, or nobody has a last turn after it). BGA's log names it before the state of a replay has it. */
function moment() {
  const list = S.replay.steps;
  if (list === steps && list.length === count) return at;
  steps = list; count = list.length;
  const k = list.findIndex((s) => isSet(s.state.end_triggered_by));
  const st = k < 0 ? null : list[k].state, left = st ? (st.final_turns || []).filter(isSet) : [];
  if (!st || st.phase === 'over' || st.phase === 'scoring' || !left.length || (SANDBOX && !left.includes(0))) return (at = -1);          // (the sandbox: the empty seat's last turn is none)
  for (at = k; at > 0 && k - at < 12 && !/^End of game triggered/m.test(list[at].label || ''); at--);
  if (!/^End of game triggered/m.test(list[at].label || '')) at = k;
  return at;
}

function run() {
  clearTimeout(timer);
  box.classList.remove('on');
  if (document.hidden) return;                                                    // (another tab is on show: it runs when the player is back)
  box.getBoundingClientRect();
  box.classList.add('on');
  timer = setTimeout(() => { timer = 0; box.classList.remove('on'); box.dataset.wait = ''; }, SHOW_MS);
}

function show(seat) {
  if (!box) {
    box = el('div', 'lastturn');
    box.setAttribute('role', 'status');
    document.body.append(box);
    document.addEventListener('visibilitychange', () => { if (!document.hidden && box.dataset.wait) run(); });
  }
  const dot = el('i', 'ltdot'), line = el('small', ''), text = el('div', 'lttext'), emu = el('img', 'ltemu');
  dot.style.background = seatRawColor(seat);
  line.append(dot, seatName(seat) + ' triggered the end of the game');
  text.append(el('b', '', 'Last turn'), line);
  emu.src = EMU; emu.alt = '';
  box.replaceChildren(el('span', 'ltline'), text, emu);
  box.dataset.wait = '1';
  run();
}

/** Called by main.js for every step that is drawn. */
export function endWarning() {
  if (MINIGAME || !S.replay) return;
  const from = last, n = S.step, k = moment(), grew = !!from && S.replay.steps.length > from.count;
  last = { step: n, count: S.replay.steps.length, k };
  if (k < 0 || n < k || S.replay.steps[n].state.phase === 'over') return;
  const now = PLAY ? !from || from.k < 0 : !!from && from.step < k && (n - from.step <= 2 || (grew && n === S.replay.steps.length - 1));          // (a move of a fork can add several steps at once)
  if (!now) return;
  const open = PLAY && !from ? S.replay.steps[n].state.final_turns || [] : [0];
  if (!open.length) return;                                                       // (a live page opened when the last turn is already over)
  show(S.replay.steps.find((s) => isSet(s.state.end_triggered_by)).state.end_triggered_by);
}
