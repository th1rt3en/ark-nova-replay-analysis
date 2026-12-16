// [module] The admin page (web/admin.html, docs/casting_plan.md section 3): the holders of the account roles (admin, caster), grant / revoke, and the admins' audit log.
// The casters' requests (section 5): GET /api/casting/requests, POST /api/casting/registrations/<id>/approve | reject | revoke.
// GET /api/admin/roles, GET /api/admin/accounts?q= (the account picker), POST /api/admin/roles {account, role, action: grant | revoke}, GET /api/admin/audit. Everything is drawn as text (never innerHTML): names come from users.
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
    t.append(el('tr', {}, el('td', {}, when(r.at)), el('td', {}, r.actor), el('td', {}, r.action), el('td', {}, d.username || r.target_id), el('td', {}, d.role || (d.registration ? `${d.registration} for ${d.for}` : ''))));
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
  $('adminui').hidden = !admin;
  if (admin) { showTab(); load(); loadTournaments(); loadRequests(); loadUnlocks(); }
}

// The tabs: Roles (roles + their audit log), Casting (requests + the unlock log), Tournaments, Games. The open tab is kept in the address's hash.
const TABS = ['roles', 'casting', 'tournaments', 'games'];
function showTab(name = location.hash.slice(1)) {
  const tab = TABS.includes(name) ? name : 'roles';
  document.querySelectorAll('.admintabs [data-tab]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === tab)));
  document.querySelectorAll('.tabpanel').forEach((p) => { p.hidden = p.dataset.panel !== tab; });
}
document.querySelectorAll('.admintabs [data-tab]').forEach((b) => {
  b.onclick = () => { history.replaceState(null, '', '#' + b.dataset.tab); showTab(b.dataset.tab); };
});
addEventListener('hashchange', () => showTab());

// The account picker: GET /api/admin/accounts?q= as the admin types (confirmed accounts only); Grant sends the id of the account pickedAcc from the list.
let pickedAcc = null;                     // {account_id, username, roles} chosen from the list, or null
let found = [];
let foundAt = -1;
let asked = 0;
function showList(rows, text) {
  found = rows;
  foundAt = rows.length ? 0 : -1;
  const list = $('wholist');
  list.replaceChildren(...(rows.length ? rows.map((r, i) => {
    const li = el('li', { role: 'option', id: 'who-' + i }, el('span', {}, r.username), el('span', { className: 'pid' }, r.account_id), el('span', { className: 'proles' }, (r.roles || []).join(', ')));
    li.setAttribute('aria-selected', String(i === foundAt));
    li.onmousedown = (e) => { e.preventDefault(); choose(i); };
    return li;
  }) : [el('li', { className: 'none' }, `No confirmed account found "${text}".`)]));
  list.hidden = false;
  $('who').setAttribute('aria-expanded', 'true');
}
function hideList() { $('wholist').hidden = true; $('who').setAttribute('aria-expanded', 'false'); }
function mark() { [...$('wholist').children].forEach((li, i) => li.setAttribute('aria-selected', String(i === foundAt))); }
function choose(i) {
  pickedAcc = found[i] || null;
  if (pickedAcc) $('who').value = pickedAcc.username;
  hideList();
}
let timer = 0;
$('who').addEventListener('input', () => {
  pickedAcc = null;
  clearTimeout(timer);
  const text = $('who').value.trim();
  if (!text) { hideList(); return; }
  timer = setTimeout(async () => {
    const n = ++asked;
    try {
      const out = await call('GET', '/accounts?limit=10&q=' + encodeURIComponent(text));
      if (n === asked && $('who').value.trim() === text) showList(out.accounts, text);
    } catch (e) { if (n === asked) say(e.message); }
  }, 180);
});
$('who').addEventListener('keydown', (e) => {
  if ($('wholist').hidden || !found.length) return;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); foundAt = (foundAt + (e.key === 'ArrowDown' ? 1 : found.length - 1)) % found.length; mark(); }
  else if (e.key === 'Enter') { e.preventDefault(); choose(foundAt); }
  else if (e.key === 'Escape') hideList();
});
$('who').addEventListener('blur', () => setTimeout(hideList, 120));

$('grant').onsubmit = async (e) => {
  e.preventDefault();
  say('');
  if (!pickedAcc) { say('Pick an account from the list.'); $('who').focus(); return; }
  if (!confirm(`Give the role ${$('role').value} to ${pickedAcc.username} (${pickedAcc.account_id})?`)) return;
  try {
    const out = await call('POST', '/roles', { account: pickedAcc.account_id, role: $('role').value, action: 'grant' });
    say(out.status === 'held' ? 'That account holds the role already.' : '');
    $('who').value = '';
    pickedAcc = null;
    await load();
  } catch (err) { say(err.message); }
};
// ---- tournaments, series and matches (docs/casting_plan.md section 4)
async function api(method, path, body) {
  const res = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}
const tsay = (text) => { $('tmsg').textContent = text || ''; };
let picked = '';

function matchRow(m) {
  const cancel = el('button', { type: 'button', className: 'linkbtn' }, 'Cancel');
  cancel.onclick = async () => { if (!confirm(`Cancel ${m.id}?`)) return; try { await api('POST', `/matches/${m.id}/cancel`, {}); loadTournament(); } catch (e) { tsay(e.message); } };
  const reset = el('button', { type: 'button', className: 'linkbtn' }, 'Open again');
  reset.onclick = async () => { if (!confirm(`Open ${m.id} again? Its game stays in the history.`)) return; try { await api('POST', `/matches/${m.id}/reset`, {}); loadTournament(); } catch (e) { tsay(e.message); } };
  const acts = [];
  if (['open', 'waiting'].includes(m.status) && !m.series) acts.push(cancel);
  if (['started', 'starting'].includes(m.status)) acts.push(reset);
  const r = m.result;
  const res = r ? `${r.winner === null ? 'draw' : r.players[r.winner].username + ' won'} (${r.outcome})` : '';
  return el('tr', {}, el('td', {}, el('a', { href: '/match?id=' + encodeURIComponent(m.id) }, m.id)), el('td', {}, `${m.players.a.username} – ${m.players.b.username}`),
    el('td', {}, m.series ? `${m.series.id} game ${m.series.game_no}` : ''), el('td', {}, m.status), el('td', {}, m.time.at ? `${m.time.at}${m.time.agreed ? '' : ' (proposed)'}` : ''),
    el('td', {}, m.game_id || ''), el('td', {}, res), el('td', {}, ...acts));
}

async function loadTournament() {
  $('newmatch').hidden = !picked;
  if (!picked) { $('tlist').replaceChildren(); return; }
  try {
    const d = await api('GET', '/tournaments/' + encodeURIComponent(picked));
    const t = el('table');
    t.append(el('tr', {}, ...['Match', 'Players', 'Series', 'Status', 'Time (UTC)', 'Table', 'Result', ''].map((h) => el('th', {}, h))));
    for (const s of d.series) {
      const cancel = el('button', { type: 'button', className: 'linkbtn' }, `Cancel ${s.id}`);
      cancel.onclick = async () => { if (!confirm(`Cancel the series ${s.id}?`)) return; try { await api('POST', `/series/${s.id}/cancel`, {}); loadTournament(); } catch (e) { tsay(e.message); } };
      t.append(el('tr', {}, el('th', { colSpan: 8 }, `${s.id} ${s.format} ${s.label || ''} · ${s.score.a}-${s.score.b} · ${s.status}${s.winner ? ' · winner ' + s.winner : ''} `, s.status === 'open' ? cancel : '')));
      for (const m of s.matches) t.append(matchRow(m));
    }
    for (const m of d.matches) t.append(matchRow(m));
    $('tlist').replaceChildren(t);
  } catch (e) { tsay(e.message); }
}

async function loadTournaments() {
  try {
    const d = await api('GET', '/tournaments');
    const sel = $('tpick');
    sel.replaceChildren(el('option', { value: '' }, 'Choose a tournament'), ...d.tournaments.map((t) => el('option', { value: t.id }, `${t.id} ${t.name}`)));
    sel.value = picked;
    loadTournament();
  } catch (e) { tsay(e.status === 404 ? 'Tournaments are not available here.' : e.message); }
}
$('tpick').onchange = () => { picked = $('tpick').value; loadTournament(); };
$('newtour').onsubmit = async (e) => {
  e.preventDefault(); tsay('');
  try {
    const t = await api('POST', '/tournaments', { name: $('tname').value.trim(), settings: { first_player: $('tfirst').value, marine_worlds: $('tmw').checked } });
    picked = t.id; $('tname').value = ''; loadTournaments();
  } catch (err) { tsay(err.message); }
};
$('newmatch').onsubmit = async (e) => {
  e.preventDefault(); tsay('');
  const body = { a: $('pa').value.trim(), b: $('pb').value.trim(), label: $('plabel').value.trim() || null };
  try {
    if ($('pformat').value) await api('POST', `/tournaments/${encodeURIComponent(picked)}/series`, { ...body, format: $('pformat').value });
    else await api('POST', `/tournaments/${encodeURIComponent(picked)}/matches`, body);
    $('pa').value = $('pb').value = $('plabel').value = '';
    loadTournament();
  } catch (err) { tsay(err.message); }
};
// ---- the casters' requests (docs/casting_plan.md section 5)
const csay = (text) => { $('cmsg').textContent = text || ''; };
async function loadRequests() {
  try {
    const d = await api('GET', '/casting/requests');
    if (!d.requests.length) { $('reqs').replaceChildren(el('p', { className: 'empty' }, 'No requests.')); return; }
    const t = el('table');
    t.append(el('tr', {}, ...['Caster', 'For', 'Players', 'Asked (UTC)', 'State', 'Warnings', ''].map((h) => el('th', {}, h))));
    for (const r of d.requests) {
      const acts = [];
      const btn = (label, what, ask) => {
        const b = el('button', { type: 'button', className: 'linkbtn' }, label);
        b.onclick = async () => {
          if (ask && !confirm(ask)) return;
          csay('');
          try { await api('POST', `/casting/registrations/${encodeURIComponent(r.id)}/${what}`, {}); } catch (e) { csay(e.message); }
          loadRequests(); load();
        };
        return b;
      };
      if (!r.can_decide) acts.push(el('span', { className: 'muted' }, 'another admin decides'));
      else if (r.status === 'pending') acts.push(btn('Approve', 'approve'), ' ', btn('Reject', 'reject'));
      else acts.push(btn('Revoke', 'revoke', `Take ${r.caster}'s approval for ${r.for} back? An open caster view is closed.`));
      const target = el('a', { href: r.kind === 'match' ? '/match?id=' + encodeURIComponent(r.for) : '/api/series/' + encodeURIComponent(r.for) }, r.for);
      t.append(el('tr', {}, el('td', {}, r.caster), el('td', {}, target, r.kind === 'series' ? ' (series)' : ''), el('td', {}, r.players.join(' – ')),
        el('td', {}, when(r.requested_at)), el('td', {}, r.status), el('td', {}, r.warnings.join(' ')), el('td', {}, ...acts)));
    }
    $('reqs').replaceChildren(t);
  } catch (e) { $('reqs').textContent = e.message; }
}
// ---- the caster view's unlock attempts (docs/casting_plan.md section 6)
async function loadUnlocks() {
  try {
    const d = await api('GET', '/casting/attempts');
    if (!d.rows.length) { $('unlocks').replaceChildren(el('p', { className: 'empty' }, 'Nothing yet.')); return; }
    const t = el('table');
    t.append(el('tr', {}, ...['When (UTC)', 'Account', 'Table', 'What', 'Reason', 'Address', ''].map((h) => el('th', {}, h))));
    for (const r of d.rows) {
      const acts = [];
      if (r.outcome === 'locked' && r.account_id) {
        const b = el('button', { type: 'button', className: 'linkbtn' }, 'Clear the lock');
        b.onclick = async () => {
          $('lmsg').textContent = '';
          try { await api('POST', '/casting/locks/clear', { account: r.account_id, game: r.game_id }); } catch (e) { $('lmsg').textContent = e.message; }
          loadUnlocks();
        };
        acts.push(b);
      }
      t.append(el('tr', {}, el('td', {}, when(r.at)), el('td', {}, r.username || '(not logged in)'), el('td', {}, r.game_id), el('td', {}, r.outcome), el('td', {}, r.reason),
        el('td', { className: 'count' }, r.address), el('td', {}, ...acts)));
    }
    $('unlocks').replaceChildren(t);
  } catch (e) { $('unlocks').textContent = e.message; }
}
$('loginbtn').onclick = () => { const b = document.querySelector('#acctbar button'); if (b) b.click(); };
document.addEventListener('account-changed', setAccount);
setAccount();
