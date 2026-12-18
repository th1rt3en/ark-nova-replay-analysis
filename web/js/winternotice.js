// [module] The one-time pop-up that tells a visitor about the Winter theme (changelog 217): shown the first time a browser opens the replay after the update, on the replay page only
// (not the fork, the sandbox, a live game or a mini game). Closing it (the X, Esc) or pressing "Open settings" marks it as seen for good (localStorage); "Open settings" also opens the
// settings pop-up on its Board tab, where the switch lives. Nothing is shown to a visitor who already has the Winter theme on.
import { FORK, MINIGAME, PLAY, S, SANDBOX } from './state.js';
import { el } from './util.js';
import { openSettingsTab } from './settings.js';

const KEY = 'winterNoticeSeen';
const seen = () => { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return true; } };          // (storage blocked: never nag)
const mark = () => { try { localStorage.setItem(KEY, '1'); } catch (e) { /* nothing */ } };

export function maybeWinterNotice() {
  if (FORK || PLAY || SANDBOX || MINIGAME || window.MAP_EDITOR || document.getElementById('winterNotice')) return;
  if (seen()) return;
  if (S.winterTheme) { mark(); return; }
  const back = el('div', 'modalback wnback'); back.id = 'winterNotice';
  const box = el('div', 'wnbox'); box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', 'Winter theme');
  const done = (open) => { mark(); back.remove(); document.removeEventListener('keydown', onKey, true); if (open) openSettingsTab(1); };
  const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); done(false); } };
  const snow = el('div', 'wnsnow');
  for (let i = 0; i < 22; i++) { const f = el('i'); const s = 3 + (i % 3) * 2; f.style.cssText = `left:${(i * 47) % 100}%;width:${s}px;height:${s}px;animation-duration:${3 + (i % 5) * 0.9}s;animation-delay:-${(i % 7) * 0.8}s`; snow.append(f); }
  const x = el('button', 'wnx'); x.type = 'button'; x.setAttribute('aria-label', 'Close');
  x.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6L18 18M18 6L6 18" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/></svg>';
  x.onclick = () => done(false);
  const logo = el('img', 'wnlogo'); logo.src = '/brand/logo-winter.svg'; logo.alt = '';
  const go = el('button', 'wngo', 'Open settings'); go.type = 'button'; go.onclick = () => done(true);
  const p = el('p'); p.innerHTML = 'Turn it on in <b>Settings → Board → Winter theme</b>.<br>You can switch back any time.';
  const inner = el('div', 'wnin');
  inner.append(x, logo, el('div', 'wnttl', 'BGA has a winter theme now…'), el('div', 'wnsub', '…and so do we!'), p, go);
  box.append(el('div', 'wnaurora'), snow, inner);
  back.append(box);
  document.addEventListener('keydown', onKey, true);
  document.body.append(back);
  go.focus();
}
