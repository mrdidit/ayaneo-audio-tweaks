"""Meaningful offline validation of native EQ math, profile scope and C assets."""
import cmath
from fractions import Fraction
import hashlib
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import eq_generate_fixtures as eq


def magnitude(coeff,hz):
    # Independently evaluate normalized Q30 transfer at z^-1.
    b0,b1,b2,a1,a2=(value/2**30 for value in coeff)
    z=cmath.exp(-2j*math.pi*hz/48000)
    return abs((b0+b1*z+b2*z*z)/(1+a1*z+a2*z*z))


class SystemEqFixturesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables,cls.headroom,cls.proof=eq.coefficient_tables()
        cls.profiles,cls.patterns=eq.read_profiles()

    def test_every_coefficient_fits_and_denominator_is_stable(self):
        for band in self.tables:
            for coeff in band:
                self.assertTrue(all(-2**31<=value<2**31 for value in coeff))
                a1,a2=[value/2**30 for value in coeff[3:]]
                roots=[(-a1+cmath.sqrt(a1*a1-4*a2))/2,(-a1-cmath.sqrt(a1*a1-4*a2))/2]
                self.assertLess(max(abs(value) for value in roots),1)

    def test_flat_band_is_exact_identity(self):
        for band in self.tables:self.assertEqual(band[6],(2**30,0,0,0,0))

    def test_band_gain_and_passband_match_control_labels(self):
        for index,(kind,hz) in enumerate(eq.BANDS):
            for gain in range(-6,7):
                coeff=self.tables[index][gain+6]
                target_hz=0 if kind=='low_shelf' else 24000 if kind=='high_shelf' else hz
                self.assertAlmostEqual(20*math.log10(magnitude(coeff,target_hz)),gain,places=3)
                if kind=='low_shelf':self.assertAlmostEqual(magnitude(coeff,24000),1,places=7)
                if kind=='high_shelf':self.assertAlmostEqual(magnitude(coeff,0),1,places=7)

    def test_exact_bounds_cover_all_slider_combinations(self):
        self.assertEqual(self.proof['combinations_proven'],371293)
        self.assertLess(self.proof['maximum_combined_gain_db_bound'],-.049)
        # Independent bound check using exact rational denominator/numerator
        # values at both endpoints and the potential interior minimum.
        for band,limits in zip(self.tables,self.proof['section_squared_bounds']):
            for coeff,limit in zip(band,limits):
                r=Fraction(limit);b0,b1,b2,a1,a2=coeff;s=2**30
                a=r*4*s*a2-4*b0*b2
                b=r*2*a1*(s+a2)-2*b1*(b0+b2)
                c=r*(s*s+a1*a1+a2*a2-2*s*a2)-(b0*b0+b1*b1+b2*b2-2*b0*b2)
                points=[Fraction(-1),Fraction(1)]
                if a>0 and -1 < -b/(2*a) < 1:points.append(-b/(2*a))
                self.assertGreaterEqual(min(a*x*x+b*x+c for x in points),0)

    def test_all_extreme_curves_have_no_frequency_boost(self):
        cases=list(itertools.product((-6,0,6),repeat=5))
        for gains in cases:
            if not any(gains):continue  # Native controller restores exact baseline.
            total=sum(max(gain,0) for gain in gains)
            for step in range(513):
                hz=step*24000/512
                level=self.headroom[total]/2**30
                for band,gain in zip(self.tables,gains):level*=magnitude(band[gain+6],hz)
                self.assertLessEqual(level,1+1e-10,(gains,hz,level))

    def test_headroom_is_separate_and_covers_positive_gain_sum(self):
        self.assertEqual(len(self.headroom),31)
        for positive,value in enumerate(self.headroom):
            self.assertGreater(value,0)
            self.assertLessEqual(value/2**30,10**(-(positive+.05)/20))
            if positive:self.assertLess(value,self.headroom[positive-1])

    def test_exact_route_scope_and_single_filter_per_graph(self):
        self.assertEqual([p['miid'] for p in self.profiles],[0x40e6,0x430f,0x4312,0x40e5,0x42fc,0x4308])
        self.assertEqual([p['enabled'] for p in self.profiles],[0,1,1,0,0,0])
        self.assertEqual(len(self.patterns),9)
        for pattern in self.patterns:
            keys=dict(pattern['keys'])
            self.assertEqual(keys[0xa2000000],0xa2000001)
            self.assertEqual(sum(p['keys']==pattern['keys'] for p in self.patterns),1)
        # Known additional media IIRs must never also receive the user curve.
        self.assertTrue({0x42f5,0x4301,0x430d}.isdisjoint(p['miid'] for p in self.profiles))

    def test_disabled_and_enabled_profiles_have_exact_separate_baselines(self):
        for profile in self.profiles:
            param=profile['parameters']
            self.assertEqual(len(param),4)
            self.assertEqual(len(param[eq.PIDS[3]]),40 if profile['enabled'] else 116)
            self.assertEqual(len(param[eq.PIDS[1]]),16 if profile['enabled'] else 28)
            self.assertEqual(param[eq.PIDS[0]],bytes([profile['enabled'],0,0,0]))

    def test_recognized_pilot_keeps_original_baseline(self):
        profile=self.profiles[1]
        for file in ('eq-acdb-evo-ull-pilot.json','eq-acdb-evo-ull-bass-pilot.json'):
            pilot=json.loads((ROOT/'diagnostics/system-eq-investigation'/file).read_text())
            self.assertEqual(int(pilot['scope']['instance'],16),profile['miid'])
            for row,pid in zip(pilot['expected_baseline'],eq.PIDS):
                self.assertEqual(bytes.fromhex(row['payload_hex']),profile['parameters'][pid])
            self.assertEqual(len(bytes.fromhex(pilot['proposed_apply_order'][0]['payload_hex'])),96)

    def test_headers_are_reproducible(self):
        files,_=eq.render_headers()
        for name,text in files.items():self.assertEqual((ROOT/'tools/native'/name).read_text(),text)

    def test_generated_c_tables_compile_and_preserve_every_value(self):
        source='''#include <stdio.h>
#include "eq_coefficients.h"
#include "eq_profiles.h"
int main(void) {
  for(int b=0;b<5;b++)for(int g=0;g<13;g++){
    for(int n=0;n<5;n++)printf("%d ",dmg_eq_coefficients[b][g].coeff[n]);
    printf("%d\\n",dmg_eq_coefficients[b][g].shift);
  }
  for(int i=0;i<31;i++)printf("%d\\n",dmg_eq_headroom_q30[i]);
  for(int i=0;i<6;i++)for(int j=0;j<4;j++){
    for(unsigned int k=0;k<dmg_eq_profiles[i].baseline_size[j];k++)printf("%02x",dmg_eq_profiles[i].baseline[j][k]);
    printf("\\n");
  }
  return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='dmg-eq-fixtures-') as folder:
            folder=Path(folder);c=folder/'test.c';binary=folder/'test';c.write_text(source)
            subprocess.run(['gcc','-std=c11','-Wall','-Wextra','-Werror','-I',str(ROOT/'tools/native'),str(c),'-o',str(binary)],check=True,capture_output=True)
            lines=subprocess.run([str(binary)],check=True,capture_output=True,text=True).stdout.splitlines()
        expected=[' '.join(str(value) for value in (*coeff,2)) for band in self.tables for coeff in band]
        expected.extend(str(value) for value in self.headroom)
        expected.extend(profile['parameters'][pid].hex() for profile in self.profiles for pid in eq.PIDS)
        self.assertEqual(lines,expected)

    def test_generator_rejects_unsupported_gain_shape_frequency(self):
        for args in [('peak',250,7),('peak',250,-7),('peak',250,1.5),('peak',500,1),('shelf',100,1)]:
            with self.assertRaises(AssertionError):eq.design(*args)


if __name__=='__main__':unittest.main()
