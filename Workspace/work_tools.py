"""Turn-scoped channels for local Codex turns and Claude Code Work jobs."""
import json
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

import sessions


class BridgeError(Exception):
    pass


def failure(detail):
    # Do not send raw CLI logs, command output, or account details to the chat.
    s = str(detail).lower()
    if re.search(r'quota|usage limit|rate.limit|\b429\b', s):
        return 'The provider reported a usage limit. Check your account before retrying.'
    if re.search(r'sandbox|permission|access denied|not authorized|approval|0xc0000022', s):
        return 'The tool was blocked by a permission or sandbox policy. Check the request and project folder.'
    if re.search(r'\b401\b|unauthenticated|authentication|sign.?in|log.?in|invalid.api.key', s):
        return 'Sign in through the local CLI before retrying.'
    if re.search(r'unsupported.model|invalid.model|model.not.found|effort', s):
        return 'Check the agent’s model and effort settings.'
    return 'The provider did not complete the Work request. Check its local CLI and try again.'


class Channel:
    def __init__(self, job, proc, prompt, work=True):
        self.job, self.proc, self.prompt, self.work = job, proc, prompt, work
        self.seat = getattr(job, 'session', None)
        self.pending = {}
        self.denied = False

    def send(self, **event):
        self.proc.stdin.write(json.dumps(event, ensure_ascii=False).encode('utf8') + b'\n')
        self.proc.stdin.flush()

    def ask(self, request_id, tool, details, reply, *, turn=False):
        if any(rid == request_id for rid, _ in self.pending.values()):
            raise BridgeError('Duplicate approval request. The turn was stopped.')
        text = json.dumps(details, ensure_ascii=False, indent=2)
        if not tool or len(tool) > 100 or not details:
            self.job.permissions.flag('Asterhall blocked a request with incomplete tool details.')
            self.denied = True
            reply(False)
            return
        key = str(uuid.uuid4())
        self.pending[key] = request_id, reply
        self.job.permissions.open(dict(id=key, tool=tool, details=text, turn=turn))

    def withdraw(self, request_id):
        for key, (rid, _) in list(self.pending.items()):
            if rid == request_id:
                self.job.permissions.withdraw(key)
                del self.pending[key]

    def decisions(self):
        while not self.job.cancel.is_set():
            try:
                decision = self.job.permissions.answers.get_nowait()
            except queue.Empty:
                break
            pending = self.pending.pop(decision['id'], None)
            if pending:
                allow = decision.get('allow') is True
                self.denied |= not allow
                pending[1](allow)


def codex_missing(detail):
    return 'no rollout found' in detail or 'thread not found' in detail


class Codex(Channel):
    def start(self, flags):
        self.thread = self.turn = None
        self.changes = {}
        self.messages = []
        self.opening, self.held = 2, False
        self.inputs = []
        for i, flag in enumerate(flags):
            if flag == '--image':
                self.inputs.append(dict(type='localImage', path=flags[i + 1]))
        self.policy = dict(cwd=str(self.job.tree), approvalPolicy='on-request', approvalsReviewer='auto_review')
        self.strict = bool(self.job.permissions.policy)
        if not self.work or self.strict:
            # A plan cannot ask to leave its read-only sandbox. A turn nobody watches cannot leave its project sandbox,
            # because Codex's own reviewer could agree to that without Asterhall.
            self.policy = dict(cwd=str(self.job.tree), approvalPolicy='never')
        if self.job.settings.get('model'):
            self.policy['model'] = self.job.settings['model']
        self.send(id=1, method='initialize', params=dict(
            clientInfo=dict(name='asterhall', version='1.0.0'), capabilities={}))

    def response(self, message):
        rid, result = message.get('id'), message.get('result') or {}
        sandbox = 'workspace-write' if self.work else 'read-only'
        if 'error' in message:
            detail = str((message['error'] or {}).get('message', '')).lower()
            if rid == 2 and self.seat and self.seat.resume and not codex_missing(detail):
                # Codex allows one writer per thread, and the desktop app keeps that place for hours.
                # A copy has the whole history and leaves the original alone.
                self.held = 'active writer' in detail
                self.opening = 5
                self.send(id=5, method='thread/fork', params=dict(
                    self.policy, sandbox=sandbox, threadId=self.seat.native, excludeTurns=True))
                return
            if rid in (2, 5) and self.seat and self.seat.resume:
                if rid == 5 and self.seat.policy == 'continue' and not codex_missing(detail):
                    raise BridgeError('This session is open in another app and could not be copied. Nothing was sent. '
                                      'Close it there and try again.' if self.held else
                                      'Codex could not continue or copy this session. Nothing was sent. '
                                      'Try again, or choose Always start new for this message.')
                # The earlier thread is gone. No turn was sent, so a new thread is safe.
                self.seat.miss()
                self.opening = 4
                self.send(id=4, method='thread/start', params=dict(self.policy, sandbox=sandbox))
                return
            raise BridgeError(failure(message['error']))
        if rid == 1:
            self.send(method='initialized', params={})
            if self.seat and self.seat.resume:
                self.send(id=2, method='thread/resume', params=dict(
                    self.policy, sandbox=sandbox, threadId=self.seat.native, excludeTurns=True))
            else:
                self.send(id=2, method='thread/start', params=dict(self.policy, sandbox=sandbox))
        elif rid == self.opening:
            sandbox = result.get('sandbox') or {}
            reviewer = result.get('approvalsReviewer')
            if not self.work:
                if sandbox.get('type') != 'readOnly' or result.get('approvalPolicy') != 'never':
                    raise BridgeError('Codex could not confirm the read-only sandbox. No turn was sent.')
            elif (sandbox.get('type') != 'workspaceWrite' or sandbox.get('networkAccess') is not False
                    or result.get('approvalPolicy') != self.policy['approvalPolicy']
                    or not self.strict and reviewer not in ('auto_review','guardian_subagent','user')):
                raise BridgeError('Codex could not confirm the project sandbox and approval policy. No turn was sent.')
            # Respect an installed CLI that requires manual approval. Do not retry a submitted turn.
            if self.work and not self.strict:
                self.policy['approvalsReviewer'] = reviewer
                if reviewer == 'user':
                    self.job.phase = 'Working · Manual review'
            self.thread = result['thread']['id']
            if self.job.cancel.is_set():
                raise InterruptedError
            text = self.seat.text(self.prompt) if self.seat else str(self.prompt)
            if self.seat:
                self.seat.native, self.seat.sent, self.seat.copied = self.thread, True, rid == 5
            turn = dict(self.policy, threadId=self.thread, input=[dict(type='text', text=text), *self.inputs],
                        sandboxPolicy=dict(type='workspaceWrite', networkAccess=False) if self.work else
                        dict(type='readOnly', networkAccess=False))
            if self.job.settings.get('effort'):
                turn['effort'] = self.job.settings['effort']
            self.send(id=3, method='turn/start', params=turn)
        elif rid == 3:
            self.turn = result['turn']['id']

    def approve(self, rid, method, params):
        def answer(ok):
            if method == 'item/permissions/requestApproval':
                result = dict(permissions=params['permissions'] if ok else {}, scope='turn')
            else:
                result = dict(decision='accept' if ok else 'decline')
            self.send(id=rid, result=result)

        if method not in ('item/commandExecution/requestApproval', 'item/fileChange/requestApproval',
                          'item/permissions/requestApproval'):
            self.send(id=rid, error=dict(code=-32601, message='Unsupported client request'))
            return
        if not self.turn or params.get('threadId') != self.thread or params.get('turnId') != self.turn:
            answer(False)
            return
        details = {k: params[k] for k in ('cwd', 'reason', 'networkApprovalContext', 'kind')
                   if params.get(k) is not None}
        if method == 'item/commandExecution/requestApproval':
            if not params.get('command') and not params.get('networkApprovalContext'):
                self.job.permissions.flag('Asterhall blocked a command with missing details.')
                answer(False)
                return
            details['command'] = params.get('command')
            self.ask(rid, 'Command', details, answer)
        elif method == 'item/fileChange/requestApproval':
            details['changes'] = params.get('changes') or self.changes.get(params.get('itemId'))
            if not details['changes']:
                self.job.permissions.flag('Asterhall blocked a file edit because Codex did not supply its changes.')
                answer(False)
                return
            if params.get('grantRoot'):
                details['grantRoot'] = params['grantRoot']
            self.ask(rid, 'File change', details, answer)
        else:
            if not params.get('permissions'):
                self.job.permissions.flag('Asterhall blocked an empty permissions request.')
                answer(False)
                return
            details['permissions'] = params['permissions']
            self.ask(rid, 'Additional permissions', details, answer, turn=True)

    def receive(self, msg):
        method, params = msg.get('method'), msg.get('params') or {}
        if not method:
            self.response(msg)
            return
        if 'id' in msg:
            self.approve(msg['id'], method, params)
            return
        if not self.thread or params.get('threadId') != self.thread:
            return
        if method == 'item/autoApprovalReview/completed' and params.get('turnId') == self.turn:
            status = (params.get('review') or {}).get('status')
            if status == 'denied':
                self.job.permissions.flag('Codex Auto Review denied an action.')
            elif status in ('timedOut','aborted'):
                self.job.permissions.flag('A Codex Auto Review ended without approval.')
        elif method == 'thread/tokenUsage/updated' and self.seat:
            usage = params.get('tokenUsage') or {}
            self.seat.fill((usage.get('last') or {}).get('totalTokens'), usage.get('modelContextWindow'))
        elif method == 'serverRequest/resolved':
            self.withdraw(params.get('requestId'))
        elif method == 'turn/started' and not self.turn:
            self.turn = params['turn']['id']
        elif method == 'item/fileChange/patchUpdated' and params.get('turnId') == self.turn:
            self.changes[params['itemId']] = params.get('changes')
        elif method in ('item/started', 'item/completed') and params.get('turnId') == self.turn:
            item = params['item']
            if item.get('type') == 'fileChange':
                self.changes[item['id']] = item.get('changes')
            if method == 'item/completed' and item.get('type') == 'agentMessage':
                self.messages.append(item)
        elif method == 'turn/completed' and params['turn']['id'] == self.turn:
            turn = params['turn']
            if turn.get('status') != 'completed':
                raise BridgeError(failure(turn.get('error')))
            final = [m for m in self.messages if m.get('phase') == 'final_answer']
            return '\n\n'.join(m['text'] for m in (final or self.messages)).strip()


def claude_usage(seat, msg):
    """The last main-thread call shows how full the session is. Turn totals count cached context repeatedly."""
    if not seat:
        return
    if msg.get('type') == 'assistant' and not msg.get('parent_tool_use_id'):
        usage = (msg.get('message') or {}).get('usage') or {}
        parts = [usage.get(k) or 0 for k in ('input_tokens', 'cache_read_input_tokens',
                                           'cache_creation_input_tokens', 'output_tokens')]
        if all(type(n) == int for n in parts):
            seat.fill(sum(parts))
    elif msg.get('type') == 'result':
        sizes = [m.get('contextWindow') for m in (msg.get('modelUsage') or {}).values() if isinstance(m, dict)]
        seat.fill(None, max((n for n in sizes if type(n) == int), default=None))


def claude_missing(detail):
    return 'no conversation found' in str(detail).lower()


class Claude(Channel):
    def start(self, flags):
        text = self.seat.text(self.prompt) if self.seat else str(self.prompt)
        if self.seat:
            self.seat.sent = True
        self.send(type='user', message=dict(role='user', content=text), parent_tool_use_id=None)

    def receive(self, msg):
        kind, rid = msg.get('type'), msg.get('request_id')
        claude_usage(self.seat, msg)
        if kind == 'control_cancel_request':
            self.withdraw(rid)
        elif kind == 'control_request':
            req = msg['request']
            if not rid or req.get('subtype') != 'can_use_tool':
                self.send(type='control_response', response=dict(
                    subtype='error', request_id=rid, error='Unsupported control request'))
                return
            data = req.get('input', req.get('tool_input'))
            def answer(ok):
                result = (dict(behavior='allow', updatedInput=data) if ok else
                          dict(behavior='deny', message='This action was not approved.'))
                self.send(type='control_response', response=dict(
                    subtype='success', request_id=rid, response=result))
            self.ask(rid, req.get('tool_name'), data, answer)
        elif kind == 'result':
            if msg.get('is_error') or msg.get('subtype') != 'success':
                if self.seat and self.seat.resume and claude_missing(msg.get('errors') or msg.get('result')):
                    raise BridgeError(sessions.MISSING)
                raise BridgeError(failure(msg.get('result') or msg.get('errors')))
            return (msg.get('result') or '').strip()


def exchange(job, proc, prompt, agent, flags, timeout=3600, work=True):
    """One provider process and one turn. Never replay a submitted request."""
    bridge = (Codex if agent == 0 else Claude)(job, proc, prompt, work)
    incoming = queue.Queue()
    diagnostics = bytearray()
    drained = threading.Event()

    def read():
        try:
            for line in proc.stdout:
                try:
                    event = json.loads(line)
                except (ValueError, UnicodeError):
                    continue
                if isinstance(event, dict):
                    incoming.put(event)
        except (ValueError, OSError):
            pass
        finally:
            proc.stdout.close()
            incoming.put(None)

    def drain():
        try:
            for line in proc.stderr:
                diagnostics.extend(line[-4000:])
                del diagnostics[:-4000]
        except (ValueError, OSError):
            pass
        finally:
            proc.stderr.close()
            drained.set()

    deadline = time.monotonic() + timeout
    threading.Thread(target=read, daemon=True).start()
    threading.Thread(target=drain, daemon=True).start()
    try:
        bridge.start(flags)
        while not job.cancel.is_set() and time.monotonic() < deadline:
            bridge.decisions()
            try:
                msg = incoming.get(timeout=0.12)
            except queue.Empty:
                continue
            if msg is None:
                # The error stream may finish just after the output stream.
                drained.wait(1)
                if agent == 2 and bridge.seat and bridge.seat.resume and claude_missing(bytes(diagnostics)):
                    raise BridgeError(sessions.MISSING)
                raise BridgeError(failure(bytes(diagnostics)))
            text = bridge.receive(msg)
            if text is not None:
                if not text:
                    raise BridgeError(' '.join(job.permissions.issues) or
                                      ('A tool was declined.' if bridge.denied else 'No final answer returned.'))
                return text, ''
        raise InterruptedError
    except BridgeError as exc:
        return '', str(exc)
    except (KeyError, ValueError, TypeError, BrokenPipeError):
        return '', 'The provider ended the Work connection. Check the local CLI before retrying.'
    finally:
        job.permissions.close()
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def codex_models(binary, env, launch=subprocess.Popen, timeout=20):
    """The models this Codex account can choose. The app server answers from its own catalogue, without a turn."""
    folder = tempfile.mkdtemp(prefix='asterhall-check-')
    proc = launch([str(binary), 'app-server', '--listen', 'stdio://'], cwd=folder, env=env, shell=False, stdin=subprocess.PIPE,
                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    clock = threading.Timer(timeout, proc.kill)
    clock.start()
    try:
        for request in (dict(id=1, method='initialize', params=dict(clientInfo=dict(name='asterhall', version='1.0.0'), capabilities={})),
                        dict(method='initialized', params={}), dict(id=2, method='model/list', params={})):
            proc.stdin.write(json.dumps(request).encode('utf8') + b'\n')
        proc.stdin.flush()
        for line in proc.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get('id') == 2:
                rows = (message.get('result') or {}).get('data') or []
                return [dict(id=r['model'], name=str(r.get('displayName') or r['model']),
                             efforts=[e.get('reasoningEffort') for e in r.get('supportedReasoningEfforts') or []])
                        for r in rows if isinstance(r.get('model'), str) and not r.get('hidden')]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    finally:
        clock.cancel()
        proc.kill()
        proc.wait()
        proc.stdout.close()
        shutil.rmtree(folder, ignore_errors=True)
    return []
