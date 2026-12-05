// Runs on the replay tool's import page (import.html) when the extension opened it without a click (?ark=auto, after the base projects were collected):
// there is no opener to answer, so the stored log, table info and base projects are handed to the page here, in the message the page expects from the extension.
(() => {
  const api = typeof browser !== 'undefined' ? browser : chrome;
  const params = new URLSearchParams(location.search), table = params.get('table');
  if (!/^\d+$/.test(table || '') || params.get('ark') !== 'auto') return;
  (async () => {
    const k = (kind) => `ark:${kind}:${table}`;
    const got = await api.storage.local.get([k('log'), k('index'), k('bp'), k('maps')]);
    const log = got[k('log')], index = got[k('index')], bp = got[k('bp')], seen = got[k('maps')];
    if (!log || (index && String(index.data.id) !== table) || String(log.table) !== table) { console.debug('[ark-nova] nothing stored for table', table); return; }
    const projects = bp && Array.isArray(bp.projects) ? bp.projects : null;
    const maps = seen && seen.maps && typeof seen.maps === 'object' ? seen.maps : null;           // (the maps of the players, read off BGA's replay when the table info masks them)
    const send = () => window.postMessage({ type: 'ark-nova-log', table, log: log.text, index: index ? index.data : null, base_projects: projects, maps }, location.origin);
    // A handshake: the page says when it listens (ark-nova-import-ready) and when it has the log (ark-nova-log-ack); until the acknowledgement the log is sent
    // again every half second for 20 s (the page ignores the copies), so a page whose script loads late still gets it.
    let acked = false, tries = 0;
    window.addEventListener('message', (e) => {
      if (e.source !== window || e.origin !== location.origin || !e.data || e.data.table !== table) return;
      if (e.data.type === 'ark-nova-log-ack') acked = true;
      else if (e.data.type === 'ark-nova-import-ready' && !acked) send();
    });
    console.debug('[ark-nova] handing the log of table', table, 'to the page');
    send();
    const timer = setInterval(() => {
      if (acked || ++tries > 40) { clearInterval(timer); if (!acked) console.debug('[ark-nova] the page did not take the log of table', table); return; }
      send();
    }, 500);
  })().catch(() => {});
})();
