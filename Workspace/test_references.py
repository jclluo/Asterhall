"""Local reference routing and file safety. No native actions leave the test."""
import os
import uuid
import unittest
from unittest.mock import patch

import collab as c
import references as refs
import test_parallel


class References(unittest.TestCase):
    stub=test_parallel.Tests.stub

    def setUp(self):
        test_parallel.Tests.setUp(self)
        self.doc=self.project/'docs'/'测试 file (1).md'
        self.doc.parent.mkdir()
        self.doc.write_text('# Header\nSecond line',encoding='utf8')
        self.doc=self.doc.resolve()

    def cite(self,ref):
        with c.database(True) as db:
            post=c.add(db,'sample',dict(author=0,text=f'[Document]({ref})'))
        return dict(post=post,thread='sample',ref=ref,action='inspect')

    def test_resolve_project_paths(self):
        for path in ('docs/测试 file (1).md','./docs/测试%20file%20(1).md',
                     str(self.doc),self.doc.as_uri()):
            for suffix in (':2',':2:10','#L2','#L2-L3'):
                args=self.cite(path+suffix)
                meta=refs.handle(c,args)
                self.assertEqual(meta['path'],str(self.doc))
                self.assertEqual(meta['line'],2)
                self.assertIn('Second line',refs.handle(c,dict(args,action='content'))['text'])

    def test_project_only_and_message_scoped(self):
        args=self.cite('nothing.txt')
        for change in ({'thread':'elsewhere'}, {'post':'wrong'}, {'ref':'docs/'+self.doc.name}):
            with self.assertRaises(ValueError):refs.handle(c,dict(args,**change))
        for name in ('../outside.md','..%2Foutside.md','.git/config','docs/.env',
                     'secret.key','credentials.json','x/y.txt:stream','C:drive.txt',
                     r'\\host\share\file.md','file://remote/file.md','https://invalid/README.md',
                     'item/NUL.txt','file:///C:/Windows/win.ini','nested/../file.md'):
            with self.assertRaises(ValueError,msg=name):refs.handle(c,self.cite(name))

    def test_short_paths_with_explicit_base(self):
        folder=self.project/'film'
        (folder/'output').mkdir(parents=True)
        (folder/'output'/'take.mp4').write_bytes(b'test')
        (folder/'README.md').write_text('proper')
        (self.project/'README.md').write_text('different')
        (self.project/'assets'/'audio').mkdir(parents=True)
        (self.project/'assets'/'audio'/'cue.ogg').write_bytes(b'test')
        with c.database(True) as db:
            text='Music from `assets` named `cue.ogg`. In `film/` see output/take.mp4 and README.md'
            post=c.add(db,'sample',dict(author=0,text=text))
        args=dict(thread='sample',post=post,action='inspect')
        for short,relative in [('README.md','film/README.md'),('output/take.mp4','film/output/take.mp4'),('cue.ogg','assets/audio/cue.ogg'),('film/','film')]:
            self.assertEqual(refs.handle(c,dict(args,ref=short))['path'],str((self.project/relative).resolve()))
        (self.project/'assets'/'cue.ogg').write_bytes(b'test')
        with self.assertRaises(ValueError):refs.handle(c,dict(args,ref='cue.ogg'))

    def test_stream_range(self):
        self.assertEqual(refs.byte_range('bytes=200-399',500),(200,399))
        self.assertEqual(refs.byte_range('bytes=400-',500),(400,499))
        self.assertEqual(refs.byte_range('bytes=-50',500),(450,499))
        for h in ('bytes=590-600','bytes=5-3','bytes=-0','bytes=4-7,2-5'):
            with self.assertRaises(ValueError):refs.byte_range(h,500)
        with patch.dict(refs._streams,clear=True):
            (self.project/'take.mp4').write_bytes(b'abc')
            req=self.cite('take.mp4')
            uri=refs.handle(c,dict(req,action='stream'))['stream']
            self.assertTrue(uri.startswith('/api/reference-media/'))
            self.assertNotIn('take.mp4',uri)

    def test_no_redirects(self):
        alias=self.project/'alias.txt'
        os.link(self.doc,alias)
        with self.assertRaises(ValueError):refs.handle(c,self.cite(alias.name))

    def test_actions_are_explicit(self):
        args=self.cite('docs/'+self.doc.name)
        with patch.object(refs,'reveal') as reveal,patch.object(os,'startfile',create=True) as launch:
            refs.handle(c,args)
            refs.handle(c,dict(args,action='content'))
            reveal.assert_not_called()
            launch.assert_not_called()
            refs.handle(c,dict(args,action='reveal'))
            reveal.assert_called_once_with(self.doc)
            refs.handle(c,dict(args,action='open'))
            launch.assert_called_once_with(str(self.doc),'open')
            for name in ('program.exe','shortcut.lnk','install.ps1','install.cmd','file.js'):
                (self.project/name).write_text('inert text')
                script=self.cite(name)
                self.assertFalse(refs.handle(c,script)['canOpen'])
                with self.assertRaises(ValueError):refs.handle(c,dict(script,action='open'))
            self.assertEqual(launch.call_count,1)

    def test_binary_limits_and_missing(self):
        path=self.project/'image.png'
        args=self.cite(path.name)
        with self.assertRaisesRegex(ValueError,'not found'):refs.handle(c,args)
        path.write_bytes(b'binary data')
        self.assertEqual(refs.handle(c,dict(args,action='content')),path.read_bytes())
        with patch.object(refs,'MAX_BYTES',5):
            self.assertTrue(refs.handle(c,args)['limited'])
            with self.assertRaises(ValueError):refs.handle(c,dict(args,action='content'))

    def test_attachment_never_launches_a_blob(self):
        key='att_'+uuid.uuid4().hex
        with c.database(True) as db:
            post=c.add(db,'sample',dict(author=-1,text='attached',files=[key]))
            db.execute("insert into files values(?,?,?,?,?,?)",(key,'sample','test.txt',5,'text/plain',''))
        path=self.base/'attachments'/(key+'.blob')
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b'hello')
        args=dict(thread='sample',post=post,attachment=key,action='content')
        self.assertEqual(refs.handle(c,args)['text'],'hello')
        for action in ('reveal','open'):
            with self.assertRaises(ValueError):refs.handle(c,dict(args,action=action))
        with self.assertRaises(ValueError):refs.handle(c,dict(args,attachment='att_'+'0'*32))
