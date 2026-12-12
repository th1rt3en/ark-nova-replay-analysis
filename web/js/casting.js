// [module] The casters' page (web/casting.html, docs/casting_plan.md section 5): the tournament matches and series that can be cast, with the caster's own registration
// (register, withdraw). GET /api/casting/board, POST /api/casting/register {match | series}, POST /api/casting/registrations/<id>/withdraw. Everything is drawn as text.
import { localTime } from './localtime.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const say = (text) => { $('msg').textContent = text || ''; };
const STATE = { pending: 'waiting for approval', approved: 'approved', rejected: 'not accepted', withdrawn: 'withdrawn', revoked: 'withdrawn by an admin' };

async function api(method, path, body) {
  const res = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}

function row(r, max) {
  const acts = [];
  const mine = r.mine;
  if (r.plays) acts.push(el('span', { className: 'muted' }, 'you play'));
  else if (mine && ['pending', 'approved'].includes(mine.status)) {
    const w = el('button', { type: 'button', className: 'linkbtn' }, 'Withdraw');
    w.onclick = async () => {
      if (!confirm(`Withdraw from ${r.id}?`)) return;
      try { await api('POST', `/casting/registrations/${encodeURIComponent(mine.id)}/withdraw`, {}); say(''); } catch (e) { say(e.message); }
      load();
    };
    acts.push(w);
  } else {
    const b = el('button', { type: 'button', className: 'go' }, r.kind === 'series' ? 'Cast this series' : 'Cast this match');
    b.onclick = async () => {
      try { await api('POST', '/casting/register', { [r.kind]: r.id }); say('Asked: an admin will decide.'); } catch (e) { say(e.message); }
      load();
    };
    acts.push(b);
  }
  const link = r.kind === 'match' ? el('a', { href: '/match?id=' + encodeURIComponent(r.id) }, r.id) : el('span', {}, `${r.id} (${r.format})`);
  return el('tr', {}, el('td', {}, link), el('td', {}, r.tournament.name || r.tournament.id || ''), el('td', {}, r.players.join(' – ')), el('td', {}, r.label || ''),
    el('td', {}, r.time ? localTime(r.time) : ''), el('td', { className: 'count' }, `${r.approved}/${max}`), el('td', {}, mine ? STATE[mine.status] || mine.status : ''), el('td', {}, ...acts));
}

async function load() {
  try {
    const d = await api('GET', '/casting/board');
    $('max').textContent = d.max;
    if (!d.rows.length) { $('board').replaceChildren(el('p', { className: 'empty' }, 'No tournament match to cast right now.')); return; }
    const t = el('table');
    t.append(el('tr', {}, ...['Match', 'Tournament', 'Players', 'Label', 'Time', 'Casters', 'You', ''].map((h) => el('th', {}, h))));
    for (const r of d.rows) t.append(row(r, d.max));
    $('board').replaceChildren(t);
  } catch (e) { $('board').textContent = e.message; }
}

async function setAccount() {
  const me = await fetch('/api/auth/me', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const acc = me && me.account;
  const caster = !!(acc && (acc.roles || []).includes('caster'));
  $('login').hidden = !!acc || !me;
  $('denied').hidden = !acc || caster;
  $('boardbox').hidden = !caster;
  if (caster) load();
}
$('loginbtn').onclick = () => { const b = document.querySelector('#acctbar button'); if (b) b.click(); };
document.addEventListener('account-changed', setAccount);
setAccount();
