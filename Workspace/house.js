const SW=620,SH=396;
const locs=[
 [[2.55,5.68],[5.05,7.18],[3.5,2.34],[8.88,3.2]],
 [[3.32,2.6],[2.65,6.62],[7.13,6.44],[8.57,2.34]],
 [[2.18,5.36],[4.3,2.38],[7.22,7.22],[9.16,3.08]]
];
const iso=(x,y,z=0)=>[282+(x-y)*28,98+(x+y)*13-z];
const scenes=new Map();
function room(kind){
 if(scenes.has(kind))return scenes.get(kind);
 let canvas=document.createElement('canvas');canvas.width=SW;canvas.height=SH;
 const c=canvas.getContext('2d'),garden=kind===1,space=kind===2,loft=!kind;
 let seed=9124;function rand(){seed=(seed*16807)%2147483647;return seed/2147483647}
 const choose=a=>a[Math.floor(rand()*a.length)];
 const [out,wall,rib,rail,wood,light,shadow,light2,glass]=[
 ['#21192e','#634554','#352739','#ad6445','#b5704d','#ffd18c','#442036','#ab8cf2','#6754a2'],
 ['#324548','#dbe3c0','#527b70','#dba465','#e7b97c','#fff9c3','#305853','#bedfa7','#88c5c6'],
 ['#101634','#25294b','#111933','#415483','#475781','#83f6fe','#0d103b','#ad8cfc','#275bad']][kind];
 function tint(col,n){let s=parseInt(col.slice(1),16);return '#'+[s>>16,(s>>8)&255,s&255].map(x=>Math.min(255,Math.max(0,Math.round(x+n))).toString(16).padStart(2,'0')).join('')}
 function poly(fill,pts,st='',w=1){c.beginPath();for(let a of pts)c.lineTo(...a);c.closePath();c.fillStyle=fill;c.fill();if(st){c.lineWidth=w;c.strokeStyle=st;c.stroke()}}
 function line(a,b,s,w=1){c.beginPath();c.moveTo(...a);c.lineTo(...b);c.lineWidth=w;c.strokeStyle=s;c.stroke()}
 function rect(x,y,w,h,s){c.fillStyle=s;c.fillRect(x,y,w,h)}
 function dot(x,y,rx,ry,s,outline){c.beginPath();c.ellipse(x,y,rx,ry,0,0,7);c.fillStyle=s;c.fill();if(outline){c.strokeStyle=outline;c.lineWidth=1;c.stroke()}}
 function glow(x,y,size,col,alpha=1){c.save();c.globalAlpha=alpha;let g=c.createRadialGradient(x,y,0,x,y,size);g.addColorStop(0,col);g.addColorStop(1,col+'00');rect(x-size,y-size,size*2,size*2,g);c.restore()}
 function lid(x,y,a,b,z){return [iso(x,y,z),iso(x+a,y,z),iso(x+a,y+b,z),iso(x,y+b,z)]}
 function block(x,y,a,b,z,h,col,st=out,side1,side2){
  let p=lid(x,y,a,b,z+h),q=lid(x,y,a,b,z);
  poly(side1||tint(col,-28),[p[1],p[2],q[2],q[1]],st);
  poly(side2||tint(col,-52),[p[3],p[2],q[2],q[3]],st);
  poly(col,p,st); if(h>3){line(p[3],p[2],tint(col,19),.75);line(p[1],p[2],tint(col,19),.75)}
 }
 const sh=(x,y,a,b)=>poly(shadow+'67',lid(x+.05,y+.1,a+.13,b+.13,.1));
 function rug(x,y,a,b,color,trim){
  poly(color,lid(x,y,a,b,.5),out,1.3);
  for(let j of [.06,.16])poly('#00000000',lid(x+j,y+j,a-2*j,b-2*j,1),trim,j<.1?1:.6);
  for(let i=.1;i<a;i+=.13)line(iso(x+i,y+b),iso(x+i,y+b+.09),trim,.7);
  for(let i=.31;i<a-.25;i+=.32)for(let j=.32;j<b-.3;j+=.32)poly(trim+'52',lid(x+i,y+j,.05,.05,1.1));
  let [u,v]=iso(x+a/2,y+b/2);dot(u,v,23,10,'#00000000',trim);dot(u,v,19,8,'#00000000',trim);
  poly(trim,[[u-14,v],[u-3,v-2],[u,v-7],[u+3,v-2],[u+14,v],[u+3,v+2],[u,v+7],[u-3,v+2]])
 }
 // The two back walls share an isometric coordinate system.
 function panel(left,at,z,w,h,col,st='',offset=0){
  const p=(k,t)=>left?iso(offset,k,t):iso(k,offset,t);
  poly(col,[p(at,z),p(at+w,z),p(at+w,z+h),p(at,z+h)],st)
 }
 function skyline(left,at,width,height=63,z=21){
  const p=(a,b)=>left?iso(0,a,b):iso(a,0,b);
  panel(left,at-.1,z-4,width+.2,height+8,rib,out);
  c.save();c.beginPath();for(let pos of [p(at,z),p(at+width,z),p(at+width,z+height),p(at,z+height)])c.lineTo(...pos);c.closePath();c.clip();
  for(let h=0;h<height;h++)panel(left,at,z+h,width,1.55,tint(glass,(garden?55:46)-h*(garden?.98:1.76)));
  if(garden){
   for(let k=0;k<34;k++){let [u,v]=p(at+rand()*width,z+rand()*29);dot(u,v,6+rand()*12,6+rand()*10,choose(['#70b3a3','#9cc994','#bbdc92','#8dbba1']))}
   for(let k=0;k<24;k++){let [u,v]=p(at+rand()*width,z+18+rand()*42);dot(u,v,2,1,'#fffdda96')}
  }else{
   for(let i=0;i<width*18;i++){let [u,v]=p(at+rand()*width,z+rand()*height);rect(u,v,rand()<.9?1:2,1,choose(['#e2f6ff','#94d4fa','#f7edbb']))}
   let [u,v]=p(at+width*.42,z+height*.62);
   if(left){glow(u,v,36,'#ffe2b6',.34);dot(u,v,space?16:9,space?16:9,space?'#a497fc':'#fff8d7');if(space){line([u-25,v+9],[u+25,v-9],'#dedcff',2.1);line([u-25,v+11],[u+25,v-7],'#abc4ff',.7)}}
   if(loft)for(let i=0;i<width;i+=.23){let h=4+rand()*15;panel(left,at+i,z,.25,h,choose(['#484170','#34345c','#554680']));for(let j=0;j<h-2;j+=4)panel(left,at+i+.05,z+j,.055,1.7,choose(['#ffbf84','#919fe9']))}
   else {for(let i=0;i<5;i++){let [u,v]=p(at+rand()*width,z+rand()*height);line([u,v],[u+9,v-4],'#d4d9ff',.6)}}
  }
  for(let i=.15;i<width;i+=1.15){let [u,v]=p(at+i,z+height);poly('#f6ffff15',[[u,v-6],[u+9,v-6],[u-14,v+height+7],[u-23,v+height+7]])}c.restore();
  for(let i=0;i<=width;i+=width/Math.round(width/.87))panel(left,at+i-.035,z,.08,height,rib);
  panel(left,at,z+height*.7,width,1.75,rib);panel(left,at,z+height*.7+1.75,width,.55,rail);
  if(left)block(0,at-.12,.24,width+.24,z-4,3,rail);else block(at-.12,0,width+.24,.24,z-4,3,rail);
 }
 function walls(left,n){
  panel(left,0,0,n,87,wall,out);
  for(let h=0;h<87;h+=6)panel(left,0,h,n,.65,tint(wall,-16));
  for(let a=.32;a<n;a+=.62)panel(left,a,0,.025,87,tint(wall,-14));
  panel(left,0,0,n,17,tint(wall,-28),rib);panel(left,0,16,n,2,rail);
  for(let a=0;a<n;a+=.34)panel(left,a,1,.035,15,rib);
  panel(left,0,0,n,4,rib);
  for(let a of [0,n-.14])panel(left,a,0,.17,87,rail,out);
  if(left)block(-.13,-.11,.31,n+.23,86,5,rail);else block(-.13,-.11,n+.24,.31,86,5,rail);
  panel(left,0,80,n,2,light2);
 }
 function shelf(left,at,w,h=63){
  let book=['#97609d','#c36f4c','#4f9290','#e4b973','#a3a3ce','#665878','#819459','#bc5b51'];
  function slab(z){if(left)block(.02,at,.53,w,z,3,wood);else block(at,.02,w,.53,z,3,wood)}
  if(left)block(0,at,.42,w,0,h,tint(wood,-20),out,rib,rib);else block(at,0,w,.42,0,h,tint(wood,-14),out,rib,rib);
  for(let z=0;z<h-6;z+=15){slab(z);for(let start=.07;start<w-.16;){
    let a=.07+rand()*.09,ht=7+rand()*5;
    panel(left,at+start,z+2,a,ht,choose(book),out,.45);panel(left,at+start,z+ht-1,a,1,'#ffd698',null,.46);
    if(rand()>.6)panel(left,at+start,z+4,a,.6,'#fff0c5',null,.46);start+=a+.02;
  }}
  slab(h-2);
 }
 function plant(x,y,z=0,size=1,flowers=false){
  let [u,v]=iso(x,y,z);c.save();c.translate(u,v);c.scale(size,size);
  dot(0,1,10,4,shadow+'62');poly(garden?'#d1815a':space?'#7781bb':'#c57951',[[-7,-11],[7,-11],[5,-1],[1,1],[-5,-1]],out);
  rect(-4,-8,2,7,'#ffcca282');dot(0,-11,8,3,rib,out);line([-7,-8],[6,-8],'#ffdfb6',1.2);
  for(let i=0;i<11;i++){
   let ex=(rand()-.5)*25,ey=-15-rand()*20;
   line([0,-10],[ex,ey],out,1.4);poly(choose(garden?['#4a9567','#7db462','#96c86b']:['#367770','#55a67c','#7eb464','#3c8d68']),[[ex,ey-3],[ex+4,ey+2],[ex+2,ey+7],[ex-3,ey+5],[ex-4,ey+1]],'#21404a',.65);
   line([ex-1,ey],[ex,ey+4],'#bbde8b',.8);
   if(flowers&&i%2===0){dot(ex,ey,2.8,2.5,choose(['#fa7d94','#f39fc6','#ffdec1']));rect(ex-1,ey-1,2,2,'#ffeb8a')}
  }c.restore();
 }
 function lamp(x,y,z=0,size=1){
  let [u,v]=iso(x,y,z);c.save();c.translate(u,v);c.scale(size,size);
  dot(0,0,6,2,out);rect(-1,-24,2,24,rail);rect(-6,-2,12,2,rail);glow(0,-24,34,light,.69);
  poly(space?'#57dbfc':'#ffb358',[[-6,-33],[6,-33],[10,-22],[-10,-22]],out);rect(-4,-32,3,9,light);dot(0,-22,10,2,'#fff5be');glow(0,-21,16,light,.45);c.restore()
 }
 function computer(x,y,z,flip=false,tone=0){
  let [u,v]=iso(x,y,z);c.save();c.translate(u,v);if(flip)c.scale(-1,1);c.transform(1,.44,0,1,0,0);
  rect(-6,-2,13,3,out);rect(-1,-11,3,10,rib);
  rect(-16,-24,33,20,out);rect(-15,-23,31,17,'#455383');rect(-14,-22,29,15,'#142443');
  for(let j=0;j<5;j++){let col=choose(['#87a8ff','#ffbf8a','#ac7adb','#7befda']);rect(-11+(j%3)*1.5,-20+j*2.6,4+rand()*12,1.2,col);rect(8,-20+j*2.5,4,1,'#546898')}
  rect(0,-5,2,1,light);c.restore();glow(u,v-13,23,tone?'#b999ff':'#5ad7ff',.21)
 }
 function desk(x,y,flip=false){
  let a=flip?1.03:2.3,b=flip?2.3:1.03;
  const at=(u,v)=>flip?[x+v,y+u]:[x+u,y+v];
  sh(x,y,a,b);for(let i of [.08,a-.2])for(let j of [.1,b-.22])block(x+i,y+j,.13,.13,0,18,rib);
  block(...at(.08,.16),flip?.7:.54,flip?.54:.7,2,15,wood);
  block(x,y,a,b,17,4,wood);block(x+.02,y+.02,a-.04,b-.04,21,.8,tint(wood,17));
  computer(...at(1.13,.28),22,flip);plant(...at(.22,.48),22,.46);
  block(...at(.88,.7),flip?.23:.65,flip?.65:.23,22,1.6,rib);
  let [a1,b1]=iso(...at(1.95,.64),22);
  rect(a1-3,b1-6,6,7,'#ffe4b6');dot(a1,b1-6,3,1,rib);rect(a1+3,b1-4,2,3,'#ffe4b6');
 }
 function sofa(x,y,col){
  sh(x,y,3.3,1.42);block(x,y,3.3,1.4,2,9,tint(col,-10));block(x,y+.99,3.3,.41,9,17,col);
  for(let i=0;i<3;i++)block(x+.21+i*.96,y+.03,.92,.91,11,4,tint(col,24));
  for(let i of [0,3.02])block(x+i,y,.28,1.26,10,9,col);
  for(let i of [.42,2.13])block(x+i,y+.47,.55,.44,14,7,i===.42?'#ffb584':'#aea4dc');
 }
 function tank(x,y){
  const aqua=space?'#56d8ff':'#5cddd9';
  sh(x,y,2.05,1);block(x,y,2.05,1,0,14,wood);block(x,y,2.05,1,14,27,aqua,out,'#2b789b','#286c94');
  for(let i=0;i<41;i++) {let t=rand()*1.98,h=rand()*20;let [u,v]=iso(x+t,y+1,16+h);if(i%5===0){dot(u,v,3,1.7,i%2?'#ffa56b':'#9cf8ff');rect(u-4,v-1,2,2,light)}else if(h<7)line([u,v],[u-2,v+5],'#3bd3ae',1.5);else rect(u,v,1,1,'#8efafe')}
  block(x-.02,y-.02,2.1,1.04,41,3,rib);block(x+.07,y+.1,1.9,.83,44,.5,aqua);glow(...iso(x+1,y+.7,30),39,'#46dafa',.27)
 }
 function meeting(x,y){
  const [u,v]=iso(x,y);
  dot(u,v,53,20,shadow+'61');dot(u,v-5,41,16,rib,out);dot(u,v-12,47,20,rail,out);dot(u,v-16,47,20,wood,out);
  dot(u,v-17,39,16,space?'#112452':garden?'#8ccfc6':rib,light);
  if(space){dot(u,v-18,24,9,rib,'#72e9ff');glow(u,v-35,44,'#41e7ff',.5);dot(u,v-42,16,16,'#356dc7','#92ecff');for(let k=-12;k<13;k+=6)dot(u,v-42+k,Math.sqrt(256-k*k),3,'#00000000','#7fe6ff');dot(u,v-42,7,16,'#00000000','#77c4ff');line([u-27,v-36],[u+26,v-48],'#cfbcff',2)}
  else{for(let k=-1;k<=1;k++){dot(u+26*k,v-15+5*k,7,3,'#54976c');dot(u+24*k,v-16+4*k,3,2,'#ffdcee')}plant(x,y,18,.62,true)}
 }
 const tasks=[];function place(x,y,f){tasks.push({d:x+y,f})}
 // Foundation, floor pattern and skirting
 block(-.16,-.16,11.32,9.32,-22,19,rib,out,tint(rib,-8),tint(rib,-15));
 for(let j of [-18,-6])block(-.16,-.16,11.32,9.32,j,2,j===-18?rail:light2);
 block(-.1,-.1,11.2,9.2,-4,4,rail);
 for(let y=0;y<9;y+=loft?.375:1){
  const h=loft?.375:1;
  for(let x=0;x<10.99;){
   const a=loft?Math.min(11-x,1.25+rand()*1.48):1;
   let col=tint(loft?'#aa6146':garden?'#d2b887':'#303d65',rand()*16-7+(!loft&&((x+y)%2)?6:0));
   const pts=lid(x,y,a,h,0);
   poly(col,pts,tint(col,-30),.9);line(pts[3],pts[2],tint(col,16),.55);
   if(loft)for(let i=0;i<3;i++){let j=rand()*h,k=rand()*a*.6;line(iso(x+k,y+j),iso(x+k+rand()*.38*a,y+j),tint(col,-13),.55)}
   if(space&&x%2===0)line(iso(x+.06,y+.08),iso(x+.21,y+.08),'#78b2d8',.7);
   x+=a
  }
 }
 walls(true,9);walls(false,11);
 if(loft){
  skyline(true,1.1,3.5);skyline(false,.62,3.24);skyline(false,7.48,2.95);
  shelf(true,5.05,3.18,60);shelf(false,4.3,2.67,60);
  plant(.2,5.73,61,.69);plant(5,.31,61,.75,true);
 }else{
  skyline(true,.34,8.25,space?56:68,space?23:14);skyline(false,.42,10.1,space?56:68,space?23:14);
  if(garden)for(let i=0;i<7;i++){let left=i<3,t=i<3?i*3+.4:(i-3)*3+.65;
   let [u,v]=left?iso(.07,t,80):iso(t,.09,80);line([u,v],[u,v+12],rib);plant(...(left?[.11,t]:[t,.12]),43,.77,true)}
 }
 for(let left of [true,false]){
  let n=left?9:11;
  for(let i=0;i<=n*2;i++){
   let j=i*.5,h=84-6*Math.sin(Math.PI*(i%6)/6);
   const p=(x,z)=>left?iso(.18,x,z):iso(x,.18,z);
   if(i)line(p(j-.5,84-6*Math.sin(Math.PI*((i-1)%6)/6)),p(j,h),rib,.92);
   const [u,v]=p(j,h-1.5);glow(u,v,6,light,.8);rect(u-1,v-1,2.4,3,'#fff9c9');
  }
 }
 for(let pos of [[.32,8.76],[10.78,.27],[.45,.43]])place(...pos,()=>plant(...pos,0,garden?1.67:1.2,garden));

 function work(x,y,flip){place(x+1,y+.42,()=>desk(x,y,flip))}
 function flower(x,y,s=1){place(x,y,()=>plant(x,y,0,s,true))}
 function lampAt(x,y,s=1){place(x,y,()=>lamp(x,y,0,s))}
 function bench(x,y,a,b){
  place(x+a*.55,y+b*.55,()=>{
   sh(x,y,a,b);block(x,y,a,b,0,12,rail);block(x-.03,y-.03,a+.06,b+.06,12,3,wood);
   for(let t=.2;t<Math.max(a,b);t+=.54)plant(x+(a>b?t:.29),y+(a>b?.29:t),15,.53+rand()*.37,true)
  })
 }
 if(loft){
  rug(1.6,4.03,3.6,3.22,'#81505c','#edaa75');rug(5.3,1.63,4.4,3.55,'#574575','#b9907c');
  rug(5.18,5.46,3.16,3.02,'#86524d','#e7b588');
  work(.61,3.94,true);work(1.53,.55);work(7.08,.8);lampAt(1,2.99,1.36);
  lampAt(6.78,.95,1.34);lampAt(3.99,8.25,1.13);
  place(5.99,8,()=>sofa(4.63,7.49,'#68518a'));place(10,2,()=>tank(8.68,.32));
  place(6.37,6,()=>{sh(5.7,5.56,1.44,.85);block(5.74,5.59,1.39,.83,0,10,rib);block(5.66,5.51,1.56,1,10,3,wood);
    block(6.46,5.87,.55,.4,13,3,'#426071');block(6.44,5.85,.53,.37,16,1,'#ffdcaf');plant(6,5.99,13,.54,true)});
  flower(2.14,7.95,1.23);flower(7.98,7.95,1.29);flower(10.23,4,1.16);
  work(9.16,5.56,true);lampAt(9.89,8.03);
  place(.85,7.13,()=>{block(.5,6.68,1.02,.95,0,19,wood);lamp(.95,7.31,19,.9)});
  // Warm pendant lamps
  for(let [x,y] of [[1.7,6.9],[5.83,1.6],[10.18,4.55]]){
   place(x-1,y,()=>{let [u,v]=iso(x,y,68);line([u,v-25],[u,v-7],rib,1.3);glow(u,v,33,'#ffc363',.54);
    dot(u,v+1,6,7,'#fff3b4');poly('#ca7651',[[u-10,v],[u-4,v-8],[u+4,v-8],[u+10,v]],out);line([u-9,v],[u+9,v],light,1.8)})
  }
 }else if(garden){
  for(let [x,y] of [[1.81,3.33],[7.06,6.26],[7.1,1.75]])rug(x-.72,y-.6,3.45,2.6,'#86ab84','#fff1b2');
  bench(.12,2.64,.68,4.1);bench(4.58,.14,2.36,.69);bench(10.14,3.34,.66,4.4);
  work(1.6,.62);work(7.44,.55);work(7.96,4,true);
  place(5.34,4.36,()=>meeting(5.34,4.36));place(3.72,8,()=>sofa(2.29,7.43,'#71a28e'));
  for(let x of [1.24,5.78,8.44,9.87])flower(x,8.12,1.14);
  flower(1.4,2.3,1.34);flower(9.42,1.63,1.56);lampAt(5.98,7.96);
  bench(6.55,8.19,1.44,.6);bench(.73,4.66,.62,1.66);
 }else{
  rug(3.58,2.69,4.14,3.37,'#20305a','#6c83ec');
  for(let x of [1.24,9.64])for(let y of [1.02,7.66]){dot(...iso(x,y),27,12,'#232e55','#72d1f9');dot(...iso(x,y),23,10,'#00000000','#5781a6')}
  for(let x of [1.21,4.63,7.21])work(x,.49);
  work(.52,3.67,true);work(7.93,5.55,true);
  place(5.4,4.35,()=>meeting(5.4,4.35));place(4,8,()=>sofa(2.72,7.38,'#6466ab'));
  place(1,7.12,()=>tank(.48,6.87));place(10,2,()=>tank(8.68,.21));
  for(let [x,y] of [[6.74,8.43],[10.54,4.73],[.51,3.07],[3.84,.51]]){
   place(x,y,()=>{block(x-.26,y-.26,.52,.52,0,44,'#414877');for(let i=0;i<6;i++)block(x-.25,y-.25,.52,.52,6+5*i,1.6,i%2?light2:light);glow(...iso(x,y,19),19,light2,.37)})
  }
  flower(9.68,7.94,1.11);flower(5.73,7.78,.96)
 }
 // Cache separate scenery layers so moving characters pass behind the furniture.
 const layers=[canvas];
 for(let i=0;i<Math.min(team.length,locs[kind].length);i++){let [x,y]=locs[kind][i];tasks.push({d:x+y,person:i})}
 tasks.sort((a,b)=>a.d-b.d);
 const orig=c.canvas;let overlay=false;
 for(let t of tasks){
  if(t.person!=null){
   if(!overlay){let bg=document.createElement('canvas');bg.width=SW;bg.height=SH;bg.getContext('2d').drawImage(orig,0,0);layers[0]=bg;overlay=true}
   else {let p=document.createElement('canvas');p.width=SW;p.height=SH;p.getContext('2d').drawImage(orig,0,0);layers.push(p)}
   layers.push(t.person);c.clearRect(0,0,SW,SH);
  }else t.f()
 }
 layers.push(orig);scenes.set(kind,layers);return layers;
}
function oldStudio(canvas,k,frame,sel){
 const c=canvas.getContext('2d');c.imageSmoothingEnabled=false;c.clearRect(0,0,SW,SH);
 for(let item of room(k)){
  if(typeof item==='number'){
   let [x,y]=iso(...locs[k][item]).map(Math.round);
   c.fillStyle='#150f3666';c.beginPath();c.ellipse(x,y-1,19,7,0,0,7);c.fill();
   if(sel===item){c.strokeStyle=team[item].tint;c.lineWidth=2;c.stroke()}
   c.drawImage(doll(item,(frame+item*2)%8,['work','idle','read','work'][item]),x-28,y-58);
  }else c.drawImage(item,0,0)
 }
}
