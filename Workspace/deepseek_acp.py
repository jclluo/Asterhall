"""ACP over the existing DeepSeek Desktop CLI. The provider owns authentication."""
import json
import queue
import re
import subprocess
import threading
import time
import uuid


class SessionError(Exception):
    pass


def diagnostic(error,stage):
    # Raw provider errors may contain conversation text, file paths or private data.
    message=json.dumps(error,ensure_ascii=False).lower()
    if any(word in message for word in ('account_sign_in_required','sign in to deepseek','account_session_expired')):
        return 'The DeepSeek account route requires a current Desktop sign-in. Check the account in DeepSeek Harness.'
    if any(word in message for word in ('rate_limit','rate limit','quota','insufficient_balance','insufficient balance')):
        return 'DeepSeek reported a usage limit. Check the account before retrying.'
    if stage=='session/set_config_option' or 'model_not_found' in message:
        return 'The DeepSeek account does not offer that model or effort. Check the agent card.'
    if any(word in message for word in ('econnreset','connection refused','network error','timed out','fetch failed')):
        return 'DeepSeek could not reach its service. Check the connection.'
    return 'DeepSeek Harness failed during '+stage+'. No request was replayed.'


class Session:
    def __init__(self,job,proc,work):
        self.job,self.proc,self.work=job,proc,work
        self.number=0
        self.session=None
        self.queue=queue.Queue()
        self.parts=[]
        self.tools={}
        self.requests={}
        self.refused=False
        threading.Thread(target=self.read,daemon=True).start()

    def read(self):
        try:
            for line in self.proc.stdout:
                try:packet=json.loads(line)
                except (ValueError,UnicodeError):continue
                if isinstance(packet,dict) and packet.get('jsonrpc')=='2.0':
                    self.queue.put(packet)
        except (OSError,ValueError):pass
        finally:self.queue.put(None)

    def send(self,**packet):
        data=json.dumps(dict(jsonrpc='2.0',**packet),ensure_ascii=False)
        self.proc.stdin.write(data.encode('utf8')+b'\n')
        self.proc.stdin.flush()

    def decision(self,req,allow):
        request_id,yes,no=req
        option=yes if allow else no
        if not allow:self.refused=True
        outcome=dict(outcome='selected',optionId=option) if option else dict(outcome='cancelled')
        self.send(id=request_id,result=dict(outcome=outcome))

    def incoming(self,packet):
        params=packet.get('params') or {}
        method=packet.get('method')
        scoped=bool(self.session and params.get('sessionId')==self.session)
        if 'id' in packet:
            if method!='session/request_permission' or not scoped:
                self.send(id=packet['id'],error=dict(code=-32601,message='Unsupported client request'))
                return
            choices={o['kind']:o['optionId'] for o in params.get('options',[])}
            req=(packet['id'],choices.get('allow_once'),choices.get('reject_once'))
            call=params.get('toolCall') or {}
            info={**self.tools.get(call.get('toolCallId'),{}),**call}
            tool=info.get('title','')
            details=json.dumps(info.get('rawInput'),indent=2,ensure_ascii=False)
            if (not req[1] or not tool or info.get('rawInput') is None
                    or not self.work and not re.fullmatch(r'Read|Glob|Grep|read_file|list_dir',tool,re.I)):
                if self.work:self.job.permissions.flag('DeepSeek did not provide a reviewable action.')
                self.decision(req,False)
                return
            key=str(uuid.uuid4())
            self.requests[key]=req
            self.job.permissions.open(dict(id=key,tool=tool,details=details))
        elif method=='session/update' and scoped:
            update=params.get('update') or {}
            kind=update.get('sessionUpdate')
            if kind=='agent_message_chunk':
                content=update.get('content') or {}
                if content.get('type')=='text':
                    self.parts.append(content['text'])
            elif kind=='usage_update' and getattr(self.job,'session',None):
                self.job.session.fill(update.get('used'),update.get('size'))
            elif kind=='tool_call':
                self.tools[update.get('toolCallId')]=update
                # Keep the final answer separate from tool preambles.
                self.parts.clear()

    def rpc(self,method,params,timeout=60):
        self.number+=1
        self.send(id=self.number,method=method,params=params)
        deadline=time.monotonic()+timeout
        while True:
            if self.job.cancel.is_set() or time.monotonic()>=deadline:
                if self.session:self.send(method='session/cancel',params=dict(sessionId=self.session))
                raise SessionError('DeepSeek stopped.' if self.job.cancel.is_set() else 'DeepSeek timed out during '+method+'.')
            while not self.job.permissions.answers.empty():
                reply=self.job.permissions.answers.get_nowait()
                request=self.requests.pop(reply['id'],None)
                if request:self.decision(request,reply.get('allow') is True)
            try:packet=self.queue.get(timeout=.15)
            except queue.Empty:continue
            if packet is None:raise SessionError('DeepSeek Harness closed its ACP connection during '+method+'.')
            if 'method' in packet:
                self.incoming(packet)
                continue
            if packet.get('id')!=self.number:continue
            if 'error' in packet:raise SessionError(diagnostic(packet['error'],method))
            return packet.get('result') or {}

    def open(self):
        init=self.rpc('initialize',dict(protocolVersion=1,clientCapabilities={},clientInfo=dict(name='Asterhall',version='1')))
        if init.get('protocolVersion')!=1:raise SessionError('DeepSeek Harness returned an unsupported ACP version.')
        seat=getattr(self.job,'session',None)
        result=self.reopen(seat) if seat and seat.resume else None
        if result is None:
            result=self.rpc('session/new',dict(cwd=str(self.job.tree),mcpServers=[]))
            self.session=result.get('sessionId')
            if seat:seat.native=self.session
        if not self.session:raise SessionError('DeepSeek Harness did not open an ACP session.')
        options={o['id']:o for o in result.get('configOptions',[])}
        model=self.job.settings['model'] or 'deepseek-flash'
        if json.loads(options.get('model',{}).get('currentValue','null'))!=['deepseek-account',model]:
            raise SessionError('DeepSeek did not select the Desktop account and model. No prompt was sent.')
        effort=self.job.settings.get('effort')
        if effort and options.get('reasoning_effort',{}).get('currentValue')!=effort:
            self.rpc('session/set_config_option',dict(sessionId=self.session,configId='reasoning_effort',value=effort))
        return options

    def reopen(self,seat):
        """Return to an earlier session. No prompt has been sent, so a refusal can safely start a new one."""
        try:
            result=self.rpc('session/resume',dict(sessionId=seat.native,cwd=str(self.job.tree),mcpServers=[]))
            # Without its settings, Asterhall cannot confirm the signed-in account and model.
            if any(o.get('id')=='model' for o in result.get('configOptions') or []):
                self.session=seat.native
                return result
        except SessionError:
            if self.job.cancel.is_set():raise
        seat.miss()
        return None

    def prompt(self,text):
        seat=getattr(self.job,'session',None)
        if seat:
            text=seat.text(text)
            seat.sent=True
        result=self.rpc('session/prompt',dict(sessionId=self.session,prompt=[dict(type='text',text=text)]),3600)
        answer=''.join(self.parts).strip()
        if result.get('stopReason')!='end_turn' or not answer:
            if self.refused:raise SessionError('DeepSeek needed a tool outside this turn’s permissions.')
            raise SessionError('DeepSeek ended without a complete answer. Check the account model or connection.')
        return answer

    def close(self):
        self.job.permissions.close()
        try:
            if self.session and not self.job.cancel.is_set():
                self.send(id=self.number+1,method='session/close',params=dict(sessionId=self.session))
            self.proc.stdin.close()
        except OSError:pass
        try:self.proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()


def exchange(job,proc,prompt,work):
    session=Session(job,proc,work)
    try:
        session.open()
        return session.prompt(prompt),''
    except SessionError as e:return '',str(e)
    except (ValueError,KeyError,AttributeError,TypeError,OSError):
        return '','DeepSeek Harness returned an invalid ACP response.'
    finally:session.close()
