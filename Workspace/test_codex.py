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
        fake.communicate.return_value = (b'{"type":"item.completed","item":{"type":"agent_message","text":"ok"}}', b'')
        with patch.dict(os.environ, {**inherited, **keep}, clear=True), \
             patch.object(os, 'name', 'nt'), \
             patch.object(c.discovery, 'locate', return_value='codex.exe'), \
             patch.object(c.work_tools, 'exchange', return_value=('ok','')) as work_call, \
             patch.object(c, 'LAUNCH', return_value=fake) as launch:
            for work, policy in [(False, 'read-only'), (True, 'workspace-write')]:
                job = c.Job('example', 0, 'work' if work else 'plan', 'ref', root, '',
                            dict(model='example', effort='high'), False)
                self.assertEqual(job.invoke('Test', work), ('ok', ''))
                args, kwargs = launch.call_args
                cmd = args[0]
                if work:
                    self.assertEqual(cmd[1:], ['app-server','--listen','stdio://'])
                    self.assertEqual(work_call.call_args.args[0].settings, job.settings)
                else:
                    self.assertEqual(cmd[cmd.index('--sandbox') + 1], policy)
                    self.assertEqual(cmd[cmd.index('--model') + 1], 'example')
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
