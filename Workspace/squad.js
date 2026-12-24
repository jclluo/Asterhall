'use strict';
// Model choices are Asterhall-local. Running jobs retain the settings reviewed at Send.
function settingSummary(i) {
 const setting=agentSetting(i)||{};
 return (setting.model||'Provider default')+' · '+(setting.effort?setting.effort[0].toUpperCase()+setting.effort.slice(1):'Default effort');
}
function showAgent(i){
 const a=hub.agents[i],p=team[i];
 if(!a||!hub.models?.[i])return notify('Waiting for Asterhall…');
 const project=activeProject(),scope=project?.team.includes(i)?project:null;
 const selected=agentSetting(i,scope),ids=hub.models[i];
 const option=(id,value,title=id)=>`<option value="${esc(id)}" ${id===value?'selected':''}>${esc(title)}</option>`;
 const custom=selected.model&&!ids.includes(selected.model);
 const current=custom?'custom':selected.model;
 const modelLabel=p.provider==='deepseek'?'Desktop default':'Provider default';
 dialog(p.name,`<div class="bio" style="--t:${p.tint}">${avatar(i,true)}<div><h3>${esc(a.engine)}</h3>
 <p>${esc(p.role)} · ${esc(p.work)}</p></div></div>
 <div class="checkBar"><span id="agentHealth" role="status"></span><button id="scanNow">Check now</button></div>
 <div class="plugInfo">${esc(hub.plugins?.[i]||'Native profile')} · CLI profile</div>
 <form id="agentOptions" class="agentOptions">
 <div class="settingScope">${scope?`<span>${icon('layers')} ${esc(scope.title)}</span><label><input id="inheritOptions" type="checkbox" ${scope.settings[i]?'':'checked'}> Use global settings</label>`:'Global settings'}</div>
 <label>Model<select id="modelChoice">${option('',current,modelLabel)}${ids.map(id=>option(id,current)).join('')}${p.provider==='deepseek'?'':option('custom',current,'Other model ID…')}</select></label>
 <label id="customLabel" hidden>Model ID<input id="customModel" maxlength="96" autocomplete="off" value="${custom?esc(selected.model):''}"></label>
 <label>Thinking effort<select id="effortChoice">${option('',selected.effort,'Provider default')}${hub.efforts[i].map(v=>option(v,selected.effort,v[0].toUpperCase()+v.slice(1))).join('')}</select></label>
 <small id="modelHelp"></small>
 <div role="alert" class="issue" id="settingError"></div>
 <div class="bottomButtons"><button type="button" id="resetChoice">Reset</button><button class="primary" type="submit">Save settings</button></div>
 </form>
 <div class="bottomButtons profileLinks">${btn('find:'+i,'Locate in house','house','Locate in house')}${btn('newDM:'+i,'New direct message','message','New chat')}</div>`);
 const form=$('#agentOptions'),model=$('#modelChoice'),effort=$('#effortChoice'),other=$('#customModel');
 const inherit=$('#inheritOptions');
 const health=$('#agentHealth'),scan=$('#scanNow'),issue=$('#settingError');
 function update(){
   const a=hub.agents[i];
   health.textContent=a.installed?'Connected · '+a.version:'Unavailable · Rechecking automatically';
   health.classList.toggle('online',a.installed)
 }
 form.refreshHealth=update;update();
 scan.onclick=async()=>{
   scan.disabled=true;scan.textContent='Checking…';
   try{
     const data=await api('rescan',{});
     hub.agents=data.agents;
     team.forEach((p,n)=>p.state=!hub.agents[n].installed?'Unavailable':p.working?'Working':'Idle');
     update();drawCards();
   }catch{health.textContent='Check failed. Retrying automatically.'}
   finally{scan.disabled=false;scan.textContent='Check now'}
 };
 function sync(){
   $('#customLabel').hidden=model.value!=='custom';other.required=model.value==='custom';
   for(const o of effort.options){
     o.disabled=p.provider==='codex'&&((model.value==='gpt-5.5'&&['max','ultra'].includes(o.value))||(model.value.includes('luna')&&o.value==='ultra'));
     if(o.disabled&&o.selected)effort.value=''
   }
   $('#modelHelp').textContent=(scope?'Applies to future runs in this project. ':'Applies to future Asterhall runs. ')+(p.provider==='deepseek'&&!model.value&&effort.value?'An effort override uses deepseek-flash.':'Availability depends on your provider and account.');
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
    if(model.value==='custom'&&!setting.model)throw Error('Enter a model ID.');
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
function assignmentMarkup(agents,group){
 return `<section class="assignmentList">${agents.map(i=>`<div class="assignment">
   <div>${avatar(i)}<div><b>${esc(team[i].name)}</b><small>${esc(settingSummary(i))}</small></div></div>
   ${group?`<input data-brief="${i}" aria-label="Assignment for ${team[i].name}" placeholder="Optional focus · ${esc(team[i].role)}" maxlength="500" autocomplete="off">`:''}
  </div>`).join('')}</section>`;
}
async function reviewChanges(id){
 dialog('Review changes','<section id="changeList">Reading saved versions…</section>');
 const list=$('#changeList');
 try{
  const data=await api('changes?batch='+id);
  if(!list.isConnected)return;
  const held=data.changes.filter(c=>c.choice==null),done=data.changes.filter(c=>c.choice!=null);
  const person=i=>i===-1?'Kept project version':team[i].name;
  const rows=held.map(c=>`<button class="reviewRow" data-action="diff:${id}:${c.index}"><span>${esc(c.path)}<small>${esc(c.reason)} · ${c.authors.map(person).join(', ')}</small></span>${icon('go')}</button>`);
  list.innerHTML=`<small>${esc(data.folder)}</small><p>${held.length} awaiting review · ${done.length} settled</p>${rows.join('')}
   ${done.length?`<details class="book"><summary>Settled files · ${done.length}</summary>${done.map(c=>`<div class="reviewRow"><span>${esc(c.path)}<small>${person(c.choice)}</small></span></div>`).join('')}</details>`:''}
   <small>Saved locally under AsterhallData/parallel/${esc(id)}</small>`
 }catch(err){list.textContent=err.message}
}
async function compareChange(id,index){
 dialog('Choose a version',`<section id="diffList">Comparing files…</section>${btn('reviewRun:'+id,'Back to changes','back','All changes')}`);
 const list=$('#diffList');
 try{
  const data=await api('changes?batch='+id+'&index='+index);
  if(!list.isConnected)return;
  list.innerHTML=`<p>${esc(data.folder)} / ${esc(data.path)} · Compare against the project</p>
   <button class="primary" data-choose="-1">Keep project version</button>
   ${data.variants.map(v=>`<div class="variant"><b>${team[v.agent].name}</b><pre>${esc(v.diff)}</pre>
   <button data-choose="${v.agent}">${v.delete?'Approve deletion':'Use '+team[v.agent].name+'’s file'}</button></div>`).join('')}
   <small>Preview limited to 500 lines and 6,000 characters. Check the full files in AsterhallData/parallel/${esc(id)}/${index} before applying.</small>
   <div id="reviewError" role="alert" class="issue"></div>`;
  list.onclick=async e=>{
    const b=e.target.closest('[data-choose]');if(!b||b.disabled)return;
    if(!b.dataset.confirm){
      for(const el of list.querySelectorAll('[data-confirm]')){el.textContent=el.dataset.confirm;delete el.dataset.confirm}
      b.dataset.confirm=b.textContent;b.textContent='Confirm · '+b.textContent;return
    }
    const error=$('#reviewError');b.disabled=true;
    try{
      await api('resolve',{batch:id,index,agent:Number(b.dataset.choose),confirmed:true});
      if(list.isConnected)reviewChanges(id);refreshHub().catch(()=>{});
    }catch(err){error.textContent=err.message;b.disabled=false}
  };
 }catch(err){list.textContent=err.message}
}
