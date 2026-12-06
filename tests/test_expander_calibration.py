"""Offline, fixed-fixture tests for the narrowly scoped ACDB patch.

Run: python3 -m unittest discover -s tests -p test_expander_calibration.py -v
No device is accessed; the stock calibration is the saved diagnostic fixture.
"""
import importlib.util
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('patch_mbdrc_expander', ROOT / 'tools/patch_mbdrc_expander.py')
PATCH = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = PATCH
SPEC.loader.exec_module(PATCH)
SOURCE = ROOT / 'diagnostics/precision-test/QRD_DVT_acdb_cal.acdb'


class ExpanderCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = SOURCE.read_bytes()
        cls.output, cls.manifest = PATCH.make_patch(cls.stock)
        cls.before = PATCH.Acdb(cls.stock)
        cls.after = PATCH.Acdb(cls.output)

    def test_fixed_output_is_reproducible(self):
        repeated, report = PATCH.make_patch(self.stock)
        self.assertEqual(repeated, self.output)
        self.assertEqual(report, self.manifest)
        self.assertEqual(PATCH.sha256(self.output),
                         'bdd200d0edff928c075122b02bc8ecf296c7e0adcb6824e24fcbf8660ba1d43a')
        self.assertEqual(len(self.output), len(self.stock) + 132)

    def test_every_parameter_preserved_except_target_first_channel_slope(self):
        old_refs = self.before.calibrations()
        new_refs = self.after.calibrations()
        self.assertEqual(len(old_refs), 11965)
        self.assertEqual(len(new_refs), len(old_refs))
        changed_rows = []
        for old, new in zip(old_refs, new_refs):
            self.assertEqual(old.identity(), new.identity())
            if old.is_target():
                changed_rows.append(old)
                self.assertEqual(struct.unpack_from('<h', new.payload, 80)[0], 0)
                self.assertEqual(old.payload[:80], new.payload[:80])
                self.assertEqual(old.payload[82:], new.payload[82:])
                self.assertEqual(struct.unpack_from('<I', new.payload, 4)[0], 1)  # limiter
                self.assertEqual(struct.unpack_from('<h', new.payload, 68)[0], 1)  # DRC
            else:
                self.assertEqual(old.payload, new.payload)
                self.assertEqual(old.pool_offset, new.pool_offset)
        self.assertEqual(len(changed_rows), 17)
        self.assertEqual({r.keys for r in changed_rows},
                         {()} | {((PATCH.GAIN_KEY, n),) for n in range(16)})

    def test_shared_default_is_cloned_and_other_owners_keep_original(self):
        old_default = self.before.pool(PATCH.DEFAULT_POOL)[1]
        self.assertEqual(self.after.pool(PATCH.DEFAULT_POOL)[1], old_default)
        original_owners = [r for r in self.after.calibrations() if r.pool_offset == PATCH.DEFAULT_POOL]
        self.assertEqual({(r.subgraph, r.instance) for r in original_owners},
                         {(0xb0000008, 0x4017), (0xb0000094, 0x42ea)})
        default = next(r for r in self.after.calibrations() if r.is_target() and not r.keys)
        self.assertEqual(default.pool_offset, self.before.chunks['POOL'][1])
        self.assertEqual(default.payload[:80] + default.payload[82:],
                         old_default[:80] + old_default[82:])
        self.assertEqual(struct.unpack_from('<i', default.payload, 92)[0], -50331648)

    def test_gain_lr_floor_and_secondary_channel_are_unchanged(self):
        old = self.before.pool(PATCH.GAIN_OTHER_POOL)[1]
        new = self.after.pool(PATCH.GAIN_OTHER_POOL)[1]
        self.assertEqual(len(new), 232)
        self.assertEqual(old[128:], new[128:])
        self.assertEqual(struct.unpack_from('<II', new, 128), (8, 0))
        self.assertEqual(struct.unpack_from('<i', new, 92)[0], -83886080)
        live_candidate = (ROOT / 'diagnostics/precision-test/mbdrc-expander-neutral-candidate.bin').read_bytes()
        self.assertEqual(self.after.pool(PATCH.GAIN0_POOL)[1], live_candidate)

    def test_chunk_chain_and_independent_byte_accounting(self):
        # Rebuild the expected edits without calling the patcher's neutral/graph helpers.
        expected = bytearray(self.stock)
        struct.pack_into('<I', expected, 8, len(self.stock) - 12 + 132)
        struct.pack_into('<I', expected, 0x34112, 0x227e2c + 132)
        struct.pack_into('<I', expected, 0x1a5d2, 0x227e2c)
        expected[0x256e82 + 80:0x256e82 + 82] = b'\0\0'
        expected[0x256f06 + 80:0x256f06 + 82] = b'\0\0'
        clone = bytearray(self.stock[0x1318ce:0x1318ce + 128])
        clone[80:82] = b'\0\0'
        expected[0x25bf42:0x25bf42] = struct.pack('<I', 128) + clone
        self.assertEqual(self.output, bytes(expected))
        self.assertEqual(list(self.before.chunks), list(self.after.chunks))
        for tag in self.before.chunks:
            if tag not in ('CDDO', 'POOL'):
                self.assertEqual(self.before.chunk_bytes(tag), self.after.chunk_bytes(tag), tag)
        self.assertEqual(self.output[0x25bf42 + 132:], self.stock[0x25bf42:])

    def test_target_graph_scope_and_all_sharing_occurrences(self):
        self.assertEqual(self.before.graphs(), self.after.graphs())
        self.assertEqual(len(self.before.graphs()), 694)
        targets = [dict(k) for k, sg in self.before.graphs() if PATCH.TARGET_SG in sg]
        self.assertEqual(len(targets), 3)
        self.assertTrue(all(k[0xa2000000] == 0xa2000001 and k[0xac000000] == 0xac000002 for k in targets))
        self.assertEqual({(k[0xa1000000], k[0xab000000]) for k in targets},
                         {(0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1)})
        for pool_offset, expected_slots in PATCH.EXPECTED_SLOTS.items():
            self.assertEqual(PATCH.offset_occurrences(self.stock, pool_offset), expected_slots)

    def test_unknown_modified_truncated_and_already_patched_sources_fail(self):
        changed = bytearray(self.stock)
        changed[-1] ^= 1
        for candidate in (bytes(changed), self.stock[:-1], self.output, b'ACDB'):
            with self.subTest(size=len(candidate)):
                with self.assertRaisesRegex(ValueError, 'Unsupported source'):
                    PATCH.make_patch(candidate)

    def test_cli_failure_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            source = directory / 'unknown.acdb'
            output = directory / 'output.acdb'
            manifest = directory / 'report.json'
            source.write_bytes(b'unknown calibration')
            result = subprocess.run([sys.executable, str(ROOT / 'tools/patch_mbdrc_expander.py'),
                                     str(source), str(output), '--manifest', str(manifest)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Unsupported source', result.stderr)
            self.assertFalse(output.exists())
            self.assertFalse(manifest.exists())


if __name__ == '__main__':
    unittest.main()
