// node shoot.mjs  ->  out/raw/<key>.png (750x1044, full card) and out/compact/<key>.png (small card, see compact.css) for every card of site/cards.html; long ability texts are shrunk until they fit the card
import { PHOTO as LAYOUT_PHOTO, STRIPE, STRIPE_SMALL, CARD } from './layout.mjs';
import { chromium } from 'playwright';
import http from 'http'; import fs from 'fs'; import path from 'path';
const types = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.woff': 'font/woff' };
const srv = http.createServer((q, r) => { const f = path.join('site', decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(d); } }); });
await new Promise(r => srv.listen(0, '127.0.0.1', r));
const port = srv.address().port;
const { ok } = JSON.parse(fs.readFileSync('rendered_keys.json', 'utf8'));
fs.mkdirSync('out/raw', { recursive: true });
const b = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
const pg = await b.newPage({ viewport: { width: 2000, height: 1200 } });
pg.on('requestfailed', r => console.log('failed', r.url()));
await pg.goto(`http://127.0.0.1:${port}/cards.html`, { waitUntil: 'networkidle' });
await pg.evaluate(() => document.fonts.ready);
const fit = await pg.evaluate(() => { const out = []; document.querySelectorAll('.c').forEach(c => {
  const w = c.querySelector('.ark-card-wrapper'), bt = c.querySelector('.ark-card-bottom'); const kind = c.id[1];
  if (!bt || kind === 'P' || kind === 'F' || ['cS227', 'cS215', 'cS218', 'cS270', 'cS222'].includes(c.id)) return;   // (never shrunk: S227's two-column layout of site/mw.css has room; S215 / S218: the last line of the endgame text sits left of the printed chip, below the 85 % limit; S270: no printed chip, the whole lower half is free; S222: the last line flows right of the tall chip)
  const t = [...bt.querySelectorAll('.animal-ability,.dijitTooltipContainer')]; if (!t.length) return;
  const R = w.getBoundingClientRect(), lim = R.top + R.height * (kind === 'S' ? 0.85 : 0.985);   // sponsors: the income/endgame bars start at 85 % of the card height
  const bot = () => Math.max(...t.map(e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().bottom; }));
  let z = 1; while (bot() > lim && z > 0.6) { z -= 0.03; t.forEach(e => e.style.zoom = z); }
  if (z < 1) out.push([c.id.slice(1), +z.toFixed(2), bot() > lim]); }); return out; });
// projects and endgame cards: the body under the (taller) photo is only 158 design px high, so what does not fit (score tables, long texts) is zoomed down until it lies between the stripe and the card's bottom
// layout check (layout.mjs): photo = PHOTO / CARD of the card height, stripe = STRIPE design px (large) / STRIPE_SMALL (small), for EVERY card
const geom = (tag) => pg.evaluate(([tag, PH, ST, STS, CD]) => { const bad = []; let n = 0; document.querySelectorAll('.c').forEach(c => { const w = c.querySelector('.ark-card-wrapper'), m = c.querySelector('.ark-card-middle'); if (!w || !m) return; n++;
  const W = w.getBoundingClientRect(), M = m.getBoundingClientRect(), top = (M.top - W.top) / W.height, hh = M.height / W.height * 520;
  if (Math.abs(top - PH / CD) > 0.002 || Math.abs(hh - (document.body.classList.contains('compact') ? STS : ST)) > 0.6) bad.push([c.id.slice(1), +top.toFixed(4), +hh.toFixed(1)]); }); return { checked: n, bad }; }, [tag, LAYOUT_PHOTO, STRIPE, STRIPE_SMALL, CARD]);
// animals with 3 requirements: the left column (cost, strength and the three requirement badges, .ark-card-top-left) is scaled down from its top left corner until the last badge ends above the stripe (0.86 at a 260 px photo); cards with fewer requirements are left alone
// names: every name keeps the one size of its kind (a long one is NOT shrunk by its length: the fan site's scale-75 / scale-90 rule is switched off in uniform.css); only a name that needs three lines, so does not fit its bar, is scaled down from its centre until it does
const fitTitle = () => pg.evaluate(() => { const out = []; document.querySelectorAll('.c').forEach(c => {
  const t = c.querySelector('.ark-card-title'), w = t && t.closest('.ark-card-title-wrapper'); if (!w) return;
  t.style.removeProperty('transform'); const cs = getComputedStyle(w), W = w.getBoundingClientRect(), room = W.height - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const r = document.createRange(); r.selectNodeContents(t); const h = r.getBoundingClientRect().height; if (h <= room - 1) return;
  const k = (room - 1) / h; t.style.transformOrigin = 'center'; t.style.setProperty('transform', `scale(${k.toFixed(3)})`, 'important'); out.push([c.id.slice(1), +k.toFixed(2)]); }); return out; });
const fitReq = (photo) => pg.evaluate((photo) => { const out = []; document.querySelectorAll('.c').forEach(c => {
  if (c.id[1] !== 'A') return; const w = c.querySelector('.ark-card-wrapper'), el = c.querySelector('.ark-card-top-left'); if (!el) return;
  el.style.transform = '';
  if (el.querySelectorAll('.zoo-card-prerequisites > .zoo-card-badge').length < 3) return;
  el.style.transformOrigin = 'top left';
  const W = w.getBoundingClientRect(), lim = W.top + (photo - 8) / 520 * W.height;
  const box = () => { const r = [el, ...el.querySelectorAll('*')].map(e => e.getBoundingClientRect()).filter(x => x.width > 8 && x.height > 8); return { top: Math.min(...r.map(x => x.top)), bottom: Math.max(...r.map(x => x.bottom)) }; };
  const b = box(); if (b.bottom <= lim) return; const s = (lim - b.top) / (b.bottom - b.top); el.style.transform = `scale(${s})`; out.push([c.id.slice(1), +s.toFixed(2)]); }); return out; }, photo);
const fitBody = () => pg.evaluate(() => { const out = []; document.querySelectorAll('.c').forEach(c => {
  const k = c.id[1]; if (k !== 'P' && k !== 'F') return; const bt = c.querySelector('.ark-card-bottom'); if (!bt) return;
  const kids = [...bt.children].filter(e => getComputedStyle(e).position !== 'absolute'); if (!kids.length) return;
  kids.forEach(e => { e.style.zoom = ''; });
  const W_ = c.querySelector('.ark-card-wrapper').getBoundingClientRect(), mid = c.querySelector('.ark-card-middle').getBoundingClientRect();   // (limits: under the stripe, above the card's bottom edge)
  const over = () => { const B = { top: mid.bottom - 2, bottom: W_.bottom - 2 }; const r = kids.map(e => e.getBoundingClientRect()).filter(x => x.height > 0);
    const sm = document.body.classList.contains('compact') && k === 'F', m = (sm ? 13 : 0) * W_.height / 520;   // (small endgame cards: at least 13 design px free above and below, the gaps of the large card; the body is centred, so equal gaps)
    return r.length && (Math.min(...r.map(x => x.top)) < B.top + 4 + m || Math.max(...r.map(x => x.bottom)) > B.bottom - 6 - m + (sm ? 8 * W_.height / 520 : 0)); };
  let z = 1; while (over() && z > 0.5) { z -= 0.02; kids.forEach(e => { e.style.zoom = z; }); }
  if (z < 1) out.push([c.id.slice(1), +z.toFixed(2)]); }); return out; });
// project texts are meant to fit on 2 lines (BGA): a longer one (Herbivore Breeding Program) is shrunk until it does
const fitP = await pg.evaluate(() => { const out = []; document.querySelectorAll('.c').forEach(c => {
  if (c.id[1] !== 'P') return; const d = c.querySelector('.project-card-description'); if (!d) return;
  const lines = () => { const r = document.createRange(); r.selectNodeContents(d); return new Set([...r.getClientRects()].map(x => Math.round(x.top / (x.height * 0.6)))).size; };
  let z = 1; while (lines() > 2 && z > 0.8) { z -= 0.02; d.style.zoom = z; }
  if (z < 1) out.push([c.id.slice(1), +z.toFixed(2), lines()]); }); return out; });
// animal names on the large card: one line only (the Latin name lies below it), clear of the card number (305 of the 373 design px): a name that is too wide gets -0.02em letter spacing and the next smaller size of 19.5 / 18 / 16.5 / 15 px that fits; all other names stay at 21 px. (The small card keeps the fan site's own title layout: `on` = false puts it back.)
const fitNames = (on) => pg.evaluate((on) => { const out = []; const AV = 305, BASE = 21; document.querySelectorAll('.c').forEach(c => {
  if (c.id[1] !== 'A') return; const t = c.querySelector('.ark-card-title'), wr = c.querySelector('.ark-card-title-wrapper'); if (!t || !wr) return;
  if (t.dataset.cls === undefined) t.dataset.cls = t.className;
  t.removeAttribute('style'); wr.style.removeProperty('padding'); t.className = t.dataset.cls;
  if (!on) return;
  t.classList.remove('scale-90', 'text-xs'); wr.style.setProperty('padding', '2px 34px', 'important');
  const cl = t.cloneNode(true); cl.style.cssText = 'white-space:nowrap;display:inline-block;width:auto;position:absolute;visibility:hidden'; wr.appendChild(cl);
  const w = cl.getBoundingClientRect().width / (cl.offsetWidth ? cl.getBoundingClientRect().width / cl.offsetWidth : 1) ; cl.remove();    // (design px: offsetWidth ignores the 2x zoom)
  t.style.setProperty('white-space', 'nowrap', 'important'); if (w <= AV) return;
  let f = 15; for (const g of [19.5, 18, 16.5, 15]) { if ((w - t.textContent.length * 0.02 * BASE) * g / BASE <= AV) { f = g; break; } }
  t.style.setProperty('letter-spacing', '-0.02em', 'important'); t.style.setProperty('font-size', f + 'px', 'important'); out.push([c.id.slice(1), +w.toFixed(0), f]); }); return out; }, on);
console.log('animal names (large):', JSON.stringify(await fitNames(true)));
console.log('layout check (large):', JSON.stringify(await geom('L')));
console.log('requirements scaled (large):', JSON.stringify(await fitReq(LAYOUT_PHOTO)));
console.log('names scaled (large):', JSON.stringify(await fitTitle()));
const body = await fitBody();
console.log('body zoomed (projects, endgame):', JSON.stringify(body));
console.log('text shrunk:', JSON.stringify(fit), 'project texts:', JSON.stringify(fitP));

// the price badge of every animal (.animal-card-cost .icon-money): its box as fractions of the card, for the discounted price that the viewer draws over it (web/js/price.js, web/price_badges/)
const priceBox = () => pg.evaluate(() => { const out = {}; document.querySelectorAll('.c').forEach(c => { if (c.id[1] !== 'A') return; const w = c.querySelector('.ark-card-wrapper'), m = c.querySelector('.animal-card-cost .icon-money'); if (!w || !m) return;
  const W = w.getBoundingClientRect(), M = m.getBoundingClientRect(); out[c.id.slice(1)] = [(M.left - W.left) / W.width, (M.top - W.top) / W.height, M.width / W.width, M.height / W.height].map(v => +v.toFixed(5)); }); return out; });
const priceGeo = {};
priceGeo.large = await priceBox();
for (const k of ok) await pg.locator('#c' + k).screenshot({ path: `out/raw/${k}.png`, omitBackground: true });
// the small cards: BGA's own no-description mode (data-card-desc="0" in arknova.css: bigger names and ability names, taller title bar, no Latin name / number) plus compact.css; the shrunk texts of the full cards are not needed any more
fs.mkdirSync('out/compact', { recursive: true });
await fitNames(false);
await pg.evaluate(() => { document.querySelectorAll('.animal-ability,.dijitTooltipContainer').forEach(e => e.style.zoom = ''); document.body.classList.add('compact'); document.body.setAttribute('data-card-desc', '0'); });
console.log('layout check (small):', JSON.stringify(await geom('S')));
console.log('requirements scaled (small):', JSON.stringify(await fitReq(LAYOUT_PHOTO)));
console.log('names scaled (small):', JSON.stringify(await fitTitle()));
console.log('body zoomed (small):', JSON.stringify(await fitBody()));
priceGeo.small = await priceBox();
for (const k of ok) await pg.locator('#c' + k).screenshot({ path: `out/compact/${k}.png`, omitBackground: true });

// the strips of the conservation projects (the project area of the page): the icon(s) and the three slots alone on a transparent background (bare.css), with the boxes of the parts for strips.py
fs.mkdirSync('out/bare', { recursive: true });
await pg.evaluate(() => { document.body.classList.remove('compact'); document.body.removeAttribute('data-card-desc'); document.body.classList.add('bare'); });
const geo = {};
for (const k of ok.filter(k => k[0] === 'P')) {
  geo[k] = await pg.evaluate((id) => { const c = document.getElementById('c' + id), C = c.getBoundingClientRect();
    const box = (...els) => { const r = els.filter(Boolean).map(e => e.getBoundingClientRect()); const l = Math.min(...r.map(x => x.left)), t = Math.min(...r.map(x => x.top)), rr = Math.max(...r.map(x => x.right)), b = Math.max(...r.map(x => x.bottom)); return [l - C.left, t - C.top, rr - l, b - t].map(Math.round); };
    const slots = [...c.querySelectorAll('.project-card-slot')].map(s => { const ch = s.querySelector('.project-card-slot-cube-holder'); const R = s.getBoundingClientRect(), H = ch && ch.getBoundingClientRect();
      return { box: box(s, ...s.querySelectorAll('*')), anchor: H ? [H.left + H.width / 2 - C.left, H.top + H.height / 2 - C.top] : [R.left + R.width / 2 - C.left, R.top + R.height / 2 - C.top], anchor_is_holder: !!H }; });
    return { icon: box(c.querySelector('.project-card-top-left-icon')), slots }; }, k);
  await pg.locator('#c' + k).screenshot({ path: `out/bare/${k}.png`, omitBackground: true });
}
fs.writeFileSync('out/bare/geometry.json', JSON.stringify(geo));

// the price badge alone for every price an animal can show (0-40), on a transparent background: the same element and CSS as the card's (BGA's money icon), drawn by the viewer over the printed price
fs.mkdirSync('out/price', { recursive: true });
await pg.evaluate(() => { document.body.classList.remove('bare'); const st = document.createElement('style'); st.textContent = '.c,.c .ark-card-wrapper,.c .ark-card-wrapper *:not(.icon-money){visibility:hidden!important;box-shadow:none!important;background:transparent!important;border-color:transparent}.c .animal-card-cost{visibility:visible!important;clip-path:none!important}.c .animal-card-cost .icon-money{visibility:visible!important}body{background:transparent!important}'; document.head.append(st); });
const demo = ok.find(k => k === 'A431') || ok.find(k => k[0] === 'A');
for (let n = 0; n <= 40; n++) {
  await pg.evaluate(([id, n]) => { document.querySelectorAll('.c .animal-card-cost .icon-money').forEach(e => { if (e.closest('.c').id === 'c' + id) e.textContent = n; }); }, [demo, n]);
  await pg.locator('#c' + demo + ' .animal-card-cost .icon-money').screenshot({ path: `out/price/${n}.png`, omitBackground: true });
}
fs.writeFileSync('out/price_geometry.json', JSON.stringify(priceGeo));

await b.close(); srv.close();
