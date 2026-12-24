"""Local text and file handoffs. No CLI account secrets or database access."""
import argparse
import base64
import http.client
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
import uuid

PORT=41882
here=Path(__file__).resolve()
if here.parents[3].name=='Workspace' and (here.parents[3]/'asterhall-port.txt').is_file():
    PORT=int((here.parents[3]/'asterhall-port.txt').read_text(encoding='ascii'))
elif (here.parents[1]/'installation.json').is_file():
    # A copy saved with "setup_asterhall.py skills" knows its installation.
    PORT=int(json.loads((here.parents[1]/'installation.json').read_text(encoding='utf8'))['port'])
PROFILE={'.codex':'codex','.claude':'claude','config':'antigravity','.dsh':'deepseek'}
LIMIT=64*1024*1024

def call(data):
    conn=http.client.HTTPConnection('127.0.0.1',PORT,timeout=50)
    try:
        conn.request('POST','/api/peer',body=json.dumps(data).encode('utf8'),
                     headers={'X-Asterhall-Peer':'1','Content-Type':'application/json'})
        r=conn.getresponse()
        answer=json.loads(r.read())
        if r.status!=200:raise ValueError(answer.get('error','Asterhall refused this request.'))
        if 'thread' in answer:answer['url']=f"http://127.0.0.1:{PORT}/#chat/{answer['thread']}"
        return answer
    finally:conn.close()

def local_file(name,limit):
    path=Path(name)
    if not path.is_absolute():path=Path.cwd()/path
    if not path.drive.endswith(':') or ':' in str(path)[2:] or path.is_reserved():
        raise ValueError('Select a regular file on a local drive.')
    if (path.name.startswith('.') or any(x.lower() in {'.ssh','.aws','.gnupg','.git','.env'} for x in path.parts)
        or re.search('credentials|passwords|secrets|auth[.]json|tokens[.]json|^id_rsa|^id_ed25519',path.name,re.I)):
        raise ValueError('Do not share private settings or credentials.')
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('Choose a regular file, not a link.')
    if info.st_size>limit:raise ValueError('The attachments or message exceed the limit.')
    with path.open('rb') as f:data=f.read(limit+1)
    if len(data)!=info.st_size:raise ValueError('File changed while reading.')
    return data

def parse():
    parser=argparse.ArgumentParser(description='Ask a teammate in a dedicated local Asterhall chat.')
    sub=parser.add_subparsers(dest='op',required=True)
    sub.add_parser('list',help='Show agent aliases and project membership')
    sub.add_parser('id',help='Generate a receipt for a new request')
    s=sub.add_parser('send',help='Start or continue a peer conversation')
    s.add_argument('--to',required=True)
    s.add_argument('--from',dest='sender')
    s.add_argument('--project',help='Project ID from list, defaults to the current Asterhall run or Workbench')
    s.add_argument('--id',required=True,help='Unique receipt from the id command')
    parent=s.add_mutually_exclusive_group(required=True)
    parent.add_argument('--title')
    parent.add_argument('--reply-to',metavar='RECEIPT')
    msg=s.add_mutually_exclusive_group(required=True)
    msg.add_argument('--text')
    msg.add_argument('--text-file')
    s.add_argument('--file',action='append',default=[])
    s.add_argument('--wait',type=int,default=0,metavar='SECONDS')
    for verb in ('status','wait'):
        p=sub.add_parser(verb)
        p.add_argument('receipt')
        if verb=='wait':p.add_argument('--timeout',type=int,default=120)
    return parser.parse_args()

def main():
    args=parse()
    if args.op=='id':return dict(receipt=uuid.uuid4().hex)
    context=os.environ.get('ASTERHALL_PEER_CONTEXT')
    if args.op=='list':
        info=call(dict(op='list',context=context))
        if not info.get('sender'):
            engine=PROFILE.get(Path(__file__).resolve().parents[3].name)
            matches=[k for k,v in info['providers'].items() if v==engine]
            if len(matches)==1:info['sender']=matches[0]
        return info
    timeout=getattr(args,'timeout',getattr(args,'wait',0))
    if not 0<=timeout<=600:raise ValueError('Wait up to 600 seconds at a time.')
    if args.op=='send':
        sender=args.sender
        if not context:
            engine=PROFILE.get(Path(__file__).resolve().parents[3].name)
            if engine:
                matches=[k for k,v in call(dict(op='list'))['providers'].items() if v==engine]
                if sender is None and len(matches)==1:sender=matches[0]
                if sender not in matches:raise ValueError('Use --from with your own bot ID from list.')
            if not sender:raise ValueError('Specify your own agent with --from.')
        if len(args.file)>8:raise ValueError('Choose at most eight files.')
        text=args.text if args.text is not None else local_file(args.text_file,128000).decode('utf-8-sig')
        files=[];room=LIMIT
        for name in args.file:
            raw=local_file(name,room)
            room-=len(raw)
            files.append(dict(name=Path(name).name,data=base64.b64encode(raw).decode('ascii')))
        reply=call(dict(op='send',context=context,sender=sender,to=args.to,project=args.project,
                   text=text,files=files,receipt=args.id,replyTo=args.reply_to,title=args.title or ''))
        if reply['stage']=='pending':
            reply['next']='Open the Asterhall chat and approve or decline the review.'
            return reply
    else:reply=call(dict(op='status',receipt=args.receipt))
    until=time.monotonic()+timeout
    while reply['stage'] in ('pending','running') and time.monotonic()<until:
        time.sleep(min(1.5,max(.01,until-time.monotonic())))
        reply=call(dict(op='status',receipt=reply['receipt']))
    return reply

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    try:print(json.dumps(main(),ensure_ascii=False))
    except (OSError,http.client.HTTPException,ValueError) as error:
        reason=str(error) if isinstance(error,ValueError) else 'Cannot reach local Asterhall or read a file. Check the receipt before retrying.'
        print(json.dumps(dict(error=reason),ensure_ascii=False))
        sys.exit(1)
