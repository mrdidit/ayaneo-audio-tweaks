"""Offline tests of the headphone EQ script (usb_system_eq.sh), with the hardware mocked."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_system_eq_backend as speaker

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app/src/main/assets/payload/usb_system_eq.sh'
LIBRARY = speaker.LIBRARY + r'''
usb_eq_supported() { [ "$FIRMWARE_PROFILE" = 0708 ]; }
# The app's saved choice of the option, as Apply writes it and "Restore" takes it away.
usb_eq_choice() { cat "$TEST_ENV/option" 2>/dev/null || printf 0; }
# What support_check leaves behind in the real backend: the loaded files' fingerprints and masks.
expander_hash_mask() { [ "$1" = loaded ] && cat "$TEST_ENV/calibration-mask"; }
support_check() {
  FIRMWARE_PROFILE=$(cat "$TEST_ENV/profile")
  SUPPORT_REASON='Mock unsupported firmware'
  ACDB_HASH=loaded; EXACT_VOLUME_SUPPORTED=1; EXACT_VOLUME_MOUNTED_MASK=$(cat "$TEST_ENV/configuration-mask")
  [ "$FIRMWARE_PROFILE" != unsupported ]
}
'''
NATIVE = r'''#!/bin/sh
printf '%s|%s\n' "$*" "$(sed -n 's/^enabled=//p' "$TEST_BASE/usb-eq/config" 2>/dev/null)" >> "$TEST_ENV/calls"
printf 'usb_eq=1\nusb_eq_supported=1\n'
case "$(cat "$TEST_ENV/native-mode")" in
  idle) printf 'usb_route_count=0\nusb_eq_status=idle\nerror=none\nsuccess=1\n';;
  unstable) printf 'usb_eq_status=waiting_for_stable_route\nerror=route_not_stable\nsuccess=0\n'; exit 5;;
  wide) printf 'usb_route_count=1\nusb_rate=48000\nusb_format=5\nusb_eq_status=unsupported_bit_width\nerror=usb_end_is_32_bit\nsuccess=0\n'; exit 1;;
  gone) printf 'usb_eq_supported=0\nusb_eq_status=unsupported\nerror=unsupported_device_libraries_or_calibration\nsuccess=0\n'; exit 3;;
  broken) printf 'usb_route_count=1\nusb_eq_status=failed\nerror=write_refused\nsuccess=0\n'; exit 1;;
  *) case "$1" in
       off) printf 'usb_route_count=1\nusb_eq_status=off\nerror=none\nsuccess=1\n';;
       *) printf 'usb_route_count=1\nusb_rate=48000\nusb_format=4\nusb_eq_changed=1\nusb_eq_status=on\nerror=none\nsuccess=1\n';;
     esac;;
esac
'''
CUT = ['0', '0', '0', '0', '0', '-12', '0', '0', '0', '0']
FILES = ['usb_system_eq.sh', 'dmgaudio.sh', 'factory_dsp_profiles.sh', 'usb-eq-native']


class UsbEqBackendTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.payload = self.work / 'payload'
        self.payload.mkdir()
        self.base = self.work / 'root-state'
        self.runtime = self.base / 'usb-eq'
        self.envdir = self.work / 'mock-device'
        self.envdir.mkdir()
        for name, value in [('boot', 'boot-1'), ('profile', '0708'), ('native-mode', 'ok'),
                            ('calibration-mask', '127'), ('configuration-mask', '7'), ('option', '1')]:
            (self.envdir / name).write_text(value)
        # A USB sound device is plugged in: the kernel's card folder with its usbid file.
        self.cards = self.work / 'asound'
        (self.cards / 'card1').mkdir(parents=True)
        (self.cards / 'card1/usbid').write_text('2972:0047\n')
        (self.cards / 'card0').mkdir()
        self.env = {**os.environ, 'TEST_BASE': str(self.base), 'TEST_ENV': str(self.envdir), 'USB_PROC_ASOUND': str(self.cards)}
        script = SOURCE.read_text()
        spawn = 'nohup /system/bin/sh "$USB_RUNTIME/usb_system_eq.sh" worker "$USB_BOOT" "$USB_TOKEN" </dev/null >/dev/null 2>&1 9>&- &'
        self.assertIn(spawn, script)
        (self.payload / 'usb_system_eq.sh').write_text(
            script.replace(spawn, 'printf "%s %s\\n" "$USB_BOOT" "$USB_TOKEN" >> "$TEST_ENV/spawns"').replace('sleep 3 &', 'sleep 0 &'))
        (self.payload / 'dmgaudio.sh').write_text(LIBRARY)
        (self.payload / 'factory_dsp_profiles.sh').write_text('# Mock profile hash map\n')
        (self.payload / 'usb-eq-native').write_text(NATIVE)
        (self.payload / 'SHA256SUMS').write_text(''.join(
            hashlib.sha256((self.payload / name).read_bytes()).hexdigest() + '  ' + name + '\n' for name in FILES))

    def run_backend(self, *args, source=None):
        return subprocess.run(['sh', str(source or self.payload / 'usb_system_eq.sh'), *map(str, args)],
                              env=self.env, capture_output=True, text=True, timeout=30)

    def result(self, process):
        return dict(line.split('=', 1) for line in process.stdout.splitlines() if '=' in line)

    def calls(self):
        path = self.envdir / 'calls'
        return path.read_text().splitlines() if path.exists() else []

    def spawns(self):
        path = self.envdir / 'spawns'
        return path.read_text().splitlines() if path.exists() else []

    def config(self):
        return dict(line.split('=', 1) for line in (self.runtime / 'config').read_text().splitlines())

    def test_first_inspect_creates_nothing(self):
        process = self.run_backend('inspect')
        data = self.result(process)
        self.assertEqual((process.returncode, data['usb_eq_status'], data['usb_eq_supported'], data['success']), (0, 'never_used', '1', '1'))
        self.assertFalse(self.base.exists())
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.result(self.run_backend('boot-restore'))['usb_eq_boot_restore'], 'nothing_saved')
        self.assertFalse(self.base.exists())

    def test_on_writes_the_curve_from_a_root_only_copy_and_starts_one_worker(self):
        process = self.run_backend('set', 1, 'auto', 0, *CUT)
        data = self.result(process)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual((data['usb_eq_enabled'], data['usb_eq_status'], data['usb_eq_gains'], data['success']),
                         ('1', 'on', ','.join(CUT), '1'))
        # The helper ran while the saved state still said off: a cut-off write never leaves "on" behind.
        self.assertEqual(self.calls(), ['set auto 0 ' + ' '.join(CUT) + '|0'])
        self.assertEqual(len(self.spawns()), 1)
        self.assertEqual(sorted(path.name for path in self.runtime.iterdir()),
                         sorted(FILES + ['owner', 'config', 'files.sha256']))
        for path in self.runtime.iterdir():
            self.assertEqual(oct(path.stat().st_mode & 0o777), '0o700' if path.name in FILES else '0o600', path.name)
        self.assertEqual(self.config()['enabled'], '1')

    def test_off_and_flat_switch_the_stage_off_and_stop_the_worker(self):
        self.run_backend('set', 1, 'auto', 0, *CUT)
        first = self.config()['token']
        process = self.run_backend('set', 0, 'auto', 0, *CUT)
        self.assertEqual(process.returncode, 0, process.stdout)
        self.assertEqual(self.calls()[-1], 'off|0')
        self.assertEqual((self.config()['enabled'], self.config()['gains']), ('0', ' '.join(CUT)))
        self.assertNotEqual(self.config()['token'], first)
        self.assertEqual(len(self.spawns()), 1)
        process = self.run_backend('set', 1, 'auto', 0, *['0'] * 10)
        self.assertEqual(process.returncode, 0, process.stdout)
        self.assertEqual(self.calls()[-1], 'off|1')
        self.assertEqual(len(self.spawns()), 1)

    def test_no_headphones_playing_is_saved_and_waits(self):
        for mode in ('idle', 'unstable', 'wide'):
            with self.subTest(mode=mode):
                (self.envdir / 'native-mode').write_text(mode)
                process = self.run_backend('set', 1, 'auto', 0, *CUT)
                data = self.result(process)
                self.assertEqual((process.returncode, data['success'], data['usb_eq_enabled']), (0, '1', '1'), process.stdout)
                self.assertEqual('usb_eq_waiting' in data, mode != 'idle')
        self.assertEqual(len(self.spawns()), 3)

    def test_failed_write_and_changed_device_leave_it_off(self):
        for mode, code in (('broken', 1), ('gone', 3)):
            with self.subTest(mode=mode):
                (self.envdir / 'native-mode').write_text(mode)
                process = self.run_backend('set', 1, 'auto', 0, *CUT)
                data = self.result(process)
                self.assertEqual((process.returncode, data['success'], data['usb_eq_enabled']), (1, '0', '0'), process.stdout)
        self.assertEqual(self.spawns(), [])

    def test_without_the_option_or_on_another_device_nothing_runs(self):
        for name, value in (('calibration-mask', '63'), ('configuration-mask', '3'), ('calibration-mask', '0'),
                            ('configuration-mask', 'unknown'), ('calibration-mask', ''),
                            ('profile', '0303'), ('profile', 'evo0708'), ('profile', 'unsupported')):
            with self.subTest(name=name, value=value):
                (self.envdir / 'calibration-mask').write_text('127'); (self.envdir / 'configuration-mask').write_text('7')
                (self.envdir / 'profile').write_text('0708')
                (self.envdir / name).write_text(value)
                process = self.run_backend('set', 1, 'auto', 0, *CUT)
                data = self.result(process)
                self.assertEqual((process.returncode, data['usb_eq_supported'], data['success']), (1, '0', '0'), process.stdout)
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.runtime.exists())
        (self.envdir / 'profile').write_text('0708'); (self.envdir / 'calibration-mask').write_text('63')
        self.assertIn('Apply and restart', self.result(self.run_backend('set', 1, 'auto', 0, *CUT))['error'])

    def test_off_is_taken_after_the_option_was_removed(self):
        self.run_backend('set', 1, 'auto', 0, *CUT)
        (self.envdir / 'calibration-mask').write_text('63'); (self.envdir / 'configuration-mask').write_text('3')
        process = self.run_backend('set', 0, 'auto', 0, *CUT)
        self.assertEqual(process.returncode, 1)
        self.assertEqual(self.config()['enabled'], '0')
        self.assertEqual(len(self.calls()), 1)

    def test_bad_arguments_are_refused_before_anything(self):
        for args in (['set', 1, 'auto', 0, *CUT[:9]], ['set', 2, 'auto', 0, *CUT], ['set', 1, 'auto', 0, *CUT[:9], '13'], ['set', 1, 'auto', 0, *CUT[:9], '-0'],
                     ['set', 1, 'auto', 0, *CUT[:9], '1;id'], ['worker', 'a b', 'c'], ['worker', 'a'], ['explode'], ['inspect', 'x'],
                     ['set', 1, *CUT], ['set', 1, 'peak', 0, *CUT], ['set', 1, 'manual', 1, *CUT], ['set', 1, 'manual', -49, *CUT],
                     ['set', 1, 'manual', '-0', *CUT], ['set', 1, 'auto', '-4;id', *CUT], ['set', 1, 'auto', '', *CUT]):
            process = self.run_backend(*args)
            self.assertEqual(process.returncode, 1, args)
        self.assertFalse(self.base.exists())

    def test_worker_writes_again_until_its_identity_is_replaced(self):
        self.run_backend('set', 1, 'auto', 0, *CUT)
        boot, token = self.spawns()[0].split()
        runtime_script = self.runtime / 'usb_system_eq.sh'
        # From the app's folder a worker is refused.
        self.assertEqual(self.run_backend('worker', boot, token).returncode, 1)
        # A stale identity stops at the first look, without a write.
        before = len(self.calls())
        self.assertEqual(self.run_backend('worker', boot, 'old-1', source=runtime_script).returncode, 0)
        self.assertEqual(len(self.calls()), before)
        # The right one writes, and stops once the helper says the device or its files changed.
        (self.envdir / 'native-mode').write_text('gone')
        self.assertEqual(self.run_backend('worker', boot, token, source=runtime_script).returncode, 0)
        self.assertEqual(self.calls()[before:], ['set auto 0 ' + ' '.join(CUT) + '|1'])
        # After a restart the old worker's boot no longer matches.
        (self.envdir / 'boot').write_text('boot-2'); (self.envdir / 'native-mode').write_text('ok')
        before = len(self.calls())
        self.assertEqual(self.run_backend('worker', boot, token, source=runtime_script).returncode, 0)
        self.assertEqual(len(self.calls()), before)

    def test_worker_ends_when_restore_or_remove_everything_took_the_option_away(self):
        self.run_backend('set', 1, 'auto', 0, *CUT)
        boot, token = self.spawns()[0].split()
        runtime_script = self.runtime / 'usb_system_eq.sh'
        before = len(self.calls())
        # "Restore" rewrites the app's saved choices without the option: the worker ends at its next
        # look, with headphones in and its own settings untouched, and writes nothing.
        (self.envdir / 'option').write_text('0')
        self.assertEqual(self.run_backend('worker', boot, token, source=runtime_script).returncode, 0)
        self.assertEqual(len(self.calls()), before)
        # The saved choices gone altogether ("Remove everything" before its restart): the same.
        (self.envdir / 'option').unlink()
        self.assertEqual(self.run_backend('worker', boot, token, source=runtime_script).returncode, 0)
        self.assertEqual(len(self.calls()), before)
        # It is asked in the cheap part, before the lock.
        tick = SOURCE.read_text().split('usb_worker_tick() {', 1)[1].split('\n}\n', 1)[0]
        self.assertLess(tick.index('[ "$(usb_eq_choice 2>/dev/null)" = 1 ] || return 1'), tick.index('try_operation_lock || return 2'))
        self.assertLess(tick.index('[ "$(usb_eq_choice 2>/dev/null)" = 1 ] || return 1'), tick.index('usb_card_present || return 0'))

    def test_boot_restore_switches_a_left_on_eq_back_on_once(self):
        self.run_backend('set', 1, 'auto', 0, *CUT)
        self.assertEqual(self.result(self.run_backend('boot-restore'))['usb_eq_boot_restore'], 'already_decided')
        (self.envdir / 'boot').write_text('boot-2')
        data = self.result(self.run_backend('boot-restore'))
        self.assertEqual((data['usb_eq_boot_restore'], data['usb_eq_enabled'], data['usb_eq_this_boot']), ('applied', '1', '1'))
        self.assertEqual(len(self.spawns()), 2)
        self.assertEqual(self.result(self.run_backend('boot-restore'))['usb_eq_boot_restore'], 'already_decided')
        self.run_backend('set', 0, 'auto', 0, *CUT)
        (self.envdir / 'boot').write_text('boot-3')
        self.assertEqual(self.result(self.run_backend('boot-restore'))['usb_eq_boot_restore'], 'nothing_saved')
        self.assertEqual(len(self.spawns()), 2)

    def test_a_changed_helper_is_never_run(self):
        self.run_backend('set', 1, 'auto', 0, *CUT)
        (self.payload / 'usb-eq-native').write_text(NATIVE + '# changed\n')
        before = len(self.calls())
        process = self.run_backend('set', 1, 'auto', 0, *CUT)
        self.assertEqual(process.returncode, 1)
        self.assertIn('checksum mismatch', process.stdout)
        self.assertEqual(len(self.calls()), before)
        helper = self.runtime / 'usb-eq-native'
        helper.write_text(NATIVE + '# changed in place\n')
        boot, token = self.spawns()[0].split()
        process = self.run_backend('worker', boot, self.config()['token'], source=self.runtime / 'usb_system_eq.sh')
        self.assertEqual(process.returncode, 1)
        self.assertEqual(len(self.calls()), before)

    def test_manual_level_is_saved_passed_on_and_alone_on_a_flat_curve(self):
        process = self.run_backend('set', 1, 'manual', -7, *CUT)
        data = self.result(process)
        self.assertEqual((process.returncode, data['usb_eq_mode'], data['usb_eq_level']), (0, 'manual', '-7'), process.stdout)
        self.assertEqual(self.calls()[-1], 'set manual -7 ' + ' '.join(CUT) + '|0')
        self.assertEqual((self.config()['mode'], self.config()['level']), ('manual', '-7'))
        boot, token = self.spawns()[-1].split()
        (self.envdir / 'native-mode').write_text('gone')
        self.run_backend('worker', boot, token, source=self.runtime / 'usb_system_eq.sh')
        self.assertEqual(self.calls()[-1], 'set manual -7 ' + ' '.join(CUT) + '|1')
        (self.envdir / 'native-mode').write_text('ok')
        # Flat with a manual level is a setting; flat at 0 dB, or flat on Auto, is nothing.
        self.run_backend('set', 1, 'manual', -6, *['0'] * 10)
        self.assertEqual(self.calls()[-1], 'set manual -6 ' + ' '.join(['0'] * 10) + '|0')
        self.run_backend('set', 1, 'manual', 0, *['0'] * 10)
        self.assertEqual(self.calls()[-1], 'off|1')
        self.run_backend('set', 1, 'auto', -6, *['0'] * 10)
        self.assertEqual(self.calls()[-1], 'off|1')
        # Settings saved by 0.12.8 / 0.12.9 have no level lines: automatic.
        config = self.runtime / 'config'
        self.run_backend('set', 1, 'auto', 0, *CUT)
        config.write_text(''.join(line + '\n' for line in config.read_text().splitlines() if not line.startswith(('mode=', 'level='))))
        config.chmod(0o600)
        data = self.result(self.run_backend('inspect'))
        self.assertEqual((data['usb_eq_mode'], data['usb_eq_level'], data['usb_eq_enabled']), ('auto', '0', '1'))
        config.write_text(config.read_text() + 'mode=manual\nlevel=3\n')
        self.assertEqual(self.run_backend('inspect').returncode, 1)

    def test_worker_with_nothing_plugged_in_takes_no_lock_reads_no_fingerprint_and_calls_nothing(self):
        self.run_backend('set', 1, 'auto', 0, *CUT)
        boot, token = self.spawns()[0].split()
        runtime_script = self.runtime / 'usb_system_eq.sh'
        text = runtime_script.read_text()
        # Three looks, then the test ends the worker; the lock and the fingerprints leave a mark.
        marked = text.replace('    try_operation_lock || return 2', '    printf lock >> "$TEST_ENV/marks"\n    try_operation_lock || return 2', 1)
        marked = marked.replace('usb_validate_runtime_assets; USB_WORKER_VERIFIED=1', 'printf fingerprints >> "$TEST_ENV/marks"; usb_validate_runtime_assets; USB_WORKER_VERIFIED=1', 1)
        marked = marked.replace('        usb_worker_tick; usb_tick_result=$?', '        usb_worker_tick; usb_tick_result=$?\n        printf x >> "$TEST_ENV/ticks"; [ "$(wc -c < "$TEST_ENV/ticks")" -lt 3 ] || return 0', 1)
        self.assertEqual(marked.count('TEST_ENV') - text.count('TEST_ENV'), 4)
        runtime_script.write_text(marked); runtime_script.chmod(0o700)
        (self.cards / 'card1/usbid').unlink()
        before = len(self.calls())
        self.assertEqual(self.run_backend('worker', boot, token, source=runtime_script).returncode, 0)
        self.assertEqual((self.envdir / 'ticks').read_text(), 'xxx')
        self.assertFalse((self.envdir / 'marks').exists())
        self.assertEqual(len(self.calls()), before)
        # The built-in sound card alone in the kernel's list is not a USB device; a USB line in it is one.
        (self.cards / 'cards').write_text(' 0 [kalamaqrdsndcar]: kalama-qrd-snd- - kalama-qrd-snd-card\n')
        (self.envdir / 'ticks').unlink(missing_ok=True)
        self.assertEqual(self.run_backend('worker', boot, token, source=runtime_script).returncode, 0)
        self.assertFalse((self.envdir / 'marks').exists())
        (self.cards / 'cards').write_text(' 1 [Audio          ]: USB-Audio - UGREEN CM721 USB Audio\n')
        (self.envdir / 'ticks').unlink(missing_ok=True)
        self.assertEqual(self.run_backend('worker', boot, token, source=runtime_script).returncode, 1)
        self.assertEqual((self.envdir / 'marks').read_text(), 'lockfingerprints')
        (self.cards / 'cards').unlink(); (self.envdir / 'marks').unlink()
        # Plugged in: the lock every look, the fingerprints once, the helper every look.
        (self.cards / 'card1/usbid').write_text('2972:0047\n'); (self.envdir / 'ticks').unlink(missing_ok=True)
        # (The marked copy no longer matches its fingerprint, which is what stops it at the first look.)
        process = self.run_backend('worker', boot, token, source=runtime_script)
        self.assertEqual(process.returncode, 1)
        self.assertEqual((self.envdir / 'marks').read_text(), 'lockfingerprints')
        self.assertEqual(len(self.calls()), before)

    def test_worker_fingerprints_once_and_writes_at_every_look_while_plugged_in(self):
        self.run_backend('set', 1, 'auto', 0, *CUT)
        boot, token = self.spawns()[0].split()
        text = SOURCE.read_text()
        self.assertEqual(text.count('usb_validate_runtime_assets; USB_WORKER_VERIFIED=1'), 1)
        self.assertIn('if [ "$USB_WORKER_VERIFIED" != 1 ]; then usb_validate_runtime_assets; USB_WORKER_VERIFIED=1; fi', text)
        tick = text.split('usb_worker_tick() {', 1)[1].split('\n}\n', 1)[0]
        # The cheap part comes before the lock, and the folder's own checks are in it.
        self.assertLess(tick.index('usb_check_runtime'), tick.index('usb_card_present || return 0'))
        self.assertLess(tick.index('usb_card_present || return 0'), tick.index('try_operation_lock'))
        self.assertLess(tick.index('try_operation_lock'), tick.index('usb_native set'))
        self.assertEqual(tick.count('usb_read_config'), 2)

    def test_no_function_of_the_status_report_is_asked(self):
        # 0.12.8 asked these three; they answer only inside the backend's full report (found on the DMG).
        text = SOURCE.read_text()
        for name in ('expander_status', 'exact_volume_status', 'usb_eq_status', 'USB_EQ_STATUS'):
            self.assertNotIn(name + '\n', text.replace('; ', '\n') + '\n', name)
            self.assertNotRegex(text, r'(^|[;&|]\s*|\s)' + name + r'\s*($|;)', name)

    def test_speakers_are_never_named(self):
        text = SOURCE.read_text()
        for forbidden in ('system-eq', 'system_eq.sh', 'SHARE', 'SENTINEL', 'settings put'):
            self.assertNotIn(forbidden, text.replace('usb_system_eq.sh', ''), forbidden)


if __name__ == '__main__':
    unittest.main()
