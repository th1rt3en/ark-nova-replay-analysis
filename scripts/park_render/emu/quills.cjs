// Curved dry-brush strokes on the half-skull UV island, symmetric at the bill and nape.
module.exports=function quills({w,h,pixels:b}){
 const {sin,cos,hypot,min,max,floor,PI}=Math
 let seed=339;const rnd=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296),j=()=>rnd()*2-1;
 const ramp=x=>min(1,max(0,x)),mask=new Float32Array(w*440)
 const orig=Buffer.from(b)
 for(let y=20;y<420;y++)for(let x=0;x<w;x++){
  const a=x*PI/w,t=73+y*397/h;
  const m=ramp((hypot((a-.711)/.38,(t-116)/14)-.98)*2.8)*ramp((t-89)/10)*ramp((219-t)/32)
   *(t>117&&t<141?ramp((a-.39)/.33):1)
  mask[y*w+x]=m
  // Regroup the broad scallops on the nape into quieter underpainting.
  if(a<1.38)continue
  const k=m*ramp((a-1.38)/.8)*.76
  for(let c=0;c<3;c++){
   const off=4*(y*w+x)+c;let avg=0
   for(let dx of [-38,-19,0,19,38])for(let dy of [-9,0,9])avg+=orig[off+4*(dy*w+(x+dx>=w?w-1-x:dx))]
   b[off]=Math.round(orig[off]*(1-k)+k*avg/15)
  }
 }
 const ground=Buffer.from(b);
 // Work from low to high so shorter upper featherlets overlap the lower row.
 for(let i=0;i<4100;i++){
   const x0=rnd()*w,y0=395-i*.092+8*j(),a=x0*PI/w,t=73+y0*397/h;
   const nape=ramp((a-1.6)/1.2),throat=ramp((t-127)/30),brow=ramp((116-t)/9)
   const sweep=(1-throat)*sin(a)*(.95-.38*nape)+.17*throat*sin(a)-.17*nape+.13*j()
   let L=(.58+.79*rnd())*(17+14*nape+14*throat),dx=L*3.55*sweep,dy=L*(.98-.7*sin(a)*(1-throat)-.71*brow*sin(a)),curve=9*j();
   const tone=j()*14,spread=2.5+rnd()*6;
   for(let k=-2;k<=2;k++){
     const off=k*spread*.5,light=tone+[-30,23,44,-12,14][2+k]+j()*12;
     const length=.77+.23*rnd(),width=.66+1.55*rnd()
     for(let q=0;q<length;q+=.83/max(1,hypot(dx,dy))){
       const shape=sin(q/length*PI),x=x0+dx*q+curve*shape+(off*2.7)*(1-q*.55),y=y0+dy*q-off*sweep+.12*curve*shape;
       const X=floor(x),Y=floor(y);if(Y<0||Y>=419||X<0||X>=w-1)continue
       const alpha=shape**.6*mask[Y*w+X]*(.5+.43*rnd())
       for(let r=-1;r<=1;r++)for(let s=-1;s<=1;s++){
         const f=ramp(width*shape+.46-hypot(X+r-x,Y+s-y))*alpha;
         if(f<=0||X+r<0)continue;
         for(let c=0;c<3;c++){
           const idx=((Y+s)*w+X+r)*4+c;
           b[idx]=min(255,max(0,Math.round(b[idx]+(ground[idx]*.63+b[idx]*.37+light*.69-b[idx])*f)))
         }
       }
     }
   }
 }
}

