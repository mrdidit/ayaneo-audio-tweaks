"""Check that overlay polling skips a busy client without touching Android/root."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / '.build/sdk/platforms/android-35/android.jar'


class RouteOverlayClientTest(unittest.TestCase):
    def test_busy_poll_never_waits_or_extracts_assets(self):
        if not SDK.is_file():
            self.skipTest('Android API 35 SDK required')
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            harness = directory / 'OverlayClientCheck.java'
            harness.write_text('''package dev.dmgaudio.fix;
import java.lang.reflect.Field;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.locks.ReentrantLock;
import sun.misc.Unsafe;
public final class OverlayClientCheck {
    public static void main(String[] args) throws Exception {
        Field singleton = Unsafe.class.getDeclaredField("theUnsafe");
        singleton.setAccessible(true);
        // Null context ensures an attempted extraction/command fails this test.
        RootClient client = (RootClient)((Unsafe)singleton.get(null)).allocateInstance(RootClient.class);
        Field field = RootClient.class.getDeclaredField("COMMAND_LOCK");
        field.setAccessible(true);
        ReentrantLock lock = (ReentrantLock)field.get(null);
        CountDownLatch acquired = new CountDownLatch(1), release = new CountDownLatch(1);
        Thread owner = new Thread(() -> {
            lock.lock();
            try { acquired.countDown(); release.await(); }
            catch (InterruptedException error) { throw new AssertionError(error); }
            finally { lock.unlock(); }
        });
        owner.start(); acquired.await();
        try {
            long started = System.nanoTime();
            RootClient.Result result = client.inspectRouteOverlay();
            if (System.nanoTime() - started > 250000000L) throw new AssertionError("Poll waited");
            if (!result.output.contains("operation_busy=1") || result.timedOut)
                throw new AssertionError("Missing busy result");
            String[] files = RootClient.assetsForCommand("system_eq.sh", "monitor");
            if (files == null || files.length != 5) throw new AssertionError("Full payload extracted");
            for (String file : files) if (file.endsWith(".acdb") || file.startsWith("config/"))
                throw new AssertionError("Calibration staged by monitor");
        } finally { release.countDown(); owner.join(); }
    }
}''')
            compile_result = subprocess.run(['java', 'com.sun.tools.javac.Main', '-cp', str(SDK),
                '-d', str(directory), str(ROOT / 'app/src/main/java/dev/dmgaudio/fix/RootClient.java'),
                str(harness)], capture_output=True, text=True, timeout=30)
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            result = subprocess.run(['java', '-cp', os.pathsep.join([str(directory), str(SDK)]),
                'dev.dmgaudio.fix.OverlayClientCheck'], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
