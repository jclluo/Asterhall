"""Local reference routing and file safety. No native actions leave the test."""
import json
import os
import subprocess
import uuid
import unittest
from pathlib import Path
from unittest.mock import patch

import collab as c
import headless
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

    def test_team_lines_can_cite_files(self):
        name='docs/'+self.doc.name
        with c.database(True) as db:
            post=c.add(db,'sample',dict(author=0,text='Finished.',signals=[dict(verb='handoff',text=f'Next: read `{name}`')]))
        args=dict(post=post,thread='sample',ref=name,action='inspect')
        self.assertEqual(refs.handle(c,args)['path'],str(self.doc))
        with self.assertRaises(ValueError):refs.handle(c,dict(args,ref='docs/other.md'))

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


# Runs the message formatter from references.js without a page.
FORMAT = r"""
const fs=require('node:fs'),vm=require('node:vm');
const [language,icons,source]=['language.js','icons.js','references.js'].map(name=>fs.readFileSync(name,'utf8'));
const code='const phrases={},document={documentElement:{lang:"en"}};\n'+language+icons.split(/\r?\n/).find(x=>x.startsWith('const esc='))+"\nconst icon=()=>'';\n"+source.split('const filePreview=')[0]+
 '\nfor(const t of texts)out.push([postBlocks(t),postLead(t)]);';
const out=[];
vm.runInNewContext(code,{texts:JSON.parse(fs.readFileSync(0,'utf8')),out});
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(headless.NODE.is_file(), 'Node.js is not installed')
class Messages(unittest.TestCase):
    def format(self, *texts):
        run = subprocess.run([str(headless.NODE), '-e', FORMAT], input=json.dumps(texts).encode(), capture_output=True,
                             cwd=Path(__file__).parent, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.assertEqual(run.returncode, 0, run.stderr.decode('utf8', 'replace'))
        return json.loads(run.stdout)

    def test_code_block(self):
        (html, lead), = self.format('Fixed in `run`:\n\n```python\nif a < b:\n    x = "**no**"\n\n\nopen("slug.py")\n```\n\nDone.')
        self.assertEqual(html, '<p>Fixed in <code>run</code>:</p><div class="codeBlock"><span>python</span><pre><code>'
                               'if a &lt; b:\n    x = &quot;**no**&quot;\n\n\nopen(&quot;slug.py&quot;)</code></pre></div><p>Done.</p>')
        self.assertEqual(lead, 'Fixed in `run`: Done.')

    def test_fences(self):
        plain, tilde, nested, listed, unclosed, inline, hostile = [html for html, _ in self.format(
            'One.\n\nTwo.', '~~~\n```\n~~~', '````md\n```js\nlet a\n```\n````', '- Step:\n  ```\n  a\n    b\n  ```',
            'Start\n```\n<b>', '```one line``` stays inline', '```"><img src=x onerror=alert(1)>\n</code><script>\n```')]
        self.assertEqual(plain, '<p>One.\n\nTwo.</p>')
        self.assertIn('<code>```</code>', tilde)
        self.assertIn('<span>md</span><pre><code>```js\nlet a\n```</code>', nested)
        self.assertIn('<code>a\n  b</code>', listed)
        self.assertEqual(unclosed, '<p>Start</p><div class="codeBlock"><pre><code>&lt;b&gt;</code></pre></div>')
        self.assertNotIn('codeBlock', inline)
        self.assertNotIn('<img', hostile)
        self.assertNotIn('<script', hostile)

    def test_only_code(self):
        self.assertEqual(self.format('```\na\n```'), [['<div class="codeBlock"><pre><code>a</code></pre></div>', 'Code']])
