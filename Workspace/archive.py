"""Project memory that outlives any one session: a brief, decisions, tasks, facts and handoffs."""
import json
import re
import time
import uuid

import profiles
import withdrawn

KINDS = {
    'decision': ('D', ('proposed', 'accepted', 'retired')),
    'task': ('T', ('todo', 'doing', 'blocked', 'review', 'done', 'dropped')),
    'fact': ('F', ('active', 'retired')),
}
LETTER = {v[0]: k for k, v in KINDS.items()}
OPEN = ('todo', 'doing', 'blocked', 'review')
now = lambda: int(time.time() * 1000)


def setup(db):
    db.execute("""create table if not exists asterhall_briefs(
        project text primary key, goal text not null default '', rules text not null default '',
        rev integer not null default 1, updated integer not null)""")
    db.execute("""create table if not exists asterhall_records(
        id text primary key, project text not null, kind text not null, number integer not null,
        status text not null, title text not null, body text not null default '',
        owner integer, author integer not null, depends text not null default '[]',
        thread text, post text, result text not null default '',
        created integer not null, updated integer not null, rev integer not null default 1,
        unique(project,kind,number))""")
    db.execute("""create table if not exists asterhall_handoffs(
        id text primary key, project text not null, thread text not null, agent integer not null,
        body text not null, written integer not null, post text, created integer not null)""")
    db.execute('create index if not exists asterhall_handoffs_by_project on asterhall_handoffs(project,created)')
    db.execute('create table if not exists asterhall_pulse(project text primary key, stamp integer not null)')
    # What each turn actually read, kept beside the reply for later inspection.
    db.execute('create table if not exists asterhall_context(job text primary key, post text, body text not null)')
    db.execute('create index if not exists asterhall_context_by_post on asterhall_context(post)')


def touch(db, project):
    """Let clients know this project's desk changed without sending the whole desk on every poll."""
    db.execute("""insert into asterhall_pulse values(?,1)
        on conflict(project) do update set stamp=stamp+1""", (project,))


def ref(row):
    return KINDS[row['kind']][0] + str(row['number'])


def view(row):
    return dict(row, ref=ref(row), depends=json.loads(row['depends']))


def text(value, field, limit, required=False):
    if not isinstance(value, str) or '\0' in value:
        raise ValueError(f'Use plain text for the {field}.')
    value = value.replace('\r\n', '\n').replace('\r', '\n').strip()
    if required and not value:
        raise ValueError(f'Enter a {field}.')
    if len(value) > limit:
        raise ValueError(f'The {field} can have up to {limit:,} characters.')
    return value


def brief(db, project):
    row = db.execute('select goal,rules,rev,updated from asterhall_briefs where project=?', (project,)).fetchone()
    return dict(row) if row else dict(goal='', rules='', rev=0, updated=0)


def save_brief(db, project, args):
    old = brief(db, project)
    if args.get('rev') != old['rev']:
        raise ValueError('The brief changed. Reopen it to see the latest version.')
    goal, rules = text(args.get('goal', ''), 'goal', 3000), text(args.get('rules', ''), 'ground rules', 4000)
    db.execute("""insert into asterhall_briefs(project,goal,rules,rev,updated) values(?,?,?,?,?)
        on conflict(project) do update set goal=excluded.goal,rules=excluded.rules,rev=excluded.rev,
        updated=excluded.updated""", (project, goal, rules, old['rev'] + 1, now()))
    touch(db, project)
    return brief(db, project)


def records(db, project, kind=None, statuses=None):
    rows = [view(r) for r in db.execute(
        f'select * from asterhall_records where project=? and {withdrawn.RECORDS} order by created desc, number desc', (project,))]
    return [r for r in rows if (kind is None or r['kind'] == kind) and (statuses is None or r['status'] in statuses)]


def find(db, project, letter, number):
    row = db.execute('select * from asterhall_records where project=? and kind=? and number=?',
                     (project, LETTER.get(letter, ''), number)).fetchone()
    return view(row) if row else None


def get(db, key):
    row = db.execute('select * from asterhall_records where id=?', (key,)).fetchone()
    if not row:
        raise ValueError('This entry is no longer available.')
    return view(row)


def add(db, project, kind, title, *, author, body='', owner=None, status=None, thread=None, post=None, depends=()):
    """Create an entry. Repeating the same open statement returns the existing one."""
    fold = lambda s: re.sub(r'\W+', ' ', s.casefold()).strip()
    for row in records(db, project, kind):
        if fold(row['title']) == fold(title) and row['status'] not in ('retired', 'dropped', 'done'):
            return row
    number = db.execute('select coalesce(max(number),0)+1 from asterhall_records where project=? and kind=?',
                        (project, kind)).fetchone()[0]
    key, stamp = uuid.uuid4().hex, now()
    db.execute("""insert into asterhall_records(id,project,kind,number,status,title,body,owner,author,depends,
        thread,post,created,updated) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (key, project, kind, number, status or KINDS[kind][1][0], title, body, owner, author,
                json.dumps(list(depends)), thread, post, stamp, stamp))
    touch(db, project)
    return get(db, key)


def change(db, key, **fields):
    row = get(db, key)
    allowed = {'status', 'title', 'body', 'owner', 'result', 'depends'}
    fields = {k: json.dumps(v) if k == 'depends' else v for k, v in fields.items() if k in allowed}
    db.execute('update asterhall_records set ' + ','.join(k + '=?' for k in fields) +
               ',updated=?,rev=rev+1 where id=?', (*fields.values(), now(), key))
    touch(db, row['project'])
    return get(db, key)


def save(db, project, team, args):
    """An edit the user made in the desk. The user can set any status."""
    kind = args.get('kind')
    if kind not in KINDS:
        raise ValueError('Choose a decision, task or fact.')
    status = args.get('status') or ('accepted' if kind == 'decision' else KINDS[kind][1][0])
    if status not in KINDS[kind][1]:
        raise ValueError('Choose an available status.')
    title = text(args.get('title', ''), 'title', 900, True)
    body = text(args.get('body', ''), 'details', 6000)
    key, owner = args.get('id'), args.get('owner')
    # A task can keep an owner who has since left the team.
    keeps = key and owner is not None and owner == get(db, key)['owner']
    if owner is not None and not keeps and (type(owner) != int or owner not in team):
        raise ValueError('Choose a member of this project team.')
    depends = args.get('depends', [])
    known = {r['id']: r for r in records(db, project, 'task')}
    if not isinstance(depends, list) or len(depends) > 12 or any(d not in known for d in depends):
        raise ValueError('Choose earlier tasks from this project.')
    if key and loops(known, key, depends):
        raise ValueError('These tasks would wait on each other. Remove one link.')
    if not key:
        return add(db, project, kind, title, author=-1, body=body, owner=owner, status=status, depends=depends)
    old = get(db, key)
    if old['project'] != project or old['kind'] != kind or old['rev'] != args.get('rev'):
        raise ValueError('This entry changed. Reopen it to see the latest version.')
    return change(db, key, title=title, body=body, owner=owner, status=status, depends=depends)


def loops(known, key, depends):
    seen, queue = set(), list(depends)
    while queue:
        item = queue.pop()
        if item == key:
            return True
        if item not in seen and item in known:
            seen.add(item)
            queue += known[item]['depends']
    return False


def waiting(db, row):
    """Unfinished tasks that this one depends on."""
    rows = [get(db, d) for d in row['depends']]
    return [r for r in rows if r['status'] not in ('done', 'dropped')]


def handoff(db, project, thread, agent, body, post, written=True):
    db.execute('insert into asterhall_handoffs values(?,?,?,?,?,?,?,?)',
               (uuid.uuid4().hex, project, thread, agent, body, int(written), post, now()))
    # Keep the trail useful and bounded. The full replies stay in the conversations.
    db.execute("""delete from asterhall_handoffs where project=? and agent=? and id not in (select id from
        asterhall_handoffs where project=? and agent=? order by created desc, rowid desc limit 40)""",
               (project, agent, project, agent))
    touch(db, project)


def handoffs(db, project, thread=None, limit=12):
    """Latest handoff per agent and conversation, newest first. This conversation leads."""
    rows = db.execute(f"""select h.*,t.title from asterhall_handoffs h left join threads t on t.id=h.thread
        where h.project=? and {withdrawn.kept('h.post')} order by h.created desc, h.rowid desc""", (project,)).fetchall()
    seen, result = set(), []
    for row in rows:
        key = row['thread'], row['agent']
        if key not in seen:
            seen.add(key)
            result.append(dict(row))
    if thread:
        result.sort(key=lambda r: r['thread'] != thread)
    return result[:limit]


def pulse(db):
    """Small per-project summary for the hall and the sidebar."""
    result = {r['project']: dict(stamp=r['stamp'], tasks={}, decisions=0, proposed=0, facts=0, asks=0, mine=0)
              for r in db.execute('select * from asterhall_pulse')}
    blank = lambda key: result.setdefault(key, dict(stamp=0, tasks={}, decisions=0, proposed=0, facts=0, asks=0, mine=0))
    for r in db.execute(f'select project,kind,status,count(*) as n from asterhall_records where {withdrawn.RECORDS} group by 1,2,3'):
        item = blank(r['project'])
        if r['kind'] == 'task':
            item['tasks'][r['status']] = r['n']
        elif r['kind'] == 'fact' and r['status'] == 'active':
            item['facts'] = r['n']
        elif r['status'] == 'accepted':
            item['decisions'] = r['n']
        elif r['status'] == 'proposed':
            item['proposed'] = r['n']
    for r in db.execute(f"select project,recipient,count(*) as n from asterhall_mail where stage='open' and kind!='tell' and {withdrawn.kept('post')} group by 1,2"):
        blank(r['project'])['mine' if r['recipient'] == -1 else 'asks'] += r['n']
    return result


def names(slot):
    return profiles.OWNER if slot == -1 else profiles.called(slot)
