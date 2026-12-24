"""One turn with any harness that speaks the Agent Client Protocol. The harness keeps its own account and settings.

Protocol: https://agentclientprotocol.com/protocol/v1/overview
"""
import ctypes
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import uuid

HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
SIGN_IN = -32000        # Defined by the protocol.
# Modes are named by each harness. These patterns look at the name and ID, never at the description.
READING = re.compile(r'\b(plan|planning|planner|architect|read ?only|spec)\b')
TALKING = re.compile(r'^(ask|chat)$')
LOOSE = re.compile(r'yolo|bypass|accept|full ?(access|auto)|auto|danger|unattended|dont ?ask|never|brave|skip|turbo|always')
LOOKS = ('read', 'search', 'fetch', 'think')
CHANGES = ('edit', 'delete', 'move')
LABELS = dict(read='Read file', search='Search', fetch='Fetch', edit='File change', delete='Delete', move='Move',
              execute='Run command', switch_mode='Change mode')


class SessionError(Exception):
    pass


def plain(*words):
    """'acceptEdits', 'read-only' and '…/session-modes#plan' become ordinary lowercase words."""
    text = ' '.join(re.split(r'[#/]', str(w))[-1] for w in words if w)
    return re.sub(r'[\s_\-]+', ' ', re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', text)).strip().lower()


def values(option):
    """The choices of a selector, with groups flattened."""
    rows = []
    for row in option.get('options') or []:
        rows.extend(row['options'] if isinstance(row.get('options'), list) else [row])
    return [dict(id=r['value'], name=str(r.get('name') or r['value'])) for r in rows if isinstance(r.get('value'), str)]


class Session:
    """The connection and the parts every ACP harness shares. Subclasses only change what is special about theirs."""

    def __init__(self, job, proc, work, name='The harness'):
        self.job, self.proc, self.work, self.name = job, proc, work, name
        self.group = Group(proc)
        self.number = 0
        self.session = None
        self.queue = queue.Queue()
        self.parts, self.earlier = [], []
        self.tools, self.requests, self.declined = {}, {}, set()
        self.refused = self.replaying = self.reading = False
        self.able, self.about, self.options, self.modes, self.models = {}, {}, [], {}, {}
        self.mode = None
        threading.Thread(target=self.read, daemon=True).start()

    # --- Transport
    def read(self):
        try:
            for line in self.proc.stdout:
                try:
                    packet = json.loads(line)
                except (ValueError, UnicodeError):
                    continue
                if isinstance(packet, dict) and packet.get('jsonrpc') == '2.0':
                    self.queue.put(packet)
        except (OSError, ValueError):
            pass
        finally:
            self.queue.put(None)

    def send(self, **packet):
        data = json.dumps(dict(jsonrpc='2.0', **packet), ensure_ascii=False)
        self.proc.stdin.write(data.encode('utf8') + b'\n')
        self.proc.stdin.flush()

    def rpc(self, method, params, timeout=60):
        self.number += 1
        self.send(id=self.number, method=method, params=params)
        deadline = time.monotonic() + timeout
        while True:
            if self.job.cancel.is_set() or time.monotonic() >= deadline:
                self.stop()
                raise SessionError(f'{self.name} stopped.' if self.job.cancel.is_set() else f'{self.name} timed out during {method}.')
            while not self.job.permissions.answers.empty():
                reply = self.job.permissions.answers.get_nowait()
                request = self.requests.pop(reply['id'], None)
                if request:
                    self.decision(request, reply.get('allow') is True)
            try:
                packet = self.queue.get(timeout=.15)
            except queue.Empty:
                continue
            if packet is None:
                raise SessionError(self.closed(method))
            if 'method' in packet:
                self.incoming(packet)
                continue
            if packet.get('id') != self.number:
                continue
            if 'error' in packet:
                raise SessionError(self.diagnostic(packet['error'], method))
            return packet.get('result') or {}

    def stop(self):
        if self.session:
            self.send(method='session/cancel', params=dict(sessionId=self.session))

    def closed(self, method):
        return f'{self.name} closed its connection during {method}. Start it once in a terminal to see why.'

    def diagnostic(self, error, stage):
        """Raw errors may contain conversation text, paths or account details, so only their kind is reported."""
        text = json.dumps(error, ensure_ascii=False).lower()
        code = error.get('code') if isinstance(error, dict) else None
        if code == SIGN_IN or re.search(r'auth_required|authentication required|unauthenticated|unauthorized|not logged in|sign.?in|log.?in|api.?key', text):
            return f'Sign in to {self.name} on this PC, then retry.'
        if re.search(r'rate.?limit|quota|usage limit|insufficient.balance|\b429\b', text):
            return f'{self.name} reported a usage limit. Check the account before retrying.'
        if stage in ('session/set_config_option', 'session/set_mode', 'session/set_model') or 'model_not_found' in text:
            return f'{self.name} did not accept the chosen model, effort or mode. No prompt was sent.'
        if re.search(r'econnreset|connection refused|network error|timed out|fetch failed|enotfound', text):
            return f'{self.name} could not reach its service. Check the connection.'
        return f'{self.name} failed during {stage}. No request was replayed.'

    # --- Requests and updates from the harness
    def decision(self, request, allow):
        number, yes, no, call = request
        option = yes if allow else no
        if not allow:
            self.refused = True
            self.declined.add(call)
        self.send(id=number, result=dict(outcome=dict(outcome='selected', optionId=option) if option else dict(outcome='cancelled')))

    def incoming(self, packet):
        params = packet.get('params') or {}
        method = packet.get('method')
        scoped = bool(self.session and params.get('sessionId') == self.session)
        if 'id' in packet:
            if method != 'session/request_permission' or not scoped:
                self.send(id=packet['id'], error=dict(code=-32601, message='Unsupported client request'))
                return
            choices = {}
            for option in params.get('options') or []:
                choices.setdefault(option.get('kind'), option.get('optionId'))
            call = params.get('toolCall') or {}
            info = {**self.tools.get(call.get('toolCallId'), {}), **{k: v for k, v in call.items() if v is not None}}
            self.permission((packet['id'], choices.get('allow_once'), choices.get('reject_once'), call.get('toolCallId')), info)
        elif method == 'session/update' and scoped and not self.replaying:
            self.update(params.get('update') or {})

    def permission(self, request, info):
        """Show the request to the user. Planning turns decline anything that is more than a look."""
        kind = info.get('kind') or 'other'
        if not self.work and kind not in LOOKS:
            return self.decision(request, False)
        if not request[1]:
            self.job.permissions.flag(f'{self.name} only offered a permanent approval, so Asterhall declined it.')
            return self.decision(request, False)
        title, given = str(info.get('title') or ''), info.get('rawInput')
        changes = [{k: c.get(k) for k in ('path', 'oldText', 'newText') if c.get(k) is not None}
                   for c in info.get('content') or [] if isinstance(c, dict) and c.get('type') == 'diff']
        notes = [c['content']['text'] for c in info.get('content') or [] if isinstance(c, dict) and c.get('type') == 'content'
                 and isinstance(c.get('content'), dict) and isinstance(c['content'].get('text'), str)]
        files = [f['path'] for f in info.get('locations') or [] if isinstance(f, dict) and f.get('path')]
        tool, details = LABELS.get(kind, 'Tool'), dict(action=title, files=files, input=given, changes=changes, notes=notes)
        details = {k: v for k, v in details.items() if v not in (None, '', [], {})}
        if not details:
            self.job.permissions.flag(f'{self.name} did not provide a reviewable action.')
            return self.decision(request, False)
        if set(details) == {'action'}:
            details['note'] = 'The harness gave no further details.'
        if kind == 'read' and isinstance(given, dict) and info.get('name'):
            # Asterhall recognises literal reads of project text by the reader's own name and input.
            tool, details = str(info['name']), given
        key = str(uuid.uuid4())
        self.requests[key] = request
        self.job.permissions.open(dict(id=key, tool=tool, details=json.dumps(details, indent=2, ensure_ascii=False)))

    def update(self, update):
        kind = update.get('sessionUpdate')
        if kind == 'agent_message_chunk':
            content = update.get('content') or {}
            if content.get('type') == 'text':
                self.parts.append(content['text'])
        elif kind == 'usage_update' and getattr(self.job, 'session', None):
            self.job.session.fill(update.get('used'), update.get('size'))
        elif kind == 'tool_call':
            self.tools[update.get('toolCallId')] = update
            # Keep the final answer separate from tool preambles.
            if ''.join(self.parts).strip():
                self.earlier = self.parts[:]
            self.parts.clear()
            self.watch(update)
        elif kind == 'tool_call_update':
            known = self.tools.setdefault(update.get('toolCallId'), {})
            known.update({k: v for k, v in update.items() if v is not None})
            self.watch(known)
        elif kind == 'current_mode_update':
            self.moved(update.get('currentModeId'))
        elif kind == 'config_option_update' and isinstance(update.get('configOptions'), list):
            self.options = update['configOptions']
            option = self.option('mode')
            if option:
                self.moved(option.get('currentValue'))

    def moved(self, mode):
        if self.mode is not None and mode != self.mode and not self.work and self.reading:
            self.stop()
            raise SessionError(f'{self.name} left its read-only mode during a Plan turn. Asterhall stopped it.')

    def watch(self, call):
        """Last line of defence for Plan turns: a harness that changes project files without asking is stopped."""
        if self.work or call.get('kind') not in CHANGES or call.get('status') != 'completed' or call.get('toolCallId') in self.declined:
            return
        paths = [p.get('path') for p in [*(call.get('locations') or []), *(call.get('content') or [])] if isinstance(p, dict) and p.get('path')]
        root = os.path.normcase(os.path.abspath(self.job.tree))
        inside = [p for p in paths if os.path.normcase(os.path.abspath(os.path.join(root, str(p)))).startswith(root + os.sep)]
        if inside or not paths and not self.reading:
            self.stop()
            raise SessionError(f'{self.name} changed files during a Plan turn. Asterhall stopped it. Check the project folder.')

    # --- A session
    def option(self, category):
        """Categories are optional in the protocol, so a selector named after one counts as well."""
        rows = [o for o in self.options if isinstance(o, dict) and o.get('type', 'select') == 'select']
        return next((o for o in rows if o.get('category') == category), None) or next((o for o in rows if o.get('id') == category), None)

    def learn(self, result):
        if isinstance(result.get('configOptions'), list):
            self.options = result['configOptions']
        if isinstance(result.get('modes'), dict):
            self.modes = result['modes']
        if isinstance(result.get('models'), dict):
            self.models = result['models']

    def initialize(self):
        init = self.rpc('initialize', dict(protocolVersion=1, clientCapabilities={}, clientInfo=dict(name='Asterhall', version='1')))
        if init.get('protocolVersion') != 1:
            raise SessionError(f'{self.name} uses an unsupported ACP version.')
        self.able, self.about = init.get('agentCapabilities') or {}, init.get('agentInfo') or {}

    def folders(self):
        params = dict(cwd=str(self.job.tree), mcpServers=[])
        extra = getattr(self.job, 'input_root', None)
        if extra and (self.able.get('sessionCapabilities') or {}).get('additionalDirectories') is not None:
            params['additionalDirectories'] = [extra]
        return params

    def open(self):
        self.initialize()
        seat = getattr(self.job, 'session', None)
        result = self.reopen(seat) if seat and seat.resume else None
        if result is None:
            result = self.rpc('session/new', self.folders())
            self.session = result.get('sessionId')
            if not isinstance(self.session, str) or not self.session:
                raise SessionError(f'{self.name} did not open an ACP session.')
            if seat:
                seat.native = self.session
        self.learn(result)
        self.choose_mode()
        self.choose_model()

    def open_empty(self):
        result = self.rpc('session/new', self.folders())
        self.session = result.get('sessionId')
        self.learn(result)

    def offer(self):
        """What an agent on this harness can choose from."""
        option, thinking, mode = self.option('model'), self.option('thought_level'), self.option('mode')
        models = values(option) if option else [
            dict(id=m['modelId'], name=str(m.get('name') or m['modelId'])) for m in self.models.get('availableModels') or [] if m.get('modelId')]
        modes = values(mode) if mode else [dict(id=m['id'], name=str(m.get('name') or '')) for m in self.modes.get('availableModes') or [] if m.get('id')]
        sessions = self.able.get('sessionCapabilities') or {}
        return dict(models=models[:300], model=str((option.get('currentValue') if option else self.models.get('currentModelId')) or ''),
                    efforts=[v['id'] for v in values(thinking)] if thinking else [],
                    readOnly=any(READING.search(plain(m['name'], '|', m['id'])) for m in modes),
                    resumes=self.able.get('loadSession') is True or sessions.get('resume') is not None)

    def reopen(self, seat):
        """Return to an earlier session. No prompt has been sent, so a refusal can safely start a new one."""
        resume = (self.able.get('sessionCapabilities') or {}).get('resume') is not None
        if resume or self.able.get('loadSession') is True:
            self.session, self.replaying = seat.native, True
            try:
                return self.rpc('session/resume' if resume else 'session/load', dict(self.folders(), sessionId=seat.native))
            except SessionError:
                if self.job.cancel.is_set():
                    raise
            finally:
                self.replaying = False
        self.session = None
        seat.miss()
        return None

    def set(self, option, value):
        self.learn(self.rpc('session/set_config_option', dict(sessionId=self.session, configId=option['id'], value=value)))

    def choose_mode(self):
        """Plan turns use a read-only mode where there is one. Work turns use one that asks before it acts."""
        option = self.option('mode')
        if option:
            modes, current = values(option), option.get('currentValue')
        else:
            modes = [dict(id=m['id'], name=str(m.get('name') or m['id'])) for m in self.modes.get('availableModes') or [] if m.get('id')]
            current = self.modes.get('currentModeId')
        if not modes:
            return
        label = {m['id']: plain(m['name'], '|', m['id']) for m in modes}
        reads = [k for k, t in label.items() if READING.search(t)]
        talks = [k for k, t in label.items() if k not in reads and any(TALKING.match(p.strip()) for p in t.split('|'))]
        if self.work:
            asks = [k for k, t in label.items() if k not in reads and not LOOSE.search(t)]
            asks = [k for k in asks if k not in talks] or asks
            if not asks:
                raise SessionError(f'{self.name} has no mode that asks before it acts. No prompt was sent.')
            wanted = current if current in asks else asks[0]
        else:
            self.reading = bool(reads)
            asks = [k for k, t in label.items() if not LOOSE.search(t)]
            if not reads and not asks:
                raise SessionError(f'{self.name} has no mode that asks before it acts. No prompt was sent.')
            wanted = (reads or talks or [current] * (current in asks) or asks)[0]
        if wanted != current:
            if option:
                self.set(option, wanted)
            else:
                self.rpc('session/set_mode', dict(sessionId=self.session, modeId=wanted))
        self.mode = wanted

    def choose_model(self):
        model, effort = self.job.settings.get('model'), self.job.settings.get('effort')
        if model:
            option = self.option('model')
            if option and any(v['id'] == model for v in values(option)):
                if option.get('currentValue') != model:
                    self.set(option, model)
            elif not option and any(m.get('modelId') == model for m in self.models.get('availableModels') or []):
                # Harnesses from before the selector existed.
                if self.models.get('currentModelId') != model:
                    self.rpc('session/set_model', dict(sessionId=self.session, modelId=model))
            else:
                raise SessionError(f'{self.name} does not offer the chosen model. Check the agent card. No prompt was sent.')
        if effort:
            option = self.option('thought_level')
            if not option or not any(v['id'] == effort for v in values(option)):
                raise SessionError(f'{self.name} does not offer the chosen effort. Check the agent card. No prompt was sent.')
            if option.get('currentValue') != effort:
                self.set(option, effort)

    def prompt(self, text):
        seat = getattr(self.job, 'session', None)
        if seat:
            text = seat.text(text)
            seat.sent = True
        result = self.rpc('session/prompt', dict(sessionId=self.session, prompt=[dict(type='text', text=text)]), 3600)
        answer = ''.join(self.parts).strip() or ''.join(self.earlier).strip()
        if result.get('stopReason') != 'end_turn' or not answer:
            raise SessionError(self.unfinished())
        return answer

    def unfinished(self):
        if self.refused:
            return f'{self.name} needed a tool outside this turn’s permissions.'
        return f'{self.name} ended without a complete answer. Check its model or connection.'

    def finish(self):
        """Close the session politely where the harness supports it."""
        if (self.able.get('sessionCapabilities') or {}).get('close') is not None:
            self.send(id=self.number + 1, method='session/close', params=dict(sessionId=self.session))

    def close(self):
        self.job.permissions.close()
        try:
            if self.session and not self.job.cancel.is_set():
                self.finish()
        except OSError:
            pass
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        # A helper left behind would keep the output pipe open, and closing it here would wait forever.
        self.group.end()
        self.proc.stdout.close()


class Group:
    """Everything a harness starts ends with its turn. npm commands run through a batch file that would leave Node behind."""

    def __init__(self, proc):
        self.handle = None
        if os.name != 'nt' or not hasattr(proc, '_handle'):
            return
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateJobObjectW.restype = ctypes.c_void_p
        kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p)
        kernel.SetInformationJobObject.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)
        kernel.AssignProcessToJobObject.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)

        class Limits(ctypes.Structure):     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
            _fields_ = [('times', ctypes.c_int64 * 2), ('flags', ctypes.c_uint32), ('sets', ctypes.c_size_t * 2),
                        ('active', ctypes.c_uint32), ('affinity', ctypes.c_size_t), ('priority', ctypes.c_uint32 * 2),
                        ('io', ctypes.c_uint64 * 6), ('memory', ctypes.c_size_t * 4)]

        handle = kernel.CreateJobObjectW(None, None)
        if not handle:
            return
        limits = Limits(flags=0x2000)       # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if (kernel.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
                and kernel.AssignProcessToJobObject(handle, int(proc._handle))):
            self.handle, self.kernel = handle, kernel
        else:
            kernel.CloseHandle(handle)

    def end(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def environment(i):
    """The user's own environment, with the current PATH so batch launchers find their runtime."""
    import discovery
    import harnesses
    env = os.environ.copy()
    env['PATH'] = os.pathsep.join(map(str, discovery.search_path()))
    env.update(harnesses.spec(i).get('env') or {})
    return env


def exchange(job, proc, prompt, work, name):
    """One harness process and one turn. Never replay a submitted request."""
    session = Session(job, proc, work, name)
    try:
        session.open()
        return session.prompt(prompt), ''
    except SessionError as exc:
        return '', str(exc)
    except (ValueError, KeyError, AttributeError, TypeError, OSError):
        return '', f'{name} returned an invalid ACP response.'
    finally:
        session.close()


def check(i, launch=subprocess.Popen, timeout=45, model=''):
    """Connect, open an empty session and read what the harness offers. No prompt is sent, so no quota is used.

    Efforts can depend on the model. They are read for the usual model and, on request, for one more."""
    import antigravity
    import discovery
    import harnesses
    name = harnesses.name(i)
    try:
        argv = discovery.harness_command(i)
    except OSError:
        return dict(ok=False, note=f'{name} was not found on this PC.')
    cancel, folder = threading.Event(), tempfile.mkdtemp(prefix='asterhall-check-')
    job = SimpleNamespace(tree=folder, cancel=cancel, permissions=antigravity.Permissions(), settings={}, session=None)
    try:
        proc = launch(argv, cwd=folder, env=environment(i), shell=False, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                      stderr=subprocess.DEVNULL, creationflags=HIDDEN)
    except OSError:
        shutil.rmtree(folder, ignore_errors=True)
        return dict(ok=False, note=f'{name} could not start.')
    session, clock, found = Session(job, proc, False, name), threading.Timer(timeout, cancel.set), {}
    clock.start()
    try:
        session.initialize()
        found = dict(version=str(session.about.get('version') or '')[:40])
        session.open_empty()
        offer = session.offer()
        limits = {'': offer['efforts'], offer['model']: offer['efforts']}
        if model and model not in limits and any(m['id'] == model for m in offer['models']):
            job.settings = dict(model=model)
            session.choose_model()
            limits[model] = session.offer()['efforts']
        return dict(found, ok=True, note='', **dict(offer, limits=limits))
    except SessionError as exc:
        return dict(found, ok=False, note=f'{name} did not answer in time.' if cancel.is_set() else str(exc))
    except (ValueError, KeyError, AttributeError, TypeError, OSError):
        return dict(found, ok=False, note=f'{name} did not answer as an ACP harness. Check the command.')
    finally:
        clock.cancel()
        session.close()
        shutil.rmtree(folder, ignore_errors=True)
