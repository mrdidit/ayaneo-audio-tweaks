"""Source-bound DMG profile isolation and stereo factory preservation fixtures."""
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eq_generate_dmg_fixtures as dmg
import eq_generate_fixtures as evo


def decode_config(raw):
    """Independent decoder for mask, stage count, coefficients and shift arrays."""
    count, = struct.unpack_from('<I', raw)
    offset, result = 4, []
    for _ in range(count):
        lo, hi, reserved, stages = struct.unpack_from('<IIHH', raw, offset)
        assert reserved == 0 and stages <= 20
        offset += 12
        coefficients = [struct.unpack_from('<5i', raw, offset + 20 * i) for i in range(stages)]
        offset += 20 * stages
        shifts = struct.unpack_from('<' + 'h' * stages, raw, offset)
        offset += 2 * stages
        if stages & 1:
            assert raw[offset:offset + 2] == b'\0\0'
            offset += 2
        result.append((lo, hi, coefficients, shifts))
    assert offset == len(raw)
    return result


class DmgSystemEqFixturesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles, cls.patterns, cls.variants = dmg.read_profiles()
        cls.header, cls.proof = dmg.render_header()

    def test_profile_owners_and_graph_scope_are_dmg_specific(self):
        self.assertEqual([(p['sg'], p['miid']) for p in self.profiles],
                         [(0xb0000025, 0x40e6), (0xb000004c, 0x42f6),
                          (0xb000004d, 0x42f8), (0xb0000008, 0x40e5)])
        self.assertEqual([p['enabled'] for p in self.profiles], [0, 1, 1, 1])
        self.assertEqual([sum(row['profile'] == i for row in self.patterns) for i in range(4)], [3, 1, 1, 4])
        self.assertEqual(len({tuple(row['keys']) for row in self.patterns}), 9)
        for row in self.patterns:
            keys = dict(row['keys'])
            self.assertEqual(keys[0xa2000000], 0xa2000001)
            self.assertEqual(0xac000000 in keys, row['profile'] not in (1, 2))
        media = [dict(row['keys']) for row in self.patterns if row['profile'] == 3]
        self.assertEqual({(k[0xa1000000], k[0xab000000]) for k in media},
                         {(0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1)})

    def test_primary_dormant_configuration_and_pregain_are_preserved(self):
        param = self.profiles[0]['parameters']
        self.assertEqual(param[dmg.PIDS[0]], struct.pack('<I', 0))
        self.assertEqual(param[dmg.PIDS[1]], struct.pack('<7I', 2, 2, 0, 1, 4, 0, 0))
        self.assertEqual(param[dmg.PIDS[2]], struct.pack('<4I', 1, 6, 0, 67243082))
        self.assertEqual(decode_config(param[dmg.PIDS[3]]),
                         [(6, 0, [(2**30, 0, 0, 0, 0)] * 4, (2, 2, 2, 2))])

    def test_media_factory_configuration_keeps_left_right_asymmetry(self):
        param = self.profiles[3]['parameters']
        self.assertEqual(param[dmg.PIDS[0]], struct.pack('<I', 1))
        self.assertEqual(param[dmg.PIDS[1]], struct.pack('<4I', 1, 6, 0, 1))
        self.assertEqual(param[dmg.PIDS[2]], struct.pack('<4I', 1, 6, 0, 67243082))
        self.assertEqual(decode_config(param[dmg.PIDS[3]]),
                         [(2, 0, [], ()),
                          (4, 0, [(1071870085, -2123898257, 1052210146, -2123860722, 1050375943)], (2,))])

    def test_ull_parameters_equal_evo_but_instance_ids_do_not(self):
        original, _ = evo.read_profiles()
        for index in (1, 2):
            self.assertNotEqual(self.profiles[index]['miid'], original[index]['miid'])
            self.assertEqual(self.profiles[index]['parameters'], original[index]['parameters'])
            self.assertEqual(decode_config(self.profiles[index]['parameters'][dmg.PIDS[3]])[0][:2],
                             (0xfffffffe, 0xffff0007))

    def test_all_seven_expander_variants_keep_full_factory_parameters(self):
        self.assertEqual(len(self.variants), 7)
        expected = dmg.selected_parameters(dmg.source_database(dmg.SOURCE.read_bytes()))
        for row in self.variants:
            raw = (ROOT / 'app/src/main/assets/payload/config' / f"QRD_DVT_acdb_cal.expander_{row['mask']}.acdb").read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), dmg.ACDB_SHAS[row['mask']])
            self.assertEqual(dmg.selected_parameters(dmg.Acdb(raw)), expected)
            self.assertTrue(row['all_graphs_and_module_identities_identical'])

    def test_0303_shares_the_tables_for_every_accepted_calibration_file(self):
        proof = self.proof['dmg0303_offline_comparison']
        self.assertTrue(proof['eq_enabled'])
        rows = proof['factory_variants']
        self.assertEqual([row['mask'] for row in rows], list(range(64)))  # 32, and the same 32 with mask bit 32 (0.8.1)
        accepted = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
        for row in rows:
            self.assertIn('{"0303", "%s", %du}' % (row['sha256_0303'], row['mask']), accepted)
            self.assertIn('{"0708", "%s", %du}' % (row['sha256_0708'], row['mask']), accepted)
            self.assertTrue(row['all_16_msiir_parameters_identical_to_0708_same_mask'])
            self.assertTrue(row['all_graphs_and_module_identities_identical_to_0708_same_mask'])
        # Independent of the generator: the bytes of the 16 parameters, read again.
        for mask in (0, 7, 8, 16, 31):
            ours, theirs = (dmg.selected_parameters(dmg.Acdb(dmg.factory_variant(p, mask).read_bytes()))
                            for p in ('0708', '0303'))
            self.assertEqual(ours, theirs)
            self.assertEqual(len(theirs), 16)
        self.assertTrue(proof['all_16_msiir_parameters_identical_to_0708'])
        self.assertTrue(proof['all_694_graphs_identical_to_0708'])
        self.assertTrue(proof['all_2358_module_identities_identical_to_0708'])
        self.assertEqual(len(proof['expander_variants']), 7)
        for digest in dmg.COMPARISON_SHAS:
            self.assertNotIn(digest, self.header)
            self.assertNotIn(digest, self.proof['supported_acdb_sha256'])

    def test_primary_inverse_has_no_extra_auto_gain_for_any_scalar(self):
        p, c = 67243082, 2143197244
        # Exact inequality holds for all U>=0, not merely tested slider curves.
        self.assertLessEqual(p * c, 2**57)
        self.assertGreater(p * (c + 1), 2**57)
        self.assertLessEqual(c, 2**31 - 1)
        for user in (1, 2, 2**15, 2**29, 2**30 - 1, 2**30):
            effective = Fraction(p * ((user * c) // 2**30), 2**57)
            self.assertLessEqual(effective, Fraction(user, 2**30))
        self.assertEqual(self.proof['primary_level_preservation']['unit_user_scalar_effective_gain_exact'],
                         str(Fraction(p * c, 2**57)))
        self.assertAlmostEqual(float(Fraction(p * c, 2**57)), 1, places=9)

    def test_existing_evo_header_and_coefficient_assets_are_unmodified(self):
        frozen = {'eq_profiles.h': '38f64491ae3084a5323795ef5f01850b88d91d0b0359e4454ee9e2f90aae9d48',
                  'eq_coefficients.h': 'caa01a273bc0db6dbfc416f286e595c63d3b5bc9e62987b2d5bbece285fb650e',
                  'eq_coefficients_v2.h': 'b663a49fce307ec7061514eda7326d494b66714311ccd6fea9b398e4f1c1a6eb'}
        for name, expected in frozen.items():
            self.assertEqual(hashlib.sha256((ROOT / 'tools/native' / name).read_bytes()).hexdigest(), expected)

    def test_header_and_proof_are_reproducible(self):
        self.assertEqual(dmg.OUT.read_text(), self.header)
        self.assertEqual(json.loads(dmg.PROOF.read_text()), self.proof)

    def test_source_validation_rejects_wrong_firmware_or_changed_bytes(self):
        with self.assertRaisesRegex(AssertionError, 'Unsupported exact ACDB'):
            dmg.source_database(dmg.COMPARISON_SOURCE.read_bytes())
        raw = bytearray(dmg.SOURCE.read_bytes())
        raw[-1] ^= 1
        with self.assertRaisesRegex(AssertionError, 'Unsupported exact ACDB'):
            dmg.source_database(raw)

    def test_generated_c_preserves_every_baseline_byte_and_route(self):
        source = '''#include <stdio.h>
#include "eq_dmg_profiles.h"
int main(void) {
  for(unsigned int i=0;i<DMG0708_EQ_PROFILE_COUNT;i++) {
    const struct dmg_eq_profile *p=&dmg0708_eq_profiles[i];
    printf("%s %x %x %u\\n",p->name,p->sg,p->miid,p->expected_enabled);
    for(unsigned int j=0;j<4;j++) {
      for(unsigned int k=0;k<p->baseline_size[j];k++)printf("%02x",p->baseline[j][k]);
      printf("\\n");
    }
  }
  for(unsigned int i=0;i<DMG0708_EQ_GRAPH_PATTERN_COUNT;i++) {
    const struct dmg_eq_graph_pattern *p=&dmg0708_eq_graph_patterns[i];
    printf("%u %u",p->profile,p->keycount);
    for(unsigned int j=0;j<4;j++)printf(" %x %x",p->key[j],p->value[j]);
    printf("\\n");
  }
  for(unsigned int i=0;i<DMG0708_EQ_ACDB_HASH_COUNT;i++)puts(dmg0708_eq_supported_acdb_sha256[i]);
  return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='dmg0708-eq-fixtures-') as folder:
            folder = Path(folder)
            c, binary = folder / 'test.c', folder / 'test'
            c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT / 'tools/native'),
                            str(c), '-o', str(binary)], check=True, capture_output=True)
            lines = subprocess.run([str(binary)], check=True, capture_output=True, text=True).stdout.splitlines()
        expected = []
        for profile in self.profiles:
            expected.append(f"{profile['name']} {profile['sg']:x} {profile['miid']:x} {profile['enabled']}")
            expected.extend(profile['parameters'][pid].hex() for pid in dmg.PIDS)
        for row in self.patterns:
            keys = row['keys'] + [(0, 0)] * (4 - len(row['keys']))
            expected.append(f"{row['profile']} {len(row['keys'])}" + ''.join(f' {key:x} {value:x}' for key, value in keys))
        expected.extend(dmg.ACDB_SHAS)
        self.assertEqual(lines, expected)


if __name__ == '__main__':
    unittest.main()
