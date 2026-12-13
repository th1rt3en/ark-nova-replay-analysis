const fs=require('fs'),{parts,materials}=require('v8').deserialize(fs.readFileSync('geometry.bin'))
const p=parts.find(p=>p.name==='Trailing pairs'),m=materials[p.id].img
const ids=process.argv.includes('pilot')?[29,41]:[5,9,13,16,25,29,31,33,36,39,41,44,47]
const cards=[]
for(let side of [0,1])for(let n of ids){
 const id=n+side*49,regions=n<9?'shoulder':n<24?'back':n<27?'belly':n<34?'flank':'rump'
 const lines=[]
 for(let j=0;j<=11;j++){
   const t=j/11,a=p.V[id*72+j*6],b=p.V[id*72+j*6+5]
   const x=(a[0]+b[0])/2,z=(a[2]+b[2])/2+12,r=Math.hypot(x,z);
   // A second lock comes from slightly beside the fixed guide, arcing clear of the dense plumage.
   const h=-1+Math.sin(Math.PI*t)*5+t*4;
   const shift=(side?-1:1)*(6+3*Math.sin(n));
   const span=.78+.12*Math.sin(n*8)
   lines.push([x+(h*x+shift*z)/r,a[1]+4-7*(1-t)+t*(6+4*Math.sin(n)),z-12+(h*z-shift*x)/r,(b[0]-a[0])*.5*span,(b[2]-a[2])*.5*span].map(x=>+x.toFixed(2)))
 }
 cards.push({id,region:regions,lines})
}
fs.writeFileSync('cards.json',JSON.stringify(cards))
const {blank,save}=require('./png.cjs'),atlas=blank(32*cards.length,112)
cards.forEach(({id},i)=>{
 const other=(id+2)%49+49*(id>=49?0:1)
 for(let y=0;y<112;y++)for(let x=0;x<32;x++){
   const t=y/111,k=x/15.5-1,q=k+.094*Math.sin(t*5+id),v=q*17+t*4+id;
   const line=Math.sin(v)+.55*Math.cos(2.84*v+t)
   const f=Math.max(0,Math.min(1,(t-.09)*4.5,(.97-.31*Math.abs(q)+.066*line-t)*18,(.92-.59*t*t+.052*line-Math.abs(q))*7))
   const idx=((Math.floor(other/16)*192+Math.round(11+163*t))*m.w+other%16*60+Math.round(30-k*21))*4;
   const off=(y*atlas.w+i*32+x)*4;
   for(let c=0;c<3;c++)atlas.pixels[off+c]=Math.min(255,m.pixels[idx+c]*(.93+.055*line-.16*k*k))
   atlas.pixels[off+3]=Math.round(218*f)
 }
})
save(atlas,'locks.png')


