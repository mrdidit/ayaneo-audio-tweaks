"""Independent wire-byte review of native legacy and ten-band state builders."""
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import eq_generate_fixtures as fixtures


def record(mask_low, mask_high, stages):
    # Qualcomm schema stores every coefficient tuple, then every int16 shift.
    body = struct.pack('<IIHH', mask_low, mask_high, 0, len(stages))
    body += b''.join(struct.pack('<5i', *coeff) for coeff, shift in stages)
    body += b''.join(struct.pack('<h', shift) for coeff, shift in stages)
    return body + (b'\0\0' if len(stages) % 2 else b'')


def expected_state(profile, spec, legacy, legacy_headroom, ten, auto, manual):
    kind, gains, mode, preamp = spec
    state = [profile['parameters'][pid] for pid in fixtures.PIDS]
    if not kind:
        return state
    factory = []
    if profile['enabled']:
        cfg = state[3]
        factory = [(struct.unpack_from('<5i', cfg, 16), struct.unpack_from('<h', cfg, 36)[0])]
    if kind == 1:
        scalar = legacy_headroom[sum(max(gain, 0) for gain in gains)]
        filters = [(legacy[band][gain+6], 2) for band, gain in enumerate(gains)]
    else:
        scalar = manual[-preamp] if mode else auto[sum(max(gain, 0) for gain in gains)]
        filters = [(ten[band][gain+12], 2) for band, gain in enumerate(gains)]
    user = [((scalar, 0, 0, 0, 0), 2)] + filters
    state[0] = struct.pack('<I', 1)
    state[3] = struct.pack('<I', 2 if factory else 1) + record(6, 0, factory+user)
    if factory:
        state[3] += record(0xfffffff8, 0xffff0007, factory)
    else:
        state[1] = struct.pack('<4I', 1, 6, 0, 1)
    return state


class NativeWireReview(unittest.TestCase):
    def test_actual_c_state_bytes_match_independent_legacy_and_v2_serializers(self):
        legacy, legacy_headroom, _ = fixtures.coefficient_tables()
        ten, auto, manual, _ = fixtures.coefficient_tables_v2()
        profiles, _ = fixtures.read_profiles()
        cases = [(0, (), 0, 0), (1, (4, 4, -2, -2, -2), 0, 0),
                 (1, (6,)*5, 0, 0), (1, (-6,)*5, 0, 0)]
        # Every legacy lookup entry occurs in a nonflat curve, preserving its
        # release bytes without interpreting five controls as ten half-steps.
        for band in range(5):
            for gain in range(-6, 7):
                gains = [1]*5
                gains[band] = gain
                cases.append((1, tuple(gains), 0, 0))
        for band in range(10):
            for gain in range(-12, 13):
                gains = [1]*10
                gains[band] = gain
                cases.append((4, tuple(gains), 0, 0))
        cases += [(4, (12,)*10, 0, 0), (4, (-12,)*10, 0, 0),
                  (4, (12,)*10, 1, 0), (4, (-12,)*10, 1, 0),
                  (4, (0,)*10, 1, -1), (4, (0,)*10, 1, -48)]
        generator = random.Random(1048)
        for preamp in range(-48, 1):
            cases.append((4, tuple(generator.randint(-12, 12) for _ in range(10)), 1, preamp))
        initializers = ',\n'.join('{%d,{%s},%d,%d}' %
                                 (kind, ','.join(map(str, gains)) or '0', mode, preamp)
                                 for kind, gains, mode, preamp in cases)
        source = '''#define _GNU_SOURCE
#define DMG_EQ_HOST_TEST
#include "eq_engine.h"
static const struct eq_spec specs[]={SPEC_CASES};
int main(void){
  for(u32 profile=0;profile<DMG_EQ_PROFILE_COUNT;profile++){
    for(u32 i=0;i<sizeof(specs)/sizeof(specs[0]);i++){
      struct eq_state state;
      if(!build_state(profile,&specs[i],&state))return 10;
      for(u32 p=0;p<4;p++){
        printf("%u %u %u ",profile,i,p);
        for(u32 b=0;b<state.param[p].size;b++)printf("%02x",state.param[p].data[b]);
        printf("\\n");
      }
    }
  }
  return 0;
}
'''.replace('SPEC_CASES', initializers)
        with tempfile.TemporaryDirectory(prefix='dmg-eq-wire-review-') as directory:
            directory = Path(directory)
            c, binary = directory/'check.c', directory/'check'
            c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', '-I', str(ROOT/'tools/native'), str(c),
                            '-ldl', '-o', str(binary)], check=True, capture_output=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(profiles)*len(cases)*4)
        observed = {}
        for line in lines:
            profile, case, parameter, payload = line.split(' ', 3)
            observed[int(profile), int(case), int(parameter)] = bytes.fromhex(payload)
        for profile_index, profile in enumerate(profiles):
            for case_index, spec in enumerate(cases):
                expected = expected_state(profile, spec, legacy, legacy_headroom, ten, auto, manual)
                for parameter, body in enumerate(expected):
                    self.assertEqual(observed[profile_index, case_index, parameter], body,
                                     (profile['name'], spec, parameter))
                # Native never changes factory pregain for either generation.
                self.assertEqual(observed[profile_index, case_index, 2], profile['parameters'][fixtures.PIDS[2]])


if __name__ == '__main__':
    unittest.main()
