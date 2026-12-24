"""Offline installation and dictation tests."""
import json
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import asterhall
import profiles
import roster
import setup_asterhall


class Setup(unittest.TestCase):
    def test_default_bot(self):
        config = roster.read(setup_asterhall.HERE.parent / 'examples/default.json')
        self.assertEqual(config['owner'], 'You')
        bot, = config['bots']
        self.assertEqual(bot.pop('sprite'), 'bot')
        self.assertEqual(roster.validate(config)['bots'][0]['sprite'], 'bot')

    def test_portrait_is_local_to_known_agent(self):
        with tempfile.TemporaryDirectory() as base, patch.object(profiles, 'DATA', Path(base)):
            directory = Path(base) / 'portraits'
            directory.mkdir()
            file = directory / 'codex.png'
            file.write_bytes(b'not an image')
            self.assertIsNone(profiles.portrait('codex'))
            header = b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR'
            file.write_bytes(header + (224).to_bytes(4, 'big') + (240).to_bytes(4, 'big'))
            self.assertEqual(profiles.portrait('codex'), file)
            self.assertIsNone(profiles.portrait('../portraits/codex'))
            file.write_bytes(header + (4096).to_bytes(4, 'big') * 2)
            self.assertIsNone(profiles.portrait('codex'))

    def test_page_load_burst_is_queued(self):
        """A browser opens many connections at once. None may be refused while the server is busy."""
        server = asterhall.Server(('127.0.0.1', 0), asterhall.Workspace)
        waiting = []
        try:
            for _ in range(40):
                waiting.append(socket.create_connection(server.server_address, timeout=5))
            self.assertEqual(len(waiting), 40)
        finally:
            for connection in waiting:
                connection.close()
            server.server_close()

    def test_voice(self):
        pcm=b'\x04\x01'*8000
        with patch.object(asterhall,'load_model') as load:
            for language,detected in [('zh','zh'),(None,'zh'),('en','en'),(None,'ja')]:
                before='這個測試 🐳 Asterhall 2.0 請確認語音識別'
                expected='这个测试 🐳 Asterhall 2.0 请确认语音识别' if detected=='zh' else before
                load.return_value.transcribe.return_value=([SimpleNamespace(text=before)],SimpleNamespace(language=detected))
                for preview in (True,False):
                    self.assertEqual(asterhall.transcribe(pcm,language,preview),expected)

    def member(self,i):
        return dict(id='bot'+str(i),name='Agent '+str(i),role='Build',provider='claude' if i%2 else 'deepseek',
                    sprite='bot',tint='#98ef41')

    def test_validation(self):
        bot=self.member(0)
        for fields in [dict(provider='In valid'),dict(name='<b>'),dict(tint='blue'),dict(sprite='invalid'),
                       dict(eyes=['#ffffff']),dict(command='shell'),dict(id='2')]:
            with self.assertRaises(ValueError):roster.validate(dict(bots=[dict(bot,**fields)]))
        for bots in [[],[bot,bot],[bot,dict(self.member(1),alias=bot['name'])]]:
            with self.assertRaises(ValueError):roster.validate(dict(bots=bots))

    def test_clean_installation(self):
        with tempfile.TemporaryDirectory() as base:
            for count in [1,6]:
                path=Path(base)/str(count)
                config=dict(bots=[self.member(i) for i in range(count)])
                setup_asterhall.install(path,config,41874)
                with self.assertRaises(ValueError):setup_asterhall.install(path,config)
                self.assertFalse((path/'Workspace/legacy-roster.json').exists())
                script="""
from unittest.mock import patch
import collab as c
with patch.object(c.threading.Thread,'start'),patch.object(c.discovery,'scan',return_value=[{'installed':True}]*4):
    c.start()
    state=c.state()
    assert len(state['settings'])==COUNT and not state['projects'] and not state['posts']
    assert len(state['threads'])==COUNT+1
    assert state['models'][0][0]=='deepseek-flash' and state['roster'][0]['spriteIndex']==0
    assert state['roster'][0]['h'][2]=='#98ef41'
    if COUNT>1:
        assert state['settings'][5]['model']=='opus'
        assert state['models'][4]==state['models'][0]
    def fake(j,p,w):return 'Test',''
    with patch.object(c.discovery,'locate',return_value='fake'),patch.object(c.Job,'invoke',fake):
        with patch.object(c.threading.Thread,'start',lambda th:th.run()):
            c.action('send',dict(thread='general',text='Plan',id=c.uid(),mode='plan',agents=list(range(COUNT)),confirmed=True))
        assert len(c.state()['posts'])==COUNT+1
"""
                subprocess.run([sys.executable,'-B','-c',script.replace('COUNT',str(count))],check=True,cwd=path/'Workspace')
                db=sqlite3.connect(path/'AsterhallData/asterhall.sqlite')
                try:
                    with self.assertRaises(ValueError):roster.bind(db,[dict(self.member(0),id='new')])
                    roster.bind(db,config['bots']+[self.member(count)])
                finally:db.close()


class OneCommand(unittest.TestCase):
    """setup, skills and update, without starting a service or reading a real profile."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        found = [dict(engine=e, installed=e in ('Codex', 'Claude Code'), version='1.2.3' if e in ('Codex', 'Claude Code') else '')
                 for e in ('Codex', 'Antigravity', 'Claude Code', 'DeepSeek Harness')]
        for change in (patch.object(setup_asterhall.discovery, 'scan', return_value=found),
                       patch.object(setup_asterhall.discovery, 'program', return_value=None),
                       patch.object(setup_asterhall, 'discovery_browser', return_value='browser'),
                       patch.object(Path, 'home', return_value=self.home)):
            change.start()
            self.addCleanup(change.stop)

    def make(self, name='Asterhall', **options):
        return setup_asterhall.setup(self.home / name, open_it=False, **options)

    def test_setup_uses_the_providers_on_this_pc(self):
        result = setup_asterhall.setup(open_it=False)
        self.assertEqual(result['destination'], str(self.home / 'Asterhall'))
        self.assertEqual([a['provider'] for a in result['agents']], ['codex', 'claude'])
        self.assertEqual((result['installed'], result['missing']), (True, []))
        team = self.home / 'Asterhall/AsterhallData/roster.json'
        before = team.read_bytes()
        again = setup_asterhall.setup(open_it=False)
        self.assertFalse(again['installed'])
        self.assertEqual((again['url'], team.read_bytes()), (result['url'], before))

    def test_setup_with_chosen_agents(self):
        result = self.make(agents='claude:Iris, claude, deepseek')
        self.assertEqual([(a['name'], a['provider']) for a in result['agents']],
                         [('Iris', 'claude'), ('Reviewer 2', 'claude'), ('Tester', 'deepseek')])
        self.assertEqual(result['missing'], ['DeepSeek Harness'])
        for bad in ('unheard-of', ' , '):
            with self.assertRaises(ValueError):
                self.make('other', agents=bad)
        self.assertFalse((self.home / 'other').exists())

    def test_setup_leaves_foreign_folders_and_ports_alone(self):
        (self.home / 'taken').mkdir()
        with self.assertRaises(ValueError):
            self.make('taken')
        with socket.socket() as busy:
            busy.bind(('127.0.0.1', 0))
            busy.listen()
            port = busy.getsockname()[1]
            self.assertNotEqual(setup_asterhall.free_port(port), port)
            with self.assertRaises(ValueError):
                self.make('new', port=port)
        self.assertFalse((self.home / 'new').exists())

    def test_skills_are_saved_and_connected(self):
        self.make(port=setup_asterhall.free_port(43100))
        port = setup_asterhall.identify(self.home / 'Asterhall')
        setup_asterhall.save_skills(self.home / 'Asterhall', ['claude', 'codex'], [self.home / 'elsewhere/skills'])
        for home in ('.claude/skills', '.agents/skills', 'elsewhere/skills'):
            for name in setup_asterhall.SKILLS:
                self.assertTrue((self.home / home / name / 'SKILL.md').is_file())
                self.assertEqual(setup_asterhall.saved_port(self.home / home / name), port)
        for name in ('peer', 'theme'):
            script = self.home / f'.claude/skills/asterhall-{name}/scripts/asterhall_{name}.py'
            loaded = subprocess.run([sys.executable, '-I', '-c', f'import runpy;print(runpy.run_path({str(script)!r})["PORT"])'], capture_output=True, text=True)
            self.assertEqual(loaded.stdout.strip(), str(port), loaded.stderr)
        # Saving again is safe. Another installation or a foreign folder is not touched without a request.
        setup_asterhall.save_skills(self.home / 'Asterhall', ['claude'])
        self.make('Second', port=setup_asterhall.free_port(port + 1))
        with self.assertRaises(ValueError):
            setup_asterhall.save_skills(self.home / 'Second', ['claude'])
        self.assertEqual(setup_asterhall.saved_port(self.home / '.claude/skills/asterhall-peer'), port)
        setup_asterhall.save_skills(self.home / 'Second', ['claude'], replace=True)
        self.assertNotEqual(setup_asterhall.saved_port(self.home / '.claude/skills/asterhall-peer'), port)
        own = self.home / '.dsh/skills/asterhall-theme/SKILL.md'
        own.parent.mkdir(parents=True)
        own.write_text('mine', 'utf8')
        with self.assertRaises(ValueError):
            setup_asterhall.save_skills(self.home / 'Asterhall', ['deepseek'], replace=True)
        self.assertEqual(own.read_text('utf8'), 'mine')
        self.assertFalse((self.home / '.dsh/skills/asterhall-peer').exists())

    def test_older_saved_skills_are_recognized(self):
        script = self.home / 'old/scripts/asterhall_peer.py'
        script.parent.mkdir(parents=True)
        script.write_text('import json\nPORT=41999\n', 'utf8')
        self.assertEqual(setup_asterhall.saved_port(self.home / 'old'), 41999)

    def test_update_keeps_data_and_a_backup(self):
        self.make()
        folder = self.home / 'Asterhall'
        old = folder / 'Workspace/ui.css'
        old.write_text('old', 'utf8')
        (folder / 'AsterhallData/themes.json').write_text('{}', 'utf8')
        kept = {p: p.read_bytes() for p in (folder / 'AsterhallData').rglob('*') if p.is_file()}
        port = (folder / 'Workspace/asterhall-port.txt').read_bytes()
        result = setup_asterhall.update(folder)
        self.assertEqual((result['updated'], result['started']), (True, False))
        self.assertEqual(old.read_bytes(), (setup_asterhall.HERE / 'ui.css').read_bytes())
        self.assertEqual((folder / 'Workspace/asterhall-port.txt').read_bytes(), port)
        self.assertEqual({p: p.read_bytes() for p in kept}, kept)
        self.assertEqual((Path(result['backup']) / 'ui.css').read_text('utf8'), 'old')
        self.assertTrue((Path(result['backup']) / 'asterhall-before-update.sqlite').is_file())

    def test_failed_update_brings_the_old_version_back(self):
        self.make()
        folder = self.home / 'Asterhall'
        (folder / 'Workspace/ui.css').write_text('old', 'utf8')
        with patch.object(setup_asterhall, 'copy_database', side_effect=OSError('disk')), self.assertRaises(ValueError):
            setup_asterhall.update(folder)
        self.assertEqual((folder / 'Workspace/ui.css').read_text('utf8'), 'old')
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['AsterhallData', 'End Asterhall.bat', 'Projects', 'Start Asterhall.bat', 'Workspace'])

    def test_update_refuses_other_folders(self):
        (self.home / 'plain').mkdir()
        for folder in (self.home / 'plain', setup_asterhall.HERE.parent):
            with self.assertRaises(ValueError):
                setup_asterhall.update(folder)

    def test_every_release_file_is_listed(self):
        """A module missing from the installer or the public list would only fail on somebody else's PC."""
        listed = set(setup_asterhall.MODULES)
        page = (setup_asterhall.HERE / 'index.html').read_text('utf8')
        served = set(asterhall.FILES) - {'phrases.js'}
        linked = set(re.findall(r'(?:src|href)="([\w.-]+\.(?:js|css))"', page)) - {'phrases.js'}
        self.assertEqual(served - listed, set())
        self.assertEqual(linked - served, set())
        for file in setup_asterhall.HERE.glob('*.py'):
            if not file.name.startswith(('test_', 'demo')):
                self.assertIn(file.name, listed)
        public = (setup_asterhall.HERE.parent / '.gitignore').read_text('utf8').splitlines()
        for name in listed:
            if not name.endswith(('SKILL.md', 'openai.yaml')):
                self.assertIn('!/Workspace/' + name, public)
