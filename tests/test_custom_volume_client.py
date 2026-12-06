"""Compile and exercise the real Java custom-curve boundary without root or Android."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app/src/main/java/dev/dmgaudio/fix/RootClient.java'
# The SDK the build script uses (.build/sdk, or DMG_ANDROID_SDK), then the old fixed location.
SDK_JAR = next((path for path in [
    Path(os.environ.get('DMG_ANDROID_SDK', str(Path(__file__).resolve().parents[1] / '.build/sdk')))
    / 'platforms/android-35/android.jar',
    Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'),
] if path.is_file()), Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'))
EVO = ','.join(map(str, range(-56, 1, 4)))


class CustomVolumeClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java') or not SDK_JAR.is_file():
            raise unittest.SkipTest('JDK and Android API 35 SDK are needed for Java boundary checks')
        cls.compiled = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.compiled.cleanup)
        classes = Path(cls.compiled.name)
        harness = classes / 'CurveHarness.java'
        harness.write_text('''
package dev.dmgaudio.fix;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;

public final class CurveHarness {
    private static String value(String text) { return "__NULL__".equals(text) ? null : text; }
    public static void main(String[] args) throws Exception {
        try {
            if ("validate".equals(args[0])) {
                System.out.print(RootClient.validateVolumeCurve(value(args[1])));
            } else if ("curve-arguments".equals(args[0])) {
                System.out.print(RootClient.volumeCurveArguments(value(args[1]), value(args[2])));
            } else if ("apply-arguments".equals(args[0])) {
                Method method = RootClient.class.getDeclaredMethod("applyArguments", boolean.class,
                    boolean.class, String.class, boolean.class, boolean.class, boolean.class,
                    boolean.class, boolean.class);
                method.setAccessible(true);
                // Distinct bits catch positional regressions around the reserved quiet-mode 0.
                String base = (String) method.invoke(null, true, false, value(args[3]), true,
                    false, true, false, true);
                System.out.print(base + RootClient.volumeCurveArguments(value(args[1]), value(args[2])));
            } else {
                throw new IllegalArgumentException("Unknown harness command");
            }
        } catch (InvocationTargetException error) {
            Throwable cause = error.getCause();
            if (!(cause instanceof IllegalArgumentException)) throw error;
            System.err.println(cause.getClass().getSimpleName() + ": " + cause.getMessage());
            System.exit(2);
        } catch (IllegalArgumentException error) {
            System.err.println(error.getClass().getSimpleName() + ": " + error.getMessage());
            System.exit(2);
        }
    }
}
''', encoding='utf-8')
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-cp', str(SDK_JAR),
                        '-d', str(classes), str(SOURCE), str(harness)],
                       check=True, capture_output=True, text=True, timeout=30)
        cls.classpath = os.pathsep.join([str(classes), str(SDK_JAR)])

    def invoke(self, operation, *arguments):
        # Calls only static string-validation/formatting methods. No RootClient instance,
        # ProcessBuilder, shell, root executable, or device command is invoked.
        return subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.CurveHarness',
                               operation, *(value if value is not None else '__NULL__' for value in arguments)],
                              capture_output=True, text=True, timeout=10)

    def assert_valid(self, curve, expected=None):
        result = self.invoke('validate', curve)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, curve if expected is None else expected)
        return result.stdout

    def assert_invalid(self, operation, *arguments):
        result = self.invoke(operation, *arguments)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('IllegalArgumentException:', result.stderr)
        self.assertEqual(result.stdout, '')

    def test_accepts_approved_curve_and_quieter_maximum(self):
        self.assert_valid(EVO)
        self.assert_valid(','.join(map(str, range(-60, -3, 4))))
        self.assert_valid(','.join(map(str, range(-96, -11, 6))))

    def test_hundredth_db_steps_are_exact_and_no_endpoint_is_forced(self):
        fine = ','.join(f'-{(15 - index) / 100:.2f}' for index in range(15))
        expected = fine.replace('-0.10', '-0.1')
        self.assert_valid(fine, expected)
        # First and last need not be either range endpoint.
        self.assert_valid('-20.25,-19.5,-18.75,-17.25,-16.5,-15.75,-14.25,-13.5,-12.75,-11.25,-10.5,-9.75,-8.25,-7.5,-6.75')

    def test_trims_whitespace_and_canonicalizes_numeric_tokens(self):
        incoming = ' -56.00, -52.0, -48.00, -44.0, -40.00, -36.0, -32.00, -28.0, -24.00, -20.0, -16.00, -12.0, -08.00, -04.0, -0.00 '
        self.assert_valid(incoming, EVO)

    def test_requires_exactly_fifteen_nonempty_levels(self):
        levels = EVO.split(',')
        for curve in [None, '', ','.join(levels[:-1]), EVO + ',0', EVO + ',',
                      EVO.replace('-28', ''), ','.join(['-96'] * 16), ' ' * 161]:
            with self.subTest(curve=curve):
                self.assert_invalid('validate', curve)

    def test_rejects_duplicates_decreasing_levels_and_values_outside_range(self):
        for index, value in [(0, '-96.01'), (0, '-99'), (14, '0.01'),
                             (14, '1'), (7, '-32'), (7, '-33'), (14, '-4.00')]:
            levels = EVO.split(',')
            levels[index] = value
            with self.subTest(index=index, value=value):
                self.assert_invalid('validate', ','.join(levels))

    def test_rejects_nonfinite_exponent_excess_precision_and_locale_numbers(self):
        for value in ['NaN', 'nan', 'Infinity', '-Infinity', 'inf', '-1e1', '-28.001',
                      '-028', '+0', '-.5', '-28.', '-28,5', '−28', '-٢٨']:
            levels = EVO.split(',')
            levels[7] = value
            with self.subTest(value=value):
                self.assert_invalid('validate', ','.join(levels))

    def test_rejects_shell_and_status_injection_before_formatting(self):
        for value in ["-28;reboot", '$(id)', '`id`', "-28'", '-28\nmode=custom',
                      '-28 && true', '-28|cat', '-28\\', '-28\x1b[0m']:
            levels = EVO.split(',')
            levels[7] = value
            for mode in ['custom', 'recommended']:
                with self.subTest(value=value, mode=mode):
                    self.assert_invalid('curve-arguments', mode, ','.join(levels))

    def test_modes_are_allowlisted_and_only_recommended_allows_empty_curve(self):
        result = self.invoke('curve-arguments', 'recommended', '')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(shlex.split(result.stdout), ['recommended', ''])
        self.assert_invalid('curve-arguments', 'custom', '')
        self.assert_invalid('curve-arguments', 'recommended', None)
        for mode in [None, '', 'stock', 'CUSTOM', 'custom;reboot', "custom'", 'custom\napply']:
            with self.subTest(mode=mode):
                self.assert_invalid('curve-arguments', mode, EVO)

    def test_curve_arguments_are_two_quoted_tokens_with_normalized_values(self):
        for mode in ['recommended', 'custom']:
            result = self.invoke('curve-arguments', mode, EVO.replace('-56', '-56.00'))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, " '" + mode + "' '" + EVO + "'")
            self.assertEqual(shlex.split(result.stdout), [mode, EVO])

    def test_apply_argument_positions_remain_intact_with_optional_curve(self):
        for mode, curve in [('recommended', ''), ('recommended', EVO), ('custom', EVO)]:
            for eq in ['off', 'aya']:
                with self.subTest(mode=mode, eq=eq):
                    result = self.invoke('apply-arguments', mode, curve, eq)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(shlex.split(result.stdout),
                                     ['apply', '1', '0', eq, '1', '0', '0', '1', '0', '1', mode, curve])
        for eq in [None, '', 'off;reboot', "off'", 'on']:
            self.assert_invalid('apply-arguments', 'custom', EVO, eq)


if __name__ == '__main__':
    unittest.main()
