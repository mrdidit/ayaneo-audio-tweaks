#!/usr/bin/env python3
"""Build exact Pocket S2 Pro (20251126) speaker expander variants locally; never contacts a device.

Mask bits: 1 = LL (Primary and spatial), 2 = ULL instances 1/2, 4 = shared Media device processing.
Only first-channel downward-expander slopes change. Secondary/center records,
limiter/compressor/makeup/floors and all unselected calibration remain intact.

The Pocket S2 Pro is its own platform (pineapple) with its own calibration file. Its speaker
graphs are laid out like the Pocket S mini's, with other module instances:
- LL: MBDRC 0x40cc (b0000025) has gain-step records only (no wildcard record): step 0 one
  1-band record, steps 1..15 one shared 1-band record with a second (center) channel
  configuration. The factory has the module on at every step.
- ULL: MBDRC 0x411d (b000004c) and 0x4343 (b000004d) share one 10-band payload through two
  CDDO slots. The ULL bit edits it in place once.
- Media: MBDRC 0x4350 (b0000008), one unkeyed 10-band record.
No payload is shared with an owner outside its group, so every edit is made in place.
"""
import argparse
import json
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
from patch_mbdrc_expander import Acdb, CONFIG_PID, GAIN_KEY, offset_occurrences, require, sha256

FIRMWARE = '01.00_20251126_private_user'
MODEL = 'Pocket S2 Pro'
VENDOR_PATH = '/vendor/etc/acdbdata/pineapple_qrd/QRD_acdb_cal.acdb'
SOURCE_SHA256 = '8aa692b1dafad6bec25b1ff8b4ac21a984b49c24e3ac23b9d1896cb13c2c7b5e'
SOURCE_SIZE = 2918850
ENABLE_PID = 0x08001026

GROUPS = {
    'll': {'bit': 1, 'owners': ((0xb0000025, 0x40cc),),
           'streams': ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1))},
    'ull': {'bit': 2, 'owners': ((0xb000004c, 0x411d), (0xb000004d, 0x4343)),
            'streams': ((0xa1000011, 1), (0xa1000011, 2))},
    'media': {'bit': 4, 'owners': ((0xb0000008, 0x4350),),
              'streams': ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1))},
}
OWNER_BITS = {owner: g['bit'] for g in GROUPS.values() for owner in g['owners']}
# Exact source payload identities decoded from the stock S2 Pro file:
# POOL offset: (size, bands, channel configurations, first channel mask, SHA-256).
# Mask 0x306 is left and right plus channel types 8 and 9; 0x6 is left and right.
CONFIGS = {
    0x254df4: (128, 1, 1, 0x306, '987caa7549ade1a2d5c2e95c92f49bc5224373cdb43a116998e231294c1a0d84'),
    0x254e78: (232, 1, 2, 0x6, '3d6e70113efd92e126f52b2eb6835bc8d1008cfe58090619fea9d90c438eac03'),
    0x250f7c: (1136, 10, 1, 0x6, '0eef75e3ba7881d35e7043e4506c71530af093d148a26653c0f5746b3a6c77e6'),
    0x24c624: (1136, 10, 1, 0x306, '7db24ac3355bb886b6c54eb4f2e9f9eb6adb5257836f7941baaf9a527731e414'),
}
EXPECTED_SLOTS = {0x254df4: (0x1b9a2,), 0x254e78: (0x1b9b2,),
                  0x250f7c: (0x1c63a, 0x1c692), 0x24c624: (0x1aa16,)}
# Owner: (unkeyed pool or None, gain step 0 pool or None, gain steps 1..15 pool or None).
OWNER_POOLS = {
    (0xb0000025, 0x40cc): (None, 0x254df4, 0x254e78),
    (0xb000004c, 0x411d): (0x250f7c, None, None), (0xb000004d, 0x4343): (0x250f7c, None, None),
    (0xb0000008, 0x4350): (0x24c624, None, None),
}

EXPECTED_OUTPUT_SHA256 = {
    0: SOURCE_SHA256,
    1: '91cfb18b7ad1fe821e655919e57bebb3ab5da08fe954f8094e29ada06bb407e3',
    2: 'b8cfbd9f83c04f2c2445802b343df137321aec4617666b3cb3bfe5f4b955fe1e',
    3: 'afb80598d14ea132974281bcad957a9b69a17b53b6a49e1c23231fa4ae026776',
    4: '393ee3296f9fc36f057f23b7e1629d9e56e3db782ce6af3fe1f0b563fa2046aa',
    5: '814dd48b3bf5c0cba4b595b0efc859e2e3a0a64e6cb4e98d4690e95a13763640',
    6: '8d2a99a409ef4a6f7a464c3be41f19bf789fa963cc2549b32711f1cb4efb7640',
    7: '4cf2a741ee0e2542157f1800793ce917acbd5b646a4fd3c983b49a3d30615581',
}


def selected(row, mask):
    return row.parameter == CONFIG_PID and bool(OWNER_BITS.get((row.subgraph, row.instance), 0) & mask)


def slope_offsets(payload):
    bands, = struct.unpack_from('<I', payload)
    require(bands in (1, 10), 'Unexpected band count')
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


def expected_keys(pools):
    unkeyed, step0, steps = pools
    keys = set()
    if unkeyed is not None:
        keys.add(())
    if step0 is not None:
        keys |= {((GAIN_KEY, i),) for i in range(16)}
    return keys


def validate_source(source):
    require(len(source) == SOURCE_SIZE and sha256(source) == SOURCE_SHA256,
            'Unsupported source: exact stock Pocket S2 Pro ACDB size and SHA-256 are required')
    acdb = Acdb(source); refs = acdb.calibrations(); graphs = acdb.graphs()
    require(len(refs) == 12383 and len(graphs) == 752, 'Unexpected calibration/graph count')
    inventory = module_inventory(acdb)
    for owner, pools in OWNER_POOLS.items():
        require([x for x in inventory if (x[0], x[3]) == owner] ==
                [(owner[0], 2, 0x07001017, owner[1])], 'Unexpected target module identity')
        rows = [r for r in refs if (r.subgraph, r.instance, r.parameter) == (*owner, CONFIG_PID)]
        keys = expected_keys(pools)
        require({r.keys for r in rows} == keys and len(rows) == len(keys), 'Unexpected target calibration keys')
        for r in rows:
            expected = pools[0] if not r.keys else pools[1] if r.keys[0][1] == 0 else pools[2]
            require(r.pool_offset == expected, 'Unexpected owner/key payload selection')
        # The factory has every target module on, at every gain step.
        enables = [r for r in refs if (r.subgraph, r.instance, r.parameter) == (*owner, ENABLE_PID)]
        require({r.keys for r in enables} == keys and len(enables) == len(keys) and
                all(struct.unpack('<I', r.payload) == (1,) for r in enables), 'Unexpected factory MBDRC enable state')
    for name, group in GROUPS.items():
        owners = {owner[0] for owner in group['owners']}
        actual = {tuple(sorted(keys)) for keys, sgs in graphs if owners.intersection(sgs)}
        expected = set()
        for stream, instance in group['streams']:
            keys = {0xa1000000: stream, 0xa2000000: 0xa2000001, 0xab000000: instance}
            if name != 'ull': keys[0xac000000] = 0xac000002
            expected.add(tuple(sorted(keys.items())))
        require(actual == expected, 'Unexpected graph owner for ' + name)
    for offset, (size, bands, channels, first_mask, digest) in CONFIGS.items():
        _, body = acdb.pool(offset)
        require(len(body) == size and sha256(body) == digest, 'Unexpected payload identity')
        require(struct.unpack_from('<I', body)[0] == bands and
                struct.unpack_from('<I', body, 16)[0] == channels, 'Unexpected layout')
        channel = 20 + 4 * bands
        require(struct.unpack_from('<II', body, channel) == (first_mask, 0), 'Unexpected first channel mask')
        if channels == 2:
            require(struct.unpack_from('<II', body, channel + 104) == (8, 0), 'Unexpected secondary channel mask')
        for slope in slope_offsets(body):
            require(struct.unpack_from('<H', body, slope - 12)[0] == 1 and
                    struct.unpack_from('<h', body, slope)[0] < 0, 'Unexpected DRC/slope')
        slots = sorted({r.pointer_offset for r in refs if r.pool_offset == offset})
        require(tuple(slots) == EXPECTED_SLOTS[offset] and offset_occurrences(source, offset) == slots,
                'Unmapped/changed POOL references (including other chunk consumers)')
        require(all(selected(r, 7) for r in refs if r.pool_offset == offset), 'Unexpected non-target owner')
    require(acdb.chunks['POOL'] == (0x3662a, 0x2581b8), 'Unexpected POOL location')
    return acdb, refs, graphs


def make_variant(source, mask):
    require(type(mask) is int and 0 <= mask <= 7, 'Mask must be an integer 0..7')
    before, refs, graphs = validate_source(source)
    targets = [r for r in refs if selected(r, mask)]
    mutable = bytearray(source); edits = []
    for pool_offset in sorted({r.pool_offset for r in targets}):
        rows = [r for r in targets if r.pool_offset == pool_offset]
        require(all(selected(r, mask) for r in refs if r.pool_offset == pool_offset),
                'Payload shared with an unselected owner; unsupported')
        body_at, body = before.pool(pool_offset); changed = neutral(body)
        mutable[body_at:body_at + len(body)] = changed
        channel_at = 20 + 4 * struct.unpack_from('<I', body)[0]
        edits.append({'source_pool_offset': hex(pool_offset), 'output_pool_offset': hex(pool_offset),
                      'payload_bytes': len(body), 'calibration_rows': len(rows), 'cloned': False,
                      'first_channel_mask': [hex(v) for v in struct.unpack_from('<II', body, channel_at)],
                      'scope': 'First explicit L/R record only; center/secondary records untouched',
                      'slope_offsets': list(slope_offsets(body)),
                      'old_slopes_q8': [struct.unpack_from('<h', body, x)[0] for x in slope_offsets(body)],
                      'new_slopes_q8': [0] * len(slope_offsets(body)),
                      'changed_byte_offsets': [i for i, (a, b) in enumerate(zip(body, changed)) if a != b],
                      'source_sha256': sha256(body), 'output_sha256': sha256(changed)})
    output = bytes(mutable)
    after = Acdb(output); after_refs = after.calibrations()
    require(len(output) == len(source) and len(after_refs) == len(refs) and after.graphs() == graphs,
            'Size/graph/reference count changed')
    for old, new in zip(refs, after_refs):
        require(old.identity() == new.identity() and new.pool_offset == old.pool_offset,
                'Calibration identity/order/pointer changed')
        require(new.payload == (neutral(old.payload) if selected(old, mask) else old.payload),
                'Unselected parameter or non-slope bytes changed')
    require(list(before.chunks) == list(after.chunks), 'Chunk order changed')
    for tag in before.chunks:
        if tag != 'POOL':
            require(before.chunk_bytes(tag) == after.chunk_bytes(tag), 'Unrelated chunk changed: ' + tag)
    if mask == 0: require(output == source, 'Stock variant changed')
    require(sha256(output) == EXPECTED_OUTPUT_SHA256[mask], 'Unexpected fixed variant output hash')
    report = {'mask': mask, 'selected_groups': [n for n, g in GROUPS.items() if mask & g['bit']],
              'sha256': sha256(output), 'size': len(output), 'target_config_rows': len(targets),
              'configuration_changes': edits, 'default_clone_bytes': 0, 'redirected_CDDO_slots': {},
              'original_file_byte_changes': [{'offset': hex(i), 'old': a, 'new': b}
                   for i, (a, b) in enumerate(zip(source, output)) if a != b],
              'audit': {'calibration_references': len(refs), 'graph_rows': len(graphs),
                        'all_original_pool_offset_occurrences_accounted_for': True,
                        'all_unselected_calibration_payloads_identical': True,
                        'secondary_channels_limiter_compressor_makeup_minimum_crossover_preserved': True,
                        'graph_module_connection_definitions_unchanged': True,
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
    manifest = {'schema_version': 1,
                'source': {'firmware': FIRMWARE, 'model': MODEL, 'device_type': '', 'sha256': SOURCE_SHA256,
                           'size': SOURCE_SIZE},
                'canonical_vendor_path': VENDOR_PATH, 'll_only_sha256': EXPECTED_OUTPUT_SHA256[1],
                'mask_bits': {name: group['bit'] for name, group in GROUPS.items()},
                'group_scope': {'ll': 'Low-latency instances1/2 and spatial instance1',
                                'ull': 'Ultra-low-latency instances1/2',
                                'media': 'Shared deep-buffer instances1/2, compressed instance1 and directPCM instance1'},
                'variants': variants,
                'status': 'Pocket S2 Pro calibration candidates validated offline; boot loading and per-group listening verification pending.',
                'factory_state': 'LL, ULL and Media MBDRC are on at the factory (LL at every gain step).',
                'channel_scope': 'Only first channel slopes. Secondary/center records are unchanged.',
                'limits': 'No per-app control, graph cloning, other output-route change or blanket gate bypass. File presence/hash is not proof of DSP receipt.'}
    output_dir.mkdir(parents=True, exist_ok=True); manifest_path.parent.mkdir(parents=True, exist_ok=True)
    for mask, (data, _) in results.items():
        if mask: (output_dir / variants[str(mask)]['asset']).write_bytes(data)
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    (output_dir / 'expander-variants.sha256').write_text(''.join(
        f"{variants[str(m)]['sha256']}  {variants[str(m)]['asset']}\n" for m in range(1, 8)))
    return manifest


# Stock XML files of this firmware (diagnostics/pocket-s2-pro-20261214/vendor). The Pocket
# S2 Pro reads the AR10 variants of the output policy and the volume table; the volume
# policy is the DMG/EVO stock file.
VENDOR_DIR = Path(__file__).resolve().parents[1] / 'diagnostics/pocket-s2-pro-20261214/vendor'
ASSET_DIR = Path(__file__).resolve().parents[1] / 'app/src/main/assets/payload/config/s2pro1126'
PRIMARY_PATH = '/vendor/etc/audio/sku_pineapple_qssi/audio_policy_configuration_ar10.xml'
TABLE_PATH = '/vendor/etc/default_volume_tables_ar10.xml'
MIXER_PATH = '/vendor/etc/audio/sku_pineapple/mixer_paths_pineapple_qrd.xml'
RM_PATH = '/vendor/etc/audio/sku_pineapple/resourcemanager_pineapple_qrd.xml'
TABLE_SHA256 = 'd7cce780627ce7b4003d42a1411a078bf18c6e43be864984dd58e5364bedc0a9'
VOLUMES_SHA256 = '6732440a6237e80159e71cd4b861d94b9aed6908070a43786f9e216bfbb3f2c7'  # = DMG/EVO stock
PRIMARY_SHA256 = '3cd4f7907be8c691644351d5366061beaa42945e942e97c861d7c4faed67fac7'
MIXER_SHA256 = 'a63c91faef284eee071def1e0decbde3148283c9c72ae94f1e52f587e8db4a6b'
RM_SHA256 = '09e660800999d88ec673d5c0dcb5bc23fe60c050cfafb7939d8111146a8aecc8'
# Games open the raw (FAST RAW) and the MMAP output; both play as ULTRA_LOW_LATENCY. Without
# them on the speaker route games fall back to the primary output (the Primary path).
SPEAKER_ROUTE = (b'                <route type="mix" sink="Speaker"\n'
                 b'                       sources="primary output,raw,deep_buffer,direct_pcm,compressed_offload,'
                 b'voip_rx,mmap_no_irq_out,haptics output,Telephony Rx"/>\n')
SPEAKER_ROUTE_PRIMARY = (SPEAKER_ROUTE.replace(b'primary output,raw,', b'primary output,')
                         .replace(b'voip_rx,mmap_no_irq_out,', b'voip_rx,'))
PRIMARY_PROFILE = (b'<mixPort name="primary output" role="source" '
                   b'flags="AUDIO_OUTPUT_FLAG_FAST AUDIO_OUTPUT_FLAG_PRIMARY">\n'
                   b'                    <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"')
# The speakers sit on the WSA2 macro. Idle detector: the one line of the speaker path.
# Quiet speaker: the file names no WSA2 digital volume (the driver's own default is 84),
# so the quiet variants add the two lines at 66 (-18 dB) after the volume controls.
MIXER_GATE_LINE = 402
MIXER_QUIET_AFTER_LINE = 202
MIXER_QUIET_LINES = (b'    <ctl name="WSA2_RX0 Digital Volume" value="66" />',
                     b'    <ctl name="WSA2_RX1 Digital Volume" value="66" />')
XML_OUTPUT_SHA256 = {
    'default_volume_tables.xml': TABLE_SHA256,
    'audio_policy_configuration.original.xml': PRIMARY_SHA256,
    'audio_policy_configuration.pcm8_24.xml': '07fff42baedf996dafb89abf0339d7530d33ea0a48f5903b232492ee791b6c6b',
    'game_primary/audio_policy_configuration.original.xml': '4f46f9ed1ddd22893f7e07c3b33ee7d7e59bebb958a610408ecd1b1bef8d0a50',
    'game_primary/audio_policy_configuration.pcm8_24.xml': '57b311ab26e0e13e09ca85b060aef674afbc25412fb9bb3465a387278dd67641',
    'mixer_paths_kalama_qrd_dvt.original.xml': MIXER_SHA256,
    'mixer_paths_kalama_qrd_dvt.fixed.xml': '3de70e6f56e74435b35e12b749addf14d67fb9c9350c548755db33f8dfd9556a',
    'mixer_paths_kalama_qrd_dvt.original_quiet.xml': 'b5b7397de77b815c7ea8bf0b5b38da7142f74fad94582b15f00e1648c79ff66b',
    'mixer_paths_kalama_qrd_dvt.fixed_quiet.xml': 'd21d91c223f99e4d2f0ef2e5f9370368f5099f1f9eafa5d9e75f1be46f25f4e3',
    'resourcemanager_pineapple_qrd.music.xml': '7e8f2407f8852b3d19f905ade9322b5e0073d9c00a1b3509ab98710b183895ec',
    'resourcemanager_pineapple_qrd.ull.xml': '7e7b8125ab4b307f5821371e7256d48d9ce14a243b9a2543e8c3a752845e69c3',
    'resourcemanager_pineapple_qrd.both.xml': 'd99051110f0359b18034f4774a24f466186022b8f002a9f66579cd18d43abf0c',
}


def make_policy_assets(tables, policy):
    """Keep the S2 Pro's volume table; the output policy as it is, with 24-bit primary, and both
    again with the game outputs off the speaker route."""
    require(len(tables) == 5523 and sha256(tables) == TABLE_SHA256, 'Unsupported S2 Pro default volume tables')
    require(len(policy) == 42474 and sha256(policy) == PRIMARY_SHA256,
            'Unsupported S2 Pro audio policy configuration')
    ET.fromstring(tables)
    root = ET.fromstring(policy)
    ports = root.findall(".//mixPort[@name='primary output']")
    require(len(ports) == 1 and len(ports[0].findall('profile')) == 1, 'Unexpected primary output profile count')
    require(policy.count(PRIMARY_PROFILE) == 1, 'Unexpected primary output XML layout')
    require(policy.count(SPEAKER_ROUTE) == 1 and policy.count(b'sink="Speaker"') == 1,
            'Unexpected speaker route layout')
    pcm24 = lambda data: data.replace(PRIMARY_PROFILE, PRIMARY_PROFILE.replace(
        b'AUDIO_FORMAT_PCM_16_BIT', b'AUDIO_FORMAT_PCM_8_24_BIT'))
    game_primary = policy.replace(SPEAKER_ROUTE, SPEAKER_ROUTE_PRIMARY)
    assets = {'default_volume_tables.xml': tables,
              'audio_policy_configuration.original.xml': policy,
              'audio_policy_configuration.pcm8_24.xml': pcm24(policy),
              'game_primary/audio_policy_configuration.original.xml': game_primary,
              'game_primary/audio_policy_configuration.pcm8_24.xml': pcm24(game_primary)}
    for name, data in assets.items():
        tree = ET.fromstring(data)
        if name.endswith('.xml') and 'policy_configuration' in name:
            route, = [r for r in tree.iter('route') if r.get('sink') == 'Speaker']
            sources = route.get('sources').split(',')
            require(('raw' in sources and 'mmap_no_irq_out' in sources) == (not name.startswith('game_primary/'))
                    and ('raw' in sources) == ('mmap_no_irq_out' in sources), 'Unexpected speaker route result')
    return assets


def make_mixer_assets(mixer):
    """Idle detector off (gate) and -18 dB on both speaker channels (quiet)."""
    require(len(mixer) == 64738 and sha256(mixer) == MIXER_SHA256, 'Unsupported S2 Pro mixer paths')
    ET.fromstring(mixer)
    lines = mixer.split(b'\n')
    require(lines[MIXER_GATE_LINE - 1].strip() == b'<ctl name="WSA2 Idle Detect" value="1" />' and
            sum(b'"WSA2 Idle Detect" value="1"' in line for line in lines) == 1, 'Unexpected idle detector lines')
    require(lines[MIXER_QUIET_AFTER_LINE - 1].strip() == b'<ctl name="WSA_RX1 Digital Volume" value="78" />' and
            not any(b'WSA2_RX0 Digital Volume' in line or b'WSA2_RX1 Digital Volume' in line for line in lines),
            'Unexpected speaker volume lines')
    result = {}
    for variant in ('original', 'fixed', 'original_quiet', 'fixed_quiet'):
        text = list(lines)
        if variant.startswith('fixed'):
            text[MIXER_GATE_LINE - 1] = text[MIXER_GATE_LINE - 1].replace(b'value="1"', b'value="0"')
        if variant.endswith('quiet'):
            text[MIXER_QUIET_AFTER_LINE:MIXER_QUIET_AFTER_LINE] = MIXER_QUIET_LINES
        data = b'\n'.join(text)
        ET.fromstring(data)
        # The backend's payload names are the kalama ones for every device with mixer options.
        result[f'mixer_paths_kalama_qrd_dvt.{variant}.xml'] = data
    require(result['mixer_paths_kalama_qrd_dvt.original.xml'] == mixer, 'Stock mixer changed')
    return result


def make_resource_manager_assets(rm):
    from make_exact_volume_variants import STOCK_BLOCK, VARIANTS, block
    require(len(rm) == 83600 and sha256(rm) == RM_SHA256, 'Unsupported S2 Pro resource manager')
    text = rm.decode('ascii')
    require(text.count(STOCK_BLOCK) == 1, 'Unexpected config_volume block')
    result = {f'resourcemanager_pineapple_qrd.{name}.xml': text.replace(STOCK_BLOCK, block(streams)).encode('ascii')
              for name, streams in VARIANTS.items()}
    for data in result.values():
        ET.fromstring(data)
    return result


def make_xml_assets():
    volumes = (VENDOR_DIR / 'etc/audio_policy_volumes.xml').read_bytes()
    require(sha256(volumes) == VOLUMES_SHA256, 'Unsupported S2 Pro volume policy')
    policy = (VENDOR_DIR / 'sku_pineapple_qssi/audio_policy_configuration_ar10.xml').read_bytes()
    require((VENDOR_DIR / 'sku_pineapple/audio_policy_configuration_ar10.xml').read_bytes() == policy,
            'The two AR10 policy copies differ')
    assets = make_policy_assets((VENDOR_DIR / 'etc/default_volume_tables_ar10.xml').read_bytes(), policy)
    assets.update(make_mixer_assets((VENDOR_DIR / 'sku_pineapple/mixer_paths_pineapple_qrd.xml').read_bytes()))
    assets.update(make_resource_manager_assets(
        (VENDOR_DIR / 'sku_pineapple/resourcemanager_pineapple_qrd.xml').read_bytes()))
    for name, data in assets.items():
        require(sha256(data) == XML_OUTPUT_SHA256[name], 'Unexpected XML output hash: ' + name)
    return assets


def write_xml_assets():
    assets = make_xml_assets()
    for name, data in assets.items():
        target = ASSET_DIR / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return {name: sha256(data) for name, data in assets.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path); ap.add_argument('--output-dir', type=Path)
    ap.add_argument('--manifest', type=Path)
    ap.add_argument('--check', action='store_true', help='Validate and print hashes without writing')
    ap.add_argument('--xml', action='store_true', help='Also write the XML assets of this firmware')
    args = ap.parse_args()
    source = args.source.read_bytes()
    if args.check:
        print(json.dumps({m: make_variant(source, m)[1]['sha256'] for m in range(8)}, indent=1))
        print(json.dumps({name: sha256(data) for name, data in make_xml_assets().items()}, indent=1))
        return
    require(args.output_dir and args.manifest, 'Give --output-dir and --manifest, or --check')
    manifest = generate(source, args.output_dir, args.manifest)
    if args.xml:
        require(Path(args.output_dir).resolve() == ASSET_DIR.resolve(), 'XML assets belong to ' + str(ASSET_DIR))
        write_xml_assets()
    print(json.dumps({m: {k: v[k] for k in ('asset', 'sha256', 'size')} for m, v in manifest['variants'].items()}, indent=2))


if __name__ == '__main__': main()
