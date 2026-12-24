"""Asterhall window management, no live GUI or provider calls."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import desktop
import headless


class Window(unittest.TestCase):
    def test_existing_window_is_focused(self):
        with patch.object(desktop, 'window', return_value=456), \
             patch.object(desktop, 'focus') as focus, \
             patch.object(desktop.subprocess, 'Popen') as launch:
            self.assertEqual(desktop.show(41882), 456)
            focus.assert_called_once_with(456)
            launch.assert_not_called()

    def test_separate_app_profile_no_debugging(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.dict(desktop.os.environ, {'LOCALAPPDATA':folder}), \
             patch.object(desktop,'window',return_value=None), \
             patch.object(desktop,'browsers',return_value=iter([('Edge', Path('msedge.exe'))])), \
             patch.object(desktop,'_first',return_value=654), \
             patch.object(desktop,'_set',return_value=True), \
             patch.object(desktop,'focus'), \
             patch.object(desktop.subprocess,'Popen') as launch:
            launch.return_value.poll.return_value=None
            self.assertEqual(desktop.show(41999),654)
            argv=launch.call_args.args[0]
            self.assertIn('--app=http://127.0.0.1:41999/?asterhallWindow=1#projects',argv)
            self.assertIn('--user-data-dir='+str(desktop.profile(41999,'Edge')),argv)
            self.assertFalse(any('headless' in arg or 'remote-debugging' in arg for arg in argv))
            self.assertNotEqual(desktop.profile(41999,'Edge'),desktop.profile(41998,'Edge'))

    def test_close_respects_cancel(self):
        with patch.object(desktop,'window',return_value=456), \
             patch.object(desktop,'focus'),patch.object(desktop,'_post',return_value=1) as post:
            self.assertFalse(desktop.close(41882,timeout=0))
            post.assert_called_once_with(456,0x10,0,0)

    def test_end_without_a_window_leaves_other_browsers_alone(self):
        with patch.object(desktop,'window',return_value=None), patch.object(desktop,'_post') as post:
            self.assertTrue(desktop.close(41882))
            post.assert_not_called()

    def test_service_and_window_are_independent(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(headless,'CONTROL',Path(folder)), \
             patch.object(headless,'running',return_value=True), \
             patch.object(headless,'read_state',return_value=dict(status='ready')), \
             patch.object(headless.sys,'argv',['headless.py','start']), \
             patch.object(desktop,'show') as show:
            self.assertEqual(headless.main(),0)
            show.assert_called_once_with(headless.PORT)
