'use strict';
// Model choices are Asterhall-local. Running jobs retain the settings reviewed at Send.
const effortName=v=>say(v[0].toUpperCase()+v.slice(1));
function settingSummary(i) {
 const setting=agentSetting(i)||{};
 return (setting.model||say('Provider default'))+' · '+(setting.effort?effortName(setting.effort):say('Default effort'));
}
function showAgent(i){
 const a=hub.agents[i],p=team[i];
 if(p?.removed)return removedAgents();
 if(!a||!hub.models?.[i])return notify(say('Waiting for Asterhall…'));
 const project=activeProject(),scope=project?.team.includes(i)?project:null;
 const selected=agentSetting(i,scope),ids=hub.models[i];
 const option=(id,value,title=id)=>`<option value="${esc(id)}" ${id===value?'selected':''}>${esc(title)}</option>`;
 const custom=selected.model&&!ids.includes(selected.model);
 const current=custom?'custom':selected.model;
 const modelLabel=p.provider==='deepseek'?say('Desktop default'):say('Provider default');
 dialog(p.name,say`<div class="bio" style="--t:${p.tint}">${avatar(i,true)}<div><h3>${esc(a.engine)}</h3>
 <p>${esc(p.role)} · ${esc(say(p.work))}</p>${btn('editAgent:'+i,say`Edit ${p.name}`,'pen',say('Edit'),'editBot')}</div></div>
 <div class="checkBar"><span id="agentHealth" role="status"></span><button id="scanNow">Check now</button></div>
 <div class="plugInfo">${esc(say(hub.plugins?.[i]||'Native profile'))} · CLI profile</div>
 <form id="agentOptions" class="agentOptions">
 <div class="settingScope">${scope?say`<span>${icon('layers')} ${esc(scope.title)}</span><label><input id="inheritOptions" type="checkbox" ${scope.settings[i]?'':'checked'}> Use global settings</label>`:say('Global settings')}</div>
 <label>Model<select id="modelChoice">${option('',current,modelLabel)}${ids.map(id=>option(id,current)).join('')}${p.provider==='deepseek'?'':option('custom',current,say('Other model ID…'))}</select></label>
 <label id="customLabel" hidden>Model ID<input id="customModel" maxlength="96" autocomplete="off" value="${custom?esc(selected.model):''}"></label>
 <label>Thinking effort<select id="effortChoice">${option('',selected.effort,say('Provider default'))}${hub.efforts[i].map(v=>option(v,selected.effort,effortName(v))).join('')}</select></label>
 <small id="modelHelp"></small>
 <div role="alert" class="issue" id="settingError"></div>
 <div class="bottomButtons"><button type="button" id="resetChoice">Reset</button><button class="primary" type="submit">Save settings</button></div>
 </form>
 ${sessionPanel(i)}
 <div class="bottomButtons profileLinks">${btn('find:'+i,say('Find in the hall'),'house',say('Find in the hall'))}${btn('newDM:'+i,say('New direct message'),'message',say('New chat'))}</div>`);
 bindSessions();
 const form=$('#agentOptions'),model=$('#modelChoice'),effort=$('#effortChoice'),other=$('#customModel');
 const inherit=$('#inheritOptions');
 const health=$('#agentHealth'),scan=$('#scanNow'),issue=$('#settingError');
 function update(){
   const a=hub.agents[i];
   health.textContent=a.installed?say`Connected · ${a.version}`:say('Unavailable · Rechecking automatically');
   health.classList.toggle('online',a.installed)
 }
 form.refreshHealth=update;update();
 scan.onclick=async()=>{
   scan.disabled=true;scan.textContent=say('Checking…');
   try{
     const data=await api('rescan',{});
     hub.agents=data.agents;
     team.forEach((p,n)=>p.state=!hub.agents[n].installed?say('Unavailable'):p.working?say('Working'):hub.jobs.some(j=>j.agent===n)?say('Next in line'):say('Idle'));
     update();drawCards();
   }catch{health.textContent=say('Check failed. Retrying automatically.')}
   finally{scan.disabled=false;scan.textContent=say('Check now')}
 };
 function sync(){
   $('#customLabel').hidden=model.value!=='custom';other.required=model.value==='custom';
   for(const o of effort.options){
     o.disabled=p.provider==='codex'&&((model.value==='gpt-5.5'&&['max','ultra'].includes(o.value))||(model.value.includes('luna')&&o.value==='ultra'));
     if(o.disabled&&o.selected)effort.value=''
   }
   $('#modelHelp').textContent=(scope?say('Applies to future runs in this project. '):say('Applies to future Asterhall runs. '))+(p.provider==='deepseek'&&!model.value&&effort.value?say('An effort override uses deepseek-flash.'):say('Availability depends on your provider and account.'));
 }
 model.onchange=effort.onchange=other.oninput=()=>{if(inherit)inherit.checked=false;sync()};sync();
 if(inherit)inherit.onchange=()=>{
  const choice=inherit.checked?hub.settings[i]:selected;
  model.value=choice.model&&!ids.includes(choice.model)?'custom':choice.model;
  other.value=model.value==='custom'?choice.model:'';effort.value=choice.effort;sync();
 };
 $('#resetChoice').onclick=()=>{if(inherit)inherit.checked=false;model.value=p.provider==='claude'?'opus':'';effort.value=['codex','claude'].includes(p.provider)?'high':'';other.value='';sync()};
 form.onsubmit=async e=>{
   e.preventDefault();const submit=form.querySelector('.primary');submit.disabled=true;
   try{
    const setting={model:model.value==='custom'?other.value.trim():model.value,effort:effort.value};
    if(model.value==='custom'&&!setting.model)throw Error(say('Enter a model ID.'));
    const saved=await api('settings',{agent:i,setting,project:scope?.id,inherit:!!inherit?.checked});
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

// --- Membership. An agent's ID and provider are permanent. Its name is a label that can change.
const tints=['#ffbb86','#f2a7c3','#e5a3ee','#c6bcff','#89d4fa','#84d8c8','#a9d98a','#f0d27a','#c9c4b8'];
async function changeSquad(args){
 const result=await api('squad',args);
 if(hub.polling)await hub.polling.catch(()=>{});
 await refreshHub();
 return result
}
async function editAgent(i=null){
 const p=i==null?null:team[i],project=activeProject();
 let providers=[],former=[...(p?.former||[])];
 if(!p)try{providers=(await api('squad',{do:'providers'})).providers}catch(err){return notify(err.message)}
 const used=squadSlots().map(n=>team[n].tint.toLowerCase());
 let tint=p?.tint||tints.find(c=>!used.includes(c))||tints[0];
 const first=providers.find(x=>x.installed)?.id;
 dialog(p?say`Edit ${p.name}`:say('Add an agent'),say`<form id="agentForm" class="catalogForm">
  <div class="agentLook"><canvas width="112" height="120" aria-hidden="true"></canvas><div>
   <label>Name<input id="agentName" required maxlength="24" autocomplete="off" value="${esc(p?.name||'')}"></label>
   <div class="field"><span>Color</span><div class="tints" role="group" aria-label="Color">${tints.map(c=>`<button type="button" data-tint="${c}" style="--t:${c}" aria-label="${c}"></button>`).join('')}<input type="color" id="agentTint" aria-label="Other color" title="Other color"></div></div></div></div>
  <label>Role<input id="agentRole" required maxlength="80" autocomplete="off" value="${esc(p?.role||'')}" placeholder="What this agent is best at"></label>
  ${p?`<small>${esc(p.engine)} · ${esc(p.id)}</small>`:say`<label>Provider<select id="agentProvider">${providers.map(x=>`<option value="${x.id}" ${x.id===first?'selected':''}>${esc(x.name)}${x.installed?'':say(' · Not found on this PC')}</option>`).join('')}</select></label>
  <small>Several agents can share one provider. The provider stays with the agent.</small>
  ${hub.projects.length?say`<fieldset><legend>Project access</legend>${hub.projects.map(x=>`<label><span>${esc(x.title)}</span><input type="checkbox" name="projects" value="${x.id}" ${x===project?'checked':''}></label>`).join('')}</fieldset>`:''}`}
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
 other.oninput=()=>{tint=other.value;look()};name.oninput=names;look();names();name.focus();
 form.onsubmit=async e=>{
  e.preventDefault();const submit=form.querySelector('.primary');submit.disabled=true;issue.textContent='';
  const base={name:name.value.trim(),role:$('#agentRole').value.trim(),tint};
  try{
   const saved=await changeSquad(p?{do:'edit',agent:i,...base,forget:(p.former||[]).filter(x=>!former.includes(x))}
    :{do:'add',...base,provider:$('#agentProvider').value,projects:new FormData(form).getAll('projects')});
   if(!form.isConnected)return;
   if(p){modal.close();notify(base.name===p.name?say('Changes saved.'):say`${p.name} is now ${base.name}. The team knows both names.`)}
   else{showAgent(saved.agent);notify(say`${base.name} joined the squad.`)}
  }catch(err){issue.textContent=err.message}
  finally{submit.disabled=false}
 }
}
function removeAgent(i){
 const p=team[i];
 dialog(say`Remove ${p.name}?`,say`<p>${esc(p.name)} stops taking turns and leaves the hall, the pickers and every project team. Messages, chats and files stay where they are. You can bring ${esc(p.name)} back at any time.</p>
 <div role="alert" class="issue"></div><div class="bottomButtons">${btn('dismiss',say('Cancel'),'',say('Cancel'))}<button id="confirmRemove" class="danger">Remove from squad</button></div>`);
 $('#confirmRemove').onclick=async e=>{
  const b=e.currentTarget,issue=modal.querySelector('.issue');b.disabled=true;
  try{await changeSquad({do:'remove',agent:i});modal.close();notify(say`${p.name} was removed. Its history stays.`)}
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
Object.assign(commands,{addAgent:()=>editAgent(),editAgent:i=>editAgent(+i),removeAgent:i=>removeAgent(+i),removedAgents});
