// The pages of the account emails and of Google sign-in (docs/email_sso_plan.md): account-reset.html
// (a new password) and account-welcome.html (a new Google player chooses a username; a failed Google sign-in says why). Which page it is: <body data-account-page>.
// The token of an email link is in the fragment (#token=...), so it never reaches a server log or a Referer; it is taken out of the address bar at once.
import { call, el, field, bgaField, googleUrl, openAccountDialog, setAccount } from './account.js';

const main = document.querySelector('main.pp');
const box = el('div', { className: 'acctpage' });
main.append(box);

function frag() {
  const p = new URLSearchParams(location.hash.slice(1));
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  return p;
}

function say(...parts) { box.replaceChildren(...parts); }
const p = (...k) => el('p', {}, ...k);
const err = (text) => el('p', { className: 'acctmsg', role: 'alert' }, text);
const go = (href, text) => el('p', {}, el('a', { href, className: 'acctgo' }, text));

function resetPage() {
  const token = frag().get('token');
  if (!token) return say(err('This link is not complete. Open it again from the email.'));
  const p1 = field('New password (at least 10 characters)', { type: 'password', autocomplete: 'new-password', required: true, minLength: 10 });
  const p2 = field('Repeat it', { type: 'password', autocomplete: 'new-password', required: true });
  const btn = el('button', { type: 'submit' }, 'Set the new password');
  const msg = err(''); msg.hidden = true;
  const form = el('form', { className: 'acctform' }, p1.row, p2.row, btn, msg);
  say(p('Choose a new password. Every device logged in to your account will be logged out.'), form);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const show = (t) => { msg.textContent = t; msg.hidden = !t; };
    if (p1.input.value !== p2.input.value) return show('The two passwords differ.');
    btn.disabled = true; show('');
    try {
      const r = await call('reset', { token, password: p1.input.value });
      setAccount(r.account);
      say(p('Your password is changed and you are logged in as ', el('b', {}, r.account.username), '.'), go('/adventure-playground', 'Go to the Adventure Playground'));
    } catch (e2) {
      show(e2.message);
      btn.disabled = false;
    }
  };
  p1.input.focus();
}

const GOOGLE_ERRORS = {
  google_cancelled: 'The Google sign-in was cancelled.',
  google_expired: 'The Google sign-in took too long or was started in another browser. Try again.',
  google_state: 'The Google sign-in did not match this browser. Try again.',
  google_unverified: 'Google has not verified the email address of that Google account.',
  google_bad_token: 'Google sent something we could not check. Try again.',
  google_failed: 'Google did not answer. Try again in a minute.',
  google_in_use: 'That Google account is linked to another account.',
  google_linked: 'This account is already linked to another Google account.',
  not_logged_in: 'Log in first, then link Google from Account settings.',
};

// ---- the page after Google sign-in: one form in a panel (owner 2026-12-22; css/pg-pages.css), a finished account, or what went wrong
const svg = (inner, box = '0 0 24 24') => { const t = document.createElement('template'); t.innerHTML = `<svg viewBox="${box}" aria-hidden="true">${inner}</svg>`; return t.content.firstChild; };          // (fixed pictures only, never a text from outside)
const PERSON = '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/>';
const GOOGLE_G = '<path fill="#FFC107" d="M43.6 20.1H42V20H24v8h11.3A12 12 0 1 1 32 15l5.7-5.7A20 20 0 1 0 43.6 20.1z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8A12 12 0 0 1 32 15l5.7-5.7a20 20 0 0 0-31.4 5.4z"/><path fill="#4CAF50" d="M24 44a20 20 0 0 0 13.4-5.2l-6.2-5.2A12 12 0 0 1 12.7 28l-6.5 5A20 20 0 0 0 24 44z"/><path fill="#1976D2" d="M43.6 20.1H42V20H24v8h11.3a12 12 0 0 1-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.6-.4-3.9z"/>';
const panel = (title, body) => { document.title = title + ' - Park Nova'; say(el('section', { className: 'pn' }, el('div', { className: 'ph' }, el('span', { className: 'ic' }, svg(PERSON)), el('h2', {}, title)), body)); };
const NEXT = '/adventure-playground';

async function welcomePage() {
  const f = frag(), next = f.get('next') || NEXT;
  const failed = (title, text, retry = true) => {
    const again = el('a', { className: 'go', href: googleUrl('login', next) }, 'Try again');
    const other = el('button', { type: 'button', className: 'gh' }, retry ? 'Sign up with an email address' : 'Log in');
    other.onclick = () => openAccountDialog(retry ? 'signup' : 'login');
    panel(title, el('div', { className: 'fo start' }, el('p', { className: 'acctmsg', role: 'alert' }, text), el('div', { className: 'rowbtns' }, ...(retry ? [again] : []), other)));
  };
  const code = f.get('error');
  if (code) return failed(code === 'google_cancelled' ? 'Sign-in cancelled' : 'Sign-in failed', GOOGLE_ERRORS[code] || 'The Google sign-in did not work. Try again.', !['google_in_use', 'google_linked', 'not_logged_in'].includes(code));
  let pending;
  try { pending = await call('google/pending'); } catch (e) { return failed('Sign-in expired', 'This sign-in has expired. Start again with your Google account.'); }

  const u = field('Username', { autocomplete: 'username', required: true, maxLength: 40 });
  const hint = el('p', { className: 'hint', role: 'status' }, 'The name other players see.');
  const choice = bgaField({ brief: true });
  const btn = el('button', { type: 'submit', className: 'go' }, 'Create the account');
  const msg = err(''); msg.hidden = true;
  const show = (t) => { msg.textContent = t; msg.hidden = !t; };
  const tell = (text, cls = '') => { hint.textContent = text; hint.className = 'hint' + (cls ? ' ' + cls : ''); };
  // is the name free: asked a moment after the last key, and once more by the button
  let timer = 0, asked = '';
  const checkName = async () => {
    const name = u.input.value.trim();
    asked = name;
    if (!name) { tell('The name other players see.'); return null; }
    try {
      const c = await call('check', { username: name });
      if (asked === name) tell(c.available ? 'This name is free.' : 'This name is taken.', c.available ? 'good' : 'bad');
      return c;
    } catch (e) { if (asked === name) tell(e.message, 'bad'); return null; }
  };
  u.input.addEventListener('input', () => { clearTimeout(timer); asked = ''; tell('The name other players see.'); timer = setTimeout(checkName, 500); });
  const form = el('form', { className: 'fo' },
    el('div', { className: 'gm' }, svg(GOOGLE_G, '0 0 48 48'), el('div', {}, el('b', {}, pending.email), el('small', { className: 'mut' }, 'Signed in with Google')), el('a', { className: 'lk', href: googleUrl('login', next) }, 'Use another account')),
    u.row, hint, choice.box,
    el('p', { className: 'mut small' }, 'By creating an account you accept the ', el('a', { className: 'lk', href: '/terms.html', target: '_blank', rel: 'noopener' }, 'terms and privacy notes'), '.'),
    msg, el('div', { className: 'rowbtns' }, btn));
  panel('Create your account', form);
  u.input.focus();
  form.onsubmit = async (e) => {
    e.preventDefault(); clearTimeout(timer); btn.disabled = true; show('');
    try {
      const c = await checkName();
      if (!c || !c.available) { u.input.focus(); btn.disabled = false; return; }          // (the line under the name says why)
      const problem = await choice.problem();
      if (problem) throw new Error(problem);
      const r = await call('google/finish', { username: c.username, bga_player_id: choice.pick ?? null });
      setAccount(r.account);
      done(r.account, r.next || NEXT);
    } catch (e1) { show(e1.message); btn.disabled = false; }
  };
}

function done(account, next) {
  panel(`Welcome, ${account.username}`, el('div', { className: 'fo start' }, el('p', {}, 'Your account is ready. You start with a rating of ', el('b', {}, String(account.rating)), '.'),
    el('div', { className: 'rowbtns' }, el('a', { className: 'go', href: next }, next.startsWith(NEXT) ? 'To the lobby' : 'Continue'), el('a', { className: 'gh', href: NEXT + '#account-settings' }, 'Choose a profile picture'))));
}

({ reset: resetPage, welcome: welcomePage })[document.body.dataset.accountPage]?.();
