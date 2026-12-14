"""Pocket ACE assets: firmware isolation and independent byte accounting."""
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import patch_mbdrc_expander as parser
import patch_mbdrc_expander_ace as current
import patch_mbdrc_expander_evo as evo
import patch_factory_dsp as factory

SOURCE = ROOT / 'diagnostics/pocket-ace-20261212/QRD_DVT_acdb_cal.acdb'
ASSETS = ROOT / 'app/src/main/assets/payload/config/ace0728'
DMG_CONFIG = ROOT / 'app/src/main/assets/payload/config'
POOL_START, POOL_SIZE = 0x34a4a, 0x229118
# Independently decoded: POOL offset -> (band count, speaker records to neutralise, owner bit).
# A centre record (third of three, or second of a 6+8 pair) is never touched.
TARGETS = {0x21d93c: (1, 2, 1),
           0x225704: (10, 1, 2), 0x2263cc: (10, 1, 2),
           0x226d4c: (10, 1, 4), 0x21d6fc: (1, 2, 4), 0x21d7e8: (1, 2, 4),
           0x2283f8: (10, 1, 4), 0x22886c: (10, 1, 4)}
# The wildcard default: one record, five owners, one of them not ours (0xb0000094).
DEFAULT = 0xfd6f8
DEFAULT_SLOTS = {1: (0x1aa66,), 4: (0x19d0a, 0x1c476, 0x1c532)}
FOREIGN_DEFAULT_SLOT = 0x1c306
# Gain step 0 of the low-latency and of the shared media expander: one record, two owners.
STEP0 = 0x2268d8
STEP0_SLOTS = {1: 0x1aad2, 4: 0x19dba}


def slopes(bands, records):
    # 20-byte header and the band list; per record 108*bands-4 bytes with a 44-byte header
    # and 56 bytes per band.
    return [20 + 4 * bands + (108 * bands - 4) * record + 44 + 56 * band + 12
            for record in range(records) for band in range(bands)]


def body(source, pool, size):
    start = POOL_START + pool + 4
    assert struct.unpack_from('<I', source, start - 4)[0] == size
    return bytearray(source[start:start + size])


def independent_expected(source, mask):
    out = bytearray(source)
    for pool, (bands, records, bit) in TARGETS.items():
        if mask & bit:
            for offset in slopes(bands, records):
                absolute = POOL_START + pool + 4 + offset
                out[absolute:absolute + 2] = b'\0\0'
    appended = bytearray()
    if mask & 5:
        clone = body(source, DEFAULT, 128)
        clone[slopes(1, 1)[0]:slopes(1, 1)[0] + 2] = b'\0\0'
        for bit, slots in DEFAULT_SLOTS.items():
            if mask & bit:
                for slot in slots:
                    struct.pack_into('<I', out, slot, POOL_SIZE)
        appended += struct.pack('<I', 128) + clone
    if mask & 5 == 5:
        for offset in slopes(10, 1):
            absolute = POOL_START + STEP0 + 4 + offset
            out[absolute:absolute + 2] = b'\0\0'
    elif mask & 5:
        clone = body(source, STEP0, 1136)
        for offset in slopes(10, 1):
            clone[offset:offset + 2] = b'\0\0'
        struct.pack_into('<I', out, STEP0_SLOTS[mask & 5], POOL_SIZE + len(appended))
        appended += struct.pack('<I', 1136) + clone
    if appended:
        struct.pack_into('<I', out, 8, len(source) - 12 + len(appended))
        struct.pack_into('<I', out, POOL_START - 4, POOL_SIZE + len(appended))
        insertion = POOL_START + POOL_SIZE
        out[insertion:insertion] = appended
    return bytes(out)


class AceCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_bytes()
        cls.assets = {0: cls.source}
        for mask in range(1, 32):
            cls.assets[mask] = (ASSETS / f'QRD_DVT_acdb_cal.expander_{mask}.acdb').read_bytes()

    def test_all8_expander_variants_match_independent_bytes_and_pinned_hashes(self):
        for mask in range(8):
            with self.subTest(mask=mask):
                self.assertEqual(self.assets[mask], independent_expected(self.source, mask))
                self.assertEqual(hashlib.sha256(self.assets[mask]).hexdigest(), current.EXPECTED_OUTPUT_SHA256[mask])
                self.assertEqual(current.make_variant(self.source, mask)[0], self.assets[mask])

    def test_every_unselected_payload_is_unchanged(self):
        before = parser.Acdb(self.source).calibrations()
        self.assertEqual(len(before), 12159)
        for mask in range(1, 8):
            with self.subTest(mask=mask):
                after = parser.Acdb(self.assets[mask]).calibrations()
                self.assertEqual(len(before), len(after))
                for old, new in zip(before, after):
                    self.assertEqual(old.identity(), new.identity())
                    if current.selected(old, mask):
                        self.assertEqual(new.payload, current.neutral(old.payload))
                    else:
                        self.assertEqual(new.payload, old.payload)

    def test_shared_records_keep_their_original_for_the_other_owner(self):
        for mask in range(1, 8):
            with self.subTest(mask=mask):
                data = self.assets[mask]
                # The owner that is not ours always keeps the stock default, at its own slot.
                self.assertEqual(struct.unpack_from('<I', data, FOREIGN_DEFAULT_SLOT)[0], DEFAULT)
                self.assertEqual(body(data, DEFAULT, 128), body(self.source, DEFAULT, 128))
                if mask & 5 in (1, 4):
                    # One of the two step-0 owners is selected: the other reads the stock record.
                    self.assertEqual(body(data, STEP0, 1136), body(self.source, STEP0, 1136))
                    other = STEP0_SLOTS[5 - (mask & 5)]
                    self.assertEqual(struct.unpack_from('<I', data, other)[0], STEP0)
                    self.assertNotEqual(struct.unpack_from('<I', data, STEP0_SLOTS[mask & 5])[0], STEP0)
                else:
                    for slot in STEP0_SLOTS.values():
                        self.assertEqual(struct.unpack_from('<I', data, slot)[0], STEP0)

    def test_ull_owners_are_the_ace_instances(self):
        acdb = parser.Acdb(self.source)
        rows = [r for r in acdb.calibrations() if r.parameter == parser.CONFIG_PID
                and r.subgraph in (0xb000004c, 0xb000004d)]
        self.assertEqual({(r.subgraph, r.instance, r.pointer_offset, r.pool_offset) for r in rows},
                         {(0xb000004c, 0x4312, 0x1b6b2, 0x225704), (0xb000004d, 0x4313, 0x1b6ea, 0x2263cc)})
        # The EVO's and the DMG's ULL expander instances are not expanders in this file.
        inventory = current.module_inventory(acdb)
        self.assertFalse({(m[0], m[3]) for m in inventory if m[2] == 0x07001017}
                         & {(0xb000004c, 0x4310), (0xb000004c, 0x42f5), (0xb000004d, 0x42f9)})

    def test_ll_expander_is_on_at_every_gain_step(self):
        refs = parser.Acdb(self.source).calibrations()
        enables = {r.keys: struct.unpack('<I', r.payload)[0] for r in refs
                   if (r.subgraph, r.instance, r.parameter) == (0xb0000025, 0x40cc, 0x08001026)}
        self.assertEqual(len(enables), 17)
        self.assertEqual(set(enables.values()), {1})

    def test_manifest_and_hash_list_match_the_assets(self):
        manifest = json.loads((ASSETS / 'expander-variants.json').read_text())
        self.assertEqual(manifest['source']['sha256'], current.SOURCE_SHA256)
        self.assertEqual(manifest['source']['firmware'], '01.00_20250728_private_user')
        self.assertEqual((manifest['source']['model'], manifest['source']['type']), ('Pocket ACE', 'AR06'))
        for mask in range(8):
            self.assertEqual(manifest['variants'][str(mask)]['sha256'], hashlib.sha256(self.assets[mask]).hexdigest())
        self.assertEqual((ASSETS / 'expander-variants.sha256').read_text(), ''.join(
            f'{hashlib.sha256(self.assets[m]).hexdigest()}  QRD_DVT_acdb_cal.expander_{m}.acdb\n' for m in range(1, 8)))

    def test_cli_regenerates_the_expander_files_byte_identically(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / 'out'
            result = subprocess.run([sys.executable, str(ROOT / 'tools/patch_mbdrc_expander_ace.py'), str(SOURCE),
                                     '--output-dir', str(out), '--manifest', str(out / 'expander-variants.json')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for path in sorted(out.iterdir()):
                with self.subTest(file=path.name):
                    self.assertEqual(path.read_bytes(), (ASSETS / path.name).read_bytes())
            self.assertEqual(len(list(out.iterdir())), 9)

    def test_policy_files_are_the_dmg_0708_ones_and_the_volume_table_is_the_ace_own(self):
        for name in ('audio_policy_configuration.original.xml', 'audio_policy_configuration.pcm8_24.xml'):
            self.assertEqual((ASSETS / name).read_bytes(), (DMG_CONFIG / name).read_bytes())
        table = (ASSETS / 'default_volume_tables.xml').read_bytes()
        self.assertEqual(hashlib.sha256(table).hexdigest(),
                         'c9787e714ddda4b625e264fed2c850e245eecf96a12c21613e6bfe5dcc7d4698')
        for other in ('', '0303', 'evo0708', 'smini0123', 'fitelite0409'):
            self.assertNotEqual(table, (DMG_CONFIG / other / 'default_volume_tables.xml').read_bytes())
        # The ACE has no fixed volume policy and no mixer or GameWindow files of its own.
        self.assertEqual(sorted(p.name for p in ASSETS.iterdir() if not p.name.startswith('QRD_DVT_acdb_cal')),
                         ['audio_policy_configuration.original.xml', 'audio_policy_configuration.pcm8_24.xml',
                          'default_volume_tables.xml', 'expander-variants.json', 'expander-variants.sha256',
                          'factory-dsp-variants.json', 'factory-dsp-variants.sha256'])

    def test_wrong_sources_are_rejected_both_ways(self):
        evo_source = (ROOT / 'EVO/vendor/QRD_DVT_acdb_cal.acdb').read_bytes()
        dmg = (ROOT / 'diagnostics/precision-test/QRD_DVT_acdb_cal.acdb').read_bytes()
        for data in (evo_source, dmg, self.source[:-1], self.assets[1]):
            with self.assertRaises(ValueError):
                current.make_variant(data, 1)
        with self.assertRaises(ValueError):
            evo.make_variant(self.source, 1)
        for mask in (-1, 8, True, '1'):
            with self.assertRaises(ValueError):
                current.make_variant(self.source, mask)
        for profile in ('0708', '0303', 'evo0708', 'smini0123'):
            with self.assertRaises(ValueError):
                factory.make_variant(self.source, profile, 8)
        with self.assertRaises(ValueError):
            factory.make_variant(evo_source, 'ace0728', 8)

    def test_all_32_factory_variants_are_pinned_and_distinct(self):
        manifest = json.loads((ASSETS / 'factory-dsp-variants.json').read_text())
        hashes = [hashlib.sha256(self.assets[mask]).hexdigest() for mask in range(32)]
        self.assertEqual(len(set(hashes)), 32)
        shell = (ROOT / 'app/src/main/assets/payload/factory_dsp_profiles.sh').read_text()
        native = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
        for mask, digest in enumerate(hashes):
            self.assertEqual(manifest['variants'][str(mask)]['sha256'], digest)
            self.assertIn(f"ace0728:{mask}) printf '%s\\n' {digest};;", shell)
            self.assertIn(f"ace0728:{digest}) printf '%s\\n' {mask};;", shell)
            self.assertIn(f' {{"ace0728", "{digest}", {mask}u}},', native)
            # No other device accepts an ACE file.
            self.assertEqual(shell.count(digest), 2)
            self.assertEqual(native.count(digest), 1)

    def test_ull_bass_flag_replaces_only_the_two_ull_filter_configurations(self):
        before = parser.Acdb(self.source).calibrations()
        for mask in (8, 15, 24):
            with self.subTest(mask=mask):
                base = parser.Acdb(self.assets[mask & 23]).calibrations()
                after = parser.Acdb(self.assets[mask]).calibrations()
                changed = [(new.subgraph, new.instance, new.parameter, new.payload)
                           for old, new in zip(base, after) if old.payload != new.payload]
                self.assertEqual(changed, [(0xb000004c, 0x4310, factory.MSIIR_CONFIG, factory.ULL_BYPASS_ACE),
                                           (0xb000004d, 0x4311, factory.MSIIR_CONFIG, factory.ULL_BYPASS_ACE)])
        stock = {r.payload for r in before if r.parameter == factory.MSIIR_CONFIG
                 and (r.subgraph, r.instance) in ((0xb000004c, 0x4310), (0xb000004d, 0x4311))}
        self.assertEqual(stock, {factory.STOCK_ULL_ACE})
        # The bypass keeps the ACE's own shelf on the other channels and differs from the DMG/EVO one.
        self.assertEqual(factory.ULL_BYPASS_ACE[-28:], factory.STOCK_ULL_ACE[12:])
        self.assertNotEqual(factory.ULL_BYPASS_ACE, factory.ULL_BYPASS)
        self.assertEqual(len(factory.ULL_BYPASS_ACE), 76)

    def test_media_gain_flag_sets_only_the_three_media_gain_blocks_to_unity(self):
        for mask in (16, 31):
            with self.subTest(mask=mask):
                base = parser.Acdb(self.assets[mask & 15]).calibrations()
                after = parser.Acdb(self.assets[mask]).calibrations()
                changed = [(new.subgraph, new.instance, new.parameter, old.payload.hex(), new.payload.hex())
                           for old, new in zip(base, after) if old.payload != new.payload]
                self.assertEqual(changed, [
                    (0xb0000008, 0x42e6, factory.GAIN_VALUE, '851c0000', '00200000'),
                    (0xb000009a, 0x4300, factory.GAIN_VALUE, '851c0000', '00200000'),
                    (0xb000009c, 0x430c, factory.GAIN_VALUE, '851c0000', '00200000')])
                # The low-latency Gain block reads the same stock record and keeps it.
                ll = [r.payload.hex() for r in after
                      if (r.subgraph, r.instance, r.parameter) == (0xb0000025, 0x430e, factory.GAIN_VALUE)]
                self.assertEqual(ll, ['851c0000'])


if __name__ == '__main__':
    unittest.main()
