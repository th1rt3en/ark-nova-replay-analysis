// paint the sign textures and posts: cd scripts/park_render/signs && node gen.mjs  (writes out/*.png; then convert to web/assets/signs/*.webp, see README)
import { chromium } from '/opt/npm-tools/node_modules/playwright/index.mjs';
import fs from 'fs';
const html = `<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:transparent}svg{display:block}</style><div id="out"></div><script>${fs.readFileSync('../fence/logs.js','utf8').replace(/^let GID = 0;/m,'')}\n${fs.readFileSync('textures.js','utf8').replace('let GID = 0;','var GID = 0;')}</script>`;
fs.writeFileSync('gen.html', html);
const b = await chromium.launch(); const p = await b.newPage({viewport:{width:1600,height:1000}});
const errs=[]; p.on('pageerror',e=>errs.push(e.message));
await p.goto('file://'+process.cwd()+'/gen.html'); await p.waitForTimeout(500);
const meta = await p.evaluate(() => window.META);
fs.mkdirSync('out', { recursive: true });
for (const k of Object.keys(meta)) await (await p.$('#' + k)).screenshot({ path: `out/${k}.png`, omitBackground: true });
fs.writeFileSync('out/meta.json', JSON.stringify(meta));
console.log(errs, Object.keys(meta)); await b.close();
