"""The lighter Speaker EQ worker (2026-12-29): light rounds, a full round a minute, core pinning,
and since test build 0.13.4 the helper's guard record, one fingerprint call and the shell-only settings reader.

One test process is one worker running several rounds in a row, on the mocked hardware of
test_system_eq_backend. Stand-ins used here, all of them test-only:
- support_check, setting and file_sha256 are that file's mocks, wrapped to note each call, and
  sha256sum is the real program behind a function that notes how many files it was given;
- the helper is that file's shell stand-in (it starts sed and cat itself; the real one starts nothing),
  here with two lines in front that note the EQ_GUARD it was given and print a guard record when asked;
- the settings reader and the file check of 0.13.3 are taken from a copy of that script kept in
  tests/fixtures, to compare the new ones with;
- taskset is a shell function that notes its arguments;
- the cores are a folder of cpu_capacity files put in place of /sys/devices/system/cpu;
- the programs a round starts are counted through a folder of same-named scripts first in PATH.
"""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import unittest

import test_system_eq_backend as existing

SOURCE = existing.SOURCE

COUNTERS = r'''
support_check() {
  echo support >> "$TEST_ENV/round-log"
  FIRMWARE_PROFILE=$(cat "$TEST_ENV/profile")
  SUPPORT_REASON='Mock unsupported firmware'
  [ "$FIRMWARE_PROFILE" != unsupported ]
}
setting() { echo "setting $1" >> "$TEST_ENV/round-log"; cat "$TEST_ENV/$1"; }
file_sha256() { echo hash >> "$TEST_ENV/round-log"; command sha256sum "$1" 2>/dev/null | awk '{print $1}'; }
sha256sum() { echo "fingerprints $#" >> "$TEST_ENV/round-log"; command sha256sum "$@"; }
'''

LOOP = r'''
round=0
while [ "$round" -lt COUNT ]; do
    round=$((round + 1)); echo "round $round" >> "$TEST_ENV/round-log"
    eq_worker_tick; code=$?
    echo "result $code" >> "$TEST_ENV/round-log"
    [ "$code" = 0 ] || break
    BETWEEN
done
exit "$code"
'''

# Since 0.13.4 the five files of the folder are fingerprinted by one sha256sum call (five calls before).
FULL = ['fingerprints 5', 'support', 'setting share', 'setting sentinel', 'result 0']
RECORD = ':'.join(('%016x' % (index + 1)) * 7 + ('%x' % index) * 64 for index in range(5))
GUARD_LINES = r'''printf '%s\n' "${EQ_GUARD-unset}" >> "$TEST_ENV/guards"
[ "${EQ_GUARD-}" != record ] || [ ! -f "$TEST_ENV/guard-record" ] || printf 'eq_guard=%s\n' "$(cat "$TEST_ENV/guard-record")"
'''
OLD = Path(__file__).resolve().parent / 'fixtures/system_eq-0.13.3.sh'
LIGHT = ['result 0']
V2_CALL = '--apply-v2 auto 0 12 -12 1 -1 2 -2 3 -3 0 4|1'


class WorkerRoundTests(unittest.TestCase):
    setUp = existing.SystemEqBackendTest.setUp
    manifest = existing.SystemEqBackendTest.manifest
    run_backend = existing.SystemEqBackendTest.run_backend
    calls = existing.SystemEqBackendTest.calls
    on_v2 = existing.SystemEqBackendTest.on_v2
    config = existing.SystemEqBackendTest.config
    miss_response = existing.SystemEqBackendTest.miss_response
    native_response = existing.SystemEqBackendTest.native_response
    unsupported_response = existing.SystemEqBackendTest.unsupported_response

    def rounds(self, count, between=':', light_rounds=None, path=None):
        """A worker running up to `count` rounds; `between` is shell run after each one ($round is its number)."""
        state = self.config()
        wrapper = self.script.split('eq_command=${1:-inspect}', 1)[0] + COUNTERS
        wrapper += '\nEQ_WORKER_BOOT=' + shlex.quote(state['boot']) + '\nEQ_WORKER_TOKEN=' + shlex.quote(state['token'])
        # What eq_worker sets before its first round.
        wrapper += ('\nEQ_WORKER_MISSES=0\nEQ_WORKER_QUIET=1; EQ_WORKER_LIGHT_LEFT=0; EQ_WORKER_RAW=; EQ_WORKER_LIBRARY_PATH=\n'
                    'EQ_WORKER_GUARD=; EQ_WORKER_GUARD_RECORD=\n')
        if light_rounds is not None:
            wrapper += f'EQ_WORKER_LIGHT_ROUNDS={light_rounds}\n'
        wrapper += LOOP.replace('COUNT', str(count)).replace('BETWEEN', between)
        script = self.payload / 'test-rounds.sh'
        script.write_text(wrapper)
        log = self.envdir / 'round-log'
        log.unlink(missing_ok=True)
        env = dict(self.env)
        if path:
            env['PATH'] = path
        process = subprocess.run(['sh', str(script)], env=env, capture_output=True, text=True)
        rounds = []
        for line in log.read_text().splitlines() if log.exists() else []:
            if line.startswith('round '):
                rounds.append([])
            else:
                rounds[-1].append(line)
        return process, rounds

    def fresh(self):
        if self.base.exists():
            shutil.rmtree(self.base)
        for name, value in (('share', '0'), ('sentinel', '0'), ('profile', 'evo0708'), ('native-mode', 'ok')):
            (self.envdir / name).write_text(value)
        self.assertTrue(existing.NATIVE.startswith('#!/bin/sh\n'))
        (self.payload / 'system-eq-native').write_text('#!/bin/sh\n' + GUARD_LINES + existing.NATIVE[len('#!/bin/sh\n'):])
        self.manifest()
        (self.envdir / 'guard-record').write_text(RECORD)
        self.on_v2()
        (self.envdir / 'calls').unlink()
        (self.envdir / 'guards').unlink()

    def test_what_eq_worker_sets_before_its_first_round(self):
        worker = SOURCE.read_text().split('\neq_worker() {', 1)[1].split('\n}\n', 1)[0]
        self.assertIn('EQ_WORKER_QUIET=1; EQ_WORKER_LIGHT_LEFT=0; EQ_WORKER_RAW=; EQ_WORKER_LIBRARY_PATH=\n'
                      '    EQ_WORKER_GUARD=; EQ_WORKER_GUARD_RECORD=\n', worker)
        # Still one round every three seconds.
        self.assertIn('sleep 3 & DAEMON_SLEEP=$!', worker)
        # And for every command of the app: full checks, full report.
        head = SOURCE.read_text().split('\neq_root_file() {', 1)[0]
        for line in ('EQ_WORKER_QUIET=0', 'EQ_WORKER_LIBRARY_PATH=', 'EQ_WORKER_RAW=', 'EQ_WORKER_LIGHT_LEFT=0',
                     'EQ_WORKER_LIGHT_ROUNDS=19', 'EQ_WORKER_GUARD=', 'EQ_WORKER_GUARD_RECORD='):
            self.assertIn('\n' + line + '\n', head)
        self.assertEqual(SOURCE.read_text().count('EQ_WORKER_QUIET=1'), 1)

    def test_full_round_once_a_minute_and_light_rounds_between(self):
        self.fresh()
        process, rounds = self.rounds(41)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(len(rounds), 41)
        # The first round, then every twentieth: twenty rounds of three seconds are one minute.
        for number, events in enumerate(rounds, 1):
            with self.subTest(round=number):
                # A full round is exactly the round of before: five fingerprints, the device check, both Ayaneo keys.
                self.assertEqual(events, FULL if number in (1, 21, 41) else LIGHT)
        # Every round, light or full, renews the EQ with the same request and the same library path.
        self.assertEqual(self.calls(), [V2_CALL] * 41)
        self.assertEqual(set((self.envdir / 'native-library-paths').read_text().splitlines()),
                         {'/vendor/lib64:/apex/com.android.vndk.v33/lib64:/system/lib64'})
        # A worker prints nothing; a command of the app still reports its state first.
        self.assertEqual(process.stdout, '')
        self.assertIn('eq_enabled=1\n', self.run_backend('inspect').stdout)

    def test_new_settings_from_the_app_are_a_full_round_at_once(self):
        self.fresh()
        old = (self.runtime / 'config').read_text()
        # Every request of the app saves a new worker identity. After round 3 here.
        new = old.replace('token=' + self.config()['token'], 'token=another-1')
        self.assertNotEqual(new, old)
        (self.envdir / 'new-config').write_text(new)
        process, rounds = self.rounds(10, between='[ "$round" != 3 ] || cat "$TEST_ENV/new-config" > "$TEST_BASE/system-eq/config"')
        self.assertEqual(process.returncode, 1)
        # Round 4 is full, reads the new settings and ends this worker without touching the sound.
        self.assertEqual(rounds, [FULL, LIGHT, LIGHT, ['fingerprints 5', 'result 1']])
        self.assertEqual(self.calls(), [V2_CALL] * 3)
        self.assertEqual((self.runtime / 'config').read_text(), new)

    def test_light_round_never_runs_settings_no_full_round_has_checked(self):
        changed = {
            'other gains, same identity': (lambda text: text.replace('gains=12 -12', 'gains=11 -12'), True),
            'unknown line': (lambda text: text + 'extra=1\n', False),
            'empty': (lambda text: '', False),
            'a blank at the end': (lambda text: text.rstrip('\n') + ' \n', False),
            'far too long': (lambda text: text + 'x\n' * 40, False),
        }
        for name, (change, valid) in changed.items():
            with self.subTest(case=name):
                self.fresh()
                text = (self.runtime / 'config').read_text()
                self.assertNotEqual(change(text), text)
                (self.envdir / 'new-config').write_text(change(text))
                process, rounds = self.rounds(6, between='[ "$round" != 2 ] || cat "$TEST_ENV/new-config" > "$TEST_BASE/system-eq/config"')
                # Round 3 is a full round, and it validates the file itself as every round did before.
                self.assertEqual(rounds[2][:1], ['fingerprints 5'])
                if valid:
                    self.assertEqual(len(rounds), 6)
                    self.assertEqual(self.calls(), [V2_CALL] * 2 + [V2_CALL.replace('12 -12', '11 -12')] * 4)
                else:
                    self.assertEqual(len(rounds), 3)
                    self.assertNotEqual(process.returncode, 0)
                    self.assertEqual(self.calls(), [V2_CALL] * 2)
        for name, change in {'a link': 'mv "$TEST_BASE/system-eq/config" "$TEST_ENV/moved"; ln -s "$TEST_ENV/moved" "$TEST_BASE/system-eq/config"',
                             'gone': 'rm "$TEST_BASE/system-eq/config"'}.items():
            with self.subTest(case=name):
                self.fresh()
                process, rounds = self.rounds(6, between='[ "$round" != 2 ] || { ' + change + '; }')
                self.assertEqual(len(rounds), 3)
                self.assertNotEqual(process.returncode, 0)
                self.assertEqual(self.calls(), [V2_CALL] * 2)
                (self.envdir / 'moved').unlink(missing_ok=True)

    def test_ayaneo_eq_unsupported_device_and_changed_files_are_noticed_at_the_next_full_round(self):
        # The premise changed on 2026-12-29 by his decision: within a minute, no longer within three seconds.
        changes = {
            'ayaneo equaliser switched on': 'printf 1 > "$TEST_ENV/share"',
            'ayaneo sentinel set': 'printf 1 > "$TEST_ENV/sentinel"',
            'device no longer supported': 'printf unsupported > "$TEST_ENV/profile"',
            'helper file changed': 'printf "# changed\\n" >> "$TEST_BASE/system-eq/system-eq-native"',
            'script file changed': 'printf "# changed\\n" >> "$TEST_BASE/system-eq/dmgaudio.sh"',
        }
        for name, change in changes.items():
            with self.subTest(case=name):
                self.fresh()
                # Four light rounds here: full rounds are 1, 6, 11. The change lands after round 2.
                process, rounds = self.rounds(30, between='[ "$round" != 2 ] || { ' + change + '; }', light_rounds=4)
                self.assertEqual(len(rounds), 6, rounds)
                self.assertEqual(rounds[1:5], [LIGHT] * 4)
                self.assertNotEqual(process.returncode, 0)
                # Rounds 1 to 5 renewed the EQ; round 6 saw the change before the helper and ran nothing.
                self.assertEqual(self.calls(), [V2_CALL] * 5)
                if 'file changed' in name:
                    self.assertIn('error=Speaker EQ runtime asset verification failed', process.stdout)
                    self.assertEqual(self.config()['enabled'], '1')  # as before: a changed file ends the worker as it is
                else:
                    state = self.config()
                    self.assertEqual((state['enabled'], state['restore_required']), ('0', '1'))
                    self.assertIn('reason=support_or_ayaneo_eq', (self.base / 'speaker-eq-last-stop.txt').read_text())
                # Ayaneo's own settings are read, never written.
                self.assertEqual((self.envdir / 'share').read_text(), '1' if 'switched on' in name else '0')

    def test_light_round_handles_the_helper_like_a_full_round(self):
        self.fresh()
        (self.envdir / 'miss').write_text(self.miss_response('waiting_for_stable_route', 'discovery_failed'))
        (self.envdir / 'native-mode').write_text('ok')
        to_miss = ('[ "$round" != 2 ] || { printf protocol > "$TEST_ENV/native-mode"; '
                   'cp "$TEST_ENV/miss" "$TEST_ENV/native-response"; printf 5 > "$TEST_ENV/native-return-code"; }')
        process, rounds = self.rounds(30, between=to_miss)
        # Rounds 3 to 6 miss cleanly, four in a row at most; round 7 gives up. All of them light rounds.
        self.assertEqual(rounds, [FULL] + [LIGHT] * 5 + [['result 1']])
        state = self.config()
        self.assertEqual((state['enabled'], state['restore_required']), ('0', '1'))
        stop = (self.base / 'speaker-eq-last-stop.txt').read_text()
        for line in ('reason=helper', 'misses=4', 'exit=5'):
            self.assertIn(line + '\n', stop)
        # Anything but a clean miss ends the worker in the same light round.
        self.fresh()
        process, rounds = self.rounds(30, between='[ "$round" != 2 ] || printf partial > "$TEST_ENV/native-mode"')
        self.assertEqual(rounds, [FULL, LIGHT, ['result 1']])
        self.assertEqual(self.config()['restore_required'], '1')

    def test_field_reader_gives_what_the_text_tool_gave(self):
        function = 'eq_field() {' + SOURCE.read_text().split('\neq_field() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n'
        outputs = ['success=1', 'eq_status=active\nsuccess=1\n', 'success=1\nsuccess=1', 'xsuccess=1\n success=1\nsuccess =1',
                   'success=\n', '', '\n\n', 'success=1\r\n', 'a=b\nsuccess=0\nsuccess=1\nz', 'success=a=b', 'success=1 \n',
                   'eq_restore_pending_count=0\nsuccess=1', 'eq_restore_pending_count=12\neq_restore_pending_count=0',
                   'eq_restore_pending_count=-1', 'success=*', 'success=$HOME `id`', 'success=\nsuccess=1',
                   'successful=1', 'error=two words\nsuccess=0', 'success=1\\n', 'success=1\n\nsuccess=']
        script = function + r'''
EQ_NATIVE_OUTPUT=$(cat "$1")
for name in success eq_restore_pending_count error eq_status; do
    eq_field "$name"
    old=$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n "s/^$name=//p")
    if [ "$EQ_FIELD" = "$old" ]; then echo same; elif [ "$EQ_FIELD" = "$old
" ]; then echo "stricter $name"; else echo "DIFFERENT $name"; fi
done
'''
        (self.work / 'field.sh').write_text(script)
        for shell in (['sh'], ['busybox', 'sh']):
            for output in outputs:
                with self.subTest(shell=shell, output=output):
                    (self.work / 'field.txt').write_text(output)
                    result = subprocess.run(shell + [str(self.work / 'field.sh'), str(self.work / 'field.txt')],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    # The one difference: a doubled field whose last value is empty no longer equals the first value.
                    expected = ['same'] * 4
                    if output == 'success=1\n\nsuccess=':
                        expected[0] = 'stricter success'
                    self.assertEqual(result.stdout.split('\n')[:-1], expected)
        # eq_native uses it for the two fields it reads on every call, and decides as before.
        native = SOURCE.read_text().split('\neq_native() {', 1)[1].split('\n}\n', 1)[0]
        self.assertIn('eq_field eq_restore_pending_count; EQ_NATIVE_PENDING_COUNT=$EQ_FIELD\n', native)
        self.assertIn('eq_field success\n    if [ "$eq_native_rc" = 0 ] && [ "$eq_pending_valid" = 1 ] && [ "$EQ_FIELD" = 1 ]; then EQ_NATIVE_OK=1; fi', native)

    def pin(self, capacities, taskset='ok'):
        cpus = self.work / 'cpus'
        if cpus.exists():
            shutil.rmtree(cpus)
        cpus.mkdir()
        (cpus / 'cpufreq').mkdir()
        (cpus / 'online').write_text('0-7\n')
        for index, capacity in enumerate(capacities):
            (cpus / f'cpu{index}').mkdir()
            if capacity is not None:
                (cpus / f'cpu{index}' / 'cpu_capacity').write_text(str(capacity) + '\n')
        function = 'eq_worker_pin() {' + SOURCE.read_text().split('\neq_worker_pin() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n'
        self.assertEqual(function.count('/sys/devices/system/cpu/cpu[0-9]*'), 1)
        function = function.replace('/sys/devices/system/cpu/cpu[0-9]*', shlex.quote(str(cpus)) + '/cpu[0-9]*')
        mock = {'ok': 'taskset() { echo "$1 $2 $([ "$3" = "$$" ] && echo self)" >> "$OUT"; }',
                'refuses': 'taskset() { echo called >> "$OUT"; return 1; }',
                'missing': 'taskset() { echo called >> "$OUT"; return 127; }'}[taskset]
        out = self.work / 'pin.out'
        out.unlink(missing_ok=True)
        result = subprocess.run(['sh', '-c', 'set -u\n' + mock + '\n' + function + 'eq_worker_pin; echo "rc $?"'],
                                env={**os.environ, 'OUT': str(out)}, capture_output=True, text=True)
        self.assertEqual(result.stdout, 'rc 0\n', result.stderr)
        return out.read_text().strip() if out.exists() else None

    def test_worker_pins_itself_to_the_slowest_group_of_cores(self):
        # Three small cores (the Pocket DS and the other devices on that chip family): taskset 7.
        self.assertEqual(self.pin([326, 326, 326, 870, 870, 870, 870, 1024]), '-p 7 self')
        # Two small cores (Pocket S2 Pro).
        self.assertEqual(self.pin([300, 300, 800, 800, 800, 800, 800, 1024]), '-p 3 self')
        # No small cores, six slower and two fastest (Pocket FIT Elite): the six.
        self.assertEqual(self.pin([890, 890, 890, 890, 890, 890, 1024, 1024]), '-p 3f self')
        # The slowest group wherever it sits.
        self.assertEqual(self.pin([1024, 400, 400, 1024]), '-p 6 self')
        # Nothing to choose from, or anything unexpected: no pinning at all.
        for name, capacities in {'all alike': [1024] * 8, 'a value missing': [300, None, 300, 1024],
                                 'not a number': [300, 'big', 1024], 'negative': [-1, 300, 1024],
                                 'too long': [300, 10000000, 1024], 'no cores': []}.items():
            with self.subTest(case=name):
                self.assertIsNone(self.pin(capacities))
        # A taskset that refuses or is not there stops nothing.
        self.assertEqual(self.pin([300, 300, 1024], taskset='refuses'), 'called')
        self.assertEqual(self.pin([300, 300, 1024], taskset='missing'), 'called')
        source = SOURCE.read_text()
        worker = source.split('\neq_worker() {', 1)[1].split('\n}\n', 1)[0]
        # Once, before the first round, and only in the worker.
        self.assertLess(worker.index('eq_worker_pin'), worker.index('while :; do'))
        self.assertEqual(source.count('eq_worker_pin'), 2)
        self.assertEqual(len([line for line in source.splitlines() if 'taskset' in line and not line.lstrip().startswith('#')]), 1)

    def test_light_round_starts_the_lock_the_helper_and_nothing_else(self):
        self.fresh()
        shim = self.work / 'shim'
        shim.mkdir()
        names = ['awk', 'cat', 'chmod', 'date', 'flock', 'grep', 'head', 'mkdir', 'mv', 'rm', 'rmdir', 'sed',
                 'sha256sum', 'sleep', 'stat', 'sync', 'tr', 'wc', 'getprop', 'settings', 'pm', 'taskset', 'nohup']
        for name in names:
            real = shutil.which(name)
            body = f'#!/bin/sh\necho {name} >> "$TEST_ENV/started"\n'
            body += f'exec {shlex.quote(real)} "$@"\n' if real else 'exit 127\n'
            (shim / name).write_text(body)
            os.chmod(shim / name, 0o755)
        process, rounds = self.rounds(3, between='echo -- >> "$TEST_ENV/started"',
                                      path=str(shim) + os.pathsep + os.environ['PATH'])
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        per_round = [chunk.split() for chunk in (self.envdir / 'started').read_text().split('--\n')][:3]
        # The operation lock, untouched by this change: taken and given back.
        lock = ['flock', 'mkdir', 'cat', 'rm', 'rmdir', 'flock']
        # The stand-in helper is a shell script that starts these itself; the real helper starts nothing.
        stand_in = ['sed', 'cat']
        for light in per_round[1:]:
            self.assertEqual(sorted(light), sorted(lock + stand_in), light)
        # The full round, still run once a minute. Since 0.13.4: one sha256sum and one awk for the five files of
        # the folder (five of each before), and nothing started to read the settings (wc, cat and 9 to 17 sed
        # before). Device check and Ayaneo's keys are mocked here; on a device they start programs as before.
        full = per_round[0]
        self.assertEqual((full.count('sha256sum'), full.count('awk'), full.count('wc')), (1, 1, 0))
        # sed: the stand-in helper's own, once.
        self.assertEqual(full.count('sed'), 1)
        self.assertEqual(sorted(set(full)), ['awk', 'cat', 'flock', 'getprop', 'mkdir', 'rm', 'rmdir', 'sed', 'sha256sum', 'stat'])

    def test_guard_record_goes_from_the_full_round_to_its_light_rounds_only(self):
        self.fresh()
        process, rounds = self.rounds(41)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        guards = (self.envdir / 'guards').read_text().split('\n')[:-1]
        # A full round asks the helper for its record; the light rounds after it hand that record back.
        self.assertEqual(guards, (['record'] + [RECORD] * 19) * 2 + ['record'])
        # The record is the one of the last full round, never an older one.
        self.fresh()
        other = RECORD.replace('0000000000000001', '00000000000000aa')
        (self.envdir / 'other').write_text(other)
        process, rounds = self.rounds(9, light_rounds=3, between='[ "$round" != 2 ] || cat "$TEST_ENV/other" > "$TEST_ENV/guard-record"')
        guards = (self.envdir / 'guards').read_text().split('\n')[:-1]
        self.assertEqual(guards, ['record', RECORD, RECORD, RECORD, 'record', other, other, other, 'record'])
        # A helper that gives none, or anything that is not a record: the light rounds bring nothing,
        # and the helper then computes every fingerprint itself.
        one = RECORD.split(':')[0]
        six = ':'.join([one] * 6)
        for name, text, kept in (('one entry', one, True), ('six entries', six, True), ('none', None, False), ('empty', '', False),
                                 ('upper case', RECORD.replace('a', 'A').replace('1', 'B', 1), False),
                                 ('a blank', RECORD[:50] + ' ' + RECORD[51:], False), ('seven entries', six + ':' + one, False),
                                 ('too long', six + '0', False), ('a word', 'record', False), ('quoting', RECORD[:-3] + '$(x', False)):
            with self.subTest(case=name):
                self.fresh()
                if text is None:
                    (self.envdir / 'guard-record').unlink()
                else:
                    (self.envdir / 'guard-record').write_text(text)
                process, rounds = self.rounds(3)
                self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
                guards = (self.envdir / 'guards').read_text().split('\n')[:-1]
                self.assertEqual(guards, ['record', text if kept else '', text if kept else ''])
        # Too long is refused by its length: six whole entries are the most.
        self.assertEqual(len(six), 1061)
        self.assertIn('[ "${#EQ_FIELD}" -gt 1061 ] || EQ_WORKER_GUARD_RECORD=$EQ_FIELD', SOURCE.read_text())
        # Doubled in the helper's answer: two lines never are one record.
        self.fresh()
        (self.envdir / 'guard-record').write_text(RECORD + '\neq_guard=' + RECORD)
        process, rounds = self.rounds(2)
        self.assertEqual((self.envdir / 'guards').read_text().split('\n')[:-1], ['record', ''])

    def test_commands_of_the_app_never_ask_for_or_bring_a_guard_record(self):
        self.fresh()
        for inherited in ('record', RECORD, None):
            with self.subTest(inherited=inherited):
                (self.envdir / 'guards').unlink(missing_ok=True)
                self.env.pop('EQ_GUARD', None)
                if inherited is not None:
                    self.env['EQ_GUARD'] = inherited
                self.on_v2(gains=(1, 2, 3, 4, 5, 6, 7, 8, 9, 10))
                off = self.run_backend('set-v2', 0, 'auto', 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
                self.assertEqual(off.returncode, 0, off.stdout + off.stderr)
                guards = (self.envdir / 'guards').read_text().split('\n')[:-1]
                self.assertGreaterEqual(len(guards), 2)
                # Always set, always empty: whatever the environment held is not passed on.
                self.assertEqual(set(guards), {''})
        native = SOURCE.read_text().split('\neq_native() {', 1)[1].split('\n}\n', 1)[0]
        self.assertIn('EQ_NATIVE_OUTPUT=$(EQ_GUARD=$EQ_WORKER_GUARD LD_LIBRARY_PATH=${EQ_WORKER_LIBRARY_PATH:-$(eq_library_path)} '
                      '"$EQ_RUNTIME/system-eq-native" "$@" 2>&1)', native)
        # Set in two places only: a light round (the kept record) and a full round (the word, and the kept one dropped).
        tick = SOURCE.read_text().split('\neq_worker_tick() {', 1)[1].split('\n}\n', 1)[0]
        self.assertIn('        EQ_WORKER_LIGHT_LEFT=$((EQ_WORKER_LIGHT_LEFT - 1))\n        EQ_WORKER_GUARD=$EQ_WORKER_GUARD_RECORD\n    else\n', tick)
        self.assertIn('        EQ_WORKER_GUARD=record; EQ_WORKER_GUARD_RECORD=\n', tick)
        self.assertEqual(SOURCE.read_text().count('EQ_WORKER_GUARD='), 4)

    def old_and_new(self, body, shell):
        """The same lines run on the functions of 0.13.3 and on the ones of now; (old, new) outputs."""
        outputs = []
        for name, text in (('old', OLD.read_text()), ('new', self.script)):
            script = self.payload / f'compare-{name}.sh'
            script.write_text(text.split('eq_command=${1:-inspect}', 1)[0] + '\n' + body)
            result = subprocess.run(shell + [str(script)], env=self.env, capture_output=True, text=True)
            outputs.append(result.stdout + result.stderr.replace(str(script), 'script') + f'[{result.returncode}]')
        return outputs

    def test_fixture_is_the_script_of_0_13_3(self):
        import hashlib
        self.assertEqual(hashlib.sha256(OLD.read_bytes()).hexdigest(), 'b52e985716f3736071a412bb707a3ccf12526c9552f841d3fe8d6688d8d704ba')

    def test_settings_reader_reads_what_the_one_before_read(self):
        self.fresh()
        v2 = (self.runtime / 'config').read_text()
        self.assertEqual(self.run_backend('set', 1, 2, 0, -1, 0, 1).returncode, 0)
        v1 = (self.runtime / 'config').read_text()
        self.assertIn('version=1\n', v1)
        make = self.payload / 'make-v3.sh'
        make.write_text(self.script.split('eq_command=${1:-inspect}', 1)[0] + """
EQ_VERSION=3; EQ_ENABLED=1; EQ_BOOT=boot-1; EQ_TOKEN=abc-1; EQ_RESTORE=0; EQ_PENDING=0
EQ_GAINS='12 -12 1 -1 2 -2 3 -3 0 4'; EQ_HEADROOM_MODE=manual; EQ_PREAMP_HALF_DB=-24
EQ_GAINS_ULL='-12 -12 -12 -12 -12 -12 -12 -12 -12 -12'; EQ_HEADROOM_MODE_ULL=peak; EQ_PREAMP_HALF_DB_ULL=-48
EQ_GAINS_MEDIA='1 2 3 4 5 6 7 8 9 10'; EQ_HEADROOM_MODE_MEDIA=auto; EQ_PREAMP_HALF_DB_MEDIA=0
eq_config_text
""")
        v3 = subprocess.run(['sh', str(make)], env=self.env, capture_output=True, text=True).stdout
        self.assertIn('gains_media=1 2 3 4 5 6 7 8 9 10\n', v3)
        cases = {}
        for label, text in (('v1', v1), ('v2', v2), ('v3', v3)):
            lines = text.splitlines(keepends=True)
            cases[label] = text
            cases[label + ' other boot'] = text.replace('boot=boot-1', 'boot=boot-2')
            cases[label + ' off'] = text.replace('enabled=1', 'enabled=0')
            cases[label + ' no last line break'] = text[:-1]
            cases[label + ' two line breaks at the end'] = text + '\n'
            cases[label + ' many line breaks at the end'] = text + '\n' * (512 - len(text))
            cases[label + ' one line break too many'] = text + '\n' * (513 - len(text))
            cases[label + ' blank line first'] = '\n' + text
            cases[label + ' blank line inside'] = lines[0] + '\n' + ''.join(lines[1:])
            cases[label + ' windows line ends'] = text.replace('\n', '\r\n')
            cases[label + ' a blank at a line end'] = lines[0].rstrip('\n') + ' \n' + ''.join(lines[1:])
            cases[label + ' a blank at the start'] = ' ' + text
            cases[label + ' unknown line'] = text + 'extra=1\n'
            cases[label + ' a backslash'] = text.replace('boot=boot-1', 'boot=boot\\-1')
            cases[label + ' a backslash at a line end'] = lines[0].rstrip('\n') + '\\\n' + ''.join(lines[1:])
            cases[label + ' a star'] = text.replace('gains=', 'gains=* ', 1)
            cases[label + ' shell text'] = text.replace('boot=boot-1', 'boot=$(id)`id`')
            cases[label + ' padded to 512 without a last line break'] = text + 'x' * (512 - len(text))
            cases[label + ' padded to 511 without a last line break'] = text + 'x' * (511 - len(text))
            cases[label + ' padded to 512 with it'] = text + 'x' * (511 - len(text)) + '\n'
            cases[label + ' padded to 513'] = text + 'x' * (512 - len(text)) + '\n'
            for index, line in enumerate(lines):
                name = line.split('=')[0]
                cases[f'{label} without {name}'] = ''.join(lines[:index] + lines[index + 1:])
                cases[f'{label} doubled {name}'] = ''.join(lines[:index + 1] + lines[index:])
                cases[f'{label} doubled {name} at the end'] = text + line
                cases[f'{label} empty {name}'] = ''.join(lines[:index] + [name + '=\n'] + lines[index + 1:])
                cases[f'{label} {name} moved to the end'] = ''.join(lines[:index] + lines[index + 1:] + [line])
                cases[f'{label} {name} with a second ='] = ''.join(lines[:index] + [line.rstrip('\n') + '=1\n'] + lines[index + 1:])
        cases.update({'empty': '', 'a line break': '\n', 'a word': 'x', 'long': 'x' * 5000 + '\n', 'many lines': 'a=1\n' * 600,
                      'version 4': v2.replace('version=2', 'version=4'), 'enabled 2': v2.replace('enabled=1', 'enabled=2'),
                      'a tab': v2.replace('gains=12 ', 'gains=12\t'), 'gain out of range': v2.replace('gains=12 ', 'gains=13 '),
                      'preamp out of range': v2.replace('preamp_half_db=0', 'preamp_half_db=-49'), 'umlaut': v2.replace('boot-1', 'bööt-1')})
        self.assertGreater(len(cases), 250)
        body = r"""
show() {
    ( eq_read_config
      printf 'read|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s|\n' "$EQ_VERSION" "$EQ_ENABLED" "$EQ_BOOT" "$EQ_GAINS" "$EQ_TOKEN" \
          "$EQ_RESTORE" "$EQ_PENDING" "$EQ_HEADROOM_MODE" "$EQ_PREAMP_HALF_DB" "$EQ_GAINS_ULL" "$EQ_HEADROOM_MODE_ULL" \
          "$EQ_PREAMP_HALF_DB_ULL" "$EQ_GAINS_MEDIA" "$EQ_HEADROOM_MODE_MEDIA" "$EQ_PREAMP_HALF_DB_MEDIA" "${eq_raw-unset}" ) 2>&1
    echo "[$?]"
}
for case_file in "$TEST_ENV"/cases/*; do
    cat "$case_file" > "$TEST_BASE/system-eq/config"
    echo "== ${case_file##*/}"; show
done
rm "$TEST_BASE/system-eq/config"; echo "== no file"; show
"""
        folder = self.envdir / 'cases'
        folder.mkdir()
        names = sorted(cases)
        for index, name in enumerate(names):
            (folder / f'{index:04d}').write_bytes(cases[name].encode())
        keep = (self.runtime / 'config').read_bytes()
        for shell in (['sh'], ['busybox', 'sh']):
            (self.runtime / 'config').write_bytes(keep)
            os.chmod(self.runtime / 'config', 0o600)
            old, new = (dict(zip(names + ['no file'], output.split('== ')[1:])) for output in self.old_and_new(body, shell))
            self.assertEqual(len(old), len(cases) + 1)
            different = sorted(name for name in old if old[name].split('\n', 1)[1] != new[name].split('\n', 1)[1])
            # One difference, and only in the refusal's wording: 512 characters without a last line break
            # were counted as 512 before and are counted as 513 now. Before they were refused one step later.
            self.assertEqual(different, ['v1 padded to 512 without a last line break', 'v2 padded to 512 without a last line break',
                                         'v3 padded to 512 without a last line break'], (shell, [(name, old[name], new[name]) for name in different[:3]]))
            for name in different:
                self.assertIn('[1]', old[name]); self.assertIn('[1]', new[name])
                self.assertNotIn('read|', old[name]); self.assertNotIn('read|', new[name])
                self.assertIn('Invalid speaker EQ settings', new[name])
            # The plain cases are read, the broken ones refused.
            accepted = sorted(name for name in new if 'read|' in new[name])
            self.assertEqual(accepted, sorted(['no file'] + [f'{label}{suffix}' for label in ('v1', 'v2', 'v3') for suffix in (
                '', ' other boot', ' off', ' no last line break', ' two line breaks at the end', ' many line breaks at the end',
                ' restore_pending moved to the end')]))  # the last line already: the same file

    def test_folder_check_accepts_and_refuses_what_the_one_before_did(self):
        self.fresh()
        manifest = (self.runtime / 'files.sha256').read_text()
        lines = manifest.splitlines(keepends=True)
        self.assertEqual(len(lines), 5)
        cases = {'as written': manifest, 'empty': '', 'another line too': manifest + '0' * 64 + '  other\n',
                 'a line of three words too': manifest + '0' * 64 + '  system_eq.sh x\n', 'windows line ends': manifest.replace('\n', '\r\n'),
                 'tabs between': manifest.replace('  ', '\t'), 'one blank between': manifest.replace('  ', ' '), 'reversed': ''.join(reversed(lines))}
        for index, line in enumerate(lines):
            digest, name = line.split()
            rest = lines[:index] + lines[index + 1:]
            cases[f'{name} missing'] = ''.join(rest)
            cases[f'{name} twice'] = manifest + line
            cases[f'{name} twice with another value'] = manifest + '0' * 64 + '  ' + name + '\n'
            cases[f'{name} short'] = ''.join(rest) + digest[:63] + '  ' + name + '\n'
            cases[f'{name} long'] = ''.join(rest) + digest + '0  ' + name + '\n'
            cases[f'{name} upper case'] = ''.join(rest) + digest.upper().replace('0', 'A') + '  ' + name + '\n'
            cases[f'{name} not hex'] = ''.join(rest) + 'g' + digest[1:] + '  ' + name + '\n'
            cases[f'{name} another value'] = ''.join(rest) + ('1' if digest[0] != '1' else '2') + digest[1:] + '  ' + name + '\n'
            cases[f'{name} with a folder'] = ''.join(rest) + digest + '  ./' + name + '\n'
        body = r"""
show() { ( eq_validate_runtime_assets; echo passed ) 2>&1; echo "[$?]"; }
for case_file in "$TEST_ENV"/cases/*; do
    cat "$case_file" > "$TEST_BASE/system-eq/files.sha256"
    echo "== ${case_file##*/}"; show
done
cat "$TEST_ENV/cases/0000" > "$TEST_BASE/system-eq/files.sha256"
for name in system_eq.sh dmgaudio.sh factory_dsp_profiles.sh system-eq-native audio_policy_volumes.original.xml; do
    cp -p "$TEST_BASE/system-eq/$name" "$TEST_ENV/kept"
    printf x >> "$TEST_BASE/system-eq/$name"; echo "== $name changed"; show
    : > "$TEST_BASE/system-eq/$name"; echo "== $name emptied"; show
    rm "$TEST_BASE/system-eq/$name"; echo "== $name gone"; show
    cp -p "$TEST_ENV/kept" "$TEST_BASE/system-eq/$name"
done
echo "== at the end"; show
"""
        folder = self.envdir / 'cases'
        folder.mkdir()
        names = ['as written'] + sorted(name for name in cases if name != 'as written')
        for index, name in enumerate(names):
            (folder / f'{index:04d}').write_bytes(cases[name].encode())
        for shell in (['sh'], ['busybox', 'sh']):
            (self.runtime / 'files.sha256').write_text(manifest)
            old, new = (output.split('== ')[1:] for output in self.old_and_new(body, shell))
            self.assertEqual(len(old), len(names) + 15 + 1)
            self.assertEqual(old, new)
            passed = [names[int(block.split('\n', 1)[0])] for block in new[:len(names)] if 'passed\n[0]' in block]
            self.assertEqual(sorted(passed), ['a line of three words too', 'another line too', 'as written', 'one blank between',
                                              'reversed', 'tabs between'])
            for block in new[len(names):-1]:
                self.assertIn('[1]', block)
            self.assertIn('passed\n[0]', new[-1])


if __name__ == '__main__':
    unittest.main()
