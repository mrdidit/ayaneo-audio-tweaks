"""Pocket FIT Elite: the ULL filter stage added to every installed calibration variant.

The expected graph is written out here from the S mini 0123 ULL subgraph and the FIT Elite
factory definition, not taken from the generator."""
from pathlib import Path
import hashlib
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import patch_mbdrc_expander as parser

SOURCE = ROOT / 'diagnostics/pocket-fit-elite-20261209/vendor/etc/acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb'
ASSETS = ROOT / 'app/src/main/assets/payload/config/fitelite0409'
MFC, MSIIR, MBDRC = 0x07001015, 0x07001014, 0x07001017
# subgraph: (container tag, converter, new filter, expander)
ULL = {0xb000004c: (0xe0000107, 0x4011, 0x4a1a, 0x49fb), 0xb000004d: (0xe00001c9, 0x401a, 0x4a1b, 0x49fc)}
TESTED_ON_DEVICE = '3cdf2ff66cd1a979ab099bfc12ed9689f8ffb157d5f1e49503eae211795459ce'  # mask 31, 2026-12-09


def words(b):
    return list(struct.unpack('<%dI' % (len(b) // 4), b))


def sgit(acdb, data):
    s, n = acdb.chunks['SGIT']
    w = words(data[s:s + n]); pos = 1; out = {}
    for _ in range(w[0]):
        start = pos; pos += 2
        for _ in range(w[start + 1]):
            pos += 1 + w[pos] // 4
        out[w[start]] = w[start:pos]
    assert pos == len(w)
    return out


def definitions(acdb):
    """(graph keys) -> [(subgraph, definition bytes)] through each GKVL row's second pointer."""
    p = acdb.chunk('GKVT'); tables = acdb.uints(p)[0]; p += 4; out = {}
    for _ in range(tables):
        nk, ne = acdb.uints(p, 2); p += 8
        for _ in range(ne):
            keys = acdb.uints(p, nk); lut = acdb.uints(p + 4 * nk)[0]; p += 4 * nk + 4
            q = acdb.chunk('GKVL', lut, 8); _, rows = acdb.uints(q, 2); q += 8
            for _ in range(rows):
                values = acdb.uints(q, nk); props = acdb.uints(q + 4 * nk + 4)[0]; q += 4 * nk + 8
                _, body = acdb.pool(props); count = struct.unpack_from('<I', body)[0]; pos = 4; entries = []
                for _ in range(count):
                    sg, size = struct.unpack_from('<II', body, pos); entries.append((sg, body[pos + 8:pos + 8 + size])); pos += 8 + size
                assert pos == len(body)
                out[tuple(zip(keys, values))] = entries
    return out


def expected_definition(sg, stock):
    tag, mfc, new, mbdrc = ULL[sg]
    w = words(stock)
    old_tail = [0x08001002, 0x20, 1, sg, tag, 2, MFC, mfc, MBDRC, mbdrc, 1,
                0x08001003, 0x34, 2, mfc, 1, 0x08001015, 8, 1, 1, mbdrc, 1, 0x08001015, 8, 1, 1, 0, 1,
                0x08001004, 0x14, 1, mfc, 1, mbdrc, 2, 0]
    assert w[-len(old_tail):] == old_tail
    new_tail = [0x08001002, 0x28, 1, sg, tag, 3, MFC, mfc, MSIIR, new, MBDRC, mbdrc, 1,
                0x08001003, 0x4c, 3, mfc, 1, 0x08001015, 8, 1, 1, new, 1, 0x08001015, 8, 1, 1,
                mbdrc, 1, 0x08001015, 8, 1, 1, 0, 1,
                0x08001004, 0x24, 2, mfc, 1, new, 2, new, 1, mbdrc, 2, 0]
    out = w[:-len(old_tail)] + new_tail
    out[10] += 4 * (len(new_tail) - len(old_tail))      # the definition's own size word
    return struct.pack('<%dI' % len(out), *out)


class FitEliteUllStageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_bytes()
        cls.stock = parser.Acdb(cls.source)
        cls.stock_sgit = sgit(cls.stock, cls.source)
        cls.stock_defs = definitions(cls.stock)

    def variant(self, mask):
        data = (ASSETS / f'QRD_DVT_acdb_cal.expander_{mask}.acdb').read_bytes()
        return data, parser.Acdb(data)

    def test_new_instances_are_unused_in_the_stock_file(self):
        for _, _, new, _ in ULL.values():
            self.assertEqual(self.source.count(struct.pack('<I', new)), 0)
        self.assertLess(max(i for e in self.stock_sgit.values() for i in e[6::2]), 0x4a1a)

    def test_mask_31_is_the_file_tested_on_the_device(self):
        self.assertEqual(hashlib.sha256(self.variant(31)[0]).hexdigest(), TESTED_ON_DEVICE)

    def test_every_variant_has_the_stage_and_nothing_else_in_the_graphs_changes(self):
        for mask in range(1, 32):
            with self.subTest(mask=mask):
                data, acdb = self.variant(mask)
                table = sgit(acdb, data)
                self.assertEqual(list(table), list(self.stock_sgit))
                for sg, entry in table.items():
                    if sg in ULL:
                        _, mfc, new, mbdrc = ULL[sg]
                        self.assertEqual(self.stock_sgit[sg], [sg, 1, 0x18, 2, 2, MFC, mfc, MBDRC, mbdrc])
                        self.assertEqual(entry, [sg, 1, 0x20, 2, 3, MFC, mfc, MSIIR, new, MBDRC, mbdrc])
                    else:
                        self.assertEqual(entry, self.stock_sgit[sg])
                defs = definitions(acdb)
                self.assertEqual(list(defs), list(self.stock_defs))
                ull_rows = 0
                for keys, entries in defs.items():
                    stock = self.stock_defs[keys]
                    self.assertEqual([sg for sg, _ in entries], [sg for sg, _ in stock])
                    for (sg, d), (_, s) in zip(entries, stock):
                        if sg in ULL:
                            ull_rows += 1
                            self.assertEqual(d, expected_definition(sg, s))
                        else:
                            self.assertEqual(d, s)
                self.assertEqual(ull_rows, 2)
                self.assertEqual(acdb.graphs(), self.stock.graphs())

    def test_no_calibration_row_for_the_new_stage(self):
        data, acdb = self.variant(31)
        self.assertFalse([r for r in acdb.calibrations() if r.instance in (0x4a1a, 0x4a1b)])

    def test_stock_file_has_no_stage(self):
        self.assertFalse([e for sg, e in self.stock_sgit.items() if MSIIR in e[5::2] and sg in ULL])


if __name__ == '__main__':
    unittest.main()
