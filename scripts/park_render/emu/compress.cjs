const fs=require('fs')
require('./chrome.cjs')(async p=>{
 const encoded=await p.evaluate(async data=>{let i=new Image();i.src='data:image/png;base64,'+data;await i.decode()
 let c=document.createElement('canvas');c.width=i.width;c.height=i.height;c.getContext('2d').drawImage(i,0,0)
 return c.toDataURL('image/webp',.9).split(',')[1]},fs.readFileSync('locks.png','base64'))
 fs.writeFileSync('locks.webp',Buffer.from(encoded,'base64'))
})
