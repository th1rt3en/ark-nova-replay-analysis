// [module] The log of a Scavenging game that the site does not have (server: live/scavenging.py `bring`). The host gets it when the game starts: both players are in the lobby, the host clicks
// Start game and a window asks to fetch the log (`logWindow`, drawn from `view.fetching`, so the other player sees that it is being fetched). Fetch log opens the review page of the game on BGA
// with `#ark-scavenging=<this site>`; the extension sends the log to import.html, which keeps it in this browser (logstore.js) and goes to the lobby. The page in front sends it and the game starts.
const LOBBY = 'scavenge.lobby';                                                   // (localStorage: {table, lobby}, the lobby import.html goes back to)
const LOOK_MS = 2000, SERVER_EVERY = 10, LATE_MS = 90000;                         // (this browser's store every 2 s, the server every 20 s; after 90 s the window says that no log has come)
const store = () => (typeof LogStore === 'undefined' ? null : LogStore);
const readStore = async (key) => { try { return (store() && await store().get(key)) || null; } catch (e) { return null; } };
const parse = (text) => { try { return text ? JSON.parse(text) : null; } catch (e) { return null; } };
export async function localLog(id) {
  const text = /^\d+$/.test(id) ? await readStore(id) : null;
  return typeof text === 'string' && text.length > 1000 ? text : null;
}
async function packed(text) {
  if (typeof CompressionStream === 'undefined') return text;
  try { return await new Response(new Blob([text]).stream().pipeThrough(new CompressionStream('gzip'))).blob(); } catch (e) { return text; }
}
export async function logBody(id) {                                               // what this browser has of a game: the log and what the extension read beside it
  const [log, index, projects, maps] = [await localLog(id), await readStore('index:' + id), await readStore('baseprojects:' + id), await readStore('maps:' + id)];
  return packed(JSON.stringify({ log: parse(log), index: parse(index), base_projects: parse(projects), maps: parse(maps) }));
}
async function send(view, body) {                                                 // false: the site has no log and none was sent
  const res = await fetch('/api/scavenging/lobbies/' + encodeURIComponent(view.id) + '/log', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body });
  const data = await res.json().catch(() => ({}));
  if (!res.ok && data.status === 'needs_log') return false;
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status, code: data.status });
  return true;
}
// Gives the lobby the log of its game when this browser or the site has it. false = neither has.
export async function bringLog(view) {
  const table = view.scavenge.table_id;
  return (await localLog(table) !== null && await send(view, await logBody(table))) || send(view, '{}');
}

// ---- the window ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
const W = { box: null, view: null, on: null, step: 'need', error: '', refused: null, away: false, timer: 0, late: 0, turn: 0, busy: false, drawn: '' };
const ICON = { user: '<circle cx="12" cy="8" r="4"/><path d="M4 21q0-8 8-8t8 8"/>', plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>' };
const EXTENSION = /Firefox/.test(navigator.userAgent) ? 'https://addons.mozilla.org/en-US/firefox/addon/ark-nova-replay-for-bga/' : 'https://chromewebstore.google.com/detail/ark-nova-replay-for-bga/opkikkehpgpfnbembflneflkpejjbocn';
const row = (icon, text, href, label) => `<li><svg viewBox="0 0 24 24" aria-hidden="true">${ICON[icon]}</svg><span>${text}</span><a href="${href}" target="_blank" rel="noopener">${label}</a></li>`;
const CHECKS = '<ul>' + row('user', 'Make sure you are logged in to BGA', 'https://boardgamearena.com/', 'Open BGA') + row('plug', 'Make sure you have our browser extension', EXTENSION, 'Get it') + '</ul>';
const say = (text, mark = '') => { const d = document.createElement('div'); d.className = 'solo'; d.innerHTML = mark; d.append(text); return d.outerHTML; };
const note = (text) => { const p = document.createElement('p'); p.className = 'say no'; p.textContent = text; return p.outerHTML; };
function body(step, view) {
  if (step === 'here') return say('The log is here. Starting the game…', '<span class="ok" aria-hidden="true">✓</span>');
  if (step === 'guest') return say(view.host + ' is fetching the log of this game from BGA.', '<span class="spin"></span>');
  if (step === 'bad') return say(W.error);                                       // (a log that cannot be used: another one would be the same)
  if (step === 'none') return `${note(W.error || 'No log has arrived from BGA.')}${CHECKS}<footer><button type="button" class="fetch" data-fetch>Try again</button></footer>`;
  return `<p class="say">The log of this game still has to be fetched from BGA.</p>${CHECKS}<footer>${step === 'wait'
    ? '<button type="button" class="fetch" disabled><span class="spin"></span>Waiting for BGA</button><button type="button" class="again" data-fetch>Open BGA again</button>'
    : '<button type="button" class="fetch" data-fetch autofocus>Fetch log</button>'}</footer>`;
}
function paint() {
  const { view, box } = W, step = !view.is_host ? (view.needs_log ? 'guest' : 'here') : view.needs_log ? W.step : 'here', key = step + W.error;
  if (key !== W.drawn) {
    W.drawn = key;
    box.dataset.step = step;
    box.innerHTML = `<header><h2 id="logtitle">Log needed<small>#${view.scavenge.table_id}</small></h2>${step === 'here' ? '' : '<button type="button" class="x" data-close aria-label="Close">×</button>'}</header>${body(step, view)}`;
  }
  if (!box.open) box.showModal();
}
function away() {                                                                 // closed by hand: the host stops fetching, the other player only does not want to see it
  if (W.box.dataset.step === 'here') return;
  if (W.view.is_host) W.on.cancel(); else W.away = true;
  W.box.close();
}
function openBga() {
  const table = W.view.scavenge.table_id;
  try { localStorage.setItem(LOBBY, JSON.stringify({ table, lobby: W.view.id })); } catch (e) { /* no storage: import.html goes to the Playground, this page still finds the log */ }
  W.step = 'wait'; W.error = ''; W.late = Date.now() + LATE_MS; paint();
  window.open('https://boardgamearena.com/gamereview?table=' + encodeURIComponent(table) + '#ark-scavenging=' + encodeURIComponent(location.origin), '_blank', 'noopener');
}
// The host's page looks for the log while the window is open, only while the tab is in front: the tab the extension opens is another page of the same lobby.
async function look() {
  clearTimeout(W.timer);
  if (!W.box || !W.box.open || !W.view.is_host || W.busy) return;
  if (!document.hidden && W.step !== 'bad') {
    const view = W.view, table = view.scavenge.table_id;
    W.busy = true;
    try {
      let here = !view.needs_log;
      const text = here ? null : await localLog(table);
      if (text && text !== W.refused) {
        W.step = 'here'; paint();
        try { here = await send(view, await logBody(table)); } catch (e) { if (e.code === 'bad_log') W.refused = text; throw e; }
      } else if (!here && ++W.turn % SERVER_EVERY === 0) here = await send(view, '{}');
      if (here) { W.step = 'here'; paint(); await W.on.start(); }
    } catch (e) {
      if (e.code === 'bad_game') { W.step = 'bad'; W.error = e.message; } else if (e.code === 'bad_log') { W.step = 'none'; W.error = e.message; } else W.step = W.late && Date.now() < W.late ? 'wait' : 'none';
      if (e.code === 'started' || e.code === 'not_host' || e.status === 404) W.on.refresh();
    }
    W.busy = false;
    if (W.step === 'wait' && Date.now() > W.late) W.step = 'none';
    if (W.box.open) paint();
  }
  W.timer = setTimeout(look, LOOK_MS);
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) look(); });

// Called at every drawing of the lobby. `on`: {cancel, start, refresh}.
export function logWindow(view, on) {
  W.view = view; W.on = on;
  if (!(view.scavenge && view.is_member && view.fetching && view.status !== 'started')) {
    W.away = false; W.step = 'need'; W.error = ''; W.late = 0; W.drawn = ''; clearTimeout(W.timer);
    if (W.box && W.box.open) W.box.close();
    return;
  }
  if (W.away && view.needs_log) return;
  if (!W.box) {
    W.box = document.createElement('dialog');
    W.box.className = 'logwin';
    W.box.setAttribute('aria-labelledby', 'logtitle');
    W.box.addEventListener('cancel', (e) => { e.preventDefault(); away(); });
    W.box.addEventListener('click', (e) => { if (e.target === W.box || e.target.closest('[data-close]')) away(); else if (e.target.closest('[data-fetch]')) openBga(); });
    document.body.append(W.box);
  }
  const opened = !W.box.open;
  paint();
  if (opened && view.is_host) look();
}
