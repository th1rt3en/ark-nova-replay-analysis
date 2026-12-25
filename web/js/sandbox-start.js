// [module] The start page of the Reconstruction (web/reconstruction.html without a game; css/sandbox-start.css on top of css/playground.css): the two expansion cards, the setting tiles and
// Start. The page loads it only when it shows no board. The choice of a tile is the button with the class `on`; the settings go to POST /api/sandbox/new, the game it answers with is kept in
// sessionStorage and the board opens on `?play=1`.
import { SHOW_PEACEFUL } from './mapopts.js';

const $ = (id) => document.getElementById(id);

// laid out at 1920 px and zoomed to the window like the Adventure Playground (lobbies.js `fitPage`; keep the two the same)
const fitPage = () => {
  const root = document.documentElement, w = root.clientWidth, k = w >= 980 ? Math.round(w / 1920 * 10000) / 10000 : 1;
  document.body.style.zoom = k === 1 ? '' : String(k);
  root.style.setProperty('--vh1', window.innerHeight / k / 100 + 'px');
};
fitPage(); addEventListener('resize', fitPage); new ResizeObserver(fitPage).observe(document.documentElement);

const form = $('createform'), button = $('createbtn'), message = $('pgmsg');
document.querySelector('.tile[data-setting="peace"]').hidden = !SHOW_PEACEFUL;
const chosen = (key) => form.querySelector(`[data-k="${key}"].on`).dataset.v;

form.addEventListener('click', (e) => {
  const picked = e.target.closest('[data-k]');
  if (!picked) return;
  for (const b of form.querySelectorAll(`[data-k="${picked.dataset.k}"]`)) {
    b.classList.toggle('on', b === picked);
    b.setAttribute('aria-checked', String(b === picked));
  }
});

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  message.textContent = ''; button.disabled = true;
  try {                                                                     // ("Bonus maps" = the map option `bdw`: the BDW maps and the draft maps such as T2; owner 2026-12-24)
    const res = await fetch('/api/sandbox/new', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      marine_worlds: chosen('exp') === 'mw', peaceful: chosen('peace') === 'on', setup: true,
      promo_cards: chosen('promo') === 'on',
      map_options: { pack1: chosen('p1') === 'on', pack2: chosen('p2') === 'on', bdw: chosen('bdw') === 'on', alt: chosen('alt') },
    }) });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.message || 'The board could not be opened.');
    sessionStorage.setItem('sandboxGame', JSON.stringify(body));
    location.href = '/reconstruction?play=1';
  } catch (err) { message.textContent = err.message; button.disabled = false; }
});
addEventListener('pageshow', (e) => { if (e.persisted) button.disabled = false; });          // (Back from the board: the page comes back as it was left, with Start switched off)
