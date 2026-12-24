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
        // The seasonal themes (2026-12-24) are held to every rule the eight are held to.
        Palette[] every = new Palette[all.length + Palette.SEASONAL.length];
        System.arraycopy(all, 0, every, 0, all.length);
        System.arraycopy(Palette.SEASONAL, 0, every, all.length, Palette.SEASONAL.length);
        for (Palette theme : every) {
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
        for (int index = 0; index < every.length; index++) {
            Palette p = every[index];
            String who = p.id + ": ";
            check(p.id.matches("[a-z]{3,12}") && ids.add(p.id), who + "id is plain and unique");
            check(!p.name.isEmpty() && p.name.length() <= (index < all.length ? 12 : 14) && names.add(p.name), who + "name is short and unique");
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
        // The eight ordinary themes are untouched by what the seasonal ones brought: every row in the
        // accent, captions in the accent, the logo's caps in the text colour, no picture in the bar.
        check(all.length == 8, "eight ordinary themes");
        for (Palette p : all) {
            check(!p.seasonal() && p.rowKind == 0 && p.second == p.accent && p.capColours() == null, p.id + ": ordinary");
            for (int lit = 0; lit <= 31; lit++) {
                for (int index = 0; index <= 31; index++) {
                    check(p.rowColour(index, lit, 31) == p.accent && p.faderColour(index, 12) == p.accent, p.id + ": rows in the accent");
                    check(Festive.block(p, index, lit, 31) == null, p.id + ": no picture");
                }
            }
            check(Festive.of(p) == null, p.id + ": no tree");
        }
        check(Palette.SEASONAL.length == 8, "eight seasonal themes");
        for (Palette p : Palette.SEASONAL) {
            check(p.seasonal() && Palette.byId(p.id) == p && Festive.of(p) != null, p.id + ": seasonal, found by its id, with a tree");
            check(contrast(p.second, p.surface) >= 4.5 && contrast(p.second, p.background) >= 4.5
                    && contrast(p.second, p.surfaceHigh) >= 4.5, p.id + ": captions read");
            int[] caps = p.capColours();
            check(caps != null && caps.length >= 2, p.id + ": cap colours");
            for (int cap : caps) check(contrast(cap, p.surface) >= 3 && (cap >>> 24) == 0xFF, p.id + ": caps show");
            for (int max : new int[]{1, 2, 3, 15, 16, 25}) {
                for (int lit = 0; lit <= max; lit++) {
                    check(Festive.block(p, lit, lit, max) == null && Festive.block(p, -1, lit, max) == null, p.id + ": only lit blocks have a picture");
                    for (int index = 0; index < lit; index++) {
                        int row = p.rowColour(index, lit, max);
                        check((row >>> 24) == 0xFF && contrast(row, p.surface) >= 2, p.id + ": an EQ row shows " + index + " " + lit);
                        // Below the top lit row a row's colour does not depend on the level.
                        if (index < lit - 1) check(row == p.rowColour(index, 99, max), p.id + ": fixed rows");
                        Festive.Art art = Festive.block(p, index, lit, max);
                        check(art != null && art.rows.length == Festive.BLOCK_HIGH, p.id + ": a picture in each lit block " + index + " " + lit + " " + max);
                        int shown = 0;
                        for (int line = 0; line < Festive.BLOCK_HIGH; line++) {
                            check(art.rows[line].length() == Festive.BLOCK_WIDE, p.id + ": 13 squares wide");
                            for (int column = 0; column < Festive.BLOCK_WIDE; column++) {
                                int colour = art.at(column, line);
                                check(art.rows[line].charAt(column) == '.' ? colour == 0 : (colour >>> 24) == 0xFF, p.id + ": every letter has a colour");
                                if (colour != 0 && contrast(colour, p.well) >= 1.3) shown++;   // Fairy Lights is lights on a dark block, 1.37 against the bar
                            }
                        }
                        check(shown >= 9, p.id + ": a lit block shows against the bar " + index + " " + lit);
                    }
                }
            }
            for (int index = 0; index < 12; index++) {
                int segment = p.faderColour(index, 12);
                check((segment >>> 24) == 0xFF && contrast(segment, p.surface) >= 2, p.id + ": a fader segment shows");
            }
        }
        Palette candy = Palette.byId("candy"), lights = Palette.byId("lights"), tree = Palette.byId("tree"), santa = Palette.byId("santa");
        Palette ginger = Palette.byId("ginger"), wine = Palette.byId("wine"), nephew = Palette.byId("nephew"), snow = Palette.byId("snow");
        // The EQ's rows, one colour each.
        check(candy.rowColour(0, 9, 16) == 0xFFF2444F && candy.rowColour(1, 9, 16) == 0xFFF7F2EC && candy.rowColour(8, 9, 16) == 0xFFF2444F, "candy stripes");
        check(lights.rowColour(3, 9, 16) == 0xFF4AA8F5 && lights.rowColour(4, 9, 16) == 0xFFF0524A, "four lights in turn");
        check(snow.rowColour(0, 9, 16) == 0xFF8EC2F2 && snow.rowColour(7, 9, 16) == 0xFF8EC2F2 && snow.rowColour(8, 9, 16) == 0xFFF4FAFF, "ice with snow on top");
        check(wine.rowColour(0, 9, 16) == 0xFFC93C5E && wine.rowColour(8, 9, 16) == 0xFFFF9A3C
                && wine.rowColour(8, 10, 16) == 0xFFC93C5E && wine.rowColour(9, 10, 16) == 0xFFFF9A3C, "wine: the orange follows the level");
        check(nephew.rowColour(0, 5, 16) == 0xFFFF3E9A && nephew.rowColour(15, 16, 16) == 0xFFFFC2DF
                && nephew.rowColour(5, 9, 16) == nephew.rowColour(5, 16, 16) && nephew.rowColour(0, 1, 1) == 0xFFFF3E9A, "pink fade by place");
        int[] treeNine = {0xFF8A5A2E, 0xFF3DBE62, 0xFFF0524A, 0xFF3DBE62, 0xFF3DBE62, 0xFF4AA8F5, 0xFF3DBE62, 0xFF3DBE62, 0xFFF6C445};
        int[] santaNine = {0xFFE8262E, 0xFFE8262E, 0xFFE8262E, 0xFFE8262E, 0xFFF4C24A, 0xFFE8262E, 0xFFE8262E, 0xFFE8262E, 0xFFFFF6EE};
        int[] gingerNine = {0xFFD98E45, 0xFFD98E45, 0xFFF0524A, 0xFFD98E45, 0xFFD98E45, 0xFF4CC76A, 0xFFD98E45, 0xFFD98E45, 0xFFFFF3E0};
        for (int index = 0; index < 9; index++) {
            check(tree.rowColour(index, 9, 16) == treeNine[index], "the tree's rows " + index);
            check(santa.rowColour(index, 9, 16) == santaNine[index], "Santa's rows " + index);
            check(ginger.rowColour(index, 9, 16) == gingerNine[index], "gingerbread's rows " + index);
        }
        check(ginger.rowColour(8, 16, 16) == 0xFFF0524A && tree.rowColour(8, 15, 16) == 0xFFF6C445 && tree.rowColour(11, 15, 16) == 0xFFF0524A, "buttons and baubles in turn");
        // Faders: the middle rows only, counted from the centre line.
        // The spectrum bars of four themes (his picks, 2026-12-24 15:31). The other four: the rows above, whatever the column.
        for (Palette p : new Palette[]{candy, lights, tree, ginger}) {
            check(p.capColour(0) == 0 && p.capColour(7) == 0, p.id + ": no cap of its own");
            for (int lit = 1; lit <= 16; lit++) for (int index = 0; index < lit; index++) for (int column = 0; column < 10; column++)
                check(p.barColour(index, lit, 16, column) == p.rowColour(index, lit, 16), p.id + ": bars as they were");
        }
        for (Palette p : Palette.ALL) check(p.barColour(3, 9, 16, 2) == p.accent && p.capColour(2) == 0, p.id + ": an ordinary bar");
        // Snowfall: deep ice to pale blue by the place on screen, a white cap on every bar.
        check(snow.barColour(0, 9, 16, 0) == 0xFF3C5F96 && snow.barColour(15, 99, 16, 0) == 0xFFCFE6FF, "snow fades from deep ice to pale");
        check(snow.barColour(5, 9, 16, 0) == snow.barColour(5, 16, 16, 3) && snow.barColour(5, 9, 16, 0) != snow.barColour(6, 9, 16, 0), "by the place, not the bar");
        check(snow.barColour(8, 9, 16, 0) == 0xFFF4FAFF && snow.barColour(0, 1, 16, 4) == 0xFFF4FAFF && snow.capColour(4) == 0xFFF4FAFF, "a snow cap, alone on a bar one high");
        // Mulled Wine: dark to light wine, a gold top.
        check(wine.barColour(0, 9, 16, 0) == 0xFF6A1832 && wine.barColour(15, 99, 16, 0) == 0xFFE46A86 && wine.barColour(8, 9, 16, 1) == 0xFFE8B04A
                && wine.barColour(0, 1, 16, 0) == 0xFFE8B04A && wine.capColour(0) == 0xFFE8B04A, "wine with a gold top");
        // Santa Claus: red, a belt across the fifth row (dark on odd bars, gold on even ones), white fur on top, which wins.
        check(santa.barColour(0, 9, 16, 0) == 0xFFE8262E && santa.barColour(4, 9, 16, 0) == 0xFFF4C24A && santa.barColour(4, 9, 16, 1) == 0xFF4A4852
                && santa.barColour(4, 9, 16, 2) == 0xFFF4C24A && santa.barColour(8, 9, 16, 1) == 0xFFFFF6EE, "Santa's belt and fur");
        check(santa.barColour(4, 5, 16, 1) == 0xFFFFF6EE && santa.barColour(0, 1, 16, 0) == 0xFFFFF6EE && santa.barColour(3, 4, 16, 0) == 0xFFFFF6EE
                && santa.barColour(2, 4, 16, 1) == 0xFFE8262E, "the fur wins over the belt, and short bars have no belt");
        // "Eau de Nephew": the pink fade, and a rainbow top that stays with the bar's column.
        int[] rainbow = {0xFFF0524A, 0xFFFF9A3C, 0xFFFFD84A, 0xFF4CC76A, 0xFF4AA8F5, 0xFFB286FF};
        for (int column = 0; column < 10; column++) {
            check(nephew.capColour(column) == rainbow[column % 6] && nephew.barColour(8, 9, 16, column) == rainbow[column % 6]
                    && nephew.barColour(0, 1, 16, column) == rainbow[column % 6] && nephew.barColour(2, 3, 16, column) == nephew.barColour(11, 12, 16, column), "a rainbow top per column");
            check(nephew.barColour(0, 9, 16, column) == 0xFFFF3E9A && nephew.barColour(15, 99, 16, column) == 0xFFFFC2DF, "pink fade under it");
        }
        // Every block of these bars is a solid colour that shows on the card. The belt's dark band and the
        // fades' deep feet are his picks and are dark on purpose: they are held to "not the surface itself".
        for (Palette p : new Palette[]{snow, santa, wine, nephew}) {
            for (int lit = 1; lit <= 16; lit++) for (int index = 0; index < lit; index++) for (int column = 0; column < 10; column++) {
                int colour = p.barColour(index, lit, 16, column);
                check((colour >>> 24) == 0xFF && contrast(colour, p.surface) >= 1.25, p.id + ": a bar block shows " + index + " " + lit + " " + contrast(colour, p.surface));
                if (index == lit - 1) check(colour == p.capColour(column) && contrast(colour, p.surface) >= 4.5, p.id + ": the cap stands out");
            }
        }
        // Their faders: the same fade outward over the whole throw, no cap colour; Santa's and the pink one as before.
        check(snow.faderColour(0, 12) == 0xFF3C5F96 && snow.faderColour(11, 12) == 0xFFCFE6FF && snow.faderColour(0, 1) == 0xFF3C5F96, "snow faders fade");
        // Wine's faders begin a fifth of the way up its fade: its deepest wine would not show as a lit segment.
        check(wine.faderColour(0, 12) != 0xFF6A1832 && contrast(wine.faderColour(0, 12), wine.surface) >= 2 && wine.faderColour(11, 12) == 0xFFE46A86, "wine faders fade");
        for (int index = 1; index < 12; index++) check(contrast(wine.faderColour(index, 12), wine.surface) > contrast(wine.faderColour(index - 1, 12), wine.surface), "lighter outward");
        for (int index = 0; index < 12; index++) check(snow.faderColour(index, 12) != 0xFFF4FAFF && wine.faderColour(index, 12) != 0xFFE8B04A, "no cap on a fader");
        check(tree.faderColour(0, 12) == 0xFF3DBE62 && tree.faderColour(1, 12) == 0xFFF0524A && tree.faderColour(11, 12) != 0xFF8A5A2E, "tree faders: no trunk");
        check(santa.faderColour(4, 12) == 0xFFF4C24A && santa.faderColour(11, 12) == 0xFFE8262E, "Santa's faders: red with the gold fifth");
        check(ginger.faderColour(11, 12) == 0xFF4CC76A && ginger.faderColour(10, 12) == 0xFFD98E45, "wine and biscuit faders");
        check(nephew.faderColour(0, 12) == 0xFFFF3E9A && nephew.faderColour(11, 12) == 0xFFFFC2DF, "pink fades from the centre line");
        check(candy.second == 0xFFF7F2EC && snow.second == 0xFF8EC2F2 && tree.second == 0xFFF6C445 && santa.second == 0xFFF4C24A
                && ginger.second == 0xFFFFF3E0 && wine.second == 0xFFE8B04A && lights.second == lights.accent
                && nephew.second == nephew.accent, "second highlights");
        // Santa Claus is told from Candy Cane by its gold captions.
        check(distance(santa.second, candy.second) >= 90, "Santa's captions are not Candy Cane's");
        // The bar's pictures (his picks of 2026-12-24): which block shows what at each level.
        String[][] want = {
            {"candy", "1", "bow"}, {"candy", "4", "red white red bow"},
            {"snow", "1", "head"}, {"snow", "2", "head hat"}, {"snow", "7", "ice1 ice2 ice3 ice4 ice1 head hat"},
            {"santa", "1", "hat"}, {"santa", "2", "face hat"}, {"santa", "3", "beard face hat"},
            {"santa", "7", "coat coat coat coat beard face hat"}, {"santa", "8", "coat coat coat coat belt beard face hat"},
            {"ginger", "1", "upper"}, {"ginger", "2", "lower upper"}, {"ginger", "5", "odd even odd lower upper"},
            {"wine", "1", "orange"}, {"wine", "6", "wine bubbles wine wine bubbles orange"},
            {"lights", "3", "1 2 3"}, {"nephew", "1", "stopper"}, {"nephew", "2", "shoulders stopper"}, {"nephew", "5", "1 2 3 shoulders stopper"},
        };
        for (String[] one : want) {
            Palette p = Palette.byId(one[0]);
            int lit = Integer.parseInt(one[1]);
            String[] parts = one[2].split(" ");
            for (int index = 0; index < lit; index++) {
                check(Festive.block(p, index, lit, 15) == Festive.named(p.id + "." + parts[index]), one[0] + " at " + lit + ": block " + index);
            }
        }
        // The pink fade and the lights belong to the place: the same picture at every level, and
        // a bar of another length takes the nearest of the fifteen.
        check(Festive.block(nephew, 2, 5, 15) == Festive.block(nephew, 2, 15, 15) && Festive.block(lights, 2, 3, 15) == Festive.block(lights, 2, 15, 15), "fixed to the place");
        check(Festive.block(nephew, 24, 25, 25) == Festive.named("nephew.stopper") && Festive.block(nephew, 23, 25, 25) == Festive.named("nephew.shoulders")
                && Festive.block(nephew, 22, 25, 25) == Festive.named("nephew.14") && Festive.block(nephew, 12, 25, 25) == Festive.named("nephew.8")
                && Festive.block(nephew, 0, 25, 25) == Festive.named("nephew.1"), "the fade over a longer bar");
        // The tree: trunk, tiers, star; printed for the comparison with the Pocket DMG's picture.
        check(Festive.tree(0).length == 0 && Festive.tree(1).length == 1 && Festive.tree(1)[0].rows[0].equals(".....FFF....."), "one lit block is the trunk");
        check(Festive.tree(2)[1].rows[2].equals("...AAAAAAA...") && Festive.tree(9)[8].rows[2].equals("...AAAAAAA..."), "the star is on the top lit block");
        for (Festive.Art block : Festive.tree(15)) System.err.println(String.join(" ", block.rows));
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
                            str(JAVA / 'Palette.java'), str(JAVA / 'Festive.java'), str(harness)],
                           check=True, capture_output=True, text=True, timeout=60)
            done = subprocess.run(['java', '-cp', str(directory / 'classes'), 'dev.dmgaudio.fix.PaletteHarness'],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual((done.returncode, done.stdout), (0, 'ok'), done.stderr)
            # The Pocket DMG's strip picture of the tree is the app's tree for a full bar.
            import importlib.util
            spec = importlib.util.spec_from_file_location('make_wheel_strip', ROOT / 'tools/make_wheel_strip.py')
            strip = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(strip)
            self.assertEqual([line.split() for line in done.stderr.splitlines()], [rows for _, rows in strip.tree(15)])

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
