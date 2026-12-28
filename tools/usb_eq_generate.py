#!/usr/bin/env python3
"""Filter tables of the USB headphone EQ (Pocket DMG 0708), one per sample rate of the USB end.

The speaker EQ's stages always run at 48 kHz. The stage added to the USB device path
(tools/patch_usb_stage.py) runs at the rate the USB end was opened with, so the same ten bands
are designed once per rate here, with the same shapes and the same exact proof that the automatic
level reduction covers every curve (tools/eq_generate_fixtures.py). Writes
tools/native/usb_eq_coefficients.h and diagnostics/headphone-eq-20261225/usb-eq-table-proof.json.
"""
from fractions import Fraction
from pathlib import Path
import cmath
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eq_generate_fixtures as speaker  # noqa: E402

# At 352.8 and 384 kHz the largest 16 kHz boosts take up to four sections (his word, 2026-12-25:
# these rates are not to be refused).
RATES = (44100, 48000, 88200, 96000, 176400, 192000, 352800, 384000)
# The most sections one band may take; the helper's stage count is sized for it.
SECTIONS_MOST = 4
SCALE = speaker.SCALE
# How far a rounded section may sit from its exact design, anywhere from 10 Hz to 20 kHz.
QUANTIZATION_LIMIT_DB = 0.1
# How far a boost made of several sections may sit from the one-section shape it stands in for.
SHAPE_LIMIT_DB = 0.5


def design(rate, kind, freq, gain_half_db):
    """(coefficients, how many times the section is used). A treble boost whose numbers do not fit
    the Q30 format at a high rate is made of two to four equal sections that share the gain."""
    assert (kind, freq) in speaker.V2_BANDS and type(gain_half_db) is int and -12 <= gain_half_db <= 12
    previous = speaker.SAMPLE_RATE
    speaker.SAMPLE_RATE = rate
    try:
        for times in range(1, SECTIONS_MOST + 1):
            try:
                return speaker.design_response(kind, freq, gain_half_db / 2 / times), times
            except AssertionError as refused:
                assert 'unstable' not in refused.args[0] and times < SECTIONS_MOST, (rate, kind, freq, gain_half_db)
    finally:
        speaker.SAMPLE_RATE = previous


def squared_bound(coeff, gain):
    """speaker.exact_squared_bound with room for the larger rounding at high rates; still exact."""
    if gain == 0:
        return Fraction(1)
    numerator = speaker.power_polynomial(coeff, True); denominator = speaker.power_polynomial(coeff, False)
    # A fine ladder: at 384 kHz the bass sections' rounding uses most of the level margin, so a
    # coarse step here would claim more than the section really takes.
    for margin in [1e-7 * 1.25 ** step for step in range(52)]:
        bound = Fraction(math.ceil(10 ** (max(gain, 0) / 10) * (1 + margin) * 2 ** 40), 2 ** 40)
        if speaker.quadratic_minimum(tuple(bound * d - n for d, n in zip(denominator, numerator))) >= 0:
            return bound
    raise AssertionError(('Unable to bound section', gain, coeff))


def response_db(coeff, rate, freq):
    b0, b1, b2, a1, a2 = (value / SCALE for value in coeff)
    z = cmath.exp(-2j * math.pi * freq / rate)
    return 20 * math.log10(abs((b0 + b1 * z + b2 * z * z) / (1 + a1 * z + a2 * z * z)))


def ideal_db(rate, kind, freq, gain_db, at):
    """The same design in floating point, not rounded."""
    if gain_db == 0:
        return 0.0
    a = 10 ** (gain_db / 40); omega = 2 * math.pi * freq / rate; c = math.cos(omega)
    if kind == 'peak':
        alpha = math.sin(omega) / (2 * .7)
        b = (1 + alpha * a, -2 * c, 1 - alpha * a); den = (1 + alpha / a, -2 * c, 1 - alpha / a)
    else:
        alpha = math.sin(omega) / math.sqrt(2); beta = 2 * math.sqrt(a) * alpha
        if kind == 'low_shelf':
            b = (a * ((a + 1) - (a - 1) * c + beta), 2 * a * ((a - 1) - (a + 1) * c), a * ((a + 1) - (a - 1) * c - beta))
            den = ((a + 1) + (a - 1) * c + beta, -2 * ((a - 1) + (a + 1) * c), (a + 1) + (a - 1) * c - beta)
        else:
            b = (a * ((a + 1) + (a - 1) * c + beta), -2 * a * ((a - 1) + (a + 1) * c), a * ((a + 1) + (a - 1) * c - beta))
            den = ((a + 1) - (a - 1) * c + beta, 2 * ((a - 1) - (a + 1) * c), (a + 1) - (a - 1) * c - beta)
    z = cmath.exp(-2j * math.pi * at / rate)
    return 20 * math.log10(abs((b[0] + b[1] * z + b[2] * z * z) / (den[0] + den[1] * z + den[2] * z * z)))


def tables(rate):
    rows = [[design(rate, kind, freq, gain) for gain in speaker.V2_GAIN_HALF_DB] for kind, freq in speaker.V2_BANDS]
    bounds = [[squared_bound(coeff, gain / 2 / times) ** times
               for (coeff, times), gain in zip(row, speaker.V2_GAIN_HALF_DB)] for row in rows]
    auto = [math.floor(10 ** (-(positive / 2 + speaker.HEADROOM_MARGIN_DB) / 20) * SCALE) for positive in range(121)]
    maximum = {0: Fraction(1)}
    for band in bounds:
        following = {}
        for total, product in maximum.items():
            for gain, bound in zip(speaker.V2_GAIN_HALF_DB, band):
                key = total + max(gain, 0)
                following[key] = max(following.get(key, Fraction(0)), product * bound)
        maximum = following
    assert set(maximum) == set(range(121))
    combined = {total: product * Fraction(auto[total], SCALE) ** 2 for total, product in maximum.items()}
    assert all(value < 1 for value in combined.values()), (rate, 'the automatic level does not cover every curve')
    points = [10 * 2 ** (step / 6) for step in range(66)]
    points = [point for point in points if point <= min(20000, rate * .45)]
    worst = 0.0; doubled = []; shape = 0.0
    for (kind, freq), row in zip(speaker.V2_BANDS, rows):
        for (coeff, times), gain in zip(row, speaker.V2_GAIN_HALF_DB):
            if times > 1:
                doubled.append([freq, gain / 2, times])
            for point in points:
                made = times * response_db(coeff, rate, point)
                worst = max(worst, abs(made - times * ideal_db(rate, kind, freq, gain / 2 / times, point)))
                shape = max(shape, abs(made - ideal_db(rate, kind, freq, gain / 2, point)))
    assert worst <= QUANTIZATION_LIMIT_DB, (rate, worst)
    assert shape <= SHAPE_LIMIT_DB, (rate, shape)
    return rows, auto, {'rate': rate, 'worst_rounding_error_db': worst, 'several_section_bands': doubled,
                        'worst_distance_from_one_section_shape_db': shape,
                        'maximum_combined_gain_db_bound': max(10 * math.log10(float(value)) for value in combined.values())}


def render():
    proof = {'rates': list(RATES), 'bands': [[kind, hz] for kind, hz in speaker.V2_BANDS],
             'rounding_limit_db': QUANTIZATION_LIMIT_DB, 'per_rate': []}
    text = '''/* Generated by tools/usb_eq_generate.py. The USB headphone EQ's ten bands, designed once per
   sample rate of the USB end: its stage runs at that rate, unlike the speaker stages (48 kHz). */
#ifndef DMG_USB_EQ_COEFFICIENTS_H
#define DMG_USB_EQ_COEFFICIENTS_H
#include "eq_coefficients_v2.h"
#define USB_EQ_RATE_COUNT %d
static const unsigned int usb_eq_rates[USB_EQ_RATE_COUNT]={%s};
/* Index: [rate][band][gain_half_dB+12]. Conventional a1/a2 signs, Q30, shift 2. The last number
   says how many times the section is used: more than once where one section's numbers would not
   fit Q30. */
struct usb_eq_section {struct dmg_eq_biquad biquad;int times;};
static const struct usb_eq_section usb_eq_coefficients[USB_EQ_RATE_COUNT][10][25]={
''' % (len(RATES), ','.join(map(str, RATES)))
    reference = None
    for rate in RATES:
        rows, auto, record = tables(rate)
        proof['per_rate'].append(record)
        reference = reference or auto
        assert auto == reference
        text += ' { /* %d Hz */\n' % rate
        for row in rows:
            text += '  {' + ','.join('{{{%s},2},%d}' % (','.join(map(str, coeff)), times) for coeff, times in row) + '},\n'
        text += ' },\n'
    text += '};\n#endif\n'
    # One level table serves every rate, and it is the speaker EQ's own.
    assert reference == speaker.coefficient_tables_v2()[1]
    # At 48 kHz the tables are the speaker EQ's, number for number.
    assert [[coeff for coeff, times in row] for row in tables(48000)[0]] == [list(row) for row in speaker.coefficient_tables_v2()[0]]
    assert all(times == 1 for row in tables(48000)[0] for _, times in row)
    return text, proof


def main():
    text, proof = render()
    check = '--check' in sys.argv
    header = ROOT / 'tools/native/usb_eq_coefficients.h'
    record = ROOT / 'diagnostics/headphone-eq-20261225/usb-eq-table-proof.json'
    if check:
        assert header.read_text() == text and json.loads(record.read_text()) == proof
    else:
        header.write_text(text); record.write_text(json.dumps(proof, indent=2) + '\n')
    for item in proof['per_rate']:
        print(item)


if __name__ == '__main__':
    main()
