#!/usr/bin/env python3
"""The ULL volume stage's opening level: takes its unkeyed rows out of a calibration file.

Works on files only. Never communicates with a device.

On the Pocket DMG, EVO, S mini and ACE the two ULL speaker subgraphs (b00000c6, b000014a) hold,
besides the 16 rows keyed by the volume level, six unkeyed rows for their volume stage (instances
450b and 48b5), among them a gain of 0 dB. With "Exact volume for low latency games" on, PAL sends
no level key, so the stage opens at that 0 dB before PAL's own gain arrives: a pop when a game
comes back from the background. The Pocket FIT Elite's file has no such rows and does not pop.

The edit makes the two unkeyed parameter lists end before the volume stage's entries, as on the
Elite: five bytes change, the size stays, nothing is moved. It was heard and recorded on a
Pocket DMG 0708 (diagnostics/ull-return-pop-20261213).
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from patch_mbdrc_expander import Acdb, require  # noqa: E402

# subgraph: (volume stage instance, the instances that stay)
STAGES = {0xb00000c6: (0x450b, (0x4501, 0x4503, 0x4504)),
          0xb000014a: (0x48b5, (0x48b1, 0x48b3, 0x48b4))}
VOLUME_PARAMETERS = (0x08001035, 0x08001036, 0x08001037, 0x08001038, 0x08001039, 0x0800103d)
KEPT_ENTRIES = 7
FULL_ENTRIES = KEPT_ENTRIES + len(VOLUME_PARAMETERS)


def lookup_rows(acdb):
    """Every calibration lookup row: (subgraph, key count, CDDE offset, CDDO offset, instance list pool offset)."""
    p = acdb.chunk('CSLU')
    count = acdb.uints(p)[0]
    p += 4
    rows = []
    for _ in range(count):
        subgraph, tables = acdb.uints(p, 2)
        p += 8
        for index in range(tables):
            key_offset, lut_offset = acdb.uints(p + 8 * index, 2)
            keys = acdb.uints(acdb.chunk('CAKT', key_offset, 4))[0]
            q = acdb.chunk('CDLU', lut_offset, 8)
            keys_again, row_count = acdb.uints(q, 2)
            require(keys == keys_again, 'Calibration key count mismatch')
            q += 8
            for _ in range(row_count):
                rows.append((subgraph, keys) + acdb.uints(q + 4 * keys, 3))
                q += 4 * keys + 12
        p += 8 * tables
    return rows


def edits(data):
    """The byte changes, as a sorted list of (file offset, old byte, new byte). Empty when already made."""
    acdb = Acdb(data)
    rows = lookup_rows(acdb)
    found = {}
    for subgraph, (stage, kept) in STAGES.items():
        unkeyed = [row for row in rows if row[0] == subgraph and row[1] == 0]
        require(len(unkeyed) == 1, 'Expected one unkeyed row set for %08x' % subgraph)
        _, _, cdde, cddo, instances = unkeyed[0]
        require(sum(1 for row in rows if row[2] == cdde) == 1, 'Parameter list is shared')
        require(sum(1 for row in rows if row[4] == instances) == 1, 'Instance list is shared')
        found[subgraph] = (cdde, cddo, instances)
    offsets = {cddo for _, cddo, _ in found.values()}
    require(len(offsets) == 1, 'The two stages do not share one offset list')
    cddo = offsets.pop()
    users = sorted(row[0] for row in rows if row[3] == cddo)
    require(users == sorted(STAGES), 'The offset list has other users')
    cddo_at = acdb.chunk('CDDO', cddo, 4)
    counts = {acdb.uints(cddo_at)[0]}
    changes = {}

    def set_u32(at, old, new):
        require(acdb.uints(at)[0] == old, 'Unexpected value at 0x%x' % at)
        for index, (was, now) in enumerate(zip(struct.pack('<I', old), struct.pack('<I', new))):
            if was != now:
                changes[at + index] = (was, now)

    for subgraph, (stage, kept) in STAGES.items():
        cdde, _, instances = found[subgraph]
        cdde_at = acdb.chunk('CDDE', cdde, 4)
        count = acdb.uints(cdde_at)[0]
        counts.add(count)
        require(count in (KEPT_ENTRIES, FULL_ENTRIES), 'Unexpected parameter count')
        entries = [acdb.uints(cdde_at + 4 + 8 * index, 2) for index in range(count)]
        require(all(instance in kept for instance, _ in entries[:KEPT_ENTRIES]), 'Unexpected kept entries')
        pool_at = acdb.chunk('POOL', instances, 4)
        size = acdb.uints(pool_at)[0]
        listed = acdb.uints(pool_at + 4, size // 4)
        require(listed[:5] == (1, 0) + kept, 'Unexpected instance list')
        if count == FULL_ENTRIES:
            require(entries[KEPT_ENTRIES:] == [(stage, parameter) for parameter in VOLUME_PARAMETERS],
                    'The last entries are not the volume stage')
            require(size == 24 and listed == (1, 0) + kept + (stage,), 'Unexpected instance list')
            set_u32(cdde_at, FULL_ENTRIES, KEPT_ENTRIES)
            set_u32(pool_at, 24, 20)
        else:
            require(size == 20, 'Unexpected instance list size')
    require(len(counts) == 1, 'The lists disagree: file is half edited')
    if counts == {FULL_ENTRIES}:
        set_u32(cddo_at, FULL_ENTRIES, KEPT_ENTRIES)
    return sorted((offset, was, now) for offset, (was, now) in changes.items())


def apply(data):
    """The file without the volume stage's unkeyed rows. A file that never had them is refused."""
    changes = edits(data)
    require(len(changes) == 5, 'Nothing to take out')
    out = bytearray(data)
    for offset, was, now in changes:
        require(out[offset] == was, 'Unexpected byte')
        out[offset] = now
    out = bytes(out)
    require(edits(out) == [], 'The edited file does not parse as expected')
    before, after = Acdb(data).calibrations(), Acdb(out).calibrations()
    gone = [row for row in before if not row.keys and (row.subgraph, row.instance) in
            {(subgraph, stage) for subgraph, (stage, _) in STAGES.items()}]
    require(len(gone) == 12, 'Expected twelve unkeyed volume-stage rows')
    require([row for row in before if row not in gone] == after, 'More than the twelve rows changed')
    return out


def opened(folder, raw):
    """The open-level form of a profile's variant: its bytes with the five changes its manifest lists."""
    import json
    part = json.loads((Path(folder) / 'factory-dsp-variants.json').read_text())['ull_open']
    require(len(part['edits']) == 5, 'Unexpected open-level edit list')
    out = bytearray(raw)
    for change in part['edits']:
        require(out[change['offset']] == change['from'], 'Unexpected byte in the variant')
        out[change['offset']] = change['to']
    return bytes(out)


if __name__ == '__main__':
    for name in sys.argv[1:]:
        source = Path(name).read_bytes()
        print(hashlib.sha256(source).hexdigest(), hashlib.sha256(apply(source)).hexdigest(),
              ' '.join('%x:%02x>%02x' % change for change in edits(source)), name)
