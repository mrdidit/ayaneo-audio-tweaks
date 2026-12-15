#!/usr/bin/env python3
"""Generate exact Pocket S2 Pro speaker EQ baselines; never contacts a device.

The tables are read from the S2 Pro 1126 calibration. They cover the two ULL
filter stages, the Media filter stage 0x40e5 and the Primary (game) filter stage.

ULL: the two stages hold the DMG's own payload (one wildcard bass shelf, unity
pregain); the EQ keeps that stage ahead of its own unless the bass flag loaded
the bypass payload.

Media: 0x40e5 is switched off at the factory with a dormant 0.501 pregain and
four dormant factory stages (a high-pass and three unity stages), like the
ACE's Media stages. The engine enables it with the DMG Primary stage's level
compensation and writes its own stages only. The factory's active tuning
filter 0x434f on the same path is a different module and is never touched.

Primary: 0x433b is switched on with unity pregain and one factory stage (a bass
shelf). Like the S mini Primary stage, the EQ keeps the factory stages of the
selected calibration ahead of its own; the bass flag loads one unity stage.

For every calibration file the helper accepts for this firmware (masks 0..63),
this script proves the 16 parameters equal the stock ones, except the ULL and
Primary configurations under the bass flag, which must equal the bypass payloads.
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
SOURCE = ROOT / 'diagnostics/pocket-s2-pro-20261214/QRD_acdb_cal.acdb'
PIDS = (0x08001026, 0x08001020, 0x08001021, 0x08001022)
PROFILES = (
    ('ull1', 0xb000004c, 0x433c, 1),
    ('ull2', 0xb000004d, 0x433e, 1),
    ('media_shared', 0xb0000008, 0x40e5, 0),
    ('primary', 0xb0000025, 0x433b, 1),
)
# Independent complete graph tuple specification, keyed by local profile index.
STREAMS = (((0xa1000011, 1),), ((0xa1000011, 2),),
           ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1)),
           ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1)))
OUT = ROOT / 'tools/native/eq_s2pro_profiles.h'
PROOF = ROOT / 'diagnostics/system-eq-investigation/eq-s2pro-fixture-proof.json'
DORMANT_PREGAIN_Q27 = 67243082
# The DMG's ULL filter configuration; the S2 Pro's two ULL stages hold the same bytes.
STOCK_ULL = bytes.fromhex(
    '01000000feffffff0700ffff0000010079679c3d95e93288ab58483a459d6988d5731b3802000000')
ULL_BASS_BYPASS = 8
MEDIA_GAIN_UNITY = 16


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def pinned_source_sha():
    import patch_mbdrc_expander_s2pro as s2pro
    return s2pro.SOURCE_SHA256


def selected_parameters(db):
    owners = {(sg, miid) for _, sg, miid, _ in PROFILES}
    rows = [row for row in db.calibrations() if (row.subgraph, row.instance) in owners and row.parameter in PIDS]
    result = {(row.subgraph, row.instance, row.parameter, row.keys): row.payload for row in rows}
    assert len(rows) == len(result) == 16 and all(not key[3] for key in result)
    return result


def accepted_hashes():
    text = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
    rows = re.findall(r'\{"(\w+)", "([0-9a-f]{64})", (\d+)u\}', text)
    result = {int(mask): digest for name, digest, mask in rows if name == 's2pro1126'}
    # Masks 32 to 63 are the same files with the ULL volume stage's unkeyed rows left out (0.8.1).
    assert sorted(result) == list(range(64)), 'Unexpected S2 Pro factory DSP hash table'
    return result


def header_bytes(name):
    text = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
    body = re.search(name + r'\[\d+\] = \{([0-9,]+)\}', text).group(1)
    return bytes(int(v) for v in body.split(','))


def bypass_config():
    return header_bytes('eq_factory_ull_bypass_config')


def variant_proof(stock):
    rows = []
    folder = ROOT / 'app/src/main/assets/payload/config/s2pro1126'
    bypass = bypass_config()
    primary_bypass = header_bytes('eq_factory_smini_primary_bypass_config')
    for mask, digest in sorted(accepted_hashes().items()):
        path = SOURCE if not mask & 31 else folder / f'QRD_DVT_acdb_cal.expander_{mask & 31}.acdb'
        raw = path.read_bytes()
        if mask & 32:
            raw = ull_open.opened(folder, raw)
        assert sha256(raw) == digest, f'Unexpected S2 Pro calibration for mask {mask}'
        db = Acdb(raw)
        actual = selected_parameters(db)
        expected = dict(stock)
        if mask & ULL_BASS_BYPASS:
            for _, sg, miid, _ in PROFILES[:2]:
                expected[(sg, miid, 0x08001022, ())] = bypass
            expected[(0xb0000025, 0x433b, 0x08001022, ())] = primary_bypass
        # The Media level flag changes a Gain module only: no filter stage parameter.
        assert actual == expected, f'S2 Pro mask {mask} changes an EQ parameter'
        rows.append({'mask': mask, 'sha256': digest, 'eq_parameters_as_expected': True,
                     'ull_and_primary_configuration': 'bypass' if mask & ULL_BASS_BYPASS else 'stock'})
    return rows


def read_profiles():
    raw = SOURCE.read_bytes()
    assert sha256(raw) == pinned_source_sha(), 'Unexpected S2 Pro source calibration'
    db = Acdb(raw)
    inventory = module_inventory(db)
    selected = selected_parameters(db)
    graphs = db.graphs()
    profiles, patterns = [], []
    for index, (name, sg, miid, enabled) in enumerate(PROFILES):
        assert [row for row in inventory if (row[0], row[3]) == (sg, miid)] == [(sg, 2, 0x07001014, miid)]
        parameters = {pid: selected[(sg, miid, pid, ())] for pid in PIDS}
        assert parameters[PIDS[0]] == struct.pack('<I', enabled)
        ull = index < 2
        if ull:
            # One wildcard record: on, unity pregain, the DMG's bass shelf.
            assert parameters[PIDS[1]] == struct.pack('<4I', 1, 0xfffffffe, 0xffff0007, 1)
            assert parameters[PIDS[2]] == struct.pack('<4I', 1, 0xfffffffe, 0xffff0007, 2**27)
            assert parameters[PIDS[3]] == STOCK_ULL
        elif name == 'primary':
            # On L+R with unity pregain; one factory stage (a bass shelf) in one record.
            assert parameters[PIDS[1]] == struct.pack('<4I', 1, 6, 0, 1)
            assert parameters[PIDS[2]] == struct.pack('<4I', 1, 6, 0, 2**27)
            config = parameters[PIDS[3]]
            assert len(config) == 40 and struct.unpack_from('<IIIHH', config) == (1, 6, 0, 0, 1)
            assert struct.unpack_from('<hh', config, 36) == (2, 0)
        else:
            # Off; one L+R record with a dormant pregain and four dormant factory stages.
            assert parameters[PIDS[1]] == struct.pack('<4I', 1, 6, 0, 1)
            assert parameters[PIDS[2]] == struct.pack('<4I', 1, 6, 0, DORMANT_PREGAIN_Q27)
            config = parameters[PIDS[3]]
            assert len(config) == 104 and struct.unpack_from('<IIIHH', config) == (1, 6, 0, 0, 4)
            assert struct.unpack_from('<4h', config, 96) == (2, 2, 2, 2)
        profiles.append({'name': name, 'sg': sg, 'miid': miid, 'enabled': enabled,
                         'ull': ull, 'parameters': parameters})
        actual = {tuple(sorted(keys)) for keys, subgraphs in graphs if sg in subgraphs}
        expected = set()
        for stream, instance in STREAMS[index]:
            keys = {0xa1000000: stream, 0xa2000000: 0xa2000001, 0xab000000: instance}
            if not ull:
                keys[0xac000000] = 0xac000002
            expected.add(tuple(sorted(keys.items())))
        assert actual == expected, 'Unexpected S2 Pro speaker graph scope'
        patterns.extend({'profile': index, 'keys': list(keys)} for keys in sorted(actual))
    assert len(patterns) == len({tuple(p['keys']) for p in patterns}) == 9
    return profiles, patterns, variant_proof(selected)


def render_header():
    profiles, patterns, variants = read_profiles()
    text = '''/* Generated by tools/eq_generate_s2pro_fixtures.py. Exact Pocket S2 Pro 1126 speaker baselines.
   Local profile indexes; the helper appends them after the ACE IDs (24..27). */
#ifndef S2PRO1126_EQ_PROFILES_H
#define S2PRO1126_EQ_PROFILES_H
#include "eq_profiles.h"
#define S2PRO1126_EQ_PROFILE_COUNT 4
#define S2PRO1126_EQ_GRAPH_PATTERN_COUNT 9
#define S2PRO1126_EQ_ULL1_PROFILE 0
#define S2PRO1126_EQ_ULL2_PROFILE 1
#define S2PRO1126_EQ_MEDIA_PROFILE 2
#define S2PRO1126_EQ_PRIMARY_PROFILE 3
'''
    for i, profile in enumerate(profiles):
        for p, pid in enumerate(PIDS):
            text += f'static const unsigned char s2pro1126_eq_profile_{i}_param_{p}[]={{'
            text += ','.join(str(value) for value in profile['parameters'][pid]) + '};\n'
    text += 'static const struct dmg_eq_profile s2pro1126_eq_profiles[4]={\n'
    for i, profile in enumerate(profiles):
        text += '  {"' + profile['name'] + '",' + hex(profile['sg']) + ',' + hex(profile['miid']) + ',' + str(profile['enabled']) + ',\n    {'
        text += ','.join(f's2pro1126_eq_profile_{i}_param_{p}' for p in range(4)) + '},{'
        text += ','.join(str(len(profile['parameters'][pid])) for pid in PIDS) + '}},\n'
    text += '};\nstatic const struct dmg_eq_graph_pattern s2pro1126_eq_graph_patterns[9]={\n'
    for pattern in patterns:
        keys, values = zip(*pattern['keys'])
        padded_keys = list(keys) + [0] * (4 - len(keys))
        padded_values = list(values) + [0] * (4 - len(keys))
        text += '  {' + str(pattern['profile']) + ',' + str(len(keys)) + ',{'
        text += ','.join(hex(v) for v in padded_keys) + '},{' + ','.join(hex(v) for v in padded_values) + '}},\n'
    text += '''};
/* ULL preserves one wildcard factory stage, as on the DMG. The Media stage is
   globally disabled with a dormant 0.501 pregain and dormant factory stages,
   like the ACE's Media stages: enabling it uses the DMG Primary compensation
   inside the headroom stage and writes our stages only. The Primary stage is
   enabled with one factory stage and unity pregain: the factory stages of the
   selected calibration run first, then ours. No pregain is ever written.
   Restore every parameter byte exactly. */
#endif
'''
    proof = {'scope': 'Offline source-bound S2 Pro fixtures. No live DSP writes or acoustic verification.',
             'profile': 'Pocket S2 Pro / (no device type) / 01.00_20251126_private_user',
             'source': str(SOURCE.relative_to(ROOT)), 'source_sha256': pinned_source_sha(),
             'expected_global_profile_indexes': [24, 25, 26, 27],
             'primary_stage': '0xb0000025/0x433b is enabled at the factory with 1 factory stage and unity pregain; the EQ keeps the factory stages of the selected calibration ahead of its own.',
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
        assert OUT.read_text() == text, 'S2 Pro profile header is stale'
        assert PROOF.read_text() == encoded, 'S2 Pro profile proof is stale'
    else:
        OUT.write_text(text, newline='\n')
        PROOF.write_text(encoded, newline='\n')
    print('Verified S2 Pro 1126: 4 profiles, 9 speaker graph patterns, 16 baseline parameters, 64 accepted calibrations.')


if __name__ == '__main__':
    main()
