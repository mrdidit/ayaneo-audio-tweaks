"""Offline integration tests for the root EQ state machine, with mocked hardware."""
import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app/src/main/assets/payload/system_eq.sh'
BACKEND = (SOURCE.parent / 'dmgaudio.sh').read_text()
LOCK_HELPERS = 'release_lock() {' + BACKEND.split('release_lock() {', 1)[1].split('cleanup() {', 1)[0]
# The production ownership checks, with the mending of an owner file a power cut emptied.
OWNERSHIP = 'is_owned() {' + BACKEND.split('\nis_owned() {', 1)[1].split('is_root() {', 1)[0]
PREPARE_STATE = 'prepare_state() {' + BACKEND.split('prepare_state() {', 1)[1].split('valid_backup() {', 1)[0]

LIBRARY = r'''set -u
umask 077
PAYLOAD=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BASE=$TEST_BASE
STATE=$BASE/state
ROLLBACK=$BASE/apply-rollback
OWNER=dmg_audio_fix_v1
SHARE=share
SENTINEL=sentinel
STAGING=
DAEMON_SLEEP=
LOCKED=0
LOCK_FD_HELD=0
kv() { printf '%s=%s\n' "$1" "$2"; }
fail() { kv success 0; kv error "$*"; exit 1; }
read_value() { [ -f "$1" ] && cat "$1"; }
file_sha256() { sha256sum "$1" 2>/dev/null | awk '{print $1}'; }
''' + OWNERSHIP + r'''is_root() { return 0; }
# These tests run as an unprivileged host user. Only ownership is mocked;
# production permission, regular-file and symlink checks remain real.
stat() { if [ "$1:$2" = '-c:%u' ]; then printf '0\n'; else command stat "$@"; fi; }
boot_id() { cat "$TEST_ENV/boot"; }
setting() { cat "$TEST_ENV/$1"; }
support_check() {
  FIRMWARE_PROFILE=$(cat "$TEST_ENV/profile")
  SUPPORT_REASON='Mock unsupported firmware'
  [ "$FIRMWARE_PROFILE" != unsupported ]
}
''' + LOCK_HELPERS + PREPARE_STATE + r'''
cleanup() {
  release_lock
  [ -z "$STAGING" ] || rm -rf "$STAGING"
}
trap cleanup EXIT
'''

NATIVE = r'''#!/bin/sh
printf '%s|%s\n' "$*" "$(sed -n 's/^enabled=//p' "$TEST_BASE/system-eq/config" 2>/dev/null)" >> "$TEST_ENV/calls"
printf '%s\n' "${LD_LIBRARY_PATH-unset}" >> "$TEST_ENV/native-library-paths"
mode=$(cat "$TEST_ENV/native-mode")
if [ "$mode" = protocol ]; then
  cat "$TEST_ENV/native-response"
  exit "$(cat "$TEST_ENV/native-return-code")"
fi
printf 'eq_supported=1\neq_active_count=1\neq_paths=Ultra-low latency\n'
case "$mode" in pending|missing-pending|bad-pending|duplicate-pending) :;; *) printf 'eq_restore_pending_count=0\n';; esac
case "$mode" in
  pending) printf 'eq_status=waiting\neq_restore_pending_count=1\nsuccess=1\n';;
  missing-pending) printf 'eq_status=off\nsuccess=1\n';;
  bad-pending) printf 'eq_status=off\neq_restore_pending_count=-1\nsuccess=1\n';;
  duplicate-pending) printf 'eq_status=off\neq_restore_pending_count=0\neq_restore_pending_count=0\nsuccess=1\n';;
  partial) printf 'eq_status=partial\neq_unknown_count=1\nerror=Unrecognized active graph\nsuccess=0\n'; exit 1;;
  misleading) printf 'eq_status=partial\nsuccess=1\n'; exit 1;;
  malformed) printf 'eq_status=unknown\n'; exit 0;;
  idle) printf 'eq_status=waiting\neq_waiting_count=1\nsuccess=1\n';;
  apply-fails) case "$1" in
      --inspect) printf 'eq_status=checked\nsuccess=1\n';;
      *) printf 'eq_status=partial\neq_unknown_count=1\nerror=Unrecognized active graph\nsuccess=0\n'; exit 1;;
    esac;;
  *) printf 'eq_status=active\neq_changed_count=1\neq_unknown_count=0\nsuccess=1\n';;
esac
'''


class SystemEqBackendTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.payload = self.work / 'payload'
        self.payload.mkdir()
        (self.payload / 'config').mkdir()
        self.base = self.work / 'root-state'
        self.runtime = self.base / 'system-eq'
        self.envdir = self.work / 'mock-device'
        self.envdir.mkdir()
        for name, value in [('boot', 'boot-1'), ('share', '0'), ('sentinel', '0'),
                            ('profile', 'evo0708'), ('native-mode', 'ok')]:
            (self.envdir / name).write_text(value)
        self.env = {**os.environ, 'TEST_BASE': str(self.base), 'TEST_ENV': str(self.envdir)}
        script = SOURCE.read_text()
        # Record background launch without starting a real Android shell.
        spawn = 'nohup /system/bin/sh "$EQ_RUNTIME/system_eq.sh" worker "$EQ_BOOT" "$EQ_TOKEN" </dev/null >/dev/null 2>&1 9>&- &'
        self.assertIn(spawn, script)
        self.script = script.replace(spawn, 'printf "%s %s\\n" "$EQ_BOOT" "$EQ_TOKEN" >> "$TEST_ENV/spawns"')
        (self.payload / 'system_eq.sh').write_text(self.script)
        (self.payload / 'dmgaudio.sh').write_text(LIBRARY)
        (self.payload / 'factory_dsp_profiles.sh').write_text('# Mock profile hash map\n')
        (self.payload / 'system-eq-native').write_text(NATIVE)
        (self.payload / 'config/audio_policy_volumes.original.xml').write_text('<volumes/>')
        self.manifest()

    def manifest(self):
        names = ['system_eq.sh', 'dmgaudio.sh', 'factory_dsp_profiles.sh', 'system-eq-native',
                 'config/audio_policy_volumes.original.xml']
        (self.payload / 'SHA256SUMS').write_text(''.join(
            hashlib.sha256((self.payload / name).read_bytes()).hexdigest() + '  ' + name + '\n'
            for name in names))

    def run_backend(self, *args, source=None):
        return subprocess.run(['sh', str(source or self.payload / 'system_eq.sh'), *map(str, args)],
                              env=self.env, capture_output=True, text=True)

    def result(self, process):
        return dict(line.split('=', 1) for line in process.stdout.splitlines() if '=' in line)

    def calls(self):
        path = self.envdir / 'calls'
        return path.read_text().splitlines() if path.exists() else []

    def unsupported_response(self, **changes):
        fields = dict(eq_supported='1', eq_active_count='0', eq_changed_count='0',
                      eq_unknown_count='1', eq_modified_count='0', eq_pilot_active='0',
                      eq_restore_pending_count='0', eq_status='unsupported_active_route',
                      error='unsupported_active_speaker_route', success='0')
        fields.update(changes)
        return ''.join(f'{key}={value}\n' for key, value in fields.items())

    def native_response(self, output, return_code=7):
        (self.envdir / 'native-mode').write_text('protocol')
        (self.envdir / 'native-response').write_text(output)
        (self.envdir / 'native-return-code').write_text(str(return_code))

    def on(self, gains=(2, 0, -1, 0, 1)):
        result = self.run_backend('set', 1, *gains)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def on_v2(self, mode='auto', preamp=0, gains=(12, -12, 1, -1, 2, -2, 3, -3, 0, 4)):
        result = self.run_backend('set-v2', 1, mode, preamp, *gains)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def tick(self, boot=None, token=None, misses=None):
        state = dict(line.split('=', 1) for line in (self.runtime / 'config').read_text().splitlines())
        wrapper = self.script.split('eq_command=${1:-inspect}', 1)[0]
        # The worker counts clean misses across ticks; one test process is one tick.
        if misses is not None:
            wrapper += '\nEQ_WORKER_MISSES=' + str(misses)
        wrapper += '\nEQ_WORKER_BOOT=' + shlex.quote(boot or state['boot'])
        wrapper += '\nEQ_WORKER_TOKEN=' + shlex.quote(token or state['token'])
        wrapper += '\neq_worker_tick; code=$?; eq_report_state; exit "$code"\n'
        path = self.payload / 'test-tick.sh'
        path.write_text(wrapper)
        return self.run_backend(source=path)

    def run_global_stop(self):
        source = (SOURCE.parent / 'dmgaudio.sh').read_text()
        function = source.split('stop_live_speaker_eq() {', 1)[1].split(
            '[ "${DMG_AUDIO_LIBRARY_ONLY:-0}" != 1 ] || return 0', 1)[0]
        function = 'stop_live_speaker_eq() {' + function
        function = function.replace('/system/bin/sh "$live_eq/system_eq.sh" stop',
                                    'sh "$live_eq/system_eq.sh" stop')
        # Retain real mode/symlink checks and launched backend; map only the
        # unprivileged test owner's UID to the root ownership production requires.
        stat_mock = r'''stat() {
          case "$1:$2" in
            -c:%u) printf '0\n';;
            -c:%u:%a) printf '0:%s\n' "$(command stat -c %a "$3")";;
            *) command stat "$@";;
          esac
        }
'''
        wrapper = self.payload / 'test-global-stop.sh'
        wrapper.write_text(LIBRARY + '\n' + stat_mock + '\n' + function +
                           '\nstop_live_speaker_eq\nprintf "global_restore_may_continue=1\\n"\n')
        return self.run_backend(source=wrapper)

    def test_inspection_stages_verified_assets_without_starting_worker_or_audio(self):
        process = self.run_backend('inspect')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.calls(), ['--inspect|'])
        self.assertFalse((self.envdir / 'spawns').exists())
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_layout'], 'ten')
        self.assertEqual(self.result(process)['eq_gains'], ','.join(['0'] * 10))
        self.assertEqual(self.result(process)['eq_headroom_mode'], 'auto')
        self.assertEqual(self.result(process)['eq_preamp_half_db'], '0')
        self.assertFalse((self.runtime / 'config').exists())
        self.assertEqual((self.runtime / 'audio_policy_volumes.original.xml').read_text(), '<volumes/>')

    def test_runtime_owner_file_emptied_by_a_power_cut_is_written_again_and_no_other(self):
        self.on()
        owner = self.runtime / 'owner'
        expected = owner.read_text()
        owner.write_text('')
        process = self.run_backend('inspect')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(owner.read_text(), expected)
        for wrong in ('someone_else\n', ' \n'):
            with self.subTest(owner=wrong):
                owner.write_text(wrong)
                before = self.calls()
                process = self.run_backend('inspect')
                self.assertNotEqual(process.returncode, 0)
                self.assertIn('Unrecognized or unprotected speaker EQ runtime', process.stdout)
                self.assertEqual(owner.read_text(), wrong)
                self.assertEqual(self.calls(), before)
        owner.unlink()
        process = self.run_backend('inspect')
        self.assertNotEqual(process.returncode, 0)
        self.assertIn('Unrecognized or unprotected speaker EQ runtime', process.stdout)
        self.assertFalse(owner.exists())

    def test_legacy_inspection_preserves_exact_config_and_worker_request(self):
        self.on((4, 4, -2, -2, -2))
        original = (self.runtime / 'config').read_bytes()
        spawns = (self.envdir / 'spawns').read_bytes()
        process = self.run_backend('inspect')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        result = self.result(process)
        self.assertEqual(result['eq_layout'], 'legacy5')
        self.assertEqual(result['eq_enabled'], '1')
        self.assertEqual(result['eq_gains'], '4,4,-2,-2,-2')
        self.assertEqual(result['eq_headroom_mode'], 'auto')
        self.assertEqual(result['eq_preamp_half_db'], '0')
        self.assertEqual((self.runtime / 'config').read_bytes(), original)
        self.assertEqual((self.envdir / 'spawns').read_bytes(), spawns)
        self.assertEqual(self.calls()[-1], '--inspect|1')
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], '--apply 4 4 -2 -2 -2|1')
        self.assertEqual((self.runtime / 'config').read_bytes(), original)

    def test_explicit_v2_replaces_legacy_request_and_invalidates_old_worker(self):
        self.on((4, 4, -2, -2, -2))
        old = dict(line.split('=', 1) for line in (self.runtime / 'config').read_text().splitlines())
        journal = self.runtime / 'journal.bin'
        journal.write_bytes(b'old five-band and paused-route ownership')
        journal.chmod(0o600)
        process = self.on_v2('manual', -17)
        result = self.result(process)
        self.assertEqual(result['eq_layout'], 'ten')
        self.assertEqual(result['eq_headroom_mode'], 'manual')
        self.assertEqual(result['eq_preamp_half_db'], '-17')
        self.assertEqual(result['eq_gains'], '12,-12,1,-1,2,-2,3,-3,0,4')
        self.assertEqual(self.calls()[-1], '--apply-v2 manual -17 12 -12 1 -1 2 -2 3 -3 0 4|0')
        self.assertEqual(journal.read_bytes(), b'old five-band and paused-route ownership')
        self.assertTrue((self.runtime / 'config').read_text().startswith('version=2\n'))
        before = self.calls()
        self.assertEqual(self.tick(token=old['token']).returncode, 1)
        self.assertEqual(self.calls(), before)
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], '--apply-v2 manual -17 12 -12 1 -1 2 -2 3 -3 0 4|1')

    def test_v2_auto_preserves_manual_draft_and_flat_manual_attenuation(self):
        process = self.on_v2('auto', -15)
        self.assertEqual(self.result(process)['eq_preamp_half_db'], '-15')
        self.assertEqual(self.calls()[-1], '--apply-v2 auto -15 12 -12 1 -1 2 -2 3 -3 0 4|0')
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], '--apply-v2 auto -15 12 -12 1 -1 2 -2 3 -3 0 4|1')
        self.on_v2('manual', -1, (0,) * 10)
        self.assertEqual(self.calls()[-1], '--apply-v2 manual -1 0 0 0 0 0 0 0 0 0 0|0')

    def test_v2_restart_keeps_draft_without_reenable_or_format_conversion(self):
        self.on_v2('manual', -48)
        original = (self.runtime / 'config').read_bytes()
        spawns = (self.envdir / 'spawns').read_bytes()
        (self.envdir / 'boot').write_text('boot-2')
        process = self.run_backend('inspect')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        result = self.result(process)
        self.assertEqual(result['eq_enabled'], '0')
        self.assertEqual(result['eq_layout'], 'ten')
        self.assertEqual(result['eq_headroom_mode'], 'manual')
        self.assertEqual(result['eq_preamp_half_db'], '-48')
        self.assertEqual(result['eq_gains'], '12,-12,1,-1,2,-2,3,-3,0,4')
        self.assertEqual((self.runtime / 'config').read_bytes(), original)
        self.assertEqual((self.envdir / 'spawns').read_bytes(), spawns)
        self.assertEqual(self.tick(boot='boot-1').returncode, 1)

    def test_v2_off_and_stop_restore_without_applying_or_discarding_draft(self):
        self.on_v2('manual', -23)
        (self.envdir / 'native-mode').write_text('pending')
        process = self.run_backend('set-v2', 0, 'manual', -23, 12, -12, 1, -1, 2, -2, 3, -3, 0, 4)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.calls()[-1], '--restore|0')
        self.assertEqual(self.result(process)['eq_restore_waiting'], '1')
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], '--restore|0')
        (self.envdir / 'native-mode').write_text('ok')
        process = self.run_backend('stop')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        result = self.result(process)
        self.assertEqual(result['eq_layout'], 'ten')
        self.assertEqual(result['eq_gains'], '12,-12,1,-1,2,-2,3,-3,0,4')
        self.assertEqual(result['eq_headroom_mode'], 'manual')
        self.assertEqual(result['eq_preamp_half_db'], '-23')
        self.assertEqual(result['eq_restore_required'], '0')
        self.assertEqual(self.calls()[-1], '--restore|0')

    def miss_response(self, status, error, **changes):
        fields = dict(eq_supported='1', eq_active_count='1', eq_changed_count='0', eq_waiting_count='0',
                      eq_unknown_count='0', eq_modified_count='0', eq_pilot_active='0',
                      eq_restore_pending_count='0', eq_status=status, error=error, success='0')
        fields.update(changes)
        return ''.join(f'{key}={value}\n' for key, value in fields.items())

    def config(self):
        return dict(line.split('=', 1) for line in (self.runtime / 'config').read_text().splitlines())

    def test_worker_keeps_eq_on_when_playback_changes_before_any_write(self):
        # A path that starts or stops while the helper looks is not a reason to switch the EQ off.
        for code, status, error in [(5, 'waiting_for_stable_route', 'discovery_failed'),
                                    (5, 'waiting_for_stable_route', 'identity_or_maps'),
                                    (7, 'partial_or_blocked', 'parameter_read_or_route_changed'),
                                    (7, 'partial_or_blocked', 'prewrite_state_changed')]:
            with self.subTest(error=error):
                (self.envdir / 'native-mode').write_text('ok')
                self.on()
                token = self.config()['token']
                self.native_response(self.miss_response(status, error), code)
                process = self.tick()
                self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
                self.assertEqual(self.config()['enabled'], '1')
                self.assertEqual(self.config()['restore_required'], '0')
                self.assertEqual(self.config()['token'], token)
                # The next tick makes the same request again and carries on as usual.
                (self.envdir / 'native-mode').write_text('ok')
                self.assertEqual(self.tick(misses=1).returncode, 0)
                self.assertEqual(self.calls()[-1], '--apply 2 0 -1 0 1|1')
                self.assertEqual(self.config()['enabled'], '1')

    def test_worker_gives_up_when_playback_never_settles(self):
        self.on()
        self.native_response(self.miss_response('waiting_for_stable_route', 'discovery_failed'), 5)
        self.assertEqual(self.tick(misses=3).returncode, 0)
        self.assertEqual(self.config()['enabled'], '1')
        process = self.tick(misses=4)
        self.assertEqual(process.returncode, 1)
        self.assertEqual(self.config()['enabled'], '0')
        self.assertEqual(self.config()['restore_required'], '1')
        before = self.calls()
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.calls(), before)

    def test_worker_still_stops_at_once_for_anything_but_a_clean_miss(self):
        cases = [
            # A route was written to in the same run.
            (7, self.miss_response('partial_or_blocked', 'parameter_read_or_route_changed', eq_changed_count='1')),
            # Failures after the write-ahead, and what they answer afterwards.
            (7, self.miss_response('partial_or_blocked', 'transition_prewrite_changed')),
            (7, self.miss_response('partial_or_blocked', 'set_or_readback_failed', eq_changed_count='1')),
            (7, self.miss_response('partial_or_blocked', 'previous_transaction_failed_use_off_to_restore')),
            (7, self.miss_response('partial_or_blocked', 'unknown_parameter_state', eq_unknown_count='1')),
            # Not about playback at all.
            (4, self.miss_response('blocked', 'journal_or_lock_unavailable')),
            (5, self.miss_response('waiting_for_stable_route', 'process_memory_unavailable')),
            (3, self.miss_response('unsupported', 'unsupported_profile_or_libraries', eq_supported='0')),
            # The exit code and the text must agree, and each field must appear once.
            (7, self.miss_response('waiting_for_stable_route', 'discovery_failed')),
            (5, self.miss_response('partial_or_blocked', 'parameter_read_or_route_changed')),
            (5, self.miss_response('waiting_for_stable_route', 'discovery_failed') + 'error=discovery_failed\n'),
            (5, self.miss_response('waiting_for_stable_route', 'discovery_failed', success='1')),
        ]
        for code, response in cases:
            with self.subTest(code=code, response=response):
                (self.envdir / 'native-mode').write_text('ok')
                self.on()
                self.native_response(response, code)
                self.assertEqual(self.tick().returncode, 1)
                self.assertEqual(self.config()['enabled'], '0')
                self.assertEqual(self.config()['restore_required'], '1')

    def test_worker_keeps_why_it_stopped_and_nothing_else_changes(self):
        # 0.12.12: proof for a stop seen on the DMG (2026-12-26). Only the worker's two give-ups write it.
        kept = self.runtime.parent / 'speaker-eq-last-stop.txt'
        self.on()
        self.assertFalse(kept.exists())
        response = self.miss_response('partial_or_blocked', 'parameter_read_or_route_changed', eq_changed_count='1')
        self.native_response(response, 7)
        self.assertEqual(self.tick(misses=2).returncode, 1)
        self.assertEqual(self.config()['enabled'], '0')
        self.assertEqual(self.config()['restore_required'], '1')
        text = kept.read_text()
        self.assertRegex(text, r'\Atime=\d+\nreason=helper\nmisses=2\nexit=7\n')
        self.assertTrue(text.endswith(response), text)
        self.assertEqual(kept.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.runtime.parent / 'speaker-eq-last-stop.new').exists())
        # Not inside the runtime folder: every build's check there refuses a file it does not know.
        self.assertEqual(sorted(e.name for e in self.runtime.iterdir() if 'last-stop' in e.name), [])
        # A clean miss that is taken again keeps nothing new, and neither does a round that went well.
        (self.envdir / 'native-mode').write_text('ok')
        self.on()
        self.native_response(self.miss_response('waiting_for_stable_route', 'discovery_failed'), 5)
        self.assertEqual(self.tick().returncode, 0)
        (self.envdir / 'native-mode').write_text('ok')
        self.assertEqual(self.tick(misses=1).returncode, 0)
        self.assertEqual(kept.read_text(), text)
        # A long answer is cut at 4 KiB, and a link in its place is left alone.
        self.native_response(response + 'x' * 9000 + '\n', 7)
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(kept.stat().st_size, 4096)
        (self.envdir / 'native-mode').write_text('ok')
        self.on()
        kept.unlink()
        target = self.envdir / 'elsewhere'
        target.write_text('mine')
        kept.symlink_to(target)
        self.native_response(response, 7)
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.config()['restore_required'], '1')
        self.assertEqual(target.read_text(), 'mine')
        kept.unlink()
        script = self.script
        self.assertEqual(script.count('eq_keep_stop '), 2)
        self.assertEqual(script.count('"$BASE/speaker-eq-last-stop.'), 6)
        self.assertNotIn('$EQ_RUNTIME/last-stop', script)

    def test_a_request_from_the_app_that_misses_is_still_reported_as_failed(self):
        # Only the worker repeats a request by itself; the app shows the miss and keeps the draft.
        self.native_response(self.miss_response('waiting_for_stable_route', 'discovery_failed'), 5)
        process = self.run_backend('set-v2', 1, 'manual', -3, 1, 2, 3, 4, 5, 6, -1, -2, -3, -4)
        self.assertNotEqual(process.returncode, 0)
        result = self.result(process)
        self.assertEqual(result['success'], '0')
        self.assertEqual(result['eq_enabled'], '0')
        self.assertEqual(result['error'], 'discovery_failed')
        self.assertFalse((self.envdir / 'spawns').exists())

    def test_v2_partial_failure_retains_request_but_blocks_worker_retries(self):
        (self.envdir / 'native-mode').write_text('partial')
        process = self.run_backend('set-v2', 1, 'manual', -3, 1, 2, 3, 4, 5, 6, -1, -2, -3, -4)
        self.assertNotEqual(process.returncode, 0)
        result = self.result(process)
        self.assertEqual(result['eq_enabled'], '0')
        self.assertEqual(result['eq_restore_required'], '1')
        self.assertEqual(result['eq_layout'], 'ten')
        self.assertEqual(result['eq_preamp_half_db'], '-3')
        before = self.calls()
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.calls(), before)
        self.assertFalse((self.envdir / 'spawns').exists())

    def test_legacy_set_remains_explicitly_supported_after_v2(self):
        self.on_v2()
        process = self.on((-6, -3, 0, 3, 6))
        self.assertEqual(self.result(process)['eq_layout'], 'legacy5')
        self.assertEqual(self.result(process)['eq_preamp_half_db'], '0')
        self.assertEqual(self.calls()[-1], '--apply -6 -3 0 3 6|0')
        self.assertTrue((self.runtime / 'config').read_text().startswith('version=1\n'))

    def test_v2_invalid_cli_never_executes_or_stages(self):
        valid = ['set-v2', '1', 'auto', '0', *(['0'] * 10)]
        cases = [valid[:-1], valid + ['0']]
        for index, values in [(1, ['2', '01']), (2, ['AUTO', 'other', '$(touch x)']),
                              (3, ['1', '-49', '-0', '-01', '0.5'])]:
            for value in values:
                candidate = valid.copy(); candidate[index] = value; cases.append(candidate)
        for index in range(4, 14):
            for value in ['13', '-13', '+1', '01', '-0', '0.5', '$(touch x)']:
                candidate = valid.copy(); candidate[index] = value; cases.append(candidate)
        for args in cases:
            with self.subTest(args=args):
                self.assertNotEqual(self.run_backend(*args).returncode, 0)
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.base.exists())

    def test_v2_noncanonical_config_is_rejected_without_native(self):
        self.on_v2('manual', -17)
        path = self.runtime / 'config'
        original = path.read_text()
        cases = [original + 'headroom_mode=auto\n', original.replace('version=2', 'version=3'),
                 original.replace('preamp_half_db=-17', 'preamp_half_db=-017'),
                 original.replace('headroom_mode=manual', 'headroom_mode=other'),
                 original.replace('gains=12 -12', 'gains=012 -12'),
                 original.replace(' 0 4\n', ' 0\n'),
                 original.replace('preamp_half_db=-17\n', '')]
        before = self.calls()
        for text in cases:
            path.write_text(text)
            self.assertNotEqual(self.run_backend('inspect').returncode, 0)
        self.assertEqual(self.calls(), before)

    def test_v2_unsupported_off_invalidates_worker_without_native(self):
        self.on_v2('manual', -17)
        (self.envdir / 'profile').write_text('unsupported')
        before = self.calls()
        process = self.run_backend('set-v2', 0, 'manual', -17, *([0] * 10))
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_restore_required'], '1')
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.calls(), before)

    def test_fixed_vendor_library_path_is_used_for_every_native_invocation(self):
        # Ignore inherited app/shell search paths; the confirmed vendor and VNDK
        # directories are required by libagmclient and its AGMIPC dependency.
        self.env['LD_LIBRARY_PATH'] = '/untrusted/inherited/path'
        self.assertEqual(self.run_backend('inspect').returncode, 0)
        self.on()
        self.assertEqual(self.tick().returncode, 0)
        (self.envdir / 'native-mode').write_text('pending')
        self.assertEqual(self.run_backend('set', 0, 0, 0, 0, 0, 0).returncode, 0)
        self.assertEqual(self.tick().returncode, 0)
        paths = (self.envdir / 'native-library-paths').read_text().splitlines()
        self.assertEqual(len(paths), 5)
        self.assertEqual(set(paths), {
            '/vendor/lib64:/apex/com.android.vndk.v33/lib64:/system/lib64'})

    def test_enable_is_boot_bound_and_passes_exact_gains(self):
        result = self.result(self.on())
        self.assertEqual(result['eq_enabled'], '1')
        self.assertEqual(result['eq_gains'], '2,0,-1,0,1')
        self.assertEqual(result['eq_restore_required'], '0')
        self.assertEqual(self.calls(), ['--apply 2 0 -1 0 1|0'])
        self.assertEqual(len((self.envdir / 'spawns').read_text().splitlines()), 1)

    def test_restart_retains_gains_but_never_reenables_or_spawns(self):
        self.on()
        (self.envdir / 'boot').write_text('boot-2')
        process = self.run_backend('inspect')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_gains'], '2,0,-1,0,1')
        self.assertEqual(len((self.envdir / 'spawns').read_text().splitlines()), 1)
        self.assertEqual(self.tick(boot='boot-1').returncode, 1)

    def test_dmg_0708_0303_and_evo_0708_allow_inspect_and_ten_band_enable(self):
        for profile in ['0708', '0303', 'evo0708']:
            with self.subTest(profile=profile):
                (self.envdir / 'profile').write_text(profile)
                process = self.run_backend('inspect')
                self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
                self.assertEqual(self.result(process)['eq_supported'], '1')
                self.assertTrue(self.calls()[-1].startswith('--inspect|'))
                process = self.on_v2(mode='manual', preamp=-7)
                self.assertEqual(self.result(process)['eq_enabled'], '1')
                self.assertEqual(self.calls()[-1], '--apply-v2 manual -7 12 -12 1 -1 2 -2 3 -3 0 4|0')

    def test_unsupported_profile_never_executes_or_stages_native(self):
        for profile in ['unsupported', 'unknown', 'dmg0708', 'dmg0303', 'evo0303', '0708-extra', '0303-extra']:
            for args in [('inspect',), ('set', 1, 0, 0, 0, 0, 0),
                         ('set-v2', 1, 'manual', 0, *([0] * 10))]:
                with self.subTest(profile=profile, command=args[0]):
                    (self.envdir / 'profile').write_text(profile)
                    process = self.run_backend(*args)
                    self.assertNotEqual(process.returncode, 0)
                    self.assertEqual(self.result(process)['eq_supported'], '0')
                    self.assertEqual(self.calls(), [])
                    self.assertFalse(self.runtime.exists())
                    self.assertFalse((self.envdir / 'spawns').exists())

    def test_unsupported_firmware_worker_rejection_retains_recovery_without_native_call(self):
        (self.envdir / 'profile').write_text('0708')
        self.on_v2()
        journal = self.runtime / 'journal.bin'
        journal.write_bytes(b'baseline journal')
        journal.chmod(0o600)
        before = self.calls()
        (self.envdir / 'profile').write_text('unsupported')
        process = self.tick()
        self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_restore_required'], '1')
        self.assertEqual(self.calls(), before)
        self.assertEqual(journal.read_bytes(), b'baseline journal')

    def test_both_aya_settings_must_be_off_before_enable(self):
        for name in ['share', 'sentinel']:
            (self.envdir / name).write_text('1')
            process = self.run_backend('set', 1, 0, 0, 0, 0, 0)
            self.assertIn('Disable Ayaneo Equalizer', process.stdout)
            self.assertEqual(self.calls(), [])
            (self.envdir / name).write_text('0')

    def test_invalid_gains_and_extra_arguments_never_execute(self):
        cases = [('set', 1, 7, 0, 0, 0, 0), ('set', 1, '$(touch x)', 0, 0, 0, 0),
                 ('set', 1, '+1', 0, 0, 0, 0), ('set', 1, '01', 0, 0, 0, 0),
                 ('set', 2, 0, 0, 0, 0, 0), ('inspect', 'extra')]
        for args in cases:
            self.assertNotEqual(self.run_backend(*args).returncode, 0)
        self.assertEqual(self.calls(), [])

    def test_off_invalidates_worker_before_failed_restore_and_retains_journal(self):
        self.on()
        journal = self.runtime / 'journal.bin'
        journal.write_bytes(b'baseline journal')
        journal.chmod(0o600)
        (self.envdir / 'native-mode').write_text('partial')
        process = self.run_backend('set', 0, 2, 0, -1, 0, 1)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(self.calls()[-1], '--restore|0')
        self.assertEqual(self.result(process)['success'], '0')
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_restore_required'], '1')
        self.assertEqual(journal.read_bytes(), b'baseline journal')
        before = self.calls()
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.calls(), before)

    def test_native_exit_failure_or_missing_success_cannot_be_hidden(self):
        for mode in ['partial', 'misleading', 'malformed']:
            (self.envdir / 'native-mode').write_text(mode)
            process = self.run_backend('set', 1, 1, 0, 0, 0, 0)
            self.assertNotEqual(process.returncode, 0, mode)
            self.assertEqual(self.result(process)['success'], '0')
            self.assertEqual(self.result(process)['eq_restore_required'], '1')
        self.assertFalse((self.envdir / 'spawns').exists())

    def test_missing_malformed_or_duplicate_pending_count_cannot_certify_off(self):
        self.on()
        for mode in ['missing-pending', 'bad-pending', 'duplicate-pending']:
            (self.envdir / 'native-mode').write_text(mode)
            process = self.run_backend('set', 0, 0, 0, 0, 0, 0)
            self.assertNotEqual(process.returncode, 0, mode)
            self.assertEqual(self.result(process)['success'], '0')
            self.assertEqual(self.result(process)['eq_restore_required'], '1')
            self.assertEqual(self.result(process)['eq_restore_waiting'], '0')

    def test_worker_waits_for_new_graph_and_stops_after_partial_failure(self):
        (self.envdir / 'native-mode').write_text('idle')
        self.on()
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], '--apply 2 0 -1 0 1|1')
        (self.envdir / 'native-mode').write_text('partial')
        self.assertEqual(self.tick().returncode, 1)
        before = self.calls()
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(before, self.calls())

    def test_unsupported_only_enable_rejects_without_recovery_or_worker(self):
        self.native_response(self.unsupported_response())
        result = self.run_backend('set-v2', 1, 'manual', -4, *([2] * 10))
        self.assertNotEqual(result.returncode, 0)
        data = self.result(result)
        self.assertEqual(data['eq_status'], 'unsupported_active_route')
        self.assertEqual(data['eq_enabled'], '0')
        self.assertEqual(data['eq_restore_required'], '0')
        self.assertEqual(data['eq_restore_waiting'], '0')
        self.assertEqual(data['eq_no_owned_changes'], '1')
        self.assertEqual(data['eq_gains'], ','.join(['2'] * 10))
        self.assertFalse((self.envdir / 'spawns').exists())
        self.assertIn('restore_required=0\n', (self.runtime / 'config').read_text())

    def test_unsupported_only_worker_stops_without_spurious_restore_requirement(self):
        self.on()
        self.native_response(self.unsupported_response())
        result = self.tick()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.result(result)['eq_enabled'], '0')
        self.assertEqual(self.result(result)['eq_restore_required'], '0')
        before = self.calls()
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.calls(), before)

    def test_unsupported_only_inspect_dismisses_stale_warning_without_writing_config(self):
        self.on()
        (self.envdir / 'native-mode').write_text('partial')
        self.run_backend('set', 1, 2, 0, -1, 0, 1)
        config = (self.runtime / 'config').read_bytes()
        self.assertIn(b'restore_required=1\n', config)
        self.native_response(self.unsupported_response())
        result = self.run_backend('inspect')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.result(result)['eq_restore_required'], '0')
        self.assertEqual((self.runtime / 'config').read_bytes(), config)

    def test_unsupported_only_stop_succeeds_when_there_is_nothing_owned_to_restore(self):
        self.on()
        self.native_response(self.unsupported_response())
        result = self.run_backend('stop')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = self.result(result)
        self.assertEqual(data['success'], '1')
        self.assertEqual(data['eq_enabled'], '0')
        self.assertEqual(data['eq_restore_required'], '0')
        self.assertEqual(data['eq_no_owned_changes'], '1')
        self.assertEqual(data['eq_status'], 'unsupported_active_route')
        self.assertEqual(data['error'], 'unsupported_active_speaker_route')
        self.assertEqual(self.calls()[-1], '--restore|0')
        result = self.run_global_stop()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.result(result)['global_restore_may_continue'], '1')

    def test_unsupported_restore_with_owned_or_uncertain_state_still_blocks_global_stop(self):
        self.on()
        for response in (self.unsupported_response(eq_restore_pending_count='1'),
                         self.unsupported_response(eq_modified_count='1'),
                         self.unsupported_response(eq_active_count='1'),
                         self.unsupported_response() + 'eq_changed_count=0\n', ''):
            with self.subTest(response=response):
                self.native_response(response)
                result = self.run_global_stop()
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('global_restore_may_continue', self.result(result))
                self.assertEqual(self.result(result)['eq_restore_required'], '1')
                self.assertEqual(self.result(result)['eq_no_owned_changes'], '0')

    def test_uncertain_or_owned_native_results_keep_recovery_required(self):
        baseline = self.unsupported_response()
        variants = [('', 7), (baseline, 1), (baseline, 124),
                    (self.unsupported_response(eq_status='partial_or_blocked'), 7),
                    (self.unsupported_response(error='set_or_readback_failed'), 7)]
        for field in ('eq_active_count', 'eq_changed_count', 'eq_modified_count',
                      'eq_pilot_active', 'eq_restore_pending_count'):
            for value in ('1', '-1', '0x0', ''):
                variants.append((self.unsupported_response(**{field: value}), 7))
            variants.append((baseline.replace(f'{field}=0\n', ''), 7))
            variants.append((baseline + f'{field}=0\n', 7))
        for index, (output, code) in enumerate(variants):
            with self.subTest(index=index, return_code=code):
                self.native_response(output, code)
                result = self.run_backend('set-v2', 1, 'manual', -4, *([2] * 10))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.result(result)['eq_restore_required'], '1')
                self.assertIn('restore_required=1\n', (self.runtime / 'config').read_text())
                self.assertFalse((self.envdir / 'spawns').exists())

    def test_old_worker_token_cannot_apply(self):
        self.on()
        before = self.calls()
        self.assertEqual(self.tick(token='outdated-token').returncode, 1)
        self.assertEqual(before, self.calls())

    def test_aya_reenabled_stops_worker_without_changing_aya(self):
        self.on()
        (self.envdir / 'share').write_text('1')
        before = self.calls()
        result = self.tick()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.result(result)['eq_restore_required'], '1')
        self.assertEqual(before, self.calls())
        self.assertEqual((self.envdir / 'share').read_text(), '1')

    def test_asset_tampering_symlinks_and_unknown_runtime_entries_fail_closed(self):
        self.assertEqual(self.run_backend('inspect').returncode, 0)
        (self.runtime / 'surprise').write_text('x')
        (self.runtime / 'surprise').chmod(0o600)
        before = self.calls()
        self.assertNotEqual(self.run_backend('inspect').returncode, 0)
        (self.runtime / 'surprise').unlink()
        (self.runtime / 'config').symlink_to(self.work / 'victim')
        self.assertNotEqual(self.run_backend('inspect').returncode, 0)
        (self.runtime / 'config').unlink()
        (self.payload / 'system-eq-native').write_text(NATIVE + '\n# changed')
        self.assertNotEqual(self.run_backend('inspect').returncode, 0)
        self.assertEqual(before, self.calls())

    def test_guard_symlink_is_rejected_before_lock_open(self):
        self.run_backend('inspect')
        (self.base / 'operation.guard').unlink()
        victim = self.work / 'victim'
        victim.write_text('untouched')
        (self.base / 'operation.guard').symlink_to(victim)
        self.assertNotEqual(self.run_backend('inspect').returncode, 0)
        self.assertEqual(victim.read_text(), 'untouched')

    def test_noncanonical_settings_are_not_executed(self):
        self.on()
        path = self.runtime / 'config'
        path.write_text(path.read_text() + 'enabled=1\n')
        before = self.calls()
        self.assertNotEqual(self.run_backend('inspect').returncode, 0)
        self.assertEqual(before, self.calls())

    def test_stop_without_runtime_is_harmless_and_stop_preserves_gains(self):
        self.assertEqual(self.run_backend('stop').returncode, 0)
        self.assertFalse(self.base.exists())
        self.on()
        result = self.run_backend('stop')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.result(result)['eq_enabled'], '0')
        self.assertEqual(self.result(result)['eq_gains'], '2,0,-1,0,1')
        self.assertEqual(self.calls()[-1], '--restore|0')

    def test_runtime_asset_hash_is_checked_by_worker(self):
        self.on()
        with (self.runtime / 'system-eq-native').open('a') as stream:
            stream.write('\n# corrupted')
        before = self.calls()
        self.assertNotEqual(self.tick().returncode, 0)
        self.assertEqual(before, self.calls())

    def test_off_pending_route_worker_only_restores_then_stops(self):
        self.on()
        (self.envdir / 'native-mode').write_text('pending')
        process = self.run_backend('set', 0, 2, 0, -1, 0, 1)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_restore_waiting'], '1')
        self.assertEqual(self.result(process)['eq_restore_required'], '1')
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], '--restore|0')
        (self.envdir / 'native-mode').write_text('ok')
        result = self.tick()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.calls()[-1], '--restore|0')
        self.assertEqual(self.result(result)['eq_restore_waiting'], '0')
        self.assertEqual(self.result(result)['eq_restore_required'], '0')
        before = self.calls()
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(before, self.calls())

    def test_global_restore_waits_for_pending_paused_routes(self):
        self.on()
        (self.envdir / 'native-mode').write_text('pending')
        process = self.run_backend('stop')
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(self.result(process)['eq_restore_waiting'], '1')
        self.assertEqual(self.result(process)['success'], '0')
        self.assertIn('resume playback', self.result(process)['error'])

    def test_pending_restore_failure_is_not_retried_blindly(self):
        self.on()
        (self.envdir / 'native-mode').write_text('pending')
        self.assertEqual(self.run_backend('set', 0, 0, 0, 0, 0, 0).returncode, 0)
        (self.envdir / 'native-mode').write_text('partial')
        process = self.tick()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(self.result(process)['eq_restore_waiting'], '0')
        self.assertEqual(self.result(process)['eq_restore_required'], '1')
        before = self.calls()
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(before, self.calls())

    def test_unsupported_off_stops_worker_without_invoking_native(self):
        self.on()
        (self.envdir / 'profile').write_text('unsupported')
        before = self.calls()
        process = self.run_backend('set', 0, 0, 0, 0, 0, 0)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_restore_required'], '1')
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(before, self.calls())

    def test_global_lock_serializes_worker_and_commands(self):
        self.on()
        import fcntl
        with (self.base / 'operation.guard').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            before = self.calls()
            # The production foreground wait is bounded at 100 short sleeps.
            # Remove wall-clock delays here, retaining the actual acquisition.
            library = self.payload / 'dmgaudio.sh'
            library.write_text(LIBRARY + '\nsleep() { :; }\n')
            self.manifest()
            result = self.run_backend('inspect')
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(self.result(result)['operation_busy'], '1')
            self.assertEqual(self.result(result)['error'], 'operation_busy')
            self.assertEqual(self.tick().returncode, 2)
            self.assertEqual(before, self.calls())

    def test_transient_worker_lock_allows_foreground_stop_without_retrying_native(self):
        self.on()
        import fcntl
        import threading
        with (self.base / 'operation.guard').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            timer = threading.Timer(0.25, lambda: fcntl.flock(lock, fcntl.LOCK_UN))
            timer.start()
            try:
                before = self.calls()
                result = self.run_backend('stop')
            finally:
                timer.join()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(self.calls()[len(before):], ['--restore|0'])
            self.assertEqual(self.result(result)['eq_restore_required'], '0')
            self.assertNotIn('operation_busy', self.result(result))

    def test_busy_update_preserves_saved_eq_state_journal_and_dsp(self):
        self.on()
        import fcntl
        config = (self.runtime / 'config').read_bytes()
        journal = self.runtime / 'journal.bin'
        journal.write_bytes(b'existing recovery journal')
        journal.chmod(0o600)
        library = self.payload / 'dmgaudio.sh'
        library.write_text(LIBRARY + '\nsleep() { :; }\n')
        self.manifest()
        with (self.base / 'operation.guard').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            before = self.calls()
            result = self.run_backend('set-v2', 1, 'manual', -4, *([2] * 10))
            self.assertEqual(self.result(result)['operation_busy'], '1')
            self.assertEqual(self.calls(), before)
            self.assertEqual((self.runtime / 'config').read_bytes(), config)
            self.assertEqual(journal.read_bytes(), b'existing recovery journal')

    def test_global_stop_absent_runtime_is_noop(self):
        result = self.run_global_stop()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.result(result)['global_restore_may_continue'], '1')
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.base.exists())

    def test_global_stop_known_runtime_calls_real_backend_before_continuing(self):
        self.on()
        result = self.run_global_stop()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls()[-1], '--restore|0')
        self.assertEqual(self.result(result)['global_restore_may_continue'], '1')

    def test_global_stop_rejects_unknown_owner_before_execution(self):
        self.on()
        (self.runtime / 'owner').write_text('someone_else')
        before = self.calls()
        result = self.run_global_stop()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('global_restore_may_continue', self.result(result))
        self.assertEqual(before, self.calls())

    def test_global_stop_rejects_symlink_runtime_before_execution(self):
        self.on()
        moved = self.base / 'moved-runtime'
        self.runtime.rename(moved)
        self.runtime.symlink_to(moved, target_is_directory=True)
        before = self.calls()
        result = self.run_global_stop()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(before, self.calls())

    def test_global_stop_aborts_for_failed_or_pending_restore(self):
        self.on()
        for mode in ['partial', 'pending']:
            (self.envdir / 'native-mode').write_text(mode)
            result = self.run_global_stop()
            self.assertNotEqual(result.returncode, 0, mode)
            self.assertNotIn('global_restore_may_continue', self.result(result))
            self.assertEqual(self.calls()[-1], '--restore|0')

    def test_global_stop_dispatch_order_prevents_recursive_lock(self):
        source = (SOURCE.parent / 'dmgaudio.sh').read_text().split('command=${1:-inspect}', 1)[1]
        apply = source.split('    apply)', 1)[1].split('    restore)', 1)[0]
        restore = source.split('    restore)', 1)[1].split(';;\n', 1)[0]
        self.assertLess(apply.index('[ "$eq" = off ] || stop_live_speaker_eq'),
                        apply.index('        prepare_state'))
        # Restore and Remove everything share restore_stock, which stops the live EQ before the lock.
        self.assertIn('        restore_stock\n', restore)
        remove = source.split('    remove-all)', 1)[1].split(';;\n', 1)[0]
        self.assertIn('            restore_stock\n', remove)
        self.assertNotIn('prepare_state', remove)
        stock = (SOURCE.parent / 'dmgaudio.sh').read_text().split('restore_stock() {\n', 1)[1].split('\n}\n', 1)[0]
        self.assertLess(stock.index('    stop_live_speaker_eq'), stock.index('    prepare_state'))

    # Boot restore: the app decides whether the user wants EQ back after a
    # restart; the backend only ever re-enables its own saved settings.

    def boot_restore(self):
        process = self.run_backend('boot-restore')
        return process, self.result(process)

    def test_boot_restore_without_runtime_creates_nothing(self):
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'nothing_saved')
        self.assertEqual(result['success'], '1')
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.base.exists())

    def test_boot_restore_reenables_exact_saved_ten_band_settings_once(self):
        gains = (12, -12, 1, -1, 2, -2, 3, -3, 0, 4)
        self.on_v2('manual', -7, gains)
        (self.envdir / 'boot').write_text('boot-2')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'applied')
        self.assertEqual(result['eq_enabled'], '1')
        self.assertEqual(result['eq_headroom_mode'], 'manual')
        self.assertEqual(result['eq_preamp_half_db'], '-7')
        self.assertEqual(result['eq_gains'], ','.join(map(str, gains)))
        expected = '--apply-v2 manual -7 ' + ' '.join(map(str, gains))
        # A read-only rehearsal precedes the single apply; apply runs with EQ saved as off.
        self.assertEqual(self.calls(), [expected + '|0', '--inspect|1', expected + '|0'])
        self.assertEqual(len((self.envdir / 'spawns').read_text().splitlines()), 2)
        self.assertIn('boot=boot-2\n', (self.runtime / 'config').read_text())
        # A second broadcast in the same boot cannot repeat or replace it.
        config = (self.runtime / 'config').read_bytes()
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'already_decided')
        self.assertEqual(result['eq_enabled'], '1')
        self.assertEqual(len(self.calls()), 3)
        self.assertEqual((self.runtime / 'config').read_bytes(), config)
        self.assertEqual(len((self.envdir / 'spawns').read_text().splitlines()), 2)

    def test_boot_restore_keeps_legacy_five_band_layout(self):
        self.on()
        (self.envdir / 'boot').write_text('boot-2')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'applied')
        self.assertEqual(result['eq_layout'], 'legacy5')
        self.assertEqual(self.calls()[-1], '--apply 2 0 -1 0 1|0')

    def test_boot_restore_follows_saved_values_after_a_global_stop(self):
        # Apply selections stops the live EQ before the restart it asks for.
        self.on_v2('auto', 0)
        self.assertEqual(self.run_backend('stop').returncode, 0)
        (self.envdir / 'boot').write_text('boot-2')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'applied')
        self.assertEqual(result['eq_gains'], '12,-12,1,-1,2,-2,3,-3,0,4')

    def test_boot_restore_never_overrides_a_decision_made_in_this_boot(self):
        self.on_v2()
        (self.envdir / 'boot').write_text('boot-2')
        off = self.run_backend('set-v2', 0, 'auto', 0, *([0] * 10))
        self.assertEqual(off.returncode, 0, off.stdout + off.stderr)
        calls = self.calls()
        config = (self.runtime / 'config').read_bytes()
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'already_decided')
        self.assertEqual(result['eq_enabled'], '0')
        self.assertEqual(self.calls(), calls)
        self.assertEqual((self.runtime / 'config').read_bytes(), config)

    def test_boot_restore_waits_for_ayaneo_equalizer_without_consuming_the_attempt(self):
        self.on_v2()
        (self.envdir / 'boot').write_text('boot-2')
        calls = self.calls()
        config = (self.runtime / 'config').read_bytes()
        (self.envdir / 'share').write_text('1')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(result['eq_boot_restore'], 'retry')
        self.assertIn('Disable Ayaneo Equalizer', result['error'])
        self.assertEqual(self.calls(), calls)
        self.assertEqual((self.runtime / 'config').read_bytes(), config)
        (self.envdir / 'share').write_text('0')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'applied')

    def test_boot_restore_rehearsal_failure_changes_nothing_and_may_be_retried(self):
        self.on_v2()
        (self.envdir / 'boot').write_text('boot-2')
        config = (self.runtime / 'config').read_bytes()
        spawns = (self.envdir / 'spawns').read_bytes()
        (self.envdir / 'native-mode').write_text('partial')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(result['eq_boot_restore'], 'retry')
        self.assertEqual(result['success'], '0')
        self.assertEqual(self.calls()[-1], '--inspect|1')
        self.assertEqual((self.runtime / 'config').read_bytes(), config)
        self.assertEqual((self.envdir / 'spawns').read_bytes(), spawns)
        (self.envdir / 'native-mode').write_text('ok')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'applied')

    def test_boot_restore_apply_failure_is_final_and_keeps_recovery(self):
        self.on_v2()
        (self.envdir / 'boot').write_text('boot-2')
        spawns = (self.envdir / 'spawns').read_bytes()
        (self.envdir / 'native-mode').write_text('apply-fails')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(result['eq_boot_restore'], 'failed')
        self.assertEqual(result['eq_enabled'], '0')
        self.assertEqual(result['eq_restore_required'], '1')
        self.assertEqual(result['success'], '0')
        self.assertEqual((self.envdir / 'spawns').read_bytes(), spawns)
        calls = self.calls()
        (self.envdir / 'native-mode').write_text('ok')
        process, result = self.boot_restore()
        self.assertEqual(result['eq_boot_restore'], 'already_decided')
        self.assertEqual(result['eq_restore_required'], '1')
        self.assertEqual(self.calls(), calls)

    def test_boot_restore_on_unsupported_firmware_runs_nothing(self):
        self.on_v2()
        (self.envdir / 'boot').write_text('boot-2')
        calls = self.calls()
        config = (self.runtime / 'config').read_bytes()
        (self.envdir / 'profile').write_text('unsupported')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(result['eq_supported'], '0')
        self.assertNotIn('eq_boot_restore', result)
        self.assertEqual(self.calls(), calls)
        self.assertEqual((self.runtime / 'config').read_bytes(), config)

    def test_boot_restore_accepts_no_caller_supplied_settings(self):
        self.on_v2()
        (self.envdir / 'boot').write_text('boot-2')
        calls = self.calls()
        for extra in [(1,), (1, 'auto', 0, *([12] * 10))]:
            process = self.run_backend('boot-restore', *extra)
            self.assertEqual(process.returncode, 1)
            self.assertIn('Unexpected speaker EQ boot restore arguments', process.stdout)
        self.assertEqual(self.run_backend('restore-eq', 1, 'auto', 0, *([0] * 10)).returncode, 1)
        self.assertEqual(self.calls(), calls)

    # ------------------------------------------------ per-path settings (version 3)

    V3_PATHS = (('auto', 0, (12, -12, 1, -1, 2, -2, 3, -3, 0, 4)),
                ('manual', -48, (-4, -3, -2, -1, 0, 1, 2, 3, 4, 5)),
                ('manual', -1, (0,) * 10))

    @staticmethod
    def v3_values(paths):
        values = []
        for mode, preamp, gains in paths:
            values += [mode, preamp, *gains]
        return [str(value) for value in values]

    def v3_native(self, paths=None):
        return '--apply-v3 ' + ' '.join(self.v3_values(paths or self.V3_PATHS))

    def on_v3(self, paths=None):
        result = self.run_backend('set-v3', 1, *self.v3_values(paths or self.V3_PATHS))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def v3_config(self, enabled, boot, token, restore=0, pending=0, paths=None):
        (pm, pp, pg), (um, up, ug), (mm, mp, mg) = paths or self.V3_PATHS
        join = lambda gains: ' '.join(map(str, gains))
        return (f'version=3\nenabled={enabled}\nboot={boot}\n'
                f'gains={join(pg)}\nheadroom_mode={pm}\npreamp_half_db={pp}\n'
                f'gains_ull={join(ug)}\nheadroom_mode_ull={um}\npreamp_half_db_ull={up}\n'
                f'gains_media={join(mg)}\nheadroom_mode_media={mm}\npreamp_half_db_media={mp}\n'
                f'token={token}\nrestore_required={restore}\nrestore_pending={pending}\n')

    def saved(self):
        return dict(line.split('=', 1) for line in (self.runtime / 'config').read_text().splitlines())

    def assert_v3_report(self, result, paths=None):
        (pm, pp, pg), (um, up, ug), (mm, mp, mg) = paths or self.V3_PATHS
        join = lambda gains: ','.join(map(str, gains))
        self.assertEqual(result['eq_layout'], 'ten_paths')
        # Readers that know only one setting are given the Primary group's values.
        self.assertEqual((result['eq_gains'], result['eq_headroom_mode'], result['eq_preamp_half_db']),
                         (join(pg), pm, str(pp)))
        for name, mode, preamp, gains in [('primary', pm, pp, pg), ('ull', um, up, ug), ('media', mm, mp, mg)]:
            self.assertEqual(result['eq_gains_' + name], join(gains))
            self.assertEqual(result['eq_headroom_mode_' + name], mode)
            self.assertEqual(result['eq_preamp_half_db_' + name], str(preamp))

    def test_v3_applies_three_path_settings_and_saves_them_canonically(self):
        process = self.on_v3()
        result = self.result(process)
        self.assertEqual(result['eq_enabled'], '1')
        self.assertEqual(result['eq_restore_required'], '0')
        self.assert_v3_report(result)
        self.assertEqual(len(self.v3_native().split()), 37)
        self.assertEqual(self.calls(), [self.v3_native() + '|0'])
        state = self.saved()
        self.assertEqual((self.runtime / 'config').read_text(), self.v3_config(1, 'boot-1', state['token']))
        self.assertEqual((self.envdir / 'spawns').read_text(), 'boot-1 ' + state['token'] + '\n')
        # The worker repeats exactly the saved three settings.
        original = (self.runtime / 'config').read_bytes()
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], self.v3_native() + '|1')
        self.assertEqual((self.runtime / 'config').read_bytes(), original)

    def test_v3_curve_peak_is_saved_as_peak_and_applied_as_manual(self):
        # The app computes the Curve peak level; the helper applies it like a manual level.
        paths = (('peak', -8, (4, 4, 4, 2, 2, -6, -6, -6, -6, -6)),
                 ('auto', 0, (0, 0, 0, 0, 0, 0, 0, 0, 0, 2)),
                 ('peak', 0, (0,) * 10))
        result = self.result(self.on_v3(paths))
        self.assert_v3_report(result, paths)
        native = [('manual' if mode == 'peak' else mode, preamp, gains) for mode, preamp, gains in paths]
        self.assertEqual(self.calls(), [self.v3_native(native) + '|0'])
        state = self.saved()
        self.assertEqual((state['headroom_mode'], state['headroom_mode_media']), ('peak', 'peak'))
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], self.v3_native(native) + '|1')
        bad = self.run_backend('set-v3', 1, *self.v3_values((('loud', 0, (0,) * 10),) + paths[1:]))
        self.assertNotEqual(bad.returncode, 0)

    def test_v3_inspect_and_restart_keep_every_path_without_reenabling(self):
        self.on_v3()
        original = (self.runtime / 'config').read_bytes()
        spawns = (self.envdir / 'spawns').read_bytes()
        process = self.run_backend('inspect')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.result(process)['eq_enabled'], '1')
        self.assert_v3_report(self.result(process))
        self.assertEqual(self.calls()[-1], '--inspect|1')
        (self.envdir / 'boot').write_text('boot-2')
        process = self.run_backend('inspect')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assert_v3_report(self.result(process))
        self.assertEqual((self.runtime / 'config').read_bytes(), original)
        self.assertEqual((self.envdir / 'spawns').read_bytes(), spawns)
        before = self.calls()
        self.assertEqual(self.tick(boot='boot-1').returncode, 1)
        self.assertEqual(self.calls(), before)

    def test_v3_off_and_stop_restore_without_applying_or_discarding_any_path(self):
        self.on_v3()
        other = (('manual', -5, (1,) * 10), ('auto', -2, (2,) * 10), ('auto', 0, (-3,) * 10))
        process = self.run_backend('set-v3', 0, *self.v3_values(other))
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.calls()[-1], '--restore|0')
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assert_v3_report(self.result(process), other)
        self.on_v3()
        process = self.run_backend('stop')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.calls()[-1], '--restore|0')
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_restore_required'], '0')
        self.assert_v3_report(self.result(process))
        state = self.saved()
        self.assertEqual((self.runtime / 'config').read_text(), self.v3_config(0, 'boot-1', state['token']))
        # Paused routes: the pending worker restores only.
        self.on_v3()
        (self.envdir / 'native-mode').write_text('pending')
        process = self.run_backend('set-v3', 0, *self.v3_values(self.V3_PATHS))
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(self.result(process)['eq_restore_waiting'], '1')
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], '--restore|0')

    def test_v3_invalid_cli_never_executes_or_stages(self):
        valid = ['set-v3', '1', *self.v3_values(self.V3_PATHS)]
        self.assertEqual(len(valid), 38)
        cases = [valid[:-1], valid + ['0'], valid[:14], valid[:26], ['set-v3'], ['set-v3', '1']]
        for value in ['2', '01', '', 'on']:
            candidate = valid.copy(); candidate[1] = value; cases.append(candidate)
        for path in range(3):
            base = 2 + path * 12
            for value in ['AUTO', 'other', '', '0', '$(touch x)']:
                candidate = valid.copy(); candidate[base] = value; cases.append(candidate)
            for value in ['1', '-49', '-0', '-01', '0.5', '', 'auto']:
                candidate = valid.copy(); candidate[base + 1] = value; cases.append(candidate)
            for band in range(10):
                for value in ['13', '-13', '+1', '01', '-0', '0.5', '', 'manual', '$(touch x)']:
                    candidate = valid.copy(); candidate[base + 2 + band] = value; cases.append(candidate)
        for args in cases:
            with self.subTest(args=args):
                process = self.run_backend(*args)
                self.assertNotEqual(process.returncode, 0)
                self.assertIn('success=0', process.stdout)
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.base.exists())
        self.assertFalse((self.payload / 'x').exists())

    def test_v3_noncanonical_or_tampered_config_is_rejected_without_native(self):
        self.on_v3()
        path = self.runtime / 'config'
        original = path.read_text()
        lines = original.splitlines(keepends=True)
        swapped = lines.copy(); swapped[6], swapped[9] = swapped[9], swapped[6]
        cases = [
            original.replace('gains_ull=-4 -3', 'gains_ull=-4  -3'),
            original.replace('gains_ull=-4 -3', 'gains_ull=-04 -3'),
            original.replace('gains_ull=-4', 'gains_ull=-13'),
            original.replace(' 4 5\n', ' 4\n'),
            original.replace(' 4 5\n', ' 4 5 6\n'),
            original.replace('gains_media=0 0', 'gains_media=0 x'),
            original.replace('gains_media=0 0', 'gains_media= 0 0'),
            original.replace('headroom_mode_ull=manual', 'headroom_mode_ull=Manual'),
            original.replace('headroom_mode_media=manual', 'headroom_mode_media='),
            original.replace('preamp_half_db_ull=-48', 'preamp_half_db_ull=-49'),
            original.replace('preamp_half_db_media=-1', 'preamp_half_db_media=-01'),
            original.replace('preamp_half_db_media=-1', 'preamp_half_db_media=1'),
            # Missing, duplicated, reordered or extra lines.
            original.replace('gains_ull=-4 -3 -2 -1 0 1 2 3 4 5\n', ''),
            original.replace('preamp_half_db_media=-1\n', ''),
            original.replace('headroom_mode_ull=manual\n', 'headroom_mode_ull=manual\nheadroom_mode_ull=manual\n'),
            ''.join(swapped),
            original + 'gains_media=0 0 0 0 0 0 0 0 0 0\n',
            original.replace('token=', 'gains_extra=0\ntoken='),
            # A version that does not match the lines present.
            original.replace('version=3', 'version=2'),
            original.replace('version=3', 'version=1'),
            original.replace('version=3', 'version=4'),
            ''.join(line for line in lines if '_ull=' not in line and '_media=' not in line),
            # Larger than any canonical settings file.
            original.replace('token=', 'token=' + 'a' * 300),
        ]
        self.assertEqual(len(set(cases)), len(cases))
        before = self.calls()
        spawns = (self.envdir / 'spawns').read_bytes()
        for text in cases:
            with self.subTest(text=text):
                self.assertNotEqual(text, original)
                path.write_text(text)
                for command in ['inspect', 'stop', 'boot-restore']:
                    process = self.run_backend(command)
                    self.assertNotEqual(process.returncode, 0, command)
                    self.assertNotIn('success=1', process.stdout)
                self.assertEqual(path.read_text(), text)
        path.write_text(original)
        self.assertEqual(self.calls(), before)
        self.assertEqual((self.envdir / 'spawns').read_bytes(), spawns)
        self.assertEqual(self.run_backend('inspect').returncode, 0)

    def test_v3_largest_settings_fit_the_size_limit_and_round_trip(self):
        boot = '0f8fad5b-d9cb-469f-a165-70867728950e'
        (self.envdir / 'boot').write_text(boot)
        widest = (('manual', -48, (-12,) * 10),) * 3
        process = self.on_v3(widest)
        self.assert_v3_report(self.result(process), widest)
        state = self.saved()
        text = (self.runtime / 'config').read_text()
        self.assertEqual(text, self.v3_config(1, boot, state['token'], paths=widest))
        # Even with a seven-digit process id the canonical file stays inside the limit.
        self.assertLessEqual(len(text) - len(state['token']) + len('4194304-1796496543'), 512)
        process = self.run_backend('inspect')
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assert_v3_report(self.result(process), widest)
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], self.v3_native(widest) + '|1')

    def test_v3_partial_failure_retains_request_but_blocks_worker_retries(self):
        (self.envdir / 'native-mode').write_text('partial')
        process = self.run_backend('set-v3', 1, *self.v3_values(self.V3_PATHS))
        self.assertNotEqual(process.returncode, 0)
        result = self.result(process)
        self.assertEqual(result['eq_enabled'], '0')
        self.assertEqual(result['eq_restore_required'], '1')
        self.assert_v3_report(result)
        self.assertEqual(self.calls(), [self.v3_native() + '|0'])
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.calls(), [self.v3_native() + '|0'])
        self.assertFalse((self.envdir / 'spawns').exists())

    def test_v3_needs_ayaneo_equalizer_off_and_supported_firmware(self):
        (self.envdir / 'share').write_text('1')
        process = self.run_backend('set-v3', 1, *self.v3_values(self.V3_PATHS))
        self.assertNotEqual(process.returncode, 0)
        self.assertIn('Disable Ayaneo Equalizer', process.stdout)
        self.assertEqual(self.calls(), [])
        self.assertFalse((self.runtime / 'config').exists())
        (self.envdir / 'share').write_text('0')
        for profile in ['unsupported', 'evo0303']:
            (self.envdir / 'profile').write_text(profile)
            process = self.run_backend('set-v3', 1, *self.v3_values(self.V3_PATHS))
            self.assertNotEqual(process.returncode, 0)
            self.assertEqual(self.result(process)['eq_supported'], '0')
            self.assertEqual(self.calls(), [])
        # Off on firmware that became unsupported invalidates the worker without native.
        (self.envdir / 'profile').write_text('evo0708')
        self.on_v3()
        (self.envdir / 'profile').write_text('unsupported')
        before = self.calls()
        process = self.run_backend('set-v3', 0, *self.v3_values(self.V3_PATHS))
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(self.result(process)['eq_enabled'], '0')
        self.assertEqual(self.result(process)['eq_restore_required'], '1')
        self.assert_v3_report(self.result(process))
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.calls(), before)

    def test_v3_worker_stops_when_ayaneo_equalizer_returns_or_token_is_old(self):
        self.on_v3()
        old = self.saved()
        self.on_v3((('auto', 0, (1,) * 10),) * 3)
        before = self.calls()
        self.assertEqual(self.tick(token=old['token']).returncode, 1)
        self.assertEqual(self.calls(), before)
        (self.envdir / 'share').write_text('1')
        self.assertEqual(self.tick().returncode, 1)
        self.assertEqual(self.calls(), before)
        state = self.saved()
        self.assertEqual((state['version'], state['enabled'], state['restore_required']), ('3', '0', '1'))

    def test_boot_restore_reenables_exact_saved_path_settings_once(self):
        self.on_v3()
        (self.envdir / 'boot').write_text('boot-2')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'applied')
        self.assertEqual(result['eq_enabled'], '1')
        self.assert_v3_report(result)
        # A read-only rehearsal precedes the single apply; apply runs with EQ saved as off.
        self.assertEqual(self.calls(), [self.v3_native() + '|0', '--inspect|1', self.v3_native() + '|0'])
        state = self.saved()
        self.assertEqual((self.runtime / 'config').read_text(), self.v3_config(1, 'boot-2', state['token']))
        self.assertEqual(len((self.envdir / 'spawns').read_text().splitlines()), 2)
        config = (self.runtime / 'config').read_bytes()
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(result['eq_boot_restore'], 'already_decided')
        self.assert_v3_report(result)
        self.assertEqual(len(self.calls()), 3)
        self.assertEqual((self.runtime / 'config').read_bytes(), config)
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], self.v3_native() + '|1')

    def test_boot_restore_of_path_settings_waits_fails_and_follows_a_stop_like_v2(self):
        self.on_v3()
        self.assertEqual(self.run_backend('stop').returncode, 0)
        (self.envdir / 'boot').write_text('boot-2')
        config = (self.runtime / 'config').read_bytes()
        calls = self.calls()
        # Ayaneo Equalizer not yet off: nothing saved or written, may be asked again.
        (self.envdir / 'share').write_text('1')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(result['eq_boot_restore'], 'retry')
        self.assertEqual(self.calls(), calls)
        self.assertEqual((self.runtime / 'config').read_bytes(), config)
        (self.envdir / 'share').write_text('0')
        # Rehearsal fails: still nothing saved.
        (self.envdir / 'native-mode').write_text('partial')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(result['eq_boot_restore'], 'retry')
        self.assertEqual(self.calls(), calls + ['--inspect|0'])
        self.assertEqual((self.runtime / 'config').read_bytes(), config)
        # Rehearsal passes, apply fails: final for this boot, recovery kept.
        (self.envdir / 'native-mode').write_text('apply-fails')
        process, result = self.boot_restore()
        self.assertEqual(process.returncode, 1)
        self.assertEqual(result['eq_boot_restore'], 'failed')
        self.assertEqual(result['eq_enabled'], '0')
        self.assertEqual(result['eq_restore_required'], '1')
        self.assert_v3_report(result)
        self.assertEqual(self.calls()[-1], self.v3_native() + '|0')
        (self.envdir / 'native-mode').write_text('ok')
        process, result = self.boot_restore()
        self.assertEqual(result['eq_boot_restore'], 'already_decided')
        self.assertEqual(result['eq_enabled'], '0')

    def test_single_setting_requests_keep_their_exact_released_format_around_v3(self):
        gains = (12, -12, 1, -1, 2, -2, 3, -3, 0, 4)
        process = self.on_v2('manual', -17, gains)
        state = self.saved()
        v2_text = ('version=2\nenabled=1\nboot=boot-1\ngains=12 -12 1 -1 2 -2 3 -3 0 4\n'
                   'headroom_mode=manual\npreamp_half_db=-17\n'
                   f'token={state["token"]}\nrestore_required=0\nrestore_pending=0\n')
        self.assertEqual((self.runtime / 'config').read_text(), v2_text)
        v2_keys = set(self.result(process))
        self.assertFalse([key for key in v2_keys if key.endswith(('_primary', '_ull', '_media'))])
        self.on_v3()
        # Returning to one setting drops the path lines again, in config and report.
        process = self.on_v2('manual', -17, gains)
        state = self.saved()
        self.assertEqual((self.runtime / 'config').read_text(), v2_text.replace(
            v2_text.split('token=')[1].split('\n')[0], state['token']))
        # The command first reports the settings it found (still per path), then
        # the new ones: the last eq_layout decides, and it names one setting.
        result = self.result(process)
        self.assertEqual(result['eq_layout'], 'ten')
        self.assertEqual((result['eq_gains'], result['eq_headroom_mode'], result['eq_preamp_half_db']),
                         ('12,-12,1,-1,2,-2,3,-3,0,4', 'manual', '-17'))
        self.assertEqual(process.stdout.count('eq_layout=ten_paths\n'), 1)
        self.assertLess(process.stdout.rindex('eq_gains_ull='), process.stdout.index('eq_layout=ten\n'))
        self.assertEqual(set(self.result(self.run_backend('inspect'))) - v2_keys,
                         {'eq_no_owned_changes'} - v2_keys)
        self.assertEqual(self.calls()[-1], '--inspect|1')
        self.on_v2('manual', -17, gains)
        self.assertEqual(self.calls()[-1], '--apply-v2 manual -17 12 -12 1 -1 2 -2 3 -3 0 4|0')
        self.assertEqual(self.tick().returncode, 0)
        self.assertEqual(self.calls()[-1], '--apply-v2 manual -17 12 -12 1 -1 2 -2 3 -3 0 4|1')
        self.on_v3()
        process = self.on((4, 4, -2, -2, -2))
        state = self.saved()
        self.assertEqual((self.runtime / 'config').read_text(),
                         'version=1\nenabled=1\nboot=boot-1\ngains=4 4 -2 -2 -2\n'
                         f'token={state["token"]}\nrestore_required=0\nrestore_pending=0\n')
        self.assertEqual(self.result(process)['eq_layout'], 'legacy5')
        self.assertEqual(self.result(process)['eq_gains'], '4,4,-2,-2,-2')
        self.assertEqual(self.calls()[-1], '--apply 4 4 -2 -2 -2|0')
        self.assertFalse([key for key in self.result(self.run_backend('inspect'))
                          if key.endswith(('_primary', '_ull', '_media'))])
        # And a path request replaces a single-setting one completely.
        process = self.on_v3()
        self.assert_v3_report(self.result(process))
        self.assertEqual(self.calls()[-1], self.v3_native() + '|0')

    def test_single_setting_commands_do_not_accept_the_path_form(self):
        values = self.v3_values(self.V3_PATHS)
        for command in ['set-v2', 'set', 'boot-restore', 'stop', 'inspect', 'monitor']:
            with self.subTest(command=command):
                self.assertNotEqual(self.run_backend(command, 1, *values).returncode, 0)
        self.assertNotEqual(self.run_backend('set-v3', 1, 'auto', 0, *([0] * 10)).returncode, 0)
        self.assertEqual(self.calls(), [])


if __name__ == '__main__':
    unittest.main()
