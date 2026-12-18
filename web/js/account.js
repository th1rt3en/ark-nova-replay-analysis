// The account widget: "Log in / Sign up" or the player's name and rating, on every page that includes this module (docs/accounts_plan.md).
// It asks GET /api/auth/me and shows nothing when the accounts are not switched on (404).
import { localDate } from '/js/localtime.js';
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };

async function call(path, body) {
  const res = await fetch('/api/auth/' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status, code: data.status });
  return data;
}

const bar = el('div', { id: 'acctbar' });
const dlg = el('dialog', { id: 'acctdlg', className: 'acctdlg' });
let account = null;
const movebar = document.querySelector('body.viewer .movebar');                  // the viewer pages (mini games): the widget is a pill at the right end of the top row, not a box over it
if (movebar) { bar.classList.add('inmovebar'); movebar.append(bar); }

function renderBar() {
  bar.replaceChildren();
  if (account) {
    const me = el('a', { className: 'acctname', href: '/profile.html?id=' + encodeURIComponent(account.id), title: 'Your profile' }, account.username);
    bar.append(me, el('span', { className: 'muted small acctrating' }, ` rating ${account.rating}`));
    const out = el('button', { type: 'button', className: 'linkbtn' }, 'Log out');
    out.onclick = async () => { await call('logout', {}).catch(() => {}); account = null; window.arkAccount = null; renderBar(); document.dispatchEvent(new CustomEvent('account-changed', { detail: null })); };
    bar.append(out);
  } else {
    const b = el('button', { type: 'button', ariaLabel: 'Log in / Sign up' }, 'Log in / Sign up');
    b.onclick = () => open('login');
    bar.append(b);
  }
}

// the two pictures of the eye button of a password field: the password is hidden (click to show it) / shown (click to hide it)
const EYE = '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const EYE_OFF = '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/><path d="M3 3l18 18"/></svg>';
function field(label, props) {
  const input = el('input', { className: 'acctinput', ...props });
  if (props.type !== 'password') return { input, row: el('label', { className: 'acctfield' }, label, input) };
  const eye = el('button', { type: 'button', className: 'acctpweye', tabIndex: -1, ariaLabel: 'Show password' });
  eye.innerHTML = EYE;
  eye.onclick = () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    eye.innerHTML = show ? EYE_OFF : EYE;
    eye.ariaLabel = show ? 'Hide password' : 'Show password';
    input.focus();
  };
  return { input, row: el('label', { className: 'acctfield' }, label, el('span', { className: 'acctpw' }, input, eye)) };
}

function open(view) {
  show(view);
  if (!dlg.open) dlg.showModal();
}

function frame(title, ...parts) {
  const msg = el('p', { className: 'acctmsg', role: 'alert', hidden: true });
  const close = el('button', { type: 'button', className: 'linkbtn', title: 'Close' }, 'Close');
  close.onclick = () => dlg.close();
  dlg.replaceChildren(el('div', { className: 'accthead' }, el('h2', {}, title), close), ...parts, msg);
  return (text) => { msg.textContent = text; msg.hidden = !text; };
}

async function run(button, say, fn) {
  button.disabled = true; say('');
  try { await fn(); } catch (e) { say(e.message); } finally { button.disabled = false; }
}

function done() {
  window.arkAccount = account;
  renderBar();
  document.dispatchEvent(new CustomEvent('account-changed', { detail: account }));
}

function show(view, arg) {
  if (view === 'login') return showLogin(arg);
  if (view === 'signup') return showSignup();
  if (view === 'forgot') return showForgot();
}

function links(...pairs) {
  return el('p', { className: 'small acctlinks' }, ...pairs.flatMap(([text, v], i) => {
    const a = el('button', { type: 'button', className: 'linkbtn' }, text);
    a.onclick = () => show(v);
    return i ? [' · ', a] : [a];
  }));
}

// What the server offers: Turnstile's site key, Continue with Google, email sending (GET /api/auth/config, asked once).
let cfgPromise = null;
export function authConfig() {
  if (!cfgPromise) cfgPromise = call('config').catch(() => ({ turnstile_site_key: '', google: false, email: false }));
  return cfgPromise;
}

// "Continue with Google": the server runs the sign-in (docs/email_sso_plan.md 3.3) and sends the player back to this page.
export function googleUrl(mode = 'login', next = location.pathname + location.search) {
  return '/api/auth/google/start?' + new URLSearchParams({ origin: location.origin, next, mode });
}

const GOOGLE_G = '<svg viewBox="0 0 48 48" width="20" height="20" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.6 5.4 2.6 13.3l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z"/><path fill="#4285F4" d="M46.1 24.6c0-1.6-.1-3.1-.4-4.6H24v9h12.4c-.5 2.9-2.1 5.3-4.6 7l7.1 5.5c4.2-3.9 7.2-9.6 7.2-16.9z"/><path fill="#FBBC05" d="M10.5 28.6c-.5-1.4-.8-3-.8-4.6s.3-3.2.8-4.6l-7.9-6.1C.9 16.6 0 20.2 0 24s.9 7.4 2.6 10.7l7.9-6.1z"/><path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.1-5.5c-2 1.4-4.6 2.2-8.8 2.2-6.3 0-11.6-4.1-13.5-9.8l-7.9 6.1C6.6 42.6 14.6 48 24 48z"/></svg>';
function googleButton(cfg, label) {
  if (!cfg.google) return '';
  const b = el('a', { className: 'acctgoogle', href: googleUrl() });
  b.innerHTML = GOOGLE_G;
  b.append(label);
  return el('div', { className: 'acctalt' }, b, el('p', { className: 'muted small acctor' }, 'or'));
}

// The Turnstile check (only when the server has a site key): the script is loaded when a form needs it.
function loadTurnstile() {
  if (window.turnstile) return Promise.resolve();
  return new Promise((ok, fail) => {
    const s = document.createElement('script'); s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'; s.async = true; s.onload = ok; s.onerror = fail; document.head.append(s);
  });
}
function turnstileIn(box, cfg, say) {
  const st = { token: null };
  if (cfg.turnstile_site_key) loadTurnstile().then(() => window.turnstile.render(box, { sitekey: cfg.turnstile_site_key, callback: (t) => { st.token = t; }, 'expired-callback': () => { st.token = null; } })).catch(() => say('The check that you are not a robot could not be loaded.'));
  return st;
}

async function showLogin(prefill) {
  const cfg = await authConfig();
  const u = field('Username or email', { autocomplete: 'username', required: true, value: prefill || '' }), p = field('Password', { type: 'password', autocomplete: 'current-password', required: true });
  const go = el('button', { type: 'submit' }, 'Log in');
  const extra = el('div', { className: 'acctextra' });
  const form = el('form', { className: 'acctform' }, u.row, p.row, go, extra);
  const say = frame('Log in', googleButton(cfg, 'Continue with Google'), form, links(['Create an account', 'signup'], ['Forgot your password?', 'forgot']));
  form.onsubmit = (e) => {
    e.preventDefault(); extra.replaceChildren();
    run(go, say, async () => {
      try {
        account = (await call('login', { username: u.input.value, password: p.input.value })).account;
      } catch (err) {
        if (err.code === 'email_unconfirmed' && u.input.value.trim()) {              // the email is not confirmed yet: offer the link again
          const again = el('button', { type: 'button', className: 'linkbtn' }, 'Send the confirmation email again');
          again.onclick = () => run(again, say, async () => { await call('email/resend', { username: u.input.value }); say(''); extra.replaceChildren(el('p', { className: 'small' }, 'Sent. Look in your inbox (and the spam folder) for the link.')); });
          extra.replaceChildren(again);
        }
        throw err;
      }
      dlg.close(); done();
    });
  };
  (prefill ? p : u).input.focus();
}

async function showSignup() {
  const cfg = await authConfig();
  const u = field('Username', { autocomplete: 'username', required: true, maxLength: 40 });
  const go = el('button', { type: 'submit' }, 'Continue');
  const form = el('form', { className: 'acctform' }, u.row, go);
  const say = frame('Create an account', googleButton(cfg, 'Sign up with Google'),
    el('p', { className: 'muted small' }, 'Choose the name other players will see. If you play Ark Nova on Board Game Arena, the next step can copy your starting Elo from there with your BGA player id.'), form, links(['I already have an account', 'login']));
  form.onsubmit = (e) => { e.preventDefault(); run(go, say, async () => { const c = await call('check', { username: u.input.value }); if (!c.available) throw new Error('That username is taken.'); await showChoice(c); }); };
  u.input.focus();
}

// The BGA player id of a new player (optional, owner 2026-12-18: asked by id, no longer matched by the username): typed or pasted as the profile address,
// looked up (POST /api/auth/bga) to show whose id it is, and confirmed with "This is me". Shared with the Google welcome page (account-pages.js).
export function bgaField() {
  const f = field('BGA player id (optional)', { autocomplete: 'off', maxLength: 200, placeholder: 'e.g. 89107474, or the link to your BGA profile' });
  const found = el('div', { className: 'acctbga', hidden: true });
  const st = { pick: null, value: '', player: null, me: null };
  const box = el('div', { className: 'acctchoice' },
    el('p', {}, 'Do you play Ark Nova on Board Game Arena? Give your BGA player id and your starting rating is copied from your BGA Elo. Leave it empty to start as a new player (rating 0).'),
    f.row, el('p', { className: 'muted small' }, 'To find it, open your profile on boardgamearena.com: the id is the number at the end of the address (boardgamearena.com/player?id=89107474). You can paste the whole address.'), found);
  async function lookUp() {
    const v = f.input.value.trim();
    if (v === st.value) return;
    st.value = v; st.player = null; st.pick = null; st.error = '';
    if (!v) { found.hidden = true; return; }
    found.hidden = false; found.replaceChildren(el('p', { className: 'muted small' }, 'Looking it up...'));
    try {
      const pl = await call('bga', { bga_player_id: v });
      if (st.value !== v) return;                                       // (typed on meanwhile)
      st.player = pl;
      const facts = `Elo ${pl.elo} · ${pl.games} games · last game ${localDate(pl.last_game_at) || 'unknown'}`;
      if (!pl.available) { st.error = 'An account already uses that BGA player id.'; found.replaceChildren(el('p', { className: 'acctwarn' }, `BGA player ${pl.name} (${facts}) already has an account here.`)); return; }
      st.me = el('input', { type: 'checkbox' });
      st.me.onchange = () => { st.pick = st.me.checked ? pl.bga_player_id : null; };
      found.replaceChildren(el('label', { className: 'acctopt' }, st.me, el('span', {}, 'This is me: ', el('b', {}, pl.name), ` · ${facts}`)),
        el('p', { className: 'acctwarn' }, 'This BGA player id sets your starting Elo, once: it cannot be changed afterwards. Give only your own.'));
    } catch (e) {
      if (st.value !== v) return;
      st.error = e.message; found.replaceChildren(el('p', { className: 'acctwarn' }, e.message));
    }
  }
  f.input.addEventListener('change', lookUp);
  f.input.addEventListener('blur', lookUp);
  st.box = box;
  // '' when the form can go on; else what to tell the player (an id typed but not found, taken, or not confirmed)
  st.problem = async () => {
    await lookUp();
    if (!st.value) return '';
    if (st.error) return st.error;
    if (!st.pick) return `Tick "This is me" to use BGA player ${st.player ? st.player.name : st.value}, or empty the BGA player id.`;
    return '';
  };
  return st;
}

async function showChoice(c) {
  const cfg = await authConfig();
  const choice = bgaField();
  const m = field('Email address', { type: 'email', autocomplete: 'email', required: true, maxLength: 254 });
  const p1 = field('Password (at least 10 characters)', { type: 'password', autocomplete: 'new-password', required: true, minLength: 10 });
  const p2 = field('Repeat the password', { type: 'password', autocomplete: 'new-password', required: true });
  const go = el('button', { type: 'submit' }, 'Create the account');
  const terms = el('p', { className: 'muted small' }, 'By creating an account you accept the ', el('a', { href: '/terms.html', target: '_blank', rel: 'noopener' }, 'terms and privacy notes'), '.');
  const ts = el('div', { className: 'acctts' });
  const form = el('form', { className: 'acctform' }, choice.box, m.row, el('p', { className: 'muted small' }, 'We send a link to confirm it, and use it only for your account (a forgotten password, a change of address). It is never shown to anyone.'),
    p1.row, p2.row, ts, terms, go);
  const say = frame(`Create an account: ${c.username}`, form, links(['Back', 'signup']));
  const check = turnstileIn(ts, cfg, say);
  form.onsubmit = (e) => {
    e.preventDefault();
    if (p1.input.value !== p2.input.value) return say('The two passwords differ.');
    if (cfg.turnstile_site_key && !check.token) return say('Please complete the check that you are not a robot.');
    run(go, say, async () => {
      const problem = await choice.problem();
      if (problem) throw new Error(problem);
      const r = await call('register', { username: c.username, email: m.input.value, password: p1.input.value, bga_player_id: choice.pick ?? null, turnstile_token: check.token });
      showCheckInbox(m.input.value, c.username, r.email_sent);
    });
  };
}

function showCheckInbox(email, username, sent) {
  const again = el('button', { type: 'button' }, 'Send it again');
  const ok = el('button', { type: 'button', className: 'linkbtn' }, 'Close');
  ok.onclick = () => dlg.close();
  const say = frame('Check your email', el('p', {}, sent ? 'We sent a link to ' : 'Your account is made, but the email to ', el('b', {}, email),
    sent ? '. Open it to confirm the address: that logs you in. The link works for 24 hours (look in the spam folder too).' : ' could not be sent just now. Try "Send it again" in a minute.'),
    el('div', { className: 'acctform' }, again, ok));
  again.onclick = () => run(again, say, async () => { await call('email/resend', { username }); say('Sent again.'); });
}

async function showForgot() {
  const cfg = await authConfig();
  const u = field('Username or email', { autocomplete: 'username', required: true });
  const ts = el('div', { className: 'acctts' });
  const go = el('button', { type: 'submit' }, 'Send me a link');
  const form = el('form', { className: 'acctform' }, u.row, ts, go);
  const say = frame('Forgot your password?', el('p', { className: 'muted small' }, 'We email a link to choose a new password to the address of the account.' + (cfg.google ? ' An account made with Google can also just use Continue with Google.' : '')), form, links(['Back to log in', 'login']));
  const check = turnstileIn(ts, cfg, say);
  form.onsubmit = (e) => {
    e.preventDefault();
    if (cfg.turnstile_site_key && !check.token) return say('Please complete the check that you are not a robot.');
    run(go, say, async () => {
      await call('forgot', { username: u.input.value, turnstile_token: check.token });
      frame('Look in your inbox', el('p', {}, 'If an account with a confirmed email matches, we sent it a link to choose a new password. The link works for 30 minutes (look in the spam folder too).'), links(['Back to log in', 'login']));
    });
  };
  u.input.focus();
}

export { call, el, field, done as accountChanged };
export function openAccountDialog(view = 'login') { open(view); }
export function setAccount(a) { account = a; done(); }

async function init() {
  try {
    const me = await call('me');
    account = me.account;
  } catch (e) { return; }                                // the accounts are off on this server: no widget
  window.arkAccountsEnabled = true; window.arkAccount = account;
  if (!movebar) document.body.append(bar);                    // (on a viewer page the widget is already in the move bar)
  document.body.append(dlg);
  renderBar();
  document.dispatchEvent(new CustomEvent('account-changed', { detail: account }));
}
init();
