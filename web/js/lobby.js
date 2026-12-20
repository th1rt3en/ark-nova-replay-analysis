// [module] A lobby of a custom game (web/lobby.html): the two seats and the chat. Whoever opens the link to a lobby only looks at it: a player takes an empty seat by clicking it ("Take this
// seat"). The host can remove the other player, click the empty seat to invite an online player into it (the seat then shows the invited player behind a white filter until they
// accept; if they decline it looks empty again) and start the game once both seats are taken. When the host has started it every member goes to the table (play.html) by itself,
// the others get a link to watch it. The page polls the lobby.
import { mountChat } from './chat.js';
import { onPush, pushReady } from './push.js';

const $ = (id) => document.getElementById(id);

function fitLobby() {
  const root = document.documentElement;
  const scale = root.clientWidth >= 980 ? Math.round(root.clientWidth / 1920 * 10000) / 10000 : 1;
  document.body.style.zoom = scale === 1 ? '' : String(scale);
  root.style.setProperty('--vh1', window.innerHeight / scale / 100 + 'px');
}
fitLobby();
addEventListener('resize', fitLobby);
new ResizeObserver(fitLobby).observe(document.documentElement);
const PRESET_CLOCKS = { fast: [5, 20], normal: [10, 30] };
const clockLabel = (t) => { const [m, i] = t.speed ? (PRESET_CLOCKS[t.speed] || [10, 30]) : [t.start / 60, t.increment]; return `${m} min + ${i} s`; };
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const id = new URLSearchParams(location.search).get('id') || '';
const POLL_MS = 2000, SAFETY_MS = 30000;                  // (without a push socket a member sees a change within about two seconds; with one the page asks only as a safety net)
let timer = 0, view = null, invitingSeat = null, searchBox = null, gone = false, chatMounted = false, starting = false, inviteText = '';

async function call(path, body) {
  const res = await fetch('/api/lobbies' + path, { method: body === undefined ? 'GET' : 'POST', headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status, code: data.status });
  return data;
}

function say(text) { $('msg').textContent = text || ''; }
function over(text) {                                                  // the lobby is gone (closed, or this player was removed), or there is nothing to show
  gone = true; clearTimeout(timer);
  $('title').textContent = 'Lobby closed';
  $('sub').hidden = true; $('createbtn').hidden = true; $('count').textContent = '';
  say(text);
  $('seats').replaceChildren(); $('actions').replaceChildren(el('a', { href: '/adventure-playground' }, 'Back to the lobbies'));
  $('chatbox').hidden = true;
}

async function act(path, body) {
  say('');
  try { view = await call(path, body); draw(); } catch (e) { say(e.message); if (e.status === 404) refresh(); }
}

function seatFrame(s) {
  const seat = el('article', { className: 'place' + (s.index ? ' second' : '') });
  const portrait = el('span', { className: 'portrait' });
  portrait.setAttribute('aria-hidden', 'true');
  if (s.username) {
    portrait.textContent = Array.from(s.username)[0].toUpperCase();
  } else {
    portrait.innerHTML = '<svg width="55%" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3"><circle cx="24" cy="14" r="8"/><path d="M8 41a16 16 0 0 1 32 0"/></svg>';
  }
  if (s.account_id) {
    const presence = el('span', { className: s.online ? 'presence online' : 'presence', title: s.online ? 'Online' : 'Away' });
    presence.setAttribute('aria-label', presence.title);
    portrait.append(presence);
  }
  const role = s.host ? 'Host' : 'Seat ' + (s.index + 1);
  const ownSeat = s.account_id && s.account_id === view.you;
  const detail = s.pending ? 'Invitation pending' : s.elo != null ? 'Elo ' + s.elo : !s.account_id ? 'Available' : '';
  const identity = el('div', { className: 'identity' },
    el('small', {}, role + (ownSeat ? ' · You' : '')),
    el('strong', {}, s.username || 'Open seat'));
  if (detail) identity.append(el('span', {}, detail));
  seat.innerHTML = '<svg class="land" aria-hidden="true" viewBox="0 0 270 80" preserveAspectRatio="none"><use href="#pg-badge-scene"/></svg>';
  seat.append(portrait, identity);
  return seat;
}

function seatCard(s) {
  const host = view.is_host;
  const seat = seatFrame(s);
  if (s.account_id) {                                                   // a player is seated

    if (host && !s.host) {
      const rm = el('button', { type: 'button', className: 'quiet remove' }, 'Remove player');
      rm.onclick = () => act('/' + id + '/kick', { account_id: s.account_id });
      seat.append(el('div', { className: 'seat-action' }, rm));
    }
    return seat;
  }
  if (s.pending) {                                                      // invited: the seat looks taken, behind a white filter until the player accepts

    const inv = host && (view.invites || []).find((i) => i.seat === s.index && i.status === 'pending');
    if (inv) {
      const cancel = el('button', { type: 'button', className: 'quiet join' }, 'Cancel invitation');
      cancel.onclick = () => act('/' + id + '/invites/' + inv.id + '/cancel', {});
      seat.append(el('div', { className: 'seat-action' }, cancel));
    }
    seat.classList.add('invited');
    return seat;
  }
  seat.classList.add('free');
  if (view.status !== 'open') return seat;
  if (host) {                                                           // the host offers the seat to an online player
    if (invitingSeat !== s.index) {
      const open = el('button', { type: 'button', className: 'quiet join' }, 'Invite player');
      open.onclick = () => { invitingSeat = s.index; inviteText = ''; draw(); if (searchBox) searchBox.focus(); };
      seat.append(el('div', { className: 'seat-action' }, open));
    } else seat.append(el('div', { className: 'invite-form' }, ...inviteForm(s.index)));
    const declined = (view.invites || []).filter((i) => i.status === 'declined' && i.seat === s.index);
    if (declined.length) seat.append(el('span', { className: 'declined' }, declined.map((d) => d.username + ' declined the invitation.').join(' ')));
  } else if (!view.is_member) {                                         // a visitor takes the seat by clicking it
    const take = el('button', { type: 'button', className: 'quiet join' }, 'Take this seat');
    take.onclick = () => { if (!window.arkAccount) { say('Log in to join a lobby.'); const b = document.querySelector('#acctbar button'); if (b) b.click(); return; } act('/' + id + '/join', { seat: s.index }); };
    seat.append(el('div', { className: 'seat-action' }, take));
  } else seat.append(el('span', { className: 'note' }, 'Waiting for a player to join.'));
  return seat;
}

function inviteForm(index) {
  const input = el('input', { type: 'text', placeholder: 'Type a username', autocomplete: 'off', 'aria-label': 'Username to invite' });
  const list = el('div', { className: 'suggest', hidden: true });
  const send = async (name) => { invitingSeat = null; inviteText = ''; await act('/' + id + '/invite', { username: name, seat: index }); };
  let seq = 0;
  input.value = inviteText;                                              // (a redraw while the host types or the search runs keeps the text)
  input.oninput = async () => {
    inviteText = input.value;
    const mine = ++seq;
    try {
      const d = await call('/online?q=' + encodeURIComponent(input.value));
      if (mine !== seq) return;
      list.replaceChildren(...d.names.map((n) => { const b = el('button', { type: 'button', className: 'quiet' }, n); b.onclick = () => send(n); return b; }));
      list.hidden = !d.names.length;
      if (!d.names.length && input.value.trim()) { list.replaceChildren(el('span', { className: 'note' }, 'Nobody online with that name.')); list.hidden = false; }
    } catch (e) { /* ignore */ }
  };
  input.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); if (input.value.trim()) send(input.value.trim()); } if (e.key === 'Escape') { invitingSeat = null; inviteText = ''; draw(); } };
  const cancel = el('button', { type: 'button', className: 'quiet' }, 'Cancel');
  cancel.onclick = () => { invitingSeat = null; inviteText = ''; draw(); };
  searchBox = input;
  setTimeout(() => input.oninput(), 0);
  return [input, list, el('div', { className: 'row' }, cancel)];
}

function drawSettings() {
  const mode = view.mode;
  const map = view.map || (view.ark_map && view.ark_map !== 'choose' ? 'Map ' + view.ark_map : '');
  const selection = map || (view.ark_map === 'choose' || mode === 'free-select' ? 'Each player chooses' :
    mode === 'original' ? 'Standard maps' : 'Random · mirrored');
  const options = view.map_options || {};
  const alternate = { include: '1–8 and 1a–8a', replace: '1a–8a' };
  const enabled = value => value ? 'Enabled' : 'Disabled';
  const fields = [
    ['Clock', view.time_control ? clockLabel(view.time_control) : 'Untimed', '#ffab72', 0],
    ['Ranking', view.rated ? 'Rated' : 'Friendly', '#f4d27a', 1],
    ['Expansion', view.marine_worlds ? 'Marine Worlds' : 'Base', '#8fc6f0', 2],
    ['Peaceful', enabled(view.peaceful), '#f0a0ea', 3],
    ['Map selection', selection, '#7fe0cf', 4],
    ['Alternate maps', alternate[options.alt] || '1–8', '#b5e37a', 5],
    ['Map Pack 1', enabled(options.pack1), '#b8a4f5', 6],
    ['Map Pack 2', enabled(options.pack2), '#ff8fa3', 7],
  ];
  if (options.bdw) fields.push(['BDW maps', 'Enabled', '#9fe3c0', 7]);
  $('mode-label').textContent = view.mode_label;
  $('ruleset').replaceChildren(...fields.map(([label, value, color, icon]) => {
    const rule = el('div', { className: 'rule' });
    rule.style.setProperty('--t', color);
    rule.innerHTML = '<svg aria-hidden="true" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><use href="#room-rule-' + icon + '"/></svg>';
    rule.append(el('div', {}, el('dt', {}, label), el('dd', {}, value)));
    return rule;
  }));
}

function draw() {
  if (!view || gone) return;
  if (view.status === 'started' && view.game && view.is_member) { location.href = '/play.html?game=' + encodeURIComponent(view.game.game_id); return; }      // (the seat belongs to the account: no key in the link)
  $('title').textContent = `${view.host}’s table`;
  $('count').textContent = `${view.players} / ${view.seats} players`;
  drawSettings();
  const refocus = searchBox && document.activeElement === searchBox, caret = refocus ? searchBox.selectionStart : 0;
  $('seats').replaceChildren(...view.seats_detail.map(seatCard));
  if (refocus && searchBox && searchBox.isConnected) { searchBox.focus(); searchBox.setSelectionRange(caret, caret); }
  const actions = [];
  const start = $('createbtn');
  start.hidden = !view.is_host;
  if (view.is_host) {
    const busy = starting || view.status === 'starting';
    start.disabled = busy || !view.can_start;
    start.classList.toggle('busy', busy);
    start.textContent = busy ? 'Starting the game…' : 'Start game';
    start.onclick = async () => { starting = true; draw(); await act('/' + id + '/start', {}); if (!(view.status === 'started' && view.game)) { starting = false; draw(); } };
    actions.push(el('span', { className: 'note' }, busy ? 'Setting up the table: you will be taken to it in a moment.' : view.can_start ? 'Both players are here. You can start the game.' : 'Waiting for a second player.'));
  } else if (view.is_member) actions.push(el('span', { className: 'note' }, view.status === 'starting' ? 'The host started the game. Setting up the table…' : 'Waiting for ' + view.host + ' to start the game.'));
  if (view.is_member) {
    const leave = el('button', { type: 'button', className: 'quiet leave' }, view.is_host ? 'Close lobby' : 'Leave lobby');
    leave.onclick = async () => { await call('/leave', {}).catch(() => {}); location.href = '/adventure-playground'; };
    actions.push(leave);
  } else {
    if (view.status === 'started' && view.game) actions.push(el('a', { href: '/play.html?game=' + encodeURIComponent(view.game.game_id) }, 'This game has started: watch it'));
    else if (view.status === 'open' && view.players < view.seats) actions.push(el('span', { className: 'note' }, window.arkAccount ? 'Take the open seat to join ' + view.host + '.' : 'Log in to take the open seat.'));
    else if (view.full) actions.push(el('span', { className: 'note' }, 'Both seats are occupied.'));
  }
  $('actions').replaceChildren(...actions);
  if (!chatMounted) { chatMounted = true; $('chatbox').hidden = false; mountChat($('chat'), { kind: 'lobbies', id }); }
}

async function refresh() {
  clearTimeout(timer);
  if (gone) return;
  try {
    const keep = searchBox && document.activeElement === searchBox;
    const v = await call('/' + id);
    const sig = (x) => JSON.stringify([x.status, x.players, x.is_member, x.seats_detail.map((s) => [s.account_id, s.username, s.pending, s.elo, s.online]), x.invites, x.can_start]);
    if (!keep || !view || sig(v) !== sig(view)) { view = v; draw(); } else view = v;
  } catch (e) {
    if (e.status === 404) { over('This lobby is closed.'); return; }
  }
  if (!document.hidden) timer = setTimeout(refresh, pushReady() ? SAFETY_MS : POLL_MS);       // (with the push socket the hub says when the lobby changed; a tab in the background does not ask on its own)
}

if (!/^L\d+$/.test(id)) over('There is no such lobby.');
else {
  refresh();
  onPush('lobby:' + id, () => refresh());                                            // (the hub says that this lobby changed, or that somebody in it went online / away)
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  document.addEventListener('lobby-notice', () => refresh());                        // (a message, e.g. "you were removed", arrives: look at the lobby at once)
  document.addEventListener('account-changed', () => { chatMounted = false; refresh(); });
}
