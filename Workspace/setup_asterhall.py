"""Install, update and connect Asterhall on Windows. Made for an agent to run, and equally usable by hand.

    python -B Workspace\\setup_asterhall.py setup
    python -B Workspace\\setup_asterhall.py skills --destination <folder> --for claude
    python -B Workspace\\setup_asterhall.py update --destination <folder>

Every command prints JSON. None of them signs in anywhere, sends a prompt or changes another application.
"""
import sys

if sys.platform != 'win32':
    sys.exit('Asterhall runs on Windows.')
if sys.version_info < (3, 10):
    sys.exit('Asterhall needs Python 3.10 or newer. This is Python ' + sys.version.split()[0] + '.')

import argparse
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import acp
import discovery
import harnesses
import roster

HERE = Path(__file__).resolve().parent
MODULES = """git_review.py work_tools.py chatfiles.py acp.py deepseek_acp.py harnesses.py harnesses.json harnesses.js asterhall-acp.mjs antigravity.py alerts.py
app.js attachments.js references.js references.css references.py run_files.py run_files.js bridge.js desktop.py tray.py notice_link.py capture.js collab.py discovery.py discussion.py
headless.py archive.py mail.py packets.py persist.py persist.js relay.py sessions.py signals.py hall.js hall.css palace.js salon.js desk.js desk.css briefing.js icons.js index.html asterhall.py parallel.py peer.js peer.py
preferences.py profiles.py projects.css projects.js projects.py roster.py setup_asterhall.py squad.py withdrawn.py
sprites.js squad.js ui.css voice.js worlds.js language.py language.js chinese.json themes.py themes.js themes.css themes.json
skills/asterhall-peer/SKILL.md skills/asterhall-peer/agents/openai.yaml skills/asterhall-peer/scripts/asterhall_peer.py
skills/asterhall-theme/SKILL.md skills/asterhall-theme/agents/openai.yaml skills/asterhall-theme/scripts/asterhall_theme.py
skills/asterhall-install/SKILL.md skills/asterhall-install/agents/openai.yaml""".split() + ['Open Asterhall.cmd']
LAUNCHERS = ('Start Asterhall.bat', 'End Asterhall.bat')
SOURCE = 'https://github.com/jclluo/Asterhall'
SKILLS = ('asterhall-install', 'asterhall-peer', 'asterhall-theme')
# Where each agent looks for personal skills.
SKILL_HOMES = {'codex': '.agents/skills', 'claude': '.claude/skills', 'antigravity': '.gemini/config/skills', 'deepseek': '.dsh/skills'}
FIRST_PORT = 41882
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
# The starting team. One of these is used per built-in harness, the first one also for others.
TEAM = """[
{"id":"codex","name":"Builder","role":"Implementation","provider":"codex","sprite":"bot","tint":"#b9a1ff"},
{"id":"antigravity","name":"Scout","role":"Research","provider":"antigravity","sprite":"bot","tint":"#61d9ea"},
{"id":"claude","name":"Reviewer","role":"Code review","provider":"claude","sprite":"bot","tint":"#ffbb77"},
{"id":"deepseek","name":"Tester","role":"Verification","provider":"deepseek","sprite":"bot","tint":"#80bcff"}
]"""
TINTS = ('#84d8c8', '#f2a7c3', '#a9d98a', '#f0d27a', '#e5a3ee', '#c9c4b8')
SCHEMA = """
CREATE TABLE threads(id TEXT PRIMARY KEY, title TEXT, member INTEGER, project TEXT, archived INTEGER, parent TEXT, created INTEGER);
CREATE TABLE posts(seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, thread TEXT NOT NULL REFERENCES threads(id), body TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE jobs(id TEXT PRIMARY KEY,thread TEXT,agent INTEGER,stage TEXT,mode TEXT,created INTEGER,ended INTEGER,post TEXT);
CREATE TABLE receipts(id TEXT PRIMARY KEY,thread TEXT,created INTEGER);
CREATE TABLE files(id TEXT,thread TEXT,name TEXT,size INTEGER,mime TEXT,sha TEXT);
CREATE TABLE reviews(thread TEXT,mode TEXT,status TEXT,outcome TEXT,conclusion TEXT,created INTEGER);
CREATE TABLE tasks(id TEXT,thread TEXT,requester TEXT,worker TEXT,brief TEXT);
CREATE TABLE handoffs(id TEXT,status TEXT,post TEXT);
CREATE TABLE origin(id TEXT);
CREATE INDEX by_thread ON posts(thread,seq);
"""


def inspect():
    import headless
    import desktop
    browsers = [str(binary) for _,binary in desktop.browsers()]
    return dict(python=sys.version.split()[0], node=headless.NODE.is_file(),
                browsers=browsers,
                speechModules=all(importlib.util.find_spec(k) for k in ('numpy','faster_whisper')),
                providers=survey(), alsoFound=found_harnesses(), sprites=roster.SPRITES)


def survey():
    """The built-in harnesses on this PC."""
    return dict(zip([key for key,_ in harnesses.NATIVE],discovery.scan(True)))


def found_harnesses():
    """Harnesses from the catalogue whose command exists here."""
    return [key for i,key in enumerate(harnesses.KEYS) if not harnesses.is_native(i) and discovery.entry(i)['installed']]


def connect(keys):
    """Open an empty session with each harness, side by side. A program that only shares the name does not pass."""
    if not keys:return {}
    with ThreadPoolExecutor(min(6,len(keys))) as pool:
        return dict(zip(keys,pool.map(lambda key:acp.check(harnesses.index(key),timeout=30),keys)))


def install(destination, config, port=41882):
    config=roster.validate(config)
    if type(port)!=int or not 1024<=port<=65535:
        raise ValueError('Choose a local port between 1024 and 65535.')
    target=Path(destination).expanduser().resolve()
    if target.exists():
        raise ValueError('Choose a new folder. Existing installations and data are never replaced.')
    if target.is_relative_to(HERE) or (HERE.parent/'AsterhallData').resolve() in target.parents:
        raise ValueError('Choose a separate installation folder.')
    sources=[(HERE/path,Path('Workspace')/path) for path in MODULES]
    sources.extend((HERE.parent/path,Path(path)) for path in LAUNCHERS)
    for src,_ in sources:
        if not src.is_file() or src.is_symlink() or not src.resolve().is_relative_to(HERE.parent):
            raise ValueError('Missing or invalid Asterhall file '+src.name)
    target.parent.mkdir(parents=True,exist_ok=True)
    # Publish the complete directory in one Windows rename. Never replace a destination.
    tmp=target.with_name('.asterhall-new-'+uuid.uuid4().hex)
    tmp.mkdir()
    for src,rel in sources:
        out=tmp/rel
        out.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,out)
    (tmp/'Workspace/asterhall-port.txt').write_text(str(port),encoding='ascii')
    data=tmp/'AsterhallData'
    (data/'portraits').mkdir(parents=True)
    (data/'attachments').mkdir(parents=True)
    (tmp/'Projects/Workbench').mkdir(parents=True)
    (data/'workspace-id').write_text(uuid.uuid4().hex,encoding='ascii')
    roster.write(data/'roster.json',config)
    if harnesses.own() or harnesses._seen:harnesses.write(data/'harnesses.json')
    db=sqlite3.connect(data/'asterhall.sqlite')
    try:
        with db:
            db.executescript(SCHEMA)
            roster.bind(db,config['bots'])
            db.execute("insert into threads values('general','General',NULL,'Workbench',0,NULL,?)",
                       (int(time.time()*1000),))
        if db.execute('pragma quick_check').fetchone()[0]!='ok':
            raise ValueError('Database check failed.')
    finally:
        db.close()
    if target.exists():raise ValueError('Destination already in use.')
    tmp.rename(target)
    return dict(destination=str(target),bots=[b['id'] for b in config['bots']],
                url=f'http://127.0.0.1:{port}/',started=False)


# --- One-command setup
def free_port(first=FIRST_PORT):
    for port in range(first,min(first+200,65536)):
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            try:s.bind(('127.0.0.1',port))
            except OSError:continue
            return port
    raise ValueError('No free local port was found.')


def choose_team(wanted=None):
    """One agent per harness on this PC, or exactly the ones asked for: 'codex,claude:Iris,codex:Ada:gpt-6-sol'."""
    found,samples=survey(),{b['provider']:b for b in json.loads(TEAM)}
    if wanted:
        picks=[]
        for item in wanted.split(','):
            if not item.strip():continue
            key,name,model=([part.strip() for part in item.split(':',2)]+['',''])[:3]
            picks.append((key.lower(),name,model))
        unknown=[p for p,*_ in picks if not harnesses.known(p)]
        if unknown or not picks:
            raise ValueError('Unknown harness '+', '.join(unknown)+'. Use one of '+', '.join(k for k in harnesses.KEYS if harnesses.known(k))+', or add its command with --harness.' if unknown else 'Name at least one agent.')
        others=[p for p in dict.fromkeys(p for p,*_ in picks) if p not in found]
    else:
        picks=[(p,'','') for p in found if found[p]['installed']]
        others=found_harnesses()
    for key,result in connect(others).items():
        harnesses._seen[key]=dict(result,at=int(time.time()*1000))
        answered=result['ok'] or 'version' in result
        # An empty version means the harness answered the handshake but does not name one.
        found[key]=dict(discovery.entry(harnesses.index(key)),note=result['note'])
        if not wanted and answered and len(picks)<roster.MOST:picks.append((key,'',''))
    bots=[]
    for provider,name,model in picks or [('codex','','')]:
        same=sum(b['provider']==provider for b in bots)+1
        title=harnesses.name(harnesses.index(provider))
        bot=dict(samples.get(provider) or dict(id=provider,name=title[:24],role='Implementation',provider=provider,sprite='bot',tint=TINTS[len(bots)%len(TINTS)]))
        if same>1:
            bot.update(id=f'{provider}-{same}',name=f"{bot['name']} {same}",tint=TINTS[len(bots)%len(TINTS)])
        if name:bot['name']=name
        if model:bot['model']=model
        bots.append(bot)
    return roster.validate(dict(owner='You',bots=bots)),found


def add_harness(text):
    """'My Harness=my-harness --acp' becomes a harness of the new installation."""
    name,mark,command=text.partition('=')
    if not mark:raise ValueError('Write --harness as "Name=command and arguments".')
    entry=harnesses.describe(name.strip(),command.strip())
    if not discovery.program(entry['command'][0]):raise ValueError(f"“{entry['command'][0]}” was not found on this PC. Use its full path.")
    harnesses.adopt(entry)
    return entry['id']


def identify(folder):
    """The port of an installed Asterhall, or None for any other folder."""
    try:
        port=int((folder/'Workspace/asterhall-port.txt').read_text('ascii'))
        return port if (folder/'AsterhallData/roster.json').is_file() and (folder/'Workspace/headless.py').is_file() else None
    except (OSError,ValueError):
        return None


def ask(port,path):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
    try:
        conn.request('GET',path,headers={'X-Asterhall-Client':'workspace'})
        r=conn.getresponse()
        if r.status!=200:raise OSError('Asterhall did not answer.')
        return json.loads(r.read())
    finally:conn.close()


def control(folder,action):
    done=subprocess.run([sys.executable,'-B',str(folder/'Workspace/headless.py'),action],cwd=folder,capture_output=True,text=True,
                        encoding='utf8',errors='replace',timeout=110,creationflags=HIDDEN,stdin=subprocess.DEVNULL)
    return done.returncode,(done.stdout or '').strip()


def is_ready(folder,seconds):
    until=time.monotonic()+seconds
    while True:
        if control(folder,'status')[1]=='ready':return True
        if time.monotonic()>=until:return False
        time.sleep(.6)


def start(folder):
    """Open Asterhall the way a double-click would, so it keeps running after the agent's own shell ends."""
    launcher=folder/LAUNCHERS[0]
    try:
        subprocess.Popen(['explorer.exe',str(launcher)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        if is_ready(folder,35):return
    except OSError:pass
    code,text=control(folder,'start')
    if not is_ready(folder,1):raise ValueError(text or f'Asterhall did not start. Open {launcher} to see why.')


def check_python():
    """The launchers call `python`, which must be a real and recent one."""
    try:
        done=subprocess.run(['python','-c','import sys;print(sys.version_info>=(3,10))'],capture_output=True,text=True,timeout=20,
                            creationflags=HIDDEN,stdin=subprocess.DEVNULL)
        if done.stdout.strip()=='True':return
    except (OSError,subprocess.SubprocessError):pass
    raise ValueError('The launchers need Python 3.10 or newer as "python" on PATH. Install it from python.org with "Add python.exe to PATH".')


def report(folder,port,found=None):
    config=json.loads((folder/'AsterhallData/roster.json').read_text('utf8'))
    if not found:
        harnesses.read(folder/'AsterhallData/harnesses.json')
        found=survey()
    for b in config['bots']:
        if b['provider'] not in found:found[b['provider']]=discovery.entry(harnesses.index(b['provider']))
    agents=[dict(name=b['name'],role=b.get('role',''),provider=b['provider'],installed=found[b['provider']]['installed'],version=found[b['provider']]['version'],
                 **{k:v for k,v in (('model',b.get('model')),('note',found[b['provider']].get('note'))) if v})
            for b in config['bots'] if not b.get('removed')]
    return dict(destination=str(folder),url=f'http://127.0.0.1:{port}/',start=str(folder/LAUNCHERS[0]),end=str(folder/LAUNCHERS[1]),agents=agents,
                missing=sorted({found[a['provider']]['engine'] for a in agents if not a['installed']}))


def setup(destination=None,port=None,agents=None,config=None,open_it=True,own=()):
    folder=Path(destination).expanduser().resolve() if destination else Path.home()/'Asterhall'
    known=identify(folder)
    if known:
        if open_it and not is_ready(folder,0):start(folder)
        return dict(report(folder,known),installed=False,started=open_it,
                    note='Asterhall was already installed here and nothing was replaced. Use the update command for a newer version.')
    check_python()
    if not discovery_browser():raise ValueError('Asterhall opens in its own Chrome or Edge window. Install one of them first.')
    for text in own:add_harness(text)
    if config:team,found=roster.require_known(roster.read(config)),survey()
    else:team,found=choose_team(agents)
    if port is None:port=free_port()
    elif free_port(port)!=port:raise ValueError(f'Port {port} is already in use. Leave out --port to pick a free one.')
    install(folder,team,port)
    if open_it:
        start(folder)
        names=[b['name'] for b in ask(port,'/api/history?after=0')['roster']]
        if names!=[b['name'] for b in team['bots']]:raise ValueError('Asterhall started with another team. Check '+str(folder))
    return dict(report(folder,port,found),installed=True,started=open_it)


def discovery_browser():
    import desktop
    return next(iter(desktop.browsers()),None)


# --- Skills for the user's own agents
def save_skills(destination,agents=(),folders=(),replace=False):
    """Copy the Asterhall skills into an agent's personal skill folder and tell them which installation is theirs."""
    folder=Path(destination).expanduser().resolve()
    port=identify(folder)
    if not port:raise ValueError('Choose the folder of an installed Asterhall.')
    homes=[Path.home()/SKILL_HOMES[a] for a in agents]+[Path(f).expanduser().resolve() for f in folders]
    if not homes:raise ValueError('Name the agent with --for, or its skill folder with --folder.')
    source=folder/'Workspace/skills'
    for home in homes:
        for name in SKILLS:
            old=home/name
            if not old.exists():continue
            try:text=(old/'SKILL.md').read_text('utf8')
            except (OSError,UnicodeError):text=''
            if f'name: {name}\n' not in text or old.is_symlink():
                raise ValueError(f'{old} holds something else. It was left alone.')
            other=saved_port(old)
            if other and other!=port and not replace:
                raise ValueError(f'The skills in {home} belong to the Asterhall on port {other}. Add --replace to connect them to this one.')
    for home in homes:
        for name in SKILLS:
            for file in (source/name).rglob('*'):
                if not file.is_file() or '__pycache__' in file.parts:continue
                out=home/name/file.relative_to(source/name)
                out.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(file,out)
            (home/name/'installation.json').write_text(json.dumps(dict(destination=str(folder),port=port,source=SOURCE),indent=1),'utf8')
    return dict(skills=list(SKILLS),folders=[str(h) for h in homes],port=port,
                note='New sessions find the skills. A session that is already open may need a restart.')


def saved_port(skill):
    """Which installation a saved skill talks to. Older copies carried the port inside the script."""
    try:return int(json.loads((skill/'installation.json').read_text('utf8'))['port'])
    except (OSError,ValueError,KeyError,TypeError):pass
    for script in (skill/'scripts').glob('*.py'):
        match=re.search(r'^PORT=(\d+)',script.read_text('utf8'),re.M)
        if match:return int(match[1])
    return None


# --- Updates
def update(destination,open_it=True):
    """Replace the program files of an idle installation. Chats, projects, team, themes and settings stay where they are."""
    folder=Path(destination).expanduser().resolve()
    port=identify(folder)
    if not port:raise ValueError('Choose the folder of an installed Asterhall.')
    if folder in (HERE,HERE.parent) or HERE.is_relative_to(folder/'Workspace'):
        raise ValueError('Run the update from a new copy of Asterhall, not from the installation itself.')
    running=control(folder,'status')[1]!='stopped'
    if running:
        now=ask(port,'/api/history?after=0')
        if now.get('jobs') or any(r.get('stage')=='running' for r in now.get('persist') or []):raise ValueError('Agents are still working. Update when they have finished.')
        code,text=control(folder,'end')
        if code or not stopped(folder):raise ValueError(text or 'Asterhall is still open. Close it and run the update again.')
    stamp=time.strftime('%Y%m%d-%H%M%S')
    live,backup,fresh=folder/'Workspace',folder/f'Workspace-backup-{stamp}',folder/f'.asterhall-new-{uuid.uuid4().hex}'
    swapped=False
    try:
        for rel in MODULES:
            out=fresh/rel
            out.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(HERE/rel,out)
        shutil.copyfile(live/'asterhall-port.txt',fresh/'asterhall-port.txt')
        rename(live,backup)
        swapped=True
        copy_database(folder/'AsterhallData/asterhall.sqlite',backup/'asterhall-before-update.sqlite')
        rename(fresh,live)
        for name in LAUNCHERS:shutil.copyfile(HERE.parent/name,folder/name)
        if open_it and running:start(folder)
    except (OSError,ValueError,sqlite3.Error,subprocess.SubprocessError) as error:
        if swapped:
            control(folder,'end')
            if live.exists():rename(live,folder/f'Workspace-failed-{stamp}')
            rename(backup,live)
        if fresh.exists():shutil.rmtree(fresh,ignore_errors=True)
        if running and open_it:start(folder)
        raise ValueError(f'The update did not work and the earlier version is back. {error}')
    return dict(report(folder,port),updated=True,backup=str(backup),started=bool(open_it and running))


def stopped(folder,seconds=20):
    until=time.monotonic()+seconds
    while control(folder,'status')[1]!='stopped':
        if time.monotonic()>=until:return False
        time.sleep(.4)
    return True


def rename(old,new):
    # A virus scanner or a closing process can hold a folder for a moment.
    for attempt in range(12):
        try:return old.rename(new)
        except PermissionError:
            if attempt==11:raise ValueError(f'{old} is in use by another program.')
            time.sleep(.5)


def copy_database(source,target):
    before,after=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True),sqlite3.connect(target)
    try:before.backup(after)
    finally:
        before.close()
        after.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    commands=parser.add_subparsers(dest='action',required=True)
    p=commands.add_parser('setup',help='Install, start and check Asterhall in one step')
    p.add_argument('--destination',type=Path,help='New folder. Default: Asterhall in the user folder')
    p.add_argument('--port',type=int,help='Default: the first free port from %d'%FIRST_PORT)
    team=p.add_mutually_exclusive_group()
    team.add_argument('--agents',help='harness[:name[:model]], for example codex,claude:Iris,codex:Ada:gpt-6-sol. Default: one agent per harness on this PC')
    team.add_argument('--config',type=Path,help='A complete team file')
    p.add_argument('--harness',action='append',default=[],metavar='"Name=command"',help='A harness that is not in the list. The command must start it in ACP mode')
    p.add_argument('--no-start',action='store_true')
    p=commands.add_parser('skills',help="Save the Asterhall skills in an agent's personal skill folder")
    p.add_argument('--destination',type=Path,required=True)
    p.add_argument('--for',dest='agents',nargs='+',choices=list(SKILL_HOMES),default=[])
    p.add_argument('--folder',type=Path,action='append',default=[],help='Skill folder of an agent that is not listed')
    p.add_argument('--replace',action='store_true',help='Connect skills of another installation to this one')
    p=commands.add_parser('update',help='Update an idle installation and keep a backup')
    p.add_argument('--destination',type=Path,required=True)
    p.add_argument('--no-start',action='store_true')
    commands.add_parser('inspect',help='Check local dependencies and CLI versions without model calls')
    for name in ('validate','install'):
        p=commands.add_parser(name)
        p.add_argument('--config',type=Path,required=True)
        if name=='install':
            p.add_argument('--destination',type=Path,required=True)
            p.add_argument('--port',type=int,default=41882)
    args=parser.parse_args()
    if args.action=='inspect':return inspect()
    if args.action=='setup':return setup(args.destination,args.port,args.agents,args.config,not args.no_start,args.harness)
    if args.action=='skills':return save_skills(args.destination,args.agents,args.folder,args.replace)
    if args.action=='update':return update(args.destination,not args.no_start)
    config=roster.require_known(roster.read(args.config))
    if args.action=='validate':return config
    return install(args.destination,config,args.port)


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    try:
        print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (OSError,sqlite3.Error,ValueError,subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
