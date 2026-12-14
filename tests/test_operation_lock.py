"""An operation lock left behind by a restart or a killed step; no ADB or Android commands run."""
import os
import subprocess
import sys
import time
import unittest

import test_expander_backend as backend


TAKE = 'if try_operation_lock; then kv taken 1; else kv taken 0; kv busy "$OPERATION_LOCK_BUSY"; fi; release_lock'


def uptime():
    with open('/proc/uptime') as source:
        return float(source.read().split()[0])


def dead_pid():
    process = subprocess.Popen(['true'])
    process.wait()
    return process.pid


class StaleLockTests(unittest.TestCase):
    setUp = backend.ExpanderBackendTests.setUp
    run_backend = backend.ExpanderBackendTests.run_backend

    def make_lock(self, age_seconds, pid=''):
        lock = self.base / 'operation.lock'
        lock.mkdir(parents=True, exist_ok=True)
        (lock / 'pid').write_text(f'{pid}\n' if pid != '' else '')
        made = time.time() - age_seconds
        os.utime(lock, (made, made))
        return lock

    def test_empty_lock_from_before_boot_is_stale(self):
        with open('/proc/uptime') as uptime:
            up = float(uptime.read().split()[0])
        self.make_lock(up + 120)
        result = self.run_backend('try_operation_lock && kv taken 1; release_lock')
        self.assertIn('taken=1', result.stdout, result.stdout + result.stderr)
        self.assertFalse((self.base / 'operation.lock').exists())

    def test_empty_lock_from_this_boot_still_needs_review(self):
        self.make_lock(1)
        result = self.run_backend('if try_operation_lock; then kv taken 1; else kv taken 0; kv busy "$OPERATION_LOCK_BUSY"; fi')
        self.assertIn('taken=0', result.stdout, result.stdout + result.stderr)
        self.assertIn('busy=0', result.stdout)
        self.assertTrue((self.base / 'operation.lock').exists())


    def test_any_lock_from_before_boot_is_stale_even_when_its_number_is_alive_now(self):
        # After a restart the number can belong to any other process; this test's own is alive.
        for pid in (os.getpid(), dead_pid(), 'junk'):
            with self.subTest(pid=pid):
                self.make_lock(uptime() + 120, pid)
                result = self.run_backend(TAKE)
                self.assertIn('taken=1', result.stdout, result.stdout + result.stderr)
                self.assertFalse((self.base / 'operation.lock').exists())

    def test_lock_dated_before_boot_whose_owner_is_this_apps_script_stays(self):
        # The clock moved after the step began: its own running script still owns the lock.
        owner = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', '/x/dmgaudio.sh', 'daemon'])
        try:
            self.make_lock(uptime() + 120, owner.pid)
            result = self.run_backend(TAKE)
            self.assertIn('taken=0', result.stdout, result.stdout + result.stderr)
            self.assertIn('busy=1', result.stdout)
            self.assertTrue((self.base / 'operation.lock/pid').exists())
        finally:
            owner.kill()
            owner.wait()

    def test_lock_of_a_running_step_from_this_boot_is_busy(self):
        self.make_lock(1, os.getpid())
        result = self.run_backend(TAKE)
        self.assertIn('taken=0', result.stdout, result.stdout + result.stderr)
        self.assertIn('busy=1', result.stdout)
        self.assertEqual((self.base / 'operation.lock/pid').read_text(), f'{os.getpid()}\n')

    def test_lock_of_a_dead_step_from_this_boot_is_taken_over(self):
        self.make_lock(1, dead_pid())
        result = self.run_backend(TAKE)
        self.assertIn('taken=1', result.stdout, result.stdout + result.stderr)
        self.assertFalse((self.base / 'operation.lock').exists())

    def test_a_cut_off_lock_tells_the_user_to_restart(self):
        self.make_lock(1)
        result = self.run_backend('prepare_state')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Restart the device, then try again', result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
