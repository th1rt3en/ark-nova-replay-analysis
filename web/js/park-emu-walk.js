// Park Nova adult emu • 96 projected bearings and 49 mirrored chick cells.
// Artwork and build recipe in assets_src/emu-09.zip.
const locks=[{"id":5,"region":"shoulder","lines":[[-76.7,266.38,30,3.28,6.53],[-87.76,277.07,29.57,2.92,6.71],[-97.53,287.76,28.01,2.57,6.84],[-105.81,298.45,25.58,2.26,6.96],[-112.42,309.14,22.56,1.96,7.04],[-117.26,319.83,19.22,1.7,7.11],[-120.27,330.52,15.77,1.47,7.16],[-121.47,341.2,12.42,1.26,7.2],[-120.9,351.89,9.34,1.09,7.23],[-118.64,362.58,6.63,0.95,7.25],[-114.81,373.27,4.36,0.84,7.26],[-109.54,383.96,2.57,0.77,7.27]]},{"id":9,"region":"back","lines":[[-73.92,251.23,-4.69,0.01,6.98],[-86.81,260.42,-9.18,-0.36,6.97],[-98.15,269.61,-14.46,-0.69,6.95],[-107.85,278.81,-20.17,-0.99,6.91],[-115.83,288,-25.98,-1.26,6.87],[-122.12,297.19,-31.6,-1.5,6.82],[-126.74,306.38,-36.77,-1.71,6.77],[-129.78,315.57,-41.29,-1.89,6.72],[-131.36,324.77,-44.99,-2.04,6.68],[-131.59,333.96,-47.78,-2.16,6.64],[-130.63,343.15,-49.61,-2.25,6.61],[-128.61,352.34,-50.46,-2.32,6.59]]},{"id":13,"region":"back","lines":[[-51.96,223.24,-38.14,-3.79,5.65],[-63.56,232.19,-50.19,-4.06,5.46],[-73.19,241.13,-62.18,-4.3,5.27],[-80.96,250.08,-73.69,-4.5,5.09],[-87.04,259.03,-84.4,-4.69,4.93],[-91.6,267.98,-94.03,-4.85,4.77],[-94.82,276.92,-102.36,-4.98,4.63],[-96.9,285.87,-109.24,-5.09,4.51],[-98.03,294.82,-114.57,-5.19,4.4],[-98.38,303.77,-118.31,-5.26,4.31],[-98.13,312.71,-120.48,-5.32,4.24],[-97.4,321.66,-121.12,-5.35,4.19]]},{"id":16,"region":"back","lines":[[-51.05,232.59,-68.97,-6.43,5.03],[-56.79,242.28,-83.64,-6.68,4.71],[-60.8,251.97,-97.53,-6.88,4.4],[-63.3,261.65,-110.33,-7.06,4.11],[-64.56,271.34,-121.77,-7.21,3.84],[-64.82,281.03,-131.66,-7.33,3.6],[-64.33,290.71,-139.87,-7.44,3.38],[-63.32,300.4,-146.31,-7.52,3.19],[-61.99,310.09,-150.97,-7.59,3.03],[-60.52,319.78,-153.88,-7.64,2.9],[-59.04,329.46,-155.11,-7.67,2.79],[-57.68,339.15,-154.75,-7.7,2.72]]},{"id":25,"region":"belly","lines":[[-78.89,313.36,66.47,3.4,3.78],[-83.87,321.65,67.51,3.31,3.85],[-87.94,329.95,67.78,3.23,3.92],[-90.97,338.24,67.28,3.16,3.98],[-92.85,346.53,66.02,3.1,4.03],[-93.49,354.83,64.03,3.04,4.07],[-92.84,363.12,61.35,2.98,4.11],[-90.88,371.41,58,2.94,4.15],[-87.62,379.71,54.05,2.9,4.17],[-83.12,388,49.55,2.86,4.2],[-77.45,396.29,44.55,2.84,4.21],[-70.72,404.59,39.09,2.82,4.22]]},{"id":29,"region":"flank","lines":[[-95.04,316.64,8.61,1.13,6.48],[-102.01,326.46,7.06,0.96,6.51],[-107.91,336.28,5.24,0.8,6.53],[-112.62,346.1,3.23,0.66,6.55],[-116.05,355.92,1.14,0.53,6.56],[-118.14,365.74,-0.94,0.42,6.57],[-118.86,375.56,-2.93,0.31,6.57],[-118.21,385.38,-4.77,0.23,6.58],[-116.25,395.2,-6.4,0.15,6.58],[-113.04,405.02,-7.79,0.09,6.58],[-108.67,414.84,-8.93,0.04,6.58],[-103.27,424.66,-9.81,0.01,6.58]]},{"id":31,"region":"flank","lines":[[-100,304.24,-28.16,-1.41,6.7],[-108.73,313.75,-33.37,-1.61,6.65],[-115.85,323.25,-38.47,-1.79,6.6],[-121.29,332.76,-43.25,-1.95,6.56],[-125.05,342.26,-47.52,-2.1,6.51],[-127.1,351.77,-51.12,-2.23,6.47],[-127.48,361.27,-53.92,-2.34,6.43],[-126.23,370.78,-55.82,-2.44,6.39],[-123.42,380.28,-56.78,-2.52,6.36],[-119.16,389.79,-56.76,-2.59,6.33],[-113.53,399.29,-55.79,-2.64,6.31],[-106.64,408.8,-53.9,-2.68,6.3]]},{"id":33,"region":"flank","lines":[[-105.14,314.99,-51.97,-2.61,5.49],[-110.9,326.01,-59.05,-2.78,5.4],[-115.55,337.03,-65.73,-2.94,5.31],[-119.07,348.05,-71.82,-3.09,5.23],[-121.47,359.07,-77.14,-3.22,5.15],[-122.78,370.09,-81.56,-3.33,5.08],[-123.07,381.11,-84.99,-3.43,5.01],[-122.38,392.13,-87.34,-3.51,4.95],[-120.82,403.15,-88.59,-3.58,4.9],[-118.47,414.17,-88.75,-3.64,4.86],[-115.43,425.19,-87.84,-3.68,4.83],[-111.79,436.2,-85.95,-3.71,4.81]]},{"id":36,"region":"rump","lines":[[-89.16,317.84,-101.06,-4.41,4.21],[-92.45,328.37,-110.91,-4.55,4.07],[-94.76,338.89,-119.98,-4.67,3.93],[-96.17,349.41,-128.1,-4.77,3.8],[-96.76,359.93,-135.09,-4.87,3.68],[-96.62,370.45,-140.84,-4.95,3.57],[-95.84,380.97,-145.26,-5.02,3.47],[-94.51,391.49,-148.31,-5.07,3.39],[-92.75,402.01,-149.99,-5.12,3.32],[-90.64,412.54,-150.32,-5.16,3.26],[-88.26,423.06,-149.38,-5.19,3.21],[-85.71,433.58,-147.26,-5.21,3.18]]},{"id":39,"region":"rump","lines":[[-71.11,313.76,-123.57,-4.59,2.51],[-73.06,324.85,-133.66,-4.64,2.41],[-74.32,335.93,-142.73,-4.69,2.31],[-74.95,347.02,-150.65,-4.73,2.23],[-75.01,358.11,-157.28,-4.77,2.15],[-74.57,369.2,-162.53,-4.8,2.08],[-73.71,380.28,-166.36,-4.83,2.01],[-72.5,391.37,-168.74,-4.85,1.96],[-71,402.46,-169.69,-4.87,1.91],[-69.28,413.55,-169.26,-4.88,1.87],[-67.4,424.63,-167.52,-4.9,1.85],[-65.41,435.72,-164.59,-4.9,1.82]]},{"id":41,"region":"rump","lines":[[-62.38,311.41,-128.41,-6.75,3.26],[-63.53,323.16,-140.39,-6.84,3.06],[-63.9,334.9,-151.16,-6.92,2.88],[-63.61,346.65,-160.57,-6.99,2.71],[-62.79,358.39,-168.48,-7.05,2.55],[-61.58,370.14,-174.8,-7.09,2.41],[-60.1,381.88,-179.46,-7.13,2.29],[-58.45,393.63,-182.45,-7.17,2.18],[-56.73,405.37,-183.8,-7.2,2.09],[-55.02,417.12,-183.55,-7.22,2.01],[-53.4,428.86,-181.8,-7.23,1.96],[-51.9,440.61,-178.65,-7.24,1.92]]},{"id":44,"region":"rump","lines":[[-29.99,299.72,-139.19,-8.95,1.68],[-30.43,311.83,-150.39,-8.97,1.57],[-30.59,323.94,-160.29,-8.99,1.48],[-30.51,336.05,-168.78,-9,1.39],[-30.27,348.16,-175.77,-9.01,1.31],[-29.9,360.27,-181.17,-9.02,1.24],[-29.45,372.38,-184.97,-9.03,1.17],[-28.97,384.49,-187.16,-9.04,1.12],[-28.49,396.59,-187.76,-9.05,1.07],[-28.04,408.7,-186.84,-9.05,1.04],[-27.65,420.81,-184.49,-9.05,1.01],[-27.33,432.92,-180.81,-9.06,0.99]]},{"id":47,"region":"rump","lines":[[-4.12,299.08,-147.85,-5.61,-0.09],[-1.76,310.03,-156.58,-5.61,-0.18],[0.64,320.98,-164.28,-5.61,-0.26],[2.98,331.93,-170.84,-5.6,-0.33],[5.21,342.88,-176.2,-5.6,-0.4],[7.25,353.82,-180.3,-5.6,-0.45],[9.04,364.77,-183.11,-5.59,-0.5],[10.54,375.72,-184.64,-5.59,-0.55],[11.72,386.67,-184.94,-5.58,-0.59],[12.56,397.62,-184.07,-5.58,-0.62],[13.06,408.57,-182.12,-5.58,-0.64],[13.21,419.52,-179.21,-5.58,-0.66]]},{"id":54,"region":"shoulder","lines":[[73.71,259.97,27.7,3.82,-7.78],[84.59,269.67,28.27,3.46,-7.95],[94.37,279.37,27.87,3.12,-8.08],[102.85,289.07,26.69,2.81,-8.2],[109.86,298.77,24.96,2.52,-8.29],[115.32,308.47,22.88,2.26,-8.37],[119.15,318.17,20.61,2.03,-8.42],[121.35,327.87,18.33,1.83,-8.47],[121.96,337.57,16.18,1.67,-8.51],[121.04,347.27,14.25,1.53,-8.53],[118.69,356.97,12.61,1.42,-8.55],[115.02,366.67,11.31,1.35,-8.56]]},{"id":58,"region":"back","lines":[[66.72,238.61,-7.81,-0.36,-7.93],[78.66,247.12,-13.06,-0.84,-7.89],[89.17,255.63,-19.11,-1.27,-7.83],[98.17,264.14,-25.59,-1.66,-7.76],[105.62,272.64,-32.15,-2.01,-7.68],[111.54,281.15,-38.48,-2.32,-7.59],[116.02,289.66,-44.31,-2.59,-7.5],[119.15,298.16,-49.44,-2.81,-7.42],[121.08,306.67,-53.7,-3.01,-7.34],[121.94,315.18,-57,-3.16,-7.28],[121.91,323.69,-59.27,-3.28,-7.23],[121.12,332.19,-60.53,-3.36,-7.19]]},{"id":62,"region":"back","lines":[[50.06,221.37,-34.84,-4.49,-7.15],[62.17,230.29,-46.8,-4.85,-6.91],[72.19,239.21,-58.85,-5.18,-6.67],[80.25,248.13,-70.57,-5.46,-6.43],[86.5,257.05,-81.58,-5.71,-6.21],[91.14,265.97,-91.57,-5.93,-6.01],[94.35,274.9,-100.31,-6.11,-5.82],[96.36,283.82,-107.61,-6.26,-5.66],[97.37,292.74,-113.37,-6.39,-5.51],[97.58,301.66,-117.54,-6.49,-5.4],[97.15,310.58,-120.13,-6.56,-5.3],[96.25,319.5,-121.18,-6.62,-5.24]]},{"id":65,"region":"back","lines":[[44.62,226.27,-62.86,-6.69,-5.03],[52.01,236.82,-79.41,-6.92,-4.71],[57.3,247.37,-95.11,-7.12,-4.4],[60.77,257.92,-109.6,-7.29,-4.12],[62.69,268.47,-122.59,-7.43,-3.85],[63.34,279.02,-133.85,-7.55,-3.62],[63,289.57,-143.23,-7.65,-3.4],[61.91,300.12,-150.65,-7.73,-3.22],[60.3,310.67,-156.06,-7.79,-3.06],[58.37,321.22,-159.49,-7.84,-2.93],[56.28,331.77,-161.02,-7.88,-2.83],[54.13,342.32,-160.72,-7.9,-2.76]]},{"id":74,"region":"belly","lines":[[79.19,313.04,66.17,3.63,-4.07],[84.04,319.81,66.31,3.52,-4.17],[88.16,326.58,65.98,3.41,-4.25],[91.45,333.34,65.18,3.31,-4.33],[93.79,340.11,63.93,3.22,-4.4],[95.1,346.88,62.26,3.14,-4.46],[95.34,353.65,60.2,3.07,-4.51],[94.49,360.41,57.81,3.01,-4.55],[92.58,367.18,55.12,2.95,-4.58],[89.65,373.95,52.2,2.91,-4.61],[85.79,380.71,49.08,2.87,-4.63],[81.09,387.48,45.81,2.85,-4.65]]},{"id":78,"region":"flank","lines":[[96.16,321.81,5.49,0.95,-6.78],[101.52,331.89,1.89,0.66,-6.81],[105.97,341.97,-1.82,0.4,-6.83],[109.42,352.05,-5.51,0.16,-6.84],[111.8,362.13,-9.05,-0.06,-6.84],[113.07,372.21,-12.32,-0.25,-6.84],[113.24,382.28,-15.22,-0.42,-6.83],[112.34,392.36,-17.66,-0.57,-6.82],[110.42,402.44,-19.6,-0.7,-6.81],[107.58,412.52,-21.01,-0.8,-6.8],[103.93,422.6,-21.88,-0.87,-6.79],[99.58,432.68,-22.23,-0.93,-6.78]]},{"id":80,"region":"flank","lines":[[100.27,304.96,-27.92,-1.62,-7.81],[108.63,314.7,-32.56,-1.82,-7.77],[115.46,324.44,-37.04,-2,-7.72],[120.73,334.18,-41.18,-2.17,-7.68],[124.37,343.91,-44.83,-2.32,-7.63],[126.39,353.65,-47.85,-2.45,-7.59],[126.79,363.39,-50.13,-2.57,-7.55],[125.61,373.13,-51.6,-2.67,-7.52],[122.91,382.87,-52.21,-2.75,-7.49],[118.78,392.6,-51.94,-2.82,-7.46],[113.31,402.34,-50.8,-2.87,-7.44],[106.6,412.08,-48.86,-2.91,-7.43]]},{"id":82,"region":"flank","lines":[[105.86,317.28,-49.47,-2.4,-5.38],[111.6,328.77,-57.26,-2.62,-5.28],[116.17,340.26,-64.72,-2.81,-5.18],[119.59,351.74,-71.61,-2.98,-5.08],[121.88,363.23,-77.77,-3.13,-4.99],[123.1,374.72,-83.02,-3.26,-4.91],[123.31,386.2,-87.25,-3.38,-4.83],[122.62,397.69,-90.38,-3.47,-4.76],[121.11,409.17,-92.36,-3.56,-4.7],[118.91,420.66,-93.2,-3.62,-4.65],[116.1,432.15,-92.93,-3.67,-4.61],[112.8,443.63,-91.63,-3.71,-4.58]]},{"id":85,"region":"rump","lines":[[91.53,315.45,-95.77,-5.04,-5.25],[95.64,326.29,-105.31,-5.2,-5.09],[98.76,337.12,-114.08,-5.34,-4.95],[100.96,347.95,-121.91,-5.46,-4.81],[102.29,358.78,-128.64,-5.57,-4.68],[102.82,369.61,-134.15,-5.67,-4.57],[102.65,380.44,-138.35,-5.75,-4.47],[101.87,391.27,-141.19,-5.82,-4.38],[100.55,402.11,-142.67,-5.87,-4.3],[98.8,412.94,-142.81,-5.92,-4.24],[96.69,423.77,-141.68,-5.95,-4.19],[94.31,434.6,-139.36,-5.98,-4.15]]},{"id":88,"region":"rump","lines":[[68.04,312.09,-125.44,-5.58,-2.86],[67.81,324.69,-136.98,-5.69,-2.64],[66.74,337.29,-147.38,-5.78,-2.44],[64.97,349.89,-156.48,-5.85,-2.25],[62.69,362.49,-164.13,-5.92,-2.08],[60.04,375.09,-170.23,-5.97,-1.93],[57.18,387.69,-174.74,-6.01,-1.79],[54.25,400.29,-177.63,-6.05,-1.67],[51.36,412.89,-178.94,-6.07,-1.57],[48.62,425.49,-178.74,-6.09,-1.49],[46.09,438.09,-177.13,-6.11,-1.43],[43.82,450.69,-174.21,-6.12,-1.38]]},{"id":90,"region":"rump","lines":[[56.72,303.83,-129.35,-6.84,-2.96],[58.02,316.99,-140.92,-6.91,-2.79],[58.58,330.15,-151.32,-6.97,-2.64],[58.47,343.3,-160.38,-7.02,-2.5],[57.81,356.46,-167.99,-7.07,-2.37],[56.69,369.62,-174.05,-7.1,-2.26],[55.21,382.77,-178.5,-7.13,-2.16],[53.46,395.93,-181.34,-7.16,-2.07],[51.51,409.09,-182.58,-7.18,-2],[49.46,422.24,-182.28,-7.2,-1.94],[47.34,435.4,-180.52,-7.21,-1.89],[45.2,448.56,-177.41,-7.22,-1.86]]},{"id":93,"region":"rump","lines":[[31.91,297.18,-137.44,-7.17,-1.47],[30.2,308.13,-149.69,-7.21,-1.26],[27.95,319.08,-160.21,-7.24,-1.06],[25.37,330.03,-168.89,-7.26,-0.88],[22.63,340.98,-175.62,-7.28,-0.72],[19.89,351.93,-180.34,-7.29,-0.58],[17.32,362.88,-183.02,-7.3,-0.45],[15.03,373.83,-183.68,-7.31,-0.34],[13.11,384.78,-182.37,-7.31,-0.24],[11.62,395.73,-179.14,-7.32,-0.17],[10.61,406.68,-174.12,-7.32,-0.11],[10.08,417.63,-167.39,-7.32,-0.07]]},{"id":96,"region":"rump","lines":[[5.87,300.5,-153.27,-4.64,0.02],[4.69,312.8,-161.3,-4.64,0.05],[3.55,325.1,-168.39,-4.64,0.09],[2.5,337.4,-174.44,-4.64,0.12],[1.55,349.71,-179.35,-4.64,0.14],[0.75,362.01,-183.07,-4.64,0.17],[0.13,374.31,-185.58,-4.63,0.19],[-0.31,386.61,-186.86,-4.63,0.21],[-0.53,398.92,-186.96,-4.63,0.23],[-0.55,411.22,-185.94,-4.63,0.24],[-0.35,423.52,-183.89,-4.63,0.25],[0.07,435.82,-180.91,-4.63,0.25]]}];
async function image(name,w,h){
  const im=new Image();
  im.fetchPriority='low';
  im.src='/assets/emu/'+name;
  await im.decode();
  if(im.width!==w||im.height!==h)throw Error('Incorrect emu image dimensions '+name);
  return im;
}
function rgba(im){
  const c=document.createElement('canvas');
  c.width=im.width;c.height=im.height;
  const g=c.getContext('2d');
  g.drawImage(im,0,0);
  return g.getImageData(0,0,c.width,c.height).data;
}
// Unpack the 8 by 12 lossless depth atlas once, outside the animation loop.
function depthPlanes(im){
  const pixels=rgba(im),out=new Uint8Array(96*112*112);
  for(let k=0;k<96;k++)for(let y=0;y<112;y++){
    let i=4*((112*(k>>3)+y)*896+112*(k%8)),dst=(112*k+y)*112;
    for(let x=0;x<112;x++,i+=4)out[dst+x]=pixels[i];
  }
  return out;
}
function paintAdultLeg(ctx,bird,p,h,foot,side,bob,mix){
  const {hypot,sqrt,max,min,sin,cos,atan2,PI}=Math;
  const depth=.55, near=-side*h.x, shadow=(1-near)*.5;
  // Solve the leg in the local vertical plane, then project its lateral drift.
  const fx=foot.x-p.x, fy=(foot.y-p.y)/depth, hip=side*8.15, base=-1;
  const fore=fx*h.x+fy*h.y-base, cross=fx*h.y-fy*h.x;
  const kneeH=41.4-bob, padH=1.95+foot.lift, drop=kneeH-padH;
  const dist=hypot(fore,drop), upper=21.5, lower=23.1;
  const t=(upper*upper-lower*lower+dist*dist)/(2*dist);
  const bend=sqrt(max(0,upper*upper-t*t));
  const project=(f,l,z)=>[f*h.x+l*h.y,(f*h.y-l*h.x)*depth-z];
  const K=project(base,hip,kneeH);
  const H=project(base+(t*fore-bend*drop)/dist,mix(hip,cross,.53)+side*.6,kneeH-(t*drop+bend*fore)/dist);
  const F=[fx,fy*depth-padH];
  // Painted tendon and scute strips, cached in local bone space.
  if(!bird.strips)bird.strips=[0,1].map(dark=>[0,1].map(shin=>{
    const c=document.createElement('canvas');c.width=128;c.height=320;
    const g=c.getContext('2d');g.setTransform(10,0,0,10,64,40);
    const path=new Path2D(shin?
      'M-2.36 0 C-2.52 -2.95 2.31 -3.52 2.21 .22 C2.13 2.15 1.61 3.8 1.38 6 Q1.04 15 1.71 21 C1.85 22.6 2.4 24.9 .1 25 C-2.27 25 -2.17 23.45 -1.87 21 Q-1.42 13 -1.87 6 C-2 2.6 -2.51 1.43 -2.46 0':
      'M-4.9 0 C-4.75 -3.5 4.65 -4.1 4.73 0 C5.06 8 2.08 14 2.06 22 C2.15 26.4 -2.3 26.6 -2.53 23 C-2.48 13 -5.57 9 -4.9 0');
    g.clip(path);
    const r=shin?2:3.55,gr=g.createLinearGradient(-r,0,r,0);
    ['#614534','#97725a','#b58f70','#916c54','#785641','#604031','#795943'].forEach((a,i)=>gr.addColorStop([0,.15,.32,.54,.73,.92,1][i],a));
    g.fillStyle=gr;g.fillRect(-6,-4,12,32);
    let seed=93;const rnd=()=>((seed=seed*16807%2147483647)/2147483647);
    function line(x,y,q,a,b,d,w,col){
      g.strokeStyle=col;g.lineWidth=w;g.lineCap='round';g.beginPath();g.moveTo(x,y);g.quadraticCurveTo(q,a,b,d);g.stroke()
    }
    for(let i=0;i<650;i++){
      const x=rnd()*8-4,y=rnd()*28-2;
      line(x,y,x+.05,y+.08,x+.07,y+.1+rnd()*(shin?.35:.85),.04+.14*rnd(),i%2?'#3d24192e':'#ffe3bb39')
    }
    if(shin){
      for(let y=1.35;y<22.6;y+=.64+rnd()*.68){
        const x=-1.18+.23*sin(y*.75)+rnd()*.32,w=.72+rnd()*1.23;
        line(x,y,x+.96,y+.37,x+w,y-.06,.34,'#50312639');
        line(x,y-.22,x+.7,y+.08,x+w*.75,y-.23,.32,'#ffdea453')
      }
      line(1.34,2,1.04,8,1.3,20,.17,'#fac79c6e')
    }else{
      line(-2.2,3,-2.36,9,-1.34,21,.34,'#f3c59a6a');
      line(.78,2,1.42,12,.64,20,.56,'#35221950')
    }
    const shade=g.createLinearGradient(0,-1,0,24);
    shade.addColorStop(0,shin?'#291b1c37':'#301811ed');shade.addColorStop(.51,shin?'#5c412107':'#3e201666');shade.addColorStop(1,'#371d192c');
    g.fillStyle=shade;g.fillRect(-6,-4,12,32);
    if(dark){g.fillStyle='#241c1c61';g.fillRect(-6,-4,12,32)}
    return c
  }));
  function bone(a,b,i){
    let x=b[0]-a[0],y=b[1]-a[1],L=hypot(x,y);
    ctx.save();ctx.translate(...a);ctx.rotate(-atan2(x,y));
    const args=[-6.4,-L/6,12.8,L*4/3];
    ctx.drawImage(bird.strips[0][i],...args);
    ctx.globalAlpha=shadow;ctx.drawImage(bird.strips[1][i],...args);ctx.restore()
  }
  function joint([x,y],r,w,angle){
    ctx.save();ctx.translate(x,y);ctx.rotate(angle);ctx.scale(r,w);
    let g=ctx.createRadialGradient(-.36,-.46,.01,0,0,1);
    g.addColorStop(0,'#d7ad84');g.addColorStop(.43,'#a37b5e');g.addColorStop(.84,'#6a4939');g.addColorStop(1,'#52382c99');
    ctx.fillStyle=g;ctx.beginPath();ctx.arc(0,0,1,0,2*PI);ctx.fill();
    ctx.fillStyle='rgba(36,24,18,'+shadow*.43+')';ctx.fill();ctx.restore()
  }
  ctx.save();ctx.lineCap='round';ctx.lineJoin='round';
  if(foot.hY<0)toes();
  bone(K,H,0);bone(H,F,1);
  // Continue the tendons across the bend with no visible socket seam.
  ctx.save();ctx.translate(...H);
  const a=atan2(H[0]-K[0],H[1]-K[1]),b=atan2(F[0]-H[0],F[1]-H[1]);
  const sheen=ctx.createRadialGradient(-.62,0,.1,0,0,2.42);
  sheen.addColorStop(0,shadow>.74?'#82644f':'#a88264');
  sheen.addColorStop(1,'#75503a00');
  ctx.fillStyle=sheen;ctx.fillRect(-3,-3,6,6);
  for(let i=0;i<5;i++){
    const d=-1.52+i*.53;
    ctx.beginPath();ctx.moveTo(d*cos(a)-4.5*sin(a),-d*sin(a)-4.5*cos(a));
    ctx.quadraticCurveTo(d*1.5,-.4,d*cos(b)+3.6*sin(b),-d*sin(b)+3.6*cos(b));
    ctx.strokeStyle=i===1?'#ffdab452':i===4?'#341f1830':'#b7926944';
    ctx.lineWidth=i===1?.4:.29;ctx.stroke()
  }
  ctx.restore();
  // Three forward digits, with a longer central phalanx. Flex only in flight.
  function digit(j){
    const l=j===0?10.6:j===side?7.25:7.95, angle=foot.angle+side*.075+j*.57;
    const x=sin(angle),y=cos(angle),r=j===0?1.12:.9;
    const key=(a,z)=>[fx+x*l*a*cos(foot.pitch),fy*depth-foot.lift+y*l*a*depth*cos(foot.pitch)+l*a*sin(foot.pitch)-z];
    const A=key(.03,1.89),B=key(.36,1.12),C=key(.64,1.33),D=key(.85,.81),E=key(1.07,.21);
    function stroke(a,b,c,width,color,dy=0){
      ctx.beginPath();ctx.moveTo(a[0],a[1]+dy);ctx.quadraticCurveTo(b[0],b[1]+dy,c[0],c[1]+dy);ctx.lineWidth=width;ctx.strokeStyle=color;ctx.stroke()
    }
    const deep=shadow>.72;
    stroke(A,B,C,2.47*r,'#50362a');stroke(B,C,D,2.08*r,'#483128');
    stroke(A,B,C,1.86*r,deep?'#78543e':'#9e7353',-.23);
    stroke(B,C,D,1.5*r,deep?'#775238':'#a47c59',-.22);
    joint(C,1.18*r,.85*r,0);
    stroke(A,B,C,.28*r,deep?'#aa805d':'#d6ae81',-.76);
    const m=key(.98,1);
    stroke(D,m,E,.72*r,'#382724');stroke(D,m,m,.65*r,'#72503a',-.26);
    stroke(D,D,m,.24*r,'#d2a580',-.53)
  }
  
  function toes(){for(const j of foot.hX>0?[1,0,-1]:[-1,0,1])digit(j)}
  if(foot.hY>=0)toes();
  ctx.globalAlpha=.38;joint([fx-.1,F[1]-.23],1.81,1.65,0);
  ctx.restore()
}

// The second chick's tint, applied once to a copy of the chick atlas instead of on every frame.
function tinted(im){
  const c=document.createElement('canvas');c.width=im.width;c.height=im.height;
  const g=c.getContext('2d');
  if(!('filter' in g))return im;
  g.filter='sepia(.09) saturate(1.08)';g.drawImage(im,0,0);
  return c
}

// Movement and foot anchors are in the original 200-unit coordinate system.
const artwork = [
  {size:200, frames:96, toeY:190, paintHeight:170},
  {size:200, frames:96, toeY:190, paintHeight:142}
];


export async function paintEmuFamily(host,course,still,view){
  const [adult,chick,plumes,depth]=await Promise.all([
    image('adult09.webp',2240,2240),image('chicks09.webp',784,728),
    image('tips09.webp',832,112),image('depth09.png',896,1344)
  ]);
  const sprites=[adult,chick],strands=rgba(plumes),depths=depthPlanes(depth),chickTint=tinted(chick);
  let detailed=false,zoomed=false,near,far;
  // The adult's coat is the costly part of a frame: it is painted at most 15 times a second (30 when zoomed in);
  // the frames in between reuse it, while position, bob, sway and legs still move every frame.
  let coat=null,coatAt=-1e9,coatDetailed=null,frameNow=0;
  function turnImage(pose,phase){
    if(!still&&coat&&coatDetailed===detailed&&frameNow-coatAt<(zoomed?30:60))return coat;
    coatAt=frameNow;coatDetailed=detailed;
    return coat=paintCoat(pose,phase);
  }
  function paintCoat(pose,phase){
    if(detailed){
      near ||= makeMotion(adult,224);
      return near(pose,still?null:phase);
    }
    // Quarter-cell headings preserve smooth turns while straight runs reuse the coat.
    far ||= makeMotion(adult,128);
    return far(Math.round(pose*4)%384/4,null);
  }
// Exact periodic response to -base acceleration, d''+2*zeta*wn*d'+wn²*d=-base''.
// The adult sway is .86 sin(phase), the bob is 1.04 cos(2 phase - .2 pi).
// Frequency is expressed in stride units so the slow camera and timeline give identical poses.
function dynamics(card,index){
 const [frequency,damping,gain]=({shoulder:[4.1,.88,.58],back:[3.8,.82,.62],flank:[2.64,.78,.89],belly:[3,.88,.7],rump:[2.18,.73,1]})[card.region]
 const L=card.lines[11][1]-card.lines[0][1],w=frequency*(1+.07*Math.sin(card.id*9))*(106/L)**.33;
 function harmonic(n,A){
   const q=w*w-n*n,r=2*damping*w*n;
   return [A*gain*n*n/Math.hypot(q,r),Math.atan2(r,q)]
 }
 const [l,h]=harmonic(1,.86*3.1),[v,b]=harmonic(2,1.04*3.1)
 return {...card,index,l,h,v,b}
}
const springs=locks.map(dynamics)
function layLocks(buf,W,pose,phase){
 const A=pose*Math.PI/48,C=Math.cos(A),S=Math.sin(A),scale=W/448;
 const base=Math.floor(pose),mix=pose-base,F=base*12544,G=(base+1)%96*12544;

 const lerp=(a,b,t)=>a+(b-a)*t,clamp=x=>Math.min(1,Math.max(0,x));
 function sample(off,x,y){
  const u=x*.25-.5,v=y*.25-.5,i=off+(v|0)*112+(u|0);
  return lerp(lerp(depths[i],depths[i+1],u%1),lerp(depths[i+112],depths[i+113],u%1),v%1)
 }
 for(const p of springs){
   const [x,,z]=p.lines[6];p.depth=z*C-x*S
 }
 springs.sort((a,b)=>a.depth-b.depth)
 for(const p of springs){
   const lateral=phase==null?0:p.l*Math.sin(phase-p.h),heave=phase==null?0:p.v*Math.cos(2*phase-.2*Math.PI-p.b)
   const [rx,,rz]=p.lines[6],side=rx/145,rear=-rz/170;
   const mx=C*(lateral+.43*heave*side)-S*(.52*heave+.35*lateral*side)
   const my=.62*heave+.27*lateral*side;
   const nodes=[]
   for(let j=0;j<12;j++){
     const [x,y,z,dx,dz]=p.lines[j],q=j/11,e=q*q*(1.55-.55*q)
     const u=224+x*C+z*S+mx*e,v=y-36+my*e,d=z*C-x*S
     const spread=C*dx+S*dz,edge=C*dz-S*dx;
     const occ=(lerp(sample(F,u-d*mix*Math.PI/48,v),sample(G,u+d*(1-mix)*Math.PI/48,v),mix)-127)*2
     nodes.push([u*scale,v*scale,spread*scale,d-occ,edge])
   }
   const visible=clamp((p.depth-24)/52);if(!visible||nodes.every(n=>n[3]<-18))continue
   for(let j=0;j<11;j++){
     const a=nodes[j],b=nodes[j+1]
     for(let y=Math.ceil(a[1]-.5);y<b[1]-.5;y++){
       const t=(y+.5-a[1])/(b[1]-a[1]),r=lerp(a[2],b[2],t),half=Math.abs(r),x=lerp(a[0],b[0],t)
       if(half<.35)continue
       const delta=lerp(a[3],b[3],t),edge=lerp(a[4],b[4],t)
       const row=4*(Math.floor((j+t)*111/11)*plumes.width+p.index*32)
       for(let col=Math.ceil(x-half-.5);col<x+half-.5;col++){
         const k=(col+.5-x)/r,idx=4*(y*W+col),occlusion=buf[idx+3]>16?clamp((delta+k*edge+3)/6):1;
         const tx=(1+k)*15.49,i=row+4*(tx|0),f=tx%1
         const alpha=lerp(strands[i+3],strands[i+7],f)/255*visible*occlusion*clamp(half/2)
         if(alpha<=0)continue
         const aa=buf[idx+3]/255*(1-alpha),total=alpha+aa
         for(let c=0;c<3;c++)buf[idx+c]=(buf[idx+c]*aa+alpha*lerp(strands[i+c],strands[i+4+c],f))/total
         buf[idx+3]=255*total
       }
     }
   }
 }
}


function makeMotion(atlas,res=atlas.width/10){
 const src=atlas.width/10,w=res,n=w*w,N=112,scale=w/448,step=Math.PI/48;
 const canvas=document.createElement('canvas');canvas.width=canvas.height=w;
 const ctx=canvas.getContext('2d',{willReadFrequently:true});
 const img=ctx.createImageData(w,w),pixels=new Uint32Array(img.data.buffer);
 const cache=new Map();
 function cell(k){
   if(cache.has(k))return cache.get(k);
   ctx.clearRect(0,0,w,w);ctx.drawImage(atlas,k%10*src,Math.floor(k/10)*src,src,src,0,0,w,w);
   const p=new Uint32Array(ctx.getImageData(0,0,w,w).data.buffer);
   const vel=new Int16Array(n),off=k*N*N;
   const lo=new Int32Array(w),hi=new Int32Array(w);
   for(let y=0;y<w;y++){
     let x=y*w,r=x+w-1;
     while(x<=r&&!p[x])x++;
     while(r>=x&&!p[r])r--;
     lo[y]=Math.max(y*w+1,x-Math.ceil(w*.035));hi[y]=Math.min(y*w+w-2,r+Math.ceil(w*.035));
   }
   for(let row=0;row<w;row++)for(let i=lo[row];i<=hi[row];i++){
     const a=p[i]>>>24;
     if(a<255)p[i]=mix32(0,p[i],a+1)&0xffffff|a<<24;
     const x=Math.max(0,Math.min(N-1.001,(i%w+.5)*N/w-.5)),y=Math.max(0,Math.min(N-1.001,((i/w|0)+.5)*N/w-.5));
     const j=off+(y|0)*N+(x|0),u=x%1,v=y%1;
     const z=((1-u)*depths[j]+u*depths[j+1])*(1-v)+v*((1-u)*depths[j+N]+u*depths[j+N+1]);
     vel[i]=Math.round((z-127)*2*step*scale*256)
   }
   if(cache.size>=4)cache.delete(cache.keys().next().value);
   cache.set(k,{p,vel,lo,hi});return cache.get(k)
 }
 function mix32(a,b,t){
   let u=256-t;
   return ((((a&16711935)*u+(b&16711935)*t)>>>8)&16711935)|
     ((((a>>>8&16711935)*u+(b>>>8&16711935)*t))&0xff00ff00)
 }
 function project(p,v,i,t){
   const j=i-((t*v[i]+32768)>>16);
   const x=(i<<8)-((t*v[j])>>8),k=x>>8;
   return mix32(p[k],p[k+1],x&255)
 }
 let last=-1,lastPhase;
 return function render(pose,phase){
   if(last===pose&&lastPhase===phase)return canvas;
   const k=Math.floor(pose),t=pose-k,a=cell(k),b=cell((k+1)%96);
   const weight=Math.round(t*256);
   pixels.fill(0);
   lastPhase=phase;
   for(let y=0;y<w;y++){const end=Math.max(a.hi[y],b.hi[y]);for(let i=Math.min(a.lo[y],b.lo[y]);i<=end;i++){
     const l=project(a.p,a.vel,i,weight),r=weight===0?l:project(b.p,b.vel,i,weight-256);
     let c=mix32(l,r,weight),alpha=c>>>24;
     if(alpha>0&&alpha<255){
       const f=255/alpha;
       c=alpha<<24|Math.min(255,(c&255)*f)|Math.min(255,(c>>8&255)*f)<<8|Math.min(255,(c>>16&255)*f)<<16
     }
     pixels[i]=c
   }
   }
   layLocks(img.data,w,pose,phase);ctx.putImageData(img,0,0);last=pose;
   return canvas
 }
}

  const ns = 'http://www.w3.org/2000/svg';
  const scene = host.parentNode;
  const sceneDepth = [...scene.children].filter(el=>el.hasAttribute('data-walk-depth'))
    .map(node=>({node,ground:Number(node.dataset.walkDepth)}));
  const foreground = [...scene.children].find(el=>el.classList.contains('deco'));
  const coursePath = document.createElementNS(ns,'path');
  coursePath.setAttribute('d',course);
  coursePath.setAttribute('visibility','hidden');

  host.setAttribute('pointer-events','none');
  host.setAttribute('role','img');
  host.setAttribute('aria-label','Crowned emu and its two chicks walking around the park');
  const total=coursePath.getTotalLength(), tau=Math.PI*2;
  const wrap=(d,length=total)=>((d%length)+length)%length;
  const mix=(a,b,t)=>a+(b-a)*t;
  const smooth=t=>t*t*(3-2*t);

  // Arc-length samples keep speed even on the bends and give each planted foot a world position.
  const count=Math.ceil(total/5);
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
  function courseDirection(d){
    let x=0,y=0;
    for(let i=-3;i<=3;i++){
      const v=tangent(d+i*4),w=4-Math.abs(i);
      x+=w*v.x;y+=w*v.y
    }
    return {x,y}
  }

  function footprint(d, side, width) {
    const p=point(d), h=tangent(d);
    return {x:p.x+side*h.y*width,y:p.y-side*h.x*width*.54};
  }
// Convert the foreshortened map path into ground distance for adult steps.
  const ground=new Float64Array(count+1);
  for(let i=0;i<count;i++){
    const a=route[i],b=route[(i+1)%count];
    ground[i+1]=ground[i]+Math.hypot(a.x-b.x,(a.y-b.y)/.55)
  }
  function metric(d){
    const t=wrap(d)/total*count,i=Math.floor(t);
    return Math.floor(d/total)*ground[count]+mix(ground[i],ground[i+1],t-i)
  }
  function aspect(h){
    const m=Math.hypot(h.x,h.y/.55);
    return {x:h.x/m,y:h.y/(.55*m)}
  }
  function contact(at,side,spread){
    let u=wrap(at,ground[count]),a=0,b=count;
    while(b-a>1){let i=(a+b)>>1;if(ground[i]>u)b=i;else a=i}
    const d=(a+(u-ground[a])/(ground[b]-ground[a]))*total/count;
    const h=aspect(tangent(d)),p=point(d);
    return {x:p.x+side*h.y*spread,y:p.y-side*h.x*spread*.55,angle:Math.atan2(h.x,h.y)}
  }
  function adultStep(bird,d,side){
    const {stride,stance,spread,lift}=bird;
    const at=metric(d),phase=wrap(at+bird.phase+(side===1?stride*.5:0),stride)/stride;
    const site=at+stride*(stance*.5-phase)-4.5;
    const a=contact(site,side,spread),b=contact(site+stride,side,spread);
    const u=Math.max(0,(phase-stance)/(1-stance)),w=smooth(u),s=Math.sin(u*Math.PI);
    const angle=a.angle+w*Math.atan2(Math.sin(b.angle-a.angle),Math.cos(b.angle-a.angle));
    return {x:mix(a.x,b.x,w),y:mix(a.y,b.y,w),angle,hX:Math.sin(angle),hY:Math.cos(angle),
      lift:lift*s**1.24,pitch:s**1.24*(.16+.48*Math.cos(Math.PI*u))}
  }
  const family=[
    {offset:0, stride:52, stance:.61, row:0, height:126, spread:6.9, lift:7.5, phase:9, shadow:29},
    {offset:65, stride:32, stance:.64, row:1, height:43, spread:3.6, lift:4.7, phase:4, shadow:11},
    {offset:109, stride:29, stance:.65, row:1, height:38, spread:3.15, lift:4.1, phase:13, shadow:10},
  ].map((bird,index)=>{
    const node=document.createElementNS(ns,'foreignObject');
    const canvas=document.createElement('canvas');
    const px=bird.row?2:2.25;
    canvas.width=210*px;canvas.height=180*px;
    canvas.style.cssText='display:block;width:210px;height:180px';
    node.setAttribute('width',210);node.setAttribute('height',180);
    node.setAttribute('pointer-events','none');
    node.setAttribute('aria-hidden','true');
    node.dataset.bird=String(index);
    node.append(canvas);host.append(node);
    const ctx=canvas.getContext('2d');
    ctx.setTransform(px,0,0,px,105*px,153*px);
    return {...bird,node,ctx,index,hidden:false,texture:artwork[bird.row]};
  });
  function gait(bird,d,side) {
    const {stride,stance,spread,lift}=bird;
    if(!bird.row)return adultStep(bird,d,side);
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
    if(!bird.row)return paintAdultLeg(ctx,bird,p,direction,foot,side,bob+3.5,mix);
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
  function body(bird, heading, bob, sway, phase) {
    const {ctx,height,texture}=bird;
    const frames=96,pose=wrap(Math.atan2(heading.x,heading.y),tau)/tau*frames;
    const index=Math.round(pose)%96,cell=bird.row?Math.min(index,96-index):index;
    const im=bird.index===2?chickTint:sprites[bird.row],cols=bird.row?7:10,w=im.width/cols,h=im.height/cols;
    const [x,y,W,H,unit]=bird.row?[64,84,280,260,2]:[76,36,448,448,3];
    const factor=height/(texture.paintHeight*unit);
    ctx.save();ctx.translate(sway,bob-height*.23);ctx.rotate(sway*.006);ctx.translate(0,height*.23);
    if(bird.row&&index>48)ctx.scale(-1,1);
    if(!bird.row){
      ctx.drawImage(turnImage(pose,phase),(x-100*unit)*factor,(y-190*unit)*factor,W*factor,H*factor);
    }else ctx.drawImage(im,cell%cols*w,Math.floor(cell/cols)*h,w,h,(x-100*unit)*factor,(y-190*unit)*factor,W*factor,H*factor);
    ctx.restore();
    bird.node.dataset.bearing=String(Math.round(pose*360/frames)%360);
  }
  function putBird(bird,d) {
    const p=point(d), heading=bird.row?tangent(d):aspect(courseDirection(d)), {ctx,node}=bird;
    const phase=((bird.row?d:metric(d))+bird.phase)/bird.stride*tau;
    const bob=bird.row?Math.cos(phase*2)*.65:-3.5+1.04*Math.cos((phase-.1*Math.PI)*2);
    const sway=Math.sin(phase)*(bird.row===0?.86:.44);
    ctx.clearRect(-105,-153,210,180);
    castShadow(ctx,4,2,bird.shadow,bird.shadow*.24,.31);
    const feet=[-1,1].map(side=>({side, p:gait(bird,d,side)})).sort((a,b)=>bird.row?a.p.y-b.p.y:(b.side-a.side)*heading.x);
    for(const foot of feet){
      if(!bird.row){const f=foot.p;ctx.save();ctx.translate(f.x-p.x+4.4*f.hX,f.y-p.y+2.42*f.hY+.72);ctx.rotate(Math.atan2(.55*f.hY,f.hX));castShadow(ctx,0,0,8.4,2.77,.5-.044*f.lift);ctx.restore();continue}
      castShadow(ctx,foot.p.x-p.x,foot.p.y-p.y+1,bird.row===0?7:3.4,bird.row===0?2.2:1.3,
        foot.p.lift>1?.11:.28);
    }
    for(const foot of feet)paintLeg(ctx,bird,p,heading,foot.p,foot.side,bob);
    body(bird,heading,bob,sway,phase);
    node.setAttribute('x',p.x-105);node.setAttribute('y',p.y-153);
    return {bird,p};
  }


  const pace = 72; // Map units per second: about 1 m/s for the 126-unit adult, an ordinary emu walk.
  let distance = total * .47;
  let previousTime = null;
  function draw([left,top,right,bottom]){
    const ordered=[];
    for(const bird of family){
      const d=distance-bird.offset, p=point(d);
      const visible=p.x+105>=left && p.x-105<=right && p.y+27>=top && p.y-153<=bottom;
      if(bird.hidden !== !visible){
        bird.node.style.display=visible?'':'none';
        bird.hidden=!visible;
      }
      if(visible)ordered.push(putBird(bird,d));
    }
    ordered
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
    return ordered.length;
  }

  let deadline=0,onScreen=true;
  // Nothing to draw while the park map is scrolled out of the window (the portrait layout's list).
  const map=host.closest('svg');
  if(map&&!still&&'IntersectionObserver' in window)
    new IntersectionObserver(([e])=>{onScreen=e.isIntersecting;previousTime=null;deadline=0}).observe(map);
  function step(now){
    if(!host.isConnected)return;
    if(!still)requestAnimationFrame(step);
    if(document.hidden||!onScreen||now<deadline)return;
    const camera=view();
    zoomed=camera.zoom>1.45;
    detailed=zoomed || camera.scale>1.35;
    frameNow=now;
    if(previousTime!==null)distance=wrap(distance+pace*Math.min(.15,(now-previousTime)/1000));
    previousTime=now;
    const visible=draw(camera.bounds);
    const interval=visible?(zoomed?1000/60:1000/30):100;      // 60 fps only when zoomed in
    deadline=Math.max(deadline+interval,now+interval*.5);
  }
  if(still){detailed=true;draw([-Infinity,-Infinity,Infinity,Infinity]);}
  else{
    document.addEventListener('visibilitychange',()=>{previousTime=null;deadline=0});
    step(performance.now());
  }
}
