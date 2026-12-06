#!/usr/bin/env python3
"""Build the library that plays the sample music on the ultra-low-latency path.

The library is app/src/main/jniLibs/arm64-v8a/libayatune.so, made from
tools/native/tune_player.c with the Android NDK. It is kept in the tree, next to a
record of the source it was made from, so that the app can be built on a machine
without an NDK: there this script only checks that the library still belongs to
the source. Never deploys or runs device code.

    python3 tools/build_tune_native.py                      # the app's library
    python3 tools/build_tune_native.py --abi x86_64 --output /tmp/x/libayatune.so

The NDK is looked for in DMG_ANDROID_NDK, ANDROID_NDK_HOME, ANDROID_NDK_ROOT, then
in the ndk folder of .build/sdk, of ANDROID_SDK_ROOT and of ~/Android/Sdk.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'tools/native/tune_player.c'
LIBRARY = ROOT / 'app/src/main/jniLibs/arm64-v8a/libayatune.so'
RECORD = LIBRARY.with_name('libayatune.source.sha256')
# The app's lowest Android version. Newer calls are checked for when the library runs.
API = 26
TARGETS = {'arm64-v8a': 'aarch64-linux-android', 'x86_64': 'x86_64-linux-android'}


def host_tag():
    if sys.platform.startswith('win'):
        return 'windows-x86_64'
    if sys.platform == 'darwin':
        return 'darwin-x86_64'
    return 'linux-x86_64'


def ndk_clang():
    """The newest NDK's clang, or None when there is no NDK on this machine."""
    exe = '.exe' if sys.platform.startswith('win') else ''
    roots = [Path(os.environ[name]) for name in ('DMG_ANDROID_NDK', 'ANDROID_NDK_HOME', 'ANDROID_NDK_ROOT')
             if os.environ.get(name)]
    homes = [ROOT / '.build/sdk']
    if os.environ.get('ANDROID_SDK_ROOT'):
        homes.append(Path(os.environ['ANDROID_SDK_ROOT']))
    homes.append(Path.home() / 'Android/Sdk')
    for home in homes:
        roots.extend(sorted((home / 'ndk').glob('*'), key=version, reverse=True))
    for root in roots:
        clang = root / 'toolchains/llvm/prebuilt' / host_tag() / 'bin' / ('clang' + exe)
        if clang.is_file():
            return clang
    return None


def version(path):
    return [int(part) if part.isdigit() else 0 for part in path.name.split('.')]


def source_digest():
    return hashlib.sha256(SOURCE.read_bytes()).hexdigest()


def build(clang, abi, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(clang), '--target=' + TARGETS[abi] + str(API), '-shared', '-fPIC', '-O2',
                    '-Wall', '-Wextra', '-Werror', '-fvisibility=hidden', '-ffile-prefix-map=' + str(ROOT) + '=.',
                    # Calls newer than API become weak; the source asks before using them.
                    '-D__ANDROID_UNAVAILABLE_SYMBOLS_ARE_WEAK__',
                    '-Wl,-soname,libayatune.so', '-Wl,--build-id=sha1', '-Wl,-z,max-page-size=16384',
                    '-Wl,--no-undefined', str(SOURCE), '-laaudio', '-o', str(output)], check=True, cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--abi', choices=sorted(TARGETS), default='arm64-v8a')
    parser.add_argument('--output', type=Path, help='write the library here and leave the app\'s own alone')
    arguments = parser.parse_args()
    clang = ndk_clang()
    if arguments.output:
        if clang is None:
            raise SystemExit('No Android NDK found. Set DMG_ANDROID_NDK to its folder.')
        build(clang, arguments.abi, arguments.output.resolve())
        print(arguments.output)
        return
    if arguments.abi != 'arm64-v8a':
        raise SystemExit('The app carries the arm64-v8a library only; give --output for another one.')
    if clang is None:
        recorded = RECORD.read_text().split()[0] if RECORD.is_file() else ''
        if not LIBRARY.is_file() or recorded != source_digest():
            raise SystemExit('tools/native/tune_player.c has changed since ' + LIBRARY.name
                             + ' was built, and there is no Android NDK here to build it again. '
                             'Set DMG_ANDROID_NDK to an NDK folder.')
        print('No Android NDK here; using the library in the tree:', LIBRARY)
        return
    build(clang, 'arm64-v8a', LIBRARY)
    RECORD.write_text(source_digest() + '  tools/native/tune_player.c\n', newline='\n')
    print(LIBRARY, LIBRARY.stat().st_size, 'bytes', hashlib.sha256(LIBRARY.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
