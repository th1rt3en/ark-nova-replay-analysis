// [module] A map code in a list of matches (match-history.js, series-table.js). An Ark960 map has its bonuses at random places: its code gets a "#" ("2a#") and a dotted line, and the pointer (or a
// tap, or the keyboard) shows the empty map as it was in that game (GET /api/games/<id>/map; owner 2026-12-25). The board is drawn by the viewer's own code (board.js), loaded at the first hover.
const el = (tag, cls, ...kids) => { const n = document.createElement(tag); if (cls) n.className = cls; n.append(...kids); return n; };
const GAP = 12, WIDTH = 620;                                            // (px of the page, which is zoomed to the window)
const boards = new Map();                                              // game id + map -> Promise of its board
document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: '/css/map-hover.css' }));
let kit = null, box = null, over = null, timer = 0, since = 0;

const get = async (url) => { const res = await fetch(url); if (!res.ok) throw new Error(String(res.status)); return res.json(); };
function loadKit() {
  window.MAP_EDITOR = true;                                            // (the viewer's modules draw, they do not start the viewer)
  kit ||= Promise.all([import('./state.js'), import('./icons.js'), import('./board.js'), get('/icons/icons.json'), get('/icons/names.json'), get('/enclosures/sprites.json')]).then(([{ S }, icons, { zooBoard }, sizes, names, sprites]) => {
    icons.applyIconNames(names); S.iconNames = names; S.sprites = sprites.sprites;
    for (const [id, icon] of Object.entries(sizes)) S.iconSizes[id] = icon.size;
    S.replay = { players: [{ name: '', color: '#000000' }], marine_worlds: true, steps: [] };
    return zooBoard;
  }).catch((e) => { kit = null; throw e; });
  return kit;
}
function boardOf(game, code) {                                          // (the code too: in an Ark960 game each player may have chosen their own map)
  const key = game + ' ' + code;
  if (!boards.has(key)) boards.set(key, Promise.all([loadKit(), get('/api/games/' + encodeURIComponent(game) + '/map?map=' + encodeURIComponent(code))]).then(([zooBoard, view]) => {
    const start = view.id === '13' ? [{ type: 'size-2', x: 4, y: 5, rotation: 0, cells: [[4, 5], [4, 7]], occupied: false }] : [];          // (map 13 begins with an enclosure)
    return zooBoard(view, { flags: { bonus_used: 0 }, tokens: [], buildings: start, seat: 0 }, 0);
  }).catch((e) => { boards.delete(key); throw e; }));
  return boards.get(key);
}
function place(anchor) {                                               // (measured, not computed: the page is zoomed to the window, a dialog is not, and it can be the frame of what stands in it)
  Object.assign(box.style, { left: '0px', top: '0px', width: '100px' });
  const zero = box.getBoundingClientRect(), k = zero.width / 100 || 1, scale = Number(document.body.style.zoom) || 1, a = anchor.getBoundingClientRect(), gap = GAP * scale;
  const w = Math.min(WIDTH * scale, innerWidth - 2 * gap);
  box.style.width = w / k + 'px';
  const h = box.getBoundingClientRect().height, x = Math.max(gap, Math.min(a.left + a.width / 2 - w / 2, innerWidth - w - gap));
  const y = a.top - h - gap >= gap ? a.top - h - gap : Math.max(gap, Math.min(a.bottom + gap, innerHeight - h - gap));
  box.style.left = (x - zero.left) / k + 'px';
  box.style.top = (y - zero.top) / k + 'px';
}
const scrolled = () => { if (!over) return; if (Date.now() - since < 400) place(over); else hide(); };          // (the keyboard's focus scrolls the list first)
function hide() { clearTimeout(timer); over = null; if (box) box.hidden = true; }
async function show(anchor, game, code) {
  over = anchor; since = Date.now();
  if (!box) { box = el('div', 'maphover'); box.setAttribute('role', 'tooltip'); addEventListener('scroll', scrolled, true); addEventListener('resize', hide); }
  const frame = el('div', 'maphover-board', 'Loading the map\u2026');
  (anchor.closest('dialog') || document.body).append(box);              // (the match history is a dialog: whatever lies outside it would be behind it)
  box.replaceChildren(el('b', '', 'Map ' + code), frame);
  box.hidden = false;
  place(anchor);
  try {
    const board = await boardOf(game, code.replace('#', ''));
    if (over !== anchor) return;
    frame.replaceChildren(board);
  } catch (e) { if (over === anchor) frame.textContent = 'This map cannot be shown.'; }
  if (over === anchor) place(anchor);
}

/** The code of the map of a game: plain text, or with "#" and the hover when it was an Ark960 game played here (`game`: its id). */
export function mapCode(code, ark960, game) {
  if (code === null || code === undefined || code === '') return '\u2014';
  if (!ark960) return String(code);
  if (!/^(E\d+|p\d{10,})$/.test(String(game || ''))) return code + '#';
  const a = el('span', 'mapcode', code + '#');
  a.tabIndex = 0;
  a.onpointerenter = (e) => { if (e.pointerType !== 'touch') { clearTimeout(timer); timer = setTimeout(() => show(a, game, code + '#'), 120); } };
  a.onpointerleave = (e) => { if (e.pointerType !== 'touch') hide(); };
  a.onfocus = () => show(a, game, code + '#');
  a.onblur = hide;
  a.onkeydown = (e) => { if (e.key === 'Escape') hide(); };
  return a;
}
