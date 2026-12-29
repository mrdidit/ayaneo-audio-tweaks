#!/usr/bin/env python3
"""Generate exact firmware-specific optional DSP calibrations, entirely offline.

Bits 0..2 retain the released expander variants byte-for-byte. Bit 3 replaces
only the ULL stereo bass shelf with the tested unity stage; bit 4 replaces only
EVO's three Media Gain values with unity, and on DMG 0708 the one Media Gain
value and the Media filter stage's pregain, and on the Pocket S mini its one Media
Gain value. On the Pocket S mini the Primary (game) filter stage is the third
factory cut: bit 3 also replaces its four-stage bass cut with one unity stage,
and bit 4 also sets its active -6 dB pregain to unity. New payloads are appended to POOL and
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
import patch_mbdrc_expander_smini as smini0123
import patch_mbdrc_expander_ace as ace0728
import patch_mbdrc_expander_s2pro as s2pro1126
import patch_mbdrc_expander_ds as ds1226
import patch_ull_open_level as ull_open
import patch_usb_stage as usb_stage

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
ULL_BASS_BYPASS = 8
MEDIA_GAIN_UNITY = 16
# Bit 5: the ULL volume stage opens without its unkeyed rows (tools/patch_ull_open_level.py). It goes
# with "Exact volume for low latency games". Only mask 32 is a file in the app; masks 33 to 63 are
# made on the device from the file of mask - 32 by the same five byte changes, then checked by hash.
ULL_OPEN = 32
# Bit 6: a filter stage for USB headphones in the USB device subgraph (tools/patch_usb_stage.py).
# Pocket DMG 0708 only. No file of these masks is in the app: masks 64 to 127 are made on the
# device from the file of mask - 64 by two inserts and 28 four-byte values, then checked by hash.
USB_STAGE = usb_stage.USB_STAGE
USB_STAGE_PROFILES = ('0708',)
MSIIR_CONFIG = 0x08001022
GAIN_VALUE = 0x08001006
GLOBAL_ENABLE = 0x08001026
CHANNEL_ENABLE = 0x08001020
PREGAIN = 0x08001021
STOCK_ULL = bytes.fromhex(
    '01000000feffffff0700ffff0000010079679c3d95e93288ab58483a459d6988d5731b3802000000')
# Same CONFIG as the full-bypass live audition: explicit L/R unity, original
# filter on the disjoint wildcard remainder. Enable and pregain stay unchanged.
def ull_bypass(stock):
    return (struct.pack('<I', 2)
            + struct.pack('<IIHH5ihh', 6, 0, 0, 1, 1 << 30, 0, 0, 0, 0, 2, 0)
            + struct.pack('<II', 0xfffffff8, 0xffff0007) + stock[12:])


ULL_BYPASS = ull_bypass(STOCK_ULL)
# Pocket ACE: the same one-stage ULL bass shelf with the ACE's own coefficients.
STOCK_ULL_ACE = bytes.fromhex(
    '01000000feffffff0700ffff000001009bb9413e2473f18679bce43a0a171587fb194a3902000000')
ULL_BYPASS_ACE = ull_bypass(STOCK_ULL_ACE)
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
PRIMARY_SUBGRAPH = 0xb0000025
# Pocket S mini Primary (game, low latency) filter stage: switched on, four
# factory stages on L+R (about -10 dB below 300 Hz) and an active -6 dB pregain.
STOCK_SMINI_PRIMARY_CONFIG = bytes.fromhex(
    '01000000060000000000000000000400d7eda13e166236863dbe3f3bed635086ebadfb39dea9d7'
    '3f5fe7cb80f14da23f5fe7cb80d0f7793fb88aaf3f1ad07381411f653f1ad07381faa9143fb524'
    '773f86cc1e83cb8ef83e86cc1e8380b36f3e0200020002000200')
# One unity stage on L+R: the shape of the S mini's stock Media configuration.
UNITY_STAGE_CONFIG = (struct.pack('<IIIHH', 1, 6, 0, 0, 1) + struct.pack('<5i', 1 << 30, 0, 0, 0, 0)
                      + struct.pack('<hh', 2, 0))
PRIMARY_STREAMS = ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1))
# Pocket S2 Pro Primary (game, low latency) filter stage: switched on with unity pregain and
# one factory stage on L+R, a bass shelf of about -8 dB below 250 Hz (-6.6 dB at 500 Hz).
STOCK_S2PRO_PRIMARY_CONFIG = bytes.fromhex(
    '010000000600000000000000000001006658f53dde64f58a36e97137b16e3b8b714bad3502000000')
# Pocket S2 Pro Media tuning filter 0x434f: switched on, unity pregain, five factory stages on
# every channel: a bass shelf of -8 dB below 250 Hz, dips near 500 Hz and 1 kHz, -8 dB above
# 8 kHz and a -6 dB notch at 4 kHz. The bass flag makes all five stages unity (decided
# 2026-12-14: no factory cut stays on the S2 Pro; the Speaker EQ does the shaping).
STOCK_S2PRO_MEDIA_TUNING_CONFIG = bytes.fromhex(
    '01000000feffffff0700ffff00000500da2ef83e0daa8e856456913b52f2a08584cd9b3a8d5d873f31e48f83'
    '1a863e3d31e48f83a8e3c53c6b818f3f0e34058580922a3c0e340585eb13ba3bcdc74d3f4e467fc901b05b13'
    '1c78e7b0f2e62c1d5721393fd19fd893557fa93dd19fd893ada0e23c020002000200010002000000')
S2PRO_MEDIA_TUNING_BYPASS = (STOCK_S2PRO_MEDIA_TUNING_CONFIG[:16] + struct.pack('<5i', 1 << 30, 0, 0, 0, 0) * 5
                             + struct.pack('<6h', 2, 2, 2, 2, 2, 0))
assert len(S2PRO_MEDIA_TUNING_BYPASS) == len(STOCK_S2PRO_MEDIA_TUNING_CONFIG) == 128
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
    # Pocket ACE: laid out like the EVO. Its three Media Gain blocks hold one
    # value (about -1 dB) in one record, which the low-latency Gain block and
    # other parameters also use; they keep it.
    'ace0728': {
        'legacy': ace0728, 'max_mask': 31, 'asset_dir': PAYLOAD / 'config/ace0728',
        'source': ROOT / 'diagnostics/pocket-ace-20261212/QRD_DVT_acdb_cal.acdb',
        'ull': ((0xb000004c, 0x4310, 0x1b6a6), (0xb000004d, 0x4311, 0x1b6de)),
        'ull_pool': 0x2256d8,
        'ull_stock': STOCK_ULL_ACE,
        'media_gains': (
            ('shared', 0xb0000008, 0x42e6, 0x19d6e, 0x0feef4, 0x1c85),
            ('offload', 0xb000009a, 0x4300, 0x1c4da, 0x0feef4, 0x1c85),
            ('deep_buffer', 0xb000009c, 0x430c, 0x1c596, 0x0feef4, 0x1c85),
        ),
    },
    'smini0123': {
        'legacy': smini0123, 'max_mask': 31, 'asset_dir': PAYLOAD / 'config/smini0123',
        'source': ROOT / 'diagnostics/devices/pocket-s-mini-20260123/compatibility-20261122-1739/vendor/QRD_DVT_acdb_cal.acdb',
        # Both ULL filter stages use one CDDO slot; the ULL bypass replaces it once.
        'ull': ((0xb000004c, 0x42f6, 0x1b0b6), (0xb000004d, 0x42f9, 0x1b0b6)),
        'ull_pool': 0x1c98d0,
        # One Media Gain block (-3 dB) on every speaker Media graph. The Media
        # filter stage (MSIIR 0x40e5) is switched off at the factory, so its
        # -6 dB pregain is not in the signal path and stays as it is.
        'media_gain_only': (0x42e6, 0x19716, 0xed3fc, 0x16a7),
        # Primary filter stage: instance, CONFIG slot, CONFIG POOL offset, pregain slot.
        'primary_stage': (0x40e6, 0x1a4b2, 0x225be8, 0x1a4ae),
    },
    # Pocket S2 Pro: its own platform (pineapple) and calibration file, speaker graphs laid out
    # like the S mini's with other module instances. The two ULL filter stages hold the very
    # payload of the DMG's (STOCK_ULL) through two CDDO slots.
    's2pro1126': {
        'legacy': s2pro1126, 'max_mask': 31, 'asset_dir': PAYLOAD / 'config/s2pro1126',
        'source': ROOT / 'diagnostics/pocket-s2-pro-20261214/QRD_acdb_cal.acdb',
        'ull': ((0xb000004c, 0x433c, 0x1c652), (0xb000004d, 0x433e, 0x1c686)),
        'ull_pool': 0x250f50,
        # One Media Gain block (-4.5 dB) on every speaker Media graph: instance, CDDO slot,
        # POOL offset, Q13 stock value. The Primary Gain block is unity; the two ULL Gain
        # blocks hold -2 dB and keep it.
        'gain_block': (0x4337, 0x1a9fa, 0x254de8, 0x130f),
        # Primary filter stage: instance, CONFIG slot, CONFIG POOL offset.
        'primary_shelf': (0x433b, 0x1b986, 0x25818c),
        # Media tuning filter stage: instance, CONFIG slot, CONFIG POOL offset.
        'media_shelf': (0x434f, 0x1aa0a, 0x24c5a0),
    },
    # Pocket DS: the S mini's graph with its own tuning. Both ULL filter stages hold the DMG's
    # payload (STOCK_ULL) through one CDDO slot, as on the S mini.
    'ds1226': {
        'legacy': ds1226, 'max_mask': 31, 'asset_dir': PAYLOAD / 'config/ds1226',
        'source': ROOT / 'diagnostics/pocket-ds-20261228/vendor/QRD_DVT_acdb_cal.acdb',
        'ull': ((0xb000004c, 0x42f6, 0x1b036), (0xb000004d, 0x42f9, 0x1b036)),
        'ull_pool': 0x226024,
        # One Media Gain block (-5.5 dB) on every speaker Media graph; the Media filter stage
        # (MSIIR 0x40e5) is switched off at the factory, as on the S mini.
        'media_gain_only': (0x42e6, 0x1971e, 0x2278e4, 0x10fd),
        # Primary filter stage: switched off at the factory, so there is no Primary bass cut
        # and its -6 dB pregain is not in the signal path. Nothing of it is changed.
        'primary_stage_off': 0x40e6,
    },
}
MEDIA_GAINS = (
    # name, subgraph, instance, CDDO slot, POOL offset, exact Q13 stock value
    ('shared', 0xb0000008, 0x42e6, 0x19d32, 0x2244a0, 0x0a1e),
    ('offload', 0xb000009a, 0x4300, 0x1c616, 0x0ed258, 0x16a7),
    ('deep_buffer', 0xb000009c, 0x430c, 0x1c6d2, 0x1c5cec, 0x1430),
)


def media_gains(profile):
    """The Media Gain blocks of an EVO-like calibration: the EVO's own, or the profile's."""
    return MEDIA_GAINS if profile == 'evo0708' else PROFILES[profile].get('media_gains', ())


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
            MSIIR_CONFIG: spec.get('ull_stock', STOCK_ULL),
        }
        require(len(rows) == 4 and {r.parameter: r.payload for r in rows} == expected
                and all(r.keys == () for r in rows), 'Unexpected ULL parameters/calibration keys')
        row, = [r for r in rows if r.parameter == MSIIR_CONFIG]
        require(row.pointer_offset == slot and row.pool_offset == spec['ull_pool'],
                'Unexpected ULL CONFIG reference')
    require(offset_occurrences(source, spec['ull_pool']) == sorted({x[2] for x in spec['ull']}),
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
    if 'media_gain_only' in spec:
        sg = MEDIA_SUBGRAPH
        instance, slot, pool, gain = spec['media_gain_only']
        require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                [(sg, 2, 0x07001002, instance)], 'Unexpected S mini Media Gain module identity')
        rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
        require(len(rows) == 2 and all(r.keys == () for r in rows) and
                {r.parameter: r.payload for r in rows} == {
                    GAIN_VALUE: struct.pack('<I', gain), GLOBAL_ENABLE: struct.pack('<I', 1)},
                'Unexpected S mini Media Gain parameters/calibration keys')
        row, = [r for r in rows if r.parameter == GAIN_VALUE]
        require((row.pointer_offset, row.pool_offset) == (slot, pool), 'Unexpected S mini Media Gain reference')
        # The stock value is shared with other parameters; they keep it.
        require(slot in offset_occurrences(source, pool), 'Unexpected S mini Media Gain consumers')
        # The Media filter stage is off at the factory: its pregain is inactive.
        stage = {r.parameter: r.payload for r in refs if (r.subgraph, r.instance) == (sg, 0x40e5)}
        require(stage.get(GLOBAL_ENABLE) == struct.pack('<I', 0) and stage.get(PREGAIN) == STOCK_MEDIA_PREGAIN,
                'Unexpected S mini Media filter stage state')
        # Speaker playback graphs: this is the only Gain block that is not unity.
        speaker = {sgid for keys, sgs in graphs for sgid in sgs
                   if 0xa1000000 in dict(keys) and dict(keys).get(0xa2000000) == 0xa2000001
                   and dict(keys).get(0xac000000, 0xac000002) == 0xac000002}
        gains = {(m[0], m[3]) for m in inventory if m[2] == 0x07001002 and m[0] in speaker}
        require(gains == {(sg, instance), (0xb0000025, 0x42f5)}, 'Unexpected S mini speaker Gain modules')
        require({r.parameter: r.payload for r in refs if (r.subgraph, r.instance) == (0xb0000025, 0x42f5)} ==
                {GAIN_VALUE: UNITY_GAIN, GLOBAL_ENABLE: struct.pack('<I', 1)}, 'Unexpected S mini LL Gain block')
        expected = {tuple(sorted(((0xa1000000, stream), (0xa2000000, 0xa2000001),
                                  (0xab000000, inst), (0xac000000, 0xac000002))))
                    for stream, inst in ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1))}
        require({tuple(sorted(keys)) for keys, sgs in graphs if sg in sgs} == expected,
                'Unexpected S mini Media graph scope')
    if 'primary_stage' in spec:
        sg = PRIMARY_SUBGRAPH
        instance, config_slot, config_pool, pregain_slot = spec['primary_stage']
        require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                [(sg, 2, 0x07001014, instance)], 'Unexpected S mini Primary MSIIR module identity')
        rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
        require(len(rows) == 4 and all(r.keys == () for r in rows) and
                {r.parameter: r.payload for r in rows} == {
                    GLOBAL_ENABLE: struct.pack('<I', 1), CHANNEL_ENABLE: struct.pack('<4I', 1, 6, 0, 1),
                    PREGAIN: STOCK_MEDIA_PREGAIN, MSIIR_CONFIG: STOCK_SMINI_PRIMARY_CONFIG},
                'Unexpected S mini Primary MSIIR parameters/calibration keys')
        config, = [r for r in rows if r.parameter == MSIIR_CONFIG]
        pregain, = [r for r in rows if r.parameter == PREGAIN]
        require((config.pointer_offset, config.pool_offset) == (config_slot, config_pool)
                and pregain.pointer_offset == pregain_slot, 'Unexpected S mini Primary references')
        require(offset_occurrences(source, config_pool) == [config_slot], 'Unexpected S mini Primary filter consumers')
        # The stock pregain body is shared with other parameters; they keep it.
        require(pregain_slot in offset_occurrences(source, pregain.pool_offset), 'Unexpected S mini Primary pregain consumers')
        expected = {tuple(sorted(((0xa1000000, stream), (0xa2000000, 0xa2000001),
                                  (0xab000000, inst), (0xac000000, 0xac000002))))
                    for stream, inst in PRIMARY_STREAMS}
        require({tuple(sorted(keys)) for keys, sgs in graphs if sg in sgs} == expected,
                'Unexpected S mini Primary graph scope')
    if 'primary_stage_off' in spec:
        sg = PRIMARY_SUBGRAPH
        instance = spec['primary_stage_off']
        require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                [(sg, 2, 0x07001014, instance)], 'Unexpected Pocket DS Primary MSIIR module identity')
        rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
        require(len(rows) == 4 and all(r.keys == () for r in rows) and
                {r.parameter: r.payload for r in rows if r.parameter in (GLOBAL_ENABLE, PREGAIN)} == {
                    GLOBAL_ENABLE: struct.pack('<I', 0), PREGAIN: STOCK_MEDIA_PREGAIN},
                'Unexpected Pocket DS Primary filter stage state')
    if 'gain_block' in spec:
        sg = MEDIA_SUBGRAPH
        instance, slot, pool, gain = spec['gain_block']
        require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                [(sg, 2, 0x07001002, instance)], 'Unexpected S2 Pro Media Gain module identity')
        rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
        require(len(rows) == 2 and all(r.keys == () for r in rows) and
                {r.parameter: r.payload for r in rows} == {
                    GAIN_VALUE: struct.pack('<I', gain), GLOBAL_ENABLE: struct.pack('<I', 1)},
                'Unexpected S2 Pro Media Gain parameters/calibration keys')
        row, = [r for r in rows if r.parameter == GAIN_VALUE]
        require((row.pointer_offset, row.pool_offset) == (slot, pool), 'Unexpected S2 Pro Media Gain reference')
        require(offset_occurrences(source, pool) == [slot], 'Unexpected S2 Pro Media Gain payload consumers')
        # Media has two filter stages: 0x40e5 is off at the factory (its -6 dB pregain is
        # inactive); 0x434f is the factory's speaker tuning, on (see 'media_shelf').
        stage = {r.parameter: r.payload for r in refs if (r.subgraph, r.instance) == (sg, 0x40e5)}
        require(stage.get(GLOBAL_ENABLE) == struct.pack('<I', 0) and stage.get(PREGAIN) == STOCK_MEDIA_PREGAIN,
                'Unexpected S2 Pro Media filter stage state')
        tuning = {r.parameter: r.payload for r in refs if (r.subgraph, r.instance) == (sg, 0x434f)}
        require(tuning == {GLOBAL_ENABLE: struct.pack('<I', 1),
                           CHANNEL_ENABLE: struct.pack('<4I', 1, 0xfffffffe, 0xffff0007, 1),
                           PREGAIN: struct.pack('<4I', 1, 0xfffffffe, 0xffff0007, 1 << 27),
                           MSIIR_CONFIG: STOCK_S2PRO_MEDIA_TUNING_CONFIG},
                'Unexpected S2 Pro Media tuning stage state')
        t_instance, t_slot, t_pool = spec['media_shelf']
        require([m for m in inventory if (m[0], m[3]) == (sg, t_instance)] ==
                [(sg, 2, 0x07001014, t_instance)], 'Unexpected S2 Pro Media tuning module identity')
        t_rows = [r for r in refs if (r.subgraph, r.instance) == (sg, t_instance)]
        require(len(t_rows) == 4 and all(r.keys == () for r in t_rows), 'Unexpected S2 Pro Media tuning rows')
        t_config, = [r for r in t_rows if r.parameter == MSIIR_CONFIG]
        require((t_config.pointer_offset, t_config.pool_offset) == (t_slot, t_pool),
                'Unexpected S2 Pro Media tuning references')
        require(offset_occurrences(source, t_pool) == [t_slot], 'Unexpected S2 Pro Media tuning consumers')
        speaker = {sgid for keys, sgs in graphs for sgid in sgs
                   if 0xa1000000 in dict(keys) and dict(keys).get(0xa2000000) == 0xa2000001
                   and dict(keys).get(0xac000000, 0xac000002) == 0xac000002}
        gains = {(m[0], m[3]) for m in inventory if m[2] == 0x07001002 and m[0] in speaker}
        require(gains == {(sg, instance), (0xb0000025, 0x433a), (0xb000004c, 0x41f3), (0xb000004d, 0x433d)},
                'Unexpected S2 Pro speaker Gain modules')
        require({r.parameter: r.payload for r in refs if (r.subgraph, r.instance) == (0xb0000025, 0x433a)} ==
                {GAIN_VALUE: UNITY_GAIN, GLOBAL_ENABLE: struct.pack('<I', 1)}, 'Unexpected S2 Pro LL Gain block')
        for owner in ((0xb000004c, 0x41f3), (0xb000004d, 0x433d)):
            require({r.parameter: r.payload for r in refs if (r.subgraph, r.instance) == owner} ==
                    {GAIN_VALUE: struct.pack('<I', 0x196b), GLOBAL_ENABLE: struct.pack('<I', 1)},
                    'Unexpected S2 Pro ULL Gain block')
        expected = {tuple(sorted(((0xa1000000, stream), (0xa2000000, 0xa2000001),
                                  (0xab000000, inst), (0xac000000, 0xac000002))))
                    for stream, inst in ((0xa1000001, 1), (0xa1000001, 2), (0xa100000a, 1), (0xa100000f, 1))}
        require({tuple(sorted(keys)) for keys, sgs in graphs if sg in sgs} == expected,
                'Unexpected S2 Pro Media graph scope')
    if 'primary_shelf' in spec:
        sg = PRIMARY_SUBGRAPH
        instance, config_slot, config_pool = spec['primary_shelf']
        require([m for m in inventory if (m[0], m[3]) == (sg, instance)] ==
                [(sg, 2, 0x07001014, instance)], 'Unexpected S2 Pro Primary MSIIR module identity')
        rows = [r for r in refs if (r.subgraph, r.instance) == (sg, instance)]
        require(len(rows) == 4 and all(r.keys == () for r in rows) and
                {r.parameter: r.payload for r in rows} == {
                    GLOBAL_ENABLE: struct.pack('<I', 1), CHANNEL_ENABLE: struct.pack('<4I', 1, 6, 0, 1),
                    PREGAIN: UNITY_MEDIA_PREGAIN, MSIIR_CONFIG: STOCK_S2PRO_PRIMARY_CONFIG},
                'Unexpected S2 Pro Primary MSIIR parameters/calibration keys')
        config, = [r for r in rows if r.parameter == MSIIR_CONFIG]
        require((config.pointer_offset, config.pool_offset) == (config_slot, config_pool),
                'Unexpected S2 Pro Primary references')
        require(offset_occurrences(source, config_pool) == [config_slot], 'Unexpected S2 Pro Primary filter consumers')
        expected = {tuple(sorted(((0xa1000000, stream), (0xa2000000, 0xa2000001),
                                  (0xab000000, inst), (0xac000000, 0xac000002))))
                    for stream, inst in PRIMARY_STREAMS}
        require({tuple(sorted(keys)) for keys, sgs in graphs if sg in sgs} == expected,
                'Unexpected S2 Pro Primary graph scope')
    if media_gains(profile):
        for name, sg, instance, slot, pool, gain in media_gains(profile):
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
    if 'primary_stage' in PROFILES[profile] and (row.subgraph, row.instance) == (
            PRIMARY_SUBGRAPH, PROFILES[profile]['primary_stage'][0]):
        if mask & ULL_BASS_BYPASS and row.parameter == MSIIR_CONFIG:
            require(row.payload == STOCK_SMINI_PRIMARY_CONFIG, 'Unexpected S mini Primary filter payload')
            return UNITY_STAGE_CONFIG
        if mask & MEDIA_GAIN_UNITY and row.parameter == PREGAIN:
            require(row.payload == STOCK_MEDIA_PREGAIN, 'Unexpected S mini Primary pregain payload')
            return UNITY_MEDIA_PREGAIN
    if 'primary_shelf' in PROFILES[profile] and mask & ULL_BASS_BYPASS and (
            row.subgraph, row.instance, row.parameter) == (
            PRIMARY_SUBGRAPH, PROFILES[profile]['primary_shelf'][0], MSIIR_CONFIG):
        require(row.payload == STOCK_S2PRO_PRIMARY_CONFIG, 'Unexpected S2 Pro Primary filter payload')
        return UNITY_STAGE_CONFIG
    if 'media_shelf' in PROFILES[profile] and mask & ULL_BASS_BYPASS and (
            row.subgraph, row.instance, row.parameter) == (
            MEDIA_SUBGRAPH, PROFILES[profile]['media_shelf'][0], MSIIR_CONFIG):
        require(row.payload == STOCK_S2PRO_MEDIA_TUNING_CONFIG, 'Unexpected S2 Pro Media tuning payload')
        return S2PRO_MEDIA_TUNING_BYPASS
    if mask & MEDIA_GAIN_UNITY and 'gain_block' in PROFILES[profile] and (
            row.subgraph, row.instance, row.parameter) == (
            MEDIA_SUBGRAPH, PROFILES[profile]['gain_block'][0], GAIN_VALUE):
        return UNITY_GAIN
    if mask & ULL_BASS_BYPASS and row.parameter == MSIIR_CONFIG:
        if (row.subgraph, row.instance) in {(s, i) for s, i, _ in PROFILES[profile]['ull']}:
            stock = PROFILES[profile].get('ull_stock', STOCK_ULL)
            require(row.payload == stock, 'Unexpected ULL source payload')
            return ull_bypass(stock)
    if mask & MEDIA_GAIN_UNITY and media_gains(profile) and row.parameter == GAIN_VALUE:
        if (row.subgraph, row.instance) in {(s, i) for _, s, i, _, _, _ in media_gains(profile)}:
            return UNITY_GAIN
    if mask & MEDIA_GAIN_UNITY and 'media_gain_only' in PROFILES[profile] and row.subgraph == MEDIA_SUBGRAPH:
        if (row.instance, row.parameter) == (PROFILES[profile]['media_gain_only'][0], GAIN_VALUE):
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
        'primary_bass_cut_bypass': bool(mask & ULL_BASS_BYPASS) and ('primary_stage' in spec or 'primary_shelf' in spec),
        'primary_pregain_unity': bool(mask & MEDIA_GAIN_UNITY) and 'primary_stage' in spec,
        # Only where a Media tuning stage exists, so the other devices' manifests keep their bytes.
        **({'media_tuning_filter_bypass': bool(mask & ULL_BASS_BYPASS)} if 'media_shelf' in spec else {}),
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
                'limits': 'Exact firmware calibrations. Boot/restart required; file hashes identify loaded calibration, not live DSP readback. DMG ULL bypass, EVO Media gain unity, DMG Media gain and pregain unity and S mini Media gain unity, Primary bass cut bypass and Primary pregain unity require listening verification.'}
    opened = {mask: ull_open.apply(data) for mask, (data, _) in results.items()}
    changes = {tuple(ull_open.edits(data)) for data, _ in results.values()}
    require(len(changes) == 1, 'The ULL open-level bytes are not at one place in every variant')
    changes = changes.pop()
    require(len(changes) == 5 and all(was in (0x0d, 0x18) and now in (0x07, 0x14) for _, was, now in changes),
            'Unexpected ULL open-level bytes')
    manifest['ull_open'] = {
        'mask_bit': ULL_OPEN, 'asset': f'QRD_DVT_acdb_cal.expander_{ULL_OPEN}.acdb',
        'edits': [{'offset': offset, 'from': was, 'to': now} for offset, was, now in changes],
        'variants': {str(mask + ULL_OPEN): sha256(data) for mask, data in opened.items()},
        'limits': 'Five bytes of the variant of mask - 32: the unkeyed rows of the ULL volume stage '
                  '(b00000c6/450b, b000014a/48b5) are left out, so the stage does not open at 0 dB. '
                  'Heard and recorded on a Pocket DMG 0708 only.'}
    if profile in USB_STAGE_PROFILES:
        # Every file the device can hold without the stage: masks 0 to 31 and their bit 32 twins.
        bases = {mask: data for mask, (data, _) in results.items()}
        bases.update({mask + ULL_OPEN: data for mask, data in opened.items()})
        steps = usb_stage.recipe(bases[0])
        staged = {}
        for mask, data in bases.items():
            require(usb_stage.recipe(data) == steps, 'The USB stage steps are not the same in every variant')
            staged[mask + USB_STAGE] = usb_stage.apply(data)
            require(usb_stage.compose(data, steps) == staged[mask + USB_STAGE],
                    'The device steps give another USB stage file')
        require(len({sha256(data) for data in staged.values()} | {sha256(data) for data in bases.values()})
                == 2 * len(bases), 'USB stage variants are not distinct')
        manifest['usb_stage'] = {
            'mask_bit': USB_STAGE, 'asset': 'usb-stage.pool', 'asset_sha256': sha256(steps['added']),
            'subgraph': hex(usb_stage.SUBGRAPH), 'module': hex(usb_stage.MSIIR), 'instance': hex(usb_stage.INSTANCE),
            'sgit_insert': steps['sgit_insert'], 'sgit_bytes_hex': steps['sgit_bytes'].hex(),
            'pool_start': steps['pool_start'], 'pool_size_offset': steps['pool_size_offset'],
            'values': [{'offset': offset, 'value': value} for offset, value in steps['values']],
            'pointers': [{'offset': offset, 'delta': delta} for offset, delta in steps['pointers']],
            'variants': {str(mask): sha256(data) for mask, data in sorted(staged.items())},
            'limits': 'The file of mask - 64 with one MSIIR module (no calibration entry) added to the USB '
                      'device subgraph. It works when the USB end runs at 16 or 24 bit, so it goes with the '
                      'resource manager variant that asks for 24 bit on USB. Heard on a Pocket DMG 0708 only.'}
        manifest['usb_stage_pool'] = steps['added'].hex()
    return results, manifest, opened[0]


# Masks 8-31 of the earlier S mini test build, made before the Primary filter edits. They
# are recognised as this app's own mounted files so the next Apply can replace them; nothing
# loads them as current (the EQ helper does not accept them).
SUPERSEDED = {'smini0123': {
    8: '7a487404a286f1830e6c56c9c5ce84bde736534a65e071890e5cbb57f175bc92',
    9: '9ba6f8d566c38ff52e59aeb5ae6bd4c532ef70d43904c15a0ea0b564305a7ecb',
    10: '28899a38fbfc58b7e7fb6680bf03755381a1230b7edd663ff7658906b0e1e996',
    11: 'e609acf97e76db072baaf76c424ddfb96c954f3b00f1e7990dcb381bf8f6b748',
    12: '4955ad1b4df6ddb82f419da5a01481e7d49811fb90711a68e71a8849c40bf563',
    13: 'ce5c6d7424934c6c42b77937256e3ef632ede3d8e66e35542377add4d548f30a',
    14: 'da8174e6eeaf7bed8903f359a381212199733a8b00dada45c655e4ffdd49d58a',
    15: 'bf406a1ddcd12fd9db27647d41745752002da15559651fa076735a8d183fe23d',
    16: '71a291b4bf232ed02bcb7e56b65df7fa61cdfe12e6840c8a80991b544826aaaa',
    17: '3e9ba57dc3d7e884d5de2da4c0d5c545bbcbb1e20ec9687aadaaf1145782be88',
    18: 'd8db5aee6f9d1a0f135144afa28651ff5ad83a2949ea8e63bce03c82e3007c60',
    19: 'c0e9c079aad8d92f0ef1786a23683f2dd8cf00902d50836cd4684e50b4bebc90',
    20: 'c961ba5d4b1a20e076bf4bea37d6844149153681415d53885de25e6c21a94186',
    21: '3529f3a364f7c131ef8de0b04df80ad4d08633c2c0b78333c6d2f9f67015fc04',
    22: 'e6225886af72c9f4f6b7b5d7bf48d8a477b2ccbf8381309eee027a04ad7a5c9d',
    23: '51d5cfe86eb2dd61761436d3e47bbabed2f0193087e00261393454426b9b4b96',
    24: '21058eac4c82744e1e961a67583f26fb2d5ac418cdc4f62db0b7bbcef2a908ba',
    25: 'ab4f1d42d15de3168ec0ed32db694833b55cc94a9c10968f6fc0086daa691d97',
    26: 'd1e4b2bf22c864fadaed6ca41ad5ed13d56dda928f0f949e6b94682bc7b2fe77',
    27: 'c5da11eb9f123d1498681372bf08821bf9989414223e877649644a82eb0b925f',
    28: '6768010ec33053b4d65adf8b489aa62eb11bcfdae7a00cc53cfb082c43fc3517',
    29: '81d5dacd8d8283c1f64b56ee41ecd65eefdd2dbd4f8a77f98f3f9632d7077b42',
    30: '2723ace0eecdf1d84d8cfa7c48b0f065f9fc2015d617beb5f9b92317be0f2060',
    31: '4bceec5e21d633f6af94c94afde595d67f115c481250013c5cb6dbf88f5dbc72',
}}


def render_shell(manifests):
    lines = ['#!/system/bin/sh', '# Generated by tools/patch_factory_dsp.py. Do not edit.',
             '# Profile-specific exact ACDB hashes; unsupported inputs fail closed.',
             'factory_dsp_profile_hash() {', '    case "$1:$2" in']
    for profile, manifest in manifests.items():
        for mask, variant in manifest['variants'].items():
            lines.append(f'        {profile}:{mask}) printf \'%s\\n\' {variant["sha256"]};;')
        for mask, digest in manifest.get('ull_open', {}).get('variants', {}).items():
            lines.append(f'        {profile}:{mask}) printf \'%s\\n\' {digest};;')
        for mask, digest in manifest.get('usb_stage', {}).get('variants', {}).items():
            lines.append(f'        {profile}:{mask}) printf \'%s\\n\' {digest};;')
    lines += ['        *) return 1;;', '    esac', '}', 'factory_dsp_hash_mask() {', '    case "$1:$2" in']
    for profile, manifest in manifests.items():
        for mask, variant in manifest['variants'].items():
            lines.append(f'        {profile}:{variant["sha256"]}) printf \'%s\\n\' {mask};;')
        for mask, digest in manifest.get('ull_open', {}).get('variants', {}).items():
            lines.append(f'        {profile}:{digest}) printf \'%s\\n\' {mask};;')
        for mask, digest in manifest.get('usb_stage', {}).get('variants', {}).items():
            lines.append(f'        {profile}:{digest}) printf \'%s\\n\' {mask};;')
    lines += ['        *) return 1;;', '    esac', '}', 'factory_dsp_masks() {', '    case "$1" in']
    for profile, manifest in manifests.items():
        lines.append(f'        {profile}) printf \'%s\\n\' "{" ".join(manifest["variants"])}";;')
    lines += ['        *) return 1;;', '    esac', '}',
              '# The ULL volume stage without its unkeyed rows (mask bit 32): "<decimal offset>:<octal byte>" for',
              '# each byte that differs from the file of mask - 32. Profiles without it return 1.',
              'factory_dsp_ull_open_edits() {', '    case "$1" in']
    for profile, manifest in manifests.items():
        if 'ull_open' in manifest:
            edits = ' '.join('%d:%03o' % (edit['offset'], edit['to']) for edit in manifest['ull_open']['edits'])
            lines.append(f'        {profile}) printf \'%s\\n\' "{edits}";;')
    lines += ['        *) return 1;;', '    esac', '}',
              '# The same places with the stock bytes: the file of mask 32 becomes the stock file again, which',
              '# the app does not carry. Only where the USB headphone stage needs the stock file as its base.',
              'factory_dsp_ull_open_undo() {', '    case "$1" in']
    for profile, manifest in manifests.items():
        if 'ull_open' in manifest and 'usb_stage' in manifest:
            edits = ' '.join('%d:%03o' % (edit['offset'], edit['from']) for edit in manifest['ull_open']['edits'])
            lines.append(f'        {profile}) printf \'%s\\n\' "{edits}";;')
    lines += ['        *) return 1;;', '    esac', '}',
              '# The USB headphone filter stage (mask bit 64): how the file of mask - 64 becomes the file of the',
              '# mask. "<offset of the 8 bytes for SGIT> <offset of the POOL size> <POOL start> <size of the new',
              '# records> <their sha256>", offsets of the file before the change. Profiles without it return 1.',
              'factory_dsp_usb_stage() {', '    case "$1" in']
    for profile, manifest in manifests.items():
        if 'usb_stage' in manifest:
            stage = manifest['usb_stage']
            lines.append(f'        {profile}) printf \'%s\\n\' "{stage["sgit_insert"]} {stage["pool_size_offset"]} '
                         f'{stage["pool_start"]} {len(stage["sgit_bytes_hex"]) // 2} {stage["asset_sha256"]}";;')
    lines += ['        *) return 1;;', '    esac', '}',
              '# The 8 bytes SGIT gains, as octal escapes for printf.',
              'factory_dsp_usb_stage_module() {', '    case "$1" in']
    for profile, manifest in manifests.items():
        if 'usb_stage' in manifest:
            octal = ''.join('\\%03o' % byte for byte in bytes.fromhex(manifest['usb_stage']['sgit_bytes_hex']))
            lines.append(f"        {profile}) printf '%s\\n' '{octal}';;")
    lines += ['        *) return 1;;', '    esac', '}',
              '# Four-byte values of the changed file, "<offset before the change>:<value>": constants first,',
              '# then after "+" the graph rows, whose value is the old POOL size plus the number given.',
              'factory_dsp_usb_stage_values() {', '    case "$1" in']
    for profile, manifest in manifests.items():
        if 'usb_stage' in manifest:
            stage = manifest['usb_stage']
            constants = ' '.join('%d:%d' % (v['offset'], v['value']) for v in stage['values'])
            pointers = ' '.join('%d:%d' % (v['offset'], v['delta']) for v in stage['pointers'])
            lines.append(f'        {profile}) printf \'%s\\n\' "{constants} + {pointers}";;')
    lines += ['        *) return 1;;', '    esac', '}', '# Superseded own files: replaceable by Apply, never current.',
              'factory_dsp_superseded_mask() {', '    case "$1:$2" in']
    for profile, variants in SUPERSEDED.items():
        for mask, sha in variants.items():
            lines.append(f'        {profile}:{sha}) printf \'%s\\n\' {mask};;')
    lines += ['        *) return 1;;', '    esac', '}', '']
    return '\n'.join(lines)


def render_native(manifests):
    lines = ['/* Generated by tools/patch_factory_dsp.py. Do not edit. */',
             '#ifndef EQ_FACTORY_DSP_PROFILES_H', '#define EQ_FACTORY_DSP_PROFILES_H',
             '#define EQ_FACTORY_ULL_BASS_BYPASS 8u', '#define EQ_FACTORY_MEDIA_GAIN_UNITY 16u',
             '#define EQ_FACTORY_USB_STAGE 64u',
             'struct eq_factory_dsp_hash { const char *profile; const char *sha256; unsigned mask; };',
             'static const struct eq_factory_dsp_hash eq_factory_dsp_hashes[] = {']
    for profile, manifest in manifests.items():
        for mask, variant in manifest['variants'].items():
            lines.append(f' {{"{profile}", "{variant["sha256"]}", {mask}u}},')
        # The same variants with mask bit 32: the EQ helper works on them as on mask - 32.
        for mask, digest in manifest.get('ull_open', {}).get('variants', {}).items():
            lines.append(f' {{"{profile}", "{digest}", {mask}u}},')
        # And with mask bit 64, the USB headphone stage: nothing of the speaker graphs differs.
        for mask, digest in manifest.get('usb_stage', {}).get('variants', {}).items():
            lines.append(f' {{"{profile}", "{digest}", {mask}u}},')
    lines += ['};', '#define EQ_FACTORY_DSP_HASH_COUNT (sizeof(eq_factory_dsp_hashes)/sizeof(eq_factory_dsp_hashes[0]))',
              'static const unsigned char eq_factory_ull_bypass_config[76] = {' + ','.join(map(str, ULL_BYPASS)) + '};',
              '/* Pocket ACE: the same bypass over the ACE\'s own ULL bass shelf. */',
              'static const unsigned char eq_factory_ace_ull_bypass_config[76] = {' + ','.join(map(str, ULL_BYPASS_ACE)) + '};',
              '/* DMG 0708 with the Media gain flag: the Media filter stage is loaded with unity pregain. */',
              'static const unsigned char eq_factory_dmg_media_stock_pregain[16] = {' + ','.join(map(str, STOCK_MEDIA_PREGAIN)) + '};',
              'static const unsigned char eq_factory_dmg_media_unity_pregain[16] = {' + ','.join(map(str, UNITY_MEDIA_PREGAIN)) + '};',
              '/* S mini Primary: the ULL bass flag loads one unity stage; the Media gain flag loads unity pregain. */',
              'static const unsigned char eq_factory_smini_primary_bypass_config[40] = {' + ','.join(map(str, UNITY_STAGE_CONFIG)) + '};',
              '/* S2 Pro Media tuning filter 0x434f, read only: the factory stages, and all unity under the bass flag. */',
              'static const unsigned char eq_factory_s2pro_media_tuning_stock[128] = {' + ','.join(map(str, STOCK_S2PRO_MEDIA_TUNING_CONFIG)) + '};',
              'static const unsigned char eq_factory_s2pro_media_tuning_flat[128] = {' + ','.join(map(str, S2PRO_MEDIA_TUNING_BYPASS)) + '};',
              '#endif', '']
    return '\n'.join(lines)


def generate():
    # Validate every combination before changing generated assets.
    products = {name: build_profile(spec['source'].read_bytes(), name) for name, spec in PROFILES.items()}
    manifests = {name: manifest for name, (_, manifest, _) in products.items()}
    # The Pocket FIT Elite builds all 31 of its variants itself (tools/patch_fitelite.py);
    # its manifest joins the generated hash maps here, after its assets are checked.
    fit_dir = PAYLOAD / 'config/fitelite0409'
    fit_manifest = json.loads((fit_dir / 'factory-dsp-variants.json').read_text())
    for mask, variant in fit_manifest['variants'].items():
        if int(mask):
            require(sha256((fit_dir / variant['asset']).read_bytes()) == variant['sha256'],
                    'FIT Elite asset mismatch: ' + variant['asset'])
    for name, (results, manifest, open_stock) in products.items():
        directory = PROFILES[name]['asset_dir']
        (directory / manifest['ull_open']['asset']).write_bytes(open_stock)
        for mask, (data, _) in results.items():
            if not mask:
                continue
            target = directory / manifest['variants'][str(mask)]['asset']
            if mask < 8:
                require(target.read_bytes() == data, 'Released expander asset mismatch: ' + str(target))
            else:
                target.write_bytes(data)
        pool = manifest.pop('usb_stage_pool', None)
        if pool is not None:
            (directory / manifest['usb_stage']['asset']).write_bytes(bytes.fromhex(pool))
        (directory / 'factory-dsp-variants.json').write_text(json.dumps(manifest, indent=2) + '\n')
        (directory / 'factory-dsp-variants.sha256').write_text(''.join(
            f'{v["sha256"]}  {v["asset"]}\n' for m, v in manifest['variants'].items() if int(m))
            + f'{manifest["ull_open"]["variants"][str(ULL_OPEN)]}  {manifest["ull_open"]["asset"]}\n')
    manifests['fitelite0409'] = fit_manifest
    (PAYLOAD / 'factory_dsp_profiles.sh').write_text(render_shell(manifests))
    (ROOT / 'tools/native/eq_factory_dsp_profiles.h').write_text(render_native(manifests))
    return manifests


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    manifests = generate()
    print(json.dumps({name: {'variants': len(m['variants']), 'new_assets': len(m['variants']) - 8}
                      for name, m in manifests.items()}, indent=2))
