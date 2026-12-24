"""A dedicated Chromium app window, scoped to this Asterhall installation on Windows."""
from ctypes import WINFUNCTYPE, WinDLL, byref, create_unicode_buffer, wintypes as wt
import hashlib
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parent
USER = WinDLL('user32', use_last_error=True)
CALLBACK = WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def _api(name, result, *args):
    function = getattr(USER, name)
    function.argtypes = args
    function.restype = result
    return function


_enum = _api('EnumWindows', wt.BOOL, CALLBACK, wt.LPARAM)
_pid = _api('GetWindowThreadProcessId', wt.DWORD, wt.HWND, wt.LPDWORD)
_visible = _api('IsWindowVisible', wt.BOOL, wt.HWND)
_minimized = _api('IsIconic', wt.BOOL, wt.HWND)
_title = _api('GetWindowTextW', wt.INT, wt.HWND, wt.LPWSTR, wt.INT)
_class = _api('GetClassNameW', wt.INT, wt.HWND, wt.LPWSTR, wt.INT)
_get = _api('GetPropW', wt.HANDLE, wt.HWND, wt.LPCWSTR)
_set = _api('SetPropW', wt.BOOL, wt.HWND, wt.LPCWSTR, wt.HANDLE)
_restore = _api('ShowWindow', wt.BOOL, wt.HWND, wt.INT)
_foreground = _api('SetForegroundWindow', wt.BOOL, wt.HWND)
_post = _api('PostMessageW', wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


def browsers():
    folders = [os.environ.get(name) for name in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')]
    for vendor, program in [('Chrome', 'Google/Chrome/Application/chrome.exe'),
                            ('Edge', 'Microsoft/Edge/Application/msedge.exe')]:
        for folder in folders:
            if folder and (Path(folder) / program).is_file():
                yield vendor, Path(folder) / program
                break


def installation(port):
    # Use a local, per-user profile even when the workspace lives on a shared drive.
    key = os.path.normcase(str(ROOT)) + ':' + str(port)
    return hashlib.sha256(key.encode('utf-8')).hexdigest()[:24]


def profile(port, vendor):
    return Path(os.environ['LOCALAPPDATA']) / 'Asterhall' / 'Windows' / installation(port) / vendor


def _first(match):
    found = []

    @CALLBACK
    def visit(handle, _):
        if match(handle):
            found.append(handle)
            return False
        return True

    _enum(visit, 0)
    return found[0] if found else None


def window(port):
    # A window property disappears when Windows destroys the window. It cannot
    # refer to a recycled process ID, another Chrome profile or a regular tab.
    tag = 'Asterhall.Window.' + installation(port)
    return _first(lambda hwnd: _get(hwnd, tag) == 1)


def _belongs(hwnd, pid):
    owner = wt.DWORD()
    _pid(hwnd, byref(owner))
    if owner.value != pid or not _visible(hwnd):
        return False
    buf = create_unicode_buffer(256)
    _class(hwnd, buf, len(buf))
    if buf.value != 'Chrome_WidgetWin_1':
        return False
    _title(hwnd, buf, len(buf))
    return buf.value.startswith('Asterhall · ')


def focus(hwnd):
    if _minimized(hwnd):
        _restore(hwnd, 9)  # SW_RESTORE
    _foreground(hwnd)


def show(port):
    previous = window(port)
    if previous:
        focus(previous)
        return previous
    vendor, executable = next(browsers(), (None, None))
    if not executable:
        raise RuntimeError('Install Chrome or Edge to open the Asterhall window.')
    directory = profile(port, vendor)
    directory.mkdir(parents=True, exist_ok=True)
    url = f'http://127.0.0.1:{port}/?asterhallWindow=1#projects'
    proc = subprocess.Popen([str(executable), '--user-data-dir=' + str(directory),
        '--app=' + url, '--no-first-run', '--no-default-browser-check',
        '--disable-background-mode', '--disable-background-networking'],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline and proc.poll() is None:
        hwnd = _first(lambda h: _belongs(h, proc.pid))
        if hwnd:
            if not _set(hwnd, 'Asterhall.Window.' + installation(port), 1):
                raise RuntimeError('Asterhall opened but Windows could not identify its window.')
            focus(hwnd)
            return hwnd
        time.sleep(.1)
    raise RuntimeError(f'Could not confirm the Asterhall window in {vendor}. Try Start Asterhall again.')


def close(port, timeout=18):
    hwnd = window(port)
    if not hwnd:
        return True
    # WM_CLOSE preserves Chrome's confirmation for an active recording or unsaved files.
    focus(hwnd)
    if not _post(hwnd, 0x0010, 0, 0):
        return window(port) is None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if window(port) != hwnd:
            return True
        time.sleep(.1)
    return False
