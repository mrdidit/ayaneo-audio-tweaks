"""Offline checks for the DMG audio app's privileged payload.

These tests parse local files, check shell syntax, and exercise isolated recovery
helpers against disposable host files and mocked settings. They never invoke
ADB, su, Android settings, or the payload's apply/restore command dispatcher.
Run from the workspace root: python3 -m unittest discover -s tests -v
"""

import ast
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import shlex
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "app/src/main/assets/payload"
CONFIG = PAYLOAD / "config"
ANDROID = "{http://schemas.android.com/apk/res/android}"
MUSIC_SPEAKER = ("AUDIO_STREAM_MUSIC", "DEVICE_CATEGORY_SPEAKER")
EXPECTED_GATE_ROUTES = {
    "speaker", "speaker-mono", "speaker-mono-2", "handset", "ultrasound-handset"
}
EXPECTED_CURVE_DB = [
    None, -53.26315789473684, -46.63157894736842, -40.0, -36.55,
    -32.525, -28.5, -25.05, -21.025, -17.0, -14.45, -11.475,
    -8.5, -5.95, -2.975, 0.0,
]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def points(element):
    return tuple(tuple(map(int, p.text.split(","))) for p in element.findall("point"))


def references():
    return {
        node.attrib["name"]: points(node)
        for node in ET.parse(CONFIG / "default_volume_tables.xml").getroot()
    }


def volume_mappings(path):
    refs = references()
    result = {}
    for node in ET.parse(path).getroot().findall("volume"):
        key = (node.attrib["stream"], node.attrib["deviceCategory"])
        if key in result:
            raise AssertionError(f"Duplicate stream/device mapping: {key}")
        result[key] = (
            dict(node.attrib),
            refs[node.attrib["ref"]] if "ref" in node.attrib else points(node),
        )
    return result


def curve_db(curve, step):
    if step == 0:
        return None  # Muted; the native -758 sentinel is not physical attenuation.
    normalized = (1 + curve[-1][0] - curve[0][0]) * step // 15
    for lower, upper in zip(curve, curve[1:]):
        if lower[0] <= normalized <= upper[0]:
            return (
                lower[1]
                + (normalized - lower[0]) * (upper[1] - lower[1])
                / (upper[0] - lower[0])
            ) / 100.0
    raise AssertionError(f"Step {step} is outside the curve")


class PayloadIntegrityTests(unittest.TestCase):
    def test_assets_match_independently_recorded_source_and_candidate_hashes(self):
        volume = json.loads(
            (ROOT / "fixes/dmg-speaker-volume/validation-manifest.json").read_text()
        )
        gate = json.loads((ROOT / "fixes/dmg-audio-gate/manifest.json").read_text())
        precision = json.loads((ROOT / "diagnostics/precision-test/feasibility.json").read_text())
        volume_original_hash = next(
            row["sha256"] for row in volume["inputs"]
            if row["path"].endswith("/audio_policy_volumes.xml")
        )
        volume_fixed_hash = next(
            row["sha256"] for row in volume["files"]
            if row["path"].endswith("/audio_policy_volumes.xml")
        )
        expected = {
            "audio_policy_volumes.original.xml": volume_original_hash,
            "audio_policy_volumes.fixed.xml": volume_fixed_hash,
            "mixer_paths_kalama_qrd_dvt.original.xml": gate["source_sha256"],
            "mixer_paths_kalama_qrd_dvt.fixed.xml": gate["patched_sha256"],
            "default_volume_tables.xml": sha256(ROOT / "diagnostics/config/default_volume_tables.xml"),
            "audio_policy_configuration.original.xml": precision["source_sha256"],
            "audio_policy_configuration.pcm8_24.xml": precision["candidate_sha256"],
            "mixer_paths_kalama_qrd_dvt.original_quiet.xml": "9245cd286d10136f1ac0c8467c18c9458b19e9ec263bc72e5e696871a9607ed3",
            "mixer_paths_kalama_qrd_dvt.fixed_quiet.xml": "497c49e96a5d43df8753d31d757eebd270b093dc0596b2ec7c6ed22148464922",
        }
        for filename, digest in expected.items():
            with self.subTest(file=filename):
                self.assertEqual(sha256(CONFIG / filename), digest)

    def test_payload_checksum_manifest_covers_every_deployed_file(self):
        checksum_file = PAYLOAD / "SHA256SUMS"
        entries = {}
        for line in checksum_file.read_text().splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line)
            self.assertIsNotNone(match, f"Invalid checksum line: {line!r}")
            digest, name = match.groups()
            relative = Path(name.removeprefix("./"))
            self.assertFalse(relative.is_absolute())
            self.assertNotIn("..", relative.parts)
            self.assertNotIn(relative.as_posix(), entries)
            entries[relative.as_posix()] = digest.lower()
            self.assertEqual(
                sha256(PAYLOAD / relative), digest.lower(), f"Checksum mismatch: {relative}"
            )
        actual = {
            path.relative_to(PAYLOAD).as_posix()
            for path in PAYLOAD.rglob("*") if path.is_file() and path != checksum_file
        }
        self.assertEqual(set(entries), actual, "Checksum coverage must not omit deployed code/config")

    def test_shell_payloads_parse_without_executing(self):
        shells = [path for name in ("bash", "mksh") if (path := shutil.which(name))]
        if not shells and shutil.which("sh"):
            shells = [shutil.which("sh")]
        if not shells:
            self.skipTest("No local shell available for syntax-only validation")
        scripts = list(PAYLOAD.rglob("*.sh"))
        self.assertTrue(scripts, "Missing root/backend scripts")
        for shell in shells:
            for script in scripts:
                with self.subTest(shell=shell, script=script.relative_to(PAYLOAD)):
                    result = subprocess.run(
                        [shell, "-n", str(script)], capture_output=True, text=True, timeout=10
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_backend_avoids_android_mksh_hash_alias_collision(self):
        # Android mksh predefines `hash` as an alias for `alias -t`. A function
        # named hash can parse successfully yet have its calls alias-expanded.
        # Tokenize so definitions and calls are both checked, ignoring comments.
        source = (PAYLOAD / "dmgaudio.sh").read_text()
        tokens = list(shlex.shlex(source, posix=True, punctuation_chars="();|&$"))
        self.assertNotIn("hash", tokens, "Use a non-builtin helper name, such as file_sha256")
        self.assertIn("file_sha256", tokens)

    def test_flock_descriptor_is_explicitly_passed_to_android_child_commands(self):
        # Android mksh closes an exec-opened descriptor on child exec unless a
        # command redirection explicitly preserves it. Host bash differs here.
        source = (PAYLOAD / "dmgaudio.sh").read_text()
        calls = re.findall(r"\bflock\s+(-[nu])\s+9([^;\n]*)", source)
        self.assertEqual(sorted(mode for mode, _ in calls), ["-n", "-u"])
        for mode, suffix in calls:
            self.assertRegex(suffix, r"(?:^|\s)9>&9(?:\s|$)", f"flock {mode} needs explicit FD 9 inheritance")


class VolumePolicyTests(unittest.TestCase):
    def test_only_music_speaker_reference_bytes_change(self):
        original = (CONFIG / "audio_policy_volumes.original.xml").read_bytes()
        candidate = (CONFIG / "audio_policy_volumes.fixed.xml").read_bytes()
        pattern = (
            rb'(<volume\s+stream="AUDIO_STREAM_MUSIC"\s+'
            rb'deviceCategory="DEVICE_CATEGORY_SPEAKER"\s+ref=")'
            rb'DEFAULT_DEVICE_CATEGORY_SPEAKER_VOLUME_CURVE("\s*/>)'
        )
        expected, count = re.subn(pattern, rb"\g<1>DEFAULT_MEDIA_VOLUME_CURVE\g<2>", original)
        self.assertEqual(count, 1)
        self.assertEqual(candidate, expected, "Every other XML byte must be preserved")

    def test_exactly_one_of_all_stream_device_mappings_changes(self):
        original = volume_mappings(CONFIG / "audio_policy_volumes.original.xml")
        candidate = volume_mappings(CONFIG / "audio_policy_volumes.fixed.xml")
        self.assertEqual(len(original), 70)
        self.assertEqual(original.keys(), candidate.keys())
        self.assertEqual([key for key in original if original[key] != candidate[key]], [MUSIC_SPEAKER])
        self.assertEqual(
            candidate[MUSIC_SPEAKER][0]["ref"], "DEFAULT_MEDIA_VOLUME_CURVE"
        )
        # Index aliases do not authorize changing the separate assistant curve.
        self.assertEqual(
            original[("AUDIO_STREAM_ASSISTANT", "DEVICE_CATEGORY_SPEAKER")],
            candidate[("AUDIO_STREAM_ASSISTANT", "DEVICE_CATEGORY_SPEAKER")],
        )

    def test_all_sixteen_steps_match_measured_comparison_curve(self):
        curve = volume_mappings(CONFIG / "audio_policy_volumes.fixed.xml")[MUSIC_SPEAKER][1]
        self.assertEqual(curve, ((1, -5800), (20, -4000), (60, -1700), (100, 0)))
        runtime_file = ROOT / "diagnostics/devices/DMG0000000000001/full-curve-runtime.txt"
        observed = {
            int(step): float(db)
            for step, db in re.findall(r"step=(\d+) speaker_db=([-\d.]+)", runtime_file.read_text())
        }
        self.assertEqual(set(observed), set(range(16)))
        self.assertEqual(observed[0], -758.0)
        for step, expected in enumerate(EXPECTED_CURVE_DB):
            with self.subTest(step=step):
                actual = curve_db(curve, step)
                if step == 0:
                    self.assertIsNone(actual)
                else:
                    self.assertTrue(math.isfinite(actual))
                    self.assertAlmostEqual(actual, expected, places=9)
                    self.assertAlmostEqual(actual, observed[step], delta=0.00001)
        self.assertEqual(curve_db(curve, 15), 0.0, "Maximum gain must remain unchanged")


class PrecisionPolicyTests(unittest.TestCase):
    def test_only_primary_profile_format_bytes_change_from_actual_qssi_policy(self):
        baseline = (
            ROOT / "diagnostics/config/audio/sku_kalama_qssi/audio_policy_configuration.xml"
        ).read_bytes()
        original = (CONFIG / "audio_policy_configuration.original.xml").read_bytes()
        candidate = (CONFIG / "audio_policy_configuration.pcm8_24.xml").read_bytes()
        self.assertEqual(original, baseline, "Use the device's loaded qssi policy")
        expected, count = re.subn(
            rb'(<mixPort name="primary output"[^>]*>\s*<profile name="" format=")'
            rb'AUDIO_FORMAT_PCM_16_BIT(")',
            rb'\g<1>AUDIO_FORMAT_PCM_8_24_BIT\g<2>', original,
        )
        self.assertEqual(count, 1)
        self.assertEqual(candidate, expected, "All other XML bytes must survive")

    def test_precision_preserves_routes_latency_flags_and_other_output_formats(self):
        original = ET.parse(CONFIG / "audio_policy_configuration.original.xml").getroot()
        candidate = ET.parse(CONFIG / "audio_policy_configuration.pcm8_24.xml").getroot()
        primary = [p for p in candidate.iter("mixPort") if p.attrib.get("name") == "primary output"]
        self.assertEqual(len(primary), 1)
        self.assertEqual(
            set(primary[0].attrib["flags"].split()),
            {"AUDIO_OUTPUT_FLAG_FAST", "AUDIO_OUTPUT_FLAG_PRIMARY"},
        )
        profiles = primary[0].findall("profile")
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0].attrib["format"], "AUDIO_FORMAT_PCM_8_24_BIT")
        self.assertEqual(profiles[0].attrib["samplingRates"], "48000")
        self.assertEqual(profiles[0].attrib["channelMasks"], "AUDIO_CHANNEL_OUT_STEREO")
        profiles[0].attrib["format"] = "AUDIO_FORMAT_PCM_16_BIT"
        self.assertEqual(
            ET.tostring(candidate), ET.tostring(original),
            "Routes, devices, other profiles, and all unrelated attributes must remain identical",
        )


class GatePolicyTests(unittest.TestCase):
    def test_exactly_five_control_values_change_and_all_other_bytes_survive(self):
        original = (CONFIG / "mixer_paths_kalama_qrd_dvt.original.xml").read_bytes()
        candidate = (CONFIG / "mixer_paths_kalama_qrd_dvt.fixed.xml").read_bytes()
        expected, count = re.subn(
            rb'(<ctl\s+name="Idle Detect"\s+value=")1("\s*/>)',
            rb"\g<1>0\g<2>", original,
        )
        self.assertEqual(count, 5)
        self.assertEqual(candidate, expected)
        self.assertEqual(len(original), len(candidate))
        changes = [(a, b) for a, b in zip(original, candidate) if a != b]
        self.assertEqual(changes, [(ord("1"), ord("0"))] * 5)

    def test_gate_change_is_limited_to_documented_routes(self):
        def enabled_routes(path):
            result = {}
            for route in ET.parse(path).getroot().findall("path"):
                for control in route.findall("ctl"):
                    if control.attrib.get("name") == "Idle Detect":
                        key = route.attrib["name"]
                        self.assertNotIn(key, result, "Duplicate Idle Detect in a route")
                        result[key] = control.attrib["value"]
            return result

        original = enabled_routes(CONFIG / "mixer_paths_kalama_qrd_dvt.original.xml")
        candidate = enabled_routes(CONFIG / "mixer_paths_kalama_qrd_dvt.fixed.xml")
        self.assertEqual(original.keys(), candidate.keys())
        self.assertEqual({key for key in original if original[key] != candidate[key]}, EXPECTED_GATE_ROUTES)
        for route in EXPECTED_GATE_ROUTES:
            self.assertEqual((original[route], candidate[route]), ("1", "0"))


class QuietPolicyTests(unittest.TestCase):
    def test_quiet_variants_change_only_the_two_default_speaker_gains(self):
        for variant in ("original", "fixed"):
            with self.subTest(variant=variant):
                original = (CONFIG / f"mixer_paths_kalama_qrd_dvt.{variant}.xml").read_bytes()
                quiet = (CONFIG / f"mixer_paths_kalama_qrd_dvt.{variant}_quiet.xml").read_bytes()
                expected, count = re.subn(
                    rb'(?m)^(    <ctl name="WSA_RX[01] Digital Volume" value=")84("[^\n]*)$',
                    rb'\g<1>66\g<2>', original,
                )
                self.assertEqual(count, 2)
                self.assertEqual(quiet, expected, "All nested routes and other XML bytes must survive")
                changes = [(a, b) for a, b in zip(original, quiet) if a != b]
                self.assertEqual(len(original), len(quiet))
                self.assertEqual(changes, [(ord("8"), ord("6")), (ord("4"), ord("6"))] * 2)

    def test_quiet_profiles_preserve_voice_handset_and_protection_configuration(self):
        for variant in ("original", "fixed"):
            with self.subTest(variant=variant):
                original = ET.parse(CONFIG / f"mixer_paths_kalama_qrd_dvt.{variant}.xml").getroot()
                quiet = ET.parse(CONFIG / f"mixer_paths_kalama_qrd_dvt.{variant}_quiet.xml").getroot()
                defaults = {
                    node.attrib["name"]: node for node in quiet.findall("ctl")
                    if node.attrib.get("name") in {"WSA_RX0 Digital Volume", "WSA_RX1 Digital Volume"}
                }
                self.assertEqual(set(defaults), {"WSA_RX0 Digital Volume", "WSA_RX1 Digital Volume"})
                for node in defaults.values():
                    self.assertEqual(node.attrib["value"], "66")
                    node.attrib["value"] = "84"
                nested = [
                    node.attrib["value"] for route in quiet.findall("path") for node in route.findall("ctl")
                    if node.attrib.get("name") in defaults
                ]
                self.assertIn("60", nested)
                self.assertIn("72", nested)
                self.assertEqual(ET.tostring(quiet), ET.tostring(original))


class AndroidSurfaceTests(unittest.TestCase):
    def test_manifest_requests_no_unnecessary_permissions(self):
        doc = ET.parse(ROOT / "app/src/main/AndroidManifest.xml").getroot()
        permissions = [
            node.attrib.get(ANDROID + "name")
            for node in doc if node.tag.startswith("uses-permission")
        ]
        # The floating route tile, its foreground-service notification, and
        # switching the speaker EQ back on after a restart; GitHub for the
        # update check, and Android's installer as the update fallback. Nothing else:
        # MODIFY_AUDIO_SETTINGS, asked for by the 0.12.7 trial switch alone, went with it in 0.12.8.
        self.assertEqual(sorted(permissions), [
            "android.permission.ACCESS_NETWORK_STATE",
            "android.permission.FOREGROUND_SERVICE",
            "android.permission.INTERNET",
            "android.permission.POST_NOTIFICATIONS",
            "android.permission.RECEIVE_BOOT_COMPLETED",
            "android.permission.REQUEST_DELETE_PACKAGES",
            "android.permission.REQUEST_INSTALL_PACKAGES",
            "android.permission.SYSTEM_ALERT_WINDOW",
        ], "Root app should not request unrelated Android permissions")

    def test_release_is_named_and_versioned_consistently(self):
        manifest = ET.parse(ROOT / "app/src/main/AndroidManifest.xml").getroot()
        self.assertEqual(manifest.attrib["package"], "dev.dmgaudio.fix", "updates must install over earlier releases")
        strings = ET.parse(ROOT / "app/src/main/res/values/strings.xml").getroot()
        self.assertEqual(strings.find("string[@name='app_name']").text, "Ayaneo Audio Tweaks")
        module = dict(line.split("=", 1) for line in (PAYLOAD / "module/module.prop").read_text().splitlines())
        self.assertEqual(module["id"], "dmg_audio_fix", "the installed module must stay recognisable")
        self.assertEqual(module["name"], "Ayaneo Audio Tweaks")
        self.assertEqual(module["version"], manifest.attrib[ANDROID + "versionName"])
        self.assertEqual(module["versionCode"], manifest.attrib[ANDROID + "versionCode"])
        self.assertGreater(int(module["versionCode"]), 16, "must be newer than 0.4.7-test6")
        sources = "".join(path.read_text() for path in (ROOT / "app/src/main/java").rglob("*.java"))
        for retired in ("DMG Audio Fix", "great again"):
            self.assertNotIn(retired, sources)

    def test_only_launcher_activity_is_exported(self):
        app = ET.parse(ROOT / "app/src/main/AndroidManifest.xml").getroot().find("application")
        self.assertIsNotNone(app)
        for component in app:
            if component.tag not in {"activity", "activity-alias", "service", "receiver", "provider"}:
                continue
            with self.subTest(component=component.attrib.get(ANDROID + "name")):
                launcher = any(
                    item.attrib.get(ANDROID + "name") == "android.intent.category.LAUNCHER"
                    for item in component.findall("intent-filter/category")
                )
                if launcher:
                    self.assertEqual(component.tag, "activity")
                    self.assertEqual(component.attrib.get(ANDROID + "exported"), "true")
                else:
                    self.assertEqual(component.attrib.get(ANDROID + "exported"), "false")

    def test_sdk_contract_matches_supported_android_device(self):
        # The project invokes official SDK tools directly, without Gradle.
        # Parse the build program; never import or execute it during tests.
        tree = ast.parse((ROOT / "tools/build_apk.py").read_text())
        values = {}
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call):
                continue
            for flag, value in zip(call.args, call.args[1:]):
                if isinstance(flag, ast.Constant) and flag.value in {
                    "--min-sdk-version", "--target-sdk-version"
                }:
                    self.assertIsInstance(value, ast.Constant)
                    values.setdefault(flag.value, []).append(int(value.value))
        self.assertEqual(values.get("--min-sdk-version"), [26])
        self.assertEqual(values.get("--target-sdk-version"), [33])
        sdk = ET.parse(ROOT / "app/src/main/AndroidManifest.xml").getroot().find("uses-sdk")
        if sdk is not None:
            for field, expected in (("minSdkVersion", 26), ("targetSdkVersion", 33)):
                declared = sdk.attrib.get(ANDROID + field)
                if declared is not None:
                    self.assertEqual(int(declared), expected)


class BackendRecoveryTests(unittest.TestCase):
    """Exercise recovery helpers on disposable host files, never a device.

    The command dispatcher is excluded, BASE/MODULE are rewritten to a temporary
    directory, and Android settings are mocked. No privileged command is run.
    """

    def setUp(self):
        self.shell = shutil.which("bash")
        if self.shell is None:
            self.skipTest("Host bash is required for isolated recovery helper checks")
        self.temp = tempfile.TemporaryDirectory(prefix="dmg-audio-tests-")
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.base = self.directory / "state-root"
        self.state = self.base / "state"
        self.state.mkdir(parents=True)
        (self.base / "owner").write_text("dmg_audio_fix_v1\n")

    def run_helper(self, body, shell=None):
        source = (PAYLOAD / "dmgaudio.sh").read_text()
        dispatcher = "command=${1:-inspect}"
        self.assertEqual(source.count(dispatcher), 1)
        prefix = source.split(dispatcher, 1)[0]
        prefix, base_count = re.subn(
            r"(?m)^BASE=/data/adb/dmg_audio_fix$",
            "BASE=" + shlex.quote(str(self.base)), prefix,
        )
        prefix, module_count = re.subn(
            r"(?m)^MODULE=/data/adb/modules/dmg_audio_fix$",
            "MODULE=" + shlex.quote(str(self.directory / "module")), prefix,
        )
        self.assertEqual((base_count, module_count), (1, 1))
        debug_glob = "/sys/kernel/debug/regmap/*lpass*/*registers"
        self.assertEqual(prefix.count(debug_glob), 1)
        prefix = prefix.replace(
            debug_glob, shlex.quote(str(self.directory / "debug-regmap")) + "/*lpass*/*registers"
        )
        isolated = self.directory / "isolated-backend.sh"
        isolated.write_text(prefix + "\n" + body + "\n")
        return subprocess.run(
            [shell or self.shell, str(isolated)], capture_output=True, text=True,
            cwd=self.directory, timeout=10,
        )

    def test_file_hash_helper_reads_content_with_available_shells(self):
        fixture = self.directory / "literal ' fixture.bin"
        fixture.write_bytes(b"DMG audio regression\x00\xff\n")
        shells = [self.shell]
        if shutil.which("mksh"):
            shells.append(shutil.which("mksh"))
        for shell in shells:
            with self.subTest(shell=shell):
                result = self.run_helper("file_sha256 " + shlex.quote(str(fixture)), shell=shell)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), sha256(fixture))

    def run_gain_return(self, *, desired, saved_quiet, mounted_hash, set_status=0,
                        get_status=0, get_text="[v] volume is 0 in range [0..15]"):
        (self.state / "config").write_text(f"quiet={saved_quiet}\n")
        calls = self.directory / "media-command-calls"
        calls.unlink(missing_ok=True)
        mock = (
            "CALLS=" + shlex.quote(str(calls)) + "\n"
            + "GET_TEXT=" + shlex.quote(get_text) + "\n"
            + f"SET_STATUS={set_status}\nGET_STATUS={get_status}\n"
            + 'file_sha256() { printf "%s" "' + mounted_hash + '"; }\n'
            + r'''
cmd() {
    printf '%s\n' "$*" >> "$CALLS"
    case "$*" in
        'media_session volume --stream 3 --set 0') return "$SET_STATUS";;
        'media_session volume --stream 3 --get')
            printf '%s\n' "$GET_TEXT"
            return "$GET_STATUS";;
        *) return 99;;
    esac
}
'''
            + f"if mute_for_gain_return {desired}; then rc=0; else rc=$?; fi\n"
            + 'kv muted_flag "$MEDIA_MUTED_FOR_GAIN_RETURN"\nexit "$rc"\n'
        )
        result = self.run_helper(mock)
        return result, calls.read_text().splitlines() if calls.exists() else []

    def test_gain_return_leaves_media_untouched_when_enabling_or_already_nonquiet(self):
        for desired, saved, mounted in [(1, 1, "$MIXER_FIXED_QUIET"), (0, 0, "$MIXER_FIXED")]:
            with self.subTest(desired=desired, saved=saved, mounted=mounted):
                result, calls = self.run_gain_return(
                    desired=desired, saved_quiet=saved, mounted_hash=mounted,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(calls, [])
                self.assertIn("muted_flag=0", result.stdout)
                self.assertNotIn("media_muted_for_gain_return=1", result.stdout)

    def test_leaving_requested_or_mounted_quiet_mode_independently_verifies_media_zero(self):
        for saved, mounted in [(1, "$MIXER_FIXED"), (0, "$MIXER_ORIGINAL_QUIET"), (0, "$MIXER_FIXED_QUIET")]:
            with self.subTest(saved=saved, mounted=mounted):
                result, calls = self.run_gain_return(
                    desired=0, saved_quiet=saved, mounted_hash=mounted,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(calls, [
                    "media_session volume --stream 3 --set 0",
                    "media_session volume --stream 3 --get",
                ])
                self.assertIn("muted_flag=1", result.stdout)
                self.assertIn("media_muted_for_gain_return=1", result.stdout)

    def test_gain_return_rejects_failed_commands_or_unverified_media_zero(self):
        cases = [
            {"set_status": 1}, {"get_status": 1},
            {"get_text": "[v] volume is 6 in range [0..15]"},
            {"get_text": "Unable to read volume"},
            {"get_text": "[v] volume is 0\n[v] volume is 6"},
        ]
        for overrides in cases:
            with self.subTest(failure=overrides):
                result, calls = self.run_gain_return(
                    desired=0, saved_quiet=1, mounted_hash="$MIXER_FIXED_QUIET", **overrides,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(len(calls), 1 if overrides.get("set_status") else 2)
                self.assertIn("muted_flag=0", result.stdout)
                self.assertNotIn("media_muted_for_gain_return=1", result.stdout)

    def test_quiet_verification_requires_owned_mounted_profile_and_matching_live_gains(self):
        module = self.directory / "module"
        module.mkdir()
        cases = [
            # mounted, requested, enabled, route powered, left/right, owner, state, reboot
            ("$MIXER_FIXED_QUIET", 1, 1, 1, 66, 66, True, "active_verified", 0),
            ("$MIXER_FIXED_QUIET", 1, 1, 0, 66, 66, True, "configured", 0),
            ("$MIXER_FIXED_QUIET", 1, 1, 1, 72, 66, True, "configured", 0),
            ("$MIXER_FIXED_QUIET", 1, 1, 1, 66, 84, True, "configured", 0),
            ("$MIXER_FIXED_QUIET", 1, 1, 1, 66, 66, False, "configured", 0),
            ("$MIXER_FIXED", 1, 1, 1, 66, 66, True, "pending", 1),
            ("$MIXER_ORIGINAL_QUIET", 1, 1, 1, 66, 66, True, "pending", 1),
            ("$MIXER_FIXED_QUIET", 0, 1, 1, 66, 66, True, "pending", 1),
            ("$MIXER_FIXED_QUIET", 0, 0, 1, 66, 66, True, "pending", 1),
        ]
        for mounted, requested, enabled, active, left, right, owned, expected, reboot in cases:
            with self.subTest(mounted=mounted, requested=requested, active=active, gains=(left, right), owned=owned):
                (module / "owner").write_text("dmg_audio_fix_v1\n" if owned else "unrecognized\n")
                body = (
                    f'MIXER_HASH="{mounted}"\nrequested_gate=1\nrequested_quiet={requested}\n'
                    f'enabled={enabled}\nQUIET_ROUTE_ACTIVE={active}\nREBOOT_REQUIRED=0\n'
                    + "mixer_dump=" + shlex.quote(
                        f"1 INT 1 WSA_RX0 Digital Volume {left}\n2 INT 1 WSA_RX1 Digital Volume {right}\n"
                    ) + "\nquiet_status\n"
                    + 'kv quiet "$QUIET_STATUS"\nkv reboot "$REBOOT_REQUIRED"\n'
                )
                result = self.run_helper(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.splitlines(), [f"quiet={expected}", f"reboot={reboot}"])

    def test_quiet_route_verification_needs_both_stereo_paths_powered(self):
        module = self.directory / "module"
        module.mkdir()
        (module / "owner").write_text("dmg_audio_fix_v1\n")
        regmap = self.directory / "debug-regmap" / "host-lpass"
        regmap.mkdir(parents=True)
        mixer_fixture = self.directory / "tinymix.txt"
        mixer_fixture.write_text(
            "1 ENUM 1 WSA_RX0 INP0 RX0\n2 ENUM 1 WSA_RX1 INP0 RX1\n"
            "3 INT 1 WSA_RX0 Digital Volume 66\n4 INT 1 WSA_RX1 Digital Volume 66\n"
        )
        for left, right, expected in [("24", "24", "active_verified"), ("04", "04", "configured"),
                                      ("24", "04", "configured"), ("04", "24", "configured")]:
            with self.subTest(path_registers=(left, right)):
                (regmap / "registers").write_text(f"2780: 00\n2400: {left}\n2480: {right}\n")
                body = "MOCK_MIXER=" + shlex.quote(str(mixer_fixture)) + "\n" + r'''
tinymix() { cat "$MOCK_MIXER"; }
MIXER_HASH=$MIXER_FIXED_QUIET
requested_gate=1
requested_quiet=1
enabled=1
REBOOT_REQUIRED=0
gate_status
quiet_status
kv quiet "$QUIET_STATUS"
'''
                result = self.run_helper(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.strip(), "quiet=" + expected)

    def precision_snapshot(self, *, pcm24=False):
        capture = (
            ROOT / "diagnostics/devices/DMG0000000000002/app-validation/audio-flinger-playback.txt"
        ).read_text()
        blocks = re.findall(r"(?ms)^Output thread .*?(?=^Output thread |\Z)", capture)
        primary = [block for block in blocks if "AUDIO_OUTPUT_FLAG_PRIMARY" in block]
        self.assertEqual(len(primary), 1)
        original = primary[0]
        if pcm24:
            updated = original.replace(
                "HAL format: 0x1 (AUDIO_FORMAT_PCM_16_BIT)",
                "HAL format: 0x4 (AUDIO_FORMAT_PCM_8_24_BIT)", 1,
            ).replace("HAL buffer size: 768 bytes", "HAL buffer size: 1536 bytes", 1)
            self.assertNotEqual(updated, original)
            return capture.replace(original, updated, 1), updated
        return capture, original

    def run_precision_parser(self, capture):
        fixture = self.directory / "audio-flinger.txt"
        fixture.write_text(capture)
        result = self.run_helper(
            "FLINGER_SNAPSHOT=$(cat " + shlex.quote(str(fixture)) + ")\nprecision_runtime"
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout.strip()

    def test_precision_verification_uses_current_primary_not_other_outputs(self):
        capture, _ = self.precision_snapshot(pcm24=True)
        self.assertEqual(self.run_precision_parser(capture), "verified_pcm24")
        original, _ = self.precision_snapshot()
        self.assertEqual(self.run_precision_parser(original), "format_mismatch")

    def test_high_precision_history_and_deep_buffer_cannot_hide_primary_16_bit(self):
        capture, primary16 = self.precision_snapshot()
        _, primary24 = self.precision_snapshot(pcm24=True)
        # A genuinely higher precision deep-buffer stream does not upgrade the
        # simultaneously open 16-bit primary stream used by the game.
        deep24 = capture.replace(
            "HAL format: 0x3 (AUDIO_FORMAT_PCM_32_BIT)",
            "HAL format: 0x4 (AUDIO_FORMAT_PCM_8_24_BIT)",
        )
        self.assertEqual(self.run_precision_parser(deep24), "format_mismatch")
        history = "Historical Thread Log 11-21 21:00:00.000 - \n" + "\n".join(
            "- " + line for line in primary24.splitlines()
        )
        self.assertEqual(self.run_precision_parser(capture + "\n" + history), "format_mismatch")
        self.assertEqual(self.run_precision_parser(history), "unknown")

    def test_precision_verification_requires_compatible_current_primary_pipeline(self):
        capture, primary = self.precision_snapshot(pcm24=True)
        cases = {
            "wrong sample rate": ("Sample rate: 48000 Hz", "Sample rate: 44100 Hz"),
            "mono channel count": ("Channel count: 2", "Channel count: 1"),
            "mono channel mask": ("Channel mask: 0x00000003", "Channel mask: 0x00000001"),
            "integer processing": (
                "Processing format: 0x5 (AUDIO_FORMAT_PCM_FLOAT)",
                "Processing format: 0x1 (AUDIO_FORMAT_PCM_16_BIT)",
            ),
            "lost FAST flag": (
                "flags 0x6 (AUDIO_OUTPUT_FLAG_PRIMARY|AUDIO_OUTPUT_FLAG_FAST)",
                "flags 0x2 (AUDIO_OUTPUT_FLAG_PRIMARY)",
            ),
            "packed format instead of requested format": (
                "HAL format: 0x4 (AUDIO_FORMAT_PCM_8_24_BIT)",
                "HAL format: 0x6 (AUDIO_FORMAT_PCM_24_BIT_PACKED)",
            ),
        }
        for label, (before, after) in cases.items():
            with self.subTest(case=label):
                changed = primary.replace(before, after, 1)
                self.assertNotEqual(changed, primary)
                self.assertEqual(
                    self.run_precision_parser(capture.replace(primary, changed, 1)),
                    "format_mismatch",
                )

    def test_missing_or_ambiguous_primary_cannot_report_precision_verified(self):
        capture, primary = self.precision_snapshot(pcm24=True)
        self.assertEqual(self.run_precision_parser(capture.replace(primary, "", 1)), "unknown")
        second = primary.replace("AudioOut_D", "AudioOut_99").replace("I/O handle: 13", "I/O handle: 153")
        self.assertEqual(self.run_precision_parser(capture + "\n" + second), "unknown")

    def test_idle_primary_format_does_not_claim_active_playback_verification(self):
        capture, primary = self.precision_snapshot(pcm24=True)
        idle = primary.replace("Standby: no", "Standby: yes", 1)
        self.assertNotEqual(idle, primary)
        self.assertEqual(self.run_precision_parser(capture.replace(primary, idle, 1)), "unknown")

    def test_precision_report_preserves_pending_install_and_restore_until_reboot(self):
        capture24, _ = self.precision_snapshot(pcm24=True)
        capture16, _ = self.precision_snapshot()
        fixture = self.directory / "audio-flinger-report.txt"
        cases = [
            # Mounted policy, requested option, enabled, runtime, expected state, restart.
            ("$PRIMARY_ORIGINAL", 1, 1, capture24, "pending", "1"),
            ("$PRIMARY_PCM24", 0, 1, capture24, "pending", "1"),
            ("$PRIMARY_PCM24", 0, 0, capture24, "pending", "1"),
            ("$PRIMARY_PCM24", 1, 1, capture24, "verified_pcm24", "0"),
            ("$PRIMARY_PCM24", 1, 1, capture16, "format_mismatch", "0"),
            ("$PRIMARY_ORIGINAL", 0, 0, capture16, "original", "0"),
        ]
        for mounted, requested, enabled, capture, expected, restart in cases:
            with self.subTest(mounted=mounted, requested=requested, enabled=enabled, expected=expected):
                fixture.write_text(capture)
                (self.state / "config").write_text(
                    f"volume=0\ngate=0\neq=aya\nenabled={enabled}\n"
                    f"precision={requested}\npending_boot_id=earlier-boot\n"
                )
                # Only reporting runs; every device/environment boundary is mocked.
                mock = "MOCK_FLINGER=" + shlex.quote(str(fixture)) + "\n" + r'''
is_root() { return 0; }
has_magisk() { return 0; }
support_check() {
    VOLUME_HASH=$VOLUME_ORIGINAL
    MIXER_HASH=$MIXER_ORIGINAL
    PRIMARY_HASH=MOUNTED_HASH
    ACDB_HASH=$ACDB_ORIGINAL
    FIRMWARE=host-fixture
    SUPPORT_REASON=
    return 0
}
boot_id() { printf 'later-boot'; }
gate_status() { GATE_STATUS=unknown; }
dumpsys() { cat "$MOCK_FLINGER"; }
eq_presence() { printf absent; }
setting() { printf null; }
valid_backup() { return 1; }
report
'''.replace("MOUNTED_HASH", mounted)
                result = self.run_helper(mock)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
                self.assertEqual(values["precision_requested"], str(requested))
                self.assertEqual(values["precision_state"], expected)
                self.assertEqual(values["reboot_required"], restart)

    def test_cleanup_never_removes_another_operations_lock(self):
        lock = self.base / "operation.lock"
        lock.mkdir()
        (lock / "pid").write_text("999999999\n")
        result = self.run_helper("LOCKED=1\ncleanup\nLOCKED=0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(lock.is_dir(), "A stale local flag must not delete another operation's lock")
        self.assertEqual((lock / "pid").read_text(), "999999999\n")

    def run_daemon_once(self):
        module = self.directory / "module"
        module.mkdir()
        (module / "owner").write_text("dmg_audio_fix_v1\n")
        (self.state / "config").write_text("volume=1\ngate=1\neq=off\nenabled=1\n")
        return self.run_helper(r'''
is_root() { return 0; }
getprop() { printf '1\n'; }
support_check() { printf checked > "$STATE/support-called"; return 0; }
enforce_eq() { printf '%s' "$1" > "$STATE/enforce-called"; }
sleep() { touch "$MODULE/disable"; }
daemon_run
''')

    def test_daemon_recovers_a_dead_operations_pid(self):
        lock = self.base / "operation.lock"
        lock.mkdir()
        (lock / "pid").write_text("999999999\n")
        result = self.run_daemon_once()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.state / "support-called").exists())
        self.assertEqual((self.state / "enforce-called").read_text(), "off")
        self.assertFalse(lock.exists(), "Recovered operation metadata must be released")

    def test_daemon_preserves_a_live_operations_pid(self):
        lock = self.base / "operation.lock"
        lock.mkdir()
        (lock / "pid").write_text(str(os.getpid()) + "\n")
        result = self.run_daemon_once()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.state / "support-called").exists())
        self.assertFalse((self.state / "enforce-called").exists())
        self.assertEqual((lock / "pid").read_text(), str(os.getpid()) + "\n")

    def test_stale_metadata_recovery_respects_another_process_flock(self):
        lock = self.base / "operation.lock"
        lock.mkdir()
        (lock / "pid").write_text("999999999\n")
        with (self.base / "operation.guard").open("w") as guard:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            blocked = self.run_helper("try_operation_lock")
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual((lock / "pid").read_text(), "999999999\n")
        recovered = self.run_helper("try_operation_lock")
        self.assertEqual(recovered.returncode, 0, recovered.stdout + recovered.stderr)
        self.assertFalse(lock.exists())

    def test_foreground_wait_is_bounded_and_preserves_live_owner(self):
        lock = self.base / "operation.lock"
        lock.mkdir()
        (lock / "pid").write_text(str(os.getpid()) + "\n")
        result = self.run_helper(r'''
sleep() { printf '%s\n' "$1" >> "$STATE/lock-waits"; }
wait_operation_lock
result=$?
kv result "$result"
kv operation_busy "$OPERATION_LOCK_BUSY"
exit "$result"
''')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('operation_busy=1', result.stdout)
        self.assertEqual((self.state / "lock-waits").read_text().splitlines(), ['0.1'] * 100)
        self.assertEqual((lock / "pid").read_text(), str(os.getpid()) + "\n")

    def test_invalid_lock_metadata_is_not_retried_or_reported_as_busy(self):
        lock = self.base / "operation.lock"
        lock.mkdir()
        (lock / "pid").write_text("invalid\n")
        result = self.run_helper(r'''
sleep() { printf called > "$STATE/lock-waits"; }
wait_operation_lock
result=$?
kv result "$result"
kv operation_busy "$OPERATION_LOCK_BUSY"
exit "$result"
''')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('operation_busy=0', result.stdout)
        self.assertFalse((self.state / "lock-waits").exists())
        self.assertEqual((lock / "pid").read_text(), "invalid\n")

    def test_failed_apply_cleanup_disables_only_its_owned_module(self):
        module = self.directory / "module"
        module.mkdir()
        (module / "owner").write_text("dmg_audio_fix_v1\n")
        (self.state / "config").write_text("volume=1\ngate=1\neq=off\nenabled=1\n")
        result = self.run_helper("APPLY_PENDING=1\ncleanup\nAPPLY_PENDING=0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((module / "disable").exists())
        self.assertIn("enabled=0\n", (self.state / "config").read_text())

        (module / "disable").unlink()
        (module / "owner").write_text("unrecognized-owner\n")
        result = self.run_helper("APPLY_PENDING=1\ncleanup\nAPPLY_PENDING=0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((module / "disable").exists(), "Never modify an unowned module")

    def test_failed_replacement_restores_exact_previous_module_and_configuration(self):
        module = self.directory / "module"
        rollback = self.base / "apply-rollback"
        injected = self.directory / "metadata-must-not-execute"
        old_config = (
            b"enabled=1\nquiet=1\nvolume=1\ngate=1\neq=off\nprecision=1\n"
            + f"literal=$(touch {shlex.quote(str(injected))})\n".encode()
        )
        old_files = {"owner": b"dmg_audio_fix_v1\n", "old/policy.xml": b"old quiet policy\x00\xff"}
        phases = {
            "before replacing": "",
            "after saving previous module": 'mv "$MODULE" "$ROLLBACK/module"\n',
            "after publishing candidate": '''
mv "$MODULE" "$ROLLBACK/module"
mkdir "$MODULE"
printf '%s\\n' "$OWNER" > "$MODULE/owner"
printf 'candidate' > "$MODULE/new-policy"
touch "$MODULE/disable"
''',
        }
        for phase, transition in phases.items():
            for config_present in (True, False):
                with self.subTest(phase=phase, config_present=config_present):
                    shutil.rmtree(module, ignore_errors=True)
                    shutil.rmtree(rollback, ignore_errors=True)
                    for name, contents in old_files.items():
                        destination = module / name
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(contents)
                    config = self.state / "config"
                    config.unlink(missing_ok=True)
                    if config_present:
                        config.write_bytes(old_config)
                    restarted = self.state / "daemon-restarted"
                    media_calls = self.state / "media-called"
                    restarted.unlink(missing_ok=True)
                    media_calls.unlink(missing_ok=True)
                    body = r'''
start_daemon() { touch "$STATE/daemon-restarted"; }
cmd() { printf '%s\n' "$*" >> "$STATE/media-called"; return 99; }
begin_apply_transaction
printf 'enabled=0\nquiet=0\ncandidate=value\n' > "$STATE/config"
''' + transition + "\ncleanup\nAPPLY_PENDING=0\n"
                    result = self.run_helper(body)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    restored_files = {
                        path.relative_to(module).as_posix(): path.read_bytes()
                        for path in module.rglob("*") if path.is_file()
                    }
                    self.assertEqual(restored_files, old_files)
                    if config_present:
                        self.assertEqual(config.read_bytes(), old_config)
                    else:
                        self.assertFalse(config.exists(), "Previously absent config must remain absent")
                    self.assertEqual(restarted.exists(), config_present)
                    self.assertFalse(media_calls.exists(), "Restoring the old profile must not alter live gain")
                    self.assertFalse(injected.exists(), "Saved configuration is literal data, never shell code")
                    self.assertFalse(rollback.exists(), "A completed rollback should leave no stale transaction")
                    self.assertIn("recovery=", result.stdout)

    def test_apply_killed_before_its_trap_is_undone_by_the_next_apply(self):
        # SIGKILL or power loss skips the EXIT trap. The leftover transaction is undone
        # under the next Apply's lock by the same recovery the trap runs.
        module = self.directory / "module"
        rollback = self.base / "apply-rollback"
        old_files = {"owner": b"dmg_audio_fix_v1\n", "old/policy.xml": b"old policy"}
        old_config = b"enabled=0\nquiet=1\nvolume=1\ngate=1\neq=off\n"
        for phase, transition in {
            "before replacing": "",
            "after saving previous module": 'mv "$MODULE" "$ROLLBACK/module"\n',
        }.items():
            with self.subTest(phase=phase):
                shutil.rmtree(module, ignore_errors=True)
                shutil.rmtree(rollback, ignore_errors=True)
                for name, contents in old_files.items():
                    (module / name).parent.mkdir(parents=True, exist_ok=True)
                    (module / name).write_bytes(contents)
                (self.state / "config").write_bytes(old_config)
                killed = self.run_helper("begin_apply_transaction\nprintf 'candidate=1\\n' > \"$STATE/config\"\n"
                                         + transition + "APPLY_PENDING=0\n")
                self.assertEqual(killed.returncode, 0, killed.stderr)
                self.assertTrue((rollback / "owner").exists(), "the killed Apply left its transaction")
                result = self.run_helper("start_daemon() { :; }\nrecover_apply\n")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(rollback.exists())
                self.assertEqual({p.relative_to(module).as_posix(): p.read_bytes()
                                  for p in module.rglob("*") if p.is_file()}, old_files)
                self.assertEqual((self.state / "config").read_bytes(), old_config)

    def test_apply_recovers_leftovers_under_its_lock(self):
        source = (PAYLOAD / "dmgaudio.sh").read_text()
        apply = source.split("    apply)\n", 1)[1].split("\n        ;;", 1)[0]
        lock = apply.index("prepare_state")
        recover = apply.index('if is_owned "$ROLLBACK"; then\n            RECOVERING_AT_APPLY=1; recover_apply; RECOVERING_AT_APPLY=0')
        partial = apply.index('rm -rf "$STATE/original.new"')
        self.assertLess(lock, recover)
        self.assertLess(recover, partial)
        self.assertLess(partial, apply.index("begin_apply_transaction"))
        self.assertIn("fail 'A previous apply transaction needs review'", apply[recover:partial])
        cleanup = source.split("cleanup() {\n", 1)[1].split("\n}", 1)[0]
        self.assertIn('if [ "$APPLY_PENDING" = 1 ]; then recover_apply; fi', cleanup)

    def test_staging_folder_is_never_loadable_and_stale_ones_are_handled(self):
        source = (PAYLOAD / "dmgaudio.sh").read_text()
        stage = source.split("stage_module() {\n", 1)[1].split("\n}", 1)[0]
        first = stage.index('mkdir "$STAGING" && touch "$STAGING/disable" && printf')
        self.assertLess(first, stage.index("mkdir -p"))
        self.assertLess(first, stage.index("cp "))
        apply = source.split("    apply)\n", 1)[1].split("\n        ;;", 1)[0]
        sweep = apply.index("for stale_stage in /data/adb/modules/.dmg_audio_fix.stage.*; do")
        self.assertLess(apply.index("prepare_state"), sweep)
        self.assertIn('if is_owned "$stale_stage" || stage_from_old_build "$stale_stage" || [ -z "$(ls -A "$stale_stage" 2>/dev/null)" ]; then',
                      apply[sweep:])
        conflicts = source.split("conflicts() {\n", 1)[1].split("\n}", 1)[0]
        self.assertIn('for candidate in "$parent"/* "$parent"/.dmg_audio_fix.stage.*; do', conflicts)
        self.assertIn('.dmg_audio_fix.stage.*) ! is_owned "$candidate" && ! stage_from_old_build "$candidate" || continue;;', conflicts)

    def test_an_unowned_staging_folder_is_reported_as_a_conflict(self):
        source = (PAYLOAD / "dmgaudio.sh").read_text()
        function = "conflicts() {\n" + source.split("conflicts() {\n", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        parent = self.directory / "modules"
        function = function.replace("/data/adb/modules /data/adb/modules_update", shlex.quote(str(parent)))
        for name, owned in ((".dmg_audio_fix.stage.1", False), (".dmg_audio_fix.stage.2", True), (".dmg_audio_fix.stage.3", None)):
            overlay = parent / name / "system/vendor/etc/audio_policy_volumes.xml"
            overlay.parent.mkdir(parents=True)
            overlay.write_text("x")
            if owned:
                (parent / name / "owner").write_text("dmg_audio_fix_v1\n")
            if owned is None:  # left by 0.6.5, which wrote the owner file last
                (parent / name / "module.prop").write_text("id=dmg_audio_fix\nname=Ayaneo Audio Tweaks\n")
        old = "stage_from_old_build() {\n" + source.split("stage_from_old_build() {\n", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        result = self.run_helper(old + function + 'conflicts || :\nprintf "\\n"\nrm -rf '
                                 + shlex.quote(str(parent / ".dmg_audio_fix.stage.1")) + '\nconflicts && echo CLEAN\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Overlapping module: .dmg_audio_fix.stage.1", result.stdout)
        self.assertIn("CLEAN", result.stdout)

    def test_restore_clears_a_leftover_transaction_and_report_shows_skip_mount(self):
        source = (PAYLOAD / "dmgaudio.sh").read_text()
        restore = source.split("    restore)\n", 1)[1].split(";;\n", 1)[0]
        self.assertIn("restore_stock\n", restore)
        stock = source.split("restore_stock() {\n", 1)[1].split("\n}\n", 1)[0]
        self.assertLess(stock.index("restore_eq ||"), stock.index('if is_owned "$ROLLBACK"; then rm -rf "$ROLLBACK"'))
        recover = source.split("recover_apply() {\n", 1)[1].split("\n}\n", 1)[0]
        self.assertIn('if [ "${RECOVERING_AT_APPLY:-0}" != 1 ] && mixer_is_quiet', recover)
        self.assertIn('if [ -e "$MODULE/skip_mount" ]; then kv module_skip_mount 1; else kv module_skip_mount 0; fi',
                      source.split("report() {", 1)[1])

    def test_new_quiet_profile_survives_failed_apply_if_media_mute_cannot_be_verified(self):
        # Without a previous module, disabling a newly staged quiet profile
        # would schedule an 18 dB increase at reboot. Retain it if mute fails.
        result = self.run_helper(r'''
cmd() { return 1; }
begin_apply_transaction
mkdir -p "$MODULE/system/vendor/etc/audio/sku_kalama"
printf '%s\n' "$OWNER" > "$MODULE/owner"
touch "$MODULE/disable"
volume=1
gate=1
eq=off
precision=1
''' + "cp " + shlex.quote(str(CONFIG / "mixer_paths_kalama_qrd_dvt.fixed_quiet.xml"))
            + ' "$MODULE/system/vendor/etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml"\n'
            + "write_config 1 1 off 1 1 1\ncleanup\nAPPLY_PENDING=0\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        module = self.directory / "module"
        self.assertFalse((module / "disable").exists())
        self.assertEqual(
            (module / "system/vendor/etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml").read_bytes(),
            (CONFIG / "mixer_paths_kalama_qrd_dvt.fixed_quiet.xml").read_bytes(),
        )
        saved = dict(line.split("=", 1) for line in (self.state / "config").read_text().splitlines())
        self.assertEqual(saved["quiet"], "1")
        self.assertEqual(saved["enabled"], "0", "Failed apply must not keep the EQ worker managed")
        self.assertTrue((self.base / "apply-rollback" / "owner").exists())
        self.assertIn("Media mute could not be verified", result.stdout)

    def test_incomplete_existing_backup_blocks_further_changes(self):
        backup = self.state / "original"
        backup.mkdir()
        (backup / "complete").write_text("wrong-or-corrupt-owner\n")
        result = self.run_helper("backup_eq")
        self.assertNotEqual(result.returncode, 0, "A file named complete is insufficient recovery evidence")
        self.assertIn("error=Original EQ backup is incomplete or unrecognized", result.stdout)

    def test_saved_configuration_is_data_not_shell_code(self):
        marker = self.directory / "must-not-exist"
        value = "$(touch " + str(marker) + ")"
        (self.state / "config").write_text("eq=" + value + "\n")
        result = self.run_helper("cfg eq")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), value)
        self.assertFalse(marker.exists())

    def test_failed_original_value_read_never_commits_a_backup(self):
        mock = r'''
settings() {
    case "$3" in
        list) printf '%s=1\n' "$SHARE";;
        get) return 1;;
        *) return 99;;
    esac
}
backup_eq
'''
        result = self.run_helper(mock)
        self.assertNotEqual(result.returncode, 0, "An unreadable original value must block changes")
        self.assertFalse((self.state / "original/complete").exists())

    def test_failed_absence_verification_does_not_report_restore_success(self):
        backup = self.state / "original"
        backup.mkdir()
        (backup / "complete").write_text("dmg_audio_fix_v1\n")
        (backup / "share.exists").write_text("0\n")
        (backup / "sentinel.exists").write_text("0\n")
        mock = r'''
settings() {
    case "$3" in
        delete) return 0;;
        list) return 1;;
        *) return 99;;
    esac
}
restore_eq
'''
        result = self.run_helper(mock)
        self.assertNotEqual(result.returncode, 0, "Failed settings reads cannot verify absence")
        self.assertTrue((backup / "complete").exists())

    def test_restore_preserves_literal_values_and_original_key_absence(self):
        backup = self.state / "original"
        backup.mkdir()
        marker = self.directory / "must-not-exist"
        original_value = "$(touch " + str(marker) + "); literal ' value"
        (backup / "complete").write_text("dmg_audio_fix_v1\n")
        (backup / "share.exists").write_text("1\n")
        (backup / "share.value").write_text(original_value + "\n")
        (backup / "sentinel.exists").write_text("0\n")
        settings_dir = self.directory / "mock-settings"
        settings_dir.mkdir()
        (settings_dir / "share").write_text("0")
        (settings_dir / "sentinel").write_text("0")
        mock = "MOCK_SETTINGS=" + shlex.quote(str(settings_dir)) + r'''
settings() {
    case "${5:-}" in
        "$SHARE") mock_file=$MOCK_SETTINGS/share;;
        "$SENTINEL") mock_file=$MOCK_SETTINGS/sentinel;;
        *) mock_file=;;
    esac
    case "$3" in
        put) printf '%s' "$6" > "$mock_file";;
        get) if [ -f "$mock_file" ]; then cat "$mock_file"; else printf null; fi;;
        delete) rm -f "$mock_file";;
        list)
            [ ! -f "$MOCK_SETTINGS/share" ] || printf '%s=%s\n' "$SHARE" "$(cat "$MOCK_SETTINGS/share")"
            [ ! -f "$MOCK_SETTINGS/sentinel" ] || printf '%s=%s\n' "$SENTINEL" "$(cat "$MOCK_SETTINGS/sentinel")"
            return 0;;
        *) return 1;;
    esac
}
restore_eq
'''
        result = self.run_helper(mock)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((settings_dir / "share").read_text(), original_value)
        self.assertFalse((settings_dir / "sentinel").exists())
        self.assertFalse(marker.exists())
        self.assertTrue((backup / "complete").exists(), "Restore must retain recovery evidence")


if __name__ == "__main__":
    unittest.main()
