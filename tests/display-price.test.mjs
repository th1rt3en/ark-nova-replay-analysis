import test from 'node:test';
import assert from 'node:assert/strict';

const storage = { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.window ??= { PLAY_MODE: true, localStorage: storage, sessionStorage: storage, location: { search: '', hash: '', pathname: '/play' }, addEventListener() {} };
window.PLAY_MODE = true;
globalThis.location ??= window.location;
const { S } = await import('../web/js/state.js');
const { discounted } = await import('../web/js/price.js');

const animal = (size) => ({ type: 'animal', price: 20, size, tags: ['africa'], pbox: [0, 0, 0.1, 0.1] });
const show = (mine, active, pov = null) => {
  const players = [{ tokens: [], sponsors: [] }, { tokens: [{ type: 'partner-Africa' }], sponsors: ['S229', 'S230'] }];
  Object.assign(S, { applyDiscounts: true, step: 0, pov, play: { ...(S.play || {}), seat: mine }, replay: { cards: { small: animal(1), large: animal(5) }, steps: [{ state: { active_player: active, players } }] } });
};
test('live game: the display shows the discounts of the viewer, whoever is to move', () => {
  for (const active of [0, 1]) {
    show(0, active);
    assert.equal(discounted('display', 'small'), null);
    assert.equal(discounted('display', 'large'), null);
    show(1, active);
    assert.equal(discounted('display', 'small'), 14);
    assert.equal(discounted('display', 'large'), 13);
  }
});
test('a hand keeps the prices of its owner', () => {
  show(0, 0);
  assert.equal(discounted(1, 'small'), 14);
  assert.equal(discounted(0, 'small'), null);
});
test('a spectator sees the printed prices, a caster those of the side on show', () => {
  for (const active of [0, 1]) {
    show(null, active);
    assert.equal(discounted('display', 'small'), null);
    assert.equal(discounted('display', 'large'), null);
  }
  show(null, 0, 1);
  assert.equal(discounted('display', 'small'), 14);
  show(null, 1, 0);
  assert.equal(discounted('display', 'small'), null);
});
