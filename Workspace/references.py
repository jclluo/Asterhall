"""User-initiated views of cited project files. Never serve a project directory."""
import ctypes
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import unquote

import chatfiles
import parallel
import projects

BINARY = {
    '.pdf':'application/pdf', '.png':'image/png', '.jpg':'image/jpeg', '.jpeg':'image/jpeg',
    '.gif':'image/gif', '.webp':'image/webp', '.avif':'image/avif', '.bmp':'image/bmp',
    '.wav':'audio/wav', '.mp3':'audio/mpeg', '.ogg':'audio/ogg', '.m4a':'audio/mp4',
    '.mp4':'video/mp4', '.webm':'video/webm', '.mov':'video/quicktime','.mkv':'video/x-matroska',
}
TEXT = set(('.md .markdown .txt .rst .log .csv .tsv .yaml .yml .toml .ini .json .jsonl .xml '
            '.html .htm .svg .css .scss .js .mjs .cjs .ts .jsx .tsx .vue .py .sql .java .cs '
            '.c .cpp .h .hpp .go .rs .kt .swift .lua .sh .ps1 .bat .cmd .gd .glsl .wgsl').split())
# Opening is separate from preview. Never dispatch shell scripts or shortcuts to Windows.
OPENABLE = (set(BINARY)-{'.mkv'}) | {'.txt','.md','.markdown','.html','.htm','.rtf','.docx','.xlsx','.pptx','.blend'}
MAX_BYTES = 32 * 1024 * 1024
MAX_TEXT = 512 * 1024
PRIVATE = re.compile(r'(?i)(?:^|[._-])(?:env|secrets?|passwords?|passwd|credentials?|tokens?|private[_-]?key|api[_-]?key|auth|cookies?|keychain|vault|id_rsa|id_ed25519)(?:$|[._-])')
LINE = re.compile(r'(?i)(?:#L(\d+)(?:C\d+)?(?:-L?\d+)?|:(\d+)(?::\d+)?)$')


def resolve_path(root, project, raw):
    name=unquote(raw,errors='strict').replace('\\','/')
    marker=LINE.search(name)
    line=None
    if marker:
        line=int(marker[1] or marker[2])
        name=name[:marker.start()]
    name=re.sub(r'(?i)^file:///(?=[a-z]:/)', '', name)
    if re.match(r'^/[a-zA-Z]:/',name):name=name[1:]
    if re.match(r'^[a-zA-Z]:/',name):
        try:name=Path(name).relative_to(root).as_posix()
        except ValueError:raise ValueError('This reference points outside its Asterhall project.')
    name=name.removeprefix('./')
    folder=name.endswith('/')
    simple=name[:-1] if folder else name
    if (not simple or name.startswith('/') or re.search(r'[\x00-\x1f<>:"|?*\u202a-\u202e\u2066-\u2069]',name)
            or any(not part or part.startswith('.') or part.endswith((' ','.')) or PRIVATE.search(part)
                   for part in simple.split('/'))):
        raise ValueError('Only ordinary files inside this project can be opened.')
    chatfiles.checked_name(simple.split('/')[-1])
    if folder:
        path=root
        for part in name[:-1].split('/'):
            if Path(part).is_reserved():raise ValueError('Invalid folder.')
            path=path/part
            parallel.verify(path,True)
    else:
        path=parallel.safe(root,name)
    try:
        resolved=path.resolve(strict=True)
        if not resolved.is_relative_to(root) or resolved!=path:
            raise ValueError('This path redirects outside the cited file.')
        parallel.verify(resolved,folder)
    except RuntimeError:raise ValueError('The cited file could not be resolved.')
    return resolved,line


def reveal(path):
    """Select the exact item, including paths with spaces or commas."""
    from ctypes import wintypes as w
    shell=ctypes.OleDLL('shell32')
    ole=ctypes.OleDLL('ole32')
    ole.CoInitialize(None)
    item=ctypes.c_void_p()
    try:
        shell.SHParseDisplayName(w.LPCWSTR(str(path)),None,ctypes.byref(item),0,None)
        shell.SHOpenFolderAndSelectItems(item,0,None,0)
    finally:
        if item.value:ctypes.windll.ole32.CoTaskMemFree(item)
        ctypes.windll.ole32.CoUninitialize()


def nearby_file(root,key,raw,text):
    """Try a bare name only under folders explicitly named in the same message."""
    name=LINE.sub('',raw)
    if not re.fullmatch(r'[\w .@()-]{1,160}\.[a-zA-Z0-9]{1,10}',name):return None
    labels=set(re.findall(r'`([\w @.-]{1,100})[/\\]?`',text))
    if len(labels)>24:return None
    matches=set()
    budget=3000
    for label in labels:
        try:base,_=resolve_path(root,key,label+'/')
        except (ValueError,OSError):continue
        pending=[base]
        while pending:
            parent=pending.pop()
            try:
                parallel.verify(parent,True)
                with os.scandir(parent) as entries:
                    for entry in entries:
                        budget-=1
                        if budget<0:return None
                        if entry.name.startswith('.') or entry.name in ('node_modules','__pycache__') or PRIVATE.search(entry.name):continue
                        if entry.is_dir(follow_symlinks=False):pending.append(Path(entry.path))
                        elif entry.name.casefold()==name.casefold():matches.add(Path(entry.path))
            except (ValueError,OSError):continue
    if len(matches)!=1:return None
    item=matches.pop().relative_to(root).as_posix()
    return resolve_path(root,key,item+raw[len(name):])


def cited_path(root,key,raw,text):
    # A post may introduce one base directory and then list short names under it.
    # Only explicit, quoted directory names can supply a base. Never walk the project.
    if not re.match(r'^[a-zA-Z]:|^[/\\]|^file:|^Projects[/\\]',raw,re.I) and not raw.endswith(('/','\\')):
        folders=list(dict.fromkeys(re.findall(r'`([^`\r\n]{1,260}[/\\])`',text)))
        if len(folders)==1 and not raw.startswith(folders[0]):
            try:return resolve_path(root,key,folders[0]+raw)
            except (OSError,ValueError):pass
    try:return resolve_path(root,key,raw)
    except FileNotFoundError:
        found=nearby_file(root,key,raw,text)
        if found:return found
        raise


def target(host,args):
    import run_files
    if 'asset' in args:return run_files.target(host,args)
    post,thread=args.get('post'),args.get('thread')
    if not all(isinstance(v,str) and v for v in (post,thread)):raise ValueError('Select a chat message.')
    with host.database() as db:
        row=db.execute('select p.body,t.project from posts p join threads t on t.id=p.thread where p.id=? and p.thread=?',
                       (post,thread)).fetchone()
        if not row:raise ValueError('Message unavailable.')
        body=json.loads(row[0])
        aid=args.get('attachment')
        if aid is not None:
            if not isinstance(aid,str) or aid not in (body.get('files') or []):raise ValueError('Attachment unavailable.')
            item=host.download(aid)
            if not item:raise ValueError('This attachment is no longer stored on this PC.')
            path,name=item
            parallel.verify(path)
            return path,name,None,True
        raw=args.get('ref')
        # Team lines are stored next to the message text, and can cite files too.
        cited='\n'.join([body.get('text',''),*(s.get('text','') for s in body.get('signals') or [])])
        if not isinstance(raw,str) or not 0<len(raw)<=2048 or raw not in cited:
            raise ValueError('This file was not cited in the selected message.')
        key=row[1]
        if body.get('quote'):
            original=db.execute('select project from asterhall_job_roots where post=?',(body['quote'],)).fetchone()
            if original:key=original[0]
        root=projects.root(db,host.PROJECTS,key)
    if body.get('quote') and body.get('author',-1)>=0:
        try:result=run_files.from_message(host,thread,body,raw)
        except (OSError,ValueError):result=None
        if result:return result
    path,line=cited_path(root,key,raw,cited)
    return path,path.name,line,False


def handle(host,args):
    import run_files
    try:
        if args.get('action')=='list':return run_files.listing(host,args)
        path,name,line,attachment=target(host,args)
        ext=Path(name).suffix.lower()
        size=path.stat().st_size
        op=args.get('action')
        mime=BINARY.get(ext)
        if op=='thumbnail' and mime and mime.startswith('image/'):
            return run_files.thumbnail(path)
        folder=path.is_dir()
        can_open=not attachment and (folder or ext in OPENABLE)
        if folder:
            if op=='inspect':
                return dict(name=name,line=None,size=None,path=str(path),canOpen=True,kind='folder')
            if op not in ('open','reveal'):raise ValueError('Choose Open folder to browse this directory.')
        if op=='inspect':
            return dict(name=name,line=line,size=size,path=None if attachment else str(path),
                        saved=bool(attachment and not args.get('attachment')),
                        canOpen=can_open,kind='text' if ext in TEXT else mime or 'other',
                        limited=size>(MAX_BYTES if mime else MAX_TEXT))
        if op=='reveal' and not attachment:
            reveal(path)
            return dict(ok=True)
        if op=='open' and can_open:
            os.startfile(str(path),'open')
            return dict(ok=True)
        if op=='content' and ext in TEXT:
            with path.open('rb') as f:data=f.read(MAX_TEXT)
            if data.startswith((b'\xff\xfe',b'\xfe\xff')):
                text=data.decode('utf-16',errors='replace')
            else:
                if b'\x00' in data:raise ValueError('This file contains binary data.')
                text=data.decode('utf-8-sig',errors='replace')
            return dict(text=text)
        if op=='download' and attachment and not args.get('attachment') and mime:
            return dict(stream=register_stream(args,path))
        if op=='stream' and mime and mime.startswith(('audio/','video/')):
            return dict(stream=register_stream(args,path))
        if op=='content' and mime:
            if size>MAX_BYTES:raise ValueError('Media previews are limited to 32 MB.')
            with path.open('rb') as f:data=f.read(MAX_BYTES+1)
            if len(data)>MAX_BYTES:raise ValueError('This file grew during preview. Try again.')
            return data
        raise ValueError('This action is unavailable for this file type.')
    except FileNotFoundError:raise ValueError('File not found in this project. It may have moved.')
    except OSError:raise ValueError('Windows could not access this file or open the chosen app.')


# Media elements use native range requests. Keep only opaque, expiring IDs in URLs.
_streams={}
_lock=threading.Lock()


def register_stream(args,path):
    key=secrets.token_urlsafe(24)
    with _lock:
        while len(_streams)>=64:_streams.pop(next(iter(_streams)))
        _streams[key]=(time.monotonic()+3600,{k:args[k] for k in ('post','thread','ref','attachment','asset','agent','run','action') if k in args},path)
    return '/api/reference-media/'+key


def byte_range(header,size):
    if not size:raise ValueError
    if not header:return 0,size-1
    match=re.fullmatch(r'bytes=(\d*)-(\d*)',header)
    if not match or not any(match.groups()):raise ValueError
    if match[1]:
        start=int(match[1])
        end=min(int(match[2]),size-1) if match[2] else size-1
    else:
        start=max(0,size-int(match[2]))
        end=size-1
    if start>end:raise ValueError
    return start,end


def media(handler,host,key):
    with _lock:item=_streams.get(key)
    if not item or time.monotonic()>item[0]:
        return handler.reply(404)
    try:
        path,name,_,_=target(host,item[1])
        mime=BINARY.get(Path(name).suffix.lower(),'')
        download=item[1].get('action')=='download'
        if path!=item[2] or not mime or not (download or mime.startswith(('audio/','video/'))):raise ValueError
        f=path.open('rb')
    except (ValueError,OSError):
        return handler.reply(404)
    with f:
        size=os.fstat(f.fileno()).st_size
        header=handler.headers.get('Range')
        try:start,end=byte_range(header,size)
        except ValueError:
            handler.send_response(416)
            handler.send_header('Content-Range',f'bytes */{size}')
            handler.send_header('Content-Length','0')
            handler.end_headers()
            return
        handler.send_response(206 if header else 200)
        if header:handler.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        remaining=end-start+1
        if download:handler.send_header('Content-Disposition','attachment')
        handler.send_header('Content-Type','application/octet-stream' if download else mime)
        handler.send_header('Accept-Ranges','bytes')
        handler.send_header('Content-Length',str(remaining))
        handler.send_header('X-Content-Type-Options','nosniff')
        handler.send_header('Cross-Origin-Resource-Policy','same-origin')
        handler.send_header('Cache-Control','no-store')
        handler.end_headers()
        try:
            f.seek(start)
            while remaining:
                chunk=f.read(min(remaining,256*1024))
                if not chunk:break
                handler.wfile.write(chunk)
                remaining-=len(chunk)
        except OSError:pass
