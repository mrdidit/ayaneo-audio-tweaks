"""Offline Pocket FIT Elite profile: identity, own vendor paths, staging and unsupported options."""
from pathlib import Path
import hashlib
import shlex
import shutil
import unittest

import refusals

import test_firmware_backend as existing


ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
CONFIG = PAYLOAD / 'config/fitelite0409'
VENDOR = ROOT / 'diagnostics/pocket-fit-elite-20261209/vendor/etc'
FIRMWARE = '01.00_20260409_private_user'
MODEL = 'Pocket FIT Elite'
# The firmware's own speaker curve (default_volume_tables.xml), at the 16 music steps.
STOCK_CURVE = ['-758', '-46', '-32', '-25.142857143', '-20', '-15.916666667', '-12.285714286',
               '-9.833333333', '-7.928571429', '-6.014285714', '-4.531428571', '-3.471428571',
               '-2.3375', '-1.2', '-0.5', '0']
GAMEWINDOW = '524f1ae2756d67fd9a449a5beb458a7204d8f8d7d29310ee973017c227ad4d4d'
ACDB = 'acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb'
PRIMARY = 'audio/audio_module_config_primary.xml'
RM = 'audio/sku_sun/resourcemanager_sun_qrd_sku2.xml'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit_hashes():
    return {'volume': digest(VENDOR / 'audio_policy_volumes.xml'),
            'table': digest(VENDOR / 'default_volume_tables.xml'),
            'mixer': digest(VENDOR / 'audio/sku_sun/mixer_paths_sun_qrd_sku2.xml'),
            'primary': digest(VENDOR / PRIMARY),
            'acdb': digest(VENDOR / ACDB)}


def curve_probe(values):
    return ''.join(f'curve_{index}={value}\n' for index, value in enumerate(values)) + 'probe_ok=1\n'


class FitEliteBackendTests(unittest.TestCase):
    setUp = existing.FirmwareBackendTests.setUp
    run_backend = existing.FirmwareBackendTests.run_backend
    own_module = existing.FirmwareBackendTests.own_module
    report_mocks = existing.FirmwareBackendTests.report_mocks

    def select(self):
        return 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + f"\nselect_firmware_profile {FIRMWARE} '{MODEL}' ''\n"

    def support_mocks(self, *, overrides=None, model=MODEL, device_type='', firmware=FIRMWARE):
        hashes = fit_hashes()
        hashes.update(overrides or {})
        body = existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=hashes, firmware=firmware)
        body = body.replace("printf 'Pocket DMG'", 'printf %s ' + shlex.quote(model))
        return body.replace('printf AR02', 'printf %s ' + shlex.quote(device_type))

    def report_fields(self, probe=curve_probe(STOCK_CURVE), config='enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n',
                      overrides=None, mocks=None):
        self.own_module()
        (self.state / 'config').write_text(config)
        body = self.support_mocks(overrides=overrides) + (mocks if mocks is not None else self.report_mocks())
        body += '\napp_process() { printf %s ' + shlex.quote(probe) + '; }\nDO_PROBE=1\nreport\n'
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)

    def stage(self, args, select=None):
        module = self.directory / 'module'
        shutil.rmtree(module, ignore_errors=True)
        shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
        result = self.run_backend((select or self.select()) + f'validate_payload\nbegin_apply_transaction\nstage_module {args}\nAPPLY_PENDING=0\n')
        vendor = module / 'system/vendor/etc'
        files = {p.relative_to(vendor).as_posix(): p for p in vendor.rglob('*') if p.is_file()} if vendor.exists() else {}
        return result, files

    def test_payload_copies_are_the_stock_files_read_on_the_device(self):
        self.assertEqual(digest(VENDOR / 'audio_policy_volumes.xml'), digest(PAYLOAD / 'config/audio_policy_volumes.original.xml'))
        self.assertEqual((CONFIG / 'default_volume_tables.xml').read_bytes(), (VENDOR / 'default_volume_tables.xml').read_bytes())
        self.assertEqual((CONFIG / 'audio_module_config_primary.original.xml').read_bytes(), (VENDOR / PRIMARY).read_bytes())

    def test_game_primary_variant_only_drops_raw_out_from_the_speaker_route(self):
        stock = (VENDOR / PRIMARY).read_text().splitlines()
        alt = (CONFIG / 'audio_module_config_primary.game_primary.xml').read_text().splitlines()
        self.assertEqual(len(stock), len(alt))
        changed = [i for i, (a, b) in enumerate(zip(stock, alt)) if a != b]
        self.assertEqual(len(changed), 1)
        self.assertIn('sink="speaker"', stock[changed[0]])
        self.assertEqual(stock[changed[0]].replace('raw_out,', ''), alt[changed[0]])

    def test_exact_volume_variants_change_only_the_volume_block(self):
        stock = (VENDOR / RM).read_text()
        for name in ('music', 'ull', 'both'):
            with self.subTest(variant=name):
                variant = (CONFIG / f'resourcemanager_sun_qrd_sku2.{name}.xml').read_text()
                head, tail = stock.split('    <config_volume>', 1)[0], stock.split('    </config_volume>\n', 1)[1]
                self.assertTrue(variant.startswith(head) and variant.endswith(tail))
                self.assertIn('<use_volume_set_param>1</use_volume_set_param>', variant)

    def test_exact_profile_is_supported_and_all_payloads_validate(self):
        result = self.run_backend(self.support_mocks() + '''
support_check || exit 92
validate_payload
printf '%s|%s|%s|%s|%s|%s|%s|%s\\n' "$FIRMWARE_PROFILE" "$DEVICE_PROFILE" "$DEVICE_LABEL" "$FIRMWARE_TESTING" "$VOLUME_BUILTIN" "$GAMEWINDOW_HASH" "$MIXER_SUPPORTED" "$PRECISION_SUPPORTED"
printf '%s\\n' "$VENDOR_ACDB" "$VENDOR_PRIMARY" "$VENDOR_RM" "$VENDOR_MIXER"
media_gain_unity_supported && echo media_gain_supported
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            f'fitelite0409|fitelite|{MODEL}|1|1|{GAMEWINDOW}|0|0',
            '/vendor/etc/' + ACDB, '/vendor/etc/' + PRIMARY, '/vendor/etc/' + RM,
            '/vendor/etc/audio/sku_sun/mixer_paths_sun_qrd_sku2.xml', 'media_gain_supported'])

    def test_model_type_build_must_match_as_a_tuple(self):
        for model, device_type, firmware in [
                ('Pocket DMG', '', FIRMWARE), ('Pocket S mini', '', FIRMWARE), ('Pocket FIT', '', FIRMWARE),
                (MODEL, 'AR16', FIRMWARE), (MODEL, '', '01.00_20260123_private_user'),
                (MODEL, '', FIRMWARE + '_modified')]:
            with self.subTest(model=model, device_type=device_type, firmware=firmware):
                body = self.support_mocks(model=model, device_type=device_type, firmware=firmware)
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.IDENTITY)

    def test_other_devices_files_are_rejected(self):
        self.own_module()
        for override in [{'acdb': existing.profile_hashes('0708')['acdb']},
                         {'primary': existing.profile_hashes('0708')['primary']},
                         {'table': digest(PAYLOAD / 'config/default_volume_tables.xml')},
                         {'mixer': digest(PAYLOAD / 'config/mixer_paths_kalama_qrd_dvt.fixed.xml')}]:
            with self.subTest(override=override):
                refusals.assert_refused(self, self.support_mocks(overrides=override) + '\nsupport_check\n',
                                        refusals.TABLE, refusals.PRIMARY, refusals.CALIBRATION, refusals.MIXER)

    def test_fit_files_rejected_on_the_dmg(self):
        self.own_module()
        for override in [{'acdb': digest(CONFIG / 'QRD_DVT_acdb_cal.expander_31.acdb')},
                         {'primary': digest(CONFIG / 'audio_module_config_primary.game_primary.xml')}]:
            with self.subTest(override=override):
                body = existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=override)
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.PRIMARY, refusals.CALIBRATION)

    def test_known_fit_patches_require_owned_module(self):
        patches = [{'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} for mask in (1, 7, 8, 16, 31)]
        patches.append({'primary': digest(CONFIG / 'audio_module_config_primary.game_primary.xml')})
        for override in patches:
            with self.subTest(override=override):
                body = self.support_mocks(overrides=override) + '\nsupport_check\n'
                refusals.assert_refused(self, body, refusals.UNOWNED)
                module = self.own_module()
                result = self.run_backend(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                shutil.rmtree(module)

    def test_calibration_and_exact_volume_stage_under_the_sun_paths(self):
        for mask in (0, 1, 2, 4, 7, 8, 16, 31):
            for exact in ((0, 0), (1, 0), (0, 1), (1, 1)):
                with self.subTest(mask=mask, exact=exact):
                    bits = ' '.join(str((mask >> bit) & 1) for bit in range(5))
                    result, files = self.stage(f'1 0 0 0 {bits} {exact[0]} {exact[1]}')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    expected = {}
                    if mask:
                        expected[ACDB] = CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                    if exact != (0, 0):
                        name = {(1, 0): 'music', (0, 1): 'ull', (1, 1): 'both'}[exact]
                        expected[RM] = CONFIG / f'resourcemanager_sun_qrd_sku2.{name}.xml'
                    # No volume overlay (firmware curve) and nothing under sku_kalama.
                    self.assertEqual(set(files), set(expected))
                    for target, source in expected.items():
                        self.assertEqual(files[target].read_bytes(), source.read_bytes(), target)

    def test_game_path_stages_the_module_config(self):
        result, files = self.stage('0 0 0 0 0 0 0 0 0 0 0 ull')
        self.assertEqual((result.returncode, files), (0, {}), result.stderr)
        result, files = self.stage('0 0 0 0 0 0 0 0 0 0 0 primary')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(set(files), {PRIMARY})
        self.assertEqual(files[PRIMARY].read_bytes(), (CONFIG / 'audio_module_config_primary.game_primary.xml').read_bytes())

    def test_mixer_and_24_bit_options_cannot_be_staged(self):
        for args in ('0 1 0 0', '0 0 0 1', '0 1 0 1', '0 0 1 0', '0 0 1 0 0 0 0 0 0 0 0 primary'):
            with self.subTest(args=args):
                result, files = self.stage(args)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn('error=Speaker mixer options are not available on this device' if args.split()[2] == '0'
                              else 'error=This primary output option is not available on this device', result.stdout)
                self.assertEqual(files, {})

    def test_report_marks_the_options_this_device_lacks(self):
        mocks = self.report_mocks().replace('gate_status() { GATE_STATUS=original; }\n', '').replace(
            'quiet_status() { QUIET_STATUS=original; }\n', '')
        fields = self.report_fields(mocks=mocks)
        self.assertEqual(fields['supported'], '1', fields.get('support_reason'))
        self.assertEqual((fields['mixer_supported'], fields['precision_supported']), ('0', '0'))
        self.assertEqual((fields['gate_state'], fields['quiet_state']), ('unsupported', 'unsupported'))
        self.assertEqual(fields['precision_state'], 'unsupported')
        self.assertEqual((fields['game_path_factory'], fields['game_path_state']), ('ull', 'original'))
        self.assertEqual(fields['media_gain_unity_supported'], '1')
        self.assertEqual(fields['reboot_required'], '0')

    def test_firmware_curve_is_kept_and_verified(self):
        fields = self.report_fields()
        self.assertEqual(fields['volume_builtin'], '1')
        self.assertEqual(fields['volume_state'], 'firmware_fixed_verified')
        self.assertEqual(fields['volume_expected_curve'], ' '.join(STOCK_CURVE))
        changed = STOCK_CURVE.copy(); changed[5] = '-16'
        self.assertEqual(self.report_fields(curve_probe(changed))['volume_state'], 'firmware_fixed')

    def test_game_path_status(self):
        base = 'enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n'
        alt = digest(CONFIG / 'audio_module_config_primary.game_primary.xml')
        f = self.report_fields(config=base + 'game_path=primary\n')
        self.assertEqual((f['game_path_requested'], f['game_path_state'], f['reboot_required']), ('primary', 'pending', '1'))
        f = self.report_fields(config=base + 'game_path=primary\n', overrides={'primary': alt})
        self.assertEqual((f['supported'], f['game_path_state'], f['game_path_mounted']), ('1', 'configured', 'primary'))

    def test_profile_transitions_restore_kalama_paths(self):
        names = ['FIRMWARE_PROFILE', 'VENDOR_MIXER', 'VENDOR_PRIMARY', 'VENDOR_ACDB', 'VENDOR_RM', 'RM_ASSET',
                 'RM_ORIGINAL', 'RM_MUSIC', 'RM_ULL', 'RM_BOTH', 'PRIMARY_KIND', 'MIXER_SUPPORTED',
                 'PRECISION_SUPPORTED', 'PRIMARY_PCM24', 'MIXER_FIXED', 'GAMEWINDOW_HASH', 'ACDB_ORIGINAL']
        capture = '\n'.join(f'printf "%s=%s\\n" {n} "${n}"' for n in names) + '\n'
        for selection in [f'select_firmware_profile {existing.FW["0708"]}\n', f'select_firmware_profile {existing.FW["0303"]}\n',
                          "select_firmware_profile 01.00_20250708_private_user 'Pocket EVO' AR07\n",
                          "select_firmware_profile 01.00_20260123_private_user 'Pocket S mini' AR16\n",
                          'select_firmware_profile 01.00_unknown || :\n']:
            with self.subTest(selection=selection):
                baseline = self.run_backend(selection + capture)
                after = self.run_backend(self.select() + selection + capture)
                self.assertEqual(baseline.returncode, 0, baseline.stderr)
                self.assertEqual(after.stdout, baseline.stdout)
                self.assertIn('sku_kalama', baseline.stdout)
        self.assertIn('VENDOR_ACDB=/vendor/etc/' + ACDB, self.run_backend(self.select() + capture).stdout)

    # ------------------------------------------------------- AYA EQ presence (audio_flinger dump)

    FIT_DUMP = ROOT / 'diagnostics/pocket-fit-elite-20261209/dumpsys-audio_flinger-game.txt'
    OLD_DUMP = ROOT / 'diagnostics/precision-test/retroarch-live-audioflinger.txt'

    def fit_dump_with_aya_eq(self, enabled='y'):
        """The captured FIT dump with its one effect turned into GameWindow's session 0 Dynamics Processing."""
        text = self.FIT_DUMP.read_text()
        for old, new in [('    1 effects for session 329\n', '    1 effects for session 0\n'),
                         ('\t\t00329   003   y          n        y       n\n',
                          f'\t\t00000   003   y          n        {enabled}       n\n'),
                         ('\t\t- UUID: 08b8b058-0590-11e5-ac71-0025b32654a0\n',
                          '\t\t- UUID: e0e6539b-1781-7261-676f-6d7573696340\n'),
                         ('\t\t\t 1653        0  yes    yes      0      0\n',
                          '\t\t\t 1234 2147483647  yes    yes      0      0\n')]:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        return text

    def presence(self, dump, select):
        (self.state / 'flinger').write_text(dump)
        result = self.run_backend(select + """
dumpsys() { [ "$*" = '-t 1 media.audio_flinger' ] || exit 99; cat "$STATE/flinger"; }
pidof() { printf 1234; }
eq_presence
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout.strip()

    def test_android_16_dump_layout_is_accepted_on_the_fit_elite_only(self):
        fit = self.FIT_DUMP.read_text()
        dmg = f'select_firmware_profile {existing.FW["0708"]}\n'
        smini = "select_firmware_profile 01.00_20260123_private_user 'Pocket S mini' AR16\n"
        self.assertEqual(self.presence(fit, self.select()), 'off')
        self.assertEqual(self.presence(self.fit_dump_with_aya_eq(), self.select()), 'on')
        self.assertEqual(self.presence(self.fit_dump_with_aya_eq('n'), self.select()), 'off')
        for select in (dmg, smini, ''):
            with self.subTest(select=select):
                # The kalama rule stays exact: no TimeCheck or retired line, no answer.
                self.assertEqual(self.presence(fit, select), 'unknown')
                self.assertEqual(self.presence(self.fit_dump_with_aya_eq(), select), 'unknown')
                self.assertEqual(self.presence(self.OLD_DUMP.read_text(), select), 'off')

    def test_fit_elite_dump_must_be_complete(self):
        fit = self.FIT_DUMP.read_text()
        for dump in (fit.split('Sound Dose:', 1)[0], fit.split('Device Effects:', 1)[0], fit.split('Patches:', 1)[0],
                     fit + '\nDUMP TIMEOUT\n', "Can't find service: media.audio_flinger",
                     'Patches:\nDevice Effects:\nSound Dose:\n'):
            with self.subTest(tail=dump[-40:]):
                self.assertEqual(self.presence(dump, self.select()), 'unknown')
        # The old devices' layout is not accepted on the FIT Elite either.
        self.assertEqual(self.presence(self.OLD_DUMP.read_text(), self.select()), 'unknown')

    def test_old_devices_report_no_new_keys(self):
        self.own_module()
        (self.state / 'config').write_text('enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n')
        body = existing.FirmwareBackendTests.support_mocks(self, '0708') + self.report_mocks()
        result = self.run_backend(body + "\napp_process() { printf %s 'probe_ok=1'; }\nreport\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn('mixer_supported=', result.stdout)
        self.assertNotIn('precision_supported=', result.stdout)

    def test_kalama_staging_keeps_the_released_directory_layout(self):
        dmg = 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + f'\nselect_firmware_profile {existing.FW["0708"]}\n'
        result, files = self.stage('0 0 0 0', select=dmg)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.directory / 'module/system/vendor/etc/audio/sku_kalama').is_dir())
        result, files = self.stage('0 0 0 0')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.directory / 'module/system/vendor/etc/audio').exists())

    def test_unsupported_message_is_the_released_text(self):
        self.assertIn("supported profiles are DMG 0708, DMG 0303, EVO 0708 and S mini 0123'", (PAYLOAD / 'dmgaudio.sh').read_text())


if __name__ == '__main__':
    unittest.main()
