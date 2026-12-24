'use strict';
// The salon close-up. Static art is painted once; characters move on their own layer.
function drawObservatory(c,w,h,k) {
 const day=k===1, station=k===2;
 let seed=28791;const random=()=>((seed=seed*16807%2147483647)/2147483647);
 const mix=(a,b,t)=>a+(b-a)*t;
 const X=w/2, line=h*.542, unit=Math.min(w/980,h/775), U=Math.max(.56,unit), tau=2*Math.PI;
 const dark=day?'#203c48':'#12182e',trim=day?'#987048':'#997c6e',gold=day?'#f8dc97':station?'#bcecfb':'#ffd9a0',rim=day?'#c39965':'#836681';
 const grad=(y,z,...cols)=>{let g=c.createLinearGradient(0,y,0,z);cols.forEach((col,i)=>g.addColorStop(i/(cols.length-1),col));return g};
 const box=(x,y,a,b,f)=>{c.fillStyle=f;c.fillRect(x,y,a,b)};
 function path(points,f,s,l=1){c.beginPath();points.forEach(([x,y])=>c.lineTo(x,y));if(f){c.closePath();c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=l;c.stroke()}}
 function oval(x,y,a,b,f,s,l=1){c.beginPath();c.ellipse(x,y,Math.max(.1,a),Math.max(.1,b),0,0,tau);if(f){c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=l;c.stroke()}}
 function haze(x,y,a,b,col){c.save();c.translate(x,y);c.scale(a,b);let g=c.createRadialGradient(0,0,0,0,0,1);g.addColorStop(0,col);g.addColorStop(1,'transparent');box(-1,-1,2,2,g);c.restore()}
 const star=(x,y,r,col)=>path([[x,y-r*1.6],[x+r*.26,y-r*.29],[x+r,y],[x+r*.26,y+r*.29],[x,y+r*1.6],[x-r*.26,y+r*.29],[x-r,y],[x-r*.26,y-r*.29]],col);
 // Sky, distant ridges and the city behind the glazing.
 box(0,0,w,line,grad(0,line,...looks.sky(day?'day':station?'night':'dusk',{sky:day?['#60b4cc','#a7e1df','#fff3ca','#dfbc91']:station?['#080e29','#172b54','#297b99','#befbfa']:['#101632','#29336e','#7b69aa','#e8949e','#ffd39c']}).sky));
 for(let i=0;i<450;i++){const x=w*random(),y=line*random(),r=.3+random()**5*1.45;oval(x,y,r,r,'#fffbe0a0');if(r>1.62)star(x,y,r*2,'#fff9cebd')}
 let mx=X,my=h*.257,mr=Math.min(h*.071,w*.092);
 haze(mx,my,mr*4.7,mr*3.8,day?'#fffbd2ac':'#f6cbff65');
 for(const i of [1.72,1.39,1.12])oval(mx,my,mr*i,mr*i,null,'#fff3d843',.9);
 oval(mx,my,mr,mr,grad(my-mr,my+mr,day?'#fffdf1':'#fffee9',station?'#75baeb':day?'#ffdc7a':'#ffdebf'));
 if(!day)for(let i=0;i<45;i++){let a=random()*tau,t=random()*.8;oval(mx+mr*t*Math.cos(a),my+mr*t*Math.sin(a),mr*random()*.09,mr*random()*.06,'#c9909320')}
 if(station){c.save();c.translate(mx,my);c.rotate(-.27);oval(0,0,mr*2.15,mr*.29,null,'#fbefcbaf',5);oval(0,0,mr*2.32,mr*.345,null,'#fffbd2b0',1);c.restore()}
 for(let j=0;j<12;j++){
  let x=random()*w,y=h*(.2+random()*.23),a=w*(.036+random()*.112);
  for(let i=0;i<16;i++){let t=random()*2-1;oval(x+t*a,y+random()*6,a*(.11+.22*random()),(1-Math.abs(t))*(1+random()*8)*U,'#fff3dc19')}
 }
 for(let j=0;j<3;j++){
  let pts=[[0,line]];
  for(let i=0;i<=120;i++)pts.push([i*w/120,h*(.415+.037*j+.016*Math.sin(i*.18+j)+.012*Math.sin(i*.39)-random()*.008)]);
  path([...pts,[w,line]],(day?['#85b2a8','#578b93','#387386']:station?['#335879','#263d65','#192a4b']:['#766497','#524978','#312f58'])[j])
 }
 for(let i=0;i<95;i++){
  let x=random()*w,tw=U*(6+random()*19),y=line-h*(.021+.067*random()**2);
  const col=day?'#466875':station?'#192136':'#272947';
  box(x,y,tw,line-y,col);
  path([[x-1,y],[x+tw*.55,y-random()*tw],[x+tw+1,y]],col);
  for(let j=y+4;j<line;j+=6)for(let u=x+2;u<x+tw-2;u+=4)if(random()>.55)box(u,j,1.65,2.3,random()>.5?gold:'#fff9cc99')
 }
 // Cast-iron panoramic windows, brass glazing beads and a curved crown.
 for(let f of [.09,.213,.356,.644,.787,.91]){
  let x=w*f,r=(Math.abs(f-.5)>.26?9:4.5)*U;
  box(x-r,0,2*r,line,dark);box(x-r,0,1.4,line,rim);box(x+r-1.5,0,1.3,line,'#f9d39c8a');
  for(let y of [line*.37,line*.91]){box(x-r-2,y,2*r+4,5,trim);box(x-r-3,y,2*r+6,1.25,gold)}
 }
 for(let r of [.929,.916,.877])oval(X,line*.93,w*.61,line*r,null,r===.916?trim:dark,r===.929?12*U:2*U);
 for(let i=-10;i<=10;i++){
  let t=i*.046,x=X+w*.61*Math.sin(t),y=line*(.93-.9*Math.cos(t));
  star(x,y,3*U,gold);
 }
 for(let a of [.78,.821,.948]){box(0,line*a,w,4*U,dark);box(0,line*a,w,1,'#f1c88d80')}
 for(let i=0;i<36;i++)box(i*w/36,line*.821,2,line*.13,dark)
 box(0,line-12,w,18,dark);box(0,line-12,w,2,trim);
 let floor=grad(line,h,...(day?['#996e5b','#c49273','#e1bc92','#775049']:station?['#152238','#29465d','#223456','#0a1125']:['#48304a','#805362','#53394f','#1b172b']));
 box(0,line,w,h-line,floor);
 for(let j=-16;j<16;j++){
  let a=[X+j*w/32,line],b=[X+j*w/11,h];
  path([a,b],null,'#170f2c66',1.3);path([[a[0]+1.2,line],[b[0]+1.6,h]],null,'#fee0ad3a');
 }
 for(let j=1;j<13;j++){
  const f=(j/12)**1.56,y=line+(h-line)*f;
  path([[0,y],[w,y]],null,'#120e2a6b',1.4);
  box(0,y+1,w,1,'#ffeaad33')
 }
 for(let i=0;i<1350;i++){let x=w*random(),y=mix(line,h,random()),a=(x-X)/(y-line*.49);path([[x,y],[x+a*5,y+5]],null,random()>.5?'#fff1d613':'#12051619')}
 for(let s of [-1,1]){
  c.save();if(s===1){c.translate(w,0);c.scale(-1,1)}
  const p=w*.139;
  path([[0,0],[p*1.66,0],[p*.69,line*.38],[p*.48,line*.68],[p*.89,line+.5],[0,line+1]],grad(0,line,day?'#386368':'#211b38',day?'#689493':'#674166',dark));
  for(let i=0;i<9;i++){let x=p*(.1+i*.178);path([[x,0],[x*.32,line*.67],[x*.48,line]],null,i%2?'#ffdcc333':'#090c264d',4*U)}
  path([[0,line*.62],[p*.55,line*.68],[p*.43,line*.7],[0,line*.65]],trim,gold,.8);
  let sx=.154*w,sy=h*.242;
  path([[sx,0],[sx,sy]],null,trim,1.5);haze(sx,sy,72*U,104*U,'#ffb66880');
  for(let j=0;j<3;j++){let r=(3-j)*7*U;oval(sx,sy,r,27*U,j===2?'#fff3cd':'#ffce7f4a',gold,1.1)}
  for(let t of [-1,1])box(sx-10*U,sy+t*24*U,20*U,4*U,trim)
  path([[sx,sy+28*U],[sx,sy+50*U]],null,gold);star(sx,sy+53*U,4.6*U,gold);
  // Stepped bookcases with worn spines and reading lamps.
  let sw=w*.15,low=line+42*U;
  box(0,low-200*U,sw,200*U,dark);box(sw-9*U,low-201*U,10*U,201*U,trim);
  for(let j=0;j<4;j++){
   let y=low-48*j*U;
   for(let x=0;x<sw-14*U;){
    let b=U*(4+random()*9),a=U*(21+random()*21);
    let color=['#915348','#795678','#796040','#3b666d','#b47a50','#434b72'][Math.floor(random()*6)];
    box(x,y-a,b-1,a,color);box(x,y-a+3,b-1,1,'#fad7928f');box(x,y-10*U,b-1,1.75,'#ffdf985d');x+=b
   }
   box(0,y,sw,6*U,dark);box(0,y,sw,1.2,gold)
  }
  box(0,low-202*U,sw+6*U,8*U,dark);box(0,low-202*U,sw+6*U,2,trim);
  c.restore()
 }
 // Brass armillary and matching book stack.
 if(w>655&&h>470){
  c.save();c.translate(.066*w,line-161*U);c.scale(U,U);
  box(-25,-7,50,6,trim);box(-19,-10,38,3,gold);box(-3,-25,6,16,trim);
  c.translate(0,-50);c.rotate(-.38);oval(0,0,31,31,null,trim,3);oval(0,0,25,25,null,gold);
  for(const r of [11,21])oval(0,0,r,25,null,trim);
  path([[0,-37],[0,37]],null,trim,2);oval(0,0,9,9,grad(-9,9,gold,trim,dark));c.rotate(.84);oval(0,0,38,10,null,gold,1.75);oval(37,1,3,3,gold);c.restore();
  c.save();c.translate(.938*w,line-161*U);c.scale(U,U);
  for(let j=0;j<4;j++){let a=-33+(j%2)*10;box(a,-(j+1)*11,66,11,j%2?'#754762':'#335375');box(a+5,-(j+1)*11+1,61,7,'#c99e81');box(a+9,-(j+1)*11+4,57,1,trim)}
  c.restore()
 }
 // The curved banquette and the inlaid rug define the playing area.
 const compact=w<610, ry=h*(compact?.694:.712),rw=w*(compact?.62:.483),rh=h*(compact?.224:.165);
 haze(X,line+33*U,w*.47,74*U,'#140f29b0');
 function rect(x,y,a,b,r,f,stroke){c.beginPath();c.roundRect(x,y,a,b,r);c.fillStyle=f;c.fill();if(stroke){c.strokeStyle=stroke;c.stroke()}}
 const cy=line-39*U,cs=day?'#357076':station?'#274263':'#422b50';
 rect(w*.2,cy,w*.6,87*U,26*U,dark,trim);
 for(let i=0;i<8;i++){const x=w*(.21+i*.073);rect(x,cy+6*U,w*.071,55*U,9*U,grad(cy,cy+48*U,day?'#7eb4ac':station?'#376081':'#754766',cs),'#fff6db29');oval(x+.034*w,cy+26*U,2,2,trim)}
 rect(w*.193,cy+43*U,w*.614,19*U,9*U,cs,rim);
 for(let i=0;i<4;i++){const x=w*(.207+i*.148);rect(x,cy+43*U,w*.144,13*U,6*U,day?'#85b7ae':station?'#407097':'#99617d','#ffe7c947')}
 haze(X,line*.94,w*.29,h*.58,day?'#ffefad52':'#f6bbfc26');
 oval(X,ry+7,rw,rh,'#130f2490');
 oval(X,ry,rw,rh,grad(ry-rh,ry+rh,...(day?['#366574','#497b80','#2c5560']:station?['#2c5880','#224165','#18314a']:['#4d3d68','#473659','#322a49'])),trim,2);
 for(let t of [.978,.94,.925,.73,.43,.36])oval(X,ry,rw*t,rh*t,null,'#e5bb858c',t===.94?2:1);
 for(let i=0;i<96;i++){
  let a=tau*i/96;
  star(X+rw*.847*cosine(a),ry+rh*.847*Math.sin(a),i%3?1.5:4,'#fdd5989d')
 }
 function cosine(t){return Math.cos(t)}
 for(let i=0;i<16;i++){let t=i*Math.PI/8,a=t-.15,b=t+.15;path([[X+rw*.12*Math.cos(a),ry+rh*.12*Math.sin(a)],[X+rw*(i%2?.41:.67)*Math.cos(t),ry+rh*(i%2?.41:.67)*Math.sin(t)],[X+rw*.12*Math.cos(b),ry+rh*.12*Math.sin(b)]],'#fcd99327','#ffdc9e80')}
 haze(X,ry-rh*.82,rw*.8,rh*1.6,day?'#fff5b549':'#ffc1ed26');
 for(let i=0;i<4;i++) {
  let x=w*[.062,.94,.04,.957][i],y=i<2?line+43*U:h*.924,scale=i<2?U:U*1.4;
  haze(x,y,84*scale,13*scale,'#090613c9');
  c.save();c.translate(x,y);c.scale(scale,scale);
  for(let t=0;t<15;t++){
    let a=random()*2.65-1.32,b=31+random()*100;
    c.save();c.translate(0,-38);c.rotate(a);
    const lean=(random()-.5)*b*.51;
    c.beginPath();c.moveTo(0,1);c.bezierCurveTo(-b*.21,-b*.36,-b*.097+lean,-b*.82,lean,-b);c.bezierCurveTo(b*.14+lean,-b*.78,b*.16,-b*.24,0,1);
    c.fillStyle=grad(-b,0,day?(t%2?'#689a72':'#45796b'):(t%2?'#346274':'#334764'),day?'#17383b':'#09182b');c.fill();
    c.strokeStyle='#f3e8c234';c.lineWidth=.74;c.stroke();c.beginPath();c.moveTo(0,0);c.quadraticCurveTo(0,-b*.48,lean,-b*.94);c.stroke();c.restore()
  }
  path([[-25,-44],[25,-44],[19,0],[-19,0]],dark,trim);box(-27,-45,54,6,trim);box(-19,-8,38,1.5,gold);c.restore()
 }
 box(0,0,w,h,grad(0,h,'#070e23c9','#08091d00','#10132b00','#10132b00','#070c1da8'));
 for(let i=0;i<9000;i++){c.fillStyle=i%2?'#ffede70b':'#03112b0a';c.fillRect(random()*w,random()*h,1.1,1.1)}
}
