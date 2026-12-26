"""Local project catalog. Store references and preferences, never move a linked folder."""
from pathlib import Path
import base64
import json
import os
import subprocess
import sys
import uuid
import archive
import mail
import persist
import withdrawn
import preferences
import discussion
import profiles
import sessions

GENERAL='Workbench'
THEMES=('frost','dusk','bloom','asterhall')
def setup(db,projects):
    db.execute("""create table if not exists asterhall_projects(
        id text primary key, title text not null, folder text not null unique collate nocase,
        theme text not null, team text not null, settings text not null default '{}',
        cover blob, rev integer not null default 1, linked integer not null default 0)""")
    db.execute('create table if not exists asterhall_job_roots(post text primary key, project text not null)')
    db.execute("""create table if not exists asterhall_thread_guides(
        thread text primary key references threads(id) on delete cascade,
        topic text not null, description text not null, revision integer not null)""")
    discussion.setup(db)
    archive.setup(db)
    mail.setup(db)
    sessions.setup(db)
    persist.setup(db)
    withdrawn.setup(db)
    # Existing reviews must remain anchored to their original project even after a move.
    db.execute("""insert or ignore into asterhall_job_roots select distinct j.post,t.project
        from jobs j join threads t on j.thread=t.id where j.post is not null and j.mode='work'""")

def catalog(db):
    rows=db.execute("""select id,title,folder,theme,team,settings,rev,linked,cover is not null as custom
                       from asterhall_projects order by rowid""")
    return [dict(dict(r),team=team(r),settings=json.loads(r['settings'])) for r in rows]

def get(db,key):
    if key==GENERAL:return None
    row=db.execute('select * from asterhall_projects where id=?',(key,)).fetchone()
    if not row:raise ValueError('Select an existing project.')
    return row

def root(db,projects,key):
    entry=get(db,key)
    path=Path(entry['folder']) if entry else projects/GENERAL
    try:
        if not path.is_dir() or path.resolve(strict=True)!=path:raise OSError
    except (OSError,RuntimeError):
        raise ValueError('Project folder unavailable. Reconnect the drive or check its location.')
    return path

def team(row):
    # A removed bot stays listed in the stored team, so bringing it back restores its projects.
    return [i for i in json.loads(row['team']) if i in profiles.ACTIVE] if row else list(profiles.ACTIVE)

def allowed(row,agent):
    if agent is None:return
    if type(agent)!=int or agent not in profiles.SLOTS:raise ValueError('Choose an agent.')
    if agent not in profiles.ACTIVE:raise ValueError(profiles.NAMES[agent]+' was removed from the squad.')
    if row and agent not in json.loads(row['team']):raise ValueError('Add this agent to the project team first.')

def settings(db,row):
    result=preferences.read(db)
    if row:
        for key,value in json.loads(row['settings']).items():
            result[int(key)]=preferences.validate(int(key),value)
    return result

def choice(db,args):
    agent=args.get('agent')
    entry=get(db,args.get('project') or GENERAL)
    if not entry:return dict(setting=preferences.save(db,agent,args.get('setting')))
    if agent is None:raise ValueError('Select an agent.')
    allowed(entry,agent)
    choices=json.loads(entry['settings'])
    if args.get('inherit') is True:choices.pop(str(agent),None)
    else:choices[str(agent)]=preferences.validate(agent,args.get('setting'))
    db.execute('update asterhall_projects set settings=?,rev=rev+1 where id=?',(json.dumps(choices),entry['id']))
    return dict(projects=catalog(db))

def checked_folder(raw,projects):
    folder=Path(raw)
    if not folder.is_absolute() or not folder.drive.endswith(':') or ':' in raw[2:]:
        raise ValueError('Choose an absolute folder on a local or mounted drive.')
    try:
        folder=folder.resolve(strict=True)
        if not folder.is_dir():raise OSError
    except (OSError,RuntimeError):raise ValueError('Folder unavailable. Check the path and drive.')
    base=projects.parent.resolve()
    if (base.is_relative_to(folder) or (folder.is_relative_to(base) and not folder.is_relative_to(projects.resolve())) or
        folder in (projects.resolve(),(projects/GENERAL).resolve(),Path.home(),Path(folder.anchor))):
        raise ValueError('Choose a dedicated project folder outside the Asterhall installation.')
    return folder

def save(db,args,projects):
    title=args.get('title','').strip()
    theme=args.get('theme')
    team=args.get('team')
    if not 0<len(title)<=70:raise ValueError('Enter a project name up to 70 characters.')
    if theme not in THEMES:raise ValueError('Choose an environment.')
    if (not isinstance(team,list) or not team or any(type(i)!=int or i not in profiles.ACTIVE for i in team)
        or len(team)!=len(set(team))):raise ValueError('Choose at least one team member.')
    cover=args.get('cover')
    if cover is not None and cover!='':
        if not isinstance(cover,str) or not cover.startswith('data:image/jpeg;base64,'):raise ValueError('Choose a valid cover.')
        try:cover=base64.b64decode(cover.split(',',1)[1],validate=True)
        except ValueError:raise ValueError('Invalid image data.')
        if len(cover)>1500000 or not cover.startswith(b'\xff\xd8\xff') or not cover.endswith(b'\xff\xd9'):
            raise ValueError('Invalid cover or image too large.')
    key=args.get('id')
    if key:
        old=get(db,key)
        if not old or old['rev']!=args.get('rev'):raise ValueError('Project changed. Reopen its settings.')
        team=team+[i for i in json.loads(old['team']) if i not in profiles.ACTIVE]
        db.execute('update asterhall_projects set title=?,theme=?,team=?,rev=rev+1 where id=?',
                   (title,theme,json.dumps(team),key))
    else:
        key='p'+uuid.uuid4().hex
        raw=args.get('folder','').strip()
        if raw:
            folder=checked_folder(raw,projects)
            if any(Path(r['folder'])==folder for r in catalog(db)):raise ValueError('That folder is already in your library.')
        else:
            folder=projects/key
            folder.mkdir()
        db.execute('insert into asterhall_projects(id,title,folder,theme,team,linked) values(?,?,?,?,?,?)',
                   (key,title,str(folder),theme,json.dumps(team),int(bool(raw))))
    if cover is not None:db.execute('update asterhall_projects set cover=? where id=?',(cover or None,key))
    return dict(id=key,projects=catalog(db))

def threads(db):
    return [dict(r) for r in db.execute("""select t.*,coalesce(g.topic,'') as topic,
        coalesce(g.description,'') as description,coalesce(g.revision,0) as guideRev
        from threads t left join asterhall_thread_guides g on g.thread=t.id
        order by t.archived,t.created desc""")]


def thread_guide(db,tid):
    row=db.execute('select topic,description,revision from asterhall_thread_guides where thread=?',(tid,)).fetchone()
    return tuple(row) if row else ('','',0)


def write_guide(db,tid,args,renamed=False):
    old_topic,old_description,rev=thread_guide(db,tid)
    if args.get('guideRev',rev)!=rev:
        raise ValueError('This conversation changed. Reopen its settings to see the latest instructions.')
    def field(key,prior,limit):
        value=args.get(key,prior)
        if not isinstance(value,str) or '\0' in value:
            raise ValueError('Use plain text for the topic and description.')
        value=value.replace('\r\n','\n').replace('\r','\n').strip()
        if len(value)>limit:raise ValueError(f'The {key} can have up to {limit} characters.')
        if key=='topic' and '\n' in value:raise ValueError('Keep the topic on one line.')
        return value
    # Empty means follow the current name, including future renames.
    topic=field('topic',old_topic,160)
    description=field('description',old_description,4000)
    if renamed or (topic,description)!=(old_topic,old_description):
        db.execute("""insert into asterhall_thread_guides(thread,topic,description,revision) values(?,?,?,?)
                    on conflict(thread) do update set topic=excluded.topic,
                    description=excluded.description,revision=excluded.revision""",(tid,topic,description,rev+1))


def new_thread(db,args,stamp):
    title=args.get('title','').strip()
    if not 0<len(title)<=70:raise ValueError('Enter a conversation name.')
    member=args.get('member')
    project=args.get('project') or GENERAL
    allowed(get(db,project),member)
    tid=('dm' if member is not None else 'room')+uuid.uuid4().hex
    db.execute('insert into threads values(?,?,?,?,0,NULL,?)',(tid,title,member,project,stamp))
    write_guide(db,tid,args)
    return dict(id=tid)

def move(db,args):
    row=db.execute('select * from threads where id=?',(args.get('thread'),)).fetchone()
    if not row or row['archived']:raise ValueError('This conversation is read-only.')
    if args.get('from')!=row['project']:raise ValueError('Conversation moved. Reopen its details.')
    project=args.get('project') or GENERAL
    allowed(get(db,project),row['member'])
    title=args.get('title',row['title']).strip()
    if not 0<len(title)<=70:raise ValueError('Enter a conversation name.')
    write_guide(db,row['id'],args,renamed=title!=row['title'])
    db.execute('update threads set project=?,title=? where id=?',(project,title,row['id']))
    return dict(id=row['id'])

def pick():
    # Keep the native Windows dialog on its own GUI thread and out of the HTTP event loop.
    result=subprocess.run([sys.executable,'-B',__file__,'--choose-folder'],capture_output=True,
                          timeout=300,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:raise ValueError('Folder picker unavailable. Paste an absolute path instead.')
    return dict(folder=result.stdout.decode('utf8'))

if __name__=='__main__' and sys.argv[1:]==['--choose-folder']:
    from tkinter import Tk,filedialog
    window=Tk()
    window.withdraw()
    window.attributes('-topmost',True)
    selected=filedialog.askdirectory(parent=window,title='Choose an Asterhall project folder',mustexist=True)
    window.destroy()
    if selected:sys.stdout.buffer.write(str(Path(selected)).encode('utf8'))
