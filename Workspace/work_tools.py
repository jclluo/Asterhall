"""Turn-scoped approval channels for local Codex and Claude Code Work jobs."""
import json
import queue
import re
import subprocess
import threading
import time
import uuid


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
    def __init__(self, job, proc, prompt):
        self.job, self.proc, self.prompt = job, proc, prompt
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


class Codex(Channel):
    def start(self, flags):
        self.thread = self.turn = None
        self.changes = {}
        self.messages = []
        self.inputs = [dict(type='text', text=self.prompt)]
        for i, flag in enumerate(flags):
            if flag == '--image':
                self.inputs.append(dict(type='localImage', path=flags[i + 1]))
        self.policy = dict(cwd=str(self.job.tree), approvalPolicy='on-request', approvalsReviewer='auto_review')
        if self.job.settings.get('model'):
            self.policy['model'] = self.job.settings['model']
        self.send(id=1, method='initialize', params=dict(
            clientInfo=dict(name='asterhall', version='1.0.0'), capabilities={}))

    def response(self, message):
        rid, result = message.get('id'), message.get('result') or {}
        if 'error' in message:
            raise BridgeError(failure(message['error']))
        if rid == 1:
            self.send(method='initialized', params={})
            self.send(id=2, method='thread/start', params=dict(self.policy, sandbox='workspace-write'))
        elif rid == 2:
            sandbox = result.get('sandbox') or {}
            reviewer = result.get('approvalsReviewer')
            if (sandbox.get('type') != 'workspaceWrite' or sandbox.get('networkAccess') is not False
                    or result.get('approvalPolicy') != 'on-request'
                    or reviewer not in ('auto_review','guardian_subagent','user')):
                raise BridgeError('Codex could not confirm the project sandbox and approval policy. No turn was sent.')
            # Respect an installed CLI that requires manual approval. Do not retry a submitted turn.
            self.policy['approvalsReviewer'] = reviewer
            if reviewer == 'user':
                self.job.phase = 'Working · Manual review'
            self.thread = result['thread']['id']
            if self.job.cancel.is_set():
                raise InterruptedError
            turn = dict(self.policy, threadId=self.thread, input=self.inputs,
                        sandboxPolicy=dict(type='workspaceWrite', networkAccess=False))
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


class Claude(Channel):
    def start(self, flags):
        self.send(type='user', message=dict(role='user', content=self.prompt), parent_tool_use_id=None)

    def receive(self, msg):
        kind, rid = msg.get('type'), msg.get('request_id')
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
                raise BridgeError(failure(msg.get('result') or msg.get('errors')))
            return (msg.get('result') or '').strip()


def exchange(job, proc, prompt, agent, flags, timeout=3600):
    """One provider process and one turn. Never replay a submitted request."""
    bridge = (Codex if agent == 0 else Claude)(job, proc, prompt)
    incoming = queue.Queue()
    diagnostics = bytearray()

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
