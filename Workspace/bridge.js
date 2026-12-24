'use strict';
// The client keeps local notes and recording buffers separate from agent requests.
const hub={retries:[],owner:'You',peers:[],projects:[],rooms:[],byThread:new Map(),files:new Map(),cursor:0,agents:[],settings:[],jobs:[],stats:{},ready:false,
  mode:'plan',selected:[],quote:null,limit:32,posting:false,polling:null,request:null};
async function api(path,body){
 const options={headers:{'X-Asterhall-Client':'workspace'},cache:'no-store'};
 if(body){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(body)}
 const res=await fetch('/api/'+path,options);
 const data=await res.json();
 if(!res.ok)throw Error(data.error||'Asterhall service unavailable.');
 return data;
}
const feedFor=id=>hub.byThread.get(id)||[];
function pushStateData(data){
 if(data.roster){
   if(JSON.stringify(hub.roster)!==JSON.stringify(data.roster)){
     hub.roster=data.roster;
     team.splice(0,team.length,...data.roster.map(b=>({...b})));spriteCache.clear();loadPortraits()
   }
   hub.owner=data.owner;
   $('.account strong').textContent=Array.from(hub.owner)[0];
   $('.account span').firstChild.textContent=hub.owner;
 }
 const detected=data.liveAgents||data.agents||hub.agents;
 const agentChange=JSON.stringify(hub.agents)!==JSON.stringify(detected)||JSON.stringify(hub.settings)!==JSON.stringify(data.settings);
 hub.agents=detected;hub.settings=data.settings;
 if(data.files){hub.models=data.models;hub.efforts=data.efforts;hub.stats=data.stats;for(const f of data.files)hub.files.set(f.id,f)}
 if(agentChange)$('#agentOptions')?.refreshHealth?.();
 const catalogChange=JSON.stringify(hub.projects)!==JSON.stringify(data.projects);
 hub.projects=data.projects;hub.plugins=data.plugins;
 let roomsChanged=catalogChange;
 for(const t of data.threads){
  const existing=hub.rooms.find(c=>c.id===t.id);
  if(!existing){hub.rooms.push({...t,connected:true});roomsChanged=true}
  else if(t.project!==existing.project||t.title!==existing.title||t.guideRev!==existing.guideRev||existing.archived!==t.archived){
    if(existing===current&&existing.project!==t.project){
     hub.mode='plan';hub.explicit=false;
     hub.selected=t.member!=null&&teamFor(t).includes(t.member)?[t.member]:[];
    }
    Object.assign(existing,t);roomsChanged=true
  }
 }
 const touched=new Set();
 if(JSON.stringify(hub.retries)!==JSON.stringify(data.retries)){
   for(const row of [...hub.retries,...data.retries])touched.add(row.thread);
   hub.retries=data.retries
 }
 for(const f of data.peerFiles||[])hub.files.set(f.id,f);
 const peers=data.peers||[];
 if(JSON.stringify(hub.peers)!==JSON.stringify(peers)){
  const prev=new Map(hub.peers.map(r=>[r.request,r.stage]));
  for(const row of peers)if(prev.get(row.request)!==row.stage)touched.add(row.thread);
  hub.peers=peers;updatePeerBadge();
  if(modal.open&&$('#peerInbox'))peerQueue();
 }
 for(const m of data.posts){
   if(m.seq<=hub.cursor)continue;
   if(!hub.byThread.has(m.thread))hub.byThread.set(m.thread,[]);
   hub.byThread.get(m.thread).push(m);hub.cursor=m.seq;touched.add(m.thread);
 }
 const changed=roomsChanged||agentChange||JSON.stringify(hub.jobs)!==JSON.stringify(data.jobs);
 hub.jobs=data.jobs;
 if(data.alerts)updateNotifications(data.alerts);
 team.forEach((p,i)=>{
  p.working=hub.jobs.some(j=>j.agent===i);
  p.state=!hub.agents[i]?.installed?'Unavailable':p.working?'Working':'Idle';
 });
 return {roomsChanged,touched,changed};
}
async function refreshHub(){
 if(hub.polling)return hub.polling;
 hub.polling=(async()=>{
   const data=await api('history?after='+hub.cursor);
   const {touched,changed,roomsChanged}=pushStateData(data);
   if(roomsChanged){const old=$('#dest').value;navList();if(old)$('#dest').value=old}
   if(changed){drawCards();if(isHome&&!projectPage)manor.render();else manor.paint()}
   if(projectPage&&(changed||touched.size))projectBoard();
   if(!isHome&&current.connected){
     if(roomsChanged){
       updateSelection(hub.selected.filter(i=>teamFor(current).includes(i)));
       $('#heading b').textContent=current.title;updateProjectBadge();document.title='Asterhall · '+current.title;
     }
     if(touched.has(current.id)||roomsChanged){
      const feed=$('#feed'),y=feed.scrollTop,atEnd=feed.scrollHeight-y-feed.clientHeight<95;
      drawFeed();if(!atEnd)feed.scrollTop=y;
     }
     if(changed||touched.has(current.id))drawRouting();
     // Offer one review only for a newly returned, explicitly opted-in turn in the foreground.
     const ready=data.posts.find(p=>p.thread===current.id&&p.gitReview&&!p.issues?.length&&
       feedFor(p.thread).some(src=>src.id===p.quote&&src.preparePush));
     if(ready&&document.hasFocus()&&!modal.open&&!activeVoice&&!hub.jobs.some(j=>j.thread===current.id)){
       reviewGitPush(ready.id);
     }
   }
   if(!hub.ready){hub.ready=true;if(!isHome)drawRouting();drawCards()}
 })().finally(()=>{hub.polling=null});
 return hub.polling;
}
async function pollHub(){
 try{await refreshHub()}catch{if(hub.ready){hub.ready=false;if(!isHome)drawRouting();drawCards()}}
 setTimeout(pollHub,hub.jobs.length?1600:6500);
}
async function bootAsterhall(){
 try{
   pushStateData(await api('history'));hub.ready=true;
   const last=find(read('last'));
   current=last?.connected?last:defaultChat();
   dms.splice(0,dms.length,...team.map((p,i)=>hub.rooms.find(t=>t.id==='dm'+i)));
   route();setTimeout(pollHub,4000);
   if(new URLSearchParams(location.search).get('asterhallWindow')==='1')listenForAlerts();
 }catch(err){console.error('Workspace unavailable',err.message);notify('Asterhall could not open your local history. Retrying…');setTimeout(bootAsterhall,4500)}
}
function startThread(){
 hub.limit=32;hub.quote=null;hub.mode='plan';hub.explicit=false;
 hub.selected=current.member!=null&&current.connected&&teamFor(current).includes(current.member)?[current.member]:[];
 drawRouting();
}
function drawRouting(){
 const connected=!!current.connected&&!current.archived;
 $('#routeLine').hidden=!connected;
 $('#composing').hidden=!!current.archived;
 const running=hub.jobs.filter(x=>x.thread===current.id);
 $('#runLine').innerHTML=running.map(j=>`<span>${dot(j.agent)} ${team[j.agent].name} · ${esc(j.phase||(j.mode==='plan'?'Planning':'Working'))}${(j.permissions||[]).map(p=>btn('toolReview:'+j.id+':'+p.id,'Review tool request','','Review '+esc(p.tool),'toolReview')).join('')}${btn('stopJob:'+j.id,j.discussion?'Stop this discussion':'Stop this run','stop')}</span>`).join('');
 $('#runLine').hidden=!running.length;
 $('#contextLine').hidden=!hub.quote;
 $('#contextLine').innerHTML=hub.quote?`<span>${esc(nameOf(hub.quote))} · ${esc(hub.quote.text.slice(0,100))}</span>${btn('unquote','Remove quote','close')}`:'';
 const names=hub.selected.map(i=>team[i].name).join(' · ');
 $('#recipients').innerHTML=icon(hub.selected.length?'at':'lock')+`<span>${esc(names||'Save only')}</span>`+icon('down');
 $('#mode').textContent=hub.mode==='work'?(hub.selected.length>1?'Parallel Work':'Solo Work'):'Plan';
 $('#mode').disabled=!hub.selected.length;
 $('#send').title=hub.selected.length?'Review before sending':'Save locally';
 $('#send').setAttribute('aria-label',$('#send').title);
 $('#chatNotice').textContent=!connected?'Local only · No agents':!hub.ready?'Reconnecting to Asterhall…':!hub.selected.length?'Saved on this PC · Select recipients to ask agents':hub.mode==='work'?(hub.selected.length>1?'Separate copies · Review overlapping edits':'Work · Can edit the selected folder'):'Plan · Read-only';
 $('#workFiles').hidden=$('#roomInfo').hidden=!current.connected;
 resizeInput();
}
function pickTargets(){
 const allowed=teamFor(current).filter(i=>current.member==null||i===current.member);
 if(!allowed.length)return notify('Add this agent to the project team or change the conversation’s project.');
 dialog('Choose recipients',`<p>${current.member==null?'All replies stay in this conversation.':'Only this agent can receive your message.'} Choose Save only to keep it local.</p>
 <form id="targetForm">${allowed.map(i=>`<label class="targetRow">${avatar(i)}<span>${team[i].name}<small>${esc(hub.agents[i].engine)} ${esc(hub.agents[i].version)}</small></span><input type="checkbox" name="member" value="${i}" ${hub.selected.includes(i)?'checked':''} ${hub.agents[i].installed?'':'disabled'}></label>`).join('')}
 <div class="bottomButtons"><button type="button" data-action="localOnly">Save only</button><button class="primary">Apply</button></div></form>`);
 $('#targetForm').onsubmit=e=>{
  e.preventDefault();hub.explicit=true;updateSelection(new FormData(e.currentTarget).getAll('member').map(Number));
  modal.close();drawRouting();message.focus()
 };
}
function mentionTargets(text){
 const found=new Set();
 const mentions=new Map();
 for(const [i,b] of team.entries()){
   for(const word of [b.id,b.name,b.alias])mentions.set(word.toLowerCase(),i);
 }
 for(const [i,b] of team.entries()){
   for(const word of [b.engine,b.provider]){
     const key=word.toLowerCase();
     if(!mentions.has(key)&&team.filter(p=>p.provider===b.provider).length===1)mentions.set(key,i)
   }
 }
 const labels=[...mentions.keys()].sort((a,b)=>b.length-a.length);
 for(const part of text.matchAll(/[@＠]/g)){
   const tail=text.slice(part.index+1).toLowerCase();
   const match=labels.find(s=>tail.startsWith(s)&&!(/[a-z0-9_-]$/i.test(s)&&/^[a-z0-9_-]/i.test(tail.slice(s.length))));
   const i=mentions.get(match);
   if(i!==undefined&&teamFor(current).includes(i))found.add(i)
 }
 return [...found]
}
function submitAsterhall(text){
 if(!hub.ready||hub.posting){notify('Wait for Asterhall to reconnect or finish saving.');return}
 if(current.archived)return;
 if(current.member==null&&!hub.explicit&&!hub.selected.length){updateSelection(mentionTargets(text));drawRouting()}
 const t=current,agents=hub.selected.slice(),quoted=hub.quote,files=draftFiles().slice();
 if(!agents.every(i=>teamFor(t).includes(i)))return notify('Select members of this project team.');
 const group=hub.mode==='work'&&agents.length>1;
 const payload={thread:t.id,project:t.project,guideRev:t.guideRev,agents,text,mode:hub.mode,quote:quoted?.id||null,parallel:group,settings:agents.map(i=>agentSetting(i))};
 const commit=async history=>{
   if(hub.posting||current!==t||message.value.trim()!==text||activeVoice?.target.startsWith('chat'))return;
   if(payload.mode==='work'&&agents.length===1&&$('#preparePush')?.checked)payload.preparePush=true;
   if(payload.mode==='plan'&&agents.length)payload.maxRounds=Number($('#roundLimit').value);
   if(group)payload.briefs=Object.fromEntries($$('#modal [data-brief]').map(el=>[el.dataset.brief,el.value.trim()]).filter(([,value])=>value));
   const picker=$('#peerTarget');
   if(agents.length===1&&picker&&!picker.disabled&&picker.value!==''){
     payload.reviewer=Number(picker.value);payload.reviewSetting=agentSetting(payload.reviewer)
   }
   const signature=JSON.stringify([payload,history,files.map(f=>f.key)]);
   if(hub.request?.signature!==signature)hub.request={signature,id:crypto.randomUUID()};
   hub.posting=true;drawAttachments();if(modal.open)modal.close();
   try{
    await sendWithFiles({...payload,id:hub.request.id,history,confirmed:!!agents.length},files);
    releaseFiles(t.id,files);
    if(payload.maxRounds)write('rounds.'+t.id,String(payload.maxRounds));
    hub.request=null;
    if(current===t&&message.value.trim()===text){message.value='';updateMessage();hub.quote=null}
    else if(current!==t&&read('draft.'+t.id).trim()===text)write('draft.'+t.id,'');
    if(hub.polling)await hub.polling.catch(()=>{});
    await refreshHub().catch(()=>notify('Saved. Reconnecting to the workspace…'));
    if(current===t){drawRouting();$('#feed').scrollTop=$('#feed').scrollHeight}
   }catch(err){notify(err.message||'Could not save. Your draft is intact.')}
   finally{hub.posting=false;drawAttachments()}
 };
 if(!agents.length)return commit(false);
 dialog(group?'Parallel Work':hub.mode==='work'?'Solo Work':'Ask for a plan',`<p>Send to <b>${agents.map(i=>esc(team[i].name)+' · '+esc(hub.agents[i].engine)).join(', ')}</b> in ${esc(t.title)}.</p>
 ${t.topic||t.description?`<details class="guideReview"><summary>${icon('pin')}<span>${esc(t.topic||t.title)}</span><small>Every round</small></summary><p>${esc(t.description||'Use this topic for every response.')}</p></details>`:''}
 <div class="sendPreview">${esc(text)}${files.length?attachmentReview(files):''}</div>
 ${hub.mode==='plan'?`<section class="roundControl">
     <label for="roundLimit">Maximum rounds</label><select id="roundLimit">${[1,2,3,4,5].map(n=>`<option value="${n}">${n} ${n===1?'round':'rounds'}</option>`).join('')}</select>
     <small id="roundCost" aria-live="polite"></small></section>`:''}
  ${assignmentMarkup(agents,group)}${peerPicker(agents,t)}
  ${hub.mode==='work'&&agents.length===1?`<label class="share"><input type="checkbox" id="preparePush"> Prepare commit for push review</label>
  <p class="pushHint">Allow a local commit of the requested changes. Keep this chat in front to see the review when ready. Only your approval on this PC can push.</p>`:''}
 <p>${group?'Each agent takes one coordination turn and one work turn. They exchange named updates and copies of finished inputs. Only uncontested changes are applied to':hub.mode==='work'?'This agent may change files in':'Planning uses the read-only or plan setting in'} <b>${esc(projectPath(t))}</b>. The provider may use your account quota. ${quoted?'The selected quote is included.':''}</p>
 <label class="share"><input id="withHistory" type="checkbox"> Include up to 14 recent messages from this thread</label>
 <p>Notes and other chats stay separate. Agents can use project tools. Their responses appear in this conversation.</p>
 <div class="bottomButtons">${btn('dismiss','Cancel','','Cancel')}<button class="primary" id="postConfirmed">Send to ${agents.length===1?esc(team[agents[0]].name):agents.length+' agents'}</button></div>`);
 const rounds=$('#roundLimit');
 if(rounds){
    const previous=Number(read('rounds.'+t.id,'1'));
    rounds.value=String([1,2,3,4,5].includes(previous)?previous:1);
    rounds.onchange=()=>{
      const n=Number(rounds.value),count=n*agents.length;
      $('#roundCost').textContent=`Up to ${count} planning ${count===1?'turn':'turns'} · ${agents.length} ${agents.length===1?'agent':'agents'} × ${n} ${n===1?'round':'rounds'}. `+
        (n===1?'One independent reply per agent.':'First answers are independent. Later rounds share the previous replies by name. A missing answer pauses the discussion. Stop ends the whole discussion.');
      const peer=$('#peerTarget');
      if(peer){peer.disabled=n>1;peer.closest('label').hidden=n>1}
    };
    rounds.onchange()
 }
 $('#postConfirmed').onclick=()=>commit($('#withHistory').checked);
}
function fileLink(f,inChat=false){
 if(!f)return '';
 const unit=f.size<1024?f.size+' B':f.size>=1048576?(f.size/1048576).toFixed(1)+' MB':Math.max(1,Math.round(f.size/1024))+' KB';
 if(inChat===true)return `<div class="fileItem"><button data-attachment="${esc(f.id)}" title="Preview ${esc(f.name)}">${icon('clip')}<span>${esc(f.name)}</span><small>${unit}</small></button><a class="downloadFile" title="Download ${esc(f.name)}" aria-label="Download ${esc(f.name)}" href="/api/file/${encodeURIComponent(f.id)}" download>${icon('save')}</a></div>`;
 return `<a class="fileItem" download href="/api/file/${encodeURIComponent(f.id)}">${icon('save')}<span>${esc(f.name)}</span><small>${unit}</small></a>`;
}
let gitReviewBusy=false;
async function reviewGitPush(post='',repo=''){
 const t=current;
 if(gitReviewBusy||!t.connected||t.archived)return;
 gitReviewBusy=true;
 const project=t.project;
 if(modal.open)modal.close();
 notify('Opening Git review on the Asterhall PC…');
 try{
   const result=await api('git-review',{thread:t.id,project,post,repo});
   if(result.repos){
     if(current!==t||t.project!==project)return;
     dialog('Choose a repository',`<p>Review the current branch of one checkout in ${esc(t.title)}.</p>
       <select id="pushRepo" aria-label="Repository">${result.repos.map(path=>`<option value="${esc(path)}">${esc(path==='.'?projectPath(t):path)}</option>`).join('')}</select>
       <div class="bottomButtons">${btn('dismiss','Cancel','','Cancel')}<button class="primary" id="openGitReview">Review push</button></div>`);
     $('#openGitReview').onclick=()=>{if(current===t&&project===t.project)reviewGitPush(post,$('#pushRepo').value)};
   }else if(result.cancelled)notify('Cancelled. Your commit stays local.');
   else if(result.pushed){
     notify('Verified '+result.sha.slice(0,10)+' on '+result.branch+'.');
     await refreshHub().catch(()=>{});
     if(current===t)$('#feed').scrollTop=$('#feed').scrollHeight;
   }
 }catch(e){notify(e.message||'Check the branch on GitHub before retrying.')}
 finally{gitReviewBusy=false}
}
function roomInfo(){
 const t=current;
 const files=[...hub.files.values()].filter(f=>f.thread===t.id);
 dialog('Conversation details',`${t.archived?'':btn('moveChat','Edit topic, instructions, name or project','edit','Conversation settings','reviewBatch')}<p>${esc(t.title)} · ${feedFor(t.id).length} messages<br>${esc(projectPath(t))}</p>${t.archived?'':btn('reviewGit','Review local commits before pushing to GitHub','go','Review push','reviewBatch')}<div id="bookmarks"></div>
 <details class="book"><summary>Files · ${files.length}</summary>${files.map(fileLink).join('')}</details>`);
 const el=$('#bookmarks');
 api('records?thread='+encodeURIComponent(t.id)).then(r=>{
  if(!el.isConnected)return;
  el.innerHTML=`<details class="book"><summary>Reviews · ${r.reviews.length}</summary>${r.reviews.map(a=>`<details><summary>${new Date(a.created).toLocaleDateString()} · ${esc(a.outcome||a.status)}</summary><p>${esc(a.conclusion||'No recorded conclusion.')}</p></details>`).join('')}</details>
    <details class="book"><summary>Assignments · ${r.tasks.length}</summary>${r.tasks.map(a=>`<details><summary>${esc(a.requester)} → ${esc(a.worker)} · ${esc(a.status)}</summary><p>${esc(a.brief)}</p>${btn('result:'+t.id+':'+a.post,'Find original assignment','back','View in chat')}</details>`).join('')}</details>`
 }).catch(()=>el.textContent='Could not load records.');
}
async function reviewTool(job,key){
 const row=hub.jobs.find(j=>j.id===job&&j.thread===current.id);
 const item=row?.permissions?.find(p=>p.id===key);
 if(!item)return notify('This request has ended.');
 let review;
 const large=Number.isInteger(item.length);
 dialog('Review '+team[row.agent].name+'’s request',`<p>${esc(item.tool)} · ${esc(row.phase)} · ${esc(current.title)}</p>
  <pre class="toolInput" id="toolDetails" tabindex="0">${large?'Loading the full request…':esc(item.details)}</pre>
  <p>${item.turn?'These additional permissions last until this agent finishes the current turn.':'Check the action and its target. Allow once applies only to this request.'}</p>
  <div class="bottomButtons" style="flex-wrap:wrap"><button id="rejectTool">Decline</button>
   <button id="acceptTool" class="primary" ${large?'disabled':''}>${item.turn?'Allow for this turn':'Allow once'}</button></div>`);
 const decide=async allow=>{
   modal.close();
   try{
     await api('tool-decision',{job,request:key,thread:row.thread,allow,review});
     if(hub.polling)await hub.polling.catch(()=>{});
     await refreshHub()
   }catch(err){notify(err.message)}
 };
 $('#rejectTool').onclick=()=>decide(false);
 const approve=$('#acceptTool'),preview=$('#toolDetails');
 approve.onclick=()=>decide(true);
 if(large){
   try{
     const data=await api('tool-details',{job,request:key,thread:row.thread});
     if(!preview.isConnected)return;
     if(typeof data.details!=='string'||Array.from(data.details).length!==item.length||!data.review)throw Error('Incomplete request. Reopen it to retry.');
     preview.textContent=data.details;
     review=data.review;
     approve.disabled=false;
   }catch(err){
     preview.textContent='Could not load this request. '+err.message;
   }
 }
}
function retryPlan(job){
 const row=hub.retries.find(r=>r.job===job&&r.thread===current.id);
 if(!row)return notify('This plan has already been retried or moved.');
 const original=feedFor(row.thread).find(p=>p.id===row.post);
 if(!original)return notify('Refresh this conversation.');
 const bot=team[row.agent],setting=agentSetting(row.agent),parallel=original.tag==='Parallel work';
 const left=(original.planning?.maxRounds||1)-row.round;
 dialog('Retry '+bot.name+'’s plan?',`<p>Ask <b>${esc(bot.name)}</b> for the missing answer in <b>${esc(current.title)}</b>. Only this agent retries.</p>
 ${left>0?`<label class="share"><input type="checkbox" id="resumeRounds" checked> Continue up to ${left} more ${left===1?'round':'rounds'} when this round is complete (${left*original.targets.length} additional ${left*original.targets.length===1?'turn':'turns'}).</label>`:''}
  <div class="sendPreview">${esc(original.text)}</div>
  <p>${esc(bot.engine)} · ${esc(settingSummary(row.agent))} · Read-only</p>
  <p>${parallel?'This recovers the planning handoff only. Parallel work stays stopped. ':''}${original.quote?'Includes the original quote. ':''}${original.planning?.history?'Reuses history from before the request. ':'No extra chat history. '}This may use provider quota.</p>
  <div class="bottomButtons">${btn('dismiss','Cancel','','Cancel')}<button id="confirmRetry" class="primary">Retry plan</button></div>`);
 $('#confirmRetry').onclick=async e=>{
   const resumeRounds=$('#resumeRounds')?.checked??true;
   e.currentTarget.disabled=true;modal.close();
   try{
     await api('retry-plan',{job,thread:row.thread,project:row.project,setting,confirmed:true,resumeRounds});
     if(hub.polling)await hub.polling.catch(()=>{});
     await refreshHub();notify('Requested a new plan from '+bot.name+'.')
   }catch(err){notify(err.message)}
 }
}
function historyMarkup(t,focus){
 const all=messages(t),index=new Map(all.map((a,i)=>[a.id,i]));
 if(index.has(focus))hub.limit=Math.max(hub.limit,all.length-index.get(focus)+4);
 const list=all.slice(-hub.limit);
 const item=p=>{
   const i=p.author,src=all[index.get(p.quote)],system=i===-2;
   const ref=(q,label)=>q?`<button class="quoted" data-action="quote:${esc(q.id)}"><b>${icon('back')}${esc(label)}${q.round?' · Round '+q.round:''}</b><span>${esc(q.text.slice(0,160))}</span></button>`:'';
   const cited=(p.refs||[]).map(r=>ref(all[index.get(r.id)],team[r.author].name+' · '+r.label)).join('');
   const quote=src&&src.author!==-2&&!(p.refs||[]).some(r=>r.id===p.quote)?ref(src,nameOf(src)):'';
   const retry=hub.retries.find(r=>r.message===p.id&&r.thread===t.id);
   const resume=workRecipient(t,p);
   const push=!t.archived&&i>=0&&(p.gitReview||(/^Work\b/.test(p.tag||'')&&/\bgit\b[^\n]{0,90}\bpush\b/i.test(p.text)));
   const timestamp=p.ts?new Date(p.ts).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):p.at;
   const author=i>=0?btn("profile:"+i,"Model and effort for "+team[i].name,"",avatar(i),"agentFace"):`<span class="me">${system?icon('layers'):esc(Array.from(hub.owner)[0])}</span>`;
   const meta=[p.proposal,p.tag,p.preparePush?'Commit requested':'',p.gitReview?'Push review':'',p.maxRounds?'Round '+p.round+'/'+p.maxRounds:p.planning?.maxRounds?'Up to '+p.planning.maxRounds+' rounds':'',p.targets?.map(j=>team[j].name).join(', ')].filter(Boolean).join(' · ');
   const body=`<p>${postBody(p.text)}</p>${p.briefs?Object.entries(p.briefs).map(([n,text])=>`<div class="briefNote"><b>${esc(team[n].name)}</b> ${esc(text)}</div>`).join(''):''}${p.batch?btn('workFiles:'+p.batch,'Open work files','layers','Files','reviewBatch')+btn('reviewRun:'+p.batch,'Review file changes','review','Review changes','reviewBatch'):''}`;
   return `<article class="${system?'event':''}" data-post="${esc(p.id)}">${author}<div>
    <div class="by"><strong>${esc(nameOf(p))}</strong>${i>=0?`<small>${esc(team[i].engine)}</small>`:''}<time>${esc(timestamp)}</time>${t.archived?'':btn('respond:'+p.id,'Quote this message','back','','respond')}</div>
    ${meta?`<div class="postTag">${esc(meta)}</div>`:''}${cited||quote}
    ${p.text.length>900?`<details class="excerpt"><summary>${postBody(p.text.slice(0,150),true)}… <b>Read more</b></summary>${body}</details>`:body}
    ${(p.files||[]).map(id=>fileLink(hub.files.get(id),true)).join('')}${peerMarkup(p)}${push?btn('reviewGit:'+p.id,'Review the current local commits on this PC','go','Review push','reviewBatch'):''}${resume>=0?btn("continueWork:"+p.id,"Continue with "+team[resume].name,"play","Continue with "+esc(team[resume].name),"retryPlan"):""}${retry?btn('retryPlan:'+retry.job,'Retry plan with '+team[retry.agent].name,'restore','Retry '+esc(team[retry.agent].name)+'’s plan','retryPlan'):''}</div></article>`;
 };
 const count=all.length-list.length;
 return `${count>0?btn('earlier','Show earlier messages','layers','Load earlier messages · '+count,'earlier'):`<section class="brief"><div class="eyebrow">${t.archived?'Archived':t.member!=null?'Direct conversation':'Group chat'}</div><h1>${esc(t.title)}</h1><p>${t.member!=null?'Talk with '+esc(team[t.member].name):'Choose recipients above the message box. Replies stay here.'}</p></section>`}${list.map(item).join('')}`;
}

// Only the dedicated desktop window follows an activated Windows toast.
async function listenForAlerts(){
 let last=read('lastWindowAlert');
 const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 while(true){
   try{
     const {activation}=await api('window?after='+encodeURIComponent(last));
     if(!activation||activation.id===last)continue;
     last=activation.id;write('lastWindowAlert',last);
     // Focus is handled by Windows. Never interrupt dictation or close a pending dialog.
     if(activeVoice||(modal.open&&!$('#alertPanel'))){
       notify('Open the bell to review your notification.');continue;
     }
     if(activation.thread&&!find(activation.thread))await refreshHub();
     if(activeVoice||(modal.open&&!$('#alertPanel')))continue;
     if(activation.thread&&find(activation.thread)){
       if(isHome||current.id!==activation.thread)chooseView(activation.thread);
       else if(modal.open)modal.close();
       await refreshHub();
     }else if(!modal.open)showNotifications();
   }catch{await wait(2000)}
 }
}
// The host sends Windows notifications once, independent of the number of tabs.
function waitingForReview(){
 const items=[];
 for(const j of hub.jobs)for(const p of j.permissions||[]){
  items.push({thread:j.thread,job:j.id,key:p.id,label:team[j.agent].name+' needs permission',body:'Review '+p.tool});
 }
 for(const peer of hub.peers.filter(p=>p.stage==='pending')){
  items.push({thread:peer.thread,key:peer.request,label:team[peer.sender].name+' requested a review',body:'Open peer request'});
 }
 return items;
}
function updateNotifications(data){
 const before=hub.alerts?.recent?.[0],last=data.recent[0];
 hub.alerts=data;
 const pending=waitingForReview(),bell=$('#alertBell');
 if(modal.open&&$('#alertPanel')){
  write('lastAlert',last?.id||'');
  renderInbox();
 }else if(hub.ready&&last&&last.id!==before?.id&&last.id!==read('lastAlert')){
  notify(last.title+' · '+last.body);
 }
 const unseen=last&&last.id!==read('lastAlert');
 bell.classList.toggle('unread',!!unseen||!!pending.length);
 bell.classList.toggle('waiting',!!pending.length);
 bell.title=pending.length?'Notifications · '+pending.length+' awaiting review':unseen?'New notifications':'Notifications';
 bell.setAttribute('aria-label',bell.title);
}
function renderInbox(){
 const panel=$('#alertPanel');
 if(!panel)return;
 const data=hub.alerts,pending=waitingForReview(),recent=data.recent.filter(n=>n.kind==='complete');
 const rows=[...pending,...recent.map(n=>({thread:n.thread,label:n.title,body:n.body,ts:n.ts,attention:n.attention}))];
 const signature=JSON.stringify([rows,data.failed,data.soundFailed,data.desktop,data.sound,data.tray,data.trayManaged,data.trayFailed]);
 if(panel.signature===signature)return;
 panel.signature=signature;
 const makeRow=(r,i)=>{
  const title=find(r.thread)?.title||'Conversation';
  const stamp=r.ts?new Date(r.ts).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):'Review';
  return `<button type="button" class="alertRow ${r.ts&&!r.attention?'':'needsReview'}" data-slot="${i}">
    ${icon(r.ts&&!r.attention?'check':'lock')}<span><b>${esc(r.label)}</b><small>${esc(title)} · ${esc(r.body)}</small></span>
    <time>${esc(stamp)}</time></button>`;
 };
 $('#alertRows').innerHTML=rows.map(makeRow).join('')||'<p class="quietAlerts">No requests or finished runs this session.</p>';
 $('#alertRows').onclick=e=>{
  const el=e.target.closest('[data-slot]');if(!el)return;
  const r=rows[+el.dataset.slot];if(!r||!find(r.thread))return;
  chooseView(r.thread);if(r.job)reviewTool(r.job,r.key);
 };
 $('#desktopAlert').checked=data.desktop;
 $('#soundAlert').checked=data.sound;
 $('#trayOption').hidden=!data.trayManaged;
 $('#trayAlert').checked=data.tray!==false;
 $('#trayHint').textContent=data.trayFailed&&data.tray?'Windows could not use the icon. Run Start Asterhall.bat to reopen.':'Asterhall keeps running when you close the window. Click the icon by the clock to reopen it.';
 $('#soundAlert').disabled=$('#testAlert').disabled=!data.desktop;
 $('#alertHint').textContent=data.failed&&data.desktop?'Windows could not show the alert. Check notifications on this PC.':data.soundFailed&&data.sound?'Asterhall could not play the alert sound. Check your output device.':'Asterhall plays a short chime on this PC when Sound is on.';
}
function showNotifications(){
 if(!hub.alerts)return notify('Waiting for Asterhall to connect.');
 dialog('Notifications',`<section id="alertPanel">
  <div class="alertOptions">
   <label><input type="checkbox" id="desktopAlert">Windows alerts</label>
   <label><input type="checkbox" id="soundAlert">Sound</label>
   <button type="button" id="testAlert">Test</button>
  </div>
  <p id="alertHint" role="status"></p>
  <div class="alertOptions" id="trayOption" hidden>
   <label><input type="checkbox" id="trayAlert" aria-describedby="trayHint">Show Asterhall in the system tray</label>
   <small id="trayHint"></small>
  </div>
  <div id="alertRows"></div>
 </section>`);
 updateNotifications(hub.alerts);
 const panel=$('#alertPanel'),desktop=$('#desktopAlert'),sound=$('#soundAlert'),tray=$('#trayAlert'),test=$('#testAlert');
 const save=async e=>{
   const testing=e.target===test;
   const body=testing?{test:true}:{desktop:desktop.checked,sound:sound.checked};
   if(!testing&&hub.alerts.trayManaged)body.tray=tray.checked;
   desktop.disabled=tray.disabled=sound.disabled=test.disabled=true;
   try{
     if(hub.polling)await hub.polling.catch(()=>{});
     const response=await api('alerts',body);
     updateNotifications(response);
     if(panel.isConnected)$('#alertHint').textContent=testing?'Test sent to Windows on the Asterhall PC.':'Notification settings saved on the Asterhall PC.';
   }catch(err){
     if(panel.isConnected)$('#alertHint').textContent=err.message;
   }finally{
     desktop.disabled=tray.disabled=false;
     tray.checked=hub.alerts.tray!==false;
     desktop.checked=hub.alerts.desktop;sound.checked=hub.alerts.sound;
     sound.disabled=test.disabled=!desktop.checked;
   }
 };
 desktop.onchange=sound.onchange=tray.onchange=test.onclick=save;
}
