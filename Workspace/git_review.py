"""Local, user-confirmed GitHub pushes for Asterhall project repositories."""
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import unicodedata

import language
import parallel
from language import say

# Never accept an approval flag, refspec, executable or URL from HTTP or agent output.
_review = threading.Lock()
_sending = None
_BRANCH = re.compile(r'[A-Za-z0-9_][A-Za-z0-9._/-]{0,199}')
_ORIGIN = re.compile(r'(https://github\.com/|git@github\.com:)([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100}?)(?:\.git)?/?')
_SHA = re.compile(r'[a-f0-9]{40}(?:[a-f0-9]{24})?')


def repositories(root):
    """Limit discovery to the selected project and its direct child checkouts."""
    parallel.verify(root, True)
    choices = {}
    for folder in [root, *sorted(root.iterdir())]:
        if folder != root and folder.name.startswith('.'):
            continue
        try:
            if folder != root and not folder.is_dir():
                continue
            parallel.verify(folder, True)
            parallel.verify(folder/'.git', True)
            if folder.resolve(strict=True) != folder or (folder/'.git').resolve(strict=True) != folder/'.git':
                continue
        except (OSError, ValueError, RuntimeError):
            continue
        choices[folder.relative_to(root).as_posix()] = folder
    return choices


def git(repo, *args, allow_empty=False, network=False, send=False):
    binary = shutil.which('git.exe' if os.name == 'nt' else 'git')
    if not binary or not Path(binary).is_absolute():
        raise ValueError('Git is unavailable on the Asterhall PC.')
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never', GIT_NO_REPLACE_OBJECTS='1',
               GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='https:ssh', GIT_OPTIONAL_LOCKS='0')
    # Only this validated project checkout, even when created by another Windows user.
    cmd = [binary, '-c', 'safe.directory='+repo.as_posix(), '-c','core.fsmonitor=false', *args]
    try:
        proc = subprocess.run(cmd, cwd=repo, env=env, shell=False, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=90 if network else 12,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError, subprocess.TimeoutExpired):
        if send:raise ValueError('Push result unknown. Check GitHub before trying again.')
        raise ValueError('Git did not respond. Check the project folder and Git installation.')
    if proc.returncode:
        if allow_empty and proc.returncode==1 and not proc.stdout:return ''
        if network:
            err = proc.stderr.lower()
            if b'authentication' in err or b'permission denied' in err or b'could not read username' in err:
                raise ValueError('GitHub denied access. Check Git sign-in and write access on the Asterhall PC.')
            if b'rejected' in err or b'protected branch' in err:
                raise ValueError('Git rejected the push. Check branch rules, local hooks and remote changes. No force push was attempted.')
            raise ValueError('Could not confirm GitHub status. Check the connection and remote branch before retrying.')
        raise ValueError('Cannot review this checkout. Check the local branch and its origin tracking branch.')
    return proc.stdout.decode('utf8','replace').rstrip('\r\n')


def destination(repo):
    url=git(repo,'remote','get-url','--push','--all','origin')
    match=_ORIGIN.fullmatch(url)
    if (not match or match[3] in ('.','..') or match[3].endswith('.') or
            git(repo,'remote','get-url','--all','origin') != url):
        raise ValueError('Use one matching GitHub origin for fetch and push, without embedded credentials.')
    if git(repo,'config','--bool','--get','remote.origin.mirror',allow_empty=True)=='true':
        raise ValueError('Mirror pushes are unavailable in Asterhall.')
    return url,match[2]+'/'+match[3]


def display(text):
    # Keep filenames and subject lines from imitating trusted dialog controls.
    return ''.join(ch if unicodedata.category(ch) not in ('Cc','Cf','Zl','Zp') else ' ' for ch in text)


def snapshot(repo):
    if Path(git(repo,'rev-parse','--show-toplevel'))!=repo:
        raise ValueError('Repository location changed. Review the project again.')
    url,slug=destination(repo)
    ref=git(repo,'symbolic-ref','--quiet','HEAD',allow_empty=True)
    branch=ref.removeprefix('refs/heads/')
    if not ref.startswith('refs/heads/') or not _BRANCH.fullmatch(branch):
        raise ValueError('Check out a named local branch before reviewing a push.')
    head=git(repo,'rev-parse','--verify',ref)
    base=git(repo,'rev-parse','--verify','refs/remotes/origin/'+branch)
    if not _SHA.fullmatch(head) or not _SHA.fullmatch(base):
        raise ValueError('Invalid local or remote commit.')
    if head==base:
        raise ValueError('No outgoing commits. This branch matches the last known origin/'+branch+'.')
    if git(repo,'merge-base',base,head)!=base:
        raise ValueError('This branch diverged or is behind. Sync with GitHub and review again.')
    span=base+'..'+head
    lines=git(repo,'log','--no-show-signature','--format=%H%x09%s','-n','51',span).splitlines()
    if not lines or len(lines)>50:
        raise ValueError('Use Git directly to review pushes larger than 50 commits.')
    commits=[]
    for line in lines:
        sha,_,title=line.partition('\t')
        if not _SHA.fullmatch(sha):raise ValueError('Invalid commit list.')
        commits.append(dict(sha=sha,title=display(title[:250])))
    paths=git(repo,'diff','--no-ext-diff','--no-textconv','--no-renames','--name-status','-z',span).split('\0')
    files=[display(status+'  '+path) for status,path in zip(paths[::2],paths[1::2])]
    if len(files)>2500:raise ValueError('Review this large change set directly in Git.')
    return dict(folder=str(repo),url=url,slug=slug,branch=branch,head=head,base=base,commits=commits,files=files)


def remote_head(repo,branch):
    ref='refs/heads/'+branch
    result=git(repo,'ls-remote','--exit-code','--refs','origin',ref,network=True)
    sha,_,name=result.partition('\t')
    if not _SHA.fullmatch(sha) or name!=ref:
        raise ValueError('Could not verify the GitHub branch.')
    return sha


def send(repo,approved):
    if snapshot(repo)!=approved:
        raise ValueError('The checkout, branch or commit changed. Review the latest version.')
    branch=approved['branch']
    if remote_head(repo,branch)!=approved['base']:
        raise ValueError('GitHub changed since the last sync. Fetch and review the new branch before pushing.')
    if snapshot(repo)!=approved:
        raise ValueError('The repository changed during verification. Review again.')
    # Exactly the approved object to one ordinary branch. Git enforces fast-forward checks and pre-push hooks.
    git(repo,'push','--porcelain','--no-follow-tags','--recurse-submodules=no','origin',
        approved['head']+':refs/heads/'+branch,network=True,send=True)
    if remote_head(repo,branch)!=approved['head']:
        raise ValueError('The push returned, but the GitHub branch could not be verified. Check GitHub.')


def confirm(review):
    # Only the desktop can consent. The loopback API and providers cannot return a Yes decision.
    try:
        p=subprocess.run([sys.executable,'-B',__file__,'--confirm'],input=json.dumps(review).encode(),
                         capture_output=True,timeout=300,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired:
        raise ValueError('Review expired. Nothing was pushed.')
    except OSError:raise ValueError('Asterhall could not open the Windows review window.')
    if p.returncode!=0:raise ValueError('Review window unavailable. Nothing was pushed.')
    return p.stdout==b'approved'


def busy():
    return _sending is not None


def available(folder):
    if _sending and (folder.is_relative_to(_sending) or _sending.is_relative_to(folder)):
        raise ValueError('Wait for the Git push to finish.')


def selected(host,args):
    with host.database() as db:
        row=db.execute('select project,archived from threads where id=?',(args['thread'],)).fetchone()
        if not row or row['archived'] or row['project']!=args['project']:
            raise ValueError('Select an active conversation in the intended project.')
        root=host.projects.root(db,host.PROJECTS,row['project'])
        if args.get('post'):
            link=db.execute('''select r.project from posts p join asterhall_job_roots r
                            on r.post=json_extract(p.body,'$.quote') where p.thread=? and p.id=?''',
                            (args['thread'],args['post'])).fetchone()
            if not link or link[0]!=row['project']:raise ValueError('This message belongs to another project.')
    available(root)
    if any(j.mode=='work' and host.overlaps(root,j.cwd) for j in host.RUNNING.values()):
        raise ValueError('Wait for project work to finish before reviewing a push.')
    try:choices=repositories(root)
    except OSError:raise ValueError('Project folder unavailable.')
    if not choices:raise ValueError('No Git checkout in this project or its direct subfolders.')
    return choices


def action(host,args):
    global _sending
    if (not isinstance(args,dict) or set(args)-{'thread','project','repo','post'} or
        not all(isinstance(x,str) for x in args.values()) or not args.get('project') or not args.get('thread')):
        raise ValueError('Select a project conversation.')
    with host.LOCK:
        choices=selected(host,args)
        key=args.get('repo')
        if not key and len(choices)>1:return dict(repos=list(choices))
        key=key or next(iter(choices))
        repo=choices.get(key)
        if not repo:raise ValueError('Choose a listed repository.')
    if not _review.acquire(blocking=False):
        raise ValueError('Finish the open Git review first.')
    try:
        review=snapshot(repo)
        if not confirm(review):return dict(cancelled=True)
        with host.LOCK:
            if selected(host,args).get(key)!=repo:
                raise ValueError('Project changed. Review it again.')
            _sending=repo
        try:
            send(repo,review)
            link='https://github.com/'+review['slug']+'/commit/'+review['head']
            message='Verified '+review['slug']+' · '+review['branch']+' · '+review['head'][:12]+'\n'+link
            with host.LOCK,host.database(True) as db:
                host.add(db,args['thread'],dict(author=-2,tag='Git push',text=message))
            return dict(pushed=True,sha=review['head'],branch=review['branch'],url=link)
        finally:
            with host.LOCK:_sending=None
    finally:_review.release()


def review_window(root,review):
    import tkinter as tk
    base='#171821'
    ink='#f0eefb'
    dim='#bcbcd1'
    accent='#c2afff'
    root.title('Asterhall · '+say('Review Git push'))
    root.configure(bg=base,padx=20,pady=17)
    root.minsize(460,400)
    width=min(780,root.winfo_screenwidth()-72)
    height=min(680,root.winfo_screenheight()-95)
    root.geometry(f'{width}x{height}+{max(0,(root.winfo_screenwidth()-width)//2)}+{max(0,(root.winfo_screenheight()-height)//2)}')
    root.approved=False
    def finish(approved=False):
        root.approved=approved
        root.destroy()
    root.protocol('WM_DELETE_WINDOW',finish)
    root.bind('<Escape>',lambda e:finish())
    def label(value,color=ink,font=('Segoe UI',10),pad=2):
        item=tk.Label(root,text=value,anchor='w',justify='left',bg=base,fg=color,font=font,wraplength=width-55)
        item.pack(fill='x',pady=pad)
        return item
    label(say('Review Git push'),ink,('Segoe UI Semibold',17))
    label(review['url'],accent,('Segoe UI Semibold',12))
    label(say('Branch')+'   '+review['branch'],ink,('Segoe UI Semibold',11))
    label(display(review['folder']),dim)
    label(say('From')+'   '+review['base'],dim,('Consolas',10))
    label(say('To')+'     '+review['head'],ink,('Consolas',10))
    actions=tk.Frame(root,bg=base)
    actions.pack(side='bottom',fill='x',pady=(10,0))
    def button(text,approved):
        b=tk.Button(actions,text=text,font=('Segoe UI Semibold',10),relief='flat',borderwidth=0,
                    padx=16,pady=9,bg=accent if approved else '#323342',fg=base if approved else ink,
                    command=lambda:finish(approved))
        b.pack(side='right',padx=(9,0))
        return b
    button(say('Approve & push'),True)
    cancel=button(say('Cancel'),False)
    notice=tk.Label(root,text=say('Only the commits shown will be pushed. This can trigger deployments. Uncommitted files stay local.'),
                    wraplength=width-55,bg=base,fg=dim,justify='left',anchor='w',font=('Segoe UI',10))
    notice.pack(side='bottom',fill='x',pady=(10,0))
    count=len(review['commits'])
    label(say('{0} outgoing commit' if count==1 else '{0} outgoing commits',count)+'   ·   '+say('{0} changed files',len(review['files'])),ink,('Segoe UI Semibold',11),7)
    body=tk.Frame(root,bg=base)
    body.pack(fill='both',expand=True)
    scroll=tk.Scrollbar(body)
    scroll.pack(side='right',fill='y')
    content=tk.Text(body,font=('Consolas',10),padx=12,pady=10,relief='flat',wrap='char',yscrollcommand=scroll.set,
                    bg='#101119',fg=ink,selectbackground='#59458c',height=8)
    scroll.config(command=content.yview)
    content.pack(fill='both',expand=True)
    for row in review['commits']:
        content.insert('end',row['sha']+'\n'+row['title']+'\n\n')
    content.insert('end','\n'.join(review['files']))
    content.configure(state='disabled')
    root.attributes('-topmost',True)
    root.after(400,lambda:root.attributes('-topmost',False))
    cancel.focus_set()


if __name__=='__main__' and sys.argv[1:]==['--confirm']:
    import tkinter as tk
    language.load(Path(__file__).resolve().parent.parent/'AsterhallData')
    app=tk.Tk()
    review_window(app,json.loads(sys.stdin.buffer.read()))
    app.mainloop()
    if app.approved:sys.stdout.buffer.write(b'approved')
