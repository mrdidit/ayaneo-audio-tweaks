#!/usr/bin/env python3
"""Build the bounded DMG/EVO test EQ helper; never deploy or run device code."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def first_existing(label, override, candidates):
    """An explicit override must exist; otherwise take the first pinned candidate."""
    value = os.environ.get(override)
    if value:
        path = Path(value)
        if not path.is_file():
            raise SystemExit(f'{override} does not name a file: {path}')
        return path
    for path in candidates:
        if path.is_file():
            return path
    raise SystemExit(f'No {label} found. Tried: ' + ', '.join(str(path) for path in candidates)
                     + f'. Set {override} to use another one.')


def toolchain():
    """Pinned clang 21 and the Android build-tools lld on Linux; system LLVM on Windows."""
    if platform.system() == 'Windows':
        llvm = Path(r'C:\Program Files\LLVM\bin')
        compiler = first_existing('clang', 'DMG_EQ_CLANG', [llvm/'clang.exe'])
        linker = first_existing('lld', 'DMG_EQ_LLD', [llvm/'ld.lld.exe'])
        nm_tool = llvm/'llvm-nm.exe'
        return compiler, linker, nm_tool if nm_tool.exists() else None
    unpacked = ROOT/'.build/eq-native-tools/unpacked/usr'
    # usr/bin/clang-21 is the Debian package's symlink to lib/llvm-21/bin/clang;
    # a copy that dropped symlinks keeps only the real binary.
    compiler = first_existing('clang 21', 'DMG_EQ_CLANG',
                              [unpacked/'bin/clang-21', unpacked/'lib/llvm-21/bin/clang'])
    # tools/build_apk.py fetches the Linux build tools that carry lld-bin/lld.
    linker = first_existing('lld', 'DMG_EQ_LLD',
                            [ROOT/'.build/sdk/build-tools/android-15/lld-bin/lld',
                             unpacked/'bin/ld.lld-21', unpacked/'lib/llvm-21/bin/lld'])
    return compiler, linker, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'app/src/main/assets/payload/system-eq-native')
    args = parser.parse_args()
    compiler, linker, nm_tool = toolchain()
    libraries = ROOT/'diagnostics/system-eq-investigation/evo-live'
    obj = ROOT/'.build/eq-native-tools/system-eq.o'
    obj.parent.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    compile_cmd = [str(compiler), '--target=aarch64-linux-android33', '-O2', '-Wall', '-Wextra', '-Werror',
                   '-Wno-unused-function', '-fPIE', '-fno-stack-protector', '-ffreestanding', '-c',
                   str(ROOT/'tools/native/system_eq.c'), '-o', str(obj)]
    link_cmd = [str(linker), '-flavor', 'gnu', '-m', 'aarch64linux', '-pie', '--dynamic-linker', '/system/bin/linker64',
                '-e', '_start', '-z', 'max-page-size=65536', '-z', 'relro', '-z', 'now', str(obj),
                '-L'+str(libraries), '-lc', '-ldl', '-o', str(args.output)]
    subprocess.run(compile_cmd, check=True)
    subprocess.run(link_cmd, check=True)
    # Check for forbidden symbols using llvm-nm on Windows or readelf on Linux
    if nm_tool and nm_tool.exists():
        symbols = subprocess.check_output([str(nm_tool), str(args.output)], text=True)
    else:
        symbols = subprocess.check_output(['readelf', '-Ws', str(args.output)], text=True)
    forbidden = ('ptrace', 'pwrite', 'ioctl', 'agm_session_open', 'agm_session_close', 'agm_init')
    assert not any(symbol in symbols for symbol in forbidden)
    sources = sorted((ROOT/'tools/native').glob('eq_*.h')) + [ROOT/'tools/native/system_eq.c', Path(__file__)]
    proof = {'status': 'Native build only; no device execution.',
             'output': str(args.output.relative_to(ROOT)) if args.output.is_relative_to(ROOT) else str(args.output),
             'sha256': hashlib.sha256(args.output.read_bytes()).hexdigest(),
             'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
             'compile': compile_cmd, 'link': link_cmd}
    (ROOT/'.build/eq-native-tools/system-eq-build.json').write_text(json.dumps(proof, indent=2)+'\n')
    print(json.dumps({'output': str(args.output), 'sha256': proof['sha256'], 'device_execution': False}))


if __name__ == '__main__':
    main()
