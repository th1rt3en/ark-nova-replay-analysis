const ART = {"macaw": [[337.11, 162.15], [337.4, 162.15], [353.7, 162.15], [357.3, 162.15]], "eagle": [[296.83, 166.13], [297.8, 166.13], [289.58, 166.13], [301.08, 166.13]], "paradise": [[300.89, 146.44], [288.6, 146.44], [294.57, 146.44], [291.78, 146.44]], "kookaburra": [[279.79, 152.04], [278.6, 152.04], [282.72, 152.04], [299.5, 152.04]], "hornbill": [[286.83, 147.18], [285.62, 147.18], [278.14, 147.18], [290.3, 147.18]], "lorikeet": [[285.51, 149.46], [268.88, 149.46], [277.33, 149.46], [283.38, 149.46]]};
const NS = 'http://www.w3.org/2000/svg';
const ASSETS = '/assets/park-flights/';
const BIRDS = [
  { id:'eagle', count:1, size:102, speed:168, beat:1.45, formation:'solo' },
  { id:'macaw', count:4, size:53, speed:193, beat:2.3, share:.25, formation:'line' },
  { id:'lorikeet', count:7, size:26.4, speed:262, beat:3.55, share:.25, formation:'cluster' },
  { id:'paradise', count:4, size:32.4, speed:203, beat:2.8, share:.25, formation:'fan' },
  { id:'kookaburra', count:4, size:37.2, speed:220, beat:2.6, share:.25, formation:'cluster' },
  { id:'hornbill', count:3, size:78, speed:175, beat:1.85, share:.25, formation:'line' },
];
const mix = (a,b,t) => a+(b-a)*t;
const clamp = (n,a,b) => Math.max(a,Math.min(b,n));
const svg = (tag, attrs) => {
  const el = document.createElementNS(NS,tag);
  for (const [name,value] of Object.entries(attrs)) el.setAttribute(name,value);
  return el;
};

function edgePoint([left,top,right,bottom], edge, fraction) {
  if (edge===0) return [mix(left,right,fraction),top];
  if (edge===1) return [right,mix(top,bottom,fraction)];
  if (edge===2) return [mix(right,left,fraction),bottom];
  return [left,mix(bottom,top,fraction)];
}

function formation(spec, ux, uy, random) {
  const step = spec.size*1.86+8;
  return Array.from({length:spec.count},(_,i)=>{
    const row=Math.ceil(i/2), side=i%2===1?-1:1;
    const trailing=spec.formation==='line'?-step*i:-step*row;
    const lateral=!i?0:spec.formation==='line'?step*(i%2?.42:-.37):
      step*side*(spec.formation==='fan'?.64*row:.52+(row%2)*.05);
    const along=trailing+(i?(random()-.5)*step*.07:0);
    const across=lateral+(i?(random()-.5)*step*.07:0);
    const size=spec.size*mix(.94,1.045,random());
    return { x:along*ux-across*uy, y:along*uy+across*ux,
      size, radius:size*.79+3, phase:random(), rhythm:mix(.91,1.09,random()) };
  });
}

function interval(flight, member, [left,top,right,bottom], padding=0) {
  let start=flight.start, end=flight.end;
  for (const [origin,velocity,low,high] of [
    [flight.x+member.x,flight.vx,left-padding,right+padding],
    [flight.y+member.y,flight.vy,top-padding,bottom+padding],
  ]) {
    if (Math.abs(velocity)<1e-6) {
      if (origin<low||origin>high) return null;
      continue;
    }
    const a=flight.start+(low-origin)/velocity, b=flight.start+(high-origin)/velocity;
    start=Math.max(start,Math.min(a,b));
    end=Math.min(end,Math.max(a,b));
  }
  return end>start?[start,end]:null;
}

function visibleSeconds(flight, view) {
  const spans=flight.members.flatMap(member=>flight.parts.map(part=>interval(part,member,view,member.size*.30)))
    .filter(Boolean).sort((a,b)=>a[0]-b[0]);
  let sum=0, end=-Infinity;
  for (const [from,to] of spans) {
    sum+=Math.max(0,to-Math.max(from,end));
    end=Math.max(end,to);
  }
  return sum;
}

const SMALL_FLIGHT = new Set(['lorikeet','paradise','kookaburra']);
// A swept disk in the map's projection. Expand each piece of scenery by the
// radius so the complete wings clear the silhouette, including between frames.
export function clearsScenery(flight, obstacles) {
  return flight.members.every(member=>flight.parts.every(part=>obstacles.every(box=>{
    if(flight.altitude>box[3]-box[1]+member.radius)return true;
    const pad=member.radius;
    const x=part.x+member.x,y=part.y+member.y,span=part.end-part.start;
    const endX=x+part.vx*span,endY=y+part.vy*span;
    if(Math.max(x,endX)+pad<box[0]||Math.min(x,endX)-pad>box[2]||
       Math.max(y,endY)+pad<box[1]||Math.min(y,endY)-pad>box[3])return true;
    return !interval(part,member,box,pad);
  })));
}

export function flightsConflict(a,b) {
  let i=0,j=0;
  while(i<a.parts.length&&j<b.parts.length){
    const p=a.parts[i],q=b.parts[j];
    const start=Math.max(p.start,q.start),end=Math.min(p.end,q.end);
    if(start<end){
      const dx=p.x+p.vx*(start-p.start)-q.x-q.vx*(start-q.start);
      const dy=p.y+p.vy*(start-p.start)-q.y-q.vy*(start-q.start);
      const vx=p.vx-q.vx,vy=p.vy-q.vy,speed2=vx*vx+vy*vy;
      if(a.members.some(m=>b.members.some(n=>{
        const x=dx+m.x-n.x,y=dy+m.y-n.y;
        const nearest=speed2?clamp(-(x*vx+y*vy)/speed2,0,end-start):0;
        return (x+nearest*vx)**2+(y+nearest*vy)**2<(m.radius+n.radius)**2;
      })))return true;
    }
    if(p.end<=q.end)i++;
    else j++;
  }
  return false;
}

function position(flight,time){
  const part=flight.parts.find(p=>time<=p.end) || flight.parts.at(-1);
  const step=clamp(time,part.start,part.end)-part.start;
  return [part.x+part.vx*step, part.y+part.vy*step];
}

function course(points,start,speed){
  let time=start;
  return points.slice(1).map(([x,y],i)=>{
    const [ox,oy]=points[i];
    const duration=Math.hypot(x-ox,y-oy)/speed;
    const part={x:ox,y:oy,vx:(x-ox)/duration,vy:(y-oy)/duration,start:time,end:time+duration};
    time=part.end;
    return part;
  });
}

function eagleCourse(view, random, margin){
  const [left,top,right,bottom]=view;
  const width=right-left,height=bottom-top;
  const reverse=random()<.5;
  const from=reverse?right+margin:left-margin,to=reverse?left-margin:right+margin;
  const bend=Math.min(height*.40,width*.38);
  const lo=top+.13*height,hi=bottom-.13*height;
  const y0=mix(lo,hi,random()),y3=mix(lo,hi,random());
  const variation=(random()<.5?-1:1)*mix(.45,1,random())*bend;
  const y1=clamp(y0+variation,top,bottom),y2=clamp(y3-variation,top,bottom);
  return Array.from({length:33},(_,i)=>{
    const t=i/32,u=1-t;
    const y=u*u*u*y0+3*u*u*t*y1+3*u*t*t*y2+t*t*t*y3+variation*.42*Math.sin(2*Math.PI*t)*Math.sin(Math.PI*t);
    return [mix(from,to,t),y];
  });
}

function plan(spec,start,view,random) {
  const speed=spec.speed*mix(.87,1.14,random());
  const margin=spec.size*.95+5;
  let members,points;
  if(spec.id==='eagle'){
    members=formation(spec,1,0,random);
    points=eagleCourse(view,random,margin);
  } else {
    // Across the view from one side to the other, as birds cross a park: the line tilts by at most about 17 degrees and
    // bows gently (never steeper than about 26 degrees anywhere), so no bird seems to drop from the sky or climb into it.
    const [left,top,right,bottom]=view, w=right-left, h=bottom-top;
    const dir=random()<.5?1:-1, x0=dir>0?left:right, x1=dir>0?right:left;
    const y0=mix(top+.1*h,bottom-.14*h,random());
    const y1=clamp(y0+Math.tan(mix(-.3,.3,random()))*w,top+.06*h,bottom-.1*h);
    const bow=(random()-.5)*Math.min(h*.22,w*.09);
    const length=Math.hypot(x1-x0,y1-y0), ux=(x1-x0)/length, uy=(y1-y0)/length;
    members=formation(spec,ux,uy,random);
    const trailing=Math.max(...members.map(m=>-m.x*ux-m.y*uy));
    const mid=[(x0+x1)/2,(y0+y1)/2+bow];
    const curve=Array.from({length:13},(_,i)=>{const t=i/12,u=1-t;return [u*u*x0+2*u*t*mid[0]+t*t*x1,u*u*y0+2*u*t*mid[1]+t*t*y1];});
    points=[[x0-margin*ux,y0-margin*uy],...curve,[x1+(margin+trailing)*ux,y1+(margin+trailing)*uy]];
  }
  const parts=course(points,start,speed);
  const flight={spec,start,end:parts.at(-1).end,parts,members,roll:random()*2-1,
    altitude:spec.id==='eagle'?mix(420,470,random()):0,
    ridge:spec.id!=='eagle'&&points.every(([,y])=>y<245),lane:random()};
  // birds that are not passing behind the far ridge fly above the park (drawn over it, with their shadows on the ground)
  if(spec.id!=='eagle'&&!flight.ridge)flight.altitude=mix(60,140,random());
  flight.visible=visibleSeconds(flight,view);
  return flight;
}

export function createFlightSchedule(random=Math.random, obstacles=[]) {
  const states=BIRDS.map(spec=>({spec,due:mix(.3,8,random()),seen:0}));
  let flights=[],elapsed=0;
  return {
    advance(now,view) {
      const dt=now-elapsed;
      elapsed=now;
      for(const flight of flights){
        const [x,y]=position(flight,now);
        if(flight.members.some(m=>{
          const pad=m.size*.30,px=x+m.x,py=y+m.y;
          return px>=view[0]-pad&&px<=view[2]+pad&&py>=view[1]-pad&&py<=view[3]+pad;
        })) flight.state.seen+=dt;
      }
      flights=flights.filter(flight=>flight.end>now);
      for(const state of states.filter(s=>s.due<=now).sort((a,b)=>a.due-b.due)){
        if(flights.some(flight=>flight.state===state))continue;
        let accepted;
        for(let attempt=0;attempt<36;attempt++){
          const candidate=plan(state.spec,now,view,random);
          if(candidate&&(candidate.altitude>0||clearsScenery(candidate,obstacles))&&!flights.some(other=>flightsConflict(candidate,other))){
            accepted=candidate;break;
          }
        }
        if(!accepted){state.due=now+mix(.42,1.16,random());continue;}
        accepted.state=state;
        flights.push(accepted);
        if(state.spec.id==='eagle'){
          state.due=accepted.end+mix(6,36,random());
          continue;
        }
        const expected=accepted.visible/state.spec.share;
        const deficit=now*state.spec.share-state.seen;
        const correction=clamp(deficit*.9,-expected*.30,expected*.43);
        state.due=Math.max(accepted.end+.35,now+expected*mix(.77,1.23,random())-correction);
      }
      return flights;
    },
    states,
  };
}

export function sceneryBoxes(map) {
  const nodes=map.querySelectorAll('.att .lift, .lab, [data-flight-obstacle], image[href*="/assets/fence/"], '+
    'image[href*="/assets/props/"]:not([href*="rug"]), image[href*="park-entrance-ochre-ridge"], image[href*="park-entrance-reed-pavilion"]');
  const inverse=map.getCTM().inverse();
  return [...nodes].map(node=>{
    const {x,y,width,height}=node.getBBox();
    const transform=inverse.multiply(node.getCTM());
    const corners=[[x,y],[x+width,y],[x,y+height],[x+width,y+height]]
      .map(([px,py])=>new DOMPoint(px,py).matrixTransform(transform));
    return [Math.min(...corners.map(c=>c.x)),Math.min(...corners.map(c=>c.y)),
      Math.max(...corners.map(c=>c.x)),Math.max(...corners.map(c=>c.y))];
  }).filter(([left,top,right,bottom])=>right-left>1&&bottom-top>1);
}

function makeFlight(flight, layers) {
  const {spec,members}=flight;
  const layer=flight.altitude?layers.open:
    flight.ridge&&flight.lane<.62?layers.ridge:flight.lane<.47?layers.canopy:layers.open;
  const group=svg('g',{'data-flight':spec.id});
  if (layer===layers.ridge) group.setAttribute('opacity','.91');
  layer.append(group);
  flight.shadows=[];
  for (const member of members) {
    member.el=svg('g',{});
    member.crop=svg('svg',{width:384,height:336,overflow:'hidden'});
    member.crop.append(svg('image',{width:384,height:SMALL_FLIGHT.has(spec.id)?5712:1344,href:atlasURL(spec.id)}));
    member.el.append(member.crop);
    group.append(member.el);
    if(flight.altitude){
      member.shadow=svg('ellipse',{rx:member.size*.36,ry:member.size*.14,fill:'url(#flight-shadow-tone)'});
      layers.shadows.append(member.shadow); flight.shadows.push(member.shadow);
    }
  }
  return group;
}

function atlasURL(id){
  return ASSETS+id+(SMALL_FLIGHT.has(id)?'-stroke.webp?v=2':'.webp?v=1');
}

function draw(flight,now){
  const age=now-flight.start,{spec}=flight,small=SMALL_FLIGHT.has(spec.id);
  const [x,y]=position(flight,now);

  const lead=position(flight,now+.115),tail=position(flight,now-.115);
  const heading=Math.atan2(lead[1]-tail[1],lead[0]-tail[0]);
  const forward=lead[0]>=tail[0]?1:-1;
  const before=position(flight,now-.34),after=position(flight,now+.34);
  const a=Math.atan2(y-before[1],x-before[0]),b=Math.atan2(after[1]-y,after[0]-x);
  const turn=Math.atan2(Math.sin(b-a),Math.cos(b-a));
  for(const member of flight.members){
    const phase=(age*spec.beat*member.rhythm+member.phase)%1;
    const cycle=Math.sin(phase*Math.PI*2);
    const roll=Math.sin(age*1.07+member.phase*4);
    const stride=(age+member.phase*2)%3.4;
    const ease=t=>{const v=clamp(t,0,1);return v*v*(3-2*v);};
    const stroke=spec.id==='lorikeet'?1:1-ease((stride-2.1)*4)*ease((3.4-stride)*4);
    const glide=(spec.id==='eagle'&&age%8.1>1.15)||(spec.id==='hornbill'&&(age+member.phase)%4.8>3.7);
    const frame=small?Math.round(8+cycle*stroke*8):glide?1:phase<.17?0:phase<.40?1:phase<.70?2:3;
    const [headX,headY]=ART[spec.id][small?1:frame];
    if(member.frame!==frame){
      member.crop.setAttribute('viewBox','0 '+frame*336+' 384 336');
      member.crop.setAttribute('x',126-headX);
      member.crop.setAttribute('y',-40-headY);
      member.frame=frame;
    }
    const lift=small?roll*.36:roll*1.2+(glide?0:cycle*member.size*.019);
    const level=forward>0?0:Math.PI, tilt=clamp(Math.atan2(Math.sin(heading-level),Math.cos(heading-level)),-.27,.27);
    const pitch=(level+tilt)*180/Math.PI+(flight.roll+roll*.38+(small||glide?0:cycle*.72))*forward;
    const scale=member.size/300;
    const bank=spec.id==='eagle'?1-clamp(Math.abs(turn)*.7,0,.25):1;
    if(member.shadow){
      member.shadow.setAttribute('cx',x+member.x+flight.altitude*.20);
      member.shadow.setAttribute('cy',y+member.y+flight.altitude*.48);
    }
    member.el.setAttribute('transform','translate('+(x+member.x)+' '+(y+member.y-lift)+
      ') rotate('+pitch+') scale('+scale+' '+(scale*forward*bank)+')');
  }
}

export async function startParkFlights({map,view}) {
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  const layers={ridge:document.getElementById('bird-flight-ridge'),canopy:map.querySelector('#bird-flight-canopy'),
    open:map.querySelector('#bird-flight-open'),shadows:map.querySelector('#bird-flight-shadows')};
  const schedule=createFlightSchedule(Math.random,sceneryBoxes(map));
  const mounted=new Map();
  let now=0, last=0, request=0, loaded=false, loading=false;
  function frame(stamp) {
    if (last) now+=Math.min(.1,(stamp-last)/1000);
    last=stamp;
    const active=schedule.advance(now,view());
    for (const [flight,el] of mounted) if (!active.includes(flight)) { el.remove(); flight.shadows?.forEach(s=>s.remove()); mounted.delete(flight); }
    for (const flight of active) {
      if (!mounted.has(flight)) mounted.set(flight,makeFlight(flight,layers));
      draw(flight,now);
    }
    request=requestAnimationFrame(frame);
  }
  async function sync() {
    cancelAnimationFrame(request);
    last=0;
    if (motion.matches) {
      for (const [flight,el] of mounted) { el.setAttribute('visibility','hidden'); flight.shadows?.forEach(s=>s.setAttribute('visibility','hidden')); }
      return;
    }
    if (document.hidden) return;
    if (!loaded) {
      if (loading) return;
      loading=true;
      await Promise.allSettled(BIRDS.map(async ({id})=>{      // one picture that fails does not keep the others from flying
        const image=new Image();
        image.src=atlasURL(id);
        await image.decode();
      }));
      loaded=true;
      if (motion.matches||document.hidden) return;
    }
    for (const [flight,el] of mounted) { el.removeAttribute('visibility'); flight.shadows?.forEach(s=>s.removeAttribute('visibility')); }
    request=requestAnimationFrame(frame);
  }
  const resume=()=>sync().catch(error=>console.warn('Could not start park flights.',error));
  motion.addEventListener('change',resume);
  document.addEventListener('visibilitychange',resume);
  await sync();
}


