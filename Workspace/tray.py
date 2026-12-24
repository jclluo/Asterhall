"""Asterhall's Windows notification-area icon. The service owns the message loop."""
import ctypes as c
from ctypes import wintypes as w
import math
import struct
import threading

import desktop
from language import say

shell = c.WinDLL('shell32', use_last_error=True)
kernel = c.WinDLL('kernel32', use_last_error=True)
user = c.WinDLL('user32', use_last_error=True)
procedure = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WindowClass(c.Structure):
    _fields_ = [('style', w.UINT), ('proc', procedure), ('classExtra', c.c_int),
                ('windowExtra', c.c_int), ('instance', w.HINSTANCE), ('icon', w.HICON),
                ('cursor', w.HANDLE), ('brush', w.HBRUSH), ('menu', w.LPCWSTR), ('name', w.LPCWSTR)]


class IconData(c.Structure):
    _fields_ = [('size', w.DWORD), ('window', w.HWND), ('id', w.UINT), ('flags', w.UINT),
                ('callback', w.UINT), ('icon', w.HICON), ('tip', w.WCHAR * 128),
                ('state', w.DWORD), ('stateMask', w.DWORD), ('info', w.WCHAR * 256),
                ('version', w.UINT), ('title', w.WCHAR * 64), ('infoFlags', w.DWORD),
                ('guid', w.BYTE * 16), ('balloon', w.HICON)]


def _bind(lib, name, result, *args):
    func = getattr(lib, name)
    func.argtypes, func.restype = args, result
    return func


module = _bind(kernel, 'GetModuleHandleW', w.HMODULE, w.LPCWSTR)
notify = _bind(shell, 'Shell_NotifyIconW', w.BOOL, w.DWORD, c.POINTER(IconData))
register = _bind(user, 'RegisterClassW', w.ATOM, c.POINTER(WindowClass))
unregister = _bind(user, 'UnregisterClassW', w.BOOL, w.LPCWSTR, w.HINSTANCE)
make_window = _bind(user, 'CreateWindowExW', w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                    c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
destroy_window = _bind(user, 'DestroyWindow', w.BOOL, w.HWND)
default_proc = _bind(user, 'DefWindowProcW', c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
post = _bind(user, 'PostMessageW', w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
taskbar_message = _bind(user, 'RegisterWindowMessageW', w.UINT, w.LPCWSTR)('TaskbarCreated')
timer = _bind(user, 'SetTimer', c.c_size_t, w.HWND, c.c_size_t, w.UINT, w.LPVOID)
get_message = _bind(user, 'GetMessageW', c.c_int, c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
dispatch = _bind(user, 'DispatchMessageW', c.c_ssize_t, c.POINTER(w.MSG))
create_icon = _bind(user, 'CreateIconFromResourceEx', w.HICON, w.LPVOID, w.DWORD, w.BOOL,
                    w.DWORD, c.c_int, c.c_int, w.UINT)
destroy_icon = _bind(user, 'DestroyIcon', w.BOOL, w.HICON)
create_menu = _bind(user, 'CreatePopupMenu', w.HMENU)
destroy_menu = _bind(user, 'DestroyMenu', w.BOOL, w.HMENU)
append = _bind(user, 'AppendMenuW', w.BOOL, w.HMENU, w.UINT, c.c_size_t, w.LPCWSTR)
popup = _bind(user, 'TrackPopupMenu', w.UINT, w.HMENU, w.UINT, c.c_int, c.c_int, c.c_int, w.HWND, w.LPVOID)
cursor = _bind(user, 'GetCursorPos', w.BOOL, c.POINTER(w.POINT))
foreground = _bind(user, 'SetForegroundWindow', w.BOOL, w.HWND)

WM_CLOSE, WM_DESTROY, WM_TIMER = 0x10, 2, 0x113
CALLBACK = 0x8001
ADD, MODIFY, DELETE, VERSION = 0, 1, 2, 4
OPEN, END = 1, 2


def icon_resource():
    """Draw the two tilted orbits from the app favicon as a 32-bit Windows icon."""
    size = 32
    header = struct.pack('<IiiHHIIiiII', 40, size, size*2, 1, 32, 0, size*size*4, 0, 0, 0, 0)
    pixels = bytearray()
    for iy in range(size):
        for ix in range(size):
            x, y = ix - 15.5, iy - 15.5
            alpha = max(0, min(1, 16 - math.hypot(x,y)))
            ring = min(abs(math.hypot((.819*x + s*.574*y)/13, (.819*y - s*.574*x)/5.3) - 1)
                       for s in (-1,1))
            light = max(0, min(1, (0.265-ring)*9))
            if x*x+y*y < 5:
                light = 1
            color = (90+165*light, 37+166*light, 60+167*light)
            pixels.extend([int(component*alpha) for component in color] + [int(255*alpha)])
    return header + pixels + bytes(size*size//8)


def caption(count, draining):
    if draining:
        return say('Asterhall · Finishing work')
    if count:
        return say('Asterhall · {0} active agent' if count == 1 else 'Asterhall · {0} active agents', count)
    return say('Asterhall · Running')


class Tray:
    def __init__(self, port, inbox, status, on_open, on_end):
        self.name = 'Asterhall.Tray.' + desktop.installation(port)
        self.inbox, self.status = inbox, status
        self.actions = {OPEN:on_open, END:on_end}
        self.action_lock = threading.Lock()
        self.data = IconData(size=c.sizeof(IconData), id=1, callback=CALLBACK, flags=0x87)
        self.shown = False
        self.v4 = False
        self.started = threading.Event()
        self.thread = threading.Thread(target=self.run, name='Asterhall system tray', daemon=True)

    def start(self):
        self.inbox.tray_managed = True
        self.thread.start()
        return self

    def close(self):
        self.started.wait(2)
        if self.data.window:
            post(self.data.window, WM_CLOSE, 0, 0)
        self.thread.join(3)

    def sync(self):
        with self.inbox.lock:
            enabled = self.inbox.options['tray']
        if not enabled:
            if self.shown:
                notify(DELETE, c.byref(self.data))
                self.shown = False
            self.inbox.tray_error = False
            return
        label = caption(*self.status())
        if self.shown and self.data.tip == label:
            return
        self.data.tip = label
        if self.shown and notify(MODIFY, c.byref(self.data)):
            return
        self.shown = bool(notify(ADD, c.byref(self.data)))
        self.inbox.tray_error = not self.shown
        if self.shown:
            self.data.version = 4
            self.v4 = bool(notify(VERSION, c.byref(self.data)))

    def invoke(self, action):
        if action not in self.actions or not self.action_lock.acquire(False):
            return
        def perform():
            try:
                self.actions[action]()
            except (OSError, RuntimeError):
                self.inbox.tray_error = True
            finally:
                self.action_lock.release()
        threading.Thread(target=perform, name='Asterhall tray action', daemon=True).start()

    def menu(self, hwnd):
        point = w.POINT()
        cursor(c.byref(point))
        menu = create_menu()
        if not menu:
            return
        try:
            count, draining = self.status()
            append(menu, 1, 0, caption(count, draining))
            append(menu, 0x800, 0, None)
            append(menu, 0, OPEN, say('&Open Asterhall'))
            append(menu, 1 if draining else 0, END, say('E&nd Asterhall after work' if count else 'E&nd Asterhall'))
            foreground(hwnd)
            selected = popup(menu, 0x102, point.x, point.y, 0, hwnd, None)
            post(hwnd, 0, 0, 0)
            self.invoke(selected)
        finally:
            destroy_menu(menu)

    def handle(self, hwnd, msg, wp, lp):
        if msg == CALLBACK:
            event = lp & 0xffff
            if event == 0x202 or (self.v4 and event in (0x400, 0x401)):
                self.invoke(OPEN)
            elif event == (0x7b if self.v4 else 0x205):
                self.menu(hwnd)
        elif msg == WM_TIMER:
            self.sync()
        elif taskbar_message and msg == taskbar_message:
            # Explorer discards the icon when its taskbar restarts.
            self.shown = False
            self.sync()
        elif msg == WM_CLOSE:
            destroy_window(hwnd)
        elif msg == WM_DESTROY:
            if self.shown:
                notify(DELETE, c.byref(self.data))
            self.data.window = None
            user.PostQuitMessage(0)
        else:
            return default_proc(hwnd, msg, wp, lp)
        return 0

    def run(self):
        instance = module(None)
        callback = procedure(self.handle)
        cls = WindowClass(proc=callback, instance=instance, name=self.name)
        registered = False
        try:
            resource = icon_resource()
            self.data.icon = create_icon(resource, len(resource), True, 0x30000, 32, 32, 0)
            registered = bool(register(c.byref(cls)))
            if not self.data.icon or not registered:
                raise c.WinError(c.get_last_error())
            # An invisible top-level window receives TaskbarCreated broadcasts.
            self.data.window = make_window(0x80, self.name, 'Asterhall', 0x80000000, 0,0,0,0,
                                           None, None, instance, None)
            if not self.data.window or not timer(self.data.window, 1, 1200, None):
                raise c.WinError(c.get_last_error())
            self.sync()
            self.started.set()
            msg = w.MSG()
            while get_message(c.byref(msg), None, 0, 0) > 0:
                dispatch(c.byref(msg))
        except OSError:
            self.inbox.tray_error = True
        finally:
            self.started.set()
            if self.data.window:
                destroy_window(self.data.window)
            if registered:
                unregister(self.name, instance)
            if self.data.icon:
                destroy_icon(self.data.icon)
