// The account widget in the top right corner (Log in / Sign up, or the account menu), on every page that includes this module (docs/accounts_plan.md): the red ticket on the park's front page, a round
// picture with a grey ring everywhere else (owner 2026-12-25).
// It asks GET /api/auth/me and shows nothing when the accounts are not switched on (404).
import { localDate } from '/js/localtime.js';
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };

async function call(path, body) {
  const res = await fetch('/api/auth/' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: res.status, code: data.status });
  return data;
}

const bar = el('div', { id: 'acctbar' });
const dlg = el('dialog', { id: 'acctdlg', className: 'acctdlg' });
let account = null;
let accountChangedLocally = false;
const topbar = document.querySelector('header.topbar');                         // the strip of the admin and the casting page
const movebar = topbar || document.querySelector('body.viewer .movebar, body.pgx .pgbar');        // the viewer pages (the play page, the mini games), the Adventure Playground's band and those strips: the widget sits at the right end of the top row
if (movebar) { bar.classList.add('inmovebar'); movebar.append(bar); }
// The strip is as high as the band of the Adventure Playground, which is laid out at 1920 px and zoomed to the window (lobby.js `fitLobby`); the rest of these pages is not zoomed (owner 2026-12-22).
if (topbar) {
  const fit = () => { const w = document.documentElement.clientWidth, k = w >= 980 ? w / 1920 : 1; topbar.style.zoom = k === 1 ? '' : k.toFixed(4); };
  fit();
  new ResizeObserver(fit).observe(document.documentElement);
}
const PARK = document.body.classList.contains('parkmap');                       // the park's front page keeps the red ticket, which was made for it; every other page has the round picture (owner 2026-12-25)
if (!PARK) bar.classList.add('ticketbar', 'roundbar');                              // (from the start: the empty widget is never drawn as a box while the account is asked for)

// ---- the ticket (owner 2026-12-18, option B of "Account ticket menu mock"): the same red admission ticket logged in or out, no name and no text. Logged out a click opens
// Log in / Sign up; logged in the player's picture (`account.avatar_url`, account-picture.js) or the letter of the name replaces the person sign and a click (the star) opens the menu.
// The styles come with this module (`TICKET_CSS`), so every page with the widget draws it the same way.
const TICKET_CSS = `
@font-face { font-family: 'Tix Head'; font-weight: 800; font-display: swap; src: url(/fonts/bricolage-grotesque-800.woff2) format('woff2'); }
@font-face { font-family: 'Tix Text'; font-weight: 500; font-display: swap; src: url(/fonts/archivo-w78-500.woff2) format('woff2'); }
@font-face { font-family: 'Tix Text'; font-weight: 600; font-display: swap; src: url(/fonts/archivo-w78-600.woff2) format('woff2'); }
@font-face { font-family: 'Tix Text'; font-weight: 700; font-display: swap; src: url(/fonts/archivo-w78-700.woff2) format('woff2'); }
html body #acctbar.ticketbar.ticketbar { background: none; border: 0; border-radius: 0; box-shadow: none; padding: 0; gap: 0; height: auto; }
html body #acctbar.ticketbar.ticketbar.inmovebar { position: relative; top: auto; right: auto; align-self: center; margin-left: 12px; }
html body #acctbar.ticketbar.ticketbar:not(.inmovebar) { position: fixed; }
html body .account #acctbar.ticketbar.ticketbar { position: relative; top: auto; right: auto; }          /* (the front page: in the row of the sound and settings buttons, landing.js) */
#acctbar.ticketbar > button.tk { all: unset; box-sizing: border-box; display: block; width: 108px; height: 58px; cursor: var(--cur-hand, pointer); transition: transform .12s; }
#acctbar.ticketbar > button.tk svg { display: block; overflow: visible; filter: drop-shadow(0 4px 0 #17262B); transition: filter .12s; }
#acctbar.ticketbar > button.tk:hover { transform: translateY(-2px); }
#acctbar.ticketbar > button.tk:hover svg { filter: drop-shadow(0 6px 0 #17262B); }
#acctbar.ticketbar > button.tk:active { transform: translateY(3px); }
#acctbar.ticketbar > button.tk:active svg { filter: drop-shadow(0 1px 0 #17262B); }
#acctbar.ticketbar > button.tk:focus-visible { outline: 3px solid #fff; outline-offset: 3px; border-radius: 10px; }
#acctbar #acctmenu { position: absolute; right: 0; top: calc(100% + 18px); z-index: 2100; width: 276px; background: #17262B; border: 2px solid #2E4C54; border-radius: 14px; box-shadow: 0 14px 34px rgba(0, 0, 0, .45);
  color: #E9F1F2; padding: 6px; font: 600 15.5px/1.3 'Tix Text', system-ui, sans-serif; text-align: left; text-shadow: none; letter-spacing: 0; }
#acctbar #acctmenu::before { content: ""; position: absolute; right: 12px; top: -9px; width: 16px; height: 16px; background: #17262B; border-left: 2px solid #2E4C54; border-top: 2px solid #2E4C54; transform: rotate(45deg); }
#acctbar #acctmenu .hd { display: flex; align-items: center; gap: 12px; padding: 12px 12px 14px; border-bottom: 1px solid #2E4C54; margin-bottom: 6px; }
#acctbar #acctmenu .hd svg { flex: none; }
#acctbar #acctmenu .nm { font: 800 19px/1.15 'Tix Head', system-ui, sans-serif; overflow-wrap: anywhere; }
#acctbar #acctmenu .rt { font: 500 13px 'Tix Text', system-ui, sans-serif; color: #9DB3B8; }
#acctbar #acctmenu .it { all: unset; box-sizing: border-box; width: 100%; display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 9px; cursor: var(--cur-hand, pointer); color: #E9F1F2; font: 600 15.5px/1.3 'Tix Text', system-ui, sans-serif; }
#acctbar #acctmenu .it:hover, #acctbar #acctmenu .it:focus-visible { background: #24393F; outline: none; }
#acctbar #acctmenu .it:focus-visible { box-shadow: inset 0 0 0 2px #E9A81B; }
#acctbar #acctmenu .it svg { flex: none; stroke: #7FC4D2; }
#acctbar #acctmenu .sub { display: block; font: 500 12.5px 'Tix Text', system-ui, sans-serif; color: #9DB3B8; }
#acctbar #acctmenu .sep { border-top: 1px solid #2E4C54; margin: 6px 4px; }
#acctbar #acctmenu .out, #acctbar #acctmenu .out svg { color: #F08A72; stroke: #F08A72; }
#acctbar #acctmenu .bd { margin-left: auto; background: #D2553A; color: #fff; font: 700 12px 'Tix Text', system-ui, sans-serif; border-radius: 9px; padding: 1px 7px; }
#acctbar #acctmenu .live { margin-left: auto; flex: none; width: 9px; height: 9px; border-radius: 50%; background: #5FD07A; box-shadow: 0 0 0 3px rgba(95, 208, 122, .25); }
@media (prefers-reduced-motion: reduce) { #acctbar.ticketbar > button.tk, #acctbar.ticketbar > button.tk svg { transition: none; } }
`;
// ---- the round picture of every other page (owner 2026-12-25): flat, a grey ring that gets lighter on hover and while the menu is open; the letter or the person sign in it when there is no picture.
// The class `ticketbar` stays (the pages place the widget by it), `roundbar` comes with it.
const RING = '#6E9AA3', DISC = '#174552', PALE = '#E4F4F6';
const ROUND_CSS = `
@font-face { font-family: 'Acct Letter'; font-weight: 700; font-display: swap; src: url(/fonts/nunito-sans-latin-700-normal.woff2) format('woff2'); }
html body #acctbar.ticketbar.roundbar:not(.inmovebar) { top: 10px; right: 24px; }
html body #acctbar.ticketbar.roundbar.inmovebar { margin-right: 10px; }          /* (as far from the edge as the question mark at the other end of the Adventure Playground's band) */
#acctbar.ticketbar.roundbar > button.tk, #acctbar.ticketbar.roundbar > button.tk:hover, #acctbar.ticketbar.roundbar > button.tk:active { width: 60px; height: 60px; border-radius: 50%; transform: none; }
#acctbar.ticketbar.roundbar > button.tk svg, #acctbar.ticketbar.roundbar > button.tk:hover svg, #acctbar.ticketbar.roundbar > button.tk:active svg { width: 100%; height: 100%; filter: none; }
#acctbar.roundbar .ring { stroke: ${RING}; transition: stroke .12s; }
#acctbar.roundbar > button.tk:hover .ring, #acctbar.roundbar > button.tk[aria-expanded="true"] .ring { stroke: #C1E3F2; }
#acctbar.ticketbar.roundbar > button.tk:focus-visible { border-radius: 50%; }
#acctbar.roundbar #acctmenu::before { right: 19px; }
html body.mapeditor #acctbar.ticketbar.roundbar { top: 5px; }          /* (the Drawing Board's strip is lower) */
html body.mapeditor #acctbar.ticketbar.roundbar > button.tk { width: 48px; height: 48px; }
html body.mapeditor #acctbar.roundbar #acctmenu::before { right: 13px; }
`;
const SVGNS = 'http://www.w3.org/2000/svg';
const ICON = {
  history: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v4h4"/><path d="M12 7v5l3 2"/>',
  sliders: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
  logout: '<path d="M14 4h5v16h-5"/><path d="M10 8l-4 4 4 4"/><path d="M6 12h10"/>',
  person: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4.5-7 8-7s7 2 8 7"/>',
  play: '<path d="M7 5l12 7-12 7z"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
};
const icon = (k) => `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[k]}</svg>`;
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const PERSON = '<g transform="translate(20.2 8.5) scale(1.65)"><circle cx="12" cy="8" r="4.6" fill="#FFF7E6" stroke="#17262B" stroke-width="1.8"/><path d="M3.5 21.5c1-5 4.5-7 8.5-7s7.5 2 8.5 7z" fill="#FFF7E6" stroke="#17262B" stroke-width="1.8" stroke-linejoin="round"/></g>';
const picture = (url, cx, cy, r, id) => `<clipPath id="${id}"><circle cx="${cx}" cy="${cy}" r="${r}"/></clipPath><image href="${esc(url)}" x="${cx - r}" y="${cy - r}" width="${2 * r}" height="${2 * r}" preserveAspectRatio="xMidYMid slice" clip-path="url(#${id})"/><circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="#17262B" stroke-width="2"/>`;
// a player without a picture: the first letter of the name in a circle; `letterColor` = the player's colour in the Picture box and the lists of tables, on the ticket and in its menu it is a pale
// tint of the ticket (owner 2026-12-22)
const LETTER_COLORS = ['#F4B63F', '#6FD3A8', '#9EC9F2', '#F0A6CF', '#F2B59E', '#C5ADF2', '#B5E37A'];
export const nameLetter = (name) => (Array.from(String(name || '?'))[0] || '?').toUpperCase();
export const letterColor = (name) => LETTER_COLORS[[...String(name)].reduce((a, c) => a + c.charCodeAt(0), 0) % LETTER_COLORS.length];
const letter = (cx, cy, r) => `<circle cx="${cx}" cy="${cy}" r="${r}" fill="#FFD9CB" stroke="#17262B" stroke-width="2"/><text x="${cx}" y="${cy + r * 0.38}" text-anchor="middle" font-family="'Tix Head', system-ui, sans-serif" font-weight="800" font-size="${r * 1.12}" fill="#17262B">${esc(nameLetter(account.username))}</text>`;
// A letter in the middle of its circle in all directions: by the ink of the glyph, not by its advance width and the line (an L or a J would sit off the middle). Measured with the font that is
// there: `centreLetters` moves the letters again when the font has arrived.
const LETTER_FONT = "'Acct Letter', system-ui, sans-serif";
const ruler = PARK ? null : document.createElement('canvas').getContext('2d');
function inkAt(ch, cx, cy, size) {
  ruler.font = `700 200px ${LETTER_FONT}`; ruler.textAlign = 'left';
  const t = ruler.measureText(ch), v = ch === 'Q' ? ruler.measureText('O') : t, k = size / 200;          // (a Q by its round body: with its tail it looks too high)
  return [cx - (t.actualBoundingBoxRight - t.actualBoundingBoxLeft) / 2 * k, cy + (v.actualBoundingBoxAscent - v.actualBoundingBoxDescent) / 2 * k];
}
const centreLetters = () => { for (const t of bar.querySelectorAll('text[data-at]')) { const [x, y] = inkAt(t.textContent, ...t.dataset.at.split(' ').map(Number)); t.setAttribute('x', x.toFixed(2)); t.setAttribute('y', y.toFixed(2)); } };
// the round picture, `size` px wide: the player's picture, the first letter of the name or (logged out) the person sign on a dark disc, and the ring
function roundSvg(size, ring, id) {
  const c = size / 2, r = c - ring / 2;
  const disc = `<circle cx="${c}" cy="${c}" r="${r}" fill="${DISC}"/>`;
  let face;
  if (!account) face = `<g transform="translate(${c} ${c}) scale(${size * 0.0245}) translate(-12 -12.45)" fill="${PALE}"><circle cx="12" cy="8" r="4.6"/><path d="M3.5 21.5c1-5 4.5-7 8.5-7s7.5 2 8.5 7z"/></g>`;
  else if (account.avatar_url) face = `<clipPath id="${id}"><circle cx="${c}" cy="${c}" r="${r}"/></clipPath><image href="${esc(account.avatar_url)}" x="${c - r}" y="${c - r}" width="${2 * r}" height="${2 * r}" preserveAspectRatio="xMidYMid slice" clip-path="url(#${id})"/>`;
  else {
    const ch = nameLetter(account.username), fs = size * 0.48, [x, y] = inkAt(ch, c, c, fs);
    face = `<text data-at="${c} ${c} ${fs}" x="${x.toFixed(2)}" y="${y.toFixed(2)}" font-family="${LETTER_FONT}" font-weight="700" font-size="${fs}" text-rendering="geometricPrecision" fill="${PALE}">${esc(ch)}</text>`;
  }
  return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-hidden="true">${disc}${face}<circle class="ring" cx="${c}" cy="${c}" r="${r}" fill="none" stroke="${RING}" stroke-width="${ring}"/></svg>`;
}
const faceSvg = (open) => (PARK ? ticketSvg(open) : roundSvg(60, 2.5, 'tkpic'));
function ticketSvg(open) {
  const face = !account ? PERSON : account.avatar_url ? picture(account.avatar_url, 40, 29, 22, 'tkpic') : letter(40, 29, 22);          // (logged in without a picture: the letter, so it never looks like logged out)
  const star = 'M92 24.5l1.3 2.7 3 .4-2.2 2.1.5 3-2.6-1.4-2.7 1.4.5-3-2.1-2.1 3-.4z';
  return `<svg width="108" height="58" viewBox="0 0 108 58" aria-hidden="true"><path d="M9 2H70A8 8 0 0 0 86 2H99A7 7 0 0 1 106 9V49A7 7 0 0 1 99 56H86A8 8 0 0 0 70 56H9A7 7 0 0 1 2 49V9A7 7 0 0 1 9 2Z" fill="#D2553A" stroke="#17262B" stroke-width="3" stroke-linejoin="round"/>`
    + `<path d="M78 14V44" stroke="#8E2E19" stroke-width="2.2" stroke-dasharray="3 3.4"/>${face}`
    + `<path d="${star}" fill="${open ? '#E9A81B' : '#FFF7E6'}" stroke="#17262B" stroke-width="1.2" stroke-linejoin="round"${open ? ' transform="translate(92 28.8) scale(1.35) translate(-92 -28.8)"' : ''}/></svg>`;
}
function headPicture() {
  if (!PARK) return roundSvg(40, 2, 'hdpic');
  if (account.avatar_url) return `<svg width="40" height="40" viewBox="0 0 40 40" aria-hidden="true">${picture(account.avatar_url, 20, 20, 18, 'hdpic')}</svg>`;
  return `<svg width="40" height="40" viewBox="0 0 40 40" aria-hidden="true">${letter(20, 20, 18)}</svg>`;
}

let menu = null, games = null, gamesAt = 0, invites = [];
document.addEventListener('lobby-invites', (e) => { invites = Array.isArray(e.detail) ? e.detail : []; if (menu) drawMenu(); });          // (notify.js: the invitations waiting for an answer)
function closeMenu(focusTicket) {
  if (!menu) return;
  menu.remove(); menu = null;
  const tk = bar.querySelector('button.tk');
  if (tk) { tk.setAttribute('aria-expanded', 'false'); tk.innerHTML = faceSvg(false); if (focusTicket) tk.focus(); }
}
async function loadGames() {
  if (games && Date.now() - gamesAt < 15000) return;
  try { const r = await fetch('/api/me/games', { cache: 'no-store' }); games = r.ok ? (await r.json()).games || [] : []; } catch (e) { games = []; }
  gamesAt = Date.now();
}
function drawMenu() {
  if (!menu || !account) return;
  const roles = account.roles || [];
  const live = (games || []).filter((g) => g.status === 'live' && g.play_url).slice(0, 8);          // (several turn-based games can go on at the same time)
  const row = (k, text, opts = {}) => {
    const tag = opts.href ? 'a' : 'button';
    return `<${tag} class="it${opts.cls ? ' ' + opts.cls : ''}" role="menuitem" ${opts.href ? `href="${esc(opts.href)}"` : 'type="button"'}${opts.act ? ` data-act="${opts.act}"` : ''}>${icon(k)}<span>${esc(text)}${opts.sub ? `<span class="sub">${esc(opts.sub)}</span>` : ''}</span>${opts.tail || ''}</${tag}>`;
  };
  let html = `<div class="hd">${headPicture()}<div><div class="nm">${esc(account.username)}</div><div class="rt">Rating ${esc(Math.round(account.rating ?? 0))}</div></div></div>`;
  const top = live.map((g) => row('play', 'Continue your game', { href: g.play_url, sub: `Table ${g.game_id}` + (g.opponent_id ? ` · against ${g.opponent}` : ''), tail: '<span class="live" aria-hidden="true"></span>' }));
  if (invites.length) top.push(row('mail', invites.length === 1 ? 'Invitation' : 'Invitations', { act: 'invites', sub: invites.length === 1 ? `from ${invites[0].host}` : `${invites.length} waiting for your answer`, tail: `<span class="bd">${invites.length}</span>` }));
  if (top.length) html += top.join('') + '<div class="sep" role="separator"></div>';
  html += row('history', 'Match history', { act: 'match-history' });
  html += row('sliders', 'Account settings', { act: 'account-settings' });
  if (roles.includes('caster') || roles.includes('admin')) html += row('mic', 'Casting', { href: '/casting' });
  if (roles.includes('admin')) html += row('shield', 'Admin', { href: '/admin.html' });
  html += '<div class="sep" role="separator"></div>' + row('logout', 'Log out', { act: 'logout', cls: 'out' });
  const had = document.activeElement && menu.contains(document.activeElement) ? [...menu.querySelectorAll('.it')].indexOf(document.activeElement) : -1;
  menu.innerHTML = html;
  if (had >= 0) { const items = menu.querySelectorAll('.it'); (items[had] || items[0]).focus(); }
}
async function openMenu() {
  if (menu || !account) return;
  menu = el('div', { id: 'acctmenu', role: 'menu', ariaLabel: 'Account' });
  bar.append(menu);
  const tk = bar.querySelector('button.tk');
  tk.setAttribute('aria-expanded', 'true'); tk.innerHTML = faceSvg(true);
  drawMenu();
  const first = menu.querySelector('.it'); if (first) first.focus();
  await loadGames();
  drawMenu();
}
async function logOut() {
  closeMenu();
  await call('logout', {}).catch(() => {});
  account = null; window.arkAccount = null; games = null; renderBar();
  document.dispatchEvent(new CustomEvent('account-changed', { detail: null }));
}
bar.addEventListener('click', (e) => {
  const it = e.target.closest('#acctmenu .it');
  if (!it) return;
  if (it.dataset.act === 'logout') { e.preventDefault(); logOut(); }
  else if (it.dataset.act === 'invites') { e.preventDefault(); closeMenu(true); document.dispatchEvent(new CustomEvent('show-invites')); }
  else if (['match-history', 'account-settings'].includes(it.dataset.act)) {
    closeMenu(true);
    openAccountPanel(it.dataset.act);
  } else closeMenu();
});
bar.addEventListener('keydown', (e) => {
  if (!menu) return;
  const items = [...menu.querySelectorAll('.it')], k = items.indexOf(document.activeElement);
  if (e.key === 'Escape') { e.preventDefault(); closeMenu(true); }
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); const n = items.length; items[((k < 0 ? (e.key === 'ArrowDown' ? -1 : 0) : k) + (e.key === 'ArrowDown' ? 1 : n - 1)) % n].focus(); }
  else if (e.key === 'Tab') closeMenu();
});
document.addEventListener('pointerdown', (e) => { if (menu && !bar.contains(e.target)) closeMenu(); }, true);

function renderBar() {
  closeMenu();
  bar.replaceChildren();
  bar.classList.add('ticketbar');
  const tk = el('button', { type: 'button', className: 'tk' });
  tk.innerHTML = faceSvg(false);
  if (account) {
    tk.setAttribute('aria-label', 'Account menu'); tk.setAttribute('aria-haspopup', 'menu'); tk.setAttribute('aria-expanded', 'false');
    tk.onclick = () => (menu ? closeMenu() : openMenu());
  } else {
    tk.setAttribute('aria-label', 'Log in or sign up');
    tk.onclick = () => open('login');
  }
  bar.append(tk);
}
document.head.append(el('style', { id: 'acctticketcss' }, PARK ? TICKET_CSS : TICKET_CSS + ROUND_CSS));
if (!PARK && document.fonts) document.fonts.load("700 28px 'Acct Letter'").then(centreLetters, () => {});

// the two pictures of the eye button of a password field: the password is hidden (click to show it) / shown (click to hide it)
const EYE = '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const EYE_OFF = '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/><path d="M3 3l18 18"/></svg>';
function field(label, props) {
  const input = el('input', { className: 'acctinput', ...props });
  if (props.type !== 'password') return { input, row: el('label', { className: 'acctfield' }, label, input) };
  const eye = el('button', { type: 'button', className: 'acctpweye', tabIndex: -1, ariaLabel: 'Show password' });
  eye.innerHTML = EYE;
  eye.onclick = () => {
    if (!input.style.paddingTop) { const cs = getComputedStyle(input); input.style.paddingTop = cs.paddingTop; input.style.paddingBottom = cs.paddingBottom; }          // (a page's text-field rule may pad more than its password rule: the field keeps its height when shown)
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    eye.innerHTML = show ? EYE_OFF : EYE;
    eye.ariaLabel = show ? 'Hide password' : 'Show password';
    input.focus();
  };
  return { input, row: el('label', { className: 'acctfield' }, label, el('span', { className: 'acctpw' }, input, eye)) };
}

function open(view) {
  show(view);
  if (!dlg.open) dlg.showModal();
}

function frame(title, ...parts) {
  const msg = el('p', { className: 'acctmsg', role: 'alert', hidden: true });
  const close = el('button', { type: 'button', className: 'linkbtn' }, 'Close');
  close.onclick = () => dlg.close();
  dlg.replaceChildren(el('div', { className: 'accthead' }, el('h2', {}, title), close), ...parts, msg);
  return (text) => { msg.textContent = text; msg.hidden = !text; };
}

async function run(button, say, fn) {
  button.disabled = true; say('');
  try { await fn(); } catch (e) { say(e.message); } finally { button.disabled = false; }
}

function done() {
  window.arkAccount = account;
  renderBar();
  document.dispatchEvent(new CustomEvent('account-changed', { detail: account }));
}

function show(view, arg) {
  if (view === 'login') return showLogin(arg);
  if (view === 'signup') return showSignup();
  if (view === 'forgot') return showForgot();
}

function links(...pairs) {
  return el('p', { className: 'small acctlinks' }, ...pairs.flatMap(([text, v], i) => {
    const a = el('button', { type: 'button', className: 'linkbtn' }, text);
    a.onclick = () => show(v);
    return i ? [' · ', a] : [a];
  }));
}

// What the server offers: Turnstile's site key, Continue with Google, email sending (GET /api/auth/config, asked once).
let cfgPromise = null;
export function authConfig() {
  if (!cfgPromise) cfgPromise = call('config').catch(() => ({ turnstile_site_key: '', google: false, email: false }));
  return cfgPromise;
}

// "Continue with Google": the server runs the sign-in (docs/email_sso_plan.md 3.3) and sends the player back to this page.
export function googleUrl(mode = 'login', next = location.pathname + location.search) {
  return '/api/auth/google/start?' + new URLSearchParams({ origin: location.origin, next, mode });
}

const GOOGLE_G = '<svg viewBox="0 0 48 48" width="20" height="20" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.6 5.4 2.6 13.3l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z"/><path fill="#4285F4" d="M46.1 24.6c0-1.6-.1-3.1-.4-4.6H24v9h12.4c-.5 2.9-2.1 5.3-4.6 7l7.1 5.5c4.2-3.9 7.2-9.6 7.2-16.9z"/><path fill="#FBBC05" d="M10.5 28.6c-.5-1.4-.8-3-.8-4.6s.3-3.2.8-4.6l-7.9-6.1C.9 16.6 0 20.2 0 24s.9 7.4 2.6 10.7l7.9-6.1z"/><path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.1-5.5c-2 1.4-4.6 2.2-8.8 2.2-6.3 0-11.6-4.1-13.5-9.8l-7.9 6.1C6.6 42.6 14.6 48 24 48z"/></svg>';
function googleButton(cfg, label) {
  if (!cfg.google) return '';
  const b = el('a', { className: 'acctgoogle', href: googleUrl() });
  b.innerHTML = GOOGLE_G;
  b.append(label);
  return el('div', { className: 'acctalt' }, b, el('p', { className: 'muted small acctor' }, 'or'));
}

// The Turnstile check (only when the server has a site key): the script is loaded when a form needs it.
function loadTurnstile() {
  if (window.turnstile) return Promise.resolve();
  return new Promise((ok, fail) => {
    const s = document.createElement('script'); s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'; s.async = true; s.onload = ok; s.onerror = fail; document.head.append(s);
  });
}
function turnstileIn(box, cfg, say) {
  const st = { token: null };
  if (cfg.turnstile_site_key) loadTurnstile().then(() => window.turnstile.render(box, { sitekey: cfg.turnstile_site_key, callback: (t) => { st.token = t; }, 'expired-callback': () => { st.token = null; } })).catch(() => say('The check that you are not a robot could not be loaded.'));
  return st;
}

async function showLogin(prefill) {
  const cfg = await authConfig();
  const u = field('Username or email', { autocomplete: 'username', required: true, value: prefill || '' }), p = field('Password', { type: 'password', autocomplete: 'current-password', required: true });
  const go = el('button', { type: 'submit' }, 'Log in');
  const extra = el('div', { className: 'acctextra' });
  const form = el('form', { className: 'acctform' }, u.row, p.row, go, extra);
  const say = frame('Log in', googleButton(cfg, 'Continue with Google'), form, links(['Create an account', 'signup'], ['Forgot your password?', 'forgot']));
  form.onsubmit = (e) => {
    e.preventDefault(); extra.replaceChildren();
    run(go, say, async () => {
      try {
        account = (await call('login', { username: u.input.value, password: p.input.value })).account;
      } catch (err) {
        if (err.code === 'email_unconfirmed' && u.input.value.trim()) {              // the email is not confirmed yet: offer the link again
          const again = el('button', { type: 'button', className: 'linkbtn' }, 'Send the confirmation email again');
          again.onclick = () => run(again, say, async () => { await call('email/resend', { username: u.input.value }); say(''); extra.replaceChildren(el('p', { className: 'small' }, 'Sent. Look in your inbox (and the spam folder) for the link.')); });
          extra.replaceChildren(again);
        }
        throw err;
      }
      dlg.close(); done();
    });
  };
  (prefill ? p : u).input.focus();
}

async function showSignup() {
  const cfg = await authConfig();
  const u = field('Username', { autocomplete: 'username', required: true, maxLength: 40 });
  const go = el('button', { type: 'submit' }, 'Continue');
  const form = el('form', { className: 'acctform' }, u.row, go);
  const say = frame('Create an account', googleButton(cfg, 'Sign up with Google'),
    el('p', { className: 'muted small' }, 'Choose the name other players will see. If you play Ark Nova on Board Game Arena, the next step can copy your starting Elo from there with your BGA player id.'), form, links(['I already have an account', 'login']));
  form.onsubmit = (e) => { e.preventDefault(); run(go, say, async () => { const c = await call('check', { username: u.input.value }); if (!c.available) throw new Error('That username is taken.'); await showChoice(c); }); };
  u.input.focus();
}

// The BGA player id of a new player (optional, owner 2026-12-18: asked by id, no longer matched by the username): typed or pasted as the profile address,
// looked up (POST /api/auth/bga) to show whose id it is, and confirmed with "This is me". Shared with the Google welcome page (account-pages.js).
// `brief` (account-welcome.html, one form): only the field with one line under it, and a found player on two lines.
export function bgaField({ brief = false } = {}) {
  const f = field('BGA player id (optional)', { autocomplete: 'off', maxLength: 200, placeholder: brief ? 'e.g. 89107474, or the link to your profile' : 'e.g. 89107474, or the link to your BGA profile' });
  const found = el('div', { className: 'acctbga', hidden: true });
  const st = { pick: null, value: '', player: null, me: null };
  const hint = brief ? el('p', { className: 'hint' }, 'The number at the end of your profile address on boardgamearena.com. Without it you start at 100.') : null;
  const box = brief ? el('div', { className: 'acctchoice', style: 'display:contents' }, f.row, hint, found) : el('div', { className: 'acctchoice' },
    el('p', {}, 'Enter your BGA player id to take over your starting Elo: your current BGA Elo or your peak Elo minus 100, whichever is higher. Without an id you start at the default rating of 100.'),
    f.row, el('p', { className: 'muted small' }, 'To find it, open your profile on boardgamearena.com: the id is the number at the end of the address (boardgamearena.com/player?id=89107474). You can paste the whole address.'), found);
  async function lookUp() {
    const v = f.input.value.trim();
    if (v === st.value) return;
    st.value = v; st.player = null; st.pick = null; st.error = '';
    if (hint) hint.hidden = !!v;
    if (!v) { found.hidden = true; return; }
    found.hidden = false; found.replaceChildren(el('p', { className: 'muted small' }, 'Looking it up...'));
    try {
      const pl = await call('bga', { bga_player_id: v });
      if (st.value !== v) return;                                       // (typed on meanwhile)
      st.player = pl;
      const peak = pl.peak_elo !== null && pl.peak_elo !== undefined && pl.peak_elo > pl.elo ? ` · peak ${pl.peak_elo}` : '';
      const asOf = pl.as_of ? ` (BGA games up to ${localDate(pl.as_of)})` : '';
      const facts = `Elo ${pl.elo}${peak} · ${pl.games} games · you start at ${pl.start_elo !== undefined ? pl.start_elo : pl.elo}${asOf}`;
      if (!pl.available) { st.error = 'An account already uses that BGA player id.'; found.replaceChildren(el('p', { className: 'acctwarn' }, `BGA player ${pl.name} (${facts}) already has an account here.`)); return; }
      st.me = el('input', { type: 'checkbox' });
      st.me.onchange = () => { st.pick = st.me.checked ? pl.bga_player_id : null; };
      found.replaceChildren(el('label', { className: 'acctopt' }, st.me, brief ? el('span', {}, 'This is me: ', el('b', {}, pl.name), el('small', {}, facts)) : el('span', {}, 'This is me: ', el('b', {}, pl.name), ` · ${facts}`)),
        el('p', { className: brief ? 'acctonce' : 'acctwarn' }, brief ? 'This can be set once and not changed later. Give only your own.' : 'This BGA player id sets your starting Elo, once: it cannot be changed afterwards. Give only your own.'));
    } catch (e) {
      if (st.value !== v) return;
      st.error = e.message; found.replaceChildren(el('p', { className: 'acctwarn' }, e.message));
    }
  }
  f.input.addEventListener('change', lookUp);
  f.input.addEventListener('blur', lookUp);
  st.box = box;
  // '' when the form can go on; else what to tell the player (an id typed but not found, taken, or not confirmed)
  st.problem = async () => {
    await lookUp();
    if (!st.value) return '';
    if (st.error) return st.error;
    if (!st.pick) return `Tick "This is me" to use BGA player ${st.player ? st.player.name : st.value}, or empty the BGA player id.`;
    return '';
  };
  return st;
}

async function showChoice(c) {
  const cfg = await authConfig();
  const choice = bgaField();
  const m = field('Email address', { type: 'email', autocomplete: 'email', required: true, maxLength: 254 });
  const p1 = field('Password (at least 10 characters)', { type: 'password', autocomplete: 'new-password', required: true, minLength: 10 });
  const p2 = field('Repeat the password', { type: 'password', autocomplete: 'new-password', required: true });
  const go = el('button', { type: 'submit' }, 'Create the account');
  const terms = el('p', { className: 'muted small' }, 'By creating an account you accept the ', el('a', { href: '/terms.html', target: '_blank', rel: 'noopener' }, 'terms and privacy notes'), '.');
  const ts = el('div', { className: 'acctts' });
  const form = el('form', { className: 'acctform' }, choice.box, m.row, el('p', { className: 'muted small' }, 'We send a link to confirm it, and use it only for your account (a forgotten password, a change of address). It is never shown to anyone.'),
    p1.row, p2.row, ts, terms, go);
  const say = frame(`Create an account: ${c.username}`, form, links(['Back', 'signup']));
  const check = turnstileIn(ts, cfg, say);
  form.onsubmit = (e) => {
    e.preventDefault();
    if (p1.input.value !== p2.input.value) return say('The two passwords differ.');
    if (cfg.turnstile_site_key && !check.token) return say('Please complete the check that you are not a robot.');
    run(go, say, async () => {
      const problem = await choice.problem();
      if (problem) throw new Error(problem);
      const r = await call('register', { username: c.username, email: m.input.value, password: p1.input.value, bga_player_id: choice.pick ?? null, turnstile_token: check.token });
      showCheckInbox(m.input.value, c.username, r.email_sent);
    });
  };
}

function showCheckInbox(email, username, sent) {
  const again = el('button', { type: 'button' }, 'Send it again');
  const ok = el('button', { type: 'button', className: 'linkbtn' }, 'Close');
  ok.onclick = () => dlg.close();
  const say = frame('Check your email', el('p', {}, sent ? 'We sent a link to ' : 'Your account is made, but the email to ', el('b', {}, email),
    sent ? '. Open it to confirm the address: that logs you in. The link works for 24 hours (look in the spam folder too).' : ' could not be sent just now. Try "Send it again" in a minute.'),
    el('div', { className: 'acctform' }, again, ok));
  again.onclick = () => run(again, say, async () => { await call('email/resend', { username }); say('Sent again.'); });
}

async function showForgot() {
  const cfg = await authConfig();
  const u = field('Username or email', { autocomplete: 'username', required: true });
  const ts = el('div', { className: 'acctts' });
  const go = el('button', { type: 'submit' }, 'Send me a link');
  const form = el('form', { className: 'acctform' }, u.row, ts, go);
  const say = frame('Forgot your password?', el('p', { className: 'muted small' }, 'We email a link to choose a new password to the address of the account.' + (cfg.google ? ' An account made with Google can also just use Continue with Google.' : '')), form, links(['Back to log in', 'login']));
  const check = turnstileIn(ts, cfg, say);
  form.onsubmit = (e) => {
    e.preventDefault();
    if (cfg.turnstile_site_key && !check.token) return say('Please complete the check that you are not a robot.');
    run(go, say, async () => {
      await call('forgot', { username: u.input.value, turnstile_token: check.token });
      frame('Look in your inbox', el('p', {}, 'If an account with a confirmed email matches, we sent it a link to choose a new password. The link works for 30 minutes (look in the spam folder too).'), links(['Back to log in', 'login']));
    });
  };
  u.input.focus();
}

export { call, el, field, done as accountChanged };
export function openAccountDialog(view = 'login') { open(view); }
export function setAccount(a) { accountChangedLocally = true; account = a; done(); }

async function openAccountPanel(panel) {
  try {
    const { openPanel } = await import('./account-panels.js');
    if (account) openPanel(panel);
  } catch (error) {
    console.error('Could not open account panel', error);
  }
}

function openLinkedAccountPanel() {
  const panel = location.hash.slice(1);
  if (!['match-history', 'account-settings'].includes(panel)) return;
  if (!account) {
    openAccountDialog('login');
    return;
  }
  history.replaceState(history.state, '', location.pathname + location.search);
  openAccountPanel(panel);
}

document.addEventListener('account-changed', event => {
  if (event.detail) openLinkedAccountPanel();
});

async function init() {
  try {
    const me = await call('me');
    if (!accountChangedLocally) account = me.account;
  } catch (e) { return; }                                // the accounts are off on this server: no widget
  window.arkAccountsEnabled = true; window.arkAccount = account;
  if (!movebar) document.body.append(bar);                    // (on a viewer page the widget is already in the move bar)
  document.body.append(dlg);
  renderBar();
  document.dispatchEvent(new CustomEvent('account-changed', { detail: account }));
  if (!account) openLinkedAccountPanel();
}
init();
