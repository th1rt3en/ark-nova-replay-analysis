const artwork = [
  {
    "size": 200,
    "frames": 96,
    "cols": 12,
    "toeY": 190,
    "paintHeight": 170,
    "src": "/assets/park-emu-adult.webp?v=emu-walk1"
  },
  {
    "size": 200,
    "frames": 96,
    "cols": 12,
    "toeY": 190,
    "paintHeight": 142,
    "src": "/assets/park-emu-chick.webp?v=emu-walk1"
  }
];

export async function paintEmuFamily(host, course, still) {
  const ns = 'http://www.w3.org/2000/svg';
  const scene = host.parentNode;
  const sceneDepth = [...scene.children].filter(el=>el.hasAttribute('data-walk-depth'))
    .map(node=>({node,ground:Number(node.dataset.walkDepth)}));
  const foreground = [...scene.children].find(el=>el.classList.contains('deco'));
  const coursePath = document.createElementNS(ns,'path');
  coursePath.setAttribute('d',course);
  coursePath.setAttribute('visibility','hidden');
  host.append(coursePath);
  host.setAttribute('pointer-events','none');
  host.setAttribute('role','img');
  host.setAttribute('aria-label','Crowned emu and its two chicks walking around the park');
  const total=coursePath.getTotalLength(), tau=Math.PI*2;
  const wrap=(d,length=total)=>((d%length)+length)%length;
  const mix=(a,b,t)=>a+(b-a)*t;
  const smooth=t=>t*t*(3-2*t);

  // Arc-length samples keep speed even on the bends and give each planted foot a world position.
  const count=Math.ceil(total/2);
  const route=Array.from({length:count},(_,i)=>coursePath.getPointAtLength(i*total/count));
  function point(d) {
    const at=wrap(d)*count/total, index=Math.floor(at), t=at-index;
    const a=route[index],b=route[(index+1)%count];
    return {x:mix(a.x,b.x,t),y:mix(a.y,b.y,t)};
  }
  function tangent(d) {
    const a=point(d-9),b=point(d+9), dx=b.x-a.x,dy=b.y-a.y;
    const norm=Math.hypot(dx,dy)||1;
    return {x:dx/norm,y:dy/norm};
  }
  function footprint(d, side, width) {
    const p=point(d), h=tangent(d);
    return {x:p.x+side*h.y*width,y:p.y-side*h.x*width*.54};
  }
  const textures=await Promise.all(artwork.map(async art=>{
    const img=new Image();img.src=art.src;await img.decode();return {...art,img};
  }));
  const family=[
    {offset:0, stride:58, stance:.63, row:0, height:126, spread:7.8, lift:8.8, phase:9, shadow:29},
    {offset:65, stride:32, stance:.64, row:1, height:43, spread:3.6, lift:4.7, phase:4, shadow:11},
    {offset:109, stride:29, stance:.65, row:1, height:38, spread:3.15, lift:4.1, phase:13, shadow:10},
  ].map((bird,index)=>{
    const node=document.createElementNS(ns,'foreignObject');
    const canvas=document.createElement('canvas');
    const px=2.5;
    canvas.width=210*px;canvas.height=180*px;
    canvas.style.cssText='display:block;width:210px;height:180px';
    node.setAttribute('width',210);node.setAttribute('height',180);
    node.setAttribute('pointer-events','none');
    node.setAttribute('aria-hidden','true');
    node.dataset.bird=String(index);
    node.append(canvas);host.append(node);
    const ctx=canvas.getContext('2d');
    ctx.setTransform(px,0,0,px,105*px,153*px);
    const blend=document.createElement('canvas');
    blend.width=blend.height=textures[bird.row].size;
    return {...bird,node,ctx,index, blend:blend.getContext('2d'), texture:textures[bird.row]};
  });
  function gait(bird,d,side) {
    const {stride,stance,spread,lift}=bird;
    const offset=bird.phase+(side===1?stride*.5:0);
    const phase=wrap(d+offset,stride)/stride;
    const plantAt=d-stride*phase+stride*stance*.52;
    const old=footprint(plantAt,side,spread);
    if(phase<stance)return {...old,lift:0,swing:0};
    const u=(phase-stance)/(1-stance), next=footprint(plantAt+stride,side,spread);
    const w=smooth(u);
    return {x:mix(old.x,next.x,w),y:mix(old.y,next.y,w),lift:lift*Math.sin(Math.PI*u)**1.12,swing:Math.sin(tau*u)};
  }
  function castShadow(ctx,x,y,rx,ry,opacity){
    ctx.save();ctx.translate(x,y);ctx.scale(rx,ry);
    const color=ctx.createRadialGradient(0,0,0,0,0,1);
    color.addColorStop(0,'rgba(68,61,35,'+opacity+')');
    color.addColorStop(.65,'rgba(68,61,35,'+opacity*.61+')');
    color.addColorStop(1,'rgba(68,61,35,0)');
    ctx.fillStyle=color;
    ctx.fillRect(-1,-1,2,2);
    ctx.restore();
  }
  function paintLeg(ctx, bird, p, direction, foot, side, bob) {
    const young=bird.row===1, grade=bird.height/126;
    const {x:dx,y:dy}=direction;
    const near=side*(-dx)>=0;
    const colors=near?['#9b7453','#b99270','#715437']:['#84654b','#9d7a5b','#624c38'];
    const fx=foot.x-p.x, fy=foot.y-p.y-foot.lift;
    const lateralX=side*dy*bird.spread, lateralY=-side*dx*bird.spread*.54;
    const hip={x:lateralX+dx*1.8*grade,y:lateralY-(young?39:37)*grade+bob};
    const back=(young?7:8)*grade+foot.lift*.43;
    const hock={x:mix(hip.x,fx,.46)-dx*back,y:mix(hip.y,fy,.44)-dy*back*.62-foot.lift*.20};
    const toeAngle=foot.swing*.33;
    const toeDir={x:dx*Math.cos(toeAngle)-dy*Math.sin(toeAngle),y:dy*Math.cos(toeAngle)+dx*Math.sin(toeAngle)};
    const knee={x:mix(hip.x,hock.x,.41)+dx*4.1*grade,y:mix(hip.y,hock.y,.44)};
    ctx.lineJoin='round';ctx.lineCap='round';
    function stroke(points,width,color){
      ctx.beginPath();ctx.moveTo(points[0].x,points[0].y);
      for(const p of points.slice(1))ctx.lineTo(p.x,p.y);
      ctx.lineWidth=width;ctx.strokeStyle=color;ctx.stroke();
    }
    const ankle={x:fx,y:fy};
    function segment(a,b,from,to){
      const length=Math.hypot(b.x-a.x,b.y-a.y)||1;
      const n={x:(b.y-a.y)/length,y:-(b.x-a.x)/length};
      const grad=ctx.createLinearGradient(a.x-n.x*from,a.y-n.y*from,a.x+n.x*from,a.y+n.y*from);
      grad.addColorStop(0,colors[2]);grad.addColorStop(.48,colors[0]);
      grad.addColorStop(.75,colors[1]);grad.addColorStop(1,colors[0]);
      ctx.fillStyle=grad;
      ctx.beginPath();
      ctx.moveTo(a.x+n.x*from,a.y+n.y*from);
      ctx.quadraticCurveTo(mix(a.x,b.x,.57)+n.x*to*.8,mix(a.y,b.y,.57)+n.y*to*.8,b.x+n.x*to,b.y+n.y*to);
      ctx.quadraticCurveTo(b.x+(b.x-a.x)*.09,b.y+(b.y-a.y)*.09,b.x-n.x*to,b.y-n.y*to);
      ctx.quadraticCurveTo(mix(a.x,b.x,.38)-n.x*from*.84,mix(a.y,b.y,.38)-n.y*from*.84,a.x-n.x*from,a.y-n.y*from);
      ctx.closePath();ctx.fill();
    }
    segment(hip,knee,3.6*grade,3.2*grade);
    segment(knee,hock,3.2*grade,2.3*grade);
    segment(hock,ankle,2.36*grade,1.54*grade);
    for(const angle of [-.51,0,.47]){
      const tx=toeDir.x*Math.cos(angle)-toeDir.y*Math.sin(angle), ty=toeDir.y*Math.cos(angle)+toeDir.x*Math.sin(angle);
      const length=(angle===0?7.6:5.9)*grade;
      const points=[{x:fx,y:fy},{x:fx+tx*length*.62,y:fy+ty*length*.37-.38*grade},
        {x:fx+tx*length,y:fy+ty*length*.62}];
      stroke(points,2.45*grade,colors[0]);
      stroke(points.slice(0,2),1.16*grade,colors[1]);
    }
    // Fine bands on the sunlit shins survive the close-up without a heavy ink outline.
    for(let i=1;i<10;i++){
      const t=.10+i*.081,x=mix(hock.x,fx,t),y=mix(hock.y,fy,t);
      ctx.globalAlpha=.45+i%2*.13;
      stroke([{x:x-.91*grade,y:y-.13*grade},{x:x+.98*grade,y:y+.12*grade}],.36*grade,i%2?colors[1]:colors[2]);
    }
    ctx.globalAlpha=1;
  }
  function body(bird, heading, bob, sway) {
    const {ctx,texture,height,blend}=bird;
    const {img,size,cols,frames,toeY,paintHeight}=texture;
    const pose=wrap(Math.atan2(heading.x,heading.y),tau)/tau*frames;
    const frame=Math.floor(pose)%frames, fraction=pose-Math.floor(pose);
    const next=(frame+1)%frames;
    // The nearer facing is drawn fully opaque and the other one faded over it. (An additive cross-fade of
    // the two left every pixel that only one of them covers half transparent: the neck and head turned see-through.)
    const [first,second,amount]=fraction<.5?[frame,next,fraction]:[next,frame,1-fraction];
    blend.clearRect(0,0,size,size);
    blend.globalCompositeOperation='source-over';
    blend.globalAlpha=1;
    blend.drawImage(img,(first%cols)*size,Math.floor(first/cols)*size,size,size,0,0,size,size);
    blend.globalAlpha=amount;
    blend.drawImage(img,(second%cols)*size,Math.floor(second/cols)*size,size,size,0,0,size,size);
    blend.globalAlpha=1;
    const factor=height/paintHeight, rendered=size*factor;
    ctx.save();ctx.translate(sway,bob);ctx.translate(0,-height*.23);
    ctx.rotate(sway*.006);ctx.translate(0,height*.23);
    if(bird.index===2)ctx.filter='sepia(.09) saturate(1.08)';
    ctx.drawImage(blend.canvas,-100*factor,-toeY*factor,rendered,rendered);
    ctx.restore();
    bird.node.dataset.bearing=String(Math.round(pose*360/frames)%360);
  }
  function putBird(bird,d) {
    const p=point(d), heading=tangent(d), {ctx,node}=bird;
    const phase=(d+bird.phase)/bird.stride*tau;
    const bob=Math.cos(phase*2)*(bird.row===0?1.2:.65);
    const sway=Math.sin(phase)*(bird.row===0?.86:.44);
    ctx.clearRect(-105,-153,210,180);
    castShadow(ctx,4,2,bird.shadow,bird.shadow*.24,.31);
    const feet=[-1,1].map(side=>({side, p:gait(bird,d,side)})).sort((a,b)=>a.p.y-b.p.y);
    for(const foot of feet){
      castShadow(ctx,foot.p.x-p.x,foot.p.y-p.y+1,bird.row===0?7:3.4,bird.row===0?2.2:1.3,
        foot.p.lift>1?.11:.28);
    }
    for(const foot of feet)paintLeg(ctx,bird,p,heading,foot.p,foot.side,bob);
    body(bird,heading,bob,sway);
    node.setAttribute('x',p.x-105);node.setAttribute('y',p.y-153);
    return {bird,p};
  }


  const pace = 72; // Map units per second: about 1 m/s for the 126-unit adult, an ordinary emu walk.
  let distance = total * .47;
  let previousTime = null;
  function draw(){
    const ordered=family.map(bird=>putBird(bird,distance-bird.offset))
      .sort((a,b)=>b.p.y-a.p.y||b.bird.index-a.bird.index);
    // Draw back to front by each bird's ground point, using the same order at both zoom levels.
    let previousSurface, nextBird;
    for (const {bird,p} of ordered) {
      const surface=sceneDepth.find(entry=>entry.ground>=p.y)?.node||foreground;
      const next=surface===previousSurface?nextBird:surface;
      if(bird.node.parentNode!==scene||bird.node.nextElementSibling!==next)scene.insertBefore(bird.node,next);
      previousSurface=surface;
      nextBird=bird.node;
    }
  }
  function step(now) {
    if (previousTime !== null) distance += pace * Math.min(.075, (now - previousTime) / 1000);
    previousTime = now;
    draw();
    requestAnimationFrame(step);
  }
  draw();
  if (!still) requestAnimationFrame(step);
}
