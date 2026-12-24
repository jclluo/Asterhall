"""Exercise the bundled ACP client against a local fake AGY process."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import collab as c
import headless

FAKE=r"""
const rl=require('node:readline').createInterface({input:process.stdin});
const assert=require('node:assert/strict');
const send=(v)=>console.log(JSON.stringify({jsonrpc:'2.0',...v}));
const answer=(id,result={})=>send({id,result});
const notify=(sessionUpdate,text)=>send({method:'session/update',params:{sessionId:'local',
  update:{sessionUpdate,content:{type:'text',text}}}});
assert.deepEqual(process.argv.slice(2),['--sandbox','--add-dir',process.cwd()]);
const options=[{type:'select',category:'model',id:'model',name:'Model',currentValue:'gemini-4-argon',
 options:[{name:'Gemini',value:'gemini-4-argon'}]},
 {type:'select',id:'thought_level',name:'Effort',currentValue:'low',
 options:[{name:'High',value:'high'},{name:'Low',value:'low'}]}];
let mode='',prompt,waiting,effort;
rl.on('line',line=>{
 const {id,method,params:p,result}=JSON.parse(line);
 if(method==='initialize')answer(id,{protocolVersion:1,agentCapabilities:{sessionCapabilities:{close:{}}}});
 else if(method==='session/new'){
    assert.equal(p.cwd,process.cwd());
    answer(id,{sessionId:'local',modes:{currentModeId:'default',
      availableModes:['default','plan','accept-edits'].map(id=>({id,name:id}))},configOptions:options});
 }else if(method==='session/set_mode'){mode=p.modeId;answer(id)}
 else if(method==='session/set_config_option'){effort=p.value;options[1].currentValue=effort;answer(id,{configOptions:options})}
 else if(method==='session/prompt'){
   assert.ok(mode);assert.equal(effort,'high');
   prompt=JSON.stringify(p.prompt);assert.ok(prompt.includes('测试'));
   assert.equal(mode,prompt.includes('Work test')?'accept-edits':'plan');
   waiting=id;
   notify('agent_thought_chunk','private');
   send({method:'session/request_permission',id:800,params:{sessionId:'local',
      toolCall:{toolCallId:'tool1',title:'Bash',name:'Bash',kind:'execute',rawInput:{command:'echo demo'}},
      options:[{optionId:'yes',name:'Allow once',kind:'allow_once'},{optionId:'no',name:'Decline',kind:'reject_once'}]}});
 }else if(id===800){
   const choice=result.outcome.optionId;
   notify('agent_message_chunk','收到 '+mode+' '+choice);answer(waiting,{stopReason:'end_turn'});
 }else if(method==='session/cancel')answer(waiting,{stopReason:'cancelled'});
 else if(id!=null)answer(id)
});
"""


class Acp(unittest.TestCase):
    def turn(self,work,decision=None,stop=False):
        with tempfile.TemporaryDirectory() as tmp,patch.object(c.discovery,'locate',return_value=headless.NODE):
            root=Path(tmp)
            (root/'acp').write_text(FAKE,encoding='utf8')
            job=c.Job('test',1,'work' if work else 'plan','ref',root,'',dict(model='gemini-4-argon-high',effort='high'),False)
            result=[]
            thread=threading.Thread(target=lambda:result.append(job.invoke(('Work test' if work else 'Plan test')+' 测试',work)))
            with patch.dict(c.RUNNING,{job.id:job}):
                thread.start()
                try:
                    if work:
                        limit=time.monotonic()+8
                        while thread.is_alive() and not job.permissions.list() and time.monotonic()<limit:time.sleep(.05)
                        self.assertTrue(job.permissions.list(),result)
                        request=job.permissions.list()[0]
                        self.assertIn('echo demo',request['details'])
                        payload=dict(job=job.id,request=request['id'],thread='test',allow=decision)
                        if stop:job.cancel.set()
                        else:
                            with self.assertRaises(ValueError):
                                c.action('tool-decision',dict(payload,thread='unrelated'))
                            c.action('tool-decision',payload)
                            with self.assertRaises(ValueError):c.action('tool-decision',payload)
                    thread.join(12)
                    self.assertFalse(thread.is_alive())
                    self.assertFalse(job.permissions.list())
                finally:
                    job.cancel.set()
                    thread.join(15)
            return result[0]

    def test_plan_declines_shell_and_finishes(self):
        self.assertEqual(self.turn(False),('收到 plan no',''))

    def test_work_approval(self):
        self.assertEqual(self.turn(True,True),('收到 accept-edits yes',''))
        self.assertEqual(self.turn(True,False),('收到 accept-edits no',''))

    def test_cancel_during_approval(self):
        self.assertIn('stopped',self.turn(True,stop=True)[1])
