import { el } from './account.js';

const titles = { 'match-history': 'Match history', 'account-settings': 'Account settings' };
const css = el('link', { rel: 'stylesheet', href: '/css/account-panels.css' });
const stylesReady = new Promise(resolve => {
  css.addEventListener('load', resolve, { once: true });
  css.addEventListener('error', resolve, { once: true });
});
document.head.append(css);

const title = el('h2', { id: 'account-panel-title' });
const close = el('button', { type: 'button', ariaLabel: 'Close', className: 'account-panel-close' }, '×');
const content = el('div', { className: 'account-panel-content' });
const panel = el('dialog', { className: 'account-panel' },
  el('header', {}, title, close), content);
panel.setAttribute('aria-labelledby', title.id);
document.body.append(panel);
close.onclick = () => panel.close();
panel.addEventListener('click', event => { if (event.target === panel) panel.close(); });

let request = 0;
function fitPanel() {
  const pageZoom = parseFloat(getComputedStyle(document.body).zoom) || 1;
  panel.style.zoom = String(1 / pageZoom);
  panel.style.setProperty('--history-width', Math.min(1150, innerWidth - (innerWidth <= 600 ? 20 : 54)) + 'px');
  panel.style.setProperty('--history-height', Math.round(innerHeight * (innerWidth <= 600 ? 0.92 : 0.86)) + 'px');
}
addEventListener('resize', () => requestAnimationFrame(fitPanel));
panel.addEventListener('close', () => { request++; content.replaceChildren(); });
document.addEventListener('account-changed', event => {
  if (!event.detail && panel.open) panel.close();
});

export async function openPanel(kind) {
  if (!Object.hasOwn(titles, kind)) return;
  const current = ++request;
  await stylesReady;
  if (current !== request || !window.arkAccount) return;
  const body = el('div', { className: kind });
  body.setAttribute('aria-busy', 'true');
  body.textContent = 'Loading…';
  title.textContent = titles[kind];
  const settings = kind === 'account-settings';
  panel.classList.toggle('night', settings); panel.classList.toggle('settings', settings);          // (css/account-settings.css: no title on show, the menu at the left says it)
  content.replaceChildren(body);
  content.scrollTop = 0;
  fitPanel();
  if (!panel.open) panel.showModal();
  try {
    if (kind === 'match-history') {
      const { mountMatchHistory } = await import('./match-history.js');
      await mountMatchHistory(body);
    } else {
      const { mountSettingsPanel } = await import('./settings-page.js');
      await mountSettingsPanel(body, () => {
        if (panel.open && current === request) openPanel(kind);
      });
    }
  } catch (error) {
    body.textContent = error.message || 'Could not load this panel.';
  } finally {
    body.removeAttribute('aria-busy');
  }
}
