// [module] Background ambience: one looping soundscape per page (web/sounds/ambience/*.mp3, 60 min each (Snowfall 30 min, 112 kbps: its hiss needs the full band), the end crossfaded into the start so the loop has no seam, all levelled to -34 LUFS like the library's hall sound).
// Used by the setting "Ambience" (settings.js, Sound tab: Volume x Ambience volume) and by the front page (landing.js, Park Nova, always on for now).
// Browsers do not let a page start sound by itself: when play() is refused, it starts at the first click or key press. It keeps playing while the tab or window is in the background, and each page starts at a random point of the hour.

export const AMBIENCE = [['park-nova', 'Park Nova'], ['jungle', 'Jungle'], ['ocean', 'Ocean'], ['rainy-night', 'Rainy Night'], ['farm', 'Farm'], ['snowfall', 'Snowfall']];
const PAGE_ONLY = ['arcade'];                                               // soundscapes of one park page, not offered by the viewer's settings (arcade: 15 min, the Arcade page)
const GAIN = { 'rainy-night': 0.65, arcade: 2 };                          // per soundscape, on top of the volume: the rain is louder than the others (about -3.7 dB); arcade: twice as loud as the levelled soundscapes, so its 50 % is the former 100 % (29 November 2026)
const OPUS = ['snowfall'];                                                // soundscapes that also exist as Opus (.webm, full band, fuller sound): used where the browser plays it, else the .mp3
const OPUS_OK = (() => { try { return new Audio().canPlayType('audio/webm; codecs="opus"') !== ''; } catch { return false; } })();
const MASTER = 0.5;                                                         // all soundscapes half as loud as first set (17 November 2026: they were too loud under the sounds)
const FADE_MS = 1500;                                                       // fade in at the start (and after a change of the soundscape)

let audio = null, current = null, level = 0, armed = false, fade = 0;

const ramp = (a, to) => {                                                    // fade the element to the level `to`
  clearInterval(fade);
  const from = a.volume, t0 = performance.now();
  fade = setInterval(() => { const k = Math.min(1, (performance.now() - t0) / FADE_MS); a.volume = from + (to - from) * k; if (k >= 1) clearInterval(fade); }, 40);
};

const start = () => {
  if (!audio) return;
  const a = audio;
  a.play().then(() => { a.preload = 'auto'; ramp(a, level); }, arm);    // (playing: from now on the browser may load ahead)
};

function arm() {                                                           // play() was refused (no click on the page yet): try again at the first click or key
  if (armed) return; armed = true;
  const go = () => { armed = false; for (const t of ['pointerdown', 'keydown', 'touchend']) document.removeEventListener(t, go, true); start(); };
  for (const t of ['pointerdown', 'keydown', 'touchend']) document.addEventListener(t, go, true);
}

// (no pause while the tab or window is hidden: the soundscape keeps playing in the background like a music video; browsers only stop it when the audio was never started)
document.addEventListener('visibilitychange', () => { if (audio && audio.paused && !document.hidden) start(); });

// name: one of AMBIENCE (or 'off' / null = silence); volume: 0-1, the level of the element
export function setAmbience(name, volume) {
  const want = AMBIENCE.some(([v]) => v === name) || PAGE_ONLY.includes(name) ? name : null;
  level = Math.max(0, Math.min(1, volume * (GAIN[want] ?? 1) * MASTER));
  if (want === current) { if (audio && !audio.paused) { clearInterval(fade); audio.volume = level; } return; }
  current = want;
  if (audio) { clearInterval(fade); audio.pause(); audio.removeAttribute('src'); audio.load(); audio = null; }
  if (!want) return;
  const a = new Audio('/sounds/ambience/' + want + (OPUS.includes(want) && OPUS_OK ? '.webm' : '.mp3'));
  a.loop = true; a.preload = 'metadata'; a.volume = 0;                     // only the header until it may play (most visits never click)
  a.addEventListener('loadedmetadata', () => { if (a.currentTime < 1 && isFinite(a.duration)) try { a.currentTime = Math.random() * a.duration * 0.9; } catch { /* the server does not allow seeking: from the start */ } }, { once: true });
  audio = a;
  start();
}
