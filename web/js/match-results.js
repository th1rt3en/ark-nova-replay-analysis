// Use the replay's statistics renderer without starting the board viewer.
window.MAP_EDITOR = true;

const game = new URLSearchParams(location.search).get('game') || '';
const message = document.querySelector('#result-message');
const root = document.querySelector('#results');

async function loadRecordedGame() {
  const replayUrl = '/api/tables/' + encodeURIComponent(game) + '/replay';
  for (let attempt = 0; attempt < 8; attempt++) {
    const response = await fetch(replayUrl, { cache: 'no-store' }).catch(() => null);
    if (response?.ok) return response.json();
    if (attempt === 0) {
      const status = await fetch('/api/games/' + encodeURIComponent(game) + '/result', { cache: 'no-store' })
        .then(response => response.ok ? response.json() : null).catch(() => null);
      if (status?.status === 'abandoned') throw new Error('This game was abandoned.');
    }
    if (attempt < 7) await new Promise(resolve => setTimeout(resolve, 750));
  }
  throw new Error('The game statistics are unavailable. If the game just ended, try again in a moment.');
}

async function start() {
  if (!/^(E\d+|p\d{10,})$/.test(game)) throw new Error('No game was specified.');
  const [replay, { S }, { resultsAvailable, resultsPanel, fitResults }, { applyIconNames }, icons, names] = await Promise.all([
    loadRecordedGame(), import('./state.js'), import('./results.js'), import('./icons.js'),
    fetch('/icons/icons.json').then(response => response.json()).catch(() => ({})),
    fetch('/icons/names.json').then(response => response.json()).catch(() => ({})),
  ]);
  if (!replay.steps?.length || replay.players?.length !== 2) throw new Error('The game statistics are unavailable.');
  S.replay = replay;
  S.step = replay.steps.length - 1;
  S.postStats = replay.post_stats || { error: true };
  if (!resultsAvailable()) throw new Error('This game has no completed result.');
  applyIconNames(names);
  S.iconNames = names;
  for (const [id, info] of Object.entries(icons)) S.iconSizes[id] = info.size;

  function draw() {
    const previous = root.contains(document.activeElement) ? document.activeElement : null;
    const label = previous?.getAttribute('aria-label') || previous?.textContent;
    root.replaceChildren(resultsPanel(draw));
    if (label) {
      const control = [...root.querySelectorAll('button')].find(button => (button.getAttribute('aria-label') || button.textContent) === label);
      control?.focus({ preventScroll: true });
    }
    requestAnimationFrame(fitResults);
  }
  document.title = 'Game results · ' + game + ' - Park Nova';
  message.hidden = true;
  root.hidden = false;
  draw();
}

start().catch(error => { message.textContent = error.message || 'The game statistics could not be loaded.'; });

// The chat of the table, the same window as the play page: it goes on after the end and is kept for good (live/chat.py). A player of a game without accounts still has the seat token.
if (/^(E\d+|p\d{10,})$/.test(game) && document.querySelector('#chatroot')) {
  Promise.all([import('./chat.js'), import('./chatwin.js')]).then(([{ mountChat }, { chatWindow }]) => {
    let token = null;
    try { token = localStorage.getItem('playToken.' + game); } catch (e) { /* private window */ }
    let chat = null;
    const onUnread = chatWindow(() => chat);
    chat = mountChat(document.querySelector('#chatroot'), { kind: 'tables', id: game, token, onUnread });
  });
}
