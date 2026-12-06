"""Custom speaker curves: canonical XML, profile ownership, pending boots and rollback."""
from pathlib import Path
import hashlib
import shlex
import shutil
import unittest
import xml.etree.ElementTree as ET

import test_firmware_backend as firmware
import test_evo_backend as evo
import test_payloads as policy

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
VOLUME_RELATIVE = 'system/vendor/etc/audio_policy_volumes.xml'
CURVE_A = ','.join(map(str, range(-56, 1, 4)))
CURVE_B = ','.join(map(str, range(-66, -9, 4)))
CURVE_C = '-96,-87.12,-80,-71.01,-60,-50,-40,-30,-20,-15,-10,-8,-6,-4,-2.25'
PROFILES = ('0708', '0303', 'evo0708')
APPLY_MOCKS = '''
is_root() { return 0; }
has_magisk() { return 0; }
prepare_state() { return 0; }
backup_eq() { return 0; }
mute_for_gain_return() { return 0; }
stop_daemon() { return 0; }
snapshot_apply_eq() { return 0; }
restore_apply_eq() { return 0; }
enforce_eq() { return 0; }
record_eq_check() { return 0; }
start_daemon() { return 0; }
'''


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(curve):
    values = [float(v) for v in curve.split(',')]
    original = (PAYLOAD / 'config/audio_policy_volumes.original.xml').read_text()
    old = '    <volume stream="AUDIO_STREAM_MUSIC" deviceCategory="DEVICE_CATEGORY_SPEAKER"\n                                        ref="DEFAULT_DEVICE_CATEGORY_SPEAKER_VOLUME_CURVE"/>'
    lines = ['    <volume stream="AUDIO_STREAM_MUSIC" deviceCategory="DEVICE_CATEGORY_SPEAKER">',
             '        <point>1,-9600</point>']
    lines += [f'        <point>{100 * i // 15},{round(v * 100)}</point>' for i, v in enumerate(values, 1)]
    lines += ['    </volume>']
    assert original.count(old) == 1
    return original.replace(old, '\n'.join(lines)).encode()


def normalized(curve):
    return ','.join(f'{float(v):.2f}' for v in curve.split(','))


class CustomVolumeBackendTests(unittest.TestCase):
    setUp = firmware.FirmwareBackendTests.setUp
    run_backend = firmware.FirmwareBackendTests.run_backend
    own_module = firmware.FirmwareBackendTests.own_module
    report_mocks = firmware.FirmwareBackendTests.report_mocks

    def select(self, profile):
        if profile == 'evo0708':
            return evo.EvoBackendTests.select(self)
        return firmware.FirmwareBackendTests.select(self, profile)

    def support_mocks(self, profile, mounted=None):
        override = {} if mounted is None else {'volume': sha(mounted)}
        if profile == 'evo0708':
            return evo.EvoBackendTests.support_mocks(self, overrides=override)
        return firmware.FirmwareBackendTests.support_mocks(self, profile, overrides=override)

    def apply(self, profile, curve, *, mode='custom', volume='1', mounted=None, extra=''):
        body = self.support_mocks(profile, mounted) + self.report_mocks() + APPLY_MOCKS + extra
        return self.run_backend(body, dispatcher=True,
            arguments=['apply', volume, '0', 'off', '0', '0', '0', '0', '0', '0', mode, curve])

    def fields(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)

    def reset(self):
        shutil.rmtree(self.directory / 'module', ignore_errors=True)
        shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
        (self.state / 'config').unlink(missing_ok=True)

    def test_accepts_exact_15_strict_levels_and_rejects_bad_inputs_without_state_change(self):
        for good in (CURVE_A, CURVE_B, CURVE_C):
            result = self.run_backend('normalize_volume_curve ' + shlex.quote(good))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), normalized(good))
        bad = ['', ','.join(CURVE_A.split(',')[:-1]), CURVE_A + ',0',
               CURVE_A.replace('-52', '-56'), CURVE_A.replace('-52', '-57'),
               CURVE_A.replace('-56', '-96.01'), CURVE_A[:-1] + '0.01',
               CURVE_A.replace('-56', '-56.001'), CURVE_A.replace('-56', 'nan'),
               CURVE_A.replace('-56', '-5.6e1'), CURVE_A.replace('-56', '-56 '),
               CURVE_A.replace('-56', '+0'), CURVE_A.replace('-56', '-.5'),
               CURVE_A + '\n', CURVE_A.replace('-56', '$(touch injected)'),
               CURVE_A.replace('-56', '`touch injected`'), CURVE_A.replace('-56', '-56;touch injected')]
        for curve in bad:
            with self.subTest(curve=curve):
                result = self.apply('0708', curve)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.state / 'config').exists())
                self.assertFalse((self.directory / 'module').exists())
                self.assertFalse((self.directory / 'injected').exists())

    def test_canonical_xml_changes_only_music_speaker_and_real_step_values_match(self):
        original = ET.parse(PAYLOAD / 'config/audio_policy_volumes.original.xml').getroot()
        key = ".//volume[@stream='AUDIO_STREAM_MUSIC'][@deviceCategory='DEVICE_CATEGORY_SPEAKER']"
        for profile in PROFILES:
            for curve in (CURVE_A, CURVE_B, CURVE_C):
                result = self.run_backend(self.select(profile) + '\nrender_custom_volume ' + shlex.quote(curve))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.encode(), canonical(curve))
                root = ET.fromstring(result.stdout); node = root.find(key)
                points = policy.points(node)
                for i, expected in enumerate(map(float, curve.split(',')), 1):
                    self.assertAlmostEqual(policy.curve_db(points, i), expected, places=7)
                self.assertEqual(points[0], (1, -9600))
                self.assertIsNone(policy.curve_db(points, 0))
                node.attrib.clear(); node.attrib.update(original.find(key).attrib)
                for child in list(node): node.remove(child)
                node.text = original.find(key).text
                # ElementTree preserves indentation as tail/text; normalize only whitespace.
                for tree in (root, original):
                    for element in tree.iter():
                        element.text = element.text.strip() if element.text else ''
                        element.tail = element.tail.strip() if element.tail else ''
                self.assertEqual(ET.tostring(root), ET.tostring(original))

    def test_known_template_required_and_untrusted_xml_is_never_used_as_a_base(self):
        other = self.directory / 'bad-payload'; (other / 'config').mkdir(parents=True)
        (other / 'config/audio_policy_volumes.original.xml').write_bytes(canonical(CURVE_A))
        result = self.run_backend('PAYLOAD=' + shlex.quote(str(other)) + '\nrender_custom_volume ' + shlex.quote(CURVE_B))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')
        (other / 'config/audio_policy_volumes.original.xml').unlink()
        (other / 'config/audio_policy_volumes.original.xml').symlink_to(PAYLOAD / 'config/audio_policy_volumes.original.xml')
        result = self.run_backend('PAYLOAD=' + shlex.quote(str(other)) + '\nrender_custom_volume ' + shlex.quote(CURVE_B))
        self.assertNotEqual(result.returncode, 0)

    def test_custom_apply_available_on_all_profiles_and_keeps_0303_capability(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                self.reset()
                fields = self.fields(self.apply(profile, CURVE_C))
                self.assertEqual(fields['volume_mode'], 'custom')
                self.assertEqual(fields['volume_custom_curve'], normalized(CURVE_C))
                self.assertEqual(fields['volume_requested'], '1')
                self.assertEqual(fields['volume_builtin'], '1' if profile == '0303' else '0')
                self.assertEqual(fields['volume_state'], 'pending')
                module = self.directory / 'module'
                self.assertEqual((module / VOLUME_RELATIVE).read_bytes(), canonical(CURVE_C))
                self.assertEqual((module / 'backend/audio_policy_volumes.original.xml').read_bytes(),
                                 (PAYLOAD / 'config/audio_policy_volumes.original.xml').read_bytes())
                state = (self.state / 'config').read_text()
                self.assertIn('volume=1\n', state)
                self.assertIn('volume_mode=custom\n', state)

    def test_disabled_curve_and_recommended_mode_keep_custom_values_saved(self):
        for profile in PROFILES:
            for mode, volume in (('custom', '0'), ('recommended', '0'), ('recommended', '1')):
                self.reset()
                fields = self.fields(self.apply(profile, CURVE_B, mode=mode, volume=volume))
                self.assertEqual(fields['volume_custom_curve'], normalized(CURVE_B))
                self.assertEqual(fields['volume_mode'], mode)
                overlay = self.directory / 'module' / VOLUME_RELATIVE
                if mode == 'recommended' and volume == '1' and profile != '0303':
                    cfg = 'evo0708/' if profile == 'evo0708' else ''
                    self.assertEqual(overlay.read_bytes(), (PAYLOAD / ('config/' + cfg + 'audio_policy_volumes.fixed.xml')).read_bytes())
                else:
                    self.assertFalse(overlay.exists())
                self.assertFalse((self.directory / 'module/volume-custom').exists())

    def test_custom_A_B_C_updates_preserve_only_actual_mounted_A_until_reboot(self):
        for profile in PROFILES:
            self.reset()
            self.fields(self.apply(profile, CURVE_A))
            for curve in (CURVE_B, CURVE_C):
                fields = self.fields(self.apply(profile, curve, mounted=canonical(CURVE_A)))
                self.assertEqual(fields['supported'], '1')
                self.assertEqual(fields['volume_state'], 'pending')
                module = self.directory / 'module'
                self.assertIn('curve=' + normalized(CURVE_A), (module / 'volume-mounted').read_text())
                self.assertIn('boot=test-boot', (module / 'volume-mounted').read_text())
                self.assertIn('curve=' + normalized(curve), (module / 'volume-custom').read_text())
                self.assertEqual((module / VOLUME_RELATIVE).read_bytes(), canonical(curve))
            # B was never loaded; it must not be accepted as a mounted policy.
            result = self.run_backend(self.support_mocks(profile, canonical(CURVE_B)) + '\nsupport_check\n')
            self.assertNotEqual(result.returncode, 0)
            result = self.run_backend(self.support_mocks(profile, canonical(CURVE_A)) + '\nboot_id() { printf next-boot; }\nsupport_check\n')
            self.assertNotEqual(result.returncode, 0)
            result = self.run_backend(self.support_mocks(profile, canonical(CURVE_C)) + self.report_mocks() + '\nboot_id() { printf next-boot; }\nreport\n')
            fields = self.fields(result)
            self.assertEqual(fields['supported'], '1')
            self.assertEqual(fields['volume_state'], 'custom_configured')
            self.assertEqual(fields['reboot_required'], '0')

    def test_return_to_stock_or_recommended_retains_mounted_custom_until_reboot(self):
        for profile in PROFILES:
            for volume in ('0', '1'):
                self.reset()
                self.fields(self.apply(profile, CURVE_A))
                fields = self.fields(self.apply(profile, CURVE_A, mode='recommended', volume=volume, mounted=canonical(CURVE_A)))
                self.assertEqual(fields['supported'], '1')
                self.assertEqual(fields['volume_state'], 'pending')
                self.assertFalse((self.directory / 'module/volume-custom').exists())
                result = self.run_backend(self.support_mocks(profile, canonical(CURVE_A)) + '\nboot_id() { printf new-boot; }\nsupport_check\n')
                self.assertNotEqual(result.returncode, 0)
                cfg = 'evo0708/' if profile == 'evo0708' else ''
                mounted = (PAYLOAD / ('config/' + cfg + 'audio_policy_volumes.fixed.xml')).read_bytes() if volume == '1' and profile != '0303' else None
                result = self.run_backend(self.support_mocks(profile, mounted) + '\nboot_id() { printf new-boot; }\nsupport_check\n')
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_descriptor_xml_ownership_and_cross_profile_tampering_are_rejected(self):
        self.fields(self.apply('0708', CURVE_A))
        module = self.directory / 'module'; descriptor = module / 'volume-custom'; overlay = module / VOLUME_RELATIVE
        original_descriptor = descriptor.read_bytes(); original_overlay = overlay.read_bytes()
        alterations = [original_descriptor.replace(b'profile=0708', b'profile=evo0708'),
                       original_descriptor.replace(b'baseline=', b'baseline=bad'),
                       original_descriptor.replace(b'table=', b'table=bad'),
                       original_descriptor.replace(b'boot=any', b'boot=test-boot'),
                       original_descriptor.replace(normalized(CURVE_A).encode(), normalized(CURVE_B).encode()),
                       original_descriptor + b'literal=$(touch injected)\n']
        for changed in alterations:
            descriptor.write_bytes(changed)
            result = self.run_backend(self.support_mocks('0708', original_overlay) + '\nsupport_check\n')
            self.assertNotEqual(result.returncode, 0)
        descriptor.write_bytes(original_descriptor)
        for content in (original_overlay.replace(b'AUDIO_STREAM_ALARM', b'AUDIO_STREAM_RING', 1), canonical(CURVE_B)):
            overlay.write_bytes(content)
            result = self.run_backend(self.support_mocks('0708', content) + '\nsupport_check\n')
            self.assertNotEqual(result.returncode, 0)
        overlay.write_bytes(original_overlay)
        for profile in ('0303', 'evo0708'):
            result = self.run_backend(self.support_mocks(profile, original_overlay) + '\nsupport_check\n')
            self.assertNotEqual(result.returncode, 0)
        (module / 'owner').write_text('unknown\n')
        result = self.run_backend(self.support_mocks('0708', original_overlay) + '\nsupport_check\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.directory / 'injected').exists())

    def test_boot_worker_validates_custom_curve_using_its_own_known_template(self):
        self.fields(self.apply('evo0708', CURVE_C))
        module = self.directory / 'module'
        body = self.support_mocks('evo0708', canonical(CURVE_C))
        body += '\nPAYLOAD=' + shlex.quote(str(module / 'backend')) + '\nsupport_check\n'
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        (module / 'backend/audio_policy_volumes.original.xml').write_bytes(canonical(CURVE_A))
        result = self.run_backend(body)
        self.assertNotEqual(result.returncode, 0)

    def test_probe_verifies_all_16_selected_custom_levels_not_builtin_or_other_curve(self):
        for profile in PROFILES:
            self.reset(); self.fields(self.apply(profile, CURVE_C))
            expected = [-758] + [float(v) for v in CURVE_C.split(',')]
            probes = [evo.curve_probe(expected), evo.curve_probe(expected[:5] + [-99] + expected[6:]),
                      evo.curve_probe(expected[:-1]), evo.curve_probe(expected) + 'curve_1=-96\n',
                      evo.curve_probe([-758] + list(range(-56, 1, 4))),
                      evo.curve_probe(expected).replace('curve_15=-2.25', 'curve_15=-2.25junk'),
                      evo.curve_probe(expected).replace('curve_15=-2.25', 'curve_15=-2.25=extra'),
                      evo.curve_probe(expected).replace('probe_ok=1', 'probe_ok=0'),
                      evo.curve_probe(expected).replace('probe_ok=1\n', '')]
            for index, probe in enumerate(probes):
                body = self.support_mocks(profile, canonical(CURVE_C)) + self.report_mocks()
                body += '\nboot_id() { printf new-boot; }\napp_process() { printf %s ' + shlex.quote(probe) + '; }\nDO_PROBE=1\nreport\n'
                fields = self.fields(self.run_backend(body))
                self.assertEqual(fields['volume_state'], 'custom_verified' if index == 0 else 'custom_configured')
                self.assertEqual(fields['volume_builtin'], '1' if profile == '0303' else '0')
                self.assertEqual(fields['volume_expected_curve'], '-758 ' + normalized(CURVE_C).replace(',', ' '))

    def test_failed_apply_restores_exact_prior_custom_config_and_entire_module(self):
        for profile in PROFILES:
            self.reset(); self.fields(self.apply(profile, CURVE_A))
            module = self.directory / 'module'
            prior_config = (self.state / 'config').read_bytes()
            prior_files = {p.relative_to(module): p.read_bytes() for p in module.rglob('*') if p.is_file()}
            result = self.apply(profile, CURVE_B, mounted=canonical(CURVE_A), extra='\nenforce_eq() { return 1; }\n')
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((self.state / 'config').read_bytes(), prior_config)
            self.assertEqual({p.relative_to(module): p.read_bytes() for p in module.rglob('*') if p.is_file()}, prior_files)
            self.assertFalse((self.base / 'apply-rollback').exists())

    def test_legacy_apply_remains_compatible_and_mode_or_curve_errors_do_not_apply(self):
        body = self.support_mocks('0303') + self.report_mocks() + APPLY_MOCKS
        result = self.run_backend(body, dispatcher=True,
            arguments=['apply', '1', '0', 'off', '0', '0', '0', '0', '0', '0'])
        fields = self.fields(result)
        self.assertEqual(fields['volume_mode'], 'recommended')
        self.assertEqual(fields['volume_custom_curve'], '')
        self.assertEqual(fields['volume_requested'], '0')
        self.reset()
        for mode, curve in (('unknown', CURVE_A), ('custom', ''), ('recommended', 'bad')):
            result = self.apply('0708', curve, mode=mode)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((self.directory / 'module').exists())


if __name__ == '__main__':
    unittest.main()
