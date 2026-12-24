"""Asterhall regression tests. No account, provider call or existing database needed."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import collab as c
import parallel as par
import preferences as prefs
import discovery as d

def setup_store(db):
    with sqlite3.connect(db) as con:
        con.executescript("""
        CREATE TABLE threads(id TEXT PRIMARY KEY, title TEXT, member INTEGER, project TEXT, archived INTEGER, parent TEXT, created INTEGER);
        CREATE TABLE posts(seq INTEGER PRIMARY KEY, id TEXT UNIQUE, thread TEXT, body TEXT, created INTEGER);
        CREATE TABLE jobs(id TEXT PRIMARY KEY,thread TEXT,agent INTEGER,stage TEXT,mode TEXT,created INTEGER,ended INTEGER,post TEXT);
        CREATE TABLE receipts(id TEXT PRIMARY KEY,thread TEXT,created INTEGER);
        CREATE TABLE files(id TEXT,thread TEXT,name TEXT,size INTEGER,mime TEXT,sha TEXT);
        CREATE TABLE reviews(thread TEXT,mode TEXT,status TEXT,outcome TEXT,conclusion TEXT,created INTEGER);
        CREATE TABLE tasks(id TEXT,thread TEXT,requester TEXT,worker TEXT,brief TEXT);
        CREATE TABLE handoffs(id TEXT,status TEXT,post TEXT);
        CREATE TABLE origin(id TEXT);
        INSERT INTO threads VALUES ('sample','Sample studio',NULL,'demo',0,NULL,0);
        """)
        prefs.setup(con)
        c.peer.setup(con)
        projects=(Path(db).parent.parent if Path(db).parent.name=='AsterhallData' else Path(db).parent)/'Projects'
        c.projects.setup(con,projects)
        con.execute("insert into asterhall_projects(id,title,folder,theme,team) values('demo','Demo',?,'frost','[0,1,2,3]')",
                    (str((projects/'demo').resolve()),))

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.project=self.base/'Projects/demo'
        self.project.mkdir(parents=True)
        self.db=self.base/'sample.sqlite'
        setup_store(self.db)
        self.stub(patch.multiple(c,DATABASE=self.db,DATA=self.base,PROJECTS=self.project.parent))
        self.stub(patch.object(c,'availability',return_value=[]))
        self.stub(patch.object(d,'locate',return_value=Path('example.exe')))

    def stub(self,p):
        self.addCleanup(p.stop)
        return p.start()

    def send(self,agents=None,**options):
        args=dict(id=c.uid(),thread='sample',text='Implement',agents=[0,1] if agents is None else agents,
                  mode='work',confirmed=True,parallel=True)
        args.update(options)
        return c.action('send',args)

    def done(self):
        until=time.monotonic()+12
        while c.RUNNING and time.monotonic()<until:time.sleep(.06)
        self.assertFalse(c.RUNNING)
        return c.state()['posts']

    def test_multi(self):
        root=self.project
        for name in ('same','delete','external','reserved','single'):
            (root/name).write_text('base')
        barrier=threading.Barrier(4,timeout=6)
        inboxes=[]
        def fake(j,prompt,work):
            i=j.agent
            if not work:
                return ('My assignment '+str(i)+('\nFILE: reserved' if i==0 else '')),''
            assert j.tree!=root and 'My assignment 3' in prompt and 'special brief' in prompt
            barrier.wait()
            (j.tree/par.OUTBOX).write_text('from-'+str(i)+'\n',encoding='utf8')
            (j.tree/('new'+str(i))).write_text(str(i))
            (j.tree/'same').write_text(str(i))
            if i==0:
                (j.tree/'delete').unlink()
                (j.tree/'external').write_text('agent')
                (root/'external').write_text('external')
                (j.tree/'single').write_text('revised')
            if i==1:(j.tree/'reserved').write_text('wrong owner')
            for _ in range(35):
                if 'from-'+str((i+1)%4) in (j.tree/par.INBOX).read_text(encoding='utf8'):
                    inboxes.append(i);break
                time.sleep(.05)
            return 'Done '+str(i),''
        self.stub(patch.object(c.Job,'invoke',fake))
        rid=c.uid()
        self.send([0,1,2,3],briefs={'2':'special brief'},id=rid)
        self.send([0,1,2,3],id=rid)
        posts=self.done()
        self.assertEqual(len(inboxes),4)
        self.assertEqual(sum(p['tag']=='Team update' for p in posts),4)
        self.assertEqual(sum(p['tag']=='Parallel work' for p in posts),5)
        run=posts[0]['id']
        changes={e['path']:e for e in c.changes(run)['changes']}
        self.assertEqual(changes['same']['reason'],'Shared edit')
        self.assertEqual(changes['reserved']['reason'],'Different file owner')
        self.assertEqual(changes['external']['reason'],'Project changed')
        self.assertEqual(changes['delete']['reason'],'Deletion')
        self.assertEqual((root/'external').read_text(),'external')
        self.assertEqual((root/'same').read_text(),'base')
        self.assertEqual((root/'delete').read_text(),'base')
        self.assertEqual((root/'single').read_text(),'revised')
        self.assertEqual((self.base/'parallel'/run/str(changes['single']['index'])/'original').read_text(),'base')
        self.assertEqual(sorted(p.name for p in root.glob('new*')),['new0','new1','new2','new3'])
        idx=changes['same']['index']
        self.assertEqual(len(c.changes(run,idx)['variants']),4)
        req=dict(batch=run,index=idx,agent=2,confirmed=True)
        c.action('resolve',req)
        self.assertEqual((root/'same').read_text(),'2')
        with self.assertRaises(ValueError):c.action('resolve',req)
        req.update(index=changes['delete']['index'],agent=0)
        (root/'delete').write_text('edited later')
        with self.assertRaises(ValueError):c.action('resolve',req)
        self.assertEqual((root/'delete').read_text(),'edited later')
        c.action('resolve',{**req,'agent':-1})
        self.assertFalse((self.base/'parallel'/run/'work').exists())

    def test_stop_and_busy(self):
        event=threading.Event()
        def fake(j,prompt,work):
            if not work:return 'Ready',''
            (j.tree/'partial').write_text(str(j.agent))
            event.set()
            j.cancel.wait(.65)
            return 'done',''
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send()
        self.assertTrue(event.wait(5))
        with self.assertRaises(ValueError):self.send([3])
        c.action('stop',{'id':next(iter(c.RUNNING))})
        posts=self.done()
        self.assertFalse((self.project/'partial').exists())
        self.assertEqual(c.changes(posts[0]['id'])['changes'][0]['reason'],'Run stopped')

    def test_failed_plan(self):
        def fake(j,prompt,work):
            assert not work
            return '','failure'
        self.stub(patch.object(c.Job,'invoke',fake))
        self.send()
        self.assertTrue(any('before editing' in p['text'] for p in self.done()))

    def test_plan_solo_and_settings(self):
        calls=[]
        def fake(j,prompt,work):
            calls.append((work,j.agent,j.settings['model']))
            return 'done',''
        self.stub(patch.object(c.Job,'invoke',fake))
        with self.assertRaises(ValueError):self.send(parallel=False)
        with self.assertRaises(ValueError):self.send([0,1],thread='dm0')
        self.send(mode='plan');self.done()
        self.assertEqual(sorted(calls),[(False,0,''),(False,1,'')])
        c.action('settings',dict(agent=0,setting={'model':'gpt-6.3-astra','effort':'high'}))
        with self.assertRaises(ValueError):self.send([0],settings=[prefs.default(0)])
        self.send([0]);self.done()
        self.assertEqual(calls[-1],(True,0,'gpt-6.3-astra'))
        self.assertEqual(c.state()['settings'][0]['model'],'gpt-6.3-astra')

    def test_antigravity_acp_command(self):
        for work,mode in [(False,'plan'),(True,'accept-edits')]:
            opts=dict(model='gemini-4-argon-medium',effort='high')
            with prefs.arguments(1,opts) as flags:
                argv=c.command(1,work,flags)
            self.assertEqual(Path(argv[1]).name,'asterhall-acp.mjs')
            self.assertEqual(argv[2],'example.exe')
            self.assertNotIn('--print',argv)
            self.assertNotIn('--dangerously-skip-permissions',argv)
            for flag,value in [('--mode',mode),('--model',opts['model']),('--effort','high')]:
                self.assertEqual(argv[argv.index(flag)+1],value)

    def test_adapters(self):
        for i,model in enumerate(['gpt-6.3-astra','gemini-4-argon-medium','sonnet','deepseek-v4-pro']):
            with prefs.arguments(i,dict(model=model,effort='high')) as flags:
                cmd=c.command(i,True,flags)
                if i==3:
                    p=Path(cmd[cmd.index('--patch')+1])
                    self.assertIn('acp',cmd)
                    self.assertNotIn('headless',cmd)
                    self.assertEqual(json.loads(p.read_text())[0]['config']['provider'],'deepseek-account')
                    self.assertIn(model,p.read_text())
                elif i==0:
                    self.assertEqual(cmd[1:],['app-server','--listen','stdio://'])
                    self.assertIn(model,flags)
                    self.assertIn('high',' '.join(flags))
                else:
                    self.assertIn(model,cmd)
                    self.assertIn('high',' '.join(cmd))
        self.assertFalse(p.exists())
        for m,e in [('--evil',''),('a/b',''),('gpt-5.5','ultra'),('test','unknown')]:
            with self.assertRaises(ValueError):prefs.validate(0,dict(model=m,effort=e))

    def test_discovery_loss_and_return(self):
        p=self.base/'old.exe'
        q=self.base/'new.exe'
        p.write_text('old')
        with patch.object(d,'candidates',return_value=[q,p]),patch.object(d,'probe',side_effect=lambda i,path:path.read_text()):
            d.invalidate(0)
            self.assertEqual(d.find(0),(p,'old'))
            p.unlink()
            self.assertEqual(d.find(0),(None,''))
            p.write_text('1')
            self.assertEqual(d.find(0),(p,'1'))
            p.write_text('updated')
            self.assertEqual(d.find(0),(p,'updated'))
            q.write_text('new')
            self.assertEqual(d.find(0),(q,'new'))
        d.invalidate(0)

    def test_untrusted_paths(self):
        for path in ['../a','C:/a','a:stream','foo/CON','./a','a\\b','file.']:
            with self.assertRaises(ValueError):par.safe(self.project,path)
        (self.project/'tmp').write_text('data')
        os.link(self.project/'tmp',self.project/'hardlink')
        with self.assertRaises(ValueError):par.files(self.project)

    def test_assignments(self):
        claims={'a.js':{0,1},'b.js':{0,1},'c.js':{0}}
        owners=c.allocate(claims,{'1':'Handle c.js'},[0,1])
        self.assertEqual(owners['c.js'],1)
        self.assertEqual(owners['a.js'],0)
        self.assertEqual(owners,c.allocate(claims,{'1':'Handle c.js'},[1,0]))

    def test_update_monitor(self):
        # A background scan must replace stale UI status without an app restart.
        paths=[self.base/str(i) for i in range(4)]
        def detect(i,force):
            p=paths[i]
            return (p,p.read_text()) if p.is_file() else (None,'')
        with patch.object(d,'find',side_effect=detect),patch.object(d,'_status',{}),patch.object(d,'_next',0):
            with patch.object(d.time,'monotonic',return_value=50):
                self.assertFalse(d.scan()[2]['installed'])
            paths[2].write_text('3.1.0')
            with patch.object(d.time,'monotonic',return_value=56):
                self.assertEqual(d.scan()[2]['version'],'3.1.0')
            paths[2].write_text('3.1.1')
            with patch.object(d.time,'monotonic',return_value=62):
                self.assertEqual(d.scan()[2]['version'],'3.1.1')

    def test_long_windows_paths(self):
        source=self.project/('subfolder'*14)/('interface'*12)/'code.txt'
        source.parent.mkdir(parents=True)
        source.write_text('old')
        copies=par.Copies(self.base/'parallel'/c.uid(),self.project,[0,1])
        copies.prepare(lambda:False)
        target=copies.trees[1]/source.relative_to(self.project)
        target.write_text('saved')
        copies.collect({},False)
        copies.integrate()
        self.assertEqual(source.read_text(),'saved')
        copies.clean()

    def test_no_replay(self):
        from unittest.mock import MagicMock
        stub=MagicMock()
        stub.returncode=1
        stub.communicate.return_value=(b'',b'unknown error')
        started=self.stub(patch.object(c,'LAUNCH',side_effect=[FileNotFoundError(),stub]))
        job=c.Job('sample',0,'work','demo',self.project,'text',prefs.default(0),False)
        self.assertTrue(job.invoke('text',True)[1])
        self.assertEqual(started.call_count,2)

if __name__=='__main__':unittest.main()
