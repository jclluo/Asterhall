"""Exercise Asterhall's approval paths using isolated, scripted stdio peers. No model calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid
import collab as c
from antigravity import Permissions
import work_tools


PEER = r"""
import json,sys
def send(**data):print(json.dumps(data),flush=True)
def read():return json.loads(sys.stdin.buffer.readline())
def check(m,d):assert m==d,(m,d)
mode=sys.argv[1]
if mode=='claude':
    question=read()
    check(question['message'],dict(role='user',content='Work test'))
    for name in ('one.md','two.md'):
        data=dict(file_path=name)
        send(type='control_request',request_id=name,request=dict(subtype='can_use_tool',tool_name='Read',input=data))
        confirm=read()
        check(confirm['type'],'control_response')
        check(confirm['response'],dict(subtype='success',request_id=name,response=dict(behavior='allow',updatedInput=data)))
    data=dict(command='cat one.md',description='Read local source')
    send(type='control_request',request_id='read-shell',request=dict(subtype='can_use_tool',tool_name='Bash',input=data))
    check(read()['response']['response'],dict(behavior='allow',updatedInput=data))
    send(type='control_request',request_id='shell',request=dict(subtype='can_use_tool',tool_name='Bash',input=dict(command='node --version')))
    veto=read()['response']
    check(veto['response']['behavior'],'deny')
    send(type='result',subtype='success',result='Claude done')
else:
    check(read()['method'],'initialize')
    send(id=1,result={})
    check(read()['method'],'initialized')
    start=read()
    check(start['method'],'thread/start')
    check(start['params']['sandbox'],'workspace-write')
    check(start['params']['model'],'example')
    strict=mode in ('strict','loose')
    policy='never' if strict else 'on-request'
    check(start['params']['approvalPolicy'],policy)
    check(start['params'].get('approvalsReviewer'),None if strict else 'auto_review')
    reviewer='user' if mode=='manual' else None if strict else 'auto_review'
    send(id=2,result=dict(thread=dict(id='T'),approvalPolicy='on-request' if mode=='loose' else policy,approvalsReviewer=reviewer,
                           sandbox=dict(type='dangerFullAccess' if mode=='unsafe' else 'workspaceWrite',networkAccess=False)))
    if mode in ('unsafe','loose'):
        assert not sys.stdin.buffer.readline()
        sys.exit()
    request=read()
    check(request['method'],'turn/start')
    turn=request['params']
    check(turn['effort'],'high')
    check(turn['input'][0],dict(type='text',text='Work test'))
    check(turn['sandboxPolicy'],dict(type='workspaceWrite',networkAccess=False))
    check(turn['approvalPolicy'],policy)
    check(turn.get('approvalsReviewer'),reviewer)
    send(id=3,result=dict(turn=dict(id='U')))
    if strict:
        ctx=dict(threadId='T',turnId='U')
        send(id=7,method='item/commandExecution/requestApproval',params=dict(**ctx,itemId='x',command='npm install',cwd='.'))
        check(read(),dict(id=7,result=dict(decision='decline')))
        send(method='item/completed',params=dict(**ctx,item=dict(type='agentMessage',phase='final_answer',text='Codex done')))
        send(method='turn/completed',params=dict(threadId='T',turn=dict(id='U',status='completed')))
        sys.exit()
    ctx=dict(threadId='T',turnId='U')
    send(method='item/completed',params=dict(**ctx,item=dict(type='agentMessage',phase='commentary',text='progress')))
    for thread,decision in [('other','decline'),('T','accept')]:
        send(id=thread,method='item/commandExecution/requestApproval',
             params=dict(threadId=thread,turnId='U',itemId='test',command='node tools/check.mjs',cwd='.'))
        check(read(),dict(id=thread,result=dict(decision=decision)))
    send(method='item/started',params=dict(**ctx,item=dict(type='fileChange',id='a',changes=[dict(path='one.md',diff='one')])))
    send(id=41,method='item/fileChange/requestApproval',params=dict(**ctx,itemId='a'))
    check(read(),dict(id=41,result=dict(decision='decline')))
    grants=dict(network=dict(enabled=True))
    send(id=42,method='item/permissions/requestApproval',params=dict(**ctx,itemId='b',permissions=grants))
    check(read(),dict(id=42,result=dict(permissions={},scope='turn')))
    send(method='item/completed',params=dict(**ctx,item=dict(type='agentMessage',phase='final_answer',text='Codex done')))
    send(method='turn/completed',params=dict(threadId='T',turn=dict(id='U',status='completed')))
"""


class Review(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'tree'
        self.root.mkdir()
        for name in ('one.md','two.md','secret.json','.env.json','../outside.md'):
            (self.root/name).write_text('fixture')
        self.perms=Permissions()
        self.perms.begin(self.root,True)

    def request(self,path,tool='Read',**extra):
        key=str(uuid.uuid4())
        self.perms.open(dict(tool=tool,id=key,details=json.dumps(dict(file_path=path,**extra))))
        return key

    def shell(self,command,tool='Bash',**extra):
        key=str(uuid.uuid4())
        self.perms.open(dict(id=key,tool=tool,details=json.dumps(dict(command=command,**extra))))
        return key

    def test_local_reads_are_automatic_only_for_work(self):
        for filename in ('one.md',str(self.root/'two.md')):
            key=self.request(filename,limit=5)
            self.assertEqual(self.perms.answers.get_nowait(),dict(id=key,kind='decision',allow=True))
        self.assertFalse(self.perms.list())
        self.perms.close()
        self.perms.begin(self.root,False)
        self.request('one.md')
        self.shell('cat two.md')
        self.assertEqual(len(self.perms.list()),2)
        self.assertTrue(self.perms.answers.empty())

    def test_literal_shell_reads(self):
        (self.root/'two words.md').write_text('fixture')
        for command in ['cat ./one.md', 'cat one.md "two words.md"', 'head -n 5 one.md',
                        'wc -l two.md', 'tail -15 two.md', "sed -n '15,20p' two.md",
                        'grep -n fixture one.md', 'rg -i "two words" two.md',
                        'cat "'+(self.root/'two.md').as_posix()+'"']:
            key=self.shell(command,description='read')
            self.assertFalse(self.perms.list(),command)
            self.assertEqual(self.perms.answers.get_nowait()['id'],key)
        key=self.shell('Get-Content -LiteralPath one.md','Command',cwd=str(self.root))
        self.assertEqual(self.perms.answers.get_nowait()['id'],key)

    def test_shell_mutations_and_ambiguous_inputs_still_require_review(self):
        for command in ['cat one.md > two.md', 'cat one.md && node x.js', 'cat one.md; touch two.md',
                        'cat one.md | head', 'cat ../outside.md', 'cat secret.json', 'cat .env.json',
                        'cat $(pwd)/one.md','cat "$HOME/one.md"', 'cat *.md','cat one.md\nid',
                        'cat \x60id\x60', 'head -c 40 two.md', 'rg --pre cmd one.md',
                        "sed -n '1w output.md' two.md", 'cat one.md:two.md',
                        'cat https://example.org/one.md', 'cat //host/share/one.md','cat unknown.md',
                        'python -c "print(1)"','read_file one.md','node --version']:
            key=self.shell(command)
            self.assertEqual(self.perms.list()[0]['id'],key,command)
            self.perms.decide(key,False)
        for args in [dict(cwd=str(self.root.parent)),dict(cwd=str(self.root),kind='managed'),
                     dict(cwd=str(self.root),networkApprovalContext={})]:
            key=self.shell('cat one.md','Command',**args)
            self.assertEqual(self.perms.list()[0]['id'],key)
            self.perms.decide(key,False)

    def test_no_implicit_writes_shell_or_escape(self):
        for name,tool,args in [
            ('two.md','Edit',{}),('two.md','Bash',{}),('two.md','Read',dict(command='test')),
            ('../outside.md','Read',{}),(str(self.root.parent/'outside.md'),'Read',{}),
            ('secret.json','Read',{}),('.env.json','Read',{}),('two.md','mcp__server__Read',{}),
            ('two.md:extra.txt','Read',{}),('missing.md','Read',{})]:
            key=self.request(name,tool,**args)
            self.assertNotIn('canAllowReads',self.perms.list()[0])
            with self.assertRaises(ValueError):self.perms.decide(key,True,True)
            self.perms.decide(key,False)
        self.perms.close()
        self.perms.begin(self.root,False)
        key=self.request('one.md')
        with self.assertRaises(ValueError):self.perms.decide(key,True,True)

    def test_rechecks_file_on_every_request_and_rejects_links(self):
        self.request('one.md')
        self.assertTrue(self.perms.answers.get_nowait()['allow'])
        (self.root/'one.md').rename(self.root/'renamed.md')
        os.link(self.root.parent/'outside.md',self.root/'one.md')
        key=self.request('one.md')
        self.assertEqual(self.perms.list()[0]['id'],key)
        self.perms.withdraw(key)
        self.assertEqual(self.perms.list(),[])

    def simulate(self,mode,expected,policy=None):
        agent=2 if mode=='claude' else 0
        job=c.Job('test',agent,'work','request',self.root,'',dict(model='example',effort='high'),False)
        job.permissions.policy=policy
        launched=[]
        def run(argv,**kwargs):
            launched.append(argv)
            self.assertNotIn('--dangerously-skip-permissions',argv)
            self.assertNotIn('--dangerously-bypass-approvals-and-sandbox',argv)
            if agent==2:
                self.assertEqual(argv[argv.index('--permission-prompt-tool')+1],'stdio')
                self.assertEqual(argv[argv.index('--permission-mode')+1],'auto')
            else:self.assertEqual(argv[1],'app-server')
            return subprocess.Popen([sys.executable,'-B','-u','-c',PEER,mode],**kwargs)
        with patch.object(c,'LAUNCH',run),patch.object(c.discovery,'locate',return_value=Path('provider.exe')), \
             patch.dict(c.RUNNING,{job.id:job}),patch.object(c.alerts,'permission') as alerts:
            answer=[]
            thread=threading.Thread(target=lambda:answer.append(job.invoke('Work test',True)))
            thread.start()
            try:
                for tool,allow,reads in expected:
                    deadline=time.monotonic()+5
                    while not job.permissions.list() and thread.is_alive() and time.monotonic()<deadline:
                        time.sleep(.02)
                    self.assertTrue(job.permissions.list(),answer)
                    item=job.permissions.list()[0]
                    self.assertEqual(item['tool'],tool)
                    self.assertEqual(item.get('turn',False),tool=='Additional permissions')
                    payload=dict(job=job.id,request=item['id'],thread='test',allow=allow,reads=reads)
                    c.action('tool-decision',payload)
                    with self.assertRaises(ValueError):c.action('tool-decision',payload)
                thread.join(7)
                self.assertFalse(thread.is_alive())
                self.assertEqual(len(launched),1)
                self.assertEqual(alerts.call_count,len(expected))
                self.assertFalse(job.permissions.list())
                self.assertIsNone(job.permissions.root)
                return answer[0]
            finally:
                job.cancel.set()
                thread.join(5)

    def test_codex_work(self):
        self.assertEqual(self.simulate('codex',[('Command',True,False),('File change',False,False),
                                               ('Additional permissions',False,False)]),('Codex done',''))

    def test_codex_cannot_approve_itself_in_an_unattended_run(self):
        asked=[]
        def refuse(item):
            asked.append(item['tool'])
            return False
        self.assertEqual(self.simulate('strict',[],refuse),('Codex done',''))
        self.assertEqual(asked,['Command'])
        # A Codex that keeps its own approval policy gets no turn.
        self.assertIn('No turn was sent',self.simulate('loose',[],refuse)[1])

    def test_claude_asks_asterhall_in_an_unattended_run(self):
        with patch.object(c.discovery,'locate',return_value=Path('claude.exe')):
            for strict,mode in [(False,'auto'),(True,'default')]:
                cmd=c.command(2,True,[],None,strict)
                self.assertEqual(cmd[cmd.index('--permission-mode')+1],mode)
                self.assertIn('--permission-prompt-tool',cmd)

    def test_manual_reviewer_fallback(self):
        self.assertEqual(self.simulate('manual',[('Command',True,False),('File change',False,False),
                                      ('Additional permissions',False,False)]),('Codex done',''))

    def test_auto_review_scope(self):
        job=c.Job('test',0,'work','request',self.root,'',{},False)
        ch=work_tools.Codex(job,None,'')
        ch.thread,ch.turn='T','U'
        def finish(status,turn='U'):
            ch.receive(dict(method='item/autoApprovalReview/completed',
                            params=dict(threadId='T',turnId=turn,review=dict(status=status))))
        finish('denied','other')
        finish('approved')
        self.assertEqual(job.permissions.issues,[])
        finish('denied')
        finish('timedOut')
        self.assertEqual(len(job.permissions.issues),2)
        self.assertTrue(all('Auto Review' in i for i in job.permissions.issues))

    def test_refuse_unsafe_negotiation(self):
        self.assertIn('No turn was sent',self.simulate('unsafe',[])[1])

    def test_claude_auto_is_limited_to_work(self):
        flags=['--model','sonnet','--effort','high']
        with patch.object(c.discovery,'locate',return_value=Path('claude.exe')):
            for work,mode in [(False,'plan'),(True,'auto')]:
                cmd=c.command(2,work,flags)
                self.assertEqual(cmd.count('--permission-mode'),1)
                self.assertEqual(cmd[cmd.index('--permission-mode')+1],mode)
                self.assertNotIn('bypassPermissions',cmd)
                self.assertNotIn('--dangerously-skip-permissions',cmd)
                self.assertNotIn('--allowedTools',cmd)
                self.assertEqual('--permission-prompt-tool' in cmd,work)
                self.assertEqual(cmd[cmd.index('--model')+1],'sonnet')
                self.assertEqual(cmd[cmd.index('--effort')+1],'high')
            for provider in (0,1,3):
                self.assertNotIn('auto',c.command(provider,True,[]))

    def test_claude_work(self):
        self.assertEqual(self.simulate('claude',[('Bash',False,False)]),('Claude done',''))

    def test_attachment_and_cancel(self):
        job=c.Job('test',0,'work','request',self.root,'',dict(model='',effort=''),False)
        import io
        from types import SimpleNamespace
        proc=SimpleNamespace(stdin=io.BytesIO())
        ch=work_tools.Codex(job,proc,'test')
        ch.start(['--image','fixture.png'])
        self.assertEqual(ch.inputs[-1],dict(type='localImage',path='fixture.png'))
        ch.thread,ch.turn='T','U'
        ch.approve(9,'item/commandExecution/requestApproval',dict(threadId='T',turnId='U',command='node test'))
        key=job.permissions.list()[0]['id']
        ch.receive(dict(method='serverRequest/resolved',params=dict(threadId='T',requestId=9)))
        self.assertFalse(job.permissions.list())
        with self.assertRaises(ValueError):job.permissions.decide(key,True)
        self.assertIn('permission',work_tools.failure('not authorized for this folder'))


if __name__=='__main__':
    unittest.main()
