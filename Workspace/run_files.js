'use strict';
// The gallery and a single-file preview share the existing right panel.
function mountWorkFiles(panel,thread,state,{show,menuAt,close,size}){
 panel.innerHTML=say`<div class="bar"><h2>Work files</h2>
   <button type="button" class="rfRefresh" title="Refresh files" aria-label="Refresh files">${icon('restore')}</button>
   <button type="button" class="rfClose" title="Close files" aria-label="Close files">${icon('close')}</button></div>
  <div class="rfFilters">
   <select class="rfRun" aria-label="Work run"></select>
   <select class="rfAgent" aria-label="Filter by agent"></select>
   <select class="rfKind" aria-label="Filter by type">
    <option value="">All types</option><option value="image">Images</option><option value="video">Videos</option>
    <option value="audio">Audio</option><option value="text">Text &amp; code</option><option value="pdf">PDFs</option><option value="file">Other</option>
   </select>
   <input class="rfSearch" type="search" placeholder="Search filenames or folders" aria-label="Search work files">
  </div>
  <div class="rfCount" role="status">Looking for files…</div>
  <div class="rfGrid"></div>`;
 const find=key=>panel.querySelector('.rf'+key),grid=find('Grid'),run=find('Run'),agent=find('Agent'),
       kind=find('Kind'),search=find('Search'),count=find('Count'),refresh=find('Refresh');
 let closed=false,timer,revision=0,observer,queue=[],active=0,visible=[],data,runInfo,signature='';
 const urls=new Set(),label=i=>team[i]?.name||say`Agent ${i}`;
 const ref=f=>({thread,agent:f.agent,asset:f.asset,run:data.run});
 const states={live:say('Working copy'),project:say('Project'),merged:say('Merged'),saved:say('Saved copy')};
 const clean=()=>{
  observer?.disconnect();queue=[];
  for(const url of urls)URL.revokeObjectURL(url);
  urls.clear();
 };
 async function thumbnail(el){
  const file=visible[Number(el.dataset.index)];
  try{
   const response=await fetch('/api/reference',{method:'POST',headers:{'Content-Type':'application/json','X-Asterhall-Client':'workspace'},
               body:JSON.stringify({...ref(file),action:'thumbnail'})});
   if(!response.ok)return;
   const blob=await response.blob();
   if(!el.isConnected||closed)return;
   const img=new Image();img.alt='';img.src=URL.createObjectURL(blob.slice(0,blob.size,'image/jpeg'));
   urls.add(img.src);el.querySelector('.rfTile').replaceChildren(img);
  }catch{} // Keep the icon while an image is being written.
 }
 function pump(){
  while(active<2&&queue.length){
   const el=queue.shift();if(!el.isConnected||closed)continue;
   active++;thumbnail(el).finally(()=>{active--;pump()});
  }
 }
 function render(){
  if(!data)return;
  clean();
  const q=search.value.trim().toLowerCase();
  Object.assign(state,{agent:agent.value,kind:kind.value,search:search.value});
  const files=data.files.filter(f=>(!agent.value||String(f.agent)===agent.value)&&(!kind.value||f.kind===kind.value)&&f.asset.toLowerCase().includes(q));
  const order=['image','video','audio','pdf','text','file'];
  visible=files.sort((a,b)=>order.indexOf(a.kind)-order.indexOf(b.kind));
  count.classList.toggle('live',!!runInfo?.active);
  count.textContent=say`${(runInfo?.active?say('Live · '):'')+visible.length} of ${data.files.length} files${data.limited?say(' · Partial list'):''}${runInfo&&!runInfo.parallel?say(' · By modification time'):''}`;
  grid.innerHTML=visible.map((f,i)=>{
    const n=f.asset.split('/').at(-1),glyph=({image:'layers',audio:'wave',video:'play',text:'notes',pdf:'notes'})[f.kind]||'clip';
    return `<button class="rfItem ${f.kind==='image'?'rfImage':''}" type="button" data-index="${i}" title="${esc(f.asset)}">
      <span class="rfTile">${icon(glyph)}</span><span class="rfDetails"><strong>${esc(n)}</strong>
      <span>${esc(label(f.agent))} · ${size(f.size)}</span><small>${esc(states[f.state])}</small></span></button>`;
  }).join('');
  if(!visible.length){
   const empty=document.createElement('p');
   empty.textContent=!runInfo?say('Work files will appear here after a Work run.'):data.files.length?say('No matches. Try another filter.'):
     runInfo.active?say('Waiting for the first file. This view refreshes automatically.'):say('No files found for this run.');
   grid.append(empty);
  }
  observer=new IntersectionObserver(entries=>{
   for(const entry of entries)if(entry.isIntersecting&&entry.target.isConnected){
    observer.unobserve(entry.target);queue.push(entry.target);
   }
   pump();
  },{root:grid,rootMargin:'120px'});
  grid.querySelectorAll('.rfImage').forEach(el=>observer.observe(el));
  grid.scrollTop=state.scroll||0;
 }
 function activate(e){
  const el=e.target.closest('.rfItem');if(!el)return;
  e.preventDefault();state.scroll=grid.scrollTop;
  const item=ref(visible[Number(el.dataset.index)]);
  if(e.type==='click')show(item,el);else menuAt(el,e.clientX,e.clientY,item);
 }
 grid.onclick=grid.oncontextmenu=activate;
 grid.onscroll=()=>state.scroll=grid.scrollTop;
 async function load(){
  clearTimeout(timer);
  const key=++revision;
  refresh.disabled=true;
  try{
   const result=await api('reference',{action:'list',thread,run:state.run||null});
   if(closed||key!==revision)return;
   const next=JSON.stringify(result);
   if(signature===next)return;
   signature=next;data=result;
   runInfo=data.runs.find(r=>r.id===data.run);
   run.replaceChildren(...data.runs.map(r=>new Option((r.active?say('Live · '):'')+
     new Date(r.started).toLocaleString(locale,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})+
     ' · '+r.agents.map(label).join(' + '),r.id)));
   run.disabled=!runInfo;
   if(runInfo){run.value=data.run;state.run=data.run}
   agent.replaceChildren(new Option(say('All agents'),''),...(runInfo?.agents||[]).map(i=>new Option(label(i),String(i))));
   agent.value=state.agent||'';kind.value=state.kind||'';search.value=state.search||'';
   render();
  }catch(e){
   if(!closed&&key===revision){signature='';count.textContent=e.message}
  }finally{
   if(!closed&&key===revision){
    refresh.disabled=false;
    if(runInfo?.active||!runInfo)timer=setTimeout(load,6500);
   }
  }
 }
 run.onchange=()=>{
  Object.assign(state,{run:run.value,agent:'',kind:'',search:'',scroll:0});
  signature='';clean();data=null;grid.replaceChildren();count.textContent=say('Looking for files…');load();
 };
 agent.onchange=kind.onchange=search.oninput=()=>{state.scroll=0;render()};
 refresh.onclick=()=>{signature='';load()};
 find('Close').onclick=close;
 if(short.matches)find('Close').focus({preventScroll:true});
 load();
 return ()=>{closed=true;clearTimeout(timer);clean();panel.onclick=null};
}

function workRecipient(t,reply){
 if(!reply||t.archived)return -1;
 const agent=reply.resumeAgent??(reply.issues?.length&&reply.author>=0?reply.author:-1);
 return teamFor(t).includes(agent)&&team[agent]?agent:-1;
}

function continueWork(id){
 const t=current,posts=messages(t),reply=posts.find(p=>p.id===id),i=workRecipient(t,reply);
 if(i<0||hub.posting||!hub.ready)return;
 const request=posts.find(p=>p.id===reply.quote),name=team[i].name,setting=agentSetting(i),project=t.project;
 const zh=/[\u3400-\u9fff]/.test(request?.text||'');
 const prompt=zh?'只接着完成你上次未完成的部分。先核对项目里已合并的文件，保留已完成的成果，遵守之前的审批决定，验证剩余交付物。如仍受阻，明确说明缺哪项输入。\n\n原始请求（仅供参考）\n'+request.text.slice(0,1600):say`Continue only your unfinished part of the quoted task. Check the current project for newly merged inputs, preserve completed work, and verify the remaining deliverables. Respect prior denials. If still blocked, identify the specific missing input.${request?say`\n\nOriginal request for context:\n${request.text.slice(0,1600)}`:''}`;
 dialog(say`Continue with ${esc(name)}`,say`<p>Send the quoted reply to <b>${esc(name)}</b> for one solo Work turn in <b>${esc(projectPath(t))}</b>. This agent can edit project files and may use account quota.</p>
  <div class="sendPreview">${esc(reply.text.slice(0,420))}</div>
  ${reply.heldFiles?say`<p>This run had changes held for review. Check Review changes first. Only applied files are available to this turn.</p>`:''}
  <label for="rfPrompt">Follow-up</label><textarea rows="6" id="rfPrompt" maxlength="32000">${esc(prompt)}</textarea>
  <label class="share"><input id="rfHistory" type="checkbox"> Include up to 14 recent messages</label>
  <div class="bottomButtons">${btn('dismiss',say('Cancel'),'',say('Cancel'))}<button class="primary" id="rfContinue">Send to ${esc(name)}</button></div>`);
 const submit=$('#rfContinue'),input=$('#rfPrompt');
 let prior,key;
 submit.onclick=async()=>{
  const text=input.value.trim(),history=$('#rfHistory').checked;
  if(hub.posting||!text||t!==current||!modal.open)return;
  const signature=JSON.stringify([text,history]);
  if(prior!==signature){key=crypto.randomUUID();prior=signature}
  hub.posting=true;submit.disabled=true;
  try{
   await api('send',{thread:t.id,project,id:key,mode:'work',agents:[i],settings:[setting],
                    quote:reply.id,history,text,confirmed:true});
   if(submit.isConnected)modal.close();
   if(hub.polling)await hub.polling.catch(()=>{});
   await refreshHub().catch(()=>notify(say('Saved. Reconnecting…')));
   if(current===t)$('#feed').scrollTop=$('#feed').scrollHeight;
  }catch(e){notify(e.message)}
  finally{hub.posting=false;submit.disabled=false;drawAttachments()}
 };
}
