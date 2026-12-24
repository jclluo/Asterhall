"""Refresh trusted local CLI locations without reading account settings or invoking models."""
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

HOME=Path.home()
LOCAL=HOME/'AppData/Local'
DESKTOP=LOCAL/'Programs/DeepSeek Harness'
ENGINES=['Codex','Antigravity','Claude Code','DeepSeek Harness']
HIDDEN=getattr(subprocess,'CREATE_NO_WINDOW',0)
_LOCK=threading.Lock()
_cache={}
_status={}
_next=0
_package=None
_package_next=0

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
    for part in os.get_exec_path():
        directory=Path(part.strip('"'))
        if directory.is_absolute() and not directory.is_relative_to(Path(__file__).resolve().parent.parent):
            yield directory/name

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
    else:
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

def locate(i):
    global _next
    with _LOCK:
        path,version=find(i)
        if not path:path,version=find(i,True)
        _status[i]=(path,version)
        if not path:
            _next=0
            raise FileNotFoundError(ENGINES[i]+' is unavailable.')
        return path

def invalidate(i):
    global _next,_package_next
    with _LOCK:
        _cache.pop(i,None)
        _next=_package_next=0

def monitor():
    while True:
        try:scan()
        except Exception:pass
        time.sleep(3)
