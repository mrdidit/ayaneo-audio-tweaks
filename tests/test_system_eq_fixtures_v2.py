"""Independent checks of ten-band half-dB tables and Auto/Manual headroom."""
import cmath
from fractions import Fraction
import hashlib
import itertools
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eq_generate_fixtures as eq


def response(coeff, hz):
    b0, b1, b2, a1, a2 = (value / 2**30 for value in coeff)
    z = cmath.exp(-2j * math.pi * hz / 48000)
    return abs((b0 + b1*z + b2*z*z) / (1 + a1*z + a2*z*z))


class TenBandFixturesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables, cls.auto, cls.manual, cls.proof = eq.coefficient_tables_v2()

    def test_standard_bands_half_db_ranges_and_stage_capacity(self):
        self.assertEqual([freq for kind, freq in eq.V2_BANDS],
                         [31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000])
        self.assertEqual([kind for kind, freq in eq.V2_BANDS],
                         ['low_shelf'] + ['peak']*8 + ['high_shelf'])
        self.assertEqual(len(self.tables), 10)
        self.assertTrue(all(len(row) == 25 for row in self.tables))
        self.assertEqual(len(self.auto), 121)
        self.assertEqual(len(self.manual), 49)
        self.assertEqual(self.proof['stage_count']['with_one_enabled_factory_stage'], 12)
        self.assertLessEqual(1 + 1 + len(self.tables), 20)

    def test_signed_q30_range_and_exact_jury_stability_including_low_shelf(self):
        for row in self.tables:
            for coeff in row:
                self.assertTrue(all(-2**31 <= value < 2**31 for value in coeff))
                a1, a2 = coeff[3:]
                # Independent exact integer second-order Jury conditions.
                self.assertGreater(2**30 + a1 + a2, 0)
                self.assertGreater(2**30 - a1 + a2, 0)
                self.assertLess(abs(a2), 2**30)
                a1, a2 = a1 / 2**30, a2 / 2**30
                roots = [(-a1 + cmath.sqrt(a1*a1-4*a2))/2,
                         (-a1 - cmath.sqrt(a1*a1-4*a2))/2]
                self.assertLess(max(map(abs, roots)), 1)

    def test_half_db_controls_have_correct_endpoint_or_center_gain(self):
        for (kind, hz), row in zip(eq.V2_BANDS, self.tables):
            target = 0 if kind == 'low_shelf' else 24000 if kind == 'high_shelf' else hz
            for half_db, coeff in zip(range(-12, 13), row):
                actual = 20 * math.log10(response(coeff, target))
                # The 31.5 Hz DC denominator is small; its worst Q30 gain
                # error is below0.0007dB. No coarse tolerance hides bad units.
                self.assertAlmostEqual(actual, half_db / 2, delta=.001)
                if kind == 'low_shelf':
                    self.assertAlmostEqual(response(coeff, 24000), 1, delta=1e-8)
                if kind == 'high_shelf':
                    self.assertAlmostEqual(response(coeff, 0), 1, delta=1e-8)

    def test_each_quantized_response_bound_is_proven_independently(self):
        for row, limits in zip(self.tables, self.proof['section_squared_bounds']):
            for coeff, limit in zip(row, limits):
                r = Fraction(limit)
                b0, b1, b2, a1, a2 = coeff
                s = 2**30
                # r*|denominator|²-|numerator|² as a quadratic in cos(omega).
                a = r*4*s*a2 - 4*b0*b2
                b = r*2*a1*(s+a2) - 2*b1*(b0+b2)
                c = r*(s*s+a1*a1+a2*a2-2*s*a2) - (b0*b0+b1*b1+b2*b2-2*b0*b2)
                points = [Fraction(-1), Fraction(1)]
                if a > 0 and -1 < -b/(2*a) < 1:
                    points.append(-b/(2*a))
                self.assertGreaterEqual(min(a*x*x+b*x+c for x in points), 0)

    def test_all_auto_combinations_have_independent_separable_exact_bound(self):
        # This is a different proof from the generator's max-product DP.
        # Factor an arbitrary exact rational R^positiveHalf out of each bound,
        # then multiply independent per-band maxima. For any gain vector with
        # sum S, product <= R^S * product(max(bound/R^positiveHalf)).
        r = Fraction(math.ceil(10**.05 * 2**50), 2**50)
        worst_ratio = Fraction(1)
        for row in self.proof['section_squared_bounds']:
            worst_ratio *= max(Fraction(bound)/r**max(half, 0)
                               for half, bound in zip(range(-12, 13), row))
        for total, scalar in enumerate(self.auto):
            squared_bound = Fraction(scalar, 2**30)**2 * r**total * worst_ratio
            self.assertLess(squared_bound, 1, total)
        self.assertEqual(self.proof['combinations_proven'], 25**10)
        self.assertEqual(self.proof['combinations_proven'], 95367431640625)
        self.assertLess(self.proof['maximum_combined_gain_db_bound'], -.049)

    def test_extreme_and_mixed_half_db_curves_have_bounded_sampled_response(self):
        # Dense logarithmic points include the low shelves, each center and
        # endpoints; independent exact tests above cover every intervening Hz.
        frequencies = sorted({0, 24000, *[hz for kind, hz in eq.V2_BANDS],
                              *[10**(index/64) for index in range(281)]})
        responses = [[[response(coeff, hz) for hz in frequencies] for coeff in row]
                     for row in self.tables]
        cases = list(itertools.product((-12, 12), repeat=10))
        cases += [(0,)*10, (-12, 0, 12, 0, -12, 0, 12, 0, -12, 0)]
        generator = random.Random(31563)
        cases += [tuple(generator.randint(-12, 12) for _ in range(10)) for _ in range(64)]
        for gains in cases:
            scalar = self.auto[sum(max(gain, 0) for gain in gains)] / 2**30
            for index, hz in enumerate(frequencies):
                value = scalar
                for band, gain in enumerate(gains):
                    value *= responses[band][gain+12][index]
                self.assertLessEqual(value, 1, (gains, hz, value))

    def test_auto_attenuation_is_sum_positive_plus_margin_at_half_db_resolution(self):
        for total, value in enumerate(self.auto):
            exact_float = 10**(-(total/2+.05)/20) * 2**30
            self.assertEqual(value, math.floor(exact_float))
            self.assertGreater(value, 0)
            if total:
                self.assertLess(value, self.auto[total-1])

    def test_manual_preamp_has_no_hidden_margin_or_automatic_attenuation(self):
        self.assertEqual(self.manual[0], 2**30)
        for half, value in enumerate(self.manual):
            self.assertEqual(value, math.floor(10**(-half/40)*2**30))
            self.assertAlmostEqual(20*math.log10(value/2**30), -half/2, delta=1e-6)
        self.assertLess(self.auto[0], self.manual[0])
        # Manual0 with +6dB bass intentionally can exceed unity. This prevents
        # an accidental false claim that Manual always applies Auto headroom.
        self.assertGreater(response(self.tables[0][24], 0) * self.manual[0]/2**30, 1.99)

    def test_flat_tables_and_manual_negative_preamp_semantics(self):
        for row in self.tables:
            self.assertEqual(row[12], (2**30, 0, 0, 0, 0))
        self.assertEqual(self.manual[0], 2**30)
        self.assertTrue(all(value < 2**30 for value in self.manual[1:]))
        self.assertIn('Manual negative preamp with flat bands remains applied', self.proof['flat_rule'])

    def test_legacy_coefficients_and_profile_bytes_are_unchanged(self):
        expected = {
            'eq_coefficients.h': 'caa01a273bc0db6dbfc416f286e595c63d3b5bc9e62987b2d5bbece285fb650e',
            'eq_profiles.h': '38f64491ae3084a5323795ef5f01850b88d91d0b0359e4454ee9e2f90aae9d48',
        }
        for name, digest in expected.items():
            self.assertEqual(hashlib.sha256((ROOT/'tools/native'/name).read_bytes()).hexdigest(), digest)
        # Shared peak frequencies/integer steps retain the same coefficients.
        legacy, _, _ = eq.coefficient_tables()
        for old_band, new_band in [(1, 3), (2, 5), (3, 7)]:
            for gain in range(-6, 7):
                self.assertEqual(legacy[old_band][gain+6], self.tables[new_band][gain*2+12])

    def test_v2_header_and_proof_are_reproducible(self):
        header, proof = eq.render_header_v2()
        self.assertEqual((ROOT/'tools/native/eq_coefficients_v2.h').read_text(), header)
        stored = json.loads((ROOT/'diagnostics/system-eq-investigation/eq-app-fixture-proof-v2.json').read_text())
        self.assertEqual(stored, proof)

    def test_generated_c_values_include_both_versions_without_collisions(self):
        source = '''#include <stdio.h>
#include "eq_coefficients_v2.h"
#include "eq_coefficients.h"
int main(void) {
  for(int b=0;b<DMG_EQ_V2_BAND_COUNT;b++)for(int g=0;g<25;g++){
    for(int n=0;n<5;n++)printf("%d ",dmg_eq_v2_coefficients[b][g].coeff[n]);
    printf("%d\\n",dmg_eq_v2_coefficients[b][g].shift);
  }
  for(int i=0;i<121;i++)printf("%d\\n",dmg_eq_v2_auto_headroom_q30[i]);
  for(int i=0;i<49;i++)printf("%d\\n",dmg_eq_v2_manual_headroom_q30[i]);
  printf("%d %d\\n",DMG_EQ_BAND_COUNT,DMG_EQ_V2_BAND_COUNT);
  return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='dmg-eq-v2-fixtures-') as folder:
            folder = Path(folder)
            c, binary = folder/'test.c', folder/'test'
            c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I',
                            str(ROOT/'tools/native'), str(c), '-o', str(binary)],
                           check=True, capture_output=True)
            lines = subprocess.run([str(binary)], check=True, capture_output=True, text=True).stdout.splitlines()
        expected = [' '.join(str(value) for value in (*coeff, 2)) for row in self.tables for coeff in row]
        expected += [str(value) for value in self.auto+self.manual]
        expected += ['5 10']
        self.assertEqual(lines, expected)

    def test_v2_design_rejects_out_of_range_noninteger_units_and_unsupported_shapes(self):
        for args in [('peak', 63, 13), ('peak', 63, -13), ('peak', 63, 1.5),
                     ('peak', 63, True), ('peak', 64, 1), ('low_shelf', 63, 1)]:
            with self.assertRaises(AssertionError):
                eq.design_v2(*args)


if __name__ == '__main__':
    unittest.main()
