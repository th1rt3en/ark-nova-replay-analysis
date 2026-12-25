// [module] A lobby of a custom game (web/lobby.html): the two seats and the chat. Whoever opens the link to a lobby only looks at it: a player takes an empty seat by clicking it ("Take this
// seat"). The host can remove the other player, click the empty seat to invite an online player into it (the seat then shows the invited player behind a white filter until they
// accept; if they decline it looks empty again) and start the game once both seats are taken. When the host has started it every member goes to the table (play.html) by itself,
// the others get a link to watch it. The page polls the lobby.
// A turn-based table (`view.turn_based`, a clock of days) stays open while its players are away: either of them starts the game once both seats are taken, and a player can sit at several.
// A room (`window.LOBBY_ROOM`, web/reconstruction/play-t2.html, play-bdw1.html ... play-bdw4.html; `view.room`) is a lobby without a host: whoever opens the address sees the same two seats, either player starts the game. While
// nobody sits there it has no id (live/lobbies.py `ROOMS`).
import { mountChat } from './chat.js';
import { drawRules, drawSeat, face } from './lobby-parts.js';
import { onPush, pushReady } from './push.js';
import { bringLog, logWindow } from './scavenge-log.js';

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
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const ROOM = window.LOBBY_ROOM || '';
let id = ROOM ? '' : new URLSearchParams(location.search).get('id') || '';
const POLL_MS = 2000, SAFETY_MS = 30000;                  // (without a push socket a member sees a change within about two seconds; with one the page asks only as a safety net)
let timer = 0, view = null, invitingSeat = null, searchBox = null, gone = false, chatMounted = false, chat = null, stopList = null, starting = false, inviteText = '';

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

function setView(v) {                                                   // (a room gets an id when the first player sits down, and a new one after every start)
  view = v;
  if (!ROOM || (v.id || '') === id) return;
  id = v.id || ''; chatMounted = false; guest = undefined;
  if (stopList) stopList();
  stopList = id ? onPush('lobby:' + id, () => refresh()) : null;
}

async function act(path, body) {
  say('');
  try { setView(await call(path, body)); draw(); } catch (e) { say(e.message); if (e.status === 404) refresh(); }
}

function seatFrame(s) {
  const who = [s.host ? 'Host' : '', s.account_id && s.account_id === view.you ? 'You' : ''].filter(Boolean).join(' · ');
  const seat = drawSeat(s, s.pending ? 'Invitation pending' : !s.account_id ? 'Available' : who);
  const dot = seat.querySelector('.presence');
  if (dot) dot.title = dot.getAttribute('aria-label');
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
    take.onclick = () => { if (!window.arkAccount) { say('Log in to join a lobby.'); const b = document.querySelector('#acctbar button'); if (b) b.click(); return; } act(view.room ? '/room/' + view.room + '/join' : '/' + id + '/join', { seat: s.index }); };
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

const drawSettings = () => drawRules(view);

// Scavenging: one panel with two halves and Random between them. Each half: the original player with the points at the outer edge, an arrow shape to who plays in that place now (picture and
// name on the player's colour, or Free). A player takes the place of the one they click (the other place is left to the other player); Random = decided when the game starts (no names there).
function drawSides() {
  const box = $('sides'), g = view.scavenge;
  box.hidden = !g || !view.sides;
  if (box.hidden) return;
  const mine = view.my_seat, open = view.is_member && view.status === 'open', r = g.result || {};
  const button = (side, className, ...parts) => {
    const theirs = side !== null && mine !== null && view.sides[1 - mine] === side, chosen = mine !== null && view.sides[mine] === side;
    const b = el('button', { type: 'button', className: className + (chosen ? ' on' : ''), disabled: !open || theirs }, ...parts);
    b.setAttribute('aria-pressed', String(chosen));
    b.onclick = () => act('/' + id + '/side', { side });
    return b;
  };
  const text = (className, value) => el('b', { className: className + (value.length > 11 ? ' long' : '') }, value);
  const half = (side) => {
    const p = g.players[side], k = view.sides.findIndex((s, i) => s === side && view.seats_detail[i].account_id), s = k < 0 ? null : view.seats_detail[k];
    const old = el('span', { className: 'old' }, text('nm', p && p.name ? p.name : side ? 'Second player' : 'First player'));               // (the names come with the log; the Elo is not shown, it should not influence the choice: owner 2026-12-25)
    const points = r.scores && r.scores[side];
    if (r.conceded === side) old.append(el('span', { className: 'pts' }, 'Conceded'));
    else if (points != null) old.append(el('span', { className: 'pts' + (r.winner === side ? ' won' : '') }, el('b', {}, String(points)), Math.abs(points) === 1 ? ' point' : ' points'));
    return button(side, 'half s' + side + (s ? ' p' + k : ''), old, el('span', { className: 'new' }, face(s, 'pic'), s ? text('taker', s.username) : el('span', { className: 'open' }, 'Free')));
  };
  box.replaceChildren(half(0), button(null, 'rnd', 'Random'), half(1));
}

// The host starts the game. A Scavenging game the site has no log of: one that is in this browser goes along, else the window asks the host to fetch it (`view.fetching`: both players see it).
async function startGame() {
  starting = true; say(''); draw();
  try { if (view.needs_log && !await bringLog(view)) { await act('/' + id + '/fetching', { on: true }); starting = false; draw(); return; } } catch (e) { starting = false; draw(); say(e.message); return; }
  await startTable();
}
async function startTable() {
  starting = true;
  let error = '';
  try { setView(await call('/' + id + '/start', {})); } catch (e) { error = e.message; }
  starting = view.status === 'started';
  if (error) { const v = await call('/' + id + '/fetching', { on: false }).catch(() => call('/' + id).catch(() => null)); if (v) view = v; }
  draw();
  if (error && view.status === 'open') say(error);
}

// Somebody took a seat while the host looks at another tab: the title of this tab flashes until the host comes back (or the player leaves again). No sound (owner 2026-12-24).
const TITLE = document.title;
let guest, titleTimer = 0;
function stopTitle() { clearInterval(titleTimer); titleTimer = 0; document.title = TITLE; }
function joinTitle() {
  const other = view.is_host || (view.room && view.is_member) ? view.seats_detail.find((s) => s.account_id && s.account_id !== view.you) : null, was = guest;
  guest = other ? other.account_id : null;
  if (was === undefined || was === guest) return;                                   // (the first look at the lobby, or nothing new)
  if (titleTimer) stopTitle();
  if (!other || !(document.hidden || !document.hasFocus())) return;
  const text = '\u{1F514} ' + other.username + ' joined';
  let on = true;
  document.title = text;
  titleTimer = setInterval(() => { on = !on; document.title = on ? text : TITLE; }, 1000);
}
window.addEventListener('focus', () => { if (titleTimer) stopTitle(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden && titleTimer) stopTitle(); });

const chatMe = () => (view && window.arkAccount ? { name: window.arkAccount.username, kind: view.is_member ? 'player' : 'spectator', seat: view.my_seat ?? null } : null);          // (who writes in the chat)

function draw() {
  if (!view || gone) return;
  if (view.status === 'started' && view.game && view.is_member) { location.href = '/play.html?game=' + encodeURIComponent(view.game.game_id); return; }      // (the seat belongs to the account: no key in the link)
  const leads = view.room ? view.is_member : view.is_host || (view.turn_based && view.is_member && !view.needs_log);                         // (who may start the game)
  $('title').textContent = view.room ? 'Map ' + view.room : `${view.host}’s table`;
  $('count').textContent = `${view.players} / ${view.seats} players`;
  drawSettings();
  drawSides();
  const refocus = searchBox && document.activeElement === searchBox, caret = refocus ? searchBox.selectionStart : 0;
  $('seats').replaceChildren(...view.seats_detail.map(seatCard));
  if (refocus && searchBox && searchBox.isConnected) { searchBox.focus(); searchBox.setSelectionRange(caret, caret); }
  const actions = [];                                                   // (in the header, beside Start game; whoever can start the game sees no text, the seats and the button say it: owner 2026-12-25)
  const start = $('createbtn');
  start.hidden = !leads;
  if (leads) {
    const busy = starting || view.status === 'starting';
    start.disabled = busy || !view.can_start;
    start.classList.toggle('busy', busy);
    start.textContent = busy ? 'Starting the game…' : 'Start game';
    start.onclick = startGame;
  } else if (view.is_member) actions.push(el('span', { className: 'note' }, view.status === 'starting' ? 'The host started the game. Setting up the table…' : view.fetching ? view.host + ' is fetching the log from BGA.' : 'Waiting for ' + view.host + ' to start the game.'));
  if (view.is_member) {
    const leave = el('button', { type: 'button', className: 'quiet leave' }, view.is_host ? 'Close lobby' : 'Leave lobby');
    leave.onclick = async () => { await call('/leave', { lobby_id: id }).catch(() => {}); if (ROOM) { view = null; refresh(); } else location.href = '/adventure-playground'; };
    actions.push(leave);
  } else {
    if (view.status === 'started' && view.game) actions.push(el('a', { href: '/play.html?game=' + encodeURIComponent(view.game.game_id) }, 'This game has started: watch it'));
    else if (view.status === 'open' && view.players < view.seats) actions.push(el('span', { className: 'note' }, window.arkAccount ? (view.host ? 'Take the open seat to join ' + view.host + '.' : 'Take a seat to join.') : 'Log in to take ' + (view.players ? 'the open seat.' : 'a seat.')));
    else if (view.full) actions.push(el('span', { className: 'note' }, 'Both seats are occupied.'));
  }
  $('actions').replaceChildren(...actions);
  logWindow(view, { cancel: () => act('/' + id + '/fetching', { on: false }), start: startTable, refresh });
  if (!id) $('chatbox').hidden = true;                                              // (an empty room)
  else if (!chatMounted) { chatMounted = true; $('chatbox').hidden = false; if (chat) chat.stop(); chat = mountChat($('chat'), { kind: 'lobbies', id, me: chatMe }); }
}

async function refresh() {
  clearTimeout(timer);
  if (gone) return;
  try {
    const keep = searchBox && document.activeElement === searchBox;
    const v = await call(ROOM && !(view && view.is_member) ? '/room/' + ROOM : '/' + id);
    const sig = (x) => JSON.stringify([x.status, x.players, x.is_member, x.seats_detail.map((s) => [s.account_id, s.username, s.pending, s.elo, s.online, s.avatar_url]), x.invites, x.can_start, x.sides, x.needs_log, x.fetching]);
    if (!keep || !view || sig(v) !== sig(view)) { setView(v); draw(); } else setView(v);
    joinTitle();
  } catch (e) {
    if (e.status === 404 && ROOM && view && view.is_member) { view = null; refresh(); return; }          // (the seat is gone: back to the room)
    if (e.status === 404) { over(ROOM ? e.message : 'This lobby is closed.'); return; }
  }
  if (!document.hidden) timer = setTimeout(refresh, pushReady() ? SAFETY_MS : POLL_MS);       // (with the push socket the hub says when the lobby changed)
  else if (view && view.is_member) stay();
}
// A member's tab in the background: the open socket says that the player is still there, without one the page asks now and then, so the lobby stays open and listed.
function stay() { timer = setTimeout(() => { if (document.hidden && pushReady()) stay(); else refresh(); }, SAFETY_MS); }

if (!ROOM && !/^L\d+$/.test(id)) over('There is no such lobby.');
else {
  refresh();
  onPush(ROOM ? 'list' : 'lobby:' + id, () => refresh());                                            // (the hub says that this lobby changed, or that somebody in it went online / away)
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  document.addEventListener('lobby-notice', () => refresh());                        // (a message, e.g. "you were removed", arrives: look at the lobby at once)
  document.addEventListener('account-changed', () => { chatMounted = false; refresh(); });
}
