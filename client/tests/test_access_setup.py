# SPDX-License-Identifier: GPL-3.0-only
"""No privilege, input streams, udev changes, or real ACL changes in these tests."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('access_setup', Path(__file__).parents[1] / 'gui/access_setup.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
ORIGINAL = 'user::rw-\ngroup::rw-\nother::---'
APPLIED = 'user::rw-\nuser:1000:r--\ngroup::rw-\nmask::rw-\nother::---'


class AccessSetupTests(unittest.TestCase):
    def test_acl_restore_preserves_concurrent_unrelated_changes(self):
        changed = APPLIED + '\nuser:2000:r--'
        args, stdin = setup.restore_args(ORIGINAL, APPLIED, changed, 1000)
        self.assertEqual(args, ['--no-mask', '--remove', 'user:1000'])
        self.assertIsNone(stdin)
        original = ORIGINAL + '\nuser:1000:rw-'
        args, stdin = setup.restore_args(original, APPLIED, changed, 1000)
        self.assertEqual(args, ['--no-mask', '--modify', 'user:1000:rw-'])

    def test_unchanged_acl_restores_exact_original_including_mask(self):
        args, stdin = setup.restore_args(ORIGINAL, APPLIED, APPLIED, 1000)
        self.assertEqual(args, ['--no-mask', '--set-file=-'])
        self.assertEqual(stdin, ORIGINAL + '\n')

    def test_metadata_callback_pins_node_and_never_captures(self):
        for category in ('keyboard', 'mouse', 'keyboard+mouse', None):
            with self.subTest(category=category), tempfile.TemporaryDirectory() as folder:
                state = Path(folder)
                (state / 'config.json').write_text(json.dumps({'uid': 1000, 'enabled': True}))
                calls = []

                @contextlib.contextmanager
                def pinned(path):
                    yield 42, '/proc/self/fd/42', [1, 2, 3, '/sys/test-device']

                def fake_run(args, **kwargs):
                    calls.append((args, kwargs))
                    if '--list-devices' in args:
                        return f'info: /proc/self/fd/42 [{category}] readable: Synthetic device\n' if category else ''
                    return ''

                with patch.object(setup, 'STATE', state), patch.object(setup, 'node', pinned), \
                     patch.object(setup, 'run', side_effect=fake_run), \
                     patch.object(setup, 'acl', side_effect=[ORIGINAL, APPLIED]):
                    self.assertEqual(setup.grant('/dev/input/event9'), category is not None)
                self.assertIn('--list-devices', calls[0][0])
                self.assertEqual(calls[0][1]['pass_fds'], (42,))
                if category:
                    self.assertEqual(calls[1][0][1:4], ['--no-mask', '--modify', 'user:1000:r--'])
                    ledger = json.loads((state / 'devices.json').read_text())
                    self.assertEqual(ledger['1:2:3']['original'], ORIGINAL)
                else:
                    self.assertEqual(len(calls), 1)

    def test_restrictive_mask_is_not_widened(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state / 'config.json').write_text(json.dumps({'uid': 1000, 'enabled': True}))

            @contextlib.contextmanager
            def pinned(path):
                yield 42, '/proc/self/fd/42', [1, 2, 3, '/sys/test-device']

            with patch.object(setup, 'STATE', state), patch.object(setup, 'node', pinned), \
                 patch.object(setup, 'acl', return_value=ORIGINAL + '\nmask::-w-'), \
                 patch.object(setup, 'run', return_value='info: /proc/self/fd/42 [keyboard] readable: Synthetic') as run:
                with self.assertRaisesRegex(RuntimeError, 'mask blocks reading'):
                    setup.grant('/dev/input/event9')
                self.assertEqual(run.call_count, 1)  # classifier only; no setfacl mutation
                self.assertFalse((state / 'devices.json').exists())

    def test_removal_fences_queued_hotplug_callbacks(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state / 'config.json').write_text(json.dumps({'uid': 1000, 'enabled': False}))
            with patch.object(setup, 'STATE', state), patch.object(setup, 'node') as node:
                self.assertFalse(setup.grant('/dev/input/event9'))
                node.assert_not_called()

    def test_install_is_explicit_and_has_a_removal_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sender = root / 'build/io_client'
            sender.parent.mkdir()
            sender.write_bytes(b'synthetic executable; never run')
            locations = dict(LIB=root / 'libexec', HELPER=root / 'libexec/access.py',
                             CHECKER=root / 'libexec/check', RULE=root / 'rules/71-input-overlay.rules',
                             STATE=root / 'state')
            locations['RULE'].parent.mkdir()
            with contextlib.ExitStack() as stack:
                for name, value in locations.items():
                    stack.enter_context(patch.object(setup, name, value))
                stack.enter_context(patch.object(setup, 'run', return_value=''))
                stack.enter_context(patch.object(setup, 'grant', return_value=False))
                stack.enter_context(patch.object(Path, 'glob', return_value=[]))
                setup.install(sender, os.getuid())
                self.assertIn('--grant $devnode', locations['RULE'].read_text())
                self.assertEqual(locations['CHECKER'].read_bytes(), sender.read_bytes())
                with self.assertRaisesRegex(RuntimeError, 'Existing setup'):
                    setup.install(sender, os.getuid())
                setup.remove(os.getuid())
                self.assertTrue(all(not locations[n].exists() for n in ('HELPER', 'CHECKER', 'RULE', 'STATE')))

    def test_install_and_remove_require_local_authentication(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, 'pkexec'):
                setup.authenticated_uid()

    def test_closing_owner_pipe_cancels_before_installation(self):
        read, write = os.pipe()
        os.close(write)
        with os.fdopen(read) as owner, patch.object(setup.sys, 'stdin', owner):
            with self.assertRaisesRegex(RuntimeError, 'owner closed'):
                setup.check_owner()

    def test_owner_loss_after_grant_restores_acl_and_removes_setup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sender = root / 'build/io_client'
            sender.parent.mkdir()
            sender.write_bytes(b'synthetic executable; never run')
            locations = dict(LIB=root / 'libexec', HELPER=root / 'libexec/access.py',
                             CHECKER=root / 'libexec/check', RULE=root / 'rules/access.rules',
                             STATE=root / 'state')
            locations['RULE'].parent.mkdir()
            current = [ORIGINAL]
            checks = [0]

            @contextlib.contextmanager
            def pinned(path):
                yield 42, '/proc/self/fd/42', [1, 2, 3, '/sys/test-device']

            def fake_run(args, **kwargs):
                if '--list-devices' in args:
                    return 'info: /proc/self/fd/42 [keyboard] readable: Synthetic'
                if args[0] == '/usr/bin/getfacl':
                    return current[0]
                if args[0] == '/usr/bin/setfacl':
                    current[0] = kwargs['input'].strip() if '--set-file=-' in args else APPLIED
                return ''

            def owner_check():
                checks[0] += 1
                if checks[0] == 4:
                    self.assertEqual(current[0], APPLIED)
                    raise RuntimeError('owner closed')

            with contextlib.ExitStack() as stack:
                for name, value in locations.items():
                    stack.enter_context(patch.object(setup, name, value))
                stack.enter_context(patch.object(setup, 'node', pinned))
                stack.enter_context(patch.object(setup, 'run', side_effect=fake_run))
                stack.enter_context(patch.object(Path, 'glob', return_value=[Path('/dev/input/event999')]))
                with self.assertRaisesRegex(RuntimeError, 'owner closed'):
                    setup.install(sender, os.getuid(), owner_check)
            self.assertEqual(current[0], ORIGINAL)
            self.assertTrue(all(not locations[n].exists() for n in ('HELPER', 'CHECKER', 'RULE', 'STATE')))


if __name__ == '__main__':
    unittest.main()
