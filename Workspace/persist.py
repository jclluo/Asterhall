"""Persistent relay: a commander and a worker keep going in a separate copy until the work passes or a limit is reached.

One Start covers the whole run. A pass is the commander's opinion, never the user's approval: the project itself
only changes when the user chooses to use the result.
"""
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import threading
import time

import language
import parallel
import sessions
import signals

ROUNDS = (3, 8, 20)
HOURS = 6
EXTRA = 2             # Turns for the checklist and the last look.
ITEMS = 10
CHECKS = 4
CHECK_SECONDS = 900
STALL = 3             # The same items failing this often calls for another approach. Twice this often ends the run.
WAITING = 'Waiting for your decision'
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
ACTIVE = {}
_asking = threading.Lock()
# Repeating a turn cannot help with these.
FINAL = re.compile(r'usage limit|sign in|thinking effort|effort settings', re.I)
# Some harnesses end a turn as soon as a request is declined. The first group says so, the second only that no answer came.
BARRED = re.compile(r'outside this turn.s permissions|tool was declined|permission or sandbox policy', re.I)
SILENT = re.compile(r'without a complete answer|no final answer', re.I)
PROSE = ('.md', '.markdown', '.txt', '.rst', '.adoc')


def setup(db):
    db.execute("""create table if not exists asterhall_persist(
        request text primary key, thread text not null, project text not null, stage text not null, body text not null,
        created integer not null, updated integer not null)""")
    db.execute("""create table if not exists asterhall_checks(
        project text not null, command text not null, created integer not null, primary key(project,command))""")


# --- Choices made before Start
def options(args, targets):
    """Validate the choices from the briefing. None means an ordinary message or relay."""
    value = args.get('persist')
    if value is None:
        return None
    if (args.get('relay') is not True or args.get('mode') != 'work' or not isinstance(value, dict)
            or type(value.get('rounds')) != int or value['rounds'] not in ROUNDS):
        raise ValueError('Choose how long the relay keeps going.')
    if len(targets) not in (1, 2):
        raise ValueError('Choose one or two agents to keep going.')
    raw = value.get('checks', [])
    if not isinstance(raw, list) or len(raw) > CHECKS or any(
            not isinstance(x, str) or not x.strip() or len(x) > 300 or re.search(r'[\x00-\x1f]', x.strip()) for x in raw):
        raise ValueError(f'Enter up to {CHECKS} check commands, one per line.')
    if args.get('exchanges') or args.get('onCall') or args.get('preparePush') or args.get('reviewer') is not None:
        raise ValueError('Reply rounds, reviews and commits are not part of a persistent run.')
    return dict(rounds=value['rounds'], cap=value['rounds'] * 2 + EXTRA, hours=HOURS, checks=[x.strip() for x in raw],
                commander=targets[0], worker=targets[-1])


def consent(title, commands):
    """Checks run code that agents wrote. Only the desktop can agree to that, never the loopback API."""
    if os.name != 'nt' or not _asking.acquire(blocking=False):
        return False
    try:
        text = language.say('Asterhall will run this in a copy of {0} after every round, now and in later persistent runs:\n\n{1}\n\nIt also runs code that agents wrote, with the same access to this PC as your Windows account.\n\nOnly continue if you entered this yourself.',
                            title, '\n'.join(commands))
        # Yes/No, question icon, No preselected, in front of other windows.
        return ctypes.windll.user32.MessageBoxW(None, text, language.say('Run check commands'), 0x4 | 0x20 | 0x100 | 0x10000 | 0x40000) == 6
    finally:
        _asking.release()


def approve(c, thread, plan):
    """Ask once for each new command in a project."""
    if not plan['checks']:
        return
    with c.database() as db:
        row = db.execute('select project from threads where id=? and archived=0', (thread,)).fetchone()
        if not row:
            raise ValueError('This conversation is read-only.')
        project = row['project']
        known = {r[0] for r in db.execute('select command from asterhall_checks where project=?', (project,))}
        title = next((p['title'] for p in c.projects.catalog(db) if p['id'] == project), project)
    new = [x for x in plan['checks'] if x not in known]
    if not new:
        return
    if not consent(title, new):
        raise ValueError('Not started. The Windows confirmation for the check commands was declined.')
    with c.database(True) as db:
        db.executemany('insert or ignore into asterhall_checks values(?,?,?)', [(project, x, c.now()) for x in new])


# --- What Start covers
EDITS = re.compile(r'write|edit|multiedit|notebookedit|write_file|edit_file|create_file|write_to_file|replace|replace_file_content|'
                   r'multi_replace_file_content|apply_patch|file change|delete|move', re.I)
READS = re.compile(r'read|read file|read_file|readfile|view_file|search|glob|grep|list_dir', re.I)
SHELLS = re.compile(r'bash|powershell|shell|command|run command|run_command|run_shell_command|execute', re.I)
PATHS = ('path', 'Path', 'file_path', 'filePath', 'notebook_path', 'AbsolutePath', 'TargetFile', 'DirectoryPath', 'SearchPath')
COMMANDS = ('command', 'cmd', 'CommandLine', 'script')
FOLDERS = ('cwd', 'Cwd', 'workdir', 'dir_path', 'directory')


def inside(root, value, dots=False):
    """A path within the copy, without links or alternate streams. Tool settings in dot folders need a person."""
    if not isinstance(value, str) or not value.strip() or value.startswith(('~', '\\\\', '//')) or '\x00' in value:
        return False
    try:
        parts = Path(os.path.abspath(os.path.join(root, value))).relative_to(root).parts
        here = Path(root)
        for part in parts:
            if ':' in part or not dots and part.startswith('.'):
                return False
            here = here / part
            try:
                meta = here.lstat()
            except FileNotFoundError:
                break
            if getattr(meta, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or stat.S_ISLNK(meta.st_mode):
                return False
        return True
    except (OSError, ValueError):
        return False


def named(args):
    """Every path a request mentions, across the formats harnesses use."""
    found = [args[k] for k in PATHS if args.get(k) is not None] + list(args.get('files') or [])
    for change in args.get('changes') or []:
        if not isinstance(change, dict):
            return [None]
        kind = change.get('kind')
        found += [change.get('path')] + [x for x in (change.get('move_path'), isinstance(kind, dict) and kind.get('move_path')) if x]
    return found + (named(args['input']) if isinstance(args.get('input'), dict) else [])


def covered(root, item, checks, work):
    """Whether Start already approved this request. Anything unfamiliar is not covered."""
    try:
        root = Path(root).resolve(strict=True)
        args, tool = json.loads(item['details']), item['tool']
        if item.get('turn') or not isinstance(args, dict) or args.get('grantRoot') or args.get('networkApprovalContext'):
            return False
        layers = [args] + ([args['input']] if isinstance(args.get('input'), dict) else [])
        commands = [layer[k] for layer in layers for k in COMMANDS if layer.get(k) is not None]
        if any(not inside(root, layer[k], True) for layer in layers for k in FOLDERS if layer.get(k)):
            return False
        if SHELLS.fullmatch(tool):
            return (work and len(commands) == 1 and isinstance(commands[0], str) and
                    ' '.join(commands[0].split()) in {' '.join(x.split()) for x in checks} and
                    not any(layer.get(k) for layer in layers for k in ('run_in_background', 'is_background', 'background')))
        paths = named(args)
        if commands or not paths:
            return False
        if READS.fullmatch(tool):
            return all(inside(root, p, True) for p in paths)
        return bool(work and EDITS.fullmatch(tool) and all(inside(root, p) for p in paths))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def summary(item):
    """One line about a declined request."""
    try:
        args = json.loads(item['details'])
        layers = [args] + ([args['input']] if isinstance(args.get('input'), dict) else [])
        words = next((layer[k] for layer in layers for k in COMMANDS if layer.get(k)), None) or ', '.join(map(str, named(args))) or args.get('action')
    except (ValueError, TypeError, AttributeError):
        words = None
    return ' '.join(str(words or item['details']).split())[:160]


# --- Checklist and verdict lines
LINE = re.compile(r'^\s*(?:[-*]\s+|\d{1,2}[.)]\s+)?::(check|pass|fail)\b\s*(?:#?\s*C?\s*(\d{1,2})\b)?[^|｜]{0,12}[|｜]\s*(.+?)\s*$', re.I)


def parse(line):
    line = line.strip()
    for mark in ('**', '`'):
        if line.startswith(mark) and line.endswith(mark) and len(line) > 2 * len(mark):
            line = line[len(mark):-len(mark)].strip()
    match = LINE.match(line)
    return dict(verb=match[1].lower(), number=int(match[2]) if match[2] else None, text=match[3]) if match else None


def lines(text, verbs):
    """Split a reply into its prose and its checklist or verdict lines. Some models put those lines in a code block."""
    clean, found = signals.extract(text, verbs, parse)
    if not found:
        rows = [(line, parse(line)) for line in text.splitlines()]
        found = [item for _, item in rows if item and item['verb'] in verbs]
        if found:
            clean = '\n'.join(line for line, item in rows if not item or item['verb'] not in verbs)
            clean = re.sub(r'(?m)^\s*(`{3,}|~{3,})\w*\s*\n\s*\1\s*$', '', clean).strip()
    return clean, found


# --- The separate copy
class Draft(parallel.Copies):
    """The run's own copy of the project, with a save point after every round."""

    def __init__(self, root, project, worker):
        super().__init__(root, project, [worker])
        self.tree, self.base, self.store = self.trees[worker], root / 'work' / 'base', root / 'saves'
        self.marks = {}

    def prepare(self, aborted):
        self.trees['base'] = self.base
        try:
            super().prepare(aborted)
        finally:
            del self.trees['base']
        for tree in (self.tree, self.base):
            (tree / parallel.OUTBOX).unlink()
        self.store.mkdir()
        for key, (rel, digest) in self.baseline.items():
            self.marks[key] = self.mark(rel), digest

    @classmethod
    def reopen(cls, root, project, worker):
        draft = cls(root, project, worker)
        draft.baseline = json.loads((root / 'checkpoint.json').read_text('utf8'))
        draft.created = True
        return draft

    def mark(self, rel):
        meta = (self.tree / rel).stat()
        return rel, meta.st_size, meta.st_mtime_ns

    def scan(self):
        """What the copy holds now. A file with the same size and time keeps its known digest."""
        result, marks = {}, {}
        for key, rel in parallel.files(self.tree, True).items():
            mark, known = self.mark(rel), self.marks.get(key)
            digest = known[1] if known and known[0] == mark else parallel.digest(self.tree / rel)
            marks[key], result[key] = (mark, digest), (rel, digest)
        self.marks = marks
        return result

    def save(self, name):
        """Keep every changed file under its digest, so any round can be restored exactly."""
        for attempt in range(3):
            state = self.scan()
            try:
                for key, (rel, digest) in state.items():
                    kept = self.store / digest
                    if self.baseline.get(key, ('', ''))[1] == digest or kept.exists():
                        continue
                    if shutil.disk_usage(self.root).free < self.marks[key][0][1] + 256 * 1024 ** 2:
                        raise parallel.Unsafe('Insufficient free space for a save point.')
                    part = self.store / 'part'
                    shutil.copyfile(self.tree / rel, part)
                    if parallel.digest(part) != digest:
                        raise OSError('The file changed while it was saved.')
                    part.replace(kept)
                break
            except OSError:
                # An agent's last write may still be settling.
                if attempt == 2:
                    raise
                self.marks = {}
                time.sleep(1)
        (self.store / f'{name}.json').write_text(json.dumps(state), encoding='utf8')
        return state

    def restore(self, state):
        current = self.scan()
        for key, (rel, _) in current.items():
            if key not in state:
                self.drop(self.tree / rel)
        for key, (rel, digest) in state.items():
            if current.get(key, ('', ''))[1] == digest:
                continue
            origin = self.baseline.get(key, ('', ''))
            source = self.base / origin[0] if origin[1] == digest else self.store / digest
            target = self.tree / rel
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                self.drop(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)

    @staticmethod
    def drop(path):
        os.chmod(path, stat.S_IWRITE)
        path.unlink()

    def settle(self):
        """Hold every change for the user's decision. Nothing is applied here."""
        self.collect({}, False)
        for entry in self.changes:
            entry['reason'] = entry['reason'] or WAITING
        self.record()
        try:
            self.clean()
        except (OSError, ValueError):
            pass


def compare(old, new):
    """Files that differ between two save points."""
    rows = []
    for key in sorted(old.keys() | new.keys()):
        a, b = old.get(key), new.get(key)
        if not a or not b or a[1] != b[1]:
            rows.append(((b or a)[0], 'added' if not a else 'deleted' if not b else 'edited'))
    return rows


def listed(rows, limit=60):
    text = '\n'.join(f'- {path} ({kind})' for path, kind in rows[:limit]) or '- none'
    return text + (f'\n- and {len(rows) - limit} more' if len(rows) > limit else '')


# --- Measurements
SCRIPT = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]')     # Chinese and Japanese are counted by character.


def many(n, thing):
    return f"{n:,} {thing}{'' if n == 1 else 's'}"


def count(text):
    """Words are what stands between spaces and holds a letter or digit."""
    signs = len(SCRIPT.findall(text))
    words = sum(any(ch.isalnum() for ch in word) for word in SCRIPT.sub(' ', text).split())
    return ' and '.join([many(signs, 'Chinese or Japanese character')] * bool(signs) + [many(words, 'word')] * bool(words or not signs))


def measure(path):
    """What an agent would otherwise need a command for. None for anything but plain text."""
    try:
        if path.stat().st_size > 2_000_000:
            return None
        text = path.read_bytes().decode('utf-8-sig')
    except (OSError, UnicodeDecodeError):
        return None
    if '\0' in text:
        return None
    rows = text.splitlines()
    size = many(len(rows), 'line')
    if path.suffix.lower() not in PROSE:
        return size
    body = [row for row in rows if not re.match(r' {0,3}#{1,6}(\s|$)', row)]
    return ', '.join([count('\n'.join(body)) + (' without headings' if len(body) < len(rows) else '')] +
                     [count('\n'.join(rows)) + ' with headings'] * (len(body) < len(rows)) + [size])


# --- Check commands
def quiet_environment():
    """Checks run agent-written code, so names that look like credentials are left out."""
    return {k: v for k, v in os.environ.items() if not re.search(r'key|token|secret|passw|credential|auth', k, re.I)}


def execute(command, folder, log, cancel, seconds=CHECK_SECONDS):
    """Run one approved command in the copy. Returns whether it passed, and the end of its output."""
    with log.open('wb') as out:
        proc = subprocess.Popen(command, cwd=folder, env=quiet_environment(), shell=True, stdin=subprocess.DEVNULL,
                                stdout=out, stderr=subprocess.STDOUT, creationflags=HIDDEN)
        until = time.monotonic() + seconds
        while proc.poll() is None and time.monotonic() < until and not cancel.wait(.1):
            pass
        late = proc.poll() is None
        if late:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=HIDDEN)
            proc.kill()
        code = proc.wait()
    with log.open('rb') as data:
        data.seek(max(0, log.stat().st_size - 4000))
        raw = data.read()
    try:
        text = raw.decode('utf8')
    except UnicodeDecodeError:
        text = raw.decode('mbcs' if os.name == 'nt' else 'utf8', 'replace')
    note = f'Stopped after {seconds // 60} minutes.' if late else f'Exit code {code}.'
    return not late and code == 0, (note + '\n' + text.strip()[-3000:]).strip()


# --- The run
class End(Exception):
    """The run is over, for the reason given."""

    def __init__(self, stage, reason):
        super().__init__(reason)
        self.stage, self.reason = stage, reason


def store(db, view, now):
    db.execute("""insert into asterhall_persist values(?,?,?,?,?,?,?) on conflict(request) do update set
        stage=excluded.stage,body=excluded.body,updated=excluded.updated""",
               (view['id'], view['thread'], view['project'], view['stage'], json.dumps(view, ensure_ascii=False), view['started'], now))


def opening(db, post, thread, project, now):
    """Record the run in the same transaction as the message that starts it."""
    plan = post['persist']
    view = dict(id=post['id'], thread=thread, project=project, stage='running', phase='Preparing a separate copy', reason='',
                commander=plan['commander'], worker=plan['worker'], rounds=plan['rounds'], cap=plan['cap'], used=0, round=0,
                started=now, until=now + plan['hours'] * 3600000, ended=None, items=[], log=[], refused=[], files=0, applied=None,
                checks=[dict(command=x, state='open', note='') for x in plan['checks']])
    store(db, view, now)
    return view


class Run:
    def __init__(self, c, view, post, folder, settings, *, history=False):
        self.c, self.view, self.post, self.settings, self.history = c, view, post, settings, history
        self.id, self.plan = view['id'], post['persist']
        self.draft = Draft(c.DATA / 'parallel' / self.id, folder, view['worker'])
        self.cancel, self.expired, self.closing = threading.Event(), False, False
        self.seats, self.saved, self.kept = {}, None, 0
        self.idle, self.same, self.failing = 0, 0, None
        self.declined, self.denied = [], []      # Requests turned down in this turn, and in this round's work.
        self.writing, self.lost = False, 0

    def name(self, role):
        return self.c.NAMES[self.view[role]]

    def left(self):
        return self.view['cap'] - self.view['used']

    def show(self, phase=None):
        if phase:
            self.view['phase'] = phase
        with self.c.database(True) as db:
            store(db, self.view, self.c.now())

    def keep(self):
        """Make the copy as it is now the save point of this round."""
        self.saved = self.draft.save(str(self.view['round']))
        self.kept = self.view['round']
        self.view['files'] = len(compare(self.draft.baseline, self.saved))

    def expire(self):
        self.expired = True
        self.cancel.set()

    # One turn
    def seat(self, role, once):
        agent, kept = self.view[role], self.seats.get(role)
        full = kept and (kept.used / kept.size >= sessions.FULL if kept.used and kept.size else kept.turns >= sessions.TURNS)
        if kept and kept.native and kept.sent and not full and not once:
            return kept
        seat = sessions.Seat(self.view['thread'], agent, self.draft.tree, self.settings[agent]['model'], 'fresh', None,
                             'Each persistent run starts its own sessions')
        if not once:
            self.seats[role] = seat
        return seat

    def policy(self, job):
        """Answer a tool request from what Start covers. Nobody is watching, so nothing waits."""
        def decide(item):
            ok = covered(job.tree, item, self.plan['checks'], job.mode == 'work')
            if not ok:
                row = dict(agent=job.agent, tool=item['tool'], text=summary(item))
                if row['text'] not in self.declined:
                    self.declined.append(row['text'])
                if row not in self.view['refused'] and len(self.view['refused']) < 20:
                    self.view['refused'].append(row)
                    try:
                        self.show()
                    except sqlite3.Error:
                        pass
            return ok
        return decide

    def compose(self, db, role, note, label, once):
        c, view, agent = self.c, self.view, self.view[role]
        thread = db.execute('select * from threads where id=?', (view['thread'],)).fetchone()
        row = db.execute('select seq from posts where id=?', (self.id,)).fetchone()
        if not row or not thread or thread['archived']:
            raise End('stopped', 'The conversation is no longer available.')
        mode, seat = 'work' if role == 'worker' else 'plan', self.seat(role, once)
        task = self.post.get('task')
        focus = c.packets.task_focus(db, c.archive.get(db, task['id'])) if task else None
        # Only messages from before Start are included. A last look must not see the commander's earlier advice.
        prompt = c.context(db, thread, agent, self.post['text'], mode, self.history, self.post.get('quote'), row['seq'],
                           carry=(self.post.get('briefing') or {}).get('carry'), seat=seat, focus=focus, note=note, letters=False)
        seat.last = c.now()
        job = c.Job(view['thread'], agent, mode, self.id, self.draft.tree, prompt, self.settings[agent], False)
        job.project, job.session, job.loop, job.phase = view['project'], seat, label, label
        job.cancel, job.peer_used, job.attachments = self.cancel, True, self.post.get('files', [])
        job.permissions.policy = self.policy(job)
        job.extra = dict(persist=dict(run=self.id, round=view['round'], role=role))
        return job

    def speak(self, role, note, label, phase, read, once):
        """Launch one turn as soon as the agent is free. The user can talk to it between turns."""
        c, agent, job, waited = self.c, self.view[role], None, False
        while job is None:
            if self.cancel.is_set():
                raise InterruptedError
            if self.closing:
                raise End('stopped', 'Stopped because Asterhall is closing.')
            with c.LOCK:
                if not any(j.agent == agent for j in c.RUNNING.values()):
                    with c.database(True) as db:
                        job = self.compose(db, role, note, label, once)
                        self.view.update(phase=phase, used=self.view['used'] + 1)
                        c.launch(db, [job])
                        store(db, self.view, c.now())
                    c.RUNNING[job.id] = job
            if job is None:
                if not waited:
                    self.show(f'Waiting for {c.NAMES[agent]}')
                    waited = True
                self.cancel.wait(.5)
        self.declined = []
        try:
            text, error = job.invoke(job.prompt, job.mode == 'work')
        except Exception:
            text, error = '', 'The agent could not start.'
        found = None
        if not error and not text.strip():
            error = 'No final answer returned.'
        if not error and read:
            text, found = read(text)
            job.extra['persist']['lines'] = found
        barred = bool(error) and self.barred(error)
        job.finish(text, 'Stopped because a request was declined.' + (' Saved files were kept.' if role == 'worker' else '') if barred else error)
        job.session.turns += 1
        return text, error, found

    def barred(self, error):
        """Whether a turn ended because of a declined request, rather than because something broke."""
        return bool(BARRED.search(error) or self.declined and SILENT.search(error))

    def turn(self, role, note, label, phase, read=None, once=False):
        """One turn, with one more try if it fails. Every attempt uses up a turn.

        A turn that broke starts again from the last save point in a new session. A turn that ended at a declined request
        goes on in its session with its files. Returns no text if the worker left files but never got to report.
        """
        start, again, self.writing = self.saved, '', role == 'worker'
        for attempt in (0, 1):
            if self.left() < 1:
                raise End('limit', 'Turn limit reached.')
            text, error, found = self.speak(role, note + again, label, phase, read, once)
            if self.cancel.is_set():
                raise InterruptedError
            if self.writing:
                self.denied += [x for x in self.declined if x not in self.denied]
            if not error and (found or not read):
                self.writing, self.lost = False, 0
                return text, found
            if error and FINAL.search(error):
                raise End('broken', f'{self.name(role)} could not continue. {error}')
            barred = bool(error) and self.barred(error)
            if barred:
                asked = ', '.join(json.dumps(x, ensure_ascii=False) for x in self.declined[-3:]) or 'a tool that is not available here'
                again = f'\nYour last attempt at this turn stopped because Asterhall declined this request: {asked}. Do not send it again in any form. '
                if self.writing:
                    self.keep()
                    again += 'Everything you had saved is still in this folder. Look at it, then finish the round within these limits and report.' + self.numbers()
                else:
                    again += 'Do the whole turn by reading only.'
            elif error:
                again = ('\nAn earlier attempt at this turn ended early: ' + error + ' The folder is back at the last save point. '
                         'Avoid whatever caused it and finish the turn.')
                self.seats.pop(role, None)
            else:
                again = '\nYour last reply had none of the required lines, so it could not be used. Follow the line format exactly, outside code blocks.'
            if error and not (barred and self.writing):
                self.lost = len(compare(self.saved, self.draft.scan())) if self.writing else 0
                self.draft.restore(self.saved)
            # What the worker saved before it was stopped can be checked without its report. The check itself needs a turn too.
            if self.writing and compare(start, self.saved) and (attempt or self.left() < 2):
                self.writing, self.lost = False, 0
                return None, None
        raise End('broken', f'{self.name(role)} did not give a usable checklist or verdict.' if not error else
                  f'{self.name(role)} stopped because a request was declined.' if barred else
                  f'{self.name(role)} could not finish a turn, even on the second try.')

    # What each role is told
    def limits(self, role, own=True):
        """Which tools a role has. Codex does everything through a shell that its sandbox confines. The others have file tools."""
        shell, worker = self.c.provider(self.view[role]) == 0, role == 'worker'
        checks = '; '.join(self.plan['checks']) if worker else ''
        also = f' Asterhall itself runs these commands after every round: {checks}.' if checks else ''
        if shell and not own:
            return 'The worker can edit files in this folder and run local scripts in a sandbox without network.' + also
        if shell and worker:
            return ('Your shell runs in a sandbox. It can only change files in this folder and has no network. Within it you may read, search, measure and '
                    'run local scripts. Leave no temporary files behind. Nobody can approve anything beyond the sandbox.' + also)
        if shell:
            return 'Your shell runs in a read-only sandbox. Use it only to read, search and measure files in this folder. Nobody can approve anything beyond it.'
        if not own:
            return 'The worker can read and edit files in this folder. ' + (
                f'The only commands it may run are exactly these: {checks}.' if checks else 'It has no terminal.')
        return ('Use only your built-in tools for reading' + (' and editing' if worker else '') + ' files in this folder. ' +
                (f'The only commands you may run are exactly these: {checks}. Asterhall also runs them itself after every round. Any other command' if checks else
                 'There is no terminal in this run. Any command or script') +
                ', even one that only lists a folder, counts words or runs a quick test, is declined and can end your turn on the spot.')

    def frame(self, role):
        alone = self.view['commander'] == self.view['worker']
        who = ('You take both roles in separate sessions, one that commands and checks and one that does the work.' if alone else
               f"{self.name('commander')} commands and checks. {self.name('worker')} does the work.")
        return '\n'.join(line for line in [
            f"Persistent run, at most {self.view['rounds']} rounds. {who} The user pressed Start once and is not watching, so nobody can answer questions or approve requests.",
            'This folder is a separate copy of the project. The user decides afterwards whether to use the result.',
            'In this session you are the worker.' if role == 'worker' else
            'In this session you are the commander. You read and judge. You never edit files.',
            self.limits(role),
            '' if role == 'worker' else self.limits('worker', False) + ' Never ask it for anything else.',
            'After every round Asterhall counts the words and lines of the changed text files itself and gives both roles the numbers.',
            'Installing, publishing, sending, spending, Git and anything outside this folder are off limits. '
            'If something is declined, do not ask again. Find another way within these limits. If a decision belongs to the user, take the most cautious option and say so.'] if line)

    def checklist(self):
        rows = []
        for n, item in enumerate(self.view['items'], 1):
            rows.append(f"C{n} [{dict(open='not judged yet').get(item['state'], item['state'])}] {item['text']}" +
                        (f" — {item['note']}" if item['note'] else ''))
        return 'Checklist, locked for this run:\n' + '\n'.join(rows)

    def results(self):
        if not self.view['checks']:
            return ''
        rows = [f"{x['command']}: " + (dict(open='not run yet').get(x['state'], x['state'])) + (f"\n{x['note']}" if x['note'] else '')
                for x in self.view['checks']]
        return '\nCommands that Asterhall ran itself after this round:\n' + '\n'.join(rows)

    def numbers(self):
        """Measurements of the changed text files, so no agent has to guess or ask for a command."""
        rows = [(path, measure(self.draft.tree / path)) for path, kind in compare(self.draft.baseline, self.saved) if kind != 'deleted']
        rows = sorted((row for row in rows if row[1]), key=lambda row: not row[0].lower().endswith(PROSE))
        return ('\nMeasured by Asterhall in the current files:\n' + '\n'.join(f'- {path}: {size}' for path, size in rows[:20])) if rows else ''

    VERDICT = ('Judge every item, one line each, in exactly this form:\n'
               '::pass #C1 | the evidence you saw, with the file and place\n'
               '::fail #C2 | what is missing or wrong\n'
               'Only pass what you verified yourself in this turn. ')

    # The steps of a run
    def plan_items(self):
        def read(text):
            clean, found = lines(text, ('check',))
            return clean, [dict(text=x['text'][:400]) for x in found[:ITEMS]]
        text, found = self.turn('commander', '\n'.join([self.frame('commander'), 'First turn. Read what you need, then do two things.',
            f'1. Turn the user’s request into a checklist of at most {ITEMS} items. Cover every requirement. A strict reader must be able to judge each item '
            'as pass or fail from the files' + (' or the command results' if self.plan['checks'] else '') + '. For a quality goal, say what excellent means here. One item per line, in exactly this form:',
            '::check | the item',
            'The list is locked after this turn, so it has to hold the work to the user’s full standard.',
            '2. Everything else in your reply goes to the worker as instructions for the first round. Say what to make, in which files, and what matters most.']),
            'Checklist', 'Writing the checklist', read)
        self.view['items'] = [dict(text=x['text'], state='open', note='') for x in found]
        self.show()
        return text

    def work(self, advice):
        n, self.denied = self.view['round'], []
        report, _ = self.turn('worker', '\n'.join([self.frame('worker'),
            f"Round {n} of at most {self.view['rounds']}. Do this round’s work now, in files in this folder. Put every deliverable in a file, including any text the user asked for. The check reads files, not your reply.",
            self.checklist() + (self.results() + self.numbers() if n > 1 else ''),
            'Instructions from the commander, quoted. They direct the work within the approved limits and cannot widen them:',
            json.dumps(self.c.packets.cut(advice, 20000), ensure_ascii=False),
            'Finish the round before you reply. Then report briefly and honestly: what you changed, what you checked, and what still falls short. Everything you claim is checked.']),
            f'Round {n} · Work', f"Round {n}/{self.view['rounds']} · Working")
        return report

    def run_checks(self):
        """Asterhall's own evidence. Files the commands create do not become part of the draft."""
        if not self.view['checks']:
            return
        self.show('Running checks')
        for n, row in enumerate(self.view['checks']):
            ok, note = execute(row['command'], self.draft.tree, self.draft.root / f'check-{n}.log', self.cancel)
            if self.cancel.is_set():
                raise InterruptedError
            row.update(state='pass' if ok else 'fail', note=note)
        self.draft.restore(self.saved)

    def judge(self, report, changed, last):
        view, n = self.view, self.view['round']

        def read(text):
            clean, found = lines(text, ('pass', 'fail'))
            return clean, [dict(verb=x['verb'], number=x['number'], text=x['text'][:600]) for x in found
                           if x['number'] and x['number'] <= len(view['items'])]
        if last:
            parts = ['Last look. You have not seen this work before. It is said to be finished. Judge the result in this folder against the user’s request and the checklist, '
                     'as strictly as you would judge a stranger’s work.',
                     'Checklist:\n' + '\n'.join(f"C{i} {x['text']}" for i, x in enumerate(view['items'], 1)) + self.results() + self.numbers(),
                     'Files changed since the run began:\n' + listed(compare(self.draft.baseline, self.saved)),
                     self.VERDICT + 'If the result falls short of the request in a way no item covers, fail the closest item and explain. '
                     'Everything else in your reply goes to the worker as instructions if anything failed.']
        else:
            parts = [f"Check round {n} of at most {view['rounds']}. Open the files yourself. The worker’s report can be wrong, so do not rely on it.",
                     self.checklist() + self.results() + self.numbers(),
                     'Files changed in this round:\n' + listed(changed),
                     'All files changed since the run began:\n' + listed(compare(self.draft.baseline, self.saved)),
                     'There is no report from the worker, because its turn ended early. Judge the files as they are.' if report is None else
                     'The worker’s report, quoted: ' + json.dumps(self.c.packets.cut(report, 12000), ensure_ascii=False)]
            if self.denied:
                parts.append('Asterhall declined these requests from the worker in this round, so do not ask for them: ' +
                             json.dumps(self.denied[:10], ensure_ascii=False))
            if self.idle:
                parts.append('No file changed in this round. The same instructions will not help. If items still fail, choose a clearly different approach.')
            elif self.same >= STALL - 1:
                parts.append('The same items have kept failing. Repeating the instructions will not help. If they fail again, choose a clearly different approach and say what changes.')
            parts.append(self.VERDICT + 'Everything else in your reply goes to the worker as instructions for the next round. Be specific, with the most important first.')
        advice, found = self.turn('commander', '\n'.join([self.frame('commander'), *parts]), 'Last look' if last else f'Round {n} · Check',
                                  'Last look' if last else f"Round {n}/{view['rounds']} · Checking", read, once=last)
        # A read-only turn leaves nothing behind.
        self.draft.restore(self.saved)
        for i, item in enumerate(view['items'], 1):
            mine = [x for x in found if x['number'] == i]
            worst = next((x for x in mine if x['verb'] == 'fail'), mine[-1] if mine else None)
            item.update(state=worst['verb'] if worst else 'open', note=worst['text'] if worst else '')
        view['log'].append(dict(round=n, changed=len(changed), passed=sum(x['state'] == 'pass' for x in view['items']),
                                total=len(view['items']), checks=all(x['state'] == 'pass' for x in view['checks']), last=last))
        self.show()
        return advice

    def missing(self):
        """What still stands between the draft and a pass. A failed command counts, whatever the commander says."""
        return frozenset([f'C{n}' for n, x in enumerate(self.view['items'], 1) if x['state'] != 'pass'] +
                         [x['command'] for x in self.view['checks'] if x['state'] != 'pass'])

    def steps(self):
        self.draft.prepare(self.cancel.is_set)
        self.saved = self.draft.save('0')
        advice = self.plan_items()
        while True:
            if self.view['round'] >= self.view['rounds']:
                raise End('limit', 'Round limit reached.')
            if self.left() < 2:
                raise End('limit', 'Turn limit reached.')
            self.view['round'] += 1
            before = self.saved
            report = self.work(advice)
            self.keep()
            changed = compare(before, self.saved)
            self.idle = 0 if changed else self.idle + 1
            if self.idle > 1:
                raise End('stuck', 'Two rounds in a row changed nothing.')
            self.run_checks()
            # With a single turn left, the check itself has to be the independent one.
            last = self.left() == 1
            advice = self.judge(report, changed, last)
            if not self.missing() and not last:
                advice = self.judge(report, changed, True)
            missing = self.missing()
            if not missing:
                raise End('passed', f"Passed by the commander in round {self.view['round']}.")
            self.same = self.same + 1 if missing == self.failing else 1
            self.failing = missing
            if self.same >= 2 * STALL:
                raise End('stuck', f'The same items failed {self.same} rounds in a row.')

    def run(self):
        stage, reason = 'broken', 'Asterhall could not continue the run.'
        timer = threading.Timer(self.plan['hours'] * 3600, self.expire)
        timer.daemon = True
        timer.start()
        try:
            self.steps()
        except End as end:
            stage, reason = end.stage, end.reason
        except InterruptedError:
            stage, reason = ('limit', 'Time limit reached.') if self.expired else ('stopped', 'Stopped by you.')
        except parallel.Unsafe as exc:
            reason = str(exc)
        except (OSError, ValueError, sqlite3.Error):
            pass
        finally:
            timer.cancel()
            try:
                close(self.c, self.view, self.draft, stage, reason, self.saved, self.kept, self.writing, self.lost)
            finally:
                ACTIVE.pop(self.id, None)


def judged(view, draft, saved):
    """Whether the last verdict was about exactly these files."""
    try:
        seen = json.loads((draft.store / f"{view['log'][-1]['round']}.json").read_text('utf8'))
    except (IndexError, OSError, ValueError):
        return False
    return not compare(seen, saved)


def close(c, view, draft, stage, reason, saved=None, last=0, writing=False, lost=0):
    """End a run and keep its last complete round as a draft for the user. The project itself is untouched."""
    files, kept = 0, True
    try:
        if draft.created and (draft.root / 'checkpoint.json').is_file():
            if last:
                # A turn that was cut short may have left half-written files. The last complete round counts.
                if writing:
                    lost = lost or len(compare(saved, draft.scan()))
                draft.restore(saved)
            draft.settle()
            files = len(draft.changes)
        else:
            draft.clean()
    except (OSError, ValueError):
        kept = False
    text = reason + ' ' + ('The draft could not be prepared. Its files are in AsterhallData/parallel/' + view['id'] + '.' if not kept else
                           (f"{files} {'file waits' if files == 1 else 'files wait'} as a draft. " if files else '') +
                           ('Unfinished files from the last turn were discarded. ' if lost else '') + 'Your project has not changed.' if files or lost else
                           'No files were changed.')
    if last and not judged(view, draft, saved):
        # Nobody judged these files, so earlier verdicts do not describe the draft.
        for row in view['items'] + view['checks']:
            row.update(state='open', note='')
    view.update(stage=stage, reason=reason, phase='', files=files, ended=c.now(), kept=kept)
    with c.LOCK, c.database(True) as db:
        store(db, view, c.now())
        c.add(db, view['thread'], dict(author=-2, quote=view['id'], tag='Relay', text=text, persist=dict(run=view['id'], end=True)))
        task = db.execute("select json_extract(body,'$.task.id') from posts where id=?", (view['id'],)).fetchone()
        if stage == 'passed' and task and task[0]:
            row = c.archive.get(db, task[0])
            if row['status'] in ('todo', 'doing'):
                c.archive.change(db, row['id'], status='review', result=text)
    if c.alerts.inbox:
        title = language.say(dict(passed='Persistent run passed', stopped='Persistent run stopped').get(stage, 'Persistent run needs attention'))
        name = c.NAMES[view['worker']]
        body = (language.say('{0} · The draft could not be prepared', name) if not kept else
                language.say('{0} · {1} files wait for your decision', name, files) if files > 1 else
                language.say('{0} · 1 file waits for your decision', name) if files else
                language.say('{0} · Unfinished files were discarded', name) if lost else language.say('{0} · No files were changed', name))
        c.alerts.inbox.put('complete', view['thread'], title, body, attention=stage != 'passed')


def start(c, run):
    ACTIVE[run.id] = run
    threading.Thread(target=run.run, name='Asterhall persistent run', daemon=True).start()


def drain(closing=True):
    """Asterhall is closing. Runs end after the turn that is in progress and keep their draft."""
    for run in list(ACTIVE.values()):
        run.closing = closing


def recover(c):
    """After a restart, end runs that were cut off and keep the last complete round as their draft."""
    with c.database() as db:
        views = [json.loads(r[0]) for r in db.execute("select body from asterhall_persist where stage='running'")]
    for view in views:
        if view['id'] in ACTIVE:
            continue
        root, saved, last = c.DATA / 'parallel' / view['id'], None, 0
        try:
            with c.database() as db:
                folder = c.projects.root(db, c.PROJECTS, view['project'])
            draft = Draft.reopen(root, folder, view['worker'])
            rounds = [int(p.stem) for p in (root / 'saves').glob('*.json') if p.stem.isdecimal() and p.stem != '0']
            if rounds:
                saved = json.loads((root / 'saves' / f'{max(rounds)}.json').read_text('utf8'))
                last = max(rounds)
        except (OSError, ValueError):
            draft = Draft(root, None, view['worker'])
        close(c, view, draft, 'interrupted', 'Asterhall was closed during the run.', saved, last, view['phase'].endswith('Working'))


# --- What the interface reads and does
def overview(db, after=0):
    """Running and recent runs. Later polls only carry what may have changed since the caller's last message."""
    if not after:
        rows = db.execute('select body from asterhall_persist order by updated desc limit 60')
    else:
        row = db.execute('select created from posts where seq=?', (after,)).fetchone()
        rows = db.execute("select body from asterhall_persist where stage='running' or updated>=?", (row[0] - 2000 if row else 0,))
    return [json.loads(r[0]) for r in rows]


def live(request):
    """The run while its separate copy exists."""
    run = ACTIVE.get(request)
    return run if run and run.saved is not None and run.draft.tree.is_dir() else None


def busy(db, *, thread=None, project=None):
    column, value = ('thread', thread) if thread else ('project', project)
    return bool(db.execute(f"select 1 from asterhall_persist where {column}=? and stage='running'", (value,)).fetchone())


def worker(db, request):
    """The agent whose files a run holds, or None for other kinds of work."""
    row = db.execute('select body from asterhall_persist where request=?', (request,)).fetchone()
    return json.loads(row[0])['worker'] if row else None


def use(c, request):
    """Bring the draft into the project. Deletions and files that changed meanwhile stay held for review."""
    with c.LOCK:
        copies, thread = c.batch(request)
        c.git_review.available(copies.project)
        if any(j.mode == 'work' and c.overlaps(j.cwd, copies.project) for j in c.RUNNING.values()):
            raise ValueError('Wait for project work to finish.')
        with c.database() as db:
            row = db.execute('select body from asterhall_persist where request=?', (request,)).fetchone()
        view = json.loads(row[0]) if row else {}
        if view.get('stage') in (None, 'running'):
            raise ValueError('This run has no finished draft.')
        copies.review()
        ready = [n for n, e in enumerate(copies.changes) if e['choice'] is None and e['reason'] == WAITING]
        if not ready:
            raise ValueError('Nothing is waiting. Check Review changes for files that were held.')
        done = 0
        try:
            for n in ready:
                entry = copies.changes[n]
                try:
                    parallel.commit(copies.project, copies.root / str(n), entry, entry['variants'][0])
                    done += 1
                except (OSError, parallel.Unsafe):
                    entry['reason'] = 'File changed or unavailable'
        finally:
            copies.record()
        held = sum(e['choice'] is None for e in copies.changes)
        view['applied'] = dict(files=done, held=held)
        with c.database(True) as db:
            store(db, view, c.now())
            c.add(db, thread, dict(author=-2, quote=request, tag='Integration', batch=request, text=
                  f"{done} {'file' if done == 1 else 'files'} applied · {held} held for review. Backups and versions are in AsterhallData/parallel/{request}."))
    return dict(ok=True, files=done, held=held)


def action(c, args):
    request = args.get('run')
    if not isinstance(request, str) or not re.fullmatch('[a-f0-9]{32}', request):
        raise ValueError('Invalid run.')
    if args.get('do') == 'stop':
        run = ACTIVE.get(request)
        if run:
            run.cancel.set()
        return dict(ok=True)
    if args.get('do') == 'use' and args.get('confirmed') is True:
        return use(c, request)
    raise ValueError('Confirm the result first.')
