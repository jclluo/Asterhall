"""Runtime view of the roster. Each slot chooses its own provider and visual style."""
import hashlib
import json
from pathlib import Path
import harnesses
import roster

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / 'AsterhallData'
CONFIG = DATA / 'roster.json'
EXAMPLE = ROOT.parent / 'examples' / 'team.json'
SCOPE = DATA / 'workspace-id'
STORAGE = SCOPE.read_text(encoding='ascii').strip() if SCOPE.exists() else '1'
if not STORAGE.isalnum() or not STORAGE.isascii():
    raise ValueError('Invalid Asterhall workspace ID.')
if STORAGE != '1' and not CONFIG.is_file():
    raise ValueError('Restore this installation’s AsterhallData/roster.json before starting.')

# Other modules hold on to these lists, so a changed roster updates them in place.
definition = roster.read(CONFIG if CONFIG.exists() else EXAMPLE)
OWNER = definition['owner']
BOTS, SLOTS, ACTIVE, NAMES, IDS, ROLES, PROVIDERS, ENGINES, PUBLIC = ([] for _ in range(9))
STAMP = ''         # Changes with the roster. The interface asks for a new copy when it does.


def provider(slot):
    return PROVIDERS[slot]


def per_bot(value):
    """One value per slot, from a function of its harness."""
    return [value(i) for i in PROVIDERS]


def portrait(bot_id):
    """Only advertise regular, local PNGs belonging to known agents."""
    if bot_id not in IDS:
        return None
    directory = DATA / 'portraits'
    file = directory / (bot_id + '.png')
    try:
        if directory.resolve() != directory or file.resolve() != file or not file.is_file():
            return None
        if file.stat().st_size > 2 * 1024 * 1024 or file.stat().st_nlink != 1:
            return None
        with file.open('rb') as stream:
            header = stream.read(24)
        if (len(header) == 24 and header[:8] == b'\x89PNG\r\n\x1a\n' and
                all(0 < int.from_bytes(header[i:i+4], 'big') <= 2048 for i in (16, 20))):
            return file
    except OSError:
        pass
    return None


def load(config):
    """Apply a validated roster to the running service."""
    global definition, STAMP
    definition, bots = config, config['bots']
    PROVIDERS[:] = [harnesses.index(b['provider']) for b in bots]
    ENGINES[:] = per_bot(harnesses.name)
    IDS[:] = [b['id'] for b in bots]
    ROLES[:] = [b['role'] for b in bots]
    BOTS[:] = bots
    PUBLIC[:] = [dict(b, portrait=bool(portrait(b['id'])), h=b['hair'], spriteIndex=roster.SPRITES.index(b['sprite']),
                      engine=ENGINES[i]) for i, b in enumerate(bots)]
    SLOTS[:] = range(len(bots))
    ACTIVE[:] = [i for i, b in enumerate(bots) if not b.get('removed')]
    NAMES[:] = [b['name'] for b in bots]
    STAMP = hashlib.sha256((json.dumps(PUBLIC, sort_keys=True) + harnesses.stamp()).encode()).hexdigest()[:12]


def called(slot):
    """A name for text that outlives the squad. Removed bots stay recognisable."""
    return NAMES[slot] + ('' if slot in ACTIVE else ' (removed)')


def renames():
    """One line that ties earlier names to the same teammates, for sessions and archives that still use them."""
    pairs = [f"{' and '.join(BOTS[i]['former'][:3])} {'is' if len(BOTS[i]['former'][:3]) == 1 else 'are'} now {NAMES[i]}"
             for i in ACTIVE if BOTS[i].get('former')]
    return ('Some names changed, the teammates did not: ' + '; '.join(pairs) + '. Older messages, files and your own '
            'memory may use the earlier names. Use the current ones.') if pairs else ''


load(definition)


def initialize(db):
    roster.bind(db, BOTS)
