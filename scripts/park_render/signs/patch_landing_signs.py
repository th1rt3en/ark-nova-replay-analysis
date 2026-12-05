"""Patch web/js/landing.js and web/css/landing.css for the painted trail signs: python patch_landing_signs.py WEB_DIR VERSION"""
import sys, re
WEB, VER = sys.argv[1:3]
js = open(f'{WEB}/js/landing.js', encoding='utf-8').read()
composer = open(sys.argv[3] if len(sys.argv) > 3 else 'sign.js', encoding='utf-8').read().replace("SGV = '?v=signs1'", f"SGV = '?v={VER}'")
composer = composer.replace('// [the composer that goes into landing.js] ', '// ')
a = js.index('function signShape(w) {'); b = js.index('// the compass rose', a)
js = js[:a] + composer.strip() + '\n' + js[b:]
js = js.replace("function defs() {\n  const s = 7,", "function defs() {\n  const s = 7,", 1)
js = js.replace("  return `<defs>\n  <pattern id=\"mesh\"", "  return `<defs>${SIGN_DEFS}\n  <pattern id=\"mesh\"", 1)
old_place = js[js.index('function place(id, [x, y, s, v, signOffset]) {'):js.index('/* ================= a whole park')]
new_place = old_place.replace('function place(id, [x, y, s, v, signOffset]) {', 'function place(id, [x, y, s, v, signOffset, signDx = 0]) {')
new_place = new_place.replace("const lab = `<g transform=\"translate(${f(x)} ${f(signY)})\">", "const lab = `<g transform=\"translate(${f(x + signDx)} ${f(signY)})\">")
new_place = new_place.replace('<g class="sign"></g><text y="9" text-anchor="middle" font-size="25" style="font-family:\'Land Sign\',sans-serif">${o.name}</text></g></g>`;',
  '<g class="sign"></g><text y="-13" text-anchor="middle" font-size="20" filter="url(#routed)">${o.name}</text></g></g>`;')
assert new_place != old_place and 'filter="url(#routed)"' in new_place
js = js.replace(old_place, new_place)
js = js.replace("  // The signs ground at the ends of their posts, independently of the attraction footprint.\n  for (const p of placed) items.push([p.signY + 42, p.lab]);",
                "  // The signs ground at the feet of their posts, independently of the attraction footprint.\n  for (const p of placed) items.push([p.signY + 22, p.lab]);")
js = js.replace("    replay: [440, 352, .8, 1, 98],                     // on its rock, nearer the hedge; the sign stays at its old height",
                "    replay: [440, 352, .8, 1, 38, 35],                 // on its rock, nearer the hedge; the sign stands on the front of the rock (6th value: the sign's x offset)")
js = js.replace("  // id: [x, y (ground line), scale, variant, sign offset from the ground line]", "  // id: [x, y (ground line), scale, variant, sign offset from the ground line, optional sign x offset]")
js = js.replace("field.style.left = m.e + 'px'; field.style.top = (m.f + 44) + 'px';", "field.style.left = m.e + 'px'; field.style.top = (m.f + 26) + 'px';")
js = js.replace("b.style.left = m.e + 'px'; b.style.top = (m.f - 40) + 'px';", "b.style.left = m.e + 'px'; b.style.top = (m.f - 58) + 'px';")
old_fit = "function fitLabels() { map.querySelectorAll('.lab').forEach((g) => { g.querySelector('.sign').innerHTML = signShape(g.querySelector('text').getComputedTextLength() + 66); }); }"
assert old_fit in js
js = js.replace(old_fit, """// each board is painted in its attraction's colour (Reconstruction's yellow a little darker, so the cream letters read)
const SIGN_COL = { sandbox: '#C2841A' };
function fitLabels() { map.querySelectorAll('.lab').forEach((g, i) => { const id = g.dataset.opt; g.querySelector('.sign').innerHTML = signShape(g.querySelector('text').getComputedTextLength() + 30, id, SIGN_COL[id] || ATT[id].c, i * 7 + 3); }); }""")
js = js.replace("/* the signs fit their text */", "/* the signs fit their text */")
for k in ['SIGN_DEFS}', "signDx = 0", "items.push([p.signY + 22", "m.f + 26", "m.f - 58", "SIGN_COL"]: assert k in js, k
open(f'{WEB}/js/landing.js', 'w', encoding='utf-8', newline='\n').write(js)

css = open(f'{WEB}/css/landing.css', encoding='utf-8').read()
old = css[css.index('.lab text{font-weight:600;fill:#F4D27A;transition:fill .2s}'):css.index('.lab:focus{outline:none}')]
css = css.replace(old, """/* the trail signs (landing.js signShape): a plank painted in the attraction's colour, the name routed in and filled cream (Alegreya Sans SC) */
#map .lab text{font-family:'Land Trail','Land Sign',sans-serif;font-weight:800;letter-spacing:.5px;fill:#F6EAC8;transition:fill .2s}
.lab .bd{transition:filter .2s}
/* hover / focus: the paint brightens and the letters turn white */
.lab.on .bd{filter:brightness(1.16) saturate(1.08)}
.lab.on text{fill:#FFFDF6}
""")
css = css.replace('.lab:focus-visible .board{stroke:#fff;stroke-width:4}', '.lab:focus-visible .bd{filter:brightness(1.22)}')
css = css.replace("@font-face { font-family: 'Land Sign';", "@font-face { font-family: 'Land Trail'; font-weight: 800; font-display: swap; src: url(/fonts/alegreya-sans-sc-latin-800-normal.woff2) format('woff2'); }\n@font-face { font-family: 'Land Sign';", 1)
assert "Land Trail" in css and '.board' not in css.split('/* the trail signs')[1].split('.lab:focus{')[0]
open(f'{WEB}/css/landing.css', 'w', encoding='utf-8', newline='\n').write(css)
print('ok')
