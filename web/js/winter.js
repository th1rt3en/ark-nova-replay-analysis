// [module] The Winter theme (setting "Winter theme" of the Board tab, settings.js; changelog 180-181): BGA's winter art in place of the regular art.
// Rule (owner 2026-12-17): with the theme off nothing here changes an address, a request or a drawing; with it on, a winter piece behaves exactly like
// the regular one (same place, size, animations, buttons), only its picture differs. Source art: bga_ui_screenshots/winter/ (scripts/download_bga_winter.py).
import { S } from './state.js';
import { svg } from './util.js';
import { HANDSHAKE } from './handshake.js';

// Enclosures and buildings: web/enclosures/winter/ (scripts/build_enclosure_sprites.py --theme winter) holds a winter twin of every sprite with the
// regular one's anchor, size and cells. `encWinter` maps a regular image name to its twin (only twins whose geometry matches; anything else stays regular).
const ENC_V = '?v=art20261112';
const WINTER_V = '?v=winter20261224d';          // (its own cache tag: bump it when a winter sprite changes; ENC_V stays the regular one's)
let encWinter = null, encLoading = null;
export function setWinterEnclosures(winterJson) {                  // (main.js, when the page opens with the theme on: the winter sprites.json fetched with the regular one)
  const m = {}, w = (winterJson && winterJson.sprites) || {};
  for (const [id, sp] of Object.entries(S.sprites || {})) {
    const v = w[id];
    if (v && v.size[0] === sp.size[0] && v.size[1] === sp.size[1] && v.anchor[0] === sp.anchor[0] && v.anchor[1] === sp.anchor[1]) m[sp.image] = v.image;
  }
  encWinter = m;
}
const loadWinterEnclosures = () => (encWinter ? Promise.resolve() : encLoading || (encLoading = fetch('/enclosures/winter/sprites.json').then((r) => r.json()).then(setWinterEnclosures).catch(() => { encLoading = null; })));
// the address of a building's picture (board.js, bpreview.js, fork.js): with the theme off exactly the regular address
export const encUrl = (sp) => (S.winterTheme && encWinter && encWinter[sp.image] ? '/enclosures/winter/' + encWinter[sp.image] + WINTER_V : '/enclosures/' + sp.image + ENC_V);

// the switch was flipped: the building pictures already on the page change in place (no redraw, so nothing that moves is disturbed)
function swapEnclosures() {
  const back = {};
  for (const [r, w] of Object.entries(encWinter || {})) back[w] = r;
  for (const node of document.querySelectorAll('img[src^="/enclosures/"], image[href^="/enclosures/"]')) {
    const attr = node.tagName.toLowerCase() === 'img' ? 'src' : 'href', path = node.getAttribute(attr).split('?')[0].slice('/enclosures/'.length);
    const regular = path.startsWith('winter/') ? back[path.slice('winter/'.length)] : path;
    if (!regular || !S.sprites) continue;
    const url = encUrl({ image: regular });
    if (url !== node.getAttribute(attr)) node.setAttribute(attr, url);
  }
}
document.addEventListener('wintertheme', () => { (S.winterTheme ? loadWinterEnclosures() : Promise.resolve()).then(swapEnclosures); });
// the page opens with the theme on (main.js, right after the settings are read: the list of winter sprites cannot be fetched earlier, the setting is not known yet): the buildings drawn so far change in place
export const winterBoot = () => { if (S.winterTheme) loadWinterEnclosures().then(swapEnclosures); };

// The association board (association.js `associationBoard`): BGA's winter board, the same 3335 x 986 picture and layout (web/assets/winter/, changelog 182).
// With the theme off this is the regular address, character for character.
export const assocBoardUrl = (mw) => (S.winterTheme ? '/assets/winter/association_board_' + (mw ? 'mw' : 'base') + '.webp' + WINTER_V : '/assets/association_board_' + (mw ? 'mw' : 'base') + '.webp');
function swapAssocBoards() {
  for (const node of document.querySelectorAll('image[href^="/assets/association_board_"], image[href^="/assets/winter/association_board_"]')) {
    const url = assocBoardUrl(/_mw\.webp/.test(node.getAttribute('href')));
    if (url !== node.getAttribute('href')) node.setAttribute('href', url);
  }
}
document.addEventListener('wintertheme', swapAssocBoards);

// The zoo maps (board.js `zooBoard`): BGA's winter picture where BGA has one and the owner wanted it (web/maps/winter/, scripts/build_winter_maps.py, changelog 188):
// 0, A, 1a, 2a, 3a, 4 (= 4a, the same board), 5a, 6 (= 6a), 7a, 8a, T1, and our own 1, 2, 3, 5, 7, 8, 9-14, T2, BDW1-4. Only custom maps keep their regular picture. With the theme off: the regular address.
const WINTER_MAPS = { 0: '0', A: 'A', 1: '1', 2: '2', 3: '3', 5: '5', 7: '7', 8: '8', '1a': '1a', '2a': '2a', '3a': '3a', 4: '4', '4a': '4', '5a': '5a', 6: '6', '7a': '7a', '8a': '8a', T1: 'T1', 11: '11', 12: '12', 13: '13', 14: '14', 9: '9', 10: '10', T2: 'T2', BDW1: 'BDW1', BDW2: 'BDW2', BDW3: 'BDW3', BDW4: 'BDW4' };          // (1, 2, 3, 5, 7, 8, 9-14, T2, BDW1-4: put together by us from BGA's winter art, scripts/build_winter_maps.py)
export const mapImageUrl = (url) => {
  const m = /^\/maps\/map-([^./]+)\.jpg$/.exec(url || '');
  return S.winterTheme && m && WINTER_MAPS[m[1]] ? '/maps/winter/map-' + WINTER_MAPS[m[1]] + '.jpg' + WINTER_V : url;
};
function swapMaps() {                                     // (the switch was flipped: the map pictures change in place, the regular address kept in data-map)
  for (const node of document.querySelectorAll('image[data-map]')) {
    const url = mapImageUrl(node.dataset.map);
    if (url !== node.getAttribute('href')) node.setAttribute('href', url);
  }
}
document.addEventListener('wintertheme', swapMaps);

// The player's strip (association.js `associationStrip`, our vector redraw of BGA's player board) in winter: drawn after BGA's winter player board
// (owner 2026-12-17, mock "Winter association boards", option A): its tiled paper, its pink and blues (measured on the picture), soft frost clouds,
// sparkles and frost ferns in the boxes, soft snow on the handshakes and the roofs. Our layout, our pieces, no numbers; the wide strip too.
export const WINTER_STRIP_URL = '/assets/winter/association_player_board.webp?v=winter20261218b';          // the upscaled BGA winter player board (507 x 1776 = the wide strip's view box, x -78..429); the narrow strip shows its middle
export const WINTER_STRIP = { paper: '#d3d9de', pink: '#d7abcd', blue: '#96cbe7', blue2: '#93d1eb', plaque: 0.14 };
// the paper: light ceramic tiles, dark seams on a 48 grid (BGA's: x = 3, y = 1 mod 48), a highlight above each horizontal seam, a little snow on some ledges
export function winterStripPaper(id) {
  const tp = svg('pattern', { id, x: 3, y: 1, width: 96, height: 144, patternUnits: 'userSpaceOnUse' });
  for (let ty = 0; ty < 144; ty += 48) tp.append(svg('rect', { x: 0, y: ty - 7, width: 96, height: 6, fill: '#e6eaee', 'fill-opacity': 0.9 }), svg('rect', { x: 0, y: ty - 1, width: 96, height: 2, fill: '#9aa1a7' }));
  for (let tx = 0; tx < 96; tx += 48) tp.append(svg('rect', { x: tx - 0.75, y: 0, width: 1.5, height: 144, fill: '#a4abb1' }));
  tp.append(svg('path', { d: 'M8 47Q14 40 22 42Q30 39 36 47Z', fill: '#fbfdff' }), svg('path', { d: 'M58 95Q63 90 70 91Q76 89 82 95Z', fill: '#fbfdff' }));
  return tp;
}
const BOXES = [[24, 968], [1026, 726]];                                 // the two boxes of the strip (y, height; x 28, width 295, rx 26)
// frost over the fields (after the fields, before the silhouettes): soft light clouds, lighter at the edges, frost ferns in the corners, sparkles
export function winterStripFrost(s, id) {
  const defs = svg('defs', {});
  defs.append(svg('filter', { id: id + 'b', x: '-20%', y: '-20%', width: '140%', height: '140%' }, []));
  defs.lastChild.append(svg('feGaussianBlur', { stdDeviation: 14 }));
  const clip = svg('clipPath', { id: id + 'k' });
  for (const [y, h] of BOXES) clip.append(svg('rect', { x: 28, y, width: 295, height: h, rx: 26 }));
  defs.append(clip);
  s.append(defs);
  const fr = svg('g', { 'clip-path': 'url(#' + id + 'k)', 'pointer-events': 'none' }), fog = svg('g', { filter: 'url(#' + id + 'b)', fill: '#fff' });
  for (const [cx, cy, rx, ry, o] of [[60, 250, 70, 40, 0.35], [290, 470, 60, 40, 0.3], [70, 720, 60, 50, 0.35], [300, 950, 80, 45, 0.45], [180, 980, 160, 26, 0.35], [60, 1280, 60, 60, 0.3], [300, 1500, 60, 60, 0.3], [175, 1735, 160, 24, 0.4], [175, 30, 150, 18, 0.35], [175, 1032, 150, 18, 0.35]])
    fog.append(svg('ellipse', { cx, cy, rx, ry, 'fill-opacity': o }));
  fr.append(fog);
  const fern = (x, y, sx, sy) => {                                     // a frost crystal: three stems with side branches, out of a corner
    const g = svg('g', { transform: 'translate(' + x + ' ' + y + ') scale(' + sx + ' ' + sy + ')', stroke: '#fff', 'stroke-linecap': 'round', fill: 'none', 'stroke-opacity': 0.55 });
    for (const [a, L] of [[28, 62], [52, 48], [8, 40]]) {
      const r = a * Math.PI / 180, ex = Math.cos(r) * L, ey = Math.sin(r) * L;
      let d = 'M0 0L' + ex.toFixed(1) + ' ' + ey.toFixed(1);
      for (let k = 1; k <= 4; k++) {
        const f = k / 5, px = ex * f, py = ey * f, b = (1 - f) * 13 + 3;
        for (const sgn of [1, -1]) { const ra = r + sgn * 0.75; d += 'M' + px.toFixed(1) + ' ' + py.toFixed(1) + 'l' + (Math.cos(ra) * b).toFixed(1) + ' ' + (Math.sin(ra) * b).toFixed(1); }
      }
      g.append(svg('path', { d, 'stroke-width': 1.6 }));
    }
    return g;
  };
  for (const [y0, h] of BOXES) fr.append(fern(32, y0 + 4, 1, 1), fern(319, y0 + 4, -1, 1), fern(32, y0 + h - 4, 1, -1), fern(319, y0 + h - 4, -1, -1));
  for (let k = 0; k < 26; k++) fr.append(svg('circle', { cx: 40 + (k * 97) % 270, cy: 40 + (k * 211) % 1690, r: k % 3 ? 1.3 : 2, fill: '#fff', 'fill-opacity': 0.7 }));
  s.append(fr);
}
// snow (after the silhouettes, before the frames): a soft frosting inside the top outline of each handshake, snow on the roofs and the ledges of the houses.
// `hs` / `uni`: the transforms association.js gives its handshakes / university silhouettes; `uniPath`: the university's outline (handshake.js UNIVERSITY)
export function winterStripSnow(s, id, hs, uni) {
  const defs = svg('defs', {});
  const blur = svg('filter', { id: id + 's', x: '-10%', y: '-30%', width: '120%', height: '160%' }); blur.append(svg('feGaussianBlur', { stdDeviation: 1.6 }));
  const top = svg('clipPath', { id: id + 'c' }); top.append(svg('rect', { x: 0, y: 0, width: 300, height: 58 }));
  const inside = svg('clipPath', { id: id + 'p' }); inside.append(svg('path', { d: HANDSHAKE.plaque }));
  defs.append(blur, top, inside);
  s.append(defs);
  const g = svg('g', { 'pointer-events': 'none' });
  for (const tr of hs) {
    const a = svg('g', { transform: tr, 'clip-path': 'url(#' + id + 'p)' }), b = svg('g', { 'clip-path': 'url(#' + id + 'c)' });
    b.append(svg('path', { d: HANDSHAKE.plaque, fill: 'none', stroke: '#fbfdff', 'stroke-width': 13, 'stroke-opacity': 0.9, 'stroke-linejoin': 'round', filter: 'url(#' + id + 's)' }));
    a.append(b); g.append(a);
  }
  for (const tr of uni) {
    const up = svg('g', { transform: 'translate(0 -3)' }), h = svg('g', { transform: tr, filter: 'url(#' + id + 's)' });
    h.append(svg('path', { d: 'M4 22L60.5 1L116 22', fill: 'none', stroke: '#fbfdff', 'stroke-width': 4, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
    for (const [x, yy] of [[14, 18.5], [34, 11], [88, 11.2], [106, 18.3]]) h.append(svg('ellipse', { cx: x, cy: yy + 2.4, rx: 2.2, ry: 2.6, fill: '#fbfdff' }));
    h.append(svg('path', { d: 'M0 74.5H6M114.5 74.5H121', stroke: '#fbfdff', 'stroke-width': 2.4, 'stroke-linecap': 'round' }));
    up.append(h); g.append(up);
  }
  s.append(g);
}

// The cards with a winter photo (BGA's winter art: 16 animals, 20 sponsors, 2 projects; changelog 192): drawn by scripts/build_winter_cards.py into
// web/cards/winter/ and web/cards_large/winter/. Every card picture passes through nosnake.js `snakeSafe`, which asks this first; with the theme off the
// address is returned unchanged. (A price badge suffix `#price=...` stays behind the address.)
export const WINTER_CARDS = ['A406', 'A411', 'A413', 'A415', 'A417', 'A418', 'A433', 'A434', 'A437', 'A438', 'A442', 'A443', 'A444', 'A458', 'A503', 'A521',
  'S204', 'S209', 'S216', 'S223', 'S226', 'S240', 'S245', 'S246', 'S255', 'S256', 'S257', 'S258', 'S260', 'S262', 'S265', 'S269', 'S270', 'S272', 'S274', 'S277', 'P128', 'P129'];
// With the theme on EVERY animal (A), sponsor (S) and project (P) card (also the no-snake and Marine Worlds variants) is drawn from the icy copy in
// web/cards/ice/ and web/cards_large/ice/ (scripts/build_ice_cards.py, changelog 204: made from the winter photo where there is one, else from the
// regular picture; orange -> peach, green -> turquoise, sponsors barely there). WINTER_CARDS above only names the cards that have a winter photo.
const ICE_CARD = /\/(cards|cards_large)\/([APSF]\d+(?:_(?:ns|sw|MW))?)\.webp(?=$|#)/;
export const winterCardUrl = (url) => (S.winterTheme && url ? url.replace(ICE_CARD, (m, dir, key) => '/' + dir + '/ice/' + key + '.webp' + WINTER_CARD_V) : url);
// The project strips (the project areas): web/project_strips/ice/ holds the turquoise copies.
export const winterStripUrl = (url) => (S.winterTheme && url ? url.replace(/\/project_strips\/(P\d+(?:_MW)?\.webp)/, (m, f) => '/project_strips/ice/' + f + WINTER_CARD_V) : url);
const WINTER_CARD_V = '?v=ice20261225a';
