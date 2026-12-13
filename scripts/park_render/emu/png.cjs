const fs=require('node:fs'),z=require('node:zlib'),assert=require('node:assert/strict');
function decode(b){
 const w=b.readUInt32BE(16),h=b.readUInt32BE(20),n=w*4;
 assert.deepEqual([...b.subarray(24,29)],[8,6,0,0,0]);
 let chunks=[];
 for(let i=8;i<b.length;){let len=b.readUInt32BE(i);if(b.toString('ascii',i+4,i+8)==='IDAT')chunks.push(b.subarray(i+8,i+8+len));i+=12+len}
 const data=z.inflateSync(Buffer.concat(chunks)),pixels=Buffer.alloc(n*h);
 for(let y=0;y<h;y++){
 const filter=data[y*(n+1)];
 assert(filter<=4);
 for(let x=0;x<n;x++){
 const i=y*n+x,a=x>=4?pixels[i-4]:0,b=y?pixels[i-n]:0,c=y&&x>=4?pixels[i-n-4]:0;
 const p=a+b-c,A=Math.abs(p-a),B=Math.abs(p-b),C=Math.abs(p-c);
 pixels[i]=data[i+y+1]+[0,a,b,(a+b)>>1,A<=B&&A<=C?a:B<=C?b:c][filter];
 }}
 return {w,h,pixels}
}
function u(v){let b=Buffer.alloc(4);b.writeUInt32BE(v);return b}
function chunk(type,b){const d=Buffer.concat([Buffer.from(type),b]);return Buffer.concat([u(b.length),d,u(z.crc32(d))])}
function save({w,h,pixels},file){
 const rows=Buffer.alloc((4*w+1)*h);for(let y=0;y<h;y++)pixels.copy(rows,1+y*(4*w+1),y*w*4,(y+1)*w*4);
 const data=Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',Buffer.concat([u(w),u(h),Buffer.from([8,6,0,0,0])])),chunk('IDAT',z.deflateSync(rows,{level:3})),chunk('IEND',Buffer.alloc(0))]);if(file)fs.writeFileSync(file,data);return data
}
const load=f=>decode(fs.readFileSync(f)),blank=(w,h)=>({w,h,pixels:Buffer.alloc(4*w*h)});
module.exports={load,save,blank}
