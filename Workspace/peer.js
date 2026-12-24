'use strict';
function updatePeerBadge(){
 const count=(hub.peers||[]).filter(r=>r.stage==='pending').length;
 const badge=$('#peerCount');
 badge.hidden=!count;badge.textContent=count||'';
}
function peerQueue(){
 const items=[...(hub.peers||[])].sort((a,b)=>Number(b.stage==='pending')-Number(a.stage==='pending'));
 const rows=items.map(r=>btn('thread:'+r.thread,say`Open ${r.title}`,'',
   `${avatar(r.recipient)}<span>${esc(r.title)}<small>${team[r.sender].name} → ${team[r.recipient].name} · ${esc(projectById(r.project)?.title||say('No project'))}</small></span><em class="peerPhase" data-stage="${r.stage}">${esc(r.stage)}</em>`,'peerRow')).join('');
 dialog(say('Peer requests'),say`<p>Each request has a dedicated chat under the recipient. Open a pending request to review it.</p>
 <div id="peerInbox">${rows||say`<div class="peerEmpty">No peer requests yet.</div>`}</div>
 <p>Use <code>$asterhall-peer</code> in an agent chat, or choose a reviewer before sending a task in Asterhall.</p>`)
}
function peerMarkup(p){
 if(p.peerLink)return btn('thread:'+p.peerLink,say('Open peer chat'),'message',say('Open peer chat'),'reviewBatch');
 const r=hub.peers?.find(row=>row.request===p.id);
 if(!r)return '';
 const open=r.stage==='pending',person=team[r.recipient];
 return `<div class="peerCard">
  <span>${icon('cast')} ${team[r.sender].name} → ${person.name} · ${esc(say(r.stage))}</span>
  ${open?say`<small>${r.internal?say('From an Asterhall run'):say('Local helper · sender name supplied by the client')} · ${esc(settingSummary(r.recipient))}</small>
   <small>Review in Plan mode. The provider gets the request, selected files and up to three earlier peer exchanges. This uses account quota.</small>
   <div>${btn('peerDecline:'+p.id,say('Decline request'),'',say('Decline'))}${btn('peerApprove:'+p.id,say('Approve review'),'check',say('Approve review'),'primary')}</div>`:''}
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
