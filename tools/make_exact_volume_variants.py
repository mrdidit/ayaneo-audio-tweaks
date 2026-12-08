#!/usr/bin/env python3
"""Writes the exact-volume variants of the stock PAL resource manager file.

PAL (ResourceManager::process_config_volume) reads one global flag,
<use_volume_set_param>, and a list of stream types. Only for a listed stream
type, and only when the flag is 1, does PAL send the exact volume as a gain
(PAL_PARAM_ID_VOLUME_USING_SET_PARAM) instead of picking one of the 16
calibration volume levels (key 0xA4000000). Each variant changes only that
block; every other byte equals the stock file.

  music: PCM_OFFLOAD (direct PCM, 0xA100000F) and COMPRESSED (0xA100000A)
  ull:   ULTRA_LOW_LATENCY (ULL and MMAP, 0xA1000011)
  both:  all three
Deep buffer, low latency and every other stream type are never listed.
"""
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
STOCK = ROOT / 'diagnostics/config/audio/sku_kalama/resourcemanager_kalama_qrd.xml'
STOCK_SHA256 = 'b5e115d0eedf689cfe27b2e10b2315cb5e68e3fa3c61a33221e92eaf2a625c10'
OUT = ROOT / 'app/src/main/assets/payload/config'
NAME = 'resourcemanager_kalama_qrd.{}.xml'

STOCK_BLOCK = (
    '    <config_volume>\n'
    '        <use_volume_set_param>0</use_volume_set_param>\n'
    '        <supported_streams>\n'
    '            <supported_stream>PAL_STREAM_ULTRA_LOW_LATENCY</supported_stream>\n'
    '            <supported_stream>PAL_STREAM_COMPRESSED</supported_stream>\n'
    '        </supported_streams>\n'
    '    </config_volume>\n')

VARIANTS = {
    'music': ('PAL_STREAM_PCM_OFFLOAD', 'PAL_STREAM_COMPRESSED'),
    'ull': ('PAL_STREAM_ULTRA_LOW_LATENCY',),
    'both': ('PAL_STREAM_ULTRA_LOW_LATENCY', 'PAL_STREAM_COMPRESSED', 'PAL_STREAM_PCM_OFFLOAD'),
}


def block(streams):
    rows = ''.join('            <supported_stream>%s</supported_stream>\n' % s for s in streams)
    return ('    <config_volume>\n'
            '        <use_volume_set_param>1</use_volume_set_param>\n'
            '        <supported_streams>\n' + rows +
            '        </supported_streams>\n'
            '    </config_volume>\n')


def variants(stock_bytes):
    if hashlib.sha256(stock_bytes).hexdigest() != STOCK_SHA256:
        raise ValueError('stock resource manager file is not the known DMG 0708 file')
    text = stock_bytes.decode('ascii')
    if text.count(STOCK_BLOCK) != 1:
        raise ValueError('stock config_volume block not found exactly once')
    return {name: text.replace(STOCK_BLOCK, block(streams)).encode('ascii')
            for name, streams in VARIANTS.items()}


def main():
    built = variants(STOCK.read_bytes())
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in built.items():
        path = OUT / NAME.format(name)
        path.write_bytes(data)
        print(hashlib.sha256(data).hexdigest(), path.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
