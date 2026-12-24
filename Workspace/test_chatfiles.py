"""Offline attachment transport, thread isolation and agent delivery."""
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import chatfiles
import collab as c
import test_parallel


class Uploads(unittest.TestCase):
    setUp=test_parallel.Tests.setUp
    stub=test_parallel.Tests.stub
    done=test_parallel.Tests.done

    def upload(self, files=(('手稿.md',b'sample'),), **options):
        body=dict(id=c.uid(), thread='sample', text='', mode='plan', agents=[], confirmed=True,
                  attachments=[dict(name=k,size=len(v)) for k,v in files])
        body.update(options)
        header=json.dumps(body,ensure_ascii=False).encode()
        blob=header+b''.join(v for k,v in files)
        return chatfiles.receive(io.BytesIO(blob), len(blob), len(header))

    def test_saved_only_retry_download_and_incremental_refresh(self):
        self.send_text()
        seq=c.state()['posts'][-1]['seq']
        payload,files=self.upload()
        for _ in range(2):c.action('send',payload,files)
        state=c.state(seq)
        self.assertEqual(len(state['posts']),1)
        self.assertEqual(len(state['peerFiles']),1)
        f=state['peerFiles'][0]
        self.assertEqual([f['id']],state['posts'][0]['files'])
        self.assertEqual(c.download(f['id'])[0].read_bytes(),b'sample')
        self.assertEqual(c.download(f['id'])[1],'手稿.md')
        self.assertEqual(len(list((self.base/'attachments').iterdir())),1)

    def send_text(self):
        c.action('send',dict(id=c.uid(),thread='sample',text='test',mode='plan',agents=[]))

    def test_validation_and_rollback(self):
        for name in ('../test','x:y','x/escape','.env','NUL.js','a.key','auth.json'):
            with self.assertRaises(ValueError):self.upload([(name,b'hello')])
        for files in ([], [('a',b'')], [('b',b'x')]*9):
            with self.assertRaises(ValueError):self.upload(files)
        with patch.object(chatfiles,'LIMIT',3), self.assertRaises(ValueError):self.upload()
        with self.assertRaises(ValueError):self.upload(attachments=[dict(name='f',size=10)])
        args,files=self.upload()
        with self.assertRaises(ValueError):c.action('send',dict(args,files=['att_test'],text='test'))
        with patch.object(c,'add',side_effect=ValueError),self.assertRaises(ValueError):
            c.action('send',args,files)
        self.assertFalse(c.state()['files'])
        self.assertFalse(list((self.base/'attachments').glob('*')))

    def capture(self):
        paths=[]
        def run(job,prompt,work,flags):
            if job.input_root:
                root=Path(job.input_root)
                data=[p.read_bytes() for p in sorted(root.glob('*/*'))]
                paths.append((job.agent,work,root,data,prompt))
            return 'done',''
        self.stub(patch.object(c.Job,'execute',run))
        return paths

    def test_parallel_independent_copies(self):
        paths=self.capture()
        args,files=self.upload([('ref.wav',b'1'),('ref.wav',b'2')],agents=[0,1,2,3],mode='work',parallel=True,text='check')
        c.action('send',args,files)
        self.done()
        self.assertEqual(len(paths),8)
        self.assertEqual(len({p[2] for p in paths}),8)
        for agent,work,folder,data,prompt in paths:
            self.assertFalse(folder.exists())
            self.assertEqual(data,[b'1',b'2'])
            self.assertIn('ref.wav',prompt)
        self.assertFalse(list(self.project.iterdir()))

    def test_rounds_retry_and_history(self):
        paths=self.capture()
        args,files=self.upload(agents=[1],maxRounds=2,text='check')
        with patch.object(c.Job,'execute',return_value=('','failed')):
            c.action('send',args,files)
            self.done()
        state=c.state()
        retry=state['retries'][0]
        c.action('retry-plan',dict(job=retry['job'],thread='sample',project='demo',
                                  confirmed=True,setting=state['settings'][1]))
        self.done()
        self.assertEqual(len(paths),2)
        c.action('send',dict(id=c.uid(),thread='sample',agents=[1],text='second',mode='plan',confirmed=True,history=True))
        self.done()
        self.assertEqual(len(paths),2)

    def test_tampering_rejected_before_provider(self):
        args,files=self.upload(agents=[0])
        with patch.object(c.Job,'execute',return_value=('','test')):
            c.action('send',args,files)
            self.done()
        aid=c.state()['files'][0]['id']
        c.download(aid)[0].write_bytes(b'change')
        job=c.Job('sample',0,'plan','sample',self.project,'',{},False)
        job.attachments=[aid]
        with patch.object(c.Job,'execute') as execute:
            for thread in ('sample','different'):
                job.thread=thread
                self.assertIn('attached files',job.invoke('test',False)[1])
            execute.assert_not_called()
