import { chromium } from '/opt/npm-tools/node_modules/playwright/index.mjs';
const b = await chromium.launch(); const p = await b.newPage({viewport:{width:1640,height:1040}});
const errs=[]; p.on('pageerror',e=>errs.push(e.message));
await p.goto('file://'+process.cwd()+'/render_full.html'); await p.waitForTimeout(800);
await p.screenshot({path:'/tmp/rock_layer.png', omitBackground:true}); console.log(errs); await b.close();
