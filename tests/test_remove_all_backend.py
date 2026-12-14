"""Remove everything from this device: Restore first, then only the app's own root folders.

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


class RemoveAllBackendTests(unittest.TestCase):
    setUp = existing.BackendRecoveryTests.setUp
    own_module = test_expander_backend.ExpanderBackendTests.own_module

    def run_remove(self, body=''):
        source = (PAYLOAD / 'dmgaudio.sh').read_text()
        moved = source.replace('PENDING_MODULE=/data/adb/modules_update/dmg_audio_fix',
                               'PENDING_MODULE=' + shlex.quote(str(self.directory / 'modules_update/dmg_audio_fix')))
        moved = moved.replace('UPDATE_DIR=/data/adb/dmg_audio_fix_update',
                              'UPDATE_DIR=' + shlex.quote(str(self.directory / 'update')))
        self.assertNotIn('/data/adb', moved.split('    remove-all)\n', 1)[1].split(';;\n', 1)[0])
        stubs = '''
is_root() { return 0; }
stop_live_speaker_eq() { echo STOPPED_EQ >> "$BASE/../calls"; }
prepare_state() { [ -d "$STATE" ] || mkdir -p "$STATE"; }
mute_for_gain_return() { echo MUTE >> "$BASE/../calls"; }
stop_daemon() { echo STOP_DAEMON >> "$BASE/../calls"; }
restore_eq() { echo RESTORE_EQ >> "$BASE/../calls"; }
report() { echo report_ran=1; }
file_sha256() { printf 'stock'; }
getprop() { :; }
''' + body
        # The shared runner reads the payload file; hand it the moved copy through a stand-in path.
        runner = test_expander_backend.ExpanderBackendTests.run_backend
        copy = self.directory / 'payload'
        copy.mkdir(exist_ok=True)
        (copy / 'dmgaudio.sh').write_text(moved)
        saved = test_expander_backend.PAYLOAD
        test_expander_backend.PAYLOAD = copy
        try:
            return runner(self, stubs, dispatcher=True, arguments=['remove-all'])
        finally:
            test_expander_backend.PAYLOAD = saved

    def owned_base(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.base / 'owner').write_text(OWNER)
        (self.state / 'config').write_text('enabled=1\nquiet=0\n')
        (self.base / 'system-eq').mkdir(exist_ok=True)
        (self.base / 'system-eq' / 'journal.bin').write_bytes(b'j')

    def calls(self):
        path = self.directory / 'calls'
        return path.read_text().split() if path.exists() else []

    def test_restores_first_then_removes_only_the_apps_folders(self):
        self.owned_base()
        module = self.own_module()
        pending = self.directory / 'modules_update/dmg_audio_fix'
        pending.mkdir(parents=True)
        (pending / 'owner').write_text(OWNER)
        stage = self.directory / '.dmg_audio_fix.stage.42'
        stage.mkdir()
        (stage / 'owner').write_text(OWNER)
        foreign_stage = self.directory / '.dmg_audio_fix.stage.43'
        foreign_stage.mkdir()
        (foreign_stage / 'module.prop').write_text('id=someone_else\n')
        update = self.directory / 'update'
        update.mkdir()
        (update / 'dmgaudio-update.apk').write_bytes(b'apk')
        other = self.directory / 'modules_update/other'
        other.mkdir()
        result = self.run_remove()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('removed=1', result.stdout)
        self.assertIn('success=1', result.stdout)
        self.assertEqual(self.calls(), ['STOPPED_EQ', 'MUTE', 'STOP_DAEMON', 'RESTORE_EQ'])
        self.assertFalse(self.base.exists())
        self.assertTrue((module / 'disable').exists() and (module / 'remove').exists())
        self.assertFalse(pending.exists() or stage.exists() or update.exists())
        self.assertTrue(foreign_stage.exists() and other.exists())

    def test_an_unknown_module_or_state_folder_is_never_removed(self):
        self.owned_base()
        module = self.directory / 'module'
        module.mkdir()
        (module / 'owner').write_text('someone_else\n')
        result = self.run_remove()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Refusing to remove an unknown module', result.stdout)
        self.assertTrue(self.base.exists() and module.exists())
        self.assertEqual(self.calls(), [])
        (module / 'owner').write_text(OWNER)
        (self.base / 'owner').write_text('someone_else\n')
        result = self.run_remove()
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.base.exists())
        self.assertFalse((module / 'remove').exists())

    def test_a_failed_restore_removes_nothing(self):
        self.owned_base()
        module = self.own_module()
        result = self.run_remove('restore_eq() { return 1; }\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('EQ backup restoration failed', result.stdout)
        self.assertTrue((self.base / 'system-eq' / 'journal.bin').exists())
        self.assertFalse((module / 'remove').exists())

    def test_a_loaded_quiet_profile_keeps_the_state_folder_until_a_restart(self):
        self.owned_base()
        module = self.own_module()
        result = self.run_remove('mixer_is_quiet() { return 0; }\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('remove_after_restart=1', result.stdout)
        self.assertNotIn('removed=1', result.stdout)
        self.assertTrue((self.base / 'owner').exists())
        self.assertTrue((module / 'disable').exists())
        self.assertFalse((module / 'remove').exists())

    def test_a_folder_without_any_apply_is_removed_after_the_live_eq_stops(self):
        # Opening the app makes the folder; only Apply makes the EQ backup.
        self.owned_base()
        result = self.run_remove()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('removed=1', result.stdout)
        self.assertEqual(self.calls(), ['STOPPED_EQ'])
        self.assertFalse(self.base.exists())
        # With a module or a backup, the full Restore runs instead.
        self.owned_base()
        (self.state / 'original').mkdir()
        (self.state / 'original' / 'complete').write_text(OWNER)
        for label in ('share', 'sentinel'):
            (self.state / 'original' / f'{label}.exists').write_text('0\n')
        result = self.run_remove()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls()[1:], ['STOPPED_EQ', 'MUTE', 'STOP_DAEMON', 'RESTORE_EQ'])

    def test_a_damaged_backup_is_left_for_review(self):
        self.owned_base()
        (self.state / 'original').mkdir()
        result = self.run_remove('restore_eq() { valid_backup; }\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('EQ backup restoration failed', result.stdout)
        self.assertTrue((self.state / 'original').exists())

    def test_a_saved_quiet_profile_keeps_the_state_folder_on_every_device(self):
        # The S mini's quiet mixer has its own hashes; the saved choice stops it whatever the device.
        self.owned_base()
        (self.state / 'config').write_text('enabled=1\nquiet=1\n')
        module = self.own_module()
        result = self.run_remove()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('remove_after_restart=1', result.stdout)
        self.assertTrue((self.base / 'owner').exists())
        self.assertFalse((module / 'remove').exists())
        source = (PAYLOAD / 'dmgaudio.sh').read_text().split('    remove-all)\n', 1)[1].split(';;\n', 1)[0]
        self.assertLess(source.index('select_firmware_profile'), source.index('mixer_is_quiet'))
        restart = (PAYLOAD / 'dmgaudio.sh').read_text().split('    reboot)\n', 1)[1].split(';;\n', 1)[0]
        self.assertLess(restart.index('select_firmware_profile'), restart.index('mixer_is_quiet'))

    def test_nothing_applied_yet_still_clears_leftovers(self):
        update = self.directory / 'update'
        update.mkdir()
        if self.base.exists():
            import shutil
            shutil.rmtree(self.base)
        result = self.run_remove()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('removed=1', result.stdout)
        self.assertEqual(self.calls(), [])
        self.assertFalse(update.exists())


class RemoveAllClientTests(unittest.TestCase):
    def test_no_root_command_runs_after_the_removal(self):
        client = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/RootClient.java').read_text()
        locked = client.split('private Result executeUnmarked(String scriptName, String arguments, long timeoutSeconds) {', 1)[1]
        self.assertTrue(locked.lstrip().startswith('if (removed) return new Result(1,'))
        self.assertIn('if ("remove-all".equals(arguments) && result.exitCode == 0', locked)
        activity = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertIn('if (systemEqPanel != null && !removedAll &&', activity)
        self.assertEqual(activity.count('perform("remove-all")'), 1)

    def test_restore_asks_first_and_screen_guards(self):
        # The screen cannot be run here; these lines are where the question and the guards sit.
        activity = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertIn('restoreButton.setOnClickListener(v -> confirmRestore());', activity)
        self.assertEqual(activity.count('perform("restore")'), 1)
        confirm = activity.split('    private void confirmRestore() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (busy) return;', confirm)
        self.assertLess(confirm.index('restore.setOnClickListener(v -> {'), confirm.index('perform("restore")'))
        # Apply waits for the saved selections; a theme is not changed while a step runs.
        self.assertIn('applyButton.setEnabled(!busy && eligible && configurationLoaded);', activity)
        self.assertIn('if (theme != Ui.palette() && busy) {', activity)
        # The sample's path is never closed in the middle of an EQ write, also when the screen goes away.
        destroy = activity.split('    @Override protected void onDestroy() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertNotIn('TunePlayer.stop();', destroy)
        self.assertLess(destroy.index('systemEqPanel.dispose();'), destroy.index('stopSampleAfterWrites();'))


if __name__ == '__main__':
    unittest.main()
