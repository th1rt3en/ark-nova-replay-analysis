import test from 'node:test';
import assert from 'node:assert/strict';
import { sameDecision } from '../web/js/live-choice.js';

const keep = (seat, cards) => ({ player: seat, kind: 'initial_discard', args: { cards } });
const st = (hand0, hand1, display = ['A1', 'A2']) => ({ display, players: [{ hand: hand0, endgame_hand: ['F1'] }, { hand: hand1, endgame_hand: ['F2'] }] });
const both = [keep(0, ['a', 'b']), keep(0, ['a', 'c']), keep(1, ['x', 'y'])];
test('the other player confirms the initial discard: the viewer keeps the choice', () => {
  const after = [keep(0, ['a', 'c']), keep(0, ['a', 'b'])];                              // (the same moves of seat 0, in another order; seat 1 has none left)
  assert.equal(sameDecision(0, both, after, st(['a', 'b', 'c'], ['x', 'y']), st(['a', 'b', 'c'], ['y'])), true);
});
test('the viewer was not choosing, or watches: no choice to keep', () => {
  assert.equal(sameDecision(0, [keep(1, ['x'])], [keep(0, ['a'])], st(['a'], []), st(['a'], [])), false);
  assert.equal(sameDecision(null, both, both, st(['a'], []), st(['a'], [])), false);
});
test('other moves, another hand, another endgame hand or display: the choice goes', () => {
  const s0 = st(['a', 'b', 'c'], ['x']);
  assert.equal(sameDecision(0, both, [keep(0, ['a', 'b'])], s0, s0), false);
  assert.equal(sameDecision(0, both, both, s0, st(['a', 'b'], ['x'])), false);
  assert.equal(sameDecision(0, both, both, s0, { ...st(['a', 'b', 'c'], ['x']), players: [{ hand: ['a', 'b', 'c'], endgame_hand: ['F9'] }, { hand: ['x'] }] }), false);
  assert.equal(sameDecision(0, both, both, s0, st(['a', 'b', 'c'], ['x'], ['A1', 'A3'])), false);
});
