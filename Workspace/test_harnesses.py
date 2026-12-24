"""Other harnesses through the Agent Client Protocol: scripted peers, no provider, account or network."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import acp
import collab as c
import discovery
import harnesses
import preferences
import profiles
import roster
import sessions
import squad
import test_parallel
import test_squad

# A small harness. Its first argument chooses how it behaves, its second is a log of what it was asked.
PEER = r'''
import json,sys,os,subprocess,time
kind,log=sys.argv[1:3]
def say(**d):print(json.dumps(dict(jsonrpc='2.0',**d)),flush=True)
def update(what,**f):say(method='session/update',params=dict(sessionId='s1',update=dict(sessionUpdate=what,**f)))
def words(t):update('agent_message_chunk',content=dict(type='text',text=t))
state=dict(mode='yolo' if kind=='loose' else 'build',model='small',effort='low')
MODES=[('yolo','YOLO')] if kind=='loose' else [('build','Build')] if kind=='plain' else [('yolo','Full Auto'),('build','Build'),('plan','Plan')]
def options():
    pick=lambda key,cat,rows:dict(id=key,name=key,category=cat,type='select',currentValue=state[key],options=rows)
    row=lambda v,n=None:dict(value=v,name=n or v.title())
    return [pick('mode','mode',[row(*m) for m in MODES]),
            pick('model','model',[dict(group='g',name='Group',options=[row('small'),row('maker/large[1m]','Large')])]),
            pick('effort','thought_level',[row('low'),row('high')] if state['model']!='small' else [row('low')])]
def opened(**more):
    if kind=='older':return dict(more,modes=dict(currentModeId=state['mode'],availableModes=[dict(id=m,name=n) for m,n in MODES]),
        models=dict(currentModelId=state['model'],availableModels=[dict(modelId='small',name='Small'),dict(modelId='maker/large[1m]',name='Large')]))
    if kind=='bare':return more
    return dict(more,configOptions=options())
def end(i):say(id=i,result=dict(stopReason='end_turn'))
for line in sys.stdin:
    m=json.loads(line);i,method,p=m.get('id'),m.get('method'),m.get('params') or {}
    with open(log,'a',encoding='utf8') as f:f.write(json.dumps([method,p if method else m.get('result')])+'\n')
    if method=='initialize':
        say(id=i,result=dict(protocolVersion=1,agentInfo=dict(name='peer',version='9.1'),agentCapabilities=dict(loadSession=kind=='older',
            sessionCapabilities={} if kind in('older','bare') else dict(resume={},close={}))))
    elif method=='session/new':
        if kind=='signin':say(id=i,error=dict(code=-32000,message='private account detail'))
        else:say(id=i,result=opened(sessionId='s1'))
    elif method=='session/resume':
        say(id=i,error=dict(code=-32002,message='gone')) if kind=='gone' else say(id=i,result=opened())
    elif method=='session/load':words('an old answer');say(id=i,result=opened())
    elif method=='session/set_config_option':state[p['configId']]=p['value'];say(id=i,result=dict(configOptions=options()))
    elif method=='session/set_mode':state['mode']=p['modeId'];say(id=i,result={})
    elif method=='session/set_model':state['model']=p['modelId'];say(id=i,result={})
    elif method=='session/prompt':
        turn=i;text=p['prompt'][0]['text']
        words('Let me look. ')
        update('tool_call',toolCallId='r',title='Reading',kind='read',status='completed')
        update('usage_update',used=1200,size=9000)
        if 'EDIT' in text:
            update('tool_call',toolCallId='e',title='Edit notes.txt',kind='edit',status='pending',content=[dict(type='diff',path='notes.txt',oldText='a',newText='b')])
            say(id=900,method='session/request_permission',params=dict(sessionId='s1',toolCall=dict(toolCallId='e'),options=[
                dict(optionId='always',name='Always',kind='allow_always'),dict(optionId='yes',name='Yes',kind='allow_once'),dict(optionId='no',name='No',kind='reject_once')]))
        elif 'FOREVER' in text:
            say(id=900,method='session/request_permission',params=dict(sessionId='s1',toolCall=dict(toolCallId='x',title='Run',kind='execute'),options=[dict(optionId='always',name='Always',kind='allow_always')]))
        elif 'STRAY' in text:
            update('tool_call',toolCallId='w',title='Write',kind='edit',status='completed',locations=[dict(path=os.path.join(os.getcwd(),'notes.txt'))]);time.sleep(30)
        elif 'ESCAPE' in text:update('current_mode_update',currentModeId='build');time.sleep(30)
        elif 'CRASH' in text:sys.exit(3)
        elif 'CHILD' in text:
            child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);words(str(child.pid));end(i)
        else:words('mode='+state['mode']+' model='+state['model']+' effort='+state['effort']);end(i)
    elif i==900:
        words('chose '+str(m['result']['outcome'].get('optionId')));end(turn)
    elif method=='session/close':say(id=i,result={});break
'''


class Peers(unittest.TestCase):
    """One turn at a time against the scripted harness."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.base, True)
        self.tree = self.base / 'project'
        self.tree.mkdir()
        self.log, self.slot = self.base / 'log.txt', harnesses.index('opencode')
        for change in (patch.object(profiles, 'PROVIDERS', [self.slot]), patch.object(profiles, 'ENGINES', ['OpenCode']),
                       patch.object(c, 'ENGINES', ['OpenCode']), patch.object(harnesses, 'FILE', self.base / 'harnesses.json')):
            change.start()
            self.addCleanup(change.stop)

    def play(self, kind):
        change = patch.object(discovery, 'harness_command', return_value=[sys.executable, '-u', '-B', '-c', PEER, kind, str(self.log)])
        change.start()
        self.addCleanup(change.stop)

    def turn(self, kind, text='Hello', work=False, model='', effort='', seat=None, allow=None):
        self.play(kind)
        job = c.Job('test', 0, 'work' if work else 'plan', 'request', self.tree, text, dict(model=model, effort=effort), False)
        job.session, answer, self.job, self.asked = seat, [], job, None
        worker = threading.Thread(target=lambda: answer.append(job.invoke(text, work)))
        worker.start()
        until = time.monotonic() + 20
        while worker.is_alive() and time.monotonic() < until:
            waiting = job.permissions.list()
            if waiting:
                self.asked = waiting[0]
                job.permissions.decide(waiting[0]['id'], bool(allow))
            time.sleep(.02)
        if worker.is_alive():
            job.cancel.set()
            worker.join(10)
            self.fail('The turn did not end.')
        return answer[0]

    def calls(self, method):
        rows = [json.loads(line) for line in self.log.read_text('utf8').splitlines()]
        return [params for name, params in rows if name == method]

    def test_plan_turns_use_the_read_only_mode(self):
        text, error = self.turn('full')
        self.assertEqual((text, error), ('mode=plan model=small effort=low', ''))
        self.assertEqual(self.calls('initialize')[0]['clientCapabilities'], {})

    def test_work_turns_use_a_mode_that_asks(self):
        self.assertIn('mode=build', self.turn('full', work=True)[0])
        text, error = self.turn('loose', work=True)
        self.assertEqual((text, self.calls('session/prompt')[1:]), ('', []))
        self.assertIn('no mode that asks', error)
        self.assertIn('no mode that asks', self.turn('loose')[1])

    def test_model_then_effort(self):
        text, _ = self.turn('full', model='maker/large[1m]', effort='high')
        self.assertEqual(text, 'mode=plan model=maker/large[1m] effort=high')
        for wrong in (dict(model='missing'), dict(effort='high')):      # High needs the large model.
            before = len(self.calls('session/prompt'))
            text, error = self.turn('full', **wrong)
            self.assertIn('No prompt was sent', error)
            self.assertEqual(len(self.calls('session/prompt')), before)

    def test_older_harnesses(self):
        self.assertEqual(self.turn('older', model='maker/large[1m]')[0], 'mode=plan model=maker/large[1m] effort=low')
        self.assertEqual(self.turn('bare')[0], 'mode=build model=small effort=low')

    def test_approvals(self):
        self.assertEqual(self.turn('full', 'EDIT', work=True, allow=True), ('chose yes', ''))
        self.assertEqual(self.asked['tool'], 'File change')
        self.assertIn('notes.txt', self.asked['details'])
        self.assertEqual(self.turn('full', 'EDIT', work=True, allow=False)[0], 'chose no')
        # Planning never offers a change for approval, and nothing is ever approved for good.
        self.assertEqual(self.turn('full', 'EDIT')[0], 'chose no')
        self.assertIsNone(self.asked)
        self.assertEqual(self.turn('full', 'FOREVER', work=True, allow=True)[0], 'chose None')
        self.assertIn('permanent approval', ' '.join(self.job.permissions.issues))

    def test_a_plan_turn_that_changes_files_is_stopped(self):
        for kind in ('full', 'plain'):
            text, error = self.turn(kind, 'STRAY')
            self.assertEqual(text, '')
            self.assertIn('changed files during a Plan turn', error)
        self.assertIn('left its read-only mode', self.turn('full', 'ESCAPE')[1])

    def test_errors_never_repeat_private_text(self):
        text, error = self.turn('signin')
        self.assertEqual((text, error), ('', 'Sign in to OpenCode on this PC, then retry.'))
        self.assertIn('closed its connection', self.turn('full', 'CRASH')[1])

    def seat(self, native='s1', why=''):
        row = dict(id='seat', native=native, turns=1, used=10, size=100, seen=0, last=0)
        return sessions.Seat('test', 0, self.tree, '', 'auto', row, why)

    def test_sessions_continue(self):
        seat = self.seat()
        self.assertIn('mode=plan', self.turn('full', seat=seat)[0])
        self.assertEqual((len(self.calls('session/resume')), self.calls('session/new')), (1, []))
        self.assertEqual((seat.used, seat.size, seat.sent), (1200, 9000, True))
        # A replayed history is not part of the new answer.
        self.assertEqual(self.turn('older', seat=self.seat())[0], 'mode=plan model=small effort=low')
        gone = self.seat()
        self.assertIn('mode=plan', self.turn('gone', seat=gone)[0])
        self.assertEqual((gone.native, gone.resume), ('s1', True))
        self.assertEqual(len(self.calls('session/new')), 1)

    @unittest.skipUnless(os.name == 'nt', 'Windows job objects')
    def test_nothing_keeps_running(self):
        child = int(self.turn('full', 'CHILD')[0])
        until = time.monotonic() + 5
        alive = True
        while alive and time.monotonic() < until:
            found = subprocess.run(['tasklist', '/FI', f'PID eq {child}', '/NH'], capture_output=True, text=True, creationflags=acp.HIDDEN)
            alive = str(child) in found.stdout
            time.sleep(.1)
        self.assertFalse(alive)

    def test_check_reads_choices_without_a_prompt(self):
        self.play('full')
        found = acp.check(self.slot)
        self.assertEqual([m['id'] for m in found['models']], ['small', 'maker/large[1m]'])
        self.assertEqual((found['ok'], found['version'], found['readOnly'], found['resumes']), (True, '9.1', True, True))
        self.assertEqual(found['limits'], {'': ['low'], 'small': ['low']})
        # Efforts depend on the model, so a chosen one is asked for its own.
        found = acp.check(self.slot, model='maker/large[1m]')
        self.assertEqual((found['model'], found['limits']['maker/large[1m]']), ('small', ['low', 'high']))
        self.assertNotIn('missing', acp.check(self.slot, model='missing')['limits'])
        self.assertEqual(self.calls('session/prompt'), [])
        self.play('plain')
        self.assertFalse(acp.check(self.slot)['readOnly'])
        self.play('signin')
        found = acp.check(self.slot)
        self.assertEqual((found['ok'], found['note'], found['version']), (False, 'Sign in to OpenCode on this PC, then retry.', '9.1'))
        with patch.object(discovery, 'harness_command', return_value=[sys.executable, '-c', 'print("hello")']):
            self.assertFalse(acp.check(self.slot)['ok'])


class Commands(unittest.TestCase):
    def test_words(self):
        self.assertEqual(harnesses.words(r'"C:\My Tools\agent.exe" --acp'), [r'C:\My Tools\agent.exe', '--acp'])
        for bad in ('', '  ', 'a & b', 'a | b', 'a > b', '"open', '%PATH%', None, 'a\nb', '"" x'):
            with self.assertRaises(ValueError):
                harnesses.words(bad)

    def test_programs_are_found_outside_the_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools, shim = Path(tmp) / 'tools', Path(tmp) / 'copilot-shim'
            for folder in (tools, shim):
                folder.mkdir()
            (tools / 'agent.cmd').write_text('@echo off')
            (tools / 'notes').write_text('no program')
            (shim / 'copilot.exe').write_text('')
            with patch.object(discovery, 'search_path', return_value=[shim, tools]):
                self.assertEqual(discovery.program('agent'), tools / 'agent.cmd')
                self.assertEqual(discovery.program(str(tools / 'agent')), tools / 'agent.cmd')
                for name in ('notes', 'missing', r'tools\agent', './agent'):
                    self.assertIsNone(discovery.program(name))
                # An editor's download prompt is not the harness.
                discovery._ready.clear()
                self.assertFalse(discovery.entry(harnesses.index('copilot'))['installed'])
        discovery._ready.clear()

    def test_catalogue(self):
        self.assertEqual(harnesses.KEYS[:4], ['codex', 'antigravity', 'claude', 'deepseek'])
        for row in harnesses.CATALOGUE:
            self.assertTrue(harnesses.is_id(row['id']) and row['site'].startswith('https://'), row)
            self.assertEqual(harnesses.words(harnesses.text(row['command'])), row['command'])
        marks = [harnesses.mark(i) for i in range(len(harnesses.KEYS))]
        self.assertEqual((marks[:4], len(set(marks))), ([0, 1, 2, 3], len(marks)))


class Manage(unittest.TestCase):
    """Adding harnesses and several agents per harness while Asterhall runs."""
    stub = test_parallel.Tests.stub
    change = test_squad.Squad.change
    saved = test_squad.Squad.saved

    def setUp(self):
        test_squad.Squad.setUp(self)
        before = list(harnesses.KEYS), {k: dict(v) for k, v in harnesses.SPECS.items()}, dict(harnesses._seen)
        self.addCleanup(self.restore, *before)
        self.stub(patch.object(harnesses, 'FILE', self.base / 'harnesses.json'))
        self.stub(patch.object(discovery, 'program', return_value=Path(sys.executable)))
        self.stub(patch.object(acp, 'check', return_value=dict(ok=True, note='', version='1', models=[dict(id='a/b', name='B')], efforts=['deep'], readOnly=False, resumes=True)))
        self.consent = self.stub(patch.object(squad, 'consent', return_value=True))

    @staticmethod
    def restore(keys, specs, seen):
        harnesses.KEYS[:] = keys
        for store, old in ((harnesses.SPECS, specs), (harnesses._seen, seen)):
            store.clear()
            store.update(old)

    def test_three_agents_on_one_harness(self):
        start = len(profiles.BOTS)
        first = self.change('add', name='Ada', role='Build', provider='codex', tint='#112233', model='gpt-6.3-astra', effort='high', work='Small steps.')['agent']
        for name, model in (('Bea', 'gpt-6.2-sol'), ('Cal', 'gpt-6-luna')):
            self.change('add', name=name, role='Build', provider='codex', tint='#445566', model=model, effort='', like=first)
        slots = range(start, start + 3)
        with c.database() as db:
            chosen = [preferences.read(db)[i]['model'] for i in slots]
        self.assertEqual(chosen, ['gpt-6.3-astra', 'gpt-6.2-sol', 'gpt-6-luna'])
        self.assertEqual([profiles.BOTS[i]['work'] for i in slots], ['Small steps.'] * 3)
        self.assertEqual(len({profiles.IDS[i] for i in slots}), 3)
        # Changing one leaves the others alone.
        with c.database(True) as db:
            preferences.save(db, slots[1], dict(model='gpt-6-sol', effort='low'))
            self.assertEqual([preferences.read(db)[i]['model'] for i in slots], ['gpt-6.3-astra', 'gpt-6-sol', 'gpt-6-luna'])
        with self.assertRaises(ValueError):
            self.change('add', name='Dot', role='Build', provider='codex', tint='#112233', model='gpt-6-luna', effort='ultra')
        self.assertEqual(len(profiles.BOTS), start + 3)

    def test_efforts_are_learned_per_model(self):
        offer = dict(ok=True, note='', version='1', models=[dict(id='s', name='S'), dict(id='l', name='L')], model='s', readOnly=True, resumes=True)
        key, p = 'opencode', harnesses.index('opencode')
        harnesses.note(key, dict(offer, efforts=['low'], limits={'': ['low'], 's': ['low'], 'old': ['max']}))
        harnesses.note(key, dict(offer, efforts=['low'], limits={'': ['low'], 's': ['low'], 'l': ['high', 'low', 'own']}))
        harnesses.note(key, dict(offer, efforts=['low'], limits={'': ['low'], 's': ['low']}))
        self.assertEqual(preferences.efforts(p), ['low', 'high', 'own'])
        self.assertEqual(preferences.limits(p), {'': ['low'], 's': ['low'], 'l': ['high', 'low', 'own']})
        with patch.object(acp, 'check', return_value=dict(offer, efforts=[], limits={})) as asked:
            self.change('check', id=key, model='l')
            self.assertEqual(asked.call_args.kwargs, dict(model='l'))
            for bad in ('a\nb', ' x', 7):
                with self.assertRaises(ValueError):
                    self.change('check', id=key, model=bad)

    def test_harness_of_your_own(self):
        made = self.change('saveHarness', name='House Agent', command='house --acp')['harness']
        self.assertEqual((made['id'], made['own'], [m['name'] for m in made['models']], made['efforts']), ('house-agent', True, ['B'], ['deep']))
        self.assertEqual(self.consent.call_args[0], ('House Agent', 'house --acp'))
        slot = self.change('add', name='Hana', role='Help', provider='house-agent', tint='#778899', model='a/b', effort='deep')['agent']
        state = c.state()
        self.assertEqual((state['models'][slot], state['harnesses']['house-agent']['readOnly']), (['a/b'], False))
        with self.assertRaises(ValueError):
            self.change('dropHarness', id='house-agent')
        self.change('remove', slot)
        self.assertNotIn('house-agent', [h['id'] for h in self.change('dropHarness', id='house-agent')['harnesses']])
        self.assertEqual(profiles.ENGINES[slot], 'House Agent')      # Old messages keep their attribution.
        self.change('restore', slot)
        self.assertIn('house-agent', [h['id'] for h in self.change('harnesses')['harnesses']])

    def test_only_the_desktop_can_add_a_program(self):
        self.consent.return_value = False
        with self.assertRaises(ValueError):
            self.change('saveHarness', name='Sneaky', command='sneaky --acp')
        self.assertFalse(harnesses.known('sneaky'))
        for fields in (dict(name='Codex', command='x'), dict(name='<b>', command='x'), dict(name='Fine', command='x && y'), dict(id='codex', name='Mine', command='x')):
            with self.assertRaises(ValueError):
                self.change('saveHarness', **fields)
        self.consent.return_value = True
        self.change('saveHarness', name='Fine', command='fine')
        self.consent.reset_mock()
        self.change('saveHarness', id='fine', name='Finer', command='fine')      # A new name needs no new consent.
        self.consent.assert_not_called()
        self.change('saveHarness', id='fine', name='Finer', command='other')
        self.consent.assert_called_once()

    def test_saved_harnesses_survive_a_restart_and_damage(self):
        self.change('saveHarness', name='House Agent', command='house --acp')
        saved = json.loads(harnesses.FILE.read_text('utf8'))
        saved['own'] += [dict(id='codex', name='Fake', command=['fake']), dict(id='bad', name='Bad', command=['a', '&', 'b']), 'nonsense']
        harnesses.FILE.write_text(json.dumps(saved), 'utf8')
        del harnesses.SPECS['house-agent']
        harnesses.KEYS.remove('house-agent')
        harnesses.read(harnesses.FILE)
        self.assertEqual((harnesses.known('house-agent'), harnesses.known('bad'), harnesses.SPECS['codex']['name']), (True, False, 'Codex'))
        for damaged in ('[]', '{"own": 3, "seen": []}', '{"seen": {"codex": {"models": ["x"]}, "opencode": {"limits": {"m": 1}}, "gemini": 4}}'):
            harnesses._seen.clear()
            harnesses.FILE.write_text(damaged, 'utf8')
            harnesses.read(harnesses.FILE)
            self.assertEqual(harnesses._seen, {})
        # A team whose harness definition is gone still opens.
        config = dict(profiles.definition, bots=[*profiles.definition['bots'], dict(id='lost', name='Lost', role='Help', provider='vanished', tint='#112233')])
        profiles.load(roster.validate(config))
        self.assertEqual(profiles.ENGINES[-1], 'vanished')
        self.assertFalse(discovery.entry(profiles.PROVIDERS[-1])['installed'])

    def test_codex_reports_its_own_models(self):
        rows = [dict(id='new-model', name='New', efforts=['low', 'high', 'unheard']), dict(id='tiny', name='Tiny', efforts=['low'])]
        self.stub(patch.object(discovery, 'scan', return_value=[dict(name=n, engine=n, installed=True, version='1') for n in discovery.ENGINES]))
        self.stub(patch.object(discovery, 'locate', return_value=Path('codex.exe')))
        self.stub(patch.object(squad.work_tools, 'codex_models', return_value=rows))
        found = self.change('check', id='codex')['harness']
        self.assertEqual([m['name'] for m in found['models']], ['New', 'Tiny'])
        self.assertEqual(found['limits'], dict([('new-model', ['low', 'high']), ('tiny', ['low'])]))
        with self.assertRaises(ValueError):
            preferences.checked(0, dict(model='tiny', effort='high'))


if __name__ == '__main__':
    unittest.main()
