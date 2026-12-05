import { chromium } from '/opt/npm-tools/node_modules/playwright/index.mjs';
import fs from 'fs';
const b = await chromium.launch(); const p = await b.newPage();
for (const f of fs.readdirSync('boards').filter(f => f.endsWith('.svg'))) {
  const svg = fs.readFileSync('boards/' + f, 'utf8'); const w = +svg.match(/width="([\d.]+)"/)[1], h = +svg.match(/height="([\d.]+)"/)[1];
  await p.setViewportSize({ width: Math.ceil(w), height: Math.ceil(h) });
  await p.setContent(`<style>html,body{margin:0;background:transparent}svg{display:block}</style>${svg}`);
  await p.screenshot({ path: 'boards/' + f.replace('.svg', '.png'), omitBackground: true, clip: { x: 0, y: 0, width: Math.ceil(w), height: Math.ceil(h) } });
}
await b.close();
