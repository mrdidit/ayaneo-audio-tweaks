"""Offline expander overlay/recovery checks; no ADB or Android commands run."""
from pathlib import Path
import hashlib
import json
import shlex
import shutil
import subprocess
import unittest

import test_payloads as existing

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
RELATIVE = 'system/vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb'


class ExpanderBackendTests(unittest.TestCase):
    setUp = existing.BackendRecoveryTests.setUp

    def run_backend(self, body, *, dispatcher=False, arguments=()):
        source = (PAYLOAD / 'dmgaudio.sh').read_text()
        prefix, command = source.split('command=${1:-inspect}', 1)
        replacements = {
            'BASE=/data/adb/dmg_audio_fix': 'BASE=' + shlex.quote(str(self.base)),
            'MODULE=/data/adb/modules/dmg_audio_fix': 'MODULE=' + shlex.quote(str(self.directory / 'module')),
            'ACDB_DELTA=/data/vendor/audio/acdbdata/delta': 'ACDB_DELTA=' + shlex.quote(str(self.directory / 'delta')),
            'STAGING=/data/adb/modules/.dmg_audio_fix.stage.$$': 'STAGING=' + shlex.quote(str(self.directory / 'staging')),
            'for parent in /data/adb/modules /data/adb/modules_update; do':
                'for parent in ' + shlex.quote(str(self.directory / 'modules')) + ' ' + shlex.quote(str(self.directory / 'modules_update')) + '; do',
        }
        for old, new in replacements.items():
            self.assertEqual(prefix.count(old), 1, old)
            prefix = prefix.replace(old, new)
        # Unexpected calls to Android or privilege tools fail the test immediately.
        fake_bin = self.directory / "fake-bin"
        fake_bin.mkdir(exist_ok=True)
        fake_chcon = fake_bin / "chcon"
        fake_chcon.write_text("#!/bin/sh\nexit 0\n")
        fake_chcon.chmod(0o755)
        guards = "PATH=" + shlex.quote(str(fake_bin)) + ":$PATH\n" + '''
cmd() { printf 'FORBIDDEN cmd\\n' >&2; exit 99; }
settings() { printf 'FORBIDDEN settings\\n' >&2; exit 99; }
getprop() { printf 'FORBIDDEN getprop\\n' >&2; exit 99; }
tinymix() { printf 'FORBIDDEN tinymix\\n' >&2; exit 99; }
chown() { return 0; }
chcon() { return 0; }
boot_id() { printf 'test-boot'; }
'''
        content = prefix + '\n' + guards + '\n' + body
        if dispatcher:
            content += '\nset -- ' + ' '.join(shlex.quote(x) for x in arguments)
            content += '\ncommand=${1:-inspect}' + command
        script = self.directory / 'isolated-expander.sh'
        script.write_text(content + '\n')
        return subprocess.run([self.shell, str(script)], cwd=self.directory,
                              capture_output=True, text=True, timeout=10)

    def own_module(self):
        module = self.directory / 'module'
        module.mkdir(exist_ok=True)
        (module / 'owner').write_text('dmg_audio_fix_v1\n')
        return module

    def test_status_distinguishes_staging_removal_unknown_and_unverified_file(self):
        self.own_module()
        cases = [
            ('$ACDB_ORIGINAL', 0, 0, 'absent', 'original', 0),
            ('$ACDB_ORIGINAL', 1, 1, 'enabled', 'pending', 1),
            ('$ACDB_EXPANDER_OFF', 1, 1, 'enabled', 'configured', 0),
            ('$ACDB_EXPANDER_OFF', 1, 0, 'enabled', 'pending', 1),
            ('$ACDB_EXPANDER_OFF', 0, 0, 'disabled', 'pending', 1),
            ('$ACDB_EXPANDER_OFF', 1, 1, 'disabled', 'pending', 1),
            ('unrecognized', 1, 1, 'enabled', 'unknown', 0),
            ('$ACDB_ORIGINAL', 1, 1, 'absent', 'unknown', 0),
        ]
        for mounted, enabled, requested, module_status, state, reboot in cases:
            with self.subTest(state=state, mounted=mounted, enabled=enabled, requested=requested, module=module_status):
                result = self.run_backend(f'''
ACDB_HASH="{mounted}"
enabled={enabled}
requested_expander={requested}
MODULE_STATUS={module_status}
REBOOT_REQUIRED=0
expander_status
printf '%s %s %s\\n' "$EXPANDER_STATUS" "$REBOOT_REQUIRED" "$EXPANDER_DELTA_STATUS"
''')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), f'{state} {reboot} clear')
                self.assertNotIn('verified', result.stdout)

    def test_patched_file_requires_owned_module_and_no_unknown_delta_for_configured(self):
        result = self.run_backend('''
ACDB_HASH=$ACDB_EXPANDER_OFF
enabled=1
requested_expander=1
MODULE_STATUS=conflict
REBOOT_REQUIRED=0
expander_status
printf '%s\\n' "$EXPANDER_STATUS"
''')
        self.assertEqual(result.stdout.strip(), 'unknown')
        self.own_module()
        delta = self.directory / 'delta'
        delta.mkdir()
        (delta / '.calibration').write_bytes(b'unknown override')
        result = self.run_backend('''
ACDB_HASH=$ACDB_EXPANDER_OFF
enabled=1
requested_expander=1
MODULE_STATUS=enabled
REBOOT_REQUIRED=0
expander_status
printf '%s %s\\n' "$EXPANDER_STATUS" "$EXPANDER_DELTA_STATUS"
''')
        self.assertEqual(result.stdout.strip(), 'unknown possible_override')

    def test_delta_guard_accepts_only_absent_or_empty_real_directory(self):
        delta = self.directory / 'delta'
        for mode, expected in [('absent', 0), ('empty', 0), ('entry', 1), ('file', 1), ('symlink', 1), ('unreadable', 1)]:
            with self.subTest(mode=mode):
                if delta.is_symlink() or delta.is_file():
                    delta.unlink()
                elif delta.exists():
                    shutil.rmtree(delta)
                if mode in ('empty', 'entry', 'unreadable'):
                    delta.mkdir()
                if mode == 'entry':
                    (delta / 'override').write_text('x')
                elif mode == 'file':
                    delta.write_text('x')
                elif mode == 'symlink':
                    delta.symlink_to(self.directory / 'nonexistent')
                mock = 'ls() { return 1; }\n' if mode == 'unreadable' else ''
                result = self.run_backend(mock + 'expander_delta_clear')
                self.assertEqual(result.returncode, expected, result.stderr)

    def apply_mocked(self, args):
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
stage_module() { printf 'stage=%s,%s,%s,%s,%s,%s,%s\\n' "$1" "$2" "$3" "$4" "$5" "$6" "$7"; }
enforce_eq() { return 0; }
start_daemon() { return 0; }
report() { return 0; }
''', dispatcher=True, arguments=args)

    def test_legacy_apply_preserves_expander_and_explicit_option_controls_it(self):
        cases = [
            (None, ['apply', '1', '1', 'off'], '0', '0'),
            ('expander=1\nquiet=0\nprecision=1\n', ['apply', '1', '1', 'off'], '1', '1'),
            ('expander=1\nquiet=0\n', ['apply', '1', '1', 'off', '1', '0'], '1', '1'),
            ('expander=1\n', ['apply', '1', '1', 'off', '1', '0', '0'], '0', '1'),
            ('expander=0\n', ['apply', '1', '1', 'off', '1', '0', '1'], '1', '1'),
        ]
        for original, args, expander, precision in cases:
            with self.subTest(args=args, original=original):
                config = self.state / 'config'
                config.unlink(missing_ok=True)
                if original is not None:
                    config.write_text(original)
                result = self.apply_mocked(args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f'stage=1,1,{precision},0,{expander}', result.stdout)
                values = dict(line.split('=', 1) for line in config.read_text().splitlines())
                self.assertEqual(values['expander'], expander)
                self.assertEqual(values['quiet'], '0')
                self.assertEqual(values['pending_boot_id'], 'test-boot')

    def test_enabling_with_delta_fails_before_staging_but_disabling_remains_possible(self):
        delta = self.directory / 'delta'
        delta.mkdir()
        (delta / 'override').write_text('x')
        config = self.state / 'config'
        original = 'expander=0\nquiet=0\n'
        config.write_text(original)
        result = self.apply_mocked(['apply', '1', '1', 'off', '1', '0', '1'])
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('stage=', result.stdout)
        self.assertIn('calibration overrides', result.stdout)
        self.assertEqual(config.read_text(), original)
        result = self.apply_mocked(['apply', '1', '1', 'off', '1', '0', '0'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('stage=1,1,1,0,0', result.stdout)

    def test_module_staging_places_only_selected_calibration_at_exact_canonical_path(self):
        asset = PAYLOAD / 'config/QRD_DVT_acdb_cal.expander_off.acdb'
        self.assertTrue(asset.is_file(), 'Fixed ACDB asset must be present before shipping')
        for selected in (0, 1):
            with self.subTest(selected=selected):
                module = self.directory / 'module'
                shutil.rmtree(module, ignore_errors=True)
                shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                result = self.run_backend('PAYLOAD=' + shlex.quote(str(PAYLOAD)) + f'''
begin_apply_transaction
stage_module 0 0 0 0 {selected}
write_config 0 0 off 1 0 0 {selected}
APPLY_PENDING=0
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                staged = module / RELATIVE
                self.assertEqual(staged.exists(), bool(selected))
                if selected:
                    self.assertEqual(staged.read_bytes(), asset.read_bytes())
                vendor_files = [x.relative_to(module).as_posix() for x in (module / 'system/vendor/etc').rglob('*') if x.is_file()]
                self.assertEqual(vendor_files, [RELATIVE] if selected else [])

    def test_acdb_module_conflicts_detect_both_magisk_path_spellings(self):
        for relative in [RELATIVE, RELATIVE.removeprefix('system/')]:
            with self.subTest(relative=relative):
                root = self.directory / 'modules'
                shutil.rmtree(root, ignore_errors=True)
                target = root / 'another-audio-module' / relative
                target.parent.mkdir(parents=True)
                target.write_bytes(b'other ACDB')
                result = self.run_backend('conflicts')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('another-audio-module', result.stdout)

    def test_config_restore_defaults_disable_expander_and_rollback_keeps_exact_prior_state(self):
        module = self.own_module()
        (module / 'old').write_bytes(b'old calibration')
        original = b'enabled=1\nquiet=0\nexpander=1\nliteral=$(do-not-run)\n'
        (self.state / 'config').write_bytes(original)
        result = self.run_backend('''
start_daemon() { return 0; }
begin_apply_transaction
mv "$MODULE" "$ROLLBACK/module"
mkdir "$MODULE"
printf '%s\\n' "$OWNER" > "$MODULE/owner"
printf new > "$MODULE/candidate"
write_config 0 0 aya 0
[ "$(cfg expander)" = 0 ] || exit 98
rollback_apply
APPLY_PENDING=0
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.state / 'config').read_bytes(), original)
        self.assertEqual((module / 'old').read_bytes(), b'old calibration')
        self.assertFalse((module / 'candidate').exists())

    def test_support_check_accepts_only_known_acdb_and_requires_ownership_for_patch(self):
        cases = [('$ACDB_ORIGINAL', False, 0), ('unknown-calibration', True, 1)]
        for mask in range(1, 8):
            cases.extend([(f'$(expander_profile_hash {mask})', False, 1),
                          (f'$(expander_profile_hash {mask})', True, 0)])
        for acdb, owned, expected in cases:
            with self.subTest(acdb=acdb, owned=owned):
                shutil.rmtree(self.directory / 'module', ignore_errors=True)
                if owned:
                    self.own_module()
                body = "TEST_ACDB=\"" + acdb + "\"\n" + r'''
getprop() {
    case "$1" in
        ro.product.model) printf 'Pocket DMG';;
        ro.product.device.type) printf AR02;;
        ro.build.display.id) printf 01.00_20250708_private_user;;
        *) return 99;;
    esac
}
gamewindow_compatible() { return 0; }
conflicts() { return 0; }
file_sha256() {
    case "$1" in
        "$VENDOR_ACDB") printf '%s' "$TEST_ACDB";;
        "$VENDOR_VOLUME") printf '%s' "$VOLUME_ORIGINAL";;
        "$VENDOR_MIXER") printf '%s' "$MIXER_ORIGINAL";;
        "$VENDOR_PRIMARY") printf '%s' "$PRIMARY_ORIGINAL";;
        /vendor/etc/default_volume_tables.xml) printf '%s' "$TABLE_ORIGINAL";;
        *) return 99;;
    esac
}
support_check
'''
                result = self.run_backend(body)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_backend_never_embeds_live_session_helper_or_dsp_set(self):
        source = (PAYLOAD / 'dmgaudio.sh').read_text()
        self.assertNotIn('agm_session_set_params', source)
        self.assertNotIn('agm_expander_apply', source)
        self.assertNotIn('/proc/1229', source)
        self.assertIn('live DSP state is not verified', source)

    @staticmethod
    def bits(mask):
        return tuple((mask >> bit) & 1 for bit in range(3))

    def test_all_eight_hash_profiles_match_frozen_manifest_and_assets(self):
        manifest = json.loads((PAYLOAD / 'config/expander-variants.json').read_text())
        self.assertEqual(manifest['mask_bits'], {'ll': 1, 'ull': 2, 'media': 4})
        for mask in range(8):
            with self.subTest(mask=mask):
                result = self.run_backend(f'''
profile_hash=$(expander_profile_hash {mask})
printf '%s %s %s\\n' "$profile_hash" "$(expander_hash_mask "$profile_hash")" "$(expander_mask {' '.join(map(str, self.bits(mask)))})"
''')
                self.assertEqual(result.returncode, 0, result.stderr)
                expected = manifest['variants'][str(mask)]['sha256']
                self.assertEqual(result.stdout.strip(), f'{expected} {mask} {mask}')
                if mask:
                    asset = PAYLOAD / 'config' / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                    self.assertEqual(hashlib.sha256(asset.read_bytes()).hexdigest(), expected)
        self.assertEqual(manifest['variants']['1']['sha256'], manifest['legacy_narrow_sha256'])

    def test_all_mounted_requested_combinations_are_conservative_until_combined_hash_matches(self):
        self.own_module()
        for mounted in range(8):
            for requested in range(8):
                with self.subTest(mounted=mounted, requested=requested):
                    ll, ull, media = self.bits(requested)
                    result = self.run_backend(f'''
ACDB_HASH=$(expander_profile_hash {mounted})
enabled=1; MODULE_STATUS=enabled; REBOOT_REQUIRED=0
requested_expander_ll={ll}; requested_expander_ull={ull}; requested_expander_media={media}
expander_status
printf '%s %s %s %s %s %s %s\\n' "$EXPANDER_LL_STATUS" "$EXPANDER_ULL_STATUS" "$EXPANDER_MEDIA_STATUS" "$EXPANDER_STATUS" "$REBOOT_REQUIRED" "$EXPANDER_MOUNTED_MASK" "$EXPANDER_DESIRED_MASK"
''')
                    expected = []
                    for bit in (1, 2, 4):
                        if mounted != requested and ((mounted | requested) & bit):
                            expected.append('pending')
                        else:
                            expected.append('configured' if mounted & bit else 'original')
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip(), ' '.join(expected + [expected[0], str(int(mounted != requested)), str(mounted), str(requested)]))
                    self.assertNotIn('verified', result.stdout)

    def test_every_explicit_group_combination_persists_without_touching_other_options(self):
        for mask in range(8):
            with self.subTest(mask=mask):
                bits = self.bits(mask)
                args = ['apply', '1', '0', 'off', '1', '0', *map(str, bits)]
                result = self.apply_mocked(args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('stage=1,0,1,0,' + ','.join(map(str, bits)), result.stdout)
                config = dict(line.split('=', 1) for line in (self.state / 'config').read_text().splitlines())
                self.assertEqual([config['expander_' + k] for k in ('ll', 'ull', 'media')], list(map(str, bits)))
                self.assertEqual(config['expander'], str(bits[0]))
                self.assertEqual([config[k] for k in ('volume', 'gate', 'eq', 'precision', 'quiet', 'enabled')], ['1', '0', 'off', '1', '0', '1'])

    def test_matching_group_profiles_with_unknown_delta_cannot_claim_configured(self):
        self.own_module()
        delta = self.directory / 'delta'
        delta.mkdir()
        (delta / 'override').write_bytes(b'unknown calibration')
        for mask in range(1, 8):
            with self.subTest(mask=mask):
                ll, ull, media = self.bits(mask)
                result = self.run_backend(f'''
ACDB_HASH=$(expander_profile_hash {mask})
enabled=1; MODULE_STATUS=enabled; REBOOT_REQUIRED=0
requested_expander_ll={ll}; requested_expander_ull={ull}; requested_expander_media={media}
expander_status
printf '%s %s %s %s\\n' "$EXPANDER_LL_STATUS" "$EXPANDER_ULL_STATUS" "$EXPANDER_MEDIA_STATUS" "$EXPANDER_DELTA_STATUS"
''')
                self.assertEqual(result.returncode, 0, result.stderr)
                expected = ['unknown' if value else 'original' for value in (ll, ull, media)]
                self.assertEqual(result.stdout.strip(), ' '.join(expected + ['possible_override']))

    def test_legacy_migration_and_missing_arguments_preserve_independent_choices(self):
        cases = [
            ('expander=1\n', ['apply', '1', '1', 'off'], (1, 0, 0)),
            ('expander=1\nexpander_ll=0\nexpander_ull=1\nexpander_media=1\n', ['apply', '1', '1', 'off'], (0, 1, 1)),
            ('expander_ll=1\nexpander_ull=1\nexpander_media=1\n', ['apply', '1', '1', 'off', '1', '0', '0'], (0, 1, 1)),
            ('expander_ll=0\nexpander_ull=1\nexpander_media=1\n', ['apply', '1', '1', 'off', '1', '0', '1'], (1, 1, 1)),
        ]
        for before, args, expected in cases:
            with self.subTest(before=before, args=args):
                (self.state / 'config').write_text(before)
                result = self.apply_mocked(args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                saved = dict(line.split('=', 1) for line in (self.state / 'config').read_text().splitlines())
                self.assertEqual([saved['expander_' + k] for k in ('ll', 'ull', 'media')], list(map(str, expected)))
                self.assertEqual(saved['expander'], str(expected[0]))

    def test_partial_new_argument_pair_and_invalid_groups_fail_without_staging(self):
        cases = [
            ['apply', '1', '1', 'off', '1', '0', '1', '1'],
            ['apply', '1', '1', 'off', '1', '0', '1', '2', '0'],
            ['apply', '1', '1', 'off', '1', '0', '1', '0', '$(touch forbidden)'],
        ]
        original = 'expander_ll=1\nexpander_ull=0\nexpander_media=1\n'
        for args in cases:
            with self.subTest(args=args):
                (self.state / 'config').write_text(original)
                result = self.apply_mocked(args)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('stage=', result.stdout)
                self.assertEqual((self.state / 'config').read_text(), original)
                self.assertFalse((self.directory / 'forbidden').exists())

    def test_each_group_requires_clear_delta_and_full_disable_remains_available(self):
        delta = self.directory / 'delta'
        delta.mkdir()
        (delta / 'unknown').write_bytes(b'override')
        for mask in range(1, 8):
            with self.subTest(mask=mask):
                result = self.apply_mocked(['apply', '1', '1', 'off', '1', '0', *map(str, self.bits(mask))])
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('stage=', result.stdout)
                self.assertIn('calibration overrides', result.stdout)
        result = self.apply_mocked(['apply', '1', '1', 'off', '1', '0', '0', '0', '0'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_all_eight_staged_overlays_are_exact_and_subset_replacement_removes_old_selection(self):
        for mask in (7, 3, 1, 0, 2, 4, 5, 6):
            with self.subTest(mask=mask):
                ll, ull, media = self.bits(mask)
                result = self.run_backend('PAYLOAD=' + shlex.quote(str(PAYLOAD)) + f'''
begin_apply_transaction
stage_module 0 0 0 0 {ll} {ull} {media}
write_config 0 0 off 1 0 0 {ll} {ull} {media}
APPLY_PENDING=0
rm -rf "$ROLLBACK"
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                staged = self.directory / 'module' / RELATIVE
                self.assertEqual(staged.exists(), bool(mask))
                if mask:
                    self.assertEqual(staged.read_bytes(), (PAYLOAD / f'config/QRD_DVT_acdb_cal.expander_{mask}.acdb').read_bytes())

    def test_restore_resets_all_groups_and_waits_for_overlay_removal(self):
        self.own_module()
        (self.state / 'config').write_text('enabled=1\nquiet=0\nexpander_ll=1\nexpander_ull=1\nexpander_media=1\n')
        result = self.run_backend('''
is_root() { return 0; }
prepare_state() { return 0; }
stop_daemon() { return 0; }
restore_eq() { return 0; }
report() { return 0; }
''', dispatcher=True, arguments=['restore'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.directory / 'module/disable').exists())
        saved = dict(line.split('=', 1) for line in (self.state / 'config').read_text().splitlines())
        self.assertEqual([saved[k] for k in ('enabled', 'expander', 'expander_ll', 'expander_ull', 'expander_media')], ['0'] * 5)
        for mounted in range(1, 8):
            ll, ull, media = self.bits(mounted)
            result = self.run_backend(f'''
ACDB_HASH=$(expander_profile_hash {mounted})
enabled=0; MODULE_STATUS=disabled; REBOOT_REQUIRED=0
requested_expander_ll=0; requested_expander_ull=0; requested_expander_media=0
expander_status
printf '%s %s %s %s\\n' "$EXPANDER_LL_STATUS" "$EXPANDER_ULL_STATUS" "$EXPANDER_MEDIA_STATUS" "$REBOOT_REQUIRED"
''')
            self.assertEqual(result.stdout.strip(), ' '.join(['pending' if x else 'original' for x in (ll, ull, media)] + ['1']))

    def test_failure_after_staging_rolls_back_exact_prior_group_config_and_module(self):
        for prior in range(8):
            with self.subTest(prior=prior):
                module = self.directory / 'module'
                shutil.rmtree(module, ignore_errors=True)
                self.own_module()
                prior_payload = b'original module marker\0' + bytes([prior])
                (module / 'saved').write_bytes(prior_payload)
                ll, ull, media = self.bits(prior)
                config = f'enabled=1\nquiet=0\nvolume=1\ngate=1\neq=off\nprecision=1\nexpander_ll={ll}\nexpander_ull={ull}\nexpander_media={media}\nliteral=$(never-run)\n'.encode()
                (self.state / 'config').write_bytes(config)
                target = self.bits((prior + 1) % 8)
                result = self.run_backend('PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '''
is_root() { return 0; }
has_magisk() { return 0; }
support_check() { return 0; }
validate_payload() { return 0; }
prepare_state() { return 0; }
backup_eq() { return 0; }
stop_daemon() { return 0; }
snapshot_apply_eq() { return 0; }
restore_apply_eq() { return 0; }
enforce_eq() { return 1; }
start_daemon() { printf 'previous_worker_restarted\\n'; }
''', dispatcher=True, arguments=['apply', '1', '1', 'off', '1', '0', *map(str, target)])
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual((self.state / 'config').read_bytes(), config)
                self.assertEqual((module / 'saved').read_bytes(), prior_payload)
                self.assertEqual(sorted(x.name for x in module.iterdir()), ['owner', 'saved'])
                self.assertIn('previous_worker_restarted', result.stdout)
                self.assertFalse((self.base / 'apply-rollback').exists())

    def test_payload_validation_checks_every_group_variant(self):
        result = self.run_backend('PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\nvalidate_payload')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = self.run_backend('PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '''
file_sha256() {
    case "$1" in *expander_7.acdb) printf corrupted;; *) sha256sum "$1" 2>/dev/null | awk '{print $1}';; esac
}
validate_payload
''')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Speaker calibration payload validation failed', result.stdout)


if __name__ == '__main__':
    unittest.main()
