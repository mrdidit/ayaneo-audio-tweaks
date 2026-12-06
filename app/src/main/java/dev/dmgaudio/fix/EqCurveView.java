package dev.dmgaudio.fix;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.View;

/**
 * Draws the combined response of the ten speaker EQ bands.
 *
 * The curve is calculated with the same filter shapes the native helper writes
 * (RBJ low shelf, eight peaks with Q 0.7, high shelf, at the 48 kHz speaker
 * rate), so it shows what the sliders ask for. It is a picture of the request,
 * not a measurement of the speakers.
 */
final class EqCurveView extends View {
    static final double[] FREQUENCIES = {31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000};
    private static final double SAMPLE_RATE = 48000;
    private static final double LOW = 20;
    private static final double HIGH = 20000;
    private static final float RANGE_DB = 12;
    private static final int POINTS = 96;
    private final Paint paint = new Paint();
    private final android.graphics.drawable.Drawable frame;
    private final float density;
    private final float[] response = new float[POINTS];
    private float offsetDb;
    private boolean active;
    private boolean usable = true;

    EqCurveView(Context context) {
        super(context);
        density = context.getResources().getDisplayMetrics().density;
        frame = Ui.box(context, Ui.WELL, Ui.STROKE);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    /**
     * @param gainsHalfDb ten band gains in half decibels
     * @param preampDb overall level change applied with the curve, zero or negative
     * @param active whether the EQ is switched on
     * @param usable whether the controls can currently be used
     */
    void setCurve(int[] gainsHalfDb, float preampDb, boolean active, boolean usable) {
        float[] total = respond(gainsHalfDb);
        System.arraycopy(total, 0, response, 0, POINTS);
        offsetDb = preampDb;
        this.active = active;
        this.usable = usable;
        invalidate();
    }

    /** Combined gain in decibels at {@link #POINTS} logarithmically spaced frequencies. */
    static float[] respond(int[] gainsHalfDb) {
        float[] total = new float[POINTS];
        for (int band = 0; band < FREQUENCIES.length && band < gainsHalfDb.length; band++) {
            if (gainsHalfDb[band] == 0) continue;
            double[] c = design(band, gainsHalfDb[band] / 2.0);
            for (int point = 0; point < POINTS; point++) {
                double frequency = LOW * Math.pow(HIGH / LOW, point / (double) (POINTS - 1));
                double w = 2 * Math.PI * frequency / SAMPLE_RATE;
                double cos1 = Math.cos(w);
                double cos2 = Math.cos(2 * w);
                double numerator = c[0] * c[0] + c[1] * c[1] + c[2] * c[2]
                        + 2 * (c[0] * c[1] + c[1] * c[2]) * cos1 + 2 * c[0] * c[2] * cos2;
                double denominator = 1 + c[3] * c[3] + c[4] * c[4]
                        + 2 * (c[3] + c[3] * c[4]) * cos1 + 2 * c[4] * cos2;
                total[point] += (float) (10 * Math.log10(Math.max(1e-12, numerator / denominator)));
            }
        }
        return total;
    }

    /** Normalised b0, b1, b2, a1, a2 for one band, as in tools/eq_generate_fixtures.py. */
    private static double[] design(int band, double gainDb) {
        double a = Math.pow(10, gainDb / 40);
        double omega = 2 * Math.PI * FREQUENCIES[band] / SAMPLE_RATE;
        double c = Math.cos(omega);
        double[] b;
        double[] den;
        if (band > 0 && band < FREQUENCIES.length - 1) {
            double alpha = Math.sin(omega) / (2 * .7);
            b = new double[]{1 + alpha * a, -2 * c, 1 - alpha * a};
            den = new double[]{1 + alpha / a, -2 * c, 1 - alpha / a};
        } else {
            double alpha = Math.sin(omega) / Math.sqrt(2);
            double beta = 2 * Math.sqrt(a) * alpha;
            if (band == 0) {
                b = new double[]{a * ((a + 1) - (a - 1) * c + beta), 2 * a * ((a - 1) - (a + 1) * c),
                        a * ((a + 1) - (a - 1) * c - beta)};
                den = new double[]{(a + 1) + (a - 1) * c + beta, -2 * ((a - 1) + (a + 1) * c),
                        (a + 1) + (a - 1) * c - beta};
            } else {
                b = new double[]{a * ((a + 1) + (a - 1) * c + beta), -2 * a * ((a - 1) + (a + 1) * c),
                        a * ((a + 1) + (a - 1) * c - beta)};
                den = new double[]{(a + 1) - (a - 1) * c + beta, 2 * ((a - 1) - (a + 1) * c),
                        (a + 1) - (a - 1) * c - beta};
            }
        }
        return new double[]{b[0] / den[0], b[1] / den[0], b[2] / den[0], den[1] / den[0], den[2] / den[0]};
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        setMeasuredDimension(getDefaultSize(Math.round(320 * density), widthSpec),
                getDefaultSize(Math.round(118 * density), heightSpec));
    }

    private float xOf(double frequency, float left, float width) {
        return left + width * (float) (Math.log(frequency / LOW) / Math.log(HIGH / LOW));
    }

    @Override protected void onDraw(Canvas canvas) {
        // Everything is drawn on a grid of square cells, like a dot-matrix screen.
        float cell = Math.max(2, Math.round(3 * density));
        float left = Math.round(28 * density);
        float right = getWidth() - Math.round(8 * density);
        float top = Math.round(8 * density);
        float bottom = getHeight() - Math.round(8 * density);
        int columns = Math.max(1, (int) ((right - left) / cell));
        int rows = Math.max(2, (int) ((bottom - top) / cell) / 2 * 2);
        right = left + columns * cell;
        bottom = top + rows * cell;
        float zero = top + rows / 2 * cell;
        float perDb = (bottom - top) / (2 * RANGE_DB);

        frame.setBounds(0, 0, getWidth(), getHeight());
        frame.draw(canvas);

        // Grid: a dotted line per band frequency and every 6 dB.
        paint.setStyle(Paint.Style.FILL);
        float dot = Math.max(1, Math.round(density));
        for (double frequency : FREQUENCIES) {
            float x = Math.round(xOf(frequency, left, right - left));
            paint.setColor(Palette.mix(Ui.SURFACE_HIGH, Ui.STROKE, 0.25f));
            for (float y = top; y <= bottom; y += 2 * cell) canvas.drawRect(x, y, x + dot, y + dot, paint);
        }
        paint.setTextSize(12 * density);
        paint.setTypeface(Ui.font(getContext(), false));
        paint.setTextAlign(Paint.Align.RIGHT);
        for (int db = -12; db <= 12; db += 6) {
            float y = Math.round(zero - db * perDb);
            paint.setColor(db == 0 ? Ui.STROKE : Palette.mix(Ui.SURFACE_HIGH, Ui.STROKE, 0.25f));
            for (float x = left; x < right; x += (db == 0 ? 2 : 3) * cell) {
                canvas.drawRect(x, y, x + (db == 0 ? cell : dot), y + dot, paint);
            }
            paint.setColor(Ui.FAINT);
            float baseline = Math.max(top + 8 * density, Math.min(bottom, y + 4 * density));
            canvas.drawText(db > 0 ? "+" + db : db < 0 ? "−" + (-db) : "0", left - 6 * density, baseline, paint);
        }

        int stroke = !usable ? Ui.FAINT : active ? Ui.ACCENT : Ui.MUTED;
        int zeroRow = rows / 2;
        int previous = Integer.MIN_VALUE;
        for (int column = 0; column < columns; column++) {
            float at = column * (POINTS - 1f) / Math.max(1, columns - 1);
            int low = Math.min(POINTS - 2, (int) at);
            float db = response[low] + (response[low + 1] - response[low]) * (at - low);
            // Rows count down from the top edge; the curve occupies one cell per column.
            int row = clampRow(Math.round((RANGE_DB - db) * perDb / cell), rows);
            float x = left + column * cell;
            if (active && usable && row != zeroRow) {
                // Dithered fill between the zero line and the curve.
                paint.setColor(Ui.ACCENT_DIM);
                for (int fill = Math.min(row, zeroRow); fill < Math.max(row, zeroRow); fill++) {
                    if (((fill + column) & 1) == 0) canvas.drawRect(x, top + fill * cell, x + cell, top + (fill + 1) * cell, paint);
                }
            }
            if (offsetDb <= -0.25f && usable && (column & 1) == 0) {
                // The level that actually reaches the speakers once the preamp is included.
                int netRow = clampRow(Math.round((RANGE_DB - db - offsetDb) * perDb / cell), rows);
                paint.setColor(active ? Ui.MUTED : Ui.FAINT);
                canvas.drawRect(x, top + netRow * cell, x + cell, top + netRow * cell + Math.max(1, cell / 2), paint);
            }
            // Join each column to the one before, so steep parts stay one unbroken line.
            int from = previous == Integer.MIN_VALUE ? row : row > previous ? previous + 1 : row < previous ? previous - 1 : row;
            paint.setColor(stroke);
            canvas.drawRect(x, top + Math.min(from, row) * cell, x + cell, top + (Math.max(from, row) + 1) * cell, paint);
            previous = row;
        }
    }

    private static int clampRow(int row, int rows) { return Math.max(0, Math.min(rows - 1, row)); }

    private static float clamp(float value, float low, float high) {
        return Math.max(low, Math.min(high, value));
    }
}
