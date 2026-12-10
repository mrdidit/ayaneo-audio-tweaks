"""The APK build never makes a signing key on its own and checks the signer it used."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BuildSigningTests(unittest.TestCase):
    def test_source_rules(self):
        source = (ROOT / 'tools/build_apk.py').read_text()
        signing = source.split("signing = WORK / 'local-signing.p12'", 1)[1]
        self.assertLess(signing.index('if not args.create_signing_key'), signing.index("run('keytool'"))
        self.assertIn("RELEASE_CERTIFICATE_SHA256 = '204c749d176db68237c71626d745adb321e0ede5e1a2b5626950eb3812cb5932'", source)
        self.assertIn('signers != {RELEASE_CERTIFICATE_SHA256}', source)
        self.assertIn('output.unlink()', signing)


if __name__ == '__main__':
    unittest.main()
