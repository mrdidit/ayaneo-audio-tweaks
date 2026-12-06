package dev.dmgaudio.fix;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.drawable.StateListDrawable;
import android.os.SystemClock;
import android.view.View;

/**
 * The coffee shop card at the end of the Settings page: {@link KofiScene} painted in the colours of
 * the theme, as a card that takes focus and a press like a button. The scene moves only while the
 * card is on screen, and stands still when animations are switched off in Android's settings.
 */
final class KofiView extends View {
    /** The step shown when nothing may move: the cup has just arrived. */
    private static final long STILL = 54;
    private final Paint paint = new Paint();
    private final int border, shadow, heightPx;

    KofiView(Context context) {
        super(context);
        border = Ui.dp(context, 2);
        shadow = Ui.dp(context, 4);
        heightPx = Ui.dp(context, 78);
        StateListDrawable frame = new StateListDrawable();
        frame.addState(new int[]{android.R.attr.state_focused}, new Ui.PixelBox(context, Ui.SURFACE, Ui.ACCENT, 2, 4, false));
        frame.addState(new int[]{}, new Ui.PixelBox(context, Ui.SURFACE, Ui.STROKE, 2, 4, false));
        setBackground(frame);
        setFocusable(true);
        setClickable(true);
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        setMeasuredDimension(getDefaultSize(getSuggestedMinimumWidth(), widthSpec), resolveSize(heightPx, heightSpec));
    }

    @Override
    public boolean performClick() {
        Sfx.play(Sfx.SELECT);
        return super.performClick();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        // Inside the frame: its line on every side, and the shadow on the right and below.
        int left = 2 * border, top = 2 * border;
        int right = getWidth() - shadow - 2 * border, bottom = getHeight() - shadow - border;
        int unit = (bottom - top) / KofiScene.HEIGHT;
        if (unit < 1 || right - left < unit) return;
        int columns = (right - left) / unit;
        // The pavement stands on the frame's lower line; what is left over goes above and to the sides.
        int originX = left + (right - left - columns * unit) / 2, originY = bottom - KofiScene.HEIGHT * unit;
        boolean moving = ValueAnimator.areAnimatorsEnabled();
        long now = SystemClock.uptimeMillis();
        byte[] grid = KofiScene.frame(columns, moving ? now / KofiScene.TICK_MS : STILL);
        for (int row = 0; row < KofiScene.HEIGHT; row++) {
            int from = 0;
            while (from < columns) {
                byte shade = grid[row * columns + from];
                int to = from + 1;
                while (to < columns && grid[row * columns + to] == shade) to++;
                if (shade != KofiScene.CLEAR) {
                    paint.setColor(shade == KofiScene.LINE ? Ui.STROKE : shade == KofiScene.DIM ? Ui.ACCENT_DIM
                            : shade == KofiScene.MID ? Ui.MUTED : shade == KofiScene.LIT ? Ui.ACCENT : Ui.TEXT);
                    canvas.drawRect(originX + from * unit, originY + row * unit, originX + to * unit,
                            originY + (row + 1) * unit, paint);
                }
                from = to;
            }
        }
        // The next picture is asked for from here, so nothing runs while the card is out of view.
        if (moving) postInvalidateDelayed(KofiScene.TICK_MS - now % KofiScene.TICK_MS);
    }
}
