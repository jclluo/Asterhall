"""Validate an agent-authored, data-only Asterhall team definition."""
import json
import os
from pathlib import Path
import re
import unicodedata
import uuid

import harnesses

SPRITES = ('bot',)
FIELDS = {'id', 'name', 'alias', 'role', 'provider', 'sprite', 'tint', 'hair',
          'eyes', 'look', 'trait', 'work', 'idle', 'former', 'removed', 'model', 'effort'}
MOST = 12          # Active bots the hall and the cards can show comfortably.
EARLIER = 8        # Former names kept per bot.
# Words with a fixed meaning in team lines, and references such as Q3 or T12.
TAKEN = {'all', 'team', 'everyone', 'asterhall', 'room', 'user'}
REFERENCE = re.compile(r'\b[QTDF]\d{1,6}\b', re.I)


def label(value, field, limit=32):
    if (not isinstance(value, str) or not 0 < len(value) <= limit or value != value.strip()
            or not value.isprintable() or any(c in value for c in '<>&"@＠')):
        raise ValueError(f'Use plain text for {field}, up to {limit} characters.')
    return value


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError('Colors must be #RRGGBB.')
    return value


def setting(value, field):
    """A model or effort as the harness spells it. Harnesses choose these themselves, so only the shape is checked."""
    if not isinstance(value, str) or len(value) > 200 or value != value.strip() or not value.isprintable():
        raise ValueError(f'Enter a valid {field}.')
    return value


def shades(tint):
    rgb = bytes.fromhex(tint[1:])
    return ['#' + bytes(round(c*(1-abs(p)) + 255*max(0,p)) for c in rgb).hex()
            for p in (-.65, -.35, 0, .35, .76)]


def palette(values, n):
    if not isinstance(values, list) or len(values) != n:
        raise ValueError(f'Expected {n} colors.')
    return [color(v) for v in values]


def validate(config):
    if not isinstance(config, dict) or set(config) - {'owner', 'bots'}:
        raise ValueError('Use an object with owner and bots.')
    members = config.get('bots')
    if not isinstance(members, list) or not members:
        raise ValueError('Define at least one bot.')
    bots, reserved, known = [], set(), set()
    for i, row in enumerate(members):
        if not isinstance(row, dict) or set(row) - FIELDS:
            raise ValueError(f'Unknown field or invalid bot at position {i+1}.')
        key = row.get('id')
        if not isinstance(key, str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,31}', key):
            raise ValueError('Specify a short lowercase bot ID beginning with a letter.')
        row = {'sprite': 'bot', **row}
        if not harnesses.is_id(row.get('provider')) or row.get('sprite') not in SPRITES:
            raise ValueError(f'Choose a supported harness and sprite for {key}.')
        name = label(row.get('name'), 'name', 24)
        alias = label(row.get('alias', key), 'alias')
        former = row.get('former', [])
        if not isinstance(former, list) or len(former) > EARLIER or row.get('removed', True) is not True:
            raise ValueError(f'Invalid former names or status for {key}.')
        mentions = {x.casefold() for x in (name, alias, key, *(label(f, 'former name', 24) for f in former))}
        if key in known or not row.get('removed') and mentions & reserved:
            raise ValueError(f'Duplicate bot ID, name or mention for {key}.')
        known.add(key)
        # A removed bot keeps its slot and ID, so old messages stay attributed. Its names are free again.
        if not row.get('removed'):
            reserved.update(mentions)
        role = label(row.get('role'), 'role', 80)
        tint = color(row.get('tint'))
        hair = palette(row.get('hair', shades(tint)), 5)
        eyes = palette(row.get('eyes', [hair[1]]*2), 2)
        bot = dict(row, alias=alias, hair=hair, eyes=eyes)
        for field in ('work','idle','look','trait'):
            if field in row:
                label(row[field], field, 240)
        for field in ('model', 'effort'):
            if field in row:
                setting(row[field], field)
        bot.setdefault('work', 'Follow the current assignment.')
        bots.append(bot)
    if all(b.get('removed') for b in bots):
        raise ValueError('Keep at least one bot.')
    return dict(owner=label(config.get('owner','You'), 'owner'), bots=bots)


def read(path):
    return validate(json.loads(Path(path).read_text(encoding='utf-8-sig')))


def require_known(config):
    """A new team only uses harnesses Asterhall can start. An installed team may outlive a definition."""
    for bot in config['bots']:
        if not harnesses.known(bot['provider']):
            raise ValueError(f"Unknown harness “{bot['provider']}” for {bot['name']}. Use one from the list or add its command.")
    return config


def write(path, config):
    data = json.dumps(validate(config), ensure_ascii=False, indent=2)
    with Path(path).open('x', encoding='utf8') as file:
        file.write(data + '\n')


def replace(path, config):
    """Swap the file in one step, so a crash never leaves half a roster."""
    path = Path(path)
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex)
    try:
        write(tmp, config)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def naming(config, name, slot=None):
    """A name people and agents can both use to reach exactly one bot."""
    label(name, 'name', 24)
    word = name.casefold()
    if word in TAKEN or '|' in name or REFERENCE.search(name) or word == config['owner'].casefold():
        raise ValueError(f'“{name}” already has a meaning in Asterhall. Choose another name.')
    for i, bot in enumerate(config['bots']):
        if i == slot or bot.get('removed'):
            continue
        if word in (bot['name'].casefold(), bot['alias'].casefold(), bot['id']):
            raise ValueError(f"{bot['name']} already answers to “{name}”.")
        if word in [f.casefold() for f in bot.get('former', [])]:
            raise ValueError(f"{bot['name']} used to be called “{name}”, and older messages still say so. Choose another name.")
    return name


def identify(config, name, provider):
    """A permanent ID. Names can change later, this cannot."""
    plain = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    base = re.sub(r'[^a-z0-9]+', '-', plain).strip('-')[:24].strip('-')
    if not re.match('[a-z]', base) or base in TAKEN:
        base = provider + '-bot'
    used = {b['id'] for b in config['bots']}
    used.update(w.casefold() for b in config['bots'] for w in (b['name'], b['alias'], *b.get('former', [])))
    used.discard(name.casefold())
    return next(k for k in (base, *(f'{base}-{n}' for n in range(2, 999))) if k not in used)


def revise(config, args):
    """Add, edit, remove or restore one bot. Slots, IDs and providers never change. Returns the new roster and slot."""
    config = json.loads(json.dumps(config))
    bots, action, slot = config['bots'], args.get('do'), args.get('agent')
    if action != 'add' and (type(slot) != int or not 0 <= slot < len(bots)):
        raise ValueError('Select an agent.')
    if action in ('add', 'restore') and sum(not b.get('removed') for b in bots) >= MOST:
        raise ValueError(f'A squad can have up to {MOST} agents. Remove one first.')
    if action == 'add':
        name, provider = naming(config, args.get('name')), args.get('provider')
        if not harnesses.known(provider):
            raise ValueError('Choose a harness.')
        like = args.get('like')
        if like is not None and (type(like) != int or not 0 <= like < len(bots)):
            raise ValueError('Select an agent.')
        # A duplicate takes over how the agent works. Name, color and history are its own.
        given = {k: bots[like][k] for k in ('work', 'trait', 'look', 'idle') if like is not None and k in bots[like]}
        given.update({k: args[k] for k in ('work', 'model', 'effort') if args.get(k)})
        bots.append(dict(given, id=identify(config, name, provider), name=name, role=args.get('role'), provider=provider, tint=args.get('tint')))
        slot = len(bots) - 1
    elif action == 'edit':
        bot = bots[slot]
        if bot.get('removed'):
            raise ValueError('Bring this agent back before changing it.')
        former = [f for f in bot.get('former', []) if f not in args.get('forget', [])]
        name = args.get('name', bot['name'])
        if name != bot['name']:
            naming(config, name, slot)
            former = [f for f in [bot['name'], *former] if f.casefold() != name.casefold()]
        tint = color(args.get('tint', bot['tint']))
        if tint != bot['tint'] and bot['hair'] == shades(bot['tint']):
            del bot['hair'], bot['eyes']
        bot.update(name=name, tint=tint, role=args.get('role', bot['role']), former=former[:EARLIER])
        if args.get('work'):
            bot['work'] = args['work']
        if not former:
            del bot['former']
    elif action == 'remove':
        if bots[slot].get('removed'):
            raise ValueError('This agent was already removed.')
        if sum(not b.get('removed') for b in bots) == 1:
            raise ValueError('Keep at least one agent. Add another one first.')
        bots[slot]['removed'] = True
    elif action == 'restore':
        bot = bots[slot]
        if not bot.pop('removed', False):
            raise ValueError('This agent is already in the squad.')
        name = args.get('name') or bot['name']
        naming(config, name, slot)
        former = [f for f in [bot['name'], *bot.pop('former', [])] if f.casefold() != name.casefold()]
        bot['name'] = name
        # Someone else may use an earlier name by now. The current name is enough to come back.
        used = {w.casefold() for i, b in enumerate(bots) if i != slot and not b.get('removed')
                for w in (b['name'], b['alias'], b['id'], *b.get('former', []))}
        former = [f for f in former if f.casefold() not in used][:EARLIER]
        if former:
            bot['former'] = former
        if bot['alias'].casefold() in used:
            bot['alias'] = bot['id']
    else:
        raise ValueError('Choose what to change.')
    return validate(config), slot


def bind(db, bots):
    """Preserve the meaning of numeric author slots used by posts, DMs and jobs."""
    db.execute("""create table if not exists asterhall_identities(
        slot integer primary key, bot text unique not null, provider text not null)""")
    stored = list(map(tuple, db.execute("select slot, bot, provider from asterhall_identities order by slot")))
    keys = [(i,b['id'],b['provider']) for i,b in enumerate(bots)]
    if stored != keys[:len(stored)]:
        raise ValueError('Keep each existing bot ID and provider in its original slot. Append new bots at the end.')
    db.executemany('insert or ignore into asterhall_identities values(?,?,?)',keys)
