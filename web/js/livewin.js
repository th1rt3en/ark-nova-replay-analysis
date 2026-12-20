// [module] The confirm windows of live play (owner 2026-12-20): Concede, Abandon, Stop / Resume the clock. One window per key; the look is the one of the other confirm windows
// (`irrback irr-live`, the orange header). `winText` / `winBtn` / `winRow` build the body.
import { el } from './util.js';

const open = {};
export function closeWin(key) { if (open[key]) { open[key].remove(); delete open[key]; } }
export const winOpen = (key) => !!open[key];
export function showWin(key, title, nodes, onEsc) {
  closeWin(key);
  const back = el('div', 'modalback irrback irr-live livewin');
  const box = el('div', 'modalbox');
  box.setAttribute('role', 'alertdialog');
  const head = el('div', 'irrhead');
  head.append(el('span', 'irrtitle', title));
  const body = el('div', 'irrbody');
  body.append(...nodes);
  box.append(head, body);
  back.append(box);
  if (onEsc) back.addEventListener('keydown', (e) => { if (e.key === 'Escape') onEsc(); });
  document.body.append(back);
  open[key] = back;
  return back;
}
export const winText = (t) => el('p', '', t);
export function winBtn(text, cls, onclick) {
  const b = el('button', 'irrbtn ' + cls, text);
  b.type = 'button';
  b.onclick = onclick;
  return b;
}
export function winRow(...btns) {
  const r = el('div', 'modalrow');
  r.append(...btns);
  return r;
}
// a yes / no window: resolves true on the main button, false on the other (or Escape)
export function confirmWin(key, title, yes, { cls = 'go', text = '', no = 'Cancel' } = {}) {
  return new Promise((resolve) => {
    const done = (v) => { closeWin(key); resolve(v); };
    const go = winBtn(yes, cls, () => done(true));
    showWin(key, title, [...(text ? [winText(text)] : []), winRow(go, winBtn(no, 'no', () => done(false)))], () => done(false));
    go.focus();
  });
}
