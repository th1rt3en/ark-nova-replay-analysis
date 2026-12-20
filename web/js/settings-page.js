import { call, el } from './account.js';
import { mountSettings } from './account-settings.js';
import { mountPlayerColors } from './player-colors.js';

export async function mountSettingsPanel(root, refresh) {
  const accountBox = el('div', { className: 'account-fields' });
  const accountSection = el('section', { className: 'panel-account' }, el('h3', {}, 'Account'), accountBox);
  const settings = await mountSettings(accountBox, {
    refresh,
    returnTo: location.pathname + location.search + '#account-settings',
  });
  if (!settings) throw new Error('Account settings could not be loaded.');

  const times = el('div', { className: 'account-scroll' });
  const timesSection = el('section', { hidden: true, className: 'account-times' }, el('h3', {}, 'Tournaments: Playing times'), times);
  const input = el('input', settings.has_password
    ? { type: 'password', placeholder: 'Your password', autocomplete: 'current-password', required: true }
    : { type: 'text', placeholder: 'Your username', autocomplete: 'off', required: true });
  input.setAttribute('aria-label', input.placeholder);
  const remove = el('button', { type: 'submit', className: 'account-danger-button' }, 'Delete my account');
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
  const colors = el('div', {});
  const colorsSection = el('section', { className: 'account-colors' }, el('h3', {}, 'Player colors'), colors);
  root.replaceChildren(accountSection, colorsSection, timesSection,
    el('section', { className: 'account-danger' },
      el('h3', {}, 'Delete this account'),
      el('p', { className: 'muted' }, 'Your name, email, password, Google link and sessions are removed and the account becomes “Deleted player”. Your rated games and their rating changes stay. This cannot be undone.'),
      form, message));
  mountPlayerColors(colors);
  try {
    const { mountTimesEditor } = await import('./timeslots.js');
    timesSection.hidden = !(await mountTimesEditor(times));
  } catch {
    // Default play times are unavailable on hosts without tournament scheduling.
  }
}
