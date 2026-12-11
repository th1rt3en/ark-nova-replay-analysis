// The decision a free action was played from comes back after it (owner 2026-12-10). The free actions of a turn (map 11's Unstore, the Commercial Harbor sale of
// map 4, a notepad token: Marketing / Extra Shift, the T1 discard, paying for Venom) are moves of their own: every move makes a new step and a new step clears what the
// viewer had open (playback.js `go`), so the species choice of a university, an opened effect, ... closed after a sale. Now the open view is parked when a free action
// is sent (`parkChoice`, fork.js `playFork` / play.js `playLive`) and given back on the first step whose decision is the same one again (`restoreParked`, called by `go`
// after it cleared): at once after Unstore / a sale / T1 / Venom, after the token's own decisions for a token (Marketing: the sponsor, its effects; Extra Shift: the
// worker). The decision is the same when the prompt, its seat, the open effects and the association project are (`decisionKey`). The parked view is dropped when the
// viewer goes back to the step it was parked at or earlier (Undo, Restart, looking back), when the active player changes, and when another move is made, except the
// moves that resolve the token's effects. Each view checks its own moves when it is drawn and closes itself when they are gone, so a view that came back can never
// offer a move that is not legal. Selected cards are not given back: they are kept by their place in the hand, which a free action changes.
import { S } from './state.js';

// What the viewer has open or selected for a decision; also what live play keeps when the other player moves while both decide at once (play.js `pushLive`).
export const CHOICE_KEYS = ['thresholdMode', 'marketMode', 'harborMode', 'unstoreMode', 'multiplierMode', 'slot1Mode', 'assertOpen', 'bpick', 'animalsMode', 'assocSpecies', 'assocMode', 'forkMenu', 'tradeMode',
  'snapMode', 'snapCard', 'pickOpen', 'takeOpen', 'incomeMenu', 'forkSpend', 'skipMode', 't1Mode', 'animalEnc', 'placement'];
// Not given back: the views of the free actions themselves, a building being placed (the free buttons are hidden then), a menu of moves (it holds the old step's
// move objects), the X tokens (their own carry, `keepSpend`) and what belongs to a selected card.
const PARK_KEYS = CHOICE_KEYS.filter((k) => !['harborMode', 'unstoreMode', 't1Mode', 'placement', 'forkMenu', 'forkSpend', 'animalEnc', 'snapCard'].includes(k));
const FREE_KINDS = new Set(['unstore', 'harbor_sell', 'use_token', 't1_discard', 'pay_venom']);
const RESOLVING = new Set(['choose_effect', 'skip_effect', 'take_cards', 'place_building', 'play_sponsor']);          // (the moves inside a token's effect: Marketing plays a sponsor)
let parked = null;

function decisionKey(i) {
  const st = S.replay && S.replay.steps[i], o = st && st.options;
  if (!o || !o.prompt) return null;
  return JSON.stringify([o.prompt, o.seat, (o.effects || []).map((e) => [e.index, e.kind, e.source || null]), o.association ? o.association.project || null : null]);
}
const activeAt = (i) => { const st = S.replay && S.replay.steps[i]; return st && st.state ? st.state.active_player : null; };

// Before a move is sent.
export function parkChoice(action) {
  const key = decisionKey(S.step);
  if (FREE_KINDS.has(action.kind)) {
    if (key === null) { parked = null; return; }
    if (parked && parked.key !== key && S.step > parked.step && parked.replay === S.replay) return;          // (a free action inside a token's decision: the decision of before stays the one to return to)
    parked = { key, step: S.step, replay: S.replay, active: activeAt(S.step), token: action.kind === 'use_token', s: Object.fromEntries(PARK_KEYS.map((k) => [k, S[k]])) };
    return;
  }
  if (parked && (key === parked.key || !parked.token || !RESOLVING.has(action.kind))) parked = null;          // (the player moved on from the decision, or a move that is not the token's)
}

// After `go` cleared the views of the step it left.
export function restoreParked() {
  if (!parked) return;
  if (parked.replay !== S.replay || S.step <= parked.step || activeAt(S.step) !== parked.active) { parked = null; return; }
  const st = S.replay.steps[S.step];
  if (!(st.actions || []).length || decisionKey(S.step) !== parked.key) return;          // (a line of the move, or the token's own decision: not yet)
  for (const k of PARK_KEYS) S[k] = parked.s[k];
}
