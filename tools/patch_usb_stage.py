#!/usr/bin/env python3
"""A filter stage for USB headphones: adds one MSIIR module to the USB device subgraph of a
Pocket DMG 0708 calibration file.

Works on files only. Never communicates with a device.

The stock graphs have no filter stage on any USB path but the direct stream. This adds one
(MSIIR 0x07001014, instance 0x4935) to the USB device subgraph b0000097, which every USB
playback path runs through (low latency, ULL, deep buffer, direct), between the data logging
module 0x4360 and the last mixer 0x449f. The stage has no calibration entry: it loads neutral
(module on, no stages, unity pregain) and the app's helper sets it while sound plays.

What changes in the file: every graph property record that holds the subgraph is written again
at the end of POOL with the module added (module list, module properties, connections), the
GKVL rows that pointed at the old records point at the new ones, SGIT gains the module, and the
sizes follow. The old records stay where they were. Nothing else moves but by the 8 bytes SGIT
grows. Heard on a Pocket DMG 0708 on 2026-12-25 (diagnostics/headphone-eq-20261225): the stage
works when the USB end runs at 16 or 24 bit and is passed over at 32 bit, so it goes together
with the resource manager variant that asks for 24 bit on the USB outputs.

On the device the file of a mask is made from the file of mask - 64 by `recipe()`: two inserts
(8 bytes in SGIT, the new records at the end of POOL) and 28 four-byte values, then checked by
hash, so a wrong byte is never mounted.
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from patch_mbdrc_expander import Acdb, require  # noqa: E402
from patch_mbdrc_expander_groups import module_inventory  # noqa: E402

USB_STAGE = 64                           # the calibration mask bit
SUBGRAPH, MSIIR, INSTANCE = 0xb0000097, 0x07001014, 0x4935
BEFORE, AFTER = 0x4360, 0x449f           # the stage goes between these two
MODULE_LIST, MODULE_PROPERTIES, CONNECTIONS = 0x08001002, 0x08001003, 0x08001004
REPOINTED_ROWS = 23


def rows(acdb):
    """Every GKVL row: (file offset of its property pointer, property POOL offset)."""
    data = acdb.chunk_bytes('GKVL')
    base = acdb.chunks['GKVL'][0]
    at, out = 0, []
    while at < len(data):
        keys, count = struct.unpack_from('<II', data, at)
        at += 8
        for _ in range(count):
            out.append((base + at + 4 * (keys + 1), struct.unpack_from('<I', data, at + 4 * (keys + 1))[0]))
            at += 4 * (keys + 2)
    return out


def parse(properties):
    """A graph property record -> [(subgraph, driver bytes, [(instance, parameter, body)])]."""
    p, out = 4, []
    for _ in range(struct.unpack_from('<I', properties)[0]):
        subgraph, size = struct.unpack_from('<II', properties, p)
        p += 8
        end = p + size
        driver_size, = struct.unpack_from('<I', properties, p)
        driver = properties[p + 4:p + 4 + driver_size]
        p += 4 + driver_size
        spf_size, = struct.unpack_from('<I', properties, p)
        p += 4
        spf_end = p + spf_size
        records = []
        while p < spf_end:
            instance, parameter, body_size = struct.unpack_from('<III', properties, p)
            p += 12
            records.append((instance, parameter, properties[p:p + body_size]))
            p += (body_size + 7) // 8 * 8
        require(p == spf_end == end, 'Unexpected graph property record layout')
        out.append((subgraph, driver, records))
    require(p == len(properties), 'Unexpected graph property record size')
    return out


def build(parsed):
    out = struct.pack('<I', len(parsed))
    for subgraph, driver, records in parsed:
        spf = b''
        for instance, parameter, body in records:
            spf += struct.pack('<III', instance, parameter, len(body)) + body + b'\0' * (-len(body) % 8)
        inner = struct.pack('<I', len(driver)) + driver + struct.pack('<I', len(spf)) + spf
        out += struct.pack('<II', subgraph, len(inner)) + inner
    return out


def add_stage(records):
    """The USB device subgraph's records with the stage added."""
    out, seen = [], set()
    for instance, parameter, body in records:
        words = list(struct.unpack('<%dI' % (len(body) // 4), body))
        if parameter == MODULE_LIST:
            require(words[0] == 1 and words[1] == SUBGRAPH and INSTANCE not in words[5::2],
                    'Unexpected USB module list')
            words[3] += 1
            words += [MSIIR, INSTANCE]
            seen.add(parameter)
        elif parameter == MODULE_PROPERTIES:
            # One property: 0x08001015, port counts, one input and one output.
            words[0] += 1
            words += [INSTANCE, 1, 0x08001015, 8, 1, 1]
            seen.add(parameter)
        elif parameter == CONNECTIONS:
            links = [words[1 + 4 * i:5 + 4 * i] for i in range(words[0])]
            hit = [link for link in links if link[0] == BEFORE and link[2] == AFTER]
            require(len(hit) == 1 and hit[0][1] == 1, 'Unexpected USB connections')
            port = hit[0][3]
            hit[0][2], hit[0][3] = INSTANCE, 2
            links.append([INSTANCE, 1, AFTER, port])
            words = [len(links)] + [word for link in links for word in link]
            seen.add(parameter)
        out.append((instance, parameter, struct.pack('<%dI' % len(words), *words)))
    require(seen == {MODULE_LIST, MODULE_PROPERTIES, CONNECTIONS}, 'USB subgraph records are incomplete')
    return out


def _sgit_entry(acdb):
    """(offset in SGIT of the subgraph's entry, its size field, its module count)."""
    chunk = acdb.chunk_bytes('SGIT')
    position, found = 4, []
    for _ in range(struct.unpack_from('<I', chunk)[0]):
        subgraph, domains, size = struct.unpack_from('<III', chunk, position)
        if subgraph == SUBGRAPH:
            require(domains == 1, 'Unexpected USB subgraph domains')
            found.append((position, size, struct.unpack_from('<I', chunk, position + 16)[0]))
        position += 12 + size
    require(len(found) == 1, 'Unexpected USB subgraph inventory')
    return found[0]


def plan(source):
    """What `apply` does to this file, in the terms the device needs: see `recipe`."""
    acdb = Acdb(source)
    inventory = module_inventory(acdb)
    require(INSTANCE not in {instance for _, _, _, instance in inventory}, 'The stage is already there')
    require(list(acdb.chunks).index('GKVL') < list(acdb.chunks).index('SGIT') < list(acdb.chunks).index('POOL'),
            'Unexpected chunk order')
    pool_start, pool_size = acdb.chunks['POOL']
    sgit_start, sgit_size = acdb.chunks['SGIT']
    records = {}
    for pointer, offset in rows(acdb):
        records.setdefault(offset, []).append(pointer)
    added, pointers = b'', []
    for offset, owners in sorted(records.items()):
        body = acdb.pool(offset)[1]
        parsed = parse(body)
        require(build(parsed) == body, 'A graph property record does not rebuild byte for byte')
        if not any(subgraph == SUBGRAPH for subgraph, _, _ in parsed):
            continue
        edited = build([(subgraph, driver, add_stage(found) if subgraph == SUBGRAPH else found)
                        for subgraph, driver, found in parsed])
        pointers += [(pointer, len(added)) for pointer in owners]
        added += struct.pack('<I', len(edited)) + edited + b'\0' * (-len(edited) % 4)
    require(len(pointers) == REPOINTED_ROWS, 'Unexpected number of USB graph rows')
    position, size, count = _sgit_entry(acdb)
    return {
        'pool_start': pool_start, 'pool_size': pool_size, 'added': added, 'pointers': sorted(pointers),
        'sgit_insert': sgit_start + position + 12 + size,
        # Constant four-byte values: (file offset before the inserts, value).
        'sgit_values': [(sgit_start - 4, sgit_size + 8), (sgit_start + position + 8, size + 8),
                        (sgit_start + position + 16, count + 1)],
    }


def apply(source):
    """The calibration file with the USB stage added, proven to differ only as intended."""
    steps = plan(source)
    data = bytearray(source)
    pool_start, pool_size, added = steps['pool_start'], steps['pool_size'], steps['added']
    for pointer, delta in steps['pointers']:
        struct.pack_into('<I', data, pointer, pool_size + delta)
    for offset, value in steps['sgit_values']:
        struct.pack_into('<I', data, offset, value)
    struct.pack_into('<I', data, pool_start - 4, pool_size + len(added))
    struct.pack_into('<I', data, 8, len(source) - 12 + len(added) + 8)
    insert_sgit, insert_pool = steps['sgit_insert'], pool_start + pool_size
    out = (bytes(data[:insert_sgit]) + struct.pack('<II', MSIIR, INSTANCE) + bytes(data[insert_sgit:insert_pool])
           + added + bytes(data[insert_pool:]))
    before, after = Acdb(source), Acdb(out)
    inventory = module_inventory(before)
    domain, = {d for subgraph, d, _, _ in inventory if subgraph == SUBGRAPH}
    require(sorted(module_inventory(after)) == sorted(inventory + [(SUBGRAPH, domain, MSIIR, INSTANCE)]),
            'Module inventory differs by more than the stage')
    require(after.graphs() == before.graphs(), 'Graph keys changed')
    old, new = before.calibrations(), after.calibrations()
    require(len(old) == len(new) and all(a.identity() == b.identity() and a.payload == b.payload
                                         for a, b in zip(old, new)), 'Calibration data changed')
    require(not [row for row in new if row.instance == INSTANCE], 'The stage must have no calibration entry')
    for tag in before.chunks:
        if tag not in ('SGIT', 'POOL', 'GKVL'):
            require(after.chunk_bytes(tag) == before.chunk_bytes(tag), 'Unrelated chunk changed: ' + tag)
    require(after.chunk_bytes('POOL') == before.chunk_bytes('POOL') + added, 'Original POOL bytes changed')
    old_rows, new_rows = rows(before), rows(after)
    require(len(old_rows) == len(new_rows), 'Graph row count changed')
    moved = 0
    for (_, was), (_, now) in zip(old_rows, new_rows):
        was_parsed, now_parsed = parse(before.pool(was)[1]), parse(after.pool(now)[1])
        holds = any(subgraph == SUBGRAPH for subgraph, _, _ in was_parsed)
        require((was != now) == holds and len(was_parsed) == len(now_parsed), 'Unexpected graph row change')
        moved += was != now
        for (sg_a, driver_a, found_a), (sg_b, driver_b, found_b) in zip(was_parsed, now_parsed):
            require(sg_a == sg_b and driver_a == driver_b and
                    found_b == (add_stage(found_a) if sg_a == SUBGRAPH else found_a),
                    'A graph record differs by more than the stage')
    require(moved == REPOINTED_ROWS, 'Unexpected number of repointed graph rows')
    return out


def recipe(source):
    """The same change in the device's terms, with offsets of the SOURCE file:
    insert 8 bytes at `sgit_insert`, insert `added` at the end of POOL, then set four-byte values.
    `pointers` are (offset, delta): the value is the source's POOL size + delta. The POOL size
    is read from the source at `pool_size_offset`. `values` are constants. After the inserts
    every offset behind `sgit_insert` is 8 further."""
    steps = plan(source)
    require(all(pointer < steps['sgit_insert'] for pointer, _ in steps['pointers']) and
            all(offset < steps['sgit_insert'] for offset, _ in steps['sgit_values']),
            'A value lies behind the first insert')
    return {'sgit_insert': steps['sgit_insert'], 'sgit_bytes': struct.pack('<II', MSIIR, INSTANCE),
            'pool_start': steps['pool_start'], 'pool_size_offset': steps['pool_start'] - 4,
            'added': steps['added'], 'pointers': steps['pointers'], 'values': steps['sgit_values']}


def compose(source, steps):
    """What the device does with `recipe`: a plain re-enactment, to prove both ways agree."""
    pool_size, = struct.unpack_from('<I', source, steps['pool_size_offset'])
    cut, end = steps['sgit_insert'], steps['pool_start'] + pool_size
    out = bytearray(source[:cut] + steps['sgit_bytes'] + source[cut:end] + steps['added'] + source[end:])
    for pointer, delta in steps['pointers']:
        struct.pack_into('<I', out, pointer, pool_size + delta)
    for offset, value in steps['values']:
        struct.pack_into('<I', out, offset, value)
    struct.pack_into('<I', out, steps['pool_size_offset'] + 8, pool_size + len(steps['added']))
    struct.pack_into('<I', out, 8, len(source) - 12 + len(steps['added']) + 8)
    return bytes(out)


if __name__ == '__main__':
    data = Path(sys.argv[1]).read_bytes()
    result = apply(data)
    require(compose(data, recipe(data)) == result, 'The device recipe gives another file')
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_bytes(result)
    print(len(data), '->', len(result), hashlib.sha256(result).hexdigest())
