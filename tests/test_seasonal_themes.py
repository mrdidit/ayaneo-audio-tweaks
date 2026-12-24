"""The seasonal themes (2026-12-24): eight Christmas themes behind "Seasonal themes" in the theme
chooser, a pixel tree on the header card while one of them is in use, and their Pocket DMG strips.
The eight ordinary themes, and everything that is not a colour, stay as they were."""
import importlib.util
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
ANDROID = '{http://schemas.android.com/apk/res/android}'
_spec = importlib.util.spec_from_file_location('make_wheel_strip', ROOT / 'tools/make_wheel_strip.py')
GENERATOR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(GENERATOR)

ORDINARY = ['classic', 'amber', 'rust', 'cocoa', 'captain', 'pocket', 'ice', 'grape']
SEASONAL = ['candy', 'lights', 'snow', 'tree', 'santa', 'ginger', 'nephew', 'wine']
RAINBOW = ['F0524A', 'FF9A3C', 'FFD84A', '4CC76A', '4AA8F5', 'B286FF']
NAMES = ['Candy Cane', 'Fairy Lights', 'Snowfall', 'Christmas Tree', 'Santa Claus', 'Gingerbread', 'Eau de Nephew', 'Mulled Wine']


def pt(value):
    return float(value[:-2])


class SeasonalChooserTests(unittest.TestCase):
    def test_the_eight_are_listed_apart_from_the_ordinary_themes(self):
        palette = (JAVA / 'Palette.java').read_text()
        ordinary, seasonal = palette.split('static final Palette[] SEASONAL = {', 1)
        self.assertEqual(re.findall(r'new Palette\("([a-z]+)", "([^"]+)"', seasonal), list(zip(SEASONAL, NAMES)))
        self.assertEqual(re.findall(r'new Palette\("([a-z]+)"', ordinary), ORDINARY)
        # An unknown id still gives Dot Matrix; a seasonal id is looked for after the ordinary ones.
        lookup = palette.split('static Palette byId(String id) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertLess(lookup.index('for (Palette palette : ALL)'), lookup.index('for (Palette palette : SEASONAL)'))
        self.assertTrue(lookup.rstrip().endswith('return ALL[0];'))

    def test_the_theme_list_is_as_it_was_with_one_button_to_the_seasonal_list(self):
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('themeButton.setOnClickListener(v -> chooseTheme());', activity)
        self.assertIn('private void chooseTheme() { chooseTheme(Ui.seasonalList(this)); }', activity)
        chooser = activity.split('private void chooseTheme(final boolean seasonal) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('final Palette[] themes = seasonal ? Palette.SEASONAL : Palette.ALL;', chooser)
        self.assertIn('dialogBody(seasonal ? "Seasonal themes" : "Theme", "")', chooser)
        self.assertIn('Ui.button(this, seasonal ? "Classic" : "Seasonal themes", Ui.BUTTON_QUIET)', chooser)
        # (his words, 2026-12-24) The button is a switch: the list switched to is remembered and the
        # chooser opens with it until "Classic" switches back. Switching the list changes no theme.
        switch = chooser.split('other.setOnClickListener(v -> {', 1)[1].split('});', 1)[0]
        self.assertEqual([line.strip() for line in switch.strip().splitlines()],
                         ['dialog.dismiss();', 'Ui.saveSeasonalList(this, !seasonal);', 'chooseTheme(!seasonal);'])
        ui = (JAVA / 'Ui.java').read_text()
        self.assertIn('return context.getSharedPreferences(LOOK, Context.MODE_PRIVATE).getBoolean("seasonal_list", false);', ui)
        self.assertIn('.edit().putBoolean("seasonal_list", seasonal).apply();', ui)
        self.assertEqual(activity.count('Ui.saveSeasonalList('), 1)
        # The entries come from the one list chosen, and no seasonal theme is added to the first list.
        self.assertIn('for (int index = 0; index < themes.length; index++) {', chooser)
        self.assertNotIn('Palette.ALL.length', chooser)
        self.assertEqual(activity.count('Palette.SEASONAL'), 1)
        self.assertEqual(chooser.count('"Seasonal themes"'), 2)
        self.assertEqual(activity.count('"Seasonal themes"'), 3)   # and once in the sentence above the chooser
        # Choosing one is the same step as for any theme: saved, and the screen rebuilt.
        self.assertIn('Ui.saveTheme(this, theme);', chooser)
        self.assertNotIn('Toast', chooser)

    def test_a_saved_seasonal_theme_is_a_valid_setting(self):
        settings = (JAVA / 'AppSettings.java').read_text()
        self.assertIn('for (Palette palette : Palette.SEASONAL) if (palette.id.equals(value)) return true;', settings)


class FestiveArtTests(unittest.TestCase):
    SOURCE = (JAVA / 'Festive.java').read_text()

    def art(self):
        found = re.findall(r'ALL\.put\("([a-z]+)", new Art\("([^"]+)",((?:\s*"[.A-Za-z]+",?)+)\)\);', self.SOURCE)
        return {ident: (dict(entry.split('=') for entry in legend.split(' ')), re.findall(r'"([.A-Za-z]+)"', rows)) for ident, legend, rows in found}

    def test_each_seasonal_theme_has_a_tree_and_no_other_theme_has(self):
        art = self.art()
        self.assertEqual(list(art), SEASONAL)
        self.assertIn('static final int WIDE = 33, HIGH = 21;', self.SOURCE)
        self.assertIn('static Art of(Palette theme) { return theme == null ? null : ALL.get(theme.id); }', self.SOURCE)
        for ident, (legend, rows) in art.items():
            wide, centre = 33, 15
            self.assertEqual((len(rows), {len(row) for row in rows}), (21, {wide}), ident)
            used = set(''.join(rows)) - {'.'}
            self.assertEqual(used, set(legend), ident)
            for colour in legend.values():
                self.assertRegex(colour, r'^[0-9A-F]{6}$')
            # A trunk at the foot under the tree's centre, a top above it, presents on both sides.
            trunk = rows[20][centre - 1:centre + 2]
            self.assertEqual((len(set(trunk)), rows[19][centre - 1:centre + 2]), (1, trunk), ident)
            self.assertEqual(legend[trunk[0]], '7A4A1C' if ident == 'ginger' else '8A5A2E', ident)   # the biscuit tree's darker trunk
            self.assertTrue(rows[4][centre - 2:centre + 3].strip('.'), ident)
            self.assertTrue(rows[20][:centre - 3].strip('.') and rows[20][centre + 4:].strip('.'), ident)
            # (his ask, 2026-12-24) a little space between the two presents on the left, as on the right.
            for row in rows[15:]:
                self.assertEqual(row[5], '.', ident)
            self.assertTrue(rows[20][:5].strip('.') and rows[20][6:9].strip('.'), ident)
        # His picks ("B for all"): each theme its own tree.
        self.assertNotIn('3DBE62', art['snow'][0].values())            # icy
        self.assertNotIn('3DBE62', art['nephew'][0].values())          # pink, hot at the foot to pale at the top
        legend, rows = art['nephew']
        self.assertEqual((legend[rows[18][15]], legend[rows[4][15]]), ('FF3E9A', 'FFC2DF'))
        self.assertNotIn('3DBE62', art['candy'][0].values())           # red and white stripes
        self.assertNotIn('3DBE62', art['wine'][0].values())            # wine red
        self.assertNotIn('3DBE62', art['ginger'][0].values())          # biscuit
        self.assertIn('3DBE62', art['tree'][0].values())
        self.assertIn('3DBE62', art['santa'][0].values())              # the green tree in a Santa hat
        self.assertEqual(len(art['santa'][1][0].strip('.')), 2)
        self.assertEqual(len({'\n'.join(rows) for _, rows in art.values()}), 8)

    def test_the_tree_is_on_the_header_card_only_while_a_seasonal_theme_is_in_use(self):
        activity = (JAVA / 'MainActivity.java').read_text()
        overview = activity.split('private View buildOverview() {', 1)[1].split('eqAttention = Ui.row(this);', 1)[0]
        self.assertIn('final Festive.Art festive = Festive.of(Ui.palette());', overview)
        self.assertEqual(activity.count('Festive.of('), 1)
        block = overview.split('if (festive != null) {', 1)[1].split('\n        }\n', 1)[0]
        self.assertIn('tree.setBackground(new Ui.Pixels(festive, festiveCell));', block)
        self.assertIn('Gravity.BOTTOM | Gravity.END', block)
        self.assertIn('treeParams.setMargins(0, 0, 3 * festiveCell, 2 * festiveCell);', block)
        self.assertIn('hero.addView(tree, treeParams);', block)
        self.assertEqual(overview.count('new Ui.Pixels('), 1)
        # Above the picture and its darkening, below the scanlines; the text keeps clear of it.
        self.assertLess(overview.index('hero.addView(scrim'), overview.index('hero.addView(tree'))
        self.assertLess(overview.index('hero.addView(tree'), overview.index('hero.addView(new SnowView('))
        self.assertLess(overview.index('hero.addView(new SnowView('), overview.index('hero.addView(lines'))
        self.assertLess(overview.index('hero.addView(lines'), overview.index('hero.addView(heroText'))
        self.assertIn('festive == null ? dp(18) : (Festive.WIDE + 4) * festiveCell', overview)
        # Not read out, not a focus stop.
        self.assertIn('tree.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);', block)
        self.assertNotIn('setFocusable(true)', block)


class SeasonalStripTests(unittest.TestCase):
    """The Pocket DMG's strip for a seasonal theme: the ordinary strip in the theme's colours, with the bar's pictures as its fill."""

    def test_everything_but_the_fill_is_the_ordinary_strip_in_the_themes_colours(self):
        classic = GENERATOR.themed('classic')
        colour = re.compile(r'#FF[0-9A-F]{6}')
        for theme in SEASONAL:
            themed = GENERATOR.themed(theme)
            self.assertEqual(sorted(themed), sorted(classic), theme)
            wanted = GENERATOR.themes()[theme]
            swap = {'#FF' + GENERATOR.themes()['classic'][role]: '#FF' + wanted[role] for role in wanted}
            grilles = [name for name in classic if 'brightness' in name and name.split('/')[-1].startswith('img_')]
            snowflake = grilles if theme == 'snow' else []
            # The brightness grille also differs where the fill has a top piece: its slot is open to the
            # top (the test below holds it to exactly that); Fairy Lights has none and keeps the grille.
            opened = grilles if theme != 'lights' else []
            for name, text in themed.items():
                if name == 'drawable/shape_brightness_mid.xml':
                    continue
                if name in snowflake or name in opened:
                    self.assertNotEqual(colour.sub('#', text), colour.sub('#', classic[name]), name)
                    continue
                self.assertEqual(colour.sub('#', text), colour.sub('#', classic[name]), (theme, name))
                self.assertEqual([swap[found] for found in colour.findall(classic[name])], colour.findall(text), (theme, name))
            self.assertEqual((len(grilles), len(snowflake)), (4, 4 if theme == 'snow' else 0))
            ET.fromstring(themed['drawable/shape_brightness_mid.xml'])
        # The layout, the view ids and the map are the same in all sixteen: what GameWindow looks up is untouched.
        for name in ('layout/layout_brightness.xml', 'xml/wheel_strip_map.xml'):
            self.assertEqual({GENERATOR.themed(theme)[name] for theme in ORDINARY + SEASONAL}, {classic[name]}, name)

    def test_snowfall_alone_has_a_snowflake_and_only_under_the_brightness_strip(self):
        self.assertEqual((len(GENERATOR.SNOWFLAKE), {len(row) for row in GENERATOR.SNOWFLAKE}), (11, {11}))
        self.assertEqual(GENERATOR.SNOWFLAKE, GENERATOR.SNOWFLAKE[::-1])
        self.assertEqual(GENERATOR.SNOWFLAKE, [row[::-1] for row in GENERATOR.SNOWFLAKE])
        def paths(theme, name):
            return re.findall(r'viewportWidth="(\d+)"', GENERATOR.themed(theme)[name])
        self.assertEqual(paths('snow', 'drawable/img_brightness_for_float.xml'), ['11'])
        self.assertEqual(paths('candy', 'drawable/img_brightness_for_float.xml'), ['13'])
        self.assertEqual(paths('snow', 'drawable-xxxhdpi/img_volum_mid.xml'), paths('candy', 'drawable-xxxhdpi/img_volum_mid.xml'))
        # The label still fits its block.
        vector = ET.fromstring(GENERATOR.themed('snow')['drawable/img_brightness_for_float.xml']).find('.//vector')
        self.assertLess(pt(vector.get(ANDROID + 'width')), GENERATOR.WINDOW_W - 2 * GENERATOR.PANEL_LEFT - 2 * GENERATOR.UNIT)
        self.assertLess(pt(vector.get(ANDROID + 'height')), GENERATOR.LABEL_BOTTOM - GENERATOR.LABEL_TOP - 2 * GENERATOR.UNIT)

    def squares(self, vector):
        """What a fill's vector paints: {(column, top edge rounded): colour}, later paths over earlier ones."""
        out = {}
        for path in vector.findall('path'):
            colour = path.get(ANDROID + 'fillColor')[3:]
            for column, y, run, high, back in re.findall(r'M(\d+),([\d.]+)h(\d+)v([\d.]+)h-(\d+)z', path.get(ANDROID + 'pathData')):
                self.assertEqual(run, back)
                for step in range(int(run)):
                    out[(int(column) + step, round(float(y), 2))] = (colour, float(high))
        return out

    def test_the_fill_is_the_bars_fifteen_pictures_uncovered_from_the_bottom(self):
        g = GENERATOR
        side = '%.2fpt' % (g.SLOT_LEFT - g.FILL_LEFT)
        square = (g.STEP - g.UNIT) / 6
        known = g.blocks()
        self.assertEqual(len(known), 53)
        for theme in SEASONAL:
            items = ET.fromstring(g.themed(theme)['drawable/shape_brightness_mid.xml']).findall('item')
            fixed = items[0]
            # As the plain fill: as wide as the slot, the track's height, standing on the line the lit part starts at.
            self.assertEqual((fixed.get(ANDROID + 'gravity'), fixed.get(ANDROID + 'height'), fixed.get(ANDROID + 'bottom'),
                              fixed.get(ANDROID + 'left'), fixed.get(ANDROID + 'right')),
                             ('bottom', '529.00pt', '%.2fpt' % (g.FILL_W + g.LIFT), side, side), theme)
            vector = fixed.find('vector')
            self.assertEqual((vector.get(ANDROID + 'viewportWidth'), vector.get(ANDROID + 'viewportHeight'), vector.get(ANDROID + 'height')),
                             ('13', '529.00', '529.00pt'), theme)
            painted = self.squares(vector)
            picture = g.strip_picture(theme)
            self.assertEqual(len(picture), 15)
            count = 0
            for index, (legend, rows) in enumerate(picture):
                self.assertEqual((len(rows), {len(row) for row in rows}), (6, {13}))
                for line, row in enumerate(rows):
                    # Block `index` stands index steps above the foot; its six rows fill a block's height and leave the gap free.
                    y = round(g.TRACK_H - index * g.STEP - (g.STEP - g.UNIT) + line * square, 2)
                    for column, mark in enumerate(row):
                        if mark == '.':
                            self.assertNotIn((column, y), painted, (theme, index))
                            continue
                        count += 1
                        self.assertEqual(painted[(column, y)][0], legend[mark], (theme, index, line, column))
                        self.assertAlmostEqual(painted[(column, y)][1], square, delta=0.07)
            self.assertEqual(len(painted), count, theme)
            self.assertLessEqual(max(len(path.get(ANDROID + 'pathData')) for path in fixed.iter('path')), 30000)
        # The pictures are the app's own, by the bar's rule for the blocks below a top piece.
        self.assertEqual(g.strip_picture('santa'), [known['santa.belt'] if index == 4 else known['santa.coat'] for index in range(15)])
        self.assertEqual(g.strip_picture('candy')[:3], [known['candy.red'], known['candy.white'], known['candy.red']])
        self.assertEqual(g.strip_picture('snow')[:5], [known['snow.ice%d' % n] for n in (1, 2, 3, 4, 1)])
        self.assertEqual(g.strip_picture('ginger')[:2], [known['ginger.odd'], known['ginger.even']])
        self.assertEqual(g.strip_picture('wine')[:3], [known['wine.wine'], known['wine.bubbles'], known['wine.wine']])
        self.assertEqual(g.strip_picture('lights'), [known['lights.%d' % n] for n in range(1, 16)])
        self.assertEqual(g.strip_picture('nephew'), [known['nephew.%d' % n] for n in range(1, 16)])
        self.assertEqual(g.strip_picture('tree'), g.tree(15))

    def test_the_brightness_slot_is_open_to_its_top_where_the_fill_has_a_top_piece(self):
        # Seen on the DMG with 0.11.2: the Christmas Tree's star went behind the thick upper end of the
        # brightness slot at the two highest settings. (His yes, 2026-12-24.) Only these themes change.
        g = GENERATOR
        name = 'drawable-xxxhdpi/img_brightness_mid.xml'
        plain = g.files()[name]
        colours = g.themes()
        def shapes(text):
            return re.sub(r'#FF[0-9A-F]{6}', '#', text)
        for theme in g.themes():
            made = g.themed(theme)[name]
            if theme not in SEASONAL or theme == 'lights':
                # Every ordinary theme, and Fairy Lights with no top piece: the grille as it was.
                self.assertEqual(shapes(made), shapes(plain), theme)
                continue
            frame, surface, slot = ('#FF' + colours[theme][role] for role in ('FRAME', 'SURFACE', 'SLOT'))
            found = [tuple(round(float(v), 2) for v in item) + (colour,) for *item, colour in re.findall(
                r'<item android:left="([\d.]+)pt" android:top="([\d.]+)pt" android:right="([\d.]+)pt" android:bottom="([\d.]+)pt">\s*<shape[^>]*>\s*<solid android:color="(#FF[0-9A-F]{6})"', made)]
            tops = [(top, round(g.WINDOW_H - bottom, 2), colour) for left, top, right, bottom, colour in found]
            # One thick end only, the lower one; over the slot's top edge the same cap as on the volume strip.
            thick = [r for r in tops if r[2] == frame and r[1] - r[0] > 20 and r[0] < g.SLOT_BOTTOM + g.MARGIN + 1 and r[1] <= g.PANEL_BOTTOM + 0.01]
            self.assertEqual(len(thick), 1, theme)
            self.assertGreater(thick[0][0], g.SLOT_BOTTOM - 40, theme)
            self.assertIn((round(g.SLOT_TOP - g.MARGIN, 2), round(g.SLOT_TOP, 2), surface), tops, theme)
            # Gaps on every fifth of 255 up to 250, none above the slot's top, and the rows below unchanged.
            gaps = sorted(r[0] + g.ROW_GAP / 2 for r in tops if r[2] == slot and abs(r[1] - r[0] - g.ROW_GAP) < 0.02)
            wanted = sorted(g.FILL_BOTTOM - g.FILL_W - g.TRACK_H * level / 255 for level in range(g.BRIGHT_FROM + 5, 255, 5))
            self.assertEqual(len(gaps), len(wanted), theme)
            for got, want in zip(gaps, wanted):
                self.assertAlmostEqual(got, want, delta=0.02)
            self.assertGreater(gaps[0] - g.ROW_GAP / 2, g.SLOT_TOP + 2, theme)

    def test_a_top_piece_hangs_from_the_level_and_is_cut_where_the_lit_part_is_shorter(self):
        g = GENERATOR
        side = '%.2fpt' % (g.SLOT_LEFT - g.FILL_LEFT)
        square = (g.STEP - g.UNIT) / 6
        known = g.blocks()
        pieces = {'candy': ['bow'], 'snow': ['hat', 'head'], 'santa': ['hat', 'face', 'beard'], 'ginger': ['upper', 'lower'], 'wine': ['orange'],
                  'nephew': ['stopper', 'shoulders']}   # (his pick, 2026-12-24) a perfume bottle with a crystal stopper
        for theme in SEASONAL:
            items = ET.fromstring(g.themed(theme)['drawable/shape_brightness_mid.xml']).findall('item')
            top = g.strip_top(theme)
            if theme == 'lights':
                # Fixed to the place: nothing depends on the hanging piece.
                self.assertEqual((top, len(items)), ([], 1), theme)
                continue
            self.assertEqual(top, [(g.TREE_LEGEND, g.STAR)] if theme == 'tree' else [known['%s.%s' % (theme, name)] for name in pieces[theme]])
            self.assertEqual(len(items), 2, theme)
            piece = items[1]
            high = len(top) * g.STEP - g.LIFT
            # Hung from the view's top edge, which is the level; its foot is the foot of the block it ends on.
            self.assertEqual(piece.get(ANDROID + 'gravity'), 'top|clip_vertical')
            self.assertEqual((piece.get(ANDROID + 'left'), piece.get(ANDROID + 'right')), (side, side))
            self.assertAlmostEqual(pt(piece.get(ANDROID + 'height')), high, delta=0.006)
            # Held within the lit part: with nothing lit there is no room for it, so the lowest square,
            # which is outside the panel, never shows it.
            self.assertAlmostEqual(pt(piece.get(ANDROID + 'bottom')), g.FILL_W + g.LIFT, delta=0.006)
            vector = piece.find('vector')
            self.assertAlmostEqual(float(vector.get(ANDROID + 'viewportHeight')), high, delta=0.006)
            paths = vector.findall('path')
            # On the slot's own colour, so the fixed picture behind it does not show through a star's corners.
            self.assertEqual(paths[0].get(ANDROID + 'fillColor'), '#FF' + g.themes()[theme]['SLOT'])
            self.assertEqual(paths[0].get(ANDROID + 'pathData'), 'M0,0h13v%.2fh-13z' % high)
            vector.remove(paths[0])
            painted = self.squares(vector)
            for number, (legend, rows) in enumerate(top):
                for line, row in enumerate(rows):
                    y = round(g.UNIT - g.LIFT + number * g.STEP + line * square, 2)
                    for column, mark in enumerate(row):
                        if mark != '.':
                            self.assertEqual(painted[(column, y)][0], legend[mark], (theme, number, line, column))
        self.assertEqual(g.STAR, ['......A......', '.....AAA.....', '...AAAAAAA...', '.....AAA.....', '....AA.AA....', '.............'])

    def test_the_eight_ordinary_strips_keep_their_plain_fill(self):
        classic = GENERATOR.files()['drawable/shape_brightness_mid.xml']
        self.assertEqual(len(ET.fromstring(classic).findall('item')), 1)
        for theme in ORDINARY:
            fill = GENERATOR.themed(theme)['drawable/shape_brightness_mid.xml']
            self.assertEqual(fill, classic.replace('#FF9BBC0F', '#FF' + GENERATOR.themes()[theme]['LIT']), theme)
            self.assertNotIn('clip_vertical', fill)
            self.assertNotIn('<vector', fill)
            self.assertEqual(re.findall(r'viewportWidth="(\d+)"', GENERATOR.themed(theme)['drawable/img_brightness_for_float.xml']), ['13'])
        self.assertEqual(GENERATOR.seasonal(), SEASONAL)


class SeasonalEqTests(unittest.TestCase):
    def test_the_eq_bars_take_the_row_colours_with_a_seasonal_theme_alone(self):
        spectrum = (JAVA / 'SpectrumView.java').read_text()
        draw = spectrum.split('@Override protected void onDraw(Canvas canvas) {', 1)[1]
        self.assertIn('boolean seasonal = theme.seasonal();', draw)
        # 2026-12-24 15:31: four themes have bars of their own, by the bar's column too (Palette.barColour);
        # the other four take the same rows as before through it.
        self.assertIn('if (seasonal) bar.setColor(Palette.alpha(theme.barColour(index, lit, BLOCKS, band), BAR_ALPHA));', draw)
        # The falling peak dot takes the cap's colour where a bar has a cap of its own; else the accent, as it was.
        self.assertIn('int cap = seasonal ? theme.capColour(band) : 0;\n'
                      '                peak.setColor(Palette.alpha(cap != 0 ? cap : Ui.ACCENT, PEAK_ALPHA));', draw)
        self.assertIn('private static final int PEAK_ALPHA = 105;', spectrum)
        # As see-through as before, and for an ordinary theme the colour set once is never touched.
        self.assertIn('private static final int BAR_ALPHA = 70;', spectrum)
        self.assertIn('bar.setColor(Palette.alpha(Ui.ACCENT, BAR_ALPHA));', spectrum)
        self.assertEqual(spectrum.count('bar.setColor('), 2)
        self.assertIn('peak.setColor(Palette.alpha(Ui.ACCENT, PEAK_ALPHA));', spectrum)
        slider = (JAVA / 'BandSlider.java').read_text()
        self.assertIn('int own = lit && enabled && !meter && seasonal ? theme.faderColour(step >= zero ? step - zero : zero - 1 - step, Math.max(1, zero)) : 0;', slider)
        self.assertIn('paint.setColor(own != 0 ? Palette.mix(Ui.SURFACE, own, SEASONAL_FILL)\n'
                      '                    : lit ? litColour(enabled, meter) : meter ? Ui.SURFACE_HIGH : Palette.alpha(Ui.SURFACE_HIGH, UNLIT_ALPHA));', slider)
        # The fill for an ordinary theme, a level meter and a switched-off fader is the one it was.
        self.assertIn('if (!enabled) return Ui.ACCENT_DIM;\n        return meter ? Ui.ACCENT : Palette.mix(Ui.ACCENT_DIM, Ui.ACCENT, FILL_LIFT);', slider)


SNOW_HARNESS = r'''
package dev.dmgaudio.fix;
public final class SnowHarness {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    public static void main(String[] args) {
        int rows = 35, columns = 180;
        // Nothing is in the air when the page appears, and nothing is left when it is over.
        int[] visible = new int[30];
        for (long now = 0; now <= 29000; now += 50) {
            int falling = 0, seen = 0;
            for (int flake = 0; flake < Snow.MOST; flake++) {
                long start = Snow.started(flake, now);
                if (start < 0) continue;
                falling++;
                check(start <= now && now - start < Snow.fall(flake) && start < Snow.SPAN_MS, "a fall begins before now and within the span");
                check(flake < Snow.allowed(start), "only as many as may start at that moment");
                int row = Snow.row(flake, now, rows), column = Snow.column(flake, now, rows, columns);
                check(row >= -1 && row <= rows && column >= 0 && column < columns, "inside the card, or just off its top or bottom edge");
                // It only falls: a moment later it is in the same row or the next, and at most one column aside.
                if (Snow.started(flake, now + 50) == start) {
                    int next = Snow.row(flake, now + 50, rows);
                    check(next == row || next == row + 1, "falls a row at a time");
                    check(Math.abs(Snow.column(flake, now + 50, rows, columns) - column) <= 2, "a small step to the side");
                } else {
                    check(row >= rows - 1, "a fall ends at the bottom, never in mid-air: " + row);
                }
                if (Snow.started(flake, now - 50) != start) check(row == -1, "a fall begins above the top edge: " + row);
                if (row >= 0 && row < rows) seen++;
            }
            if (now == 0) check(seen == 0, "none on screen at first");
            if (Snow.over(now)) check(falling == 0, "none after the end");
            check(seen <= Snow.MOST, "never more than the most");
            if (now % 1000 == 0) visible[(int) (now / 1000)] = seen;
        }
        // (his words) a slow start, heavy, slowly back to slow, and stop: about 20 seconds.
        // 0.11.3 had half as many (18 at most): "very light", "we can do more" (2026-12-24).
        check(visible[2] <= 6 && visible[2] >= 1, "a slow start: " + visible[2]);
        check(visible[9] >= 24, "heavy in the middle: " + visible[9]);
        check(visible[14] <= 16 && visible[14] < visible[9] && visible[17] <= 5, "back to slow: " + visible[14] + " " + visible[17]);
        check(visible[20] == 0 && Snow.over(20000) && !Snow.over(17000), "and stop at about 20 seconds");
        check(Snow.MOST == 36 && Snow.FEWEST == 5, "twice the first amount, still sprinkles");
        check(Snow.allowed(-1) == 0 && Snow.allowed(0) == Snow.FEWEST && Snow.allowed(Snow.SPAN_MS / 2) == Snow.MOST && Snow.allowed(Snow.SPAN_MS) == 0, "how many may start");
        check(Snow.started(0, -5) < 0, "nothing before the start");
        for (int flake = 0; flake < Snow.MOST; flake++) {
            for (int colours = 1; colours <= 6; colours++) check(Snow.colour(flake, colours) >= 0 && Snow.colour(flake, colours) < colours, "a colour of the theme");
        }
        // Colours: each seasonal theme has its own, an ordinary theme none.
        for (Palette p : Palette.ALL) check(Festive.sprinkles(p).length == 0, p.id + ": no snow");
        check(Festive.sprinkles(null).length == 0, "no theme, no snow");
        for (Palette p : Palette.SEASONAL) {
            int[] colours = Festive.sprinkles(p);
            check(colours.length >= 2, p.id + ": sprinkles in its colours");
            for (int colour : colours) check((colour >>> 24) == 0xFF, p.id + ": opaque before its see-through is set");
        }
        check(Festive.sprinkles(Palette.byId("snow"))[0] == 0xFFF4FAFF && Festive.sprinkles(Palette.byId("snow"))[1] == 0xFF8EC2F2, "Snowfall: white and ice");
        check(Festive.sprinkles(Palette.byId("nephew"))[0] == 0xFFFFC2DF && Festive.sprinkles(Palette.byId("nephew")).length == 6, "Eau de Nephew: mostly pale pink");
        System.out.print("ok");
    }
}
'''


class SnowTests(unittest.TestCase):
    def test_the_snowfall_swells_and_stops_and_no_sprinkle_appears_in_mid_air(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            harness = directory / 'SnowHarness.java'
            harness.write_text(SNOW_HARNESS)
            subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-d', str(directory / 'classes'),
                            str(JAVA / 'Snow.java'), str(JAVA / 'Palette.java'), str(JAVA / 'Festive.java'), str(harness)],
                           check=True, capture_output=True, text=True, timeout=60)
            done = subprocess.run(['java', '-cp', str(directory / 'classes'), 'dev.dmgaudio.fix.SnowHarness'],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual((done.returncode, done.stdout), (0, 'ok'), done.stderr)

    def test_it_runs_only_while_shown_with_a_seasonal_theme_and_follows_remove_animations(self):
        view = (JAVA / 'SnowView.java').read_text()
        activity = (JAVA / 'MainActivity.java').read_text()
        # Only the header card has it, inside the block a seasonal theme alone reaches.
        self.assertEqual(sum(path.read_text().count('new SnowView(') for path in JAVA.glob('*.java')), 1)
        block = activity.split('if (festive != null) {', 1)[1].split('\n        }\n', 1)[0]
        self.assertIn('hero.addView(new SnowView(this, Ui.palette(), dp(2)), new FrameLayout.LayoutParams(-1, -1));', block)
        # Shown means this view and every parent visible in a shown window: the pages switch with setVisibility.
        self.assertIn('falling = isVisible && isAttachedToWindow() && colours.length > 0 && ValueAnimator.areAnimatorsEnabled();', view)
        self.assertIn('shownAt = SystemClock.uptimeMillis();', view)
        draw = view.split('protected void onDraw(Canvas canvas) {', 1)[1]
        # Nothing is drawn or scheduled when it is not falling, and the last frame schedules no other.
        self.assertTrue(draw.strip().startswith('if (!falling) return;'))
        self.assertLess(draw.index('if (Snow.over(now)) {'), draw.index('postInvalidateDelayed(FRAME_MS);'))
        self.assertIn('if (Snow.over(now)) {\n            falling = false;\n            return;', draw)
        self.assertEqual(view.count('postInvalidate'), 1)
        self.assertNotIn('postInvalidateOnAnimation', view)
        self.assertIn('private static final long FRAME_MS = 80;', view)
        self.assertIn('falling = false;\n        super.onDetachedFromWindow();', view)
        # Not read out, never a focus stop, no wake lock, no sound, and fainter behind the text.
        self.assertIn('setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);', view)
        for absent in ('setFocusable', 'WakeLock', 'KEEP_SCREEN_ON', 'Sfx', 'Toast', 'Random'):
            self.assertNotIn(absent, view)
        self.assertIn('column * 5 < columns * 3 ? ALPHA_BEHIND_TEXT : ALPHA', view)


if __name__ == '__main__':
    unittest.main()
