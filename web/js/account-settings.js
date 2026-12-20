// The Account section of the own profile page (docs/email_sso_plan.md 3.4): the email address (change it: a link goes to the new one), the password (set or change it:
// the other devices are logged out) and Google (link or unlink; unlinking needs a password, so the account keeps a way in).
import { call, el, field, googleUrl } from './account.js';

export async function mountSettings(root, { refresh = () => location.reload(), returnTo } = {}) {
  let s;
  try { s = await call('account'); } catch (e) { return null; }
  const row = (...k) => el('div', { className: 'acctrow' }, ...k);
  const msg = () => { const m = el('p', { className: 'small', role: 'alert' }); m.hidden = true; return m; };
  const tell = (m, text, bad) => { m.textContent = text; m.hidden = !text; m.className = 'small' + (bad ? ' acctmsg' : ''); };

  // ---- email
  const emailBox = el('div', { className: 'acctsection' }, el('h3', {}, 'Email'));
  const em = msg();
  const change = el('button', { type: 'button', className: 'linkbtn' }, 'Change');
  emailBox.append(row(el('span', {}, s.email || '(none)', s.email && !s.email_confirmed ? ' (not confirmed)' : ''), s.has_password ? change : ''), em);
  if (!s.has_password) emailBox.append(el('p', { className: 'muted small' }, 'Set a password first to change the address.'));
  change.onclick = () => {
    const ne = field('New email address', { type: 'email', autocomplete: 'email', required: true, maxLength: 254 });
    const pw = field('Your password', { type: 'password', autocomplete: 'current-password', required: true });
    const go = el('button', { type: 'submit' }, 'Send a link to the new address');
    const form = el('form', { className: 'acctform' }, ne.row, pw.row, go);
    change.hidden = true;
    emailBox.insertBefore(form, em);
    form.onsubmit = async (e) => {
      e.preventDefault(); go.disabled = true; tell(em, '');
      try {
        await call('email', { email: ne.input.value, password: pw.input.value });
        form.remove();
        tell(em, `We sent a link to ${ne.input.value}. The address changes when you open it (within 24 hours).`);
      } catch (err) { tell(em, err.message, true); go.disabled = false; }
    };
    ne.input.focus();
  };

  // ---- password
  const pwBox = el('div', { className: 'acctsection' }, el('h3', {}, 'Password'));
  const pm = msg();
  const cur = s.has_password ? field('Current password', { type: 'password', autocomplete: 'current-password', required: true }) : null;
  const p1 = field(s.has_password ? 'New password (at least 10 characters)' : 'Password (at least 10 characters)', { type: 'password', autocomplete: 'new-password', required: true, minLength: 10 });
  const p2 = field('Repeat it', { type: 'password', autocomplete: 'new-password', required: true });
  const pgo = el('button', { type: 'submit' }, s.has_password ? 'Change the password' : 'Set a password');
  const pform = el('form', { className: 'acctform' }, ...(cur ? [cur.row] : []), p1.row, p2.row, pgo);
  pwBox.append(el('p', { className: 'muted small' }, s.has_password ? 'Every other device logged in to your account is logged out.' : 'Your account has no password: you log in with Google. A password lets you log in without it.'), pform, pm);
  pform.onsubmit = async (e) => {
    e.preventDefault(); tell(pm, '');
    if (p1.input.value !== p2.input.value) return tell(pm, 'The two passwords differ.', true);
    pgo.disabled = true;
    try {
      await call('password', { current: cur ? cur.input.value : null, password: p1.input.value });
      pform.reset(); tell(pm, 'Done. We sent an email to tell you about it.');
      if (!s.has_password) setTimeout(refresh, 900);
    } catch (err) { tell(pm, err.message, true); }
    pgo.disabled = false;
  };

  // ---- Google
  const gBox = el('div', { className: 'acctsection' }, el('h3', {}, 'Google'));
  const gm = msg();
  if (s.google) {
    const un = el('button', { type: 'button', className: 'linkbtn' }, 'Unlink');
    gBox.append(row(el('span', {}, 'Linked: ', el('b', {}, s.google.email)), un), gm);
    un.onclick = async () => {
      un.disabled = true; tell(gm, '');
      try { await call('google/unlink', {}); refresh(); } catch (err) { tell(gm, err.message, true); un.disabled = false; }
    };
  } else if (s.google_available) {
    gBox.append(row(el('span', { className: 'muted' }, 'Not linked. Link it to log in with one click.'), el('a', { href: googleUrl('link', returnTo), className: 'acctgoogle' }, 'Link Google')), gm);
  } else gBox.hidden = true;

  root.replaceChildren(emailBox, pwBox, gBox);
  return s;
}
