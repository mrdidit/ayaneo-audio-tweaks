"""Exercise the actual Java-to-root boundary for experimental EQ slider values."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app/src/main/java/dev/dmgaudio/fix/RootClient.java'
# The SDK the build script uses (.build/sdk, or DMG_ANDROID_SDK), then the old fixed location.
SDK = next((path for path in [
    Path(os.environ.get('DMG_ANDROID_SDK', str(Path(__file__).resolve().parents[1] / '.build/sdk')))
    / 'platforms/android-35/android.jar',
    Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'),
] if path.is_file()), Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'))


class SystemEqClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java') or not SDK.is_file():
            raise unittest.SkipTest('JDK and Android API 35 SDK required')
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        directory = Path(cls.temp.name)
        harness = directory / 'SystemEqHarness.java'
        harness.write_text('''
package dev.dmgaudio.fix;
public final class SystemEqHarness {
    public static void main(String[] args) {
        int[] values = null;
        if (!"null".equals(args[1])) {
            values = new int[args.length - 1];
            for (int i = 1; i < args.length; i++) values[i - 1] = Integer.parseInt(args[i]);
        }
        try {
            System.out.print(RootClient.systemEqArguments("1".equals(args[0]), values));
        } catch (IllegalArgumentException expected) {
            System.err.print(expected.getMessage());
            System.exit(2);
        }
    }
}
''')
        v2_harness = directory / 'SystemEqV2Harness.java'
        v2_harness.write_text('''
package dev.dmgaudio.fix;
public final class SystemEqV2Harness {
    public static void main(String[] args) {
        int[] values = null;
        if (!"null".equals(args[3])) {
            values = new int[args.length - 3];
            for (int i = 3; i < args.length; i++) values[i - 3] = Integer.parseInt(args[i]);
        }
        try {
            System.out.print(RootClient.systemEqArgumentsV2("1".equals(args[0]),
                "null".equals(args[1]) ? null : args[1], Integer.parseInt(args[2]), values));
        } catch (IllegalArgumentException expected) {
            System.err.print(expected.getMessage());
            System.exit(2);
        }
    }
}
''')
        v3_harness = directory / 'SystemEqV3Harness.java'
        v3_harness.write_text('''
package dev.dmgaudio.fix;
public final class SystemEqV3Harness {
    // enabled, then a ';'-separated path list. Each path is "mode,preamp,g1,..."; "null"
    // stands for a missing array, a missing mode or missing gains at that position.
    public static void main(String[] args) {
        String[] modes = null; int[] preamps = null; int[][] gains = null;
        if (!"null".equals(args[1])) {
            String[] paths = args[1].split(";", -1);
            modes = new String[paths.length]; preamps = new int[paths.length]; gains = new int[paths.length][];
            for (int p = 0; p < paths.length; p++) {
                String[] parts = paths[p].split(",", -1);
                modes[p] = "null".equals(parts[0]) ? null : parts[0];
                preamps[p] = Integer.parseInt(parts[1]);
                if (parts.length == 3 && "null".equals(parts[2])) continue;
                gains[p] = new int[parts.length - 2];
                for (int i = 2; i < parts.length; i++) gains[p][i - 2] = Integer.parseInt(parts[i]);
            }
        }
        if ("nomodes".equals(args[2])) modes = null;
        if ("nopreamps".equals(args[2])) preamps = null;
        if ("nogains".equals(args[2])) gains = null;
        try {
            System.out.print(RootClient.systemEqArgumentsV3("1".equals(args[0]), modes, preamps, gains));
        } catch (IllegalArgumentException expected) {
            System.err.print(expected.getMessage());
            System.exit(2);
        }
    }
}
''')
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-cp', str(SDK), '-d', str(directory),
                        str(SOURCE), str(harness), str(v2_harness), str(v3_harness)],
                       check=True, capture_output=True, timeout=30)
        cls.classpath = os.pathsep.join([str(directory), str(SDK)])

    def invoke(self, enabled, values):
        return subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.SystemEqHarness',
                               str(enabled), *(str(v) for v in values)],
                              capture_output=True, text=True, timeout=10)

    def test_preserves_band_order_and_extremes(self):
        result = self.invoke(1, [6, -6, 0, 4, -2])
        self.assertEqual((result.returncode, result.stdout), (0, 'set 1 6 -6 0 4 -2'))

    def test_off_retains_gains_for_next_comparison(self):
        result = self.invoke(0, [6, 3, 0, -1, -3])
        self.assertEqual((result.returncode, result.stdout), (0, 'set 0 6 3 0 -1 -3'))

    def test_rejects_missing_or_extra_bands(self):
        for values in [['null'], [0], [0] * 4, [0] * 6]:
            with self.subTest(values=values):
                result = self.invoke(1, values)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, '')

    def test_every_band_rejects_out_of_range_values(self):
        for band in range(5):
            for gain in [-2147483648, -7, 7, 2147483647]:
                values = [0] * 5
                values[band] = gain
                with self.subTest(band=band, gain=gain):
                    result = self.invoke(1, values)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, '')

    def test_flat_is_valid_for_both_enable_states(self):
        for enabled in [0, 1]:
            result = self.invoke(enabled, [0] * 5)
            self.assertEqual((result.returncode, result.stdout),
                             (0, f'set {enabled} 0 0 0 0 0'))

    def invoke_v2(self, enabled, mode, preamp, values):
        return subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.SystemEqV2Harness',
                               str(enabled), mode, str(preamp), *(str(v) for v in values)],
                              capture_output=True, text=True, timeout=10)

    def test_v2_band_order_half_steps_and_extremes(self):
        values = [-12, -11, -3, -1, 0, 1, 3, 7, 11, 12]
        result = self.invoke_v2(1, 'auto', 0, values)
        self.assertEqual((result.returncode, result.stdout),
                         (0, 'set-v2 1 auto 0 -12 -11 -3 -1 0 1 3 7 11 12'))

    def test_v2_manual_zero_does_not_add_automatic_reduction(self):
        values = [12] * 10
        result = self.invoke_v2(1, 'manual', 0, values)
        self.assertEqual((result.returncode, result.stdout),
                         (0, 'set-v2 1 manual 0 ' + ' '.join(map(str, values))))

    def test_v2_retains_manual_headroom_when_off_or_auto(self):
        for enabled, mode in [(0, 'manual'), (0, 'auto'), (1, 'auto')]:
            result = self.invoke_v2(enabled, mode, -23, [0] * 10)
            self.assertEqual((result.returncode, result.stdout),
                             (0, f'set-v2 {enabled} {mode} -23 ' + ' '.join(['0'] * 10)))

    def test_v2_manual_preamp_endpoints_and_flat_attenuation(self):
        for preamp in [-48, -1, 0]:
            result = self.invoke_v2(1, 'manual', preamp, [0] * 10)
            self.assertEqual((result.returncode, result.stdout),
                             (0, f'set-v2 1 manual {preamp} ' + ' '.join(['0'] * 10)))

    def test_v2_rejects_invalid_modes_and_shell_text(self):
        for mode in ['null', '', 'AUTO', 'invalid', 'manual; reboot', 'auto\nmanual']:
            result = self.invoke_v2(1, mode, 0, [0] * 10)
            self.assertEqual((result.returncode, result.stdout), (2, ''))

    def test_v2_rejects_preamp_outside_range_in_both_modes(self):
        for mode in ['auto', 'manual']:
            for preamp in [-2147483648, -49, 1, 2147483647]:
                result = self.invoke_v2(1, mode, preamp, [0] * 10)
                self.assertEqual((result.returncode, result.stdout), (2, ''))

    def test_v2_rejects_missing_and_extra_bands(self):
        for values in [['null'], [0], [0] * 5, [0] * 9, [0] * 11]:
            result = self.invoke_v2(1, 'manual', 0, values)
            self.assertEqual((result.returncode, result.stdout), (2, ''))

    def test_v2_rejects_each_out_of_range_band(self):
        for band in range(10):
            for gain in [-2147483648, -13, 13, 2147483647]:
                values = [0] * 10
                values[band] = gain
                result = self.invoke_v2(1, 'auto', 0, values)
                self.assertEqual((result.returncode, result.stdout), (2, ''))

    PATHS = [('auto', 0, [12, -12, 1, -1, 2, -2, 3, -3, 0, 4]),
             ('manual', -48, [-4, -3, -2, -1, 0, 1, 2, 3, 4, 5]),
             ('manual', -1, [0] * 10)]

    def invoke_v3(self, enabled, paths, missing='none'):
        text = 'null' if paths is None else ';'.join(
            ','.join([str(mode), str(preamp)] + (['null'] if gains is None else [str(g) for g in gains]))
            for mode, preamp, gains in paths)
        return subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.SystemEqV3Harness',
                               str(enabled), text, missing], capture_output=True, text=True, timeout=10)

    def test_v3_keeps_primary_ull_media_order_and_every_value(self):
        expected = ('auto 0 12 -12 1 -1 2 -2 3 -3 0 4 manual -48 -4 -3 -2 -1 0 1 2 3 4 5 '
                    'manual -1 0 0 0 0 0 0 0 0 0 0')
        for enabled in [0, 1]:
            result = self.invoke_v3(enabled, self.PATHS)
            self.assertEqual((result.returncode, result.stdout), (0, f'set-v3 {enabled} {expected}'))
        self.assertEqual(len(('set-v3 1 ' + expected).split()), 38)
        # The same setting three times is still spelled out path by path.
        result = self.invoke_v3(1, [self.PATHS[1]] * 3)
        self.assertEqual(result.stdout, 'set-v3 1 ' + ' '.join(['manual -48 -4 -3 -2 -1 0 1 2 3 4 5'] * 3))

    def test_v3_requires_exactly_three_complete_paths(self):
        for paths in [None, self.PATHS[:2], self.PATHS + [self.PATHS[0]], self.PATHS[:1]]:
            with self.subTest(paths=paths):
                result = self.invoke_v3(1, paths)
                self.assertEqual((result.returncode, result.stdout), (2, ''))
        for missing in ['nomodes', 'nopreamps', 'nogains']:
            with self.subTest(missing=missing):
                result = self.invoke_v3(1, self.PATHS, missing)
                self.assertEqual((result.returncode, result.stdout), (2, ''))

    def test_v3_validates_every_field_of_every_path(self):
        for path in range(3):
            def changed(mode=None, preamp=None, gains='keep'):
                paths = [list(entry) for entry in self.PATHS]
                if mode is not None:
                    paths[path][0] = mode
                if preamp is not None:
                    paths[path][1] = preamp
                if gains != 'keep':
                    paths[path][2] = gains
                return paths
            for mode in ['null', 'AUTO', 'invalid', 'manual reboot', 'auto$(id)']:
                with self.subTest(path=path, mode=mode):
                    result = self.invoke_v3(1, changed(mode=mode))
                    self.assertEqual((result.returncode, result.stdout), (2, ''))
            for preamp in [-2147483648, -49, 1, 2147483647]:
                with self.subTest(path=path, preamp=preamp):
                    result = self.invoke_v3(1, changed(preamp=preamp))
                    self.assertEqual((result.returncode, result.stdout), (2, ''))
            for gains in [None, [0] * 9, [0] * 11, [0] * 5]:
                with self.subTest(path=path, gains=gains):
                    result = self.invoke_v3(1, changed(gains=gains))
                    self.assertEqual((result.returncode, result.stdout), (2, ''))
            for band in range(10):
                for gain in [-2147483648, -13, 13, 2147483647]:
                    gains = list(self.PATHS[path][2])
                    gains[band] = gain
                    with self.subTest(path=path, band=band, gain=gain):
                        result = self.invoke_v3(1, changed(gains=gains))
                        self.assertEqual((result.returncode, result.stdout), (2, ''))


if __name__ == '__main__':
    unittest.main()
