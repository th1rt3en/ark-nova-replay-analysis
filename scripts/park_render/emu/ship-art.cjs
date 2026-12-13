const fs=require('fs'),z=require('zlib'),path=require('path')
// The four images the park loads (web/js/park-emu-walk.js) go straight to web/assets/emu; OUT=<folder> writes them elsewhere (to compare with the shipped ones).
const OUT=process.env.OUT||path.resolve(__dirname,'../../../web/assets/emu')
fs.mkdirSync(OUT,{recursive:true})
fs.copyFileSync('locks.webp',path.join(OUT,'tips09.webp'))
const depths=z.gunzipSync(fs.readFileSync('depth.gz'))
// PNG stores the 96 112x112 depth planes as an 8-bit grayscale strip grid, no color profile.
const int=n=>{let b=Buffer.alloc(4);b.writeUInt32BE(n);return b}
const chunk=(type,data)=>{const a=Buffer.concat([Buffer.from(type),data]);return Buffer.concat([int(data.length),a,int(z.crc32(a))])}
const rows=[]
for(let y=0;y<112*12;y++){
 let row=Buffer.alloc(897);row[0]=4
 for(let x=0;x<896;x++){
 const i=(((y/112|0)*8+(x/112|0))*112+y%112)*112+x%112
 let a=x?rowsPixel(x-1,y):0,b=y?rowsPixel(x,y-1):0,c=x&&y?rowsPixel(x-1,y-1):0
 let p=a+b-c,A=Math.abs(p-a),B=Math.abs(p-b),C=Math.abs(p-c)
 row[x+1]=depths[i]-(A<=B&&A<=C?a:B<=C?b:c)
 }
 rows.push(row)
}
function rowsPixel(x,y){return depths[(((y/112|0)*8+(x/112|0))*112+y%112)*112+x%112]}
fs.writeFileSync(path.join(OUT,'depth09.png'),Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',Buffer.concat([int(896),int(1344),Buffer.from([8,0,0,0,0])])),chunk('IDAT',z.deflateSync(Buffer.concat(rows),{level:9})),chunk('IEND',Buffer.alloc(0))]))
require('./chrome.cjs')(async page=>{
 await page.route('http://frames.test/**',r=>{let f=new URL(r.request().url()).pathname.slice(1);return f?r.fulfill({path:path.resolve(f)}):r.fulfill({contentType:'text/html',body:'<body></body>'})})
 await page.goto('http://frames.test/')
 const images=await page.evaluate(async()=>{
 async function sheet(n,w,h,file,q){
 let c=document.createElement('canvas');c.width=n*w;c.height=n*h
 let g=c.getContext('2d');g.imageSmoothingQuality='high'
 for(let i=0;i<(file?1:96);i++){
 let im=new Image();im.src=file||'final/'+i+'.png';await im.decode()
 if(file)g.drawImage(im,0,0,c.width,c.height)
 else g.drawImage(im,i%10*w,Math.floor(i/10)*h,w,h)
 }
 return c.toDataURL('image/webp',q).split(',')[1]
 }
 return [await sheet(10,224,224,null,.855),await sheet(7,112,104,'chickfull.webp',.84)]
 })
 images.forEach((s,i)=>fs.writeFileSync(path.join(OUT,(i?'chicks':'adult')+'09.webp'),Buffer.from(s,'base64')))
})
