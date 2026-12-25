// The account settings (owner 2026-12-25): a menu at the left (the picture with the name, then a row per setting with its value), what is chosen opens beside it. css/account-settings.css.
import { call, el } from './account.js';
import { mountSettings } from './account-settings.js';
import { mountPlayerColors } from './player-colors.js';

let shown = 'picture';                                  // (the part that is open; stays when the window is drawn again)

export async function mountSettingsPanel(root, refresh) {
  const settings = await mountSettings({ refresh, returnTo: location.pathname + location.search + '#account-settings' });
  if (!settings) throw new Error('Account settings could not be loaded.');

  const input = el('input', settings.has_password
    ? { type: 'password', placeholder: 'Your password', autocomplete: 'current-password', required: true }
    : { type: 'text', placeholder: 'Your username', autocomplete: 'off', required: true });
  input.setAttribute('aria-label', input.placeholder);
  const remove = el('button', { type: 'submit' }, 'Delete my account');
  const message = el('p', { className: 'acctmsg' });
  message.setAttribute('role', 'alert');
  const form = el('form', { className: 'delete-account' }, input, remove);
  form.onsubmit = async event => {
    event.preventDefault();
    remove.disabled = true;
    message.textContent = '';
    try {
      await call('delete', settings.has_password ? { password: input.value } : { confirm: input.value });
      location.href = '/adventure-playground';
    } catch (error) {
      message.textContent = error.message || 'The account could not be deleted.';
      remove.disabled = false;
    }
  };
  const colors = el('div', {}), times = el('div', { className: 'account-times' });
  const { parts } = settings;
  const pages = {
    picture: { title: 'Profile picture', body: parts.picture },
    email: { title: 'Email', value: (settings.email || '(none)') + (settings.email && !settings.email_confirmed ? ' (not confirmed)' : ''), body: parts.email },
    password: { title: 'Password', value: settings.has_password ? '••••••••••' : 'Not set', body: parts.password },
    google: parts.google && { title: 'Google', value: settings.google ? 'Linked' : 'Not linked', body: parts.google },
    colors: { title: 'Player colors', value: el('span', { className: 'as-dots' }), body: colors },
    times: { title: 'Playing times', body: times },
    delete: { title: 'Delete account', body: el('div', {},
      el('p', { className: 'muted' }, 'Your name, picture, email, password, Google link and sessions are removed and the account becomes “Deleted player”. Your rated games and their rating changes stay. This cannot be undone.'),
      form, message) },
  };

  const side = el('nav', { className: 'as-side' }), pane = el('div', { className: 'as-pane' }), rows = {};
  side.setAttribute('aria-label', 'Account settings');
  function show(key) {
    shown = key;
    pane.replaceChildren(el('h3', {}, pages[key].title), pages[key].body);
    pane.scrollTop = 0;
    for (const [k, b] of Object.entries(rows)) b.setAttribute('aria-current', String(k === key));
  }
  for (const [key, page] of Object.entries(pages)) {
    if (!page) continue;
    const b = rows[key] = el('button', { type: 'button', className: 'as-' + key });
    if (key !== 'picture') b.append(el('b', {}, page.title), ...(page.value ? [el('span', { className: 'as-value' }, page.value)] : []));
    b.onclick = () => show(key);
    side.append(b);
  }
  rows.times.hidden = true;                             // (until the server says that it has the scheduler)

  const drawMe = () => {                                // the picture, the name and the Elo at the top of the menu
    const account = window.arkAccount;
    if (!account) return;
    const face = el('span', { className: 'as-face' }), letter = () => face.replaceChildren((Array.from(account.username || '?')[0] || '?').toUpperCase());
    if (account.avatar_url) { const img = el('img', { src: account.avatar_url, alt: '' }); img.onerror = letter; face.append(img); } else letter();
    rows.picture.replaceChildren(face, el('span', { className: 'as-name' }, account.username, ' ', el('small', {}, `(${Math.round(account.rating ?? 0)})`)));
  };
  const changed = () => { if (root.isConnected) drawMe(); else document.removeEventListener('account-changed', changed); };
  document.addEventListener('account-changed', changed);
  const drawDots = () => pages.colors.value.replaceChildren(...[...colors.querySelectorAll('input:checked')].map(i => { const dot = el('i'); dot.style.background = i.value; return dot; }));
  colors.addEventListener('change', drawDots);

  drawMe();
  show(pages[shown] && shown !== 'times' ? shown : 'picture');
  root.replaceChildren(side, pane);
  mountPlayerColors(colors).then(drawDots);
  try {
    const { mountTimesEditor } = await import('./timeslots.js');
    rows.times.hidden = !(await mountTimesEditor(times));
  } catch {
    // Default play times are unavailable on hosts without tournament scheduling.
  }
}
