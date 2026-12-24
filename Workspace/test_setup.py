"""Offline installation and dictation tests."""
import json
from pathlib import Path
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
        for fields in [dict(provider='invalid'),dict(name='<b>'),dict(tint='blue'),dict(sprite='invalid'),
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
