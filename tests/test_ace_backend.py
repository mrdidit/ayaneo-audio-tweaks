"""Offline Pocket ACE profile isolation, staging and curve verification checks."""
from pathlib import Path
import hashlib
import shlex
import shutil
import unittest

import refusals

import test_firmware_backend as existing


ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
CONFIG = PAYLOAD / 'config/ace0728'
SOURCE = ROOT / 'diagnostics/pocket-ace-20261212'
FIRMWARE = '01.00_20250728_private_user'
# The firmware's own speaker curve, computed from its volume table the way the policy
# engine does for 15 steps. The same computation gives the S mini's and FIT Elite's
# curves, which the app's probe read on those devices.
STOCK_CURVE = ['-758', '-45', '-38.5', '-28.571428571', '-20', '-13.666666667', '-10.428571429',
               '-8.566666667', '-7.214285714', '-5.657142857', '-4.531428571', '-3.528571429',
               '-2.5625', '-1.6', '-0.8', '0']
# GameWindow 1.5.66 (code 186): the DMG 0708's file, read on the ACE.
GAMEWINDOW = '20fdc4eff9baa84f6c62081a44b71dc573e0aa8e99dab22ca770a3bbfc260b77'
MIXERS = ('original', 'fixed', 'original_quiet', 'fixed_quiet')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ace_hashes():
    # Mixer, primary policy and volume policy are the DMG 0708's files, byte for byte
    # (hashes read on the ACE); the volume table and the calibration are the ACE's own.
    hashes = existing.profile_hashes('0708')
    hashes['table'] = digest(SOURCE / 'default_volume_tables.xml')
    hashes['acdb'] = digest(SOURCE / 'QRD_DVT_acdb_cal.acdb')
    return hashes


def curve_probe(values):
    return ''.join(f'curve_{index}={value}\n' for index, value in enumerate(values)) + 'probe_ok=1\n'


def table_curve(path, steps=15):
    """Speaker music attenuation per step, from the table's speaker curve."""
    import re
    text = path.read_text().split('name="DEFAULT_DEVICE_CATEGORY_SPEAKER_VOLUME_CURVE"', 1)[1].split('</reference>', 1)[0]
    points = [(int(a), int(b)) for a, b in re.findall(r'<point>\s*(\d+)\s*,\s*(-?\d+)\s*</point>', text)]
    out = ['-758']
    for index in range(1, steps + 1):
        position = (1 + points[-1][0] - points[0][0]) * index // steps
        if position >= points[-1][0]:
            value = points[-1][1] / 100
        else:
            (x0, y0), (x1, y1) = next((a, b) for a, b in zip(points, points[1:]) if a[0] <= position < b[0])
            value = (y0 + (position - x0) * (y1 - y0) / (x1 - x0)) / 100
        out.append(('%.9f' % value).rstrip('0').rstrip('.'))
    return out


class AceBackendTests(unittest.TestCase):
    setUp = existing.FirmwareBackendTests.setUp
    run_backend = existing.FirmwareBackendTests.run_backend
    own_module = existing.FirmwareBackendTests.own_module
    report_mocks = existing.FirmwareBackendTests.report_mocks

    def select(self):
        return 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\nselect_firmware_profile ' + FIRMWARE + " 'Pocket ACE' AR06\n"

    def support_mocks(self, *, overrides=None, model='Pocket ACE', device_type='AR06', firmware=FIRMWARE):
        hashes = ace_hashes()
        hashes.update(overrides or {})
        body = existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=hashes, firmware=firmware)
        body = body.replace("printf 'Pocket DMG'", 'printf %s ' + shlex.quote(model))
        return body.replace('printf AR02', 'printf %s ' + shlex.quote(device_type))

    def report_fields(self, probe, config='enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n'):
        self.own_module()
        (self.state / 'config').write_text(config)
        body = self.support_mocks() + self.report_mocks()
        body += '\napp_process() { printf %s ' + shlex.quote(probe) + '; }\nDO_PROBE=1\nreport\n'
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)

    def test_files_read_on_the_device_match_the_payloads(self):
        self.assertEqual((CONFIG / 'default_volume_tables.xml').read_bytes(), (SOURCE / 'default_volume_tables.xml').read_bytes())
        self.assertEqual(digest(SOURCE / 'QRD_DVT_acdb_cal.acdb'),
                         '826e605480e2297db23a9c9799bb2895592f20c37dc168051bc4ba4dcaa477b4')
        # The hashes read on the ACE for the files it shares with the DMG 0708.
        shared = existing.profile_hashes('0708')
        self.assertEqual(shared['mixer'], 'fa572073' + shared['mixer'][8:])
        self.assertEqual(shared['primary'], 'c3bbaf29' + shared['primary'][8:])
        self.assertEqual(shared['volume'], '6732440a6237e80159e71cd4b861d94b9aed6908070a43786f9e216bfbb3f2c7')

    def test_exact_ace_profile_is_supported_and_all_payloads_validate(self):
        result = self.run_backend(self.support_mocks() + '''
support_check || exit 92
validate_payload
printf '%s|%s|%s|%s|%s|%s|%s\\n' "$FIRMWARE_PROFILE" "$DEVICE_PROFILE" "$DEVICE_LABEL" "$FIRMWARE_TESTING" "$VOLUME_BUILTIN" "$GAMEWINDOW_HASH" "$FACTORY_GAME_PATH"
media_gain_unity_supported && echo media_gain_supported
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [f'ace0728|ace|Pocket ACE|1|1|{GAMEWINDOW}|ull', 'media_gain_supported'])

    def test_model_type_build_must_match_as_a_tuple(self):
        identities = [
            ('Pocket DMG', 'AR06', FIRMWARE),
            ('Pocket ACE', 'AR02', FIRMWARE),
            ('Pocket ACE', 'AR07', FIRMWARE),
            ('Pocket EVO', 'AR06', FIRMWARE),
            ('Pocket EVO', 'AR07', FIRMWARE),
            ('Pocket ACE', 'AR06', '01.00_20250708_private_user'),
            ('Pocket ACE', 'AR06', '01.00_20260303_private_user'),
            ('Pocket ACE', 'AR06', '01.00_20260123_private_user'),
            ('Pocket ACE', 'AR06', FIRMWARE + '_modified'),
            ('Pocket ACE', '', FIRMWARE),
        ]
        for model, device_type, firmware in identities:
            with self.subTest(model=model, device_type=device_type, firmware=firmware):
                body = self.support_mocks(model=model, device_type=device_type, firmware=firmware)
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.IDENTITY)

    def test_gamewindow_is_pinned_to_the_one_inspected_file(self):
        script = self.select() + '''
pm() { printf 'package:/data/app/gw/base.apk\\n'; }
file_sha256() { printf '%s' "$TEST_APK"; }
'''
        # 1.5.110 is accepted on the DMG as a second file; it was not seen on the ACE.
        for apk, accepted in [(GAMEWINDOW, True),
                              ('2d0c2b61ed6edfe9081dade4fb1ef7edbcd32024d02d5c29f269cb46f78b2e22', False),
                              ('ef5ad78d306ea392e90ca6c1b8d8f0aee33c0ad90bc0dd8d0b61b8545782da80', False)]:
            with self.subTest(apk=apk):
                result = self.run_backend(f'TEST_APK={apk}\n' + script + 'gamewindow_compatible\n')
                self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)

    def test_other_devices_files_rejected_even_when_owned(self):
        self.own_module()
        overrides = [{'table': digest(PAYLOAD / 'config/default_volume_tables.xml')},
                     {'table': digest(PAYLOAD / 'config/0303/default_volume_tables.xml')},
                     {'table': digest(PAYLOAD / 'config/evo0708/default_volume_tables.xml')},
                     {'acdb': existing.profile_hashes('0303')['acdb']},
                     {'acdb': existing.profile_hashes('0708')['acdb']},
                     {'acdb': digest(ROOT / 'EVO/vendor/QRD_DVT_acdb_cal.acdb')}]
        overrides += [{'acdb': digest(PAYLOAD / 'config' / folder / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')}
                      for folder in ('', '0303', 'evo0708', 'smini0123') for mask in (1, 7, 8, 16, 31)]
        for override in overrides:
            with self.subTest(override=override):
                refusals.assert_refused(self, self.support_mocks(overrides=override) + '\nsupport_check\n',
                                        refusals.TABLE, refusals.CALIBRATION)

    def test_ace_files_rejected_on_the_other_devices(self):
        self.own_module()
        files = [{'table': digest(CONFIG / 'default_volume_tables.xml')}, {'acdb': digest(SOURCE / 'QRD_DVT_acdb_cal.acdb')}]
        files += [{'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} for mask in (1, 2, 4, 7, 8, 16, 31)]
        for override in files:
            for profile in ('0708', '0303'):
                with self.subTest(override=override, profile=profile):
                    body = existing.FirmwareBackendTests.support_mocks(self, profile, overrides=override)
                    refusals.assert_refused(self, body + '\nsupport_check\n', refusals.TABLE, refusals.CALIBRATION)
            with self.subTest(override=override, profile='evo'):
                # The whole ACE image under the EVO's identity and firmware.
                body = self.support_mocks(overrides=override, model='Pocket EVO', device_type='AR07',
                                          firmware='01.00_20250708_private_user')
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.TABLE, refusals.CALIBRATION)

    def test_all_known_ace_patches_require_owned_module(self):
        patches = [{'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} for mask in (1, 2, 4, 7, 8, 16, 31)]
        patches += [{'mixer': digest(PAYLOAD / f'config/mixer_paths_kalama_qrd_dvt.{name}.xml')} for name in MIXERS[1:]]
        patches.append({'primary': digest(CONFIG / 'audio_policy_configuration.pcm8_24.xml')})
        for override in patches:
            with self.subTest(override=override):
                body = self.support_mocks(overrides=override) + '\nsupport_check\n'
                refusals.assert_refused(self, body, refusals.UNOWNED)
                module = self.own_module()
                result = self.run_backend(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                shutil.rmtree(module)

    def test_every_option_stages_the_ace_files(self):
        for mask in (0, 1, 2, 4, 5, 7, 8, 16, 24, 31):
            for gate, quiet in ((1, 0), (0, 1), (1, 1)):
                with self.subTest(mask=mask, gate=gate, quiet=quiet):
                    module = self.directory / 'module'
                    shutil.rmtree(module, ignore_errors=True)
                    shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                    bits = ' '.join(str((mask >> bit) & 1) for bit in range(5))
                    result = self.run_backend(self.select() + f'''
validate_payload
begin_apply_transaction
stage_module 1 {gate} 1 {quiet} {bits}
APPLY_PENDING=0
''')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    vendor = module / 'system/vendor/etc'
                    mixer = {(1, 0): 'fixed', (0, 1): 'original_quiet', (1, 1): 'fixed_quiet'}[(gate, quiet)]
                    # No volume overlay: the firmware curve is kept. The mixer is the DMG's file.
                    expected = {
                        'audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml': PAYLOAD / f'config/mixer_paths_kalama_qrd_dvt.{mixer}.xml',
                        'audio/sku_kalama_qssi/audio_policy_configuration.xml': CONFIG / 'audio_policy_configuration.pcm8_24.xml',
                    }
                    if mask:
                        expected['acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb'] = CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                    self.assertEqual({p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_file()}, set(expected))
                    for target, source in expected.items():
                        self.assertEqual((vendor / target).read_bytes(), source.read_bytes(), target)

    def test_boot_worker_profile_hashes_need_no_config_assets(self):
        self.own_module()
        for mask in (0, 1, 2, 3, 4, 5, 6, 7, 8, 16, 31):
            overrides = {'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} if mask else {}
            with self.subTest(mask=mask):
                result = self.run_backend(self.support_mocks(overrides=overrides) + '''
support_check || exit 93
printf '%s|%s\\n' "$FIRMWARE_PROFILE" "$(expander_hash_mask "$ACDB_HASH")"
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.strip(), f'ace0728|{mask}')
        for mask in range(1, 8):
            with self.subTest(embedded=mask):
                result = self.run_backend(self.support_mocks(overrides={'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')}) + '''
PAYLOAD=/nonexistent-module-backend
support_check || exit 93
printf '%s\\n' "$(expander_hash_mask "$ACDB_HASH")"
''')
                self.assertEqual(result.stdout.strip(), str(mask), result.stdout + result.stderr)

    def test_profile_transitions_reset_every_value(self):
        fields = ['FIRMWARE_PROFILE', 'DEVICE_PROFILE', 'DEVICE_LABEL', 'FIRMWARE_TESTING',
                  'PROFILE_SUFFIX', 'VOLUME_PROFILE_SUFFIX', 'MIXER_PROFILE_SUFFIX', 'VOLUME_BUILTIN_PROFILE',
                  'VOLUME_FIXED', 'VOLUME_EXPECTED', 'TABLE_ORIGINAL', 'PRIMARY_ORIGINAL', 'PRIMARY_PCM24',
                  'MIXER_ORIGINAL', 'MIXER_FIXED', 'MIXER_ORIGINAL_QUIET', 'MIXER_FIXED_QUIET', 'GAMEWINDOW_HASH',
                  'GAMEWINDOW_HASH_ALT', 'GAMEWINDOW_HASH_ALT2', 'FACTORY_GAME_PATH', 'ALT_POLICY_SUFFIX',
                  'ACDB_ORIGINAL', 'ACDB_EXPANDER_OFF'] + [f'ACDB_MASK_{mask}' for mask in range(1, 8)]
        capture = '\n'.join(f'printf "%s=%s\\n" {name} "${name}"' for name in fields) + '\n'
        evo = "select_firmware_profile 01.00_20250708_private_user 'Pocket EVO' AR07\n"
        smini = "select_firmware_profile 01.00_20260123_private_user 'Pocket S mini' AR16\n"
        for selection in [f'select_firmware_profile {existing.FW["0708"]}\n', f'select_firmware_profile {existing.FW["0303"]}\n',
                          evo, smini, 'select_firmware_profile 01.00_unknown || :\n']:
            with self.subTest(selection=selection):
                baseline = self.run_backend(selection + capture)
                after = self.run_backend(self.select() + selection + capture)
                self.assertEqual(baseline.returncode, 0, baseline.stderr)
                self.assertEqual(after.stdout, baseline.stdout)
        own = self.run_backend(self.select() + capture)
        for other in (evo, smini):
            self.assertEqual(self.run_backend(other + self.select() + capture).stdout, own.stdout)
        self.assertIn('PROFILE_SUFFIX=/ace0728\n', own.stdout)
        self.assertIn('VOLUME_PROFILE_SUFFIX=\n', own.stdout)
        self.assertIn('MIXER_PROFILE_SUFFIX=\n', own.stdout)
        # Since 2026-12-20 the ACE also accepts its own GameWindow 1.5.110 (test_gamewindow_versions).
        self.assertIn('GAMEWINDOW_HASH_ALT=8ed43219929ac65328bc95a0628220154d350b2fef1cec1cd1a22e7c206beb90\n', own.stdout)
        self.assertIn('GAMEWINDOW_HASH_ALT2=\n', own.stdout)
        self.assertIn('VOLUME_EXPECTED=' + ' '.join(STOCK_CURVE), own.stdout)
        self.assertIn('ACDB_ORIGINAL=826e605480e2297db23a9c9799bb2895592f20c37dc168051bc4ba4dcaa477b4', own.stdout)
        for mask in range(1, 8):
            self.assertIn(f'ACDB_MASK_{mask}=' + digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'), own.stdout)

    def test_expected_curve_is_the_tables_own(self):
        self.assertEqual(table_curve(CONFIG / 'default_volume_tables.xml'), STOCK_CURVE)
        # The same computation gives the curve the probe read on the S mini.
        self.assertEqual(table_curve(PAYLOAD / 'config/smini0123/default_volume_tables.xml'),
                         ['-758', '-44', '-40', '-34', '-28', '-24', '-20', '-16', '-12', '-8',
                          '-6', '-4.8', '-3.6', '-1.8', '-0.8', '0'])

    def test_firmware_curve_is_kept_and_verified(self):
        fields = self.report_fields(curve_probe(STOCK_CURVE))
        self.assertEqual(fields['supported'], '1', fields.get('support_reason'))
        self.assertEqual((fields['firmware_profile'], fields['device_profile'], fields['device_label']),
                         ('ace0728', 'ace', 'Pocket ACE'))
        self.assertEqual(fields['volume_builtin'], '1')
        self.assertEqual(fields['volume_state'], 'firmware_fixed_verified')
        self.assertEqual(fields['volume_expected_curve'], ' '.join(STOCK_CURVE))
        self.assertEqual(fields['media_gain_unity_supported'], '1')
        changed = STOCK_CURVE.copy(); changed[11] = '-3.5'
        self.assertEqual(self.report_fields(curve_probe(changed))['volume_state'], 'firmware_fixed')

    def test_recommended_volume_switch_requests_no_overlay(self):
        fields = self.report_fields(curve_probe(STOCK_CURVE), 'enabled=1\nvolume=1\ngate=0\nprecision=0\neq=aya\n')
        self.assertEqual(fields['volume_state'], 'firmware_fixed_verified')
        self.assertEqual(fields['reboot_required'], '0')

    def test_spectrum_bars_use_the_level_measured_on_the_ace(self):
        source = (PAYLOAD / 'dmgaudio.sh').read_text()
        block = source.split('SPECTRUM_TAP_GAIN=\n', 1)[1].split('esac', 1)[0]
        self.assertIn('ace:ace0728) SPECTRUM_TAP_GAIN=12;;', block)
        self.assertEqual(block.count('ace'), 2)
        # The other devices keep their own levels.
        for line in ('evo:*) SPECTRUM_TAP_GAIN=24;;', 'dmg:0303) SPECTRUM_TAP_GAIN=20;;',
                     'dmg:0708) SPECTRUM_TAP_GAIN=20;;', 'smini:*) SPECTRUM_TAP_GAIN=24;;'):
            self.assertIn(line, block)

if __name__ == '__main__':
    unittest.main()
