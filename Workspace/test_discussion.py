"""Plan and retry contracts. No real provider invocations."""
import json
import threading
import unittest
from unittest.mock import patch

import collab as c
import test_parallel


class Plans(unittest.TestCase):
    setUp=test_parallel.Tests.setUp
    stub=test_parallel.Tests.stub
    send=test_parallel.Tests.send
    done=test_parallel.Tests.done

    def retry(self):
        state=c.state()
        self.assertEqual(len(state['retries']),1)
        row=state['retries'][0]
        return dict(job=row['job'],thread=row['thread'],project=row['project'],
                    setting=state['settings'][row['agent']],confirmed=True)

    def test_legacy_retry(self):
        with c.database(True) as db:
            request=c.add(db,'sample',dict(author=-1,text='Existing request',tag='Plan',targets=[0,1]))
            db.execute("insert into jobs values('old','sample',1,'error','plan',0,1,?)",(request,))
            failed=c.add(db,'sample',dict(author=-2,text='Missing',tag=c.NAMES[1]+' · error',quote=request))
        with patch.object(c.roster,'initialize'),patch.object(c.threading.Thread,'start'):
            c.start()
            c.start()
        self.assertEqual(c.state()['retries'][0]['message'],failed)
        req=self.retry()
        with patch.object(c.Job,'invoke',return_value=('Recovered','')) as call:
            c.action('retry-plan',req)
            posts=self.done()
            self.assertEqual(call.call_count,1)
        self.assertEqual((posts[-1]['author'],posts[-1]['quote']),(1,request))
        self.assertFalse(c.state()['retries'])
        with self.assertRaises(ValueError):c.action('retry-plan',req)

    def test_pause_retry_and_resume(self):
        calls=[]
        def fake(j,prompt,work):
            calls.append((j.agent,j.turn,work,prompt))
            if j.agent==1 and j.turn==2 and sum(x[:2]==(1,2) for x in calls)==1:
                return '   ',''
            return f'Answer-{j.agent}-{j.turn}',''
        self.stub(patch.object(c.Job,'execute',lambda job,prompt,work,flags:fake(job,prompt,work)))
        self.send(mode='plan',maxRounds=3,history=True)
        posts=self.done()
        self.assertEqual(len(calls),4)
        self.assertTrue(all('Skip reminders' in s and not w for _,_,w,s in calls))
        self.assertTrue(all('Answer-' not in s for _,r,_,s in calls if r==1))
        self.assertTrue(all(c.NAMES[0] in s and c.NAMES[1] in s and 'Answer-0-1' in s for _,r,_,s in calls if r==2))
        with c.database(True) as db:c.add(db,'sample',dict(author=-1,text='later text excluded'))
        request=self.retry()
        for opts in [dict(confirmed=False),dict(thread='other'),dict(setting={}),dict(project='Workbench')]:
            with self.assertRaises(ValueError):c.action('retry-plan',dict(request,**opts))
        c.action('retry-plan',request)
        with self.assertRaises(ValueError):c.action('retry-plan',request)
        answers=[p for p in self.done() if p['author']>=0]
        self.assertEqual(sorted((p['author'],p['round']) for p in answers),[(i,r) for i in range(2) for r in range(1,4)])
        self.assertEqual(len(calls),7)
        self.assertTrue(all('later text excluded' not in s for _,_,_,s in calls))
        self.assertTrue(all(p['quote']==posts[0]['id'] for p in answers))
        self.assertFalse(c.state()['retries'])

    def test_recover_only_one_answer(self):
        calls=[]
        def fake(job,prompt,work):
            calls.append((job.agent,job.turn))
            return ('','Missing') if calls.count((1,1))==1 and job.agent==1 else ('Answer','')
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send(mode='plan',maxRounds=3)
        self.done()
        c.action('retry-plan',dict(self.retry(),resumeRounds=False))
        self.done()
        self.assertEqual(sorted(calls),[(0,1),(1,1),(1,1)])
        self.assertFalse(c.state()['retries'])

    def test_caps_and_early_end(self):
        for n in (True,0,-1,6,'2',1.5):
            with self.assertRaises(ValueError):self.send(mode='plan',maxRounds=n)
        with self.assertRaises(ValueError):self.send(mode='work',maxRounds=2)
        self.stub(patch.object(c.Job,'invoke',lambda j,p,w:('Opinion'+('\nASTERHALL_SETTLED' if j.turn==2 else ''),'')))
        self.send(mode='plan',maxRounds=5)
        replies=self.done()
        self.assertEqual(sum(p['author']>=0 for p in replies),4)
        self.assertNotIn('ASTERHALL_SETTLED',str(replies))
        self.assertIn('agreement',replies[-1]['text'])

    def test_stop_all(self):
        gate=threading.Event()
        def wait(job,*_):
            gate.set()
            job.cancel.wait(3)
            return 'stopped',''
        self.stub(patch.object(c.Job,'invoke',wait))
        self.send(mode='plan',maxRounds=5)
        self.assertTrue(gate.wait(3))
        c.action('stop',dict(id=next(iter(c.RUNNING))))
        self.assertEqual(len(self.done()),3)
        self.assertFalse(c.state()['retries'])

    def test_preflight_only(self):
        calls=[]
        def fake(job,prompt,work):
            calls.append((job.agent,work))
            return ('','Failure') if job.parallel and job.agent==0 else ('Plan','')
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send()
        self.done()
        c.action('retry-plan',self.retry())
        self.done()
        self.assertEqual(sorted(calls),[(0,False),(0,False),(1,False)])
        self.assertFalse(c.state()['retries'])

    def test_work_error_cannot_retry_as_plan(self):
        self.stub(patch.object(c.Job,'invoke',return_value=('','Failure')))
        self.send([1])
        self.done()
        self.assertFalse(c.state()['retries'])
