"""Keep shape in the custom volume curve editor (VolumeCurve.java), run on a host JVM."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app/src/main/java/dev/dmgaudio/fix/VolumeCurve.java'


class VolumeCurveShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java'):
            raise unittest.SkipTest('A host JDK is needed')
        cls.compiled = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.compiled.cleanup)
        classes = Path(cls.compiled.name)
        harness = classes / 'ShapeHarness.java'
        harness.write_text('''package dev.dmgaudio.fix;
public final class ShapeHarness {
 public static void main(String[] a) {
  String[] p=a[0].split(",");int[] base=new int[p.length];for(int i=0;i<p.length;i++)base[i]=Integer.parseInt(p[i]);
  int[] r=VolumeCurve.reshape(base,Integer.parseInt(a[1]),Integer.parseInt(a[2]),-384);
  StringBuilder s=new StringBuilder();for(int v:r){if(s.length()>0)s.append(',');s.append(v);}System.out.print(s);
 }
}''', encoding='utf-8')
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(classes), str(SOURCE), str(harness)],
                       capture_output=True, text=True, check=True, timeout=30)
        cls.classpath = str(classes)

    def reshape(self, base, step, wanted):
        out = subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.ShapeHarness',
                              ','.join(map(str, base)), str(step), str(wanted)],
                             capture_output=True, text=True, check=True, timeout=10).stdout
        return [int(v) for v in out.split(',')]

    # The S mini curve saved on the owner's device, in quarter decibels.
    BASE = [-180, -166, -157, -142, -129, -110, -91, -70, -51, -35, -25, -22, -18, -16, -12]

    def assert_rising(self, curve):
        self.assertTrue(all(b > a for a, b in zip(curve, curve[1:])), curve)

    def test_lowering_the_top_step_scales_the_rest_and_keeps_step_one(self):
        curve = self.reshape(self.BASE, 14, -12 - 4 * 6)  # step 15 down by 6 dB
        self.assertEqual(curve[0], self.BASE[0])
        self.assertEqual(curve[14], -36)
        self.assert_rising(curve)
        span_old, span_new = -12 - -180, -36 - -180
        for old, new in zip(self.BASE[1:14], curve[1:14]):
            self.assertAlmostEqual(new - -180, (old - -180) * span_new / span_old, delta=0.5)
        # Every step above the first comes down; the drop grows towards the top.
        drops = [old - new for old, new in zip(self.BASE, curve)]
        self.assertEqual(drops[0], 0)
        self.assertTrue(all(b >= a for a, b in zip(drops, drops[1:])), drops)

    def test_a_middle_step_moves_both_sides_and_the_anchors_stay(self):
        curve = self.reshape(self.BASE, 7, -90)
        self.assertEqual((curve[0], curve[7], curve[14]), (-180, -90, -12))
        self.assert_rising(curve)

    def test_limits_leave_a_quarter_decibel_per_step(self):
        crushed = self.reshape(self.BASE, 14, -384)
        self.assertEqual(crushed, list(range(-180, -165)))
        top = self.reshape(self.BASE, 0, 0)
        self.assertEqual(top[0], -12 - 14)
        self.assert_rising(top)
        self.assertEqual(self.reshape(self.BASE, 14, 40)[14], 0)


if __name__ == '__main__':
    unittest.main()
