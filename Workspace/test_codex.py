"""Run the Asterhall Codex launch path with a simulated CLI, without an account."""
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import collab as c


class CodexLaunch(unittest.TestCase):
    def test_desktop_bindings_do_not_reach_detached_codex(self):
        inherited = dict(CODEX_WINDOWS_REGISTERED_CORE='1',
                         CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY='desktop',
                         CODEX_APP_RUNTIME_CLI_PATH='app-cli',
                         CODEX_APP_TOOLS_PIPE_PATH='app-pipe')
        keep = dict(CODEX_HOME='example-home', CODEX_PERMISSION_PROFILE='test-profile',
                    CODEX_SANDBOX_NETWORK_DISABLED='1', PATH='user-path')
        root = Path.cwd()
        fake = Mock(returncode=0)
        fake.poll.return_value = 0
        with patch.dict(os.environ, {**inherited, **keep}, clear=True), \
             patch.object(os, 'name', 'nt'), \
             patch.object(c.discovery, 'locate', return_value='codex.exe'), \
             patch.object(c.work_tools, 'exchange', return_value=('ok','')) as call, \
             patch.object(c, 'LAUNCH', return_value=fake) as launch:
            for work in (False, True):
                job = c.Job('example', 0, 'work' if work else 'plan', 'ref', root, '',
                            dict(model='example', effort='high'), False)
                self.assertEqual(job.invoke('Test', work), ('ok', ''))
                args, kwargs = launch.call_args
                cmd = args[0]
                # Both modes use the app server, which can reopen a thread and confirms its sandbox first.
                self.assertEqual(cmd[1:], ['app-server','--listen','stdio://'])
                self.assertEqual(call.call_args.args[0].settings, job.settings)
                self.assertEqual(call.call_args.kwargs['work'], work)
                self.assertEqual(kwargs['cwd'], root)
                self.assertEqual(kwargs['env'], {**keep, 'ASTERHALL_PEER_CONTEXT': job.peer_context})
                self.assertFalse(kwargs['shell'])
                self.assertEqual(dict(os.environ), {**inherited, **keep})
            for provider in (1, 2):
                self.assertEqual(c.cli_environment(provider), dict(os.environ))
            self.assertEqual(c.cli_environment(3), {**os.environ, 'ELECTRON_RUN_AS_NODE': '1'})

    def test_no_desktop_session_needed(self):
        with patch.dict(os.environ, {'PATH': 'user-path'}, clear=True):
            self.assertEqual(c.cli_environment(0), {'PATH': 'user-path'})

    def test_prompt_preserves_request(self):
        prompt = c.context(None, dict(id='example', project='demo', member=None),
                           0, 'Review v0.4', 'plan', False, None)
        self.assertIn('Review v0.4', prompt)
        self.assertIn('demo', prompt)
