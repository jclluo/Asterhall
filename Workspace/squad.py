"""Change the squad and its harnesses while Asterhall runs. A bot's slot, ID and harness are permanent; its name is only a label."""
import ctypes
import json
import os
import threading

import acp
import harnesses
import language
import preferences
import profiles
import projects
import roster
import work_tools

_checking = threading.Lock()
_asking = threading.Lock()


def _free(c, db, slot):
    """A bot can leave once nothing is waiting on it."""
    name = profiles.NAMES[slot]
    if any(j.agent == slot for j in c.RUNNING.values()):
        raise ValueError(f'{name} is working. Wait for the run to finish or stop it first.')
    if any(slot in (r.view['commander'], r.view['worker']) for r in c.persist.ACTIVE.values()):
        raise ValueError(f'{name} is part of a persistent run. Wait for it to finish or stop it first.')
    if db.execute("select 1 from asterhall_peers where ? in (sender,recipient) and stage in ('pending','running')", (slot,)).fetchone():
        raise ValueError(f'{name} has an open peer request. Settle it first.')
    for project in projects.catalog(db):
        if project['team'] == [slot]:
            raise ValueError(f"{name} is the only member of {project['title']}. Add someone else first.")


def _join(db, slot, keys):
    """Add the bot to projects the user picked. Being in the squad alone opens no project folder."""
    if not isinstance(keys, list) or any(not isinstance(k, str) for k in keys):
        raise ValueError('Choose existing projects.')
    for key in dict.fromkeys(keys):
        members = json.loads(projects.get(db, key)['team'])
        if slot not in members:
            db.execute('update asterhall_projects set team=?,rev=rev+1 where id=?', (json.dumps([*members, slot]), key))


# --- Harnesses
def view(p, entry=None):
    """One harness for the interface: whether it is here and what its agents can choose."""
    spec, seen = harnesses.spec(p), harnesses.seen(p)
    usual = preferences.DEFAULTS[p] if harnesses.is_native(p) else ('', '')
    names = {m['id']: m['name'] for m in seen.get('models') or []}
    row = dict(id=spec['id'], name=spec['name'], native=harnesses.is_native(p), own=bool(spec.get('own')), site=spec.get('site', ''),
               command=harnesses.text(spec.get('command') or []), models=[dict(id=m, name=names.get(m, m)) for m in preferences.models(p)],
               efforts=preferences.efforts(p), limits=preferences.limits(p), usual=dict(model=usual[0], effort=usual[1]),
               checked=seen.get('at', 0), ok=seen.get('ok'), note=seen.get('note', ''), readOnly=harnesses.is_native(p) or seen.get('readOnly'),
               resumes=harnesses.is_native(p) or seen.get('resumes'))
    return dict(row, installed=entry['installed'], version=entry.get('version', '')) if entry else row


def used():
    return {harnesses.KEYS[p]: view(p) for p in dict.fromkeys(profiles.PROVIDERS)}


def catalogue(c):
    rows, busy = [], set(profiles.PROVIDERS[i] for i in profiles.ACTIVE)
    for p, key in enumerate(harnesses.KEYS):
        spec = harnesses.SPECS[key]
        if p in busy or not (spec.get('hidden') or spec.get('missing')):
            rows.append(view(p, c.discovery.entry(p)))
    return dict(harnesses=rows)


def consent(name, command):
    """Only the desktop can add a program. The loopback API and agents cannot answer this window."""
    if os.name != 'nt' or not _asking.acquire(blocking=False):
        return False
    try:
        text = language.say('Asterhall will start this program on your PC whenever an agent on {0} takes a turn:\n\n{1}\n\nOnly continue if you entered this command yourself.', name, command)
        # Yes/No, question icon, No preselected, in front of other windows.
        return ctypes.windll.user32.MessageBoxW(None, text, language.say('Add a harness'), 0x4 | 0x20 | 0x100 | 0x10000 | 0x40000) == 6
    finally:
        _asking.release()


def check(c, key, model=''):
    """Connect to a harness once and remember its models. No prompt is sent."""
    if not harnesses.known(key):
        raise ValueError('Choose a harness.')
    p = harnesses.index(key)
    if not _checking.acquire(timeout=60):
        raise ValueError('Another check is still running.')
    try:
        c.discovery.invalidate(p)
        if harnesses.is_native(p):
            entry = c.discovery.scan(True)[p]
            found = dict(ok=entry['installed'], note='' if entry['installed'] else f"{harnesses.name(p)} was not found on this PC.")
            rows = work_tools.codex_models(c.discovery.locate(p), c.cli_environment(p)) if p == 0 and entry['installed'] else []
            if rows:
                offered = {r['id']: [e for e in r['efforts'] if e in preferences.EFFORTS[0]] for r in rows}
                found.update(models=[dict(id=r['id'], name=r['name']) for r in rows], limits=offered)
        else:
            found = acp.check(p, model=model)
            if not found['ok'] and harnesses.seen(p).get('models'):
                # A sign-out or an outage does not make the known choices wrong.
                found = dict(harnesses.seen(p), **found)
    finally:
        _checking.release()
    harnesses.note(key, found)
    profiles.load(profiles.definition)
    return dict(harness=view(p, c.discovery.entry(p)))


def harness(c, args):
    do, key = args['do'], args.get('id')
    if do == 'harnesses':
        return catalogue(c)
    if do == 'check':
        return check(c, key, roster.setting(args.get('model', ''), 'model ID'))
    if do == 'saveHarness':
        entry = harnesses.describe(args.get('name'), args.get('command'), key)
        if not c.discovery.program(entry['command'][0]):
            raise ValueError(f"“{entry['command'][0]}” was not found on this PC. Enter its full path.")
        if harnesses.SPECS.get(key, {}).get('command') != entry['command'] and not consent(entry['name'], harnesses.text(entry['command'])):
            raise ValueError('Not added. The Windows confirmation was declined.')
        with c.LOCK:
            harnesses.save(entry)
            profiles.load(profiles.definition)
        return check(c, entry['id'])
    with c.LOCK:
        users = [b for b in profiles.BOTS if b['provider'] == key]
        if any(not b.get('removed') for b in users):
            raise ValueError('Remove the agents on this harness first.')
        harnesses.drop(key, bool(users))
        profiles.load(profiles.definition)
    return catalogue(c)


def action(c, args):
    if args.get('do') in ('harnesses', 'check', 'saveHarness', 'dropHarness'):
        return harness(c, args)
    with c.LOCK:
        before = profiles.definition
        after, slot = roster.revise(before, args)
        if args['do'] == 'add':
            bot = after['bots'][slot]
            preferences.checked(harnesses.index(bot['provider']), dict(model=bot.get('model', ''), effort=bot.get('effort', '')))
        existed = profiles.CONFIG.exists()
        try:
            with c.database(True) as db:
                if args['do'] == 'remove':
                    _free(c, db, slot)
                roster.bind(db, after['bots'])
                name = after['bots'][slot]['name']
                if args['do'] == 'add':
                    db.execute("insert or ignore into threads values(?,?,?,'Workbench',0,NULL,?)", ('dm' + str(slot), name, slot, c.now()))
                    _join(db, slot, args.get('projects', []))
                elif name != before['bots'][slot]['name']:
                    # Direct chats still titled after the bot follow it. Titles the user wrote stay.
                    db.execute('update threads set title=? where member=? and title=?', (name, slot, before['bots'][slot]['name']))
                roster.replace(profiles.CONFIG, after)
        except Exception:
            # The database did not commit, so the file goes back too.
            if existed:
                roster.replace(profiles.CONFIG, before)
            else:
                profiles.CONFIG.unlink(missing_ok=True)
            raise
        profiles.load(after)
        with c.database() as db:
            catalog = projects.catalog(db)
    return dict(agent=slot, projects=catalog)
