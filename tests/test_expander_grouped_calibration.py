"""All8 combinations of the fixed-firmware speaker calibration overlay.

Independent byte accounting complements full semantic reference validation.
These tests never access a device or run Android code.
"""
from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import patch_mbdrc_expander_groups as grouped
import patch_mbdrc_expander as legacy

SOURCE = ROOT / 'diagnostics/precision-test/QRD_DVT_acdb_cal.acdb'
ASSETS = ROOT / 'app/src/main/assets/payload/config'
# Separate fixed layout evidence, not computed using generator transform helpers.
GROUP_POOLS = {1: (0x222d68, 0x222dec), 2: (0x226c28, 0x226774), 4: (0x22710c, 0x227580)}
OWNER_BITS = {(0xb0000025, 0x40cc): 1, (0xb000004c, 0x42f5): 2,
              (0xb000004d, 0x42f9): 2, (0xb0000008, 0x4017): 4}


def independent_expected(stock, mask):
    out = bytearray(stock)
    for bit, pools in GROUP_POOLS.items():
        if not mask & bit:
            continue
        offsets = (80,) if bit == 1 else tuple(116 + 56 * i for i in range(10))
        for pool in pools:
            for relative in offsets:
                absolute = 0x34116 + pool + 4 + relative
                out[absolute:absolute + 2] = b'\0\0'
    if mask & 5:
        clone = bytearray(stock[0x1318ce:0x1318ce + 128])
        clone[80:82] = b'\0\0'
        if mask & 1:
            struct.pack_into('<I', out, 0x1a5d2, 0x227e2c)
        if mask & 4:
            struct.pack_into('<I', out, 0x196fe, 0x227e2c)
        struct.pack_into('<I', out, 8, len(stock) - 12 + 132)
        struct.pack_into('<I', out, 0x34112, 0x227e2c + 132)
        out[0x25bf42:0x25bf42] = struct.pack('<I', 128) + clone
    return bytes(out)


class GroupedExpanderCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = SOURCE.read_bytes()
        cls.before = legacy.Acdb(cls.stock)
        cls.refs = cls.before.calibrations()
        cls.variants = {mask: grouped.make_variant(cls.stock, mask) for mask in range(8)}
        cls.after = {mask: legacy.Acdb(data) for mask, (data, _) in cls.variants.items()}

    def test_all8_variants_match_independent_physical_byte_construction(self):
        for mask, (output, _) in self.variants.items():
            with self.subTest(mask=mask):
                self.assertEqual(output, independent_expected(self.stock, mask))
                self.assertEqual(len(output), len(self.stock) + (132 if mask & 5 else 0))
                self.assertEqual(legacy.sha256(output), grouped.EXPECTED_OUTPUT_SHA256[mask])
        self.assertEqual(self.variants[0][0], self.stock)
        self.assertEqual(self.variants[1][0], legacy.make_patch(self.stock)[0])

    def test_all11965_references_preserved_or_only_selected_first_slopes_change(self):
        self.assertEqual(len(self.refs), 11965)
        counts = [0, 17, 2, 19, 17, 34, 19, 36]
        for mask, after in self.after.items():
            changed_rows = 0
            new_refs = after.calibrations()
            self.assertEqual(len(new_refs), len(self.refs))
            for old, new in zip(self.refs, new_refs):
                self.assertEqual(old.identity(), new.identity())
                chosen = old.parameter == 0x08001028 and bool(OWNER_BITS.get((old.subgraph, old.instance), 0) & mask)
                if not chosen:
                    self.assertEqual(new.payload, old.payload, (mask, old.identity()))
                    self.assertEqual(new.pool_offset, old.pool_offset)
                    continue
                changed_rows += 1
                bands = struct.unpack_from('<I', old.payload)[0]
                offsets = [80] if bands == 1 else [116 + 56 * i for i in range(10)]
                allowed = {i for off in offsets for i in (off, off + 1)}
                self.assertEqual(len(old.payload), len(new.payload))
                for i, (a, b) in enumerate(zip(old.payload, new.payload)):
                    if i not in allowed:
                        self.assertEqual(a, b, (mask, old.identity(), i))
                for off in offsets:
                    self.assertEqual(struct.unpack_from('<h', new.payload, off)[0], 0)
                    self.assertEqual(old.payload[off + 12:off + 16], new.payload[off + 12:off + 16]) # floor
                self.assertEqual(struct.unpack_from('<I', new.payload, 4)[0], 1) # limiter remains on
            self.assertEqual(changed_rows, counts[mask])

    def test_shared_default_keeps_nonselected_media_ll_and_other_owner_isolated(self):
        original = self.before.pool(0xfd7b4)[1]
        for mask, after in self.after.items():
            self.assertEqual(after.pool(0xfd7b4)[1], original)
            rows = [r for r in after.calibrations() if r.parameter == 0x08001028 and not r.keys and
                    (r.subgraph, r.instance) in {(0xb0000025, 0x40cc), (0xb0000008, 0x4017), (0xb0000094, 0x42ea)}]
            self.assertEqual(len(rows), 3)
            for row in rows:
                bit = OWNER_BITS.get((row.subgraph, row.instance), 0)
                self.assertEqual(row.pool_offset, 0x227e2c if bit & mask else 0xfd7b4)
                self.assertEqual(row.payload[:80] + row.payload[82:], original[:80] + original[82:])
            self.assertEqual(after.chunks['POOL'][1], 0x227e2c + (132 if mask & 5 else 0))
            self.assertEqual(self.variants[mask][1]['default_clone_bytes'], 132 if mask & 5 else 0)

    def test_center_records_and_all_nonfirst_channel_bytes_unchanged(self):
        for mask, after in self.after.items():
            for pool, start in [(0x222dec, 128), (0x227580, 1136)]:
                original = self.before.pool(pool)[1]
                new = after.pool(pool)[1]
                self.assertEqual(struct.unpack_from('<II', original, start), (8, 0))
                self.assertEqual(original[start:], new[start:], (mask, hex(pool)))

    def test_all_graphs_modules_connections_tags_and_following_chunks_unchanged(self):
        self.assertEqual(len(self.before.graphs()), 694)
        for mask, after in self.after.items():
            self.assertEqual(after.graphs(), self.before.graphs())
            self.assertEqual(after.tagged_modules(), self.before.tagged_modules())
            self.assertEqual(list(after.chunks), list(self.before.chunks))
            for tag in self.before.chunks:
                if tag not in ('CDDO', 'POOL'):
                    self.assertEqual(after.chunk_bytes(tag), self.before.chunk_bytes(tag), (mask, tag))
            self.assertEqual(self.variants[mask][0][0x25bf42 + (132 if mask & 5 else 0):], self.stock[0x25bf42:])

    def test_selected_payloads_match_successful_live_ll_ull_candidates(self):
        ll = (ROOT / 'diagnostics/precision-test/retroarch-ll-observed128-slope-zero-candidate.bin').read_bytes()
        ull = (ROOT / 'diagnostics/precision-test/gamenative-ull-expander-candidate.bin').read_bytes()
        self.assertEqual(legacy.sha256(ll), '02bf781e207363893a0fabd80a2cef67e7de6b44a7cb7be2c759feb2a6bf4488')
        self.assertEqual(legacy.sha256(ull), 'ee90df67f2b632b2ab0a9ce58b1040c5f1e1518e3c72614c5c5ed97415c15131')
        for mask, after in self.after.items():
            self.assertEqual(after.pool(0x222d68)[1], ll if mask & 1 else self.before.pool(0x222d68)[1])
            self.assertEqual(after.pool(0x226c28)[1], ull if mask & 2 else self.before.pool(0x226c28)[1])

    def test_packaged_assets_manifest_and_hash_list_agree_for_all_masks(self):
        manifest = json.loads((ASSETS / 'expander-variants.json').read_text())
        self.assertEqual(manifest['mask_bits'], {'ll': 1, 'ull': 2, 'media': 4})
        self.assertEqual(manifest['source'], {'sha256': legacy.SOURCE_SHA256, 'size': legacy.SOURCE_SIZE})
        self.assertEqual(manifest['legacy_narrow_sha256'], legacy.OUTPUT_SHA256)
        hash_lines = {}
        for line in (ASSETS / 'expander-variants.sha256').read_text().splitlines():
            digest, name = line.split()
            hash_lines[name] = digest
        self.assertEqual(len(hash_lines), 7)
        for mask, (output, _) in self.variants.items():
            item = manifest['variants'][str(mask)]
            self.assertEqual(item['sha256'], legacy.sha256(output))
            self.assertEqual(item['size'], len(output))
            if mask:
                self.assertEqual(item['asset'], f'QRD_DVT_acdb_cal.expander_{mask}.acdb')
                self.assertEqual((ASSETS / item['asset']).read_bytes(), output)
                self.assertEqual(hash_lines[item['asset']], item['sha256'])
            else:
                self.assertIsNone(item['asset'])
        self.assertEqual((ASSETS / 'QRD_DVT_acdb_cal.expander_off.acdb').read_bytes(), self.variants[1][0])

    def test_generation_reproducible_and_failure_has_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); out = tmp / 'out'; manifest_path = out / 'manifest.json'
            manifest = grouped.generate(self.stock, out, manifest_path)
            self.assertEqual(manifest, json.loads((ASSETS / 'expander-variants.json').read_text()))
            for mask in range(1, 8):
                self.assertEqual((out / manifest['variants'][str(mask)]['asset']).read_bytes(), self.variants[mask][0])
            for bad in [b'ACDB', self.stock[:-1], self.variants[1][0], self.stock[:-1] + bytes([self.stock[-1] ^ 1])]:
                with self.assertRaisesRegex(ValueError, 'Unsupported source'):
                    grouped.generate(bad, tmp / 'must-not-exist', tmp / 'must-not-exist' / 'report.json')
            self.assertFalse((tmp / 'must-not-exist').exists())
            with self.assertRaisesRegex(ValueError, 'Manifest must not overwrite'):
                grouped.generate(self.stock, tmp / 'overlap', tmp / 'overlap' / 'QRD_DVT_acdb_cal.expander_1.acdb')
            self.assertFalse((tmp / 'overlap').exists())

    def test_bad_masks_and_cli_unknown_source_reject(self):
        for mask in [-1, 8, True, 1.0, '1']:
            with self.subTest(mask=mask), self.assertRaisesRegex(ValueError, 'Mask must'):
                grouped.make_variant(self.stock, mask)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); unknown = tmp / 'unknown.acdb'; unknown.write_bytes(b'unknown')
            result = subprocess.run([sys.executable, str(ROOT / 'tools/patch_mbdrc_expander_groups.py'),
                                     str(unknown), '--output-dir', str(tmp / 'out'),
                                     '--manifest', str(tmp / 'out' / 'manifest.json')], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Unsupported source', result.stderr)
            self.assertFalse((tmp / 'out').exists())


if __name__ == '__main__': unittest.main()
