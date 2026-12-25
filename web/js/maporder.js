// [module] The order of the maps, the same wherever maps are listed (owner 2026-12-24): every page that shows a list of maps sorts it with `byMap`, whatever order the server sends.
// The engine keeps its own order (data/maps.json, engine/map_select.py `pool`): a random map is drawn by its place in that list, so sorting it there would give a saved seed other maps.
export const MAP_ORDER = ['A', '0', '1', '1a', '2', '2a', '3', '3a', '4', '4a', '5', '5a', '6', '6a', '7', '7a', '8', '8a', '9', '10', '11', '12', '13', '14', 'T1', 'T2', 'BDW1', 'BDW2', 'BDW3', 'BDW4'];
const place = (id) => { const i = MAP_ORDER.indexOf(String(id)); return i < 0 ? MAP_ORDER.length : i; };          // (a map that is not in the list, e.g. a custom one, comes last)
// a sorted copy; `list` = map ids, or objects with an `id`
export const byMap = (list) => [...list].sort((a, b) => place(a.id ?? a) - place(b.id ?? b));
