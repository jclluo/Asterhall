"""Validate an agent-authored, data-only Asterhall team definition."""
import json
from pathlib import Path
import re

PROVIDERS = ('codex', 'antigravity', 'claude', 'deepseek')
SPRITES = ('bot',)
FIELDS = {'id', 'name', 'alias', 'role', 'provider', 'sprite', 'tint', 'hair',
          'eyes', 'look', 'trait', 'work', 'idle'}


def label(value, field, limit=32):
    if (not isinstance(value, str) or not 0 < len(value) <= limit or value != value.strip()
            or not value.isprintable() or any(c in value for c in '<>&"@＠')):
        raise ValueError(f'Use plain text for {field}, up to {limit} characters.')
    return value


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError('Colors must be #RRGGBB.')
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
    bots, reserved = [], set()
    for i, row in enumerate(members):
        if not isinstance(row, dict) or set(row) - FIELDS:
            raise ValueError(f'Unknown field or invalid bot at position {i+1}.')
        key = row.get('id')
        if not isinstance(key, str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,31}', key):
            raise ValueError('Specify a short lowercase bot ID beginning with a letter.')
        row = {'sprite': 'bot', **row}
        if row.get('provider') not in PROVIDERS or row.get('sprite') not in SPRITES:
            raise ValueError(f'Choose a supported provider and sprite for {key}.')
        name = label(row.get('name'), 'name', 24)
        alias = label(row.get('alias', key), 'alias')
        mentions = {x.casefold() for x in (name, alias, key)}
        if mentions & reserved:
            raise ValueError(f'Duplicate bot ID, name or mention for {key}.')
        reserved.update(mentions)
        role = label(row.get('role'), 'role', 80)
        tint = color(row.get('tint'))
        hair = palette(row.get('hair', shades(tint)), 5)
        eyes = palette(row.get('eyes', [hair[1]]*2), 2)
        bot = dict(row, alias=alias, hair=hair, eyes=eyes)
        for field in ('work','idle','look','trait'):
            if field in row:
                label(row[field], field, 240)
        bot.setdefault('work', 'Follow the current assignment.')
        bots.append(bot)
    return dict(owner=label(config.get('owner','You'), 'owner'), bots=bots)


def read(path):
    return validate(json.loads(Path(path).read_text(encoding='utf-8-sig')))


def write(path, config):
    data = json.dumps(validate(config), ensure_ascii=False, indent=2)
    with Path(path).open('x', encoding='utf8') as file:
        file.write(data + '\n')


def bind(db, bots):
    """Preserve the meaning of numeric author slots used by posts, DMs and jobs."""
    db.execute("""create table if not exists asterhall_identities(
        slot integer primary key, bot text unique not null, provider text not null)""")
    stored = list(map(tuple, db.execute("select slot, bot, provider from asterhall_identities order by slot")))
    keys = [(i,b['id'],b['provider']) for i,b in enumerate(bots)]
    if stored != keys[:len(stored)]:
        raise ValueError('Keep each existing bot ID and provider in its original slot. Append new bots at the end.')
    db.executemany('insert or ignore into asterhall_identities values(?,?,?)',keys)
