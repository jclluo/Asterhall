"""Manage Asterhall’s local service and independent app window. Windows, Python 3.10+."""
from contextlib import contextmanager
from pathlib import Path
import json
import msvcrt
import shutil
import os
import subprocess
import sys
import threading
import time
import uuid
import desktop

ROOT = Path(__file__).resolve().parent
PORT = 41882
if (ROOT / 'asterhall-port.txt').is_file():
    PORT = int((ROOT / 'asterhall-port.txt').read_text(encoding='ascii'))
URL = f'http://127.0.0.1:{PORT}/'
CONTROL = ROOT.parent / 'AsterhallData' / 'launcher'
STATE = CONTROL / 'status.json'
REQUEST = CONTROL / 'stop'
NODE_ROOT = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
NODE = NODE_ROOT / 'bin/node.exe'
if not NODE.is_file() and shutil.which('node.exe'):
    NODE = Path(shutil.which('node.exe'))
HIDDEN = subprocess.CREATE_NO_WINDOW

@contextmanager
def lock(name, timeout=0):
    # Windows releases the lock on process exit, even after a crash.
    with (CONTROL / name).open('a+b') as f:
        f.seek(0)
        until = time.monotonic() + timeout
        while True:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= until:
                    yield False
                    return
                time.sleep(.1)
        try:
            yield True
        finally:
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)

def running():
    with lock('service.lock') as acquired:
        return not acquired

def read_state():
    try:
        return json.loads(STATE.read_text(encoding='utf8'))
    except (OSError, ValueError):
        return {}

def write_atomic(path, value):
    tmp = path.with_suffix('.new')
    tmp.write_text(value,encoding='utf8')
    for attempt in range(10):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt == 9:raise
            time.sleep(.03)

def serve(instance):
    try:
        import collab, asterhall, tray
    except (ValueError, OSError) as exc:
        write_atomic(STATE,json.dumps(dict(instance=instance,pid=os.getpid(),status='failed',
                                         detail='Check AsterhallData/roster.json. '+str(exc))))
        return 1
    stop = threading.Event()
    class Managed(asterhall.Workspace):
        # Existing jobs must still receive approval decisions while draining.
        def do_POST(self):
            if self.path in ('/api/new','/api/send','/api/resolve','/api/settings','/api/project','/api/move','/api/peer-decision','/api/retry-plan','/api/squad'):
                with collab.LOCK:
                    if stop.is_set():
                        return self.reply(503,error='Asterhall is shutting down. Your draft stays here.')
                    return super().do_POST()
            if self.path=='/api/peer' and stop.is_set():
                return self.reply(503,error='Asterhall is shutting down.')
            return super().do_POST()

    def report(status,detail=''):
        write_atomic(STATE,json.dumps(dict(instance=instance,pid=os.getpid(),status=status,detail=detail)))

    def stopping():
        try:return REQUEST.read_text(encoding='ascii') == instance
        except OSError:return False

    def open_window():
        with lock('control.lock',3) as owned:
            if owned and read_state().get('status') in ('ready','draining'):
                desktop.show(PORT)

    def request_end():
        # Let the supervisor drain work and respect window close prompts.
        with lock('control.lock',3) as owned:
            if owned and read_state().get('status') == 'ready':
                write_atomic(REQUEST,instance)

    with lock('service.lock',3) as owned:
        if not owned:return 1
        report('starting')
        try:
            try:server=asterhall.Server((asterhall.HOST,PORT),Managed)
            except OSError:raise RuntimeError(f'Port {PORT} is already in use. The existing listener was left alone.')
            with server:
                collab.start()
                collab.alerts.start(collab.DATA,PORT)
                threading.Thread(target=asterhall.release_idle_model,daemon=True).start()
                threading.Thread(target=server.serve_forever,args=(.2,),daemon=True).start()
                tray_icon = tray.Tray(PORT, collab.alerts.inbox,
                                      lambda: (len(collab.RUNNING), stop.is_set()),
                                      open_window, request_end).start()
                try:
                    report('ready')
                    while True:
                        while not stopping():
                            time.sleep(.25)
                        with collab.LOCK:
                            stop.set()
                            collab.persist.drain()
                            if collab.RUNNING or collab.persist.ACTIVE:
                                report('draining')
                        while collab.RUNNING or collab.persist.ACTIVE:
                            time.sleep(.3)
                        report('stopping')
                        if desktop.close(PORT):
                            break
                        # A beforeunload dialog can veto the close. Keep the service usable.
                        write_atomic(REQUEST, '')
                        with collab.LOCK:
                            stop.clear()
                            collab.persist.drain(False)
                            report('ready', 'Finish dictation or save pending files, then run End Asterhall again.')
                finally:
                    tray_icon.close()
                    server.shutdown()
            report('stopped')
            return 0
        except Exception as error:
            report('failed',str(error) if isinstance(error,(RuntimeError,ValueError)) else type(error).__name__)
            return 1

def launch():
    if running():
        status=read_state().get('status')
        if status=='ready':
            print('Asterhall is already running at '+URL)
            return 0
        if status in ('draining','stopping'):
            print('Asterhall is finishing its last runs. Start again after shutdown.')
            return 1
        instance=read_state().get('instance')
        child=None
    else:
        instance=uuid.uuid4().hex
        child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'serve',instance],
            cwd=ROOT,creationflags=HIDDEN,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    deadline=time.monotonic()+65
    while time.monotonic()<deadline:
        state=read_state()
        if state.get('instance')==instance:
            if state.get('status')=='ready':
                print('Asterhall service is ready at '+URL)
                return 0
            if state.get('status')=='failed':
                print('Asterhall failed to start. '+state.get('detail',''))
                return 1
        if child and child.poll() is not None:break
        time.sleep(.2)
    print('Asterhall did not report ready. '+read_state().get('detail',''))
    return 1

def end():
    if not running():
        print('Asterhall is already stopped.')
        return 0
    state=read_state()
    if not state.get('instance'):
        print('No managed Asterhall instance was identified.')
        return 1
    write_atomic(REQUEST,state['instance'])
    deadline=time.monotonic()+25
    while time.monotonic()<deadline:
        if not running():
            print('Asterhall stopped.')
            return 0
        result=read_state()
        if result.get('status')=='ready' and result.get('detail') and not REQUEST.read_text(encoding='ascii'):
            print(result['detail'])
            return 1
        if result.get('status')=='draining':
            print('Asterhall will shut down when its current agent work finishes.')
            return 0
        time.sleep(.2)
    print('Asterhall is still shutting down.')
    return 1

def main():
    if not CONTROL.parent.is_dir():
        print('Install Asterhall first. See Quick start in README.md, then use the launchers in the installed folder.')
        return 1
    CONTROL.mkdir(exist_ok=True)
    action=sys.argv[1] if len(sys.argv)>1 else 'status'
    if action=='serve':return serve(sys.argv[2])
    with lock('control.lock',75) as owned:
        if not owned:
            print('Another Asterhall control is busy.')
            return 1
        if action=='end':return end()
        if action in ('start','open'):
            result=launch()
            if result:
                return result
            try:
                desktop.show(PORT)
                print('Asterhall window ready.')
                return 0
            except (OSError, RuntimeError) as exc:
                print(str(exc))
                print('The local service is still available at '+URL)
                return 1
        print(read_state().get('status','starting') if running() else 'stopped')
        return 0

if __name__=='__main__':
    sys.exit(main())
