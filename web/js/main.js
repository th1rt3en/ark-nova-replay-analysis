// [module] Entry point of observation-tower.html / fork.html / reconstruction.html: `render()` draws one step, `boot()` loads and wires everything.
import { playShoebill } from './animal-sounds.js';
import { stageBreaks } from './break-stages.js';
import { FORK, MINIGAME, PLAY, S, SANDBOX, params, table } from './state.js';
import { $, el, seatColor } from './util.js';
import { setupNoTips } from './notips.js';
import { askSpectated, needsChoice, orientParam, playerRing, povDialogOpen, povParam, povState, refreshLabels, seatOrder, silentStep } from './pov.js';
import { fetchFullReplay, fetchReplay, nextForkSeed } from './load.js';
import { applyIconNames } from './icons.js';
import { renderShared } from './shared.js';
import { actionBar, refreshBar } from './action-bar.js';
import { sidePanel } from './side-panel.js';
import { cycleDockTab, renderDock, toggleDock } from './dock.js';
import { beforeRender, afterRender } from './card-motion.js';
import { fitPlayed, renderCards, renderZoo, tabbedLayout } from './zoo.js';
import { labelNode, warmLabelIcons } from './log-labels.js';
import { recordView, startPresence } from './presence.js';
import { setupLogSearch, refreshLogSearch } from './log-search.js';
import { setupLogFilter, refreshLogFilter } from './log-filter.js';
import { fitDisplay, fitScale } from './layout.js';
import { fitSidebar, followLog, logBelow, setupSidebar } from './sidebar.js';
import { atEnd, atStart, buildMoveList, buildTimeline, go, goHome, goRound, goStart, goRoundBy, goTurnBy, moveHash, moveNumbers, roundJumps, setPlaying, stepBy, stepOfHash, stepOfMove, updateTimeline } from './playback.js';
import { applyTimeline, settingsOpen, setupSettings, toggleMute, toggleSettings } from './settings.js';
import './mutepop.js';                                                       // (the panel that shows what the M key did)
import { setupShortcuts, shortcutsOpen } from './shortcuts.js';
import { initSandbox, sbSyncMap } from './sandbox.js';
let sandboxEdit = null;                                                      // (the sandbox's board can be edited: only the sandbox loads it; it draws again once it is there)
if (SANDBOX) import('./sandbox-edit.js').then((m) => { sandboxEdit = m; if (S.replay && !$('app').hidden) render(); });
import { forkBar, initFork, startAutoPlace, initForkReplay, renderForkMoves } from './fork.js';
import { forkLink, moveAddress } from './forksave.js';
import { initPlay } from './play.js';
import { mountChat } from './chat.js';
import { chatLooks, chatWindow } from './chatwin.js';
import './thin-numbers.js';
import { previewStep } from './bpreview.js';
import { frameKind, frameState, frameText, shortDraw, syncTurnRing } from './frames.js';
import { resultsAvailable, syncResults } from './results.js';
import { initFullscreen } from './fullscreen.js';
import { setWinterEnclosures, winterBoot } from './winter.js';
import { maybeWorkerNotice } from './workernotice.js';
import { endWarning } from './endwarn.js';


// The players' boards by the layout setting (settings.js): side by side, one at a time with arrows (the seats go round in the order of the tracker), or one above the other
// (also the order of the tracker: `seatOrder()`).
function blankZoo(seat) {                                                // the zoo of a player whose map is not known to this page yet (the map choice of a live game)
  const box = el('div', 'zoo seat' + seat + ' blankzoo'), h = el('h2', ''), name = el('span', 'zootab-name', (S.replay.players[seat] || {}).name || '');
  h.style.setProperty('--pc', seatColor(seat));
  h.append(playerRing(), name);
  box.append(h, el('div', 'zooRow blankrow'));
  return box;
}
function zooBoards(st) {
  const zoos = $('zoos'), order = seatOrder(), layout = MINIGAME ? 'side' : SANDBOX ? 'tabs' : S.zooLayout;                // (every mode follows the setting, the mini games aside; owner 2026-12-11)
  zoos.classList.toggle('zoos-tabs', layout === 'tabs');
  zoos.classList.toggle('zoos-stack', layout === 'stack');
  zoos.classList.toggle('zoos-beside', layout === 'tabs' || layout === 'stack');       // (tabbed and top / bottom: the zoo box in the display's column, the played cards in the association element's column)
  const zoo = (seat) => (S.replay.maps[seat] ? renderZoo(st, seat) : blankZoo(seat));
  if (layout === 'stack') return order.flatMap((seat) => [zoo(seat), renderCards(st, seat)]);       // (one row per player, no switch)
  if (layout !== 'tabs') return order.map(zoo);
  const tab = order.includes(S.zooTab) ? S.zooTab : order[0], seat = S.replay.maps[tab] ? tab : order.find((i) => S.replay.maps[i]) ?? tab;          // (while the maps are chosen the other player's board is not known: the viewer's own stays on show)
  return [zoo(seat), renderCards(st, seat)];
}
// the arrows beside the player's name (zoo.js) go round the seats in the order of the tracker
export function zooStep(d) { const o = seatOrder(), at = Math.max(0, o.indexOf(S.zooTab)); S.zooTab = o[(at + d + o.length) % o.length]; S.lastBoard = null; render(); }
document.addEventListener('zoolayout', () => { S.lastBoard = null; render(); });
document.addEventListener('encborders', () => { S.lastBoard = null; render(); });
document.addEventListener('workerstrip', () => { S.lastBoard = null; render(); });          // (the available workers in the donation column of the association board, workerstrip.js)
document.addEventListener('wintertheme', () => { S.lastBoard = null; render(); });          // (the Winter theme: the strips are drawn again in their winter look; winter.js swaps the pictures in place)
document.addEventListener('actionstrip', () => { S.lastBoard = null; render(); });
document.addEventListener('eglive', () => { S.lastBoard = null; render(); });                  // (the live count of the endgame points is switched on or off)
document.addEventListener('playedmode', () => { S.lastBoard = null; render(); });          // (where the played cards are shown: the boards and the dock are drawn again)

// Redrawing keeps what did not change: the parts of a freshly drawn zone whose markup equals the one on show are put back as they were (the old elements, their pictures already
// loaded), so only the changed zones are replaced (and flash). Used in the replay; a fork / sandbox / live game still replaces everything, because the handlers of its elements
// close over the legal actions of the moment.
const markup = (n) => (n.nodeType === 1 ? n.outerHTML.replace(/\bmt\d+\b/g, 'mt') : n.textContent);          // (the ids of the clip paths count up with every drawing)
function reconcile(old, fresh) {
  if (old.nodeType !== fresh.nodeType) return fresh;
  if (markup(old) === markup(fresh)) return old;
  if (fresh.classList && fresh.classList.contains('flip')) return fresh;                // (the score plates are animated by closures over their own elements: never mix old pieces into them, see `plate` in side-panel.js)
  if (old.nodeType === 1 && old.tagName === fresh.tagName && old.childNodes.length && fresh.childNodes.length) {
    const a = [...old.childNodes], b = [...fresh.childNodes];
    b.forEach((n, i) => { if (a[i]) { const keep = reconcile(a[i], n); if (keep !== n) n.replaceWith(keep); } });
  }
  return fresh;
}
function redraw(root, draw) {
  const old = FORK || SANDBOX ? [] : [...root.childNodes];
  draw();
  if (old.length) [...root.childNodes].forEach((n, i) => { if (old[i]) { const keep = reconcile(old[i], n); if (keep !== n) n.replaceWith(keep); } });
}

// A click inside a zoo that only changes what is selected there (the rotation, the anchor of a building, an enclosure for an animal): the zoo boards and the bar are drawn again, nothing
// else. Drawing the shared board (association board, display) and the side panel again for every click made them jitter.
export function renderZoos() {
  if (!FORK && !SANDBOX) { render(); return; }
  const scrollY = window.scrollY, scrollX = window.scrollX;
  const st = povState(frameState());
  const zoos = $('zoos');
  zoos.replaceChildren(...zooBoards(st));
  if (sandboxEdit) sandboxEdit.sandboxDraw(st);
  fitPlayed();                                                           // (an open drawer's shifts and card size, before the browser paints: without it the boards were drawn unfitted for a frame or two after each turn of a building, owner 2026-12-01: "the entire board jitters and flashes")
  refreshBar();
  window.scrollTo(scrollX, scrollY);
}

// While the maps are chosen (a live game): the game is drawn as if the players had picked, the viewer's own zoo with the map that is selected in the lightbox (maplightbox.js; it changes with the selection)
// and the other zoo blank until both have confirmed; the base projects and the conservation rewards are empty. Only this page sees its own selection.
function pickMaps() {
  const seat = S.play && S.play.seat;
  if (seat === null || seat === undefined) return null;
  const mv = (S.replay.map_views || {})[S.play.mapPick];
  const out = [null, null];
  out[seat] = pickView(mv);
  return out;
}
// the board a map choice shows: in Ark960 the bonuses are placed at random after the choice, so only the terrain
export const pickView = (mv) => (mv && PLAY && S.play.study ? { ...mv, placement_bonuses: [], special_hexes: (mv.special_hexes || []).filter((h) => h.kind !== 'hollywood_h') } : mv || null);
export function render() {
  const real = S.replay.maps, tmp = PLAY && (!real || real.length < 2) ? pickMaps() : null;
  if (!tmp) return renderBoards();
  S.replay.maps = tmp;
  try { return renderBoards(tmp); } finally { S.replay.maps = real; }
}
function renderBoards(picking) {
  if (FORK) startAutoPlace();                                                // (a clicked building bonus: its placement before the boards and the bar are drawn, fork.js)
  if (S.preview && S.preview.step !== S.step) previewStep();           // (the building preview belongs to the step it was started on)
  const scrollY = window.scrollY, scrollX = window.scrollX;       // rebuilding the boards must not move the page
  const paneTop = $('paneControl')?.scrollTop;                     // (log below the info boxes: while the info boxes are drawn again the pane is shorter for a moment and the browser cuts its scroll; put back before the log follows)
  const s = S.replay.steps[S.step];
  let st = povState(frameState());
  if (SANDBOX) sbSyncMap(st);
  if (picking) st = { ...st, conservation_options: {}, projects_in_play: [], base_projects: [] };
  endWarning();                                                    // (the title "Last turn" when the end of the game is triggered, endwarn.js)
  const cur = $('current'), kind = frameKind();
  cur.replaceChildren();
  cur.hidden = kind !== 'text' && kind !== 'both' && (FORK || (kind !== 'draft' && kind !== 'reveal'));       // (the replay's draft frame shows the step text in the bar: the cards are in a lightbox)                 // replay: the step text and the bar are never shown together (frames.js)
  if (!cur.hidden) {
    let text = shortDraw(frameText());
    if ((FORK || S.replay.fork_replay) && typeof text === 'string') text = text.replace(/^Fork of (?:fork #\d+ of )?table #\d+ after (?:step|move) [\d.]+: /, '');       // (the first step of a fork, also in an exported fork's replay: the server prefixes the label with where the fork began; older exports say "after step")
    cur.append(labelNode(text, s));
    if (s.engine && s.engine.detail && s.engine.source === 'log' && !/^Normal turn starts/.test(s.engine.detail)) cur.append(el('div', 'engine-detail', 'Engine: ' + s.engine.detail));
  }
  if (PLAY && (!S.replay.maps || S.replay.maps.length < 2)) {                   // the maps are still being chosen: only the bar
    for (const id of ['shared', 'zoos', 'side']) { const n = $(id); if (n) n.replaceChildren(); }
    forkBar();
    return;
  }
  if (FORK && S.step > 0) {                                        // the hand that just changed (a card found by a search...) is the one the dock shows: chosen before the boards are drawn, so the card motion follows that hand
    const prev = S.replay.steps[S.step - 1].state;
    if (S.dockHandStep !== S.step) {
      S.dockHandStep = S.step;
      const seat = st.players.findIndex((p, i) => prev.players[i] && p.hand.join() !== prev.players[i].hand.join() && p.hand.length > prev.players[i].hand.length);      // (a hand that grew)
      if (seat >= 0 && (!PLAY || seat === S.play.seat) && (S.dockSel.seat !== seat || S.dockSel.kind !== 'hand' || S.dockHidden)) { S.dockSel = { seat, kind: 'hand' }; S.dockHidden = false; S.dockHold = S.step; }
    }
  }
  // The boards are drawn again only when the position changed: the next frame of the same step (the step text, then the decision) has the same boards, and drawing ~100 pictures again
  // made the whole page flicker with every frame. A fork / sandbox / live game draws every time (what is selected or clicked changes the boards).
  const same = !FORK && !SANDBOX && S.lastBoard && S.lastBoard.st === st && S.lastBoard.pov === S.pov && S.lastBoard.orient === S.orient && S.lastBoard.zoos === S.zooLayout + S.zooTab;
  if (!same) {
    beforeRender(st);
    redraw($('shared'), () => renderShared(st));
    redraw($('side'), () => sidePanel(st));
    const zoos = $('zoos');
    redraw(zoos, () => zoos.replaceChildren(...zooBoards(st)));
    if ($('dock')) redraw($('dock'), () => renderDock(st)); else renderDock(st);
    S.lastBoard = { st, pov: S.pov, orient: S.orient, zoos: S.zooLayout + S.zooTab };
  } else actionBar(st);                                           // (renderShared draws the bar too: the next frame of the same step shows another bar on the same boards)
  syncTurnRing(st);                                               // (whose turn: can change between two frames of the same step, frames.js)
  if (FORK) {
    forkBar(); renderForkMoves();
  }
  if (!same) { S.prevZones = S.curZones; S.curZones = {}; S.prevZoneData = S.curZoneData; S.curZoneData = {}; }
  $('jump').value = moveNumbers().cur[S.step]; fitJump();                              // (BGA's move number, playback.js `moveNumbers`)
  syncResults();                                                          // (the last step of a finished replay: the switch Final board | Results, results.js)
  // (the four playback buttons are never paled out: at the ends a click does nothing, it is clearer than a state that changes between the final board and the results)
  const fb = $('fork');
  if (fb) fb.disabled = FORK ? SANDBOX : !s.fork || S.results;          // (a fork: the button opens the fork's pop-up, fork.js `openForkDialog`; the sandbox: off for now)
  const list = $('moves');
  list.querySelector('.on')?.classList.remove('on');
  let on = S.step; while (on > 0 && silentStep(S.replay.steps[on])) on--;          // (a step without text has no line: the line before it is the one on show, pov.js `silentStep`)
  const li = list.children[on];
  li.classList.add('on');
  // spoiler protection: the log lists the moves up to the furthest one shown so far (going back keeps what was already revealed)
  S.seenStep = S.seenFor === S.replay ? Math.max(S.seenStep, S.step) : S.step; S.seenFor = S.replay;
  for (let i = 0; i < list.children.length; i++) list.children[i].hidden = i > S.seenStep;
  refreshLogFilter();                                                     // (the Players / Actions filter hides lines, log-filter.js)
  refreshLogSearch();                                                     // (the search finds only in the lines on show)
  if (logBelow() && $('paneControl')) $('paneControl').scrollTop = paneTop;
  followLog();
  if (!PLAY) history.replaceState(null, '', '#' + moveHash(S.step, S.phase, S.results));       // (a live game has no move number in the address)
  else if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  //       // (#641 = BGA's move 641, #641.1 = the second step of that move, #641.1.2 = its third frame)
  fitSidebar();
  fitDisplay();
  fitPlayed();
  updateTimeline();
  if (sandboxEdit) sandboxEdit.sandboxDraw(st);
  chatLooks();
  window.scrollTo(scrollX, scrollY);
  afterRender(st);                                                        // visible card arrivals/departures, after final layout and scrolling
}

const fitJump = () => { const j = $('jump'), n = Math.max(1, String(j.value).length); j.style.width = n + 'ch'; j.parentNode.dataset.len = Math.min(n, 3); };      // (the move box: the input is as wide as its digits; `data-len` lets the CSS nudge the "#" + number pair left)

// The replay of a game played on the site has the chat of its table, the same window as the play page; it goes on after the end and is kept for good (live/chat.py)
let replayChatOn = false;
function replayChat() {
  if (replayChatOn || FORK || PLAY || SANDBOX || MINIGAME || !/^(E\d+|p\d{10,})$/.test(table || '') || !$('chatroot')) return;
  replayChatOn = true;
  mountChat($('chatroot'), { kind: 'tables', id: table, ...chatWindow() });
}
function init() {
  initFullscreen($('fullscreen'));
  buildMoveList();
  setupLogSearch();
  setupLogFilter();
  buildTimeline();
  setupSidebar();
  setupNoTips();
  $('first').onclick = () => { goHome(); };
  const tip = (id, t, key) => { const b = $(id); if (b) { b.title = t + ' (' + key + ')'; b.setAttribute('aria-label', t); } };
  tip('prev', 'Move back one step', '←'); tip('next', 'Move forward one step', '→');
  tip('last', PLAY || FORK ? 'Jump to last step' : 'Jump to post-game table', 'End');          // (the replay ends on its results table; a fork, the sandbox and a live game end on their last step)
  $('prev').onclick = () => { stepBy(-1); };
  $('next').onclick = () => { stepBy(1); };
  $('play').onclick = () => { setPlaying(!S.timer); };
  setupSettings();
  document.addEventListener('povapplied', () => { buildMoveList(); go(S.step, S.phase); });                  // (another point of view: the Log is built again, pov.js `mergedAway`)
  document.addEventListener('nosnake', () => { refreshLabels(); S.lastBoard = null; render(); });                  // (the cards with a snake photo get their new picture at once, no reload)
  setupShortcuts();
  $('last').onclick = () => { go(S.replay.steps.length - 1, 99); };
  $('jump').oninput = fitJump;
  $('jump').onkeydown = (e) => { if (e.key === 'Enter') e.target.blur(); };                   // (Enter jumps, then leaves the box: the arrow keys and the other hotkeys work again at once; the blur sends the change)
  $('jump').onchange = (e) => {                                          // a move number past the end jumps to the end (its last frame)
    const n = parseInt(e.target.value, 10) || 0;
    const at = stepOfMove(n);                                            // (the step that holds BGA's move n, or the next one when BGA has no such move)
    if (at < 0 || at >= S.replay.steps.length - 1) go(S.replay.steps.length - 1, 99); else go(Math.max(0, at));
  };
  document.addEventListener('keydown', (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    if ((e.key === 's' || e.key === 'S') && e.ctrlKey && !typing && !e.altKey && !e.metaKey && !e.shiftKey && S.shoebillKey) { e.preventDefault(); playShoebill(); return; }          // (Ctrl + S: the Shoebill's call, animal-sounds.js; the browser's "Save page" is kept off)
    if ((e.key === 's' || e.key === 'S') && !shortcutsOpen() && !typing && !e.altKey && !e.ctrlKey && !e.metaKey) { e.preventDefault(); toggleSettings(); return; }
    if (!typing && roundJumps() && !settingsOpen() && !shortcutsOpen() && !povDialogOpen() && (e.ctrlKey || e.altKey) && !e.metaKey && !e.shiftKey) {          // round jumps (replay, sandbox)
      const dig = /^(?:Digit|Numpad)([0-9])$/.exec(e.code || '');
      if (e.ctrlKey && !e.altKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) { e.preventDefault(); goRoundBy(e.key === 'ArrowLeft' ? -1 : 1); return; }
      if (dig) { e.preventDefault(); if (dig[1] === '0') goStart(); else goRound(+dig[1]); return; }          // (Ctrl + 0: the start of the replay, with the choice of the spectated player)          // (Ctrl + n; Alt + n too: browsers keep Ctrl + 1-9 for their tabs)
    }
    if (!typing && roundJumps() && !settingsOpen() && !shortcutsOpen() && !povDialogOpen() && e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {          // Shift + Left / Right: the start of this / the next turn (replay, sandbox)
      e.preventDefault(); goTurnBy(e.key === 'ArrowLeft' ? -1 : 1); return;
    }
    if (settingsOpen() || shortcutsOpen() || povDialogOpen() || typing || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === 'Tab' && !MINIGAME) { if (cycleDockTab(e.shiftKey ? -1 : 1)) e.preventDefault(); return; }       // (Tab / Shift + Tab: the tabs of the shown cards, dock.js)
    if (e.key === 'm' || e.key === 'M') { e.preventDefault(); toggleMute(); return; }          // (M: sound off / back to the volume it had, settings.js `toggleMute`)
    if ((e.key === 'q' || e.key === 'Q') && tabbedLayout()) { e.preventDefault(); zooStep(e.shiftKey ? -1 : 1); return; }          // (Q / Shift + Q: the other player board, only while the boards are Tabbed; the arrows on the board's name tab do the same, `zooStep`)
    const keys = { ArrowLeft: () => stepBy(-1), ArrowRight: () => stepBy(1), ' ': () => { document.activeElement?.blur?.(); setPlaying(!S.timer); }, Home: () => goHome(), h: () => toggleDock(), H: () => toggleDock(), End: () => go(S.replay.steps.length - 1, 99) };
    if (S.results && !SANDBOX && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) keys[e.key] = () => { if (!!S.gsGraph === (e.key === 'ArrowDown')) return; S.gsGraph = e.key === 'ArrowDown'; syncResults(); };       // (on the game stats: ↑ Table, ↓ Graph; the key of the view that is already open does nothing, no redraw)
    if (FORK && e.key === ' ') return;                                  // (no autoplay in a fork / sandbox / live game: Space must keep pressing the focused button)
    if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
  });
  // The side wheel of a mouse (a tilt wheel, or Shift + the wheel, which browsers turn into a horizontal scroll) steps like the arrow keys: right = forward, left = back. One step per notch
  // (a trackpad's stream of small deltas is summed up and paced), not while a dialog is open, while typing, or when the element under the pointer can scroll sideways itself (a tray of cards).
  let sideAcc = 0, sideAt = 0;
  document.addEventListener('wheel', (e) => {
    const dx = e.deltaX || (e.shiftKey ? e.deltaY : 0);                 // (Shift + the wheel: Chrome on Windows already sends it as deltaX, others keep deltaY)
    if (e.ctrlKey || e.altKey || e.metaKey || !dx || (e.deltaX && Math.abs(e.deltaX) < Math.abs(e.deltaY))) return;
    if (MINIGAME || settingsOpen() || shortcutsOpen() || povDialogOpen() || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    for (let n = e.target instanceof Element ? e.target : null; n && n !== document.body && n !== document.documentElement; n = n.parentElement) {
      if (/(auto|scroll)/.test(getComputedStyle(n).overflowX) && n.scrollWidth > n.clientWidth + 1) return;
    }
    e.preventDefault();                                                  // (also keeps a sideways swipe from being the browser's back / forward)
    const now = performance.now();
    if (now - sideAt > 400) sideAcc = 0;
    sideAcc += dx;
    if (Math.abs(sideAcc) < 30 || now - sideAt < 140) return;
    stepBy(sideAcc > 0 ? 1 : -1); sideAcc = 0; sideAt = now;
  }, { passive: false });
  if (SANDBOX) initSandbox();
  else if (PLAY) initPlay();
  else if (FORK) initFork();
  else if (!MINIGAME) {
    initForkReplay();                                                      // (an exported fork: where it began and the way back to the table)
    const fb = $('fork');
    if (fb) fb.onclick = () => { if (S.replay.steps[S.step].fork) { const url = forkLink({ move: moveAddress(S.step), seed: nextForkSeed(), pov: S.pov, orient: S.orient, source: params.get('source'), fork: S.replay.fork_replay && S.step > S.replay.fork_replay.step ? S.replay.fork_replay.id : null }); window.open(url + '&new=1', '_blank'); } };       // (`new=1`: the fork page shows its Beta notice, forkbeta.js; forksave.js: the short address; the fork takes the next seed number; a step of an exported fork's own moves is forked from its record, the steps before it are the original game's)
  }
  const [h1, h2, hr] = PLAY || (S.replay.fork_replay && !FORK && !MINIGAME && !location.hash) ? [S.replay.steps.length - 1, 0] : FORK && S.forkRestored ? ((h) => [Math.max(h[0], S.forkAt), h[0] < S.forkAt ? 0 : h[1]])(stepOfHash(location.hash)) : FORK || MINIGAME ? [S.forkAt, 0] : stepOfHash(location.hash);          // (a fork whose moves came back from the tab's storage opens on the move of its address, forksave.js)          // (a fork opens on its own first step: the game before it is its history)
  if (loadProgress) loadProgress.done();
  $('loading').hidden = true;
  $('app').hidden = false;
  go(Number.isFinite(h1) ? h1 : 0, Number.isFinite(h2) ? h2 : 0);
  if (hr) { S.wantResults = true; render(); }
  if (!FORK && !PLAY && !MINIGAME && !SANDBOX) addEventListener('hashchange', followHash);   // (a move number typed into the address of an open replay)                              // (an address one step past the last: open the results as soon as they are available)
  if (needsChoice()) askSpectated();                                        // (a replay opened for the first time: whom to spectate)
}
// The first answer holds the draft and the starting hand only (`partial`): the viewer is already usable; the whole replay (the engine plays the game, some 20 s) replaces it when it
// arrives, at the step and frame on show. The first steps are the same in both, so nothing moves.
function loadRest() {
  const note = document.createElement('div');
  note.id = 'restnote';
  note.textContent = 'Loading the rest of the game…';
  Object.assign(note.style, { position: 'fixed', left: '12px', bottom: '12px', zIndex: 9999, padding: '6px 12px', borderRadius: '14px', background: 'rgba(0,0,0,.75)', color: '#fff', font: '13px sans-serif', pointerEvents: 'none' });
  document.body.append(note);
  fetchFullReplay().then((full) => {
    const step = S.step, phase = S.phase;
    S.replay = stageBreaks(full);
    buildMoveList();
    buildTimeline();
    applyTimeline();                                                        // (the timeline appears with the full replay)
    S.lastBoard = null;
    note.remove();
    const want = S.wantHash; S.wantHash = null;
    if (want && S.step === want.step) { const [s, f, r] = stepOfHash(want.hash); go(s, f); if (r) { S.wantResults = true; render(); } }   // (the move of the address, unless the viewer moved meanwhile)
    else go(step, phase);
  }).catch((err) => {
    note.textContent = 'The rest of the game could not be loaded: ' + err.message;
    note.style.background = '#b3261e';
  });
}
// A move number typed into the address of an open replay (`#123`, `#123.2`): go there (the address is rewritten by `go`, which fires no hashchange). Past the
// quick view while the rest is loading: that move once the rest is there.
function followHash() {
  if (!S.replay || location.hash === '#' + moveHash(S.step, S.phase, S.results)) return;
  const [s, f, r] = stepOfHash(location.hash), asked = location.hash;
  go(s, f);
  if (S.replay.partial) S.wantHash = { hash: asked, step: S.step };
  if (r) { S.wantResults = true; render(); }
}
// The address asks for a move at or past the last move of the quick view (the draft and the first moves; its last move may be cut short)
function pastQuick(data) {
  const want = parseInt(String(location.hash).replace(/^#/, ''), 10);
  if (!Number.isFinite(want)) return false;
  const top = Math.max(-1, ...(data.steps || []).map((s) => Number(s.move_id)).filter(Number.isFinite));
  return want >= top;
}
// start: the old file ended with these two statements inside its function
let loadProgress = null;                                                 // (the progress circle of the loading box, progress.js)
function boot() {
  fitScale();

  if (!SANDBOX && !PLAY && !MINIGAME && !/^(E\d+|p\d{10,}|\d+)$/.test(table || '')) { location.replace('/'); return; }
  loadProgress = !SANDBOX && !PLAY && !MINIGAME && window.Progress && $('loading')
    ? Progress.start($('loading'), { key: FORK ? 'fork' : 'replay', title: FORK ? 'Loading the fork' : 'Loading the table and its log', expected: FORK ? 5000 : 9000,
                                     stages: [[0, 'Looking up the table'], [0.08, 'Reading the log'], [0.25, 'Replaying the game with the engine'], [0.8, 'Building the steps']] })
    : null;
  fetchReplay().then(async (data) => {
    if (!data) return;
    if (data.partial && pastQuick(data)) {                                  // (a link to a move the quick view does not have: the loading box stays until the whole game is there)
      if (loadProgress) loadProgress.stage('Replaying the game up to move ' + parseInt(location.hash.slice(1), 10));
      data = await fetchFullReplay();
    }
    S.replay = stageBreaks(data);
    replayChat();
    if (loadProgress) loadProgress.stage('Preparing the board');
    return Promise.all([
      fetch('/enclosures/sprites.json').then((r) => r.json()).catch(() => ({ sprites: {} })),
      fetch('/icons/icons.json').then((r) => r.json()).catch(() => ({})),
      fetch('/icons/names.json').then((r) => r.json()).catch(() => ({})),
      S.winterTheme ? fetch('/enclosures/winter/sprites.json').then((r) => r.json()).catch(() => null) : null,      // (winter.js: only with the Winter theme on)
    ]).then(([sp, ic, names, winterSp]) => {
      applyIconNames(names);
      S.iconNames = names;
      S.sprites = sp.sprites;
      if (winterSp) setWinterEnclosures(winterSp);
      for (const [id, v] of Object.entries(ic)) S.iconSizes[id] = v.size;
      init();
      if (!winterSp) winterBoot();                                          // (the Winter theme: init() reads the settings, so only now is it known whether the winter sprites are needed)
      maybeWorkerNotice();                                                  // (the one-time pop-up about the available workers on the association board: workernotice.js)
      warmLabelIcons();                                                     // (the pictures of the step texts are decoded before a step needs them: no icon arrives after its text)
      startPresence();                                                      // (an anonymous heartbeat while the tab is on show: how many people are on the site)
      if (!FORK && !MINIGAME) recordView(table, (S.replay.players || []).map((p) => p && p.name));       // (a replay watched: the table and its players, for the statistics page web/site-stats.html)
      if (data.partial) loadRest();
    });
  }).catch((err) => {
    const m = $('loading');
    if (loadProgress) loadProgress.fail();
    m.className = 'status error';
    m.textContent = 'Could not load this table: ' + err.message;
  });
}
if (!window.MAP_EDITOR) boot();                                          // (the map editor imports the drawing code of the viewer but has no replay to load)
