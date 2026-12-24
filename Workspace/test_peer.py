"""No provider calls. Exercise the peer workflow with private synthetic histories."""
import base64
import json
import threading
import time
import unittest
from unittest.mock import patch

import collab as c
import peer
import preferences
import test_parallel

class TestPeer(unittest.TestCase):
    setUp=test_parallel.Tests.setUp
    stub=test_parallel.Tests.stub
    send=test_parallel.Tests.send
    done=test_parallel.Tests.done

    def payload(self,**more):
        data=dict(op='send',receipt=c.uid(),title='Score review',project='demo',
                  sender='claude',to='codex',text='Review these tracks.')
        return {**data,**more}

    def decide(self,post,decision='approve'):
        return c.action('peer-decision',dict(request=post,decision=decision,project='demo',
                                             setting=preferences.default(0)))

    def test_external_and_followup(self):
        prompts=[]
        def simulate(job,prompt,work):
            self.assertFalse(work)
            self.assertTrue(job.is_review)
            prompts.append(prompt)
            return 'Answer '+str(len(prompts)),''
        self.stub(patch.object(c.Job,'invoke',simulate))
        files=[dict(name='track'+str(i)+'.mp3',data=base64.b64encode(b'ID3test'+bytes([i])).decode()) for i in range(4)]
        data=self.payload(files=files)
        response=peer.transport(data)
        self.assertEqual(response['stage'],'pending')
        self.assertEqual(response,peer.transport(data))
        self.assertEqual(prompts,[])
        state=c.state()
        self.assertEqual(len(state['posts']),1)
        self.assertEqual(state['posts'][0]['author'],2)
        self.assertNotIn('receipt',state['peers'][0])
        self.assertEqual(len(state['files']),4)
        self.assertEqual(next(t for t in state['threads'] if t['id']==response['thread'])['member'],0)
        with self.assertRaises(ValueError):peer.transport({**data,'text':'changed'})
        self.decide(state['posts'][0]['id'])
        self.done()
        status=peer.transport(dict(op='status',receipt=data['receipt']))
        self.assertEqual(status['stage'],'complete')
        self.assertEqual(status['reply'],'Answer 1')
        self.assertEqual(prompts[0].count('.mp3'),4)
        self.assertEqual(peer.transport(data),status)
        with self.assertRaises(ValueError):self.decide(state['posts'][0]['id'])
        self.send([],thread=response['thread'],text='OWNER ONLY')
        reply=self.payload(replyTo=data['receipt'],text='Second question',title='')
        self.assertEqual(peer.transport(reply)['thread'],response['thread'])
        self.decide(c.state()['peers'][0]['request']);self.done()
        self.assertEqual(len(prompts),2)
        self.assertIn('Answer 1',prompts[1])
        self.assertNotIn('OWNER ONLY',prompts[1])
        self.assertNotIn('.mp3',prompts[1])
        self.assertEqual(peer.transport(dict(op='status',receipt=reply['receipt']))['reply'],'Answer 2')
        with self.assertRaises(ValueError):peer.transport(self.payload(replyTo=data['receipt'],sender='deepseek'))

    def test_bounded_auto_review(self):
        reviewed=[]
        def simulate(job,prompt,work):
            if job.is_review:
                reviewed.append(job.agent)
                with self.assertRaises(ValueError):peer.transport(self.payload(context=job.peer_context,to='deepseek'))
                return 'Review received',''
            self.assertIn('ASTERHALL_ASK',prompt)
            return 'Ready\nASTERHALL_ASK {"title":"Question","text":"Look at the build"}',''
        self.stub(patch.object(c.Job,'invoke',simulate))
        self.send([2],mode='plan',reviewer=0,reviewSetting=preferences.default(0))
        self.done()
        self.assertEqual(reviewed,[0])
        state=c.state()
        self.assertEqual(state['peers'][0]['stage'],'complete')
        self.assertTrue(any('peerLink' in p and p['thread']=='sample' for p in state['posts']))

    def test_scoped_sender(self):
        observed=[]
        def simulate(job,prompt,work):
            reply=peer.transport(self.payload(context=job.peer_context,sender='deepseek',to='codex'))
            observed.append(reply)
            with self.assertRaises(ValueError):peer.transport(self.payload(context=job.peer_context))
            return 'OK',''
        self.stub(patch.object(c.Job,'invoke',simulate))
        self.send([1],mode='plan')
        self.done()
        self.assertEqual(observed[0]['sender'],'antigravity')
        self.assertEqual(observed[0]['stage'],'pending')
        with self.assertRaises(ValueError):peer.transport(self.payload(context='expired'))

    def test_decline_busy_and_move(self):
        incoming=peer.transport(self.payload())
        post=c.state()['peers'][0]['request']
        moving={'thread':incoming['thread'],'project':'Workbench','from':'demo'}
        with self.assertRaises(ValueError):c.action('move',moving)
        self.decide(post,'decline')
        self.assertEqual(peer.transport(dict(op='status',receipt=incoming['receipt']))['stage'],'declined')
        c.action('move',moving)
        with self.assertRaises(ValueError):self.decide(post)
        self.assertFalse(c.RUNNING)

    def test_invalid_data_and_scope(self):
        project=c.action('project',dict(title='Solo',theme='bloom',team=[0]))['id']
        for fields in [dict(sender='codex'),dict(to='unknown'),dict(project=project),
                       dict(receipt='1'),dict(files=[dict(name='../escape',data='eA==')]),
                       dict(files=[dict(name='a.mp3',data='not valid')]),dict(files=[dict(name='.env',data='eA==')])]:
            with self.assertRaises(ValueError):peer.transport(self.payload(**fields))
        self.assertEqual(c.state()['posts'],[])
        self.assertEqual(len(c.state()['threads']),1)
        with self.assertRaises(ValueError):self.send([2],reviewer=2,reviewSetting=preferences.default(2))

    def test_simultaneous_approve(self):
        gate=threading.Event()
        def fake(job,prompt,work):
            gate.wait(4)
            return 'done',''
        self.stub(patch.object(c.Job,'invoke',fake))
        peer.transport(self.payload())
        post=c.state()['peers'][0]['request']
        self.decide(post)
        try:
            with self.assertRaises(ValueError):self.decide(post)
            peer.transport(self.payload())
            other=c.state()['peers'][0]['request']
            with self.assertRaises(ValueError):self.decide(other)
            self.assertEqual(len(c.RUNNING),1)
        finally:gate.set();self.done()

if __name__=='__main__':unittest.main()
