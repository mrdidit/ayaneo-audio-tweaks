"""EVO-specific expander assets: independent L/R coverage and byte accounting."""
from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import patch_mbdrc_expander as parser
import patch_mbdrc_expander_evo as current

SOURCE = ROOT / 'EVO/vendor/QRD_DVT_acdb_cal.acdb'
ASSETS = ROOT / 'app/src/main/assets/payload/config/evo0708'
OWNER_BITS = {(0xb0000025, 0x40cc): 1, (0xb000004c, 0x4310): 2,
              (0xb000004d, 0x4313): 2, (0xb0000008, 0x4017): 4,
              (0xb000009a, 0x42f8): 4, (0xb000009c, 0x4304): 4}


def independent_expected(source, mask):
    """Fixed offsets decoded during the separate assessment, no generator helpers."""
    out = bytearray(source)
    changes = []
    if mask & 1:
        changes += [(pool, (80,)) for pool in (0x1c5b48, 0x1c5bcc)]
    if mask & 2:
        changes += [(pool, tuple(116 + 56 * i for i in range(10)))
                    for pool in (0x229214, 0x229688)]
    if mask & 4:
        changes += [(pool, (80, 184)) for pool in (0x1c54d0, 0x1c55bc, 0x1c5908, 0x1c59f4)]
        changes += [(pool, tuple(start + 56 * i for start in (116, 1192) for i in range(10)))
                    for pool in (0x224544, 0x224df0)]
    for pool, offsets in changes:
        for offset in offsets:
            absolute = 0x34bce + pool + 4 + offset
            out[absolute:absolute + 2] = b'\0\0'
    if mask & 5:
        clone = bytearray(source[0x120716:0x120716 + 128])
        clone[80:82] = b'\0\0'
        if mask & 1:
            struct.pack_into('<I', out, 0x1abb2, 0x22a7cc)
        if mask & 4:
            for pointer in (0x19cce, 0x1c5b2, 0x1c66e):
                struct.pack_into('<I', out, pointer, 0x22a7cc)
        struct.pack_into('<I', out, 8, len(source) - 12 + 132)
        struct.pack_into('<I', out, 0x34bca, 0x22a7cc + 132)
        out[0x25f39a:0x25f39a] = struct.pack('<I', 128) + clone
    return bytes(out)


def independent_slope_offsets(row):
    if not row.keys and row.subgraph not in (0xb000004c, 0xb000004d):
        return [80]  # Selected owner's shared wildcard, copied before editing.
    if row.subgraph == 0xb0000025:
        return [80]
    if row.subgraph in (0xb000004c, 0xb000004d):
        return [116 + 56 * i for i in range(10)]
    if row.subgraph == 0xb0000008:
        return [start + 56 * i for start in (116, 1192) for i in range(10)]
    return [80, 184]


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


class EvoCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_bytes()
        cls.before = parser.Acdb(cls.source)
        cls.refs = cls.before.calibrations()
        cls.variants = {mask: current.make_variant(cls.source, mask) for mask in range(8)}
        cls.after = {mask: parser.Acdb(data) for mask, (data, _) in cls.variants.items()}

    def test_all8_variants_match_independent_construction_and_prior_assessment(self):
        audit = json.loads((ROOT / 'diagnostics/devices/pocket-evo-analysis/acdb-assessment.json').read_text())
        for mask, (data, report) in self.variants.items():
            with self.subTest(mask=mask):
                self.assertEqual(data, independent_expected(self.source, mask))
                self.assertEqual(parser.sha256(data), audit['offline_candidates'][mask]['sha256'])
                self.assertEqual(parser.sha256(data), current.EXPECTED_OUTPUT_SHA256[mask])
                self.assertEqual(len(data), 2681418 + (132 if mask & 5 else 0))
                self.assertEqual(report['target_config_rows'], [0, 17, 2, 19, 51, 68, 53, 70][mask])

    def test_all12155_references_preserve_unselected_and_every_non_slope_byte(self):
        self.assertEqual(len(self.refs), 12155)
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
                expected = bytearray(old.payload)
                for off in independent_slope_offsets(old):
                    expected[off:off + 2] = b'\0\0'
                self.assertEqual(new.payload, bytes(expected), (mask, old.identity()))
                self.assertEqual(struct.unpack_from('<I', new.payload, 4)[0], 1)

    def test_media_covers_all_three_real_graph_owners_and_both_speakers(self):
        expected_streams = {0xb0000008: {(0xa1000001, 2), (0xa100000f, 1)},
                            0xb000009a: {(0xa100000a, 1)}, 0xb000009c: {(0xa1000001, 1)}}
        for sg, expected in expected_streams.items():
            streams = {(dict(keys)[0xa1000000], dict(keys)[0xab000000])
                       for keys, sgs in self.before.graphs() if sg in sgs}
            self.assertEqual(streams, expected)
        for mask in (4, 5, 6, 7):
            rows = [r for r in self.after[mask].calibrations() if r.parameter == 0x08001028
                    and OWNER_BITS.get((r.subgraph, r.instance)) == 4]
            self.assertEqual(len(rows), 51)
            for row in rows:
                if not row.keys:
                    self.assertEqual(struct.unpack_from('<h', row.payload, 80)[0], 0)
                    continue
                bands = struct.unpack_from('<I', row.payload)[0]
                start = 20 + 4 * bands; stride = 108 * bands - 4
                self.assertEqual(struct.unpack_from('<II', row.payload, start), (2, 0))
                self.assertEqual(struct.unpack_from('<II', row.payload, start + stride), (4, 0))
                for channel in (0, 1):
                    slopes = [struct.unpack_from('<h', row.payload, start + channel * stride + 56 + 56 * i)[0]
                              for i in range(bands)]
                    self.assertEqual(slopes, [0] * bands)

    def test_shared_fallback_clone_never_alters_non_target_owner_or_center(self):
        original = self.before.pool(0xebb44)[1]
        secondary = ((0x1c5bcc, 128), (0x1c55bc, 232), (0x1c59f4, 232), (0x224df0, 2212))
        for mask, after in self.after.items():
            self.assertEqual(after.pool(0xebb44)[1], original)
            defaults = [r for r in after.calibrations() if not r.keys and r.parameter == 0x08001028 and
                        (r.subgraph, r.instance) in {*OWNER_BITS, (0xb0000094, 0x42ea)}]
            self.assertEqual(len(defaults), 7)
            for row in defaults:
                if row.subgraph in (0xb000004c, 0xb000004d):
                    continue
                bit = OWNER_BITS.get((row.subgraph, row.instance), 0)
                self.assertEqual(row.pool_offset, 0x22a7cc if mask & bit else 0xebb44)
            for pool, center in secondary:
                self.assertEqual(self.before.pool(pool)[1][center:], after.pool(pool)[1][center:])
                self.assertEqual(struct.unpack_from('<II', after.pool(pool)[1], center), (8, 0))

    def test_all_graph_properties_modules_connections_and_following_chunks_preserved(self):
        self.assertEqual(len(self.before.graphs()), 694)
        self.assertEqual(len(current.module_inventory(self.before)), 2384)
        for mask, after in self.after.items():
            self.assertEqual(after.graphs(), self.before.graphs())
            self.assertEqual(graph_pool_records(after), graph_pool_records(self.before))
            self.assertEqual(after.tagged_modules(), self.before.tagged_modules())
            self.assertEqual(list(after.chunks), list(self.before.chunks))
            for tag in self.before.chunks:
                if tag not in ('CDDO', 'POOL'):
                    self.assertEqual(after.chunk_bytes(tag), self.before.chunk_bytes(tag), (mask, tag))
            self.assertEqual(self.variants[mask][0][0x25f39a + (132 if mask & 5 else 0):], self.source[0x25f39a:])

    def test_disabled_LL_profiles_and_media_zero_floors_are_never_enabled_or_changed(self):
        enable_refs = [r for r in self.refs if r.parameter == 0x08001026 and (r.subgraph, r.instance) in OWNER_BITS]
        self.assertEqual(len(enable_refs), 70)
        self.assertEqual(sum(r.payload == b'\0\0\0\0' for r in enable_refs), 16)
        for row in enable_refs:
            expected = 0 if row.subgraph == 0xb0000025 and row.keys else 1
            self.assertEqual(struct.unpack('<I', row.payload)[0], expected)
        floor_refs = [r for r in self.refs if r.parameter == 0x08001028 and r.keys and
                      r.subgraph in (0xb000009a, 0xb000009c)]
        self.assertEqual(len(floor_refs), 32)
        for after in self.after.values():
            rows = {r.identity(): r for r in after.calibrations()}
            for old in enable_refs:
                self.assertEqual(rows[old.identity()].payload, old.payload)
            for old in floor_refs:
                for offset in (92, 196):
                    self.assertEqual(struct.unpack_from('<i', old.payload, offset)[0], 0)
                    self.assertEqual(struct.unpack_from('<i', rows[old.identity()].payload, offset)[0], 0)

    def test_manifest_and_all_packaged_variants_match_generation(self):
        manifest = json.loads((ASSETS / 'expander-variants.json').read_text())
        self.assertEqual(manifest['source'], {'model': 'Pocket EVO', 'type': 'AR07',
                                             'firmware': '01.00_20250708_private_user',
                                             'sha256': current.SOURCE_SHA256, 'size': 2681418})
        hashes = dict(line.split()[::-1] for line in (ASSETS / 'expander-variants.sha256').read_text().splitlines())
        self.assertEqual(len(hashes), 7)
        for mask, (data, report) in self.variants.items():
            item = manifest['variants'][str(mask)]
            self.assertEqual(item, {'asset': None if mask == 0 else f'QRD_DVT_acdb_cal.expander_{mask}.acdb', **report})
            if mask:
                self.assertEqual((ASSETS / item['asset']).read_bytes(), data)
                self.assertEqual(hashes[item['asset']], parser.sha256(data))
        self.assertFalse((ASSETS / 'QRD_DVT_acdb_cal.acdb').exists())

    def test_rejects_other_firmware_corrupt_and_patched_sources_without_output(self):
        others = [ROOT / 'diagnostics/precision-test/QRD_DVT_acdb_cal.acdb',
                  ROOT / 'diagnostics/firmware/20260303/compatibility-20261121-1930/vendor/QRD_DVT_acdb_cal.acdb',
                  ROOT / 'diagnostics/devices/pocket-s-mini-20260123/compatibility-20261122-1739/vendor/QRD_DVT_acdb_cal.acdb']
        inputs = [p.read_bytes() for p in others] + [b'ACDB', self.source[:-1], self.variants[1][0],
                  self.source[:-1] + bytes([self.source[-1] ^ 1])]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'output'
            for source in inputs:
                with self.assertRaisesRegex(ValueError, 'Unsupported source'):
                    current.generate(source, out, out / 'manifest.json')
                self.assertFalse(out.exists())
        for mask in (-1, 8, True, 1.0, '1'):
            with self.assertRaisesRegex(ValueError, 'Mask must'):
                current.make_variant(self.source, mask)

    def test_cli_regenerates_assets_byte_identically(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'output'
            result = subprocess.run([sys.executable, str(ROOT / 'tools/patch_mbdrc_expander_evo.py'),
                                     str(SOURCE), '--output-dir', str(out), '--manifest', str(out / 'expander-variants.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            names = {f'QRD_DVT_acdb_cal.expander_{mask}.acdb' for mask in range(1, 8)}
            names.update(('expander-variants.json', 'expander-variants.sha256'))
            self.assertEqual({p.name for p in out.iterdir()}, names)
            for name in names:
                self.assertEqual((ASSETS / name).read_bytes(), (out / name).read_bytes(), name)

    def test_manifest_path_collisions_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'output'
            for name in ('QRD_DVT_acdb_cal.expander_1.acdb', 'expander-variants.sha256'):
                with self.assertRaisesRegex(ValueError, 'Manifest must not overwrite'):
                    current.generate(self.source, out, out / name)
                self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
