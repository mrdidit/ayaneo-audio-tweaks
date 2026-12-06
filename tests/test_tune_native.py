import hashlib
import re
import struct
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'tools/native/tune_player.c'
LIBRARY = ROOT / 'app/src/main/jniLibs/arm64-v8a/libayatune.so'
RECORD = LIBRARY.with_name('libayatune.source.sha256')
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix/TuneNative.java'
APK = ROOT / 'build/Ayaneo-Audio-Tweaks.apk'


class TuneNativeTests(unittest.TestCase):
    """The library that plays the sample music on the ultra-low-latency path."""

    def test_the_library_in_the_tree_was_built_from_the_source_in_the_tree(self):
        recorded = RECORD.read_text().split()
        self.assertEqual(recorded[0], hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                         'run tools/build_tune_native.py after changing tune_player.c')
        self.assertEqual(recorded[1], 'tools/native/tune_player.c')

    def test_it_is_a_64_bit_arm_shared_library_for_16k_pages(self):
        data = LIBRARY.read_bytes()
        self.assertEqual(data[:6], b'\x7fELF\x02\x01')                    # 64-bit, little-endian
        kind, machine = struct.unpack_from('<HH', data, 16)
        self.assertEqual((kind, machine), (3, 183))                        # shared object, AArch64
        offset, size, count = struct.unpack_from('<Q', data, 32)[0], *struct.unpack_from('<HH', data, 54)
        aligns = [struct.unpack_from('<IIQQQQQQ', data, offset + index * size) for index in range(count)]
        loads = [header for header in aligns if header[0] == 1]
        self.assertTrue(loads)
        for header in loads:
            self.assertEqual(header[7], 16384)

    def test_every_native_method_of_the_java_class_is_in_the_library_and_the_source(self):
        methods = re.findall(r'static native \w+ (\w+)\(', JAVA.read_text())
        self.assertEqual(sorted(methods), ['alive', 'describe', 'mute', 'start', 'stop'])
        library, source = LIBRARY.read_bytes(), SOURCE.read_text()
        for method in methods:
            name = 'Java_dev_dmgaudio_fix_TuneNative_' + method
            self.assertIn(name.encode() + b'\0', library)
            self.assertEqual(source.count('JNICALL ' + name + '('), 1)
        self.assertIn('System.loadLibrary("ayatune")', JAVA.read_text())

    def test_it_needs_only_android_public_libraries(self):
        library = LIBRARY.read_bytes()
        names = set(re.findall(rb'lib[a-z_+]+\.so', library))
        self.assertEqual(names, {b'libayatune.so', b'libaaudio.so', b'libc.so', b'libdl.so'})

    def test_the_stream_is_shared_low_latency_stereo_and_calls_newer_than_api_26_are_guarded(self):
        source = SOURCE.read_text()
        self.assertIn('AAUDIO_PERFORMANCE_MODE_LOW_LATENCY', source)
        # Exclusive would refuse the path to a game started while the sample plays.
        self.assertIn('AAUDIO_SHARING_MODE_SHARED', source)
        self.assertNotIn('AAUDIO_SHARING_MODE_EXCLUSIVE', source)
        guarded = source[source.index('__builtin_available(android 28, *)'):]
        self.assertLess(guarded.index('AAudioStreamBuilder_setUsage'), guarded.index('}'))
        self.assertLess(guarded.index('AAudioStreamBuilder_setContentType'), guarded.index('}'))
        self.assertEqual(source.count('AAudioStreamBuilder_setUsage'), 1)
        # The tune is never freed while a callback could still read it.
        self.assertNotIn('free(tune)', source)

    @unittest.skipUnless(APK.is_file(), 'Build the APK first')
    def test_the_built_apk_carries_the_library(self):
        with zipfile.ZipFile(APK) as apk:
            libraries = [name for name in apk.namelist() if name.startswith('lib/')]
            self.assertEqual(libraries, ['lib/arm64-v8a/libayatune.so'])
            self.assertEqual(apk.read(libraries[0]), LIBRARY.read_bytes())


if __name__ == '__main__':
    unittest.main()
