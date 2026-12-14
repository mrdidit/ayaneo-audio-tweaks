"""Offline EVO profile isolation, staging, and actual-curve verification checks."""
from pathlib import Path
import hashlib
import shlex
import shutil
import unittest

import refusals
import xml.etree.ElementTree as ET

import test_firmware_backend as existing


ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
CONFIG = PAYLOAD / 'config/evo0708'
FIRMWARE = '01.00_20250708_private_user'
EXPECTED_CURVE = [-758] + list(range(-56, 1, 4))
VOLUME_KEY = ('AUDIO_STREAM_MUSIC', 'DEVICE_CATEGORY_SPEAKER')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evo_hashes():
    files = {
        'volume': 'audio_policy_volumes.xml',
        'table': 'default_volume_tables.xml',
        'mixer': 'mixer_paths_kalama_qrd_dvt.xml',
        'primary': 'audio_policy_configuration.xml',
        'acdb': 'QRD_DVT_acdb_cal.acdb',
    }
    return {key: digest(ROOT / 'EVO/vendor' / name) for key, name in files.items()}


def curve_probe(values):
    return ''.join(f'curve_{index}={value}\n' for index, value in enumerate(values)) + 'probe_ok=1\n'


class EvoBackendTests(unittest.TestCase):
    setUp = existing.FirmwareBackendTests.setUp
    run_backend = existing.FirmwareBackendTests.run_backend
    own_module = existing.FirmwareBackendTests.own_module
    report_mocks = existing.FirmwareBackendTests.report_mocks

    def select(self):
        return 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\nselect_firmware_profile ' + FIRMWARE + " 'Pocket EVO' AR07\n"

    def support_mocks(self, *, overrides=None, model='Pocket EVO', device_type='AR07', firmware=FIRMWARE):
        hashes = evo_hashes()
        hashes.update(overrides or {})
        body = existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=hashes, firmware=firmware)
        body = body.replace("printf 'Pocket DMG'", 'printf %s ' + shlex.quote(model))
        return body.replace('printf AR02', 'printf %s ' + shlex.quote(device_type))

    def report_fields(self, probe):
        self.own_module()
        (self.state / 'config').write_text('enabled=1\nvolume=1\ngate=0\nprecision=0\neq=aya\n')
        body = self.support_mocks(overrides={'volume': digest(CONFIG / 'audio_policy_volumes.fixed.xml')})
        body += self.report_mocks()
        body += '\napp_process() { printf %s ' + shlex.quote(probe) + '; }\nDO_PROBE=1\nreport\n'
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)

    def test_exact_evo_profile_is_supported_and_all_payloads_validate(self):
        result = self.run_backend(self.support_mocks() + '''
support_check || exit 92
validate_payload
printf '%s|%s|%s|%s|%s\\n' "$FIRMWARE_PROFILE" "$DEVICE_PROFILE" "$DEVICE_LABEL" "$FIRMWARE_TESTING" "$VOLUME_BUILTIN"
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), 'evo0708|evo|Pocket EVO|1|0')

    def test_model_type_build_must_match_as_a_tuple(self):
        identities = [
            ('Pocket DMG', 'AR07', FIRMWARE),
            ('Pocket EVO', 'AR02', FIRMWARE),
            ('Pocket EVO', 'AR16', FIRMWARE),
            ('Pocket S mini', 'AR16', FIRMWARE),
            ('Pocket EVO', 'AR07', '01.00_20260303_private_user'),
            ('Pocket EVO', 'AR07', FIRMWARE + '_modified'),
            ('Pocket EVO', '', FIRMWARE),
        ]
        for model, device_type, firmware in identities:
            with self.subTest(model=model, device_type=device_type, firmware=firmware):
                body = self.support_mocks(model=model, device_type=device_type, firmware=firmware)
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.IDENTITY)

    def test_legacy_one_argument_selection_stays_dmg(self):
        result = self.run_backend(self.select() + f'''
select_firmware_profile {FIRMWARE}
printf '%s|%s|%s|%s\\n' "$FIRMWARE_PROFILE" "$DEVICE_PROFILE" "$PROFILE_SUFFIX" "$VOLUME_PROFILE_SUFFIX"
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '0708|dmg||')

    def test_unknown_gamewindow_still_blocks_evo(self):
        refusals.assert_refused(self, self.support_mocks() + '\ngamewindow_compatible() { return 1; }\nsupport_check\n',
                                refusals.GAMEWINDOW)

    def test_dmg_tables_calibrations_and_fixed_curve_rejected_even_when_owned(self):
        self.own_module()
        for profile in ['0708', '0303']:
            foreign = existing.profile_hashes(profile)
            overrides = [{'table': foreign['table']}, {'acdb': foreign['acdb']},
                         {'volume': digest(PAYLOAD / 'config/audio_policy_volumes.fixed.xml')}]
            overrides.extend({'acdb': digest(existing.config_dir(profile) / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')}
                             for mask in range(1, 8))
            for override in overrides:
                with self.subTest(profile=profile, override=override):
                    refusals.assert_refused(self, self.support_mocks(overrides=override) + '\nsupport_check\n',
                                            refusals.TABLE, refusals.MUSIC_VOLUME, refusals.CALIBRATION)

    def test_all_known_evo_patches_require_owned_module(self):
        patches = [{'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} for mask in range(1, 8)]
        patches.append({'volume': digest(CONFIG / 'audio_policy_volumes.fixed.xml')})
        for override in patches:
            with self.subTest(override=override):
                body = self.support_mocks(overrides=override) + '\nsupport_check\n'
                refusals.assert_refused(self, body, refusals.UNOWNED)
                module = self.own_module()
                result = self.run_backend(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                shutil.rmtree(module)

    def test_every_mask_stages_evo_curve_and_calibration_with_common_controls(self):
        for mask in range(8):
            with self.subTest(mask=mask):
                module = self.directory / 'module'
                shutil.rmtree(module, ignore_errors=True)
                shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                bits = ' '.join(str((mask >> bit) & 1) for bit in range(3))
                result = self.run_backend(self.select() + f'''
validate_payload
begin_apply_transaction
stage_module 1 1 1 0 {bits}
APPLY_PENDING=0
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                vendor = module / 'system/vendor/etc'
                expected = {
                    'audio_policy_volumes.xml': CONFIG / 'audio_policy_volumes.fixed.xml',
                    'audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml': PAYLOAD / 'config/mixer_paths_kalama_qrd_dvt.fixed.xml',
                    'audio/sku_kalama_qssi/audio_policy_configuration.xml': PAYLOAD / 'config/audio_policy_configuration.pcm8_24.xml',
                }
                if mask:
                    expected['acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb'] = CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                self.assertEqual({p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_file()}, set(expected))
                for target, source in expected.items():
                    self.assertEqual((vendor / target).read_bytes(), source.read_bytes(), target)
                self.assertEqual((module / 'backend/dmgaudio.sh').read_bytes(), (PAYLOAD / 'dmgaudio.sh').read_bytes())
                self.assertFalse((module / 'backend/config').exists())

    def test_unselected_shared_controls_create_no_overlays(self):
        result = self.run_backend(self.select() + '''
begin_apply_transaction
stage_module 1 0 0 0 0 0 0
APPLY_PENDING=0
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        vendor = self.directory / 'module/system/vendor/etc'
        self.assertEqual({p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_file()}, {'audio_policy_volumes.xml'})

    def test_boot_worker_profile_hashes_need_no_config_assets(self):
        self.own_module()
        for mask in range(8):
            overrides = {'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} if mask else {}
            with self.subTest(mask=mask):
                result = self.run_backend(self.support_mocks(overrides=overrides) + '''
PAYLOAD=/nonexistent-module-backend
support_check || exit 93
printf '%s|%s\\n' "$FIRMWARE_PROFILE" "$(expander_hash_mask "$ACDB_HASH")"
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.strip(), f'evo0708|{mask}')

    def test_profile_transitions_reset_curve_hashes_expectations_and_asset_paths(self):
        fields = ['FIRMWARE_PROFILE', 'DEVICE_PROFILE', 'DEVICE_LABEL', 'FIRMWARE_TESTING',
                  'PROFILE_SUFFIX', 'VOLUME_PROFILE_SUFFIX', 'VOLUME_BUILTIN_PROFILE', 'VOLUME_BUILTIN',
                  'VOLUME_FIXED', 'VOLUME_EXPECTED', 'TABLE_ORIGINAL', 'PRIMARY_ORIGINAL', 'PRIMARY_PCM24',
                  'ACDB_ORIGINAL', 'ACDB_EXPANDER_OFF'] + [f'ACDB_MASK_{mask}' for mask in range(1, 8)]
        capture = '\n'.join(f'printf "%s=%s\\n" {name} "${name}"' for name in fields) + '\n'
        for profile in ['0708', '0303', 'unknown']:
            selection = f'select_firmware_profile {existing.FW.get(profile, "01.00_unknown")} || :\n'
            baseline = self.run_backend(selection + capture)
            after_evo = self.run_backend(self.select() + selection + capture)
            self.assertEqual(baseline.returncode, 0, baseline.stderr)
            self.assertEqual(after_evo.returncode, 0, after_evo.stderr)
            self.assertEqual(after_evo.stdout, baseline.stdout, profile)
        baseline = self.run_backend(self.select() + capture)
        after_dmg = self.run_backend('select_firmware_profile ' + existing.FW['0303'] + '\n' + self.select() + capture)
        self.assertEqual(after_dmg.stdout, baseline.stdout)
        self.assertIn('VOLUME_EXPECTED=' + ' '.join(map(str, EXPECTED_CURVE)), baseline.stdout)
        self.assertIn('VOLUME_FIXED=' + digest(CONFIG / 'audio_policy_volumes.fixed.xml'), baseline.stdout)
        self.assertIn('VOLUME_PROFILE_SUFFIX=/evo0708', baseline.stdout)

    def test_full_evo_curve_is_verified_and_dmg_curve_is_not(self):
        fields = self.report_fields(curve_probe(EXPECTED_CURVE))
        self.assertEqual(fields['supported'], '1')
        self.assertEqual(fields['volume_builtin'], '0')
        self.assertEqual(fields['volume_state'], 'fixed_verified')
        dmg_curve = (ROOT / 'diagnostics/firmware/20260303/compatibility-20261121-1930/snapshots/speaker-volume-curve.txt').read_text()
        for name, curve in [('DMG fixed', dmg_curve), ('EVO stock', (ROOT / 'EVO/snapshots/speaker-volume-curve.txt').read_text())]:
            with self.subTest(curve=name):
                self.assertEqual(self.report_fields(curve)['volume_state'], 'configured')

    def test_curve_verification_checks_every_step_and_complete_unique_indices(self):
        for index in range(16):
            with self.subTest(changed_index=index):
                values = EXPECTED_CURVE.copy()
                values[index] = 0 if index == 0 else values[index] + 1
                self.assertEqual(self.report_fields(curve_probe(values))['volume_state'], 'configured')
        complete = curve_probe(EXPECTED_CURVE)
        invalid = [complete.replace('curve_8=-28\n', ''), complete + 'curve_8=-28\n',
                   complete.replace('curve_15=0\n', 'curve_16=0\n')]
        for probe in invalid:
            self.assertEqual(self.report_fields(probe)['volume_state'], 'configured')

    def test_volume_patch_changes_only_music_speaker_and_has_even_full_curve(self):
        original = ET.parse(ROOT / 'EVO/vendor/audio_policy_volumes.xml').getroot()
        fixed = ET.parse(CONFIG / 'audio_policy_volumes.fixed.xml').getroot()
        key = lambda element: (element.get('stream'), element.get('deviceCategory'))
        stock_rows = {key(row): ET.tostring(row) for row in original}
        fixed_rows = {key(row): ET.tostring(row) for row in fixed}
        self.assertEqual(set(stock_rows), set(fixed_rows))
        self.assertEqual({name for name in stock_rows if stock_rows[name] != fixed_rows[name]}, {VOLUME_KEY})
        row = next(row for row in fixed if key(row) == VOLUME_KEY)
        self.assertIsNone(row.get('ref'))
        points = [tuple(map(int, point.text.split(','))) for point in row]
        self.assertEqual(len({index for index, _ in points}), len(points))
        for step, expected in enumerate(EXPECTED_CURVE[1:], 1):
            index = step * 100 // 15
            left, right = next((a, b) for a, b in zip(points, points[1:]) if a[0] <= index <= b[0])
            level = (left[1] + (right[1] - left[1]) * (index - left[0]) / (right[0] - left[0])) / 100
            self.assertEqual(level, expected, step)
        self.assertEqual((CONFIG / 'default_volume_tables.xml').read_bytes(), (ROOT / 'EVO/vendor/default_volume_tables.xml').read_bytes())


if __name__ == '__main__':
    unittest.main()
