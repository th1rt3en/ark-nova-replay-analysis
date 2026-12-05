// [module] The sound and settings patches of the park pages (the front page now, later the Arcade and the other pages whose own viewport has
// a sound button; not the replay / play viewer, which has its settings pop-up): a wattle-gold sound patch (click or M: mute / unmute; hover:
// a sandstone volume strip opens to the left, drag it, use the arrow keys on it, or turn the mouse wheel over the patch or the strip) and a
// bush-green settings shield. Styles: css/park-sound.css. The volume is the site's own setting (localStorage.settings: volume 0-100 and volBack,
// the level M brings back), so the viewer's settings pop-up and these patches show the same volume.
import { setAmbience } from './ambience.js?v=arc2';

const KEY = 'settings';
const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } };
const write = (patch) => { try { localStorage.setItem(KEY, JSON.stringify({ ...read(), ...patch })); } catch (e) { /* no storage */ } };
// the park pages' own settings (the switches of the panel under the shield), apart from the viewer's `settings` key: localStorage.parkSettings { id: boolean }
const PKEY = 'parkSettings';
const pread = () => { try { return JSON.parse(localStorage.getItem(PKEY) || '{}') || {}; } catch (e) { return {}; } };
export const parkSetting = (id, def) => { const v = pread()[id]; return typeof v === 'boolean' ? v : def; };
const pct = (v, dflt) => (typeof v === 'number' && v >= 0 && v <= 100 ? v : dflt);

// the mouse wheel as volume steps: one notch of a mouse wheel (100 px) = 5 points, a touchpad's small deltas add up to the same
export const WHEEL_PX_PER_POINT = 20;
export function wheelPoints(e, acc) {
  const d = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1);
  acc.v = (acc.v || 0) - d;
  const n = Math.trunc(acc.v / WHEEL_PX_PER_POINT);
  acc.v -= n * WHEEL_PX_PER_POINT;
  return n;
}

const SPEAKER = '<svg viewBox="0 0 24 24" aria-hidden="true"><path class="ic" d="M3.5 9.5h3.5l5-4v13l-5-4H3.5z"/><g class="wave"><path class="ic" d="M15.5 9a4.5 4.5 0 0 1 0 6"/><path class="ic" d="M18.3 6.5a8 8 0 0 1 0 11"/></g><g class="mute"><path class="ic" d="M15.5 9.5l5 5M20.5 9.5l-5 5"/></g></svg>';
const GEAR = (() => {
  let d = '';
  for (let i = 0; i < 8; i++) {
    const a = i * Math.PI / 4, pts = [[7.6, a - .39], [10.2, a - .24], [10.2, a + .24], [7.6, a + .39]];
    pts.forEach(([r, t], j) => { d += (i || j ? 'L' : 'M') + (12 + r * Math.cos(t)).toFixed(2) + ' ' + (12 + r * Math.sin(t)).toFixed(2); });
  }
  return '<svg viewBox="0 0 24 24" aria-hidden="true"><g class="gear"><path class="ic" d="' + d + 'Z"/><circle class="ic" cx="12" cy="12" r="3"/></g></svg>';
})();

// host: the element the patches go into (first child); ambience: the page's soundscape (ambience.js); settings: [{ id, label, hint, def }] = the switches the shield opens (stored in localStorage.parkSettings, announced to the page as the window event `parksetting` {id, value}); onSettings: what else the shield does
export function mountSoundCorner(host, { ambience = null, settings = [], onSettings = null, gear = true, tooltip = true } = {}) {   // gear: false = the sound patch alone, tooltip: false = no title on it (the Arcade)
  const st = read();
  let vol = pct(st.volume, 50), back = pct(st.volBack, vol > 0 ? vol : 50) || 50;
  const music = pct(st.musicVolume, 50) / 100;
  const box = document.createElement('div');
  box.className = 'pk-tools';
  box.innerHTML = '<div class="pk-sound"><div class="pk-vol" role="slider" tabindex="0" aria-label="Volume" aria-valuemin="0" aria-valuemax="100"><div class="pk-trk"><div class="pk-fill"></div></div></div>'
    + '<button type="button" class="pk-patch pk-snd">' + SPEAKER + '</button></div>'
    + '<button type="button" class="pk-patch pk-set" aria-label="Settings" title="Settings">' + GEAR + '</button>';
  host.prepend(box);
  const group = box.querySelector('.pk-sound'), strip = box.querySelector('.pk-vol'), trk = box.querySelector('.pk-trk'), btn = box.querySelector('.pk-snd');

  const apply = (save = true) => {
    vol = Math.max(0, Math.min(100, Math.round(vol)));
    group.classList.toggle('muted', vol === 0);
    group.style.setProperty('--v', vol / 100);
    strip.setAttribute('aria-valuenow', vol); strip.setAttribute('aria-valuetext', vol ? vol + ' %' : 'muted');
    btn.setAttribute('aria-label', vol ? 'Mute sound (M)' : 'Unmute sound (M)'); if (tooltip) btn.title = btn.getAttribute('aria-label');
    if (ambience) setAmbience(ambience, Math.min(1, vol / 100 * music * 2));   // (as settings.js: volume x ambience volume, both 50 % = 0.5)
    if (save) write({ volume: vol, volBack: back });
  };
  const setVol = (v) => { vol = v; if (Math.round(vol) > 0) back = Math.round(Math.min(100, vol)); apply(); };
  const toggle = () => { if (vol > 0) { back = vol; vol = 0; } else vol = back || 50; apply(); };

  // open while the pointer is on the patch or the strip (or while the keyboard's focus is on either), close a moment after it leaves
  let hideT = 0, dragging = false;
  const open = () => { clearTimeout(hideT); group.classList.add('open'); };
  const close = () => { if (dragging || group.querySelector(':focus-visible')) return; clearTimeout(hideT); hideT = setTimeout(() => group.classList.remove('open'), 260); };
  group.addEventListener('pointerenter', open); group.addEventListener('pointerleave', close);
  group.addEventListener('focusin', (e) => { if (e.target.matches(':focus-visible')) open(); });   // (the keyboard's focus opens it, a click's does not keep it open) group.addEventListener('focusout', () => setTimeout(close));

  btn.addEventListener('click', (e) => { e.stopPropagation(); toggle(); });
  const fromX = (e) => { const r = trk.getBoundingClientRect(); setVol(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * 100); };
  trk.addEventListener('pointerdown', (e) => { e.stopPropagation(); dragging = true; trk.setPointerCapture(e.pointerId); fromX(e); });
  trk.addEventListener('pointermove', (e) => { if (trk.hasPointerCapture(e.pointerId)) fromX(e); });
  const endDrag = () => { dragging = false; if (!group.matches(':hover')) close(); };
  trk.addEventListener('pointerup', endDrag); trk.addEventListener('pointercancel', endDrag);
  strip.addEventListener('click', (e) => e.stopPropagation());
  strip.addEventListener('keydown', (e) => {
    const step = { ArrowRight: 5, ArrowUp: 5, ArrowLeft: -5, ArrowDown: -5, PageUp: 20, PageDown: -20 }[e.key];
    if (step != null) setVol(vol + step); else if (e.key === 'Home') setVol(0); else if (e.key === 'End') setVol(100); else return;
    e.preventDefault(); e.stopPropagation();                               // (the page's arrow keys pan the map: not while the strip has them)
  });
  const acc = {};
  group.addEventListener('wheel', (e) => {                                  // up = louder, down = quieter; the page under it does not zoom or scroll
    e.preventDefault(); e.stopPropagation(); open();
    const n = wheelPoints(e, acc); if (n) setVol(vol + n);
  }, { passive: false });
  addEventListener('keydown', (e) => {
    if ((e.key !== 'm' && e.key !== 'M') || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.closest && e.target.closest('input, textarea, select, [contenteditable="true"]')) return;
    toggle();
  });
  // the settings panel: opens under the shield, closes with a second click on the shield, Esc or a click anywhere else
  const setBtn = box.querySelector('.pk-set');
  if (!gear) setBtn.remove();
  else if (settings.length) {
    const panel = document.createElement('div');
    panel.className = 'pk-panel'; panel.id = 'pk-panel'; panel.hidden = true; panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-label', 'Settings');
    panel.innerHTML = '<div class="pk-ph">Settings</div>' + settings.map((o) =>
      '<label class="pk-row"><span class="pk-txt"><b>' + o.label + '</b>' + (o.hint ? '<i>' + o.hint + '</i>' : '') + '</span>'
      + '<input type="checkbox" class="pk-sw" data-id="' + o.id + '"><span class="pk-lev" aria-hidden="true"></span></label>').join('');
    box.append(panel);
    setBtn.setAttribute('aria-haspopup', 'dialog'); setBtn.setAttribute('aria-controls', 'pk-panel'); setBtn.setAttribute('aria-expanded', 'false');
    for (const o of settings) {
      const sw = panel.querySelector('[data-id="' + o.id + '"]'); sw.checked = parkSetting(o.id, o.def);
      sw.addEventListener('change', () => {
        try { localStorage.setItem(PKEY, JSON.stringify({ ...pread(), [o.id]: sw.checked })); } catch (e) { /* no storage */ }
        dispatchEvent(new CustomEvent('parksetting', { detail: { id: o.id, value: sw.checked } }));
      });
    }
    const setOpen = (v) => { panel.hidden = !v; setBtn.setAttribute('aria-expanded', String(v)); box.classList.toggle('pk-panel-open', v); };
    setBtn.addEventListener('click', (e) => { e.stopPropagation(); setOpen(panel.hidden); if (onSettings) onSettings(); });
    panel.addEventListener('click', (e) => e.stopPropagation());
    addEventListener('click', () => { if (!panel.hidden) setOpen(false); });
    addEventListener('keydown', (e) => { if (e.key === 'Escape' && !panel.hidden) { setOpen(false); setBtn.focus(); } });
  } else setBtn.addEventListener('click', (e) => { e.stopPropagation(); if (onSettings) onSettings(); });
  apply(false);
  return { toggle, setVolume: setVol };
}
