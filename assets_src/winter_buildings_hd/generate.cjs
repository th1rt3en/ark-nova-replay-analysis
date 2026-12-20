const sharp=require('sharp'),{Potrace}=require('potrace'),fs=require('fs'),dir='C:/Users/ascri/Desktop/ark-nova-replay-analysis-main/web/enclosures/winter/',meta=JSON.parse(fs.readFileSync(dir+'sprites.json')),keys=Object.keys(meta.sprites);
const out='HD/';fs.mkdirSync(out,{recursive:true});
const trace=async(input,threshold,color,turdSize=2)=>{let t=new Potrace({threshold,turdSize,alphaMax:1,optTolerance:.19});await new Promise((ok,no)=>t.loadImage(input,e=>e?no(e):ok()));return t.getPathTag(color)};
async function build(k){
let m=meta.sprites[k],[w,h]=m.size,[anchorX,anchorY]=m.anchor,file=dir+(k==='pavilion'?m.image:m.image.replace(/\.svg$/,'.webp'));
if(k==='pavilion'){fs.copyFileSync(file,out+m.image);return}
let data=await sharp(file).ensureAlpha().raw().toBuffer(),raw={width:w,height:h,channels:4};
let ax=anchorX,ay=anchorY;let hexes=[],icon=false;
for(let q=-5;q<=5;q++)for(let r=-9;r<=9;r++){
let x=ax+204*q,y=ay+117.8*r;
if((q+r)%2||x<135||x>w-135||y<116||y>h-116||data[(Math.round(y)*w+x)*4+3]<128)continue;
hexes.push([x,y])}
if(hexes.length!==m.cells)throw Error(k+' cells '+JSON.stringify(hexes))
let path=hexes.map(([x,y])=>{let u=135.85,v=117.7;return 'M'+(x-u)+' '+y+'l67.925 -117.7h135.85l67.925 117.7 -67.925 117.7h-135.85Z'}).join('');
// Remove the cuts along internal cell edges.
for(let [x,y] of hexes)for(let [X,Y] of hexes)if(Math.abs(Math.hypot(X-x,Y-y)-235.6)<2&& (X>x||X===x&&Y>y)){
let a=(x+X)/2,b=(y+Y)/2,dx=(X-x)/235.6,dy=(Y-y)/235.6;
path+='M'+[[4,-67.94],[4,67.94],[-4,67.94],[-4,-67.94]].map(([i,j])=>[a+i*dx-j*dy,b+i*dy+j*dx].join(' ')).join('L')+'Z'}
if(keys.indexOf(k)>=keys.indexOf('victory')&&k!=='underwater-tunnel'){
const scores=hexes.map(([x,y])=>{let dark=0;for(let i=-100;i<=100;i++)for(let j=-95;j<=95;j++){let off=4*((Math.round(y)+i)*w+x+j);if(data[off+1]<90&&data[off]<100&&data[off+2]<100&&data[off+3]>128)dark++}return [dark,x,Math.round(y)]}).sort((a,b)=>b[0]-a[0]);
if(k!=='owl'){ax=scores[0][1];ay=scores[0][2]};console.log(k,ax,ay,scores[0][0]);
}
let mask=Buffer.alloc(w*h,255);
for(let y=0;y<h;y++)for(let x=0;x<w;x++){
let i=4*(y*w+x);
if(data[i+3]<128){
 for(let [a,b] of [[1,0],[-1,0],[0,1],[0,-1],[2,0],[-2,0],[0,2],[0,-2],[3,0],[-3,0],[0,3],[0,-3]]){
 let j=i+4*(a+b*w);if(x+a>=0&&x+a<w&&data[j+3]===255){data[i]=data[j];data[i+1]=data[j+1];data[i+2]=data[j+2];break}}
}else if(Math.abs(x-ax)<126&&Math.abs(y-ay)<114&&Math.abs(x-ax)+Math.abs(y-ay)*.577<133){
 mask[i/4]=Math.round(data[i]*.3+data[i+1]*.6+data[i+2]*.1)
}
data[i+3]=255}
let vector=keys.indexOf(k)>=keys.indexOf('victory')&&k!=='underwater-tunnel',simple=vector&&!['arcade','amazon','zoo-school','victory','victory_mw'].includes(k);
let img=sharp(data,{raw}).removeAlpha(),fill='',art='';
if(vector){
let png=await sharp(mask,{raw:{width:w,height:h,channels:1}}).png().toBuffer();
art=await trace(png,k==='arcade'?71:122,'#211d20',k==='victory'?1:3);
if(simple){
let px=[0,1,2].map(i=>{let colors=[];for(let a=-80;a<=80;a+=4)for(let b=-76;b<=76;b+=4){let off=4*((ay+a)*w+ax+b);if(data[off+1]>175)colors.push(data[off+i])}return colors.sort((a,b)=>a-b)[Math.floor(colors.length/2)]});
fill='<path fill="rgb('+px.join(',')+')" d="M'+(ax-132)+' '+ay+'l66 -114h132l66 114 -66 114h-132Z"/>'
}
}
if(k==='kiosk'){
art=`<defs><radialGradient id="frame" cx=".35" cy=".2" r=".92"><stop stop-color="#b5b4b1"/><stop offset="1" stop-color="#686d79"/></radialGradient><radialGradient id="halo"><stop stop-color="#ffbc09" stop-opacity=".85"/><stop offset="1" stop-color="#ff8100" stop-opacity="0"/></radialGradient><radialGradient id="light"><stop stop-color="#fffab4"/><stop offset="1" stop-color="#ffbf35"/></radialGradient></defs><rect width="272" height="236" fill="url(#frame)"/><g fill="#191719"><path d="M54 174H218L215 182H57ZM65 132H72V175H65ZM105 35H162L206 60V175H105ZM162 42V61H195Z" fill-rule="evenodd"/><rect x="54" y="128" width="28" height="7" rx="3"/><rect x="88" y="128" width="20" height="7" rx="2"/><rect x="83" y="67" width="26" height="12" rx="2"/></g><circle cx="137" cy="104" r="52" fill="url(#halo)"/><rect x="115" y="80" width="44" height="48" rx="1" fill="url(#light)"/>`
}else{
let texture=await img.resize(w*2,h*2,{kernel:'lanczos3'}).sharpen({sigma:1.28,m1:.68,m2:1.65,x1:4,y2:14,y3:23}).webp({quality:89,effort:4,smartSubsample:true}).toBuffer();
art='<image width="'+w+'" height="'+h+'" href="data:image/webp;base64,'+texture.toString('base64')+'"/>'+fill+art;
}
let svg='<svg xmlns="http://www.w3.org/2000/svg" width="'+w*2+'" height="'+h*2+'" viewBox="0 0 '+w+' '+h+'"><defs><clipPath id="tile"><path d="'+path+'"/></clipPath></defs><g clip-path="url(#tile)">'+art+'</g></svg>';
m.image=k+'.svg';fs.writeFileSync(out+m.image,svg);console.log(k,svg.length)
}
(async()=>{for(let k of keys)await build(k);fs.writeFileSync(out+'sprites.json',JSON.stringify(meta,null,4)+'\n')})()
