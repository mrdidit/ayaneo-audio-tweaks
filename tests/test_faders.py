import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'

HARNESS = r"""
package dev.dmgaudio.fix;
public class FadersHarness {
  public static void main(String[] args) {
    System.out.println("rest=" + String.join("/", Faders.rows(Faders.REST)));
    for (int step = -3; step < 23; step++) System.out.println("step=" + String.join("/", Faders.rows(Faders.caps(step))));
  }
}
"""


@unittest.skipUnless(shutil.which('java'), 'A JDK is required')
class FadersTests(unittest.TestCase):
    """The app's mark: the launcher icon at rest, a travelling wave while the app works."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / 'FadersHarness.java').write_text(HARNESS)
            subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(work / 'out'), str(JAVA / 'Faders.java'),
                            str(work / 'FadersHarness.java')], check=True, capture_output=True, text=True)
            lines = subprocess.run(['java', '-cp', str(work / 'out'), 'dev.dmgaudio.fix.FadersHarness'],
                                   check=True, capture_output=True, text=True).stdout.splitlines()
        cls.rest = [line[5:].split('/') for line in lines if line.startswith('rest=')][0]
        cls.steps = [line[5:].split('/') for line in lines if line.startswith('step=')]

    def test_at_rest_it_is_the_picture_in_ui_java(self):
        source = (JAVA / 'Ui.java').read_text()
        block = source[source.index('static final String[] ROWS = {'):]
        drawn = re.findall(r'"([.A-Za-z]+)"', block[:block.index('};')])
        self.assertEqual(self.rest, drawn)

    def test_every_step_is_a_whole_picture_of_five_faders(self):
        for rows in self.steps:
            self.assertEqual((len(rows), {len(row) for row in rows}), (15, {19}))
            for fader in range(5):
                middle = 1 + fader * 4
                track = ''.join(row[middle] for row in rows)
                # One cap of two rows on a track that runs the whole height, lit only towards the centre.
                self.assertRegex(track, r'^B*(OOS*B*|S*OOB*|OOB*)$', track)
                self.assertEqual(len(track), 15)
                caps = [index for index, row in enumerate(rows) if row[middle - 1:middle + 2] == 'OOO']
                self.assertEqual(len(caps), 2)
                self.assertEqual(caps[1], caps[0] + 1)
            # Nothing is drawn between the faders.
            self.assertEqual({row[3] + row[7] + row[11] + row[15] for row in rows}, {'....'})

    def test_the_caps_move_one_step_at_a_time_and_the_wave_repeats(self):
        def tops(rows):
            return [min(index for index, row in enumerate(rows) if row[1 + fader * 4] == 'O') for fader in range(5)]
        positions = [tops(rows) for rows in self.steps]
        self.assertEqual(positions[0], positions[10])
        self.assertEqual(positions[3], positions[13])
        for before, after in zip(positions, positions[1:]):
            self.assertNotEqual(before, after)
            for old, new in zip(before, after):
                self.assertLessEqual(abs(old - new), 3)
        # The faders are out of step with each other: a wave, not five caps moving as one.
        self.assertGreater(len(set(positions[5])), 2)


if __name__ == '__main__':
    unittest.main()
