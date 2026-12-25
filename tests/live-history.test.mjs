// Run with: node --test tests/live-history.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { effectiveSteps } from '../web/js/live-history.js';
const st = (money, turn = 1, x = {}) => ({ turn, display: ['A1'], players: [{ money, score: 0, hand: [], buildings: [] }, { money: 25, score: 0, hand: [], buildings: [] }], ...x });
const step = (label, state, x = {}) => ({ label, state, ...x });
const labels = (steps) => effectiveSteps(steps).map((s) => s.label);
test('a game without an Undo stays as it is', () => {
  const g = [step('start', st(25)), step('a', st(24)), step('b', st(23, 2))];
  assert.deepEqual(effectiveSteps(g), g);
});
test('an Undo takes the last move away, all its lines too', () => {
  assert.deepEqual(labels([step('start', st(25)), step('a', st(24)), step('b', st(20)), step('b, second line', st(19), { subNext: true }), step('Ann took back the last step', st(24)), step('c', st(22))]), ['start', 'a', 'c']);
});
test('Restart takes the whole turn away, two Undos in a row two moves', () => {
  assert.deepEqual(labels([step('start', st(25)), step('a', st(24)), step('b', st(20)), step('Ann restarted the turn', st(25)), step('c', st(22))]), ['start', 'c']);
  assert.deepEqual(labels([step('start', st(25)), step('a', st(24)), step('b', st(20)), step('Ann took back the last step', st(24)), step('Ann took back the last step', st(25)), step('c', st(22))]), ['start', 'c']);
});
test('the refill of an Undo on a line of its own', () => {
  assert.deepEqual(labels([step('start', st(25)), step('a', st(24, 1, { display: ['A2'] })), step('Ann took back the last step', st(24, 1, { display: ['A2'] })), step('The display is replenished with Lion', st(25), { subNext: true }), step('c', st(22))]), ['start', 'c']);
});
test('text from before the page was opened has no board; an Undo to before it leaves only its board', () => {
  assert.deepEqual(labels([step('old', st(20), { log_only: true }), step('now', st(20)), step('a', st(18))]), ['now', 'a']);
  assert.deepEqual(labels([step('now', st(20)), step('Ann restarted the turn', st(25)), step('a', st(18))]), ['now', '', 'a']);
});
