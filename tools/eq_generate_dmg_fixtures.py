#!/usr/bin/env python3
"""Generate exact DMG speaker EQ baselines; never contacts a device.

The existing EVO tables remain immutable. The tables are read from the 0708
calibration. Firmware 0303 uses the same tables: this script proves, for every
factory DSP variant the helper accepts, that the 0303 file holds the same
filter parameters, graphs and module identities as the 0708 file of that mask.
The live transport is the same four libraries on both firmwares (read from a
0303 unit: diagnostics/firmware/20260303/eq-transport-identity.json).
"""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import struct

from patch_mbdrc_expander import Acdb
from patch_mbdrc_expander_groups import module_inventory

import patch_ull_open_level as ull_open  # noqa: E402
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'diagnostics/precision-test/QRD_DVT_acdb_cal.acdb'
SOURCE_SHA = '5ea49e3636a83421e52a1eaaa201e59c4b915e9332924cbb283c6bb0da3eee1f'
ACDB_SHAS = (
    SOURCE_SHA,
    'bdd200d0edff928c075122b02bc8ecf296c7e0adcb6824e24fcbf8660ba1d43a',
    'c7368c945e592dc42cd8de5a4e67802cc726b6079eb0f4e0913968f47104fb78',
    '8dd36e2b81fc15c430685862b2a36112310094f35af7fa10e259f05c9af330f1',
    'f9d8c4ada5ff0ed4e21110bf96c3624fb3f0c6e1770a974eef3cdeb3bb223431',
    'f673d7eac85c8e6bbefbd705f7165260d6476e7efd229a51c69d9029abfe1d8c',
    '639d3c8233054b839679871d27c3ef138a5435f97fef68fc00fc1b5670a14e81',
    '0975ec027af37bc0224cadbf2e244cbbd3721575b10b42c28258b69435e9ae03',
)
COMPARISON_SOURCE = ROOT / 'diagnostics/firmware/20260303/compatibility-20261121-1930/vendor/QRD_DVT_acdb_cal.acdb'
COMPARISON_SHAS = (
    '28d2e528e44bf9abb5167c6cc065f9e7ed1a9329b2c28a5288b9f35c72298a34',
    'a94cdd8defee8713bb1a231fa70de2d9882cd9d77b4a0445d69e808d2c73e8fc',
    'f40bae0129eb2648899dc2f0bf6285842a05ce014584325072b35b98a31db504',
    '8606b20b7a6db493559c88052eec90615ac1b22626171da2b88aaea1a41ac517',
    '333340bde3cc107900fdbbf1a62c2668e0935253fd09cae3acafc6e8b9dc83e8',
    '5460a8e3dcede1e36d5226af1a4ecbf21fa98cc6778f7746e94587ada67424cd',
    '6adae089272893a97fd6dfeccf0039cdbbd1b3425fbba69de72ce79d03802d63',
    '202b766c193c70bd8eea278ff88829c399add9a8746d222a8530bb5ad9643bfd',
)
PIDS = (0x08001026, 0x08001020, 0x08001021, 0x08001022)
PROFILES = (
    ('primary', 0xb0000025, 0x40e6, 0),
    ('ull1', 0xb000004c, 0x42f6, 1),
    ('ull2', 0xb000004d, 0x42f8, 1),
    ('media_shared', 0xb0000008, 0x40e5, 1),
)
# Independent complete graph tuple specification, keyed by local profile index.
STREAMS = (((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1)),
           ((0xa1000011, 1),), ((0xa1000011, 2),),
           ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1)))
OUT = ROOT / 'tools/native/eq_dmg_profiles.h'
PROOF = ROOT / 'diagnostics/system-eq-investigation/eq-dmg-fixture-proof.json'
PRIMARY_PREGAIN_Q27 = 67243082
PRIMARY_COMPENSATION_Q30 = (2**57) // PRIMARY_PREGAIN_Q27


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def source_database(raw, expected_sha=SOURCE_SHA):
    assert sha256(raw) == expected_sha, 'Unsupported exact ACDB source'
    db = Acdb(raw)
    assert len(db.calibrations()) == 11965
    assert len(db.graphs()) == 694
    assert len(module_inventory(db)) == 2358
    return db


def selected_parameters(db):
    owners = {(sg, miid) for _, sg, miid, _ in PROFILES}
    rows = [row for row in db.calibrations() if (row.subgraph, row.instance) in owners]
    result = {(row.subgraph, row.instance, row.parameter, row.keys): row.payload for row in rows}
    assert len(rows) == len(result) == 16 and all(not key[3] for key in result)
    return result


def verify_variants(db, directory, hashes):
    expected = selected_parameters(db)
    graphs = db.graphs()
    inventory = module_inventory(db)
    variants = []
    for mask, digest in enumerate(hashes[1:], 1):
        path = directory / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
        raw = path.read_bytes()
        assert sha256(raw) == digest, 'Unexpected expander variant hash'
        variant = Acdb(raw)
        assert selected_parameters(variant) == expected
        assert variant.graphs() == graphs and module_inventory(variant) == inventory
        variants.append({'mask': mask, 'sha256': digest,
                         'all_16_msiir_parameters_identical': True,
                         'all_graphs_and_module_identities_identical': True})
    return variants


def read_profiles():
    db = source_database(SOURCE.read_bytes())
    inventory = module_inventory(db)
    selected = selected_parameters(db)
    graphs = db.graphs()
    profiles, patterns = [], []
    for index, (name, sg, miid, enabled) in enumerate(PROFILES):
        assert [row for row in inventory if (row[0], row[3]) == (sg, miid)] == [(sg, 2, 0x07001014, miid)]
        parameters = {pid: selected[(sg, miid, pid, ())] for pid in PIDS}
        assert parameters[PIDS[0]] == struct.pack('<I', enabled)
        ull = index in (1, 2)
        pregain = struct.pack('<4I', 1, 0xfffffffe if ull else 6,
                              0xffff0007 if ull else 0, 2**27 if ull else 67243082)
        assert parameters[PIDS[2]] == pregain
        profiles.append({'name': name, 'sg': sg, 'miid': miid, 'enabled': enabled,
                         'ull': ull, 'parameters': parameters})
        actual = {tuple(sorted(keys)) for keys, subgraphs in graphs if sg in subgraphs}
        expected = set()
        for stream, instance in STREAMS[index]:
            keys = {0xa1000000: stream, 0xa2000000: 0xa2000001, 0xab000000: instance}
            if not ull:
                keys[0xac000000] = 0xac000002
            expected.add(tuple(sorted(keys.items())))
        assert actual == expected, 'Unexpected DMG speaker graph scope'
        patterns.extend({'profile': index, 'keys': list(keys)} for keys in sorted(actual))
    assert len(patterns) == len({tuple(p['keys']) for p in patterns}) == 9
    variants = verify_variants(db, ROOT / 'app/src/main/assets/payload/config', ACDB_SHAS)
    return profiles, patterns, variants


def accepted_hashes(profile):
    """The calibration files the helper accepts for a profile, by mask."""
    text = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
    rows = re.findall(r'\{"(\w+)", "([0-9a-f]{64})", (\d+)u\}', text)
    result = {int(mask): digest for name, digest, mask in rows if name == profile}
    # Masks 32 to 63 are the same files with the ULL volume stage's unkeyed rows left out (0.8.1).
    # Masks 64 to 127, DMG 0708 only: the same files with the USB headphone filter stage added (0.12.8).
    assert sorted(result) == list(range(128 if profile == '0708' else 64)), 'Unexpected factory DSP hash table'
    return result


def factory_variant(profile, mask):
    """The stock file for mask 0, otherwise the packaged variant of that mask."""
    if not mask:
        return COMPARISON_SOURCE if profile == '0303' else SOURCE
    folder = ROOT / 'app/src/main/assets/payload/config'
    return (folder / '0303' if profile == '0303' else folder) / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'


def factory_variant_proof():
    """Every 0303 file the helper accepts against the 0708 file of the same mask."""
    ours, theirs = accepted_hashes('0708'), accepted_hashes('0303')
    rows = []
    folder = ROOT / 'app/src/main/assets/payload/config'
    for mask in range(64):
        raw_0708, raw_0303 = (factory_variant(p, mask & 31).read_bytes() for p in ('0708', '0303'))
        if mask & 32:
            raw_0708, raw_0303 = ull_open.opened(folder, raw_0708), ull_open.opened(folder / '0303', raw_0303)
        assert sha256(raw_0708) == ours[mask] and sha256(raw_0303) == theirs[mask]
        a, b = Acdb(raw_0708), Acdb(raw_0303)
        assert selected_parameters(a) == selected_parameters(b)
        assert a.graphs() == b.graphs() and module_inventory(a) == module_inventory(b)
        rows.append({'mask': mask, 'sha256_0303': theirs[mask], 'sha256_0708': ours[mask],
                     'all_16_msiir_parameters_identical_to_0708_same_mask': True,
                     'all_graphs_and_module_identities_identical_to_0708_same_mask': True})
    return rows


def comparison_proof(db):
    other = source_database(COMPARISON_SOURCE.read_bytes(), COMPARISON_SHAS[0])
    assert selected_parameters(other) == selected_parameters(db)
    assert other.graphs() == db.graphs() and module_inventory(other) == module_inventory(db)
    return {'firmware': '01.00_20260303_private_user',
            'source': str(COMPARISON_SOURCE.relative_to(ROOT)), 'sha256': COMPARISON_SHAS[0],
            'eq_enabled': True,
            'enabled_through': 'tools/native/eq_factory_dsp_profiles.h (profile 0303); the DMG tables of this header are shared',
            'all_16_msiir_parameters_identical_to_0708': True,
            'all_694_graphs_identical_to_0708': True,
            'all_2358_module_identities_identical_to_0708': True,
            'expander_variants': verify_variants(other, ROOT / 'app/src/main/assets/payload/config/0303', COMPARISON_SHAS),
            'factory_variants': factory_variant_proof(),
            'limitation': 'Calibration comparison is offline. The transport is bound by the four library hashes the helper pins, which a 0303 unit reports unchanged; no acoustic verification.'}


def primary_compensation_proof():
    # For every nonnegative user scalar U, floor(U*C/2^30) <= U*C/2^30.
    # P*C/2^57 <= 1 therefore proves P*floor(U*C/2^30)/2^57 <= U/2^30.
    # This preserves the existing Auto bound without enumerating its curves.
    p, c = PRIMARY_PREGAIN_Q27, PRIMARY_COMPENSATION_Q30
    ratio = Fraction(p * c, 2**57)
    assert 0 < c <= 2**31 - 1 and c == 2143197244
    assert ratio <= 1 < Fraction(p * (c + 1), 2**57)
    return {'dormant_pregain_q27': p, 'reciprocal_q30_floor': c,
            'scalar_rule': 'floor(user_scalar_q30 * reciprocal_q30_floor / 2^30)',
            'pregain_parameter_bytes_changed': False,
            'maximum_combined_scalar_q30': c,
            'unit_user_scalar_effective_gain_exact': str(ratio),
            'unit_user_scalar_effective_gain_db': 20 * math.log10(float(ratio)),
            'all_nonnegative_user_scalars_preserve_or_reduce_existing_response_bound': True,
            'proof': 'For P=67243082, C=floor(2^57/P), P*C<=2^57. For U>=0, floor(U*C/2^30)<=U*C/2^30; hence P*floor(U*C/2^30)/2^57<=U/2^30. Existing Auto response bounds remain conservative; Manual does not gain an extra Auto margin.',
            'scope': 'Fixed-point steady-state scalar only. This does not establish transient or acoustic behavior.'}


def render_header():
    profiles, patterns, variants = read_profiles()
    text = '''/* Generated by tools/eq_generate_dmg_fixtures.py. Exact DMG0708 speaker baselines.
   These local profile indexes are distinct from the immutable EVO indexes.
   DMG0303 shares these tables (same parameters, graphs and module identities
   for every accepted calibration file); its files are listed in
   eq_factory_dsp_profiles.h, not here. */
#ifndef DMG0708_EQ_PROFILES_H
#define DMG0708_EQ_PROFILES_H
#include "eq_profiles.h"
#define DMG0708_EQ_PROFILE_COUNT 4
#define DMG0708_EQ_GRAPH_PATTERN_COUNT 9
#define DMG0708_EQ_ACDB_HASH_COUNT 8
#define DMG0708_EQ_PRIMARY_PROFILE 0
#define DMG0708_EQ_ULL1_PROFILE 1
#define DMG0708_EQ_ULL2_PROFILE 2
#define DMG0708_EQ_MEDIA_PROFILE 3
'''
    for i, profile in enumerate(profiles):
        for p, pid in enumerate(PIDS):
            text += f'static const unsigned char dmg0708_eq_profile_{i}_param_{p}[]={{'
            text += ','.join(str(value) for value in profile['parameters'][pid]) + '};\n'
    text += 'static const struct dmg_eq_profile dmg0708_eq_profiles[4]={\n'
    for i, profile in enumerate(profiles):
        text += '  {"' + profile['name'] + '",' + hex(profile['sg']) + ',' + hex(profile['miid']) + ',' + str(profile['enabled']) + ',\n    {'
        text += ','.join(f'dmg0708_eq_profile_{i}_param_{p}' for p in range(4)) + '},{'
        text += ','.join(str(len(profile['parameters'][pid])) for pid in PIDS) + '}},\n'
    text += '};\nstatic const struct dmg_eq_graph_pattern dmg0708_eq_graph_patterns[9]={\n'
    for pattern in patterns:
        keys, values = zip(*pattern['keys'])
        padded_keys = list(keys) + [0] * (4 - len(keys))
        padded_values = list(values) + [0] * (4 - len(keys))
        text += '  {' + str(pattern['profile']) + ',' + str(len(keys)) + ',{'
        text += ','.join(hex(v) for v in padded_keys) + '},{' + ','.join(hex(v) for v in padded_values) + '}},\n'
    text += '};\nstatic const char *const dmg0708_eq_supported_acdb_sha256[8]={\n'
    text += ''.join('  "' + digest + '",\n' for digest in ACDB_SHAS) + '};\n'
    text += '''/* ULL preserves one wildcard factory stage. Media preserves independent
   L/R factory cascades (zero left stages, one right stage) and its active
   0.501 pregain. Primary's 0.501 pregain is dormant while globally disabled;
   activating it requires separate level-preservation handling in the engine.
   Restore every parameter byte exactly. No EVO pilot exists on DMG. */
#endif
'''
    proof = {'scope': 'Offline source-bound DMG0708 fixtures. No live DSP writes or acoustic verification.',
             'profile': 'Pocket DMG / AR02 / 01.00_20250708_private_user',
             'source': str(SOURCE.relative_to(ROOT)), 'source_sha256': SOURCE_SHA,
             'supported_acdb_sha256': list(ACDB_SHAS),
             'local_profile_indexes': True, 'expected_global_profile_indexes': [6, 7, 8, 9],
             'profiles': [], 'exact_graph_patterns': [
                 {**pattern, 'keys': [[hex(k), hex(v)] for k, v in pattern['keys']]}
                 for pattern in patterns],
             'expander_variants': variants,
             'dmg_primary_and_media_pregain': {'q27': 67243082, 'linear': 67243082 / 2**27,
                                             'db': 20 * math.log10(67243082 / 2**27),
                                             'primary_globally_disabled': True,
                                             'media_globally_enabled': True},
             'primary_level_preservation': primary_compensation_proof(),
             'dmg0303_offline_comparison': comparison_proof(source_database(SOURCE.read_bytes()))}
    for index, profile in enumerate(profiles):
        proof['profiles'].append({'local_index': index, 'name': profile['name'],
                                  'sg': hex(profile['sg']), 'miid': hex(profile['miid']),
                                  'module': '0x07001014', 'domain': 2,
                                  'module_enabled': profile['enabled'], 'ull': profile['ull'],
                                  'parameters': [{'pid': hex(pid), 'bytes': len(profile['parameters'][pid]),
                                                  'sha256': sha256(profile['parameters'][pid]),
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
        assert OUT.read_text() == text, 'DMG0708 profile header is stale'
        assert PROOF.read_text() == encoded, 'DMG0708 profile proof is stale'
    else:
        OUT.write_text(text, newline='\n')
        PROOF.write_text(encoded, newline='\n')
    print('Verified DMG0708: 4 profiles, 9 speaker graph patterns, 16 baseline parameters, 8 ACDB hashes.')
    print('DMG0303: all 64 accepted calibration files match the 0708 file of the same mask in the 16 parameters, graphs and modules.')


if __name__ == '__main__':
    main()
