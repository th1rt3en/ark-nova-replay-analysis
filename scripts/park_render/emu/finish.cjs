// Taper both sides of each lock into fine, slightly divergent tips.
module.exports=({parts,materials})=>{
 const {sin,cos,abs,min,max}=Math,p=parts.find(p=>p.name==='Trailing pairs'),m=materials[p.id].img
 for(let i=0;i<p.V.length/72;i++){
  const ox=i%16*60,oy=Math.floor(i/16)*192
  for(let y=0;y<192;y++)for(let x=0;x<60;x++){
   const h=((oy+y)*m.w+ox+x)*4,t=y/191,q=x/29.5-1
   const strands=sin(42*q+i*.75+3*t)+.64*cos(83*q+2*t+i)
   const f=.99-.32*abs(q)+.06*strands
   if(t>f||abs(q)>.91-.8*t**1.45+.048*strands)m.pixels[h+3]=0
   for(let c=0;c<3;c++)m.pixels[h+c]*=min(1,.87+.13*sin(t*3.14)+.04*strands)
  }
  for(let j=0;j<72;j++){
   const v=p.V[i*72+j],t=Math.floor(j/6)/11;
   v[1]+=t*t*(p.V[i*72][1]<290?11+11*sin(i*7):5*sin(i*7)); if(p.V[i*72][1]<290){const f=1-.065*(1-t)**2;v[0]*=f;v[2]*=f}
  }
 }
}

