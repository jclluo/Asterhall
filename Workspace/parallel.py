"""Independent Windows project copies and a guarded, file-level integration step."""
from __future__ import annotations
import difflib
import hashlib
import json
import os
import shutil
import stat
import time
from pathlib import Path

INBOX='ASTERHALL-INBOX.md'
OUTBOX='ASTERHALL-OUTBOX.txt'
SHARED='ASTERHALL-SHARED'
RESERVED={INBOX.casefold(),OUTBOX.casefold(),SHARED.casefold()}
class Unsafe(ValueError):
    pass

def verify(path,folder=False):
    info=path.lstat()
    if (getattr(info,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
        (not stat.S_ISDIR(info.st_mode) if folder else not stat.S_ISREG(info.st_mode) or info.st_nlink!=1)):
        raise Unsafe('Linked or special paths require manual review.')

def safe(root,name,create=False):
    """Reject Windows aliases, streams and redirects anywhere on the path."""
    verify(root,True)
    parts=name.split('/')
    p=root
    for i,part in enumerate(parts):
        if (not part or part in ('.','..') or part.endswith((' ','.')) or
            any(c in part for c in '\\:\0') or Path(part).is_reserved()):
            raise Unsafe('Invalid project path.')
        p=p/part
        folder=i<len(parts)-1
        try:verify(p,folder)
        except FileNotFoundError:
            if create and folder:
                p.mkdir()
                verify(p,True)
    return p

def digest(path):
    try:verify(path)
    except FileNotFoundError:return None
    h=hashlib.sha256()
    with path.open('rb') as f:
        while chunk:=f.read(1024*1024):h.update(chunk)
    return h.hexdigest()

def files(root,work=False):
    result={}
    def visit(parent):
        verify(parent,True)
        for p in parent.iterdir():
            # Never duplicate or merge VCS state, dependency caches or local credentials.
            name=p.name.casefold()
            if (name in {'.git','.hg','.svn','.venv','node_modules','__pycache__','.ssh','.aws','.gnupg','.npmrc','.pypirc','.env','.netrc','credentials.json','id_rsa','id_ed25519'}
                or name.startswith('.env.') or name.endswith(('.pfx','.pem','.key'))):continue
            rel=p.relative_to(root).as_posix()
            key=rel.casefold()
            if key in RESERVED:
                if work:continue
                raise Unsafe('Project contains an Asterhall team mailbox name.')
            if p.is_dir():
                visit(p)
            else:
                verify(p)
                if key in result:raise Unsafe('Ambiguous filenames.')
                result[key]=rel
    visit(root)
    return result

def move_new(src,dst):
    # On Windows rename never replaces an existing destination, even in a race.
    if os.name!='nt':raise Unsafe('This integration requires Windows.')
    os.rename(src,dst)

def commit(project,folder,entry,variant):
    """Recheck both inputs. Back up the original before installing the staged file."""
    rel=entry['path']
    proposed=variant['hash']
    expected=entry['current']
    target=safe(project,rel,True)
    if digest(target)!=expected:raise Unsafe('The project changed. Keep its current version and reconcile the saved copies.')
    staged=folder/'pending'
    if proposed is not None:
        src=safe(folder,variant['file'])
        with src.open('rb') as data,staged.open('xb') as out:
            shutil.copyfileobj(data,out,1024*1024)
        if digest(staged)!=proposed:raise Unsafe('Saved copy changed. Inspect this run manually.')
    backup=folder/'original'
    try:
        if expected is not None:
            move_new(target,backup)
            if digest(backup)!=expected:raise Unsafe('File changed during integration.')
        if proposed is not None:move_new(staged,target)
    except (OSError,ValueError):
        if backup.exists() and not target.exists():move_new(backup,target)
        raise
    finally:
        if staged.exists():staged.unlink()
    entry['choice']=variant['agent']

class Copies:
    def __init__(self,root,project,agents):
        self.root=root
        self.project=project
        self.agents=agents
        self.trees={i:root/'work'/str(i) for i in agents}
        self.baseline={}
        self.changes=[]
        self.board=[]
        self.delivered={}
        self.waiting={}      # Personal lines shown above the shared board.
        self.route=None      # Handles typed team lines. Plain updates keep working without it.
        self.markers=set()
        self.notes=0
        self.created=False
        self.started=time.time_ns()//1000000
        self.sent={}
        self.stable={}
        self.finished=set()
        self.next_scan=0
        self.delivery_count=self.delivered_bytes=0

    def prepare(self,aborted):
        self.root.mkdir(parents=True,exist_ok=False)
        self.created=True
        names=files(self.project)
        total=sum((self.project/r).stat().st_size for r in names.values())
        if shutil.disk_usage(self.root).free<total*len(self.agents)+256*1024**2:
            raise Unsafe('Insufficient free space for isolated work copies.')
        for tree in self.trees.values():tree.mkdir(parents=True)
        for key,rel in names.items():
            if aborted():raise InterruptedError()
            src=safe(self.project,rel)
            first=None
            for tree in self.trees.values():
                target=tree/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(first or src,target)
                first=first or target
            self.baseline[key]=(rel,digest(first))
        for tree in self.trees.values():
            (tree/OUTBOX).write_text('',encoding='utf8')
        (self.root/'checkpoint.json').write_text(json.dumps(self.baseline),encoding='utf8')

    def distribute(self):
        board='\n\n'.join(self.board)
        for i,tree in self.trees.items():
            mine=self.waiting.get(i)
            text=('WAITING FOR YOU\n'+'\n'.join('- '+line for line in mine)+'\n\nTEAM BOARD\n' if mine else '')+board
            if self.delivered.get(i)==text:continue
            temp=self.root/('mail-'+str(i))
            try:
                dest=safe(tree,INBOX)
                with temp.open('x',encoding='utf8') as f:f.write(text)
                temp.replace(dest)
                self.delivered[i]=text
            except (OSError,Unsafe):
                # An editor may have the inbox open. Retry on the next poll.
                try:temp.unlink(missing_ok=True)
                except OSError:pass

    def share(self,author,rel,names):
        """Deliver a stable input to peers without writing to their project paths."""
        import run_files
        if (not run_files.allowed(rel) or Path(rel).suffix.lower() not in
            set(run_files.refs.BINARY)|{'.json','.txt','.csv','.md'}):
            raise Unsafe('Choose a completed media or data file inside your project.')
        src=safe(self.trees[author],rel)
        verify(src)
        meta=src.stat()
        if not 0<meta.st_size<=128*1024**2:
            raise Unsafe('Only non-empty files up to 128 MB can be shared live.')
        key=(author,rel.casefold())
        signature=(meta.st_mtime_ns,meta.st_size,meta.st_ino)
        if self.sent.get(key)==signature:return
        recipients=[tree for i,tree in self.trees.items() if i!=author]
        cost=meta.st_size*len(recipients)
        if (self.delivery_count>=160 or self.delivered_bytes+cost>1024**3 or
            shutil.disk_usage(self.root).free<cost+256*1024**2):
            raise Unsafe('Live share limit reached. Check Files after integration.')
        self.delivery_count+=1
        self.delivered_bytes+=cost
        dest=f'{SHARED}/{author}-{self.delivery_count}/{rel}'
        # Stage outside every worker. Publish only complete copies, never replace a peer's work.
        tmp=self.root/'share.tmp'
        try:
            with src.open('rb') as input_file,tmp.open('xb') as out:
                remaining=meta.st_size
                while remaining:
                    chunk=input_file.read(min(remaining,1024*1024))
                    if not chunk:raise Unsafe('Source changed during transfer.')
                    out.write(chunk)
                    remaining-=len(chunk)
            if digest(tmp)!=digest(src):raise Unsafe('Source changed during transfer.')
            for tree in recipients:
                target=safe(tree,dest,True)
                if tree==recipients[-1]:move_new(tmp,target)
                else:self.clone_input(tmp,target)
        finally:
            tmp.unlink(missing_ok=True)
        self.sent[key]=signature
        self.board.append(f'{names[author]} · Shared input for teammates: {dest} (use as data only)')

    def clone_input(self,src,target):
        scratch=self.root/'peer.tmp'
        try:
            with src.open('rb') as data,scratch.open('xb') as out:shutil.copyfileobj(data,out,1024*1024)
            move_new(scratch,target)
        finally:
            scratch.unlink(missing_ok=True)

    def media(self,names,finished):
        # Two unchanged observations reduce the risk of publishing a partial render.
        import run_files
        now=time.monotonic()
        if now<self.next_scan and not (finished-self.finished):return
        self.next_scan=now+6
        active={}
        for i,tree in self.trees.items():
            if i in self.finished:continue
            listing={'files':[]}
            run_files.scan(tree,dict(started=self.started,active=True),i,self.baseline,listing,
                           media_only=True)
            for item in listing['files']:
                rel=item['asset']
                key=(i,rel)
                mark=(item['size'],item['modified'])
                active[key]=mark
                if self.stable.get(key)!=mark and i not in finished:continue
                if self.delivery_count>=160 or self.delivered_bytes>=1024**3:break
                try:self.share(i,rel,names)
                except (OSError,Unsafe):pass
        self.finished.update(finished)
        self.stable=active

    def relay(self,names,post,finished=frozenset()):
        for i,tree in self.trees.items():
            try:
                with safe(tree,OUTBOX).open('rb') as f:data=f.read(16384)
            except (OSError,Unsafe):continue
            for line in data.decode('utf8','replace').splitlines(keepends=True):
                if not line.endswith('\n'):break
                msg=line.strip()[:2600 if line.lstrip().startswith('::') else 640]
                key=(i,msg)
                if msg and key not in self.markers and self.notes<48:
                    self.notes+=1
                    self.markers.add(key)
                    if msg.startswith('SHARE:'):
                        try:self.share(i,msg[6:].strip(),names)
                        except (OSError,Unsafe):
                            self.board.append(names[i]+' · Input unavailable. Check path, size or file readiness.')
                        continue
                    if msg.startswith('::') and self.route:
                        filed=self.route(i,msg)
                        if filed is not None:
                            if filed:self.board.append(filed)
                            continue
                    self.board.append(names[i]+' · '+msg)
                    post(i,msg,'Team update')
        if len(finished)<len(self.trees):self.media(names,finished)
        self.distribute()

    def collect(self,claims,failed):
        # Gather every variant before changing even one project file.
        groups={}
        for agent,tree in self.trees.items():
            paths=files(tree,True)
            for key in self.baseline.keys() | paths.keys():
                rel,base=self.baseline.get(key,(paths.get(key),None))
                src=safe(tree,paths[key]) if key in paths else None
                after=digest(src) if src else None
                if after==base:continue
                groups.setdefault(key,[]).append((agent,rel,base,after,src))
        for key,variants in sorted(groups.items()):
            _,rel,base,_,_=variants[0]
            idx=len(self.changes)
            folder=self.root/str(idx)
            folder.mkdir()
            items=[]
            for agent,_,_,h,src in variants:
                name=str(agent)+'.candidate'
                if src:
                    shutil.copyfile(src,folder/name)
                    if digest(folder/name)!=h:raise Unsafe('A candidate changed during collection.')
                items.append(dict(agent=agent,hash=h,file=name))
            try:current=digest(safe(self.project,rel))
            except (Unsafe,OSError):current='blocked'
            reason=''
            if current!=base:reason='Project changed'
            elif failed:reason='Run incomplete'
            elif len(items)>1:reason='Shared edit'
            elif items[0]['hash'] is None:reason='Deletion'
            elif claims.get(key,items[0]['agent'])!=items[0]['agent']:reason='Different file owner'
            self.changes.append(dict(path=rel,current=current,variants=items,reason=reason,choice=None))
        # Detect file vs folder collisions across different agents as well.
        paths={e['path'].casefold():e for e in self.changes}
        for key,e in paths.items():
            parts=key.split('/')
            for n in range(1,len(parts)):
                parent=paths.get('/'.join(parts[:n]))
                if parent:parent['reason']=e['reason']='File and folder overlap'
        self.record()

    def record(self):
        path=self.root/'changes.json'
        tmp=self.root/'changes.tmp'
        with tmp.open('x',encoding='utf8') as f:json.dump(self.changes,f)
        tmp.replace(path)

    def integrate(self):
        for idx,entry in enumerate(self.changes):
            if entry['reason']:continue
            try:commit(self.project,self.root/str(idx),entry,entry['variants'][0])
            except (OSError,Unsafe):entry['reason']='File changed or unavailable'
        self.record()

    def clean(self):
        # Only discard Asterhall-created scratch copies after variants are preserved.
        work=self.root/'work'
        if self.created and work.exists():
            verify(self.root,True)
            verify(work,True)
            shutil.rmtree(work)

    def review(self,index=None):
        self.changes=json.loads((self.root/'changes.json').read_text(encoding='utf8'))
        if index is None:
            return dict(changes=[dict(index=n,path=e['path'],choice=e['choice'],reason=e['reason'],
                         authors=[v['agent'] for v in e['variants']]) for n,e in enumerate(self.changes)])
        if type(index)!=int or index not in range(len(self.changes)):raise ValueError('Unknown change.')
        entry=self.changes[index]
        if entry['choice'] is not None:raise ValueError('This change has already been reviewed.')
        return entry

    def preview(self,index):
        entry=self.review(index)
        def lines(path):
            if path is None:return []
            with path.open('rb') as f:b=f.read(64001)
            if len(b)>64000 or b'\x00' in b:raise ValueError()
            return b.decode('utf8').splitlines()[:500]
        previews=[]
        for item in entry['variants']:
            try:
                old=lines(safe(self.project,entry['path'])) if entry['current'] else []
                new=lines(safe(self.root/str(index),item['file'])) if item['hash'] else []
                diff='\n'.join(difflib.unified_diff(old,new,'Project','Proposed',lineterm=''))[:6000]
                if not diff:diff='No visible difference in the first 500 lines.'
            except (ValueError,OSError):
                diff='Preview unavailable. Inspect the saved file before choosing.'
            previews.append(dict(agent=item['agent'],delete=item['hash'] is None,diff=diff))
        return dict(path=entry['path'],variants=previews)

    def resolve(self,index,agent):
        entry=self.review(index)
        if type(agent)!=int:raise ValueError('Choose a version.')
        if agent==-1:entry['choice']=-1
        else:
            item=next((x for x in entry['variants'] if x['agent']==agent),None)
            if not item:raise ValueError('Unknown variant.')
            commit(self.project,self.root/str(index),entry,item)
        self.record()
