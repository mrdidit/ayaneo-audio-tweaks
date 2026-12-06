#!/usr/bin/env python3
"""Draws the launcher icon: retro equaliser faders in the original greens, with no frame.

The icon is an Android adaptive icon, so the launcher cuts it to its own shape and the
background runs to the edge. Several designs are kept here so one can be swapped for another:

    python3 tools/make_icon.py                  # install the design named in DEFAULT
    python3 tools/make_icon.py --design lcd     # install another design
    python3 tools/make_icon.py --candidates     # draw every design to build/icon-candidates/

Needs Pillow. Installing writes app/src/main/res/drawable-nodpi/ic_launcher_fg.png and
ic_launcher_bg.png, which res/mipmap-anydpi-v26/ic_launcher.xml puts together.
The "faders" design is the one in use. Ui.Mark in Ui.java draws the same five faders, at the
same heights, as the mark inside the app; change the two together.
"""
import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / 'app/src/main/res/drawable-nodpi'
CANDIDATES = ROOT / 'build/icon-candidates'
SIZE = 432          # 108 dp at the densest bucket.
SAFE = 264          # Launchers always show the middle 66 dp; the art stays inside it.
DEFAULT = 'faders'

# The first theme ("Dot Matrix"), and the four shades of the original handheld screen.
BACKGROUND, SURFACE, SURFACE_HIGH, STROKE = (7, 17, 8), (13, 33, 15), (24, 56, 26), (48, 98, 48)
TEXT, ACCENT, ACCENT_DIM, SHADOW = (224, 240, 178), (155, 188, 15), (60, 92, 24), (2, 7, 3)
LCD, LCD_GRID, LCD_MID, LCD_DARK = (155, 188, 15), (139, 172, 15), (48, 98, 48), (15, 56, 15)


# The level meter, one letter per segment: O peak, S lit, B unlit.
METER_ROWS = ('BBBBBBB', 'BBOBBBB', 'BBSBBBB', 'BBSBOBB', 'BOSBSBB', 'BSSOSBB',
              'BSSSSOB', 'OSSSSSB', 'SSSSSSB', 'SSSSSSO', 'SSSSSSS', 'SSSSSSS')


def layers(background):
    return Image.new('RGB', (SIZE, SIZE), background), Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))


def block(draw, left, top, right, bottom, colour, step=0):
    """A rectangle, with each corner cut by one square step when step is given."""
    if step:
        draw.rectangle([left + step, top, right - step - 1, bottom - 1], fill=colour)
        draw.rectangle([left, top + step, right - 1, bottom - step - 1], fill=colour)
    else:
        draw.rectangle([left, top, right - 1, bottom - 1], fill=colour)


def meter():
    """Level meter: columns of separate segments, as the sliders and charts in the app are drawn."""
    rows = METER_ROWS
    back, front = layers(BACKGROUND)
    columns = len(rows[0])
    pitch_x, pitch_y, gap = 27, 18, 6
    left = (SIZE - pitch_x * columns + gap) // 2
    top = (SIZE - pitch_y * len(rows) + gap) // 2
    # Unlit segments carry on to every edge, so the launcher's shape cuts a wall of them, not a picture.
    wall = ImageDraw.Draw(back)
    for x in range(left % pitch_x - pitch_x, SIZE, pitch_x):
        for y in range(top % pitch_y - pitch_y, SIZE, pitch_y):
            block(wall, x, y, x + pitch_x - gap, y + pitch_y - gap, SURFACE)
    draw = ImageDraw.Draw(front)
    colours = {'O': TEXT, 'D': TEXT, 'S': ACCENT, 's': ACCENT_DIM, 'B': SURFACE_HIGH, 'G': STROKE}
    for y, row in enumerate(rows):
        for x, mark in enumerate(row):
            if mark != '.':
                block(draw, left + x * pitch_x, top + y * pitch_y, left + (x + 1) * pitch_x - gap,
                      top + (y + 1) * pitch_y - gap, colours[mark])
    return back, front


def faders():
    """Mixing-desk faders: five tracks, each lit from its centre line to a square cap."""
    back, front = layers(BACKGROUND)
    draw = ImageDraw.Draw(front)
    # Cap position above (negative) or below the centre line. Ui.Mark uses the same five heights.
    offsets = [-52, 28, -84, 44, -20]
    unit, travel, pitch = 8, 232, 50
    left = (SIZE - pitch * (len(offsets) - 1)) // 2
    centre = SIZE // 2
    for index, offset in enumerate(offsets):
        x = left + index * pitch
        segment = 16
        for y in range(centre - travel // 2, centre + travel // 2, segment):
            middle = y + segment // 2
            lit = min(centre, centre + offset) <= middle <= max(centre, centre + offset)
            block(draw, x - 6, y + 2, x + 6, y + segment - 2, ACCENT if lit else SURFACE_HIGH)
        block(draw, x - 20, centre - 2, x - 10, centre + 2, STROKE)
        block(draw, x + 10, centre - 2, x + 20, centre + 2, STROKE)
        cap = centre + offset
        block(draw, x - 20 + unit // 2, cap - 12 + unit // 2, x + 20 + unit // 2, cap + 12 + unit // 2, SHADOW, unit // 2)
        block(draw, x - 20, cap - 12, x + 20, cap + 12, TEXT, unit // 2)
        block(draw, x - 12, cap - 2, x + 12, cap + 2, ACCENT_DIM)
    return back, front


def curve():
    """The response curve from the Equalizer page: a stepped line over a dotted grid."""
    back, front = layers(BACKGROUND)
    draw = ImageDraw.Draw(front)
    cell, columns, rows = 12, 22, 18
    left = (SIZE - cell * columns) // 2
    top = (SIZE - cell * rows) // 2
    zero = rows // 2
    for column in range(0, columns + 1, 3):
        for row in range(0, rows + 1, 2):
            block(draw, left + column * cell - 2, top + row * cell - 2, left + column * cell + 2, top + row * cell + 2,
                  SURFACE_HIGH)
    for column in range(0, columns, 2):
        block(draw, left + column * cell, top + zero * cell - 2, left + column * cell + cell, top + zero * cell + 2, STROKE)
    previous = None
    for column in range(columns):
        at = column / (columns - 1)
        # A bass lift, a dip in the middle and a lift at the top: the familiar "V".
        level = 6.2 * math.exp(-((at - 0.14) / 0.17) ** 2) - 4.6 * math.exp(-((at - 0.52) / 0.16) ** 2) \
            + 5.4 * math.exp(-((at - 0.9) / 0.14) ** 2)
        row = max(0, min(rows - 1, round(zero - level)))
        for fill in range(min(row, zero), max(row, zero)):
            if (fill + column) % 2 == 0:
                block(draw, left + column * cell, top + fill * cell, left + (column + 1) * cell, top + (fill + 1) * cell,
                      ACCENT_DIM)
        start = row if previous is None else previous + 1 if row > previous else previous - 1 if row < previous else row
        block(draw, left + column * cell, top + min(start, row) * cell, left + (column + 1) * cell,
              top + (max(start, row) + 1) * cell, ACCENT)
        block(draw, left + column * cell, top + row * cell, left + (column + 1) * cell, top + row * cell + 4, TEXT)
        previous = row
    return back, front


def lcd():
    """The handheld's own screen filling the icon: dark bars on LCD green."""
    back, front = layers(LCD)
    grid = ImageDraw.Draw(back)
    for line in range(0, SIZE, 12):
        grid.rectangle([line, 0, line + 1, SIZE - 1], fill=LCD_GRID)
        grid.rectangle([0, line, SIZE - 1, line + 1], fill=LCD_GRID)
    draw = ImageDraw.Draw(front)
    heights = [5, 8, 11, 7, 9, 6, 3]       # In segments of 14 px.
    peaks = [7, 10, 12, 9, 11, 8, 5]
    width, gap, segment = 22, 6, 14
    left = (SIZE - (width + gap) * len(heights) + gap) // 2
    floor = SIZE // 2 + 86
    for index, height in enumerate(heights):
        x = left + index * (width + gap)
        for level in range(height):
            block(draw, x, floor - (level + 1) * segment + 2, x + width, floor - level * segment - 2, LCD_DARK)
        peak = peaks[index]
        block(draw, x, floor - peak * segment - 6, x + width, floor - peak * segment, LCD_MID)
    block(draw, left - 6, floor + 4, left + (width + gap) * len(heights), floor + 10, LCD_DARK)
    return back, front


DESIGNS = {'meter': meter, 'faders': faders, 'curve': curve, 'lcd': lcd}


def composed(back, front):
    image = back.convert('RGBA')
    image.alpha_composite(front)
    return image


def shaped(image, shape):
    """What a launcher shows: the middle 72 dp of the 108 dp icon, cut to the launcher's shape."""
    inset = SIZE // 6
    view = image.crop((inset, inset, SIZE - inset, SIZE - inset))
    scale = 4
    mask = Image.new('L', (view.width * scale, view.height * scale), 0)
    pen = ImageDraw.Draw(mask)
    full = [0, 0, mask.width - 1, mask.height - 1]
    if shape == 'circle':
        pen.ellipse(full, fill=255)
    elif shape == 'rounded':
        pen.rounded_rectangle(full, radius=mask.width * 0.22, fill=255)
    else:
        pen.rectangle(full, fill=255)
    view.putalpha(mask.resize(view.size, Image.LANCZOS))
    return view


def candidates():
    CANDIDATES.mkdir(parents=True, exist_ok=True)
    shapes = ('square', 'rounded', 'circle')
    tile, small, pad = SIZE * 2 // 3, 96, 28
    sheet = Image.new('RGB', (pad + len(shapes) * (tile + pad) + small + pad, pad + len(DESIGNS) * (tile + pad)),
                      (38, 40, 44))
    for row, (name, design) in enumerate(DESIGNS.items()):
        image = composed(*design())
        image.convert('RGB').save(CANDIDATES / (name + '.png'), optimize=True)
        for column, shape in enumerate(shapes):
            view = shaped(image, shape)
            view.save(CANDIDATES / (name + '-' + shape + '.png'), optimize=True)
            sheet.paste(view, (pad + column * (tile + pad), pad + row * (tile + pad)), view)
        tiny = shaped(image, 'rounded').resize((small, small), Image.LANCZOS)
        sheet.paste(tiny, (pad + len(shapes) * (tile + pad), pad + row * (tile + pad) + (tile - small) // 2), tiny)
    sheet.save(CANDIDATES / 'sheet.png', optimize=True)
    print(CANDIDATES / 'sheet.png')


def install(name):
    back, front = DESIGNS[name]()
    RES.mkdir(parents=True, exist_ok=True)
    back.save(RES / 'ic_launcher_bg.png', optimize=True)
    front.save(RES / 'ic_launcher_fg.png', optimize=True)
    for layer in ('ic_launcher_bg.png', 'ic_launcher_fg.png'):
        print(RES / layer, (RES / layer).stat().st_size, 'bytes')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--design', choices=sorted(DESIGNS), default=DEFAULT)
    parser.add_argument('--candidates', action='store_true', help='draw every design for comparison; install nothing')
    arguments = parser.parse_args()
    if arguments.candidates:
        candidates()
    else:
        install(arguments.design)


if __name__ == '__main__':
    main()
