"""Curve peak preamp: the app's peak of the ten-band curve against the helper's quantised filters."""
from pathlib import Path
import cmath
import glob
import math
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
sys.path.insert(0, str(ROOT / 'tools'))
import eq_generate_fixtures as fixtures

HARNESS = r'''package dev.dmgaudio.fix;
public class PeakHarness {
    public static void main(String[] args) {
        StringBuilder out = new StringBuilder();
        for (String line : args[0].split(";")) {
            String[] parts = line.split(",");
            int[] gains = new int[10];
            for (int i = 0; i < 10; i++) gains[i] = Integer.parseInt(parts[i]);
            out.append(EqResponse.peakDb(gains)).append(' ').append(EqResponse.peakCutHalfDb(gains)).append('\n');
        }
        EqSpec spec = new EqSpec();
        spec.peak = true;
        spec.preamp = -3;
        spec.gains[0] = 12;
        spec.gains[1] = 12;
        EqSpec back = EqSpec.decode(spec.encode());
        out.append(spec.encode()).append('|').append(spec.mode()).append('|').append(spec.level()).append('|')
           .append(spec.equals(back)).append('|').append(back.peak && !back.manual).append('|')
           .append(new EqSpec().level()).append('|');
        EqSpec flat = new EqSpec();
        flat.peak = true;
        flat.preamp = -9;
        EqSpec auto = new EqSpec();
        out.append(flat.isFlat()).append('|').append(flat.level()).append('|').append(flat.sameSound(auto)).append('\n');
        System.out.print(out);
    }
}
'''


def quantised_peak(gains, tables):
    """Peak in dB of the Q30 coefficients the helper writes, swept densely and refined."""
    stages = [[value / 2 ** 30 for value in tables[band][gain + 12][:5]] for band, gain in enumerate(gains) if gain]
    if not stages:
        return 0.0

    def total(frequency):
        z = cmath.exp(-2j * math.pi * frequency / 48000)
        return sum(20 * math.log10(abs((b0 + b1 * z + b2 * z * z) / (1 + a1 * z + a2 * z * z)))
                   for b0, b1, b2, a1, a2 in stages)
    points = [math.exp(math.log(1) + math.log(23990) * i / 3999) for i in range(4000)]
    best = max(range(len(points)), key=lambda i: total(points[i]))
    low, high = math.log(points[max(0, best - 1)]), math.log(points[min(len(points) - 1, best + 1)])
    for _ in range(60):
        left, right = high - 0.618 * (high - low), low + 0.618 * (high - low)
        if total(math.exp(left)) >= total(math.exp(right)):
            high = right
        else:
            low = left
    return max(0.0, total(points[best]), total(math.exp((low + high) / 2)))


class CurvePeakTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java'):
            raise unittest.SkipTest('JDK required')
        cls.tables = fixtures.coefficient_tables_v2()[0]
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        directory = Path(cls.temp.name)
        harness = directory / 'PeakHarness.java'
        harness.write_text(HARNESS)
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-d', str(directory),
                        str(JAVA / 'EqResponse.java'), str(JAVA / 'EqSpec.java'), str(harness)],
                       check=True, capture_output=True, timeout=60)
        cls.directory = directory

    def run_java(self, curves):
        result = subprocess.run(['java', '-cp', str(self.directory), 'dev.dmgaudio.fix.PeakHarness',
                                 ';'.join(','.join(map(str, c)) for c in curves)],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        return [tuple(float(x) for x in line.split()) for line in lines[:-1]], lines[-1]

    def test_owner_curve_and_two_bass_bands(self):
        (owner, bass), _ = self.run_java([[4, 4, 4, 2, 2, -6, -6, -6, -6, -6], [12, 12, 0, 0, 0, 0, 0, 0, 0, 0]])
        # Auto would cut 8.05 and 12.05 dB; the curve itself rises 3.5 and 6.4 dB.
        self.assertAlmostEqual(owner[0], 3.53, places=1)
        self.assertEqual(owner[1], -8)
        self.assertAlmostEqual(bass[0], 6.43, places=1)
        self.assertEqual(bass[1], -13)

    def test_peak_matches_the_helper_filters_and_the_cut_covers_it(self):
        generator = random.Random(20261208)
        curves = [[0] * 10, [-12] * 10, [12] * 10, [0] * 9 + [12], [12] + [0] * 9, [0, 0, 0, 0, 12, 0, 0, 0, 0, 0],
                  [1, 0, 0, 0, 0, 0, 0, 0, 0, 0]]
        curves += [[generator.randint(-12, 12) for _ in range(10)] for _ in range(40)]
        results, _ = self.run_java(curves)
        for gains, (peak, cut) in zip(curves, results):
            with self.subTest(gains=gains):
                exact = quantised_peak(gains, self.tables)
                self.assertLess(abs(peak - exact), 0.01)
                # Never louder than 0 dB, and never more than one half-dB step of extra cut.
                self.assertGreaterEqual(-cut / 2 + 0.001, min(exact, 24))
                self.assertLess(-cut / 2, max(exact, 0) + 0.5 + 0.001)
                self.assertTrue(-48 <= cut <= 0)
                if max(gains) <= 0:
                    self.assertEqual(cut, 0)

    def test_spec_carries_peak_mode(self):
        _, line = self.run_java([[0] * 10])
        encoded, mode, level, round_trip, kind, auto_level, flat, flat_level, same = line.split('|')
        self.assertEqual(encoded, 'peak;-3;12,12,0,0,0,0,0,0,0,0')
        self.assertEqual((mode, level, round_trip, kind, auto_level), ('peak', '-13', 'true', 'true', '0'))
        # Flat Curve peak is the factory sound, but it is a different choice from Auto.
        self.assertEqual((flat, flat_level, same), ('true', '0', 'false'))

    def test_factory_stages_kept_ahead_of_the_bands_never_boost(self):
        # The peak is taken over our bands only; that is safe because no kept factory stage rises above 0 dB.
        def gain(stage, frequency):
            z = cmath.exp(-2j * math.pi * frequency / 48000)
            b0, b1, b2, a1, a2 = [value / 2 ** 30 for value in stage]
            return 20 * math.log10(abs((b0 + b1 * z + b2 * z * z) / (1 + a1 * z + a2 * z * z)))
        sweep = [23990 ** (i / 1500) for i in range(1501)]
        import patch_factory_dsp as factory
        configs = [factory.UNITY_STAGE_CONFIG, factory.ULL_BYPASS]
        # Not kept: the Pocket ACE's Primary and three Media stages are switched off at the
        # factory, and switching one on writes our stages only (test_system_eq_ace_native.py
        # checks the written record is the headroom stage and the ten bands). Their dormant
        # contents (on Media a +5.7 dB peak behind a -6 dB pregain) never play with the EQ.
        dormant = 0
        for header in glob.glob(str(ROOT / 'tools/native/eq_*profiles.h')):
            text = Path(header).read_text()
            for name, body in re.findall(r'static const unsigned char (\w*)param_3\[\]=\{([^}]*)\}', text):
                if re.fullmatch(r'ace0728_eq_profile_[0345]_', name):
                    enable = re.search(r'static const unsigned char ' + name + r'param_0\[\]=\{([^}]*)\}', text).group(1)
                    self.assertEqual(enable, '0,0,0,0')
                    dormant += 1
                    continue
                configs.append(bytes(int(x) for x in body.split(',')))
        self.assertEqual(dormant, 4)
        self.assertGreater(len(configs), 10)
        for config in configs:
            count, offset = struct.unpack_from('<I', config)[0], 4
            for _ in range(count):
                stages = struct.unpack_from('<IIHH', config, offset)[3]
                coefficients = [struct.unpack_from('<5i', config, offset + 12 + i * 20) for i in range(stages)]
                offset += 12 + 22 * stages + 2 * (stages & 1)
                if coefficients:
                    self.assertLessEqual(max(sum(gain(c, f) for c in coefficients) for f in sweep), 0.001)
            self.assertEqual(offset, len(config))


if __name__ == '__main__':
    unittest.main()
