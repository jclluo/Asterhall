'use strict';
// The hall shows live workspace state. Agents stand in the room that matches what they are doing.
let frame=0,lighting=0,paused=matchMedia('(prefers-reduced-motion: reduce)').matches;
const manor=(()=>{
 const home=document.querySelector('#home');
 const skyNames=[say('Follow the clock'),say('Daylight'),say('Dusk'),say('Moonlit'),say('Starport')],skyKeys=['','day','dusk','night','station'];
 const HEIGHT=128,PACE=250;
 let sky='night',choice=0,view='hall',expanded=false,sheet=null,agent=-1;
 let layout=null,vista=null,cast=null,painted='',clockTime=0,last=0,timer=0;
 let actors=[],letters=[],seenMail=null;
 let seats=null,roomRenderer=null,chosen=-1;
 const still=matchMedia('(prefers-reduced-motion: reduce)');
 still.addEventListener('change',e=>{if(e.matches){paused=true;render()}});

 // --- State
 const scope=()=>projectById(read('hall'))||null;
 const jobsOf=i=>hub.jobs.filter(j=>j.agent===i);
 const roomOf=i=>{
  const jobs=jobsOf(i).filter(x=>!waitingTurn(x)),j=jobs.find(x=>x.permissions?.length)||jobs[0];
  if(!j)return 'salon';
  if(j.permissions?.length)return 'gate';
  if(j.review)return 'archive';
  if(j.wave)return 'post';
  return j.mode==='work'?'workshop':'council'
 };
 // Five can rest in the salon side by side. In a larger squad the next ones visit quiet rooms, so names stay readable.
 const standing=()=>{
  const spots={},rest=[];
  for(const i of squadSlots()){const key=roomOf(i);key==='salon'?rest.push(i):spots[i]=key}
  const busy=Object.values(spots),quiet=['observatory','observatory','archive','archive','post','post','gate'].filter(key=>!busy.includes(key));
  rest.forEach((i,n)=>spots[i]=n<5?'salon':quiet[n-5]||'salon');
  return spots
 };
 const threadProject=id=>hub.rooms.find(t=>t.id===id)?.project;
 function totals(){
  const p=scope(),rows=Object.entries(hub.pulse||{}).filter(([key])=>p?key===p.id:projectById(key)||key==='Workbench').map(x=>x[1]);
  const sum={tasks:{},decisions:0,proposed:0,facts:0,asks:0,mine:0};
  for(const row of rows){for(const key of ['decisions','proposed','facts','asks','mine'])sum[key]+=row[key];for(const [k,n] of Object.entries(row.tasks))sum.tasks[k]=(sum.tasks[k]||0)+n}
  const total=Object.entries(sum.tasks).reduce((n,[k,v])=>k==='dropped'?n:n+v,0);
  return {...sum,progress:{done:sum.tasks.done||0,total},pending:waitingForReview().length,
   active:Object.fromEntries(Object.keys(palace.rooms).map(key=>[key,key!=='salon'&&squadSlots().some(i=>roomOf(i)===key)]))}
 }
 function plaque(key,info){
  const here=squadSlots().filter(i=>roomOf(i)===key).length,open=(info.tasks.todo||0)+(info.tasks.doing||0)+(info.tasks.blocked||0)+(info.tasks.review||0);
  switch(key){
   case 'observatory':return info.progress.total?say`${info.progress.done} of ${info.progress.total} tasks done`:say('Set the course');
   case 'council':return here?say`${here} planning`:info.proposed?say`${count(info.proposed,'decision')} to settle`:say('Plan together');
   case 'workshop':return here?say`${here} working`:open?count(open,'open task'):say('No open tasks');
   case 'archive':return here?say`${here} reviewing`:info.decisions+info.facts?count(info.decisions,'decision')+' · '+count(info.facts,'fact'):say('Nothing filed yet');
   case 'post':return info.mine?say`${info.mine} waiting for you`:info.asks?count(info.asks,'open question'):say('No open questions');
   case 'gate':return info.pending?say`${info.pending} to approve`:say('All clear');
   default:return here?say`${here} resting`:say('Everyone is busy')
  }
 }
 function statusLine(info){
  const busy=team.filter(b=>b.working).length,parts=[busy?say`${busy} at work`:say('Everyone is resting')];
  if(info.mine)parts.push(say`${count(info.mine,'question')} for you`);
  if(info.pending)parts.push(say`${info.pending} to approve`);
  return parts.join(' · ')
 }
 // The fullest useful signal: the session this agent touched last, inside the current scope.
 function sessionOf(i){
  const p=scope();
  return (hub.sessions?.open||[]).filter(s=>s.agent===i&&(!p||threadProject(s.thread)===p.id)).sort((a,b)=>b.last-a.last)[0]
 }

 // --- Sky
 function daylight(){const h=new Date().getHours();return h>=7&&h<17?'day':h>=17&&h<20||h>=5&&h<7?'dusk':'night'}
 function setSky(n){choice=Math.min(4,Math.max(0,n));sky=skyKeys[choice]||daylight();lighting=sky==='day'?1:sky==='station'?2:0}

 // --- Drawing
 function paint(){
  if(!home.hidden){if(view==='salon')paintSalon();else paintLive()}
  document.querySelectorAll('canvas[data-id]').forEach(el=>{
   if(el.getClientRects().length&&team[+el.dataset.id])portrait(el,+el.dataset.id,(frame+Number(el.dataset.id)*2)%8,el.dataset.pose,+el.dataset.crop)
  })
 }
 function measure(){
  const w=home.clientWidth,h=home.clientHeight;if(!w||!h)return null;
  const S=palace.STAGE,foot=h<560?64:w<760?118:96,head=w<760?96:10;
  const tall=(h-foot-head)/(palace.GROUND-S.y),wide=(w-14)/S.w;
  const s=w<760?Math.max(wide,tall):Math.max(.3,Math.min(wide,tall));
  const cw=Math.max(w,Math.round(S.w*s+20)),d=Math.min(devicePixelRatio||1,2,3000/Math.max(cw,h));
  return {w:cw,h,s,d,ox:cw/2-800*s,oy:h-foot-palace.GROUND*s,seen:w}
 }
 function setup(){
  if(view==='salon')return setupSalon();
  if(home.hidden||!vista)return;
  const next=measure();if(!next)return;
  const moved=!layout||next.w!==layout.w||next.h!==layout.h;layout=next;
  const {w,h,s,d,ox,oy}=layout,stage=home.querySelector('.hallStage');
  stage.style.width=w+'px';
  const p=scope(),tone=p?worlds[p.theme].accent:'#c98aa6',key=[w,h,d,sky,tone,looks.key].join();
  if(painted!==key){
   for(const el of [vista,cast]){el.width=Math.round(w*d);el.height=Math.round(h*d)}
   const c=looks.dyed(vista.getContext('2d'));c.setTransform(d*s,0,0,d*s,ox*d,oy*d);
   palace.scene(c,{x0:-ox/s,y0:-oy/s,x1:(w-ox)/s,y1:(h-oy)/s},sky,tone);
   painted=key
  }
  for(const el of home.querySelectorAll('.plaque')){
   const r=palace.rooms[el.dataset.map.slice(5)];
   Object.assign(el.style,{left:ox+r.x*s+'px',top:oy+r.y*s+'px',width:r.w*s+'px',height:r.h*s+'px'})
  }
  home.classList.toggle('compact',s<.62);
  if(moved){const scroller=home.querySelector('.hallScroll');scroller.scrollLeft=(w-scroller.clientWidth)/2}
  place(true);paint()
 }
 // Give every agent a spot in its room, then walk there.
 function place(jump=false){
  if(actors.length!==team.length){actors=team.map((_,i)=>({i,room:null,x:0,y:0,path:[],size:HEIGHT}));jump=true}
  const groups={},spots=standing();squadSlots().forEach(i=>(groups[spots[i]]||=[]).push(i));
  for(const [key,group] of Object.entries(groups)){
   const r=palace.rooms[key],[a,b]=r.span,gap=Math.min(122,(b-a)/Math.max(1,group.length-1)),size=HEIGHT*Math.min(1,Math.max(.56,gap/84));
   group.forEach((i,n)=>{
    // The observatory keeps its middle free for the sign.
    const wide=key==='observatory',actor=actors[i],spot={x:wide?n?b:a:(a+b)/2+(n-(group.length-1)/2)*gap,y:r.floor-3};
    actor.size=size;actor.gap=group.length>1&&!wide?gap:0;
    if(jump||paused||!actor.room){Object.assign(actor,spot,{room:key,path:[]});return}
    const end=actor.path.at(-1)||actor;
    if(actor.room===key&&Math.abs(end.x-spot.x)<1)return;
    // When a walk is interrupted, finish the current stretch before turning.
    const begin=actor.path[0]||{x:actor.x,y:actor.y},rest=actor.path.length>0;
    actor.path=palace.route(key,{x:begin.x,y:begin.y},spot);
    if(!rest)actor.path.shift();
    actor.room=key
   })
  }
  wake()
 }
 function step(dt){
  let busy=false;
  for(const a of actors){
   let left=PACE*dt;
   while(a.path.length&&left>0){
    const next=a.path[0],dist=Math.hypot(next.x-a.x,next.y-a.y);
    if(dist<=left){a.x=next.x;a.y=next.y;a.path.shift();left-=dist}
    else{a.x+=(next.x-a.x)/dist*left;a.y+=(next.y-a.y)/dist*left;left=0}
   }
   busy||=a.path.length>0
  }
  for(const m of letters)m.t+=dt/m.time;
  letters=letters.filter(m=>m.t<1);
  return busy||letters.length>0
 }
 function paintLive(){
  if(!cast||!layout)return;
  const c=looks.dyed(cast.getContext('2d')),{s,d,ox,oy}=layout;
  c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,cast.width,cast.height);
  c.setTransform(d*s,0,0,d*s,ox*d,oy*d);c.imageSmoothingQuality='high';
  paintWeather(c,looks.weather,{x0:-ox/s,y0:-oy/s,x1:(layout.w-ox)/s,y1:(layout.h-oy)/s},clockTime,palace.outside);
  palace.moving(c,clockTime,totals(),sky);
  const tags=new Map([...home.querySelectorAll('.hallStage .hero')].map(el=>[+el.dataset.map.slice(5),el]));
  for(const a of [...actors].sort((p,q)=>p.y-q.y)){
   const b=team[a.i];if(!b||b.removed)continue;
   const walking=a.path.length>0,bob=walking?Math.abs(Math.sin(clockTime*9+a.i))*4:0,z=a.size;
   c.save();c.translate(a.x,a.y+1);c.scale(1,.2);c.fillStyle='#0b081fa0';c.beginPath();c.arc(0,0,z*.3,0,7);c.fill();c.restore();
   const pose=walking?'idle':b.working?'work':'idle',art=asterhallFrame(b,frame+a.i*2,pose);
   c.save();c.shadowColor=a.i===agent?b.tint:'#120b2690';c.shadowBlur=(a.i===agent?18:7)*d;
   if(!hub.agents[a.i]?.installed)c.globalAlpha=.45;
   c.drawImage(art,a.x-z*7/15,a.y-z*.95-bob,z*14/15,z);c.restore();
   const el=tags.get(a.i);
   if(el){const high=Math.max(44,z*s*.92),wide=Math.max(40,z*s*.62);el.style.transform=`translate(${ox+a.x*s-wide/2}px,${oy+a.y*s-high}px)`;el.style.width=wide+'px';el.style.height=high+'px';el.style.setProperty('--gap',a.gap&&!walking?Math.max(40,a.gap*s-3)+'px':'150px');el.classList.toggle('tight',!!a.gap&&!walking&&a.gap*s<96)}
  }
  for(const m of letters){
   if(m.t<0)continue;
   const from=spotOf(m.from),to=spotOf(m.to),e=m.t<.5?2*m.t*m.t:1-(2-2*m.t)**2/2;
   const top=Math.min(from.y,to.y)-120-Math.abs(from.x-to.x)*.12,q=1-e;
   const at=v=>[(1-v)**2*from.x+2*(1-v)*v*(from.x+to.x)/2+v*v*to.x,(1-v)**2*from.y+2*(1-v)*v*top+v*v*to.y];
   const [x,y]=at(e),[u,v]=at(Math.min(1,e+.02));
   for(let i=1;i<7;i++){const [a,b]=at(Math.max(0,e-i*.022));c.globalAlpha=(1-i/7)*.7*Math.min(1,q*5);c.fillStyle=m.color;c.beginPath();c.arc(a,b,3.2-i*.4,0,7);c.fill()}
   c.globalAlpha=1;palace.courier(c,x,y,(v-y)/Math.max(18,Math.abs(u-x)),clockTime+m.t*3,m.color)
  }
 }
 const spotOf=i=>i<0?palace.DOOR:{x:actors[i]?.x??800,y:(actors[i]?.y??700)-HEIGHT*.72};
 function wake(){if(!timer&&!home.hidden&&view==='hall')loop()}
 function loop(){
  timer=0;
  if(home.hidden||view!=='hall'||document.hidden||!cast?.isConnected)return;
  const t=performance.now(),dt=Math.min(.12,(t-last)/1000||.05);last=t;
  if(paused){for(const a of actors){const e=a.path.at(-1);if(e){a.x=e.x;a.y=e.y;a.path=[]}}letters=[];paintLive();return}
  clockTime+=dt;const busy=step(dt);paintLive();
  timer=setTimeout(()=>requestAnimationFrame(loop),busy?16:looks.weather==='none'?90:42)
 }
 // Fly one courier for each new question, answer or heads-up.
 function watchMail(){
  const rows=hub.mail||[],stage=new Map(rows.map(m=>[m.id,m.stage]));
  if(seenMail&&!paused&&view==='hall'&&!home.hidden){
   const p=scope(),color={ask:'#f6dca6',block:'#f29a8e',tell:'#b9a7ec'};let n=0;
   for(const m of rows){
    if(p&&m.project!==p.id)continue;
    const before=seenMail.get(m.id);
    if(before===undefined&&m.sender!==m.recipient)letters.push({from:m.sender,to:m.recipient,color:color[m.kind]||'#f6dca6',t:-.25*n++,time:2.1});
    if(m.stage==='answered'&&before!=='answered'&&m.answered_by!=null)letters.push({from:m.answered_by,to:m.sender,color:'#7cc4b5',t:-.25*n-.3*(before===undefined),time:2.1}),n++
   }
  }
  seenMail=stage
 }

 // --- Markup
 const tool=(cmd,glyph,label,text='')=>`<button data-map="${cmd}" title="${esc(label)}" aria-label="${esc(label)}">${icon(glyph)}${text}</button>`;
 const candle=s=>{
  if(!s)return '';
  const full=s.used&&s.size?Math.min(1,s.used/s.size):null;
  return `<i class="candle ${full>=(hub.sessions?.full||.65)?'low':''}" style="--left:${full==null?.8:1-full}" title="${full==null?say('Session open'):say`Session ${Math.round(full*100)}% full`}"></i>`
 };
 function hero(i){const b=team[i];return say`<button class="hero" data-map="agent${i}" style="--t:${b.tint}" aria-label="${esc(b.name)}, ${esc(b.state)}, in the ${palace.rooms[standing()[i]].name}"><span>${dot(i)}<b>${esc(b.name)}</b>${candle(sessionOf(i))}</span></button>`}
 function render(){
  setSky(choice);home.dataset.sky=sky;home.classList.toggle('inRoom',view==='salon');
  if(view==='salon')return renderSalon();
  painted='';
  home.innerHTML=say`<div class="hallScroll"><div class="hallStage"><canvas class="vista" aria-hidden="true"></canvas><canvas class="cast" aria-hidden="true"></canvas>
   <div class="plaques">${Object.entries(palace.rooms).map(([key,r])=>`<button class="plaque" data-map="room:${key}"><span><b>${r.name}</b><small></small></span></button>`).join('')}</div>
   <div class="company">${squadSlots().map(hero).join('')}</div></div></div>
   <div class="hallTitle"><button data-map="scope" aria-haspopup="dialog" title="Choose what the hall shows"><h1></h1>${icon('down')}</button><p role="status"></p></div>
   <div class="hallTools">${tool('salon','heart',say('Enter the salon'),say`<span>Salon</span>`)}${tool('sky',sky==='day'?'sun':'moon',say('Change the sky'))}<button data-action="themes" title="Themes" aria-label="Themes">${icon('palette')}</button>${tool('pause',paused?'play':'pause',paused?say('Resume motion'):say('Pause motion'))}${tool('expand',expanded?'restore':'expand',expanded?say('Exit focus'):say('Focus on the hall'))}</div>
   <form class="hallAsk"><input id="hallText" maxlength="8000" autocomplete="off" aria-label="Brief the team" placeholder="What should the team work on?"><button class="primary" type="submit">Brief the team${icon('arrow')}</button></form>
   <aside class="hallSheet" hidden></aside>`;
  vista=home.querySelector('.vista');cast=home.querySelector('.cast');layout=null;
  const form=home.querySelector('.hallAsk'),field=form.firstElementChild;field.value=read('hallDraft');
  field.oninput=()=>write('hallDraft',field.value);
  form.onsubmit=e=>{e.preventDefault();const text=field.value.trim();if(text)briefTeam({project:scope()?.id||'Workbench',text,done:()=>{write('hallDraft','');field.value=''}});else field.focus()};
  refresh();setup();if(sheet)openSheet(sheet,false);wake()
 }
 // Update numbers, tags and positions without rebuilding the scene.
 function refresh(){
  if(view==='salon'){render();return}
  if(!home.querySelector('.hallStage'))return render();
  if([...home.querySelectorAll('.hallStage .hero')].map(el=>el.dataset.map.slice(5)).join()!==squadSlots().join())return render();
  const p=scope(),info=totals();
  home.querySelector('.hallTitle h1').textContent=p?.title||'Asterhall';
  home.querySelector('.hallTitle p').textContent=hub.ready?statusLine(info):say('Reconnecting…');
  for(const el of home.querySelectorAll('.plaque')){
   const key=el.dataset.map.slice(5),text=plaque(key,info);
   el.querySelector('small').textContent=text;el.setAttribute('aria-label',palace.rooms[key].name+': '+text);
   el.classList.toggle('calls',key==='post'&&info.mine>0||key==='gate'&&info.pending>0)
  }
  home.querySelectorAll('.hallStage .hero').forEach(el=>{
   const i=+el.dataset.map.slice(5),next=hero(i).replace(/^<button[^>]*>|<\/button>$/g,'');
   if(el.dataset.mark!==next){el.innerHTML=next;el.dataset.mark=next}
   el.setAttribute('aria-label',say`${team[i].name}, ${team[i].state}, in the ${palace.rooms[standing()[i]].name}`)
  });
  watchMail();place();
  // Keep a half-written answer on screen.
  const box=home.querySelector('.hallSheet');
  if(sheet&&!box.contains(document.activeElement))openSheet(sheet,false)
 }
 function openSheet(key,focus=true){
  const box=home.querySelector('.hallSheet');if(!box)return;
  sheet=key;agent=key.startsWith('agent')?+key.slice(5):-1;
  if(agent>=0&&(!team[agent]||team[agent].removed))return closeSheet();
  const room=agent<0?palace.rooms[key]:palace.rooms[standing()[agent]];
  box.classList.toggle('left',room.col==='R');
  const body=agent<0?roomSheet(key,scope()):agentSheet(agent,scope());
  const top=box.scrollTop;
  box.innerHTML=say`<div class="bar"><h2>${agent<0?esc(room.name):esc(team[agent].name)}</h2><button data-map="closeSheet" title="Close" aria-label="Close">${icon('close')}</button></div>${body}`;
  box.hidden=false;box.scrollTop=focus?0:top;
  home.querySelectorAll('.plaque').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.map==='room:'+key)));
  if(focus)box.querySelector('[data-map=closeSheet]').focus({preventScroll:true});
  paint()
 }
 function closeSheet(){
  const from=sheet;sheet=null;agent=-1;const box=home.querySelector('.hallSheet');if(box)box.hidden=true;
  home.querySelectorAll('.plaque').forEach(el=>el.setAttribute('aria-pressed','false'));
  home.querySelector(from?.startsWith('agent')?`[data-map=${from}]`:`[data-map="room:${from}"]`)?.focus({preventScroll:true});paint()
 }
 function chooseScope(){
  const p=scope(),row=(id,title,note)=>`<button class="rowBtn" data-action="hallScope:${id}">${icon((p?.id||'')===id?'check':'layers')}<span>${esc(title)}<small>${esc(note)}</small></span></button>`;
  const note=x=>{const v=hub.pulse?.[x.id];const open=v?['todo','doing','blocked','review'].reduce((n,k)=>n+(v.tasks[k]||0),0):0;return open?count(open,'open task')+(v.mine?say` · ${count(v.mine,'question')} for you`:''):say('No open tasks')};
  dialog(say('Show in the hall'),row('',say('Every project'),say('The whole workspace at once'))+hub.projects.map(x=>row(x.id,x.title,note(x))).join('')+
   (p?`<div class="bottomButtons">${btn('project:'+p.id,say('Open the project desk'),'arrow',say`Open ${esc(p.title)}`)}</div>`:''))
 }

 // --- Salon close-up
 function renderSalon(){
  const action=(key,glyph,label,cap='')=>`<button data-map="${key}" aria-label="${label}" title="${label}">${icon(glyph)}${cap}</button>`;
  home.innerHTML=say`<div class="roomView"><canvas class="vista" aria-hidden="true"></canvas><canvas class="cast" aria-hidden="true"></canvas>
   <div class="company">${squadSlots().map(i=>[team[i],i]).map(([b,i])=>`<button class="hero" data-map="choose${i}" style="--t:${b.tint}" aria-label="${esc(b.name)} · ${esc(b.state)}" aria-pressed="${i===chosen}"><span>${dot(i)}${esc(b.name)}</span></button>`).join('')}</div>
   <div class="roomTitle"><h1>Salon</h1><div>${icon(sky==='day'?'sun':'moon')}<time id="clock"></time></div></div>
   <div class="roomControls">${action('hall','back',say('Back to the hall'),say`<span>Hall</span>`)}${action('sky',sky==='day'?'sun':'moon',say('Change the sky'))}<button data-action="themes" title="Themes" aria-label="Themes">${icon('palette')}</button>${action('pause',paused?'play':'pause',paused?say('Resume motion'):say('Pause motion'))}${action('expand',expanded?'restore':'expand',expanded?say('Exit focus'):say('Focus on the salon'))}</div>
   <div class="roomDock"></div></div>`;
  cast=home.querySelector('.cast');vista=home.querySelector('.vista');clock();setupSalon();dock()
 }
 function dock(){
  const d=home.querySelector('.roomDock');if(!d)return;
  if(team[chosen]?.removed)chosen=-1;
  const b=team[chosen],chat=hub.rooms.find(t=>!t.archived&&t.member===chosen);
  d.hidden=!b;
  d.innerHTML=b?say`<div class="picked" style="--t:${b.tint}">${dot(chosen)}<b>${esc(b.name)}</b><span>${esc(b.state)}</span></div>
   <button data-action="profile:${chosen}">Settings</button><button class="talkTo" data-action="${chat?'thread:'+chat.id:'newDM:'+chosen}">${icon('message')}Chat</button>
   <button data-map="deselect" aria-label="Clear selection">${icon('close')}</button>`:'';
  home.querySelectorAll('.hero').forEach(a=>a.setAttribute('aria-pressed',String(+a.dataset.map.slice(6)===chosen)))
 }
 function setupSalon(){
  if(view!=='salon'||home.hidden||!vista)return;
  const w=home.clientWidth,h=home.clientHeight;if(!w||!h)return;
  const d=Math.min(devicePixelRatio||1,2,2304/Math.max(w,h));
  for(const a of [cast,vista]){a.width=Math.round(w*d);a.height=Math.round(h*d)}
  const c=looks.dyed(vista.getContext('2d'));c.scale(d,d);drawObservatory(c,w,h,lighting);
  const slots=squadSlots(),cols=w<610?2:Math.min(slots.length,Math.max(4,Math.floor(w/193))),rows=Math.max(1,Math.ceil(slots.length/cols)),compact=rows>1;
  const base=compact?Math.min(w/cols*1.03,h*.546/rows):Math.min(w*.97/cols,h*.31);
  seats={w,h,d,spots:[...home.querySelectorAll('.hero')].map((a,i)=>{
   const r=Math.floor(i/cols),n=Math.min(cols,slots.length-r*cols),outer=Math.abs(i%cols-(n-1)*.5)>.99;
   const x=w*.5+(i%cols-(n-1)*.5)*(compact?w*.442:Math.min(w*.214,w*.88/n));
   const y=Math.min(compact?h*(.81-(rows-r-1)*.3/Math.max(1,rows-1)):h*(outer?.628:.756),h-(h<521?72:107));
   const size=base*(compact?(r?.995:.89):outer?.91:1.07);
   Object.assign(a.style,{left:x+'px',top:y+'px',height:Math.max(43,size*.9)+'px',width:Math.max(40,size*.67)+'px'});
   return {x,y,size,i:+a.dataset.map.slice(6)}
  })};
  paint()
 }
 function paintSalon(){
  if(!seats||!cast)return;
  const c=cast.getContext('2d'),{w,h,d,spots}=seats;
  c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,w,h);c.imageSmoothingEnabled=true;c.imageSmoothingQuality='high';
  for(const {x,y,size} of spots){
   c.save();c.translate(x,y);c.scale(size,size*.207);
   const shadow=c.createRadialGradient(0,0,0,0,0,.412);shadow.addColorStop(0,'#10091dbd');shadow.addColorStop(.46,'#0c081754');shadow.addColorStop(1,'#0a082000');
   c.fillStyle=shadow;c.fillRect(-.5,-.5,1,1);c.restore()
  }
  const data=spots.filter(s=>team[s.i]).map(({x,y,size,i})=>({x,y,size,id:team[i].id,i,pose:team[i].working?'work':'idle',frame:paused?0:(frame+i*2)%8,selected:i===chosen}));
  let custom=false;
  if(roomRenderer)try{custom=roomRenderer.draw({canvas:cast,context:c,width:w,height:h,pixelRatio:d,actors:data,paused,lighting})===true}catch(e){console.warn(say('Room renderer unavailable'),e);roomRenderer=null}
  if(!custom)for(const {x,y,size,i,pose,frame:f,selected} of data){
   c.save();c.shadowColor=selected?team[i].tint:'#1a0b2880';c.shadowBlur=(selected?15:6)*d;c.shadowOffsetY=3*d;
   c.drawImage(asterhallFrame(team[i],f,pose),x-size*7/15,y-size*.94,size*14/15,size);c.restore()
  }
 }
 function clock(){const el=home.querySelector('#clock');if(el)el.textContent=new Date().toLocaleTimeString(locale||'en-US',{hour:'numeric',minute:'2-digit'})}

 home.addEventListener('click',e=>{
  const cmd=e.target.closest('[data-map]')?.dataset.map;if(!cmd)return;
  if(cmd.startsWith('room:')){const key=cmd.slice(5);return sheet===key?closeSheet():openSheet(key)}
  if(/^agent\d+$/.test(cmd))return sheet===cmd?closeSheet():openSheet(cmd);
  if(cmd==='closeSheet')return closeSheet();
  if(cmd==='scope')return chooseScope();
  if(cmd==='salon'||cmd==='hall'){view=cmd;chosen=-1;sheet=null;return render()}
  if(cmd.startsWith('choose')||cmd==='deselect'){const id=+cmd.slice(6);chosen=cmd==='deselect'||chosen===id?-1:id;dock();return paint()}
  if(cmd==='sky')return scenePicker(skyNames,choice,i=>{choice=i;render()});
  if(cmd==='expand'){expanded=!expanded;home.classList.toggle('expanded',expanded)}
  if(cmd==='pause'){paused=!paused;last=performance.now()}
  render();home.querySelector(`[data-map=${cmd}]`)?.focus({preventScroll:true})
 });
 let resizing=0;
 new ResizeObserver(()=>{clearTimeout(resizing);resizing=setTimeout(setup,layout?70:0)}).observe(home);
 document.addEventListener('keydown',e=>{
  if(e.key!=='Escape'||home.hidden||document.querySelector('dialog[open]'))return;
  if(sheet)return closeSheet();
  if(chosen>=0){chosen=-1;dock();return paint()}
  if(expanded){expanded=false;home.classList.remove('expanded');render()}
 });
 document.addEventListener('visibilitychange',()=>{last=performance.now();wake()});
 setInterval(()=>{if(!document.hidden&&!paused){frame=(frame+1)%8;if(view==='salon'||home.hidden)paint();else document.querySelectorAll('canvas[data-id]').forEach(el=>{if(el.getClientRects().length&&team[+el.dataset.id])portrait(el,+el.dataset.id,(frame+Number(el.dataset.id)*2)%8,el.dataset.pose,+el.dataset.crop)})}},330);
 setInterval(()=>{clock();if(!choice&&daylight()!==sky&&!home.hidden)render()},30000);
 return {paint,render,refresh,wake,closeSheet,
  open:key=>{view='hall';render();openSheet(key,false)},
  locate:i=>{view='hall';render();openSheet('agent'+i,false)},
  scope,setScope(id){write('hall',id);painted='';refresh();setup()},
  restore(n){setSky(n)},recolor(){painted='';if(view==='salon')setupSalon();else setup();wake()},sessionOf,threadProject,
  setRoomRenderer(renderer){roomRenderer?.dispose?.();roomRenderer=renderer;if(view==='salon'&&!home.hidden)paint()}}
})();
