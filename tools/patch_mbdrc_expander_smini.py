#!/usr/bin/env python3
"""Build exact Pocket S mini (20260123) speaker expander variants locally; never contacts a device.

Mask bits:1=LL/spatial,2=ULL instances1/2,4=shared media device processing.
Only first-channel downward-expander slopes change. Secondary/center records,
limiter/compressor/makeup/floors and all unselected calibration remain intact.

Differences from the Pocket DMG files, all checked below:
- ULL: the MBDRC instances are 0x42f7 (b000004c) and 0x42fa (b000004d). Both
  rows use one CDDO slot and one payload, so the ULL bit edits it in place once.
- LL: the gain-step records of 0x40cc are 4-band (the DMG's are 1-band), and
  the factory switches the module off for every gain step (enable 0); only the
  wildcard record has it on. The LL bit neutralises every LL slope anyway, so
  a stage that is loaded keeps no expander, but little audible change is
  expected from it.
- Media: same layout as the DMG (shared default, key 0, keys 1..15), retuned.
"""
import argparse
import json
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
from patch_mbdrc_expander import (Acdb, CONFIG_PID, GAIN_KEY, VENDOR_PATH,
    offset_occurrences, require, sha256)

FIRMWARE = '01.00_20260123_private_user'
SOURCE_SHA256 = 'd0784691497210bd506b8ea0d08df85d659bdc090248d66fe45614bfd6be100c'
SOURCE_SIZE = 2666322
ENABLE_PID = 0x08001026
DEFAULT_POOL = 0xebc00
# One unaligned byte run in SCLU happens to equal the default's POOL offset; it
# is not a 4-byte field of any chunk, and the default is cloned, never edited.
STRAY_OCCURRENCES = {DEFAULT_POOL: (0x20fc5,)}

GROUPS = {
    'll': {'bit': 1, 'owners': ((0xb0000025, 0x40cc),),
           'streams': ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1))},
    'ull': {'bit': 2, 'owners': ((0xb000004c, 0x42f7), (0xb000004d, 0x42fa)),
            'streams': ((0xa1000011, 1), (0xa1000011, 2))},
    'media': {'bit': 4, 'owners': ((0xb0000008, 0x4017),),
              'streams': ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1))},
}
OWNER_BITS = {owner: g['bit'] for g in GROUPS.values() for owner in g['owners']}
# Exact source payload identities decoded from the stock S mini file.
CONFIGS = {
    0xebc00: (128, 1, 1, '0287a037c92c3e8714af880d3393ed5fb16eac6063c40c75bf3abce6537c4770'),
    0x225690: (464, 4, 1, '63155c5dfdb6f870f590ad5637c6dc95ca4d4beae8980b15c575b446ef6befad'),
    0x225864: (892, 4, 2, 'c569671813da5db196527f7f2f7d58c19a7dea9ab26ca3b6460e06effbbfc662'),
    0x1c9934: (1136, 10, 1, '7a5b6a67055ef918d6d2a62496d8b6f9020bcad24b00c5144a884d98352f0b9d'),
    0x22609c: (1136, 10, 1, 'ff00039bfbb907b05cf2d2d12ce6d7a83532c8697b3d4c93bed63ee4606724b6'),
    0x226510: (2212, 10, 2, 'efd36599438447b9309caa59a2864573a07d725f963e03264881f82b05a3d5c9'),
}
EXPECTED_SLOTS = {
    0xebc00: (0x196b2, 0x1a486, 0x1bcbe), 0x225690: (0x1a4e2,),
    0x225864: (0x1a4f2,), 0x1c9934: (0x1b0c2,),
    0x22609c: (0x19752,), 0x226510: (0x19762,),
}
OWNER_POOLS = {
    (0xb0000025, 0x40cc): (0xebc00, 0x225690, 0x225864),
    (0xb000004c, 0x42f7): (0x1c9934,), (0xb000004d, 0x42fa): (0x1c9934,),
    (0xb0000008, 0x4017): (0xebc00, 0x22609c, 0x226510),
}
# Factory enable of each owner: wildcard record, gain-step records.
OWNER_ENABLES = {
    (0xb0000025, 0x40cc): (1, 0), (0xb0000008, 0x4017): (1, 1),
    (0xb000004c, 0x42f7): (1, None), (0xb000004d, 0x42fa): (1, None),
}


EXPECTED_OUTPUT_SHA256 = {
    0: SOURCE_SHA256,
    1: '5f241ded4ddc9a2dc23ecc1510a56e9cf76821bb687a1339323903158a9dc0a2',
    2: 'b7126298b0dc99461b91119caed32b4b53b779ccb516502139b203f76fe857c9',
    3: 'b53420b133d7907680cf543fdaec9880e83bec8ea88c00442230f304fa8c7fff',
    4: 'bba9ce6f46326758293b33aae3a86d5b84b514f174f511b31aa527a4fb6d98a7',
    5: '96b9e0b3c952c03bf40d3d5f855512b9193cbb6ddfcce4d201ae15763f749456',
    6: '3785f50f1ccc65944ffc0782ba2af8dcd26b54ffc4716b94eff6be92ed676842',
    7: 'd8093d3e0b9eac20bc992d8da86e19daf95ddc817db7d6233e3b16877f614da4',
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
    require(len(refs) == 11966 and len(graphs) == 694, 'Unexpected calibration/graph count')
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
    require(acdb.chunks['POOL'] == (0x33f52, 0x227950), 'Unexpected POOL location')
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
    manifest = {'schema_version': 1, 'source': {'firmware': FIRMWARE, 'model': 'Pocket S mini', 'device_type': 'AR16', 'sha256': SOURCE_SHA256, 'size': SOURCE_SIZE},
                'canonical_vendor_path': VENDOR_PATH, 'll_only_sha256': EXPECTED_OUTPUT_SHA256[1],
                'mask_bits': {name: group['bit'] for name, group in GROUPS.items()},
                'group_scope': {'ll': 'Low-latency instances1/2 and spatial instance1',
                               'ull': 'Ultra-low-latency instances1/2',
                               'media': 'Shared deep-buffer instances1/2, compressed instance1 and directPCM instance1'},
                'variants': variants,
                'status': 'Pocket S mini calibration candidates validated offline; boot loading and per-group listening verification pending.',
                'factory_state': 'LL MBDRC 0x40cc is switched off at the factory for every gain step (wildcard record on). Media and ULL MBDRC are on.',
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


# Stock XML files of this firmware. The volume policy, resource manager and
# primary output policy are byte-identical to files the DMG profiles already
# carry; the volume table and the mixer are the S mini's own.
TABLE_SHA256 = '3c3f7a62c1bab688d607ae552dfe608d3408f51d5d60f6e807167b11a92484b0'
PRIMARY_SHA256 = '1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef'  # = DMG 0303
PRIMARY_PCM24_SHA256 = '18c86b5fd0d255bcad59730052ebba36e1fa04af33ae81b2a81c1fdd42ed6b7e'  # = DMG 0303
MIXER_SHA256 = '883018c133186660d7dd06a97a65052c992e6b8444e325f12eff468a452720c6'
MIXER_OUTPUT_SHA256 = {
    'original': MIXER_SHA256,
    'fixed': 'a99e97bdf23e06cafd1d693aa820f25a11c96bbc87efe69697d9b3432ffe8129',
    'original_quiet': 'b65dbb76b88d1d79339b84048c18ea5d402d70d5bbc374cee4a604d54da6eb19',
    'fixed_quiet': '5a854620413416e4690427ede1c9d88fed327858285d3466fa23af7a4892dfaa',
}
# The DMG mixer variants change these lines only; the S mini file has the same
# speaker lines at the same line numbers (it differs in microphone lines only).
MIXER_EDITS = {
    'gate': {398: 'Idle Detect', 415: 'Idle Detect', 428: 'Idle Detect', 599: 'Idle Detect', 626: 'Idle Detect'},
    'quiet': {196: 'WSA_RX0 Digital Volume', 197: 'WSA_RX1 Digital Volume'},
}


def make_policy_assets(tables, policy):
    """Keep the S mini's routing and volume table; change only the primary PCM format."""
    require(len(tables) == 5412 and sha256(tables) == TABLE_SHA256,
            'Unsupported S mini default volume tables')
    require(len(policy) == 40253 and sha256(policy) == PRIMARY_SHA256,
            'Unsupported S mini audio policy configuration')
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
    require(sha256(changed) == PRIMARY_PCM24_SHA256, 'Unexpected S mini PCM24 policy output hash')
    return {'default_volume_tables.xml': tables,
            'audio_policy_configuration.original.xml': policy,
            'audio_policy_configuration.pcm8_24.xml': changed}


def make_mixer_assets(mixer):
    """Same edits as the DMG mixer variants: idle detect off (gate) and -18 dB WSA gain (quiet)."""
    require(len(mixer) == 62452 and sha256(mixer) == MIXER_SHA256, 'Unsupported S mini mixer paths')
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
                'Unexpected S mini mixer output hash: ' + variant)
        result[f'mixer_paths_kalama_qrd_dvt.{variant}.xml'] = data
    return result



def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path); ap.add_argument('--output-dir', type=Path, required=True)
    ap.add_argument('--manifest', type=Path, required=True)
    ap.add_argument('--xml-source-dir', type=Path,
                    help='Also prepare the guarded S mini XML assets from this exported vendor directory')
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
