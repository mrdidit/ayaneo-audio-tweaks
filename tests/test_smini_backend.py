"""Offline Pocket S mini profile isolation, staging and curve verification checks."""
from pathlib import Path
import hashlib
import shlex
import shutil
import sys
import unittest

import refusals

import test_firmware_backend as existing


ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
sys.path.insert(0, str(ROOT / 'tools'))
CONFIG = PAYLOAD / 'config/smini0123'
VENDOR = ROOT / 'diagnostics/devices/pocket-s-mini-20260123/compatibility-20261122-1739/vendor'
FIRMWARE = '01.00_20260123_private_user'
# The firmware's own speaker curve, as the app's probe read it on the device.
STOCK_CURVE = ['-758', '-44', '-40', '-34', '-28', '-24', '-20', '-16', '-12', '-8',
               '-6', '-4.8', '-3.6', '-1.8', '-0.8', '0']
GAMEWINDOW = 'ef5ad78d306ea392e90ca6c1b8d8f0aee33c0ad90bc0dd8d0b61b8545782da80'
MIXERS = ('original', 'fixed', 'original_quiet', 'fixed_quiet')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def smini_hashes():
    files = {
        'volume': 'audio_policy_volumes.xml',
        'table': 'default_volume_tables.xml',
        'mixer': 'mixer_paths_kalama_qrd_dvt.xml',
        'primary': 'audio_policy_configuration.xml',
        'acdb': 'QRD_DVT_acdb_cal.acdb',
    }
    return {key: digest(VENDOR / name) for key, name in files.items()}


def curve_probe(values):
    return ''.join(f'curve_{index}={value}\n' for index, value in enumerate(values)) + 'probe_ok=1\n'


class SminiBackendTests(unittest.TestCase):
    setUp = existing.FirmwareBackendTests.setUp
    run_backend = existing.FirmwareBackendTests.run_backend
    own_module = existing.FirmwareBackendTests.own_module
    report_mocks = existing.FirmwareBackendTests.report_mocks

    def select(self):
        return 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\nselect_firmware_profile ' + FIRMWARE + " 'Pocket S mini' AR16\n"

    def support_mocks(self, *, overrides=None, model='Pocket S mini', device_type='AR16', firmware=FIRMWARE):
        hashes = smini_hashes()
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

    def test_vendor_files_read_on_the_device_match_the_reused_payloads(self):
        # Byte-identical to files other profiles already carry.
        self.assertEqual(digest(VENDOR / 'audio_policy_volumes.xml'), digest(PAYLOAD / 'config/audio_policy_volumes.original.xml'))
        self.assertEqual(digest(VENDOR / 'audio_policy_configuration.xml'),
                         digest(PAYLOAD / 'config/0303/audio_policy_configuration.original.xml'))
        self.assertEqual((CONFIG / 'audio_policy_configuration.pcm8_24.xml').read_bytes(),
                         (PAYLOAD / 'config/0303/audio_policy_configuration.pcm8_24.xml').read_bytes())
        self.assertEqual((CONFIG / 'default_volume_tables.xml').read_bytes(), (VENDOR / 'default_volume_tables.xml').read_bytes())
        self.assertEqual((CONFIG / 'mixer_paths_kalama_qrd_dvt.original.xml').read_bytes(),
                         (VENDOR / 'mixer_paths_kalama_qrd_dvt.xml').read_bytes())

    def test_exact_smini_profile_is_supported_and_all_payloads_validate(self):
        result = self.run_backend(self.support_mocks() + '''
support_check || exit 92
validate_payload
printf '%s|%s|%s|%s|%s|%s\\n' "$FIRMWARE_PROFILE" "$DEVICE_PROFILE" "$DEVICE_LABEL" "$FIRMWARE_TESTING" "$VOLUME_BUILTIN" "$GAMEWINDOW_HASH"
media_gain_unity_supported && echo media_gain_supported
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [f'smini0123|smini|Pocket S mini|1|1|{GAMEWINDOW}', 'media_gain_supported'])

    def test_model_type_build_must_match_as_a_tuple(self):
        identities = [
            ('Pocket DMG', 'AR16', FIRMWARE),
            ('Pocket S mini', 'AR02', FIRMWARE),
            ('Pocket S mini', 'AR07', FIRMWARE),
            ('Pocket EVO', 'AR16', FIRMWARE),
            ('Pocket S mini', 'AR16', '01.00_20250708_private_user'),
            ('Pocket S mini', 'AR16', '01.00_20260303_private_user'),
            ('Pocket S mini', 'AR16', FIRMWARE + '_modified'),
            ('Pocket S mini', '', FIRMWARE),
        ]
        for model, device_type, firmware in identities:
            with self.subTest(model=model, device_type=device_type, firmware=firmware):
                body = self.support_mocks(model=model, device_type=device_type, firmware=firmware)
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.IDENTITY)

    def test_unsupported_message_lists_the_new_profile(self):
        # Later checks overwrite the reason on a mocked device, so read the script's own text.
        self.assertIn("supported profiles are DMG 0708, DMG 0303, EVO 0708 and S mini 0123'",
                      (PAYLOAD / 'dmgaudio.sh').read_text())

    def test_gamewindow_is_pinned_per_profile(self):
        # The real check, not the mock: each profile accepts its own inspected APK only.
        script = self.select() + '''
pm() { printf 'package:/data/app/gw/base.apk\\n'; }
file_sha256() { printf '%s' "$TEST_APK"; }
'''
        for apk, accepted in [(GAMEWINDOW, True), ('20fdc4eff9baa84f6c62081a44b71dc573e0aa8e99dab22ca770a3bbfc260b77', False)]:
            with self.subTest(apk=apk):
                result = self.run_backend(f'TEST_APK={apk}\n' + script + 'gamewindow_compatible\n')
                self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
        result = self.run_backend(f'TEST_APK={GAMEWINDOW}\n' + script +
                                  'select_firmware_profile 01.00_20250708_private_user\nCHECKED_APK_PATH=\ngamewindow_compatible\n')
        self.assertNotEqual(result.returncode, 0)

    def test_dmg_and_evo_files_rejected_even_when_owned(self):
        self.own_module()
        overrides = [{'mixer': digest(PAYLOAD / f'config/mixer_paths_kalama_qrd_dvt.{name}.xml')} for name in MIXERS]
        overrides += [{'table': digest(PAYLOAD / 'config/default_volume_tables.xml')},
                      {'table': digest(PAYLOAD / 'config/0303/default_volume_tables.xml')},
                      {'acdb': existing.profile_hashes('0303')['acdb']},
                      {'acdb': existing.profile_hashes('0708')['acdb']},
                      {'acdb': digest(ROOT / 'EVO/vendor/QRD_DVT_acdb_cal.acdb')}]
        overrides += [{'acdb': digest(existing.config_dir(profile) / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')}
                      for profile in ['0708', '0303'] for mask in range(1, 8)]
        for override in overrides:
            with self.subTest(override=override):
                refusals.assert_refused(self, self.support_mocks(overrides=override) + '\nsupport_check\n',
                                        refusals.TABLE, refusals.CALIBRATION, refusals.MIXER)

    def test_smini_files_rejected_on_the_dmg(self):
        self.own_module()
        for name in MIXERS:
            with self.subTest(mixer=name):
                override = {'mixer': digest(CONFIG / f'mixer_paths_kalama_qrd_dvt.{name}.xml')}
                body = existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=override)
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.MIXER)

    def test_all_known_smini_patches_require_owned_module(self):
        patches = [{'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} for mask in (1, 7, 8, 16, 31)]
        patches += [{'mixer': digest(CONFIG / f'mixer_paths_kalama_qrd_dvt.{name}.xml')} for name in MIXERS[1:]]
        patches.append({'primary': digest(CONFIG / 'audio_policy_configuration.pcm8_24.xml')})
        # The low latency speaker route variants are the DMG 0708 policy files.
        patches += [{'primary': digest(PAYLOAD / f'config/audio_policy_configuration.{name}.xml')}
                    for name in ('original', 'pcm8_24')]
        for override in patches:
            with self.subTest(override=override):
                body = self.support_mocks(overrides=override) + '\nsupport_check\n'
                refusals.assert_refused(self, body, refusals.UNOWNED)
                module = self.own_module()
                result = self.run_backend(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                shutil.rmtree(module)

    def test_upgrade_from_the_earlier_test_build_is_supported_and_needs_apply(self):
        """The earlier S mini test build mounted its own masks 8-31 (no Primary edits)."""
        import patch_factory_dsp as factory
        old = factory.SUPERSEDED['smini0123']
        self.assertEqual(sorted(old), list(range(8, 32)))
        current = {digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb') for mask in range(8, 32)}
        self.assertFalse(current & set(old.values()))
        # The hash the device reported after installing the new build.
        self.assertEqual(old[31], '4bceec5e21d633f6af94c94afde595d67f115c481250013c5cb6dbf88f5dbc72')
        config = ('enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\nexpander_ll=1\nexpander_ull=1\n'
                  'expander_media=1\null_bass_bypass=1\nmedia_gain_unity=1\n')
        body = self.support_mocks(overrides={'acdb': old[31]}) + '\nsupport_check\n'
        # Without the app's own module it is an unknown patched file, as before.
        refusals.assert_refused(self, body, refusals.UNOWNED)
        self.own_module()
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        (self.state / 'config').write_text(config)
        result = self.run_backend(self.support_mocks(overrides={'acdb': old[31]}) + self.report_mocks()
                                  + "\napp_process() { printf %s 'probe_ok=1'; }\nreport\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        self.assertEqual(fields['supported'], '1', result.stdout)
        self.assertEqual((fields['expander_mounted_mask'], fields['acdb_superseded'], fields['reboot_required']),
                         ('31', '1', '1'))
        self.assertEqual((fields['ull_bass_bypass_state'], fields['media_gain_unity_state']), ('pending', 'pending'))
        self.assertEqual(fields['expander_ll_state'], 'configured')
        # Not superseded: the current mask 31 file of this build.
        fields_now = self.run_backend(self.support_mocks(overrides={
            'acdb': digest(CONFIG / 'QRD_DVT_acdb_cal.expander_31.acdb')}) + self.report_mocks()
            + "\napp_process() { printf %s 'probe_ok=1'; }\nreport\n").stdout
        self.assertIn('acdb_superseded=0', fields_now)
        self.assertIn('ull_bass_bypass_state=configured', fields_now)
        # Superseded hashes belong to the S mini only.
        dmg = existing.FirmwareBackendTests.support_mocks(self, '0708', overrides={'acdb': old[31]})
        refusals.assert_refused(self, dmg + '\nsupport_check\n', refusals.CALIBRATION)

    def test_every_option_stages_the_smini_files(self):
        for mask in (0, 1, 2, 4, 7, 8, 16, 24, 31):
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
                    # No volume overlay: the firmware curve is kept.
                    expected = {
                        'audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml': CONFIG / f'mixer_paths_kalama_qrd_dvt.{mixer}.xml',
                        'audio/sku_kalama_qssi/audio_policy_configuration.xml': CONFIG / 'audio_policy_configuration.pcm8_24.xml',
                    }
                    if mask:
                        expected['acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb'] = CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                    self.assertEqual({p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_file()}, set(expected))
                    for target, source in expected.items():
                        self.assertEqual((vendor / target).read_bytes(), source.read_bytes(), target)

    def test_game_path_stages_the_other_policy_on_each_profile(self):
        # The S mini's (and 0303's) policy is the 0708's minus the low latency speaker route, line for line.
        stock = (CONFIG / 'audio_policy_configuration.original.xml').read_text().splitlines()
        mmap = (PAYLOAD / 'config/audio_policy_configuration.original.xml').read_text().splitlines()
        changed = [i for i, (a, b) in enumerate(zip(stock, mmap)) if a != b]
        self.assertEqual(len(stock), len(mmap))
        self.assertEqual(len(changed), 12)
        for i in changed:
            self.assertEqual(mmap[i].replace('mmap_no_irq_out,', ''), stock[i])
        self.assertEqual(digest(CONFIG / 'audio_policy_configuration.original.xml'),
                         digest(PAYLOAD / 'config/0303/audio_policy_configuration.original.xml'))
        cases = {
            'smini': (self.select(), {
                (0, 'primary'): None, (1, 'primary'): CONFIG / 'audio_policy_configuration.pcm8_24.xml',
                (0, 'ull'): PAYLOAD / 'config/audio_policy_configuration.original.xml',
                (1, 'ull'): PAYLOAD / 'config/audio_policy_configuration.pcm8_24.xml'}),
            '0708': (existing.FirmwareBackendTests.select(self, '0708'), {
                (0, 'ull'): None, (1, 'ull'): PAYLOAD / 'config/audio_policy_configuration.pcm8_24.xml',
                (0, 'primary'): PAYLOAD / 'config/0303/audio_policy_configuration.original.xml',
                (1, 'primary'): PAYLOAD / 'config/0303/audio_policy_configuration.pcm8_24.xml'}),
        }
        for profile, (select, sources) in cases.items():
            for (precision, path), source in sources.items():
                with self.subTest(profile=profile, precision=precision, path=path):
                    module = self.directory / 'module'
                    shutil.rmtree(module, ignore_errors=True)
                    shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                    result = self.run_backend(select + f"""
validate_payload
begin_apply_transaction
stage_module 0 0 {precision} 0 0 0 0 0 0 0 0 {path}
APPLY_PENDING=0
""")
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    target = module / 'system/vendor/etc/audio/sku_kalama_qssi/audio_policy_configuration.xml'
                    if source is None:
                        self.assertFalse(target.exists())
                    else:
                        self.assertEqual(target.read_bytes(), source.read_bytes())
        # A fresh transaction: the loop above left one open, which alone would refuse the next.
        shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
        shutil.rmtree(self.directory / 'module', ignore_errors=True)
        result = self.run_backend(self.select() + 'validate_payload\nbegin_apply_transaction\nstage_module 0 0 0 0 0 0 0 0 0 0 0 fast\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('error=Invalid primary output options', result.stdout)

    def test_game_path_status_and_config(self):
        self.own_module()
        ull = digest(PAYLOAD / 'config/audio_policy_configuration.original.xml')
        base = 'enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n'
        def fields(config, primary=None, profile=None):
            (self.state / 'config').write_text(config)
            overrides = {'primary': primary} if primary else None
            mocks = (existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=overrides) if profile == '0708'
                     else self.support_mocks(overrides=overrides))
            result = self.run_backend(mocks + self.report_mocks() + "\napp_process() { printf %s 'probe_ok=1'; }\nreport\n")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        keys = ('game_path_factory', 'game_path_requested', 'game_path_state')
        f = fields(base)
        self.assertEqual(tuple(f[k] for k in keys), ('primary', 'primary', 'original'))
        self.assertEqual(f['game_path_mounted'], 'primary')
        f = fields(base + 'game_path=ull\n')
        self.assertEqual((f['game_path_requested'], f['game_path_state'], f['precision_state'], f['reboot_required']),
                         ('ull', 'pending', 'original', '1'))
        f = fields(base + 'game_path=ull\n', primary=ull)
        self.assertEqual((f['supported'], f['game_path_state'], f['game_path_mounted'], f['precision_state']),
                         ('1', 'configured', 'ull', 'original'))
        # Mounted but no longer asked for: back to stock after a restart.
        f = fields(base, primary=ull)
        self.assertEqual((f['game_path_state'], f['reboot_required']), ('pending', '1'))
        f = fields(base.replace('precision=0', 'precision=1') + 'game_path=ull\n',
                   primary=digest(PAYLOAD / 'config/audio_policy_configuration.pcm8_24.xml'))
        self.assertEqual((f['game_path_state'], f['precision_state']), ('configured', 'configured'))
        # The DMG 0708 ships the ULL route; the Primary choice is the 0303 policy.
        f = fields(base, profile='0708')
        self.assertEqual(tuple(f[k] for k in keys), ('ull', 'ull', 'original'))
        f = fields(base + 'game_path=primary\n', profile='0708')
        self.assertEqual((f['game_path_state'], f['reboot_required']), ('pending', '1'))
        f = fields(base + 'game_path=primary\n', profile='0708',
                   primary=digest(PAYLOAD / 'config/0303/audio_policy_configuration.original.xml'))
        self.assertEqual((f['supported'], f['game_path_state'], f['game_path_mounted']), ('1', 'configured', 'primary'))
        # The key is written only away from the firmware's path, so other configs stay byte for byte the same.
        for path, expected in (('', None), ('primary', None), ('ull', 'game_path=ull')):
            result = self.run_backend(self.select() + f'prepare_state\nwrite_config 0 0 aya 1 0 0 0 0 0 0 recommended "" 0 0 0 0 {path}\n')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            lines = [l for l in (self.state / 'config').read_text().splitlines() if l.startswith('game_path')]
            self.assertEqual(lines, [expected] if expected else [])
        result = self.run_backend(self.select() + 'prepare_state\nwrite_config 0 0 aya 1 0 0 0 0 0 0 recommended "" 0 0 0 0 1\n')
        self.assertNotEqual(result.returncode, 0)
        # Refused before anything is written: the last valid choice stays.
        self.assertEqual([l for l in (self.state / 'config').read_text().splitlines() if l.startswith('game_path')], ['game_path=ull'])

    def test_boot_worker_profile_hashes_need_no_config_assets(self):
        self.own_module()
        for mask in (0, 1, 2, 3, 4, 5, 6, 7, 8, 16, 31):
            overrides = {'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} if mask else {}
            with self.subTest(mask=mask):
                result = self.run_backend(self.support_mocks(overrides=overrides) + '''
PAYLOAD_KEEP=$PAYLOAD
support_check || exit 93
printf '%s|%s\\n' "$FIRMWARE_PROFILE" "$(expander_hash_mask "$ACDB_HASH")"
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.strip(), f'smini0123|{mask}')
        for mask in range(1, 8):
            with self.subTest(embedded=mask):
                result = self.run_backend(self.support_mocks(overrides={'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')}) + '''
PAYLOAD=/nonexistent-module-backend
support_check || exit 93
printf '%s\\n' "$(expander_hash_mask "$ACDB_HASH")"
''')
                self.assertEqual(result.stdout.strip(), str(mask), result.stdout + result.stderr)

    def test_profile_transitions_reset_mixer_gamewindow_and_paths(self):
        fields = ['FIRMWARE_PROFILE', 'DEVICE_PROFILE', 'DEVICE_LABEL', 'FIRMWARE_TESTING',
                  'PROFILE_SUFFIX', 'VOLUME_PROFILE_SUFFIX', 'MIXER_PROFILE_SUFFIX', 'VOLUME_BUILTIN_PROFILE',
                  'VOLUME_FIXED', 'VOLUME_EXPECTED', 'TABLE_ORIGINAL', 'PRIMARY_ORIGINAL', 'PRIMARY_PCM24',
                  'MIXER_ORIGINAL', 'MIXER_FIXED', 'MIXER_ORIGINAL_QUIET', 'MIXER_FIXED_QUIET', 'GAMEWINDOW_HASH',
                  'ACDB_ORIGINAL', 'ACDB_EXPANDER_OFF'] + [f'ACDB_MASK_{mask}' for mask in range(1, 8)]
        capture = '\n'.join(f'printf "%s=%s\\n" {name} "${name}"' for name in fields) + '\n'
        evo = "select_firmware_profile 01.00_20250708_private_user 'Pocket EVO' AR07\n"
        for selection in [f'select_firmware_profile {existing.FW["0708"]}\n', f'select_firmware_profile {existing.FW["0303"]}\n',
                          evo, 'select_firmware_profile 01.00_unknown || :\n']:
            with self.subTest(selection=selection):
                baseline = self.run_backend(selection + capture)
                after = self.run_backend(self.select() + selection + capture)
                self.assertEqual(baseline.returncode, 0, baseline.stderr)
                self.assertEqual(after.stdout, baseline.stdout)
        own = self.run_backend(self.select() + capture)
        self.assertEqual(self.run_backend(evo + self.select() + capture).stdout, own.stdout)
        self.assertIn('MIXER_PROFILE_SUFFIX=/smini0123', own.stdout)
        self.assertIn('VOLUME_EXPECTED=' + ' '.join(STOCK_CURVE), own.stdout)
        self.assertIn('MIXER_ORIGINAL=' + digest(VENDOR / 'mixer_paths_kalama_qrd_dvt.xml'), own.stdout)
        dmg = self.run_backend(f'select_firmware_profile {existing.FW["0708"]}\n' + capture).stdout
        self.assertIn('MIXER_PROFILE_SUFFIX=\n', dmg)
        self.assertIn('MIXER_ORIGINAL=' + digest(PAYLOAD / 'config/mixer_paths_kalama_qrd_dvt.original.xml'), dmg)

    def test_firmware_curve_is_kept_and_verified(self):
        fields = self.report_fields(curve_probe(STOCK_CURVE))
        self.assertEqual(fields['supported'], '1', fields.get('support_reason'))
        self.assertEqual(fields['volume_builtin'], '1')
        self.assertEqual(fields['volume_state'], 'firmware_fixed_verified')
        self.assertEqual(fields['volume_expected_curve'], ' '.join(STOCK_CURVE))
        self.assertEqual(fields['media_gain_unity_supported'], '1')
        captured = (VENDOR.parent / 'snapshots/speaker-volume-curve.txt').read_text()
        self.assertEqual(self.report_fields(captured)['volume_state'], 'firmware_fixed_verified')
        changed = STOCK_CURVE.copy(); changed[11] = '-4.7'
        self.assertEqual(self.report_fields(curve_probe(changed))['volume_state'], 'firmware_fixed')

    def test_recommended_volume_switch_requests_no_overlay(self):
        fields = self.report_fields(curve_probe(STOCK_CURVE), 'enabled=1\nvolume=1\ngate=0\nprecision=0\neq=aya\n')
        self.assertEqual(fields['volume_state'], 'firmware_fixed_verified')
        self.assertEqual(fields['reboot_required'], '0')


if __name__ == '__main__':
    unittest.main()
