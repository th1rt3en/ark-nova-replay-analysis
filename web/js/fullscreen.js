// [module] The full screen button of the control panel (replay, fork, sandbox, play), the same as F11: the Fullscreen API on the page; the button follows the real state
// (F11 is taken over by the page and uses the same API, so the button leaves it; when the browser itself was put in full screen with F11 before, which sets no `fullscreenElement`, the window is as big as the screen and only F11 leaves it).
const ENTER = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4"/></svg>';
const EXIT = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M7 3v4H3M13 3v4h4M17 13h-4v4M3 13h4v4"/></svg>';

export const inFull = () => !!document.fullscreenElement || (window.innerWidth === screen.width && window.innerHeight === screen.height);

export function initFullscreen(btn) {
  if (!btn) return;
  const sync = () => {
    const on = inFull();
    btn.innerHTML = on ? EXIT : ENTER;
    btn.title = on ? 'Leave full screen (F11)' : 'Full screen (F11)';
    btn.setAttribute('aria-label', on ? 'Leave full screen' : 'Full screen');
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  };
  const toggle = () => {
    try {
      if (document.fullscreenElement) document.exitFullscreen();
      else if (inFull()) { /* the browser's own F11 full screen (it was started before the page took the key): a page cannot leave it, F11 does */ }
      else document.documentElement.requestFullscreen?.()?.catch?.(sync);
    } catch (e) { sync(); }
  };
  btn.onclick = () => { toggle(); btn.blur(); };
  // F11 goes through the Fullscreen API too, so that the button can leave it (the browser's own F11 full screen can only be left with F11). When the browser is already in its own
  // full screen the key is left alone: it is the only way out.
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'F11' || e.ctrlKey || e.altKey || e.shiftKey || e.metaKey || e.defaultPrevented) return;
    if (inFull() && !document.fullscreenElement) return;
    e.preventDefault(); toggle();
  });
  document.addEventListener('fullscreenchange', sync);
  window.addEventListener('resize', sync);
  sync();
}
