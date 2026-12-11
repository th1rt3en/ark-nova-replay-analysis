// [module] Loads the game to show: a replay from the API, an uploaded log (IndexedDB LogStore), a fork start state or the sandbox game from sessionStorage.
import { FORK, MINIGAME, PLAY, S, SANDBOX, params, table } from './state.js';
import { playLoad } from './play.js';
import { SEED_RE, restoreFork } from './forksave.js';


// ---- fork seeds -------------------------------------------------------------------------------------------------
// A fork's seed is shown as a 3-digit number that counts up per table in this browser: #000 is the replay's own order (the server's seed 1, replay/fork.py DEFAULT_SEED),
// #001 the first fork, #002 the next… The address carries it after the fork point (`seed=126.2-003`, forksave.js); the API gets the server's seed, which is the number + 1. A counter
// that is not a number up to 999999 (an old link with a long random seed) gets the next number.
const seedKey = () => 'arkForkSeed:' + table + (params.get('fork') ? ':' + params.get('fork') : '');
function lastForkSeed() { try { return parseInt(localStorage.getItem(seedKey()), 10) || 0; } catch (e) { return 0; } }
function keepForkSeed(n) { try { localStorage.setItem(seedKey(), String(n)); } catch (e) { /* (no storage: the count starts again at #001) */ } }
export function nextForkSeed() { const n = lastForkSeed() + 1; keepForkSeed(n); return n; }                   // (the number as shown: 1 = #001)
export function noteForkSeed(n) { n = Number(n); if (n >= 1 && n < 1e6 && n > lastForkSeed()) keepForkSeed(n); }      // (a fork opened from a link: the next new seed comes after it)


// ---- loading --------------------------------------------------------------------------------------------------
export async function fetchReplay() {
  if (PLAY) return playLoad();
  if (MINIGAME) return window.MINIGAME_REPLAY;                             // the puzzle page loaded the redacted position before it started the viewer
  const url = '/api/tables/' + encodeURIComponent(table) + '/replay';
  let res;
  if (SANDBOX) {                                                           // the game the lobby started
    const raw = sessionStorage.getItem('sandboxGame');
    if (!raw) { location.replace('/reconstruction'); return null; }
    const game = JSON.parse(raw);
    game.steps.forEach((st, i) => { st.index = i; });
    return game;
  }
  if (!FORK && params.get('fork')) {                                       // an exported fork (observation-tower.html?table=<original table>&fork=<number>): a replay made from the engine's record, with its own statistics
    const body = await readReplay(await fetch(url.replace(/\/replay$/, '/forks/' + encodeURIComponent(params.get('fork')) + '/replay')));
    S.postStats = body.post_stats || null;
    return body;
  }
  const server = params.get('source') === 'upload' ? await keptOnServer() : { kept: false, complete: false };       // (what the server keeps of this table: nothing to send when it has the log, and nothing at all when it has the data too)
  if (FORK) {
    const m = SEED_RE.exec(params.get('seed') || '');                       // (`seed=126.2-006`: the fork point and the seed counter, forksave.js; an old link: `step=` and a plain number)
    const move = m ? m[1] : null;
    let shown = m ? m[2] : params.get('seed');                               // (the counter; a link without one takes the next of the table: 001, 002…)
    if (!/^\d+$/.test(shown || '') || Number(shown) > 999999) shown = String(nextForkSeed());       // (no seed, or a long random one of an old link: the next number instead)
    noteForkSeed(shown);
    const seed = String(Number(shown) + 1);                                  // (the server's seed: #000 is its seed 1, the replay's order)
    let log, kept = false, index = null, base_projects = null, maps = null;              // a table without a collected log (opened with the extension): the log and the table info are in this browser, the server builds the fork from them
    if (params.get('source') === 'upload') {
      kept = server.kept && !server.complete;                                // (a table whose log and data the server keeps opens like a logged one: nothing is sent)
      if (!server.complete) {
        if (!kept) log = await LogStore.get(table);
        if (!kept && !log) { location.replace('/submit.html?table=' + encodeURIComponent(table)); return null; }
        const info = await LogStore.get('index:' + table);
        index = info ? JSON.parse(info) : null;
        const projects = await LogStore.get('baseprojects:' + table);
        base_projects = projects ? JSON.parse(projects) : null;
        const seen = await LogStore.get('maps:' + table);
        maps = seen ? JSON.parse(seen) : null;
      }
    }
    S.forkSource = { kept: kept || undefined, log: kept ? undefined : log, index, base_projects, maps };          // (what the export needs to read the game up to the fork point again: nothing when the server has the log)
    const forkPost = async (withLog) => fetch(url.replace(/\/replay$/, '/fork'), { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                                                  body: await packed(JSON.stringify({ ...(move ? { move } : { step: parseInt(params.get('step'), 10) }), seed: seed ? parseInt(seed, 10) : undefined, fork_id: params.get('fork') ? parseInt(params.get('fork'), 10) : undefined, log: withLog ? log : undefined, kept: !withLog && kept, index, base_projects, maps })) });
    res = await forkPost(!kept);
    if (kept && res.status === 409) {                                        // (the kept copy is gone: send the log)
      log = await LogStore.get(table);
      if (!log) { location.replace('/submit.html?table=' + encodeURIComponent(table)); return null; }
      res = await forkPost(true);
    }
  } else if (params.get('source') === 'upload' && !server.complete) {       // (a complete kept table is fetched below like a logged one: the server has its log and its data, and caches the replay)
    let kept = server.kept;                                 // (the log is already in GCS: nothing to send)
    let text = kept ? null : await LogStore.get(table);
    if (!kept && !text) { location.replace('/submit.html?table=' + encodeURIComponent(table)); return null; }
    const info = await LogStore.get('index:' + table);                       // the table info of the extension (optional): the Elo of the players
    const projects = await LogStore.get('baseprojects:' + table);            // the base projects the extension read off BGA's replay (optional)
    const seenMaps = await LogStore.get('maps:' + table);                    // the maps of the players, read there when the table info masks them (optional)
    const send = async (extra) => fetch('/api/tables/' + encodeURIComponent(table) + '/upload', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                                                                body: await packed('{"log":' + (kept ? 'null,"kept":true' : text) + ',"index":' + (info || 'null') + ',"base_projects":' + (projects || 'null') + ',"maps":' + (seenMaps || 'null')  + extra + '}') });
    const post = async (extra) => {
      const r = await send(extra);
      if (!(kept && r.status === 409)) return r;                             // (the kept copy is gone: send the log as usual)
      kept = false;
      text = await LogStore.get(table);
      if (!text) { location.replace('/submit.html?table=' + encodeURIComponent(table)); return r; }
      return send(extra);
    };
    fullFetch = () => post('');
    res = await post(',"quick":true');                                       // (the draft and the starting hand first: the engine's replay of the whole game takes a while)
  } else {
    fullFetch = () => fetch(url);
    res = await fetch(url, { headers: { 'X-Quick': '1' } });                 // (a replay the browser or the server has comes back whole; else the draft and the starting hand only)
  }
  const body = await readReplay(res);
  if (FORK) {
    S.forkInfo = body.fork;
    const history = Array.isArray(body.history) && !SANDBOX && !PLAY ? body.history : [];          // the game up to the fork point: its steps come first, read-only, and the fork's own steps go on with the same numbering
    S.forkAt = history.length;
    if (!SANDBOX && !PLAY) S.autoHold = S.forkAt;                           // (the fork opens on the position of its address: a lone forced effect there waits for its own click instead of playing by itself, action-bar.js `tickSole` / `isAutoBonus`)
    body.steps = [...history, ...body.steps];
    const kept = await restoreFork(body.fork.move, body.fork.seed - 1, body.steps[S.forkAt]);          // (the moves of this fork made in this tab before a reload: forksave.js)
    if (kept) { body.steps = [...history, ...kept]; S.forkRestored = true; }
    body.steps.forEach((st, i) => { st.index = i; });
    delete body.history;
  }
  return body;
}

// Whether the server already keeps this table's log (GCS): then the page does not upload it. Any trouble counts as "no": the log is sent as before.
async function keptOnServer() {
  try {
    const res = await fetch('/api/tables/' + encodeURIComponent(table) + '/kept', { cache: 'no-store' });
    const body = res.ok ? await res.json() : {};
    return { kept: body.kept === true, complete: body.complete === true };
  } catch (e) { return { kept: false, complete: false }; }
}

let fullFetch = null;
async function readReplay(res) {
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.message || 'the replay could not be loaded');
  return body;
}
// The whole replay, for a first answer that has `partial: true` (the viewer swaps it in when it arrives).
export async function fetchFullReplay() {
  return readReplay(await fullFetch());
}

// A log is some 10 MB of text and 30 times smaller gzipped: the upload of a slow connection took longer than anything else (the server unpacks a body that starts with the gzip bytes).
export async function packed(text) {
  if (typeof CompressionStream === 'undefined') return text;
  try { return await new Response(new Blob([text]).stream().pipeThrough(new CompressionStream('gzip'))).blob(); } catch (e) { return text; }
}
