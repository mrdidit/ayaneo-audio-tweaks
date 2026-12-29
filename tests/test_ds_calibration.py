"""Pocket DS assets: firmware isolation and independent byte accounting."""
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
import patch_mbdrc_expander_ds as current
import patch_factory_dsp as factory

SOURCE_DIR = ROOT / 'diagnostics/pocket-ds-20261228/vendor'
SOURCE = SOURCE_DIR / 'QRD_DVT_acdb_cal.acdb'
ASSETS = ROOT / 'app/src/main/assets/payload/config/ds1226'
DMG_CONFIG = ROOT / 'app/src/main/assets/payload/config'
MIXER = 'audio__sku_kalama__mixer_paths_kalama_qrd_dvt.xml'
POLICY = 'audio__sku_kalama_qssi__audio_policy_configuration.xml'
POOL_START, POOL_SIZE = 0x33eae, 0x227904
# Independently decoded: POOL offset, band count, owner bit. The two ULL owners share one body.
TARGETS = {0x222b64: (1, 1), 0x222be8: (1, 1), 0x226a24: (10, 2), 0x2252f0: (10, 4), 0x225764: (10, 4)}
DEFAULT = 0xfd7b4
DEFAULT_SLOTS = {1: 0x1a406, 4: 0x196ba}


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


class DsCalibrationTests(unittest.TestCase):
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
                self.assertEqual(len(before), 11967)
                for old, new in zip(before, after):
                    self.assertEqual(old.identity(), new.identity())
                    if current.selected(old, mask):
                        self.assertEqual(new.payload, current.neutral(old.payload))
                    else:
                        self.assertEqual(new.payload, old.payload)

    def test_ull_owners_are_the_s_mini_instances_and_share_one_record_with_its_bytes(self):
        refs = parser.Acdb(self.source).calibrations()
        rows = [r for r in refs if r.parameter == parser.CONFIG_PID and r.subgraph in (0xb000004c, 0xb000004d)
                and r.instance in (0x42f7, 0x42fa)]
        self.assertEqual({(r.subgraph, r.instance) for r in rows}, {(0xb000004c, 0x42f7), (0xb000004d, 0x42fa)})
        self.assertEqual({(r.pointer_offset, r.pool_offset) for r in rows}, {(0x1b042, 0x226a24)})
        smini = parser.Acdb((ROOT / 'diagnostics/devices/pocket-s-mini-20260123/compatibility-20261122-1739/vendor/QRD_DVT_acdb_cal.acdb').read_bytes()).calibrations()
        theirs = {r.payload for r in smini if r.parameter == parser.CONFIG_PID and r.instance in (0x42f7, 0x42fa)}
        self.assertEqual({r.payload for r in rows}, theirs)
        self.assertEqual(len(theirs), 1)
        # The DMG's ULL instances do not exist in this file.
        inventory = current.module_inventory(parser.Acdb(self.source))
        self.assertFalse({(m[0], m[3]) for m in inventory if m[2] == 0x07001017} & {(0xb000004c, 0x42f5), (0xb000004d, 0x42f9)})

    def test_ll_module_is_on_at_the_factory_for_every_gain_step(self):
        refs = parser.Acdb(self.source).calibrations()
        enables = {r.keys: struct.unpack('<I', r.payload)[0] for r in refs
                   if (r.subgraph, r.instance, r.parameter) == (0xb0000025, 0x40cc, 0x08001026)}
        self.assertEqual(set(enables.values()), {1})
        self.assertEqual(len(enables), 17)

    def test_manifest_and_hash_list_match_the_assets(self):
        manifest = json.loads((ASSETS / 'expander-variants.json').read_text())
        self.assertEqual(manifest['source']['sha256'], current.SOURCE_SHA256)
        self.assertEqual(manifest['source']['firmware'], '01.00_20261226_private_user')
        for mask in range(8):
            self.assertEqual(manifest['variants'][str(mask)]['sha256'], hashlib.sha256(self.assets[mask]).hexdigest())
        self.assertEqual((ASSETS / 'expander-variants.sha256').read_text(), ''.join(
            f'{hashlib.sha256(self.assets[m]).hexdigest()}  QRD_DVT_acdb_cal.expander_{m}.acdb\n' for m in range(1, 8)))

    def test_cli_regenerates_acdb_and_xml_byte_identically(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / 'out'
            # The copies read off the device keep their folder in the file name.
            xml = Path(temp) / 'xml'; xml.mkdir()
            for name, source in (('default_volume_tables.xml', 'default_volume_tables.xml'),
                                 ('audio_policy_configuration.xml', POLICY),
                                 ('mixer_paths_kalama_qrd_dvt.xml', MIXER)):
                (xml / name).write_bytes((SOURCE_DIR / source).read_bytes())
            result = subprocess.run([sys.executable, str(ROOT / 'tools/patch_mbdrc_expander_ds.py'), str(SOURCE),
                                     '--output-dir', str(out), '--manifest', str(out / 'expander-variants.json'),
                                     '--xml-source-dir', str(xml)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for path in sorted(out.iterdir()):
                with self.subTest(file=path.name):
                    self.assertEqual(path.read_bytes(), (ASSETS / path.name).read_bytes())
            self.assertEqual(len(list(out.iterdir())), 16)

    def test_mixer_variants_make_exactly_the_dmg_edits(self):
        source = (SOURCE_DIR / MIXER).read_bytes().split(b'\n')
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

    def test_xml_assets_are_the_files_other_profiles_carry(self):
        self.assertEqual((ASSETS / 'default_volume_tables.xml').read_bytes(), (DMG_CONFIG / '0303/default_volume_tables.xml').read_bytes())
        self.assertEqual((ASSETS / 'default_volume_tables.xml').read_bytes(), (SOURCE_DIR / 'default_volume_tables.xml').read_bytes())
        for name in ('original', 'pcm8_24'):
            self.assertEqual((ASSETS / f'audio_policy_configuration.{name}.xml').read_bytes(),
                             (DMG_CONFIG / f'0303/audio_policy_configuration.{name}.xml').read_bytes())
        self.assertEqual((ASSETS / 'audio_policy_configuration.original.xml').read_bytes(), (SOURCE_DIR / POLICY).read_bytes())
        for name in ('original', 'fixed', 'original_quiet', 'fixed_quiet'):
            self.assertEqual((ASSETS / f'mixer_paths_kalama_qrd_dvt.{name}.xml').read_bytes(),
                             (DMG_CONFIG / f'smini0123/mixer_paths_kalama_qrd_dvt.{name}.xml').read_bytes())
        self.assertEqual((ASSETS / 'mixer_paths_kalama_qrd_dvt.original.xml').read_bytes(), (SOURCE_DIR / MIXER).read_bytes())
        self.assertEqual(sorted(p.name for p in ASSETS.iterdir()), sorted(p.name for p in (DMG_CONFIG / 'smini0123').iterdir()))

    def test_the_file_is_unchanged_since_the_earlier_firmware_read(self):
        # Read on 2026-12-16 from firmware 0822: the same calibration and XML files.
        old = ROOT / 'diagnostics/pocket-ds-20261216/vendor'
        if not old.is_dir():
            self.skipTest('the 16 December copies are not in this tree')
        self.assertEqual((old / 'QRD_DVT_acdb_cal.acdb').read_bytes(), self.source)

    def test_wrong_sources_are_rejected(self):
        dmg = (ROOT / 'diagnostics/firmware/20260303/compatibility-20261121-1930/vendor/QRD_DVT_acdb_cal.acdb').read_bytes()
        smini = (ROOT / 'diagnostics/devices/pocket-s-mini-20260123/compatibility-20261122-1739/vendor/QRD_DVT_acdb_cal.acdb').read_bytes()
        for data in (dmg, smini, self.source[:-1], self.assets[1]):
            with self.assertRaises(ValueError):
                current.make_variant(data, 1)
        for mask in (-1, 8, True, '1'):
            with self.assertRaises(ValueError):
                current.make_variant(self.source, mask)
        with self.assertRaises(ValueError):
            current.make_mixer_assets((DMG_CONFIG / 'mixer_paths_kalama_qrd_dvt.original.xml').read_bytes())
        with self.assertRaises(ValueError):
            current.make_policy_assets((DMG_CONFIG / 'smini0123/default_volume_tables.xml').read_bytes(),
                                       (SOURCE_DIR / POLICY).read_bytes())
        # The S mini's generator and factory profile refuse this file, and this one the S mini's.
        import patch_mbdrc_expander_smini as smini_tool
        with self.assertRaises(ValueError):
            smini_tool.make_variant(self.source, 1)
        for name, data in (('smini0123', self.source), ('ds1226', smini), ('0303', self.source)):
            with self.assertRaises(ValueError):
                factory.make_variant(data, name, 8)

    def test_media_level_changes_only_the_minus_5_5_db_gain(self):
        import math
        self.assertAlmostEqual(20 * math.log10(0x10fd / 8192), -5.5, delta=0.01)
        for mask in (16, 31):
            with self.subTest(mask=mask):
                data, report = factory.make_variant(self.source, 'ds1226', mask)
                self.assertEqual(data, self.assets[mask])
                media = [e for e in report['factory_changes'] if e['parameter'] == hex(factory.GAIN_VALUE)]
                self.assertEqual([(e['subgraph'], e['instance'], e['source_payload_hex'], e['output_payload_hex'])
                                  for e in media], [('0xb0000008', '0x42e6', 'fd100000', '00200000')])
                # No filter stage of the Primary or Media path is touched.
                self.assertFalse([e for e in report['factory_changes']
                                  if e['instance'] in ('0x40e6', '0x40e5')])
                self.assertEqual(len(report['factory_changes']), 3 if mask & 8 else 1)

    def test_primary_and_media_filter_stages_are_off_and_stay_untouched(self):
        def stages(data):
            return {(r.subgraph, r.instance, r.parameter, r.keys): r.payload for r in parser.Acdb(data).calibrations()
                    if (r.subgraph, r.instance) in ((0xb0000025, 0x40e6), (0xb0000008, 0x40e5))}
        stock = stages(self.source)
        self.assertEqual(len(stock), 8)
        for sg, miid in ((0xb0000025, 0x40e6), (0xb0000008, 0x40e5)):
            self.assertEqual(stock[(sg, miid, factory.GLOBAL_ENABLE, ())], b'\0\0\0\0')
            self.assertEqual(stock[(sg, miid, factory.PREGAIN, ())], factory.STOCK_MEDIA_PREGAIN)
        primary = stock[(0xb0000025, 0x40e6, factory.MSIIR_CONFIG, ())]
        self.assertEqual(primary, struct.pack('<IIIHH', 1, 6, 0, 0, 4) + struct.pack('<5i', 1 << 30, 0, 0, 0, 0) * 4
                         + struct.pack('<4h', 2, 2, 2, 2))
        for mask in range(1, 32):
            with self.subTest(mask=mask):
                self.assertEqual(stages(self.assets[mask]), stock)

    def test_ull_bass_flag_changes_only_the_two_ull_filter_stages(self):
        for mask in (8, 24):
            with self.subTest(mask=mask):
                _, report = factory.make_variant(self.source, 'ds1226', mask)
                changed = {(e['subgraph'], e['instance']) for e in report['factory_changes']
                           if e['parameter'] == hex(factory.MSIIR_CONFIG)}
                self.assertEqual(changed, {('0xb000004c', '0x42f6'), ('0xb000004d', '0x42f9')})


if __name__ == '__main__':
    unittest.main()
