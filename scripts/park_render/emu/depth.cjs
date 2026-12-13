const {draw}=require('./render.cjs'),fs=require('fs');
const bend=Buffer.alloc(96*112*64);const N=112,bytes=Buffer.alloc(N*N*96);
for(let f=0;f<96;f++){
 const {Z:z,flex}=draw(f*3.75,1),a=new Float32Array(N*N).fill(-1000);
 for(let y=0;y<N;y++)for(let x=0;x<N;x++){
 let sum=0,n=0;
 for(let j=0;j<4;j++)for(let i=0;i<4;i++){let d=z[(y*4+j)*448+x*4+i];if(d>-500){sum+=d;n++}}
 if(n)a[y*N+x]=sum/n;
 if(n&&y>=44&&y<108){
   let total=0;
   for(let j=0;j<4;j++)for(let i=0;i<4;i++)total+=flex[(y*4+j)*448+x*4+i];
   bend[(f*64+y-44)*N+x]=Math.round(7*total/(255*n))
 }
 }
 for(let pass=0;pass<5;pass++){
 const b=a.slice();
 for(let i=0;i<a.length;i++)if(a[i]<-500){
 let sum=0,n=0;for(let j of [-N,1,-1,N])if(b[i+j]>-500){sum+=b[i+j];n++}
 if(n)a[i]=sum/n
 }}
 for(let i=0;i<a.length;i++)bytes[f*N*N+i]=Math.max(0,Math.round(a[i]/2+127));
 if(f%16===0)console.log(f)
}
fs.writeFileSync('depth.gz',require('zlib').gzipSync(bytes,{level:9}))

fs.writeFileSync('bend.gz',require('zlib').gzipSync(bend,{level:9}))
