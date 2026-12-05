// Artwork and planting layout for the open park grounds. Plant sprites are shared by every instance.
const ASSETS = '/assets/park-plants';
const plants = {
  'leafy-rose': { width: 84, height: 63, label: 'leafy rose bush' },
  'cottage-rose': { width: 78, height: 62, label: 'cottage rose bush' },
  'copper-myrtle': { width: 78, height: 65, label: 'copper-tipped myrtle' },
  silverleaf: { width: 55, height: 43 },
  fern: { width: 51, height: 33 },
  salvia: { width: 40, height: 49 },
  sedge: { width: 42, height: 37 },
};

const habitats = ['leafy-rose', 'cottage-rose', 'copper-myrtle'];
const habitatBySeed = {
  4: 'leafy-rose', 6: 'cottage-rose', 7: 'copper-myrtle', 9: 'leafy-rose', 10: 'copper-myrtle',
  11: 'cottage-rose', 13: 'leafy-rose', 15: 'copper-myrtle', 17: 'leafy-rose', 18: 'cottage-rose',
  201: 'copper-myrtle', 202: 'leafy-rose', 203: 'cottage-rose', 204: 'leafy-rose',
  205: 'cottage-rose', 206: 'copper-myrtle', 207: 'leafy-rose', 208: 'cottage-rose',
  209: 'copper-myrtle', 210: 'cottage-rose',
};

export const PARK_BUSHES = [
  [560, 292, .78, 6], [1300, 318, .74, 7], [470, 800, .72, 9], [1540, 556, .7, 13],
  [1886, 566, .9, 4], [1890, 880, .9, 15], [1330, 1012, .82, 11], [735, 926, .8, 10],
  [-60, 640, 1.2, 17], [2010, 620, 1.1, 18],
  [236, 474, .71, 201], [698, 341, .78, 202], [1019, 239, .79, 203], [1480, 300, .99, 204],
  [392, 749, .70, 205], [680, 757, .80, 206], [1245, 790, .68, 207], [1601, 807, .67, 208],
  [1770, 1000, .99, 209], [411, 1054, .73, 210],
];

// Loose planting pockets keep the walking surfaces clear.
const plantPockets=[
  [222,318,[[0,0,'fern',.92],[35,7,'sedge',.67],[61,-13,'silverleaf',.72]]],
  [470,305,[[0,0,'fern',.90],[37,20,'sedge',.57],[158,-18,'fern',.78]]],
  [805,268,[[0,0,'silverleaf',.69],[25,-11,'salvia',.68],[63,13,'fern',.76]]],
  [1138,250,[[0,0,'sedge',.83],[32,-11,'fern',.66],[51,15,'sedge',.55]]],
  [1395,286,[[0,0,'salvia',.72],[30,21,'fern',.89],[117,-28,'sedge',.62],[154,-17,'sedge',.78]]],
  [1845,321,[[0,0,'silverleaf',.85],[25,21,'salvia',.57]]],
  [420,589,[[0,0,'fern',.89],[34,-12,'sedge',.72],[60,8,'salvia',.64]]],
  [660,745,[[0,0,'silverleaf',.82],[27,20,'fern',.72],[41,5,'sedge',.54]]],   // (moved from 610,620: the slide tower stands there)
  [1167,465,[[0,0,'sedge',.72],[29,15,'salvia',.56],[69,20,'fern',.71]]],
  [721,796,[[0,0,'fern',.91],[32,5,'silverleaf',.63],[46,-16,'salvia',.56]]],
  [1160,810,[[0,0,'fern',.72],[19,17,'sedge',.54],[131,-37,'salvia',.72],[185,-70,'fern',.72]]],
  [317,851,[[0,0,'sedge',.86],[42,-3,'fern',.95],[68,4,'sedge',.58],[117,-10,'sedge',.80],[140,11,'fern',.71]]],
  [312,1051,[[0,0,'fern',.83],[34,-3,'sedge',.81],[166,-22,'sedge',.78],[194,-22,'fern',.87]]],
  [1492,553,[[0,0,'silverleaf',.85],[38,17,'sedge',.58],[123,4,'fern',.85],[152,21,'salvia',.59]]],
  [1824,789,[[0,0,'silverleaf',.76],[35,18,'sedge',.59],[-58,46,'salvia',.65],[-90,58,'sedge',.65]]],
  [1247,1009,[[0,0,'sedge',.78],[31,17,'fern',.82],[46,-14,'salvia',.61],[103,-39,'silverleaf',.66]]],
  [657,1023,[[0,0,'salvia',.76],[-16,17,'fern',.84],[12,24,'sedge',.62]]],
  [1702,1030,[[0,0,'fern',.85],[45,21,'sedge',.62],[120,-58,'silverleaf',.71],[155,-66,'sedge',.70]]],
];

const round = (n) => Math.round(n * 100) / 100;

function plantSprite(type, scale, floor, seed) {
  const form = plants[type];
  let variation = seed * 7907 + 807;
  function next() {
    variation = (Math.imul(variation, 1664525) + 1013904223) >>> 0;
    return variation / 4294967296;
  }
  const width = form.width * scale * (.95 + next() * .10);
  const height = form.height * scale * (.92 + next() * .14);
  const angle = round((next() - .5) * 9);
  const shadowX = 5.74, shadowY = round(floor + 2.38);
  const art = `<g pointer-events="none" aria-hidden="true">
    <ellipse cx="${shadowX}" cy="${shadowY}" rx="${round(width * .38 + 3.85)}" ry="${round(Math.max(4, width * .14))}" fill="#45542C" opacity=".22" transform="rotate(20 ${shadowX} ${shadowY})"/>
    <ellipse cx="2" cy="${round(floor + 1)}" rx="${round(width * .28)}" ry="${round(Math.max(3, width * .09))}" fill="#384822" opacity=".22"/>
    <image href="${ASSETS}/${type}.webp" x="${round(-width / 2)}" y="${round(floor - height)}" width="${round(width)}" height="${round(height)}" preserveAspectRatio="none" transform="rotate(${angle} 0 ${round(floor)})"/>
  </g>`;
  return { art, width, height };
}

export function bushPlanting(scale, seed) {
  const type = habitatBySeed[seed] || habitats[seed % habitats.length];
  const floor = scale * 25;
  const { art, width, height } = plantSprite(type, scale, floor, seed);
  return { type, art, label: plants[type].label };
}

export function wattleFoliage(scale, seed) {
  return plantSprite('leafy-rose', scale * .48, scale * 9, seed).art;
}

export function companionPlant(type, x, y, scale, seed) {
  return `<g transform="translate(${x} ${y})" data-park-plant="${type}" pointer-events="none" aria-hidden="true">${plantSprite(type, scale, 0, seed).art}</g>`;
}

export function companionPlantings() {
  let variation = 500;
  return plantPockets.flatMap(([x, y, members]) => members.map(([dx, dy, type, scale]) => [
    y + dy,
    companionPlant(type, x + dx, y + dy, scale, variation++),
  ]));
}

export const HEDGE_SRC = `${ASSETS}/uncut-flowering-hedge.webp?v=20261122a`;
export function floweringHedge(href = HEDGE_SRC) {
  return `<image data-ground="hedge" href="${href}" x="-1303" y="-60" width="4506" height="420" preserveAspectRatio="none" pointer-events="none" aria-hidden="true"/>`;
}
