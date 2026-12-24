"""Change how the local Asterhall looks. Sends theme data to this PC only."""
import argparse
import http.client
import json
import os
from pathlib import Path
import sys

PORT=41882
here=Path(__file__).resolve()
if here.parents[3].name=='Workspace' and (here.parents[3]/'asterhall-port.txt').is_file():
    PORT=int((here.parents[3]/'asterhall-port.txt').read_text(encoding='ascii'))
elif (here.parents[1]/'installation.json').is_file():
    # A copy saved with "setup_asterhall.py skills" knows its installation.
    PORT=int(json.loads((here.parents[1]/'installation.json').read_text(encoding='utf8'))['port'])

def call(**data):
    conn=http.client.HTTPConnection('127.0.0.1',PORT,timeout=15)
    try:
        conn.request('POST','/api/peer',body=json.dumps(dict(data,op='theme',context=os.environ.get('ASTERHALL_PEER_CONTEXT'))).encode('utf8'),
                     headers={'X-Asterhall-Peer':'1','Content-Type':'application/json'})
        r=conn.getresponse()
        answer=json.loads(r.read())
        if r.status!=200:raise ValueError(answer.get('error','Asterhall refused this request.'))
        return answer
    finally:conn.close()

def parse():
    parser=argparse.ArgumentParser(description='List, switch, create, undo or delete Asterhall themes.')
    parser.add_argument('--from',dest='sender',help='Your own bot ID, so Asterhall can say who changed the theme')
    sub=parser.add_subparsers(dest='do',required=True)
    sub.add_parser('list',help='Show every theme and the one in use')
    sub.add_parser('show',help='Print one theme as JSON to adapt').add_argument('theme')
    sub.add_parser('use',help='Switch to a theme by name or ID').add_argument('theme')
    p=sub.add_parser('create',help='Create or replace a custom theme and apply it')
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--file',type=Path,help='UTF-8 JSON file, or - to read standard input')
    source.add_argument('--json',help='The theme as one JSON argument')
    sub.add_parser('undo',help='Go back to the theme before the last change')
    sub.add_parser('delete',help='Delete a custom theme by ID').add_argument('theme')
    return parser.parse_args()

def main():
    args=parse()
    if args.do in ('list','show'):
        data=call(do='list')
        if args.do=='list':
            return dict(current=data['current'],themes=[dict(id=t['id'],name=t['name'],note=t['note'],scheme=t['scheme'],builtIn=bool(t.get('shipped')))
                                                        for t in data['themes']])
        word=args.theme.strip().casefold()
        found=next((t for t in data['themes'] if word in (t['id'],t['name'].casefold())),None)
        if not found:raise ValueError('There is no theme with that name. List the themes first.')
        return {k:found[k] for k in ('name','note','colors','palace','weather','lettering','corners')}
    data=dict(do=args.do,sender=args.sender)
    if args.do=='create':
        text=args.json if args.json else sys.stdin.read() if str(args.file)=='-' else args.file.read_text(encoding='utf-8-sig')
        if len(text)>8000:raise ValueError('A theme is a short JSON object.')
        try:data['theme']=json.loads(text)
        except ValueError:raise ValueError('The theme is not valid JSON.')
    elif args.do in ('use','delete'):data['theme']=args.theme
    result=call(**data)
    return dict(current=result['theme']['id'],name=result['theme']['name'],scheme=result['theme']['scheme'],
                adjusted=result['adjusted'],url=f'http://127.0.0.1:{PORT}/')

if __name__=='__main__':
    sys.stdin.reconfigure(encoding='utf-8-sig')
    sys.stdout.reconfigure(encoding='utf8')
    try:print(json.dumps(main(),ensure_ascii=False,indent=1))
    except (OSError,http.client.HTTPException,ValueError) as error:
        reason=str(error) if isinstance(error,ValueError) else 'Cannot reach Asterhall. Open it with Start Asterhall first.'
        print(json.dumps(dict(error=reason),ensure_ascii=False))
        sys.exit(1)
