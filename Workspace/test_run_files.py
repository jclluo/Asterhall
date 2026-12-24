"""Isolated Work file and handoff tests. No model or user project required."""
import os
import time
import unittest
from unittest.mock import patch

import collab as c
import parallel
import references
import run_files
import test_parallel


class WorkFiles(unittest.TestCase):
    stub=test_parallel.Tests.stub
    setUp=test_parallel.Tests.setUp
    send=test_parallel.Tests.send
    done=test_parallel.Tests.done

    def copies(self):
        copies=parallel.Copies(self.base/'parallel'/c.uid(),self.project,[0,2,1])
        copies.prepare(lambda:False)
        return copies

    def test_handoff_does_not_merge_into_peer(self):
        copies=self.copies()
        src=copies.trees[0]
        (src/'sample.png').write_bytes(b'asset')
        (src/'data.json').write_text('{}')
        (src/parallel.OUTBOX).write_text("SHARE: data.json\n")
        copies.relay(c.NAMES,lambda *a:None)
        self.assertFalse(list(copies.trees[2].rglob('*.png')))
        copies.next_scan=0
        copies.relay(c.NAMES,lambda *a:None)
        self.assertFalse((self.project/'sample.png').exists())
        for i in [1,2]:
            dst=copies.trees[i]
            png,=dst.rglob('sample.png')
            data,=dst.rglob('data.json')
            self.assertIn(png.relative_to(dst).as_posix(),(dst/parallel.INBOX).read_text('utf8'))
            self.assertEqual(png.read_bytes(),b'asset')
            self.assertEqual(data.read_text(),'{}')
            self.assertFalse((dst/'sample.png').exists())
            self.assertFalse(parallel.files(dst,True))
            png.write_bytes(b'changed by recipient')
        self.assertEqual((src/'sample.png').read_bytes(),b'asset')
        copies.collect({},False)
        self.assertEqual([v['path'] for v in copies.changes],['data.json','sample.png'])
        copies.integrate()
        self.assertFalse((self.project/parallel.SHARED).exists())
        self.assertEqual((self.project/'sample.png').read_bytes(),b'asset')

    def test_reserved_paths_cannot_be_sent(self):
        copies=self.copies()
        for path in ('../private.jpg','C:/test.png','credentials.json','dir/.hidden.png',
                     'ASTERHALL-SHARED/a.png','ASTERHALL-OUTBOX.txt','bad:evil.png','script.js','token.json','fs-e12e34/d.png','scoped_dir123_900/test.png'):
            with self.subTest(path=path),self.assertRaises(parallel.Unsafe):
                copies.share(0,path,c.NAMES)
        (self.project/parallel.SHARED).mkdir()
        with self.assertRaises(parallel.Unsafe):parallel.files(self.project)
        p=copies.trees[0]/'one.png'
        p.write_bytes(b'file')
        os.link(p,copies.trees[0]/'two.png')
        with self.assertRaises(parallel.Unsafe):copies.share(0,'two.png',c.NAMES)

    def test_live_and_retained(self):
        seen=[]
        (self.project/'old.txt').write_text('existing')
        def fake(j,prompt,work):
            if not work:return ('Plan','')
            if j.agent==0:
                assert 'SHARE: ' in prompt
                (j.tree/'draft.md').write_text('first')
                (j.tree/'token.json').write_text('{}')
                (j.tree/'pair.txt').write_text('A')
                base=dict(thread=j.thread,run=j.request)
                live=run_files.listing(c,base)
                self.assertTrue(live['runs'][0]['active'])
                rows={i['asset']:i for i in live['files'] if i['agent']==0}
                self.assertEqual(set(rows),{'draft.md','pair.txt'})
                ref=dict(base,asset='draft.md',agent=0)
                self.assertEqual(references.handle(c,dict(ref,action='content'))['text'],'first')
                seen.append(ref)
                return 'Draft ready\nASTERHALL_WORK_INCOMPLETE',''
            (j.tree/'pair.txt').write_text('B')
            return 'Other',''
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send()
        posts=self.done()
        ref,=seen
        self.assertTrue(any(p.get('issues') and p.get('quote')==ref['run'] for p in posts))
        found=run_files.listing(c,ref)['files']
        self.assertEqual(sorted(i['state'] for i in found),['merged','saved','saved'])
        self.assertEqual(run_files.target(c,ref)[0],self.project/'draft.md')
        (self.project/'draft.md').write_text('newer revision')
        self.assertTrue(references.handle(c,dict(ref,action='inspect'))['saved'])
        self.assertEqual(references.handle(c,dict(ref,action='content'))['text'],'first')
        for field,value in [('agent',1),('thread','other'),('agent',3),('asset','../draft.md'),
                            ('run','..'),('asset','token.json')]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                run_files.target(c,{**ref,field:value})
        path=run_files.target(c,ref)[0]
        path.write_text('changed')
        with self.assertRaises(ValueError):run_files.target(c,ref)

    def test_single_work_excludes_older_files(self):
        old=self.project/'old.txt'
        old.write_text('old')
        os.utime(old,(1,1))
        def fake(j,prompt,work):
            time.sleep(.02)
            (j.tree/'new.md').write_text('output')
            return 'Done',''
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send([0])
        self.done()
        result=run_files.listing(c,dict(thread='sample'))
        self.assertEqual([f['asset'] for f in result['files']],['new.md'])
        with self.assertRaises(ValueError):
            run_files.target(c,dict(thread='sample',agent=0,run=result['run'],asset='old.txt'))

    def test_archive_media_download_and_scope(self):
        from io import BytesIO
        from types import SimpleNamespace
        def fake(j,prompt,work):
            if not work:return 'Plan',''
            (j.tree/'still.png').write_bytes(bytes([j.agent+1])*8)
            return 'Ready',''
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send()
        self.done()
        result=run_files.listing(c,dict(thread='sample'))
        self.assertEqual(len(result['files']),2)
        for agent in (0,1):
            ref=dict(thread='sample',run=result['run'],asset='still.png',agent=agent)
            info=references.handle(c,dict(ref,action='inspect'))
            self.assertTrue(info['saved'])
            self.assertFalse(info['canOpen'])
            key=references.handle(c,dict(ref,action='download'))['stream'].split('/')[-1]
            headers={}
            stream=SimpleNamespace(headers={},send_header=headers.__setitem__,
                 end_headers=lambda:None,send_response=lambda status:self.assertEqual(status,200),wfile=BytesIO())
            references.media(stream,c,key)
            self.assertEqual(headers['Content-Disposition'],'attachment')
            self.assertEqual(stream.wfile.getvalue(),bytes([agent+1])*8)
            with self.assertRaises(ValueError):references.handle(c,dict(ref,action='open'))

    def test_finished_inputs_reach_active_peer_before_integration(self):
        def fake(j,prompt,work):
            if not work:return 'Plan',''
            if j.agent==0:
                (j.tree/'design.png').write_bytes(b'final')
                return 'Ready',''
            deadline=time.monotonic()+7
            while time.monotonic()<deadline:
                paths=list(j.tree.glob('ASTERHALL-SHARED/*/design.png'))
                if paths and 'design.png' in (j.tree/parallel.INBOX).read_text('utf8'):
                    (j.tree/'deliverable.txt').write_bytes(paths[0].read_bytes())
                    return 'Finished',''
                time.sleep(.1)
            return 'Dependency missing\nASTERHALL_WORK_INCOMPLETE',''
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send()
        self.done()
        self.assertEqual((self.project/'deliverable.txt').read_bytes(),b'final')
        self.assertFalse((self.project/parallel.SHARED).exists())

    def test_work_interruption_keeps_recipient_without_automatic_replay(self):
        invoke=self.stub(patch.object(c.Job,'invoke',return_value=('', 'Connection ended.')))
        self.send([0])
        post=self.done()[-1]
        self.assertEqual(post['author'],-2)
        self.assertEqual(post['resumeAgent'],0)
        self.assertEqual(invoke.call_count,1)
        self.send([0],mode='plan')
        self.assertNotIn('resumeAgent',self.done()[-1])
