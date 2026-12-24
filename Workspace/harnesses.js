'use strict';
// The squad room: every agent under the harness it runs on, plus the harnesses themselves.
const harnessOf=i=>hub.harnesses?.[team[i]?.provider];
const modelTitle=(h,id)=>h?.models.find(m=>m.id===id)?.name||id;
const modelName=i=>{const id=agentSetting(i)?.model;return id?modelTitle(harnessOf(i),id):''};
const squadApi=(what,args={})=>api('squad',{do:what,...args});

// --- Model and effort. The same two fields serve new agents and the agent card.
const ownModel=h=>h.id!=='deepseek'&&(h.native||!h.models.length);
function choiceFields(h,setting){
 const custom=setting.model&&!h.models.some(m=>m.id===setting.model),pick=custom&&ownModel(h)?'custom':setting.model;
 const option=(id,title,on)=>`<option value="${esc(id)}" ${on?'selected':''}>${esc(title)}</option>`;
 const usual=h.id==='deepseek'?say('Desktop default'):say('Harness default');
 return say`<label>Model<select data-choice="model">${option('',usual,!pick)}${custom&&!ownModel(h)?option(setting.model,setting.model,true):''}${h.models.map(m=>option(m.id,m.name,m.id===pick)).join('')}${ownModel(h)?option('custom',say('Other model ID…'),pick==='custom'):''}</select></label>
 <label data-choice="ownRow" ${pick==='custom'?'':'hidden'}>Model ID<input data-choice="own" maxlength="200" autocomplete="off" value="${custom?esc(setting.model):''}"></label>
 <label>Thinking effort<select data-choice="effort" ${h.efforts.length?'':'disabled'}>${option('',usual,!setting.effort)}${h.efforts.map(v=>option(v,effortName(v),v===setting.effort)).join('')}</select></label>`
}
function bindChoice(box,h,changed=()=>{}){
 const [model,row,own,effort]=['model','ownRow','own','effort'].map(k=>box.querySelector(`[data-choice="${k}"]`));
 const list=()=>{
  const old=effort.value;
  effort.innerHTML=effort.options[0].outerHTML+h.efforts.map(v=>`<option value="${esc(v)}">${esc(effortName(v))}</option>`).join('');
  effort.value=h.efforts.includes(old)?old:'';effort.disabled=!h.efforts.length
 };
 // Some harnesses offer other efforts per model. A model picked for the first time is asked once, without a prompt.
 let asking=false;
 const learn=async()=>{
  const id=model.value;
  if(asking||h.native||!h.ok||!id||id==='custom'||h.limits?.[id])return;
  asking=effort.disabled=true;effort.options[0].text=say('Checking…');
  try{const {harness}=await squadApi('check',{id:h.id,model:id});h.efforts=harness.efforts;h.limits={[id]:h.efforts,...harness.limits}}catch{h.limits={...h.limits,[id]:h.efforts}}
  asking=false;effort.options[0].text=say('Harness default');
  if(model.isConnected){list();sync();changed();learn()}
 };
 const sync=()=>{
  row.hidden=model.value!=='custom';own.required=!row.hidden;
  const offered=h.limits?.[model.value==='custom'?own.value.trim():model.value];
  for(const o of effort.options){
   o.disabled=!!(offered&&o.value&&!offered.includes(o.value));
   if(o.disabled&&o.selected)effort.value=''
  }
 };
 effort.onchange=own.oninput=()=>{sync();changed()};model.onchange=()=>{sync();changed();learn()};sync();learn();
 return{
  value:()=>({model:model.value==='custom'?own.value.trim():model.value,effort:effort.value}),
  set(setting){
   const listed=!setting.model||h.models.some(m=>m.id===setting.model);
   model.value=listed?setting.model:'custom';own.value=listed?'':setting.model;effort.value=setting.effort||'';sync()
  },
 }
}
// One sentence about the connection, for the squad room, the agent card and the add form.
function harnessState(h){
 if(!h.installed)return['bad',say('Not found on this PC')];
 if(h.ok===false&&h.checked)return['bad',say(h.note)];
 if(h.native||h.ok)return['good',h.version?say`Connected · ${esc(h.version)}`:say('Connected')];
 return['',say('Found on this PC')]
}
const readOnlyNote=h=>!h.native&&h.checked&&h.ok&&!h.readOnly?say('This harness has no read-only mode. In Plan turns, Asterhall declines its change requests and stops the turn if project files change.'):'';

async function squadRoom(focus){
 let list;
 try{list=(await squadApi('harnesses')).harnesses}catch(err){return notify(err.message)}
 const slots=squadSlots(),byKey=new Map(list.map(h=>[h.id,h]));
 const groups=[...new Set(slots.map(i=>team[i].provider))].map(id=>[byKey.get(id),slots.filter(i=>team[i].provider===id)]).filter(([h])=>h);
 const idle=list.filter(h=>h.own&&!groups.some(([g])=>g===h)),away=team.filter(b=>b.removed).length;
 const row=i=>say`<li class="${i===focus?'fresh':''}" style="--t:${team[i].tint}">${avatar(i)}<span class="who"><b>${esc(team[i].name)}</b><small>${esc(team[i].role)}</small></span>
  <button class="modelTag" data-action="profile:${i}" title="${esc(say`Model and settings of ${team[i].name}`)}">${esc(modelName(i)||say('Harness default'))}${agentSetting(i)?.effort?`<small>${esc(effortName(agentSetting(i).effort))}</small>`:''}</button>
  <span class="tools">${btn('copyAgent:'+i,say`Duplicate ${team[i].name}`,'copy')}${btn('editAgent:'+i,say`Edit ${team[i].name}`,'pen')}${btn('removeAgent:'+i+':room',say`Remove ${team[i].name}`,'trash')}</span></li>`;
 const group=([h,members])=>{
  const [tone,state]=harnessState(h);
  return say`<section class="harness" data-harness="${esc(h.id)}"><header><h3>${esc(h.name)}</h3><small class="${tone}">${state}</small><span class="spacer"></span>
   ${h.own?btn('harness:'+h.id,say`Edit ${esc(h.name)}`,'pen'):''}${btn('addAgent:'+h.id,say`Add an agent on ${esc(h.name)}`,'plus',say('Add agent'),'addHere')}</header>
   ${members.length?`<ul>${members.map(row).join('')}</ul>`:''}</section>`
 };
 dialog(say('Squad'),say`<p class="lead">${slots.length} ${slots.length===1?'agent':'agents'} on ${groups.length} ${groups.length===1?'harness':'harnesses'}. Several agents can share a harness, each with its own model, name and memory.</p>
  <div class="harnessList">${[...groups,...idle.map(h=>[h,[]])].map(group).join('')}</div>
  <div class="roomFoot">${btn('addAgent',say('Add an agent on any harness'),'plus',say('Add an agent'),'primary')}${btn('harness',say('Add a harness that is not in the list'),'plug',say('Another harness'))}${away?btn('removedAgents',say('See removed agents'),'folder',say`Removed · ${away}`):''}</div>`);
 modal.className='squadDialog';
 modal.querySelector('.fresh')?.scrollIntoView({block:'center'})
}

// --- A harness of your own
async function harnessForm(id,then){
 let h=null;
 if(id)try{h=(await squadApi('harnesses')).harnesses.find(x=>x.id===id&&x.own)}catch(err){return notify(err.message)}
 dialog(h?say`Edit ${esc(h.name)}`:say('Another harness'),say`<form id="harnessForm" class="catalogForm">
  <p>Asterhall works with any coding agent that speaks the <a href="https://agentclientprotocol.com" target="_blank" rel="noreferrer">Agent Client Protocol</a>. Enter the command that starts it in ACP mode.</p>
  <label>Name<input name="name" required maxlength="40" autocomplete="off" value="${esc(h?.name||'')}"></label>
  <label>Command<input name="command" required maxlength="400" autocomplete="off" spellcheck="false" value="${esc(h?.command||'')}" placeholder="my-agent --acp"></label>
  <small>Use a command from PATH or a full path. Windows asks you to confirm it. The harness keeps its own sign-in, and the command is saved as plain text, so leave keys out.</small>
  <div role="alert" class="issue"></div>
  <div class="bottomButtons">${h?`<button type="button" id="dropHarness" class="quietDanger">${icon('trash')}${say('Remove harness')}</button>`:''}<span class="spacer"></span><button class="primary" type="submit">${h?say('Save and check'):say('Add and check')}</button></div></form>`);
 const form=$('#harnessForm'),issue=form.querySelector('.issue'),go=form.querySelector('.primary');
 form.onsubmit=async e=>{
  e.preventDefault();go.disabled=true;issue.textContent='';go.textContent=say('Checking…');
  try{
   const {harness}=await squadApi('saveHarness',{...(h?{id:h.id}:{}),name:form.elements.name.value.trim(),command:form.elements.command.value.trim()});
   refreshHub().catch(()=>{});
   if(!form.isConnected)return;
   if(!harness.ok)notify(say(harness.note));
   then?then(harness.id):h?squadRoom():editAgent(null,{harness:harness.id})
  }catch(err){issue.textContent=err.message}
  finally{go.disabled=false;go.textContent=h?say('Save and check'):say('Add and check')}
 };
 if(h)$('#dropHarness').onclick=async()=>{
  try{await squadApi('dropHarness',{id:h.id});squadRoom()}catch(err){issue.textContent=err.message}
 }
}
Object.assign(commands,{squadRoom:()=>squadRoom(),harness:id=>harnessForm(id),copyAgent:i=>editAgent(null,{like:+i})});
