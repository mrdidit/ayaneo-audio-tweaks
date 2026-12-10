"""The helper's own Android arm64 declarations (eq_platform.h, device branch) must match bionic.

The host tests build with DMG_EQ_HOST_TEST and never see that branch; its O_DIRECTORY and
O_NOFOLLOW once held the x86 values (O_DIRECT and O_LARGEFILE on arm64, refused by f2fs).
This test compiles the branch's constants, struct stat layout and prototypes against the
Android NDK's own headers for aarch64-linux-android. It FAILS when no NDK is found: it is a
release check, not an optional one. Set ANDROID_NDK_HOME to point at another NDK.
"""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ARM64 = {'O_RDONLY': 0, 'O_WRONLY': 1, 'O_RDWR': 2, 'O_CREAT': 0o100, 'O_EXCL': 0o200, 'O_TRUNC': 0o1000,
         'O_DIRECTORY': 0o40000, 'O_NOFOLLOW': 0o100000, 'O_CLOEXEC': 0o2000000,
         'LOCK_SH': 1, 'LOCK_EX': 2, 'LOCK_NB': 4}


def device_block():
    return (ROOT / 'tools/native/eq_platform.h').read_text().split('#else', 1)[1].split('#endif', 1)[0]


def find_ndk_clang():
    roots = [Path(os.environ[v]) for v in ('ANDROID_NDK_HOME', 'ANDROID_NDK_ROOT') if os.environ.get(v)]
    roots += sorted(Path.home().glob('Android/Sdk/ndk/*'), reverse=True)
    for root in roots:
        for clang in sorted(root.glob('toolchains/llvm/prebuilt/*/bin/clang')):
            return clang
    return None


def probe_source(block):
    defines = re.findall(r'#define ((?:O|LOCK)_[A-Z]+) (\d+)', block)
    externs = [line for line in block.splitlines() if line.startswith('extern ') and '__libc_init' not in line]
    struct = re.search(r'struct stat \{(.*?)\};', block, re.S)[1]
    copy = re.sub(r'\bst_', 'f_', struct)
    lines = ['#include <fcntl.h>', '#include <sys/stat.h>', '#include <sys/file.h>', '#include <unistd.h>',
             '#include <stdio.h>', '#include <stdlib.h>', '#include <string.h>', '#include <dlfcn.h>',
             '#include <errno.h>', '#include <stddef.h>',
             'typedef unsigned int u32;', 'typedef unsigned long u64;',
             'typedef unsigned long size_t;', 'typedef long ssize_t;']
    # Redeclared prototypes: any difference from bionic's is a compile error. FILE * is
    # declared as void * in the helper, so those three are checked by hand below.
    for line in externs:
        if re.search(r'\b(popen|fgets|pclose|fflush)\b', line):
            continue
        lines.append(line)
    lines += ['_Static_assert(sizeof(FILE *)==sizeof(void *),"FILE pointer");',
              'extern FILE *popen(const char *,const char *);', 'extern char *fgets(char *,int,FILE *);',
              'extern int pclose(FILE *);', 'extern int fflush(FILE *);']
    for name, value in defines:
        lines.append(f'_Static_assert({name}=={value},"{name}");')
    lines.append(f'struct eq_stat_copy {{{copy}}};')
    lines.append('_Static_assert(sizeof(struct eq_stat_copy)==sizeof(struct stat),"stat size");')
    for field in ('dev', 'ino', 'mode', 'nlink', 'uid', 'gid', 'rdev', 'size', 'blksize', 'blocks'):
        lines.append(f'_Static_assert(offsetof(struct eq_stat_copy,f_{field})==offsetof(struct stat,st_{field}),"st_{field}");')
        lines.append(f'_Static_assert(sizeof(((struct eq_stat_copy *)0)->f_{field})==sizeof(((struct stat *)0)->st_{field}),"st_{field} size");')
    lines += ['_Static_assert(S_IFMT==0170000 && S_IFDIR==0040000 && S_IFREG==0100000,"file types");',
              '_Static_assert(ENOENT==2,"journal_open compares errno with 2");',
              '_Static_assert(RTLD_NOW==2,"system_eq.c passes 2 to dlopen");',
              'int eq_platform_probe;']
    return '\n'.join(lines) + '\n', [name for name, _ in defines]


class NativePlatformFlagTests(unittest.TestCase):
    def test_flags_are_the_arm64_values(self):
        found = {name: int(value, 8) if value.startswith('0') and value != '0' else int(value)
                 for name, value in re.findall(r'#define ((?:O|LOCK)_[A-Z]+) (\d+)', device_block())}
        self.assertEqual(found, ARM64)

    def test_device_block_compiles_against_the_ndk(self):
        clang = find_ndk_clang()
        self.assertIsNotNone(clang, 'No Android NDK found: this release check cannot run (set ANDROID_NDK_HOME)')
        source, names = probe_source(device_block())
        self.assertEqual(sorted(names), sorted(ARM64))
        with tempfile.TemporaryDirectory(prefix='eq-platform-') as directory:
            c = Path(directory) / 'probe.c'; c.write_text(source)
            result = subprocess.run([str(clang), '--target=aarch64-linux-android31', '-std=c11', '-c',
                                     '-Werror=incompatible-pointer-types', '-o', str(Path(directory) / 'probe.o'), str(c)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr[-4000:])

    def test_a_wrong_value_is_caught(self):
        # The probe itself must fail on the bug it exists for.
        clang = find_ndk_clang()
        self.assertIsNotNone(clang, 'No Android NDK found')
        source, _ = probe_source(device_block().replace('#define O_DIRECTORY 040000', '#define O_DIRECTORY 65536'))
        with tempfile.TemporaryDirectory(prefix='eq-platform-') as directory:
            c = Path(directory) / 'probe.c'; c.write_text(source)
            result = subprocess.run([str(clang), '--target=aarch64-linux-android31', '-std=c11', '-c',
                                     '-o', str(Path(directory) / 'probe.o'), str(c)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('O_DIRECTORY', result.stderr)


if __name__ == '__main__':
    unittest.main()
