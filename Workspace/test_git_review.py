"""Offline, disposable repositories. No remote account or provider is used."""
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import collab as host
import git_review as review
import test_parallel


class GitReview(unittest.TestCase):
    stub=test_parallel.Tests.stub
    send=test_parallel.Tests.send
    done=test_parallel.Tests.done

    def cmd(self, *args, repo=None):
        # The launcher tests temporarily replace the process environment. On Windows,
        # restoring an empty GIT_CONFIG_VALUE may drop it, leaving an unmatched key.
        env={k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')}
        proc=subprocess.run(['git','-c','user.name=Example','-c','user.email=example@example.invalid',
            '-c','commit.gpgsign=false',*args],cwd=repo or self.repo,capture_output=True,env=env,
            text=True)
        if proc.returncode:self.fail('Git '+args[0]+' failed: '+proc.stderr[:400])
        return proc.stdout.strip()

    def setUp(self):
        test_parallel.Tests.setUp(self)
        self.args=dict(thread='sample',project='demo')
        self.repo=self.project/'local'
        self.repo.mkdir()
        self.cmd('init','-b','main')
        (self.repo/'base.txt').write_text('base')
        self.cmd('add','base.txt')
        self.cmd('commit','-m','Baseline')
        self.base_sha=self.cmd('rev-parse','HEAD')
        self.remote=self.base/'example.git'
        self.cmd('init','--bare',str(self.remote))
        self.cmd('remote','add','origin',str(self.remote))
        self.cmd('push','-u','origin','main')
        self.cmd('remote','set-url','origin','https://github.com/example/demo.git')
        (self.repo/'result.txt').write_text('local commit')
        self.cmd('add','result.txt')
        self.cmd('commit','-m','Local change')
        self.head=self.cmd('rev-parse','HEAD')
        (self.repo/'outside.txt').write_text('not committed')

    def handle(self,**changes):
        return host.action('git-review',dict(self.args,**changes))

    def test_bound_push_and_verified_receipt(self):
        git=review.git
        def offline(repo,*args,**opts):
            if not opts.get('network'):return git(repo,*args,**opts)
            self.assertIn(args[0],['push','ls-remote'])
            if args[0]=='push':
                self.assertEqual(args[1:],('--porcelain','--no-follow-tags','--recurse-submodules=no',
                                          'origin',self.head+':refs/heads/main'))
                with self.assertRaises(ValueError):review.available(self.project)
            # Only the network transport is substituted. Real Git still updates the disposable remote.
            return self.cmd(*[str(self.remote) if a=='origin' else a for a in args])
        with patch.object(review,'confirm',return_value=True) as consent,patch.object(review,'git',offline):
            result=self.handle()
        info=consent.call_args.args[0]
        self.assertEqual(info['slug'],'example/demo')
        self.assertEqual(info['branch'],'main')
        self.assertEqual(info['head'],self.head)
        self.assertEqual(info['base'],self.base_sha)
        self.assertEqual(info['files'],['A  result.txt'])
        self.assertEqual(info['commits'],[dict(sha=self.head,title='Local change')])
        self.assertEqual(result['sha'],self.cmd('rev-parse','refs/heads/main',repo=self.remote))
        self.assertEqual(host.state()['posts'][-1]['tag'],'Git push')
        self.assertFalse(review.busy())

    def test_deny_and_invalid_input(self):
        with patch.object(review,'confirm',return_value=False) as consent,patch.object(review,'send') as send:
            for bad in [dict(repo='../local'),dict(confirmed=True),dict(remote='another'),dict(thread='other'),
                        dict(post='other'),dict(project='other'),dict(sha=self.head)]:
                with self.assertRaises(ValueError):self.handle(**bad)
            consent.assert_not_called()
            self.assertTrue(self.handle()['cancelled'])
            consent.assert_called_once()
            send.assert_not_called()
        self.assertEqual(self.base_sha,self.cmd('rev-parse','refs/heads/main',repo=self.remote))

    def test_recheck_local_and_remote(self):
        with patch.object(review,'confirm',return_value=True),patch.object(review,'remote_head',return_value='0'*40):
            with self.assertRaisesRegex(ValueError,'GitHub changed'):self.handle()
        def move(reviewed):
            self.cmd('commit','--allow-empty','-m','Later change')
            return True
        with patch.object(review,'confirm',side_effect=move),patch.object(review,'remote_head') as remote:
            with self.assertRaisesRegex(ValueError,'commit changed'):self.handle()
            remote.assert_not_called()
        self.assertFalse(review.busy())

    def test_remote_change_and_mirror_refused(self):
        self.cmd('config','remote.origin.mirror','true')
        with self.assertRaisesRegex(ValueError,'Mirror'):review.snapshot(self.repo)
        self.cmd('config','--unset','remote.origin.mirror')
        def retarget(snapshot):
            self.cmd('remote','set-url','origin','https://github.com/example/other.git')
            return True
        with patch.object(review,'confirm',side_effect=retarget),patch.object(review,'remote_head') as remote:
            with self.assertRaisesRegex(ValueError,'changed'):self.handle()
            remote.assert_not_called()
        self.cmd('remote','set-url','--push','origin','https://secret@example.invalid/other')
        with self.assertRaisesRegex(ValueError,'matching GitHub'):self.handle()

    def test_project_busy_and_multiple_checkout(self):
        with patch.dict(host.RUNNING,{'busy':SimpleNamespace(mode='work',cwd=self.project)}):
            with self.assertRaisesRegex(ValueError,'finish'):self.handle()
        second=self.project/'second'
        second.mkdir()
        self.cmd('init','-b','main',repo=second)
        self.assertEqual(self.handle()['repos'],['local','second'])

    def test_solo_preparation_and_marker(self):
        with self.assertRaises(ValueError):self.send([0],mode='plan',preparePush=True)
        with self.assertRaises(ValueError):self.send([0,2],preparePush=True)
        turns=[]
        def fake(j,prompt,work):
            turns.append(prompt)
            return 'Ready for review.\nASTERHALL_PUSH_REVIEW',''
        with patch.object(host.Job,'invoke',fake),patch.object(review,'send') as send:
            self.send([0],preparePush=True)
            posts=self.done()
            self.assertTrue(posts[-1]['gitReview'])
            self.assertTrue(posts[-2]['preparePush'])
            self.assertEqual(posts[-1]['text'],'Ready for review.')
            self.assertIn('Prepare commit for push review',turns[0])
            self.assertIn('Never run git push',turns[0])
            with patch.object(review,'confirm',return_value=False):
                self.assertTrue(self.handle(post=posts[-1]['id'])['cancelled'])
            self.send([0],text='Please push')
            self.assertTrue(self.done()[-1]['gitReview'])
            send.assert_not_called()
