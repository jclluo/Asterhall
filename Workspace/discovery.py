"""Refresh trusted local CLI locations without reading account settings or invoking models."""
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import harnesses

HOME=Path.home()
LOCAL=HOME/'AppData/Local'
DESKTOP=LOCAL/'Programs/DeepSeek Harness'
ENGINES=[name for _,name in harnesses.NATIVE]
HIDDEN=getattr(subprocess,'CREATE_NO_WINDOW',0)
_LOCK=threading.Lock()
_cache={}
_status={}
_next=0
_package=None
_package_next=0
_paths=None
_paths_next=0
_ready={}
_listed={}
RUNNABLE=('.exe','.cmd','.bat')

def desktop_command(path):
    cli=path.parent/'resources/app.asar/dsh/node_modules/@deepseek-ai/dsh-desktop-host/lib/cli.js'
    return [str(path),'--expose-internals',str(cli)]

def package(force=False):
    global _package,_package_next
    if not force and time.monotonic()<_package_next:return _package
    _package_next=time.monotonic()+30
    shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        result=subprocess.run([str(shell),'-NoProfile','-NonInteractive','-Command',
            '(Get-AppxPackage -Name OpenAI.Codex).InstallLocation'],capture_output=True,
            timeout=6,creationflags=HIDDEN,stdin=subprocess.DEVNULL)
        if result.returncode==0 and result.stdout.strip():
            loc=Path(os.fsdecode(result.stdout.strip()))
            if loc.is_absolute() and loc.name.startswith('OpenAI.Codex_'):
                _package=loc/'app/resources/codex.exe'
    except (OSError,subprocess.SubprocessError):pass
    return _package

def known(name):
    # Only search explicit, absolute PATH entries. Never use the project directory.
    for directory in search_path():yield directory/name

def search_path():
    """PATH of this process, then the current Windows setting: a CLI installed today is found without a restart."""
    global _paths,_paths_next
    if _paths is not None and time.monotonic()<_paths_next:return _paths
    parts=list(os.get_exec_path())
    if os.name=='nt':
        import winreg
        for root,key in ((winreg.HKEY_CURRENT_USER,'Environment'),
                         (winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment')):
            try:
                with winreg.OpenKey(root,key) as k:parts.extend(os.path.expandvars(winreg.QueryValueEx(k,'Path')[0]).split(';'))
            except OSError:pass
    own=Path(__file__).resolve().parent.parent
    found=dict.fromkeys(Path(part.strip().strip('"')) for part in parts if part.strip())
    _paths=[d for d in found if d.is_absolute() and not d.is_relative_to(own)]
    _paths_next=time.monotonic()+30
    return _paths

def listing(folder):
    """The file names in a PATH folder. One listing answers for the whole catalogue, a test per name would take far longer."""
    held=_listed.get(folder)
    if not held or time.monotonic()>=held[0]:
        try:names={name.casefold() for name in os.listdir(folder)}
        except OSError:names=set()
        held=_listed[folder]=(time.monotonic()+5,names)
    return held[1]

def program(command,skip=()):
    """The absolute file behind a harness command, or None. Relative paths are refused: they depend on the project."""
    path=Path(command)
    if not path.is_absolute() and path.name!=command:return None
    names=[path.name] if path.suffix.lower() in RUNNABLE else [path.name+end for end in RUNNABLE]
    for folder in ([path.parent] if path.is_absolute() else search_path()):
        if folder.name.casefold() in skip:continue
        here=listing(folder)
        for name in names:
            if name.casefold() not in here:continue
            try:
                if (folder/name).is_file():return folder/name
            except OSError:continue
    return None

def harness_command(i):
    """Everything needed to start a harness from the catalogue or one the user added."""
    spec=harnesses.spec(i)
    path=program(spec['command'][0],spec.get('skip',())) if spec.get('command') else None
    if not path:raise FileNotFoundError(spec['name']+' is unavailable.')
    return [str(path),*spec['command'][1:]]

def candidates(i,force=False):
    if i==0:
        p=package(force)
        if p:yield p
        yield from known('codex.exe')
        yield from (Path('C:/Program Files/WindowsApps')).glob('OpenAI.Codex_*/app/resources/codex.exe')
    elif i==1:
        yield LOCAL/'agy/bin/agy.exe'
        yield from known('agy.exe')
    elif i==2:
        def version(path):
            return tuple(int(x) for x in re.findall(r'\d+',path.parents[1].name)[:4])
        yield from sorted(LOCAL.glob('Claude-Data/claude_*/claude-code/*/*/claude.exe'),key=version,reverse=True)
        yield HOME/'.local/bin/claude.exe'
        yield from known('claude.exe')
    elif i==3:
        # Desktop only. Never fall back to a separate global dsh installation.
        yield DESKTOP/'DeepSeek Harness.exe'
        for parent in (LOCAL/'Programs',Path(os.environ['ProgramFiles'])):
            yield from parent.glob('DeepSeek Harness*/DeepSeek Harness.exe')

def probe(i,path):
    with tempfile.TemporaryDirectory(prefix='asterhall-probe-') as tmp:
        env={k:os.environ[k] for k in ('SystemRoot','WINDIR','COMSPEC','PATH','PATHEXT') if k in os.environ}
        env.update(DSH_HOME=tmp,CODEX_HOME=tmp,HOME=tmp,USERPROFILE=tmp,APPDATA=tmp,LOCALAPPDATA=tmp,TEMP=tmp,TMP=tmp)
        if i==3:env['ELECTRON_RUN_AS_NODE']='1'
        cmd=desktop_command(path) if i==3 else [str(path)]
        res=subprocess.run(cmd+['--version'],cwd=tmp,env=env,stdin=subprocess.DEVNULL,
            capture_output=True,timeout=8,creationflags=HIDDEN)
        m=re.search(rb'\b\d+\.\d+\.\d+(?:[-+][\w.+-]+)?',res.stdout)
        if not res.returncode and m:return m.group().decode('ascii')
    return ''

def fingerprint(i,path):
    paths=[path]
    if i==3:paths.append(path.parent/'resources/app.asar')
    return (path,*[(s.st_mtime_ns,s.st_size,s.st_ino) for s in (p.stat() for p in paths)])

def find(i,force=False):
    try:
        seen=set()
        for path in candidates(i,force):
            if path in seen:continue
            seen.add(path)
            try:
                if not path.is_file():continue
                key=fingerprint(i,path)
                if not force and i in _cache and _cache[i][0]==key and time.monotonic()<_cache[i][2]:
                    return path,_cache[i][1]
                version=probe(i,path)
                if version:
                    _cache[i]=(key,version,time.monotonic()+300)
                    return path,version
            except (OSError,subprocess.SubprocessError,ValueError):continue
    except (OSError,ValueError):pass
    _cache.pop(i,None)
    return None,''

def scan(force=False):
    global _next,_status
    with _LOCK:
        if force or time.monotonic()>=_next or len(_status)!=4:
            _status={i:find(i,force) for i in range(len(ENGINES))}
            _next=time.monotonic()+(15 if all(p for p,v in _status.values()) else 4)
        return [dict(name=ENGINES[i],engine=ENGINES[i],installed=bool(p),
                     version=('Desktop ' if i==3 and v else '')+v) for i,(p,v) in _status.items()]

def entry(i):
    """What the interface shows for one harness. Only built-in ones are asked for their version here."""
    if harnesses.is_native(i):return scan()[i]
    held=_ready.get(i)
    if not held or time.monotonic()>=held[0]:
        try:held=(time.monotonic()+5,bool(harness_command(i)))
        except OSError:held=(time.monotonic()+5,False)
        _ready[i]=held
    installed=held[1]
    return dict(name=harnesses.name(i),engine=harnesses.name(i),installed=installed,
                version=harnesses.seen(i).get('version','') if installed else '')

def locate(i):
    global _next
    if not harnesses.is_native(i):return Path(harness_command(i)[0])
    with _LOCK:
        path,version=find(i)
        if not path:path,version=find(i,True)
        _status[i]=(path,version)
        if not path:
            _next=0
            raise FileNotFoundError(ENGINES[i]+' is unavailable.')
        return path

def invalidate(i):
    global _next,_package_next,_paths_next
    with _LOCK:
        _paths_next=0
        _ready.clear()
        _listed.clear()
        _cache.pop(i,None)
        if harnesses.is_native(i):_next=_package_next=0

def monitor():
    while True:
        try:scan()
        except Exception:pass
        time.sleep(3)
