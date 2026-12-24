'use strict';
function updatePeerBadge(){
 const count=(hub.peers||[]).filter(r=>r.stage==='pending').length;
 const badge=$('#peerCount');
 badge.hidden=!count;badge.textContent=count||'';
}
function peerQueue(){
 const items=[...(hub.peers||[])].sort((a,b)=>Number(b.stage==='pending')-Number(a.stage==='pending'));
 const rows=items.map(r=>btn('thread:'+r.thread,'Open '+r.title,'',
   `${avatar(r.recipient)}<span>${esc(r.title)}<small>${team[r.sender].name} → ${team[r.recipient].name} · ${esc(projectById(r.project)?.title||'No project')}</small></span><em class="peerPhase" data-stage="${r.stage}">${esc(r.stage)}</em>`,'peerRow')).join('');
 dialog('Peer requests',`<p>Each request has a dedicated chat under the recipient. Open a pending request to review it.</p>
 <div id="peerInbox">${rows||'<div class="peerEmpty">No peer requests yet.</div>'}</div>
 <p>Use <code>$asterhall-peer</code> in an agent chat, or choose a reviewer before sending a task in Asterhall.</p>`)
}
function peerPicker(agents,t){
 if(agents.length!==1)return '';
 const others=teamFor(t).filter(i=>i!==agents[0]&&hub.agents[i]?.installed);
 if(!others.length)return '';
 return `<label class="peerPicker">Allow one peer review
   <select id="peerTarget"><option value="">Ask me first</option>
   ${others.map(i=>`<option value="${i}">${team[i].name} · ${esc(settingSummary(i))}</option>`).join('')}</select>
   <small>Authorizes one read-only consultation in a separate DM. A review uses the selected agent’s quota.</small></label>`
}
function peerMarkup(p){
 if(p.peerLink)return btn('thread:'+p.peerLink,'Open peer chat','message','Open peer chat','reviewBatch');
 const r=hub.peers?.find(row=>row.request===p.id);
 if(!r)return '';
 const open=r.stage==='pending',person=team[r.recipient];
 return `<div class="peerCard">
  <span>${icon('cast')} ${team[r.sender].name} → ${person.name} · ${esc(r.stage)}</span>
  ${open?`<small>${r.internal?'From an Asterhall run':'Local helper · sender name supplied by the client'} · ${esc(settingSummary(r.recipient))}</small>
   <small>Review in Plan mode. The provider gets the request, selected files and up to three earlier peer exchanges. This uses account quota.</small>
   <div>${btn('peerDecline:'+p.id,'Decline request','','Decline')}${btn('peerApprove:'+p.id,'Approve review','check','Approve review','primary')}</div>`:''}
 </div>`
}
async function decidePeer(request,approval){
 const r=hub.peers.find(x=>x.request===request);
 if(!r||r.stage!=='pending'||current.id!==r.thread)return;
 const buttons=$$('article[data-post="'+request+'"] .peerCard button');
 buttons.forEach(b=>b.disabled=true);
 try{
   await api('peer-decision',{request,project:r.project,decision:approval?'approve':'decline',setting:agentSetting(r.recipient)});
   await refreshCatalog();
 }catch(e){notify(e.message)}
 finally{buttons.forEach(b=>b.disabled=false)}
}
