"""Offline Work approval and result checks."""
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import alerts
import collab as c
import test_parallel
import work_tools


class WorkReview(unittest.TestCase):
    stub = test_parallel.Tests.stub
    send = test_parallel.Tests.send
    done = test_parallel.Tests.done

    def setUp(self):
        test_parallel.Tests.setUp(self)
        self.stub(patch.object(alerts,'inbox',alerts.Inbox(self.base,41999)))

    def codex_patch(self,body):
        job=c.Job('sample',0,'work','test',self.project,'',{},False)
        self.stub(patch.dict(c.RUNNING,{job.id:job}))
        proc=SimpleNamespace(stdin=io.BytesIO())
        bridge=work_tools.Codex(job,proc,'')
        bridge.thread,bridge.turn,bridge.changes='T','U',{}
        context=dict(threadId='T',turnId='U')
        if body is not None:
            changes=[dict(path='docs/design.md',kind={'type':'add'},diff=body)]
            bridge.receive(dict(method='item/started',params=dict(**context,item=dict(type='fileChange',id='A',changes=changes))))
        bridge.receive(dict(id=7,method='item/fileChange/requestApproval',params=dict(**context,itemId='A')))
        return job,bridge,proc.stdin

    def test_large_diff_requires_exact_review(self):
        text='文'*9388+'<script>this_is_text()</script> 🐉'
        job,bridge,out=self.codex_patch(text)
        self.assertEqual(out.getvalue(),b'')
        listing=job.permissions.list()[0]
        self.assertNotIn('details',listing)
        args=dict(thread='sample',job=job.id,request=listing['id'])
        with self.assertRaises(ValueError):c.action('tool-details',dict(args,thread='elsewhere'))
        with self.assertRaises(ValueError):c.action('tool-decision',dict(args,allow=True))
        response=c.action('tool-details',args)
        self.assertEqual(json.loads(response['details'])['changes'][0]['diff'],text)
        self.assertEqual(len(response['details']),listing['length'])
        with self.assertRaises(ValueError):c.action('tool-decision',dict(args,allow=True,review='wrong'))
        c.action('tool-decision',dict(args,allow=True,review=response['review']))
        bridge.decisions()
        self.assertEqual(json.loads(out.getvalue())['result']['decision'],'accept')
        with self.assertRaises(ValueError):c.action('tool-details',args)
        self.assertFalse(job.permissions.issues)

    def test_missing_or_excessive_diff_is_explained(self):
        for text in (None,'a'*(2*1024*1024+1)):
            job,bridge,out=self.codex_patch(text)
            bridge.decisions()
            self.assertEqual(json.loads(out.getvalue())['result']['decision'],'decline')
            self.assertTrue(job.permissions.issues)
            self.assertIn('Asterhall blocked',job.permissions.issues[0])

    def test_large_decline(self):
        job,bridge,out=self.codex_patch('a'*20000)
        job.permissions.decide(job.permissions.list()[0]['id'],False)
        bridge.decisions()
        self.assertEqual(json.loads(out.getvalue())['result']['decision'],'decline')
        self.assertTrue(job.permissions.issues)

    def test_declined_or_expired_keeps_reply_and_flags_work(self):
        for action in ('deny','expire','allow'):
            def work(job,*args):
                p=job.permissions
                p.open(dict(id='b'*36,tool='File change',details='{"diff":"draft"}'))
                if action!='expire':p.decide('b'*36,action=='allow')
                p.close()
                return 'Useful partial result',''
            with patch.object(c.Job,'invoke',work):
                self.send([0])
                self.done()
            with c.database() as db:
                stage=db.execute('select stage from jobs order by rowid desc limit 1').fetchone()[0]
                post=json.loads(db.execute('select body from posts order by seq desc limit 1').fetchone()[0])
            self.assertIn('Useful partial result',post['text'])
            self.assertEqual(post['author'],0)
            ok=action=='allow'
            self.assertEqual(stage,'complete' if ok else 'needs_attention')
            self.assertEqual(alerts.inbox.events[0]['title'],'Work finished' if ok else 'Work needs attention')
            self.assertEqual(bool(alerts.inbox.events[0].get('attention')),not ok)

    def test_agent_reported_incomplete(self):
        with patch.object(c.Job,'invoke',return_value=('A deliverable is missing.\nASTERHALL_WORK_INCOMPLETE','')):
            self.send([0])
            self.done()
        self.assertEqual(alerts.inbox.events[0]['title'],'Work needs attention')
        reply=c.state()['posts'][-1]
        self.assertIn('Needs attention',reply['tag'])
        self.assertNotIn('ASTERHALL_WORK_INCOMPLETE',reply['text'])
        self.assertIn('deliverable',reply['text'])
