import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app/src/main/java/dev/dmgaudio/fix/Tune.java'

HARNESS = r"""
package dev.dmgaudio.fix;
public class TuneHarness {
  static void fft(double[] re, double[] im) {
    int n = re.length;
    for (int i = 1, j = 0; i < n; i++) {
      int bit = n >> 1;
      for (; (j & bit) != 0; bit >>= 1) j ^= bit;
      j ^= bit;
      if (i < j) { double t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
    }
    for (int len = 2; len <= n; len <<= 1) {
      double wr = Math.cos(-2 * Math.PI / len), wi = Math.sin(-2 * Math.PI / len);
      for (int i = 0; i < n; i += len) {
        double cr = 1, ci = 0;
        for (int k = 0; k < len / 2; k++) {
          int a = i + k, b = a + len / 2;
          double xr = re[b] * cr - im[b] * ci, xi = re[b] * ci + im[b] * cr;
          re[b] = re[a] - xr; im[b] = im[a] - xi; re[a] += xr; im[a] += xi;
          double nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr;
        }
      }
    }
  }
  public static void main(String[] args) {
    short[] s = Tune.render(), again = Tune.render();
    int frames = s.length / 2;
    double peak = 0, power = 0, mean = 0;
    for (short v : s) { peak = Math.max(peak, Math.abs(v / 32768.0)); power += (v / 32768.0) * (v / 32768.0); mean += v / 32768.0; }
    System.out.println("frames=" + frames);
    System.out.println("declared=" + Tune.FRAMES);
    System.out.println("same=" + java.util.Arrays.equals(s, again));
    System.out.println("peak=" + peak);
    System.out.println("rms_db=" + 10 * Math.log10(power / s.length));
    System.out.println("dc=" + Math.abs(mean / s.length));
    short[] media = Tune.louder(s, Tune.MEDIA_GAIN_DB);
    double mediaPeak = 0, mediaPower = 0;
    for (short v : media) { mediaPeak = Math.max(mediaPeak, Math.abs(v / 32768.0)); mediaPower += (v / 32768.0) * (v / 32768.0); }
    System.out.println("media_peak=" + mediaPeak);
    System.out.println("media_gain_db=" + (10 * Math.log10(mediaPower / media.length) - 10 * Math.log10(power / s.length)));
    System.out.println("media_untouched=" + java.util.Arrays.equals(s, again));
    System.out.println("clamped=" + Tune.louder(new short[] {32000, -32000, 100}, 6)[0] + "," + Tune.louder(new short[] {32000, -32000, 100}, 6)[1]);
    System.out.println("seam=" + Math.max(Math.abs(s[0] - s[s.length - 2]), Math.abs(s[1] - s[s.length - 1])) / 32768.0);
    int n = 1 << 20;
    double[] re = new double[n], im = new double[n];
    for (int i = 0; i < frames; i++) re[i] = (s[2 * i] + s[2 * i + 1]) / 65536.0;
    fft(re, im);
    // One band around each fader of the ten-band equaliser.
    double[] centre = {31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000};
    double[] energy = new double[10];
    double total = 0;
    for (int k = 1; k < n / 2; k++) {
      double f = k * 48000.0 / n, p = re[k] * re[k] + im[k] * im[k];
      total += p;
      for (int b = 0; b < 10; b++) if (f >= centre[b] / Math.sqrt(2) && f < centre[b] * Math.sqrt(2)) energy[b] += p;
    }
    for (int b = 0; b < 10; b++) System.out.println("band" + b + "=" + 10 * Math.log10(energy[b] / total));
  }
}
"""


@unittest.skipUnless(shutil.which('java'), 'A JDK is required')
class TuneTests(unittest.TestCase):
    """The sample music is made from numbers; these pin what it must give the equaliser to work on."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        work = Path(cls.tmp.name)
        (work / 'TuneHarness.java').write_text(HARNESS)
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(work / 'out'), str(SOURCE),
                        str(work / 'TuneHarness.java')], check=True, capture_output=True, text=True)
        output = subprocess.run(['java', '-cp', str(work / 'out'), 'dev.dmgaudio.fix.TuneHarness'],
                                check=True, capture_output=True, text=True).stdout
        cls.found = dict(line.split('=', 1) for line in output.splitlines())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def number(self, key):
        return float(self.found[key])

    def test_it_is_plain_java(self):
        self.assertNotIn('import android', SOURCE.read_text())

    def test_one_loop_of_a_known_length_and_always_the_same(self):
        self.assertEqual(self.found['frames'], self.found['declared'])
        self.assertEqual(self.found['same'], 'true')
        self.assertTrue(12 <= self.number('frames') / 48000 <= 30)

    def test_it_leaves_room_for_boosts_and_is_not_faint(self):
        # A +6 dB fader on a full-scale signal clips; the tune stays about 5 dB under full scale.
        self.assertLessEqual(self.number('peak'), 0.57)
        self.assertGreaterEqual(self.number('peak'), 0.5)
        self.assertGreater(self.number('rms_db'), -22)
        self.assertLess(self.number('dc'), 0.005)

    def test_the_media_copy_is_4_db_louder_and_still_under_full_scale(self):
        # The DMG's factory tuning plays the Media path about 10 dB below the others; 4 dB are given back.
        self.assertAlmostEqual(self.number('media_gain_db'), 4.0, places=2)
        self.assertLess(self.number('media_peak'), 0.9)
        self.assertGreater(self.number('media_peak'), 0.87)
        self.assertEqual(self.found['media_untouched'], 'true')
        self.assertEqual(self.found['clamped'], '32767,-32767')

    def test_the_loop_point_does_not_click(self):
        self.assertLess(self.number('seam'), 0.05)

    def test_bass_is_present(self):
        # The user asked for music where the bass is there, not only mids and highs.
        self.assertGreater(self.number('band1'), -9)   # 63 Hz
        self.assertGreater(self.number('band2'), -9)   # 125 Hz

    def test_every_fader_has_something_to_work_on(self):
        for band in range(10):
            with self.subTest(band=band):
                self.assertGreater(self.number('band' + str(band)), -32)


if __name__ == '__main__':
    unittest.main()
