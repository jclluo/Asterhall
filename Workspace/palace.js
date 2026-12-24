'use strict';
// The palace in section. Every room stands for one part of the workspace.
// Geometry is in stage units; the hall scales the stage to the window.
const palace=(()=>{
 const STAGE={x:112,y:36,w:1376,h:846},GROUND=800,TAU=Math.PI*2;
 const rooms={
  observatory:{name:say('Observatory'),x:612,y:92,w:376,h:270,floor:362,col:'C',span:[676,950]},
  council:{name:say('Council'),x:560,y:380,w:480,h:206,floor:586,col:'C',span:[640,960]},
  salon:{name:say('Salon'),x:560,y:604,w:480,h:196,floor:800,col:'C',span:[622,978]},
  archive:{name:say('Archive'),x:196,y:404,w:322,h:182,floor:586,col:'L',span:[250,464]},
  workshop:{name:say('Workshop'),x:196,y:604,w:322,h:196,floor:800,col:'L',span:[246,470]},
  post:{name:say('Post room'),x:1082,y:404,w:322,h:182,floor:586,col:'R',span:[1132,1350]},
  gate:{name:say('Gatehouse'),x:1082,y:604,w:322,h:196,floor:800,col:'R',span:[1128,1330]}
 };
 const LIFT={L:539,R:1061},STAIR=648,DOOR={x:1352,y:752};
 const skies={
  night:{sky:['#0d1230','#1d2656','#40407f','#7c5f97'],star:1,moon:['#fffbe9','#f3dfb4'],halo:'#cfc8ff',ridge:['#3a3b72','#2a2c5c','#1d2047'],water:['#1b2150','#0c1030'],
   stone:'#2c2d57',stoneLit:'#3d3d70',roof:['#38437c','#232a58'],frame:'#13152f',light:'#ffd99b',glow:'#ffc97c',tree:'#141a3c'},
  dusk:{sky:['#20235a','#5a478c','#c8749a','#ffc08f'],star:.45,moon:['#fff6dc','#ffcf9c'],halo:'#ffd9c2',ridge:['#8a5f94','#5f4a80','#3b3465'],water:['#6a4b7e','#241f4a'],
   stone:'#4a3a66',stoneLit:'#64507e',roof:['#4d4682','#2f2c5c'],frame:'#1b1838',light:'#ffe0a6',glow:'#ffbe78',tree:'#272349'},
  day:{sky:['#5fa9cf','#9ad4de','#dbeedd','#fbe9c4'],star:0,moon:['#fffef4','#ffe39a'],halo:'#fff6d0',ridge:['#9cc3bd','#74a59f','#4f8583'],water:['#7fc0c2','#2f6c7c'],
   stone:'#a79482',stoneLit:'#c9b69c',roof:['#4b7f8c','#2f5a6c'],frame:'#2b2b45',light:'#fff0c4',glow:'#ffe2a3',tree:'#2f5e58'},
  station:{sky:['#04081e','#0c2147','#1f5f88','#8fdcea'],star:1.25,moon:['#eafcff','#8fc4f1'],halo:'#a8ecff',ridge:['#27557a','#1c3b60','#132a49'],water:['#17466a','#071b38'],
   stone:'#213a5c',stoneLit:'#2f5278',roof:['#2f6489','#1a3b5c'],frame:'#0a1730',light:'#c9f4ff',glow:'#8fe0ff',tree:'#0f2745'}
 };
 const brass='#d9b679',gold='#f6dca6',deep='#7d6248';

 function kit(c){
  const tint=(y0,y1,...cols)=>{const g=c.createLinearGradient(0,y0,0,y1);cols.forEach((v,i)=>g.addColorStop(cols.length>1?i/(cols.length-1):0,v));return g};
  const side=(x0,x1,...cols)=>{const g=c.createLinearGradient(x0,0,x1,0);cols.forEach((v,i)=>g.addColorStop(i/(cols.length-1),v));return g};
  const box=(x,y,w,h,f)=>{c.fillStyle=f;c.fillRect(x,y,w,h)};
  const round=(x,y,w,h,r,f,s,l=1)=>{c.beginPath();c.roundRect(x,y,w,h,r);if(f){c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=l;c.stroke()}};
  const poly=(pts,f,s,l=1)=>{c.beginPath();pts.forEach(p=>c.lineTo(p[0],p[1]));if(f){c.closePath();c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=l;c.stroke()}};
  const oval=(x,y,a,b,f,s,l=1)=>{c.beginPath();c.ellipse(x,y,Math.max(.1,a),Math.max(.1,b),0,0,TAU);if(f){c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=l;c.stroke()}};
  const curve=(d,s,l=1,f)=>{const p=new Path2D(d);if(f){c.fillStyle=f;c.fill(p)}if(s){c.strokeStyle=s;c.lineWidth=l;c.stroke(p)}};
  const haze=(x,y,a,b,col)=>{c.save();c.translate(x,y);c.scale(a,b);const g=c.createRadialGradient(0,0,0,0,0,1);g.addColorStop(0,col);g.addColorStop(1,col.slice(0,7)+'00');c.fillStyle=g;c.fillRect(-1,-1,2,2);c.restore()};
  const star=(x,y,r,f)=>poly([[x,y-r*1.6],[x+r*.26,y-r*.3],[x+r,y],[x+r*.26,y+r*.3],[x,y+r*1.6],[x-r*.26,y+r*.3],[x-r,y],[x-r*.26,y-r*.3]],f);
  const arch=(x,y,w,h)=>{c.beginPath();c.moveTo(x,y+h);c.lineTo(x,y+w/2);c.arc(x+w/2,y+w/2,w/2,Math.PI,0);c.lineTo(x+w,y+h);c.closePath()};
  return {tint,side,box,round,poly,oval,curve,haze,star,arch}
 }

 function scene(c,view,sky,tone){
  const k=looks.sky(sky,skies[sky]),K=kit(c),{tint,side,box,round,poly,oval,curve,haze,star,arch}=K;
  const {x0,y0,x1,y1}=view,W=x1-x0;
  let seed=9173;const rnd=()=>((seed=seed*16807%2147483647)/2147483647),span=(a,b)=>a+(b-a)*rnd();
  // Sky
  box(x0,y0,W,GROUND-y0+4,tint(y0,GROUND,...k.sky));
  if(k.star)for(let i=0;i<620;i++){
   const x=span(x0,x1),y=y0+(GROUND-y0)*rnd()**1.45,r=.4+rnd()**6*1.7;
   c.globalAlpha=Math.min(1,(.25+rnd()*.7)*k.star*(1-(y-y0)/(GROUND-y0)*.8));
   if(r>1.62)star(x,y,r*2.1,'#fff7dc');else oval(x,y,r,r,'#fffbe8');
  }
  c.globalAlpha=1;
  if(k.star>.6){
   // One brass constellation on the quiet side of the sky.
   const pts=[[262,246],[316,200],[378,222],[420,170],[494,192],[478,264],[378,222]];
   c.globalAlpha=.5;poly(pts,null,gold,.9);c.globalAlpha=1;pts.forEach(([x,y],i)=>star(x,y,i%3?3:4.6,gold));
  }
  const mx=1236,my=182,mr=62;
  haze(mx,my,300,270,k.halo+(sky==='day'?'b0':'5c'));
  for(const [r,a] of [[1.7,'38'],[1.42,'55'],[1.18,'80']])oval(mx,my,mr*r,mr*r,null,'#ffe9c0'+a,1);
  oval(mx,my,mr,mr,tint(my-mr,my+mr,...k.moon));
  if(sky!=='day'){
   c.save();c.beginPath();c.arc(mx,my,mr,0,TAU);c.clip();
   for(let i=0;i<26;i++){const a=rnd()*TAU,t=rnd()*.86;oval(mx+mr*t*Math.cos(a),my+mr*t*Math.sin(a),span(2,9),span(2,6),'#b98a6a1e')}
   oval(mx-26,my+8,mr*1.02,mr*1.02,null,'#ffffff30',3);c.restore();
  }
  if(sky==='station'){c.save();c.translate(mx,my);c.rotate(-.3);oval(0,0,mr*2.1,mr*.3,null,'#d9f6ffb8',5);oval(0,0,mr*2.35,mr*.36,null,'#ffffff80',1);c.restore()}
  for(let j=0;j<11;j++){
   const x=span(x0,x1),y=span(150,430),a=span(60,190);
   for(let i=0;i<14;i++){const t=rnd()*2-1;oval(x+t*a,y+rnd()*8,a*span(.12,.32),(1-Math.abs(t))*span(1,8)+.6,sky==='day'?'#ffffff38':'#ffeede14')}
  }
  // Ridges and a far town
  k.ridge.forEach((col,j)=>{
   const pts=[[x0,GROUND+4]];
   for(let i=0;i<=90;i++){const x=x0+W*i/90;pts.push([x,GROUND-196+j*56-26*Math.sin(i*.19+j*2)-17*Math.sin(i*.43+j)-rnd()*6])}
   poly([...pts,[x1,GROUND+4]],col);
   if(j===1)for(let i=0;i<64;i++){
    const x=span(x0,x1),w=span(8,24),y=GROUND-span(64,128);
    box(x,y,w,GROUND-y,k.ridge[2]);poly([[x-1,y],[x+w/2,y-span(4,16)],[x+w+1,y]],k.ridge[2]);
    for(let v=y+6;v<GROUND-70;v+=8)for(let u=x+3;u<x+w-3;u+=5)if(rnd()>.62)box(u,v,1.8,2.6,k.light+'b0');
   }
  });
  haze(800,GROUND,900,150,k.halo+(sky==='day'?'70':'30'));
  // Garden
  const cypress=(x,h,w)=>{curve(`M${x} ${GROUND-h} C${x+w} ${GROUND-h*.55} ${x+w} ${GROUND-h*.12} ${x+w*.3} ${GROUND} L${x-w*.3} ${GROUND} C${x-w} ${GROUND-h*.12} ${x-w} ${GROUND-h*.55} ${x} ${GROUND-h}Z`,'#ffffff12',1,tint(GROUND-h,GROUND,k.tree,k.frame))};
  for(const s of [-1,1])for(let i=0;i<Math.ceil((W/2)/52);i++){const x=800+s*(706+i*50+rnd()*18);if(x>x0-40&&x<x1+40)cypress(x,span(96,226),span(15,25))}
  for(const s of [-1,1])for(let i=0;i<9;i++){const x=800+s*(690+i*46);oval(x,GROUND-6,span(26,40),span(15,30),k.tree)}

  // --- Building shell
  const cut=k.frame,trim=brass;
  // Turrets
  for(const s of [-1,1]){
   const x=800+s*636,w=52;
   box(x-w/2,392,w,GROUND-392,side(x-w/2,x+w/2,...(s<0?[k.stoneLit,k.stone]:[k.stone,k.stoneLit])));
   for(let y=430;y<GROUND-40;y+=92){arch(x-8,y,16,38);c.fillStyle=tint(y,y+38,k.light,k.glow);c.fill();c.strokeStyle=cut;c.lineWidth=2.4;c.stroke();box(x-.8,y,1.6,38,cut);haze(x,y+18,34,40,k.glow+'40')}
   for(const y of [500,592,684,776])box(x-w/2-2,y,w+4,4,cut);
   box(x-w/2-6,386,w+12,10,cut);box(x-w/2-6,386,w+12,2,trim);
   curve(`M${x-36} 387 Q${x-13} 340 ${x} 262 Q${x+13} 340 ${x+36} 387Z`,null,1,side(x-36,x+36,k.roof[0],k.roof[1]));
   for(let i=1;i<5;i++){const y=387-i*23,r=36*(1-i*.19);curve(`M${x-r} ${y} Q${x} ${y+7} ${x+r} ${y}`,'#ffffff1f',1)}
   box(x-1,226,2,38,trim);oval(x,262,4,4,gold);
   poly([[x+1,228],[x+34,234],[x+24,241],[x+34,249],[x+1,250]],tone,'#0003');
  }
  // Wings
  for(const [x,flip] of [[180,1],[1066,-1]]){
   const w=354,x2=x+w;
   box(x,392,w,GROUND-392,k.stone);
   poly([[x-10,394],[x+26,318],[x2-26,318],[x2+10,394]],tint(318,394,...k.roof));
   for(let j=0;j<5;j++)for(let i=0;i<26;i++){const y=330+j*14,inset=26-(y-318)*.45,u=x+inset+i*(w-inset*2)/25;curve(`M${u-6} ${y} Q${u} ${y+7} ${u+6} ${y}`,'#ffffff16',1)}
   box(x+22,314,w-44,5,cut);box(x+22,314,w-44,1.6,trim);
   for(let i=0;i<9;i++){const u=x+40+i*(w-80)/8;box(u-.7,304,1.4,11,trim);oval(u,303,2.2,2.2,gold)}
   for(let i=0;i<3;i++){
    const u=x+76+i*101;
    poly([[u-20,352],[u,334],[u+20,352]],cut);box(u-15,352,30,33,cut);arch(u-9,355,18,28);c.fillStyle=tint(355,383,k.light,k.glow);c.fill();box(u-.8,355,1.6,28,cut);haze(u,368,40,34,k.glow+'38');
   }
   box(x-10,392,w+20,9,cut);box(x-10,392,w+20,1.8,trim);
  }
  // Centre block, terrace and dome
  box(534,372,532,GROUND-372,k.stone);
  oval(800,232,206,166,side(594,1006,k.stoneLit,k.stone,k.frame));
  for(let i=-4;i<=4;i++)if(i)curve(`M${800+i*48} 232 Q${800+i*40} 104 800 68`,'#ffffff14',1.3);
  box(592,226,416,146,k.stone);box(588,220,424,10,cut);box(588,220,424,1.8,trim);
  box(788,48,24,26,cut);oval(800,48,13,8,cut);box(799,18,2,28,trim);star(800,18,8,gold);
  for(const [a,b] of [[536,592],[1008,1064]]){
   box(a,350,b-a,4,cut);box(a,350,b-a,1.4,trim);
   for(let x=a+4;x<b-3;x+=8)curve(`M${x} 372 q-3 -9 0 -18`,k.stoneLit,2.4);
  }
  box(528,370,544,10,cut);box(528,370,544,1.8,trim);

  // Section cut: the dark frame every room sits in
  for(const [key,r] of Object.entries(rooms))if(key!=='observatory')box(r.x-9,r.y-9,r.w+18,r.h+18,cut);
  oval(800,236,194,152,cut);box(604,228,392,152,cut);

  // --- Rooms
  const within=(r,fn)=>{c.save();c.beginPath();c.rect(r.x,r.y,r.w,r.h);c.clip();c.translate(r.x,r.y);fn(r.w,r.h);c.restore()};
  const pane=(x,y,w,h,mull=2)=>{
   c.save();arch(x,y,w,h);c.clip();box(x,y,w,h,tint(y-10,y+h+30,...k.sky));
   if(k.star)for(let i=0;i<w*h/160;i++)oval(x+rnd()*w,y+rnd()*h*.7,.8,.8,'#fffbe8a0');
   c.restore();arch(x,y,w,h);c.strokeStyle=trim;c.lineWidth=2.6;c.stroke();
   for(let i=1;i<=mull;i++)box(x+i*w/(mull+1)-.8,y+3,1.6,h-3,cut);
   for(const t of [.38,.68])box(x,y+h*t,w,1.6,cut);
   box(x-5,y+h,w+10,4,trim);box(x-5,y+h+3,w+10,2,cut);
  };
  const boards=(w,h,a,b,d=13)=>{box(0,h-d,w,d,tint(h-d,h,a,b));box(0,h-d,w,1.4,gold+'b0');for(let x=14;x<w;x+=31)box(x,h-d+2,1,d,'#00000030')};
  const panels=(w,h,y,col,step=40)=>{box(0,y,w,h-y,col);box(0,y,w,2,trim);for(let x=8;x<w-10;x+=step)round(x,y+9,step-12,h-y-30,2,null,'#ffffff1c',1)};
  const books=(x,y,w,h,rows,hue)=>{
   box(x,y,w,h,'#17142b');
   const step=h/rows;
   for(let j=0;j<rows;j++){
    for(let u=x+3;u<x+w-5;){const b=span(3.4,8),a=step*span(.5,.82),col=hue[Math.floor(rnd()*hue.length)];if(rnd()>.93){u+=b*2;continue}box(u,y+step*(j+1)-a-3,b-.8,a,col);box(u,y+step*(j+1)-a+1,b-.8,1.2,'#ffe3a980');u+=b}
    box(x,y+step*(j+1)-3,w,3,deep);box(x,y+step*(j+1)-3,w,1,gold+'90');
   }
   round(x-3,y-4,w+6,h+6,2,null,trim,2.4);
  };
  const lamp=(x,y,h=26,col=k.light)=>{box(x-.7,y-h,1.4,h,trim);poly([[x-9,y+5],[x-5,y-6],[x+5,y-6],[x+9,y+5]],gold);oval(x,y+6,4,3,'#fffbe0');haze(x,y+14,78,70,k.glow+'58')};
  const plant=(x,y,s=1)=>{
   for(let i=0;i<9;i++){const a=(i-4)*.32,h=span(24,46)*s;curve(`M${x} ${y-14*s} q${Math.sin(a)*h*.4} ${-h*.7} ${Math.sin(a)*h} ${-h*.82}`,i%2?'#4f8f7d':'#38705f',3.4*s)}
   poly([[x-9*s,y-15*s],[x+9*s,y-15*s],[x+7*s,y],[x-7*s,y]],'#a8694c');box(x-10*s,y-16*s,20*s,3*s,trim);
  };
  const spines=['#8d4f49','#c0855a','#3f6d74','#59527f','#a76a72','#d1b27a','#33506f'];

  within(rooms.archive,(w,h)=>{
   box(0,0,w,h,tint(0,h,'#2f2a57','#49396b'));
   books(12,20,82,h-36,5,spines);books(228,20,82,h-36,5,spines);
   books(102,20,34,h-36,5,spines);books(186,20,34,h-36,5,spines);
   // Lit alcove with a globe
   c.save();arch(143,30,36,96);c.fillStyle=tint(30,126,'#8b6b8c','#e6b489');c.fill();c.restore();arch(143,30,36,96);c.strokeStyle=trim;c.lineWidth=2.4;c.stroke();
   haze(161,84,48,64,'#ffe1a850');oval(161,88,12,12,tint(76,100,'#cfeee4','#4d8f8c'),trim,1.4);curve('M150 92 Q161 84 172 92',trim,1);box(160,100,2,16,trim);box(153,115,16,4,trim);
   box(0,12,w,5,cut);box(0,12,w,1.4,trim);
   // Ladder on its rail
   box(6,24,w-12,2,trim);
   poly([[206,25],[190,h-13]],null,deep,3.6);poly([[218,25],[202,h-13]],null,deep,3.6);for(let i=1;i<9;i++)poly([[206-i*1.7,25+i*15],[218-i*1.7,25+i*15]],null,gold,1.8);
   // Reading table
   box(40,h-44,74,6,deep);box(40,h-44,74,1.4,gold);box(46,h-38,4,26,deep);box(104,h-38,4,26,deep);
   poly([[60,h-46],[78,h-50],[78,h-45],[60,h-44]],'#fff1d0');poly([[78,h-50],[96,h-46],[96,h-44],[78,h-45]],'#f1dcb2');
   box(48,h-60,2,16,trim);round(41,h-66,17,7,3,'#5fae96');haze(50,h-52,52,34,'#a9f0c84a');
   boards(w,h,'#6b4350','#3c2742');
  });

  within(rooms.workshop,(w,h)=>{
   box(0,0,w,h,tint(0,h,'#1f3c50','#386672'));
   for(let y=16;y<h-60;y+=15)for(let x=(y/15%2)*13;x<w;x+=26)round(x,y,25,14,1,null,'#ffffff0b');
   pane(20,26,62,84,2);
   // Gears
   const gear=(x,y,r,n,col)=>{c.save();c.translate(x,y);for(let i=0;i<n;i++){c.rotate(TAU/n);box(-r*.13,-r*1.16,r*.26,r*.3,col)}oval(0,0,r,r,col,cut,1);oval(0,0,r*.7,r*.7,null,cut,1.6);oval(0,0,r*.24,r*.24,cut);for(let i=0;i<5;i++){c.rotate(TAU/5);box(-1.6,r*.2,3.2,r*.52,cut)}c.restore()};
   gear(112,34,17,11,'#c79f66');gear(137,52,12,9,'#9f7b55');gear(106,65,9,8,'#e2bf83');
   // Frame for the live task board
   round(158,22,148,88,4,cut,trim,2.4);round(163,27,138,78,2,'#1a2c3e');
   lamp(232,18,20);
   // Bench
   box(18,h-54,170,8,'#9a6a49');box(18,h-54,170,1.6,gold);box(26,h-46,6,34,deep);box(174,h-46,6,34,deep);box(32,h-26,142,4,deep);
   poly([[40,h-55],[92,h-58],[98,h-55]],'#b9dcea');poly([[44,h-56],[90,h-58.6]],null,'#4b8ca8',1);
   round(112,h-72,28,18,2,'#dfeff0',cut,1.4);round(115,h-69,22,12,1,'#2f6c7c');box(121,h-54,10,2,cut);
   box(152,h-68,3,14,trim);poly([[142,h-70],[154,h-76],[166,h-66],[158,h-64]],trim);haze(154,h-58,44,26,k.glow+'58');
   for(let i=0;i<4;i++)round(38+i*30,h-24,24,12,1.5,['#a7694d','#c18a5b','#8c5648','#b57d58'][i]);
   // Crates and coils
   round(262,h-46,44,34,2,'#a8714d',deep,1.6);poly([[264,h-44],[304,h-14]],null,deep,2);round(270,h-68,30,22,2,'#c18a5b',deep,1.4);
   boards(w,h,'#5b4a4c','#2f2a3a');
  });

  within(rooms.council,(w,h)=>{
   box(0,0,w,h,tint(0,h,'#40305f','#6a4776'));
   panels(w,h,132,'#34254e',44);
   for(const x of [58,196,334])pane(x,22,88,112,3);
   // Banners between the windows
   for(const x of [164,302]){
    poly([[x,24],[x+22,24],[x+22,98],[x+11,110],[x,98]],tone,null);poly([[x+2,24],[x+2,97],[x+11,107],[x+20,97],[x+20,24]],null,'#ffffff55',1);star(x+11,58,6,'#fff5d8');box(x-4,21,30,3,trim);
   }
   box(0,10,w,5,cut);box(0,10,w,1.5,trim);
   // Chandelier
   box(239,0,2,30,trim);oval(240,40,46,8,null,trim,2);oval(240,34,27,5,null,trim,1.5);for(let i=0;i<7;i++){const x=240+(i-3)*15,y=38-Math.abs(i-3);box(x-1.6,y-9,3.2,9,'#fff4d6');oval(x,y-11,1.8,3.4,'#ffd27e')}
   haze(240,44,160,84,k.glow+'52');
   // Tall chairs, then the round table over them
   for(const x of [128,168,300,340]){round(x,h-74,24,52,[11,11,2,2],'#7b4a63',trim,1.6);round(x+4,h-68,16,28,7,'#99627a')}
   boards(w,h,'#6f4552','#3b2843');
   oval(240,h-11,150,8,'#2a1c3a80');
   box(232,h-38,16,30,deep);oval(240,h-8,34,5,deep);
   oval(240,h-37,112,15,cut);oval(240,h-41,112,15,tint(h-56,h-26,'#8d6171','#59405e'),trim,2);oval(240,h-42,88,10.5,'#22335f',gold,1);
  });

  within(rooms.salon,(w,h)=>{
   box(0,0,w,h,tint(0,h,'#5d3a57','#9a5f62'));
   for(let x=8;x<w;x+=24)box(x,0,1,h,'#ffffff0f');
   for(let x=20;x<w;x+=48)for(let y=26;y<118;y+=34)star(x+(y/34%2)*24,y,2.2,'#ffe2b04d');
   panels(w,h,128,'#4b2f4c',48);
   box(0,10,w,5,cut);box(0,10,w,1.5,trim);
   // Fireplace; the flame is drawn live
   round(300,66,104,118,4,'#8b6673',cut,1.6);box(291,60,122,10,'#c39a7d');box(291,60,122,1.8,gold);
   arch(322,96,60,88);c.fillStyle='#1b1022';c.fill();c.strokeStyle=trim;c.lineWidth=2.6;c.stroke();
   round(318,22,68,32,2,'#2a3b63',trim,2.6);curve('M322 48 Q340 30 352 42 T384 36 L384 52 L322 52Z',null,1,'#5f86a0');oval(368,31,4,4,'#fff0c4');
   for(const x of [298,404]){box(x,46,3,14,'#fff4d6');oval(x+1.5,43,2,3.6,'#ffd27e');haze(x+1,44,34,34,k.glow+'60')}
   // Pictures and shelf
   round(40,30,48,62,2,'#d4a679',trim,2.6);round(46,36,36,50,1,'#33506f');oval(64,60,9,12,'#e8c79b');poly([[48,86],[64,66],[80,86]],'#7d4a5f');
   round(106,40,66,40,2,'#6e8e8a',trim,2.4);curve('M108 72 L126 54 L140 64 L156 50 L170 72Z',null,1,'#2f5661');
   books(424,38,44,78,3,spines);
   // Curved sofa, side table, plants
   round(26,h-72,196,50,[24,24,6,6],'#7a4263',cut,1.4);for(let i=0;i<4;i++)round(34+i*46,h-66,42,30,9,'#9c5a78','#ffffff24');
   round(18,h-54,26,42,10,'#8d4f70',cut,1.2);round(206,h-54,26,42,10,'#8d4f70',cut,1.2);round(38,h-42,174,18,7,'#b06b86','#ffffff2c');
   round(52,h-62,24,22,6,tone,'#0003');round(170,h-61,22,21,6,'#e6c085','#0003');
   box(252,h-40,2.4,28,trim);oval(253,h-42,17,4,'#c39a7d',trim,1.4);round(247,h-51,10,8,2,'#fff1d6');curve(`M257 ${h-49} q5 1 1 6`,'#fff1d6',1.6);
   box(238,h-104,2,60,trim);poly([[224,h-98],[231,h-116],[246,h-116],[253,h-98]],gold);haze(239,h-92,90,76,k.glow+'66');
   plant(446,h-12,1.25);plant(14,h-12,.8);
   boards(w,h,'#7a4a4c','#46293c');
   oval(236,h-6,190,7,'#c98d6c70');oval(236,h-6,170,5,null,'#ffe2b080',1);
  });

  within(rooms.post,(w,h)=>{
   box(0,0,w,h,tint(0,h,'#204a50','#3b7571'));
   box(0,10,w,5,cut);box(0,10,w,1.5,trim);
   // Pigeonholes; open questions light up live
   round(14,24,166,92,3,'#3b2a3f',trim,2.4);for(let j=0;j<5;j++)for(let i=0;i<9;i++)box(19+i*17.6,29+j*16.8,15,14,'#1d1628');
   for(let i=0;i<20;i++){const x=19+Math.floor(rnd()*9)*17.6,y=29+Math.floor(rnd()*5)*16.8;box(x+2,y+6+rnd()*3,11,5,'#e9d8b478')}
   // Round window the couriers use
   c.save();c.beginPath();c.arc(246,66,38,0,TAU);c.clip();box(208,28,76,76,tint(20,130,...k.sky));if(k.star)for(let i=0;i<34;i++)oval(208+rnd()*76,28+rnd()*70,.8,.8,'#fffbe8b0');c.restore();
   oval(246,66,38,38,null,trim,3.4);oval(246,66,42.5,42.5,null,cut,3);curve('M208 66 A38 38 0 0 1 246 28',null);box(245.2,28,1.6,20,cut);box(245.2,84,1.6,20,cut);
   // Tubes
   for(const x of [294,304]){box(x,14,5,h-60,'#c79f66');box(x+1,14,1.2,h-60,'#fff0c880');for(const y of [44,92])box(x-1.5,y,8,4,cut)}
   // Counter with scale and parcels
   box(24,h-52,212,8,'#b07c55');box(24,h-52,212,1.6,gold);round(30,h-44,200,32,2,'#70475a');for(let i=0;i<5;i++)round(37+i*39,h-39,32,22,2,null,'#ffffff24');
   round(44,h-70,30,18,2,'#d8a978',deep,1);box(57,h-70,3,18,'#b3564f');round(50,h-80,20,10,2,'#e9d3a7',deep,1);
   box(112,h-74,2,22,trim);poly([[96,h-72],[130,h-72]],null,trim,2);curve(`M90 ${h-64} q6 7 12 0Z`,null,1,trim);curve(`M124 ${h-64} q6 7 12 0Z`,null,1,trim);
   for(let i=0;i<3;i++)poly([[176+i*3,h-54-i*4],[204+i*3,h-54-i*4],[204+i*3,h-58-i*4],[176+i*3,h-58-i*4]],i%2?'#fff1d6':'#e9d8b4');
   lamp(196,22,22);
   round(262,h-40,40,28,3,'#7c5147',deep,1.4);for(let i=0;i<5;i++)poly([[268+i*6,h-41],[272+i*6,h-52-rnd()*6],[278+i*6,h-41]],'#fff1d6');
   boards(w,h,'#4e5a58','#26363b');
  });

  within(rooms.gate,(w,h)=>{
   box(0,0,w,h,tint(0,h,'#3a375f','#5b4d78'));
   for(let y=0,j=0;y<h-14;y+=19,j++)for(let x=-(j%2)*22;x<w;x+=44)round(x+1,y+1,42,17,2,'#ffffff07','#00000018');
   box(0,10,w,5,cut);box(0,10,w,1.5,trim);
   // Great door
   arch(224,36,92,h-48);c.fillStyle=tint(36,h,k.sky[2],k.sky[3]);c.fill();c.strokeStyle='#8b7aa0';c.lineWidth=9;c.stroke();c.strokeStyle=trim;c.lineWidth=2;c.stroke();
   curve(`M224 ${h-12} L224 82 Q226 52 250 41 L250 ${h-20}Z`,cut,1.6,side(224,250,'#6d4038','#a4664a'));for(let y=84;y<h-20;y+=32)box(225,y,24,3,trim);oval(244,130,2.6,2.6,gold);
   haze(276,h-40,70,80,k.glow+'48');
   // Lanterns, keys, ledger desk
   for(const x of [206]){box(x,84,2,18,trim);round(x-6,100,14,20,3,'#ffe9b8',trim,1.6);haze(x+1,110,58,58,k.glow+'70')}
   round(20,34,58,50,3,'#4a324b',trim,2);for(let i=0;i<8;i++){const x=29+i%4*13,y=42+Math.floor(i/4)*22;oval(x,y,1.6,1.6,gold);box(x-.6,y+2,1.2,9,brass);box(x,y+8,3,1.4,brass)}
   box(22,h-52,86,8,'#a87452');box(22,h-52,86,1.6,gold);round(28,h-44,74,32,2,'#643f55');round(36,h-39,58,20,2,null,'#ffffff24');
   poly([[40,h-54],[64,h-59],[64,h-53],[40,h-52]],'#fff1d0');poly([[64,h-59],[88,h-54],[88,h-52],[64,h-53]],'#ecd7ad');
   // Bell frame; the bell is drawn live
   box(116,22,72,5,deep);box(116,22,72,1.4,gold);box(120,15,3,9,trim);box(181,15,3,9,trim);
   boards(w,h,'#5c4c66','#2f2a45');
   poly([[214,h-12],[326,h-12],[322,h],[196,h]],'#a4485a80');
  });

  // Observatory under the dome
  c.save();c.beginPath();c.ellipse(800,232,182,140,0,Math.PI,0);c.lineTo(982,362);c.lineTo(618,362);c.closePath();c.clip();
  box(612,86,376,280,tint(92,362,'#111741','#26306b','#4a4480'));
  for(let i=0;i<150;i++){const a=Math.PI+rnd()*Math.PI,t=rnd()**.6;oval(800+176*t*Math.cos(a),232+134*t*Math.sin(a),.9,.9,'#ffeec0a8')}
  for(const t of [.42,.68,.93]){c.beginPath();c.ellipse(800,232,182*t,140*t,0,Math.PI,0);c.strokeStyle='#ffe2a82c';c.lineWidth=1;c.stroke()}
  for(let i=1;i<8;i++){const a=Math.PI+i*Math.PI/8;poly([[800,232],[800+182*Math.cos(a),232+140*Math.sin(a)]],null,'#ffe2a81c')}
  // Open slit to the sky
  c.save();c.beginPath();c.moveTo(858,70);c.lineTo(930,120);c.lineTo(888,214);c.lineTo(838,206);c.closePath();c.clip();box(820,60,130,170,tint(60,240,...k.sky.slice(0,3)));for(let i=0;i<42;i++)oval(830+rnd()*100,70+rnd()*140,1,1,k.star?'#fffbe8':'#ffffff70');c.restore();
  poly([[838,206],[858,82],[923,126],[888,214]],null,trim,2.4);
  box(612,232,376,4,cut);box(612,232,376,1.4,trim);
  for(let x=636;x<980;x+=43)round(x,244,31,84,3,null,'#ffffff12');
  // Telescope
  c.save();c.translate(872,262);c.rotate(-.98);
  round(-54,-11,68,22,4,tint(-11,11,'#ffe9bd','#c79a5f','#7d5a3f'),cut,1.6);round(12,-15,70,30,4,tint(-15,15,'#fff0cb','#d5aa6c','#865f42'),cut,1.6);round(80,-18,12,36,3,trim,cut,1.4);round(-72,-6,20,12,3,deep,cut,1);
  for(const x of [-30,30,62])box(x,-15,4,30,'#8a6343');c.restore();
  poly([[866,268],[844,350],[853,350],[874,282],[894,350],[903,350],[880,268]],deep,cut,1);oval(873,268,11,11,trim,cut,1.6);
  // Chart desk and steps
  box(908,316,62,6,'#a87452');box(908,316,62,1.4,gold);box(913,322,4,28,deep);box(961,322,4,28,deep);poly([[914,314],[950,309],[964,315]],'#fff1d0');
  box(612,349,376,14,tint(349,363,'#6b4a66','#38284f'));box(612,349,376,1.5,gold);
  haze(724,250,120,100,k.glow+'34');
  c.restore();
  c.beginPath();c.moveTo(618,362);c.lineTo(618,232);c.ellipse(800,232,182,140,0,Math.PI,0);c.lineTo(982,362);c.strokeStyle=trim;c.lineWidth=2.4;c.stroke();

  // Spiral stair between council and observatory
  for(let i=0;i<13;i++){const y=584-i*17,t=Math.cos(i*.72);round(STAIR-3+Math.min(0,t*21),y,Math.abs(t*21)+7,3.6,1,i%2?trim:'#b98f5e')}
  box(STAIR-1.6,364,3.2,222,deep);curve(`M${STAIR-22} 584 ${Array.from({length:26},(_,i)=>`L${(STAIR+22*Math.cos(Math.PI+i*.36)).toFixed(1)} ${584-18-i*8}`).join(' ')}`,gold+'a0',1.2);
  // Lift shafts
  for(const x of [LIFT.L,LIFT.R]){
   box(x-21,396,42,GROUND-396,tint(396,GROUND,'#221f45','#2f2a55'));
   for(const u of [x-13,x+11])box(u,396,2,GROUND-396,trim);
   for(let y=410;y<GROUND;y+=22)poly([[x-12,y],[x+12,y+11],[x-12,y+22]],null,'#ffe2a81c',1);
   for(const y of [586,800]){box(x-21,y,42,18,cut);box(x-21,y,42,1.6,trim);curve(`M${x-17} ${y} L${x-17} ${y-62} Q${x} ${y-88} ${x+17} ${y-62} L${x+17} ${y}`,trim,2)}
   haze(x,500,34,90,k.glow+'2c');haze(x,720,34,90,k.glow+'2c');
  }
  // Slabs with a brass edge
  for(const [key,r] of Object.entries(rooms))if(key!=='observatory'){box(r.x-9,r.floor,r.w+18,18,cut);box(r.x-9,r.floor,r.w+18,1.8,trim);round(r.x,r.y,r.w,r.h,1,null,'#ffe2a838',1.2)}
  box(600,362,400,18,cut);box(600,362,400,1.8,trim);

  // --- Terrace and water
  box(x0,GROUND,W,y1-GROUND,cut);
  box(x0,GROUND,W,12,tint(GROUND,GROUND+12,k.stoneLit,k.stone));box(x0,GROUND,W,1.8,trim);
  for(let x=Math.floor(x0/20)*20;x<x1;x+=20)box(x,GROUND+2,1,10,'#00000028');
  for(let i=0;i<3;i++)box(1300-i*14,GROUND+10+i*5,110+i*28,5,i%2?k.stone:k.stoneLit);
  const top=GROUND+26;
  if(y1>top){
   const depth=y1-top;
   box(x0,top,W,depth,tint(top,y1,...k.water));
   const scale=c.getTransform(),src=c.canvas;
   c.save();c.globalAlpha=sky==='day'?.3:.4;c.beginPath();c.rect(x0,top,W,depth);c.clip();
   // The reflection reuses pixels that are already painted.
   const reach=Math.min(GROUND-y0,depth*3.1),sy=(GROUND-reach)*scale.d+scale.f;
   c.translate(0,top);c.scale(1,-1);
   c.drawImage(src,0,Math.max(0,sy),src.width,reach*scale.d,x0,-depth,W,depth);c.restore();
   box(x0,top,W,depth,tint(top,y1,k.water[0]+'30',k.water[1]+'c8'));
   for(let i=0;i<90;i++){const y=top+3+rnd()**1.3*depth,w=span(14,90);c.globalAlpha=.1+rnd()*.26;box(span(x0,x1),y,w,1,rnd()>.4?k.light:'#ffffff')}
   c.globalAlpha=1;box(x0,top-3,W,4,cut);
  }
  for(const x of [150,1450]){box(x-1.5,GROUND-58,3,58,cut);round(x-7,GROUND-76,14,19,3,k.light,cut,2);haze(x,GROUND-66,70,66,k.glow+'70')}
 }

 // --- Live layer: clocks, flames, boards, bells
 function moving(c,t,info,sky){
  const k=skies[sky],{box,round,poly,oval,haze,star,curve}=kit(c),wave=(f,p=0)=>Math.sin(t*f+p);
  const lit=(room,a)=>{const r=rooms[room];c.save();c.globalCompositeOperation='screen';haze(r.x+r.w/2,r.floor-r.h*.42,r.w*.62,r.h*.74,k.glow+a);c.restore()};
  for(const [room,on] of Object.entries(info.active))if(on)lit(room,Math.round(56+14*wave(1.7)).toString(16).padStart(2,'0'));
  // Orrery: the brass arc is the share of finished tasks.
  const {done,total}=info.progress;
  c.save();c.translate(728,274);
  for(const [r,s,col,q] of [[24,.9,'#f0a58c',3.2],[38,.52,'#8fd3c1',4.6],[52,.3,'#f6dca6',5.4]]){oval(0,0,r,r*.36,null,'#f6dca64d',1);oval(r*Math.cos(t*s+r),r*.36*Math.sin(t*s+r),q,q,col)}
  oval(0,0,9,9,'#ffdf9d');haze(0,0,34,30,'#ffd98a66');
  c.beginPath();c.arc(0,0,62,-Math.PI/2,Math.PI*1.5);c.strokeStyle='#ffffff1f';c.lineWidth=3;c.stroke();
  if(total){c.beginPath();c.arc(0,0,62,-Math.PI/2,-Math.PI/2+TAU*done/total);c.strokeStyle='#f6dca6';c.lineWidth=3.4;c.lineCap='round';c.stroke()}
  box(-1.4,62,2.8,14,brass);box(-13,74,26,3,brass);c.restore();
  // Task board: one card per task, in its real column.
  const w=rooms.workshop,cols=['todo','doing','blocked','review','done'],tone=['#c9cbe6','#f6dca6','#f29a8e','#b7a6e8','#7cc4b5'];
  cols.forEach((key,i)=>{
   const x=w.x+167+i*26.6,n=info.tasks[key]||0;
   box(x,w.y+31,23,2.4,tone[i]);
   for(let j=0;j<Math.min(n,7);j++)round(x+1,w.y+37+j*9.4,21,7.4,1.4,tone[i]+(j===0&&key==='doing'?'ff':'c4'));
  });
  // Pigeonholes: one lamp per open question, rose when it waits for the owner.
  const p=rooms.post,open=Math.min(45,info.asks+info.mine);
  for(let n=0;n<open;n++){const m=n*17%45,x=p.x+19+m%9*17.6,y=p.y+29+Math.floor(m/9)*16.8,mine=n<info.mine;c.globalAlpha=.78+.22*wave(2.2,n);box(x,y,15,14,mine?'#f29a8e':'#f6dca6');box(x+3,y+4,9,6,'#fffaf0');poly([[x+3,y+4],[x+7.5,y+7.6],[x+12,y+4]],null,mine?'#b0584f':'#a9814c',1);c.globalAlpha=1;haze(x+7,y+7,22,20,(mine?'#f29a8e':'#f6dca6')+'60')}
  // Bell: rings while something waits for approval.
  const g=rooms.gate,swing=info.pending?wave(7)*.34:0;
  c.save();c.translate(g.x+152,g.y+27);c.rotate(swing);
  curve('M-3 0 L-3 6 C-15 10 -13 30 -21 36 L21 36 C13 30 15 10 3 6 L3 0Z','#6a4c33',1.4,info.pending?'#ffd98a':'#c79f66');box(-22,35,44,4,brass);oval(swing*16,42,4,4,deep);c.restore();
  if(info.pending)haze(g.x+152,g.y+52,110,90,'#f29a8e70');
  // Fire
  const s=rooms.salon,fx=s.x+352,fy=s.floor-14;
  for(const [dx,h,wd,col,ph] of [[-9,30,9,'#e8703f',0],[8,34,10,'#f08a45',1.4],[0,46,13,'#ff9d4d',2.6],[0,28,8,'#ffe08f',.7]]){const a=h*(.86+.16*wave(5.6,ph)),lean=wave(3.1,ph)*4;curve(`M${fx+dx-wd} ${fy} C${fx+dx-wd} ${fy-a*.5} ${fx+dx+lean-3} ${fy-a*.6} ${fx+dx+lean} ${fy-a} C${fx+dx+lean+4} ${fy-a*.55} ${fx+dx+wd} ${fy-a*.5} ${fx+dx+wd} ${fy}Z`,null,1,col)}
  box(fx-19,fy-3,38,5,'#4a2c2c');haze(fx,fy-14,120,92,'#ffb36a'+Math.round(66+12*wave(4.3)).toString(16));
  // Council table map
  const m=rooms.council;if(info.active.council){haze(m.x+240,m.floor-58,118,46,'#9fd8ff66');for(let i=0;i<9;i++){const a=t*.25+i*.7;star(m.x+240+74*Math.cos(a),m.floor-44+8*Math.sin(a)-7-5*wave(1.4,i),2.6,'#d9f0ff')}}
  // Water glints
  for(let i=0;i<16;i++){c.globalAlpha=Math.max(0,wave(.9,i*2.3))*.5;box(170+i*83+wave(.2,i)*9,GROUND+34+(i*13)%30,30+i%4*13,1.2,k.light)}
  c.globalAlpha=1;
 }

 // Walk along floors and change level only at a lift or the stair.
 function route(to,start,end){
  const path=[start],b=rooms[to],target=to==='observatory'?rooms.council:b;
  const go=(x,y)=>{const p=path.at(-1);if(Math.abs(p.x-x)+Math.abs(p.y-y)>1)path.push({x,y})};
  let level=[362,586,800].reduce((a,v)=>Math.abs(v-start.y)<Math.abs(a-start.y)?v:a);
  let col=start.x<=LIFT.L+1?'L':start.x>=LIFT.R-1?'R':'C';
  if(level!==b.floor||col!==b.col){
   if(level===362){go(STAIR,362);go(STAIR,586);level=586;col='C'}
   if(level!==target.floor){
    const shaft=LIFT[target.col==='C'?(col==='R'?'R':'L'):target.col];
    go(shaft,level);go(shaft,target.floor)
   }
   if(to==='observatory'){go(STAIR,586);go(STAIR,362)}
  }
  go(end.x,end.y);return path
 }
 // A folded letter with two small wings.
 function courier(c,x,y,angle,t,color){
  const {poly,round,haze}=kit(c),f=Math.sin(t*17)*8;
  haze(x,y,26,26,color+'90');c.save();c.translate(x,y);c.rotate(Math.max(-.5,Math.min(.5,angle)));
  poly([[-3,-3],[-17,-9-f],[-8,3]],'#fffdf4');poly([[3,-3],[17,-9-f],[8,3]],'#fffdf4');
  round(-9,-6,18,12,1.6,'#fffaf0','#7d624880',.8);poly([[-9,-5.6],[0,1.6],[9,-5.6]],null,color,1.8);c.restore()
 }
 // Everything outside the building, for weather that must not fall indoors.
 const outside=new Path2D(`M-4000 -4000H6000V6000H-4000Z M138 ${GROUND}V392H128Q151 340 164 262Q177 340 200 387L206 318H508L534 350H592V226Q610 66 800 66Q990 66 1008 226V350H1066L1092 318H1394L1400 387Q1423 340 1436 262Q1449 340 1472 392H1462V${GROUND}Z`);
 return {STAGE,GROUND,rooms,skies,DOOR,scene,moving,route,courier,outside}
})();
