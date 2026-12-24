'use strict';
// Themes. Six base colours drive the interface through themes.css. The palace is painted on canvas, so its
// colours pass through a dye that moves the original night-blue walls and brass towards the theme.
const looks=(()=>{
 const root=document.documentElement;
 let now=JSON.parse(root.dataset.look||'null')||{theme:null,by:null,at:0},dyes=null;
 const memo=new Map();
 // --- OKLab
 const toLinear=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4,toScreen=v=>v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055;
 function lab(hex){
  const [r,g,b]=[1,3,5].map(i=>toLinear(parseInt(hex.slice(i,i+2),16)/255));
  const l=Math.cbrt(.4122214708*r+.5363325363*g+.0514459929*b),m=Math.cbrt(.2119034982*r+.6806995451*g+.1073969566*b),s=Math.cbrt(.0883024619*r+.2817188376*g+.6299787005*b);
  return [.2104542553*l+.793617785*m-.0040720468*s,1.9779984951*l-2.428592205*m+.4505937099*s,.0259040371*l+.7827717662*m-.808675766*s]
 }
 function hex(L,a,b){
  const l=(L+.3963377774*a+.2158037573*b)**3,m=(L-.1055613458*a-.0638541728*b)**3,s=(L-.0894841775*a-1.291485548*b)**3;
  return '#'+[4.0767416621*l-3.3077115913*m+.2309699292*s,-1.2684380046*l+2.6097574011*m-.3413193965*s,-.0041960863*l-.7034186147*m+1.707614701*s]
   .map(v=>Math.round(255*toScreen(Math.min(1,Math.max(0,v)))).toString(16).padStart(2,'0')).join('')
 }
 const polar=([L,a,b])=>[L,Math.hypot(a,b),Math.atan2(b,a)*180/Math.PI];
 // How strongly a hue belongs to a family: full inside `near`, none beyond `far`.
 const belongs=(h,centre,near,far)=>{const d=Math.abs(((h-centre)%360+540)%360-180);return d<=near?1:d>=far?0:(far-d)/(far-near)};
 const WALL=polar(lab('#3d3d70')),TRIM=polar(lab('#d9b679'));
 function prepare(theme){
  memo.clear();dyes=null;
  if(!theme||theme.id==='moonlit-brass')return;
  const wall=polar(lab(theme.palace.wall)),trim=polar(lab(theme.palace.trim));
  dyes={wall,trim,mute:Math.min(1,.3+.7*wall[1]/.055)}
 }
 function shift([L,C,h],from,to,weight){
  // Lightness moves most in the middle of the range, so lamps stay bright and shadows stay deep.
  const lift=(to[0]-from[0])*Math.max(0,1-Math.abs(L-from[0])/.62),turn=(h+to[2]-from[2])*Math.PI/180,chroma=Math.min(.2,C*Math.min(2.2,to[1]/from[1]));
  return [L+lift*weight,chroma*Math.cos(turn),chroma*Math.sin(turn)]
 }
 function dye(color){
  if(typeof color!=='string')return color;
  if(color[0]==='!')return color.slice(1);        // Already the colour someone chose.
  if(!dyes||!/^#[0-9a-f]{6}([0-9a-f]{2})?$/i.test(color))return color;
  let out=memo.get(color);if(out)return out;
  const base=lab(color),p=polar(base),[L,C,h]=p;
  const between=(v,a,b)=>Math.min(1,Math.max(0,(v-a)/(b-a)));
  // Flames are far more saturated than brass, and lamplight is lighter. Both stay warm in every theme.
  const wall=C<.012?0:belongs(h,285,34,54),trim=C<.012?0:belongs(h,78,24,40)*(1-between(C,.11,.15))*(1-.8*between(L,.8,.88)*(1-between(L,.945,.97)));
  let mixed=base;
  if(wall)mixed=shift(p,WALL,dyes.wall,1).map((v,i)=>v*wall+base[i]*(1-wall));
  else if(trim)mixed=shift(p,TRIM,dyes.trim,.6).map((v,i)=>v*trim+base[i]*(1-trim));
  const rest=1-Math.max(wall,trim),mute=1-rest*(1-dyes.mute),lean=rest*.42*between(.72-L,0,.12)*between(C,.012,.03);
  if(lean){const turn=dyes.wall[2]*Math.PI/180;mixed=[mixed[0],mixed[1]*(1-lean)+C*Math.cos(turn)*lean,mixed[2]*(1-lean)+C*Math.sin(turn)*lean]}
  out=hex(mixed[0],mixed[1]*mute,mixed[2]*mute)+color.slice(7);
  if(memo.size>4000)memo.clear();
  memo.set(color,out);return out
 }
 // Give one canvas context the dye. Characters are drawn as images, so they keep their own colours.
 function dyed(c){
  if(c.dyed)return c;
  c.dyed=true;const P=CanvasRenderingContext2D.prototype;
  for(const key of ['fillStyle','strokeStyle']){
   const own=Object.getOwnPropertyDescriptor(P,key);
   Object.defineProperty(c,key,{get(){return own.get.call(this)},set(v){own.set.call(this,dye(v))}})
  }
  for(const key of ['createLinearGradient','createRadialGradient'])c[key]=function(...where){
   const g=P[key].apply(this,where),add=g.addColorStop;g.addColorStop=(at,color)=>add.call(g,at,dye(color));return g
  };
  return c
 }
 const names={ground:'ground',panel:'panel',text:'fg',accent:'accent',good:'mint',alert:'rose'};
 function apply(theme){
  for(const [key,name] of Object.entries(names))root.style.setProperty('--'+name,theme.colors[key]);
  root.style.setProperty('--on-accent',theme.ink);root.style.setProperty('--round',{soft:1,crisp:.35,round:1.45}[theme.corners]);
  root.dataset.scheme=theme.scheme;root.dataset.lettering=theme.lettering;
  document.querySelector('meta[name=theme-color]').content=theme.colors.ground;
  prepare(theme);tabIcon(theme)
 }
 function tabIcon(theme){
  const link=document.querySelector('link[rel=icon]'),enc=encodeURIComponent;
  link.href=link.href.replace(/(fill=')[^']*('\/)/,(_,a,b)=>a+enc(theme.colors.ground)+b).replace(/(stroke=')[^']*(')/,(_,a,b)=>a+enc(theme.colors.accent)+b)
 }
 if(now.theme){prepare(now.theme);tabIcon(now.theme)}
 return {dyed,dye,
  get theme(){return now.theme},
  get key(){return now.theme?now.theme.id+now.at:''},
  title:t=>say(t.name),
  // Called with every update from the server. Returns true when the look changed.
  sync(next){
   if(!next?.theme||next.at===now.at&&next.theme.id===now.theme?.id)return false;
   const first=!now.theme;now=next;apply(next.theme);
   if(!first&&next.by!==-1)notify(next.by!=null&&team[next.by]?say`${team[next.by].name} changed the theme to ${say(next.theme.name)}. You can undo it under Themes.`:say`The theme is now ${say(next.theme.name)}. You can undo it under Themes.`);
   return true
  },
  // Sky colours a theme sets itself are used exactly as written.
  sky(key,palette){const own=now.theme?.palace.sky[key];return own?{...palette,sky:own.map(c=>'!'+c)}:palette},
  get weather(){return now.theme?.weather||'none'}
 }
})();

// --- Weather outside the palace. Positions depend only on the clock, so nothing has to be stored.
function paintWeather(c,kind,view,t,outside){
 if(kind==='none')return;
 const {x0,y0,x1,y1}=view,W=x1-x0,H=Math.min(y1,palace.GROUND)-y0,area=W*H/1.3e6;
 const chance=n=>{const v=Math.sin(n*127.1+11.7)*43758.5453;return v-Math.floor(v)},wrap=(v,n)=>((v%n)+n)%n;
 const each=(n,f)=>{for(let i=0;i<n;i++)f(i,chance(i),chance(i+.37),chance(i+.71))};
 c.save();c.clip(outside,'evenodd');
 if(kind==='rain'){
  c.strokeStyle='#dbe9f2';c.lineCap='round';
  each(Math.round(150*area),(i,a,b,d)=>{const len=16+d*18,y=y0+wrap(b*H+t*(760+d*340),H+40)-20,x=x0+wrap(a*W-y*.12,W);c.globalAlpha=.14+.3*d;c.lineWidth=.8+d*.7;c.beginPath();c.moveTo(x,y);c.lineTo(x-len*.12,y+len);c.stroke()})
 }else if(kind==='snow'){
  c.fillStyle='#ffffff';
  each(Math.round(120*area),(i,a,b,d)=>{const r=1+d*2.5,y=y0+wrap(b*H+t*(20+d*32),H+16)-8,x=x0+wrap(a*W+Math.sin(t*.5+i)*20+t*6,W);c.globalAlpha=.35+.55*d;c.beginPath();c.arc(x,y,r,0,7);c.fill()})
 }else if(kind==='petals'||kind==='leaves'){
  const colors=kind==='petals'?['#ffd3de','#f9b4c6','#ffe9ee']:['#e08a3c','#c9592f','#f0b85a','#9c4a2a'];
  each(Math.round((kind==='petals'?46:34)*area),(i,a,b,d)=>{
   const y=y0+wrap(b*H+t*(24+d*26),H+30)-15,x=x0+wrap(a*W+t*(16+a*18)+Math.sin(t*.8+i)*26,W),s=(kind==='petals'?5:6.5)*(.7+d*.8);
   c.save();c.translate(x,y);c.rotate(t*(.4+a)+i);c.scale(1,.35+.65*Math.abs(Math.cos(t*(.7+b)+i)));c.globalAlpha=.85;c.fillStyle='!'+colors[i%colors.length];
   c.beginPath();c.moveTo(0,-s);
   if(kind==='petals'){c.bezierCurveTo(s*.95,-s*.8,s*.8,s*.6,0,s);c.bezierCurveTo(-s*.8,s*.6,-s*.95,-s*.8,0,-s)}
   else{c.quadraticCurveTo(s*.9,-s*.1,0,s*1.15);c.quadraticCurveTo(-s*.9,-s*.1,0,-s)}
   c.fill();c.restore()})
 }else if(kind==='fireflies'||kind==='motes'){
  const fire=kind==='fireflies';
  each(Math.round((fire?34:44)*area),(i,a,b,d)=>{
   const x=x0+wrap(a*W+Math.sin(t*.23+i*2)*46+Math.sin(t*.61+i)*14,W),y=fire?y0+H*(.52+.47*b)+Math.sin(t*.4+i*1.7)*22:y0+wrap(b*H-t*(5+d*7),H);
   const glow=Math.max(0,Math.sin(t*(fire?1.1:.5)*(.6+d)+i*3)),r=fire?2.2:1.1+d*1.5;
   c.globalAlpha=fire?glow:.15+.4*glow;c.fillStyle=fire?'!#e9f5a0':'!#ffe9b8';
   if(fire){const g=c.globalAlpha;c.globalAlpha=g*.22;c.beginPath();c.arc(x,y,r*4.2,0,7);c.fill();c.globalAlpha=g}
   c.beginPath();c.arc(x,y,r,0,7);c.fill()})
 }
 c.restore()
}

// --- Picker
function themeArt(t){
 const c=t.colors,p=t.palace,sky=p.sky.night||(t.id==='moonlit-brass'?['#0d1230','#1d2656','#40407f','#7c5f97']:[c.ground,c.panel,p.wall,c.accent]),day=t.scheme==='light'&&p.sky.day||sky,id='sky-'+t.id;
 const windowRow=(x,y,n,gap)=>Array.from({length:n},(_,i)=>`<path d="M${x+i*gap} ${y+7}v-4a2 2 0 0 1 4 0v4z" fill="#ffdf9e"/>`).join('');
 return `<svg viewBox="0 0 160 92" aria-hidden="true"><defs><linearGradient id="${id}" x2="0" y2="1">${day.map((v,i)=>`<stop offset="${i/3}" stop-color="${v}"/>`).join('')}</linearGradient></defs>
 <rect width="160" height="92" fill="url(#${id})"/><circle cx="126" cy="20" r="8" fill="#fff6dc"/>
 <path d="M0 74q30-16 60-5t54-3 46 4v22H0z" fill="${p.wall}" opacity=".45"/>
 <g fill="${p.wall}"><path d="M58 38a22 19 0 0 1 44 0v36H58z"/><path d="M30 48h100v28H30z"/></g>
 <path d="M26 48l6-9h28v9zM100 39h28l6 9h-34zM29 48l3-17 3 17zM125 48l3-17 3 17z" fill="${p.wall}"/><path d="M26 48l6-9h28v9zM100 39h28l6 9h-34zM29 48l3-17 3 17zM125 48l3-17 3 17z" fill="#0b0b1a" opacity=".32"/>
 <path d="M26 48.6h108M58 38h44M30 62h100" stroke="${p.trim}" stroke-width="1.3"/><circle cx="80" cy="16" r="1.8" fill="${p.trim}"/>
 ${windowRow(36,51,3,8)}${windowRow(66,43,4,8)}${windowRow(104,51,3,8)}${windowRow(36,65,3,8)}${windowRow(104,65,3,8)}<path d="M75 76v-7a5 5 0 0 1 10 0v7z" fill="#ffc97c"/>
 <rect y="76" width="160" height="16" fill="${c.ground}"/></svg>`
}
async function showThemes(){
 let data;
 try{data=await api('themes')}catch(err){return notify(err.message)}
 const card=t=>`<div class="themeCard" style="--a:${t.colors.ground};--b:${t.colors.panel};--c:${t.colors.text};--d:${t.colors.accent}"><button data-theme="${esc(t.id)}" aria-pressed="${t.id===data.current}">
  ${themeArt(t)}<span><b>${esc(say(t.name))}</b><small>${esc(t.note?say(t.note):t.by>=0&&team[t.by]&&t.by!=null?say`Made by ${team[t.by].name}`:say('Custom theme'))}</small><i>${['ground','panel','accent','good','alert'].map(k=>`<em style="background:${t.colors[k]}"></em>`).join('')}</i></span></button>
  ${t.shipped?'':btn('deleteTheme:'+t.id,say`Delete ${t.name}`,'trash','','themeDelete')}</div>`;
 const custom=data.themes.filter(t=>!t.shipped);
 dialog(say('Themes'),say`<p>Pick one to try it. It applies to the whole workspace at once.</p><div id="themeGrid">${data.themes.filter(t=>t.shipped).map(card).join('')}</div>
 ${custom.length?say`<h3 class="themeHead">Made for you</h3><div class="themeList">${custom.map(card).join('')}</div>`:''}
 <div role="alert" class="issue"></div>
 <form id="themeAsk" class="themeAsk"><input maxlength="400" autocomplete="off" aria-label="Describe a theme" placeholder="Describe a theme: a greenhouse after rain…"><button type="submit">${icon('send')}${say('Ask an agent')}</button></form>
 <div class="bottomButtons">${data.undo?`<button id="themeUndo">${icon('back')}${say('Undo last change')}</button>`:''}</div>`);
 modal.classList.add('themeDialog');
 const issue=modal.querySelector('.issue');
 const change=async args=>{try{issue.textContent='';settleLook(await api('theme',args));return true}catch(err){issue.textContent=err.message}};
 modal.querySelectorAll('[data-theme]').forEach(b=>b.onclick=async()=>{
  if(await change({do:'use',theme:b.dataset.theme}))modal.querySelectorAll('[data-theme]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)))
 });
 const undo=modal.querySelector('#themeUndo');if(undo)undo.onclick=async()=>{if(await change({do:'undo'}))showThemes()};
 $('#themeAsk').onsubmit=e=>{
  e.preventDefault();const idea=e.currentTarget.querySelector('input').value.trim();if(!idea)return e.currentTarget.querySelector('input').focus();
  briefTeam({project:'Workbench',mode:'plan',agents:squadSlots().filter(i=>hub.agents[i]?.installed).slice(0,1),text:say`Create a new Asterhall theme and apply it: ${idea}`})
 }
}
function settleLook(next){if(looks.sync(next)){drawCards();manor.recolor()}}
Object.assign(commands,{themes:showThemes,
 undoTheme:async()=>{try{settleLook(await api('theme',{do:'undo'}));notify(say('The earlier theme is back.'))}catch(err){notify(err.message)}},
 deleteTheme:async id=>{try{settleLook(await api('theme',{do:'delete',theme:id}));showThemes()}catch(err){notify(err.message)}}
});
Object.assign(paths,{palette:'M12 3a9 9 0 1 0 0 18c1.7 0 2.1-1.1 1.6-2.3-.6-1.5.4-2.7 2-2.7H18a3 3 0 0 0 3-3.4C20.6 7 16.7 3 12 3M7.5 12h.01M9.5 7.8h.01M14.5 7.8h.01'});
