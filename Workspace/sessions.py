"""Which native provider session each agent uses. The provider keeps the transcript, Asterhall keeps the ledger."""
import time
import uuid

import harnesses
import profiles

POLICIES = ('auto', 'continue', 'fresh', 'clean')
FULL = .65     # Start over before a provider has to compact mid-task.
TURNS = 12     # Used when a provider does not report how full its context is.
MISSING = 'asterhall-session-missing'
now = lambda: int(time.time() * 1000)


def setup(db):
    db.execute("""create table if not exists asterhall_sessions(
        id text primary key, thread text not null, agent integer not null, provider integer not null,
        native text not null, cwd text not null collate nocase, model text not null, stage text not null,
        turns integer not null, used integer, size integer, seen integer not null default 0,
        why text not null, created integer not null, last integer not null)""")
    db.execute('create index if not exists asterhall_sessions_by_seat on asterhall_sessions(thread,agent,stage)')
    # An empty thread is the agent's default everywhere.
    db.execute("""create table if not exists asterhall_session_habits(
        thread text not null, agent integer not null, policy text not null, primary key(thread,agent))""")


class Seat:
    """The plan for one turn. Adapters update it with what the provider actually did."""

    def __init__(self, thread, agent, cwd, model='', policy='auto', row=None, why=''):
        self.thread, self.agent, self.cwd, self.model, self.policy = thread, agent, str(cwd), model or '', policy
        self.key = row['id'] if row else uuid.uuid4().hex
        self.native = row['native'] if row else None
        self.resume = row is not None
        self.turns = row['turns'] if row else 0
        self.used, self.size = (row['used'], row['size']) if row else (None, None)
        self.seen = row['seen'] if row else 0
        self.last = row['last'] if row else 0
        self.why = why
        self.reached = 0
        self.sent = False
        self.copied = False    # This turn moved to a copy, because something else held the original.

    def text(self, prompt):
        """A continued session only needs what changed. A new one needs the whole packet."""
        delta = getattr(prompt, 'delta', None)
        return delta if self.resume and delta is not None else str(prompt)

    def start(self, native=None):
        """Claim an ID the provider lets us choose."""
        if not self.native:
            self.native = native or str(uuid.uuid4())
        return self.native

    def miss(self):
        """The provider could not reopen the session and no prompt was sent. Begin again with the full packet."""
        self.key, self.native, self.resume, self.turns = uuid.uuid4().hex, None, False, 0
        self.used = self.size = None
        self.why = 'The provider could not reopen the earlier session'

    def fill(self, used, size=None):
        if type(used) == int and used > 0:
            self.used = used
        if type(size) == int and size > 0:
            self.size = size

    def move(self, cwd):
        self.cwd = str(cwd)

    def view(self):
        return dict(policy=self.policy, resume=self.resume, why=self.why, turns=self.turns, used=self.used, size=self.size, copied=self.copied)


def habit(db, thread, agent):
    rows = dict(db.execute('select thread,policy from asterhall_session_habits where agent=? and thread in (?,?)',
                           (agent, thread, '')).fetchall())
    return rows.get(thread) or rows.get('') or 'auto'


def save_habit(db, args):
    agent, policy, thread = args.get('agent'), args.get('policy'), args.get('thread') or ''
    if type(agent) != int or agent not in profiles.SLOTS:
        raise ValueError('Select an agent.')
    if thread and not db.execute('select 1 from threads where id=?', (thread,)).fetchone():
        raise ValueError('Conversation not found.')
    if policy == 'inherit' and thread:
        db.execute('delete from asterhall_session_habits where thread=? and agent=?', (thread, agent))
    elif policy in POLICIES:
        db.execute('insert or replace into asterhall_session_habits values(?,?,?)', (thread, agent, policy))
    else:
        raise ValueError('Choose how sessions should start.')


def checked(value, agents):
    """Per-agent choices from one send. They override habits once and are not remembered."""
    if value is None:
        return {}
    if (not isinstance(value, dict) or any(k not in [str(i) for i in agents] or v not in POLICIES
                                           for k, v in value.items())):
        raise ValueError('Choose a session option for each selected agent.')
    return {int(k): v for k, v in value.items()}


def choose(db, thread, agent, cwd, model='', policy=None):
    """Decide once, with a reason the user can read."""
    policy = policy or habit(db, thread, agent)
    seat = lambda row=None, why='': Seat(thread, agent, cwd, model, policy, row, why)
    if policy == 'fresh':
        return seat(why='You asked for a new session')
    if policy == 'clean':
        return seat(why='New session with nothing carried over')
    row = db.execute("""select * from asterhall_sessions where thread=? and agent=? and stage='open'
        order by last desc, rowid desc limit 1""", (thread, agent)).fetchone()
    if not row:
        return seat(why='First session here')
    if row['provider'] != harnesses.mark(profiles.provider(agent)) or row['cwd'].casefold() != str(cwd).casefold():
        return seat(why='The project folder changed')
    if policy == 'auto':
        if row['model'] != (model or ''):
            return seat(why='The model changed')
        if row['used'] and row['size'] and row['used'] / row['size'] >= FULL:
            return seat(why=f"The last session was {round(100 * row['used'] / row['size'])}% full")
        if not (row['used'] and row['size']) and row['turns'] >= TURNS:
            return seat(why=f"The last session ran {row['turns']} turns")
    return seat(row, 'Picks up where it left off')


def record(db, seat, temporary=False):
    """Save the outcome of a turn that reached the provider."""
    if not seat or not seat.native or not seat.sent:
        return
    # A private parallel copy disappears after its run. It never replaces the session in the real folder.
    stage = 'closed' if temporary else 'open'
    if not temporary:
        db.execute("update asterhall_sessions set stage='closed' where thread=? and agent=? and id!=? and stage='open'",
                   (seat.thread, seat.agent, seat.key))
    db.execute("""insert into asterhall_sessions(id,thread,agent,provider,native,cwd,model,stage,turns,used,size,seen,why,created,last)
        values(?,?,?,?,?,?,?,?,1,?,?,?,?,?,?) on conflict(id) do update set native=excluded.native,
        stage=excluded.stage,turns=turns+1,model=excluded.model,used=coalesce(excluded.used,used),
        size=coalesce(excluded.size,size),seen=max(seen,excluded.seen),last=excluded.last""",
               (seat.key, seat.thread, seat.agent, harnesses.mark(profiles.provider(seat.agent)), seat.native, seat.cwd, seat.model, stage,
                seat.used, seat.size, seat.reached, seat.why, now(), now()))


def retire(db, args):
    """Close the open session. The provider's own transcript is left alone."""
    thread, agent = args.get('thread'), args.get('agent')
    if not db.execute("update asterhall_sessions set stage='closed' where thread=? and agent=? and stage='open'",
                      (thread, agent)).rowcount:
        raise ValueError('There is no open session to end.')


def overview(db):
    return dict(open=[dict(r) for r in db.execute("""select thread,agent,turns,used,size,why,created,last from
                    asterhall_sessions where stage='open'""")],
                habits=[dict(r) for r in db.execute('select thread,agent,policy from asterhall_session_habits')],
                full=FULL)
