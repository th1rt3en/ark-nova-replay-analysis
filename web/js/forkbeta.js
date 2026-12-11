// [module] The Beta notice of the Fork (owner 2026-12-11): a lightbox over a fork page just opened from the replay's Fork button or a copied Fork URL (every time, not after F5 / Fork again), saying that the fork is in
//   beta and where to report issues (Discord). Got it, a click beside the box or Esc close it. Only the fork page (fork.js `initFork`): the replay, the sandbox and live play
//   never show it. No tooltips (owner rule).
import { el } from './util.js';

const DISCORD_URL = 'https://discord.gg/uUSQE2BEte';
const DISCORD_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M20.317 4.3698a19.7913 19.7913 0 00-4.8851-1.5152.0741.0741 0 00-.0785.0371c-.211.3753-.4447.8648-.6083 1.2495-1.8447-.2762-3.68-.2762-5.4868 0-.1636-.3933-.4058-.8742-.6177-1.2495a.077.077 0 00-.0785-.037 19.7363 19.7363 0 00-4.8852 1.515.0699.0699 0 00-.0321.0277C.5334 9.0458-.319 13.5799.0992 18.0578a.0824.0824 0 00.0312.0561c2.0528 1.5076 4.0413 2.4228 5.9929 3.0294a.0777.0777 0 00.0842-.0276c.4616-.6304.8731-1.2952 1.226-1.9942a.076.076 0 00-.0416-.1057c-.6528-.2476-1.2743-.5495-1.8722-.8923a.077.077 0 01-.0076-.1277c.1258-.0943.2517-.1923.3718-.2914a.0743.0743 0 01.0776-.0105c3.9278 1.7933 8.18 1.7933 12.0614 0a.0739.0739 0 01.0785.0095c.1202.099.246.1981.3728.2924a.077.077 0 01-.0066.1276 12.2986 12.2986 0 01-1.873.8914.0766.0766 0 00-.0407.1067c.3604.698.7719 1.3628 1.225 1.9932a.076.076 0 00.0842.0286c1.961-.6067 3.9495-1.5219 6.0023-3.0294a.077.077 0 00.0313-.0552c.5004-5.177-.8382-9.6739-3.5485-13.6604a.061.061 0 00-.0312-.0286zM8.02 15.3312c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9555-2.4189 2.157-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.9555 2.4189-2.1569 2.4189zm7.9748 0c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9554-2.4189 2.1569-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.946 2.4189-2.1568 2.4189z"/></svg>';

export function showForkBeta() {
  if (document.querySelector('.betaback')) return;
  const back = el('div', 'modalback betaback');
  const box = el('div', 'modalbox betabox');
  box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', 'Beta');
  const stamp = el('div', 'betastamp', 'Beta');
  const body = el('div', 'betabody');
  const p1 = el('p', '', "Welcome to the fork! It's still in beta, so you may run");
  p1.append(document.createElement('br'), 'into bugs, and the interface is still a work in progress.');
  const p2 = el('p', '', 'Please report any issues on our Discord server.');
  const row = el('div', 'betarow');
  const discord = el('a', 'betabtn dc'); discord.href = DISCORD_URL; discord.target = '_blank'; discord.rel = 'noopener noreferrer';
  discord.innerHTML = DISCORD_ICON; discord.append('Open Discord');
  const ok = el('button', 'betabtn ok', 'Got it'); ok.type = 'button';
  row.append(discord, ok);
  body.append(p1, p2, row);
  box.append(stamp, body);
  back.append(box);
  const done = () => { back.remove(); document.removeEventListener('keydown', onKey, true); };
  const onKey = (e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); done(); } };
  ok.onclick = done;
  back.addEventListener('mousedown', (e) => { if (e.target === back) done(); });
  document.addEventListener('keydown', onKey, true);
  document.body.append(back);
  ok.focus();
}
