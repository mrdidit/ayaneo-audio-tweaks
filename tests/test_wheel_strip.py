"""The Pocket DMG's wheel strip pictures: a resource overlay for AYA GameWindow, on the DMG alone."""
from pathlib import Path
import importlib.util
import re
import shutil
import subprocess
import tempfile
import zipfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
STRIP = ROOT / 'app/src/wheelstrip'
BACKEND = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
ANDROID = '{http://schemas.android.com/apk/res/android}'
DMG_0708 = '2d0c2b61ed6edfe9081dade4fb1ef7edbcd32024d02d5c29f269cb46f78b2e22'
SHARED_1118 = '8ed43219929ac65328bc95a0628220154d350b2fef1cec1cd1a22e7c206beb90'


RES = STRIP / 'res'
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
_spec = importlib.util.spec_from_file_location('make_wheel_strip', ROOT / 'tools/make_wheel_strip.py')
GENERATOR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(GENERATOR)


APP = '{http://schemas.android.com/apk/res-auto}'
PICKER_FILES = ['drawable/selector_magic_main_item.xml', 'drawable/selector_magic_main_item_bottom.xml',
                'drawable/shape_green_dot.xml', 'drawable/shape_magic_bg.xml', 'drawable/shape_magic_desc_left.xml',
                'drawable/shape_magic_rv.xml', 'font/jersey15.ttf', 'layout/item_magic.xml', 'layout/layout_magic.xml',
                'mipmap-xxxhdpi/img_magic_custom.xml', 'mipmap-xxxhdpi/img_magic_dot.xml', 'mipmap-xxxhdpi/img_magic_down.xml',
                'mipmap-xxxhdpi/img_magic_fan.xml', 'mipmap-xxxhdpi/img_magic_light.xml',
                'mipmap-xxxhdpi/img_magic_performance.xml', 'mipmap-xxxhdpi/img_magic_retroarch.xml',
                'mipmap-xxxhdpi/img_magic_shack.xml', 'mipmap-xxxhdpi/img_magic_up.xml', 'mipmap-xxxhdpi/img_magic_volume.xml',
                'raw/jersey15_ofl.txt', 'values/attrs.xml']
# GameWindow's own picker layouts (1.5.110, the same in both of its files): depth, view class, id,
# and the constraints its ConstraintLayout reads.
P = 'parent'
GAMEWINDOW_PICKER = [
    (0, 'ConstraintLayout', '', {}),
    (1, 'View', 'v_dismiss', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintEnd_toEndOf': P, 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toTopOf': P}),
    (1, 'ConstraintLayout', 'bl_01', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toTopOf': P}),
    (2, 'TextView', 'tv_title', {'layout_constraintEnd_toEndOf': P, 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toTopOf': P}),
    (2, 'RecyclerView', 'rv_magic', {'layout_constrainedHeight': 'true', 'layout_constraintBottom_toBottomOf': P, 'layout_constraintEnd_toEndOf': P, 'layout_constraintHeight_max': '540pt', 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toBottomOf': '@id/tv_title'}),
    (1, 'ConstraintLayout', 'cl_desc', {'layout_constraintStart_toEndOf': '@id/bl_01', 'layout_constraintTop_toTopOf': '@id/bl_01'}),
    (2, 'ImageView', 'iv_left', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toTopOf': P}),
    (2, 'ConstraintLayout', '', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toTopOf': P}),
    (3, 'ImageView', 'img_up', {'layout_constraintBottom_toTopOf': '@id/img_dot', 'layout_constraintEnd_toEndOf': P, 'layout_constraintStart_toStartOf': P}),
    (3, 'ImageView', 'img_dot', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintEnd_toEndOf': P, 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toTopOf': P}),
    (3, 'ImageView', 'img_down', {'layout_constraintEnd_toEndOf': P, 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toBottomOf': '@id/img_dot'}),
    (2, 'TextView', 'tv_01', {'layout_constraintStart_toEndOf': '@id/iv_left', 'layout_constraintTop_toTopOf': P}),
    (2, 'TextView', 'tv_02', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintStart_toEndOf': '@id/iv_left', 'layout_constraintTop_toTopOf': P}),
    (2, 'TextView', 'tv_03', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintStart_toEndOf': '@id/iv_left'}),
]
GAMEWINDOW_PICKER_ROW = [
    (0, 'ConstraintLayout', 'magic_item', {}),
    (1, 'ImageView', 'iv', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintStart_toStartOf': P, 'layout_constraintTop_toTopOf': P}),
    (1, 'TextView', 'tv', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintEnd_toEndOf': P, 'layout_constraintStart_toEndOf': '@id/iv', 'layout_constraintTop_toTopOf': P}),
    (1, 'ImageView', 'dot', {'layout_constraintBottom_toBottomOf': P, 'layout_constraintEnd_toEndOf': P, 'layout_constraintTop_toTopOf': P}),
]
# What GameWindow's own layouts give each view besides text and colour: size, margins, background.
# Two widths are not GameWindow's: the row has the list's width written out (GameWindow: match_parent),
# and the help panel is 20 wider (GameWindow: 286pt), both after 0.10.9 on the DMG.
GAMEWINDOW_PICKER_SIZES = {
    'v_dismiss': ('match_parent', 'match_parent'), 'bl_01': ('300pt', 'wrap_content'), 'tv_title': ('0pt', '100pt'),
    'rv_magic': ('0pt', 'wrap_content'), 'cl_desc': ('306pt', '267pt'), 'iv_left': ('72pt', '0pt'),
    'img_up': ('32pt', '50pt'), 'img_dot': ('32pt', '31pt'), 'img_down': ('32pt', '50pt'),
    'tv_01': ('0pt', 'wrap_content'), 'tv_02': ('0pt', 'wrap_content'), 'tv_03': ('0pt', 'wrap_content'),
    'magic_item': ('300pt', '90pt'), 'iv': ('36pt', '36pt'), 'tv': ('0pt', 'wrap_content'), 'dot': ('20pt', '20pt'),
}
GAMEWINDOW_PICKER_MARGINS = {
    'cl_desc': {'layout_marginTop': '100pt', 'layout_marginStart': '15pt'},
    'iv_left': {'layout_marginStart': '12pt', 'layout_marginVertical': '12pt'},
    'img_up': {'layout_marginBottom': '16pt'}, 'img_down': {'layout_marginTop': '16pt', 'layout_marginBottom': '40pt'},
    'tv_01': {'layout_marginTop': '26pt', 'layout_marginStart': '16pt', 'layout_marginEnd': '16pt'},
    'tv_02': {'layout_marginStart': '16pt', 'layout_marginEnd': '16pt'},
    'tv_03': {'layout_marginBottom': '26pt', 'layout_marginStart': '16pt', 'layout_marginEnd': '16pt'},
    'iv': {'layout_marginStart': '30pt'}, 'tv': {'layout_marginStart': '24pt', 'layout_marginEnd': '40pt'},
    'dot': {'layout_marginEnd': '30pt'},
}
GAMEWINDOW_PICKER_BACKGROUNDS = {
    'bl_01': '@drawable/shape_magic_bg', 'cl_desc': '@drawable/shape_magic_bg', 'rv_magic': '@drawable/shape_magic_rv',
    'iv_left': '@drawable/shape_magic_desc_left', 'img_up': '@mipmap/img_magic_up', 'img_dot': '@mipmap/img_magic_dot',
    'img_down': '@mipmap/img_magic_down', 'magic_item': '@drawable/selector_magic_main_item', 'dot': '@drawable/shape_green_dot',
}


def structure(root):
    out = []

    def walk(view, depth):
        out.append((depth, view.tag.split('.')[-1], (view.get(ANDROID + 'id') or '').split('/')[-1],
                    {key.split('}')[1]: value.replace('@+id/', '@id/') for key, value in view.attrib.items() if key.startswith(APP)}))
        for child in view:
            walk(child, depth + 1)
    walk(root, 0)
    return out


def pt(value):
    assert value.endswith('pt'), value
    return float(value[:-2])


def rects(path):
    """A layer-list's solid rectangles in the strip's window: (left, top, right, bottom, colour), in drawing order."""
    out = []
    for item in ET.parse(path).getroot().findall('item'):
        solid = item.find('shape/solid')
        if solid is None:
            continue
        out.append((pt(item.get(ANDROID + 'left')), pt(item.get(ANDROID + 'top')),
                    151.0 - pt(item.get(ANDROID + 'right')), 679.0 - pt(item.get(ANDROID + 'bottom')),
                    solid.get(ANDROID + 'color')[3:]))
    return out


def fill_span(level):
    """Top and bottom of the fill's lit part, as GameWindow sizes the fill: 113.03 + 529 x level, bottom edge fixed."""
    item = ET.parse(RES / 'drawable/shape_brightness_mid.xml').getroot().find('item')
    foot = 679.0 - 18.84
    return foot - (113.03 + 529.0 * level), foot - pt(item.get(ANDROID + 'bottom'))


def covers(grille, middle=75.5):
    return sorted((top, bottom) for left, top, right, bottom, colour in grille if left <= middle <= right)


def lit(grille, level):
    """The lit pieces seen down the middle of the slot: the fill, less what the grille on top covers. Top to bottom... returned lowest first."""
    top, bottom = fill_span(level)
    pieces, at = [], top
    for cover_top, cover_bottom in covers(grille):
        if cover_bottom <= at or cover_top >= bottom:
            continue
        if cover_top > at:
            pieces.append((at, cover_top))
        at = max(at, cover_bottom)
    if at < bottom:
        pieces.append((at, bottom))
    return sorted((piece for piece in pieces if piece[1] - piece[0] > 0.005), reverse=True)


def edge_is_hidden(grille, level, margin):
    """Whether the fill's moving edge is behind the grille (or the fill shows nothing), by at least the margin."""
    top, bottom = fill_span(level)
    if top >= bottom:
        return top - bottom >= margin
    return any(cover_top + margin <= top <= cover_bottom - margin for cover_top, cover_bottom in covers(grille))


class WheelStripOverlayTests(unittest.TestCase):
    def test_the_overlay_has_no_code_and_targets_gamewindow_alone(self):
        manifest = ET.parse(STRIP / 'AndroidManifest.xml').getroot()
        self.assertEqual(manifest.get('package'), 'dev.dmgaudio.fix.wheelstrip')
        self.assertEqual(manifest.find('application').get(ANDROID + 'hasCode'), 'false')
        overlays = manifest.findall('overlay')
        self.assertEqual(len(overlays), 1)
        self.assertEqual(overlays[0].get(ANDROID + 'targetPackage'), 'com.ayaneo.gamewindow')
        # Not static: it is on only while the backend's gate says so.
        self.assertEqual(overlays[0].get(ANDROID + 'isStatic'), 'false')
        # Nothing but resource files; the only ones that are not XML are the app's own typeface and its licence.
        self.assertEqual(sorted(p.relative_to(STRIP).as_posix() for p in STRIP.rglob('*') if p.is_file() and p.suffix != '.xml'),
                         ['res/font/jersey15.ttf', 'res/raw/jersey15_ofl.txt'])
        self.assertIsNone(manifest.find('uses-permission'))
        sdk = manifest.find('uses-sdk')
        self.assertEqual((sdk.get(ANDROID + 'minSdkVersion'), sdk.get(ANDROID + 'targetSdkVersion')), ('26', '33'))

    def test_it_replaces_the_strips_layout_and_pictures_and_nothing_else(self):
        # Only the names GameWindow uses for the strip, and the three view ids its code looks up.
        self.assertEqual(sorted(p.relative_to(RES).as_posix() for p in RES.rglob('*') if p.is_file()),
                  sorted(['drawable-xxxhdpi/img_brightness_high.xml', 'drawable-xxxhdpi/img_brightness_low.xml',
                          'drawable-xxxhdpi/img_brightness_mid.xml', 'drawable-xxxhdpi/img_volum_high.xml',
                          'drawable-xxxhdpi/img_volum_low.xml', 'drawable-xxxhdpi/img_volum_mid.xml',
                          'drawable/img_brightness_for_float.xml', 'drawable/shape_brightness_inner.xml',
                          'drawable/shape_brightness_mid.xml', 'drawable/shape_brightness_out.xml',
                          'layout/layout_brightness.xml', 'xml/wheel_strip_map.xml'] + PICKER_FILES))

    def test_the_files_are_what_the_generator_writes(self):
        wanted = GENERATOR.files()
        copies = GENERATOR.copies()
        self.assertEqual(sorted(list(wanted) + list(copies)), sorted(p.relative_to(RES).as_posix() for p in RES.rglob('*') if p.is_file()))
        for name, text in wanted.items():
            self.assertEqual((RES / name).read_text(), text, name)
        for name, data in copies.items():
            self.assertEqual((RES / name).read_bytes(), data, name)
        # GameWindow's own numbers (layout_brightness and the strip's window, 1.5.110).
        self.assertEqual((GENERATOR.WINDOW_W, GENERATOR.WINDOW_H), (151.0, 679.0))
        self.assertEqual((GENERATOR.FILL_W, GENERATOR.FILL_BOTTOM_MARGIN), (113.03, 18.84))
        self.assertEqual((GENERATOR.TRACK_W, GENERATOR.TRACK_H, GENERATOR.TRACK_BOTTOM_MARGIN), (11.77, 529.0, 75.34))

    def test_the_layout_keeps_what_gamewindows_code_reads(self):
        # Its binding casts the root to RelativeLayout and finds a View, an ImageView and a View by
        # id; its code reads the fill's width and the track's height and sets the fill's height.
        root = ET.parse(RES / 'layout/layout_brightness.xml').getroot()
        self.assertEqual(root.tag, 'RelativeLayout')
        self.assertEqual(root.get(ANDROID + 'background'), '@drawable/shape_brightness_out')
        self.assertEqual([(child.tag, child.get(ANDROID + 'id')) for child in root],
                         [('View', '@+id/v_inner'), ('View', '@+id/br'), ('ImageView', '@+id/iv_img')])
        track, fill, icon = list(root)
        self.assertEqual((track.get(ANDROID + 'layout_width'), track.get(ANDROID + 'layout_height'),
                          track.get(ANDROID + 'layout_marginBottom')), ('11.77pt', '529pt', '75.34pt'))
        self.assertEqual((fill.get(ANDROID + 'layout_width'), fill.get(ANDROID + 'layout_height'),
                          fill.get(ANDROID + 'layout_marginBottom')), ('113.03pt', '113.03pt', '18.84pt'))
        for view in (track, fill):
            self.assertEqual(view.get(ANDROID + 'layout_alignParentBottom'), 'true')
            self.assertEqual(view.get(ANDROID + 'layout_centerHorizontal'), 'true')
        self.assertEqual(fill.get(ANDROID + 'background'), '@drawable/shape_brightness_mid')
        self.assertEqual(track.get(ANDROID + 'background'), '@drawable/shape_brightness_inner')
        # The icon is last, so on top, and covers the whole window: its picture is the grille and the label.
        self.assertEqual((icon.get(ANDROID + 'layout_width'), icon.get(ANDROID + 'layout_height'),
                          icon.get(ANDROID + 'scaleType')), ('match_parent', 'match_parent', 'fitXY'))
        self.assertEqual({k for k in icon.attrib if 'margin' in k or 'align' in k}, set())
        # No view of another kind, no code, nothing clickable.
        self.assertEqual({k.split('}')[1] for view in root.iter() for k in view.attrib} & {'onClick', 'clickable', 'focusable'}, set())

    def test_a_map_names_every_entry_so_android_hands_the_views_over_under_gamewindows_ids(self):
        # 0.10.5 had no map: Android gave the layout's views the overlay's own ids and GameWindow
        # crashed with "Missing required view with ID: com.ayaneo.gamewindow:id/br" (DMG, 2026-12-22).
        overlay = ET.parse(STRIP / 'AndroidManifest.xml').getroot().find('overlay')
        self.assertEqual(overlay.get(ANDROID + 'resourcesMap'), '@xml/wheel_strip_map')
        root = ET.parse(RES / 'xml/wheel_strip_map.xml').getroot()
        self.assertEqual(root.tag, 'overlay')
        self.assertEqual({child.tag for child in root}, {'item'})
        pairs = [(item.get('target'), item.get('value')) for item in root]
        # Each entry stands for GameWindow's entry of the same name, and for nothing else.
        for target, value in pairs:
            self.assertEqual(value, '@' + target)
            self.assertEqual(set(root[0].attrib), {'target', 'value'})
        files = {(p.parent.name.split('-')[0] + '/' + p.stem) for p in RES.rglob('*.xml') if p.parent.name not in ('xml', 'values')}
        layout = ET.parse(RES / 'layout/layout_brightness.xml').getroot()
        ids = {'id/' + view.get(ANDROID + 'id').split('/')[1] for view in layout}
        self.assertEqual(ids, {'id/br', 'id/iv_img', 'id/v_inner'})
        # The picker's layouts: every view id in them, and every attribute that is GameWindow's own.
        attrs = set()
        for name in ('layout_magic', 'item_magic'):
            for view in ET.parse(RES / 'layout' / (name + '.xml')).getroot().iter():
                if view.get(ANDROID + 'id'):
                    ids.add('id/' + view.get(ANDROID + 'id').split('/')[1])
                attrs |= {'attr/' + key.split('}')[1] for key in view.attrib if key.startswith(APP)}
        self.assertEqual(len(ids), 19)
        self.assertEqual(len(attrs), 9)
        declared = {'attr/' + attr.get('name') for attr in ET.parse(RES / 'values/attrs.xml').getroot()}
        self.assertEqual(declared, attrs)
        # With a map only what it lists is overlaid: every picture, the layouts, the ids and the attributes.
        self.assertEqual(sorted(target for target, value in pairs), sorted(files | ids | attrs))
        self.assertEqual(len(pairs), 14 + len(PICKER_FILES) - 3 + 16 + 9)
        # No fixed numbers anywhere: the map does the translating.
        self.assertEqual([p.name for p in (RES / 'values').iterdir()], ['attrs.xml'])
        self.assertNotIn('<public', (RES / 'values/attrs.xml').read_text())
        # The typeface and its licence are the overlay's own and stand for nothing of GameWindow's.
        self.assertFalse([target for target, value in pairs if target.startswith(('font/', 'raw/'))])

    def test_gamewindow_gets_one_grille_per_function_and_no_track(self):
        # GameWindow has its six level icons for xxxhdpi alone. Android takes an overlay's entry only
        # when its configuration is the same or better, so a plain 'drawable' copy is ignored (seen on
        # the DMG with 0.10.3: the speaker icon stayed). The other pictures are plain in GameWindow.
        volume = {(RES / ('drawable-xxxhdpi/img_volum_%s.xml' % level)).read_text() for level in ('low', 'mid', 'high')}
        brightness = {(RES / ('drawable-xxxhdpi/img_brightness_%s.xml' % level)).read_text() for level in ('low', 'mid', 'high')}
        brightness.add((RES / 'drawable/img_brightness_for_float.xml').read_text())
        self.assertEqual((len(volume), len(brightness)), (1, 1))
        self.assertNotEqual(volume, brightness)
        shape = ET.parse(RES / 'drawable/shape_brightness_inner.xml').getroot()
        self.assertEqual((shape.tag, shape.find('solid').get(ANDROID + 'color')), ('shape', '#00000000'))

    def test_the_colours_are_the_dot_matrix_themes(self):
        palette = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/Palette.java').read_text()
        classic = palette.split('new Palette("classic", "Dot Matrix",', 1)[1].split(')', 1)[0]
        theme = {int(v, 16) for v in re.findall(r'0x([0-9A-Fa-f]{6})', classic)}
        used = set()
        pictures = sorted(list(RES.rglob('drawable*/*.xml')) + list(RES.rglob('mipmap*/*.xml')) + list(RES.rglob('layout/*.xml')))
        self.assertEqual(len(pictures), 29)
        for path in pictures:
            colours = re.findall(r'(?:color|fillColor|textColor)="(#[0-9A-Fa-f]+)"', path.read_text())
            if path.parent.name != 'layout' or 'magic' in path.name:
                self.assertTrue(colours, path)
            for colour in colours:
                # Solid colours of the theme, or nothing at all.
                if colour == '#00000000':
                    continue
                self.assertTrue(colour.startswith('#FF') and len(colour) == 9, colour)
                used.add(int(colour[3:], 16))
        self.assertTrue(used <= theme, used - theme)
        self.assertIn(0x9BBC0F, used)

    def test_each_fifteenth_of_the_level_lights_one_block_and_mute_lights_none(self):
        grille = rects(RES / 'drawable-xxxhdpi/img_volum_mid.xml')
        heights = []
        for step in range(16):
            segments = lit(grille, step / 15)
            self.assertEqual(len(segments), step)
            heights += [low - high for high, low in segments]
            # The fill's edge is hidden behind a gap, with a margin for rounding to pixels.
            self.assertTrue(edge_is_hidden(grille, step / 15, 1.5), step)
        # Every block the same, a fifteenth of the track apart.
        self.assertLess(max(heights) - min(heights), 0.021)
        self.assertAlmostEqual(heights[0], 529 / 15 - 5.6, delta=0.011)
        full = lit(grille, 1.0)
        for (high, low), (next_high, next_low) in zip(full, full[1:]):
            self.assertAlmostEqual(low - next_low, 529 / 15, delta=0.011)

    def test_brightness_has_thin_rows_and_every_click_that_shows_lights_two_more(self):
        grille = rects(RES / 'drawable/img_brightness_for_float.xml')
        self.assertEqual(lit(grille, 0.0), [])
        full = lit(grille, 1.0)
        self.assertEqual(len(full), 46)
        heights = [low - high for high, low in full]
        self.assertLess(max(heights) - min(heights), 0.021)
        self.assertLess(heights[0], 7.5)
        # GameWindow moves the setting by 10, from the DMG's lowest, 5 (seen on the DMG: 45 after four
        # clicks), and shows 1 for 15 and less, 255 for 245 and more (seen with 0.10.6: the first
        # click from the lowest moved nothing, the second lit about six of the 60 even rows).
        settings = list(range(5, 256, 10))
        shown = [255 if value >= 245 else 1 if value <= 15 else value for value in settings]
        counts = [len(lit(grille, level / 255)) for level in shown]
        # Empty at the two lowest, then two rows more with every click, full at the two highest
        # (0.10.7 showed all of the fill: five rows at the first step shown, four at the last).
        self.assertEqual(counts, [0, 0] + list(range(2, 46, 2)) + [46, 46])
        # At every level shown the fill's edge is behind a gap or the panel: only whole rows are lit.
        for level in shown:
            self.assertTrue(edge_is_hidden(grille, level / 255, 1.5), level)
        # Both ends of the slot are behind the frame, drawn thicker there, with the panel's margin
        # between it and the first and the last row: the slot that shows is the part that fills.
        # (0.10.8 to 0.10.10 had the panel's colour there, which read as a part of the bar in another colour.)
        panel = rects(RES / 'drawable/shape_brightness_out.xml')
        frame, slot = panel[1], panel[3]
        first, last = full[0][1], full[-1][0]
        thick = sorted((r for r in grille if r[4] == '306230' and r[3] - r[1] > 20 and r[1] < slot[3]), key=lambda r: -r[1])
        self.assertEqual(len(thick), 2)
        lower, upper = thick
        for end in thick:
            self.assertAlmostEqual(end[0], frame[0], delta=0.01)
            self.assertAlmostEqual(end[2], frame[2], delta=0.01)
        self.assertAlmostEqual(lower[1], first + 6.6, delta=0.05)
        self.assertAlmostEqual(lower[3], frame[3], delta=0.01)
        self.assertAlmostEqual(upper[3], last - 6.6, delta=0.05)
        self.assertAlmostEqual(upper[1], frame[1], delta=0.01)
        margins = sorted((r for r in grille if r[4] == '0D210F' and abs(r[3] - r[1] - 6.6) < 0.01 and r[1] < slot[3]), key=lambda r: -r[1])
        self.assertEqual([(round(r[1], 2), round(r[3], 2)) for r in margins],
                         [(round(first, 2), round(first + 6.6, 2)), (round(last - 6.6, 2), round(last, 2))])
        for margin in margins:
            self.assertAlmostEqual(margin[0], frame[0] + 5.6, delta=0.01)
            self.assertAlmostEqual(margin[2], frame[2] - 5.6, delta=0.01)
        # They are drawn last over the slot, so nothing of the fill shows beyond the rows.
        self.assertGreater(grille.index(lower), max(grille.index(r) for r in grille if r[4] == '09170A'))
        # The volume bar keeps its whole slot.
        self.assertFalse([r for r in rects(RES / 'drawable-xxxhdpi/img_volum_mid.xml') if r[4] == '306230' and r[3] - r[1] > 20 and r[1] < slot[3]])

    def test_both_margins_beside_the_slot_are_covered_over_the_fill(self):
        # 0.10.9 on the DMG: the fill, placed in its own view, lay one pixel left of the rows drawn
        # over it, and one lit column showed along the slot's left edge.
        G = GENERATOR
        first = G.FILL_BOTTOM - G.FILL_W - G.TRACK_H * G.BRIGHT_FROM / 255 - G.ROW_GAP / 2
        last = G.FILL_BOTTOM - G.FILL_W - G.TRACK_H * G.BRIGHT_TO / 255 + G.ROW_GAP / 2
        # Along the whole slot for the volume, along the part that shows for the brightness.
        for name, top, bottom in (('drawable-xxxhdpi/img_volum_mid.xml', G.SLOT_TOP, G.SLOT_BOTTOM),
                                  ('drawable-xxxhdpi/img_brightness_mid.xml', last, first)):
            covers = [r for r in rects(RES / name) if r[4] == G.SURFACE
                      and abs(r[1] - (top - G.MARGIN)) < 0.01 and abs(r[3] - (bottom + G.MARGIN)) < 0.01]
            self.assertEqual(sorted((round(r[0], 2), round(r[2], 2)) for r in covers),
                             [(35.6, 42.2), (108.8, 115.4)], name)
            # They reach from the frame to the slot on each side.
            self.assertAlmostEqual(covers[0][0], G.PANEL_LEFT + G.UNIT)
            self.assertAlmostEqual(covers[0][2], G.SLOT_LEFT)

    def test_at_the_top_the_fill_ends_behind_the_panel(self):
        for name in ('drawable-xxxhdpi/img_volum_high.xml', 'drawable-xxxhdpi/img_brightness_high.xml'):
            self.assertTrue(edge_is_hidden(rects(RES / name), 1.0, 1.5), name)

    def test_the_panel_is_narrower_than_the_strips_window_with_the_same_margin_on_all_four_sides(self):
        window_w, window_h = 151.0, 679.0
        items = rects(RES / 'drawable/shape_brightness_out.xml')
        self.assertEqual(len(items), 4)
        for left, top, right, bottom, colour in items:
            self.assertGreaterEqual(left, 30)
            self.assertLessEqual(right, window_w - 24)
            self.assertLess(left, right)
            self.assertLess(bottom, window_h - 100)
        shadow, frame, surface, slot = items
        # The slot is exactly where the fill can show, from the first block's foot to the last one's top.
        fill = ET.parse(RES / 'drawable/shape_brightness_mid.xml').getroot().findall('item')
        self.assertEqual(len(fill), 1)
        fill_left = (window_w - 113.03) / 2
        self.assertAlmostEqual(slot[0], fill_left + pt(fill[0].get(ANDROID + 'left')), delta=0.05)
        self.assertAlmostEqual(window_w - slot[2], fill_left + pt(fill[0].get(ANDROID + 'right')), delta=0.05)
        # A bar of the track's height standing on the line the lit part starts at: the view cuts it
        # to its own height, and at mute all of it is above the view.
        self.assertIsNone(fill[0].get(ANDROID + 'top'))
        self.assertEqual((fill[0].get(ANDROID + 'gravity'), fill[0].get(ANDROID + 'height')), ('bottom', '529pt'))
        lit_from = window_h - 18.84 - pt(fill[0].get(ANDROID + 'bottom'))
        self.assertGreater(pt(fill[0].get(ANDROID + 'bottom')), 113.03)
        self.assertAlmostEqual(slot[3], lit_from, delta=0.05)
        blocks = lit(rects(RES / 'drawable-xxxhdpi/img_volum_high.xml'), 1.0)
        self.assertAlmostEqual(slot[1], blocks[-1][0], delta=0.05)
        # 0.10.3 had twice the margin above and below: a wide gap at full volume.
        for index, sign in ((0, 1), (1, 1), (2, -1), (3, -1)):
            self.assertAlmostEqual(sign * (slot[index] - surface[index]), 6.6, delta=0.05)
            self.assertAlmostEqual(sign * (surface[index] - frame[index]), 5.6, delta=0.05)

    def test_the_label_sits_under_the_bar_inside_the_strips_window(self):
        frame = rects(RES / 'drawable/shape_brightness_out.xml')[1]
        # Both labels are dark with light drawing, as the "EQ" block is on the other devices.
        for name, rows, ground in (('drawable-xxxhdpi/img_volum_low.xml', GENERATOR.EQ, '0D210F'),
                                   ('drawable/img_brightness_for_float.xml', GENERATOR.SUN, '0D210F')):
            shadow, edge, inside = rects(RES / name)[-3:]
            self.assertEqual((edge[4], inside[4]), ('306230', ground))
            # As wide as the bar's panel, below it, and all of it (shadow too) inside the window.
            self.assertAlmostEqual(edge[0], frame[0], delta=0.05)
            self.assertAlmostEqual(edge[2], frame[2], delta=0.05)
            self.assertGreaterEqual(edge[1], frame[3] + 5.6)
            self.assertLessEqual(shadow[3], 679.0)
            self.assertLessEqual(shadow[2], 151.0)
            root = ET.parse(RES / name).getroot()
            vectors = [item for item in root.findall('item') if item.find('vector') is not None]
            self.assertEqual(len(vectors), 1)
            item, vector = vectors[0], vectors[0].find('vector')
            # One square per pixel of the drawing, square pixels, inside the label's face.
            self.assertEqual(vector.find('path').get(ANDROID + 'pathData').count('M'), sum(row.count('#') for row in rows))
            self.assertEqual({len(row) for row in rows}, {len(rows[0])})
            self.assertEqual((int(vector.get(ANDROID + 'viewportWidth')), int(vector.get(ANDROID + 'viewportHeight'))),
                             (len(rows[0]), len(rows)))
            wide, high = pt(vector.get(ANDROID + 'width')), pt(vector.get(ANDROID + 'height'))
            self.assertAlmostEqual(wide / len(rows[0]), high / len(rows), delta=0.01)
            left, top = pt(item.get(ANDROID + 'left')), pt(item.get(ANDROID + 'top'))
            self.assertAlmostEqual(left + wide + pt(item.get(ANDROID + 'right')), 151.0, delta=0.02)
            self.assertAlmostEqual(top + high + pt(item.get(ANDROID + 'bottom')), 679.0, delta=0.02)
            self.assertGreaterEqual(left, inside[0] + 2)
            self.assertLessEqual(left + wide, inside[2] - 2)
            self.assertGreaterEqual(top, inside[1] + 2)
            self.assertLessEqual(top + high, inside[3] - 2)
            # Centred.
            self.assertAlmostEqual(left - inside[0], inside[2] - left - wide, delta=0.05)
            self.assertAlmostEqual(top - inside[1], inside[3] - top - high, delta=0.05)


class WheelPickerOverlayTests(unittest.TestCase):
    """The function picker (long press on the wheel): GameWindow's two layouts in the retro look."""

    def layouts(self):
        return (ET.parse(RES / 'layout/layout_magic.xml').getroot(), ET.parse(RES / 'layout/item_magic.xml').getroot())

    def test_both_layouts_are_gamewindows_own_view_for_view_and_constraint_for_constraint(self):
        picker, row = self.layouts()
        self.assertEqual(structure(picker), GAMEWINDOW_PICKER)
        self.assertEqual(structure(row), GAMEWINDOW_PICKER_ROW)
        # The classes GameWindow's code casts to, under their full names.
        tags = {view.tag for root in (picker, row) for view in root.iter()}
        self.assertEqual(tags, {'androidx.constraintlayout.widget.ConstraintLayout', 'androidx.recyclerview.widget.RecyclerView',
                                'View', 'ImageView', 'TextView'})
        self.assertEqual(picker.tag, 'androidx.constraintlayout.widget.ConstraintLayout')
        self.assertEqual(row.tag, 'androidx.constraintlayout.widget.ConstraintLayout')

    def test_sizes_margins_and_backgrounds_are_gamewindows_own(self):
        views = {view.get(ANDROID + 'id').split('/')[1]: view for root in self.layouts() for view in root.iter() if view.get(ANDROID + 'id')}
        self.assertEqual(set(views), set(GAMEWINDOW_PICKER_SIZES))
        for ident, view in views.items():
            self.assertEqual((view.get(ANDROID + 'layout_width'), view.get(ANDROID + 'layout_height')), GAMEWINDOW_PICKER_SIZES[ident], ident)
            margins = {key.split('}')[1]: value for key, value in view.attrib.items() if 'layout_margin' in key}
            self.assertEqual(margins, GAMEWINDOW_PICKER_MARGINS.get(ident, {}), ident)
            self.assertEqual(view.get(ANDROID + 'background'), GAMEWINDOW_PICKER_BACKGROUNDS.get(ident), ident)
        # The row takes the focus the wheel moves, the parts that never did still do not.
        self.assertEqual((views['magic_item'].get(ANDROID + 'focusable'), views['magic_item'].get(ANDROID + 'focusableInTouchMode')), ('true', 'true'))
        for ident in ('v_dismiss', 'tv_title', 'cl_desc'):
            self.assertEqual(views[ident].get(ANDROID + 'focusable'), 'false', ident)
        self.assertEqual(views['rv_magic'].get(ANDROID + 'clipChildren'), 'false')
        # The row's icon has no picture of its own: GameWindow sets it. Nothing is clickable by the layout.
        self.assertIsNone(views['iv'].get(ANDROID + 'src'))
        self.assertEqual({key.split('}')[1] for view in views.values() for key in view.attrib} & {'onClick', 'clickable'}, set())

    def test_the_text_is_light_on_the_dark_panel_in_the_apps_typeface(self):
        texts = [view for root in self.layouts() for view in root.iter('TextView')]
        self.assertEqual(len(texts), 5)
        for view in texts:
            self.assertEqual(view.get(ANDROID + 'textColor'), '#FFE0F0B2')
            self.assertEqual(view.get(ANDROID + 'fontFamily'), '@font/jersey15')
            # A pixel face: no made-up bold.
            self.assertIsNone(view.get(ANDROID + 'textStyle'))
            self.assertTrue(28 <= pt(view.get(ANDROID + 'textSize')) <= 40)
        # The title is GameWindow's own word; every other text is set by its code.
        self.assertEqual([view.get(ANDROID + 'text') for view in texts], ['MagicSwitch', None, None, None, None])
        self.assertEqual((RES / 'font/jersey15.ttf').read_bytes(), (ROOT / 'app/src/main/assets/fonts/Jersey15-Regular.ttf').read_bytes())
        self.assertEqual((RES / 'raw/jersey15_ofl.txt').read_bytes(), (ROOT / 'app/src/main/assets/fonts/Jersey15-OFL.txt').read_bytes())

    def test_the_panel_is_square_dark_and_framed_and_the_rows_stay_inside_the_frame(self):
        items = ET.parse(RES / 'drawable/shape_magic_bg.xml').getroot().findall('item')
        self.assertEqual([item.find('shape/solid').get(ANDROID + 'color') for item in items], ['#FF306230', '#FF0D210F'])
        self.assertEqual({items[1].get(ANDROID + side) for side in ('left', 'top', 'right', 'bottom')}, {'5.6pt'})
        self.assertNotIn('corners', (RES / 'drawable/shape_magic_bg.xml').read_text())
        for name, foot in (('selector_magic_main_item', None), ('selector_magic_main_item_bottom', '5.6pt')):
            states = ET.parse(RES / 'drawable' / (name + '.xml')).getroot().findall('item')
            self.assertEqual([state.get(ANDROID + 'state_focused') for state in states], ['true', None])
            lit_row, bar = states[0].find('layer-list').findall('item')
            for layer in (lit_row, bar):
                self.assertEqual((layer.get(ANDROID + 'left'), layer.get(ANDROID + 'right'), layer.get(ANDROID + 'bottom')), ('5.6pt', '5.6pt', foot))
            self.assertEqual(lit_row.find('shape/solid').get(ANDROID + 'color'), '#FF18381A')
            self.assertEqual((bar.find('shape/solid').get(ANDROID + 'color'), bar.get(ANDROID + 'gravity'), bar.get(ANDROID + 'width')),
                             ('#FF9BBC0F', 'left', '11.2pt'))
            self.assertEqual(states[1].find('shape/solid').get(ANDROID + 'color'), '#00000000')
        # The mark on the function in use: a lit square, not GameWindow's green circle.
        dot = ET.parse(RES / 'drawable/shape_green_dot.xml').getroot()
        self.assertEqual((dot.get(ANDROID + 'shape'), dot.find('solid').get(ANDROID + 'color')), (None, '#FF9BBC0F'))

    def test_every_function_has_a_light_pixel_icon_stored_the_way_gamewindow_stores_its_own(self):
        # GameWindow has these for xxxhdpi alone (and black, which a dark panel would hide).
        icons = sorted(p.stem for p in (RES / 'mipmap-xxxhdpi').iterdir())
        self.assertEqual(icons, ['img_magic_custom', 'img_magic_dot', 'img_magic_down', 'img_magic_fan', 'img_magic_light',
                                 'img_magic_performance', 'img_magic_retroarch', 'img_magic_shack', 'img_magic_up', 'img_magic_volume'])
        self.assertEqual([p.name for p in RES.iterdir() if p.name.startswith('mipmap')], ['mipmap-xxxhdpi'])
        sizes = {'img_magic_up': ('32pt', '50pt'), 'img_magic_down': ('32pt', '50pt'), 'img_magic_dot': ('32pt', '31pt')}
        drawings = dict(GENERATOR.ICONS, img_magic_up=GENERATOR.ARROW, img_magic_down=GENERATOR.ARROW[::-1], img_magic_dot=GENERATOR.DOT)
        for name in icons:
            vector = ET.parse(RES / 'mipmap-xxxhdpi' / (name + '.xml')).getroot()
            rows = drawings[name]
            self.assertEqual(vector.tag, 'vector')
            self.assertEqual((vector.get(ANDROID + 'width'), vector.get(ANDROID + 'height')), sizes.get(name, ('36pt', '36pt')), name)
            self.assertEqual({len(row) for row in rows}, {len(rows[0])}, name)
            self.assertEqual((int(vector.get(ANDROID + 'viewportWidth')), int(vector.get(ANDROID + 'viewportHeight'))), (len(rows[0]), len(rows)))
            path = vector.find('path')
            self.assertEqual(path.get(ANDROID + 'fillColor'), '#FF9BBC0F')
            self.assertEqual(path.get(ANDROID + 'pathData').count('M'), sum(row.count('#') for row in rows))
            self.assertGreater(sum(row.count('#') for row in rows), 15, name)
        # Up and down are one drawing, turned over; no two functions share a drawing.
        self.assertEqual(len({tuple(rows) for rows in GENERATOR.ICONS.values()}), len(GENERATOR.ICONS))

    def test_the_longest_names_fit_on_one_line_clear_of_the_mark_and_of_the_frame(self):
        # 0.10.9 on the DMG: "Performance" broke onto two lines at 38pt, and "Previous Shader" touched
        # the help panel's right side. Widths in this typeface, measured per 1pt of text size.
        per_point = {'Performance': 4.82, 'Previous Shader': 6.08}
        picker, row = self.layouts()
        views = {view.get(ANDROID + 'id').split('/')[1]: view for root in (picker, row) for view in root.iter() if view.get(ANDROID + 'id')}
        size = pt(views['tv'].get(ANDROID + 'textSize'))
        self.assertEqual(size, 32)
        # The name starts after the icon; the mark of the function in use starts 50 from the row's end.
        start = 30 + 36 + 24
        self.assertLess(start + per_point['Performance'] * size, pt(views['magic_item'].get(ANDROID + 'layout_width')) - 30 - 20)
        for ident in ('tv_01', 'tv_02', 'tv_03'):
            size = pt(views[ident].get(ANDROID + 'textSize'))
            self.assertEqual(size, 30)
            # The line starts after the column of arrows; it keeps its 16 from the frame's inner edge.
            start = 12 + 72 + 16
            self.assertLessEqual(start + per_point['Previous Shader'] * size, pt(views['cl_desc'].get(ANDROID + 'layout_width')) - 5.6 - 16)

    def test_a_row_has_the_lists_width_written_out(self):
        # GameWindow rebuilds the two rows whose mark changes when a function is chosen. With
        # match_parent they came back as wide as icon and mark, without the name (DMG, 0.10.9, video).
        picker, row = self.layouts()
        views = {view.get(ANDROID + 'id').split('/')[1]: view for view in picker.iter() if view.get(ANDROID + 'id')}
        self.assertEqual(row.get(ANDROID + 'layout_width'), views['bl_01'].get(ANDROID + 'layout_width'))
        self.assertEqual(row.get(ANDROID + 'layout_width'), '300pt')
        # The list fills the panel, which has no padding of its own.
        self.assertEqual(views['rv_magic'].get(ANDROID + 'layout_width'), '0pt')
        self.assertFalse([key for key in views['bl_01'].attrib if 'padding' in key])

    def test_the_arrows_stand_on_the_help_panels_own_background(self):
        column = ET.parse(RES / 'drawable/shape_magic_desc_left.xml').getroot()
        self.assertEqual(column.find('solid').get(ANDROID + 'color'), '#00000000')
        self.assertEqual(len(list(column)), 1)

    def test_gamewindows_layout_attributes_are_declared_as_it_declares_them_and_in_its_order(self):
        attrs = {attr.get('name'): attr for attr in ET.parse(RES / 'values/attrs.xml').getroot()}
        for name, attr in attrs.items():
            enums = [(e.get('name'), e.get('value')) for e in attr.findall('enum')]
            if name == 'layout_constrainedHeight':
                self.assertEqual((attr.get('format'), enums), ('boolean', []))
            elif name == 'layout_constraintHeight_max':
                self.assertEqual((attr.get('format'), enums), ('dimension', [('wrap', '-2')]))
            else:
                self.assertEqual((attr.get('format'), enums), ('reference', [('parent', '0')]), name)
        # Android reads a view's attributes in the order of their numbers. Both GameWindow and the
        # build tool number attributes by name, so the nine keep the order GameWindow's code expects
        # (its numbers, 1.5.110: 0x7f040156, 15d, 15e, 163, 16a, 176, 177, 17a, 17b).
        gamewindow = {'layout_constrainedHeight': 0x7f040156, 'layout_constraintBottom_toBottomOf': 0x7f04015d,
                      'layout_constraintBottom_toTopOf': 0x7f04015e, 'layout_constraintEnd_toEndOf': 0x7f040163,
                      'layout_constraintHeight_max': 0x7f04016a, 'layout_constraintStart_toEndOf': 0x7f040176,
                      'layout_constraintStart_toStartOf': 0x7f040177, 'layout_constraintTop_toBottomOf': 0x7f04017a,
                      'layout_constraintTop_toTopOf': 0x7f04017b}
        self.assertEqual(set(attrs), set(gamewindow))
        self.assertEqual(sorted(attrs), sorted(attrs, key=gamewindow.get))


HARNESS = r"""
package dev.dmgaudio.fix;
public final class StripHarness {
    public static void main(String[] a) {
        if (a[0].equals("tap")) System.out.println(java.util.Arrays.toString(VolumeBar.stripTap(Integer.parseInt(a[1]), Integer.parseInt(a[2]), Integer.parseInt(a[3]))));
        else if (a[0].equals("unit")) System.out.println(VolumeBar.stripUnit(Integer.parseInt(a[1]), Integer.parseInt(a[2]), Integer.parseInt(a[3])));
        else if (a[0].equals("in")) System.out.println(VolumeBar.stripIn(a.length == 1 ? null : a[1]));
        else System.out.println(VolumeBar.STRIP_WIDE + " " + VolumeBar.STRIP_HIGH + " " + VolumeBar.STRIP_EDGE + " " + VolumeBar.STRIP_TAP_TOP + " " + VolumeBar.STRIP_SHOWN_MS + " " + VolumeBar.STRIP_PACKAGE + " " + VolumeBar.GAMEWINDOW + " " + VolumeBar.STRIP_LAYOUT + " " + VolumeBar.STRIP_LAYOUT_FILE);
    }
}
"""


class WheelStripTapTests(unittest.TestCase):
    """The app's unseen touch area over the strip's "EQ" label, on the DMG with the overlay in use."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which('java'):
            raise unittest.SkipTest('A host JDK is needed for the touch area checks')
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        harness = Path(cls.folder.name) / 'StripHarness.java'
        harness.write_text(HARNESS)
        cls.classes = Path(cls.folder.name) / 'classes'
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(cls.classes), str(JAVA / 'VolumeBar.java'),
                        str(harness)], check=True, capture_output=True)

    def call(self, *arguments):
        return subprocess.run(['java', '-cp', str(self.classes), 'dev.dmgaudio.fix.StripHarness',
                               *map(str, arguments)], capture_output=True, text=True, check=True).stdout.rstrip('\n')

    def test_the_apps_numbers_are_the_generators_and_gamewindows(self):
        g = GENERATOR
        self.assertEqual(self.call('constants'), '151.0 679.0 20 %s 2000 dev.dmgaudio.fix.wheelstrip com.ayaneo.gamewindow layout_brightness res/layout/layout_brightness.xml' % (
            round(g.PANEL_BOTTOM + g.UNIT, 2)))
        self.assertIn('WHEEL_STRIP_PACKAGE=dev.dmgaudio.fix.wheelstrip\n', BACKEND)
        self.assertEqual(ET.parse(STRIP / 'AndroidManifest.xml').getroot().get('package'), 'dev.dmgaudio.fix.wheelstrip')
        self.assertTrue((RES / 'layout/layout_brightness.xml').is_file())
        # GameWindow's own copy of the layout is stored under a shortened name, in both of its files.
        built = ROOT / 'app/src/main/assets/payload/overlay/wheel-strip.apk'
        if built.is_file():
            with zipfile.ZipFile(built) as archive:
                files = [name for name in archive.namelist() if name.startswith('res/')]
            # A copy built from these sources (everything but the attribute list, which has no file of its own) keeps the layout's full name.
            if len(files) == 12 + len(PICKER_FILES) - 1:
                self.assertIn('res/layout/layout_brightness.xml', files)

    def test_the_unit_follows_gamewindows_own_sum(self):
        # 1920 x 1080 at 540 dp or more: 72 units are 72 pixels. The DMG (1240 x 1080, between 426 and
        # 480 dp): 64.07, which puts the strip at 1089..1223 px, as measured on the device.
        self.assertEqual(float(self.call('unit', 1920, 1080, 320)), 72.0)
        for dpi in (360, 380, 400, 404):
            unit = float(self.call('unit', 1240, 1080, dpi))
            self.assertAlmostEqual(unit, 64.07, delta=0.01)
            self.assertEqual((int(unit * 151 / 72), int(unit * 20 / 72)), (134, 17))
        self.assertEqual(float(self.call('unit', 1080, 1240, 400)), float(self.call('unit', 1240, 1080, 400)))
        self.assertEqual(self.call('tap', 0, 0, 400), 'null')
        self.assertEqual(self.call('tap', 1240, 1080, 0), 'null')

    def test_on_the_dmg_the_touch_area_is_the_strips_width_from_under_the_bar_to_its_foot(self):
        # The label alone, with a few pixels round it, was easy to miss outside games (DMG, 0.10.6).
        g = GENERATOR
        wide, high, from_right, below_middle = map(int, self.call('tap', 1240, 1080, 400).strip('[]').split(', '))
        scale = float(self.call('unit', 1240, 1080, 400)) / 72
        # The strip's window: 134 x 604 px, 17 px from the right edge, centred.
        strip_left, strip_top = 1240 - 17 - 134, (1080 - 604) / 2
        left, top = 1240 - from_right - wide, 540 + below_middle - high / 2
        self.assertAlmostEqual(left, strip_left, delta=1.5)
        self.assertAlmostEqual(left + wide, strip_left + 134, delta=1.5)
        self.assertAlmostEqual(top + high, strip_top + 604, delta=1.5)
        # All of the label is in it, and nothing of the bar: it starts where the panel's shadow ends.
        self.assertAlmostEqual(top, strip_top + (g.PANEL_BOTTOM + g.UNIT) * scale, delta=1.5)
        self.assertLess(top, strip_top + g.LABEL_TOP * scale)
        self.assertGreater(top + high, strip_top + (g.LABEL_BOTTOM + g.UNIT) * scale)
        self.assertGreater(top, strip_top + g.PANEL_BOTTOM * scale)

    def test_the_strip_counts_as_restyled_only_when_its_layout_is_read_from_the_overlay(self):
        self.assertEqual(self.call('in', 'res/layout/layout_brightness.xml'), 'true')
        # GameWindow's own copy (1.5.110), anything else, and nothing.
        self.assertEqual(self.call('in', 'res/LE.xml'), 'false')
        self.assertEqual(self.call('in', 'res/layout/layout_magic.xml'), 'false')
        self.assertEqual(self.call('in'), 'false')

    def test_the_service_draws_nothing_over_the_restyled_strip_and_only_on_the_dial_device(self):
        service = (JAVA / 'VolumeBarService.java').read_text()
        check = service.split('private boolean strip() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (!dial) return false;', check)
        self.assertTrue(check.lstrip().startswith('if (!dial) return false;'))
        # The overlay must be installed, and GameWindow's strip layout must be read from it.
        self.assertIn('getPackageManager().getPackageInfo(VolumeBar.STRIP_PACKAGE, 0);', check)
        self.assertIn('createPackageContext(VolumeBar.GAMEWINDOW, 0).getResources()', check)
        self.assertIn('theirs.getIdentifier(VolumeBar.STRIP_LAYOUT, "layout", VolumeBar.GAMEWINDOW)', check)
        self.assertIn('stripSeen = VolumeBar.stripIn(value.string == null ? null : value.string.toString());', check)
        self.assertEqual(check.count('return false;'), 3)
        # Read only: no code of GameWindow is loaded and nothing is asked of it.
        self.assertNotIn('CONTEXT_INCLUDE_CODE', service)
        # Used in one place: the dial device's volume follower.
        self.assertEqual(service.count('strip()'), 2)
        self.assertEqual(service.count('showStripTap()'), 2)
        follower = service.split('private void followVolume() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertTrue(follower.lstrip().startswith('if (!dial || volumeChanged != null) return;'))
        self.assertIn('if (intent.getIntExtra(VolumeBar.VOLUME_STREAM, -1) != AudioManager.STREAM_MUSIC) return;\n                if (strip()) showStripTap(); else showBar();', follower)
        tap = service.split('private void showStripTap() {', 1)[1].split('\n    }\n', 1)[0]
        # A plain view with a click and no picture; touches beside it pass through.
        self.assertIn('View tap = new View(this);', tap)
        self.assertNotIn('setBackground', tap)
        self.assertNotIn('BarView', tap)
        self.assertIn('FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL', tap)
        self.assertIn('params.gravity = Gravity.RIGHT | Gravity.CENTER_VERTICAL;', tap)
        self.assertIn('tap.setOnClickListener(view -> openEq());', tap)
        self.assertIn('handler.postDelayed(hide, VolumeBar.STRIP_SHOWN_MS);', tap)
        self.assertIn('if (bar != null) hideBar();', tap)
        # It goes with everything else the service shows, and never stays under the bar.
        hide = service.split('private void hideBar() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('windows.removeViewImmediate(stripTap);', hide)
        self.assertIn('stripTap = null;', hide)
        self.assertIn('private void showBar() {\n        if (stripTap != null) hideBar();', service)

    def test_the_app_may_see_gamewindow_and_its_own_overlay_and_no_other_package(self):
        manifest = ET.parse(ROOT / 'app/src/main/AndroidManifest.xml').getroot()
        queries = manifest.findall('queries')
        self.assertEqual(len(queries), 1)
        self.assertEqual([(child.tag, child.get(ANDROID + 'name')) for child in queries[0]],
                         [('package', 'com.ayaneo.gamewindow'), ('package', 'dev.dmgaudio.fix.wheelstrip')])


THEMES = ['classic', 'amber', 'rust', 'cocoa', 'captain', 'pocket', 'ice', 'grape']
# The seasonal themes (2026-12-24) follow the eight, in the app's list and in the DMG's.
SEASONAL = ['candy', 'lights', 'snow', 'tree', 'santa', 'ginger', 'nephew', 'wine']
PACKAGE = 'dev.dmgaudio.fix.wheelstrip'


class WheelStripThemeTests(unittest.TestCase):
    """One overlay per theme of the app; the DMG gets the one for the theme chosen in the app."""

    def test_the_themes_are_the_apps_own_in_its_order(self):
        palette = (JAVA / 'Palette.java').read_text()
        self.assertEqual(re.findall(r'new Palette\("([a-z]+)"', palette), THEMES + SEASONAL)
        self.assertEqual(re.findall(r'new Palette\("([a-z]+)"', palette.split('static final Palette[] SEASONAL', 1)[0]), THEMES)
        self.assertEqual(list(GENERATOR.themes()), THEMES + SEASONAL)
        self.assertIn("WHEEL_STRIP_THEMES='%s'\n" % ' '.join(THEMES + SEASONAL), BACKEND)
        # Each colour is the app's own for that role: shadow, stroke, surface, well, accent, text, raised surface.
        for ident, colours in GENERATOR.themes().items():
            listed = re.search(r'new Palette\("%s", "[^"]+",([^)]+)\)' % ident, palette).group(1)
            # A seasonal theme's entry has its rows first; its fifteen colours are the last fifteen.
            values = re.findall(r'0x([0-9A-F]{6})', listed.rsplit('},', 1)[-1])
            self.assertEqual(len(values), 15)
            self.assertEqual(colours, {'SHADOW': values[13], 'FRAME': values[3], 'SURFACE': values[1], 'SLOT': values[14],
                                       'LIT': values[7], 'TEXT': values[4], 'HIGH': values[2]}, ident)
            self.assertEqual(len(set(colours.values())), 7, ident)

    def test_dot_matrix_is_the_checked_in_set_and_every_other_theme_differs_in_colours_alone(self):
        classic = GENERATOR.themed('classic')
        self.assertEqual(classic, GENERATOR.files())
        colour = re.compile(r'#FF[0-9A-F]{6}')
        for theme in THEMES[1:]:
            themed = GENERATOR.themed(theme)
            self.assertEqual(sorted(themed), sorted(classic))
            wanted = GENERATOR.themes()[theme]
            swap = {'#FF' + GENERATOR.themes()['classic'][role]: '#FF' + wanted[role] for role in wanted}
            for name, text in themed.items():
                # The same file with each colour replaced by the theme's colour of the same role.
                self.assertEqual(colour.sub('#', text), colour.sub('#', classic[name]), name)
                self.assertEqual([swap[found] for found in colour.findall(classic[name])], colour.findall(text), name)
            self.assertNotEqual(themed['drawable/shape_brightness_out.xml'], classic['drawable/shape_brightness_out.xml'])

    def test_each_theme_is_a_package_of_its_own_for_gamewindow_with_no_code(self):
        self.assertEqual(GENERATOR.manifest('classic'), (STRIP / 'AndroidManifest.xml').read_text())
        packages = set()
        for theme in THEMES:
            root = ET.fromstring(GENERATOR.manifest(theme))
            packages.add(root.get('package'))
            self.assertEqual(root.get('package'), PACKAGE if theme == 'classic' else PACKAGE + '.' + theme)
            self.assertEqual(root.find('overlay').get(ANDROID + 'targetPackage'), 'com.ayaneo.gamewindow')
            self.assertEqual(root.find('overlay').get(ANDROID + 'isStatic'), 'false')
            self.assertEqual(root.find('application').get(ANDROID + 'hasCode'), 'false')
            self.assertEqual(GENERATOR.manifest(theme).replace(root.get('package'), PACKAGE, 1), GENERATOR.manifest('classic'))
        for theme in SEASONAL:
            root = ET.fromstring(GENERATOR.manifest(theme))
            packages.add(root.get('package'))
            self.assertEqual(root.get('package'), PACKAGE + '.' + theme)
            self.assertEqual(GENERATOR.manifest(theme).replace(root.get('package'), PACKAGE, 1), GENERATOR.manifest('classic'))
        self.assertEqual(len(packages), 16)
        self.assertEqual([GENERATOR.asset(theme) for theme in THEMES[:3]], ['wheel-strip.apk', 'wheel-strip-amber.apk', 'wheel-strip-rust.apk'])

    def test_the_build_makes_all_eight_from_the_generator_and_ships_them_in_the_payload(self):
        build = (ROOT / 'tools/build_apk.py').read_text()
        self.assertIn("for theme in strip.themes():", build)
        self.assertIn("strip.write(theme, work / 'res')", build)
        self.assertIn("(work / 'AndroidManifest.xml').write_text(strip.manifest(theme))", build)
        self.assertIn("strip_output = strip_folder / strip.asset(theme)", build)
        self.assertLess(build.index('strip_output ='), build.index("(payload / 'SHA256SUMS').write_text"))
        folder = ROOT / 'app/src/main/assets/payload/overlay'
        built = sorted(p.name for p in folder.glob('*')) if folder.exists() else []
        if len(built) == 16:
            self.assertEqual(built, sorted(GENERATOR.asset(theme) for theme in THEMES + SEASONAL))
            aapt = sorted((ROOT / '.build/sdk').rglob('aapt2'))
            for theme in THEMES + SEASONAL:
                with zipfile.ZipFile(folder / GENERATOR.asset(theme)) as apk:
                    names = apk.namelist()
                    self.assertEqual(len([n for n in names if n.startswith('res/')]), 32, theme)
                    self.assertFalse([n for n in names if n.endswith('.dex')], theme)
                if aapt:
                    badging = subprocess.run([str(aapt[0]), 'dump', 'packagename', str(folder / GENERATOR.asset(theme))],
                                             capture_output=True, text=True).stdout.strip()
                    self.assertEqual(badging, GENERATOR.package(theme))

    def test_the_app_names_its_theme_on_the_dial_device_alone_and_shows_nothing(self):
        main = (JAVA / 'MainActivity.java').read_text()
        self.assertEqual(main.count('wheelStripTheme();'), 1)
        self.assertIn('            if (dial) wheelStripTheme();\n', main)
        method = main.split('    private void wheelStripTheme() {\n', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (theme.equals(wheelStripThemeSent)) return;', method)
        self.assertIn('root.wheelStripTheme(theme)', method)
        for shown in ('Toast', 'setText', 'setVisibility', 'Dialog'):
            self.assertNotIn(shown, method)
        client = (JAVA / 'RootClient.java').read_text()
        self.assertIn('executeLocked("dmgaudio.sh", "wheel-strip-theme " + theme, 20)', client)
        self.assertIn('if (theme == null || !theme.matches("[a-z]{1,16}")) throw new IllegalArgumentException("Invalid theme");', client)
        # The service still looks for the strip the same way: any theme's overlay gives the same layout file.
        service = (JAVA / 'VolumeBarService.java').read_text()
        self.assertIn('getPackageManager().getPackageInfo(VolumeBar.STRIP_PACKAGE, 0);', service)


class WheelStripBackendTests(unittest.TestCase):
    FUNCTIONS = BACKEND.split('# yes: this is the DMG and GameWindow', 1)[1].split('\nrelease_lock() {', 1)[0]

    HELPERS = 'WHEEL_STRIP_THEMES=' + BACKEND.split('\nWHEEL_STRIP_THEMES=', 1)[1].split('\nGAMEWINDOW_HASH_ALT2=', 1)[0]
    COMMAND = BACKEND.split('\n    wheel-strip-theme)\n', 1)[1].split('\n    volume-bar)\n', 1)[0]

    def run_backend(self, body, profile='dmg', target_hash=DMG_0708, overlay_line='[ ] dev.dmgaudio.fix.wheelstrip',
                    installed=True, overlay_up=True, theme=None, root=True, state=True, bar=1):
        with tempfile.TemporaryDirectory() as d:
            if state:
                (Path(d) / 'base/state').mkdir(parents=True)
                (Path(d) / 'base/owner').write_text('me\n')
                if theme is not None:
                    (Path(d) / 'base/state/wheel_strip_theme').write_text(theme + '\n')
            lines = overlay_line if isinstance(overlay_line, list) else [overlay_line]
            apk = Path(d) / 'base.apk'
            if installed:
                apk.write_text('x')
            log = Path(d) / 'log'
            script = f'''
WHEEL_STRIP_TARGET_DMG={DMG_0708}
WHEEL_STRIP_TARGET_SHARED={SHARED_1118}
WHEEL_STRIP_PACKAGE=dev.dmgaudio.fix.wheelstrip
WHEEL_STRIP_ASSET=overlay/wheel-strip.apk
WHEEL_STRIP_REL=product/overlay/AyaneoAudioTweaksWheelStrip/AyaneoAudioTweaksWheelStrip.apk
{self.HELPERS}
BASE={d}/base; STATE=$BASE/state; OWNER=me
read_value() {{ [ -f "$1" ] && cat "$1"; }}
is_owned() {{ [ ! -L "$1" ] && [ "$(read_value "$1/owner")" = "$OWNER" ]; }}
is_root() {{ {"true" if root else "false"}; }}
volume_bar_read() {{ {"return 1" if bar is None else "VOLUME_BAR_ON=%d" % bar}; }}
kv() {{ printf '%s=%s\n' "$1" "$2"; }}
fail() {{ kv success 0; kv error "$*"; exit 1; }}
DEVICE_PROFILE={profile}
select_firmware_profile() {{ DEVICE_PROFILE={profile}; [ {profile} != unknown ]; }}
getprop() {{ :; }}
file_sha256() {{ echo {target_hash}; }}
pm() {{ {"echo package:" + str(apk) if installed else "return 1"}; }}
cmd() {{
    if [ "$2" = list ]; then {"printf '%s\\n' android '[x] some.other.overlay' " + ' '.join(repr(line) for line in lines) if overlay_up else "return 20"}
    else echo "$2:$5" >> {log}; fi
}}
# yes: this is the DMG and GameWindow{self.FUNCTIONS}
{body}
'''
            result = subprocess.run(['sh', '-c', script], capture_output=True, text=True)
            self.saved = (Path(d) / 'base/state/wheel_strip_theme').read_text().strip() if (Path(d) / 'base/state/wheel_strip_theme').exists() else None
            return result.returncode, result.stdout.strip(), (log.read_text().split() if log.exists() else [])

    def test_the_gate_is_the_dmg_with_one_of_the_two_read_gamewindow_files(self):
        self.assertEqual(self.run_backend('wheel_strip_gate')[1], 'yes')
        self.assertEqual(self.run_backend('wheel_strip_gate', target_hash=SHARED_1118)[1], 'yes')
        # GameWindow 1.5.66, which the DMG's EQ repair accepts, was not read for the strip.
        self.assertEqual(self.run_backend('wheel_strip_gate', target_hash='0' * 64)[1], 'no')
        for other in ('evo', 'ace', 'smini', 'fitelite', 's2pro', 'unknown'):
            self.assertEqual(self.run_backend('wheel_strip_gate', profile=other)[1], 'no', other)
            self.assertEqual(self.run_backend('wheel_strip_gate', profile=other, target_hash=SHARED_1118)[1], 'no', other)
        self.assertEqual(self.run_backend('wheel_strip_gate', installed=False)[1], 'unknown')

    def test_the_overlay_is_switched_on_only_through_the_gate_and_off_when_gamewindow_changes(self):
        self.assertEqual(self.run_backend('wheel_strip_sync'), (0, '', ['enable:' + PACKAGE]))
        self.assertEqual(self.run_backend('wheel_strip_sync', overlay_line='[x] dev.dmgaudio.fix.wheelstrip'), (0, '', []))
        self.assertEqual(self.run_backend('wheel_strip_sync', overlay_line='[x] dev.dmgaudio.fix.wheelstrip',
                                          target_hash='0' * 64), (0, '', ['disable:' + PACKAGE]))
        self.assertEqual(self.run_backend('wheel_strip_sync', target_hash='0' * 64), (0, '', []))
        self.assertEqual(self.run_backend('wheel_strip_sync', profile='evo', overlay_line='[x] dev.dmgaudio.fix.wheelstrip'),
                         (0, '', ['disable:' + PACKAGE]))
        # Not staged or not mounted: nothing to switch.
        self.assertEqual(self.run_backend('wheel_strip_sync', overlay_line='[ ] another.overlay'), (0, '', []))
        # Android not ready yet: no switch, and the caller tries again.
        self.assertEqual(self.run_backend('wheel_strip_sync', overlay_up=False), (1, '', []))
        self.assertEqual(self.run_backend('wheel_strip_sync', installed=False), (1, '', []))

    def all_lines(self, on=()):
        return ['[%s] %s' % ('x' if theme in on else ' ', GENERATOR.package(theme)) for theme in THEMES]

    def test_only_the_named_themes_overlay_is_on_and_dot_matrix_until_one_is_named(self):
        run = self.run_backend
        # No theme named yet: Dot Matrix.
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines()), (0, '', ['enable:' + PACKAGE]))
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['classic'])), (0, '', []))
        # A theme named: its overlay on, the one that was on off, the other six left alone.
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['classic']), theme='ice'),
                         (0, '', ['disable:' + PACKAGE, 'enable:' + PACKAGE + '.ice']))
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['ice']), theme='ice'), (0, '', []))
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['ice', 'grape', 'classic']), theme='grape'),
                         (0, '', ['disable:' + PACKAGE, 'disable:' + PACKAGE + '.ice']))
        # A name that is no theme, or a theme whose overlay is not there (a module staged by an earlier build): Dot Matrix.
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(), theme='../x'), (0, '', ['enable:' + PACKAGE]))
        self.assertEqual(run('wheel_strip_sync', theme='ice'), (0, '', ['enable:' + PACKAGE]))
        # One theme's name is the start of no other's line: Dot Matrix's package is the start of all the others.
        self.assertEqual(run('wheel_strip_sync', overlay_line=['[x] ' + PACKAGE + '.ice'], theme='ice'), (0, '', []))
        # Another GameWindow or another device: every one of them off.
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['ice', 'rust']), theme='ice', target_hash='0' * 64),
                         (0, '', ['disable:' + PACKAGE + '.rust', 'disable:' + PACKAGE + '.ice']))
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['amber']), theme='amber', profile='evo'),
                         (0, '', ['disable:' + PACKAGE + '.amber']))
        # Nobody else's overlay is ever switched.
        for theme in THEMES:
            code, out, log = run('wheel_strip_sync', overlay_line=self.all_lines(on=THEMES), theme=theme)
            self.assertEqual(sorted(log), sorted('disable:' + GENERATOR.package(other) for other in THEMES if other != theme))

    def test_the_app_can_name_a_theme_on_the_dmg_and_nothing_else_is_written(self):
        command = 'set -- wheel-strip-theme %s\n' + self.COMMAND.rsplit(';;', 1)[0].replace('%', '%%')
        code, out, log = self.run_backend(command % 'ice', overlay_line=self.all_lines(on=['classic']))
        self.assertEqual((code, out), (0, 'wheel_strip_theme=ice\nsuccess=1'))
        self.assertEqual(log, ['disable:' + PACKAGE, 'enable:' + PACKAGE + '.ice'])
        self.assertEqual(self.saved, 'ice')
        # Named again: nothing switched.
        code, out, log = self.run_backend(command % 'ice', overlay_line=self.all_lines(on=['ice']), theme='ice')
        self.assertEqual((code, log, self.saved), (0, [], 'ice'))
        # Refused without a switch or a write: a name that is no theme, no root, another device, no module of this app.
        for name, more in (('glow', {}), ('"../../x"', {}), ('ice', {'root': False}), ('ice', {'profile': 'evo'}),
                           ('ice', {'profile': 'ace'}), ('ice', {'state': False})):
            code, out, log = self.run_backend(command % name, overlay_line=self.all_lines(on=['classic']), **more)
            self.assertEqual((code, log, self.saved), (1, [], None), (name, more))
            self.assertIn('success=0', out)
        self.assertEqual(self.COMMAND.count(' > '), 1)
        self.assertIn('> "$STATE/wheel_strip_theme.tmp" && mv -f "$STATE/wheel_strip_theme.tmp" "$STATE/wheel_strip_theme"', self.COMMAND)

    def test_the_strip_and_picker_go_with_the_themed_volume_bar_switch(self):
        run = self.run_backend
        # Bar off: every one of the overlays off, whatever theme is named. Bar on: the named one on.
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['ice']), theme='ice', bar=0),
                         (0, '', ['disable:' + PACKAGE + '.ice']))
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(), theme='ice', bar=0), (0, '', []))
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(), theme='ice', bar=1), (0, '', ['enable:' + PACKAGE + '.ice']))
        # Android cannot say yet whether the bar is on: nothing is switched and the caller tries again.
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['ice']), theme='ice', bar=None), (1, '', []))
        # The bar's state is not even asked for on another device or beside another GameWindow.
        self.assertEqual(run('wheel_strip_sync', overlay_line=self.all_lines(on=['ice']), theme='ice', bar=None, profile='evo'),
                         (0, '', ['disable:' + PACKAGE + '.ice']))
        # The switch, Restore and Remove everything all end in the sync.
        command = BACKEND.split('\n    volume-bar)\n', 1)[1].split('kv volume_bar "$volume_bar_answer"; kv success 1;;', 1)[0]
        self.assertTrue(command.rstrip().endswith('[ "$2" = status ] || wheel_strip_sync || :\n        kv volume_bar "$volume_bar_answer"; kv success 1;;'.split('\n')[0]))
        restore = BACKEND.split('\nvolume_bar_restore() {\n', 1)[1].split('\n}', 1)[0]
        self.assertTrue(restore.rstrip().endswith('volume_bar_read && volume_bar_remove || :\n    wheel_strip_sync || :'))
        for step in ('    restore)\n', '    remove-all)\n'):
            self.assertIn('volume_bar_restore', BACKEND.split(step, 1)[1].split(';;\n    ', 1)[0] + BACKEND.split(step, 1)[1][:2500])

    def test_a_build_that_changes_only_the_pictures_is_offered_like_any_other_change(self):
        check = BACKEND.split('\nmodule_current_state() {\n', 1)[1].split('\n}', 1)[0]
        self.assertIn('if [ -f "$PAYLOAD/SHA256SUMS" ] && [ "$(wheel_strip_gate)" = yes ]; then', check)
        self.assertIn('[ "$(file_sha256 "$MODULE/system/$(wheel_strip_rel "$module_strip")")" = "$shipped" ] || module_current=0', check)
        client = (JAVA / 'RootClient.java').read_text()
        inspect = client.split('if ("inspect".equals(arguments)) {', 1)[1].split('\n                }\n', 1)[0]
        self.assertIn('"SHA256SUMS"', inspect)
        self.assertEqual(client.split('static String[] assetsForCommand(', 1)[1].split('\n    }\n', 1)[0].count('"SHA256SUMS"'), 3)
        with tempfile.TemporaryDirectory() as d:
            payload, module = Path(d) / 'payload', Path(d) / 'module'
            payload.mkdir()
            sums = []
            for theme in THEMES:
                place = module / 'system' / ('product/overlay/AyaneoAudioTweaksWheelStrip%s/AyaneoAudioTweaksWheelStrip%s.apk'
                                             % (('-' + theme,) * 2 if theme != 'classic' else ('', '')))
                place.parent.mkdir(parents=True)
                place.write_text(theme)
                sums.append('%s  overlay/%s' % (subprocess.run(['sha256sum', str(place)], capture_output=True, text=True).stdout.split()[0],
                                               GENERATOR.asset(theme)))
            (payload / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
            body = (f'PAYLOAD={payload}; MODULE={module}; module_current=1\n'
                    'file_sha256() { case "$1" in *base.apk) echo GATEHASH;; *) sha256sum "$1" 2>/dev/null | cut -d" " -f1;; esac; }\n'
                    + check.split('    # The DMG\'s strip and picker pictures', 1)[1].split('\n', 2)[2].rsplit('\n    kv module_current', 1)[0]
                    + '\necho $module_current')
            body = body.replace('GATEHASH', DMG_0708)
            self.assertEqual(self.run_backend(body)[1], '1')
            # One staged picture set is another build's, or is not there: offered.
            (module / 'system/product/overlay/AyaneoAudioTweaksWheelStrip-ice/AyaneoAudioTweaksWheelStrip-ice.apk').write_text('old')
            self.assertEqual(self.run_backend(body)[1], '0')
            (module / 'system/product/overlay/AyaneoAudioTweaksWheelStrip-ice/AyaneoAudioTweaksWheelStrip-ice.apk').unlink()
            self.assertEqual(self.run_backend(body)[1], '0')
            # Another device, or another GameWindow: the pictures are not looked at.
            self.assertEqual(self.run_backend(body, profile='evo')[1], '1')
            self.assertEqual(self.run_backend(body.replace(DMG_0708, '0' * 64))[1], '1')

    def test_staging_and_boot_use_the_gate(self):
        stage = BACKEND.split('stage_module() {\n', 1)[1].split('\n}', 1)[0]
        self.assertIn('if [ "$(wheel_strip_gate)" = yes ]; then', stage)
        # All eight are staged, each under a folder of its own, and each is checked against the payload's file.
        self.assertIn('for staged_strip in $WHEEL_STRIP_THEMES; do', stage)
        self.assertIn('cp "$PAYLOAD/$staged_strip_asset" "$STAGING/system/$staged_strip_rel"', stage)
        self.assertIn('[ "$(file_sha256 "$STAGING/system/$staged_strip_rel")" = "$(file_sha256 "$PAYLOAD/$staged_strip_asset")" ]', stage)
        code, out, log = self.run_backend('for t in $WHEEL_STRIP_THEMES; do echo "$(wheel_strip_asset $t) $(wheel_strip_rel $t) $(wheel_strip_package $t)"; done')
        places = [line.split() for line in out.splitlines()]
        self.assertEqual(places[0], ['overlay/wheel-strip.apk', 'product/overlay/AyaneoAudioTweaksWheelStrip/AyaneoAudioTweaksWheelStrip.apk', PACKAGE])
        self.assertEqual(places[6], ['overlay/wheel-strip-ice.apk', 'product/overlay/AyaneoAudioTweaksWheelStrip-ice/AyaneoAudioTweaksWheelStrip-ice.apk', PACKAGE + '.ice'])
        self.assertEqual([place[0] for place in places], ['overlay/' + GENERATOR.asset(theme) for theme in THEMES + SEASONAL])
        self.assertEqual([place[2] for place in places], [GENERATOR.package(theme) for theme in THEMES + SEASONAL])
        self.assertEqual(places[:8], [['overlay/' + GENERATOR.asset(theme), places[index][1], GENERATOR.package(theme)] for index, theme in enumerate(THEMES)])
        self.assertEqual(len({place[1] for place in places}), 16)
        # Staged before the module's files are labelled, so they get the system label like the rest.
        self.assertLess(stage.index('staged_strip_asset'), stage.index('chcon -R u:object_r:system_file:s0 "$STAGING"'))
        self.assertIn('WHEEL_STRIP_TARGET_DMG=${GAMEWINDOW_HASH_DMG_1110}\nWHEEL_STRIP_TARGET_SHARED=${GAMEWINDOW_HASH_1118}\n', BACKEND)
        self.assertIn('GAMEWINDOW_HASH_DMG_1110=' + DMG_0708 + '\n', BACKEND)
        self.assertIn('GAMEWINDOW_HASH_1118=' + SHARED_1118 + '\n', BACKEND)
        self.assertIn('WHEEL_STRIP_REL=product/overlay/AyaneoAudioTweaksWheelStrip/AyaneoAudioTweaksWheelStrip.apk', BACKEND)
        daemon = BACKEND.split('daemon_run() {\n', 1)[1].split('\n}', 1)[0]
        self.assertEqual(daemon.count('[ "$wheel_strip_synced" = 1 ] || ! wheel_strip_sync || wheel_strip_synced=1'), 2)
        # Nowhere else is the overlay switched.
        self.assertEqual(BACKEND.count('cmd overlay enable'), 1)
        self.assertEqual(BACKEND.count('cmd overlay disable'), 1)

    def test_the_backend_names_the_payloads_overlay_file(self):
        self.assertIn('WHEEL_STRIP_ASSET=overlay/wheel-strip.apk', BACKEND)


if __name__ == '__main__':
    unittest.main()
