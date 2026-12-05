import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { applyPatch, liveLineSteps, logLines } from '../web/js/live-lines.js';

test('the patches of live/jsonpatch.py rebuild the same value', () => {
  const cases = JSON.parse(readFileSync(new URL('./fixtures/live_patch_cases.json', import.meta.url)));
  for (const c of cases) assert.deepEqual(applyPatch(c.a, c.patch), c.b);
  const a = { x: [1, 2], y: { z: 1 } };
  applyPatch(a, { '~': { y: { '~': { z: { '=': 5 } } } } });
  assert.deepEqual(a, { x: [1, 2], y: { z: 1 } });                               // (the old value is not changed)
});
test('a pushed move with lines becomes its lines, then its own step', () => {
  const main = { index: 9, label: 'Ann gains 2 money\nAnn places action card', state: { money: 7 }, actions: [{ kind: 'x' }], options: { prompt: 'p' } };
  const p = { view: { money: 7, to_act: [1] }, subs: [{ label: 'Ann gains 2 money', patch: { '~': { money: { '=': 5 } } } }], sub_label: 'Ann places action card' };
  const out = liveLineSteps(p, main);
  assert.equal(out.length, 2);
  assert.deepEqual([out[0].label, out[0].state.money, out[0].sub, out[0].subNext, out[0].actions.length, out[0].options], ['Ann gains 2 money', 5, true, false, 0, null]);
  assert.deepEqual([out[1].label, out[1].subNext, out[1].actions.length, out[1].state.money], ['Ann places action card', true, 1, 7]);
  assert.deepEqual(liveLineSteps({ view: {} }, main), [main]);
});
test('the history splits a move as it was shown live', () => {
  assert.deepEqual(logLines({ label: 'a\nb\nc', subs: 2 }), [{ label: 'a', subNext: false }, { label: 'b', subNext: true }, { label: 'c', subNext: true }]);
  assert.deepEqual(logLines({ label: 'a\nb\nGame over', subs: 1 }), [{ label: 'a', subNext: false }, { label: 'b\nGame over', subNext: true }]);
  assert.deepEqual(logLines({ label: 'a\nb' }), [{ label: 'a\nb', subNext: false }]);
});
