"""Messages the user took back. Nothing is deleted: a request and everything it produced leave the chat and later packets."""
import json

POSTS = '(select post from asterhall_withdrawn where back=0)'


def setup(db):
    # One row per hidden post. The row whose post is the request itself carries the state of the whole group.
    db.execute("""create table if not exists asterhall_withdrawn(
        post text primary key, request text not null, thread text not null, mark integer not null,
        back integer not null default 0)""")
    db.execute('create index if not exists asterhall_withdrawn_by_request on asterhall_withdrawn(request)')


def kept(column):
    """SQL condition for rows that did not come from a hidden post."""
    return f'({column} is null or {column} not in {POSTS})'


# An entry that somebody edited, or that other entries build on, has become the project's own.
RECORDS = f"""(rev>1 or {kept('post')} or exists(select 1 from asterhall_records d
    where d.project=asterhall_records.project and instr(d.depends,asterhall_records.id)))"""


def hidden(db, post):
    return bool(db.execute('select 1 from asterhall_withdrawn where post=? and back=0', (post,)).fetchone())


def newest(db, thread):
    return db.execute('select coalesce(max(seq),0) from posts where thread=?', (thread,)).fetchone()[0]


def cover(db, post, request, thread, mark):
    db.execute('insert or replace into asterhall_withdrawn values(?,?,?,?,0)', (post, request, thread, mark))


def late(db, thread, post):
    """A reply or notice that arrives after its request was taken back stays with it."""
    if post.get('author') == -1 or not post.get('quote'):
        return
    row = db.execute('select request,mark from asterhall_withdrawn where post=? and back=0', (post['quote'],)).fetchone()
    if row:
        cover(db, post['id'], row[0], thread, row[1])


def take(db, thread, request):
    """Hide the request with all replies and notices that answer it. Later messages from the user stay."""
    mark, group = newest(db, thread), {request}
    cover(db, request, request, thread, mark)
    for row in db.execute('select body from posts where thread=? and seq>(select seq from posts where id=?) order by seq',
                          (thread, request)).fetchall():
        post = json.loads(row[0])
        if post['author'] != -1 and post.get('quote') in group:
            group.add(post['id'])
            cover(db, post['id'], request, thread, mark)


def restore(db, thread, request):
    db.execute('update asterhall_withdrawn set back=1,mark=? where request=?', (newest(db, thread), request))


def overview(db):
    result = {}
    for row in db.execute('select post,request,thread from asterhall_withdrawn where back=0 order by rowid'):
        result.setdefault(row[1], dict(request=row[1], thread=row[2], posts=[]))['posts'].append(row[0])
    return list(result.values())


def notes(db, thread, seen):
    """What a continuing session has to be told, because it already read the message."""
    lines = []
    for body, back in db.execute("""select p.body,w.back from asterhall_withdrawn w join posts p on p.id=w.post
            where w.post=w.request and w.thread=? and w.mark>=? and p.seq<=? order by p.seq""", (thread, seen, seen)):
        text = json.loads(body)['text']
        quoted = json.dumps(text if len(text) <= 300 else text[:300].rstrip() + ' […cut]', ensure_ascii=False)
        lines.append(f'The user put this message back. It and the replies to it count again: {quoted}' if back else
                     f'The user took back this message. Disregard it and every reply to it, including your own: {quoted}')
    return lines


def action(c, args):
    """Take back one of the user's messages, or put it back. A run that is still going is stopped first."""
    thread, request = args.get('thread'), args.get('post')
    if type(args.get('back')) != bool:
        raise ValueError('Choose whether to take back the message or put it back.')
    with c.LOCK, c.database(True) as db:
        row = db.execute('select p.body,t.archived,t.project from posts p join threads t on t.id=p.thread where p.id=? and p.thread=?',
                         (request, thread)).fetchone()
        if not row or json.loads(row['body'])['author'] != -1:
            raise ValueError('You can only take back your own messages.')
        if row['archived']:
            raise ValueError('This conversation is read-only.')
        if args['back']:
            if not hidden(db, request):
                raise ValueError('This message is already back.')
            restore(db, thread, request)
        else:
            if hidden(db, request):
                return dict(ok=True)
            # A review that this request started runs under its own message.
            reviews = {r[0] for r in db.execute("select request from asterhall_peers where origin_post=? and stage='running'", (request,))}
            jobs = [j for j in c.RUNNING.values() if j.request == request or j.request in reviews]
            if any(j.phase == 'Integrating' for j in jobs):
                raise ValueError('Integration already started.')
            take(db, thread, request)
            for job in jobs:
                job.cancel.set()
            run = c.persist.ACTIVE.get(request)
            if run:
                run.cancel.set()
        c.archive.touch(db, row['project'])
    return dict(ok=True)
