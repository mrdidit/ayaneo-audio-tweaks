"""0303-specific assets: firmware isolation and independent byte accounting."""
from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import patch_mbdrc_expander as parser
import patch_mbdrc_expander_0303 as current

SOURCE_DIR = ROOT / 'diagnostics/firmware/20260303/compatibility-20261121-1930/vendor'
SOURCE = SOURCE_DIR / 'QRD_DVT_acdb_cal.acdb'
ASSETS = ROOT / 'app/src/main/assets/payload/config/0303'
OWNER_BITS = {(0xb0000025, 0x40cc): 1, (0xb000004c, 0x42f5): 2,
              (0xb000004d, 0x42f9): 2, (0xb0000008, 0x4017): 4}


def independent_expected(source, mask):
    out = bytearray(source)
    pools = {1: (0x222afc, 0x222b80), 2: (0x226508, 0x2269bc), 4: (0x226ea0, 0x227314)}
    for bit, offsets in pools.items():
        if mask & bit:
            for pool in offsets:
                for offset in ([80] if bit == 1 else [116 + 56 * i for i in range(10)]):
                    absolute = 0x33eca + pool + 4 + offset
                    out[absolute:absolute + 2] = b'\0\0'
    if mask & 5:
        clone = bytearray(source[0x131682:0x131682 + 128])
        clone[80:82] = b'\0\0'
        if mask & 1:
            struct.pack_into('<I', out, 0x1a466, 0x227d00)
        if mask & 4:
            struct.pack_into('<I', out, 0x1971a, 0x227d00)
        struct.pack_into('<I', out, 8, len(source) - 12 + 132)
        struct.pack_into('<I', out, 0x33ec6, 0x227d00 + 132)
        out[0x25bbca:0x25bbca] = struct.pack('<I', 128) + clone
    return bytes(out)


def graph_pool_records(db):
    data = db.chunk_bytes('GKVL'); pos = 0; rows = []
    while pos < len(data):
        nk, nr = struct.unpack_from('<II', data, pos); pos += 8
        for _ in range(nr):
            fields = struct.unpack_from('<' + 'I' * (nk + 2), data, pos)
            pos += 4 * (nk + 2)
            rows.append((fields[:-2], db.pool(fields[-2])[1], db.pool(fields[-1])[1]))
    assert pos == len(data)
    return rows


class Firmware0303CalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_bytes()
        cls.before = parser.Acdb(cls.source)
        cls.refs = cls.before.calibrations()
        cls.variants = {mask: current.make_variant(cls.source, mask) for mask in range(8)}
        cls.after = {mask: parser.Acdb(data) for mask, (data, _) in cls.variants.items()}
        cls.stock0708 = (ROOT / 'diagnostics/precision-test/QRD_DVT_acdb_cal.acdb').read_bytes()

    def test_all8_candidates_match_independent_byte_construction_and_reviewed_hashes(self):
        audit = json.loads((ROOT / 'diagnostics/firmware/20260303/acdb-assessment.json').read_text())
        for mask, (data, report) in self.variants.items():
            with self.subTest(mask=mask):
                self.assertEqual(data, independent_expected(self.source, mask))
                self.assertEqual(parser.sha256(data), audit['candidate_variants'][mask]['sha256'])
                self.assertEqual(parser.sha256(data), current.EXPECTED_OUTPUT_SHA256[mask])
                self.assertEqual(len(data), 2667130 + (132 if mask & 5 else 0))
                self.assertEqual(report['target_config_rows'], [0, 17, 2, 19, 17, 34, 19, 36][mask])

    def test_all11965_references_preserve_every_unselected_and_non_slope_byte(self):
        self.assertEqual(len(self.refs), 11965)
        for mask, after in self.after.items():
            newrefs = after.calibrations()
            self.assertEqual(len(newrefs), len(self.refs))
            for old, new in zip(self.refs, newrefs):
                self.assertEqual(old.identity(), new.identity())
                chosen = old.parameter == 0x08001028 and bool(OWNER_BITS.get((old.subgraph, old.instance), 0) & mask)
                if not chosen:
                    self.assertEqual(old.payload, new.payload, (mask, old.identity()))
                    self.assertEqual(old.pool_offset, new.pool_offset)
                    continue
                bands = struct.unpack_from('<I', old.payload)[0]
                offsets = [80] if bands == 1 else [116 + 56 * i for i in range(10)]
                expected = bytearray(old.payload)
                for off in offsets:
                    expected[off:off + 2] = b'\0\0'
                self.assertEqual(new.payload, bytes(expected))
                self.assertEqual(struct.unpack_from('<I', new.payload, 4)[0], 1)

    def test_shared_default_and_secondary_channels_are_preserved(self):
        original = self.before.pool(0xfd7b4)[1]
        for mask, after in self.after.items():
            self.assertEqual(after.pool(0xfd7b4)[1], original)
            defaults = [r for r in after.calibrations() if not r.keys and r.parameter == 0x08001028 and
                        (r.subgraph, r.instance) in {*OWNER_BITS, (0xb0000094, 0x42ea)}]
            self.assertEqual(len(defaults), 5)
            for row in defaults:
                if row.subgraph in (0xb0000025, 0xb0000008, 0xb0000094):
                    bit = OWNER_BITS.get((row.subgraph, row.instance), 0)
                    self.assertEqual(row.pool_offset, 0x227d00 if mask & bit else 0xfd7b4)
            for pool, secondary in ((0x222b80, 128), (0x227314, 1136)):
                self.assertEqual(self.before.pool(pool)[1][secondary:], after.pool(pool)[1][secondary:])
                self.assertEqual(struct.unpack_from('<II', after.pool(pool)[1], secondary), (8, 0))

    def test_all_graphs_properties_modules_connections_and_following_chunks_preserved(self):
        self.assertEqual(len(self.before.graphs()), 694)
        for mask, after in self.after.items():
            self.assertEqual(after.graphs(), self.before.graphs())
            self.assertEqual(graph_pool_records(after), graph_pool_records(self.before))
            self.assertEqual(after.tagged_modules(), self.before.tagged_modules())
            self.assertEqual(list(after.chunks), list(self.before.chunks))
            for tag in self.before.chunks:
                if tag not in ('CDDO', 'POOL'):
                    self.assertEqual(after.chunk_bytes(tag), self.before.chunk_bytes(tag), (mask, tag))
            self.assertEqual(self.variants[mask][0][0x25bbca + (132 if mask & 5 else 0):], self.source[0x25bbca:])

    def test_newer_gain_and_ramp_calibration_is_retained_in_every_variant(self):
        key = lambda r: (r.subgraph, r.instance, r.parameter, r.keys)
        old = {key(r): r for r in parser.Acdb(self.stock0708).calibrations()}
        changed = [r for r in self.refs if old[key(r)].payload != r.payload]
        self.assertEqual(len(changed), 144)
        self.assertEqual({r.parameter for r in changed}, {0x08001037, 0x08001038, 0x0800103d})
        for after in self.after.values():
            rows = {key(r): r for r in after.calibrations()}
            for row in changed:
                self.assertEqual(row.payload, rows[key(row)].payload)

    def test_manifest_and_all_packaged_variants_match_generation(self):
        manifest = json.loads((ASSETS / 'expander-variants.json').read_text())
        self.assertEqual(manifest['source'], {'firmware': '01.00_20260303_private_user',
                                             'sha256': current.SOURCE_SHA256, 'size': 2667130})
        hashes = dict(line.split()[::-1] for line in (ASSETS / 'expander-variants.sha256').read_text().splitlines())
        self.assertEqual(len(hashes), 7)
        for mask, (data, report) in self.variants.items():
            item = manifest['variants'][str(mask)]
            self.assertEqual(item['sha256'], parser.sha256(data))
            if mask:
                self.assertEqual((ASSETS / item['asset']).read_bytes(), data)
                self.assertEqual(hashes[item['asset']], parser.sha256(data))
            else:
                self.assertIsNone(item['asset'])
        self.assertFalse((ASSETS / 'QRD_DVT_acdb_cal.acdb').exists())
        self.assertFalse(any('mixer' in p.name or 'audio_policy_volumes' in p.name for p in ASSETS.iterdir()))

    def test_rejects_0708_unknown_corrupt_patched_and_bad_masks_without_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'output'
            for source in (self.stock0708, b'ACDB', self.source[:-1], self.variants[1][0],
                           self.source[:-1] + bytes([self.source[-1] ^ 1])):
                with self.assertRaisesRegex(ValueError, 'Unsupported source'):
                    current.generate(source, out, out / 'manifest.json')
                self.assertFalse(out.exists())
        for mask in (-1, 8, True, 1.0, '1'):
            with self.assertRaisesRegex(ValueError, 'Mask must'):
                current.make_variant(self.source, mask)

    def test_cli_regenerates_acdb_and_xml_byte_identically(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'output'
            result = subprocess.run([sys.executable, str(ROOT / 'tools/patch_mbdrc_expander_0303.py'),
                                     str(SOURCE), '--output-dir', str(out), '--manifest', str(out / 'expander-variants.json'),
                                     '--xml-source-dir', str(SOURCE_DIR)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            # Optional factory DSP variants are generated separately. Keep the
            # exact inventory assertion for this legacy generator's products.
            factory_assets = {f'QRD_DVT_acdb_cal.expander_{mask}.acdb' for mask in range(8, 33)}  # 32: the stock file with the ULL open-level bytes (0.8.1)
            factory_assets |= {'factory-dsp-variants.json', 'factory-dsp-variants.sha256'}
            self.assertEqual({p.name for p in ASSETS.iterdir()} - factory_assets,
                             {p.name for p in out.iterdir()})
            self.assertEqual({p.name for p in ASSETS.iterdir()} & factory_assets, factory_assets)
            for p in out.iterdir():
                self.assertEqual((ASSETS / p.name).read_bytes(), p.read_bytes(), p.name)


class Firmware0303PolicyTests(unittest.TestCase):
    def test_primary_format_is_the_only_policy_change(self):
        original = (SOURCE_DIR / 'audio_policy_configuration.xml').read_bytes()
        tables = (SOURCE_DIR / 'default_volume_tables.xml').read_bytes()
        assets = current.make_policy_assets(tables, original)
        self.assertEqual(assets['default_volume_tables.xml'], tables)
        self.assertEqual(assets['audio_policy_configuration.original.xml'], original)
        changed = assets['audio_policy_configuration.pcm8_24.xml']
        before = ET.fromstring(original); after = ET.fromstring(changed)
        primary = after.findall(".//mixPort[@name='primary output']/profile")
        self.assertEqual(len(primary), 1)
        self.assertEqual(primary[0].get('format'), 'AUDIO_FORMAT_PCM_8_24_BIT')
        primary[0].set('format', 'AUDIO_FORMAT_PCM_16_BIT')
        self.assertEqual(ET.tostring(after), ET.tostring(before))
        self.assertEqual(len(changed), len(original) + 2)
        for name, data in assets.items():
            self.assertEqual((ASSETS / name).read_bytes(), data)
        stock0708 = ROOT / 'app/src/main/assets/payload/config'
        self.assertNotEqual(original, (stock0708 / 'audio_policy_configuration.original.xml').read_bytes())
        self.assertNotEqual(tables, (stock0708 / 'default_volume_tables.xml').read_bytes())

    def test_wrong_xml_sources_rejected_before_any_cli_output(self):
        original = (SOURCE_DIR / 'audio_policy_configuration.xml').read_bytes()
        tables = (SOURCE_DIR / 'default_volume_tables.xml').read_bytes()
        with self.assertRaisesRegex(ValueError, 'Unsupported 0303 default volume'):
            current.make_policy_assets(tables + b'\n', original)
        with self.assertRaisesRegex(ValueError, 'Unsupported 0303 audio policy'):
            current.make_policy_assets(tables, original + b'\n')
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); inputs = tmp / 'vendor'; inputs.mkdir(); out = tmp / 'output'
            (inputs / 'default_volume_tables.xml').write_bytes(tables)
            (inputs / 'audio_policy_configuration.xml').write_bytes(original + b'\n')
            result = subprocess.run([sys.executable, str(ROOT / 'tools/patch_mbdrc_expander_0303.py'),
                                     str(SOURCE), '--output-dir', str(out), '--manifest', str(out / 'manifest.json'),
                                     '--xml-source-dir', str(inputs)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Unsupported 0303 audio policy', result.stderr)
            self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
