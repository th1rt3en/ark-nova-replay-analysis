// [module] A fork's address and its moves in the tab's storage. The address is as short as it can be: `/fork.html?table=953775603&seed=126.2-006`, plus `pov=1` /
// `orient=` only when they differ from the default (player 1's eye, the eye's zoo below), `fork=` for a fork of an exported fork and `source=upload` for a log kept in this
// browser. The seed is the fork point and the seed counter: `126.2` is the move as the fork page numbers it (every step shown: `moveAddress`, the server's
// `replay/fork.py move_addresses`, which finds the step from it), `006` the table's counter of seeds in this browser (load.js `nextForkSeed`; the deck order comes from it,
// the server's seed is the counter + 1; `000` is the game's own order). The `#186` after it is the move on show (main.js `render`). The fork's own steps are kept in
// sessionStorage (this tab only, they survive F5): one gzipped entry per step, written after every move (`saveFork`, fork.js `commitSteps`) and read back by `restoreFork`
// (load.js) when the fork with the same table, seed, fork and source opens again in the tab. A full storage keeps the steps that fit and says so once.
import { FORK, PLAY, S, SANDBOX, params, table } from './state.js';

export const seedText = (move, n) => move + '-' + String(n).padStart(3, '0');           // ('126.2-006': the seed as the Fork pop-up and the address show it)
export const SEED_RE = /^(\d+(?:\.\d+)?)-(\d+)$/;

// the address of every step as the fork page numbers it (playback.js `computeMoveNumbers` + `moveHash` with every step shown, whatever eye the replay has: replay/fork.py `move_addresses`)
let addrCache = null;
export function moveAddress(i) {
  const steps = S.replay.steps;
  if (!addrCache || addrCache.steps !== steps || addrCache.n !== steps.length) {
    const out = []; let top = -1, prev = null, sub = 0;
    for (const s of steps) {
      const has = s.move_id !== null && s.move_id !== undefined;
      const hi = has ? Number(s.move_id) : s.subNext ? Math.max(top, 0) : top + 1;          // (a later line of the same fork move shares its number: fork.js `expandSubSteps`)
      const lo = has && s.move_from !== null && s.move_from !== undefined ? Number(s.move_from) : hi;
      const n = lo > top ? lo : hi;
      top = Math.max(top, hi); sub = n === prev ? sub + 1 : 0; prev = n;
      out.push(String(n) + (sub ? '.' + sub : ''));
    }
    addrCache = { steps, n: steps.length, out };
  }
  return addrCache.out[i];
}

export function forkLink({ move, seed, pov = 0, orient = pov, fork = null, source = null }) {
  const q = new URLSearchParams({ table: String(table), seed: seedText(move, seed) });
  if (pov === 1) q.set('pov', '1');                                         // (the fork's default: player 1's eye; the zoo of the eye's player below)
  if (orient !== (pov === null ? 0 : pov)) q.set('orient', String(orient));
  if (fork) q.set('fork', String(fork));
  if (source === 'upload') q.set('source', 'upload');
  return '/fork.html?' + q.toString();
}

const on = () => FORK && !SANDBOX && !PLAY;
const keyOf = (move, seedNo) => ['fork', table, seedText(move, seedNo), params.get('fork') || '', params.get('source') === 'upload' ? 'upload' : ''].join(':');
const store = () => { try { return window.sessionStorage; } catch (e) { return null; } };

async function pack(obj) {
  const gz = await new Response(new Blob([JSON.stringify(obj)]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer();
  let bin = ''; const u = new Uint8Array(gz);
  for (let i = 0; i < u.length; i += 0x8000) bin += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
  return btoa(bin);
}
async function unpack(text) {
  const bin = atob(text), u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return JSON.parse(await new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).text());
}

// the fork's own steps kept in this tab (null: none, or they do not start from the same position: another engine after a deploy)
export async function restoreFork(move, seedNo, first) {
  const ss = store(); if (!on() || !ss) return null;
  const key = keyOf(move, seedNo);
  try {
    const n = parseInt(ss.getItem(key), 10) || 0;
    if (!n) return null;
    const steps = [];
    for (let i = 0; i < n; i++) { const t = ss.getItem(key + ':' + i); if (!t) break; steps.push(await unpack(t)); }
    if (!steps.length || JSON.stringify(steps[0].engine_state) !== JSON.stringify(first.engine_state)) { clearFork(move, seedNo); return null; }
    steps.forEach((st, i) => { written[i] = st; writtenGroup[i] = st.allGroup; });
    savedCount = steps.length;
    return steps;
  } catch (e) { return null; }
}

export function clearFork(move = S.forkInfo && S.forkInfo.move, seedNo = S.forkInfo && S.forkInfo.seed - 1) {
  const ss = store(); if (!ss) return;
  const key = keyOf(move, seedNo);
  try { const n = parseInt(ss.getItem(key), 10) || 0; for (let i = 0; i < Math.max(n, savedCount); i++) ss.removeItem(key + ':' + i); ss.removeItem(key); } catch (e) { /* nothing kept */ }
  written = []; writtenGroup = []; savedCount = 0;
}

let written = [], writtenGroup = [], savedCount = 0, chain = Promise.resolve(), warned = false;
// (writtenGroup: the Undo run mark a step had when it was written; a mark added later to a step already written, action-bar.js `markAutoRun`, writes it again: owner 2026-12-17, F5)
// after every move: the steps that changed are written again, the ones a move after going back replaced are removed
export function saveFork() {
  if (!on() || !S.forkInfo) return;
  const steps = S.replay.steps.slice(S.forkAt);
  chain = chain.then(async () => {
    const ss = store(); if (!ss) return;
    const key = keyOf(S.forkInfo.move, S.forkInfo.seed - 1);
    let kept = 0;
    for (let i = 0; i < steps.length; i++) {
      if (written[i] !== steps[i] || writtenGroup[i] !== steps[i].allGroup) {
        const g = steps[i].allGroup;
        try { ss.setItem(key + ':' + i, await pack(steps[i])); written[i] = steps[i]; writtenGroup[i] = g; } catch (e) { full(i); break; }
      }
      kept = i + 1;
    }
    for (let i = kept; i < savedCount; i++) { try { ss.removeItem(key + ':' + i); } catch (e) { /* gone anyway */ } }
    written.length = kept; writtenGroup.length = kept; savedCount = kept;
    try { ss.setItem(key, String(kept)); } catch (e) { /* the count is small: a full storage still took the steps before */ }
  }).catch(() => {});
}

function full(i) {                                                          // the tab's storage is full: the steps up to here come back after F5, the later ones do not
  if (warned) return; warned = true;
  const box = document.createElement('div'); box.className = 'forksavefull'; box.setAttribute('role', 'status');
  box.textContent = 'This fork is too long for the tab\'s storage: after a reload it comes back up to its ' + i + '. step.';
  box.onclick = () => box.remove();
  document.body.append(box);
  setTimeout(() => box.remove(), 9000);
}
