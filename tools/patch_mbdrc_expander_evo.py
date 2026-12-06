#!/usr/bin/env python3
"""Build exact Pocket EVO 20250708 speaker expander variants; never contacts a device.

Mask bits:1=LL/spatial,2=ULL instances1/2,4=all three media device-processing subgraphs.
Only left/right downward-expander slopes change. Center records,
limiter/compressor/makeup/floors and all unselected calibration remain intact.
"""
import argparse
import json
from pathlib import Path
import struct
from patch_mbdrc_expander import (Acdb, CONFIG_PID, GAIN_KEY,
    VENDOR_PATH,
    offset_occurrences, require, sha256)

SOURCE_SHA256 = '2567cbcdd251d3824b5136eb67e6ad685540bccf51703c87dd10f8409018f857'
SOURCE_SIZE = 2681418
LL_ONLY_SHA256 = 'dd94497665ae32b1284778039d8110d13dfdbaec8514ee3bb0c106b70bcd687c'
DEFAULT_POOL = 0xebb44

GROUPS = {
    'll': {'bit': 1, 'owners': ((0xb0000025, 0x40cc),),
           'streams': ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1))},
    'ull': {'bit': 2, 'owners': ((0xb000004c, 0x4310), (0xb000004d, 0x4313)),
            'streams': ((0xa1000011, 1), (0xa1000011, 2))},
    'media': {'bit': 4, 'owners': ((0xb0000008, 0x4017), (0xb000009a, 0x42f8), (0xb000009c, 0x4304)),
              'streams': ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1))},
}
OWNER_BITS = {owner: g['bit'] for g in GROUPS.values() for owner in g['owners']}
# Exact source payload identities independently decoded from the fixed stock file.
CONFIGS = {
    0xebb44: (128, 1, ((0xffffffff, 0xffff0007),), '0287a037c92c3e8714af880d3393ed5fb16eac6063c40c75bf3abce6537c4770'),
    0x1c54d0: (232, 1, ((0x2, 0x0), (0x4, 0x0)), '5a571a68c7cbb043afd5452f8ae38afc0b533e6d81f9a0cb3d2452a61b9562e1'),
    0x1c55bc: (336, 1, ((0x2, 0x0), (0x4, 0x0), (0x8, 0x0)), '30ca972920e960416e5409eace26b6df7459aa928cb08c6399b2aad6ec0680bb'),
    0x1c5908: (232, 1, ((0x2, 0x0), (0x4, 0x0)), '9324cb27819e12761e4e53c354c23bb21fbd9c479d524aa305f6ee0f515de955'),
    0x1c59f4: (336, 1, ((0x2, 0x0), (0x4, 0x0), (0x8, 0x0)), '99a0b664dace49c6b5057bb775bb2e9fe84a615c22b9bc8f8933f9dfdf95b1d5'),
    0x1c5b48: (128, 1, ((0x6, 0x0),), '9272ddade7333924304d541d3e7fd914e4efbbca015530ee191bc305784710f9'),
    0x1c5bcc: (232, 1, ((0x6, 0x0), (0x8, 0x0)), '19dec1fbd43d439fe303f0c8485cce78fcdd952c121a1139380d832914dd14c0'),
    0x224544: (2212, 10, ((0x2, 0x0), (0x4, 0x0)), 'a50c09ad3a49d5a798a27da016909dbbe08ca53a483f293a962754c782e5187f'),
    0x224df0: (3288, 10, ((0x2, 0x0), (0x4, 0x0), (0x8, 0x0)), '0e5ad115e79008901790d527c1aa1bc0f4942b8722d9a91f763609eaff739857'),
    0x229214: (1136, 10, ((0x6, 0x0),), '60122d55db6f00643d5b46b15c73e9f770cb6512e63c2d2e596d17114d83306a'),
    0x229688: (1136, 10, ((0x6, 0x0),), '117b098ceea61958595133095bd2995a6b63c1d31491e190d83358c0febd9ef6'),
}
EXPECTED_SLOTS = {
    0xebb44: (0x19cce, 0x1abb2, 0x1c442, 0x1c5b2, 0x1c66e),
    0x1c54d0: (0x1c6f2,),
    0x1c55bc: (0x1c702,),
    0x1c5908: (0x1c636,),
    0x1c59f4: (0x1c646,),
    0x1c5b48: (0x1ac0e,),
    0x1c5bcc: (0x1ac1e,),
    0x224544: (0x19d7e,),
    0x224df0: (0x19d8e,),
    0x229214: (0x1b7ee,),
    0x229688: (0x1b826,),
}
OWNER_POOLS = {
    (0xb0000025, 0x40cc): (0xebb44, 0x1c5b48, 0x1c5bcc),
    (0xb000004c, 0x4310): (0x229214,), (0xb000004d, 0x4313): (0x229688,),
    (0xb0000008, 0x4017): (0xebb44, 0x224544, 0x224df0),
    (0xb000009a, 0x42f8): (0xebb44, 0x1c5908, 0x1c59f4),
    (0xb000009c, 0x4304): (0xebb44, 0x1c54d0, 0x1c55bc),
}
EXPECTED_OUTPUT_SHA256 = {
    0: '2567cbcdd251d3824b5136eb67e6ad685540bccf51703c87dd10f8409018f857',
    1: 'dd94497665ae32b1284778039d8110d13dfdbaec8514ee3bb0c106b70bcd687c',
    2: '05a4650b4d8b4f52a54c29f87711b56bb96a4f9fc8d4cba500a696f38f51136c',
    3: 'a971ade6bc63320eed6b974c510a52c336d9b968caa343c8085932f1964a4fd7',
    4: '5c6617916118295bf5dd1c378fbe962605e678082375b1397c948887c85ece3c',
    5: '439ea804cf6a117ed4b41a7932a9f15423642b029af73a433d787b7036f6dc17',
    6: 'e108780efba37821b4e7b857c3717fda50f3f40a820d68cecb8c8249ec8bd25b',
    7: '3aebdb7645b8ac3e7597f708f06435e74ee09157ebe74ddca99e262e6205d2c6',
}


def selected(row, mask):
    return row.parameter == CONFIG_PID and bool(OWNER_BITS.get((row.subgraph, row.instance), 0) & mask)


def channel_layout(payload):
    require(len(payload) >= 20, 'Truncated MBDRC header')
    bands, limiter, _, _, channels = struct.unpack_from('<5I', payload)
    require(bands in (1, 10) and limiter == 1 and channels in (1, 2, 3),
            'Unexpected MBDRC header')
    start = 20 + 4 * bands; stride = 108 * bands - 4
    require(len(payload) == start + stride * channels, 'Unexpected MBDRC payload length')
    masks = tuple(struct.unpack_from('<II', payload, start + c * stride) for c in range(channels))
    require(masks in (((0xffffffff, 0xffff0007),), ((6, 0),), ((6, 0), (8, 0)),
                      ((2, 0), (4, 0)), ((2, 0), (4, 0), (8, 0))),
            'Unexpected channel layout')
    return bands, start, stride, masks


def slope_offsets(payload):
    """Both separate L/R records, combined L/R, or a selected subgraph's wildcard."""
    bands, start, stride, masks = channel_layout(payload)
    return tuple(start + stride * c + 44 + 56 * i + 12
                 for c, mask in enumerate(masks) if mask != (8, 0) for i in range(bands))


def neutral(payload):
    result = bytearray(payload)
    for offset in slope_offsets(payload):
        struct.pack_into('<h', result, offset, 0)
    return bytes(result)


def module_inventory(acdb):
    data = acdb.chunk_bytes('SGIT'); pos = 4; result = []
    for _ in range(struct.unpack_from('<I', data)[0]):
        sg, domains, size = struct.unpack_from('<III', data, pos); pos += 12; end = pos + size
        for _ in range(domains):
            domain, count = struct.unpack_from('<II', data, pos); pos += 8
            for _ in range(count):
                module, instance = struct.unpack_from('<II', data, pos); pos += 8
                result.append((sg, domain, module, instance))
        require(pos == end, 'Invalid SGIT block length')
    require(pos == len(data), 'SGIT does not parse exactly')
    return result


def validate_source(source):
    require(len(source) == SOURCE_SIZE and sha256(source) == SOURCE_SHA256,
            'Unsupported source: exact stock ACDB size and SHA-256 are required')
    acdb = Acdb(source); refs = acdb.calibrations(); graphs = acdb.graphs()
    require(len(refs) == 12155 and len(graphs) == 694, 'Unexpected calibration/graph count')
    inventory = module_inventory(acdb)
    require(len(inventory) == 2384, 'Unexpected module count')
    for owner, pools in OWNER_POOLS.items():
        require([x for x in inventory if (x[0], x[3]) == owner] ==
                [(owner[0], 2, 0x07001017, owner[1])], 'Unexpected target module identity')
        rows = [r for r in refs if (r.subgraph, r.instance, r.parameter) == (*owner, CONFIG_PID)]
        expected_keys = {()} if len(pools) == 1 else {()} | {((GAIN_KEY, i),) for i in range(16)}
        require({r.keys for r in rows} == expected_keys and len(rows) == len(expected_keys),
                'Unexpected target calibration keys')
        enables = [r for r in refs if (r.subgraph, r.instance, r.parameter) == (*owner, 0x08001026)]
        require(len(enables) == len(rows) and {r.keys for r in enables} == expected_keys,
                'Unexpected enable calibration keys')
        require(all(r.payload == struct.pack('<I', 0 if owner == (0xb0000025, 0x40cc) and r.keys else 1)
                    for r in enables), 'Unexpected MBDRC enable state')
        for r in rows:
            expected = pools[0] if not r.keys else pools[1] if r.keys[0][1] == 0 else pools[2]
            require(r.pool_offset == expected, 'Unexpected owner/key payload selection')
    for name, group in GROUPS.items():
        owners = {owner[0] for owner in group['owners']}
        actual = {tuple(sorted(keys)) for keys, sgs in graphs if owners.intersection(sgs)}
        expected = set()
        for stream, instance in group['streams']:
            keys = {0xa1000000: stream, 0xa2000000: 0xa2000001, 0xab000000: instance}
            if name != 'ull': keys[0xac000000] = 0xac000002
            expected.add(tuple(sorted(keys.items())))
        require(actual == expected, 'Unexpected graph owner for ' + name)
    for offset, (size, bands, masks, digest) in CONFIGS.items():
        _, body = acdb.pool(offset)
        require(len(body) == size and sha256(body) == digest, 'Unexpected payload identity')
        actual_bands, _, _, actual_masks = channel_layout(body)
        require((actual_bands, actual_masks) == (bands, masks), 'Unexpected channel layout')
        for slope in slope_offsets(body):
            require(struct.unpack_from('<H', body, slope - 12)[0] == 1 and
                    struct.unpack_from('<h', body, slope)[0] < 0, 'Unexpected DRC/slope')
        slots = sorted({r.pointer_offset for r in refs if r.pool_offset == offset})
        require(tuple(slots) == EXPECTED_SLOTS[offset] and offset_occurrences(source, offset) == slots,
                'Unmapped/changed POOL references (including other chunk consumers)')
        if offset != DEFAULT_POOL:
            require(all(selected(r, 7) for r in refs if r.pool_offset == offset), 'Unexpected non-target owner')
    default_owners = {(r.subgraph, r.instance, r.parameter) for r in refs if r.pool_offset == DEFAULT_POOL}
    require(default_owners == {(0xb0000025, 0x40cc, CONFIG_PID), (0xb0000008, 0x4017, CONFIG_PID),
                               (0xb0000094, 0x42ea, CONFIG_PID), (0xb000009a, 0x42f8, CONFIG_PID),
                               (0xb000009c, 0x4304, CONFIG_PID)}, 'Unexpected shared default owners')
    require(acdb.chunks['POOL'] == (0x34bce, 0x22a7cc), 'Unexpected POOL location')
    return acdb, refs, graphs


def make_variant(source, mask):
    require(type(mask) is int and 0 <= mask <= 7, 'Mask must be an integer0..7')
    before, refs, graphs = validate_source(source)
    targets = [r for r in refs if selected(r, mask)]
    pool_start, pool_size = before.chunks['POOL']; insertion = pool_start + pool_size
    mutable = bytearray(source); clone = b''; edits = []; redirect = {}
    for pool_offset in sorted({r.pool_offset for r in targets}):
        rows = [r for r in targets if r.pool_offset == pool_offset]
        all_owners = [r for r in refs if r.pool_offset == pool_offset]
        body_at, body = before.pool(pool_offset); changed = neutral(body)
        shared = any(not selected(r, mask) for r in all_owners)
        if shared:
            # This source has one shared default. Distinct target CDDO slots
            # permit redirecting selected owners without cloning a CDDO table.
            require(pool_offset == DEFAULT_POOL and not clone, 'Unexpected shared record')
            for row in rows:
                require(all(selected(r, mask) for r in refs if r.pointer_offset == row.pointer_offset),
                        'CDDO slot shared with an unselected owner; unsupported')
                redirect[row.pointer_offset] = pool_size
                struct.pack_into('<I', mutable, row.pointer_offset, pool_size)
            clone = struct.pack('<I', len(changed)) + changed
            output_pool = pool_size
        else:
            mutable[body_at:body_at + len(body)] = changed
            output_pool = pool_offset
        edits.append({'source_pool_offset': hex(pool_offset), 'output_pool_offset': hex(output_pool),
                      'payload_bytes': len(body), 'calibration_rows': len(rows), 'cloned': shared,
                      'channel_masks': [[hex(v) for v in pair] for pair in channel_layout(body)[3]],
                      'scope': 'Wildcard default record within selected subgraphs' if pool_offset == DEFAULT_POOL else 'Both L/R records or combined L/R; center record untouched',
                      'slope_offsets': list(slope_offsets(body)),
                      'old_slopes_q8': [struct.unpack_from('<h', body, x)[0] for x in slope_offsets(body)],
                      'new_slopes_q8': [0] * len(slope_offsets(body)),
                      'changed_byte_offsets': [i for i, (a, b) in enumerate(zip(body, changed)) if a != b],
                      'source_sha256': sha256(body), 'output_sha256': sha256(changed)})
    if clone:
        require(len(clone) == 132, 'Unexpected default clone size')
        struct.pack_into('<I', mutable, pool_start - 4, pool_size + len(clone))
        struct.pack_into('<I', mutable, 8, len(source) - 12 + len(clone))
    output = bytes(mutable[:insertion]) + clone + bytes(mutable[insertion:])
    after = Acdb(output); after_refs = after.calibrations()
    require(len(after_refs) == len(refs) and after.graphs() == graphs, 'Graph/reference count changed')
    for old, new in zip(refs, after_refs):
        require(old.identity() == new.identity(), 'Calibration identity/order changed')
        require(new.payload == (neutral(old.payload) if selected(old, mask) else old.payload),
                'Unselected parameter or non-slope bytes changed')
        require(new.pool_offset == redirect.get(old.pointer_offset, old.pool_offset), 'Unexpected pointer change')
    require(list(before.chunks) == list(after.chunks), 'Chunk order changed')
    for tag in before.chunks:
        if tag not in ('CDDO', 'POOL'):
            require(before.chunk_bytes(tag) == after.chunk_bytes(tag), 'Unrelated chunk changed: ' + tag)
    require(after.pool(DEFAULT_POOL)[1] == before.pool(DEFAULT_POOL)[1], 'Original shared default modified')
    require(output[insertion + len(clone):] == source[insertion:], 'Following chunk bytes changed')
    if mask == 0: require(output == source, 'Stock variant changed')
    require(sha256(output) == EXPECTED_OUTPUT_SHA256[mask], 'Unexpected fixed variant output hash')
    report = {'mask': mask, 'selected_groups': [n for n, g in GROUPS.items() if mask & g['bit']],
              'sha256': sha256(output), 'size': len(output), 'target_config_rows': len(targets),
              'configuration_changes': edits, 'default_clone_bytes': len(clone),
              'redirected_CDDO_slots': {hex(k): hex(v) for k, v in sorted(redirect.items())},
              'original_file_byte_changes': [{'offset': hex(i), 'old': a, 'new': b}
                   for i, (a, b) in enumerate(zip(source, mutable)) if a != b],
              'audit': {'calibration_references': len(refs), 'graph_rows': len(graphs),
                        'all_original_pool_offset_occurrences_accounted_for': True,
                        'all_unselected_calibration_payloads_identical': True,
                        'center_channels_limiter_compressor_makeup_minimum_crossover_preserved': True,
                        'both_left_and_right_speakers_covered': True,
                        'enable_parameters_including_disabled_LL_GAIN_profiles_preserved': True,
                        'graph_module_connection_definitions_unchanged': True,
                        'original_shared_default_and_non_target_owner_preserved': True,
                        'following_chunks_identical': True}}
    return output, report


def generate(source, output_dir, manifest_path):
    output_dir = Path(output_dir); manifest_path = Path(manifest_path)
    payload_paths = {output_dir / f'QRD_DVT_acdb_cal.expander_{m}.acdb' for m in range(1, 8)}
    payload_paths.add(output_dir / 'expander-variants.sha256')
    require(manifest_path.resolve() not in {p.resolve() for p in payload_paths},
            'Manifest must not overwrite a payload/hash-list path')
    results = {mask: make_variant(source, mask) for mask in range(8)}
    variants = {}
    for mask, (data, report) in results.items():
        asset = None if mask == 0 else f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
        variants[str(mask)] = {'asset': asset, **report}
    manifest = {'schema_version': 1, 'source': {'model': 'Pocket EVO', 'type': 'AR07', 'firmware': '01.00_20250708_private_user', 'sha256': SOURCE_SHA256, 'size': SOURCE_SIZE},
                'canonical_vendor_path': VENDOR_PATH, 'll_only_sha256': LL_ONLY_SHA256,
                'mask_bits': {name: group['bit'] for name, group in GROUPS.items()},
                'group_scope': {'ll': 'Low-latency instances1/2 and spatial instance1',
                               'ull': 'Ultra-low-latency instances1/2',
                               'media': 'All three speaker subgraphs covering deep-buffer instances1/2, compressed instance1 and directPCM instance1'},
                'variants': variants,
                'status': 'Pocket EVO 0708 calibration candidates validated offline; boot loading and per-group listening verification pending.',
                'channel_scope': 'Combined L/R or both separate L/R records are patched. Shared fallback default uses its original wildcard mask within selected subgraphs. Center records and all module enable settings are preserved, including disabled LL GAIN0..15.',
                'limits': 'No per-app control, graph cloning, other output-route change or blanket gate bypass. File presence/hash is not proof of DSP receipt.'}
    output_dir.mkdir(parents=True, exist_ok=True); manifest_path.parent.mkdir(parents=True, exist_ok=True)
    for mask, (data, _) in results.items():
        if mask: (output_dir / variants[str(mask)]['asset']).write_bytes(data)
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    (output_dir / 'expander-variants.sha256').write_text(''.join(
        f"{variants[str(m)]['sha256']}  {variants[str(m)]['asset']}\n" for m in range(1, 8)))
    return manifest



def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path)
    ap.add_argument('--output-dir', type=Path, required=True)
    ap.add_argument('--manifest', type=Path, required=True)
    args = ap.parse_args()
    outputs = [args.output_dir / f'QRD_DVT_acdb_cal.expander_{m}.acdb' for m in range(1, 8)]
    outputs.extend((args.output_dir / 'expander-variants.sha256', args.manifest))
    require(args.source.resolve() not in {p.resolve() for p in outputs},
            'Source must not be an output path')
    manifest = generate(args.source.read_bytes(), args.output_dir, args.manifest)
    print(json.dumps({m: {k: v[k] for k in ('asset', 'sha256', 'size')}
                      for m, v in manifest['variants'].items()}, indent=2))


if __name__ == '__main__': main()
