package dev.dmgaudio.fix;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.View;

/** A small bar chart of the fifteen speaker volume steps, in decibels. */
final class VolumeCurveView extends View {
    private static final float FLOOR_DB = -60;
    private final Paint paint = new Paint();
    private final float density;
    private float[] levels = new float[0];
    private int highlighted = -1;
    private boolean dimmed;

    VolumeCurveView(Context context) {
        super(context);
        density = context.getResources().getDisplayMetrics().density;
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    /** Parses a comma-separated curve; anything unreadable shows an empty chart. */
    void setCurve(String csv) {
        String[] parts = csv == null ? new String[0] : csv.split(",", -1);
        float[] parsed = new float[parts.length];
        try {
            for (int index = 0; index < parts.length; index++) parsed[index] = Float.parseFloat(parts[index].trim());
        } catch (NumberFormatException unreadable) {
            parsed = new float[0];
        }
        setLevels(parsed);
    }

    void setLevels(float[] decibels) {
        levels = decibels.clone();
        invalidate();
    }

    void setHighlighted(int step) {
        if (highlighted == step) return;
        highlighted = step;
        invalidate();
    }

    void setDimmed(boolean value) {
        if (dimmed == value) return;
        dimmed = value;
        invalidate();
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        setMeasuredDimension(getDefaultSize(Math.round(280 * density), widthSpec),
                getDefaultSize(Math.round(64 * density), heightSpec));
    }

    @Override protected void onDraw(Canvas canvas) {
        int count = levels.length;
        float unit = Math.max(1, Math.round(density));
        paint.setColor(Ui.STROKE);
        canvas.drawRect(0, getHeight() - 2 * unit, getWidth(), getHeight(), paint);
        if (count == 0) return;
        // Each step is a stack of blocks, like the bars of an old level meter.
        float gap = Math.round(4 * density);
        float width = (float) Math.floor((getWidth() - gap * (count - 1)) / count);
        float block = Math.round(4 * density);
        float floor = getHeight() - 3 * unit;
        int most = Math.max(1, (int) (floor / (block + unit)));
        for (int index = 0; index < count; index++) {
            float share = Math.max(.05f, Math.min(1f, 1f - levels[index] / FLOOR_DB));
            int lit = Math.max(1, Math.round(share * most));
            float left = index * (width + gap);
            paint.setColor(dimmed ? Ui.ACCENT_DIM : index == highlighted ? Ui.TEXT : Ui.ACCENT);
            for (int level = 0; level < lit; level++) {
                float bottom = floor - level * (block + unit);
                canvas.drawRect(left, bottom - block, left + width, bottom, paint);
            }
        }
    }
}
