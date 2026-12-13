module.exports=({group,grid,ink,paint,mat,curve,fade,jitter,rand,side,front,back,heads,rear,loft,surface,tex})=>{
const {PI,abs,sin,cos,min,max,hypot,sqrt,floor,atan2,round}=Math,tau=PI*2, mix=(a,b,t)=>a+(b-a)*t;
// Each vane follows a traced line in the original paintings. The shaft,
// inner vane and outer barbs stay on the same curved surface for every view.
const paths=[
 [side,313,271,267,304,245,388,13],
 [side,380,284,331,303,294,385,12],
 [side,223,295,187,317,185,399,11],
 [side,287,278,254,299,217,350,10],
 [side,199,314,145,355,150,425,10],
 [side,249,250,195,264,151,341,10],
 [side,320,229,258,229,203,285,10],
 [back,312,246,341,280,365,364,11],
 [back,305,219,287,237,254,306,10],
 [back,288,287,251,329,264,407,12],
 [back,303,288,313,344,303,412,11],
 [front,362,288,399,325,383,397,12],
 [front,350,267,377,296,373,367,11],
 [front,239,307,216,343,213,401,11],
 [front,257,334,280,371,275,420,9],
 [side,278,396,251,422,262,464,10],
 [rear,529,377,594,429,609,556,33],
 [rear,468,367,405,429,379,520,32],
 [rear,565,799,605,870,631,974,28],
 [heads,1030,355,944,374,904,433,16],
 [heads,1068,498,1096,550,1101,601,16],
 [front,293,206,285,236,279,280,6],
 [front,307,250,326,279,321,323,6],
 [front,297,267,300,299,293,339,6]
];
const W=104,H=256;
const blades=paint(W*8,H*3,(u,v)=>{
 const ax=u*(W*8-1),ay=v*(H*3-1),slot=floor(ax/W)+8*floor(ay/H);
 const [im,X,Y,B,C,Z,T,r]=paths[slot];
 let k=(ax%W)/(W-1)*2-1,t=(ay%H)/(H-1),d=t*t,inv=1-t;
 let dx=mix(B-X,Z-B,t),dy=mix(C-Y,T-C,t),l=hypot(dx,dy),off=k*r;
 let x=inv*inv*X+2*t*inv*B+d*Z+off*dy/l,y=inv*inv*Y+2*t*inv*C+d*T-off*dx/l;
 let c=ink(im,x,y);
 if(c[3]<170)c=ink(im,x-off*dy/l,y+off*dx/l);
 let q=t-abs(k)*(.165+.04*t)+.014*sin(k*7+slot*51),f=1.1*(1-t**2.95)**.76*(.55+.45*fade(.01,.38,t));
 let barbs=sin(q*146+slot*31)+.75*sin(q*281+slot*4)+.47*sin(q*467)+.32*jitter();
 let edge=f-abs(k)+barbs*(.047+.056*t);
 let shine=1-.124*k*k+.029*barbs;
 let alpha=(edge>0&&t>.01&&t<.994&&abs(k)<.98)?c[3]:0;
 return [c[0]*shine,c[1]*shine,c[2]*shine,alpha]
});
let id=mat('Painted vanes',blades,.48);
function vane(slot,fn,segments=7){
 grid(4,segments,(u,v)=>{
 let k=u*2-1,[x,y,z,light=1]=fn(k,v);
 return [x,y,z,(slot%8*W+u*(W-1))/(W*8-1),(floor(slot/8)*H+v*(H-1))/(H*3-1),light]
 })
}
// Recover radial intersections with the actual loft in horizontal slices.
let field=new Float32Array(181*470);
for(let i=0;i<500;i++)for(let j=0;j<=360;j++){
 const [x,y,z]=surface(PI*j/360,240+229*i/499);
 let a=round(atan2(x,z)*180/PI);
 const r=hypot(x,z);
 for(let s=-1;s<=1;s++)for(let l=-1;l<=1;l++){
 let idx=round(y+s)*181+min(180,max(0,a+l));if(r>field[idx]){field[idx]=r}
 }
}
function radius(a,y){
 let ia=round(Math.acos(cos(a))*180/PI);
 return field[181*round(y)+ia]
}

let block=0,plate;const plateId=()=>id+1;
const bw=46,bh=106,count=21;
function deck(name){
 block=0;
 let w=bw*count,h=bh*count;plate={w,h,pixels:Buffer.alloc(4*w*h)};
 group(name,mat(name,plate,.48))
}
deck('Mantle fringe');
function strand(slot,fn,grade){
 let xs=block%count*bw,ys=floor(block/count)*bh;
 if(++block>count*count)throw Error('atlas size');
 for(let i=0;i<bh;i++)for(let j=0;j<bw;j++){
  const t=i/(bh-1),k=2*j/(bw-1)-1;
  let [x,y,z,light=1]=fn(k,t);
  let sample=ink(blades,(slot%8)*W+j/(bw-1)*(W-1),floor(slot/8)*H+t*(H-1));
  const color=grade(x,y,z,t,k);
  let w=slot===16||slot===17||slot===18?0:fade(.59,1,t)*.68;
  let off=4*((ys+i)*plate.w+xs+j);
  for(let m=0;m<3;m++)plate.pixels[off+m]=min(255,mix(color[m]*(1-.074*k*k),sample[m]*light,w));
  plate.pixels[off+3]=sample[3]
 }
 grid(4,8,(u,v)=>{
 let [x,y,z]=fn(2*u-1,v);
 return [x,y,z,(xs+u*(bw-1))/(plate.w-1),(ys+v*(bh-1))/(plate.h-1)]
 })
}
function pigment(x,y,z,t,k){
 let angle=Math.acos(cos(atan2(x,z))),sy=Math.min(426,y-.17*Math.max(0,y-355)),s=ink(side,300+z*.91,sy);
 let f=ink(front,300+Math.abs(x)*.92,sy),b=ink(back,303+Math.abs(x)*.84,sy);
 let r=fade(.42,.91,angle),q=fade(2.16,2.61,angle);
 if(s[3]<175)s=ink(side,300+z*.78,sy*.95);
 if(f[3]<175)f=ink(front,300+Math.abs(x)*.68,sy);
 if(b[3]<175)b=ink(back,303+Math.abs(x)*.68,sy);
 return [0,1,2].map(j=>mix(mix(f[j],s[j],r),b[j],q))
}
for(let [n,y,l,w,s] of [[37,248,53,10,9],[42,284,54,10,12],[44,309,62,11,10],[43,343,66,12,8],[44,363,69,14,6],[38,381,67,15,4]]){
 for(let j=0;j<n;j++){
 let a=(j+.32*jitter())/n*tau,c=cos(a);rand();
 if(c>.52&&y<310||c>.83&&y<345||y<310&&c<-.8)continue;
 let dy=y+10*jitter(),len=l*(1+.165*jitter()),da=sin(a)*(.18+.21*rand())*(.21+.79*fade(417,265,y));
 let slot=y<260?5+(j%2):y>350?[2,9,10,10,13,14][floor(rand()*6)]:[0,1,2,7,11,12][j%6];
 let r0=radius(a,dy),r1=radius(a+da*.6,dy+.6*len),r2=radius(a+da,min(424,dy+len));
 if(!r0||!r1)continue;
 let tip=y<335?r2+s+5*jitter():r1-5+8*jitter();if(c<-.7&&y<355)tip+=6;
 let width=w*(1+.18*jitter())*(y>=343?1.07:1);
 let bottom=dy+len;
 if(y>=343){
  bottom=min(445,y+l-3+5*jitter()-(.5+.5*c)**2*25-1.6*cos(5*a)-1.4*cos(3*a));
  if(y==381)tip=r1-1;
 }
 let gain=.94+.09*jitter()-.165*fade(310,396,y);
 for(let under=0;under<=(y===381?1:0);under++)strand(slot,(k,v)=>{
  let w=1-v,p=a+da*(1-w*w)+under*.081;
  k*=1-under*.19;
  let r=(r0-18)*w*w+2*v*w*(r1-8)+v*v*tip-4*k*k-under*3;
  let xx=sin(p)*r+cos(p)*k*width,zz=cos(p)*r-sin(p)*k*width;
  const tuck=fade(360,382,y)*v*v;
  return [xx*(1-.009*tuck),mix(dy,bottom-under*(3+2*sin(13*a)),v)+2.5*k*k-1*tuck*k*k,zz-2*tuck,gain*(1-.09*under)]
 },pigment)
 }
}
// Layered, rear-swept feathers radiate from the saddle. The tip lifts
// from the back and curves toward the outer flank in three dimensions.
for(let sign of [-1,1])for(let [n,start,dt,arc] of [[10,254,64,.28],[14,273,72,.41],[14,288,78,.59],[15,312,70,.67]]){
 for(let i=0;i<n;i++){
 let spread=(i+rand()*.65)/n,b=spread*.26+.01,j=start+10*jitter(),L=dt+16*jitter(),width=.068+.034*rand(),bulge=2+rand()*5,amt=arc*(.34+.42*rand()),gain=.94+.15*jitter(),slot=[5,6,6,6][floor(rand()*4)];
 let ca=(p,v)=>PI-Math.max(.002,b+amt*v+p*width);
 let tt=(p,v)=>j+L*v-p*4;
 strand(slot,(k,v)=>{
 let a=ca(k,v),t=tt(k,v),[x,y,z]=surface(a,t);
 let lift=-19*(1-v)+v*bulge+1.6*sin(PI*v)-3*k*k;
 return [sign*(x+sin(a)*lift),y+cos(a)*lift,z-.4*lift,gain]
 },(x,y,z,v,k)=>ink(tex,ca(k,v)/PI*(tex.w-1),(tt(k,v)-73)/397*(tex.h-1)))
 }
}
group('Thighs',id);
for(let sign of [1,-1]){
 for(let i=0;i<20;i++){
 let a=tau*i/20,dy=454+rand()*11;
 vane(15,(k,t)=>{
 let r=30-19*t+2*sin(PI*t),p=a+k*.41;
 return [sign*(35-7*t)+sin(p)*r,396+t*(dy-396),-20-t*13+cos(p)*r*1.25,.84+.16*cos(p)+.12*sin(a)]
 })
 }
}
group('Swept cheek feathers',plateId());
for(let sign of [1,-1])for(let i=0;i<25;i++){
 let a0=1.14+rand()*.69,d=.34+.24*rand(),base=99+36*rand(),l=9+rand()*11,off=1.18+rand()*1.75;

 const ray=(k,t)=>[a0+d*t,base+l*t+2.55*k-1.45*sin(PI*t)];
 strand(16,(k,t)=>{
  let [a,y]=ray(k,t),[x,yy,z]=surface(a,y);
  let out=-9*(1-t)+off*t-2.8*k*k;
  return [sign*(x+sin(a)*out),yy,z+cos(a)*out,.96]
 },(x,y,z,t,k)=>{
 let [a,yy]=ray(k,t);
 return ink(tex,a/PI*(tex.w-1),(yy-73)/397*(tex.h-1))
 })
}
group('Nape and cheek wisps',id);
for(let [t,l,n,w] of [[96,19,32,5],[108,23,37,5],[122,21,34,4],[137,17,28,4],[166,26,22,4],[191,30,26,5],[215,32,29,6],[246,41,34,7],[274,39,40,7]]){
 for(let j=0;j<n;j++){
 let a=tau*(j+jitter()*.33)/n,c=cos(a);
 if(t<150||t>228||t>=166&&cos(a)>.42||t<135&&c>.09||t<150&&c>.61||t>=166&&t<215&&c<-.91||t>=215&&c<.31)continue;
 let dt=t+4*jitter(),L=l*(1+.23*jitter()),da=sin(a)*(.16+.09*jitter()),tip=2.2+rand()*3.5;
 let slot=t<137?[16,16,17][j%3]:t<205?[18,20][j%2]:t<245?21:t<270?22:23;
 let fact=.91+.06*jitter();
 vane(slot,(k,v)=>{
  let p=a+da*v+k*w/curve(loft,dt)[0],[x,y,z]=surface(p,dt+L*v);
  let r=-11+v*(11+tip*.87)-k*k;
  return [x+sin(p)*r,y,z+cos(p)*r,fact]
 },5)
 }
}
// Staggered feather rows following the skull, nape and throat in object space.
// Use the original local colour at each root so the ash grey stays continuous.
deck('Nape and throat coverts');
for(const [row,num,len,width] of [[98,32,14,4],[108,36,16,4.2],[119,37,17,4.5],[130,32,18,4.3],[142,26,19,4.3],[156,23,21,4.4],[171,24,24,4.4],[188,23,25,4.7],[202,24,23,4.6]]){
 for(let i=0;i<num;i++){
   let a=tau*(i+.33*jitter()+row*.061)/num;
   const side=sin(a),c=cos(a);
   if(row<130&&c>.28||row<142&&c>.44||row>185&&c<-.25)continue;
   const start=row+3.4*jitter(),L=len*(1+.19*jitter()),w=.52*width*(1+.21*jitter());
   const sweep=(row<142?.48:.12)*side+.17*jitter(),rise=2.1+rand()*3.4;
   const bend=.046*jitter(),shade=.97+.125*jitter(),slot=row<144?(rand()<.5?16:17):18;
   function ray(k,t){
    const y=start+t*L+k*w*sweep*1.35;
    return [a+sweep*t+bend*sin(t*PI)-w*k/curve(loft,y)[0],y]
   }
   strand(slot,(k,t)=>{
    let [p,h]=ray(k,t),[x,y,z]=surface(p,h);
    const r=-2.3+rise*t+1.4*sin(t*PI*.72)-1.5*k*k;
    return [x+sin(p)*r,y,z+cos(p)*r,shade]
   },(x,y,z,t,k)=>{
    let [p,h]=ray(k,t);
    const col=ink(tex,min(tex.w-2,Math.acos(cos(p))/PI*(tex.w-1)),(h-73)/397*(tex.h-1));
    const q=shade*(.98+.105*sin(t*PI)-.26*k*k+.15*Math.exp(-k*k*28)-.06*k);
    return col.map(v=>v*q)
   })
 }
}


}
