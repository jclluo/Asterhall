'use strict';
// The project desk: brief, tasks and records that outlive any single session.
const desks=new Map();
let deskTab='overview',deskQuery='',deskKind='all';
const statusNames={todo:say('To do'),doing:say('Doing'),blocked:say('Blocked'),review:say('Review'),done:say('Done'),dropped:say('Dropped'),proposed:say('Proposed'),accepted:say('Accepted'),retired:say('Retired'),active:say('Active')};
const kindNames={task:say('Task'),decision:say('Decision'),fact:say('Fact')};
const person=i=>i==null?say('No owner'):i===-1?hub.owner:team[i]?team[i].removed?say`${team[i].name} (removed)`:team[i].name:say('Former agent');
const ago=ms=>{
 const m=Math.max(0,(Date.now()-ms)/60000);
 return m<1?say('just now'):m<60?say`${Math.floor(m)} min ago`:m<1440?say`${Math.floor(m/60)} h ago`:new Date(ms).toLocaleDateString(locale,{month:'short',day:'numeric'})
};
const deskPrefix=title=>`<span class="ref">${esc(title)}</span>`;

// Cached per project and refetched when the project's stamp moves.
function deskOf(project){
 if(!project)return null;
 const stamp=hub.pulse?.[project]?.stamp||0;
 let row=desks.get(project);
 if(!row)desks.set(project,row={stamp:-1,data:null,loading:false});
 if(row.stamp!==stamp&&!row.loading){
  row.loading=true;
  api('desk?project='+encodeURIComponent(project)).then(data=>{row.data=data;row.stamp=stamp},()=>{row.stamp=stamp}).finally(()=>{
   row.loading=false;
   if(projectPage===project)projectBoard();
   if(isHome&&!projectPage)manor.refresh();
   if(!isHome&&current.connected&&current.project===project)refreshCards()
  })
 }
 return row.data
}
const recordOf=(project,id)=>deskOf(project)?.records.find(r=>r.id===id);
async function deskPost(path,body){
 const result=await api(path,body);
 if(hub.polling)await hub.polling.catch(()=>{});
 await refreshHub().catch(()=>{});
 return result
}
const nameTag=i=>i==null?say`<span class="owner none">No owner</span>`:`<span class="owner">${i>=0&&team[i]?avatar(i):''}<b>${esc(person(i))}</b></span>`;

function openTasks(d){return d.records.filter(r=>r.kind==='task'&&!['done','dropped'].includes(r.status))}
const waitingOn=(d,r)=>r.depends.map(id=>d.records.find(x=>x.id===id)).filter(x=>x&&!['done','dropped'].includes(x.status));
function taskCard(d,r){
 const blocked=waitingOn(d,r),free=['todo','doing','blocked'].includes(r.status);
 return `<article class="taskCard" draggable="true" data-task="${r.id}"><button class="taskOpen" data-action="record:${d.project}:${r.id}">${deskPrefix(r.ref)}<b>${esc(r.title)}</b></button>
  ${blocked.length?say`<small class="waits">After ${blocked.map(x=>x.ref).join(locale?'、':', ')}</small>`:''}
  <div>${nameTag(r.owner)}${r.status==='review'?btn(`settle:${d.project}:${r.id}:done`,say`Mark ${r.ref} done`,'check',say('Done'),'mini'):free?btn(`startTask:${d.project}:${r.id}`,say`Start ${r.ref}`,'play',r.status==='doing'?say('Continue'):say('Start'),'mini'):''}</div></article>`
}
function taskRow(d,r){
 return `<div class="lineRow"><button data-action="record:${d.project}:${r.id}">${deskPrefix(r.ref)}<span>${esc(r.title)}<small>${statusNames[r.status]} · ${esc(person(r.owner))}</small></span></button>${btn(`startTask:${d.project}:${r.id}`,say`Start ${r.ref}`,'play',say('Start'),'mini')}</div>`
}
function proposalRow(d,r){
 return say`<div class="lineRow"><button data-action="record:${d.project}:${r.id}">${deskPrefix(r.ref)}<span>${esc(r.title)}<small>Proposed by ${esc(person(r.author))}</small></span></button>${btn(`settle:${d.project}:${r.id}:retired`,say`Decline ${r.ref}`,'',say('Decline'),'mini plain')}${btn(`settle:${d.project}:${r.id}:accepted`,say`Accept ${r.ref}`,'check',say('Accept'),'mini')}</div>`
}
// The message a card came from, so its file references can be opened.
const sourceOf=x=>x.thread&&x.post?` data-source="${esc(x.thread)}:${esc(x.post)}"`:'';
function questionCard(m){
 const mine=m.recipient===-1,open=m.stage==='open';
 return `<div class="questionCard ${m.kind==='block'?'blocked':''}"${sourceOf(m)}><div class="qHead">${deskPrefix('Q'+m.number)}<span>${esc(person(m.sender))} → ${esc(person(m.recipient))}</span><time>${ago(m.created)}</time></div>
  <p>${postBody(m.body,sourceOf(m)?false:'web')}</p>
  ${m.answer?`<blockquote><b>${esc(person(m.answered_by))}</b> ${postBody(m.answer,'web')}</blockquote>`:''}
  ${open?say`<form data-answer="${m.id}"><textarea rows="2" maxlength="4000" aria-label="Answer Q${m.number}" placeholder="${mine?say('Your answer…'):say`Answer for ${esc(person(m.recipient))}…`}"></textarea><div>${m.thread?btn('thread:'+m.thread+':'+(m.post||''),say('Open the conversation'),'message','','mini plain'):''}<button type="button" class="mini plain" data-close>Close question</button>${!mine&&team[m.recipient]?btn('passOn:'+m.id,say`Give ${team[m.recipient].name} a read-only turn to answer`,'arrow',say`Ask ${esc(team[m.recipient].name)}`,'mini plain'):''}<button class="mini primary">Answer</button></div></form>`:''}</div>`
}
document.addEventListener('submit',async e=>{
 const form=e.target.closest('[data-answer]');if(!form)return;
 e.preventDefault();const field=form.querySelector('textarea'),text=field.value.trim();if(!text)return field.focus();
 const button=form.querySelector('.primary');button.disabled=true;
 try{await deskPost('answer',{id:form.dataset.answer,text});field.blur();notify(say('Answer filed. It reaches the agent with its next turn.'));manor.refresh()}
 catch(err){notify(err.message);button.disabled=false}
});
document.addEventListener('click',async e=>{
 const button=e.target.closest('[data-answer] [data-close]');if(!button)return;
 button.disabled=true;
 try{await deskPost('answer',{id:button.closest('form').dataset.answer,close:true});notify(say('Question closed.'))}
 catch(err){notify(err.message);button.disabled=false}
});

// --- Project page
function projectDesk(p){
 const w=worlds[p.theme],jobs=projectJobs(p),d=deskOf(p.id),pulse=hub.pulse?.[p.id];
 const waiting=(pulse?.mine||0)+(pulse?.proposed||0)+(pulse?.tasks.review||0);
 const tabs=[['overview',say('Overview'),waiting],['tasks',say('Tasks'),d?openTasks(d).length:0],['records',say('Records'),d?d.records.filter(r=>r.kind!=='task'&&r.status!=='retired').length+d.handoffs.length:0],['chats',say('Conversations'),roomsOf(p).length]];
 return say`<div class="shelf desk" style="--hue:${w.accent}">
  <div class="worldTop">${btn('projects',say('All projects'),'back',say('All projects'))}<span></span>${btn('hallFor:'+p.id,say('Show this project in the hall'),'house',say('Hall'))}${btn('projectEdit:'+p.id,say('Edit project'),'edit',say('Edit project'))}</div>
  <section class="worldBanner">${projectArt(p,true)}<div class="worldTitle"><h1>${esc(p.title)}</h1><small title="${esc(p.folder)}">${esc(p.folder)}</small></div>
  <div class="worldPeople">${p.team.map(i=>btn('profile:'+i,say`Configure ${team[i].name}`,'',avatar(i,true,jobs.some(j=>j.agent===i)?'work':'idle')+`<span>${esc(team[i].name)}</span>`)).join('')}</div></section>
  <nav class="deskTabs" aria-label="Project desk">${tabs.map(([key,label,n])=>`<button data-action="deskTab:${key}" aria-current="${deskTab===key?'page':'false'}">${label}${n?`<small>${n}</small>`:''}</button>`).join('')}
   <span></span>${btn('briefProject:'+p.id,say('Brief the team'),'send',say('Brief the team'),'primary')}</nav>
  <div class="deskBody" data-tab="${deskTab}">${!d&&deskTab!=='chats'?say`<p class="quiet">Opening the project archive…</p>`:({overview:deskOverview,tasks:deskTasks,records:deskRecords,chats:deskChats})[deskTab](p,d)}</div></div>`
}
function briefPanel(p,d){
 const b=d.brief,tasks=d.records.filter(r=>r.kind==='task'&&r.status!=='dropped'),done=tasks.filter(r=>r.status==='done').length;
 return say`<section class="panel briefPanel"><div class="panelHead"><h2>Project brief</h2>${btn('brief:'+p.id,say('Edit the project brief'),'edit',say('Edit'),'mini plain')}</div>
  ${b.goal?`<p class="goal">${postBody(b.goal,'web')}</p>`:say`<p class="quiet">Write the goal once. Every new session starts from it.</p>`}
  ${b.rules?`<ul>${b.rules.split('\n').filter(x=>x.trim()).map(x=>`<li>${postBody(x.replace(/^[-*•]\s*/,''),'web')}</li>`).join('')}</ul>`:''}
  ${tasks.length?say`<div class="course"><span style="--done:${done/tasks.length}"></span><small>${done} of ${tasks.length} tasks done</small></div>`:''}</section>`
}
function deskOverview(p,d){
 const mine=d.mail.filter(m=>m.stage==='open'&&m.recipient===-1),others=d.mail.filter(m=>m.stage==='open'&&m.recipient!==-1);
 const proposals=d.records.filter(r=>r.kind==='decision'&&r.status==='proposed'),review=d.records.filter(r=>r.kind==='task'&&r.status==='review');
 const next=openTasks(d).filter(r=>['doing','todo'].includes(r.status)&&!waitingOn(d,r).length).sort((a,b)=>(a.status==='todo')-(b.status==='todo')||a.number-b.number).slice(0,5);
 const nothing=!mine.length&&!proposals.length&&!review.length;
 return say`<div class="deskCols"><div>${briefPanel(p,d)}
  <section class="panel"><div class="panelHead"><h2>Needs you</h2></div>
   ${nothing?say`<p class="quiet">Nothing is waiting for you.</p>`:mine.map(questionCard).join('')+proposals.map(r=>proposalRow(d,r)).join('')+
    review.map(r=>say`<div class="lineRow"><button data-action="record:${p.id}:${r.id}">${deskPrefix(r.ref)}<span>${esc(r.title)}<small>Ready for your review · ${esc(person(r.owner))}</small></span></button>${btn(`settle:${p.id}:${r.id}:todo`,say`Send ${r.ref} back`,'',say('Send back'),'mini plain')}${btn(`settle:${p.id}:${r.id}:done`,say`Mark ${r.ref} done`,'check',say('Done'),'mini')}</div>`).join('')}</section>
  <section class="panel"><div class="panelHead"><h2>Next up</h2>${btn('newRecord:'+p.id+':task',say('New task'),'plus',say('New task'),'mini plain')}</div>
   ${next.map(r=>taskRow(d,r)).join('')||say`<p class="quiet">No open tasks. Add one, or ask the team for a plan.</p>`}</section></div>
  <div><section class="panel"><div class="panelHead"><h2>Team sessions</h2></div>${p.team.map(i=>teamRow(i,p)).join('')}</section>
  ${others.length?say`<section class="panel"><div class="panelHead"><h2>Open between agents</h2></div>${others.slice(0,4).map(questionCard).join('')}</section>`:''}
  <section class="panel"><div class="panelHead"><h2>Latest handoffs</h2>${d.handoffs.length>3?btn('deskTab:records',say('All records'),'arrow',say('All'),'mini plain'):''}</div>
   ${d.handoffs.slice(0,3).map(handoffCard).join('')||say`<p class="quiet">Agents leave a handoff after each turn. The next session reads it first.</p>`}</section></div></div>`
}
function handoffCard(h){
 return `<div class="handoffCard"${sourceOf(h)}><div class="qHead">${h.agent>=0&&team[h.agent]?avatar(h.agent):''}<span><b>${esc(person(h.agent))}</b> · ${esc(h.title||say('Conversation'))}</span><time>${ago(h.created)}</time></div><p>${postBody(h.body,sourceOf(h)?false:'web')}</p>${h.thread?btn('thread:'+h.thread+':'+(h.post||''),say('Open the conversation'),'arrow',say('Open'),'mini plain'):''}</div>`
}
function deskTasks(p,d){
 return say`<div class="boardTop">${btn('newRecord:'+p.id+':task',say('New task'),'plus',say('New task'))}<small>Drag a card to move it. Agents can finish work, and you decide when it is done.</small></div>
 <div class="taskBoard">${['todo','doing','blocked','review','done'].map(s=>{
  const rows=d.records.filter(r=>r.kind==='task'&&r.status===s).sort((a,b)=>s==='done'?b.updated-a.updated:a.number-b.number);
  return `<section data-column="${s}" aria-label="${statusNames[s]}"><h3>${statusNames[s]}<small>${rows.length}</small></h3>${rows.slice(0,s==='done'?12:200).map(r=>taskCard(d,r)).join('')||say`<p class="quiet">Empty</p>`}</section>`
 }).join('')}</div>`
}
function deskRecords(p,d){
 const kinds=[['all',say('All')],['decision',say('Decisions')],['fact',say('Facts')],['handoff',say('Handoffs')]];
 const rows=[...d.records.filter(r=>r.kind!=='task').map(r=>({kind:r.kind,at:r.updated,text:r.ref+' '+r.title+' '+r.body,html:
   `<button class="recordRow ${r.status==='retired'?'old':''}" data-action="record:${p.id}:${r.id}">${deskPrefix(r.ref)}<span>${esc(r.title)}${r.body?`<small>${esc(r.body)}</small>`:''}</span><em data-status="${r.status}">${statusNames[r.status]}</em></button>`})),
  ...d.handoffs.map(h=>({kind:'handoff',at:h.created,text:h.title+' '+h.body,html:handoffCard(h)}))].sort((a,b)=>b.at-a.at);
 return say`<div class="boardTop"><input type="search" id="deskSearch" value="${esc(deskQuery)}" placeholder="Search records" aria-label="Search records">
  <div class="segments" role="group" aria-label="Kind">${kinds.map(([k,label])=>`<button data-action="deskKind:${k}" aria-pressed="${deskKind===k}">${label}</button>`).join('')}</div>
  <span class="spacer"></span>${btn('newRecord:'+p.id+':decision',say('New decision'),'plus',say('Decision'))}${btn('newRecord:'+p.id+':fact',say('New fact'),'plus',say('Fact'))}</div>
  <div id="recordList">${rows.map(r=>`<div data-kind="${r.kind}" data-text="${esc(r.text.toLowerCase())}">${r.html}</div>`).join('')}</div><p class="quiet" id="noRecords" hidden>No matching records.</p>`
}
function deskChats(p){return `<div class="boardTop">${btn('newIn:'+p.id,say('New conversation'),'plus',say('New conversation'))}</div>${roomList(roomsOf(p).sort(recentFirst),false)}`}
function filterRecords(){
 const list=$('#recordList');if(!list)return;
 let shown=0;const q=deskQuery.toLowerCase().trim();
 for(const row of list.children){row.hidden=deskKind!=='all'&&row.dataset.kind!==deskKind||q&&!row.dataset.text.includes(q);shown+=!row.hidden}
 $('#noRecords').hidden=shown>0
}
function bindDesk(root){
 const search=$('#deskSearch');
 if(search){search.oninput=()=>{deskQuery=search.value;filterRecords()};filterRecords()}
 let held='';
 for(const card of root.querySelectorAll('.taskCard')){
  card.ondragstart=e=>{held=card.dataset.task;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',held);card.classList.add('held')};
  card.ondragend=()=>{held='';card.classList.remove('held');root.querySelectorAll('.over').forEach(x=>x.classList.remove('over'))};
 }
 for(const col of root.querySelectorAll('[data-column]')){
  col.ondragover=e=>{if(held){e.preventDefault();col.classList.add('over')}};
  col.ondragleave=e=>{if(!col.contains(e.relatedTarget))col.classList.remove('over')};
  col.ondrop=e=>{e.preventDefault();if(held)settleRecord(projectPage,held,col.dataset.column)}
 }
}

// --- Sessions
function gauge(s,brief=false){
 const full=s?.used&&s?.size?Math.min(1,s.used/s.size):null;
 return `<span class="gauge ${full>=(hub.sessions?.full||.65)?'low':''}" style="--full:${full??0}"><i></i><small>${!s?say('No session yet'):full==null?count(s.turns,'turn'):say`${Math.round(full*100)}% full${brief?'':' · '+count(s.turns,'turn')}`}</small></span>`
}
function teamRow(i,p){
 const open=(hub.sessions?.open||[]).filter(s=>s.agent===i&&(!p||manor.threadProject(s.thread)===p.id)).sort((a,b)=>b.last-a.last);
 return `<button class="teamRow" data-action="profile:${i}">${avatar(i)}<span><b>${esc(team[i].name)}</b>${gauge(open[0])}</span><small>${open.length>1?say`${open.length} sessions`:team[i].working?say('Working'):''}</small></button>`
}
const policies={auto:[say('Automatic'),say('Continue while it helps. Start new when the folder or model changes, or the session is getting full.')],continue:[say('Always continue'),say('Keep one long session in each conversation.')],
 fresh:[say('Always start new'),say('A new session every time, briefed from the project archive.')],clean:[say('Clean slate'),say('A new session with only your message. Nothing from the archive.')]};
const habitOf=(i,thread='')=>{const rows=hub.sessions?.habits||[];return (thread&&rows.find(h=>h.agent===i&&h.thread===thread)||rows.find(h=>h.agent===i&&!h.thread))?.policy||'auto'};
function sessionPanel(i){
 const rows=(hub.sessions?.open||[]).filter(s=>s.agent===i).sort((a,b)=>b.last-a.last);
 return say`<section class="sessionPanel" id="sessionPanel" data-agent="${i}"><h3>Sessions</h3>
  <label>By default<select id="sessionHabit">${Object.entries(policies).map(([key,[label]])=>`<option value="${key}" ${habitOf(i)===key?'selected':''}>${label}</option>`).join('')}</select></label><small id="habitNote">${policies[habitOf(i)][1]}</small>
  ${rows.map(s=>`<div class="lineRow"><button data-action="thread:${esc(s.thread)}"><span>${esc(find(s.thread)?.title||say('Conversation'))}${gauge(s)}</span></button>${btn(`endSession:${i}:${s.thread}`,say('End this session. The next turn starts a new one.'),'',say('End'),'mini plain')}</div>`).join('')||say`<p class="quiet">No open sessions.</p>`}</section>`
}
function bindSessions(){
 const select=$('#sessionHabit');if(!select)return;
 const agent=+$('#sessionPanel').dataset.agent;
 select.onchange=async()=>{
  $('#habitNote').textContent=policies[select.value][1];
  try{hub.sessions=(await api('session',{agent,policy:select.value})).sessions;notify(team[agent].name+' · '+policies[select.value][0])}catch(err){notify(err.message)}
 }
}

// --- Dialogs
function editBrief(id){
 const p=projectById(id),d=deskOf(id);if(!d)return notify(say('Opening the project archive…'));
 dialog(say('Project brief'),say`<form id="briefForm" class="catalogForm"><p>Every new session of every agent in ${esc(p?.title||say('this workspace'))} starts from this text.</p>
  <label>Goal<textarea id="briefGoal" rows="4" maxlength="3000" placeholder="What are you building, for whom, and when is it finished?">${esc(d.brief.goal)}</textarea></label>
  <label>Working rules<textarea id="briefRules" rows="5" maxlength="3000" placeholder="One rule per line">${esc(d.brief.rules)}</textarea></label>
  <div role="alert" class="issue"></div><button class="primary">Save brief</button></form>`);
 const form=$('#briefForm'),rev=d.brief.rev;$('#briefGoal').focus();
 form.onsubmit=async e=>{e.preventDefault();const b=form.querySelector('.primary');b.disabled=true;
  try{await deskPost('brief',{project:id,goal:$('#briefGoal').value.trim(),rules:$('#briefRules').value.trim(),rev});if(form.isConnected)modal.close();notify(say('Brief saved.'))}
  catch(err){form.querySelector('.issue').textContent=err.message;b.disabled=false}}
}
function editRecord(project,id,kind){
 const d=deskOf(project);if(!d)return notify(say('Opening the project archive…'));
 const r=id?d.records.find(x=>x.id===id):{kind,title:'',body:'',status:{task:'todo',decision:'accepted',fact:'active'}[kind],owner:null,depends:[],result:''};
 if(!r)return notify(say('This record is no longer available.'));
 const states={task:['todo','doing','blocked','review','done','dropped'],decision:['proposed','accepted','retired'],fact:['active','retired']}[r.kind];
 const others=d.records.filter(x=>x.kind==='task'&&x.id!==id&&(x.status!=='done'&&x.status!=='dropped'||r.depends.includes(x.id))).sort((a,b)=>a.number-b.number);
 dialog(id?r.ref+' · '+kindNames[r.kind]:say`New ${kindNames[r.kind].toLowerCase()}`,say`<form id="recordForm" class="catalogForm">
  <label>${r.kind==='task'?say('Task'):r.kind==='decision'?say('Decision'):say('Fact')}<input id="recordTitle" required maxlength="200" value="${esc(r.title)}" autocomplete="off"></label>
  <label>Details<textarea id="recordBody" rows="4" maxlength="4000" placeholder="${r.kind==='task'?say('What counts as finished?'):r.kind==='decision'?say('Why, and what it rules out'):say('Where it comes from')}">${esc(r.body)}</textarea></label>
  <div class="chatProperties"><label>Status<select id="recordStatus">${states.map(s=>`<option value="${s}" ${s===r.status?'selected':''}>${statusNames[s]}</option>`).join('')}</select></label>
  ${r.kind==='task'?say`<label>Owner<select id="recordOwner"><option value="">No owner</option><option value="-1" ${r.owner===-1?'selected':''}>${esc(hub.owner)}</option>${[...d.team,...(r.owner>=0&&!d.team.includes(r.owner)?[r.owner]:[])].map(i=>`<option value="${i}" ${r.owner===i?'selected':''}>${esc(person(i))}</option>`).join('')}</select></label>`:''}</div>
  ${r.kind==='task'&&others.length?say`<fieldset class="after"><legend>Starts after</legend>${others.map(x=>`<label><input type="checkbox" name="after" value="${x.id}" ${r.depends.includes(x.id)?'checked':''}>${deskPrefix(x.ref)}<span>${esc(x.title)}</span></label>`).join('')}</fieldset>`:''}
  ${r.result?say`<p class="quiet"><b>Result</b> ${postBody(r.result,'web')}</p>`:''}
  ${id?`<small>${r.author===-1?say`Written by ${esc(hub.owner)}`:say`Filed by ${esc(person(r.author))}`} · ${ago(r.created)}</small>`:''}
  <div role="alert" class="issue"></div>
  <div class="bottomButtons">${r.thread?btn('thread:'+r.thread+':'+(r.post||''),say('Open the source message'),'message',say('Source')):''}<span class="spacer"></span>${r.kind==='task'&&id&&!['done','dropped'].includes(r.status)?btn(`startTask:${project}:${id}`,say('Start this task'),'play',say('Start')):''}<button class="primary">${id?say('Save'):say`Add ${kindNames[r.kind].toLowerCase()}`}</button></div></form>`);
 const form=$('#recordForm');$('#recordTitle').focus();
 form.onsubmit=async e=>{e.preventDefault();const b=form.querySelector('.primary');b.disabled=true;
  const owner=$('#recordOwner')?.value;
  try{await deskPost('record',{project,kind:r.kind,title:$('#recordTitle').value.trim(),body:$('#recordBody').value.trim(),status:$('#recordStatus').value,owner:owner?+owner:null,
    depends:[...form.querySelectorAll('[name=after]:checked')].map(x=>x.value),...(id?{id,rev:r.rev}:{})});if(form.isConnected)modal.close()}
  catch(err){form.querySelector('.issue').textContent=err.message;b.disabled=false}}
}
async function settleRecord(project,id,status){
 const r=recordOf(project,id);if(!r||r.status===status)return;
 try{await deskPost('record',{project,id,rev:r.rev,kind:r.kind,title:r.title,body:r.body,owner:r.owner,depends:r.depends,status});notify(r.ref+' · '+statusNames[status])}
 catch(err){notify(err.message)}
}
function startTask(project,id){
 const d=deskOf(project),r=d?.records.find(x=>x.id===id);if(!r)return notify(say('Opening the project archive…'));
 const blocked=waitingOn(d,r),owner=r.owner!=null&&r.owner>=0&&d.team.includes(r.owner)?r.owner:d.team[0];
 briefTeam({project,task:r,agents:[owner],mode:'work',text:r.title+(r.body?'\n\n'+r.body:''),note:blocked.length?say`Still waiting for ${blocked.map(x=>x.ref+' '+x.title).join(locale?'、':', ')}.`:''})
}

// --- Hall sheets
const sheetLead=text=>`<p class="lead">${text}</p>`;
function pickProject(info){
 return `<div class="sheetList">${hub.projects.map(x=>`<button class="lineOpen" data-action="hallScope:${x.id}"><span>${esc(x.title)}<small>${esc(info(x,hub.pulse?.[x.id]))}</small></span>${icon('go')}</button>`).join('')||say`<p class="quiet">Create a project to give the team a shared archive.</p>`}</div>${hub.projects.length?'':btn('projectEdit',say('New project'),'plus',say('New project'),'primary')}`
}
function runRow(j){
 const t=find(j.thread);
 return `<div class="lineRow"><button data-action="thread:${esc(j.thread)}">${avatar(j.agent)}<span>${esc(team[j.agent].name)}<small>${esc(say(j.phase||'Working'))} · ${esc(t?.title||say('Conversation'))}</small></span></button>${btn('stopJob:'+j.id,say`Stop ${team[j.agent].name}`,'stop','','mini plain')}</div>`
}
function roomSheet(key,p){
 const d=p&&deskOf(p.id),runs=hub.jobs.filter(j=>!p||manor.threadProject(j.thread)===p.id);
 const loading=say`<p class="quiet">Opening the project archive…</p>`,head=(title,list,none='')=>list.length||none?`<h3>${title}</h3>${list.join('')||`<p class="quiet">${none}</p>`}`:'';
 const sum=v=>v?Object.entries(v.tasks).reduce((n,[k,x])=>k==='done'||k==='dropped'?n:n+x,0):0;
 switch(key){
 case 'observatory':
  if(!p)return sheetLead(say('Each project keeps one brief. Every new session starts from it.'))+pickProject((x,v)=>{const total=v?Object.entries(v.tasks).reduce((n,[k,c])=>k==='dropped'?n:n+c,0):0;return total?say`${v.tasks.done||0} of ${total} tasks done`:say('No tasks yet')});
  return d?briefPanel(p,d)+`<div class="sheetFoot">${btn('project:'+p.id,say('Open the project desk'),'arrow',say('Project desk'),'primary')}</div>`:loading;
 case 'council':{
  const plans=runs.filter(j=>j.mode!=='work'&&!j.wave&&!j.review);
  if(!p)return say`${sheetLead(say('Plans are read-only. Agents can compare answers over several rounds.'))+head(say('Planning now'),plans.map(runRow),say('No plan is running.'))}<h3>Decisions to settle</h3>${pickProject((x,v)=>v?.proposed?count(v.proposed,'proposal'):say('Nothing proposed'))}`;
  return head(say('Planning now'),plans.map(runRow),say('No plan is running.'))+(d?head(say('Decisions to settle'),d.records.filter(r=>r.status==='proposed').map(r=>proposalRow(d,r)),say('Nothing proposed. Agents propose, you decide.')):loading)+`<div class="sheetFoot">${btn('briefProject:'+p.id+':plan',say('Ask for a plan'),'cast',say('Ask for a plan'),'primary')}</div>`}
 case 'workshop':{
  const work=runs.filter(j=>j.mode==='work'&&!j.wave);
  if(!p)return say`${head(say('Working now'),work.map(runRow),say('No work is running.'))}<h3>Open tasks</h3>${pickProject((x,v)=>sum(v)?count(sum(v),'open task'):say('No open tasks'))}`;
  const next=d&&openTasks(d).filter(r=>['doing','todo'].includes(r.status)&&!waitingOn(d,r).length).sort((a,b)=>(a.status==='todo')-(b.status==='todo')||a.number-b.number).slice(0,6);
  return head(say('Working now'),work.map(runRow),say('No work is running.'))+(d?head(say('Next up'),next.map(r=>taskRow(d,r)),say('No open tasks.')):loading)+`<div class="sheetFoot">${btn('board:'+p.id,say('Open the task board'),'layers',say('Task board'),'primary')}${btn('newRecord:'+p.id+':task',say('New task'),'plus',say('New task'))}</div>`}
 case 'archive':{
  const reviews=runs.filter(j=>j.review);
  if(!p)return head(say('Reviewing now'),reviews.map(runRow))+sheetLead(say('Decisions, facts and handoffs stay here between sessions.'))+pickProject((x,v)=>v?count(v.decisions,'decision')+' · '+count(v.facts,'fact'):say('Empty archive'));
  return head(say('Reviewing now'),reviews.map(runRow))+(d?head(say('Latest handoffs'),d.handoffs.slice(0,3).map(handoffCard),say('Agents leave a handoff after each turn.'))+head(say('In force'),d.records.filter(r=>r.status==='accepted').slice(0,5).map(r=>`<button class="lineOpen" data-action="record:${p.id}:${r.id}">${deskPrefix(r.ref)}<span>${esc(r.title)}</span></button>`),say('No accepted decisions yet.')):loading)+`<div class="sheetFoot">${btn('records:'+p.id,say('Open all records'),'arrow',say('All records'),'primary')}</div>`}
 case 'post':{
  const rows=(hub.mail||[]).filter(m=>m.kind!=='tell'&&(!p||m.project===p.id)),mine=rows.filter(m=>m.stage==='open'&&m.recipient===-1),open=rows.filter(m=>m.stage==='open'&&m.recipient!==-1),closed=rows.filter(m=>m.stage==='answered').sort((a,b)=>b.settled-a.settled).slice(0,3);
  return head(say('For you'),mine.map(questionCard),say('No one is waiting for your answer.'))+head(say('Between agents'),open.map(questionCard),say('No open questions between agents.'))+head(say('Recently answered'),closed.map(questionCard))}
 case 'gate':{
  const rows=waitingForReview();
  return head(say('Waiting for approval'),rows.map(r=>`<button class="lineOpen attention" data-action="thread:${esc(r.thread)}">${icon('lock')}<span>${esc(r.label)}<small>${esc(find(r.thread)?.title||say('Conversation'))} · ${esc(r.body)}</small></span>${icon('go')}</button>`),say('Nothing is waiting. Agents stop here when they need a permission.'))+`<div class="sheetFoot">${btn('alerts',say('Open notifications'),'bell',say('Notifications'))}${btn('peerInbox',say('Open peer requests'),'message',say('Peer requests'))}</div>`}
 default:
  return say`<div class="sheetList">${squadSlots().map(i=>teamRow(i,p)).join('')}</div>${sheetLead(say`A gauge fills as the provider session grows. Automatic sessions restart at ${Math.round((hub.sessions?.full||.65)*100)}% and read the archive first.`)}<div class="sheetFoot"><button class="primary" data-map="salon">${icon('heart')}Enter the salon</button></div>`
 }
}
function agentSheet(i,p){
 const b=team[i],jobs=hub.jobs.filter(j=>j.agent===i),chat=hub.rooms.filter(t=>!t.archived&&t.member===i).sort(recentFirst)[0];
 const mail=(hub.mail||[]).filter(m=>m.stage==='open'&&m.recipient===i),d=p&&deskOf(p.id),tasks=d?openTasks(d).filter(r=>r.owner===i):[];
 return say`<p class="lead">${esc(b.role)} · ${esc(settingSummary(i))}</p>${jobs.length?say`<h3>Now</h3>${jobs.map(runRow).join('')}`:''}
  ${tasks.length?say`<h3>Tasks</h3>${tasks.slice(0,5).map(r=>taskRow(d,r)).join('')}`:''}${mail.length?say`<h3>Questions waiting</h3>${mail.map(questionCard).join('')}`:''}
  <h3>Session</h3>${teamRow(i,p)}
  <div class="sheetFoot">${chat?btn('thread:'+chat.id,say`Open chat with ${b.name}`,'message',say('Chat'),'primary'):btn('newDM:'+i,say`New chat with ${b.name}`,'message',say('New chat'),'primary')}${btn('profile:'+i,say('Model, effort and sessions'),'settings',say('Settings'))}</div>`
}

Object.assign(commands,{
 deskTab:key=>{deskTab=key;projectBoard()},
 deskKind:key=>{deskKind=key;projectBoard()},
 board:id=>{deskTab='tasks';openProject(id)},
 records:id=>{deskTab='records';openProject(id)},
 brief:editBrief,
 record:(project,id)=>editRecord(project,id),
 newRecord:(project,kind)=>editRecord(project,null,kind),
 settle:(project,id,status)=>settleRecord(project,id,status),
 startTask,
 hallScope:id=>{modal.close();manor.setScope(id||'')},
 hallFor:id=>{manor.setScope(id);chooseView('home')},
 passOn(id){
  const m=(hub.mail||[]).find(x=>x.id===id);if(!m||m.stage!=='open')return notify(say('This question is already settled.'));
  const t=find(m.thread),room=t&&!t.archived&&(t.member==null||t.member===m.recipient)?t:null;
  briefTeam({project:m.project,thread:room,agents:[m.recipient],mode:'plan',text:say`Answer #Q${m.number}: ${m.body}`})
 },
 briefProject:(id,mode)=>briefTeam({project:id,mode:mode||'plan',text:''}),
 endSession:async(agent,thread)=>{
  try{hub.sessions=(await api('session',{agent:+agent,thread,end:true})).sessions;notify(say('Session ended. The next turn starts a new one.'));
   const box=$('#sessionPanel');if(box){box.outerHTML=sessionPanel(+agent);bindSessions()}manor.refresh();drawCards()}catch(err){notify(err.message)}}
});

// --- In the conversation
const verbs={ask:[say('Asked'),'at'],block:[say('Blocked, asked'),'lock'],answer:[say('Answered'),'check'],tell:[say('Told'),'send'],decide:[say('Proposed a decision'),'label'],fact:[say('Filed a fact'),'pin'],task:[say('Added a task'),'plus'],done:[say('Finished a task'),'check'],handoff:[say('Left a handoff'),'folder'],theme:[say('Changed the theme'),'palette']};
function signalCards(p,t){
 if(!p.signals?.length)return '';
 return p.signals.map(s=>{
  const [verb,glyph]=verbs[s.verb]||[s.verb,'label'],m=s.mail&&(hub.mail||[]).find(x=>x.id===s.mail),r=s.record&&recordOf(t.project,s.record);
  const to=s.to==='all'?say('everyone'):s.to==null?'':person(s.to);
  let tail='';
  if(m&&['ask','block'].includes(s.verb)){
   if(m.stage==='open'&&m.recipient===-1)return questionCard(m);
   tail=m.stage==='open'?say`<em data-status="todo">Waiting for an answer</em>`:m.stage==='answered'?`<blockquote><b>${esc(person(m.answered_by))}</b> ${postBody(m.answer||'','web')}</blockquote>`:say`<em>Closed</em>`
  }
  if(r){
   if(s.verb==='decide'&&r.status==='proposed')tail=`<div class="signalActions">${btn(`settle:${t.project}:${r.id}:retired`,say`Decline ${r.ref}`,'',say('Decline'),'mini plain')}${btn(`settle:${t.project}:${r.id}:accepted`,say`Accept ${r.ref}`,'check',say('Accept'),'mini')}</div>`;
   else if(s.verb==='done'&&r.status==='review')tail=`<div class="signalActions">${btn(`settle:${t.project}:${r.id}:todo`,say`Send ${r.ref} back`,'',say('Send back'),'mini plain')}${btn(`settle:${t.project}:${r.id}:done`,say`Mark ${r.ref} done`,'check',say('Mark done'),'mini')}</div>`;
   else tail=`<em data-status="${r.status}">${statusNames[r.status]}</em>`
  }
  if(s.verb==='theme')tail=s.done?`<div class="signalActions">${btn('themes',say('Choose a theme'),'',say('All themes'),'mini plain')}${looks.theme?.name===s.text?btn('undoTheme',say('Go back to the earlier theme'),'back',say('Undo'),'mini'):''}</div>`:say`<em>Not applied</em>`;
  const ref=s.ref?(r?btn(`record:${t.project}:${r.id}`,say`Open ${s.ref}`,'',esc(s.ref),'ref'):deskPrefix(s.ref)):'';
  return `<div class="signal" data-verb="${s.verb}"><i>${icon(glyph)}</i><div><small>${verb}${to&&s.verb!=='handoff'?(s.verb==='task'?say(' for '):' ')+esc(to):''} ${ref}</small><p>${s.verb==='theme'?esc(say(s.text)):postBody(s.text)}</p>${tail}</div></div>`
 }).join('')
}
// Rows keep their place while open questions and records change.
function refreshCards(){
 if(isHome||!current.connected)return;
 for(const box of $$('#history [data-signals]')){
  if(box.contains(document.activeElement)&&document.activeElement.matches('textarea'))continue;
  const p=feedFor(current.id).find(x=>x.id===box.dataset.signals);
  if(p)keepDrafts(box,()=>{box.innerHTML=signalCards(p,current)})
 }
}
function keepDrafts(root,draw){
 const held=new Map([...root.querySelectorAll('[data-answer] textarea')].filter(x=>x.value).map(x=>[x.form.dataset.answer,x.value]));
 draw();
 for(const [id,text] of held){const field=root.querySelector(`[data-answer="${id}"] textarea`);if(field)field.value=text}
}
function turnLine(p){
 if(!p.session&&!p.context)return '';
 const s=p.session,label=s?(s.resume?s.copied?say`Copy of the session · turn ${s.turn}`:say`Same session · turn ${s.turn}`:say('New session')):say('Context');
 return say`<button class="turnLine" data-action="turnContext:${p.id}" title="See what Asterhall sent for this turn">${icon(s?.resume?'restore':'plus')}${label}<span>What was sent</span></button>`
}
function requestLine(p,t){
 const b=p.briefing,bits=[];
 if(p.task)bits.push(btn(`record:${t.project}:${p.task.id}`,say`Open ${p.task.ref}`,'',`${esc(p.task.ref)} ${esc(p.task.title)}`,'taskChip'));
 if(p.steps)bits.push(`<ol class="relayLine">${p.steps.map(s=>`<li>${avatar(s.agent)}<b>${esc(person(s.agent))}</b> ${s.mode==='work'?say('edits'):say('checks')}${s.brief?' · '+esc(s.brief):''}</li>`).join('')}</ol>`);
 if(b&&p.targets?.length){const words=[say`${depthNames[b.carry?.depth]} context`];if(b.exchanges)words.push(say`up to ${count(b.exchanges,'reply round')}`);if(b.onCall?.length)words.push(say`${b.onCall.map(person).join(locale?'、':', ')} on call`);bits.push(`<small class="briefLine">${esc(words.join(' · '))}</small>`)}
 return bits.join('')
}
async function turnContext(post){
 dialog(say('What Asterhall sent'),say`<div id="turnContext">Reading the receipt…</div>`);
 const box=$('#turnContext');
 try{
  const {turns}=await api('context?post='+encodeURIComponent(post));if(!box.isConnected)return;
  box.innerHTML=turns.map(r=>{
   const s=r.session;
   return say`<p>${s?(s.resume?s.copied?say('The session was open in another app, so this turn continued in a copy with its full history. Only what changed was sent.'):say('Continued an open session. Only what changed was sent.'):say`Started a new session${s.why?locale?'：'+esc(say(s.why)):': '+esc(s.why[0].toLowerCase()+s.why.slice(1)):''}.`):''} Asterhall sent about <b>${kilo(r.tokens)} tokens</b>. ${s?.used?say`Afterwards the session held <b>${kilo(s.used)} tokens</b>${s.size?say` (${Math.round(s.used/s.size*100)}% full)`:''}, including the agent’s own instructions and tools.`:say('The agent’s own instructions and tools come on top.')}</p>
   <div class="readRow"><div class="readBar" style="--w:1">${r.sections.map(x=>`<i style="flex:${x.tokens};--c:${sectionTones[x.key]||'#9da3c9'}"></i>`).join('')}<i class="rest" style="flex:${r.base+r.message+r.quote}"></i></div>
   ${r.sections.map(x=>`<details><summary><i style="--c:${sectionTones[x.key]||'#9da3c9'}"></i>${esc(say(x.title))}<small>${kilo(x.tokens)}${x.dropped?say` · ${x.dropped} left out`:''}</small></summary><pre>${esc(x.text)}</pre></details>`).join('')}
   <small class="quiet">Message ${kilo(r.message)} · Instructions ${kilo(r.base)}${r.quote?say` · Quote ${kilo(r.quote)}`:''}</small></div>`
  }).join('')||say`<p>No receipt was kept for this turn.</p>`
 }catch(err){box.textContent=err.message}
}
commands.turnContext=turnContext;
