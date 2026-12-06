#!/usr/bin/env python3
"""Generate exact firmware-specific optional DSP calibrations, entirely offline.

Bits 0..2 retain the released expander variants byte-for-byte. Bit 3 replaces
only the ULL stereo bass shelf with the tested unity stage; bit 4 replaces only
EVO's three Media Gain values with unity, and on DMG 0708 the one Media Gain
value and the Media filter stage's pregain. New payloads are appended to POOL and
only selected calibration pointers are redirected, including when a source
payload is shared by unrelated parameters or consumers in other chunks.
"""
import argparse
import json
from pathlib import Path
import struct

from patch_mbdrc_expander import Acdb, offset_occurrences, require, sha256
import patch_mbdrc_expander_groups as dmg0708
import patch_mbdrc_expander_0303 as dmg0303
import patch_mbdrc_expander_evo as evo0708

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
ULL_BASS_BYPASS = 8
MEDIA_GAIN_UNITY = 16
MSIIR_CONFIG = 0x08001022
GAIN_VALUE = 0x08001006
GLOBAL_ENABLE = 0x08001026
CHANNEL_ENABLE = 0x08001020
PREGAIN = 0x08001021
STOCK_ULL = bytes.fromhex(
    '01000000feffffff0700ffff0000010079679c3d95e93288ab58483a459d6988d5731b3802000000')
# Same CONFIG as the full-bypass live audition: explicit L/R unity, original
# filter on the disjoint wildcard remainder. Enable and pregain stay unchanged.
ULL_BYPASS = (struct.pack('<I', 2)
              + struct.pack('<IIHH5ihh', 6, 0, 0, 1, 1 << 30, 0, 0, 0, 0, 2, 0)
              + struct.pack('<II', 0xfffffff8, 0xffff0007) + STOCK_ULL[12:])
UNITY_GAIN = struct.pack('<I', 1 << 13)
# DMG Media: the speaker filter stage (MSIIR 0x40e5) runs with an active
# -6.0 dB pregain on left and right, Q27. Primary holds the same value in a
# stage that is switched off; ULL has unity.
STOCK_MEDIA_PREGAIN = struct.pack('<4I', 1, 6, 0, 0x04020c4a)
UNITY_MEDIA_PREGAIN = struct.pack('<4I', 1, 6, 0, 1 << 27)
STOCK_MEDIA_CONFIG = bytes.fromhex(
    '0200000002000000000000000000000004000000000000000000010085'
    '70e33f6fe26781e273b73e0e75688107779b3e02000000')
MEDIA_SUBGRAPH = 0xb0000008
PROFILES = {
    '0708': {
        'legacy': dmg0708, 'max_mask': 31, 'asset_dir': PAYLOAD / 'config',
        'source': ROOT / 'diagnostics/precision-test/QRD_DVT_acdb_cal.acdb',
        'ull': ((0xb000004c, 0x42f6, 0x1b206), (0xb000004d, 0x42f8, 0x1b232)),
        'ull_pool': 0x226bfc,
        # One Media subgraph serves deep buffer, PCM offload and compressed
        # offload. instance, CDDO slot, POOL offset, (Q13 stock gain).
        'media_gain': (0x42e6, 0x19762, 0x227100, 0x1430),
        'media_pregain': (0x40e5, 0x1974a, 0xfd914),
    },
    '0303': {
        'legacy': dmg0303, 'max_mask': 31, 'asset_dir': PAYLOAD / 'config/0303',
        'source': ROOT / 'diagnostics/firmware/20260303/compatibility-20261121-1930/vendor/QRD_DVT_acdb_cal.acdb',
        'ull': ((0xb000004c, 0x42f6, 0x1b09a), (0xb000004d, 0x42f8, 0x1b0c6)),
        'ull_pool': 0x226990,
        # The same Media stage as 0708, at this firmware's offsets.
        'media_gain': (0x42e6, 0x1977e, 0x226e94, 0x1430),
        'media_pregain': (0x40e5, 0x19766, 0xfd914),
    },
    'evo0708': {
        'legacy': evo0708, 'max_mask': 31, 'asset_dir': PAYLOAD / 'config/evo0708',
        'source': ROOT / 'EVO/vendor/QRD_DVT_acdb_cal.acdb',
        'ull': ((0xb000004c, 0x430f, 0x1b7e2), (0xb000004d, 0x4312, 0x1b81a)),
        'ull_pool': 0x225ae0,
    },
}
MEDIA_GAINS = (
    # name, subgraph, instance, CDDO slot, POOL offset, exact Q13 stock value
    ('shared', 0xb0000008, 0x42e6, 0x19d32, 0x2244a0, 0x0a1e),
    ('offload', 0xb000009a, 0x4300, 0x1c616, 0x0ed258, 0x16a7),
    ('deep_buffer', 0xb000009c, 0x430c, 0x1c6d2, 0x1c5cec, 0x1430),
)


def validate_source(source, profile):
    require(profile in PROFILES, 'Unsupported profile')
    spec = PROFILES[profile]
    before, refs, graphs = spec['legacy'].validate_source(source)
    inventory = spec['legacy'].module_inventory(before)
    for sg, instance, slot in spec['ull']:
        require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                [(sg, 2, 0x07001014, instance)], 'Unexpected ULL MSIIR module identity')
        rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
        expected = {
            GLOBAL_ENABLE: struct.pack('<I', 1),
            CHANNEL_ENABLE: struct.pack('<4I', 1, 0xfffffffe, 0xffff0007, 1),
            PREGAIN: struct.pack('<4I', 1, 0xfffffffe, 0xffff0007, 1 << 27),
            MSIIR_CONFIG: STOCK_ULL,
        }
        require(len(rows) == 4 and {r.parameter: r.payload for r in rows} == expected
                and all(r.keys == () for r in rows), 'Unexpected ULL parameters/calibration keys')
        row, = [r for r in rows if r.parameter == MSIIR_CONFIG]
        require(row.pointer_offset == slot and row.pool_offset == spec['ull_pool'],
                'Unexpected ULL CONFIG reference')
    require(offset_occurrences(source, spec['ull_pool']) == sorted(x[2] for x in spec['ull']),
            'Unexpected ULL payload consumers')
    if 'media_gain' in spec:
        sg = MEDIA_SUBGRAPH
        instance, slot, pool, gain = spec['media_gain']
        require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                [(sg, 2, 0x07001002, instance)], 'Unexpected DMG Media Gain module identity')
        # The only Gain module on any speaker path of this device.
        require([m[3] for m in inventory if m[2] == 0x07001002 and m[0] in
                 (sg, 0xb0000025, 0xb000004c, 0xb000004d)] == [instance],
                'Unexpected DMG speaker Gain modules')
        rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
        require(len(rows) == 2 and all(r.keys == () for r in rows) and
                {r.parameter: r.payload for r in rows} == {
                    GAIN_VALUE: struct.pack('<I', gain), GLOBAL_ENABLE: struct.pack('<I', 1)},
                'Unexpected DMG Media Gain parameters/calibration keys')
        row, = [r for r in rows if r.parameter == GAIN_VALUE]
        require((row.pointer_offset, row.pool_offset) == (slot, pool),
                'Unexpected DMG Media Gain reference')
        require(offset_occurrences(source, pool) == [slot], 'Unexpected DMG Media Gain payload consumers')
        instance, slot, pool = spec['media_pregain']
        require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                [(sg, 2, 0x07001014, instance)], 'Unexpected DMG Media MSIIR module identity')
        rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
        require(len(rows) == 4 and all(r.keys == () for r in rows) and
                {r.parameter: r.payload for r in rows} == {
                    GLOBAL_ENABLE: struct.pack('<I', 1),
                    CHANNEL_ENABLE: struct.pack('<4I', 1, 6, 0, 1),
                    PREGAIN: STOCK_MEDIA_PREGAIN, MSIIR_CONFIG: STOCK_MEDIA_CONFIG},
                'Unexpected DMG Media MSIIR parameters/calibration keys')
        row, = [r for r in rows if r.parameter == PREGAIN]
        require((row.pointer_offset, row.pool_offset) == (slot, pool),
                'Unexpected DMG Media pregain reference')
        # The stock pregain body is shared with other modules; they keep it.
        require(slot in offset_occurrences(source, pool), 'Unexpected DMG Media pregain consumers')
        expected = {tuple(sorted(((0xa1000000, stream), (0xa2000000, 0xa2000001),
                                  (0xab000000, inst), (0xac000000, 0xac000002))))
                    for stream, inst in ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1))}
        require({tuple(sorted(keys)) for keys, sgs in graphs if sg in sgs} == expected,
                'Unexpected DMG Media graph scope')
    if profile == 'evo0708':
        for name, sg, instance, slot, pool, gain in MEDIA_GAINS:
            require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                    [(sg, 2, 0x07001002, instance)], 'Unexpected Media Gain module identity')
            rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
            require(len(rows) == 2 and all(r.keys == () for r in rows) and
                    {r.parameter: r.payload for r in rows} == {
                        GAIN_VALUE: struct.pack('<I', gain), GLOBAL_ENABLE: struct.pack('<I', 1)},
                    'Unexpected Media Gain parameters/calibration keys')
            row, = [r for r in rows if r.parameter == GAIN_VALUE]
            require((row.pointer_offset, row.pool_offset) == (slot, pool),
                    'Unexpected Media Gain reference')
            # Only speaker graph keys may own these module instances.
            route = {'shared': ((0xa1000001, 2), (0xa100000f, 1)),
                     'offload': ((0xa100000a, 1),), 'deep_buffer': ((0xa1000001, 1),)}[name]
            expected = {tuple(sorted(((0xa1000000, stream), (0xa2000000, 0xa2000001),
                                      (0xab000000, inst), (0xac000000, 0xac000002))))
                        for stream, inst in route}
            require({tuple(sorted(keys)) for keys, sgs in graphs if sg in sgs} == expected,
                    'Unexpected Media Gain graph scope')
    return before, refs, graphs


def replacement(row, profile, mask):
    if mask & ULL_BASS_BYPASS and row.parameter == MSIIR_CONFIG:
        if (row.subgraph, row.instance) in {(s, i) for s, i, _ in PROFILES[profile]['ull']}:
            require(row.payload == STOCK_ULL, 'Unexpected ULL source payload')
            return ULL_BYPASS
    if mask & MEDIA_GAIN_UNITY and profile == 'evo0708' and row.parameter == GAIN_VALUE:
        if (row.subgraph, row.instance) in {(s, i) for _, s, i, _, _, _ in MEDIA_GAINS}:
            return UNITY_GAIN
    if mask & MEDIA_GAIN_UNITY and 'media_gain' in PROFILES[profile] and row.subgraph == MEDIA_SUBGRAPH:
        spec = PROFILES[profile]
        if (row.instance, row.parameter) == (spec['media_gain'][0], GAIN_VALUE):
            return UNITY_GAIN
        if (row.instance, row.parameter) == (spec['media_pregain'][0], PREGAIN):
            require(row.payload == STOCK_MEDIA_PREGAIN, 'Unexpected DMG Media pregain payload')
            return UNITY_MEDIA_PREGAIN
    return None


def make_variant(source, profile, mask):
    require(profile in PROFILES, 'Unsupported profile')
    spec = PROFILES[profile]
    require(type(mask) is int and 0 <= mask <= spec['max_mask'], 'Unsupported factory DSP mask')
    validate_source(source, profile)
    # Reusing the released generator also retains every original mask's hashes.
    base, expander_report = spec['legacy'].make_variant(source, mask & 7)
    before = Acdb(base)
    refs = before.calibrations()
    pool_start, pool_size = before.chunks['POOL']
    insertion = pool_start + pool_size
    mutable = bytearray(base)
    appended = bytearray()
    clones, redirects, edits = {}, {}, []
    for row in refs:
        changed = replacement(row, profile, mask)
        if changed is None:
            continue
        # A shared CDDO slot would change all its owners. Refuse unless each
        # owner explicitly selects this exact replacement.
        require(all(replacement(other, profile, mask) == changed
                    for other in refs if other.pointer_offset == row.pointer_offset),
                'Target CDDO slot shared with an unselected/different owner')
        if changed not in clones:
            clones[changed] = pool_size + len(appended)
            appended.extend(struct.pack('<I', len(changed)) + changed)
        new_pool = clones[changed]
        redirects[row.pointer_offset] = new_pool
        struct.pack_into('<I', mutable, row.pointer_offset, new_pool)
        edits.append({'subgraph': hex(row.subgraph), 'instance': hex(row.instance),
                      'parameter': hex(row.parameter), 'keys': list(row.keys),
                      'pointer_offset': hex(row.pointer_offset),
                      'source_pool_offset': hex(row.pool_offset), 'output_pool_offset': hex(new_pool),
                      'source_payload_hex': row.payload.hex(), 'output_payload_hex': changed.hex(),
                      'source_offset_occurrences': [hex(x) for x in offset_occurrences(base, row.pool_offset)]})
    if appended:
        struct.pack_into('<I', mutable, pool_start - 4, pool_size + len(appended))
        struct.pack_into('<I', mutable, 8, len(base) - 12 + len(appended))
    output = bytes(mutable[:insertion]) + bytes(appended) + bytes(mutable[insertion:])
    after = Acdb(output)
    after_refs = after.calibrations()
    require(len(refs) == len(after_refs), 'Calibration reference count changed')
    for old, new in zip(refs, after_refs):
        require(old.identity() == new.identity(), 'Calibration identity/order changed')
        expected = replacement(old, profile, mask)
        require(new.payload == (old.payload if expected is None else expected),
                'Unselected calibration payload changed')
        require(new.pool_offset == redirects.get(old.pointer_offset, old.pool_offset),
                'Unselected calibration pointer changed')
    require(after.graphs() == before.graphs(), 'Graph definitions changed')
    require(list(after.chunks) == list(before.chunks), 'Chunk order changed')
    for tag in before.chunks:
        if tag not in ('CDDO', 'POOL'):
            require(before.chunk_bytes(tag) == after.chunk_bytes(tag), 'Unrelated chunk changed: ' + tag)
    expected_cddo = bytearray(before.chunk_bytes('CDDO'))
    for slot, pool in redirects.items():
        struct.pack_into('<I', expected_cddo, slot - before.chunks['CDDO'][0], pool)
    require(after.chunk_bytes('CDDO') == expected_cddo, 'Unexpected CDDO bytes changed')
    require(after.chunk_bytes('POOL') == before.chunk_bytes('POOL') + bytes(appended),
            'Original POOL bytes changed, including aliased/unindexed consumers')
    require(output[insertion + len(appended):] == base[insertion:], 'Following chunks changed')
    if mask < 8:
        require(output == base and sha256(output) == spec['legacy'].EXPECTED_OUTPUT_SHA256[mask],
                'Released expander variant changed')
    report = {
        'mask': mask, 'sha256': sha256(output), 'size': len(output),
        'expander_mask': mask & 7, 'expander_base_sha256': expander_report['sha256'],
        'ull_bass_bypass': bool(mask & ULL_BASS_BYPASS),
        'media_gain_unity': bool(mask & MEDIA_GAIN_UNITY),
        'media_pregain_unity': bool(mask & MEDIA_GAIN_UNITY) and 'media_pregain' in spec,
        'factory_changes': edits, 'appended_pool_bytes': len(appended),
        'audit': {'calibration_references': len(refs), 'all_unselected_payloads_identical': True,
                  'all_original_pool_bytes_preserved_from_expander_base': True,
                  'only_selected_cddo_pointers_redirected': True,
                  'graph_and_module_definitions_unchanged': True,
                  'ull_enable_pregain_and_non_stereo_filter_preserved': True,
                  'media_enables_filters_dynamics_unchanged': True},
    }
    return output, report


def build_profile(source, profile):
    results = {mask: make_variant(source, profile, mask)
               for mask in range(PROFILES[profile]['max_mask'] + 1)}
    manifest = {'schema_version': 1, 'profile': profile,
                'source_sha256': sha256(source),
                'mask_bits': {'expander_ll': 1, 'expander_ull': 2, 'expander_media': 4,
                              'ull_bass_bypass': 8, 'media_gain_unity': 16},
                'factory_options_default': {'ull_bass_bypass': False, 'media_gain_unity': False},
                'variants': {str(mask): {'asset': f'QRD_DVT_acdb_cal.expander_{mask}.acdb' if mask else None,
                                         **report} for mask, (_, report) in results.items()},
                'limits': 'Exact firmware calibrations. Boot/restart required; file hashes identify loaded calibration, not live DSP readback. DMG ULL bypass, EVO Media gain unity and DMG Media gain and pregain unity require listening verification.'}
    return results, manifest


def render_shell(manifests):
    lines = ['#!/system/bin/sh', '# Generated by tools/patch_factory_dsp.py. Do not edit.',
             '# Profile-specific exact ACDB hashes; unsupported inputs fail closed.',
             'factory_dsp_profile_hash() {', '    case "$1:$2" in']
    for profile, manifest in manifests.items():
        for mask, variant in manifest['variants'].items():
            lines.append(f'        {profile}:{mask}) printf \'%s\\n\' {variant["sha256"]};;')
    lines += ['        *) return 1;;', '    esac', '}', 'factory_dsp_hash_mask() {', '    case "$1:$2" in']
    for profile, manifest in manifests.items():
        for mask, variant in manifest['variants'].items():
            lines.append(f'        {profile}:{variant["sha256"]}) printf \'%s\\n\' {mask};;')
    lines += ['        *) return 1;;', '    esac', '}', 'factory_dsp_masks() {', '    case "$1" in']
    for profile, manifest in manifests.items():
        lines.append(f'        {profile}) printf \'%s\\n\' "{" ".join(manifest["variants"])}";;')
    lines += ['        *) return 1;;', '    esac', '}', '']
    return '\n'.join(lines)


def render_native(manifests):
    lines = ['/* Generated by tools/patch_factory_dsp.py. Do not edit. */',
             '#ifndef EQ_FACTORY_DSP_PROFILES_H', '#define EQ_FACTORY_DSP_PROFILES_H',
             '#define EQ_FACTORY_ULL_BASS_BYPASS 8u', '#define EQ_FACTORY_MEDIA_GAIN_UNITY 16u',
             'struct eq_factory_dsp_hash { const char *profile; const char *sha256; unsigned mask; };',
             'static const struct eq_factory_dsp_hash eq_factory_dsp_hashes[] = {']
    for profile, manifest in manifests.items():
        for mask, variant in manifest['variants'].items():
            lines.append(f' {{"{profile}", "{variant["sha256"]}", {mask}u}},')
    lines += ['};', '#define EQ_FACTORY_DSP_HASH_COUNT (sizeof(eq_factory_dsp_hashes)/sizeof(eq_factory_dsp_hashes[0]))',
              'static const unsigned char eq_factory_ull_bypass_config[76] = {' + ','.join(map(str, ULL_BYPASS)) + '};',
              '/* DMG 0708 with the Media gain flag: the Media filter stage is loaded with unity pregain. */',
              'static const unsigned char eq_factory_dmg_media_stock_pregain[16] = {' + ','.join(map(str, STOCK_MEDIA_PREGAIN)) + '};',
              'static const unsigned char eq_factory_dmg_media_unity_pregain[16] = {' + ','.join(map(str, UNITY_MEDIA_PREGAIN)) + '};',
              '#endif', '']
    return '\n'.join(lines)


def generate():
    # Validate every combination before changing generated assets.
    products = {name: build_profile(spec['source'].read_bytes(), name) for name, spec in PROFILES.items()}
    manifests = {name: manifest for name, (_, manifest) in products.items()}
    for name, (results, manifest) in products.items():
        directory = PROFILES[name]['asset_dir']
        for mask, (data, _) in results.items():
            if not mask:
                continue
            target = directory / manifest['variants'][str(mask)]['asset']
            if mask < 8:
                require(target.read_bytes() == data, 'Released expander asset mismatch: ' + str(target))
            else:
                target.write_bytes(data)
        (directory / 'factory-dsp-variants.json').write_text(json.dumps(manifest, indent=2) + '\n')
        (directory / 'factory-dsp-variants.sha256').write_text(''.join(
            f'{v["sha256"]}  {v["asset"]}\n' for m, v in manifest['variants'].items() if int(m)))
    (PAYLOAD / 'factory_dsp_profiles.sh').write_text(render_shell(manifests))
    (ROOT / 'tools/native/eq_factory_dsp_profiles.h').write_text(render_native(manifests))
    return manifests


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    manifests = generate()
    print(json.dumps({name: {'variants': len(m['variants']), 'new_assets': len(m['variants']) - 8}
                      for name, m in manifests.items()}, indent=2))
