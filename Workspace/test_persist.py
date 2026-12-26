"""Persistent relay with scripted agents. No provider is contacted."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
import types
import unittest
import uuid
from unittest.mock import patch

import antigravity
import collab as c
import headless
import packets
import parallel as par
import persist
import run_files
import sessions
import test_parallel

NAMES = c.NAMES
GOOD = '::check | story.md has a title\n::check | The ending surprises\nWrite story.md first.'


def verdict(*states, advice='Keep going.'):
    return '\n'.join(f"::{'pass' if ok else 'fail'} #C{n} | story.md line {n}" for n, ok in enumerate(states, 1)) + '\n' + advice


# Behaves like Antigravity did in the first real run: the first request that is declined ends the turn without an answer.
STOPS = r"""
const fs=require('node:fs'),rl=require('node:readline').createInterface({input:process.stdin});
const send=v=>console.log(JSON.stringify({jsonrpc:'2.0',...v})),answer=(id,result={})=>send({id,result});
const log=v=>fs.appendFileSync(process.env.TRIAL_LOG,JSON.stringify(v)+'\n');
const modes={currentModeId:'default',availableModes:['default','plan','accept-edits'].map(id=>({id,name:id}))};
let waiting;
rl.on('line',line=>{
 const {id,method,params:p,result}=JSON.parse(line);
 if(method==='initialize')answer(id,{protocolVersion:1,agentCapabilities:{}});
 else if(method==='session/new'){const name='s'+Date.now()+process.pid;log({open:name});answer(id,{sessionId:name,modes,configOptions:[]})}
 else if(method==='session/resume'){log({resume:p.sessionId});answer(id,{modes,configOptions:[]})}
 else if(method==='session/prompt'){
  const text=p.prompt[0].text,say=t=>{send({method:'session/update',params:{sessionId:p.sessionId,update:{sessionUpdate:'agent_message_chunk',content:{type:'text',text:t}}}});answer(id,{stopReason:'end_turn'})};
  log({prompt:text});
  if(text.includes('First turn.'))return say('::check | story.md is complete\nWrite story.md.');
  if(text.includes('In this session you are the commander'))return say('::pass #C1 | story.md line 1');
  if(text.includes('stopped because'))return say('Finished in story.md.');
  fs.writeFileSync('story.md','# Title\n\nOne two three.\n');
  waiting=id;
  send({method:'session/request_permission',id:800,params:{sessionId:p.sessionId,toolCall:{toolCallId:'t1',title:'run_command',name:'run_command',
   rawInput:{CommandLine:'(Get-Content story.md) -split " "'}},options:[{optionId:'yes',kind:'allow_once'},{optionId:'no',kind:'reject_once'}]}});
 }else if(id===800){log({choice:result.outcome.optionId});answer(waiting,{stopReason:process.env.TRIAL_STOP})}
 else if(id!=null)answer(id);
});
"""


class Persist(unittest.TestCase):
    stub = test_parallel.Tests.stub

    def setUp(self):
        test_parallel.Tests.setUp(self)
        (self.project / 'notes.txt').write_text('base')
        (self.project / 'old.txt').write_text('old')
        self.addCleanup(self.settle)
        self.turns = []

    def settle(self):
        for run in list(persist.ACTIVE.values()):
            run.cancel.set()
        self.wait()

    def wait(self, seconds=20):
        until = time.monotonic() + seconds
        while (persist.ACTIVE or c.RUNNING) and time.monotonic() < until:
            time.sleep(.02)
        self.assertFalse(persist.ACTIVE)
        self.assertFalse(c.RUNNING)

    def fingerprint(self):
        return {p.relative_to(self.project).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.project.rglob('*') if p.is_file()}

    def script(self, reply):
        """reply(role, round, job, prompt, last) returns a text, or a text and an error."""
        def invoke(job, prompt, work):
            info = job.extra.get('persist')
            if not info:
                return reply(None, 0, job, str(prompt), False), ''
            job.session.start()
            sent, job.session.sent = job.session.text(prompt), True
            job.receipt, job.session.resume = packets.receipt(prompt, job.session), True
            last = job.loop == 'Last look'
            self.turns.append(dict(role=info['role'], round=info['round'], last=last, work=work, prompt=str(prompt), sent=sent, seat=job.session.key,
                                   agent=job.agent, label=job.loop))
            out = reply(info['role'], info['round'], job, str(prompt), last)
            return out if isinstance(out, tuple) else (out, '')
        self.stub(patch.object(c.Job, 'invoke', invoke))

    def launch(self, agents=(2, 1), rounds=3, checks=(), **extra):
        self.before = self.fingerprint()
        args = dict(id=c.uid(), thread='sample', text='Write a story', agents=list(agents), mode='work', confirmed=True, parallel=False, relay=True,
                    persist=dict(rounds=rounds, checks=list(checks)))
        c.action('send', {**args, **extra})
        with c.database() as db:
            return json.loads(db.execute('select body from asterhall_persist order by created desc, rowid desc limit 1').fetchone()[0])['id']

    def view(self, run):
        with c.database() as db:
            return next(v for v in persist.overview(db) if v['id'] == run)

    def finish(self, run):
        """Every ending leaves the project exactly as it was."""
        self.wait()
        self.assertEqual(self.fingerprint(), self.before)
        return self.view(run)

    def writes(self, passing):
        """The worker writes one line per round. The commander is satisfied from the given round on."""
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                (job.tree / 'story.md').write_text(f'draft {n}')
                return f'Round {n} written.'
            return GOOD if not n else verdict(True, n >= passing, advice=f'Advice after round {n}.')
        return reply

    # --- Passing
    def test_passes_in_the_first_round_and_waits_for_the_user(self):
        self.script(self.writes(1))
        run = self.launch()
        view = self.finish(run)
        self.assertEqual([t['label'] for t in self.turns], ['Checklist', 'Round 1 · Work', 'Round 1 · Check', 'Last look'])
        self.assertEqual([t['work'] for t in self.turns], [False, True, False, False])
        self.assertEqual((view['stage'], view['used'], view['cap'], view['files'], view['applied']), ('passed', 4, 8, 1, None))
        posts = c.state()['posts']
        self.assertEqual(posts[-1]['text'], 'Passed by the commander in round 1. 1 file waits as a draft. Your project has not changed.')
        self.assertNotIn('::pass', ''.join(p['text'] for p in posts))
        self.assertEqual(posts[3]['persist']['lines'][0], dict(verb='pass', number=1, text='story.md line 1'))
        with self.assertRaises(ValueError):
            c.action('persist', dict(run=run, do='use'))
        self.assertEqual(self.fingerprint(), self.before)
        self.assertEqual(c.action('persist', dict(run=run, do='use', confirmed=True)), dict(ok=True, files=1, held=0))
        self.assertEqual((self.project / 'story.md').read_text(), 'draft 1')
        self.assertEqual(self.view(run)['applied'], dict(files=1, held=0))
        with self.assertRaises(ValueError):
            c.action('persist', dict(run=run, do='use', confirmed=True))

    def test_keeps_going_without_another_click_until_it_passes(self):
        self.script(self.writes(4))
        run = self.launch(rounds=8)
        view = self.finish(run)
        self.assertEqual((view['stage'], view['round'], view['used']), ('passed', 4, 10))
        self.assertEqual([r['passed'] for r in view['log']], [1, 1, 1, 2, 2])
        worker = [t for t in self.turns if t['role'] == 'worker']
        self.assertIn('Write story.md first.', worker[0]['prompt'])
        self.assertIn('Advice after round 2.', worker[2]['prompt'])
        self.assertIn('C2 [fail] The ending surprises — story.md line 2', worker[2]['prompt'])
        commander = [t for t in self.turns if t['role'] == 'commander' and not t['last']]
        self.assertIn('- story.md (added)', commander[1]['prompt'])
        self.assertIn('- story.md (edited)', commander[2]['prompt'])
        # Each role keeps one session. The last look starts another and has not seen the earlier advice.
        self.assertEqual((len({t['seat'] for t in worker}), len({t['seat'] for t in commander})), (1, 1))
        last = self.turns[-1]
        self.assertNotIn(last['seat'], {t['seat'] for t in self.turns[:-1]})
        self.assertNotIn('Advice after round', last['prompt'])
        self.assertIn('C2 The ending surprises', last['prompt'])
        with c.database() as db:
            self.assertEqual(db.execute("select count(*) from asterhall_sessions where stage='open'").fetchone()[0], 0)

    def test_last_look_can_send_the_work_back(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                (job.tree / 'story.md').write_text(f'draft {n}')
                return 'Done.'
            return GOOD if not n else verdict(True, not last or n > 1, advice='The ending is a cliché.')
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['round'], [r['last'] for r in view['log']]), ('passed', 2, [False, True, False, True]))
        self.assertIn('The ending is a cliché.', [t for t in self.turns if t['role'] == 'worker'][1]['prompt'])

    def test_one_agent_takes_both_roles_in_separate_sessions(self):
        self.script(self.writes(2))
        view = self.finish(self.launch(agents=(1,)))
        self.assertEqual((view['stage'], {t['agent'] for t in self.turns}), ('passed', {1}))
        seats = {(t['role'], t['last']): t['seat'] for t in self.turns}
        self.assertEqual(len(set(seats.values())), 3)
        self.assertIn('You take both roles', self.turns[0]['prompt'])

    # --- Strictness
    def test_never_passes_and_stops_at_the_limit(self):
        self.script(self.writes(99))
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['round'], view['used'], view['files']), ('limit', 3, 7, 1))
        self.assertIn('Round limit reached. 1 file waits as a draft.', c.state()['posts'][-1]['text'])

    def test_a_failed_command_outweighs_a_pass(self):
        self.stub(patch.object(persist, 'consent', return_value=True))
        check = f'"{sys.executable}" -B -c "import pathlib,sys;pathlib.Path(\'made.txt\').write_text(\'x\');t=pathlib.Path(\'story.md\').read_text();print(\'saw\',t);sys.exit(t!=\'draft 2\')"'
        self.script(self.writes(1))
        view = self.finish(self.launch(checks=[check]))
        self.assertEqual((view['stage'], view['round']), ('passed', 2))
        self.assertIn('saw draft 1', [t for t in self.turns if t['round'] == 1 and t['role'] == 'commander'][0]['prompt'])
        self.assertIn('Exit code 1.', [t for t in self.turns if t['round'] == 2 and t['role'] == 'worker'][0]['prompt'])
        self.assertEqual(view['files'], 1)           # What the command created is not part of the draft.

    def test_unfounded_claims_and_missing_verdicts_do_not_pass(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                return 'Everything is finished and checked.'
            return GOOD if not n else '::pass #C1 | trust me\nLooks fine.'
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['reason'], [x['state'] for x in view['items']]),
                         ('stuck', 'Two rounds in a row changed nothing.', ['pass', 'open']))
        self.assertIn('No file changed in this round.', self.turns[2]['prompt'])
        self.assertIn('No files were changed.', c.state()['posts'][-1]['text'])

    def test_same_failures_call_for_another_approach_then_stop(self):
        self.script(self.writes(99))
        view = self.finish(self.launch(rounds=20))
        self.assertEqual((view['stage'], view['round'], view['reason']), ('stuck', 6, 'The same items failed 6 rounds in a row.'))
        told = [t['round'] for t in self.turns if 'choose a clearly different approach and say' in t['prompt']]
        self.assertEqual(told, [3, 4, 5, 6])

    def test_commander_cannot_edit_or_loosen_the_checklist(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                (job.tree / 'story.md').write_text(f'draft {n}')
                return 'Done.'
            (job.tree / 'story.md').write_text('meddled')
            return GOOD if not n else '::check | Anything goes\n' + verdict(True, True)
        self.script(reply)
        run = self.launch()
        view = self.finish(run)
        self.assertEqual([x['text'] for x in view['items']], ['story.md has a title', 'The ending surprises'])
        c.action('persist', dict(run=run, do='use', confirmed=True))
        self.assertEqual((self.project / 'story.md').read_text(), 'draft 1')

    # --- Trouble
    def test_broken_turn_is_repeated_from_the_save_point(self):
        seen = []

        def reply(role, n, job, prompt, last):
            if role == 'worker' and n == 2:
                seen.append(sorted(p.name for p in job.tree.iterdir()))
                if len(seen) == 1:
                    (job.tree / 'story.md').unlink()
                    (job.tree / 'junk.txt').write_text('half')
                    return '', 'The connection dropped.'
                self.assertIn('ended early: The connection dropped.', prompt)
                self.assertEqual((job.tree / 'story.md').read_text(), 'draft 1')
            return self.writes(2)(role, n, job, prompt, last)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual(seen, [['notes.txt', 'old.txt', 'story.md']] * 2)
        self.assertEqual((view['stage'], view['round'], view['used'], view['files']), ('passed', 2, 7, 1))

    def test_a_turn_that_breaks_twice_ends_the_run_with_the_last_complete_round(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker' and n == 2:
                (job.tree / 'story.md').write_text('half')
                return '', 'The connection dropped.'
            return self.writes(9)(role, n, job, prompt, last)
        self.script(reply)
        run = self.launch()
        view = self.finish(run)
        self.assertEqual((view['stage'], view['used'], view['files']), ('broken', 5, 1))
        self.assertIn(f'{NAMES[1]} could not finish a turn, even on the second try.', view['reason'])
        c.action('persist', dict(run=run, do='use', confirmed=True))
        self.assertEqual((self.project / 'story.md').read_text(), 'draft 1')

    def test_usage_limit_ends_the_run_without_a_repeat(self):
        def reply(role, n, job, prompt, last):
            if role == 'commander' and n == 1:
                return '', 'The provider reported a usage limit. Check the account before retrying.'
            return self.writes(1)(role, n, job, prompt, last)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], len(self.turns), view['files']), ('broken', 3, 1))
        self.assertIn('usage limit', view['reason'])

    def test_the_notification_says_what_waits(self):
        def told(count, settle=persist.Draft.settle):
            def reply(role, n, job, prompt, last):
                if role == 'worker':
                    for i in range(count):
                        (job.tree / f'new{i}.txt').write_text(f'{n}')
                    return 'Done.'
                return GOOD if not n else verdict(True, True)
            self.script(reply)
            rows = []
            inbox = types.SimpleNamespace(put=lambda *row, **rest: rows.append((*row[2:], rest['attention'])))
            with patch.object(c.alerts, 'inbox', inbox), patch.object(persist.Draft, 'settle', settle):
                self.finish(self.launch())
            return [row for row in rows if row[0].startswith('Persistent run')]
        name = NAMES[1]
        self.assertEqual(told(1), [('Persistent run passed', f'{name} · 1 file waits for your decision', False)])
        self.assertEqual(told(2), [('Persistent run passed', f'{name} · 2 files wait for your decision', False)])
        self.assertIn(f'{name} · No files were changed', told(0)[0])
        def fail(draft):
            raise OSError
        self.assertIn(f'{name} · The draft could not be prepared', told(1, settle=fail)[0])

    def test_verdicts_only_stand_for_the_round_they_judged(self):
        def reply(role, n, job, prompt, last):
            if role == 'commander' and n == 2:
                return '', 'The provider reported a usage limit.'
            return self.writes(9)(role, n, job, prompt, last)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['round'], view['files'], [x['state'] for x in view['items']]), (2, 1, ['open', 'open']))

    def test_a_reply_without_the_lines_gets_one_reminder(self):
        def reply(role, n, job, prompt, last):
            if role == 'commander' and not n and 'none of the required lines' not in prompt:
                return 'I would check the title and the ending.'
            return self.writes(1)(role, n, job, prompt, last)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['used']), ('passed', 5))
        self.script(lambda role, *rest: 'No lines here.')
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['used'], view['round']), ('broken', 2, 0))

    def test_repeats_come_out_of_the_same_turn_limit(self):
        breaks = []

        def reply(role, n, job, prompt, last):
            if role == 'worker' and 'ended early' not in prompt:
                breaks.append(n)
                return '', 'The connection dropped.'
            return self.writes(3)(role, n, job, prompt, last)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['used'], len(self.turns), view['cap']), (7, 7, 8))
        self.assertEqual((view['stage'], view['reason']), ('limit', 'Turn limit reached.'))

    def test_final_turn_doubles_as_the_last_look(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker' and n == 1 and 'ended early' not in prompt:
                return '', 'The connection dropped.'
            return self.writes(3)(role, n, job, prompt, last)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['used'], self.turns[-1]['label']), ('passed', 8, 'Last look'))

    # --- Ending early
    def test_stop_keeps_the_last_complete_round(self):
        reached, gate = threading.Event(), threading.Event()
        self.addCleanup(gate.set)

        def reply(role, n, job, prompt, last):
            if role == 'worker' and n == 2:
                (job.tree / 'story.md').write_text('half')
                reached.set()
                job.cancel.wait(5)
                return '', 'Run stopped or timed out.'
            return self.writes(9)(role, n, job, prompt, last)
        self.script(reply)
        run = self.launch()
        self.assertTrue(reached.wait(8))
        with self.assertRaises(ValueError):
            c.action('persist', dict(run=run, do='use', confirmed=True))
        with self.assertRaises(ValueError):
            c.action('move', dict(thread='sample', project='Workbench'))
        c.action('persist', dict(run=run, do='stop'))
        view = self.finish(run)
        self.assertEqual((view['stage'], view['reason'], view['files']), ('stopped', 'Stopped by you.', 1))
        self.assertEqual([x['state'] for x in view['items']], ['pass', 'fail'])
        c.action('persist', dict(run=run, do='use', confirmed=True))
        self.assertEqual((self.project / 'story.md').read_text(), 'draft 1')

    def test_time_limit(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                persist.ACTIVE[job.request].expire()
                return '', 'Run stopped or timed out.'
            return GOOD
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['reason']), ('limit', 'Time limit reached.'))

    def test_closing_asterhall_ends_the_run_after_the_current_turn(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                persist.drain()
            return self.writes(9)(role, n, job, prompt, last)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['reason'], len(self.turns), view['files']), ('stopped', 'Stopped because Asterhall is closing.', 2, 1))

    def test_restart_keeps_the_last_complete_round(self):
        reached, gate = threading.Event(), threading.Event()
        self.addCleanup(gate.set)

        def reply(role, n, job, prompt, last):
            if role == 'worker' and n == 2:
                (job.tree / 'story.md').write_text('half')
                reached.set()
                gate.wait(8)
                raise SystemExit
            return self.writes(9)(role, n, job, prompt, last)
        self.script(reply)
        run = self.launch()
        self.assertTrue(reached.wait(8))
        # What a new process finds: the record says running, and nothing is.
        live = persist.ACTIVE.pop(run)
        with c.LOCK:
            c.RUNNING.clear()
        persist.recover(c)
        view = self.view(run)
        self.assertEqual((view['stage'], view['reason'], view['files']), ('interrupted', 'Asterhall was closed during the run.', 1))
        self.assertEqual(self.fingerprint(), self.before)
        c.action('persist', dict(run=run, do='use', confirmed=True))
        self.assertEqual((self.project / 'story.md').read_text(), 'draft 1')
        with patch.object(persist, 'close'), patch.object(threading, 'excepthook'):
            live.cancel.set()
            gate.set()
            time.sleep(.2)

    # --- The draft
    def test_changes_the_user_made_meanwhile_and_deletions_are_held(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                (job.tree / 'story.md').write_text('draft')
                (job.tree / 'notes.txt').write_text('agent')
                (job.tree / 'old.txt').unlink()
                return 'Done.'
            return GOOD if not n else verdict(True, True)
        self.script(reply)
        run = self.launch()
        self.finish(run)
        (self.project / 'notes.txt').write_text('user')
        self.assertEqual(c.action('persist', dict(run=run, do='use', confirmed=True)), dict(ok=True, files=1, held=2))
        self.assertEqual({p.name: p.read_text() for p in self.project.iterdir()}, {'notes.txt': 'user', 'old.txt': 'old', 'story.md': 'draft'})
        self.assertEqual({x['path']: x['reason'] for x in c.changes(run)['changes'] if x['choice'] is None},
                         {'notes.txt': 'File changed or unavailable', 'old.txt': 'Deletion'})

    def test_save_points_restore_exactly(self):
        root = self.base / 'parallel' / 'x'
        root.parent.mkdir()
        (self.project / 'folder').mkdir()
        (self.project / 'folder' / 'a.txt').write_text('a')
        locked = self.project / 'locked.txt'
        locked.write_text('fixed')
        os.chmod(locked, 0o444)
        self.addCleanup(os.chmod, locked, 0o666)
        draft = persist.Draft(root, self.project, 1)
        draft.prepare(lambda: False)
        self.assertFalse((draft.tree / par.OUTBOX).exists())
        first = draft.save('0')
        (draft.tree / 'notes.txt').write_text('one')
        second = draft.save('1')
        self.assertEqual(persist.compare(first, second), [('notes.txt', 'edited')])
        (draft.tree / 'folder' / 'a.txt').unlink()
        (draft.tree / 'folder').rmdir()
        (draft.tree / 'folder').write_text('now a file')
        (draft.tree / 'old.txt').unlink()
        (draft.tree / 'old.txt').mkdir()
        (draft.tree / 'old.txt' / 'b.txt').write_text('b')
        draft.drop(draft.tree / 'locked.txt')
        self.assertEqual([k for _, k in persist.compare(second, draft.save('2'))], ['added', 'deleted', 'deleted', 'deleted', 'added'])
        draft.restore(second)
        self.assertEqual(persist.compare(second, draft.scan()), [])
        self.assertEqual(((draft.tree / 'notes.txt').read_text(), (draft.tree / 'old.txt').read_text(), (draft.tree / 'locked.txt').read_text()), ('one', 'old', 'fixed'))
        draft.restore(first)
        self.assertEqual(persist.compare(draft.baseline, draft.scan()), [])

    def test_files_of_a_run_come_from_its_copy(self):
        reached, gate = threading.Event(), threading.Event()
        self.addCleanup(gate.set)

        def reply(role, n, job, prompt, last):
            if role == 'commander' and n == 1:
                reached.set()
                gate.wait(5)
            return self.writes(1)(role, n, job, prompt, last)
        self.script(reply)
        run = self.launch()
        self.assertTrue(reached.wait(8))
        listing = lambda: [(f['asset'], f['agent'], f['state']) for f in run_files.listing(c, dict(thread='sample', run=run))['files']]
        self.assertEqual(listing(), [('story.md', 1, 'live')])
        # The commander can link to a file that only the draft has.
        found = run_files.from_message(c, 'sample', dict(quote=run, author=2), 'story.md:3')
        self.assertEqual((Path(found[0]).read_text(), found[2]), ('draft 1', 3))
        gate.set()
        self.finish(run)
        self.assertEqual(listing(), [('story.md', 1, 'saved')])

    # --- Sharing the workspace
    def test_agents_stay_free_between_their_turns(self):
        asked = threading.Event()

        def reply(role, n, job, prompt, last):
            if role is None:
                time.sleep(.6)
                return 'Quick answer.'
            if role == 'worker' and n == 1:
                # The commander is idle now, so a question to it starts at once and the run waits for it.
                c.action('send', dict(id=c.uid(), thread='dm', text='Quick question', agents=[2], mode='plan', confirmed=True))
                asked.set()
            return self.writes(1)(role, n, job, prompt, last)
        with c.database(True) as db:
            db.execute("insert into threads values('dm','Direct',2,'demo',0,NULL,0)")
        self.script(reply)
        run = self.launch()
        view = self.finish(run)
        self.assertTrue(asked.is_set())
        self.assertEqual(view['stage'], 'passed')
        with c.database() as db:
            rows = db.execute('select thread,created,ended from jobs order by rowid').fetchall()
        question = next(r for r in rows if r['thread'] == 'dm')
        self.assertGreaterEqual(rows[rows.index(question) + 1]['created'], question['ended'])

    def test_choices_are_checked_before_anything_starts(self):
        self.script(self.writes(1))
        for bad in (dict(persist=dict(rounds=5)), dict(persist=dict(rounds=True)), dict(persist=[]), dict(relay=False), dict(agents=[0, 1, 2]), dict(mode='plan'),
                    dict(persist=dict(rounds=3, checks=['a'] * 5)), dict(persist=dict(rounds=3, checks=['a\nb'])), dict(persist=dict(rounds=3, checks=[' '])),
                    dict(exchanges=1, carry=dict(depth='lean', parts=[])), dict(preparePush=True), dict(reviewer=0), dict(confirmed=False)):
            with self.assertRaises(ValueError, msg=bad):
                self.launch(**bad)
        self.assertFalse(self.turns)

    def test_preview_matches_what_the_first_turns_receive(self):
        with c.database(True) as db:
            c.mail.send(db, 'demo', 'sample', 0, 1, 'Unrelated question for the worker')
        carry = dict(depth='standard', parts=list(packets.PARTS))
        shown = c.action('briefing', dict(thread='sample', agents=[2, 1], text='Write a story', mode='work', relay=True, carry=carry, persist=dict(rounds=3)))['agents']
        self.script(self.writes(1))
        self.finish(self.launch(carry=carry))
        for row, turn in zip(shown, self.turns):
            self.assertEqual(row['agent'], turn['agent'])
            self.assertNotIn('mail', [s['key'] for s in row['sections']])
            self.assertNotIn('Unrelated question', turn['prompt'])

    def test_windows_asks_once_for_each_new_command(self):
        self.script(self.writes(1))
        with patch.object(persist, 'consent', return_value=False) as asked:
            with self.assertRaisesRegex(ValueError, 'declined'):
                self.launch(checks=['exit 0'])
        self.assertFalse(self.turns)
        with patch.object(persist, 'consent', return_value=True) as asked:
            self.finish(self.launch(checks=['exit 0']))
            self.finish(self.launch(checks=['exit 0', 'cd .']))
        self.assertEqual([x.args[1] for x in asked.call_args_list], [['exit 0'], ['cd .']])

    # --- Declined requests
    def test_an_agent_that_stops_when_refused_keeps_its_work(self):
        """The first real run, replayed through the real adapter with a local stand-in for the provider."""
        (self.project / 'acp').write_text(STOPS, encoding='utf8')
        self.stub(patch.object(c.discovery, 'locate', return_value=headless.NODE))
        for reason in ('cancelled', 'end_turn'):
            log = self.base / f'{reason}.jsonl'
            with self.subTest(reason=reason), patch.dict(os.environ, TRIAL_LOG=str(log), TRIAL_STOP=reason):
                run = self.launch(agents=(1,))
                view = self.finish(run)
                rows = [json.loads(x) for x in log.read_text('utf8').splitlines()]
                self.assertEqual((view['stage'], view['round'], view['files'], view['used']), ('passed', 1, 1, 5), view['reason'])
                self.assertEqual([x['choice'] for x in rows if 'choice' in x], ['no'])
                # The worker went on in its own session. The commander, the worker and the last look each opened one.
                self.assertEqual((len([x for x in rows if 'open' in x]), len([x for x in rows if 'resume' in x])), (3, 2))
                c.action('persist', dict(run=run, do='use', confirmed=True))
                self.assertIn('One two three.', (self.project / 'story.md').read_text())
                (self.project / 'story.md').unlink()

    def refuse(self, job, command='Get-ChildItem -Force'):
        """What Antigravity does: ask, hear no, and end the turn without a word."""
        job.permissions.open(dict(id=str(uuid.uuid4()), tool='run_command', details=json.dumps(dict(CommandLine=command))))
        self.assertIs(job.permissions.answers.get(timeout=1)['allow'], False)
        return '', antigravity.ERRORS['incomplete']

    def test_work_counts_even_if_the_worker_is_refused_twice(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                (job.tree / 'story.md').write_text('# Title\n\n' + 'word ' * (len(self.turns) * 10))
                return self.refuse(job, f'count {len(self.turns)}')
            return GOOD if not n else verdict(True, True)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['round'], view['used'], view['files']), ('passed', 1, 5, 1))
        first, again, check = self.turns[1:4]
        self.assertEqual(first['seat'], again['seat'])
        self.assertIn('declined this request: "count 2". Do not send it again', again['prompt'])
        self.assertIn('story.md: 20 words without headings, 21 words with headings, 3 lines', again['prompt'])
        self.assertIn('There is no report from the worker', check['prompt'])
        self.assertIn('["count 2", "count 3"]', check['prompt'])
        self.assertIn('story.md: 30 words without headings', check['prompt'])
        posts = [p for p in c.state()['posts'] if p.get('tag') == NAMES[1] + ' · error']
        self.assertEqual([p['text'] for p in posts], ['Stopped because a request was declined. Saved files were kept.'] * 2)

    def test_a_refused_worker_without_files_ends_the_run_with_the_cause(self):
        self.script(lambda role, n, job, prompt, last: self.refuse(job) if role == 'worker' else GOOD)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['reason'], view['used'], view['files']),
                         ('broken', f'{NAMES[1]} stopped because a request was declined.', 3, 0))
        self.assertIn('No files were changed.', c.state()['posts'][-1]['text'])

    def test_the_last_turn_goes_to_the_check_and_not_to_a_refused_worker(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                (job.tree / 'story.md').write_text(f'draft {len(self.turns)}')
                if n == 3 or len(self.turns) == 2:
                    return self.refuse(job)
                return 'Written.'
            return GOOD if not n else verdict(True, n == 3)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual([t['label'] for t in self.turns[-2:]], ['Round 3 · Work', 'Last look'])
        self.assertEqual((view['stage'], view['round'], view['used']), ('passed', 3, 8))

    def test_a_connection_that_drops_after_a_refusal_loses_nothing_saved_before_it(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                if len(self.turns) == 2:
                    (job.tree / 'story.md').write_text('whole')
                    return self.refuse(job)
                (job.tree / 'story.md').write_text('hal')
                return '', 'The connection dropped.'
            if n:
                self.assertEqual((job.tree / 'story.md').read_text(), 'whole')
            return GOOD if not n else verdict(True, True)
        self.script(reply)
        view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['files']), ('passed', 1))

    def test_a_refusal_the_agent_worked_around_is_not_blamed_for_a_dropped_connection(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker' and len(self.turns) == 2:
                (job.tree / 'story.md').write_text('half')
                self.refuse(job)
                return '', 'The connection dropped.'
            if role == 'worker':
                self.assertFalse((job.tree / 'story.md').exists())
                self.assertIn('ended early: The connection dropped.', prompt)
            return self.writes(1)(role, n, job, prompt, last)
        self.script(reply)
        self.assertEqual(self.finish(self.launch())['stage'], 'passed')
        self.assertNotEqual(self.turns[1]['seat'], self.turns[2]['seat'])

    def test_a_refused_commander_gets_one_more_try(self):
        for label in ('Checklist', 'Round 1 · Check', 'Last look'):
            failed = []

            def reply(role, n, job, prompt, last):
                if job.loop == label and not failed:
                    failed.append(1)
                    # The adapter turns down tools in a read-only turn itself, so only the message tells.
                    return '', antigravity.ERRORS['permission']
                if job.loop == label:
                    self.assertIn('Do the whole turn by reading only.', prompt)
                return self.writes(1)(role, n, job, prompt, last)
            with self.subTest(label=label):
                self.script(reply)
                view = self.finish(self.launch())
                self.assertEqual((view['stage'], view['used']), ('passed', 5))

    def test_stop_and_restart_keep_what_a_refused_worker_had_saved(self):
        for how in ('stop', 'restart'):
            reached, gate = threading.Event(), threading.Event()
            self.addCleanup(gate.set)
            self.turns.clear()

            def reply(role, n, job, prompt, last):
                if role != 'worker':
                    return GOOD
                if len(self.turns) == 2:
                    (job.tree / 'story.md').write_text('whole')
                    return self.refuse(job)
                (job.tree / 'story.md').write_text('hal')
                reached.set()
                while not job.cancel.wait(.02) and not gate.is_set():
                    pass
                return '', 'Run stopped or timed out.'
            with self.subTest(how=how):
                self.script(reply)
                run = self.launch()
                self.assertTrue(reached.wait(8))
                if how == 'stop':
                    c.action('persist', dict(run=run, do='stop'))
                    view = self.finish(run)
                else:
                    live = persist.ACTIVE.pop(run)
                    with c.LOCK:
                        c.RUNNING.clear()
                    persist.recover(c)
                    view = self.view(run)
                    with patch.object(persist, 'close'):
                        live.cancel.set()
                        time.sleep(.2)
                self.assertEqual((view['files'], [x['state'] for x in view['items']]), (1, ['open', 'open']))
                self.assertIn('1 file waits as a draft. Unfinished files from the last turn were discarded. Your project has not changed.',
                              next(p['text'] for p in reversed(c.state()['posts']) if p.get('tag') == 'Relay'))
                c.action('persist', dict(run=run, do='use', confirmed=True))
                self.assertEqual((self.project / 'story.md').read_text(), 'whole')
                (self.project / 'story.md').unlink()

    def test_discarded_files_are_never_called_no_change(self):
        rows = []

        def reply(role, n, job, prompt, last):
            if role == 'worker':
                (job.tree / 'story.md').write_text('half')
                return '', 'The connection dropped.'
            return GOOD
        self.script(reply)
        with patch.object(c.alerts, 'inbox', types.SimpleNamespace(put=lambda *row, **rest: rows.append(row))):
            view = self.finish(self.launch())
        self.assertEqual((view['stage'], view['files']), ('broken', 0))
        text = c.state()['posts'][-1]['text']
        self.assertIn('Unfinished files from the last turn were discarded. Your project has not changed.', text)
        self.assertNotIn('No files were changed', text)
        self.assertEqual(rows[-1][3], f'{NAMES[1]} · Unfinished files were discarded')

    def test_both_roles_know_that_there_is_no_terminal(self):
        self.script(self.writes(1))
        self.finish(self.launch())
        for turn in self.turns:
            self.assertIn('There is no terminal in this run.', turn['prompt'])
        self.turns.clear()
        self.stub(patch.object(persist, 'consent', return_value=True))
        self.finish(self.launch(checks=['exit 0']))
        self.assertIn('The only commands you may run are exactly these: exit 0.', self.turns[1]['prompt'])
        self.assertIn('The only commands it may run are exactly these: exit 0.', self.turns[2]['prompt'])
        self.assertNotIn('There is no terminal', self.turns[1]['prompt'])

    def test_codex_hears_about_its_sandbox_instead(self):
        def said(agents, **extra):
            self.turns.clear()
            self.finish(self.launch(agents=agents, **extra))
            return [t['prompt'] for t in self.turns[:2]]
        self.script(self.writes(1))
        own, about = 'run local scripts. Leave no temporary files behind.', 'The worker can edit files in this folder and run local scripts in a sandbox without network.'
        commander, worker = said((2, 0))
        self.assertIn('There is no terminal in this run.', commander)
        self.assertIn(about, commander)
        self.assertIn(own, worker)
        self.assertNotIn('terminal', worker.split('Round 1 of at most')[0])
        commander, worker = said((0, 1))
        self.assertIn('Your shell runs in a read-only sandbox.', commander)
        self.assertIn('It has no terminal.', commander)
        self.assertIn('There is no terminal in this run.', worker)
        self.stub(patch.object(persist, 'consent', return_value=True))
        self.assertTrue(all('Asterhall itself runs these commands after every round: exit 0.' in x for x in said((2, 0), checks=['exit 0'])))

    def test_every_turn_of_a_run_is_strict(self):
        seen = []
        def reply(role, n, job, prompt, last):
            seen.append(bool(job.permissions.policy))
            return self.writes(1)(role, n, job, prompt, last)
        self.script(reply)
        self.finish(self.launch(agents=(2, 0)))
        self.assertEqual(seen, [True] * 4)

    # --- Measurements
    def test_both_roles_get_measured_numbers(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                (job.tree / 'story.md').write_text('# A title\n\nIt’s a well-made *clock* — nothing more.\n', encoding='utf8')
                (job.tree / 'code.py').write_text(f'x = {n}\n')
                (job.tree / 'picture.bin').write_bytes(b'\0\1')
                (job.tree / 'old.txt').unlink(missing_ok=True)
                return 'Written.'
            return GOOD if not n else verdict(True, n >= 2)
        self.script(reply)
        self.finish(self.launch())
        said = ('Measured by Asterhall in the current files:\n- story.md: 6 words without headings, 8 words with headings, 3 lines\n- code.py: 1 line\n')
        self.assertEqual([said in t['prompt'] + '\n' for t in self.turns], [False, False, True, True, True, True])

    def test_counting(self):
        self.assertEqual([persist.count(x) for x in ('', 'one', 'It’s well-made — 3 times', '他说：“走吧。” OK then', 'かな漢字', '1 000')],
                         ['0 words', '1 word', '4 words', '4 Chinese or Japanese characters and 2 words', '4 Chinese or Japanese characters', '2 words'])
        path = self.base / 'x.md'
        path.write_bytes(b'\xff\xfe\x00')
        self.assertIsNone(persist.measure(path))
        self.assertIsNone(persist.measure(self.base / 'missing.md'))

    # --- Requests
    def test_requests_are_answered_at_once(self):
        def reply(role, n, job, prompt, last):
            if role == 'worker':
                answers = []
                for tool, details in (('Bash', dict(command='npm install')), ('Bash', dict(command='exit  0')),
                                      ('Edit', dict(file_path=str(job.tree / 'story.md'), old_string='a', new_string='b' * 9000))):
                    job.permissions.open(dict(id=str(uuid.uuid4()), tool=tool, details=json.dumps(details)))
                    answers.append(job.permissions.answers.get(timeout=1)['allow'])
                self.assertEqual((answers, job.permissions.list()), ([False, True, True], []))
            return self.writes(1)(role, n, job, prompt, last)
        self.stub(patch.object(persist, 'consent', return_value=True))
        self.script(reply)
        view = self.finish(self.launch(checks=['exit 0']))
        self.assertEqual((view['stage'], view['refused']), ('passed', [dict(agent=1, tool='Bash', text='npm install')]))
        self.assertNotIn('issues', next(p for p in c.state()['posts'] if p.get('tag') == 'Round 1 · Work'))

    def test_only_what_start_covers_is_allowed(self):
        root = self.project
        outside = str(self.base / 'elsewhere.txt')
        ok = lambda tool, work=True, turn=False, **details: persist.covered(root, dict(tool=tool, details=json.dumps(details), turn=turn), ['npm test'], work)
        for good in (ok('Edit', file_path='notes.txt'), ok('Write', file_path=str(root / 'new' / 'a.md')), ok('Read', False, file_path='.github/a.yml'),
                     ok('File change', action='Edit', files=[str(root / 'notes.txt')], changes=[dict(path='notes.txt', newText='x')], input=dict(path='notes.txt')),
                     ok('File change', changes=[dict(path='notes.txt', kind=dict(type='update', move_path=None), diff='x')]),
                     ok('Bash', command='npm  test', description='Run tests'), ok('Command', command='npm test', cwd=str(root)),
                     ok('Run command', action='npm test', input=dict(command='npm test'))):
            self.assertTrue(good)
        for bad in (ok('Edit', file_path=outside), ok('Edit', file_path='../x.txt'), ok('Edit', False, file_path='notes.txt'), ok('Write', file_path='.claude/settings.json'),
                    ok('Write', file_path='notes.txt:hidden'), ok('Read', file_path=outside), ok('Read'), ok('Search', input=dict(query='x')),
                    ok('File change', changes=[dict(path='notes.txt', kind=dict(type='update', move_path=outside))]), ok('File change', changes=['notes.txt']),
                    ok('File change', changes=[dict(path='notes.txt')], grantRoot=str(root)), ok('File change', files=['notes.txt'], input=dict(command='del x')),
                    ok('Bash', False, command='npm test'), ok('Bash', command='npm test && del x'), ok('Bash', command='npm test', run_in_background=True),
                    ok('Command', command='npm test', cwd=str(self.base)), ok('Command', command='npm test', networkApprovalContext=dict(host='x')),
                    ok('Additional permissions', permissions=dict(network=True)), ok('Edit', turn=True, file_path='notes.txt'),
                    ok('mcp__mail__send', path='notes.txt'), ok('WebFetch', url='https://example.com')):
            self.assertFalse(bad)
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(self.base), str(root / 'link'))
            self.addCleanup(os.rmdir, root / 'link')
            self.assertFalse(ok('Edit', file_path='link/elsewhere.txt'))

    # --- Small parts
    def test_lines(self):
        text = ('Good start.\n- ::pass #C1 | a.md, line 3 | twice\n`::fail C2 | Missing`\n**::pass #C3** | ok\n::fail 4 ｜ 没有转折\n```\n::pass #C5 | sample\n```\n::pass #C6')
        clean, found = persist.lines(text, ('pass', 'fail'))
        self.assertEqual([(x['verb'], x['number'], x['text']) for x in found if x['number'] != 3],
                         [('pass', 1, 'a.md, line 3 | twice'), ('fail', 2, 'Missing'), ('fail', 4, '没有转折')])
        self.assertIn('Good start.', clean)
        self.assertIn('::pass #C5 | sample', clean)
        clean, found = persist.lines('All fine.\n```text\n::pass #C1 | seen\n```', ('pass', 'fail'))
        self.assertEqual((clean, found[0]['number']), ('All fine.', 1))
        # Ordinary replies are not affected by these words.
        self.assertEqual(c.signals.extract('::check | x\n::pass #C1 | y')[1], [])

    def test_commands_time_out_and_hide_credentials(self):
        log = self.base / 'check.log'
        with patch.dict(os.environ, dict(SAMPLE_API_KEY='x', SAMPLE_PLAIN='shown')):
            ok, note = persist.execute(f'"{sys.executable}" -c "import os;print(sorted(k for k in os.environ if k.startswith(\'SAMPLE\')))"', self.project, log, threading.Event())
        self.assertTrue(ok)
        self.assertIn("['SAMPLE_PLAIN']", note)
        begin = time.monotonic()
        ok, note = persist.execute(f'"{sys.executable}" -c "import time;time.sleep(30)"', self.project, log, threading.Event(), .4)
        self.assertFalse(ok)
        self.assertLess(time.monotonic() - begin, 10)

    def test_later_polls_only_carry_changed_runs(self):
        self.script(self.writes(1))
        run = self.launch()
        self.finish(run)
        with c.database(True) as db:
            db.execute('update asterhall_persist set updated=updated-60000')
            c.add(db, 'sample', dict(author=-1, text='later'))
        seq = c.state()['posts'][-1]['seq']
        self.assertEqual([len(c.state(n)['persist']) for n in (0, seq)], [1, 0])


if __name__ == '__main__':
    unittest.main()
