"""Workspace themes. A theme is six colours plus a few optional choices; the interface derives the rest.

Colours that would make text hard to read are moved just far enough to pass, so any idea is usable.
"""
import html
import json
import math
import os
from pathlib import Path
import re
import threading
import time
import uuid

import language
import profiles

BUILT_IN = json.loads((Path(__file__).resolve().parent / 'themes.json').read_text('utf8'))
STORE = profiles.DATA / 'themes.json'
COLORS = ('ground', 'panel', 'text', 'accent', 'good', 'alert')
WEATHER = ('none', 'petals', 'leaves', 'snow', 'rain', 'fireflies', 'motes')
LETTERING = ('classic', 'modern', 'literary', 'engraved', 'technical')
CORNERS = ('soft', 'crisp', 'round')
SKIES = ('day', 'dusk', 'night')
LIMIT = 40
LOCK = threading.RLock()
_seen = (None, None)


# --- Colour
def _rgb(value):
    return [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def _linear(v):
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def luminance(value):
    return sum(w * _linear(v) for w, v in zip((.2126, .7152, .0722), _rgb(value)))


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


def oklab(value):
    r, g, b = map(_linear, _rgb(value))
    l, m, s = (x ** (1 / 3) for x in (.4122214708 * r + .5363325363 * g + .0514459929 * b,
                                     .2119034982 * r + .6806995451 * g + .1073969566 * b,
                                     .0883024619 * r + .2817188376 * g + .6299787005 * b))
    return (.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s,
            .0259040371 * l + .7827717662 * m - .808675766 * s)


def from_oklab(light, a, b):
    """Nearest hex colour. Chroma shrinks until the colour exists on screen."""
    light = min(1, max(0, light))
    for step in range(41):
        k = 1 - step / 40
        l, m, s = ((light + x * a * k + y * b * k) ** 3 for x, y in ((.3963377774, .2158037573), (-.1055613458, -.0638541728), (-.0894841775, -1.291485548)))
        rgb = (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
               -.0041960863 * l - .7034186147 * m + 1.707614701 * s)
        if all(-.0005 <= v <= 1.0005 for v in rgb):
            break
    return '#' + ''.join('%02x' % round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055))
                         for v in (min(1, max(0, v)) for v in rgb))


def mix(a, b, share):
    return from_oklab(*(x * share + y * (1 - share) for x, y in zip(oklab(a), oklab(b))))


def reach(value, grounds, ratio, light):
    """Lighten or darken a colour, keeping its hue, until it reads on every background."""
    level, a, b = oklab(value)
    while min(contrast(value, g) for g in grounds) < ratio and (level > 0 if light else level < 1):
        level = min(1, max(0, level + (-.01 if light else .01)))
        value = from_oklab(level, a, b)
    return value


# --- Themes
def _plain(value, field, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable() or any(c in value for c in '<>&"'):
        raise ValueError(f'Use plain text for the theme {field}, up to {limit} characters.')
    return value.strip()


def _hex(value, field):
    if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{3}', value):
        value = '#' + ''.join(c * 2 for c in value[1:])
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError(f'Theme color {field} must be #RRGGBB.')
    return value.lower()


def _choice(raw, field, values):
    value = raw.get(field, values[0])
    if value not in values:
        raise ValueError(f"Theme {field} can be {', '.join(values)}.")
    return value


def slug(name):
    base = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:40].strip('-')
    # Names without Latin letters still need a stable ID, so the same name edits the same theme.
    return base or 'theme-' + uuid.uuid5(uuid.NAMESPACE_URL, name).hex[:10]


def check(raw):
    """Return a complete, readable theme and the colours that had to move."""
    if not isinstance(raw, dict):
        raise ValueError('Send one theme as a JSON object.')
    known = {'id', 'name', 'note', 'colors', 'palace', 'weather', 'lettering', 'corners'}
    if set(raw) - known:
        raise ValueError('Unknown theme field: ' + ', '.join(sorted(map(str, set(raw) - known)))[:60] + '.')
    colors, palace = raw.get('colors'), raw.get('palace') or {}
    if not isinstance(colors, dict) or set(colors) != set(COLORS):
        raise ValueError('Theme colors need exactly ' + ', '.join(COLORS) + '.')
    if not isinstance(palace, dict) or set(palace) - {'wall', 'trim', 'sky'}:
        raise ValueError('Theme palace can set wall, trim and sky.')
    name = _plain(raw.get('name'), 'name', 32)
    asked = {k: _hex(colors[k], k) for k in COLORS}
    c, light = dict(asked), luminance(asked['ground']) > .3
    # Backgrounds need to be clearly dark or clearly light, or no text colour works on them.
    for key in ('ground', 'panel'):
        level, a, b = oklab(c[key])
        bound = max(level, .88) if light else min(level, .33)
        if bound != level:
            c[key] = from_oklab(bound, a, b)
    if math.dist(oklab(c['ground']), oklab(c['panel'])) < .012:
        level, a, b = oklab(c['ground'])
        c['panel'] = from_oklab(level - .03 if level >= .96 else max(level + .04, .19), a, b)
    grounds = c['ground'], c['panel']
    c['text'] = reach(c['text'], grounds, 9, light)
    for key in ('accent', 'good', 'alert'):
        c[key] = reach(c[key], grounds, 4.6, light)
    theme = dict(id=slug(name), name=name, note=_plain(raw['note'], 'note', 120) if raw.get('note') else '',
                 scheme='light' if light else 'dark', colors=c,
                 ink=max(('#ffffff', mix(c['ground'] if not light else c['text'], '#000000', .8)), key=lambda x: contrast(x, c['accent'])),
                 weather=_choice(raw, 'weather', WEATHER), lettering=_choice(raw, 'lettering', LETTERING), corners=_choice(raw, 'corners', CORNERS))
    # Without its own palette the palace borrows from the interface colours.
    level, a, b = oklab(c['accent'] if light else c['panel'])
    chroma = math.hypot(a, b) or 1
    strength = min(.085, max(chroma, .05)) / chroma if chroma > .008 else 1
    wall = from_oklab(.43, a * strength, b * strength)
    sky = palace.get('sky') or {}
    if isinstance(sky, list):
        sky = dict(night=sky, dusk=sky)
    if not isinstance(sky, dict) or set(sky) - set(SKIES) or any(not isinstance(v, list) or len(v) != 4 for v in sky.values()):
        raise ValueError('Theme sky needs four colors from zenith to horizon, for day, dusk or night.')
    theme['palace'] = dict(wall=_hex(palace.get('wall', wall), 'wall'),
                           trim=_hex(palace.get('trim', c['accent'] if not light else '#d9b679'), 'trim'),
                           sky={k: [_hex(x, 'sky') for x in v] for k, v in sky.items()})
    return theme, {k: dict(asked=asked[k], used=c[k]) for k in COLORS if asked[k] != c[k]}


SHIPPED = [dict(check({k: v for k, v in t.items() if k != 'id'})[0], id=t['id']) for t in BUILT_IN]


def _load():
    """Read the store again only when the file changed. Pages ask on every poll."""
    global _seen
    try:
        info = STORE.stat()
        mark = str(STORE), info.st_mtime_ns, info.st_size
    except OSError:
        mark = None
    if mark is None or mark != _seen[0]:
        _seen = mark, _read()
    return dict(_seen[1], custom=list(_seen[1]['custom']))


def _read():
    try:
        data = json.loads(STORE.read_text('utf8'))
        custom = [check({k: v for k, v in t.items() if k not in ('scheme', 'ink', 'by')})[0] | dict(by=t.get('by')) for t in data.get('custom', [])]
        return dict(current=data.get('current'), before=data.get('before'), custom=custom, by=data.get('by'), at=data.get('at', 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return dict(current=None, before=None, custom=[], by=None, at=0)


def _save(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_name('themes.' + uuid.uuid4().hex)
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), 'utf8')
        os.replace(tmp, STORE)
    finally:
        tmp.unlink(missing_ok=True)


def _find(data, key):
    word = key.strip().casefold() if isinstance(key, str) else ''
    for theme in [*SHIPPED, *data['custom']]:
        if word and word in (theme['id'], theme['name'].casefold(), _local(theme['name']).casefold()):
            return theme
    return None


def _local(name):
    return language.chinese().get(name, name)


def current(data=None):
    data = data or _load()
    return _find(data, data['current']) or SHIPPED[0]


def view():
    """What an open page needs to notice and draw a change."""
    with LOCK:
        data = _load()
    return dict(theme=current(data), by=data['by'], at=data['at'])


def listing():
    with LOCK:
        data = _load()
    return dict(themes=[dict(t, shipped=True) for t in SHIPPED] + data['custom'], current=current(data)['id'],
                undo=bool(data['before']))


def change(args, by=-1):
    """Use, create, undo or delete a theme. `by` is the slot of the agent that asked, or -1 for the user."""
    action = args.get('do')
    with LOCK:
        data = _load()
        old, moved = current(data), {}
        if action == 'use':
            theme = _find(data, args.get('theme'))
            if not theme:
                raise ValueError('There is no theme with that name. List the themes first.')
        elif action == 'create':
            theme, moved = check(args.get('theme'))
            if any(t['id'] == theme['id'] for t in SHIPPED):
                raise ValueError(f"“{theme['name']}” is a built-in theme. Choose another name.")
            theme['by'] = by
            rest = [t for t in data['custom'] if t['id'] != theme['id']]
            if len(rest) >= LIMIT:
                raise ValueError(f'Asterhall keeps up to {LIMIT} custom themes. Delete one first.')
            data['custom'] = [*rest, theme]
        elif action == 'undo':
            if not data['before']:
                raise ValueError('There is no earlier theme to go back to.')
            theme = data['before']
            if not any(t['id'] == theme['id'] for t in SHIPPED):
                # Also brings back an earlier version of an edited theme.
                data['custom'] = [t for t in data['custom'] if t['id'] != theme['id']] + [theme]
        elif action == 'delete':
            theme = next((t for t in data['custom'] if t['id'] == args.get('theme')), None)
            if not theme:
                raise ValueError('Only custom themes can be deleted.')
            data['custom'].remove(theme)
            if data['before'] and data['before']['id'] == theme['id']:
                data['before'] = None
            theme = old if old['id'] != theme['id'] else SHIPPED[0]
            data.update(current=theme['id'], by=by, at=int(time.time() * 1000))
            _save(data)
            return dict(theme=theme, moved={})
        else:
            raise ValueError('Choose what to do with the theme.')
        if theme != old:
            data.update(before=old)
        data.update(current=theme['id'], by=by, at=int(time.time() * 1000))
        _save(data)
        return dict(theme=theme, moved=moved)


def line(text, by):
    """The ::theme team line: a name to switch to, or one JSON object to create."""
    text = text.strip().strip('`').strip()
    if text.startswith('{'):
        try:
            raw = json.loads(text)
        except ValueError:
            raise ValueError('The theme was not valid JSON on one line.')
        return change(dict(do='create', theme=raw), by)
    if text.casefold() in ('undo', 'back', '撤销', '恢复'):
        return change(dict(do='undo'), by)
    return change(dict(do='use', theme=text), by)


ABOUT = re.compile(r'\btheme|colou?r scheme|palette|\bskin\b|dark mode|light mode|主题|配色|皮肤|换个?颜色|色调|界面风格|深色|浅色', re.I)


def guide(text):
    """Instructions for agents, sent only when the message is about the look."""
    if not ABOUT.search(text or ''):
        return ''
    return ('Asterhall themes. If, and only if, the user asks to change how Asterhall itself looks, end your reply with one line:\n'
            '::theme | a theme name, or a JSON object on the same line, or undo\n'
            'Built-in: ' + ', '.join(t['name'] for t in SHIPPED) + '.\n'
            'JSON: {"name":"…","note":"…","colors":{"ground":"#RRGGBB","panel":"…","text":"…","accent":"…","good":"…","alert":"…"},'
            '"palace":{"wall":"…","trim":"…","sky":["zenith","…","…","horizon"]},"weather":"' + '|'.join(WEATHER) +
            '","lettering":"' + '|'.join(LETTERING) + '","corners":"' + '|'.join(CORNERS) + '"}\n'
            'ground is the page, panel sits slightly above it, accent marks buttons and headings, good and alert are status colors. '
            'A dark ground makes a dark theme, a light one a light theme. palace, weather, lettering and corners are optional. '
            'Asterhall applies the line at once and corrects colors that would be hard to read. No file edits are needed.')


def page(markup):
    """Put the theme on <html> before the page is sent, so no other colours flash first."""
    now = view()
    theme = now['theme']
    names = dict(ground='ground', panel='panel', text='fg', accent='accent', good='mint', alert='rose')
    style = ';'.join(f'--{names[k]}:{v}' for k, v in theme['colors'].items())
    style += f";--on-accent:{theme['ink']};--round:{dict(soft=1, crisp=.35, round=1.45)[theme['corners']]}"
    attributes = (f' data-scheme="{theme["scheme"]}" data-lettering="{theme["lettering"]}" style="{style}"'
                  f' data-look="{html.escape(json.dumps(now, ensure_ascii=False), quote=True)}"')
    markup = markup.replace(' data-look=""', attributes, 1)
    return markup.replace('name="theme-color" content="#181931"', f'name="theme-color" content="{theme["colors"]["ground"]}"', 1)
