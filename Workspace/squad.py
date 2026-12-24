"""Change the squad while Asterhall runs. A bot's slot, ID and provider are permanent; its name is only a label."""
import json

import profiles
import projects
import roster


def _free(c, db, slot):
    """A bot can leave once nothing is waiting on it."""
    name = profiles.NAMES[slot]
    if any(j.agent == slot for j in c.RUNNING.values()):
        raise ValueError(f'{name} is working. Wait for the run to finish or stop it first.')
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


def action(c, args):
    if args.get('do') == 'providers':
        return dict(providers=[dict(id=roster.PROVIDERS[i], name=c.discovery.ENGINES[i], installed=e['installed'], version=e.get('version', ''))
                               for i, e in enumerate(c.discovery.scan())])
    with c.LOCK:
        before = profiles.definition
        after, slot = roster.revise(before, args)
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
