// [module] The windows "Choose an animal" and "Choose a person" (Account settings > Picture, account-picture.js): the faces of the animal cards (web/animal_faces/, scripts/build_animal_faces.py),
// the featured ones first, then all in alphabetical order; a search and the icons as filters (within the species / within the continents one of the chosen is enough, both groups must hold, as in the card library).
// The people are ten sponsor cards, in a small window of their own (owner 2026-12-25). The Farm Cat is a sponsor card too: among the featured animals, found by the search and the icons, not under All animals.
import { el } from './account.js';

const FEATURED = ['A514', 'A404', 'A401', 'A519', 'A446', 'S267', 'A433', 'A542', 'A402', 'A423', 'A530', 'A451', 'A434', 'A498', 'A488', 'A407', 'A409', 'A417'];          // (the emu first, it is lit up; the others by name)
const TAGS = [['Predator', 'Herbivore', 'Primate', 'Reptile', 'Bird', 'SeaAnimal', 'Bear', 'Pet'], ['Africa', 'Americas', 'Asia', 'Australia', 'Europe']];          // (the names of the pictures in web/badges)
const tagOf = (badge) => badge[0].toLowerCase() + badge.slice(1);
export const faceUrl = (key) => `/animal_faces/${key}.webp`;

const lists = {};
async function load(name) {
  if (!lists[name]) {
    const res = await fetch(`/animal_faces/${name}.json`);
    if (!res.ok) throw new Error('The pictures could not be loaded.');
    lists[name] = await res.json();
  }
  return lists[name];
}

// Opens the window; answers the key of the confirmed animal ("A514") or person ("S202"), or null when it was closed. `current`: the key of the face the player has now.
export const pickAnimal = (current) => pick('animals', current);
export const pickPerson = (current) => pick('people', current);
async function pick(which, current = null) {
  const people = which === 'people', all = await load(which), byKey = new Map(all.map((a) => [a.key, a])), on = TAGS.map(() => new Set());
  let chosen = byKey.has(current) ? current : null, answer = null;

  const close = el('button', { type: 'button', className: 'account-panel-close', ariaLabel: 'Close' }, '×');
  const search = el('input', { type: 'search', placeholder: 'Search', ariaLabel: 'Search the animals', autocomplete: 'off' });
  const list = el('div', { className: 'animal-list' }), shown = el('div', { className: 'animal-chosen' });
  const cancel = el('button', { type: 'button', className: 'picbtn plain' }, 'Cancel'), confirm = el('button', { type: 'button', className: 'picbtn' }, 'Confirm');
  const groups = TAGS.map((badges, g) => el('div', { className: 'animal-tags' }, ...badges.map((badge) => {
    const b = el('button', { type: 'button', ariaLabel: badge === 'SeaAnimal' ? 'Sea animal' : badge === 'Pet' ? 'Petting zoo' : badge, ariaPressed: 'false' }, el('img', { src: `/badges/${badge}.webp`, alt: '' }));
    b.onclick = () => {
      const t = tagOf(badge), was = on[g].has(t);
      if (was) on[g].delete(t); else on[g].add(t);
      b.ariaPressed = String(!was);
      draw();
    };
    return b;
  })));
  const title = el('h2', { id: 'animal-picker-title' }, people ? 'Choose a person' : 'Choose an animal');
  const dlg = el('dialog', { className: 'account-panel night animal-picker' + (people ? ' people' : '') }, el('header', {}, title, close), ...(people ? [] : [el('div', { className: 'animal-filters' }, search, ...groups)]), list, el('footer', {}, shown, cancel, confirm));
  dlg.setAttribute('aria-labelledby', title.id);

  const face = (key) => el('img', { loading: 'lazy', width: 92, height: 92, alt: '', src: faceUrl(key) });
  const card = (a, cls = '') => {
    const b = el('button', { type: 'button', className: cls, ariaPressed: String(a.key === chosen) }, face(a.key), el('span', {}, a.name));
    b.dataset.key = a.key;
    return b;
  };
  const grid = (rows) => el('div', { className: 'animal-grid' }, ...rows);
  function draw() {
    const q = search.value.trim().toLowerCase();
    if (people) list.replaceChildren(grid(all.map((a) => card(a))));
    else if (q || on.some((s) => s.size)) list.replaceChildren(grid(all.filter((a) => a.name.toLowerCase().includes(q) && on.every((s) => !s.size || a.tags.some((t) => s.has(t)))).map((a) => card(a))));
    else list.replaceChildren(el('h3', {}, 'Featured'), grid(FEATURED.filter((k) => byKey.has(k)).map((k, i) => card(byKey.get(k), i ? '' : 'first'))), el('h3', {}, 'All animals'), grid(all.filter((a) => !a.sponsor).map((a) => card(a))));
    list.scrollTop = 0;
  }
  function choose() {
    shown.replaceChildren(...(chosen ? [face(chosen), el('b', {}, byKey.get(chosen).name)] : []));
    confirm.disabled = !chosen || chosen === current;
    for (const b of list.querySelectorAll('[data-key]')) b.ariaPressed = String(b.dataset.key === chosen);
  }
  search.oninput = draw;
  list.onclick = (e) => { const b = e.target.closest('[data-key]'); if (b) { chosen = b.dataset.key; choose(); } };
  close.onclick = cancel.onclick = () => dlg.close();
  confirm.onclick = () => { answer = chosen; dlg.close(); };
  dlg.onclick = (e) => { if (e.target === dlg) dlg.close(); };

  draw(); choose();
  const fit = () => { dlg.style.zoom = String(1 / (parseFloat(getComputedStyle(document.body).zoom) || 1)); };          // (some pages are zoomed to the window; the window keeps its size, like account-panels.js)
  fit();
  addEventListener('resize', fit);
  document.body.append(dlg);
  dlg.showModal();
  return new Promise((done) => dlg.addEventListener('close', () => { removeEventListener('resize', fit); dlg.remove(); done(answer); }, { once: true }));
}
