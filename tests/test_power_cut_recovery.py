"""An owner file that a power cut brought back empty must not leave a dead end.

Offline: runs the real backend with every path moved into a temporary folder; no ADB or Android
command runs (the runner's guards fail the test on any).
"""
from pathlib import Path
import shlex
import unittest

import test_payloads as existing
import test_expander_backend

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
OWNER = 'dmg_audio_fix_v1\n'


class PowerCutRecoveryTests(unittest.TestCase):
    setUp = existing.BackendRecoveryTests.setUp
    own_module = test_expander_backend.ExpanderBackendTests.own_module

    def run_command(self, command, body=''):
        source = (PAYLOAD / 'dmgaudio.sh').read_text()
        moved = source.replace('PENDING_MODULE=/data/adb/modules_update/dmg_audio_fix',
                               'PENDING_MODULE=' + shlex.quote(str(self.directory / 'modules_update/dmg_audio_fix')))
        moved = moved.replace('UPDATE_DIR=/data/adb/dmg_audio_fix_update',
                              'UPDATE_DIR=' + shlex.quote(str(self.directory / 'update')))
        # The real prepare_state, lock and ownership checks run; only Android itself is stood in for.
        stubs = '''
is_root() { return 0; }
stop_live_speaker_eq() { echo STOPPED_EQ >> "$BASE/../calls"; }
mute_for_gain_return() { echo MUTE >> "$BASE/../calls"; }
stop_daemon() { echo STOP_DAEMON >> "$BASE/../calls"; }
restore_eq() { echo RESTORE_EQ >> "$BASE/../calls"; }
report() { echo report_ran=1; }
file_sha256() { printf 'stock'; }
getprop() { :; }
sync() { echo SYNC >> "$BASE/../calls"; }
''' + body
        runner = test_expander_backend.ExpanderBackendTests.run_backend
        copy = self.directory / 'payload'
        copy.mkdir(exist_ok=True)
        (copy / 'dmgaudio.sh').write_text(moved)
        saved = test_expander_backend.PAYLOAD
        test_expander_backend.PAYLOAD = copy
        try:
            return runner(self, stubs, dispatcher=True, arguments=[command])
        finally:
            test_expander_backend.PAYLOAD = saved

    def state_after_power_cut(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.base / 'owner').write_text('')
        (self.state / 'config').write_text('enabled=1\nquiet=0\n')
        (self.state / 'original').mkdir(exist_ok=True)

    def calls(self):
        path = self.directory / 'calls'
        return path.read_text().split() if path.exists() else []

    def test_restore_works_with_an_emptied_owner_file_and_writes_it_again(self):
        self.state_after_power_cut()
        module = self.own_module()
        (module / 'owner').write_text('')
        (module / 'module.prop').write_text('id=dmg_audio_fix\nname=Ayaneo Audio Tweaks\n')
        result = self.run_command('restore')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('success=1', result.stdout)
        self.assertEqual((self.base / 'owner').read_text(), OWNER)
        self.assertTrue((module / 'disable').exists())
        self.assertEqual([call for call in self.calls() if call != 'SYNC'],
                         ['STOPPED_EQ', 'MUTE', 'STOP_DAEMON', 'RESTORE_EQ'])
        self.assertIn('SYNC', self.calls())

    def test_restore_clears_a_transaction_left_by_a_killed_apply(self):
        # Restore wins over an Apply that was killed: its saved module must not come back later.
        self.state.mkdir(parents=True, exist_ok=True)
        (self.base / 'owner').write_text(OWNER)
        (self.state / 'config').write_text('enabled=1\nquiet=0\n')
        module = self.own_module()
        rollback = self.base / 'apply-rollback'
        (rollback / 'module').mkdir(parents=True)
        (rollback / 'owner').write_text(OWNER)
        (rollback / 'module/owner').write_text(OWNER)
        (rollback / 'module.existed').touch()
        (rollback / 'config').write_text('enabled=1\nquiet=1\n')
        result = self.run_command('restore')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(rollback.exists())
        self.assertTrue((module / 'disable').exists())
        self.assertIn('enabled=0', (self.state / 'config').read_text())
        # A failed EQ restore keeps the transaction for review instead.
        rollback.mkdir()
        (rollback / 'owner').write_text(OWNER)
        result = self.run_command('restore', 'restore_eq() { return 1; }\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('EQ backup restoration failed', result.stdout)
        self.assertTrue(rollback.exists())

    def test_remove_everything_works_with_emptied_owner_files(self):
        self.state_after_power_cut()
        module = self.own_module()
        (module / 'owner').write_text('')
        (module / 'module.prop').write_text('id=dmg_audio_fix\n')
        result = self.run_command('remove-all')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('removed=1', result.stdout)
        self.assertFalse(self.base.exists())
        self.assertTrue((module / 'disable').exists() and (module / 'remove').exists())

    def test_only_a_real_empty_owner_file_in_a_folder_of_this_app_is_accepted(self):
        for name, prepare, reason in (
            ('no owner file in the state folder', lambda module: (self.base / 'owner').unlink(),
             'No app-owned backup is available'),
            ('another owner of the state folder', lambda module: (self.base / 'owner').write_text('someone_else\n'),
             'No app-owned backup is available'),
            ('a linked owner file', lambda module: ((self.base / 'owner').unlink(),
                                                   (self.base / 'owner').symlink_to(self.directory / 'elsewhere')),
             'No app-owned backup is available'),
            ('an empty owner file in a module of another id',
             lambda module: ((module / 'owner').write_text(''), (module / 'module.prop').write_text('id=someone_else\n')),
             'Refusing to modify an unknown module'),
            ('an empty owner file in a module without module.prop', lambda module: (module / 'owner').write_text(''),
             'Refusing to modify an unknown module'),
            ('a module with no owner file', lambda module: (module / 'owner').unlink(),
             'Refusing to modify an unknown module'),
        ):
            with self.subTest(case=name):
                self.setUp()
                self.state_after_power_cut()
                (self.base / 'owner').write_text(OWNER)
                (self.directory / 'elsewhere').write_text('')
                module = self.own_module()
                (module / 'module.prop').unlink(missing_ok=True)
                prepare(module)
                result = self.run_command('restore')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(reason, result.stdout)
                self.assertEqual(self.calls(), [])
                self.assertFalse((module / 'disable').exists())

    def test_a_new_state_folder_is_flushed_with_its_owner_file(self):
        import shutil
        shutil.rmtree(self.base)
        result = test_expander_backend.ExpanderBackendTests.run_backend(self, '''
sync() { cat "$BASE/owner" > "$BASE/../flushed-owner"; }
prepare_state
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.directory / 'flushed-owner').read_text(), OWNER)


if __name__ == '__main__':
    unittest.main()
