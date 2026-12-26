"""Read-only file discovery for a conversation's Work runs."""
from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import threading
from urllib.parse import unquote

import chatfiles
import parallel
import projects
import references as refs

MAX_ENTRIES = 60000
MAX_RESULTS = 2000
IGNORE = {'node_modules','__pycache__','venv','target','__macosx'}
THUMB_WORKERS = threading.Semaphore(2)
TEMPORARY = re.compile(r'(?i)^(?:scoped_dir\d+.*|fs-[a-z0-9]{6}|(?:chrome|chromium|edge|playwright)[_-](?:profile|user[_-]?data).*|user data|crashpad|code cache|gpucache|cache_storage|local storage|session storage|indexeddb|local state|login data|web data|history(?:-journal)?|.*\.(?:tmp|dmp|crdownload|part|sqlite3?|db(?:-wal|-shm|-journal)?))$')


def runs(host,thread,selected=None):
    if not isinstance(thread,str) or not thread:
        raise ValueError('Select a conversation.')
    if selected and (not isinstance(selected,str) or not re.fullmatch('[0-9a-f]{32}',selected)):
        raise ValueError('Invalid run.')
    with host.database() as db:
        records=db.execute("""select j.post,min(j.created) started,max(j.ended) ended,
            group_concat(distinct j.agent) agents,max(j.stage='running') active
            from jobs j join posts p on p.id=j.post and p.thread=j.thread
            where j.thread=? and j.mode='work' and (? is null or j.post=?)
            group by j.post order by started desc limit 100""",(thread,selected,selected)).fetchall()
        loops={r[0] for r in db.execute('select request from asterhall_persist where thread=?',(thread,))}
    results=[]
    for run,start,end,agents,active in records:
        if not re.fullmatch('[0-9a-f]{32}',run or ''):continue
        members=[int(a) for a in agents.split(',')]
        # A persistent run has one worker, but its files stay in a separate copy as well.
        apart=host.persist.live(run)
        results.append(dict(id=run,started=start,ended=end,agents=members,persist=run in loops,
                            active=bool(active) or apart is not None,parallel=len(members)>1 or run in loops))
    if selected and not results:raise ValueError('No such Work run in this conversation.')
    return results


def allowed(rel):
    parts=rel.split('/')
    if (not rel or len(rel)>2048 or any(not p or p.startswith('.') or p.endswith((' ','.'))
            or p.casefold() in IGNORE or TEMPORARY.match(p) or refs.PRIVATE.search(p) or Path(p).is_reserved()
            or re.search(r'[\x00-\x1f<>:"\\|?*\u202a-\u202e\u2066-\u2069]',p) for p in parts)
            or parts[0].casefold() in parallel.RESERVED or parts[-1].casefold() in parallel.RESERVED):return False
    try:chatfiles.checked_name(parts[-1])
    except ValueError:return False
    return True


def project(host,thread,run):
    with host.database() as db:
        row=db.execute("""select r.project from asterhall_job_roots r join posts p on p.id=r.post
                          where p.thread=? and r.post=?""",(thread,run['id'])).fetchone()
        if not row:raise ValueError('This run has no recorded project.')
        return projects.root(db,host.PROJECTS,row[0])


def archive(host,run):
    parent=host.DATA/'parallel'
    root=parent/run['id']
    parallel.verify(parent,True)
    parallel.verify(root,True)
    return root


def manifest(host,run):
    root=archive(host,run)
    changes=parallel.safe(root,'changes.json')
    parallel.verify(changes)
    return root,json.loads(changes.read_text('utf8'))


def working(host,thread,run,agent):
    if not run['parallel']:return project(host,thread,run),None
    root=archive(host,run)
    work=root/'work'
    parallel.verify(work,True)
    tree=work/str(agent)
    if run['persist']:
        loop=host.persist.live(run['id'])
        if not loop:return None,None
        parallel.verify(tree,True)
        return tree,loop.draft.baseline
    with host.LOCK:
        job=next((j for j in host.RUNNING.values() if j.thread==thread and j.agent==agent
                  and j.request==run['id'] and j.parallel and j.tree==tree),None)
        if not job:return None,None
        baseline=job.file_baseline
    parallel.verify(tree,True)
    return tree,baseline


def changed(run,rel,meta,baseline):
    # Parallel copies preserve mtimes. A newly copied import may have an older timestamp.
    if baseline is not None and rel.casefold() not in baseline:return True
    stamp=meta.st_mtime_ns//1000000
    return stamp>=run['started'] and (run['active'] or run['ended'] is not None and stamp<=run['ended'])


def row(rel,agent,meta,state):
    ext=Path(rel).suffix.lower()
    kind=refs.BINARY.get(ext,'text' if ext in refs.TEXT else 'file').split('/')[0]
    return dict(asset=rel,agent=agent,kind='pdf' if ext=='.pdf' else kind,size=meta.st_size,
                modified=meta.st_mtime_ns//1000000,state=state)


def scan(root,run,agent,baseline,listing,media_only=False):
    if root is None:return
    todo=[(root,'')]
    budget=MAX_ENTRIES
    while todo:
        parent,prefix=todo.pop()
        try:
            parallel.verify(parent,True)
            with os.scandir(parent) as entries:
                for ent in entries:
                    budget-=1
                    if budget<0:
                        listing['limited']=True
                        return
                    name=ent.name
                    if name.startswith('.'):continue
                    try:
                        if ent.is_dir(follow_symlinks=False):
                            if (name.casefold() in IGNORE|parallel.RESERVED or TEMPORARY.match(name)
                                or refs.PRIVATE.search(name)):continue
                        elif media_only and os.path.splitext(name)[1].lower() not in refs.BINARY:continue
                        meta=ent.stat(follow_symlinks=False)
                    except OSError:continue
                    if getattr(meta,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:continue
                    rel=prefix+name
                    if stat.S_ISDIR(meta.st_mode):
                        todo.append((Path(ent.path),rel+'/'))
                    elif (stat.S_ISREG(meta.st_mode) and meta.st_nlink in (0,1) and
                          changed(run,rel,meta,baseline) and allowed(rel)):
                        if media_only and not 0<meta.st_size<=128*1024**2:continue
                        try:parallel.verify(Path(ent.path))
                        except (OSError,ValueError):continue
                        listing['files'].append(row(rel,agent,meta,'live' if run['active'] else 'project'))
        except (ValueError,OSError):continue


def listing(host,args):
    thread=args.get('thread')
    choices=runs(host,thread)
    wanted=args.get('run')
    result=dict(runs=choices,files=[],limited=False,run=None)
    if not choices:return result
    selected=next((r for r in choices if r['id']==wanted),None) if wanted else choices[0]
    if not selected:
        selected=runs(host,thread,wanted)[0]
        choices.append(selected)
    result['run']=selected['id']
    if selected['parallel'] and not selected['active']:
        try:root,items=manifest(host,selected)
        except FileNotFoundError:return result
        for i,item in enumerate(items):
            rel=item['path']
            if not allowed(rel):continue
            for variant in item['variants']:
                agent=variant['agent']
                if not variant['hash'] or agent not in selected['agents']:continue
                try:
                    file=parallel.safe(root,f'{i}/{agent}.candidate')
                    parallel.verify(file)
                    state='merged' if item['choice']==agent else 'saved'
                    result['files'].append(row(rel,agent,file.stat(),state))
                except (OSError,ValueError):continue
    else:
        for agent in selected['agents']:
            try:
                tree,base=working(host,thread,selected,agent)
                scan(tree,selected,agent,base,result)
            except FileNotFoundError:continue
    result['files'].sort(key=lambda item:(-item['modified'],item['asset']))
    if len(result['files'])>MAX_RESULTS:
        result.update(limited=True,files=result['files'][:MAX_RESULTS])
    return result


@lru_cache(maxsize=192)
def _digest(path,stamp,size,file_id):
    return parallel.digest(path)


def digest(path):
    info=path.stat()
    return _digest(path,info.st_mtime_ns,info.st_size,info.st_ino)


def target(host,args):
    thread,agent,rel=args.get('thread'),args.get('agent'),args.get('asset')
    if not args.get('run') or type(agent)!=int or not isinstance(rel,str) or not allowed(rel):
        raise ValueError('Invalid file reference.')
    run=runs(host,thread,args['run'])[0]
    if agent not in run['agents']:raise ValueError('This agent was not part of that run.')
    name=Path(rel).name
    if not run['parallel'] or run['active']:
        tree,base=working(host,thread,run,agent)
        if tree:
            path=parallel.safe(tree,rel)
            parallel.verify(path)
            if changed(run,rel,path.stat(),base):return path,name,None,False
        raise ValueError('This draft is no longer available. Refresh the list.')
    root,items=manifest(host,run)
    for i,item in enumerate(items):
        if item['path']!=rel:continue
        variant=next((v for v in item['variants'] if v['agent']==agent and v['hash']),None)
        if not variant:break
        if item['choice']==agent:
            try:
                path=parallel.safe(project(host,thread,run),rel)
                parallel.verify(path)
                if digest(path)==variant['hash']:return path,name,None,False
            except (ValueError,OSError):pass
        # The project may have moved on. Preview the retained version, never overwrite anything.
        path=parallel.safe(root,f'{i}/{agent}.candidate')
        parallel.verify(path)
        if digest(path)==variant['hash']:return path,name,None,True
        break
    raise ValueError('This saved version is unavailable.')


def from_message(host,thread,body,raw):
    run,agent=body.get('quote'),body.get('author')
    if not run or type(agent)!=int or agent<0 or not re.fullmatch('[a-f0-9]{32}',run):return None
    rel=refs.LINE.sub('',unquote(raw).replace('\\','/')).removeprefix('./')
    if not allowed(rel):return None
    with host.database() as db:
        if not db.execute("""select 1 from jobs where thread=? and post=? and mode='work'
                      group by post having count(distinct agent)>1""",(thread,run)).fetchone():
            # The commander and the worker talk about the same copy.
            agent=host.persist.worker(db,run)
            if agent is None:return None
    try:
        resolved=target(host,dict(thread=thread,run=run,agent=agent,asset=rel))
    except (OSError,ValueError):pass
    else:
        marker=refs.LINE.search(raw)
        return resolved[0],resolved[1],int(marker[1] or marker[2]) if marker else None,resolved[3]
    files=listing(host,dict(thread=thread,run=run))['files']
    items=[x for x in files if x['agent']==agent and
           (x['asset'].casefold()==rel.casefold() or x['asset'].casefold().endswith('/'+rel.casefold()))]
    exact=[x for x in items if x['asset'].casefold()==rel.casefold()]
    found=exact or items
    if len(found)!=1:return None
    path,name,_,stored=target(host,dict(thread=thread,run=run,agent=agent,asset=found[0]['asset']))
    marker=refs.LINE.search(raw)
    return path,name,int(marker[1] or marker[2]) if marker else None,stored


@lru_cache(maxsize=64)
def _thumbnail(path,stamp,size,identity):
    from PIL import Image, ImageOps
    with THUMB_WORKERS,Image.open(path,formats=['PNG','JPEG','WEBP','GIF','BMP']) as image:
        if image.width*image.height>32_000_000:raise ValueError('Image too large for thumbnail.')
        image.draft('RGB',(360,216))
        image.thumbnail((360,216))
        out=BytesIO()
        ImageOps.exif_transpose(image).convert('RGB').save(out,'JPEG',quality=83)
        return out.getvalue()


def thumbnail(path):
    info=path.stat()
    if info.st_size>refs.MAX_BYTES:raise ValueError('Image too large for thumbnail.')
    return _thumbnail(path,info.st_mtime_ns,info.st_size,info.st_ino)
