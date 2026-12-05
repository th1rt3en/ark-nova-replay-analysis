// Live play: is the viewer's decision still the same after the other player's move? When both players decide at once (the initial discard, the draft, the discards of a
// break), the other player's move must not clear what the viewer has selected (play.js `pushLive`). The same moves on the same hand, endgame hand and display: the choice stays.
const canon = (acts, seat) => JSON.stringify((acts || []).filter((a) => a.player === seat).map((a) => [a.kind, a.args]).map((x) => JSON.stringify(x)).sort());
export function sameDecision(seat, beforeActs, afterActs, beforeState, afterState) {
  if (seat === null || seat === undefined) return false;                 // (a spectator decides nothing)
  if (!(beforeActs || []).some((a) => a.player === seat)) return false;  // (the viewer was not choosing)
  if (canon(beforeActs, seat) !== canon(afterActs, seat)) return false;
  const me = (st) => st && st.players && st.players[seat];
  const a = me(beforeState), b = me(afterState);
  if (!a || !b) return false;
  return JSON.stringify(a.hand || []) === JSON.stringify(b.hand || []) && JSON.stringify(a.endgame_hand || []) === JSON.stringify(b.endgame_hand || [])
    && JSON.stringify(beforeState.display || []) === JSON.stringify(afterState.display || []);
}
