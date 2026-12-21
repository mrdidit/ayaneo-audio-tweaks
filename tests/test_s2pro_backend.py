"""Offline Pocket S2 Pro profile isolation, staging and curve verification checks."""
from pathlib import Path
import hashlib
import shlex
import shutil
import unittest

import refusals

import test_firmware_backend as existing
from test_ace_backend import curve_probe, table_curve


ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
CONFIG = PAYLOAD / 'config/s2pro1126'
SOURCE = ROOT / 'diagnostics/pocket-s2-pro-20261214'
VENDOR = SOURCE / 'vendor'
FIRMWARE = '01.00_20251126_private_user'
MODEL = 'Pocket S2 Pro'
# The firmware's own speaker curve, computed from its AR10 volume table the way the policy
# engine does for 15 steps (the computation that gives the curves the probe read on the
# S mini and the FIT Elite).
STOCK_CURVE = ['-758', '-46', '-32', '-25.142857143', '-20', '-15.916666667', '-12.285714286',
               '-9.833333333', '-7.928571429', '-6.014285714', '-4.531428571', '-3.528571429',
               '-2.5625', '-1.6', '-0.8', '0']
# GameWindow 1.5.99 (code 217), read on the S2 Pro.
GAMEWINDOW = 'cdaf4bde736c014b490309c32d64e50da7a7caf18633708cbaa16a166e1b2c07'
MIXERS = ('original', 'fixed', 'original_quiet', 'fixed_quiet')
MIXER_REL = 'audio/sku_pineapple/mixer_paths_pineapple_qrd.xml'
PRIMARY_REL = 'audio/sku_pineapple_qssi/audio_policy_configuration_ar10.xml'
ACDB_REL = 'acdbdata/pineapple_qrd/QRD_acdb_cal.acdb'
RM_REL = 'audio/sku_pineapple/resourcemanager_pineapple_qrd.xml'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def s2pro_hashes():
    return {'volume': digest(VENDOR / 'etc/audio_policy_volumes.xml'),
            'mixer': digest(VENDOR / 'sku_pineapple/mixer_paths_pineapple_qrd.xml'),
            'primary': digest(VENDOR / 'sku_pineapple_qssi/audio_policy_configuration_ar10.xml'),
            'table': digest(VENDOR / 'etc/default_volume_tables_ar10.xml'),
            'acdb': digest(SOURCE / 'QRD_acdb_cal.acdb')}


class S2ProBackendTests(unittest.TestCase):
    setUp = existing.FirmwareBackendTests.setUp
    run_backend = existing.FirmwareBackendTests.run_backend
    own_module = existing.FirmwareBackendTests.own_module
    report_mocks = existing.FirmwareBackendTests.report_mocks

    def select(self):
        return 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\nselect_firmware_profile ' + FIRMWARE + " 'Pocket S2 Pro' ''\n"

    def support_mocks(self, *, overrides=None, model=MODEL, device_type='', firmware=FIRMWARE):
        hashes = s2pro_hashes()
        hashes.update(overrides or {})
        body = existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=hashes, firmware=firmware)
        body = body.replace("printf 'Pocket DMG'", 'printf %s ' + shlex.quote(model))
        body = body.replace('printf AR02', 'printf %s ' + shlex.quote(device_type))
        # The table the profile names: the AR10 variant here, the plain file elsewhere.
        self.assertEqual(body.count('/vendor/etc/default_volume_tables.xml)'), 1)
        return body.replace('/vendor/etc/default_volume_tables.xml)', '"$VENDOR_TABLE")')

    def report_fields(self, probe, config='enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n'):
        self.own_module()
        (self.state / 'config').write_text(config)
        body = self.support_mocks() + self.report_mocks()
        body += '\napp_process() { printf %s ' + shlex.quote(probe) + '; }\nDO_PROBE=1\nreport\n'
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)

    def test_files_read_on_the_device_match_the_payloads(self):
        self.assertEqual((CONFIG / 'default_volume_tables.xml').read_bytes(),
                         (VENDOR / 'etc/default_volume_tables_ar10.xml').read_bytes())
        self.assertEqual((CONFIG / 'audio_policy_configuration.original.xml').read_bytes(),
                         (VENDOR / 'sku_pineapple_qssi/audio_policy_configuration_ar10.xml').read_bytes())
        self.assertEqual((CONFIG / 'mixer_paths_kalama_qrd_dvt.original.xml').read_bytes(),
                         (VENDOR / 'sku_pineapple/mixer_paths_pineapple_qrd.xml').read_bytes())
        self.assertEqual(digest(VENDOR / 'etc/audio_policy_volumes.xml'),
                         digest(PAYLOAD / 'config/audio_policy_volumes.original.xml'))
        self.assertEqual(digest(SOURCE / 'QRD_acdb_cal.acdb'),
                         '8aa692b1dafad6bec25b1ff8b4ac21a984b49c24e3ac23b9d1896cb13c2c7b5e')
        # AYANEO's GameWindow APK is not part of the repository export; the check runs in the work folder.
        if (SOURCE / 'gamewindow-1.5.99.apk').exists():
            self.assertEqual(digest(SOURCE / 'gamewindow-1.5.99.apk'), GAMEWINDOW)

    def test_exact_s2pro_profile_is_supported_and_all_payloads_validate(self):
        result = self.run_backend(self.support_mocks() + '''
support_check || exit 92
validate_payload
printf '%s|%s|%s|%s|%s|%s|%s\\n' "$FIRMWARE_PROFILE" "$DEVICE_PROFILE" "$DEVICE_LABEL" "$FIRMWARE_TESTING" "$VOLUME_BUILTIN" "$GAMEWINDOW_HASH" "$FACTORY_GAME_PATH"
printf '%s|%s|%s|%s|%s\\n' "$VENDOR_MIXER" "$VENDOR_PRIMARY" "$VENDOR_ACDB" "$VENDOR_RM" "$VENDOR_TABLE"
media_gain_unity_supported && echo media_gain_supported
ull_open_supported && echo ull_open_supported
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            f's2pro1126|s2pro|Pocket S2 Pro|1|1|{GAMEWINDOW}|ull',
            f'/vendor/etc/{MIXER_REL}|/vendor/etc/{PRIMARY_REL}|/vendor/etc/{ACDB_REL}|/vendor/etc/{RM_REL}'
            '|/vendor/etc/default_volume_tables_ar10.xml',
            'media_gain_supported', 'ull_open_supported'])

    def test_model_type_build_must_match_as_a_tuple(self):
        identities = [
            ('Pocket DMG', '', FIRMWARE),
            ('Pocket S2', '', FIRMWARE),
            ('Pocket S2 Pro', 'AR10', FIRMWARE),
            ('Pocket S2 Pro', 'AR02', FIRMWARE),
            ('Pocket FIT Elite', '', FIRMWARE),
            ('Pocket S mini', 'AR16', FIRMWARE),
            ('Pocket S2 Pro', '', '01.00_20250708_private_user'),
            ('Pocket S2 Pro', '', '01.00_20260123_private_user'),
            ('Pocket S2 Pro', '', '01.00_20260409_private_user'),
            ('Pocket S2 Pro', '', FIRMWARE + '_modified'),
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
        for apk, accepted in [(GAMEWINDOW, True),
                              ('20fdc4eff9baa84f6c62081a44b71dc573e0aa8e99dab22ca770a3bbfc260b77', False),
                              ('2d0c2b61ed6edfe9081dade4fb1ef7edbcd32024d02d5c29f269cb46f78b2e22', False),
                              ('ef5ad78d306ea392e90ca6c1b8d8f0aee33c0ad90bc0dd8d0b61b8545782da80', False),
                              ('524f1ae2756d67fd9a449a5beb458a7204d8f8d7d29310ee973017c227ad4d4d', False)]:
            with self.subTest(apk=apk):
                result = self.run_backend(f'TEST_APK={apk}\n' + script + 'gamewindow_compatible\n')
                self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)

    def test_other_devices_files_rejected_even_when_owned(self):
        self.own_module()
        overrides = [{'table': digest(PAYLOAD / 'config/default_volume_tables.xml')},
                     {'table': digest(PAYLOAD / 'config/smini0123/default_volume_tables.xml')},
                     {'table': digest(PAYLOAD / 'config/fitelite0409/default_volume_tables.xml')},
                     {'table': digest(SOURCE / 'default_volume_tables_ar14.xml')},
                     {'mixer': existing.profile_hashes('0708')['mixer']},
                     {'mixer': digest(PAYLOAD / 'config/smini0123/mixer_paths_kalama_qrd_dvt.fixed.xml')},
                     {'primary': existing.profile_hashes('0708')['primary']},
                     {'primary': existing.profile_hashes('0303')['primary']},
                     {'acdb': existing.profile_hashes('0303')['acdb']},
                     {'acdb': existing.profile_hashes('0708')['acdb']},
                     {'acdb': digest(ROOT / 'EVO/vendor/QRD_DVT_acdb_cal.acdb')}]
        overrides += [{'acdb': digest(PAYLOAD / 'config' / folder / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')}
                      for folder in ('', '0303', 'evo0708', 'smini0123', 'ace0728', 'fitelite0409')
                      for mask in (1, 7, 8, 16, 31)]
        for override in overrides:
            with self.subTest(override=override):
                refusals.assert_refused(self, self.support_mocks(overrides=override) + '\nsupport_check\n',
                                        refusals.TABLE, refusals.CALIBRATION, refusals.MIXER, refusals.PRIMARY)

    def test_s2pro_files_rejected_on_the_other_devices(self):
        self.own_module()
        files = [{'table': digest(CONFIG / 'default_volume_tables.xml')}, {'acdb': digest(SOURCE / 'QRD_acdb_cal.acdb')},
                 {'mixer': digest(CONFIG / 'mixer_paths_kalama_qrd_dvt.fixed.xml')},
                 {'mixer': digest(CONFIG / 'mixer_paths_kalama_qrd_dvt.original.xml')},
                 {'primary': digest(CONFIG / 'audio_policy_configuration.original.xml')},
                 {'primary': digest(CONFIG / 'game_primary/audio_policy_configuration.pcm8_24.xml')}]
        files += [{'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} for mask in (1, 2, 4, 7, 8, 16, 31, 32)]
        for override in files:
            for profile in ('0708', '0303'):
                with self.subTest(override=override, profile=profile):
                    body = existing.FirmwareBackendTests.support_mocks(self, profile, overrides=override)
                    refusals.assert_refused(self, body + '\nsupport_check\n', refusals.TABLE, refusals.CALIBRATION,
                                            refusals.MIXER, refusals.PRIMARY)

    def test_all_known_s2pro_patches_require_owned_module(self):
        patches = [{'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} for mask in (1, 2, 4, 7, 8, 16, 31, 32)]
        patches += [{'mixer': digest(CONFIG / f'mixer_paths_kalama_qrd_dvt.{name}.xml')} for name in MIXERS[1:]]
        patches += [{'primary': digest(CONFIG / name)} for name in (
            'audio_policy_configuration.pcm8_24.xml', 'game_primary/audio_policy_configuration.original.xml',
            'game_primary/audio_policy_configuration.pcm8_24.xml')]
        for override in patches:
            with self.subTest(override=override):
                body = self.support_mocks(overrides=override) + '\nsupport_check\n'
                refusals.assert_refused(self, body, refusals.UNOWNED)
                module = self.own_module()
                result = self.run_backend(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                shutil.rmtree(module)

    def test_every_option_stages_the_s2pro_files(self):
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
                    # No volume overlay: the firmware curve is kept. Every file goes to the S2 Pro's own path.
                    expected = {MIXER_REL: CONFIG / f'mixer_paths_kalama_qrd_dvt.{mixer}.xml',
                                PRIMARY_REL: CONFIG / 'audio_policy_configuration.pcm8_24.xml'}
                    if mask:
                        expected[ACDB_REL] = CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                    self.assertEqual({p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_file()}, set(expected))
                    for target, source in expected.items():
                        self.assertEqual((vendor / target).read_bytes(), source.read_bytes(), target)
                    # No folder without a file: an empty one would be a new folder in the vendor tree
                    # (the S2 Pro has no sku_kalama).
                    folders = {p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_dir()}
                    needed = {parent.as_posix() for target in expected
                              for parent in Path(target).parents if parent.as_posix() != '.'}
                    self.assertEqual(folders, needed)
                    self.assertFalse((vendor / 'audio/sku_kalama').exists())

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
                self.assertEqual(result.stdout.strip(), f's2pro1126|{mask}')

    def test_profile_transitions_reset_every_value(self):
        fields = ['FIRMWARE_PROFILE', 'DEVICE_PROFILE', 'DEVICE_LABEL', 'FIRMWARE_TESTING',
                  'PROFILE_SUFFIX', 'VOLUME_PROFILE_SUFFIX', 'MIXER_PROFILE_SUFFIX', 'VOLUME_BUILTIN_PROFILE',
                  'VOLUME_FIXED', 'VOLUME_EXPECTED', 'TABLE_ORIGINAL', 'PRIMARY_ORIGINAL', 'PRIMARY_PCM24',
                  'PRIMARY_ALT', 'PRIMARY_PCM24_ALT',
                  'MIXER_ORIGINAL', 'MIXER_FIXED', 'MIXER_ORIGINAL_QUIET', 'MIXER_FIXED_QUIET', 'GAMEWINDOW_HASH',
                  'GAMEWINDOW_HASH_ALT', 'GAMEWINDOW_HASH_ALT2', 'FACTORY_GAME_PATH', 'ALT_POLICY_SUFFIX',
                  'MIXER_REL', 'PRIMARY_REL', 'ACDB_REL', 'RM_REL', 'TABLE_REL', 'RM_ASSET',
                  'VENDOR_MIXER', 'VENDOR_PRIMARY', 'VENDOR_ACDB', 'VENDOR_RM', 'VENDOR_TABLE',
                  'RM_ORIGINAL', 'RM_MUSIC', 'RM_ULL', 'RM_BOTH', 'PRIMARY_KIND', 'MIXER_SUPPORTED',
                  'PRECISION_SUPPORTED',
                  'ACDB_ORIGINAL', 'ACDB_EXPANDER_OFF'] + [f'ACDB_MASK_{mask}' for mask in range(1, 8)]
        capture = '\n'.join(f'printf "%s=%s\\n" {name} "${name}"' for name in fields) + '\n'
        evo = "select_firmware_profile 01.00_20250708_private_user 'Pocket EVO' AR07\n"
        smini = "select_firmware_profile 01.00_20260123_private_user 'Pocket S mini' AR16\n"
        fit = "select_firmware_profile 01.00_20260409_private_user 'Pocket FIT Elite' ''\n"
        ace = "select_firmware_profile 01.00_20250728_private_user 'Pocket ACE' AR06\n"
        for selection in [f'select_firmware_profile {existing.FW["0708"]}\n', f'select_firmware_profile {existing.FW["0303"]}\n',
                          evo, smini, fit, ace, 'select_firmware_profile 01.00_unknown || :\n']:
            with self.subTest(selection=selection):
                baseline = self.run_backend(selection + capture)
                after = self.run_backend(self.select() + selection + capture)
                self.assertEqual(baseline.returncode, 0, baseline.stderr)
                self.assertEqual(after.stdout, baseline.stdout)
        own = self.run_backend(self.select() + capture)
        for other in (evo, smini, fit, ace):
            self.assertEqual(self.run_backend(other + self.select() + capture).stdout, own.stdout)
        self.assertIn('PROFILE_SUFFIX=/s2pro1126\n', own.stdout)
        self.assertIn('MIXER_PROFILE_SUFFIX=/s2pro1126\n', own.stdout)
        self.assertIn('VOLUME_PROFILE_SUFFIX=\n', own.stdout)
        self.assertIn('TABLE_REL=vendor/etc/default_volume_tables_ar10.xml\n', own.stdout)
        self.assertIn('PRIMARY_KIND=kalama\n', own.stdout)
        self.assertIn('VOLUME_EXPECTED=' + ' '.join(STOCK_CURVE), own.stdout)
        for mask in range(1, 8):
            self.assertIn(f'ACDB_MASK_{mask}=' + digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'), own.stdout)
        # Every other device keeps the plain table path.
        for other in (evo, smini, fit, ace):
            self.assertIn('VENDOR_TABLE=/vendor/etc/default_volume_tables.xml\n', self.run_backend(other + capture).stdout)

    def test_expected_curve_is_the_tables_own(self):
        self.assertEqual(table_curve(CONFIG / 'default_volume_tables.xml'), STOCK_CURVE)

    def test_firmware_curve_is_kept_and_verified(self):
        fields = self.report_fields(curve_probe(STOCK_CURVE))
        self.assertEqual(fields['supported'], '1', fields.get('support_reason'))
        self.assertEqual((fields['firmware_profile'], fields['device_profile'], fields['device_label']),
                         ('s2pro1126', 's2pro', 'Pocket S2 Pro'))
        self.assertEqual(fields['volume_builtin'], '1')
        self.assertEqual(fields['volume_state'], 'firmware_fixed_verified')
        self.assertEqual(fields['volume_expected_curve'], ' '.join(STOCK_CURVE))
        self.assertEqual(fields['media_gain_unity_supported'], '1')
        changed = STOCK_CURVE.copy(); changed[11] = '-3.5'
        self.assertEqual(self.report_fields(curve_probe(changed))['volume_state'], 'firmware_fixed')

    def test_game_path_and_exact_volume_files_are_the_s2pros_own(self):
        result = self.run_backend(self.select() + '''
for pair in 0:ull 1:ull 0:primary 1:primary; do
    printf '%s %s %s\\n' "$pair" "$(primary_asset "${pair%:*}" "${pair#*:}")" "$(primary_policy_hash "${pair%:*}" "${pair#*:}")"
done
for mask in 1 2 3; do printf '%s %s\\n' "$RM_ASSET.$(exact_volume_variant $mask).xml" "$(exact_volume_hash $mask)"; done
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = [line.split() for line in result.stdout.splitlines()]
        self.assertEqual([line[1] for line in lines[:4]], [
            'config/s2pro1126/audio_policy_configuration.original.xml',
            'config/s2pro1126/audio_policy_configuration.pcm8_24.xml',
            'config/s2pro1126/game_primary/audio_policy_configuration.original.xml',
            'config/s2pro1126/game_primary/audio_policy_configuration.pcm8_24.xml'])
        for _pair, asset, expected in lines[:4]:
            self.assertEqual(digest(PAYLOAD / asset), expected, asset)
        self.assertEqual(len(lines), 7)
        for asset, expected in lines[4:]:
            self.assertTrue(asset.startswith('config/s2pro1126/resourcemanager_pineapple_qrd.'), asset)
            self.assertEqual(digest(PAYLOAD / asset), expected, asset)

    def test_spectrum_bars_use_the_level_measured_on_the_s2pro(self):
        # Measured on the device 2026-12-14 (diagnostics/pocket-s2-pro-bars-20261214).
        source = (PAYLOAD / 'dmgaudio.sh').read_text()
        block = source.split('SPECTRUM_TAP_GAIN=\n', 1)[1].split('esac', 1)[0]
        self.assertIn('                s2pro:s2pro1126) SPECTRUM_TAP_GAIN=12;;\n', block)
        self.assertEqual(block.count('s2pro1126'), 1)
        # The other devices' levels are untouched.
        for line in ('evo:*) SPECTRUM_TAP_GAIN=24;;', 'dmg:0303) SPECTRUM_TAP_GAIN=20;;',
                     'dmg:0708) SPECTRUM_TAP_GAIN=20;;', 'smini:*) SPECTRUM_TAP_GAIN=24;;',
                     'ace:ace0728) SPECTRUM_TAP_GAIN=12;;', 'fitelite:fitelite0409) SPECTRUM_TAP_GAIN=12;;'):
            self.assertIn(line, block)

    def gate(self, profile, mixer, *, hash_is_fixed=True):
        source = (PAYLOAD / 'dmgaudio.sh').read_text()
        function = 'gate_status() {' + source.split('\ngate_status() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n'
        script = f'''
MIXER_SUPPORTED=1; FIRMWARE_PROFILE={profile}; MIXER_HASH=x
mixer_gate_off() {{ [ {1 if hash_is_fixed else 0} = 1 ]; }}
tinymix() {{ printf '%s' {shlex.quote(mixer)}; }}
{function}
gate_status; printf '%s\\n' "$GATE_STATUS"
'''
        import subprocess
        return subprocess.run(['sh', '-c', script], capture_output=True, text=True).stdout.strip()

    S2PRO_MIXER = ('214\tENUM\t1\tWSA2_RX0 INP0                            {left}\n'
                   '215\tENUM\t1\tWSA2_RX0 INP1                            ZERO\n'
                   '217\tENUM\t1\tWSA2_RX0 MIX INP                         ZERO\n'
                   '218\tENUM\t1\tWSA2_RX1 INP0                            {right}\n'
                   '222\tENUM\t1\tWSA2_RX0 INT0 SIDETONE MIX               ZERO\n'
                   '229\tBOOL\t1\tWSA2 Idle Detect                         Off\n')

    def test_idle_detector_status_reads_the_s2pros_own_speaker_controls(self):
        # Read on the device 2026-12-14: the amplifiers' controls are named WSA2_, and the status
        # line said "unknown" because it looked for WSA_.
        idle = self.S2PRO_MIXER.format(left='ZERO', right='ZERO')
        playing = self.S2PRO_MIXER.format(left='RX0', right='RX1')
        self.assertEqual(self.gate('s2pro1126', idle), 'idle')
        self.assertEqual(self.gate('s2pro1126', playing), 'configured_off')
        self.assertEqual(self.gate('s2pro1126', playing, hash_is_fixed=False), 'original')
        # Another input in use is still not judged.
        self.assertEqual(self.gate('s2pro1126', playing.replace('WSA2_RX0 INP1                            ZERO',
                                                                'WSA2_RX0 INP1                            RX2')), 'unknown')
        # Every other device still reads its WSA_ controls and nothing else.
        for profile in ('0708', '0303', 'evo0708', 'smini0123', 'ace0728'):
            self.assertEqual(self.gate(profile, idle), 'unknown', profile)
            self.assertEqual(self.gate(profile, idle.replace('WSA2', 'WSA')), 'idle', profile)
            self.assertEqual(self.gate(profile, playing.replace('WSA2', 'WSA')), 'configured_off', profile)
        self.assertEqual(self.gate('s2pro1126', idle.replace('WSA2', 'WSA')), 'unknown')


if __name__ == '__main__':
    unittest.main()
