#!/usr/bin/env python3
"""Patch one known Pocket DMG ACDB locally. Never communicates with a device.

Only the downward-expander slope in the first channel configuration of speaker
subgraph b0000025 / module instance 40cc is changed. Gain profiles explicitly
select L/R; the default has an all-channel mask within this subgraph. Its shared
default is cloned inside POOL; other modules retain their original payload.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct

SOURCE_SHA256 = '5ea49e3636a83421e52a1eaaa201e59c4b915e9332924cbb283c6bb0da3eee1f'
SOURCE_SIZE = 2668018
OUTPUT_SHA256 = 'bdd200d0edff928c075122b02bc8ecf296c7e0adcb6824e24fcbf8660ba1d43a'
VENDOR_PATH = '/vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb'
TARGET_SG = 0xb0000025
TARGET_IID = 0x40cc
CONFIG_PID = 0x08001028
GAIN_KEY = 0xd2000000
SLOPE_OFFSET = 80
DEFAULT_POOL = 0xfd7b4
GAIN0_POOL = 0x222d68
GAIN_OTHER_POOL = 0x222dec
DEFAULT_SLOT = 0x1a5d2
EXPECTED_SLOTS = {
    DEFAULT_POOL: [0x196fe, DEFAULT_SLOT, 0x1be5a],
    GAIN0_POOL: [0x1a626],
    GAIN_OTHER_POOL: [0x1a636],
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Calibration:
    subgraph: int
    instance: int
    parameter: int
    keys: tuple
    pool_offset: int
    pointer_offset: int
    body_offset: int
    payload: bytes

    def identity(self):
        return self.subgraph, self.instance, self.parameter, self.keys, self.pointer_offset

    def is_target(self):
        return (self.subgraph, self.instance, self.parameter) == (TARGET_SG, TARGET_IID, CONFIG_PID)


class Acdb:
    def __init__(self, data):
        self.data = data
        require(data[:8] == b'ACDB\0\0\0\0', 'Unexpected ACDB file/type header')
        require(self.uints(8)[0] == len(data) - 12, 'ACDB declared file size mismatch')
        self.chunks = {}
        pos = 12
        while pos < len(data):
            require(pos + 8 <= len(data), 'Truncated chunk header')
            tag = data[pos:pos + 4].decode('ascii')
            size = self.uints(pos + 4)[0]
            require(tag not in self.chunks, 'Duplicate chunk ' + tag)
            require(pos + 8 + size <= len(data), 'Truncated chunk ' + tag)
            self.chunks[tag] = (pos + 8, size)
            pos += 8 + size
        require(pos == len(data), 'Chunk chain does not end at EOF')

    def uints(self, offset, count=1):
        require(0 <= offset <= len(self.data) - count * 4, 'Read outside ACDB')
        return struct.unpack_from('<' + 'I' * count, self.data, offset)

    def chunk(self, tag, offset=0, size=0):
        start, length = self.chunks[tag]
        require(0 <= offset <= length - size, 'Read outside chunk ' + tag)
        return start + offset

    def chunk_bytes(self, tag):
        start, size = self.chunks[tag]
        return self.data[start:start + size]

    def pool(self, offset):
        start = self.chunk('POOL', offset, 4)
        size = self.uints(start)[0]
        self.chunk('POOL', offset + 4, size)
        return start + 4, self.data[start + 4:start + 4 + size]

    def calibrations(self):
        """Reverse-index every CSLU/CDLU parameter, without a target filter."""
        p = self.chunk('CSLU')
        nsg = self.uints(p)[0]
        p += 4
        refs = []
        for _ in range(nsg):
            sg, ntables = self.uints(p, 2)
            p += 8
            tables = [self.uints(p + 8 * i, 2) for i in range(ntables)]
            p += 8 * ntables
            for keyoff, lutoff in tables:
                k = self.chunk('CAKT', keyoff, 4)
                nk = self.uints(k)[0]
                self.chunk('CAKT', keyoff + 4, 4 * nk)
                keys = self.uints(k + 4, nk)
                q = self.chunk('CDLU', lutoff, 8)
                nk2, nr = self.uints(q, 2)
                require(nk == nk2, 'Calibration key count mismatch')
                self.chunk('CDLU', lutoff + 8, nr * (4 * nk + 12))
                q += 8
                for _ in range(nr):
                    values = self.uints(q, nk)
                    de, do, _extra = self.uints(q + 4 * nk, 3)
                    q += 4 * nk + 12
                    d = self.chunk('CDDE', de, 4)
                    o = self.chunk('CDDO', do, 4)
                    count = self.uints(d)[0]
                    require(count == self.uints(o)[0], 'Parameter definition/offset count mismatch')
                    self.chunk('CDDE', de + 4, count * 8)
                    self.chunk('CDDO', do + 4, count * 4)
                    for i in range(count):
                        iid, pid = self.uints(d + 4 + 8 * i, 2)
                        slot = o + 4 + 4 * i
                        pooloff = self.uints(slot)[0]
                        bodyoff, payload = self.pool(pooloff)
                        refs.append(Calibration(sg, iid, pid, tuple(zip(keys, values)),
                                                pooloff, slot, bodyoff, payload))
        require(p == sum(self.chunks['CSLU']), 'CSLU did not parse exactly')
        return refs

    def graphs(self):
        p = self.chunk('GKVT')
        ntables = self.uints(p)[0]
        p += 4
        graphs = []
        for _ in range(ntables):
            nk, nentries = self.uints(p, 2)
            p += 8
            for _ in range(nentries):
                keys = self.uints(p, nk)
                lut = self.uints(p + 4 * nk)[0]
                p += 4 * nk + 4
                q = self.chunk('GKVL', lut, 8)
                nk2, nr = self.uints(q, 2)
                require(nk == nk2, 'Graph key count mismatch')
                self.chunk('GKVL', lut + 8, nr * (4 * nk + 8))
                q += 8
                for _ in range(nr):
                    values = self.uints(q, nk)
                    sgpool, _props = self.uints(q + 4 * nk, 2)
                    q += 4 * nk + 8
                    _, body = self.pool(sgpool)
                    count, = struct.unpack_from('<I', body)
                    pos = 4
                    subgraphs = []
                    for _ in range(count):
                        sg, nd = struct.unpack_from('<II', body, pos)
                        pos += 8 + nd * 4
                        require(pos <= len(body), 'Truncated graph list')
                        subgraphs.append(sg)
                    require(pos == len(body), 'Graph list did not parse exactly')
                    graphs.append((tuple(zip(keys, values)), tuple(subgraphs)))
        require(p == sum(self.chunks['GKVT']), 'GKVT did not parse exactly')
        return graphs

    def tagged_modules(self):
        p = self.chunk('TMLU')
        count = self.uints(p)[0]
        self.chunk('TMLU', 4, count * 12)
        require(4 + count * 12 == self.chunks['TMLU'][1], 'TMLU did not parse exactly')
        result = []
        for i in range(count):
            sg, tag, off = self.uints(p + 4 + 12 * i, 3)
            q = self.chunk('TMDE', off, 4)
            nm = self.uints(q)[0]
            self.chunk('TMDE', off + 4, 8 * nm)
            for j in range(nm):
                module, instance = self.uints(q + 4 + 8 * j, 2)
                result.append((sg, tag, module, instance))
        return result


def slope(payload):
    return struct.unpack_from('<h', payload, SLOPE_OFFSET)[0]


def neutral(payload):
    body = bytearray(payload)
    struct.pack_into('<h', body, SLOPE_OFFSET, 0)
    return bytes(body)


def validate_config(payload, default=False):
    require(len(payload) in (128, 232), 'Unexpected config size')
    bands, limiter, _delay, _history, configs = struct.unpack_from('<5I', payload)
    require(bands == 1 and limiter == 1 and configs == (len(payload) - 24) // 104,
            'Unexpected MBDRC layout/limiter')
    masks = struct.unpack_from('<II', payload, 24)
    require(masks == ((0xffffffff, 0xffff0007) if default else (6, 0)), 'Unexpected channel mask')
    require(struct.unpack_from('<h', payload, 68)[0] == 1, 'DRC is not enabled')
    require(slope(payload) == (-102 if default else -256), 'Unexpected expander slope')
    require(struct.unpack_from('<i', payload, 92)[0] == (-50331648 if default else -83886080),
            'Unexpected expander minimum gain')
    if configs == 2:
        require(struct.unpack_from('<II', payload, 128) == (8, 0), 'Unexpected secondary channel mask')


def offset_occurrences(data, value):
    needle = struct.pack('<I', value)
    positions = []
    start = 0
    while True:
        pos = data.find(needle, start)
        if pos < 0:
            return positions
        positions.append(pos)
        start = pos + 1


def make_patch(source):
    require(len(source) == SOURCE_SIZE and sha256(source) == SOURCE_SHA256,
            'Unsupported source: exact stock ACDB size and SHA-256 are required')
    before = Acdb(source)
    require([m for m in before.tagged_modules() if m[0] == TARGET_SG and m[3] == TARGET_IID]
            == [(TARGET_SG, 0xc000002b, 0x07001017, TARGET_IID)],
            'Unexpected target tagged module identity')
    refs = before.calibrations()
    target = [r for r in refs if r.is_target()]
    require(len(target) == 17, 'Expected default and 16 gain calibration rows')
    require({r.keys for r in target} == {()} | {((GAIN_KEY, n),) for n in range(16)},
            'Unexpected target calibration keys')
    require({r.pool_offset for r in target} == {DEFAULT_POOL, GAIN0_POOL, GAIN_OTHER_POOL},
            'Unexpected target payload references')
    for r in target:
        expected_pool = DEFAULT_POOL if not r.keys else GAIN0_POOL if r.keys[0][1] == 0 else GAIN_OTHER_POOL
        require(r.pool_offset == expected_pool, 'Unexpected gain/payload mapping')
        validate_config(r.payload, not r.keys)
    for off, slots in EXPECTED_SLOTS.items():
        require(offset_occurrences(source, off) == slots, 'Unexpected pooled-payload sharing/reference')
        require(sorted({r.pointer_offset for r in refs if r.pool_offset == off}) == slots,
                'A pooled-payload reference was not mapped by CSLU/CDLU')
    shared_default = [r for r in refs if r.pool_offset == DEFAULT_POOL]
    require({(r.subgraph, r.instance, r.parameter) for r in shared_default} == {
        (0xb0000008, 0x4017, CONFIG_PID), (TARGET_SG, TARGET_IID, CONFIG_PID),
        (0xb0000094, 0x42ea, CONFIG_PID)}, 'Unexpected shared-default owners')
    for off in (GAIN0_POOL, GAIN_OTHER_POOL):
        require(all(r.is_target() for r in refs if r.pool_offset == off), 'Gain payload is shared')

    graphs = before.graphs()
    target_graphs = [keys for keys, sgs in graphs if TARGET_SG in sgs]
    expected_graphs = {
        tuple(sorted({0xa1000000: stream, 0xa2000000: 0xa2000001,
                      0xab000000: instance, 0xac000000: 0xac000002}.items()))
        for stream, instance in ((0xa100000e, 1), (0xa100000e, 2), (0xa1000018, 1))}
    require({tuple(sorted(g)) for g in target_graphs} == expected_graphs,
            'Target subgraph is used by an unexpected graph')

    pool_start, pool_size = before.chunks['POOL']
    insertion = pool_start + pool_size
    require((pool_start, pool_size, insertion) == (0x34116, 0x227e2c, 0x25bf42),
            'Unexpected POOL layout')
    _, original_default = before.pool(DEFAULT_POOL)
    clone = struct.pack('<I', len(original_default)) + neutral(original_default)
    require(len(clone) == 132, 'Unexpected clone length')
    mutable = bytearray(source)
    for off in (GAIN0_POOL, GAIN_OTHER_POOL):
        bodyoff, body = before.pool(off)
        mutable[bodyoff:bodyoff + len(body)] = neutral(body)
    struct.pack_into('<I', mutable, DEFAULT_SLOT, pool_size)
    struct.pack_into('<I', mutable, pool_start - 4, pool_size + len(clone))
    struct.pack_into('<I', mutable, 8, len(source) - 12 + len(clone))
    output = bytes(mutable[:insertion]) + clone + bytes(mutable[insertion:])
    after = Acdb(output)
    after_refs = after.calibrations()
    require(len(refs) == len(after_refs), 'Calibration reference count changed')
    require(before.graphs() == after.graphs(), 'Graph definitions changed')
    for old, new in zip(refs, after_refs):
        require(old.identity() == new.identity(), 'Calibration identity/order changed')
        require(new.payload == (neutral(old.payload) if old.is_target() else old.payload),
                'Unexpected calibration payload modification')
        require(new.pool_offset == (pool_size if old.is_target() and not old.keys else old.pool_offset),
                'Unexpected calibration reference change')
    require(list(before.chunks) == list(after.chunks), 'Chunk list/order changed')
    for tag in before.chunks:
        if tag not in ('CDDO', 'POOL'):
            require(before.chunk_bytes(tag) == after.chunk_bytes(tag), 'Non-target chunk changed: ' + tag)
    require(output[insertion + len(clone):] == source[insertion:], 'Following chunks were changed')
    require(after.pool(DEFAULT_POOL)[1] == original_default, 'Shared default was modified')
    require(sha256(output) == OUTPUT_SHA256, 'Unexpected output hash')

    changed = []
    for off in (DEFAULT_POOL, GAIN0_POOL, GAIN_OTHER_POOL):
        bodyoff, body = before.pool(off)
        newoff = pool_size if off == DEFAULT_POOL else off
        newbodyoff, newbody = after.pool(newoff)
        changed.append({
            'source_pool_offset': hex(off), 'output_pool_offset': hex(newoff),
            'source_body_file_offset': hex(bodyoff), 'output_body_file_offset': hex(newbodyoff),
            'payload_size': len(body), 'calibration_row_count': sum(r.pool_offset == off for r in target),
            'channel_mask_lsb': hex(struct.unpack_from('<I', body, 24)[0]),
            'channel_mask_msb': hex(struct.unpack_from('<I', body, 28)[0]),
            'channel_scope': ('Default all-channel mask within the target subgraph; may affect additional spatial channels. Reserved mask bits are preserved.'
                              if off == DEFAULT_POOL else 'Explicit left/right mask 0x6; any secondary channel configuration is unchanged.'),
            'slope_field_payload_offset': SLOPE_OFFSET, 'slope_field_size': 2,
            'old_slope_signed_q8': slope(body), 'new_slope_signed_q8': slope(newbody),
            'old_bytes': body[80:82].hex(), 'new_bytes': newbody[80:82].hex(),
            'changed_payload_byte_offsets': [i for i, (a, b) in enumerate(zip(body, newbody)) if a != b],
            'source_payload_sha256': sha256(body), 'output_payload_sha256': sha256(newbody),
            'min_gain_raw_q23_preserved': struct.unpack_from('<i', body, 92)[0],
            'all_other_payload_bytes_identical': body[:80] == newbody[:80] and body[82:] == newbody[82:]})
    scalar_edits = [
        {'field': 'file declared payload size', 'file_offset': 8, 'before': len(source) - 12,
         'after': len(output) - 12},
        {'field': 'POOL chunk size', 'file_offset': pool_start - 4, 'before': pool_size,
         'after': pool_size + len(clone)},
        {'field': 'target default CDDO pointer', 'file_offset': DEFAULT_SLOT,
         'before': DEFAULT_POOL, 'after': pool_size}]
    manifest = {
        'status': 'Offline candidate; persistent ACDB loading and post-reboot listening are not yet verified.',
        'device_actions': 'None. This tool only reads/writes local files.',
        'canonical_vendor_path': VENDOR_PATH,
        'source': {'sha256': sha256(source), 'size': len(source)},
        'output': {'sha256': sha256(output), 'size': len(output)},
        'target': {'subgraph': hex(TARGET_SG), 'module': '0x7001017', 'instance': hex(TARGET_IID),
                   'parameter': hex(CONFIG_PID), 'field': 'first channel configuration down_expdr_slope: explicit L/R for gain profiles, all-channel default mask',
                   'unique_configs': 3, 'calibration_rows': 17,
                   'graph_keys': [{hex(k): hex(v) for k, v in g} for g in target_graphs],
                   'scope': 'Speaker PCM low-latency instances 1/2 and speaker spatial-audio instance 1; not all output routes. Default uses an all-channel mask within this subgraph; only gain profiles explicitly select L/R. Spatial behavior remains untested.'},
        'configuration_changes': changed,
        'pool_clone': {'insertion_file_offset': hex(insertion), 'inserted_bytes': len(clone),
                       'new_pool_relative_offset': hex(pool_size),
                       'original_default_retained': True, 'following_chunk_bytes_identical': True},
        'structural_scalar_edits': scalar_edits,
        'original_file_byte_changes_before_clone_insertion': [
            {'file_offset': hex(i), 'before': a, 'after': b}
            for i, (a, b) in enumerate(zip(source, mutable)) if a != b],
        'sharing_audit': {
            'all_calibration_parameter_references_checked': len(refs), 'all_graph_rows_checked': len(graphs),
            'all_file_occurrences_of_source_pool_offsets': {
                hex(off): [hex(pos) for pos in slots] for off, slots in EXPECTED_SLOTS.items()},
            'occurrence_scan_includes_all_nonPOOL_chunks_and_POOL': True,
            'all_occurrences_accounted_for_by_CDDO': True,
            'other_default_owners_preserved': [
                {'subgraph': hex(r.subgraph), 'instance': hex(r.instance),
                 'graphs': [{hex(k): hex(v) for k, v in keys}
                            for keys, sgs in graphs if r.subgraph in sgs]}
                for r in shared_default if not r.is_target()],
            'gain_payloads_exclusive_to_target': True},
        'validation': {'all_non_target_calibration_bodies_identical': True,
                       'target_enable_parameters_unchanged': True,
                       'limiter_compressors_makeup_minimum_and_secondary_channel_unchanged': True,
                       'graph_definitions_identical': True,
                       'all_chunks_except_CDDO_POOL_identical': True,
                       'chunk_chain_and_declared_sizes_valid': True},
        'field_encoding_evidence': {
            'source': 'diagnostics/precision-test/reference-source/mbdrc_api.h',
            'url': 'https://github.com/AudioReach/audioreach-engine/blob/d416046c2acc858400adcc605b86954c63c34cae/modules/processing/gain_control/iir_mbdrc/api/mbdrc_api.h',
            'encoding': 'signed int16 little-endian, Q8, documented range -32768..0; zero is representable and permitted.',
            'interpretation': 'Slope zero neutralized the observed low-volume problem in the live gain0 test. Persistence and other target profiles remain to be verified.'},
        'format_evidence': {
            'public_source': 'diagnostics/precision-test/reference-source/acdb_parser.h',
            'actual_library_review': 'Independent libar-acdb review: acdb_parser_validate_file checks ACDB/type and filesize=actual-12; no checksum/signature check. Chunk lookup is sequential; CDDO payload pointers are relative to POOL.',
            'workspace': 'QWSP and all other vendor files remain unchanged.'}}
    return output, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--manifest', required=True, type=Path)
    args = parser.parse_args()
    require(args.source.resolve() != args.output.resolve(), 'Source and output must differ')
    require(args.manifest.resolve() not in (args.source.resolve(), args.output.resolve()),
            'Manifest path must differ from binary paths')
    output, manifest = make_patch(args.source.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(output)
    args.manifest.write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'output': str(args.output), 'sha256': sha256(output), 'size': len(output),
                      'manifest': str(args.manifest), 'validation': 'passed'}, indent=2))


if __name__ == '__main__':
    main()
