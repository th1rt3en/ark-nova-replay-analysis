// Live play: a move's lines one by one, each with its board (server: live/substeps.py). A pushed view carries `subs` ([{label, patch}]: the lines before the last, each
// board a patch against the move's own view in the same message) and `sub_label` (the move's own text, its last line). The page makes them steps of their own like the
// fork's (fork.js `expandSubSteps`): `sub` steps (no moves, looked at only while the new move is stepped through, bar-pass.js; live play never goes back to them),
// numbered 140, 140.1 (`subNext`). The patch format is live/jsonpatch.py's.

// live/jsonpatch.py `apply`: {"=": value} replaces, {"~": {key: patch}, "-": [keys]} changes a dict, {"[]": {index: patch}} changes a list of the same length
export function applyPatch(old, patch) {
  const copy = (v) => (v === undefined ? v : JSON.parse(JSON.stringify(v)));
  if (patch === null || patch === undefined) return copy(old);
  if ('=' in patch) return copy(patch['=']);
  if ('[]' in patch) {
    const out = copy(old);
    for (const [i, sub] of Object.entries(patch['[]'])) out[+i] = applyPatch(old[+i], sub);
    return out;
  }
  const out = copy(old);
  for (const [k, sub] of Object.entries(patch['~'] || {})) out[k] = k in old ? applyPatch(old[k], sub) : copy(sub['=']);
  for (const k of patch['-'] || []) delete out[k];
  return out;
}

// the steps of one pushed move: its lines before the last (`sub`), then the move's own step (`main`, built by the caller) with its own text; [main] when it has none
export function liveLineSteps(p, main) {
  const subs = Array.isArray(p.subs) ? p.subs : [];
  if (!subs.length || !p.view) return [main];
  const out = subs.map((x, k) => ({ ...main, label: x.label, label_pov: null, state: { ...applyPatch(p.view, x.patch), main_deck_known: 0 }, options: null, actions: [],
    sub: true, subNext: k > 0 }));
  out.push({ ...main, label: p.sub_label || main.label, subNext: true });
  return out;
}

// the history of a page opened (or reloaded) during the game: a move's log text as the steps it was shown as live: its first `subs` lines one by one (the server's count,
// live/service.py `log`), the rest (the last line, and the end of the game when it ended there) as the move's own step
export function logLines(entry) {
  const lines = String(entry.label || '').split('\n').filter((l) => l.trim());
  const n = Math.max(0, Math.min(Number(entry.subs) || 0, lines.length - 1));
  if (!n) return [{ label: entry.label, subNext: false }];
  return [...lines.slice(0, n).map((label, k) => ({ label, subNext: k > 0 })), { label: lines.slice(n).join('\n'), subNext: true }];
}
