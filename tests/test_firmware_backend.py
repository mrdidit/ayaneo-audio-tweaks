"""Offline firmware isolation, overlay and built-in curve integration checks."""
from pathlib import Path
import hashlib
import json
import shlex
import shutil
import unittest

import refusals

import test_expander_backend as existing

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
FW = {'0708': '01.00_20250708_private_user', '0303': '01.00_20260303_private_user'}
SHARED = {'volume': 'audio_policy_volumes.original.xml',
          'mixer': 'mixer_paths_kalama_qrd_dvt.original.xml'}
SPECIFIC = {'table': 'default_volume_tables.xml', 'primary': 'audio_policy_configuration.original.xml'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def config_dir(profile):
    return PAYLOAD / 'config' / ('0303' if profile == '0303' else '')


def profile_hashes(profile):
    cfg = config_dir(profile)
    hashes = {k: digest(PAYLOAD / 'config' / file) for k, file in SHARED.items()}
    hashes.update({k: digest(cfg / file) for k, file in SPECIFIC.items()})
    manifest = json.loads((cfg / 'expander-variants.json').read_text())
    hashes['acdb'] = manifest['source']['sha256']
    return hashes


class FirmwareBackendTests(unittest.TestCase):
    setUp = existing.ExpanderBackendTests.setUp
    run_backend = existing.ExpanderBackendTests.run_backend
    own_module = existing.ExpanderBackendTests.own_module

    def select(self, profile):
        return 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\nselect_firmware_profile ' + FW[profile] + '\n'

    def support_mocks(self, profile, *, overrides=None, firmware=None):
        hashes = profile_hashes(profile)
        hashes.update(overrides or {})
        declarations = '\n'.join('TEST_' + key.upper() + '=' + shlex.quote(value) for key, value in hashes.items())
        return 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\n' + declarations + '\n' + '''
getprop() {
    case "$1" in
        ro.product.model) printf 'Pocket DMG';;
        ro.product.device.type) printf AR02;;
        ro.build.display.id) printf '%s' ''' + shlex.quote(firmware or FW[profile]) + ''';;
        *) return 99;;
    esac
}
gamewindow_compatible() { return 0; }
file_sha256() {
    case "$1" in
        "$VENDOR_ACDB") printf '%s' "$TEST_ACDB";;
        "$VENDOR_VOLUME") printf '%s' "$TEST_VOLUME";;
        "$VENDOR_MIXER") printf '%s' "$TEST_MIXER";;
        "$VENDOR_PRIMARY") printf '%s' "$TEST_PRIMARY";;
        /vendor/etc/default_volume_tables.xml) printf '%s' "$TEST_TABLE";;
        *) sha256sum "$1" | awk '{print $1}';;
    esac
}
'''

    def report_mocks(self):
        return '''
is_root() { return 0; }
has_magisk() { return 0; }
gate_status() { GATE_STATUS=original; }
quiet_status() { QUIET_STATUS=original; }
dumpsys() { printf 'idle snapshot'; }
precision_runtime() { printf idle; }
eq_presence() { printf absent; }
setting() { printf 0; }
'''

    def test_profile_selection_resets_all_hashes_and_paths(self):
        expected = profile_hashes('0708')
        result = self.run_backend(self.select('0303') + self.select('0708') + '''
printf '%s %s %s %s %s %s\\n' "$FIRMWARE_PROFILE" "$FIRMWARE_TESTING" "$VOLUME_BUILTIN_PROFILE" "$TABLE_ORIGINAL" "$PRIMARY_ORIGINAL" "$ACDB_ORIGINAL"
[ -z "$PROFILE_SUFFIX" ]
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"0708 0 0 {expected['table']} {expected['primary']} {expected['acdb']}")
        result = self.run_backend(self.select('0303') + '''
if select_firmware_profile 01.00_unknown; then exit 98; fi
printf '%s %s %s\\n' "$FIRMWARE_PROFILE" "$VOLUME_BUILTIN_PROFILE" "$ACDB_ORIGINAL"
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'unknown 0 ' + expected['acdb'])

    def test_stock_profiles_are_accepted_and_all_payload_hashes_validate(self):
        for profile in FW:
            with self.subTest(profile=profile):
                result = self.run_backend(self.support_mocks(profile) + '''
support_check || exit 92
validate_payload
printf '%s %s %s\\n' "$FIRMWARE_PROFILE" "$FIRMWARE_TESTING" "$VOLUME_BUILTIN"
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                expected = f"{profile} " + ('1 1' if profile == '0303' else '0 0')
                self.assertEqual(result.stdout.strip(), expected)

    def test_each_foreign_stock_or_patched_file_is_rejected(self):
        for profile, foreign in [('0708', '0303'), ('0303', '0708')]:
            for key in SPECIFIC.keys() | {'acdb'}:
                refusals.assert_refused(self, self.support_mocks(profile, overrides={key: profile_hashes(foreign)[key]}) + '\nsupport_check\n',
                                        refusals.TABLE, refusals.CALIBRATION, refusals.UNOWNED, message=(profile, key))
            self.own_module()
            for mask in range(1, 8):
                foreign_hash = digest(config_dir(foreign) / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')
                refusals.assert_refused(self, self.support_mocks(profile, overrides={'acdb': foreign_hash}) + '\nsupport_check\n',
                                        refusals.CALIBRATION, message=(profile, mask))
            foreign_hash = digest(config_dir(foreign) / 'audio_policy_configuration.pcm8_24.xml')
            result = self.run_backend(self.support_mocks(profile, overrides={'primary': foreign_hash}) + '\nsupport_check\n')
            # The two policies differ only in the low latency speaker route: each is the other's
            # game path variant, accepted only from the app's module.
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            shutil.rmtree(self.directory / 'module')

    def test_only_exact_firmware_ids_are_accepted(self):
        for firmware in ['01.00_20250303_private_user', '01.00_20260303_private_user_modified', '0303', '']:
            refusals.assert_refused(self, self.support_mocks('0303', firmware=firmware or 'unknown') + '\nsupport_check\n',
                                    refusals.IDENTITY, message=firmware)

    def test_unknown_apk_still_blocks_both_firmware_profiles(self):
        for profile in FW:
            refusals.assert_refused(self, self.support_mocks(profile) + '\ngamewindow_compatible() { return 1; }\nsupport_check\n',
                                    refusals.GAMEWINDOW, message=profile)

    def test_owned_matching_patches_accepted_and_unowned_rejected(self):
        for profile in FW:
            for mask in range(1, 8):
                patched = digest(config_dir(profile) / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')
                body = self.support_mocks(profile, overrides={'acdb': patched}) + '\nsupport_check\n'
                refusals.assert_refused(self, body, refusals.UNOWNED, message=(profile, mask))
                self.own_module()
                result = self.run_backend(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                shutil.rmtree(self.directory / 'module')

    def test_all_masks_stage_only_the_selected_firmware_files(self):
        for profile in FW:
            for mask in range(8):
                bits = ' '.join(str((mask >> bit) & 1) for bit in range(3))
                with self.subTest(profile=profile, mask=mask):
                    module = self.directory / 'module'
                    shutil.rmtree(module, ignore_errors=True)
                    shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                    result = self.run_backend(self.select(profile) + f'''
begin_apply_transaction
stage_module 1 1 1 0 {bits}
APPLY_PENDING=0
''')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    vendor = module / 'system/vendor/etc'
                    expected = {
                        'audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml': PAYLOAD / 'config/mixer_paths_kalama_qrd_dvt.fixed.xml',
                        'audio/sku_kalama_qssi/audio_policy_configuration.xml': config_dir(profile) / 'audio_policy_configuration.pcm8_24.xml',
                    }
                    if profile == '0708':
                        expected['audio_policy_volumes.xml'] = PAYLOAD / 'config/audio_policy_volumes.fixed.xml'
                    if mask:
                        expected['acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb'] = config_dir(profile) / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                    actual = {p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_file()}
                    self.assertEqual(actual, set(expected))
                    for target, source in expected.items():
                        self.assertEqual((vendor / target).read_bytes(), source.read_bytes())
                    self.assertEqual((module / 'backend/dmgaudio.sh').read_bytes(), (PAYLOAD / 'dmgaudio.sh').read_bytes())

    def test_0303_builtin_curve_does_not_report_pending_or_request_volume_overlay(self):
        self.own_module()
        (self.state / 'config').write_text('enabled=1\nvolume=1\ngate=0\nprecision=0\neq=aya\n')
        result = self.run_backend(self.support_mocks('0303') + self.report_mocks() + '\nreport\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        for key, value in {'supported':'1', 'volume_builtin':'1', 'volume_requested':'0', 'volume_state':'firmware_fixed', 'reboot_required':'0', 'firmware_testing':'1'}.items():
            self.assertEqual(fields[key], value, result.stdout)

    def test_report_says_when_a_restart_cannot_load_the_saved_tweaks(self):
        # The saved choices ask for the noise gate, the stock files are loaded: a restart is pending
        # only if they were applied since the device started. Otherwise the module no longer holds
        # them (it was removed, or replaced by the stock starter module) and no restart will help.
        self.own_module()
        cases = [('enabled=1\ngate=1\npending_boot_id=this-boot\n', '1', '0'),
                 ('enabled=1\ngate=1\npending_boot_id=an-earlier-boot\n', '1', '1'),
                 ('enabled=1\ngate=1\n', '1', '1'),
                 ('enabled=1\ngate=0\npending_boot_id=an-earlier-boot\n', '0', '0'),
                 ('enabled=0\ngate=0\npending_boot_id=an-earlier-boot\n', '0', '0')]
        for config, restart, not_loaded in cases:
            with self.subTest(config=config):
                (self.state / 'config').write_text('volume=0\nprecision=0\neq=aya\n' + config)
                result = self.run_backend(self.support_mocks('0303') + self.report_mocks()
                                          + '\nboot_id() { printf this-boot; }\nreport\n')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
                self.assertEqual((fields['reboot_required'], fields['saved_not_loaded']), (restart, not_loaded), result.stdout)

    def test_builtin_curve_not_claimed_for_unknown_tables_or_mapping(self):
        for key in ['table', 'volume']:
            result = self.run_backend(self.support_mocks('0303', overrides={key:'unknown'}) + self.report_mocks() + '\nreport\n')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
            self.assertEqual(fields['volume_builtin'], '0')
            self.assertEqual(fields['supported'], '0')
            self.assertNotIn('firmware_fixed', fields['volume_state'])

    def test_builtin_curve_probe_and_boot_worker_need_no_config_assets(self):
        curve = (ROOT / 'diagnostics/firmware/20260303/compatibility-20261121-1930/snapshots/speaker-volume-curve.txt').read_text()
        probe_mock = '\napp_process() { printf %s ' + shlex.quote(curve) + '; }\nDO_PROBE=1\n'
        result = self.run_backend(self.support_mocks('0303') + self.report_mocks() + probe_mock + 'report\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('volume_state=firmware_fixed_verified', result.stdout)
        # A copied boot worker resolves firmware hashes without an assets/config tree.
        result = self.run_backend(self.support_mocks('0303') + '\nPAYLOAD=/nonexistent-module-backend\nsupport_check\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_apply_normalizes_builtin_curve_and_persists_groups(self):
        self.own_module()
        mocks = '''
is_root() { return 0; }
has_magisk() { return 0; }
prepare_state() { return 0; }
backup_eq() { return 0; }
mute_for_gain_return() { return 0; }
stop_daemon() { return 0; }
snapshot_apply_eq() { return 0; }
enforce_eq() { return 0; }
record_eq_check() { return 0; }
start_daemon() { return 0; }
report() { return 0; }
'''
        result = self.run_backend(self.support_mocks('0303') + mocks,
            dispatcher=True, arguments=['apply','1','0','off','1','0','1','1','1','0'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        fields = dict(line.split('=', 1) for line in (self.state / 'config').read_text().splitlines())
        self.assertEqual(fields['volume'], '0')
        self.assertEqual([fields[k] for k in ['expander_ll','expander_ull','expander_media','enabled']], ['1'] * 4)
        module = self.directory / 'module'
        self.assertFalse((module / 'system/vendor/etc/audio_policy_volumes.xml').exists())
        self.assertEqual(digest(module / existing.RELATIVE), digest(config_dir('0303') / 'QRD_DVT_acdb_cal.expander_7.acdb'))


if __name__ == '__main__':
    unittest.main()
