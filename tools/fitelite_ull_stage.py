"""Pocket FIT Elite: add an MSIIR filter stage to both ULL speaker subgraphs; offline only.

The factory ULL graphs have no filter stage, so the Speaker EQ has nothing to write on the
game path. This inserts one, in the S mini 0123 order (MFC -> MSIIR -> MBDRC):
  ULL1 b000004c: MFC 0x4011 -> MSIIR 0x4a1a -> MBDRC 0x49fb
  ULL2 b000004d: MFC 0x401a -> MSIIR 0x4a1b -> MBDRC 0x49fc
The new module joins the subgraph's existing container. No calibration row is added: the
stage starts with its SPF defaults (on, 0 dB pregain, no stages), read live on the device on
2026-12-09; 818 of the 2575 stock module instances have no calibration row either.
Edits: the two SGIT entries, the two subgraph-definition blobs (cloned to the end of POOL and
their GKVL rows repointed), the SGIT and POOL chunk sizes and the file size field. Every other
chunk, calibration row, graph and subgraph definition is checked identical.
"""
import struct

from patch_mbdrc_expander import Acdb, require

MFC, MSIIR, MBDRC = 0x07001015, 0x07001014, 0x07001017
TARGETS = {0xb000004c: (0x4011, 0x4a1a, 0x49fb), 0xb000004d: (0x401a, 0x4a1b, 0x49fc)}
CONTAINER = {0xb000004c: 0xe0000107, 0xb000004d: 0xe00001c9}
PID_MODULES, PID_PROPS, PID_LINKS, PID_PORTS = 0x08001002, 0x08001003, 0x08001004, 0x08001015

def u32s(b): return list(struct.unpack('<%dI' % (len(b) // 4), b))
def pack(w): return struct.pack('<%dI' % len(w), *w)

def sgit_entries(a, raw):
    s, l = a.chunks['SGIT']; w = u32s(raw[s:s + l]); n = w[0]; pos = 1; out = []
    for _ in range(n):
        start = pos; sg, nb = w[pos], w[pos + 1]; pos += 2
        for _ in range(nb): pos += 1 + w[pos] // 4
        out.append((sg, start, pos))
    require(pos == len(w), 'SGIT did not parse exactly')
    return w, out

def graph_rows(a):
    pp = a.chunk('GKVT'); nt = a.uints(pp)[0]; pp += 4; out = []
    for _ in range(nt):
        nk, ne = a.uints(pp, 2); pp += 8
        for _ in range(ne):
            keys = a.uints(pp, nk); lut = a.uints(pp + 4 * nk)[0]; pp += 4 * nk + 4
            q = a.chunk('GKVL', lut, 8); _, nr = a.uints(q, 2); q += 8
            for _ in range(nr):
                vals = a.uints(q, nk); sgp, props = a.uints(q + 4 * nk, 2)
                out.append((tuple(zip(keys, vals)), sgp, props, q + 4 * nk + 4)); q += 4 * nk + 8
    return out

def props_entries(a, off):
    _, body = a.pool(off); n = struct.unpack_from('<I', body)[0]; pos = 4; ents = []
    for _ in range(n):
        sg, sz = struct.unpack_from('<II', body, pos); ents.append((sg, body[pos + 8:pos + 8 + sz])); pos += 8 + sz
    require(pos == len(body), 'Subgraph definition blob did not parse exactly')
    return ents

def edit_definition(sg, d):
    """Return the new definition of one ULL subgraph; every field outside the three blocks is kept."""
    mfc, new, mbdrc = TARGETS[sg]
    w = u32s(d)
    require(w[0] == 0x24 and w[1] == sg, 'Unexpected subgraph header')
    rest_at = 1 + w[0] // 4                     # word index of the "rest" size
    require(w[rest_at] == len(d) - 4 * (rest_at + 1), 'Unexpected definition size field')
    def find(pid):
        hits = [i for i in range(rest_at + 1, len(w) - 1) if w[i] == pid and w[i + 1] in (0x20, 0x34, 0x14)]
        require(len(hits) == 1, 'Block %x not found exactly once' % pid); return hits[0]
    m, p, k = find(PID_MODULES), find(PID_PROPS), find(PID_LINKS)
    require(w[m:m + 10] == [PID_MODULES, 0x20, 1, sg, CONTAINER[sg], 2, MFC, mfc, MBDRC, mbdrc], 'Module list differs')
    require(w[p:p + 15] == [PID_PROPS, 0x34, 2, mfc, 1, PID_PORTS, 8, 1, 1, mbdrc, 1, PID_PORTS, 8, 1, 1], 'Properties differ')
    require(w[k:k + 7] == [PID_LINKS, 0x14, 1, mfc, 1, mbdrc, 2], 'Links differ')
    require(m < p < k and w[m + 10] == 1 and w[p + 15] == 0 and w[p + 16] == 1 and w[k + 7] == 0 and k + 8 == len(w),
            'Unexpected block layout')
    modules = [PID_MODULES, 0x28, 1, sg, CONTAINER[sg], 3, MFC, mfc, MSIIR, new, MBDRC, mbdrc]
    props = [PID_PROPS, 0x4c, 3, mfc, 1, PID_PORTS, 8, 1, 1, new, 1, PID_PORTS, 8, 1, 1, mbdrc, 1, PID_PORTS, 8, 1, 1]
    links = [PID_LINKS, 0x24, 2, mfc, 1, new, 2, new, 1, mbdrc, 2]
    out = w[:m] + modules + w[m + 10:p] + props + w[p + 15:k] + links + w[k + 7:]
    out[rest_at] = len(out) * 4 - 4 * (rest_at + 1)
    return pack(out)

def insert(source):
    a = Acdb(source)
    calibs, graphs = a.calibrations(), a.graphs()
    sgit, ents = sgit_entries(a, source)
    for sg, (mfc, new, mbdrc) in TARGETS.items():
        require(source.count(struct.pack('<I', new)) == 0, 'New instance id already present')
    # SGIT: grow both entries in place.
    new_sgit = sgit[:1]
    for sg, start, end in ents:
        e = sgit[start:end]
        if sg in TARGETS:
            mfc, new, mbdrc = TARGETS[sg]
            require(e == [sg, 1, 0x18, 2, 2, MFC, mfc, MBDRC, mbdrc], 'SGIT entry differs')
            e = [sg, 1, 0x20, 2, 3, MFC, mfc, MSIIR, new, MBDRC, mbdrc]
        new_sgit += e
    # Definition blobs: clone each owning blob with the edited entry.
    rows = graph_rows(a)
    owners = {}
    for keys, sgp, props, field in rows:
        names = [sg for sg, _ in props_entries(a, props)]
        hit = [sg for sg in names if sg in TARGETS]
        if hit: owners.setdefault(props, []).append(field)
    require(len(owners) == 2, 'Expected exactly two definition blobs with a ULL subgraph')
    pool_start, pool_size = a.chunks['POOL']
    appended = bytearray(); repoint = {}
    for props in sorted(owners):
        ents2 = props_entries(a, props)
        body = struct.pack('<I', len(ents2))
        for sg, d in ents2:
            if sg in TARGETS: d = edit_definition(sg, d)
            body += struct.pack('<II', sg, len(d)) + d
        repoint[props] = pool_size + len(appended)
        appended += struct.pack('<I', len(body)) + body
    out = bytearray(source)
    for props, fields in owners.items():
        for f in fields: struct.pack_into('<I', out, f, repoint[props])
    # Rebuild: SGIT replaced, POOL extended. Chunk order kept.
    sgit_start, sgit_size = a.chunks['SGIT']
    sgit_bytes = pack(new_sgit)
    pieces = []
    order = sorted(a.chunks.items(), key=lambda kv: kv[1][0])
    cursor = 0
    for tag, (start, size) in order:
        if tag == 'SGIT':
            pieces += [bytes(out[cursor:start - 4]), struct.pack('<I', len(sgit_bytes)), sgit_bytes]; cursor = start + size
        elif tag == 'POOL':
            pieces += [bytes(out[cursor:start - 4]), struct.pack('<I', size + len(appended)), bytes(out[start:start + size]), bytes(appended)]; cursor = start + size
    pieces.append(bytes(out[cursor:]))
    result = bytearray(b''.join(pieces))
    struct.pack_into('<I', result, 8, len(result) - 12)
    result = bytes(result)
    # Checks.
    b = Acdb(result)
    require(list(b.chunks) == list(a.chunks), 'Chunk order changed')
    for tag in a.chunks:
        if tag not in ('SGIT', 'POOL', 'GKVL'):
            require(a.chunk_bytes(tag) == b.chunk_bytes(tag), 'Unrelated chunk changed: ' + tag)
    require(b.chunk_bytes('POOL')[:pool_size] == a.chunk_bytes('POOL'), 'Original POOL bytes changed')
    gb, ga = bytearray(b.chunk_bytes('GKVL')), bytearray(a.chunk_bytes('GKVL'))
    gstart = a.chunks['GKVL'][0]
    for props, fields in owners.items():
        for f in fields: struct.pack_into('<I', ga, f - gstart, repoint[props])
    require(gb == ga, 'GKVL changed beyond the repointed definition fields')
    nc = b.calibrations()
    require([(c.identity(), c.payload) for c in nc] == [(c.identity(), c.payload) for c in calibs], 'Calibration changed')
    require(b.graphs() == graphs, 'Graphs changed')
    rows_b = graph_rows(b)
    for (k1, s1, p1, _), (k2, s2, p2, _) in zip(rows, rows_b):
        require(k1 == k2 and s1 == s2, 'Graph row changed')
        e1, e2 = props_entries(a, p1), props_entries(b, p2)
        require([s for s, _ in e1] == [s for s, _ in e2], 'Definition order changed')
        for (sg, d1), (_, d2) in zip(e1, e2):
            require(d2 == (edit_definition(sg, d1) if sg in TARGETS else d1), 'Definition changed: %x' % sg)
    return result
