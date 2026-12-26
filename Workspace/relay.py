"""Relay: agents take turns in the real project folder. Each one starts from the previous handoff."""
import json
import sqlite3

import mail
import withdrawn

STEPS = 6


def steps(args, targets):
    """Validate an ordered list of steps. Each selected agent holds the baton once."""
    if args.get('relay') is not True:
        return None
    raw = args.get('steps')
    if args.get('mode') != 'work' or not isinstance(raw, list) or not 2 <= len(raw) <= STEPS:
        raise ValueError(f'Choose 2–{STEPS} agents for a relay.')
    result = []
    for item in raw:
        if not isinstance(item, dict) or item.get('mode') not in ('work', 'plan') or not isinstance(item.get('brief', ''), str):
            raise ValueError('Check each relay step.')
        if len(item.get('brief', '')) > 500:
            raise ValueError('Keep each step’s focus under 500 characters.')
        result.append(dict(agent=item.get('agent'), mode=item['mode'], brief=item.get('brief', '').strip()))
    if [s['agent'] for s in result] != targets:
        raise ValueError('The relay order changed. Review it again.')
    return result


def order(c, plan, n):
    """Where this agent stands, and what came before."""
    lines = [f'Relay, step {n + 1} of {len(plan)}. The steps run one after another in the same project folder:']
    for i, s in enumerate(plan):
        lines.append(f"{i + 1}. {c.NAMES[s['agent']]} · {'can edit files' if s['mode'] == 'work' else 'read-only check'}"
                     + (f" · {s['brief']}" if s['brief'] else '') + (' ← you' if i == n else ''))
    lines.append('Do only your step. Leave the rest to the others.' +
                 (' If an earlier step needs a fix, ask its owner with ::ask @Name | what to change. They may get another turn before the relay moves on.' if n else '') +
                 ' End with ::handoff for the next step.')
    return '\n'.join(lines)


def compose(c, jobs, plan, n, results):
    """Build this step just before it runs, so it sees finished work and current mail."""
    job = jobs[n]
    note = order(c, plan, n)
    if results:
        note += '\nReplies from earlier steps, as quoted working notes:\n' + json.dumps(
            [dict(name=c.NAMES[a], reply=c.packets.cut(text, 5000)) for a, text in results], ensure_ascii=False)
    with c.database(True) as db:
        row = db.execute('select seq,body from posts where id=?', (job.request,)).fetchone()
        post = json.loads(row['body'])
        thread = db.execute('select * from threads where id=?', (job.thread,)).fetchone()
        focus = c.packets.task_focus(db, c.archive.get(db, job.task)) if job.task else None
        new = c.compose(db, thread, job.agent, post['text'], job.mode, job.cwd, job.settings, job.request,
                        quote=post.get('quote'), before=row['seq'], carry=job.carry, team=job.team, focus=focus, note=note,
                        policy=job.session.policy)
        job.prompt, job.session, job.inbox = new.prompt, new.session, new.inbox
        c.carry_mail(db, job)


def reply(c, last, job, wave, limit):
    """An extra turn for an agent with unread mail. It keeps the access its own step had."""
    text = (f'Team mail during the relay, reply {wave} of at most {limit}. Read “Waiting for you” and act on it within your own step. '
            'Answer each question with ::answer #Q… | what you did or found.')
    with c.database(True) as db:
        thread = db.execute('select * from threads where id=?', (job.thread,)).fetchone()
        turn = c.compose(db, thread, job.agent, text, job.mode, job.cwd, job.settings, job.request, carry=job.carry, team=job.team)
        turn.relay, turn.wave, turn.task = job.relay, wave, None
        turn.phase = f'Replying · {wave}/{limit}'
        turn.cancel = last.cancel
        c.launch(db, [turn])
    c.RUNNING[turn.id] = turn
    return turn


def attempt(c, job, results):
    """Run one turn to completion. Returns whether the relay can go on."""
    try:
        text, error = job.invoke(job.prompt, job.mode == 'work')
    except Exception:
        text, error = '', 'The agent could not start.'
    if not error and not text.strip():
        error = 'No final answer returned.'
    if not error:
        results.append((job.agent, text))
    job.finish(text, error)
    with c.database() as db:
        return db.execute('select stage from jobs where id=?', (job.id,)).fetchone()[0] == 'complete'


def run(jobs, plan, limit):
    import collab as c
    results, wave, reason = [], 0, ''
    done = 0
    try:
        for n, job in enumerate(jobs):
            if any(j.cancel.is_set() for j in jobs):
                reason = 'The relay was stopped.'
                break
            job.phase = f'Step {n + 1}/{len(jobs)} · ' + ('Working' if job.mode == 'work' else 'Checking')
            compose(c, jobs, plan, n, results)
            ok = attempt(c, job, results)
            done = n + 1
            if not ok:
                reason = f'{c.NAMES[job.agent]} did not finish step {n + 1}.'
                break
            # Settle questions between the steps that have already run before passing the baton.
            earlier = {j.agent: j for j in jobs[:done]}
            while wave < limit and not job.cancel.is_set():
                with c.database() as db:
                    due = mail.due(db, job.request, earlier)
                if not due:
                    break
                wave += 1
                for agent in sorted(due, key=lambda a: list(earlier).index(a)):
                    with c.LOCK:
                        if any(j.agent == agent for j in c.RUNNING.values()):
                            continue
                        turn = reply(c, job, earlier[agent], wave, limit)
                    ok = attempt(c, turn, results)
                    if not ok:
                        reason = f'{c.NAMES[agent]} could not finish a requested follow-up.'
                        break
                if not ok:
                    break
            if not ok:
                break
    except (OSError, ValueError, sqlite3.Error) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else 'Asterhall could not continue the relay.'
    finally:
        left = [j for j in jobs if j.id in c.RUNNING]
        close(c, jobs, left, reason, done)


def close(c, jobs, left, reason, done):
    """Release every waiting agent and say plainly which steps never started."""
    with c.LOCK:
        try:
            with c.database(True) as db:
                stopped = any(j.cancel.is_set() for j in jobs)
                for j in left:
                    db.execute("update jobs set stage=?,ended=? where id=?", ('stopped' if stopped else 'skipped', c.now(), j.id))
                open_asks = db.execute("select count(*) from asterhall_mail where request=? and stage='open'",
                                       (jobs[0].request,)).fetchone()[0]
                if left or reason:
                    names = ', '.join(c.NAMES[j.agent] for j in left)
                    text = (reason or 'The relay ended early.') + (f' Not started: {names}.' if left else '') + \
                        ' Earlier edits stay in the project.'
                else:
                    text = f'Relay finished. {done} steps, each checked in before the next began.'
                    if open_asks:
                        text += f" {open_asks} open {'question waits' if open_asks == 1 else 'questions wait'} on the project desk."
                c.add(db, jobs[0].thread, dict(author=-2, quote=jobs[0].request, tag='Relay', text=text))
                if c.alerts.inbox and not withdrawn.hidden(db, jobs[0].request):
                    c.alerts.finished(db, jobs[-1], c.NAMES)
        except sqlite3.Error:
            pass
        finally:
            for j in left:
                c.RUNNING.pop(j.id, None)
