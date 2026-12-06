import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'

# Prints, for each width, the period and every step of one round as rows of digits.
HARNESS = r"""
package dev.dmgaudio.fix;
public class KofiHarness {
  public static void main(String[] args) {
    for (String arg : args) {
      int width = Integer.parseInt(arg), period = KofiScene.period(width);
      System.out.println("width=" + width + " period=" + period + " height=" + KofiScene.HEIGHT);
      for (long step = -1; step <= period; step++) {
        byte[] grid = KofiScene.frame(width, step);
        StringBuilder text = new StringBuilder("frame=");
        for (byte shade : grid) text.append((char) ('0' + shade));
        System.out.println(text + " cells=" + grid.length);
      }
    }
  }
}
"""
WIDTHS = (212, 170, 140, 112, 60)


@unittest.skipUnless(shutil.which('java'), 'A JDK is required')
class KofiSceneTests(unittest.TestCase):
    """The coffee shop card on the Settings page: its scene, its question and where the link goes."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / 'KofiHarness.java').write_text(HARNESS)
            subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(work / 'out'), str(JAVA / 'KofiScene.java'),
                            str(work / 'KofiHarness.java')], check=True, capture_output=True, text=True)
            lines = subprocess.run(['java', '-cp', str(work / 'out'), 'dev.dmgaudio.fix.KofiHarness',
                                    *map(str, WIDTHS)], check=True, capture_output=True, text=True).stdout.splitlines()
        cls.scenes = {}
        for line in lines:
            if line.startswith('width='):
                width, period, height = (int(part.split('=')[1]) for part in line.split())
                cls.scenes[width] = {'period': period, 'height': height, 'frames': []}
                current = cls.scenes[width]
            else:
                cells, count = line[6:].split(' cells=')
                current['frames'].append(cells)
                assert int(count) == len(cells)

    def rows(self, width, cells):
        return [cells[at:at + width] for at in range(0, len(cells), width)]

    def test_every_step_is_a_whole_picture_in_the_six_shades(self):
        for width, scene in self.scenes.items():
            self.assertEqual(len(scene['frames']), scene['period'] + 2)
            for cells in scene['frames']:
                self.assertEqual(len(cells), width * scene['height'])
                self.assertLessEqual(set(cells), set('012345'))

    def test_one_round_runs_for_a_sensible_time_and_changes_on_the_way(self):
        for width, scene in self.scenes.items():
            frames, period = scene['frames'], scene['period']
            self.assertGreater(period, 30)
            self.assertLess(period, 160)
            self.assertNotEqual(frames[1], frames[period // 2])

    def test_the_sign_reads_ko_fi_and_never_moves(self):
        source = (JAVA / 'KofiScene.java').read_text()
        block = source[source.index('private static final String[] SIGN = {'):]
        sign = re.findall(r'"([.t]+)"', block[:block.index('};')])
        letters = {'K': ['t..t', 't.t.', 'tt..', 't.t.', 't..t'], 'O': ['.tt.', 't..t', 't..t', 't..t', '.tt.'],
                   '-': ['...', '...', 'ttt', '...', '...'], 'F': ['tttt', 't...', 'ttt.', 't...', 't...'],
                   'I': ['ttt', '.t.', '.t.', '.t.', 'ttt']}
        self.assertEqual(sign, ['.'.join(letters[letter][row] for letter in 'KO-FI') for row in range(5)])
        drawn = [row.replace('t', '5').replace('.', '1') for row in sign]
        for width in (212, 140):
            for cells in self.scenes[width]['frames']:
                rows = self.rows(width, cells)
                self.assertEqual([row[25:25 + len(drawn[0])] for row in rows[3:8]], drawn)

    def test_the_waitress_leaves_the_shop_reaches_the_table_and_goes_back(self):
        for width in (212, 170, 140, 112):
            scene = self.scenes[width]
            # The hem of her dress is the only lit shade at that height.
            def dress(cells):
                rows = self.rows(width, cells)
                columns = [x for x in range(width) if rows[26][x] == '4']
                return min(columns) if columns else None
            seen = [dress(cells) for cells in scene['frames'][1:-1]]
            outside = [x for x in seen if x is not None]
            self.assertIsNone(seen[0])
            self.assertIsNone(seen[-1])
            self.assertGreater(len(outside), 10)
            self.assertGreater(max(outside) - min(outside), 20, width)

    def test_the_cup_is_on_the_table_only_after_she_has_been_there(self):
        scene = self.scenes[212]
        table = 212 * 62 // 100
        def cup(cells):
            rows = self.rows(212, cells)
            return rows[22][table - 4:table] == '5555'
        frames = scene['frames'][1:-1]
        first = next(index for index, cells in enumerate(frames) if cup(cells))
        self.assertFalse(any(cup(cells) for cells in frames[:first]))
        self.assertGreater(first, 20)
        self.assertTrue(any(cup(cells) for cells in frames[first + 10:]))

    def test_a_narrow_card_is_the_left_part_of_the_narrowest_scene(self):
        narrow, whole = self.scenes[60], self.scenes[112]
        self.assertEqual(narrow['period'], whole['period'])
        for small, large in zip(narrow['frames'], whole['frames']):
            self.assertEqual(self.rows(60, small), [row[:60] for row in self.rows(112, large)])

    def test_the_card_asks_before_it_opens_the_page(self):
        source = (JAVA / 'MainActivity.java').read_text()
        self.assertEqual(source.count('"https://ko-fi.com/mrdidit"'), 1)
        ask = source[source.index('private void askKofi()'):]
        ask = ask[:ask.index('\n    }\n') + 7]
        self.assertIn('dialogBody("Saved your sanity?", "Ko-fi?")', ask)
        # The main action is on the left, the way out on the right.
        self.assertIn('Ui.button(this, "Caffeine unlocked", Ui.BUTTON_PRIMARY)', ask)
        self.assertIn('Ui.cancel(this, "Stay decaf")', ask)
        self.assertIn('dialogActions(open, stay)', ask)
        self.assertEqual(ask.count('startActivity('), 1)
        self.assertIn('open.setOnClickListener', ask[:ask.index('startActivity(')])
        # Nowhere else in the app is a web page opened, and the app asks for no network access.
        self.assertEqual(source.count('KOFI_PAGE'), 3)
        self.assertEqual(source.count('Intent.ACTION_VIEW'), 1)
        manifest = (ROOT / 'app/src/main/AndroidManifest.xml').read_text()
        self.assertNotIn('android.permission.INTERNET', manifest)
        settings = source[source.index('private View buildSettings()'):source.index('private Switch option(')]
        self.assertIn('kofi.setOnClickListener(v -> askKofi())', settings)
        self.assertLess(settings.index('"Share presets"'), settings.index('new KofiView(this)'))

    def test_the_view_stands_still_without_animations_and_stops_off_screen(self):
        view = (JAVA / 'KofiView.java').read_text()
        self.assertIn('ValueAnimator.areAnimatorsEnabled()', view)
        # The only thing that asks for the next picture is the drawing of this one.
        self.assertEqual(view.count('postInvalidateDelayed('), 1)
        draw = view[view.index('protected void onDraw('):]
        self.assertIn('if (moving) postInvalidateDelayed(', draw)
        self.assertNotIn('Handler', view)
        self.assertNotIn('Toast', view)


if __name__ == '__main__':
    unittest.main()
