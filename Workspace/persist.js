'use strict';
// Persistent relay: the "Keep going" slider in the briefing and the card that follows a run.
const keepStops=[
 {rounds:0,name:say('Once'),note:say('Each agent takes one turn, one after another in the project folder.')},
 {rounds:3,name:say('A few'),note:say('For a small piece of work that needs a second look.')},
 {rounds:8,name:say('Long'),note:say('For work that usually takes several drafts.')},
 {rounds:20,name:say('Until it passes'),note:say('Keeps going until every item passes or a limit is reached.')}];
const keepHours=6,keepTurns=rounds=>rounds*2+2;

function keepOptions(stop,agents,checks){
 const s=keepStops[stop],many=agents>2,least=agents===1?1:0;
 return `<div class="keep"><div class="keepHead"><label for="keepGoing">${say('Keep going')}</label><output for="keepGoing">${s.name}</output></div>
  <input type="range" id="keepGoing" min="${least}" max="3" step="1" value="${stop}" aria-valuetext="${esc(s.name)}" aria-describedby="keepNote" ${many?'disabled':''}>
  <div class="keepStops" style="--from:${least};--span:${3-least}" aria-hidden="true">${keepStops.slice(least).map((x,n)=>`<span style="--n:${n+least}" ${n+least===stop?'class="on"':''}>${x.name}</span>`).join('')}</div>
  <small id="keepNote">${many?say('Choose one or two agents to keep going.'):s.note}</small></div>
  ${stop?`<label class="field keepChecks"><span>${say('Check commands, optional')}</span><textarea id="keepChecks" rows="2" maxlength="1300" spellcheck="false" placeholder="python -m unittest">${esc(checks)}</textarea>
   <small>${say('One per line, up to 4. Asterhall runs them in the copy after every round, and a pass needs all of them to succeed. Windows asks you once about each new command. Folders such as .git, .venv and node_modules are not copied.')}</small></label>
  <p class="keepTerms">${icon('lock')}<span>${say('Start covers the whole run. The agents work in a separate copy, and any request beyond that is declined at once and listed for you. Your project only changes when you use the result.')}</span></p>`:''}`
}
const keepCost=stop=>say`Up to ${keepStops[stop].rounds} rounds or ${keepHours} hours, ${keepTurns(keepStops[stop].rounds)} turns at most. Uses your provider quota.`;
const appliedText=(files,held)=>files===1?say`1 file applied · ${held} held for review.`:say`${files} files applied · ${held} held for review.`;
const checkList=text=>text.split('\n').map(x=>x.trim()).filter(Boolean);

// --- Following a run
const liveRuns=thread=>[...hub.runs.values()].filter(r=>r.stage==='running'&&(!thread||r.thread===thread));
function syncRuns(rows){
 const touched=new Set();
 for(const row of rows||[]){
  if(JSON.stringify(hub.runs.get(row.id))===JSON.stringify(row))continue;
  hub.runs.set(row.id,row);touched.add(row.id)
 }
 return touched
}
const runTitles={passed:say('Passed by the commander'),limit:say('Limit reached'),stuck:say('No more progress'),stopped:say('Stopped'),broken:say('Could not continue'),interrupted:say('Interrupted')};
const itemIcons={pass:'check',fail:'close',open:'minus'},itemWords={pass:say('Passed'),fail:say('Not passed'),open:say('Not judged yet')};
function runItem(state,text,note,code=false){
 return `<li data-state="${state}"><i title="${esc(itemWords[state])}">${icon(itemIcons[state])}</i><div><span class="srOnly">${esc(itemWords[state])}: </span>${code?`<code>${esc(text)}</code>`:esc(text)}${note?`<small>${esc(note)}</small>`:''}</div></li>`
}
function runCard(r){
 const running=r.stage==='running',alone=r.commander===r.worker,passed=r.items.filter(x=>x.state==='pass').length;
 const clock=new Date(r.until).toLocaleTimeString(locale,{hour:'numeric',minute:'2-digit'});
 const facts=[r.round?say`Round ${r.round}/${r.rounds}`:'',say`${r.used} of ${r.cap} turns`,running?say`until ${clock} at the latest`:'',r.files?r.files===1?say('1 file in the draft'):say`${r.files} files in the draft`:''].filter(Boolean);
 const bars=Array.from({length:r.rounds},(_,n)=>{
  const row=r.log.filter(x=>x.round===n+1).at(-1),now=running&&n+1===r.round&&!row;
  return `<i ${now?'class="now"':''} style="--p:${row?.total?row.passed/row.total:0}" title="${esc(say`Round ${n+1}`)}${row?` · ${row.passed}/${row.total}`:''}"></i>`}).join('');
 const applied=r.applied,open=r.files>0&&!applied&&!running;
 const people=alone?say`${esc(person(r.worker))} works and checks itself`:say`${esc(person(r.commander))} checks · ${esc(person(r.worker))} works`;
 return `<div class="runHead"><span class="runWho">${avatar(r.commander)}${alone?'':avatar(r.worker)}</span><div><b>${running?esc(say(r.phase)):runTitles[r.stage]||say('Stopped')}</b><small>${people}</small></div>
   ${running?btn('stopRun:'+r.id,say('Stop this run'),'stop',say('Stop'),'runStop'):''}</div>
  <div class="runBars" role="img" aria-label="${esc(say`${passed} of ${r.items.length} items passed after round ${r.round}`)}">${bars}</div>
  <small class="runFacts">${facts.join(' · ')}</small>
  ${r.items.length?`<ol class="runItems">${r.items.map(x=>runItem(x.state,x.text,x.note)).join('')}</ol>`:''}
  ${r.checks.length?`<ul class="runItems">${r.checks.map(x=>runItem(x.state,x.command,x.state==='fail'?x.note.split('\n')[0]:'',true)).join('')}</ul>`:''}
  ${r.refused.length?`<details data-id="refused"><summary>${count(r.refused.length,'declined request')}</summary><ul>${r.refused.map(x=>`<li><b>${esc(person(x.agent))}</b> ${esc(say(x.tool))} · <code>${esc(x.text)}</code></li>`).join('')}</ul></details>`:''}
  ${running?'':`<div class="runFoot">${open?`<p>${r.stage==='passed'?say('The commander is satisfied. The decision is yours.'):say('The draft did not pass every item. You can still look at it or use it.')}</p>`:''}
   ${applied?`<p>${appliedText(applied.files,applied.held)}</p>`:''}
   ${open?btn('useRun:'+r.id,say('Use this result'),'check',say('Use this result'),r.stage==='passed'?'primary':'reviewBatch'):''}${r.files?btn('reviewRun:'+r.id,say('Review file changes'),'review',say('Review changes'),'reviewBatch')+btn('workFiles:'+r.id,say('Open work files'),'layers',say('Files'),'reviewBatch'):''}</div>`}`
}
const runBox=r=>`<section class="runCard" data-run="${esc(r.id)}" data-stage="${esc(r.stage)}">${runCard(r)}</section>`;
// Running cards stay below the newest message. The closing message keeps the finished one.
const runTail=t=>liveRuns(t.id).map(r=>`<article class="event runLive"><span class="me">${icon('progress')}</span><div>${runBox(r)}</div></article>`).join('');
function refreshRuns(ids){
 for(const box of $$('#history [data-run]')){
  const r=hub.runs.get(box.dataset.run);if(!r||!ids.has(r.id))continue;
  const open=[...box.querySelectorAll('details[open]')].map(x=>x.dataset.id);
  box.dataset.stage=r.stage;box.innerHTML=runCard(r);
  for(const id of open)box.querySelector(`details[data-id="${id}"]`)?.setAttribute('open','')
 }
 manor.paint()
}
// What a message shows of the run it belongs to.
function runLine(p){
 const x=p.persist;if(!x)return '';
 if(x.end){const r=hub.runs.get(x.run);return r?runBox(r):p.batch?'':btn('reviewRun:'+x.run,say('Review file changes'),'review',say('Review changes'),'reviewBatch')}
 if(x.rounds)return `<ol class="relayLine">${(x.commander===x.worker?[[x.worker,say('works, then checks in a separate session')]]:[[x.commander,say('commands and checks')],[x.worker,say('does the work')]])
   .map(([i,does])=>`<li>${avatar(i)}<b>${esc(person(i))}</b> ${does}</li>`).join('')}</ol><small class="briefLine">${say`Keeps going · up to ${x.rounds} rounds or ${x.hours} hours · ${x.cap} turns at most`}</small>${x.checks.length?`<small class="briefLine">${x.checks.map(c=>`<code>${esc(c)}</code>`).join(' ')}</small>`:''}`;
 if(!x.lines?.length)return '';
 const items=hub.runs.get(x.run)?.items||[];
 return `<ol class="runItems runVerdict">${x.lines.map(l=>l.verb?runItem(l.verb,items[l.number-1]?.text||'C'+l.number,l.text):runItem('open',l.text,'')).join('')}</ol>`
}
async function useRun(id){
 const r=hub.runs.get(id);if(!r)return notify(say('Refresh this conversation.'));
 dialog(say('Use this result'),`<section id="useRun">${say('Reading saved versions…')}</section>`);
 const box=$('#useRun');
 try{
  const data=await api('changes?batch='+id);if(!box.isConnected)return;
  const ready=data.changes.filter(c=>c.choice==null&&c.reason==='Waiting for your decision'),held=data.changes.filter(c=>c.choice==null&&!ready.includes(c));
  const rows=list=>list.map(c=>`<div class="reviewRow"><span>${esc(c.path)}${ready.includes(c)?'':`<small>${esc(say(c.reason))}</small>`}</span></div>`).join('');
  box.innerHTML=`<small>${esc(data.folder)}</small>${r.stage==='passed'?'':`<p class="warnNote">${say('This draft did not pass every item.')}</p>`}
   <p>${say('These files go into your project. Originals are kept. Files you changed in the meantime are held for review.')}</p>${rows(ready)}
   ${held.length?`<details class="book"><summary>${say('Held for review')} · ${held.length}</summary>${rows(held)}</details>`:''}
   <div role="alert" class="issue"></div><div class="bottomButtons">${btn('dismiss',say('Cancel'),'',say('Cancel'))}<button class="primary" id="confirmUse" ${ready.length?'':'disabled'}>${ready.length===1?say('Put 1 file into the project'):say`Put ${ready.length} files into the project`}</button></div>`;
  $('#confirmUse').onclick=async e=>{
   const b=e.currentTarget;b.disabled=true;
   try{
    const done=await api('persist',{run:id,do:'use',confirmed:true});
    if(box.isConnected)modal.close();
    notify(appliedText(done.files,done.held));
    if(hub.polling)await hub.polling.catch(()=>{});
    await refreshHub()
   }catch(err){if(box.isConnected){box.querySelector('.issue').textContent=err.message;b.disabled=false}else notify(err.message)}
  }
 }catch(err){if(box.isConnected)box.textContent=err.message}
}
commands.useRun=useRun;
commands.stopRun=async id=>{
 try{await api('persist',{run:id,do:'stop'});notify(say('Stopping. The last complete round is kept as a draft.'));setTimeout(()=>refreshHub().catch(()=>{}),700)}catch(err){notify(err.message)}
};
