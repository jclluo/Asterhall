"""Agent-driven installation of an independent Windows Asterhall workspace."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import time
import uuid

import discovery
import roster

HERE = Path(__file__).resolve().parent
MODULES = """git_review.py work_tools.py chatfiles.py deepseek_acp.py asterhall-acp.mjs antigravity.py alerts.py
app.js attachments.js references.js references.css references.py run_files.py run_files.js bridge.js desktop.py tray.py notice_link.py capture.js collab.py discovery.py discussion.py
headless.py archive.py mail.py packets.py relay.py sessions.py signals.py hall.js hall.css palace.js salon.js desk.js desk.css briefing.js icons.js index.html asterhall.py parallel.py peer.js peer.py
preferences.py profiles.py projects.css projects.js projects.py roster.py setup_asterhall.py
sprites.js squad.js ui.css voice.js worlds.js language.py language.js chinese.json
skills/asterhall-peer/SKILL.md skills/asterhall-peer/agents/openai.yaml skills/asterhall-peer/scripts/asterhall_peer.py
skills/asterhall-install/SKILL.md skills/asterhall-install/agents/openai.yaml""".split() + ['Open Asterhall.cmd']
LAUNCHERS = ('Start Asterhall.bat', 'End Asterhall.bat')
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
                providers=dict(zip(roster.PROVIDERS,discovery.scan(True))), sprites=roster.SPRITES)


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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='action',required=True)
    commands.add_parser('inspect',help='Check local dependencies and CLI versions without model calls')
    for name in ('validate','install'):
        p=commands.add_parser(name)
        p.add_argument('--config',type=Path,required=True)
        if name=='install':
            p.add_argument('--destination',type=Path,required=True)
            p.add_argument('--port',type=int,default=41882)
    args=parser.parse_args()
    if args.action=='inspect':return inspect()
    config=roster.read(args.config)
    if args.action=='validate':return config
    return install(args.destination,config,args.port)


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    try:
        print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (OSError,sqlite3.Error,ValueError) as exc:
        sys.exit(str(exc))
