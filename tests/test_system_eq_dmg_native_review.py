"""Independent DMG source-to-native wire serialization review; no device calls."""
from fractions import Fraction
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eq_generate_dmg_fixtures as dmg
import eq_generate_fixtures as coefficients


def records(payload):
    count, = struct.unpack_from('<I', payload)
    offset, result = 4, []
    for _ in range(count):
        low, high, reserved, count = struct.unpack_from('<IIHH', payload, offset)
        assert reserved == 0 and count <= 20
        offset += 12
        tuples = [struct.unpack_from('<5i', payload, offset + i * 20) for i in range(count)]
        offset += count * 20
        shifts = struct.unpack_from('<' + 'h' * count, payload, offset)
        offset += count * 2
        if count & 1:
            assert payload[offset:offset + 2] == b'\0\0'
            offset += 2
        result.append((low, high, list(zip(tuples, shifts))))
    assert offset == len(payload)
    return result


def encode_records(channels):
    """Serialize whole channel records independently of the native builder."""
    result = struct.pack('<I', len(channels))
    for low, high, stages in channels:
        result += struct.pack('<IIHH', low, high, 0, len(stages))
        result += b''.join(struct.pack('<5i', *values) for values, shift in stages)
        result += b''.join(struct.pack('<h', shift) for values, shift in stages)
        if len(stages) & 1:
            result += b'\0\0'
    return result


def canonical_kind(case):
    kind, gains, mode, preamp = case
    if not any(gains) and (kind != 4 or mode == 0 or preamp == 0):
        return 0
    return kind


def command(case):
    kind, gains, mode, preamp = case
    if kind == 0:
        return ['eq', '--restore']
    if kind == 1:
        return ['eq', '--apply', *map(str, gains)]
    return ['eq', '--apply-v2', 'manual' if mode else 'auto', str(preamp), *map(str, gains)]


def expected_state(profile, case, legacy, legacy_preamp, ten, auto, manual):
    kind, gains, mode, preamp = case
    state = [profile['parameters'][pid] for pid in dmg.PIDS]
    if canonical_kind(case) == 0:
        return state
    if kind == 1:
        scalar = legacy_preamp[sum(max(value, 0) for value in gains)]
        stages = [(legacy[band][value + 6], 2) for band, value in enumerate(gains)]
    else:
        scalar = manual[-preamp] if mode else auto[sum(max(value, 0) for value in gains)]
        stages = [(ten[band][value + 12], 2) for band, value in enumerate(gains)]
    if not profile['enabled']:
        # The primary's stored Q27 pregain was bypassed in the factory state.
        # Invert it inside our scalar without changing any pregain parameter.
        pregain, = struct.unpack_from('<I', state[2], 12)
        reciprocal = (2**57) // pregain
        scalar = scalar * reciprocal // 2**30
    user = [((scalar, 0, 0, 0, 0), 2)] + stages
    state[0] = struct.pack('<I', 1)
    if not profile['enabled']:
        state[1] = struct.pack('<4I', 1, 6, 0, 1)
        channels = [(6, 0, user)]
    else:
        factory = records(state[3])
        channels = []
        for low, high, stages in factory:
            left_right = low & 6
            if left_right:
                channels.append((left_right, 0, stages + user))
            remainder_low = low & ~6
            if remainder_low or high:
                channels.append((remainder_low, high, stages))
    state[3] = encode_records(channels)
    return state


class DmgNativeWireReview(unittest.TestCase):
    def test_every_dmg_parameter_matches_independent_python_serialization(self):
        legacy, legacy_preamp, _ = coefficients.coefficient_tables()
        ten, auto, manual, _ = coefficients.coefficient_tables_v2()
        profiles, _, _ = dmg.read_profiles()
        cases = [(0, (), 0, 0), (1, (0,) * 5, 0, 0),
                 (1, (4, 4, -2, -2, -2), 0, 0),
                 (1, (6,) * 5, 0, 0), (1, (-6,) * 5, 0, 0)]
        # Exercise every coefficient lookup, including half-dB endpoints.
        for band in range(5):
            for gain in range(-6, 7):
                gains = [1] * 5
                gains[band] = gain
                cases.append((1, tuple(gains), 0, 0))
        for band in range(10):
            for gain in range(-12, 13):
                gains = [1] * 10
                gains[band] = gain
                cases.append((4, tuple(gains), 0, 0))
        cases += [(4, (12,) * 10, 0, 0), (4, (-12,) * 10, 0, 0),
                  (4, (12,) * 10, 1, 0), (4, (-12,) * 10, 1, 0),
                  (4, (12,) * 10, 1, -48), (4, (-12,) * 10, 1, -48),
                  (4, (12,) * 10, 0, -48),
                  (4, (0,) * 10, 0, 0), (4, (0,) * 10, 0, -48)]
        random_gains = random.Random(70403)
        for preamp in range(-48, 1):
            cases.append((4, tuple(random_gains.randint(-12, 12) for _ in range(10)), 1, preamp))
            cases.append((4, (0,) * 10, 1, preamp))
        commands = [command(case) for case in cases]
        initializers = ',\n'.join('{%d,{%s}}' %
                                 (len(argv), ','.join('"' + value + '"' for value in argv))
                                 for argv in commands)
        source = r'''#define _GNU_SOURCE
#define DMG_EQ_HOST_TEST
#include "system_eq.c"
static struct {int argc;char *argv[14];} cases[]={CASE_INITIALIZERS};
int main(void) {
  eq_device=EQ_DEVICE_DMG0708;
  for(u32 local=0;local<DMG0708_EQ_PROFILE_COUNT;local++) {
    u32 profile=EQ_DMG_PROFILE_BASE+local;
    if(!eq_profile_allowed(profile))return 8;
    for(u32 i=0;i<sizeof(cases)/sizeof(cases[0]);i++) {
      struct eq_spec spec;struct eq_state state;int mode;
      if(!parse_arguments(cases[i].argc,cases[i].argv,&mode,&spec))return 9;
      if(!build_state(profile,&spec,&state))return 10;
      printf("kind %u %u %u\n",local,i,spec.kind);
      for(u32 p=0;p<4;p++) {
        if(!parameter_shape(p,state.param[p].data,state.param[p].size))return 11;
        printf("param %u %u %u ",local,i,p);
        for(u32 b=0;b<state.param[p].size;b++)printf("%02x",state.param[p].data[b]);
        printf("\n");
      }
    }
  }
  return 0;
}
'''.replace('CASE_INITIALIZERS', initializers)
        with tempfile.TemporaryDirectory(prefix='dmg0708-eq-wire-review-') as directory:
            directory = Path(directory)
            c, binary = directory / 'check.c', directory / 'check'
            c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', '-I', str(ROOT / 'tools/native'), str(c),
                            '-ldl', '-o', str(binary)], check=True, capture_output=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(profiles) * len(cases) * 5)
        observed, kinds = {}, {}
        for line in lines:
            if line.startswith('kind '):
                _, profile, case, kind = line.split()
                kinds[int(profile), int(case)] = int(kind)
            else:
                _, profile, case, parameter, payload = line.split(' ', 4)
                observed[int(profile), int(case), int(parameter)] = bytes.fromhex(payload)
        self.assertEqual(len(observed), len(profiles) * len(cases) * 4)
        for index, profile in enumerate(profiles):
            baseline = [profile['parameters'][pid] for pid in dmg.PIDS]
            for case_index, case in enumerate(cases):
                self.assertEqual(kinds[index, case_index], canonical_kind(case), case)
                expected = expected_state(profile, case, legacy, legacy_preamp, ten, auto, manual)
                actual = [observed[index, case_index, parameter] for parameter in range(4)]
                self.assertEqual(actual, expected, (profile['name'], case))
                self.assertEqual(actual[2], baseline[2], (profile['name'], case, 'pregain changed'))
                if canonical_kind(case) == 0:
                    self.assertEqual(actual, baseline, (profile['name'], case, 'flat must restore exact factory'))
                    continue
                config = records(actual[3])
                if profile['name'] == 'media_shared':
                    self.assertEqual([row[:2] for row in config], [(2, 0), (4, 0)])
                    self.assertEqual(config[1][2][0], records(baseline[3])[1][2][0])
                    self.assertEqual(config[0][2], config[1][2][1:])
                    self.assertEqual(actual[1], baseline[1])
                elif profile['ull']:
                    self.assertEqual(config[0][2][0], records(baseline[3])[0][2][0])
                    self.assertEqual(config[1], (0xfffffff8, 0xffff0007, [config[0][2][0]]))
                    self.assertEqual(actual[1], baseline[1])
                else:
                    # A deliberate boost with Manual0 uses only the exact
                    # reciprocal of dormant pregain, never an Auto margin.
                    if case[0] == 4 and case[2] == 1 and case[3] == 0:
                        pregain = struct.unpack_from('<I', baseline[2], 12)[0]
                        scalar = config[0][2][0][0][0]
                        self.assertEqual(scalar, (2**57) // pregain)
                        self.assertLessEqual(Fraction(pregain * scalar, 2**57), 1)
                        self.assertAlmostEqual(float(Fraction(pregain * scalar, 2**57)), 1, places=9)


if __name__ == '__main__':
    unittest.main()
