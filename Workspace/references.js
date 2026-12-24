'use strict';
// Parse only escaped display text and local targets. Filenames never become executable markup.
const refExt='md|markdown|txt|rst|csv|tsv|log|jsonl?|ya?ml|toml|ini|xml|pdf|docx?|xlsx?|pptx?|rtf|html?|svg|css|scss|[mc]?js|ts|jsx|tsx|vue|py|sql|java|cs|c|cpp|h|hpp|go|rs|kt|swift|lua|sh|ps1|bat|cmd|gd|glsl|wgsl|png|jpe?g|gif|webp|avif|bmp|wav|mp3|ogg|m4a|mp4|webm|mov|zip|7z|blend|glb|fbx|bundle';
const refSuffix='(?:#L\\d+(?:C\\d+)?(?:-L?\\d+)?|:\\d+(?::\\d+)?)?';
const fileEnding=new RegExp('\\.(?:'+refExt+')'+refSuffix+'$','i');
const bareRef=new RegExp('https?://[^\\s<>`]+|(?:^|(?<=[\\s\\u3000(（［「【\\[\\x22\\x27:：，。•]))((?:file:///)?(?:[a-z]:[/\\\\]|\\./)?(?:[\\p{L}\\p{N}_.@-]+[/\\\\])*[\\p{L}\\p{N}_@-][\\p{L}\\p{N}_.@-]*\\.(?:'+refExt+')'+refSuffix+')(?=$|[\\s!?,.;:~（【*`\\]）)。，、；：「」】\\x22\\x27])','giu');
function refButton(target,label,summary){
 const hint=say`${esc(target)} · Click to preview, right-click for file actions`;
 if(summary)return esc(label);
 return `<button type="button" class="refLink" data-ref="${esc(target)}" title="${hint}" aria-haspopup="true">${icon('notes')}${esc(label)}</button>`;
}
function refPlain(text,summary){
 let out='',last=0;
 for(const m of text.matchAll(bareRef)){
  if(!m[1])continue;
  out+=esc(text.slice(last,m.index))+refButton(m[1],m[1],summary);
  last=m.index+m[0].length;
 }
 return out+esc(text.slice(last));
}
// summary: true drops every link, 'web' keeps web links for text without a source message.
function postBody(text,summary=false,bold=true){
 let out='',last=0;
 const tokens=/\*\*([^*\n]+)\*\*|`([^`\n]+)`|!?\[([^\]\n]{1,500})\]\(((?:[^()\n]|\([^()\n]*\))+)\)/g;
 for(const m of text.matchAll(tokens)){
  out+=refPlain(text.slice(last,m.index),summary);
  if(m[1])out+='<strong>'+(bold?postBody(m[1],summary,false):esc(m[1]))+'</strong>';
  else if(m[2]){
   const path=m[2].trim(),local=(fileEnding.test(path)||/^[\p{L}\p{N}_ .@-]+(?:[/\\][\p{L}\p{N}_ .@-]+)*[/\\]$/u.test(path))&&!/^https?:/i.test(path)&&!/[?*<>"|]/.test(path)&&(!/\s/.test(path)||/[/\\]/.test(path)||!/^(\w+ )(run|install|test|build|[.-])/i.test(path));
   out+=local?refButton(path,path,summary):'<code>'+esc(m[2])+'</code>';
  }else{
   const raw=m[4].trim().replace(/^<(.+)>$/,'$1');
   if(/^https?:\/\//i.test(raw))out+=summary===true?esc(m[3]):`<a href="${esc(raw)}" target="_blank" rel="noopener noreferrer" class="webRef">${esc(m[3])} ↗</a>`;
   else if((fileEnding.test(raw)&&!/[a-z]+:(?![/\\]|\d+$)/i.test(raw)||/^(?:file:\/\/\/|\/?[A-Za-z]:[/\\])/i.test(raw)||!/^([a-z][a-z0-9+.-]*:|[/\\]{2}|#)/i.test(raw))&&raw.length<=2048)
    out+=refButton(raw,m[3].replace(/^`|`$/g,''),summary);
   else out+=esc(m[0]);
  }
  last=m.index+m[0].length;
 }
 return out+refPlain(text.slice(last),summary);
}

// Fenced code stands apart from the text around it. An unclosed fence runs to the end of the message.
function fences(text){
 const parts=[];let words=[],code=null;
 const flush=()=>{const s=words.join('\n').replace(/^(?:[ \t]*\n)+|\s+$/g,'');if(s.trim())parts.push({text:s});words=[]};
 for(const line of text.split(/\r?\n/)){
  const mark=/^([ \t]*)(`{3,}|~{3,})(.*)$/.exec(line);
  if(code){
   if(mark&&mark[2][0]===code.mark[0]&&mark[2].length>=code.mark.length&&!mark[3].trim()){parts.push(code);code=null}
   else code.lines.push(line.startsWith(code.indent)?line.slice(code.indent.length):line.trimStart());
  }else if(mark&&!(mark[2][0]==='`'&&mark[3].includes('`'))){
   flush();code={mark:mark[2],indent:mark[1],lang:/^[\w+#.-]{1,24}/.exec(mark[3].trim())?.[0]||'',lines:[]};
  }else words.push(line);
 }
 flush();if(code)parts.push(code);
 return parts
}
function postBlocks(text){
 const parts=fences(text);
 if(!parts.some(p=>p.lines))return `<p>${postBody(text)}</p>`;
 return parts.map(p=>p.lines?`<div class="codeBlock">${p.lang?`<span>${esc(p.lang)}</span>`:''}<pre><code>${esc(p.lines.join('\n'))}</code></pre></div>`:`<p>${postBody(p.text)}</p>`).join('')
}
// The collapsed line of a long message shows its words, not its code.
const postLead=text=>fences(text).filter(p=>p.text).map(p=>p.text).join(' ').trim()||say('Code');

const filePreview=(()=>{
 const panel=document.getElementById('fileView'),menu=document.getElementById('fileMenu');
 let disposeFiles=null;
 let selected=null,source=null,url='',menuOwner=null;
 const size=n=>n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':(n/1048576).toFixed(1)+' MB';
 const control=(id,glyph,label,compact=false)=>`<button type="button" data-file-action="${id}" title="${label}" aria-label="${label}">${icon(glyph)}${compact?'':esc(label)}</button>`;
 const origin=el=>{
  const box=el.closest('[data-source],article[data-post]');
  if(!box.dataset.source)return {thread:current.id,post:box.dataset.post};
  const [thread,post]=box.dataset.source.split(':');return {thread,post}
 };
 const filePost=el=>({...origin(el),...(el.dataset.attachment?{attachment:el.dataset.attachment}:{ref:el.dataset.ref})});
 const request=(ref,action)=>api('reference',{...ref,action});
 function clear(){
  if(menu.matches(':popover-open'))menu.hidePopover();
  menuOwner=null;
  disposeFiles?.();disposeFiles=null;panel.onclick=null;
  if(!selected)return;
  selected=null;
  const media=panel.querySelector('video,audio');
  if(media){media.pause();media.removeAttribute('src');media.load()}
  panel.replaceChildren();
  if(url)URL.revokeObjectURL(url);
  url='';
  layout.classList.remove('fileWide');
  side=noteOpen?'note':short.matches||hiddenSquad?'none':'squad';
 }
 function close(){
  clear();panels();
  if(source?.isConnected)source.focus({preventScroll:true});
  source=null;
 }
 function actions(ref,info,menuMode){
  let html=menuMode?control('preview','sidebar',say('Preview on right')):'';
  if(info?.canOpen)html+=control('open','go',info.kind==='folder'?say('Open folder'):/\.html?$/i.test(info.name)?say('Open in browser'):say('Open in default app'));
  if(info?.path)html+=control('reveal','folder',say('Show in Explorer'));
  if(info?.saved&&/^(image|audio|video)\/|^application\/pdf$/.test(info.kind))html+=control('download','save',say('Save a copy'));
  if(ref.attachment)html+=say`<a href="/api/file/${encodeURIComponent(ref.attachment)}" download>${icon('save')}Download</a>`;
  if(info?.path||ref.ref)html+=control('copy','copy',info?.path?say('Copy path'):say('Copy reference'));
  return html;
 }
 async function perform(action,ref,info,el){
  if(menu.matches(':popover-open'))menu.hidePopover();
  if(action==='preview')return show(ref,el);
  if(action==='close')return close();
  if(action==='wide'){
   const expanded=layout.classList.toggle('fileWide');
   panel.querySelector('[data-file-action=wide]').outerHTML=control('wide',expanded?'restore':'expand',expanded?say('Restore width'):say('Expand preview'),true);
   return;
  }
  try{
   if(action==='download'){
    const {stream}=await request(ref,'download');
    const a=document.createElement('a');a.href=stream;a.download=info.name;a.click();
   }else if(action==='copy'){
    await navigator.clipboard.writeText(info?.path||ref.ref);
    notify(info?.path?say('File path copied.'):say('Reference copied.'));
   }else if(action==='reveal'||action==='open')await request(ref,action);
  }catch(err){notify(err.message)}
 }
 function wire(host,ref,info,el){
  host.onclick=e=>{
   const b=e.target.closest('[data-file-action]');
   if(b)perform(b.dataset.fileAction,ref,info,el);
  };
 }
 function menuAt(el,x,y,ref=filePost(el)){
  const bounds=el.getBoundingClientRect(),owner={};
  menuOwner=owner;
  function render(info){
   if(menuOwner!==owner)return;
   menu.innerHTML=`<div title="${esc(info?.path||ref.ref||say('Attachment'))}">${esc(info?.name||ref.ref||say('Attachment'))}</div>`+actions(ref,info,true);
   wire(menu,ref,info,el);
   if(!menu.matches(':popover-open'))menu.showPopover();
   menu.style.left=Math.max(8,Math.min(x||bounds.left,innerWidth-menu.offsetWidth-9))+'px';
   menu.style.top=Math.max(8,Math.min(y||bounds.bottom,innerHeight-menu.offsetHeight-9))+'px';
   if(!x&&!y)menu.querySelector('button').focus();
  }
  render(null);
  request(ref,'inspect').then(info=>{if(menu.matches(':popover-open'))render(info)}).catch(()=>{});
 }
 function textView(view,text,info){
  const doc=document.createElement('div');
  doc.className='fileText';
  const lines=text.split(/\r?\n/);
  const md=/\.(md|markdown)$/i.test(info.name)&&!info.line;
  if(md)doc.classList.add('fileMarkdown');
  let target;
  for(let i=0;i<Math.min(lines.length,6000);i++){
   const row=document.createElement('div'),line=lines[i];
   if(md){
    const heading=/^(#{1,5}) (.*)$/.exec(line);
    if(heading)row.className=heading[1].length<3?'mdTitle':'mdSub';
    const content=heading?heading[2]:line;
    row.innerHTML=esc(content).replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>').replace(/`([^`]+)`/g,'<code>$1</code>');
   }else{
    row.dataset.line=i+1;
    row.textContent=line;
    if(i+1===info.line){target=row;row.className='citedLine'}
   }
   doc.append(row);
  }
  view.replaceChildren(doc);
  if(info.limited||lines.length>6000||info.line&&!target){
   const note=document.createElement('div');note.className='refNotice';
   note.textContent=info.line&&!target?say('The cited line is outside this preview.'):say('Preview truncated. Open the original for the full file.');
   view.prepend(note);
  }
  if(target)requestAnimationFrame(()=>{view.scrollTop=target.offsetTop-view.clientHeight*.32});
 }
 function files(run='',state={run}){
  const opener=selected?source:document.activeElement;
  clear();drawer=false;source=opener;selected={gallery:state};panels();
  disposeFiles=mountWorkFiles(panel,current.id,state,{show,menuAt,close,size});
 }
 async function show(ref,el){
  const back=selected?.gallery;
  clear();if(!back)source=el;selected=ref;drawer=false;
  panel.innerHTML=say`<div class="bar"><h2>File preview</h2>${control('wide','expand',say('Expand preview'),true)}${control('close','close',say('Close preview'),true)}</div>
   <div class="refInfo"><strong>Opening…</strong><small></small></div><div class="refTools"></div>
   <div class="refContent" role="region" aria-label="File contents" tabindex="0" aria-busy="true"></div>`;
  panels();wire(panel,ref,null,el);
  if(back){
   const bar=panel.querySelector('.bar');
   bar.insertAdjacentHTML('afterbegin',control('back','back',say('Back to files'),true));
   bar.firstElementChild.onclick=e=>{e.stopPropagation();files(back.run,back)};
  }
  const title=panel.querySelector('.refInfo strong'),details=panel.querySelector('.refInfo small'),tools=panel.querySelector('.refTools'),view=panel.querySelector('.refContent');
  if(short.matches)panel.querySelector('[data-file-action=close]').focus({preventScroll:true});
  let info;
  try{
   info=await request(ref,'inspect');
   if(selected!==ref)return;
   title.textContent=info.name;title.title=info.path||info.name;
   details.textContent=[info.kind==='folder'?say('Folder'):size(info.size),info.line?say`Line ${info.line}`:'',info.path||(info.saved?say('Saved version'):say('Chat attachment'))].filter(Boolean).join(' · ');
   details.title=info.path||info.name;
   tools.innerHTML=actions(ref,info,false);wire(panel,ref,info,el);
   if(info.kind==='folder'){view.textContent=say('Open this folder in Explorer to browse its contents.');return}
   if(info.kind.startsWith('audio/')||info.kind.startsWith('video/')){
    const {stream}=await request(ref,'stream');
    if(selected!==ref)return;
    const media=document.createElement(info.kind.split('/')[0]);
    media.title=info.name;media.controls=true;media.preload='metadata';
    media.onerror=()=>view.textContent=say('This format could not be previewed. Use the file actions above.');
    media.src=stream;view.replaceChildren(media);return;
   }
   if(info.kind==='other'||info.limited&&info.kind!=='text'){
    view.textContent=info.kind==='other'?say('No preview for this file type.'):say('Media larger than 32 MB needs to open outside Asterhall.');
    return;
   }
   if(info.kind==='text'){
    const content=await request(ref,'content');
    if(selected===ref)textView(view,content.text,info);
   }else{
    const response=await fetch('/api/reference',{method:'POST',headers:{'Content-Type':'application/json','X-Asterhall-Client':'workspace'},body:JSON.stringify({...ref,action:'content'})});
    if(!response.ok)throw Error((await response.json()).error||say('Preview unavailable.'));
    const blob=await response.blob();
    if(selected!==ref)return;
    const node=document.createElement(info.kind==='application/pdf'?'iframe':'img');
    node.title=info.name;
    if(node.tagName==='IMG')node.alt=info.name;
    node.onerror=()=>view.textContent=say('Preview unavailable. Use the file actions above.');
    url=URL.createObjectURL(blob.slice(0,blob.size,info.kind));
    node.src=url+(node.tagName==='IFRAME'?'#toolbar=1&view=FitH':'');
    view.replaceChildren(node);
   }
  }catch(err){
   if(selected!==ref)return;
   if(!info){title.textContent=ref.ref||ref.asset||say('Attachment');tools.innerHTML=actions(ref,null,false)}
   view.textContent=err.message;
  }finally{view.setAttribute('aria-busy','false')}
 }
 const fileTarget=e=>e.target.closest('#history article [data-ref],#history article [data-attachment],[data-source] [data-ref]');
 document.addEventListener('click',e=>{
  const el=fileTarget(e);
  if(!el||e.button!==0)return;
  e.preventDefault();show(filePost(el),el);
 });
 document.addEventListener('contextmenu',e=>{
  const el=fileTarget(e);if(!el)return;
  e.preventDefault();menuAt(el,e.clientX,e.clientY);
 });
 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&menu.matches(':popover-open')){
   e.preventDefault();e.stopImmediatePropagation();menu.hidePopover();return;
  }
  if(e.key==='ContextMenu'||e.shiftKey&&e.key==='F10'){
   const el=fileTarget(e);
   if(el){e.preventDefault();menuAt(el,0,0)}
  }
 },true);
 return {clear,close,files,get active(){return !!selected}};
})();
