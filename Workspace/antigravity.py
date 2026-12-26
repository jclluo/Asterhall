"""Run the local Antigravity ACP adapter with Asterhall-scoped permissions."""
import json
import os
import stat
import shlex
from pathlib import Path
import queue
import re
import subprocess
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parent
ERRORS={
    'connection':'Antigravity ACP disconnected. Check the CLI is available before retrying.',
    'stopped':'Antigravity stopped.',
    'permission':'Antigravity needed a tool outside this turn’s permissions. Check the task or retry using native read tools.',
    'quota':'Antigravity reported a usage limit. Check the account before retrying.',
    'signin':'Sign in through Antigravity on this PC, then retry.',
    'settings':'The selected Antigravity model or thinking effort is unavailable. Check the agent card.',
    'mode':'Antigravity could not enter the requested session mode. No prompt was sent.',
    'timeout':'Antigravity timed out. Check the agent card before retrying.',
    'incomplete':'Antigravity ended this turn without a complete answer.'
}


def command(executable,work,flags,seat=None):
    from headless import NODE
    resume=['--resume',seat.native] if seat and seat.resume else []
    return [str(NODE),str(ROOT/'asterhall-acp.mjs'),str(executable),
            '--mode','accept-edits' if work else 'plan',*flags,*resume]


# Only literal project text reads can skip a Work approval.
_READERS = {
    'Read': ('file_path', 'path'), 'read_file': ('path', 'file_path'),
    'view_file': ('AbsolutePath', 'path'), 'readFile': ('filePath', 'path'),
}
_TEXT = frozenset(('.md .txt .rst .py .js .mjs .cjs .ts .jsx .tsx .vue .html .css '
                   '.json .toml .yaml .yml .go .rs .c .h .cpp .cs .java .kt .swift .sql').split())
_PRIVATE = re.compile(r'(?i)secret|passwd|password|credential|token|private[_-]?key|api[_-]?key|access[_-]?key|^keys?\b|^login\b|^config\b|^settings\b|auth|cookie|session|keychain|vault|^id_rsa|^id_ed|^env\b')


def project_file(root, value):
    if not isinstance(value,str) or not value or value.startswith(('~','\\\\','//')):
        return False
    try:
        path=Path(value)
        if not value.strip() or '\x00' in value:return False
        if bool(path.anchor) != path.is_absolute() or (os.name=='nt' and path.root and not path.drive):
            return False
        relative=path.relative_to(root) if path.is_absolute() else path
        if relative.suffix.lower() not in _TEXT:
            return False
        here=root
        for part in relative.parts:
            if (part.startswith(('.', '-')) or Path(part).is_reserved() or part.endswith((' ','.')) or _PRIVATE.search(part)
                    or any(c in part for c in ':*?[]%$~\\\x00\r\n')):
                return False
            here=here/part
            meta=here.lstat()
            if (stat.S_ISLNK(meta.st_mode) or
                    getattr(meta,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                return False
        return (here.is_file() and here.stat().st_nlink==1 and
                here.resolve(strict=True).is_relative_to(root))
    except (TypeError,ValueError,OSError,RuntimeError):
        return False


def shell_read(root, tool, args):
    """Recognize a small set of literal reads. Unknown syntax goes to Review."""
    if tool in ('Bash','bash'):
        if set(args)-{'command','description','timeout','run_in_background'} or args.get('run_in_background'):
            return False
    elif tool=='Command':
        # Codex managed checkpoints and network approvals require an explicit decision.
        if set(args)-{'command','cwd','reason'} or not args.get('cwd'):
            return False
        if Path(args['cwd']).resolve(strict=True)!=root:
            return False
    else:
        return False
    command=args.get('command')
    if not isinstance(command,str) or len(command)>2048 or not command.strip():
        return False
    if re.search(r'''[\x00-\x1f$%&|;<>(){}*?!#~\x60\\\[\]]''',command):
        return False
    # No escapes, expansions, redirections, expressions or multi-command shell input.
    words=shlex.split(command,comments=False,posix=True)
    if not words:return False
    name=words.pop(0)
    if name in ('head','tail'):
        if words[:1]==['-n'] and len(words)>1 and re.fullmatch(r'[0-9]{1,6}',words[1]):
            words=words[2:]
        elif words and re.fullmatch(r'-[0-9]{1,6}',words[0]):
            words=words[1:]
    elif name=='cat':
        if words[:1]==['-n']:words=words[1:]
    elif name=='wc':
        if words and re.fullmatch(r'-[clmw]+',words[0]):words=words[1:]
    elif name=='sed':
        if len(words)<3 or words[0]!='-n' or not re.fullmatch(r'\d{1,7}(,\d{1,7})?p',words[1]):
            return False
        words=words[2:]
    elif name in ('grep','rg'):
        while words and re.fullmatch(r'-[inHFw]+',words[0]):
            words.pop(0)
        if not words or not re.fullmatch(r'[\w .:/-]{1,120}',words[0]) or words[0].startswith('-'):
            return False
        words=words[1:]
    elif name.lower()=='get-content' and tool=='Command':
        if words and words[0].lower() in ('-literalpath','-path'):words=words[1:]
        if len(words)!=1 or not re.fullmatch(r"[\w ./:-]+",words[0]):return False
    else:
        return False
    if words[:1]==['--']:words=words[1:]
    if not 1<=len(words)<=12:return False
    for value in words:
        if os.name=='nt' and re.match(r'^/[a-zA-Z]/',value):
            value=value[1]+':'+value[2:]
        if value.startswith(('-','@')) or not project_file(root,value):
            return False
    return True


def ordinary_read(root,item):
    if root is None or item.get('turn'):
        return False
    try:
        args=json.loads(item['details'])
        if not isinstance(args,dict):
            return False
        tool=item['tool']
        if tool not in _READERS:
            return shell_read(root,tool,args)
        keys=set(args).intersection(_READERS[tool])
        if len(keys)!=1:
            return False
        key=keys.pop()
        for k,v in args.items():
            if k!=key and (k not in ('offset','limit','StartLine','EndLine','start_line','end_line')
                           or type(v) is not int or v<0):
                return False
        return project_file(root,args[key])
    except (TypeError,ValueError,OSError,RuntimeError):
        return False


INLINE_DETAILS = 8000
MAX_DETAILS = 2 * 1024 * 1024


class Permissions:
    def __init__(self,on_open=None):
        self.on_open=on_open
        self.pending={}
        self.reviews={}
        self.issues=[]
        self.answers=queue.Queue()
        self.lock=threading.Lock()
        self.root=None
        self.policy=None     # Answers every request at once when nobody is there to ask.

    def begin(self,tree,work):
        with self.lock:
            self.root=None
            if work:
                try:
                    root=Path(tree).resolve(strict=True)
                    home=Path.home().resolve()
                except (RuntimeError,ValueError,OSError):
                    return
                if root.is_dir() and root.parent!=root and root!=home and not str(root).startswith(('\\\\','//')):
                    self.root=root

    def withdraw(self,key):
        with self.lock:
            self.pending.pop(key,None)
            self.reviews.pop(key,None)

    def list(self):
        # Polling carries only metadata for large requests. Never send an approvable excerpt.
        with self.lock:
            return [dict(item) if len(item['details']) <= INLINE_DETAILS else
                    dict(id=item['id'], tool=item['tool'], turn=item.get('turn',False),
                         length=len(item['details'])) for item in self.pending.values()]

    def details(self,key):
        with self.lock:
            if not isinstance(key,str) or key not in self.pending:
                raise ValueError('Tool request expired or already handled.')
            text=self.pending[key]['details']
            return dict(details=text,review=self.reviews.setdefault(key,str(uuid.uuid4())))

    def flag(self,reason):
        with self.lock:
            if reason not in self.issues:self.issues.append(reason)

    def decide(self,key,allow,reads=False,review=None):
        with self.lock:
            if (type(allow)!=bool or reads is not False or
                    not isinstance(key,str) or key not in self.pending):
                raise ValueError('Tool request expired or already handled.')
            if allow and len(self.pending[key]['details'])>INLINE_DETAILS and (
                    not review or self.reviews.get(key)!=review):
                raise ValueError('Open the complete request before allowing this action.')
            if not allow and 'An action was declined.' not in self.issues:
                self.issues.append('An action was declined.')
            self.pending.pop(key)
            self.reviews.pop(key,None)
            self.answers.put(dict(kind='decision',id=key,allow=allow))

    def open(self,event):
        key=event.get('id')
        if not isinstance(key,str) or not re.fullmatch(r'[a-f0-9-]{36}',key):
            raise ValueError('Invalid request ID.')
        tool,details=str(event['tool']),str(event['details'])
        if not tool or len(tool)>100 or not details or len(details)>MAX_DETAILS:
            self.flag('Asterhall blocked a request over 2,097,152 characters. Split the change into smaller parts.'
                      if len(details)>MAX_DETAILS else 'Asterhall blocked a request with incomplete tool details.')
            self.answers.put(dict(kind='decision',id=key,allow=False))
            return
        item=dict(id=key,tool=tool,details=details)
        if event.get('turn') is True:item['turn']=True
        if self.policy:
            self.answers.put(dict(kind='decision',id=key,allow=self.policy(item) is True))
            return
        with self.lock:
            if key in self.pending:return
            if len(details)<=INLINE_DETAILS and ordinary_read(self.root,item):
                self.answers.put(dict(kind='decision',id=key,allow=True))
                return
            self.pending[key]=item
        if self.on_open:self.on_open()

    def close(self):
        with self.lock:
            if self.pending:self.issues.append('A request expired without a decision.')
            self.pending.clear()
            self.reviews.clear()
            self.root=None


def exchange(job,proc,prompt,timeout=3600):
    """One prompt only. Do not re-send after any transport or provider failure."""
    events=queue.Queue()
    permissions=job.permissions
    def reader():
        try:
            for line in proc.stdout:
                try:event=json.loads(line)
                except (ValueError,UnicodeError):continue
                if isinstance(event,dict):events.put(event)
        except (ValueError,OSError):pass
        finally:events.put(None)
    def write(event):
        proc.stdin.write(json.dumps(event,ensure_ascii=False).encode('utf8')+b'\n')
        proc.stdin.flush()
    threading.Thread(target=reader,daemon=True).start()
    deadline=time.monotonic()+timeout
    try:
        seat=getattr(job,'session',None)
        # The adapter falls back to the full prompt if the provider cannot reopen the session.
        write(dict(kind='start',prompt=str(prompt),**({'resumed':seat.text(prompt)} if seat and seat.resume else {})))
        while True:
            if job.cancel.is_set() or time.monotonic()>=deadline:
                write(dict(kind='cancel'))
                return '',ERRORS['stopped' if job.cancel.is_set() else 'timeout']
            while not permissions.answers.empty():
                write(permissions.answers.get_nowait())
            try:event=events.get(timeout=.15)
            except queue.Empty:continue
            if event is None:return '',ERRORS['connection']
            kind=event.get('kind')
            if kind=='permission':
                permissions.open(event)
            elif kind=='session' and seat:
                if seat.resume and event.get('resumed') is not True:seat.miss()
                seat.native,seat.sent=event.get('id'),True
            elif kind=='usage' and seat:
                seat.fill(event.get('used'),event.get('size'))
            elif kind=='result':
                if event.get('blocked'):permissions.flag('The provider could not present a tool request.')
                text=event.get('text')
                if isinstance(text,str) and text.strip():return text.strip(),''
                return '',ERRORS['incomplete']
            elif kind=='error':
                return '',ERRORS.get(event.get('code'),ERRORS['connection'])
    except (OSError,ValueError,KeyError,TypeError):
        return '',ERRORS['connection']
    finally:
        permissions.close()
        try:proc.stdin.close()
        except OSError:pass
        try:proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()
