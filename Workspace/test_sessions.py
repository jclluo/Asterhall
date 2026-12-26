"""Native sessions through scripted local peers. No provider, account or network."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import collab as c
import headless
import packets
import sessions
import test_parallel

PEER = r"""
import json,sys
args=sys.argv[1:]
kind,known=args[0],args[1]
def send(**data):print(json.dumps(data),flush=True)
def read():
    line=sys.stdin.buffer.readline()
    return json.loads(line) if line else None
if kind=='claude':
    work='--input-format' in args
    if '--resume' in args:
        name=args[args.index('--resume')+1]
        if name!=known:
            sys.stderr.write('No conversation found with session ID: '+name)
            sys.exit(1)
    else:name=args[args.index('--session-id')+1]
    text=read()['message']['content'] if work else sys.stdin.buffer.read().decode('utf8')
    use=dict(input_tokens=1000,cache_read_input_tokens=50000,cache_creation_input_tokens=500,output_tokens=500)
    send(type='assistant',message=dict(usage=use))
    send(type='assistant',parent_tool_use_id='sub',message=dict(usage=dict(use,input_tokens=900000)))
    send(type='result',subtype='success',result=json.dumps([name,text]),modelUsage=dict(m=dict(contextWindow=200000)))
elif kind=='codex':
    assert read()['method']=='initialize'
    send(id=1,result={})
    read()
    ask=read()
    work=ask['params']['sandbox']=='workspace-write'
    if known.startswith('locked') and ask['method']=='thread/resume':
        # Another process has this thread open. A copy may still be allowed.
        send(id=ask['id'],error=dict(code=-32600,message='thread '+ask['params']['threadId']+' already has an active writer'))
        ask=read()
        assert ask['method']=='thread/fork' and ask['params']['threadId']=='source' and ask['params']['excludeTurns'],ask
        if known=='locked':known='the-copy'
        else:
            send(id=ask['id'],error=dict(code=-32600,message='disk full'))
            ask=read()
            if ask is None:sys.exit()
            assert ask['method']=='thread/start',ask
    if ask['method']=='thread/resume' and ask['params']['threadId']!=known:
        send(id=ask['id'],error=dict(message='thread not found'))
        ask=read()
        assert ask['method']=='thread/start',ask
    name=known if ask['method'] in ('thread/resume','thread/fork') else 'new-thread'
    send(id=ask['id'],result=dict(thread=dict(id=name),approvalPolicy=ask['params']['approvalPolicy'],approvalsReviewer='auto_review',
         sandbox=dict(type='workspaceWrite' if work or known=='unsafe' else 'readOnly',networkAccess=False)))
    turn=read()
    if turn is None:sys.exit()
    assert turn['params']['sandboxPolicy']['type']==('workspaceWrite' if work else 'readOnly')
    send(id=turn['id'],result=dict(turn=dict(id='U')))
    send(method='thread/tokenUsage/updated',params=dict(threadId=name,turnId='U',tokenUsage=dict(
        last=dict(totalTokens=64000),total=dict(totalTokens=900000),modelContextWindow=256000)))
    send(method='item/completed',params=dict(threadId=name,turnId='U',item=dict(type='agentMessage',phase='final_answer',
        text=json.dumps([name,turn['params']['input'][0]['text']]))))
    send(method='turn/completed',params=dict(threadId=name,turn=dict(id='U',status='completed')))
else:
    name='new-session'
    for line in sys.stdin.buffer:
        row=json.loads(line)
        i,m,p=row.get('id'),row.get('method'),row.get('params') or {}
        options=[dict(id='model',currentValue=json.dumps(['deepseek-account','deepseek-flash']))]
        rpc=lambda **d:send(jsonrpc='2.0',**d)
        if m=='session/resume' and p['sessionId']!=known:rpc(id=i,error=dict(message='unknown session'))
        elif m=='session/resume':
            name=known
            rpc(id=i,result=dict(configOptions=options))
        elif m=='session/new':rpc(id=i,result=dict(sessionId=name,configOptions=options))
        elif m=='initialize':rpc(id=i,result=dict(protocolVersion=1))
        elif m=='session/prompt':
            note=lambda **u:rpc(method='session/update',params=dict(sessionId=name,update=u))
            note(sessionUpdate='usage_update',used=30000,size=120000)
            note(sessionUpdate='agent_message_chunk',content=dict(type='text',text=json.dumps([name,p['prompt'][0]['text']])))
            rpc(id=i,result=dict(stopReason='end_turn'))
        elif m=='session/close':break
"""

ANTIGRAVITY = r"""
const rl=require('node:readline').createInterface({input:process.stdin});
const send=v=>console.log(JSON.stringify({jsonrpc:'2.0',...v}));
let name='new-session';
const modes={currentModeId:'plan',availableModes:['plan','accept-edits'].map(id=>({id,name:id}))};
rl.on('line',line=>{
 const {id,method,params:p}=JSON.parse(line);
 if(method==='session/resume'){
   if(p.sessionId!=='known')return send({id,error:{code:-32000,message:'unknown session'}});
   name='known';return send({id,result:{modes}});
 }
 if(method==='session/new')return send({id,result:{sessionId:name,modes}});
 if(method==='session/prompt'){
   const note=update=>send({method:'session/update',params:{sessionId:name,update}});
   note({sessionUpdate:'usage_update',used:40000,size:1000000});
   note({sessionUpdate:'agent_message_chunk',content:{type:'text',text:JSON.stringify([name,p.prompt[0].text])}});
   return send({id,result:{stopReason:'end_turn'}});
 }
 if(id!=null)send({id,result:{}});
});
"""


class Providers(unittest.TestCase):
    """Each adapter must continue a known session, and fall back safely when it is gone."""

    def turn(self, slot, native, work=False, known='known', policy='auto', fails=''):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = dict(id='seat', native=native, turns=3, used=None, size=None, seen=0, last=0) if native else None
            job = c.Job('t', slot, 'work' if work else 'plan', 'r', root, '', dict(model='', effort=''), False)
            job.session = sessions.Seat('t', slot, root, policy=policy, row=row, why='first')
            kind = {0: 'codex', 2: 'claude', 3: 'deepseek'}.get(slot)
            launched = []

            def launch(argv, **options):
                launched.append(argv)
                if kind:
                    (root / 'peer.py').write_text(PEER, encoding='utf8')
                    argv = [sys.executable, '-B', str(root / 'peer.py'), kind, known, *argv[1:]]
                return subprocess.Popen(argv, **options)

            if not kind:
                (root / 'acp').write_text(ANTIGRAVITY, encoding='utf8')
            with patch.object(c, 'LAUNCH', launch), patch.object(c.discovery, 'locate', return_value=Path(headless.NODE)):
                text, error = job.invoke(packets.Packet('FULL PACKET', 'ONLY CHANGES'), work)
            if fails:
                self.assertIn(fails, error)
                return job
            self.assertEqual(error, '')
            name, prompt = json.loads(text)
            return name, prompt, job, launched

    def check(self, slot, used, size, new, work=False):
        name, prompt, job, _ = self.turn(slot, 'known', work)
        self.assertEqual(name, 'known')
        self.assertIn('ONLY CHANGES', prompt)
        self.assertNotIn('FULL PACKET', prompt)
        self.assertEqual((job.session.used, job.session.size, job.session.native), (used, size, 'known'))
        self.assertTrue(job.receipt['session']['resume'])
        name, prompt, job, launched = self.turn(slot, 'expired', work)
        self.assertNotIn(name, ('known', 'expired'))
        if new:
            self.assertEqual(name, new)
        self.assertIn('FULL PACKET', prompt)
        self.assertFalse(job.receipt['session']['resume'])
        self.assertIn('could not reopen', job.receipt['session']['why'])
        self.assertEqual(job.session.native, name)
        name, prompt, job, _ = self.turn(slot, None, work)
        self.assertIn('FULL PACKET', prompt)
        self.assertEqual(job.session.native, name)
        self.assertTrue(job.session.sent)

    def test_codex_plan(self):
        self.check(0, 64000, 256000, 'new-thread')

    def test_codex_work(self):
        self.check(0, 64000, 256000, 'new-thread', True)

    def test_codex_continues_in_a_copy_when_another_app_holds_the_session(self):
        for work in (False, True):
            for policy in ('auto', 'continue'):
                name, prompt, job, _ = self.turn(0, 'source', work, 'locked', policy)
                self.assertEqual((name, job.session.native, job.session.key), ('the-copy', 'the-copy', 'seat'))
                self.assertIn('ONLY CHANGES', prompt)
                self.assertNotIn('FULL PACKET', prompt)
                view = job.receipt['session']
                self.assertEqual((view['resume'], view['copied'], view['turns']), (True, True, 3))

    def test_codex_that_cannot_copy_only_starts_over_when_allowed(self):
        job = self.turn(0, 'source', True, 'locked-hard', 'continue', fails='open in another app and could not be copied. Nothing was sent.')
        self.assertEqual((job.session.native, job.session.sent, job.session.resume), ('source', False, True))
        name, prompt, job, _ = self.turn(0, 'source', True, 'locked-hard', 'auto')
        self.assertEqual(name, 'new-thread')
        self.assertIn('FULL PACKET', prompt)
        self.assertEqual((job.receipt['session']['resume'], job.receipt['session']['copied']), (False, False))

    def test_antigravity(self):
        self.check(1, 40000, 1000000, 'new-session')

    def test_claude_plan(self):
        self.check(2, 52000, 200000, None)

    def test_claude_work(self):
        self.check(2, 52000, 200000, None, True)

    def test_deepseek(self):
        self.check(3, 30000, 120000, 'new-session')

    def test_codex_plan_refuses_a_writable_sandbox(self):
        with self.assertRaises(AssertionError) as caught:
            self.turn(0, None, known='unsafe')
        self.assertIn('read-only sandbox. No turn was sent', str(caught.exception))


class Ledger(unittest.TestCase):
    stub = test_parallel.Tests.stub
    setUp = test_parallel.Tests.setUp
    send = test_parallel.Tests.send
    done = test_parallel.Tests.done
    CARRY = dict(depth='standard', parts=list(packets.PARTS))

    def simulate(self, reply='OK', used=10000, size=100000, native=None):
        """Stand in for one provider turn and record what would have been sent."""
        self.turns = []

        def attempt(job, prompt, work, flags):
            seat = job.session
            sent = seat.text(prompt)
            seat.start(native)
            seat.sent = True
            seat.fill(used, size)
            self.turns.append((job.agent, seat.resume, seat.native, sent, work))
            return (reply(job, sent, work) if callable(reply) else reply), ''
        self.stub(patch.object(c.Job, 'attempt', attempt))

    def ask(self, text='Next', agents=(0,), **options):
        self.send(list(agents), mode='plan', parallel=False, text=text, **{'carry': self.CARRY, **options})
        return self.done()

    def test_continue_sends_only_what_changed(self):
        self.simulate()
        self.ask('First question')
        self.ask('Another agent speaks', agents=(1,))
        posts = self.ask('Second question')
        first, _, second = self.turns
        self.assertFalse(first[1])
        self.assertTrue(second[1])
        self.assertEqual(first[2], second[2])
        self.assertIn('Another agent speaks', second[3])
        self.assertNotIn('First question', second[3])
        self.assertLess(len(second[3]), len(first[3]))
        self.assertEqual(posts[-1]['session']['turn'], 2)
        self.assertTrue(posts[-1]['session']['resume'])
        self.assertTrue(c.context_receipt(posts[-1]['id'])['turns'][0]['session']['resume'])

    def test_per_agent_choice_and_clean_start(self):
        self.simulate()
        self.ask('Opening', agents=(0, 1))
        self.ask('Again', agents=(0, 1), sessions={'1': 'fresh'})
        again = {t[0]: t for t in self.turns[2:]}
        self.assertTrue(again[0][1])
        self.assertFalse(again[1][1])
        self.assertIn('Opening', again[1][3])
        self.ask('Blank slate', sessions={'0': 'clean'})
        self.assertFalse(self.turns[-1][1])
        self.assertNotIn('Opening', self.turns[-1][3])
        self.assertNotIn('Project archive', self.turns[-1][3])
        # The clean session is the open one now.
        self.ask('Go on')
        self.assertTrue(self.turns[-1][1])
        self.assertEqual(self.turns[-1][2], self.turns[-2][2])

    def test_auto_rolls_over_when_full_or_model_changes(self):
        self.simulate(used=70000)
        self.ask('One')
        view = c.action('briefing', dict(thread='sample', agents=[0], text='Two', mode='plan', carry=self.CARRY))['agents'][0]
        self.assertEqual((view['session']['resume'], view['session']['why']), (False, 'The last session was 70% full'))
        self.assertTrue(c.action('briefing', dict(thread='sample', agents=[0], text='Two', mode='plan', carry=self.CARRY,
                                                 sessions={'0': 'continue'}))['agents'][0]['session']['resume'])
        with c.database(True) as db:
            db.execute('update asterhall_sessions set used=100')
        c.action('settings', dict(agent=0, project='demo', setting=dict(model='gpt-6-sol', effort='high')))
        view = c.action('briefing', dict(thread='sample', agents=[0], text='Two', mode='plan', carry=self.CARRY))['agents'][0]
        self.assertEqual(view['session']['why'], 'The model changed')

    def test_turn_limit_when_usage_is_unknown(self):
        self.simulate(used=None, size=None)
        self.ask('One')
        with c.database(True) as db:
            db.execute('update asterhall_sessions set turns=12')
        self.ask('Two')
        self.assertFalse(self.turns[-1][1])

    def test_habits_and_ending_a_session(self):
        self.simulate()
        self.ask('One')
        c.action('session', dict(agent=0, policy='fresh'))
        self.ask('Two')
        self.assertFalse(self.turns[-1][1])
        c.action('session', dict(agent=0, policy='continue', thread='sample'))
        self.ask('Three')
        self.assertTrue(self.turns[-1][1])
        c.action('session', dict(agent=0, thread='sample', end=True))
        self.ask('Four')
        self.assertFalse(self.turns[-1][1])
        c.action('session', dict(agent=0, thread='sample', policy='inherit'))
        self.assertEqual([h['thread'] for h in c.state()['sessions']['habits']], [''])
        with self.assertRaises(ValueError):
            c.action('session', dict(agent=0, policy='sometimes'))

    def test_parallel_work_continues_its_coordination_turn(self):
        self.simulate(lambda job, sent, work: 'Done' if work else 'Plan ' + str(job.agent))
        self.ask('Set up')
        (self.project / 'a.txt').write_text('base')
        self.send([0, 1], carry=self.CARRY)
        self.done()
        turns = [t for t in self.turns if t[0] == 0]
        plan, work = turns[1:]
        self.assertFalse(plan[1])
        self.assertTrue(work[1])
        self.assertEqual(plan[2], work[2])
        self.assertIn('Implement', plan[3])
        self.assertNotIn('Current user message', work[3])
        # The private copy is gone, so the conversation keeps its earlier session.
        self.ask('After')
        self.assertTrue(self.turns[-1][1])
        self.assertEqual(self.turns[-1][2], turns[0][2])
        self.assertIn('Done', self.turns[-1][3])

    def test_validation(self):
        for bad in ({'3': 'auto'}, {'0': 'never'}, ['auto']):
            with self.assertRaises(ValueError):
                self.ask('x', sessions=bad)


if __name__ == '__main__':
    unittest.main()
