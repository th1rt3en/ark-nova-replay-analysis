// The warning under the move bar once a player has triggered the end of the game (100 points): who triggered it and who still has a last turn.
// Every viewer (replay, fork, sandbox, live play) shows it from the step's state (`end_triggered_by`, `final_turns`) until the game is over.
import { MINIGAME } from './state.js';
import { $, el, seatName } from './util.js';

const has = (who) => (who === 'You' ? 'have' : 'has');

export function endWarning(st) {
  const pill = document.querySelector('.movepill');
  if (!pill) return;
  let box = $('endwarn');
  if (!box) { box = el('div', 'endwarn'); box.id = 'endwarn'; box.setAttribute('role', 'status'); pill.append(box); }
  const t = st ? st.end_triggered_by : null;
  const show = !MINIGAME && t !== null && t !== undefined && st.phase !== 'over';
  box.hidden = !show;
  if (!show) return;
  const who = seatName(t), left = (st.final_turns || []).filter((s) => s !== null && s !== undefined);
  let text = who + ' ' + has(who) + ' triggered the end of the game';
  if (st.phase === 'scoring') text += ': final scoring';          // (the last turns are over; a replay's log-built state may still list a seat in `final_turns` here)
  else if (left.length === 1) { const y = seatName(left[0]); text += ': ' + y + ' ' + has(y) + ' one last turn'; }
  else if (left.length > 1) text += ': everyone gets one last turn, ' + seatName(left[0]) + ' first';          // (triggered in a break: the player after the break starts)
  if (box.textContent !== text) box.replaceChildren(el('span', 'endwarnicon', '!'), el('span', '', text));
}
