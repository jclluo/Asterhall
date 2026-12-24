'use strict';
const attachmentDrafts=new Map();
const draftFiles=()=>attachmentDrafts.get(current.id)||[];
const canAttach=()=>!isHome&&!projectPage&&current.connected&&!current.archived&&!hub.posting;
const fileSize=n=>n<1024?n+' B':n<1048576?Math.ceil(n/1024)+' KiB':(n/1048576).toFixed(1)+' MiB';

function addFiles(list){
 const files=Array.from(list||[]);
 if(!canAttach())return notify(say('Open a writable conversation and wait for any send to finish.'));
 if(!files.length)return notify(say('Choose files instead of folders.'));
 const prior=draftFiles();
 if(files.length+prior.length>8)return notify(say('Attach up to 8 files per message.'));
 if(files.some(f=>!f.size))return notify(say('Choose nonempty files. Folders cannot be attached.'));
 if(files.some(f=>f.name.length>160||/^[.]|[\x00-\x1f<>:"/\\|?*]|[. ]$/.test(f.name)))return notify(say('Choose files with regular names of up to 160 characters.'));
 if(files.some(f=>/credentials|passwords|secrets|auth\.json|tokens\.json|\.(pem|key|pfx|p12|kdbx)$|^id_(rsa|ed25519|ecdsa|dsa)$/i.test(f.name)))return notify(say('Keep credentials and private keys out of chat.'));
 if([...files,...prior.map(f=>f.file)].reduce((n,f)=>n+f.size,0)>64*1024*1024)return notify(say('Use up to 64 MiB of files per message.'));
 const added=files.map(file=>({file,key:crypto.randomUUID(),preview:/^image\/(png|jpeg|webp|gif|avif)$/i.test(file.type)&&file.size<10*1024*1024?URL.createObjectURL(file):''}));
 attachmentDrafts.set(current.id,[...prior,...added]);
 drawAttachments();
 $('#pickedFiles').scrollLeft=$('#pickedFiles').scrollWidth;
}
function releaseFiles(id,files){
 if(!files.length)return;
 const kept=(attachmentDrafts.get(id)||[]).filter(item=>!files.includes(item));
 for(const item of files)if(item.preview)URL.revokeObjectURL(item.preview);
 if(kept.length)attachmentDrafts.set(id,kept);else attachmentDrafts.delete(id);
}
function drawAttachments(){
 const files=draftFiles(),box=$('#pickedFiles');
 $('#attach').hidden=!current.connected||!!current.archived;
 $('#attach').disabled=hub.posting||files.length>=8;
 box.hidden=!files.length;
 box.innerHTML=files.map(({file,preview,key})=>say`<div class="fileChip" title="${esc(file.name)}">
  ${preview?`<img src="${esc(preview)}" alt="">`:icon('clip')}
  <span><b>${esc(file.name)}</b><small>${fileSize(file.size)}</small></span>
  <button type="button" data-remove="${key}" aria-label="Remove ${esc(file.name)}" ${hub.posting?'disabled':''}>${icon('close')}</button></div>`).join('');
 if(hub.posting&&files.length)box.insertAdjacentHTML('beforeend',say`<small role="status">Sending…</small>`);
 resizeInput();
}
function attachmentReview(files){
 return say`<div class="reviewFiles">${files.map(({file})=>`<span>${icon('clip')}${esc(file.name)} · ${fileSize(file.size)}</span>`).join('')}<small>These files will be shared with the selected agents.</small></div>`;
}
function bindAttachments(){
 const input=$('#chooseFiles'),room=$('#room'),drop=$('#chatDrop');
 let target,depth=0;
 $('#attach').onclick=()=>{if(canAttach()){target=current.id;input.click()}};
 input.onchange=()=>{
   const files=Array.from(input.files);input.value='';
   if(files.length&&target!==current.id)return notify(say('Conversation changed. Select the files again.'));
   if(files.length)addFiles(files);
 };
 $('#pickedFiles').onclick=e=>{
   const btn=e.target.closest('button[data-remove]');if(!btn||hub.posting)return;
   releaseFiles(current.id,draftFiles().filter(item=>item.key===btn.dataset.remove));drawAttachments();
 };
 const hasFiles=e=>Array.from(e.dataTransfer?.types||[]).includes('Files');
 const ready=e=>canAttach()&&!modal.open&&!room.closest('[inert]')&&room.contains(e.target);
 function reset(){depth=0;drop.hidden=true}
 window.addEventListener('dragenter',e=>{if(hasFiles(e)){e.preventDefault();depth++;drop.hidden=!ready(e)}});
 window.addEventListener('dragover',e=>{
   if(!hasFiles(e))return;
   e.preventDefault();const ok=ready(e);drop.hidden=!ok;e.dataTransfer.dropEffect=ok?'copy':'none';
 });
 window.addEventListener('dragleave',e=>{if(hasFiles(e)&&--depth<=0)reset()});
 window.addEventListener('dragend',reset);
 window.addEventListener('blur',reset);
 window.addEventListener('drop',e=>{
   reset();if(!hasFiles(e))return;
   e.preventDefault();
   if(!ready(e))return notify(say('Drop files over an open conversation.'));
   if(Array.from(e.dataTransfer.items||[]).some(i=>i.webkitGetAsEntry?.()?.isDirectory))return notify(say('Choose files instead of folders.'));
   addFiles(e.dataTransfer.files);
 });
 message.addEventListener('paste',e=>{
   if(!e.clipboardData?.files?.length)return;
   e.preventDefault();addFiles(e.clipboardData.files);
 });
}
async function sendWithFiles(payload,items){
 if(!items.length)return api('send',payload);
 const attachments=items.map(({file})=>({name:file.name,size:file.size}));
 const metadata=new TextEncoder().encode(JSON.stringify({...payload,attachments}));
 const response=await fetch('/api/send',{method:'POST',
  headers:{'X-Asterhall-Client':'workspace','X-Asterhall-Metadata-Bytes':String(metadata.byteLength),'Content-Type':'application/octet-stream'},
  body:new Blob([metadata,...items.map(item=>item.file)])});
 const result=await response.json();
 if(!response.ok)throw Error(result.error||say('Upload failed. Your draft is intact.'));
 return result;
}
