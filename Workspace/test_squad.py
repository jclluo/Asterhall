"""Adding, renaming, removing and restoring bots while Asterhall runs. No provider calls."""
import json
import unittest
from unittest.mock import patch

import archive
import collab as c
import packets
import peer
import profiles
import roster
import signals
import test_parallel
import test_team


class Squad(unittest.TestCase):
    stub = test_parallel.Tests.stub
    send = test_parallel.Tests.send
    done = test_parallel.Tests.done
    simulate = test_team.Team.simulate
    ask = test_team.Team.ask
    CARRY = test_team.Team.CARRY

    def setUp(self):
        test_parallel.Tests.setUp(self)
        before = profiles.definition
        self.addCleanup(profiles.load, before)
        self.stub(patch.object(profiles, 'CONFIG', self.base / 'roster.json'))
        self.names = [b['name'] for b in before['bots']]
        with c.database(True) as db:
            profiles.initialize(db)
            for i, name in enumerate(self.names):
                db.execute("insert into threads values(?,?,?,'Workbench',0,NULL,1)", ('dm' + str(i), name, i))

    def change(self, do, agent=None, **fields):
        return c.action('squad', dict(do=do, agent=agent, **fields))

    def saved(self):
        return json.loads((self.base / 'roster.json').read_text('utf8'))['bots']

    def test_rename_keeps_identity(self):
        old = self.names[1]
        self.simulate(lambda job, prompt, work: 'Noted.')
        self.ask([0, 1])
        identity = (profiles.IDS[1], profiles.PROVIDERS[1])
        self.change('edit', 1, name='Nova')
        self.assertEqual((profiles.IDS[1], profiles.PROVIDERS[1]), identity)
        self.assertEqual((self.saved()[1]['name'], self.saved()[1]['former']), ('Nova', [old]))
        # Lists that other modules imported follow without a restart.
        self.assertEqual(c.NAMES[1], 'Nova')
        self.assertEqual(packets.NAMES[1], 'Nova')
        # Team lines and local peer requests reach the same bot under either name.
        for word in ('Nova', old, old.upper(), profiles.IDS[1]):
            self.assertEqual(signals.recipient('@' + word), 1)
            self.assertEqual(peer.called(word), profiles.IDS[1])
        line = f'{old} is now Nova'
        self.ask([0], 'What did they say?')
        prompt = self.turns[-1][2]
        self.assertIn(line, prompt)
        self.assertIn('Teammates here: Nova', prompt)
        self.assertIn('Nova', prompt.split('Recent messages')[-1])
        self.ask([1], 'And you?')
        self.assertIn('You are Nova (', self.turns[-1][2])
        self.assertIn(line, self.turns[-1][2])

    def test_continued_session_learns_the_new_name(self):
        def reply(job, prompt, work):
            job.session.start()
            job.session.sent = True
            return 'Ready.'
        self.simulate(reply)
        self.ask([0])
        self.change('edit', 1, name='Nova')
        self.change('edit', 0, name='Atlas')
        self.ask([0], 'Go on')
        job = self.turns[-1][3]
        self.assertTrue(job.session.resume)
        self.assertIn('in this conversation as Atlas', job.prompt.delta)
        self.assertIn(f'{self.names[0]} is now Atlas; {self.names[1]} is now Nova', job.prompt.delta)
        self.assertLess(len(job.prompt.delta), len(job.prompt))

    def test_names_stay_unambiguous(self):
        self.change('edit', 1, name='Nova')
        for name in (self.names[2], self.names[1], profiles.IDS[2], 'nova', 'Everyone', 'T12', 'A|B', '<b>', '@you', 'x' * 25, '', ' a', None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.change('edit', 0, name=name)
        self.assertEqual(profiles.NAMES[0], self.names[0])
        # A bot may take one of its own earlier names, and drop names it no longer needs.
        self.change('edit', 1, name=self.names[1])
        self.assertEqual(self.saved()[1]['former'], ['Nova'])
        self.change('edit', 1, forget=['Nova'])
        self.assertNotIn('former', self.saved()[1])
        self.assertIsNone(signals.recipient('@Nova'))

    def test_direct_chats_follow_a_rename(self):
        with c.database(True) as db:
            c.projects.new_thread(db, dict(title='Private notes', member=1), 1)
        self.change('edit', 1, name='Nova')
        titles = {t['id'][:3]: t['title'] for t in c.state()['threads'] if t['member'] == 1}
        self.assertEqual(sorted(t['title'] for t in c.state()['threads'] if t['member'] == 1), ['Nova', 'Private notes'], titles)

    def test_add_appends_a_working_member(self):
        self.simulate(lambda job, prompt, work: 'Hello.')
        count, stamp = len(profiles.BOTS), profiles.STAMP
        made = self.change('add', name='小熊', role='Write release notes', provider='claude', tint='#88cc99', projects=['demo'])
        self.assertEqual(made['agent'], count)
        self.assertRegex(profiles.IDS[count], '^claude-bot')
        self.assertIn(count, next(p for p in made['projects'] if p['id'] == 'demo')['team'])
        state = c.state(1, stamp)
        self.assertEqual(state['roster'][count]['name'], '小熊')
        self.assertEqual(len(state['settings']), count + 1)
        self.assertNotIn('roster', c.state(1, state['rosterStamp']))
        self.assertTrue(any(t['id'] == f'dm{count}' for t in state['threads']))
        self.ask([count], 'Introduce yourself')
        self.assertIn('You are 小熊 (Claude Code)', self.turns[-1][2])
        # Outside the chosen projects the new bot has no access.
        with c.database(True) as db:
            db.execute("insert into asterhall_projects(id,title,folder,theme,team) values('other','Other','x','frost','[0]')")
            with self.assertRaises(ValueError):
                c.projects.allowed(c.projects.get(db, 'other'), count)
        for fields in (dict(provider='other'), dict(tint='red'), dict(role=''), dict(projects=['missing']), dict(projects='demo')):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.change('add', **{**dict(name='Extra', role='Help', provider='codex', tint='#112233'), **fields})
        self.assertEqual((len(profiles.BOTS), len(self.saved())), (count + 1, count + 1))

    def test_remove_and_bring_back(self):
        self.simulate(lambda job, prompt, work: f'::task @{self.names[1]} | Write labels' if job.agent == 0 else 'Fine.')
        self.ask([0, 1])
        task = next(r for r in c.desk('demo')['records'] if r['kind'] == 'task')
        self.change('remove', 1)
        self.assertEqual(profiles.NAMES[1], self.names[1])          # History keeps its author.
        self.assertNotIn(1, profiles.ACTIVE)
        self.assertNotIn(1, c.state()['projects'][0]['team'])
        for thread, agents in (('sample', [1]), ('dm1', [1])):
            with self.assertRaisesRegex(ValueError, 'removed'):
                self.send(agents, thread=thread, mode='plan', parallel=False)
        self.assertNotIn(profiles.IDS[1], peer.transport(dict(op='list'))['agents'])
        self.assertEqual(archive.names(1), self.names[1] + ' (removed)')
        # Its open task stays editable, and saving the project does not forget who was in it.
        c.action('record', dict(project='demo', id=task['id'], rev=task['rev'], kind='task', title='Labels', status='todo', owner=1))
        row = c.state()['projects'][0]
        c.action('project', dict(id='demo', rev=row['rev'], title='Demo', theme='frost', team=row['team'], settings={}))
        self.change('restore', 1)
        self.assertIn(1, c.state()['projects'][0]['team'])

    def test_removed_names_are_free(self):
        self.change('edit', 1, name='Nova')
        self.change('remove', 1)
        self.change('edit', 0, name='Nova')
        self.assertEqual(signals.recipient('@Nova'), 0)
        with self.assertRaises(ValueError):
            self.change('restore', 1)
        self.change('restore', 1, name='Vega')
        self.assertEqual((signals.recipient('@Nova'), signals.recipient('@Vega'), signals.recipient('@' + self.names[1])), (0, 1, 1))
        self.assertEqual(roster.validate(json.loads((self.base / 'roster.json').read_text('utf8')))['bots'][1]['name'], 'Vega')

    def test_busy_and_last_bots_stay(self):
        job = type('Job', (), dict(agent=1))()
        with patch.dict(c.RUNNING, dict(x=job)), self.assertRaisesRegex(ValueError, 'working'):
            self.change('remove', 1)
        with c.database(True) as db:
            db.execute("insert into asterhall_projects(id,title,folder,theme,team) values('solo','Solo','x','frost','[1]')")
        with self.assertRaisesRegex(ValueError, 'Solo'):
            self.change('remove', 1)
        self.change('remove', 0)
        self.change('remove', 2)
        self.change('remove', 3)
        with self.assertRaises(ValueError):
            self.change('remove', 1)
        self.assertEqual(profiles.ACTIVE, [1])

    def test_failed_save_changes_nothing(self):
        self.change('edit', 0, name='Atlas')
        before = (self.base / 'roster.json').read_bytes()
        real = roster.replace
        calls = []

        def fail_once(path, config):
            calls.append(config)
            if len(calls) == 1:
                raise OSError('disk full')
            real(path, config)
        with patch.object(roster, 'replace', fail_once), self.assertRaises(OSError):
            self.change('edit', 1, name='Nova')
        self.assertEqual((self.base / 'roster.json').read_bytes(), before)
        self.assertEqual(profiles.NAMES[1], self.names[1])
        self.assertEqual({t['title'] for t in c.state()['threads'] if t['id'] == 'dm1'}, {self.names[1]})


if __name__ == '__main__':
    unittest.main()
