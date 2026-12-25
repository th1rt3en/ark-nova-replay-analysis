// [module] The move bar steps through what a move did before the next prompt (fork, sandbox, live play), like BGA's notifications: every line of the new steps' labels
// ("advances the break token 4 spaces", "gains 4 money", "places action card …") is shown for 1 s at 1x animation speed (S.animationSpeed, Settings), then the bar is the
// prompt again. Animations = None skips it. The line is an element of its own (#passline in .movepill, styled like the replay's step text); the bar under it is drawn
// as usual and comes back when the last line is done. Stepping away from the step ends it at the next line. Chosen from the mock "Fork Bar Step-Through" (owner, 2026-12-01).
import { S } from './state.js';
import { el } from './util.js';
import { labelNode } from './log-labels.js';
import { shortDraw, stepText } from './frames.js';
import { goFree } from './playback.js';
import { cardAnimationsBusy } from './card-motion.js';

const BASE_MS = 1000;                                                        // one line at 1x
let run = null;
const enders = [];                                                           // (called when the last line is done, before the bar is painted again: action-bar.js `soleNow`)
export const onPassEnd = (fn) => { enders.push(fn); };

export const passBusy = () => !!run;
export function stopPass() {
  if (!run) return;
  clearTimeout(run.timer); run = null;
  document.body.classList.remove('barpass');
}
// the lines of the steps from..to (the steps a move just added), shown one after the other while the page stays on step `to`
export function passSteps(from, to) {
  stopPass();
  if (S.animations === 'none') { const b = document.getElementById('passline'); if (b) b.replaceChildren(); return; }          // (no stale line while a move plays by itself: action-bar.js `autoplay`)
  const lines = [];
  for (let i = Math.max(0, from); i <= to; i++) {
    const t = stepText(i);
    if (typeof t === 'string') for (const l of t.split('\n')) if (l.trim()) lines.push([l, S.replay.steps[i], i]);
  }
  const pill = document.querySelector('.movepill');
  if (!lines.length || !pill) return;
  let box = document.getElementById('passline');
  if (!box) { box = el('div', 'current passline'); box.id = 'passline'; box.setAttribute('aria-live', 'polite'); pill.append(box); }
  run = { k: 0, timer: 0, at: S.step };
  const next = () => {
    if (!run) return;
    if (S.step !== run.at) { stopPass(); return; }                         // (the viewer went elsewhere)
    if (run.k >= lines.length) { const end = run.at !== to; stopPass(); if (end) goFree(to, 0, true); for (const f of enders) f(); return; }
    const [l, s, i] = lines[run.k++];
    if (i !== S.step) { goFree(i, 0, true); run.at = S.step; }                   // (a move's sub-steps: the board walks with its lines, fork.js `expandSubSteps`; a line inside a merged run leads to the end of the run, playback.js `go`: that is where the bar is, not "the viewer went elsewhere")
    box.replaceChildren(labelNode(shortDraw(l), s));
    document.body.classList.add('barpass');
    const t0 = performance.now(), hold = BASE_MS / Math.max(.1, Number(S.animationSpeed) || 1);
    const rest = () => {                                                    // (a line of cards on their way, the starting hands or a targeted draw such as Lagoon's person sponsor: the next line waits until they have landed, 20 s at most, as playback.js `personChain`)
      if (!run) return;
      if (run.k < lines.length && performance.now() - t0 < 20000 && cardAnimationsBusy()) { run.timer = setTimeout(rest, 80); return; }
      next();
    };
    run.timer = setTimeout(rest, hold);
  };
  next();
}
