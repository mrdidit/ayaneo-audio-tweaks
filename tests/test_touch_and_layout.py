import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'


class SettingsDefaults(unittest.TestCase):
    """What a fresh install starts with on the Settings page (owner, 2026-12-14, for 0.8.1)."""

    def test_navigation_sounds_start_off_and_free_navigation_on(self):
        options = (JAVA / 'Options.java').read_text()
        self.assertIn('static boolean sounds;', options)
        self.assertIn('sounds = stored.getBoolean("sounds", false);', options)
        self.assertIn('static boolean freeNavigation = true;', options)
        self.assertIn('freeNavigation = stored.getBoolean("free_navigation", true);', options)
        # Explain with Y stays on, as before.
        self.assertIn('static boolean hints = true;', options)
        self.assertIn('hints = stored.getBoolean("hints", true);', options)
        # A stored choice is written for all three at once, so anyone who changed one keeps the others.
        self.assertIn('.putBoolean("sounds", sounds)', options)
        self.assertIn('.putBoolean("free_navigation", freeNavigation)', options)


class LongPressExplains(unittest.TestCase):
    """On the touch screen, a long press opens the same explanation that Y opens with a gamepad."""

    def setUp(self):
        self.help = (JAVA / 'Help.java').read_text()
        self.main = (JAVA / 'MainActivity.java').read_text()

    def test_every_explained_control_answers_a_long_press(self):
        body = self.help.split('static void set(View view, String title, String text) {', 1)[1].split('\n    }', 1)[0]
        self.assertIn('holdToExplain(view);', body)
        self.assertIn('setOnLongClickListener(LONG_PRESS)', self.help)

    def test_it_follows_the_y_switch_and_leaves_the_gamepad_alone(self):
        listener = self.help.split('LONG_PRESS = view -> {', 1)[1].split('};', 1)[0]
        # Off in Settings means off for both; held A on a gamepad still presses the control.
        self.assertIn('!Options.hints || !view.isInTouchMode()', listener)
        self.assertIn('return true;', listener)  # The press is used up: the control is not also pressed.

    def test_the_activity_shows_it_in_the_y_window(self):
        self.assertIn('class MainActivity extends Activity implements Help.Shower', self.main)
        self.assertIn('@Override public void explain(String title, String text) {', self.main)
        self.assertIn('"Y or a long press explains a control. Settings can switch this off."', self.main)
        self.assertIn('"Y, or a long press on the screen, opens a short explanation of a control."', self.main)


class PagesFillTheScreen(unittest.TestCase):
    def setUp(self):
        self.main = (JAVA / 'MainActivity.java').read_text()

    def test_the_page_width_has_no_cap(self):
        # A cap left empty bands beside the pages on the Pocket EVO's 1920 x 1080 screen.
        line = re.search(r'contentWidth = (.*);', self.main).group(1)
        self.assertNotIn('Math.min', line)
        self.assertEqual(line, 'rail ? metrics.widthPixels - navigationSize - navigationInset : metrics.widthPixels')

    def test_the_overview_header_is_framed_like_the_cards(self):
        ui = (JAVA / 'Ui.java').read_text()
        self.assertIn('card.setBackground(new PixelBox(context, SURFACE, STROKE, 2, 4, false));', ui)
        hero = self.main.split('FrameLayout hero = new FrameLayout(this);', 1)[1].split('LinearLayout heroText', 1)[0]
        self.assertIn('hero.setBackground(new Ui.PixelBox(this, Ui.SURFACE, Ui.STROKE, 2, 4, false));', hero)
        self.assertIn('hero.setPadding(0, 0, dp(4), dp(4));', hero)
        self.assertIn('Ui.box(this, Color.TRANSPARENT, Ui.STROKE), 0, 0, dp(4), dp(4)', hero)
        # The flat state tiles below end at the same edge as the cards' frames.
        self.assertIn('tileGrid.setPadding(0, 0, dp(4), 0);', self.main)


if __name__ == '__main__':
    unittest.main()
