"""Per-conversation behavior using disposable databases and simulated agent turns."""
import json
import unittest
from unittest.mock import patch

import collab as c
import peer
import test_parallel
import test_discussion
import test_peer


class ThreadGuides(unittest.TestCase):
    stub=test_parallel.Tests.stub
    setUp=test_parallel.Tests.setUp
    send=test_parallel.Tests.send
    done=test_parallel.Tests.done
    retry=test_discussion.Plans.retry
    payload=test_peer.TestPeer.payload
    decide=test_peer.TestPeer.decide

    def room(self,tid='sample'):
        return next(t for t in c.state()['threads'] if t['id']==tid)

    def edit(self,tid='sample',**changes):
        before=self.room(tid)
        return c.action('move',{'thread':tid,'from':before['project'],'project':before['project'],
                                'guideRev':before['guideRev'],**changes})

    def test_defaults_rename_and_remove(self):
        turns=[]
        def simulate(job,prompt,work):
            turns.append(prompt)
            return 'OK',''
        self.stub(patch.object(c.Job,'invoke',simulate))
        self.send([0],mode='plan')
        self.done()
        self.assertIn('"topic": "Sample studio"',turns[0])
        self.edit(title='Lettering',description='  Use calm language.\r\nTwo examples.  ')
        with c.database(True) as db:c.projects.setup(db,c.PROJECTS)
        self.assertEqual(self.room()['description'],'Use calm language.\nTwo examples.')
        self.send([0],history=False)
        self.done()
        self.assertIn(json.dumps(dict(topic='Lettering',description='Use calm language.\nTwo examples.')),turns[1])
        self.edit(topic='Bindings')
        self.edit(title='Covers and paper')
        self.send([0])
        self.done()
        self.assertIn('"topic": "Bindings"',turns[2])
        self.edit(topic='',description='  ')
        self.send([0],history=True)
        posts=self.done()
        self.assertIn('"topic": "Covers and paper"',turns[3])
        self.assertNotIn('Use calm language',turns[3])
        self.assertNotIn('Use calm language',json.dumps(posts))

    def test_dms_same_agent_same_name_and_project_are_separate(self):
        turns=[]
        def simulate(job,prompt,work):
            turns.append(prompt)
            return 'OK',''
        self.stub(patch.object(c.Job,'invoke',simulate))
        one,two=[c.action('new',dict(title='Design',member=2,project='demo',topic=name,
              description=tone))['id'] for name,tone in [('Poster layout','Quiet critique'),('Button styles','Fast critique')]]
        for tid in (one,two,one):
            self.send([2],thread=tid,history=True)
            self.done()
        for index in (0,2):
            self.assertIn('Quiet critique',turns[index])
            self.assertIn('Poster layout',turns[index])
            self.assertNotIn('Button styles',turns[index])
        self.assertNotIn('Quiet critique',turns[1])
        self.assertNotIn('Poster layout',turns[1])
        self.assertIn('Fast critique',turns[1])
        self.edit(one,project='Workbench')
        self.assertEqual(self.room(one)['description'],'Quiet critique')
        self.assertEqual(self.room(two)['description'],'Fast critique')

    def test_all_plan_rounds_and_failed_agent_retry(self):
        turns=[]
        def simulate(job,prompt,work):
            turns.append((job.turn,job.agent,prompt))
            if job.turn==2 and job.agent==1 and len([t for t in turns if t[:2]==(2,1)])==1:
                return '','Interrupted'
            return 'OK',''
        self.stub(patch.object(c.Job,'invoke',simulate))
        self.edit(topic='三轮检查',description='请用简体中文，先给结论。')
        self.send([0,1],mode='plan',maxRounds=3,history=False)
        self.done()
        c.action('retry-plan',self.retry())
        self.done()
        self.assertEqual(sorted(t[0] for t in turns),[1,1,2,2,2,3,3])
        for _,_,prompt in turns:
            self.assertEqual(prompt.count('请用简体中文，先给结论。'),1)
            self.assertEqual(prompt.count('三轮检查'),1)

    def test_parallel_coordination_and_implementation(self):
        turns=[]
        def simulate(job,prompt,work):
            turns.append((job.agent,work,prompt))
            return 'OK',''
        self.stub(patch.object(c.Job,'invoke',simulate))
        self.edit(description='Keep a measured tone.')
        self.send([0,2],history=False)
        self.done()
        self.assertEqual(sorted((i,w) for i,w,_ in turns),[(0,False),(0,True),(2,False),(2,True)])
        for _,_,prompt in turns:self.assertEqual(prompt.count('Keep a measured tone.'),1)

    def test_peer_review_reads_its_own_thread_only(self):
        turns=[]
        def simulate(job,prompt,work):
            turns.append(prompt)
            return 'OK',''
        self.stub(patch.object(c.Job,'invoke',simulate))
        self.edit(description='Source-only voice')
        source=self.payload()
        tid=peer.transport(source)['thread']
        self.decide(c.state()['peers'][0]['request'])
        self.done()
        self.edit(tid,description='Reviewer-only voice')
        peer.transport(self.payload(replyTo=source['receipt'],text='Review again',title=''))
        self.decide(c.state()['peers'][0]['request'])
        self.done()
        self.assertEqual(len(turns),2)
        self.assertIn('Reviewer-only voice',turns[1])
        self.assertNotIn('Source-only voice',''.join(turns))
        self.assertNotIn('Reviewer-only voice',turns[0])

    def test_invalid_or_stale_edits_roll_back(self):
        for data in (dict(topic='x'*161),dict(topic='x\ny'),dict(description='x'*4001),
                     dict(description=['bad']),dict(description='\0')):
            with self.assertRaises(ValueError):self.edit(title='Rejected',**data)
            with self.assertRaises(ValueError):c.action('new',dict(title='Rejected',**data))
        self.assertEqual(len(c.state()['threads']),1)
        self.assertEqual(self.room()['title'],'Sample studio')
        self.edit(description='Current guide')
        with self.assertRaises(ValueError):self.edit(guideRev=0,description='Old view')
        with self.assertRaises(ValueError):self.send([0],guideRev=0)
        self.assertFalse(c.RUNNING)
        self.assertEqual(self.room()['description'],'Current guide')
        with c.database(True) as db:db.execute("update threads set archived=1 where id='sample'")
        with self.assertRaises(ValueError):self.edit(description='Ignored')
