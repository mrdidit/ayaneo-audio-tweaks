#!/usr/bin/env python3
"""Generate exact Pocket ACE speaker EQ baselines; never contacts a device.

The tables are read from the Pocket ACE 0728 calibration. Its speaker graphs
are the Pocket EVO's (same subgraphs and streams), with its own filter stages:

- Primary (game, low latency): switched off at the factory, both channels off,
  unity pregain and one unity stage. Like the EVO's disabled stages, the EQ
  switches it on with its own stages only.
- ULL 1 and 2: switched on with one factory bass shelf on every channel, as on
  the EVO, with the ACE's own coefficients. The EQ keeps it ahead of its own.
- The three Media stages (shared, offload, deep buffer): switched off at the
  factory with a dormant 0.501 pregain, like the DMG Primary stage. Enabling
  one uses the same level compensation inside the headroom stage. Their
  dormant factory stages stay dormant.

For every calibration file the helper accepts for this firmware (masks 0..31),
this script proves the 24 parameters equal the stock ones, except the ULL
configuration under the ULL bass flag, which must equal the ACE bypass payload.
"""
import argparse
import hashlib
import json
import math
import re
import struct
from pathlib import Path

from patch_mbdrc_expander import Acdb
from patch_mbdrc_expander_groups import module_inventory

import patch_ull_open_level as ull_open  # noqa: E402
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'diagnostics/pocket-ace-20261212/QRD_DVT_acdb_cal.acdb'
PIDS = (0x08001026, 0x08001020, 0x08001021, 0x08001022)
PROFILES = (
    ('primary', 0xb0000025, 0x40e6, 0),
    ('ull1', 0xb000004c, 0x4310, 1),
    ('ull2', 0xb000004d, 0x4311, 1),
    ('media_shared', 0xb0000008, 0x40e5, 0),
    ('media_offload', 0xb000009a, 0x42fc, 0),
    ('media_deep_buffer', 0xb000009c, 0x4308, 0),
)
# Independent complete graph tuple specification, keyed by local profile index.
STREAMS = (((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1)),
           ((0xa1000011, 1),), ((0xa1000011, 2),),
           ((0xa1000001, 2), (0xa100000f, 1)),
           ((0xa100000a, 1),),
           ((0xa1000001, 1),))
OUT = ROOT / 'tools/native/eq_ace_profiles.h'
PROOF = ROOT / 'diagnostics/system-eq-investigation/eq-ace-fixture-proof.json'
DORMANT_PREGAIN_Q27 = 67243082
UNITY_Q27 = 2**27
ULL_BASS_BYPASS = 8
UNITY_STAGE = bytes.fromhex('0100000006000000000000000000010000000040'
                            '0000000000000000000000000000000002000000')


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def pinned_source_sha():
    import patch_mbdrc_expander_ace as ace
    return ace.SOURCE_SHA256


def selected_parameters(db):
    owners = {(sg, miid) for _, sg, miid, _ in PROFILES}
    rows = [row for row in db.calibrations() if (row.subgraph, row.instance) in owners and row.parameter in PIDS]
    result = {(row.subgraph, row.instance, row.parameter, row.keys): row.payload for row in rows}
    assert len(rows) == len(result) == 24 and all(not key[3] for key in result)
    return result


def accepted_hashes():
    text = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
    rows = re.findall(r'\{"(\w+)", "([0-9a-f]{64})", (\d+)u\}', text)
    result = {int(mask): digest for name, digest, mask in rows if name == 'ace0728'}
    # Masks 32 to 63 are the same files with the ULL volume stage's unkeyed rows left out (0.8.1).
    assert sorted(result) == list(range(64)), 'Unexpected ACE factory DSP hash table'
    return result


def header_bytes(name):
    text = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
    body = re.search(name + r'\[\d+\] = \{([0-9,]+)\}', text).group(1)
    return bytes(int(v) for v in body.split(','))


def variant_proof(stock):
    rows = []
    folder = ROOT / 'app/src/main/assets/payload/config/ace0728'
    bypass = header_bytes('eq_factory_ace_ull_bypass_config')
    for mask, digest in sorted(accepted_hashes().items()):
        path = SOURCE if not mask & 31 else folder / f'QRD_DVT_acdb_cal.expander_{mask & 31}.acdb'
        raw = path.read_bytes()
        if mask & 32:
            raw = ull_open.opened(folder, raw)
        assert sha256(raw) == digest, f'Unexpected ACE calibration for mask {mask}'
        actual = selected_parameters(Acdb(raw))
        expected = dict(stock)
        if mask & ULL_BASS_BYPASS:
            for _, sg, miid, _ in PROFILES[1:3]:
                expected[(sg, miid, 0x08001022, ())] = bypass
        assert actual == expected, f'ACE mask {mask} changes an EQ parameter'
        rows.append({'mask': mask, 'sha256': digest, 'eq_parameters_as_expected': True,
                     'ull_configuration': 'bypass' if mask & ULL_BASS_BYPASS else 'stock'})
    return rows


def read_profiles():
    raw = SOURCE.read_bytes()
    assert sha256(raw) == pinned_source_sha(), 'Unexpected ACE source calibration'
    db = Acdb(raw)
    inventory = module_inventory(db)
    selected = selected_parameters(db)
    graphs = db.graphs()
    profiles, patterns = [], []
    for index, (name, sg, miid, enabled) in enumerate(PROFILES):
        assert [row for row in inventory if (row[0], row[3]) == (sg, miid)] == [(sg, 2, 0x07001014, miid)]
        parameters = {pid: selected[(sg, miid, pid, ())] for pid in PIDS}
        assert parameters[PIDS[0]] == struct.pack('<I', enabled)
        ull = index in (1, 2)
        config = parameters[PIDS[3]]
        if ull:
            # One factory stage on every channel; unity pregain. The EVO's shape.
            assert parameters[PIDS[1]] == struct.pack('<4I', 1, 0xfffffffe, 0xffff0007, 1)
            assert parameters[PIDS[2]] == struct.pack('<4I', 1, 0xfffffffe, 0xffff0007, UNITY_Q27)
            assert len(config) == 40 and struct.unpack_from('<IIIHH', config) == (1, 0xfffffffe, 0xffff0007, 0, 1)
        elif name == 'primary':
            # Off, both channels off, unity pregain, one unity stage: nothing to preserve.
            assert parameters[PIDS[1]] == struct.pack('<4I', 1, 6, 0, 0)
            assert parameters[PIDS[2]] == struct.pack('<4I', 1, 6, 0, UNITY_Q27)
            assert config == UNITY_STAGE
        else:
            # Off, with a dormant 0.501 pregain on L+R. The stages stay dormant.
            assert parameters[PIDS[2]] == struct.pack('<4I', 1, 6, 0, DORMANT_PREGAIN_Q27)
            if name == 'media_deep_buffer':
                assert parameters[PIDS[1]] == struct.pack('<7I', 2, 4, 0, 1, 2, 0, 0)
                assert len(config) == 116 and struct.unpack_from('<I', config) == (2,)
            else:
                assert parameters[PIDS[1]] == struct.pack('<4I', 1, 6, 0, 1)
                assert len(config) == 60 and struct.unpack_from('<IIIHH', config) == (1, 6, 0, 0, 2)
        profiles.append({'name': name, 'sg': sg, 'miid': miid, 'enabled': enabled,
                         'ull': ull, 'parameters': parameters})
        actual = {tuple(sorted(keys)) for keys, subgraphs in graphs if sg in subgraphs}
        expected = set()
        for stream, instance in STREAMS[index]:
            keys = {0xa1000000: stream, 0xa2000000: 0xa2000001, 0xab000000: instance}
            if not ull:
                keys[0xac000000] = 0xac000002
            expected.add(tuple(sorted(keys.items())))
        assert actual == expected, 'Unexpected ACE speaker graph scope'
        patterns.extend({'profile': index, 'keys': list(keys)} for keys in sorted(actual))
    assert len(patterns) == len({tuple(p['keys']) for p in patterns}) == 9
    return profiles, patterns, variant_proof(selected)


def render_header():
    profiles, patterns, variants = read_profiles()
    text = '''/* Generated by tools/eq_generate_ace_fixtures.py. Exact Pocket ACE 0728 speaker baselines.
   Local profile indexes; the helper appends them after the FIT Elite IDs (18..23). */
#ifndef ACE0728_EQ_PROFILES_H
#define ACE0728_EQ_PROFILES_H
#include "eq_profiles.h"
#define ACE0728_EQ_PROFILE_COUNT 6
#define ACE0728_EQ_GRAPH_PATTERN_COUNT 9
#define ACE0728_EQ_PRIMARY_PROFILE 0
#define ACE0728_EQ_ULL1_PROFILE 1
#define ACE0728_EQ_ULL2_PROFILE 2
#define ACE0728_EQ_MEDIA_SHARED_PROFILE 3
#define ACE0728_EQ_MEDIA_OFFLOAD_PROFILE 4
#define ACE0728_EQ_MEDIA_DEEP_BUFFER_PROFILE 5
'''
    for i, profile in enumerate(profiles):
        for p, pid in enumerate(PIDS):
            text += f'static const unsigned char ace0728_eq_profile_{i}_param_{p}[]={{'
            text += ','.join(str(value) for value in profile['parameters'][pid]) + '};\n'
    text += 'static const struct dmg_eq_profile ace0728_eq_profiles[6]={\n'
    for i, profile in enumerate(profiles):
        text += '  {"' + profile['name'] + '",' + hex(profile['sg']) + ',' + hex(profile['miid']) + ',' + str(profile['enabled']) + ',\n    {'
        text += ','.join(f'ace0728_eq_profile_{i}_param_{p}' for p in range(4)) + '},{'
        text += ','.join(str(len(profile['parameters'][pid])) for pid in PIDS) + '}},\n'
    text += '};\nstatic const struct dmg_eq_graph_pattern ace0728_eq_graph_patterns[9]={\n'
    for pattern in patterns:
        keys, values = zip(*pattern['keys'])
        padded_keys = list(keys) + [0] * (4 - len(keys))
        padded_values = list(values) + [0] * (4 - len(keys))
        text += '  {' + str(pattern['profile']) + ',' + str(len(keys)) + ',{'
        text += ','.join(hex(v) for v in padded_keys) + '},{' + ','.join(hex(v) for v in padded_values) + '}},\n'
    text += '''};
/* ULL preserves one wildcard factory stage, as on the EVO. Primary is switched
   off with unity pregain: user stages only. The three Media stages are switched
   off with a dormant 0.501 pregain, like the DMG Primary stage: enabling one
   uses the same compensation inside the headroom stage, and their dormant
   factory stages stay dormant. No pregain is ever written. Restore every
   parameter byte exactly. */
#endif
'''
    proof = {'scope': 'Offline source-bound Pocket ACE fixtures. No live DSP writes or acoustic verification.',
             'profile': 'Pocket ACE / AR06 / 01.00_20250728_private_user',
             'source_sha256': pinned_source_sha(),
             'expected_global_profile_indexes': [18, 19, 20, 21, 22, 23],
             'profiles': [], 'exact_graph_patterns': [
                 {**pattern, 'keys': [[hex(k), hex(v)] for k, v in pattern['keys']]}
                 for pattern in patterns],
             'accepted_calibrations': variants,
             'media_dormant_pregain': {'q27': DORMANT_PREGAIN_Q27, 'db': 20 * math.log10(DORMANT_PREGAIN_Q27 / 2**27),
                                       'media_globally_disabled': True,
                                       'compensation_q30': (2**57) // DORMANT_PREGAIN_Q27}}
    for index, profile in enumerate(profiles):
        proof['profiles'].append({'local_index': index, 'name': profile['name'],
                                  'sg': hex(profile['sg']), 'miid': hex(profile['miid']),
                                  'module': '0x07001014', 'domain': 2,
                                  'module_enabled': profile['enabled'], 'ull': profile['ull'],
                                  'parameters': [{'pid': hex(pid), 'bytes': len(profile['parameters'][pid]),
                                                  'payload_hex': profile['parameters'][pid].hex()}
                                                 for pid in PIDS]})
    return text, proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    text, proof = render_header()
    encoded = json.dumps(proof, indent=2) + '\n'
    if args.check:
        assert OUT.read_text() == text, 'ACE profile header is stale'
        assert PROOF.read_text() == encoded, 'ACE profile proof is stale'
    else:
        OUT.write_text(text, newline='\n')
        PROOF.write_text(encoded, newline='\n')
    print('Verified Pocket ACE 0728: 6 profiles, 9 speaker graph patterns, 24 baseline parameters, 64 accepted calibrations.')


if __name__ == '__main__':
    main()
