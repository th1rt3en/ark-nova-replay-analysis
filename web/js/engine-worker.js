// The engine in the play page (docs/live_local_moves_plan.md): Pyodide with the server's own engine code (live/bundle.py), so a move that needs nothing the page
// does not know (no draw, no hidden card, no decision of the other player) is played here at once and sent to the server afterwards (localplay.js).
// Messages: {op: 'init', bundle} -> {op: 'ready'} | {op: 'failed', error}; {op: 'predict', id, state, action, seat, names} -> {op: 'predicted', id, result} (result null:
// the move must go to the server). A classic worker (importScripts), loaded from our own site.
/* global loadPyodide */
let py = null, predict = null;

async function init(bundleUrl) {
  importScripts('/py/pyodide/pyodide.js');
  py = await loadPyodide({ indexURL: '/py/pyodide/', fullStdLib: false });
  const res = await fetch(bundleUrl);
  if (!res.ok) throw new Error('engine bundle ' + res.status);
  py.unpackArchive(await res.arrayBuffer(), 'zip', { extractDir: '/eng' });
  py.runPython([
    'import sys, json',
    "sys.path.insert(0, '/eng')",
    'from ark_nova.live import local',
    'def _predict(sd, a, seat, names):',
    '    r = local.predict(json.loads(sd), json.loads(a), int(seat), json.loads(names))',
    "    return json.dumps(r) if r is not None else ''",
  ].join('\n'));
  predict = py.globals.get('_predict');
  py.runPython('from ark_nova import data\ndata.cards_by_key(); data.maps()');          // (the card and map data the engine reads lazily: read now, the first move is fast)
}

self.onmessage = async (e) => {
  const m = e.data || {};
  if (m.op === 'init') {
    try { await init(m.bundle); self.postMessage({ op: 'ready' }); } catch (err) { self.postMessage({ op: 'failed', error: String(err) }); }
  } else if (m.op === 'predict') {
    let result = null;
    try { const out = predict ? predict(JSON.stringify(m.state), JSON.stringify(m.action), m.seat, JSON.stringify(m.names || [])) : ''; result = out ? JSON.parse(out) : null; } catch (err) { result = null; }
    self.postMessage({ op: 'predicted', id: m.id, result });
  }
};
