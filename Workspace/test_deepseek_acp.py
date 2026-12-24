"""Offline DeepSeek Desktop ACP contract tests."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import collab as c
from deepseek_acp import diagnostic

STUB=r"""
import sys,json
def reply(**data):
    print(json.dumps(dict(jsonrpc='2.0',**data)),flush=True)
def event(kind,**fields):
    reply(method='session/update',params=dict(sessionId='local',update=dict(sessionUpdate=kind,**fields)))
def end(msg):
    event('agent_message_chunk',content=dict(type='text',text=msg))
    reply(id=prompt,result=dict(stopReason='end_turn'))
effort=None
for line in sys.stdin:
    row=json.loads(line)
    i=row.get('id')
    m=row.get('method')
    p=row.get('params',{})
    if m=='initialize':reply(id=i,result=dict(protocolVersion=1))
    elif m=='session/new':
        provider='deepseek-account' if sys.argv[1]!='wrong' else 'deepseek-official'
        reply(id=i,result=dict(sessionId='local',configOptions=[dict(id='model',currentValue=json.dumps([provider,'deepseek-flash']))]))
    elif m=='session/set_config_option':
        assert p['configId']=='reasoning_effort'
        effort=p['value']
        reply(id=i,result={})
    elif m=='session/prompt':
        prompt=i
        assert p['sessionId']=='local' and 'test' in p['prompt'][0]['text']
        event('agent_thought_chunk',content=dict(type='text',text='private'))
        reply(method='session/update',params=dict(sessionId='other',update=dict(sessionUpdate='agent_message_chunk',
            content=dict(type='text',text='wrong session'))))
        if sys.argv[1]=='tool':
            event('agent_message_chunk',content=dict(type='text',text='preamble'))
            event('tool_call',toolCallId='call',title='Write',rawInput=dict(file='sample.txt'))
            reply(id=701,method='session/request_permission',params=dict(sessionId='local',toolCall=dict(toolCallId='call'),
                  options=[dict(kind='allow_once',optionId='yes'),dict(kind='reject_once',optionId='no')]))
        else:end('success '+str(effort))
    elif i==701:end(row['result']['outcome']['optionId'])
    elif m in ('session/close','session/cancel'):break
"""


class DeepSeek(unittest.TestCase):
    def turn(self,work,mode):
        started=[]
        def launch(argv,**kwargs):
            self.assertIn('acp',argv)
            self.assertNotIn('headless',argv)
            self.assertEqual(kwargs['env']['DSH_PERMISSION_MODE'],'workspace-write' if work else 'read-only')
            self.assertEqual(kwargs['env']['ELECTRON_RUN_AS_NODE'],'1')
            settings=json.loads(Path(argv[argv.index('--patch')+1]).read_text(encoding='utf8'))
            self.assertEqual(settings[0],dict(id='acp',config=dict(model='deepseek-flash',provider='deepseek-account')))
            started.append(1)
            return subprocess.Popen([sys.executable,'-u','-B','-c',STUB,mode],**kwargs)
        with tempfile.TemporaryDirectory() as root,patch.object(c,'LAUNCH',launch),patch.object(c.discovery,'locate',return_value=Path('Desktop.exe')):
            job=c.Job('test',3,'work' if work else 'plan','request',Path(root),'test',dict(model='',effort='high'),False)
            result=[]
            worker=threading.Thread(target=lambda:result.append(job.invoke('test',work)))
            worker.start()
            try:
                if work and mode=='tool':
                    end=time.monotonic()+5
                    while worker.is_alive() and not job.permissions.list() and time.monotonic()<end:time.sleep(.02)
                    approval=job.permissions.list()[0]
                    self.assertIn('sample.txt',approval['details'])
                    job.permissions.decide(approval['id'],True)
                worker.join(5)
                self.assertFalse(worker.is_alive())
                self.assertEqual(started,[1])
                self.assertFalse(job.permissions.list())
            finally:
                job.cancel.set()
                worker.join(10)
            return result[0]

    def test_account_profile_and_effort(self):
        self.assertEqual(self.turn(False,'normal'),('success high',''))

    def test_wrong_provider_is_not_contacted(self):
        self.assertIn('No prompt was sent',self.turn(False,'wrong')[1])

    def test_tool_scopes(self):
        self.assertEqual(self.turn(False,'tool'),('no',''))
        self.assertEqual(self.turn(True,'tool'),('yes',''))

    def test_account_error_specificity(self):
        self.assertIn('sign-in',diagnostic(dict(code='ACCOUNT_SIGN_IN_REQUIRED'),'session/prompt'))
        error=diagnostic(dict(message='authorization metadata: invalid option. private details'),'session/prompt')
        self.assertNotIn('sign-in',error)
        self.assertNotIn('private details',error)
