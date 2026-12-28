"""The USB headphone EQ helper: its tables, its records (compiled on the host) and its limits."""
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
import usb_eq_generate  # noqa: E402

SOURCE = (ROOT / 'tools/native/usb_eq.c').read_text()
ENGINE = (ROOT / 'tools/native/usb_eq_engine.h').read_text()
HELPER = ROOT / 'app/src/main/assets/payload/usb-eq-native'
HARNESS = r'''
#define DMG_EQ_HOST_TEST
#include "usb_eq_engine.h"
int main(int argc,char **argv){
 int gain[10];unsigned char out[USB_EQ_CONFIG_MAX];if(argc!=14)return 2;for(int i=0;i<10;i++)gain[i]=atoi(argv[4+i]);
 unsigned n=usb_eq_config(usb_eq_rate_index((unsigned)atoi(argv[1])),gain,atoi(argv[2]),atoi(argv[3]),out);
 for(unsigned i=0;i<n;i++)printf("%02x",out[i]);printf("\n");
 /* The DSP's per-channel form of the same stages: two records, left and right. */
 if(n){unsigned char answer[2*USB_EQ_CONFIG_MAX];unsigned body=n-12,at=4;put32(answer,2);
  for(unsigned c=0;c<2;c++){put32(answer+at,c?4:2);put32(answer+at+4,0);memcpy(answer+at+8,out+12,body);at+=8+body;}
  printf("%d",usb_eq_config_same(answer,at,out,n));answer[at-9]^=1;printf("%d",usb_eq_config_same(answer,at,out,n));
  answer[at-9]^=1;printf("%d",usb_eq_config_same(answer,at-4,out,n));printf("%d\n",usb_eq_config_same(out,n,out,n));}
 unsigned char on[16],two[28];put32(on,1);put32(on+4,USB_EQ_MASK_LO);put32(on+8,USB_EQ_MASK_HI);put32(on+12,1);
 put32(two,2);put32(two+4,2);put32(two+8,0);put32(two+12,1);put32(two+16,4);put32(two+20,0);put32(two+24,1);
 printf("%d%d%d%d\n",usb_eq_channels_are(on,16,1),usb_eq_channels_are(on,16,0),usb_eq_channels_are(two,28,1),usb_eq_channels_are(two,27,1));
 return 0;
}
'''


class UsbEqNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix='dmg-usb-eq-')
        source = Path(cls.directory.name) / 'check.c'
        cls.binary = Path(cls.directory.name) / 'check'
        source.write_text(HARNESS)
        subprocess.run(['gcc', '-std=gnu11', '-D_GNU_SOURCE', '-O1', '-g', '-fsanitize=address,undefined', '-Wall', '-Wextra', '-Werror',
                        '-Wno-unused-function', '-Wno-misleading-indentation', '-I', str(ROOT / 'tools/native'), str(source), '-o', str(cls.binary)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_config(self, rate, gains, manual=0, preamp=0):
        result = subprocess.run([str(self.binary), str(rate), str(manual), str(preamp), *map(str, gains)],
                                capture_output=True, text=True, check=True)
        return result.stdout.splitlines()

    def test_tables_are_the_generated_ones_and_48_khz_is_the_speaker_table(self):
        text, proof = usb_eq_generate.render()
        self.assertEqual((ROOT / 'tools/native/usb_eq_coefficients.h').read_text(), text)
        self.assertEqual(json.loads((ROOT / 'diagnostics/headphone-eq-20261225/usb-eq-table-proof.json').read_text()), proof)
        self.assertEqual(proof['rates'], [44100, 48000, 88200, 96000, 176400, 192000, 352800, 384000])
        for record in proof['per_rate']:
            # 352.8 and 384 kHz (added 2026-12-26 on his word) have their own, wider limits; the six
            # rates of before keep theirs.
            new = record['rate'] > 192000
            self.assertLess(record['maximum_combined_gain_db_bound'], 0)
            self.assertLess(record['worst_rounding_error_db'], 0.06 if new else 0.01)
            self.assertLess(record['worst_distance_from_one_section_shape_db'], 0.06 if new else 0.05)
            self.assertTrue(all(band[0] == 16000 and band[1] >= (2.0 if new else 4.5) and 2 <= band[2] <= (4 if new else 2)
                                for band in record['several_section_bands']))
            self.assertEqual(bool(record['several_section_bands']), record['rate'] >= 176400)

    def test_record_holds_the_level_stage_and_only_the_moved_bands(self):
        for rate in usb_eq_generate.RATES:
            rows, auto, _ = usb_eq_generate.tables(rate)
            for gains in ([0, 0, 0, 0, 0, -12, 0, 0, 0, 0], [12, 11, 3, -1, -12, 0, 2, 0, -2, 12], [-12] * 10, [12] * 10):
                with self.subTest(rate=rate, gains=gains):
                    stages = [(auto[sum(gain for gain in gains if gain > 0)], 0, 0, 0, 0)]
                    for band, gain in enumerate(gains):
                        if gain:
                            coeff, times = rows[band][gain + 12]
                            stages += [coeff] * times
                    expected = struct.pack('<IIIHH', 1, 0xfffffffe, 0xffff0007, 0, len(stages))
                    expected += b''.join(struct.pack('<5i', *stage) for stage in stages)
                    expected += struct.pack('<H', 2) * len(stages) + b'\0\0' * (len(stages) & 1)
                    lines = self.run_config(rate, gains)
                    self.assertEqual(bytes.fromhex(lines[0]), expected)
                    self.assertEqual(lines[1:], ['1001', '1010'])
                    self.assertLessEqual(len(stages), 20)

    def test_manual_level_replaces_the_automatic_one_and_stands_alone_on_a_flat_curve(self):
        import eq_generate_fixtures as speaker
        manual = speaker.coefficient_tables_v2()[2] if len(speaker.coefficient_tables_v2()) > 2 else None
        table = [int(value) for value in (ROOT / 'tools/native/eq_coefficients_v2.h').read_text()
                 .split('dmg_eq_v2_manual_headroom_q30[49]={')[1].split('}')[0].split(',')]
        self.assertEqual(len(table), 49)
        self.assertEqual(table[0], 1 << 30)
        if manual is not None:
            self.assertEqual(list(manual), table)
        for rate in (44100, 384000):
            rows = usb_eq_generate.tables(rate)[0]
            for preamp in (0, -1, -13, -48):
                gains = [12, 0, 0, 0, 0, -3, 0, 0, 0, 0]
                stages = [(table[-preamp], 0, 0, 0, 0), rows[0][24][0], rows[5][9][0]]
                expected = struct.pack('<IIIHH', 1, 0xfffffffe, 0xffff0007, 0, 3) + b''.join(struct.pack('<5i', *stage) for stage in stages)
                expected += struct.pack('<H', 2) * 3 + b'\0\0'
                self.assertEqual(bytes.fromhex(self.run_config(rate, gains, 1, preamp)[0]), expected)
            # A flat curve with a manual level is the level stage alone; at 0 dB it is nothing.
            alone = bytes.fromhex(self.run_config(rate, [0] * 10, 1, -6)[0])
            self.assertEqual(alone, struct.pack('<IIIHH', 1, 0xfffffffe, 0xffff0007, 0, 1) + struct.pack('<5i', table[6], 0, 0, 0, 0) + struct.pack('<HH', 2, 0))
            self.assertEqual(self.run_config(rate, [0] * 10, 1, 0)[0], '')
            self.assertEqual(self.run_config(rate, [0] * 10, 0, -6)[0], '')
        for manual_flag, preamp in ((2, 0), (-1, 0), (1, 1), (1, -49)):
            self.assertEqual(self.run_config(48000, [-2] + [0] * 9, manual_flag, preamp)[0], '')
        for needed in ('argc==14', '!strcmp(argv[2],"manual")', 'strcmp(argv[2],"auto")', 'usb_level(argv[3],&preamp)',
                       'value>48 || (value && sign>0)'):
            self.assertIn(needed, SOURCE)

    def test_flat_wrong_rate_and_wrong_gain_make_no_record(self):
        self.assertEqual(self.run_config(48000, [0] * 10)[0], '')
        self.assertEqual(self.run_config(768000, [-2] + [0] * 9)[0], '')
        self.assertEqual(self.run_config(705600, [-2] + [0] * 9)[0], '')
        self.assertEqual(self.run_config(32000, [-2] + [0] * 9)[0], '')
        self.assertEqual(self.run_config(48000, [13] + [0] * 9)[0], '')
        self.assertEqual(self.run_config(48000, [-13] + [0] * 9)[0], '')

    def test_helper_is_bound_to_the_dmg_0708_its_files_and_the_usb_stage(self):
        for needed in ('"01.00_20250708_private_user"', '"Pocket DMG"', '"AR02"', 'EQ_DEVICE_DMG0708',
                       'entry->mask&EQ_FACTORY_USB_STAGE', '0xa2000000,0xa2000005', 'getuid()!=0',
                       'if(dm[2]==5)', 'usb_rate_without_table', 'usb_still(routes)'):
            self.assertIn(needed, SOURCE, needed)
        # One instance, three parameters; the speaker's device key and stages are never named.
        self.assertIn('#define USB_EQ_INSTANCE 0x4935U', ENGINE)
        self.assertEqual(SOURCE.count('h->miid=USB_EQ_INSTANCE'), 2)
        self.assertNotIn('0xa2000001', SOURCE)
        self.assertNotIn('08001021', SOURCE + ENGINE)  # the pregain is never written
        for forbidden in ('journal', 'fopen', 'O_WRONLY', 'O_RDWR', 'O_CREAT', 'unlink', 'rename', 'system('):
            self.assertNotIn(forbidden, SOURCE, forbidden)
        # Every call is surrounded by a fresh reading of the route.
        self.assertEqual(SOURCE.count('!usb_still(routes)'), 3)

    def test_a_rate_without_a_table_leaves_the_stage_switched_off_on_a_write_only(self):
        main = SOURCE.split('static int usb_main(', 1)[1]
        rate = main.split('if(rate<0){', 1)[1].split('\n }\n', 1)[0]
        # Never on the status read; only when the stage is found on; and the answer stays "unsupported_rate".
        self.assertIn('if(mode!=0 && get && set && usb_get(&routes,get,USB_EQ_PARAM_ENABLE,answer,4)==4 && get32(answer)==1 && !usb_fatal){', rate)
        self.assertIn('put32(off+12,0);', rate)
        self.assertLess(rate.index('usb_set(&routes,set,USB_EQ_PARAM_CHANNELS,off,16)'), rate.index('usb_set(&routes,set,USB_EQ_PARAM_ENABLE,zero,4)'))
        self.assertNotIn('USB_EQ_PARAM_CONFIG', rate)
        self.assertIn('return usb_finish("unsupported_rate",0);', rate)
        # The shape checks before it still leave without a write: 32 bit and an unknown USB end.
        before = main.split('int rate=usb_eq_rate_index(dm[0]);', 1)[0]
        self.assertNotIn('usb_set(', before)

    def test_built_helper_matches_its_sources_and_uses_no_writing_call(self):
        proof = json.loads((ROOT / '.build/eq-native-tools/usb-eq-build.json').read_text())
        self.assertEqual(proof['sha256'], hashlib.sha256(HELPER.read_bytes()).hexdigest())
        for name, digest in proof['sources'].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)
        self.assertIn('tools/native/usb_eq.c', proof['sources'])
        self.assertIn('tools/native/usb_eq_engine.h', proof['sources'])
        symbols = subprocess.check_output(['readelf', '-Ws', '--dyn-syms', str(HELPER)], text=True)
        for forbidden in ('ptrace', 'pwrite', 'ioctl', 'write@', 'rename', 'unlink', 'fopen', 'agm_session_open',
                          'agm_session_close', 'agm_init', 'fsync', 'flock'):
            self.assertNotIn(forbidden, symbols, forbidden)
        data = HELPER.read_bytes()
        self.assertIn(b'agm_session_set_params', data)
        self.assertIn(b'agm_session_get_params', data)


if __name__ == '__main__':
    unittest.main()
