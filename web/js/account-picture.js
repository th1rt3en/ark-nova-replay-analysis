// [module] The Picture box of the account settings: choose an animal or a person of the cards (animal-picker.js), or upload a photo, drag and zoom it in a circle, save, remove (src/ark_nova/accounts/avatars.py is the server's side).
// The photo stays on the player's computer: only the crop is sent, as a JPEG of 256 x 256 pixels (about 20 KB, never more than MAX_BYTES), which also drops where and with what it was taken.
import { el, letterColor, nameLetter, setAccount } from './account.js';
import { pickAnimal, pickPerson } from './animal-picker.js';

const SIZE = 256, MAX_BYTES = 60_000, MAX_FILE = 10 * 1024 * 1024, TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const STAGE = 300, PAD = 14, HOLE = STAGE - 2 * PAD, ZOOM = 4;                  // (the window, the circle in it: account-panels.css `.picstage`)
const NO_USE = 'This file could not be used. Choose a JPG, PNG or WebP picture.';

async function send(path, body) {
  const res = await fetch('/api/avatars' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.message || 'Something went wrong.');
  return data;
}
const button = (text, cls = '') => el('button', { type: 'button', className: ('picbtn ' + cls).trim() }, text);

function toJpeg(img, at) {
  const c = el('canvas', { width: SIZE, height: SIZE }), g = c.getContext('2d'), q = SIZE / HOLE;
  g.fillStyle = '#ffffff'; g.fillRect(0, 0, SIZE, SIZE);                        // (a see-through PNG gets a white ground)
  g.imageSmoothingQuality = 'high';
  g.drawImage(img, (at.x - PAD) * q, (at.y - PAD) * q, img.naturalWidth * at.k * q, img.naturalHeight * at.k * q);
  for (let quality = 0.86; quality > 0.3; quality -= 0.12) {
    const text = c.toDataURL('image/jpeg', quality).split(',')[1] || '';
    if (text.length * 3 / 4 <= MAX_BYTES) return text;
  }
  throw new Error(NO_USE);
}

export function mountPicture(root) {
  const msg = el('p', { className: 'small acctmsg', hidden: true });
  msg.setAttribute('role', 'alert');
  const tell = (text) => { msg.textContent = text || ''; msg.hidden = !text; };
  const view = el('div');
  root.replaceChildren(view, msg);

  function rest() {
    const account = window.arkAccount || {}, letter = () => el('span', { className: 'picface', style: `background:${letterColor(account.username || '?')}` }, nameLetter(account.username));
    const face = account.avatar_url ? el('img', { className: 'picface', src: account.avatar_url, alt: '' }) : letter();
    if (account.avatar_url) face.onerror = () => face.replaceWith(letter());
    const file = el('input', { type: 'file', accept: TYPES.join(','), hidden: true }), pick = button('Upload a picture', 'upload'), animal = button('Choose an animal'), person = button('Choose a person');
    for (const [b, open] of [[animal, pickAnimal], [person, pickPerson]]) b.onclick = async () => {
      tell(''); b.disabled = true;
      try {
        const has = /^\/animal_faces\/([AS]\d{3})\./.exec(account.avatar_url || ''), key = await open(has && has[1]);
        if (key) { setAccount((await send('/animal', { animal: key })).account); rest(); return; }
      } catch (e) { tell(e.message); }
      b.disabled = false;
    };
    pick.onclick = () => { tell(''); file.click(); };
    file.onchange = () => { if (file.files[0]) open(file.files[0]); file.value = ''; };
    const btns = el('div', { className: 'picbtns' }, animal, person, pick, file);
    if (account.avatar_url) {
      const rm = button('Remove', 'remove');
      rm.onclick = async () => {
        rm.disabled = true; tell('');
        try { setAccount((await send('/remove', {})).account); rest(); } catch (e) { tell(e.message); rm.disabled = false; }
      };
      btns.append(rm);
    }
    view.replaceChildren(el('div', { className: 'picrow' }, face, btns));
  }

  function open(f) {
    if (!TYPES.includes(f.type)) return tell(NO_USE);
    if (f.size > MAX_FILE) return tell('That picture is too large (10 MB at most).');
    const url = URL.createObjectURL(f), img = new Image();
    img.onload = () => { tell(''); crop(img, url); };
    img.onerror = () => { URL.revokeObjectURL(url); tell(NO_USE); };
    img.src = url;
  }

  function crop(img, url) {
    const min = HOLE / Math.min(img.naturalWidth, img.naturalHeight), at = { k: min, x: STAGE / 2 - img.naturalWidth * min / 2, y: STAGE / 2 - img.naturalHeight * min / 2 };
    const stage = el('div', { className: 'picstage', tabIndex: 0 }, img), zoom = el('input', { type: 'range', min: 0, max: 100, value: 0 });
    stage.setAttribute('aria-label', 'Your picture: drag it, or move it with the arrow keys');
    img.alt = ''; img.draggable = false;
    zoom.setAttribute('aria-label', 'Zoom');
    const put = () => {                                                         // (the picture always fills the circle)
      at.x = Math.min(PAD, Math.max(STAGE - PAD - img.naturalWidth * at.k, at.x));
      at.y = Math.min(PAD, Math.max(STAGE - PAD - img.naturalHeight * at.k, at.y));
      img.style.transform = `translate(${at.x}px, ${at.y}px) scale(${at.k})`;
    };
    const zoomTo = (k) => {
      k = Math.min(min * ZOOM, Math.max(min, k));
      const f = k / at.k, m = STAGE / 2;
      at.x = m - (m - at.x) * f; at.y = m - (m - at.y) * f; at.k = k;
      zoom.value = Math.log(k / min) / Math.log(ZOOM) * 100;
      put();
    };
    zoom.oninput = () => zoomTo(min * ZOOM ** (zoom.value / 100));
    stage.addEventListener('wheel', (e) => { e.preventDefault(); zoomTo(at.k * (e.deltaY < 0 ? 1.1 : 1 / 1.1)); }, { passive: false });
    stage.onpointerdown = (e) => {
      stage.setPointerCapture(e.pointerId);
      const scale = stage.getBoundingClientRect().width / stage.offsetWidth || 1;      // (the page may be zoomed to the window)
      let x = e.clientX, y = e.clientY;
      stage.onpointermove = (m) => { at.x += (m.clientX - x) / scale; at.y += (m.clientY - y) / scale; x = m.clientX; y = m.clientY; put(); };
    };
    stage.onpointerup = stage.onpointercancel = () => { stage.onpointermove = null; };
    stage.onkeydown = (e) => {
      const d = { ArrowLeft: [-8, 0], ArrowRight: [8, 0], ArrowUp: [0, -8], ArrowDown: [0, 8] }[e.key];
      if (d) { e.preventDefault(); at.x += d[0]; at.y += d[1]; put(); }
    };
    const save = button('Save'), cancel = button('Cancel', 'plain');
    const back = () => { URL.revokeObjectURL(url); rest(); };
    cancel.onclick = () => { tell(''); back(); };
    save.onclick = async () => {
      save.disabled = cancel.disabled = true; tell('');
      try { setAccount((await send('', { image: toJpeg(img, at) })).account); back(); }
      catch (e) { tell(e.message); save.disabled = cancel.disabled = false; }
    };
    view.replaceChildren(el('div', { className: 'piccrop' }, stage, el('div', { className: 'picside' }, el('label', { className: 'piczoom' }, '−', zoom, '+'), el('div', { className: 'picbtns' }, save, cancel))));
    put();
  }
  rest();
}
