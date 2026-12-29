#!/usr/bin/env python3
"""Generate exact Pocket DS speaker EQ baselines; never contacts a device.

The tables are read from the Pocket DS 1226 calibration, which has the Pocket
S mini's graph with its own tuning. They cover the two ULL filter stages, the
Media filter stage and the Primary (game) filter stage, as IDs 28..31.

The ULL stages and the Media stage have the S mini's bytes. The Primary stage
differs from the S mini's: it is switched off at the factory, with both channel
records present (left on, right off), a dormant 0.501 pregain and four unity
stages. That is the shape of the Media stage and of the DMG Primary stage, and
the engine enables it the same way, with the same level compensation. There is
no Primary bass cut and no active Primary pregain on this device.

For every calibration file the helper accepts for this firmware (masks 0..63),
this script proves the 16 parameters equal the stock ones, except the ULL
configuration under the ULL bass flag, which must equal the bypass payload.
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
SOURCE = ROOT / 'diagnostics/pocket-ds-20261228/vendor/QRD_DVT_acdb_cal.acdb'
PIDS = (0x08001026, 0x08001020, 0x08001021, 0x08001022)
PROFILES = (
    ('ull1', 0xb000004c, 0x42f6, 1),
    ('ull2', 0xb000004d, 0x42f9, 1),
    ('media_shared', 0xb0000008, 0x40e5, 0),
    ('primary', 0xb0000025, 0x40e6, 0),
)
# Independent complete graph tuple specification, keyed by local profile index.
STREAMS = (((0xa1000011, 1),), ((0xa1000011, 2),),
           ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1)),
           ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1)))
OUT = ROOT / 'tools/native/eq_ds_profiles.h'
PROOF = ROOT / 'diagnostics/system-eq-investigation/eq-ds-fixture-proof.json'
DORMANT_PREGAIN_Q27 = 67243082
ULL_BASS_BYPASS = 8
MEDIA_GAIN_UNITY = 16


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def pinned_source_sha():
    import patch_mbdrc_expander_ds as ds
    return ds.SOURCE_SHA256


def selected_parameters(db):
    owners = {(sg, miid) for _, sg, miid, _ in PROFILES}
    rows = [row for row in db.calibrations() if (row.subgraph, row.instance) in owners and row.parameter in PIDS]
    result = {(row.subgraph, row.instance, row.parameter, row.keys): row.payload for row in rows}
    assert len(rows) == len(result) == 16 and all(not key[3] for key in result)
    return result


def accepted_hashes():
    text = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
    rows = re.findall(r'\{"(\w+)", "([0-9a-f]{64})", (\d+)u\}', text)
    result = {int(mask): digest for name, digest, mask in rows if name == 'ds1226'}
    # Masks 32 to 63 are the same files with the ULL volume stage's unkeyed rows left out (0.8.1).
    assert sorted(result) == list(range(64)), 'Unexpected Pocket DS factory DSP hash table'
    return result


def header_bytes(name):
    text = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
    body = re.search(name + r'\[\d+\] = \{([0-9,]+)\}', text).group(1)
    return bytes(int(v) for v in body.split(','))


def bypass_config():
    return header_bytes('eq_factory_ull_bypass_config')


def variant_proof(stock):
    rows = []
    folder = ROOT / 'app/src/main/assets/payload/config/ds1226'
    bypass = bypass_config()
    for mask, digest in sorted(accepted_hashes().items()):
        path = SOURCE if not mask & 31 else folder / f'QRD_DVT_acdb_cal.expander_{mask & 31}.acdb'
        raw = path.read_bytes()
        if mask & 32:
            raw = ull_open.opened(folder, raw)
        assert sha256(raw) == digest, f'Unexpected Pocket DS calibration for mask {mask}'
        db = Acdb(raw)
        actual = selected_parameters(db)
        expected = dict(stock)
        if mask & ULL_BASS_BYPASS:
            for _, sg, miid, _ in PROFILES[:2]:
                expected[(sg, miid, 0x08001022, ())] = bypass
        # The Media level flag changes a Gain module only; no filter stage parameter moves.
        assert actual == expected, f'Pocket DS mask {mask} changes an EQ parameter'
        rows.append({'mask': mask, 'sha256': digest, 'eq_parameters_as_expected': True,
                     'ull_configuration': 'bypass' if mask & ULL_BASS_BYPASS else 'stock'})
    return rows


def read_profiles():
    raw = SOURCE.read_bytes()
    assert sha256(raw) == pinned_source_sha(), 'Unexpected Pocket DS source calibration'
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
        pregain = struct.pack('<4I', 1, 0xfffffffe if ull else 6,
                              0xffff0007 if ull else 0, 2**27 if ull else DORMANT_PREGAIN_Q27)
        assert parameters[PIDS[2]] == pregain
        if name == 'primary':
            # Switched off. Left on, right off; four unity stages on L+R. Nothing to preserve.
            assert parameters[PIDS[1]] == struct.pack('<7I', 2, 2, 0, 1, 4, 0, 0)
            config = parameters[PIDS[3]]
            assert config == (struct.pack('<IIIHH', 1, 6, 0, 0, 4) + struct.pack('<5i', 1 << 30, 0, 0, 0, 0) * 4
                              + struct.pack('<4h', 2, 2, 2, 2)) and len(config) == 104
        elif not ull:
            # Left on, right off; one unity stage on both channels. Nothing to preserve.
            assert parameters[PIDS[1]] == struct.pack('<7I', 2, 2, 0, 1, 4, 0, 0)
            assert parameters[PIDS[3]] == bytes.fromhex('0100000006000000000000000000010000000040'
                                                         '0000000000000000000000000000000002000000')
        profiles.append({'name': name, 'sg': sg, 'miid': miid, 'enabled': enabled,
                         'ull': ull, 'parameters': parameters})
        actual = {tuple(sorted(keys)) for keys, subgraphs in graphs if sg in subgraphs}
        expected = set()
        for stream, instance in STREAMS[index]:
            keys = {0xa1000000: stream, 0xa2000000: 0xa2000001, 0xab000000: instance}
            if not ull:
                keys[0xac000000] = 0xac000002
            expected.add(tuple(sorted(keys.items())))
        assert actual == expected, 'Unexpected Pocket DS speaker graph scope'
        patterns.extend({'profile': index, 'keys': list(keys)} for keys in sorted(actual))
    assert len(patterns) == len({tuple(p['keys']) for p in patterns}) == 9
    return profiles, patterns, variant_proof(selected)


def render_header():
    profiles, patterns, variants = read_profiles()
    text = '''/* Generated by tools/eq_generate_ds_fixtures.py. Exact Pocket DS 1226 speaker baselines.
   Local profile indexes; the helper appends them after the S2 Pro IDs (28..31). */
#ifndef DS1226_EQ_PROFILES_H
#define DS1226_EQ_PROFILES_H
#include "eq_profiles.h"
#define DS1226_EQ_PROFILE_COUNT 4
#define DS1226_EQ_GRAPH_PATTERN_COUNT 9
#define DS1226_EQ_ULL1_PROFILE 0
#define DS1226_EQ_ULL2_PROFILE 1
#define DS1226_EQ_MEDIA_PROFILE 2
#define DS1226_EQ_PRIMARY_PROFILE 3
'''
    for i, profile in enumerate(profiles):
        for p, pid in enumerate(PIDS):
            text += f'static const unsigned char ds1226_eq_profile_{i}_param_{p}[]={{'
            text += ','.join(str(value) for value in profile['parameters'][pid]) + '};\n'
    text += 'static const struct dmg_eq_profile ds1226_eq_profiles[4]={\n'
    for i, profile in enumerate(profiles):
        text += '  {"' + profile['name'] + '",' + hex(profile['sg']) + ',' + hex(profile['miid']) + ',' + str(profile['enabled']) + ',\n    {'
        text += ','.join(f'ds1226_eq_profile_{i}_param_{p}' for p in range(4)) + '},{'
        text += ','.join(str(len(profile['parameters'][pid])) for pid in PIDS) + '}},\n'
    text += '};\nstatic const struct dmg_eq_graph_pattern ds1226_eq_graph_patterns[9]={\n'
    for pattern in patterns:
        keys, values = zip(*pattern['keys'])
        padded_keys = list(keys) + [0] * (4 - len(keys))
        padded_values = list(values) + [0] * (4 - len(keys))
        text += '  {' + str(pattern['profile']) + ',' + str(len(keys)) + ',{'
        text += ','.join(hex(v) for v in padded_keys) + '},{' + ','.join(hex(v) for v in padded_values) + '}},\n'
    text += '''};
/* ULL preserves one wildcard factory stage, as on the DMG. The Media stage and
   the Primary stage are globally disabled with a dormant 0.501 pregain, like
   the DMG Primary stage: enabling one uses the same compensation inside the
   headroom stage. No pregain is ever written. Restore every parameter byte
   exactly. */
#endif
'''
    proof = {'scope': 'Offline source-bound Pocket DS fixtures. No live DSP writes or acoustic verification.',
             'profile': 'Pocket DS / AR11 / 01.00_20261226_private_user',
             'source': str(SOURCE.relative_to(ROOT)), 'source_sha256': pinned_source_sha(),
             'expected_global_profile_indexes': [28, 29, 30, 31],
             'primary_stage': '0xb0000025/0x40e6 is switched off at the factory with 4 unity stages and a dormant -6 dB pregain; the EQ enables it with the level compensation of the Media stage.',
             'profiles': [], 'exact_graph_patterns': [
                 {**pattern, 'keys': [[hex(k), hex(v)] for k, v in pattern['keys']]}
                 for pattern in patterns],
             'accepted_calibrations': variants,
             'dormant_pregain': {'q27': DORMANT_PREGAIN_Q27, 'db': 20 * math.log10(DORMANT_PREGAIN_Q27 / 2**27),
                                       'media_and_primary_globally_disabled': True,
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
        assert OUT.read_text() == text, 'Pocket DS profile header is stale'
        assert PROOF.read_text() == encoded, 'Pocket DS profile proof is stale'
    else:
        OUT.write_text(text, newline='\n')
        PROOF.write_text(encoded, newline='\n')
    print('Verified Pocket DS 1226: 4 profiles, 9 speaker graph patterns, 16 baseline parameters, 64 accepted calibrations.')


if __name__ == '__main__':
    main()
