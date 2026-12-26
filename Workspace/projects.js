'use strict';
let projectPage=null;
const projectById=id=>hub.projects?.find(p=>p.id===id);
const activeProject=()=>projectPage?projectById(projectPage):!isHome&&current?.connected?projectById(current.project):null;
const agentSetting=(i,p=activeProject())=>p?.settings?.[i]||hub.settings[i];
const projectPath=t=>projectById(t.project)?.folder||'Projects\\Workbench';
const teamFor=t=>projectById(t.project)?.team||squadSlots();
const roomsOf=p=>hub.rooms.filter(t=>t.project===p.id&&!t.archived);
const projectJobs=p=>hub.jobs.filter(j=>roomsOf(p).some(t=>t.id===j.thread));
const mostRecent=t=>shownFeed(t.id).at(-1)?.ts||t.created||0;
const recentFirst=(a,b)=>mostRecent(b)-mostRecent(a);
function navProjects(){
 const navRoom=t=>btn('thread:'+t.id,t.title,t.archived?'folder':t.member!=null?'message':'hash',`<span>${esc(t.title)}</span>`,!isHome&&t===current?'chosen':'');
 const chosen=activeProject(),open=$$('#nav details[open]').map(x=>x.dataset.branch);
 const groups=hub.rooms.filter(t=>t.member==null&&!t.archived);
 $('#threads').innerHTML=hub.projects.map(p=>{
   const rooms=groups.filter(t=>t.project===p.id);
   return `<div class="projectBranch" style="--hue:${worlds[p.theme].accent}">
    ${btn('project:'+p.id,p.title,'',`<i class="projectGlyph">${icon('layers')}</i><span>${esc(p.title)}</span>${hub.pulse?.[p.id]?.mine?say`<small class="navBadge" title="Questions for you">${hub.pulse[p.id].mine}</small>`:''}${icon('go')}`,chosen===p?'chosen':'')}
    ${chosen===p?`<div class="branchItems">${rooms.sort(recentFirst).map(navRoom).join('')}${btn('newIn:'+p.id,say('New conversation'),'plus',say('New chat'))}</div>`:''}</div>`
 }).join('');
 $('#generalChats').innerHTML=say`${groups.filter(t=>!projectById(t.project)).sort(recentFirst).map(navRoom).join('')}<details class="archives" data-branch="legacy" ${open.includes('legacy')?'open':''}><summary>Archive & local chats</summary>${[...hub.rooms.filter(t=>t.archived||team[t.member]?.removed),...custom,...builtins].map(navRoom).join('')}</details>`;
 $('#members').innerHTML=squadSlots().map(i=>{
   const p=team[i];
   const d=hub.rooms.filter(t=>t.member===i&&!t.archived).sort(recentFirst);
   const selected=!isHome&&current.member===i;
   return `<details data-branch="member${i}" ${selected||open.includes('member'+i)?'open':''}>
   <summary>${avatar(i)}<span>${esc(p.name)}</span><small>${d.length}</small>${icon('down')}</summary>
   <div class="branchItems">${btn('newDM:'+i,say`New chat with ${p.name}`,'plus',say('New chat'))}
   ${d.map(t=>btn('thread:'+t.id,t.title,'',`<span>${esc(t.title)}<small>${esc(projectById(t.project)?.title||say('No project'))}</small></span>`,selected&&current===t?'chosen':'')).join('')}</div></details>`
 }).join('');
 $('[data-action=home]').classList.toggle('chosen',isHome&&!projectPage);
 $('[data-action=projects]').classList.toggle('chosen',!!projectPage);
 $('#dest').innerHTML=all().filter(t=>!t.archived).map(t=>`<option value="${esc(t.id)}">${esc([projectById(t.project)?.title,t.member!=null?team[t.member].name:'',t.title].filter(Boolean).join(' · '))}</option>`).join('');
 $('#dest').value=current.archived?defaultChat().id:current.id
}
function tileNote(p){
 const v=hub.pulse?.[p.id],open=v?['todo','doing','blocked','review'].reduce((n,k)=>n+(v.tasks[k]||0),0):0;
 return v?.mine?say`${count(v.mine,'question')} for you`:open?count(open,'open task'):p.linked?say('Linked folder'):say('Asterhall folder')
}
function projectBoard(){
 const root=$('#projectView'),p=projectById(projectPage);
 const remembered=root.scrollTop;
 const open=projectPage&&projectPage!=='all'&&p;
 // Never redraw under someone who is typing. The desk catches up when the field loses focus.
 if(root.contains(document.activeElement)&&document.activeElement.matches('textarea,input,select')){
  document.activeElement.addEventListener('focusout',()=>setTimeout(()=>{if(projectPage)projectBoard()},140),{once:true});return
 }
 if(!open){
  root.innerHTML=say`<div class="shelf"><div class="shelfHead"><h1>Projects</h1>
     ${btn('projectEdit',say('New project'),'plus',say('New project'),'primary')}</div>
     <div class="libraryGrid">${hub.projects.map(card=>{
      const jobs=projectJobs(card).length,rooms=roomsOf(card).sort(recentFirst);
      return `<button class="projectTile" data-action="project:${card.id}" style="--hue:${worlds[card.theme].accent}">
        <div class="land">${projectArt(card)}<span class="tileStatus ${jobs?'busy':''}">${jobs?say`${jobs} working`:worlds[card.theme].name}</span></div>
        <div class="tileText"><h2>${esc(card.title)}${icon('arrow')}</h2>
        <div><span class="miniTeam">${card.team.slice(0,4).map(i=>avatar(i)).join('')}${card.team.length>4?' +'+(card.team.length-4):''}</span><span>${count(rooms.length,'chat')}</span><span>${tileNote(card)}</span></div></div></button>`
     }).join('')}
     <button class="projectEmpty" data-action="projectEdit">${icon('plus')}<b>Add a project</b><small>Start fresh or link a folder</small></button></div>
     <div class="shelfHead"><h2>Continue working</h2></div>
     ${roomList(hub.rooms.filter(t=>!t.archived&&projectById(t.project)).sort(recentFirst).slice(0,5),true)}</div>`
 }else{
   keepDrafts(root,()=>{root.innerHTML=projectDesk(p)});bindDesk(root);
 }
 root.scrollTop=remembered;manor.paint();
}
function roomList(rooms,library){
 return `<div class="roomStack">${rooms.map(t=>{
  const date=mostRecent(t);
  const last=shownFeed(t.id).at(-1);
  const sub=library?projectById(t.project)?.title:last?nameOf(last)+' · '+last.text.slice(0,100):say('No messages yet');
  return `<button class="roomCard" data-action="thread:${esc(t.id)}">${t.member!=null?avatar(t.member):icon('hash')}<span><b>${esc(t.title)}</b><small>${esc(sub||'')}</small></span><time>${date?new Date(date).toLocaleDateString(locale,{month:'short',day:'numeric'}):''}</time>${icon('go')}</button>`
 }).join('')||say`<p>Start a team conversation or a direct chat here.</p>`}</div>`
}
function openProject(id='all'){
 filePreview.clear();
 if(activeVoice?.target.startsWith('chat')){voice.stop();notify(say('Finishing dictation in the original draft.'))}
 if(modal.open)modal.close();
 if(projectById(id)&&id!==projectPage){deskQuery='';deskKind='all'}
 projectPage=projectById(id)?id:'all';isHome=true;
 drawer=false;if(short.matches&&!noteOpen)side='none';
 const p=activeProject();
 history.replaceState(null,'',p?'#project/'+p.id:'#projects');
 document.title='Asterhall · '+(p?.title||say('Projects'));
 $('#home').hidden=$('#room').hidden=$('#workFiles').hidden=$('#roomInfo').hidden=true;
 $('#projectView').hidden=false;$('#projectView').scrollTop=0;
 $('#heading').innerHTML=icon('layers')+'<b>'+esc(p?.title||say('Project library'))+'</b>';
 navList();drawCards();panels();projectBoard()
}
function projectOptions(selected,member){
 return say`<option value="Workbench" ${!projectById(selected)?'selected':''}>No project</option>${hub.projects.map(p=>`<option value="${p.id}" ${p.id===selected?'selected':''} ${member!=null&&!p.team.includes(member)?'disabled':''}>${esc(p.title)}</option>`).join('')}`
}
async function refreshCatalog(){
 if(hub.polling)await hub.polling.catch(()=>{});
 await refreshHub()
}
function updateThreadGuide(){
 const bar=$('#threadGuide');
 bar.hidden=isHome||!current.connected||current.archived;
 if(bar.hidden)return;
 const topic=current.topic||current.title,description=current.description||'';
 bar.querySelector('strong').textContent=topic;
 bar.querySelector('.guideSummary').textContent=description.replace(/\s+/g,' ');
 bar.querySelector('small').textContent=description?say('Every round'):say('Add instructions');
 bar.classList.toggle('hasInstructions',!!description);
 bar.title=description?topic+'\n'+description:say('Edit topic and instructions for this conversation');
 bar.setAttribute('aria-label',say`Edit topic and instructions for ${topic}${description?say('. Active every round.'):''}`);
}
function conversationForm(key,member=null,existing=null,focusGuide=false){
 closeNav();
 const project=projectById(key);
 if(!existing&&member!=null&&project&&!project.team.includes(member))key='Workbench';
 const picker=say`<option value="">Group chat</option>${team.map((p,i)=>p.removed&&i!==member?'':say`<option value="${i}" ${i===member?'selected':''}>Direct · ${p.name}</option>`).join('')}`;
 dialog(existing?say('Conversation settings'):say('New conversation'),say`<form id="chatSetup" class="catalogForm">
 <label>Name<input required maxlength="70" id="chatName" autocomplete="off" placeholder="Conversation title" value="${esc(existing?.title||'')}"></label>
 <div class="chatProperties">
 <label>Conversation<select id="chatKind" ${existing?'disabled':''}>${picker}</select></label>
 <label>Project<select id="chatProject">${projectOptions(key,member)}</select></label>
 </div>
 <small id="routeHint"></small>
 <section class="guideFields" aria-label="Thread instructions">
  <div class="guideLabel"><label for="chatTopic">Topic</label><button type="button" id="resetTopic" hidden>Use thread name</button></div>
  <input id="chatTopic" maxlength="160" autocomplete="off" aria-describedby="topicHint">
  <small id="topicHint">Leave blank to follow the conversation name.</small>
  <div class="guideLabel"><label for="chatDescription">Description &amp; instructions</label><small id="guideLength"></small></div>
  <textarea id="chatDescription" rows="4" maxlength="4000" placeholder="Set the focus, tone, language, or response format for this chat…" aria-describedby="guideHint"></textarea>
  <small id="guideHint">Every agent uses these instructions each round in this conversation only, even with history off.</small>
 </section>
 <div role="alert" class="issue"></div>
 <button type="submit" class="primary">${existing?say('Save changes'):say('Create conversation')}</button></form>`);
 const form=$('#chatSetup'),title=$('#chatName'),kind=$('#chatKind'),dest=$('#chatProject');
 const from=existing?.project,guideRev=existing?.guideRev||0;
 const topic=$('#chatTopic'),description=$('#chatDescription'),reset=$('#resetTopic');
 topic.value=existing?.topic||'';description.value=existing?.description||'';
 const updateGuide=()=>{
   topic.placeholder=title.value.trim()||say('Same as conversation name');
   reset.hidden=!topic.value;
   $('#guideLength').textContent=description.value.length+' / 4000';
 };
 title.oninput=topic.oninput=description.oninput=updateGuide;
 reset.onclick=()=>{topic.value='';updateGuide();topic.focus()};
 updateGuide();
 const hint=()=>{
   const p=projectById(dest.value);
   $('#routeHint').textContent=[p?p.folder:say('General chats use Asterhall’s Workbench folder.'),existing?say('History stays with this conversation. Future runs use this destination.'):''].join(' ');
 };
 kind.onchange=()=>{
   member=kind.value===''?null:Number(kind.value);
   const id=dest.value;
   dest.innerHTML=projectOptions(id,member);
   if(member!=null&&!projectById(id)?.team.includes(member))dest.value='Workbench';hint();
 };
 dest.onchange=hint;hint();(focusGuide?description:title).focus();
 form.onsubmit=async e=>{
  e.preventDefault();
  const submit=form.querySelector('.primary');submit.disabled=true;
  try{
   const result=await api(existing?'move':'new',{title:title.value.trim(),member,project:dest.value,thread:existing?.id,from,
       topic:topic.value.trim(),description:description.value.trim(),guideRev});
   await refreshCatalog();
   if(form.isConnected){
     if(existing&&existing===current&&existing.project===from){
       modal.close();updateThreadGuide();message.focus({preventScroll:true});
       notify(say('Conversation settings saved.'));
     }else{chooseView(result.id);message.focus()}
   }
  }catch(err){form.querySelector('.issue').textContent=err.message;submit.disabled=false}
 }
}
async function coverFromUpload(file){
 if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>12*1024*1024)throw Error(say('Use a JPG, PNG or WebP up to 12 MB.'));
 const img=await createImageBitmap(file);
 try{
  const canvas=document.createElement('canvas'),scale=Math.max(1080/img.width,480/img.height);
  canvas.width=1080;canvas.height=480;
  canvas.getContext('2d').drawImage(img,(1080-img.width*scale)/2,(480-img.height*scale)/2,img.width*scale,img.height*scale);
  return canvas.toDataURL('image/jpeg',.88)
 }finally{img.close()}
}
function editProject(id){
 const saved=projectById(id),active=saved?.team||squadSlots();
 let cover,theme=saved?.theme||'asterhall';
 dialog(saved?say('Edit project'):say('New project'),say`<form id="projectSetup" class="catalogForm">
 <div id="artPreview" class="land"></div>
 <div class="artTools"><label for="coverFile">${icon('save')} Upload cover</label><input id="coverFile" type="file" accept="image/png,image/jpeg,image/webp" hidden>
 <button id="useScene" type="button">Use animated cover</button></div>
 <label>Project name<input required id="projectTitle" maxlength="70" value="${esc(saved?.title||'')}" placeholder="Name your project" autocomplete="off"></label>
 <label>Environment<select id="environment">${Object.entries(worlds).map(([k,v])=>`<option value="${k}" ${k===theme?'selected':''}>${v.name}</option>`).join('')}</select></label>
 ${saved?`<small>${esc(saved.folder)}</small>`:say`<label>Location<select id="folderKind"><option value="new">New folder in Asterhall</option><option value="linked">Link an existing folder</option></select></label>
 <div id="chooseLocation" hidden><div><input id="projectFolder" aria-label="Folder path" placeholder="Paste an absolute folder path"><button id="browse" type="button">Browse…</button></div>
 <small>Work edits this folder directly. Choose a trusted project folder. No files are moved.</small></div>`}
 <fieldset><legend>Project team</legend>${squadSlots().map(i=>[team[i],i]).map(([p,i])=>`<label>${avatar(i)}${p.name}<input type="checkbox" name="staff" value="${i}" ${active.includes(i)?'checked':''}></label>`).join('')}</fieldset>
 <small>Open a teammate’s card in this project to set its model and thinking effort.</small><div role="alert" class="issue"></div>
 <button type="submit" class="primary">${saved?say('Save changes'):say('Create project')}</button></form>`);
 const form=$('#projectSetup'),error=form.querySelector('.issue'),preview=$('#artPreview'),submit=form.querySelector('.primary'),title=$('#projectTitle');
 const paint=()=>{
  const custom=cover===undefined?saved?.custom:!!cover;
  preview.innerHTML=cover?`<img class="coverImg" src="${cover}" alt="">`:custom?projectArt(saved):landscape(theme,id||'preview');
  $('#useScene').disabled=!custom;
 };
 paint();
 $('#environment').onchange=e=>{theme=e.target.value;paint()};
 $('#coverFile').onchange=async e=>{
   if(!e.target.files.length)return;
   submit.disabled=true;error.textContent='';
   try{cover=await coverFromUpload(e.target.files[0]);if(form.isConnected)paint()}
   catch(err){error.textContent=err.message}finally{submit.disabled=false}
 };
 $('#useScene').onclick=()=>{cover='';$('#coverFile').value='';paint()};
 if(!saved){
   const kind=$('#folderKind'),path=$('#projectFolder'),browse=$('#browse');
   kind.onchange=()=>{$('#chooseLocation').hidden=kind.value==='new';path.required=kind.value==='linked'};
   browse.onclick=async()=>{
    browse.disabled=true;error.textContent=say('Choose a folder on this PC…');
    try{
      const value=(await api('pick-folder',{})).folder;
      if(value){path.value=value;if(!title.value)title.value=value.split(/[\\/]/).at(-1).slice(0,70)}
      error.textContent=''
    }catch{error.textContent=say('Paste the folder path instead.')}finally{browse.disabled=false}
   };
 }
 form.onsubmit=async e=>{
  e.preventDefault();submit.disabled=true;error.textContent='';
  const staff=new FormData(form).getAll('staff').map(Number);
  const folder=!saved&&$('#folderKind').value==='linked'?$('#projectFolder').value.trim():'';
  try{
   if(!saved&&$('#folderKind').value==='linked'&&!folder)throw Error(say('Choose an existing folder first.'));
   const result=await api('project',{id:saved?.id,rev:saved?.rev,title:title.value.trim(),team:staff,theme,folder,cover});
   hub.projects=result.projects;if(form.isConnected)openProject(result.id)
  }catch(err){error.textContent=err.message;submit.disabled=false}
 };
 title.focus()
}

function updateProjectBadge(){
 updateThreadGuide();
 const p=activeProject();
 const head=$('#heading');
 head.querySelector('.projectBadge')?.remove();
 if(isHome||!current.connected)return;
 $('#room').style.setProperty('--hue',p?worlds[p.theme].accent:'#c0afff');
 head.querySelector('.local')?.remove();
 head.insertAdjacentHTML('beforeend',btn(p?'project:'+p.id:'moveChat',p?say`Open ${p.title}`:say('Assign a project'),'layers','<span>'+esc(p?.title||say('No project'))+'</span>','projectBadge'));
}
