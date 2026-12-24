/* Microphone access starts only after an explicit click. All audio is in memory. */
function createDictation({onState,onWords,notify}){
  let current=null,preparing=null;
  const headers=lang=>({'Content-Type':'application/octet-stream','X-Asterhall-Audio':'pcm16-16000','X-Asterhall-Language':lang});
  // Load the offline model while the workspace opens. No mic permission or audio here.
  function prepare(){
    if(preparing)return;
    preparing=fetch('/api/prepare',{method:'POST',headers:headers('auto'),body:new Uint8Array(0)})
      .catch(()=>{}).finally(()=>{preparing=null;if(current)publish(current)});
  }
  prepare();
  function publish(s){
    if(s===current)onState({target:s.target,phase:s.phase,seconds:Math.floor(s.samples/16000),volume:s.volume,queued:s.queue.length,message:s.error,
      loading:!!preparing,preview:s.queue.length?s.queue[0].preview:s.preview});
  }
  function release(s){
    clearTimeout(s.stopTimer);s.probe?.abort();
    if(s.device)for(const track of s.device.getTracks()){track.onended=null;track.stop()}
    if(s.node)s.node.port.onmessage=null;
    s.node?.disconnect();
    if(s.ctx&&s.ctx.state!=='closed')s.ctx.close().catch(()=>{});
    s.device=s.ctx=s.node=null;
  }
  function end(s){
    if(s!==current)return;
    current=null;s.fetcher?.abort();release(s);s.queue.length=s.parts.length=0;
    onState(null);
  }
  function snapshot(s){
    const pcm=new Int16Array(s.length);
    let n=0;
    for(const buf of s.parts)for(const f of buf)pcm[n++]=Math.round(Math.max(-1,Math.min(1,f))*32767);
    return pcm;
  }
  // Re-decode the current phrase, replacing the previous guess. Never queue stale
  // snapshots or feed provisional text into the editor, storage or final decoder.
  async function preview(s){
    if(s.phase!=='recording'||s.probe||s.queue.length||!s.hasVoice||s.quiet>6400||
       s.length<12288||s.length-s.lastProbe<8192)return;
    const controller=s.probe=new AbortController(),phrase=s.parts;
    s.lastProbe=s.length;
    const timeout=setTimeout(()=>controller.abort(),12000);
    try{
      const response=await fetch('/api/preview',{
        method:'POST',headers:headers(s.lang),signal:controller.signal,body:snapshot(s)
      });
      if(!response.ok)return;
      const data=await response.json();
      if(current!==s||s.parts!==phrase||s.phase!=='recording'||controller.signal.aborted)return;
      if(typeof data.text==='string'&&data.text.trim()){
        s.preview=data.text.trim();publish(s);
      }
    }catch{
      // A missed preview never interrupts recording. The original audio is retained.
    }finally{
      clearTimeout(timeout);
      if(s.probe===controller)s.probe=null;
    }
  }
  function flush(s){
    s.probe?.abort();
    if(s.length&&s.hasVoice)s.queue.push({pcm:snapshot(s),preview:s.preview});
    s.parts=[];s.length=0;s.quiet=0;s.hasVoice=false;s.preview='';s.lastProbe=0;
  }
  async function localRequest(options){
    // A decode is stateless. A failed transport may be retried before applying text.
    try{return await fetch('/api/dictate',options)}
    catch(err){
      if(options.signal.aborted)throw err;
      await new Promise(r=>setTimeout(r,700));
      return await fetch('/api/dictate',options)
    }
  }
  async function pump(s){
    if(s!==current||s.sending||s.phase==='error')return;
    s.sending=true;
    try {
      while(s.queue.length&&s===current){
        s.fetcher=new AbortController();
        const timeout=setTimeout(()=>s.fetcher.abort(),90000);
        let data;
        try {
          const response=await localRequest({
            method:'POST',signal:s.fetcher.signal,body:s.queue[0].pcm,headers:headers(s.lang)
          });
          data=await response.json();
          if(!response.ok||typeof data.text!=='string')throw new Error(data.error||'service');
        }finally{clearTimeout(timeout)}
        if(current!==s)return;
        const phrase=data.text.trim();
        if(phrase){onWords(s.target,phrase);s.any=true}
        s.queue.shift();publish(s);
      }
    }catch(err){
      if(s!==current)return;
      s.phase='error';s.volume=0;release(s);flush(s);
      s.error=err.message==='model'?say('Whisper small is unavailable on this PC.'):say('Local transcription failed. Unsent audio is still in this tab.');
      publish(s);
    }finally{s.sending=false}
    if(s===current&&s.phase==='transcribing'&&!s.queue.length){
      end(s);
      const done=s.target==='personalNote'?say('Transcript added to your draft note.'):say('Transcript added. Review before sending.');
      notify(s.any?done:say('No speech detected. Try speaking closer to the mic.'));
    }
  }
  function input(s,buf){
    if(s!==current||s.phase==='error')return;
    if(buf===null){finishCapture(s);return}
    let power=0;
    for(const f of buf)power+=f*f;
    const rms=Math.sqrt(power/buf.length);
    s.volume=Math.min(1,Math.sqrt(rms)*3.2);
    if(rms>=.003){s.quiet=0;s.hasVoice=true}else s.quiet+=buf.length;
    s.parts.push(buf);s.samples+=buf.length;s.length+=buf.length;
    const pause=s.quiet>(s.length>16000*10?6400:13440);
    if((pause&&s.length>=28000&&s.hasVoice)||s.length>=16000*25){flush(s);pump(s)}
    else if(s.hasVoice)preview(s);
    if(!s.hasVoice&&s.length>16000){s.parts=s.parts.slice(-5);s.length=s.parts.reduce((n,p)=>n+p.length,0)}
    publish(s);
    if(s.phase==='recording'&&(s.samples>=16000*600||s.queue.length>=5)){
      notify(say('Recording stopped. Finishing this thought.'));stop();
    }
  }
  function finishCapture(s){
    if(current!==s||s.phase==='error')return;
    release(s);s.volume=0;flush(s);s.phase='transcribing';publish(s);pump(s);
  }
  function stop(){
    const s=current;
    if(!s)return;
    if(s.phase==='starting'){end(s);return}
    if(s.phase!=='recording')return;
    s.phase='stopping';publish(s);
    s.stopTimer=setTimeout(()=>finishCapture(s),400);
    s.node.port.postMessage('flush');
  }
  async function start(target,lang){
    if(current){if(current.target===target)stop();else notify(say('Finish the other recording first.'));return}
    if(!navigator.mediaDevices?.getUserMedia||!window.AudioWorkletNode||!window.AudioContext){
      notify(say('Use the Asterhall launcher in a current Chrome or Edge browser.'));return;
    }
    prepare();
    const s={target,lang,preview:'',lastProbe:0,parts:[],samples:0,length:0,queue:[],quiet:0,phase:'starting',volume:0};
    current=s;publish(s);
    try{
      const ctx=s.ctx=new AudioContext({sampleRate:16000});
      await ctx.resume();
      if(s!==current)return;
      if(ctx.sampleRate!==16000)throw Error('rate');
      await ctx.audioWorklet.addModule('/capture.js');
      if(s!==current)return;
      const device=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
      if(current!==s){device.getTracks().forEach(t=>t.stop());return}
      s.device=device;
      const node=s.node=new AudioWorkletNode(ctx,'asterhall-capture');
      node.port.onmessage=e=>input(s,e.data);
      ctx.createMediaStreamSource(device).connect(node).connect(ctx.destination);
      s.phase='recording';publish(s);
      device.getAudioTracks()[0].onended=()=>stop();
    }catch(err){
      if(current!==s)return;
      end(s);
      notify(({NotAllowedError:say('Microphone access was denied. Allow this site to use the mic and try again.'),NotFoundError:say('No microphone found. Connect a microphone and retry.'),NotReadableError:say('The microphone is busy. Close the other recorder and retry.')})[err.name]||say('Could not start the microphone. Check the input device and browser.'));
    }
  }
  function retry(){
    if(current?.phase!=='error')return;
    current.phase='transcribing';current.error='';publish(current);pump(current);
  }
  function discard(){if(current)end(current)}
  window.addEventListener('pagehide',discard);
  return {start,stop,retry,discard,active:()=>current!==null};
}
