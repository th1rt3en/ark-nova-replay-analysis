// A rigid chased circlet. All dimensions are local to the same level axis.
// h is distance above the lower lip. Positive pitch raises the front.
module.exports=({group,grid,mat,paint})=>{
 const {sin,cos,PI,abs,max,min,pow,sqrt,exp,round}=Math,T=2*PI;
 const pitch=0,cp=cos(pitch),sp=sin(pitch),count=10,step=T/count;
 const metals=mat('Antique gold',paint(256,128,(u,v)=>{
   const n=.96+.024*sin(u*1441+cos(45*v))+.027*cos(682*v+u*77)+.013*sin(433*v-247*u);
   return [255*n,255*n,255*n,255]
 }));
 function P(a,r,h,lateral=0){
  const z=r*cos(a)-lateral*sin(a);
  return [r*sin(a)+lateral*cos(a),95.4-h*cp-z*sp,116+z*cp-h*sp]
 }
 function gold(q){return [min(1.09,q*1.14),q*(.52+.25*q),q*(.13+.28*q)]}
 const V=(p,u,v,q)=>[...p,u,v,...gold(q)];
 const radius=h=>31.65+h*.244;
 const peak=()=>28.5;
 function top(a){
   const i=round(a/step),d=min(1,2*abs(a/step-i));
   return 18.3+(peak(i)-18.3)*(1-d)**1.95;
 }
 function rim(label,center,R,weight,shade){
  group(label,metals);
  grid(200,10,(u,v)=>{
   let a=T*u,b=T*v;
   return V(P(a,center(a)+R*cos(b),weight(a)+R*sin(b)),u,v,shade*(.77+.22*sin(b)+.16*cos(b)))
  })
 }
 function bead(a,r,h,w,depth,b,brightness=1){
  grid(w>3?24:14,w>3?16:9,(u,v)=>{
   const x=cos(T*u)*sin(PI*v),z=sin(T*u)*sin(PI*v),y=cos(PI*v);
   const lining=w>3?.84+.16*min(1,max(0,(z+.5)*1.6)):1;
   return V(P(a,r+depth*z,h+b*y,w*x),u,v,brightness*lining*(.73+.26*y+.13*z+.56*exp(-22*((y-.48)**2+(x+.34)**2))))
  })
 }
 group('Scalloped circlet',metals);
 for(let inside of [0,1])grid(300,24,(u,v)=>{
  let a=T*u,h=top(a)*v;
  let q=inside?.43:.6+.047*sin(12*a+sin(2.2*h))+.03*cos(81*a)+.06*sin(.56*h)-.14*exp(-((h-6)**2)/3);
  return V(P(a,radius(h)-1.9*inside,h),u,v,q);
 });
 grid(300,2,(u,v)=>{let a=u*T,h=top(a);return V(P(a,radius(h)-1.9*v,h),u,v,.92)});
 grid(144,3,(u,v)=>V(P(T*u,31.7-5*v,0),u,v,.45));
 rim('Turned lip',()=>32.1,1.35,()=>1.25,1.04);
 rim('Beaded fillet',()=>33.05,.72,()=>5.05,.98);
 rim('Scallop piping',a=>radius(top(a)-.85),1.5,a=>top(a)-.82,1.04);
 group('Crown points',metals);
 for(let i=0;i<count;i++){
  const h=peak(i),r=radius(h),b=3.82;
  grid(16,6,(u,v)=>{
    let y=h-6+v*6,width=2.48+3.01*(1-v)**2;
    return V(P(i*step,radius(y)-.75+cos(T*u)*width*.59,y,sin(T*u)*width),u,v,.67+.18*cos(T*u))
  });
  bead(i*step,r-.53,h,b,b,b)
 }
 group('Lower granulation',metals);
 for(let i=0;i<78;i++)bead(T*i/78,32.65,3.55,.94,.71,.9,1.06);
 group('Chased vines',metals);
 for(let i=0;i<count;i++)for(let side of [-1,1]){
  grid(23,7,(u,v)=>{
   let a=step*i+side*(.29-.192*u+.071*sin(u*T)),h=8.9+6.85*u-1.42*sin(u*T);
   let da=side*(-.192+.071*T*cos(u*T))*35,dh=6.85-1.42*T*cos(u*T),d=Math.hypot(da,dh);
   let r=(1.16+.63*sin(PI*u)),l=r*cos(T*v),m=r*sin(T*v);
   return V(P(a,radius(h)+.78+l,h+m*da/d,-m*dh/d),u,v,.87+.22*sin(T*v)+.08*cos(T*v))
  });
  bead(i*step+side*.098,radius(15.7)+.33,15.7,1.57,1.41,1.57);
 }
 group('Chased curls',metals);
 for(let i=0;i<count;i++)for(let side of [-1,1]){
  grid(34,8,(u,v)=>{
   const a=step*(i+.5),th=1.48+4.9*u,R=4.72-3.63*u,h=11.15+sin(th)*R;
   const w=1.02+.72*sin(PI*u),along=R+w*sin(T*v);
   return V(P(a,radius(h)+.46+w*cos(T*v),11.15+sin(th)*along,side*(3.92+cos(th)*along)),u,v,.88+.19*sin(th)*sin(T*v)+.12*cos(T*v))
  })
 }
 group('Ornamental bosses',metals);
 for(let i=1;i<count;i++)bead(i*step,radius(11)+.24,11.3,2.15,1.55,2.59);
 group('Fleurons',metals);
 for(let i=1;i<count;i++)for(let side of [-1,1]){
  grid(18,9,(u,v)=>{
   const a=step*i+side*(.018+.12*u+.064*sin(PI*u));
   const h=12+7*u+1.6*sin(PI*u),w=.15+1.5*sin(PI*u)**.7;
   return V(P(a,radius(h)+1.08+cos(T*v)*w*.67,h,w*sin(T*v)),u,v,.79+.21*cos(T*v)+.14*sin(T*v))
  });
  bead(step*i+side*.203,radius(14)+.73,14,1.3,1.3,1.3,1.09)
 }
 group('Ruby bezel',metals);
 grid(48,12,(u,v)=>{
   let a=T*u,b=T*v,h=14.92+(7.65+1.25*cos(b))*sin(a);
   return V(P(0,radius(h)+1.2+1.4*sin(b),h,(5.94+1.22*cos(b))*cos(a)),u,v,.75+.17*sin(a)*cos(b)+.14*sin(b))
 });
 group('Garnet',metals);
 grid(36,24,(u,v)=>{
   let x=cos(T*u)*sin(PI*v),y=cos(PI*v),z=sin(T*u)*sin(PI*v);
   let h=14.92+7.05*y,g=exp(-19*((x+.28)**2+(y-.45)**2));
   return [...P(0,radius(h)+1.35+z*3.1,h,x*5.36),u,v,.53+.24*z+.16*y+.21*g,.059+.045*z+.5*g,.046+.022*z+.06*y+.4*g];
 })
}
