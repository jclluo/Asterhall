"""Runtime view of the roster. Each slot chooses its own provider and visual style."""
from pathlib import Path
import discovery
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

definition = roster.read(CONFIG if CONFIG.exists() else EXAMPLE)
OWNER = definition['owner']
BOTS = definition['bots']
SLOTS = range(len(BOTS))
NAMES = [b['name'] for b in BOTS]
IDS = [b['id'] for b in BOTS]
PROVIDERS = [roster.PROVIDERS.index(b['provider']) for b in BOTS]


def provider(slot):
    return PROVIDERS[slot]


def per_bot(values):
    return [values[i] for i in PROVIDERS]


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


ENGINES = per_bot(discovery.ENGINES)
PUBLIC = [dict(b, portrait=bool(portrait(b['id'])), h=b['hair'], spriteIndex=roster.SPRITES.index(b['sprite']), engine=ENGINES[i])
          for i,b in enumerate(BOTS)]


def initialize(db):
    roster.bind(db, BOTS)
