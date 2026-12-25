// [module] The moves that count of a live game, for the graphs of its results screen (results.js `graphSteps`). Pure: tests/live-history.test.mjs.
// The live page keeps every step it was sent: an Undo / Restart is a step of its own and the moves it took back stay before it, and the moves before the page was opened are text only
// (`log_only`: they carry the board of the moment the page was opened). The saved replay of the game has neither (replay/from_record.py `effective_steps`), but it is there only a moment
// after the end: until then the graphs read this list.
import { REWIND } from './card-motion-plan.js';

const board = (st) => JSON.stringify([st.players, st.display, st.projects_in_play, st.current_action, st.break_position, st.main_deck_size, st.prompt && [st.prompt.kind, st.prompt.player]]);
const near = (a, b) => (a.players || []).every((p, i) => { const q = b.players[i]; return q && p.money === q.money && p.score === q.score && (p.buildings || []).length === (q.buildings || []).length && (p.hand || []).length === (q.hand || []).length; });
export function effectiveSteps(steps) {
  const out = [], ends = [];                                                  // (`ends`: how long `out` was after each move that counts: a move can have several steps, one per line)
  for (let i = 0; i < steps.length;) {
    let j = i + 1;
    while (j < steps.length && steps[j].subNext) j++;
    const move = steps.slice(i, j).filter((s) => !s.log_only && s.state && s.state.players);
    i = j;
    if (!move.length) continue;
    if (!move.some((s) => REWIND.test(s.label || ''))) { out.push(...move); ends.push(out.length); continue; }
    // the position it went back to: the newest move of this turn that left the same board
    const back = move[move.length - 1], want = board(back.state);
    let k = ends.length - 1;
    while (k >= 0) { const st = out[ends[k] - 1].state; if (st.turn !== back.state.turn) { k = -1; break; } if (near(st, back.state) && board(st) === want) break; k--; }
    if (k >= 0) { out.length = ends[k]; ends.length = k + 1; }
    else { out.push({ ...back, label: '' }); ends.push(out.length); }          // (it went back to before the page was opened: only the board counts)
  }
  return out;
}
