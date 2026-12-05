// One Science Library ambience player. Each scene binds its own controls.
const KEY = 'libraryHallSound', TIME = 'libraryHallTime', AT = 'libraryHallAt';
const VOLUME_KEY = 'libraryVolume', VOLUME = .25, FADE_IN = 500, FADE_OUT = 160;
// (the storage object is looked up inside the try: where the browser refuses storage, reading `localStorage` itself throws)
const storeOf = (which) => (which === 'session' ? sessionStorage : localStorage);
const get = (k, which) => { try { return storeOf(which).getItem(k); } catch { return null; } };
const put = (k, v, which) => { try { storeOf(which).setItem(k, v); } catch { /* not remembered */ } };
const storedVolume = Number(get(VOLUME_KEY) || get('libraryTileVolume'));
let level = storedVolume > 0 && storedVolume <= 1 ? storedVolume : .5;
let want = get(KEY) === '1', zeroed = false;
const listeners = new Set(), controls = new Set();
const refreshControls = () => controls.forEach((refresh) => refresh());

export const getSoundVolume = () => want ? level : 0;
export const isSoundOn = () => want;
export const isPlaying = () => !snd.paused;
export function onSoundChange(fn, signal) {
  listeners.add(fn);
  signal?.addEventListener('abort', () => listeners.delete(fn), { once: true });
}

const snd = new Audio('/sounds/library_ambience.mp3');
snd.loop = true;
snd.preload = want ? 'auto' : 'none';
snd.volume = VOLUME * level;

let fade = 0, leaving = null;           // leaving: the page is being left (the function that goes on): no other fade may replace the fade-out
function ramp(to, ms, done) {            // volume ramp (a fade is a short series of steps: an <audio> element has no gain node)
  if (leaving && done !== leaving) return;
  cancelAnimationFrame(fade); const from = snd.volume, t0 = performance.now();
  const step = (now) => { const k = Math.max(0, Math.min(1, (now - t0) / ms)); snd.volume = Math.max(0, Math.min(1, from + (to - from) * k)); if (k < 1) fade = requestAnimationFrame(step); else if (done) done(); };
  fade = requestAnimationFrame(step);
}
function resumeAt() {                    // where the loop was when the last page was left, plus the time since then
  const t = parseFloat(get(TIME, 'session')), at = parseFloat(get(AT, 'session'));
  if (!Number.isFinite(t) || t <= 0 || !snd.duration) return 0;
  const gap = Number.isFinite(at) ? Math.max(0, Math.min(10, (Date.now() - at) / 1000)) : 0;
  return (t + gap) % snd.duration;
}
let pendingStart = null, restorePosition = true;
function restore() {
  if (!restorePosition) return;
  restorePosition = false;
  const time = resumeAt();
  if (time > 0) snd.currentTime = time;
}

function start() {
  if (pendingStart) return pendingStart;
  if (!snd.paused) { ramp(VOLUME * level, 100); return Promise.resolve(); }
  if (snd.readyState >= 1) restore();
  snd.volume = 0;
  pendingStart = snd.play().then(() => {
    if (want) ramp(VOLUME * level, FADE_IN);
    else snd.pause();
  }).finally(() => {
    pendingStart = null;
    refreshControls();
  });
  return pendingStart;
}
snd.addEventListener('loadedmetadata', restore);

function set(on) {
  const changed = want !== on;
  want = on;
  if (on) zeroed = false;
  put(KEY, on ? '1' : '0');
  if (on) start().catch(() => {});
  else ramp(0, 200, () => { snd.pause(); snd.volume = VOLUME * level; });
  refreshControls();
  if (changed) listeners.forEach((fn) => fn(on));
}

const SOUND_BUTTON = '#roomsound, #sound, #soundbtn';
export function bindSoundControls(root, signal) {
  const btn = root.querySelector(SOUND_BUTTON);
  const input = root.querySelector('#library-volume, .libvol-range');
  const refresh = () => {
    const on = want && !snd.paused;
    if (btn) {
      btn.classList.toggle('on', on);
      btn.setAttribute('aria-pressed', String(on));
      btn.setAttribute('aria-label', on ? 'Sound on' : 'Sound off');
    }
    if (input) {
      const value = want || !zeroed ? Math.round(level * 100) : 0;
      input.value = value;
      input.style.setProperty('--volume', value + '%');
      input.setAttribute('aria-valuetext', value === 0 ? 'Muted' : value + (want ? ' percent' : ' percent, muted'));
    }
  };
  btn?.addEventListener('click', () => set(!(want && (!snd.paused || pendingStart))), { signal });
  input?.addEventListener('input', () => {
    const value = Number(input.value) / 100;
    zeroed = value === 0;
    if (value > 0) { level = value; put(VOLUME_KEY, String(level)); }
    set(value > 0);
  }, { signal });
  controls.add(refresh);
  signal?.addEventListener('abort', () => controls.delete(refresh), { once: true });
  refresh();
}

// If autoplay is blocked, the next gesture may start the remembered music.
function retryOnGesture(event) {
  if (!want || isPlaying() || event.target.closest?.(SOUND_BUTTON)) return;
  start().catch(() => {});
}
if (want) start().catch(() => {});
document.addEventListener('pointerdown', retryOnGesture);
document.addEventListener('keydown', retryOnGesture);
addEventListener('pageshow', (event) => {
  if (!event.persisted) return;
  leaving = null;
  if (want) start().catch(() => {});
});
addEventListener('pagehide', () => {
  if (!snd.paused) {
    put(TIME, String(snd.currentTime), 'session');
    put(AT, String(Date.now()), 'session');
  }
});

// Fade only for navigation that leaves the current document.
export function fadeOutThen(go, signal) {
  if (leaving) return;
  let timer;
  const abort = () => {
    clearTimeout(timer);
    leaving = null;
    if (want && isPlaying()) ramp(VOLUME * level, 100);
    go();
  };
  const finish = () => {
    if (leaving !== finish) return;
    clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
    leaving = null;
    go();
  };
  leaving = finish;
  if (snd.paused) return finish();
  signal?.addEventListener('abort', abort, { once: true });
  ramp(0, FADE_OUT, finish);
  timer = setTimeout(finish, FADE_OUT + 150);
}

addEventListener('storage', (event) => {
  if (event.key === VOLUME_KEY) {
    const value = Number(event.newValue);
    if (value > 0 && value <= 1) {
      level = value;
      if (isPlaying()) ramp(VOLUME * level, 100);
    }
  } else if (event.key === KEY) {
    want = event.newValue === '1';
    if (want) start().catch(() => {});
    else { cancelAnimationFrame(fade); snd.pause(); }
    listeners.forEach((fn) => fn(want));
  } else return;
  refreshControls();
});
