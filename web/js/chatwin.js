// [module] The chat window of a table: at the bottom right, left of the sidebar (live play, the replay of a game of the site, the result page). It has the same width closed and open. Closed it
// is one line with the newest message, open it is the messages and a line to write (chat.js). The number at the right is how many people watch (the casters count too): a click shows
// who; without viewers it is not there. Open or closed is remembered per browser (`chatWin` in localStorage); it never opens by itself.
// The page's HTML has only the section `#chatwin` with `#chatroot` in it, the header is made here. `chatWindow()` returns the options for `mountChat`.
import { BINOCULARS } from './chat.js';
import { S } from './state.js';
import { pieceUrl } from './icons.js';
import { $, el, seatRawColor, seatText } from './util.js';

const KEY = 'chatWin';
const svg = (d, cls = '') => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const CHAT = svg('<path d="M4 4.5h16v12h-9L6 20.5v-4H4z"/>');
const CHEV = svg('<path d="M5 9l7 7 7-7"/>');
const SEND = svg('<path d="M3 11.5L21 3l-6.5 18-3.4-7.4z" fill="currentColor"/>');
const MIC = svg('<rect x="8.5" y="2.5" width="7" height="12" rx="3.5" fill="currentColor"/><path d="M5 11.5a7 7 0 0 0 14 0M12 18.5V22M8.5 22h7"/>');

const win = () => $('chatwin');
const isOpen = () => !win().classList.contains('closed');
const known = new Set();                                                   // the names that were seen casting (their messages get the microphone)
let last = null, viewers = { casters: [], spectators: [], guests: 0 }, people = false, looks = '', waiting = false;

const total = () => viewers.casters.length + viewers.spectators.length + viewers.guests;
const isCaster = (m) => m.kind === 'caster' || (m.kind === 'spectator' && known.has(m.name));

// A name with its sign: the player's cube, the microphone of a caster, the binoculars of a spectator
function who(m) {
  const seat = m.seat === 0 || m.seat === 1 ? m.seat : null, caster = isCaster(m);
  const n = el('b', 'chatwho ' + (seat !== null ? 'seat' + seat : caster ? 'caster' : 'spectator'));
  if (seat !== null) n.append(el('i', 'chatcube'));
  else if (m.kind !== 'admin') n.innerHTML = caster ? MIC : BINOCULARS;
  n.append(document.createTextNode(m.name + (m.kind === 'admin' ? ' (admin)' : '')));
  return n;
}
const messages = new WeakMap();                                            // row -> its message (the signs are drawn again when somebody turns out to cast)
function row(m) {
  const r = el('div', 'chatmsg');
  r.append(who(m), el('span', 'chattext', m.text));
  messages.set(r, m);
  return r;
}

function drawLine() {
  const line = win().querySelector('.chatline');
  if (isOpen() || !last) { line.innerHTML = CHAT; line.append(el('span', 'chatttl', 'Chat')); }
  else line.replaceChildren(who(last), el('span', 'chatlast', last.text));
}
function flash() {
  if (isOpen()) return;
  if (document.hidden) { waiting = true; return; }                          // (shown when the tab is looked at again)
  waiting = false;
  const line = win().querySelector('.chatline');
  line.classList.remove('fresh'); void line.offsetWidth; line.classList.add('fresh');
}
function drawViewers() {
  const w = win(); if (!w || !w.querySelector('.chatcount')) return;
  const n = total(), b = w.querySelector('.chatcount');
  if (!n) people = false;
  b.hidden = !n;
  b.innerHTML = BINOCULARS; b.append(String(n));
  b.setAttribute('aria-label', n === 1 ? '1 viewer' : n + ' viewers');
  b.setAttribute('aria-expanded', String(people));
  w.classList.toggle('people', people);
  const li = (icon, name, cls) => { const x = el('li', cls); x.innerHTML = icon; x.append(document.createTextNode(name)); return x; };
  w.querySelector('.chatpeople').replaceChildren(...viewers.casters.map((x) => li(MIC, x, 'caster')), ...viewers.spectators.map((x) => li(BINOCULARS, x, '')),
    ...(viewers.guests ? [li(BINOCULARS, viewers.guests === 1 ? '1 guest' : viewers.guests + ' guests', 'guests')] : []));
}
const toEnd = () => { const l = win().querySelector('.chatlist'); if (l) l.scrollTop = l.scrollHeight; };

function setOpen(open, remember = true) {
  const w = win(); if (!w) return;
  if (!open) people = false;
  w.classList.toggle('closed', !open);
  for (const b of w.querySelectorAll('.chatline, .chatchev')) b.setAttribute('aria-expanded', String(open));
  if (remember) { try { localStorage.setItem(KEY, open ? 'open' : 'closed'); } catch (e) { /* private window */ } }
  w.querySelector('.chatline').classList.remove('fresh');
  drawLine(); drawViewers();
  if (open) { toEnd(); const input = w.querySelector('.chatinput'); if (input && remember && !people) input.focus(); }
}

/** Who watches the table: {casters: [names], spectators: [names], guests: how many without an account}. Nobody = no number. */
export function setViewers(v) {
  const names = (a) => (Array.isArray(a) ? a.filter((n) => typeof n === 'string' && n) : []);
  viewers = { casters: names(v && v.casters), spectators: names(v && v.spectators), guests: Math.max(0, Math.floor(Number(v && v.guests)) || 0) };
  chatCasters(viewers.casters);
  drawViewers();
}
/** The names that cast this table now (pushed to the seats and the casters, cast.js). */
export function chatCasters(names) {
  const before = known.size;
  for (const n of names || []) known.add(n);
  const w = win(); if (known.size === before || !w || !w.querySelector('.chatline')) return;
  for (const r of w.querySelectorAll('.chatmsg')) { const m = messages.get(r); if (m && m.kind === 'spectator' && known.has(m.name)) r.firstChild.replaceWith(who(m)); }
  drawLine();
}

/** The players' colours: the cube, and the name darkened on the light body / lightened on the dark header so it can be read. Called with every drawing of the page: the colours of the seats
 *  may come or change after the chat is there. */
export function chatLooks() {
  const w = win(); if (!w || !S.replay || !S.replay.players) return;
  const urls = [0, 1].map((i) => pieceUrl('cubes', seatRawColor(i))), key = urls.join();
  if (key === looks) return;
  looks = key;
  urls.forEach((u, i) => {
    w.style.setProperty('--cube' + i, `url("${u}")`);
    w.style.setProperty('--cdark' + i, seatText(i));
    w.style.setProperty('--clight' + i, `color-mix(in srgb, ${seatRawColor(i)} 22%, #fff)`);
  });
}

/** Shows the window and wires its header. Returns the options that `mountChat` (chat.js) needs for it. */
export function chatWindow() {
  const w = win();
  if (!w) return {};
  if (!w.querySelector('.chathead')) {
    const head = el('div', 'chathead'), btn = (cls) => { const b = el('button', cls); b.type = 'button'; return b; };
    const line = btn('chatline'), count = btn('chatcount'), chev = btn('chatchev');
    chev.innerHTML = CHEV; chev.setAttribute('aria-label', 'Open or close the chat');
    count.hidden = true;
    head.append(line, count, chev);
    w.prepend(head, el('ul', 'chatpeople'));
    line.onclick = chev.onclick = () => setOpen(!isOpen());
    count.onclick = () => { people = !people; if (isOpen()) { drawViewers(); if (!people) toEnd(); } else setOpen(true); };
    document.addEventListener('visibilitychange', () => { if (!document.hidden && waiting) flash(); });
  }
  w.hidden = false;
  let open = false;
  try { open = localStorage.getItem(KEY) === 'open'; } catch (e) { /* private window */ }
  chatLooks();
  setOpen(open, false);
  return { row, placeholder: 'Message', sendIcon: SEND, onMessage: (m, fresh) => { last = m; drawLine(); if (fresh) flash(); } };
}
