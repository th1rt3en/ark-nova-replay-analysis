// [module] The chat window of the play page: a window at the bottom right of the screen (over the foot of the sidebar), closed to its header or open. The header shows the number of new
// messages while it is closed. Open or closed is remembered per browser (`chatWin` in localStorage); it never opens by itself. `onUnread(n)` is given to `mountChat` (chat.js).
import { $ } from './util.js';

const KEY = 'chatWin';
let chat = () => null;
const win = () => $('chatwin');

function setOpen(open, remember = true) {
  const w = win(); if (!w) return;
  w.classList.toggle('closed', !open);
  $('chathead').setAttribute('aria-expanded', String(open));
  if (remember) { try { localStorage.setItem(KEY, open ? 'open' : 'closed'); } catch (e) { /* private window */ } }
  if (open) {
    const c = chat(); if (c) c.seen();
    const badge = w.querySelector('.chatbadge'); if (badge) badge.hidden = true;
    const list = w.querySelector('.chatlist'); if (list) list.scrollTop = list.scrollHeight;
    const input = w.querySelector('.chatinput'); if (input && remember) input.focus();
  }
}
/** Shows the window and wires its header. `getChat()` returns the chat that `mountChat` made (after it was mounted). Returns the `onUnread` function for `mountChat`. */
export function chatWindow(getChat) {
  chat = getChat;
  const w = win();
  if (!w) return () => {};
  w.hidden = false;
  let open = false;
  try { open = localStorage.getItem(KEY) === 'open'; } catch (e) { /* private window */ }
  $('chathead').onclick = () => setOpen(w.classList.contains('closed'));
  setOpen(open, false);
  return (n) => {
    const badge = w.querySelector('.chatbadge'); if (!badge) return;
    const closed = w.classList.contains('closed');
    badge.textContent = n > 9 ? '9+' : String(n); badge.hidden = !n || !closed;
    w.classList.toggle('unread', !!n && closed);
  };
}
