"""Taking back a message: what disappears, what stays, and what a continuing session is told."""
import json
import threading
import unittest
from unittest.mock import patch

import collab as c
import packets
import test_persist
import test_team

SECRET = 'eleven wrong lanterns'
ALL = dict(depth='standard', parts=list(packets.PARTS))


def act(post, back=False, thread='sample'):
    return c.action('take-back', dict(thread=thread, post=post, back=back))


def mine(text=SECRET):
    return next(p for p in c.state()['posts'] if p['author'] == -1 and p['text'] == text)['id']


def seen():
    """The conversation as the interface shows it."""
    data = c.state()
    gone = {i for row in data['withdrawn'] for i in row['posts']}
    return [p['text'] for p in data['posts'] if p['id'] not in gone]



class Withdrawn(unittest.TestCase):
    stub, setUp, send, done = (getattr(test_team.Team, k) for k in ('stub', 'setUp', 'send', 'done'))
    simulate, ask, CARRY = test_team.Team.simulate, test_team.Team.ask, test_team.Team.CARRY

    def scripted(self, *replies):
        """Agents that keep a native session. Records exactly what each turn sent."""
        self.sent = []

        def reply(job, prompt, work):
            job.session.start()
            job.session.sent = True
            self.sent.append(job.session.text(prompt))
            out = replies[min(len(self.sent), len(replies)) - 1]
            return out(job) if callable(out) else out
        self.simulate(reply)

    def test_a_finished_exchange_leaves_the_chat_and_every_new_packet(self):
        self.scripted('First reply', f'Reply about {SECRET}\n::decide | Paint {SECRET}\n::fact | Found {SECRET}\n'
                      f'::ask @{c.NAMES[1]} | Where are the {SECRET}?\n::handoff | Moved {SECRET}', 'Fine')
        self.ask([0], 'An earlier question')
        self.ask([0], SECRET)
        desk = str(c.desk('demo'))
        for part in ('Paint', 'Found', 'Where are the', 'Moved'):
            self.assertIn(f'{part} {SECRET}', desk)
        act(mine())
        self.assertEqual(seen(), ['An earlier question', 'First reply'])
        self.assertNotIn(SECRET, str(c.desk('demo')))
        data = c.state()
        self.assertNotIn(SECRET, str(data['mail']))
        self.assertEqual([data['pulse']['demo'][k] for k in ('proposed', 'facts', 'asks')], [0, 0, 0])
        # Another agent starts fresh. Its packet has the earlier exchange and nothing of this one.
        self.ask([1], 'What about the lanterns?')
        self.assertIn('First reply', self.sent[-1])
        self.assertNotIn(SECRET, self.sent[-1])
        # The words themselves are kept, and come back complete.
        act(mine(), back=True)
        self.assertIn(SECRET, ' '.join(seen()))
        desk = str(c.desk('demo'))
        for part in ('Paint', 'Found', 'Where are the', 'Moved'):
            self.assertIn(f'{part} {SECRET}', desk)
        self.assertEqual(c.state()['withdrawn'], [])

    def test_a_continuing_session_is_told_once(self):
        self.scripted('Reply')
        self.ask([0], SECRET)
        self.ask([1], 'Something else')
        act(mine())
        self.ask([0], 'Next')
        self.assertIn('You are continuing', self.sent[-1])
        self.assertIn('The user took back this message.', self.sent[-1])
        self.assertIn(json.dumps(SECRET), self.sent[-1])
        self.ask([0], 'After that')
        self.assertIn('You are continuing', self.sent[-1])
        self.assertNotIn(SECRET, self.sent[-1])
        act(mine(), back=True)
        self.ask([0], 'Once more')
        self.assertIn('put this message back', self.sent[-1])

    def test_a_session_that_never_read_it_is_not_told(self):
        self.scripted('Reply')
        self.ask([1], 'Hello')
        self.ask([0], SECRET)
        act(mine())
        self.ask([1], 'Anything new?')
        self.assertIn('You are continuing', self.sent[-1])
        self.assertNotIn(SECRET, self.sent[-1])
        self.assertNotIn('took back', self.sent[-1])

    def test_a_running_request_stops_and_its_late_reply_stays_hidden(self):
        started = threading.Event()

        def slow(job):
            started.set()
            job.cancel.wait(10)
            return f'Too late, {SECRET}'
        self.scripted(slow, 'Reply')
        self.send([0], mode='plan', parallel=False, text=SECRET, carry=ALL)
        started.wait(10)
        self.assertEqual(c.state()['jobs'][0]['post'], mine())
        act(mine())
        self.assertEqual(seen(), [])
        self.done()
        self.assertEqual(seen(), [])
        with c.database() as db:
            self.assertEqual([r[0] for r in db.execute('select stage from jobs')], ['stopped'])
        self.ask([0], 'Next')
        self.assertIn('The user took back this message.', self.sent[-1])
        self.assertEqual(seen(), ['Next', 'Reply'])

    def test_later_messages_and_edited_entries_stay(self):
        self.scripted(f'A plan\n::decide | Keep one clock\n::task | Draw {SECRET}', 'Follow-up reply')
        self.ask([0], SECRET)
        decision, task = (c.desk('demo')['records'][n] for n in (1, 0))
        if decision['kind'] != 'decision':
            decision, task = task, decision
        c.action('record', dict(project='demo', kind='decision', id=decision['id'], rev=decision['rev'], title=decision['title'], status='accepted'))
        reply = next(p for p in c.state()['posts'] if p['author'] == 0)
        self.ask([0], 'My follow-up', quote=reply['id'])
        act(mine())
        self.assertEqual(seen(), ['My follow-up', 'Follow-up reply'])
        self.assertEqual([r['title'] for r in c.desk('demo')['records']], ['Keep one clock'])
        with self.assertRaisesRegex(ValueError, 'taken back'):
            self.send([0], mode='plan', parallel=False, text='Again', quote=reply['id'])

    def test_an_entry_others_build_on_stays(self):
        self.scripted('Plan\n::task | Build the pier')
        self.ask([0], SECRET)
        first = c.desk('demo')['records'][0]
        c.action('record', dict(project='demo', kind='task', title='Paint the pier', depends=[first['id']]))
        act(mine())
        self.assertEqual({r['title'] for r in c.desk('demo')['records']}, {'Build the pier', 'Paint the pier'})

    def test_a_relay_stops_before_its_next_step(self):
        started = threading.Event()

        def slow(job):
            started.set()
            job.cancel.wait(10)
            return 'Done'
        self.scripted(slow)
        self.send([0, 1], text=SECRET, relay=True, parallel=False, carry=ALL, steps=[dict(agent=i, mode='work') for i in (0, 1)])
        started.wait(10)
        act(mine())
        self.done()
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(seen(), [])

    def test_a_failed_plan_is_not_offered_again(self):
        self.simulate(lambda job, prompt, work: ('', 'Failed'))
        self.ask([0], SECRET)
        self.assertEqual(len(c.state()['retries']), 1)
        act(mine())
        self.assertEqual(c.state()['retries'], [])

    def test_only_your_own_open_messages(self):
        self.scripted('Reply')
        self.ask([0], SECRET)
        reply = next(p for p in c.state()['posts'] if p['author'] == 0)
        for post, thread, back in ((reply['id'], 'sample', False), (mine(), 'other', False), ('missing', 'sample', False),
                                   (mine(), 'sample', True), (mine(), 'sample', None)):
            with self.assertRaises(ValueError):
                act(post, back, thread)
        act(mine())
        act(mine())                       # A second click changes nothing.
        with c.database(True) as db:
            db.execute("update threads set archived=1 where id='sample'")
        with self.assertRaisesRegex(ValueError, 'read-only'):
            act(mine(), True)

    def test_integration_is_not_interrupted(self):
        job = c.Job('sample', 0, 'work', 'x', self.project, '', dict(model='', effort=''), True)
        self.scripted('Reply')
        self.ask([0], SECRET)
        job.request, job.phase = mine(), 'Integrating'
        with patch.dict(c.RUNNING, {job.id: job}):
            with self.assertRaisesRegex(ValueError, 'Integration already started'):
                act(mine())
        self.assertFalse(job.cancel.is_set())
        self.assertIn(SECRET, seen())


class Running(unittest.TestCase):
    stub, setUp, settle, launch, wait, fingerprint = (
        getattr(test_persist.Persist, k) for k in ('stub', 'setUp', 'settle', 'launch', 'wait', 'fingerprint'))

    def test_a_persistent_run_stops_and_leaves_with_its_message(self):
        started = threading.Event()

        def invoke(job, prompt, work):
            started.set()
            job.cancel.wait(10)
            return 'Stopped', ''
        self.stub(patch.object(c.Job, 'invoke', invoke))
        run = self.launch()
        started.wait(10)
        act(run)
        self.wait()
        self.assertEqual(seen(), [])
        self.assertEqual(self.fingerprint(), self.before)
        act(run, back=True)
        self.assertIn('Write a story', seen())


if __name__ == '__main__':
    unittest.main()
