// Runs `fn(page)` in a headless Chromium. Needs `npm install` in this folder (playwright); CHROME_PATH can name a local Chrome instead of Playwright's own browser.
const fs=require('node:fs');
const {chromium}=require('playwright');
module.exports=async fn=>{
 const executablePath=process.env.CHROME_PATH;
 const browser=await chromium.launch(executablePath&&fs.existsSync(executablePath)?{executablePath}:{});
 try{
  const page=await browser.newPage({viewport:{width:1250,height:840},reducedMotion:'reduce'});
  page.on('pageerror',e=>console.error(e.message));
  await fn(page)
 }finally{await browser.close()}
}
