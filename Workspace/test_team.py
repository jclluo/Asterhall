"""Project memory, team mail, reply rounds and relays with scripted turns."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import archive
import collab as c
import packets
import parallel as par
import signals
import test_parallel
import themes

NAMES = c.NAMES


class Lines(unittest.TestCase):
    def test_extract(self):
        text = ('Done with the clock.\n\n::ask @' + NAMES[3] + ' | Can you board at 0.4 s?\n- ::decide | Keep the ferry moving\n'
                '```\n::fact | this is sample code\n```\n::answer #Q12 @' + NAMES[0] + ' | Yes | with a bar\n'
                '::handoff | Clock done; labels next\n::shout | not a verb\n::ask without a bar')
        clean, found = signals.extract(text)
        self.assertEqual([f['verb'] for f in found], ['ask', 'decide', 'answer', 'handoff'])
        self.assertEqual(found[0]['to'], 3)
        self.assertEqual((found[2]['ref'], found[2]['text'], found[2]['to']), (('Q', 12), 'Yes | with a bar', 0))
        self.assertIn('this is sample code', clean)
        self.assertIn('::shout', clean)
        self.assertIn('::ask without a bar', clean)
        self.assertNotIn('Keep the ferry', clean)

    def test_code_keeps_its_blank_lines(self):
        code = '```python\na = 1\n\n\n\nb = 2\n```'
        clean, found = signals.extract('One.\n\n\n\nTwo.\n\n::fact | Filed\n\n' + code + '\n\n\nThree.\n')
        self.assertEqual(clean, 'One.\n\nTwo.\n\n' + code + '\n\nThree.')
        self.assertEqual([f['text'] for f in found], ['Filed'])

    def test_recipients_and_limits(self):
        self.assertEqual(signals.recipient(' @all '), 'all')
        self.assertIsNone(signals.recipient(' @Nobody '))
        self.assertIsNone(signals.recipient(''))
        self.assertEqual(signals.recipient('@' + NAMES[1].upper()), 1)
        self.assertEqual(len(signals.extract('\n'.join(['::fact | x'] * 40))[1]), signals.LIMIT)
        self.assertLessEqual(len(signals.parse('::tell @all | ' + 'x' * 5000)['text']), signals.SIZE)

    def test_tokens_and_ranking(self):
        self.assertEqual(packets.tokens('abcd' * 10), 10)
        self.assertEqual(packets.tokens('你好世界'), 4)
        rows = ['船票价格在码头显示', '登船倒计时少于一秒', 'The map stays open']
        self.assertEqual(packets.rank('检查登船倒计时', rows, str)[0], rows[1])
        self.assertEqual(packets.rank('nothing shared', rows, str), [])


class Team(unittest.TestCase):
    stub = test_parallel.Tests.stub
    setUp = test_parallel.Tests.setUp
    send = test_parallel.Tests.send
    CARRY = dict(depth='standard', parts=list(packets.PARTS))

    def done(self):
        """A relay releases its last agent first and writes its closing note a moment later."""
        limit = time.monotonic() + 10
        while True:
            posts = test_parallel.Tests.done(self)
            closed = {p.get('quote') for p in posts if p['author'] == -2 and p.get('tag') == 'Relay'}
            if all(p['id'] in closed for p in posts if p.get('steps')):
                return posts
            self.assertLess(time.monotonic(), limit, 'The relay never closed.')
            time.sleep(.02)

    def simulate(self, reply):
        self.turns = []

        def invoke(job, prompt, work):
            self.turns.append((job.agent, work, str(prompt), job))
            out = reply(job, prompt, work)
            return out if isinstance(out, tuple) else (out, '')
        self.stub(patch.object(c.Job, 'invoke', invoke))

    def ask(self, agents, text='Request', **options):
        self.send(list(agents), **{**dict(mode='plan', parallel=False, text=text, carry=self.CARRY), **options})
        return self.done()

    def desk(self):
        return c.desk('demo')

    def record(self, **fields):
        return c.action('record', dict(project='demo', **fields))['record']

    def test_archive_reaches_a_new_conversation(self):
        self.simulate(lambda job, prompt, work: 'Ferry moves.\n::decide | Ferry never waits\n::fact | Boarding closes at zero seconds\n'
                      f'::task @{NAMES[1]} | Write dock labels\n::handoff | Rule agreed. Next: labels.' if job.agent == 0 else 'Fine')
        c.action('brief', dict(project='demo', goal='A calm ferry game', rules='No timers without sound-off cues', rev=0))
        posts = self.ask([0])
        reply = posts[-1]
        self.assertEqual(reply['text'], 'Ferry moves.')
        self.assertEqual([s['verb'] for s in reply['signals']], ['decide', 'fact', 'task', 'handoff'])
        desk = self.desk()
        decision = next(r for r in desk['records'] if r['kind'] == 'decision')
        self.assertEqual((decision['status'], decision['ref'], decision['author']), ('proposed', 'D1', 0))
        room = c.action('new', dict(title='Labels', project='demo'))['id']
        self.ask([1], 'Write the boarding labels', thread=room)
        prompt = self.turns[-1][2]
        for expected in ('A calm ferry game', 'No timers without', 'Proposed, not settled', 'Ferry never waits', 'T1 (to do',
                         'Boarding closes at zero', 'Rule agreed. Next: labels.'):
            self.assertIn(expected, prompt)
        self.record(id=decision['id'], rev=decision['rev'], kind='decision', title=decision['title'], status='accepted')
        self.ask([1], 'More', thread=room)
        self.assertIn('Decisions to follow\n- D1 Ferry never waits', self.turns[-1][2])
        # Without archive options the request stays as small as before.
        self.ask([1], 'Plain', thread=room, carry=None)
        self.assertNotIn('Project archive', self.turns[-1][2])
        self.assertNotIn('Team lines', self.turns[-1][2])

    def test_agent_changes_the_theme_when_asked(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(themes, 'STORE', Path(folder) / 'themes.json'):
            self.simulate(lambda job, prompt, work: 'Here you go.\n::theme | Rain Library')
            self.ask([0], 'Fix the clock')
            self.assertNotIn('::theme', self.turns[-1][2])
            themes.change(dict(do='undo'))
            reply = self.ask([0], '给 Asterhall 换个下雨的主题')[-1]
            self.assertIn('::theme', self.turns[-1][2])
            self.assertEqual((reply['text'], reply['signals'][0]['text'], reply['signals'][0]['done']), ('Here you go.', 'Rain Library', True))
            look = c.state(0)['look']
            self.assertEqual((look['theme']['id'], look['by']), ('rain-library', 0))
            direct = c.action('new', dict(title='Direct', member=1, project='demo'))['id']
            self.ask([1], 'A calmer color scheme, please', thread=direct)
            self.assertIn('::theme', self.turns[-1][2])
            self.assertEqual(c.state(0)['look']['by'], 1)
            # Plain chats carry no project archive. They can still change the look, and nothing else.
            themes.change(dict(do='undo'))
            self.simulate(lambda job, prompt, work: 'Done.\n::fact | Kept as text\n::theme | Polar Night')
            reply = self.ask([1], 'Dark theme with snow', thread=direct, carry=None)[-1]
            self.assertIn('::theme', self.turns[-1][2])
            self.assertEqual((reply['text'], [s['verb'] for s in reply['signals']]), ('Done.\n::fact | Kept as text', ['theme']))
            self.assertEqual(c.state(0)['look']['theme']['id'], 'polar-night')

    def test_archives_never_cross_projects_or_private_chats(self):
        self.simulate(lambda job, prompt, work: 'ok')
        with c.database(True) as db:
            db.execute("insert into asterhall_projects(id,title,folder,theme,team) values('other','Other',?,'frost','[0,1]')",
                       (str(self.project.parent / 'other'),))
            archive.add(db, 'other', 'fact', 'The secret dock is blue', author=0)
            dm = c.projects.new_thread(db, dict(title='Private', member=2, project='demo'), 1)['id']
            c.add(db, dm, dict(author=-1, text='The hidden dock number is seventeen'))
            c.add(db, 'sample', dict(author=-1, text='The public dock number is twelve'))
        room = c.action('new', dict(title='Fresh room', project='demo'))['id']
        self.ask([0], 'Which dock number is right?', thread=room)
        self.assertIn('twelve', self.turns[-1][2])
        self.assertNotIn('seventeen', self.turns[-1][2])
        self.assertNotIn('secret dock', self.turns[-1][2])
        self.ask([2], 'Which dock number is right?', thread=room)
        self.assertIn('seventeen', self.turns[-1][2])

    def test_budget_reports_what_was_left_out(self):
        self.simulate(lambda job, prompt, work: 'ok')
        with c.database(True) as db:
            for n in range(60):
                archive.add(db, 'demo', 'decision', f'Rule {n} ' + 'detail ' * 30, author=-1, status='accepted')
        args = dict(thread='sample', agents=[0], text='Hi', mode='plan')
        lean, deep = [c.action('briefing', dict(args, carry=dict(depth=d, parts=['decisions'])))['agents'][0] for d in ('lean', 'deep')]
        self.assertLess(lean['tokens'], deep['tokens'])
        self.assertGreater(lean['sections'][0]['dropped'], 0)
        self.assertEqual(lean['sections'][0]['count'] + lean['sections'][0]['dropped'], 60)
        self.assertLess(lean['sections'][0]['tokens'], 2500)
        self.assertFalse(c.state()['posts'])

    def test_question_wakes_a_teammate_and_returns(self):
        def reply(job, prompt, work):
            if job.agent == 0:
                return 'Thanks, closing at zero.' if 'Answer to your #Q1' in prompt else f'Draft.\n::ask @{NAMES[3]} | Board at 0.4 s?'
            self.assertIn('#Q1 ' + NAMES[0] + ' asks: Board at 0.4 s?', prompt)
            return 'Checked.\n::answer #Q1 | Yes until zero'
        self.simulate(reply)
        posts = self.ask([0], exchanges=2, onCall=[3])
        self.assertEqual([t[0] for t in self.turns], [0, 3, 0])
        self.assertFalse(any(t[1] for t in self.turns))
        self.assertEqual([p.get('wave') for p in posts[1:]], [None, 1, 2])
        row = self.desk()['mail'][0]
        self.assertEqual((row['stage'], row['answer'], row['answered_by'], row['returned']), ('answered', 'Yes until zero', 3, 1))
        # An answered question is never delivered twice.
        self.ask([0], 'Next topic')
        self.assertNotIn('Answer to your', self.turns[-1][2])

    def test_reply_rounds_are_bounded(self):
        self.simulate(lambda job, prompt, work: f'Hmm.\n::ask @{NAMES[1 - job.agent]} | And then what, {len(self.turns)}?')
        posts = self.ask([0, 1], exchanges=1)
        self.assertEqual(len(self.turns), 4)
        self.assertIn('Reply limit reached', posts[-1]['text'])
        self.assertGreater(c.state()['pulse']['demo']['asks'], 0)
        self.ask([0, 1])
        self.assertEqual(len(self.turns), 6)

    def test_plain_reply_to_one_question_counts_as_the_answer(self):
        self.simulate(lambda job, prompt, work: f'::ask @{NAMES[1]} | Ready?' if job.agent == 0 else 'Ready, all checks pass.')
        self.ask([0, 1], exchanges=1, id=c.uid())
        self.assertEqual(self.desk()['mail'][0]['answer'], 'Ready, all checks pass.')

    def test_unselected_teammates_wait_for_the_user(self):
        self.simulate(lambda job, prompt, work: f'::ask @{NAMES[2]} | Opinion?\n::ask | Which font?')
        self.ask([0], exchanges=3)
        self.assertEqual(len(self.turns), 1)
        mail = {m['recipient']: m for m in self.desk()['mail']}
        self.assertEqual(set(mail), {2, -1})
        self.assertEqual(c.state()['pulse']['demo']['mine'], 1)
        c.action('answer', dict(id=mail[-1]['id'], text='Use the brass one'))
        with self.assertRaises(ValueError):
            c.action('answer', dict(id=mail[-1]['id'], text='Again'))
        c.action('answer', dict(id=mail[2]['id'], close=True))
        self.ask([0], 'Go on')
        self.assertIn('Use the brass one', self.turns[-1][2])

    def test_stop_ends_reply_rounds(self):
        def reply(job, prompt, work):
            job.cancel.set()
            return f'::ask @{NAMES[1]} | Ready?'
        self.simulate(reply)
        self.ask([0], exchanges=2, onCall=[1])
        self.assertEqual(len(self.turns), 1)

    def test_solo_work_keeps_access_and_helper_stays_read_only(self):
        def reply(job, prompt, work):
            return 'No' if job.agent else 'Fixed' if 'Answer to your' in prompt else f'::ask @{NAMES[2]} | Safe?'
        self.simulate(reply)
        self.ask([0], mode='work', exchanges=2, onCall=[2])
        self.assertEqual([(t[0], t[1]) for t in self.turns], [(0, True), (2, False), (0, True)])

    def test_task_lifecycle(self):
        self.simulate(lambda job, prompt, work: 'Built.\n::done #T2 | Six checks pass')
        first = self.record(kind='task', title='Clock', status='done')
        task = self.record(kind='task', title='Labels', body='Both views', owner=1, depends=[first['id']])
        self.ask([1], mode='work', task=task['id'])
        prompt = self.turns[0][2]
        self.assertIn('Details: Both views', prompt)
        self.assertIn('Builds on T1', prompt)
        task = next(r for r in self.desk()['records'] if r['id'] == task['id'])
        self.assertEqual((task['status'], task['result']), ('review', 'Six checks pass'))
        with self.assertRaises(ValueError):
            self.record(id=first['id'], rev=first['rev'], kind='task', title='Clock', status='todo', depends=[task['id']])
        with self.assertRaises(ValueError):
            self.record(id=task['id'], rev=1, kind='task', title='Stale edit')

    def test_agents_cannot_close_tasks_or_accept_decisions(self):
        self.simulate(lambda job, prompt, work: '::decide | Ship it\n::done #T1 | all of it\n::done #T99 | nothing')
        self.record(kind='task', title='Clock')
        self.ask([0])
        self.assertEqual({r['kind']: r['status'] for r in self.desk()['records']}, {'decision': 'proposed', 'task': 'review'})

    def test_relay_runs_in_order_with_handoffs_and_a_fix(self):
        (self.project / 'log.txt').write_text('')

        def reply(job, prompt, work):
            log = self.project / 'log.txt'
            log.write_text(log.read_text() + str(job.agent))
            if job.agent == 0:
                return 'Fixed the edge.\n::answer #Q1 | Rounded up' if '#Q1' in prompt else 'Built it.\n::handoff | Clock in src. Check 0.4 s.'
            if job.agent == 2:
                self.assertIn('Built it.', prompt)
                return 'Looks right now.' if 'Rounded up' in prompt else f'Found one.\n::ask @{NAMES[0]} | Fix rounding'
            self.assertIn('Looks right now.', prompt)
            return 'Shipped notes.'
        self.simulate(reply)
        steps = [dict(agent=0, mode='work', brief='Build'), dict(agent=2, mode='plan', brief='Check'), dict(agent=1, mode='work', brief='Notes')]
        posts = self.ask([0, 2, 1], mode='work', relay=True, steps=steps, exchanges=2)
        self.assertEqual((self.project / 'log.txt').read_text(), '02021')
        self.assertEqual([t[1] for t in self.turns], [True, False, True, False, True])
        self.assertIn('Relay finished. 3 steps', posts[-1]['text'])
        self.assertEqual(posts[1]['tag'], 'Relay 1/3')

    def test_relay_stops_at_a_failed_step(self):
        self.simulate(lambda job, prompt, work: ('', 'Sign in first.') if job.agent == 2 else 'ok')
        steps = [dict(agent=i, mode='work') for i in (0, 2, 1)]
        posts = self.ask([0, 2, 1], mode='work', relay=True, steps=steps)
        self.assertEqual([t[0] for t in self.turns], [0, 2])
        self.assertIn(f'{NAMES[2]} did not finish step 2. Not started: {NAMES[1]}.', posts[-1]['text'])
        with c.database() as db:
            self.assertEqual([r[0] for r in db.execute('select stage from jobs order by rowid')], ['complete', 'error', 'skipped'])

    def test_relay_reserves_the_project(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        self.simulate(lambda job, prompt, work: gate.wait(5) and 'ok')
        self.send([0, 1], relay=True, parallel=False, carry=self.CARRY, steps=[dict(agent=i, mode='work') for i in (0, 1)])
        with self.assertRaises(ValueError):
            self.send([3], parallel=False)
        gate.set()
        self.done()

    def test_parallel_calls_back_a_finished_teammate(self):
        (self.project / 'a.txt').write_text('base')

        def reply(job, prompt, work):
            if not work:
                return 'Plan ' + str(job.agent)
            if job.agent == 1:
                if '#Q1' in prompt:
                    (job.tree / 'labels.txt').write_text('fixed')
                    return 'Labels fixed.\n::answer #Q1 | Updated labels.txt'
                return 'Labels done.'
            if 'Answer to your #Q1' in prompt:
                return 'All agreed.'
            time.sleep(.8)
            with (job.tree / par.OUTBOX).open('a', encoding='utf8') as f:
                f.write(f'::ask @{NAMES[1]} | Use “Last ferry” in labels.txt?\n')
            time.sleep(1.2)
            return 'Clock done.'
        self.simulate(reply)
        self.send([0, 1], exchanges=2, carry=self.CARRY)
        posts = self.done()
        self.assertEqual([t[0] for t in self.turns if t[1]], [0, 1, 1, 0])
        self.assertEqual((self.project / 'labels.txt').read_text(), 'fixed')
        live = next(p for p in posts if p['tag'] == 'Team update')
        self.assertEqual((live['signals'][0]['verb'], live['signals'][0]['to']), ('ask', 1))
        self.assertEqual(self.desk()['mail'][0]['answer'], 'Updated labels.txt')
        self.assertIn('All agreed.', [p['text'] for p in posts])

    def test_parallel_inbox_shows_personal_mail_first(self):
        (self.project / 'a.txt').write_text('base')
        seen = {}

        def reply(job, prompt, work):
            if not work:
                return f'Plan.\n::ask @{NAMES[1]} | Which colour?' if job.agent == 0 else 'Plan.'
            seen[job.agent] = (job.tree / par.INBOX).read_text(encoding='utf8')
            return '::answer #Q1 | Brass' if job.agent == 1 else 'Done'
        self.simulate(reply)
        self.send([0, 1], carry=self.CARRY)
        self.done()
        self.assertTrue(seen[1].startswith('WAITING FOR YOU\n- #Q1'))
        self.assertNotIn('WAITING FOR YOU', seen[0])

    def test_invalid_choices(self):
        self.simulate(lambda *args: 'ok')
        for bad in (dict(exchanges=9), dict(exchanges=1, carry=None), dict(onCall=[1]), dict(exchanges=1, onCall=[0]),
                    dict(carry=dict(depth='endless', parts=[])), dict(carry=dict(depth='lean', parts=['mail'])), dict(task='missing'),
                    dict(mode='work', relay=True, steps=[dict(agent=0, mode='work')])):
            with self.assertRaises(ValueError, msg=bad):
                self.ask([0], **bad)
        self.assertFalse(self.turns)


if __name__ == '__main__':
    unittest.main()
