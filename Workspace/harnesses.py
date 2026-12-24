"""The harnesses agents can run on: four built-in adapters, a catalogue that speaks the Agent Client Protocol, and your own."""
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time
import uuid
import zlib

HERE = Path(__file__).resolve().parent
FILE = HERE.parent / 'AsterhallData' / 'harnesses.json'
NATIVE = (('codex', 'Codex'), ('antigravity', 'Antigravity'), ('claude', 'Claude Code'), ('deepseek', 'DeepSeek Harness'))
CATALOGUE = json.loads((HERE / 'harnesses.json').read_text('utf8'))
ID = re.compile(r'[a-z][a-z0-9-]{0,31}')
MOST = 20           # Harnesses of your own.
LEVELS = ['none', 'off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'ultra']
_LOCK = threading.RLock()

# Positions never move while Asterhall runs, so other modules can hold on to them.
KEYS = []
SPECS = {}
_seen = {}          # What the last connection check learned about each harness.


def _register(key, name, **fields):
    if key not in KEYS:
        KEYS.append(key)
    SPECS[key] = dict(id=key, name=name, **fields)


for _key, _name in NATIVE:
    _register(_key, _name, native=True)
for _row in CATALOGUE:
    _register(_row['id'], _row['name'], **{k: v for k, v in _row.items() if k not in ('id', 'name')})
BUILT_IN = frozenset(KEYS)


def is_id(key):
    return isinstance(key, str) and bool(ID.fullmatch(key))


def known(key):
    return key in SPECS and not SPECS[key].get('missing')


def index(key):
    """The position of a harness. A definition that got lost keeps its agents readable, but unavailable."""
    with _LOCK:
        if key not in KEYS:
            _register(key, key, missing=True, own=True)
        return KEYS.index(key)


def spec(i):
    return SPECS[KEYS[i]]


def name(i):
    return spec(i)['name']


def is_native(i):
    return i < len(NATIVE)


def mark(i):
    """A number for the database. It stays the same when the catalogue grows."""
    return i if is_native(i) else 1000 + zlib.crc32(KEYS[i].encode())


def words(line):
    """Split a typed command. Double quotes keep spaces together and backslashes stay as they are."""
    if not isinstance(line, str) or not 0 < len(line.strip()) <= 400 or not line.isprintable() or line.count('"') % 2:
        raise ValueError('Enter the command that starts this harness.')
    if re.search(r'[&|<>^%!;`]', line):
        raise ValueError('Enter one program and its arguments, without shell operators.')
    parts = [p.replace('"', '') for p in re.findall(r'(?:[^\s"]|"[^"]*")+', line)]
    if not parts[0]:
        raise ValueError('Enter the command that starts this harness.')
    return parts


def text(command):
    return ' '.join(f'"{p}"' if ' ' in p or not p else p for p in command)


def title(value):
    if (not isinstance(value, str) or not 0 < len(value) <= 40 or value != value.strip()
            or not value.isprintable() or any(c in value for c in '<>&"@')):
        raise ValueError('Enter a harness name up to 40 characters.')
    return value


def describe(name, line, key=None):
    """Check a harness of your own and give it a permanent ID."""
    name, command = title(name), words(line)
    with _LOCK:
        if key is not None and (key in BUILT_IN or key not in SPECS):
            raise ValueError('Choose a harness you added.')
        if any(s['name'].casefold() == name.casefold() and k != key and not s.get('hidden') for k, s in SPECS.items()):
            raise ValueError(f'“{name}” is already in the list.')
        if key is None:
            if sum(bool(s.get('own')) for s in SPECS.values()) >= MOST:
                raise ValueError('Remove a harness you no longer use first.')
            base = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:24].strip('-')
            if not re.match('[a-z]', base):
                base = 'harness'
            key = next(k for k in (base, *(f'{base}-{n}' for n in range(2, 99))) if k not in KEYS)
        return dict(id=key, name=name, command=command)


def adopt(entry):
    _register(entry['id'], entry['name'], command=entry['command'], own=True, **({'hidden': True} if entry.get('hidden') else {}))


def own():
    return [dict(id=k, name=s['name'], command=s['command'], **({'hidden': True} if s.get('hidden') else {}))
            for k, s in SPECS.items() if s.get('own') and not s.get('missing')]


def sound(row):
    """Whether the results of an earlier check still have their shape. Otherwise the next check fills them in again."""
    texts = lambda value: isinstance(value, list) and all(isinstance(v, str) for v in value)
    if not isinstance(row, dict) or not texts(row.get('efforts') or []):
        return False
    models, limits = row.get('models') or [], row.get('limits') or {}
    return (isinstance(models, list) and all(isinstance(m, dict) and isinstance(m.get('id'), str) and isinstance(m.get('name'), str) for m in models)
            and isinstance(limits, dict) and all(texts(v) for v in limits.values()))


def read(path):
    """Load saved harnesses and what earlier checks learned. A damaged entry is skipped, the others still work."""
    try:
        data = json.loads(Path(path).read_text('utf8'))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    mine, learned = data.get('own'), data.get('seen')
    with _LOCK:
        for row in mine if isinstance(mine, list) else []:
            try:
                if row['id'] in BUILT_IN or not is_id(row['id']):
                    continue
                command = [str(part) for part in row['command']]
                if words(text(command)) == command:
                    adopt(dict(row, name=title(row['name']), command=command))
            except (KeyError, TypeError, ValueError):
                continue
        _seen.update({k: v for k, v in (learned if isinstance(learned, dict) else {}).items() if sound(v)})


def write(path=None):
    path = Path(path or FILE)
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex)
    try:
        tmp.write_text(json.dumps(dict(own=own(), seen=_seen), ensure_ascii=False, indent=1), encoding='utf8')
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def save(entry):
    with _LOCK:
        changed = SPECS.get(entry['id'], {}).get('command') != entry['command']
        adopt(entry)
        if changed:
            _seen.pop(entry['id'], None)
        write()


def drop(key, referenced):
    """Take a harness of your own off the list. Agents that left the squad still need its name."""
    with _LOCK:
        if key in BUILT_IN or key not in SPECS:
            raise ValueError('Choose a harness you added.')
        if referenced:
            SPECS[key]['hidden'] = True
        else:
            SPECS[key] = dict(id=key, name=key, own=True, missing=True)
            _seen.pop(key, None)
        write()


def note(key, result):
    """Keep what a connection check found, and what earlier ones learned about models that are still offered."""
    with _LOCK:
        result = dict(result, at=int(time.time() * 1000))
        if 'limits' in result and 'efforts' in result:
            here = {'', *(m['id'] for m in result.get('models') or [])}
            result['limits'] = {**{k: v for k, v in (_seen.get(key, {}).get('limits') or {}).items() if k in here}, **result['limits']}
            every = list(dict.fromkeys(e for row in result['limits'].values() for e in row))
            result['efforts'] = sorted(every, key=lambda e: LEVELS.index(e) if e in LEVELS else len(LEVELS))
        _seen[key] = result
        write()


def seen(i):
    return _seen.get(KEYS[i], {})


def stamp():
    return hashlib.sha256(json.dumps([own(), _seen], sort_keys=True).encode()).hexdigest()[:12]


read(FILE)
