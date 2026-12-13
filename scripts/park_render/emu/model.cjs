const fs=require('fs'),{load,save,blank}=require('./png.cjs');
const {sin,cos,PI,abs,sqrt,hypot,min,max,pow,round,floor,atan2}=Math,tau=2*PI;
const clamp=t=>max(0,min(1,t)),mix=(a,b,t)=>a+(b-a)*t,smooth=t=>clamp(t)**2*(3-2*clamp(t));
let seed=731;const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296),jitter=()=>rand()*2-1;
function sample(im,x,y){const i=4*(round(y)*im.w+round(x)),b=im.pixels;return [b[i],b[i+1],b[i+2],b[i+3]]}
const combine=(a,b,t)=>a.map((v,k)=>mix(v,b[k],t));
function curve(table,x){
 let j=0;while(j<table.length-2&&table[j+1][0]<x)j++;
 let a=table[j],b=table[j+1],p=table[max(0,j-1)],q=table[min(j+2,table.length-1)],d=b[0]-a[0],t=clamp((x-a[0])/d);
 return a.slice(1).map((v,k)=>{k++;return mix(v,b[k],smooth(t))+t*(1-t)*d*((1-t)*(b[k]-p[k])/(b[0]-p[0])-t*(q[k]-a[k])/(q[0]-a[0]))})
}
let materials=[],parts=[],part;
function mat(name,img,cutoff=0){materials.push({name,img,cutoff});return materials.length-1}
function group(name,id){part={name,id,V:[],I:[]};parts.push(part)}
function grid(w,h,fun){
 let {V,I}=part,start=V.length;
 for(let j=0;j<=h;j++)for(let i=0;i<=w;i++){
  const u=i/w,v=j/h,[x,y,z,s=u,t=v,r=1,g=r,b=r]=fun(u,v);
  V.push([x,y,z,s,t,r,g,b]);if(i*j){let k=start+j*(w+1)+i;I.push(k-w-2,k-w-1,k,k-w-2,k,k-1)}
 }
}
function paint(w,h,func){
 let img=blank(w,h);for(let y=0;y<h;y++)for(let x=0;x<w;x++){
 let v=func(x/(w-1),y/(h-1)),i=(y*w+x)*4;
 for(let c=0;c<4;c++)img.pixels[i+c]=round(clamp((v[c]??255)/255)*255)
 }return img
}

// The section controls follow the two edges of the approved profile. Distances
// are measured in the coordinate system of its 600 px canvas, centred on 300.
const [front,,side,,back]=fs.readdirSync('PNG').sort().map(f=>load('PNG/'+f));
const heads=load('heads.png'),rear=load('rear.png');
const fade=(lo,hi,x)=>smooth((x-lo)/(hi-lo)), sq=x=>x*x;
function ink(im,x,y){
 const i=floor(x),j=floor(y),p=im.pixels,a=(j*im.w+i)*4,b=a+4*im.w,u=x-i,v=y-j;
 let col=[];
 for(let c=0;c<4;c++)col.push(mix(mix(p[a+c],p[a+4+c],u),mix(p[b+c],p[b+4+c],u),v));
 return col
}
// Parameter, width radius, throat y,z, nape y,z, lateral mid-section y,z
const loft=[
 [73,.1,84,118,84,116,84,117],
 [85,29,88,149,88,87,88,118],
 [96,32,96,151,96,85,96,116],
 [106,38.2,106,158,106,80.8,106,113.9],
 [116,40.6,116,161,116,78.6,116,112.8],
 [127,40.25,127,162,127,78.9,127,112.4],
 [137,37.1,137,155,137,81,137,112.9],
 [147,31.8,147,149,147,83.5,147,113],
 [158,26.5,158,142,158,89.5,158,115],
 [175,22,175,143,175,96,175,119],
 [190,22,190,146,190,97,190,122],
 [204,24,204,149,204,96,204,123],
 [217,27,217,154,217,94,217,124],
 [232,32,232,158,230,89,232,123],
 [242,39,242,161,236,78,241,118],
 [255,53,255,164,231,58,249,106],
 [272,74,272,166,222,39,260,90],
 [291,94,291,163,214,21,273,72],
 [313,111,313,157,209,0,287,50],
 [339,124,339,148,212,-28,305,23],
 [368,132,368,129,223,-63,326,-8],
 [389,134,389,105,242,-101,346,-34],
 [409,127,409,72,270,-132,367,-62],
 [426,112,426,27,303,-153,388,-89],
 [441,92,437,-21,342,-164,410,-112],
 [452,62,440,-68,379,-166,423,-128],
 [461,33,439,-104,410,-156,428,-132],
 [470,1,432,-130,431,-131,431,-130]
];
const ae=.711;
function surface(a,t){
 let [rx,yf,zf,yb,zb,ym,zm]=curve(loft,t),k=cos(a),h=sin(a),f=(1+k)*.5;
 let y=mix(yb,yf,f)+(ym-(yf+yb)/2)*h*h;
 let z=mix(zb,zf,f)+(zm-(zf+zb)/2)*h*h;
 let x=rx*h;
 let orbital=fade(98,112,t)*fade(145,120,t);
 x*=1-.043*orbital*k*k;
 const dz=z-116,dist=hypot(x,dz);
 if(t<160&&dist>.01){
  const limit=30.9+Math.max(0,y-95.4)*.68;
  const u=Math.max(0,1-abs(dist-limit)/7);
  const fraction=(min(dist,limit)-1.75*u*u)/dist;
  x*=fraction;z-=dz*(1-fraction)
 }
 // Uneven hanging edge of the mantle.
 const A=atan2(x,z+23),o=fade(334,416,y);
 y+=o*(3.1*sin(24*A+.053*x)+1.55*sin(48*A-.041*z)+.92*cos(69*A));
 y-=o*(6+1*Math.cos(A));
 z+=o*(-7+1.1*sin(27*A));
 let d=hypot((abs(a)-ae)*42,t-116);
 let r=.52*Math.exp(-sq(d/5))-.38*Math.exp(-sq((d-7.9)/2.3));
 r+=.5*Math.exp(-sq((t-106)/4)-sq((abs(a)-ae)/.35));
 return [x+r*h,y,z+r*k]
}
// Project the approved artwork once in object coordinates, independent of camera.
// Keep the eyes together on a single facial UV island.
function headColor(x,y,z,a){
 let A=abs(a),s=abs(x),hy=318+(y-116)*3.7;
 let hx=215+min(119,75+124*(A-ae)*(1-.05*Math.exp(-sq((A-ae)/.26)))+10*fade(.47,0,A));
 let fore=ink(heads,hx,y<116?318+(y-116)*3.25:hy);
 const sy=y<116?318+(y-116)*(2.1+1.02*max(0,cos(A))):hy;
 const sx=1136-144*(A-ae)*(1-.061*Math.exp(-sq((A-ae)/.27)));
 let cheek=ink(heads,max(937,sx),sy);
 // Use a common scale for the cheek and occipital feathers. Project the oblique
 // painting onto the curved temples so the feather flow continues around the skull.
 const neckT=fade(128,168,y);
 const backAngle=PI-A;
 const featherX=sin(backAngle*.96)*(265-147*fade(120,164,y));
 const featherY=max(355,495+(y-116)*7.15+8*sin(5*A+.074*y));
 let nape=ink(rear,512+featherX,featherY);
 // Carry the cheek painting into the back with a narrow, feather-aligned transition.
 const sideFeathers=ink(heads,1465+32*neckT+(A-1.57)*(126-43*neckT),335+(y-116)*(y<116?2.45:3.47));
 const sideFade=fade(1.95,2.41,A+.07*sin(8*A+.115*y)+.03*sin(14*A-.23*y));
 if(sideFeathers[3]>245)nape=combine(sideFeathers,nape,sideFade);
 // Match the softer paint contrast of the facial planes.
 const avg=.3*nape[0]+.5*nape[1]+.2*nape[2];
 for(let k=0;k<3;k++)nape[k]+=(145-avg)*.115;
 if(y>126){
    let h=ink(heads,1043+cos(A)*70,444+2.99*(y-158));
    let g=fade(129,154,y);
    if(fore[3]<244)fore=h;
    if(cheek[3]<244)cheek=h;
    cheek=combine(cheek,h,g)
 }
 if(y<111&&A>1.17)cheek=combine(cheek,ink(heads,1075-(A-1.17)*127,300+1.35*(y-95)),fade(111,95,y)*fade(1.17,1.75,A));
 let c=combine(fore,cheek,fade(.42,.95,A));
 // Keep only one painted mouth line, carried by the bill mesh.
 if(y>122&&y<140&&A<.76){
    const mask=fade(.76,.38,A)*fade(122,127,y)*fade(140,134,y);
    c=combine(c,ink(heads,1090+60*sin(A),366+3.1*(y-129)),mask)
 }
 if(y>118){
   let warp=fade(.49,0,A)*fade(116,131,y)*fade(166,135,y);
   let neck=ink(heads,215+sin(A)*min(105,92+(y-154)*.3),419+(y-139)*2.42);
   let h=fade(124,147,y)*fade(1.25,.25,A);
   c=combine(c,neck,max(h,warp))
 }
 let w=fade(1.53,2.03,A+.067*sin(.15*y)+.026*sin(.36*y));
 if(cheek[3]<170&&A>1.3)w=1;
 if(nape[3]<248)nape=combine(ink(heads,1518+32*sin(A),max(290,hy)),nape,fade(180,248,nape[3]));
 c=combine(c,nape,w);
 return c
}
function plumage(a,t){
 let [x,y,z]=surface(a,t),ax=abs(x),A=abs(a);
 if(y<168)return headColor(x,y,z,a);
 const Y=min(439,y);
 let sy=Y,sz=z;
 // Stay inside the silhouette even at grazing incidence.
 let s=ink(side,300+sz,sy);
 if(s[3]<240){
  const dst=Y<235&&z>65?120:-10;
  for(let f=1;f<=22&&s[3]<240;f++)s=ink(side,300+mix(sz,dst,f*.013),mix(sy,Y<235&&z>65?195:326,f*.017))
 }
 let frontX=304+ax-4*fade(283,370,y),rearX=308+ax-5*fade(225,320,y);
 let fc=ink(front,frontX,Y),bc=ink(back,rearX,Y);
 const ridge=sin(.18*y+.37*ax)+.42*sin(.52*y+.4*ax)+.22*cos(.89*y-.08*z);
 let w=fade(.91,.42,atan2(ax,max(.0001,z-117*(1-fade(226,298,t))))+.048*ridge);
 if(t<261)w=fade(1.14,.55,A);else if(t<301)w=mix(fade(1.14,.55,A),w,fade(261,301,t));if(t>252&&y<247)w=0;
 let wr=fade(.88,.52,atan2(ax,max(.0001,-z))+.041*ridge);
 if(y<242&&z>67)wr=fade(1.99,2.49,A)*fade(210,193,y);
 if(y<224&&t>261)wr=max(wr,fade(224,211,y)*fade(270,305,t)); if(fc[3]<192)w=0;if(bc[3]<192)wr=0;
 
 if(y<237&&z>70&&A>1.75&&t<246)s=combine(s,ink(rear,512+sin(A)*105,1000+(y-201)*6),fade(1.75,2.35,A)*fade(239,220,y));
 
 if(y>355){
  let g=fade(360,408,y),ang=atan2(ax,z+20);
  let dy=min(432,y-.12*(y-330));
  let f=ink(front,301+ax*.89,dy),b=ink(back,304+ax*.87,dy);
  let flank=ink(side,300+z*.92,min(dy,408)-fade(0,132,z)*14);
  let pigment=combine(combine(f,flank,fade(.44,1.05,ang)),b,fade(2.07,2.6,ang));
  if(pigment[3]>205){
   s=combine(s,pigment,g);w*=1-g;wr*=1-g
  }
 }
 if(y<246&&t>276&&A>2.42){
  let col=ink(back,305+ax*.89,max(224,y+13));
  if(col[3]>180) s=combine(s,col,fade(2.42,3,A)*fade(246,219,y))
 }
 let col=combine(combine(s,fc,w),bc,wr);
 
 if(y<288&&t>251&&z>-15){
    let painting=ink(front,304+ax*.94,y+6);
    if(painting[3]>233)col=combine(col,painting,fade(251,276,t)*fade(288,238,y)*fade(-15,37,z)*fade(27,54,ax))
 }
 if(t<230)col=combine(headColor(x,y,z,a),col,fade(180,228,y));
 return col
}
// Restore brush contrast in the material after UV sampling, before rasterisation.
function brush(img){
 const {w,h,pixels:b}=img;
 const a=Buffer.from(b);
 for(let y=4;y<h-4;y++)for(let x=6;x<w-6;x++){
 let i=(y*w+x)*4;
 for(let j=i;j<i+3;j++){
  const low=(a[j-20]+a[j+20]+a[j-12*w]+a[j+12*w])*.25;
  b[j]=min(255,max(0,a[j]+.44*max(-47,min(47,a[j]-low))));
 }
 }
 return img
}
const tex=brush(paint(1536,1110,(u,v)=>plumage(u*PI,73+397*v)));

require('./quills.cjs')(tex);
const coat=mat('Hand painted mantle, throat and face',tex);
group('Nape, chest, shoulder and rump',coat);
for(let sign of [1,-1])grid(134,213,(u,v)=>{
 let a=u*PI,t=73+397*v,[x,y,z]=surface(a,t);
 return [sign*x,y,z,u,v]
});


// Dorsal ridge, commissure and lower bill based on the profile painting.
const billRows=[[154,21,113,130,137],[162,18,114,130.7,137],[170,14,116,131,137.4],[177,11.4,119,131,136.5],[186,8.7,124,131.6,136.1],[194,5,128,132,136],[199,.2,133,134,134.5]];
function beak(z,a){
 const [w,t,l,b]=curve(billRows,z),c=cos(a);
 return [sin(a)*w*(1+.053*fade(162,187,z)),l+abs(c)*(c>0?t-l:b-l)+2.3*((z-154)/45)**2.4-1.48*fade(172,199,z),154+(z-154)*.865-6*fade(165,154,z)]
}
const horn=paint(360,288,(u,v)=>{
 let a=PI*v,z=154+45*u,[x,y]=beak(z,a);
 let [w,t,l,b]=curve(billRows,z),h=cos(a);
 let sy=h>0?mix(366,317+max(0,u-.25)*78,h):mix(372,392,-h);
 let col=ink(heads,1186+u*151,min(sy,381));
 let center=ink(heads,215+3.1*x,321+u*68+8*(1-h));
 let depth=clamp(1.02-.14*fade(.33,.51,v)-.14*fade(.5,1,v));
 let vCol=combine(col,center,.43*fade(.6,.12,v));
 const n=hypot((z-174.3)/4.46,(a-.9)/.24);
 const line=fade(.058,.007,abs(.5-v));
 let g=(depth+.094+.045*cos(a))*(1-.5*line)*(.96+.17*Math.exp(-sq((n-1.25)*3))-.49*fade(1,.51,n));
 let cheek=ink(heads,1160+u*84,318+(y-116)*3.37);
 let join=fade(.34,.08,u)*(.9-.44*line);
 return [0,1,2].map(k=>mix(mix([222,164,120][k],vCol[k],.61)*g*(.978+jitter()*.046),cheek[k],join))
});
group('Bill',mat('Warm horn',horn));
for(let side of [-1,1])grid(54,48,(u,v)=>beak(154+45*u,side*v*PI));
require('./crown.cjs')({group,grid,mat,paint});
require('./plumes.cjs')({group,grid,ink,paint,mat,curve,fade,jitter,rand,side,front,back,heads,rear,loft,surface,tex});
// Lift the saddle after painting so all overlapping vanes keep their UVs.
// The broad falloff leaves the throat, head and rump undisturbed.
for(const part of parts)for(const v of part.V){
 const [x,y,z]=v;
 if(y<168||y>310||z< -32||z>119)continue;
 const ridge=Math.exp(-sq((z-74)/43)-sq(x/65));
 v[1]-=19.5*ridge*fade(168,222,y)*fade(310,233,y)*fade(119,96,z);
 v[2]-=4.2*ridge*fade(168,208,y)*fade(250,211,y)*fade(119,96,z);
}
require('./coat.cjs')({parts,group,grid,mat,materials,paint});
module.exports={curve,parts,materials,surface,grid,group,mat,ink,paint};






