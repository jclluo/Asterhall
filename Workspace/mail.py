"""Team mail. A question stays open until someone answers it, even across sessions."""
import time
import uuid

import archive
import signals
import themes
import withdrawn
from profiles import SLOTS

now = lambda: int(time.time() * 1000)
WAVES = 4


def setup(db):
    db.execute("""create table if not exists asterhall_mail(
        id text primary key, project text not null, thread text not null, request text, number integer not null,
        kind text not null, sender integer not null, recipient integer not null, body text not null,
        post text, stage text not null, answer text, answered_by integer, answer_post text,
        delivered integer not null default 0, returned integer not null default 0,
        created integer not null, settled integer)""")
    db.execute('create index if not exists asterhall_mail_by_project on asterhall_mail(project,stage,recipient)')
    db.execute("""create table if not exists asterhall_waves(
        job text primary key, request text not null, wave integer not null)""")


def send(db, project, thread, sender, recipient, body, *, kind='ask', request=None, post=None):
    key = uuid.uuid4().hex
    number = db.execute('select coalesce(max(number),0)+1 from asterhall_mail where project=?', (project,)).fetchone()[0]
    db.execute("""insert into asterhall_mail(id,project,thread,request,number,kind,sender,recipient,body,post,stage,created)
        values(?,?,?,?,?,?,?,?,?,?,?,?)""", (key, project, thread, request, number, kind, sender, recipient, body, post,
                                         'sent' if kind == 'tell' else 'open', now()))
    archive.touch(db, project)
    return get(db, key)


def get(db, key):
    row = db.execute('select * from asterhall_mail where id=?', (key,)).fetchone()
    if not row:
        raise ValueError('This message is no longer available.')
    return dict(row)


def settle(db, row, author, answer, post=None):
    """The first answer wins. Later ones stay in the conversation."""
    done = db.execute("""update asterhall_mail set stage='answered',answer=?,answered_by=?,answer_post=?,settled=?
        where id=? and stage='open'""", (answer, author, post, now(), row['id'])).rowcount
    if done:
        archive.touch(db, row['project'])
    return bool(done)


def close(db, row):
    db.execute("update asterhall_mail set stage='closed',settled=? where id=? and stage='open'", (now(), row['id']))
    archive.touch(db, row['project'])


def inbox(db, project, agent, thread):
    """Open questions for this agent, answers coming back, and unread heads-ups from this conversation."""
    rows = [dict(r) for r in db.execute(f"""select * from asterhall_mail where project=? and {withdrawn.kept('post')} and
        ((recipient=? and stage='open') or (recipient=? and kind='tell' and delivered=0 and thread=?)
         or (sender=? and stage='answered' and returned=0)) order by created, number""",
                                      (project, agent, agent, thread, agent))]
    return dict(asks=[r for r in rows if r['recipient'] == agent and r['stage'] == 'open'],
                answers=[r for r in rows if r['sender'] == agent and r['stage'] == 'answered'],
                tells=[r for r in rows if r['recipient'] == agent and r['kind'] == 'tell'])


def due(db, request, crew):
    """Agents in this run with something new to read. Only they are worth another turn."""
    result = {}
    for r in db.execute("""select * from asterhall_mail where request=? and kind!='tell' and
        ((stage='open' and delivered=0) or (stage='answered' and returned=0)) order by created,number""", (request,)):
        agent = r['recipient'] if r['stage'] == 'open' else r['sender']
        if agent in crew:
            result.setdefault(agent, []).append(dict(r))
    return result


def delivered(db, box):
    """Mark what a launched turn actually carries."""
    for r in box['asks'] + box['tells']:
        db.execute('update asterhall_mail set delivered=1 where id=?', (r['id'],))
    for r in box['answers']:
        db.execute('update asterhall_mail set returned=1 where id=?', (r['id'],))


def lines(box):
    result = []
    for r in box['asks']:
        kind = 'is blocked and needs' if r['kind'] == 'block' else 'asks'
        result.append(f"#Q{r['number']} {archive.names(r['sender'])} {kind}: {r['body']}")
    for r in box['answers']:
        result.append(f"Answer to your #Q{r['number']} ({r['body'][:200]}) from {archive.names(r['answered_by'])}: {r['answer']}")
    for r in box['tells']:
        result.append(f"{archive.names(r['sender'])} says: {r['body']}")
    return result


def waves(db, request):
    return db.execute('select coalesce(max(wave),0) from asterhall_waves where request=?', (request,)).fetchone()[0]


def overview(db):
    """Everything still open, plus recent traffic for the hall and message cards."""
    return [dict(r) for r in db.execute(f"""select id,project,thread,number,kind,sender,recipient,body,post,stage,answer,
        answered_by,answer_post,delivered,created,settled from asterhall_mail where {withdrawn.kept('post')} and (stage='open' or id in
        (select id from asterhall_mail order by created desc limit 80)) order by created""")]


def file(db, items, *, project, thread, agent, post, request, team):
    """Turn an agent's team lines into mail and archive entries. Returns cards for the message."""
    cards = []

    def card(verb, text, **extra):
        cards.append(dict(verb=verb, text=text, **extra))

    for item in items:
        verb, to, body, ref = item['verb'], item['to'], item['text'], item['ref']
        if verb in ('ask', 'block'):
            target = to if to in SLOTS and to in team and to != agent else signals.OWNER
            row = send(db, project, thread, agent, target, body, kind=verb, request=request, post=post)
            card(verb, body, mail=row['id'], ref='Q' + str(row['number']), to=target)
        elif verb == 'tell':
            group = [i for i in team if i != agent] if to in (signals.EVERYONE, None) else [to] if to in team and to != agent else []
            for i in group:
                send(db, project, thread, agent, i, body, kind='tell', request=request, post=post)
            if group:
                card('tell', body, to=group[0] if len(group) == 1 else signals.EVERYONE)
        elif verb == 'answer':
            row = None
            if ref and ref[0] == 'Q':
                row = db.execute("""select * from asterhall_mail where project=? and number=? and recipient=?
                    and stage='open'""", (project, ref[1], agent)).fetchone()
            if row and settle(db, dict(row), agent, body, post):
                card('answer', body, mail=row['id'], ref='Q' + str(row['number']), to=row['sender'])
        elif verb == 'decide':
            row = archive.add(db, project, 'decision', body, author=agent, thread=thread, post=post)
            card('decide', body, record=row['id'], ref=row['ref'])
        elif verb == 'fact':
            row = archive.add(db, project, 'fact', body, author=agent, thread=thread, post=post)
            card('fact', body, record=row['id'], ref=row['ref'])
        elif verb == 'task':
            row = archive.add(db, project, 'task', body, author=agent, thread=thread, post=post,
                              owner=to if to in SLOTS and to in team else None)
            card('task', body, record=row['id'], ref=row['ref'], to=row['owner'])
        elif verb == 'done':
            row = archive.find(db, project, 'T', ref[1]) if ref and ref[0] == 'T' else None
            if row and row['status'] in archive.OPEN:
                # Agents can say a task is ready. Only the user marks it finished.
                archive.change(db, row['id'], status='review', result=body)
                card('done', body, record=row['id'], ref=row['ref'])
        elif verb == 'handoff':
            archive.handoff(db, project, thread, agent, body, post)
            card('handoff', body)
        elif verb == 'theme':
            try:
                card('theme', themes.line(body, agent)['theme']['name'], done=True)
            except (OSError, ValueError) as error:
                card('theme', str(error)[:200], done=False)
    return cards


def limit(args):
    n = args.get('exchanges', 0)
    if type(n) != int or not 0 <= n <= WAVES:
        raise ValueError(f'Choose up to {WAVES} reply rounds.')
    return n


def answer(db, args):
    """The user answers or dismisses a question from the desk."""
    row = get(db, args.get('id'))
    if row['stage'] != 'open':
        raise ValueError('This question was already settled.')
    if args.get('close') is True:
        close(db, row)
    else:
        settle(db, row, -1, archive.text(args.get('text', ''), 'answer', 4000, True))
    return get(db, row['id'])
