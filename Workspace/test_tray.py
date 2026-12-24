"""Offline Windows tray tests. No connections to Explorer or an active Asterhall service."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
import alerts

if sys.platform == 'win32':
    import tray


class TrayPreferences(unittest.TestCase):
    def test_upgrade_and_legacy_client(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / 'notifications.json'
            old = dict(desktop=False, sound=False)
            path.write_text(json.dumps(old), encoding='utf8')
            inbox = alerts.Inbox(base, 41999)
            self.assertFalse(inbox.state()['desktop'])
            self.assertTrue(inbox.state()['tray'])
            self.assertEqual(json.loads(path.read_text('utf8')), old)
            self.assertFalse(inbox.settings(dict(old, tray=False))['tray'])
            inbox.settings(dict(desktop=True, sound=True))
            reopened = alerts.Inbox(base, 41999)
            self.assertFalse(reopened.state()['tray'])
            self.assertTrue(reopened.state()['desktop'])
            for bad in [dict(old, tray=1), dict(old, extra=False), dict(tray=True)]:
                with self.assertRaises(ValueError):
                    reopened.settings(bad)


@unittest.skipUnless(sys.platform == 'win32', 'Windows system tray')
class TrayTests(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.box = alerts.Inbox(base.name, 41999)
        self.status = Mock(return_value=(0, False))
        self.icon = tray.Tray(41999, self.box, self.status, Mock(), Mock())
        self.icon.data.window = 47

    @patch('tray.notify', return_value=1)
    def test_lifecycle(self, notify):
        self.box.options['desktop'] = False
        self.icon.sync()
        self.icon.sync()
        self.status.return_value = (2, False)
        self.icon.sync()
        self.assertIn('2 active', self.icon.data.tip)
        self.status.return_value = (1, True)
        self.icon.sync()
        self.assertIn('Finishing', self.icon.data.tip)
        self.box.options['tray'] = False
        self.icon.sync()
        self.icon.sync()
        self.assertFalse(self.icon.shown)
        self.box.options['tray'] = True
        self.icon.sync()
        self.icon.handle(47, tray.taskbar_message, 0, 0)
        self.assertEqual([a.args[0] for a in notify.call_args_list],
            [tray.ADD,tray.VERSION,tray.MODIFY,tray.MODIFY,tray.DELETE,
             tray.ADD,tray.VERSION,tray.ADD,tray.VERSION])

    @patch('tray.notify', side_effect=[0, 1, 1])
    def test_recovers_when_explorer_is_late(self, notify):
        self.icon.sync()
        self.assertTrue(self.box.state()['trayFailed'])
        self.icon.handle(47, tray.WM_TIMER, 0, 0)
        self.assertFalse(self.box.state()['trayFailed'])
        self.assertTrue(self.icon.shown)

    def test_mouse_keyboard_and_menu(self):
        self.icon.invoke = Mock()
        self.icon.menu = Mock()
        for version, event in [(False,0x202), (True,0x10400), (True,0x10401)]:
            self.icon.v4 = version
            self.icon.handle(47, tray.CALLBACK, 0, event)
            self.icon.invoke.assert_called_once_with(tray.OPEN)
            self.icon.invoke.reset_mock()
            self.icon.handle(47, tray.CALLBACK, 0, 0x1007b if version else 0x205)
            self.icon.menu.assert_called_once_with(47)
            self.icon.menu.reset_mock()

    def test_end_menu_action(self):
        self.icon.invoke = Mock()
        with patch.multiple(tray, create_menu=Mock(return_value=12), append=Mock(),
                            foreground=Mock(), post=Mock(), cursor=Mock(),
                            popup=Mock(return_value=tray.END), destroy_menu=Mock()):
            self.icon.menu(47)
            self.icon.invoke.assert_called_once_with(tray.END)
            tray.destroy_menu.assert_called_once_with(12)
