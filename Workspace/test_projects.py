"""Local project and profile checks, using disposable projects and simulated CLIs."""
from pathlib import Path
from unittest import TestCase,main
from unittest.mock import patch
import json
import tempfile
import sqlite3
import collab as c
import preferences
import test_parallel

class Catalog(TestCase):
    setUp=test_parallel.Tests.setUp
    stub=test_parallel.Tests.stub
    send=test_parallel.Tests.send
    done=test_parallel.Tests.done

    def create(self,**kw):
        return c.action('project',dict(dict(title='Garden',team=[0,3],theme='bloom'),**kw))['id']

    def test_dms(self):
        key=self.create()
        first=c.action('new',dict(title='One',member=0,project=key))['id']
        second=c.action('new',dict(title='Two',member=0))['id']
        self.assertNotEqual(first,second)
        self.send([],thread=first,text='First')
        self.send([],thread=second,text='Second')
        with self.assertRaises(ValueError):self.send([3],thread=first)
        c.action('move',{'thread':first,'from':key,'project':'Workbench','title':'Renamed'})
        posts=c.state()['posts']
        self.assertEqual([(p['thread'],p['text']) for p in posts],[(first,'First'),(second,'Second')])
        with self.assertRaises(ValueError):self.send([0],thread=first,project=key)

    def test_scoped_models(self):
        key=self.create()
        with self.assertRaises(ValueError):c.action('new',dict(title='Blocked',project=key,member=2))
        room=c.action('new',dict(title='General',project=key))['id']
        with self.assertRaises(ValueError):self.send([1],thread=room)
        option={'model':'deepseek-v4-pro','effort':'max'}
        c.action('settings',dict(project=key,agent=3,setting=option))
        seen=[]
        def fake(j,prompt,work):
            seen.append(j.settings)
            return 'OK',''
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send([3],thread=room,project=key,settings=[option]);self.done()
        self.send([3]);self.done()
        c.action('settings',dict(project=key,agent=3,inherit=True))
        self.send([3],thread=room,project=key);self.done()
        self.assertEqual(seen,[option,preferences.default(3),preferences.default(3)])

    def test_linked_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve()
            key=self.create(folder=str(p))
            self.assertEqual(list(p.iterdir()),[])
            with self.assertRaises(ValueError):self.create(folder=str(p))
            with self.assertRaises(ValueError):self.create(folder='relative')
            room=c.action('new',dict(title='Writers',project=key))['id']
            (p/'game.js').write_text('original')
            (p/'.git').mkdir()
            (p/'.env').write_text('test fixture')
            (p/'node_modules').mkdir()
            def fake(j,prompt,work):
                assert not (j.tree/'.env').exists() and not (j.tree/'.git').exists()
                if work:(j.tree/'game.js').write_text(str(j.agent))
                return 'Done',''
            self.stub(patch.object(c.Job,'invoke',fake))
            with self.assertRaises(ValueError):self.send([0,3],thread=room)
            self.send([0,3],thread=room,project=key)
            run=self.done()[0]['id']
            c.action('move',{'thread':room,'from':key,'project':'demo'})
            self.assertEqual(c.batch(run)[0].project,p)
            c.action('resolve',dict(batch=run,index=0,agent=3,confirmed=True))
            self.assertEqual((p/'game.js').read_text(),'3')
            self.assertFalse((self.project/'game.js').exists())
            self.assertEqual((p/'.env').read_text(),'test fixture')

    def test_protected_folders(self):
        for f in [self.project.parent,self.base,self.base.parent,Path.home(),self.base/'missing']:
            with self.assertRaises(ValueError):self.create(folder=str(f))
        with self.assertRaises(ValueError):self.create(team=[])
        with self.assertRaises(ValueError):self.create(cover='data:image/svg+xml;base64,broken')
        with self.assertRaises(ValueError):self.create(theme='invalid')

    def test_existing_chats(self):
        with c.database(True) as db:
            db.execute("insert into jobs values('test','sample',0,'complete','work',1,2,'item')")
            c.projects.setup(db,self.project.parent)
            c.projects.setup(db,self.project.parent)
            self.assertEqual(len(c.projects.catalog(db)),1)
            self.assertEqual(db.execute("select project from asterhall_job_roots where post='item'").fetchone()[0],'demo')

    def test_cli_memory(self):
        for i,flag in enumerate(['--ephemeral','--disable-slash-commands','--no-session-persistence']):
            self.assertNotIn(flag,c.command(i,True,[]))
        with patch.object(preferences,'memory_plugin',return_value='file:///memory/lib/index.js'):
            with preferences.arguments(3,dict(model='deepseek-v4-pro',effort='max')) as flags:
                path=Path(flags[1])
                data=json.loads(path.read_text())
                self.assertEqual(data[0]['config']['model'],'deepseek-v4-pro')
                self.assertEqual(data[0]['config']['provider'],'deepseek-account')
                self.assertEqual(data[0]['id'],'acp')
                self.assertEqual(data[-1]['insert'][0]['id'],'dsh-memory')
            self.assertFalse(path.exists())
        with patch.object(preferences,'memory_plugin',return_value='native'):
            with preferences.arguments(3,preferences.default(3)) as flags:
                patch_data=json.loads(Path(flags[1]).read_text())
                self.assertEqual(patch_data[0]['config'],dict(model='deepseek-flash',provider='deepseek-account'))
                self.assertTrue(all('insert' not in row for row in patch_data))

if __name__=='__main__':main()
