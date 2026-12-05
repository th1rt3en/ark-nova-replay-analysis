// [module] Park Nova's props: city park benches along the Grand Loop, two split-log benches by Mossbank Creek and its pond,
// two picnic tables, a tartan rug and a gingham blanket on the lawn, two sandstone flower beds and two lavender planters.
// Sprites rendered from small 3D models like the attractions (scripts/park_render/scene_props.py, props.py, props_more.py);
// this file is written by scripts/park_render/pack_props.py, do not edit it by hand (changelog "Park Nova: rendered benches, picnic spots and flower beds").
const DIR = '/assets/props/', V = '?v=props2';
const f = (n) => +(+n).toFixed(2);
// per sprite: file, anchor (the prop's ground centre, in sprite pixels), ppu (sprite pixels per render unit), size (pixels)
const META = {"bench_iron__N1": {"file": "bench-iron-N1", "anchor": [219, 217], "ppu": 8, "size": [581, 291]}, "bench_iron__N2": {"file": "bench-iron-N2", "anchor": [165, 223], "ppu": 8, "size": [487, 304]}, "bench_iron__E": {"file": "bench-iron-E", "anchor": [117, 230], "ppu": 8, "size": [390, 320]}, "bench_iron__SE": {"file": "bench-iron-SE", "anchor": [193, 222], "ppu": 8, "size": [544, 312]}, "bench_iron__W": {"file": "bench-iron-W", "anchor": [126, 211], "ppu": 8, "size": [340, 299]}, "bench_log__creek3": {"file": "bench-log-creek3", "anchor": [110, 149], "ppu": 8, "size": [291, 243]}, "bench_log__pond2": {"file": "bench-log-pond2", "anchor": [155, 135], "ppu": 8, "size": [396, 214]}, "picnic_table__t_N2": {"file": "picnic-table-t-N2", "anchor": [242, 223], "ppu": 8, "size": [556, 313]}, "picnic_table__t_W": {"file": "picnic-table-t-W", "anchor": [200, 222], "ppu": 8, "size": [485, 315]}, "picnic_tartan__tartan": {"file": "picnic-tartan-tartan", "anchor": [307, 125], "ppu": 8, "size": [614, 250]}, "picnic_gingham__gingham": {"file": "picnic-gingham-gingham", "anchor": [311, 137], "ppu": 8, "size": [622, 259]}, "bed_ring2__ring": {"file": "bed-ring2-ring", "anchor": [244, 109], "ppu": 8, "size": [489, 212]}, "bed_planter__pl_w": {"file": "bed-planter-pl-w", "anchor": [266, 148], "ppu": 8, "size": [542, 245]}};
// [sprite, kind, x, y, scale (render units -> map units), layer]: benches and beds face or follow the paths; logs face the water
const PLACES = [["bench_iron__N1", "bench", 909.5, 333.3, 1.2, "stand"], ["bench_iron__N2", "bench", 1267.7, 368.7, 1.2, "stand"], ["bench_iron__E", "bench", 1483.8, 716.7, 1.2, "stand"], ["bench_iron__SE", "bench", 1299.9, 869.3, 1.2, "stand"], ["bench_iron__W", "bench", 545.1, 747.6, 1.2, "stand"], ["bench_log__creek3", "log", 82.0, 440.0, 1.2, "stand"], ["bench_log__pond2", "log", 262.0, 868.0, 1.2, "stand"], ["picnic_table__t_N2", "table", 1231.3, 295.9, 1.4, "stand"], ["picnic_table__t_W", "table", 483.0, 755.7, 1.4, "stand"], ["picnic_tartan__tartan", "tartan", 1400.0, 345.0, 1.25, "flat"], ["picnic_gingham__gingham", "gingham", 240.0, 378.0, 1.25, "flat"], ["bed_ring2__ring", "ring", 745.0, 285.0, 1.45, "stand"], ["bed_ring2__ring", "ring", 1090.0, 262.0, 1.45, "stand"], ["bed_planter__pl_w", "planter", 485.0, 850.0, 1.45, "stand"], ["bed_planter__pl_w", "planter", 1258.0, 950.0, 1.45, "stand"]];
const NAME = {"bench": "city park bench", "log": "split-log bench by the water", "table": "picnic table", "tartan": "tartan picnic rug", "gingham": "gingham picnic blanket and basket", "ring": "sandstone flower bed", "planter": "lavender planter"};
function prop([key, kind, x, y, s]) {
  const m = META[key], u = 1 / m.ppu;
  return `<g class="prop" data-prop="${kind}" transform="translate(${x} ${y}) scale(${s})" pointer-events="none" role="img" aria-label="${NAME[kind]}">`
    + `<image href="${DIR}${m.file}.webp${V}" x="${f(-m.anchor[0] * u)}" y="${f(-m.anchor[1] * u)}" width="${f(m.size[0] * u)}" height="${f(m.size[1] * u)}" preserveAspectRatio="none"/></g>`;
}
// stand: [ground y, svg] pairs for the scene's depth-sorted items; flat: drawn on the lawn under them
export const PROPS = {
  stand: PLACES.filter((p) => p[5] === 'stand').map((p) => [p[3], prop(p)]),
  flat: PLACES.filter((p) => p[5] === 'flat').map(prop),
};
