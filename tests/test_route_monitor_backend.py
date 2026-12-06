"""Focused metadata-only overlay backend checks; no ADB or DSP execution."""
import fcntl
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_system_eq_backend as backend_fixture

ROOT = Path(__file__).resolve().parents[1]


class RouteMonitorBackendTest(unittest.TestCase):
    # Reuse only the existing fixture, not its unrelated full EQ test suite.
    manifest = backend_fixture.SystemEqBackendTest.manifest
    run_backend = backend_fixture.SystemEqBackendTest.run_backend
    result = backend_fixture.SystemEqBackendTest.result
    calls = backend_fixture.SystemEqBackendTest.calls
    native_response = backend_fixture.SystemEqBackendTest.native_response

    def setUp(self):
        backend_fixture.SystemEqBackendTest.setUp(self)
        self.payload.chmod(0o700)
        self.native_response('eq_monitor=1\neq_supported=1\neq_route_count=0\n'
                             'eq_active_count=0\neq_unknown_count=0\neq_status=idle\n'
                             'error=none\nsuccess=1\n', 0)
        for file in self.payload.iterdir():
            if file.is_file():
                file.chmod(0o700 if file.name == 'system-eq-native' else 0o600)

    def owned_base(self):
        self.base.mkdir(mode=0o700)
        (self.base / 'owner').write_text('dmg_audio_fix_v1\n')
        (self.base / 'owner').chmod(0o600)

    def test_first_use_monitor_never_creates_root_state_or_runtime(self):
        result = self.run_backend('monitor')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.result(result)['eq_status'], 'idle')
        self.assertEqual(self.calls(), ['--routes|'])
        self.assertFalse(self.base.exists())
        self.assertFalse((self.envdir / 'spawns').exists())

    def test_existing_journal_and_configuration_are_not_read_or_modified(self):
        self.owned_base()
        self.runtime.mkdir(mode=0o700)
        # Deliberately invalid data would fail any normal EQ config/journal read.
        for name in ('config', 'journal.bin'):
            (self.runtime / name).write_bytes(b'untouched invalid old bytes')
        before = {p.name: p.read_bytes() for p in self.runtime.iterdir()}
        result = self.run_backend('monitor')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.runtime.iterdir()})
        self.assertFalse((self.base / 'state').exists())
        self.assertFalse((self.base / 'operation.lock').exists())

    def test_busy_operation_skips_native_without_waiting(self):
        self.owned_base()
        with (self.base / 'operation.guard').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = self.run_backend('monitor')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.result(result)['operation_busy'], '1')
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.runtime.exists())

    def test_tampered_or_unprotected_source_never_executes(self):
        for issue in ('checksum', 'symlink', 'mode'):
            with self.subTest(issue=issue):
                native = self.payload / 'system-eq-native'
                original = native.read_bytes()
                if issue == 'checksum':
                    native.write_bytes(original + b'\n# tampered\n')
                elif issue == 'mode':
                    native.chmod(0o777)
                else:
                    native.rename(self.payload / 'real-native')
                    native.symlink_to('real-native')
                result = self.run_backend('monitor')
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.calls(), [])
                self.assertFalse(self.base.exists())
                native.unlink()
                native.write_bytes(original)
                native.chmod(0o700)

    def test_unowned_base_and_unexpected_arguments_are_rejected(self):
        self.base.mkdir()
        for arguments in [('monitor',), ('monitor', '--apply')]:
            result = self.run_backend(*arguments)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(self.calls(), [])


class RouteMonitorNativeTest(unittest.TestCase):
    def test_metadata_protocol_without_journal_or_dsp_calls(self):
        source = (ROOT / 'tools/native/system_eq.c').read_text()
        monitor = source.split('static void print_monitor_route(', 1)[1].split(
            'static void print_rejected_routes(', 1)[0]
        monitor = 'static void print_monitor_route(' + monitor
        for forbidden in ('journal_', 'dlopen', 'dlsym', 'get_state', 'set_one', 'run_route'):
            self.assertNotIn(forbidden, monitor)
        entry = source.split('static int eq_main(', 1)[1]
        # Monitoring returns before any request is parsed (parse_request wraps parse_arguments).
        self.assertLess(entry.index('return monitor_routes()'), entry.index('parse_request('))
        self.assertNotIn('parse_arguments(', entry.split('parse_request(', 1)[0])
        harness = r'''
#define _GNU_SOURCE
#define DMG_EQ_HOST_TEST
#include "eq_engine.h"
static struct eq_snapshot fixture;
static int test_guard=1, test_discovery=1;
static int support_guard(void){return test_guard;}
static int monitor_discover(struct eq_snapshot *out){*out=fixture;eq_discovery_error="fixture_changed";return test_discovery;}
#define discover monitor_discover
''' + monitor + r'''
int main(int argc,char **argv){
 int scenario=argc>1?atoi(argv[1]):0;
 if(scenario==4)test_guard=0;
 if(scenario==5)test_discovery=0;
 if(scenario==1 || scenario==3){fixture.count=1;struct eq_route *r=&fixture.routes[0];r->profile=1;r->session_id=125;r->media[0]=48000;r->media[1]=2;r->media[2]=5;r->device_media[0]=48000;r->device_media[1]=2;r->device_media[2]=3;r->device_media[3]=1;}
 if(scenario==2 || scenario==3 || scenario==6){fixture.unknown_speakers=1;struct eq_rejected_route *r=&fixture.rejected[0];r->session_id=126;r->profile=3;r->profile_known=scenario!=6;r->reasons=scenario==6?EQ_REJECT_GRAPH:EQ_REJECT_RATE|EQ_REJECT_DEVICE_MEDIA;r->media[0]=44100;r->media[1]=2;r->media[2]=2;r->device_media[0]=48000;r->device_media[1]=2;r->device_media[2]=2;r->device_media[3]=1;}
 return monitor_routes();
}
'''
        with tempfile.TemporaryDirectory(prefix='route-monitor-native-') as tmp:
            cfile, binary = Path(tmp) / 'check.c', Path(tmp) / 'check'
            cfile.write_text(harness)
            build = subprocess.run(['gcc', '-std=c11', '-O1', '-g',
                                    '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                                    '-I', str(ROOT / 'tools/native'), str(cfile), '-ldl',
                                    '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            expected = ['idle', 'routes_supported', 'unsupported_active_route', 'mixed_routes',
                        'unsupported', 'waiting_for_stable_route', 'unsupported_active_route']
            for index, status in enumerate(expected):
                with self.subTest(status=status, index=index):
                    result = subprocess.run([str(binary), str(index)], capture_output=True,
                                            text=True, timeout=12)
                    values = dict(line.split('=', 1) for line in result.stdout.splitlines())
                    self.assertEqual(result.stderr, '')
                    self.assertEqual(values['eq_monitor'], '1')
                    self.assertEqual(values['eq_status'], status)
                    self.assertEqual(values['success'], '0' if index in (4, 5) else '1')
                    if index == 2:
                        self.assertEqual(values['route_0_path'], 'media_shared')
                        self.assertEqual(values['route_0_source_rate'], '44100')
                        self.assertEqual(values['route_0_device_format'], '2')
                        self.assertEqual(values['route_0_reason_flags'], '576')
                    if index == 6:
                        self.assertEqual(values['route_0_path'], 'unknown')


if __name__ == '__main__':
    unittest.main()
