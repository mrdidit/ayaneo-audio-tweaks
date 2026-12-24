package dev.dmgaudio.fix;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.SystemClock;
import android.view.View;

/**
 * Draws Snow over the header card with a seasonal theme. It runs only while it is shown (the page
 * is the one on screen, in a window that is visible), begins again each time it is shown, and
 * schedules nothing once the snowfall is over. With animations switched off in Android's settings
 * it draws nothing: the card is as still as with an ordinary theme.
 */
final class SnowView extends View {
    /** Twelve steps a second are enough for slow pixel snow. */
    private static final long FRAME_MS = 80;
    /** Fainter behind the card's text, which is on its left. */
    private static final int ALPHA = 165, ALPHA_BEHIND_TEXT = 80;
    private final Paint paint = new Paint();
    private final int[] colours;
    private final int cell;
    private long shownAt;
    private boolean falling;

    SnowView(Context context, Palette theme, int cell) {
        super(context);
        this.colours = Festive.sprinkles(theme);
        this.cell = Math.max(1, cell);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override public void onVisibilityAggregated(boolean isVisible) {
        super.onVisibilityAggregated(isVisible);
        falling = isVisible && isAttachedToWindow() && colours.length > 0 && ValueAnimator.areAnimatorsEnabled();
        if (falling) {
            shownAt = SystemClock.uptimeMillis();
            invalidate();
        }
    }

    @Override protected void onDetachedFromWindow() {
        falling = false;
        super.onDetachedFromWindow();
    }

    @Override protected void onDraw(Canvas canvas) {
        if (!falling) return;
        long now = SystemClock.uptimeMillis() - shownAt;
        if (Snow.over(now)) {
            falling = false;
            return;
        }
        int columns = getWidth() / cell, rows = getHeight() / cell;
        for (int flake = 0; flake < Snow.MOST; flake++) {
            if (Snow.started(flake, now) < 0) continue;
            int row = Snow.row(flake, now, rows), column = Snow.column(flake, now, rows, columns);
            if (row < 0 || row >= rows) continue;
            paint.setColor(Palette.alpha(colours[Snow.colour(flake, colours.length)], column * 5 < columns * 3 ? ALPHA_BEHIND_TEXT : ALPHA));
            canvas.drawRect(column * cell, row * cell, (column + 1) * cell, (row + 1) * cell, paint);
        }
        postInvalidateDelayed(FRAME_MS);
    }
}
