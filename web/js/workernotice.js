// [module] The one-time pop-up at the association board about the setting "Show workers on association board" (workerstrip.js; owner 2026-12-25): the first time a browser opens the replay,
// a fork, the sandbox or a live game (not a mini game), the page is dimmed a little, the association board stays lit and already shows the workers, and a sheet of lined paper under it says where
// to turn them on. The X, Esc and "Open settings" mark it as seen for good (localStorage); "Open settings" also opens the settings on their Board tab. Nobody who has the setting on sees it.
import { MINIGAME, S } from './state.js';
import { el } from './util.js';
import { openSettingsTab } from './settings.js';
import { associationBoard } from './association.js';
import { curState } from './pov.js';

const KEY = 'workerNoticeSeen';
const seen = () => { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return true; } };          // (storage blocked: never nag)
const mark = () => { try { localStorage.setItem(KEY, '1'); } catch (e) { /* nothing */ } };

// Not while the visitor is busy: the point of view choice, a lightbox (the action card draft, a reveal, the map choice), any other pop-up or the final scoring show; and only while the whole
// association board is on the screen (the page is never scrolled for it). Asked every 0.8 s; it comes once all of that was fine two times in a row.
const shown = (n) => !!n && !n.hidden && getComputedStyle(n).display !== 'none' && n.getClientRects().length > 0;
const busy = () => !!document.getElementById('povChoice') || shown(document.getElementById('draftbox')) || !!document.getElementById('mapbox')
  || [...document.querySelectorAll('.modal, .modalback, .egshow')].some(shown);
const realBoard = () => document.querySelector('.tablecol > svg.assoc');
function inView() {
  const q = realBoard()?.getBoundingClientRect();
  return !!q && q.width > 0 && q.left >= 0 && q.right <= document.documentElement.clientWidth + 1 && q.top >= 0 && q.bottom <= innerHeight;
}

let waiting = false;
export function maybeWorkerNotice() {
  if (MINIGAME || window.MAP_EDITOR || waiting || seen()) return;
  if (S.workerStrip) { mark(); return; }
  waiting = true;
  let calm = 0;
  const tick = () => {
    if (S.workerStrip) mark();                                             // (turned on meanwhile)
    if (seen()) { waiting = false; return; }                               // (or closed in another tab)
    calm = busy() || !inView() ? 0 : calm + 1;
    if (calm < 2) { setTimeout(tick, 800); return; }
    waiting = false; showNotice();
  };
  setTimeout(tick, 800);
}

// the association board of this moment as it looks with the setting on
function preview() {
  S.workerStrip = true;
  try { return associationBoard(curState()); } finally { S.workerStrip = false; }
}

function showNotice() {
  const back = el('div', 'modalback wknote'), lit = el('div', 'wklit'), tip = el('div', 'wktip');
  tip.tabIndex = -1; tip.setAttribute('role', 'dialog'); tip.setAttribute('aria-label', 'See the available workers');
  const p = el('p');
  p.append('Turn it on in Settings → Board →', el('br'), 'Show workers on association board');
  const go = el('button', 'wkgo', 'Open settings'); go.type = 'button';
  const x = el('button', 'wkx'); x.type = 'button'; x.setAttribute('aria-label', 'Close');
  x.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6L18 18M18 6L6 18" fill="none" stroke="currentColor" stroke-width="3.6" stroke-linecap="round"/></svg>';
  tip.append(el('h3', '', 'See the available workers'), p, go, x);
  back.append(lit, tip);

  // over the real board, also when the window changes its size, the page is scrolled or the board is drawn again (a new step, a move of the other player)
  let step = null, frame = 0, was = '';
  const place = () => {
    const q = realBoard()?.getBoundingClientRect();
    if (q && q.width) {
      if (step !== S.step) { step = S.step; lit.replaceChildren(preview()); }
      const z = back.getBoundingClientRect().width / back.offsetWidth || 1, W = back.offsetWidth, H = back.offsetHeight, l = q.left / z, t = q.top / z, w = q.width / z, h = q.height / z;      // (the page is zoomed to the window)
      const now = [l, t, w, h, W, H].join();
      if (now !== was) {
        was = now;
        Object.assign(lit.style, { left: l + 'px', top: t + 'px', width: w + 'px', height: h + 'px' });
        const th = tip.offsetHeight, below = t + h + 34, up = below + th + 12 > H && t - 34 - th >= 12;      // (under the board; above it when only there is room)
        tip.classList.toggle('up', up);
        tip.style.left = Math.max(12, Math.min(l - 9, W - tip.offsetWidth - 24)) + 'px';
        tip.style.top = (up ? t - 34 - th : Math.max(12, Math.min(below, H - th - 12))) + 'px';
      }
    }
    frame = requestAnimationFrame(place);
  };
  const done = (open) => {
    mark(); cancelAnimationFrame(frame); document.removeEventListener('keydown', onKey, true);
    if (open) { back.remove(); openSettingsTab(1); return; }
    back.classList.remove('modalback'); back.classList.add('bye');          // (no pop-up any more for the rest of the page while it fades)
    setTimeout(() => back.remove(), 240);
  };
  const onKey = (e) => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); done(false); }
    else if (e.key === 'Tab') { e.preventDefault(); e.stopPropagation(); (document.activeElement === go ? x : go).focus({ preventScroll: true }); }      // (between its two buttons, not the tabs of the hand)
  };
  go.onclick = () => done(true);
  x.onclick = () => done(false);
  document.addEventListener('keydown', onKey, true);
  document.body.append(back);
  place();
  tip.focus({ preventScroll: true });                                      // (the sheet, not the button: no ring round the button when it opens; Tab goes on to it)
}
