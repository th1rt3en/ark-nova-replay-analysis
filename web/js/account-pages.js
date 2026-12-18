// The pages of the account emails and of Google sign-in (docs/email_sso_plan.md): account-confirm.html (the link of a signup or of a new address), account-reset.html
// (a new password) and account-welcome.html (a new Google player chooses a username; a failed Google sign-in says why). Which page it is: <body data-account-page>.
// The token of an email link is in the fragment (#token=...), so it never reaches a server log or a Referer; it is taken out of the address bar at once.
import { call, el, field, bgaField, openAccountDialog, setAccount } from './account.js';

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
const loginButton = (text = 'Log in') => { const b = el('button', { type: 'button' }, text); b.onclick = () => openAccountDialog('login'); return b; };

async function confirmPage() {
  const token = frag().get('token');
  if (!token) return say(err('This link is not complete. Open it again from the email.'), loginButton());
  say(p('Confirming your email address…'));
  try {
    const r = await call('email/confirm', { token });
    setAccount(r.account);
    say(p('Your email address is confirmed and you are logged in as ', el('b', {}, r.account.username), '.'), go('/adventure-playground', 'Go to the Adventure Playground'));
  } catch (e) {
    say(err(e.message), p('You can log in and ask for a new link there.'), loginButton());
  }
}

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
  not_logged_in: 'Log in first, then link Google from your profile.',
};

async function welcomePage() {
  const f = frag();
  if (f.get('error')) return say(err(GOOGLE_ERRORS[f.get('error')] || 'The Google sign-in did not work. Try again.'), loginButton('Log in or sign up'));
  let pending;
  try { pending = await call('google/pending'); } catch (e) {
    return say(err('This sign-in has expired. Start again with Continue with Google.'), loginButton('Log in or sign up'));
  }
  const u = field('Username', { autocomplete: 'username', required: true, maxLength: 40 });
  const btn = el('button', { type: 'submit' }, 'Continue');
  const msg = err(''); msg.hidden = true;
  const show = (t) => { msg.textContent = t; msg.hidden = !t; };
  const form = el('form', { className: 'acctform' }, u.row, btn, msg);
  say(p('Welcome! You are signing up with Google as ', el('b', {}, pending.email), '. Choose the name other players will see. If you play Ark Nova on Board Game Arena, the next step can copy your starting Elo from there with your BGA player id.'), form,
    el('p', { className: 'muted small' }, 'By creating an account you accept the ', el('a', { href: '/terms.html', target: '_blank', rel: 'noopener' }, 'terms and privacy notes'), '.'));
  u.input.focus();
  form.onsubmit = async (e) => {
    e.preventDefault(); btn.disabled = true; show('');
    try {
      const c = await call('check', { username: u.input.value });
      if (!c.available) throw new Error('That username is taken.');
      const choice = bgaField();
      const make = el('button', { type: 'submit' }, 'Create the account');
      const msg2 = err(''); msg2.hidden = true;
      const form2 = el('form', { className: 'acctform' }, choice.box, make, msg2);
      say(p('Username: ', el('b', {}, c.username)), form2);
      form2.onsubmit = async (e2) => {
        e2.preventDefault();
        const show2 = (t) => { msg2.textContent = t; msg2.hidden = !t; };
        make.disabled = true; show2('');
        try {
          const problem = await choice.problem();
          if (problem) throw new Error(problem);
          const r = await call('google/finish', { username: c.username, bga_player_id: choice.pick ?? null });
          setAccount(r.account);
          location.replace(r.next || '/adventure-playground');
        } catch (e3) { show2(e3.message); make.disabled = false; }
      };
    } catch (e1) { show(e1.message); btn.disabled = false; }
  };
}

({ confirm: confirmPage, reset: resetPage, welcome: welcomePage })[document.body.dataset.accountPage]?.();
