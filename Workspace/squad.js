'use strict';
// Model choices are Asterhall-local. Running jobs retain the settings reviewed at Send.
const effortName=v=>say(v[0].toUpperCase()+v.slice(1));
function settingSummary(i) {
 const setting=agentSetting(i)||{};
 return (modelTitle(harnessOf(i),setting.model)||say('Harness default'))+' · '+(setting.effort?effortName(setting.effort):say('Default effort'));
}
function showAgent(i){
 const a=hub.agents[i],p=team[i];
 if(p?.removed)return removedAgents();
 if(!a||!harnessOf(i))return notify(say('Waiting for Asterhall…'));
 const project=activeProject(),scope=project?.team.includes(i)?project:null,h=harnessOf(i);
 const selected=agentSetting(i,scope);
 dialog(p.name,say`<div class="bio" style="--t:${p.tint}">${avatar(i,true)}<div><h3>${esc(a.engine)}</h3>
 <p>${esc(p.role)} · ${esc(say(p.work))}</p>${btn('editAgent:'+i,say`Edit ${p.name}`,'pen',say('Edit'),'editBot')}${btn('copyAgent:'+i,say`Duplicate ${p.name}`,'copy',say('Duplicate'),'editBot')}</div></div>
 <div class="checkBar"><span id="agentHealth" role="status"></span><button id="scanNow">Check now</button></div>
 <div class="plugInfo">${h.native?say`${esc(say(hub.plugins?.[i]||'Native profile'))} · CLI profile`:say('Runs through the Agent Client Protocol')}</div>
 <form id="agentOptions" class="agentOptions">
 <div class="settingScope">${scope?say`<span>${icon('layers')} ${esc(scope.title)}</span><label><input id="inheritOptions" type="checkbox" ${scope.settings[i]?'':'checked'}> Use global settings</label>`:say('Global settings')}</div>
 ${choiceFields(h,selected)}
 <small id="modelHelp"></small>
 <div role="alert" class="issue" id="settingError"></div>
 <div class="bottomButtons"><button type="button" id="resetChoice">Reset</button><button class="primary" type="submit">Save settings</button></div>
 </form>
 ${sessionPanel(i)}
 <div class="bottomButtons profileLinks">${btn('find:'+i,say('Find in the hall'),'house',say('Find in the hall'))}${btn('newDM:'+i,say('New direct message'),'message',say('New chat'))}</div>`);
 bindSessions();
 const form=$('#agentOptions'),inherit=$('#inheritOptions');
 const health=$('#agentHealth'),scan=$('#scanNow'),issue=$('#settingError');
 function update(){
   const a=hub.agents[i];
   health.textContent=a.installed?(a.version?say`Connected · ${a.version}`:say('Found on this PC')):say('Unavailable · Rechecking automatically');
   health.classList.toggle('online',a.installed)
 }
 form.refreshHealth=update;update();
 // The check also asks the harness which models it offers.
 scan.onclick=async()=>{
   scan.disabled=true;scan.textContent=say('Checking…');
   try{
     const {harness}=await squadApi('check',{id:p.provider});
     await refreshHub();
     if(!form.isConnected)return;
     showAgent(i);
     if(!harness.ok)notify(say(harness.note));
     else notify(harness.models.length?say`${esc(p.engine)} offers ${harness.models.length} models.`:say`${esc(p.engine)} is connected.`)
   }catch(err){health.textContent=err.message}
   finally{scan.disabled=false;scan.textContent=say('Check now')}
 };
 const note=()=>{
   const value=choice.value();
   $('#modelHelp').textContent=[scope?say('Applies to future runs in this project.'):say('Applies to future Asterhall runs.'),
    h.id==='deepseek'&&!value.model&&value.effort?say('An effort override uses deepseek-flash.'):say('Availability depends on your account.'),readOnlyNote(h)].filter(Boolean).join(' ')
 };
 const choice=bindChoice(form,h,()=>{if(inherit)inherit.checked=false;note()});note();
 if(inherit)inherit.onchange=()=>{choice.set(inherit.checked?hub.settings[i]:selected);note()};
 $('#resetChoice').onclick=()=>{if(inherit)inherit.checked=false;choice.set(hub.defaults[i]);note()};
 form.onsubmit=async e=>{
   e.preventDefault();const submit=form.querySelector('.primary');submit.disabled=true;
   try{
    const saved=await api('settings',{agent:i,setting:choice.value(),project:scope?.id,inherit:!!inherit?.checked});
    if(saved.projects)hub.projects=saved.projects;else hub.settings[i]=saved.setting;
    drawCards();if(projectPage)projectBoard();if(!isHome)drawRouting();
    if(form.isConnected){modal.close();notify(p.name+' · '+settingSummary(i))}
   }catch(err){issue.textContent=err.message}
   finally{submit.disabled=false}
 }
}
function updateSelection(next){
 const many=next.length>1,wasMany=hub.selected.length>1;
 if(many!==wasMany||!next.length)hub.mode=many?'work':'plan';
 hub.selected=next;
}
async function reviewChanges(id){
 dialog(say('Review changes'),say`<section id="changeList">Reading saved versions…</section>`);
 const list=$('#changeList');
 try{
  const data=await api('changes?batch='+id);
  if(!list.isConnected)return;
  const held=data.changes.filter(c=>c.choice==null),done=data.changes.filter(c=>c.choice!=null);
  const person=i=>i===-1?say('Kept project version'):team[i].name;
  const rows=held.map(c=>`<button class="reviewRow" data-action="diff:${id}:${c.index}"><span>${esc(c.path)}<small>${esc(say(c.reason))} · ${c.authors.map(person).join(locale?'、':', ')}</small></span>${icon('go')}</button>`);
  list.innerHTML=say`<small>${esc(data.folder)}</small><p>${held.length} awaiting review · ${done.length} settled</p>${rows.join('')}
   ${done.length?say`<details class="book"><summary>Settled files · ${done.length}</summary>${done.map(c=>`<div class="reviewRow"><span>${esc(c.path)}<small>${person(c.choice)}</small></span></div>`).join('')}</details>`:''}
   <small>Saved locally under AsterhallData/parallel/${esc(id)}</small>`
 }catch(err){list.textContent=err.message}
}
async function compareChange(id,index){
 dialog(say('Choose a version'),say`<section id="diffList">Comparing files…</section>${btn('reviewRun:'+id,say('Back to changes'),'back',say('All changes'))}`);
 const list=$('#diffList');
 try{
  const data=await api('changes?batch='+id+'&index='+index);
  if(!list.isConnected)return;
  list.innerHTML=say`<p>${esc(data.folder)} / ${esc(data.path)} · Compare against the project</p>
   <button class="primary" data-choose="-1">Keep project version</button>
   ${data.variants.map(v=>`<div class="variant"><b>${team[v.agent].name}</b><pre>${esc(v.diff)}</pre>
   <button data-choose="${v.agent}">${v.delete?say('Approve deletion'):say`Use ${team[v.agent].name}’s file`}</button></div>`).join('')}
   <small>Preview limited to 500 lines and 6,000 characters. Check the full files in AsterhallData/parallel/${esc(id)}/${index} before applying.</small>
   <div id="reviewError" role="alert" class="issue"></div>`;
  list.onclick=async e=>{
    const b=e.target.closest('[data-choose]');if(!b||b.disabled)return;
    if(!b.dataset.confirm){
      for(const el of list.querySelectorAll('[data-confirm]')){el.textContent=el.dataset.confirm;delete el.dataset.confirm}
      b.dataset.confirm=b.textContent;b.textContent=say`Confirm · ${b.textContent}`;return
    }
    const error=$('#reviewError');b.disabled=true;
    try{
      await api('resolve',{batch:id,index,agent:Number(b.dataset.choose),confirmed:true});
      if(list.isConnected)reviewChanges(id);refreshHub().catch(()=>{});
    }catch(err){error.textContent=err.message;b.disabled=false}
  };
 }catch(err){list.textContent=err.message}
}

// --- Membership. An agent's ID and harness are permanent. Its name is a label that can change.
const tints=['#ffbb86','#f2a7c3','#e5a3ee','#c6bcff','#89d4fa','#84d8c8','#a9d98a','#f0d27a','#c9c4b8'];
async function changeSquad(args){
 const result=await api('squad',args);
 if(hub.polling)await hub.polling.catch(()=>{});
 await refreshHub();
 return result
}
async function editAgent(i=null,{like=null,harness=''}={}){
 const p=i==null?null:team[i],project=activeProject(),twin=team[like];
 let list=[],former=[...(p?.former||[])];
 if(!p)try{list=(await squadApi('harnesses')).harnesses}catch(err){return notify(err.message)}
 const used=squadSlots().map(n=>team[n].tint.toLowerCase());
 let tint=p?.tint||tints.find(c=>!used.includes(c))||tints[0];
 let chosen=harness||twin?.provider||(list.find(x=>x.installed)||list[0])?.id;
 const names_=new Set(team.flatMap(b=>[b.name,...(b.former||[])])),again=twin&&[2,3,4,5,6,7,8,9,10,11,12,13].map(n=>twin.name.replace(/ \d+$/,'').slice(0,21)+' '+n).find(n=>!names_.has(n));
 const joined=x=>twin?x.team.includes(like):x===project;
 dialog(p?say`Edit ${p.name}`:twin?say`Duplicate ${twin.name}`:say('Add an agent'),say`<form id="agentForm" class="catalogForm">
  <div class="agentLook"><canvas width="112" height="120" aria-hidden="true"></canvas><div>
   <label>Name<input id="agentName" required maxlength="24" autocomplete="off" value="${esc(p?.name||again||'')}"></label>
   <div class="field"><span>Color</span><div class="tints" role="group" aria-label="Color">${tints.map(c=>`<button type="button" data-tint="${c}" style="--t:${c}" aria-label="${c}"></button>`).join('')}<input type="color" id="agentTint" aria-label="Other color" title="Other color"></div></div></div></div>
  <label>Role<input id="agentRole" required maxlength="80" autocomplete="off" value="${esc((p||twin)?.role||'')}" placeholder="What this agent is best at"></label>
  ${p?`<small>${esc(p.engine)} · ${esc(p.id)}</small>`:say`<label>Harness<select id="agentHarness"></select></label>
  <div class="checkBar harnessBar"><span role="status"></span><button type="button">Check now</button></div>
  <div class="choicePair"></div>
  <small>${twin?say('The new agent works the same way, with its own name, chats and memory.'):say('Several agents can share a harness. The harness stays with the agent, the model can change at any time.')}</small>
  ${hub.projects.length?say`<fieldset><legend>Project access</legend>${hub.projects.map(x=>`<label><span>${esc(x.title)}</span><input type="checkbox" name="projects" value="${x.id}" ${joined(x)?'checked':''}></label>`).join('')}</fieldset>`:''}`}
  <div class="formerNames"></div>
  <div role="alert" class="issue"></div>
  <div class="bottomButtons">${p?btn('removeAgent:'+i,say`Remove ${p.name}`,'trash',say('Remove from squad'),'quietDanger'):''}<span class="spacer"></span><button class="primary" type="submit">${p?say('Save changes'):say('Add to squad')}</button></div></form>`);
 const form=$('#agentForm'),name=$('#agentName'),issue=form.querySelector('.issue'),other=$('#agentTint'),canvas=form.querySelector('canvas');
 form.querySelector('[data-action]')?.setAttribute('type','button');
 const look=()=>{
  const c=canvas.getContext('2d');c.clearRect(0,0,112,120);
  c.drawImage(asterhallFrame({id:p?.id||'new agent',tint},0,'idle'),0,0,112,120);
  other.value=tint;form.querySelectorAll('[data-tint]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tint===tint.toLowerCase())))
 };
 const names=()=>{
  const list=[...(p&&name.value.trim()&&name.value.trim()!==p.name?[p.name]:[]),...former].filter(x=>x!==name.value.trim());
  form.querySelector('.formerNames').innerHTML=list.length?say`<span>Also answers to</span>${list.map(x=>`<span class="nameChip">${esc(x)}${former.includes(x)?`<button type="button" data-forget="${esc(x)}" title="${esc(say('Remove this name'))}" aria-label="${esc(say`Stop answering to ${x}`)}">${icon('close')}</button>`:''}</span>`).join('')}<small>Teammates, mentions and older messages keep finding this agent under these names.</small>`:''
 };
 form.addEventListener('click',e=>{
  const b=e.target.closest('[data-tint],[data-forget]');if(!b)return;
  if(b.dataset.tint){tint=b.dataset.tint;look()}else{former=former.filter(x=>x!==b.dataset.forget);names()}
 });
 other.oninput=()=>{tint=other.value;look()};name.oninput=names;look();names();name.focus();if(twin)name.select();
 let choice=null;
 if(!p){
  const pick=$('#agentHarness'),bar=form.querySelector('.harnessBar'),state=bar.firstElementChild,again=bar.lastElementChild,pair=form.querySelector('.choicePair'),submit=form.querySelector('.primary');
  const now=()=>list.find(x=>x.id===chosen);
  const options=()=>{
   const row=h=>`<option value="${esc(h.id)}" ${h.id===chosen?'selected':''}>${esc(h.name)}</option>`,here=list.filter(h=>h.installed),away=list.filter(h=>!h.installed);
   pick.innerHTML=say`<optgroup label="On this PC">${here.map(row).join('')}</optgroup><optgroup label="Not found on this PC">${away.map(row).join('')}</optgroup><option value="+">Another harness…</option>`
  };
  const draw=(setting={model:'',effort:''})=>{
   const h=now(),[tone,text]=harnessState(h),note=readOnlyNote(h);
   state.className=tone==='good'?'online':tone;state.innerHTML=text+(!h.installed&&h.site?` · <a href="${esc(h.site)}" target="_blank" rel="noreferrer">${say('How to install')}</a>`:'')+(note?`<small>${note}</small>`:'');
   pair.innerHTML=choiceFields(h,setting);choice=bindChoice(pair,h);submit.disabled=!h.installed
  };
  const check=async()=>{
   const id=chosen,setting=choice.value();again.disabled=true;state.className='';state.textContent=say('Connecting…');
   try{
    const {harness}=await squadApi('check',{id});list=list.map(h=>h.id===id?harness:h);
    if(form.isConnected&&chosen===id){options();draw(harness.models.some(m=>m.id===setting.model)||harness.native?setting:harness.usual)}
   }catch(err){if(form.isConnected&&chosen===id)state.textContent=err.message}
   finally{again.disabled=false}
  };
  // A harness that was never opened is asked for its models once. No prompt is sent.
  const enter=setting=>{draw(setting);if(now().installed&&!now().native&&!now().checked)check()};
  pick.onchange=()=>{if(pick.value==='+')return harnessForm();chosen=pick.value;enter(now().usual)};
  again.onclick=check;options();enter(twin?agentSetting(like,null):now().usual)
 }
 form.onsubmit=async e=>{
  e.preventDefault();const submit=form.querySelector('.primary');submit.disabled=true;issue.textContent='';
  const base={name:name.value.trim(),role:$('#agentRole').value.trim(),tint};
  try{
   const saved=await changeSquad(p?{do:'edit',agent:i,...base,forget:(p.former||[]).filter(x=>!former.includes(x))}
    :{do:'add',...base,provider:chosen,...choice.value(),...(twin?{like}:{}),projects:new FormData(form).getAll('projects')});
   if(!form.isConnected)return;
   if(p){modal.close();notify(base.name===p.name?say('Changes saved.'):say`${p.name} is now ${base.name}. The team knows both names.`)}
   else{await squadRoom(saved.agent);notify(say`${base.name} joined the squad.`)}
  }catch(err){issue.textContent=err.message}
  finally{submit.disabled=false}
 }
}
function removeAgent(i,room){
 const p=team[i];
 dialog(say`Remove ${p.name}?`,say`<p>${esc(p.name)} stops taking turns and leaves the hall, the pickers and every project team. Messages, chats and files stay where they are. You can bring ${esc(p.name)} back at any time.</p>
 <div role="alert" class="issue"></div><div class="bottomButtons">${btn(room?'squadRoom':'dismiss',say('Cancel'),'',say('Cancel'))}<button id="confirmRemove" class="danger">Remove from squad</button></div>`);
 $('#confirmRemove').onclick=async e=>{
  const b=e.currentTarget,issue=modal.querySelector('.issue');b.disabled=true;
  try{await changeSquad({do:'remove',agent:i});room?await squadRoom():modal.close();notify(say`${p.name} was removed. Its history stays.`)}
  catch(err){issue.textContent=err.message;b.disabled=false}
 }
}
function removedAgents(){
 const rows=team.flatMap((b,i)=>b.removed?[i]:[]);
 if(!rows.length)return notify(say('No removed agents.'));
 dialog(say('Removed agents'),say`<p>They keep their messages and chats, and return to the same project teams.</p>${rows.map(i=>`<form class="removedRow" data-restore="${i}">${avatar(i)}<span><b>${esc(team[i].name)}</b><small>${esc(team[i].engine)} · ${esc(team[i].role)}</small></span><button class="primary" type="submit">${say('Bring back')}</button>
  <div class="newName" hidden><input maxlength="24" autocomplete="off" aria-label="${esc(say('New name'))}" placeholder="${esc(say('New name'))}"></div><div role="alert" class="issue"></div></form>`).join('')}`);
 modal.querySelectorAll('[data-restore]').forEach(form=>form.onsubmit=async e=>{
  e.preventDefault();const i=+form.dataset.restore,b=form.querySelector('button'),field=form.querySelector('input'),name=field.value.trim();b.disabled=true;
  try{await changeSquad({do:'restore',agent:i,...(name?{name}:{})});modal.close();notify(say`${team[i].name} is back in the squad.`)}
  catch(err){form.querySelector('.issue').textContent=err.message;form.querySelector('.newName').hidden=false;field.focus();b.disabled=false}
 })
}
Object.assign(commands,{addAgent:harness=>editAgent(null,{harness}),editAgent:i=>editAgent(+i),removeAgent:(i,room)=>removeAgent(+i,room),removedAgents});
