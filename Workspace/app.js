'use strict';
const $=s=>document.querySelector(s),$$=s=>Array.from(document.querySelectorAll(s));
const modal=$('#modal'),layout=$('#layout'),thought=$('#thought'),message=$('#message');
const btn=(action,title,glyph='',text='',cl='')=>`<button class="${cl}" data-action="${action}" title="${esc(title)}" aria-label="${esc(title)}">${glyph?icon(glyph):''}${text}</button>`;
for(const el of $$('[data-icon]')){
 el.innerHTML=icon(el.dataset.icon);if(el.title)el.setAttribute('aria-label',el.title)
}
function now(){return Date.now()}
const storePrefix='asterhall.workspace.'+document.documentElement.dataset.storage+'.';
let memory={},timer;
const unsaved=new Set();
function read(k,def=''){
 if(unsaved.has(k))return memory[k];
 try{return localStorage.getItem(storePrefix+k)??memory[k]??def}catch{return memory[k]??def}
}
function write(k,s){
 memory[k]=s;
 try{localStorage.setItem(storePrefix+k,s);unsaved.delete(k);return true}
 catch{unsaved.add(k);notify(say('Browser storage is unavailable. Export your note before closing.'));return false}
}
function readMany(k){try{const arr=JSON.parse(read(k,'[]'));return Array.isArray(arr)?arr:[]}catch{return []}}
function notify(text){
 $('#toast').textContent=text;$('#toast').classList.add('visible');clearTimeout(timer);timer=setTimeout(()=>$('#toast').classList.remove('visible'),4300)
}
const builtins=[];
const dms=[];
const defaultChat=()=>find('general')||hub.rooms.find(t=>!t.archived)||builtins[0];
const custom=readMany('threads').filter(t=>/^t[\da-z]+$/.test(t?.id)&&typeof t.title==='string');
const all=()=>[...(hub.rooms.length?hub.rooms:dms),...custom,...builtins];
const find=id=>all().find(t=>t.id===id);
const messages=(t,notes=false)=>t.connected?[...(t.id.startsWith('dm')?readMany('posts.'+t.id):[]),...shownFeed(t.id,notes)]:readMany('posts.'+t.id);
const short=matchMedia('(max-width: 1120px)'),narrow=matchMedia('(max-width: 760px)');
let current=find(read('last'))||builtins[0]||{id:'general'},isHome=true,side='squad',hiddenSquad=false,homeSquad=false,activeVoice=null,noteOpen=false,drawer=false,chooseScene;
const nameOf=p=>p.author===-2?'Asterhall':p.author<0?hub.owner:team[p.author]?.name||say('Unknown agent');

// Drafts and notes are already in browser storage, so a reload keeps them.
async function changeLanguage(e){
 const box=e.currentTarget,before=document.documentElement.dataset.language;
 if(activeVoice){box.value=before;return notify(say('Finish or discard your dictation first.'))}
 box.disabled=true;
 try{await api('language',{language:box.value});location.reload()}
 catch(err){box.value=before;box.disabled=false;notify(err.message)}
}
const today=()=>new Date().toLocaleTimeString(locale||'en-US',{hour:'numeric',minute:'2-digit'});
const voice=createDictation({onState:voiceDisplay,onWords:addPhrase,notify});
// The original sticky key stays separate from personal notes and thread drafts.
const noteEditors={note:thought,personalNote:$('#draftNote')};
const noteNames={note:say('Sticky note'),personalNote:say('Draft note')};
let noteKey='note';
for(const [key,editor] of Object.entries(noteEditors)){
 editor.value=read(key);
 editor.oninput=()=>{write(key,editor.value);noteStats()};
 for(const ev of ['select','keyup','pointerup','selectionchange'])editor.addEventListener(ev,noteStats);
}
$('#lang').value=read('lang','auto');
manor.restore(+read('sky',0)||0);
function navList(){navProjects()}
function drawCards(){
 $('#squad').innerHTML=say`<div class="bar"><h2>Squad <span>${String(squadSlots().length).padStart(2,'0')}</span></h2>${btn('team',say('Close squad'),'close')}</div><div class="privacy">${hub.ready?(hub.jobs.length?say`${hub.jobs.length} active · Asterhall`:say('No active runs · Asterhall')):say('Reconnecting…')}</div>
 <div class="cards">${squadSlots().map(i=>[team[i],i]).map(([p,i])=>`<button data-action="profile:${i}" class="resident" style="--t:${p.tint}"><div class="cardSky"><i></i>${avatar(i,true,p.working?'work':p.sprite==='sun'?'read':'idle')}</div><strong>${p.name}</strong><small title="${esc(settingSummary(i))}">${esc(p.engine)}${modelName(i)?`<br>${esc(modelName(i))}`:''}</small><span>${dot(i)}${p.state}</span>${gauge(manor.sessionOf(i),true)}</button>`).join('')}</div>
 <div class="squadFoot">${btn('squadRoom',say('Add, duplicate, change or remove agents'),'cast',say('Manage squad'))}${btn('addAgent',say('Add an agent'),'plus',say('Add an agent'))}${team.some(b=>b.removed)?btn('removedAgents',say('See removed agents'),'folder',say`Removed · ${team.filter(b=>b.removed).length}`):''}</div>
 <div class="resume">${isHome?say`<div>Continue conversation</div>${btn('chat',current.title,'message',`<span>${esc(current.title)}</span>${icon('arrow')}`)}`:say`<div>Workspace</div>${btn('home',say('Return to the hall'),'house',say`<span>Back to the hall</span>${icon('arrow')}`)}`}</div>`;
}
function chooseView(id,focusMsg=''){
 filePreview.clear();
 if(drawer)closeNav();
 if(modal.open)modal.close();
 if(activeVoice?.target.startsWith('chat')&&id!==current.id){
   voice.stop();notify(say('Finishing dictation in the original draft.'));
 }
 projectPage=null;$('#projectView').hidden=true;
 const next=find(id);isHome=!next;
 if(next){const switched=next!==current||isHome||hub.thread!==next.id;current=next;write('last',current.id);if(switched){hub.thread=next.id;startThread()}}
 history.replaceState(null,'',isHome?'#home':'#chat/'+current.id);
 if(short.matches){side=noteOpen?'note':'none';drawer=false}
 document.title='Asterhall · '+(isHome?say('Hall'):current.title);
 $('#heading').innerHTML=`${icon(isHome?'house':current.member!=null?'message':'hash')}<b>${isHome?say('Hall'):esc(current.title)}</b><span class="local">${isHome||!current.connected?say('Local'):current.archived?say('Archived'):'Asterhall'}</span>`;
 updateProjectBadge();
 $('#room').hidden=isHome;$('#home').hidden=!isHome;
 $('#workFiles').hidden=$('#roomInfo').hidden=isHome||!current.connected;
 if(isHome)manor.render();
 else{
   message.value=read('draft.'+current.id);message.placeholder=say`Message ${current.member!=null?current.title:say('the team')}…`;
   drawFeed(focusMsg);drawRouting();resizeInput();
 }
 if(activeVoice)voiceDisplay(activeVoice,true);
 drawAttachments();drawCards();navList();panels();manor.paint();
 if(focusMsg)requestAnimationFrame(()=>reveal(focusMsg));
}
function drawFeed(focus=''){
 if(current.connected){
   $('#history').innerHTML=historyMarkup(current,focus);
   manor.paint();$('#feed').scrollTop=$('#feed').scrollHeight;return
 }
 let posts=messages(current),samples=current.sample||[];
 const intro=current.member!=null?say`Your private thread with ${current.title}. Messages stay in this browser.`:samples.length?say('A shared home for the team. Where should everyone work and unwind?'):say('A local conversation. You can collect ideas and test message drafts here.');
 const markup=(p,items)=>{
  const i=p.author,q=items.find(m=>m.id===p.quote);
  return `<article data-post="${esc(p.id)}">${i>=0?avatar(i):say`<span class="me">You</span>`}<div><div class="by"><strong>${esc(nameOf(p))}</strong>${i>=0?`<small>${team[i].engine}</small>`:''}<time>${esc(p.at)}</time></div>
  ${q?say`<button class="quoted" data-action="quote:${esc(q.id)}"><b>${icon('back')}${esc(nameOf(q))} · Round 1</b><span>${esc(q.text)}</span></button>`:''}
  <p>${esc(p.text)}</p></div></article>`;
 };
 $('#history').innerHTML=`<section class="brief"><div class="eyebrow">${samples.length?say('Planning · Sample thread'):current.member!=null?say('Direct message'):say('Conversation')}</div><h1>${esc(current.title)}</h1><p>${esc(intro)}</p></section>
 ${samples.map(p=>markup(p,samples)).join('')}${posts.length&&samples.length?say`<div class="divider">Local messages</div>`:''}${posts.map(p=>markup(p,posts)).join('')}`;
 manor.paint();
 $('#feed').scrollTop=posts.length?$('#feed').scrollHeight:0;
}
function reveal(id){
 if(current.connected&&!$$('article').some(n=>n.dataset.post===id))drawFeed(id);
 const el=$$('article').find(n=>n.dataset.post===id);if(!el)return;
 el.scrollIntoView({block:'center',behavior:paused?'instant':'smooth'});el.classList.add('found');setTimeout(()=>el.classList.remove('found'),2300)
}
function resizeInput(){message.style.height='auto';message.style.height=Math.min(154,Math.max(52,message.scrollHeight))+'px';$('#send').disabled=hub.posting||(!message.value.trim()&&!draftFiles().length)||!!activeVoice?.target.startsWith('chat')}
function updateMessage(){
 write('draft.'+current.id,message.value);resizeInput()
}
function send(){
 const text=message.value.trim();if((!text&&!draftFiles().length)||activeVoice?.target.startsWith('chat')||isHome)return;
 if(current.connected)return submitAsterhall(text);
 const list=messages(current);
 list.push({id:'p'+now().toString(36),author:-1,at:today(),text});
 if(!write('posts.'+current.id,JSON.stringify(list)))return;
 message.value='';updateMessage();drawFeed();message.focus();
}
function panels(){
 if(filePreview.active)side='file';
 else if(!short.matches)side=noteOpen?'note':(isHome?!homeSquad:hiddenSquad)?'none':'squad';
 const visible=side!=='none';
 layout.classList.toggle('hideRight',!visible);layout.classList.toggle('mobileNav',drawer);layout.classList.toggle('noteOpen',noteOpen);
 $('#fileView').hidden=side!=='file';
 layout.classList.toggle('fileOpen',side==='file');
 $('#note').hidden=side!=='note';$('#squad').hidden=side!=='squad';
 $('#right').hidden=!visible;
 $('#shade').hidden=!(drawer||short.matches&&visible);
 $('#noteToggle').classList.toggle('selected',side==='note');
 $('#noteToggle').setAttribute('aria-expanded',String(side==='note'));
 $('#teamToggle').classList.toggle('selected',side==='squad');
 $('#teamToggle').setAttribute('aria-expanded',String(side==='squad'));
 $('#nav').inert=short.matches&&!drawer;
 $('#center').inert=drawer||short.matches&&visible;
 if(drawer){$('#right').inert=true}else $('#right').inert=false;
 manor.paint();
}
function closeNav(){drawer=false;panels()}
function showNote(open=true,focus=true,key=noteKey){
 filePreview.clear();
 if(!Object.hasOwn(noteEditors,key))return;
 if((!open||key!==noteKey)&&activeVoice?.target===noteKey){
   voice.stop();
   if(activeVoice?.phase==='error'){notify(say('Retry or discard the pending recording first.'));return}
 }
 if(open&&(!noteOpen||key!==noteKey))$('#dest').value=current.archived?defaultChat().id:current.id;
 if(open&&key!==noteKey){
   noteKey=key;
   const personal=key==='personalNote';
   thought.hidden=personal;
   noteEditors.personalNote.hidden=!personal;
   $('#note').classList.toggle('personal',personal);
   $('#stickyTab').setAttribute('aria-pressed',String(!personal));
   $('#draftTab').setAttribute('aria-pressed',String(personal));
   $('#noteHint').textContent=personal?say('Just for you. Kept out of chat.'):say('For your next message. You choose what to add.');
   $('.noteFooter').hidden=personal;
   $('#note').scrollTop=0;
   voiceDisplay(activeVoice,true);
 }
 drawer=false;noteOpen=open;side=open?'note':'none';panels();
 if(open&&focus&&!narrow.matches)noteEditors[noteKey].focus({preventScroll:true});
 if(!open)$('#noteToggle').focus({preventScroll:true})
}
function toggleTeam(force=false){
 if(filePreview.active){filePreview.clear();force=true}
 if(noteOpen){showNote(false);if(noteOpen)return;force=true}
 const enable=force||side!=='squad';drawer=false;
 side=enable?'squad':'none';if(isHome)homeSquad=enable;else hiddenSquad=!enable;panels();
}
function noteStats(){
 const editor=noteEditors[noteKey],l=editor.selectionEnd-editor.selectionStart;
 $('#count').textContent=l?say`${l} selected`:say`${editor.value.length.toLocaleString()} characters`;
 $('#saved').textContent=unsaved.has(noteKey)?say('Session only'):editor.value?say('Saved locally'):say('Blank note');
 $('#insert').innerHTML=icon('arrow')+(l?say('Insert selection'):say('Add to message'));
 $('#insert').disabled=noteKey!=='note'||!thought.value.trim()||!!activeVoice;
 for(const n of ['copy','export','clear'])$('[data-action='+n+']').disabled=!editor.value||n==='clear'&&!!activeVoice;
}
function selectedText(editor){
 return (editor.selectionEnd>editor.selectionStart?editor.value.slice(editor.selectionStart,editor.selectionEnd):editor.value).trim();
}
function insert(){
 if(activeVoice||noteKey!=='note'||!noteOpen)return;
 const text=selectedText(thought),dest=$('#dest').value;
 if(!text)return;
 if(isHome||current.id!==dest)chooseView(dest);
 const before=message.value;
 message.value=before+(before&&!before.endsWith('\n')?'\n':'')+text;
 updateMessage();showNote(false);message.focus();message.selectionStart=message.selectionEnd=message.value.length;message.scrollTop=message.scrollHeight;
 notify(say('Added to the message. Your sticky note is unchanged.'));
}
function recordingMarkup(state){
 if(!state)return '';
 if(state.phase==='error')return `<div class="fail"><span>${esc(state.message)}</span>${btn('retry',say('Retry'),'',say('Retry'))}${btn('discard',say('Discard pending audio'),'',say('Discard'))}</div>`;
 return say`<div class="monitor"><i></i><span></span><div class="level"><b></b></div><time></time></div>
 <div class="liveWords" dir="auto" role="status" aria-label="Live transcript, subject to revision" aria-atomic="true" hidden></div>`
}
function voiceDisplay(s,refresh=false){
 const old=activeVoice;
 activeVoice=s;
 const inNote=s?.target===noteKey,here=s?.target==='chat:'+current.id&&!isHome;
 const ui=inNote?$('#noteVoice'):here?$('#messageVoice'):null;
 const redraw=refresh||s?.phase!==old?.phase||s?.target!==old?.target;
 if(redraw){
   for(const field of [$('#noteVoice'),$('#messageVoice')])field.innerHTML=field===ui?recordingMarkup(s):'';
   for(const target of ['note','chat']){
     const el=$('#'+target+'Mic'),mine=target==='note'?inNote:here;
     el.classList.toggle('live',mine);
     el.disabled=!!s&&(!mine||!['recording','starting'].includes(s.phase));
     el.innerHTML=mine?icon('stop')+({starting:say('Cancel'),recording:say('Stop'),stopping:say('Stopping…'),transcribing:say('Transcribing…'),error:say('Paused')})[s.phase]:icon('mic')+(target==='note'?(noteKey==='personalNote'?say('Dictate to draft'):say('Dictate a thought')):say('Dictate'));
   }
   $('#lang').disabled=!!s;$('#talking').hidden=!s;
   $('#talking').innerHTML=s?icon('wave')+(s.phase==='error'?say('Retry'):noteNames[s.target]||say('Message')):'';
   resizeInput();noteStats()
 }
 if(!ui||s.phase==='error')return;
 const words=ui.querySelector('.liveWords');
 if(redraw||s.preview!==old.preview){
   words.textContent=s.preview;
   words.hidden=!s.preview;
   words.scrollTop=words.scrollHeight;
 }
 if(redraw||s.queued!==old.queued||s.loading!==old.loading||!!s.preview!==!!old.preview){
   const recording=s.queued?say('Finishing phrase'):s.preview?say('Live transcript'):s.loading?say('Listening · loading model'):say('Listening');
   ui.querySelector('.monitor span').textContent=({starting:say('Microphone permission'),recording,stopping:say('Stopping'),transcribing:say('Finishing transcript')})[s.phase];
 }
 if(redraw||s.seconds!==old.seconds)ui.querySelector('time').textContent=Math.floor(s.seconds/60)+':'+String(s.seconds%60).padStart(2,'0');
 ui.querySelector('.level b').style.transform='scaleX('+s.volume+')';
}
function addPhrase(target,words){
 const isNote=Object.hasOwn(noteEditors,target),id=target.slice(5);
 const el=isNote?noteEditors[target]:current.id===id&&!isHome?message:null;
 const key=isNote?target:'draft.'+id;
 const before=el?el.value:read(key);
 const gap=before&&!/\s$/.test(before)&&!(/[\u3400-\u9fff]$/.test(before)&&/^[\u3400-\u9fff]/.test(words))?' ':'';
 const text=before+gap+words;
 if(el){
   const start=el.selectionStart,end=el.selectionEnd;
   el.value=text;
   if(start!==end||end<before.length)el.setSelectionRange(start,end);else el.scrollTop=el.scrollHeight
 }
 write(key,text);
 if(isNote)noteStats();else if(el)resizeInput();
}
function dialog(title,body){
 modal.className='';
 modal.innerHTML=`<div class="bar"><h2 id="modalTitle">${title}</h2>${btn('dismiss',say('Close'),'close')}</div>${body}`;
 if(!modal.open)modal.showModal();
 manor.paint()
}
function scenePicker(list,selected,cb){
 chooseScene=i=>{write('sky',String(i));cb(i)};
 dialog(say('Sky over the hall'),list.map((n,i)=>btn('scene:'+i,n,i===selected?'check':['progress','sun','sun','moon','moon'][i],n,'rowBtn')).join(''));
}
function search(){
 dialog(say('Search conversations'),say`<input type="search" id="query" autocomplete="off" placeholder="Search titles and messages" aria-label="Search titles and messages"><div id="results"></div>`);
 $('#query').focus();
 const match=()=>{
   const q=$('#query').value.toLowerCase().trim();
   let output='';
   for(const t of all()){
     const hit=q&&[...(t.sample||[]),...messages(t)].find(m=>m.text.toLowerCase().includes(q));
     if(!hit&&!t.title.toLowerCase().includes(q))continue;
     output+=btn('result:'+t.id+':'+(hit?.id||''),t.title,'message',`<span>${esc(t.title)}${hit?`<small>${esc(hit.text.slice(0,105))}</small>`:''}</span>`,'rowBtn')
   }
   $('#results').innerHTML=output||say`<p>No conversations found</p>`
 };
 $('#query').oninput=match;match()
}
function action(command){
 const [opt,what,extra,more]=command.split(':'),i=+what;
 if(Object.hasOwn(commands,opt))return commands[opt](what,extra,more);
 switch(opt){
 case 'alerts':return showNotifications();
 case 'toolReview':return reviewTool(what,extra);
 case 'retryPlan':return retryPlan(what);
 case 'peerInbox':closeNav();return peerQueue();
 case 'peerApprove':return decidePeer(what,true);
 case 'peerDecline':return decidePeer(what,false);
 case 'roomInfo':return roomInfo();
 case 'recipients':return pickTargets();
 case 'localOnly':modal.close();hub.mode='plan';hub.explicit=true;hub.selected=[];return drawRouting();
 case 'mode':
   if(!hub.selected.length)return;
   hub.mode=hub.mode==='plan'?'work':'plan';return drawRouting();
 case 'earlier':{
  const feed=$('#feed'),height=feed.scrollHeight,top=feed.scrollTop;hub.limit+=40;drawFeed();feed.scrollTop=top+feed.scrollHeight-height;return
 }
 case 'respond':
   hub.quote=feedFor(current.id).find(m=>m.id===what);drawRouting();message.focus();return;
 case 'unquote':hub.quote=null;return drawRouting();
 case 'stopJob':
   if(hub.jobs.find(j=>j.id===what)?.discussion)
     return dialog(say('Stop this discussion?'),say`<p>Stop the remaining turns in this round and all later rounds. Replies already posted stay here.</p><div class="bottomButtons">${btn('dismiss',say('Cancel'),'',say('Cancel'))}${btn('confirmStop:'+what,say('Stop discussion'),'',say('Stop discussion'),'danger')}</div>`);
   return dialog(say('Stop this Asterhall run?'),say`<p>Solo edits already saved will remain. Stopping an agent during parallel work holds team changes for review.</p><div class="bottomButtons">${btn('dismiss',say('Cancel'),'',say('Cancel'))}${btn('confirmStop:'+what,say('Stop run'),'',say('Stop run'),'danger')}</div>`);
 case 'confirmStop':modal.close();return api('stop',{id:what}).catch(err=>notify(err.message));
 case 'home':return chooseView('home');
 case 'chat':return chooseView(current.id);
 case 'thread':case 'result':if(short.matches&&side!=='none')showNote(false);return chooseView(what,extra);
 case 'squad':return toggleTeam(true);
 case 'team':return toggleTeam();
 case 'profile':return showAgent(i);
 case 'workFiles':return filePreview.files(what||'');
 case 'continueWork':return continueWork(what);
 case 'reviewGit':return reviewGitPush(what);
 case 'reviewRun':return reviewChanges(what);
 case 'diff':return compareChange(what,Number(extra));
 case 'find':if(noteOpen)showNote(false);side='none';chooseView('home');return manor.locate(i);
 case 'scene':modal.close();return chooseScene(i);
 case 'nav':
   if(short.matches){
    filePreview.clear();
    if(noteOpen){showNote(false);if(noteOpen)return}
    side='none';drawer=!drawer;panels();(drawer?$('#nav [data-action=nav]'):$('#menu')).focus()
   }else{
    layout.classList.toggle('folded');write('fold',layout.classList.contains('folded')?'1':'0')
   }return;
 case 'closePanels':if(drawer)return closeNav();if(filePreview.active)return filePreview.close();if(noteOpen)return showNote(false);side='none';panels();return;
 case 'dismiss':return modal.close();
 case 'projects':return openProject();
 case 'project':return openProject(what);
 case 'projectEdit':return editProject(what);
 case 'new':return conversationForm(activeProject()?.id);
 case 'newIn':return conversationForm(what);
 case 'newDM':return conversationForm(activeProject()?.id,i);
 case 'threadGuide':return conversationForm(current.project,current.member,current,true);
 case 'moveChat':return conversationForm(current.project,current.member,current);
 case 'search':closeNav();return search();
 case 'about':dialog(say('Local workspace'),say`<label class="languageChoice"><span>Language · 语言<small>Interface text and notifications. Messages and agent instructions stay as written.</small></span><select id="language">${[['auto',say('Automatic (Windows)')],['en','English'],['zh','中文']].map(([id,name])=>`<option value="${id}" ${id===document.documentElement.dataset.language?'selected':''}>${name}</option>`).join('')}</select></label><div class="languageChoice"><span>Theme<small>${esc(looks.title(looks.theme))}</small></span>${btn('themes',say('Choose a theme'),'palette',say('Choose a theme'))}</div><p>Asterhall uses independent workspace folders and any existing project folders you explicitly link. ${hub.stats.files} files · ${hub.stats.reviews} reviews · ${hub.stats.tasks} assignments. Message history is stored on this PC. Both notes are saved in this browser. Use Sticky note for messages and Draft note for personal thoughts.</p><p>The hall, the brief, decisions, tasks and handoffs are stored on this PC and shared by every session in a project.</p><p>Dictation runs locally with Whisper small. The live words can change as you speak. Pause or stop to add the finished text to your note or message. Audio stays in memory. The first recording can take a few seconds to process.</p><div class="keyRows"><p>Toggle notes <kbd>Alt N</kbd></p><p>Open draft note <kbd>Alt Shift N</kbd></p><p>Search <kbd>Ctrl K</kbd></p><p>New line in a message <kbd>Shift Enter</kbd></p><p>Save or review a message <kbd>Enter</kbd></p></div>`);
  $('#language').onchange=changeLanguage;return;
 case 'note':return showNote(filePreview.active||!noteOpen);
 case 'pickNote':return showNote(true,true,what);
 case 'paste':return showNote(true,true,'note');
 case 'closeNote':return showNote(false);
 case 'wide':{
   const wide=layout.classList.toggle('wide');
   const b=$('[data-action=wide]');b.innerHTML=icon(wide?'restore':'expand');b.title=wide?say('Restore width'):say('Expand note');b.setAttribute('aria-label',b.title);return;
 }
 case 'copy':{
   const msg=selectedText(noteEditors[noteKey]);
   if(navigator.clipboard)navigator.clipboard.writeText(msg).then(()=>notify(say('Copied to clipboard.')),()=>notify(say('Select the text and press Ctrl+C to copy.')));
   else notify(say('Select the text and press Ctrl+C to copy.'));return;
 }
 case 'export':{
   const a=document.createElement('a'),url=URL.createObjectURL(new Blob([noteEditors[noteKey].value],{type:'text/plain;charset=utf-8'}));
   a.href=url;a.download=(noteKey==='personalNote'?'Asterhall-draft-note-':'Asterhall-sticky-note-')+new Date().toISOString().slice(0,10)+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),3000);return;
 }
 case 'clear':{
   const label=noteNames[noteKey].toLowerCase();
   const detail=noteKey==='personalNote'?say('Your sticky note and messages will stay unchanged.'):say('Your personal draft and messages will stay unchanged.');
   return dialog(say`Clear the ${label}?`,`<p>${detail}</p><div class="bottomButtons">${btn('dismiss',say('Cancel'),'',say('Cancel'))}${btn('clearConfirmed:'+noteKey,say`Clear ${label}`,'',say('Clear note'),'danger')}</div>`);
 }
 case 'clearConfirmed':{
   modal.close();
   if(what!==noteKey||activeVoice)return;
   const editor=noteEditors[what];
   editor.value='';write(what,'');noteStats();editor.focus();return;
 }
 case 'insert':return insert();
 case 'noteMic':return voice.start(noteKey,$('#lang').value);
 case 'chatMic':return voice.start('chat:'+current.id,$('#lang').value);
 case 'retry':return voice.retry();
 case 'recording':if(!activeVoice)return;if(Object.hasOwn(noteEditors,activeVoice.target))showNote(true,true,activeVoice.target);else{showNote(false);chooseView(activeVoice.target.slice(5))}return;
 case 'discard':return dialog(say('Discard unsent audio?'),say`<p>Words already transcribed will stay in the draft.</p><div class="bottomButtons">${btn('dismiss',say('Cancel'),'',say('Cancel'))}${btn('drop',say('Discard recording'),'',say('Discard audio'),'danger')}</div>`);
 case 'drop':modal.close();voice.discard();return;
 case 'mention':return dialog(say('Insert a name'),squadSlots().map(i=>[team[i],i]).map(([p,i])=>btn('name:'+i,p.name,'',avatar(i)+esc(p.name),'rowBtn')).join(''));
 case 'name':modal.close();if(current.connected&&current.member==null&&teamFor(current).includes(i)&&!hub.selected.includes(i)){updateSelection([...hub.selected,i]);drawRouting()}message.setRangeText('@'+team[i].name+' ',message.selectionStart,message.selectionEnd,'end');updateMessage();message.focus();return;
 case 'quote':return reveal(what);
 case 'send':return send();
 }
}
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-action]');
 if(el&&!el.disabled)action(el.dataset.action);
 if(e.target===modal){const r=modal.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)modal.close()}
});
document.addEventListener('keydown',e=>{
 if(e.isComposing||modal.open)return;
 if(e.altKey&&e.code==='KeyN'){e.preventDefault();if(e.shiftKey)showNote(true,true,'personalNote');else action('note')}
 if((e.ctrlKey||e.metaKey)&&e.code==='KeyK'){e.preventDefault();search()}
 if(e.key==='Escape'&&!$('#home').classList.contains('expanded')){if(filePreview.active)filePreview.close();else if(noteOpen)showNote(false);else if(short.matches)action('closePanels')}
});
message.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey&&(!narrow.matches||e.ctrlKey||e.metaKey)){e.preventDefault();send()}});
message.oninput=updateMessage;
$('#lang').onchange=()=>write('lang',$('#lang').value);
window.addEventListener('storage',e=>{
 if(e.storageArea!==localStorage||typeof e.newValue!=='string')return;
 for(const [key,editor] of Object.entries(noteEditors)){
   if(e.key!==storePrefix+key||unsaved.has(key)||editor.value===e.newValue)continue;
   editor.value=e.newValue;
   if(key===noteKey){
     if(modal.querySelector('[data-action^="clearConfirmed:"]'))modal.close();
     noteStats();notify(say`${noteNames[key]} updated from another tab.`);
   }
 }
});
short.addEventListener('change',()=>{drawer=false;if(short.matches&&!noteOpen)side='none';panels()});
window.addEventListener('beforeunload',e=>{if(voice.active()||unsaved.size||attachmentDrafts.size){e.preventDefault();e.returnValue=''}});
function route(){
 const hash=location.hash.slice(1);
 if(hash==='projects')return openProject();
 if(hash.startsWith('project/'))return openProject(hash.slice(8));
 if(hash==='note'||hash==='draft'){chooseView(current.id);showNote(true,false,hash==='draft'?'personalNote':'note')}
 else if(hash.startsWith('chat/'))chooseView(hash.slice(5));
 else chooseView('home');
}
window.onhashchange=route;
layout.classList.toggle('folded',read('fold')==='1');
bindAttachments();noteStats();bootAsterhall();
