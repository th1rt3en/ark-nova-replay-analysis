// [module] Icon sprite lookup (icons.json / names.json), icon <img> builders, action icon and worker icon tables.
import { el, seatRawColor, svg } from './util.js';
import { S } from './state.js';


// ---- icons (web/icons, cut from BGA's icon sheet by scripts/build_icons.py; ids are row/column on the sheet) ----------------------------
export const ICON_IDS = {
  Africa: 'r1c2', Americas: 'r1c3', Asia: 'r1c4', Australia: 'r1c5', Europe: 'r1c6',
  Bird: 'r2c4', Herbivore: 'r2c5', Predator: 'r2c6', Primate: 'r2c7', Reptile: 'r2c8', SeaAnimal: 'r2c9', Rock: 'r11c11', Water: 'r11c12',
  Pet: 'r4c2', xtoken: 'r3c2',
  // university tiles, by the BGA token type
  'fac-rep-hand': 'r7c15', 'fac-science-rep': 'r8c6', 'fac-science-science': 'r8c8', 'fac-generic': 'r7c14',
  'fac-science-bird': 'r8c1', 'fac-science-herbivore': 'r8c2', 'fac-science-marine': 'r8c3', 'fac-science-predator': 'r8c4', 'fac-science-primate': 'r8c5',
  'fac-science-reptile': 'r8c7',
  pentagon: 'r5c14', flag: 'r6c9',
  // what a placement bonus pentagon shows on top of the yellow base (r5c14); the number is drawn as text
  'bonus:reputation': 'r4c9', 'bonus:money': 'r11c8', 'bonus:xtoken': 'r3c2', 'bonus:take-in-range-or-deck': 'r6c13', 'bonus:Clever': 'r6c6',
  'bonus:bonus-sponsor': 'r7c6', 'bonus:sponsor-person-card': 'r7c6', 'bonus:Digging': 'r9c13', 'bonus:digging-plain': 'r4c2', 'bonus:Determination': 'r6c7', 'bonus:cut-down': 'r4c1', 'bonus:bonus-scoring-cards': 'r6c4', 'bonus:Fac': 'r10c2', 'bonus:Partner-Zoo': 'r10c14', 'bonus:Multiplier': 'r6c8',
  'bonus:animal-magnet': 'r11c9', 'bonus:Worker': 'r5c13', 'bonus:extra-shift': 'r5c15', 'bonus:Scavenging': 'r4c10', 'bonus:Mark': 'r3c3', 'bonus:Pouch': 'r7c11', 'bonus:kiosk': 'r7c3', 'bonus:upgrade-card': 'r10c5',
  'bonus:continent': 'r9c12', 'bonus:project-support': 'r11c6', 'bonus:bonus-kiosk-pavilion': 'r6c3', 'bonus:shark-attack': 'r5c1', 'bonus:wave': 'r11c14', 'bonus:store': 'r5c2', 'bonus:conceal': 'r5c5',
  'bonus:play-animal-discount': 'play-animal-discount', 'bonus:play-animal-appeal': 'play-animal-appeal', 'bonus:play-animal-ignore': 'play-animal-ignore',          // (map T2: our own pictures, scripts/build_t2_icons.py; the map draws the whole tile, tile-<id>.webp)
};
// BGA's names of the icons (scripts/name_icons.py): the placement bonus of each type shows the icon of the same name
const BONUS_ICON_NAME = {
  reputation: 'reputation', money: 'money', xtoken: 'xtoken-bordered', 'take-in-range-or-deck': 'take-in-range-or-deck', Clever: 'clever', 'bonus-sponsor': 'bonus-sponsor',
  'sponsor-person-card': 'sponsor-person-card', Digging: 'digging', 'digging-plain': 'digging', 'Partner-Zoo': 'partner-zoo', Multiplier: 'multiplier', Worker: 'add-worker', 'upgrade-card': 'upgrade-card',
  appeal: 'appeal', conservation: 'conservation', Snapping: 'snapping', 'size-2': 'enclosure-size-2', 'size-3': 'enclosure-size-3',
};
export function applyIconNames(names) {
  for (const [type, name] of Object.entries(BONUS_ICON_NAME)) if (names[name] && type !== 'Digging') ICON_IDS['bonus:' + type] = names[name];       // (Digging keeps r9c13)
  ICON_IDS.reef = names.coral;          // (the red coral: the Reef Dweller effects on the bar read "coral: bonus")
  ICON_IDS.money = names.money; ICON_IDS.appeal = names.appeal; ICON_IDS.conservation = names.conservation; ICON_IDS.reputation = names.reputation; ICON_IDS.xtoken_plain = names.xtoken;
  names.xtoken_ns = 'r5c6_ns';          // the X token without the white squares, for every place a number lies on it
  ICON_IDS['bonus:xtoken_num'] = 'r3c2_ns';   // the bordered one (placement / track bonus) without them
}
export const SHOW_VALUE = new Set(['money', 'reputation', 'appeal']);     // BGA prints the number on these three only (appeal: 2 on the drawing board); the icon of every other bonus already says what it is
// The bonus pictures exist only in HD (web/icons_hd, the approved restorations at their full resolution, also the placement bonuses and the pentagon; the X tokens are vector drawings): the ids of BGA's sheet that
// showed them point there, and their old sprites are gone from web/icons (icons.json keeps their size, which only gives the aspect). The `tile-` pictures are the
// whole tiles (the HD picture on our vector pentagon, drawn by bonusTile and saved by scripts/build_hd_tiles.py) for the places that show a tile as one icon (the log, the map editor).
export const HD_ICON = {
  r6c8: 'multiplier.webp', r6c13: 'take-in-range-or-deck.webp', r11c8: 'money.webp', r4c9: 'reputation.webp', r10c5: 'upgrade-card.webp', r10c14: 'Partner-Zoo.webp', r10c2: 'Fac.webp',
  r8c10: 'size-3.webp', r5c13: 'Worker.webp', r3c15: 'conservation.webp', r7c1: 'bonus-sponsor.webp',
  r3c2: 'xtoken-dotted.svg', r5c6: 'xtoken-dotted-plain.svg', r3c2_ns: 'xtoken-solid.svg', r5c6_ns: 'xtoken-solid-plain.svg',
  r6c6: 'clever.webp', r9c13: 'rescue.webp', r3c3: 'mark.webp', r4c10: 'scavenging.webp', r3c13: 'appeal.webp', r7c3: 'kiosk.webp', r5c1: 'shark-attack.webp', r5c2: 'store.webp',
  unstore: 'unstore.webp', discard: 'discard.svg', r11c14: 'wave.webp', r4c13: 'search-sponsor.webp', r4c2: 'digging.webp', r7c11: 'pouch.webp', r7c10: 'perception.webp', r5c14: 'pentagon.webp',
  r6c1: 'tile-bonus-ignore-conditions.webp', r6c2: 'tile-bonus-increased-hand.webp', r6c5: 'tile-bonus-sponsor-gray.webp', r5c15: 'tile-bonus-extra-shift.webp',
  r5c16: 'tile-bonus-icon.webp', r6c3: 'tile-bonus-kiosk-pavilion.webp', r6c4: 'tile-bonus-scoring-cards.webp',
  // the association tiles in vector (assets_src/icons_vector, rendered by scripts/build_vector_icons.py, 2026-12-19): the 5 partner zoos (their buttons take the `_plain` copy with the thinner outline) and the 10 universities
  r1c2: 'tile-partner-africa.webp', r1c3: 'tile-partner-americas.webp', r1c4: 'tile-partner-asia.webp', r1c5: 'tile-partner-australia.webp', r1c6: 'tile-partner-europe.webp',
  r7c14: 'tile-university-generic.webp', r7c15: 'tile-university-reputation-hand.webp', r8c1: 'tile-university-science-bird.webp', r8c2: 'tile-university-science-herbivore.webp',
  r8c3: 'tile-university-science-marine.webp', r8c4: 'tile-university-science-predator.webp', r8c5: 'tile-university-science-primate.webp', r8c6: 'tile-university-science-reputation.webp',
  r8c7: 'tile-university-science-reptile.webp', r8c8: 'tile-university-science-science.webp',
  'play-animal-discount': 'play-animal-discount.svg', 'play-animal-appeal': 'play-animal-appeal.svg', 'play-animal-ignore': 'play-animal-ignore.svg',          // (map T2: vector, so the small numbers stay sharp)
  r11c5: 'r11c5.svg', r11c6: 'r11c6.svg',          // the conservation project cards (the gold one: projects in play, the green one: base projects, also the Assertion / project bonus): vector, 2026-12-18
  'border-capacity': 'border-capacity.svg', ongoing: 'ongoing.svg',          // (map BDW4's blue space: the corner of a map with its border spaces, after the card Expansion Area; the tag of an ongoing effect beside it)
  'project-card': 'project-card.svg',          // (the green card drawn flat, with a thick outline like the other card icons: map BDW1's project bonus in its pentagon, association.js `slotGlyph`, 2026-12-24)
};
export const HD_VERSION = 'hd20261219a';          // (money.webp cut to the square on 2026-12-08: a new version so browsers load it)
// The page loads the 256 px copies (web/icons_256, scripts/build_icons_256.py; owner 2026-12-12), not the full-size files of web/icons_hd; the vector (.svg) pictures stay in icons_hd.
const WINTER_SVG = new Set(['r11c5.svg', 'r11c6.svg', 'project-card.svg', 'tile-play-animal-discount.svg', 'tile-play-animal-appeal.svg', 'tile-play-animal-ignore.svg']);          // (the two conservation project cards in the Winter theme: turquoise shield, icy gold; icons_hd/winter/)
const WINTER_WEBP = (file) => file === 'conservation.webp' || file === 'pentagon.webp' || file === 'pentagon-slim.webp' || file === 'rescue.webp' || file.startsWith('tile-bonus-');          // (icons_256/winter/: the shield in turquoise, the yellow of the bonus pentagons frosted, changelog 214 / 218)
export const hdUrl = (file) => { const w = S.winterTheme && (WINTER_SVG.has(file) || WINTER_WEBP(file)); return (file.endsWith('.svg') ? (w ? '/icons_hd/winter/' : '/icons_hd/') : (w ? '/icons_256/winter/' : '/icons_256/')) + file + '?v=' + HD_VERSION + (w ? 'w' : ''); };
export const iconUrl = (id) => HD_ICON[id] ? hdUrl(HD_ICON[id]) : '/icons/' + id + '.webp?v=art20261210';
export function moneyTile(root, cx, cy, size) {
  const id = 'mt' + (S.clipCount += 1), r = size * 0.24;
  const clip = svg('clipPath', { id });
  clip.append(svg('rect', { x: cx - size / 2, y: cy - size / 2, width: size, height: size, rx: r }));
  root.append(clip);
  root.append(svg('image', { href: iconUrl(ICON_IDS['bonus:money']), x: cx - size / 2, y: cy - size / 2, width: size, height: size, 'clip-path': 'url(#' + id + ')' }));
  root.append(svg('rect', { x: cx - size / 2, y: cy - size / 2, width: size, height: size, rx: r, class: 'money-border' }));
}

// the map's bonus space panel (left of the zoo map): the 3 locked workers on top, then the 7 bonus slots. A player cube covers a slot until its bonus has been
// chosen (a conservation project was supported) and a worker disappears when it is unlocked. Cubes and workers are drawn in the player's colour.
// BGA's player colours with a worker picture (web/workers); a colour that is not one of them gets the closest
const WORKER_COLORS = ['30a638', '1863a5', '7f4e30', '000000', '5a5856', 'ffffff', 'd1c81c', 'b91b1b', 'c028d3', 'cb7b19'];
function nearestPlayerColor(hex) {
  const c = hex.replace('#', '').toLowerCase();
  const rgb = (h) => [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  const dist = (h) => rgb(h).reduce((d, v, i) => d + Math.abs(v - rgb(c)[i]), 0);
  return WORKER_COLORS.reduce((best, h) => (dist(h) < dist(best) ? h : best));
}
export function workerUrl(seat) {
  return (S.winterTheme ? '/workers/winter/' : '/workers/') + nearestPlayerColor(seatRawColor(seat)) + '.webp' + (S.winterTheme ? WINTER_PIECE_V : '');          // (the Winter theme: BGA's snowmen, scripts/build_winter_pieces.py)          // (the colour as BGA has it: a white player keeps BGA's white meeple)
}
// the player pieces of the fan site (scripts/build_cubes.py): `kind` 'cubes' (projects, donations, marks, map 9 markers) or 'cylinders' (the reputation and conservation tracks), one picture per BGA colour
export const pieceUrl = (kind, hex) => (kind === 'cubes' && S.winterTheme ? '/cubes/winter/' + nearestPlayerColor(hex) + '.webp' + WINTER_PIECE_V : '/' + kind + '/' + nearestPlayerColor(hex) + '.webp');      // (the Winter theme: our cubes with a snowflake; the cylinders stay)
export const WINTER_PIECE_V = '?v=winter20261218c';
export const workerScale = () => (S.winterTheme ? 1.25 * 277 / 233 : 1);          // (the Winter theme: the snowmen are drawn 25 % bigger than the workers, owner 2026-12-18; their picture keeps 22 px round them for the baked-in icy glow, so the frame is drawn 277 / 233 bigger still; the side panel's icon: parkposter.css)
export const workerFile = (raw) => (S.winterTheme ? '/workers/winter/' + raw + '.webp' + WINTER_PIECE_V : '/workers/' + raw + '.webp');
// the same as an <image> in an svg whose viewBox is centred on the piece (cubes 48 px cells, cylinders 72): `size` is the side in the units of that svg
export function pieceImage(kind, hex, size) {
  return svg('image', { href: pieceUrl(kind, hex), x: -size / 2, y: -size / 2, width: size, height: size });
}
// icon (and whether to print the value on it) of a bonus slot
// The wide sprites of the university (Fac) and the partner zoo sit in the yellow pentagon of a placement bonus (board.js, 80 px high) and of a bonus space of the association panel (association.js,
// 71 px high) at the same share of the pentagon: height = FIT_H[type] x the pentagon's height, centred on the pentagon's body (FIT_DY x its height below the middle: the pentagon's mass lies low).
export const FIT_H = { Fac: 0.54, 'Partner-Zoo': 0.62 };
export const FIT_DY = 0.02;
// The partner zoo's grey blob is close to the yellow of the pentagon: it gets a soft dark shadow (an svg `filter: drop-shadow`, sized by the icon's height `h` in the units of the svg it lies in),
// the same on the placement bonuses, the association spaces and the HD pictures of the tracks (bonusart.js).
export const iconShadow = (type, h) => type === 'Partner-Zoo' ? `filter:drop-shadow(0 ${(h * 0.06).toFixed(2)}px ${(h * 0.06).toFixed(2)}px rgba(0,0,0,.85))` : '';
export const SLOT_ICON = {};   // the slots use the same icons as the placement bonuses (ICON_IDS 'bonus:<type>', named from BGA's stylesheet)
export const SLOT_NUMBER = new Set(['money', 'xtoken', 'reputation', 'conservation']);

// ---- rendering ------------------------------------------------------------------------------------------------
export const ACTION_NAMES = { animals: 'Animals', association: 'Association', build: 'Build', cards: 'Cards', sponsors: 'Sponsors' };
// the descriptive names of the special action cards of Marine Worlds (variant 1-4 of each type), for the tooltips; variant 0 is the plain card
export const VARIANT_NAMES = { animals_1: 'Ignore Animals', animals_2: 'Hunter Animals', animals_3: 'Discount Animals', animals_4: 'Mark Animals', association_1: 'Duplicate Association', association_2: 'Hire Association',
  association_3: 'X Association', association_4: 'Self-clever Association', build_1: 'Pavilion Build', build_2: 'Kiosk Build', build_3: '+1 Build', build_4: 'Terrain Build', cards_1: 'Keep Cards', cards_2: 'Digging Cards',
  cards_3: 'Snap Cards', cards_4: 'Clever Cards', sponsors_1: 'Trade Sponsors', sponsors_2: 'Money Sponsors', sponsors_3: 'Sunbathing Sponsors', sponsors_4: 'Marketing Sponsors' };

export const ACTION_ICON = { animals: 'action-animals', association: 'action-association', build: 'action-build', cards: 'action-cards', sponsors: 'action-sponsors' };
export function pic(name, h) {
  const id = S.iconNames[name];
  if (!id) return document.createTextNode('');
  const img = el('img', 'icon');
  img.decoding = 'sync'; img.src = iconUrl(id); img.alt = name; img.height = h;
  return img;
}

// the shift (em) that centres a number set in Park Num (Archivo, parkposter.css) with the letter-spacing `ls` (em) by its ink: the digits have uneven side bearings (a 1 especially), so the ink lies right / left of the middle;
// measured with a canvas
let inkCtx = null;
export function inkDxEm(text, ls = 0) {
  if (!inkCtx) inkCtx = document.createElement('canvas').getContext('2d');
  inkCtx.font = "100px 'Park Num'"; inkCtx.letterSpacing = (ls * 100) + 'px';
  const m = inkCtx.measureText(String(text));
  return -((m.actualBoundingBoxRight - m.actualBoundingBoxLeft) / 2 - m.width / 2) / 100;
}
// the shift of a two-digit money number in an svg text (bonus tiles, association strip), centred by its ink; the digits keep Park Num's own spacing
export const moneyDx = (v) => inkDxEm(v, 0) + 'em';
// A money number of two or more digits on a money tile (a placement bonus, a conservation track reward, a bonus slot of the association board): 90 % of the size of a
// single digit, a little tighter, and centred on the tile by its ink (horizontally and vertically). `fs` / `sw` are the font size and the outline width of a single digit,
// `cy` is the middle of the money tile; the result is the attributes of the svg <text> (x is the middle of the tile).
// A single-digit money number on a money tile, at full size (`fs`, outline `sw`), centred on the tile by its ink in both directions like `moneyTwo` (the old fixed baseline put the digit about 2 units above the tile's middle, owner 2026-12-08).
export function moneyOne(value, cx, cy, fs, sw) {
  if (!inkCtx) inkCtx = document.createElement('canvas').getContext('2d');
  inkCtx.font = "100px 'Park Num'"; inkCtx.letterSpacing = '0px';
  const m = inkCtx.measureText(String(value));
  return { x: cx, y: +(cy + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2 / 100 * fs).toFixed(2), dx: inkDxEm(value, 0) + 'em', style: `font-size:${fs}px;stroke-width:${sw}px` };
}
export const MONEY_TWO = { scale: .9, ls: -.04 };
export function moneyTwo(value, cx, cy, fs, sw) {
  if (!inkCtx) inkCtx = document.createElement('canvas').getContext('2d');
  const size = fs * MONEY_TWO.scale;
  inkCtx.font = "100px 'Park Num'"; inkCtx.letterSpacing = (MONEY_TWO.ls * 100) + 'px';
  const m = inkCtx.measureText(String(value));
  return { x: cx, y: +(cy + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2 / 100 * size).toFixed(2), dx: inkDxEm(value, MONEY_TWO.ls) + 'em',
           style: `font-size:${size.toFixed(2)}px;stroke-width:${(sw * MONEY_TWO.scale).toFixed(2)}px;letter-spacing:${MONEY_TWO.ls}em` };
}

