// [module] The chat of a lobby or a table: a list of messages and a line to write one (docs: src/ark_nova/live/chat.py). `mountChat(root, { kind: 'tables' | 'lobbies' | 'series', id, token })` polls
// `GET /api/chat/<kind>/<id>?since=<seq>` every few seconds and sends with `POST`. A player of a table writes with the seat token; a spectator must be logged in (the server says so,
// the page then offers the log-in button of the account widget); the messages of spectators have binoculars in front of the name. Texts are shown as plain text, never as HTML.
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
import { onPush, pushReady } from './push.js';
const GAP_MS = 850;                                                // (the server takes one message of a sender every 800 ms: the next one waits its turn here)
const POLL_MS = 3000, SAFETY_MS = 30000;                          // (asked every 3 s without a push socket; with one the hub says when there is a message and the page asks only as a safety net)
export const BINOCULARS = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="6.7" cy="16" r="4.4"/><circle cx="17.3" cy="16" r="4.4"/><path d="M11 15.4c.6-.6 1.4-.6 2 0M3 13.5L5.4 5.5h4L11 12M21 13.5l-2.4-8h-4L13 12"/></svg>';      // (the sign of a spectator, also in chatwin.js)
const hhmm = (ms) => new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

async function openLogin() {                                        // the account widget's Log in (a page without the widget, the replay and the result page, loads it now)
  let a = document.querySelector('#acctbar button');
  if (!a) {
    try { await import('./account.js'); } catch (e) { return; }
    for (let i = 0; i < 40 && !(a = document.querySelector('#acctbar button')); i++) await new Promise((r) => setTimeout(r, 50));
  }
  if (a) a.click();
}

// The chat window of a table (chatwin.js) draws its own rows (`row`), has an icon to send (`sendIcon`) and is told every message (`onMessage(m, fresh)`, fresh = it came while the page is open).
// `me()` = who writes here, {name, kind, seat} (null: not known): with it a message is on the page the moment it is sent, before the server has answered; one that could not be sent turns red.
export function mountChat(root, { kind, id, token = null, onUnread = () => {}, row: ownRow = null, onMessage = () => {}, placeholder = 'Write a message…', sendIcon = '', me = () => null }) {
  const list = el('div', { className: 'chatlist', role: 'log', 'aria-live': 'polite' });
  const note = el('p', { className: 'chatnote', hidden: true });
  const input = el('input', { type: 'text', className: 'chatinput', maxLength: 500, placeholder, autocomplete: 'off', 'aria-label': 'Chat message' });
  const send = el('button', { type: 'submit', className: 'chatsend' }, 'Send');
  if (sendIcon) { send.innerHTML = sendIcon; send.setAttribute('aria-label', 'Send'); }
  const form = el('form', { className: 'chatform' }, input, send);
  root.replaceChildren(list, note, form);
  const mine = [];                                                  // the own messages the server has not confirmed yet: {m, row}, at the end of the list
  let last = 0, timer = 0, lastSent = 0, queue = Promise.resolve(), gone = false, unread = 0, first = true;
  const url = `/api/chat/${kind}/${encodeURIComponent(id)}`;
  const headers = () => (token ? { 'X-Seat-Token': token } : {});
  const visible = () => root.offsetParent !== null && !document.hidden;

  function say(text, login = false) {
    note.hidden = !text; note.replaceChildren(text || '');
    if (login) { const b = el('button', { type: 'button', className: 'linkbtn' }, 'Log in'); b.onclick = openLogin; note.append(' ', b); }
  }
  function draw(m) {
    if (ownRow) return ownRow(m);
    const row = el('div', { className: 'chatmsg ' + m.kind + (m.seat !== null ? ' seat' + m.seat : '') });
    const name = el('b', { className: 'chatname' });
    if (m.kind === 'spectator') name.innerHTML = BINOCULARS;
    name.append(m.name);
    row.append(el('span', { className: 'chattime' }, hhmm(m.at)), ' ', name, m.kind === 'admin' ? el('i', { className: 'chattag' }, ' (admin)') : '', ': ', el('span', { className: 'chattext' }, m.text));
    return row;
  }
  const atEnd = () => list.scrollTop + list.clientHeight >= list.scrollHeight - 30, toEnd = () => { list.scrollTop = list.scrollHeight; };
  const same = (a, b) => a.name === b.name && a.kind === b.kind && a.seat === b.seat;
  /** A message of the server: an own one that is on the page already keeps its row, any other goes before the own ones that are still on their way. */
  function add(m) {
    const k = mine.findIndex((p) => p.m.text === m.text && same(p.m, m));
    if (k >= 0) mine.splice(k, 1)[0].seq = m.seq; else list.insertBefore(draw(m), mine.length ? mine[0].row : null);
    last = m.seq;
  }
  async function poll() {
    clearTimeout(timer);
    if (gone) return;
    try {
      const res = await fetch(`${url}?since=${last}`, { headers: headers(), cache: 'no-store' });
      if (res.status === 404 || res.status === 403 || res.status === 401) { gone = res.status === 404; if (res.status !== 404) say('Log in to read this chat.', true); }
      else if (res.ok) {
        const d = await res.json();
        const stick = atEnd();
        const fresh = d.messages.filter((m) => m.seq > last);                // (two polls can be in flight at once, e.g. the one after sending and the push of the same message: show each message once)
        for (const m of fresh) { add(m); onMessage(m, !first); if (!first && !visible()) unread++; }
        if (fresh.length && (stick || first)) toEnd();
        first = false;
        if (unread && visible()) unread = 0;
        onUnread(unread);
        if (!note.dataset.keep) say('');
      }
    } catch (e) { /* offline: try again */ }
    if (!gone && !document.hidden) timer = setTimeout(poll, pushReady() ? SAFETY_MS : POLL_MS);              // (a tab in the background does not ask: the visibilitychange below asks at once)
  }
  const post = (text) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers() }, body: JSON.stringify({ text }) })
    .then(async (res) => ({ ok: res.ok, status: res.status, d: await res.json().catch(() => ({})) })).catch(() => ({ ok: false, status: 0, d: {} }));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  /** The server has taken an own message: it is drawn from the answer when nothing came before it, else the page asks for what it has missed. */
  function taken(m) {
    if (!m || m.seq > last + 1) poll();
    else if (m.seq === last + 1) { const stick = atEnd(); add(m); onMessage(m, true); if (stick) toEnd(); }
  }
  async function deliver(p) {                                         // one after the other, in the order they were written
    const pause = lastSent + GAP_MS - Date.now();
    if (pause > 0) await wait(pause);
    lastSent = Date.now();
    let r = await post(p.m.text);
    if (r.status === 429 && r.d.status === 'slow_down') { await wait(GAP_MS); lastSent = Date.now(); r = await post(p.m.text); }
    if (r.ok) {
      const m = r.d.message;
      if (m && !p.seq && !same(p.m, m)) { const k = mine.indexOf(p); if (k >= 0) mine.splice(k, 1); p.row.remove(); }          // (the server knows the writer by another name or seat: its row is the right one)
      taken(m);
      return;
    }
    const k = mine.indexOf(p);
    if (k >= 0) mine.splice(k, 1);
    const stick = atEnd();
    p.row.classList.add('failed'); p.row.dataset.text = p.m.text;
    if (!input.value) input.value = p.m.text;                         // (to send it again)
    say(r.d.message || 'The message could not be sent.', r.status === 401);
    if (stick) toEnd();                                               // (the note takes room from the list)
    note.dataset.keep = '1';                                          // (the next look for messages must not take the note away)
  }
  form.onsubmit = async (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    const who = first ? null : me();                                  // (not before the messages that are there already)
    delete note.dataset.keep; say('');
    for (const n of list.querySelectorAll('.failed')) if (n.dataset.text === text) { n.remove(); break; }          // (sent again)
    if (who) {
      const m = { seq: 0, at: Date.now(), name: who.name, kind: who.kind, seat: who.seat, text }, p = { m, row: draw(m), seq: 0 };
      mine.push(p); list.append(p.row); toEnd();
      input.value = ''; input.focus();
      queue = queue.then(() => deliver(p));
      return;
    }
    send.disabled = true;
    const r = await post(text);
    if (r.ok) { input.value = ''; taken(r.d.message); toEnd(); } else say(r.d.message || 'The message could not be sent.', r.status === 401);
    send.disabled = false; input.focus();
  };
  const off = onPush('chat:' + id, () => { if (!gone) poll(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  document.addEventListener('account-changed', () => { say(''); poll(); });
  poll();
  return { refresh: poll, seen: () => { unread = 0; onUnread(0); }, stop: () => { gone = true; clearTimeout(timer); off(); } };
}
