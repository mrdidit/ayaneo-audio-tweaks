"""Read-only compatibility exporter tests with mocked Android command boundaries.

A temporary copy rewrites only fixed device paths to fixture roots. The shipped
collector has no environment switch for exporting arbitrary/private paths.
"""
import hashlib
import json
import os
import shutil
import re
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COLLECTOR = ROOT / 'app/src/main/assets/payload/collect_compatibility.sh'
VENDOR_FILES = (
    'etc/audio_policy_volumes.xml',
    'etc/default_volume_tables.xml',
    'etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml',
    'etc/audio/sku_kalama_qssi/audio_policy_configuration.xml',
    'etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb',
)
EQ_LIBRARIES = ('libagmclient.so', 'libagm.so', 'libar-gsl.so', 'vendor.qti.hardware.AGMIPC@1.0-impl.so')
OPTIONAL_VENDOR_FILES = ('etc/audio/sku_kalama/resourcemanager_kalama_qrd.xml', 'etc/usecaseKvManager.xml')


class CompatibilityCollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.files = self.root / 'app/files'
        self.payload = self.files / 'payload'
        self.payload.mkdir(parents=True)
        self.dest = self.files / 'compatibility-12345678-1234-1234-1234-123456789abc'
        self.dest.mkdir()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.log = self.root / 'calls.jsonl'
        self.env = {**os.environ, 'PATH': str(self.bin) + ':' + os.environ['PATH'],
                    'MOCK_ROOT': str(self.root), 'MOCK_LOG': str(self.log),
                    'MOCK_DEST': str(self.dest)}
        self.write(self.payload / 'probe.dex', b'read-only probe')
        for relative in VENDOR_FILES:
            self.write(self.root / 'vendor' / relative, 'fixture ' + relative)
        for library in EQ_LIBRARIES:
            self.write(self.root / 'vendor/lib64' / library, 'fixture library ' + library)
        self.base_apk = self.root / 'data/app/~~token/com.ayaneo.gamewindow-token/base.apk'
        self.split_apk = self.base_apk.with_name('split_config.arm64_v8a.apk')
        self.write(self.base_apk, b'GameWindow base')
        self.write(self.split_apk, b'GameWindow split')
        self.env['MOCK_PM_PATHS'] = f'package:{self.base_apk}\npackage:{self.split_apk}\n'
        self.write(self.root / 'proc/mounts',
                   '/private/source /vendor ext4 ro 0 0\n'
                   '/private/source /data/user/0/private ext4 rw 0 0\n')
        (self.root / 'data/vendor/audio/acdbdata').mkdir(parents=True)
        self.write(self.root / 'data/adb/dmg_audio_fix/state/config', 'enabled=1\neq=off\n')
        self.write(self.root / 'data/adb/modules/audio/module.prop',
                   'id=audio\nname=Audio test\nversion=1.0\nversionCode=1\nauthor=Private Person\n')
        self.write(self.root / 'data/adb/modules/audio/system/vendor/etc/audio_policy_volumes.xml', 'existing overlay')
        self.write(self.root / 'data/adb/modules/audio/disable', '')
        self.write(self.root / 'data/adb/modules/unrelated/module.prop', 'name=Do not export\n')
        script = COLLECTOR.read_text()
        # Fixture relocation is test-only; production paths are all literal.
        script = re.sub(r'(?<![A-Za-z0-9_$}])(/system_ext|/system|/product|/vendor|/data|/proc/mounts)(?=/|[\s";]|$)',
                        lambda match: str(self.root) + match[0], script)
        self.script = self.payload / COLLECTOR.name
        self.script.write_text(script)
        mock = self.bin / 'android-mock'
        mock.write_text('#!' + sys.executable + '\n' + r'''
import json, os, pathlib, resource, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
line = json.dumps([name, *args]) + '\n'
log = pathlib.Path(os.environ['MOCK_LOG'])
limit = resource.getrlimit(resource.RLIMIT_FSIZE)[0]
if limit == resource.RLIM_INFINITY or (log.stat().st_size if log.exists() else 0) + len(line.encode()) <= limit:
    with log.open('a') as f: f.write(line)
def fail():
    print('unexpected mock call', file=sys.stderr)
    sys.exit(98)
if name == 'id':
    print(os.environ.get('MOCK_UID', '0')); sys.exit()
if name == 'stat':
    if args[:2] == ['-c', '%u:%g']:
        parent = pathlib.Path(os.environ['MOCK_DEST']).parent
        key = 'MOCK_PARENT_OWNER' if pathlib.Path(args[2]) == parent and os.environ.get('MOCK_PARENT_OWNER') else 'MOCK_OWNER'
        print(os.environ.get(key, '10123:10123')); sys.exit()
    if args[:2] == ['-c', '%s'] and os.environ.get('MOCK_OVERSIZED') == args[2]:
        print(134217729); sys.exit()
    os.execv('/usr/bin/stat', ['stat', *args])
if name == 'find':
    if args[0].endswith('/data/vendor/audio/acdbdata/delta') and os.environ.get('MOCK_DELTA_READFAIL'): sys.exit(1)
    os.execv('/usr/bin/find', ['find', *args])
if name == 'chown':
    if args != ['-R', '10123:10123', os.environ['MOCK_DEST']] and args != ['10123:10123', *[os.environ['MOCK_DEST'] + '/' + d for d in ('vendor', 'gamewindow', 'snapshots', 'state')]]: fail()
    sys.exit()
if name in ('cp', 'chmod'):
    target = pathlib.Path(args[-1])
    dest = pathlib.Path(os.environ['MOCK_DEST'])
    if target != dest and dest not in target.parents: fail()
    os.execv('/usr/bin/' + name, [name, *args])
if name == 'getprop':
    props = {'ro.product.model': os.environ.get('MOCK_MODEL', 'Pocket DMG'), 'ro.product.device.type': 'AR02',
             'ro.build.display.id': '01.00_20260303_private_user',
             'ro.build.fingerprint': 'AYANEO/AR02/0303:user/release-keys'}
    if not args or 'serial' in args[0]: fail()
    print('' if os.environ.get('MOCK_MISSING_PROP') == args[0] else props.get(args[0], 'fixture')); sys.exit()
if name == 'settings':
    if args[:4] != ['--user', '0', 'get', 'system'] or args[4] not in (
        'ayaneo/share/equalizer_enabled', 'ayaneo/setting/equalizer_enabled'): fail()
    print('0'); sys.exit()
if name == 'magisk':
    if args != ['-v']: fail()
    print('30.0'); sys.exit()
if name == 'pm':
    if args != ['path', 'com.ayaneo.gamewindow']: fail()
    print(os.environ['MOCK_PM_PATHS'], end=''); sys.exit()
if name == 'dumpsys':
    if args == ['-t', '5', 'package', 'com.ayaneo.gamewindow']:
        print('  versionCode=186 minSdk=26\n  versionName=1.5.66\n  private_permissions=SECRET')
    elif args == ['-t', '5', 'media.audio_flinger']:
        print('DUMP TIMEOUT' if os.environ.get('MOCK_DUMP_ERROR') else 'Libraries loaded:\nOutput thread 0x1 type MIXER\nTimeCheck\nretired[0]')
    else: fail()
    sys.exit()
if name == 'tinymix':
    if args: fail()
    if os.environ.get('MOCK_LARGE') == 'tinymix':
        sys.stdout.write('X' * (4 * 1024 * 1024))
    else: print('Number of controls: 1\n0 INT 2 Speaker Digital Volume 84 84')
    sys.exit()
if name == 'app_process':
    if args[1:] != ['AudioProbe', 'inspect']: fail()
    for i in range(16): print('curve_' + str(i) + '=' + str(i - 15))
    print('probe_ok=1'); sys.exit()
if name == 'timeout':
    command = args[3:] if args[:2] == ['-k', '1'] else args[1:]
    if os.environ.get('MOCK_TIMEOUT') in (command[0], 'all'): sys.exit(124)
    os.execvp(command[0], command)
fail()
''')
        mock.chmod(0o755)
        for command in ('id', 'stat', 'find', 'chown', 'chmod', 'cp', 'getprop', 'settings',
                        'magisk', 'pm', 'dumpsys', 'tinymix', 'app_process', 'timeout'):
            (self.bin / command).symlink_to(mock)

    @staticmethod
    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())

    def device_snapshot(self):
        return {str(p): p.read_bytes() for part in ('data', 'vendor', 'proc')
                for p in (self.root / part).rglob('*') if p.is_file()}

    def run_collector(self, destination=None):
        before = self.device_snapshot()
        result = subprocess.run(['sh', str(self.script), str(destination or self.dest)],
                                env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(before, self.device_snapshot(), 'collector changed device state')
        return result

    def assert_success(self, partial='0'):
        result = self.run_collector()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('success=1\n', result.stdout)
        self.assertIn('compatibility_partial=' + partial + '\n', result.stdout)
        self.assertIn('compatibility_file_count=' + str(len([p for p in self.dest.rglob('*') if p.is_file()])), result.stdout)
        return result

    def test_unsupported_firmware_collects_full_evidence_without_approval_bypass(self):
        self.assert_success()
        report = (self.dest / 'report.txt').read_text()
        self.assertIn('01.00_20260303_private_user', report)
        self.assertIn('does not establish compatibility', report)
        self.assertIn('acdb_delta=absent', report)
        for relative in VENDOR_FILES:
            self.assertEqual((self.root / 'vendor' / relative).read_bytes(),
                             (self.dest / 'vendor' / Path(relative).name).read_bytes())
        self.assertEqual(self.base_apk.read_bytes(), (self.dest / 'gamewindow/apk-1.apk').read_bytes())
        self.assertEqual(self.split_apk.read_bytes(), (self.dest / 'gamewindow/apk-2.apk').read_bytes())
        sources = (self.dest / 'sources.tsv').read_text()
        self.assertIn(str(self.base_apk), sources)
        self.assertIn(str(self.root / 'vendor/etc/audio_policy_volumes.xml'), sources)
        for line in (self.dest / 'SHA256SUMS').read_text().splitlines():
            digest, filename = line.split('  ', 1)
            self.assertEqual(digest, hashlib.sha256((self.dest / filename).read_bytes()).hexdigest())
        combined = '\n'.join(p.read_text() for p in self.dest.rglob('*.txt'))
        self.assertNotIn('SECRET', combined)
        self.assertNotIn('Private Person', combined)
        self.assertNotIn('Do not export', combined)
        self.assertNotIn('/private/source', combined)
        self.assertIn('state=disabled', report)
        self.assertFalse(list(self.dest.rglob('*raw*')))
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(len([c for c in calls if c[0] == 'settings']), 2)
        self.assertEqual([c for c in calls if c[0] == 'tinymix'], [['tinymix']])

    def test_collects_what_speaker_eq_and_the_app_itself_depend_on(self):
        self.write(self.root / 'data/adb/dmg_audio_fix/system-eq/config', 'EQ_ENABLED=1\n')
        self.write(self.root / 'data/adb/modules/dmg_audio_fix/module.prop',
                   'id=dmg_audio_fix\nversion=0.5.2\nversionCode=19\nauthor=Private Person\n')
        self.write(self.root / 'data/adb/modules/dmg_audio_fix/system/vendor/etc/audio_policy_volumes.xml', 'own overlay')
        self.write(self.root / 'vendor' / OPTIONAL_VENDOR_FILES[0], 'route map')
        self.assert_success()
        report = (self.dest / 'report.txt').read_text()
        self.assertIn('Format: 2', report)
        for library in EQ_LIBRARIES:
            copied = self.dest / 'vendor' / library
            self.assertEqual(copied.read_bytes(), (self.root / 'vendor/lib64' / library).read_bytes())
            self.assertIn(library + '=' + hashlib.sha256(copied.read_bytes()).hexdigest(), report)
        self.assertEqual((self.dest / 'vendor/resourcemanager_kalama_qrd.xml').read_text(), 'route map')
        # A file this firmware does not have is named, and is not a gap in the report.
        self.assertIn('Not present: ' + str(self.root / 'vendor' / OPTIONAL_VENDOR_FILES[1]), report)
        self.assertEqual((self.dest / 'state/tweaks-config.txt').read_text(), 'enabled=1\neq=off\n')
        self.assertEqual((self.dest / 'state/speaker-eq-config.txt').read_text(), 'EQ_ENABLED=1\n')
        self.assertIn('own_module=enabled', report)
        self.assertIn('own_module_update=absent', report)
        self.assertIn('  version=0.5.2', report)
        self.assertIn(hashlib.sha256(b'own overlay').hexdigest() + ' system/vendor/etc/audio_policy_volumes.xml', report)
        self.assertNotIn('Private Person', report)

    def test_fit_elite_files_are_collected_on_that_model_only(self):
        sun = {'etc/audio/audio_module_config_primary.xml': 'audio_module_config_primary.xml',
               'etc/audio/sku_sun/mixer_paths_sun_qrd_sku2.xml': 'mixer_paths_sun_qrd_sku2.xml',
               'etc/audio/sku_sun/resourcemanager_sun_qrd_sku2.xml': 'resourcemanager_sun_qrd_sku2.xml',
               'etc/acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb': 'QRD_sun_sku2_acdb_cal.acdb'}
        self.assert_success()
        report = (self.dest / 'report.txt').read_text()
        self.assertNotIn('sun_qrd_sku2', report)
        self.assertNotIn('audio_module_config_primary', report)
        for relative, name in sun.items():
            self.write(self.root / 'vendor' / relative, 'fit ' + name)
        for entry in list(self.dest.iterdir()):
            shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
        self.env['MOCK_MODEL'] = 'Pocket FIT Elite'
        self.assert_success()
        for relative, name in sun.items():
            self.assertEqual((self.dest / 'vendor' / name).read_text(), 'fit ' + name)

    def test_missing_eq_library_is_partial(self):
        (self.root / 'vendor/lib64' / EQ_LIBRARIES[1]).unlink()
        self.assert_success('1')
        self.assertIn('libagm.so (missing', (self.dest / 'report.txt').read_text())
        self.assertTrue((self.dest / 'vendor' / EQ_LIBRARIES[0]).is_file())

    def test_app_state_is_optional_before_first_use(self):
        import shutil
        shutil.rmtree(self.root / 'data/adb/dmg_audio_fix')
        self.assert_success()
        self.assertIn('own_state=absent', (self.dest / 'report.txt').read_text())
        self.assertEqual(list((self.dest / 'state').iterdir()), [])

    def test_missing_vendor_file_is_partial_and_other_evidence_survives(self):
        (self.root / 'vendor' / VENDOR_FILES[0]).unlink()
        self.assert_success('1')
        self.assertIn('audio_policy_volumes.xml (missing', (self.dest / 'report.txt').read_text())
        self.assertTrue((self.dest / 'gamewindow/apk-1.apk').is_file())

    def test_timeout_is_partial_and_does_not_reconfigure_audio(self):
        self.env['MOCK_TIMEOUT'] = 'tinymix'
        self.assert_success('1')
        self.assertIn('tinymix (exit 124', (self.dest / 'report.txt').read_text())

    def test_snapshot_file_size_is_bounded(self):
        self.env['MOCK_LARGE'] = 'tinymix'
        self.assert_success('1')
        self.assertLessEqual((self.dest / 'snapshots/tinymix.txt').stat().st_size, 2 * 1024 * 1024)

    def test_rejects_private_or_traversal_pm_paths(self):
        secret = self.root / 'data/user/0/other/private.apk'
        self.write(secret, 'DO NOT COPY')
        self.env['MOCK_PM_PATHS'] = f'package:{secret}\npackage:{self.base_apk.parent}/../../../user/0/other/private.apk\n'
        self.assert_success('1')
        self.assertFalse(list((self.dest / 'gamewindow').glob('*.apk')))
        self.assertNotIn('DO NOT COPY', (self.dest / 'report.txt').read_text())

    def test_rejects_symlinked_apk(self):
        self.base_apk.unlink()
        self.base_apk.symlink_to(self.split_apk)
        self.env['MOCK_PM_PATHS'] = f'package:{self.base_apk}\n'
        self.assert_success('1')
        self.assertFalse(list((self.dest / 'gamewindow').glob('*.apk')))

    def test_apk_per_file_size_limit(self):
        self.env['MOCK_OVERSIZED'] = str(self.base_apk)
        self.assert_success('1')
        self.assertIn('export size limit reached', (self.dest / 'report.txt').read_text())
        self.assertEqual(len(list((self.dest / 'gamewindow').glob('*.apk'))), 1)

    def test_delta_records_presence_without_contents(self):
        self.write(self.root / 'data/vendor/audio/acdbdata/delta/private', 'DO NOT COPY DELTA')
        self.assert_success()
        self.assertIn('acdb_delta=present_nonempty', (self.dest / 'report.txt').read_text())
        self.assertFalse(any(p.name == 'private' for p in self.dest.rglob('*')))

    def test_missing_identity_property_is_partial(self):
        self.env['MOCK_MISSING_PROP'] = 'ro.build.display.id'
        self.assert_success('1')
        self.assertIn('Required firmware property', (self.dest / 'report.txt').read_text())

    def test_audio_flinger_timeout_text_with_success_exit_is_partial(self):
        self.env['MOCK_DUMP_ERROR'] = '1'
        self.assert_success('1')
        self.assertIn('AudioFlinger returned an empty, error or timeout response', (self.dest / 'report.txt').read_text())

    def test_missing_delta_parent_is_unknown_not_absent(self):
        (self.root / 'data/vendor/audio/acdbdata').rmdir()
        self.assert_success('1')
        self.assertIn('acdb_delta=unknown', (self.dest / 'report.txt').read_text())

    def test_unreadable_delta_is_unknown_not_empty(self):
        (self.root / 'data/vendor/audio/acdbdata/delta').mkdir()
        self.env['MOCK_DELTA_READFAIL'] = '1'
        self.assert_success('1')
        self.assertIn('acdb_delta=unknown', (self.dest / 'report.txt').read_text())

    def test_destination_owner_must_match_parent_app(self):
        self.env['MOCK_PARENT_OWNER'] = '10124:10124'
        self.assert_rejected()
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_aggregate_copy_budget(self):
        self.script.write_text(self.script.read_text().replace('-gt 167772160', '-gt 200'))
        self.assert_success('1')
        self.assertIn('combined file export exceeds', (self.dest / 'report.txt').read_text())
        copied = list((self.dest / 'vendor').glob('*')) + list((self.dest / 'gamewindow').glob('*.apk'))
        self.assertLessEqual(sum(p.stat().st_size for p in copied), 200)

    def assert_rejected(self, destination=None):
        result = self.run_collector(destination)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('success=0', result.stdout)
        return result

    def test_non_root_refused_before_any_writes(self):
        self.env['MOCK_UID'] = '10123'
        self.assert_rejected()
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_root_owned_destination_refused(self):
        self.env['MOCK_OWNER'] = '0:0'
        self.assert_rejected()
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_nonempty_destination_refused_without_overwriting(self):
        self.write(self.dest / 'existing.txt', 'preserve me')
        self.assert_rejected()
        self.assertEqual((self.dest / 'existing.txt').read_text(), 'preserve me')
        self.assertEqual(len(list(self.dest.iterdir())), 1)

    def test_external_destination_refused(self):
        external = self.root / 'compatibility-elsewhere'
        external.mkdir()
        self.assert_rejected(external)
        self.assertEqual(list(external.iterdir()), [])

    def test_symlink_destination_refused(self):
        link = self.files / 'compatibility-link'
        link.symlink_to(self.dest, target_is_directory=True)
        self.assert_rejected(link)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_nested_destination_refused(self):
        nested = self.files / 'subdir/compatibility-nested'
        nested.mkdir(parents=True)
        self.assert_rejected(nested)
        self.assertEqual(list(nested.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
