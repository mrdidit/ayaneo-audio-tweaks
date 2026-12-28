#!/usr/bin/env python3
"""Build the dependency-free Android app using Google's SDK command-line tools."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / '.build'
# The released signer (0.6.5 and earlier); a build with any other key cannot update installed copies.
RELEASE_CERTIFICATE_SHA256 = '204c749d176db68237c71626d745adb321e0ede5e1a2b5626950eb3812cb5932'
REPOSITORY = 'https://dl.google.com/android/repository/'
# SHA-1 values are the ones published in Google's repository2-3.xml.
PLATFORM_ARCHIVE = ('platform-35_r02.zip', '0bb560a90a7a2cbd0dd8348224d518b638fe7949')
BUILD_TOOLS_ARCHIVES = {
    'linux': ('build-tools_r35.0.1_linux.zip', 'e009a9b188cfeb1d2b4c318ab5cb4f1ddc368861'),
    'windows': ('build-tools_r35.0.1_windows.zip', '1cbfa5564b62504a1111352edda35914cf723a20'),
    'macosx': ('build-tools_r35.0.1_macosx.zip', 'f4dda6855ddf1ea1a51ee3ab6587104bd0c1d727'),
}
BUILD_TOOLS_NAMES = ('35.0.0', '35.0.1', 'android-15')
# Native host tools this build executes. The JVM tools live in lib/*.jar.
HOST_TOOLS = ('aapt2', 'zipalign')


def host_os():
    if sys.platform.startswith('win'):
        return 'windows'
    if sys.platform == 'darwin':
        return 'macosx'
    return 'linux'


EXE = '.exe' if host_os() == 'windows' else ''


def jdk_tool(name):
    """java/keytool from PATH, or from DMG_JAVA_HOME when a specific JDK is wanted."""
    home = os.environ.get('DMG_JAVA_HOME')
    if not home:
        return name
    tool = Path(home) / 'bin' / (name + EXE)
    if not tool.exists():
        raise RuntimeError('DMG_JAVA_HOME has no ' + name + ': ' + str(tool))
    return tool


def _resolve_tool(path):
    p = Path(path)
    if p.exists():
        return p
    exe = Path(str(p) + '.exe')
    if exe.exists():
        return exe
    return p

def run(*args):
    resolved = []
    for index, a in enumerate(args):
        s = str(a)
        if index == 0 and s in ('java', 'keytool'):
            resolved.append(jdk_tool(s))
        elif isinstance(a, Path) or (isinstance(a, str) and not s.startswith('-') and ('/' in s or '\\' in s or 'aapt' in s or 'zipalign' in s or 'keytool' in s or 'java' in s or 'python' in s)):
            resolved.append(_resolve_tool(a))
        else:
            resolved.append(a)
    subprocess.run([str(a) for a in resolved], check=True, cwd=ROOT)


def _fetch(sdk, name, digest, destination):
    archive = sdk / name
    if not archive.exists():
        print('Downloading official Android SDK:', name, flush=True)
        urllib.request.urlretrieve(REPOSITORY + name, archive)
    if hashlib.sha1(archive.read_bytes()).hexdigest() != digest:
        raise RuntimeError('SDK archive checksum mismatch: ' + name)
    with zipfile.ZipFile(archive) as z:
        z.extractall(sdk / destination)


def _host_build_tools(sdk):
    """Build-tools folders that hold this host's own aapt2 and zipalign."""
    return [folder for folder in sorted((sdk / 'build-tools').glob('*'))
            if folder.name in BUILD_TOOLS_NAMES
            and all((folder / (tool + EXE)).is_file() for tool in HOST_TOOLS)]


def sdk_tools(sdk):
    jars = list((sdk / 'platforms').glob('*/android.jar'))
    if not any(p.parent.name == 'android-35' for p in jars):
        sdk.mkdir(parents=True, exist_ok=True)
        _fetch(sdk, *PLATFORM_ARCHIVE, 'platforms')
        jars = list((sdk / 'platforms').glob('*/android.jar'))
    android = next((p for p in jars if p.parent.name == 'android-35'), None)
    if android is None:
        raise RuntimeError('Android API 35 platform is required')
    folders = _host_build_tools(sdk)
    if not folders:
        # A tree copied from another OS only has that OS's binaries. The
        # archives share one folder name, and their lib/*.jar are identical.
        sdk.mkdir(parents=True, exist_ok=True)
        _fetch(sdk, *BUILD_TOOLS_ARCHIVES[host_os()], 'build-tools')
        folders = _host_build_tools(sdk)
    if not folders:
        raise RuntimeError('Android build tools 35.0.x for ' + host_os() + ' are required')
    build_tools = folders[0]
    if not EXE:
        # zipfile does not restore the executable bit.
        for tool in (*HOST_TOOLS, 'lld', 'lld-bin/lld'):
            if (build_tools / tool).is_file():
                (build_tools / tool).chmod(0o755)
    for jar in ('lib/d8.jar', 'lib/apksigner.jar', 'core-lambda-stubs.jar'):
        if not (build_tools / jar).is_file():
            raise RuntimeError('Android build tools are incomplete: ' + jar)
    return android, build_tools


def javac(android, dest, sources, lambda_stubs=None):
    dest.mkdir(parents=True, exist_ok=True)
    # The JDK compiler module also works on JDK installations without a javac launcher.
    boot = str(android) if lambda_stubs is None else str(lambda_stubs) + os.pathsep + str(android)
    run('java', 'com.sun.tools.javac.Main', '-source', '8', '-target', '8',
        '-Xlint:-options', '-encoding', 'UTF-8', '-bootclasspath', boot,
        '-d', dest, *sources)


def dex(android, bt, classes, out):
    out.mkdir(parents=True, exist_ok=True)
    run('java', '-cp', bt / 'lib/d8.jar', 'com.android.tools.r8.D8',
        '--min-api', '26', '--lib', android, '--output', out,
        *sorted(classes.rglob('*.class')))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--sdk', type=Path, default=Path(os.environ.get('DMG_ANDROID_SDK', str(WORK / 'sdk'))))
    parser.add_argument('--create-signing-key', action='store_true',
                        help='Make a new signing key when none exists. Installed copies and the in-app '
                             'updater then refuse every later build; never use it for a release.')
    args = parser.parse_args()
    android, bt = sdk_tools(args.sdk.resolve())
    # Rebuild the helper from the reviewed sources before hashing APK assets.
    run(sys.executable, ROOT / 'tools/build_system_eq.py')
    # The headphone EQ over USB helper (Pocket DMG 0708 trial).
    run(sys.executable, ROOT / 'tools/build_usb_eq.py')
    # The sample music's low-latency player: built again where there is an NDK, checked where there is none.
    run(sys.executable, ROOT / 'tools/build_tune_native.py')
    build = WORK / 'apk'
    if build.exists():
        shutil.rmtree(build)
    build.mkdir(parents=True)

    javac(android, build / 'probe-classes', [ROOT / 'tools/AudioProbe.java'])
    dex(android, bt, build / 'probe-classes', build / 'probe-dex')
    shutil.copy2(build / 'probe-dex/classes.dex', ROOT / 'app/src/main/assets/payload/probe.dex')

    signing = WORK / 'local-signing.p12'
    if not signing.exists():
        # A new key locks every installed copy out of updates: never make one silently.
        if not args.create_signing_key:
            raise SystemExit('The signing key ' + str(signing) + ' is missing. Restore it from the backup; '
                             'a new key would make Android and the in-app updater refuse this build. '
                             '(--create-signing-key makes a new one for a throwaway build.)')
        run('keytool', '-genkeypair', '-keystore', signing, '-storetype', 'PKCS12',
            '-storepass', 'android', '-keypass', 'android', '-alias', 'dmgaudio',
            '-keyalg', 'RSA', '-keysize', '2048', '-validity', '10000',
            '-dname', 'CN=Pocket DMG Audio local build')

    # The Pocket DMG's wheel strip and picker pictures: resource overlays for AYA GameWindow with no
    # code, one per theme of the app, all written by tools/make_wheel_strip.py (Dot Matrix as it
    # stands in app/src/wheelstrip, the others in their own colours). Built and signed before the
    # payload is hashed, because they ship inside it.
    import importlib.util
    spec = importlib.util.spec_from_file_location('make_wheel_strip', ROOT / 'tools/make_wheel_strip.py')
    strip = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(strip)
    strip_folder = ROOT / 'app/src/main/assets/payload/overlay'
    strip_folder.mkdir(exist_ok=True)
    for stale in strip_folder.glob('wheel-strip*.apk'):
        stale.unlink()
    for theme in strip.themes():
        work = build / 'wheelstrip' / theme
        work.mkdir(parents=True)
        strip.write(theme, work / 'res')
        (work / 'AndroidManifest.xml').write_text(strip.manifest(theme))
        run(bt / 'aapt2', 'compile', '--dir', work / 'res', '-o', work / 'resources.zip')
        run(bt / 'aapt2', 'link', '-I', android, '--manifest', work / 'AndroidManifest.xml',
            '-o', work / 'base.apk', work / 'resources.zip')
        run(bt / 'zipalign', '-f', '-p', '4', work / 'base.apk', work / 'aligned.apk')
        strip_output = strip_folder / strip.asset(theme)
        run('java', '-jar', bt / 'lib/apksigner.jar', 'sign', '--ks', signing,
            '--ks-key-alias', 'dmgaudio', '--ks-pass', 'pass:android', '--key-pass', 'pass:android',
            '--out', strip_output, work / 'aligned.apk')
        run('java', '-jar', bt / 'lib/apksigner.jar', 'verify', strip_output)
        strip_output.with_name(strip_output.name + '.idsig').unlink(missing_ok=True)

    payload = ROOT / 'app/src/main/assets/payload'
    entries = []
    for path in sorted(payload.rglob('*')):
        if path.is_file() and path.name != 'SHA256SUMS':
            entries.append(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(payload).as_posix())
    (payload / 'SHA256SUMS').write_text('\n'.join(entries) + '\n', newline='\n')

    source = ROOT / 'app/src/main'
    run(bt / 'aapt2', 'compile', '--dir', source / 'res', '-o', build / 'resources.zip')
    (build / 'generated').mkdir()
    run(bt / 'aapt2', 'link', '-I', android, '--manifest', source / 'AndroidManifest.xml',
        '--min-sdk-version', '26', '--target-sdk-version', '33',
        '--java', build / 'generated', '-A', source / 'assets',
        '-o', build / 'base.apk', build / 'resources.zip')
    javac(android, build / 'classes', sorted((source / 'java').rglob('*.java')) + sorted((build / 'generated').rglob('*.java')), bt / 'core-lambda-stubs.jar')
    dex(android, bt, build / 'classes', build / 'dex')
    with zipfile.ZipFile(build / 'base.apk', 'a', zipfile.ZIP_DEFLATED) as z:
        for d in sorted((build / 'dex').glob('*.dex')):
            z.write(d, d.name)
        for library in sorted((source / 'jniLibs').glob('*/*.so')):
            z.write(library, 'lib/' + library.parent.name + '/' + library.name)
    run(bt / 'zipalign', '-f', '-p', '4', build / 'base.apk', build / 'aligned.apk')

    # A new name, so the last DMG Audio Fix build stays beside it for comparison.
    output = ROOT / 'build/Ayaneo-Audio-Tweaks.apk'
    output.parent.mkdir(exist_ok=True)
    run('java', '-jar', bt / 'lib/apksigner.jar', 'sign', '--ks', signing,
        '--ks-key-alias', 'dmgaudio', '--ks-pass', 'pass:android', '--key-pass', 'pass:android',
        '--out', output, build / 'aligned.apk')
    run('java', '-jar', bt / 'lib/apksigner.jar', 'verify', '--verbose', output)
    certificates = subprocess.run(['java', '-jar', str(bt / 'lib/apksigner.jar'), 'verify', '--print-certs', str(output)],
                                  check=True, capture_output=True, text=True).stdout
    signers = set(re.findall(r'certificate SHA-256 digest: ([0-9a-f]{64})', certificates))
    if signers != {RELEASE_CERTIFICATE_SHA256} and not args.create_signing_key:
        output.unlink()
        raise SystemExit('Signed with an unexpected certificate ' + ', '.join(sorted(signers)) + '; expected '
                         + RELEASE_CERTIFICATE_SHA256 + '. The APK was removed.')
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix('.apk.sha256').write_text(digest + '  ' + output.name + '\n')
    print('Built:', output)


if __name__ == '__main__':
    main()
