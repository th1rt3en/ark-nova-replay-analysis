// Independent locks over the structural down. Work in horizontal sections of the painted loft.
module.exports=({parts,group,grid,mat,materials,paint})=>{
 const {sin,cos,PI,abs,round,min,max,hypot,floor}=Math;
 let seed=21798;const R=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296),J=()=>2*R()-1;
 const fade=(a,b,x)=>{const u=max(0,min(1,(x-a)/(b-a)));return u*u*(3-2*u)}
 // Narrow the load-bearing chest, lift the high hip, flatten the belly. Keep thighs attached.
 for(const part of parts)for(const v of part.V){
 const [x,y,z]=v,body=fade(203,277,y)*fade(451,408,y),hip=fade(38,-100,z);
 v[0]*=1-body*(.117-.053*hip);
 v[1]+=hip*(9*fade(365,415,y)-13*fade(298,207,y))*fade(457,414,y);
 v[2]+=body*(6*fade(110,162,z)-8*hip);
 if(part.name==='Mantle fringe'&&y>397)v[1]-=fade(397,450,y)*6
 }
 const rad=new Float32Array(500*181)
 for(const [x,y,z] of parts[0].V){
 if(y<190)continue
 const a=round(Math.atan2(abs(x),z+12)*180/PI),r=hypot(x,z+12)
 for(let i=-3;i<=3;i++)for(let j=-2;j<=2;j++){
 const k=(round(y)+i)*181+max(0,min(180,a+j));rad[k]=max(rad[k],r)
 }}
 function dist(a,y){
 let h=0,n=0;const k=round(y)*181+round(Math.acos(cos(a))*180/PI)
 for(let i=-5;i<=5;i+=2)for(let j=-2;j<=2;j++){let v=rad[k+i*181+j];if(v){h+=v;n++}}
 return h/(n||1)
 }
 const blade=materials.find(m=>m.name==='Painted vanes').img
 const W=60,H=192,cols=16;
 let locks=[]
 for(let side of [-1,1]){
 // Root angle, height, drop, half-width, sweep, lift, value. Fanned groups diverge towards their tips.
 for(let [deg,y,len,w,sweep,lift,shade] of [
 [25,281,85,11,11,5,.82],[45,244,99,15,17,8,1],[59,262,116,14,20,11,.99],[71,259,92,12,23,9,1.04],
 [86,242,94,15,23,11,1.08],[101,243,102,14,27,10,1.12],[119,226,91,16,22,10,1.09],[137,228,104,15,19,10,1.1],
 [154,236,96,12,14,9,1],[166,243,110,13,8,10,1.02],
 [43,317,77,12,12,7,.82],[62,313,94,13,12,11,.85],[77,314,101,15,12,13,.83],
 [95,310,104,14,9,12,.87],[110,312,110,13,15,14,.91],[125,307,125,14,14,17,.91],
 [141,300,126,14,12,17,.87],[151,309,123,12,11,19,.84],[165,299,126,15,8,16,.91],[176,302,118,12,3,14,.9]]){
 const count=deg>110?3:2
 for(let b=0;b<count;b++){
 const a=(deg+J()*2+5*b)*PI/180*side, start=y+8*J()+b*7,L=len+15*J()-b*4;
 const end=start+L,delta=(sweep+4*J())*PI/180*side;
 const base=dist(a,start),mid=dist(a+delta*.78,start+L*.52),last=dist(a+delta,min(395,end))
 const width=w*(1+.17*J())*(b?.66:1),out=lift+4*J()-b*2;
 const slot=[0,1,2,3,4,7,9,10,11,13][floor(R()*10)];
 const val=shade*(.89+J()*.1-.035*b),bend=J()*3;
 function point(k,t){
 const p=a+delta*t*(1.75-.75*t),s=sin(p),c=cos(p),y=start+L*t;
 const r=(1-t)**2*(base-16)+2*t*(1-t)*(mid*2-.5*(base+last)+out)+t*t*(last+out-9)-3*k*k;
 const u=k*width+bend*t*t;
 return [s*r+c*u,y+2*k,c*r-s*u-12]
 }
 locks.push({point,slot,val,seed:R()*30})
 }}}
 const rows=Math.ceil(locks.length/cols)
 const atlas=paint(W*cols,H*rows,(u,v)=>{
 const x=round(u*(W*cols-1)),y=round(v*(H*rows-1)),i=floor(y/H)*cols+floor(x/W),l=locks[i];
 if(!l)return [0,0,0,0]
 const t=y%H/(H-1),k=2*(x%W)/(W-1)-1;
 const q=k+.085*sin(t*5+l.seed)+.045*sin(t*9+l.seed*2);
 const strand=q*29+l.seed+2.6*t*t,lines=sin(strand)+.64*sin(strand*2.7)+.4*sin(strand*4.5);
 const tail=1-.42*abs(q)+.054*lines+.053*sin(q*9+l.seed);
 const span=.86-.6*t*t+.055*lines;
 const K=min(.83,max(-.83,q*.72)),T=.09+.78*t;
 let idx=4*((floor(l.slot/8)*256+round(255*T))*blade.w+l.slot%8*104+round((1+K)*51.5));
 const f=l.val*(.91+.14*sin(t*PI)-.25*k*k+.058*lines+.07*sin(8*q+l.seed));
 const b=blade.pixels;return [b[idx]*f,b[idx+1]*f,b[idx+2]*f,t<tail&&abs(q)<span&&t<.994&&abs(k)<.99?255:0]
 })
 group('Trailing pairs',mat('Loose split plumes',atlas,.5))
 locks.forEach((l,i)=>grid(5,11,(u,t)=>[...l.point(2*u-1,t),(i%cols*W+u*(W-1))/(atlas.w-1),(floor(i/cols)*H+t*(H-1))/(atlas.h-1)]))
}

