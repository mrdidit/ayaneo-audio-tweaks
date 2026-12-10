#!/usr/bin/env python3
"""Generate exact Pocket FIT Elite (01.00_20260409) speaker EQ baselines; never contacts a device.

Four filter stages, appended after the S mini IDs (14..17):
  ull1   b000004c / 0x4a1a  added by tools/fitelite_ull_stage.py to every installed calibration
  ull2   b000004d / 0x4a1b  (masks 1..31). No calibration row: the baseline is the SPF default,
                            read live on the Elite on 2026-12-09 (module on, channels off, 0 dB
                            pregain on two channel records, no stages).
  media_shared b0000008 / 0x40e5  factory: off, L+R channels on, dormant -6.02 dB pregain and the
                            same four-stage high-pass the Primary stage runs. Off at the factory, so
                            the EQ replaces its stages (the high-pass never ran on Media) and
                            compensates the dormant pregain, like the S mini Media stage.
  primary b0000025 / 0x40e6  factory: on, four stages (high-pass first), active -6.02 dB pregain.
                            The EQ keeps the four stages of the selected calibration ahead of its own,
                            like the S mini Primary stage. Mask bit 8 makes the first one unity and
                            bit 16 the pregain 0 dB (tools/patch_fitelite.py).
For every calibration the helper accepts for this firmware this script proves the 16 parameters
equal the expected ones.
"""
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

from patch_mbdrc_expander import Acdb
from patch_mbdrc_expander_groups import module_inventory
import patch_fitelite as fit

ROOT = Path(__file__).resolve().parents[1]
PIDS = (0x08001026, 0x08001020, 0x08001021, 0x08001022)
PROFILES = (
    ('ull1', 0xb000004c, 0x4a1a, 1),
    ('ull2', 0xb000004d, 0x4a1b, 1),
    ('media_shared', 0xb0000008, 0x40e5, 0),
    ('primary', 0xb0000025, 0x40e6, 1),
)
STREAMS = (((0xa1000011, 1),), ((0xa1000011, 2),),
           ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1)),
           ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1)))
OUT = ROOT / 'tools/native/eq_fitelite_profiles.h'
PROOF = ROOT / 'diagnostics/system-eq-investigation/eq-fitelite-fixture-proof.json'
ASSETS = ROOT / 'app/src/main/assets/payload/config/fitelite0409'
DORMANT_PREGAIN_Q27 = 67243082
PRIMARY_BASS_CUT = 8
MEDIA_LEVEL = 16
# Read live on the Elite, 2026-12-09, Dead Cells on ULL session 126, MSIIR 0x4a1a
# (diagnostics/pocket-fit-elite-20261209/verify/live-ullfilter-deadcells-session126.txt).
ULL_LIVE = {
    0x08001026: bytes.fromhex('01000000'),
    0x08001020: bytes.fromhex('01000000060000000000000000000000'),
    0x08001021: bytes.fromhex('02000000020000000000000000000008040000000000000000000008'),
    0x08001022: bytes.fromhex('02000000020000000000000000000000040000000000000000000000'),
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def accepted_hashes():
    text = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
    rows = re.findall(r'\{"(\w+)", "([0-9a-f]{64})", (\d+)u\}', text)
    result = {int(mask): digest for name, digest, mask in rows if name == 'fitelite0409'}
    assert sorted(result) == list(range(32)), 'Unexpected FIT Elite factory DSP hash table'
    return result


def selected_parameters(db):
    owners = {(sg, miid) for _, sg, miid, _ in PROFILES[2:]}
    rows = [r for r in db.calibrations() if (r.subgraph, r.instance) in owners and r.parameter in PIDS]
    result = {(r.subgraph, r.instance, r.parameter): r.payload for r in rows}
    assert len(rows) == len(result) == 8 and all(not r.keys for r in rows)
    return result


def primary_bypass(config):
    assert config.count(struct.pack('<5i', *fit.HIGH_PASS)) == 1
    return config.replace(struct.pack('<5i', *fit.HIGH_PASS), struct.pack('<5i', *fit.UNITY))


def variant_proof(stock):
    rows = []
    for mask, digest in sorted(accepted_hashes().items()):
        path = fit.SOURCE if not mask else ASSETS / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
        raw = path.read_bytes()
        assert sha256(raw) == digest, f'Unexpected FIT Elite calibration for mask {mask}'
        db = Acdb(raw)
        expected = dict(stock)
        if mask & PRIMARY_BASS_CUT:
            expected[(0xb0000025, 0x40e6, 0x08001022)] = primary_bypass(stock[(0xb0000025, 0x40e6, 0x08001022)])
        if mask & MEDIA_LEVEL:
            expected[(0xb0000025, 0x40e6, 0x08001021)] = struct.pack('<4I', 1, 6, 0, 2**27)
        assert selected_parameters(db) == expected, f'FIT Elite mask {mask} changes an EQ parameter'
        inventory = {(row[0], row[3]): row for row in module_inventory(db)}
        stage = all((sg, miid) in inventory for _, sg, miid, _ in PROFILES[:2])
        assert stage == bool(mask), f'FIT Elite mask {mask}: unexpected ULL stage presence'
        assert not [r for r in db.calibrations() if r.instance in (0x4a1a, 0x4a1b)]
        rows.append({'mask': mask, 'sha256': digest, 'eq_parameters_as_expected': True, 'ull_stage': stage,
                     'primary_configuration': 'bass_cut_unity' if mask & PRIMARY_BASS_CUT else 'stock',
                     'primary_pregain': 'unity' if mask & MEDIA_LEVEL else 'stock'})
    return rows


def read_profiles():
    raw = fit.SOURCE.read_bytes()
    assert sha256(raw) == fit.SOURCE_SHA256, 'Unexpected FIT Elite source calibration'
    stock = Acdb(raw)
    selected = selected_parameters(stock)
    staged = Acdb((ASSETS / 'QRD_DVT_acdb_cal.expander_31.acdb').read_bytes())
    inventory = module_inventory(staged)
    graphs = stock.graphs()
    profiles, patterns = [], []
    for index, (name, sg, miid, enabled) in enumerate(PROFILES):
        assert [row for row in inventory if (row[0], row[3]) == (sg, miid)] == [(sg, 2, 0x07001014, miid)], name
        ull = index < 2
        parameters = dict(ULL_LIVE) if ull else {pid: selected[(sg, miid, pid)] for pid in PIDS}
        assert parameters[PIDS[0]] == struct.pack('<I', enabled)
        if not ull:
            assert parameters[PIDS[1]] == struct.pack('<4I', 1, 6, 0, 1)
            assert parameters[PIDS[2]] == struct.pack('<4I', 1, 6, 0, DORMANT_PREGAIN_Q27)
            assert fit.filter_stages(parameters[PIDS[3]]) == [fit.HIGH_PASS, fit.UNITY, fit.UNITY, fit.UNITY]
        profiles.append({'name': name, 'sg': sg, 'miid': miid, 'enabled': enabled, 'ull': ull,
                         'parameters': parameters})
        actual = {tuple(sorted(keys)) for keys, subgraphs in graphs if sg in subgraphs}
        expected = set()
        for stream, instance in STREAMS[index]:
            keys = {0xa1000000: stream, 0xa2000000: 0xa2000001, 0xab000000: instance}
            if not ull:
                keys[0xac000000] = 0xac000002
            expected.add(tuple(sorted(keys.items())))
        assert actual == expected, 'Unexpected FIT Elite speaker graph scope'
        patterns.extend({'profile': index, 'keys': list(keys)} for keys in sorted(actual))
    assert len(patterns) == len({tuple(p['keys']) for p in patterns}) == 9
    return profiles, patterns, variant_proof(selected), primary_bypass(selected[(0xb0000025, 0x40e6, 0x08001022)])


def render_header():
    profiles, patterns, variants, bypass = read_profiles()
    text = '''/* Generated by tools/eq_generate_fitelite_fixtures.py. Exact Pocket FIT Elite 0409 speaker baselines.
   Local profile indexes; the helper appends them after the S mini IDs (14..17). */
#ifndef FITELITE0409_EQ_PROFILES_H
#define FITELITE0409_EQ_PROFILES_H
#include "eq_profiles.h"
#define FITELITE0409_EQ_PROFILE_COUNT 4
#define FITELITE0409_EQ_GRAPH_PATTERN_COUNT 9
#define FITELITE0409_EQ_ULL1_PROFILE 0
#define FITELITE0409_EQ_ULL2_PROFILE 1
#define FITELITE0409_EQ_MEDIA_PROFILE 2
#define FITELITE0409_EQ_PRIMARY_PROFILE 3
'''
    for i, profile in enumerate(profiles):
        for p, pid in enumerate(PIDS):
            text += f'static const unsigned char fitelite0409_eq_profile_{i}_param_{p}[]={{'
            text += ','.join(str(v) for v in profile['parameters'][pid]) + '};\n'
    text += f'static const unsigned char fitelite0409_eq_primary_bypass_config[{len(bypass)}]={{' + ','.join(map(str, bypass)) + '};\n'
    text += 'static const struct dmg_eq_profile fitelite0409_eq_profiles[4]={\n'
    for i, profile in enumerate(profiles):
        text += '  {"' + profile['name'] + '",' + hex(profile['sg']) + ',' + hex(profile['miid']) + ',' + str(profile['enabled']) + ',\n    {'
        text += ','.join(f'fitelite0409_eq_profile_{i}_param_{p}' for p in range(4)) + '},{'
        text += ','.join(str(len(profile['parameters'][pid])) for pid in PIDS) + '}},\n'
    text += '};\nstatic const struct dmg_eq_graph_pattern fitelite0409_eq_graph_patterns[9]={\n'
    for pattern in patterns:
        keys, values = zip(*pattern['keys'])
        pk = list(keys) + [0] * (4 - len(keys)); pv = list(values) + [0] * (4 - len(keys))
        text += '  {' + str(pattern['profile']) + ',' + str(len(keys)) + ',{' + ','.join(hex(v) for v in pk) + '},{' + ','.join(hex(v) for v in pv) + '}},\n'
    text += '''};
/* ULL: the added stage has no factory stage and starts with its channels off. The
   EQ switches the channels on and loads only its own stages; restore puts every
   byte back. Media: off at the factory with a dormant pregain, enabled like the S
   mini Media stage, factory stages not kept. Primary: like the S mini Primary
   stage, the stages of the selected calibration run first. No pregain is ever
   written. */
#endif
'''
    proof = {'scope': 'Offline FIT Elite fixtures. ULL baselines are the live SPF defaults read on the device.',
             'profile': 'Pocket FIT Elite / 01.00_20260409_private_user',
             'source_sha256': fit.SOURCE_SHA256, 'expected_global_profile_indexes': [14, 15, 16, 17],
             'profiles': [{'local_index': i, 'name': p['name'], 'sg': hex(p['sg']), 'miid': hex(p['miid']),
                           'module_enabled': p['enabled'], 'ull': p['ull'],
                           'parameters': [{'pid': hex(pid), 'payload_hex': p['parameters'][pid].hex()} for pid in PIDS]}
                          for i, p in enumerate(profiles)],
             'exact_graph_patterns': [{**pt, 'keys': [[hex(k), hex(v)] for k, v in pt['keys']]} for pt in patterns],
             'accepted_calibrations': variants,
             'primary_bypass_config_hex': bypass.hex()}
    return text, proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    text, proof = render_header()
    encoded = json.dumps(proof, indent=2) + '\n'
    if args.check:
        assert OUT.read_text() == text, 'FIT Elite profile header is stale'
        assert PROOF.read_text() == encoded, 'FIT Elite profile proof is stale'
    else:
        OUT.write_text(text, newline='\n'); PROOF.write_text(encoded, newline='\n')
    print('Verified FIT Elite 0409: 4 profiles, 9 speaker graph patterns, 16 baseline parameters, 32 accepted calibrations.')


if __name__ == '__main__':
    main()
