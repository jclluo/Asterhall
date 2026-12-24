const W=1152,H=812, estates=new Map(), site=(x,y,z=0)=>[540+28*(x-y),320+13*(x+y)-z];
function people(k){
 const garden=[[396,605],[660,607],[512,482],[334,515],[725,512],[430,706],[611,704],[815,578],[261,584]];
 return team.map((_,i)=>{
  if(i===1)return site(4.14,13.07,lower?0:92);
  if(i===3)return site(14.25,3.82,lower?0:92);
  if(locs[k][i])return site(...locs[k][i],184);
  if(team.length<=4+garden.length)return garden[i-4];
  const n=team.length-4,cols=Math.ceil(Math.sqrt(n*3)),rows=Math.ceil(n/cols);
  return [140+875*((i-4)%cols)/(cols-1),555+195*Math.floor((i-4)/cols)/Math.max(1,rows-1)]
 })
}
function mansion(k){
 const slot=k+(lower?3:0);if(estates.has(slot))return estates.get(slot);
 const b=document.createElement('canvas');b.width=W;b.height=H;const c=b.getContext('2d'),day=k===1,space=k===2;
 let seed=764;const rand=()=>{seed=seed*48271%2147483647;return seed/2147483647};
 const pick=a=>a[Math.floor(rand()*a.length)];
 const [ink,body,wood,trim,roof,win,accent,floor,grass,seat]=[
 ['#221c38','#703f45','#a65e42','#eaa967','#484478','#ffd48a','#a597fb','#b87951','#2b5856','#856094'],
 ['#314756','#e9b586','#986748','#ffeda3','#428783','#fffae3','#6dd5cb','#cfad7d','#6eab7c','#528a7a'],
 ['#101831','#324067','#536693','#8daaf0','#293570','#82f9ff','#b189ff','#3d4673','#29576f','#754ebe']][k];
 function shade(col,n){return '#'+[1,3,5].map(i=>Math.min(255,Math.max(0,parseInt(col.slice(i,i+2),16)+n)).toString(16).padStart(2,'0')).join('')}
 const P=site;
 function path(points,col,edge=ink,w=1){c.beginPath();for(let a of points)c.lineTo(...a);c.closePath();if(col){c.fillStyle=col;c.fill()}if(edge){c.lineWidth=w;c.strokeStyle=edge;c.stroke()}}
 function ln(a,b,col,w=1){c.beginPath();c.moveTo(...a);c.lineTo(...b);c.strokeStyle=col;c.lineWidth=w;c.stroke()}
 function box(x,y,w,h,col,stroke){c.fillStyle=col;c.fillRect(x,y,w,h);if(stroke){c.strokeStyle=stroke;c.lineWidth=1;c.strokeRect(x,y,w,h)}}
 function circ(x,y,a,b,col,stroke){c.beginPath();c.ellipse(x,y,a,b,0,0,Math.PI*2);if(col){c.fillStyle=col;c.fill()}if(stroke){c.strokeStyle=stroke;c.lineWidth=1;c.stroke()}}
 function glow(x,y,r,col,alpha=.36){c.save();c.globalAlpha=alpha;let g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,col);g.addColorStop(1,col+'00');box(x-r,y-r,r*2,r*2,g);c.restore()}
 const plane=(x,y,w,d,z)=>[P(x,y,z),P(x+w,y,z),P(x+w,y+d,z),P(x,y+d,z)];
 function block(x,y,w,d,z,h,col,s=ink){
  let p=plane(x,y,w,d,z+h),q=plane(x,y,w,d,z);
  path([p[3],p[2],q[2],q[3]],shade(col,-29),s);
  path([p[1],p[2],q[2],q[1]],shade(col,-46),s);path(p,col,s);
  if(h>3){ln(p[1],p[2],shade(col,14));ln(p[3],p[2],shade(col,24))}
 }
 function gardenTree(x,y,z,s=1,flower=false){
  const [u,v]=P(x,y,z);c.save();c.translate(u,v);c.scale(s,s);
  circ(0,0,26,9,'#100f324a');box(-4,-39,8,39,wood,ink);ln([0,-16],[15,-38],ink,3);
  const co=flower?(day?'#f3a29a':space?'#92529e':'#905584'):(day?'#629d4d':space?'#2b7491':'#307269');
  for(let j=0;j<3;j++)for(let i=0;i<3-j;i++){
   let u=(i-(2-j)*.5)*17,v=-30-j*16+rand()*4;
   circ(u,v,18-j*2,16,shade(co,-30),ink);circ(u,v-5,16-j*2,12,co);
   for(let a=0;a<34;a++){let t=rand()*6.28,d=rand()*14;
    box(u+Math.cos(t)*d,v-5+Math.sin(t)*d*.7,3+rand()*2,2,shade(co,pick([-16,10,22,41])))}
   if(flower)for(let a=0;a<5;a++)box(u-10+rand()*20,v-14+rand()*14,3,3,day?'#ffefc4':'#f5adcf')
  }c.restore()
 }
 function flag(u,v,s=1){ln([u,v],[u,v-30*s],ink,2);ln([u+1,v],[u+1,v-30*s],trim);
 path([[u+1,v-28*s],[u+24*s,v-24*s],[u+17*s,v-20*s],[u+23*s,v-15*s],[u+1,v-17*s]],space?accent:day?'#eb7e52':'#c65955');circ(u,v-31*s,2,2,win)}
 function tower(u,v,r,h,domed){
  const base=v-h;
  const ring=(y,R,col)=>{circ(u,y,R,R*.32,col,ink);circ(u,y-3,R,R*.32,col,ink);circ(u,y-4,R-2,R*.32-2,col,trim)};
  box(u-r,base,r*2,h,body,ink);box(u-r,base,r*.23,h,shade(body,-23));box(u+r*.55,base,r*.45,h,shade(body,-34));
  for(let j=1;j<h/9;j++){
   ln([u-r,base+j*9],[u+r,base+j*9],shade(body,-13));for(let i=0;i<4;i++)box(u-r+((j%2)*.5+i)*r*.5,base+j*9,1,8,shade(body,-10))
  }
  for(let t of [-.72,0,.72]){
   const x=u+r*t,y=base+31+(1-Math.abs(t))*10,w=r*(t?.14:.21);
   circ(x,y,w+4,w+4,ink);box(x-w-4,y,w*2+8,31,ink);
   circ(x,y,w,w,win);box(x-w,y,w*2,27,win);
   box(x-1,y-w,2,w+27,wood);box(x-w,y+8,w*2,2,wood);glow(x,y,29,win);
  }
  ring(base+82,r+4,wood);ring(base+6,r+6,wood);ring(base,r+9,roof);
  if(!domed){
   for(let j=0;j<7;j++){
    const R=r*(1.23-j*.155),y=base-j*12;
    path([[u-R,y],[u-R*.62,y-14],[u,y-32],[u+R*.62,y-14],[u+R,y],[u,y+R*.28]],shade(roof,j*3),ink);
    path([[u+R,y],[u+R*.62,y-14],[u,y-32],[u,y+R*.28]],shade(roof,j*3-14),null);
    ln([u-R,y],[u,y+R*.28],shade(roof,39),1.6);
    for(let n=-.79;n<1;n+=.21)ln([u+R*n,y+R*.28*(1-Math.abs(n))],[u+R*n*.8,y-7+R*.24*(1-Math.abs(n))],shade(roof,-13))
   }flag(u,base-100);
  }else{
   const R=r+4;circ(u,base,R,R*.3,roof,ink);c.save();c.beginPath();c.rect(u-R-1,base-R-10,R*2+2,R+10);c.clip();
   for(let i=0;i<5;i++){circ(u,base,R*(1-i*.2),R,shade(roof,i*7),trim)}
   for(let j=0;j<4;j++)circ(u,base-j*R/4,R*Math.sqrt(1-j*j/16),R*.15,null,shade(roof,48));
   c.restore();circ(u,base-R,8,5,wood,ink);flag(u,base-R,1.25);glow(u-14,base-26,36,accent)
  }
 }
 function spire(x,y){
  box(x-48,y-32,96,115,body,ink);
  for(let j=0;j<11;j++)box(x-46,y-28+j*9,92,1,shade(body,-13));
  for(let a of [-43,37]){box(x+a,y-32,6,101,wood,ink);box(x+a+2,y-32,1,101,trim)}
  path([[x-61,y-24],[x,y-80],[x+61,y-24],[x+44,y-21],[x,y-61],[x-44,y-21]],roof,ink,2);
  path([[x-46,y-22],[x,y-62],[x+46,y-22]],body,null);
  ln([x-58,y-24],[x,y-78],trim,1.5);ln([x+58,y-24],[x,y-78],trim,1.5);
  circ(x,y-16,26,26,wood,ink);circ(x,y-16,23,23,win,ink);circ(x,y-16,20,20,'#0000',wood);
  for(let i=0;i<12;i++){let t=i*Math.PI/6;box(x+17*Math.cos(t)-1,y-17+17*Math.sin(t),2,2,ink)}
  ln([x,y-16],[x+1,y-30],ink,2);ln([x,y-16],[x+9,y-10],ink,2);circ(x,y-16,2,2,ink);glow(x,y-16,49,win,.3)
 }
 function rail(x,y,w,d,z){
  let n=Math.ceil((w+d)*2);for(let i=0;i<=n;i++){let t=i/n;
   let a=P(x+w*t,y+d*t,z);ln(a,[a[0],a[1]-17],ink,4);ln(a,[a[0],a[1]-17],wood,2);if(i%3===0){circ(a[0],a[1]-18,3,3,win,ink);glow(a[0],a[1]-18,11,win)}
  }
  for(let h of [4,15]){ln(P(x,y,z+h),P(x+w,y+d,z+h),ink,4);ln(P(x,y,z+h+1),P(x+w,y+d,z+h+1),trim,1.4)}
 }
 function facade(x,y,n,rev){
  const a=(i,h)=>rev?P(x,y+i,h):P(x+i,y,h);
  path([a(0,0),a(n,0),a(n,92),a(0,92)],rev?shade(body,-15):body);
  for(let i=0;i<92;i+=8)ln(a(0,i),a(n,i),shade(body,-22));
  for(let i=0;i<n;i+=1.5){
   let t=i+.77;if(t>n-.32)break;let [u,v]=a(t,50);c.save();c.translate(u,v);c.transform(1,rev?-.46:.46,0,1,0,0);
   circ(0,0,15,21,ink);box(-15,0,30,37,ink);circ(0,0,12,17,win);box(-12,0,24,34,win);
   for(let r of [-5,4])box(r,-14,2,49,wood);for(let h of [1,19])box(-12,h,24,2,wood);
   box(-17,35,34,4,wood,ink);glow(0,7,30,win,.22);c.restore()
  }
  for(let i=0;i<=n;i+=1.5){ln(a(i,2),a(i,90),ink,7);ln(a(i,3),a(i,90),wood,5);ln(a(i,1),a(i,90),trim)}
  ln(a(0,6),a(n,6),wood,6);ln(a(0,87),a(n,87),ink,7);ln(a(0,87),a(n,87),trim,2)
 }
 function wall(x,y,n,rev,books=false){
  const a=(i,h)=>rev?P(x,y+i,h+92):P(x+i,y,h+92);
  function tile(i,w,j,h,col,s){path([a(i,j),a(i+w,j),a(i+w,j+h),a(i,j+h)],col,s||null)}
  tile(0,n,0,85,shade(body,-13),ink);
  for(let i=0;i<n;i+=.37)tile(i,.02,0,85,ink);
  for(let i=0;i<n-.1;i+=1.5){let w=Math.min(1.43,n-i-.08);if(w<.15)continue;
   if(books&&(i<5||rev)){
    tile(i+.05,w,0,75,ink);
    for(let j=1;j<66;j+=14){
     for(let t=i+.1;t<i+w-.14;t+=.136){let h=6+rand()*5;
      tile(t,.112,j,.6+h,pick(['#bb655c','#bb8c4e','#54978c','#7b74b9','#ddd8a5','#466069']));tile(t,.112,j+h-2,1,trim)}
     tile(i,w+.1,j,2,wood)
    }
   }else{
    tile(i+.06,w,19,55,ink);tile(i+.16,w-.2,24,46,space?'#517bbd':day?'#b4dbcc':'#f2a771');
    tile(i+.19,w-.27,48,21,space?'#454596':day?'#d7f9ed':'#ffde95');
    tile(i+w/2,.08,23,48,wood);tile(i+.15,w-.25,45,2,wood);
    glow(...a(i+w/2,50),37,win,.22)
   }
   tile(i,.07,0,85,railColor(),ink)
  }
  ln(a(0,82),a(n,82),ink,8);ln(a(0,83),a(n,83),wood,5);ln(a(0,85),a(n,85),trim,1.5)
 }
 function railColor(){return day?'#a3724d':space?'#303768':'#873f34'}
 function deck(x,y,w,d){
  block(x,y,w,d,84,8,wood);
  for(let yy=y;yy<y+d;yy+=.5)path(plane(x,yy,w,.5,92),shade(floor,pick([-8,0,5])),shade(floor,-23));
 }
 function stairs(x,y,z,dir){
  const edge=(t,bot)=>P(x+dir*t*4.53+(1-dir)*1.215,y+(1-dir)*t*4.53+dir*1.215,z-91*t-12*bot);
  path([edge(0,0),edge(1,0),edge(1,1),edge(0,1)],wood);
  for(let j=0;j<13;j++){
   let xx=x+j*.35*dir,yy=y+j*.35*(1-dir),h=z-j*7;
   block(xx,yy,dir?.35:1.22,dir?1.22:.35,h-9,9,floor);
   if(j%3===0){let a=P(xx+1.21*(1-dir),yy+dir*1.21,h);ln(a,[a[0],a[1]-16],ink,4);ln(a,[a[0],a[1]-16],wood,2);circ(a[0],a[1]-16,2,2,win)}
  }
  const f=t=>P(x+dir*t*4.21+(1-dir)*1.21,y+(1-dir)*4.21*t+dir*1.21,z+16-84*t);
  ln(f(0),f(1),ink,4);ln(f(0),f(1),trim,1.7);
 }
 function gardenLamp(x,y,z=0){
  const [u,v]=P(x,y,z);circ(u,v,5,2,ink);box(u-2,v-27,4,27,ink);box(u-5,v-36,10,11,win,ink);box(u-1,v-36,2,10,wood);path([[u-7,v-35],[u,v-42],[u+7,v-35]],roof);glow(u,v-31,22,win,.58)
 }
 function sofa(x,y){
  block(x,y,3.5,1.5,93,12,seat);block(x,y+1.15,3.5,.35,105,16,shade(seat,8));
  for(let j=0;j<3;j++)block(x+.25+j,y+.11,.95,.93,103,5,shade(seat,36));
  for(let a of [0,3.19])block(x+a,y,.31,1.4,99,15,seat);
  block(x+.43,y+.58,.55,.49,108,7,'#ed9c6e');block(x+2.35,y+.58,.55,.49,108,7,'#c1aae8')
 }
 function table(x,y,z,w,d,kind){
  for(let i of [.16,w-.28])for(let j of [.08,d-.29])block(x+i,y+j,.12,.14,z,14,wood);
  block(x,y,w,d,z+14,4,shade(floor,24));path(plane(x+.12,y+.12,w-.24,d-.24,z+18),kind===0?'#c4a0a1':space?'#7281bd':'#f5dfbe',wood);
  if(!kind){
   for(let a=0;a<3;a++)block(x+.22,y+.2,.66,.46,z+18+a*3,3,['#445f93','#da8456','#63917a'][a]);
   block(x+1.14,y+.52,.62,.48,z+18,2,ink);block(x+1.11,y+.5,.61,.48,z+20,1,'#fcedcd');
  }else{
   for(let j=.44;j<w;j+=1.1)for(let a of [.28,d-.27]){let [u,v]=P(x+j,y+a,z+18);circ(u,v,10,4,'#fffdee',wood);circ(u,v,6,2.5,'#ed9e5f');box(u+8,v-8,5,6,win,wood)}
   let [u,v]=P(x+w/2,y+d/2,z+18);box(u-4,v-14,8,15,accent,ink);for(let j=0;j<12;j++)circ(u-10+rand()*20,v-15-rand()*14,3,3,pick(['#fa97af','#ffffff',win]))
  }
 }
 // Low garden terraces and illuminated paths
 for(let [x,y,w,d] of [[-.8,7,9.3,10.5],[10.5,-.8,9,9.3],[7.9,6.8,10.2,10.6],[6.5,15.2,6.5,3.42],[16.6,6.25,3.56,5.4]]){
  block(x,y,w,d,-23,19,ink);block(x,y,w,d,-6,6,grass);
  for(let j=0;j<130;j++){let [u,v]=P(x+rand()*w,y+rand()*d);box(u,v,2,1,pick([shade(grass,25),shade(grass,-11),shade(grass,15)]))}
 }
 for(let x=8;x<=17;x+=.53)for(let y=7;y<17;y+=.53){
  if(x>16.2&&y>14.5||x<10.3&&y>13.8||x>16.8&&y<11)continue;
  path(plane(x,y,.515,.515,1),shade(day?'#dcb68e':space?'#364667':'#79617a',pick([-8,-4,0,4,8])),ink,.45)
 }
 for(let i=0;i<11;i++){
  const pos=[[-.31,14.42],[-.3,12.52],[-.35,11.22],[.84,16.66],[1.98,16.68],[18.86,.42],[18.74,1.75],[18.58,3.54],[18.84,5.33],[19.53,7.44],[18.75,9.24]][i];
  gardenTree(...pos,0,1.43+rand()*.65,i%4===2)
 }
 // Twin towers and clock gable form a stepped skyline
 if(lower){
  tower(161,475,48,247,space);tower(950,492,55,248,!space);
  for(let [x,y,w,h] of [[161,363,48,118],[950,386,55,114]]){
   box(x-w,y,2*w,h,shade(body,-13),ink);
   for(let j=0;j<12;j++){box(x-w,y+j*9,w*2,1,shade(body,-31));for(let i=0;i<5;i++)box(x-w+(i+j%2*.5)*w*.4,y+j*9,1,9,shade(body,-31))}
   for(let j=-1;j<2;j++){circ(x+j*28,y+21,9,10,win,ink);box(x+j*28-9,y+20,18,26,win,ink);box(x+j*28-1,y+12,2,34,wood)}
   for(let j of [0,52]){box(x-w-2,y+j,w*2+4,5,wood,ink);box(x-w,y+j,w*2,1,trim)}
  }
 }else{tower(161,361,48,133,space);tower(950,389,55,145,!space)}
 spire(540,92);
 for(let [x,y,d] of [[283,232,1],[797,222,-1]]){
  path([[x-13*d,y+47],[x+143*d,y-28],[x+151*d,y-110],[x-14*d,y-38]],roof,ink,2);
  for(let n=0;n<8;n++)ln([x-12*d,y-38+n*11],[x+150*d,y-110+n*11],shade(roof,29),1.5)
 }
 block(0,0,11,9,0,179,body);facade(0,9,11,false);facade(11,0,9,true);
 for(let layer of room(k))if(typeof layer!=='number')c.drawImage(layer,258,38);
 circ(540,66,21,21,wood,ink);circ(540,66,17,17,win,ink);
 for(let a=0;a<12;a++){let t=a*Math.PI/6;box(539+Math.cos(t)*14,65+Math.sin(t)*14,2,2,ink)}
 ln([540,66],[538,55],ink,2);ln([540,66],[549,62],ink,2);glow(540,66,26,win,.2)
 function downstairs(){
  // Removing the two upper wings exposes the garden-level rooms.
  c.save();c.translate(0,92);
  deck(0,9,8,7);deck(11,0,7,7);
  wall(0,9,7,true);wall(0,9,8,false);wall(11,0,7,true);wall(11,0,7,false);
  const marble=space?'#607dc6':'#c58962';
  path(plane(.74,10,6.43,5.48,92.4),space?'#463787':'#863b4b',trim,2);
  path(plane(1.01,10.27,5.88,4.94,92.5),null,trim);
  for(let t=0;t<3;t++)circ(...P(3.9,12.72,93),66-t*6,31-t*3,null,trim);
  for(let a of [.55,6.5]){
   block(a,9.46,.92,.91,92,51,ink);
   let [x,y]=P(a+.5,10.37,113);c.save();c.translate(x,y);c.transform(1,.46,0,1,0,0);
   for(let r of [10,7,4])circ(0,0,r,r,shade(roof,-3*r),wood);
   circ(0,-17,5,5,wood,trim);circ(0,-17,2,2,ink);c.restore();
  }
  // Upright piano, stool and score
  block(1.92,9.37,3.33,.72,93,41,ink);block(1.87,9.32,3.45,.84,134,4,roof);
  block(1.89,10.02,3.4,.48,113,5,ink);
  for(let j=0;j<22;j++)block(1.96+j*.145,10.11,.139,.41,118,2,'#fff5cb');
  for(let j=0;j<21;j++)if(![2,6].includes(j%7))block(2.06+j*.145,10.09,.075,.22,120,2,ink);
  block(2.99,10.84,1.1,.47,92,10,seat);
  for(let j=0;j<2;j++){let x=3.14+j*.54;path([P(x,10.07,124),P(x+.5,10.07,124),P(x+.5,10.03,139),P(x,10.03,139)],'#fff6de',ink);
   for(let t=0;t<4;t++)ln(P(x+.07,10.07,128+t*2.3),P(x+.42,10.07,128+t*2.3),wood,.7)}
  for(let j=0;j<3;j++){let [x,y]=P(.3,10.8+j*1.74,145);circ(x,y,18,18,ink,trim);circ(x,y,14,14,null,roof);circ(x,y,10,10,null,roof);circ(x,y,6,6,[accent,trim,seat][j]);circ(x,y,1.5,1.5,ink)}
  sofa(1.15,14.24);table(5.21,12.54,92,1.96,1.2,0);
  gardenLamp(1,13.47,92);gardenTree(6.82,14.75,92,.86,true);
  // Aquarium with arched glass, reef plants and shoals
  const p=(a,h)=>P(a,.56,h+92);
  block(11.25,.01,6.46,.53,92,71,roof);
  for(let j=0;j<60;j++)path([p(11.4,7+j),p(17.56,7+j),p(17.56,8.4+j),p(11.4,8.4+j)],shade('#12658b',j-23),null);
  for(let j=0;j<5;j++){let x=11.6+1.2*j;path([p(x,66),p(x+.46,66),p(x+.8,8),p(x+.13,8)],'#90fffd22',null)}
  for(let j=0;j<105;j++){
   let a=11.46+rand()*6;let [u,v]=p(a,11+rand()*9);ln([u,v],[u+2,v-5-rand()*8],pick(['#6ffbd4','#f99282','#4186b4','#89d878']),1.6);
   let [bx,by]=p(a,12+rand()*49);circ(bx,by,.6,.6,'#caf6fa')
  }
  for(let j=0;j<13;j++){let [u,v]=p(11.67+rand()*5.5,28+rand()*28),col=pick([win,'#ff965c','#c3faff']);circ(u,v,4,2,col);path([[u-3,v],[u-7,v-3],[u-7,v+3]],col,null);box(u+2,v-1,1,1,ink)}
  for(let x of [11.36,13.45,15.56,17.56])ln(p(x,7),p(x,68),ink,2.6);
  glow(...p(14.1,42),89,'#44edfe',.3);
  block(11.24,.01,6.53,.6,161,4,marble);block(11.21,.01,6.63,.79,92,8,marble);
  for(let j=0;j<3;j++)path(plane(12.31+j*.12,1.82+j*.12,4.94-.24*j,4.6-.24*j,92.5),j===0?'#398597':null,'#8acccd');
  for(let j=0;j<4;j++)gardenTree(11.85,2.12+j*1.17,92,.6+j*.1,j%2===0);
  sofa(13.15,5.28);gardenLamp(17.17,4.99,92);
  for(let j=0;j<3;j++){let [u,v]=P(16.25,2.62,92);circ(u,v-j*4,26,13,j===2?trim:wood,ink);
   if(j===2){circ(u,v-9,21,10,'#5ab7b7',ink);for(let z=0;z<6;z++)circ(u-13+rand()*26,v-13+rand()*9,4,2,'#96d299')}}
  c.restore();
 }

 if(lower){
  c.save();c.translate(0,-88);facade(0,9,11,false);facade(11,0,9,true);c.restore();
  downstairs()
 }else{
 facade(0,16,8,false);facade(8,9,7,true);facade(11,7,7,false);facade(18,0,7,true);
 deck(0,9,8,7);deck(11,0,7,7);deck(8,9,3,2);deck(11,7,1.5,2);
 wall(0,9,7,true,true);wall(0,9,8,false,true);wall(11,0,7,true);wall(11,0,7,false);
 for(let t of [0,1]){
 const pp=(a,h)=>t?P(11,8.94-a,h):P(10.94-a,9,h);
 function door(a,b,z,h,col){path([pp(a,z),pp(b,z),pp(b,z+h),pp(a,z+h)],col)}
 door(0,1.35,92,67,wood);door(.1,1.25,92,64,ink);
 for(let j of [.13,.7]){door(j,j+.5,94,60,body);door(j+.06,j+.44,119,30,win);ln(pp(j+.26,119),pp(j+.26,149),ink);ln(pp(j,133),pp(j+.5,133),wood,2);circ(...pp(j+.12,114),1.8,1.8,trim)}
 }
 gardenLamp(8.58,10.02,92);
 // West library
 for(let j of [0,.14,.22])path(plane(1.17+j,10.56+j,5.61-j*2,4.53-j*2,93),j?null:seat,j?trim:ink);
 for(let a of [1.12,5.57]){block(a,9.48,1.32,.86,92,15,wood);gardenLamp(a+.52,9.88,107)}
 sofa(1.52,14.02);table(1.6,11.46,93,2.09,1.22,0);gardenTree(.81,15.04,92,.62,true);
 block(.58,10.92,.86,2.76,92,19,wood);for(let j=0;j<8;j++)block(.68,11.08+j*.28,.6,.23,111,5+rand()*9,pick([accent,trim,seat]));
 rail(0,16,7.98,0,92);rail(8,13.54,0,2.46,92);stairs(6.77,9,184,0);
 // East cafe
 block(11.25,.22,6.4,1.02,92,19,wood);block(11.14,.16,6.63,1.12,111,4,floor);
 for(let a=0;a<11;a++){let [u,v]=P(11.6+a*.54,.62,115);box(u-5,v-11,10,12,pick([trim,seat,win]),ink);box(u-3,v-14,6,4,wood,ink)}
 block(11.3,1.97,.96,3.96,92,18,wood);block(11.27,1.9,1.01,4.11,110,4,trim);
 block(11.33,2.08,.87,1.12,115,23,shade(roof,12));block(11.88,2.2,.34,.86,119,10,ink);block(11.55,2.05,.61,1.12,131,6,seat); for(let j of [2.28,2.61]){let [u,v]=P(12.2,j,119);box(u-4,v-6,9,6,win,ink)}
 for(let j=0;j<3;j++){let [u,v]=P(12.91,2.16+j*1.39,92);box(u-3,v-16,6,16,wood,ink);circ(u,v-15,11,5,seat,ink)}
 for(let j=0;j<3;j++)block(14.61+j*.94,5.86,.69,.65,92,11,seat);
 table(14.37,4.15,92,3.07,1.55,1);gardenTree(17.32,1.7,92,.92,true);
 gardenLamp(16.48,2.42,92);rail(12.51,7,5.49,0,92);rail(18,0,0,7,92);
 rail(8,11,2.99,0,92);stairs(11,7.76,92,1);
}
 // Courtyard pool with a tiered fountain
 const [fx,fy]=P(12.57,13.11,1);
 for(let j=0;j<4;j++)circ(fx,fy-j*3,91-j*3.1,40-j*1.4,j===3?'#338c9b':j===1?trim:wood,ink);
 for(let n=0;n<36;n++){let t=rand()*Math.PI*2,r=rand()*74;box(fx+Math.sin(t)*r,fy-9+Math.cos(t)*r*.41,rand()*8,1,pick(['#a0f3e6','#7ad2db','#74bfd9']))}
 for(let j=0;j<2;j++){
  let u=fx,v=fy-12-j*31;box(u-6,v-31,12,28,trim,ink);circ(u,v-23,36-13*j,12,wood,ink);circ(u,v-27,37-13*j,12,trim,ink);circ(u,v-28,32-13*j,9,'#53c7ca',ink);
  for(let i=0;i<5;i++){let t=i*.67,r=30-j*11;let x=u+Math.cos(t)*r,y=v-28+Math.sin(t)*9;ln([x,y],[x+(x-u)*.12,y+22],'#9efffe',1.7)}
 }
 circ(fx,fy-80,8,8,win,ink);glow(fx,fy-80,28,win,.62);
 for(let pos of [[6.6,16.77],[8.5,16.52],[10.52,17.67],[16.57,15.48],[16.75,14.83],[17.22,12.76],[18.38,10.33],[4.66,16.5],[18.84,6.44]])gardenTree(...pos,0,(lower?.59:.87)+rand()*.48,rand()>.45);
 for(let t of [[3.42,16.66],[7.43,17.11],[9.78,17.76],[12.48,17.88],[16.21,13.26],[18.3,8.45],[16.28,8.23],[15.18,10.04]])gardenLamp(...t);
 for(let j=0;j<6;j++)block(12.14+j*.36,16.23, .36,1.18,-21,22-j*2,wood);
 estates.set(slot,b);return b
}
function paintHouse(canvas,k,frame,sel){
 const c=canvas.getContext('2d');c.clearRect(0,0,W,H);c.imageSmoothingEnabled=false;c.drawImage(mansion(k),0,0);
 people(k).forEach(([x,y],i)=>{
  c.fillStyle='#0f0e3f65';c.beginPath();c.ellipse(x,y,23,9,0,0,7);c.fill();
  if(i===sel){c.strokeStyle=team[i].tint;c.lineWidth=2;c.stroke()}
  c.drawImage(doll(i,(frame+i*2)%8,team[i].working?'work':team[i].sprite==='sun'?'read':'idle'),Math.round(x)-34,Math.round(y)-70,68,73);
 });
 for(let j=0;j<21;j++){let x=524+Math.sin(j*2.1)*65,y=612+Math.cos(j*2)*22;
  c.fillStyle=(frame+j)%6<2?'#fafff9':'#97fffe';c.fillRect(x,y+((frame+j)%6),2,1.5)}
}
