import { editSettings } from '/js/admin_wizard.js';
// [module] The admin page (web/admin.html, docs/casting_plan.md section 3): the holders of the account roles (admin, caster), grant / revoke, and the admins' audit log.
// The casters' requests (section 5): GET /api/casting/requests, POST /api/casting/registrations/<id>/approve | reject | revoke.
// The Games tab: GET /api/admin/games/<id> and its POSTs (see below). GET /api/admin/roles, GET /api/admin/accounts?q= (the account picker), POST /api/admin/roles {account, role, action: grant | revoke}, GET /api/admin/audit. Everything is drawn as text (never innerHTML): names come from users.
import { fromLocalInput, timeCell, toLocalInput } from '/js/localtime.js';
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };

async function call(method, path, body) {
  const res = await fetch('/api/admin' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}
// A question in a window of the page (no browser pop-ups): `ask({title, text, fields, go, danger, run})`. A field is {key, label, type: text | number | time | check | choice | list, options
// ([[value, text], ...] or a function of the values so far), value, required, when(values)}. `run(values)` does the work: its error stays in the window, which closes once it is
// done. Answers the values, or null (Cancel, Escape).
const REASON = { key: 'reason', label: 'Reason', type: 'text', required: true };
const PUBLIC = { key: 'public', label: 'Show the reason on the public pages', type: 'check' };
function ask({ title, text = '', fields = [], go = 'OK', danger = false, run = null }) {
  return new Promise((done) => {
    let answer = null;
    const got = () => Object.fromEntries(rows.map((r) => [r.f.key, r.get()]));
    const rows = fields.map((f, i) => {
      const id = 'ask-' + i;
      if (f.type === 'choice') {
        const radios = f.options.map(([v, t]) => { const r = el('input', { type: 'radio', name: id, value: v, checked: v === f.value }); return [r, el('label', { className: 'askopt' }, r, t)]; });
        const box = el('fieldset', {}, el('legend', {}, f.label), ...radios.map((x) => x[1]));
        return { f, box, get: () => (radios.find(([r]) => r.checked) || [{ value: '' }])[0].value };
      }
      const input = el('input', { id, type: { check: 'checkbox', time: 'datetime-local', number: 'number' }[f.type] || 'text', autocomplete: 'off' });
      if (f.type === 'check') { input.checked = !!f.value; return { f, box: el('label', { className: 'askopt' }, input, f.label), get: () => input.checked }; }
      input.value = f.value ?? '';
      if (f.type === 'number') { if (f.min !== undefined) input.min = f.min; if (f.max !== undefined) input.max = f.max; input.step = f.step || '1'; } else if (f.type !== 'time') input.maxLength = f.max || 80;
      const box = el('label', {}, f.label, input);
      if (f.type === 'list') { const l = el('datalist', { id: id + 'l' }, ...f.options.map((v) => el('option', { value: v }))); input.setAttribute('list', l.id); box.append(l); }
      return { f, box, get: () => input.value.trim() };
    });
    const note = el('p', { className: 'askerr' }), ok = el('button', { type: 'submit', className: danger ? 'danger' : 'go' }, go), no = el('button', { type: 'button' }, 'Cancel');
    note.setAttribute('role', 'alert');
    const form = el('form', { noValidate: true }, el('h2', {}, title), ...(text ? [el('p', {}, text)] : []), ...rows.map((r) => r.box), note, el('div', { className: 'askbtns' }, no, ok));
    const dlg = el('dialog', { className: 'askdlg' }, form);
    const show = () => { const v = got(); for (const r of rows) r.box.hidden = !!(r.f.when && !r.f.when(v)); };
    form.oninput = form.onchange = show;
    no.onclick = () => dlg.close();
    form.onsubmit = async (e) => {
      e.preventDefault();
      const v = got(), miss = rows.find((r) => !r.box.hidden && r.f.required && v[r.f.key] === '');
      if (miss) { note.textContent = `${miss.f.label}: this is needed.`; const n = miss.box.querySelector('input'); if (n) n.focus(); return; }
      if (run) { note.textContent = ''; ok.disabled = true; try { await run(v); } catch (err) { note.textContent = err.message; ok.disabled = false; return; } }
      answer = v; dlg.close();
    };
    dlg.onclose = () => { dlg.remove(); done(answer); };
    show();
    document.querySelector('main').append(dlg);
    dlg.showModal();
    const first = form.querySelector('label:not([hidden]) input, fieldset:not([hidden]) input');
    (first || ok).focus();
  });
}
const sure = async (title, go = 'Yes', danger = false) => !!(await ask({ title, go, danger }));
const say = (text) => { $('msg').textContent = text || ''; };
const when = (iso) => timeCell(iso);                                // (the reader's local time, docs/tournament_revamp_plan.md section 8)

function renderHolders(rows) {
  holderRows = rows;
  const start = updatePages(rows.length, 'holder-pages');
  if (!rows.length) { $('holders').replaceChildren(el('p', { className: 'empty' }, 'Nobody holds a role.')); return; }
  const t = el('table');
  t.append(el('tr', {}, ...['Account', 'Role', 'Granted by', 'Granted on', 'Actions'].map((h) => el('th', {}, h))));
  for (const r of rows.slice(start, start + pageSizes['holder-pages'])) {
    const revoke = el('button', { type: 'button', className: 'danger' }, 'Revoke');
    revoke.onclick = async () => {
      if (!await sure(`Take the role ${r.role} from ${r.username}?`)) return;
      say('');
      try { await call('POST', '/roles', { account: r.account_id, role: r.role, action: 'revoke' }); await Promise.all([load(), loadDirectory()]); $('msg').focus({preventScroll:true}); } catch (e) { say(e.message); }
    };
    t.append(el('tr', {}, el('td', {}, el('strong', {}, r.username), el('small', { className: 'account-id' }, r.account_id)), el('td', {}, badge(r.role)), el('td', {}, r.granted_by_name), el('td', {}, when(r.granted_at)), el('td', {}, revoke)));
  }
  $('holders').replaceChildren(t);
}

function renderAudit(all) {
  const rows = all.filter((r) => !String(r.action).startsWith('game_'));       // (the games' lines are in the Games tab)
  renderGameAudit(all.filter((r) => String(r.action).startsWith('game_')));
  if (!rows.length) { $('audit').replaceChildren(el('p', { className: 'empty' }, 'Nothing yet.')); return; }
  const t = el('table');
  t.append(el('tr', {}, ...['Date', 'Who', 'What', 'Account', 'Detail'].map((h) => el('th', {}, h))));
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
  if (!admin) {
    directoryRequest++;
    clearTimeout(directoryTimer);
    $('wizard').close();
    $('role-audit').close();
    for (const id of ['holders', 'directory-users', 'audit']) $(id).replaceChildren();
  }
  if (admin) { showTab(); load(); loadDirectory(); loadTournaments(); loadRequests(); loadUnlocks(); }
}

// The tabs: Roles (roles + their audit log), Casting (requests + the unlock log), Tournaments, Games. The address's hash keeps the open tab, the tournament and its section
// (#tournaments/TR5/stages), so a reload comes back to it.
const TABS = ['roles', 'casting', 'tournaments', 'games'];
function showTab() {
  const [name, id, section] = location.hash.slice(1).split('/');
  const tab = TABS.includes(name) ? name : 'roles';
  for (const link of document.querySelectorAll('.tabs a')) {
    if (link.hash === '#' + tab) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  document.querySelectorAll('.tabpanel').forEach((p) => { p.hidden = p.dataset.panel !== tab; });
  if (tab === 'tournaments' && id) { picked = decodeURIComponent(id); openAt = section || ''; } else keepPlace();
}
addEventListener('hashchange', () => { const was = picked; showTab(); if (picked !== was) { seedInfo = null; $('tpick').value = picked; loadTournament(); } else if (openAt !== null) openSection(openAt); });

const pageSizes = {'holder-pages': 8, 'directory-pages': 20};
const pages = {'holder-pages': 0, 'directory-pages': 0};

function updatePages(total, id) {
  const bar = $(id);
  const size = pageSizes[id];
  const last = Math.max(0, Math.ceil(total / size) - 1);
  const page = pages[id] = Math.min(last, Math.max(0, pages[id]));
  const start = page * size;
  bar.hidden = last === 0;
  bar.querySelector('[role=status]').textContent = total
    ? (start + 1) + '–' + Math.min(total, start + size) + ' of ' + total.toLocaleString()
    : '0 results';
  bar.querySelector('[data-step="-1"]').disabled = page === 0;
  bar.querySelector('[data-step="1"]').disabled = page === last;
  const visible = new Set([0, last]);
  const startPage = Math.max(0, Math.min(page - 1, last - 2));
  for (let index = startPage; index <= Math.min(last, startPage + 2); index++) visible.add(index);
  const numbers = [];
  let previous = -1;
  for (const index of [...visible].sort((a, b) => a - b)) {
    if (index > previous + 1) {
      const gap = el('span', {className:'page-gap'}, '…');
      gap.setAttribute('aria-hidden', 'true');
      numbers.push(gap);
    }
    const number = el('button', {className:'secondary'}, String(index + 1));
    number.type = 'button';
    number.dataset.page = index;
    number.setAttribute('aria-label', 'Page ' + (index + 1));
    if (index === page) number.setAttribute('aria-current', 'page');
    numbers.push(number);
    previous = index;
  }
  bar.querySelector('.page-numbers').replaceChildren(...numbers);
  return start;
}

for (const id of Object.keys(pages)) {
  $(id).addEventListener('click', async event => {
    const button = event.target.closest('button');
    if (!button) return;
    pages[id] = button.hasAttribute('data-page') ? Number(button.dataset.page) : pages[id] + Number(button.dataset.step);
    if (id === 'holder-pages') renderHolders(holderRows);
    else await loadDirectory();
    if (!button.isConnected || button.disabled) $(id).querySelector('[aria-current=page]')?.focus();
  });
}


let holderRows = [];
let directorySort = 'name';
let descending = false;
let directoryRequest = 0;
let directoryTimer;
const directoryHeaders = [...document.querySelectorAll('.directory-table [data-sort]')];
const roleLabels = {admin: 'Admin', caster: 'Caster'};

$('open-role-audit').onclick = () => $('role-audit').showModal();
$('close-role-audit').onclick = () => $('role-audit').close();

// The profile picture of an account: take it away, or take away / give back the right to upload one (POST /api/admin/avatars).
function pictureTools(account) {
  const tool = (text, cls, action, question, done) => {
    const b = el('button', {type: 'button', className: cls}, text);
    b.onclick = async () => {
      if (question && !await sure(question)) return;
      b.disabled = true;
      try { await call('POST', '/avatars', {account: account.account_id, action}); say(done); await Promise.all([load(), loadDirectory()]); }
      catch (error) { say(error.message); b.disabled = false; }
      $('msg').focus({preventScroll: true});
    };
    return b;
  };
  const who = account.username, out = [], uploaded = (account.avatar_url || '').startsWith('/api/');          // (an animal of the cards needs no tools)
  if (uploaded) out.push(tool('Remove picture', 'danger', 'remove', `Remove the picture of ${who}?`, `Removed the picture of ${who}.`));
  if (account.avatar_blocked) out.push(tool('Allow pictures', '', 'allow', '', `${who} can upload pictures again.`));
  else if (uploaded) out.push(tool('Block pictures', 'danger', 'block', `Remove the picture of ${who} and stop them from uploading another?`, `${who} can no longer upload pictures.`));
  return out;
}

function directoryRow(account) {
  const identity = el('td', {}, ...(account.avatar_url ? [el('img', {className: 'user-picture', src: account.avatar_url, alt: ''})] : []), el('strong', {}, account.username),
    el('small', {className: 'account-id'}, account.account_id));
  const roles = account.roles.length ? account.roles.map(role => badge(role)) : [el('span', {className:'badge neutral'}, 'User')];
  const available = Object.keys(roleLabels).filter(role => !account.roles.includes(role));
  const action = el('td');
  if (account.confirmed && available.length) {
    const select = el('select', {className: 'grant-select'}, el('option', {value:''}, 'Grant role'),
      ...available.map(role => el('option', {value:role}, roleLabels[role])));
    select.setAttribute('aria-label', 'Grant a role to ' + account.username);
    select.onchange = async () => {
      const role = select.value;
      select.value = '';
      if (!role || !await sure(`Grant the ${roleLabels[role]} role to ${account.username} (${account.account_id})?`)) return;
      select.disabled = true;
      try {
        const result = await call('POST', '/roles', {account: account.account_id, role, action:'grant'});
        say(result.status === 'held' ? 'That account already holds the role.' : `Granted ${roleLabels[role]} to ${account.username}.`);
        await Promise.all([load(), loadDirectory()]);
      } catch (error) {
        say(error.message);
      } finally {
        select.disabled = false;
        $('msg').focus({preventScroll:true});
      }
    };
    action.append(select);
  } else if (!account.confirmed) {
    action.append(el('small', {}, 'Email unconfirmed'));
  }
  action.append(...pictureTools(account));
  return el('tr', {}, identity, el('td', {}, ...roles), el('td', {}, String(Math.round(account.rating))),
    el('td', {}, when(account.created_at)), el('td', {}, account.last_login_at ? when(account.last_login_at) : '—'), action);
}

async function loadDirectory() {
  clearTimeout(directoryTimer);
  const request = ++directoryRequest;
  const page = pages['directory-pages'];
  const params = new URLSearchParams({
    q: $('directory-search').value.trim(), role: $('directory-role').value,
    sort: directorySort, descending: String(descending), page: String(page),
  });
  const body = $('directory-users');
  body.setAttribute('aria-busy', 'true');
  try {
    const result = await call('GET', '/accounts/directory?' + params);
    if (request !== directoryRequest) return;
    updatePages(result.total, 'directory-pages');
    if (pages['directory-pages'] !== page) return loadDirectory();
    $('directory-count').textContent = result.total.toLocaleString() + (result.total === 1 ? ' user' : ' users');
    body.replaceChildren(...result.accounts.map(directoryRow));
    if (!result.accounts.length) body.append(el('tr', {}, el('td', {colSpan:6}, 'No users match these filters.')));
  } catch (error) {
    if (request !== directoryRequest) return;
    $('directory-pages').hidden = true;
    $('directory-count').textContent = '';
    body.replaceChildren(el('tr', {}, el('td', {colSpan:6}, error.message)));
  } finally {
    if (request === directoryRequest) body.removeAttribute('aria-busy');
  }
}

function updateSort() {
  for (const button of directoryHeaders) {
    const active = button.dataset.sort === directorySort;
    const heading = button.closest('th');
    if (active) heading.setAttribute('aria-sort', descending ? 'descending' : 'ascending');
    else heading.removeAttribute('aria-sort');
    button.querySelector('span').textContent = active ? (descending ? '↓' : '↑') : '↕';
  }
}
updateSort();
for (const button of directoryHeaders) {
  button.onclick = () => {
    const key = button.dataset.sort;
    descending = key === directorySort ? !descending : key !== 'name';
    directorySort = key;
    updateSort();
    pages['directory-pages'] = 0;
    loadDirectory();
  };
}
$('directory-search').oninput = () => {
  clearTimeout(directoryTimer);
  directoryRequest++;
  pages['directory-pages'] = 0;
  directoryTimer = setTimeout(loadDirectory, 180);
};
$('directory-role').onchange = () => {
  pages['directory-pages'] = 0;
  loadDirectory();
};

// ---- the Games tab: an admin's tools for a tournament game (docs/admin_games_plan.md) -----------------------------------------------------------------------
// GET /api/admin/games/<id> (status, players, clocks, pause, the moves as the spectators read them), POST .../pause {reason}, .../resume, .../clock {seats}, .../rewind {to_version, reason}.
const gsay = (text) => { $('gmsg').textContent = text || ''; };
let gameId = '';
const mmss = (ms) => { const neg = ms < 0, s = Math.floor(Math.abs(ms) / 1000); return (neg ? '-' : '') + Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
const GAME_ACTIONS = { game_pause: 'paused', game_resume: 'resumed', game_clock_max: 'set a clock to the max', game_rewind: 'took moves back' };
function renderGameAudit(rows) {
  if (!$('gaudit')) return;
  if (!rows.length) { $('gaudit').replaceChildren(el('p', { className: 'empty' }, 'Nothing yet.')); return; }
  const t = el('table');
  t.append(el('tr', {}, ...['Date', 'Who', 'What', 'Game', 'Detail'].map((h) => el('th', {}, h))));
  for (const r of rows) {
    const d = r.detail || {};
    const detail = r.action === 'game_rewind' ? `back to move ${d.to_version} (${(d.moves || []).length} taken back): ${d.reason || ''}` : r.action === 'game_clock_max' ? `seats ${(d.seats || []).map((s) => s + 1).join(' and ')}` : (d.reason || '');
    t.append(el('tr', {}, el('td', {}, when(r.at)), el('td', {}, r.actor), el('td', {}, GAME_ACTIONS[r.action] || r.action), el('td', {}, r.target_id), el('td', {}, detail)));
  }
  $('gaudit').replaceChildren(t);
}
async function gameDo(path, body, after) {
  gsay('');
  try { await call('POST', '/games/' + encodeURIComponent(gameId) + path, body); if (after) gsay(after); await openGame(); load(); } catch (e) { gsay(e.message); }
}
function renderGame(g) {
  const box = $('gview');
  const names = g.names.map((n, i) => n || `Seat ${i + 1}`);
  const head = el('header', { className: 'panel-head' }, el('div', { className: 'game-name' },
    el('h2', {}, names.join(' vs ')), el('small', {}, g.game_id + ' · Move ' + g.version + ' · Engine ' + g.engine_version +
      (g.engine_version !== g.engine_now ? ' (now ' + g.engine_now + ')' : ''))), badge(g.paused ? 'Paused' : g.status));
  const controls = el('div', { className: 'game-controls' });
  const overview = el('section', { className: 'panel' }, head);
  const parts = [overview];
  const running = g.status === 'playing';
  if (g.paused) {
    const resume = el('button', { type: 'button', className: 'go', disabled: !running || g.paused.blocked }, 'Resume');
    resume.onclick = async () => { if (await sure(`Resume ${g.game_id}? The clocks start again.`)) gameDo('/resume', {}, 'Resumed.'); };
    controls.append(el('div', { className: 'gpaused' }, el('b', {}, `Paused by ${g.paused.by_name || 'an admin'}: `), g.paused.reason || '', g.paused.note ? el('div', { className: 'small' }, g.paused.note) : '',
      g.paused.blocked ? el('div', { className: 'small' }, 'A move is not legal under the rules now: take it back (below) before resuming.') : '', el('div', {}, resume)));
  } else if (running) {
    const reason = el('input', { type: 'search', placeholder: 'Why (the players see it)', maxLength: 200, autocomplete: 'off' });
    const pause = el('button', { type: 'button', className: 'go' }, 'Pause');
    pause.onclick = async () => {
      if (!reason.value.trim()) { gsay('Say why the game is paused: the players see it.'); reason.focus(); return; }
      if (await sure(`Pause ${g.game_id}? Both clocks stop and no move is accepted.`)) gameDo('/pause', { reason: reason.value }, 'Paused.');
    };
    controls.append(el('div', { className: 'row' }, reason, pause));
  }
  if (g.clock && running) {
    const max = (seats, label) => {
      const b = el('button', { type: 'button' }, label);
      b.onclick = async () => { if (await sure(`Set the clock of ${seats.map((s) => names[s]).join(' and ')} to the maximum (${mmss(g.clock.start)})?`)) gameDo('/clock', { seats }, 'Clock set.'); };
      return b;
    };
    const left = (s) => g.clock.remaining[s] - (g.clock.running[s] ? Math.max(0, g.clock.now - g.clock.at) : 0);
    overview.append(el('div', { className: 'game-clocks' }, ...[0, 1].map(s =>
      el('div', { className: 'game-clock' }, el('span', {}, names[s]), el('strong', {}, mmss(left(s))), max([s], 'Reset clock')))));
    controls.append(max([0, 1], 'Reset both to ' + mmss(g.clock.start)));
  }
  if (controls.childElementCount) overview.append(controls);
  const t = el('table');
  t.append(el('tr', {}, ...['Move', 'Player', 'What happened', ''].map((h) => el('th', {}, h))));
  for (const m of [...g.moves].reverse()) {
    let back = '';
    if (running && g.paused && m.n >= 1) {
      back = el('button', { type: 'button' }, 'Go back to before this');
      back.onclick = () => {
        ask({ title: `Take back move ${m.n}${m.n < g.version ? ` and the ${g.version - m.n} after it` : ''}?`, text: 'Every page loads the game again. The players see the reason.', go: 'Take back', danger: true,
          fields: [{ ...REASON, max: 200 }] }).then((v) => { if (v) gameDo('/rewind', { to_version: m.n - 1, reason: v.reason }, `Back to move ${m.n - 1}.`); });
      };
    }
    t.append(el('tr', {}, el('td', { className: 'count' }, String(m.n)), el('td', {}, m.seat === 0 || m.seat === 1 ? names[m.seat] : ''), el('td', { className: 'lbl' }, m.label), el('td', {}, back)));
  }
  parts.push(el('section', { className: 'panel', id: 'game-moves-panel' },
    el('header', { className: 'panel-head' }, el('h2', {}, 'Move history')),
    el('p', { className: 'panel-note' }, 'Taking back a move while paused deletes that move and all later moves.'),
    el('div', { className: 'game-moves scroll' }, t)));
  const list = box.querySelector('.game-moves'), top = list && box.dataset.game === g.game_id ? list.scrollTop : 0;          // (the same game drawn again: its move list stays where it was)
  box.dataset.game = g.game_id;
  box.replaceChildren(...parts);
  box.querySelector('.game-moves').scrollTop = top;
}
async function openGame() {
  if (!gameId) return;
  try { renderGame(await call('GET', '/games/' + encodeURIComponent(gameId))); } catch (e) { $('gview').replaceChildren(); gsay(e.message); }
}
$('gameopen').onsubmit = (e) => {
  e.preventDefault();
  gsay('');
  const typed = $('gameid').value.trim();
  gameId = /^[a-z]\d{10,}$/i.test(typed) ? typed.toLowerCase() : typed.toUpperCase();          // (p2612250001: a small letter, the day and a number; the first tables were E42)
  openGame();
};

// ---- tournaments, series and matches (docs/casting_plan.md section 4)
async function api(method, path, body) {
  const res = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}
const tsay = (text) => { $('tmsg').textContent = text || ''; };
let picked = '', openAt = null, section = '';            // (openAt: the section the address asks for, until it is open)
const slug = (text) => text.toLowerCase().replace(/[^a-z]+/g, '-');
function keepPlace() {
  if (location.hash.split('/')[0] !== '#tournaments' || !picked) return;
  history.replaceState(null, '', `#tournaments/${encodeURIComponent(picked)}${section ? '/' + section : ''}`);
}

function matchRow(m) {
  const cancel = el('button', { type: 'button', className: 'linkbtn' }, 'Cancel');
  cancel.onclick = async () => { if (!await sure(`Cancel ${m.id}?`)) return; try { await api('POST', `/matches/${m.id}/cancel`, {}); loadTournament(); } catch (e) { tsay(e.message); } };
  const reset = el('button', { type: 'button', className: 'linkbtn' }, 'Open again');
  reset.onclick = async () => { if (!await sure(`Open ${m.id} again? Its game stays in the history.`)) return; try { await api('POST', `/matches/${m.id}/reset`, {}); loadTournament(); } catch (e) { tsay(e.message); } };
  const setRes = el('button', { type: 'button', className: 'linkbtn' }, 'Set result');
  setRes.onclick = () => ask({ title: `Result of ${m.id}`, go: 'Set result', fields: [
    { key: 'winner', label: 'Winner', type: 'choice', required: true, options: [['a', m.players.a.username], ['b', m.players.b.username], ...(m.status === 'finished' ? [['void', 'Nobody: play the game again']] : [])] }, REASON, PUBLIC],
  run: async (v) => { await api('POST', `/matches/${m.id}/override`, v); loadTournament(); } });
  const acts = [];
  if (!['cancelled'].includes(m.status)) acts.push(setRes, ' ');
  if (['open', 'waiting'].includes(m.status) && !m.series) acts.push(cancel);
  if (['started', 'starting'].includes(m.status)) acts.push(reset);
  const r = m.result;
  const res = r ? `${r.winner === null ? 'draw' : r.players[r.winner].username + ' won'} (${r.outcome === 'admin' ? 'set by an admin' : r.outcome})` : '';
  return el('tr', {}, el('td', {}, el('a', { href: '/match?id=' + encodeURIComponent(m.id) }, m.id)), el('td', {}, `${m.players.a.username} – ${m.players.b.username}`),
    el('td', {}, m.series ? `${m.series.id} game ${m.series.game_no}` : ''), el('td', {}, m.status), el('td', {}, ...(m.time.at ? [timeCell(m.time.at)] : [])),
    el('td', {}, m.game_id || ''), el('td', {}, res), el('td', {}, ...acts));
}

// a player field of the series form: a username, or a place still to be decided ("winner of TS12", "loser of TS12", "bye")
function slotOf(text) {
  const m = /^(winner|loser)\s+of\s+(TS\d+)$/i.exec(text);
  if (m) return { from: m[2].toUpperCase(), take: m[1].toLowerCase() };
  return /^bye$/i.test(text) ? { bye: true } : text;
}
const seriesPlayer = (s, side) => (s.players && s.players[side] ? s.players[side].username : s.slots && s.slots[side] ? (s.slots[side].bye ? 'bye' : `${s.slots[side].take || 'winner'} of ${s.slots[side].from}`) : '?');

function drawStages(d) {
  const box = $('tstages');
  const real = d.stages.filter((st) => !st.virtual);
  const sel = $('pstage'), was = sel.value;
  sel.replaceChildren(el('option', { value: '' }, 'No stage'), ...real.flatMap((st) => (st.rounds.length ? st.rounds.map((r) => el('option', { value: `${st.id}/${r.no}` }, `${st.name}: ${r.name}`)) : [el('option', { value: `${st.id}/` }, st.name)])));
  sel.value = [...sel.options].some((o) => o.value === was) ? was : '';
  const from = $('sfrom'), fromWas = from.value;
  from.replaceChildren(el('option', { value: '' }, 'Made from: (stage)'), ...real.filter((st) => ['round_robin', 'league'].includes(st.type)).map((st) => el('option', { value: st.id }, `${st.id} ${st.name}`)));
  from.value = [...from.options].some((o) => o.value === fromWas) ? fromWas : '';
  if (!real.length) { box.replaceChildren(el('p', { className: 'empty' }, 'No stages yet: series added without a stage are listed below.')); return; }
  const t = el('table');
  t.append(el('tr', {}, ...['Stage', 'Round', 'Opens', 'Deadline', 'Series', 'Extend the deadline'].map((h) => el('th', {}, h))));
  for (const st of real) {
    const kind = { league: 'league', round_robin: 'round robin', single_elim: 'single elimination', double_elim: 'double elimination', playoff: 'playoff', determination: 'determination', tiebreak: 'tiebreak' }[st.type];
    const drop = el('button', { type: 'button', className: 'linkbtn' }, 'Remove');
    drop.onclick = () => ask({ title: `Remove ${st.name}?`, text: st.series_ids.length ? `Its ${st.series_ids.length} series are cancelled.` : '', go: 'Remove', danger: true, fields: [REASON],
      run: async (v) => { await api('POST', `/stages/${st.id}/remove`, v); tsay(`${st.name} removed.`); loadTournament(); } });
    const removable = !d.series.some((x) => x.stage_id === st.id && begun(x)) && !real.some((o) => o.config.from === st.id || (o.config.sources || []).some((x) => x.stage === st.id));
    const madeFrom = st.config.from ? `the table of ${st.config.from}` : st.config.sources ? st.config.sources.map((x) => `${x.stage} ${x.take === 'winners' ? 'winners' : 'places ' + x.ranks.join(',')}`).join(' + ') : 'the confirmed entrants (by seed)';
    if (kind) {
      const draw = el('button', { type: 'button', className: 'linkbtn' }, 'Draw it');
      draw.onclick = async () => {
        if (!await sure(`Draw ${st.name} from ${madeFrom}? It is done once.${['open', 'not_open'].includes(d.registration.state) ? ' The sign-up closes with it.' : ''}`, 'Draw')) return;
        tsay('');
        try { const r = await api('POST', `/stages/${st.id}/draw`, {}); tsay(`${st.name}: ${r.series_count} series drawn.`); loadTournament(); } catch (e) { tsay(e.message); }
      };
      const redraw = el('button', { type: 'button', className: 'linkbtn' }, 'Draw again');
      redraw.onclick = () => ask({ title: `Draw ${st.name} again?`, text: 'Only while none of its series has started.', go: 'Draw again', fields: [REASON],
        run: async (v) => { const r = await api('POST', `/stages/${st.id}/redraw`, v); tsay(`${st.name}: ${r.series_count} series drawn again.`); loadTournament(); } });
      const repl = el('button', { type: 'button', className: 'linkbtn' }, 'Replace a player');
      const inStage = (e) => ((st.draw || {}).entrants || []).includes(e.account_a);
      repl.onclick = () => ask({ title: `Replace a player in ${st.name}`, text: 'Before the first game of the player who goes out.', go: 'Replace', fields: [
        { key: 'out', label: 'Goes out', type: 'list', required: true, options: d.entrants.filter(inStage).map((e) => e.username) },
        { key: 'in', label: 'Comes in', type: 'list', required: true, options: d.entrants.filter((e) => !inStage(e) && e.status !== 'disqualified').map((e) => e.username) }, REASON],
      run: async (v) => { const id = (n) => (d.entrants.find((e) => e.username === n) || { account_a: n }).account_a, r = await api('POST', `/stages/${st.id}/replace`, { ...v, out: id(v.out), in: id(v.in) }); tsay(`${r.in} plays in place of ${r.out} (${r.series.length} series).`); loadTournament(); } });
      t.append(el('tr', {}, el('td', {}, `${st.id} ${st.name}`), el('td', { colSpan: 5 }, `${kind}, ${typeof (st.config.formats || {}).default === 'string' ? st.config.formats.default : 'own format'} · from ${madeFrom}${st.standings ? ` · tiebreakers: ${(st.config.standings || {}).tiebreakers.join(', ') || 'none'}` : ''}${st.draw ? ` · drawn ${new Date(st.draw.at).toLocaleString()}, seed ${st.draw.seed}` : ' · not drawn yet '} `, st.draw ? '' : draw, st.draw ? redraw : '', ' ', st.draw ? repl : '', ' ', removable ? drop : '')));
    }
    if (!st.rounds.length && !kind) t.append(el('tr', {}, el('td', {}, `${st.id} ${st.name}`), el('td', { colSpan: 5 }, `${st.series_ids.length} series `, removable ? drop : '')));
    if (st.rounds.length && !kind && removable) t.append(el('tr', {}, el('td', {}, `${st.id} ${st.name}`), el('td', { colSpan: 5 }, 'set by hand ', drop)));
    for (const r of st.rounds) {
      const when = el('input', { type: 'datetime-local', value: toLocalInput(r.deadline) });
      const why = el('input', { placeholder: 'Reason', maxLength: 80 });
      const go = el('button', { type: 'button', className: 'linkbtn' }, 'Set');
      go.onclick = async () => {
        tsay('');
        try { await api('POST', `/stages/${st.id}/deadline`, { round: r.no, deadline: fromLocalInput(when.value), reason: why.value.trim() }); loadTournament(); } catch (e) { tsay(e.message); }
      };
      const count = d.series.filter((x) => x.stage_id === st.id && x.round === r.no).length;
      t.append(el('tr', {}, el('td', {}, `${st.id} ${st.name}`), el('td', {}, r.name), el('td', {}, timeCell(r.opens_at)), el('td', {}, r.deadline ? timeCell(r.deadline) : 'none'), el('td', {}, String(count)), el('td', {}, when, ' ', why, ' ', go)));
    }
  }
  box.replaceChildren(t);
}

// a series has begun once one of its games was started or an admin set its result (a bye does not count)
const begun = (s) => !s.bye && (s.status === 'finished' || !!s.override || (s.matches || []).some((m) => ['starting', 'started', 'finished'].includes(m.status) || (m.games || []).length));

// the series that are behind (GET /tournaments/<id>/overdue): a new deadline for one, or keep / reset a series an override reached after it had started
const WHY = { deadline_passed: 'deadline passed', map_step: 'map step waiting', no_time: 'no time agreed', affected: 'an override changed a player', no_player_id: 'a player has no player ID' };
async function drawOverdue() {
  try {
    const d = await api('GET', `/tournaments/${encodeURIComponent(picked)}/overdue`);
    if (!d.series.length) { $('toverdue').replaceChildren(el('p', { className: 'empty' }, 'Nothing is behind.')); return; }
    const t = el('table');
    t.append(el('tr', {}, ...['Series', 'Players', 'Deadline', 'Why', ''].map((h) => el('th', {}, h))));
    for (const r of d.series) {
      const acts = [];
      if (r.why.some((x) => x.kind === 'affected')) {
        for (const choice of ['keep', 'reset']) {
          const b = el('button', { type: 'button', className: 'linkbtn' }, choice === 'keep' ? 'Keep its result' : 'Reset: play it again');
          b.onclick = () => ask({ title: choice === 'keep' ? `Keep the result of ${r.series}?` : `Play ${r.series} again?`, go: choice === 'keep' ? 'Keep' : 'Play again', fields: [REASON],
            run: async (v) => { await api('POST', `/series/${r.series}/affected`, { choice, reason: v.reason }); loadTournament(); } });
          acts.push(b, ' ');
        }
      }
      const when = el('input', { type: 'datetime-local' }), why = el('input', { placeholder: 'Reason', maxLength: 80 }), go = el('button', { type: 'button', className: 'linkbtn' }, 'New deadline');
      go.onclick = async () => { try { await api('POST', `/series/${r.series}/deadline`, { deadline: fromLocalInput(when.value), reason: why.value.trim() }); loadTournament(); } catch (e) { tsay(e.message); } };
      acts.push(when, ' ', why, ' ', go);
      const text = r.why.map((x) => WHY[x.kind] + (x.kind === 'map_step' ? ` (${x.step})` : '')).join(', ');
      t.append(el('tr', {}, el('td', {}, `${r.series} ${r.label || ''}`), el('td', {}, r.players.join(' – ')), el('td', {}, r.deadline ? timeCell(r.deadline) : 'none'), el('td', {}, text), el('td', {}, ...acts)));
    }
    $('toverdue').replaceChildren(t);
  } catch (e) { tsay(e.message); }
}

function drawRegistration(d) {
  const r = d.registration;
  $('tpublic').href = '/tournament?id=' + encodeURIComponent(d.tournament.id);
  $('regnow').textContent = r.state === 'none' ? 'No sign-up: the players cannot sign up themselves.' : `Sign-up ${r.state.replace('_', ' ')} · ${r.count}${r.cap ? ' of ' + r.cap : ''} players${r.waitlist ? ', ' + r.waitlist + ' waiting' : ''}`;
  if (document.activeElement && $('regform').contains(document.activeElement)) return;
  $('ropens').value = toLocalInput(r.opens_at); $('rcloses').value = toLocalInput(r.closes_at); $('rcap').value = r.cap || '';
  $('rciopens').value = toLocalInput(r.check_in && r.check_in.opens_at); $('rcicloses').value = toLocalInput(r.check_in && r.check_in.closes_at);
}

// seeding (T6): the sources and BGA's seasons from GET /tournaments/<id>/seed_sources; the form shows the fields of the chosen source
let seedInfo = null;
async function loadSeedSources() {
  try {
    seedInfo = await api('GET', `/tournaments/${encodeURIComponent(picked)}/seed_sources`);
    $('seedsrc').replaceChildren(...seedInfo.sources.map((x) => el('option', { value: x.id, disabled: !seedInfo.bga && ['bga_peak', 'emu_elo'].includes(x.id) }, x.label + (!seedInfo.bga && ['bga_peak', 'emu_elo'].includes(x.id) ? ' (not here)' : ''))));
    $('seedsrc').value = seedInfo.bga ? 'emu_elo' : 'platform_elo';
    $('seedseason').replaceChildren(...(seedInfo.seasons.length ? seedInfo.seasons.map((x) => el('option', { value: x.name }, x.name)) : [el('option', { value: '' }, 'No seasons listed yet')]));
    seedFields();
  } catch (e) { tsay(e.message); }
}
function seedFields() {
  const src = $('seedsrc').value, bga = ['bga_peak', 'emu_elo'].includes(src), win = $('seedwin').value;
  $('seedwin').hidden = !bga; $('seedseason').hidden = !(bga && win === 'season'); $('seedmonth').hidden = !(bga && win === 'month');
  $('seedfrom').hidden = $('seedto').hidden = !(bga && win === 'range'); $('seedorder').hidden = src !== 'manual';
}
$('seedsrc').onchange = seedFields; $('seedwin').onchange = seedFields;
$('seedform').onsubmit = async (e) => {
  e.preventDefault(); tsay('');
  const src = $('seedsrc').value, definition = { source: src };
  if (['bga_peak', 'emu_elo'].includes(src)) {
    const win = $('seedwin').value;
    definition.window = win === 'season' ? { season: $('seedseason').value } : win === 'month' ? { month: $('seedmonth').value } : { from: $('seedfrom').value + 'T00:00:00Z', to: $('seedto').value + 'T00:00:00Z' };
  }
  if (src === 'manual') definition.order = $('seedorder').value.split(',').map((x) => x.trim()).filter(Boolean);
  if (!await sure('Compute the seeds of every entrant now? Their current seeds are replaced (a drawn stage keeps its draw).', 'Compute')) return;
  try {
    const r = await api('POST', `/tournaments/${encodeURIComponent(picked)}/seeds`, { definition, reason: $('seedreason').value.trim() || null });
    tsay(`${r.definition.label}: ${r.entrants.filter((x) => x.seed).length} seeded, ${r.entrants.filter((x) => !x.seed).length} without a value (they go last).`); loadTournament();
  } catch (err) { tsay(err.message); }
};

function drawEntrants(d) {
  if (!d.entrants.length) { $('tentrants').replaceChildren(el('p', { className: 'empty' }, 'No entrants yet.')); return; }
  const t = el('table');
  t.append(el('tr', {}, ...['Entrant', 'Player', 'Player ID', 'Seed', 'From', 'Status', ''].map((h) => el('th', {}, h))));
  for (const e of d.entrants) {
    const acts = [];
    for (const [label, status] of [['Withdraw', 'withdrawn'], ['Disqualify', 'disqualified']]) {
      if (!['confirmed', 'registered', 'waitlisted'].includes(e.status)) break;
      const b = el('button', { type: 'button', className: 'linkbtn' }, label);
      const plays = e.status === 'confirmed' || d.series.some((x) => ['a', 'b'].some((k) => x.players && x.players[k] && x.players[k].id === e.account_a));      // (a player who is not in yet has no series to ask about)
      b.onclick = () => ask({ title: `${label} ${e.username}?`, go: label, danger: true, fields: [
        ...(plays ? [{ key: 'played', label: 'Series already played', type: 'choice', required: true, options: [['keep', 'Keep: they still count in the standings'], ['annul', 'Annul: they no longer count']] }] : []), REASON, PUBLIC],
      run: async (v) => {
        const r = await api('POST', `/tournaments/${encodeURIComponent(picked)}/remove`, { played: 'keep', ...v, player: e.account_a, how: status });
        tsay(`${r.player}: ${r.walkovers.length} walkover(s), ${r.annulled.length} annulled, ${r.byes.length} bye(s).`); loadTournament();
      } });
      acts.push(b, ' ');
    }
    const seedBtn = el('button', { type: 'button', className: 'linkbtn' }, e.seed === null || e.seed === undefined ? 'set' : String(e.seed));
    seedBtn.onclick = () => ask({ title: `Seed of ${e.username}`, go: 'Save', fields: [{ key: 'seed', label: 'Seed (1 = the top seed, empty = none)', type: 'number', step: 'any', value: e.seed ?? '' }, REASON],
      run: async (v) => { await api('POST', `/entrants/${e.id}`, { seed: v.seed === '' ? '' : Number(v.seed), reason: v.reason }); loadTournament(); } });
    const idBtn = !e.player_id && ['confirmed', 'registered'].includes(e.status) ? el('button', { type: 'button', className: 'linkbtn' }, 'Add ID') : '–';
    if (idBtn !== '–') idBtn.onclick = () => ask({ title: `Player ID of ${e.username}`, text: 'The ID of their account on this site (Roles, All users). Their seed, group and matches stay. It cannot be changed afterwards.', go: 'Add ID', fields: [{ key: 'player_id', label: 'Player ID', type: 'text', max: 12, required: true }],
      run: async (v) => { const r = await api('POST', `/entrants/${e.id}/player_id`, v); tsay(`${e.username} is now the account ${r.username} (${r.player_id}).`); loadTournament(); } });
    const from = e.seed_source ? `${e.seed_value ?? '–'} · ${e.seed_source.label}` : '';
    t.append(el('tr', {}, el('td', {}, e.id), el('td', {}, e.username), el('td', {}, e.player_id || idBtn), el('td', {}, seedBtn), el('td', { className: 'small' }, from), el('td', {}, e.status), el('td', {}, ...acts)));
  }
  $('tentrants').replaceChildren(t);
}

async function drawAudit() {
  try {
    const d = await api('GET', `/tournaments/${encodeURIComponent(picked)}/audit`);
    if (!d.audit.length) { $('taudit').replaceChildren(el('p', { className: 'empty' }, 'Nothing yet.')); return; }
    const t = el('table');
    t.append(el('tr', {}, ...['When', 'Admin', 'What', 'Target', 'Reason'].map((h) => el('th', {}, h))));
    for (const a of d.audit.slice(0, 200)) t.append(el('tr', {}, el('td', {}, when(a.at)), el('td', {}, a.actor), el('td', {}, a.action.replaceAll('_', ' ')), el('td', {}, a.target), el('td', {}, a.reason)));
    $('taudit').replaceChildren(t);
  } catch (e) { $('taudit').replaceChildren(el('p', { className: 'empty' }, e.message)); }
}

let lastTour = null;
let settingsDirty = false;                // (the settings form has changes that are not saved: a reload of the same tournament keeps them)
for (const id of ['game-options', 'map-options', 'tsettings']) for (const type of ['input', 'change']) $(id).addEventListener(type, () => { settingsDirty = true; });
const sections = [...document.querySelectorAll('[data-section]')];
const sectionLinks = sections.map((item) => {
  const button = el('button', { type: 'button' }, item.dataset.section);
  button.onclick = () => { openSection(slug(item.dataset.section)); keepPlace(); };
  return button;
});
function openSection(name) {
  openAt = null;
  const item = sections.find((x) => slug(x.dataset.section) === name) || sections[0], at = sections.indexOf(item);
  section = at ? slug(item.dataset.section) : '';
  sections.forEach((x) => { x.hidden = x !== item; });
  sectionLinks.forEach((link, i) => link.toggleAttribute('aria-current', i === at));
  $('tour-heading').textContent = item.dataset.section;
  if (item.contains($('map-options')) || item.contains($('game-options'))) item.append($('setform'));
}
$('tour-nav').append(...sectionLinks);
openSection('');
$('tsettings').onchange = () => {
  try {
    const settings = JSON.parse($('tsettings').value);
    if (!settings || typeof settings !== 'object' || Array.isArray(settings)) throw Error('Expected an object.');
    editSettings(settings);
    tsay('');
  } catch (e) { tsay(e.message); }
};

// Rename, cancel, delete (a tournament with a game in it can only be cancelled; an archived one stays as it is)
function drawActions(d) {
  const t = d.tournament, url = `/tournaments/${encodeURIComponent(t.id)}`, out = [];
  const button = (label, cls, onclick) => { const b = el('button', { type: 'button', className: cls }, label); b.onclick = onclick; out.push(b); };
  if (!t.archived && !d.cancelled) {
    button('Rename', '', () => ask({ title: 'Rename the tournament', go: 'Save', fields: [{ key: 'name', label: 'Name', type: 'text', value: t.name, required: true }],
      run: async (v) => { await api('POST', url, { name: v.name }); loadTournaments(); } }));
    button('Cancel the tournament', 'danger', () => ask({ title: `Cancel ${t.name}?`, text: 'Every series that is not finished is cancelled, running games end without a rating. The page stays. The players get the reason.', go: 'Cancel the tournament', danger: true, fields: [REASON],
      run: async (v) => { await api('POST', url + '/cancel', v); tsay(`${t.name} was cancelled.`); loadTournaments(); } }));
  }
  if (!t.archived && !d.series.some(begun) && !d.matches.some((m) => ['starting', 'started', 'finished'].includes(m.status) || (m.games || []).length)) {
    button('Delete', 'danger', () => ask({ title: `Delete ${t.name}?`, text: 'It disappears from every page. This cannot be undone here.', go: 'Delete', danger: true, fields: [REASON],
      run: async (v) => { await api('POST', url + '/delete', v); tsay(`${t.name} was deleted.`); picked = ''; lastTour = null; history.replaceState(null, '', '#tournaments'); loadTournaments(); } }));
  }
  if (!t.archived && d.stages.length && d.stages.every((s) => !s.virtual && s.type !== 'manual')) {
    button('Save as template', '', () => ask({ title: 'Save as template', text: 'Keeps the stages and the rules, to start a new tournament from. Players, results and dates are not kept.', go: 'Save', fields: [{ key: 'name', label: 'Name of the template', type: 'text', value: t.name, required: true }],
      run: async (v) => { await api('POST', url + '/template', { name: v.name }); tsay(`The template ${v.name} was saved.`); } }));
  }
  $('touracts').replaceChildren(...out);
}

async function loadTournament() {
  const requested = picked;
  if (lastTour?.tournament.id !== picked) $('tdetail').hidden = true;

  if (!picked) { $('tdetail').hidden = true; $('tour-summary').textContent = ''; $('tlist').replaceChildren(); return; }
  try {
    const d = await api('GET', '/tournaments/' + encodeURIComponent(picked));
    if (picked !== requested) return;
    if (lastTour?.tournament.id !== picked) { openSection(openAt || ''); settingsDirty = false; }
    keepPlace();
    lastTour = d;
    $('tdetail').hidden = false;
    $('tour-summary').textContent = d.tournament.name;
    $('stats').replaceChildren(...Object.entries({
      Tournament: d.tournament.name, State: { upcoming: 'Coming up', underway: 'Underway', finished: 'Finished', cancelled: 'Cancelled' }[d.phase] + (d.cancelled ? `: ${d.cancelled.reason}` : ''), Stages: d.stages.filter(s => !s.virtual).length,
      Entrants: d.entrants.length, Series: d.series.length, 'Sign-up': d.registration.state
    }).flatMap(([k,v]) => [el('dt', {}, k), el('dd', {}, String(v))]));
    if (!settingsDirty && document.activeElement !== $('tsettings')) editSettings(structuredClone(d.tournament.settings || {}));
    drawActions(d);
    drawRegistration(d); drawStages(d); drawEntrants(d); drawAudit(); drawOverdue();
    if (!seedInfo) loadSeedSources();
    const t = el('table');
    t.append(el('tr', {}, ...['Match', 'Players', 'Series', 'Status', 'Time', 'Table', 'Result', ''].map((h) => el('th', {}, h))));
    for (const s of d.series) {
      const cancel = el('button', { type: 'button', className: 'linkbtn' }, `Cancel ${s.id}`);
      cancel.onclick = async () => { if (!await sure(`Cancel the series ${s.id}?`)) return; try { await api('POST', `/series/${s.id}/cancel`, {}); loadTournament(); } catch (e) { tsay(e.message); } };
      const setS = el('button', { type: 'button', className: 'linkbtn' }, 'Set result');
      const decided = (v) => v.winner && v.winner !== 'none';
      setS.onclick = () => ask({ title: `Result of ${s.id}`, go: 'Set result', fields: [
        { key: 'winner', label: 'Winner', type: 'choice', required: true, options: [['a', seriesPlayer(s, 'a')], ['b', seriesPlayer(s, 'b')], ['draw', 'A draw'], ...(s.override ? [['none', "Take the admin's result back"]] : [])] },
        { key: 'how', label: 'Score', type: 'choice', value: 'score', options: [['score', 'Enter the score'], ['walkover', 'Walkover: the games still to play go to the winner']], when: (v) => decided(v) && v.winner !== 'draw' },
        { key: 'a', label: `Games won by ${seriesPlayer(s, 'a')}`, type: 'number', min: 0, max: 9, value: s.score.a, required: true, when: (v) => decided(v) && (v.how === 'score' || v.winner === 'draw') },
        { key: 'b', label: `Games won by ${seriesPlayer(s, 'b')}`, type: 'number', min: 0, max: 9, value: s.score.b, required: true, when: (v) => decided(v) && (v.how === 'score' || v.winner === 'draw') },
        REASON, { ...PUBLIC, when: decided }],
      run: async (v) => {
        const over = v.winner !== 'draw' && v.how === 'walkover', back = v.winner === 'none';
        await api('POST', `/series/${s.id}/override`, { winner: back ? null : v.winner, score: back || over ? null : { a: Number(v.a), b: Number(v.b) }, walkover: !back && over, reason: v.reason, public: !back && v.public });
        loadTournament();
      } });
      const dl = el('button', { type: 'button', className: 'linkbtn' }, 'Deadline');
      dl.onclick = () => ask({ title: `Deadline of ${s.id}`, go: 'Save', fields: [{ key: 'at', label: "Your local time (empty: the round's deadline)", type: 'time', value: toLocalInput(s.deadline) }, REASON],
        run: async (v) => { await api('POST', `/series/${s.id}/deadline`, { deadline: fromLocalInput(v.at), reason: v.reason }); loadTournament(); } });
      const where = s.stage_id ? ` · ${(d.stages.find((x) => x.id === s.stage_id) || {}).name || s.stage_id}${s.round ? ' round ' + s.round : ''}` : '';
      t.append(el('tr', {}, el('th', { colSpan: 8 }, `${s.id}${s.code ? ' · ' + s.code : ''} ${s.format} ${s.label || ''}${where} · ${seriesPlayer(s, 'a')} – ${seriesPlayer(s, 'b')} · ${s.score.a}-${s.score.b} · ${s.status}${s.bye ? ' (bye)' : ''}${s.winner ? ' · winner ' + s.winner : ''}${s.procedure ? ' · maps: ' + s.procedure.type : ''}${s.override ? ' · set by an admin' : ''}${s.annulled ? ' · annulled' : ''}${s.deadline ? ' · deadline ' : ''}`, s.deadline ? timeCell(s.deadline) : '', ' ',
        ['open', 'finished'].includes(s.status) && s.matches.length ? setS : '', ' ', ['open', 'pending'].includes(s.status) ? dl : '', ' ', ['open', 'pending'].includes(s.status) ? cancel : '')));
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
    if (picked && !d.tournaments.some((t) => t.id === picked)) { picked = ''; history.replaceState(null, '', '#tournaments'); }
    sel.replaceChildren(el('option', { value: '' }, 'Choose a tournament'), ...d.tournaments.map((t) => el('option', { value: t.id }, `${t.id} ${t.name}`)));
    sel.value = picked;
    loadTournament();
  } catch (e) { tsay(e.status === 404 ? 'Tournaments are not available here.' : e.message); }
}
document.addEventListener('tournament-created', (e) => { picked = e.detail; seedInfo = null; loadTournaments(); });   // (the wizard, admin_wizard.js)
$('tpick').onchange = () => { picked = $('tpick').value; seedInfo = null; if (!picked) history.replaceState(null, '', '#tournaments'); loadTournament(); };
// the map procedure of a new series (tournaments/mapproc.py `check`; empty: each game's engine draws its maps by the game mode)
function procedureOf() {
  const type = $('ptype').value;
  if (!type) return null;
  const num = (id) => ($(id).value === '' ? undefined : Number($(id).value));
  const pool = $('ppool').value.split(/[\s,]+/).filter(Boolean);
  const p = { type, white: $('pwhite').value };
  if (type === 'fixed') p.map = $('pmap').value.trim();
  if (pool.length && !['fixed', 'admin'].includes(type)) p.pool = pool;
  if (['sydney', 'darwin'].includes(type)) Object.assign(p, { random_bans: num('prandom') || 0, player_bans: num('pbans') || 0, ban_order: $('porder').value.trim() || null, first_banner: $('pbanner').value });
  return p;
}
$('newmatch').onsubmit = async (e) => {
  e.preventDefault(); tsay('');
  const body = { a: slotOf($('pa').value.trim()), b: slotOf($('pb').value.trim()), label: $('plabel').value.trim() || null };
  try {
    const fmt = $('pformat').value, head = $('phead').value, [stageId, roundNo] = ($('pstage').value || '/').split('/');
    if (fmt) {
      const games = { Bo1: 1, Bo2: 2, Bo3: 3, Bo5: 5, Bo7: 7 }[fmt];
      const format = head ? { games, head_start: { slot: head, wins: 1 } } : fmt;
      const left = games - (head ? 1 : 0);
      await api('POST', `/tournaments/${encodeURIComponent(picked)}/series`, { ...body, format, stage_id: stageId || null, round: roundNo ? Number(roundNo) : null,
        games: $('pcoin').checked ? { [left]: { marine_worlds: 'coin' } } : null, maps: procedureOf() });
    } else await api('POST', `/tournaments/${encodeURIComponent(picked)}/matches`, body);
    $('pa').value = $('pb').value = $('plabel').value = ''; $('pcoin').checked = false; $('phead').value = '';
    loadTournament();
  } catch (err) { tsay(err.message); }
};
$('regform').onsubmit = async (e) => {
  e.preventDefault(); tsay('');
  const ci = $('rciopens').value || $('rcicloses').value ? { opens_at: fromLocalInput($('rciopens').value), closes_at: fromLocalInput($('rcicloses').value) } : null;
  try {
    await api('POST', `/tournaments/${encodeURIComponent(picked)}`, { registration: { opens_at: fromLocalInput($('ropens').value), closes_at: fromLocalInput($('rcloses').value),
      cap: $('rcap').value === '' ? null : Number($('rcap').value), check_in: ci }, reason: $('rreason').value.trim() || null });
    $('rreason').value = ''; tsay('Sign-up saved.'); loadTournament();
  } catch (err) { tsay(err.message); }
};
$('setform').onsubmit = async (e) => {
  e.preventDefault(); tsay('');
  let settings;
  try { settings = JSON.parse($('tsettings').value || '{}'); } catch (err) { tsay('The settings are not valid JSON: ' + err.message); return; }
  const reason = $('setreason').value.trim();
  if (!reason) { tsay('Give a reason: the change goes into the audit log.'); return; }
  try {
    await api('POST', `/tournaments/${encodeURIComponent(picked)}`, { settings, reason });
    $('setreason').value = ''; tsay('Settings saved.'); $('tsettings').blur(); settingsDirty = false; loadTournament();
  } catch (err) { tsay(err.message); }
};
$('regoff').onclick = async () => {
  if (!await sure('Turn the sign-up off? The players who signed up stay entrants.', 'Turn off')) return;
  try { await api('POST', `/tournaments/${encodeURIComponent(picked)}`, { registration: false, reason: $('rreason').value.trim() || null }); loadTournament(); } catch (err) { tsay(err.message); }
};
// the fields of the chosen kind of stage only
function stageFields() {
  const type = $('stype').value;
  for (const n of $('newstage').querySelectorAll('[data-for]')) n.hidden = !n.dataset.for.split(' ').includes(type);
  $('spreview').hidden = type === 'manual';
  $('sgfheadrow').hidden = type !== 'double_elim' || !$('sgf').value;
}
$('stype').onchange = $('sgf').onchange = stageFields;
stageFields();
function stageFromForm() {
  const n = Math.max(0, Math.min(64, Number($('srounds').value) || 0)), type = $('stype').value;
  const stage = { name: $('sname').value.trim(), type };
  if (type === 'manual') stage.rounds = Array.from({ length: n }, (_, i) => ({ name: n === 1 ? $('sname').value.trim() : `Round ${i + 1}` }));
  else {
    const fmtOf = (v) => { const g = Number((/^bo(\d+)$/i.exec(v) || [])[1]); return g ? g : null; };
    const config = { format: $('sformat').value.trim() || 'Bo1' };
    if (type === 'league' && $('sopp').value) config.opponents = Number($('sopp').value);
    if (type === 'round_robin') { if ($('sgroups').value) config.groups = Number($('sgroups').value); if ($('slegs').checked) config.legs = 2; }
    if (type === 'single_elim') config.third_place = $('sthird').checked;
    if (type === 'double_elim' && $('sgf').value.trim()) {
      const g = fmtOf($('sgf').value.trim());
      config.formats = { grand_final: $('sgfhead').checked && g ? { games: g, head_start: { slot: 'a', wins: 1 } } : $('sgf').value.trim() };
    }
    if (['playoff', 'determination', 'tiebreak'].includes(type)) config.from = $('sfrom').value;
    if (type === 'playoff' && $('stop').value) config.top = Number($('stop').value);
    if (type === 'determination' && $('sranks').value.trim()) config.ranks = $('sranks').value.split(/[\s,]+/).filter(Boolean).map(Number);
    if (type === 'tiebreak' && !$('sformat').value.trim()) config.format = 'Bo1';
    if (['round_robin', 'league', 'single_elim', 'double_elim'].includes(type) && $('ssources').value.trim()) {
      config.sources = $('ssources').value.trim().split(/\s+/).map((part) => {
        const [stage, what] = part.split(':');
        return what === 'winners' ? { stage, take: 'winners' } : { stage, ranks: (what || '1').split(',').map(Number) };
      });
    }
    if (['round_robin', 'league'].includes(type)) {
      config.standings = { points: $('spoints').value };
      if ($('stb').value.trim()) config.standings.tiebreakers = $('stb').value.trim().split(/[\s,]+/).filter(Boolean);
    }
    if ($('smaps').checked && procedureOf()) config.maps = procedureOf();
    stage.config = config;
  }
  return stage;
}
// the preview: the drawn stages of the tournament + the one in the form, for N players (default: the entrants); nothing is stored
$('spreview').onclick = async () => {
  tsay('');
  const stage = stageFromForm();
  if (stage.type === 'manual') { $('stagepreview').replaceChildren(el('p', { className: 'muted small' }, 'A manual stage gets its series by hand: nothing to preview.')); return; }
  const have = ((lastTour && lastTour.stages) || []).filter((st) => !st.virtual && st.type !== 'manual');
  const at = Object.fromEntries(have.map((st, i) => [st.id, i]));
  const fix = (c) => {
    const o = { ...c };
    if (o.from) o.from = at[o.from];
    if (o.sources) o.sources = o.sources.map((x) => ({ ...x, stage: at[x.stage] }));
    return o;
  };
  const stages = [...have.map((st) => ({ type: st.type, name: st.name, config: fix(st.config || {}) })), { ...stage, config: fix(stage.config) }];
  const players = Number($('spreviewn').value) || ((lastTour && lastTour.entrants) || []).filter((x) => x.status === 'confirmed' || x.status === 'active').length || 8;
  try {
    const p = await api('POST', '/tournaments/preview', { stages, players });
    $('stagepreview').replaceChildren(el('table', { className: 'grid' }, el('tr', {}, ...['Stage', 'Players', 'Rounds', 'Series', 'Byes', 'Games (at most)', 'Most games for one player'].map((h) => el('th', {}, h))),
      ...p.stages.map((x, i) => el('tr', { className: i === p.stages.length - 1 ? 'new' : '' }, el('td', {}, x.name + (i === p.stages.length - 1 ? ' (new)' : '')), el('td', {}, String(x.players)),
        el('td', {}, x.note || x.rounds.map((r) => `${r.name}: ${r.series}`).join(', ')), el('td', {}, String(x.series)), el('td', {}, String(x.byes)), el('td', {}, String(x.games_most)), el('td', {}, String(x.per_player_games))))));
  } catch (err) { tsay(err.message); }
};
$('newstage').onsubmit = async (e) => {
  e.preventDefault(); tsay('');
  const stage = stageFromForm();
  try {
    await api('POST', `/tournaments/${encodeURIComponent(picked)}/stages`, { stage });
    $('sname').value = ''; loadTournament();
  } catch (err) { tsay(err.message); }
};
$('newentrant').onsubmit = async (e) => {
  e.preventDefault(); tsay('');
  try {
    await api('POST', `/tournaments/${encodeURIComponent(picked)}/entrants`, { player: $('ename').value.trim(), player_id: $('epid').value.trim() || null, seed: $('eseed').value === '' ? null : Number($('eseed').value) });
    $('ename').value = $('epid').value = $('eseed').value = ''; $('ename').focus(); loadTournament();
  } catch (err) { tsay(err.message); }
};
// ---- the casters' requests (docs/casting_plan.md section 5)
const csay = (text) => { $('cmsg').textContent = text || ''; };
function badge(value) {
  const tone = ['caster', 'approved', 'playing'].includes(value) ? 'caster' : '';
  return el('span', { className: 'badge ' + tone }, value);
}

let selectedMatch;
async function loadRequests() {
  try {
    const d = await api('GET', '/casting/requests');
    if (!d.requests.length) { $('reqs').classList.remove('split-matches'); $('reqs').replaceChildren(el('p', { className: 'empty' }, 'No requests.')); return; }
    $('reqs').classList.add('split-matches');
    const groups = new Map();
    for (const r of d.requests) {
      const key = r.kind + ':' + r.for;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(r);
    }
    const picker = el('div', { className: 'match-picker' });
    const details = el('div', { className: 'match-card' });
    for (const [key, rows] of groups) {
      const first = rows[0];
      const pending = rows.filter(r => r.status === 'pending').length;
      const button = el('button', { type: 'button' }, el('strong', {}, first.players.join(' vs ')),
        el('small', {}, first.for + ' · ' + first.kind), el('small', {}, pending + ' pending · ' + (rows.length - pending) + ' approved'));
      button.onclick = () => {
        selectedMatch = key;
        for (const item of picker.children) item.setAttribute('aria-pressed', String(item === button));
        showRequests(rows, details);
      };
      picker.append(button);
      if (key === selectedMatch) button.setAttribute('aria-pressed', 'true');
    }
    $('reqs').replaceChildren(picker, details);
    (picker.querySelector('[aria-pressed=true]') || picker.firstChild).click();
  } catch (e) { $('reqs').textContent = e.message; }
}

function showRequests(rows, details) {
    const t = el('table', { className: 'requests' });
    t.append(el('tr', {}, ...['Caster', 'Asked', 'State', 'Warnings', 'Actions'].map(h => el('th', {}, h))));
    for (const r of rows) {
      const acts = [];
      const btn = (label, what, question) => {
        const b = el('button', { type: 'button', className: what === 'approve' ? 'primary' : 'danger' }, label);
        b.onclick = async () => {
          if (question && !await sure(question, label)) return;
          csay('');
          try { await api('POST', `/casting/registrations/${encodeURIComponent(r.id)}/${what}`, {}); } catch (e) { csay(e.message); }
          loadRequests(); load();
        };
        return b;
      };
      if (!r.can_decide) acts.push(el('span', { className: 'muted' }, 'another admin decides'));
      else if (r.status === 'pending') acts.push(btn('Approve', 'approve'), ' ', btn('Reject', 'reject'));
      else acts.push(btn('Revoke', 'revoke', `Take ${r.caster}'s approval for ${r.for} back? An open caster view is closed.`));
      t.append(el('tr', {}, el('td', {}, r.caster), el('td', {}, when(r.requested_at)),
        el('td', {}, badge(r.status)), el('td', { className: 'warning' }, r.warnings.join(' ')), el('td', {}, ...acts)));
    }
    const r = rows[0];
    const target = el('a', { href: r.match_id ? '/match?id=' + encodeURIComponent(r.match_id) : '/tournament?id=' + encodeURIComponent(r.tournament_id) }, r.for);
    details.replaceChildren(el('div', { className: 'match-card-head' }, el('strong', {}, r.players.join(' vs ')), target), el('div', { className: 'scroll' }, t));
}
// ---- the caster view's unlock attempts (docs/casting_plan.md section 6)
async function loadUnlocks() {
  try {
    const d = await api('GET', '/casting/attempts');
    if (!d.rows.length) { $('unlocks').replaceChildren(el('p', { className: 'empty' }, 'Nothing yet.')); return; }
    const t = el('table');
    t.append(el('tr', {}, ...['Date', 'Account', 'Table', 'What', 'Reason', 'Address', ''].map((h) => el('th', {}, h))));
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
