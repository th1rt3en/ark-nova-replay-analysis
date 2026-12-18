// [module] The account settings of the logged-in player (web/account-settings.html, owner 2026-12-18; it was the Account section and the deletion of the own profile):
// the email, the password and Google (account-settings.js `mountSettings`), then the way to delete the account (POST /api/auth/delete).
import { openAccountDialog } from './account.js';
import { mountSettings } from './account-settings.js';
const $ = (id) => document.getElementById(id);
let mounted = false;

async function draw() {
  const me = await fetch('/api/auth/me', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (!me || !me.account) {
    $('page').hidden = true; $('msg').hidden = false; $('msg').replaceChildren();
    if (!me) { $('msg').textContent = 'Accounts are not available here.'; return; }
    const b = document.createElement('button'); b.type = 'button'; b.className = 'linkbtn'; b.textContent = 'Log in'; b.onclick = () => openAccountDialog('login');
    $('msg').append(b, document.createTextNode(' to change your account settings.'));
    mounted = false; return;
  }
  $('msg').hidden = true; $('page').hidden = false;
  if (mounted) return;
  mounted = true;
  $('acctsettings').replaceChildren();
  const s = await mountSettings($('acctsettings'));
  $('acctbox').hidden = !s;
  import('./timeslots.js').then(async (m) => { if (await m.mountTimesEditor($('times'))) $('timesbox').hidden = false; }).catch(() => {});          // (your default play times: the tournament scheduler, Thong 2026-12-18; it was on the own profile)
  const noPassword = s && !s.has_password;                                         // an account made with Google confirms the deletion with its username
  if (noPassword) { $('delpw').type = 'text'; $('delpw').placeholder = 'Type your username'; $('delpw').autocomplete = 'off'; $('delpw').ariaLabel = 'Your username'; }
  $('delform').onsubmit = async (e) => {
    e.preventDefault();
    const r = await fetch('/api/auth/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(noPassword ? { confirm: $('delpw').value } : { password: $('delpw').value }) });
    if (r.ok) { location.href = '/adventure-playground'; return; }
    $('delmsg').textContent = (await r.json().catch(() => ({}))).message || 'The account could not be deleted.';
  };
}
document.addEventListener('account-changed', () => draw());
draw();
