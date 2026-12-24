// Interface language. The server sends phrases.js first: empty for English, a dictionary otherwise.
// say('Text') translates one of Asterhall's own sentences. say`<b>Text ${value}</b>` translates the
// words of a template and leaves markup and values untouched, so names and messages stay as written.
const locale=document.documentElement.lang==='zh-CN'?'zh-CN':undefined;
// Counts take a phrase such as "{0} open tasks", since only English changes the noun.
const count=(n,one,more=one+'s')=>locale?say(n+' '+more):n+' '+(n===1?one:more);
const say=(()=>{
 const known=Object.keys(phrases).length>0,seen=new WeakMap();
 const own=key=>Object.hasOwn(phrases,key)?phrases[key]:null;
 const wide=/[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef“”]/;
 // Sentences with values, such as "{0} is busy.", most specific first.
 let patterns=null;
 const compile=()=>Object.keys(phrases).filter(k=>/\{\d\}/.test(k)&&(k.match(/[A-Za-z]/g)||[]).length>3&&!/<|^[.,]/.test(k))
  .sort((a,b)=>b.replace(/\{\d\}/g,'').length-a.replace(/\{\d\}/g,'').length)
  .map(k=>({text:phrases[k],test:RegExp('^'+k.split(/\{\d\}/).map(s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('((?:(?!\\. | · |\\n)[^])+?)')+'$')}));
 function sentence(text){
  const exact=own(text);if(exact!=null)return exact;
  patterns??=compile();
  for(const p of patterns){const m=p.test.exec(text);if(m)return p.text.replace(/\{(\d)\}/g,(_,n)=>own(m[+n+1])??m[+n+1])}
  return null
 }
 function plain(text){
  const [,before,core,after]=/^(\s*)([^]*?)(\s*)$/.exec(text);
  if(core&&(before||after)){const done=plain(core);return done===core?text:(wide.test(done[0])?'':before)+done+(wide.test(done.at(-1))?'':after)}
  const whole=sentence(text);if(whole!=null)return whole;
  for(const [cut,join] of [['\n','\n'],[' · ',' · '],[/(?<=[.?!]) (?=[A-Z0-9])/,'']]){
   const parts=text.split(cut);
   if(parts.length>1){const done=parts.map(plain);if(done.some((p,i)=>p!==parts[i]))return done.reduce((a,b)=>a+(join||(wide.test(a.at(-1))||wide.test(b[0])?'':' '))+b)}
  }
  return text
 }
 // Split a template into text runs once. Values are filled in on every call.
 function prepare(strings){
  const whole=strings.reduce((a,b,i)=>a+'\ue000'+(i-1)+'\ue001'+b);
  const run=(text,edge)=>{
   const values=[],key=text.replace(/\ue000\d+\ue001/g,m=>`{${values.push(m)-1}}`).replace(/\s+/g,' ').trim();
   const found=key&&own(key);
   if(found==null||found==='')return text;
   const out=found.replace(/\{(\d+)\}/g,(m,n)=>values[n]??m);
   return (/^\s/.test(text)&&!(edge&&wide.test(found[0]))?' ':'')+out+(/\s$/.test(text)&&!(edge&&wide.test(found.at(-1)))?' ':'')
  };
  const done=whole.split(/(<[^>]*>)/).map(part=>part[0]==='<'?
   part.replace(/(\b(?:title|aria-label|placeholder|alt)=")([^"]*)(")/g,(_,a,v,b)=>a+run(v)+b):run(part,true)).join('');
  return done.split(/\ue000(\d+)\ue001/)
 }
 return (text,...values)=>{
  if(!Array.isArray(text))return known&&typeof text==='string'?plain(text):text;
  if(!known)return text.reduce((a,b,i)=>a+values[i-1]+b);
  let parts=seen.get(text);if(!parts)seen.set(text,parts=prepare(text));
  let out='';for(let i=0;i<parts.length;i++)out+=i%2?values[parts[i]]:parts[i];return out
 }
})();
