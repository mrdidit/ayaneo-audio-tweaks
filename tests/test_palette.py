"""Colour themes: every theme must stay as readable as the original, and the list must stay stable."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'

HARNESS = r'''
package dev.dmgaudio.fix;
import java.util.HashSet;
import java.util.Set;
public final class PaletteHarness {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    static double channel(int value) {
        double unit = value / 255.0;
        return unit <= 0.03928 ? unit / 12.92 : Math.pow((unit + 0.055) / 1.055, 2.4);
    }
    static double luminance(int color) {
        return 0.2126 * channel((color >> 16) & 255) + 0.7152 * channel((color >> 8) & 255) + 0.0722 * channel(color & 255);
    }
    /** WCAG contrast ratio, 1 (none) to 21. */
    static double contrast(int a, int b) {
        double high = Math.max(luminance(a), luminance(b)), low = Math.min(luminance(a), luminance(b));
        return (high + 0.05) / (low + 0.05);
    }
    static int distance(int a, int b) {
        int sum = 0;
        for (int shift = 0; shift <= 16; shift += 8) sum += Math.abs(((a >> shift) & 255) - ((b >> shift) & 255));
        return sum;
    }
    public static void main(String[] args) {
        Palette[] all = Palette.ALL;
        check(all.length >= 6, "several themes");
        check(all[0].id.equals("classic") && all[0].accent == 0xFF9BBC0F && all[0].background == 0xFF071108
                && all[0].text == 0xFFE0F0B2, "the original look is first and unchanged");
        // Text colour choices (owner, 2026-12-11): every choice stays readable on every theme.
        check(Palette.TEXT_MODES.length == Palette.TEXT_MODE_NAMES.length, "a name for each text colour");
        for (Palette theme : all) {
            int[] own = theme.textColours("theme");
            check(own[0] == theme.text && own[1] == theme.muted && own[2] == theme.faint, "Theme keeps the theme's text");
            check(Math.abs(Palette.contrast(theme.text, theme.surfaceHigh) - contrast(theme.text, theme.surfaceHigh)) < 1e-9,
                    "the app's contrast sum matches the test's");
            for (String mode : Palette.TEXT_MODES) {
                int[] text = theme.textColours(mode);
                check(contrast(text[0], theme.surfaceHigh) >= 7, theme.id + " " + mode + ": text reads on every card");
                check(contrast(text[1], theme.surfaceHigh) >= 4.5, theme.id + " " + mode + ": muted text reads");
                check(contrast(text[2], theme.surface) >= contrast(theme.faint, theme.surface) - 1e-9,
                        theme.id + " " + mode + ": faint text is no harder to read than the theme's");
            }
        }
        Set<String> ids = new HashSet<>(), names = new HashSet<>();
        int captain = -1;
        for (int index = 0; index < all.length; index++) {
            Palette p = all[index];
            String who = p.id + ": ";
            check(p.id.matches("[a-z]{3,12}") && ids.add(p.id), who + "id is plain and unique");
            check(!p.name.isEmpty() && p.name.length() <= 12 && names.add(p.name), who + "name is short and unique");
            if (p.name.equals("Captain")) captain = index;
            for (int color : new int[]{p.background, p.surface, p.surfaceHigh, p.stroke, p.text, p.muted, p.faint, p.accent,
                    p.accentDim, p.onAccent, p.warning, p.danger, p.idle, p.shadow, p.well}) {
                check((color >>> 24) == 0xFF, who + "colours are opaque");
            }
            // Text of each weight on a card, on the page and in a sunken field.
            for (int ground : new int[]{p.surface, p.background, p.well, p.surfaceHigh}) {
                check(contrast(p.text, ground) >= 9, who + "text");
                check(contrast(p.muted, ground) >= 4.5, who + "secondary text");
                check(contrast(p.faint, ground) >= 2.6, who + "faint text");
                check(contrast(p.accent, ground) >= 3.5, who + "accent");
                check(contrast(p.warning, ground) >= 4.5 && contrast(p.danger, ground) >= 3.5, who + "state colours");
            }
            check(contrast(p.onAccent, p.accent) >= 4.5, who + "text on a filled button");
            check(contrast(p.text, p.accentDim) >= 4.5, who + "text on a dim accent");
            check(contrast(p.stroke, p.surface) >= 1.8 && contrast(p.stroke, p.background) >= 2, who + "borders show");
            check(luminance(p.shadow) < luminance(p.background) && luminance(p.background) < luminance(p.surface)
                    && luminance(p.surface) < luminance(p.surfaceHigh) && luminance(p.surfaceHigh) < luminance(p.stroke),
                    who + "dark steps rise in order");
            check(luminance(p.well) < luminance(p.surface), who + "a well is sunk into its card");
            // Applied, waiting, problem and untouched must not be mistaken for one another.
            int[] states = {p.accent, p.warning, p.danger, p.idle};
            for (int a = 0; a < states.length; a++) {
                for (int b = a + 1; b < states.length; b++) check(distance(states[a], states[b]) >= 90, who + "states differ " + a + b);
            }
        }
        check(captain > 0 && captain < all.length - 1, "Captain is in the list, neither first nor last");
        check(Palette.byId("captain") == all[captain] && Palette.byId(all[all.length - 1].id) == all[all.length - 1], "lookup");
        check(Palette.byId(null) == all[0] && Palette.byId("") == all[0] && Palette.byId("Captain") == all[0]
                && Palette.byId("nope") == all[0], "unknown ids give the original look");
        check(Palette.mix(0xFF000000, 0xFFFFFFFF, 0f) == 0xFF000000 && Palette.mix(0xFF000000, 0xFFFFFFFF, 1f) == 0xFFFFFFFF
                && Palette.mix(0xFF102030, 0xFF304050, 0.5f) == 0xFF203040, "mix");
        check(Palette.alpha(0xFF123456, 0) == 0x00123456 && Palette.alpha(0xFF123456, 255) == 0xFF123456
                && Palette.alpha(0x00123456, 64) == 0x40123456, "alpha");
        System.out.print("ok");
    }
}
'''


class PaletteTests(unittest.TestCase):
    def test_themes_are_readable_and_stable(self):
        if not shutil.which('java'):
            self.skipTest('JDK required')
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            harness = directory / 'PaletteHarness.java'
            harness.write_text(HARNESS, encoding='utf-8')
            subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-d', str(directory / 'classes'),
                            str(JAVA / 'Palette.java'), str(harness)],
                           check=True, capture_output=True, text=True, timeout=60)
            done = subprocess.run(['java', '-cp', str(directory / 'classes'), 'dev.dmgaudio.fix.PaletteHarness'],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual((done.returncode, done.stdout), (0, 'ok'), done.stderr)

    def test_no_screen_bypasses_the_theme(self):
        # A colour written into a screen would stay green in every other theme.
        for path in sorted(JAVA.glob('*.java')):
            if path.name == 'Palette.java':
                continue
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                code = line.split('//')[0]
                self.assertIsNone(re.search(r'Color\.a?rgb\(|0x[0-9A-Fa-f]{6,8}\b', code),
                                  f'{path.name}:{number} has a fixed colour: {line.strip()}')

    def test_icon_rows_form_a_rectangle(self):
        block = re.search(r'static final String\[\] ROWS = \{(.*?)\};', (JAVA / 'Ui.java').read_text(), re.S).group(1)
        rows = re.findall(r'"([^"]+)"', block)
        self.assertGreaterEqual(len(rows), 12)
        self.assertEqual({len(row) for row in rows}, {len(rows[0])})
        self.assertTrue(all(set(row) <= set('.OBSsDG') for row in rows))


if __name__ == '__main__':
    unittest.main()
