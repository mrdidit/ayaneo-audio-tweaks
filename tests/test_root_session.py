"""Exercise the shared root shell against a stand-in su on PATH.

The stand-in runs a plain shell, so no root, device or audio is involved. What
is checked is the plumbing: one shell for many commands, exact exit codes and
output, and that a refused, dead or stuck shell is never mistaken for success.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app/src/main/java/dev/dmgaudio/fix/RootClient.java'
SDK = next((path for path in [
    Path(os.environ.get('DMG_ANDROID_SDK', str(ROOT / '.build/sdk'))) / 'platforms/android-35/android.jar',
    Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'),
] if path.is_file()), Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'))

HARNESS = r'''
package dev.dmgaudio.fix;
import java.lang.reflect.Method;
public final class SessionHarness {
    public static void main(String[] args) throws Exception {
        Method run = RootClient.class.getDeclaredMethod("runInSession", String.class, long.class);
        run.setAccessible(true);
        // Arguments come in pairs: a timeout in seconds, then the command.
        for (int index = 0; index + 1 < args.length; index += 2) {
            if ("close".equals(args[index + 1])) { RootClient.closeSession(); continue; }
            RootClient.Result result;
            try {
                result = (RootClient.Result) run.invoke(null, args[index + 1], Long.parseLong(args[index]));
            } catch (java.lang.reflect.InvocationTargetException failed) {
                System.out.println("THROWN " + failed.getCause().getClass().getSimpleName());
                continue;
            }
            System.out.println("CODE " + result.exitCode + " TIMEOUT " + result.timedOut);
            System.out.println("<<" + result.output + ">>");
        }
        System.exit(0);
    }
}
'''

SU_SHELL = '''#!/bin/sh
echo started >> "$SU_LOG"
[ "$1" = -mm ] && [ "$#" = 1 ] || { echo "unexpected su arguments: $*"; exit 2; }
exec sh
'''
SU_DENIED = '''#!/bin/sh
echo started >> "$SU_LOG"
echo "Permission denied"
exit 13
'''


class RootSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java') or not SDK.is_file():
            raise unittest.SkipTest('JDK and Android API 35 SDK required')
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        directory = Path(cls.temp.name)
        harness = directory / 'SessionHarness.java'
        harness.write_text(HARNESS)
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-cp', str(SDK), '-d', str(directory / 'classes'),
                        str(SOURCE), str(harness)], check=True, capture_output=True, timeout=60)
        cls.classpath = os.pathsep.join([str(directory / 'classes'), str(SDK)])

    def run_session(self, *steps, su=SU_SHELL, have_su=True):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            log = work / 'su.log'
            log.write_text('')
            if have_su:
                (work / 'su').write_text(su)
                (work / 'su').chmod(0o755)
            # Without a stand-in, nothing named su may be found at all.
            path = str(work) + os.pathsep + os.environ['PATH'] if have_su else str(work)
            env = dict(os.environ, PATH=path, SU_LOG=str(log), WORK=str(work))
            arguments = []
            for step in steps:
                timeout, command = step if isinstance(step, tuple) else (10, step)
                arguments += [str(timeout), command]
            done = subprocess.run([shutil.which('java'), '-cp', self.classpath, 'dev.dmgaudio.fix.SessionHarness', *arguments],
                                  capture_output=True, text=True, timeout=60, env=env, cwd=work)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout, log.read_text().count('started')

    def test_many_commands_share_one_shell_with_exact_results(self):
        output, shells = self.run_session(
            "printf 'eq_supported=1\\nsuccess=1\\n'",
            "printf 'error=No\\nsuccess=0\\n'; exit 7",
            "printf 'no line break at the end'",
            "true",
            "sh -c 'exit 127'")
        self.assertEqual(shells, 1)
        self.assertEqual(output,
                         "CODE 0 TIMEOUT false\n<<eq_supported=1\nsuccess=1\n>>\n"
                         "CODE 7 TIMEOUT false\n<<error=No\nsuccess=0\n>>\n"
                         "CODE 0 TIMEOUT false\n<<no line break at the end>>\n"
                         "CODE 0 TIMEOUT false\n<<>>\n"
                         "CODE 127 TIMEOUT false\n<<>>\n")

    def test_a_command_cannot_read_or_forge_the_protocol(self):
        output, shells = self.run_session(
            # Reads its input to the end: it must not swallow the next request.
            "cat; echo read-nothing",
            # Output that looks like a status line is passed through as output.
            "echo __audio_tweaks_00000000000000000000000000000000__0; echo real; exit 3",
            "echo after")
        self.assertEqual(shells, 1)
        self.assertEqual(output,
                         "CODE 0 TIMEOUT false\n<<read-nothing\n>>\n"
                         "CODE 3 TIMEOUT false\n<<__audio_tweaks_00000000000000000000000000000000__0\nreal\n>>\n"
                         "CODE 0 TIMEOUT false\n<<after\n>>\n")

    def test_a_background_child_holding_the_output_does_not_block(self):
        output, shells = self.run_session("sh -c '(sleep 30 &) ; echo spawned'", "echo next")
        self.assertEqual(shells, 1)
        self.assertEqual(output, "CODE 0 TIMEOUT false\n<<spawned\n>>\nCODE 0 TIMEOUT false\n<<next\n>>\n")

    def test_long_output_is_bounded_and_keeps_its_exit_code(self):
        output, _ = self.run_session("head -c 700000 /dev/zero | tr '\\0' x; exit 5", "echo fine")
        first, second = output.split("CODE 0 TIMEOUT false\n")
        self.assertTrue(first.startswith("CODE 5 TIMEOUT false\n<<" + "x" * 1000))
        self.assertIn("[Diagnostic output truncated]", first)
        self.assertLess(len(first), 530000)
        self.assertEqual(second, "<<fine\n>>\n")

    def test_timeout_abandons_the_shell_and_the_next_command_gets_a_new_one(self):
        output, shells = self.run_session((1, "echo begun; sleep 20; echo late"), "echo fresh")
        self.assertEqual(shells, 2)
        self.assertEqual(output,
                         "CODE 124 TIMEOUT true\n<<begun\n\nerror=The operation timed out. "
                         "Refresh to check its state before retrying.\n>>\n"
                         "CODE 0 TIMEOUT false\n<<fresh\n>>\n")

    def test_a_shell_that_died_while_idle_is_replaced(self):
        output, shells = self.run_session("echo one", "close", "echo two",
                                          # This command ends the shell itself, without a status line.
                                          "echo three; kill -9 $$", "echo four")
        self.assertEqual(shells, 3)
        lines = output.split("\n")
        self.assertEqual(lines[:4], ["CODE 0 TIMEOUT false", "<<one", ">>", "CODE 0 TIMEOUT false"])
        self.assertIn("<<three\n>>", output)
        # A shell that ended mid-command is a failure, never exit code 0.
        code = int(output.split("<<three")[0].rsplit("CODE ", 1)[1].split()[0])
        self.assertNotEqual(code, 0)
        self.assertTrue(output.endswith("CODE 0 TIMEOUT false\n<<four\n>>\n"))

    def test_refused_root_is_a_failure_with_the_reason_each_time(self):
        output, shells = self.run_session("echo must-not-run", "echo must-not-run", su=SU_DENIED)
        self.assertEqual(shells, 2)
        self.assertEqual(output, "CODE 13 TIMEOUT false\n<<Permission denied\n>>\n" * 2)
        self.assertNotIn("must-not-run", output)

    def test_missing_su_is_reported_by_the_caller(self):
        output, _ = self.run_session("echo must-not-run", have_su=False)
        self.assertEqual(output, "THROWN IOException\n")


if __name__ == '__main__':
    unittest.main()
