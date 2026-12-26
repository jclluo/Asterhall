"""Open a disposable workspace with scripted agents. No provider is contacted and no quota is used.

python demo.py [--port 41990] [--folder PATH] [--language zh]
"""
import argparse
import itertools
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

HERE = Path(__file__).resolve().parent
TITLE = 'Moonlit Ferry'
SECOND = 'Harbour website'
CHATS = ('Boarding and the clock', 'Saving a crossing')
QUESTIONS = ('How should boarding work when the clock is almost at zero?', 'Look for weak spots in how we save progress.',
             'What do other harbour games do while passengers wait?')
GOAL = 'Ship a small browser game about running a night ferry between four docks. One full crossing takes about ten minutes.'
RULES = '''Plain JavaScript with no build step.
Every timer also has a visible cue.
Keep the first screen under 300 KB.'''
RECORDS = [
    ('decision', 'The ferry leaves on a fixed 40 second clock', 'Late passengers wait for the next crossing. This keeps the rhythm readable.', 'accepted', None, []),
    ('decision', 'Passengers queue by dock, not by ticket type', '', 'accepted', None, []),
    ('decision', 'Save progress after every docking', 'Local storage only. Losing one crossing is acceptable.', 'proposed', 0, []),
    ('fact', 'Dock art is 320 px wide', 'Wider images blur on small screens.', 'active', 3, []),
    ('fact', 'The harbour map loads from assets/map.json', 'Four docks, each with a berth and a queue point.', 'active', 1, []),
    ('task', 'Draw the four dock backgrounds', '', 'done', 1, []),
    ('task', 'Build the departure clock', 'One source of time for the ferry, the queue and the sky.', 'done', 0, []),
    ('task', 'Board passengers from the queue', 'Boarding closes at zero. Nobody boards a moving ferry.', 'doing', 0, [2]),
    ('task', 'Check keyboard play from start to finish', '', 'doing', 3, []),
    ('task', 'Write captions for every sound cue', '', 'review', 1, []),
    ('task', 'Review save and restore', 'Cover a closed tab during docking.', 'todo', 2, [3]),
    ('task', 'Add the harbour master’s radio lines', 'Short lines, one per docking.', 'todo', 1, []),
    ('task', 'Tune passenger patience for the last dock', '', 'todo', None, [3]),
    ('task', 'Package the first playable build', '', 'blocked', 0, [5]),
]
PLANS = {
    0: [('Keep one clock and let everything read from it. The queue, the ferry and the sky then agree without extra events.\n\n'
         'Boarding closes when the clock reaches zero. The ferry pulls away one beat later, so a late click has a clear answer.'),
        '::ask @{3} | Does boarding still feel fair if the last passenger has 0.4 seconds to step on?',
        '::decide | Boarding closes one beat before the ferry moves'],
    1: [('Four harbour games handle waiting well. The common pattern is a visible queue with one changing detail per passenger, '
         'such as a lantern that dims.\n\nA patience bar tested worse in two of them because players watched the bar and missed the dock.'),
        '::fact | Dimming lanterns read faster than patience bars on small screens',
        '::tell @{0} | The queue art has a free slot for a lantern on every passenger',
        '::ask | Should the game open on the dock or on the ferry?'],
    2: [('The plan holds. Two places need care: a closed tab between docking and saving, and a clock that keeps running in a hidden tab.\n\n'
         'Both are solved by saving the crossing number first and recomputing time from it.'),
        '::ask @{0} | Should a hidden tab pause the clock or skip ahead to the next departure?',
        '::task @{3} | Cover a hidden tab during boarding'],
    3: [('I would test this with the keyboard first, then with sound off, then on a 360 px screen.\n\n'
         'Each pass covers one full crossing and one missed departure.'),
        '::handoff | Test order agreed: keyboard, sound off, small screen. Next: record the first full crossing.'],
}
ANSWERS = ['Pause it. The next departure starts from the saved crossing, so nothing is lost.',
           'Yes. The lantern slot is already in the queue art and costs 2 KB per passenger.',
           'Agreed, with one condition: write the crossing number before the scene changes.',
           'It holds at 0.4 seconds with a visible cue. Below 0.3 seconds players blame the game.']
WORK = [
    ('Boarding now reads the shared clock. Passengers step on until the last beat, then the gate closes and the ferry leaves.\n\n'
     '```js\nif (clock.left > 0) board(queue.shift());\nelse gate.close();\n```\n\n'
     'Changed `queue.js` and `ferry.js`. The missed-departure case returns the passenger to the front of the queue.',
     '::done #T3 | Boarding reads the shared clock'),
    ('Captions are in place for all nine sound cues. Each one names the event, not the sound.\n\nChanged `captions.json`.',
     '::handoff | Captions finished. Next: check them at 360 px.'),
    ('Save and restore survives a closed tab at every point of a crossing. I found one gap: the radio line repeats after a restore.\n\n'
     'Changed `save.js`.', '::task @{1} | Skip the radio line that was already heard'),
    ('A full crossing works with the keyboard alone. Focus was lost once, when the gate closed, and now returns to the queue.\n\n'
     'Changed `input.js` and added `tests/keyboard.js`.', '::fact | Focus returns to the queue when the gate closes'),
]

SHARES = ('the queue and the gate', 'captions and radio lines', 'save and restore', 'keyboard play')
SHARE = 'I will take {0} and leave the other files alone.'
CHECKED = 'I checked this against the current build.'

# A persistent run: which items fail after each round, and what the two roles say.
LOOP = dict(
    items=['Every passenger carries a lantern that dims while they wait', 'The gate closes one beat before the ferry leaves',
           'Boarding works with the keyboard alone', 'The lantern cue is described in captions.json'],
    start='Begin with the lantern in `queue.js`. One number per passenger is enough. Leave the gate alone until the lantern works.',
    reports=['Each passenger now has a lantern that dims with waiting time. The gate uses the shared clock.',
             'The gate closes one beat early, and Space boards the next passenger. I left the captions for last.',
             'Added the lantern caption and checked all four items once more.'],
    failed=[{2: 'The gate and the ferry move on the same beat in ferry.js', 3: 'Only a click boards a passenger', 4: 'No entry for the lantern'},
            {4: 'captions.json still has no entry for the lantern'}, {}],
    seen='Confirmed in the current files',
    advice=['Fix the gate first, because the keyboard step depends on it. Then bind Space to boarding.',
            'Only the caption is missing. Name the event, not the sound.', 'All four items hold.'],
    last='I read the four files from the start. The result does what was asked.')

# Small files behind the names that the scripted replies cite.
FILES = {
    'README.md': '# Moonlit Ferry\n\nA browser game about running a night ferry between four docks.\n\nOpen `index.html`. There is no build step.\n',
    'queue.js': "// Passengers board in the order they arrived.\nexport function board(queue, clock) {\n  return clock.beatsLeft > 1 ? queue.shift() : null;\n}\n",
    'ferry.js': "export const docks = ['Lantern Quay', 'Reed Bank', 'Old Customs', 'North Light'];\n\nexport const next = at => (at + 1) % docks.length;\n",
    'save.js': "const key = 'moonlit-ferry';\n\nexport const save = state => localStorage.setItem(key, JSON.stringify(state));\nexport const load = () => JSON.parse(localStorage.getItem(key) || 'null');\n",
    'input.js': "export const keys = { Space: 'depart', KeyB: 'board', KeyL: 'lantern' };\n",
    'captions.json': '{\n  "bell": "The harbour bell rings twice",\n  "gate": "The gate closes",\n  "horn": "The ferry sounds its horn"\n}\n',
}

# What two more harnesses would answer to a connection check.
OFFERS = {
    'opencode': dict(models=[dict(id=f'{maker}/{model}', name=name) for maker, model, name in (
        ('anthropic', 'claude-sonnet-5-6', 'Claude Sonnet 5.6'), ('openai', 'gpt-6.2-sol', 'GPT-6.2 Sol'),
        ('google', 'gemini-4-argon', 'Gemini 4 Argon'))], efforts=['low', 'medium', 'high']),
    'gemini': dict(models=[dict(id='gemini-4-argon', name='Gemini 4 Argon'), dict(id='gemini-4-neon', name='Gemini 4 Neon')]),
}


class Script:
    """Stands in for the provider CLIs."""

    def __init__(self, collab, sessions):
        self.c, self.sessions, self.quick, self.random = collab, sessions, True, random.Random(7)
        self.lock, self.plans, self.work = threading.Lock(), itertools.count(), itertools.count()

    def lines(self, agent, items):
        names = self.c.NAMES
        fill = lambda text: text if '{' not in text else text.format(*[names[i % len(names)] for i in range(4)])
        return '\n\n'.join(fill(t) if t.startswith('::') else t for t in items)

    def persist(self, job):
        """Play both roles of a persistent run. Real files change in its separate copy."""
        info, step = job.extra['persist'], min(job.extra['persist']['round'], len(LOOP['reports'])) - 1
        if info['role'] == 'worker':
            queue, line = Path(job.tree) / 'queue.js', f'// Lantern pass {step + 1}\n'
            again = line in queue.read_text('utf8')
            with queue.open('a', encoding='utf8') as f:
                f.write(line)
            if step == 1 and not again:
                # Some harnesses end the turn when a request is declined. The run goes on with the saved files.
                job.permissions.open(dict(id=str(uuid.uuid4()), tool='Bash', details=json.dumps(dict(command='npm install lantern-kit'))))
                return ''
            return LOOP['reports'][step]
        if not info['round']:
            return '\n'.join('::check | ' + x for x in LOOP['items']) + '\n\n' + LOOP['start']
        failed = LOOP['failed'][step]
        return '\n'.join(f"::{'fail' if n in failed else 'pass'} #C{n} | {failed.get(n, LOOP['seen'])}" for n in range(1, len(LOOP['items']) + 1)) + \
            '\n\n' + (LOOP['last'] if job.loop == 'Last look' else LOOP['advice'][step])

    def reply(self, job, work):
        if job.loop:
            return self.persist(job)
        asks = (job.inbox or {}).get('asks', [])
        if asks and job.wave:
            return CHECKED + '\n\n' + '\n'.join(
                f"::answer #Q{r['number']} | {ANSWERS[job.agent % 4]}" for r in asks)
        if work:
            text, line = WORK[job.agent % 4]
            return self.lines(job.agent, [text, line])
        if job.parallel:
            return SHARE.format(SHARES[job.agent % 4])
        return self.lines(job.agent, PLANS[job.agent % 4])

    def attempt(self, job, prompt, work, flags):
        seat = job.session
        job.phase = job.loop or ('Working' if work else 'Coordinating' if job.parallel else 'Planning')
        if job.maximum > 1:
            job.phase = f'Plan · {job.turn}/{job.maximum}'
        if seat:
            seat.start()
            seat.sent = True
            before = seat.used or 9000
            seat.fill(before + self.random.randint(9000, 26000), 200000)
        if not self.quick and job.cancel.wait(self.random.uniform(7, 14) if not job.wave else self.random.uniform(5, 8)):
            return '', 'Run stopped or timed out. Check any unfinished work in the project copy.'
        text = self.reply(job, work)
        return text, '' if text else 'The agent ended this turn without a complete answer.'


def wait(collab):
    until = time.monotonic() + 20
    while collab.RUNNING and time.monotonic() < until:
        time.sleep(.05)


def seed(collab, script):
    """Fill the project through the same actions the interface uses."""
    act, key = collab.action, None
    act('project', dict(title=TITLE, kind='new', theme='frost', team=[0, 1, 2, 3], settings={}))
    with collab.database() as db:
        key = next(p['id'] for p in collab.projects.catalog(db) if p['title'] == TITLE)
        folder = collab.projects.root(db, collab.PROJECTS, key)
    for name, text in FILES.items():
        (Path(folder) / name).write_text(text, encoding='utf8')
    act('project', dict(title=SECOND, kind='new', theme='dusk', team=[1, 2], settings={}))
    act('brief', dict(project=key, goal=GOAL, rules=RULES, rev=0))
    refs = {}
    for kind, title, body, status, owner, depends in RECORDS:
        row = act('record', dict(project=key, kind=kind, title=title, body=body, status=status, owner=owner,
                                 depends=[refs['T' + str(n)] for n in depends]))['record']
        refs[row['ref']] = row['id']
    carry = dict(depth='standard', parts=list(collab.packets.PARTS))

    def ask(thread, agents, text, **extra):
        act('send', dict(id=collab.uid(), thread=thread, project=key, text=text, agents=agents, mode='plan', confirmed=True,
                         parallel=False, history=False, carry=carry, **extra))
        wait(collab)

    first = act('new', dict(title=CHATS[0], project=key))['id']
    ask(first, [0, 3], QUESTIONS[0], exchanges=1)
    second = act('new', dict(title=CHATS[1], project=key))['id']
    ask(second, [2], QUESTIONS[1])
    ask(first, [1], QUESTIONS[2])
    return key


def translate():
    """Tell the same story in Chinese."""
    import demo_chinese as story
    FILES.update(story.FILES)
    globals().update({k: v for k, v in vars(story).items() if k.isupper() and k != 'FILES'})


def serve(port, static, chosen):
    import acp
    import asterhall
    import alerts
    import collab
    import discovery
    import harnesses
    import language
    import persist
    import sessions
    import squad
    import work_tools
    if chosen == 'zh':
        translate()
    language.load(collab.DATA)
    language.choose(chosen)
    script = Script(collab, sessions)
    collab.Job.attempt = lambda job, prompt, work, flags: script.attempt(job, prompt, work, flags)
    collab.LAUNCH = None                       # Any real launch would fail loudly.
    # The built-in harnesses and a few others count as installed. A connection check answers from this table.
    here = {'codex', 'antigravity', 'claude', 'deepseek', *OFFERS}
    discovery.scan = lambda force=False: [dict(installed=True, version='demo')] * 4
    discovery.entry = lambda p: dict(name=harnesses.name(p), engine=harnesses.name(p), version='demo',
                                     installed=harnesses.KEYS[p] in here or bool(harnesses.spec(p).get('own')))
    discovery.program = lambda *args: Path(sys.executable)
    acp.check = lambda p, **options: dict(dict(ok=True, note='', version='demo', models=[], efforts=[], readOnly=True, resumes=True),
                                          **OFFERS.get(harnesses.KEYS[p], {}))
    work_tools.codex_models = lambda *args: []
    squad.consent = lambda name, command: True
    persist.consent = lambda title, commands: True
    persist.execute = lambda command, folder, log, cancel: (not cancel.wait(2), 'Exit code 0.')
    asterhall.ROOT = static
    alerts.start = lambda *args: None          # The inbox works, Windows shows nothing.
    alerts.inbox = alerts.Inbox(collab.DATA, port)
    server = asterhall.Server((asterhall.HOST, port), asterhall.Workspace)
    collab.start()
    with collab.database() as db:
        fresh = not collab.projects.catalog(db)
    if fresh:
        seed(collab, script)
    script.quick = False
    print(f'Demo workspace: http://127.0.0.1:{port}/  (scripted agents, no provider is contacted)', flush=True)
    server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--port', type=int, default=41990)
    parser.add_argument('--folder', type=Path, help='A new folder, or an earlier demo folder. Default: a temporary folder removed on exit.')
    parser.add_argument('--language', choices=('en', 'zh'), default='en', help='Interface and demo content.')
    parser.add_argument('--serve', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        return serve(args.port, args.serve, args.language)
    import setup_asterhall
    root = Path(tempfile.mkdtemp(prefix='asterhall-demo-'))
    target = args.folder or root / 'Asterhall'
    try:
        # A named folder is kept and can be opened again. Only a demo folder is ever reused.
        if not (target / 'Workspace/demo.py').is_file():
            config = json.loads((HERE.parent / 'examples/team.json').read_text('utf8'))
            if args.language == 'zh':
                from demo_chinese import TEAM
                config['owner'] = '你'
                for bot, words in zip(config['bots'], TEAM):
                    bot.update(zip(('name', 'role'), words))
            setup_asterhall.install(target, config, args.port)
        script = target / 'Workspace/demo.py'
        for source in HERE.glob('*.*'):
            if source.suffix in ('.py', '.mjs') and not source.name.startswith('test_'):
                shutil.copyfile(source, script.with_name(source.name))
        subprocess.run([sys.executable, '-B', str(script), '--serve', str(HERE), '--port', str(args.port), '--language', args.language], check=False)
    except KeyboardInterrupt:
        pass
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == '__main__':
    main()
