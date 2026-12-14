"""Offline EQ worker, startup repair and configuration migration regressions."""
import os
import shlex
import unittest

import test_expander_backend as existing


class EqBackendTests(unittest.TestCase):
    setUp = existing.ExpanderBackendTests.setUp
    run_backend = existing.ExpanderBackendTests.run_backend
    own_module = existing.ExpanderBackendTests.own_module
    apply_mocked = existing.ExpanderBackendTests.apply_mocked

    SETTINGS_MOCK = r'''
settings() {
    case "${5:-}" in
        "$SHARE") mock_file=$STATE/mock-share;;
        "$SENTINEL") mock_file=$STATE/mock-sentinel;;
        *) mock_file=;;
    esac
    case "$3" in
        put) printf '%s=%s\n' "$5" "$6" >> "$STATE/setting-writes"; printf '%s' "$6" > "$mock_file";;
        get) if [ -f "$mock_file" ]; then cat "$mock_file"; else printf null; fi;;
        delete) rm -f "$mock_file";;
        list)
            printf 'unrelated=1\n'
            [ ! -f "$STATE/mock-share" ] || printf '%s=%s\n' "$SHARE" "$(cat "$STATE/mock-share")"
            [ ! -f "$STATE/mock-sentinel" ] || printf '%s=%s\n' "$SENTINEL" "$(cat "$STATE/mock-sentinel")"
            return 0;;
        *) return 1;;
    esac
}
gamewindow_compatible() { return 0; }
sleep() { printf '%s\n' "$1" >> "$STATE/sleeps"; }
'''

    APPLY_MOCK = r'''
is_root() { return 0; }
has_magisk() { return 0; }
support_check() { return 0; }
validate_payload() { return 0; }
prepare_state() { return 0; }
backup_eq() { return 0; }
start_daemon() { printf '%s\n' "$(cfg eq):$(cfg eq_periodic)" > "$STATE/restarted-mode"; }
report() { return 0; }
'''

    def mock_settings(self, *, share="0", sentinel=None):
        for label, value in (("share", share), ("sentinel", sentinel)):
            path = self.state / ("mock-" + label)
            path.unlink(missing_ok=True)
            if value is not None:
                path.write_text(value)
        for name in ("setting-writes", "sleeps", "presence-index", "eq.checked"):
            (self.state / name).unlink(missing_ok=True)

    def presence_sequence(self, values):
        (self.state / "presence-sequence").write_text("\n".join(values) + "\n")
        return r'''
eq_presence() {
    index=$(read_value "$STATE/presence-index"); index=${index:-0}; index=$((index+1))
    printf '%s' "$index" > "$STATE/presence-index"
    value=$(sed -n "${index}p" "$STATE/presence-sequence")
    if [ -n "$value" ]; then printf '%s' "$value"; else tail -n 1 "$STATE/presence-sequence"; fi
}
'''

    def configure(self, *, periodic=None, mode="off"):
        module = self.own_module()
        (module / "disable").unlink(missing_ok=True)
        config = f"enabled=1\neq={mode}\n"
        if periodic is not None:
            config += f"eq_periodic={periodic}\n"
        (self.state / "config").write_text(config)

    def run_worker(self, extra=""):
        return self.run_backend(r'''
is_root() { return 0; }
getprop() { printf '1\n'; }
support_check() { return 0; }
enforce_eq() { printf '%s\n' "$1" >> "$STATE/checks"; }
sleep() { printf '%s\n' "$1" >> "$STATE/sleeps"; touch "$MODULE/disable"; }
''' + extra + "\ndaemon_run\n")

    def checks(self):
        path = self.state / "checks"
        return path.read_text().splitlines() if path.exists() else []

    def test_legacy_and_explicit_once_worker_checks_once_and_exits_without_sleep(self):
        for periodic in (None, 0):
            with self.subTest(periodic=periodic):
                self.configure(periodic=periodic)
                (self.state / "eq.checked").unlink(missing_ok=True)
                (self.state / "checks").unlink(missing_ok=True)
                result = self.run_worker()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.checks(), ["off"])
                self.assertEqual((self.state / "eq.checked").read_text(), "test-boot:off\n")
                self.assertFalse((self.state / "sleeps").exists())
                self.assertFalse((self.state / "daemon.pid").exists())
                self.assertFalse((self.base / "operation.lock").exists())

    def test_duplicate_service_does_not_recheck_until_next_boot_or_mode_change(self):
        self.configure()
        self.assertEqual(self.run_worker().returncode, 0)
        self.assertEqual(self.run_worker().returncode, 0)
        self.assertEqual(self.checks(), ["off"])
        self.assertEqual(self.run_worker("boot_id() { printf 'next-boot'; }").returncode, 0)
        self.assertEqual(self.checks(), ["off", "off"])
        self.configure(mode="aya")
        self.assertEqual(self.run_worker("boot_id() { printf 'next-boot'; }").returncode, 0)
        self.assertEqual(self.checks(), ["off", "off", "aya"])

    def test_boot_wait_finishes_before_the_only_check(self):
        self.configure()
        result = self.run_worker(r'''
getprop() { if [ -f "$STATE/ready" ]; then printf 1; else printf 0; fi; }
sleep() { printf '%s\n' "$1" >> "$STATE/sleeps"; touch "$STATE/ready"; }
enforce_eq() { [ -f "$STATE/ready" ] || return 1; printf '%s\n' "$1" >> "$STATE/checks"; }
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.checks(), ["off"])
        self.assertEqual((self.state / "sleeps").read_text(), "2\n")

    def test_periodic_worker_skips_apply_duplicate_then_checks_every_15_seconds(self):
        self.configure(periodic=1)
        (self.state / "eq.checked").write_text("test-boot:off\n")
        result = self.run_worker(r'''
sleep() {
    printf '%s\n' "$1" >> "$STATE/sleeps"
    [ "$(wc -l < "$STATE/sleeps")" -lt 3 ] || touch "$MODULE/disable"
}
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.checks(), ["off", "off"])
        self.assertEqual((self.state / "sleeps").read_text(), "15\n15\n15\n")

    def test_once_failure_does_not_record_success_and_releases_all_locks(self):
        self.configure()
        result = self.run_worker('enforce_eq() { return 1; }')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertFalse((self.state / "eq.checked").exists())
        self.assertFalse((self.state / "daemon.lock").exists())
        self.assertFalse((self.base / "operation.lock").exists())
        self.assertFalse((self.state / "sleeps").exists())

    def test_periodic_failure_retries_without_publishing_success(self):
        self.configure(periodic=1)
        result = self.run_worker(r'''
enforce_eq() { printf failed >> "$STATE/attempts"; return 1; }
sleep() {
    printf '%s\n' "$1" >> "$STATE/sleeps"
    [ "$(wc -l < "$STATE/sleeps")" -lt 2 ] || touch "$MODULE/disable"
}
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.state / "attempts").read_text(), "failedfailed")
        self.assertFalse((self.state / "eq.checked").exists())

    def test_once_worker_waits_for_busy_operation_lock_and_checks_after_release(self):
        self.configure()
        lock = self.base / "operation.lock"
        lock.mkdir()
        (lock / "pid").write_text(str(os.getpid()) + "\n")
        result = self.run_worker(r'''
sleep() { rm "$BASE/operation.lock/pid"; rmdir "$BASE/operation.lock"; }
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.checks(), ["off"])

    def test_disabled_module_does_not_check(self):
        self.configure()
        (self.directory / "module/disable").touch()
        result = self.run_worker()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.checks(), [])

    def test_stop_clears_success_even_with_no_worker_pid(self):
        self.configure()
        (self.state / "eq.checked").write_text("test-boot:off\n")
        result = self.run_backend("stop_daemon")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.state / "eq.checked").exists())

    def test_protocol_preserves_legacy_choice_and_tenth_argument_changes_it(self):
        legacy = ["apply", "1", "1", "off"]
        full = [*legacy, "1", "0", "1", "0", "1"]
        for before, args, expected in (
            (None, legacy, "0"),
            (None, full, "0"),
            ("eq_periodic=1\n", legacy, "1"),
            ("eq_periodic=1\n", full, "1"),
            (None, [*full, "1"], "1"),
            ("eq_periodic=1\n", [*full, "0"], "0"),
        ):
            with self.subTest(before=before, args=args):
                config = self.state / "config"
                config.unlink(missing_ok=True)
                if before is not None:
                    config.write_text(before)
                result = self.apply_mocked(args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                saved = dict(line.split("=", 1) for line in config.read_text().splitlines())
                self.assertEqual(saved["eq_periodic"], expected)
                self.assertEqual((self.state / "eq.checked").read_text(), "test-boot:off\n")
                if len(args) >= 9:
                    self.assertEqual([saved[k] for k in ("expander_ll", "expander_ull", "expander_media")], ["1", "0", "1"])

    def test_invalid_periodic_arg_is_rejected_before_staging(self):
        original = "eq_periodic=0\nexpander_ll=1\n"
        for invalid in ("2", "", "$(touch forbidden)"):
            with self.subTest(invalid=invalid):
                (self.state / "config").write_text(original)
                result = self.apply_mocked(["apply", "1", "1", "off", "1", "0", "0", "0", "0", invalid])
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("stage=", result.stdout)
                self.assertEqual((self.state / "config").read_text(), original)
                self.assertFalse((self.directory / "forbidden").exists())

    def test_failed_apply_restores_periodic_choice_and_invalidates_prior_check(self):
        for failure in ("partial-enforcement", "after-verification"):
            with self.subTest(failure=failure):
                self.configure(periodic=1, mode="aya")
                self.mock_settings(share="1", sentinel=None)
                original = (self.state / "config").read_bytes()
                (self.directory / "module/saved").write_bytes(b"prior module")
                (self.state / "eq.checked").write_text("test-boot:aya\n")
                failure_mock = (
                    'enforce_eq() { put_setting "$SENTINEL" 0; put_setting "$SHARE" 0; return 1; }\n'
                    if failure == "partial-enforcement" else r'''
eq_presence() { printf off; }
original_write_config=$(declare -f write_config)
eval "${original_write_config/write_config (/original_write_config (}"
write_config() { [ "$4" != 1 ] || return 1; original_write_config "$@"; }
''')
                result = self.run_backend("PAYLOAD=" + shlex.quote(str(existing.PAYLOAD)) + "\n"
                    + self.SETTINGS_MOCK + self.APPLY_MOCK + failure_mock, dispatcher=True,
                    arguments=["apply", "0", "0", "off", "0", "0", "0", "0", "0", "0"])
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual((self.state / "config").read_bytes(), original)
                self.assertEqual((self.directory / "module/saved").read_bytes(), b"prior module")
                self.assertEqual((self.state / "restarted-mode").read_text(), "aya:1\n")
                self.assertEqual((self.state / "mock-share").read_text(), "1")
                self.assertFalse((self.state / "mock-sentinel").exists())
                self.assertFalse((self.state / "eq.checked").exists())
                self.assertFalse((self.base / "apply-rollback").exists())

    def test_apply_opens_its_transaction_before_stopping_the_worker(self):
        mocks = "PAYLOAD=" + shlex.quote(str(existing.PAYLOAD)) + "\n" + self.SETTINGS_MOCK + self.APPLY_MOCK
        arguments = ["apply", "0", "0", "off", "0", "0", "0", "0", "0", "0"]
        # The transaction cannot be opened: the worker was never stopped, so nothing has to restart it.
        self.configure(periodic=1, mode="aya")
        self.mock_settings(share="1", sentinel=None)
        original = (self.state / "config").read_bytes()
        result = self.run_backend(mocks + r'''
begin_apply_transaction() { fail 'Cannot create apply rollback state'; }
stop_daemon() { touch "$STATE/worker-stopped"; }
''', dispatcher=True, arguments=arguments)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Cannot create apply rollback state", result.stdout)
        self.assertFalse((self.state / "worker-stopped").exists())
        self.assertEqual((self.state / "config").read_bytes(), original)
        # The worker cannot be stopped: the open transaction is undone and the worker started again.
        result = self.run_backend(mocks + r'''
stop_daemon() { fail 'Previous EQ worker has not stopped'; }
''', dispatcher=True, arguments=arguments)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Previous EQ worker has not stopped", result.stdout)
        self.assertEqual((self.state / "config").read_bytes(), original)
        self.assertEqual((self.state / "restarted-mode").read_text(), "aya:1\n")
        self.assertFalse((self.base / "apply-rollback").exists())

    def test_apply_flushes_its_files_before_the_module_is_enabled(self):
        self.configure(periodic=0, mode="off")
        self.mock_settings(share="0", sentinel="0")
        result = self.run_backend("PAYLOAD=" + shlex.quote(str(existing.PAYLOAD)) + "\n"
            + self.SETTINGS_MOCK + self.APPLY_MOCK + r'''
eq_presence() { printf off; }
sync() { if [ -f "$MODULE/disable" ]; then echo staged; else echo enabled; fi >> "$STATE/flushes"; }
''', dispatcher=True, arguments=["apply", "0", "0", "off", "0", "0", "0", "0", "0", "0"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.state / "flushes").read_text().split(), ["staged", "enabled"])

    def test_success_marker_failure_does_not_undo_verified_committed_apply(self):
        self.configure(periodic=1, mode="aya")
        self.mock_settings(share="1", sentinel=None)
        result = self.run_backend("PAYLOAD=" + shlex.quote(str(existing.PAYLOAD)) + "\n"
            + self.SETTINGS_MOCK + self.APPLY_MOCK + r'''
eq_presence() { printf off; }
record_eq_check() { return 1; }
''', dispatcher=True, arguments=["apply", "0", "0", "off", "0", "0", "0", "0", "0", "0"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("success=1", result.stdout)
        self.assertIn("eq_check_note=", result.stdout)
        self.assertEqual((self.state / "mock-share").read_text(), "0")
        self.assertEqual((self.state / "mock-sentinel").read_text(), "0")
        self.assertEqual((self.state / "restarted-mode").read_text(), "off:0\n")
        self.assertFalse((self.state / "eq.checked").exists())
        self.assertFalse((self.base / "apply-rollback").exists())

    def test_startup_repair_respects_aya_enabled_choice_and_releases_hidden_effect(self):
        for mode, share, sequence, expected in (
            ("aya", "1", ["on"], ["sentinel=0"]),
            ("aya", "0", ["on", "off"], ["sentinel=0", "share=1", "share=0"]),
            ("off", "1", ["on", "off"], ["sentinel=0", "share=0"]),
            ("off", "0", ["off"], ["sentinel=0"]),
        ):
            with self.subTest(mode=mode, share=share, sequence=sequence):
                self.mock_settings(share=share)
                result = self.run_backend(self.SETTINGS_MOCK + self.presence_sequence(sequence) + "\nenforce_eq " + mode)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                writes = (self.state / "setting-writes").read_text().replace("ayaneo/setting/equalizer_enabled", "sentinel").replace("ayaneo/share/equalizer_enabled", "share")
                self.assertEqual(writes.splitlines(), expected)

    def test_boot_check_waits_for_known_absence_and_delayed_release_once(self):
        for sequence, expected_pulses in ((["unknown", "off"], 0), (["unknown", "on", "on", "off"], 1)):
            with self.subTest(sequence=sequence):
                self.configure()
                self.mock_settings()
                result = self.run_backend(self.SETTINGS_MOCK + self.presence_sequence(sequence) + r'''
is_root() { return 0; }
getprop() { printf 1; }
support_check() { return 0; }
daemon_run
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual((self.state / "eq.checked").read_text(), "test-boot:off\n")
                writes = (self.state / "setting-writes").read_text()
                self.assertEqual(writes.count("ayaneo/share/equalizer_enabled=1\n"), expected_pulses)
                self.assertEqual(int((self.state / "presence-index").read_text()), len(sequence))

    def test_persistently_unknown_or_on_never_marks_boot_check_success(self):
        for active in ("unknown", "on"):
            with self.subTest(active=active):
                self.configure()
                self.mock_settings()
                result = self.run_backend(self.SETTINGS_MOCK + self.presence_sequence([active]) + r'''
is_root() { return 0; }
getprop() { printf 1; }
support_check() { return 0; }
daemon_run
''')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertFalse((self.state / "eq.checked").exists())
                self.assertEqual((self.state / "presence-index").read_text(), "4")
                sleeps = (self.state / "sleeps").read_text().splitlines()
                self.assertEqual(sleeps.count("1"), 3)
                self.assertEqual(sleeps.count("0.3"), int(active == "on"))
                self.assertFalse((self.base / "operation.lock").exists())

    def test_presence_rejects_timeout_failure_and_truncated_dump_despite_zero_exit(self):
        complete = (existing.ROOT / "diagnostics/precision-test/retroarch-live-audioflinger.txt").read_text()
        cases = ((complete, "off"), ("DUMP TIMEOUT", "unknown"),
                 (complete + "\nDUMP TIMEOUT\n", "unknown"),
                 ("Can't find service: media.audio_flinger", "unknown"),
                 (complete.split("TimeCheck:", 1)[0], "unknown"),
                 ("Libraries loaded:\nTimeCheck:\nretired [ ]\n", "unknown"))
        for dump, expected in cases:
            with self.subTest(expected=expected, tail=dump[-45:]):
                (self.state / "flinger").write_text(dump)
                result = self.run_backend(r'''
dumpsys() { [ "$*" = '-t 1 media.audio_flinger' ] || exit 99; cat "$STATE/flinger"; }
pidof() { printf 1234; }
eq_presence
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.strip(), expected)


if __name__ == "__main__":
    unittest.main()
