const fs=require('fs'),{save,blank}=require('./png.cjs'),{parts,materials}=process.env.CACHED?require('v8').deserialize(fs.readFileSync('geometry.bin')):require('./model.cjs');
require('./finish.cjs')({parts,materials});
const prior=process.argv.includes("prior");
const {sin,cos,hypot,floor,max,min,ceil,abs,round,PI}=Math;
for(const {V,I} of parts){
 for(let v of V)v.push(0,0,0)
 for(let j=0;j<I.length;j+=3){
 let A=V[I[j]],B=V[I[j+1]],C=V[I[j+2]];
 for(let k=0;k<3;k++){
 let l=(k+1)%3,r=(k+2)%3,d=(B[l]-A[l])*(C[r]-A[r])-(B[r]-A[r])*(C[l]-A[l]);
 A[8+k]+=d;B[8+k]+=d;C[8+k]+=d
 }}
 for(let v of V){let d=hypot(v[8],v[9],v[10])||1;for(let k=8;k<11;k++)v[k]/=d}
}
function draw(deg,ss=2,clay=false,detail=false){
 const w=448*ss,h=448*ss,raw=new Uint8ClampedArray(w*h*4),Z=new Float32Array(w*h).fill(-1e6),a=deg*PI/180,c=cos(a),s=sin(a);
 const flex=new Uint8Array(w*h);
 for(let part of parts){
 if(detail&&['Mantle fringe','Thighs'].includes(part.name))continue;
 let {id,V,I}=part,{img,cutoff}=materials[id],tex=img.pixels,W=img.w,H=img.h;
 let vs=new Float32Array(V.length*8);
 for(let l=0;l<V.length;l++){
 let v=V[l],x=v[0]*c+v[2]*s,z=v[2]*c-v[0]*s,nx=v[8]*c+v[10]*s,nz=v[10]*c-v[8]*s,orient=nz<0?-1:1;
 let dot=(-.52*nx-.64*v[9]+nz*.56)*orient;
 let light=clay?(.48+.42*dot):materials[id].name==='Antique gold'?(.86+.235*dot+.1*max(0,dot)**9):(.957+.082*dot);
 // Ambient occlusion on the interior of the circlet separates the two rows.
 if(!clay&&!prior&&materials[id].name==='Antique gold'){
   const f=max(0,min(1,(116*c-z+2)/26));
   light*=1-.24*f*f*(3-2*f);
 }
 let o=l*8;vs[o]=(224+(detail?(x-129*s)*3:x))*ss;vs[o+1]=(detail?(v[1]-46)*3:v[1]-36)*ss;vs[o+2]=z;vs[o+3]=v[3]*(W-1);vs[o+4]=v[4]*(H-1);
 for(let k=0;k<3;k++)vs[o+5+k]=light*(clay?1-.06*k:v[5+k]);
 }
 for(let j=0;j<I.length;j+=3){
 let A=8*I[j],B=8*I[j+1],C=8*I[j+2],x0=vs[A],y0=vs[A+1],bx=vs[B]-x0,by=vs[B+1]-y0,cx=vs[C]-x0,cy=vs[C+1]-y0,D=bx*cy-cx*by;
 if(abs(D)<.001)continue;
 let L=max(0,ceil(min(x0,vs[B],vs[C]))),R=min(w-1,max(x0,vs[B],vs[C])),T=max(0,ceil(min(y0,vs[B+1],vs[C+1]))),Y=min(h-1,max(y0,vs[B+1],vs[C+1]));
 for(let y=T;y<=Y;y++)for(let x=L;x<=R;x++){
 let m=((x-x0)*cy-(y-y0)*cx)/D,n=((y-y0)*bx-(x-x0)*by)/D,l=1-m-n;if(min(m,n,l)<-.000001)continue;
 let i=y*w+x,z=l*vs[A+2]+m*vs[B+2]+n*vs[C+2];if(z<=Z[i])continue;
 let u=l*vs[A+3]+m*vs[B+3]+n*vs[C+3],v=l*vs[A+4]+m*vs[B+4]+n*vs[C+4],px=4*(round(v)*W+round(u));
 if(tex[px+3]<255*cutoff)continue;
 Z[i]=z;
 // Mantle atlas cells are 106 pixels high. Weight the free end of each 3D vane.
 if(process.argv.includes("depth"))flex[i]=part.name==='Mantle fringe'?Math.round(255*((v%106)/105)**2):0;
 for(let k=0;k<3;k++)raw[i*4+k]=(clay?250:tex[px+k])*(l*vs[A+5+k]+m*vs[B+5+k]+n*vs[C+5+k]);
 raw[i*4+3]=255;
 }
 }
 }
 if(process.argv.includes("depth"))return {Z,flex}; const out=blank(448,448);for(let y=0;y<448;y++)for(let x=0;x<448;x++){
 let i=(y*448+x)*4,r=0,g=0,b=0,a=0;
 for(let k=0;k<ss;k++)for(let l=0;l<ss;l++){
 let j=((y*ss+k)*w+x*ss+l)*4;r+=raw[j];g+=raw[j+1];b+=raw[j+2];a+=raw[j+3]
 }
 if(a){out.pixels[i]=round(r*255/a);out.pixels[i+1]=round(g*255/a);out.pixels[i+2]=round(b*255/a);out.pixels[i+3]=round(a/(ss*ss))}
 }
 return out
}
function proof(){
 let img=blank(1344,896);
 [0,45,90,135,180,60].forEach((a,i)=>{
 let pic=draw(a,3,i==5);for(let y=0;y<448;y++)for(let x=0;x<448;x++){
 let k=(y*448+x)*4,o=((y+448*floor(i/3))*img.w+x+i%3*448)*4,t=pic.pixels[k+3]/255;
 for(let c=0;c<3;c++)img.pixels[o+c]=t*pic.pixels[k+c]+(1-t)*[37,62,49][c];img.pixels[o+3]=255
 }
 });save(img,'proof.png')
}
module.exports={parts,materials,draw};
if(require.main===module){
 if(!process.argv[2])proof();else{
 if(process.argv[2]==='release'){proof()}
 fs.mkdirSync('final',{recursive:true});for(let i=0;i<96;i++){
 save(draw(i*3.75,3),'final/'+i+'.png');if(i%12===0)console.log(i)
 }}
}




