"""landing.js: the Arcade becomes the rendered one. python patch_landing_arcade.py WEB VERSION"""
import sys, re
WEB, VER = sys.argv[1:3]
p = f'{WEB}/js/landing.js'; s = open(p, newline='').read()
nl = '\r\n' if '\r\n' in s[:5000] else '\n'; s = s.replace('\r\n', '\n')
s, n = re.subn(r"import \{ RENDERED \} from './park-rendered\.js\?v=[^']*';", f"import {{ RENDERED }} from './park-rendered.js?v={VER}';", s); assert n == 1
a = s.index('/* --- Arcade: an arcade hall'); b = s.index('/* --- Adventure Playground')
s = s[:a] + s[b:]
old = 'mini: arcadeArt,'; assert s.count(old) == 1; s = s.replace(old, 'mini: RENDERED.mini,')
assert 'arcadeArt' not in s
open(p, 'w', newline='').write(s.replace('\n', nl))
print('ok')
