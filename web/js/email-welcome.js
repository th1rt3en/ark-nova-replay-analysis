import { call, el, openAccountDialog, setAccount } from './account.js';
import { mountPlayerColors } from './player-colors.js';

const playground = '/adventure-playground';
const title = document.getElementById('welcome-title');
const content = document.getElementById('welcome-content');

function fitWelcome() {
  const width = document.documentElement.clientWidth;
  const scale = width >= 980 ? Math.round(width / 1920 * 10000) / 10000 : 1;
  document.body.style.zoom = scale === 1 ? '' : String(scale);
  document.documentElement.style.setProperty('--vh1', innerHeight / scale / 100 + 'px');
}
fitWelcome();
addEventListener('resize', fitWelcome);

const token = new URLSearchParams(location.hash.slice(1)).get('token');
if (location.hash) history.replaceState(null, '', location.pathname + location.search);

function showError(message) {
  const explanation = el('p', { className: 'welcome-error' }, message);
  explanation.setAttribute('role', 'alert');
  const login = el('button', { type: 'button', className: 'player-colors-button' }, 'Log in');
  login.onclick = () => openAccountDialog('login');
  content.replaceChildren(explanation, login);
}

async function confirmEmail() {
  if (!token) {
    showError('This link is not complete. Open it again from the email.');
    return;
  }
  try {
    const response = await call('email/confirm', { token });
    setAccount(response.account);
  } catch (error) {
    showError(error.message);
    return;
  }
  title.textContent = 'Welcome!';
  document.title = 'Welcome! · Adventure Playground';
  document.querySelector('.welcome-check').hidden = false;
  const colors = el('div');
  content.replaceChildren(el('h3', { className: 'color-title' }, 'Choose your player colors'), colors);
  await mountPlayerColors(colors, {
    onSaved: () => { location.href = playground; },
    onUnavailable: playground,
  });
}
confirmEmail();
