'use strict';
// The briefing: who, how, which session, and exactly what Asterhall sends to each agent.
const partNames={brief:say('Project brief'),decisions:say('Decisions'),tasks:say('Open tasks'),handoffs:say('Handoffs'),facts:say('Facts'),recent:say('Recent messages'),recall:say('Related messages')};
const sectionTones={brief:'#f6dca6',focus:'#f6dca6',mail:'#f29a8e',decisions:'#b9a7ec',tasks:'#7cc4b5',handoffs:'#8fb8e8',facts:'#d8a0c4',recent:'#9da3c9',recall:'#7f86ad'};
const depthNames={none:say('Message only'),lean:say('Lean'),standard:say('Standard'),deep:say('Deep')};
const depthNotes={none:say('Nothing but your message, the quote and this conversation’s instructions. The archive and reply rounds stay off.'),
 lean:say('Up to 2,500 tokens. Enough for a small, clear task.'),standard:say('Up to 8,000 tokens. The usual choice.'),deep:say('Up to 24,000 tokens. For broad work across many records.')};
const kilo=n=>n<1000?String(n):(n/1000).toFixed(n<9950?1:0)+'k';
// The count covers one part of a turn. The rest belongs to the provider's own CLI.
const sendNote=say('These counts cover only what Asterhall sends. Each agent also loads its own instructions and tools, and reads its whole session again at every step, so a turn uses more.');
let briefingSerial=0;
// First line of the request, cut at a word.
const headline=text=>{const line=text.split('\n')[0].trim()||say('New conversation');return line.length<=54?line:(line.slice(0,54).replace(/\s+\S*$/,'')||line.slice(0,54)).replace(/[,;:，、；：\s]+$/,'')+'…'};

function briefTeam({project,thread=null,text='',agents=null,mode='plan',task=null,note='',quote=null,files=[],done}){
 if(!hub.ready||hub.posting)return notify(say('Wait for Asterhall to reconnect or finish saving.'));
 const serial=++briefingSerial;
 let t=thread,made=null;
 const p=projectById(t?t.project:project),key=t?t.project:project||'Workbench',crew=(p?.team||squadSlots()).filter(i=>t?.member==null||t.member===i);
 const rooms=t?[]:hub.rooms.filter(r=>r.project===key&&r.member==null&&!r.archived).sort(recentFirst);
 const saved=(()=>{try{return JSON.parse(read('briefing.'+(t?.id||key),'{}'))||{}}catch{return {}}})();
 const ready=i=>hub.agents[i]?.installed,setting=i=>agentSetting(i,p);
 const plan={agents:(agents||crew.filter(ready).slice(0,mode==='plan'?crew.length:1)).filter(i=>crew.includes(i)),mode,relay:false,policy:{},briefs:{},steps:{},
  depth:Object.hasOwn(depthNames,saved.depth)?saved.depth:'standard',parts:new Set(Array.isArray(saved.parts)?saved.parts:Object.keys(partNames)),
  rounds:[1,2,3,4,5].includes(saved.rounds)?saved.rounds:1,exchanges:[0,1,2,3,4].includes(saved.exchanges)?saved.exchanges:1,onCall:new Set(),room:t?t.id:'',views:{},
  keep:[0,1,2,3].includes(saved.keep)?saved.keep:0,checks:typeof saved.checks==='string'?saved.checks:''};
 const method=()=>plan.mode==='plan'?'plan':plan.relay?'relay':plan.agents.length<2?'solo':'parallel';
 // How far the slider goes. One agent alone always keeps going, and three or more only take one turn each.
 const keep=()=>method()!=='relay'||plan.agents.length>2?0:Math.max(plan.agents.length===1?1:0,plan.keep);
 const archive=()=>plan.depth!=='none';
 dialog(task?say`Start ${task.ref}`:say('Brief the team'),say`<form id="briefing"><div class="briefingMain">
   ${note?`<p class="warnNote">${esc(note)}</p>`:''}
   <label class="field"><span>Message</span><textarea id="briefText" rows="4" maxlength="32000" placeholder="What should they do, and what counts as finished?">${esc(text)}</textarea></label>
   ${files.length?attachmentReview(files):''}${quote?say`<p class="quiet">Quoting ${esc(nameOf(quote))}: ${esc(quote.text.slice(0,120))}</p>`:''}
   <div class="field"><span>Conversation</span>${t?`<b class="fixed">${esc(t.title)}</b>`:say`<select id="briefRoom"><option value="">New conversation</option>${rooms.map(r=>`<option value="${esc(r.id)}">${esc(r.title)}</option>`).join('')}</select>`}<small title="${esc(p?.folder||"")}">${esc(p?.title||say("No project"))} · ${esc(p?.folder||"Projects\\Workbench")}</small></div>
   ${t?.member==null?say`<div class="field"><span>Who</span><div class="crewPick" role="group" aria-label="Who">${crew.map(i=>`<button type="button" data-who="${i}" ${ready(i)?'':'disabled'} style="--t:${team[i].tint}">${avatar(i)}<span>${esc(team[i].name)}</span></button>`).join('')}</div></div>`:''}
   <div class="field"><span>How</span><div class="methods" role="group" aria-label="How" id="briefMethods"></div></div>
   <div id="briefCrew"></div><div id="briefOptions"></div></div>
  <aside class="briefingContext" aria-label="What Asterhall sends"><h3>What Asterhall sends</h3>
   <div class="segments" role="group" aria-label="Context depth">${Object.entries(depthNames).map(([k,v])=>`<button type="button" data-depth="${k}">${v}</button>`).join('')}</div><small id="depthNote"></small>
   <div class="partPick" id="briefParts">${Object.entries(partNames).map(([k,v])=>`<label><input type="checkbox" value="${k}" ${plan.parts.has(k)?'checked':''}><i style="--c:${sectionTones[k]}"></i>${v}</label>`).join('')}</div>
   <p class="quiet sendNote">${sendNote}</p>
   <div id="briefPreview" aria-live="polite"></div></aside>
  <footer><small id="briefCost"></small><div role="alert" class="issue"></div>${btn('dismiss',say('Cancel'),'',say('Cancel'))}<button class="primary" id="briefSend"></button></footer></form>`);
 modal.classList.add('wideDialog');
 const form=$('#briefing'),field=$('#briefText'),issue=form.querySelector('footer .issue'),room=$('#briefRoom');
 let timer,asked=0;
 const live=()=>serial===briefingSerial&&form.isConnected;

 function crewRow(i,n){
  const s=setting(i),loop=keep()>0,relay=method()==='relay'&&!loop,group=method()==='parallel',step=plan.steps[i]||='work';
  const habit=policies[habitOf(i,t?.id||plan.room)][0];
  return `<div class="crewRow" data-row="${i}">${relay||loop&&plan.agents.length>1?say`<div class="order"><b>${n+1}</b><button type="button" data-up="${i}" ${n?'':'disabled'} aria-label="Move ${esc(team[i].name)} earlier">${icon('down')}</button><button type="button" data-down="${i}" ${n<plan.agents.length-1?'':'disabled'} aria-label="Move ${esc(team[i].name)} later">${icon('down')}</button></div>`:''}
   ${avatar(i)}<div class="crewWho"><b>${esc(team[i].name)}</b><small>${esc((s?.model||say('Harness default'))+(s?.effort?' · '+effortName(s.effort):''))}</small></div>
   ${relay?say`<select data-step="${i}" aria-label="Step type for ${esc(team[i].name)}"><option value="work" ${step==='work'?'selected':''}>Edits files</option><option value="plan" ${step==='plan'?'selected':''}>Checks only</option></select>`:''}
   ${loop?`<span class="sessionFixed">${plan.agents.length===1?say('Works and checks, in two sessions'):n?say('Does the work'):say('Commands and checks')}</span>`:group?say`<span class="sessionFixed">New session in its own copy</span>`:say`<select data-session="${i}" aria-label="Session for ${esc(team[i].name)}"><option value="">Default · ${habit}</option>${Object.entries(policies).map(([k,[label]])=>`<option value="${k}" ${plan.policy[i]===k?'selected':''}>${label}</option>`).join('')}</select>`}
   ${relay||group?say`<input data-focus="${i}" maxlength="500" autocomplete="off" value="${esc(plan.briefs[i]||'')}" placeholder="${relay?say('This step'):say('Focus')} · ${esc(team[i].role)}" aria-label="Focus for ${esc(team[i].name)}">`:''}
   <small class="why"></small></div>`
 }
 function draw(){
  if(!live())return;
  const m=method(),many=plan.agents.length>1;
  form.querySelectorAll('[data-who]').forEach(b=>b.setAttribute('aria-pressed',String(plan.agents.includes(+b.dataset.who))));
  const choices=many?[['plan',say`${plan.agents.length} plans`,say('Read-only. They answer apart, then compare.')],['parallel',say('Parallel work'),say('Separate copies, merged when nothing overlaps.')],['relay',say('Relay'),keep()?say('One works, one checks, until it holds.'):say('One after another in the same folder.')]]
   :[['plan',say('Plan'),say('Read-only. Nothing in the folder changes.')],['solo',say('Work'),say('May change files in the project folder.')],['relay',say('Relay'),say('Works, checks itself and repeats.')]];
  $('#briefMethods').innerHTML=choices.map(([k,label,help])=>`<button type="button" data-method="${k}" aria-pressed="${m===k}"><b>${label}</b><small>${help}</small></button>`).join('');
  $('#briefCrew').innerHTML=plan.agents.map(crewRow).join('');
  const others=crew.filter(i=>!plan.agents.includes(i)&&ready(i)),call=archive()&&plan.exchanges&&['plan','solo'].includes(m)&&t?.member==null&&others.length;
  const allReady=(p?.team||squadSlots()).filter(i=>!plan.agents.includes(i)&&ready(i));
  const loop=keep();
  $('#briefOptions').innerHTML=`${m==='relay'?keepOptions(loop,plan.agents.length,plan.checks):''}${m==='plan'?say`<label class="optionRow"><span>Discussion rounds<small>${plan.rounds===1?say('One independent answer each.'):say('Later rounds share the earlier answers by name.')}</small></span><select id="planRounds">${[1,2,3,4,5].map(n=>`<option ${n===plan.rounds?'selected':''}>${n}</option>`).join('')}</select></label>`:''}
   ${archive()&&!loop?say`<label class="optionRow"><span>Reply rounds<small>${plan.exchanges?say('Agents may wake each other to answer open questions.'):say('Questions wait in the post room for the next turn.')}</small></span><select id="replyRounds">${[0,1,2,3,4].map(n=>`<option value="${n}" ${n===plan.exchanges?'selected':''}>${n||say('Off')}</option>`).join('')}</select></label>`:''}
   ${call?say`<div class="optionRow"><span>On call<small>They only take a turn if someone asks them. Read-only.</small></span><div class="callPick">${others.map(i=>`<button type="button" data-call="${i}" aria-pressed="${plan.onCall.has(i)}">${avatar(i)}${esc(team[i].name)}</button>`).join('')}</div></div>`:''}
   ${plan.agents.length===1&&plan.rounds*(m==='plan')<2&&allReady.length&&!plan.onCall.size?say`<label class="optionRow"><span>Independent review<small>One read-only review in a separate chat afterwards.</small></span><select id="peerTarget"><option value="">None</option>${allReady.map(i=>`<option value="${i}" ${plan.reviewer===i?'selected':''}>${esc(team[i].name)}</option>`).join('')}</select></label>`:''}
   ${m==='solo'?say`<label class="optionRow"><span>Prepare a commit<small>Local commit only. You approve any push on this PC.</small></span><input type="checkbox" id="preparePush" ${plan.push?'checked':''}></label>`:''}
   ${!archive()?say`<label class="optionRow"><span>Recent messages<small>Include up to 14 from this conversation.</small></span><input type="checkbox" id="withHistory" ${plan.history?'checked':''}></label>`:''}`;
  form.querySelectorAll('[data-depth]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.depth===plan.depth)));
  $('#depthNote').textContent=depthNotes[plan.depth];$('#briefParts').hidden=!archive();
  manor.paint();cost();reasons();ask()
 }
 function cost(){
  const n=plan.agents.length,m=method(),loop=keep(),base=m==='plan'?n*plan.rounds:m==='parallel'?n*2:n,extra=archive()?plan.exchanges*(n+(['plan','solo'].includes(m)?plan.onCall.size:0)):0;
  $('#briefCost').textContent=loop?keepCost(loop):n?say`${base} ${base===1?'turn':'turns'}${extra?say`, up to ${extra} more for replies`:''}. Uses your provider quota.`:say('Choose at least one agent.');
  const send=$('#briefSend');send.textContent=m==='plan'?(n>1?say`Ask ${n} agents`:n?say`Ask ${team[plan.agents[0]].name}`:say('Ask')):m==='relay'?say('Start relay'):m==='parallel'?say('Start parallel work'):n?say`Start ${team[plan.agents[0]].name}`:say('Start');
  send.disabled=!n||hub.posting||m==='relay'&&n>6||!field.value.trim()&&!files.length
 }
 // Session reasons come from the same code that will run the turn.
 function reasons(){
  for(const row of form.querySelectorAll('.crewRow')){
   const v=plan.views[row.dataset.row],s=v?.session,el=row.querySelector('.why');
   if(method()==='parallel'||keep()){el.textContent='';continue}
   if(!s){el.textContent='';continue}
   const full=s.used&&s.size?say` · ${Math.round(s.used/s.size*100)}% full`:'';
   el.textContent=s.resume?say`Continues its session · turn ${s.turns+1}${full}`:say`New session · ${say(s.why||'Chosen for this message')}`;
   el.classList.toggle('resumes',!!s.resume)
  }
 }
 function payload(){
  const m=method(),loop=keep(),agents=plan.agents,body={agents,text:field.value.trim(),mode:plan.mode==='plan'?'plan':'work',quote:quote?.id||null,parallel:m==='parallel',settings:agents.map(setting)};
  if(loop)Object.assign(body,{relay:true,persist:{rounds:keepStops[loop].rounds,checks:checkList(plan.checks)}});
  else if(m==='relay')Object.assign(body,{relay:true,steps:agents.map(i=>({agent:i,mode:plan.steps[i]||'work',brief:(plan.briefs[i]||'').trim()}))});
  if(m==='parallel')body.briefs=Object.fromEntries(agents.map(i=>[i,(plan.briefs[i]||'').trim()]).filter(x=>x[1]));
  if(m==='plan')body.maxRounds=plan.rounds;
  if(archive())Object.assign(body,{carry:{depth:plan.depth,parts:[...plan.parts]},exchanges:loop?0:plan.exchanges});
  const calls=[...plan.onCall].filter(i=>!agents.includes(i));
  if(archive()&&plan.exchanges&&calls.length&&['plan','solo'].includes(m))body.onCall=calls;
  const chosen=Object.fromEntries(agents.filter(i=>plan.policy[i]).map(i=>[i,plan.policy[i]]));
  if(m!=='parallel'&&!loop&&Object.keys(chosen).length)body.sessions=chosen;
  if(m==='solo'&&plan.push)body.preparePush=true;
  if($('#peerTarget')&&plan.reviewer!=null&&agents.length===1&&!body.onCall)Object.assign(body,{reviewer:plan.reviewer,reviewSetting:setting(plan.reviewer)});
  if(task)body.task=task.id;
  return body
 }
 function ask(){
  clearTimeout(timer);
  if(!plan.agents.length){$('#briefPreview').innerHTML='';return}
  timer=setTimeout(async()=>{
   const n=++asked,box=$('#briefPreview');
   try{
    const {agents:rows}=await api('briefing',{...payload(),text:field.value.trim()||' ',thread:t?.id||plan.room||null,project:key});
    if(!live()||n!==asked)return;
    plan.views=Object.fromEntries(rows.map(r=>[r.agent,r]));
    const open=new Set([...box.querySelectorAll('details[open]')].map(x=>x.dataset.id)),top=Math.max(1,...rows.map(r=>r.tokens));
    box.innerHTML=rows.map(r=>say`<div class="readRow"><div>${avatar(r.agent)}<b>${esc(team[r.agent].name)}</b><span>about ${kilo(r.tokens)} tokens</span></div>
     <div class="readBar" style="--w:${Math.max(.08,r.tokens/top)}">${r.sections.map(s=>`<i style="flex:${s.tokens};--c:${sectionTones[s.key]||'#9da3c9'}" title="${esc(say(s.title))} · ${kilo(s.tokens)}"></i>`).join('')}<i class="rest" style="flex:${r.base+r.message+r.quote}" title="Message and instructions · ${kilo(r.base+r.message+r.quote)}"></i></div>
     ${r.sections.map(s=>`<details data-id="${r.agent}.${s.key}" ${open.has(r.agent+'.'+s.key)?'open':''}><summary><i style="--c:${sectionTones[s.key]||'#9da3c9'}"></i>${esc(say(s.title))}<small>${s.count>1?s.count+' · ':''}${kilo(s.tokens)}${s.dropped?say` · ${s.dropped} left out`:''}</small></summary><pre>${esc(s.text)}</pre></details>`).join('')||`<small class="quiet">${r.session?.resume?say('Nothing new since its last turn.'):say('Only your message and the working instructions.')}</small>`}${r.session?.resume&&r.session.used?say`<small class="quiet">Its session already holds ${kilo(r.session.used)} tokens.</small>`:''}</div>`).join('');
    manor.paint();reasons()
   }catch(err){if(live()&&n===asked)box.innerHTML=`<p class="quiet">${esc(err.message)}</p>`}
  },240)
 }
 form.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;const d=b.dataset;
  if(d.who!=null){const i=+d.who;plan.agents=plan.agents.includes(i)?plan.agents.filter(x=>x!==i):[...plan.agents,i];plan.onCall.delete(i)}
  else if(d.method){plan.mode=d.method==='plan'?'plan':'work';plan.relay=d.method==='relay'}
  else if(d.depth)plan.depth=d.depth;
  else if(d.call){const i=+d.call;plan.onCall.has(i)?plan.onCall.delete(i):plan.onCall.add(i)}
  else if(d.up!=null||d.down!=null){const i=+(d.up??d.down),n=plan.agents.indexOf(i),m=n+(d.up!=null?-1:1);[plan.agents[n],plan.agents[m]]=[plan.agents[m],plan.agents[n]]}
  else return;
  draw()
 });
 form.addEventListener('change',e=>{
  const el=e.target,d=el.dataset;
  if(d.session!=null){plan.policy[d.session]=el.value;ask();return}
  if(d.step!=null)plan.steps[d.step]=el.value;
  else if(el.id==='planRounds')plan.rounds=+el.value;
  else if(el.id==='replyRounds')plan.exchanges=+el.value;
  else if(el.id==='keepGoing'){plan.keep=+el.value;draw();$('#keepGoing')?.focus();return}
  else if(el.id==='keepChecks'){ask();return}
  else if(el.id==='peerTarget'){plan.reviewer=el.value===''?null:+el.value;return}
  else if(el.id==='preparePush'){plan.push=el.checked;return}
  else if(el.id==='withHistory'){plan.history=el.checked;return}
  else if(el.id==='briefRoom')plan.room=el.value;
  else if(el.closest('#briefParts')){el.checked?plan.parts.add(el.value):plan.parts.delete(el.value)}
  else return;
  draw()
 });
 form.addEventListener('input',e=>{if(e.target===field){cost();ask()}else if(e.target.id==='keepChecks')plan.checks=e.target.value;else if(e.target.id==='keepGoing')$('.keepHead output').textContent=keepStops[+e.target.value].name;else if(e.target.dataset.focus!=null)plan.briefs[e.target.dataset.focus]=e.target.value});
 form.onsubmit=async e=>{
  e.preventDefault();
  const body=payload();if(!body.agents.length||!body.text&&!files.length||hub.posting)return;
  issue.textContent='';hub.posting=true;$('#briefSend').disabled=true;
  try{
   if(!t){
    // Create the conversation once, even if sending has to be retried.
    const id=plan.room||made||(made=(await api('new',{title:(task?task.ref+' ':'')+headline(body.text),member:null,project:key})).id);
    await refreshCatalog();t=find(id);if(!t)throw Error(say('The conversation was created. Open it from the sidebar.'))
   }
   const full={...body,thread:t.id,project:t.project,guideRev:t.guideRev},signature=JSON.stringify([full,plan.history,files.map(f=>f.key)]);
   if(hub.request?.signature!==signature)hub.request={signature,id:crypto.randomUUID()};
   await sendWithFiles({...full,id:hub.request.id,history:!archive()&&!!plan.history,confirmed:true},files);
   releaseFiles(t.id,files);hub.request=null;
   for(const slot of new Set([t.id,key]))write('briefing.'+slot,JSON.stringify({depth:plan.depth,parts:[...plan.parts],rounds:plan.rounds,exchanges:plan.exchanges,keep:plan.keep,checks:plan.checks}));
   if(form.isConnected)modal.close();
   done?.();
   if(isHome||current!==t)chooseView(t.id);
   if(hub.polling)await hub.polling.catch(()=>{});
   await refreshHub().catch(()=>notify(say('Saved. Reconnecting to the workspace…')));
   if(current===t){drawRouting();$('#feed').scrollTop=$('#feed').scrollHeight}
  }catch(err){if(live())issue.textContent=err.message||say('Could not send. Your text is intact.');else notify(err.message||say('Could not send. Your text is intact.'))}
  finally{hub.posting=false;drawAttachments();if(live())cost()}
 };
 draw();
 if(!text)field.focus();else $('#briefSend').focus({preventScroll:true})
}
