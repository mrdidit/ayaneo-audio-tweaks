"""Pocket S mini assets: firmware isolation and independent byte accounting."""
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
import patch_mbdrc_expander_smini as current
import patch_factory_dsp as factory

SOURCE_DIR = ROOT / 'diagnostics/devices/pocket-s-mini-20260123/compatibility-20261122-1739/vendor'
SOURCE = SOURCE_DIR / 'QRD_DVT_acdb_cal.acdb'
ASSETS = ROOT / 'app/src/main/assets/payload/config/smini0123'
DMG_CONFIG = ROOT / 'app/src/main/assets/payload/config'
POOL_START, POOL_SIZE = 0x33f52, 0x227950
# Independently decoded: POOL offset, band count, owner bit. The two ULL owners share one body.
TARGETS = {0x225690: (4, 1), 0x225864: (4, 1), 0x1c9934: (10, 2), 0x22609c: (10, 4), 0x226510: (10, 4)}
DEFAULT = 0xebc00
DEFAULT_SLOTS = {1: 0x1a486, 4: 0x196b2}


def slopes(bands):
    # Per band 56 bytes after a 20-byte header, the band list and a 44-byte channel header.
    return [20 + 4 * bands + 44 + 56 * i + 12 for i in range(bands)]


def independent_expected(source, mask):
    out = bytearray(source)
    for pool, (bands, bit) in TARGETS.items():
        if mask & bit:
            for offset in slopes(bands):
                absolute = POOL_START + pool + 4 + offset
                out[absolute:absolute + 2] = b'\0\0'
    if mask & 5:
        start = POOL_START + DEFAULT + 4
        clone = bytearray(source[start:start + 128])
        clone[slopes(1)[0]:slopes(1)[0] + 2] = b'\0\0'
        for bit, slot in DEFAULT_SLOTS.items():
            if mask & bit:
                struct.pack_into('<I', out, slot, POOL_SIZE)
        struct.pack_into('<I', out, 8, len(source) - 12 + 132)
        struct.pack_into('<I', out, POOL_START - 4, POOL_SIZE + 132)
        insertion = POOL_START + POOL_SIZE
        out[insertion:insertion] = struct.pack('<I', 128) + clone
    return bytes(out)


class SminiCalibrationTests(unittest.TestCase):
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
        for mask in range(1, 8):
            with self.subTest(mask=mask):
                after = parser.Acdb(self.assets[mask]).calibrations()
                self.assertEqual(len(before), len(after))
                self.assertEqual(len(before), 11966)
                for old, new in zip(before, after):
                    self.assertEqual(old.identity(), new.identity())
                    if current.selected(old, mask):
                        self.assertEqual(new.payload, current.neutral(old.payload))
                    else:
                        self.assertEqual(new.payload, old.payload)

    def test_ull_owners_are_the_s_mini_instances_and_share_one_record(self):
        refs = parser.Acdb(self.source).calibrations()
        rows = [r for r in refs if r.parameter == parser.CONFIG_PID and r.subgraph in (0xb000004c, 0xb000004d)
                and r.instance in (0x42f7, 0x42fa)]
        self.assertEqual({(r.subgraph, r.instance) for r in rows}, {(0xb000004c, 0x42f7), (0xb000004d, 0x42fa)})
        self.assertEqual({(r.pointer_offset, r.pool_offset) for r in rows}, {(0x1b0c2, 0x1c9934)})
        # The DMG's ULL instances do not exist in this file.
        inventory = current.module_inventory(parser.Acdb(self.source))
        self.assertFalse({(m[0], m[3]) for m in inventory if m[2] == 0x07001017} & {(0xb000004c, 0x42f5), (0xb000004d, 0x42f9)})

    def test_ll_volume_profiles_have_the_module_off_at_the_factory(self):
        refs = parser.Acdb(self.source).calibrations()
        enables = {r.keys: struct.unpack('<I', r.payload)[0] for r in refs
                   if (r.subgraph, r.instance, r.parameter) == (0xb0000025, 0x40cc, 0x08001026)}
        self.assertEqual(enables[()], 1)
        self.assertEqual({v for k, v in enables.items() if k}, {0})
        self.assertEqual(len(enables), 17)

    def test_manifest_and_hash_list_match_the_assets(self):
        manifest = json.loads((ASSETS / 'expander-variants.json').read_text())
        self.assertEqual(manifest['source']['sha256'], current.SOURCE_SHA256)
        self.assertEqual(manifest['source']['firmware'], '01.00_20260123_private_user')
        for mask in range(8):
            self.assertEqual(manifest['variants'][str(mask)]['sha256'], hashlib.sha256(self.assets[mask]).hexdigest())
        self.assertEqual((ASSETS / 'expander-variants.sha256').read_text(), ''.join(
            f'{hashlib.sha256(self.assets[m]).hexdigest()}  QRD_DVT_acdb_cal.expander_{m}.acdb\n' for m in range(1, 8)))

    def test_cli_regenerates_acdb_and_xml_byte_identically(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / 'out'
            result = subprocess.run([sys.executable, str(ROOT / 'tools/patch_mbdrc_expander_smini.py'), str(SOURCE),
                                     '--output-dir', str(out), '--manifest', str(out / 'expander-variants.json'),
                                     '--xml-source-dir', str(SOURCE_DIR)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for path in sorted(out.iterdir()):
                with self.subTest(file=path.name):
                    self.assertEqual(path.read_bytes(), (ASSETS / path.name).read_bytes())
            self.assertEqual(len(list(out.iterdir())), 16)

    def test_mixer_variants_make_exactly_the_dmg_edits(self):
        source = (SOURCE_DIR / 'mixer_paths_kalama_qrd_dvt.xml').read_bytes().split(b'\n')
        dmg = (DMG_CONFIG / 'mixer_paths_kalama_qrd_dvt.original.xml').read_bytes().split(b'\n')
        for name in ('fixed', 'original_quiet', 'fixed_quiet'):
            with self.subTest(variant=name):
                mine = (ASSETS / f'mixer_paths_kalama_qrd_dvt.{name}.xml').read_bytes().split(b'\n')
                theirs = (DMG_CONFIG / f'mixer_paths_kalama_qrd_dvt.{name}.xml').read_bytes().split(b'\n')
                self.assertEqual(len(mine), len(source))
                mine_changes = {i: line for i, line in enumerate(mine) if line != source[i]}
                dmg_changes = {i: line for i, line in enumerate(theirs) if line != dmg[i]}
                self.assertEqual(mine_changes, dmg_changes)
                self.assertTrue(mine_changes)

    def test_wrong_sources_are_rejected(self):
        dmg = (ROOT / 'diagnostics/firmware/20260303/compatibility-20261121-1930/vendor/QRD_DVT_acdb_cal.acdb').read_bytes()
        for data in (dmg, self.source[:-1], self.assets[1]):
            with self.assertRaises(ValueError):
                current.make_variant(data, 1)
        for mask in (-1, 8, True, '1'):
            with self.assertRaises(ValueError):
                current.make_variant(self.source, mask)
        with self.assertRaises(ValueError):
            current.make_mixer_assets((DMG_CONFIG / 'mixer_paths_kalama_qrd_dvt.original.xml').read_bytes())
        with self.assertRaises(ValueError):
            current.make_policy_assets((DMG_CONFIG / '0303/default_volume_tables.xml').read_bytes(),
                                       (SOURCE_DIR / 'audio_policy_configuration.xml').read_bytes())

    def test_media_level_changes_only_the_minus_3_db_gain(self):
        for mask in (16, 31):
            with self.subTest(mask=mask):
                _, report = factory.make_variant(self.source, 'smini0123', mask)
                media = [e for e in report['factory_changes'] if e['parameter'] == hex(factory.GAIN_VALUE)]
                self.assertEqual([(e['subgraph'], e['instance'], e['source_payload_hex'], e['output_payload_hex'])
                                  for e in media], [('0xb0000008', '0x42e6', 'a7160000', '00200000')])
                self.assertFalse(report['media_pregain_unity'])
                primary = {e['parameter']: e['output_payload_hex'] for e in report['factory_changes']
                           if (e['subgraph'], e['instance']) == ('0xb0000025', '0x40e6')}
                # The Media flag also lifts the Primary stage's -6 dB pregain to unity (Q27).
                self.assertEqual(primary.get(hex(factory.PREGAIN)), '01000000060000000000000000000008')
                self.assertTrue(report['primary_pregain_unity'])
                self.assertEqual(hex(factory.MSIIR_CONFIG) in primary, bool(mask & 8))
                self.assertEqual(len(report['factory_changes']), 5 if mask & 8 else 2)
        refs = parser.Acdb(self.assets[16]).calibrations()
        stage = {r.parameter: r.payload for r in refs if (r.subgraph, r.instance) == (0xb0000008, 0x40e5)}
        self.assertEqual(stage[factory.GLOBAL_ENABLE], b'\0\0\0\0')
        self.assertEqual(stage[factory.PREGAIN], factory.STOCK_MEDIA_PREGAIN)

    def test_superseded_hashes_are_the_earlier_builds_own_outputs(self):
        # The earlier test build made masks 8-31 without the Primary filter edits.
        saved = factory.PROFILES['smini0123']
        factory.PROFILES['smini0123'] = {k: v for k, v in saved.items() if k != 'primary_stage'}
        try:
            for mask in (8, 16, 23, 31):
                with self.subTest(mask=mask):
                    _, report = factory.make_variant(self.source, 'smini0123', mask)
                    self.assertEqual(report['sha256'], factory.SUPERSEDED['smini0123'][mask])
        finally:
            factory.PROFILES['smini0123'] = saved
        shell = (ROOT / 'app/src/main/assets/payload/factory_dsp_profiles.sh').read_text()
        for mask, sha in factory.SUPERSEDED['smini0123'].items():
            self.assertIn(f"smini0123:{sha}) printf '%s\\n' {mask};;", shell)

    def test_primary_bass_cut_flag_replaces_only_the_primary_filter(self):
        stock = {r.parameter: r.payload for r in parser.Acdb(self.source).calibrations()
                 if (r.subgraph, r.instance) == (0xb0000025, 0x40e6)}
        self.assertEqual(stock[factory.MSIIR_CONFIG], factory.STOCK_SMINI_PRIMARY_CONFIG)
        for mask in (8, 24):
            with self.subTest(mask=mask):
                data, report = factory.make_variant(self.source, 'smini0123', mask)
                self.assertTrue(report['primary_bass_cut_bypass'])
                self.assertEqual(report['primary_pregain_unity'], bool(mask & 16))
                stage = {r.parameter: r.payload for r in parser.Acdb(data).calibrations()
                         if (r.subgraph, r.instance) == (0xb0000025, 0x40e6)}
                self.assertEqual(stage[factory.MSIIR_CONFIG], factory.UNITY_STAGE_CONFIG)
                self.assertEqual(stage[factory.GLOBAL_ENABLE], stock[factory.GLOBAL_ENABLE])
                self.assertEqual(stage[factory.PREGAIN], factory.UNITY_MEDIA_PREGAIN if mask & 16 else stock[factory.PREGAIN])


if __name__ == '__main__':
    unittest.main()
