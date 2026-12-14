"""A release is the APK, its notes and the checksums: no Magisk ZIP since 0.8.1."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleasePackageTests(unittest.TestCase):
    def test_no_starter_zip_is_made_or_promised(self):
        packager = (ROOT / 'tools/package_release.py').read_text()
        self.assertIn('release_files = [apk, destination / "README.txt"]', packager)
        for gone in ('-Magisk.zip"', 'customize.sh', 'update-binary', 'ZipInfo', 'tools/magisk'):
            self.assertNotIn(gone, packager)
        self.assertFalse((ROOT / 'tools/magisk').exists())
        readme = (ROOT / 'README.md').read_text()
        self.assertIn('There is no Magisk ZIP to flash', readme)
        self.assertNotIn('The release also contains a small Magisk ZIP', readme)

    def test_the_apk_must_still_match_the_manifest_and_its_checksum(self):
        packager = (ROOT / 'tools/package_release.py').read_text()
        self.assertIn('raise ValueError("APK checksum mismatch")', packager)
        self.assertIn('metadata.get("version") != version or metadata.get("versionCode") != version_code', packager)

    def test_an_installed_starter_module_is_still_handled(self):
        # People who flashed the ZIP of an earlier release keep working: the backend still knows that module.
        backend = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        self.assertIn("The starter ZIP's module before Magisk moves it at the next start", backend)
        self.assertIn('stock starter module', (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text())


if __name__ == '__main__':
    unittest.main()
