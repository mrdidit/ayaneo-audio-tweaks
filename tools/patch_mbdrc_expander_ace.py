#!/usr/bin/env python3
"""Build exact Pocket ACE 20250728 speaker expander variants; never contacts a device.

Mask bits:1=LL/spatial,2=ULL instances1/2,4=all three media device-processing subgraphs.
Only left/right downward-expander slopes change. Center records,
limiter/compressor/makeup/floors and all unselected calibration remain intact.

The ACE calibration is laid out like the Pocket EVO's, with its own values and
these differences, all checked below:
- the ULL expanders are instances 0x4312 and 0x4313;
- the low-latency expander is switched on for every gain step;
- the low-latency and the shared media stage use one record for gain step 0.
  A variant that changes only one of them gets its own copy of that record,
  appended to the pool like the copy of the shared default; the original stays.
"""
import argparse
import json
from pathlib import Path
import struct
from patch_mbdrc_expander import (Acdb, CONFIG_PID, GAIN_KEY,
    VENDOR_PATH,
    offset_occurrences, require, sha256)
from patch_mbdrc_expander_evo import channel_layout, slope_offsets, neutral, module_inventory

SOURCE_SHA256 = '826e605480e2297db23a9c9799bb2895592f20c37dc168051bc4ba4dcaa477b4'
SOURCE_SIZE = 2675218
DEFAULT_POOL = 0xfd6f8
# Gain step 0 of both the low-latency and the shared media expander.
SHARED_STEP0_POOL = 0x2268d8

GROUPS = {
    'll': {'bit': 1, 'owners': ((0xb0000025, 0x40cc),),
           'streams': ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1))},
    'ull': {'bit': 2, 'owners': ((0xb000004c, 0x4312), (0xb000004d, 0x4313)),
            'streams': ((0xa1000011, 1), (0xa1000011, 2))},
    'media': {'bit': 4, 'owners': ((0xb0000008, 0x4017), (0xb000009a, 0x42f8), (0xb000009c, 0x4304)),
              'streams': ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1))},
}
OWNER_BITS = {owner: g['bit'] for g in GROUPS.values() for owner in g['owners']}
# Exact source payload identities decoded from the fixed stock file.
CONFIGS = {
    0xfd6f8: (128, 1, ((0xffffffff, 0xffff0007),), '0287a037c92c3e8714af880d3393ed5fb16eac6063c40c75bf3abce6537c4770'),
    0x21d6fc: (232, 1, ((0x2, 0x0), (0x4, 0x0)), '9324cb27819e12761e4e53c354c23bb21fbd9c479d524aa305f6ee0f515de955'),
    0x21d7e8: (336, 1, ((0x2, 0x0), (0x4, 0x0), (0x8, 0x0)), '99a0b664dace49c6b5057bb775bb2e9fe84a615c22b9bc8f8933f9dfdf95b1d5'),
    0x21d93c: (336, 1, ((0x2, 0x0), (0x4, 0x0), (0x8, 0x0)), '2dddfec9a0660fb4d2c516c140b9ec27b1ea19fbb16bf2c40c71eed766944c5f'),
    0x225704: (1136, 10, ((0x6, 0x0),), '26440f44db9f30789a601d1c15fc3c444ada26f05969eb0db9401a998f110a05'),
    0x2263cc: (1136, 10, ((0x6, 0x0),), '6ee81cd8ddda0a70c8c66745f2f3d825d34696fc8bcc9e8acd98260cfedc5a6e'),
    0x2268d8: (1136, 10, ((0x6, 0x0),), '043780aac38d8bb2d5149ede732cee7a6c0a151593a75ed5e3ae1cef1e9bfade'),
    0x226d4c: (2212, 10, ((0x6, 0x0), (0x8, 0x0)), '9b8262f4d16e6d9bbf0d3b177add6d6d74689aec2c12755e471f262e8f18a6fd'),
    0x2283f8: (1136, 10, ((0x6, 0x0),), 'cb3a39a8b3966f5a5768d6511dc436be3f07cc8d0824b0de298d89676768372e'),
    0x22886c: (2212, 10, ((0x6, 0x0), (0x8, 0x0)), '322ec07351c20fb0e2257b1e10d4378accc0f125eef05cd9f095577e8df4b8b5'),
}
EXPECTED_SLOTS = {
    0xfd6f8: (0x19d0a, 0x1aa66, 0x1c306, 0x1c476, 0x1c532),
    0x21d6fc: (0x1c4fa,),
    0x21d7e8: (0x1c50a,),
    0x21d93c: (0x1aae2,),
    0x225704: (0x1b6b2,),
    0x2263cc: (0x1b6ea,),
    0x2268d8: (0x19dba, 0x1aad2),
    0x226d4c: (0x19dca,),
    0x2283f8: (0x1c5b6,),
    0x22886c: (0x1c5c6,),
}
OWNER_POOLS = {
    (0xb0000025, 0x40cc): (0xfd6f8, 0x2268d8, 0x21d93c),
    (0xb000004c, 0x4312): (0x225704,), (0xb000004d, 0x4313): (0x2263cc,),
    (0xb0000008, 0x4017): (0xfd6f8, 0x2268d8, 0x226d4c),
    (0xb000009a, 0x42f8): (0xfd6f8, 0x21d6fc, 0x21d7e8),
    (0xb000009c, 0x4304): (0xfd6f8, 0x2283f8, 0x22886c),
}
# Records more than one owner uses, with every owner they may have.
SHARED_OWNERS = {
    DEFAULT_POOL: {(0xb0000025, 0x40cc, CONFIG_PID), (0xb0000008, 0x4017, CONFIG_PID),
                   (0xb0000094, 0x42ea, CONFIG_PID), (0xb000009a, 0x42f8, CONFIG_PID),
                   (0xb000009c, 0x4304, CONFIG_PID)},
    SHARED_STEP0_POOL: {(0xb0000025, 0x40cc, CONFIG_PID), (0xb0000008, 0x4017, CONFIG_PID)},
}
EXPECTED_OUTPUT_SHA256 = {
    0: '826e605480e2297db23a9c9799bb2895592f20c37dc168051bc4ba4dcaa477b4',
    1: 'd0baed3d815648a412690df4b3a4eea53d3c5b67d6bdd2f4eba2fb93015d62d5',
    2: '449cbe85f254e0ef0c721205fb68ded0144e4ac2d1572c6b9ae08dca84ddff00',
    3: '0a1f6ff45b6793840cbf50c629a2de735bba2be64fe9b897e5cdfaddc0794f1f',
    4: 'b88fbf1bb39fc886de07c6589e2255c6e41669d17ba12dbed2c620e012d9d248',
    5: 'c8621b65d460cd8b3eefc370fbaae70e45055086d00fe35ecd4420456a2fc1f2',
    6: '47ea0c712df84c67c83ddc66bd47fa1f016c6b8b628877c328bfb94d219f71eb',
    7: '7ced971b6d7ac3bf57676d84879e5aa38607f3b71c76555b77ef6b43b4c21aed',
}


def selected(row, mask):
    return row.parameter == CONFIG_PID and bool(OWNER_BITS.get((row.subgraph, row.instance), 0) & mask)


def validate_source(source):
    require(len(source) == SOURCE_SIZE and sha256(source) == SOURCE_SHA256,
            'Unsupported source: exact stock ACDB size and SHA-256 are required')
    acdb = Acdb(source); refs = acdb.calibrations(); graphs = acdb.graphs()
    require(len(refs) == 12159 and len(graphs) == 694, 'Unexpected calibration/graph count')
    inventory = module_inventory(acdb)
    require(len(inventory) == 2385, 'Unexpected module count')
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
        # Unlike the EVO, every expander here is switched on at every gain step.
        require(all(r.payload == struct.pack('<I', 1) for r in enables), 'Unexpected MBDRC enable state')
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
    require(set(CONFIGS) == {p for pools in OWNER_POOLS.values() for p in pools}, 'Unmapped payload')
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
        owners = {(r.subgraph, r.instance, r.parameter) for r in refs if r.pool_offset == offset}
        if offset in SHARED_OWNERS:
            require(owners == SHARED_OWNERS[offset], 'Unexpected owners of a shared record')
        else:
            require(len(owners) == 1 and all(selected(r, 7) for r in refs if r.pool_offset == offset),
                    'Unexpected non-target owner')
    require(acdb.chunks['POOL'] == (0x34a4a, 0x229118), 'Unexpected POOL location')
    return acdb, refs, graphs


def make_variant(source, mask):
    require(type(mask) is int and 0 <= mask <= 7, 'Mask must be an integer0..7')
    before, refs, graphs = validate_source(source)
    targets = [r for r in refs if selected(r, mask)]
    pool_start, pool_size = before.chunks['POOL']; insertion = pool_start + pool_size
    mutable = bytearray(source); clones = b''; edits = []; redirect = {}; cloned = []
    for pool_offset in sorted({r.pool_offset for r in targets}):
        rows = [r for r in targets if r.pool_offset == pool_offset]
        all_owners = [r for r in refs if r.pool_offset == pool_offset]
        body_at, body = before.pool(pool_offset); changed = neutral(body)
        shared = any(not selected(r, mask) for r in all_owners)
        if shared:
            # Another owner keeps the original. The selected owners have their own
            # CDDO slots, so they are pointed at a copy appended to the pool.
            require(pool_offset in SHARED_OWNERS, 'Unexpected shared record')
            output_pool = pool_size + len(clones)
            for row in rows:
                require(all(selected(r, mask) for r in refs if r.pointer_offset == row.pointer_offset),
                        'CDDO slot shared with an unselected owner; unsupported')
                redirect[row.pointer_offset] = output_pool
                struct.pack_into('<I', mutable, row.pointer_offset, output_pool)
            clones += struct.pack('<I', len(changed)) + changed
            cloned.append(pool_offset)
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
    if clones:
        require(len(clones) % 4 == 0 and len(clones) == sum(4 + CONFIGS[p][0] for p in cloned),
                'Unexpected clone size')
        struct.pack_into('<I', mutable, pool_start - 4, pool_size + len(clones))
        struct.pack_into('<I', mutable, 8, len(source) - 12 + len(clones))
    output = bytes(mutable[:insertion]) + clones + bytes(mutable[insertion:])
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
    for pool_offset in cloned:
        require(after.pool(pool_offset)[1] == before.pool(pool_offset)[1], 'Original shared record modified')
    require(after.pool(DEFAULT_POOL)[1] == before.pool(DEFAULT_POOL)[1], 'Original shared default modified')
    require(output[insertion + len(clones):] == source[insertion:], 'Following chunk bytes changed')
    if mask == 0: require(output == source, 'Stock variant changed')
    require(sha256(output) == EXPECTED_OUTPUT_SHA256[mask], 'Unexpected fixed variant output hash')
    report = {'mask': mask, 'selected_groups': [n for n, g in GROUPS.items() if mask & g['bit']],
              'sha256': sha256(output), 'size': len(output), 'target_config_rows': len(targets),
              'configuration_changes': edits, 'clone_bytes': len(clones),
              'cloned_source_pool_offsets': [hex(p) for p in cloned],
              'redirected_CDDO_slots': {hex(k): hex(v) for k, v in sorted(redirect.items())},
              'original_file_byte_changes': [{'offset': hex(i), 'old': a, 'new': b}
                   for i, (a, b) in enumerate(zip(source, mutable)) if a != b],
              'audit': {'calibration_references': len(refs), 'graph_rows': len(graphs),
                        'all_original_pool_offset_occurrences_accounted_for': True,
                        'all_unselected_calibration_payloads_identical': True,
                        'center_channels_limiter_compressor_makeup_minimum_crossover_preserved': True,
                        'both_left_and_right_speakers_covered': True,
                        'enable_parameters_preserved': True,
                        'graph_module_connection_definitions_unchanged': True,
                        'original_shared_records_and_non_target_owner_preserved': True,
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
    manifest = {'schema_version': 1, 'source': {'model': 'Pocket ACE', 'type': 'AR06', 'firmware': '01.00_20250728_private_user', 'sha256': SOURCE_SHA256, 'size': SOURCE_SIZE},
                'canonical_vendor_path': VENDOR_PATH,
                'mask_bits': {name: group['bit'] for name, group in GROUPS.items()},
                'group_scope': {'ll': 'Low-latency instances1/2 and spatial instance1',
                               'ull': 'Ultra-low-latency instances1/2',
                               'media': 'All three speaker subgraphs covering deep-buffer instances1/2, compressed instance1 and directPCM instance1'},
                'variants': variants,
                'status': 'Pocket ACE 0728 calibration candidates validated offline; boot loading and per-group listening verification pending.',
                'channel_scope': 'Combined L/R or both separate L/R records are patched. Shared records are copied for the selected owners, never edited. Center records and all module enables are unchanged.',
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
