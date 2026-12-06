"""Exercise persistent DSP selection, staging, removal and rollback offline."""
from pathlib import Path
import hashlib
import shlex
import shutil
import unittest

import test_expander_backend as old

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
PROFILES = {
    '0708': ('01.00_20250708_private_user', 'Pocket DMG', 'AR02', '', 32),
    '0303': ('01.00_20260303_private_user', 'Pocket DMG', 'AR02', '/0303', 32),
    'evo0708': ('01.00_20250708_private_user', 'Pocket EVO', 'AR07', '/evo0708', 32),
}


class FactoryDspBackendTests(unittest.TestCase):
    setUp = old.ExpanderBackendTests.setUp
    own_module = old.ExpanderBackendTests.own_module

    def run_backend(self, body, *, profile='evo0708', **kwargs):
        fw, model, kind, _, _ = PROFILES[profile]
        prefix = 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\n'
        prefix += 'select_firmware_profile ' + ' '.join(map(shlex.quote, (fw, model, kind))) + ' || exit 90\n'
        return old.ExpanderBackendTests.run_backend(self, prefix + body, **kwargs)

    def test_every_combination_stages_exact_asset_with_self_contained_worker(self):
        for profile, (_, _, _, suffix, count) in PROFILES.items():
            for mask in range(count):
                with self.subTest(profile=profile, mask=mask):
                    module = self.directory / 'module'
                    shutil.rmtree(module, ignore_errors=True)
                    shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                    bits = ' '.join(str((mask >> n) & 1) for n in range(5))
                    result = self.run_backend(f'''
begin_apply_transaction
stage_module 0 0 0 0 {bits}
APPLY_PENDING=0
''', profile=profile)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    target = module / old.RELATIVE
                    self.assertEqual(target.exists(), mask != 0)
                    if mask:
                        expected = PAYLOAD / ('config' + suffix) / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                        self.assertEqual(target.read_bytes(), expected.read_bytes())
                    self.assertEqual((module / 'backend/factory_dsp_profiles.sh').read_bytes(),
                                     (PAYLOAD / 'factory_dsp_profiles.sh').read_bytes())

    def test_hashes_are_bound_to_profile_and_exact_mask(self):
        for profile, (_, _, _, suffix, count) in PROFILES.items():
            for mask in range(8, count):
                asset = PAYLOAD / ('config' + suffix) / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                digest = hashlib.sha256(asset.read_bytes()).hexdigest()
                result = self.run_backend(f'expander_hash_mask {digest}\nprintf " "\nexpander_profile_hash {mask}', profile=profile)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.split(), [str(mask), digest])
                for foreign in set(PROFILES) - {profile}:
                    result = self.run_backend(f'expander_hash_mask {digest}', profile=foreign)
                    self.assertNotEqual(result.returncode, 0)

    def apply_mocked(self, args, *, profile='evo0708'):
        self.own_module()
        return self.run_backend('''
is_root() { return 0; }
has_magisk() { return 0; }
support_check() { return 0; }
validate_payload() { return 0; }
prepare_state() { return 0; }
backup_eq() { return 0; }
mute_for_gain_return() { return 0; }
stop_daemon() { return 0; }
begin_apply_transaction() { mkdir -p "$ROLLBACK"; printf '%s\\n' "$OWNER" > "$ROLLBACK/owner"; }
snapshot_apply_eq() { return 0; }
stage_module() { printf 'factory=%s,%s\\n' "$8" "$9"; }
enforce_eq() { return 0; }
start_daemon() { return 0; }
report() { return 0; }
''', profile=profile, dispatcher=True, arguments=args)

    def test_apply_defaults_off_preserves_legacy_calls_and_explicitly_changes_both(self):
        config = self.state / 'config'
        args = ['apply', '0', '0', 'off', '0', '0', '1', '0', '1', '0', 'recommended', '']
        result = self.apply_mocked(args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('factory=0,0', result.stdout)
        result = self.apply_mocked(args + ['1', '1'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        values = dict(line.split('=', 1) for line in config.read_text().splitlines())
        self.assertEqual([values[k] for k in ('ull_bass_bypass', 'media_gain_unity', 'expander_ll', 'expander_ull', 'expander_media')],
                         ['1', '1', '1', '0', '1'])
        result = self.apply_mocked(['apply', '0', '0', 'off'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('factory=1,1', result.stdout)
        result = self.apply_mocked(args + ['0', '0'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('factory=0,0', result.stdout)

    def test_dmg_takes_the_media_level_option_and_reports_it(self):
        config = self.state / 'config'
        args = ['apply', '0', '0', 'off', '0', '0', '1', '0', '0', '0', 'recommended', '']
        result = self.apply_mocked(args + ['0', '1'], profile='0708')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('factory=0,1', result.stdout)
        values = dict(line.split('=', 1) for line in config.read_text().splitlines())
        self.assertEqual((values['ull_bass_bypass'], values['media_gain_unity']), ('0', '1'))
        for profile, supported in (('0708', '1'), ('0303', '1'), ('evo0708', '1')):
            result = self.run_backend('if media_gain_unity_supported; then printf 1; else printf 0; fi', profile=profile)
            self.assertEqual((result.returncode, result.stdout), (0, supported), profile)
        for mounted, desired, expected in [(0, 16, 'pending 1'), (16, 16, 'configured 0'), (16, 0, 'pending 1'),
                                           (25, 25, 'configured 0')]:
            with self.subTest(mounted=mounted, desired=desired):
                result = self.run_backend(f'''
ACDB_HASH=$(expander_profile_hash {mounted})
enabled=1
MODULE_STATUS=enabled
requested_expander_ll={desired & 1}
requested_ull_bass_bypass={(desired >> 3) & 1}
requested_media_gain_unity={(desired >> 4) & 1}
REBOOT_REQUIRED=0
expander_status
printf '%s %s' "$MEDIA_GAIN_UNITY_STATUS" "$REBOOT_REQUIRED"
''', profile='0708')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected)
        # Firmware 0303 has the same Media stage and takes the option the same way.
        result = self.apply_mocked(args + ['0', '1'], profile='0303')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('factory=0,1', result.stdout)
        result = self.run_backend('''
ACDB_HASH=$(expander_profile_hash 16)
enabled=1
MODULE_STATUS=enabled
requested_media_gain_unity=1
REBOOT_REQUIRED=0
expander_status
printf '%s %s' "$MEDIA_GAIN_UNITY_STATUS" "$REBOOT_REQUIRED"
''', profile='0303')
        self.assertEqual((result.returncode, result.stdout), (0, 'configured 0'), result.stderr)

    def test_invalid_factory_selection_never_stages_or_changes_saved_state(self):
        config = self.state / 'config'
        original = 'expander_ll=1\null_bass_bypass=0\nmedia_gain_unity=0\n'
        config.write_text(original)
        args = ['apply', '0', '0', 'off', '0', '0', '1', '0', '0', '0', 'recommended', '']
        for profile, flags in [('0303', ['0', '2']), ('0303', ['1', '-1']), ('0708', ['0', '2']),
                               ('evo0708', ['2', '0']), ('evo0708', ['1', '-1']),
                               ('evo0708', ['1']), ('evo0708', ['0', '0', '1'])]:
            with self.subTest(profile=profile, flags=flags):
                result = self.apply_mocked(args + flags, profile=profile)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('factory=', result.stdout)
                self.assertEqual(config.read_text(), original)

    def test_saved_override_blocks_new_patches_but_all_off_removal_is_possible(self):
        delta = self.directory / 'delta'
        delta.mkdir()
        (delta / 'persisted').write_bytes(b'unknown')
        args = ['apply', '0', '0', 'off', '0', '0', '0', '0', '0', '0', 'recommended', '']
        for flags in (['1', '0'], ['0', '1']):
            result = self.apply_mocked(args + flags)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('factory=', result.stdout)
        result = self.apply_mocked(args + ['0', '0'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_status_distinguishes_loaded_pending_removal_and_unowned_files(self):
        self.own_module()
        for mounted, desired, enabled, module, expected in [
            (0, 0, 0, 'absent', 'original original 0'),
            (0, 24, 1, 'enabled', 'pending pending 1'),
            (24, 24, 1, 'enabled', 'configured configured 0'),
            (24, 0, 1, 'enabled', 'pending pending 1'),
            (24, 24, 0, 'disabled', 'pending pending 1'),
            (24, 24, 1, 'conflict', 'unknown unknown 0'),
        ]:
            with self.subTest(mounted=mounted, desired=desired, enabled=enabled):
                result = self.run_backend(f'''
ACDB_HASH=$(expander_profile_hash {mounted})
enabled={enabled}
MODULE_STATUS={module}
requested_ull_bass_bypass={(desired >> 3) & 1}
requested_media_gain_unity={(desired >> 4) & 1}
REBOOT_REQUIRED=0
expander_status
printf '%s %s %s' "$ULL_BASS_BYPASS_STATUS" "$MEDIA_GAIN_UNITY_STATUS" "$REBOOT_REQUIRED"
''')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected)

    def test_restore_defaults_off_and_transaction_rollback_preserves_both_choices(self):
        module = self.own_module()
        (module / 'previous').write_text('old module')
        config = self.state / 'config'
        original = 'enabled=0\nexpander_ll=1\null_bass_bypass=1\nmedia_gain_unity=1\n'
        config.write_text(original)
        result = self.run_backend('''
restore_apply_eq() { return 0; }
begin_apply_transaction
stage_module 0 0 0 0 0 0 0 0 0
write_config 0 0 aya 0
rollback_apply
APPLY_PENDING=0
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(config.read_text(), original)
        self.assertEqual((module / 'previous').read_text(), 'old module')
        result = self.run_backend('write_config 0 0 aya 0')
        self.assertEqual(result.returncode, 0, result.stderr)
        values = dict(line.split('=', 1) for line in config.read_text().splitlines())
        self.assertEqual(values['ull_bass_bypass'], '0')
        self.assertEqual(values['media_gain_unity'], '0')


if __name__ == '__main__':
    unittest.main()
