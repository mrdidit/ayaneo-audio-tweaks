"""Exercise the actual Java archive/cleanup methods without an Android device."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app/src/main/java/dev/dmgaudio/fix/RootClient.java"
# The SDK the build script uses (.build/sdk, or DMG_ANDROID_SDK), then the old fixed location.
SDK_JAR = next((path for path in [
    Path(os.environ.get('DMG_ANDROID_SDK', str(Path(__file__).resolve().parents[1] / '.build/sdk')))
    / 'platforms/android-35/android.jar',
    Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'),
] if path.is_file()), Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'))


class CompatibilityArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("java") or not SDK_JAR.is_file():
            raise unittest.SkipTest("JDK and Android API 35 SDK are needed for Java archive checks")
        cls.compiled = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.compiled.cleanup)
        classes = Path(cls.compiled.name)
        harness = classes / "ArchiveHarness.java"
        harness.write_text("""
import java.io.File;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import dev.dmgaudio.fix.RootClient;

public final class ArchiveHarness {
    public static void main(String[] args) throws Exception {
        boolean zip = "zip".equals(args[0]);
        Method method = zip
            ? RootClient.class.getDeclaredMethod("zipCompatibility", File.class, File.class)
            : RootClient.class.getDeclaredMethod("removeCollectionDirectory", File.class);
        method.setAccessible(true);
        try {
            if (zip) method.invoke(null, new File(args[1]), new File(args[2]));
            else method.invoke(null, new File(args[1]));
        } catch (InvocationTargetException error) {
            System.err.println(error.getCause().getClass().getName() + ": "
                + error.getCause().getMessage());
            System.exit(2);
        }
    }
}
""", encoding="utf-8")
        subprocess.run(
            ["java", "com.sun.tools.javac.Main", "-cp", str(SDK_JAR), "-d", str(classes),
             str(SOURCE), str(harness)],
            check=True, capture_output=True, text=True, timeout=30,
        )
        cls.classpath = os.pathsep.join([str(classes), str(SDK_JAR)])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / "compatibility-report"
        self.source.mkdir()
        self.archive = self.base / "report.zip"

    def invoke(self, operation, source=None):
        args = ["java", "-cp", self.classpath, "ArchiveHarness", operation,
                str(source or self.source)]
        if operation == "zip":
            args.append(str(self.archive))
        return subprocess.run(args, capture_output=True, text=True, timeout=30)

    def test_archive_preserves_nested_file_bytes_and_relative_names(self):
        payloads = {
            "report.txt": b"Firmware evidence\npartial=0\n",
            "SHA256SUMS": b"sample checksum\n",
            "vendor/QRD_DVT_acdb_cal.acdb": bytes(range(256)),
            "gamewindow/apk-1.apk": b"PK\x03\x04\0binary\xff",
        }
        for name, data in payloads.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        result = self.invoke("zip")
        self.assertEqual(0, result.returncode, result.stderr)
        with zipfile.ZipFile(self.archive) as archive:
            self.assertEqual(set(payloads), set(archive.namelist()))
            for name, data in payloads.items():
                self.assertEqual(data, archive.read(name))

    def test_file_symlink_is_rejected_without_reading_target(self):
        outside = self.base / "outside.txt"
        outside.write_bytes(b"must not collect")
        (self.source / "report.txt").symlink_to(outside)
        result = self.invoke("zip")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Unexpected entry", result.stderr)
        self.assertEqual(b"must not collect", outside.read_bytes())

    def test_directory_symlink_is_rejected_without_following_it(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "private.txt").write_bytes(b"not report evidence")
        (self.source / "vendor").symlink_to(outside, target_is_directory=True)
        result = self.invoke("zip")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Unexpected entry", result.stderr)
        self.assertEqual(b"not report evidence", (outside / "private.txt").read_bytes())

    def test_fifo_is_rejected_instead_of_waiting_for_input(self):
        os.mkfifo(self.source / "unexpected-pipe")
        result = self.invoke("zip")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Unexpected entry", result.stderr)

    def test_file_count_limit_rejects_513_files(self):
        for index in range(513):
            (self.source / f"file-{index:03d}.txt").write_bytes(b"x")
        result = self.invoke("zip")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Too many report files", result.stderr)

    def test_uncompressed_size_limit_cannot_be_bypassed_by_compressible_data(self):
        # A sparse file is cheap on disk but still exercises the real streamed limit.
        with (self.source / "oversized.apk").open("wb") as output:
            output.truncate(256 * 1024 * 1024 + 1)
        result = self.invoke("zip")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Report exceeds 256 MiB", result.stderr)

    def test_cleanup_removes_tree_without_following_external_symlinks(self):
        outside = self.base / "outside"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_bytes(b"keep")
        nested = self.source / "vendor"
        nested.mkdir()
        (nested / "report.xml").write_bytes(b"report")
        (nested / "external-dir").symlink_to(outside, target_is_directory=True)
        (self.source / "external-file").symlink_to(sentinel)
        result = self.invoke("cleanup")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(self.source.exists())
        self.assertEqual(b"keep", sentinel.read_bytes())

    def test_cleanup_does_not_follow_symlinked_collection_root(self):
        outside = self.base / "outside"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_bytes(b"keep")
        self.source.rmdir()
        self.source.symlink_to(outside, target_is_directory=True)
        result = self.invoke("cleanup")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(self.source.is_symlink())
        self.assertEqual(b"keep", sentinel.read_bytes())


if __name__ == "__main__":
    unittest.main()
