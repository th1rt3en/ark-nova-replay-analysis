// [module] The casters' page (web/casting.html, docs/casting_plan.md section 5): the tournament matches and series that can be cast, with the caster's own registration
// (register, withdraw) and, once the game has started, the passphrase: Show (made at that moment, shown once, never kept by the page) and Regenerate.
// GET /api/casting/board, POST /api/casting/register {match | series}, POST /api/casting/registrations/<id>/withdraw | passphrase | passphrase/regenerate. Drawn as text.
import { localTime } from './localtime.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const say = (text) => { $('msg').textContent = text || ''; };
async function api(method, path, body) {
  const res = await fetch('/api' + path, { method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status });
  return data;
}

const iconPaths = {
  approved:'M5 12l4 4L19 6',
  pending:'M6 3h12M6 21h12M7 3v3c0 3 2 4 5 6-3 2-5 3-5 6v3m10-18v3c0 3-2 4-5 6 3 2 5 3 5 6v3',
  denied:'M6 6l12 12M18 6 6 18',
  key:'M12 10a5.5 5.5 0 1 1 0 4H9v2H6v-2H3v2H1v-5l1-1zM17.3 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z'
};
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', iconPaths[name]);
  if (name === 'key') path.setAttribute('transform', 'rotate(-38 12 12)');
  svg.append(path);
  return svg;
}
function caption(element, label) {
  element.dataset.tip = label;
  element.setAttribute('aria-label', label);
}

const states = {
  approved: ['approved', 'Approved'],
  pending: ['pending', 'Awaiting approval'],
  rejected: ['denied', 'Denied'],
  withdrawn: ['denied', 'Withdrawn'],
  revoked: ['denied', 'Withdrawn by an admin'],
};
let boardRequest = 0;
let accountRequest = 0;
let canCast = false;

function action(label, className = '') {
  return el('button', { type: 'button', className }, label);
}

function actionMenu(match, ...items) {
  const trigger = el('summary', {}, '⋯');
  trigger.setAttribute('aria-label', 'More actions for ' + match.players.join(' vs '));
  const menu = el('details', {className:'action-menu'}, trigger,
    el('div', {className:'action-menu-items'}, ...items));
  for (const item of items) item.addEventListener('click', () => { menu.open = false; });
  menu.onkeydown = event => {
    if (event.key === 'Escape' && menu.open) {
      menu.open = false;
      trigger.focus();
    }
  };
  return menu;
}
document.addEventListener('click', event => {
  for (const menu of document.querySelectorAll('.action-menu[open]')) {
    if (!menu.contains(event.target)) menu.open = false;
  }
});

const phraseDialog = $('phrase');
phraseDialog.addEventListener('close', () => {
  $('passphrase').textContent = '';
  $('phrase-detail').textContent = '';
});

function passButton(row) {
  const mine = row.mine;
  const again = Boolean(mine.shown_at);
  const button = action('', 'icon-button');
  caption(button, again ? 'Regenerate passphrase' : 'Show passphrase');
  button.append(icon('key'));
  button.onclick = async () => {
    if (again && !confirm('Make a new passphrase? The old one stops working (an open caster view stays open).')) return;
    button.disabled = true;
    const viewer = accountRequest;
    try {
      const result = await api('POST', '/casting/registrations/' + encodeURIComponent(mine.id)
        + '/passphrase' + (again ? '/regenerate' : ''), {});
      if (!canCast || viewer !== accountRequest) return;
      $('phrase-detail').textContent = 'Save the passphrase for ' + row.name + '. It is shown only once.';
      $('passphrase').textContent = result.passphrase;
      phraseDialog.showModal();
      say('');
    } catch (error) {
      if (viewer === accountRequest) say(error.message);
    } finally {
      button.disabled = false;
      if (canCast && viewer === accountRequest) load();
    }
  };
  return button;
}

function withdrawButton(row) {
  const button = action('Withdraw', 'standalone');
  button.onclick = () => {
    if (!confirm('Withdraw from ' + row.name + '?')) return;
    changeRegistration(button, '/casting/registrations/' + encodeURIComponent(row.mine.id) + '/withdraw', {}, '');
  };
  return button;
}

async function changeRegistration(button, path, body, message) {
  button.disabled = true;
  const viewer = accountRequest;
  try {
    await api('POST', path, body);
    if (viewer === accountRequest) say(message);
  } catch (error) {
    if (viewer === accountRequest) say(error.message);
  } finally {
    button.disabled = false;
    if (canCast && viewer === accountRequest) load();
  }
}

function rowElement(row, max) {
  const players = row.players.filter(Boolean).join(' vs ') || 'Players to be decided';
  const id = el('a', {href:'/match?id=' + encodeURIComponent(row.match || row.id), target:'_blank', rel:'noopener'}, (row.kind === 'match' ? 'Match ' : 'Series ') + row.name);          // (its lobby)
  const meta = el('small', {className:'meta'}, id);
  for (const item of [row.label, row.format].filter(Boolean)) meta.append(' · ', item);
  const identity = el('div', {className:'identity'}, el('div', {className:'name'}, players), meta);
  const progress = el('div', {className:'progress'},
    el('small', {}, row.approved + ' / ' + max + ' casters'));
  const meter = el('meter', {min:0, max, value:row.approved});
  meter.setAttribute('aria-label', 'Approved casters');
  progress.append(meter);

  const state = el('div', {className:'state-slot'});
  const [tone, label] = states[row.mine?.status] || [];
  if (tone) {
    const indicator = el('span', {className:'status ' + tone, tabIndex:0});
    indicator.setAttribute('role','img');
    caption(indicator,label);
    indicator.append(icon(tone));
    state.append(indicator);
  }

  const controls = el('div', {className:'controls'});
  const table = row.game_id ? el('a', {className:'table-button', href:'/play.html?game='
    + encodeURIComponent(row.game_id)}, 'Open table') : null;
  const registered = ['approved', 'pending'].includes(row.mine?.status);
  if (table && registered) controls.append(table);
  if (row.mine?.status === 'approved' && row.started) {
    controls.append(passButton(row), actionMenu(row, withdrawButton(row)));
  } else if (registered) {
    if (table) controls.append(actionMenu(row, withdrawButton(row)));
    else controls.append(withdrawButton(row));
  } else {
    const apply = action('Apply for casting', table ? 'primary' : 'primary standalone');
    apply.onclick = () => changeRegistration(apply, '/casting/register', {[row.kind]:row.id},
      'Application sent. An admin will review it.');
    controls.append(apply);
    if (table) controls.append(actionMenu(row, table));
  }
  return el('article', {className:'match'}, identity,
    el('div', {className:'schedule'}, row.time ? localTime(row.time) + (row.passed && !row.game_id ? ' (passed)' : '') : 'No time set'),
    progress, state, controls);
}

async function load() {
  const request = ++boardRequest;
  try {
    const data = await api('GET', '/casting/board');
    if (!canCast || request !== boardRequest) return;
    $('max').textContent = data.max;
    const groups = new Map();
    for (const row of data.rows) {
      if (row.plays) continue;
      const title = row.tournament.name || row.tournament.id || 'Tournament';
      const key = row.tournament.id || title;
      if (!groups.has(key)) groups.set(key, el('section', {className:'tournament'}, el('h2', {}, title)));
      groups.get(key).append(rowElement(row, data.max));
    }
    $('board').replaceChildren(...(groups.size ? groups.values()
      : [el('p', {className:'empty'}, 'No match to cast right now. A match appears here once its players have set a time.')]));
  } catch (error) {
    if (canCast && request === boardRequest) $('board').textContent = error.message;
  }
}

async function setAccount() {
  const request = ++accountRequest;
  const me = await fetch('/api/auth/me', { cache: 'no-store' }).then(response => response.ok ? response.json() : null).catch(() => null);
  if (request !== accountRequest) return;
  const account = me?.account;
  canCast = Boolean(account?.roles?.includes('caster'));
  $('login').hidden = Boolean(account) || !me;
  $('denied').hidden = !account || canCast;
  $('boardbox').hidden = !canCast;
  if (canCast) load();
  else {
    if (phraseDialog.open) phraseDialog.close();
    $('board').textContent = 'Loading…';
    say('');
  }
}
$('loginbtn').onclick = () => document.querySelector('#acctbar button')?.click();
document.addEventListener('account-changed', setAccount);
setAccount();
