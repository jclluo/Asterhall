"""Per-user Windows toast links. Only an alert ID from this running Asterhall can activate it."""
import http.client
import json
import re
from pathlib import Path
import sys
import winreg

import desktop
import headless


def scheme(port):
    return 'asterhall-' + desktop.installation(port)


def uri(port, ident):
    if not isinstance(ident, str) or not re.fullmatch('[0-9a-f]{16}', ident):
        raise ValueError('Invalid Asterhall notification ID.')
    return scheme(port) + '://notice/' + ident


def parse(port, link):
    prefix = scheme(port) + '://notice/'
    if not isinstance(link, str) or not link.startswith(prefix):
        return None
    code = link[len(prefix):]
    return code if re.fullmatch('[0-9a-f]{16}', code) else None


def registration(port):
    executable = Path(sys.executable).with_name('pythonw.exe')
    script = Path(__file__).resolve()
    if not executable.is_file() or '%' in str(executable) + str(script):
        raise RuntimeError('Asterhall requires a local pythonw.exe and a valid launcher path.')
    path = 'Software\\Classes\\' + scheme(port)
    command = f'"{executable}" -B "{script}" --open "%1"'
    return path, command


def install(port):
    """Explicit setup only. Do not change defaults for HTTP or existing schemes."""
    path, command = registration(port)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            try:
                if (winreg.QueryValueEx(key, 'URL Protocol')[0] == '' and
                        winreg.QueryValue(key, r'shell\open\command') == command):
                    return
            except FileNotFoundError:
                pass
            raise RuntimeError('Another handler already owns this Asterhall link.')
    except FileNotFoundError:
        pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, 'URL:Asterhall notifications')
        winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
        with winreg.CreateKey(key, r'shell\open\command') as action:
            winreg.SetValueEx(action, '', 0, winreg.REG_SZ, command)


def activate(link):
    port = headless.PORT
    ident = parse(port, link)
    if not ident or not headless.CONTROL.is_dir():
        return False
    with headless.lock('control.lock', 12) as owned:
        if not owned or not headless.running() or headless.read_state().get('status') not in ('ready', 'draining'):
            return False
        # Only the local server knows which thread this ID corresponds to.
        client = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            client.request('POST', '/api/alerts', body=json.dumps(dict(activate=ident)),
                headers={'Origin':f'http://127.0.0.1:{port}', 'X-Asterhall-Client':'workspace',
                         'Content-Type':'application/json'})
            res = client.getresponse()
            if res.status != 200 or json.loads(res.read(512)) != {'accepted':True}:
                return False
        finally:
            client.close()
        desktop.show(port)
        return True


if __name__ == '__main__':
    if sys.argv[1:] == ['--install']:
        install(headless.PORT)
    elif len(sys.argv) == 3 and sys.argv[1] == '--open':
        sys.exit(0 if activate(sys.argv[2]) else 1)
    else:
        sys.exit(2)
