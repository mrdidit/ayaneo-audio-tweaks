"""The USB headphone filter stage: files, device recipe, staging and status, all offline."""
from pathlib import Path
import difflib
import hashlib
import json
import re
import shutil
import sys
import unittest

import test_expander_backend as old
import test_factory_dsp_backend as factory

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
sys.path.insert(0, str(ROOT / 'tools'))
import patch_usb_stage  # noqa: E402
import patch_ull_open_level  # noqa: E402
import make_exact_volume_variants as rm  # noqa: E402

MANIFEST = json.loads((PAYLOAD / 'config/factory-dsp-variants.json').read_text())
STOCK = (ROOT / 'diagnostics/precision-test/QRD_DVT_acdb_cal.acdb').read_bytes()
TRIAL = ROOT / 'diagnostics/headphone-eq-20261225/trial-files'
RM_RELATIVE = Path('system/vendor/etc/audio/sku_kalama/resourcemanager_kalama_qrd.xml')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def base(mask):
    """The calibration file of a mask below 64, as the app makes it."""
    if mask == 0:
        return STOCK
    if mask <= 32:
        return (PAYLOAD / f'config/QRD_DVT_acdb_cal.expander_{mask}.acdb').read_bytes()
    return patch_ull_open_level.apply((PAYLOAD / f'config/QRD_DVT_acdb_cal.expander_{mask - 32}.acdb').read_bytes())


class UsbStageFileTests(unittest.TestCase):
    def test_manifest_names_one_stage_for_the_dmg_0708_only(self):
        stage = MANIFEST['usb_stage']
        self.assertEqual((stage['mask_bit'], stage['subgraph'], stage['module'], stage['instance']),
                         (64, '0xb0000097', '0x7001014', '0x4935'))
        self.assertEqual(sorted(map(int, stage['variants'])), list(range(64, 128)))
        self.assertEqual(len(set(stage['variants'].values())), 64)
        self.assertEqual(sha((PAYLOAD / 'config/usb-stage.pool').read_bytes()), stage['asset_sha256'])
        for other in ('0303', 'evo0708', 'smini0123', 'ace0728', 's2pro1126', 'ds1226', 'fitelite0409'):
            manifest = json.loads((PAYLOAD / 'config' / other / 'factory-dsp-variants.json').read_text())
            self.assertNotIn('usb_stage', manifest, other)
            self.assertFalse((PAYLOAD / 'config' / other / 'usb-stage.pool').exists(), other)

    def test_the_file_heard_on_the_device_is_the_file_of_its_mask(self):
        # 2026-12-25: the DMG ran mask 63, and the trial file was that file with the stage.
        self.assertEqual(sha(base(63)), '06a5315f5960b0608fd9a04b13b5fde2326ee5b234a7920f1bf9e9a9558a664c')
        heard = (TRIAL / 'study-usb-filter-mask63.acdb').read_bytes()
        self.assertEqual(MANIFEST['usb_stage']['variants']['127'], sha(heard))
        self.assertEqual(patch_usb_stage.apply(base(63)), heard)

    def test_generator_and_device_recipe_agree_on_sampled_masks(self):
        steps = patch_usb_stage.recipe(STOCK)
        for mask in (0, 1, 24, 31, 32, 45):
            with self.subTest(mask=mask):
                data = base(mask)
                made = patch_usb_stage.apply(data)
                self.assertEqual(patch_usb_stage.compose(data, steps), made)
                self.assertEqual(sha(made), MANIFEST['usb_stage']['variants'][str(mask + 64)])
                self.assertEqual(len(made), len(data) + len(steps['added']) + 8)

    def test_stage_has_no_calibration_and_sits_between_logging_and_the_last_mixer(self):
        made = patch_usb_stage.Acdb(patch_usb_stage.apply(STOCK))
        self.assertFalse([row for row in made.calibrations() if row.instance == patch_usb_stage.INSTANCE])
        seen = 0
        for _, offset in patch_usb_stage.rows(made):
            for subgraph, _, records in patch_usb_stage.parse(made.pool(offset)[1]):
                if subgraph != patch_usb_stage.SUBGRAPH:
                    continue
                seen += 1
                body = dict((parameter, value) for _, parameter, value in records)[patch_usb_stage.CONNECTIONS]
                words = [int.from_bytes(body[i:i + 4], 'little') for i in range(0, len(body), 4)]
                links = {tuple(words[1 + 4 * i:5 + 4 * i]) for i in range(words[0])}
                self.assertIn((0x4360, 1, 0x4935, 2), links)
                self.assertIn((0x4935, 1, 0x449f, 2), links)
                self.assertFalse([link for link in links if link[0] == 0x4360 and link[2] == 0x449f])
        self.assertEqual(seen, patch_usb_stage.REPOINTED_ROWS)

    def test_a_file_that_has_the_stage_is_refused(self):
        with self.assertRaises(Exception):
            patch_usb_stage.apply(patch_usb_stage.apply(STOCK))

    def test_usb_configuration_twins_differ_by_four_lines_only(self):
        stock = rm.STOCK.read_bytes()
        plain = dict(rm.variants(stock))
        plain[''] = stock
        twins = rm.usb_variants(stock)
        self.assertEqual(sorted(twins), ['both_usb', 'music_usb', 'ull_usb', 'usb'])
        for name, data in twins.items():
            source = plain['' if name == 'usb' else name[:-4]].decode().splitlines()
            lines = data.decode().splitlines()
            changes = [line for line in difflib.ndiff(source, lines) if line[:1] in '+-?']
            self.assertEqual([line[2:].strip() for line in changes],
                             ['<bit_width>24</bit_width>',
                              '<supported_bit_format>PAL_AUDIO_FMT_PCM_S24_3LE</supported_bit_format>'] * 2)
            self.assertTrue(all(line.startswith('+ ') for line in changes))
            for device in rm.USB_OUTPUTS:
                at = lines.index('            <id>%s</id>' % device)
                self.assertEqual([line.strip() for line in lines[at + 1:at + 4]],
                                 ['<back_end_name>USB_AUDIO-RX</back_end_name>', '<bit_width>24</bit_width>',
                                  '<supported_bit_format>PAL_AUDIO_FMT_PCM_S24_3LE</supported_bit_format>'])
            self.assertEqual((PAYLOAD / f'config/resourcemanager_kalama_qrd.{name}.xml').read_bytes(), data)
        self.assertEqual(twins['both_usb'], (TRIAL / 'rm-usb24.xml').read_bytes())
        self.assertEqual(plain['both'], (TRIAL / 'rm-mounted.xml').read_bytes())


class UsbStageBackendTests(unittest.TestCase):
    setUp = old.ExpanderBackendTests.setUp
    own_module = old.ExpanderBackendTests.own_module
    run_backend = factory.FactoryDspBackendTests.run_backend
    apply_mocked = factory.FactoryDspBackendTests.apply_mocked

    def stage(self, arguments, profile='0708'):
        module = self.directory / 'module'
        shutil.rmtree(module, ignore_errors=True)
        shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
        result = self.run_backend(f'begin_apply_transaction\nstage_module {arguments}\nAPPLY_PENDING=0\n', profile=profile)
        return result, module

    def test_device_makes_every_sampled_stage_file_and_its_configuration(self):
        # stage_module: volume gate precision quiet ll ull media bass gain exact_music exact_ull game usb
        for mask, exact_music, exact_ull in ((0, 0, 0), (1, 1, 0), (31, 0, 0), (0, 0, 1), (31, 1, 1), (10, 0, 1)):
            with self.subTest(mask=mask, exact_music=exact_music, exact_ull=exact_ull):
                bits = ' '.join(str((mask >> n) & 1) for n in range(5))
                result, module = self.stage(f'0 0 0 0 {bits} {exact_music} {exact_ull} ull 1')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                full = mask + 32 * exact_ull
                made = (module / old.RELATIVE).read_bytes()
                self.assertEqual(sha(made), MANIFEST['usb_stage']['variants'][str(full + 64)])
                self.assertEqual(made, patch_usb_stage.apply(base(full)))
                name = {(0, 0): 'usb', (1, 0): 'music_usb', (0, 1): 'ull_usb', (1, 1): 'both_usb'}[(exact_music, exact_ull)]
                self.assertEqual((module / RM_RELATIVE).read_bytes(),
                                 (PAYLOAD / f'config/resourcemanager_kalama_qrd.{name}.xml').read_bytes())
                self.assertFalse(list(module.rglob('*.base')))

    def test_without_the_option_nothing_of_it_is_staged(self):
        result, module = self.stage('0 0 0 0 1 0 0 0 0 0 0 ull 0')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((module / old.RELATIVE).read_bytes(), base(1))
        self.assertFalse((module / RM_RELATIVE).exists())
        result, module = self.stage('0 0 0 0 1 0 0 0 0 0 0 ull')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((module / old.RELATIVE).read_bytes(), base(1))

    def test_other_devices_refuse_the_option(self):
        for profile in ('0303', 'evo0708'):
            with self.subTest(profile=profile):
                result, module = self.stage('0 0 0 0 0 0 0 0 0 0 0 ull 1', profile=profile)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Invalid speaker calibration options', result.stdout)
                self.assertFalse(module.exists())
                for call in ('usb_eq_supported', 'calibration_mask 0 0 0 0 0 0 1', 'exact_volume_hash 4',
                             'exact_volume_hash_mask dc592b483756cf2fad8ea04800d1628ea6ed34d714ab5851d716115c1c576265',
                             'stage_calibration 64 /dev/null', 'expander_profile_hash 64'):
                    self.assertNotEqual(self.run_backend(call, profile=profile).returncode, 0, call)

    def test_masks_and_hashes_map_both_ways_on_the_dmg_0708(self):
        self.assertEqual(self.run_backend('calibration_mask 1 1 1 1 1 1 1', profile='0708').stdout, '127')
        self.assertEqual(self.run_backend('calibration_mask 1 0 0 0 0 0 0', profile='0708').stdout, '1')
        self.assertNotEqual(self.run_backend('calibration_mask 0 0 0 0 0 0 2', profile='0708').returncode, 0)
        for mask, digest in MANIFEST['usb_stage']['variants'].items():
            result = self.run_backend(f'expander_hash_mask {digest}\nprintf " "\nexpander_profile_hash {mask}', profile='0708')
            self.assertEqual(result.stdout.split(), [mask, digest])
        for mask, name in ((4, 'usb'), (5, 'music_usb'), (6, 'ull_usb'), (7, 'both_usb')):
            digest = sha((PAYLOAD / f'config/resourcemanager_kalama_qrd.{name}.xml').read_bytes())
            result = self.run_backend(f'exact_volume_hash_mask {digest}\nprintf " "\nexact_volume_hash {mask}\nprintf " "\nexact_volume_variant {mask}', profile='0708')
            self.assertEqual(result.stdout.split(), [str(mask), digest, name])
        self.assertEqual(self.run_backend('exact_volume_mask 1 0 1', profile='0708').stdout, '5')
        self.assertEqual(self.run_backend('exact_volume_mask 1 1', profile='0708').stdout, '3')

    def test_a_wrong_byte_in_the_new_records_is_never_mounted(self):
        copy = self.directory / 'payload'
        shutil.copytree(PAYLOAD / 'config', copy / 'config', ignore=shutil.ignore_patterns('0303', 'evo0708', 'smini0123', 'ace0728', 's2pro1126', 'ds1226', 'fitelite0409'))
        shutil.copy2(PAYLOAD / 'factory_dsp_profiles.sh', copy / 'factory_dsp_profiles.sh')
        records = copy / 'config/usb-stage.pool'
        data = bytearray(records.read_bytes())
        data[100] ^= 1
        records.write_bytes(data)
        target = self.directory / 'made.acdb'
        result = self.run_backend(f'PAYLOAD={copy}\nstage_calibration 65 {target}', profile='0708')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.directory / 'made.acdb.base').exists())

    def test_apply_carries_the_option_and_saves_it_only_when_on(self):
        text = (PAYLOAD / 'dmgaudio.sh').read_text()
        self.assertIn('"$exact_volume_music" "$exact_volume_ull" "$game_path" "$usb_eq"\n', text)
        self.assertEqual(text.count('"$game_path" "$usb_eq" ||'), 2)
        self.assertIn("[ \"$usb_eq\" = 0 ] || usb_eq_supported || fail 'The USB headphone EQ is not available on this device'", text)
        off = self.run_backend('write_config 0 0 aya 1 0 0 0 0 0 0 recommended "" 0 0 0 0 ull 0\ncat "$STATE/config"', profile='0708')
        on = self.run_backend('write_config 0 0 aya 1 0 0 0 0 0 0 recommended "" 0 0 0 0 ull 1\ncat "$STATE/config"\nprintf "choice=%s" "$(usb_eq_choice)"', profile='0708')
        legacy = self.run_backend('write_config 0 0 aya 1 0 0 0 0 0 0 recommended "" 0 0 0 0 ull\ncat "$STATE/config"', profile='0708')
        self.assertEqual(off.returncode + on.returncode + legacy.returncode, 0, on.stdout + on.stderr)
        self.assertNotIn('usb_eq', off.stdout)
        self.assertEqual(off.stdout, legacy.stdout)
        self.assertIn('\nusb_eq=1\n', on.stdout)
        self.assertTrue(on.stdout.endswith('choice=1'))

    def test_headphone_script_takes_the_loaded_files_as_the_real_backend_reports_them(self):
        # The real dmgaudio.sh, the real maps, and the script's own check, cut out of usb_system_eq.sh:
        # what a Pocket DMG 0708 has loaded after "Apply selections" and a restart (read on one, 2026-12-25).
        script = (PAYLOAD / 'usb_system_eq.sh').read_text()
        check = 'usb_supported() {' + script.split('\nusb_supported() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n'
        self.assertIn('expander_hash_mask "${ACDB_HASH:-}"', check)
        variants = MANIFEST['usb_stage']['variants']
        configuration = {name: sha((PAYLOAD / f'config/resourcemanager_kalama_qrd.{name}.xml').read_bytes())
                         for name in ('usb', 'music_usb', 'ull_usb', 'both_usb', 'both')}

        def ask(calibration, resource, profile='0708'):
            self.own_module()
            return self.run_backend(
                # support_check's own two fingerprint lines and its exact-volume call, on given fingerprints.
                f'support_check() {{ ACDB_HASH={calibration}; RM_HASH={resource}; exact_volume_support || :; return 0; }}\n'
                'conflicts() { return 0; }\n' + check + 'usb_supported && printf yes || printf "no:%s" "$SUPPORT_REASON"',
                profile=profile).stdout

        self.assertEqual(ask(variants['127'], configuration['both_usb']), 'yes')
        self.assertEqual(ask(variants['64'], configuration['usb']), 'yes')
        self.assertEqual(ask(variants['95'], configuration['music_usb']), 'yes')
        for calibration, resource in ((sha(base(63)), configuration['both_usb']), (variants['127'], configuration['both']),
                                      (sha(base(63)), configuration['both']), ('0' * 64, configuration['both_usb']),
                                      (variants['127'], '0' * 64)):
            self.assertIn('Apply and restart', ask(calibration, resource))
        self.assertIn('0708 only', ask(variants['127'], configuration['both_usb'], profile='evo0708'))

    def test_status_needs_both_files(self):
        def status(calibration_mounted, calibration_desired, rm_mounted, rm_desired, supported=1):
            return self.run_backend(
                f'EXACT_VOLUME_SUPPORTED={supported}; EXPANDER_MOUNTED_MASK={calibration_mounted}; EXPANDER_DESIRED_MASK={calibration_desired}\n'
                f'EXACT_VOLUME_MOUNTED_MASK={rm_mounted}; EXACT_VOLUME_DESIRED_MASK={rm_desired}\nusb_eq_status\nprintf %s "$USB_EQ_STATUS"',
                profile='0708').stdout
        self.assertEqual(status(0, 0, 0, 0), 'original')
        self.assertEqual(status(127, 127, 7, 7), 'configured')
        self.assertEqual(status(63, 127, 3, 7), 'pending')
        self.assertEqual(status(127, 63, 7, 3), 'pending')
        self.assertEqual(status(127, 127, 3, 3), 'pending')
        self.assertEqual(status('unknown', 0, 0, 0), 'unknown')
        self.assertEqual(status(0, 0, 0, 0, supported=0), 'unsupported')
        other = self.run_backend('EXACT_VOLUME_SUPPORTED=1; EXPANDER_MOUNTED_MASK=0; EXPANDER_DESIRED_MASK=0; EXACT_VOLUME_MOUNTED_MASK=0; EXACT_VOLUME_DESIRED_MASK=0\nusb_eq_status\nprintf %s "$USB_EQ_STATUS"', profile='evo0708').stdout
        self.assertEqual(other, 'unsupported')


if __name__ == '__main__':
    unittest.main()
