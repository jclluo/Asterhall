"""ACP over the existing DeepSeek Desktop CLI. The provider owns authentication."""
import json
import re

import acp
from acp import SessionError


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


class Session(acp.Session):
    def __init__(self,job,proc,work):
        super().__init__(job,proc,work,'DeepSeek')

    def diagnostic(self,error,stage):
        return diagnostic(error,stage)

    def closed(self,method):
        return 'DeepSeek Harness closed its ACP connection during '+method+'.'

    def permission(self,request,info):
        tool=info.get('title','')
        if (not request[1] or not tool or info.get('rawInput') is None
                or not self.work and not re.fullmatch(r'Read|Glob|Grep|read_file|list_dir',tool,re.I)):
            if self.work:self.job.permissions.flag('DeepSeek did not provide a reviewable action.')
            self.decision(request,False)
            return
        key=str(acp.uuid.uuid4())
        self.requests[key]=request
        self.job.permissions.open(dict(id=key,tool=tool,details=json.dumps(info['rawInput'],indent=2,ensure_ascii=False)))

    def open(self):
        self.initialize()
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

    def watch(self,call):
        """The packaged CLI enforces its read-only permission mode itself."""

    def unfinished(self):
        if self.refused:return 'DeepSeek needed a tool outside this turn’s permissions.'
        return 'DeepSeek ended without a complete answer. Check the account model or connection.'

    def finish(self):
        self.send(id=self.number+1,method='session/close',params=dict(sessionId=self.session))


def exchange(job,proc,prompt,work):
    session=Session(job,proc,work)
    try:
        session.open()
        return session.prompt(prompt),''
    except SessionError as e:return '',str(e)
    except (ValueError,KeyError,AttributeError,TypeError,OSError):
        return '','DeepSeek Harness returned an invalid ACP response.'
    finally:session.close()
