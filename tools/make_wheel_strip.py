#!/usr/bin/env python3
"""Writes the Pocket DMG wheel strip overlay's layout and pictures (app/src/wheelstrip/res).

AYA GameWindow shows one strip when the wheel changes the volume or the brightness: a window of
151 x 679 of its own units ("pt" in its resources), with a track, a fill whose bottom edge is fixed
and whose height is 113.03 + 529 x level, and an icon it chooses per function and level. Its code
finds three views by id (v_inner, br, iv_img) in layout_brightness and reads the fill's width and
the track's height; nothing else.

The overlay keeps those three views with their sizes, so the fill grows exactly as before, and
uses them differently:
  - the window's background draws a narrow Dot Matrix panel with a slot;
  - the fill is plain, as wide as the slot, and draws nothing in its lowest square;
  - the icon is stretched over the whole window, on top. Its picture is a grille laid over the
    fill plus the label under the bar. Because GameWindow picks the icon per function, volume
    and brightness get different grilles: 15 blocks and "EQ" for volume (a fifteenth per step),
    thin rows and a sun for brightness (which moves in steps of its own).

Run it after changing a number here; tests/test_wheel_strip.py checks the files are its output.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / 'app/src/wheelstrip/res'

# GameWindow's own numbers (layout_brightness, 1.5.110).
WINDOW_W, WINDOW_H = 151.0, 679.0
FILL_W, FILL_BOTTOM_MARGIN = 113.03, 18.84
TRACK_W, TRACK_H, TRACK_BOTTOM_MARGIN = 11.77, 529.0, 75.34

# Dot Matrix (Palette "classic"). Everything below is drawn in these; themed() swaps them for
# another theme's colours of the same roles.
SHADOW, FRAME, SURFACE, SLOT, LIT = '020703', '306230', '0D210F', '09170A', '9BBC0F'
# Where each colour stands in a Palette's list of fifteen (Palette.java): shadow, stroke, surface,
# well, accent, text, surfaceHigh.
ROLES = {'SHADOW': 13, 'FRAME': 3, 'SURFACE': 1, 'SLOT': 14, 'LIT': 7, 'TEXT': 4, 'HIGH': 2}
PACKAGE = 'dev.dmgaudio.fix.wheelstrip'

UNIT = 5.6          # frame thickness, shadow offset and the gap between two blocks
MARGIN = 6.6        # between the slot and the frame, on all four sides
LIFT = 2.0          # the lit part starts this far above the fill's lowest square
STEPS = 15
# Brightness, as GameWindow shows it (MagicSwitchConfig, 1.5.110): the setting moves by 10 and the
# strip gets setting / 255, but 1 for 15 and less and 255 for 245 and more. From the DMG's lowest
# setting, 5, the levels shown are 1, 25, 35 ... 235, 255. A gap sits on every fifth of 255, so each
# of those edges is hidden in a gap and each click lights two rows more. The fill below level 15
# and above level 245 is behind the panel: settings 5 and 15 show an empty bar, 25 shows two rows,
# and 245 and 255 show a full one, two rows more than 235 (asked for on 2026-12-22; without it the
# first step shown lit five rows and the last four).
BRIGHT_FROM, BRIGHT_TO = 15, 245
BRIGHT_GAPS = range(BRIGHT_FROM + 5, BRIGHT_TO, 5)
ROW_GAP = 3.2

FILL_BOTTOM = WINDOW_H - FILL_BOTTOM_MARGIN                 # y of the fill's fixed bottom edge
SLOT_BOTTOM = FILL_BOTTOM - FILL_W - LIFT                   # y where the lit part starts
STEP = TRACK_H / STEPS
SLOT_TOP = SLOT_BOTTOM - (STEPS * STEP - UNIT)              # top of the 15th block
SLOT_LEFT = 42.2
FILL_LEFT = (WINDOW_W - FILL_W) / 2
PANEL_LEFT = SLOT_LEFT - MARGIN - UNIT                      # the frame's outer edge
PANEL_BOTTOM = SLOT_BOTTOM + MARGIN + UNIT
LABEL_TOP = PANEL_BOTTOM + UNIT + 10
LABEL_BOTTOM = LABEL_TOP + 72

HEAD = '<?xml version="1.0" encoding="utf-8"?>\n<!-- Written by tools/make_wheel_strip.py. {note} -->\n'
ANDROID = 'xmlns:android="http://schemas.android.com/apk/res/android"'

EQ = ['#####.#####',
      '#.....#...#',
      '#.....#...#',
      '####..#...#',
      '#.....#.#.#',
      '#.....#..#.',
      '#####.###.#']
SUN = ['......#......',
       '.#....#....#.',
       '..#.......#..',
       '....#####....',
       '...#######...',
       '...#######...',
       '##.#######.##',
       '...#######...',
       '...#######...',
       '....#####....',
       '..#.......#..',
       '.#....#....#.',
       '......#......']


def rect(left, top, right, bottom, colour):
    """A solid rectangle given by its edges in the window (or in the view the picture is for)."""
    return ('    <item android:left="%.2fpt" android:top="%.2fpt" android:right="%.2fpt" android:bottom="%.2fpt">\n'
            '        <shape><solid android:color="#FF%s" /></shape>\n'
            '    </item>\n') % (left, top, WINDOW_W - right, WINDOW_H - bottom, colour)


def glyph(rows, cell, colour):
    """Pixel art as one vector, centred in the label block."""
    wide, high = len(rows[0]), len(rows)
    left = (2 * PANEL_LEFT + (WINDOW_W - 2 * PANEL_LEFT) - wide * cell) / 2
    top = (LABEL_TOP + LABEL_BOTTOM - high * cell) / 2
    path = ''.join('M%d,%dh1v1h-1z' % (x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c == '#')
    return ('    <item android:left="%.2fpt" android:top="%.2fpt" android:right="%.2fpt" android:bottom="%.2fpt">\n'
            '        <vector android:width="%.2fpt" android:height="%.2fpt" android:viewportWidth="%d" android:viewportHeight="%d">\n'
            '            <path android:fillColor="#FF%s" android:pathData="%s" />\n'
            '        </vector>\n'
            '    </item>\n') % (left, top, WINDOW_W - left - wide * cell, WINDOW_H - top - high * cell,
                                wide * cell, high * cell, wide, high, colour, path)


def label(inside, rows, cell, colour):
    right = WINDOW_W - PANEL_LEFT
    return (rect(PANEL_LEFT + UNIT, LABEL_TOP + UNIT, right + UNIT, LABEL_BOTTOM + UNIT, SHADOW)
            + rect(PANEL_LEFT, LABEL_TOP, right, LABEL_BOTTOM, FRAME)
            + rect(PANEL_LEFT + UNIT, LABEL_TOP + UNIT, right - UNIT, LABEL_BOTTOM - UNIT, inside)
            + glyph(rows, cell, colour))


def cap():
    """Over the slot's top edge: at full level the fill reaches a little above the slot."""
    return rect(SLOT_LEFT, SLOT_TOP - MARGIN, WINDOW_W - SLOT_LEFT, SLOT_TOP, SURFACE)


def sides(top, bottom):
    """The panel's own colour over both margins beside the slot. The fill is placed in a view of its
    own and can land a pixel to the side of what is drawn here (seen on the DMG with 0.10.9: one lit
    column along the slot's left edge)."""
    right = WINDOW_W - PANEL_LEFT
    return (rect(PANEL_LEFT + UNIT, top - MARGIN, SLOT_LEFT, bottom + MARGIN, SURFACE)
            + rect(WINDOW_W - SLOT_LEFT, top - MARGIN, right - UNIT, bottom + MARGIN, SURFACE))


def volume_grille():
    bars = ''.join(rect(SLOT_LEFT, SLOT_BOTTOM - n * STEP, WINDOW_W - SLOT_LEFT, SLOT_BOTTOM - n * STEP + UNIT, SLOT)
                   for n in range(1, STEPS))
    return bars + cap() + sides(SLOT_TOP, SLOT_BOTTOM) + label(SURFACE, EQ, 5.4, LIT)


# Snowfall's label on the brightness strip, in place of the sun.
SNOWFLAKE = ['.....#.....',
             '....###....',
             '..#..#..#..',
             '...#.#.#...',
             '.#..###..#.',
             '###########',
             '.#..###..#.',
             '...#.#.#...',
             '..#..#..#..',
             '....###....',
             '.....#.....']


def brightness_grille(icon=None, cell=4.2, open_top=False):
    """open_top: the slot shows up to its top, as the volume's does, in place of the thick upper end.
    For a seasonal theme whose fill has a top piece: behind the thick end the piece was hidden at the
    two highest settings (seen on the DMG with 0.11.2: the Christmas Tree's star). The last click
    then lights four rows, not two."""
    # The fill's edge at a shown level, in the window: FILL_W + TRACK_H x level / 255 above the fill's foot.
    edges = [FILL_BOTTOM - FILL_W - TRACK_H * level / 255 for level in (range(BRIGHT_FROM + 5, 255, 5) if open_top else BRIGHT_GAPS)]
    bars = ''.join(rect(SLOT_LEFT, edge - ROW_GAP / 2, WINDOW_W - SLOT_LEFT, edge + ROW_GAP / 2, SLOT) for edge in edges)
    # Both ends of the slot are behind the frame, drawn thicker there: the slot that shows is exactly
    # the part that fills, with the margin it has on its sides. (The panel's colour over the ends,
    # 0.10.8 to 0.10.10, read as a part of the bar in another colour.) The window behind cannot be
    # made see-through from here: the fill is under this picture, and below the first row it is lit.
    first = FILL_BOTTOM - FILL_W - TRACK_H * BRIGHT_FROM / 255 - ROW_GAP / 2
    last = SLOT_TOP if open_top else FILL_BOTTOM - FILL_W - TRACK_H * BRIGHT_TO / 255 + ROW_GAP / 2
    right = WINDOW_W - PANEL_LEFT
    ends = (rect(PANEL_LEFT, first + MARGIN, right, PANEL_BOTTOM, FRAME)
            + rect(PANEL_LEFT + UNIT, first, right - UNIT, first + MARGIN, SURFACE)
            + (cap() if open_top else
               rect(PANEL_LEFT, SLOT_TOP - MARGIN - UNIT, right, last - MARGIN, FRAME)
               + rect(PANEL_LEFT + UNIT, last - MARGIN, right - UNIT, last, SURFACE)))
    return bars + sides(last, first) + ends + label(SURFACE, icon or SUN, cell, LIT)


# ---------------------------------------------------------------------------------------------
# The function picker (long press on the wheel): GameWindow's layout_magic and item_magic.
#
# Its code needs the views it looks up by id, three of them and the row's root as
# ConstraintLayout, and it sets the row's background (selector_magic_main_item, _bottom for the
# last row), the row's icon (mipmap img_magic_*) and the help panel's top margin. The text colour
# is written into the layouts themselves, so a dark panel with light text needs both layouts
# replaced. They are GameWindow's own, view for view and constraint for constraint (1.5.110, the
# same in both of its files); only colours, the typeface and the text sizes differ.
#
# The constraints are attributes GameWindow itself defines. The overlay declares them under the
# same names and lists them in the map, so Android reads them as GameWindow's.
TEXT, HIGH = 'E0F0B2', '18381A'
APP = 'xmlns:app="http://schemas.android.com/apk/res-auto"'
FONT = 'jersey15'
# The list is as wide as GameWindow's. A row has that width written out: GameWindow rebuilds the two
# rows whose mark changes when a function is chosen, and "as wide as the list" then gave a row just
# wide enough for its icon and mark, without its name (seen on the DMG with 0.10.9).
PICKER_W = 300
# GameWindow's help panel is 286 wide; its longest line ("Previous Shader") needs 20 more in this typeface.
HELP_W = 306
FONT_FILES = {'font/%s.ttf' % FONT: 'app/src/main/assets/fonts/Jersey15-Regular.ttf',
              'raw/%s_ofl.txt' % FONT: 'app/src/main/assets/fonts/Jersey15-OFL.txt'}
CONSTRAINT = 'androidx.constraintlayout.widget.ConstraintLayout'
RECYCLER = 'androidx.recyclerview.widget.RecyclerView'
REFERENCE_ATTRS = ['layout_constraintBottom_toBottomOf', 'layout_constraintBottom_toTopOf', 'layout_constraintEnd_toEndOf',
                   'layout_constraintStart_toEndOf', 'layout_constraintStart_toStartOf', 'layout_constraintTop_toBottomOf',
                   'layout_constraintTop_toTopOf']
PICKER_IDS = ['bl_01', 'cl_desc', 'dot', 'img_dot', 'img_down', 'img_up', 'iv', 'iv_left', 'magic_item', 'rv_magic',
              'tv', 'tv_01', 'tv_02', 'tv_03', 'tv_title', 'v_dismiss']

ICONS = {
    'img_magic_volume': ['......#.....',
                         '.....##..#..',
                         '....###...#.',
                         '#######.#.#.',
                         '#######..#.#',
                         '#######..#.#',
                         '#######..#.#',
                         '#######.#.#.',
                         '....###...#.',
                         '.....##..#..',
                         '......#.....',
                         '............'],
    'img_magic_light': SUN,
    'img_magic_performance': ['......###...',
                              '.....###....',
                              '....###.....',
                              '...###......',
                              '..#######...',
                              '.....###....',
                              '....###.....',
                              '...###......',
                              '..###.......',
                              '..##........',
                              '..#.........',
                              '............'],
    'img_magic_shack': ['..#......#..',
                        '.#..####..#.',
                        '#..#....#..#',
                        '#..#....#..#',
                        '#..#....#..#',
                        '#..#....#..#',
                        '#..#....#..#',
                        '#..#....#..#',
                        '#..#.##.#..#',
                        '.#..####..#.',
                        '..#......#..',
                        '............'],
    'img_magic_fan': ['....###.....',
                      '....####....',
                      '.....###....',
                      '.##..##.....',
                      '####.##.###.',
                      '####.######.',
                      '.######.####',
                      '.###.##.####',
                      '.....##..##.',
                      '....###.....',
                      '....####....',
                      '.....###....'],
    'img_magic_retroarch': ['............',
                            '............',
                            '..#......#..',
                            '...#....#...',
                            '..########..',
                            '.##.####.##.',
                            '############',
                            '#.########.#',
                            '#.#......#.#',
                            '...##..##...',
                            '............',
                            '............'],
    'img_magic_custom': ['############',
                         '#..........#',
                         '#....##....#',
                         '#....##....#',
                         '#...####...#',
                         '#.########.#',
                         '#.########.#',
                         '#...####...#',
                         '#....##....#',
                         '#....##....#',
                         '#..........#',
                         '############'],
}
ARROW = ['...##...',
         '..####..',
         '.######.',
         '########',
         '...##...',
         '...##...',
         '...##...',
         '...##...',
         '...##...',
         '...##...',
         '...##...',
         '...##...']
DOT = ['..####..',
       '.######.',
       '########',
       '########',
       '########',
       '########',
       '.######.',
       '..####..']


def pixels(note, rows, wide, high, colour):
    """Pixel art as a vector of the given size, one square per pixel."""
    path = ''.join('M%d,%dh1v1h-1z' % (x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c == '#')
    return HEAD.format(note=note) + (
        '<vector %s android:width="%spt" android:height="%spt" android:viewportWidth="%d" android:viewportHeight="%d">\n'
        '    <path android:fillColor="#FF%s" android:pathData="%s" />\n'
        '</vector>\n') % (ANDROID, wide, high, len(rows[0]), len(rows), colour, path)


def panel(note):
    """A square dark panel with a frame, for the list and for the help panel."""
    return HEAD.format(note=note) + (
        '<layer-list %s>\n'
        '    <item><shape><solid android:color="#FF%s" /></shape></item>\n'
        '    <item android:left="%spt" android:top="%spt" android:right="%spt" android:bottom="%spt">\n'
        '        <shape><solid android:color="#FF%s" /></shape>\n'
        '    </item>\n'
        '</layer-list>\n') % (ANDROID, FRAME, UNIT, UNIT, UNIT, UNIT, SURFACE)


def row(note, bottom):
    """A row of the list: lighter with a bar at its left edge when the wheel is on it. Inside the panel's frame."""
    foot = ' android:bottom="%spt"' % UNIT if bottom else ''
    return HEAD.format(note=note) + (
        '<selector %s>\n'
        '    <item android:state_focused="true">\n'
        '        <layer-list>\n'
        '            <item android:left="%spt" android:right="%spt"%s>\n'
        '                <shape><solid android:color="#FF%s" /></shape>\n'
        '            </item>\n'
        '            <item android:left="%spt" android:right="%spt"%s android:gravity="left" android:width="%spt">\n'
        '                <shape><solid android:color="#FF%s" /></shape>\n'
        '            </item>\n'
        '        </layer-list>\n'
        '    </item>\n'
        '    <item>\n'
        '        <shape><solid android:color="#00000000" /></shape>\n'
        '    </item>\n'
        '</selector>\n') % (ANDROID, UNIT, UNIT, foot, HIGH, UNIT, UNIT, foot, UNIT * 2, LIT)


def view(tag, indent, attrs, children=''):
    pad = '    ' * indent
    body = ''.join('\n%s    %s="%s"' % (pad, name, value) for name, value in attrs)
    if children:
        return '%s<%s%s>\n%s%s</%s>\n' % (pad, tag, body, children, pad, tag)
    return '%s<%s%s />\n' % (pad, tag, body)


def text_view(ident, size, extra):
    return view('TextView', 2, [('android:id', '@+id/' + ident), ('android:textSize', '%spt' % size),
                                ('android:textColor', '#FF' + TEXT), ('android:fontFamily', '@font/' + FONT)] + extra)


def picker_layout():
    parent = 'parent'
    title = text_view('tv_title', 40, [
        ('android:gravity', 'center'), ('android:focusable', 'false'),
        ('android:layout_width', '0pt'), ('android:layout_height', '100pt'), ('android:text', 'MagicSwitch'),
        ('app:layout_constraintEnd_toEndOf', parent), ('app:layout_constraintStart_toStartOf', parent),
        ('app:layout_constraintTop_toTopOf', parent)])
    rows = view(RECYCLER, 2, [
        ('android:id', '@+id/rv_magic'), ('android:orientation', 'vertical'),
        ('android:background', '@drawable/shape_magic_rv'), ('android:clipChildren', 'false'),
        ('android:layout_width', '0pt'), ('android:layout_height', 'wrap_content'),
        ('app:layout_constrainedHeight', 'true'), ('app:layout_constraintBottom_toBottomOf', parent),
        ('app:layout_constraintEnd_toEndOf', parent), ('app:layout_constraintHeight_max', '540pt'),
        ('app:layout_constraintStart_toStartOf', parent), ('app:layout_constraintTop_toBottomOf', '@+id/tv_title')])
    listing = view(CONSTRAINT, 1, [
        ('android:id', '@+id/bl_01'), ('android:orientation', 'vertical'), ('android:background', '@drawable/shape_magic_bg'),
        ('android:layout_width', '%spt' % PICKER_W), ('android:layout_height', 'wrap_content'),
        ('app:layout_constraintBottom_toBottomOf', parent), ('app:layout_constraintStart_toStartOf', parent),
        ('app:layout_constraintTop_toTopOf', parent)], title + rows)
    column = [('android:layout_width', '72pt'), ('android:layout_height', '0pt'), ('android:layout_marginStart', '12pt'),
              ('android:layout_marginVertical', '12pt'), ('app:layout_constraintBottom_toBottomOf', parent),
              ('app:layout_constraintStart_toStartOf', parent), ('app:layout_constraintTop_toTopOf', parent)]
    arrows = (
        view('ImageView', 3, [('android:id', '@+id/img_up'), ('android:background', '@mipmap/img_magic_up'),
                              ('android:layout_width', '32pt'), ('android:layout_height', '50pt'),
                              ('android:layout_marginBottom', '16pt'), ('app:layout_constraintBottom_toTopOf', '@+id/img_dot'),
                              ('app:layout_constraintEnd_toEndOf', parent), ('app:layout_constraintStart_toStartOf', parent)])
        + view('ImageView', 3, [('android:id', '@+id/img_dot'), ('android:background', '@mipmap/img_magic_dot'),
                                ('android:layout_width', '32pt'), ('android:layout_height', '31pt'),
                                ('app:layout_constraintBottom_toBottomOf', parent), ('app:layout_constraintEnd_toEndOf', parent),
                                ('app:layout_constraintStart_toStartOf', parent), ('app:layout_constraintTop_toTopOf', parent)])
        + view('ImageView', 3, [('android:id', '@+id/img_down'), ('android:background', '@mipmap/img_magic_down'),
                                ('android:layout_width', '32pt'), ('android:layout_height', '50pt'),
                                ('android:layout_marginTop', '16pt'), ('android:layout_marginBottom', '40pt'),
                                ('app:layout_constraintEnd_toEndOf', parent), ('app:layout_constraintStart_toStartOf', parent),
                                ('app:layout_constraintTop_toBottomOf', '@+id/img_dot')]))
    line = [('android:gravity', 'left'), ('android:layout_width', '0pt'), ('android:layout_height', 'wrap_content'),
            ('android:layout_marginStart', '16pt'), ('android:layout_marginEnd', '16pt'),
            ('app:layout_constraintStart_toEndOf', '@+id/iv_left')]
    described = (
        view('ImageView', 2, [('android:id', '@+id/iv_left'), ('android:background', '@drawable/shape_magic_desc_left')] + column)
        + view(CONSTRAINT, 2, column, arrows)
        + text_view('tv_01', 30, line + [('android:layout_marginTop', '26pt'), ('app:layout_constraintTop_toTopOf', parent)])
        + text_view('tv_02', 30, line + [('app:layout_constraintBottom_toBottomOf', parent), ('app:layout_constraintTop_toTopOf', parent)])
        + text_view('tv_03', 30, line + [('android:layout_marginBottom', '26pt'), ('app:layout_constraintBottom_toBottomOf', parent)]))
    help_panel = view(CONSTRAINT, 1, [
        ('android:id', '@+id/cl_desc'), ('android:background', '@drawable/shape_magic_bg'), ('android:focusable', 'false'),
        ('android:layout_width', '%spt' % HELP_W), ('android:layout_height', '267pt'), ('android:layout_marginTop', '100pt'),
        ('android:layout_marginStart', '15pt'), ('app:layout_constraintStart_toEndOf', '@+id/bl_01'),
        ('app:layout_constraintTop_toTopOf', '@+id/bl_01')], described)
    dismiss = view('View', 1, [
        ('android:id', '@+id/v_dismiss'), ('android:focusable', 'false'), ('android:focusableInTouchMode', 'false'),
        ('android:layout_width', 'match_parent'), ('android:layout_height', 'match_parent'),
        ('app:layout_constraintBottom_toBottomOf', parent), ('app:layout_constraintEnd_toEndOf', parent),
        ('app:layout_constraintStart_toStartOf', parent), ('app:layout_constraintTop_toTopOf', parent)])
    return HEAD.format(note="The picker: GameWindow's own views and constraints, light text on the dark panel.") + (
        '<%s %s %s\n    android:orientation="vertical"\n    android:layout_width="match_parent"\n'
        '    android:layout_height="match_parent">\n%s</%s>\n') % (CONSTRAINT, ANDROID, APP, dismiss + listing + help_panel, CONSTRAINT)


def picker_row_layout():
    parent = 'parent'
    middle = [('app:layout_constraintBottom_toBottomOf', parent)]
    children = (
        view('ImageView', 1, [('android:id', '@+id/iv'), ('android:layout_width', '36pt'), ('android:layout_height', '36pt'),
                              ('android:layout_marginStart', '30pt')] + middle
             + [('app:layout_constraintStart_toStartOf', parent), ('app:layout_constraintTop_toTopOf', parent)])
        + view('TextView', 1, [('android:id', '@+id/tv'), ('android:textSize', '32pt'), ('android:textColor', '#FF' + TEXT),
                               ('android:fontFamily', '@font/' + FONT), ('android:gravity', 'start|center_vertical'),
                               ('android:layout_width', '0pt'), ('android:layout_height', 'wrap_content'),
                               ('android:layout_marginStart', '24pt'), ('android:layout_marginEnd', '40pt')] + middle
               + [('app:layout_constraintEnd_toEndOf', parent), ('app:layout_constraintStart_toEndOf', '@+id/iv'),
                  ('app:layout_constraintTop_toTopOf', parent)])
        + view('ImageView', 1, [('android:id', '@+id/dot'), ('android:background', '@drawable/shape_green_dot'),
                                ('android:layout_width', '20pt'), ('android:layout_height', '20pt'),
                                ('android:layout_marginEnd', '30pt')] + middle
               + [('app:layout_constraintEnd_toEndOf', parent), ('app:layout_constraintTop_toTopOf', parent)]))
    return HEAD.format(note="A row of the picker: GameWindow's own views and constraints, light text.") + (
        '<%s %s %s\n    android:id="@+id/magic_item"\n    android:background="@drawable/selector_magic_main_item"\n'
        '    android:focusable="true"\n    android:focusableInTouchMode="true"\n    android:layout_width="%spt"\n'
        '    android:layout_height="90pt">\n%s</%s>\n') % (CONSTRAINT, ANDROID, APP, PICKER_W, children, CONSTRAINT)


def picker_files():
    out = {}
    out['layout/layout_magic.xml'] = picker_layout()
    out['layout/item_magic.xml'] = picker_row_layout()
    out['drawable/shape_magic_bg.xml'] = panel('The list and the help panel: square, dark, framed.')
    out['drawable/shape_magic_rv.xml'] = HEAD.format(note='The list itself: nothing of its own, the panel shows through.') + (
        '<shape %s><solid android:color="#00000000" /></shape>\n' % ANDROID)
    out['drawable/selector_magic_main_item.xml'] = row('A row; lit when the wheel is on it.', False)
    out['drawable/selector_magic_main_item_bottom.xml'] = row("The last row: the same, above the panel's lower frame.", True)
    out['drawable/shape_green_dot.xml'] = HEAD.format(note='The mark on the function in use: a square.') + (
        '<shape %s><solid android:color="#FF%s" /></shape>\n' % (ANDROID, LIT))
    out['drawable/shape_magic_desc_left.xml'] = HEAD.format(note="The help panel's column behind the arrows: not drawn, the panel shows through.") + (
        '<shape %s><solid android:color="#00000000" /></shape>\n' % ANDROID)
    # GameWindow has these for xxxhdpi alone, and they are black or faint: light pixel drawings instead.
    for name, rows in ICONS.items():
        out['mipmap-xxxhdpi/%s.xml' % name] = pixels('A wheel function, for the picker.', rows, 36, 36, LIT)
    out['mipmap-xxxhdpi/img_magic_up.xml'] = pixels("The help panel's arrow for turning the wheel up.", ARROW, 32, 50, LIT)
    out['mipmap-xxxhdpi/img_magic_down.xml'] = pixels("The help panel's arrow for turning the wheel down.", ARROW[::-1], 32, 50, LIT)
    out['mipmap-xxxhdpi/img_magic_dot.xml'] = pixels("The help panel's mark for pressing the wheel.", DOT, 32, 31, LIT)
    attrs = ''.join('    <attr name="%s" format="reference">\n        <enum name="parent" value="0" />\n    </attr>\n' % name
                    for name in REFERENCE_ATTRS)
    out['values/attrs.xml'] = HEAD.format(note="GameWindow's own layout attributes, as it defines them, for the picker's layouts.") + (
        '<resources>\n' + attrs
        + '    <attr name="layout_constrainedHeight" format="boolean" />\n'
        + '    <attr name="layout_constraintHeight_max" format="dimension">\n        <enum name="wrap" value="-2" />\n    </attr>\n'
        + '</resources>\n')
    return out


def copies():
    """Files copied as they are: the app's own typeface and its licence, for the picker's text."""
    return {name: (ROOT / source).read_bytes() for name, source in FONT_FILES.items()}


def layer_list(note, items):
    return HEAD.format(note=note) + '<layer-list %s>\n%s</layer-list>\n' % (ANDROID, items)


def files(brightness_icon=None, brightness_cell=4.2, open_top=False):
    out = {}
    right = WINDOW_W - PANEL_LEFT
    out['drawable/shape_brightness_out.xml'] = layer_list(
        'The strip window: a narrow panel with a slot; the rest stays see-through.',
        rect(PANEL_LEFT + UNIT, SLOT_TOP - MARGIN, right + UNIT, PANEL_BOTTOM + UNIT, SHADOW)
        + rect(PANEL_LEFT, SLOT_TOP - MARGIN - UNIT, right, PANEL_BOTTOM, FRAME)
        + rect(PANEL_LEFT + UNIT, SLOT_TOP - MARGIN, right - UNIT, SLOT_BOTTOM + MARGIN, SURFACE)
        + rect(SLOT_LEFT, SLOT_TOP, WINDOW_W - SLOT_LEFT, SLOT_BOTTOM, SLOT))
    # In the fill's own view: as wide as the slot, nothing in the lowest square (and LIFT above it).
    # A bar of fixed height standing on that line: the view shows as much of it as it is tall, and
    # none at mute, when all of it is above the view (the way 0.10.4's blocks were cut, seen on the DMG).
    out['drawable/shape_brightness_mid.xml'] = HEAD.format(
        note='The fill: plain, as wide as the slot, nothing in its lowest square. The grille on top gives it its blocks or rows.') + (
        '<layer-list %s>\n'
        '    <item android:left="%.2fpt" android:right="%.2fpt" android:gravity="bottom" android:height="%dpt" android:bottom="%.2fpt">\n'
        '        <shape><solid android:color="#FF%s" /></shape>\n'
        '    </item>\n'
        '</layer-list>\n') % (ANDROID, SLOT_LEFT - FILL_LEFT, SLOT_LEFT - FILL_LEFT, TRACK_H, FILL_W + LIFT, LIT)
    out['drawable/shape_brightness_inner.xml'] = HEAD.format(note='The track line: not drawn, the panel has its own slot.') + (
        '<shape %s><solid android:color="#00000000" /></shape>\n' % ANDROID)
    volume = layer_list('Volume: the gaps between 15 blocks over the fill, and "EQ" under the bar.', volume_grille())
    brightness = layer_list('Brightness: the gaps between thin rows over the fill, and a sun under the bar.', brightness_grille(brightness_icon, brightness_cell, open_top))
    # GameWindow has its six level icons for xxxhdpi alone, and Android takes an overlay's entry
    # only when it is stored for the same configuration or a better one.
    for level in ('low', 'mid', 'high'):
        out['drawable-xxxhdpi/img_volum_%s.xml' % level] = volume
        out['drawable-xxxhdpi/img_brightness_%s.xml' % level] = brightness
    out['drawable/img_brightness_for_float.xml'] = brightness
    out['layout/layout_brightness.xml'] = HEAD.format(
        note="GameWindow's three views under their own ids, fill and track with their own sizes; the icon covers the window.") + (
        '<RelativeLayout %s\n'
        '    android:layout_width="match_parent"\n'
        '    android:layout_height="match_parent"\n'
        '    android:layout_marginEnd="50pt"\n'
        '    android:background="@drawable/shape_brightness_out">\n'
        '    <View\n'
        '        android:id="@+id/v_inner"\n'
        '        android:layout_width="%spt"\n'
        '        android:layout_height="%dpt"\n'
        '        android:layout_alignParentBottom="true"\n'
        '        android:layout_centerHorizontal="true"\n'
        '        android:layout_marginBottom="%spt"\n'
        '        android:background="@drawable/shape_brightness_inner" />\n'
        '    <View\n'
        '        android:id="@+id/br"\n'
        '        android:layout_width="%spt"\n'
        '        android:layout_height="%spt"\n'
        '        android:layout_alignParentBottom="true"\n'
        '        android:layout_centerHorizontal="true"\n'
        '        android:layout_marginBottom="%spt"\n'
        '        android:background="@drawable/shape_brightness_mid" />\n'
        '    <ImageView\n'
        '        android:id="@+id/iv_img"\n'
        '        android:layout_width="match_parent"\n'
        '        android:layout_height="match_parent"\n'
        '        android:scaleType="fitXY"\n'
        '        android:src="@drawable/img_brightness_for_float" />\n'
        '</RelativeLayout>\n') % (ANDROID, TRACK_W, TRACK_H, TRACK_BOTTOM_MARGIN, FILL_W, FILL_W, FILL_BOTTOM_MARGIN)
    # Android loads an overlay under a package number of its own. Only with this map does it hand
    # the overlay's entries over under GameWindow's numbers where one refers to another: without it
    # the layout's three views had the overlay's ids, and GameWindow, which looks its own ids up,
    # found none ("Missing required view with ID ...:id/br", seen on the DMG with 0.10.5).
    # With a map, only what it lists is overlaid: every picture, the layouts, the view ids and the
    # layout attributes. The typeface and its licence are the overlay's own and stand for nothing.
    out.update(picker_files())
    names = sorted({(Path(name).parent.name.split('-')[0], Path(name).stem) for name in out if not name.startswith('values/')})
    names += [('id', name) for name in sorted(['br', 'iv_img', 'v_inner'] + PICKER_IDS)]
    names += [('attr', name) for name in sorted(REFERENCE_ATTRS + ['layout_constrainedHeight', 'layout_constraintHeight_max'])]
    out['xml/wheel_strip_map.xml'] = HEAD.format(note="Which of GameWindow's entries each entry here stands for.") + (
        '<overlay>\n' + ''.join('    <item target="%s/%s" value="@%s/%s" />\n' % (kind, name, kind, name) for kind, name in names)
        + '</overlay>\n')
    return out


SEASONAL_ENTRY = (r'new Palette\("([a-z]+)", "[^"]+", [A-Z]+, (?:0|0x[0-9A-F]{6}), new int\[\]\{[^}]*\}, new int\[\]\{[^}]*\},'
                  r'((?:\s*0x[0-9A-F]{6},?){15})\)')


def themes():
    """The app's themes in its own order, the seasonal ones last: id -> the seven colours used here, by role.
    Read from Palette.java."""
    source = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/Palette.java').read_text()
    out = {}
    for ident, colours in re.findall(r'new Palette\("([a-z]+)", "[^"]+",((?:\s*0x[0-9A-F]{6},?){15})\)', source):
        values = re.findall(r'0x([0-9A-F]{6})', colours)
        out[ident] = {role: values[place] for role, place in ROLES.items()}
    for ident, colours in re.findall(SEASONAL_ENTRY, source):
        values = re.findall(r'0x([0-9A-F]{6})', colours)
        out[ident] = {role: values[place] for role, place in ROLES.items()}
    return out


def seasonal():
    """The seasonal themes' ids in the app's order, as Palette.java has them."""
    source = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/Palette.java').read_text()
    return [ident for ident, _ in re.findall(SEASONAL_ENTRY, source)]


BLOCK_WIDE, BLOCK_HIGH = 13, 6
TREE_LEGEND = {'A': 'F6C445', 'B': '3DBE62', 'C': '4AA8F5', 'D': '1F7A40', 'E': 'F0524A', 'F': '8A5A2E'}
STAR = ['......A......', '.....AAA.....', '...AAAAAAA...', '.....AAA.....', '....AA.AA....', '.............']


def blocks():
    """The bar's block pictures the app draws (Festive.java): name -> (legend, six rows, top row first)."""
    source = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/Festive.java').read_text()
    found = re.findall(r'BLOCKS\.put\("([a-z0-9.]+)", new Art\("([^"]+)",((?:\s*"[.A-Z]+",?)+)\)\);', source)
    return {name: (dict(entry.split('=') for entry in legend.split(' ')), re.findall(r'"([.A-Z]+)"', rows))
            for name, legend, rows in found}


def tree(lit):
    """Festive.tree: the tree for a bar with this many lit blocks, foot first."""
    out = []
    for index in range(lit):
        rows = [['.'] * BLOCK_WIDE for _ in range(BLOCK_HIGH)]
        if index == 0:
            for row in rows:
                row[5] = row[6] = row[7] = 'F'
        elif index == lit - 1:
            rows = [list(row) for row in STAR]
        else:
            wide = 13 if lit <= 3 else int((13 - 10.0 * (index - 1) / (lit - 3) + 0.5) // 1)
            wide += 1 - wide % 2
            wide = max(3, min(13, wide))
            left = (BLOCK_WIDE - wide) // 2
            for number, row in enumerate(rows):
                for column in range(left, left + wide):
                    row[column] = 'D' if number == BLOCK_HIGH - 1 else 'B'
            baubles = 'ECA'
            if wide > 3:
                rows[BLOCK_HIGH - 1 - 3][left + 1 + (index * 3) % (wide - 2)] = baubles[index % 3]
                rows[BLOCK_HIGH - 1 - 2][left + wide - 2 - (index * 2) % (wide - 2)] = baubles[(index + 1) % 3]
            else:
                rows[BLOCK_HIGH - 1 - 3][6] = baubles[index % 3]
        out.append((TREE_LEGEND, [''.join(row) for row in rows]))
    return out


def strip_picture(theme):
    """A seasonal theme's fifteen blocks as one fixed picture, foot first: what the bar shows below its
    top piece, at every place. The fill uncovers it from the bottom."""
    known = blocks()
    if theme == 'tree':
        return tree(STEPS)
    def name(index):
        return {'candy': 'white' if index % 2 else 'red', 'lights': str(index % 15 + 1), 'nephew': str(index + 1),
                'snow': 'ice%d' % (index % 4 + 1), 'santa': 'belt' if index == 4 else 'coat',
                'ginger': 'even' if index % 2 else 'odd', 'wine': 'bubbles' if index % 3 == 1 else 'wine'}[theme]
    return [known['%s.%s' % (theme, name(index))] for index in range(STEPS)]


def strip_top(theme):
    """The top piece of a seasonal theme, top block first: it hangs from the fill's top edge, which is
    the level. Fairy Lights has none."""
    known = blocks()
    if theme == 'tree':
        return [(TREE_LEGEND, STAR)]
    return [known['%s.%s' % (theme, name)] for name in
            {'candy': ['bow'], 'snow': ['hat', 'head'], 'santa': ['hat', 'face', 'beard'], 'ginger': ['upper', 'lower'],
             'wine': ['orange'], 'nephew': ['stopper', 'shoulders']}.get(theme, [])]


SQUARE_H = (STEP - UNIT) / BLOCK_HIGH


def squares(pieces, first_top, down):
    """Vector paths for block pictures, one path per colour. pieces: (legend, rows) in drawing order;
    the first block's top edge is at first_top and each next one is `down` further."""
    paths = {}
    for number, (legend, rows) in enumerate(pieces):
        for line, row in enumerate(rows):
            y = first_top + number * down + line * SQUARE_H
            column = 0
            while column < BLOCK_WIDE:
                mark = row[column]
                run = 1
                while column + run < BLOCK_WIDE and row[column + run] == mark:
                    run += 1
                if mark != '.':
                    # A hair taller than a square, so two rows of one colour leave no line between them.
                    paths.setdefault(legend[mark], []).append('M%d,%.2fh%dv%.2fh-%dz' % (column, y, run, SQUARE_H + 0.06, run))
                column += run
    out = ''
    for colour, parts in paths.items():
        data = ''.join(parts)
        assert len(data) < 30000, 'a path too long for a compiled resource'
        out += '            <path android:fillColor="#FF%s" android:pathData="%s" />\n' % (colour, data)
    return out


def seasonal_fill(theme, slot):
    """The fill of a seasonal theme, in the fill's own view. As the plain fill, a bar of fixed height
    standing on the line the lit part starts at; here it is the theme's fifteen block pictures, so
    the level uncovers them from the bottom. A theme's top piece (a bow, a head, a star) hangs
    from the view's top edge, which is the level, on the slot's own colour; it is cut where the
    lit part is shorter than it, so nothing of it shows at mute.

    The brightness strip shows the same fill behind its thin rows."""
    side = SLOT_LEFT - FILL_LEFT
    wide = FILL_W - 2 * side
    item = ('    <item android:left="%.2fpt" android:right="%.2fpt" android:gravity="%s" android:height="%.2fpt" android:bottom="%.2fpt">\n'
            '        <vector android:width="%.2fpt" android:height="%.2fpt" android:viewportWidth="%d" android:viewportHeight="%.2f">\n'
            '%s        </vector>\n'
            '    </item>\n')
    # Block i's foot is i steps above the picture's foot; its top is a block's height above that.
    picture = strip_picture(theme)
    body = item % (side, side, 'bottom', TRACK_H, FILL_W + LIFT, wide, TRACK_H, BLOCK_WIDE, TRACK_H,
                   squares(picture, TRACK_H - (STEP - UNIT), -STEP))
    top = strip_top(theme)
    if top:
        high = len(top) * STEP - LIFT
        backing = '            <path android:fillColor="#FF%s" android:pathData="M0,0h%dv%.2fh-%dz" />\n' % (slot, BLOCK_WIDE, high, BLOCK_WIDE)
        body += item % (side, side, 'top|clip_vertical', high, FILL_W + LIFT, wide, high, BLOCK_WIDE, high,
                        backing + squares(top, UNIT - LIFT, STEP))
    return HEAD.format(note="The fill of a seasonal theme: the bar's block pictures, and its top piece hanging from the level.") + (
        '<layer-list %s>\n%s</layer-list>\n' % (ANDROID, body))


def package(theme):
    """Dot Matrix keeps the name the first overlay had; every other theme adds its id."""
    return PACKAGE if theme == 'classic' else '%s.%s' % (PACKAGE, theme)


def asset(theme):
    """The overlay's file name in the payload's overlay folder."""
    return 'wheel-strip.apk' if theme == 'classic' else 'wheel-strip-%s.apk' % theme


def themed(theme):
    """files() in another theme's colours. Nothing but the seven colours differs."""
    classic = {role: globals().get(role) or {'TEXT': TEXT, 'HIGH': HIGH}[role] for role in ROLES}
    wanted = themes()[theme]
    swap = {'#FF' + classic[role]: '#FF' + wanted[role] for role in ROLES}
    assert len(swap) == len(ROLES), 'two roles share a colour in Dot Matrix'
    pattern = re.compile('|'.join(re.escape(colour) for colour in swap))
    open_top = theme in seasonal() and bool(strip_top(theme))
    plain = files(SNOWFLAKE, 5.0, open_top) if theme == 'snow' else files(open_top=open_top)
    out = {name: pattern.sub(lambda found: swap[found.group(0)], text) for name, text in plain.items()}
    if theme in seasonal():
        out['drawable/shape_brightness_mid.xml'] = seasonal_fill(theme, wanted['SLOT'])
    return out


def manifest(theme):
    """The overlay's manifest: one package per theme, all for GameWindow, none with code."""
    return (ROOT / 'app/src/wheelstrip/AndroidManifest.xml').read_text().replace(
        'package="%s"' % PACKAGE, 'package="%s"' % package(theme))


def write(theme, res):
    """Writes one theme's whole res folder (the build does this for each theme)."""
    for name, content in themed(theme).items():
        path = res / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, newline='\n')
    for name, content in copies().items():
        path = res / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def main():
    wanted = dict(files())
    wanted.update(copies())
    for old in sorted(p for p in RES.rglob('*') if p.is_file()):
        if old.relative_to(RES).as_posix() not in wanted:
            old.unlink()
            if not any(old.parent.iterdir()):
                old.parent.rmdir()
    for name, content in wanted.items():
        path = RES / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, newline='\n')
    print('wrote', len(wanted), 'files to', RES)


if __name__ == '__main__':
    main()
