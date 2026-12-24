"""Host-owned notifications. Clients can read the inbox but never send arbitrary toasts."""
from collections import deque
from pathlib import Path
from xml.etree import ElementTree as ET
import base64
import json
import os
import queue
import subprocess
import threading
import time
import uuid
from array import array
from functools import lru_cache
import io
import math
import wave
import winsound
from language import say
import notice_link

# The script is constant. Titles, URLs and names are data, never shell input.
_SCRIPT = r"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]
[void][Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom.XmlDocument,ContentType=WindowsRuntime]
$xml=New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml($env:ASTERHALL_NOTICE_XML)
$toast=[Windows.UI.Notifications.ToastNotification]::new($xml)
$toast.Tag=$env:ASTERHALL_NOTICE_TAG
$toast.Group='asterhall'
$toast.ExpirationTime=[DateTimeOffset]::Now.AddHours(2)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Asterhall').Show($toast)
"""
_CODE = base64.b64encode(_SCRIPT.encode('utf-16-le')).decode('ascii')


def xml_for(event, port):
    target = notice_link.uri(port, event['id'])
    root = ET.Element('toast', activationType='protocol', launch=target)
    binding = ET.SubElement(ET.SubElement(root, 'visual'), 'binding', template='ToastGeneric')
    for key in ('title', 'body'):
        ET.SubElement(binding, 'text').text = ''.join(c for c in event[key] if c >= ' ')[:180]
    # The app plays a single chime independently of the Windows toast sound scheme.
    ET.SubElement(root, 'audio', silent='true')
    return ET.tostring(root, encoding='unicode')


@lru_cache(maxsize=2)
def chime(permission):
    rate = 24000
    notes = (784, 1046.5) if permission else (659.25, 987.77)
    samples = array('h')
    for i in range(int(rate * .65)):
        t = i / rate
        total = 0
        for k, pitch in enumerate(notes):
            dt = t - .135*k
            if dt >= 0:
                level = min(1,dt/.009)*math.exp(-6.8*dt)*min(1,(.65-t)/.08)
                total += level * (math.sin(math.tau*pitch*dt) + .12*math.sin(math.tau*2*pitch*dt))
        samples.append(round(15000*total))
    target = io.BytesIO()
    with wave.open(target,'wb') as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())
    return target.getvalue()


def play(permission):
    winsound.PlaySound(chime(permission), winsound.SND_MEMORY | winsound.SND_NODEFAULT)


def windows(event, port):
    binary = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    env = {k:os.environ[k] for k in ('SystemRoot', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE',
           'LOCALAPPDATA', 'APPDATA', 'ProgramFiles', 'PATH') if k in os.environ}
    env.update(ASTERHALL_NOTICE_XML=xml_for(event, port), ASTERHALL_NOTICE_TAG=event['id'])
    subprocess.run([str(binary), '-NoProfile', '-NonInteractive', '-EncodedCommand', _CODE],
                   cwd=binary.parent, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=12, check=True,
                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


class Inbox:
    def __init__(self, data, port):
        self.path = Path(data) / 'notifications.json'
        self.port = port
        self.events = deque(maxlen=25)
        self.lock = threading.Lock()
        self.outbox = queue.Queue()
        self.options = dict(desktop=True, sound=True, tray=True)
        self.tray_managed = self.tray_error = False
        self.failed = self.sound_failed = False
        self.routes = deque(maxlen=256)
        self.wake = threading.Condition(self.lock)
        self.activation = None
        self.last_tone = None
        try:
            saved = json.loads(self.path.read_text('utf8'))
            for key in self.options:
                if isinstance(saved, dict) and type(saved.get(key)) is bool:
                    self.options[key] = saved[key]
        except (OSError, ValueError):
            pass

    def state(self):
        with self.lock:
            return dict(**self.options, failed=self.failed, soundFailed=self.sound_failed,
                        trayManaged=self.tray_managed, trayFailed=self.tray_error, recent=list(self.events))

    def activate(self, ident):
        with self.wake:
            event = next((e for e in reversed(self.routes) if e['id'] == ident), None)
            if not event or time.time()*1000 - event['ts'] > 7200000:
                raise ValueError('This Asterhall notification has expired.')
            self.activation = (time.monotonic(), dict(id=uuid.uuid4().hex, thread=event['thread']))
            self.wake.notify_all()
            return dict(accepted=True)

    def window_event(self, after, timeout=15):
        def fresh():
            return (self.activation and self.activation[1]['id'] != after and
                    time.monotonic()-self.activation[0] < 60)
        with self.wake:
            if self.wake.wait_for(fresh, timeout):
                return self.activation[1].copy()
            return None

    def settings(self, args):
        if set(args) == {'activate'} and isinstance(args['activate'], str):
            return self.activate(args['activate'])
        if args == {'test': True} and args['test'] is True:
            if not self.state()['desktop']:
                raise ValueError('Turn on desktop notifications to test them.')
            ident=self.put('test', '', 'Asterhall notifications', 'Test alert from this PC.')
            return dict(self.state(), testId=ident)
        else:
            # A window opened before the tray option shipped sends only two fields.
            if set(args) not in ({'desktop','sound'}, set(self.options)) or any(type(v) is not bool for v in args.values()):
                raise ValueError('Choose valid notification preferences.')
            with self.lock:
                tmp = self.path.with_suffix('.new')
                try:
                    tmp.write_text(json.dumps({**self.options, **args}), encoding='utf8')
                    tmp.replace(self.path)
                except OSError:
                    raise ValueError('Could not save notification preferences.')
                self.options.update(args)
        return self.state()

    def put(self, kind, thread, title, body, *, attention=False):
        event = dict(id=uuid.uuid4().hex[:16], ts=int(time.time()*1000), kind=kind,
                     thread=thread, title=title, body=body)
        if attention:event['attention']=True
        with self.lock:
            if kind != 'test':
                self.events.appendleft(event)
            if self.options['desktop']:
                self.routes.append(event)
                self.outbox.put_nowait(event)
        return event['id']

    def deliver(self, event):
        options = self.state()
        if not options['desktop']:
            return
        try:
            windows(event, self.port)
            failed = False
        except Exception:
            failed = True
        sound_failed = False
        if options['sound']:
            # Coalesce bursts of permission events, never mute a completion or test.
            now = time.monotonic()
            if event['kind']!='permission' or self.last_tone is None or now-self.last_tone > 2:
                try:
                    play(event['kind']=='permission')
                    self.last_tone = now
                except Exception:
                    sound_failed = True
        with self.lock:
            self.failed = failed
            self.sound_failed = sound_failed

    def run(self):
        while True:
            self.deliver(self.outbox.get())


inbox = None


def start(data, port):
    global inbox
    inbox = Inbox(data, port)
    threading.Thread(target=inbox.run, name='Asterhall alerts', daemon=True).start()


def permission(thread, name, peer=False):
    if inbox:
        action = say('Review the peer request in Asterhall.' if peer else 'Review the tool request in Asterhall.')
        inbox.put('permission', thread, say('{0} needs permission', name), action)


def finished(db, job, names):
    """Called once under the scheduler lock after the last job and any follow-up rounds."""
    if not inbox:
        return
    rows = list(db.execute("""select agent,stage from jobs where rowid in
        (select max(rowid) from jobs where post=? group by agent)""", (job.request,)))
    if not rows or any(stage == 'running' for _,stage in rows):
        return
    count = len(rows)
    completed = sum(stage == 'complete' for _, stage in rows)
    subject = names[rows[0][0]] if count == 1 else say('{0} agents', count)
    task = say('Peer review' if job.is_review else 'Plan' if job.mode == 'plan' else 'Work')
    if completed != count:
        title = say('{0} stopped' if all(s == 'stopped' for _,s in rows) else '{0} needs attention', task)
        if any(stage == 'needs_attention' for _,stage in rows):
            body = say('{0} · Check the reply for unfinished work or blocked actions.', subject)
            if job.integration is not None:
                applied, held = job.integration
                body += ' ' + say('{0} files applied · {1} held for review.', applied, held)
        else:
            body = say('{0} of {1} finished. Open Asterhall for details.', completed, count)
    elif job.integration is not None:
        applied, held = job.integration
        title = say('Work ready for review' if held else 'Work finished')
        body = say('{0} · {1} files applied · {2} held for review', subject, applied, held)
    else:
        title = say('{0} finished', task)
        body = say('{0} finished. Open Asterhall for the result.', subject)
    inbox.put('complete', job.thread, title, body, attention=completed!=count)
