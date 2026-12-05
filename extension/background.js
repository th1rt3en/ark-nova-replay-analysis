// Background script. The page scripts cannot open an unfocused tab, close one, or open a tab without a click (a popup blocker stops it), so they ask for it here:
//   'open-helper'  BGA's replay page of a player in a new background tab (it collects the base projects; the tab is ours to close)
//   'open-import'  the replay tool's import page in a new tab (importer.js, running there, hands it the stored log)
//   'board-read'   the helper tab has read the base projects: close it
//   'table-read'   the helper tab (BGA's table page, opened for the table info) has seen the table info: close it
const api = typeof browser !== 'undefined' ? browser : chrome;
const area = () => api.storage.session || api.storage.local;       // (the tabs of an earlier browser session are gone: session storage where there is one)
const KEY = 'ark:helperTabs';

async function helpers() {
  try { return (await area().get(KEY))[KEY] || []; } catch (e) { return []; }
}
// Every change of the list goes through one queue: two helpers opened at once (the table page and a replay page) must not read the same old list and each write
// it back without the other one.
let queue = Promise.resolve();
function changeHelpers(fn) {
  const run = queue.then(async () => {
    const list = await helpers();
    const next = fn(list);
    if (next) { try { await area().set({ [KEY]: next }); } catch (e) { /* the tab then stays open: harmless */ } }
    return list;
  });
  queue = run.catch(() => {});
  return run;
}
const early = new Set();             // tabs that said they were done before their id was recorded (a very fast page): closed as soon as it is

api.runtime.onMessage.addListener((msg, sender) => {
  if (!msg || typeof msg.type !== 'string') return;
  const from = sender && sender.tab ? sender.tab.id : undefined;
  if (msg.type === 'open-helper' && typeof msg.url === 'string' && /^https:\/\/boardgamearena\.com\//.test(msg.url)) {
    api.tabs.create({ url: msg.url, active: false, ...(from !== undefined ? { openerTabId: from } : {}) }).then(async (tab) => {
      if (early.delete(tab.id)) { api.tabs.remove(tab.id).catch(() => {}); return; }
      await changeHelpers((list) => [...list, tab.id]);
    }).catch(() => {});
  } else if (msg.type === 'open-import' && typeof msg.url === 'string') {
    api.tabs.create({ url: msg.url, active: true }).catch(() => {});
  } else if ((msg.type === 'board-read' || msg.type === 'table-read') && from !== undefined) {
    changeHelpers((list) => (list.includes(from) ? list.filter((id) => id !== from) : null)).then((before) => {
      if (before.includes(from)) api.tabs.remove(from).catch(() => {});
      else if (sender.tab.openerTabId !== undefined) { early.add(from); setTimeout(() => early.delete(from), 30000); }      // (opened by a page and not recorded yet: maybe ours, still being recorded)
    });
  }
});
// a helper closed by hand is forgotten
try { api.tabs.onRemoved.addListener((tabId) => { early.delete(tabId); changeHelpers((list) => (list.includes(tabId) ? list.filter((id) => id !== tabId) : null)); }); } catch (e) { /* no tab events */ }
