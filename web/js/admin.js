// [module] The admin page (web/admin.html, docs/casting_plan.md section 3): the holders of the account roles (admin, caster), grant / revoke, and the admins' audit log.
// GET /api/admin/roles, POST /api/admin/roles {account, role, action: grant | revoke}, GET /api/admin/audit. Everything is drawn as text (never innerHTML): names come from users.
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };

async function call(method, path, body) {
  const res = await fetch('/api/admin' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}
const say = (text) => { $('msg').textContent = text || ''; };
const when = (iso) => (iso || '').replace('T', ' ').slice(0, 16);

function renderHolders(rows) {
  if (!rows.length) { $('holders').replaceChildren(el('p', { className: 'empty' }, 'Nobody holds a role.')); return; }
  const t = el('table');
  t.append(el('tr', {}, ...['Account', 'Id', 'Role', 'Granted', 'By', ''].map((h) => el('th', {}, h))));
  for (const r of rows) {
    const revoke = el('button', { type: 'button', className: 'linkbtn' }, 'Revoke');
    revoke.onclick = async () => {
      if (!confirm(`Take the role ${r.role} from ${r.username}?`)) return;
      say('');
      try { await call('POST', '/roles', { account: r.account_id, role: r.role, action: 'revoke' }); await load(); } catch (e) { say(e.message); }
    };
    t.append(el('tr', {}, el('td', {}, r.username), el('td', { className: 'count' }, r.account_id), el('td', {}, r.role), el('td', {}, when(r.granted_at)), el('td', {}, r.granted_by_name), el('td', {}, revoke)));
  }
  $('holders').replaceChildren(t);
}

function renderAudit(rows) {
  if (!rows.length) { $('audit').replaceChildren(el('p', { className: 'empty' }, 'Nothing yet.')); return; }
  const t = el('table');
  t.append(el('tr', {}, ...['When (UTC)', 'Who', 'What', 'Account', 'Detail'].map((h) => el('th', {}, h))));
  for (const r of rows) {
    const d = r.detail || {};
    t.append(el('tr', {}, el('td', {}, when(r.at)), el('td', {}, r.actor), el('td', {}, r.action), el('td', {}, d.username || r.target_id), el('td', {}, d.role || '')));
  }
  $('audit').replaceChildren(t);
}

async function load() {
  try {
    const [h, a] = await Promise.all([call('GET', '/roles'), call('GET', '/audit?limit=200')]);
    renderHolders(h.holders);
    renderAudit(a.rows);
  } catch (e) { $('holders').textContent = e.message; }
}

async function setAccount() {
  const me = await fetch('/api/auth/me', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const acc = me && me.account;
  const admin = !!(acc && (acc.roles || []).includes('admin'));
  $('login').hidden = !!acc || !me;
  $('denied').hidden = !acc || admin;
  $('roles').hidden = $('auditbox').hidden = !admin;
  if (admin) load();
}

$('grant').onsubmit = async (e) => {
  e.preventDefault();
  say('');
  try {
    const out = await call('POST', '/roles', { account: $('who').value.trim(), role: $('role').value, action: 'grant' });
    say(out.status === 'held' ? 'That account holds the role already.' : '');
    $('who').value = '';
    await load();
  } catch (err) { say(err.message); }
};
$('loginbtn').onclick = () => { const b = document.querySelector('#acctbar button'); if (b) b.click(); };
document.addEventListener('account-changed', setAccount);
setAccount();
