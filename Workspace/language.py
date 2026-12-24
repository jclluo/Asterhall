"""Interface language. English text is the key; chinese.json holds the translation.

Only Asterhall's own words are translated. Messages, records, names and files stay as written,
and instructions sent to agents stay in English so every provider reads the same rules.
"""
import ctypes
from functools import lru_cache
import json
from pathlib import Path
import re
import threading

ROOT = Path(__file__).resolve().parent
CHOICES = ('auto', 'en', 'zh')
_lock = threading.Lock()
_file = None
_choice = 'auto'


def windows():
    """The display language of this Windows account."""
    try:
        return 'zh' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == 4 else 'en'
    except (AttributeError, OSError):
        return 'en'


def load(folder):
    global _file, _choice
    _file = Path(folder) / 'language.json'
    try:
        saved = json.loads(_file.read_text(encoding='utf8')).get('language')
    except (OSError, ValueError, AttributeError):
        saved = None
    _choice = saved if saved in CHOICES else 'auto'


def choose(value):
    global _choice
    if value not in CHOICES:
        raise ValueError('Choose a language.')
    with _lock:
        if _file:
            draft = _file.with_suffix('.tmp')
            draft.write_text(json.dumps({'language': value}), encoding='utf8')
            draft.replace(_file)
        _choice = value


def choice():
    return _choice


def current():
    return windows() if _choice == 'auto' else _choice


@lru_cache(maxsize=1)
def chinese():
    return json.loads((ROOT / 'chinese.json').read_text(encoding='utf8'))


def phrases():
    return chinese() if current() == 'zh' else {}


def say(text, *values):
    """Translate one known sentence, then fill in {0}, {1}…"""
    text = phrases().get(text, text)
    return re.sub(r'\{(\d+)\}', lambda m: str(values[int(m[1])]), text) if values else text


def script():
    data = json.dumps(phrases(), ensure_ascii=False, separators=(',', ':'))
    return ('const phrases=' + data + ';').encode('utf8')


def page(html):
    """Translate the static page before it is sent, so no English flashes first."""
    lang = current()
    html = html.replace('<html lang="en"', f'<html lang="{"zh-CN" if lang == "zh" else "en"}" data-language="{_choice}"', 1)
    words = phrases()
    if not words:
        return html
    head, mark, body = html.partition('<body>')

    def run(text):
        key = ' '.join(text.split())
        return text.replace(text.strip(), words[key]) if key in words else text

    def tag(match):
        return re.sub(r'(\b(?:title|aria-label|placeholder|alt)=")([^"]*)(")', lambda m: m[1] + run(m[2]) + m[3], match)
    parts = re.split(r'(<[^>]*>)', body)
    return head + mark + ''.join(tag(p) if p.startswith('<') else run(p) for p in parts)
