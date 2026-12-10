"""Pocket FIT Elite calibration assets: regeneration, and an independent account of every changed payload."""
from pathlib import Path
import hashlib
import json
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import patch_mbdrc_expander as parser
import patch_fitelite as fit

SOURCE = ROOT / 'diagnostics/pocket-fit-elite-20261209/vendor/etc/acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb'
ASSETS = ROOT / 'app/src/main/assets/payload/config/fitelite0409'
CONFIG, GAIN, PREGAIN, FILTER, ENABLE = parser.CONFIG_PID, 0x08001006, 0x08001021, 0x08001022, 0x08001026
# Written out here, not taken from the generator: (subgraph, instance, parameter) each bit may change.
ALLOWED = {
    1: {(0xb0000025, 0x40cc, CONFIG)},
    2: {(0xb000004c, 0x49fb, CONFIG), (0xb000004d, 0x49fc, CONFIG)},
    4: {(0xb0000008, 0x4017, CONFIG)},
    8: {(0xb0000025, 0x40e6, FILTER)},
    16: {(0xb0000008, 0x49f9, GAIN), (0xb0000025, 0x40e6, PREGAIN)},
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def by_identity(data):
    return {row.identity(): row for row in parser.Acdb(data).calibrations()}


class FitEliteCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_bytes()
        cls.manifest = json.loads((ASSETS / 'factory-dsp-variants.json').read_text())
        cls.assets = {0: cls.source}
        for mask in range(1, 32):
            cls.assets[mask] = (ASSETS / f'QRD_DVT_acdb_cal.expander_{mask}.acdb').read_bytes()
        cls.stock = by_identity(cls.source)

    def test_source_is_the_file_read_on_the_device(self):
        self.assertEqual(digest(self.source), '0504c5a3906f9c8abf7c0a32fef9855469c2430a23489178813025aa7e53ef25')
        self.assertEqual(self.manifest['variants']['0']['sha256'], digest(self.source))

    def test_generator_regenerates_the_manifest_and_every_asset(self):
        # generate(write=False) rebuilds all 31 variants from the source and checks them against
        # the pinned hashes; nothing on disk is touched.
        self.assertEqual(fit.generate(write=False), self.manifest)
        for mask in range(1, 32):
            with self.subTest(mask=mask):
                variant = self.manifest['variants'][str(mask)]
                self.assertEqual(digest(self.assets[mask]), variant['sha256'])
                self.assertEqual(variant['sha256'], fit.EXPECTED_OUTPUT_SHA256[mask])
        expected_list = ''.join(f'{v["sha256"]}  {v["asset"]}\n' for m, v in self.manifest['variants'].items() if int(m))
        self.assertEqual((ASSETS / 'factory-dsp-variants.sha256').read_text(), expected_list)
        for name, data in fit.make_xml_assets().items():
            self.assertEqual((ASSETS / name).read_bytes(), data, name)

    def test_all_variants_are_distinct(self):
        self.assertEqual(len({digest(data) for data in self.assets.values()}), 32)

    def test_only_the_selected_payloads_change(self):
        for mask in range(1, 32):
            with self.subTest(mask=mask):
                after = by_identity(self.assets[mask])
                self.assertEqual(set(after), set(self.stock))
                changed = {(r.subgraph, r.instance, r.parameter) for key, r in after.items()
                           if r.payload != self.stock[key].payload}
                allowed = set().union(*(owners for bit, owners in ALLOWED.items() if mask & bit))
                self.assertEqual(changed, allowed)

    def test_changed_values(self):
        def payloads(mask, owner):
            return [(self.stock[k].payload, r.payload) for k, r in by_identity(self.assets[mask]).items()
                    if (r.subgraph, r.instance, r.parameter) == owner]
        # Media level: the Gain value -3.5 dB (0x1563, Q13) becomes 0 dB, and the Primary pregain
        # -6.02 dB (0x04020c4a, Q27) becomes 0 dB. Only that word changes.
        for before, after in payloads(16, (0xb0000008, 0x49f9, GAIN)):
            self.assertIn(struct.pack('<I', 0x1563), before)
            self.assertEqual(after, before.replace(struct.pack('<I', 0x1563), struct.pack('<I', 0x2000)))
        for before, after in payloads(16, (0xb0000025, 0x40e6, PREGAIN)):
            self.assertEqual(before.count(struct.pack('<I', 0x04020c4a)), 1)
            self.assertEqual(after, before.replace(struct.pack('<I', 0x04020c4a), struct.pack('<I', 0x08000000)))
        # Primary bass cut: the factory high-pass stage becomes the unity stage (b0 = 1.0 in Q30).
        stage = struct.pack('<5i', 1039795409, -2069966534, 1030215460, -2068589990, 997645590)
        unity = struct.pack('<5i', 1 << 30, 0, 0, 0, 0)
        for before, after in payloads(8, (0xb0000025, 0x40e6, FILTER)):
            self.assertEqual(before.count(stage), 1)
            self.assertEqual(after, before.replace(stage, unity))
        # Expanders: only 16-bit words that were expander slopes change, and they become 0.
        for bit, owners in ((1, ALLOWED[1]), (2, ALLOWED[2]), (4, ALLOWED[4])):
            for owner in owners:
                pairs = payloads(bit, owner)
                self.assertTrue(pairs, owner)
                for before, after in pairs:
                    self.assertEqual(len(before), len(after))
                    diffs = [i for i in range(0, len(before), 2) if before[i:i + 2] != after[i:i + 2]]
                    self.assertTrue(diffs, owner)
                    for i in diffs:
                        self.assertLess(struct.unpack_from('<h', before, i)[0], 0, (owner, i))
                        self.assertEqual(after[i:i + 2], b'\0\0', (owner, i))

    def test_enables_are_never_changed(self):
        for mask in (1, 2, 4, 8, 16, 31):
            after = by_identity(self.assets[mask])
            for key, row in after.items():
                if row.parameter == ENABLE:
                    self.assertEqual(row.payload, self.stock[key].payload)

    def test_wrong_source_is_rejected(self):
        broken = bytearray(self.source)
        broken[-1] ^= 1
        with self.assertRaises(Exception):
            fit.validate_source(bytes(broken))


if __name__ == '__main__':
    unittest.main()
