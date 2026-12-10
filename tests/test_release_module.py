"""Host tests for the stock companion ZIP's read-only installation guards."""
import os
import hashlib
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "tools/magisk/customize.sh"
STOCK_FILES = {
    "etc/audio_policy_volumes.xml": "6732440a6237e80159e71cd4b861d94b9aed6908070a43786f9e216bfbb3f2c7",
}
KALAMA_MIXER = {"etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml": "fa5720736e0beaa105b93269226762448b4081cebc3958963c49f7577a87d988"}
FIRMWARE_FILES = {
    "01.00_20250708_private_user": {
        "etc/default_volume_tables.xml": "2f393725cde400638434bdbd5af18d662393a8c826449819b3cf527fecbbe651",
        "etc/audio/sku_kalama_qssi/audio_policy_configuration.xml": "c3bbaf29e8e2260995182698cd518824e879fc4120b2401c4cec4ee6750d2c7d",
        "etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb": "5ea49e3636a83421e52a1eaaa201e59c4b915e9332924cbb283c6bb0da3eee1f",
    },
    "01.00_20260303_private_user": {
        "etc/default_volume_tables.xml": "700b3e3979801bc09875e948bfae489d4c488e8b17911e8dcc2eebbfd17bb4ec",
        "etc/audio/sku_kalama_qssi/audio_policy_configuration.xml": "1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef",
        "etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb": "28d2e528e44bf9abb5167c6cc065f9e7ed1a9329b2c28a5288b9f35c72298a34",
    },
}
EVO_FILES = {
    "etc/default_volume_tables.xml": "a006bfcb33c6faa633bd8de92f3fe63a3953b2263e24588063fbcec6ffbb5292",
    "etc/audio/sku_kalama_qssi/audio_policy_configuration.xml": "c3bbaf29e8e2260995182698cd518824e879fc4120b2401c4cec4ee6750d2c7d",
    "etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb": "2567cbcdd251d3824b5136eb67e6ad685540bccf51703c87dd10f8409018f857",
}
PROFILES = {
    ("Pocket DMG", "AR02", firmware): {**files, **KALAMA_MIXER}
    for firmware, files in FIRMWARE_FILES.items()
}
EVO_PROFILE = ("Pocket EVO", "AR07", "01.00_20250708_private_user")
PROFILES[EVO_PROFILE] = {**EVO_FILES, **KALAMA_MIXER}
# The S mini: same kalama paths, its own table, mixer and calibration (dmgaudio.sh smini0123).
SMINI_PROFILE = ("Pocket S mini", "AR16", "01.00_20260123_private_user")
PROFILES[SMINI_PROFILE] = {
    "etc/default_volume_tables.xml": "3c3f7a62c1bab688d607ae552dfe608d3408f51d5d60f6e807167b11a92484b0",
    "etc/audio/sku_kalama_qssi/audio_policy_configuration.xml": "1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef",
    "etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb": "d0784691497210bd506b8ea0d08df85d659bdc090248d66fe45614bfd6be100c",
    "etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml": "883018c133186660d7dd06a97a65052c992e6b8444e325f12eff468a452720c6",
}


class ReleaseModuleInstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = self.root / "data/adb/dmg_audio_fix"
        self.active = self.root / "data/adb/modules/dmg_audio_fix"
        self.staging = self.root / "data/adb/modules_update/dmg_audio_fix"
        self.log = self.root / "calls.log"
        self.env = {**os.environ, "BOOTMODE": "true", "MODEL": "Pocket DMG", "DEVICE_TYPE": "AR02", "FIRMWARE": "01.00_20250708_private_user"}
        self.write(self.staging / "owner", "dmg_audio_fix_v1\n")
        self.write(self.staging / "module.prop", "id=dmg_audio_fix\nversion=0.4.6\n")
        self.active.parent.mkdir(parents=True)
        self.set_firmware(self.env["FIRMWARE"])
        script = INSTALLER.read_text().replace("/data/", str(self.root / "data") + "/")
        script = script.replace("stock_hash /vendor/", "stock_hash " + str(self.root / "vendor") + "/")
        self.installer = self.root / "customize.sh"
        self.installer.write_text(script)

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def set_firmware(self, firmware):
        self.set_profile(("Pocket DMG", "AR02", firmware))

    def set_profile(self, profile):
        self.env["MODEL"], self.env["DEVICE_TYPE"], self.env["FIRMWARE"] = profile
        for relative, digest in {**STOCK_FILES, **PROFILES[profile]}.items():
            self.write(self.root / "vendor" / relative, digest)

    def run_installer(self):
        quote = shlex.quote
        script = f"""
MODPATH={quote(str(self.staging))}
LOG={quote(str(self.log))}
abort() {{ printf '%s\\n' "$*"; exit 1; }}
ui_print() {{ printf '%s\\n' "$*"; }}
magisk() {{ printf '30.0\\n'; }}
getprop() {{ case "$1" in ro.product.model) printf '%s' "$MODEL";; ro.product.device.type) printf '%s' "$DEVICE_TYPE";; ro.build.display.id) printf '%s' "$FIRMWARE";; esac; }}
sha256sum() {{ printf '%s  %s\\n' "$(cat "$1")" "$1"; }}
set_perm_recursive() {{ printf 'set_perm_recursive %s\\n' "$*" >> "$LOG"; }}
settings() {{ printf 'MUTATION settings %s\\n' "$*" >> "$LOG"; exit 99; }}
cmd() {{ printf 'MUTATION cmd %s\\n' "$*" >> "$LOG"; exit 99; }}
tinymix() {{ printf 'MUTATION tinymix %s\\n' "$*" >> "$LOG"; exit 99; }}
. {quote(str(self.installer))}
"""
        data = self.root / "data"
        before = {str(p): p.read_bytes() for p in data.rglob("*") if p.is_file()}
        result = subprocess.run(["sh", "-c", script], env=self.env, text=True, capture_output=True)
        after = {str(p): p.read_bytes() for p in data.rglob("*") if p.is_file()}
        self.assertEqual(before, after, "installer changed app state or module content")
        self.assertNotIn("MUTATION", self.log.read_text() if self.log.exists() else "")
        return result

    def assert_rejected(self):
        result = self.run_installer()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Use the APK", result.stdout)
        self.assertFalse(self.log.exists(), "failed guard changed module permissions")

    def test_fresh_stock_device_accepts_without_app_state(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                self.set_profile(profile)
                result = self.run_installer()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(self.base.exists())
                self.assertIn("all audio fixes remain off", result.stdout)
                self.assertIn("0 0 0755 0644 u:object_r:system_file:s0", self.log.read_text())

    def test_clean_owned_stock_module_can_be_reinstalled(self):
        self.write(self.active / "owner", "dmg_audio_fix_v1\n")
        self.write(self.active / "module.prop", "id=dmg_audio_fix\n")
        self.write(self.active / "SHA256SUMS", "checksums\n")
        result = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unknown_existing_module_is_rejected(self):
        self.write(self.active / "owner", "unknown\n")
        self.assert_rejected()

    def test_existing_boot_worker_is_rejected_without_touching_state(self):
        self.write(self.active / "owner", "dmg_audio_fix_v1\n")
        self.write(self.active / "service.sh", "worker")
        self.write(self.base / "state/config", "enabled=1\neq=off\n")
        self.assert_rejected()

    def test_existing_overlay_is_rejected(self):
        self.write(self.active / "owner", "dmg_audio_fix_v1\n")
        self.write(self.active / "system/vendor/etc/audio_policy_volumes.xml", "overlay")
        self.assert_rejected()

    def test_symlinked_existing_module_is_rejected(self):
        self.active.symlink_to(self.staging, target_is_directory=True)
        self.assert_rejected()

    def test_disabled_existing_module_is_rejected(self):
        self.write(self.active / "owner", "dmg_audio_fix_v1\n")
        self.write(self.active / "disable", "")
        self.assert_rejected()

    def test_unknown_archive_owner_is_rejected(self):
        (self.staging / "owner").write_text("unknown\n")
        self.assert_rejected()

    def test_recovery_install_is_rejected(self):
        self.env["BOOTMODE"] = "false"
        self.assert_rejected()

    def test_unsupported_device_is_rejected(self):
        self.env["MODEL"] = "Other"
        self.assert_rejected()

    def test_unsupported_device_type_is_rejected(self):
        self.env["DEVICE_TYPE"] = "Other"
        self.assert_rejected()

    def test_unsupported_firmware_is_rejected(self):
        self.env["FIRMWARE"] = "01.00_unsupported"
        self.assert_rejected()

    def test_march_2025_is_not_the_supported_march_2026_build(self):
        self.set_firmware("01.00_20260303_private_user")
        self.env["FIRMWARE"] = "01.00_20250303_private_user"
        self.assert_rejected()

    def test_files_from_other_supported_firmware_are_rejected(self):
        for firmware in FIRMWARE_FILES:
            other = next(value for value in FIRMWARE_FILES if value != firmware)
            for relative, digest in FIRMWARE_FILES[other].items():
                with self.subTest(firmware=firmware, mixed_file=relative):
                    self.set_firmware(firmware)
                    self.write(self.root / "vendor" / relative, digest)
                    self.assert_rejected()

    def test_complete_other_firmware_file_set_is_rejected(self):
        for firmware in FIRMWARE_FILES:
            with self.subTest(firmware=firmware):
                other = next(value for value in FIRMWARE_FILES if value != firmware)
                self.set_firmware(other)
                self.env["FIRMWARE"] = firmware
                self.assert_rejected()

    def test_evo_source_files_match_reviewed_hashes(self):
        for relative, expected in {**STOCK_FILES, **EVO_FILES, **KALAMA_MIXER}.items():
            with self.subTest(file=relative):
                source = ROOT / "EVO/vendor" / Path(relative).name
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), expected)

    def test_evo_and_dmg_calibrations_cannot_be_interchanged(self):
        for profile, files in PROFILES.items():
            for other, other_files in PROFILES.items():
                if profile == other:
                    continue
                for relative, digest in other_files.items():
                    if digest == files[relative]:
                        continue
                    with self.subTest(profile=profile, foreign_profile=other, mixed_file=relative):
                        self.set_profile(profile)
                        self.write(self.root / "vendor" / relative, digest)
                        self.assert_rejected()

    def test_evo_requires_matching_model_type_and_build(self):
        for key, value in (
            ("MODEL", "Pocket DMG"),
            ("MODEL", "Pocket S mini"),
            ("DEVICE_TYPE", "AR02"),
            ("DEVICE_TYPE", "AR16"),
            ("FIRMWARE", "01.00_20260303_private_user"),
            ("FIRMWARE", "01.00_20260123_private_user"),
        ):
            with self.subTest(property=key, value=value):
                self.set_profile(EVO_PROFILE)
                self.env[key] = value
                self.assert_rejected()

    def test_smini_requires_matching_model_type_and_build(self):
        for key, value in (("MODEL", "Pocket DMG"), ("DEVICE_TYPE", "AR02"), ("FIRMWARE", "01.00_20250708_private_user")):
            with self.subTest(property=key, value=value):
                self.set_profile(SMINI_PROFILE)
                self.env[key] = value
                self.assert_rejected()

    def test_smini_hashes_are_the_backends(self):
        backend = (ROOT / "app/src/main/assets/payload/dmgaudio.sh").read_text()
        profile = backend.split("'01.00_20260123_private_user:Pocket S mini:AR16')", 1)[1].split(";;", 1)[0]
        for name, relative in (("TABLE_ORIGINAL", "etc/default_volume_tables.xml"),
                               ("PRIMARY_ORIGINAL", "etc/audio/sku_kalama_qssi/audio_policy_configuration.xml"),
                               ("ACDB_ORIGINAL", "etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb"),
                               ("MIXER_ORIGINAL", "etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml")):
            self.assertIn(f"{name}={PROFILES[SMINI_PROFILE][relative]}", profile)

    def test_zip_carries_the_standard_magisk_installer(self):
        binary = (ROOT / "tools/magisk/META-INF/com/google/android/update-binary").read_text()
        self.assertIn(". /data/adb/magisk/util_functions.sh", binary)
        self.assertIn("install_module", binary)
        self.assertEqual((ROOT / "tools/magisk/META-INF/com/google/android/updater-script").read_text(), "#MAGISK\n")
        packager = (ROOT / "tools/package_release.py").read_text()
        self.assertIn('"META-INF/com/google/android/update-binary"', packager)
        self.assertIn('"META-INF/com/google/android/updater-script"', packager)

    def test_evo_configured_module_is_rejected(self):
        self.set_profile(EVO_PROFILE)
        self.write(self.active / "owner", "dmg_audio_fix_v1\n")
        self.write(self.active / "system/vendor/etc/audio_policy_volumes.xml", "overlay")
        self.write(self.base / "state/config", "enabled=1\neq=off\nexpander_media=1\n")
        self.assert_rejected()

    def test_evo_known_modified_volume_is_not_accepted_as_stock(self):
        self.set_profile(EVO_PROFILE)
        (self.root / "vendor/etc/audio_policy_volumes.xml").write_text("1a896aa218c343b14cbebbe41fe2c9e1b22a273a19d4646c4aad62d034ed75e2")
        self.assert_rejected()

    def test_unknown_vendor_hash_is_rejected(self):
        (self.root / "vendor/etc/audio_policy_volumes.xml").write_text("unknown")
        self.assert_rejected()

    def test_known_modified_vendor_hash_is_rejected(self):
        (self.root / "vendor/etc/audio_policy_volumes.xml").write_text("1a896aa218c343b14cbebbe41fe2c9e1b22a273a19d4646c4aad62d034ed75e2")
        self.assert_rejected()

    def test_overlapping_other_module_is_rejected(self):
        self.write(self.active.parent / "other/vendor/etc/audio_policy_volumes.xml", "overlap")
        self.assert_rejected()

    def test_overlapping_pending_module_is_rejected(self):
        self.write(self.staging.parent / "other/system/vendor/etc/audio_policy_volumes.xml", "overlap")
        self.assert_rejected()

    def test_unrelated_module_is_allowed(self):
        self.write(self.active.parent / "other/module.prop", "id=other\n")
        result = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
