#!/usr/bin/env python3
"""Build the Pocket FIT Elite (20260409) speaker calibration variants locally; never contacts a device.

Mask bits, the same meaning as on the other devices:
  1  LL expander      MBDRC 0x40cc (b0000025): every record's expander slopes set to 0
  2  ULL expander     MBDRC 0x49fb (b000004c) and 0x49fc (b000004d)
  4  Media expander   MBDRC 0x4017 (b0000008)
  8  Primary bass cut MSIIR 0x40e6 (b0000025): the factory high-pass stage becomes a unity stage.
                      The FIT Elite has no ULL filter stage, so this is the only cut this bit removes.
 16  Media level      Gain 0x49f9 (b0000008) -3.5 dB -> 0 dB, and the active -6.02 dB pregain of the
                      Primary MSIIR 0x40e6 -> 0 dB (the S mini parity rule).

Every installed variant (masks 1..31) also carries an MSIIR filter stage on both ULL
subgraphs, so the Speaker EQ can reach the game path (fitelite_ull_stage.py). It starts
flat and is added after the payload edits below; mask 0 stays the untouched stock file.

Every edited payload is cloned at the end of POOL and only the selected CDDO slots
are pointed at the clone. The original payloads stay in place for every other
consumer. Everything outside CDDO and POOL is byte-identical, and every
unselected calibration payload is checked unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from patch_mbdrc_expander import Acdb, CONFIG_PID, GAIN_KEY, require, sha256
import fitelite_ull_stage

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = '01.00_20260409_private_user'
MODEL = 'Pocket FIT Elite'
SOURCE = ROOT / 'diagnostics/pocket-fit-elite-20261209/vendor/etc/acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb'
SOURCE_SHA256 = '0504c5a3906f9c8abf7c0a32fef9855469c2430a23489178813025aa7e53ef25'
SOURCE_SIZE = 3298798
VENDOR_PATH = '/vendor/etc/acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb'
ASSET_DIR = ROOT / 'app/src/main/assets/payload/config/fitelite0409'
ENABLE_PID = 0x08001026
GAIN_PID = 0x08001006
PREGAIN_PID = 0x08001021
FILTER_PID = 0x08001022

LL = (0xb0000025, 0x40cc)
ULL1 = (0xb000004c, 0x49fb)
ULL2 = (0xb000004d, 0x49fc)
MEDIA = (0xb0000008, 0x4017)
PRIMARY_FILTER = (0xb0000025, 0x40e6)
MEDIA_GAIN = (0xb0000008, 0x49f9)

# Factory values read from the source file and live on the device (2026-12-09).
HIGH_PASS = (1039795409, -2069966534, 1030215460, -2068589990, 997645590)
UNITY = (1 << 30, 0, 0, 0, 0)
PREGAIN_STOCK = 0x04020C4A   # Q27, -6.02 dB
PREGAIN_UNITY = 0x08000000
GAIN_STOCK = 0x1563          # Q13, -3.5 dB
GAIN_UNITY = 0x2000

# Output hashes, pinned 2026-12-09 with the ULL filter stage (mask 31 = the file tested on the device).
EXPECTED_OUTPUT_SHA256 = {
    0: '0504c5a3906f9c8abf7c0a32fef9855469c2430a23489178813025aa7e53ef25',
    1: '3089c4a6a808ddf33901fed9614bec449db2b00a43e141e72d9e260471d0cbe2',
    2: 'c882c06c3fdca5ada7d96fa1c7d6878e67a91795800200f6ae350a5e191c2fe1',
    3: 'd785b279cf8cd77a1c02662336981aa01e2aa7a275cfacfc7233ee9412dd1bef',
    4: 'cafae57acd97ef363d065069c6bce5b036a20a42f3fd347b6ce442b0f43aa6be',
    5: 'bcfe5e048087bfea958e7e4a83226caed03ff8063237d7caff673c7573b4a2de',
    6: 'e62564321aaac45dab41903cc8a4a6cb7ab4152bafd74febd864f51df237f18b',
    7: '55cf10118db6ada9f3fa30db82a1afb1f14faad4ab7d3baa1b26af74a61f6aa3',
    8: 'ae5b58d800ac791e7e8963c781ca1fe8dec88aa6e9f6e0da0b58696e6357f60b',
    9: 'c6fda0b6183f471f973f79ff6b23c93fc06837ac4a6cd9f7c4db4b791f36a58e',
    10: 'c6436c8e00767717f1946f544af0ee92f0c5f4cb5ba4e8c6a4c9b5dc86447f5e',
    11: '2e7af93fabfc4a11cbe9c84afbfa78a76bc450258321936be004e5cb85a72ead',
    12: '69c2a3bdc3b7b8e79be47f51219c413f128b8c1465a6fb40ccfd8634f515e720',
    13: '5ccbea2212474a0997ae6772823f31da7915e2fb6fd37a4aed05f82228131125',
    14: 'ff2cf4d2e7bc586f3161bbac72c23bbabcbfb494ed42e4a6c509dffad9fbe11e',
    15: '7717ba6aded88c951eb506ea95841bd536109bc445886cefd9d56333b96c2672',
    16: '3a6a87ecb28494f053e32d7e085231374104d7e41fc4c9870d069639aff32220',
    17: '63e7c51726db69625d165c569afa71ea80b3daee1438fdd9b56b6e9ffca05408',
    18: '60efd6a315970031befe14d08e88b51c300fd3ba4b55118cc3e67b520241a7df',
    19: '759c145fab5497b1767a438b7d18a87610f14ed9f5d8d14a58736c4c4ca3b57c',
    20: '30da3f0df98a1a79d5664bbe219677e64d5a07165aa6a65f42f4a0d91f59009f',
    21: 'b0581f2b43c330a82cd268195cd4fbacb5a89f8c9c0b22c3d8a192adeddf0ace',
    22: 'a199d287fbf45f4d0a065b717ddf4a0120be12c1996def0183aa7a032860f997',
    23: '5c6ce709ea5b421ddeb41e6720629184449a31fc11fe837111621cc158ce42f3',
    24: '007ca212fcadbe114588ae343a028400fc3a9d9483506edf786d801d618f872e',
    25: '146edeb79dc4bd366856e3cbf7fb236d75fc1d0de7fe09e162c54622f7b5a3a3',
    26: 'd95dab913238e23473b17ba9993ed9351e185a126d760a90859ef63469f8b3fe',
    27: 'a032e721f1c0a2a6adbd574f2572f5143c363be07fda4da0bd7948bcd815aac0',
    28: 'fb83a4a4b77e68fe68b7a11f91a5b8cfbb319fb0b84063cd7f5a28832afede12',
    29: '4dde76b9bebdcb0ae37855f5c52c222252476341335cfed994e0d7f38dfa9fed',
    30: 'f289ca38a442c85dc53035958f8247998c082951486821b47438a581536de977',
    31: '3cdf2ff66cd1a979ab099bfc12ed9689f8ffb157d5f1e49503eae211795459ce',
}


def slope_offsets(payload):
    bands, = struct.unpack_from('<I', payload)
    require(bands in (5, 10), 'Unexpected band count')
    # First channel configuration only (the S mini rule); a second (center/secondary) one is kept.
    require(struct.unpack_from('<I', payload, 16)[0] in (1, 2) and len(payload) >= 16 + 112 * bands,
            'Unexpected MBDRC layout')
    return tuple(20 + 4 * bands + 44 + 56 * i + 12 for i in range(bands))


def neutral_expander(payload):
    result = bytearray(payload)
    for offset in slope_offsets(payload):
        require(struct.unpack_from('<H', payload, offset - 12)[0] == 1, 'DRC band not enabled')
        require(struct.unpack_from('<h', payload, offset)[0] < 0, 'Unexpected stock slope')
        struct.pack_into('<h', result, offset, 0)
    return bytes(result)


def filter_stages(payload):
    """One channel record: masks, reserved, count, count x 5 Q30 coefficients, count x int16 shifts."""
    count, = struct.unpack_from('<I', payload)
    require(count == 1, 'Unexpected filter record count')
    low, high, reserved, stages = struct.unpack_from('<IIHH', payload, 4)
    require((low, high, reserved, stages) == (6, 0, 0, 4), 'Unexpected filter header')
    values = [struct.unpack_from('<5i', payload, 16 + 20 * i) for i in range(stages)]
    shifts = struct.unpack_from('<4h', payload, 16 + 20 * stages)
    require(shifts == (2, 2, 2, 2) and len(payload) == 16 + 20 * stages + 8, 'Unexpected filter layout')
    return values


def unity_high_pass(payload):
    values = filter_stages(payload)
    require(values == [HIGH_PASS, UNITY, UNITY, UNITY], 'Unexpected factory Primary filter')
    result = bytearray(payload)
    struct.pack_into('<5i', result, 16, *UNITY)
    return bytes(result)


def unity_pregain(payload):
    require(struct.unpack('<4I', payload) == (1, 6, 0, PREGAIN_STOCK), 'Unexpected factory pregain')
    return struct.pack('<4I', 1, 6, 0, PREGAIN_UNITY)


def unity_gain(payload):
    require(struct.unpack('<I', payload) == (GAIN_STOCK,), 'Unexpected factory Media gain')
    return struct.pack('<I', GAIN_UNITY)


EDITS = (
    (1, LL, CONFIG_PID, neutral_expander),
    (2, ULL1, CONFIG_PID, neutral_expander),
    (2, ULL2, CONFIG_PID, neutral_expander),
    (4, MEDIA, CONFIG_PID, neutral_expander),
    (8, PRIMARY_FILTER, FILTER_PID, unity_high_pass),
    (16, MEDIA_GAIN, GAIN_PID, unity_gain),
    (16, PRIMARY_FILTER, PREGAIN_PID, unity_pregain),
)


def edit_for(row, mask):
    for bit, owner, pid, fn in EDITS:
        if mask & bit and (row.subgraph, row.instance) == owner and row.parameter == pid:
            return fn
    return None


def validate_source(source):
    require(len(source) == SOURCE_SIZE and sha256(source) == SOURCE_SHA256,
            'Unsupported source: exact stock FIT Elite ACDB size and SHA-256 are required')
    acdb = Acdb(source)
    refs = acdb.calibrations()
    graphs = acdb.graphs()
    require(len(refs) == 13673 and len(graphs) == 896, 'Unexpected calibration/graph count')
    for _bit, owner, pid, fn in EDITS:
        rows = [r for r in refs if (r.subgraph, r.instance) == owner and r.parameter == pid]
        require(rows, 'Missing target %x/%x/%x' % (owner[0], owner[1], pid))
        for row in rows:
            fn(row.payload)  # validates the factory payload
        if pid == CONFIG_PID and owner in (LL, MEDIA):
            require({r.keys for r in rows} == {((GAIN_KEY, i),) for i in range(16)},
                    'Unexpected expander gain-step keys')
        elif pid == CONFIG_PID:
            require({r.keys for r in rows} == {()}, 'Unexpected ULL expander keys')
    for owner in (LL, ULL1, ULL2, MEDIA, PRIMARY_FILTER, MEDIA_GAIN):
        enables = {struct.unpack('<I', r.payload)[0] for r in refs
                   if (r.subgraph, r.instance) == owner and r.parameter == ENABLE_PID}
        require(enables == {1}, 'Target module is not on at the factory')
    return acdb, refs, graphs


def make_variant(source, mask):
    require(type(mask) is int and 0 <= mask <= 31, 'Mask must be an integer 0..31')
    before, refs, graphs = validate_source(source)
    if mask == 0:
        return source, {'mask': 0, 'sha256': sha256(source), 'size': len(source)}
    pool_start, pool_size = before.chunks['POOL']
    insertion = pool_start + pool_size
    mutable = bytearray(source)
    clones = {}        # (pool offset, edit name) -> new pool offset
    appended = bytearray()
    redirect = {}      # CDDO slot -> new pool offset
    expected = {}      # CDDO slot -> expected new payload
    for row in refs:
        fn = edit_for(row, mask)
        if fn is None:
            continue
        sharers = [r for r in refs if r.pointer_offset == row.pointer_offset]
        require(all(edit_for(r, mask) is fn and r.pool_offset == row.pool_offset for r in sharers),
                'CDDO slot shared with an unselected owner')
        key = (row.pool_offset, fn.__name__)
        if key not in clones:
            changed = fn(row.payload)
            require(len(changed) == len(row.payload), 'Edit changed the payload size')
            clones[key] = pool_size + len(appended)
            appended += struct.pack('<I', len(changed)) + changed
        redirect[row.pointer_offset] = clones[key]
        expected[row.pointer_offset] = fn(row.payload)
        struct.pack_into('<I', mutable, row.pointer_offset, clones[key])
    struct.pack_into('<I', mutable, pool_start - 4, pool_size + len(appended))
    struct.pack_into('<I', mutable, 8, len(source) - 12 + len(appended))
    output = bytes(mutable[:insertion]) + bytes(appended) + bytes(mutable[insertion:])

    after = Acdb(output)
    after_refs = after.calibrations()
    require(len(after_refs) == len(refs) and after.graphs() == graphs, 'Graph/reference count changed')
    changed_rows = 0
    for old, new in zip(refs, after_refs):
        require(old.identity() == new.identity(), 'Calibration identity/order changed')
        if old.pointer_offset in redirect:
            require(new.payload == expected[old.pointer_offset] and
                    new.pool_offset == redirect[old.pointer_offset], 'Unexpected target payload')
            changed_rows += 1
        else:
            require(new.payload == old.payload and new.pool_offset == old.pool_offset,
                    'Unselected calibration changed')
    require(list(before.chunks) == list(after.chunks), 'Chunk order changed')
    for tag in before.chunks:
        if tag not in ('CDDO', 'POOL'):
            require(before.chunk_bytes(tag) == after.chunk_bytes(tag), 'Unrelated chunk changed: ' + tag)
    require(after.chunk_bytes('POOL')[:pool_size] == before.chunk_bytes('POOL'), 'Original POOL bytes changed')
    require(output[insertion + len(appended):] == source[insertion:], 'Following chunk bytes changed')
    output = fitelite_ull_stage.insert(output)
    digest = sha256(output)
    if mask in EXPECTED_OUTPUT_SHA256:
        require(digest == EXPECTED_OUTPUT_SHA256[mask], 'Unexpected variant output hash for mask %d' % mask)
    report = {'mask': mask, 'sha256': digest, 'size': len(output),
              'groups': [name for bit, name in ((1, 'll'), (2, 'ull'), (4, 'media'),
                                                (8, 'primary_bass_cut'), (16, 'media_level')) if mask & bit],
              'changed_calibration_rows': changed_rows, 'cloned_payloads': len(clones),
              'appended_pool_bytes': len(appended),
              'ull_eq_stage': {'ull1': '0x4a1a', 'ull2': '0x4a1b'},
              'redirected_CDDO_slots': {hex(k): hex(v) for k, v in sorted(redirect.items())}}
    return output, report


# Stock XML files of this firmware (diagnostics/pocket-fit-elite-20261209/vendor/etc).
VENDOR_DIR = ROOT / 'diagnostics/pocket-fit-elite-20261209/vendor/etc'
TABLE_SHA256 = '8f5c1fb389771c353ef4f8346a5851437f6cfc2d694ccc2f2e7152d5f3d17859'
VOLUMES_SHA256 = '6732440a6237e80159e71cd4b861d94b9aed6908070a43786f9e216bfbb3f2c7'  # = DMG/EVO stock
MODULE_SHA256 = '5b48f2e86003d5a1335b5a523e4f1445e6a67bac7ce6af2264a8bce6a3783ce1'
RM_SHA256 = '54c6686d639c7d3fdf19245447ea3dc8c9c4da72ba7748110007c2429a1ebe1a'
# The AIDL HAL hosts the primary module in audio_module_config_primary.xml. Games
# open the raw_out (FAST RAW) port, which PAL plays as ULTRA_LOW_LATENCY. Without
# raw_out on the speaker route they fall back to low_latency_out (the Primary path).
SPEAKER_ROUTE = ('        <route type="mix" sink="speaker" sources="low_latency_out,deep_buffer_out,'
                 'direct_pcm_out,compress_offload_out,voip_playback,raw_out,haptics_out,telephony_rx" />\n')
XML_OUTPUT_SHA256 = {
    'default_volume_tables.xml': '8f5c1fb389771c353ef4f8346a5851437f6cfc2d694ccc2f2e7152d5f3d17859',
    'audio_module_config_primary.original.xml': '5b48f2e86003d5a1335b5a523e4f1445e6a67bac7ce6af2264a8bce6a3783ce1',
    'audio_module_config_primary.game_primary.xml': '72b414f866eff30dfa756dc832af69fcae7de1186e747d95f6f9cb6702a5e1bc',
    'resourcemanager_sun_qrd_sku2.music.xml': '2fa6d3a3a52345b5e7522ff0e844e19edaf8ab6c9d297b18342675c861c5641b',
    'resourcemanager_sun_qrd_sku2.ull.xml': 'c31d7dc6d2d1a7f5d8d0cccf880162b9131dd469eeaf44efd9ac9e58a1ef9823',
    'resourcemanager_sun_qrd_sku2.both.xml': '79ebe4b3b407c220b3d523ad90e8d845e53b9bd3fc0b420327ada0b4cf3cd370',
}


def make_xml_assets():
    import xml.etree.ElementTree as ET
    from make_exact_volume_variants import STOCK_BLOCK, VARIANTS, block
    table = (VENDOR_DIR / 'default_volume_tables.xml').read_bytes()
    volumes = (VENDOR_DIR / 'audio_policy_volumes.xml').read_bytes()
    module = (VENDOR_DIR / 'audio/audio_module_config_primary.xml').read_bytes()
    rm = (VENDOR_DIR / 'audio/sku_sun/resourcemanager_sun_qrd_sku2.xml').read_bytes()
    require(sha256(table) == TABLE_SHA256, 'Unsupported FIT Elite default volume tables')
    require(sha256(volumes) == VOLUMES_SHA256, 'Unsupported FIT Elite volume policy')
    require(sha256(module) == MODULE_SHA256, 'Unsupported FIT Elite primary module configuration')
    require(sha256(rm) == RM_SHA256, 'Unsupported FIT Elite resource manager')
    text = module.decode('utf-8')
    require(text.count(SPEAKER_ROUTE) == 1, 'Unexpected speaker route layout')
    primary = text.replace(SPEAKER_ROUTE, SPEAKER_ROUTE.replace('voip_playback,raw_out,', 'voip_playback,')).encode('utf-8')
    rm_text = rm.decode('ascii')
    require(rm_text.count(STOCK_BLOCK) == 1, 'Unexpected config_volume block')
    assets = {'default_volume_tables.xml': table,
              'audio_module_config_primary.original.xml': module,
              'audio_module_config_primary.game_primary.xml': primary}
    for name, streams in VARIANTS.items():
        assets[f'resourcemanager_sun_qrd_sku2.{name}.xml'] = rm_text.replace(STOCK_BLOCK, block(streams)).encode('ascii')
    for name, data in assets.items():
        ET.fromstring(data)
        if name in XML_OUTPUT_SHA256:
            require(sha256(data) == XML_OUTPUT_SHA256[name], 'Unexpected XML output hash: ' + name)
    return assets


def generate(write=True):
    xml_assets = make_xml_assets()
    source = SOURCE.read_bytes()
    results = {mask: make_variant(source, mask) for mask in range(32)}
    variants = {}
    for mask, (_data, report) in results.items():
        asset = None if mask == 0 else f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
        variants[str(mask)] = {'asset': asset, **report}
    manifest = {
        'schema_version': 1,
        'source': {'firmware': FIRMWARE, 'model': MODEL, 'sha256': SOURCE_SHA256, 'size': SOURCE_SIZE},
        'canonical_vendor_path': VENDOR_PATH,
        'mask_bits': {'ll': 1, 'ull': 2, 'media': 4, 'primary_bass_cut': 8, 'media_level': 16},
        'variants': variants,
        'xml_assets': {name: sha256(data) for name, data in xml_assets.items()},
        'status': 'Pocket FIT Elite calibration candidates validated offline; boot loading and listening pending.',
        'factory_state': 'All target modules on. Primary MSIIR 0x40e6 on with a high-pass stage (-12 dB at 200 Hz, '
                         '-35 dB at 31.5 Hz) and a -6.02 dB pregain. Media MSIIR 0x40e5 off (left alone). '
                         'No ULL filter stage (every installed variant adds a flat one: 0x4a1a, 0x4a1b). '
                         'Media gain 0x49f9 -3.5 dB.'}
    if write:
        ASSET_DIR.mkdir(parents=True, exist_ok=True)
        for mask, (data, _report) in results.items():
            if mask:
                (ASSET_DIR / variants[str(mask)]['asset']).write_bytes(data)
        for name, data in xml_assets.items():
            (ASSET_DIR / name).write_bytes(data)
        (ASSET_DIR / 'factory-dsp-variants.json').write_text(json.dumps(manifest, indent=2) + '\n')
        (ASSET_DIR / 'factory-dsp-variants.sha256').write_text(''.join(
            f'{v["sha256"]}  {v["asset"]}\n' for m, v in variants.items() if int(m)))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Validate and print hashes without writing')
    args = parser.parse_args()
    manifest = generate(write=not args.check)
    print(json.dumps({m: v['sha256'] for m, v in manifest['variants'].items()}, indent=1))


if __name__ == '__main__':
    main()
