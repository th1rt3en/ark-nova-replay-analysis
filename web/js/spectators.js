// [module] The list of spectators of a live table: under the player boxes in the sidebar (above the log when the log lies below the boxes). The Table object of the Worker pushes
// {type: "viewers", total, list: [{id, name, guest, muted}]} to every socket (cloudflare/src/table.ts): accounts by username, people without an account as "Guest 48213". A player of the table
// and an admin have a Mute / Unmute button beside each name (`POST /api/chat/tables/<id>/mute`): a muted spectator cannot write in the chat. Without spectators the box is not there.
// `identify(ws)`: a spectator's page tells the table who it is, with the ticket of the logged-in account (the one of the lobbies' push socket) and this browser's random visitor id.
import { BINOCULARS } from './chat.js';
import { setViewers } from './chatwin.js';
import { visitorId } from './presence.js';
import { fitSidebar } from './sidebar.js';
import { S } from './state.js';
import { $, el } from './util.js';

const P = S.play;
let list = [], total = 0, socket = null, saidAs, visitor = '';
const busy = new Set();                                                    // the ids whose button waits for the server
let error = '';

const mayMute = () => (P.seat !== null && P.seat !== undefined) || ((window.arkAccount && window.arkAccount.roles) || []).includes('admin');

export async function identify(ws) {
  socket = ws; visitor = visitor || visitorId();
  const cfg = await fetch('/api/lobbies/socket', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (socket !== ws || ws.readyState !== 1) return;
  saidAs = (cfg && cfg.account) || null;
  try { ws.send(JSON.stringify({ type: 'iam', visitor, ...(cfg && cfg.ticket ? { ticket: cfg.ticket } : {}) })); } catch (e) { /* closing */ }
}

async function setMuted(v, muted) {
  if (busy.has(v.id)) return;
  busy.add(v.id); error = ''; draw();
  const r = await fetch('/api/chat/tables/' + encodeURIComponent(P.id) + '/mute', { method: 'POST', headers: { 'Content-Type': 'application/json', ...(P.token ? { 'X-Seat-Token': P.token } : {}) },
    body: JSON.stringify({ id: v.id, muted }) }).catch(() => null);
  busy.delete(v.id);
  if (r && r.ok) { const now = list.find((x) => x.id === v.id); if (now) now.muted = muted; }          // (the push says the same to everybody)
  else error = ((r && await r.json().catch(() => null)) || {}).message || 'That did not work, try again.';
  draw();
}

function draw() {
  const box = $('spectators'); if (!box) return;
  box.hidden = !list.length;
  const top = box.querySelector('ul') ? box.querySelector('ul').scrollTop : 0;
  const focus = document.activeElement && box.contains(document.activeElement) ? document.activeElement.dataset.id : null;
  const head = el('div', 'spechead'); head.innerHTML = BINOCULARS; head.append(el('span', '', 'Spectators'), el('b', '', String(total)));
  const ul = el('ul'), may = mayMute();
  for (const v of list) {
    const li = el('li', v.muted ? 'muted' : ''), name = el('span', 'specname', v.name);
    name.title = v.name;
    li.append(name);
    if (may) {
      const b = el('button', 'specmute', v.muted ? 'Unmute' : 'Mute');
      b.type = 'button'; b.dataset.id = v.id; b.disabled = busy.has(v.id);
      b.setAttribute('aria-label', (v.muted ? 'Unmute ' : 'Mute ') + v.name);
      b.onclick = () => setMuted(v, !v.muted);
      li.append(b);
    } else if (v.muted) li.append(el('span', 'spectag', 'Muted'));
    ul.append(li);
  }
  if (total > list.length) ul.append(el('li', 'specmore', 'and ' + (total - list.length) + ' more'));
  box.replaceChildren(head, ul, ...(error ? [el('p', 'specerr', error)] : []));
  ul.scrollTop = top;
  if (focus) { const b = [...box.querySelectorAll('button')].find((x) => x.dataset.id === focus); if (b) b.focus({ preventScroll: true }); }
  fitSidebar();
}

/** The number in the chat window counts the casters too, where they are known (chatwin.js). */
export function castersChanged() {
  setViewers({ casters: P.casters, spectators: list.filter((v) => !v.guest).map((v) => v.name), guests: list.filter((v) => v.guest).length + Math.max(0, total - list.length) });
}

/** The pushed list (null: the connection is gone, nobody is known). */
export function viewersPushed(m) {
  list = (m && Array.isArray(m.list) ? m.list : []).filter((v) => v && typeof v.id === 'string' && typeof v.name === 'string')
    .map((v) => ({ id: v.id, name: v.name, guest: v.guest === true, muted: v.muted === true }));
  total = Math.max(list.length, Math.floor(Number(m && m.total)) || 0);
  if (!list.length) error = '';
  draw(); castersChanged();
}

document.addEventListener('account-changed', (e) => {                      // logged in or out while watching: another name in the list; an admin gets the buttons
  if (list.length) draw();
  if (socket && socket.readyState === 1 && saidAs !== undefined && ((e.detail && e.detail.id) || null) !== saidAs) identify(socket);
});
