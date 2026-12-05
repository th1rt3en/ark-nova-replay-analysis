"""landing.js: the Observation Tower becomes the rendered one, on its rock, nearer the hedge. python patch_landing_tower.py WEB VERSION"""
import sys, re
WEB, VER = sys.argv[1:3]
p = f'{WEB}/js/landing.js'; s = open(p, newline='').read()
nl = '\r\n' if '\r\n' in s[:5000] else '\n'; s = s.replace('\r\n', '\n')
s, n = re.subn(r"import \{ RENDERED \} from './park-rendered\.js\?v=[^']*';", f"import {{ RENDERED }} from './park-rendered.js?v={VER}';", s); assert n == 1
a = s.index('/* --- Observation Tower: the lattice tower'); b = s.index('/* --- Adventure Playground')
s = s[:a] + s[b:]
for old, new in (('replay: towerArt,', 'replay: RENDERED.replay,'),
                 ("    replay: [432, 403, .8, 1, 47],", "    replay: [440, 352, .8, 1, 98],                     // on its rock, nearer the hedge; the sign stays at its old height"),
                 ("    ['M604 490C552 453 487 416 432 403', 24],                            // Observation Tower",
                  "    ['M604 490C556 456 516 432 486 421', 24],                            // Observation Tower (to the stepping stones and the steps up its rock)")):
    assert s.count(old) == 1, old; s = s.replace(old, new)
assert 'towerArt' not in s
open(p, 'w', newline='').write(s.replace('\n', nl))
print('ok')
# the painted ground lost the tower's grey pad: a new cache version for it (landing.js and the preload in index.html)
s = open(p, newline='').read()
old = 'href="/assets/park-oat-hardpack-entrance.webp"'; assert s.count(old) == 1
s = s.replace(old, f'href="/assets/park-oat-hardpack-entrance.webp?v={VER}"'); open(p, 'w', newline='').write(s)
h = f'{WEB}/index.html'; t = open(h, newline='').read()
old = 'href="/assets/park-oat-hardpack-entrance.webp"'; assert t.count(old) == 1
t = t.replace(old, f'href="/assets/park-oat-hardpack-entrance.webp?v={VER}"')
t, n = re.subn(r"landing\.js\?v=[^\"]*", f"landing.js?v={VER}", t); assert n == 1
open(h, 'w', newline='').write(t)
print('index ok')
