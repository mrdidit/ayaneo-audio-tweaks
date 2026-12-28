#!/usr/bin/env python3
"""Build the visualiser's two libraries for the app.

libprojectM-4.so is projectM, the open MilkDrop engine (LGPL 2.1), built unchanged from its
own source at the pinned commit and kept as its own file. libayavis.so is the app's thin
layer over it, from tools/native/visualiser.c. Both go to app/src/main/jniLibs/arm64-v8a,
next to a record of what they were made from, so the app builds on a machine without an
NDK. Never deploys or runs device code.

    python3 tools/build_visualiser.py

Wanted in .build/visualiser: android-ndk-r30 (or DMG_VISUALISER_NDK) and a checkout of
https://github.com/projectM-visualizer/projectm with its submodules at PROJECTM_COMMIT.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / '.build/visualiser'
SOURCE = ROOT / 'tools/native/visualiser.c'
LIBS = ROOT / 'app/src/main/jniLibs/arm64-v8a'
ENGINE, LAYER = LIBS / 'libprojectM-4.so', LIBS / 'libayavis.so'
RECORD = LIBS / 'libayavis.source.sha256'
PROJECTM_TAG, PROJECTM_COMMIT = 'v4.1.8', '4967dc003e5206d7df3ff447287f7609c47d2343'
API = 26


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record():
    return ''.join(line + '\n' for line in (
        digest(SOURCE) + '  tools/native/visualiser.c',
        PROJECTM_COMMIT + '  projectm ' + PROJECTM_TAG,
        digest(ENGINE) + '  libprojectM-4.so',
        digest(LAYER) + '  libayavis.so'))


def main():
    ndk = Path(os.environ.get('DMG_VISUALISER_NDK') or WORK / 'android-ndk-r30')
    source = WORK / 'projectm'
    bins = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin'
    if not (bins / 'clang').is_file() or not source.is_dir():
        if not (ENGINE.is_file() and LAYER.is_file() and RECORD.is_file() and RECORD.read_text() == record()):
            raise SystemExit('The visualiser libraries do not belong to their sources, and the NDK or the '
                             'projectM source is missing in .build/visualiser to build them again.')
        print('No NDK or projectM source here; using the libraries in the tree.')
        return
    head = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'], check=True,
                          capture_output=True, text=True).stdout.strip()
    if head != PROJECTM_COMMIT:
        raise SystemExit('The projectM source is at ' + head + ', not at ' + PROJECTM_TAG)
    build, install = WORK / 'pm-build', WORK / 'pm-install'
    for folder in (build, install):
        shutil.rmtree(folder, ignore_errors=True)
    subprocess.run(['cmake', '-S', str(source), '-B', str(build), '-G', 'Ninja',
                    '-DCMAKE_TOOLCHAIN_FILE=' + str(ndk / 'build/cmake/android.toolchain.cmake'),
                    '-DANDROID_ABI=arm64-v8a', '-DANDROID_PLATFORM=android-' + str(API),
                    '-DANDROID_STL=c++_static', '-DCMAKE_BUILD_TYPE=Release', '-DBUILD_SHARED_LIBS=ON',
                    '-DENABLE_PLAYLIST=OFF', '-DENABLE_SYSTEM_PROJECTM_EVAL=OFF', '-DENABLE_SDL_UI=OFF',
                    '-DBUILD_TESTING=OFF', '-DCMAKE_INSTALL_PREFIX=' + str(install)],
                   check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['ninja', '-C', str(build), 'install'], check=True, stdout=subprocess.DEVNULL)
    LIBS.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(bins / 'llvm-strip'), '-o', str(ENGINE), str(install / 'lib/libprojectM-4.so')], check=True)
    subprocess.run([str(bins / 'clang'), '--target=aarch64-linux-android' + str(API), '-shared', '-fPIC', '-O2',
                    '-Wall', '-Wextra', '-Werror', '-fvisibility=hidden', '-ffile-prefix-map=' + str(ROOT) + '=.',
                    '-I', str(install / 'include'), '-Wl,-soname,libayavis.so', '-Wl,--build-id=sha1',
                    '-Wl,-z,max-page-size=16384', '-Wl,--no-undefined', '-s', str(SOURCE),
                    '-L', str(LIBS), '-lprojectM-4', '-o', str(LAYER)], check=True, cwd=ROOT)
    RECORD.write_text(record(), newline='\n')
    for library in (ENGINE, LAYER):
        print(library.name, library.stat().st_size, 'bytes', digest(library))


if __name__ == '__main__':
    main()
