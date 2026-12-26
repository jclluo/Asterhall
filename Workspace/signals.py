"""Team lines: one small, provider-neutral syntax agents use to talk to each other and to the archive.

    ::ask @Tester | Does 0.4 s still allow boarding?
    ::handoff | Clock done. Next: labels. Watch the rounding rule.

A line counts only outside code fences. Everything here is agent-authored data, never authority.
"""
import re
from profiles import ACTIVE, BOTS

VERBS = ('ask', 'block', 'answer', 'tell', 'decide', 'fact', 'task', 'done', 'handoff', 'theme')
LINE = re.compile(r'^\s*(?:[-*]\s+)?`?::(' + '|'.join(VERBS) + r')\b([^|\n]*)\|\s*(.+?)\s*`?\s*$', re.I)
REF = re.compile(r'#?\b([QTDF])(\d{1,6})\b', re.I)
LIMIT = 16
SIZE = 900
HANDOFF = 2400
OWNER = -1
EVERYONE = 'all'


def words():
    """Every way to name an agent, longest first so 'Ann Lee' wins over 'Ann'. Earlier names still reach the same agent."""
    names = [(word.casefold(), i) for i, b in enumerate(BOTS) for word in (b['name'], b['alias'], b['id'], *b.get('former', []))]
    return sorted(names, key=lambda item: (-len(item[0]), item[1] not in ACTIVE))


def recipient(raw):
    """Return a slot, OWNER, EVERYONE or None for the text between the verb and the bar."""
    raw = REF.sub('', raw).strip().lstrip('@＠').strip().casefold()
    if not raw:
        return None
    if raw in ('all', 'team', 'everyone'):
        return EVERYONE
    for word, slot in words():
        if raw == word or raw.startswith(word) and not raw[len(word):len(word) + 1].isalnum():
            return slot
    return None


def parse(line):
    match = LINE.match(line)
    if not match:
        return None
    verb, target, text = match[1].lower(), match[2], match[3].strip()
    ref = REF.search(target)
    limit = HANDOFF if verb in ('handoff', 'theme') else SIZE
    if len(text) > limit:
        text = text[:limit - 1].rstrip() + '…'
    return dict(verb=verb, to=recipient(target), text=text,
                ref=(ref[1].upper(), int(ref[2])) if ref else None)


def extract(text, verbs=None, read=None):
    """Split a reply into what people read and the lines Asterhall files, optionally only some kinds of line."""
    read = read or parse
    kept, found, fence = [], [], None
    for line in text.splitlines():
        mark = re.match(r'^\s*(`{3,}|~{3,})', line)
        if mark:
            if fence is None:
                fence = mark[1][0]
            elif mark[1][0] == fence:
                fence = None
        item = read(line) if fence is None and not mark else None
        if item is None or verbs and item['verb'] not in verbs:
            # Blank lines collapse in prose. Code keeps every line it came with.
            if line or fence is not None or not kept or kept[-1]:
                kept.append(line)
        elif len(found) < LIMIT:
            found.append(item)
    return '\n'.join(kept).strip(), found


def guide(names, work):
    """The instructions agents get. Short on purpose: it is part of every fresh packet."""
    listed = ', '.join(names) or 'nobody else in this project'
    lines = ['Team lines. When useful, end your reply with any of these, one per line, outside code fences. '
             'Asterhall files them for the team and shows them as cards.',
             '::ask @Name | a question you need answered (leave out @Name to ask the user)',
             '::answer #Q3 | your answer to a question addressed to you',
             '::tell @Name | something they should know, no reply needed',
             '::decide | a choice the project should follow (the user confirms it)',
             '::fact | a verified project fact worth keeping',
             '::task @Name | one concrete next step',
             '::done #T4 | what was finished and how you checked it',
             '::handoff | done so far; next step; what to watch',
             'Teammates here: ' + listed + '. Use exact names.']
    lines.append('Close with ::handoff ' + ('every time, so a later session can pick up from it.' if work else
                 'whenever work continues past this reply. A later session may only see that line.'))
    return '\n'.join(lines)
