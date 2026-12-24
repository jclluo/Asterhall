'use strict';
// Scenery is inline vector geometry. A project's seed keeps its skyline stable.
const worlds={
 frost:{name:say('Polar outpost'),accent:'#91def8',sky:['#151f56','#577baf','#ffa984'],far:'#606c99',near:'#323d6d',front:'#131e39',light:'#ffc578'},
 dusk:{name:say('Lantern city'),accent:'#ffb889',sky:['#522e71','#eb6985','#ffbd79'],far:'#995172',near:'#4a365c',front:'#1c1836',light:'#ffe39b'},
 bloom:{name:say('Sakura valley'),accent:'#ffacdc',sky:['#535bba','#ffabbc','#ffebc0'],far:'#b87ba1',near:'#675088',front:'#2e2352',light:'#ffdba3'},
 asterhall:{name:say('Orbital station'),accent:'#bbacff',sky:['#070c27','#382b80','#978af6'],far:'#5441a0',near:'#332571',front:'#121431',light:'#98f9ff'}
};
let panoramaIndex=0;
function landscape(key,id){
 const w=worlds[key],s=++panoramaIndex,city=key==='dusk',space=key==='asterhall',petals=key==='bloom';
 let seed=[...id].reduce((a,c)=>(a*31+c.charCodeAt(0))%2147483647,731);
 const r=n=>{seed=seed*16807%2147483647;return Math.floor(seed/2147483647*n)};
 const many=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join('');
 const box=(x,y,b,h,c)=>`<rect x="${x}" y="${y}" width="${b}" height="${h}" fill="${c}"/>`;
 const dot=(x,y,a,c)=>`<circle cx="${x}" cy="${y}" r="${a}" fill="${c}"/>`;
 const poly=(points,c)=>`<polygon points="${points}" fill="${c}"/>`;
 const peak=(x,y,n,col)=>poly(`${x-n},252 ${x-n*.26},${y+15} ${x-n*.19},${y+17} ${x},${y} ${x+n*.14},${y+12} ${x+n*.18},${y+10} ${x+n},252`,col)+
  poly(`${x-n*.26},${y+15} ${x},${y} ${x+n*.18},${y+10} ${x+n*.28},${y+27} ${x+n*.07},${y+15} ${x},${y+24} ${x-4},${y+14}`,space?'#a594ec':petals?'#ffdbd7':'#dfedff');
 const pine=(x,y,h,c)=>box(x-1,y-h,2,h,c)+many(4,j=>{
   const a=x-4-j*h*.052,b=y-h+j*h*.17;
   return poly(`${a},${b+h*.35} ${x},${b} ${2*x-a},${b+h*.35}`,c)
 });
 const towers=(n,c)=>many(n,i=>{
    const x=i*720/n-10,y=85+r(147),width=17+r(25);
    return box(x,y,width,252-y,c)+box(x+4,y-8,width/2,9,c)+box(x+6,y-24,1,24,c)+
      box(x+6,y-25,2,2,w.light)+many(7,j=>many(3,k=>r(4)===1?box(x+3+k*5,y+7+j*8,3,3,w.light):''))
 });
 const cabin=(x,y,b,h)=>box(x,y,b,h,w.front)+box(x+6,y+4,b-12,4,w.near)+
  many(Math.floor((b-10)/13),j=>box(x+6+j*13,y+13,8,11,w.light)+box(x+9+j*13,y+13,1,11,w.front))+
  box(x+b-15,y-19,6,20,w.front)+poly(`${x-7},${y+1} ${x+5},${y-12} ${x+b-5},${y-12} ${x+b+8},${y+1}`,w.front)+
  box(x+4,y-13,b-8,3,key==='frost'?'#c1def7':w.light);
 const trees=many(38,i=>pine(i*19,239+r(24),18+r(54),w.near));
 const sky=space?`<g transform="rotate(-18 436 95)"><circle cx="436" cy="95" r="66" fill="url(#planet${s})"/><ellipse cx="436" cy="95" rx="122" ry="12" fill="none" stroke="#d9d0ff" stroke-width="4"/><ellipse cx="436" cy="95" rx="143" ry="16" stroke="#a091f1" fill="none"/></g>`:
 dot(214,95,69,'#ffddba20')+dot(214,95,52,'#ffedcb37')+dot(214,95,43,'#fff1c8');
 const land=city?towers(35,w.far)+towers(22,w.near):
 many(10,i=>peak(i*82,83+r(75),95+r(52),w.far))+many(7,i=>peak(i*122,147+r(45),126,w.near));
 let focus='';
 if(space){
   focus=box(226,168,11,83,w.front)+box(210,155,43,30,w.front)+box(220,119,3,39,w.front)+
    box(220,117,3,3,w.light)+box(203,168,54,4,w.light)+box(100,217,283,4,w.front)+many(5,i=>box(112+i*58,217,4,38,w.front))+
    many(4,i=>box(278+i*36,200,30,15,w.front)+box(282+i*36,203,21,3,w.light));
 }else if(city){
   focus=box(0,198,720,6,w.front)+many(9,i=>box(i*93,201,8,60,w.front))+
    `<g class="skyTrain">${many(5,i=>box(i*52,180,51,17,w.front)+box(i*52+3,184,43,7,w.light)+many(5,j=>box(i*52+5+j*9,184,2,8,w.front)))}</g>`;
 }else if(petals){
   focus=trees+box(350,173,8,72,w.front)+box(429,173,8,72,w.front)+box(329,164,130,7,w.front)+box(342,183,105,5,w.front)+
    many(5,i=>box(361+i*15,190,1,13,w.front)+dot(361+i*15,204,4,w.light))+
    many(9,i=>{let x=75*i+42,y=136+r(60);return box(x,y,7,260-y,w.front)+many(36,j=>dot(x+r(72)-36,y+r(30)-16,6+r(13),['#ac5686','#dc7fa5','#ffbed0'][j%3]))});
 }else{
   focus=trees+cabin(404,207,100,45)+cabin(363,219,62,39)+box(542,147,4,95,w.front)+box(539,147,10,7,w.light)+
    `<path d="M0 124 Q300 207 544 157 L720 125" stroke="${w.front}" fill="none" stroke-width="2"/><g class="tram">${box(264,170,3,10,w.front)+box(250,178,32,19,w.front)+box(254,181,24,8,w.light)+box(265,181,2,10,w.front)}</g>`
 }
 return `<svg class="landscape" aria-hidden="true" viewBox="0 0 720 288" preserveAspectRatio="xMidYMid slice">
 <defs><linearGradient id="sky${s}" x1="0" y1="0" x2="0" y2="1">${w.sky.map((color,i)=>`<stop offset="${i/2}" stop-color="${color}"/>`).join('')}</linearGradient>
 <linearGradient id="planet${s}" x1="0" y1="0" x2=".2" y2="1"><stop stop-color="#ffe5bd"/><stop offset=".6" stop-color="#bd92ed"/><stop offset="1" stop-color="#6650cd"/></linearGradient></defs>
 ${box(0,0,720,288,'url(#sky'+s+')')}
 <g class="twinkles">${many(106,()=>dot(r(720),r(154),.4+r(11)/10,'#fffbed'))}</g>${sky}
 <g class="skyHaze" opacity=".35">${many(21,i=>box(r(810)-70,58+r(95),34+r(140),1+r(4),'#fff3ce'))}</g>
 ${land}${focus}${poly('0,212 148,250 330,237 418,242 578,229 720,202 720,288 0,288',w.front)}
 ${city||space?'':many(18,i=>pine(i<9?i*16:720-(i-9)*18,270,20+r(117),w.front))}
 <g class="falling">${many(50,i=>box(r(720),r(320)-64,petals?5:2,petals?3:2,petals?'#ffe1ef':'#fff8d9'))}</g>
 </svg>`
}
function projectArt(p,custom=true){
 return custom&&p.custom?`<img class="coverImg" alt="" src="/api/cover/${p.id}?v=${p.rev}">`:landscape(p.theme,p.id)
}
