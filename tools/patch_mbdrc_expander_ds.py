#!/usr/bin/env python3
"""Build exact Pocket DS (20261226) speaker expander variants locally; never contacts a device.

Mask bits:1=LL/spatial,2=ULL instances1/2,4=shared media device processing.
Only first-channel downward-expander slopes change. Secondary/center records,
limiter/compressor/makeup/floors and all unselected calibration remain intact.

The file has the Pocket S mini's graph (694 graph rows, the same tagged modules)
with its own tuning. Differences from the S mini, all checked below:
- ULL: the same instances 0x42f7 / 0x42fa and the same payload bytes as on the
  S mini, at another POOL offset.
- LL: the gain-step records of 0x40cc are 1-band (as on the DMG), and the
  factory has the module ON for every gain step.
- Media: same layout (shared default, key 0, keys 1..15), retuned.
- No stray byte run equals the shared default's POOL offset.
"""
import argparse
import json
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
from patch_mbdrc_expander import (Acdb, CONFIG_PID, GAIN_KEY, VENDOR_PATH,
    offset_occurrences, require, sha256)

FIRMWARE = '01.00_20261226_private_user'
SOURCE_SHA256 = '2f48d328b301c5edd329168411915e9e5c05d2ec6cc5e26856ca49f3568def9f'
SOURCE_SIZE = 2666082
ENABLE_PID = 0x08001026
DEFAULT_POOL = 0xfd7b4
# Every occurrence of the default's POOL offset in the file is a CDDO slot.
STRAY_OCCURRENCES = {}

GROUPS = {
    'll': {'bit': 1, 'owners': ((0xb0000025, 0x40cc),),
           'streams': ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1))},
    'ull': {'bit': 2, 'owners': ((0xb000004c, 0x42f7), (0xb000004d, 0x42fa)),
            'streams': ((0xa1000011, 1), (0xa1000011, 2))},
    'media': {'bit': 4, 'owners': ((0xb0000008, 0x4017),),
              'streams': ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1))},
}
OWNER_BITS = {owner: g['bit'] for g in GROUPS.values() for owner in g['owners']}
# Exact source payload identities decoded from the stock Pocket DS file.
CONFIGS = {
    0xfd7b4: (128, 1, 1, '0287a037c92c3e8714af880d3393ed5fb16eac6063c40c75bf3abce6537c4770'),
    0x222b64: (128, 1, 1, 'f79c8c7c89df84df03573d6d51caa696e54963ad0b04bd2678085e3aa1ba2845'),
    0x222be8: (232, 1, 2, '6eb19c12c4b3cfedf78197f967b9f3bbe96184735e31734a541b458c7d4b1fe8'),
    0x226a24: (1136, 10, 1, '7a5b6a67055ef918d6d2a62496d8b6f9020bcad24b00c5144a884d98352f0b9d'),
    0x2252f0: (1136, 10, 1, 'd4e81b151cd893d3bdeff13bcc710c2dcbd28048857274a7d4c20e7be488dac5'),
    0x225764: (2212, 10, 2, '4d381bc17a1b3df8e4e68faf83ceeaa3babddebe3a546a3c0bae5100199d824e'),
}
EXPECTED_SLOTS = {
    0xfd7b4: (0x196ba, 0x1a406, 0x1bc3e), 0x222b64: (0x1a462,),
    0x222be8: (0x1a472,), 0x226a24: (0x1b042,),
    0x2252f0: (0x1975a,), 0x225764: (0x1976a,),
}
OWNER_POOLS = {
    (0xb0000025, 0x40cc): (0xfd7b4, 0x222b64, 0x222be8),
    (0xb000004c, 0x42f7): (0x226a24,), (0xb000004d, 0x42fa): (0x226a24,),
    (0xb0000008, 0x4017): (0xfd7b4, 0x2252f0, 0x225764),
}
# Factory enable of each owner: wildcard record, gain-step records.
OWNER_ENABLES = {
    (0xb0000025, 0x40cc): (1, 1), (0xb0000008, 0x4017): (1, 1),
    (0xb000004c, 0x42f7): (1, None), (0xb000004d, 0x42fa): (1, None),
}


EXPECTED_OUTPUT_SHA256 = {
    0: SOURCE_SHA256,
    1: '1b6b420cedcbceb889a8376e8684da03b5cc6df040ba53c3d1955cb22a45a712',
    2: '156d992a52f1f3a65ccd8cf40b4eeef0a421ff60a7b3212fe093a8b023272626',
    3: '8e33cde170be3c6eb73692606f1cf47d05b484a4594db07d9c955b8da1d939d8',
    4: '4c8019ce785772dfcf9b1450f16604a00f02d390f9a20b2c2541fa86110339d5',
    5: '78c6115a06b3a5b480a98be504c64efd609790aaa85c0cb29e15114c8821ea3e',
    6: 'f730d494f0ee04b8b008b098b24e7a15a89b36288fcc27a1b31f95cdd3049d82',
    7: '578a2749e09d10f66e732e380e52316882d5b7fe7e2a5df475dab4ee74aea073',
}


def selected(row, mask):
    return row.parameter == CONFIG_PID and bool(OWNER_BITS.get((row.subgraph, row.instance), 0) & mask)


def slope_offsets(payload):
    bands, = struct.unpack_from('<I', payload)
    require(bands in (1, 4, 10), 'Unexpected band count')
    return tuple(20 + 4 * bands + 44 + 56 * i + 12 for i in range(bands))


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
    require(len(refs) == 11967 and len(graphs) == 694, 'Unexpected calibration/graph count')
    inventory = module_inventory(acdb)
    for owner, pools in OWNER_POOLS.items():
        require([x for x in inventory if (x[0], x[3]) == owner] ==
                [(owner[0], 2, 0x07001017, owner[1])], 'Unexpected target module identity')
        rows = [r for r in refs if (r.subgraph, r.instance, r.parameter) == (*owner, CONFIG_PID)]
        expected_keys = {()} if len(pools) == 1 else {()} | {((GAIN_KEY, i),) for i in range(16)}
        require({r.keys for r in rows} == expected_keys and len(rows) == len(expected_keys),
                'Unexpected target calibration keys')
        for r in rows:
            expected = pools[0] if not r.keys else pools[1] if r.keys[0][1] == 0 else pools[2]
            require(r.pool_offset == expected, 'Unexpected owner/key payload selection')
    for owner, (default_on, steps_on) in OWNER_ENABLES.items():
        rows = [r for r in refs if (r.subgraph, r.instance, r.parameter) == (*owner, ENABLE_PID)]
        expected = {(): default_on} if steps_on is None else {
            (): default_on, **{((GAIN_KEY, i),): steps_on for i in range(16)}}
        require({r.keys: struct.unpack('<I', r.payload)[0] for r in rows} == expected and
                len(rows) == len(expected), 'Unexpected factory MBDRC enable state')
    for name, group in GROUPS.items():
        owners = {owner[0] for owner in group['owners']}
        actual = {tuple(sorted(keys)) for keys, sgs in graphs if owners.intersection(sgs)}
        expected = set()
        for stream, instance in group['streams']:
            keys = {0xa1000000: stream, 0xa2000000: 0xa2000001, 0xab000000: instance}
            if name != 'ull': keys[0xac000000] = 0xac000002
            expected.add(tuple(sorted(keys.items())))
        require(actual == expected, 'Unexpected graph owner for ' + name)
    for offset, (size, bands, channels, digest) in CONFIGS.items():
        _, body = acdb.pool(offset)
        require(len(body) == size and sha256(body) == digest, 'Unexpected payload identity')
        require(struct.unpack_from('<II', body) == (bands, 1) and
                struct.unpack_from('<I', body, 16)[0] == channels, 'Unexpected layout/limiter')
        channel = 20 + 4 * bands
        require(struct.unpack_from('<II', body, channel) ==
                ((0xffffffff, 0xffff0007) if offset == DEFAULT_POOL else (6, 0)), 'Unexpected first channel mask')
        for slope in slope_offsets(body):
            require(struct.unpack_from('<H', body, slope - 12)[0] == 1 and
                    struct.unpack_from('<h', body, slope)[0] < 0, 'Unexpected DRC/slope')
        slots = sorted({r.pointer_offset for r in refs if r.pool_offset == offset})
        occurrences = [x for x in offset_occurrences(source, offset) if x not in STRAY_OCCURRENCES.get(offset, ())]
        require(tuple(slots) == EXPECTED_SLOTS[offset] and occurrences == slots,
                'Unmapped/changed POOL references (including other chunk consumers)')
        if offset != DEFAULT_POOL:
            require(all(selected(r, 7) for r in refs if r.pool_offset == offset), 'Unexpected non-target owner')
    default_owners = {(r.subgraph, r.instance, r.parameter) for r in refs if r.pool_offset == DEFAULT_POOL}
    require(default_owners == {(0xb0000025, 0x40cc, CONFIG_PID), (0xb0000008, 0x4017, CONFIG_PID),
                               (0xb0000094, 0x42ea, CONFIG_PID)}, 'Unexpected shared default owners')
    require(acdb.chunks['POOL'] == (0x33eae, 0x227904), 'Unexpected POOL location')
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
        channel_at = 20 + 4 * struct.unpack_from('<I', body)[0]
        edits.append({'source_pool_offset': hex(pool_offset), 'output_pool_offset': hex(output_pool),
                      'payload_bytes': len(body), 'calibration_rows': len(rows), 'cloned': shared,
                      'first_channel_mask': [hex(v) for v in struct.unpack_from('<II', body, channel_at)],
                      'scope': 'Wildcard default record within selected subgraphs' if pool_offset == DEFAULT_POOL else 'First explicit L/R record only; center/secondary records untouched',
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
                        'secondary_channels_limiter_compressor_makeup_minimum_crossover_preserved': True,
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
    manifest = {'schema_version': 1, 'source': {'firmware': FIRMWARE, 'model': 'Pocket DS', 'device_type': 'AR11', 'sha256': SOURCE_SHA256, 'size': SOURCE_SIZE},
                'canonical_vendor_path': VENDOR_PATH, 'll_only_sha256': EXPECTED_OUTPUT_SHA256[1],
                'mask_bits': {name: group['bit'] for name, group in GROUPS.items()},
                'group_scope': {'ll': 'Low-latency instances1/2 and spatial instance1',
                               'ull': 'Ultra-low-latency instances1/2',
                               'media': 'Shared deep-buffer instances1/2, compressed instance1 and directPCM instance1'},
                'variants': variants,
                'status': 'Pocket DS calibration candidates validated offline; boot loading and per-group listening verification pending.',
                'factory_state': 'LL, Media and ULL MBDRC are on at the factory, LL and Media for every gain step.',
                'channel_scope': 'Only first channel slopes. GAIN profiles use L/R. Shared fallback default uses its original wildcard mask within selected subgraphs. Secondary/center records are preserved.',
                'limits': 'No per-app control, graph cloning, other output-route change or blanket gate bypass. File presence/hash is not proof of DSP receipt.'}
    output_dir = Path(output_dir); manifest_path = Path(manifest_path)
    output_dir.mkdir(parents=True, exist_ok=True); manifest_path.parent.mkdir(parents=True, exist_ok=True)
    for mask, (data, _) in results.items():
        if mask: (output_dir / variants[str(mask)]['asset']).write_bytes(data)
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    (output_dir / 'expander-variants.sha256').write_text(''.join(
        f"{variants[str(m)]['sha256']}  {variants[str(m)]['asset']}\n" for m in range(1, 8)))
    return manifest


# Stock XML files of this firmware. The volume policy, resource manager, primary
# output policy and volume table are byte-identical to the DMG 0303's; the mixer
# is byte-identical to the Pocket S mini's.
TABLE_SHA256 = '700b3e3979801bc09875e948bfae489d4c488e8b17911e8dcc2eebbfd17bb4ec'  # = DMG 0303
PRIMARY_SHA256 = '1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef'  # = DMG 0303
PRIMARY_PCM24_SHA256 = '18c86b5fd0d255bcad59730052ebba36e1fa04af33ae81b2a81c1fdd42ed6b7e'  # = DMG 0303
MIXER_SHA256 = '883018c133186660d7dd06a97a65052c992e6b8444e325f12eff468a452720c6'  # = S mini
MIXER_OUTPUT_SHA256 = {
    'original': MIXER_SHA256,
    'fixed': 'a99e97bdf23e06cafd1d693aa820f25a11c96bbc87efe69697d9b3432ffe8129',
    'original_quiet': 'b65dbb76b88d1d79339b84048c18ea5d402d70d5bbc374cee4a604d54da6eb19',
    'fixed_quiet': '5a854620413416e4690427ede1c9d88fed327858285d3466fa23af7a4892dfaa',
}
# The same edits at the same lines as on the S mini, whose mixer file this is.
MIXER_EDITS = {
    'gate': {398: 'Idle Detect', 415: 'Idle Detect', 428: 'Idle Detect', 599: 'Idle Detect', 626: 'Idle Detect'},
    'quiet': {196: 'WSA_RX0 Digital Volume', 197: 'WSA_RX1 Digital Volume'},
}


def make_policy_assets(tables, policy):
    """Keep the DS's routing and volume table; change only the primary PCM format."""
    require(len(tables) == 5133 and sha256(tables) == TABLE_SHA256,
            'Unsupported Pocket DS default volume tables')
    require(len(policy) == 40253 and sha256(policy) == PRIMARY_SHA256,
            'Unsupported Pocket DS audio policy configuration')
    ET.fromstring(tables)
    root = ET.fromstring(policy)
    ports = root.findall(".//mixPort[@name='primary output']")
    require(len(ports) == 1 and len(ports[0].findall('profile')) == 1,
            'Unexpected primary output profile count')
    original = (b'<mixPort name="primary output" role="source" '
                b'flags="AUDIO_OUTPUT_FLAG_FAST AUDIO_OUTPUT_FLAG_PRIMARY">\n'
                b'                    <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"')
    require(policy.count(original) == 1, 'Unexpected primary output XML layout')
    changed = policy.replace(original, original.replace(b'AUDIO_FORMAT_PCM_16_BIT', b'AUDIO_FORMAT_PCM_8_24_BIT'))
    require(sha256(changed) == PRIMARY_PCM24_SHA256, 'Unexpected Pocket DS PCM24 policy output hash')
    return {'default_volume_tables.xml': tables,
            'audio_policy_configuration.original.xml': policy,
            'audio_policy_configuration.pcm8_24.xml': changed}


def make_mixer_assets(mixer):
    """Same edits as the DMG mixer variants: idle detect off (gate) and -18 dB WSA gain (quiet)."""
    require(len(mixer) == 62452 and sha256(mixer) == MIXER_SHA256, 'Unsupported Pocket DS mixer paths')
    ET.fromstring(mixer)
    lines = mixer.split(b'\n')

    def edit(text, number, name, old, new):
        line = text[number - 1]
        expected = f'<ctl name="{name}" value="{old}" />'.encode()
        require(line.strip() == expected, f'Unexpected mixer line {number}')
        text[number - 1] = line.replace(f'value="{old}"'.encode(), f'value="{new}"'.encode())

    result = {}
    for variant in ('original', 'fixed', 'original_quiet', 'fixed_quiet'):
        text = list(lines)
        if variant.startswith('fixed'):
            for number, name in MIXER_EDITS['gate'].items():
                edit(text, number, name, 1, 0)
        if variant.endswith('quiet'):
            for number, name in MIXER_EDITS['quiet'].items():
                edit(text, number, name, 84, 66)
        data = b'\n'.join(text)
        ET.fromstring(data)
        require(sha256(data) == MIXER_OUTPUT_SHA256[variant],
                'Unexpected Pocket DS mixer output hash: ' + variant)
        result[f'mixer_paths_kalama_qrd_dvt.{variant}.xml'] = data
    return result



def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path); ap.add_argument('--output-dir', type=Path, required=True)
    ap.add_argument('--manifest', type=Path, required=True)
    ap.add_argument('--xml-source-dir', type=Path,
                    help='Also prepare the guarded Pocket DS XML assets from this exported vendor directory')
    args = ap.parse_args()
    output_paths = [args.output_dir / f'QRD_DVT_acdb_cal.expander_{m}.acdb' for m in range(1, 8)]
    output_paths.append(args.output_dir / 'expander-variants.sha256')
    require(args.source.resolve() not in {p.resolve() for p in output_paths + [args.manifest]},
            'Source must not be an output path')
    xml_assets = {}
    if args.xml_source_dir:
        xml_assets.update(make_policy_assets((args.xml_source_dir / 'default_volume_tables.xml').read_bytes(),
                                             (args.xml_source_dir / 'audio_policy_configuration.xml').read_bytes()))
        xml_assets.update(make_mixer_assets((args.xml_source_dir / 'mixer_paths_kalama_qrd_dvt.xml').read_bytes()))
        require(args.source.resolve() not in {(args.output_dir / n).resolve() for n in xml_assets} and
                args.manifest.resolve() not in {(args.output_dir / n).resolve() for n in xml_assets},
                'Source/manifest must not be an XML output path')
    manifest = generate(args.source.read_bytes(), args.output_dir, args.manifest)
    for name, data in xml_assets.items():
        (args.output_dir / name).write_bytes(data)
    print(json.dumps({m: {k: v[k] for k in ('asset', 'sha256', 'size')} for m, v in manifest['variants'].items()}, indent=2))


if __name__ == '__main__': main()
